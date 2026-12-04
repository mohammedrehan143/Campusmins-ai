import json
import uuid
import re
from typing import List, Optional, Dict, Any, Tuple
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.core.config import settings
from app.database.session import get_db
from app.database.models import Document, DocumentChunk, PolicyConflict, Profile
from app.schemas.policy import (
    PolicyCompareRequest,
    PolicyCompareResponse,
    ConflictItem,
    PolicyCitation,
    PolicyChangeItem,
)
from app.security.roles import get_current_user, require_dept_admin
from app.services.llm import generate_grounded_answer

router = APIRouter()


def _determine_newer_document(doc_a: Document, doc_b: Document) -> Tuple[str, str]:
    """Determine which policy is newer only when source dates/years establish it."""
    if doc_a.effective_date and doc_b.effective_date:
        if doc_a.effective_date > doc_b.effective_date:
            return "document_a", f"{doc_a.title} has a later effective date ({doc_a.effective_date} vs {doc_b.effective_date})."
        if doc_b.effective_date > doc_a.effective_date:
            return "document_b", f"{doc_b.title} has a later effective date ({doc_b.effective_date} vs {doc_a.effective_date})."
        return "equal", f"Both documents share the same effective date ({doc_a.effective_date})."

    def _parse_year(val: Optional[str]) -> Optional[int]:
        if not val:
            return None
        m = re.search(r"(20\d{2})", val)
        return int(m.group(1)) if m else None

    ya = _parse_year(doc_a.academic_year)
    yb = _parse_year(doc_b.academic_year)
    if ya is not None and yb is not None and ya != yb:
        if ya > yb:
            return "document_a", f"{doc_a.title} targets a newer academic year ({doc_a.academic_year} vs {doc_b.academic_year})."
        return "document_b", f"{doc_b.title} targets a newer academic year ({doc_b.academic_year} vs {doc_a.academic_year})."

    if doc_a.academic_year == doc_b.academic_year and doc_a.version and doc_b.version and doc_a.version != doc_b.version:
        try:
            va = tuple(int(p) for p in re.findall(r"\d+", doc_a.version))
            vb = tuple(int(p) for p in re.findall(r"\d+", doc_b.version))
            if va and vb and va != vb:
                if va > vb:
                    return "document_a", f"{doc_a.title} has a higher version (v{doc_a.version} vs v{doc_b.version}) for {doc_a.academic_year}."
                return "document_b", f"{doc_b.title} has a higher version (v{doc_b.version} vs v{doc_a.version}) for {doc_b.academic_year}."
        except ValueError:
            pass

    return "undetermined", "Source dates and versions do not conclusively establish which document is newer."


def _find_chunk_citation(doc: Document, chunks: List[DocumentChunk], needle: str, fallback_page: int = 1) -> Optional[PolicyCitation]:
    if not chunks:
        return None
    needle_low = (needle or "").lower()
    for c in chunks:
        if needle_low and needle_low in (c.content or "").lower():
            return PolicyCitation(
                document_id=str(doc.id),
                document_title=doc.title,
                filename=doc.filename,
                page_number=c.page_number,
                snippet=(c.content or "").strip().replace("\n", " ")[:320],
            )
    first = chunks[0]
    return PolicyCitation(
        document_id=str(doc.id),
        document_title=doc.title,
        filename=doc.filename,
        page_number=fallback_page or first.page_number,
        snippet=(first.content or "").strip().replace("\n", " ")[:320],
    )


