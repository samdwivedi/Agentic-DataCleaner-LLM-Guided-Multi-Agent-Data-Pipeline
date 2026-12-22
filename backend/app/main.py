import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv

# Load workspace .env automatically before reading config/env vars
load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=False)

import app.persistence.models  # Important: Register models before create_all
from app.api.routes import auth, datasets, research, settings
from app.auth.email_service import validate_smtp_config
from app.auth.provision_admin import provision_admin_from_env
from app.config.logging import setup_logging
from app.config.rate_limit import limiter
from app.persistence.database import Base, engine, ensure_schema_columns
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from starlette.middleware.base import BaseHTTPMiddleware

# ── Security: Request size limiter ────────────────────────────────────────────
MAX_REQUEST_BODY_BYTES = 55 * 1024 * 1024  # 55 MB (slightly above the 50 MB CSV limit)


class RequestSizeLimitMiddleware(BaseHTTPMiddleware):
    """Reject requests with bodies larger than MAX_REQUEST_BODY_BYTES."""

    async def dispatch(self, request: Request, call_next):
        content_length = request.headers.get("content-length")
        if content_length and int(content_length) > MAX_REQUEST_BODY_BYTES:
            return Response(
                content='{"detail":"Request body too large"}',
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
    logger.info("Database tables initialized.")

    yield
    logger.info("Shutting down AI Data Cleaning Agent API")


app = FastAPI(
    title="AgenticData API",
    version="2.0.0",
    description="Multi-agent system for automated data profiling, strategy generation, and deterministic execution.",
    lifespan=lifespan,
)

# Register SlowAPI
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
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

app.include_router(auth.router)
app.include_router(datasets.router)
app.include_router(settings.router)
app.include_router(research.router)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger = logging.getLogger(__name__)
    logger.exception("Unhandled exception: %s", exc)
    return JSONResponse(status_code=500, content={"detail": "Internal Server Error"})


@app.get("/health", summary="Health check endpoint")
@limiter.exempt
async def health(request: Request):
    return {"status": "healthy"}
