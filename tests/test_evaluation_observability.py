"""
Automated Tests for AI Evaluation Framework, OpenTelemetry-Compatible Tracing,
Structured Logging, Tamper-Evident Audits, Alerting, Failure Handling & Admin RBAC.
"""

from __future__ import annotations

import io
import json
import os

os.environ.setdefault("MOCK_CELERY", "true")
os.environ.setdefault("RATE_LIMIT_ENABLED", "false")

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.persistence.models  # noqa: F401
from app.auth.security import hash_password
from app.evaluation.framework import run_benchmark_suite
from app.llm.providers import BaseLLMProvider
from app.main import app as fastapi_app
from app.observability.audit import record_pipeline_audit, verify_audit_chain
from app.observability.context import redact_sensitive
from app.persistence import database
from app.persistence.database import Base, get_db
from app.persistence.models import AlertIncident, EvaluationRun, LlmInvocationLog, PipelineAuditRecord, UserAccount

SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"
test_engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

client = TestClient(fastapi_app)


@pytest.fixture(autouse=True)
def isolated_obs_env(monkeypatch, tmp_path):
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)

    def _override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    prev = fastapi_app.dependency_overrides.get(get_db)
    fastapi_app.dependency_overrides[get_db] = _override_get_db
    monkeypatch.setattr(database, "SessionLocal", TestingSessionLocal)
    monkeypatch.setattr("app.persistence.storage.UPLOAD_STORAGE_ROOT", (tmp_path / "uploads").resolve())
    monkeypatch.setattr("app.evaluation.framework.EVAL_SNAPSHOT_DIR", (tmp_path / "evals").resolve())

    db = TestingSessionLocal()
    db.add_all(
        [
            UserAccount(
                user_id="usr_obs_admin",
                email="obs-admin@test.local",
                name="Obs Admin",
                password_hash=hash_password("StrongPass1!"),
                role="admin",
                email_verified=True,
                account_status="active",
                is_active=True,
            ),
            UserAccount(
                user_id="usr_obs_user1",
                email="obs-user1@test.local",
                name="Obs User 1",
                password_hash=hash_password("StrongPass1!"),
                role="user",
                email_verified=True,
                account_status="active",
                is_active=True,
            ),
            UserAccount(
                user_id="usr_obs_user2",
                email="obs-user2@test.local",
                name="Obs User 2",
                password_hash=hash_password("StrongPass1!"),
                role="user",
                email_verified=True,
                account_status="active",
                is_active=True,
            ),
        ]
    )
    db.commit()
    db.close()

    yield tmp_path

    if prev is not None:
        fastapi_app.dependency_overrides[get_db] = prev
    else:
        fastapi_app.dependency_overrides.pop(get_db, None)


def _login(email: str, portal: str) -> None:
    client.cookies.clear()
    client.headers.pop("X-CSRF-Token", None)
    resp = client.post("/auth/login", json={"email": email, "password": "StrongPass1!", "portal": portal})
    assert resp.status_code == 200, resp.text
    client.headers["X-CSRF-Token"] = client.cookies["agentic_csrf"]


# ── 1. Evaluation & Regression Framework Tests ──────────────────────────────


