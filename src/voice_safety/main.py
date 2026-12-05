from collections import defaultdict, deque
from contextlib import asynccontextmanager
import time

import anyio
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from voice_safety.api.routes import api_router
from voice_safety.bootstrap import init_database
from voice_safety.core.config import get_settings
from voice_safety.core.logging import configure_logging


class RateLimitMiddleware:
    """Lightweight pure-ASGI rate limiter that avoids BaseHTTPMiddleware stream buffering."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app
        self.request_buckets: dict[str, deque[float]] = defaultdict(deque)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            path = scope.get("path", "")
            limit = get_settings().request_limit_per_minute
            if limit > 0 and path not in {"/health", "/api/v1/health"}:
                client = scope.get("client")
                client_id = client[0] if client else "unknown"
                now = time.monotonic()
                bucket = self.request_buckets[client_id]
                while bucket and now - bucket[0] > 60.0:
                    bucket.popleft()
                if len(bucket) >= limit:
                    resp = JSONResponse(status_code=429, content={"detail": "rate limit exceeded"})
                    await resp(scope, receive, send)
                    return
                bucket.append(now)
        await self.app(scope, receive, send)


@asynccontextmanager
async def lifespan(_: FastAPI):
    configure_logging()
    init_database()
    # Cap AnyIO sync worker threads below PostgreSQL QueuePool capacity (40) so generator cleanup never deadlocks.
    anyio.to_thread.current_default_thread_limiter().total_tokens = 32
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="Yubi Voice Agent Safety & Invariant Verification",
        version="0.1.0",
        lifespan=lifespan,
        description="Post-call auditing platform for autonomous voice agents. Auditing does not block speech in this version.",
    )
    app.add_middleware(RateLimitMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(Exception)
    async def sanitized_exception_handler(_: Request, __: Exception):
        return JSONResponse(status_code=500, content={"detail": "internal server error"})

    app.include_router(api_router)
    return app


app = create_app()
