"""Shared process-local rate limiter for all Groq API calls.

Note: This limiter coordinates concurrency, minimum request spacing, and 429
cooldowns across all threads/jobs in a single backend process. If multiple
backend instances or Gunicorn workers are deployed, replace or back this with
a distributed limiter (e.g., Redis) for global cross-instance coordination.
"""

from contextlib import contextmanager
import threading
import time
from typing import Dict, Optional

from app.core.config import settings
from app.core.logging import logger


class GroqRateLimiter:
    """Thread-safe shared rate limiter for Groq Vision OCR and Chat Completions."""

    def __init__(
        self,
        max_concurrent: Optional[int] = None,
        min_interval_seconds: Optional[float] = None,
    ):
        self._cond = threading.Condition()
        self._max_concurrent_override = max_concurrent
        self._min_interval_override = min_interval_seconds
        self._active = 0
        self._waiting = 0
        self._last_request_at = 0.0
        self._cooldown_until = 0.0
        self._consecutive_429 = 0

    @property
    def max_concurrent(self) -> int:
        val = (
            self._max_concurrent_override
            if self._max_concurrent_override is not None
            else settings.GROQ_MAX_CONCURRENT_REQUESTS
        )
        return max(1, int(val))

    @property
    def min_interval_seconds(self) -> float:
        val = (
            self._min_interval_override
            if self._min_interval_override is not None
            else settings.GROQ_MIN_REQUEST_INTERVAL
        )
        return max(0.0, float(val))

    @property
    def queue_length(self) -> int:
        with self._cond:
            return self._waiting

    def stats(self) -> Dict[str, float]:
        with self._cond:
            return {
                "active": self._active,
                "queued": self._waiting,
                "max_concurrent": self.max_concurrent,
                "min_interval_s": self.min_interval_seconds,
            }

    def configure(
        self,
        max_concurrent: Optional[int] = None,
        min_interval_seconds: Optional[float] = None,
    ) -> None:
        with self._cond:
            self._max_concurrent_override = max_concurrent
            self._min_interval_override = min_interval_seconds
            self._cond.notify_all()

    def reset(self) -> None:
        with self._cond:
            self._active = 0
            self._waiting = 0
            self._last_request_at = 0.0
            self._cooldown_until = 0.0
            self._consecutive_429 = 0
            self._cond.notify_all()

    def remaining_cooldown(self) -> float:
        with self._cond:
            return max(0.0, self._cooldown_until - time.monotonic())

    def record_success(self) -> None:
        with self._cond:
            self._consecutive_429 = 0

    def notify_rate_limit(self, delay_seconds: float) -> None:
        """Broadcasts a rate-limit cooldown across all threads waiting on Groq."""
        if delay_seconds <= 0:
            return
        with self._cond:
            self._consecutive_429 += 1
            target = time.monotonic() + float(delay_seconds)
            if target > self._cooldown_until:
                self._cooldown_until = target
            self._cond.notify_all()

    def acquire(self, cancel_event: Optional[threading.Event] = None) -> None:
        with self._cond:
            self._waiting += 1
            try:
                while True:
                    if cancel_event and cancel_event.is_set():
                        raise InterruptedError("Cancelled while waiting for Groq rate limiter slot.")
                    now = time.monotonic()
                    ready_at = max(
                        self._last_request_at + self.min_interval_seconds if self._last_request_at > 0 else 0.0,
                        self._cooldown_until,
                    )
                    if self._active < self.max_concurrent and now >= ready_at:
                        self._active += 1
                        self._last_request_at = now
                        return

                    wait_seconds = max(0.05, min(1.0, ready_at - now)) if now < ready_at else 0.1
                    if self._waiting > 1:
                        logger.debug(
                            "[GROQ_LIMITER] Waiting for slot active=%s/%s queued=%s wait_s=%.2f",
                            self._active,
                            self.max_concurrent,
                            self._waiting,
                            wait_seconds,
                        )
                    self._cond.wait(timeout=wait_seconds)
            finally:
                self._waiting = max(0, self._waiting - 1)

    def release(self) -> None:
        with self._cond:
            self._active = max(0, self._active - 1)
            self._cond.notify_all()

    @contextmanager
    def slot(self, cancel_event: Optional[threading.Event] = None):
        self.acquire(cancel_event=cancel_event)
        try:
            yield
        finally:
            self.release()


# Process-wide shared Groq rate limiter instance
groq_rate_limiter = GroqRateLimiter()
