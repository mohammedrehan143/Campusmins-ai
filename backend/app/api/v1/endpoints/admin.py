from datetime import datetime
import math
import os
import uuid
from typing import Dict, Any, List, Optional
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, UploadFile, status
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import func, or_
from app.database.session import get_db
from app.database.models import (
    Conversation,
    Department,
    Document,
    DocumentChunk,
    EvaluationRun,
    Feedback,
    KnowledgeGap,
    Message,
    PolicyConflict,
    Profile,
)
from app.ingestion.queue import enqueue_document_ingestion
from app.security.roles import require_dept_admin, require_super_admin
from app.services.knowledge_gap_service import KnowledgeGapService

router = APIRouter()

@router.get("/analytics")
def get_analytics(
    current_user: Profile = Depends(require_dept_admin),
    db: Session = Depends(get_db)
):
    total_docs = db.query(Document).count()
    indexed_docs = db.query(Document).filter(Document.processing_status == "indexed").count()
    failed_docs = db.query(Document).filter(Document.processing_status == "failed").count()
    processing_docs = db.query(Document).filter(Document.processing_status.in_(["uploaded", "processing", "retryable"])).count()
    total_chunks = db.query(DocumentChunk).count()
    missing_embeddings = db.query(DocumentChunk).filter(DocumentChunk.embedding.is_(None)).count()
    total_messages = db.query(Message).count()
    assistant_msgs = db.query(Message).filter(Message.role == "assistant").count()
    grounded_msgs = db.query(Message).filter(
        Message.role == "assistant",
        Message.answer_status.in_(["grounded", "conflicting"]),
    ).count()
    retrieval_success_rate = round((grounded_msgs / assistant_msgs) * 100, 1) if assistant_msgs > 0 else 100.0
    avg_latency = db.query(func.avg(Message.latency_ms)).scalar() or 0
    
    # Feedback average
    avg_rating = db.query(func.avg(Feedback.rating)).scalar() or 0.0
    total_feedbacks = db.query(Feedback).count()

    # Conflicts & knowledge gaps count
    pending_conflicts = db.query(PolicyConflict).filter(PolicyConflict.review_status == "pending").count()
    open_gaps = db.query(KnowledgeGap).filter(
        KnowledgeGap.status.in_(list(KnowledgeGapService.ACTIVE_STATUSES))
    ).count()

    latest_eval = db.query(EvaluationRun).order_by(EvaluationRun.created_at.desc()).first()

    return {
        "documents": {
            "total": total_docs,
            "indexed": indexed_docs,
            "failed": failed_docs,
            "processing": processing_docs,
            "total_chunks": total_chunks,
            "missing_embeddings": missing_embeddings,
        },
        "conversations": {
            "total_messages": total_messages,
            "avg_latency_ms": round(float(avg_latency), 1),
            "retrieval_success_rate": retrieval_success_rate,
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
        },
        "latest_evaluation": {
            "pipeline_type": latest_eval.pipeline_type,
            "total_questions": latest_eval.total_questions,
            "metrics": latest_eval.metrics,
            "created_at": latest_eval.created_at,
        } if latest_eval else None,
    }


