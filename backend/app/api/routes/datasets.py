import asyncio
import io
import json
import logging
import os
import re
import threading
import time
import uuid
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
from app.auth.dependencies import client_ip, record_audit_event, require_verified_user
from app.celery_app import celery_app
from app.config.rate_limit import limiter
from app.observability import record_pipeline_audit, record_pipeline_metric, trace_pipeline_stage
from app.orchestration.ingestion import (
    MAX_UPLOAD_BYTES,
    IngestionCapacityError,
    IngestionValidationError,
)
from app.orchestration.large_dataset import JobCancelledError
from app.orchestration.pipeline import PipelineOrchestrator
from app.orchestration.strategy_selector import (
    FORMAT_MAX_BYTES,
    MIB,
    inspect_hardware,
    select_processing_strategy,
)
from app.persistence import database
from app.persistence.database import get_db
from app.persistence.models import UserAccount
from app.persistence.repository import SessionRepository
from app.persistence.storage import (
    DEFAULT_USER_STORAGE_QUOTA_BYTES,
    QuotaExceededError,
    create_temp_staging_path,
    enforce_user_quota,
    get_user_storage_usage,
    iter_sanitized_csv_chunks,
    sanitize_dataframe_for_export,
)
from app.tasks import (
    analyze_task,
    execute_strategy_task,
    generate_strategy_task,
    validate_quality_task,
    validate_strategy_task,
)
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/pipeline")

_LOCAL_TASKS: dict[str, dict[str, Any]] = {}
_CANCEL_EVENTS: dict[str, threading.Event] = {}
_ACTIVE_SESSION_TASKS: dict[tuple[str, str], str] = {}
_LOCAL_TASKS_LOCK = threading.Lock()


def _use_local_background_threads(force_async: bool = False) -> bool:
    if force_async:
        return True
    return os.getenv("MOCK_CELERY", "false").lower() == "true" and not os.getenv(
        "PYTEST_CURRENT_TEST"
    )


def _update_task_progress(
    task_id: str,
    stage: str,
    records_processed: int,
    total_records: int | None,
    message: str,
) -> None:
    now = time.monotonic()
    pct: float | None = None
    if total_records and total_records > 0:
        pct = min(99.0, round((records_processed / total_records) * 100.0, 1))
    with _LOCAL_TASKS_LOCK:
        entry = _LOCAL_TASKS.get(task_id)
        if not entry or entry.get("status") not in ("PENDING", "RUNNING"):
            return
        entry["status"] = "RUNNING"
        entry["stage"] = stage
        entry["records_processed"] = records_processed
        entry["total_records"] = total_records
        entry["progress_pct"] = pct
        entry["message"] = message
        entry["updated_at"] = datetime.now(timezone.utc).isoformat()
        entry["duration_seconds"] = round(now - float(entry.get("_start_mono", now)), 2)


