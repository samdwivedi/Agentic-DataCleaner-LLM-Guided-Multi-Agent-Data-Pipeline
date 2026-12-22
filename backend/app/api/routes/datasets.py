import asyncio
import io
import json
import logging
import os
import re
import threading
import uuid
from typing import Any

import pandas as pd
from app.auth.dependencies import client_ip, record_audit_event, require_verified_user
from app.celery_app import celery_app
from app.config.rate_limit import limiter
from app.orchestration.pipeline import PipelineOrchestrator
from app.persistence import database
from app.persistence.database import get_db
from app.persistence.models import UserAccount
from app.persistence.repository import SessionRepository
from app.tasks import (
    analyze_task,
    execute_strategy_task,
    generate_strategy_task,
    validate_quality_task,
    validate_strategy_task,
)
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/pipeline")

_LOCAL_TASKS: dict[str, dict[str, Any]] = {}
_ACTIVE_SESSION_STRATEGY_TASK: dict[str, str] = {}
_LOCAL_TASKS_LOCK = threading.Lock()


def _run_local_strategy_job(task_id: str, session_id: str) -> None:
    db = database.SessionLocal()
    repo = SessionRepository(db)
    try:
        result = PipelineOrchestrator.generate_strategy(repo, session_id)
        with _LOCAL_TASKS_LOCK:
            _LOCAL_TASKS[task_id] = {"status": "SUCCESS", "result": result}
            if _ACTIVE_SESSION_STRATEGY_TASK.get(session_id) == task_id:
                _ACTIVE_SESSION_STRATEGY_TASK.pop(session_id, None)
    except Exception as exc:
        logger.exception("Error in background local strategy task %s", task_id)
        with _LOCAL_TASKS_LOCK:
            _LOCAL_TASKS[task_id] = {"status": "FAILURE", "error": str(exc)}
            if _ACTIVE_SESSION_STRATEGY_TASK.get(session_id) == task_id:
                _ACTIVE_SESSION_STRATEGY_TASK.pop(session_id, None)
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


# ── Max upload size constant ──────────────────────────────────────────────────
MAX_UPLOAD_BYTES = 50 * 1024 * 1024  # 50 MB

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
        q_report = s.quality_report or {}
        p_report = s.profiler_report or {}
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
                "quality_score_before": q_before,
                "quality_score_after": q_after,
                "status": s.status or "uploaded",
                "has_cleaned": bool(s.cleaned_csv),
                "created_at": s.created_at.isoformat() if s.created_at else None,
                "updated_at": s.updated_at.isoformat() if s.updated_at else None,
            }
        )

    avg_score = round(sum(quality_scores) / len(quality_scores), 1) if quality_scores else None
    return {
        "sessions": items,
        "summary": {
            "total_datasets": len(items),
            "cleaned_datasets": sum(1 for i in items if i["has_cleaned"]),
            "pending_reviews": pending_reviews,
            "average_quality_score": avg_score,
        },
    }


@router.post("/upload", summary="Upload a dataset (CSV, XLSX, XLS, JSON)")
async def upload_dataset(
    file: UploadFile = File(...),
    sheet_name: str | None = Form(None),
    current_user: UserAccount = Depends(require_verified_user),
    repo: SessionRepository = Depends(get_repo),
):
    filename = file.filename or ""
    if not filename or not filename.lower().endswith(_ALLOWED_UPLOAD_EXTS):
        raise HTTPException(
            status_code=400,
            detail="Unsupported file format. Supported formats: CSV, XLSX, XLS, JSON.",
        )

    if file.size and file.size > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File too large. Maximum size is 50MB.")

    try:
        contents = await file.read()

        if len(contents) > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="File too large. Maximum size is 50MB.")

        result = await asyncio.to_thread(
            PipelineOrchestrator.initialize_upload,
            repo,
            contents,
            filename,
            sheet_name=sheet_name,
            owner_id=current_user.user_id,
        )
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=_safe_error_detail(e))


@router.get("/task/{task_id}", summary="Check Task Status")
@limiter.limit("120/minute")
async def get_task_status(
    request: Request,
    task_id: str,
    current_user: UserAccount = Depends(require_verified_user),
):
    with _LOCAL_TASKS_LOCK:
        local = _LOCAL_TASKS.get(task_id)
    if local is not None:
        if local["status"] == "PENDING":
            return {"status": "PENDING"}
        if local["status"] == "SUCCESS":
            return {"status": "SUCCESS", "result": local["result"]}
        return {"status": "FAILURE", "error": local.get("error", "Strategy task failed.")}

    task_result = celery_app.AsyncResult(task_id)

    if task_result.state == "PENDING":
        return {"status": "PENDING"}
    elif task_result.state == "SUCCESS":
        return {"status": "SUCCESS", "result": task_result.result}
    elif task_result.state == "FAILURE":
        return {"status": "FAILURE", "error": str(task_result.info)}
    else:
        return {"status": task_result.state}


