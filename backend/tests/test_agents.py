from app.agents.understanding import QueryUnderstandingAgent
from app.agents.planner import QueryPlanningAgent
from app.agents.graph import CampusMindAgentWorkflow
from app.agents.verification import VerificationAgent
from app.agents.reasoning import ReasoningAgent
from app.agents.policy_checker import PolicyComparisonAgent
from app.core.config import settings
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
    assert "72%" in res["entities"]

def test_query_planner_subqueries():
    state = {
        "query": "Am I eligible for campus placement if my attendance is 72% and I have one backlog?",
        "is_multi_hop": True,
        "reasoning_steps": []
    }
    res = QueryPlanningAgent.execute(state)
    assert len(res["sub_queries"]) >= 2
    assert all(query["target_category"] is None for query in res["sub_queries"])


def test_context_builder_keeps_complete_chunks_and_respects_budget(monkeypatch):
    monkeypatch.setattr(settings, "RAG_CONTEXT_BUDGET_TOKENS", 512)
    monkeypatch.setattr(settings, "RAG_MAX_CONTEXT_CHUNKS", 10)
    evidence = []
    for index in (1, 2):
        evidence.append({
            "chunk_id": f"chunk-{index}",
            "document_id": f"doc-{index}",
            "document_title": f"Policy {index}",
            "document_version": "1.0",
            "document_category": "general",
            "academic_year": "2025-2026",
            "page_number": index,
            "section_title": "General",
            "content": f"Unique complete source sentence {index}. " + ("preserved text " * 180).rstrip(),
            "score": 1.0,
            "query_hits": 1,
        })

    context, selected = ReasoningAgent._build_context(evidence)
    assert len(selected) == 1
    assert selected[0]["evidence_ref"] == "E1"
    assert evidence[0]["content"] in context
    assert "..." not in context
    assert "chunk-2" not in context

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


def _verification_state(summary, query="What is the minimum attendance requirement?"):
    evidence = {
        "chunk_id": "chunk-attendance",
        "document_id": "doc-attendance",
        "document_title": "Academic Regulations 2026",
        "document_version": "1.0",
        "document_category": "academic_regulations",
        "academic_year": "2025-2026",
        "page_number": 14,
        "section_title": "Attendance Requirements",
        "content": "Every student must maintain a minimum mandatory aggregate attendance of 75% across all registered courses to be eligible for Semester End Examinations.",
        "score": 0.8,
        "evidence_ref": "E1",
    }
    return {
        "query": query,
        "evidences": [evidence],
        "context_evidences": [evidence],
        "reasoning_summary": summary,
        "reasoning_steps": [],
        "answer_status": "grounded",
    }


def test_verification_checks_numeric_claims_and_source_page():
    result = VerificationAgent.execute(_verification_state("Students need 75% aggregate attendance. [E1]"))
    assert result["verification_passed"] is True
    assert result["citations"][0]["document_title"] == "Academic Regulations 2026"
    assert result["citations"][0]["page_number"] == 14
    assert "[E1]" in result["reasoning_summary"]


def test_verification_rejects_unsupported_percentage():
    result = VerificationAgent.execute(_verification_state("Students need 80% attendance. [E1]"))
    assert result["verification_passed"] is False
    assert result["unsupported_claims"]
    assert result["citations"] == []


def test_verification_rejects_true_but_unrelated_retrieved_excerpt():
    state = _verification_state("Academic regulations require 75% attendance. [E1]", query="What is the helicopter landing fee on campus?")
    result = VerificationAgent.execute(state)
    assert result["verification_passed"] is False
    assert result["unsupported_claims"]


def test_exact_hostel_deadline_abstains_instead_of_reusing_unrelated_time():
    state = _verification_state(
        "The deadline is July 15. [E1]",
        query="What is the exact deadline for hostel applications?",
    )
    state["evidences"][0]["document_title"] = "Student Handbook 2024"
    state["evidences"][0]["section_title"] = "Hostel Regulations"
    state["evidences"][0]["content"] = "All hostel residents must return to campus before 8:30 PM."
    result = VerificationAgent.execute(state)
    assert result["verification_passed"] is False
    assert "does not specify an exact application deadline" in result["final_answer"]
    assert "July 15" not in result["final_answer"]


