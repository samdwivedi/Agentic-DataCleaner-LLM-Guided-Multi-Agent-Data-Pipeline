import io
import json
import logging
import os
import uuid
from typing import Any

import pandas as pd
from app.agents.anomaly_detector.agent import AnomalyDetector
from app.agents.executor.agent import ExecutorAgent
from app.agents.profiler.agent import ProfilerAgent
from app.agents.schema_validator.agent import (
    ColumnRule,
    SchemaValidator,
    ValidationSchema,
)
from app.agents.strategist.agent import StrategistAgent
from app.agents.strategy_validator.agent import StrategyValidator
from app.agents.validator.agent import QualityAssessor
from app.llm.providers import OllamaProvider
from app.models.strategy import CleaningStrategy, StrategistConfig
from app.models.strategy_validator import SafetyThresholds, ValidatedCleaningStrategy
from app.orchestration.diagnostics import (
    build_deep_diagnostics,
    compute_before_after_diff,
    preview_strategy_impact,
)
from app.orchestration.ingestion import (
    MAX_UPLOAD_BYTES,
    MAX_UPLOAD_COLUMNS,
    MAX_UPLOAD_ROWS,
    dataframe_preview_rows,
    ingest_dataset_bytes,
)
from app.persistence.models import PlatformSettings
from app.persistence.repository import SessionRepository

logger = logging.getLogger(__name__)

# ── Safety limits for CSV parsing (exported for backwards compatibility) ─────
MAX_CSV_ROWS = MAX_UPLOAD_ROWS
MAX_CSV_COLUMNS = MAX_UPLOAD_COLUMNS
MAX_CSV_BYTES = MAX_UPLOAD_BYTES


def _safe_read_csv(data: bytes) -> pd.DataFrame:
    """Parse CSV bytes with safety limits on size, rows, and columns."""
    if len(data) > MAX_CSV_BYTES:
        raise ValueError(
            f"CSV file too large ({len(data):,} bytes). Maximum is {MAX_CSV_BYTES:,} bytes."
        )

    df = pd.read_csv(io.BytesIO(data))

    if len(df) > MAX_CSV_ROWS:
        raise ValueError(f"CSV has {len(df):,} rows, exceeding the maximum of {MAX_CSV_ROWS:,}.")
    if len(df.columns) > MAX_CSV_COLUMNS:
        raise ValueError(
            f"CSV has {len(df.columns)} columns, exceeding the maximum of {MAX_CSV_COLUMNS}."
        )
    return df


def infer_schema(df: pd.DataFrame) -> ValidationSchema:
    columns = {}
    for col in df.columns:
        dtype = str(df[col].dtype)
        is_nullable = bool(df[col].isna().any())
        columns[col] = ColumnRule(
            expected_dtype=dtype,
            nullable=is_nullable,
        )
    return ValidationSchema(required_columns=list(df.columns), columns=columns)


def _load_ai_settings(repo: SessionRepository) -> dict[str, Any]:
    """Load AI model configuration from PlatformSettings, falling back safely."""
    default_cfg: dict[str, Any] = {
        "provider": "ollama",
        "model_name": "qwen3:4b",
        "temperature": 0.1,
    }
    try:
        row = repo.db.query(PlatformSettings).filter(PlatformSettings.id == "default").first()
        if row and isinstance(row.config_json, dict):
            ai_cfg = row.config_json.get("ai_models", {})
            if isinstance(ai_cfg, dict):
                default_cfg.update({k: v for k, v in ai_cfg.items() if v is not None})
    except Exception:
        pass
    return default_cfg


