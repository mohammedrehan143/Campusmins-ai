import json
import os
import re
from typing import Any, Dict, List, Optional, Set


class BmsitKnowledgeLookup:
    """Priority-1 lookup service over the verified preloaded BMSIT&M knowledge base."""

    DATA_PATH = os.path.join(
        os.path.dirname(os.path.dirname(__file__)),
        "data",
        "bmsit_knowledge.json",
    )

    STOPWORDS: Set[str] = {
        "a", "an", "the", "is", "are", "was", "were", "am", "be", "been",
        "do", "does", "did", "can", "could", "should", "would", "what", "where",
        "who", "when", "why", "how", "which", "in", "on", "at", "to", "for",
        "of", "and", "or", "with", "about", "me", "my", "our", "your", "there",
        "bmsit", "bmsit&m", "college", "institute", "institution", "campus",
        "tell", "give", "know", "available", "have", "has", "offer", "offered",
    }

    # Specific concepts that must NOT be answered by a generic overview/facility entry
    # unless the matched entry explicitly covers that concept.
    SPECIFIC_CONCEPT_GUARD = {
        "section", "sections", "attendance", "percentage", "percent",
        "backlog", "backlogs", "cgpa", "sgpa", "fee", "fees", "tuition",
        "deadline", "deadlines", "exchange", "international", "funding",
        "scholarship", "scholarships", "borrow", "borrowing", "books",
        "helicopter", "terrace", "revaluation", "photocopy", "supple",
        "supplementary", "skill lab", "allocation", "curfew", "warden",
        "compare", "comparison", "conflict", "vs", "difference",
        "hod", "head", "membership", "alumni", "dress", "fine", "fines",
        "metro", "cryptocurrency", "wallet", "swimming", "pool",
        "late", "return", "room", "rooms", "ia-1", "schedule",
    }

    _cache: Optional[List[Dict[str, Any]]] = None

    @classmethod
    def load_entries(cls) -> List[Dict[str, Any]]:
        if cls._cache is None:
            if not os.path.exists(cls.DATA_PATH):
                cls._cache = []
            else:
                with open(cls.DATA_PATH, "r", encoding="utf-8") as f:
                    data = json.load(f)
                cls._cache = data if isinstance(data, list) else []
        return cls._cache

    @classmethod
    def _normalize(cls, text: str) -> str:
        cleaned = re.sub(r"[^\w\s&]", " ", (text or "").casefold())
        return re.sub(r"\s+", " ", cleaned).strip()

    @classmethod
    def _tokens(cls, text: str) -> Set[str]:
        return {
            t for t in cls._normalize(text).split()
            if t not in cls.STOPWORDS and len(t) > 1
        }

    @classmethod
    def lookup(cls, query: str) -> Optional[Dict[str, Any]]:
        """Return a verified preloaded knowledge entry if it cleanly answers the query."""
        norm_query = cls._normalize(query)
        if not norm_query:
            return None

        query_tokens = cls._tokens(query)
        raw_query_words = set(norm_query.split())
        entries = cls.load_entries()

        best_entry: Optional[Dict[str, Any]] = None
        best_score = 0.0

        for entry in entries:
            if entry.get("verification_status") != "verified":
                continue

            entry_text = cls._normalize(
                " ".join([
                    " ".join(entry.get("question_variations", [])),
                    " ".join(entry.get("keywords", [])),
                    entry.get("answer", ""),
                ])
            )
            entry_guard_tokens = set(entry_text.split())

            # Guard: if query asks about a specific concept (e.g. sections, attendance,
            # funding, borrow, deadline, hod) that is NOT present in this entry, skip it.
            missing_guarded = False
            for concept in cls.SPECIFIC_CONCEPT_GUARD:
                if " " in concept:
                    if concept in norm_query and concept not in entry_text:
                        missing_guarded = True
                        break
                else:
                    if concept in raw_query_words and concept not in entry_guard_tokens:
                        missing_guarded = True
                        break
            if missing_guarded:
                continue

            score = 0.0

            # 1. Exact or near-exact question variation match
            for var in entry.get("question_variations", []):
                norm_var = cls._normalize(var)
                if norm_var == norm_query:
                    score = max(score, 1.0)
                else:
                    var_tokens = cls._tokens(var)
                    if var_tokens and query_tokens:
                        jaccard = len(var_tokens & query_tokens) / len(var_tokens | query_tokens)
                        if jaccard >= 0.65:
                            score = max(score, 0.70 + 0.25 * jaccard)

            # 2. Keyword / phrase matching
            kw_hits = 0
            keywords = entry.get("keywords", [])
            for kw in keywords:
                norm_kw = cls._normalize(kw)
                if not norm_kw:
                    continue
                if " " in norm_kw:
                    if norm_kw in norm_query:
                        score += 0.45
                        kw_hits += 1
                else:
                    if norm_kw in raw_query_words:
                        weight = 0.15 if norm_kw in cls.STOPWORDS else 0.35
                        score += weight
                        if norm_kw not in cls.STOPWORDS:
                            kw_hits += 1

            # Require either a strong variation match or meaningful non-stopword keyword hit
            if score >= 0.55 and (score >= 0.70 or kw_hits >= 1):
                if score > best_score:
                    best_score = score
                    best_entry = entry

        return best_entry
