import os
import tempfile

from celery import Celery

REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
MOCK_CELERY = os.environ.get("MOCK_CELERY", "false").lower() == "true"

if MOCK_CELERY:
    # Use memory broker and temp SQLite result backend for local testing without Redis
    _mock_db_path = os.path.join(tempfile.gettempdir(), "ai_cleaner_celery_results.sqlite").replace(
        "\\", "/"
    )
    celery_app = Celery(
        "agent_tasks",
        broker="memory://",
        backend=f"db+sqlite:///{_mock_db_path}",
        include=["app.tasks"],
    )
    celery_app.conf.update(
        task_always_eager=True,
        task_store_eager_result=True,
        task_serializer="json",
        accept_content=["json"],
        result_serializer="json",
        timezone="UTC",
        enable_utc=True,
    )
else:
    celery_app = Celery("agent_tasks", broker=REDIS_URL, backend=REDIS_URL, include=["app.tasks"])
    celery_app.conf.update(
        task_serializer="json",
        accept_content=["json"],
        result_serializer="json",
        timezone="UTC",
        enable_utc=True,
        task_track_started=True,
    )
