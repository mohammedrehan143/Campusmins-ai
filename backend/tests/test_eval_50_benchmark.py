import json
import os
from app.api.v1.endpoints.evaluation import _run_single_pipeline
from app.database.models import Document, DocumentChunk
from app.ingestion.embedder import EmbeddingGenerator


def _seed_doc(db_session, doc_id, title, category, year, page, section, content):
    doc = Document(
        id=doc_id,
        title=title,
        filename=f"{doc_id}.pdf",
        file_type="pdf",
        storage_path=f"/tmp/{doc_id}.pdf",
        document_category=category,
        academic_year=year,
        version="1.0",
        status="active",
        processing_status="indexed",
        checksum=f"chk-{doc_id}",
        page_count=10,
        chunk_count=1,
    )
    emb = EmbeddingGenerator().generate_embedding(content)
    chunk = DocumentChunk(
        id=f"chunk-{doc_id}",
        document_id=doc_id,
        content=content,
        chunk_index=0,
        page_number=page,
        section_title=section,
        embedding=emb,
    )
    db_session.add_all([doc, chunk])


def test_50_question_document_evaluation_and_admin_reprocess(client, admin_headers, db_session):
    _seed_doc(
        db_session, "doc-reg-2026", "Academic Regulations 2026", "academic_regulations", "2025-2026", 14, "Attendance",
        "Minimum mandatory aggregate attendance of 75% is required to be eligible for semester examinations. "
        "Medical condonation may cover 65% to 74% attendance with medical certificate. Students below 65% face detention. "
        "NSS and NCMC are non-credit mandatory courses required for degree completion.",
    )
    _seed_doc(
        db_session, "doc-reg-2023", "Student Handbook 2023", "academic_regulations", "2023-2024", 5, "Attendance",
        "Minimum attendance of 70% is required for semester examinations.",
    )
    _seed_doc(
        db_session, "doc-exam", "Examination Guidelines", "examination", "2025-2026", 4, "CIE & SEE Assessment",
        "Students must score minimum CIE marks of 40% to be eligible for SEE. Maximum CIE marks: 50 marks | Minimum SEE passing marks: 35%. "
        "Students who fail a subject may register for supplementary examination. Revaluation and photocopy applications must be submitted within 5 days.",
    )
    _seed_doc(
        db_session, "doc-place", "Placement Policy 2026", "placements", "2025-2026", 3, "Eligibility",
        "Students must have at least 7.0 CGPA and zero active backlogs to participate in campus placements.",
    )
    _seed_doc(
        db_session, "doc-hostel", "Hostel Regulations", "hostel", "2025-2026", 2, "Allocation & Curfew",
        "Hostel room allocation prioritizes first-year students and distance from campus. All hostel residents must return before 8:30 PM.",
    )
    _seed_doc(
        db_session, "doc-fee", "Fee Payment Circular", "administrative", "2025-2026", 1, "Fee Schedule",
        "The tuition fee payment deadline is 15/08/2025. Missing the deadline incurs a Rs. 500 late fee. Fee Table: COMEDK Tuition Fee | Rs. 2,40,000.",
    )
    _seed_doc(
        db_session, "doc-lib", "Library Borrowing Rules", "library", "2025-2026", 2, "Borrowing",
        "Undergraduate students may borrow up to 4 books for 14 days. Returning a book late incurs a fine of Rs. 5 per day.",
    )
    _seed_doc(
        db_session, "doc-skill", "3Sem Skill Lab Circular", "circulars", "2025-2026", 1, "Skill Lab",
        "Attendance is mandatory for all scheduled Skill Lab sessions.",
    )
    _seed_doc(
        db_session, "doc-tt", "3rd Sem Timetable", "academic_calendar", "2025-2026", 1, "IA-1 & Rooms",
        "Course: Data Structures | IA-1 Date: 10/10/2026 | AIML Section A: Room 304.",
    )
    _seed_doc(
        db_session, "doc-aiml-sec", "AIML Section List", "departments", "2025-2026", 1, "AIML Sections",
        "There are 3 sections in 3rd sem AIML for 2025-2026.",
    )
    _seed_doc(
        db_session, "doc-cob", "Change of Branch Circular", "circulars", "2025-2026", 1, "Change of Branch",
        "Change of Branch requires at least 8.5 CGPA and zero backlogs.",
    )
    db_session.commit()

    dataset_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
        "evaluation", "datasets", "college_benchmark_50.json",
    )
    with open(dataset_path, "r", encoding="utf-8") as f:
        questions = json.load(f)
    assert len(questions) == 50

    run = _run_single_pipeline(db_session, questions, "college_benchmark_50.json", "hybrid_agentic")
    metrics = run.metrics
    print("BENCHMARK_50_METRICS:", json.dumps(metrics))

    assert run.total_questions == 50
    assert metrics["measured"] is True
    assert metrics["accuracy"] >= 0.70
    assert metrics["abstention_quality"] >= 0.85
    assert metrics["hallucination_rate"] <= 0.15

    # Verify Admin analytics & reprocess-failed endpoint
    analytics = client.get("/api/v1/admin/analytics", headers=admin_headers)
    assert analytics.status_code == 200
    body = analytics.json()
    assert "missing_embeddings" in body["documents"]
    assert "retrieval_success_rate" in body["conversations"]
    assert body["latest_evaluation"]["total_questions"] == 50

    reproc = client.post("/api/v1/admin/reprocess-failed", headers=admin_headers)
    assert reproc.status_code == 200
    assert "requeued_count" in reproc.json()