def test_deterministic_benchmark_and_regression_detection():
    db = TestingSessionLocal()
    try:
        baseline = run_benchmark_suite(db, provider_mode="deterministic_mock", triggered_by="pytest")
        m = baseline["metrics"]
        assert baseline["case_count"] >= 5
        assert m["profiling_precision"] >= 0.9
        assert m["profiling_recall"] >= 0.9
        assert m["profiling_f1"] >= 0.9
        assert m["llm_json_compliance_rate"] == 1.0
        assert m["llm_hallucination_rate"] == 0.0
        assert m["llm_unsafe_suggestion_rate"] == 0.0
        assert m["transform_pass_rate"] == 1.0
        assert baseline["regression_detected"] is False

        # Simulate a broken model proposing hallucinated columns -> must trigger regression
        class _RegressedProvider(BaseLLMProvider):
            def generate_strategy(self, system_prompt: str, user_prompt: str) -> str:
                return json.dumps(
                    {
                        "actions": [
                            {
                                "column": "nonexistent_ghost_column",
                                "action": "drop_column",
                                "parameters": {},
                                "reason": "bad suggestion",
                                "confidence": 0.9,
                            }
                        ]
                    }
                )

        from app.models.strategy import StrategistConfig

        regressed = run_benchmark_suite(
            db,
            provider=_RegressedProvider(StrategistConfig(model_name="broken-model")),
            provider_mode="deterministic_mock",
            model_name="broken-model",
            triggered_by="pytest",
        )
        assert regressed["regression_detected"] is True
        assert regressed["metrics"]["llm_hallucination_rate"] > 0.0
        assert len(regressed["regression_reasons"]) >= 1
    finally:
        db.close()


# ── 2. Distributed Tracing, LLM Failure Logs, Privacy & Audit Integrity ───────


def test_end_to_end_traces_audit_chain_tamper_check_and_failures(monkeypatch):
    _login("obs-user1@test.local", "user")

    # Correlation headers present on HTTP responses
    h_resp = client.get("/auth/me")
    assert h_resp.status_code == 200
    assert h_resp.headers.get("X-Request-ID")
    assert len(h_resp.headers.get("X-Trace-ID", "")) == 32

    # Invalid empty dataset upload tracked cleanly
    bad_up = client.post("/pipeline/upload", files={"file": ("empty.csv", io.BytesIO(b""), "text/csv")})
    assert bad_up.status_code == 400

    # Valid upload -> analyze -> validate -> execute -> verify -> rollback
    csv_bytes = b"id,age,region\n1,25, North \n2,,south\n3,30,east\n1,25, North \n"
    up = client.post("/pipeline/upload", files={"file": ("clean_me.csv", io.BytesIO(csv_bytes), "text/csv")})
    assert up.status_code == 200
    sid = up.json()["session_id"]

    an = client.post(f"/pipeline/{sid}/analyze")
    assert an.status_code == 200
    an_tid = an.json()["task_id"]
    assert client.get(f"/pipeline/task/{an_tid}").json()["status"] == "SUCCESS"

    # Simulate LLM malformed JSON + Timeout in OllamaProvider to verify failure telemetry
    calls = {"n": 0}

    def _mock_post(self, url, json=None):
        calls["n"] += 1
        if calls["n"] == 1:
            class _BadResp:
                def raise_for_status(self): pass
                def json(self): return {"response": "{not valid json", "prompt_eval_count": 40, "eval_count": 10}
            return _BadResp()
        raise httpx.TimeoutException("Simulated timeout")

    monkeypatch.setattr(httpx.Client, "post", _mock_post)
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "1.0")
    st = client.post(f"/pipeline/{sid}/strategy")
    assert st.status_code == 200
    st_res = client.get(f"/pipeline/task/{st.json()['task_id']}").json()
    assert st_res["status"] == "FAILURE"

    # Validate & execute & verify deterministically
    actions = [
        {"column": "id", "action": "remove_duplicates", "parameters": {}, "reason": "dup", "confidence": 0.9},
        {"column": "age", "action": "median_imputation", "parameters": {}, "reason": "med", "confidence": 0.9},
    ]
    val = client.post(f"/pipeline/{sid}/validate-strategy", json={"actions": actions})
    assert client.get(f"/pipeline/task/{val.json()['task_id']}").json()["status"] == "SUCCESS"
    ex = client.post(f"/pipeline/{sid}/execute")
    assert client.get(f"/pipeline/task/{ex.json()['task_id']}").json()["status"] == "SUCCESS"
    vq = client.post(f"/pipeline/{sid}/validate-quality")
    assert client.get(f"/pipeline/task/{vq.json()['task_id']}").json()["status"] == "SUCCESS"
    rb = client.post(f"/pipeline/{sid}/rollback")
    assert rb.status_code == 200

    # User can view ONLY own job audit chain
    my_aud = client.get(f"/observability/my-jobs/{sid}/audit")
    assert my_aud.status_code == 200
    event_names = [r["event_name"] for r in my_aud.json()["records"]]
    for expected in ("JOB_CREATED", "PROFILING_COMPLETED", "HUMAN_APPROVAL", "EXECUTION_COMPLETED", "VERIFICATION_COMPLETED", "ROLLBACK_COMPLETED"):
        assert expected in event_names

    # User 2 cannot access User 1's audit trail
    _login("obs-user2@test.local", "user")
    assert client.get(f"/observability/my-jobs/{sid}/audit").status_code == 403

    # Verify audit hash chain integrity & tamper detection
    db = TestingSessionLocal()
    try:
        llm_logs = db.query(LlmInvocationLog).all()
        assert len(llm_logs) >= 2
        assert any(l.status in ("validation_failed", "timeout") for l in llm_logs)

        assert verify_audit_chain(db)["valid"] is True
        first_rec = db.query(PipelineAuditRecord).order_by(PipelineAuditRecord.seq.asc()).first()
        assert first_rec is not None
        first_rec.summary_json = {"tampered": True}
        db.commit()
        assert verify_audit_chain(db)["valid"] is False
    finally:
        db.close()

    # Privacy redaction check
    sanitized = redact_sensitive({"password": "abc", "token": "xyz", "preview_rows": [{"a": 1}], "safe_col": "ok"})
    assert sanitized["password"] == "[REDACTED]"
    assert sanitized["token"] == "[REDACTED]"
    assert sanitized["safe_col"] == "ok"


