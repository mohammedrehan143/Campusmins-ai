from datetime import datetime, timedelta
import hashlib
from typing import Optional
import uuid
from sqlalchemy import and_, or_, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.logging import logger
from app.database.models import Document, IngestionJob


ACTIVE_JOB_STATUSES = ("queued", "processing", "retryable")


def calculate_file_checksum(file_path: str) -> str:
    sha256 = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            sha256.update(chunk)
    return sha256.hexdigest()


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


def get_document_stage(document_id: str, processing_status: str) -> str:
    """Stateless stage mapping backed by persisted DB status."""
    return map_processing_stage(processing_status)


def enqueue_ingestion_job(
    db: Session,
    document_id: str,
    max_attempts: Optional[int] = None,
) -> Optional[IngestionJob]:
    """
    Idempotently creates a durable IngestionJob row for a document.
    Prevents duplicate active jobs and skips documents already processing or indexed.
    """
    doc_id = str(document_id)
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise ValueError(f"Document {doc_id} not found")

    if doc.processing_status == "indexed" and (doc.chunk_count or 0) > 0:
        logger.info("[JOB_QUEUE] Skipping enqueue for already indexed document_id=%s", doc_id)
        return None

    existing_active = (
        db.query(IngestionJob)
        .filter(
            IngestionJob.document_id == doc_id,
            IngestionJob.status.in_(ACTIVE_JOB_STATUSES),
        )
        .first()
    )
    if existing_active:
        logger.info(
            "[JOB_QUEUE] Duplicate enqueue prevented document_id=%s existing_job_id=%s status=%s",
            doc_id,
            existing_active.id,
            existing_active.status,
        )
        return existing_active

    if doc.processing_status == "processing":
        logger.info("[JOB_QUEUE] Document %s is already processing; skipping duplicate enqueue", doc_id)
        return None

    now = datetime.utcnow()
    job = IngestionJob(
        id=str(uuid.uuid4()),
        document_id=doc_id,
        status="queued",
        attempts=0,
        max_attempts=max(1, int(max_attempts or settings.INGESTION_MAX_JOB_RETRIES)),
        created_at=now,
        updated_at=now,
    )
    db.add(job)
    try:
        db.commit()
        db.refresh(job)
        logger.info("[JOB_QUEUE] Enqueued durable job_id=%s document_id=%s", job.id, doc_id)
        return job
    except IntegrityError:
        db.rollback()
        existing = (
            db.query(IngestionJob)
            .filter(
                IngestionJob.document_id == doc_id,
                IngestionJob.status.in_(ACTIVE_JOB_STATUSES),
            )
            .first()
        )
        logger.info("[JOB_QUEUE] Concurrent enqueue resolved to existing job_id=%s document_id=%s", getattr(existing, "id", None), doc_id)
        return existing