def _submit_local_job(
    *,
    job_kind: str,
    session_id: str,
    owner_id: str,
    initial_stage: str,
    runner_fn: Callable[
        [SessionRepository, str, threading.Event, Callable[[str, int, int | None, str], None]], Any
    ],
    deduplicate: bool = False,
) -> str:
    dedup_key = (session_id, job_kind)
    with _LOCAL_TASKS_LOCK:
        if deduplicate:
            existing_tid = _ACTIVE_SESSION_TASKS.get(dedup_key)
            if existing_tid and _LOCAL_TASKS.get(existing_tid, {}).get("status") in (
                "PENDING",
                "RUNNING",
            ):
                return existing_tid

        task_id = f"local-{uuid.uuid4().hex}"
        cancel_ev = threading.Event()
        now_iso = datetime.now(timezone.utc).isoformat()
        now_mono = time.monotonic()
        _CANCEL_EVENTS[task_id] = cancel_ev
        _LOCAL_TASKS[task_id] = {
            "task_id": task_id,
            "job_kind": job_kind,
            "session_id": session_id,
            "owner_id": owner_id,
            "status": "PENDING",
            "stage": initial_stage,
            "records_processed": 0,
            "total_records": None,
            "progress_pct": None,
            "message": f"Queued {job_kind} job...",
            "started_at": now_iso,
            "updated_at": now_iso,
            "duration_seconds": 0.0,
            "_start_mono": now_mono,
        }
        _ACTIVE_SESSION_TASKS[dedup_key] = task_id

    def _worker() -> None:
        db = database.SessionLocal()
        repo = SessionRepository(db)

        def _cb(stage: str, processed: int, total: int | None, msg: str) -> None:
            _update_task_progress(task_id, stage, processed, total, msg)

        try:
            _update_task_progress(task_id, initial_stage, 0, None, f"Running {job_kind}...")
            result = runner_fn(repo, session_id, cancel_ev, _cb)
            end_mono = time.monotonic()
            with _LOCAL_TASKS_LOCK:
                entry = _LOCAL_TASKS.get(task_id, {})
                start_mono = float(entry.get("_start_mono", end_mono))
                entry.update(
                    {
                        "status": "CANCELLED" if cancel_ev.is_set() else "SUCCESS",
                        "stage": "cancelled" if cancel_ev.is_set() else "completed",
                        "progress_pct": 100.0
                        if not cancel_ev.is_set()
                        else entry.get("progress_pct"),
                        "message": "Cancelled by user."
                        if cancel_ev.is_set()
                        else "Completed successfully.",
                        "updated_at": datetime.now(timezone.utc).isoformat(),
                        "duration_seconds": round(end_mono - start_mono, 2),
                        "result": result,
                    }
                )
        except JobCancelledError as exc:
            end_mono = time.monotonic()
            with _LOCAL_TASKS_LOCK:
                entry = _LOCAL_TASKS.get(task_id, {})
                start_mono = float(entry.get("_start_mono", end_mono))
                entry.update(
                    {
                        "status": "CANCELLED",
                        "stage": "cancelled",
                        "error": str(exc),
                        "message": str(exc),
                        "updated_at": datetime.now(timezone.utc).isoformat(),
                        "duration_seconds": round(end_mono - start_mono, 2),
                    }
                )
        except Exception as exc:
            logger.exception("Error in background local %s task %s", job_kind, task_id)
            end_mono = time.monotonic()
            with _LOCAL_TASKS_LOCK:
                entry = _LOCAL_TASKS.get(task_id, {})
                start_mono = float(entry.get("_start_mono", end_mono))
                entry.update(
                    {
                        "status": "FAILURE",
                        "stage": "failed",
                        "error": str(exc),
                        "message": str(exc),
                        "updated_at": datetime.now(timezone.utc).isoformat(),
                        "duration_seconds": round(end_mono - start_mono, 2),
                    }
                )
        finally:
            with _LOCAL_TASKS_LOCK:
                if _ACTIVE_SESSION_TASKS.get(dedup_key) == task_id:
                    _ACTIVE_SESSION_TASKS.pop(dedup_key, None)
                _CANCEL_EVENTS.pop(task_id, None)
            db.close()

    threading.Thread(target=_worker, daemon=True).start()
    return task_id


def _run_local_strategy_job(task_id: str, session_id: str) -> None:
    """Legacy entrypoint kept for compatibility; delegates cleanly."""
    db = database.SessionLocal()
    repo = SessionRepository(db)
    try:
        result = PipelineOrchestrator.generate_strategy(repo, session_id)
        with _LOCAL_TASKS_LOCK:
            _LOCAL_TASKS[task_id] = {
                "status": "SUCCESS",
                "result": result,
                "stage": "completed",
                "progress_pct": 100.0,
            }
    except Exception as exc:
        logger.exception("Error in background local strategy task %s", task_id)
        with _LOCAL_TASKS_LOCK:
            _LOCAL_TASKS[task_id] = {"status": "FAILURE", "error": str(exc), "stage": "failed"}
    finally:
        db.close()


# ── Validation helpers ────────────────────────────────────────────────────────
_UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
    re.IGNORECASE,
)


def _validate_session_id(session_id: str) -> str:
    """Validate session_id is a proper UUID to prevent path traversal / injection."""
    if not _UUID_RE.match(session_id):
        raise HTTPException(status_code=400, detail="Invalid session ID format.")
    return session_id


def _safe_error_detail(e: Exception, *, fallback: str = "Internal processing error.") -> str:
    """Return a safe, non-leaking error message for API consumers."""
    if isinstance(e, (ValueError, FileNotFoundError)):
        return str(e)
    logger.exception("Unexpected error: %s", e)
    return fallback


class StrategyApprovalRequest(BaseModel):
    actions: list[dict[str, Any]]


class SheetSelectRequest(BaseModel):
    sheet_name: str


