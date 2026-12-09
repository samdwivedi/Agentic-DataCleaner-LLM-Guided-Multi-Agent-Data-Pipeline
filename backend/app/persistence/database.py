import logging
import os

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import declarative_base, sessionmaker

logger = logging.getLogger(__name__)

# Default to SQLite database in the local project directory
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./pipeline.db")

# For SQLite, we need connect_args to allow multiple threads
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


_PIPELINE_SESSION_EXTRA_COLUMNS: dict[str, str] = {
    "original_raw": "BLOB",
    "filename": "VARCHAR",
    "file_format": "VARCHAR",
    "file_size_bytes": "INTEGER",
    "detected_encoding": "VARCHAR",
    "sheet_name": "VARCHAR",
    "row_count": "INTEGER",
    "column_count": "INTEGER",
    "status": "VARCHAR DEFAULT 'uploaded'",
    "created_at": "DATETIME",
    "updated_at": "DATETIME",
}


def ensure_schema_columns(target_engine: Engine) -> None:
    """Safely add newly introduced columns to existing SQLite/SQL tables if absent."""
    try:
        inspector = inspect(target_engine)
        if "pipeline_sessions" not in inspector.get_table_names():
            return
        existing = {col["name"] for col in inspector.get_columns("pipeline_sessions")}
        with target_engine.begin() as conn:
            for col_name, col_type in _PIPELINE_SESSION_EXTRA_COLUMNS.items():
                if col_name not in existing:
                    conn.execute(
                        text(f"ALTER TABLE pipeline_sessions ADD COLUMN {col_name} {col_type}")
                    )
                    logger.info("Migrated column pipeline_sessions.%s", col_name)
    except Exception as exc:
        logger.warning("Schema column check skipped: %s", exc)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
