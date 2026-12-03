from datetime import datetime, timedelta, timezone
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
from typing import Callable, Dict, Optional, Set
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.logging import logger
from app.database.session import SessionLocal
from app.database.models import Document
from app.ingestion.parser import OCRProviderError
from app.ingestion.service import IngestionService, DuplicateProcessingError

# Configurable bounded worker pool (default 1) prevents OOM on 512MB instances
_CONCURRENCY = max(1, int(settings.INGESTION_CONCURRENCY))
_INGESTION_EXECUTOR = ThreadPoolExecutor(max_workers=_CONCURRENCY, thread_name_prefix="cm-ingest")
_RECOVERY_EXECUTOR = ThreadPoolExecutor(max_workers=max(2, _CONCURRENCY * 2), thread_name_prefix="cm-recover")
_STAGE_LOCK = threading.Lock()
_ACTIVE_STAGES: Dict[str, str] = {}
_ENQUEUED_IDS: Set[str] = set()
_DELAYED_TIMERS: Dict[str, threading.Timer] = {}
_ACTIVE_CANCELS: Dict[str, threading.Event] = {}
_ACTIVE_FUTURES: Dict[str, Future] = {}
INGESTION_TIMEOUT_SECONDS = 180


def map_processing_stage(processing_status: str) -> str:
    """Maps DB processing_status values to UI lifecycle stages."""
    mapping = {
        "uploaded": "pending",
        "processing": "processing",
        "retryable": "processing",
        "indexed": "completed",
        "failed": "failed",
    }
    return mapping.get(processing_status or "uploaded", "pending")


def set_document_stage(document_id: str, stage: str) -> None:
    with _STAGE_LOCK:
        _ACTIVE_STAGES[str(document_id)] = stage


def get_document_stage(document_id: str, processing_status: str) -> str:
    with _STAGE_LOCK:
        if processing_status == "indexed":
            _ACTIVE_STAGES.pop(str(document_id), None)
            return "completed"
        if processing_status == "failed":
            _ACTIVE_STAGES.pop(str(document_id), None)
            return "failed"
        return _ACTIVE_STAGES.get(str(document_id), map_processing_stage(processing_status))


def schedule_delayed_retry(document_id: str, delay_seconds: float) -> bool:
    """Schedule a non-blocking delayed retry for a rate-limited document without holding a worker."""
    doc_key = str(document_id)
    delay = max(1.0, float(delay_seconds))
    next_retry_at = (datetime.now(timezone.utc) + timedelta(seconds=delay)).isoformat()

    def _fire():
        with _STAGE_LOCK:
            _DELAYED_TIMERS.pop(doc_key, None)
        logger.info("[QUEUE] Firing scheduled delayed retry document_id=%s", doc_key)
        enqueue_document_ingestion(doc_key)

    with _STAGE_LOCK:
        if doc_key in _DELAYED_TIMERS or doc_key in _ENQUEUED_IDS:
            logger.info("[QUEUE] Delayed retry already scheduled/queued for document_id=%s", doc_key)
            return False
        timer = threading.Timer(delay, _fire)
        timer.daemon = True
        _DELAYED_TIMERS[doc_key] = timer
        _ACTIVE_STAGES[doc_key] = "pending"
        timer.start()

    logger.info(
        "[QUEUE] Scheduled delayed retry document_id=%s delay_s=%.2f next_retry_at=%s",
        doc_key,
        delay,
        next_retry_at,
    )
    return True


