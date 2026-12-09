import copy
import os
from typing import Any

import httpx
from app.persistence.database import get_db
from app.persistence.models import PlatformSettings, SettingsHistory
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

router = APIRouter(prefix="/settings", tags=["settings"])

DEFAULT_SETTINGS: dict[str, Any] = {
    "general": {
        "workspace_name": "AgenticData Studio",
        "environment": os.getenv("ENVIRONMENT", "development"),
        "default_export_format": "csv",
    },
    "ai_models": {
        "provider": "ollama",
        "model_name": os.getenv("LLM_MODEL_NAME", "llama3"),
        "deployment_mode": "local",
        "temperature": 0.0,
    },
    "data_privacy": {
        "send_raw_rows_to_llm": False,
        "allow_external_research_context": False,
        "pii_auto_mask_recommended": True,
        "retention_days": 30,
        "storage_backend": "SQLite / PostgreSQL local volume",
    },
    "execution_safety": {
        "max_row_drop_percentage": 20.0,
        "max_column_drop_count": 3,
        "require_human_approval": True,
        "outlier_method": "iqr_and_zscore",
        "iqr_multiplier": 1.5,
        "zscore_threshold": 3.0,
        "allow_schema_changes": False,
    },
    "quality_rules": {
        "min_acceptable_score": 60.0,
        "max_allowed_missing_pct": 5.0,
        "max_allowed_duplicate_pct": 1.0,
        "conservative_clinical_financial_mode": True,
    },
    "integrations": {
        "database_connected": True,
        "celery_mode": "mock_eager"
        if os.getenv("MOCK_CELERY", "false").lower() == "true"
        else "redis_worker",
    },
}


class SettingsUpdateRequest(BaseModel):
    general: dict[str, Any] = Field(default_factory=dict)
    ai_models: dict[str, Any] = Field(default_factory=dict)
    data_privacy: dict[str, Any] = Field(default_factory=dict)
    execution_safety: dict[str, Any] = Field(default_factory=dict)
    quality_rules: dict[str, Any] = Field(default_factory=dict)
    integrations: dict[str, Any] = Field(default_factory=dict)
    section: str = "all"


def _merge_settings(current: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    merged = copy.deepcopy(DEFAULT_SETTINGS)
    for sec in merged:
        if isinstance(current.get(sec), dict):
            merged[sec].update(current[sec])
        if isinstance(patch.get(sec), dict):
            merged[sec].update(patch[sec])
    # Never allow client to enable raw row leakage into LLM prompts
    merged["data_privacy"]["send_raw_rows_to_llm"] = False
    return merged


def _validate_settings(cfg: dict[str, Any]) -> None:
    safety = cfg.get("execution_safety", {})
    quality = cfg.get("quality_rules", {})

    row_drop = float(safety.get("max_row_drop_percentage", 20.0))
    if not (0.0 <= row_drop <= 100.0):
        raise HTTPException(status_code=400, detail="max_row_drop_percentage must be between 0 and 100.")

    col_drop = int(safety.get("max_column_drop_count", 3))
    if not (0 <= col_drop <= 50):
        raise HTTPException(status_code=400, detail="max_column_drop_count must be between 0 and 50.")

    zscore = float(safety.get("zscore_threshold", 3.0))
    if not (1.5 <= zscore <= 6.0):
        raise HTTPException(status_code=400, detail="zscore_threshold must be between 1.5 and 6.0.")

    iqr_mult = float(safety.get("iqr_multiplier", 1.5))
    if not (0.5 <= iqr_mult <= 5.0):
        raise HTTPException(status_code=400, detail="iqr_multiplier must be between 0.5 and 5.0.")

    min_score = float(quality.get("min_acceptable_score", 60.0))
    if not (0.0 <= min_score <= 100.0):
        raise HTTPException(status_code=400, detail="min_acceptable_score must be between 0 and 100.")


def _get_or_init_settings(db: Session) -> dict[str, Any]:
    row = db.query(PlatformSettings).filter(PlatformSettings.id == "default").first()
    if not row:
        cfg = copy.deepcopy(DEFAULT_SETTINGS)
        row = PlatformSettings(id="default", config_json=cfg)
        db.add(row)
        db.commit()
        return cfg
    return _merge_settings(row.config_json or {}, {})


@router.get("", summary="Get platform settings")
def get_settings(db: Session = Depends(get_db)):
    cfg = _get_or_init_settings(db)
    return {
        "settings": cfg,
        "credentials": {
            "ollama_endpoint_configured": True,
            "openai_api_key_configured": bool(os.getenv("OPENAI_API_KEY")),
            "anthropic_api_key_configured": bool(os.getenv("ANTHROPIC_API_KEY")),
        },
    }


@router.put("", summary="Update platform settings")
def update_settings(payload: SettingsUpdateRequest, db: Session = Depends(get_db)):
    current = _get_or_init_settings(db)
    merged = _merge_settings(current, payload.model_dump())
    _validate_settings(merged)

    row = db.query(PlatformSettings).filter(PlatformSettings.id == "default").first()
    if row:
        row.config_json = merged
    else:
        db.add(PlatformSettings(id="default", config_json=merged))

    db.add(
        SettingsHistory(
            section=payload.section,
            summary=f"Updated settings ({payload.section})",
            config_snapshot=merged,
        )
    )
    db.commit()
    return {"settings": merged, "saved": True}


@router.post("/reset", summary="Reset settings to defaults")
def reset_settings(db: Session = Depends(get_db)):
    defaults = copy.deepcopy(DEFAULT_SETTINGS)
    row = db.query(PlatformSettings).filter(PlatformSettings.id == "default").first()
    if row:
        row.config_json = defaults
    else:
        db.add(PlatformSettings(id="default", config_json=defaults))

    db.add(
        SettingsHistory(
            section="all",
            summary="Reset all settings to defaults",
            config_snapshot=defaults,
        )
    )
    db.commit()
    return {"settings": defaults, "reset": True}


@router.get("/history", summary="Get configuration change history")
def get_settings_history(db: Session = Depends(get_db)):
    rows = (
        db.query(SettingsHistory)
        .order_by(SettingsHistory.changed_at.desc(), SettingsHistory.id.desc())
        .limit(20)
        .all()
    )
    return {
        "history": [
            {
                "id": r.id,
                "section": r.section,
                "summary": r.summary,
                "changed_at": r.changed_at.isoformat() if r.changed_at else None,
            }
            for r in rows
        ]
    }


@router.post("/test-connection", summary="Test live connection to configured LLM provider")
def test_llm_connection():
    gen_url = os.getenv("LLM_PROVIDER_URL", "http://localhost:11434/api/generate")
    base_url = gen_url.replace("/api/generate", "")
    tags_url = f"{base_url}/api/tags"
    try:
        with httpx.Client(timeout=5.0) as client:
            resp = client.get(tags_url)
            resp.raise_for_status()
            data = resp.json()
            models = [m.get("name") for m in data.get("models", []) if isinstance(m, dict)]
            return {
                "connected": True,
                "provider": "ollama",
                "endpoint": base_url,
                "available_models": models,
                "message": f"Connected to Ollama ({len(models)} local model(s) available).",
            }
    except Exception as exc:
        return {
            "connected": False,
            "provider": "ollama",
            "endpoint": base_url,
            "available_models": [],
            "message": f"Could not reach Ollama at {base_url}: {exc}",
        }

