"""
Defense-in-Depth File Format & Security Validator
────────────────────────────────────────────────
Validates uploaded datasets BEFORE downstream parsing or persistence:
- Extension + filename traversal checks
- Executable / polyglot magic-byte rejection (PE, ELF, Mach-O, PDF, shebang scripts)
- XLSX Zip-bomb (uncompressed size & compression ratio) and VBA macro blocking
- XLS OLE2 / SpreadsheetML validation
- CSV encoding detection (charset-normalizer + BOM) & delimiter sniffing
- JSON / NDJSON structure & nesting-depth detection without blind silent truncation
"""

from __future__ import annotations

import csv
import hashlib
import importlib.util
import io
import json
import os
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import openpyxl
from charset_normalizer import from_bytes

try:
    import orjson
except ImportError:  # pragma: no cover
    orjson = None  # type: ignore[assignment]


SUPPORTED_EXTENSIONS = (".csv", ".xlsx", ".xls", ".json")

# Security & parser limits (configurable via environment)
MAX_XLSX_UNCOMPRESSED_BYTES = int(
    os.getenv("AGENTICDATA_MAX_XLSX_UNCOMPRESSED_BYTES", str(1024 * 1024 * 1024))
)
MAX_XLSX_COMPRESSION_RATIO = float(os.getenv("AGENTICDATA_MAX_XLSX_RATIO", "100.0"))
MIN_BOMB_CHECK_BYTES = 5 * 1024 * 1024  # Only trigger ratio heuristic above 5 MB uncompressed
MAX_CSV_COLUMNS_HARD = int(os.getenv("AGENTICDATA_MAX_COLUMNS", "500"))
MAX_XLSX_SHEETS = int(os.getenv("AGENTICDATA_MAX_SHEETS", "50"))

_DANGEROUS_MAGIC_PREFIXES: tuple[tuple[bytes, str], ...] = (
    (b"MZ", "Windows/DOS executable (MZ)"),
    (b"\x7fELF", "Linux ELF executable"),
    (b"\xca\xfe\xba\xbe", "Mach-O universal binary / Java class"),
    (b"\xcf\xfa\xed\xfe", "Mach-O binary"),
    (b"\xfe\xed\xfa\xce", "Mach-O binary"),
    (b"\xfe\xed\xfa\xcf", "Mach-O binary"),
    (b"%PDF-", "PDF document"),
    (b"#!", "Executable shell/script file"),
    (b"Rar!", "RAR archive"),
    (b"7z\xbc\xaf\x27\x1c", "7-Zip archive"),
    (b"\x1f\x8b\x08", "GZIP compressed stream"),
)

_OLE2_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_ZIP_MAGIC = b"PK\x03\x04"

_ALLOWED_MIME_HINTS: dict[str, set[str]] = {
    ".csv": {
        "text/csv",
        "text/plain",
        "application/csv",
        "application/vnd.ms-excel",  # Common Windows browser MIME for .csv
        "application/octet-stream",
        "",
    },
    ".xlsx": {
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/zip",
        "application/octet-stream",
        "",
    },
    ".xls": {
        "application/vnd.ms-excel",
        "application/msexcel",
        "application/x-msexcel",
        "application/xml",
        "text/xml",
        "text/html",
        "application/octet-stream",
        "",
    },
    ".json": {
        "application/json",
        "text/json",
        "text/plain",
        "application/x-ndjson",
        "application/jsonl",
        "application/octet-stream",
        "",
    },
}


@dataclass
class ValidationResult:
    valid: bool
    file_format: str
    extension: str
    size_bytes: int
    detected_encoding: str = "utf-8"
    delimiter: str | None = None
    sheet_names: list[str] = field(default_factory=list)
    xls_kind: str | None = None  # "biff_ole2" | "spreadsheet_xml" | "html_table"
    json_structure: str | None = None
    json_max_depth: int = 0
    sha256: str | None = None
    warnings: list[str] = field(default_factory=list)
    rejection_code: str | None = None
    rejection_reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "file_format": self.file_format,
            "extension": self.extension,
            "size_bytes": self.size_bytes,
            "detected_encoding": self.detected_encoding,
            "delimiter": self.delimiter,
            "sheet_names": self.sheet_names,
            "xls_kind": self.xls_kind,
            "json_structure": self.json_structure,
            "json_max_depth": self.json_max_depth,
            "sha256": self.sha256,
            "warnings": self.warnings,
            "rejection_code": self.rejection_code,
            "rejection_reason": self.rejection_reason,
        }


