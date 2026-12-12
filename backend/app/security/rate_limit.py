"""In-memory sliding-window rate limiter middleware for FastAPI."""

import time
from collections import defaultdict, deque

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.types import ASGIApp

from app.core.config import get_settings


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Enforce per-IP requests-per-minute limit."""

    def __init__(self, app: ASGIApp) -> None:
        super().__init__(app)
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        if request.url.path == "/health":
            return await call_next(request)

        limit = get_settings().rate_limit_per_minute
        client_ip = request.client.host if request.client else "unknown"
        now = time.time()
        window_start = now - 60.0

        bucket = self._buckets[client_ip]
        while bucket and bucket[0] < window_start:
            bucket.popleft()

        if len(bucket) >= limit:
            return JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded. Try again shortly."},
            )

        bucket.append(now)
        return await call_next(request)
