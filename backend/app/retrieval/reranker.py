import re
from typing import List, Optional
from app.core.config import settings
from app.core.logging import logger
from app.retrieval.fusion import FusedSearchResult

class CrossEncoderReranker:
    """Metadata- and answer-type-aware reranker; scores are ranking signals."""

    STOPWORDS = {
        "what", "when", "where", "who", "why", "how", "is", "are", "was", "were",
        "the", "for", "a", "an", "on", "in", "at", "to", "of", "and", "or",
        "can", "could", "should", "would", "does", "do", "did", "have", "has",
        "this", "that", "these", "those", "from", "with", "about", "mentioned",
        "exact", "please", "student", "students",
    }

    NARROW_CIRCULAR_TOPICS = (
        "skill lab",
        "practical schedule",
        "practical examination schedule",
        "change of branch",
        "branch change",
        "photocopy",
        "revaluation",
        "re-evaluation",
    )

    def __init__(self):
        self.provider = settings.RERANKER_PROVIDER

    def rerank(
        self,
        query: str,
        candidates: List[FusedSearchResult],
        top_k: int = 5,
        preferred_categories: Optional[List[str]] = None,
        expected_answer_type: Optional[str] = None,
    ) -> List[FusedSearchResult]:
        if not candidates:
            return []

        query_lower = query.lower()
        preferred_set = {c.lower() for c in (preferred_categories or []) if c}
        query_words = {
            token for token in re.findall(r"[\w]+(?:[.%/-][\w]+)*", query_lower)
            if token not in self.STOPWORDS and len(token) > 1
        }
        
        for cand in candidates:
            content_lower = cand.content.lower()
            title_section_lower = f"{cand.document_title or ''} {cand.section_title or ''}".lower()
            content_words = set(re.findall(r"[\w]+(?:[.%/-][\w]+)*", content_lower))
            section_words = set(re.findall(r"[\w]+(?:[.%/-][\w]+)*", title_section_lower))
            
            # Intersection ratio
            intersection = query_words.intersection(content_words)
            section_intersection = query_words.intersection(section_words)
            
            query_coverage = len(intersection) / max(len(query_words), 1)
            section_coverage = len(section_intersection) / max(len(query_words), 1)
            
            score = (cand.rrf_score * 20.0) + (query_coverage * 0.65) + (section_coverage * 0.25)
            if query.strip().casefold() in cand.content.casefold():
                score += 0.25

            # Category authority alignment
            if preferred_set and (cand.document_category or "").lower() in preferred_set:
                score += 0.25

            # Answer-type alignment
            if expected_answer_type == "percentage":
                if re.search(r"\b\d+(?:\.\d+)?\s*(?:%|percent\b)", content_lower):
                    score += 0.35
                else:
                    score -= 0.20
            elif expected_answer_type == "date":
                if re.search(r"\b(?:\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|deadline|due\s+date)\b", content_lower):
                    score += 0.25
            elif expected_answer_type == "number":
                if re.search(r"\b\d+(?:\.\d+)?\b", content_lower):
                    score += 0.20
            elif expected_answer_type == "person":
                if re.search(r"\b(?:dr\.|prof\.|mr\.|ms\.|mrs\.|hod|head|dean|principal|warden|tahsildar|registrar)\b", content_lower):
                    score += 0.25

            # Penalize narrow circulars (Skill Lab, Practical Schedule, Branch Change, Revaluation)
            # unless the user's query explicitly mentions that narrow topic.
            for narrow_topic in self.NARROW_CIRCULAR_TOPICS:
                if narrow_topic in title_section_lower and narrow_topic not in query_lower:
                    score -= 0.35
                    break

            # Prefer active policies over superseded ones
            if getattr(cand, "document_status", "active") == "superseded":
                score -= 0.25
            
            # Exact amounts, dates, percentages, and clause numbers are strong lexical evidence.
            query_numbers = re.findall(r"(?<!\w)\d[\d,]*(?:\.\d+)?\s*(?:%|percent)?", query, re.IGNORECASE)
            normalized_content = re.sub(r"(?<=\d),(?=\d)", "", content_lower)
            normalized_content = re.sub(r"\s+", " ", normalized_content)
            for num in query_numbers:
                normalized_num = re.sub(r"(?<=\d),(?=\d)", "", num.casefold()).strip()
                if normalized_num and normalized_num in normalized_content:
                    score += 0.3

            cand.rerank_score = round(score, 4)

        candidates.sort(key=lambda x: x.rerank_score, reverse=True)
        return candidates[:top_k]
