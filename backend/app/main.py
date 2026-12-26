import logging
import os
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv

# Load workspace .env automatically before reading config/env vars
load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=False)

from app.persistence import models as _models  # Register models before create_all
from app.api.routes import auth, datasets, observability, research, settings
from app.auth.email_service import validate_smtp_config
from app.auth.provision_admin import provision_admin_from_env
from app.config.logging import setup_logging
from app.config.rate_limit import limiter
from app.observability.context import new_trace_id, reset_correlation, set_correlation
from app.observability.metrics import record_http_request
from app.orchestration.strategy_selector import FORMAT_MAX_BYTES
from app.persistence.database import Base, engine, ensure_schema_columns
from app.persistence.storage import cleanup_expired_temp_files
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from starlette.middleware.base import BaseHTTPMiddleware

# ── Security: Request size limiter ────────────────────────────────────────────
MAX_REQUEST_BODY_BYTES = 16 * 1024 * 1024  # 16 MB for normal JSON/form API routes
MAX_UPLOAD_BODY_BYTES = (
    FORMAT_MAX_BYTES["csv"] + 16 * 1024 * 1024
)  # 1040 MB for streaming CSV upload


class RequestSizeLimitMiddleware(BaseHTTPMiddleware):
    """Reject requests with bodies exceeding route-appropriate safety limits."""

    async def dispatch(self, request: Request, call_next):
        content_length = request.headers.get("content-length")
        if content_length:
            try:
                length = int(content_length)
            except ValueError:
                return Response(
                    content='{"detail":"Invalid Content-Length header"}',
                    status_code=400,
                    media_type="application/json",
                )
            limit = (
                MAX_UPLOAD_BODY_BYTES
                if request.url.path.endswith("/pipeline/upload")
                else MAX_REQUEST_BODY_BYTES
            )
            if length > limit:
                return Response(
                    content='{"detail":"Request body exceeds maximum allowed upload capacity."}',
                    status_code=413,
                    media_type="application/json",
                )
        return await call_next(request)


# ── Security: Response headers ────────────────────────────────────────────────
class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Add security-related response headers to every response."""

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        return response


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    logger = logging.getLogger(__name__)

    logger.info("Initializing database tables...")
    Base.metadata.create_all(bind=engine)
    ensure_schema_columns(engine)
    provision_admin_from_env()
    validate_smtp_config()
    removed_tmp = cleanup_expired_temp_files()
    if removed_tmp:
        logger.info("Removed %d expired temporary upload staging files.", removed_tmp)
    logger.info("Database tables initialized.")

    yield
    logger.info("Shutting down AI Data Cleaning Agent API")


app = FastAPI(
    title="AgenticData API",
    version="2.0.0",
    description="Multi-agent system for automated data profiling, strategy generation, and deterministic execution.",
    lifespan=lifespan,
)


def _rate_limit_handler(request: Request, exc: Exception) -> Response:
    if isinstance(exc, RateLimitExceeded):
        return _rate_limit_exceeded_handler(request, exc)
    raise exc


# Register SlowAPI
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_handler)
app.add_middleware(SlowAPIMiddleware)

# ── CORS: Restrict to configured origins ──────────────────────────────────────
_cors_origins_raw = os.getenv("CORS_ORIGINS", "http://localhost:3000")
ALLOWED_ORIGINS = [o.strip() for o in _cors_origins_raw.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Content-Type", "Authorization", "X-CSRF-Token"],
)

app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(RequestSizeLimitMiddleware)


class ObservabilityMiddleware(BaseHTTPMiddleware):
    """Attach X-Request-ID & W3C trace_id correlation headers and record API latency/errors."""

    async def dispatch(self, request: Request, call_next):
        req_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:16]
        tp = request.headers.get("traceparent", "")
        trace_id = (
            tp.split("-")[1]
            if (tp.count("-") >= 3 and len(tp.split("-")[1]) == 32)
            else new_trace_id()
        )
        toks = set_correlation(request_id=req_id, trace_id=trace_id)
        t0 = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            response.headers["X-Request-ID"] = req_id
            response.headers["X-Trace-ID"] = trace_id
            return response
        finally:
            latency_ms = (time.perf_counter() - t0) * 1000.0
            record_http_request(request.method, request.url.path, status_code, latency_ms)
            reset_correlation(toks)


app.add_middleware(ObservabilityMiddleware)

app.include_router(auth.router)
app.include_router(datasets.router)
app.include_router(settings.router)
app.include_router(research.router)
app.include_router(observability.router)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger = logging.getLogger(__name__)
    logger.exception("Unhandled exception: %s", exc)
    return JSONResponse(status_code=500, content={"detail": "Internal Server Error"})


@app.get("/health", summary="Health check endpoint")
@limiter.exempt
async def health(request: Request):
    return {"status": "healthy"}
