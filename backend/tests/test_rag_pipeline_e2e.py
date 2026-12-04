from app.agents.graph import CampusMindAgentWorkflow
from app.database.models import Document, DocumentChunk
from app.ingestion.embedder import EmbeddingGenerator


def _seed(db_session, doc_id, title, filename, category, year, page, section, content, status="active", version="1.0"):
    doc = Document(
        id=doc_id,
        title=title,
        filename=filename,
        file_type="pdf",
        storage_path=f"/tmp/{filename}",
        document_category=category,
        academic_year=year,
        version=version,
        status=status,
        processing_status="indexed",
        checksum=f"chk-{doc_id}",
        page_count=20,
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


def test_regression_exam_attendance_rejects_unrelated_circulars(db_session):
    # Seed the exact distracting circulars + the authoritative Academic Regulations
    _seed(
        db_session,
        "doc-skill-lab",
        "3Sem Skill Lab Circular",
        "3Sem_Skill_Lab_Circular.pdf",
        "circulars",
        "2025-2026",
        1,
        "Skill Lab Attendance",
        "Attendance is mandatory for all scheduled AIML Skill Lab sessions and lab assessments.",
    )
    _seed(
        db_session,
        "doc-mech-sched",
        "Mechanical Engineering Practical Examination Schedule",
        "Mech_Practical_Exam_Schedule.pdf",
        "examination",
        "2025-2026",
        2,
        "Practical Examination Schedule",
        "Mechanical Engineering practical examination schedule starts on 12/05/2026. Students must bring attendance slips.",
    )
    _seed(
        db_session,
        "doc-branch",
        "Change of Branch Notification",
        "Change_of_Branch.pdf",
        "circulars",
        "2025-2026",
        1,
        "Branch Change",
        "Change of Branch applications require CGPA verification and cleared examination records.",
    )
    _seed(
        db_session,
        "doc-reval",
        "Photocopy and Revaluation Circular",
        "Photocopy_Revaluation.pdf",
        "examination",
        "2025-2026",
        1,
        "Revaluation",
        "Students applying for photocopy and revaluation of examination answer scripts must submit the form within 5 days.",
    )
    _seed(
        db_session,
        "doc-acad-regs",
        "Academic Regulations",
        "Academic_Regulations.pdf",
        "academic_regulations",
        "2025-2026",
        12,
        "Attendance Eligibility",
        "Students must maintain at least 85% attendance to be eligible for semester examinations.",
    )

    workflow = CampusMindAgentWorkflow(db_session)
    res = workflow.run(query="What is the attendance required to be eligible for exams?")

    assert res["verification_passed"] is True
    assert res["answer_status"] == "grounded"
    assert "85%" in res["final_answer"]
    assert "(Source: Academic Regulations, Page 12)." in res["final_answer"]

    cited_titles = {c["document_title"] for c in res["citations"]}
    assert cited_titles == {"Academic Regulations"}
    assert "Skill Lab" not in res["final_answer"]
    assert "Mechanical" not in res["final_answer"]
    assert "Branch" not in res["final_answer"]
    assert "Revaluation" not in res["final_answer"]


def test_exam_attendance_abstains_instead_of_substituting_skill_lab(db_session):
    _seed(
        db_session,
        "doc-skill-only",
        "3Sem Skill Lab Circular",
        "3Sem_Skill_Lab_Circular.pdf",
        "circulars",
        "2025-2026",
        1,
        "Skill Lab Attendance",
        "Attendance is mandatory for all scheduled Skill Lab sessions.",
    )

    workflow = CampusMindAgentWorkflow(db_session)
    res = workflow.run(query="What is the attendance required to be eligible for exams?")

    assert res["verification_passed"] is False
    assert res["answer_status"] == "unsupported"
    assert res["citations"] == []
    assert "couldn't find the exact examination attendance requirement" in res["final_answer"].lower()


def test_skill_lab_and_domain_queries_select_exact_evidence(db_session):
    _seed(
        db_session,
        "doc-skill",
        "3Sem Skill Lab Circular",
        "3Sem_Skill_Lab_Circular.pdf",
        "circulars",
        "2025-2026",
        1,
        "Skill Lab Attendance",
        "Attendance is mandatory for all scheduled Skill Lab sessions.",
    )
    _seed(
        db_session,
        "doc-place",
        "Placement Policy 2026",
        "Placement_Policy.pdf",
        "placements",
        "2025-2026",
        3,
        "Eligibility",
        "Students must have at least 7.0 CGPA and zero active backlogs to be eligible for campus placements.",
    )
    _seed(
        db_session,
        "doc-hostel",
        "Hostel Guidelines",
        "Hostel_Guidelines.pdf",
        "hostel",
        "2025-2026",
        5,
        "Hostel Allocation",
        "Hostel room allocation prioritizes first-year students, distance from campus, and availability.",
    )
    _seed(
        db_session,
        "doc-fee",
        "Fee Payment Circular",
        "Fee_Payment.pdf",
        "administrative",
        "2025-2026",
        2,
        "Deadlines",
        "The tuition fee payment deadline for the 2025-2026 academic year is 15/08/2025.",
    )
    _seed(
        db_session,
        "doc-lib",
        "Library Borrowing Rules",
        "Library_Rules.pdf",
        "library",
        "2025-2026",
        4,
        "Borrowing",
        "Undergraduate students may borrow up to 4 books for 14 days using their college ID card.",
    )

    workflow = CampusMindAgentWorkflow(db_session)

    # 2. Skill Lab
    r_skill = workflow.run(query="What is the attendance requirement for Skill Lab?")
    assert r_skill["verification_passed"] is True
    assert "mandatory" in r_skill["final_answer"].lower()
    assert r_skill["citations"][0]["document_title"] == "3Sem Skill Lab Circular"

    # 3. Placement eligibility
    r_place = workflow.run(query="What is the placement eligibility criteria?")
    assert r_place["verification_passed"] is True
    assert "7.0" in r_place["final_answer"]
    assert r_place["citations"][0]["document_title"] == "Placement Policy 2026"

    # 4. Hostel allocation
    r_hostel = workflow.run(query="What are the hostel allocation rules?")
    assert r_hostel["verification_passed"] is True
    assert "first-year" in r_hostel["final_answer"].lower() or "distance" in r_hostel["final_answer"].lower()
    assert r_hostel["citations"][0]["document_title"] == "Hostel Guidelines"

    # 5. Fee payment deadline
    r_fee = workflow.run(query="When is the fee payment deadline?")
    assert r_fee["verification_passed"] is True
    assert "15/08/2025" in r_fee["final_answer"]
    assert r_fee["citations"][0]["document_title"] == "Fee Payment Circular"

    # 6. Library borrowing rules
    r_lib = workflow.run(query="How many books can students borrow from the library?")
    assert r_lib["verification_passed"] is True
    assert "4" in r_lib["final_answer"]
    assert r_lib["citations"][0]["document_title"] == "Library Borrowing Rules"


def test_superseded_vs_active_and_missing_and_greeting(db_session):
    _seed(
        db_session,
        "doc-superseded",
        "Old Library Policy",
        "Old_Library.pdf",
        "library",
        "2022-2023",
        1,
        "Borrowing",
        "Students may borrow up to 2 books for 7 days.",
        status="superseded",
        version="1.0",
    )
    _seed(
        db_session,
        "doc-active",
        "Current Library Policy",
        "Current_Library.pdf",
        "library",
        "2025-2026",
        2,
        "Borrowing",
        "Students may borrow up to 5 books for 14 days.",
        status="active",
        version="2.0",
    )

    workflow = CampusMindAgentWorkflow(db_session)

    # 7. Prefers active policy over superseded
    r_ver = workflow.run(query="How many books can students borrow from the library?")
    assert r_ver["verification_passed"] is True
    assert "5" in r_ver["final_answer"]
    assert {c["document_title"] for c in r_ver["citations"]} == {"Current Library Policy"}

    # 8. No supporting documents
    r_none = workflow.run(query="Does the college offer spaceflight engineering internships?")
    assert r_none["verification_passed"] is False
    assert r_none["answer_status"] == "unsupported"
    assert r_none["citations"] == []

    # 9. Simple greeting bypasses RAG
    r_hi = workflow.run(query="Hi")
    assert r_hi["intent"] == "conversational"
    assert r_hi["citations"] == []
    assert "CampusMind AI" in r_hi["final_answer"]
