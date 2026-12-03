import json
import os
import shutil
import uuid
from typing import List, Optional, Dict, Any, Set, Tuple
from fastapi import APIRouter, BackgroundTasks, Depends, UploadFile, File, Form, HTTPException, status
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.logging import logger
from app.database.session import get_db
from app.database.models import Document, DocumentChunk, Profile
from app.schemas.document import (
    DocumentResponse,
    DocumentChunkResponse,
    BulkUploadItemResult,
    BulkUploadResponse,
    BulkStatusRequest,
    DocumentStatusItem,
    BulkRetryRequest,
)
from app.security.roles import get_current_user, get_current_user_optional, require_faculty, require_dept_admin
from app.ingestion.service import IngestionService
from app.ingestion.queue import enqueue_document_ingestion, map_processing_stage, get_document_stage, set_document_stage
from app.services.storage import StorageService

router = APIRouter()

ALLOWED_EXTENSIONS = {"pdf", "docx", "doc", "xlsx", "xls", "csv", "txt", "md"}
MAX_BULK_FILES = 50
MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024  # 50 MB matching Supabase bucket limit


def _process_in_background(document_id: str, test_db: Optional[Session] = None) -> None:
    if settings.ENVIRONMENT == "test" and test_db is not None:
        try:
            IngestionService.process_document(test_db, document_id, stage_callback=set_document_stage)
        except Exception as e:
            logger.error(f"Test background ingestion failed for {document_id}: {e}")
        return
    enqueue_document_ingestion(document_id)


def _to_status_item(doc: Document) -> DocumentStatusItem:
    return DocumentStatusItem(
        id=str(doc.id),
        title=doc.title,
        filename=doc.filename,
        processing_status=doc.processing_status,
        stage=map_processing_stage(doc.processing_status),
        detail_stage=get_document_stage(str(doc.id), doc.processing_status),
        chunk_count=doc.chunk_count or 0,
        page_count=doc.page_count or 0,
        file_size_bytes=doc.file_size_bytes or 0,
        error_message=doc.error_message,
    )


def _stage_uploaded_file(
    *,
    file: UploadFile,
    title: str,
    department_id: Optional[str],
    document_category: str,
    academic_year: str,
    version: str,
    current_user: Profile,
    db: Session,
    batch_checksums: Optional[Set[str]] = None,
) -> Tuple[Optional[Document], Optional[str], int]:
    """
    Validates, saves, deduplicates, mirrors to Supabase Storage, and persists a Document row.
    Returns (document, error_message, file_size_bytes).
    """
    raw_name = os.path.basename(file.filename or "unknown.pdf")
    ext = raw_name.rsplit(".", 1)[-1].lower() if "." in raw_name else ""
    if ext not in ALLOWED_EXTENSIONS:
        return None, f"Unsupported file type '.{ext}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}", 0

    os.makedirs(settings.STORAGE_DIR, exist_ok=True)
    doc_id = str(uuid.uuid4())
    stored_filename = f"{doc_id}_{raw_name}"
    file_path = os.path.join(settings.STORAGE_DIR, stored_filename)

    file.file.seek(0)
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    file_size = os.path.getsize(file_path)
    if file_size == 0:
        os.remove(file_path)
        return None, f"Empty file: '{raw_name}' is 0 bytes.", 0
    if file_size > MAX_FILE_SIZE_BYTES:
        os.remove(file_path)
        return None, f"File too large: '{raw_name}' exceeds 50 MB limit.", file_size

    checksum = IngestionService.calculate_checksum(file_path)

    if batch_checksums is not None and checksum in batch_checksums:
        os.remove(file_path)
        return None, f"Duplicate file in batch: '{raw_name}' has identical content to another queued file.", file_size

    existing_doc = db.query(Document).filter(Document.checksum == checksum).first()
    if existing_doc and existing_doc.processing_status == "indexed" and (existing_doc.chunk_count or 0) > 0:
        os.remove(file_path)
        return existing_doc, f"Duplicate document detected: '{existing_doc.title}' already uploaded.", file_size

    if batch_checksums is not None:
        batch_checksums.add(checksum)

    storage_destination = StorageService.upload_file(file_path, stored_filename)

    if existing_doc:
        existing_doc.title = title
        existing_doc.filename = raw_name
        existing_doc.file_type = ext
        existing_doc.storage_path = storage_destination
        existing_doc.department_id = department_id or current_user.department_id
        existing_doc.uploaded_by = current_user.id
        existing_doc.document_category = document_category
        existing_doc.academic_year = academic_year
        existing_doc.version = version
        existing_doc.status = "active"
        existing_doc.processing_status = "uploaded"
        existing_doc.file_size_bytes = file_size
        existing_doc.last_processed_page = 0
        existing_doc.retry_count = 0
        existing_doc.error_message = None
        db.commit()
        db.refresh(existing_doc)
        return existing_doc, None, file_size

    doc = Document(
        id=doc_id,
        title=title,
        filename=raw_name,
        file_type=ext,
        storage_path=storage_destination,
        department_id=department_id or current_user.department_id,
        uploaded_by=current_user.id,
        document_category=document_category,
        academic_year=academic_year,
        version=version,
        status="active",
        processing_status="uploaded",
        checksum=checksum,
        file_size_bytes=file_size,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return doc, None, file_size


@router.post("/upload", response_model=DocumentResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    file: UploadFile = File(...),
    title: str = Form(...),
    department_id: Optional[str] = Form(None),
    document_category: str = Form("academic_regulations"),
    academic_year: str = Form("2025-2026"),
    version: str = Form("1.0"),
    current_user: Profile = Depends(require_faculty),
    db: Session = Depends(get_db),
):
    doc, error_msg, _ = _stage_uploaded_file(
        file=file,
        title=title,
        department_id=department_id,
        document_category=document_category,
        academic_year=academic_year,
        version=version,
        current_user=current_user,
        db=db,
    )
    if error_msg:
        status_code = status.HTTP_409_CONFLICT if "Duplicate" in error_msg else status.HTTP_400_BAD_REQUEST
        raise HTTPException(status_code=status_code, detail=error_msg)

    try:
        doc = IngestionService.process_document(db, doc.id)
    except Exception as e:
        db.rollback()
        failed_doc = db.query(Document).filter(Document.id == doc.id).first()
        detail = failed_doc.error_message if failed_doc and failed_doc.error_message else str(e)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Document indexing failed: {detail}",
        )

    return doc


