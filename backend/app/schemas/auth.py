import uuid
from typing import Optional, Any
from pydantic import BaseModel, EmailStr, ConfigDict, field_validator

class UserBase(BaseModel):
    email: EmailStr
    full_name: str
    role: str = "student"
    department_id: Optional[str] = None

    @field_validator("*", mode="before")
    @classmethod
    def convert_uuid(cls, v: Any) -> Any:
        if isinstance(v, uuid.UUID):
            return str(v)
        return v

class UserCreate(UserBase):
    password: str

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class UserResponse(UserBase):
    id: str
    avatar_url: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)

    @field_validator("*", mode="before")
    @classmethod
    def convert_uuid(cls, v: Any) -> Any:
        if isinstance(v, uuid.UUID):
            return str(v)
        return v

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse
