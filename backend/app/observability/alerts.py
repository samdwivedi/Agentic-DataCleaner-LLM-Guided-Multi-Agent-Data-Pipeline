"""
Configurable Threshold Alerting Engine
──────────────────────────────────────
Evaluates meaningful operational alerts with deduplication (no spam on
identical active alerts) and auto-resolution when metrics return inside bounds:
1. Repeated API 5xx errors
2. High cleaning job failure rate
3. Abnormal pipeline stage latency
4. LLM provider error rate
5. High RAM / Low disk capacity pressure
6. Evaluation regression detected
7. Post-cleaning verification failure
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.api.routes.settings import DEFAULT_SETTINGS
from app.observability.metrics import compute_observability_snapshot
from app.persistence.models import (
    AlertIncident,
    EvaluationRun,
    PipelineMetricEvent,
    PlatformSettings,
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def load_alert_thresholds(db: Session) -> dict[str, float]:
    defaults = dict(DEFAULT_SETTINGS.get("alerts", {}))
    try:
        row = db.query(PlatformSettings).filter(PlatformSettings.id == "default").first()
        if (
            row
            and isinstance(row.config_json, dict)
            and isinstance(row.config_json.get("alerts"), dict)
        ):
            defaults.update({k: float(v) for k, v in row.config_json["alerts"].items()})
    except Exception:
        pass
    return defaults


def _sync_alert_condition(
    db: Session,
    *,
    alert_key: str,
    triggered: bool,
    severity: str,
    title: str,
    message: str,
    metric_value: float | None,
    threshold_value: float | None,
) -> None:
    existing_active = (
        db.query(AlertIncident)
        .filter(AlertIncident.alert_key == alert_key, AlertIncident.status == "active")
        .first()
    )
    if triggered:
        if existing_active:
            existing_active.metric_value = metric_value
            existing_active.threshold_value = threshold_value
            existing_active.message = message
            existing_active.severity = severity
            existing_active.updated_at = _utcnow()
        else:
            # Skip opening a new active alert if identical alert was acknowledged recently (30m cooldown)
            recent_ack = (
                db.query(AlertIncident)
                .filter(
                    AlertIncident.alert_key == alert_key,
                    AlertIncident.status == "acknowledged",
                    AlertIncident.acknowledged_at >= _utcnow() - timedelta(minutes=30),
                )
                .first()
            )
            if not recent_ack:
                db.add(
                    AlertIncident(
                        id=str(uuid.uuid4()),
                        alert_key=alert_key,
                        severity=severity,
                        title=title,
                        message=message,
                        metric_value=metric_value,
                        threshold_value=threshold_value,
                        status="active",
                    )
                )
    elif existing_active:
        existing_active.status = "resolved"
        existing_active.updated_at = _utcnow()


def evaluate_alerts(db: Session) -> list[dict[str, Any]]:
    """Run deterministic alert checks against real recent metrics and return active/recent incidents."""
    th = load_alert_thresholds(db)
    snap = compute_observability_snapshot(db, hours=24)

    api = snap["system"]["api"]
    pipe = snap["pipeline"]
    llm = snap["llm"]
    sys_info = snap["system"]

    # 1. API 5xx error rate
    _sync_alert_condition(
        db,
        alert_key="api_error_burst",
        triggered=(
            api["error_count_5xx"] >= 3 and api["error_rate_pct"] > th["max_api_error_rate_pct"]
        ),
        severity="critical",
        title="Elevated HTTP 5xx API Error Rate",
        message=f"API 5xx rate reached {api['error_rate_pct']}% ({api['error_count_5xx']} errors).",
        metric_value=float(api["error_rate_pct"]),
        threshold_value=float(th["max_api_error_rate_pct"]),
    )

    # 2. High job failure rate (when >= 3 traced jobs exist)
    _sync_alert_condition(
        db,
        alert_key="high_job_failure_rate",
        triggered=(
            pipe["total_traced_jobs"] >= 3
            and pipe["job_failure_rate_pct"] > th["max_job_failure_rate_pct"]
        ),
        severity="critical",
        title="High Cleaning Job Failure Rate",
        message=f"{pipe['jobs_failed']} of {pipe['total_traced_jobs']} recent jobs failed ({pipe['job_failure_rate_pct']}%).",
        metric_value=float(pipe["job_failure_rate_pct"]),
        threshold_value=float(th["max_job_failure_rate_pct"]),
    )

    # 3. Abnormal stage latency
    max_stage = max((s["max_ms"] for s in pipe["stage_breakdown"]), default=0.0)
    _sync_alert_condition(
        db,
        alert_key="abnormal_latency",
        triggered=(max_stage > th["max_stage_latency_ms"]),
        severity="warning",
        title="Abnormal Pipeline Stage Latency",
        message=f"Observed stage peak latency {max_stage:.0f} ms (limit {th['max_stage_latency_ms']:.0f} ms).",
        metric_value=float(max_stage),
        threshold_value=float(th["max_stage_latency_ms"]),
    )

    # 4. LLM provider failures
    _sync_alert_condition(
        db,
        alert_key="llm_provider_failure",
        triggered=(
            llm["total_invocations"] >= 2 and llm["error_rate_pct"] > th["max_llm_error_rate_pct"]
        ),
        severity="critical",
        title="LLM Provider Error Rate Exceeded",
        message=f"LLM failure rate at {llm['error_rate_pct']}% ({llm['error_count']} failed of {llm['total_invocations']}).",
        metric_value=float(llm["error_rate_pct"]),
        threshold_value=float(th["max_llm_error_rate_pct"]),
    )

    # 5. System memory / disk pressure
    mem_load = float(sys_info["memory_load_pct"])
    disk_free = float(sys_info["disk_free_gb"])
    res_triggered = mem_load > th["max_memory_load_pct"] or disk_free < th["min_disk_free_gb"]
    _sync_alert_condition(
        db,
        alert_key="resource_pressure",
        triggered=res_triggered,
        severity="warning",
        title="Host Memory or Disk Capacity Pressure",
        message=f"RAM load {mem_load}% (max {th['max_memory_load_pct']}%), free disk {disk_free} GB (min {th['min_disk_free_gb']} GB).",
        metric_value=mem_load,
        threshold_value=float(th["max_memory_load_pct"]),
    )

    # 6. Latest evaluation regression
    latest_eval = db.query(EvaluationRun).order_by(EvaluationRun.created_at.desc()).first()
    eval_reg = bool(
        latest_eval
        and (latest_eval.regression_detected or latest_eval.profiling_f1 < th["min_eval_f1"])
    )
    _sync_alert_condition(
        db,
        alert_key="evaluation_regression",
        triggered=eval_reg,
        severity="critical",
        title="AI / Pipeline Evaluation Regression",
        message=(
            "; ".join(latest_eval.regression_reasons or ["Evaluation below F1 threshold."])
            if latest_eval
            else "Evaluation threshold violated."
        ),
        metric_value=float(latest_eval.profiling_f1) if latest_eval else 0.0,
        threshold_value=float(th["min_eval_f1"]),
    )

    # 7. Recent post-cleaning verification failure
    verif_fail = (
        db.query(PipelineMetricEvent)
        .filter(
            PipelineMetricEvent.event_type == "verification_failed",
            PipelineMetricEvent.created_at >= _utcnow() - timedelta(hours=24),
        )
        .count()
    )
    _sync_alert_condition(
        db,
        alert_key="verification_failure",
        triggered=(verif_fail > 0),
        severity="warning",
        title="Post-Cleaning Verification Failure Detected",
        message=f"{verif_fail} cleaning job(s) failed post-execution quality verification in the last 24h.",
        metric_value=float(verif_fail),
        threshold_value=0.0,
    )

    db.commit()

    alerts = db.query(AlertIncident).order_by(AlertIncident.updated_at.desc()).limit(50).all()
    return [
        {
            "id": a.id,
            "alert_key": a.alert_key,
            "severity": a.severity,
            "title": a.title,
            "message": a.message,
            "metric_value": a.metric_value,
            "threshold_value": a.threshold_value,
            "status": a.status,
            "acknowledged_by": a.acknowledged_by,
            "acknowledged_at": a.acknowledged_at.isoformat() if a.acknowledged_at else None,
            "created_at": a.created_at.isoformat() if a.created_at else None,
            "updated_at": a.updated_at.isoformat() if a.updated_at else None,
        }
        for a in alerts
    ]
