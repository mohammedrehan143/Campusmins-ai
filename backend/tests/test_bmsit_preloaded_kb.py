from app.database.models import KnowledgeGap
from app.services.knowledge_lookup import BmsitKnowledgeLookup


def test_preloaded_kb_has_verified_bmsit_entries():
    entries = BmsitKnowledgeLookup.load_entries()
    assert 25 <= len(entries) <= 35
    for e in entries:
        assert e["source"]
        assert "bmsit.ac.in" in e["source_url"]


def test_presentation_15_questions_end_to_end(client, student_headers, db_session):
    answered_cases = [
        ("Tell me about BMSIT.", "Avalahalli"),
        ("Where is BMSIT located?", "Avalahalli, Yelahanka, Bengaluru"),
        ("What is the full form of BMSIT?", "BMS Institute of Technology and Management"),
        ("What departments are available?", "AIML"),
        ("Tell me about AIML.", "Anupama"),
        ("Who is the AIML HOD?", "Anupama"),
        ("Who is the CSE HOD?", "Satish Kumar"),
        ("What programmes does BMSIT offer?", "B.E."),
        ("What facilities are available?", "library"),
        ("Does BMSIT have a library?", "75,000"),
        ("Does BMSIT have hostel facilities?", "hostel"),
    ]

    for question, expected in answered_cases:
        res = client.post("/api/v1/chat", headers=student_headers, json={"message": question})
        assert res.status_code == 200, f"Failed on: {question}"
        data = res.json()
        assert data["answer_status"] == "grounded", f"Unexpected status for '{question}': {data}"
        assert expected.lower() in data["answer"].lower(), f"Missing '{expected}' in '{data['answer']}'"
        assert "Source:" in data["answer"]

    # Questions 12-14: unavailable in preloaded KB and no uploaded docs -> Knowledge Gap triggered
    unavailable_cases = [
        "What is the attendance requirement?",
        "How many AIML sections are there?",
        "Does BMSIT provide international exchange funding?",
    ]
    for question in unavailable_cases:
        res = client.post("/api/v1/chat", headers=student_headers, json={"message": question})
        assert res.status_code == 200
        data = res.json()
        assert data["answer_status"] == "unsupported", f"Expected unsupported for '{question}': {data}"
        assert "forwarded" in data["answer"].lower()

    assert db_session.query(KnowledgeGap).count() == 3

    # Question 15: casual greeting -> conversational response, no KnowledgeGap created
    res_hi = client.post("/api/v1/chat", headers=student_headers, json={"message": "Hi, how are you?"})
    assert res_hi.status_code == 200
    assert "CampusMind AI" in res_hi.json()["answer"]
    assert db_session.query(KnowledgeGap).count() == 3
