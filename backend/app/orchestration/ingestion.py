"""
Multi-Format Dataset Ingestion
──────────────────────────────
Parses CSV, Excel (.xlsx, .xls), and JSON uploads with strict safety bounds,
encoding validation, Excel sheet inspection, JSON structure detection, and
immutable canonical CSV serialization for downstream deterministic agents.
"""

from __future__ import annotations

import csv
import io
import json
import shutil
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import openpyxl
import pandas as pd

try:
    import orjson
except ImportError:  # pragma: no cover
    orjson = None  # type: ignore[assignment]

try:
    import pyarrow.csv as pacsv
except ImportError:  # pragma: no cover
    pacsv = None  # type: ignore[assignment]

from app.orchestration.file_validation import (
    ValidationResult,
    sanitize_filename,
    validate_uploaded_file,
)
from app.orchestration.quantization import quantize_dataframe
from app.orchestration.strategy_selector import (
    FORMAT_MAX_BYTES,
    ProcessingPlan,
    select_processing_strategy,
)

MAX_UPLOAD_ROWS = 500_000
MAX_UPLOAD_COLUMNS = 500
MAX_UPLOAD_BYTES = FORMAT_MAX_BYTES["csv"]  # Configurable (default 1024 MB for streaming CSV)

SUPPORTED_EXTENSIONS = {".csv", ".xlsx", ".xls", ".json"}


class IngestionValidationError(ValueError):
    """Raised when uploaded content fails security or format validation."""

    def __init__(self, code: str, message: str, validation: dict[str, Any] | None = None):
        super().__init__(message)
        self.code = code
        self.validation = validation or {}


class IngestionCapacityError(ValueError):
    """Raised when file size or memory requirements exceed safe processing limits."""

    def __init__(self, message: str, plan: dict[str, Any] | None = None):
        super().__init__(message)
        self.plan = plan or {}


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


@dataclass
class DiskIngestedDataset:
    filename: str
    file_format: str
    size_bytes: int
    row_count: int
    column_count: int
    detected_encoding: str
    delimiter: str | None
    sheet_names: list[str]
    selected_sheet: str | None
    json_structure: str | None
    schema_summary: list[dict[str, Any]]
    preview_rows: list[dict[str, Any]]
    validation_status: str
    sha256: str
    validation: ValidationResult
    plan: ProcessingPlan
    canonical_csv_path: Path
    warnings: list[str] = field(default_factory=list)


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


def dataframe_preview_rows(
    df: pd.DataFrame, limit: int = 25, offset: int = 0
) -> list[dict[str, Any]]:
    """Return JSON-safe preview records from *df*."""
    if df.empty or offset >= len(df):
        return []
    slice_df = df.iloc[offset : offset + limit]
    records: list[dict[str, Any]] = []
    for idx, row in slice_df.iterrows():
        rec: dict[str, Any] = {
            "__row_index__": int(idx) if isinstance(idx, (int, np.integer)) else str(idx)
        }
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
        # Check wrapped array keys BEFORE columnar_dict so single-key {"records": [{...}]} flattens cleanly
        for key in ("data", "records", "rows", "items", "results"):
            val = parsed.get(key)
            if isinstance(val, list) and (
                len(parsed) == 1 or any(isinstance(el, dict) for el in val[:10])
            ):
                return pd.json_normalize(val), encoding, f"wrapped_array:{key}"
        values = list(parsed.values())
        if values and all(isinstance(v, list) for v in values):
            lengths = {len(v) for v in values}
            if len(lengths) == 1:
                return pd.DataFrame(parsed), encoding, "columnar_dict"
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


def _stream_csv_to_canonical_utf8(
    raw_path: Path,
    canonical_out: Path,
    *,
    encoding: str,
    delimiter: str,
) -> None:
    """Convert non-UTF8 or non-comma CSVs chunk-by-chunk into standard UTF-8 comma CSV."""
    if encoding in ("utf-8", "utf-8-sig") and delimiter == ",":
        if raw_path.resolve() == canonical_out.resolve():
            return
        shutil.copyfile(raw_path, canonical_out)
        return

    wrote_header = False
    for chunk in pd.read_csv(
        raw_path,
        encoding=encoding,
        sep=delimiter,
        chunksize=50_000,
        low_memory=False,
    ):
        chunk.columns = [str(c) for c in chunk.columns]
        chunk.to_csv(
            canonical_out,
            mode="w" if not wrote_header else "a",
            index=False,
            header=not wrote_header,
        )
        wrote_header = True
    if not wrote_header:
        pd.DataFrame().to_csv(canonical_out, index=False)


