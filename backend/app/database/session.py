import os
from sqlalchemy import create_engine, event, inspect, text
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

connect_args = (
    {"check_same_thread": False}
    if is_sqlite
    else {"options": "-csearch_path=campusmind,public,extensions", "connect_timeout": 10}
)
engine_kwargs = {
    "connect_args": connect_args,
    "echo": False,
}
if not is_sqlite:
    engine_kwargs["pool_pre_ping"] = True

engine = create_engine(db_url, **engine_kwargs)

if not is_sqlite:
    @event.listens_for(engine, "connect")
    def on_connect(dbapi_connection, connection_record):
        try:
            with dbapi_connection.cursor() as cursor:
                cursor.execute("SET search_path TO campusmind, public, extensions;")
        except Exception as e:
            logger.warning(f"Failed to set search_path on connect: {e}")

    @event.listens_for(engine, "checkout")
    def on_checkout(dbapi_connection, connection_record, connection_proxy):
        try:
            with dbapi_connection.cursor() as cursor:
                cursor.execute("SET search_path TO campusmind, public, extensions;")
        except Exception as e:
            logger.warning(f"Failed to set search_path on checkout: {e}")

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def init_db():
    logger.info(f"Initializing database schema with connection: {'SQLite local engine' if is_sqlite else 'PostgreSQL engine'}")
    if is_sqlite:
        Base.metadata.create_all(bind=engine)
        try:
            cols = {c["name"] for c in inspect(engine).get_columns("profiles")}
            if "hashed_password" not in cols:
                with engine.begin() as conn:
                    conn.execute(text("ALTER TABLE profiles ADD COLUMN hashed_password TEXT"))
        except Exception as e:
            logger.warning(f"Profile credential column check skipped: {e}")
    else:
        # Schema migrations must be applied by the table owner; never run DDL/ALTER TABLE with the app role.
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        try:
            existing_tables = set(inspect(engine).get_table_names(schema="campusmind"))
            missing = [t for t in ("documents", "document_chunks", "knowledge_gaps") if t not in existing_tables]
            if missing:
                logger.error(
                    "Missing required table(s) in schema 'campusmind': %s. Apply pending migrations in supabase/migrations/.",
                    ", ".join(missing),
                )
        except Exception as e:
            logger.warning(f"PostgreSQL schema verification skipped: {e}")

def get_db():
    db: Session = SessionLocal()
    try:
        yield db
    finally:
        db.close()
