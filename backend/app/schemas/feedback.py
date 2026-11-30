from typing import Optional
from pydantic import BaseModel, Field, ConfigDict

class FeedbackCreate(BaseModel):
    message_id: str
    rating: int = Field(ge=1, le=5)
    comment: Optional[str] = None

class FeedbackResponse(BaseModel):
    id: str
    message_id: str
    rating: int
    comment: Optional[str] = None
    created_at: str
    model_config = ConfigDict(from_attributes=True)