def sanitize_filename(filename: str) -> str:
    """Strip directory traversal components and control characters safely."""
    raw = (filename or "dataset").replace("\\", "/").split("/")[-1]
    cleaned = "".join(ch for ch in raw if ch >= " " and ch not in '<>:"/|?*')
    cleaned = cleaned.strip().lstrip(".")
    return cleaned or "dataset.csv"


def compute_file_sha256(file_path: Path) -> str:
    digest = hashlib.sha256()
    with open(file_path, "rb") as fh:
        while chunk := fh.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def detect_encoding_from_sample(sample: bytes) -> str:
    """Detect encoding with BOM awareness + charset_normalizer fallback."""
    if not sample:
        return "utf-8"
    if sample.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    if sample.startswith(b"\xff\xfe"):
        return "utf-16-le"
    if sample.startswith(b"\xfe\xff"):
        return "utf-16-be"

    # Try strict UTF-8 first on sample (ignoring trailing partial multi-byte char)
    for trim in range(min(4, len(sample)) + 1):
        try:
            slice_bytes = sample if trim == 0 else sample[:-trim]
            slice_bytes.decode("utf-8", errors="strict")
            if b"\x00" in slice_bytes:
                raise ValueError("NUL bytes detected in text stream")
            return "utf-8"
        except UnicodeDecodeError:
            continue

    # Reject raw binary / undefined C1 control bytes that masquerade as single-byte encodings
    head_probe = sample[:8192]
    binary_ctrl = sum(
        1
        for b in head_probe
        if b < 9 or (14 <= b < 32) or b in (0x7F, 0x81, 0x8D, 0x8F, 0x90, 0x9D)
    )
    if binary_ctrl > 0:
        raise ValueError("Payload is not a valid UTF-8 CSV (binary control bytes detected).")
    non_ascii = sum(1 for b in head_probe if b >= 0x80)
    if head_probe and (non_ascii / len(head_probe)) > 0.30 and b"\n" not in head_probe:
        raise ValueError(
            "Payload is not a valid UTF-8 CSV (excessive non-ASCII bytes without delimiters)."
        )

    match = from_bytes(sample).best()
    if match is None:
        raise ValueError("Unable to detect a valid text character encoding.")
    encoding = match.encoding.lower().replace("_", "-")
    if "utf" not in encoding and b"\x00" in sample:
        raise ValueError("Binary NUL bytes detected inside text payload.")
    return encoding


def sniff_csv_delimiter(sample_text: str) -> str:
    """Detect CSV delimiter reliably among comma, semicolon, tab, or pipe."""
    candidates = [",", ";", "\t", "|"]
    lines = [ln for ln in sample_text.splitlines() if ln.strip()][:25]
    if not lines:
        return ","

    try:
        dialect = csv.Sniffer().sniff("\n".join(lines[:10]), delimiters=",;\t|")
        if dialect.delimiter in candidates:
            # Cross-check header split consistency
            header_cols = next(csv.reader([lines[0]], delimiter=dialect.delimiter), [])
            if len(header_cols) >= 2:
                return dialect.delimiter
    except Exception:
        pass

    # Fallback: pick candidate producing the most uniform >=2 column count across sampled rows
    best_delim = ","
    best_score = -1.0
    for delim in candidates:
        counts = [len(next(csv.reader([ln], delimiter=delim), [])) for ln in lines]
        first = counts[0]
        if first < 2:
            continue
        consistent = sum(1 for c in counts if c == first) / len(counts)
        score = consistent * 100.0 + min(first, 50) * 0.1
        if score > best_score:
            best_score = score
            best_delim = delim
    return best_delim


def _json_depth(obj: Any, current: int = 0, *, max_scan_items: int = 50) -> int:
    if isinstance(obj, dict):
        if not obj:
            return current + 1
        return max(
            (
                _json_depth(v, current + 1, max_scan_items=max_scan_items)
                for _, v in list(obj.items())[:max_scan_items]
            ),
            default=current + 1,
        )
    if isinstance(obj, list):
        if not obj:
            return current + 1
        return max(
            (
                _json_depth(v, current + 1, max_scan_items=max_scan_items)
                for v in obj[:max_scan_items]
            ),
            default=current + 1,
        )
    return current


