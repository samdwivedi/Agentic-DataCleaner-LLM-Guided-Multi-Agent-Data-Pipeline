from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class PipelineSession(Base):
    __tablename__ = "pipeline_sessions"

    session_id: Mapped[str] = mapped_column(String, primary_key=True, index=True)
    owner_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    original_csv: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    original_raw: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    cleaned_csv: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)

    # Dataset metadata persisted at upload
    filename: Mapped[str | None] = mapped_column(String, nullable=True)
    file_format: Mapped[str | None] = mapped_column(String, nullable=True, default="csv")
    file_size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    detected_encoding: Mapped[str | None] = mapped_column(String, nullable=True, default="utf-8")
    sheet_name: Mapped[str | None] = mapped_column(String, nullable=True)
    row_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    column_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    processing_strategy: Mapped[str | None] = mapped_column(String, nullable=True, default="direct")
    size_category: Mapped[str | None] = mapped_column(String, nullable=True, default="small")
    storage_mode: Mapped[str | None] = mapped_column(String, nullable=True, default="db")
    raw_file_path: Mapped[str | None] = mapped_column(String, nullable=True)
    canonical_file_path: Mapped[str | None] = mapped_column(String, nullable=True)
    cleaned_file_path: Mapped[str | None] = mapped_column(String, nullable=True)
    file_sha256: Mapped[str | None] = mapped_column(String, nullable=True)
    ingestion_metadata: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String, nullable=False, default="uploaded")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    profiler_report: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    schema_report: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    anomaly_report: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    strategy_raw: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    strategy_validated: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    execution_result: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    quality_report: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)


class PlatformSettings(Base):
    __tablename__ = "platform_settings"

    id: Mapped[str] = mapped_column(String, primary_key=True, default="default")
    config_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )


class SettingsHistory(Base):
    __tablename__ = "settings_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    section: Mapped[str] = mapped_column(String, nullable=False, default="all")
    summary: Mapped[str] = mapped_column(String, nullable=False)
    config_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)


class ResearchSession(Base):
    __tablename__ = "research_sessions"

    chat_id: Mapped[str] = mapped_column(String, primary_key=True, index=True)
    owner_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    title: Mapped[str] = mapped_column(String, nullable=False)
    mode: Mapped[str] = mapped_column(String, nullable=False, default="data_research")
    dataset_session_id: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )


class ResearchMessage(Base):
    __tablename__ = "research_messages"

    id: Mapped[str] = mapped_column(String, primary_key=True, index=True)
    chat_id: Mapped[str] = mapped_column(
        String,
        ForeignKey("research_sessions.chat_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    role: Mapped[str] = mapped_column(String, nullable=False)  # "user" | "assistant"
    content: Mapped[str] = mapped_column(Text, nullable=False)
    interpretation: Mapped[str | None] = mapped_column(Text, nullable=True)
    statistical_results: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    sources: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON, nullable=True)
    confidence: Mapped[str | None] = mapped_column(String, nullable=True)
    tools_used: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class UserAccount(Base):
    __tablename__ = "user_accounts"

    user_id: Mapped[str] = mapped_column(String, primary_key=True, index=True)
    email: Mapped[str] = mapped_column(String, unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String, nullable=False)
    password_hash: Mapped[str | None] = mapped_column(String, nullable=True)
    role: Mapped[str] = mapped_column(String, nullable=False, default="user")  # "user" | "admin"
    organization: Mapped[str] = mapped_column(String, nullable=False, default="Personal Workspace")
    email_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    account_status: Mapped[str] = mapped_column(
        String, nullable=False, default="active"
    )  # active|disabled|locked|pending_verification
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    failed_login_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )


class OAuthIdentity(Base):
    __tablename__ = "oauth_identities"
    __table_args__ = (
        UniqueConstraint("provider", "provider_user_id", name="uq_oauth_provider_sub"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String, ForeignKey("user_accounts.user_id", ondelete="CASCADE"), index=True, nullable=False
    )
    provider: Mapped[str] = mapped_column(String, nullable=False)  # "google"
    provider_user_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    email_at_provider: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class AuthSession(Base):
    __tablename__ = "auth_sessions"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String, ForeignKey("user_accounts.user_id", ondelete="CASCADE"), index=True, nullable=False
    )
    token_hash: Mapped[str] = mapped_column(String, unique=True, index=True, nullable=False)
    csrf_token: Mapped[str] = mapped_column(String, nullable=False)
    remember_me: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    ip_address: Mapped[str | None] = mapped_column(String, nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String, nullable=True)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), index=True, nullable=False
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String, ForeignKey("user_accounts.user_id", ondelete="CASCADE"), index=True, nullable=False
    )
    token_hash: Mapped[str] = mapped_column(String, unique=True, index=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class EmailVerificationToken(Base):
    __tablename__ = "email_verification_tokens"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String, ForeignKey("user_accounts.user_id", ondelete="CASCADE"), index=True, nullable=False
    )
    token_hash: Mapped[str] = mapped_column(String, unique=True, index=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    actor_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    actor_email: Mapped[str | None] = mapped_column(String, nullable=True)
    action: Mapped[str] = mapped_column(String, nullable=False, index=True)
    target: Mapped[str | None] = mapped_column(String, nullable=True)
    status: Mapped[str] = mapped_column(String, nullable=False, default="success")
    ip_address: Mapped[str | None] = mapped_column(String, nullable=True)
    metadata_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), index=True, nullable=False, default=_utcnow
    )


