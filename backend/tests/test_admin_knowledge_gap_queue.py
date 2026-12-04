import io
import uuid
import docx

from app.database.models import KnowledgeGap
from app.services.knowledge_gap_service import KnowledgeGapService


def _make_docx_bytes(text: str) -> bytes:
    doc = docx.Document()
    doc.add_paragraph(text)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _make_pdf_bytes() -> bytes:
    return (
        b"%PDF-1.4\n"
        b"1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
        b"2 0 obj<</Type/Pages/Count 1/Kids[3 0 R]>>endobj\n"
        b"3 0 obj<</Type/Page/MediaBox[0 0 200 200]/Parent 2 0 R>>endobj\n"
        b"xref\n0 4\n0000000000 65535 f \n0000000009 00000 n \n0000000053 00000 n \n0000000102 00000 n \n"
        b"trailer<</Size 4/Root 1 0 R>>\nstartxref\n171\n%%EOF"
    )


def test_chat_creates_gap_and_groups_equivalent_questions(client, student_headers, db_session):
    q1 = "What is the campus shuttle bus fee for evening routes?"
    res1 = client.post("/api/v1/chat", headers=student_headers, json={"message": q1})
    assert res1.status_code == 200
    data1 = res1.json()
    assert data1["answer_status"] == "unsupported"
    assert "forwarded to the college administrator for verification" in data1["answer"]

    gap = db_session.query(KnowledgeGap).filter(
        KnowledgeGap.normalized_query == KnowledgeGapService.normalize_query(q1)
    ).first()
    assert gap is not None
    assert gap.status == "pending"
    assert gap.occurrence_count == 1
    assert gap.detected_topic == "Fees"

    # Ask an equivalent phrasing -> should increment occurrence_count and save variation
    q2 = "How much is the campus shuttle bus fee for evening routes?"
    res2 = client.post("/api/v1/chat", headers=student_headers, json={"message": q2})
    assert res2.status_code == 200
    db_session.refresh(gap)
    assert gap.occurrence_count == 2
    assert q2 in (gap.question_variations or [])

    # Ask a distinct sub-intent sharing the same topic -> must NOT merge
    q3 = "What is the late fee penalty for semester tuition?"
    res3 = client.post("/api/v1/chat", headers=student_headers, json={"message": q3})
    assert res3.status_code == 200
    db_session.refresh(gap)
    assert gap.occurrence_count == 2

    gap_distinct = db_session.query(KnowledgeGap).filter(
        KnowledgeGap.normalized_query == KnowledgeGapService.normalize_query(q3)
    ).first()
    assert gap_distinct is not None
    assert gap_distinct.id != gap.id


def test_admin_knowledge_gap_authorization_enforced(client, student_headers, db_session):
    gap = KnowledgeGap(
        id=str(uuid.uuid4()),
        query="What is the robotics club funding limit?",
        normalized_query="what is the robotics club funding limit",
        detected_topic="General",
        status="pending",
        occurrence_count=1,
    )
    db_session.add(gap)
    db_session.commit()

    endpoints = [
        ("GET", "/api/v1/admin/knowledge-gaps/stats"),
        ("GET", "/api/v1/admin/knowledge-gaps"),
        ("GET", f"/api/v1/admin/knowledge-gaps/{gap.id}"),
        ("PATCH", f"/api/v1/admin/knowledge-gaps/{gap.id}/status"),
        ("POST", f"/api/v1/admin/knowledge-gaps/{gap.id}/notes"),
        ("POST", f"/api/v1/admin/knowledge-gaps/{gap.id}/verify"),
        ("POST", f"/api/v1/admin/knowledge-gaps/{gap.id}/resolve"),
        ("POST", f"/api/v1/admin/knowledge-gaps/{gap.id}/reject"),
    ]
    for method, url in endpoints:
        res = client.request(method, url, headers=student_headers, json={"status": "under_review", "note": "x", "rejection_reason": "x"})
        assert res.status_code == 403, f"Expected 403 for student on {method} {url}, got {res.status_code}"


