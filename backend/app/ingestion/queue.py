import threading
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
from typing import Dict, Set
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.logging import logger
from app.database.session import SessionLocal
from app.database.models import Document
from app.ingestion.service import IngestionService, DuplicateProcessingError

# Configurable bounded worker pool (default 1) prevents OOM on 512MB instances
_CONCURRENCY = max(1, int(settings.INGESTION_CONCURRENCY))
_INGESTION_EXECUTOR = ThreadPoolExecutor(max_workers=_CONCURRENCY, thread_name_prefix="cm-ingest")
_RECOVERY_EXECUTOR = ThreadPoolExecutor(max_workers=_CONCURRENCY, thread_name_prefix="cm-recover")
_STAGE_LOCK = threading.Lock()
_ACTIVE_STAGES: Dict[str, str] = {}
_ENQUEUED_IDS: Set[str] = set()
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


def _execute_ingestion_task(document_id: str) -> None:
    db: Session = SessionLocal()
    try:
        IngestionService.process_document(db, document_id, stage_callback=set_document_stage)
    except DuplicateProcessingError:
        logger.info(f"Skipped duplicate ingestion execution for document {document_id}")
    except Exception as e:
        logger.error(f"Background ingestion failed for document {document_id}: {type(e).__name__}: {e}")
    finally:
        db.close()


def _run_isolated_ingestion(document_id: str) -> None:
    """Runs ingestion with a hard timeout so stalled jobs fail cleanly instead of hanging forever."""
    set_document_stage(document_id, "text_extraction")
    future = _RECOVERY_EXECUTOR.submit(_execute_ingestion_task, document_id)
    try:
        future.result(timeout=INGESTION_TIMEOUT_SECONDS)
    except FuturesTimeoutError:
        logger.error(f"Ingestion timed out after {INGESTION_TIMEOUT_SECONDS}s for document {document_id}")
        set_document_stage(document_id, "failed")
        db: Session = SessionLocal()
        try:
            doc = db.query(Document).filter(Document.id == document_id).first()
            if doc and doc.processing_status != "indexed":
                doc.processing_status = "failed"
                doc.error_message = f"Processing timed out after {INGESTION_TIMEOUT_SECONDS} seconds."
                db.commit()
        finally:
            db.close()
    finally:
        with _STAGE_LOCK:
            _ENQUEUED_IDS.discard(str(document_id))


def enqueue_document_ingestion(document_id: str) -> bool:
    """Submits a document ID to the bounded background ingestion worker pool without duplicates."""
    doc_key = str(document_id)
    if settings.ENVIRONMENT == "test":
        set_document_stage(doc_key, "pending")
        _execute_ingestion_task(doc_key)
        return True

    with _STAGE_LOCK:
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
