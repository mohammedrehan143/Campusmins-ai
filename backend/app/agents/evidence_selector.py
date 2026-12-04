import re
from typing import Dict, Any, List, Set

from app.agents.state import AgentState, RetrievedEvidence
from app.core.config import settings
from app.core.logging import logger


class EvidenceSelectionAgent:
    """Dedicated post-rerank evidence selection stage.

    Filters out unrelated circulars, below-threshold noise, near-duplicates,
    and superseded policies (when active equivalents exist) before synthesis.
    """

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

    STOPWORDS = {
        "what", "when", "where", "who", "whom", "whose", "which", "why", "how",
        "is", "are", "was", "were", "am", "be", "been", "being", "the", "for",
        "a", "an", "on", "in", "at", "to", "of", "and", "or", "can", "could",
        "should", "would", "does", "do", "did", "have", "has", "had", "this",
        "that", "these", "those", "from", "with", "about", "into", "exact",
        "please", "explain", "tell", "give", "context", "it",
    }

    @classmethod
    def _token_set(cls, text: str) -> Set[str]:
        return {
            t for t in re.findall(r"[\w]+", (text or "").casefold())
            if len(t) > 2 and t not in cls.STOPWORDS
        }

    @classmethod
    def _is_near_duplicate(cls, tokens_a: Set[str], tokens_b: Set[str], threshold: float) -> bool:
        if not tokens_a or not tokens_b:
            return False
        intersection = len(tokens_a.intersection(tokens_b))
        union = len(tokens_a.union(tokens_b))
        return (intersection / union) >= threshold if union > 0 else False

    @classmethod
    def _matches_narrow_unrelated_circular(cls, query_lower: str, title_section_lower: str) -> bool:
        for topic in cls.NARROW_CIRCULAR_TOPICS:
            if topic in title_section_lower and topic not in query_lower:
                return True
        return False

    @classmethod
    def execute(cls, state: AgentState) -> Dict[str, Any]:
        if state.get("answer_status") == "retrieval_error":
            return {}

        raw_evidences: List[RetrievedEvidence] = state.get("evidences", [])
        if not raw_evidences:
            return {
                "evidences": [],
                "reasoning_steps": state.get("reasoning_steps", []) + ["Evidence selection: 0 candidates to filter"],
            }

        query = state.get("query", "")
        query_lower = query.casefold()
        query_subject = state.get("query_subject", "general")
        intent = state.get("intent", "policy_inquiry")
        is_multi_hop = bool(state.get("is_multi_hop", False))
        min_score = float(settings.RAG_MIN_EVIDENCE_SCORE)
        dup_threshold = float(settings.RAG_DUPLICATE_SIMILARITY_THRESHOLD)

        # Determine if active documents exist per category so superseded versions can be dropped
        active_categories = {
            (ev.get("document_category") or "").lower()
            for ev in raw_evidences
            if (ev.get("document_status") or "active").lower() == "active"
        }

        filtered: List[RetrievedEvidence] = []
        rejected_reasons: List[str] = []

        for ev in raw_evidences:
            score = float(ev.get("score") or 0.0)
            title_section = f"{ev.get('document_title') or ''} {ev.get('section_title') or ''}".casefold()
            content_lower = (ev.get("content") or "").casefold()
            doc_category = (ev.get("document_category") or "").lower()
            doc_status = (ev.get("document_status") or "active").lower()

            # 1. Threshold check
            if score < min_score:
                rejected_reasons.append(f"{ev.get('chunk_id')}:below_threshold({score:.3f})")
                continue

            # 2. Reject narrow unrelated circulars (Skill Lab, Practical Schedule, Branch Change, Revaluation)
            if cls._matches_narrow_unrelated_circular(query_lower, title_section):
                rejected_reasons.append(f"{ev.get('chunk_id')}:unrelated_circular")
                continue

            # 2b. For specific multi-term queries (>= 4 non-stopword query tokens), require at least
            #     2 matching query tokens in the chunk+title so a single incidental keyword
            #     (e.g. 'tuition' in 'cryptocurrency wallet for tuition') doesn't cause false positives.
            base_query = query.split("(context:")[0].strip()
            q_tokens = cls._token_set(base_query)
            if len(q_tokens) >= 4 and intent != "policy_comparison":
                ev_tokens = cls._token_set(f"{title_section} {content_lower}")
                if len(q_tokens.intersection(ev_tokens)) < 2:
                    rejected_reasons.append(f"{ev.get('chunk_id')}:insufficient_topic_overlap")
                    continue

            # 3. For general exam attendance eligibility, ensure evidence actually relates to
            #    attendance requirements/percentages rather than unrelated schedules or circulars.
            if query_subject == "exam_attendance_eligibility":
                has_pct_or_rule = bool(
                    re.search(r"\b\d+(?:\.\d+)?\s*(?:%|percent\b)", content_lower)
                    or re.search(r"\b(?:minimum|mandatory|prescribed|required)\s+(?:\w+\s+){0,3}attendance\b", content_lower)
                )
                if not has_pct_or_rule:
                    rejected_reasons.append(f"{ev.get('chunk_id')}:no_attendance_requirement")
                    continue

            # 4. For explicit Skill Lab queries, require skill lab mention
            if query_subject == "skill_lab" and "skill lab" not in f"{title_section} {content_lower}":
                rejected_reasons.append(f"{ev.get('chunk_id')}:not_skill_lab")
                continue

            # 5. Prefer active over superseded policies unless comparing policies
            if intent != "policy_comparison" and doc_status == "superseded" and doc_category in active_categories:
                rejected_reasons.append(f"{ev.get('chunk_id')}:superseded_policy")
                continue

            filtered.append(ev)

        # 6. Remove duplicate / near-duplicate passages while preserving rank order
        deduped: List[RetrievedEvidence] = []
        seen_token_sets: List[Set[str]] = []
        for ev in filtered:
            tokens = cls._token_set(ev.get("content", ""))
            if any(cls._is_near_duplicate(tokens, prev, dup_threshold) for prev in seen_token_sets):
                rejected_reasons.append(f"{ev.get('chunk_id')}:near_duplicate")
                continue
            seen_token_sets.append(tokens)
            deduped.append(ev)

        # 7. Cap to genuinely needed supporting chunks (1 per distinct doc first)
        is_simple_single = (
            not is_multi_hop
            and intent != "policy_comparison"
            and len(query_lower.split()) <= 12
        )
        max_keep = 2 if is_simple_single else int(settings.RAG_MAX_SELECTED_EVIDENCE)
        if query_subject == "exam_attendance_eligibility" and len(deduped) >= 2:
            # Allow up to 3 if multiple distinct academic years exist for conflict checking
            years = {ev.get("academic_year") for ev in deduped if ev.get("academic_year")}
            if len(years) > 1:
                max_keep = max(max_keep, 3)

        selected: List[RetrievedEvidence] = []
        seen_docs = set()
        remainder: List[RetrievedEvidence] = []
        for ev in deduped:
            did = ev.get("document_id")
            if did not in seen_docs:
                seen_docs.add(did)
                selected.append(ev)
            else:
                remainder.append(ev)
        selected = (selected + remainder)[:max_keep]

        logger.info(
            "[EVIDENCE_SELECTION] raw=%s selected=%s rejected=%s",
            len(raw_evidences),
            len(selected),
            rejected_reasons[:10],
        )
        step = f"Selected {len(selected)} authoritative evidence chunk(s) from {len(raw_evidences)} candidate(s)"
        return {
            "evidences": selected,
            "reasoning_steps": state.get("reasoning_steps", []) + [step],
        }