def test_admin_queue_stats_filters_search_and_pagination(client, admin_headers, db_session):
    for i in range(4):
        db_session.add(
            KnowledgeGap(
                id=str(uuid.uuid4()),
                query=f"Unique hostel curfew question {i}?",
                normalized_query=f"unique hostel curfew question {i}",
                detected_topic="Hostel",
                status="pending" if i < 3 else "resolved",
                occurrence_count=10 - i,
            )
        )
    db_session.commit()

    stats_res = client.get("/api/v1/admin/knowledge-gaps/stats", headers=admin_headers)
    assert stats_res.status_code == 200
    stats = stats_res.json()
    assert stats["total"] >= 4
    assert stats["pending"] >= 3
    assert any(t["topic"] == "Hostel" for t in stats["top_topics"])

    page1 = client.get(
        "/api/v1/admin/knowledge-gaps?status=pending&topic=Hostel&search=curfew&page=1&page_size=2",
        headers=admin_headers,
    )
    assert page1.status_code == 200
    body1 = page1.json()
    assert len(body1["items"]) == 2
    assert body1["total"] == 3
    assert body1["total_pages"] == 2
    assert body1["items"][0]["occurrence_count"] >= body1["items"][1]["occurrence_count"]

    page2 = client.get(
        "/api/v1/admin/knowledge-gaps?status=pending&topic=Hostel&search=curfew&page=2&page_size=2",
        headers=admin_headers,
    )
    assert page2.status_code == 200
    assert len(page2.json()["items"]) == 1


def test_admin_upload_verify_resolve_and_rag_regression(client, admin_headers, student_headers, db_session):
    question = "What is the official campus observatory telescope booking timing?"
    chat_before = client.post("/api/v1/chat", headers=student_headers, json={"message": question})
    assert chat_before.status_code == 200
    assert chat_before.json()["answer_status"] == "unsupported"

    gap = db_session.query(KnowledgeGap).filter(
        KnowledgeGap.normalized_query == KnowledgeGapService.normalize_query(question)
    ).first()
    assert gap is not None

    # Add admin note & mark under review
    note_res = client.post(
        f"/api/v1/admin/knowledge-gaps/{gap.id}/notes",
        headers=admin_headers,
        json={"note": "Checking with campus science coordinator."},
    )
    assert note_res.status_code == 200
    assert len(note_res.json()["admin_notes"]) == 1

    review_res = client.patch(
        f"/api/v1/admin/knowledge-gaps/{gap.id}/status",
        headers=admin_headers,
        json={"status": "under_review"},
    )
    assert review_res.status_code == 200
    assert review_res.json()["status"] == "under_review"

    # Cannot resolve before document upload & verification
    premature_resolve = client.post(
        f"/api/v1/admin/knowledge-gaps/{gap.id}/resolve",
        headers=admin_headers,
        json={"resolution_notes": "Premature"},
    )
    assert premature_resolve.status_code == 400

    # Invalid file type rejected
    bad_upload = client.post(
        f"/api/v1/admin/knowledge-gaps/{gap.id}/upload-document",
        headers=admin_headers,
        files={"file": ("malware.exe", b"MZ...", "application/octet-stream")},
        data={"title": "Bad File"},
    )
    assert bad_upload.status_code == 400

    # Upload official TXT document answering the question
    official_text = (
        "BMSIT&M Campus Observatory Policy 2025-26.\n"
        "The official campus observatory telescope booking timing is Friday and Saturday from 6:30 PM to 9:00 PM "
        "with prior registration at the Physics Department desk."
    )
    upload_res = client.post(
        f"/api/v1/admin/knowledge-gaps/{gap.id}/upload-document",
        headers=admin_headers,
        files={"file": ("observatory_policy.txt", official_text.encode("utf-8"), "text/plain")},
        data={
            "title": "Campus Observatory Telescope Policy",
            "document_category": "General",
            "academic_year": "2025-26",
            "version": "1.0",
        },
    )
    assert upload_res.status_code == 200
    uploaded_gap = upload_res.json()
    assert uploaded_gap["status"] == "document_uploaded"

    # BackgroundTasks completes synchronously before TestClient returns; re-fetch detail to confirm indexed state
    detail_res = client.get(f"/api/v1/admin/knowledge-gaps/{gap.id}", headers=admin_headers)
    assert detail_res.status_code == 200
    detail_gap = detail_res.json()
    assert detail_gap["document"]["processing_status"] == "indexed"
    assert detail_gap["document"]["chunk_count"] >= 1

    # Verify relevance
    verify_res = client.post(
        f"/api/v1/admin/knowledge-gaps/{gap.id}/verify",
        headers=admin_headers,
    )
    assert verify_res.status_code == 200
    verified_gap = verify_res.json()
    assert verified_gap["verification_result"]["verified"] is True
    assert verified_gap["verification_result"]["matched_chunks"] >= 1

    # Resolve now succeeds
    resolve_res = client.post(
        f"/api/v1/admin/knowledge-gaps/{gap.id}/resolve",
        headers=admin_headers,
        json={"resolution_notes": "Official observatory circular indexed and verified."},
    )
    assert resolve_res.status_code == 200
    resolved_gap = resolve_res.json()
    assert resolved_gap["status"] == "resolved"
    assert resolved_gap["resolution_notes"] == "Official observatory circular indexed and verified."
    actions = [h["action"] for h in resolved_gap["activity_history"]]
    assert "document_uploaded" in actions
    assert "verification_passed" in actions
    assert "status_changed_to_resolved" in actions

    # Regression: asking the same question now returns a grounded answer with citations
    chat_after = client.post("/api/v1/chat", headers=student_headers, json={"message": question})
    assert chat_after.status_code == 200
    after_data = chat_after.json()
    assert after_data["answer_status"] == "grounded"
    assert len(after_data["citations"]) >= 1