def _compact_reports_for_strategist(
    p_report: dict[str, Any],
    s_report: dict[str, Any],
    a_report: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Trim redundant statistical fields so CPU-bound local LLMs stay fast and within context."""
    problematic_reasons: dict[str, list[str]] = {}
    for item in p_report.get("problematic") or []:
        if isinstance(item, dict) and item.get("column"):
            problematic_reasons[item["column"]] = list(item.get("reasons") or [])

    outlier_cols = {
        item.get("column_name") or item.get("column")
        for item in (a_report.get("column_reports") or [])
        if isinstance(item, dict) and (item.get("outlier_count") or 0) > 0
    }

    flagged_cols = []
    clean_cols = []
    for col in p_report.get("columns") or []:
        if not isinstance(col, dict):
            continue
        name = col.get("name")
        missing = col.get("missing_count") or 0
        has_pii = bool(col.get("pii_detected"))
        reasons = problematic_reasons.get(name)
        has_outlier = name in outlier_cols

        if missing == 0 and not has_pii and not reasons and not has_outlier:
            clean_cols.append(name)
            continue

        entry: dict[str, Any] = {
            "name": name,
            "type": col.get("inferred_type"),
        }
        if missing > 0:
            entry["missing"] = missing
            entry["missing_pct"] = round(float(col.get("missing_pct") or 0.0), 2)
        if has_pii:
            entry["pii"] = col.get("pii_types", [])
        if reasons:
            entry["issues"] = reasons
        if isinstance(col.get("numerical_stats"), dict) and (missing > 0 or has_outlier):
            ns = col["numerical_stats"]
            entry["stats"] = {
                k: round(float(ns[k]), 3)
                for k in ("mean", "median", "std", "min", "max", "skewness")
                if ns.get(k) is not None
            }
        flagged_cols.append(entry)

    meta = p_report.get("meta") or {}
    compact_profiler = {
        "rows": meta.get("row_count"),
        "cols": meta.get("column_count"),
        "total_missing": meta.get("total_missing", 0),
        "duplicates": (p_report.get("duplicates") or {}).get("duplicate_row_count", 0),
        "clean_columns": clean_cols,
        "flagged_columns": flagged_cols,
    }
    compact_schema = {
        "is_valid": s_report.get("is_valid", True),
        "violations": s_report.get("violations", []),
    }
    compact_anomaly = {
        "total_outliers_found": a_report.get("total_outliers_found", 0),
        "column_reports": [
            {
                "column": r.get("column_name"),
                "outliers": r.get("outlier_count"),
                "pct": round(float(r.get("outlier_pct") or 0.0), 1),
                "bounds": [
                    round(float(r["iqr_lower_bound"]), 3) if r.get("iqr_lower_bound") is not None else None,
                    round(float(r["iqr_upper_bound"]), 3) if r.get("iqr_upper_bound") is not None else None,
                ],
            }
            for r in (a_report.get("column_reports") or [])
            if isinstance(r, dict) and (r.get("outlier_count") or 0) > 0
        ],
    }
    return compact_profiler, compact_schema, compact_anomaly


def _load_safety_thresholds(repo: SessionRepository) -> SafetyThresholds:
    """Load configured SafetyThresholds from PlatformSettings if saved, else defaults."""
    try:
        row = repo.db.query(PlatformSettings).filter(PlatformSettings.id == "default").first()
        if row and isinstance(row.config_json, dict):
            safety = row.config_json.get("execution_safety", {})
            return SafetyThresholds(
                max_row_drop_percentage=float(safety.get("max_row_drop_percentage", 30.0)),
                max_column_drop_count=int(safety.get("max_column_drop_count", 3)),
            )
    except Exception:
        pass
    return SafetyThresholds()


def _column_types_for_session(repo: SessionRepository, session_id: str, df: pd.DataFrame) -> dict[str, str]:
    try:
        p_report = repo.get_report(session_id, "profiler_report")
        return {col["name"]: col["inferred_type"] for col in p_report["columns"]}
    except Exception:

        def _map_dtype(d: str) -> str:
            if "float" in d:
                return "numeric_float"
            if "int" in d:
                return "numeric_int"
            if "datetime" in d:
                return "datetime"
            return "categorical"

        return {col: _map_dtype(str(df[col].dtype)) for col in df.columns}


def _dimension_scores(metrics: dict[str, Any], total_cells: int, orig_rows: int) -> dict[str, float]:
    missing_pct = float(metrics.get("missing_pct", 0.0))
    dup_pct = float(metrics.get("duplicate_pct", 0.0))
    row_count = int(metrics.get("row_count", 0))
    col_count = int(metrics.get("column_count", 1)) or 1
    dtype_violations = int(metrics.get("dtype_violations", 0))
    invalid_cats = int(metrics.get("invalid_category_count", 0))
    outliers = int(metrics.get("outlier_count", 0))

    completeness = round(max(0.0, 100.0 - missing_pct), 1)
    uniqueness = round(max(0.0, 100.0 - dup_pct), 1)
    validity_penalty = (dtype_violations / col_count) * 50.0 + (
        (invalid_cats / max(total_cells, 1)) * 100.0
    )
    validity = round(max(0.0, 100.0 - validity_penalty), 1)
    consistency = round(max(0.0, 100.0 - min(100.0, (outliers / max(row_count, 1)) * 100.0)), 1)
    integrity = round(min(100.0, (row_count / max(orig_rows, 1)) * 100.0), 1) if orig_rows > 0 else 100.0
    return {
        "completeness": completeness,
        "uniqueness": uniqueness,
        "validity": validity,
        "consistency": consistency,
        "integrity": integrity,
    }


class PipelineOrchestrator:
    @staticmethod
    def initialize_session(repo: SessionRepository, file_bytes: bytes) -> str:
        df = _safe_read_csv(file_bytes)
        session_id = str(uuid.uuid4())
        repo.create_session(
            session_id,
            file_bytes,
            original_raw_bytes=file_bytes,
            file_format="csv",
            file_size_bytes=len(file_bytes),
            detected_encoding="utf-8",
            row_count=len(df),
            column_count=len(df.columns),
        )
        return session_id

    @staticmethod
    def initialize_upload(
        repo: SessionRepository,
        raw_bytes: bytes,
        filename: str,
        *,
        sheet_name: str | None = None,
        owner_id: str | None = None,
    ) -> dict[str, Any]:
        ingested = ingest_dataset_bytes(raw_bytes, filename, sheet_name=sheet_name)
        session_id = str(uuid.uuid4())
        repo.create_session(
            session_id,
            ingested.canonical_csv_bytes,
            owner_id=owner_id,
            original_raw_bytes=raw_bytes,
            filename=ingested.filename,
            file_format=ingested.file_format,
            file_size_bytes=ingested.size_bytes,
            detected_encoding=ingested.detected_encoding,
            sheet_name=ingested.selected_sheet,
            row_count=len(ingested.df),
            column_count=len(ingested.df.columns),
        )
        return {
            "session_id": session_id,
            "filename": ingested.filename,
            "format": ingested.file_format,
            "size_bytes": ingested.size_bytes,
            "row_count": len(ingested.df),
            "column_count": len(ingested.df.columns),
            "encoding": ingested.detected_encoding,
            "sheet_names": ingested.sheet_names,
            "selected_sheet": ingested.selected_sheet,
            "json_structure": ingested.json_structure,
            "schema": ingested.schema_summary,
            "preview_rows": ingested.preview_rows,
            "validation_status": ingested.validation_status,
        }

    @staticmethod
    def switch_excel_sheet(
        repo: SessionRepository, session_id: str, sheet_name: str
    ) -> dict[str, Any]:
        session = repo.get_session(session_id)
        raw_bytes = repo.get_original_raw(session_id)
        ingested = ingest_dataset_bytes(
            raw_bytes,
            session.filename or "dataset.xlsx",
            sheet_name=sheet_name,
        )
        repo.update_session_source(
            session_id,
            ingested.canonical_csv_bytes,
            sheet_name=ingested.selected_sheet,
            row_count=len(ingested.df),
            column_count=len(ingested.df.columns),
        )
        return {
            "session_id": session_id,
            "filename": ingested.filename,
            "format": ingested.file_format,
            "row_count": len(ingested.df),
            "column_count": len(ingested.df.columns),
            "sheet_names": ingested.sheet_names,
            "selected_sheet": ingested.selected_sheet,
            "schema": ingested.schema_summary,
            "preview_rows": ingested.preview_rows,
        }

    @staticmethod
    def analyze(repo: SessionRepository, session_id: str) -> dict[str, Any]:
        csv_bytes = repo.get_original_csv(session_id)
        df = _safe_read_csv(csv_bytes)

        profiler = ProfilerAgent()
        profiler_report = profiler.profile(df)
        repo.update_report(session_id, "profiler_report", profiler_report.model_dump())

        schema = infer_schema(df)

        schema_validator = SchemaValidator()
        schema_report = schema_validator.validate(df, schema)
        repo.update_report(session_id, "schema_report", schema_report.model_dump())

        detector = AnomalyDetector()
        anomaly_report = detector.detect(df)
        repo.update_report(session_id, "anomaly_report", anomaly_report.model_dump())

        return {
            "profiler": profiler_report.model_dump(),
            "schema": schema_report.model_dump(),
            "anomaly": anomaly_report.model_dump(),
        }

    @staticmethod
    def get_deep_diagnostics(repo: SessionRepository, session_id: str) -> dict[str, Any]:
        csv_bytes = repo.get_original_csv(session_id)
        df = _safe_read_csv(csv_bytes)
        return build_deep_diagnostics(df)

    @staticmethod
    def get_preview(
        repo: SessionRepository,
        session_id: str,
        *,
        source: str = "original",
        limit: int = 50,
        offset: int = 0,
        column: str | None = None,
        filter_mode: str | None = None,
    ) -> dict[str, Any]:
        csv_bytes = (
            repo.get_cleaned_csv(session_id)
            if source == "cleaned"
            else repo.get_original_csv(session_id)
        )
        df = _safe_read_csv(csv_bytes)
        filtered = df
        if column and column in df.columns:
            if filter_mode == "missing":
                filtered = df[df[column].isna()]
            elif filter_mode == "outliers" and pd.api.types.is_numeric_dtype(df[column]):
                series = df[column].dropna()
                if len(series) >= 4:
                    q1 = float(series.quantile(0.25))
                    q3 = float(series.quantile(0.75))
                    iqr = q3 - q1
                    mask = (df[column] < (q1 - 1.5 * iqr)) | (df[column] > (q3 + 1.5 * iqr))
                    filtered = df[mask.fillna(False)]

        return {
            "source": source,
            "total_rows": len(filtered),
            "columns": [str(c) for c in filtered.columns],
            "rows": dataframe_preview_rows(filtered, limit=limit, offset=offset),
        }

    @staticmethod
    def generate_strategy(repo: SessionRepository, session_id: str) -> dict[str, Any]:
        p_report = repo.get_report(session_id, "profiler_report")
        s_report = repo.get_report(session_id, "schema_report")
        a_report = repo.get_report(session_id, "anomaly_report")

        ai_settings = _load_ai_settings(repo)
        model_name = os.environ.get("LLM_MODEL_NAME") or str(ai_settings.get("model_name") or "qwen3:4b")
        timeout_seconds = float(os.environ.get("LLM_TIMEOUT_SECONDS", "360.0"))
        temperature = float(ai_settings.get("temperature", 0.1))

        config = StrategistConfig(
            endpoint_url=os.environ.get("LLM_PROVIDER_URL", "http://localhost:11434/api/generate"),
            model_name=model_name,
            timeout_seconds=timeout_seconds,
            temperature=temperature,
        )
        provider = OllamaProvider(config=config)
        strategist = StrategistAgent(config=config, provider=provider)

        compact_p, compact_s, compact_a = _compact_reports_for_strategist(
            p_report, s_report, a_report
        )

        strategy = strategist.generate_strategy(
            profiler_report_dict=compact_p,
            schema_report_dict=compact_s,
            anomaly_report_dict=compact_a,
        )

        if strategy.status == "error":
            raise RuntimeError(
                f"LLM generation failed: {strategy.error_message or 'Unknown LLM error'}"
            )

        repo.update_report(session_id, "strategy_raw", strategy.model_dump())
        return strategy.model_dump()

    @staticmethod
    def preview_strategy(
        repo: SessionRepository,
        session_id: str,
        actions: list[dict[str, Any]],
        thresholds: SafetyThresholds | None = None,
    ) -> dict[str, Any]:
        csv_bytes = repo.get_original_csv(session_id)
        df = _safe_read_csv(csv_bytes)
        column_types = _column_types_for_session(repo, session_id, df)
        active_thresholds = thresholds or _load_safety_thresholds(repo)
        return preview_strategy_impact(df, actions, column_types, thresholds=active_thresholds)

    @staticmethod
    def validate_strategy(
        repo: SessionRepository,
        session_id: str,
        actions: list[dict[str, Any]],
        thresholds: SafetyThresholds | None = None,
    ) -> dict[str, Any]:
        csv_bytes = repo.get_original_csv(session_id)
        df = _safe_read_csv(csv_bytes)
        known_columns = set(df.columns)
        column_types = _column_types_for_session(repo, session_id, df)
        active_thresholds = thresholds or _load_safety_thresholds(repo)

        validator = StrategyValidator(
            known_columns=known_columns,
            column_types=column_types,
            total_row_count=len(df),
            thresholds=active_thresholds,
        )

        raw_strategy = CleaningStrategy(actions=actions)
        validated = validator.validate(raw_strategy)
        repo.update_report(session_id, "strategy_validated", validated.model_dump())

        if not validated.is_valid:
            raise ValueError(json.dumps([v.model_dump() for v in validated.violations]))

        return validated.model_dump()

    @staticmethod
    def execute_strategy(repo: SessionRepository, session_id: str) -> dict[str, Any]:
        validated_dict = repo.get_report(session_id, "strategy_validated")
        validated = ValidatedCleaningStrategy(**validated_dict)

        if not validated.is_valid:
            raise ValueError("Cannot execute an invalid strategy.")

        csv_bytes = repo.get_original_csv(session_id)
        df = _safe_read_csv(csv_bytes)

        executor = ExecutorAgent()
        cleaned_df, result = executor.execute(df, validated)

        buf = io.BytesIO()
        cleaned_df.to_csv(buf, index=False)
        repo.save_cleaned_csv(session_id, buf.getvalue())

        repo.update_report(session_id, "execution_result", result.model_dump())

        return result.model_dump()

    @staticmethod
    def validate_quality(repo: SessionRepository, session_id: str) -> dict[str, Any]:
        csv_orig = repo.get_original_csv(session_id)
        df_before = _safe_read_csv(csv_orig)

        csv_cleaned = repo.get_cleaned_csv(session_id)
        df_after = _safe_read_csv(csv_cleaned)

        schema = infer_schema(df_before)
        schema_dict = schema.model_dump()
        expected_dtypes = {
            col: rule.get("expected_dtype", "object")
            for col, rule in schema_dict.get("columns", {}).items()
        }
        allowed_cats = {
            col: rule["allowed_values"]
            for col, rule in schema_dict.get("columns", {}).items()
            if rule.get("allowed_values")
        }

        assessor = QualityAssessor()
        report = assessor.assess(df_before, df_after, expected_dtypes, allowed_cats)
        payload = report.model_dump()

        # Enrich with exact row/schema diff & 5-dimension breakdown
        payload["diff_summary"] = compute_before_after_diff(df_before, df_after)
        orig_rows = len(df_before)
        payload["dimensions_before"] = _dimension_scores(
            payload["metrics_before"],
            len(df_before) * max(len(df_before.columns), 1),
            orig_rows,
        )
        payload["dimensions_after"] = _dimension_scores(
            payload["metrics_after"],
            len(df_after) * max(len(df_after.columns), 1),
            orig_rows,
        )
        payload["score_formula"] = (
            "Weighted composite (0–100): 25% Missingness + 15% Uniqueness + "
            "20% Schema Validity + 15% Anomaly Control + 25% Retention Completeness."
        )

        repo.update_report(session_id, "quality_report", payload)

        return payload
