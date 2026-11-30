from typing import Dict, Any
from app.agents.state import AgentState

class ResponseComposerAgent:
    """Agent 7: Produces polished, transparent, citation-grounded answers."""

    @classmethod
    def execute(cls, state: AgentState) -> Dict[str, Any]:
        # If already determined to abstain, preserve abstention message
        if not state.get("verification_passed", True):
            return {
                "final_answer": state.get("final_answer", "I couldn't find sufficient information in the available college documents to answer this reliably."),
                "reasoning_steps": state.get("reasoning_steps", []) + ["Composed honest abstention response"]
            }

        summary = state.get("reasoning_summary", "")
        conflicts = state.get("policy_conflicts", [])
        citations = state.get("citations", [])

        blocks = [summary]

        # Transparent policy conflict alert
        if conflicts:
            blocks.append("\n> **Important Note:** A potential policy conflict was detected:")
            for cf in conflicts:
                blocks.append(f"> - {cf['description']}")
            blocks.append("> Please consult the academic administration for an authoritative determination.\n")

        # Formal citations list
        if citations:
            blocks.append("\n**Sources & Citations:**")
            seen_sources = set()
            for cit in citations:
                key = (cit["document_title"], cit["page_number"])
                if key not in seen_sources:
                    seen_sources.add(key)
                    blocks.append(
                        f"- **{cit['document_title']}** (Page {cit['page_number']}, {cit['section_title'] or 'General'})"
                    )

        final_answer = "\n\n".join(blocks)
        step = "Composed final response with citation provenance"

        return {
            "final_answer": final_answer,
            "reasoning_steps": state.get("reasoning_steps", []) + [step]
        }