def test_emergency_year_range_is_not_mistaken_for_phone_number():
    state = _verification_state(
        "INSUFFICIENT_EVIDENCE",
        query="What is the exact emergency contact phone number?",
    )
    state["evidences"][0]["content"] = "Academic year 2025-2026. Attendance threshold is 75%."
    result = VerificationAgent.execute(state)
    assert result["verification_passed"] is False
    assert "emergency contact phone number" in result["final_answer"]


def test_attendance_conflict_ignores_duty_leave_and_medical_percentages():
    state = _verification_state(
        "A student with 70% attendance meets the older rule but not the current 75% rule. [E1] [E2]",
        query="Does a student with 70% attendance meet the sample attendance requirement?",
    )
    current = dict(state["evidences"][0])
    current.update({
        "document_id": "doc-current",
        "document_title": "Academic Regulations 2026",
        "academic_year": "2025-2026",
        "content": "Minimum mandatory aggregate attendance of 75% is required. Duty leave equivalence is capped at 10%.",
        "evidence_ref": "E1",
    })
    historical = dict(current)
    historical.update({
        "document_id": "doc-historical",
        "document_title": "Student Handbook 2024",
        "academic_year": "2023-2024",
        "content": "Minimum attendance of 70% is required. Medical condonation covers 60% to 69%.",
        "evidence_ref": "E2",
    })
    state.update({"evidences": [current, historical], "context_evidences": [current, historical]})

    result = PolicyComparisonAgent.execute(state)

    assert result["answer_status"] == "conflicting"
    description = result["policy_conflicts"][0]["description"]
    assert "70%" in description and "75%" in description and "Historical" in description
    assert "10%" not in description and "69%" not in description


def test_unrelated_query_does_not_receive_attendance_conflict_warning():
    state = _verification_state("The student portal provides examination services. [E1]", query="What student services are available through the portal?")
    historical = dict(state["evidences"][0])
    historical.update({
        "document_id": "doc-old",
        "document_title": "Student Handbook 2024",
        "academic_year": "2023-2024",
        "content": "Minimum attendance of 70% is required.",
    })
    state.update({"evidences": [state["evidences"][0], historical], "context_evidences": [state["evidences"][0], historical]})

    result = PolicyComparisonAgent.execute(state)

    assert result["policy_conflicts"] == []
    assert result["answer_status"] == "grounded"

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


