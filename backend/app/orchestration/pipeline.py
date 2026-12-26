import io
import json
import logging
import os
import shutil
import threading
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pandas as pd

try:
    import pyarrow.csv as pacsv
except ImportError:  # pragma: no cover
    pacsv = None  # type: ignore[assignment]
from app.agents.anomaly_detector.agent import AnomalyDetector
from app.agents.executor.agent import ExecutorAgent
from app.agents.profiler.agent import ProfilerAgent
from app.agents.schema_validator.agent import (
    SchemaValidator,
    infer_schema,
)
from app.agents.strategist.agent import StrategistAgent
from app.agents.strategist.prompts import PROMPT_VERSION
from app.agents.strategy_validator.agent import StrategyValidator
from app.agents.validator.agent import QualityAssessor
from app.llm.providers import OllamaProvider
from app.models.strategy import CleaningStrategy, StrategistConfig
from app.models.strategy_validator import SafetyThresholds, ValidatedCleaningStrategy
from app.observability import (
    record_llm_invocation,
    record_pipeline_audit,
    record_pipeline_metric,
    trace_pipeline_operation,
    trace_pipeline_stage,
)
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
    ingest_dataset_from_disk,
)
from app.orchestration.large_dataset import (
    assess_quality_streaming,
    execute_cleaning_streaming,
    profile_csv_streaming,
)
from app.persistence.models import PlatformSettings
from app.persistence.repository import SessionRepository
from app.persistence.storage import (
    delete_session_files,
    get_session_dir,
    resolve_safe_path,
    to_relative_key,
)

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
        name = str(col.get("name") or "")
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
                    round(float(r["iqr_lower_bound"]), 3)
                    if r.get("iqr_lower_bound") is not None
                    else None,
                    round(float(r["iqr_upper_bound"]), 3)
                    if r.get("iqr_upper_bound") is not None
                    else None,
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


def _column_types_for_session(
    repo: SessionRepository, session_id: str, df: pd.DataFrame
) -> dict[str, str]:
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


def _dimension_scores(
    metrics: dict[str, Any], total_cells: int, orig_rows: int
) -> dict[str, float]:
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
    integrity = (
        round(min(100.0, (row_count / max(orig_rows, 1)) * 100.0), 1) if orig_rows > 0 else 100.0
    )
    return {
        "completeness": completeness,
        "uniqueness": uniqueness,
        "validity": validity,
        "consistency": consistency,
        "integrity": integrity,
    }


def _is_large_session(session: Any) -> bool:
    return (getattr(session, "processing_strategy", None) or "") in (
        "chunked",
        "streaming_partitioned",
    )


