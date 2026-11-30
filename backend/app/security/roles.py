from typing import List, Optional
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.database.models import Profile
from app.security.jwt import decode_token

security = HTTPBearer(auto_error=False)

ROLE_HIERARCHY = {
    "student": 1,
    "faculty": 2,
    "department_admin": 3,
    "super_admin": 4
}

def get_current_user_optional(
    creds: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: Session = Depends(get_db)
) -> Optional[Profile]:
    if not creds:
        return None
    token = creds.credentials
    payload = decode_token(token)
    if not payload:
        return None
    
    user_id = payload.get("sub") or payload.get("id")
    if not user_id:
        return None
        
    user = db.query(Profile).filter(Profile.id == user_id).first()
    return user

def get_current_user(
    creds: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: Session = Depends(get_db)
) -> Profile:
    if not creds:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authorization credentials were not provided"
        )
    token = creds.credentials
    payload = decode_token(token)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token"
        )
    
    user_id = payload.get("sub") or payload.get("id")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token payload does not contain user identification"
        )
        
    user = db.query(Profile).filter(Profile.id == user_id).first()
    if not user:
        # If user is in Supabase Auth but not yet synced to Profile table, auto-provision
        email = payload.get("email", f"{user_id}@campusmind.edu")
        full_name = payload.get("user_metadata", {}).get("full_name") or email.split("@")[0].capitalize()
        user = Profile(
            id=user_id,
            email=email,
            full_name=full_name,
            role="student"
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        
    return user

def require_role(allowed_roles: List[str]):
    def role_checker(current_user: Profile = Depends(get_current_user)) -> Profile:
        if current_user.role not in allowed_roles and current_user.role != "super_admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Operation not permitted. Required roles: {', '.join(allowed_roles)}. Your role: {current_user.role}"
            )
        return current_user
    return role_checker

require_student = require_role(["student", "faculty", "department_admin", "super_admin"])
require_faculty = require_role(["faculty", "department_admin", "super_admin"])
require_dept_admin = require_role(["department_admin", "super_admin"])
require_super_admin = require_role(["super_admin"])
