from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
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
    chat_id = Column(String, ForeignKey("research_sessions.chat_id", ondelete="CASCADE"), index=True, nullable=False)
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
    account_status = Column(String, nullable=False, default="active")  # active|disabled|locked|pending_verification
    is_active = Column(Boolean, nullable=False, default=True)
    failed_login_attempts = Column(Integer, nullable=False, default=0)
    locked_until = Column(DateTime(timezone=True), nullable=True)
    last_login_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)


class OAuthIdentity(Base):
    __tablename__ = "oauth_identities"
    __table_args__ = (UniqueConstraint("provider", "provider_user_id", name="uq_oauth_provider_sub"),)

    id = Column(String, primary_key=True)
    user_id = Column(String, ForeignKey("user_accounts.user_id", ondelete="CASCADE"), index=True, nullable=False)
    provider = Column(String, nullable=False)  # "google"
    provider_user_id = Column(String, index=True, nullable=False)
    email_at_provider = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)


class AuthSession(Base):
    __tablename__ = "auth_sessions"

    id = Column(String, primary_key=True)
    user_id = Column(String, ForeignKey("user_accounts.user_id", ondelete="CASCADE"), index=True, nullable=False)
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
    user_id = Column(String, ForeignKey("user_accounts.user_id", ondelete="CASCADE"), index=True, nullable=False)
    token_hash = Column(String, unique=True, index=True, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)


class EmailVerificationToken(Base):
    __tablename__ = "email_verification_tokens"

    id = Column(String, primary_key=True)
    user_id = Column(String, ForeignKey("user_accounts.user_id", ondelete="CASCADE"), index=True, nullable=False)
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
    email_type = Column(String, index=True, nullable=False)  # verification|password_reset|security_notification|test_email
    subject = Column(String, nullable=False)
    status = Column(String, index=True, nullable=False, default="pending")  # pending|retrying|sent|failed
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