def _execute_ingestion_task(
    document_id: str,
    cancel_event: Optional[threading.Event] = None,
    progress_callback: Optional[Callable[[], None]] = None,
) -> Optional[float]:
    """Runs ingestion and returns retry_after_seconds if the job was deferred as retryable."""
    db: Session = SessionLocal()
    try:
        IngestionService.process_document(
            db,
            document_id,
            stage_callback=set_document_stage,
            cancel_event=cancel_event,
            progress_callback=progress_callback,
        )
        return None
    except DuplicateProcessingError:
        logger.info(f"Skipped duplicate ingestion execution for document {document_id}")
        return None
    except InterruptedError:
        logger.warning(f"Ingestion worker cleanly exited after cancellation for document {document_id}")
        return None
    except OCRProviderError as e:
        logger.error(f"Background OCR failed for document {document_id}: {e}")
        if e.retryable:
            doc = db.query(Document).filter(Document.id == document_id).first()
            if doc and doc.processing_status == "retryable":
                return e.retry_after_seconds or float(settings.GROQ_INITIAL_BACKOFF)
        return None
    except Exception as e:
        logger.error(f"Background ingestion failed for document {document_id}: {type(e).__name__}: {e}")
        return None
    finally:
        db.close()


def _run_isolated_ingestion(document_id: str) -> None:
    """
    Runs ingestion with:
    - cooperative cancellation and ownership handoff before resuming,
    - progress-based stall timeout (INGESTION_STALL_TIMEOUT_SECONDS), and
    - overall document-processing deadline (INGESTION_DOCUMENT_TIMEOUT_SECONDS).
    """
    doc_key = str(document_id)
    prev_future: Optional[Future] = None
    with _STAGE_LOCK:
        prev_cancel = _ACTIVE_CANCELS.get(doc_key)
        if prev_cancel is not None:
            prev_cancel.set()
        prev_future = _ACTIVE_FUTURES.get(doc_key)

    if prev_future is not None and not prev_future.done():
        logger.info("[QUEUE] Waiting for previous worker to relinquish document_id=%s", doc_key)
        try:
            prev_future.result(timeout=10.0)
        except Exception:
            pass

    cancel_event = threading.Event()
    started_at = time.monotonic()
    last_progress_at = started_at
    progress_lock = threading.Lock()

    def _on_progress() -> None:
        nonlocal last_progress_at
        with progress_lock:
            last_progress_at = time.monotonic()

    set_document_stage(doc_key, "text_extraction")
    future = _RECOVERY_EXECUTOR.submit(_execute_ingestion_task, doc_key, cancel_event, _on_progress)
    with _STAGE_LOCK:
        _ACTIVE_CANCELS[doc_key] = cancel_event
        _ACTIVE_FUTURES[doc_key] = future

    stall_timeout = max(1.0, float(getattr(settings, "INGESTION_STALL_TIMEOUT_SECONDS", INGESTION_TIMEOUT_SECONDS)))
    doc_timeout = max(stall_timeout, float(getattr(settings, "INGESTION_DOCUMENT_TIMEOUT_SECONDS", 1800.0)))
    poll_interval = max(0.05, min(1.0, stall_timeout / 4.0))

    deferred_delay: Optional[float] = None
    timed_out_reason: Optional[str] = None
    try:
        while True:
            try:
                deferred_delay = future.result(timeout=poll_interval)
                break
            except FuturesTimeoutError:
                now = time.monotonic()
                with progress_lock:
                    stalled_for = now - last_progress_at
                elapsed = now - started_at
                if stalled_for >= stall_timeout:
                    timed_out_reason = f"Processing stalled with no page progress for {int(stall_timeout)} seconds."
                    break
                if elapsed >= doc_timeout:
                    timed_out_reason = f"Processing exceeded overall document deadline of {int(doc_timeout)} seconds."
                    break

        if timed_out_reason is not None:
            cancel_event.set()
            logger.error(
                "[QUEUE] Ingestion timed out document_id=%s reason=%s; waiting for worker relinquishment",
                doc_key,
                timed_out_reason,
            )
            try:
                future.result(timeout=5.0)
            except Exception:
                pass
            set_document_stage(doc_key, "failed")
            db: Session = SessionLocal()
            try:
                doc = db.query(Document).filter(Document.id == doc_key).first()
                if doc and doc.processing_status != "indexed":
                    doc.processing_status = "failed"
                    doc.error_message = timed_out_reason
                    db.commit()
            finally:
                db.close()
    finally:
        with _STAGE_LOCK:
            if _ACTIVE_CANCELS.get(doc_key) is cancel_event:
                _ACTIVE_CANCELS.pop(doc_key, None)
            if _ACTIVE_FUTURES.get(doc_key) is future:
                _ACTIVE_FUTURES.pop(doc_key, None)
            _ENQUEUED_IDS.discard(doc_key)

    if deferred_delay is not None and not cancel_event.is_set():
        schedule_delayed_retry(doc_key, deferred_delay)