def _check_dangerous_signature(head: bytes) -> str | None:
    for sig, desc in _DANGEROUS_MAGIC_PREFIXES:
        if head.startswith(sig):
            return desc
    return None


def _validate_xlsx(file_path: Path, size_bytes: int, res: ValidationResult) -> ValidationResult:
    with open(file_path, "rb") as fh:
        head = fh.read(16)
    if not head.startswith(_ZIP_MAGIC):
        res.valid = False
        res.rejection_code = "invalid_archive"
        res.rejection_reason = "File has .xlsx extension but is not a valid OpenXML ZIP workbook."
        return res

    try:
        with zipfile.ZipFile(file_path, "r") as zf:
            infos = zf.infolist()
            names = [info.filename for info in infos]
            lower_names = {n.lower() for n in names}
            if "[content_types].xml" not in lower_names or not any(
                n.startswith("xl/") for n in lower_names
            ):
                res.valid = False
                res.rejection_code = "invalid_archive"
                res.rejection_reason = (
                    "ZIP archive is not a valid Excel (.xlsx) workbook structure."
                )
                return res

            if any("vbaproject.bin" in n for n in lower_names):
                res.valid = False
                res.rejection_code = "macro_blocked"
                res.rejection_reason = "Excel workbook contains embedded VBA macros (vbaProject.bin), which are blocked."
                return res

            total_uncompressed = sum(max(0, info.file_size) for info in infos)
            total_compressed = max(1, sum(max(0, info.compress_size) for info in infos), size_bytes)
            if total_uncompressed > MAX_XLSX_UNCOMPRESSED_BYTES:
                res.valid = False
                res.rejection_code = "decompression_bomb"
                res.rejection_reason = (
                    f"Excel workbook uncompressed XML size ({total_uncompressed / (1024**2):.1f} MB) "
                    f"exceeds safe decompression limit ({MAX_XLSX_UNCOMPRESSED_BYTES / (1024**2):.0f} MB)."
                )
                return res

            for info in infos:
                if info.file_size > MIN_BOMB_CHECK_BYTES and info.compress_size > 0:
                    ratio = info.file_size / info.compress_size
                    if ratio > MAX_XLSX_COMPRESSION_RATIO:
                        res.valid = False
                        res.rejection_code = "decompression_bomb"
                        res.rejection_reason = (
                            f"Excel entry '{info.filename}' compression ratio ({ratio:.1f}:1) "
                            "exceeds safe decompression bomb threshold."
                        )
                        return res
    except zipfile.BadZipFile as exc:
        res.valid = False
        res.rejection_code = "malformed_structure"
        res.rejection_reason = f"Corrupted .xlsx ZIP container: {exc}"
        return res

    # Verify openpyxl read_only inspection & sheet discovery (never executes formulas)
    wb = None
    try:
        wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
        sheets = [str(s) for s in wb.sheetnames]
        if not sheets:
            res.valid = False
            res.rejection_code = "malformed_structure"
            res.rejection_reason = "Excel workbook contains no readable worksheets."
            return res
        if len(sheets) > MAX_XLSX_SHEETS:
            res.warnings.append(
                f"Workbook contains {len(sheets)} sheets; only the first {MAX_XLSX_SHEETS} are listed."
            )
            sheets = sheets[:MAX_XLSX_SHEETS]
        res.sheet_names = sheets
        res.detected_encoding = "binary-openxml"
    except Exception as exc:
        res.valid = False
        res.rejection_code = "malformed_structure"
        res.rejection_reason = f"Unable to parse .xlsx workbook structure: {exc}"
        return res
    finally:
        if wb is not None:
            try:
                wb.close()
            except Exception:
                pass

    return res


