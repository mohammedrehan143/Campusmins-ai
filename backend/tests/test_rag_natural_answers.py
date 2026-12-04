import pytest
from app.agents.graph import CampusMindAgentWorkflow
from app.agents.retrieval_worker import RetrievalWorkerAgent
from app.database.models import Document, DocumentChunk, KnowledgeGap
from app.ingestion.embedder import EmbeddingGenerator


def _seed_doc(db_session, doc_id, title, filename, category, year, page, section, content):
    doc = Document(
        id=doc_id,
        title=title,
        filename=filename,
        file_type="pdf",
        storage_path=f"/tmp/{filename}",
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
    db_session.commit()


def test_simple_factual_questions_produce_concise_natural_answers(db_session):
    _seed_doc(
        db_session,
        "doc-att",
        "Academic Regulations",
        "Academic_Regulations.pdf",
        "academic_regulations",
        "2025-2026",
        4,
        "Attendance",
        "The minimum required attendance is 75%, according to the applicable BMSIT academic regulations.",
    )
    _seed_doc(
        db_session,
        "doc-aiml",
        "AIML Department Profile",
        "AIML_Department.pdf",
        "departments",
        "2025-2026",
        2,
        "Leadership & Sections",
        "The Head of the AIML Department is Dr. Anupama H.S. There are 3 sections in AIML for the 2025-2026 academic year.",
    )
    _seed_doc(
        db_session,
        "doc-cse",
        "CSE Timetable",
        "CSE_Timetable.pdf",
        "academic_calendar",
        "2025-2026",
        1,
        "CSE Sections",
        "There are 4 sections in CSE for the 2025-2026 academic year.",
    )
    _seed_doc(
        db_session,
        "doc-exam",
        "Examination Guidelines",
        "Exam_Guidelines.pdf",
        "examination",
        "2025-2026",
        7,
        "Examination Eligibility",
        "Students must maintain at least 75% attendance and clear CIE minimum marks of 40% to be eligible for Semester End Examinations.",
    )

    workflow = CampusMindAgentWorkflow(db_session)

    # 1. Simple attendance percentage
    r_att = workflow.run(query="What is the minimum attendance percentage?")
    assert r_att["verification_passed"] is True
    assert "75%" in r_att["final_answer"]
    assert not r_att["final_answer"].startswith("- ")
    assert "(Source: Academic Regulations, Page 4)." in r_att["final_answer"]
    assert r_att["citations"][0]["page_number"] == 4

    # 2. Simple department HOD
    r_hod = workflow.run(query="Who is the HOD of AIML?")
    assert r_hod["verification_passed"] is True
    assert "Anupama" in r_hod["final_answer"]
    assert not r_hod["final_answer"].startswith("- ")

    # 3. Number of sections in AIML
    r_aiml_sec = workflow.run(query="How many sections are there in AIML?")
    assert r_aiml_sec["verification_passed"] is True
    assert "3" in r_aiml_sec["final_answer"]

    # 4. Number of sections in CSE
    r_cse_sec = workflow.run(query="How many sections are there in CSE?")
    assert r_cse_sec["verification_passed"] is True
    assert "4" in r_cse_sec["final_answer"]

    # 5. Examination eligibility
    r_exam = workflow.run(query="What are the examination eligibility conditions?")
    assert r_exam["verification_passed"] is True
    assert "75%" in r_exam["final_answer"]
    assert "40%" in r_exam["final_answer"]


def test_cross_document_and_conflicting_and_followup(db_session):
    _seed_doc(
        db_session,
        "doc-att-old",
        "Student Handbook 2023",
        "Handbook_2023.pdf",
        "academic_regulations",
        "2023-2024",
        5,
        "Attendance",
        "Minimum attendance of 70% is required for semester examinations.",
    )
    _seed_doc(
        db_session,
        "doc-att-new",
        "Academic Regulations 2026",
        "Regulations_2026.pdf",
        "academic_regulations",
        "2025-2026",
        14,
        "Attendance",
        "Minimum mandatory aggregate attendance of 75% is required for semester examinations.",
    )
    _seed_doc(
        db_session,
        "doc-place",
        "Placement Policy",
        "Placement_Policy.pdf",
        "placements",
        "2025-2026",
        3,
        "Eligibility",
        "Students must have zero active backlogs and at least 75% attendance to participate in campus placements.",
    )

    workflow = CampusMindAgentWorkflow(db_session)

    # 6 & 7. Multi-condition / cross-document
    r_multi = workflow.run(query="Explain placement eligibility and attendance conditions.")
    assert r_multi["verification_passed"] is True
    assert "75%" in r_multi["final_answer"]

    # 8. Conflicting document values
    r_conflict = workflow.run(query="What is the minimum attendance requirement?")
    assert r_conflict["answer_status"] == "conflicting"
    assert r_conflict["policy_conflicts"]

    # 11. Follow-up question with conversation history
    r_follow = workflow.run(
        query="What about backlogs for it?",
        conversation_history=[{"role": "user", "content": "Explain campus placement eligibility"}],
    )
    assert r_follow["verification_passed"] is True
    assert "backlog" in r_follow["final_answer"].lower()


def test_knowledge_gap_created_for_missing_info_but_not_greeting_or_error(client, student_headers, db_session, monkeypatch):
    # 9. Missing information creates KnowledgeGap and notifies admin
    res_missing = client.post(
        "/api/v1/chat",
        headers=student_headers,
        json={"message": "Does the college provide international student exchange funding?"},
    )
    assert res_missing.status_code == 200
    data = res_missing.json()
    assert data["answer_status"] == "unsupported"
    assert "forwarded" in data["answer"].lower() and "administrator" in data["answer"].lower()

    gaps = db_session.query(KnowledgeGap).all()
    assert len(gaps) == 1
    assert gaps[0].status == "pending"
    assert gaps[0].admin_notified is True

    # 10. Casual greeting does NOT create a KnowledgeGap
    res_hi = client.post("/api/v1/chat", headers=student_headers, json={"message": "Hello!"})
    assert res_hi.status_code == 200
    assert db_session.query(KnowledgeGap).count() == 1

    # 12. Technical retrieval failure does NOT create a KnowledgeGap
    def fail_retrieve(*_args, **_kwargs):
        raise RuntimeError("Simulated DB connection timeout")

    monkeypatch.setattr("app.retrieval.hybrid_engine.HybridRetrievalEngine.retrieve", fail_retrieve)
    res_err = client.post(
        "/api/v1/chat",
        headers=student_headers,
        json={"message": "What is the hostel curfew time?"},
    )
    assert res_err.status_code == 200
    assert res_err.json()["answer_status"] == "retrieval_error"
    assert db_session.query(KnowledgeGap).count() == 1
