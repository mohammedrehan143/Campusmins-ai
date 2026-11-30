import uuid
from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, ConfigDict, field_validator

class EvaluationRunCreate(BaseModel):
    dataset_name: str = "college_benchmark_100.json"
    pipeline_type: str = "hybrid_agentic"
    sample_size: Optional[int] = None

class EvaluationRunResponse(BaseModel):
    id: str
    dataset_name: str
    pipeline_type: str
    total_questions: int
    metrics: Dict[str, Any]
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)

    @field_validator("*", mode="before")
    @classmethod
    def convert_uuid(cls, v: Any) -> Any:
        if isinstance(v, uuid.UUID):
            return str(v)
        return v

class EvaluationResultDetail(BaseModel):
    id: str
    run_id: str
    question: str
    expected_answer: Optional[str]
    actual_answer: str
    is_correct: bool
    faithfulness_score: float
    citation_precision: float
    latency_ms: int
    citations: List[Dict[str, Any]] = []
    model_config = ConfigDict(from_attributes=True)

    @field_validator("*", mode="before")
    @classmethod
    def convert_uuid(cls, v: Any) -> Any:
        if isinstance(v, uuid.UUID):
            return str(v)
        return v
