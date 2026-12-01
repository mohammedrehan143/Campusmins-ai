import json
from app.database.models import Document, DocumentChunk


def test_bulk_upload_single_document(client, admin_headers):
    res = client.post(
        "/api/v1/documents/bulk-upload",
        headers=admin_headers,
        files=[("files", ("single_policy.txt", b"Section 1.1 Minimum passing CGPA is 5.0.", "text/plain"))],
        data={
            "metadata_json": json.dumps([
                {"title": "Single Bulk Policy", "document_category": "academic_regulations", "academic_year": "2025-2026"}
            ])
        },
    )
    assert res.status_code == 202
    data = res.json()
    assert data["total_submitted"] == 1
    assert data["accepted_count"] == 1
    assert data["rejected_count"] == 0
    doc_id = data["items"][0]["document_id"]

    status_res = client.post("/api/v1/documents/bulk/status", json={"document_ids": [doc_id]})
    assert status_res.status_code == 200
    status_items = status_res.json()
    assert len(status_items) == 1
    assert status_items[0]["processing_status"] == "indexed"
    assert status_items[0]["stage"] == "completed"
    assert status_items[0]["chunk_count"] >= 1


def test_bulk_upload_10_documents_simultaneously(client, admin_headers):
    files = [
        ("files", (f"circular_{i}.txt", f"Section {i}.1 Circular {i} states unique rule code RULE-{i}-2026.".encode(), "text/plain"))
        for i in range(10)
    ]
    res = client.post("/api/v1/documents/bulk-upload", headers=admin_headers, files=files)
    assert res.status_code == 202
    data = res.json()
    assert data["total_submitted"] == 10
    assert data["accepted_count"] == 10
    assert data["rejected_count"] == 0

    doc_ids = [item["document_id"] for item in data["items"]]
    status_res = client.post("/api/v1/documents/bulk/status", json={"document_ids": doc_ids})
    assert status_res.status_code == 200
    statuses = status_res.json()
    assert len(statuses) == 10
    assert all(s["processing_status"] == "indexed" and s["stage"] == "completed" for s in statuses)


def test_bulk_upload_50_documents_batch_and_limit(client, admin_headers):
    files_50 = [
        ("files", (f"doc_{i}.txt", f"Policy batch document number {i} with unique identifier BATCH50-{i}.".encode(), "text/plain"))
        for i in range(50)
    ]
    res = client.post("/api/v1/documents/bulk-upload", headers=admin_headers, files=files_50)
    assert res.status_code == 202
    data = res.json()
    assert data["total_submitted"] == 50
    assert data["accepted_count"] == 50
    assert data["rejected_count"] == 0

    # 51 files should be rejected cleanly with 400
    files_51 = files_50 + [("files", ("doc_51.txt", b"Extra file 51.", "text/plain"))]
    res_over = client.post("/api/v1/documents/bulk-upload", headers=admin_headers, files=files_51)
    assert res_over.status_code == 400


def test_bulk_upload_duplicates_and_unsupported_isolated(client, admin_headers):
    dup_bytes = b"Section 2.1 Identical regulation text for duplicate detection."
    valid_bytes = b"Section 3.1 Valid examination regulation text for batch isolation."

    files = [
        ("files", ("valid_first.txt", dup_bytes, "text/plain")),
        ("files", ("duplicate_in_batch.txt", dup_bytes, "text/plain")),
        ("files", ("malware.exe", b"MZ-binary", "application/octet-stream")),
        ("files", ("valid_second.txt", valid_bytes, "text/plain")),
    ]
    res = client.post("/api/v1/documents/bulk-upload", headers=admin_headers, files=files)
    assert res.status_code == 202
    data = res.json()
    assert data["total_submitted"] == 4
    assert data["accepted_count"] == 2
    assert data["rejected_count"] == 2

    assert data["items"][0]["status"] == "queued"
    assert data["items"][1]["status"] == "duplicate"
    assert data["items"][1]["stage"] == "failed"
    assert data["items"][2]["status"] == "failed"
    assert "Unsupported file type" in data["items"][2]["error"]
    assert data["items"][3]["status"] == "queued"

    # Second upload of an already-indexed file should also be flagged as duplicate
    res_again = client.post(
        "/api/v1/documents/bulk-upload",
        headers=admin_headers,
        files=[("files", ("valid_second_again.txt", valid_bytes, "text/plain"))],
    )
    assert res_again.status_code == 202
    again_data = res_again.json()
    assert again_data["accepted_count"] == 0
    assert again_data["rejected_count"] == 1
    assert again_data["items"][0]["status"] == "duplicate"