@router.post("/documents/{document_id}/reprocess")
def reprocess_document(
    document_id: str,
    current_user: Profile = Depends(require_dept_admin),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    # Remove existing chunks first so reprocessing never creates duplicate chunks
    db.query(DocumentChunk).filter(DocumentChunk.document_id == doc.id).delete(synchronize_session=False)
    doc.chunk_count = 0
    doc.processing_status = "uploaded"
    doc.error_message = None
    db.commit()
    enqueue_document_ingestion(db, str(doc.id))
    return {"id": doc.id, "processing_status": "uploaded", "requeued": True}


@router.post("/reprocess-failed")
def reprocess_failed_documents(
    current_user: Profile = Depends(require_dept_admin),
    db: Session = Depends(get_db),
):
    failed_docs = db.query(Document).filter(Document.processing_status == "failed").all()
    requeued_ids: List[str] = []
    for doc in failed_docs:
        db.query(DocumentChunk).filter(DocumentChunk.document_id == doc.id).delete(synchronize_session=False)
        doc.chunk_count = 0
        doc.processing_status = "uploaded"
        doc.error_message = None
        db.commit()
        enqueue_document_ingestion(db, str(doc.id))
        requeued_ids.append(str(doc.id))
    return {"requeued_count": len(requeued_ids), "document_ids": requeued_ids}


VALID_GAP_STATUSES = {
    "pending",
    "under_review",
    "document_uploaded",
    "resolved",
    "rejected",
    "open",
    "dismissed",
}
ALLOWED_GAP_DOC_EXTENSIONS = {".pdf", ".docx", ".txt"}


class KnowledgeGapUpdate(BaseModel):
    status: str
    note: Optional[str] = None
    rejection_reason: Optional[str] = None
    resolution_notes: Optional[str] = None


class KnowledgeGapNoteCreate(BaseModel):
    note: str


class KnowledgeGapResolveRequest(BaseModel):
    resolution_notes: Optional[str] = None


class KnowledgeGapRejectRequest(BaseModel):
    rejection_reason: str


def _normalize_gap_status(value: str) -> str:
    s = (value or "").strip().lower()
    if s == "open":
        return "pending"
    if s == "dismissed":
        return "rejected"
    return s


def _append_gap_history(
    gap: KnowledgeGap,
    action: str,
    from_status: Optional[str],
    to_status: str,
    actor: Profile,
    note: str,
) -> None:
    history = list(gap.activity_history or [])
    history.append({
        "action": action,
        "from_status": from_status,
        "to_status": to_status,
        "actor_id": str(actor.id),
        "actor_email": actor.email,
        "note": note,
        "timestamp": datetime.utcnow().isoformat(),
    })
    gap.activity_history = history


def _serialize_gap(
    gap: KnowledgeGap,
    dept_map: Optional[Dict[str, str]] = None,
    doc_map: Optional[Dict[str, Document]] = None,
    user_map: Optional[Dict[str, Profile]] = None,
    conversation_title: Optional[str] = None,
) -> Dict[str, Any]:
    doc = doc_map.get(str(gap.document_id)) if (doc_map and gap.document_id) else None
    user = user_map.get(str(gap.user_id)) if (user_map and gap.user_id) else None
    dept_name = dept_map.get(str(gap.department_id)) if (dept_map and gap.department_id) else None
    return {
        "id": gap.id,
        "query": gap.query,
        "normalized_query": gap.normalized_query,
        "detected_topic": gap.detected_topic or KnowledgeGapService.detect_topic(gap.query),
        "department_id": gap.department_id,
        "department_name": dept_name,
        "missing_detail": gap.missing_detail,
        "question_variations": list(gap.question_variations or []),
        "user_id": gap.user_id,
        "user_email": user.email if user else None,
        "conversation_id": gap.conversation_id,
        "conversation_title": conversation_title,
        "status": _normalize_gap_status(gap.status),
        "occurrence_count": gap.occurrence_count,
        "admin_notified": gap.admin_notified,
        "admin_notes": list(gap.admin_notes or []),
        "document_id": gap.document_id,
        "document": {
            "id": doc.id,
            "title": doc.title,
            "file_name": doc.filename,
            "file_type": doc.file_type,
            "processing_status": doc.processing_status,
            "chunk_count": doc.chunk_count,
            "error_message": doc.error_message,
        } if doc else None,
        "verification_result": gap.verification_result,
        "resolution_notes": gap.resolution_notes,
        "rejection_reason": gap.rejection_reason,
        "resolved_by": gap.resolved_by,
        "resolved_at": gap.resolved_at,
        "activity_history": list(gap.activity_history or []),
        "created_at": gap.created_at,
        "updated_at": gap.updated_at,
    }


def _load_gap_relations(db: Session, gaps: List[KnowledgeGap]) -> tuple[Dict[str, str], Dict[str, Document], Dict[str, Profile]]:
    dept_ids = {str(g.department_id) for g in gaps if g.department_id}
    doc_ids = {str(g.document_id) for g in gaps if g.document_id}
    user_ids = {str(g.user_id) for g in gaps if g.user_id}

    dept_map: Dict[str, str] = {}
    if dept_ids:
        for d in db.query(Department).filter(Department.id.in_(list(dept_ids))).all():
            dept_map[str(d.id)] = d.name

    doc_map: Dict[str, Document] = {}
    if doc_ids:
        for d in db.query(Document).filter(Document.id.in_(list(doc_ids))).all():
            doc_map[str(d.id)] = d

    user_map: Dict[str, Profile] = {}
    if user_ids:
        for u in db.query(Profile).filter(Profile.id.in_(list(user_ids))).all():
            user_map[str(u.id)] = u

    return dept_map, doc_map, user_map


@router.get("/knowledge-gaps/stats")
def get_knowledge_gap_stats(
    current_user: Profile = Depends(require_dept_admin),
    db: Session = Depends(get_db),
):
    gaps = db.query(KnowledgeGap).all()
    counts = {
        "total": len(gaps),
        "pending": 0,
        "under_review": 0,
        "document_uploaded": 0,
        "resolved": 0,
        "rejected": 0,
    }
    topic_agg: Dict[str, Dict[str, Any]] = {}

    for g in gaps:
        norm_status = _normalize_gap_status(g.status)
        if norm_status in counts:
            counts[norm_status] += 1
        topic = g.detected_topic or KnowledgeGapService.detect_topic(g.query)
        if topic not in topic_agg:
            topic_agg[topic] = {"topic": topic, "count": 0, "total_occurrences": 0}
        topic_agg[topic]["count"] += 1
        topic_agg[topic]["total_occurrences"] += int(g.occurrence_count or 1)

    top_topics = sorted(
        topic_agg.values(),
        key=lambda item: (item["total_occurrences"], item["count"]),
        reverse=True,
    )[:8]

    return {
        **counts,
        "top_topics": top_topics,
    }


@router.get("/knowledge-gaps")
def list_knowledge_gaps(
    status_filter: Optional[str] = Query(None, alias="status"),
    search: Optional[str] = Query(None),
    topic: Optional[str] = Query(None),
    department_id: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: Profile = Depends(require_dept_admin),
    db: Session = Depends(get_db),
):
    query = db.query(KnowledgeGap)

    if status_filter and status_filter.lower() != "all":
        norm = _normalize_gap_status(status_filter)
        if norm == "pending":
            query = query.filter(KnowledgeGap.status.in_(["pending", "open"]))
        elif norm == "rejected":
            query = query.filter(KnowledgeGap.status.in_(["rejected", "dismissed"]))
        else:
            query = query.filter(KnowledgeGap.status == norm)

    if topic and topic.lower() != "all":
        query = query.filter(KnowledgeGap.detected_topic == topic)

    if department_id and department_id.lower() != "all":
        query = query.filter(KnowledgeGap.department_id == department_id)

    if search and search.strip():
        pattern = f"%{search.strip()}%"
        query = query.filter(
            or_(
                KnowledgeGap.query.ilike(pattern),
                KnowledgeGap.normalized_query.ilike(pattern),
                KnowledgeGap.detected_topic.ilike(pattern),
                KnowledgeGap.missing_detail.ilike(pattern),
            )
        )

    total = query.count()
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    gaps = (
        query.order_by(KnowledgeGap.occurrence_count.desc(), KnowledgeGap.updated_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    dept_map, doc_map, user_map = _load_gap_relations(db, gaps)
    items = [_serialize_gap(g, dept_map=dept_map, doc_map=doc_map, user_map=user_map) for g in gaps]

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
    }


@router.get("/knowledge-gaps/{gap_id}")
def get_knowledge_gap_detail(
    gap_id: str,
    current_user: Profile = Depends(require_dept_admin),
    db: Session = Depends(get_db),
):
    gap = db.query(KnowledgeGap).filter(KnowledgeGap.id == gap_id).first()
    if not gap:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge gap not found")

    dept_map, doc_map, user_map = _load_gap_relations(db, [gap])
    conv_title = None
    if gap.conversation_id:
        conv = db.query(Conversation).filter(Conversation.id == gap.conversation_id).first()
        if conv:
            conv_title = conv.title

    return _serialize_gap(
        gap,
        dept_map=dept_map,
        doc_map=doc_map,
        user_map=user_map,
        conversation_title=conv_title,
    )


def _apply_gap_status_transition(
    db: Session,
    gap: KnowledgeGap,
    target_status: str,
    current_user: Profile,
    note: Optional[str] = None,
    rejection_reason: Optional[str] = None,
    resolution_notes: Optional[str] = None,
) -> KnowledgeGap:
    if target_status not in VALID_GAP_STATUSES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid status")

    norm_target = _normalize_gap_status(target_status)
    prev_status = _normalize_gap_status(gap.status)

    if norm_target == "resolved":
        if not gap.document_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot resolve knowledge gap without an uploaded and verified official document.",
            )
        doc = db.query(Document).filter(Document.id == gap.document_id).first()
        if not doc or doc.processing_status != "indexed":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Associated document must finish indexing before resolving.",
            )
        if not (gap.verification_result and gap.verification_result.get("verified") is True):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Document relevance verification must pass before resolving this knowledge gap.",
            )
        gap.resolved_by = str(current_user.id)
        gap.resolved_at = datetime.utcnow()
        if resolution_notes:
            gap.resolution_notes = resolution_notes.strip()

    if norm_target == "rejected":
        reason = (rejection_reason or note or "").strip()
        if not reason:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="A rejection reason is required.",
            )
        gap.rejection_reason = reason
        gap.resolved_by = str(current_user.id)
        gap.resolved_at = datetime.utcnow()

    gap.status = norm_target
    _append_gap_history(
        gap=gap,
        action=f"status_changed_to_{norm_target}",
        from_status=prev_status,
        to_status=norm_target,
        actor=current_user,
        note=(note or rejection_reason or resolution_notes or f"Status updated from {prev_status} to {norm_target}.").strip(),
    )
    db.commit()
    db.refresh(gap)
    return gap


@router.patch("/knowledge-gaps/{gap_id}")
def update_knowledge_gap(
    gap_id: str,
    payload: KnowledgeGapUpdate,
    current_user: Profile = Depends(require_dept_admin),
    db: Session = Depends(get_db),
):
    gap = db.query(KnowledgeGap).filter(KnowledgeGap.id == gap_id).first()
    if not gap:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge gap not found")

    updated = _apply_gap_status_transition(
        db=db,
        gap=gap,
        target_status=payload.status,
        current_user=current_user,
        note=payload.note,
        rejection_reason=payload.rejection_reason,
        resolution_notes=payload.resolution_notes,
    )
    dept_map, doc_map, user_map = _load_gap_relations(db, [updated])
    return _serialize_gap(updated, dept_map=dept_map, doc_map=doc_map, user_map=user_map)


@router.patch("/knowledge-gaps/{gap_id}/status")
def update_knowledge_gap_status(
    gap_id: str,
    payload: KnowledgeGapUpdate,
    current_user: Profile = Depends(require_dept_admin),
    db: Session = Depends(get_db),
):
    gap = db.query(KnowledgeGap).filter(KnowledgeGap.id == gap_id).first()
    if not gap:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge gap not found")

    updated = _apply_gap_status_transition(
        db=db,
        gap=gap,
        target_status=payload.status,
        current_user=current_user,
        note=payload.note,
        rejection_reason=payload.rejection_reason,
        resolution_notes=payload.resolution_notes,
    )
    dept_map, doc_map, user_map = _load_gap_relations(db, [updated])
    return _serialize_gap(updated, dept_map=dept_map, doc_map=doc_map, user_map=user_map)


@router.post("/knowledge-gaps/{gap_id}/notes")
def add_knowledge_gap_note(
    gap_id: str,
    payload: KnowledgeGapNoteCreate,
    current_user: Profile = Depends(require_dept_admin),
    db: Session = Depends(get_db),
):
    gap = db.query(KnowledgeGap).filter(KnowledgeGap.id == gap_id).first()
    if not gap:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge gap not found")

    note_text = (payload.note or "").strip()
    if not note_text:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Note cannot be empty")

    notes = list(gap.admin_notes or [])
    notes.append({
        "id": str(uuid.uuid4()),
        "note": note_text,
        "author_id": str(current_user.id),
        "author_email": current_user.email,
        "created_at": datetime.utcnow().isoformat(),
    })
    gap.admin_notes = notes
    _append_gap_history(
        gap=gap,
        action="note_added",
        from_status=_normalize_gap_status(gap.status),
        to_status=_normalize_gap_status(gap.status),
        actor=current_user,
        note=note_text,
    )
    db.commit()
    db.refresh(gap)
    dept_map, doc_map, user_map = _load_gap_relations(db, [gap])
    return _serialize_gap(gap, dept_map=dept_map, doc_map=doc_map, user_map=user_map)


@router.post("/knowledge-gaps/{gap_id}/upload-document")
def upload_knowledge_gap_document(
    gap_id: str,
    file: UploadFile = File(...),
    title: Optional[str] = Form(None),
    department_id: Optional[str] = Form(None),
    document_category: str = Form("General"),
    academic_year: str = Form("2025-26"),
    version: str = Form("1.0"),
    background_tasks: BackgroundTasks = None,
    current_user: Profile = Depends(require_dept_admin),
    db: Session = Depends(get_db),
):
    from app.api.v1.endpoints.documents import _enqueue_or_test_process, _stage_uploaded_file

    gap = db.query(KnowledgeGap).filter(KnowledgeGap.id == gap_id).first()
    if not gap:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge gap not found")

    ext = os.path.splitext((file.filename or "").lower())[1]
    if ext not in ALLOWED_GAP_DOC_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{ext or 'unknown'}'. Allowed formats: PDF, DOCX, TXT.",
        )

    doc_title = (title or "").strip() or os.path.splitext(file.filename or "Official Document")[0]
    effective_dept = department_id or gap.department_id

    doc, err_msg, err_code = _stage_uploaded_file(
        file=file,
        title=doc_title,
        department_id=effective_dept,
        document_category=document_category or (gap.detected_topic or "General"),
        academic_year=academic_year,
        version=version,
        current_user=current_user,
        db=db,
    )
    if err_msg or not doc:
        raise HTTPException(status_code=err_code or status.HTTP_400_BAD_REQUEST, detail=err_msg or "Document upload failed")

    _enqueue_or_test_process(db, doc.id, background_tasks)
    db.refresh(doc)

    prev_status = _normalize_gap_status(gap.status)
    gap.document_id = str(doc.id)
    gap.verification_result = None
    gap.status = "document_uploaded"
    _append_gap_history(
        gap=gap,
        action="document_uploaded",
        from_status=prev_status,
        to_status="document_uploaded",
        actor=current_user,
        note=f"Uploaded official document '{doc.title}' ({doc.filename}) for indexing.",
    )
    db.commit()
    db.refresh(gap)

    dept_map, doc_map, user_map = _load_gap_relations(db, [gap])
    return _serialize_gap(gap, dept_map=dept_map, doc_map=doc_map, user_map=user_map)


