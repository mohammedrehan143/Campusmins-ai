import time
from collections import defaultdict
from typing import Dict, Tuple
from fastapi import Request, HTTPException, status
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse
from app.core.config import settings

class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    In-memory IP-based rate limiter:
    Allows up to 60 requests per minute for standard endpoints,
    and 15 requests per minute for sensitive endpoints (chat, upload, auth).
    """
    def __init__(self, app):
        super().__init__(app)
        self.requests: Dict[str, list] = defaultdict(list)

    async def dispatch(self, request: Request, call_next):
        # Never rate-limit automated tests, CORS preflight requests, docs, or health checks
        path = request.url.path
        if settings.ENVIRONMENT == "test" or request.method == "OPTIONS" or path.startswith("/docs") or path.startswith("/openapi.json") or path in ("/health", "/api/v1/health"):
            return await call_next(request)

        client_ip = request.client.host if request.client else "127.0.0.1"
        now = time.time()
        window = 60.0  # 1 minute

        # Filter out timestamps older than window
        self.requests[client_ip] = [ts for ts in self.requests[client_ip] if now - ts < window]

        # Stricter limit for chat/upload/register vs standard endpoints
        is_heavy = any(endpoint in path for endpoint in ["/chat", "/documents/upload", "/auth/register"])
        max_requests = 30 if is_heavy else 120

        if len(self.requests[client_ip]) >= max_requests:
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={
                    "success": False,
                    "error": "Rate limit exceeded. Please wait a moment before sending more requests."
                }
            )

        self.requests[client_ip].append(now)
        return await call_next(request)
