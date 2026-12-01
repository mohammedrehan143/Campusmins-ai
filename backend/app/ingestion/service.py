import os
import hashlib
import uuid
from typing import Optional, Callable
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.logging import logger
from app.database.models import Document, DocumentChunk
from app.ingestion.parser import DocumentParser
from app.ingestion.chunker import StructuralChunker
from app.ingestion.embedder import EmbeddingGenerator


class IngestionService:
    """End-to-end ingestion pipeline: checksum, parse/OCR, chunk, embed, verify, persist."""

    @staticmethod
    def calculate_checksum(file_path: str) -> str:
        sha256 = hashlib.sha256()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                sha256.update(chunk)
        return sha256.hexdigest()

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
    def process_document(
        db: Session,
        document_id: str,
        stage_callback: Optional[Callable[[str, str], None]] = None,
    ) -> Document:
        doc = db.query(Document).filter(Document.id == document_id).first()
        if not doc:
            raise ValueError(f"Document {document_id} not found")

        def notify(stage: str) -> None:
            if stage_callback:
                stage_callback(str(doc.id), stage)

        doc.processing_status = "processing"
        doc.error_message = None
        db.commit()
        notify("text_extraction")

        file_path = doc.storage_path
        local_candidate = os.path.join(settings.STORAGE_DIR, os.path.basename(file_path))
        bucket_prefix = f"{settings.STORAGE_BUCKET_NAME or 'college-documents'}/"
        is_remote_stored = doc.storage_path.startswith(bucket_prefix)

        try:
            # Resolve file path (local cache or fetch from Supabase Storage)
            if not os.path.exists(file_path):
                from app.services.storage import StorageService
                if os.path.exists(local_candidate):
                    file_path = local_candidate
                else:
                    content = StorageService.get_file_bytes(doc.storage_path)
                    if content:
                        os.makedirs(settings.STORAGE_DIR, exist_ok=True)
                        with open(local_candidate, "wb") as f:
                            f.write(content)
                        file_path = local_candidate
                    else:
                        raise FileNotFoundError("Document binary could not be retrieved from storage.")

            # 1. Extract text (and run OCR automatically for scanned PDFs)
            pages = DocumentParser.parse(
                file_path,
                doc.file_type,
                on_ocr_start=lambda: notify("ocr"),
            )
            doc.page_count = len(pages)
            extracted_chars = sum(len((p.text or "").strip()) for p in pages)
            ocr_pages = sum(1 for page in pages if page.used_ocr)
            logger.info(
                "[INGESTION] Extracted document_id=%s pages=%s chars=%s ocr_pages=%s",
                doc.id,
                len(pages),
                extracted_chars,
                ocr_pages,
            )

            # 2. Structure-aware chunking
            notify("chunking")
            chunker = StructuralChunker(target_chunk_size=400, overlap_size=60)
            raw_chunks = chunker.chunk_document(pages)
            if not raw_chunks:
                raise ValueError("Document yielded zero text chunks after extraction.")
            IngestionService._validate_extraction(pages, raw_chunks, doc.title)

            # Keep document provenance available to retrieval without changing the schema.
            for raw_chunk in raw_chunks:
                raw_chunk.metadata.update({
                    "document_id": str(doc.id),
                    "document_title": doc.title,
                    "filename": doc.filename,
                    "file_type": doc.file_type,
                })

            # 3. Embedding generation
            notify("embedding_generation")
            embedder = EmbeddingGenerator()
            chunk_texts = [f"{c.section_title}\n{c.content}" for c in raw_chunks]
            embeddings = embedder.generate_batch(chunk_texts, task_type="retrieval_document")
            if len(embeddings) != len(raw_chunks):
                raise RuntimeError("Embedding count mismatch during vector generation.")

            # 4. Vector insertion
            notify("vector_insertion")
            doc_chunks = []
            for i, raw_chunk in enumerate(raw_chunks):
                emb = embeddings[i]
                if not emb or len(emb) != 768:
                    raise RuntimeError(f"Invalid embedding dimension ({len(emb) if emb else 0}) at chunk {i}.")
                chunk_record = DocumentChunk(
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
                doc_chunks.append(chunk_record)

            # Remove previous chunks if re-indexing, then insert new chunks
            db.query(DocumentChunk).filter(DocumentChunk.document_id == doc.id).delete()
            db.add_all(doc_chunks)
            db.flush()

            # 5. Verify chunks & embeddings persisted before marking Completed ('indexed')
            persisted_count = (
                db.query(DocumentChunk)
                .filter(DocumentChunk.document_id == doc.id, DocumentChunk.embedding.isnot(None))
                .count()
            )
            if persisted_count <= 0:
                raise RuntimeError("Vector verification failed: no embedded chunks persisted.")

            doc.chunk_count = persisted_count
            doc.processing_status = "indexed"
            doc.error_message = None
            db.commit()
            db.refresh(doc)
            notify("completed")
            logger.info(
                "[INGESTION] Indexed document_id=%s title=%r pages=%s chunks=%s",
                doc.id,
                doc.title,
                doc.page_count,
                persisted_count,
            )
            return doc

        except Exception as e:
            logger.error(f"Failed to ingest document {document_id}: {type(e).__name__}: {e}")
            db.rollback()
            failed_doc = db.query(Document).filter(Document.id == document_id).first()
            if failed_doc:
                failed_doc.processing_status = "failed"
                failed_doc.error_message = str(e)
                db.commit()
                db.refresh(failed_doc)
            notify("failed")
            raise e
        finally:
            if is_remote_stored and os.path.exists(local_candidate):
                try:
                    os.remove(local_candidate)
                except OSError:
                    pass
