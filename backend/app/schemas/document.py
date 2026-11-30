from typing import Optional, List, Dict, Any
from datetime import datetime, date
from pydantic import BaseModel, ConfigDict

class DocumentBase(BaseModel):
    title: str
    department_id: Optional[str] = None
    document_category: str = "academic_regulations"
    academic_year: str = "2025-2026"
    version: str = "1.0"
    effective_date: Optional[date] = None

class DocumentResponse(DocumentBase):
    id: str
    filename: str
    file_type: str
    storage_path: str
    uploaded_by: Optional[str] = None
    status: str
    processing_status: str
    checksum: str
    file_size_bytes: int
    chunk_count: int
    page_count: int
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)

class DocumentChunkResponse(BaseModel):
    id: str
    document_id: str
    chunk_index: int
    page_number: int
    section_title: Optional[str] = None
    content: str
    metadata: Dict[str, Any] = {}
    model_config = ConfigDict(from_attributes=True)