def test_retry_failed_document_single_and_bulk(client, admin_headers, db_session):
    res = client.post(
        "/api/v1/documents/bulk-upload",
        headers=admin_headers,
        files=[("files", ("retry_doc.txt", b"Section 4.1 Library fine is 5 rupees per day.", "text/plain"))],
    )
    assert res.status_code == 202
    doc_id = res.json()["items"][0]["document_id"]

    # Simulate failure and clear chunks
    doc = db_session.query(Document).filter(Document.id == doc_id).first()
    db_session.query(DocumentChunk).filter(DocumentChunk.document_id == doc_id).delete()
    doc.processing_status = "failed"
    doc.chunk_count = 0
    doc.error_message = "Simulated transient failure"
    db_session.commit()

    # Single retry queues background processing and returns pending; status check confirms indexed
    retry_res = client.post(f"/api/v1/documents/{doc_id}/retry", headers=admin_headers)
    assert retry_res.status_code == 202
    assert retry_res.json()["stage"] == "pending"

    single_status = client.get(f"/api/v1/documents/{doc_id}/status")
    assert single_status.status_code == 200
    assert single_status.json()["processing_status"] == "indexed"
    assert single_status.json()["stage"] == "completed"
    assert single_status.json()["chunk_count"] >= 1

    # Simulate failure again and test bulk retry
    doc = db_session.query(Document).filter(Document.id == doc_id).first()
    db_session.query(DocumentChunk).filter(DocumentChunk.document_id == doc_id).delete()
    doc.processing_status = "failed"
    doc.chunk_count = 0
    db_session.commit()

    bulk_retry = client.post(
        "/api/v1/documents/bulk/retry",
        headers=admin_headers,
        json={"document_ids": [doc_id]},
    )
    assert bulk_retry.status_code == 202
    assert bulk_retry.json()["accepted_count"] == 1

    status_res = client.post("/api/v1/documents/bulk/status", json={"document_ids": [doc_id]})
    assert status_res.json()[0]["processing_status"] == "indexed"


def test_multi_document_rag_query_after_bulk_upload(client, admin_headers, student_headers):
    doc_a = b"Section 1.2 Attendance Rule: Minimum 75 percent attendance is mandatory for campus placement eligibility."
    doc_b = b"Section 2.4 Backlog Policy: Students with at most 1 active backlog may attend Tier-2 placement drives."

    upload_res = client.post(
        "/api/v1/documents/bulk-upload",
        headers=admin_headers,
        files=[
            ("files", ("attendance_2026.txt", doc_a, "text/plain")),
            ("files", ("placement_2026.txt", doc_b, "text/plain")),
        ],
        data={
            "metadata_json": json.dumps([
                {"title": "Attendance Policy 2026", "document_category": "academic_regulations", "academic_year": "2025-2026"},
                {"title": "Placement Policy 2026", "document_category": "placements", "academic_year": "2025-2026"},
            ])
        },
    )
    assert upload_res.status_code == 202
    assert upload_res.json()["accepted_count"] == 2

    chat_res = client.post(
        "/api/v1/chat",
        headers=student_headers,
        json={"message": "What is the attendance requirement and active backlog limit for placement drives?"},
    )
    assert chat_res.status_code == 200
    chat_data = chat_res.json()
    assert chat_data["answer_status"] == "grounded"
    cited_titles = {c["document_title"] for c in chat_data["citations"]}
    assert "Attendance Policy 2026" in cited_titles
    assert "Placement Policy 2026" in cited_titles


