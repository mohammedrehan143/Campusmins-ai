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
