"""
Isolated Per-User Dataset Storage, Quotas, Export Safety & Temp Cleanup
───────────────────────────────────────────────────────────────────────
- Stores uploaded & cleaned artifacts safely under data/uploads/<user_id>/<session_id>/
- Prevents path traversal by validating every resolved target inside UPLOAD_STORAGE_ROOT
- Enforces per-user storage quotas before committing large payloads
- Neutralizes spreadsheet formula injection (=, +, -, @, \t, \r) on exported CSV/XLSX
- Cleans abandoned staging files automatically on startup or expiration
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import time
from collections.abc import Iterable
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)

UPLOAD_STORAGE_ROOT = Path(
    os.getenv("AGENTICDATA_UPLOAD_DIR", os.path.join("data", "uploads"))
).resolve()

DEFAULT_USER_STORAGE_QUOTA_BYTES = int(os.getenv("AGENTICDATA_USER_QUOTA_MB", "2048")) * 1024 * 1024
TEMP_FILE_TTL_SECONDS = int(os.getenv("AGENTICDATA_TEMP_TTL_HOURS", "24")) * 3600

_SAFE_SEGMENT_RE = re.compile(r"[^A-Za-z0-9_.-]")
_NUMERIC_LITERAL_RE = re.compile(r"^-[0-9]+(?:\.[0-9]+)?$")
_FORMULA_TRIGGER_CHARS = ("=", "+", "-", "@", "\t", "\r")


class QuotaExceededError(ValueError):
    """Raised when a user's stored datasets exceed the configured per-user disk quota."""


def _safe_segment(raw: str | None, fallback: str = "anonymous") -> str:
    cleaned = _SAFE_SEGMENT_RE.sub("_", (raw or "").strip())
    cleaned = cleaned.strip("._")
    return cleaned[:96] or fallback


def ensure_storage_root() -> Path:
    UPLOAD_STORAGE_ROOT.mkdir(parents=True, exist_ok=True)
    return UPLOAD_STORAGE_ROOT


def resolve_safe_path(relative_key: str) -> Path:
    """Resolve an internal relative storage key and verify it stays strictly within UPLOAD_STORAGE_ROOT."""
    root = ensure_storage_root()
    candidate = (root / relative_key).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise ValueError("Invalid storage key: path traversal blocked.") from exc
    return candidate


def get_session_dir(user_id: str | None, session_id: str) -> Path:
    root = ensure_storage_root()
    u_seg = _safe_segment(user_id, "public")
    s_seg = _safe_segment(session_id, "session")
    target = (root / u_seg / s_seg).resolve()
    target.relative_to(root)
    target.mkdir(parents=True, exist_ok=True)
    return target


def to_relative_key(path: Path) -> str:
    root = ensure_storage_root()
    return path.resolve().relative_to(root).as_posix()


def get_user_storage_usage(user_id: str | None) -> int:
    root = ensure_storage_root()
    user_dir = (root / _safe_segment(user_id, "public")).resolve()
    try:
        user_dir.relative_to(root)
    except ValueError:
        return 0
    if not user_dir.exists():
        return 0
    total = 0
    for p in user_dir.rglob("*"):
        if p.is_file():
            try:
                total += p.stat().st_size
            except OSError:
                pass
    return total


def enforce_user_quota(
    user_id: str | None,
    incoming_bytes: int,
    *,
    quota_bytes: int = DEFAULT_USER_STORAGE_QUOTA_BYTES,
) -> tuple[int, int]:
    """Check user storage quota; return (current_usage_bytes, quota_bytes)."""
    used = get_user_storage_usage(user_id)
    # Estimate canonical CSV + optional cleaned artifact (~2.2x raw payload headroom)
    projected = used + int(incoming_bytes * 1.5)
    if projected > quota_bytes:
        raise QuotaExceededError(
            f"User storage quota exceeded ({used / (1024**2):.1f} MB used of "
            f"{quota_bytes / (1024**2):.0f} MB limit). Delete older datasets before uploading larger files."
        )
    return used, quota_bytes


def delete_session_files(user_id: str | None, session_id: str) -> None:
    root = ensure_storage_root()
    target = (
        root / _safe_segment(user_id, "public") / _safe_segment(session_id, "session")
    ).resolve()
    try:
        target.relative_to(root)
    except ValueError:
        return
    if target.exists() and target.is_dir():
        shutil.rmtree(target, ignore_errors=True)


def create_temp_staging_path(suffix: str = ".upload") -> Path:
    root = ensure_storage_root()
    tmp_dir = root / "_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    name = f"tmp_{int(time.time() * 1000)}_{os.getpid()}{suffix}"
    target = (tmp_dir / name).resolve()
    target.relative_to(root)
    return target


def cleanup_expired_temp_files(max_age_seconds: int = TEMP_FILE_TTL_SECONDS) -> int:
    """Remove abandoned staging files in data/uploads/_tmp older than max_age_seconds."""
    root = ensure_storage_root()
    tmp_dir = root / "_tmp"
    if not tmp_dir.exists():
        return 0
    cutoff = time.time() - max_age_seconds
    removed = 0
    for item in tmp_dir.iterdir():
        try:
            if item.stat().st_mtime < cutoff:
                if item.is_dir():
                    shutil.rmtree(item, ignore_errors=True)
                else:
                    item.unlink(missing_ok=True)
                removed += 1
        except OSError:
            pass
    return removed


# ── Export Formula-Injection Protection ───────────────────────────────────────


def sanitize_formula_cell(value: object) -> object:
    """
    Neutralize CSV / Excel formula injection by prefixing leading dangerous
    control/formula characters (=, +, -, @, \\t, \\r) with a single quote.
    Pure negative numeric values (e.g. -42.5 or '-42.5' in numeric form) remain intact.
    """
    if not isinstance(value, str):
        return value
    if not value:
        return value
    first = value[0]
    if first in _FORMULA_TRIGGER_CHARS:
        # Preserve standard negative numbers like "-12.5" unless accompanied by operators
        if first == "-" and _NUMERIC_LITERAL_RE.match(value):
            return value
        return "'" + value
    return value


def sanitize_dataframe_for_export(df: pd.DataFrame) -> pd.DataFrame:
    """Return a copy of *df* with formula-injection neutralization applied to text columns."""
    if df.empty:
        return df
    out = df.copy()
    for col in out.columns:
        if pd.api.types.is_object_dtype(out[col]) or pd.api.types.is_string_dtype(out[col]):
            out[col] = out[col].map(sanitize_formula_cell)
    return out


def iter_sanitized_csv_chunks(csv_path: Path, chunk_size: int = 50_000) -> Iterable[bytes]:
    """Stream CSV file in chunks while neutralizing any formula-injection strings row by row."""
    first = True
    for chunk in pd.read_csv(csv_path, chunksize=chunk_size, low_memory=False):
        safe_chunk = sanitize_dataframe_for_export(chunk)
        csv_text = safe_chunk.to_csv(index=False, header=first)
        first = False
        yield csv_text.encode("utf-8")
