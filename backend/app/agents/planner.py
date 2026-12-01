import re
from typing import Dict, Any, List
from app.agents.state import AgentState, SubQuery

class QueryPlanningAgent:
    """Agent 2: Breaks complex multi-hop queries into atomic retrieval sub-questions."""

    @classmethod
    def execute(cls, state: AgentState) -> Dict[str, Any]:
        query = state["query"]
        query_lower = query.lower()
        sub_queries: List[SubQuery] = []

        if state["is_multi_hop"]:
            # Decompose into atomic sub-questions based on detected entities
            if "attendance" in query_lower and ("placement" in query_lower or "placements" in query_lower):
                sub_queries.append({
                    "sub_query": f"{query} - college attendance minimum requirement",
                    "target_category": "academic_regulations"
                })
                sub_queries.append({
                    "sub_query": f"{query} - placement eligibility criteria backlogs and attendance",
                    "target_category": "placements"
                })
            elif "backlog" in query_lower and ("placement" in query_lower or "placements" in query_lower):
                sub_queries.append({
                    "sub_query": f"{query} - campus placement eligibility criteria backlogs CGPA",
                    "target_category": "placements"
                })
                if "cgpa" in query_lower or "gpa" in query_lower:
                    sub_queries.append({
                        "sub_query": "academic regulations CGPA passing credit requirements",
                        "target_category": "academic_regulations"
                    })
                sub_queries.append({
                    "sub_query": "examination rules active backlogs clearing",
                    "target_category": "examination"
                })
            else:
                # Split clauses by 'and', 'if', 'while'
                parts = re.split(r"\b(?:and|while|if)\b", query, flags=re.IGNORECASE)
                for part in parts:
                    clean_part = part.strip()
                    if len(clean_part.split()) >= 2:
                        sub_queries.append({
                            "sub_query": clean_part,
                            "target_category": state.get("document_category")
                        })
        
        # If no subqueries were split, fallback to original query
        if not sub_queries:
            sub_queries.append({
                "sub_query": query,
                "target_category": state.get("document_category")
            })

        step = f"Generated {len(sub_queries)} retrieval sub-queries: {[sq['sub_query'] for sq in sub_queries]}"

        return {
            "sub_queries": sub_queries,
            "reasoning_steps": state.get("reasoning_steps", []) + [step]
        }