def claim_next_ingestion_job(
    db: Session,
    worker_id: str,
    lease_seconds: Optional[int] = None,
) -> Optional[IngestionJob]:
    """
    Atomically claims the next eligible queued, retryable, or lease-expired job.
    Two workers cannot claim the same job simultaneously.
    """
    lease_s = max(30, int(lease_seconds or settings.WORKER_JOB_LEASE_SECONDS))
    dialect = db.bind.dialect.name if db.bind is not None else "sqlite"

    for _ in range(5):
        now = datetime.utcnow()
        lease_until = now + timedelta(seconds=lease_s)

        if dialect == "postgresql":
            row = db.execute(
                text(
                    """
                    SELECT id FROM ingestion_jobs
                    WHERE (
                        status IN ('queued', 'retryable')
                        AND (next_retry_at IS NULL OR next_retry_at <= :now)
                    ) OR (
                        status = 'processing'
                        AND lease_expires_at IS NOT NULL
                        AND lease_expires_at <= :now
                    )
                    ORDER BY created_at ASC
                    FOR UPDATE SKIP LOCKED
                    LIMIT 1
                    """
                ),
                {"now": now},
            ).first()
            if not row:
                db.rollback()
                return None
            candidate_id = str(row[0])
        else:
            candidate = (
                db.query(IngestionJob)
                .filter(
                    or_(
                        and_(
                            IngestionJob.status.in_(("queued", "retryable")),
                            or_(IngestionJob.next_retry_at.is_(None), IngestionJob.next_retry_at <= now),
                        ),
                        and_(
                            IngestionJob.status == "processing",
                            IngestionJob.lease_expires_at.isnot(None),
                            IngestionJob.lease_expires_at <= now,
                        ),
                    )
                )
                .order_by(IngestionJob.created_at.asc())
                .first()
            )
            if not candidate:
                return None
            candidate_id = str(candidate.id)

        updated = (
            db.query(IngestionJob)
            .filter(
                IngestionJob.id == candidate_id,
                or_(
                    and_(
                        IngestionJob.status.in_(("queued", "retryable")),
                        or_(IngestionJob.next_retry_at.is_(None), IngestionJob.next_retry_at <= now),
                    ),
                    and_(
                        IngestionJob.status == "processing",
                        IngestionJob.lease_expires_at.isnot(None),
                        IngestionJob.lease_expires_at <= now,
                    ),
                ),
            )
            .update(
                {
                    IngestionJob.status: "processing",
                    IngestionJob.locked_by: worker_id,
                    IngestionJob.locked_at: now,
                    IngestionJob.lease_expires_at: lease_until,
                    IngestionJob.updated_at: now,
                    IngestionJob.attempts: IngestionJob.attempts + 1,
                },
                synchronize_session=False,
            )
        )
        if updated == 0:
            db.rollback()
            continue

        job = db.query(IngestionJob).filter(IngestionJob.id == candidate_id).first()
        if job and job.started_at is None:
            job.started_at = now

        # If an expired-lease job exceeded max_attempts, fail it instead of looping
        if job and job.attempts > job.max_attempts:
            job.status = "failed"
            job.completed_at = now
            job.locked_at = None
            job.locked_by = None
            job.lease_expires_at = None
            job.last_error = f"Exceeded maximum job attempts ({job.max_attempts}) after lease expiration."
            doc = db.query(Document).filter(Document.id == job.document_id).first()
            if doc and doc.processing_status != "indexed":
                doc.processing_status = "failed"
                doc.error_message = job.last_error
            db.commit()
            logger.error("[JOB_QUEUE] Job %s exceeded max_attempts=%s; marked failed", job.id, job.max_attempts)
            continue

        db.commit()
        if job:
            db.refresh(job)
            logger.info(
                "[JOB_QUEUE] Claimed job_id=%s document_id=%s worker=%s attempt=%s/%s",
                job.id,
                job.document_id,
                worker_id,
                job.attempts,
                job.max_attempts,
            )
        return job

    return None


def heartbeat_job_lease(
    db: Session,
    job_id: str,
    worker_id: str,
    lease_seconds: Optional[int] = None,
) -> bool:
    lease_s = max(30, int(lease_seconds or settings.WORKER_JOB_LEASE_SECONDS))
    now = datetime.utcnow()
    updated = (
        db.query(IngestionJob)
        .filter(
            IngestionJob.id == str(job_id),
            IngestionJob.locked_by == worker_id,
            IngestionJob.status == "processing",
        )
        .update(
            {
                IngestionJob.lease_expires_at: now + timedelta(seconds=lease_s),
                IngestionJob.updated_at: now,
            },
            synchronize_session=False,
        )
    )
    db.commit()
    return updated > 0


def complete_ingestion_job(db: Session, job_id: str, worker_id: str) -> None:
    now = datetime.utcnow()
    (
        db.query(IngestionJob)
        .filter(
            IngestionJob.id == str(job_id),
            IngestionJob.locked_by == worker_id,
        )
        .update(
            {
                IngestionJob.status: "completed",
                IngestionJob.completed_at: now,
                IngestionJob.updated_at: now,
                IngestionJob.locked_at: None,
                IngestionJob.locked_by: None,
                IngestionJob.lease_expires_at: None,
                IngestionJob.last_error: None,
                IngestionJob.next_retry_at: None,
            },
            synchronize_session=False,
        )
    )
    db.commit()
    logger.info("[JOB_QUEUE] Completed job_id=%s worker=%s", job_id, worker_id)