def _read_session_dataframe(
    repo: SessionRepository,
    session_id: str,
    *,
    source: str = "original",
    nrows: int | None = None,
) -> pd.DataFrame:
    """Read full or sampled DataFrame from disk or legacy DB BLOB using Arrow when beneficial."""
    session = repo.get_session(session_id)
    if session.storage_mode == "disk":
        csv_path = (
            repo.get_cleaned_csv_path(session_id)
            if source == "cleaned"
            else repo.get_original_csv_path(session_id)
        )
        if nrows is not None:
            df = pd.read_csv(csv_path, nrows=nrows, low_memory=False)
        elif session.processing_strategy == "memory_aware" and pacsv is not None:
            df = pacsv.read_csv(str(csv_path)).to_pandas(types_mapper=None)
        else:
            df = pd.read_csv(csv_path, low_memory=False)
        df.columns = [str(c) for c in df.columns]
        return df

    raw = (
        repo.get_cleaned_csv(session_id)
        if source == "cleaned"
        else repo.get_original_csv(session_id)
    )
    return (
        _safe_read_csv(raw)
        if nrows is None
        else pd.read_csv(io.BytesIO(raw), nrows=nrows, low_memory=False)
    )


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
    def initialize_disk_upload(
        repo: SessionRepository,
        temp_raw_path: Path,
        filename: str,
        *,
        declared_mime: str | None = None,
        sheet_name: str | None = None,
        owner_id: str | None = None,
        progress_cb: Callable[[str, int, int | None, str], None] | None = None,
    ) -> dict[str, Any]:
        """Validate, classify, normalize, and register a streamed upload without buffering in RAM."""
        session_id = str(uuid.uuid4())
        session_dir = get_session_dir(owner_id, session_id)
        ext = Path(filename or "dataset.csv").suffix.lower() or ".csv"
        raw_dest = session_dir / f"original_raw{ext}"
        canonical_dest = session_dir / "original.csv"

        try:
            with (
                trace_pipeline_operation(
                    repo.db,
                    operation_name="file_ingestion",
                    session_id=session_id,
                    owner_id=owner_id,
                    metadata={"file_format": ext.lstrip(".")},
                ) as trace_id,
                trace_pipeline_stage(
                    repo.db,
                    stage_name="file_ingestion",
                    session_id=session_id,
                    trace_id=trace_id,
                    attributes={"file_format": ext.lstrip(".")},
                ),
            ):
                shutil.move(str(temp_raw_path), str(raw_dest))
                ingested = ingest_dataset_from_disk(
                    raw_dest,
                    filename,
                    canonical_dest,
                    declared_mime=declared_mime,
                    sheet_name=sheet_name,
                    progress_cb=progress_cb,
                )

                ingestion_meta = {
                    "validation": ingested.validation.to_dict(),
                    "plan": ingested.plan.to_dict(),
                    "warnings": ingested.warnings,
                    "delimiter": ingested.delimiter,
                    "sheet_names": ingested.sheet_names,
                    "json_structure": ingested.json_structure,
                }

                repo.create_session(
                    session_id,
                    b"",  # Stored safely on disk inside data/uploads/<owner>/<session_id>/
                    owner_id=owner_id,
                    original_raw_bytes=None,
                    filename=ingested.filename,
                    file_format=ingested.file_format,
                    file_size_bytes=ingested.size_bytes,
                    detected_encoding=ingested.detected_encoding,
                    sheet_name=ingested.selected_sheet,
                    row_count=ingested.row_count,
                    column_count=ingested.column_count,
                    processing_strategy=ingested.plan.strategy,
                    size_category=ingested.plan.size_category,
                    storage_mode="disk",
                    raw_file_path=to_relative_key(raw_dest),
                    canonical_file_path=to_relative_key(canonical_dest),
                    file_sha256=ingested.sha256,
                    ingestion_metadata=ingestion_meta,
                )

                record_pipeline_audit(
                    repo.db,
                    session_id=session_id,
                    owner_id=owner_id,
                    actor_id=owner_id,
                    trace_id=trace_id,
                    event_name="JOB_CREATED",
                    dataset_sha256=ingested.sha256,
                    summary={
                        "file_format": ingested.file_format,
                        "size_bytes": ingested.size_bytes,
                        "row_count": ingested.row_count,
                        "column_count": ingested.column_count,
                        "strategy": ingested.plan.strategy,
                    },
                )
                record_pipeline_metric(
                    repo.db,
                    event_type="upload_success",
                    session_id=session_id,
                    owner_id=owner_id,
                    trace_id=trace_id,
                    metadata={
                        "file_format": ingested.file_format,
                        "strategy": ingested.plan.strategy,
                    },
                )

            return {
                "session_id": session_id,
                "filename": ingested.filename,
                "format": ingested.file_format,
                "size_bytes": ingested.size_bytes,
                "row_count": ingested.row_count,
                "column_count": ingested.column_count,
                "encoding": ingested.detected_encoding,
                "delimiter": ingested.delimiter,
                "sheet_names": ingested.sheet_names,
                "selected_sheet": ingested.selected_sheet,
                "json_structure": ingested.json_structure,
                "schema": ingested.schema_summary,
                "preview_rows": ingested.preview_rows,
                "validation_status": ingested.validation_status,
                "sha256": ingested.sha256,
                "size_category": ingested.plan.size_category,
                "processing_strategy": ingested.plan.strategy,
                "strategy_label": ingested.plan.strategy_label,
                "estimated_memory_mb": round(
                    ingested.plan.estimated_memory_bytes / (1024 * 1024), 2
                ),
                "exact_metrics_supported": ingested.plan.exact_metrics_supported,
                "sampling_used": ingested.plan.sampling_used,
                "warnings": ingested.warnings,
                "rationale": ingested.plan.rationale,
                "hardware": ingested.plan.hardware.to_dict() if ingested.plan.hardware else None,
            }
        except Exception:
            delete_session_files(owner_id, session_id)
            raise

    @staticmethod
    def switch_excel_sheet(
        repo: SessionRepository, session_id: str, sheet_name: str
    ) -> dict[str, Any]:
        session = repo.get_session(session_id)
        if session.storage_mode == "disk":
            raw_path = repo.get_original_raw_path(session_id)
            session_dir = get_session_dir(session.owner_id, session_id)
            canonical_dest = session_dir / "original.csv"
            ingested = ingest_dataset_from_disk(
                raw_path,
                session.filename or "dataset.xlsx",
                canonical_dest,
                sheet_name=sheet_name,
            )
            repo.update_session_source(
                session_id,
                b"",
                sheet_name=ingested.selected_sheet,
                row_count=ingested.row_count,
                column_count=ingested.column_count,
                canonical_file_path=to_relative_key(canonical_dest),
            )
            return {
                "session_id": session_id,
                "filename": ingested.filename,
                "format": ingested.file_format,
                "row_count": ingested.row_count,
                "column_count": ingested.column_count,
                "encoding": ingested.detected_encoding,
                "sheet_names": ingested.sheet_names,
                "selected_sheet": ingested.selected_sheet,
                "json_structure": ingested.json_structure,
                "schema": ingested.schema_summary,
                "preview_rows": ingested.preview_rows,
                "validation_status": ingested.validation_status,
                "size_bytes": ingested.size_bytes,
                "size_category": ingested.plan.size_category,
                "processing_strategy": ingested.plan.strategy,
                "strategy_label": ingested.plan.strategy_label,
                "warnings": ingested.warnings,
            }

        raw_bytes = repo.get_original_raw(session_id)
        ingested_mem = ingest_dataset_bytes(
            raw_bytes,
            session.filename or "dataset.xlsx",
            sheet_name=sheet_name,
        )
        repo.update_session_source(
            session_id,
            ingested_mem.canonical_csv_bytes,
            sheet_name=ingested_mem.selected_sheet,
            row_count=len(ingested_mem.df),
            column_count=len(ingested_mem.df.columns),
        )
        return {
            "session_id": session_id,
            "filename": ingested_mem.filename,
            "format": ingested_mem.file_format,
            "row_count": len(ingested_mem.df),
            "column_count": len(ingested_mem.df.columns),
            "encoding": ingested_mem.detected_encoding,
            "sheet_names": ingested_mem.sheet_names,
            "selected_sheet": ingested_mem.selected_sheet,
            "schema": ingested_mem.schema_summary,
            "preview_rows": ingested_mem.preview_rows,
            "validation_status": ingested_mem.validation_status,
        }

    @staticmethod
    def analyze(
        repo: SessionRepository,
        session_id: str,
        *,
        progress_cb: Callable[[str, int, int | None, str], None] | None = None,
    ) -> dict[str, Any]:
        session = repo.get_session(session_id)
        with (
            trace_pipeline_operation(
                repo.db,
                operation_name="data_profiling",
                session_id=session_id,
                owner_id=session.owner_id,
                metadata={"row_count": session.row_count, "column_count": session.column_count},
            ) as trace_id,
            trace_pipeline_stage(
                repo.db,
                stage_name="data_profiling",
                session_id=session_id,
                trace_id=trace_id,
                attributes={"strategy": session.processing_strategy or "direct"},
            ),
        ):
            if _is_large_session(session):
                csv_path = repo.get_original_csv_path(session_id)
                stream_res = profile_csv_streaming(
                    csv_path,
                    chunk_size=int(
                        (session.ingestion_metadata or {}).get("plan", {}).get("chunk_size_rows")
                        or 50_000
                    ),
                    temp_dir=csv_path.parent,
                    progress_cb=progress_cb,
                )
                repo.update_report(session_id, "profiler_report", stream_res["profiler"])
                repo.update_report(session_id, "schema_report", stream_res["schema"])
                repo.update_report(session_id, "anomaly_report", stream_res["anomaly"])
                issues_cnt = (
                    len(stream_res["profiler"].get("problematic") or [])
                    + int(stream_res["anomaly"].get("total_outliers_found") or 0)
                    + int(
                        (stream_res["profiler"].get("duplicates") or {}).get("duplicate_row_count")
                        or 0
                    )
                )
                record_pipeline_audit(
                    repo.db,
                    session_id=session_id,
                    owner_id=session.owner_id,
                    actor_id=session.owner_id,
                    trace_id=trace_id,
                    event_name="PROFILING_COMPLETED",
                    dataset_sha256=session.file_sha256,
                    summary={"mode": "chunked_hybrid", "issues_detected": issues_cnt},
                )
                record_pipeline_metric(
                    repo.db,
                    event_type="profiling_completed",
                    session_id=session_id,
                    owner_id=session.owner_id,
                    trace_id=trace_id,
                    issues_detected=issues_cnt,
                )
                return {
                    "profiler": stream_res["profiler"],
                    "schema": stream_res["schema"],
                    "anomaly": stream_res["anomaly"],
                }

            if progress_cb:
                progress_cb(
                    "data_profiling", 0, session.row_count, "Running exact statistical profiler..."
                )
            df = _read_session_dataframe(repo, session_id, source="original")

            profiler = ProfilerAgent()
            profiler_dict = profiler.profile(df).model_dump()
            provenance = {
                "mode": "exact_full_scan",
                "total_rows_scanned": len(df),
                "sample_size": len(df),
                "sampling_method": "Full dataset scan (no sampling)",
                "exact_metrics": ["all"],
                "estimated_metrics": [],
                "limitations": "All reported profiling metrics were computed directly across 100% of rows.",
            }
            profiler_dict["metrics_provenance"] = provenance
            repo.update_report(session_id, "profiler_report", profiler_dict)

            schema = infer_schema(df)
            schema_report = SchemaValidator().validate(df, schema).model_dump()
            schema_report["metrics_provenance"] = provenance
            repo.update_report(session_id, "schema_report", schema_report)

            if progress_cb:
                progress_cb(
                    "statistical_analysis",
                    len(df),
                    len(df),
                    "Running anomaly detection & distributions...",
                )
            anomaly_report = AnomalyDetector().detect(df).model_dump()
            anomaly_report["metrics_provenance"] = provenance
            repo.update_report(session_id, "anomaly_report", anomaly_report)

            issues_cnt = (
                len(profiler_dict.get("problematic") or [])
                + int(anomaly_report.get("total_outliers_found") or 0)
                + int((profiler_dict.get("duplicates") or {}).get("duplicate_row_count") or 0)
            )
            record_pipeline_audit(
                repo.db,
                session_id=session_id,
                owner_id=session.owner_id,
                actor_id=session.owner_id,
                trace_id=trace_id,
                event_name="PROFILING_COMPLETED",
                dataset_sha256=session.file_sha256,
                summary={"mode": "exact_full_scan", "issues_detected": issues_cnt},
            )
            record_pipeline_metric(
                repo.db,
                event_type="profiling_completed",
                session_id=session_id,
                owner_id=session.owner_id,
                trace_id=trace_id,
                issues_detected=issues_cnt,
            )

            return {
                "profiler": profiler_dict,
                "schema": schema_report,
                "anomaly": anomaly_report,
            }

    @staticmethod
    def get_deep_diagnostics(repo: SessionRepository, session_id: str) -> dict[str, Any]:
        session = repo.get_session(session_id)
        if _is_large_session(session):
            df_sample = _read_session_dataframe(repo, session_id, source="original", nrows=20_000)
            diag = build_deep_diagnostics(df_sample)
            diag["metrics_provenance"] = {
                "mode": "reservoir_sample",
                "sample_size": len(df_sample),
                "total_rows": session.row_count,
                "limitations": f"Deep histograms and correlations computed on leading {len(df_sample):,} rows to preserve host memory.",
            }
            return diag
        df = _read_session_dataframe(repo, session_id, source="original")
        diag = build_deep_diagnostics(df)
        diag["metrics_provenance"] = {
            "mode": "exact_full_scan",
            "sample_size": len(df),
            "total_rows": len(df),
        }
        return diag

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
        session = repo.get_session(session_id)
        if session.storage_mode == "disk" and (
            _is_large_session(session) or (not column and not filter_mode)
        ):
            csv_path = (
                repo.get_cleaned_csv_path(session_id)
                if source == "cleaned"
                else repo.get_original_csv_path(session_id)
            )
            if not column and not filter_mode:
                # Fast bounded chunk scan up to offset + limit
                collected: list[pd.DataFrame] = []
                seen = 0
                cols: list[str] = []
                for chunk in pd.read_csv(csv_path, chunksize=max(5_000, limit), low_memory=False):
                    cols = [str(c) for c in chunk.columns]
                    chunk.columns = cols
                    end_seen = seen + len(chunk)
                    if end_seen > offset:
                        start_in_chunk = max(0, offset - seen)
                        need = (offset + limit) - max(seen, offset)
                        slice_df = chunk.iloc[start_in_chunk : start_in_chunk + need]
                        if not slice_df.empty:
                            collected.append(slice_df)
                    seen = end_seen
                    if seen >= offset + limit:
                        break
                joined = (
                    pd.concat(collected, ignore_index=True)
                    if collected
                    else pd.DataFrame(columns=cols)
                )
                total = (session.row_count or seen) if source == "original" else seen
                return {
                    "source": source,
                    "total_rows": total,
                    "columns": cols,
                    "rows": dataframe_preview_rows(joined, limit=limit, offset=0),
                }

        df = _read_session_dataframe(
            repo,
            session_id,
            source=source,
            nrows=50_000 if _is_large_session(session) else None,
        )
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
        session = repo.get_session(session_id)
        p_report = repo.get_report(session_id, "profiler_report")
        s_report = repo.get_report(session_id, "schema_report")
        a_report = repo.get_report(session_id, "anomaly_report")

        ai_settings = _load_ai_settings(repo)
        model_name = os.environ.get("LLM_MODEL_NAME") or str(
            ai_settings.get("model_name") or "qwen3:4b"
        )
        timeout_seconds = float(os.environ.get("LLM_TIMEOUT_SECONDS", "480.0"))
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

        with (
            trace_pipeline_operation(
                repo.db,
                operation_name="llm_reasoning",
                session_id=session_id,
                owner_id=session.owner_id,
                metadata={"model": model_name, "prompt_version": PROMPT_VERSION},
            ) as trace_id,
            trace_pipeline_stage(
                repo.db,
                stage_name="llm_reasoning",
                session_id=session_id,
                trace_id=trace_id,
                attributes={"model": model_name, "prompt_version": PROMPT_VERSION},
            ),
        ):
            strategy = strategist.generate_strategy(
                profiler_report_dict=compact_p,
                schema_report_dict=compact_s,
                anomaly_report_dict=compact_a,
            )

            for att in getattr(strategist, "last_attempts", []):
                record_llm_invocation(
                    repo.db,
                    component="strategist",
                    provider=config.provider,
                    model_name=model_name,
                    prompt_version=PROMPT_VERSION,
                    attempt=int(att.get("attempt", 1)),
                    status=str(att.get("status", "error")),
                    structured_valid=bool(att.get("structured_valid", False)),
                    latency_ms=float(att.get("latency_ms", 0.0)),
                    prompt_tokens=att.get("prompt_tokens"),
                    completion_tokens=att.get("completion_tokens"),
                    tokens_estimated=bool(att.get("tokens_estimated", True)),
                    error_category=att.get("error_category"),
                    session_id=session_id,
                    trace_id=trace_id,
                )

            if strategy.status == "error":
                raise RuntimeError(
                    f"LLM generation failed: {strategy.error_message or 'Unknown LLM error'}"
                )

            repo.update_report(session_id, "strategy_raw", strategy.model_dump())
            record_pipeline_audit(
                repo.db,
                session_id=session_id,
                owner_id=session.owner_id,
                actor_id=session.owner_id,
                trace_id=trace_id,
                event_name="RECOMMENDATIONS_GENERATED",
                dataset_sha256=session.file_sha256,
                summary={
                    "model": model_name,
                    "prompt_version": PROMPT_VERSION,
                    "action_count": len(strategy.actions),
                    "actions": [
                        {"column": a.column, "action": a.action.value} for a in strategy.actions
                    ],
                },
            )
            return strategy.model_dump()

    @staticmethod
    def preview_strategy(
        repo: SessionRepository,
        session_id: str,
        actions: list[dict[str, Any]],
        thresholds: SafetyThresholds | None = None,
    ) -> dict[str, Any]:
        session = repo.get_session(session_id)
        is_large = _is_large_session(session)
        df = _read_session_dataframe(
            repo,
            session_id,
            source="original",
            nrows=25_000 if is_large else None,
        )
        column_types = _column_types_for_session(repo, session_id, df)
        active_thresholds = thresholds or _load_safety_thresholds(repo)
        res = preview_strategy_impact(df, actions, column_types, thresholds=active_thresholds)
        if is_large:
            res["sampled"] = True
            res["sample_size"] = len(df)
        return res

    @staticmethod
    def validate_strategy(
        repo: SessionRepository,
        session_id: str,
        actions: list[dict[str, Any]],
        thresholds: SafetyThresholds | None = None,
    ) -> dict[str, Any]:
        session = repo.get_session(session_id)
        df_head = _read_session_dataframe(
            repo,
            session_id,
            source="original",
            nrows=2_000 if session.storage_mode == "disk" else None,
        )
        known_columns = set(df_head.columns)
        column_types = _column_types_for_session(repo, session_id, df_head)
        active_thresholds = thresholds or _load_safety_thresholds(repo)
        total_rows = session.row_count if session.row_count is not None else len(df_head)

        validator = StrategyValidator(
            known_columns=known_columns,
            column_types=column_types,
            total_row_count=total_rows,
            thresholds=active_thresholds,
        )

        raw_strategy = CleaningStrategy(actions=actions)
        with trace_pipeline_stage(
            repo.db,
            stage_name="policy_validation",
            session_id=session_id,
            attributes={"action_count": len(actions)},
        ) as _:
            validated = validator.validate(raw_strategy)
            repo.update_report(session_id, "strategy_validated", validated.model_dump())

            raw_proposed = len((session.strategy_raw or {}).get("actions") or []) or len(actions)
            rejected_cnt = (
                max(0, raw_proposed - len(actions)) if validated.is_valid else len(actions)
            )
            accepted_cnt = len(actions) if validated.is_valid else 0

            record_pipeline_metric(
                repo.db,
                event_type="recommendation_summary",
                session_id=session_id,
                owner_id=session.owner_id,
                recs_proposed=raw_proposed,
                recs_accepted=accepted_cnt,
                recs_rejected=rejected_cnt,
            )
            record_pipeline_audit(
                repo.db,
                session_id=session_id,
                owner_id=session.owner_id,
                actor_id=session.owner_id,
                event_name="HUMAN_APPROVAL" if validated.is_valid else "HUMAN_REJECTION",
                dataset_sha256=session.file_sha256,
                summary={
                    "is_valid": validated.is_valid,
                    "approved_actions": len(actions),
                    "violation_count": len(validated.violations),
                },
            )

            if not validated.is_valid:
                raise ValueError(json.dumps([v.model_dump() for v in validated.violations]))

            return validated.model_dump()

    @staticmethod
    def execute_strategy(
        repo: SessionRepository,
        session_id: str,
        *,
        cancel_event: threading.Event | None = None,
        progress_cb: Callable[[str, int, int | None, str], None] | None = None,
    ) -> dict[str, Any]:
        session = repo.get_session(session_id)
        validated_dict = repo.get_report(session_id, "strategy_validated")
        validated = ValidatedCleaningStrategy(**validated_dict)

        if not validated.is_valid:
            raise ValueError("Cannot execute an invalid strategy.")

        active_thresholds = _load_safety_thresholds(repo)

        with (
            trace_pipeline_operation(
                repo.db,
                operation_name="transformation_execution",
                session_id=session_id,
                owner_id=session.owner_id,
                metadata={"action_count": len(validated.actions)},
            ) as trace_id,
            trace_pipeline_stage(
                repo.db,
                stage_name="transformation_execution",
                session_id=session_id,
                trace_id=trace_id,
                attributes={"action_count": len(validated.actions)},
            ),
        ):
            if session.storage_mode == "disk":
                orig_path = repo.get_original_csv_path(session_id)
                cleaned_path = orig_path.parent / "cleaned.csv"

                if _is_large_session(session):
                    result = execute_cleaning_streaming(
                        orig_path,
                        cleaned_path,
                        validated,
                        chunk_size=int(
                            (session.ingestion_metadata or {})
                            .get("plan", {})
                            .get("chunk_size_rows")
                            or 50_000
                        ),
                        max_row_drop_pct=active_thresholds.max_row_drop_percentage,
                        temp_dir=orig_path.parent,
                        cancel_event=cancel_event,
                        progress_cb=progress_cb,
                    )
                else:
                    if progress_cb:
                        progress_cb(
                            "cleaning_execution",
                            0,
                            session.row_count,
                            "Applying deterministic cleaning operations...",
                        )
                    df = _read_session_dataframe(repo, session_id, source="original")
                    executor = ExecutorAgent()
                    cleaned_df, result = executor.execute(df, validated)
                    tmp_out = cleaned_path.with_name(f"cleaned.{uuid.uuid4().hex[:8]}.tmp")
                    try:
                        cleaned_df.to_csv(tmp_out, index=False)
                        os.replace(tmp_out, cleaned_path)
                    except Exception:
                        tmp_out.unlink(missing_ok=True)
                        raise

                repo.save_cleaned_file(session_id, to_relative_key(cleaned_path))
                repo.update_report(session_id, "execution_result", result.model_dump())
            else:
                csv_bytes = repo.get_original_csv(session_id)
                df = _safe_read_csv(csv_bytes)

                executor = ExecutorAgent()
                cleaned_df, result = executor.execute(df, validated)

                buf = io.BytesIO()
                cleaned_df.to_csv(buf, index=False)
                repo.save_cleaned_csv(session_id, buf.getvalue())

                repo.update_report(session_id, "execution_result", result.model_dump())

            record_pipeline_audit(
                repo.db,
                session_id=session_id,
                owner_id=session.owner_id,
                actor_id=session.owner_id,
                trace_id=trace_id,
                event_name="EXECUTION_COMPLETED",
                dataset_sha256=session.file_sha256,
                summary={
                    "run_id": result.run_id,
                    "rows_before": result.total_rows_before,
                    "rows_after": result.total_rows_after,
                    "successful_actions": result.successful_actions,
                    "failed_actions": result.failed_actions,
                },
            )
            return result.model_dump()

    @staticmethod
    def validate_quality(
        repo: SessionRepository,
        session_id: str,
        *,
        progress_cb: Callable[[str, int, int | None, str], None] | None = None,
    ) -> dict[str, Any]:
        session = repo.get_session(session_id)
        if progress_cb:
            progress_cb(
                "verification",
                0,
                session.row_count,
                "Verifying before/after metrics & quality score...",
            )

        with trace_pipeline_stage(
            repo.db,
            stage_name="output_verification",
            session_id=session_id,
        ) as span_id:
            if _is_large_session(session):
                orig_path = repo.get_original_csv_path(session_id)
                cleaned_path = repo.get_cleaned_csv_path(session_id)
                payload = assess_quality_streaming(
                    orig_path,
                    cleaned_path,
                    chunk_size=int(
                        (session.ingestion_metadata or {}).get("plan", {}).get("chunk_size_rows")
                        or 50_000
                    ),
                    temp_dir=orig_path.parent,
                )
            else:
                df_before = _read_session_dataframe(repo, session_id, source="original")
                df_after = _read_session_dataframe(repo, session_id, source="cleaned")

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

            record_pipeline_audit(
                repo.db,
                session_id=session_id,
                owner_id=session.owner_id,
                actor_id=session.owner_id,
                event_name="VERIFICATION_COMPLETED",
                dataset_sha256=session.file_sha256,
                summary={
                    "quality_before": payload.get("quality_score_before"),
                    "quality_after": payload.get("quality_score_after"),
                    "is_successful": payload.get("is_successful"),
                },
            )
            if not payload.get("is_successful"):
                record_pipeline_metric(
                    repo.db,
                    event_type="verification_failed",
                    session_id=session_id,
                    owner_id=session.owner_id,
                    quality_before=payload.get("quality_score_before"),
                    quality_after=payload.get("quality_score_after"),
                )

            return payload
