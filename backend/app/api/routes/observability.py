"""
Admin AI Observability, Evaluation, Alerting & User-Scoped Audit Routes
───────────────────────────────────────────────────────────────────────
- Strict RBAC: ALL `/observability/admin/*` endpoints require `require_admin_user` (HTTP 403 for USER role).
- Strict Privacy: Never exposes raw private dataset rows or credentials.
- Ordinary users may inspect ONLY their own session audit chains via `/observability/my-jobs/{session_id}/audit`.
"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.routes.settings import DEFAULT_SETTINGS, _merge_settings
from app.auth.dependencies import (
    client_ip,
    record_audit_event,
    require_admin_user,
    require_verified_user,
)
from app.config.logging import STRUCTURED_LOG_FILE
from app.evaluation.framework import run_benchmark_suite
from app.observability.alerts import evaluate_alerts, load_alert_thresholds

logger = logging.getLogger(__name__)
from app.observability.audit import verify_audit_chain
from app.observability.context import redact_sensitive
from app.observability.metrics import compute_observability_snapshot
from app.persistence.database import get_db
from app.persistence.models import (
    AlertIncident,
    EvaluationRun,
    PipelineAuditRecord,
    PipelineSpan,
    PipelineTrace,
    PlatformSettings,
    SettingsHistory,
    UserAccount,
)
from app.persistence.repository import SessionRepository

router = APIRouter(prefix="/observability", tags=["observability"])


class RunEvalRequest(BaseModel):
    provider_mode: str = Field("deterministic_mock", pattern="^(deterministic_mock|ollama_live)$")
    model_name: str | None = None


class AlertThresholdUpdateRequest(BaseModel):
    max_api_error_rate_pct: float = Field(10.0, ge=0.0, le=100.0)
    max_job_failure_rate_pct: float = Field(25.0, ge=0.0, le=100.0)
    max_stage_latency_ms: float = Field(60000.0, ge=100.0)
    max_llm_error_rate_pct: float = Field(30.0, ge=0.0, le=100.0)
    max_memory_load_pct: float = Field(92.0, ge=10.0, le=100.0)
    min_disk_free_gb: float = Field(5.0, ge=0.5)
    min_eval_f1: float = Field(0.75, ge=0.0, le=1.0)


@router.get(
    "/admin/summary", summary="System, pipeline, LLM, quality, failure & alert summary (Admin only)"
)
def get_admin_observability_summary(
    hours: int | None = Query(24, ge=1, le=720),
    admin_user: UserAccount = Depends(require_admin_user),
    db: Session = Depends(get_db),
):
    alerts = evaluate_alerts(db)
    snapshot = compute_observability_snapshot(db, hours=hours)
    thresholds = load_alert_thresholds(db)
    chain_integrity = verify_audit_chain(db, limit=1000)
    latest_eval = db.query(EvaluationRun).order_by(EvaluationRun.created_at.desc()).first()

    return {
        "window_hours": hours,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        **snapshot,
        "alerts": alerts,
        "alert_thresholds": thresholds,
        "audit_chain": chain_integrity,
        "latest_evaluation": (
            {
                "run_id": latest_eval.run_id,
                "benchmark_version": latest_eval.benchmark_version,
                "prompt_version": latest_eval.prompt_version,
                "model_name": latest_eval.model_name,
                "provider_mode": latest_eval.provider_mode,
                "profiling_f1": latest_eval.profiling_f1,
                "llm_recommendation_f1": latest_eval.llm_recommendation_f1,
                "llm_json_compliance_rate": latest_eval.llm_json_compliance_rate,
                "llm_hallucination_rate": latest_eval.llm_hallucination_rate,
                "transform_pass_rate": latest_eval.transform_pass_rate,
                "regression_detected": latest_eval.regression_detected,
                "created_at": latest_eval.created_at.isoformat()
                if latest_eval.created_at
                else None,
            }
            if latest_eval
            else None
        ),
    }


@router.get("/admin/traces", summary="List distributed pipeline job traces (Admin only)")
def list_admin_traces(
    limit: int = Query(50, ge=1, le=200),
    status: str | None = Query(None),
    hours: int | None = Query(None, ge=1, le=720),
    admin_user: UserAccount = Depends(require_admin_user),
    db: Session = Depends(get_db),
):
    q = db.query(PipelineTrace)
    if status and status in ("running", "ok", "error", "cancelled"):
        q = q.filter(PipelineTrace.status == status)
    if hours is not None:
        cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
        q = q.filter(PipelineTrace.started_at >= cutoff)
    traces = q.order_by(PipelineTrace.started_at.desc()).limit(limit).all()

    return {
        "traces": [
            {
                "trace_id": t.trace_id,
                "session_id": t.session_id,
                "owner_id": t.owner_id,
                "operation_name": t.operation_name,
                "status": t.status,
                "error_category": t.error_category,
                "duration_ms": t.duration_ms,
                "metadata": redact_sensitive(t.metadata_json or {}),
                "started_at": t.started_at.isoformat() if t.started_at else None,
                "ended_at": t.ended_at.isoformat() if t.ended_at else None,
            }
            for t in traces
        ]
    }


@router.get(
    "/admin/traces/{trace_id}",
    summary="Inspect span waterfall & audit events for a single trace (Admin only)",
)
def get_admin_trace_detail(
    trace_id: str,
    admin_user: UserAccount = Depends(require_admin_user),
    db: Session = Depends(get_db),
):
    trace = db.query(PipelineTrace).filter(PipelineTrace.trace_id == trace_id).first()
    if not trace:
        raise HTTPException(status_code=404, detail="Trace not found.")
    spans = (
        db.query(PipelineSpan)
        .filter(PipelineSpan.trace_id == trace_id)
        .order_by(PipelineSpan.started_at.asc())
        .all()
    )
    audits = (
        db.query(PipelineAuditRecord)
        .filter(PipelineAuditRecord.trace_id == trace_id)
        .order_by(PipelineAuditRecord.seq.asc())
        .all()
    )
    return {
        "trace": {
            "trace_id": trace.trace_id,
            "session_id": trace.session_id,
            "operation_name": trace.operation_name,
            "status": trace.status,
            "error_category": trace.error_category,
            "duration_ms": trace.duration_ms,
            "metadata": redact_sensitive(trace.metadata_json or {}),
            "started_at": trace.started_at.isoformat() if trace.started_at else None,
            "ended_at": trace.ended_at.isoformat() if trace.ended_at else None,
        },
        "spans": [
            {
                "span_id": s.span_id,
                "parent_span_id": s.parent_span_id,
                "stage_name": s.stage_name,
                "status": s.status,
                "error_category": s.error_category,
                "error_message": s.error_message,
                "duration_ms": s.duration_ms,
                "attributes": redact_sensitive(s.attributes_json or {}),
                "started_at": s.started_at.isoformat() if s.started_at else None,
                "ended_at": s.ended_at.isoformat() if s.ended_at else None,
            }
            for s in spans
        ],
        "audit_events": [
            {
                "seq": a.seq,
                "event_name": a.event_name,
                "dataset_sha256": a.dataset_sha256,
                "summary": a.summary_json,
                "entry_hash": a.entry_hash,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in audits
        ],
    }


@router.get("/admin/evaluations", summary="List versioned evaluation benchmark runs (Admin only)")
def list_admin_evaluations(
    limit: int = Query(25, ge=1, le=100),
    admin_user: UserAccount = Depends(require_admin_user),
    db: Session = Depends(get_db),
):
    runs = db.query(EvaluationRun).order_by(EvaluationRun.created_at.desc()).limit(limit).all()
    return {
        "runs": [
            {
                "run_id": r.run_id,
                "benchmark_version": r.benchmark_version,
                "prompt_version": r.prompt_version,
                "model_name": r.model_name,
                "provider_mode": r.provider_mode,
                "profiling_precision": r.profiling_precision,
                "profiling_recall": r.profiling_recall,
                "profiling_f1": r.profiling_f1,
                "profiling_fpr": r.profiling_fpr,
                "llm_json_compliance_rate": r.llm_json_compliance_rate,
                "llm_hallucination_rate": r.llm_hallucination_rate,
                "llm_unsafe_suggestion_rate": r.llm_unsafe_suggestion_rate,
                "llm_recommendation_f1": r.llm_recommendation_f1,
                "llm_consistency_score": r.llm_consistency_score,
                "transform_pass_rate": r.transform_pass_rate,
                "quality_avg_improvement": r.quality_avg_improvement,
                "regression_detected": r.regression_detected,
                "regression_reasons": r.regression_reasons or [],
                "details": r.details_json,
                "triggered_by": r.triggered_by,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in runs
        ]
    }


@router.post("/admin/evaluations/run", summary="Execute automated evaluation suite (Admin only)")
def trigger_admin_evaluation(
    request: Request,
    body: RunEvalRequest,
    admin_user: UserAccount = Depends(require_admin_user),
    db: Session = Depends(get_db),
):
    result = run_benchmark_suite(
        db,
        provider_mode=body.provider_mode,
        model_name=body.model_name,
        triggered_by=admin_user.email,
    )
    evaluate_alerts(db)
    record_audit_event(
        db,
        action="ADMIN_EVALUATION_RUN",
        actor_id=admin_user.user_id,
        actor_email=admin_user.email,
        target=result["run_id"],
        status="success" if not result["regression_detected"] else "regression",
        ip_address=client_ip(request),
        metadata={
            "provider_mode": body.provider_mode,
            "profiling_f1": result["metrics"]["profiling_f1"],
        },
    )
    return result


@router.get(
    "/admin/audit-trail",
    summary="Inspect tamper-evident hash-chained pipeline audit trail (Admin only)",
)
def get_admin_audit_trail(
    session_id: str | None = Query(None),
    limit: int = Query(100, ge=1, le=500),
    admin_user: UserAccount = Depends(require_admin_user),
    db: Session = Depends(get_db),
):
    q = db.query(PipelineAuditRecord)
    if session_id:
        q = q.filter(PipelineAuditRecord.session_id == session_id)
    rows = q.order_by(PipelineAuditRecord.seq.desc()).limit(limit).all()
    verification = verify_audit_chain(db, limit=1000)
    return {
        "chain_verification": verification,
        "records": [
            {
                "seq": r.seq,
                "record_id": r.record_id,
                "session_id": r.session_id,
                "owner_id": r.owner_id,
                "actor_id": r.actor_id,
                "trace_id": r.trace_id,
                "event_name": r.event_name,
                "dataset_sha256": r.dataset_sha256,
                "summary": redact_sensitive(r.summary_json or {}),
                "prev_hash": r.prev_hash,
                "entry_hash": r.entry_hash,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
    }


@router.get("/admin/logs", summary="Inspect sanitized structured JSON logs tail (Admin only)")
def get_admin_structured_logs(
    limit: int = Query(100, ge=1, le=500),
    severity: str | None = Query(None),
    admin_user: UserAccount = Depends(require_admin_user),
):
    path = Path(STRUCTURED_LOG_FILE)
    if not path.exists():
        return {"logs": []}
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    parsed: list[dict[str, Any]] = []
    sev_upper = severity.upper() if severity else None
    for raw in reversed(lines[-2000:]):
        if not raw.strip():
            continue
        try:
            item = json.loads(raw)
        except Exception:
            logger.debug("Skipping malformed structured log entry.", exc_info=True)
            continue
        if sev_upper and str(item.get("severity", "")).upper() != sev_upper:
            continue
        parsed.append(redact_sensitive(item))
        if len(parsed) >= limit:
            break
    return {"logs": parsed}


@router.post(
    "/admin/alerts/{alert_id}/acknowledge",
    summary="Acknowledge an active operational alert (Admin only)",
)
def acknowledge_admin_alert(
    request: Request,
    alert_id: str,
    admin_user: UserAccount = Depends(require_admin_user),
    db: Session = Depends(get_db),
):
    alert = db.query(AlertIncident).filter(AlertIncident.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert incident not found.")
    now = datetime.now(timezone.utc)
    alert.status = "acknowledged"
    alert.acknowledged_by = admin_user.email
    alert.acknowledged_at = now
    alert.updated_at = now
    db.commit()
    record_audit_event(
        db,
        action="ADMIN_ACKNOWLEDGE_ALERT",
        actor_id=admin_user.user_id,
        actor_email=admin_user.email,
        target=alert.alert_key,
        status="success",
        ip_address=client_ip(request),
    )
    return {"acknowledged": True, "id": alert.id, "status": alert.status}


@router.put("/admin/alerts/thresholds", summary="Configure alerting thresholds (Admin only)")
def update_alert_thresholds(
    request: Request,
    body: AlertThresholdUpdateRequest,
    admin_user: UserAccount = Depends(require_admin_user),
    db: Session = Depends(get_db),
):
    row = db.query(PlatformSettings).filter(PlatformSettings.id == "default").first()
    current = row.config_json if (row and isinstance(row.config_json, dict)) else DEFAULT_SETTINGS
    merged = _merge_settings(current, {"alerts": body.model_dump()})
    if row is None:
        row = PlatformSettings(id="default", config_json=merged)
        db.add(row)
    else:
        row.config_json = merged
    db.add(
        SettingsHistory(
            section="alerts",
            summary="Updated observability alert thresholds",
            config_snapshot=merged,
        )
    )
    db.commit()
    record_audit_event(
        db,
        action="ADMIN_UPDATE_ALERT_THRESHOLDS",
        actor_id=admin_user.user_id,
        actor_email=admin_user.email,
        target="alerts",
        status="success",
        ip_address=client_ip(request),
    )
    alerts = evaluate_alerts(db)
    return {"thresholds": merged["alerts"], "alerts": alerts}


@router.get(
    "/my-jobs/{session_id}/audit", summary="Inspect hash-chained audit trail for user's own job"
)
def get_user_session_audit(
    session_id: str,
    current_user: UserAccount = Depends(require_verified_user),
    db: Session = Depends(get_db),
):
    repo = SessionRepository(db)
    try:
        repo.assert_session_owner(session_id, current_user.user_id)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    rows = (
        db.query(PipelineAuditRecord)
        .filter(PipelineAuditRecord.session_id == session_id)
        .order_by(PipelineAuditRecord.seq.asc())
        .all()
    )
    return {
        "session_id": session_id,
        "records": [
            {
                "seq": r.seq,
                "record_id": r.record_id,
                "event_name": r.event_name,
                "dataset_sha256": r.dataset_sha256,
                "summary": redact_sensitive(r.summary_json or {}),
                "entry_hash": r.entry_hash,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
    }
