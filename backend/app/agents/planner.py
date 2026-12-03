import re
from typing import Dict, Any, List

from app.agents.state import AgentState, SubQuery


class QueryPlanningAgent:
    """Expand multi-topic questions without narrowing retrieval to guessed categories."""

    TOPIC_FOCUS = {
        "attendance": "attendance percentage minimum calculation course policy",
        "placement": "campus placement eligibility backlog CGPA attendance criteria",
        "placements": "campus placement eligibility backlog CGPA attendance criteria",
        "backlog": "active backlog supplementary examination placement eligibility",
        "backlogs": "active backlog supplementary examination placement eligibility",
        "exam": "examination eligibility hall ticket attendance policy",
        "examination": "examination eligibility hall ticket attendance policy",
        "hostel": "hostel accommodation application procedure deadline allocation",
        "library": "library borrowing books student services",
        "portal": "student portal access support services",
        "bonafide": "bonafide certificate application process official college documentation",
        "certificate": "certificate application process official college documentation",
        "semester": "semester milestones academic calendar progression",
        "credits": "semester progression credits degree requirements",
    }

    @classmethod
    def execute(cls, state: AgentState) -> Dict[str, Any]:
        query = state["query"].strip()
        explicit_category = state.get("document_category")
        planned: List[SubQuery] = [{"sub_query": query, "target_category": explicit_category}]

        if state.get("is_multi_hop"):
            # Keep the original query for semantic context and add focused retrieval
            # passes. Category names inferred from wording are hints only; filtering
            # is applied only when the caller explicitly selected a category.
            for entity in state.get("entities", []):
                focus = cls.TOPIC_FOCUS.get(entity.casefold())
                if not focus:
                    continue
                focused_query = f"{entity} {focus}"
                if all(item["sub_query"].casefold() != focused_query.casefold() for item in planned):
                    planned.append({"sub_query": focused_query, "target_category": explicit_category})

            # Clause splitting helps questions phrased as independent requirements.
            for part in re.split(r"\b(?:and|while|if|whereas)\b", query, flags=re.IGNORECASE):
                clean_part = part.strip(" ,;:.?")
                if len(clean_part.split()) >= 3 and all(
                    item["sub_query"].casefold() != clean_part.casefold() for item in planned
                ):
                    planned.append({"sub_query": clean_part, "target_category": explicit_category})

        # Bound expansion while preserving the original query and the first topic passes.
        planned = planned[:7]
        step = f"Planned {len(planned)} retrieval query/queries from the user question"
        return {
            "sub_queries": planned,
            "reasoning_steps": state.get("reasoning_steps", []) + [step],
        }
