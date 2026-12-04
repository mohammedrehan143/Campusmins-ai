from app.database.models import Document, DocumentChunk
from app.ingestion.embedder import EmbeddingGenerator

def test_chat_api_end_to_end(client, student_headers, db_session):
    # Seed document
    doc = Document(
        id="doc-place-1",
        title="Placement Policy 2026",
        filename="placement.pdf",
        file_type="pdf",
        storage_path="/tmp/placement.pdf",
        document_category="placements",
        academic_year="2025-2026",
        version="1.0",
        status="active",
        processing_status="indexed",
        checksum="chkplace",
        page_count=15,
        chunk_count=1
    )
    emb = EmbeddingGenerator().generate_embedding("Section 3. Eligibility Criteria. Students can participate in campus placements with at most 1 active backlog.")
    chunk = DocumentChunk(
        id="chunk-place-1",
        document_id="doc-place-1",
        content="Section 3. Eligibility Criteria. Students can participate in campus placements with at most 1 active backlog provided attendance >= 75%.",
        chunk_index=0,
        page_number=12,
        section_title="Section 3 Eligibility",
        embedding=emb
    )
    db_session.add_all([doc, chunk])
    db_session.commit()

    # Query chat API
    payload = {
        "message": "Can I sit for placement drives with 1 active backlog?",
        "academic_year": "2025-2026"
    }
    res = client.post("/api/v1/chat", json=payload, headers=student_headers)
    assert res.status_code == 200
    data = res.json()
    assert "conversation_id" in data
    assert "citations" in data
    assert len(data["citations"]) >= 1
    assert data["citations"][0]["document_title"] == "Placement Policy 2026"
    assert data["citations"][0]["page_number"] == 12

    # Submit feedback on this message
    msg_id = data["message_id"]
    fb_payload = {
        "message_id": msg_id,
        "rating": 5,
        "comment": "Accurate page citation and clear answer!"
    }
    fb_res = client.post("/api/v1/feedback", json=fb_payload, headers=student_headers)
    assert fb_res.status_code == 201
    assert fb_res.json()["rating"] == 5

def test_unsupported_query_abstains(client, student_headers):
    payload = {
        "message": "Can I land a hot air balloon on the college terrace?"
    }
    res = client.post("/api/v1/chat", json=payload, headers=student_headers)
    assert res.status_code == 200
    data = res.json()
    assert data["answer_status"] == "unsupported"
    assert "not available" in data["answer"].lower() or "couldn't find" in data["answer"].lower()
    assert len(data["citations"]) == 0


def test_document_upload_duplicate_and_failed_retry(client, admin_headers, db_session):
    file_bytes = b"Section 1.1 Minimum attendance is 75 percent for all students."

    res1 = client.post(
        "/api/v1/documents/upload",
        headers=admin_headers,
        files={"file": ("attendance_policy.txt", file_bytes, "text/plain")},
        data={"title": "Attendance Policy 2026", "document_category": "academic_regulations"},
    )
    assert res1.status_code == 202
    doc_data = res1.json()
    assert doc_data["processing_status"] == "indexed"
    assert doc_data["chunk_count"] >= 1

    # Re-uploading an already-indexed duplicate returns 409 Conflict
    res_dup = client.post(
        "/api/v1/documents/upload",
        headers=admin_headers,
        files={"file": ("attendance_policy.txt", file_bytes, "text/plain")},
        data={"title": "Attendance Policy 2026", "document_category": "academic_regulations"},
    )
    assert res_dup.status_code == 409

    # Simulate a failed previous upload with the same checksum: retry should succeed
    doc = db_session.query(Document).filter(Document.id == doc_data["id"]).first()
    doc.processing_status = "failed"
    doc.chunk_count = 0
    db_session.commit()

    res_retry = client.post(
        "/api/v1/documents/upload",
        headers=admin_headers,
        files={"file": ("attendance_policy.txt", file_bytes, "text/plain")},
        data={"title": "Attendance Policy 2026", "document_category": "academic_regulations"},
    )
    assert res_retry.status_code == 202
    assert res_retry.json()["processing_status"] == "indexed"
    assert res_retry.json()["chunk_count"] >= 1