def _stream_xlsx_to_canonical_csv(
    raw_path: Path,
    canonical_out: Path,
    *,
    sheet_name: str,
) -> None:
    """Stream .xlsx worksheet rows via openpyxl(read_only=True) directly into CSV."""
    wb = openpyxl.load_workbook(raw_path, read_only=True, data_only=True)
    try:
        if sheet_name not in wb.sheetnames:
            raise ValueError(
                f"Sheet '{sheet_name}' not found. Available sheets: {', '.join(wb.sheetnames)}"
            )
        ws = wb[sheet_name]
        rows_iter = ws.iter_rows(values_only=True)

        header: list[str] | None = None
        for row in rows_iter:
            if row and any(cell is not None and str(cell).strip() != "" for cell in row):
                header = [
                    str(c).strip()
                    if (c is not None and str(c).strip() != "")
                    else f"column_{idx + 1}"
                    for idx, c in enumerate(row)
                ]
                break

        if not header:
            raise ValueError(f"Worksheet '{sheet_name}' contains no readable headers or rows.")

        num_cols = len(header)
        with open(canonical_out, "w", encoding="utf-8", newline="") as out_fh:
            writer = csv.writer(out_fh)
            writer.writerow(header)
            for row in rows_iter:
                if row is None or not any(
                    cell is not None and str(cell).strip() != "" for cell in row
                ):
                    continue
                normalized = list(row[:num_cols])
                if len(normalized) < num_cols:
                    normalized.extend([None] * (num_cols - len(normalized)))
                writer.writerow(normalized)
    finally:
        wb.close()


def _convert_xls_to_canonical_csv(
    raw_path: Path,
    canonical_out: Path,
    validation: ValidationResult,
    *,
    sheet_name: str,
) -> None:
    if validation.xls_kind in ("html_table", "spreadsheet_xml"):
        raw_text = raw_path.read_text(
            encoding=validation.detected_encoding or "utf-8", errors="replace"
        )
        if validation.xls_kind == "html_table":
            tables = pd.read_html(io.StringIO(raw_text))
            if not tables:
                raise ValueError("No readable HTML table found in .xls file.")
            df = tables[0]
        else:
            df = pd.read_xml(io.StringIO(raw_text))
        df.columns = [str(c) for c in df.columns]
        df.to_csv(canonical_out, index=False)
        return

    # OLE2 BIFF workbook via xlrd
    import xlrd  # type: ignore[import-not-found]

    excel_file = pd.ExcelFile(raw_path, engine="xlrd")
    sheets = [str(s) for s in excel_file.sheet_names]
    target = sheet_name if sheet_name in sheets else sheets[0]
    df = excel_file.parse(target)
    df.columns = [str(c) for c in df.columns]
    df.to_csv(canonical_out, index=False)


def _convert_json_to_canonical_csv(
    raw_path: Path,
    canonical_out: Path,
    validation: ValidationResult,
) -> None:
    encoding = validation.detected_encoding or "utf-8"
    if validation.json_structure == "ndjson":
        # Stream NDJSON in 5,000-line batches to avoid DOM bloat
        batch: list[dict[str, Any]] = []
        columns_seen: list[str] = []
        wrote_header = False

        def _flush_batch(items: list[dict[str, Any]], first_write: bool) -> None:
            nonlocal columns_seen
            norm = pd.json_normalize(items)
            norm.columns = [str(c) for c in norm.columns]
            if first_write:
                columns_seen = list(norm.columns)
            else:
                for col in columns_seen:
                    if col not in norm.columns:
                        norm[col] = None
                norm = norm.reindex(columns=columns_seen)
            norm.to_csv(
                canonical_out,
                mode="w" if first_write else "a",
                index=False,
                header=first_write,
            )

        with open(raw_path, "r", encoding=encoding) as fh:
            for line in fh:
                ln = line.strip()
                if not ln:
                    continue
                obj = orjson.loads(ln) if orjson else json.loads(ln)
                batch.append(obj if isinstance(obj, dict) else {"value": obj})
                if len(batch) >= 5_000:
                    _flush_batch(batch, not wrote_header)
                    wrote_header = True
                    batch.clear()
        if batch:
            _flush_batch(batch, not wrote_header)
            wrote_header = True
        if not wrote_header:
            raise ValueError("NDJSON file contains no records.")
        return

    raw_bytes = raw_path.read_bytes()
    df, _, _ = _parse_json_bytes(raw_bytes)
    df.columns = [str(c) for c in df.columns]
    df.to_csv(canonical_out, index=False)


def _count_csv_rows_fast(csv_path: Path) -> int:
    """Count data rows cleanly using Python csv header + 1 MiB newline pass."""
    newlines = 0
    ends_with_nl = True
    with open(csv_path, "rb") as fh:
        while buf := fh.read(1024 * 1024):
            newlines += buf.count(b"\n")
            ends_with_nl = buf.endswith(b"\n")
    if newlines == 0:
        return 0
    total_lines = newlines if ends_with_nl else newlines + 1
    return max(0, total_lines - 1)


