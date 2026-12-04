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

        if state.get("answer_status") == "retrieval_error":
            return {
                "final_answer": state.get("final_answer") or "I encountered a temporary technical issue while searching the knowledge base. Please try again in a moment.",
                "reasoning_steps": state.get("reasoning_steps", []) + ["Composed technical retrieval error notice"],
            }

        if not state.get("verification_passed", True):
            raw_abstention = state.get("final_answer") or ""
            if state.get("query_subject") == "exam_attendance_eligibility" and (
                not raw_abstention or raw_abstention.startswith("I couldn't find sufficient information")
            ):
                answer = "I couldn't find the exact examination attendance requirement in the available college documents. Please check the latest academic regulations or contact the examination section."
            elif not raw_abstention or raw_abstention.startswith("I couldn't find sufficient information"):
                answer = "Student information is currently not available in our knowledge base. Your question has been forwarded to the college administrator for verification."
            else:
                answer = raw_abstention
            if citations:
                cit = citations[0]
                title = cit.get("document_title") or "Document"
                page = cit.get("page_number") or 1
                answer = f"{answer} (Source: {title}, Page {page})."
            return {
                "final_answer": answer,
                "reasoning_steps": state.get("reasoning_steps", []) + ["Composed concise abstention or missing-detail response"],
            }

        answer = (state.get("reasoning_summary") or "").strip()
        is_multi_source_bulleted = len(citations) > 1 or "\n- " in answer or answer.startswith("- ")

        def render_reference(match):
            evidence_ref = f"E{match.group(1)}"
            evidence = evidence_by_ref.get(evidence_ref)
            if not evidence:
                return ""
            if not is_multi_source_bulleted:
                return ""
            title = evidence.get("document_title") or "Document"
            page = evidence.get("page_number") or "unknown"
            return f"(Source: {title}, Page {page})"

        answer = re.sub(r"\s*\[E(\d+)\]", lambda m: (" " + render_reference(m)) if render_reference(m) else "", answer, flags=re.IGNORECASE)
        answer = re.sub(r"[ \t]{2,}", " ", answer).strip()

        if not is_multi_source_bulleted and citations:
            cit = citations[0]
            title = cit.get("document_title") or cit.get("filename") or "Document"
            page = cit.get("page_number") or 1
            answer = f"{answer} (Source: {title}, Page {page})."

        conflicts = state.get("policy_conflicts", [])
        if conflicts:
            conflict_lines = ["**Important note:** A potential policy conflict was detected:"]
            conflict_lines.extend(f"- {conflict.get('description', 'Conflicting source statements were found.') }" for conflict in conflicts)
            conflict_lines.append("Please consult the academic administration for an authoritative determination.")
            answer = f"{answer}\n\n" + "\n".join(conflict_lines)

        return {
            "final_answer": answer,
            "reasoning_steps": state.get("reasoning_steps", []) + ["Composed verified natural-language answer with separate source citations"],
        }
