import re
from typing import Dict, Any, List
from sqlalchemy.orm import Session

from app.agents.state import AgentState, RetrievedEvidence
from app.core.logging import logger, redact_sensitive_text
from app.retrieval.hybrid_engine import HybridRetrievalEngine


class RetrievalWorkerAgent:
    """Runs hybrid retrieval for each planned query and merges evidence by chunk."""

    def __init__(self, db: Session):
        self.db = db
        self.engine = HybridRetrievalEngine()

    QUERY_STOPWORDS = {
        "what", "when", "where", "who", "whom", "whose", "which", "why", "how", "is", "are",
        "was", "were", "be", "been", "being", "the", "for", "a", "an", "on", "in", "at",
        "to", "of", "and", "or", "can", "could", "should", "would", "does", "do", "did",
        "have", "has", "had", "this", "that", "these", "those", "from", "with", "about",
        "mentioned", "document", "documents", "student", "students", "requirement", "requirements",
        "explain", "relationship", "connected", "relate", "using", "available", "might", "may",
        "please", "exact", "important", "factors", "influence",
    }
    TERM_SYNONYMS = {
        "tuition": {"fee", "fees", "cost", "charge", "charges"},
        "fee": {"tuition", "fees", "cost", "charge", "charges"},
        "hostel": {"accommodation", "dormitory", "housing"},
        "accommodation": {"hostel", "housing", "dormitory"},
        "bonafide": {"certificate", "certification"},
        "certificate": {"bonafide", "certification"},
        "library": {"books", "borrow", "lending"},
        "borrow": {"library", "books", "lending"},
        "portal": {"erp", "login", "website"},
        "deadline": {"due", "date", "period", "application"},
        "attendance": {"presence", "attend"},
        "att": {"attendance", "presence"},
        "attendence": {"attendance", "presence"},
        "milestones": {"milestone", "timeline", "semester", "date"},
        "cie": {"internal", "assessment", "test", "marks"},
        "see": {"semester", "end", "examination", "exam"},
        "supple": {"supplementary", "backlog", "arrear", "reappear"},
        "supply": {"supplementary", "backlog", "arrear", "reappear"},
        "arrear": {"backlog", "supplementary"},
        "hod": {"head", "department", "faculty"},
        "coe": {"controller", "examination"},
        "timetable": {"schedule", "calendar", "dates", "exam"},
        "scholarship": {"scholarships", "financial", "aid", "merit"},
        "transport": {"bus", "shuttle", "commute"},
    }

    GENERIC_TITLE_WORDS = {
        "college", "bmsit", "rules", "rule", "policy", "policies", "document",
        "documents", "official", "academic", "campus", "student", "students",
        "info", "information", "general", "guide", "guidelines", "circular",
        "circulars", "notice", "notices", "handbook", "2024", "2025", "2026",
    }

    @classmethod
    def _query_terms(cls, query: str) -> set:
        terms = {
            term.casefold() for term in re.findall(r"[\w]+(?:[.%/-][\w]+)*", query)
            if term.casefold() not in cls.QUERY_STOPWORDS and len(term) > 1
        }
        expanded = set(terms)
        for term in terms:
            expanded.update(cls.TERM_SYNONYMS.get(term, set()))
        return expanded

    @classmethod
    def _is_relevant_candidate(cls, query: str, evidence: Dict[str, Any]) -> bool:
        source = " ".join(str(evidence.get(key) or "") for key in (
            "document_title", "section_title", "content"
        )).casefold()
        query_terms = cls._query_terms(query)
        if query_terms and query_terms.intersection(re.findall(r"[\w]+(?:[.%/-][\w]+)*", source)):
            return True
        if evidence.get("keyword_rank", 999) < 999:
            return True
        # Keep top semantic matches only when similarity is genuinely meaningful
        return int(evidence.get("vector_rank", 999)) <= 2 and float(evidence.get("vector_score", 0.0)) >= 0.42

    def execute(self, state: AgentState) -> Dict[str, Any]:
        all_evidences: Dict[str, RetrievedEvidence] = {}
        sub_queries = state.get("sub_queries") or [{
            "sub_query": state["query"],
            "target_category": state.get("document_category"),
        }]

        for query_index, sub_query in enumerate(sub_queries, start=1):
            query_text = sub_query["sub_query"]
            category = sub_query.get("target_category") or state.get("document_category")
            logger.info(
                "[RETRIEVAL] subquery_index=%s query=%r category_filter=%s",
                query_index,
                redact_sensitive_text(query_text)[:500],
                category or "none",
            )
            try:
                results = self.engine.retrieve(
                    db=self.db,
                    query=query_text,
                    top_k=6,
                    department_id=state.get("department_id"),
                    document_category=category,
                    academic_year=state.get("academic_year"),
                    use_reranker=True,
                    preferred_categories=state.get("preferred_categories"),
                    expected_answer_type=state.get("expected_answer_type"),
                )
            except Exception as exc:
                logger.error("[RETRIEVAL] Technical retrieval failure: %s", type(exc).__name__)
                return {
                    "evidences": [],
                    "answer_status": "retrieval_error",
                    "reasoning_steps": state.get("reasoning_steps", []) + [f"Retrieval failed due to technical error: {type(exc).__name__}"],
                }

            for result in results:
                cid = str(result.chunk_id)
                did = str(result.document_id)
                existing = all_evidences.get(cid)
                if existing is None:
                    all_evidences[cid] = {
                        "chunk_id": cid,
                        "document_id": did,
                        "content": result.content,
                        "page_number": result.page_number,
                        "section_title": result.section_title,
                        "document_title": result.document_title,
                        "document_version": result.document_version,
                        "document_category": result.document_category,
                        "academic_year": result.academic_year,
                        "score": result.rerank_score,
                        "query_hits": 1,
                        "vector_rank": result.vector_rank,
                        "vector_score": result.vector_score,
                        "keyword_rank": result.keyword_rank,
                        "keyword_score": result.keyword_score,
                        "rrf_score": result.rrf_score,
                    }
                else:
                    existing["score"] = max(existing["score"], result.rerank_score)
                    existing["query_hits"] += 1
                    existing["vector_rank"] = min(existing["vector_rank"], result.vector_rank)
                    existing["keyword_rank"] = min(existing["keyword_rank"], result.keyword_rank)
                    existing["vector_score"] = max(existing["vector_score"], result.vector_score)
                    existing["keyword_score"] = max(existing["keyword_score"], result.keyword_score)
                    existing["rrf_score"] = max(existing["rrf_score"], result.rrf_score)

        original_query = state["query"]
        query_tokens = {
            t.casefold() for t in re.findall(r"[\w]+", original_query)
            if t.casefold() not in self.QUERY_STOPWORDS and t.casefold() not in self.GENERIC_TITLE_WORDS and len(t) > 2
        }

        # Direct title/filename lookup so asking about a specific uploaded document always finds it
        if query_tokens:
            from app.database.models import Document, DocumentChunk
            candidate_docs = (
                self.db.query(Document)
                .filter(Document.processing_status == "indexed")
                .all()
            )
            for doc_obj in candidate_docs:
                title_text = f"{doc_obj.title or ''} {doc_obj.filename or ''}".casefold()
                title_tokens = set(re.findall(r"[\w]+", title_text))
                matched = query_tokens.intersection(title_tokens)
                if len(matched) >= 1:
                    non_title_tokens = query_tokens - title_tokens
                    doc_chunks = (
                        self.db.query(DocumentChunk)
                        .filter(DocumentChunk.document_id == doc_obj.id)
                        .order_by(DocumentChunk.chunk_index.asc())
                        .all()
                    )
                    scored_doc_chunks = []
                    for c in doc_chunks:
                        c_tokens = set(re.findall(r"[\w]+", (c.content or "").casefold()))
                        content_hits = len(query_tokens.intersection(c_tokens))
                        specific_hits = len(non_title_tokens.intersection(c_tokens)) if non_title_tokens else content_hits
                        scored_doc_chunks.append((specific_hits, content_hits, -c.chunk_index, c))
                    scored_doc_chunks.sort(key=lambda item: (item[0], item[1], item[2]), reverse=True)
                    for idx_c, (specific_hits, content_hits, _, c) in enumerate(scored_doc_chunks[:4]):
                        if non_title_tokens and specific_hits == 0 and idx_c >= 2:
                            continue
                        cid = str(c.id)
                        content_bonus = (0.30 * specific_hits) + (0.10 * content_hits)
                        boost = (0.30 * len(matched)) + content_bonus - (idx_c * 0.01)
                        if cid not in all_evidences:
                            all_evidences[cid] = {
                                "chunk_id": cid,
                                "document_id": str(doc_obj.id),
                                "content": c.content,
                                "page_number": c.page_number,
                                "section_title": c.section_title or "General",
                                "document_title": doc_obj.title,
                                "filename": doc_obj.filename,
                                "document_version": doc_obj.version or "1.0",
                                "document_category": doc_obj.document_category,
                                "academic_year": doc_obj.academic_year,
                                "document_status": doc_obj.status,
                                "source_url": c.metadata_json.get("source_url") if isinstance(c.metadata_json, dict) else None,
                                "score": 0.55 + boost,
                                "query_hits": 1 + (1 if specific_hits > 0 else 0),
                                "vector_rank": 1,
                                "vector_score": 0.85,
                                "keyword_rank": 1,
                                "keyword_score": 0.85,
                                "rrf_score": 0.05,
                            }
                        else:
                            all_evidences[cid]["score"] = float(all_evidences[cid].get("score") or 0.0) + boost
                            if specific_hits > 0:
                                all_evidences[cid]["query_hits"] = int(all_evidences[cid].get("query_hits") or 1) + 1

        relevant_evidence = [
            evidence for evidence in all_evidences.values()
            if self._is_relevant_candidate(original_query, evidence)
        ]
        evidence_list = sorted(
            relevant_evidence,
            key=lambda evidence: (-evidence["query_hits"], -evidence["score"], evidence["chunk_id"]),
        )[:10]
        document_ids = sorted({str(evidence["document_id"]) for evidence in evidence_list})
        if document_ids:
            from app.database.models import Document, DocumentChunk
            docs_meta = {
                str(d.id): d
                for d in self.db.query(Document).filter(Document.id.in_(document_ids)).all()
            }
            chunk_ids = [evidence["chunk_id"] for evidence in evidence_list if evidence.get("chunk_id")]
            chunk_urls = {}
            if chunk_ids:
                for c in self.db.query(DocumentChunk.id, DocumentChunk.metadata_json).filter(DocumentChunk.id.in_(chunk_ids)).all():
                    if isinstance(c.metadata_json, dict) and c.metadata_json.get("source_url"):
                        chunk_urls[str(c.id)] = c.metadata_json.get("source_url")
            for evidence in evidence_list:
                doc_obj = docs_meta.get(str(evidence["document_id"]))
                evidence["filename"] = doc_obj.filename if doc_obj else None
                evidence["document_status"] = doc_obj.status if doc_obj else "active"
                evidence["source_url"] = chunk_urls.get(str(evidence.get("chunk_id")))
        logger.info(
            "[RETRIEVAL] final_chunks=%s candidate_chunks=%s removed_irrelevant_chunk_ids=%s document_ids=%s chunk_ids=%s",
            len(evidence_list),
            len(all_evidences),
            sorted(set(all_evidences) - {e["chunk_id"] for e in evidence_list}),
            document_ids,
            [evidence["chunk_id"] for evidence in evidence_list],
        )
        step = f"Retrieved {len(evidence_list)} unique evidence chunks from {len(document_ids)} documents"
        return {
            "evidences": evidence_list,
            "reasoning_steps": state.get("reasoning_steps", []) + [step],
        }
