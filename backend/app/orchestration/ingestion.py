"""
Multi-Format Dataset Ingestion
──────────────────────────────
Parses CSV, Excel (.xlsx, .xls), and JSON uploads with strict safety bounds,
encoding validation, Excel sheet inspection, JSON structure detection, and
immutable canonical CSV serialization for downstream deterministic agents.
"""

from __future__ import annotations

import io
import json
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

MAX_UPLOAD_ROWS = 500_000
MAX_UPLOAD_COLUMNS = 200
MAX_UPLOAD_BYTES = 50 * 1024 * 1024  # 50 MB

SUPPORTED_EXTENSIONS = {".csv", ".xlsx", ".xls", ".json"}


@dataclass
class IngestedDataset:
    df: pd.DataFrame
    canonical_csv_bytes: bytes
    filename: str
    file_format: str
    size_bytes: int
    detected_encoding: str
    sheet_names: list[str]
    selected_sheet: str | None
    json_structure: str | None
    schema_summary: list[dict[str, Any]]
    preview_rows: list[dict[str, Any]]
    validation_status: str


def _enforce_bounds(df: pd.DataFrame) -> None:
    if len(df) > MAX_UPLOAD_ROWS:
        raise ValueError(
            f"Dataset has {len(df):,} rows, exceeding the maximum of {MAX_UPLOAD_ROWS:,}."
        )
    if len(df.columns) > MAX_UPLOAD_COLUMNS:
        raise ValueError(
            f"Dataset has {len(df.columns)} columns, exceeding the maximum of {MAX_UPLOAD_COLUMNS}."
        )
    if len(df.columns) == 0:
        raise ValueError("Dataset contains no columns.")


def _json_safe_value(val: Any) -> Any:
    if val is None:
        return None
    if isinstance(val, float) and (np.isnan(val) or np.isinf(val)):
        return None
    try:
        if pd.isna(val):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(val, (np.integer,)):
        return int(val)
    if isinstance(val, (np.floating,)):
        f = float(val)
        return None if (np.isnan(f) or np.isinf(f)) else f
    if isinstance(val, (np.bool_,)):
        return bool(val)
    if isinstance(val, pd.Timestamp):
        return val.isoformat()
    return val


def dataframe_preview_rows(df: pd.DataFrame, limit: int = 25, offset: int = 0) -> list[dict[str, Any]]:
    """Return JSON-safe preview records from *df*."""
    if df.empty or offset >= len(df):
        return []
    slice_df = df.iloc[offset : offset + limit]
    records: list[dict[str, Any]] = []
    for idx, row in slice_df.iterrows():
        rec: dict[str, Any] = {"__row_index__": int(idx) if isinstance(idx, (int, np.integer)) else str(idx)}
        for col in slice_df.columns:
            rec[str(col)] = _json_safe_value(row[col])
        records.append(rec)
    return records


def build_schema_summary(df: pd.DataFrame) -> list[dict[str, Any]]:
    summary: list[dict[str, Any]] = []
    for col in df.columns:
        series = df[col]
        null_count = int(series.isna().sum())
        summary.append(
            {
                "column": str(col),
                "dtype": str(series.dtype),
                "nullable": null_count > 0,
                "null_count": null_count,
                "unique_count": int(series.nunique(dropna=True)),
            }
        )
    return summary


def detect_csv_encoding(raw_bytes: bytes) -> str:
    """Validate UTF-8 compatibility (strictly rejecting binary payloads)."""
    if raw_bytes.startswith(b"\xef\xbb\xbf"):
        raw_bytes.decode("utf-8-sig", errors="strict")
        return "utf-8-sig"
    raw_bytes.decode("utf-8", errors="strict")
    return "utf-8"