def test_admin_upload_docx_and_pdf_and_reject_requires_reason(client, admin_headers, db_session):
    gap_docx = KnowledgeGap(
        id=str(uuid.uuid4()),
        query="What is the robotics lab safety dress code?",
        normalized_query="what is the robotics lab safety dress code",
        detected_topic="General",
        status="pending",
        occurrence_count=1,
    )
    gap_reject = KnowledgeGap(
        id=str(uuid.uuid4()),
        query="Can I mine cryptocurrency in hostel rooms?",
        normalized_query="can i mine cryptocurrency in hostel rooms",
        detected_topic="Hostel",
        status="pending",
        occurrence_count=1,
    )
    db_session.add_all([gap_docx, gap_reject])
    db_session.commit()

    # Upload DOCX
    docx_bytes = _make_docx_bytes(
        "Robotics Lab Safety Dress Code: Closed-toe shoes and anti-static lab coats are mandatory inside the lab."
    )
    res_docx = client.post(
        f"/api/v1/admin/knowledge-gaps/{gap_docx.id}/upload-document",
        headers=admin_headers,
        files={
            "file": (
                "robotics_safety.docx",
                docx_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
        data={"title": "Robotics Lab Safety"},
    )
    assert res_docx.status_code == 200
    assert res_docx.json()["document"]["file_type"] == "docx"
    detail_docx = client.get(f"/api/v1/admin/knowledge-gaps/{gap_docx.id}", headers=admin_headers)
    assert detail_docx.status_code == 200
    assert detail_docx.json()["document"]["processing_status"] == "indexed"

    # Reject without reason -> 400
    bad_reject = client.post(
        f"/api/v1/admin/knowledge-gaps/{gap_reject.id}/reject",
        headers=admin_headers,
        json={"rejection_reason": "   "},
    )
    assert bad_reject.status_code == 400

    # Reject with reason -> 200
    ok_reject = client.post(
        f"/api/v1/admin/knowledge-gaps/{gap_reject.id}/reject",
        headers=admin_headers,
        json={"rejection_reason": "Out of institutional policy scope."},
    )
    assert ok_reject.status_code == 200
    assert ok_reject.json()["status"] == "rejected"
    assert ok_reject.json()["rejection_reason"] == "Out of institutional policy scope."

    # Verify PDF upload endpoint accepts valid PDF format
    pdf_bytes = _make_pdf_bytes()
    res_pdf = client.post(
        f"/api/v1/admin/knowledge-gaps/{gap_docx.id}/upload-document",
        headers=admin_headers,
        files={"file": ("blank_notice.pdf", pdf_bytes, "application/pdf")},
        data={"title": "Blank PDF Notice"},
    )
    assert res_pdf.status_code == 200
    assert res_pdf.json()["document"]["file_type"] == "pdf"
