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
        def _norm_tokens(text: str) -> set:
            out = set()
            for tok in re.findall(r"[\w]+(?:[.%/-][\w]+)*", text):
                if tok.endswith("s") and not tok.endswith("ss") and len(tok) > 3:
                    tok = tok[:-1]
                out.add(tok)
            return out

        query_words = {
            token for token in _norm_tokens(query_lower)
            if token not in self.STOPWORDS and len(token) > 1
        }
        
        for cand in candidates:
            content_lower = cand.content.lower()
            title_section_lower = f"{cand.document_title or ''} {cand.section_title or ''}".lower()
            content_words = _norm_tokens(content_lower)
            section_words = _norm_tokens(title_section_lower)
            
            # Intersection ratio
            intersection = query_words.intersection(content_words)
            section_intersection = query_words.intersection(section_words)
            
            query_coverage = len(intersection) / max(len(query_words), 1)
            section_coverage = len(section_intersection) / max(len(query_words), 1)
            
            score = (cand.rrf_score * 20.0) + (query_coverage * 0.65) + (section_coverage * 0.25)
            is_question_query = bool(
                query_lower.strip().endswith("?")
                or re.match(
                    r"^(?:what|when|where|who|whom|whose|which|why|how|is|are|was|were|do|does|did|can|could|should|would|will)\b",
                    query_lower.strip(),
                )
            )
            if query.strip().casefold() in cand.content.casefold() and not is_question_query:
                score += 0.25

            # Penalize Q&A / cross-verification question list chunks so primary policy chunks rank higher
            qa_markers = len(re.findall(r"(?:\bq\d+[.:]|\bexpected answer\s*:)", content_lower))
            if qa_markers >= 2:
                score -= 0.45

            # Penalize raw timetable grids unless the user is asking about a timetable/schedule
            if (
                not any(t in query_lower for t in ("timetable", "schedule", "semester", "lab", "class"))
                and all(day in content_lower for day in ("monday", "tuesday", "wednesday"))
            ):
                score -= 0.25

            # Penalize weak single-token matches with low semantic similarity
            if len(query_words) >= 2 and len(intersection) == 0 and cand.vector_score < 0.50:
                score -= 0.35
            elif len(query_words) >= 2 and len(intersection) == 1 and cand.vector_score < 0.55:
                score -= 0.20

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
                if re.search(
                    r"\b(?:\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{1,2}[:.]\d{2}\s*(?:am|pm|a\.m\.|p\.m\.)?|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|monday|tuesday|wednesday|thursday|friday|saturday|sunday|deadline|due\s+date)\b",
                    content_lower,
                ):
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
