import os
import hashlib
import uuid
from typing import Optional, Tuple
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.logging import logger
from app.database.models import Document, DocumentChunk
from app.ingestion.parser import DocumentParser
from app.ingestion.chunker import StructuralChunker
from app.ingestion.embedder import EmbeddingGenerator

class IngestionService:
    """End-to-end ingestion pipeline: checksum, parse, chunk, embed, persist."""

    @staticmethod
    def calculate_checksum(file_path: str) -> str:
        sha256 = hashlib.sha256()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                sha256.update(chunk)
        return sha256.hexdigest()

    @staticmethod
    def process_document(
        db: Session,
        document_id: str
    ) -> Document:
        doc = db.query(Document).filter(Document.id == document_id).first()
        if not doc:
            raise ValueError(f"Document {document_id} not found")

        doc.processing_status = "processing"
        db.commit()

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

            # 1. Parse into pages
            pages = DocumentParser.parse(file_path, doc.file_type)
            doc.page_count = len(pages)

            # 2. Structure-aware chunking
            chunker = StructuralChunker(target_chunk_size=400, overlap_size=60)
            raw_chunks = chunker.chunk_document(pages)

            # 3. Embedding generation
            embedder = EmbeddingGenerator()
            chunk_texts = [f"{c.section_title}\n{c.content}" for c in raw_chunks]
            embeddings = embedder.generate_batch(chunk_texts)

            # 4. Save Chunks
            doc_chunks = []
            for i, raw_chunk in enumerate(raw_chunks):
                emb = embeddings[i] if i < len(embeddings) else [0.0] * 768
                chunk_record = DocumentChunk(
                    id=str(uuid.uuid4()),
                    document_id=doc.id,
                    content=raw_chunk.content,
                    chunk_index=raw_chunk.chunk_index,
                    page_number=raw_chunk.page_number,
                    section_title=raw_chunk.section_title,
                    token_count=raw_chunk.token_count,
                    metadata_json=raw_chunk.metadata,
                    embedding=emb
                )
                doc_chunks.append(chunk_record)

            # Remove previous chunks if re-indexing
            db.query(DocumentChunk).filter(DocumentChunk.document_id == doc.id).delete()
            db.add_all(doc_chunks)

            doc.chunk_count = len(doc_chunks)
            doc.processing_status = "indexed"
            doc.error_message = None
            db.commit()
            db.refresh(doc)
            logger.info(f"Successfully indexed document {doc.title} ({doc.id}) with {len(doc_chunks)} chunks.")
            return doc

        except Exception as e:
            logger.error(f"Failed to ingest document {document_id}: {e}", exc_info=True)
            db.rollback()
            failed_doc = db.query(Document).filter(Document.id == document_id).first()
            if failed_doc:
                failed_doc.processing_status = "failed"
                failed_doc.error_message = str(e)
                db.commit()
                db.refresh(failed_doc)
            raise e
        finally:
            if is_remote_stored and os.path.exists(local_candidate):
                try:
                    os.remove(local_candidate)
                except OSError:
                    pass
