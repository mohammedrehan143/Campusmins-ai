import uuid
from datetime import date
from app.agents.graph import CampusMindAgentWorkflow
from app.database.models import Document, DocumentChunk, Profile
from app.security.jwt import create_access_token


def _ensure_profile(db_session, user_id: str, email: str, role: str):
    existing = db_session.query(Profile).filter(Profile.id == user_id).first()
    if not existing:
        db_session.add(Profile(id=user_id, email=email, full_name=role.title(), role=role))
        db_session.commit()


def _faculty_headers(db_session):
    uid = "a0000000-0000-0000-0000-000000000005"
    _ensure_profile(db_session, uid, "faculty_test@campusmind.edu", "faculty")
    token = create_access_token({"sub": uid, "role": "faculty"})
    return {"Authorization": f"Bearer {token}"}


def _admin_headers(db_session):
    uid = "a0000000-0000-0000-0000-000000000001"
    _ensure_profile(db_session, uid, "admin_test@campusmind.edu", "super_admin")
    token = create_access_token({"sub": uid, "role": "super_admin"})
    return {"Authorization": f"Bearer {token}"}


def test_casual_greeting_returns_natural_response(db_session):
    workflow = CampusMindAgentWorkflow(db_session)
    out = workflow.run("Hello CampusMind!")
    assert out["intent"] == "conversational"
    assert out["verification_passed"] is True
    assert "CampusMind AI" in out["final_answer"]
    assert out["citations"] == []


def test_followup_question_uses_conversation_history(db_session):
    doc = Document(
        id=str(uuid.uuid4()),
        title="BMSIT Attendance Policy 2026",
        filename="bmsit_attendance_2026.pdf",
        file_type="pdf",
        storage_path="local/bmsit_attendance_2026.pdf",
        document_category="academic_regulations",
        academic_year="2025-2026",
        version="1.0",
        status="active",
        processing_status="indexed",
        checksum=uuid.uuid4().hex,
        chunk_count=1,
        page_count=1,
    )
    db_session.add(doc)
    db_session.add(
        DocumentChunk(
            id=str(uuid.uuid4()),
            document_id=doc.id,
            content="Students must maintain a minimum of 75% attendance. Medical condonation up to 10% requires a valid certificate.",
            chunk_index=0,
            page_number=2,
            section_title="Attendance Rules",
            token_count=20,
            embedding=[0.1] * 768,
        )
    )
    db_session.commit()

    workflow = CampusMindAgentWorkflow(db_session)
    out = workflow.run(
        "What about medical condonation for that?",
        conversation_history=[{"role": "user", "content": "What is the minimum attendance rule?"}],
    )
    assert "75%" in out["final_answer"] or "10%" in out["final_answer"] or out["evidences"]


def test_knowledge_categories_and_url_domain_guard(client, db_session):
    res = client.get("/api/v1/documents/categories")
    assert res.status_code == 200
    cats = res.json()
    ids = {c["id"] for c in cats}
    assert {"college_profile", "academic_regulations", "examination", "placements", "circulars"}.issubset(ids)

    # Non-bmsit.ac.in URL must be rejected
    bad = client.post(
        "/api/v1/documents/ingest-url",
        headers=_faculty_headers(db_session),
        data={"url": "https://example.com/notice.pdf", "title": "External"},
    )
    assert bad.status_code == 400


def test_policy_comparison_identifies_added_removed_modified_and_newer(client, db_session):
    doc_old = Document(
        id=str(uuid.uuid4()),
        title="Attendance Circular 2024",
        filename="att_2024.pdf",
        file_type="pdf",
        storage_path="local/att_2024.pdf",
        document_category="academic_regulations",
        academic_year="2024-2025",
        version="1.0",
        effective_date=date(2024, 8, 1),
        status="active",
        processing_status="indexed",
        checksum=uuid.uuid4().hex,
        chunk_count=1,
        page_count=1,
    )
    doc_new = Document(
        id=str(uuid.uuid4()),
        title="Attendance Circular 2026",
        filename="att_2026.pdf",
        file_type="pdf",
        storage_path="local/att_2026.pdf",
        document_category="academic_regulations",
        academic_year="2025-2026",
        version="2.0",
        effective_date=date(2026, 1, 15),
        status="active",
        processing_status="indexed",
        checksum=uuid.uuid4().hex,
        chunk_count=1,
        page_count=1,
    )
    db_session.add_all([doc_old, doc_new])
    db_session.add_all([
        DocumentChunk(
            id=str(uuid.uuid4()),
            document_id=doc_old.id,
            content="Minimum 75% attendance is mandatory. Backlog limit is 2 active backlogs.",
            chunk_index=0,
            page_number=1,
            section_title="Clause 1",
            token_count=15,
            embedding=[0.1] * 768,
        ),
        DocumentChunk(
            id=str(uuid.uuid4()),
            document_id=doc_new.id,
            content="Minimum 80% attendance is mandatory. Condonation fee is Rs. 500.",
            chunk_index=0,
            page_number=2,
            section_title="Clause 1",
            token_count=15,
            embedding=[0.1] * 768,
        ),
    ])
    db_session.commit()

    res = client.post(
        "/api/v1/policies/compare",
        json={"document_id_a": doc_old.id, "document_id_b": doc_new.id},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["has_conflicts"] is True
    assert data["newer_document"] == "document_b"
    assert len(data["modified_rules"]) >= 1
    assert len(data["added_rules"]) >= 1
    assert len(data["removed_rules"]) >= 1
    assert data["citations_a"][0]["filename"] == "att_2024.pdf"
    assert data["citations_b"][0]["filename"] == "att_2026.pdf"


def test_evaluation_compare_all_three_pipelines(client, db_session):
    res = client.post(
        "/api/v1/evaluation/compare-pipelines",
        headers=_admin_headers(db_session),
        json={"dataset_name": "nonexistent_fallback.json", "sample_size": 3},
    )
    assert res.status_code == 200
    runs = res.json()
    assert [r["pipeline_type"] for r in runs] == ["vector_only", "hybrid_basic", "hybrid_agentic"]
    for r in runs:
        assert r["metrics"]["measured"] is True
        assert "accuracy" in r["metrics"]
        assert "citation_precision" in r["metrics"]
        assert "abstention_quality" in r["metrics"]