class ClassifyUploadRequest(BaseModel):
    filename: str = Field(..., min_length=1, max_length=255)
    size_bytes: int = Field(..., ge=0)
    mime_type: str | None = None


def get_repo(db: Session = Depends(get_db)) -> SessionRepository:
    return SessionRepository(db)


def _assert_owned(
    repo: SessionRepository,
    session_id: str,
    current_user: UserAccount,
    request: Request,
):
    try:
        return repo.assert_session_owner(session_id, current_user.user_id)
    except PermissionError as exc:
        record_audit_event(
            repo.db,
            action="CROSS_USER_ACCESS_DENIED",
            actor_id=current_user.user_id,
            actor_email=current_user.email,
            target=session_id,
            status="blocked",
            ip_address=client_ip(request),
        )
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# ── Supported extensions ──────────────────────────────────────────────────────
_ALLOWED_UPLOAD_EXTS = (".csv", ".xlsx", ".xls", ".json")


@router.get("/sessions", summary="List pipeline sessions and workspace summary")
async def list_sessions(
    limit: int = Query(50, ge=1, le=200),
    current_user: UserAccount = Depends(require_verified_user),
    repo: SessionRepository = Depends(get_repo),
):
    sessions = repo.list_sessions(limit=limit, owner_id=current_user.user_id)
    items: list[dict[str, Any]] = []
    quality_scores: list[float] = []
    pending_reviews = 0

    for s in sessions:
        q_report: dict[str, Any] = s.quality_report or {}
        p_report: dict[str, Any] = s.profiler_report or {}
        meta = p_report.get("meta") or {}
        q_after = q_report.get("quality_score_after")
        q_before = q_report.get("quality_score_before")
        if isinstance(q_after, (int, float)):
            quality_scores.append(float(q_after))
        if s.status in ("analyzed", "strategy_ready", "validated"):
            pending_reviews += 1

        items.append(
            {
                "session_id": s.session_id,
                "filename": s.filename or f"dataset_{s.session_id[:8]}.{s.file_format or 'csv'}",
                "file_format": (s.file_format or "csv").upper(),
                "file_size_bytes": s.file_size_bytes or 0,
                "row_count": s.row_count if s.row_count is not None else meta.get("row_count", 0),
                "column_count": (
                    s.column_count if s.column_count is not None else meta.get("column_count", 0)
                ),
                "processing_strategy": s.processing_strategy or "direct",
                "size_category": s.size_category or "small",
                "quality_score_before": q_before,
                "quality_score_after": q_after,
                "status": s.status or "uploaded",
                "has_cleaned": repo.has_cleaned_artifact(s),
                "created_at": s.created_at.isoformat() if s.created_at else None,
                "updated_at": s.updated_at.isoformat() if s.updated_at else None,
            }
        )

    avg_score = round(sum(quality_scores) / len(quality_scores), 1) if quality_scores else None
    used_bytes = get_user_storage_usage(current_user.user_id)
    return {
        "sessions": items,
        "summary": {
            "total_datasets": len(items),
            "cleaned_datasets": sum(1 for i in items if i["has_cleaned"]),
            "pending_reviews": pending_reviews,
            "average_quality_score": avg_score,
            "storage_used_bytes": used_bytes,
            "storage_quota_bytes": DEFAULT_USER_STORAGE_QUOTA_BYTES,
        },
    }


@router.post("/classify", summary="Inspect file capacity and processing strategy before upload")
async def classify_upload(
    body: ClassifyUploadRequest,
    current_user: UserAccount = Depends(require_verified_user),
):
    lower = body.filename.lower().strip()
    ext = next((e for e in _ALLOWED_UPLOAD_EXTS if lower.endswith(e)), "")
    if not ext:
        return {
            "allowed": False,
            "rejection_reason": "Unsupported file format. Accepted formats: CSV (.csv), Excel (.xlsx, .xls), JSON (.json).",
            "size_category": "unsupported",
            "strategy": "rejected",
            "strategy_label": "Unsupported Format",
            "format_limits_mb": {k: round(v / MIB) for k, v in FORMAT_MAX_BYTES.items()},
        }

    fmt = ext.lstrip(".")
    hw = await asyncio.to_thread(inspect_hardware)
    plan = select_processing_strategy(
        file_format=fmt,
        file_size_bytes=body.size_bytes,
        hardware=hw,
    )

    used_bytes = get_user_storage_usage(current_user.user_id)
    quota_exceeded = (used_bytes + int(body.size_bytes * 1.5)) > DEFAULT_USER_STORAGE_QUOTA_BYTES
    allowed = plan.allowed and not quota_exceeded
    rejection = plan.rejection_reason
    if quota_exceeded and not rejection:
        rejection = (
            f"Upload would exceed your per-user storage quota "
            f"({used_bytes / MIB:.1f} MB used of {DEFAULT_USER_STORAGE_QUOTA_BYTES / MIB:.0f} MB)."
        )

    payload = plan.to_dict()
    payload["allowed"] = allowed
    payload["rejection_reason"] = rejection
    payload["estimated_rows_label"] = "Pending analysis"
    payload["format_limits_mb"] = {k: round(v / MIB) for k, v in FORMAT_MAX_BYTES.items()}
    payload["quota"] = {
        "used_mb": round(used_bytes / MIB, 2),
        "limit_mb": round(DEFAULT_USER_STORAGE_QUOTA_BYTES / MIB),
    }
    return payload


