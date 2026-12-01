import uuid
from typing import Optional, List, Dict, Any
from datetime import datetime, date
from pydantic import BaseModel, ConfigDict, Field, field_validator

class DocumentBase(BaseModel):
    title: str
    department_id: Optional[str] = None
    document_category: str = "academic_regulations"
    academic_year: str = "2025-2026"
    version: str = "1.0"
    effective_date: Optional[date] = None

    @field_validator("*", mode="before")
    @classmethod
    def convert_uuid(cls, v: Any) -> Any:
        if isinstance(v, uuid.UUID):
            return str(v)
        return v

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

    @field_validator("*", mode="before")
    @classmethod
    def convert_uuid(cls, v: Any) -> Any:
        if isinstance(v, uuid.UUID):
            return str(v)
        return v

class DocumentChunkResponse(BaseModel):
    id: str
    document_id: str
    chunk_index: int
    page_number: int
    section_title: Optional[str] = None
    content: str
    metadata: Dict[str, Any] = Field(default_factory=dict, validation_alias="metadata_json")
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    @field_validator("*", mode="before")
    @classmethod
    def convert_uuid(cls, v: Any) -> Any:
        if isinstance(v, uuid.UUID):
            return str(v)
        return v


class BulkUploadItemResult(BaseModel):
    filename: str
    title: str
    document_id: Optional[str] = None
    status: str  # queued, duplicate, failed
    stage: str   # pending, processing, completed, failed
    processing_status: Optional[str] = None
    file_size_bytes: int = 0
    error: Optional[str] = None


class BulkUploadResponse(BaseModel):
    total_submitted: int
    accepted_count: int
    rejected_count: int
    items: List[BulkUploadItemResult]


class BulkStatusRequest(BaseModel):
    document_ids: List[str]


class DocumentStatusItem(BaseModel):
    id: str
    title: str
    filename: str
    processing_status: str
    stage: str  # pending, processing, completed, failed
    detail_stage: Optional[str] = None  # text_extraction, ocr, chunking, embedding_generation, vector_insertion, completed, failed
    chunk_count: int = 0
    page_count: int = 0
    file_size_bytes: int = 0
    error_message: Optional[str] = None

    @field_validator("*", mode="before")
    @classmethod
    def convert_uuid(cls, v: Any) -> Any:
        if isinstance(v, uuid.UUID):
            return str(v)
        return v


class BulkRetryRequest(BaseModel):
    document_ids: List[str]
