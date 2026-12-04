import re
from typing import List
from app.core.config import settings
from app.core.logging import logger
from app.retrieval.fusion import FusedSearchResult

class CrossEncoderReranker:
    """Lightweight lexical reranker; scores are ranking signals, not probabilities."""

    STOPWORDS = {
        "what", "when", "where", "who", "why", "how", "is", "are", "was", "were",
        "the", "for", "a", "an", "on", "in", "at", "to", "of", "and", "or",
        "can", "could", "should", "would", "does", "do", "did", "have", "has",
        "this", "that", "these", "those", "from", "with", "about", "mentioned",
        "exact", "please", "student", "students",
    }

    def __init__(self):
        self.provider = settings.RERANKER_PROVIDER

    def rerank(self, query: str, candidates: List[FusedSearchResult], top_k: int = 5) -> List[FusedSearchResult]:
        if not candidates:
            return []

        # Calculate cross-relevance scores
        query_words = {
            token for token in re.findall(r"[\w]+(?:[.%/-][\w]+)*", query.lower())
            if token not in self.STOPWORDS and len(token) > 1
        }
        
        for cand in candidates:
            content_words = set(re.findall(r"[\w]+(?:[.%/-][\w]+)*", cand.content.lower()))
            section_words = set(re.findall(r"[\w]+(?:[.%/-][\w]+)*", f"{cand.document_title or ''} {cand.section_title or ''}".lower()))
            
            # Intersection ratio
            intersection = query_words.intersection(content_words)
            section_intersection = query_words.intersection(section_words)
            
            query_coverage = len(intersection) / max(len(query_words), 1)
            section_coverage = len(section_intersection) / max(len(query_words), 1)
            
            # Keep score components for ordering only; no relevance threshold is applied.
            score = (cand.rrf_score * 20.0) + (query_coverage * 0.65) + (section_coverage * 0.2)
            if query.strip().casefold() in cand.content.casefold():
                score += 0.25
            
            # Exact amounts, dates, percentages, and clause numbers are strong lexical evidence.
            query_numbers = re.findall(r"(?<!\w)\d[\d,]*(?:\.\d+)?\s*(?:%|percent)?", query, re.IGNORECASE)
            normalized_content = re.sub(r"(?<=\d),(?=\d)", "", cand.content.casefold())
            normalized_content = re.sub(r"\s+", " ", normalized_content)
            for num in query_numbers:
                normalized_num = re.sub(r"(?<=\d),(?=\d)", "", num.casefold()).strip()
                if normalized_num and normalized_num in normalized_content:
                    score += 0.3

            cand.rerank_score = round(score, 4)

        candidates.sort(key=lambda x: x.rerank_score, reverse=True)
        return candidates[:top_k]
