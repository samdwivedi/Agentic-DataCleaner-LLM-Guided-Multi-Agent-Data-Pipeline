from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from .models import PipelineSession
from .storage import (
    create_temp_staging_path,
    delete_session_files,
    resolve_safe_path,
)

# ── Allowlist of valid report column names ────────────────────────────────────
_VALID_REPORT_TYPES = frozenset(
    {
        "profiler_report",
        "schema_report",
        "anomaly_report",
        "strategy_raw",
        "strategy_validated",
        "execution_result",
        "quality_report",
    }
)

_REPORT_STATUS_MAP = {
    "profiler_report": "analyzed",
    "schema_report": "analyzed",
    "anomaly_report": "analyzed",
    "strategy_raw": "strategy_ready",
    "strategy_validated": "validated",
    "execution_result": "executed",
    "quality_report": "verified",
}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class SessionRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_session(self, session_id: str) -> PipelineSession:
        session = (
            self.db.query(PipelineSession).filter(PipelineSession.session_id == session_id).first()
        )
        if not session:
            raise ValueError(f"Session {session_id} not found.")
        return session

    def create_session(
        self,
        session_id: str,
        original_csv_bytes: bytes,
        *,
        owner_id: str | None = None,
        original_raw_bytes: bytes | None = None,
        filename: str | None = None,
        file_format: str | None = "csv",
        file_size_bytes: int | None = None,
        detected_encoding: str | None = "utf-8",
        sheet_name: str | None = None,
        row_count: int | None = None,
        column_count: int | None = None,
        processing_strategy: str = "direct",
        size_category: str = "small",
        storage_mode: str = "db",
        raw_file_path: str | None = None,
        canonical_file_path: str | None = None,
        file_sha256: str | None = None,
        ingestion_metadata: dict[str, Any] | None = None,
    ) -> PipelineSession:
        now = _utcnow()
        db_session = PipelineSession(
            session_id=session_id,
            owner_id=owner_id,
            original_csv=original_csv_bytes,
            original_raw=original_raw_bytes,
            filename=filename,
            file_format=file_format,
            file_size_bytes=file_size_bytes
            if file_size_bytes is not None
            else len(original_csv_bytes),
            detected_encoding=detected_encoding,
            sheet_name=sheet_name,
            row_count=row_count,
            column_count=column_count,
            processing_strategy=processing_strategy,
            size_category=size_category,
            storage_mode=storage_mode,
            raw_file_path=raw_file_path,
            canonical_file_path=canonical_file_path,
            file_sha256=file_sha256,
            ingestion_metadata=ingestion_metadata,
            status="uploaded",
            created_at=now,
            updated_at=now,
        )
        self.db.add(db_session)
        self.db.commit()
        self.db.refresh(db_session)
        return db_session

    def update_session_source(
        self,
        session_id: str,
        original_csv_bytes: bytes,
        *,
        sheet_name: str | None = None,
        row_count: int | None = None,
        column_count: int | None = None,
        canonical_file_path: str | None = None,
    ) -> None:
        db_session = self.get_session(session_id)
        db_session.original_csv = original_csv_bytes
        if canonical_file_path is not None:
            db_session.canonical_file_path = canonical_file_path
        if db_session.cleaned_file_path:
            try:
                resolve_safe_path(db_session.cleaned_file_path).unlink(missing_ok=True)
            except Exception:
                pass
            db_session.cleaned_file_path = None
        db_session.cleaned_csv = None
        db_session.profiler_report = None
        db_session.schema_report = None
        db_session.anomaly_report = None
        db_session.strategy_raw = None
        db_session.strategy_validated = None
        db_session.execution_result = None
        db_session.quality_report = None
        db_session.sheet_name = sheet_name
        db_session.row_count = row_count
        db_session.column_count = column_count
        db_session.status = "uploaded"
        db_session.updated_at = _utcnow()
        self.db.commit()

    def update_report(self, session_id: str, report_type: str, report_data: dict[str, Any]) -> None:
        """
        Updates one of the JSON report columns.
        report_type must be one of the allowed column names in _VALID_REPORT_TYPES.
        """
        if report_type not in _VALID_REPORT_TYPES:
            raise ValueError(
                f"Invalid report_type '{report_type}'. "
                f"Must be one of: {', '.join(sorted(_VALID_REPORT_TYPES))}"
            )
        db_session = self.get_session(session_id)
        setattr(db_session, report_type, report_data)
        if report_type in _REPORT_STATUS_MAP:
            db_session.status = _REPORT_STATUS_MAP[report_type]
        db_session.updated_at = _utcnow()
        self.db.commit()

    def get_report(self, session_id: str, report_type: str) -> dict[str, Any] | None:
        if report_type not in _VALID_REPORT_TYPES:
            raise ValueError(
                f"Invalid report_type '{report_type}'. "
                f"Must be one of: {', '.join(sorted(_VALID_REPORT_TYPES))}"
            )
        db_session = self.get_session(session_id)
        report = getattr(db_session, report_type)
        if report is None:
            raise FileNotFoundError(f"Report {report_type} not found for session {session_id}")
        return report

    def get_original_csv(self, session_id: str) -> bytes:
        db_session = self.get_session(session_id)
        if db_session.original_csv:
            return db_session.original_csv
        if db_session.canonical_file_path:
            p = resolve_safe_path(db_session.canonical_file_path)
            if p.exists():
                return p.read_bytes()
        raise FileNotFoundError("Original canonical CSV not found.")

    def get_original_csv_path(self, session_id: str) -> Path:
        """Return a disk Path to the canonical original CSV (materializing legacy DB BLOBs safely if needed)."""
        db_session = self.get_session(session_id)
        if db_session.canonical_file_path:
            p = resolve_safe_path(db_session.canonical_file_path)
            if p.exists():
                return p
        if db_session.original_csv:
            tmp = create_temp_staging_path(suffix=f"_{session_id[:8]}_orig.csv")
            tmp.write_bytes(db_session.original_csv)
            return tmp
        raise FileNotFoundError("Original dataset file not found.")

    def get_original_raw(self, session_id: str) -> bytes:
        db_session = self.get_session(session_id)
        if db_session.original_raw:
            return db_session.original_raw
        if db_session.raw_file_path:
            p = resolve_safe_path(db_session.raw_file_path)
            if p.exists():
                return p.read_bytes()
        return self.get_original_csv(session_id)

    def get_original_raw_path(self, session_id: str) -> Path:
        db_session = self.get_session(session_id)
        if db_session.raw_file_path:
            p = resolve_safe_path(db_session.raw_file_path)
            if p.exists():
                return p
        return self.get_original_csv_path(session_id)

    def save_cleaned_csv(self, session_id: str, cleaned_csv_bytes: bytes) -> None:
        db_session = self.get_session(session_id)
        db_session.cleaned_csv = cleaned_csv_bytes
        db_session.updated_at = _utcnow()
        self.db.commit()

    def save_cleaned_file(self, session_id: str, cleaned_file_key: str) -> None:
        db_session = self.get_session(session_id)
        db_session.cleaned_file_path = cleaned_file_key
        db_session.cleaned_csv = None
        db_session.updated_at = _utcnow()
        self.db.commit()

    def has_cleaned_artifact(self, db_session: PipelineSession) -> bool:
        if db_session.cleaned_csv:
            return True
        if db_session.cleaned_file_path:
            try:
                return resolve_safe_path(db_session.cleaned_file_path).exists()
            except Exception:
                return False
        return False

    def get_cleaned_csv(self, session_id: str) -> bytes:
        db_session = self.get_session(session_id)
        if db_session.cleaned_csv:
            return db_session.cleaned_csv
        if db_session.cleaned_file_path:
            p = resolve_safe_path(db_session.cleaned_file_path)
            if p.exists():
                return p.read_bytes()
        raise FileNotFoundError("Cleaned dataset not found.")

    def get_cleaned_csv_path(self, session_id: str) -> Path:
        db_session = self.get_session(session_id)
        if db_session.cleaned_file_path:
            p = resolve_safe_path(db_session.cleaned_file_path)
            if p.exists():
                return p
        if db_session.cleaned_csv:
            tmp = create_temp_staging_path(suffix=f"_{session_id[:8]}_cleaned.csv")
            tmp.write_bytes(db_session.cleaned_csv)
            return tmp
        raise FileNotFoundError("Cleaned dataset not found.")

    def rollback_execution(self, session_id: str) -> PipelineSession:
        """Restore session to pre-execution state while keeping original upload & analysis intact."""
        db_session = self.get_session(session_id)
        if db_session.cleaned_file_path:
            try:
                resolve_safe_path(db_session.cleaned_file_path).unlink(missing_ok=True)
            except Exception:
                pass
            db_session.cleaned_file_path = None
        db_session.cleaned_csv = None
        db_session.execution_result = None
        db_session.quality_report = None
        if db_session.strategy_validated:
            db_session.status = "validated"
        elif db_session.strategy_raw:
            db_session.status = "strategy_ready"
        elif db_session.profiler_report:
            db_session.status = "analyzed"
        else:
            db_session.status = "uploaded"
        db_session.updated_at = _utcnow()
        self.db.commit()
        self.db.refresh(db_session)
        return db_session

    def assert_session_owner(self, session_id: str, owner_id: str) -> PipelineSession:
        """Enforce dataset ownership so cross-user IDOR attempts fail with PermissionError."""
        db_session = self.get_session(session_id)
        if not db_session.owner_id or db_session.owner_id != owner_id:
            raise PermissionError("You do not have permission to access this dataset session.")
        return db_session

    def list_sessions(self, limit: int = 50, owner_id: str | None = None) -> list[PipelineSession]:
        query = self.db.query(PipelineSession)
        if owner_id is not None:
            query = query.filter(PipelineSession.owner_id == owner_id)
        return (
            query.order_by(PipelineSession.updated_at.desc(), PipelineSession.created_at.desc())
            .limit(limit)
            .all()
        )

    def delete_session(self, session_id: str) -> None:
        db_session = self.get_session(session_id)
        owner_id = db_session.owner_id
        self.db.delete(db_session)
        self.db.commit()
        delete_session_files(owner_id, session_id)