def _extract_deterministic_changes(
    doc_a: Document,
    doc_b: Document,
    chunks_a: List[DocumentChunk],
    chunks_b: List[DocumentChunk],
) -> Tuple[List[PolicyChangeItem], List[PolicyChangeItem], List[PolicyChangeItem], List[Dict[str, Any]]]:
    """Deterministic, strictly source-grounded rule comparison across key policy dimensions."""
    text_a = "\n".join(c.content for c in chunks_a)
    text_b = "\n".join(c.content for c in chunks_b)

    added: List[PolicyChangeItem] = []
    removed: List[PolicyChangeItem] = []
    modified: List[PolicyChangeItem] = []
    differences: List[Dict[str, Any]] = []

    rule_patterns = [
        ("Minimum Attendance", r"\b(\d{2,3}(?:\.\d+)?%)\s+(?:attendance|minimum)"),
        ("Attendance Condonation", r"(?:condonation|medical)[^.\n]{0,60}?(\d{2,3}(?:\.\d+)?%)"),
        ("CGPA / Grade Threshold", r"\b((?:CGPA|SGPA)\s*(?:of|>=|<=|>|<|:)?\s*\d+(?:\.\d+)?)"),
        ("Backlog Limit", r"\b(\d+\s+(?:active\s+)?(?:backlog|backlogs))"),
        ("Fee / Amount", r"((?:Rs\.?|INR|₹)\s*[\d,]+)"),
        ("Dates & Deadlines", r"\b(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{4})\b"),
    ]

    for topic, pattern in rule_patterns:
        matches_a = list(dict.fromkeys(re.findall(pattern, text_a, re.IGNORECASE)))
        matches_b = list(dict.fromkeys(re.findall(pattern, text_b, re.IGNORECASE)))
        if not matches_a and not matches_b:
            continue

        val_a = ", ".join(matches_a[:3]) if matches_a else None
        val_b = ", ".join(matches_b[:3]) if matches_b else None
        cit_a = _find_chunk_citation(doc_a, chunks_a, matches_a[0]) if matches_a else None
        cit_b = _find_chunk_citation(doc_b, chunks_b, matches_b[0]) if matches_b else None

        if val_a and not val_b:
            removed.append(PolicyChangeItem(
                change_type="removed",
                topic=topic,
                document_a_value=val_a,
                document_b_value=None,
                practical_impact=f"'{topic}' ({val_a}) appears in {doc_a.title} but is not stated in {doc_b.title}.",
                doc_a_citation=cit_a,
                doc_b_citation=None,
            ))
            differences.append({"clause": topic, "document_a_value": val_a, "document_b_value": "Not specified", "status": "removed"})
        elif val_b and not val_a:
            added.append(PolicyChangeItem(
                change_type="added",
                topic=topic,
                document_a_value=None,
                document_b_value=val_b,
                practical_impact=f"'{topic}' ({val_b}) is introduced in {doc_b.title} and was not present in {doc_a.title}.",
                doc_a_citation=None,
                doc_b_citation=cit_b,
            ))
            differences.append({"clause": topic, "document_a_value": "Not specified", "document_b_value": val_b, "status": "added"})
        elif val_a and val_b and val_a.lower() != val_b.lower():
            modified.append(PolicyChangeItem(
                change_type="modified",
                topic=topic,
                document_a_value=val_a,
                document_b_value=val_b,
                practical_impact=f"'{topic}' differs between {doc_a.title} ({val_a}) and {doc_b.title} ({val_b}), which may change student eligibility or compliance.",
                doc_a_citation=cit_a,
                doc_b_citation=cit_b,
            ))
            differences.append({"clause": topic, "document_a_value": val_a, "document_b_value": val_b, "status": "conflict"})

    return added, removed, modified, differences


