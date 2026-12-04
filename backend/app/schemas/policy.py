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

class PolicyCitation(BaseModel):
    document_id: str
    document_title: str
    filename: Optional[str] = None
    page_number: int = 1
    snippet: str = ""


class PolicyChangeItem(BaseModel):
    change_type: str  # "added" | "removed" | "modified"
    topic: str
    document_a_value: Optional[str] = None
    document_b_value: Optional[str] = None
    practical_impact: str
    doc_a_citation: Optional[PolicyCitation] = None
    doc_b_citation: Optional[PolicyCitation] = None


class PolicyCompareResponse(BaseModel):
    document_a_title: str
    document_b_title: str
    has_conflicts: bool
    summary: str
    differences: List[Dict[str, Any]]
    detected_conflicts: List[ConflictItem] = []
    document_a_meta: Dict[str, Any] = {}
    document_b_meta: Dict[str, Any] = {}
    newer_document: str = "undetermined"
    newer_document_reason: str = ""
    added_rules: List[PolicyChangeItem] = []
    removed_rules: List[PolicyChangeItem] = []
    modified_rules: List[PolicyChangeItem] = []
    citations_a: List[PolicyCitation] = []
    citations_b: List[PolicyCitation] = []

    @field_validator("*", mode="before")
    @classmethod
    def convert_uuid(cls, v: Any) -> Any:
        if isinstance(v, uuid.UUID):
            return str(v)
        return v
