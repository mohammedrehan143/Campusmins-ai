
from typing import List, Optional
from sqlalchemy.orm import Session

from app.retrieval.vector_search import VectorSearchEngine
from app.retrieval.keyword_search import KeywordSearchEngine
from app.retrieval.fusion import RankFusion, FusedSearchResult
from app.retrieval.reranker import CrossEncoderReranker
from app.core.logging import logger, redact_sensitive_text


class HybridRetrievalEngine:
    """Hybrid RAG retrieval: Vector + Keyword + RRF + Reranker."""

    def __init__(self):
        self.vector_engine = VectorSearchEngine()
        self.keyword_engine = KeywordSearchEngine()
        self.reranker = CrossEncoderReranker()

    def retrieve(
        self,
        db: Session,
        query: str,
        top_k: int = 5,
        department_id: Optional[str] = None,
        document_category: Optional[str] = None,
        academic_year: Optional[str] = None,
        use_reranker: bool = True,
        preferred_categories: Optional[List[str]] = None,
        expected_answer_type: Optional[str] = None,
    ) -> List[FusedSearchResult]:

        # 1. Semantic Vector Search
        vector_candidates = self.vector_engine.search(
            db=db,
            query=query,
            top_k=30,
            department_id=department_id,
            document_category=document_category,
            academic_year=academic_year
        )

        # 2. Keyword Full-Text Search
        keyword_candidates = self.keyword_engine.search(
            db=db,
            query=query,
            top_k=30,
            department_id=department_id,
            document_category=document_category,
            academic_year=academic_year
        )

        for rank, result in enumerate(vector_candidates, start=1):
            logger.info(
                "[RETRIEVAL] method=vector rank=%s chunk_id=%s document_id=%s score=%.6f page=%s",
                rank, result.chunk_id, result.document_id, result.similarity_score, result.page_number,
            )
        for rank, result in enumerate(keyword_candidates, start=1):
            logger.info(
                "[RETRIEVAL] method=keyword rank=%s chunk_id=%s document_id=%s score=%.6f page=%s",
                rank, result.chunk_id, result.document_id, result.keyword_score, result.page_number,
            )

        # 3. Reciprocal Rank Fusion
        fused_candidates = RankFusion.fuse(
            vector_results=vector_candidates,
            keyword_results=keyword_candidates,
            k=60,
            top_k=40
        )
        for rank, result in enumerate(fused_candidates, start=1):
            logger.info(
                "[RRF] rank=%s chunk_id=%s vector_rank=%s keyword_rank=%s score=%.6f",
                rank, result.chunk_id, result.vector_rank, result.keyword_rank, result.rrf_score,
            )

        # 4. Cross-Encoder Reranking
        if use_reranker:
            final_results = self.reranker.rerank(
                query=query,
                candidates=fused_candidates,
                top_k=top_k,
                preferred_categories=preferred_categories,
                expected_answer_type=expected_answer_type,
            )
        else:
            final_results = fused_candidates[:top_k]

        # Reranker scores are ranking signals, not calibrated probabilities.
        # Keep all ranked candidates and only remove empty/duplicate chunks.
        retained: List[FusedSearchResult] = []
        seen = set()
        for result in final_results:
            if result.chunk_id in seen or not result.content.strip():
                continue
            seen.add(result.chunk_id)
            retained.append(result)

        logger.info(
            "[RETRIEVAL] query=%r vector=%s keyword=%s fused=%s reranked=%s retained=%s",
            redact_sensitive_text(query)[:500],
            len(vector_candidates),
            len(keyword_candidates),
            len(fused_candidates),
            len(final_results),
            len(retained),
        )
        for rank, result in enumerate(retained, start=1):
            logger.info(
                "[RERANK] rank=%s chunk_id=%s document_id=%s vector_rank=%s vector_score=%.5f "
                "keyword_rank=%s keyword_score=%.5f rrf_score=%.6f rerank_score=%.4f page=%s",
                rank,
                result.chunk_id,
                result.document_id,
                result.vector_rank,
                result.vector_score,
                result.keyword_rank,
                result.keyword_score,
                result.rrf_score,
                result.rerank_score,
                result.page_number,
            )
        final_ids = {result.chunk_id for result in retained}
        ranked_ids = {result.chunk_id for result in final_results}
        logger.info(
            "[RETRIEVAL] rerank_removed_chunk_ids=%s relevance_filter_removed_chunk_ids=%s",
            [result.chunk_id for result in fused_candidates if result.chunk_id not in ranked_ids],
            [result.chunk_id for result in final_results if result.chunk_id not in final_ids],
        )
        return retained
