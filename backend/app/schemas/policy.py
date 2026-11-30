import uuid
from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, ConfigDict, field_validator

class PolicyCompareRequest(BaseModel):
    document_id_a: str
    document_id_b: str
    topic_focus: Optional[str] = None

class ConflictItem(BaseModel):
    id: str
    document_id_a: str
    document_id_b: str
    doc_a_title: Optional[str] = None
    doc_b_title: Optional[str] = None
    description: str
    conflict_type: str
    confidence: float
    review_status: str
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)

    @field_validator("*", mode="before")
    @classmethod
    def convert_uuid(cls, v: Any) -> Any:
        if isinstance(v, uuid.UUID):
            return str(v)
        return v

class PolicyCompareResponse(BaseModel):
    document_a_title: str
    document_b_title: str
    has_conflicts: bool
    summary: str
    differences: List[Dict[str, Any]]
    detected_conflicts: List[ConflictItem] = []

    @field_validator("*", mode="before")
    @classmethod
    def convert_uuid(cls, v: Any) -> Any:
        if isinstance(v, uuid.UUID):
            return str(v)
        return v
