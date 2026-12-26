"""
System, API, Pipeline, LLM & Data Quality Metrics Collector
───────────────────────────────────────────────────────────
Captures real hardware telemetry (Windows GetSystemTimes / POSIX /proc/stat CPU%,
RAM & Disk from inspect_hardware), in-memory sliding-window HTTP API metrics
(RPS, latency p50/p95, 4xx/5xx error rate), LLM token/latency logs, and
database-backed pipeline & data quality metrics.
"""

from __future__ import annotations

import ctypes
import platform
import threading
import time
import uuid
from collections import deque
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.observability.context import get_correlation
from app.orchestration.strategy_selector import GIB, MIB, inspect_hardware
from app.persistence.models import (
    LlmInvocationLog,
    PipelineMetricEvent,
    PipelineSession,
    PipelineSpan,
    PipelineTrace,
)

# ── Rolling HTTP API Request Window (in-memory thread-safe) ──────────────────
_API_LOCK = threading.Lock()
_API_SAMPLES: deque[tuple[float, str, str, int, float]] = deque(maxlen=5000)

# ── CPU Sampling State ────────────────────────────────────────────────────────
_CPU_LOCK = threading.Lock()
_PREV_CPU_TIMES: tuple[int, int] | None = None
_LAST_CPU_PCT: float = 0.0


def _read_raw_cpu_counters() -> tuple[int, int] | None:
    """Return (idle_ticks, total_ticks) cleanly on Windows or Linux without external deps."""
    sys_name = platform.system().lower()
    if sys_name == "windows":
        try:

            class FILETIME(ctypes.Structure):
                _fields_ = [("dwLowDateTime", ctypes.c_ulong), ("dwHighDateTime", ctypes.c_ulong)]

            def _ft_int(ft: FILETIME) -> int:
                return (ft.dwHighDateTime << 32) | ft.dwLowDateTime

            idle_ft, kernel_ft, user_ft = FILETIME(), FILETIME(), FILETIME()
            if ctypes.windll.kernel32.GetSystemTimes(
                ctypes.byref(idle_ft), ctypes.byref(kernel_ft), ctypes.byref(user_ft)
            ):
                idle = _ft_int(idle_ft)
                # Windows GetSystemTimes kernel includes idle time
                total = _ft_int(kernel_ft) + _ft_int(user_ft)
                return idle, total
        except Exception:
            return None
    try:
        with open("/proc/stat", "r", encoding="utf-8") as fh:
            first = fh.readline().split()
        if first and first[0] == "cpu":
            nums = [int(x) for x in first[1:]]
            idle = nums[3] + (nums[4] if len(nums) > 4 else 0)
            total = sum(nums)
            return idle, total
    except Exception:
        pass
    return None


def sample_cpu_utilization_pct() -> float | None:
    """Measure CPU utilization (%) since last sample, returning None only if OS counters unavailable."""
    global _PREV_CPU_TIMES, _LAST_CPU_PCT
    with _CPU_LOCK:
        cur = _read_raw_cpu_counters()
        if cur is None:
            return None
        if _PREV_CPU_TIMES is None:
            _PREV_CPU_TIMES = cur
            time.sleep(0.05)
            cur = _read_raw_cpu_counters() or cur
        prev_idle, prev_total = _PREV_CPU_TIMES
        cur_idle, cur_total = cur
        _PREV_CPU_TIMES = cur
        delta_total = cur_total - prev_total
        delta_idle = cur_idle - prev_idle
        if delta_total > 0:
            pct = max(0.0, min(100.0, (1.0 - (delta_idle / delta_total)) * 100.0))
            _LAST_CPU_PCT = round(pct, 1)
        return _LAST_CPU_PCT


def record_http_request(method: str, path: str, status_code: int, latency_ms: float) -> None:
    # Skip high-frequency health polls so API error rate stays meaningful
    if path == "/health":
        return
    with _API_LOCK:
        _API_SAMPLES.append((time.time(), method, path, status_code, round(latency_ms, 2)))