@router.post("/bulk-upload", response_model=BulkUploadResponse, status_code=status.HTTP_202_ACCEPTED)
def bulk_upload_documents(
    background_tasks: BackgroundTasks,
    files: List[UploadFile] = File(...),
    metadata_json: Optional[str] = Form(None),
    default_category: str = Form("academic_regulations"),
    default_academic_year: str = Form("2025-2026"),
    default_version: str = Form("1.0"),
    department_id: Optional[str] = Form(None),
    current_user: Profile = Depends(require_faculty),
    db: Session = Depends(get_db),
):
    if not files:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="At least one file is required.")
    if len(files) > MAX_BULK_FILES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Maximum {MAX_BULK_FILES} files allowed per batch upload.",
        )

    parsed_meta: List[Dict[str, Any]] = []
    if metadata_json:
        try:
            loaded = json.loads(metadata_json)
            if isinstance(loaded, list):
                parsed_meta = [item if isinstance(item, dict) else {} for item in loaded]
        except json.JSONDecodeError:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid metadata_json format.")

    results: List[BulkUploadItemResult] = []
    seen_checksums: Set[str] = set()
    accepted_count = 0
    rejected_count = 0

    for idx, upload_file in enumerate(files):
        raw_name = os.path.basename(upload_file.filename or f"document_{idx + 1}")
        default_title = os.path.splitext(raw_name)[0].replace("_", " ").replace("-", " ").strip() or raw_name
        meta = parsed_meta[idx] if idx < len(parsed_meta) else {}

        item_title = (meta.get("title") or "").strip() or default_title
        item_category = (meta.get("document_category") or "").strip() or default_category
        item_year = (meta.get("academic_year") or "").strip() or default_academic_year
        item_version = (meta.get("version") or "").strip() or default_version

        try:
            doc, error_msg, file_size = _stage_uploaded_file(
                file=upload_file,
                title=item_title,
                department_id=department_id,
                document_category=item_category,
                academic_year=item_year,
                version=item_version,
                current_user=current_user,
                db=db,
                batch_checksums=seen_checksums,
            )
            if error_msg:
                rejected_count += 1
                is_dup = "Duplicate" in error_msg
                results.append(
                    BulkUploadItemResult(
                        filename=raw_name,
                        title=item_title,
                        document_id=str(doc.id) if doc else None,
                        status="duplicate" if is_dup else "failed",
                        stage="failed",
                        processing_status=doc.processing_status if doc else "failed",
                        file_size_bytes=file_size,
                        error=error_msg,
                    )
                )
                continue

            accepted_count += 1
            background_tasks.add_task(_process_in_background, str(doc.id), db if settings.ENVIRONMENT == "test" else None)
            results.append(
                BulkUploadItemResult(
                    filename=raw_name,
                    title=doc.title,
                    document_id=str(doc.id),
                    status="queued",
                    stage="pending",
                    processing_status=doc.processing_status,
                    file_size_bytes=file_size,
                )
            )
        except Exception as e:
            db.rollback()
            rejected_count += 1
            results.append(
                BulkUploadItemResult(
                    filename=raw_name,
                    title=item_title,
                    status="failed",
                    stage="failed",
                    processing_status="failed",
                    error=str(e),
                )
            )

    return BulkUploadResponse(
        total_submitted=len(files),
        accepted_count=accepted_count,
        rejected_count=rejected_count,
        items=results,
    )


