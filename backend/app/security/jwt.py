import uuid
from datetime import datetime, timedelta
from typing import Optional, Dict, Any
from jose import jwt, JWTError
from passlib.context import CryptContext
from app.core.config import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)

def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)

def create_access_token(data: Dict[str, Any], expires_delta: Optional[timedelta] = None) -> str:
    to_encode = {}
    for k, v in data.items():
        if isinstance(v, uuid.UUID):
            to_encode[k] = str(v)
        else:
            to_encode[k] = v
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, settings.JWT_SECRET, algorithm=settings.ALGORITHM)
    return encoded_jwt

def decode_token(token: str) -> Optional[Dict[str, Any]]:
    secrets_to_try = [settings.JWT_SECRET]
    if settings.SUPABASE_SERVICE_ROLE_KEY and settings.SUPABASE_SERVICE_ROLE_KEY not in secrets_to_try:
        secrets_to_try.append(settings.SUPABASE_SERVICE_ROLE_KEY)
    
    for secret in secrets_to_try:
        try:
            payload = jwt.decode(token, secret, algorithms=[settings.ALGORITHM])
            return payload
        except JWTError:
            continue
    return None
