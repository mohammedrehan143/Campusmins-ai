import os
import json
from typing import List, Optional, Union, Any
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, field_validator

DEFAULT_CORS_ORIGINS = [
    "https://campusmindbmsit.vercel.app",
    "https://campusmind.vercel.app",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

class Settings(BaseSettings):
    PROJECT_NAME: str = "CampusMind AI"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"
    ENVIRONMENT: str = Field(default="development")
    
    # Server configuration
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    CORS_ORIGINS: Any = DEFAULT_CORS_ORIGINS.copy()

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v: Union[str, List[str]]) -> List[str]:
        origins: List[str] = []
        if isinstance(v, str):
            raw_list = None
            if v.startswith("[") and v.endswith("]"):
                try:
                    parsed = json.loads(v)
                    if isinstance(parsed, list):
                        raw_list = [str(item) for item in parsed]
                except Exception:
                    raw_list = None
            if raw_list is None:
                raw_list = v.split(",")
            origins = [i.strip().rstrip("/") for i in raw_list if i.strip() and i.strip() != "*"]
        elif isinstance(v, (list, tuple)):
            origins = [str(i).strip().rstrip("/") for i in v if str(i).strip() and str(i).strip() != "*"]

        merged: List[str] = []
        for origin in [*DEFAULT_CORS_ORIGINS, *origins]:
            if origin not in merged:
                merged.append(origin)
        return merged

    @field_validator("PORT", mode="before")
    @classmethod
    def parse_port(cls, v: Union[int, str]) -> int:
        if isinstance(v, str):
            try:
                return int(v)
            except ValueError:
                return 8000
        return int(v)
    
    # Security
    JWT_SECRET: str = "super-secret-campusmind-jwt-key-2026-hackathon"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 days
    
    # Database (Supabase PostgreSQL / SQLite fallback for tests)
    DATABASE_URL: Optional[str] = None
    SUPABASE_URL: Optional[str] = None
    SUPABASE_ANON_KEY: Optional[str] = None
    SUPABASE_SERVICE_ROLE_KEY: Optional[str] = None
    
    # AI / LLM Engine
    GEMINI_API_KEY: Optional[str] = None
    GROQ_API_KEY: Optional[str] = None
    # Answer generation is Groq. Gemini is retained for stored/query embeddings.
    AI_PROVIDER: str = "groq"
    EMBEDDING_MODEL: str = "models/gemini-embedding-001"
    GEMINI_MODEL: str = "gemini-2.5-flash"
    GROQ_MODEL: str = "llama-3.3-70b-versatile"
    GROQ_VISION_MODEL: str = "qwen/qwen3.8-27b"
    GEMINI_OCR_MODEL: str = "gemini-2.5-flash"
    GROQ_TIMEOUT_SECONDS: float = 25.0
    GROQ_MAX_RETRIES: int = 5
    GROQ_MAX_CONCURRENT_REQUESTS: int = 1
    GROQ_MIN_REQUEST_INTERVAL: float = 2.0
    GROQ_INITIAL_BACKOFF: float = 5.0
    GROQ_MAX_BACKOFF: float = 60.0
    GROQ_LONG_COOLDOWN_THRESHOLD_SECONDS: float = 10.0
    GROQ_MAX_COMPLETION_TOKENS: int = 1200
    GROQ_CONTEXT_WINDOW_TOKENS: int = 131072
    GROQ_OCR_MAX_RETRIES: int = 5
    GROQ_OCR_BASE_DELAY_SECONDS: float = 5.0
    GROQ_OCR_MAX_DELAY_SECONDS: float = 60.0
    GROQ_OCR_TIMEOUT_SECONDS: float = 30.0
    OCR_RENDER_DPI: int = 150
    OCR_MAX_IMAGE_DIMENSION: int = 1280
    INGESTION_CONCURRENCY: int = 1
    INGESTION_EMBEDDING_BATCH_SIZE: int = 16
    INGESTION_MAX_JOB_RETRIES: int = 3
    INGESTION_STALL_TIMEOUT_SECONDS: float = 180.0
    INGESTION_DOCUMENT_TIMEOUT_SECONDS: float = 1800.0
    WORKER_POLL_INTERVAL_SECONDS: float = 2.0
    WORKER_JOB_LEASE_SECONDS: int = 300
    WORKER_MAX_RSS_MB: float = 450.0
    RAG_CONTEXT_BUDGET_TOKENS: int = 12000
    RAG_MAX_CONTEXT_CHUNKS: int = 18
    RAG_MIN_EVIDENCE_SCORE: float = 0.35
    RAG_MAX_SELECTED_EVIDENCE: int = 5
    RAG_DUPLICATE_SIMILARITY_THRESHOLD: float = 0.78
    
    # Reranking configuration
    RERANKER_PROVIDER: str = "local"  # 'local', 'bge', 'none'
    RERANKER_MODEL: str = "BAAI/bge-reranker-base"
    
    # Storage
    STORAGE_DIR: str = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data", "uploads")
    STORAGE_BUCKET_NAME: str = "college-documents"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore"
    )

settings = Settings()