@router.post("/upload", summary="Stream-upload a dataset (CSV, XLSX, XLS, JSON)")
async def upload_dataset(
    request: Request,
    file: UploadFile = File(...),
    sheet_name: str | None = Form(None),
    current_user: UserAccount = Depends(require_verified_user),
    repo: SessionRepository = Depends(get_repo),
):
    filename = file.filename or ""
    lower = filename.lower()
    ext = next((e for e in _ALLOWED_UPLOAD_EXTS if lower.endswith(e)), "")
    if not filename or not ext:
        raise HTTPException(
            status_code=400,
            detail="Unsupported file format. Supported formats: CSV (.csv), Excel (.xlsx, .xls), JSON (.json).",
        )

    fmt = ext.lstrip(".")
    fmt_max_bytes = FORMAT_MAX_BYTES.get(fmt, MAX_UPLOAD_BYTES)

    if file.size and file.size > fmt_max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"{fmt.upper()} file exceeds maximum size of {fmt_max_bytes // MIB} MB.",
        )

    tmp_path = create_temp_staging_path(suffix=ext)
    bytes_written = 0
    try:
        out_fh = await asyncio.to_thread(tmp_path.open, "wb")
        try:
            while chunk := await file.read(1024 * 1024):
                bytes_written += len(chunk)
                if bytes_written > fmt_max_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail=f"{fmt.upper()} upload aborted: exceeded maximum size ({fmt_max_bytes // MIB} MB).",
                    )
                await asyncio.to_thread(out_fh.write, chunk)
        finally:
            await asyncio.to_thread(out_fh.close)

        enforce_user_quota(current_user.user_id, bytes_written)

        result = await asyncio.to_thread(
            PipelineOrchestrator.initialize_disk_upload,
            repo,
            tmp_path,
            filename,
            declared_mime=file.content_type,
            sheet_name=sheet_name,
            owner_id=current_user.user_id,
        )
        return result
    except HTTPException as exc:
        record_pipeline_metric(
            repo.db,
            event_type="upload_failure",
            owner_id=current_user.user_id,
            metadata={"reason": exc.detail, "file_format": fmt},
        )
        raise
    except QuotaExceededError as e:
        record_pipeline_metric(
            repo.db,
            event_type="upload_failure",
            owner_id=current_user.user_id,
            metadata={"reason": "quota_exceeded", "file_format": fmt},
        )
        raise HTTPException(status_code=413, detail=str(e))
    except IngestionCapacityError as e:
        record_pipeline_metric(
            repo.db,
            event_type="upload_failure",
            owner_id=current_user.user_id,
            metadata={"reason": "capacity_exceeded", "file_format": fmt},
        )
        raise HTTPException(status_code=413, detail=str(e))
    except IngestionValidationError as e:
        record_pipeline_metric(
            repo.db,
            event_type="upload_failure",
            owner_id=current_user.user_id,
            metadata={"reason": e.code, "file_format": fmt},
        )
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        record_pipeline_metric(
            repo.db,
            event_type="upload_failure",
            owner_id=current_user.user_id,
            metadata={"reason": "upload_error", "file_format": fmt},
        )
        raise HTTPException(status_code=400, detail=_safe_error_detail(e))
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