# ── 3. Strict Admin Observability RBAC & Alerting Tests ─────────────────────


def test_observability_admin_rbac_alerts_and_evaluation_api():
    # Regular USER must receive 403 Forbidden on ALL admin observability endpoints
    _login("obs-user1@test.local", "user")
    for path in (
        "/observability/admin/summary",
        "/observability/admin/traces",
        "/observability/admin/evaluations",
        "/observability/admin/audit-trail",
        "/observability/admin/logs",
    ):
        assert client.get(path).status_code == 403
    assert client.post("/observability/admin/evaluations/run", json={"provider_mode": "deterministic_mock"}).status_code == 403

    # ADMIN accesses full console, runs evaluation, adjusts alert threshold, acknowledges alert
    _login("obs-admin@test.local", "admin")
    ev_run = client.post("/observability/admin/evaluations/run", json={"provider_mode": "deterministic_mock"})
    assert ev_run.status_code == 200, ev_run.text
    assert ev_run.json()["metrics"]["profiling_f1"] >= 0.9

    # Set impossible F1 threshold (0.99999) + min_disk_free_gb high so alert fires deterministically
    th_resp = client.put(
        "/observability/admin/alerts/thresholds",
        json={
            "max_api_error_rate_pct": 10.0,
            "max_job_failure_rate_pct": 25.0,
            "max_stage_latency_ms": 60000.0,
            "max_llm_error_rate_pct": 30.0,
            "max_memory_load_pct": 99.0,
            "min_disk_free_gb": 999999.0,
            "min_eval_f1": 0.75,
        },
    )
    assert th_resp.status_code == 200
    active = [a for a in th_resp.json()["alerts"] if a["alert_key"] == "resource_pressure" and a["status"] == "active"]
    assert len(active) == 1

    ack = client.post(f"/observability/admin/alerts/{active[0]['id']}/acknowledge")
    assert ack.status_code == 200
    assert ack.json()["status"] == "acknowledged"

    sum_resp = client.get("/observability/admin/summary?hours=24")
    assert sum_resp.status_code == 200
    data = sum_resp.json()
    assert "system" in data and "pipeline" in data and "llm" in data and "data_quality" in data and "alerts" in data

