from fastapi import APIRouter
from app.api.v1.endpoints import (
    health,
    auth,
    documents,
    chat,
    search,
    policies,
    feedback,
    admin,
    evaluation
)

api_router = APIRouter()

api_router.include_router(health.router, tags=["Health"])
api_router.include_router(auth.router, prefix="/auth", tags=["Authentication"])
api_router.include_router(documents.router, prefix="/documents", tags=["Documents"])
api_router.include_router(chat.router, prefix="/chat", tags=["Chat"])
api_router.include_router(search.router, prefix="/search", tags=["Search"])
api_router.include_router(policies.router, prefix="/policies", tags=["Policies"])
api_router.include_router(feedback.router, prefix="/feedback", tags=["Feedback"])
api_router.include_router(admin.router, prefix="/admin", tags=["Admin"])
api_router.include_router(evaluation.router, prefix="/evaluation", tags=["Evaluation"])
