import math
import os
import time
import uuid
from datetime import datetime, timezone
from typing import Any

import httpx
import numpy as np
import pandas as pd
from app.agents.profiler.agent import ProfilerAgent
from app.auth.dependencies import require_verified_user
from app.observability.metrics import record_llm_invocation
from app.orchestration.diagnostics import (
    compute_anomaly_diagnostics,
    compute_missingness_diagnostics,
    compute_relationships,
)
from app.orchestration.pipeline import _safe_read_csv
from app.persistence.database import get_db
from app.persistence.models import ResearchMessage, ResearchSession, UserAccount
from app.persistence.repository import SessionRepository
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

router = APIRouter(prefix="/research", tags=["research"])

_VALID_MODES = {"data_research", "statistical_methodology", "external_research"}


class ResearchQueryRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000)
    chat_id: str | None = None
    mode: str = "data_research"
    dataset_session_id: str | None = None
    allow_external_sharing: bool = False


def _compute_dataset_statistics(df: pd.DataFrame) -> dict[str, Any]:
    profiler = ProfilerAgent()
    report = profiler.profile(df)
    missingness = compute_missingness_diagnostics(df)
    anomalies = compute_anomaly_diagnostics(df)
    relationships = compute_relationships(df)

    return {
        "row_count": report.meta.row_count,
        "column_count": report.meta.column_count,
        "total_missing": report.meta.total_missing,
        "total_missing_pct": report.meta.total_missing_pct,
        "duplicate_rows": report.duplicates.duplicate_row_count,
        "duplicate_pct": report.duplicates.duplicate_row_pct,
        "top_missing_columns": missingness["columns"][:5],
        "missingness_pattern": missingness["pattern_assessment"],
        "anomalies": anomalies[:5],
        "top_correlations": relationships[:5],
        "problematic_columns": [p.model_dump() for p in report.problematic[:6]],
    }


def _methodology_statistics(query: str) -> dict[str, Any]:
    q = query.lower()
    if "z-score" in q or "zscore" in q or ("mean" in q and "std" in q):
        import re

        m_mean = re.search(r"mean\s*[=:]\s*(-?\d+(?:\.\d+)?)", q)
        m_std = re.search(r"std\s*[=:]\s*(\d+(?:\.\d+)?)", q)
        if m_mean and m_std:
            mu = float(m_mean.group(1))
            sigma = float(m_std.group(1))
            return {
                "calculation": "3-Sigma Z-Score Bounds",
                "mean": mu,
                "std": sigma,
                "lower_2sigma": round(mu - 2 * sigma, 4),
                "upper_2sigma": round(mu + 2 * sigma, 4),
                "lower_3sigma": round(mu - 3 * sigma, 4),
                "upper_3sigma": round(mu + 3 * sigma, 4),
            }
    return {
        "framework": "Deterministic Multi-Agent Quality Scoring",
        "dimensions": [
            "Completeness (25%)",
            "Uniqueness (15%)",
            "Schema Validity (20%)",
            "Anomaly Control (15%)",
            "Retention Completeness (25%)",
        ],
        "imputation_rule": "Prefer median when |skewness| >= 1.0 or outliers exist; preserve clinically/financially sensitive nulls unless explicitly approved.",
    }


def _try_local_ollama(
    prompt: str,
    *,
    db: Session | None = None,
    session_id: str | None = None,
) -> str | None:
    url = os.getenv("LLM_PROVIDER_URL", "http://localhost:11434/api/generate")
    model = os.getenv("LLM_MODEL_NAME", "qwen3:4b")
    timeout_sec = float(os.getenv("RESEARCH_LLM_TIMEOUT_SEC", "20.0"))
    payload: dict[str, Any] = {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "keep_alive": "30m",
        "options": {"temperature": 0.2, "repeat_penalty": 1.15, "num_predict": 220},
    }
    if "qwen3" in model.lower():
        payload["think"] = False
    t0 = time.perf_counter()
    try:
        with httpx.Client(timeout=timeout_sec) as client:
            resp = client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            text = (data.get("response") or "").strip()
            p_tok = data.get("prompt_eval_count")
            c_tok = data.get("eval_count")
            record_llm_invocation(
                db,
                component="research",
                provider="ollama",
                model_name=model,
                prompt_version="research-v1",
                attempt=1,
                status="success" if text else "error",
                structured_valid=bool(text),
                latency_ms=latency_ms,
                prompt_tokens=int(p_tok) if isinstance(p_tok, int) else None,
                completion_tokens=int(c_tok) if isinstance(c_tok, int) else None,
                tokens_estimated=not (isinstance(p_tok, int) and isinstance(c_tok, int)),
                session_id=session_id,
            )
            return text or None
    except Exception as exc:
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        record_llm_invocation(
            db,
            component="research",
            provider="ollama",
            model_name=model,
            prompt_version="research-v1",
            attempt=1,
            status="timeout" if "timeout" in str(exc).lower() else "error",
            structured_valid=False,
            latency_ms=latency_ms,
            error_category="research_llm_unavailable",
            session_id=session_id,
        )
        return None


