"""
OpenTelemetry-Compatible Pipeline Distributed Tracer
────────────────────────────────────────────────────
Records W3C-formatted traces and spans (`pipeline_traces`, `pipeline_spans`)
across all 7 pipeline stages while forwarding spans through `opentelemetry.trace`
whenever an external OTel tracer provider is registered.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any

from opentelemetry import trace as otel_trace
from sqlalchemy.orm import Session

from app.observability.context import (
    get_correlation,
    new_span_id,
    new_trace_id,
    redact_sensitive,
    reset_correlation,
    set_correlation,
)
from app.persistence.models import PipelineSpan, PipelineTrace

logger = logging.getLogger(__name__)
_OTEL_TRACER = otel_trace.get_tracer("agenticdata.pipeline", "2.0.0")

PIPELINE_STAGES = (
    "file_ingestion",
    "data_profiling",
    "llm_reasoning",
    "policy_validation",
    "transformation_execution",
    "output_verification",
    "report_generation",
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _classify_exception(exc: Exception) -> str:
    msg = str(exc).lower()
    if "cancel" in msg:
        return "user_cancelled"
    if "timeout" in msg:
        return "timeout"
    if "ollama" in msg or "llm" in msg:
        return "llm_provider_error"
    if isinstance(exc, ValueError) or "violat" in msg or "validation" in msg:
        return "validation_error"
    if isinstance(exc, PermissionError):
        return "authorization_error"
    return "internal_error"


@contextmanager
def trace_pipeline_operation(
    db: Session,
    *,
    operation_name: str,
    session_id: str | None = None,
    owner_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> Iterator[str]:
    """Create a root PipelineTrace row (reusing active trace_id if present) and track duration/status."""
    corr = get_correlation()
    trace_id = corr.get("trace_id") or new_trace_id()
    toks = set_correlation(trace_id=trace_id, job_id=session_id)

    trace_row = db.query(PipelineTrace).filter(PipelineTrace.trace_id == trace_id).first()
    created_root = False
    if trace_row is None:
        trace_row = PipelineTrace(
            trace_id=trace_id,
            session_id=session_id,
            owner_id=owner_id,
            operation_name=operation_name,
            status="running",
            metadata_json=redact_sensitive(metadata or {}),
            started_at=_utcnow(),
        )
        db.add(trace_row)
        db.commit()
        created_root = True

    t0 = time.perf_counter()
    try:
        yield trace_id
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        if created_root:
            trace_row.status = "ok"
            trace_row.duration_ms = elapsed_ms
            trace_row.ended_at = _utcnow()
            db.commit()
    except Exception as exc:
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        err_cat = _classify_exception(exc)
        if created_root:
            trace_row.status = "cancelled" if err_cat == "user_cancelled" else "error"
            trace_row.error_category = err_cat
            trace_row.duration_ms = elapsed_ms
            trace_row.ended_at = _utcnow()
            db.commit()
        raise
    finally:
        reset_correlation(toks)


@contextmanager
def trace_pipeline_stage(
    db: Session | None,
    *,
    stage_name: str,
    session_id: str | None = None,
    trace_id: str | None = None,
    attributes: dict[str, Any] | None = None,
) -> Iterator[str]:
    """Instrument a pipeline stage with W3C span_id, OTel span, and durable SQL span row."""
    corr = get_correlation()
    active_trace_id = trace_id or corr.get("trace_id") or new_trace_id()
    parent_span = corr.get("span_id")
    span_id = new_span_id()
    toks = set_correlation(
        trace_id=active_trace_id, span_id=span_id, job_id=session_id or corr.get("job_id")
    )

    safe_attrs = redact_sensitive(attributes or {})
    span_row: PipelineSpan | None = None

    if db is not None:
        # Ensure parent PipelineTrace exists cleanly for FK integrity
        existing_trace = (
            db.query(PipelineTrace).filter(PipelineTrace.trace_id == active_trace_id).first()
        )
        if existing_trace is None:
            db.add(
                PipelineTrace(
                    trace_id=active_trace_id,
                    session_id=session_id,
                    operation_name=stage_name,
                    status="running",
                    started_at=_utcnow(),
                )
            )
            db.flush()

        span_row = PipelineSpan(
            span_id=span_id,
            trace_id=active_trace_id,
            parent_span_id=parent_span,
            session_id=session_id,
            stage_name=stage_name,
            status="running",
            attributes_json=safe_attrs,
            started_at=_utcnow(),
        )
        db.add(span_row)
        db.commit()

    t0 = time.perf_counter()
    with _OTEL_TRACER.start_as_current_span(stage_name) as otel_span:
        otel_span.set_attribute("agenticdata.trace_id", active_trace_id)
        if session_id:
            otel_span.set_attribute("agenticdata.session_id", session_id)
        try:
            yield span_id
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            if span_row is not None and db is not None:
                span_row.status = "ok"
                span_row.duration_ms = elapsed_ms
                span_row.ended_at = _utcnow()
                db.commit()
            logger.info(
                "Stage completed: %s (%.1f ms)",
                stage_name,
                elapsed_ms,
                extra={"event_name": f"stage.{stage_name}", "status": "ok", "job_id": session_id},
            )
        except Exception as exc:
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            err_cat = _classify_exception(exc)
            if span_row is not None and db is not None:
                span_row.status = "cancelled" if err_cat == "user_cancelled" else "error"
                span_row.error_category = err_cat
                span_row.error_message = str(exc)[:500]
                span_row.duration_ms = elapsed_ms
                span_row.ended_at = _utcnow()
                db.commit()
            logger.error(
                "Stage failed: %s (%s)",
                stage_name,
                err_cat,
                extra={
                    "event_name": f"stage.{stage_name}",
                    "status": "error",
                    "error_category": err_cat,
                    "job_id": session_id,
                },
            )
            raise
        finally:
            reset_correlation(toks)