def test_multitopic_summary_preserves_exact_citations_and_covers_all_topics():
    from app.agents.composer import ResponseComposerAgent

    query = "Give me a complete summary of the student policies, including attendance, placements, hostel rules and library services."
    evidences = [
        {
            "chunk_id": "c1",
            "document_id": "d1",
            "document_title": "26 library services borrowing rules",
            "document_version": "1.0",
            "document_category": "student_services",
            "academic_year": "2025-2026",
            "page_number": 1,
            "section_title": "Library Services",
            "content": (
                "Library Services - Borrowing Rules\n"
                "CampusMins AI – Synthetic Test Document\n"
                "Document ID: CM-SAMPLE-026 Category: Library Services\n"
                "Academic Year: 2025-2026 Version: 1.0\n"
                "Purpose and policy summary\n"
                "Registered students may borrow library books using their identity card. "
                "Reference materials may be restricted to in-library use."
            ),
            "score": 0.9,
            "evidence_ref": "E1",
        },
        {
            "chunk_id": "c2",
            "document_id": "d2",
            "document_title": "30 hostel and housing hostel application",
            "document_version": "1.0",
            "document_category": "campus_life",
            "academic_year": "2025-2026",
            "page_number": 1,
            "section_title": "Hostel Application",
            "content": (
                "Hostel and Housing - Hostel Application\n"
                "CampusMins AI – Synthetic Test Document\n"
                "Document ID: CM-SAMPLE-030 Category: Hostel and Housing\n"
                "Academic Year: 2025-2026 Version: 1.0\n"
                "Purpose and policy summary\n"
                "Hostel accommodation applications are submitted through the housing office during the notified application\nperiod. "
                "Allocation may consider availability, distance and published institutional criteria."
            ),
            "score": 0.88,
            "evidence_ref": "E2",
        },
        {
            "chunk_id": "c3",
            "document_id": "d3",
            "document_title": "01 academic regulations attendance requirements",
            "document_version": "1.0",
            "document_category": "academic_regulations",
            "academic_year": "2025-2026",
            "page_number": 1,
            "section_title": "Attendance Requirements",
            "content": (
                "Academic Regulations - Attendance Requirements\n"
                "CampusMins AI – Synthetic Test Document\n"
                "Document ID: CM-SAMPLE-001 Category: Academic Regulations\n"
                "Students should maintain at least 75% attendance in each course to be eligible for the regular end-semester examination."
            ),
            "score": 0.85,
            "evidence_ref": "E3",
        },
        {
            "chunk_id": "c4",
            "document_id": "d4",
            "document_title": "12 placement policy eligibility",
            "document_version": "1.0",
            "document_category": "placements",
            "academic_year": "2025-2026",
            "page_number": 1,
            "section_title": "Placement Eligibility",
            "content": (
                "CampusMins AI – Synthetic Test Document\n"
                "Document ID: CM-SAMPLE-012 Category: Placements\n"
                "Students must have zero active backlogs and at least 75% attendance to participate in campus placements."
            ),
            "score": 0.8,
            "evidence_ref": "E4",
        },
    ]

    summary = ReasoningAgent._deterministic_synthesis(query, evidences)
    assert "CampusMins AI – Synthetic Test Document" not in summary
    assert "75% attendance" in summary
    assert "zero active backlogs" in summary

    verified = VerificationAgent.execute({
        "query": query,
        "evidences": evidences,
        "context_evidences": evidences,
        "reasoning_summary": summary,
        "reasoning_steps": [],
        "answer_status": "grounded",
    })
    assert verified["verification_passed"] is True

    composed = ResponseComposerAgent.execute({
        **verified,
        "context_evidences": evidences,
        "policy_conflicts": [],
    })
    final_answer = composed["final_answer"]
    # Hostel sentence must cite hostel document, never library document
    for line in final_answer.splitlines():
        if "Hostel accommodation applications" in line:
            assert "30 hostel and housing hostel application" in line
            assert "26 library services borrowing rules" not in line
        if "zero active backlogs" in line:
            assert "12 placement policy eligibility" in line
            assert "26 library services borrowing rules" not in line


def test_verification_propagates_citation_across_sentences_in_same_bullet():
    evidence_a = {
        "chunk_id": "c1",
        "document_id": "d1",
        "document_title": "Doc A",
        "document_version": "1.0",
        "document_category": "general",
        "academic_year": "2025-2026",
        "page_number": 1,
        "section_title": "General",
        "content": "CampusMins AI synthetic test document.",
        "score": 0.9,
        "evidence_ref": "E1",
    }
    evidence_b = {
        "chunk_id": "c2",
        "document_id": "d2",
        "document_title": "Doc B",
        "document_version": "1.0",
        "document_category": "campus_life",
        "academic_year": "2025-2026",
        "page_number": 2,
        "section_title": "Hostel",
        "content": "Hostel applications are submitted through the housing office. Allocation considers distance and availability.",
        "score": 0.85,
        "evidence_ref": "E2",
    }
    res = VerificationAgent.execute({
        "query": "What are the hostel rules?",
        "evidences": [evidence_a, evidence_b],
        "context_evidences": [evidence_a, evidence_b],
        "reasoning_summary": "- Hostel applications are submitted through the housing office. Allocation considers distance and availability. [E2]",
        "reasoning_steps": [],
        "answer_status": "grounded",
    })
    assert res["verification_passed"] is True
    assert "[E1]" not in res["reasoning_summary"]
    assert res["reasoning_summary"].count("[E2]") == 2
