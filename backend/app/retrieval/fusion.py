from typing import List, Dict, Any
from app.retrieval.vector_search import VectorSearchResult
from app.retrieval.keyword_search import KeywordSearchResult

class FusedSearchResult:
    def __init__(
        self,
        chunk_id: str,
        document_id: str,
        content: str,
        page_number: int,
        section_title: str,
        document_title: str,
        document_version: str,
        document_category: str,
        academic_year: str,
        vector_rank: int = 999,
        keyword_rank: int = 999,
        rrf_score: float = 0.0,
        rerank_score: float = 0.0,
        vector_score: float = 0.0,
        keyword_score: float = 0.0,
        document_status: str = "active",
    ):
        self.chunk_id = chunk_id
        self.document_id = document_id
        self.content = content
        self.page_number = page_number
        self.section_title = section_title
        self.document_title = document_title
        self.document_version = document_version
        self.document_category = document_category
        self.academic_year = academic_year
        self.vector_rank = vector_rank
        self.keyword_rank = keyword_rank
        self.rrf_score = rrf_score
        self.rerank_score = rerank_score
        self.vector_score = vector_score
        self.keyword_score = keyword_score
        self.document_status = document_status

class RankFusion:
    """Reciprocal Rank Fusion (RRF) algorithm to combine semantic and lexical ranks."""

    @staticmethod
    def fuse(
        vector_results: List[VectorSearchResult],
        keyword_results: List[KeywordSearchResult],
        k: int = 60,
        top_k: int = 15
    ) -> List[FusedSearchResult]:
        chunk_map: Dict[str, Dict[str, Any]] = {}

        # 1. Process vector results
        for rank, res in enumerate(vector_results, start=1):
            if res.chunk_id not in chunk_map:
                chunk_map[res.chunk_id] = {
                    "data": res,
                    "vector_rank": rank,
                    "keyword_rank": 999,
                    "rrf_score": 1.0 / (k + rank),
                    "vector_score": res.similarity_score,
                    "keyword_score": 0.0,
                }
            else:
                chunk_map[res.chunk_id]["vector_rank"] = rank
                chunk_map[res.chunk_id]["rrf_score"] += 1.0 / (k + rank)
                chunk_map[res.chunk_id]["vector_score"] = res.similarity_score

        # 2. Process keyword results
        for rank, res in enumerate(keyword_results, start=1):
            if res.chunk_id not in chunk_map:
                chunk_map[res.chunk_id] = {
                    "data": res,
                    "vector_rank": 999,
                    "keyword_rank": rank,
                    "rrf_score": 1.0 / (k + rank),
                    "vector_score": 0.0,
                    "keyword_score": res.keyword_score,
                }
            else:
                chunk_map[res.chunk_id]["keyword_rank"] = rank
                chunk_map[res.chunk_id]["rrf_score"] += 1.0 / (k + rank)
                chunk_map[res.chunk_id]["keyword_score"] = res.keyword_score

        # 3. Create FusedSearchResult items
        fused: List[FusedSearchResult] = []
        for c_id, item in chunk_map.items():
            base = item["data"]
            fused.append(FusedSearchResult(
                chunk_id=c_id,
                document_id=base.document_id,
                content=base.content,
                page_number=base.page_number,
                section_title=base.section_title,
                document_title=base.document_title,
                document_version=base.document_version,
                document_category=base.document_category,
                academic_year=base.academic_year,
                vector_rank=item["vector_rank"],
                keyword_rank=item["keyword_rank"],
                rrf_score=item["rrf_score"],
                vector_score=item["vector_score"],
                keyword_score=item["keyword_score"],
                document_status=getattr(base, "document_status", "active"),
            ))

        fused.sort(key=lambda x: (-x.rrf_score, min(x.vector_rank, x.keyword_rank), x.chunk_id))
        return fused[:top_k]
