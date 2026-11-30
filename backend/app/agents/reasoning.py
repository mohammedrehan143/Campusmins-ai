from typing import Dict, Any, List
from app.core.config import settings
from app.core.logging import logger
from app.agents.state import AgentState

class ReasoningAgent:
    """Agent 4: Multi-document and multi-hop reasoning over retrieved context."""

    @classmethod
    def execute(cls, state: AgentState) -> Dict[str, Any]:
        evidences = state.get("evidences", [])
        query = state["query"]

        if not evidences:
            step = "Reasoning step: No evidence chunks retrieved. Recommending abstention."
            return {
                "reasoning_summary": "",
                "verification_passed": False,
                "answer_status": "unsupported",
                "reasoning_steps": state.get("reasoning_steps", []) + [step]
            }

        # Format context for reasoning
        context_blocks = []
        for idx, ev in enumerate(evidences, 1):
            context_blocks.append(
                f"[Evidence {idx}] (Document: '{ev['document_title']}', Page: {ev['page_number']}, Section: '{ev['section_title']}', Year: {ev['academic_year']})\n{ev['content']}"
            )
        context_str = "\n\n".join(context_blocks)

        summary = ""
        # If Gemini API Key is configured, use Gemini for synthesis
        if settings.GEMINI_API_KEY and settings.GEMINI_API_KEY != "your_gemini_api_key_here":
            try:
                import google.generativeai as genai
                genai.configure(api_key=settings.GEMINI_API_KEY)
                model = genai.GenerativeModel(settings.LLM_MODEL)
                
                system_instruction = (
                    "You are the CampusMind AI Reasoning Engine. Answer the user query using ONLY the provided institutional evidence.\n"
                    "If the evidence requires combining multiple documents, explain each criterion clearly.\n"
                    "Never invent rules, attendance percentages, dates, or eligibility conditions.\n"
                    "If the evidence does not provide enough information to answer the question, state: 'INSUFFICIENT_EVIDENCE'."
                )
                
                prompt = f"{system_instruction}\n\nEvidence:\n{context_str}\n\nQuestion: {query}\n\nReasoned Synthesis:"
                response = model.generate_content(prompt)
                summary = response.text.strip()
            except Exception as e:
                logger.warning(f"Gemini generation call failed: {e}. Using deterministic reasoning engine.")

        if not summary:
            # Deterministic evidence-grounded synthesis
            # Check for hallucination / out-of-scope query: if distinctive query terms are absent in evidence, abstain!
            import re
            STOPWORDS = {"what", "is", "the", "for", "a", "an", "on", "in", "at", "to", "of", "and", "or", "can", "does", "do", "how", "college", "campus"}
            query_terms = [w for w in re.findall(r"\b\w+\b", query.lower()) if w not in STOPWORDS and len(w) > 2]
            combined_evidence_text = " ".join([e["content"].lower() for e in evidences])
            
            # Count how many query terms appear in the evidence
            matching_terms = [t for t in query_terms if t in combined_evidence_text]
            term_overlap_ratio = len(matching_terms) / max(len(query_terms), 1)

            if term_overlap_ratio < 0.25 and len(query_terms) >= 2:
                # Key subjects (e.g. helicopter, chimpanzee, wizardry) are not grounded in any institutional document!
                summary = "INSUFFICIENT_EVIDENCE"
            else:
                points = []
                for ev in evidences[:3]:
                    snippet = ev['content'].strip().split("\n")[0]
                    points.append(f"Per {ev['document_title']} (Page {ev['page_number']}, {ev['section_title']}): {snippet}")
                summary = "\n\n".join(points)

        step = f"Synthesized reasoning across {len(evidences)} evidence sources"
        return {
            "reasoning_summary": summary,
            "reasoning_steps": state.get("reasoning_steps", []) + [step]
        }
