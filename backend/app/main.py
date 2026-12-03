from contextlib import asynccontextmanager
import threading
from fastapi import FastAPI, Request, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.logging import setup_logging, logger
from app.core.errors import CampusMindException
from app.core.rate_limit import RateLimitMiddleware
from app.database.session import init_db, get_db
from app.ingestion.queue import recover_pending_ingestions
from app.api.v1.router import api_router
from app.api.v1.endpoints.health import health_check

def _run_startup_tasks() -> None:
    try:
        init_db()
        logger.info("Database schemas verified.")
        recovered = recover_pending_ingestions()
        if recovered:
            logger.info(f"Recovered {recovered} interrupted ingestion job(s) on startup.")
    except Exception as e:
        logger.error(f"Database initialization deferred: {e}. Starting in resilient mode.")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: run DB verification and recovery asynchronously so uvicorn binds $PORT immediately
    setup_logging()
    logger.info(f"Starting {settings.PROJECT_NAME} v{settings.VERSION}")
    threading.Thread(target=_run_startup_tasks, name="cm-startup", daemon=True).start()
    yield
    # Shutdown
    logger.info(f"Shutting down {settings.PROJECT_NAME}")

app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description="Agentic College Knowledge Intelligence Platform powered by Hybrid RAG",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan
)

# Register rate limiter first so CORSMiddleware wraps it as the outermost middleware
app.add_middleware(RateLimitMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
    allow_headers=["*"],
)

# Custom exception handler
@app.exception_handler(CampusMindException)
async def campusmind_exception_handler(request: Request, exc: CampusMindException):
    return JSONResponse(
        status_code=exc.status_code,
        content={"success": False, "error": exc.detail}
    )

@app.exception_handler(Exception)
async def generic_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled exception at {request.url.path}: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"success": False, "error": "Internal server error occurred. Please try again later."}
    )

# Mount API Routers
app.include_router(api_router, prefix=settings.API_V1_STR)

@app.get("/health", tags=["System"])
def root_health_check(db: Session = Depends(get_db)):
    return health_check(db)

@app.get("/")
def root():
    return {
        "message": f"Welcome to {settings.PROJECT_NAME} API",
        "version": settings.VERSION,
        "docs": "/docs",
        "api_v1": settings.API_V1_STR
    }