def _validate_xls(file_path: Path, res: ValidationResult) -> ValidationResult:
    with open(file_path, "rb") as fh:
        head = fh.read(4096)

    if head.startswith(_OLE2_MAGIC):
        res.xls_kind = "biff_ole2"
        res.detected_encoding = "binary-biff8"
        if importlib.util.find_spec("xlrd") is None:
            res.valid = False
            res.rejection_code = "xls_engine_unavailable"
            res.rejection_reason = (
                "Legacy binary .xls files require the 'xlrd' parser, which is not installed in this environment. "
                "Save the workbook as .xlsx or .csv, or install xlrd>=2.0.1."
            )
            return res

        import xlrd  # type: ignore[import-not-found]

        try:
            wb = xlrd.open_workbook(filename=str(file_path), on_demand=True)
            sheets = [str(s) for s in wb.sheet_names()]
            if not sheets:
                res.valid = False
                res.rejection_code = "malformed_structure"
                res.rejection_reason = "Legacy .xls workbook contains no worksheets."
                return res
            res.sheet_names = sheets[:MAX_XLSX_SHEETS]
            wb.release_resources()
        except Exception as exc:
            res.valid = False
            res.rejection_code = "malformed_structure"
            res.rejection_reason = f"Failed to inspect .xls workbook: {exc}"
        return res

    # Many ERP/accounting exports produce XML SpreadsheetML or HTML tables with a .xls extension
    text_prefix = head.lstrip().lower()
    if text_prefix.startswith((b"<?xml", b"<workbook", b"<html", b"<!doctype html", b"<table")):
        res.detected_encoding = detect_encoding_from_sample(head)
        res.xls_kind = (
            "html_table"
            if (b"<html" in text_prefix or b"<table" in text_prefix)
            else "spreadsheet_xml"
        )
        res.sheet_names = ["Sheet1"]
        res.warnings.append(
            f"Legacy .xls file contains {res.xls_kind.replace('_', ' ')} markup rather than binary BIFF; parsed via safe XML/HTML table extractor."
        )
        return res

    res.valid = False
    res.rejection_code = "malformed_structure"
    res.rejection_reason = (
        "File has .xls extension but does not match OLE2 BIFF or XML/HTML spreadsheet structure."
    )
    return res


def _validate_csv(file_path: Path, size_bytes: int, res: ValidationResult) -> ValidationResult:
    # Read first 256 KB for encoding + delimiter detection
    with open(file_path, "rb") as fh:
        sample = fh.read(min(size_bytes, 256 * 1024))

    try:
        encoding = detect_encoding_from_sample(sample)
    except ValueError as exc:
        res.valid = False
        res.rejection_code = "invalid_encoding"
        res.rejection_reason = f"Invalid text encoding in CSV file: {exc}"
        return res

    res.detected_encoding = encoding

    # Validate full-file decoding in 1 MiB chunks without loading entire file into RAM
    if encoding in ("utf-8", "utf-8-sig"):
        import codecs

        decoder = codecs.getincrementaldecoder(encoding)(errors="strict")
        try:
            with open(file_path, "rb") as fh:
                while chunk := fh.read(1024 * 1024):
                    if b"\x00" in chunk:
                        raise ValueError("NUL byte found inside CSV text stream.")
                    decoder.decode(chunk, final=False)
                decoder.decode(b"", final=True)
        except (UnicodeDecodeError, ValueError) as exc:
            res.valid = False
            res.rejection_code = "invalid_encoding"
            res.rejection_reason = f"CSV contains invalid UTF-8 or binary bytes: {exc}"
            return res

    # Decode sample text (dropping potentially split last byte cleanly)
    sample_text = ""
    for trim in range(5):
        try:
            buf = sample if trim == 0 else sample[:-trim]
            sample_text = buf.decode(encoding, errors="strict")
            break
        except UnicodeDecodeError:
            continue
    if not sample_text:
        sample_text = sample.decode(encoding, errors="replace")

    stripped = sample_text.strip()
    if not stripped:
        res.valid = False
        res.rejection_code = "empty_file"
        res.rejection_reason = "CSV file contains no readable rows or headers."
        return res

    delimiter = sniff_csv_delimiter(sample_text)
    res.delimiter = delimiter

    try:
        first_line = next((ln for ln in sample_text.splitlines() if ln.strip()), "")
        headers = next(csv.reader([first_line], delimiter=delimiter), [])
        if not headers or all(h.strip() == "" for h in headers):
            res.valid = False
            res.rejection_code = "malformed_structure"
            res.rejection_reason = "CSV header row is empty or unreadable."
            return res
        if len(headers) > MAX_CSV_COLUMNS_HARD:
            res.valid = False
            res.rejection_code = "malformed_structure"
            res.rejection_reason = f"CSV header has {len(headers)} columns, exceeding the maximum allowed ({MAX_CSV_COLUMNS_HARD})."
            return res
    except Exception as exc:
        res.valid = False
        res.rejection_code = "malformed_structure"
        res.rejection_reason = f"Malformed CSV header structure: {exc}"
        return res

    if delimiter != ",":
        res.warnings.append(
            f"Auto-detected CSV delimiter '{'TAB' if delimiter == chr(9) else delimiter}'."
        )
    if encoding != "utf-8":
        res.warnings.append(
            f"Detected character encoding '{encoding}' and will normalize output to UTF-8."
        )
    return res


