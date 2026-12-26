"""
Request, Job & W3C Trace Correlation Context + Privacy Redaction Helpers
"""

from __future__ import annotations

import contextvars
import uuid
from typing import Any

_REQUEST_ID: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "agentic_request_id", default=None
)
_TRACE_ID: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "agentic_trace_id", default=None
)
_SPAN_ID: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "agentic_span_id", default=None
)
_JOB_ID: contextvars.ContextVar[str | None] = contextvars.ContextVar("agentic_job_id", default=None)

_SENSITIVE_KEY_TOKENS = (
    "password",
    "passwd",
    "secret",
    "token",
    "cookie",
    "authorization",
    "api_key",
    "apikey",
    "credential",
    "smtp_pass",
    "preview_rows",
    "raw_rows",
    "rows",
)


def new_trace_id() -> str:
    return uuid.uuid4().hex  # 32-hex W3C Trace ID


def new_span_id() -> str:
    return uuid.uuid4().hex[:16]  # 16-hex W3C Span ID


def set_correlation(
    *,
    request_id: str | None = None,
    trace_id: str | None = None,
    span_id: str | None = None,
    job_id: str | None = None,
) -> dict[str, Any]:
    tokens: dict[str, Any] = {}
    if request_id is not None:
        tokens["request_id"] = _REQUEST_ID.set(request_id)
    if trace_id is not None:
        tokens["trace_id"] = _TRACE_ID.set(trace_id)
    if span_id is not None:
        tokens["span_id"] = _SPAN_ID.set(span_id)
    if job_id is not None:
        tokens["job_id"] = _JOB_ID.set(job_id)
    return tokens


def reset_correlation(tokens: dict[str, Any]) -> None:
    if "request_id" in tokens:
        _REQUEST_ID.reset(tokens["request_id"])
    if "trace_id" in tokens:
        _TRACE_ID.reset(tokens["trace_id"])
    if "span_id" in tokens:
        _SPAN_ID.reset(tokens["span_id"])
    if "job_id" in tokens:
        _JOB_ID.reset(tokens["job_id"])


def get_correlation() -> dict[str, str | None]:
    return {
        "request_id": _REQUEST_ID.get(),
        "trace_id": _TRACE_ID.get(),
        "span_id": _SPAN_ID.get(),
        "job_id": _JOB_ID.get(),
    }


def redact_sensitive(data: Any) -> Any:
    """Recursively strip/redact secrets, credentials, and raw dataset row lists from telemetry."""
    if isinstance(data, dict):
        clean: dict[str, Any] = {}
        for k, v in data.items():
            kl = str(k).lower()
            if any(tok in kl for tok in _SENSITIVE_KEY_TOKENS):
                clean[str(k)] = "[REDACTED]"
            else:
                clean[str(k)] = redact_sensitive(v)
        return clean
    if isinstance(data, list):
        return [redact_sensitive(x) for x in data[:50]]
    return data