def _parse_json_bytes(raw_bytes: bytes) -> tuple[pd.DataFrame, str, str]:
    encoding = detect_csv_encoding(raw_bytes)
    text = raw_bytes.decode(encoding).strip()
    if not text:
        raise ValueError("JSON file is empty.")

    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        # Try NDJSON (newline-delimited JSON)
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        try:
            records = [json.loads(ln) for ln in lines]
            df = pd.json_normalize(records)
            return df, encoding, "ndjson"
        except Exception as exc:
            raise ValueError(f"Invalid JSON structure: {exc}") from exc

    if isinstance(parsed, list):
        if len(parsed) == 0:
            return pd.DataFrame(), encoding, "records_array"
        if all(isinstance(item, dict) for item in parsed):
            return pd.json_normalize(parsed), encoding, "records_array"
        return pd.DataFrame({"value": parsed}), encoding, "primitive_array"

    if isinstance(parsed, dict):
        # Check if columnar dict {col: [vals...]} or nested object with data array
        values = list(parsed.values())
        if values and all(isinstance(v, list) for v in values):
            lengths = {len(v) for v in values}
            if len(lengths) == 1:
                return pd.DataFrame(parsed), encoding, "columnar_dict"
        for key in ("data", "records", "rows", "items", "results"):
            if isinstance(parsed.get(key), list):
                return pd.json_normalize(parsed[key]), encoding, f"wrapped_array:{key}"
        return pd.json_normalize([parsed]), encoding, "nested_object"

    raise ValueError("Unsupported JSON root type; expected array of objects or columnar object.")


def ingest_dataset_bytes(
    raw_bytes: bytes,
    filename: str,
    *,
    sheet_name: str | None = None,
) -> IngestedDataset:
    """Parse uploaded bytes (CSV, XLSX, XLS, or JSON) into a validated DataFrame and metadata."""
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise ValueError(
            f"File too large ({len(raw_bytes):,} bytes). Maximum is {MAX_UPLOAD_BYTES:,} bytes."
        )

    lower_name = (filename or "").lower()
    ext = ""
    for candidate in SUPPORTED_EXTENSIONS:
        if lower_name.endswith(candidate):
            ext = candidate
            break
    if not ext:
        raise ValueError(
            "Unsupported file format. Supported formats: CSV (.csv), Excel (.xlsx, .xls), JSON (.json)."
        )

    sheet_names: list[str] = []
    selected_sheet: str | None = None
    json_structure: str | None = None
    detected_encoding = "binary"

    if ext == ".csv":
        try:
            detected_encoding = detect_csv_encoding(raw_bytes[:4096])
            # Also verify full buffer is valid UTF-8 so malformed bytes anywhere are caught cleanly
            detect_csv_encoding(raw_bytes)
        except UnicodeDecodeError as exc:
            raise ValueError("File does not appear to be a valid UTF-8 CSV.") from exc

        try:
            df = pd.read_csv(io.BytesIO(raw_bytes))
        except Exception as exc:
            raise ValueError(f"Failed to parse CSV: {exc}") from exc
        file_format = "csv"

    elif ext in (".xlsx", ".xls"):
        engine = "openpyxl" if ext == ".xlsx" else None
        try:
            excel_file = pd.ExcelFile(io.BytesIO(raw_bytes), engine=engine)
            sheet_names = [str(s) for s in excel_file.sheet_names]
            if not sheet_names:
                raise ValueError("Excel workbook contains no sheets.")
            selected_sheet = sheet_name if sheet_name in sheet_names else sheet_names[0]
            if sheet_name and sheet_name not in sheet_names:
                raise ValueError(
                    f"Sheet '{sheet_name}' not found. Available sheets: {', '.join(sheet_names)}"
                )
            df = excel_file.parse(selected_sheet)
        except ImportError as exc:
            raise ValueError(
                f"Excel engine unavailable for {ext} files. Please convert to .xlsx or .csv."
            ) from exc
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError(f"Failed to parse Excel workbook: {exc}") from exc
        file_format = ext.lstrip(".")

    else:  # .json
        try:
            df, detected_encoding, json_structure = _parse_json_bytes(raw_bytes)
        except UnicodeDecodeError as exc:
            raise ValueError("File does not appear to be a valid UTF-8 JSON file.") from exc
        file_format = "json"

    # Normalize column names to strings
    df.columns = [str(c) for c in df.columns]
    _enforce_bounds(df)

    # Produce canonical UTF-8 CSV bytes for deterministic downstream agents
    if ext == ".csv":
        canonical_csv_bytes = raw_bytes
    else:
        buf = io.BytesIO()
        df.to_csv(buf, index=False)
        canonical_csv_bytes = buf.getvalue()

    return IngestedDataset(
        df=df,
        canonical_csv_bytes=canonical_csv_bytes,
        filename=filename,
        file_format=file_format,
        size_bytes=len(raw_bytes),
        detected_encoding=detected_encoding,
        sheet_names=sheet_names,
        selected_sheet=selected_sheet,
        json_structure=json_structure,
        schema_summary=build_schema_summary(df),
        preview_rows=dataframe_preview_rows(df, limit=25),
        validation_status="valid",
    )

