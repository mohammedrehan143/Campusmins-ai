import re
from typing import Dict, Any, List
from app.agents.state import AgentState

class QueryUnderstandingAgent:
    """Agent 1: Understands user intent, extracts academic entities, and flags multi-hop needs."""

    ACADEMIC_CATEGORIES = {
        "attendance": "academic_regulations",
        "placement": "placements",
        "placements": "placements",
        "backlog": "examination",
        "backlogs": "examination",
        "exam": "examination",
        "examination": "examination",
        "grading": "examination",
        "cgpa": "academic_regulations",
        "credits": "academic_regulations",
        "fee": "administrative",
        "fees": "administrative",
        "scholarship": "scholarships",
        "hostel": "campus_life",
        "circular": "circulars",
        "notice": "circulars"
    }

    ACADEMIC_CATEGORIES.update({
        "hostel": "campus_life",
        "library": "student_services",
        "portal": "student_services",
        "bonafide": "student_services",
        "certificate": "student_services",
        "emergency": "student_services",
        "milestone": "academic_calendar",
        "semester": "academic_calendar",
    })

    @classmethod
    def execute(cls, state: AgentState) -> Dict[str, Any]:
        query = state["query"].strip()
        query_lower = query.lower()
        
        entities: List[str] = []
        matched_categories: List[str] = []

        for term, cat in cls.ACADEMIC_CATEGORIES.items():
            if re.search(rf"\b{re.escape(term)}\b", query_lower):
                entities.append(term)
                if cat not in matched_categories:
                    matched_categories.append(cat)

        # Detect numbers, percentages, CGPA
        percentages = re.findall(r"(?<!\w)\d+(?:\.\d+)?\s*%", query)
        numbers = re.findall(r"\b\d+\s+(?:backlog|backlogs|credits|semester|year|classes|courses)\b", query_lower)
        entities.extend(percentages)
        entities.extend(numbers)

        # Multi-hop detection: question involves multiple distinct institutional categories or explicit conjunctions
        is_multi_hop = len(matched_categories) > 1 or (" and " in query_lower and len(entities) >= 2)
        
        intent = "policy_inquiry"
        if not entities and len(query.split()) < 4:
            intent = "general_query"
        elif "compare" in query_lower or "conflict" in query_lower or "difference" in query_lower:
            intent = "policy_comparison"

        step = f"Analyzed query intent: '{intent}' (multi-hop: {is_multi_hop}, entities: {entities})"

        return {
            "intent": intent,
            "entities": entities,
            "is_multi_hop": is_multi_hop,
            "reasoning_steps": state.get("reasoning_steps", []) + [step]
        }
