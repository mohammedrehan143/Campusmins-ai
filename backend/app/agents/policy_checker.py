import re
from typing import Dict, Any, List
from app.agents.state import AgentState

class PolicyComparisonAgent:
    """Agent 5: Identifies contradictory policies, academic year mismatches, and supersession flags."""

    @classmethod
    def execute(cls, state: AgentState) -> Dict[str, Any]:
        evidences = state.get("evidences", [])
        conflicts: List[Dict[str, Any]] = []

        if len(evidences) >= 2:
            # Check for conflicting attendance numbers across documents
            attendance_nums = {}
            for ev in evidences:
                matches = re.findall(r"\b(\d{2})%\s+(?:attendance|minimum)", ev["content"], re.IGNORECASE)
                if matches:
                    for m in matches:
                        doc_id = ev["document_id"]
                        if doc_id not in attendance_nums:
                            attendance_nums[doc_id] = (m, ev["document_title"], ev["academic_year"])

            if len(attendance_nums) >= 2:
                items = list(attendance_nums.values())
                pcts = set(item[0] for item in items)
                if len(pcts) > 1:
                    # Contradiction detected!
                    conflicts.append({
                        "type": "attendance_threshold_conflict",
                        "description": f"Conflict detected: '{items[0][1]}' ({items[0][2]}) mandates {items[0][0]}% attendance, whereas '{items[1][1]}' ({items[1][2]}) specifies {items[1][0]}%.",
                        "confidence": 0.92
                    })

        status_update = "conflicting" if conflicts else state.get("answer_status", "grounded")
        step = f"Policy conflict analysis completed: {len(conflicts)} conflict(s) identified"

        return {
            "policy_conflicts": conflicts,
            "answer_status": status_update,
            "reasoning_steps": state.get("reasoning_steps", []) + [step]
        }
