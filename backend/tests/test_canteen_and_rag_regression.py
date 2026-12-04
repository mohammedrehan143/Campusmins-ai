from app.agents.graph import CampusMindAgentWorkflow
from app.agents.verification import VerificationAgent
from app.database.models import Document, DocumentChunk
from app.ingestion.embedder import EmbeddingGenerator


def _seed_chunks(db_session, doc_id, title, filename, category, year, chunks_data, status="active"):
    doc = Document(
        id=doc_id,
        title=title,
        filename=filename,
        file_type="pdf",
        storage_path=f"/tmp/{filename}",
        document_category=category,
        academic_year=year,
        version="1.0",
        status=status,
        processing_status="indexed",
        checksum=f"chk-{doc_id}",
        page_count=max(page for page, _, _ in chunks_data),
        chunk_count=len(chunks_data),
    )
    db_session.add(doc)
    embedder = EmbeddingGenerator()
    for idx, (page, section, content) in enumerate(chunks_data):
        db_session.add(
            DocumentChunk(
                id=f"{doc_id}-chunk-{idx}",
                document_id=doc_id,
                content=content,
                chunk_index=idx,
                page_number=page,
                section_title=section,
                embedding=embedder.generate_embedding(content),
            )
        )
    db_session.commit()


def _seed_canteen_and_timetable(db_session):
    _seed_chunks(
        db_session,
        "doc-canteen",
        "Demo College Canteen Rules and Test Questions",
        "Demo_College_Canteen_Rules_and_Test_Questions.pdf",
        "academic_regulations",
        "2026-2027",
        [
            (
                1,
                "DEMO COLLEGE CANTEEN RULES",
                (
                    "DEMO COLLEGE CANTEEN RULES\n"
                    "1. Operating Hours\n•\n"
                    "The canteen operates from 8:00 AM to 5:00 PM, Monday to Saturday.\n•\n"
                    "It is closed on Sundays and officially declared college holidays.\n•\n"
                    "Breakfast: 8:00 AM–10:30 AM. Lunch: 12:00 PM–2:30 PM. Snacks: 3:30 PM–5:00 PM.\n"
                    "3. Food Ordering and Payments\n•\n"
                    "Cash and UPI are accepted. Card payments are not accepted.\n•\n"
                    "Food cannot normally be exchanged or refunded. An exception applies if the item supplied is incorrect or visibly spoiled; report the issue to counter staff immediately.\n"
                    "4. Outside Food and Food Safety\n•\n"
                    "Inform staff about allergies or dietary restrictions before ordering. The canteen does not guarantee an allergen-free preparation area.\n"
                ),
            ),
            (
                2,
                "Institutional Regulations",
                (
                    "8. Important Limitations\n•\n"
                    "Food prices, disciplinary fine amounts, refund processing timelines, canteen phone numbers, and named emergency phone numbers are not specified. Do not infer these details.\n"
                ),
            ),
            (
                3,
                "Institutional Regulations",
                (
                    "CROSS-VERIFICATION QUESTIONS\n"
                    "Q1. What are the canteen's operating hours?\n"
                    "Expected answer: 8:00 AM to 5:00 PM, Monday to Saturday.\n"
                    "Q2. Is the canteen open on Sundays?\n"
                    "Expected answer: No. It is closed on Sundays.\n"
                    "Q3. When is lunch served?\n"
                    "Expected answer: 12:00 PM to 2:30 PM.\n"
                    "Q5. Which payment methods are accepted?\n"
                    "Expected answer: Cash and UPI. Card payments are not accepted.\n"
                    "Q9. Does the canteen guarantee allergen-free food preparation?\n"
                    "Expected answer: No. The document says it does not guarantee an allergen-free preparation area.\n"
                    "Q12. What is the fine for damaging canteen property?\n"
                    "Expected answer: Not specified in the document.\n"
                ),
            ),
        ],
    )
    _seed_chunks(
        db_session,
        "doc-timetable",
        "3rd sem Timetable (Vertion 2)",
        "3rd_sem_Timetable_Vertion_2.pdf",
        "academic_regulations",
        "2026-2027",
        [
            (
                2,
                "General",
                "BMS INSTITUTE OF TECHNOLOGY AND MANAGEMENT\nAVALAHALLI, YELAHANKA, BENGALURU-560019",
            ),
            (
                2,
                "General",
                (
                    "DEPARTMENT OF ARTIFICIAL INTELLIGENCE AND MACHINE LEARNING\n"
                    "Class Time Table 3rd Sem B\n"
                    "I 8.30-9.25 II 9.25-10.20 III 10.40-11.35 IV 11.35-12.30 12.30-1.25 LUNCH BREAK V 1.25-2.20\n"
                    "WEDNESDAY 1BAI302 - AI\nLUNCH BREAK\nAEC LABS- 1BAIL307X\n"
                ),
            ),
        ],
    )
    _seed_chunks(
        db_session,
        "doc-cob",
        "CoB MEMO",
        "CoB_MEMO.pdf",
        "circulars",
        "2026-2027",
        [
            (
                1,
                "Change of Branch",
                "Students must make payment of Rs.600/- (non-refundable) to VTU directly through the payment link in the online application for Change of Branch.",
            )
        ],
    )


