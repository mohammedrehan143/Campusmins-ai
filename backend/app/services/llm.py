"""Provider boundary for document-grounded answer generation."""

from typing import Any, Dict, List, Optional

from app.core.config import settings
from app.core.logging import logger


class GroqAnswerClient:
    """Small synchronous Groq client with bounded timeouts and SDK retries."""

    @staticmethod
    def _new_client(api_key: str):
        from groq import Groq

        return Groq(
            api_key=api_key,
            timeout=settings.GROQ_TIMEOUT_SECONDS,
            max_retries=settings.GROQ_MAX_RETRIES,
        )

    @staticmethod
    def generate(messages: List[Dict[str, Any]]) -> Optional[str]:
        api_key = settings.GROQ_API_KEY
        if not api_key or api_key == "your_groq_api_key_here":
            logger.warning("[GROQ] GROQ_API_KEY is not configured; using deterministic grounded fallback")
            return None

        try:
            client = GroqAnswerClient._new_client(api_key)
            response = client.chat.completions.create(
                model=settings.GROQ_MODEL,
                messages=messages,
                temperature=0.1,
                max_completion_tokens=settings.GROQ_MAX_COMPLETION_TOKENS,
            )
            choices = getattr(response, "choices", None) or []
            if not choices:
                logger.warning("[GROQ] Completion returned no choices")
                return None

            message = getattr(choices[0], "message", None)
            answer = (getattr(message, "content", None) or "").strip()
            if not answer:
                logger.warning("[GROQ] Completion returned empty content")
                return None
            return answer
        except Exception as exc:
            # Never log exception text: provider exceptions can contain request details.
            status_code = getattr(exc, "status_code", None)
            logger.warning(
                "[GROQ] Generation failed error_type=%s status=%s",
                type(exc).__name__,
                status_code or "unknown",
            )
            return None
