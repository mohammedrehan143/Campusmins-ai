import re
from typing import Dict, Any

from app.agents.state import AgentState


class ResponseComposerAgent:
    """Render verified evidence labels as document and page references."""

    @classmethod
    def execute(cls, state: AgentState) -> Dict[str, Any]:
        citations = state.get("citations", [])
        evidence_by_ref = {
            str(evidence.get("evidence_ref")): evidence
            for evidence in state.get("context_evidences", [])
            if evidence.get("evidence_ref")
        }
        for citation in citations:
            if citation.get("evidence_ref") and citation["evidence_ref"] not in evidence_by_ref:
                evidence_by_ref[citation["evidence_ref"]] = citation

        if not state.get("verification_passed", True):
            answer = state.get("final_answer") or "I couldn't find sufficient information in the available college documents to answer this reliably."
            if citations:
                source_lines = []
                seen = set()
                for citation in citations:
                    key = (citation.get("document_title"), citation.get("page_number"))
                    if key in seen:
                        continue
                    seen.add(key)
                    section = citation.get("section_title") or "General"
                    source_lines.append(f"- **{citation.get('document_title', 'Document')}** (page {citation.get('page_number')}, {section})")
                if source_lines:
                    answer = f"{answer}\n\nSources:\n" + "\n".join(source_lines)
            return {
                "final_answer": answer,
                "reasoning_steps": state.get("reasoning_steps", []) + ["Composed verified abstention or missing-detail response"],
            }

        answer = (state.get("reasoning_summary") or "").strip()

        def render_reference(match):
            evidence_ref = f"E{match.group(1)}"
            evidence = evidence_by_ref.get(evidence_ref)
            if not evidence:
                # Verification should have rejected unknown labels; keep this guard
                # so an invalid marker can never be presented as a citation.
                return ""
            title = evidence.get("document_title") or "Document"
            page = evidence.get("page_number") or "unknown"
            return f"**{title}**, p. {page}"

        answer = re.sub(r"\[E(\d+)\]", render_reference, answer, flags=re.IGNORECASE)
        answer = re.sub(r"[ \t]{2,}", " ", answer)

        conflicts = state.get("policy_conflicts", [])
        if conflicts:
            conflict_lines = ["**Important note:** A potential policy conflict was detected:"]
            conflict_lines.extend(f"- {conflict.get('description', 'Conflicting source statements were found.') }" for conflict in conflicts)
            conflict_lines.append("Please consult the academic administration for an authoritative determination.")
            answer = f"{answer}\n\n" + "\n".join(conflict_lines)

        return {
            "final_answer": answer,
            "reasoning_steps": state.get("reasoning_steps", []) + ["Composed verified answer with inline document and page references"],
        }
