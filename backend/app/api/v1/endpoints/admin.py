from typing import Dict, Any, List
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.database.session import get_db
from app.database.models import Document, DocumentChunk, Message, Feedback, Profile, PolicyConflict, KnowledgeGap
from app.security.roles import require_dept_admin, require_super_admin

router = APIRouter()

@router.get("/analytics")
def get_analytics(
    current_user: Profile = Depends(require_dept_admin),
    db: Session = Depends(get_db)
):
    total_docs = db.query(Document).count()
    indexed_docs = db.query(Document).filter(Document.processing_status == "indexed").count()
    failed_docs = db.query(Document).filter(Document.processing_status == "failed").count()
    total_chunks = db.query(DocumentChunk).count()
    total_messages = db.query(Message).count()
    avg_latency = db.query(func.avg(Message.latency_ms)).scalar() or 0
    
    # Feedback average
    avg_rating = db.query(func.avg(Feedback.rating)).scalar() or 0.0
    total_feedbacks = db.query(Feedback).count()

    # Conflicts & knowledge gaps count
    pending_conflicts = db.query(PolicyConflict).filter(PolicyConflict.review_status == "pending").count()
    open_gaps = db.query(KnowledgeGap).filter(KnowledgeGap.status == "open").count()

    return {
        "documents": {
            "total": total_docs,
            "indexed": indexed_docs,
            "failed": failed_docs,
            "total_chunks": total_chunks
        },
        "conversations": {
            "total_messages": total_messages,
            "avg_latency_ms": round(float(avg_latency), 1)
        },
        "feedback": {
            "total": total_feedbacks,
            "avg_rating": round(float(avg_rating), 2)
        },
        "policy_governance": {
            "pending_conflicts": pending_conflicts
        },
        "knowledge_gaps": {
            "open_gaps": open_gaps
        }
    }


class KnowledgeGapUpdate(BaseModel):
    status: str


@router.get("/knowledge-gaps")
def list_knowledge_gaps(
    current_user: Profile = Depends(require_dept_admin),
    db: Session = Depends(get_db)
):
    gaps = (
        db.query(KnowledgeGap)
        .order_by(KnowledgeGap.status.asc(), KnowledgeGap.occurrence_count.desc(), KnowledgeGap.updated_at.desc())
        .all()
    )
    return [{
        "id": g.id,
        "query": g.query,
        "missing_detail": g.missing_detail,
        "status": g.status,
        "occurrence_count": g.occurrence_count,
        "admin_notified": g.admin_notified,
        "created_at": g.created_at,
        "updated_at": g.updated_at,
    } for g in gaps]


@router.patch("/knowledge-gaps/{gap_id}")
def update_knowledge_gap(
    gap_id: str,
    payload: KnowledgeGapUpdate,
    current_user: Profile = Depends(require_dept_admin),
    db: Session = Depends(get_db)
):
    gap = db.query(KnowledgeGap).filter(KnowledgeGap.id == gap_id).first()
    if not gap:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge gap not found")
    if payload.status not in {"open", "resolved", "dismissed"}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid status")
    gap.status = payload.status
    db.commit()
    db.refresh(gap)
    return {"id": gap.id, "status": gap.status}

@router.get("/users")
def list_users(
    current_user: Profile = Depends(require_super_admin),
    db: Session = Depends(get_db)
):
    users = db.query(Profile).all()
    return [{
        "id": u.id,
        "email": u.email,
        "full_name": u.full_name,
        "role": u.role,
        "department_id": u.department_id,
        "created_at": u.created_at
    } for u in users]