def _validate_json(file_path: Path, size_bytes: int, res: ValidationResult) -> ValidationResult:
    with open(file_path, "rb") as fh:
        sample = fh.read(min(size_bytes, 256 * 1024))

    try:
        encoding = detect_encoding_from_sample(sample)
    except ValueError as exc:
        res.valid = False
        res.rejection_code = "invalid_encoding"
        res.rejection_reason = f"Invalid text encoding in JSON file: {exc}"
        return res

    res.detected_encoding = encoding
    sample_text = sample.decode(encoding, errors="replace").lstrip()
    if not sample_text:
        res.valid = False
        res.rejection_code = "empty_file"
        res.rejection_reason = "JSON file is empty."
        return res

    if not sample_text.startswith(("{", "[")):
        res.valid = False
        res.rejection_code = "malformed_structure"
        res.rejection_reason = (
            "JSON file must begin with '{' (object/NDJSON) or '[' (records array)."
        )
        return res

    # If file > 25 MB, check NDJSON line-by-line streaming first so we avoid double full-DOM allocation
    if size_bytes > 25 * 1024 * 1024 and sample_text.startswith("{"):
        lines = [ln.strip() for ln in sample_text.splitlines() if ln.strip()]
        if len(lines) >= 2:
            try:
                first_obj = json.loads(lines[0])
                second_obj = json.loads(lines[1])
                if isinstance(first_obj, dict) and isinstance(second_obj, dict):
                    res.json_structure = "ndjson"
                    res.json_max_depth = _json_depth(first_obj)
                    if res.json_max_depth > 2:
                        res.warnings.append(
                            f"Nested NDJSON detected (depth {res.json_max_depth}); nested objects will be flattened with dot notation."
                        )
                    return res
            except json.JSONDecodeError:
                pass

    # Full structural validation (using orjson when UTF-8 for speed and lower memory)
    try:
        with open(file_path, "rb") as fh:
            raw = fh.read()
        if encoding in ("utf-8", "utf-8-sig") and orjson is not None:
            payload = raw[3:] if raw.startswith(b"\xef\xbb\xbf") else raw
            try:
                parsed = orjson.loads(payload)
            except Exception:
                # Try NDJSON line streaming
                ndjson_lines = [ln.strip() for ln in payload.splitlines() if ln.strip()]
                if not ndjson_lines:
                    raise ValueError("JSON file is empty.")
                parsed_lines = [orjson.loads(ln) for ln in ndjson_lines[:100]]
                # Verify remaining lines quickly
                for ln in ndjson_lines[100:]:
                    orjson.loads(ln)
                res.json_structure = "ndjson"
                res.json_max_depth = max((_json_depth(x) for x in parsed_lines[:20]), default=1)
                if res.json_max_depth > 2:
                    res.warnings.append(
                        f"Nested NDJSON structure (depth {res.json_max_depth}); fields will be flattened using dot notation."
                    )
                return res
        else:
            text = raw.decode(encoding).strip()
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError:
                lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
                if not lines:
                    raise ValueError("JSON file is empty.")
                parsed_lines = [json.loads(ln) for ln in lines]
                res.json_structure = "ndjson"
                res.json_max_depth = max((_json_depth(x) for x in parsed_lines[:20]), default=1)
                if res.json_max_depth > 2:
                    res.warnings.append(
                        f"Nested NDJSON structure (depth {res.json_max_depth}); fields will be flattened using dot notation."
                    )
                return res

        if isinstance(parsed, list):
            if not parsed:
                res.valid = False
                res.rejection_code = "empty_file"
                res.rejection_reason = "JSON array is empty (0 records)."
                return res
            res.json_structure = (
                "records_array"
                if all(isinstance(x, dict) for x in parsed[:50])
                else "primitive_array"
            )
            res.json_max_depth = _json_depth(parsed)
        elif isinstance(parsed, dict):
            wrapped = next(
                (
                    k
                    for k in ("data", "records", "rows", "items", "results")
                    if isinstance(parsed.get(k), list)
                    and (len(parsed) == 1 or any(isinstance(el, dict) for el in parsed[k][:10]))
                ),
                None,
            )
            values = list(parsed.values())
            if wrapped:
                res.json_structure = f"wrapped_array:{wrapped}"
                res.json_max_depth = _json_depth(parsed[wrapped])
            elif (
                values
                and all(isinstance(v, list) for v in values)
                and len({len(v) for v in values}) == 1
            ):
                res.json_structure = "columnar_dict"
                res.json_max_depth = _json_depth(parsed)
            else:
                res.json_structure = "nested_object"
                res.json_max_depth = _json_depth(parsed)
        else:
            res.valid = False
            res.rejection_code = "malformed_structure"
            res.rejection_reason = (
                "Unsupported JSON root type; expected array of records or object."
            )
            return res

        if res.json_max_depth > 2:
            res.warnings.append(
                f"Nested JSON detected (depth {res.json_max_depth}); nested objects are normalized via dot notation and lists preserved safely."
            )
    except ValueError as exc:
        res.valid = False
        res.rejection_code = "malformed_structure"
        res.rejection_reason = f"Invalid JSON structure: {exc}"
    except Exception as exc:
        res.valid = False
        res.rejection_code = "malformed_structure"
        res.rejection_reason = f"Failed to validate JSON structure: {exc}"

    return res


