import re
from typing import Dict, Any, List, Optional, Tuple
from app.agents.state import AgentState

class PolicyComparisonAgent:
    """Agent 5: Identifies contradictory policies, academic year mismatches, and supersession flags."""

    @classmethod
    def execute(cls, state: AgentState) -> Dict[str, Any]:
        # Conflict detection is only useful when the user asked about the
        # conflicting subject. Retrieval can return related but out-of-scope
        # policy chunks, especially for multi-document questions.
        query = str(state.get("query") or "").casefold()
        evidences = state.get("context_evidences") or state.get("evidences", [])
        conflicts: List[Dict[str, Any]] = []

        if (
            "attendance" in query
            and state.get("verification_passed", True)
            and state.get("answer_status") not in {"unsupported", "clarification"}
            and len(evidences) >= 2
        ):
            # Compare only explicit minimum thresholds. Percentages for duty
            # leave caps, medical ranges, and detention cutoffs are not minima.
            attendance_nums: Dict[str, Tuple[int, str, Optional[str]]] = {}
            for ev in evidences:
                content = str(ev.get("content") or "")
                patterns = (
                    r"\bminimum(?:\s+\w+){0,3}\s+attendance(?:\s+\w+){0,2}\s+(?:of\s+)?(\d{2})\s*%",
                    r"\b(\d{2})\s*%\s+(?:minimum attendance|attendance (?:is )?required)\b",
                )
                matches = [
                    int(match)
                    for pattern in patterns
                    for match in re.findall(pattern, content, re.IGNORECASE)
                    if 40 <= int(match) <= 100
                ]
                if matches:
                    doc_id = str(ev.get("document_id") or ev.get("document_title") or id(ev))
                    if doc_id not in attendance_nums:
                        attendance_nums[doc_id] = (
                            matches[0],
                            str(ev.get("document_title") or "Document"),
                            ev.get("academic_year"),
                        )

            if len(attendance_nums) >= 2:
                def year_key(item: Tuple[int, str, Optional[str]]) -> int:
                    found = re.search(r"(?:19|20)\d{2}", str(item[2] or item[1]))
                    return int(found.group(0)) if found else 0

                items = sorted(attendance_nums.values(), key=year_key)
                pcts = set(item[0] for item in items)
                if len(pcts) > 1:
                    older, newer = items[0], items[-1]
                    conflicts.append({
                        "type": "attendance_threshold_conflict",
                        "description": (
                            f"Historical policy discrepancy: '{older[1]}' ({older[2] or 'year not stated'}) "
                            f"lists a {older[0]}% minimum attendance, while '{newer[1]}' "
                            f"({newer[2] or 'year not stated'}) lists {newer[0]}%. The retrieved documents "
                            "do not state whether the older rule has been formally superseded."
                        ),
                        "confidence": 0.92
                    })

        status_update = "conflicting" if conflicts else state.get("answer_status", "grounded")
        step = f"Policy conflict analysis completed: {len(conflicts)} conflict(s) identified"

        return {
            "policy_conflicts": conflicts,
            "answer_status": status_update,
            "reasoning_steps": state.get("reasoning_steps", []) + [step]
        }
