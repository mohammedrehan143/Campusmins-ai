from app.agents.understanding import QueryUnderstandingAgent
from app.agents.planner import QueryPlanningAgent
from app.agents.verification import VerificationAgent
from app.agents.graph import CampusMindAgentWorkflow
from app.database.models import Document, DocumentChunk

def test_query_understanding_multihop():
    state = {
        "query": "Am I eligible for campus placement if my attendance is 72% and I have one backlog?",
        "reasoning_steps": []
    }
    res = QueryUnderstandingAgent.execute(state)
    assert res["is_multi_hop"] is True
    assert "attendance" in res["entities"]
    assert "placement" in res["entities"]

def test_query_planner_subqueries():
    state = {
        "query": "Am I eligible for campus placement if my attendance is 72% and I have one backlog?",
        "is_multi_hop": True,
        "reasoning_steps": []
    }
    res = QueryPlanningAgent.execute(state)
    assert len(res["sub_queries"]) >= 2

def test_honest_abstention_when_no_evidence():
    state = {
        "query": "What is the fee for landing a helicopter on the football field?",
        "evidences": [],
        "reasoning_summary": "",
        "reasoning_steps": []
    }
    res = VerificationAgent.execute(state)
    assert res["verification_passed"] is False
    assert res["answer_status"] == "unsupported"
    assert "I couldn't find sufficient information" in res["final_answer"]

def test_full_agent_workflow(db_session):
    # Seed a test indexed document and chunk
    doc = Document(
        id="doc-reg-1",
        title="Academic Regulations 2026",
        filename="regs.pdf",
        file_type="pdf",
        storage_path="/tmp/regs.pdf",
        document_category="academic_regulations",
        academic_year="2025-2026",
        version="1.0",
        status="active",
        processing_status="indexed",
        checksum="chk123",
        page_count=20,
        chunk_count=1
    )
    from app.ingestion.embedder import EmbeddingGenerator
    emb = EmbeddingGenerator().generate_embedding("Section 4.1 Attendance. Students must maintain 75% attendance.")
    chunk = DocumentChunk(
        id="chunk-reg-1",
        document_id="doc-reg-1",
        content="Section 4.1 Attendance. Students must maintain 75% attendance for semester exam eligibility.",
        chunk_index=0,
        page_number=14,
        section_title="Section 4.1 Attendance",
        embedding=emb
    )
    db_session.add_all([doc, chunk])
    db_session.commit()

    workflow = CampusMindAgentWorkflow(db_session)
    result = workflow.run(query="What is the minimum attendance requirement?")
    assert result["verification_passed"] is True
    assert result["answer_status"] == "grounded"
    assert len(result["citations"]) >= 1
    assert result["citations"][0]["page_number"] == 14
    assert result["citations"][0]["document_title"] == "Academic Regulations 2026"