def enqueue_document_ingestion(document_id: str) -> bool:
    """Submits a document ID to the bounded background ingestion worker pool without duplicates."""
    doc_key = str(document_id)
    if settings.ENVIRONMENT == "test":
        set_document_stage(doc_key, "pending")
        _execute_ingestion_task(doc_key)
        return True

    with _STAGE_LOCK:
        existing_timer = _DELAYED_TIMERS.pop(doc_key, None)
        if existing_timer is not None:
            existing_timer.cancel()
        if doc_key in _ENQUEUED_IDS:
            logger.info(f"Document {doc_key} is already queued for ingestion; skipping duplicate enqueue.")
            return False
        _ENQUEUED_IDS.add(doc_key)
        _ACTIVE_STAGES[doc_key] = "pending"
        queue_len = len(_ENQUEUED_IDS)

    logger.info("[QUEUE] Enqueued document_id=%s queue_length=%s", doc_key, queue_len)
    _INGESTION_EXECUTOR.submit(_run_isolated_ingestion, doc_key)
    return True


def recover_pending_ingestions() -> int:
    """
    Resumes interrupted 'processing' jobs from their last_processed_page checkpoint up to
    INGESTION_MAX_JOB_RETRIES, and re-enqueues 'uploaded' and 'retryable' documents.
    """
    if settings.ENVIRONMENT == "test":
        return 0
    db: Session = SessionLocal()
    count = 0
    max_retries = max(1, int(settings.INGESTION_MAX_JOB_RETRIES))
    try:
        interrupted_processing = (
            db.query(Document)
            .filter(Document.processing_status == "processing")
            .all()
        )
        for doc in interrupted_processing:
            doc_key = str(doc.id)
            with _STAGE_LOCK:
                if doc_key in _ENQUEUED_IDS or doc_key in _DELAYED_TIMERS or doc_key in _ACTIVE_FUTURES:
                    continue
            retries = doc.retry_count or 0
            if retries < max_retries:
                doc.retry_count = retries + 1
                doc.processing_status = "retryable"
                doc.error_message = (
                    f"Resuming from page {(doc.last_processed_page or 0) + 1} after restart "
                    f"(attempt {doc.retry_count}/{max_retries})."
                )
                logger.warning(
                    "[RECOVERY] Re-queuing interrupted document_id=%s title=%r last_page=%s retry=%s/%s",
                    doc.id,
                    doc.title,
                    doc.last_processed_page or 0,
                    doc.retry_count,
                    max_retries,
                )
            else:
                doc.processing_status = "failed"
                doc.error_message = (
                    f"Exceeded maximum retry attempts ({max_retries}) after server interruption."
                )
                logger.error(
                    "[RECOVERY] Exhausted retries for document_id=%s title=%r",
                    doc.id,
                    doc.title,
                )
        if interrupted_processing:
            db.commit()

        recoverable_docs = (
            db.query(Document)
            .filter(Document.processing_status.in_(["uploaded", "retryable"]))
            .all()
        )
        for doc in recoverable_docs:
            if enqueue_document_ingestion(str(doc.id)):
                count += 1
    except Exception as e:
        logger.warning(f"Startup ingestion recovery skipped: {e}")
    finally:
        db.close()
    return count
