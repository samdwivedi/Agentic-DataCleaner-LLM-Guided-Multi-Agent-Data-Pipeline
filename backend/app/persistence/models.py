from datetime import datetime, timezone

from sqlalchemy import JSON, Column, DateTime, ForeignKey, Integer, LargeBinary, String, Text, Boolean

from .database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class PipelineSession(Base):
    __tablename__ = "pipeline_sessions"

    session_id = Column(String, primary_key=True, index=True)
    original_csv = Column(LargeBinary, nullable=False)
    original_raw = Column(LargeBinary, nullable=True)
    cleaned_csv = Column(LargeBinary, nullable=True)

    # Dataset metadata
    filename = Column(String, nullable=True)
    file_format = Column(String, nullable=True, default="csv")
    file_size_bytes = Column(Integer, nullable=True)
    detected_encoding = Column(String, nullable=True, default="utf-8")
    sheet_name = Column(String, nullable=True)
    row_count = Column(Integer, nullable=True)
    column_count = Column(Integer, nullable=True)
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
    password_hash = Column(String, nullable=False)
    role = Column(String, nullable=False, default="user")  # "user" | "admin"
    organization = Column(String, nullable=False, default="AgenticData Workspace")
    is_active = Column(Boolean, nullable=False, default=True)
    last_login_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
