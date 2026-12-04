"""Provider boundary for document-grounded answer generation."""

import re
from typing import Any, Dict, List, Optional, Tuple

from app.core.config import settings
from app.core.logging import logger
from app.services.groq_rate_limiter import groq_rate_limiter


class GroqAnswerClient:
    """Small synchronous Groq client with bounded timeouts and SDK retries."""

    FALLBACK_MODELS = ("qwen/qwen3.8-27b", "openai/gpt-oss-120b", "openai/gpt-oss-20b")

    @staticmethod
    def _new_client(api_key: str):
        from groq import Groq

        return Groq(
            api_key=api_key,
            timeout=settings.GROQ_TIMEOUT_SECONDS,
            max_retries=settings.GROQ_MAX_RETRIES,
        )

    @classmethod
    def generate(cls, messages: List[Dict[str, Any]]) -> Optional[str]:
        api_key = settings.GROQ_API_KEY
        if not api_key or api_key == "your_groq_api_key_here":
            logger.warning("[GROQ] GROQ_API_KEY is not configured; using deterministic grounded fallback")
            return None

        candidate_models: List[str] = []
        for model_name in [settings.GROQ_MODEL, *cls.FALLBACK_MODELS]:
            if model_name and model_name not in candidate_models:
                candidate_models.append(model_name)

        client = cls._new_client(api_key)
        for model_name in candidate_models:
            try:
                with groq_rate_limiter.slot():
                    response = client.chat.completions.create(
                        model=model_name,
                        messages=messages,
                        temperature=0.1,
                        max_completion_tokens=settings.GROQ_MAX_COMPLETION_TOKENS,
                    )
                choices = getattr(response, "choices", None) or []
                if not choices:
                    logger.warning("[GROQ] Completion returned no choices model=%s", model_name)
                    continue

                message = getattr(choices[0], "message", None)
                answer = (getattr(message, "content", None) or "").strip()
                # Strip reasoning tags if a reasoning model emits them
                answer = re.sub(r"<think>.*?</think>", "", answer, flags=re.DOTALL).strip()
                if not answer:
                    logger.warning("[GROQ] Completion returned empty content model=%s", model_name)
                    continue
                return answer
            except Exception as exc:
                # Never log exception text: provider exceptions can contain request details.
                status_code = getattr(exc, "status_code", None)
                logger.warning(
                    "[GROQ] Generation failed model=%s error_type=%s status=%s",
                    model_name,
                    type(exc).__name__,
                    status_code or "unknown",
                )
                if status_code == 404 or type(exc).__name__ == "NotFoundError":
                    continue
                return None
        return None


class GeminiAnswerClient:
    """Fallback Gemini client when AI_PROVIDER=gemini or GROQ_API_KEY is unset."""

    FALLBACK_MODELS = ("gemini-flash-latest", "gemini-3-flash-preview", "gemini-3.5-flash-lite")

    @classmethod
    def generate(cls, messages: List[Dict[str, Any]]) -> Optional[str]:
        api_key = settings.GEMINI_API_KEY
        if not api_key or api_key == "your_gemini_api_key_here":
            return None

        candidate_models: List[str] = []
        for model_name in [settings.GEMINI_MODEL, *cls.FALLBACK_MODELS]:
            if model_name and model_name not in candidate_models:
                candidate_models.append(model_name)

        try:
            import google.generativeai as genai
            genai.configure(api_key=api_key)
        except Exception as exc:
            logger.warning("[GEMINI] Configuration failed error_type=%s", type(exc).__name__)
            return None

        system_parts = [m["content"] for m in messages if m.get("role") == "system" and m.get("content")]
        user_parts = [m["content"] for m in messages if m.get("role") != "system" and m.get("content")]
        for model_name in candidate_models:
            try:
                model = genai.GenerativeModel(
                    model_name=model_name,
                    system_instruction="\n\n".join(system_parts) if system_parts else None,
                )
                response = model.generate_content(
                    "\n\n".join(user_parts),
                    generation_config={"temperature": 0.1, "max_output_tokens": settings.GROQ_MAX_COMPLETION_TOKENS},
                )
                answer = (getattr(response, "text", None) or "").strip()
                if answer:
                    return answer
            except Exception as exc:
                logger.warning("[GEMINI] Generation failed model=%s error_type=%s", model_name, type(exc).__name__)
                if type(exc).__name__ == "NotFound":
                    continue
                return None
        return None


def generate_grounded_answer(messages: List[Dict[str, Any]]) -> Tuple[Optional[str], str]:
    """Generate an answer using the configured LLM provider (Groq primary, Gemini fallback)."""
    preferred = (settings.AI_PROVIDER or "groq").strip().lower()
    if preferred == "gemini":
        answer = GeminiAnswerClient.generate(messages)
        if answer:
            return answer, f"gemini:{settings.GEMINI_MODEL}"
        answer = GroqAnswerClient.generate(messages)
        if answer:
            return answer, f"groq:{settings.GROQ_MODEL}"
        return None, "deterministic-source-excerpts"

    answer = GroqAnswerClient.generate(messages)
    if answer:
        return answer, f"groq:{settings.GROQ_MODEL}"
    answer = GeminiAnswerClient.generate(messages)
    if answer:
        return answer, f"gemini:{settings.GEMINI_MODEL}"
    return None, "deterministic-source-excerpts"
