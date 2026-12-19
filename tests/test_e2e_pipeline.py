"""
End-to-End Tests for the Complete Data Cleaning Pipeline.
"""

from __future__ import annotations

import io
import os
from unittest.mock import patch

os.environ.setdefault("MOCK_CELERY", "true")
os.environ.setdefault("RATE_LIMIT_ENABLED", "false")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.persistence.models  # noqa: F401 - Register models
from app.auth.security import hash_password
from app.main import app as fastapi_app
from app.models.strategy import CleaningStrategy
from app.models.strategy_validator import ValidatedCleaningStrategy
from app.persistence import database
from app.persistence.database import Base, get_db
from app.persistence.models import UserAccount
from app.persistence.repository import SessionRepository

# Set up in-memory SQLite database for testing
SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"
engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


fastapi_app.dependency_overrides[get_db] = override_get_db
Base.metadata.create_all(bind=engine)

client = TestClient(fastapi_app)


# ── Helpers ───────────────────────────────────────────────────────────────────


def _run_async_step(url: str, *, json_body: dict | None = None) -> dict:
    """Trigger an async pipeline endpoint and retrieve its Celery task result."""
    response = client.post(url, json=json_body) if json_body is not None else client.post(url)
    assert response.status_code == 200
    payload = response.json()
    assert "task_id" in payload

    status_resp = client.get(f"/pipeline/task/{payload['task_id']}")
    assert status_resp.status_code == 200
    return status_resp.json()


# ── Fixtures ──────────────────────────────────────────────────────────────────


@pytest.fixture(autouse=True)
def setup_database(monkeypatch):
    monkeypatch.setattr(database, "SessionLocal", TestingSessionLocal)
    prev_override = fastapi_app.dependency_overrides.get(get_db)
    fastapi_app.dependency_overrides[get_db] = override_get_db
    Base.metadata.create_all(bind=engine)

    db = TestingSessionLocal()
    db.add(
        UserAccount(
            user_id="usr_e2e_01",
            email="e2e@test.local",
            name="E2E Tester",
            password_hash=hash_password("StrongPass1!"),
            role="user",
            email_verified=True,
            account_status="active",
            is_active=True,
        )
    )
    db.commit()
    db.close()

    client.cookies.clear()
    client.headers.pop("X-CSRF-Token", None)
    login_resp = client.post(
        "/auth/login",
        json={"email": "e2e@test.local", "password": "StrongPass1!", "portal": "user"},
    )
    assert login_resp.status_code == 200
    client.headers["X-CSRF-Token"] = client.cookies["agentic_csrf"]

    yield
    Base.metadata.drop_all(bind=engine)
    if prev_override is not None:
        fastapi_app.dependency_overrides[get_db] = prev_override
    try:
        os.remove("test.db")
    except OSError:
        pass


@pytest.fixture
def synthetic_csv_content():
    """A dirty dataset for E2E testing."""
    return (
        "id,age,category\n"
        "1,25.0,A\n"
        "2,,B\n"  # Missing
        "3,30.0,X\n"  # Invalid category
        "4,400.0,A\n"  # Outlier
        "5,35.0,\n"  # Missing
        "6,26.0,B\n"
        "6,26.0,B\n"  # Duplicate
        "8,,A\n"
        "9,29.0,Y\n"
        "10,31.0,B\n"
    )


@pytest.fixture
def mock_strategy():
    """A valid strategy to mock the LLM output."""
    return CleaningStrategy(
        actions=[
            {
                "column": "age",
                "action": "median_imputation",
                "parameters": {},
                "reason": "Missing values.",
                "confidence": 0.95,
            },
            {
                "column": "id",
                "action": "remove_duplicates",
                "parameters": {},
                "reason": "Duplicate rows found.",
                "confidence": 0.99,
            },
            {
                "column": "age",
                "action": "cap_outliers",
                "parameters": {},
                "reason": "Extreme outlier detected.",
                "confidence": 0.90,
            },
        ]
    )


# ── Tests ─────────────────────────────────────────────────────────────────────


