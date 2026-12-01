import os
import shutil
import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException, status
from sqlalchemy.orm import Session
from app.core.config import settings
from app.database.session import get_db
from app.database.models import Document, DocumentChunk, Profile
from app.schemas.document import DocumentResponse, DocumentChunkResponse
from app.security.roles import get_current_user, require_faculty, require_dept_admin
from app.ingestion.service import IngestionService
from app.services.storage import StorageService

router = APIRouter()

ALLOWED_EXTENSIONS = {"pdf", "docx", "xlsx", "csv", "txt", "md"}

@router.post("/upload", response_model=DocumentResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    file: UploadFile = File(...),
    title: str = Form(...),
    department_id: Optional[str] = Form(None),
    document_category: str = Form("academic_regulations"),
    academic_year: str = Form("2025-2026"),
    version: str = Form("1.0"),
    current_user: Profile = Depends(require_faculty),
    db: Session = Depends(get_db)
):
    # Validate extension
    filename = file.filename or "unknown.pdf"
    ext = filename.split(".")[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type .{ext}. Allowed: {', '.join(ALLOWED_EXTENSIONS)}"
        )

    # Save to local storage vault
    os.makedirs(settings.STORAGE_DIR, exist_ok=True)
    doc_id = str(uuid.uuid4())
    stored_filename = f"{doc_id}_{filename}"
    file_path = os.path.join(settings.STORAGE_DIR, stored_filename)

    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    file_size = os.path.getsize(file_path)
    checksum = IngestionService.calculate_checksum(file_path)

    # Duplicate check: reject only if already successfully indexed; retry incomplete/failed uploads
    existing_doc = db.query(Document).filter(Document.checksum == checksum).first()
    if existing_doc and existing_doc.processing_status == "indexed" and (existing_doc.chunk_count or 0) > 0:
        os.remove(file_path)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Duplicate document detected: '{existing_doc.title}' already uploaded."
        )

    # Upload to Supabase Storage (mirrored with local caching)
    storage_destination = StorageService.upload_file(file_path, stored_filename)

    if existing_doc:
        existing_doc.title = title
        existing_doc.filename = filename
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
        existing_doc.error_message = None
        db.commit()
        db.refresh(existing_doc)
        doc = existing_doc
    else:
        doc = Document(
            id=doc_id,
            title=title,
            filename=filename,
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
            file_size_bytes=file_size
        )
        db.add(doc)
        db.commit()
        db.refresh(doc)

    # Process ingestion synchronously for immediate availability
    try:
        doc = IngestionService.process_document(db, doc.id)
    except Exception as e:
        db.rollback()
        failed_doc = db.query(Document).filter(Document.id == doc.id).first()
        detail = (failed_doc.error_message if failed_doc and failed_doc.error_message else str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Document indexing failed: {detail}"
        )

    return doc

@router.get("", response_model=List[DocumentResponse])
def list_documents(
    department_id: Optional[str] = None,
    document_category: Optional[str] = None,
    academic_year: Optional[str] = None,
    status_filter: Optional[str] = None,
    db: Session = Depends(get_db)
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
def get_document_chunks(document_id: str, db: Session = Depends(get_db)):
    chunks = db.query(DocumentChunk).filter(DocumentChunk.document_id == document_id).order_by(DocumentChunk.chunk_index.asc()).all()
    return chunks

@router.get("/{document_id}/status")
def get_document_status(document_id: str, db: Session = Depends(get_db)):
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    return {
        "id": doc.id,
        "title": doc.title,
        "processing_status": doc.processing_status,
        "chunk_count": doc.chunk_count,
        "page_count": doc.page_count,
        "error_message": doc.error_message
    }

@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: str,
    current_user: Profile = Depends(require_dept_admin),
    db: Session = Depends(get_db)
):
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    
    # Remove file from disk
    if os.path.exists(doc.storage_path):
        try:
            os.remove(doc.storage_path)
        except Exception:
            pass

    db.delete(doc)
    db.commit()
    return None