def ingest_dataset_from_disk(
    raw_path: Path,
    filename: str,
    canonical_csv_out: Path,
    *,
    declared_mime: str | None = None,
    sheet_name: str | None = None,
    progress_cb: Callable[[str, int, int | None, str], None] | None = None,
) -> DiskIngestedDataset:
    """
    Validate, classify, convert to canonical UTF-8 CSV, and build bounded schema/preview
    directly from disk storage without loading huge files into RAM.
    """
    safe_name = sanitize_filename(filename)

    if progress_cb:
        progress_cb("file_validation", 0, None, f"Validating {safe_name}...")

    validation = validate_uploaded_file(
        raw_path, safe_name, declared_mime=declared_mime, compute_hash=True
    )
    if not validation.valid:
        raise IngestionValidationError(
            validation.rejection_code or "validation_failed",
            validation.rejection_reason or "Uploaded file failed validation.",
            validation.to_dict(),
        )

    plan = select_processing_strategy(
        file_format=validation.file_format,
        file_size_bytes=validation.size_bytes,
        storage_path=canonical_csv_out.parent,
    )
    if not plan.allowed:
        raise IngestionCapacityError(
            plan.rejection_reason or "File exceeds safe processing capacity.",
            plan.to_dict(),
        )

    selected_sheet: str | None = None
    if validation.file_format in ("xlsx", "xls"):
        selected_sheet = (
            sheet_name if sheet_name in validation.sheet_names else validation.sheet_names[0]
        )
        if sheet_name and sheet_name not in validation.sheet_names:
            raise ValueError(
                f"Sheet '{sheet_name}' not found. Available sheets: {', '.join(validation.sheet_names)}"
            )

    if progress_cb:
        progress_cb(
            "schema_detection",
            0,
            None,
            f"Normalizing {validation.file_format.upper()} & inferring schema...",
        )

    if validation.file_format == "csv":
        _stream_csv_to_canonical_utf8(
            raw_path,
            canonical_csv_out,
            encoding=validation.detected_encoding,
            delimiter=validation.delimiter or ",",
        )
    elif validation.file_format == "xlsx":
        _stream_xlsx_to_canonical_csv(
            raw_path, canonical_csv_out, sheet_name=selected_sheet or validation.sheet_names[0]
        )
    elif validation.file_format == "xls":
        _convert_xls_to_canonical_csv(
            raw_path, canonical_csv_out, validation, sheet_name=selected_sheet or "Sheet1"
        )
    elif validation.file_format == "json":
        _convert_json_to_canonical_csv(raw_path, canonical_csv_out, validation)

    # Read bounded or direct DataFrame depending on strategy
    if plan.strategy == "direct":
        df = pd.read_csv(canonical_csv_out, low_memory=False)
        df.columns = [str(c) for c in df.columns]
        if len(df.columns) == 0:
            raise ValueError("Dataset contains no columns.")
        row_count = len(df)
        col_count = len(df.columns)
        schema_summary = build_schema_summary(df)
        preview_rows = dataframe_preview_rows(df, limit=25)
    elif plan.strategy == "memory_aware":
        # Use PyArrow C++ CSV engine for ~3x faster parsing and lower transient memory
        if pacsv is not None:
            table = pacsv.read_csv(str(canonical_csv_out))
            df = table.to_pandas(types_mapper=None)
            del table
        else:
            df = pd.read_csv(canonical_csv_out, low_memory=False)
        df, _ = quantize_dataframe(df, float_downcast=False)
        df.columns = [str(c) for c in df.columns]
        if len(df.columns) == 0:
            raise ValueError("Dataset contains no columns.")
        row_count = len(df)
        col_count = len(df.columns)
        schema_summary = build_schema_summary(df)
        preview_rows = dataframe_preview_rows(df, limit=25)
    else:
        # Chunked / Streaming strategy: infer schema on leading 50,000 rows + exact disk row count
        sample_df = pd.read_csv(canonical_csv_out, nrows=50_000, low_memory=False)
        sample_df.columns = [str(c) for c in sample_df.columns]
        if len(sample_df.columns) == 0:
            raise ValueError("Dataset contains no columns.")
        row_count = _count_csv_rows_fast(canonical_csv_out)
        col_count = len(sample_df.columns)
        schema_summary = build_schema_summary(sample_df)
        preview_rows = dataframe_preview_rows(sample_df, limit=25)

    combined_warnings = list(dict.fromkeys([*validation.warnings, *plan.warnings]))

    return DiskIngestedDataset(
        filename=safe_name,
        file_format=validation.file_format,
        size_bytes=validation.size_bytes,
        row_count=row_count,
        column_count=col_count,
        detected_encoding=validation.detected_encoding,
        delimiter=validation.delimiter,
        sheet_names=validation.sheet_names,
        selected_sheet=selected_sheet,
        json_structure=validation.json_structure,
        schema_summary=schema_summary,
        preview_rows=preview_rows,
        validation_status="valid",
        sha256=validation.sha256 or "",
        validation=validation,
        plan=plan,
        canonical_csv_path=canonical_csv_out,
        warnings=combined_warnings,
    )