def get_api_runtime_metrics(window_minutes: int = 60) -> dict[str, Any]:
    cutoff = time.time() - (window_minutes * 60)
    with _API_LOCK:
        items = [s for s in _API_SAMPLES if s[0] >= cutoff]

    total = len(items)
    if total == 0:
        return {
            "window_minutes": window_minutes,
            "total_requests": 0,
            "requests_per_min": 0.0,
            "error_count_5xx": 0,
            "error_count_4xx": 0,
            "error_rate_pct": 0.0,
            "latency_p50_ms": 0.0,
            "latency_p95_ms": 0.0,
            "recent_5xx": [],
        }

    latencies = sorted(x[4] for x in items)
    err_5xx = [x for x in items if x[3] >= 500]
    err_4xx = [x for x in items if 400 <= x[3] < 500]
    elapsed_mins = max(1.0, min(window_minutes, (time.time() - items[0][0]) / 60.0))

    p50_idx = min(total - 1, int(0.50 * total))
    p95_idx = min(total - 1, int(0.95 * total))

    return {
        "window_minutes": window_minutes,
        "total_requests": total,
        "requests_per_min": round(total / elapsed_mins, 2),
        "error_count_5xx": len(err_5xx),
        "error_count_4xx": len(err_4xx),
        "error_rate_pct": round((len(err_5xx) / total) * 100.0, 2),
        "latency_p50_ms": round(latencies[p50_idx], 2),
        "latency_p95_ms": round(latencies[p95_idx], 2),
        "recent_5xx": [
            {
                "timestamp": datetime.fromtimestamp(x[0], tz=timezone.utc).isoformat(),
                "method": x[1],
                "path": x[2],
                "status_code": x[3],
                "latency_ms": x[4],
            }
            for x in err_5xx[-10:]
        ],
    }


def record_llm_invocation(
    db: Session | None,
    *,
    component: str,
    provider: str,
    model_name: str,
    prompt_version: str | None,
    attempt: int,
    status: str,
    structured_valid: bool,
    latency_ms: float,
    prompt_tokens: int | None = None,
    completion_tokens: int | None = None,
    tokens_estimated: bool = False,
    error_category: str | None = None,
    session_id: str | None = None,
    trace_id: str | None = None,
) -> None:
    if db is None:
        return
    corr = get_correlation()
    row = LlmInvocationLog(
        id=str(uuid.uuid4()),
        trace_id=trace_id or corr.get("trace_id"),
        session_id=session_id or corr.get("job_id"),
        component=component,
        provider=provider,
        model_name=model_name,
        prompt_version=prompt_version,
        attempt=attempt,
        status=status,
        structured_valid=structured_valid,
        error_category=error_category,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        tokens_estimated=tokens_estimated,
        latency_ms=round(latency_ms, 2),
    )
    db.add(row)
    db.commit()


def record_pipeline_metric(
    db: Session | None,
    *,
    event_type: str,
    session_id: str | None = None,
    owner_id: str | None = None,
    trace_id: str | None = None,
    duration_ms: float | None = None,
    quality_before: float | None = None,
    quality_after: float | None = None,
    issues_detected: int | None = None,
    recs_proposed: int | None = None,
    recs_accepted: int | None = None,
    recs_rejected: int | None = None,
    metadata: dict[str, Any] | None = None,
) -> None:
    if db is None:
        return
    corr = get_correlation()
    db.add(
        PipelineMetricEvent(
            event_type=event_type,
            session_id=session_id,
            owner_id=owner_id,
            trace_id=trace_id or corr.get("trace_id"),
            duration_ms=duration_ms,
            quality_before=quality_before,
            quality_after=quality_after,
            issues_detected=issues_detected,
            recs_proposed=recs_proposed,
            recs_accepted=recs_accepted,
            recs_rejected=recs_rejected,
            metadata_json=metadata or {},
        )
    )
    db.commit()