class EmailDeliveryLog(Base):
    __tablename__ = "email_delivery_logs"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    idempotency_key: Mapped[str | None] = mapped_column(
        String, unique=True, index=True, nullable=True
    )
    recipient_email: Mapped[str] = mapped_column(String, index=True, nullable=False)
    email_type: Mapped[str] = mapped_column(
        String, index=True, nullable=False
    )  # verification|password_reset|security_notification|test_email
    subject: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(
        String, index=True, nullable=False, default="pending"
    )  # pending|retrying|sent|failed
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    smtp_host: Mapped[str | None] = mapped_column(String, nullable=True)
    smtp_port: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tls_mode: Mapped[str | None] = mapped_column(String, nullable=True)
    error_category: Mapped[str | None] = mapped_column(String, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    smtp_response: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), index=True, nullable=False, default=_utcnow
    )
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )


# ── AI Observability, Distributed Tracing, Audits, Evaluation & Alerts ────────


class PipelineTrace(Base):
    __tablename__ = "pipeline_traces"

    trace_id: Mapped[str] = mapped_column(String, primary_key=True)
    session_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    owner_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    operation_name: Mapped[str] = mapped_column(String, nullable=False, index=True)
    status: Mapped[str] = mapped_column(
        String, nullable=False, index=True, default="running"
    )  # running|ok|error|cancelled
    error_category: Mapped[str | None] = mapped_column(String, nullable=True)
    duration_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    metadata_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), index=True, nullable=False, default=_utcnow
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PipelineSpan(Base):
    __tablename__ = "pipeline_spans"

    span_id: Mapped[str] = mapped_column(String, primary_key=True)
    trace_id: Mapped[str] = mapped_column(
        String,
        ForeignKey("pipeline_traces.trace_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    parent_span_id: Mapped[str | None] = mapped_column(String, nullable=True)
    session_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    stage_name: Mapped[str] = mapped_column(String, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String, nullable=False, index=True, default="running")
    error_category: Mapped[str | None] = mapped_column(String, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    attributes_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), index=True, nullable=False, default=_utcnow
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class LlmInvocationLog(Base):
    __tablename__ = "llm_invocation_logs"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    trace_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    session_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    component: Mapped[str] = mapped_column(
        String, nullable=False, index=True, default="strategist"
    )  # strategist|research
    provider: Mapped[str] = mapped_column(String, nullable=False, default="ollama")
    model_name: Mapped[str] = mapped_column(String, nullable=False, index=True)
    prompt_version: Mapped[str | None] = mapped_column(String, nullable=True)
    attempt: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(
        String, nullable=False, index=True
    )  # success|validation_failed|timeout|error
    structured_valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    error_category: Mapped[str | None] = mapped_column(String, nullable=True)
    prompt_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    completion_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tokens_estimated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    latency_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), index=True, nullable=False, default=_utcnow
    )


class PipelineMetricEvent(Base):
    __tablename__ = "pipeline_metric_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_type: Mapped[str] = mapped_column(String, nullable=False, index=True)
    session_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    owner_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    trace_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    duration_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    quality_before: Mapped[float | None] = mapped_column(Float, nullable=True)
    quality_after: Mapped[float | None] = mapped_column(Float, nullable=True)
    issues_detected: Mapped[int | None] = mapped_column(Integer, nullable=True)
    recs_proposed: Mapped[int | None] = mapped_column(Integer, nullable=True)
    recs_accepted: Mapped[int | None] = mapped_column(Integer, nullable=True)
    recs_rejected: Mapped[int | None] = mapped_column(Integer, nullable=True)
    metadata_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), index=True, nullable=False, default=_utcnow
    )


class PipelineAuditRecord(Base):
    __tablename__ = "pipeline_audit_records"

    seq: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    record_id: Mapped[str] = mapped_column(String, unique=True, index=True, nullable=False)
    session_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    owner_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    actor_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    trace_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    event_name: Mapped[str] = mapped_column(String, nullable=False, index=True)
    dataset_sha256: Mapped[str | None] = mapped_column(String, nullable=True)
    summary_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    prev_hash: Mapped[str] = mapped_column(String, nullable=False)
    entry_hash: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), index=True, nullable=False, default=_utcnow
    )


class EvaluationRun(Base):
    __tablename__ = "evaluation_runs"

    run_id: Mapped[str] = mapped_column(String, primary_key=True)
    benchmark_version: Mapped[str] = mapped_column(String, nullable=False, default="1.0.0")
    prompt_version: Mapped[str] = mapped_column(String, nullable=False)
    model_name: Mapped[str] = mapped_column(String, nullable=False)
    provider_mode: Mapped[str] = mapped_column(String, nullable=False, default="deterministic_mock")
    profiling_precision: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    profiling_recall: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    profiling_f1: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    profiling_fpr: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    llm_json_compliance_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    llm_hallucination_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    llm_unsafe_suggestion_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    llm_recommendation_f1: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    llm_consistency_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    transform_pass_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    quality_avg_improvement: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    regression_detected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    regression_reasons: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    details_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    triggered_by: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), index=True, nullable=False, default=_utcnow
    )


class AlertIncident(Base):
    __tablename__ = "alert_incidents"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    alert_key: Mapped[str] = mapped_column(String, nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String, nullable=False, default="warning")
    title: Mapped[str] = mapped_column(String, nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    metric_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    threshold_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(
        String, nullable=False, index=True, default="active"
    )  # active|acknowledged|resolved
    acknowledged_by: Mapped[str | None] = mapped_column(String, nullable=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), index=True, nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )
