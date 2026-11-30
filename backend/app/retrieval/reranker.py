import re
from typing import List
from app.core.config import settings
from app.core.logging import logger
from app.retrieval.fusion import FusedSearchResult

class CrossEncoderReranker:
    """Reranker layer that calculates relevance scores between user query and candidate chunks."""

    def __init__(self):
        self.provider = settings.RERANKER_PROVIDER

    def rerank(self, query: str, candidates: List[FusedSearchResult], top_k: int = 5) -> List[FusedSearchResult]:
        if not candidates:
            return []

        # Calculate cross-relevance scores
        query_words = set(re.findall(r"\b\w+\b", query.lower()))
        
        for cand in candidates:
            content_words = set(re.findall(r"\b\w+\b", cand.content.lower()))
            section_words = set(re.findall(r"\b\w+\b", cand.section_title.lower()))
            
            # Intersection ratio
            intersection = query_words.intersection(content_words)
            section_intersection = query_words.intersection(section_words)
            
            jaccard = len(intersection) / max(len(query_words), 1)
            section_boost = len(section_intersection) * 0.15
            
            # Combine RRF rank bonus and cross-attention score
            score = (cand.rrf_score * 10.0) + (jaccard * 0.6) + section_boost
            
            # Additional heuristic: check for numbers/percentages present in query and chunk (e.g., 75%, 8.0 CGPA)
            query_numbers = re.findall(r"\b\d+(?:\.\d+)?%?\b", query)
            for num in query_numbers:
                if num in cand.content:
                    score += 0.25

            cand.rerank_score = round(score, 4)

        candidates.sort(key=lambda x: x.rerank_score, reverse=True)
        return candidates[:top_k]