@router.get("/{session_id}", summary="Get full session state and reports")
async def get_session_state(
    request: Request,
    session_id: str,
    current_user: UserAccount = Depends(require_verified_user),
    repo: SessionRepository = Depends(get_repo),
):
    _validate_session_id(session_id)
    s = _assert_owned(repo, session_id, current_user, request)
    return {
        "session_id": s.session_id,
        "filename": s.filename or f"dataset_{s.session_id[:8]}.csv",
        "file_format": s.file_format or "csv",
        "file_size_bytes": s.file_size_bytes or 0,
        "detected_encoding": s.detected_encoding or "utf-8",
        "sheet_name": s.sheet_name,
        "row_count": s.row_count,
        "column_count": s.column_count,
        "status": s.status,
        "has_cleaned": bool(s.cleaned_csv),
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


@router.get("/{session_id}/diagnostics", summary="Deep missingness, histogram, anomaly & correlation diagnostics")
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
    current_user: UserAccount = Depends(require_verified_user),
    repo: SessionRepository = Depends(get_repo),
):
    _validate_session_id(session_id)
    _assert_owned(repo, session_id, current_user, request)
    task = analyze_task.delay(session_id)
    return {"task_id": task.id}


@router.post("/{session_id}/strategy", summary="Generate cleaning strategy (Async)")
async def generate_strategy(
    request: Request,
    session_id: str,
    current_user: UserAccount = Depends(require_verified_user),
    repo: SessionRepository = Depends(get_repo),
):
    _validate_session_id(session_id)
    _assert_owned(repo, session_id, current_user, request)

    # Under local MOCK_CELERY server mode, run long CPU LLM inference in a background thread
    # so the HTTP POST returns immediately and Next.js proxy never hits socket hang up (500).
    # Deduplicate in-flight requests for the same session so Ollama isn't queued twice.
    if (
        os.getenv("MOCK_CELERY", "false").lower() == "true"
        and not os.getenv("PYTEST_CURRENT_TEST")
    ):
        with _LOCAL_TASKS_LOCK:
            existing_tid = _ACTIVE_SESSION_STRATEGY_TASK.get(session_id)
            if existing_tid and _LOCAL_TASKS.get(existing_tid, {}).get("status") == "PENDING":
                return {"task_id": existing_tid}

            task_id = f"local-{uuid.uuid4().hex}"
            _LOCAL_TASKS[task_id] = {"status": "PENDING"}
            _ACTIVE_SESSION_STRATEGY_TASK[session_id] = task_id

        threading.Thread(
            target=_run_local_strategy_job,
            args=(task_id, session_id),
            daemon=True,
        ).start()
        return {"task_id": task_id}

    task = generate_strategy_task.delay(session_id)
    return {"task_id": task.id}


@router.post("/{session_id}/preview-strategy", summary="Simulate cleaning actions without modifying persisted state")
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
    current_user: UserAccount = Depends(require_verified_user),
    repo: SessionRepository = Depends(get_repo),
):
    _validate_session_id(session_id)
    _assert_owned(repo, session_id, current_user, request)
    task = validate_strategy_task.delay(session_id, body.actions)
    return {"task_id": task.id}


@router.post("/{session_id}/execute", summary="Execute cleaning strategy (Async)")
async def execute_strategy(
    request: Request,
    session_id: str,
    current_user: UserAccount = Depends(require_verified_user),
    repo: SessionRepository = Depends(get_repo),
):
    _validate_session_id(session_id)
    _assert_owned(repo, session_id, current_user, request)
    task = execute_strategy_task.delay(session_id)
    return {"task_id": task.id}


@router.post("/{session_id}/validate-quality", summary="Post-cleaning validation (Async)")
async def validate_quality(
    request: Request,
    session_id: str,
    current_user: UserAccount = Depends(require_verified_user),
    repo: SessionRepository = Depends(get_repo),
):
    _validate_session_id(session_id)
    _assert_owned(repo, session_id, current_user, request)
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


@router.get("/{session_id}/download", summary="Download cleaned dataset")
async def download_cleaned(
    request: Request,
    session_id: str,
    format: str = "csv",
    current_user: UserAccount = Depends(require_verified_user),
    repo: SessionRepository = Depends(get_repo),
):
    _validate_session_id(session_id)
    _assert_owned(repo, session_id, current_user, request)
    format = format.lower()
    valid_formats = {"csv", "parquet", "xlsx", "json"}
    if format not in valid_formats:
        raise HTTPException(
            status_code=400, detail=f"Invalid format. Supported formats: {', '.join(valid_formats)}"
        )

    try:
        csv_bytes = repo.get_cleaned_csv(session_id)

        if format == "csv":
            return StreamingResponse(
                io.BytesIO(csv_bytes),
                media_type="text/csv",
                headers={"Content-Disposition": "attachment; filename=cleaned_dataset.csv"},
            )

        df = pd.read_csv(io.BytesIO(csv_bytes))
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
            df.to_excel(output, index=False, engine="openpyxl")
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

    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Cleaned dataset not found.")
    except Exception as e:
        raise HTTPException(status_code=500, detail=_safe_error_detail(e))
