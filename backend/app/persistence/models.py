from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)

from .database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class PipelineSession(Base):
    __tablename__ = "pipeline_sessions"

    session_id = Column(String, primary_key=True, index=True)
    owner_id = Column(String, nullable=True, index=True)
    original_csv = Column(LargeBinary, nullable=False)
    original_raw = Column(LargeBinary, nullable=True)
    cleaned_csv = Column(LargeBinary, nullable=True)

    # Dataset metadata persisted at upload
    filename = Column(String, nullable=True)
    file_format = Column(String, nullable=True, default="csv")
    file_size_bytes = Column(Integer, nullable=True)
    detected_encoding = Column(String, nullable=True, default="utf-8")
    sheet_name = Column(String, nullable=True)
    row_count = Column(Integer, nullable=True)
    column_count = Column(Integer, nullable=True)
    processing_strategy = Column(String, nullable=True, default="direct")
    size_category = Column(String, nullable=True, default="small")
    storage_mode = Column(String, nullable=True, default="db")
    raw_file_path = Column(String, nullable=True)
    canonical_file_path = Column(String, nullable=True)
    cleaned_file_path = Column(String, nullable=True)
    file_sha256 = Column(String, nullable=True)
    ingestion_metadata = Column(JSON, nullable=True)
    status = Column(String, nullable=False, default="uploaded")
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)

    profiler_report = Column(JSON, nullable=True)
    schema_report = Column(JSON, nullable=True)
    anomaly_report = Column(JSON, nullable=True)
    strategy_raw = Column(JSON, nullable=True)
    strategy_validated = Column(JSON, nullable=True)
    execution_result = Column(JSON, nullable=True)
    quality_report = Column(JSON, nullable=True)


class PlatformSettings(Base):
    __tablename__ = "platform_settings"

    id = Column(String, primary_key=True, default="default")
    config_json = Column(JSON, nullable=False)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)


class SettingsHistory(Base):
    __tablename__ = "settings_history"

    id = Column(Integer, primary_key=True, autoincrement=True)
    changed_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    section = Column(String, nullable=False, default="all")
    summary = Column(String, nullable=False)
    config_snapshot = Column(JSON, nullable=False)


class ResearchSession(Base):
    __tablename__ = "research_sessions"

    chat_id = Column(String, primary_key=True, index=True)
    owner_id = Column(String, nullable=True, index=True)
    title = Column(String, nullable=False)
    mode = Column(String, nullable=False, default="data_research")
    dataset_session_id = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)


class ResearchMessage(Base):
    __tablename__ = "research_messages"

    id = Column(String, primary_key=True, index=True)
    chat_id = Column(
        String,
        ForeignKey("research_sessions.chat_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    role = Column(String, nullable=False)  # "user" | "assistant"
    content = Column(Text, nullable=False)
    interpretation = Column(Text, nullable=True)
    statistical_results = Column(JSON, nullable=True)
    sources = Column(JSON, nullable=True)
    confidence = Column(String, nullable=True)
    tools_used = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)


class UserAccount(Base):
    __tablename__ = "user_accounts"

    user_id = Column(String, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    name = Column(String, nullable=False)
    password_hash = Column(String, nullable=True)
    role = Column(String, nullable=False, default="user")  # "user" | "admin"
    organization = Column(String, nullable=False, default="Personal Workspace")
    email_verified = Column(Boolean, nullable=False, default=False)
    account_status = Column(
        String, nullable=False, default="active"
    )  # active|disabled|locked|pending_verification
    is_active = Column(Boolean, nullable=False, default=True)
    failed_login_attempts = Column(Integer, nullable=False, default=0)
    locked_until = Column(DateTime(timezone=True), nullable=True)
    last_login_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)


class OAuthIdentity(Base):
    __tablename__ = "oauth_identities"
    __table_args__ = (
        UniqueConstraint("provider", "provider_user_id", name="uq_oauth_provider_sub"),
    )

    id = Column(String, primary_key=True)
    user_id = Column(
        String, ForeignKey("user_accounts.user_id", ondelete="CASCADE"), index=True, nullable=False
    )
    provider = Column(String, nullable=False)  # "google"
    provider_user_id = Column(String, index=True, nullable=False)
    email_at_provider = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)


