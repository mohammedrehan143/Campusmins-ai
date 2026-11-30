import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from app.core.config import settings
from app.core.logging import logger
from app.database.models import Base

def get_database_url() -> str:
    if settings.DATABASE_URL:
        # Standardize postgres driver URL if needed
        db_url = settings.DATABASE_URL
        if db_url.startswith("postgres://"):
            db_url = db_url.replace("postgres://", "postgresql+psycopg2://", 1)
        elif db_url.startswith("postgresql://") and "+psycopg2" not in db_url and "+psycopg" not in db_url and "+asyncpg" not in db_url:
            db_url = db_url.replace("postgresql://", "postgresql+psycopg2://", 1)
        return db_url
    
    # Fallback for local development and unit tests without external DB
    local_data_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data")
    os.makedirs(local_data_dir, exist_ok=True)
    sqlite_path = os.path.join(local_data_dir, "campusmind.db")
    return f"sqlite:///{sqlite_path}"

db_url = get_database_url()
is_sqlite = db_url.startswith("sqlite")

connect_args = {"check_same_thread": False} if is_sqlite else {"options": "-csearch_path=campusmind,public"}
engine = create_engine(db_url, connect_args=connect_args, echo=False)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def init_db():
    logger.info(f"Initializing database schema with connection: {'SQLite local engine' if is_sqlite else 'PostgreSQL engine'}")
    Base.metadata.create_all(bind=engine)

def get_db():
    db: Session = SessionLocal()
    try:
        yield db
    finally:
        db.close()
