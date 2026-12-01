import re
import httpx
from typing import Dict, Any, List, Optional
from app.core.config import settings
from app.core.logging import logger
from app.agents.state import AgentState


class ReasoningAgent:
    """Agent 4: Multi-document and multi-hop reasoning with Gemini + Groq fallback."""

    SYSTEM_INSTRUCTION = (
        "You are the CampusMind AI Reasoning Engine. Answer the user query using ONLY the provided institutional or certificate evidence.\n"
        "Preserve exact monetary amounts, dates, certificate numbers, issuing authorities, financial years, and eligibility criteria verbatim from the evidence.\n"
        "If the evidence requires combining multiple documents, explain each criterion clearly and cite the document titles and page numbers.\n"
        "Never invent rules, amounts, dates, or missing values.\n"
        "If the evidence genuinely does not contain the answer, respond with exactly: 'INSUFFICIENT_EVIDENCE'."
    )

    FILLER_STOPWORDS = {
        "what", "when", "where", "who", "whom", "whose", "which", "why", "how",
        "is", "are", "was", "were", "am", "be", "been", "being",
        "the", "for", "a", "an", "on", "in", "at", "to", "of", "and", "or",
        "can", "could", "should", "would", "does", "do", "did", "have", "has", "had",
        "this", "that", "these", "those", "there", "from", "with", "into", "about",
        "document", "documents", "file", "files",
        "mentioned", "belong", "tell", "give", "show", "find", "exact", "please",
    }

    TERM_SYNONYMS = {
        "income": {"annual", "rs", "rupees", "inr", "family", "earnings", "salary"},
        "issued": {"issue", "date", "tahsildar", "authority", "signed", "certified", "dated"},
        "issue": {"issued", "date", "tahsildar", "authority", "signed"},
        "financial": {"year", "valid", "validity", "years", "fy", "period"},
        "year": {"years", "valid", "validity", "financial", "ay"},
        "eligible": {"eligibility", "criteria", "allowed", "minimum", "backlog", "cgpa"},
        "eligibility": {"eligible", "criteria", "allowed", "minimum", "backlog", "cgpa"},
        "certificate": {"certified", "cert", "valid", "tahsildar", "caste", "income"},
        "minimum": {"at least", "must", "mandatory", "min"},
        "requirement": {"criteria", "eligibility", "mandatory", "rule", "must"},
    }

    @classmethod
    def _call_gemini(cls, prompt: str) -> Optional[str]:
        if not settings.GEMINI_API_KEY or settings.GEMINI_API_KEY == "your_gemini_api_key_here":
            return None
        try:
            import google.generativeai as genai
            genai.configure(api_key=settings.GEMINI_API_KEY)
            model = genai.GenerativeModel(settings.LLM_MODEL)
            response = model.generate_content(prompt)
            text = (response.text or "").strip()
            return text or None
        except Exception as e:
            logger.warning(f"Gemini generation call failed: {type(e).__name__}: {e}")
            return None

    @classmethod
    def _call_groq(cls, user_prompt: str) -> Optional[str]:
        if not settings.GROQ_API_KEY or settings.GROQ_API_KEY == "your_groq_api_key_here":
            return None
        try:
            with httpx.Client(timeout=25.0) as client:
                res = client.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {settings.GROQ_API_KEY}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": settings.GROQ_MODEL,
                        "messages": [
                            {"role": "system", "content": cls.SYSTEM_INSTRUCTION},
                            {"role": "user", "content": user_prompt},
                        ],
                        "temperature": 0.1,
                        "max_tokens": 800,
                    },
                )
                if res.status_code == 200:
                    data = res.json()
                    choices = data.get("choices") or []
                    if choices:
                        text = (choices[0].get("message", {}).get("content") or "").strip()
                        return text or None
                logger.warning(f"Groq API returned status {res.status_code}")
        except Exception as e:
            logger.warning(f"Groq generation call failed: {type(e).__name__}: {e}")
        return None

    @classmethod
    def _deterministic_synthesis(cls, query: str, evidences: List[Dict[str, Any]]) -> str:
        raw_terms = re.findall(r"\b[a-zA-Z0-9_\-\.\%]+\b", query.lower())
        query_terms = [w for w in raw_terms if w not in cls.FILLER_STOPWORDS and len(w) > 1]
        if not query_terms:
            query_terms = raw_terms

        combined_evidence_text = " ".join([e["content"].lower() for e in evidences])
        combined_normalized = re.sub(r"(?<=\d),(?=\d)", "", combined_evidence_text)

        matched_count = 0
        for term in query_terms:
            candidates = {term} | cls.TERM_SYNONYMS.get(term, set())
            if any(c in combined_normalized for c in candidates):
                matched_count += 1

        overlap_ratio = matched_count / max(len(query_terms), 1)
        if matched_count == 0 or (overlap_ratio < 0.30 and len(query_terms) >= 2):
            return "INSUFFICIENT_EVIDENCE"

        q_lower = query.lower()
        wants_date = any(w in q_lower for w in ("when", "date"))
        wants_who = any(w in q_lower for w in ("who", "authority", "issued by"))
        wants_amount = any(w in q_lower for w in ("income", "amount", "fee", "salary", "how much", "rs", "rupees"))

        points = []
        for ev in evidences[:4]:
            lines = [ln.strip() for ln in ev["content"].splitlines() if ln.strip()]
            if not lines:
                continue

            scored_lines = []
            for idx, ln in enumerate(lines):
                ln_norm = re.sub(r"(?<=\d),(?=\d)", "", ln.lower())
                line_score = 0.0
                for term in query_terms:
                    if term in ln_norm:
                        line_score += 2.0
                    elif any(s in ln_norm for s in cls.TERM_SYNONYMS.get(term, set())):
                        line_score += 1.0
                if wants_date and re.search(r"(?:\bdate\b|\d{1,2}[/-]\d{1,2}[/-]\d{2,4})", ln_norm):
                    line_score += 2.5
                if wants_who and any(k in ln_norm for k in ("authority", "tahsildar", "signed", "officer", "dean", "principal", "controller")):
                    line_score += 2.5
                if wants_amount and re.search(r"(?:rs\.?|inr|₹|\b\d{4,}\b)", ln_norm):
                    line_score += 1.5
                # Boost lines containing monetary amounts, dates, or numerical criteria
                if re.search(r"(?:rs\.?|inr|₹|\d{2}[/-]\d{2}[/-]\d{4}|\d+(?:\.\d+)?%|\d{4}-\d{2,4})", ln_norm):
                    line_score += 0.6
                scored_lines.append((line_score, idx, ln))

            scored_lines.sort(key=lambda item: (-item[0], item[1]))
            best_score = scored_lines[0][0]
            if best_score > 0:
                selected_indices = sorted({idx for sc, idx, _ in scored_lines[:4] if sc > 0})
                snippet = " | ".join(lines[idx] for idx in selected_indices)
            else:
                snippet = " | ".join(lines[:2])

            points.append(
                f"Per {ev['document_title']} (Page {ev['page_number']}, {ev['section_title']}): {snippet}"
            )

        return "\n\n".join(points) if points else "INSUFFICIENT_EVIDENCE"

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
                "reasoning_steps": state.get("reasoning_steps", []) + [step],
            }

        context_blocks = []
        for idx, ev in enumerate(evidences, 1):
            context_blocks.append(
                f"[Evidence {idx}] (Document: '{ev['document_title']}', Page: {ev['page_number']}, Section: '{ev['section_title']}', Year: {ev['academic_year']})\n{ev['content']}"
            )
        context_str = "\n\n".join(context_blocks)
        user_prompt = f"Evidence:\n{context_str}\n\nQuestion: {query}\n\nReasoned Synthesis:"
        full_prompt = f"{cls.SYSTEM_INSTRUCTION}\n\n{user_prompt}"

        summary = ""
        provider_used = "deterministic"

        if (settings.AI_PROVIDER or "gemini").lower() == "groq":
            summary = cls._call_groq(user_prompt) or ""
            if summary:
                provider_used = f"groq:{settings.GROQ_MODEL}"
            else:
                summary = cls._call_gemini(full_prompt) or ""
                if summary:
                    provider_used = f"gemini:{settings.LLM_MODEL}"
        else:
            summary = cls._call_gemini(full_prompt) or ""
            if summary:
                provider_used = f"gemini:{settings.LLM_MODEL}"
            else:
                summary = cls._call_groq(user_prompt) or ""
                if summary:
                    provider_used = f"groq:{settings.GROQ_MODEL}"

        if not summary:
            summary = cls._deterministic_synthesis(query, evidences)

        step = f"Synthesized reasoning across {len(evidences)} evidence sources (engine: {provider_used})"
        return {
            "reasoning_summary": summary,
            "reasoning_steps": state.get("reasoning_steps", []) + [step],
        }
