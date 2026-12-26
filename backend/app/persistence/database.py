import logging
import os

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

logger = logging.getLogger(__name__)

# Default to SQLite database in the local project directory
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./pipeline.db")

# For SQLite, we need connect_args to allow multiple threads
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


_TABLE_MIGRATIONS: dict[str, dict[str, str]] = {
    "pipeline_sessions": {
        "owner_id": "VARCHAR",
        "original_raw": "BLOB",
        "filename": "VARCHAR",
        "file_format": "VARCHAR",
        "file_size_bytes": "INTEGER",
        "detected_encoding": "VARCHAR",
        "sheet_name": "VARCHAR",
        "row_count": "INTEGER",
        "column_count": "INTEGER",
        "processing_strategy": "VARCHAR DEFAULT 'direct'",
        "size_category": "VARCHAR DEFAULT 'small'",
        "storage_mode": "VARCHAR DEFAULT 'db'",
        "raw_file_path": "VARCHAR",
        "canonical_file_path": "VARCHAR",
        "cleaned_file_path": "VARCHAR",
        "file_sha256": "VARCHAR",
        "ingestion_metadata": "JSON",
        "status": "VARCHAR DEFAULT 'uploaded'",
        "created_at": "DATETIME",
        "updated_at": "DATETIME",
    },
    "research_sessions": {
        "owner_id": "VARCHAR",
    },
    "user_accounts": {
        "email_verified": "BOOLEAN DEFAULT 0",
        "account_status": "VARCHAR DEFAULT 'active'",
        "failed_login_attempts": "INTEGER DEFAULT 0",
        "locked_until": "DATETIME",
        "updated_at": "DATETIME",
    },
}


def ensure_schema_columns(target_engine: Engine) -> None:
    """Safely add newly introduced columns to existing SQLite/SQL tables without losing existing records."""
    try:
        inspector = inspect(target_engine)
        tables = set(inspector.get_table_names())
        for table_name, columns_map in _TABLE_MIGRATIONS.items():
            if table_name not in tables:
                continue
            existing = {col["name"] for col in inspector.get_columns(table_name)}
            with target_engine.begin() as conn:
                for col_name, col_type in columns_map.items():
                    if col_name not in existing:
                        conn.execute(
                            text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_type}")
                        )
                        logger.info("Migrated column %s.%s", table_name, col_name)
    except Exception as exc:
        logger.warning("Schema column check skipped: %s", exc)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