@router.get("/task/{task_id}", summary="Check Real-Time Task Progress & Status")
@limiter.limit("180/minute")
async def get_task_status(
    request: Request,
    task_id: str,
    current_user: UserAccount = Depends(require_verified_user),
):
    with _LOCAL_TASKS_LOCK:
        local = dict(_LOCAL_TASKS[task_id]) if task_id in _LOCAL_TASKS else None

    if local is not None:
        if local.get("owner_id") and local["owner_id"] != current_user.user_id:
            raise HTTPException(
                status_code=403, detail="You do not have permission to view this job."
            )

        # Strip internal timing key
        local.pop("_start_mono", None)
        status = local.get("status", "PENDING")
        resp = {
            "status": status,
            "task_id": task_id,
            "job_kind": local.get("job_kind"),
            "session_id": local.get("session_id"),
            "stage": local.get("stage"),
            "records_processed": local.get("records_processed", 0),
            "total_records": local.get("total_records"),
            "progress_pct": local.get("progress_pct"),
            "message": local.get("message"),
            "started_at": local.get("started_at"),
            "updated_at": local.get("updated_at"),
            "duration_seconds": local.get("duration_seconds", 0.0),
        }
        if status == "SUCCESS":
            resp["result"] = local.get("result")
        elif status in ("FAILURE", "CANCELLED"):
            resp["error"] = local.get("error", local.get("message", "Job did not complete."))
        return resp

    task_result = celery_app.AsyncResult(task_id)

    if task_result.state == "PENDING":
        return {"status": "PENDING", "stage": "queued"}
    elif task_result.state == "SUCCESS":
        return {
            "status": "SUCCESS",
            "stage": "completed",
            "progress_pct": 100.0,
            "result": task_result.result,
        }
    elif task_result.state == "FAILURE":
        return {"status": "FAILURE", "stage": "failed", "error": str(task_result.info)}
    else:
        return {"status": task_result.state}


@router.post("/task/{task_id}/cancel", summary="Request cancellation of an active background job")
async def cancel_task(
    task_id: str,
    current_user: UserAccount = Depends(require_verified_user),
):
    with _LOCAL_TASKS_LOCK:
        local = _LOCAL_TASKS.get(task_id)
        cancel_ev = _CANCEL_EVENTS.get(task_id)
        if local is None:
            raise HTTPException(status_code=404, detail="Active background job not found.")
        if local.get("owner_id") and local["owner_id"] != current_user.user_id:
            raise HTTPException(
                status_code=403, detail="You do not have permission to cancel this job."
            )
        if cancel_ev is not None:
            cancel_ev.set()
            local["message"] = "Cancellation requested..."
        return {"cancelled": True, "task_id": task_id, "status": local.get("status")}


@router.get("/{session_id}", summary="Get full session state and reports")
async def get_session_state(
    request: Request,
    session_id: str,
    current_user: UserAccount = Depends(require_verified_user),
    repo: SessionRepository = Depends(get_repo),
):
    _validate_session_id(session_id)
    s = _assert_owned(repo, session_id, current_user, request)
    meta = s.ingestion_metadata or {}
    return {
        "session_id": s.session_id,
        "filename": s.filename or f"dataset_{s.session_id[:8]}.csv",
        "file_format": s.file_format or "csv",
        "file_size_bytes": s.file_size_bytes or 0,
        "detected_encoding": s.detected_encoding or "utf-8",
        "sheet_name": s.sheet_name,
        "sheet_names": meta.get("sheet_names", []),
        "json_structure": meta.get("json_structure"),
        "delimiter": meta.get("delimiter"),
        "warnings": meta.get("warnings", []),
        "row_count": s.row_count,
        "column_count": s.column_count,
        "processing_strategy": s.processing_strategy or "direct",
        "size_category": s.size_category or "small",
        "sha256": s.file_sha256,
        "status": s.status,
        "has_cleaned": repo.has_cleaned_artifact(s),
        "created_at": s.created_at.isoformat() if s.created_at else None,
        "updated_at": s.updated_at.isoformat() if s.updated_at else None,
        "profiler_report": s.profiler_report,
        "schema_report": s.schema_report,
        "anomaly_report": s.anomaly_report,
        "strategy_raw": s.strategy_raw,
        "strategy_validated": s.strategy_validated,
        "execution_result": s.execution_result,
        "quality_report": s.quality_report,
    }