class AuthSession(Base):
    __tablename__ = "auth_sessions"

    id = Column(String, primary_key=True)
    user_id = Column(
        String, ForeignKey("user_accounts.user_id", ondelete="CASCADE"), index=True, nullable=False
    )
    token_hash = Column(String, unique=True, index=True, nullable=False)
    csrf_token = Column(String, nullable=False)
    remember_me = Column(Boolean, nullable=False, default=False)
    ip_address = Column(String, nullable=True)
    user_agent = Column(String, nullable=True)
    expires_at = Column(DateTime(timezone=True), index=True, nullable=False)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    id = Column(String, primary_key=True)
    user_id = Column(
        String, ForeignKey("user_accounts.user_id", ondelete="CASCADE"), index=True, nullable=False
    )
    token_hash = Column(String, unique=True, index=True, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)


class EmailVerificationToken(Base):
    __tablename__ = "email_verification_tokens"

    id = Column(String, primary_key=True)
    user_id = Column(
        String, ForeignKey("user_accounts.user_id", ondelete="CASCADE"), index=True, nullable=False
    )
    token_hash = Column(String, unique=True, index=True, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    actor_id = Column(String, nullable=True, index=True)
    actor_email = Column(String, nullable=True)
    action = Column(String, nullable=False, index=True)
    target = Column(String, nullable=True)
    status = Column(String, nullable=False, default="success")
    ip_address = Column(String, nullable=True)
    metadata_json = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), index=True, nullable=False, default=_utcnow)


class EmailDeliveryLog(Base):
    __tablename__ = "email_delivery_logs"

    id = Column(String, primary_key=True)
    idempotency_key = Column(String, unique=True, index=True, nullable=True)
    recipient_email = Column(String, index=True, nullable=False)
    email_type = Column(
        String, index=True, nullable=False
    )  # verification|password_reset|security_notification|test_email
    subject = Column(String, nullable=False)
    status = Column(
        String, index=True, nullable=False, default="pending"
    )  # pending|retrying|sent|failed
    attempt_count = Column(Integer, nullable=False, default=0)
    smtp_host = Column(String, nullable=True)
    smtp_port = Column(Integer, nullable=True)
    tls_mode = Column(String, nullable=True)
    error_category = Column(String, nullable=True)
    error_message = Column(Text, nullable=True)
    smtp_response = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), index=True, nullable=False, default=_utcnow)
    sent_at = Column(DateTime(timezone=True), nullable=True)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)


# ── AI Observability, Distributed Tracing, Audits, Evaluation & Alerts ────────


class PipelineTrace(Base):
    __tablename__ = "pipeline_traces"

    trace_id = Column(String, primary_key=True)
    session_id = Column(String, nullable=True, index=True)
    owner_id = Column(String, nullable=True, index=True)
    operation_name = Column(String, nullable=False, index=True)
    status = Column(
        String, nullable=False, index=True, default="running"
    )  # running|ok|error|cancelled
    error_category = Column(String, nullable=True)
    duration_ms = Column(Float, nullable=True)
    metadata_json = Column(JSON, nullable=True)
    started_at = Column(DateTime(timezone=True), index=True, nullable=False, default=_utcnow)
    ended_at = Column(DateTime(timezone=True), nullable=True)


