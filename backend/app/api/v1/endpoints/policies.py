import uuid
import re
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.database.models import Document, DocumentChunk, PolicyConflict, Profile
from app.schemas.policy import PolicyCompareRequest, PolicyCompareResponse, ConflictItem
from app.security.roles import get_current_user, require_dept_admin

router = APIRouter()

@router.post("/compare", response_model=PolicyCompareResponse)
def compare_policies(
    req: PolicyCompareRequest,
    db: Session = Depends(get_db)
):
    doc_a = db.query(Document).filter(Document.id == req.document_id_a).first()
    doc_b = db.query(Document).filter(Document.id == req.document_id_b).first()

    if not doc_a or not doc_b:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="One or both documents not found")

    chunks_a = db.query(DocumentChunk).filter(DocumentChunk.document_id == doc_a.id).all()
    chunks_b = db.query(DocumentChunk).filter(DocumentChunk.document_id == doc_b.id).all()

    text_a = " ".join([c.content for c in chunks_a])
    text_b = " ".join([c.content for c in chunks_b])

    # Extract numerical regulations (e.g. attendance percentage, credits, passing grade)
    pcts_a = re.findall(r"\b(\d{2})%\s+(?:attendance|minimum)", text_a, re.IGNORECASE)
    pcts_b = re.findall(r"\b(\d{2})%\s+(?:attendance|minimum)", text_b, re.IGNORECASE)

    differences = []
    has_conflicts = False
    detected_conflicts = []

    if pcts_a and pcts_b:
        val_a = pcts_a[0]
        val_b = pcts_b[0]
        if val_a != val_b:
            has_conflicts = True
            conflict_desc = (
                f"Attendance threshold mismatch: '{doc_a.title}' ({doc_a.academic_year}) mandates {val_a}% "
                f"while '{doc_b.title}' ({doc_b.academic_year}) specifies {val_b}%."
            )
            differences.append({
                "clause": "Minimum Attendance",
                "document_a_value": f"{val_a}%",
                "document_b_value": f"{val_b}%",
                "status": "conflict"
            })
            
            # Save or retrieve policy conflict
            existing_cf = db.query(PolicyConflict).filter(
                PolicyConflict.document_id_a == doc_a.id,
                PolicyConflict.document_id_b == doc_b.id
            ).first()

            if not existing_cf:
                cf = PolicyConflict(
                    id=str(uuid.uuid4()),
                    document_id_a=doc_a.id,
                    document_id_b=doc_b.id,
                    description=conflict_desc,
                    conflict_type="attendance_threshold_conflict",
                    confidence=0.95,
                    review_status="pending"
                )
                db.add(cf)
                db.commit()
                db.refresh(cf)
                detected_conflicts.append(cf)
            else:
                detected_conflicts.append(existing_cf)

    summary = (
        f"Compared '{doc_a.title}' (Year: {doc_a.academic_year}, v{doc_a.version}) with "
        f"'{doc_b.title}' (Year: {doc_b.academic_year}, v{doc_b.version}). "
        f"{'Potential policy discrepancy detected requiring administrative verification.' if has_conflicts else 'Policies are consistent across evaluated clauses.'}"
    )

    return PolicyCompareResponse(
        document_a_title=doc_a.title,
        document_b_title=doc_b.title,
        has_conflicts=has_conflicts,
        summary=summary,
        differences=differences,
        detected_conflicts=[
            ConflictItem(
                id=c.id,
                document_id_a=c.document_id_a,
                document_id_b=c.document_id_b,
                doc_a_title=doc_a.title,
                doc_b_title=doc_b.title,
                description=c.description,
                conflict_type=c.conflict_type,
                confidence=c.confidence,
                review_status=c.review_status,
                created_at=c.created_at
            ) for c in detected_conflicts
        ]
    )

@router.get("/conflicts", response_model=List[ConflictItem])
def list_conflicts(
    review_status: Optional[str] = None,
    db: Session = Depends(get_db)
):
    query = db.query(PolicyConflict)
    if review_status:
        query = query.filter(PolicyConflict.review_status == review_status)
    conflicts = query.order_by(PolicyConflict.created_at.desc()).all()
    
    results = []
    for c in conflicts:
        doc_a = db.query(Document).filter(Document.id == c.document_id_a).first()
        doc_b = db.query(Document).filter(Document.id == c.document_id_b).first()
        results.append(ConflictItem(
            id=c.id,
            document_id_a=c.document_id_a,
            document_id_b=c.document_id_b,
            doc_a_title=doc_a.title if doc_a else "Unknown Document A",
            doc_b_title=doc_b.title if doc_b else "Unknown Document B",
            description=c.description,
            conflict_type=c.conflict_type,
            confidence=c.confidence,
            review_status=c.review_status,
            created_at=c.created_at
        ))
    return results

@router.patch("/conflicts/{conflict_id}")
def update_conflict_status(
    conflict_id: str,
    review_status: str,  # 'confirmed_superseded', 'resolved', 'dismissed'
    current_user: Profile = Depends(require_dept_admin),
    db: Session = Depends(get_db)
):
    cf = db.query(PolicyConflict).filter(PolicyConflict.id == conflict_id).first()
    if not cf:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conflict not found")
    
    cf.review_status = review_status
    cf.reviewed_by = current_user.id
    db.commit()
    db.refresh(cf)
    return {"status": "success", "conflict_id": cf.id, "review_status": cf.review_status}