@router.delete("/{session_id}", summary="Delete a pipeline session")
async def delete_session(
    request: Request,
    session_id: str,
    current_user: UserAccount = Depends(require_verified_user),
    repo: SessionRepository = Depends(get_repo),
):
    _validate_session_id(session_id)
    _assert_owned(repo, session_id, current_user, request)
    repo.delete_session(session_id)
    return {"deleted": True, "session_id": session_id}


@router.post("/{session_id}/select-sheet", summary="Select Excel sheet for session")
async def select_sheet(
    request: Request,
    session_id: str,
    body: SheetSelectRequest,
    current_user: UserAccount = Depends(require_verified_user),
    repo: SessionRepository = Depends(get_repo),
):
    _validate_session_id(session_id)
    _assert_owned(repo, session_id, current_user, request)
    try:
        return await asyncio.to_thread(
            PipelineOrchestrator.switch_excel_sheet, repo, session_id, body.sheet_name
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=_safe_error_detail(e))


@router.get("/{session_id}/preview", summary="Preview original or cleaned records")
async def preview_dataset(
    request: Request,
    session_id: str,
    source: str = Query("original", pattern="^(original|cleaned)$"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    column: str | None = Query(None),
    filter_mode: str | None = Query(None, alias="filter"),
    current_user: UserAccount = Depends(require_verified_user),
    repo: SessionRepository = Depends(get_repo),
):
    _validate_session_id(session_id)
    _assert_owned(repo, session_id, current_user, request)
    try:
        return await asyncio.to_thread(
            PipelineOrchestrator.get_preview,
            repo,
            session_id,
            source=source,
            limit=limit,
            offset=offset,
            column=column,
            filter_mode=filter_mode,
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=400, detail=_safe_error_detail(e))


@router.get(
    "/{session_id}/diagnostics",
    summary="Deep missingness, histogram, anomaly & correlation diagnostics",
)
async def get_diagnostics(
    request: Request,
    session_id: str,
    current_user: UserAccount = Depends(require_verified_user),
    repo: SessionRepository = Depends(get_repo),
):
    _validate_session_id(session_id)
    _assert_owned(repo, session_id, current_user, request)
    try:
        return await asyncio.to_thread(PipelineOrchestrator.get_deep_diagnostics, repo, session_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=400, detail=_safe_error_detail(e))


@router.post("/{session_id}/analyze", summary="Run analysis agents (Async)")
async def analyze_dataset(
    request: Request,
    session_id: str,
    async_job: bool = Query(False),
    current_user: UserAccount = Depends(require_verified_user),
    repo: SessionRepository = Depends(get_repo),
):
    _validate_session_id(session_id)
    _assert_owned(repo, session_id, current_user, request)
    if _use_local_background_threads(async_job):
        tid = _submit_local_job(
            job_kind="analyze",
            session_id=session_id,
            owner_id=current_user.user_id,
            initial_stage="data_profiling",
            deduplicate=True,
            runner_fn=lambda r, sid, _ev, cb: PipelineOrchestrator.analyze(r, sid, progress_cb=cb),
        )
        return {"task_id": tid}
    task = analyze_task.delay(session_id)
    return {"task_id": task.id}


@router.post("/{session_id}/strategy", summary="Generate cleaning strategy (Async)")
async def generate_strategy(
    request: Request,
    session_id: str,
    async_job: bool = Query(False),
    current_user: UserAccount = Depends(require_verified_user),
    repo: SessionRepository = Depends(get_repo),
):
    _validate_session_id(session_id)
    _assert_owned(repo, session_id, current_user, request)

    if _use_local_background_threads(async_job):

        def _run_strat(r: SessionRepository, sid: str, _ev: threading.Event, cb: Any) -> Any:
            cb("strategy_generation", 0, None, "Generating explainable strategy via LLM...")
            return PipelineOrchestrator.generate_strategy(r, sid)

        tid = _submit_local_job(
            job_kind="strategy",
            session_id=session_id,
            owner_id=current_user.user_id,
            initial_stage="strategy_generation",
            deduplicate=True,
            runner_fn=_run_strat,
        )
        return {"task_id": tid}

    task = generate_strategy_task.delay(session_id)
    return {"task_id": task.id}


@router.post(
    "/{session_id}/preview-strategy",
    summary="Simulate cleaning actions without modifying persisted state",
)
async def preview_strategy(
    request: Request,
    session_id: str,
    body: StrategyApprovalRequest,
    current_user: UserAccount = Depends(require_verified_user),
    repo: SessionRepository = Depends(get_repo),
):
    _validate_session_id(session_id)
    _assert_owned(repo, session_id, current_user, request)
    try:
        return await asyncio.to_thread(
            PipelineOrchestrator.preview_strategy, repo, session_id, body.actions
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=400, detail=_safe_error_detail(e))


@router.post("/{session_id}/validate-strategy", summary="Validate strategy (Async)")
async def validate_strategy(
    request: Request,
    session_id: str,
    body: StrategyApprovalRequest,
    async_job: bool = Query(False),
    current_user: UserAccount = Depends(require_verified_user),
    repo: SessionRepository = Depends(get_repo),
):
    _validate_session_id(session_id)
    _assert_owned(repo, session_id, current_user, request)
    if _use_local_background_threads(async_job):
        actions_copy = list(body.actions)

        def _run_val(r: SessionRepository, sid: str, _ev: threading.Event, cb: Any) -> Any:
            cb(
                "safety_validation",
                0,
                None,
                "Validating allowlisted transformations & thresholds...",
            )
            return PipelineOrchestrator.validate_strategy(r, sid, actions_copy)

        tid = _submit_local_job(
            job_kind="validate_strategy",
            session_id=session_id,
            owner_id=current_user.user_id,
            initial_stage="safety_validation",
            deduplicate=False,
            runner_fn=_run_val,
        )
        return {"task_id": tid}
    task = validate_strategy_task.delay(session_id, body.actions)
    return {"task_id": task.id}


@router.post("/{session_id}/execute", summary="Execute cleaning strategy (Async)")
async def execute_strategy(
    request: Request,
    session_id: str,
    async_job: bool = Query(False),
    current_user: UserAccount = Depends(require_verified_user),
    repo: SessionRepository = Depends(get_repo),
):
    _validate_session_id(session_id)
    _assert_owned(repo, session_id, current_user, request)
    if _use_local_background_threads(async_job):
        tid = _submit_local_job(
            job_kind="execute",
            session_id=session_id,
            owner_id=current_user.user_id,
            initial_stage="cleaning_execution",
            deduplicate=True,
            runner_fn=lambda r, sid, ev, cb: PipelineOrchestrator.execute_strategy(
                r, sid, cancel_event=ev, progress_cb=cb
            ),
        )
        return {"task_id": tid}
    task = execute_strategy_task.delay(session_id)
    return {"task_id": task.id}


@router.post("/{session_id}/validate-quality", summary="Post-cleaning validation (Async)")
async def validate_quality(
    request: Request,
    session_id: str,
    async_job: bool = Query(False),
    current_user: UserAccount = Depends(require_verified_user),
    repo: SessionRepository = Depends(get_repo),
):
    _validate_session_id(session_id)
    _assert_owned(repo, session_id, current_user, request)
    if _use_local_background_threads(async_job):
        tid = _submit_local_job(
            job_kind="validate_quality",
            session_id=session_id,
            owner_id=current_user.user_id,
            initial_stage="verification",
            deduplicate=True,
            runner_fn=lambda r, sid, _ev, cb: PipelineOrchestrator.validate_quality(
                r, sid, progress_cb=cb
            ),
        )
        return {"task_id": tid}
    task = validate_quality_task.delay(session_id)
    return {"task_id": task.id}


@router.post("/{session_id}/rollback", summary="Rollback cleaned dataset to pre-execution state")
async def rollback_session(
    request: Request,
    session_id: str,
    current_user: UserAccount = Depends(require_verified_user),
    repo: SessionRepository = Depends(get_repo),
):
    _validate_session_id(session_id)
    _assert_owned(repo, session_id, current_user, request)
    try:
        s = repo.rollback_execution(session_id)
        record_pipeline_audit(
            repo.db,
            session_id=session_id,
            owner_id=current_user.user_id,
            actor_id=current_user.user_id,
            event_name="ROLLBACK_COMPLETED",
            dataset_sha256=s.file_sha256,
            summary={"restored_status": s.status},
        )
        return {"rolled_back": True, "session_id": s.session_id, "status": s.status}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/{session_id}/audit-report", summary="Download structured audit trail report")
async def download_audit_report(
    request: Request,
    session_id: str,
    format: str = Query("json", pattern="^(json|csv)$"),
    current_user: UserAccount = Depends(require_verified_user),
    repo: SessionRepository = Depends(get_repo),
):
    _validate_session_id(session_id)
    s = _assert_owned(repo, session_id, current_user, request)
    with trace_pipeline_stage(
        repo.db,
        stage_name="report_generation",
        session_id=session_id,
        attributes={"report_type": "audit_report", "format": format},
    ):
        audit_payload = {
            "session_id": s.session_id,
            "filename": s.filename,
            "file_format": s.file_format,
            "status": s.status,
            "created_at": s.created_at.isoformat() if s.created_at else None,
            "updated_at": s.updated_at.isoformat() if s.updated_at else None,
            "execution_result": s.execution_result,
            "quality_report": s.quality_report,
            "strategy_validated": s.strategy_validated,
        }
        if format == "json":
            return JSONResponse(
                content=audit_payload,
                headers={
                    "Content-Disposition": f"attachment; filename=audit_{session_id[:8]}.json"
                },
            )
        entries = (s.execution_result or {}).get("log_entries", [])
        df_audit = pd.DataFrame(entries)
        buf = io.BytesIO()
        df_audit.to_csv(buf, index=False)
        buf.seek(0)
        return StreamingResponse(
            buf,
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename=audit_{session_id[:8]}.csv"},
        )


@router.get(
    "/{session_id}/download", summary="Download cleaned dataset (with formula-injection protection)"
)
async def download_cleaned(
    request: Request,
    session_id: str,
    format: str = "csv",
    current_user: UserAccount = Depends(require_verified_user),
    repo: SessionRepository = Depends(get_repo),
):
    _validate_session_id(session_id)
    s = _assert_owned(repo, session_id, current_user, request)
    format = format.lower()
    valid_formats = {"csv", "parquet", "xlsx", "json"}
    if format not in valid_formats:
        raise HTTPException(
            status_code=400, detail=f"Invalid format. Supported formats: {', '.join(valid_formats)}"
        )

    try:
        if not repo.has_cleaned_artifact(s):
            raise FileNotFoundError("Cleaned dataset not found.")

        if format == "csv":
            if s.storage_mode == "disk" and s.cleaned_file_path:
                csv_path = repo.get_cleaned_csv_path(session_id)
                return StreamingResponse(
                    iter_sanitized_csv_chunks(csv_path, chunk_size=50_000),
                    media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=cleaned_dataset.csv"},
                )
            csv_bytes = repo.get_cleaned_csv(session_id)
            df_safe = sanitize_dataframe_for_export(
                pd.read_csv(io.BytesIO(csv_bytes), low_memory=False)
            )
            out_buf = io.BytesIO()
            df_safe.to_csv(out_buf, index=False)
            out_buf.seek(0)
            return StreamingResponse(
                out_buf,
                media_type="text/csv",
                headers={"Content-Disposition": "attachment; filename=cleaned_dataset.csv"},
            )

        if s.storage_mode == "disk" and s.cleaned_file_path:
            csv_path = repo.get_cleaned_csv_path(session_id)
            if format == "xlsx" and (s.row_count or 0) > 1_048_575:
                raise HTTPException(
                    status_code=400,
                    detail="Dataset exceeds Excel 1,048,576-row worksheet limit. Export as CSV or Parquet instead.",
                )
            df = pd.read_csv(csv_path, low_memory=False)
        else:
            df = pd.read_csv(io.BytesIO(repo.get_cleaned_csv(session_id)), low_memory=False)

        output = io.BytesIO()

        if format == "parquet":
            df.to_parquet(output, index=False)
            output.seek(0)
            return StreamingResponse(
                output,
                media_type="application/vnd.apache.parquet",
                headers={"Content-Disposition": "attachment; filename=cleaned_dataset.parquet"},
            )
        elif format == "xlsx":
            safe_df = sanitize_dataframe_for_export(df)
            safe_df.to_excel(output, index=False, engine="openpyxl")
            output.seek(0)
            return StreamingResponse(
                output,
                media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                headers={"Content-Disposition": "attachment; filename=cleaned_dataset.xlsx"},
            )
        elif format == "json":
            df.to_json(output, orient="records")
            output.seek(0)
            return StreamingResponse(
                output,
                media_type="application/json",
                headers={"Content-Disposition": "attachment; filename=cleaned_dataset.json"},
            )

    except HTTPException:
        raise
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Cleaned dataset not found.")
    except Exception as e:
        raise HTTPException(status_code=500, detail=_safe_error_detail(e))