def release_ingestion_job_for_retry(
    db: Session,
    job_id: str,
    worker_id: str,
    reason: str,
    delay_seconds: float = 2.0,
    decrement_attempt: bool = False,
) -> None:
    """Safely relinquishes job ownership on graceful shutdown or memory pressure."""
    now = datetime.utcnow()
    job = db.query(IngestionJob).filter(IngestionJob.id == str(job_id)).first()
    if not job:
        return
    if decrement_attempt and job.attempts > 0:
        job.attempts -= 1
    job.status = "retryable"
    job.next_retry_at = now + timedelta(seconds=max(1.0, float(delay_seconds)))
    job.updated_at = now
    job.locked_at = None
    job.locked_by = None
    job.lease_expires_at = None
    job.last_error = reason
    doc = db.query(Document).filter(Document.id == job.document_id).first()
    if doc and doc.processing_status == "processing":
        doc.processing_status = "retryable"
        doc.error_message = reason
    db.commit()
    logger.warning(
        "[JOB_QUEUE] Released job_id=%s document_id=%s worker=%s next_retry_at=%s reason=%s",
        job_id,
        job.document_id,
        worker_id,
        job.next_retry_at.isoformat(),
        reason,
    )


def fail_or_retry_ingestion_job(
    db: Session,
    job_id: str,
    worker_id: str,
    error_message: str,
    retryable: bool,
    retry_after_seconds: Optional[float] = None,
) -> str:
    now = datetime.utcnow()
    job = db.query(IngestionJob).filter(IngestionJob.id == str(job_id)).first()
    if not job:
        return "failed"

    if retryable and job.attempts < job.max_attempts:
        delay = max(1.0, float(retry_after_seconds or settings.GROQ_INITIAL_BACKOFF))
        next_retry = now + timedelta(seconds=delay)
        job.status = "retryable"
        job.next_retry_at = next_retry
        job.updated_at = now
        job.locked_at = None
        job.locked_by = None
        job.lease_expires_at = None
        job.last_error = error_message
        db.commit()
        logger.warning(
            "[JOB_QUEUE] Scheduled retry job_id=%s document_id=%s attempt=%s/%s next_retry_at=%s",
            job.id,
            job.document_id,
            job.attempts,
            job.max_attempts,
            next_retry.isoformat(),
        )
        return "retryable"

    job.status = "failed"
    job.completed_at = now
    job.updated_at = now
    job.locked_at = None
    job.locked_by = None
    job.lease_expires_at = None
    job.last_error = error_message
    db.commit()
    logger.error(
        "[JOB_QUEUE] Permanently failed job_id=%s document_id=%s attempts=%s/%s error=%s",
        job.id,
        job.document_id,
        job.attempts,
        job.max_attempts,
        error_message,
    )
    return "failed"


def recover_stale_jobs(db: Session) -> int:
    """
    Recovers expired-lease jobs and ensures any uploaded/retryable/orphaned-processing
    documents have a durable IngestionJob row.
    """
    now = datetime.utcnow()
    recovered = 0

    expired_jobs = (
        db.query(IngestionJob)
        .filter(
            IngestionJob.status == "processing",
            IngestionJob.lease_expires_at.isnot(None),
            IngestionJob.lease_expires_at <= now,
        )
        .all()
    )
    for job in expired_jobs:
        doc = db.query(Document).filter(Document.id == job.document_id).first()
        if job.attempts >= job.max_attempts:
            job.status = "failed"
            job.completed_at = now
            job.last_error = f"Exceeded maximum job attempts ({job.max_attempts}) after worker interruption."
            if doc and doc.processing_status != "indexed":
                doc.processing_status = "failed"
                doc.error_message = job.last_error
        else:
            job.status = "retryable"
            job.next_retry_at = now
            job.last_error = "Recovered after worker lease expiration."
            if doc and doc.processing_status == "processing":
                doc.processing_status = "retryable"
                doc.error_message = job.last_error
        job.locked_at = None
        job.locked_by = None
        job.lease_expires_at = None
        job.updated_at = now
        recovered += 1

    if expired_jobs:
        db.commit()

    # Ensure documents in uploaded/retryable/orphaned-processing have an active job
    pending_docs = (
        db.query(Document)
        .filter(Document.processing_status.in_(("uploaded", "retryable", "processing")))
        .all()
    )
    for doc in pending_docs:
        has_active = (
            db.query(IngestionJob)
            .filter(
                IngestionJob.document_id == str(doc.id),
                IngestionJob.status.in_(ACTIVE_JOB_STATUSES),
            )
            .first()
        )
        if not has_active:
            if doc.processing_status == "processing":
                doc.processing_status = "retryable"
                doc.error_message = "Resuming after worker restart."
                db.commit()
            if enqueue_ingestion_job(db, str(doc.id)):
                recovered += 1

    return recovered
