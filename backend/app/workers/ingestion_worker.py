"""
Standalone background ingestion & OCR worker for CampusMind AI.

Run independently from FastAPI:
    python -m app.workers.ingestion_worker
"""

import gc
import os

# Keep OpenBLAS/OMP single-threaded to avoid thread-arena memory bloat on 512MB instances
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")

import signal
import socket
import threading
import time
from typing import Optional

from app.core.config import settings
from app.core.logging import logger, setup_logging
from app.database.session import SessionLocal, init_db
from app.ingestion.job_queue import (
    claim_next_ingestion_job,
    complete_ingestion_job,
    fail_or_retry_ingestion_job,
    heartbeat_job_lease,
    recover_stale_jobs,
    release_ingestion_job_for_retry,
)
from app.ingestion.parser import OCRProviderError, _get_ocr_engine
from app.ingestion.service import DuplicateProcessingError, IngestionService


def _get_rss_mb() -> Optional[float]:
    try:
        import psutil
        return round(psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024), 1)
    except Exception:
        return None


def _build_worker_id() -> str:
    return f"{socket.gethostname()}-{os.getpid()}"


def _initialize_ocr_once() -> None:
    """Initialize RapidOCR once per worker process and log memory delta."""
    if os.getenv("ENABLE_LOCAL_OCR", "true").lower() == "false":
        logger.info("[WORKER] Local RapidOCR disabled via ENABLE_LOCAL_OCR=false")
        return

    rss_before = _get_rss_mb()
    t0 = time.perf_counter()
    try:
        _get_ocr_engine()
        rss_after = _get_rss_mb()
        logger.info(
            "[WORKER] RapidOCR initialized once duration_ms=%s rss_before_mb=%s rss_after_mb=%s",
            int((time.perf_counter() - t0) * 1000),
            rss_before,
            rss_after,
        )
    except Exception as exc:
        logger.warning(
            "[WORKER] RapidOCR pre-initialization failed (%s: %s); will fall back to configured Vision OCR if needed",
            type(exc).__name__,
            exc,
        )


def _check_memory_above_threshold() -> bool:
    max_rss = float(getattr(settings, "WORKER_MAX_RSS_MB", 450.0))
    rss = _get_rss_mb()
    if rss is None or max_rss <= 0:
        return False
    if rss >= max_rss:
        gc.collect()
        rss_after = _get_rss_mb()
        if rss_after is not None and rss_after >= max_rss:
            logger.warning(
                "[WORKER] RSS memory %.1f MB reached safety threshold %.1f MB",
                rss_after,
                max_rss,
            )
            return True
    return False


def run_single_job_cycle(
    worker_id: str,
    shutdown_event: Optional[threading.Event] = None,
) -> bool:
    """
    Claims and processes at most one durable ingestion job.
    Returns True if a job was claimed (and processed/released), False if queue was empty.
    """
    if _check_memory_above_threshold():
        logger.error("[WORKER] Pausing job claiming due to high RSS memory")
        return False

    db = SessionLocal()
    job = None
    try:
        job = claim_next_ingestion_job(
            db,
            worker_id=worker_id,
            lease_seconds=settings.WORKER_JOB_LEASE_SECONDS,
        )
        if job is None:
            return False

        cancel_event = threading.Event()
        memory_abort = {"triggered": False}

        def _on_page_progress() -> None:
            rss_now = _get_rss_mb()
            logger.info(
                "[WORKER] Page checkpoint job_id=%s document_id=%s rss_mb=%s",
                job.id,
                job.document_id,
                rss_now,
            )
            heartbeat_job_lease(
                db,
                job_id=str(job.id),
                worker_id=worker_id,
                lease_seconds=settings.WORKER_JOB_LEASE_SECONDS,
            )
            if shutdown_event and shutdown_event.is_set():
                cancel_event.set()
            elif _check_memory_above_threshold():
                memory_abort["triggered"] = True
                cancel_event.set()

        # Mirror external shutdown into per-job cancel_event
        if shutdown_event and shutdown_event.is_set():
            cancel_event.set()

        try:
            IngestionService.process_document(
                db,
                str(job.document_id),
                cancel_event=cancel_event,
                progress_callback=_on_page_progress,
            )
            complete_ingestion_job(db, str(job.id), worker_id)
        except DuplicateProcessingError:
            logger.info("[WORKER] Document %s already claimed by another worker; completing job %s", job.document_id, job.id)
            complete_ingestion_job(db, str(job.id), worker_id)
        except InterruptedError as exc:
            reason = (
                "Paused due to worker memory safety threshold."
                if memory_abort["triggered"]
                else f"Worker interrupted for graceful shutdown: {exc}"
            )
            release_ingestion_job_for_retry(
                db,
                str(job.id),
                worker_id,
                reason=reason,
                delay_seconds=5.0,
                decrement_attempt=True,
            )
        except OCRProviderError as exc:
            fail_or_retry_ingestion_job(
                db,
                str(job.id),
                worker_id,
                error_message=str(exc),
                retryable=exc.retryable,
                retry_after_seconds=exc.retry_after_seconds,
            )
        except Exception as exc:
            fail_or_retry_ingestion_job(
                db,
                str(job.id),
                worker_id,
                error_message=f"{type(exc).__name__}: {exc}",
                retryable=False,
            )
        finally:
            gc.collect()
        return True
    finally:
        db.close()


def main() -> None:
    setup_logging()
    worker_id = _build_worker_id()
    shutdown_event = threading.Event()

    def _handle_signal(signum, _frame):
        logger.warning("[WORKER] Received signal %s; initiating graceful shutdown", signum)
        shutdown_event.set()

    signal.signal(signal.SIGINT, _handle_signal)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _handle_signal)

    logger.info("[WORKER] Starting CampusMind ingestion worker worker_id=%s rss_mb=%s", worker_id, _get_rss_mb())
    init_db()
    db = SessionLocal()
    try:
        recovered = recover_stale_jobs(db)
        if recovered:
            logger.info("[WORKER] Recovered %s stale/pending ingestion job(s)", recovered)
    finally:
        db.close()

    _initialize_ocr_once()

    poll_interval = max(0.5, float(getattr(settings, "WORKER_POLL_INTERVAL_SECONDS", 2.0)))
    while not shutdown_event.is_set():
        if _check_memory_above_threshold():
            logger.error("[WORKER] RSS memory threshold exceeded; exiting cleanly for fresh worker restart")
            break
        try:
            did_work = run_single_job_cycle(worker_id, shutdown_event=shutdown_event)
        except Exception as exc:
            logger.error("[WORKER] Unexpected poll loop error (%s): %s", type(exc).__name__, exc)
            did_work = False

        if not did_work:
            shutdown_event.wait(timeout=poll_interval)

    logger.info("[WORKER] Worker %s stopped cleanly", worker_id)


if __name__ == "__main__":
    main()
