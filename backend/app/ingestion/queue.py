from concurrent.futures import ThreadPoolExecutor
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.logging import logger
from app.database.session import SessionLocal
from app.ingestion.service import IngestionService

# Bounded worker pool prevents OOM and DB/API exhaustion during large bulk batches
_INGESTION_EXECUTOR = ThreadPoolExecutor(max_workers=3, thread_name_prefix="cm-ingest")


def map_processing_stage(processing_status: str) -> str:
    """Maps DB processing_status values to UI lifecycle stages."""
    mapping = {
        "uploaded": "pending",
        "processing": "processing",
        "indexed": "completed",
        "failed": "failed",
    }
    return mapping.get(processing_status or "uploaded", "pending")


def _run_isolated_ingestion(document_id: str) -> None:
    """Executes ingestion in an isolated DB session so one failure never affects another."""
    db: Session = SessionLocal()
    try:
        IngestionService.process_document(db, document_id)
    except Exception as e:
        logger.error(f"Background ingestion failed for document {document_id}: {e}")
    finally:
        db.close()


def enqueue_document_ingestion(document_id: str) -> None:
    """Submits a document ID to the bounded background ingestion worker pool."""
    if settings.ENVIRONMENT == "test":
        # In unit tests using in-memory SQLite, execute synchronously in isolated session helper via caller
        _run_isolated_ingestion(document_id)
        return
    _INGESTION_EXECUTOR.submit(_run_isolated_ingestion, document_id)