def compute_observability_snapshot(db: Session, *, hours: int | None = None) -> dict[str, Any]:
    """Compute real System, API, Pipeline, LLM, Quality, Failure & Trace summaries."""
    hw = inspect_hardware()
    cpu_pct = sample_cpu_utilization_pct()
    api_metrics = get_api_runtime_metrics(window_minutes=60 if not hours else min(hours * 60, 1440))

    cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)) if hours else None

    metric_q = db.query(PipelineMetricEvent)
    llm_q = db.query(LlmInvocationLog)
    trace_q = db.query(PipelineTrace)
    span_q = db.query(PipelineSpan)
    sess_q = db.query(PipelineSession)

    if cutoff is not None:
        metric_q = metric_q.filter(PipelineMetricEvent.created_at >= cutoff)
        llm_q = llm_q.filter(LlmInvocationLog.created_at >= cutoff)
        trace_q = trace_q.filter(PipelineTrace.started_at >= cutoff)
        span_q = span_q.filter(PipelineSpan.started_at >= cutoff)
        sess_q = sess_q.filter(PipelineSession.created_at >= cutoff)

    metrics_rows = metric_q.all()
    llm_rows = llm_q.all()
    trace_rows = trace_q.order_by(PipelineTrace.started_at.desc()).all()
    span_rows = span_q.all()
    sessions = sess_q.all()

    uploads_ok = sum(1 for r in metrics_rows if r.event_type == "upload_success")
    uploads_fail = sum(1 for r in metrics_rows if r.event_type == "upload_failure")
    total_uploads = uploads_ok + uploads_fail

    jobs_ok = sum(1 for r in trace_rows if r.status == "ok")
    jobs_err = sum(1 for r in trace_rows if r.status == "error")
    jobs_cancelled = sum(1 for r in trace_rows if r.status == "cancelled")
    total_jobs = len(trace_rows)
    job_durations = [float(r.duration_ms) for r in trace_rows if r.duration_ms is not None]

    # LLM breakdown
    llm_total = len(llm_rows)
    llm_ok = sum(1 for r in llm_rows if r.status == "success")
    llm_err = sum(1 for r in llm_rows if r.status in ("error", "timeout"))
    llm_schema_fail = sum(1 for r in llm_rows if not r.structured_valid)
    llm_retries = sum(1 for r in llm_rows if (r.attempt or 1) > 1)
    llm_latencies = [float(r.latency_ms) for r in llm_rows if r.latency_ms is not None]
    prompt_tokens_measured = sum(
        int(r.prompt_tokens or 0) for r in llm_rows if not r.tokens_estimated
    )
    completion_tokens_measured = sum(
        int(r.completion_tokens or 0) for r in llm_rows if not r.tokens_estimated
    )
    tokens_estimated_calls = sum(1 for r in llm_rows if r.tokens_estimated)

    models_used: dict[str, int] = {}
    for r in llm_rows:
        models_used[r.model_name] = models_used.get(r.model_name, 0) + 1

    # Data quality & recommendations metrics from real sessions + events
    issues_detected_total = sum(int(r.issues_detected or 0) for r in metrics_rows)
    recs_proposed_total = sum(int(r.recs_proposed or 0) for r in metrics_rows)
    recs_accepted_total = sum(int(r.recs_accepted or 0) for r in metrics_rows)
    recs_rejected_total = sum(int(r.recs_rejected or 0) for r in metrics_rows)
    q_befores: list[float] = []
    q_afters: list[float] = []
    trend_points: list[dict[str, Any]] = []
    for s in sorted(sessions, key=lambda x: x.created_at or datetime.now(timezone.utc)):
        qr = s.quality_report or {}
        qb = qr.get("quality_score_before")
        qa = qr.get("quality_score_after")
        if isinstance(qb, (int, float)) and isinstance(qa, (int, float)):
            q_befores.append(float(qb))
            q_afters.append(float(qa))
            trend_points.append(
                {
                    "session_id": s.session_id[:8],
                    "filename": s.filename or "dataset",
                    "score_before": round(float(qb), 1),
                    "score_after": round(float(qa), 1),
                    "improvement": round(float(qa) - float(qb), 1),
                    "timestamp": s.updated_at.isoformat() if s.updated_at else None,
                }
            )

    # Stage latency averages
    stage_stats: dict[str, list[float]] = {}
    failure_categories: dict[str, int] = {}
    for sp in span_rows:
        if sp.duration_ms is not None:
            stage_stats.setdefault(sp.stage_name, []).append(float(sp.duration_ms))
        if sp.status == "error":
            cat = sp.error_category or "unknown_error"
            failure_categories[cat] = failure_categories.get(cat, 0) + 1
    for tr in trace_rows:
        if tr.status == "error" and tr.error_category:
            failure_categories[tr.error_category] = failure_categories.get(tr.error_category, 0) + 1

    stage_breakdown = [
        {
            "stage": stage,
            "count": len(durs),
            "avg_ms": round(sum(durs) / len(durs), 2),
            "max_ms": round(max(durs), 2),
        }
        for stage, durs in stage_stats.items()
    ]

    disk_used_pct = round(
        ((hw.disk_total_bytes - hw.disk_free_bytes) / max(hw.disk_total_bytes, 1)) * 100.0, 1
    )

    return {
        "system": {
            "cpu_utilization_pct": cpu_pct,
            "cpu_count": hw.cpu_count,
            "memory_total_mb": round(hw.total_ram_bytes / MIB, 1),
            "memory_available_mb": round(hw.available_ram_bytes / MIB, 1),
            "memory_load_pct": round(hw.memory_load_pct, 1),
            "disk_free_gb": round(hw.disk_free_bytes / GIB, 2),
            "disk_total_gb": round(hw.disk_total_bytes / GIB, 2),
            "disk_used_pct": disk_used_pct,
            "api": api_metrics,
            "measurement_note": "CPU, RAM, disk, and HTTP API timings are live OS/middleware measurements.",
        },
        "pipeline": {
            "total_sessions": len(sessions),
            "uploads_succeeded": uploads_ok,
            "uploads_failed": uploads_fail,
            "upload_success_rate_pct": round((uploads_ok / total_uploads) * 100.0, 1)
            if total_uploads
            else None,
            "total_traced_jobs": total_jobs,
            "jobs_succeeded": jobs_ok,
            "jobs_failed": jobs_err,
            "jobs_cancelled": jobs_cancelled,
            "job_success_rate_pct": round((jobs_ok / total_jobs) * 100.0, 1)
            if total_jobs
            else None,
            "job_failure_rate_pct": round((jobs_err / total_jobs) * 100.0, 1)
            if total_jobs
            else 0.0,
            "avg_job_duration_ms": round(sum(job_durations) / len(job_durations), 2)
            if job_durations
            else None,
            "stage_breakdown": stage_breakdown,
        },
        "llm": {
            "total_invocations": llm_total,
            "success_count": llm_ok,
            "error_count": llm_err,
            "error_rate_pct": round((llm_err / llm_total) * 100.0, 1) if llm_total else 0.0,
            "retry_count": llm_retries,
            "structured_validation_failures": llm_schema_fail,
            "avg_latency_ms": round(sum(llm_latencies) / len(llm_latencies), 2)
            if llm_latencies
            else None,
            "prompt_tokens_measured": prompt_tokens_measured,
            "completion_tokens_measured": completion_tokens_measured,
            "estimated_token_calls": tokens_estimated_calls,
            "models_used": models_used,
            "token_measurement_note": "Token counts recorded directly from provider API responses (tokens_estimated=False when measured by Ollama).",
        },
        "data_quality": {
            "detected_issues_total": issues_detected_total,
            "recommendations_proposed": recs_proposed_total,
            "recommendations_accepted": recs_accepted_total,
            "recommendations_rejected": recs_rejected_total,
            "acceptance_rate_pct": (
                round((recs_accepted_total / recs_proposed_total) * 100.0, 1)
                if recs_proposed_total
                else None
            ),
            "avg_quality_before": round(sum(q_befores) / len(q_befores), 1) if q_befores else None,
            "avg_quality_after": round(sum(q_afters) / len(q_afters), 1) if q_afters else None,
            "trends": trend_points[-20:],
            "quality_disclaimer": "Quality score measures internal completeness, uniqueness, schema rules, and outlier control; factual accuracy requires external ground truth.",
        },
        "failures": {
            "by_category": [
                {"category": k, "count": v}
                for k, v in sorted(failure_categories.items(), key=lambda kv: kv[1], reverse=True)
            ],
            "recent_failed_traces": [
                {
                    "trace_id": t.trace_id,
                    "session_id": t.session_id,
                    "operation": t.operation_name,
                    "error_category": t.error_category,
                    "duration_ms": t.duration_ms,
                    "started_at": t.started_at.isoformat() if t.started_at else None,
                }
                for t in trace_rows
                if t.status == "error"
            ][:15],
        },
    }
