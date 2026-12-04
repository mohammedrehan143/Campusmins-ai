import re
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional, Set
from sqlalchemy.orm import Session

from app.core.logging import logger
from app.database.models import Document, DocumentChunk, KnowledgeGap


class KnowledgeGapService:
    """Manages Knowledge Gap detection, duplicate grouping, and document relevance verification."""

    ACTIVE_STATUSES = ("pending", "under_review", "document_uploaded", "open")

    TOPIC_RULES = (
        ("Attendance", ("attendance", "attendence", "condonation", "shortage", "detention")),
        ("Examinations", ("exam", "examination", "cie", "see", "revaluation", "photocopy", "supplementary", "timetable", "marks", "grade")),
        ("Placements", ("placement", "placements", "internship", "internships", "backlog", "backlogs", "cgpa", "recruiter")),
        ("Hostel", ("hostel", "accommodation", "curfew", "warden", "mess", "dormitory")),
        ("Fees", ("fee", "fees", "tuition", "payment", "refund", "fine")),
        ("Library", ("library", "book", "books", "borrow", "borrowing", "nptel")),
        ("Scholarships", ("scholarship", "scholarships", "financial aid", "stipend")),
        ("Departments", ("aiml", "cse", "ise", "ece", "eee", "mechanical", "civil", "hod", "sections", "branch")),
        ("Admissions", ("admission", "admissions", "comedk", "kcet", "transfer", "change of branch")),
    )

    FILLER_WORDS = {
        "what", "is", "are", "the", "a", "an", "for", "to", "in", "of", "on", "do", "does",
        "did", "i", "we", "you", "my", "our", "how", "much", "many", "need", "needed",
        "required", "require", "can", "could", "be", "write", "sit", "for", "get", "there",
        "please", "tell", "me", "about", "college", "bmsit", "semester", "exams", "exam",
        "examination", "examinations", "minimum", "requirement", "requirements",
    }

    # Sub-intent qualifiers that distinguish genuinely different questions sharing a topic word
    SUB_INTENT_MARKERS = {
        "condone", "condoned", "condonation", "medical", "shortage", "detention",
        "check", "portal", "skill", "lab", "revaluation", "photocopy", "fail",
        "supplementary", "backlog", "backlogs", "cgpa", "register", "registration",
        "internship", "timetable", "curfew", "allocation", "apply", "deadline",
        "late", "borrow", "return", "hod", "sections", "exchange", "funding",
        "helicopter", "cryptocurrency", "swimming",
    }

    @classmethod
    def detect_topic(cls, query: str) -> str:
        q = (query or "").casefold()
        for topic, keywords in cls.TOPIC_RULES:
            if any(re.search(rf"\b{re.escape(kw)}\b", q) for kw in keywords):
                return topic
        return "General"

    @classmethod
    def normalize_query(cls, query: str) -> str:
        cleaned = re.sub(r"[^\w\s]", " ", (query or "").casefold())
        return re.sub(r"\s+", " ", cleaned).strip()[:500]

    @classmethod
    def _semantic_tokens(cls, query: str) -> Set[str]:
        norm = cls.normalize_query(query)
        return {t for t in norm.split() if len(t) > 1 and t not in cls.FILLER_WORDS}

    @classmethod
    def _sub_intents(cls, query: str) -> Set[str]:
        words = set(cls.normalize_query(query).split())
        return words.intersection(cls.SUB_INTENT_MARKERS)

    @classmethod
    def _is_equivalent_question(cls, q_new: str, topic_new: str, existing: KnowledgeGap) -> bool:
        norm_new = cls.normalize_query(q_new)
        if norm_new == existing.normalized_query:
            return True

        existing_topic = existing.detected_topic or cls.detect_topic(existing.query)
        if topic_new != existing_topic:
            return False

        # Never merge if one question has a distinct sub-intent marker (e.g. condonation vs general attendance)
        if cls._sub_intents(q_new) != cls._sub_intents(existing.query):
            return False

        t_new = cls._semantic_tokens(q_new)
        t_old = cls._semantic_tokens(existing.query)
        if not t_new or not t_old:
            return False

        jaccard = len(t_new & t_old) / len(t_new | t_old)
        if jaccard >= 0.70:
            return True

        # Check against stored variations as well
        for var in (existing.question_variations or []):
            if cls.normalize_query(var) == norm_new:
                return True
            t_var = cls._semantic_tokens(var)
            if t_var and (len(t_new & t_var) / len(t_new | t_var)) >= 0.72:
                return True

        return False

    @classmethod
    def record_gap(
        cls,
        db: Session,
        *,
        query: str,
        missing_detail: Optional[str] = None,
        user_id: Optional[str] = None,
        conversation_id: Optional[str] = None,
        department_id: Optional[str] = None,
    ) -> KnowledgeGap:
        norm_query = cls.normalize_query(query)
        topic = cls.detect_topic(query)
        now_iso = datetime.utcnow().isoformat()

        # Lock candidate active rows on PostgreSQL when supported to prevent duplicate races
        q_builder = db.query(KnowledgeGap).filter(KnowledgeGap.status.in_(cls.ACTIVE_STATUSES))
        try:
            dialect = db.bind.dialect.name if db.bind else "sqlite"
            if dialect == "postgresql":
                q_builder = q_builder.with_for_update()
        except Exception:
            pass

        active_gaps = q_builder.all()

        matched: Optional[KnowledgeGap] = None
        for gap in active_gaps:
            if gap.normalized_query == norm_query:
                matched = gap
                break
        if matched is None:
            for gap in active_gaps:
                if cls._is_equivalent_question(query, topic, gap):
                    matched = gap
                    break

        if matched is not None:
            matched.occurrence_count = (matched.occurrence_count or 1) + 1
            if conversation_id:
                matched.conversation_id = conversation_id
            if missing_detail:
                matched.missing_detail = missing_detail
            matched.admin_notified = True
            if not matched.detected_topic:
                matched.detected_topic = topic

            variations = list(matched.question_variations or [])
            if query.strip() and query.strip() != matched.query and query.strip() not in variations:
                variations.append(query.strip())
                matched.question_variations = variations

            history = list(matched.activity_history or [])
            history.append({
                "action": "duplicate_request_merged",
                "from_status": matched.status,
                "to_status": matched.status,
                "actor_id": user_id,
                "note": f"Merged similar student question (count={matched.occurrence_count}): {query.strip()[:200]}",
                "timestamp": now_iso,
            })
            matched.activity_history = history
            db.commit()
            db.refresh(matched)
            logger.info("[KNOWLEDGE_GAP] Merged into existing gap_id=%s count=%s topic=%s", matched.id, matched.occurrence_count, matched.detected_topic)
            return matched

        new_gap = KnowledgeGap(
            id=str(uuid.uuid4()),
            query=query.strip(),
            normalized_query=norm_query,
            detected_topic=topic,
            department_id=department_id,
            missing_detail=missing_detail,
            question_variations=[],
            user_id=user_id,
            conversation_id=conversation_id,
            status="pending",
            occurrence_count=1,
            admin_notified=True,
            admin_notes=[],
            activity_history=[{
                "action": "created",
                "from_status": None,
                "to_status": "pending",
                "actor_id": user_id,
                "note": "Created automatically from insufficient-evidence chat response.",
                "timestamp": now_iso,
            }],
        )
        db.add(new_gap)
        db.commit()
        db.refresh(new_gap)
        logger.info("[KNOWLEDGE_GAP] Created new gap_id=%s topic=%s", new_gap.id, topic)
        return new_gap

    @classmethod
    def verify_document_relevance(cls, db: Session, gap: KnowledgeGap, doc: Document) -> Dict[str, Any]:
        """Verify that the associated document is indexed, has embeddings, and answers the gap query."""
        from app.retrieval.hybrid_engine import HybridRetrievalEngine
        from app.agents.evidence_selector import EvidenceSelectionAgent
        from app.agents.reasoning import ReasoningAgent
        from app.agents.verification import VerificationAgent

        now_iso = datetime.utcnow().isoformat()

        if doc.processing_status != "indexed" or (doc.chunk_count or 0) <= 0:
            return {
                "verified": False,
                "document_id": str(doc.id),
                "document_title": doc.title,
                "matched_chunks": 0,
                "evidence_snippets": [],
                "reason": f"Document is not yet indexed (status={doc.processing_status}, chunks={doc.chunk_count or 0}).",
                "verified_at": now_iso,
            }

        chunks = db.query(DocumentChunk).filter(DocumentChunk.document_id == doc.id).all()
        embedded_chunks = [c for c in chunks if c.embedding is not None]
        if not chunks or len(embedded_chunks) == 0:
            return {
                "verified": False,
                "document_id": str(doc.id),
                "document_title": doc.title,
                "matched_chunks": 0,
                "evidence_snippets": [],
                "reason": "Document has no stored vector embeddings.",
                "verified_at": now_iso,
            }

        engine = HybridRetrievalEngine()
        queries_to_test = [gap.query] + list(gap.question_variations or [])[:2]
        matched_doc_evidences: List[Dict[str, Any]] = []

        for q_text in queries_to_test:
            results = engine.retrieve(
                db=db,
                query=q_text,
                top_k=6,
                use_reranker=True,
            )
            for idx, r in enumerate(results, start=1):
                if str(r.document_id) == str(doc.id):
                    matched_doc_evidences.append({
                        "chunk_id": str(r.chunk_id),
                        "document_id": str(r.document_id),
                        "content": r.content,
                        "page_number": r.page_number,
                        "section_title": r.section_title,
                        "document_title": r.document_title,
                        "document_version": r.document_version,
                        "document_category": r.document_category,
                        "academic_year": r.academic_year,
                        "document_status": getattr(r, "document_status", "active"),
                        "score": r.rerank_score,
                        "evidence_ref": f"E{idx}",
                    })

        if not matched_doc_evidences:
            return {
                "verified": False,
                "document_id": str(doc.id),
                "document_title": doc.title,
                "matched_chunks": 0,
                "evidence_snippets": [],
                "reason": "The uploaded document was indexed, but hybrid retrieval did not find relevant passages for this question.",
                "verified_at": now_iso,
            }

        # Run strict EvidenceSelectionAgent + VerificationAgent check
        selection = EvidenceSelectionAgent.execute({
            "query": gap.query,
            "evidences": matched_doc_evidences,
            "intent": "policy_inquiry",
            "query_subject": "general",
            "is_multi_hop": False,
            "reasoning_steps": [],
        })
        selected = selection.get("evidences", [])
        if not selected:
            return {
                "verified": False,
                "document_id": str(doc.id),
                "document_title": doc.title,
                "matched_chunks": 0,
                "evidence_snippets": [],
                "reason": "The document's retrieved passages did not pass relevance verification for the student's question.",
                "verified_at": now_iso,
            }

        for idx, ev in enumerate(selected, start=1):
            ev["evidence_ref"] = f"E{idx}"

        draft = ReasoningAgent._deterministic_synthesis(gap.query, selected)
        if not draft or draft == "INSUFFICIENT_EVIDENCE":
            return {
                "verified": False,
                "document_id": str(doc.id),
                "document_title": doc.title,
                "matched_chunks": len(selected),
                "evidence_snippets": [ev["content"][:220] for ev in selected[:2]],
                "reason": "The document does not contain a verifiable answer to the question.",
                "verified_at": now_iso,
            }

        ver = VerificationAgent.execute({
            "query": gap.query,
            "evidences": selected,
            "context_evidences": selected,
            "reasoning_summary": draft,
            "reasoning_steps": [],
            "answer_status": "grounded",
        })
        if not ver.get("verification_passed"):
            return {
                "verified": False,
                "document_id": str(doc.id),
                "document_title": doc.title,
                "matched_chunks": len(selected),
                "evidence_snippets": [ev["content"][:220] for ev in selected[:2]],
                "reason": ver.get("final_answer") or "Evidence verification failed for this document.",
                "verified_at": now_iso,
            }

        return {
            "verified": True,
            "document_id": str(doc.id),
            "document_title": doc.title,
            "matched_chunks": len(selected),
            "evidence_snippets": [
                {"page": ev["page_number"], "section": ev.get("section_title"), "snippet": ev["content"][:240]}
                for ev in selected[:3]
            ],
            "reason": f"Verified {len(selected)} supporting passage(s) in '{doc.title}'.",
            "verified_at": now_iso,
        }
