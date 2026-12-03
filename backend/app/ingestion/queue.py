import threading
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
from typing import Dict, Optional
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.logging import logger
from app.database.session import SessionLocal
from app.database.models import Document
from app.ingestion.service import IngestionService

# Single-worker bounded pool prevents OOM on 512MB instances during OCR/PDF ingestion
_INGESTION_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="cm-ingest")
_RECOVERY_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="cm-recover")
_STAGE_LOCK = threading.Lock()
_ACTIVE_STAGES: Dict[str, str] = {}
INGESTION_TIMEOUT_SECONDS = 180


def map_processing_stage(processing_status: str) -> str:
    """Maps DB processing_status values to UI lifecycle stages."""
    mapping = {
        "uploaded": "pending",
        "processing": "processing",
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


def enqueue_document_ingestion(document_id: str) -> None:
    """Submits a document ID to the bounded background ingestion worker pool."""
    set_document_stage(document_id, "pending")
    if settings.ENVIRONMENT == "test":
        _execute_ingestion_task(document_id)
        return
    _INGESTION_EXECUTOR.submit(_run_isolated_ingestion, document_id)


def recover_pending_ingestions() -> int:
    """
    Marks interrupted 'processing' jobs as failed (preventing OOM crash loops on restart)
    and re-enqueues queued 'uploaded' documents.
    """
    if settings.ENVIRONMENT == "test":
        return 0
    db: Session = SessionLocal()
    count = 0
    try:
        interrupted_processing = (
            db.query(Document)
            .filter(Document.processing_status == "processing")
            .all()
        )
        for doc in interrupted_processing:
            logger.warning(f"Marking interrupted 'processing' document {doc.id} ({doc.title}) as failed to avoid restart loop")
            doc.processing_status = "failed"
            doc.error_message = "Processing interrupted by server restart (possible memory or timeout limit). Please retry."
        if interrupted_processing:
            db.commit()

        queued_docs = (
            db.query(Document)
            .filter(Document.processing_status == "uploaded")
            .all()
        )
        for doc in queued_docs:
            logger.info(f"Recovering queued ingestion job for document {doc.id} ({doc.title})")
            enqueue_document_ingestion(str(doc.id))
            count += 1
    except Exception as e:
        logger.warning(f"Startup ingestion recovery skipped: {e}")
    finally:
        db.close()
    return count
