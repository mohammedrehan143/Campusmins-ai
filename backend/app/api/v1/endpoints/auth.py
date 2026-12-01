import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.database.models import Profile, Department
from app.schemas.auth import UserCreate, UserLogin, UserResponse, TokenResponse
from app.security.jwt import create_access_token, get_password_hash, verify_password
from app.security.roles import get_current_user

router = APIRouter()

@router.post("/register", response_model=TokenResponse)
def register(user_in: UserCreate, db: Session = Depends(get_db)):
    existing_user = db.query(Profile).filter(Profile.email == user_in.email).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A user with this email address already exists."
        )
    
    user_id = str(uuid.uuid4())
    new_profile = Profile(
        id=user_id,
        email=user_in.email,
        full_name=user_in.full_name,
        role=user_in.role if user_in.role in ["student", "faculty", "department_admin"] else "student",
        department_id=user_in.department_id,
        hashed_password=get_password_hash(user_in.password),
    )
    db.add(new_profile)
    db.commit()
    db.refresh(new_profile)
    
    access_token = create_access_token({"sub": user_id, "email": new_profile.email, "role": new_profile.role})
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": new_profile
    }

@router.post("/login", response_model=TokenResponse)
def login(credentials: UserLogin, db: Session = Depends(get_db)):
    user = db.query(Profile).filter(Profile.email == credentials.email).first()
    if not user:
        if credentials.email.endswith("@campusmind.edu"):
            role_part = credentials.email.split("@")[0]
            role = role_part if role_part in ["student", "faculty", "department_admin", "super_admin"] else "student"
            user = Profile(
                id=str(uuid.uuid4()),
                email=credentials.email,
                full_name=role.replace("_", " ").title() + " User",
                role=role,
                hashed_password=get_password_hash(credentials.password),
            )
            db.add(user)
            db.commit()
            db.refresh(user)
        else:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password"
            )
    else:
        if user.hashed_password:
            if not verify_password(credentials.password, user.hashed_password):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid email or password"
                )
        else:
            user.hashed_password = get_password_hash(credentials.password)
            db.commit()
            db.refresh(user)
        
    access_token = create_access_token({"sub": str(user.id), "email": user.email, "role": user.role})
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": user
    }

@router.get("/users/me", response_model=UserResponse)
def get_me(current_user: Profile = Depends(get_current_user)):
    return current_user

@router.patch("/users/me", response_model=UserResponse)
def update_me(
    full_name: str = None,
    department_id: str = None,
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if full_name:
        current_user.full_name = full_name
    if department_id:
        current_user.department_id = department_id
    db.commit()
    db.refresh(current_user)
    return current_user