def test_bulk_upload_7_documents_simultaneously(client, admin_headers):
    files = [
        ("files", (f"seven_doc_{i}.txt", f"Circular {i}: Mandatory rule code SEV-{i}-2026.".encode(), "text/plain"))
        for i in range(7)
    ]
    res = client.post("/api/v1/documents/bulk-upload", headers=admin_headers, files=files)
    assert res.status_code == 202
    data = res.json()
    assert data["total_submitted"] == 7
    assert data["accepted_count"] == 7

    doc_ids = [item["document_id"] for item in data["items"]]
    status_res = client.post("/api/v1/documents/bulk/status", json={"document_ids": doc_ids})
    assert status_res.status_code == 200
    assert all(s["stage"] == "completed" and s["processing_status"] == "indexed" for s in status_res.json())


def test_corrupted_pdf_fails_cleanly_without_corrupting_batch(client, admin_headers):
    files = [
        ("files", ("corrupted.pdf", b"%PDF-1.4\nnot-a-valid-pdf-body", "application/pdf")),
        ("files", ("healthy.txt", b"Section 1.1 Valid policy content.", "text/plain")),
    ]
    res = client.post("/api/v1/documents/bulk-upload", headers=admin_headers, files=files)
    assert res.status_code == 202
    doc_ids = [item["document_id"] for item in res.json()["items"]]

    status_res = client.post("/api/v1/documents/bulk/status", json={"document_ids": doc_ids})
    assert status_res.status_code == 200
    statuses = status_res.json()
    assert statuses[0]["processing_status"] == "failed"
    assert statuses[0]["stage"] == "failed"
    assert statuses[0]["chunk_count"] == 0
    assert statuses[0]["error_message"]
    assert statuses[1]["processing_status"] == "indexed"
    assert statuses[1]["stage"] == "completed"


def test_scanned_pdf_ocr_and_income_certificate_rag(client, admin_headers, student_headers):
    import pymupdf

    # Render an image-only PDF (zero selectable text) containing certificate fields
    src_doc = pymupdf.open()
    src_page = src_doc.new_page(width=800, height=500)
    lines = [
        "GOVERNMENT OF KARNATAKA",
        "INCOME AND CASTE CERTIFICATE",
        "Annual Family Income: Rs. 84,000",
        "Financial Year: 2025-2026",
        "Date of Issue: 18/07/2025",
        "Issuing Authority: Tahsildar, Yelahanka Taluk",
    ]
    y = 60
    for ln in lines:
        src_page.insert_text((50, y), ln, fontsize=18)
        y += 45
    pix = src_page.get_pixmap(dpi=150)
    img_bytes = pix.tobytes("png")
    src_doc.close()

    scanned_doc = pymupdf.open()
    scanned_page = scanned_doc.new_page(width=800, height=500)
    scanned_page.insert_image(scanned_page.rect, stream=img_bytes)
    scanned_pdf_bytes = scanned_doc.tobytes()
    scanned_doc.close()

    up_res = client.post(
        "/api/v1/documents/bulk-upload",
        headers=admin_headers,
        files=[("files", ("income_cert_scan.pdf", scanned_pdf_bytes, "application/pdf"))],
        data={"metadata_json": json.dumps([{"title": "Income Certificate Scan", "document_category": "general"}])},
    )
    assert up_res.status_code == 202
    doc_id = up_res.json()["items"][0]["document_id"]

    st = client.get(f"/api/v1/documents/{doc_id}/status").json()
    assert st["processing_status"] == "indexed"
    assert st["chunk_count"] >= 1

    # Verify chunks endpoint requires auth and returns OCR-extracted values
    assert client.get(f"/api/v1/documents/{doc_id}/chunks").status_code == 401
    chunks_res = client.get(f"/api/v1/documents/{doc_id}/chunks", headers=student_headers)
    assert chunks_res.status_code == 200
    chunk_text = chunks_res.json()[0]["content"]
    assert "84,000" in chunk_text or "84000" in chunk_text

    # Ask certificate questions + unanswerable question
    for q, expected_sub in [
        ("What is the income mentioned in this document?", "84"),
        ("What is the exact annual income?", "84"),
        ("Which financial year does the certificate belong to?", "2025-2026"),
        ("When was the certificate issued?", "18/07/2025"),
        ("Who issued this certificate?", "Tahsildar"),
    ]:
        chat_res = client.post("/api/v1/chat", headers=student_headers, json={"message": q})
        assert chat_res.status_code == 200
        body = chat_res.json()
        assert body["answer_status"] == "grounded", f"Unexpected abstention for '{q}': {body}"
        assert expected_sub.lower() in body["answer"].lower(), f"Missing '{expected_sub}' in '{body['answer']}'"

    # Unanswerable query still abstains
    abstain_res = client.post(
        "/api/v1/chat",
        headers=student_headers,
        json={"message": "What is the helicopter landing fee on campus?"},
    )
    assert abstain_res.status_code == 200
    assert abstain_res.json()["answer_status"] == "unsupported"