@router.post("/bulk/status", response_model=List[DocumentStatusItem])
def get_bulk_document_status(payload: BulkStatusRequest, db: Session = Depends(get_db)):
    if not payload.document_ids:
        return []
    docs = db.query(Document).filter(Document.id.in_(payload.document_ids)).all()
    by_id = {str(d.id): d for d in docs}
    return [_to_status_item(by_id[doc_id]) for doc_id in payload.document_ids if doc_id in by_id]


@router.post("/bulk/retry", response_model=BulkUploadResponse, status_code=status.HTTP_202_ACCEPTED)
def bulk_retry_documents(
    payload: BulkRetryRequest,
    background_tasks: BackgroundTasks,
    current_user: Profile = Depends(require_faculty),
    db: Session = Depends(get_db),
):
    if not payload.document_ids:
        return BulkUploadResponse(total_submitted=0, accepted_count=0, rejected_count=0, items=[])

    docs = db.query(Document).filter(Document.id.in_(payload.document_ids)).all()
    by_id = {str(d.id): d for d in docs}
    items: List[BulkUploadItemResult] = []
    accepted = 0
    rejected = 0

    for doc_id in payload.document_ids:
        doc = by_id.get(doc_id)
        if not doc:
            rejected += 1
            items.append(
                BulkUploadItemResult(
                    filename="unknown",
                    title="Unknown Document",
                    document_id=doc_id,
                    status="failed",
                    stage="failed",
                    error="Document not found",
                )
            )
            continue

        if doc.processing_status == "indexed" and (doc.chunk_count or 0) > 0:
            accepted += 1
            items.append(
                BulkUploadItemResult(
                    filename=doc.filename,
                    title=doc.title,
                    document_id=str(doc.id),
                    status="queued",
                    stage="completed",
                    processing_status=doc.processing_status,
                    file_size_bytes=doc.file_size_bytes or 0,
                )
            )
            continue

        doc.processing_status = "uploaded"
        doc.retry_count = 0
        doc.error_message = None
        db.commit()
        db.refresh(doc)
        accepted += 1
        background_tasks.add_task(_process_in_background, str(doc.id), db if settings.ENVIRONMENT == "test" else None)
        items.append(
            BulkUploadItemResult(
                filename=doc.filename,
                title=doc.title,
                document_id=str(doc.id),
                status="queued",
                stage="pending",
                processing_status=doc.processing_status,
                file_size_bytes=doc.file_size_bytes or 0,
            )
        )

    return BulkUploadResponse(
        total_submitted=len(payload.document_ids),
        accepted_count=accepted,
        rejected_count=rejected,
        items=items,
    )


@router.post("/{document_id}/retry", response_model=DocumentStatusItem, status_code=status.HTTP_202_ACCEPTED)
def retry_document_ingestion(
    document_id: str,
    background_tasks: BackgroundTasks,
    current_user: Profile = Depends(require_faculty),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    if doc.processing_status == "indexed" and (doc.chunk_count or 0) > 0:
        return _to_status_item(doc)

    doc.processing_status = "uploaded"
    doc.error_message = None
    db.commit()
    db.refresh(doc)
    background_tasks.add_task(_process_in_background, str(doc.id), db if settings.ENVIRONMENT == "test" else None)
    return _to_status_item(doc)


@router.get("", response_model=List[DocumentResponse])
def list_documents(
    department_id: Optional[str] = None,
    document_category: Optional[str] = None,
    academic_year: Optional[str] = None,
    status_filter: Optional[str] = None,
    db: Session = Depends(get_db),
):
    query = db.query(Document)
    if department_id:
        query = query.filter(Document.department_id == department_id)
    if document_category:
        query = query.filter(Document.document_category == document_category)
    if academic_year:
        query = query.filter(Document.academic_year == academic_year)
    if status_filter:
        query = query.filter(Document.status == status_filter)

    return query.order_by(Document.created_at.desc()).all()


@router.get("/{document_id}", response_model=DocumentResponse)
def get_document(document_id: str, db: Session = Depends(get_db)):
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    return doc


@router.get("/{document_id}/chunks", response_model=List[DocumentChunkResponse])
def get_document_chunks(
    document_id: str,
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    chunks = (
        db.query(DocumentChunk)
        .filter(DocumentChunk.document_id == document_id)
        .order_by(DocumentChunk.chunk_index.asc())
        .all()
    )
    return chunks


@router.get("/{document_id}/status", response_model=DocumentStatusItem)
def get_document_status(document_id: str, db: Session = Depends(get_db)):
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    return _to_status_item(doc)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: str,
    current_user: Profile = Depends(require_dept_admin),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    storage_path = doc.storage_path
    db.delete(doc)
    db.commit()
    StorageService.delete_file(storage_path)
    return None