def _llm_enrich_policy_diff(
    doc_a: Document,
    doc_b: Document,
    chunks_a: List[DocumentChunk],
    chunks_b: List[DocumentChunk],
    topic_focus: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    if (settings.ENVIRONMENT or "").lower() == "test" or not settings.GROQ_API_KEY:
        return None
    if not chunks_a or not chunks_b:
        return None

    ctx_a = "\n".join(f"[A p.{c.page_number}] {c.content[:700]}" for c in chunks_a[:6])
    ctx_b = "\n".join(f"[B p.{c.page_number}] {c.content[:700]}" for c in chunks_b[:6])
    focus_line = f"Focus especially on: {topic_focus}\n" if topic_focus else ""

    prompt = (
        f"Compare two institutional policy documents strictly from the provided excerpts.\n"
        f"{focus_line}"
        f"Document A: {doc_a.title} (Year: {doc_a.academic_year}, v{doc_a.version})\n{ctx_a}\n\n"
        f"Document B: {doc_b.title} (Year: {doc_b.academic_year}, v{doc_b.version})\n{ctx_b}\n\n"
        "Return ONLY valid JSON with keys: summary (string), added (list of {topic, value_b, page_b, impact}), "
        "removed (list of {topic, value_a, page_a, impact}), modified (list of {topic, value_a, page_a, value_b, page_b, impact}). "
        "Never invent rules or numbers not present in the excerpts."
    )
    raw, _ = generate_grounded_answer([
        {"role": "system", "content": "You are a strict policy-diff auditor. Output valid JSON only."},
        {"role": "user", "content": prompt},
    ])
    if not raw:
        return None
    try:
        m = re.search(r"\{.*\}", raw, re.DOTALL)
        return json.loads(m.group(0) if m else raw)
    except Exception:
        return None


@router.post("/compare", response_model=PolicyCompareResponse)
def compare_policies(
    req: PolicyCompareRequest,
    db: Session = Depends(get_db)
):
    doc_a = db.query(Document).filter(Document.id == req.document_id_a).first()
    doc_b = db.query(Document).filter(Document.id == req.document_id_b).first()

    if not doc_a or not doc_b:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="One or both documents not found")

    chunks_a = db.query(DocumentChunk).filter(DocumentChunk.document_id == doc_a.id).order_by(DocumentChunk.chunk_index.asc()).all()
    chunks_b = db.query(DocumentChunk).filter(DocumentChunk.document_id == doc_b.id).order_by(DocumentChunk.chunk_index.asc()).all()

    newer_doc, newer_reason = _determine_newer_document(doc_a, doc_b)
    added_rules, removed_rules, modified_rules, differences = _extract_deterministic_changes(doc_a, doc_b, chunks_a, chunks_b)

    llm_diff = _llm_enrich_policy_diff(doc_a, doc_b, chunks_a, chunks_b, req.topic_focus)
    llm_summary = None
    if isinstance(llm_diff, dict):
        llm_summary = llm_diff.get("summary")
        if not added_rules and isinstance(llm_diff.get("added"), list):
            for item in llm_diff["added"][:6]:
                if isinstance(item, dict) and item.get("topic") and item.get("value_b"):
                    added_rules.append(PolicyChangeItem(
                        change_type="added",
                        topic=str(item["topic"]),
                        document_a_value=None,
                        document_b_value=str(item["value_b"]),
                        practical_impact=str(item.get("impact") or "Introduced in Document B."),
                        doc_b_citation=_find_chunk_citation(doc_b, chunks_b, str(item["value_b"]), int(item.get("page_b") or 1)),
                    ))
        if not removed_rules and isinstance(llm_diff.get("removed"), list):
            for item in llm_diff["removed"][:6]:
                if isinstance(item, dict) and item.get("topic") and item.get("value_a"):
                    removed_rules.append(PolicyChangeItem(
                        change_type="removed",
                        topic=str(item["topic"]),
                        document_a_value=str(item["value_a"]),
                        document_b_value=None,
                        practical_impact=str(item.get("impact") or "Present in Document A, absent in Document B."),
                        doc_a_citation=_find_chunk_citation(doc_a, chunks_a, str(item["value_a"]), int(item.get("page_a") or 1)),
                    ))
        if not modified_rules and isinstance(llm_diff.get("modified"), list):
            for item in llm_diff["modified"][:6]:
                if isinstance(item, dict) and item.get("topic") and item.get("value_a") and item.get("value_b"):
                    modified_rules.append(PolicyChangeItem(
                        change_type="modified",
                        topic=str(item["topic"]),
                        document_a_value=str(item["value_a"]),
                        document_b_value=str(item["value_b"]),
                        practical_impact=str(item.get("impact") or "Rule modified between Document A and Document B."),
                        doc_a_citation=_find_chunk_citation(doc_a, chunks_a, str(item["value_a"]), int(item.get("page_a") or 1)),
                        doc_b_citation=_find_chunk_citation(doc_b, chunks_b, str(item["value_b"]), int(item.get("page_b") or 1)),
                    ))
                    differences.append({
                        "clause": str(item["topic"]),
                        "document_a_value": str(item["value_a"]),
                        "document_b_value": str(item["value_b"]),
                        "status": "conflict",
                    })

    has_conflicts = len(modified_rules) > 0 or any(d.get("status") == "conflict" for d in differences)
    detected_conflicts = []

    for mod in modified_rules:
        if "attendance" in mod.topic.lower() or mod.document_a_value != mod.document_b_value:
            conflict_desc = (
                f"{mod.topic} mismatch: '{doc_a.title}' ({doc_a.academic_year}) states {mod.document_a_value} "
                f"while '{doc_b.title}' ({doc_b.academic_year}) states {mod.document_b_value}."
            )
            existing_cf = db.query(PolicyConflict).filter(
                PolicyConflict.document_id_a == doc_a.id,
                PolicyConflict.document_id_b == doc_b.id,
                PolicyConflict.description == conflict_desc,
            ).first()
            if not existing_cf:
                cf = PolicyConflict(
                    id=str(uuid.uuid4()),
                    document_id_a=doc_a.id,
                    document_id_b=doc_b.id,
                    description=conflict_desc,
                    conflict_type="policy_divergence",
                    confidence=0.92,
                    review_status="pending",
                )
                db.add(cf)
                db.commit()
                db.refresh(cf)
                detected_conflicts.append(cf)
            else:
                detected_conflicts.append(existing_cf)
            break

    citations_a = [
        PolicyCitation(
            document_id=str(doc_a.id),
            document_title=doc_a.title,
            filename=doc_a.filename,
            page_number=c.page_number,
            snippet=(c.content or "").strip().replace("\n", " ")[:320],
        )
        for c in chunks_a[:4]
    ]
    citations_b = [
        PolicyCitation(
            document_id=str(doc_b.id),
            document_title=doc_b.title,
            filename=doc_b.filename,
            page_number=c.page_number,
            snippet=(c.content or "").strip().replace("\n", " ")[:320],
        )
        for c in chunks_b[:4]
    ]

    summary = llm_summary or (
        f"Compared '{doc_a.title}' (Year: {doc_a.academic_year}, v{doc_a.version}) with "
        f"'{doc_b.title}' (Year: {doc_b.academic_year}, v{doc_b.version}). "
        f"Found {len(added_rules)} added, {len(removed_rules)} removed, and {len(modified_rules)} modified rule(s)."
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
        ],
        document_a_meta={
            "id": str(doc_a.id),
            "title": doc_a.title,
            "filename": doc_a.filename,
            "academic_year": doc_a.academic_year,
            "version": doc_a.version,
            "effective_date": str(doc_a.effective_date) if doc_a.effective_date else None,
            "status": doc_a.status,
        },
        document_b_meta={
            "id": str(doc_b.id),
            "title": doc_b.title,
            "filename": doc_b.filename,
            "academic_year": doc_b.academic_year,
            "version": doc_b.version,
            "effective_date": str(doc_b.effective_date) if doc_b.effective_date else None,
            "status": doc_b.status,
        },
        newer_document=newer_doc,
        newer_document_reason=newer_reason,
        added_rules=added_rules,
        removed_rules=removed_rules,
        modified_rules=modified_rules,
        citations_a=citations_a,
        citations_b=citations_b,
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
