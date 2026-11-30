import uuid
from app.database.models import Document, DocumentChunk
from app.retrieval.vector_search import VectorSearchEngine, VectorSearchResult
from app.retrieval.keyword_search import KeywordSearchEngine, KeywordSearchResult
from app.retrieval.fusion import RankFusion
from app.retrieval.reranker import CrossEncoderReranker

def test_reciprocal_rank_fusion():
    v1 = VectorSearchResult("c1", "d1", "Content 1", 1, "Sec A", "Doc 1", "1.0", "acad", "2026", 0.95)
    v2 = VectorSearchResult("c2", "d1", "Content 2", 2, "Sec B", "Doc 1", "1.0", "acad", "2026", 0.85)

    k1 = KeywordSearchResult("c2", "d1", "Content 2", 2, "Sec B", "Doc 1", "1.0", "acad", "2026", 8.0)
    k2 = KeywordSearchResult("c3", "d2", "Content 3", 1, "Sec C", "Doc 2", "1.0", "acad", "2026", 5.0)

    fused = RankFusion.fuse([v1, v2], [k1, k2], k=60)
    assert len(fused) == 3
    # c2 was present in both vector and keyword, so its RRF score must be highest!
    assert fused[0].chunk_id == "c2"

def test_reranker_relevance_boost():
    reranker = CrossEncoderReranker()
    cands = RankFusion.fuse([], [], k=60)
    # Test on manual item
    from app.retrieval.fusion import FusedSearchResult
    cand = FusedSearchResult("c1", "d1", "The mandatory attendance required is 75% for placement eligibility.", 14, "Attendance Policy", "Doc 1", "1.0", "acad", "2026", 1, 1, 0.03)
    ranked = reranker.rerank("What is the 75% attendance rule?", [cand])
    assert len(ranked) == 1
    assert ranked[0].rerank_score > 0.5