def test_canteen_and_timetable_core_regression_questions(db_session):
    _seed_canteen_and_timetable(db_session)
    wf = CampusMindAgentWorkflow(db_session)

    r_lunch = wf.run("When is lunch served?")
    assert r_lunch["verification_passed"] is True
    assert r_lunch["answer_status"] == "grounded"
    assert "12:00 PM" in r_lunch["final_answer"]
    assert "2:30 PM" in r_lunch["final_answer"]
    assert r_lunch["citations"][0]["page_number"] == 1
    assert "When is lunch served?" not in r_lunch["final_answer"]

    r_hours = wf.run("What are the canteen operating hours?")
    assert r_hours["verification_passed"] is True
    assert "8:00 AM" in r_hours["final_answer"]
    assert "5:00 PM" in r_hours["final_answer"]
    assert "Monday" in r_hours["final_answer"]
    assert "Saturday" in r_hours["final_answer"]

    r_sunday = wf.run("Is the canteen open on Sundays?")
    assert r_sunday["verification_passed"] is True
    assert "closed on Sundays" in r_sunday["final_answer"]

    r_pay = wf.run("Which payment methods are accepted?")
    assert r_pay["verification_passed"] is True
    assert "Cash" in r_pay["final_answer"]
    assert "UPI" in r_pay["final_answer"]

    r_allergen = wf.run("Does the canteen guarantee allergen-free preparation?")
    assert r_allergen["verification_passed"] is True
    assert "does not guarantee an allergen-free" in r_allergen["final_answer"]

    r_fine = wf.run("What is the fine for damaging canteen property?")
    assert "not specified" in r_fine["final_answer"].lower() or r_fine["answer_status"] == "unsupported"

    r_tt = wf.run("What is the lunch break in the 3rd semester timetable?")
    assert r_tt["verification_passed"] is True
    assert r_tt["citations"][0]["document_title"] == "3rd sem Timetable (Vertion 2)"
    assert "12.30-1.25" in r_tt["final_answer"] or "LUNCH BREAK" in r_tt["final_answer"]


def test_verification_rejects_echoed_question_and_bare_header():
    ev_q = {
        "chunk_id": "c-qa",
        "document_id": "d-can",
        "document_title": "Demo College Canteen Rules and Test Questions",
        "document_version": "1.0",
        "document_category": "academic_regulations",
        "academic_year": "2026-2027",
        "page_number": 3,
        "section_title": "Questions",
        "content": "Q3. When is lunch served?\nExpected answer: 12:00 PM to 2:30 PM.",
        "score": 1.5,
        "evidence_ref": "E1",
    }
    res_q = VerificationAgent.execute({
        "query": "When is lunch served?",
        "evidences": [ev_q],
        "context_evidences": [ev_q],
        "reasoning_summary": "When is lunch served? [E1]",
        "reasoning_steps": [],
        "answer_status": "grounded",
    })
    assert res_q["verification_passed"] is False
    assert res_q["answer_status"] == "unsupported"
    assert res_q["citations"] == []

    ev_hdr = {
        "chunk_id": "c-hdr",
        "document_id": "d-tt",
        "document_title": "3rd sem Timetable (Vertion 2)",
        "document_version": "1.0",
        "document_category": "academic_regulations",
        "academic_year": "2026-2027",
        "page_number": 2,
        "section_title": "General",
        "content": "BMS INSTITUTE OF TECHNOLOGY AND MANAGEMENT\nAVALAHALLI, YELAHANKA, BENGALURU-560019",
        "score": 1.2,
        "evidence_ref": "E1",
    }
    res_hdr = VerificationAgent.execute({
        "query": "What is the lunch break in the 3rd semester timetable?",
        "evidences": [ev_hdr],
        "context_evidences": [ev_hdr],
        "reasoning_summary": "BMS INSTITUTE OF TECHNOLOGY AND MANAGEMENT AVALAHALLI, YELAHANKA, BENGALURU-560019 [E1]",
        "reasoning_steps": [],
        "answer_status": "grounded",
    })
    assert res_hdr["verification_passed"] is False
    assert res_hdr["answer_status"] == "unsupported"


def test_multidoc_followup_unsupported_ambiguous_and_conflict(db_session):
    _seed_canteen_and_timetable(db_session)
    _seed_chunks(
        db_session,
        "doc-att-2024",
        "Student Handbook 2024",
        "Handbook_2024.pdf",
        "academic_regulations",
        "2024-2025",
        [(4, "Attendance", "Minimum attendance of 70% is required for semester examinations.")],
    )
    _seed_chunks(
        db_session,
        "doc-att-2026",
        "Academic Regulations 2026",
        "Regulations_2026.pdf",
        "academic_regulations",
        "2026-2027",
        [(9, "Attendance", "Minimum mandatory attendance of 75% is required for semester examinations.")],
    )
    wf = CampusMindAgentWorkflow(db_session)

    # Multi-document question
    r_multi = wf.run("What are the canteen operating hours and the 3rd semester timetable lunch break?")
    assert r_multi["verification_passed"] is True
    assert "8:00 AM" in r_multi["final_answer"]
    assert "LUNCH BREAK" in r_multi["final_answer"] or "12.30-1.25" in r_multi["final_answer"]

    # Follow-up question
    r_follow = wf.run(
        "What about Sundays?",
        conversation_history=[{"role": "user", "content": "What are the canteen operating hours?"}],
    )
    assert r_follow["verification_passed"] is True
    assert "closed on Sundays" in r_follow["final_answer"]

    # Unsupported question with no supporting evidence
    r_none = wf.run("What is the helicopter landing fee on campus?")
    assert r_none["verification_passed"] is False
    assert r_none["answer_status"] == "unsupported"

    # Ambiguous question ("When is lunch?") still returns a valid grounded time answer
    r_ambig = wf.run("When is lunch?")
    assert r_ambig["verification_passed"] is True
    assert "12:00 PM" in r_ambig["final_answer"] or "12.30-1.25" in r_ambig["final_answer"]

    # Conflicting information across documents
    r_conflict = wf.run("What is the minimum attendance requirement?")
    assert r_conflict["answer_status"] == "conflicting"
    assert len(r_conflict["policy_conflicts"]) >= 1