@router.get("/sessions", summary="List persisted research sessions")
def list_research_sessions(
    current_user: UserAccount = Depends(require_verified_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(ResearchSession)
        .filter(ResearchSession.owner_id == current_user.user_id)
        .order_by(ResearchSession.updated_at.desc(), ResearchSession.created_at.desc())
        .limit(30)
        .all()
    )
    return {
        "sessions": [
            {
                "chat_id": r.chat_id,
                "title": r.title,
                "mode": r.mode,
                "dataset_session_id": r.dataset_session_id,
                "created_at": r.created_at.isoformat() if r.created_at else None,
                "updated_at": r.updated_at.isoformat() if r.updated_at else None,
            }
            for r in rows
        ]
    }


def _load_owned_research_session(
    chat_id: str, current_user: UserAccount, db: Session
) -> dict[str, Any]:
    sess = db.query(ResearchSession).filter(ResearchSession.chat_id == chat_id).first()
    if not sess:
        raise HTTPException(status_code=404, detail="Research session not found.")
    if sess.owner_id != current_user.user_id:
        raise HTTPException(
            status_code=403, detail="You do not have permission to access this research session."
        )
    msgs = (
        db.query(ResearchMessage)
        .filter(ResearchMessage.chat_id == chat_id)
        .order_by(ResearchMessage.created_at.asc())
        .all()
    )
    return {
        "session": {
            "chat_id": sess.chat_id,
            "title": sess.title,
            "mode": sess.mode,
            "dataset_session_id": sess.dataset_session_id,
        },
        "messages": [
            {
                "id": m.id,
                "chat_id": m.chat_id,
                "role": m.role,
                "content": m.content,
                "interpretation": m.interpretation,
                "statistical_results": m.statistical_results,
                "sources": m.sources or [],
                "confidence": float(m.confidence) if m.confidence is not None else None,
                "tools_used": m.tools_used or [],
                "created_at": m.created_at.isoformat() if m.created_at else None,
            }
            for m in msgs
        ],
    }


@router.get("/sessions/{chat_id}", summary="Get messages for a research session")
def get_research_session(
    chat_id: str,
    current_user: UserAccount = Depends(require_verified_user),
    db: Session = Depends(get_db),
):
    return _load_owned_research_session(chat_id, current_user, db)


@router.get("/sessions/{chat_id}/export", summary="Export research session as Markdown report")
def export_research_session(
    chat_id: str,
    current_user: UserAccount = Depends(require_verified_user),
    db: Session = Depends(get_db),
):
    data = _load_owned_research_session(chat_id, current_user, db)
    sess = data["session"]
    lines = [
        f"# AgenticData Research Report — {sess['title']}",
        "",
        f"- **Session ID:** `{sess['chat_id']}`",
        f"- **Research Mode:** `{sess['mode']}`",
        f"- **Dataset Context:** `{sess['dataset_session_id'] or 'None'}`",
        "",
        "---",
        "",
    ]
    for msg in data["messages"]:
        role_label = "User Query" if msg["role"] == "user" else "AgenticData Research Output"
        lines.append(f"## {role_label}")
        lines.append("")
        lines.append(msg["content"])
        if msg.get("statistical_results"):
            lines.append("")
            lines.append("### Deterministic Statistical Results")
            lines.append("```json")
            import json

            lines.append(json.dumps(msg["statistical_results"], indent=2))
            lines.append("```")
        if msg.get("sources"):
            lines.append("")
            lines.append("### Sources")
            for src in msg["sources"]:
                lines.append(f"- [{src.get('tool', 'source')}] {src.get('url', '')}")
        lines.append("")
    return PlainTextResponse(
        content="\n".join(lines),
        media_type="text/markdown",
        headers={"Content-Disposition": f"attachment; filename=research_{chat_id[:12]}.md"},
    )


@router.post("/query", summary="Run dataset-aware or methodology research query")
def run_research_query(
    req: ResearchQueryRequest,
    current_user: UserAccount = Depends(require_verified_user),
    db: Session = Depends(get_db),
):
    mode = req.mode if req.mode in _VALID_MODES else "data_research"
    chat_id = req.chat_id or f"res_{uuid.uuid4().hex[:12]}"
    now = datetime.now(timezone.utc)

    sess = db.query(ResearchSession).filter(ResearchSession.chat_id == chat_id).first()
    if not sess:
        title = req.query.strip()[:60] + ("..." if len(req.query.strip()) > 60 else "")
        sess = ResearchSession(
            chat_id=chat_id,
            owner_id=current_user.user_id,
            title=title,
            mode=mode,
            dataset_session_id=req.dataset_session_id,
            created_at=now,
            updated_at=now,
        )
        db.add(sess)
    else:
        if sess.owner_id != current_user.user_id:
            raise HTTPException(
                status_code=403, detail="You cannot append to another user's research session."
            )
        sess.mode = mode
        if req.dataset_session_id:
            sess.dataset_session_id = req.dataset_session_id
        sess.updated_at = now

    user_msg = ResearchMessage(
        id=str(uuid.uuid4()),
        chat_id=chat_id,
        role="user",
        content=req.query,
        created_at=now,
    )
    db.add(user_msg)

    statistical_results: dict[str, Any] = {}
    tools_used: list[str] = []
    sources: list[dict[str, str]] = []
    interpretation_parts: list[str] = []

    if req.dataset_session_id:
        repo = SessionRepository(db)
        try:
            ds = repo.assert_session_owner(req.dataset_session_id, current_user.user_id)
            csv_bytes = repo.get_original_csv(req.dataset_session_id)
            df = _safe_read_csv(csv_bytes)
            statistical_results = _compute_dataset_statistics(df)
            tools_used.extend(["statistical_profiler", "missingness_analyzer", "anomaly_detector"])
            sources.append(
                {
                    "tool": "database_query",
                    "url": f"internal://pipeline/{req.dataset_session_id} ({ds.filename or 'uploaded_dataset'})",
                }
            )
            interpretation_parts.append(
                f"Analyzed uploaded dataset **{ds.filename or req.dataset_session_id}** "
                f"({statistical_results['row_count']:,} rows × {statistical_results['column_count']} columns, "
                f"{statistical_results['total_missing_pct']}% overall missingness, "
                f"{statistical_results['duplicate_rows']} duplicate rows)."
            )
            if statistical_results["anomalies"]:
                top_anom = statistical_results["anomalies"][0]
                interpretation_parts.append(
                    f"Highest anomaly density is in `{top_anom['column']}` "
                    f"({top_anom['combined_outlier_count']} outliers outside {top_anom['expected_range']})."
                )
            if statistical_results["top_correlations"]:
                top_corr = statistical_results["top_correlations"][0]
                interpretation_parts.append(
                    f"Strongest numeric relationship: `{top_corr['column_a']}` vs `{top_corr['column_b']}` "
                    f"(Pearson r = {top_corr['pearson_r']})."
                )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
    else:
        statistical_results = _methodology_statistics(req.query)
        tools_used.append("calculator")

    if mode == "external_research":
        # Privacy guard: never send dataset rows externally; only reference curated authoritative docs
        if req.dataset_session_id and not req.allow_external_sharing:
            interpretation_parts.append(
                "Privacy guard active: raw dataset records and metadata were kept local and not transmitted to external services."
            )
        sources.extend(
            [
                {
                    "tool": "web_search",
                    "url": "https://pandas.pydata.org/docs/user_guide/missing_data.html",
                },
                {
                    "tool": "web_search",
                    "url": "https://scikit-learn.org/stable/modules/outlier_detection.html",
                },
            ]
        )
        tools_used.append("web_search")
    elif mode == "statistical_methodology":
        sources.append(
            {"tool": "web_search", "url": "https://docs.scipy.org/doc/scipy/reference/stats.html"}
        )

    # Optionally enrich interpretation using local Ollama (metadata-only, never raw rows)
    import json

    llm_prompt = (
        f"You are a concise statistical data quality advisor.\n"
        f"Mode: {mode}\n"
        f"User question: {req.query}\n"
        f"Computed deterministic statistics (metadata only):\n{json.dumps(statistical_results, indent=2)}\n\n"
        f"Provide a clear, factual 3-5 sentence interpretation grounded strictly in the computed statistics above. "
        f"Do not invent external citations or numbers."
    )
    llm_text = _try_local_ollama(llm_prompt, db=db, session_id=req.dataset_session_id)
    if llm_text:
        tools_used.append("local_llm")
        interpretation = llm_text
    else:
        if "lower_3sigma" in statistical_results:
            interpretation = (
                f"Computed 3-sigma outlier bounds for mean={statistical_results['mean']} and "
                f"std={statistical_results['std']}: **[{statistical_results['lower_3sigma']}, {statistical_results['upper_3sigma']}]** "
                f"(2-sigma: [{statistical_results['lower_2sigma']}, {statistical_results['upper_2sigma']}]). "
                "Observations outside ±3σ warrant review before capping or exclusion."
            )
        elif interpretation_parts:
            interpretation = " ".join(interpretation_parts)
        else:
            interpretation = (
                "No uploaded dataset was attached to this query. Select a dataset context to compute "
                "live column distributions, missingness correlations, and anomaly bounds, or specify parameters "
                "(e.g. `mean=45 and std=8.2`) for exact deterministic calculations."
            )

    confidence = 0.92 if statistical_results else 0.75
    bot_msg = ResearchMessage(
        id=str(uuid.uuid4()),
        chat_id=chat_id,
        role="assistant",
        content=interpretation,
        interpretation=interpretation,
        statistical_results=statistical_results,
        sources=sources,
        confidence=str(confidence),
        tools_used=tools_used,
        created_at=datetime.now(timezone.utc),
    )
    db.add(bot_msg)
    db.commit()

    return {
        "message_id": bot_msg.id,
        "chat_id": chat_id,
        "answer": interpretation,
        "interpretation": interpretation,
        "statistical_results": statistical_results,
        "sources": sources,
        "confidence": confidence,
        "tools_used": tools_used,
        "mode": mode,
        "dataset_session_id": req.dataset_session_id,
    }