@router.post("/knowledge-gaps/{gap_id}/verify")
def verify_knowledge_gap_document(
    gap_id: str,
    current_user: Profile = Depends(require_dept_admin),
    db: Session = Depends(get_db),
):
    gap = db.query(KnowledgeGap).filter(KnowledgeGap.id == gap_id).first()
    if not gap:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge gap not found")
    if not gap.document_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No official document is linked to this knowledge gap yet.",
        )

    doc = db.query(Document).filter(Document.id == gap.document_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Linked document not found")

    result = KnowledgeGapService.verify_document_relevance(db=db, gap=gap, doc=doc)
    gap.verification_result = result
    cur_status = _normalize_gap_status(gap.status)
    _append_gap_history(
        gap=gap,
        action="verification_passed" if result.get("verified") else "verification_failed",
        from_status=cur_status,
        to_status=cur_status,
        actor=current_user,
        note=result.get("reason", "Verification completed."),
    )
    db.commit()
    db.refresh(gap)

    dept_map, doc_map, user_map = _load_gap_relations(db, [gap])
    return _serialize_gap(gap, dept_map=dept_map, doc_map=doc_map, user_map=user_map)


@router.post("/knowledge-gaps/{gap_id}/resolve")
def resolve_knowledge_gap(
    gap_id: str,
    payload: Optional[KnowledgeGapResolveRequest] = None,
    current_user: Profile = Depends(require_dept_admin),
    db: Session = Depends(get_db),
):
    gap = db.query(KnowledgeGap).filter(KnowledgeGap.id == gap_id).first()
    if not gap:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge gap not found")

    updated = _apply_gap_status_transition(
        db=db,
        gap=gap,
        target_status="resolved",
        current_user=current_user,
        resolution_notes=payload.resolution_notes if payload else None,
    )
    dept_map, doc_map, user_map = _load_gap_relations(db, [updated])
    return _serialize_gap(updated, dept_map=dept_map, doc_map=doc_map, user_map=user_map)


@router.post("/knowledge-gaps/{gap_id}/reject")
def reject_knowledge_gap(
    gap_id: str,
    payload: KnowledgeGapRejectRequest,
    current_user: Profile = Depends(require_dept_admin),
    db: Session = Depends(get_db),
):
    gap = db.query(KnowledgeGap).filter(KnowledgeGap.id == gap_id).first()
    if not gap:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge gap not found")

    updated = _apply_gap_status_transition(
        db=db,
        gap=gap,
        target_status="rejected",
        current_user=current_user,
        rejection_reason=payload.rejection_reason,
    )
    dept_map, doc_map, user_map = _load_gap_relations(db, [updated])
    return _serialize_gap(updated, dept_map=dept_map, doc_map=doc_map, user_map=user_map)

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
