from app.database.models import Base, KnowledgeGap


def test_knowledge_gaps_registered_in_metadata():
    assert "knowledge_gaps" in Base.metadata.tables
    cols = set(Base.metadata.tables["knowledge_gaps"].columns.keys())
    assert {
        "id",
        "query",
        "normalized_query",
        "missing_detail",
        "user_id",
        "conversation_id",
        "status",
        "occurrence_count",
        "admin_notified",
        "created_at",
        "updated_at",
    }.issubset(cols)


def test_knowledge_gap_insert_query_and_admin_endpoints(client, admin_headers, student_headers, db_session):
    # Insert & query directly via SQLAlchemy
    gap = KnowledgeGap(
        query="What is the swimming pool timing?",
        normalized_query="what is the swimming pool timing?",
        missing_detail="Not found in documents.",
        status="open",
        occurrence_count=1,
        admin_notified=True,
    )
    db_session.add(gap)
    db_session.commit()

    fetched = (
        db_session.query(KnowledgeGap)
        .filter(KnowledgeGap.normalized_query == "what is the swimming pool timing?", KnowledgeGap.status == "open")
        .first()
    )
    assert fetched is not None
    assert fetched.occurrence_count == 1

    # Trigger duplicate missing query via chat API and verify occurrence_count increments
    res = client.post(
        "/api/v1/chat",
        headers=student_headers,
        json={"message": "What is the swimming pool timing?"},
    )
    assert res.status_code == 200
    assert res.json()["answer_status"] == "unsupported"

    db_session.refresh(fetched)
    assert fetched.occurrence_count == 2

    # Admin analytics & knowledge-gaps endpoints
    analytics = client.get("/api/v1/admin/analytics", headers=admin_headers)
    assert analytics.status_code == 200
    assert analytics.json()["knowledge_gaps"]["open_gaps"] >= 1

    gaps_list = client.get("/api/v1/admin/knowledge-gaps", headers=admin_headers)
    assert gaps_list.status_code == 200
    items = gaps_list.json()["items"]
    assert any(g["id"] == fetched.id and g["occurrence_count"] == 2 for g in items)

    patch_res = client.patch(
        f"/api/v1/admin/knowledge-gaps/{fetched.id}",
        headers=admin_headers,
        json={"status": "under_review"},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["status"] == "under_review"

    # Resolving without a verified document must be rejected
    resolve_fail = client.patch(
        f"/api/v1/admin/knowledge-gaps/{fetched.id}",
        headers=admin_headers,
        json={"status": "resolved"},
    )
    assert resolve_fail.status_code == 400
