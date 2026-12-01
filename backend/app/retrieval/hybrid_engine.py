
from typing import List, Optional
from sqlalchemy.orm import Session

from app.retrieval.vector_search import VectorSearchEngine
from app.retrieval.keyword_search import KeywordSearchEngine
from app.retrieval.fusion import RankFusion, FusedSearchResult
from app.retrieval.reranker import CrossEncoderReranker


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
        use_reranker: bool = True
    ) -> List[FusedSearchResult]:

        # 1. Semantic Vector Search
        vector_candidates = self.vector_engine.search(
            db=db,
            query=query,
            top_k=20,
            department_id=department_id,
            document_category=document_category,
            academic_year=academic_year
        )

        # 2. Keyword Full-Text Search
        keyword_candidates = self.keyword_engine.search(
            db=db,
            query=query,
            top_k=20,
            department_id=department_id,
            document_category=document_category,
            academic_year=academic_year
        )

        # 3. Reciprocal Rank Fusion
        fused_candidates = RankFusion.fuse(
            vector_results=vector_candidates,
            keyword_results=keyword_candidates,
            k=60,
            top_k=15
        )

        # 4. Cross-Encoder Reranking
        if use_reranker:
            final_results = self.reranker.rerank(
                query=query,
                candidates=fused_candidates,
                top_k=top_k
            )
        else:
            final_results = fused_candidates[:top_k]

        # 5. Relevance Filtering
        MIN_RERANK_SCORE = 0.65

        for result in final_results:
            print(
                f"[RAG] {result.document_title} | "
                f"Rerank Score: {result.rerank_score}"
            )

        filtered_results = [
            result for result in final_results
            if result.rerank_score >= MIN_RERANK_SCORE
        ]

        print(
            f"[RAG] Retrieved: {len(final_results)} | "
            f"After filtering: {len(filtered_results)}"
        )

        return filtered_results
