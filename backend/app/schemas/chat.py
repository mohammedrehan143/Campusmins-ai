import uuid
from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, ConfigDict, field_validator

class CitationItem(BaseModel):
    document_id: str
    document_title: str
    filename: Optional[str] = None
    page_number: int
    section_title: Optional[str] = None
    relevance_score: float
    snippet: str
    academic_year: Optional[str] = None
    version: Optional[str] = None
    source_url: Optional[str] = None

    @field_validator("*", mode="before")
    @classmethod
    def convert_uuid(cls, v: Any) -> Any:
        if isinstance(v, uuid.UUID):
            return str(v)
        return v

class ChatRequest(BaseModel):
    conversation_id: Optional[str] = None
    message: str
    department_id: Optional[str] = None
    document_category: Optional[str] = None
    academic_year: Optional[str] = None

class ChatResponse(BaseModel):
    conversation_id: str
    message_id: str
    role: str = "assistant"
    answer: str
    answer_status: str = "grounded"  # 'grounded', 'unsupported', 'conflicting', 'clarification'
    citations: List[CitationItem] = []
    reasoning_steps: List[str] = []
    latency_ms: int = 0
    created_at: datetime = datetime.utcnow()

    @field_validator("*", mode="before")
    @classmethod
    def convert_uuid(cls, v: Any) -> Any:
        if isinstance(v, uuid.UUID):
            return str(v)
        return v

class MessageResponse(BaseModel):
    id: str
    conversation_id: str
    role: str
    content: str
    answer_status: str
    reasoning_steps: List[str] = []
    latency_ms: int = 0
    citations: List[CitationItem] = []
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)

    @field_validator("*", mode="before")
    @classmethod
    def convert_uuid(cls, v: Any) -> Any:
        if isinstance(v, uuid.UUID):
            return str(v)
        return v

class ConversationResponse(BaseModel):
    id: str
    title: str
    user_id: str
    created_at: datetime
    updated_at: datetime
    message_count: Optional[int] = 0
    model_config = ConfigDict(from_attributes=True)

    @field_validator("*", mode="before")
    @classmethod
    def convert_uuid(cls, v: Any) -> Any:
        if isinstance(v, uuid.UUID):
            return str(v)
        return v
