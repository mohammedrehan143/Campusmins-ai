import pytest

from app.agents.understanding import QueryUnderstandingAgent


@pytest.mark.parametrize(
    "query",
    [
        "Hi",
        "Hello!",
        "Hey CampusMind",
        "Good morning",
        "What are you doing?",
        "How are you?",
        "What's up?",
        "Who are you?",
        "What is CampusMind AI?",
        "What can you do?",
        "Thanks!",
        "Bye",
    ],
)
def test_conversational_intent_for_greetings_casual_and_identity(query):
    res = QueryUnderstandingAgent.execute({"query": query, "reasoning_steps": []})
    assert res["intent"] == "conversational"
    assert res["is_multi_hop"] is False


@pytest.mark.parametrize(
    "query,expected_intent",
    [
        ("What is the minimum attendance?", "policy_inquiry"),
        ("Hi, what is the minimum attendance?", "policy_inquiry"),
        ("Hello, can you tell me about hostel rules?", "policy_inquiry"),
        ("Can I land a hot air balloon on the college terrace?", "policy_inquiry"),
        ("Compare 2024 and 2026 attendance policies", "policy_comparison"),
    ],
)
def test_academic_and_policy_queries_stay_on_rag_path(query, expected_intent):
    res = QueryUnderstandingAgent.execute({"query": query, "reasoning_steps": []})
    assert res["intent"] == expected_intent
    assert res["intent"] != "conversational"


@pytest.mark.parametrize(
    "query",
    [
        "Hi",
        "Good morning CampusMind!",
        "What are you doing?",
        "Who are you?",
        "What can you do?",
        "Thank you!",
    ],
)
def test_conversational_workflow_bypasses_retrieval_and_introduces_campusmind(monkeypatch, query):
    from app.agents.graph import CampusMindAgentWorkflow
    from app.agents.retrieval_worker import RetrievalWorkerAgent

    def fail_if_retrieval_called(*_args, **_kwargs):
        raise AssertionError("RetrievalWorkerAgent must not be invoked for conversational queries")

    monkeypatch.setattr(RetrievalWorkerAgent, "execute", fail_if_retrieval_called)

    workflow = CampusMindAgentWorkflow(db=None)
    result = workflow.run(query=query)

    assert result["intent"] == "conversational"
    assert result["verification_passed"] is True
    assert result["citations"] == []
    assert result["evidences"] == []
    assert "CampusMind AI" in result["final_answer"]
    assert "insufficient information" not in result["final_answer"].lower()


def test_chat_api_conversational_queries_skip_retrieval(client, student_headers, monkeypatch):
    from app.agents.retrieval_worker import RetrievalWorkerAgent

    def fail_if_retrieval_called(*_args, **_kwargs):
        raise AssertionError("RetrievalWorkerAgent must not be invoked for conversational queries")

    monkeypatch.setattr(RetrievalWorkerAgent, "execute", fail_if_retrieval_called)

    for msg in ("Hello!", "What are you doing?", "Who are you?"):
        res = client.post(
            "/api/v1/chat",
            headers=student_headers,
            json={"message": msg},
        )
        assert res.status_code == 200
        data = res.json()
        assert data["citations"] == []
        assert "CampusMind AI" in data["answer"]
        assert "couldn't find sufficient information" not in data["answer"].lower()