def test_placement_cgpa_and_backlog_multi_doc_rag(client, admin_headers, student_headers):
    up = client.post(
        "/api/v1/documents/bulk-upload",
        headers=admin_headers,
        files=[
            ("files", ("placement_rules.txt", b"Section 1.1 Placement Eligibility: Minimum 7.0 CGPA and at most 1 active backlog allowed.", "text/plain")),
            ("files", ("academic_regs.txt", b"Section 2.2 Academic Standing: Students with 7.5 CGPA meet good academic standing and minimum 5.0 CGPA to pass.", "text/plain")),
        ],
        data={
            "metadata_json": json.dumps([
                {"title": "Placement Policy 2026", "document_category": "placements"},
                {"title": "Academic Regulations 2026", "document_category": "academic_regulations"},
            ])
        },
    )
    assert up.status_code == 202

    res = client.post(
        "/api/v1/chat",
        headers=student_headers,
        json={"message": "Am I eligible for placements with a 7.5 CGPA and one backlog?"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["answer_status"] == "grounded"
    titles = {c["document_title"] for c in data["citations"]}
    assert "Placement Policy 2026" in titles
    assert "Academic Regulations 2026" in titles


def test_groq_llm_provider_fallback(monkeypatch):
    from app.agents.reasoning import ReasoningAgent
    from app.core.config import settings

    class DummyResponse:
        status_code = 200
        def json(self):
            return {"choices": [{"message": {"content": "Annual income is Rs. 84,000 per Income Certificate (Page 1)."}}]}

    class DummyClient:
        def __init__(self, *args, **kwargs):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def post(self, url, headers=None, json=None):
            assert "api.groq.com" in url
            return DummyResponse()

    monkeypatch.setattr(settings, "AI_PROVIDER", "groq")
    monkeypatch.setattr(settings, "GROQ_API_KEY", "gsk_test_dummy")
    monkeypatch.setattr("app.agents.reasoning.httpx.Client", DummyClient)

    out = ReasoningAgent.execute({
        "query": "What is the income mentioned in this document?",
        "evidences": [{
            "document_title": "Income Certificate",
            "page_number": 1,
            "section_title": "General",
            "academic_year": "2025-2026",
            "content": "Annual Income: Rs. 84,000",
        }],
        "reasoning_steps": [],
    })
    assert "84,000" in out["reasoning_summary"]
    assert any("groq:" in s for s in out["reasoning_steps"])
