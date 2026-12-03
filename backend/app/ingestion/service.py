import os
import hashlib
import threading
import time
import uuid
from typing import Optional, Callable, List
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.logging import logger
from app.database.models import Document, DocumentChunk
from app.ingestion.parser import DocumentParser, OCRProviderError
from app.ingestion.chunker import StructuralChunker
from app.ingestion.embedder import EmbeddingGenerator


def _get_rss_mb() -> Optional[float]:
    try:
        import psutil
        return round(psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024), 1)
    except Exception:
        return None


class DuplicateProcessingError(RuntimeError):
    """Raised when another worker already holds the processing lock for a document."""


class IngestionService:
    """End-to-end incremental ingestion pipeline with per-page checkpointing."""

    @staticmethod
    def calculate_checksum(file_path: str) -> str:
        sha256 = hashlib.sha256()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                sha256.update(chunk)
        return sha256.hexdigest()

    @staticmethod
    def _validate_page_text(page, document_title: str) -> int:
        text = page.text or ""
        extracted_chars = len(text.strip())
        if extracted_chars == 0:
            return 0
        replacement_count = text.count("\ufffd")
        if "\x00" in text or replacement_count > max(5, int(extracted_chars * 0.05)):
            raise ValueError(
                f"Extracted text appears corrupted ({replacement_count} replacement characters) "
                f"on page {page.page_number} of '{document_title}'."
            )
        return extracted_chars

    @staticmethod
    def _validate_extraction(pages, chunks, document_title: str) -> int:
        if not pages:
            raise ValueError("No pages were extracted from the document.")

        extracted_chars = sum(len((page.text or "").strip()) for page in pages)
        if extracted_chars == 0:
            raise ValueError("No readable text extracted from document (empty or unreadable scan).")

        all_text = "\n".join(page.text or "" for page in pages)
        replacement_count = all_text.count("\ufffd")
        if "\x00" in all_text or replacement_count > max(5, int(extracted_chars * 0.05)):
            raise ValueError(
                f"Extracted text appears corrupted ({replacement_count} replacement characters). "
                "Please inspect the source document or OCR output."
            )

        # Ensure every non-empty extracted line remains represented in a chunk.
        def normalize(value: str) -> str:
            return " ".join((value or "").split()).casefold()

        for page in pages:
            page_chunks = [chunk.content for chunk in chunks if chunk.page_number == page.page_number]
            chunk_text = normalize("\n".join(page_chunks))
            for line in (page.text or "").splitlines():
                expected = normalize(line)
                if expected and expected not in chunk_text:
                    raise RuntimeError(
                        f"Chunk coverage check failed for document '{document_title}', page {page.page_number}."
                    )
        return extracted_chars

    @staticmethod
    def _claim_document_lock(db: Session, document_id: str) -> Optional[Document]:
        """Atomically transition document to 'processing' so two workers cannot overlap."""
        updated = (
            db.query(Document)
            .filter(
                Document.id == document_id,
                Document.processing_status.in_(["uploaded", "retryable", "failed"]),
            )
            .update(
                {
                    Document.processing_status: "processing",
                    Document.error_message: None,
                },
                synchronize_session=False,
            )
        )
        db.commit()
        if updated == 0:
            existing = db.query(Document).filter(Document.id == document_id).first()
            if not existing:
                raise ValueError(f"Document {document_id} not found")
            if existing.processing_status == "processing":
                logger.info("[INGESTION] Skipping duplicate worker claim document_id=%s status=processing", document_id)
                raise DuplicateProcessingError(f"Document {document_id} is already being processed.")
            if existing.processing_status == "indexed":
                logger.info("[INGESTION] Document already indexed document_id=%s", document_id)
                return None
        return db.query(Document).filter(Document.id == document_id).first()

    @staticmethod
    def process_document(
        db: Session,
        document_id: str,
        stage_callback: Optional[Callable[[str, str], None]] = None,
        cancel_event: Optional[threading.Event] = None,
        progress_callback: Optional[Callable[[], None]] = None,
    ) -> Document:
        started_at = time.monotonic()
        doc = IngestionService._claim_document_lock(db, document_id)
        if doc is None:
            return db.query(Document).filter(Document.id == document_id).first()

        def notify(stage: str) -> None:
            if stage_callback:
                stage_callback(str(doc.id), stage)

        notify("text_extraction")

        file_path = doc.storage_path
        local_candidate = os.path.join(settings.STORAGE_DIR, os.path.basename(file_path))
        bucket_prefix = f"{settings.STORAGE_BUCKET_NAME or 'college-documents'}/"
        is_remote_stored = doc.storage_path.startswith(bucket_prefix)

        try:
            # Resolve file path (local cache or stream from Supabase Storage)
            if not os.path.exists(file_path):
                from app.services.storage import StorageService
                if os.path.exists(local_candidate):
                    file_path = local_candidate
                else:
                    ok = StorageService.download_to_file(doc.storage_path, local_candidate)
                    if ok and os.path.exists(local_candidate):
                        file_path = local_candidate
                    else:
                        raise FileNotFoundError("Document binary could not be retrieved from storage.")

            max_existing_idx = (
                db.query(func.max(DocumentChunk.chunk_index))
                .filter(DocumentChunk.document_id == doc.id)
                .scalar()
            )
            next_chunk_idx = (max_existing_idx + 1) if max_existing_idx is not None else 0

            # If no chunks exist yet (e.g. manual retry after chunk cleanup), start from page 1
            start_page = 1 if max_existing_idx is None else max(1, (doc.last_processed_page or 0) + 1)
            if start_page > 1:
                logger.info(
                    "[INGESTION] Resuming from checkpoint document_id=%s filename=%r start_page=%s",
                    doc.id,
                    doc.filename,
                    start_page,
                )

            chunker = StructuralChunker(target_chunk_size=400, overlap_size=60)
            embedder = EmbeddingGenerator()
            batch_size = max(1, int(settings.INGESTION_EMBEDDING_BATCH_SIZE))

            total_pages_seen = doc.page_count or 0
            pages_processed_now = 0
            total_ocr_retries = 0
            total_chunks_now = 0
            extracted_chars_now = 0
            provider_counts = {"native": 0, "rapidocr": 0, "groq": 0, "gemini": 0, "other": 0}
            peak_rss_mb = _get_rss_mb() or 0.0

            # Process page-by-page incrementally so large PDFs stay bounded in memory
            for page in DocumentParser.iter_pages(
                file_path,
                doc.file_type,
                on_ocr_start=lambda: notify("ocr"),
                start_page=start_page,
                cancel_event=cancel_event,
            ):
                if cancel_event and cancel_event.is_set():
                    raise InterruptedError("Ingestion worker cancelled before committing page.")
                total_pages_seen = max(total_pages_seen, page.total_pages)
                page_chars = IngestionService._validate_page_text(page, doc.title)
                extracted_chars_now += page_chars
                total_ocr_retries += page.ocr_retries
                prov = (page.ocr_provider or "").lower()
                if prov.startswith("native"):
                    provider_counts["native"] += 1
                elif prov == "rapidocr":
                    provider_counts["rapidocr"] += 1
                elif prov.startswith("groq"):
                    provider_counts["groq"] += 1
                elif prov.startswith("gemini"):
                    provider_counts["gemini"] += 1
                else:
                    provider_counts["other"] += 1
                cur_rss = _get_rss_mb() or 0.0
                if cur_rss > peak_rss_mb:
                    peak_rss_mb = cur_rss

                logger.info(
                    "[INGESTION] stage=extract document_id=%s filename=%r page=%s/%s ocr_provider=%s ocr_retries=%s chars=%s rss_mb=%s",
                    doc.id,
                    doc.filename,
                    page.page_number,
                    total_pages_seen,
                    page.ocr_provider,
                    page.ocr_retries,
                    page_chars,
                    _get_rss_mb(),
                )

                if page_chars > 0:
                    notify("chunking")
                    raw_chunks = chunker.chunk_document([page])
                    if raw_chunks:
                        IngestionService._validate_extraction([page], raw_chunks, doc.title)
                        for offset, raw_chunk in enumerate(raw_chunks):
                            raw_chunk.chunk_index = next_chunk_idx + offset
                            raw_chunk.metadata.update({
                                "document_id": str(doc.id),
                                "document_title": doc.title,
                                "filename": doc.filename,
                                "file_type": doc.file_type,
                            })
                        next_chunk_idx += len(raw_chunks)

                        # Generate embeddings in bounded batches
                        notify("embedding_generation")
                        embeddings: List[List[float]] = []
                        for start in range(0, len(raw_chunks), batch_size):
                            batch = raw_chunks[start:start + batch_size]
                            batch_texts = [f"{c.section_title}\n{c.content}" for c in batch]
                            batch_embs = embedder.generate_batch(batch_texts, task_type="retrieval_document")
                            if len(batch_embs) != len(batch):
                                raise RuntimeError("Embedding count mismatch during vector generation.")
                            embeddings.extend(batch_embs)
                            logger.info(
                                "[INGESTION] stage=embed document_id=%s page=%s/%s batch=%s-%s/%s rss_mb=%s",
                                doc.id,
                                page.page_number,
                                total_pages_seen,
                                start + 1,
                                start + len(batch),
                                len(raw_chunks),
                                _get_rss_mb(),
                            )

                        # Idempotent per-page chunk replacement + checkpoint commit
                        notify("vector_insertion")
                        doc_chunks = []
                        for i, raw_chunk in enumerate(raw_chunks):
                            emb = embeddings[i]
                            if not emb or len(emb) != 768:
                                raise RuntimeError(f"Invalid embedding dimension ({len(emb) if emb else 0}) at chunk {i}.")
                            doc_chunks.append(
                                DocumentChunk(
                                    id=str(uuid.uuid4()),
                                    document_id=doc.id,
                                    content=raw_chunk.content,
                                    chunk_index=raw_chunk.chunk_index,
                                    page_number=raw_chunk.page_number,
                                    section_title=raw_chunk.section_title,
                                    token_count=raw_chunk.token_count,
                                    metadata_json=raw_chunk.metadata,
                                    embedding=emb,
                                )
                            )

                        db.query(DocumentChunk).filter(
                            DocumentChunk.document_id == doc.id,
                            DocumentChunk.page_number == page.page_number,
                        ).delete()
                        db.add_all(doc_chunks)
                        total_chunks_now += len(doc_chunks)
                        del raw_chunks, embeddings, doc_chunks

                if cancel_event and cancel_event.is_set():
                    raise InterruptedError("Ingestion worker cancelled before committing page checkpoint.")
                doc.page_count = total_pages_seen
                doc.last_processed_page = page.page_number
                db.commit()
                if progress_callback:
                    progress_callback()
                pages_processed_now += 1
                del page

            if cancel_event and cancel_event.is_set():
                raise InterruptedError("Ingestion worker cancelled before finalizing document.")

            # Verify chunks & embeddings persisted before marking Completed ('indexed')
            persisted_count = (
                db.query(DocumentChunk)
                .filter(DocumentChunk.document_id == doc.id, DocumentChunk.embedding.isnot(None))
                .count()
            )
            if persisted_count <= 0:
                if total_pages_seen == 0:
                    raise ValueError("No pages were extracted from the document.")
                raise ValueError("No readable text extracted from document (empty or unreadable scan).")

            doc.chunk_count = persisted_count
            doc.page_count = max(doc.page_count or 0, total_pages_seen)
            doc.processing_status = "indexed"
            doc.error_message = None
            db.commit()
            db.refresh(doc)
            notify("completed")
            duration_ms = int((time.monotonic() - started_at) * 1000)
            logger.info(
                "[INGESTION] Indexed document_id=%s filename=%r pages=%s processed_now=%s chunks=%s native_pages=%s rapidocr_pages=%s groq_pages=%s gemini_pages=%s ocr_retries=%s duration_ms=%s peak_rss_mb=%s",
                doc.id,
                doc.filename,
                doc.page_count,
                pages_processed_now,
                persisted_count,
                provider_counts["native"],
                provider_counts["rapidocr"],
                provider_counts["groq"],
                provider_counts["gemini"],
                total_ocr_retries,
                duration_ms,
                peak_rss_mb,
            )
            return doc

        except DuplicateProcessingError:
            raise
        except InterruptedError as e:
            logger.warning(
                "[INGESTION] Worker cancelled/relinquished document_id=%s filename=%r reason=%s",
                document_id,
                getattr(doc, "filename", "unknown"),
                e,
            )
            db.rollback()
            raise
        except Exception as e:
            if cancel_event and cancel_event.is_set():
                logger.warning(
                    "[INGESTION] Suppressing post-cancellation status write document_id=%s error_type=%s",
                    document_id,
                    type(e).__name__,
                )
                db.rollback()
                raise InterruptedError("Ingestion worker cancelled.") from e
            duration_ms = int((time.monotonic() - started_at) * 1000)
            is_retryable = isinstance(e, OCRProviderError) and e.retryable
            retry_after_s = getattr(e, "retry_after_seconds", None) if is_retryable else None
            logger.error(
                "[INGESTION] Failed document_id=%s filename=%r error_type=%s retryable=%s retry_after_s=%s duration_ms=%s rss_mb=%s error=%s",
                document_id,
                getattr(doc, "filename", "unknown"),
                type(e).__name__,
                is_retryable,
                retry_after_s,
                duration_ms,
                _get_rss_mb(),
                e,
            )
            db.rollback()
            failed_doc = db.query(Document).filter(Document.id == document_id).first()
            if failed_doc:
                current_retries = failed_doc.retry_count or 0
                target_status = (
                    "retryable"
                    if is_retryable and current_retries < settings.INGESTION_MAX_JOB_RETRIES
                    else "failed"
                )
                if target_status == "retryable":
                    failed_doc.retry_count = current_retries + 1
                failed_doc.processing_status = target_status
                failed_doc.error_message = str(e)
                try:
                    db.commit()
                    db.refresh(failed_doc)
                except Exception as db_exc:
                    db.rollback()
                    logger.error(
                        "[INGESTION] Database error persisting processing_status=%s for document_id=%s (%s): %s",
                        target_status,
                        document_id,
                        type(db_exc).__name__,
                        db_exc,
                    )
                    raise db_exc
                logger.info(
                    "[INGESTION] Final status document_id=%s status=%s retry_count=%s last_processed_page=%s",
                    document_id,
                    target_status,
                    failed_doc.retry_count,
                    failed_doc.last_processed_page,
                )
            notify("failed" if not is_retryable else "retryable")
            raise e
        finally:
            if is_remote_stored and os.path.exists(local_candidate):
                try:
                    os.remove(local_candidate)
                except OSError:
                    pass