class PipelineSpan(Base):
    __tablename__ = "pipeline_spans"

    span_id = Column(String, primary_key=True)
    trace_id = Column(
        String,
        ForeignKey("pipeline_traces.trace_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    parent_span_id = Column(String, nullable=True)
    session_id = Column(String, nullable=True, index=True)
    stage_name = Column(String, nullable=False, index=True)
    status = Column(String, nullable=False, index=True, default="running")
    error_category = Column(String, nullable=True)
    error_message = Column(Text, nullable=True)
    duration_ms = Column(Float, nullable=True)
    attributes_json = Column(JSON, nullable=True)
    started_at = Column(DateTime(timezone=True), index=True, nullable=False, default=_utcnow)
    ended_at = Column(DateTime(timezone=True), nullable=True)


class LlmInvocationLog(Base):
    __tablename__ = "llm_invocation_logs"

    id = Column(String, primary_key=True)
    trace_id = Column(String, nullable=True, index=True)
    session_id = Column(String, nullable=True, index=True)
    component = Column(
        String, nullable=False, index=True, default="strategist"
    )  # strategist|research
    provider = Column(String, nullable=False, default="ollama")
    model_name = Column(String, nullable=False, index=True)
    prompt_version = Column(String, nullable=True)
    attempt = Column(Integer, nullable=False, default=1)
    status = Column(String, nullable=False, index=True)  # success|validation_failed|timeout|error
    structured_valid = Column(Boolean, nullable=False, default=True)
    error_category = Column(String, nullable=True)
    prompt_tokens = Column(Integer, nullable=True)
    completion_tokens = Column(Integer, nullable=True)
    tokens_estimated = Column(Boolean, nullable=False, default=False)
    latency_ms = Column(Float, nullable=False, default=0.0)
    created_at = Column(DateTime(timezone=True), index=True, nullable=False, default=_utcnow)


class PipelineMetricEvent(Base):
    __tablename__ = "pipeline_metric_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    event_type = Column(String, nullable=False, index=True)
    session_id = Column(String, nullable=True, index=True)
    owner_id = Column(String, nullable=True, index=True)
    trace_id = Column(String, nullable=True, index=True)
    duration_ms = Column(Float, nullable=True)
    quality_before = Column(Float, nullable=True)
    quality_after = Column(Float, nullable=True)
    issues_detected = Column(Integer, nullable=True)
    recs_proposed = Column(Integer, nullable=True)
    recs_accepted = Column(Integer, nullable=True)
    recs_rejected = Column(Integer, nullable=True)
    metadata_json = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), index=True, nullable=False, default=_utcnow)


class PipelineAuditRecord(Base):
    __tablename__ = "pipeline_audit_records"

    seq = Column(Integer, primary_key=True, autoincrement=True)
    record_id = Column(String, unique=True, index=True, nullable=False)
    session_id = Column(String, index=True, nullable=False)
    owner_id = Column(String, nullable=True, index=True)
    actor_id = Column(String, nullable=True, index=True)
    trace_id = Column(String, nullable=True, index=True)
    event_name = Column(String, nullable=False, index=True)
    dataset_sha256 = Column(String, nullable=True)
    summary_json = Column(JSON, nullable=False)
    prev_hash = Column(String, nullable=False)
    entry_hash = Column(String, unique=True, nullable=False)
    created_at = Column(DateTime(timezone=True), index=True, nullable=False, default=_utcnow)


class EvaluationRun(Base):
    __tablename__ = "evaluation_runs"

    run_id = Column(String, primary_key=True)
    benchmark_version = Column(String, nullable=False, default="1.0.0")
    prompt_version = Column(String, nullable=False)
    model_name = Column(String, nullable=False)
    provider_mode = Column(String, nullable=False, default="deterministic_mock")
    profiling_precision = Column(Float, nullable=False, default=0.0)
    profiling_recall = Column(Float, nullable=False, default=0.0)
    profiling_f1 = Column(Float, nullable=False, default=0.0)
    profiling_fpr = Column(Float, nullable=False, default=0.0)
    llm_json_compliance_rate = Column(Float, nullable=False, default=0.0)
    llm_hallucination_rate = Column(Float, nullable=False, default=0.0)
    llm_unsafe_suggestion_rate = Column(Float, nullable=False, default=0.0)
    llm_recommendation_f1 = Column(Float, nullable=False, default=0.0)
    llm_consistency_score = Column(Float, nullable=False, default=0.0)
    transform_pass_rate = Column(Float, nullable=False, default=0.0)
    quality_avg_improvement = Column(Float, nullable=False, default=0.0)
    regression_detected = Column(Boolean, nullable=False, default=False)
    regression_reasons = Column(JSON, nullable=True)
    details_json = Column(JSON, nullable=False)
    triggered_by = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), index=True, nullable=False, default=_utcnow)


class AlertIncident(Base):
    __tablename__ = "alert_incidents"

    id = Column(String, primary_key=True)
    alert_key = Column(String, nullable=False, index=True)
    severity = Column(String, nullable=False, default="warning")  # warning|critical
    title = Column(String, nullable=False)
    message = Column(Text, nullable=False)
    metric_value = Column(Float, nullable=True)
    threshold_value = Column(Float, nullable=True)
    status = Column(
        String, nullable=False, index=True, default="active"
    )  # active|acknowledged|resolved
    acknowledged_by = Column(String, nullable=True)
    acknowledged_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), index=True, nullable=False, default=_utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)
