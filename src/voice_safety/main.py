from collections import defaultdict, deque
from contextlib import asynccontextmanager
import time

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from voice_safety.api.routes import api_router
from voice_safety.bootstrap import init_database
from voice_safety.core.config import get_settings
from voice_safety.core.logging import configure_logging


@asynccontextmanager
async def lifespan(_: FastAPI):
    configure_logging()
    init_database()
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="Yubi Voice Agent Safety & Invariant Verification",
        version="0.1.0",
        lifespan=lifespan,
        description="Post-call auditing platform for autonomous voice agents. Auditing does not block speech in this version.",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    request_buckets: dict[str, deque[float]] = defaultdict(deque)

    @app.middleware("http")
    async def rate_limit_middleware(request: Request, call_next):
        path = request.url.path
        limit = get_settings().request_limit_per_minute
        if limit > 0 and path not in {"/health", "/api/v1/health"}:
            client_id = request.client.host if request.client else "unknown"
            now = time.monotonic()
            bucket = request_buckets[client_id]
            while bucket and now - bucket[0] > 60.0:
                bucket.popleft()
            if len(bucket) >= limit:
                return JSONResponse(status_code=429, content={"detail": "rate limit exceeded"})
            bucket.append(now)
        return await call_next(request)

    @app.exception_handler(Exception)
    async def sanitized_exception_handler(_: Request, __: Exception):
        return JSONResponse(status_code=500, content={"detail": "internal server error"})

    app.include_router(api_router)
    return app


app = create_app()