class TestPipelineEndToEnd:
    def test_full_happy_path(self, synthetic_csv_content, mock_strategy):
        # 1. Upload
        file_obj = io.BytesIO(synthetic_csv_content.encode("utf-8"))
        response = client.post(
            "/pipeline/upload",
            files={"file": ("dirty.csv", file_obj, "text/csv")},
        )
        assert response.status_code == 200
        session_id = response.json()["session_id"]

        # 2. Analyze
        task_res = _run_async_step(f"/pipeline/{session_id}/analyze")
        assert task_res["status"] == "SUCCESS"
        analysis = task_res["result"]
        assert "profiler" in analysis
        assert "schema" in analysis
        assert "anomaly" in analysis

        # 3. Strategy (Mocked LLM)
        with patch(
            "app.agents.strategist.agent.StrategistAgent.generate_strategy",
            return_value=mock_strategy,
        ):
            task_res = _run_async_step(f"/pipeline/{session_id}/strategy")
        assert task_res["status"] == "SUCCESS"
        strategy_data = task_res["result"]
        assert len(strategy_data["actions"]) == 3

        # 4. Validate Strategy
        task_res = _run_async_step(
            f"/pipeline/{session_id}/validate-strategy",
            json_body={"actions": strategy_data["actions"]},
        )
        assert task_res["status"] == "SUCCESS"
        validated_data = task_res["result"]
        assert validated_data["is_valid"] is True

        # 5. Execute
        task_res = _run_async_step(f"/pipeline/{session_id}/execute")
        assert task_res["status"] == "SUCCESS"
        execution_data = task_res["result"]
        assert execution_data["successful_actions"] == 3

        # 6. Post-Validation
        task_res = _run_async_step(f"/pipeline/{session_id}/validate-quality")
        assert task_res["status"] == "SUCCESS"
        quality_data = task_res["result"]
        assert quality_data["is_successful"] is True
        assert quality_data["improvement"] > 0

        # 7. Download
        response = client.get(f"/pipeline/{session_id}/download")
        assert response.status_code == 200
        assert "text/csv" in response.headers["content-type"]
        cleaned_csv = response.content.decode("utf-8")
        assert "400.0" not in cleaned_csv  # Outlier capped

    def test_ollama_unavailable(self, synthetic_csv_content, monkeypatch):
        """Test #5: Ollama unavailable handles error cleanly."""
        file_obj = io.BytesIO(synthetic_csv_content.encode("utf-8"))
        session_id = client.post(
            "/pipeline/upload", files={"file": ("test.csv", file_obj, "text/csv")}
        ).json()["session_id"]
        assert _run_async_step(f"/pipeline/{session_id}/analyze")["status"] == "SUCCESS"

        # Point LLM_PROVIDER_URL at an unreachable local port (SSRF query param was removed)
        monkeypatch.setenv("LLM_PROVIDER_URL", "http://localhost:59999/api/generate")
        task_res = _run_async_step(f"/pipeline/{session_id}/strategy")
        assert task_res["status"] == "FAILURE"
        assert "LLM generation failed" in task_res["error"]

    def test_dangerous_strategy(self, synthetic_csv_content):
        """Test #7: Validator catches dangerous strategy (dropping too many columns/rows)."""
        file_obj = io.BytesIO(synthetic_csv_content.encode("utf-8"))
        session_id = client.post(
            "/pipeline/upload", files={"file": ("test.csv", file_obj, "text/csv")}
        ).json()["session_id"]
        assert _run_async_step(f"/pipeline/{session_id}/analyze")["status"] == "SUCCESS"

        dangerous_actions = [
            {"column": "age", "action": "drop_column", "reason": "danger", "confidence": 0.9}
        ] * 10
        task_res = _run_async_step(
            f"/pipeline/{session_id}/validate-strategy",
            json_body={"actions": dangerous_actions},
        )
        assert task_res["status"] == "FAILURE"
        assert "drop_column" in task_res["error"]

    def test_executor_failure_recovery(self, synthetic_csv_content):
        """Test #8: Executor handles failing operation safely."""
        file_obj = io.BytesIO(synthetic_csv_content.encode("utf-8"))
        session_id = client.post(
            "/pipeline/upload", files={"file": ("test.csv", file_obj, "text/csv")}
        ).json()["session_id"]
        assert _run_async_step(f"/pipeline/{session_id}/analyze")["status"] == "SUCCESS"

        actions = [
            {"column": "ghost", "action": "median_imputation", "reason": "test", "confidence": 0.9},
            {"column": "age", "action": "median_imputation", "reason": "test", "confidence": 0.9},
        ]

        with patch("app.agents.strategy_validator.agent.StrategyValidator.validate") as mock_val:
            mock_val.return_value = ValidatedCleaningStrategy(
                is_valid=True,
                actions=actions,
                violations=[],
                original_action_count=2,
                validated_action_count=2,
            )
            val_res = _run_async_step(
                f"/pipeline/{session_id}/validate-strategy",
                json_body={"actions": actions},
            )
            assert val_res["status"] == "SUCCESS"

        exec_res = _run_async_step(f"/pipeline/{session_id}/execute")
        assert exec_res["status"] == "SUCCESS"
        res = exec_res["result"]
        assert res["failed_actions"] == 1
        assert res["successful_actions"] == 1

    def test_post_validation_failure(self, synthetic_csv_content):
        """Test #9: Post-validation flags failure if quality degrades."""
        file_obj = io.BytesIO(synthetic_csv_content.encode("utf-8"))
        session_id = client.post(
            "/pipeline/upload", files={"file": ("test.csv", file_obj, "text/csv")}
        ).json()["session_id"]
        assert _run_async_step(f"/pipeline/{session_id}/analyze")["status"] == "SUCCESS"

        worse_csv = ("id,age,category\n" + ",,\n" * 10).encode("utf-8")

        db = TestingSessionLocal()
        repo = SessionRepository(db)
        repo.save_cleaned_csv(session_id, worse_csv)
        db.close()

        qual_res = _run_async_step(f"/pipeline/{session_id}/validate-quality")
        assert qual_res["status"] == "SUCCESS"
        res = qual_res["result"]
        assert res["is_successful"] is False
        assert res["improvement"] < 0
        assert any(f["dimension"] == "score" for f in res["critical_failures"])

    def test_original_dataset_preservation(self, synthetic_csv_content):
        """Test #10: Original dataset is never modified."""
        file_obj = io.BytesIO(synthetic_csv_content.encode("utf-8"))
        session_id = client.post(
            "/pipeline/upload", files={"file": ("test.csv", file_obj, "text/csv")}
        ).json()["session_id"]

        db = TestingSessionLocal()
        repo = SessionRepository(db)
        original_before = repo.get_original_csv(session_id)
        db.close()

        assert _run_async_step(f"/pipeline/{session_id}/analyze")["status"] == "SUCCESS"

        actions = [
            {"column": "age", "action": "median_imputation", "reason": "test", "confidence": 0.9}
        ]
        assert (
            _run_async_step(
                f"/pipeline/{session_id}/validate-strategy",
                json_body={"actions": actions},
            )["status"]
            == "SUCCESS"
        )
        assert _run_async_step(f"/pipeline/{session_id}/execute")["status"] == "SUCCESS"

        db = TestingSessionLocal()
        repo = SessionRepository(db)
        original_after = repo.get_original_csv(session_id)
        db.close()

        assert original_before == original_after
