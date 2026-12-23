"""
Tamper-Evident Hash-Chained Pipeline Audit Trail
────────────────────────────────────────────────
Writes immutable SHA-256 hash-chained `PipelineAuditRecord` entries for:
- JOB_CREATED
- DATASET_VERSION
- PROFILING_COMPLETED
- RECOMMENDATIONS_GENERATED
- HUMAN_APPROVAL / HUMAN_REJECTION
- EXECUTION_COMPLETED
- VERIFICATION_COMPLETED
- ROLLBACK_COMPLETED

Guarantees zero private row exposure in `summary_json`.
"""

from __future__ import annotations

import hashlib
import json
import threading
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.observability.context import get_correlation, redact_sensitive
from app.persistence.models import PipelineAuditRecord

_AUDIT_CHAIN_LOCK = threading.RLock()


def _compute_entry_hash(
    *,
    record_id: str,
    session_id: str,
    owner_id: str | None,
    actor_id: str | None,
    trace_id: str | None,
    event_name: str,
    dataset_sha256: str | None,
    summary_json: dict[str, Any],
    prev_hash: str,
) -> str:
    canonical = json.dumps(
        {
            "record_id": record_id,
            "session_id": session_id,
            "owner_id": owner_id or "",
            "actor_id": actor_id or "",
            "trace_id": trace_id or "",
            "event_name": event_name,
            "dataset_sha256": dataset_sha256 or "",
            "summary": summary_json,
            "prev_hash": prev_hash,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def record_pipeline_audit(
    db: Session,
    *,
    session_id: str,
    event_name: str,
    owner_id: str | None = None,
    actor_id: str | None = None,
    trace_id: str | None = None,
    dataset_sha256: str | None = None,
    summary: dict[str, Any] | None = None,
) -> PipelineAuditRecord:
    """Append an immutable SHA-256 hash-chained audit record to the ledger."""
    safe_summary = redact_sensitive(summary or {})
    corr = get_correlation()
    active_trace = trace_id or corr.get("trace_id")
    record_id = str(uuid.uuid4())

    with _AUDIT_CHAIN_LOCK:
        latest = (
            db.query(PipelineAuditRecord)
            .order_by(PipelineAuditRecord.seq.desc())
            .first()
        )
        prev_hash = latest.entry_hash if latest else "GENESIS"
        entry_hash = _compute_entry_hash(
            record_id=record_id,
            session_id=session_id,
            owner_id=owner_id,
            actor_id=actor_id,
            trace_id=active_trace,
            event_name=event_name,
            dataset_sha256=dataset_sha256,
            summary_json=safe_summary,
            prev_hash=prev_hash,
        )
        row = PipelineAuditRecord(
            record_id=record_id,
            session_id=session_id,
            owner_id=owner_id,
            actor_id=actor_id,
            trace_id=active_trace,
            event_name=event_name,
            dataset_sha256=dataset_sha256,
            summary_json=safe_summary,
            prev_hash=prev_hash,
            entry_hash=entry_hash,
            created_at=datetime.now(timezone.utc),
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return row


def verify_audit_chain(db: Session, *, limit: int = 1000) -> dict[str, Any]:
    """Verify hash-chain continuity and cryptographic digests across stored pipeline audit records."""
    rows = (
        db.query(PipelineAuditRecord)
        .order_by(PipelineAuditRecord.seq.asc())
        .limit(limit)
        .all()
    )
    expected_prev = "GENESIS"
    broken_seqs: list[int] = []

    for row in rows:
        if row.prev_hash != expected_prev:
            broken_seqs.append(row.seq)
        recomputed = _compute_entry_hash(
            record_id=row.record_id,
            session_id=row.session_id,
            owner_id=row.owner_id,
            actor_id=row.actor_id,
            trace_id=row.trace_id,
            event_name=row.event_name,
            dataset_sha256=row.dataset_sha256,
            summary_json=row.summary_json or {},
            prev_hash=row.prev_hash,
        )
        if row.entry_hash != recomputed and row.seq not in broken_seqs:
            broken_seqs.append(row.seq)
        expected_prev = row.entry_hash

    return {
        "valid": len(broken_seqs) == 0,
        "records_checked": len(rows),
        "broken_sequences": broken_seqs,
        "head_hash": expected_prev,
    }