def validate_uploaded_file(
    file_path: Path,
    filename: str,
    declared_mime: str | None = None,
    *,
    compute_hash: bool = True,
) -> ValidationResult:
    """
    Validate file extension, MIME hint, security signatures, container integrity,
    character encoding, and structural parseability from disk.
    """
    safe_name = sanitize_filename(filename)
    lower_name = safe_name.lower()
    ext = next((c for c in SUPPORTED_EXTENSIONS if lower_name.endswith(c)), "")

    size_bytes = file_path.stat().st_size if file_path.exists() else 0

    if not ext:
        return ValidationResult(
            valid=False,
            file_format="unsupported",
            extension=Path(lower_name).suffix or "",
            size_bytes=size_bytes,
            rejection_code="unsupported_extension",
            rejection_reason=(
                "Unsupported file format. Supported formats are CSV (.csv), Excel (.xlsx, .xls), and JSON (.json)."
            ),
        )

    fmt = ext.lstrip(".")
    res = ValidationResult(
        valid=True,
        file_format=fmt,
        extension=ext,
        size_bytes=size_bytes,
    )

    if size_bytes == 0:
        res.valid = False
        res.rejection_code = "empty_file"
        res.rejection_reason = "Uploaded file is empty (0 bytes)."
        return res

    # MIME check (soft warning or rejection on blatant mismatch like image/video/executable)
    normalized_mime = (declared_mime or "").split(";")[0].strip().lower()
    if normalized_mime and normalized_mime not in _ALLOWED_MIME_HINTS.get(ext, set()):
        if normalized_mime.startswith(("image/", "audio/", "video/", "application/x-msdownload")):
            res.valid = False
            res.rejection_code = "mime_mismatch"
            res.rejection_reason = f"MIME type '{normalized_mime}' is incompatible with declared {fmt.upper()} dataset format."
            return res
        res.warnings.append(
            f"Browser reported unusual MIME type '{normalized_mime}' for {ext}; content validation enforced."
        )

    # Read magic header for executable/binary blocking
    with open(file_path, "rb") as fh:
        head = fh.read(64)

    dangerous = _check_dangerous_signature(head)
    if dangerous:
        res.valid = False
        res.rejection_code = "executable_blocked"
        res.rejection_reason = (
            f"Security policy rejected upload: detected {dangerous} signature inside '{safe_name}'."
        )
        return res

    if ext == ".xlsx":
        res = _validate_xlsx(file_path, size_bytes, res)
    elif ext == ".xls":
        res = _validate_xls(file_path, res)
    elif ext == ".csv":
        res = _validate_csv(file_path, size_bytes, res)
    elif ext == ".json":
        res = _validate_json(file_path, size_bytes, res)

    if res.valid and compute_hash:
        res.sha256 = compute_file_sha256(file_path)

    return res
