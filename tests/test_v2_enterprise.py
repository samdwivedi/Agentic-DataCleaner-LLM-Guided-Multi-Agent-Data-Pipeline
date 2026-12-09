"""
Comprehensive V2.0 Enterprise API, Multi-Format Ingestion, Safety, Settings & Research Tests.
"""

from __future__ import annotations

import io
import json
import os

os.environ.setdefault("MOCK_CELERY", "true")
os.environ.setdefault("RATE_LIMIT_ENABLED", "false")

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.persistence.models  # noqa: F401
from app.main import app as fastapi_app
from app.persistence import database
from app.persistence.database import Base, get_db

SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"
test_engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture(autouse=True)
def isolated_db(monkeypatch):
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)

    def _override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    prev_override = fastapi_app.dependency_overrides.get(get_db)
    fastapi_app.dependency_overrides[get_db] = _override_get_db
    monkeypatch.setattr(database, "SessionLocal", TestingSessionLocal)
    yield
    if prev_override is not None:
        fastapi_app.dependency_overrides[get_db] = prev_override
    else:
        fastapi_app.dependency_overrides.pop(get_db, None)


client = TestClient(fastapi_app)


def _run_task(url: str, *, json_body: dict | None = None) -> dict:
    resp = client.post(url, json=json_body) if json_body is not None else client.post(url)
    assert resp.status_code == 200, resp.text
    task_id = resp.json()["task_id"]
    status_resp = client.get(f"/pipeline/task/{task_id}")
    assert status_resp.status_code == 200
    payload = status_resp.json()
    assert payload["status"] == "SUCCESS", payload
    return payload["result"]


def _build_excel_bytes() -> bytes:
    buf = io.BytesIO()
    df_customers = pd.DataFrame(
        {
            "customer_id": ["C1", "C2", "C3", "C3", "C5", "C6"],
            "age": [25, None, 40, 40, -5, 190],
            "spend": [120.0, 240.0, 310.0, 310.0, 15000.0, 80.0],
            "tier": ["gold", "Gold", None, "silver", "SILVER", "bronze"],
            "email": ["a@x.com", "b@x.com", "c@x.com", "c@x.com", "d@x.com", "e@x.com"],
        }
    )
    df_orders = pd.DataFrame(
        {
            "order_id": ["O1", "O2", "O3"],
            "amount": [50.0, 75.0, 125.0],
        }
    )
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df_customers.to_excel(writer, sheet_name="Customers", index=False)
        df_orders.to_excel(writer, sheet_name="Orders", index=False)
    buf.seek(0)
    return buf.getvalue()


def test_excel_multisheet_upload_and_sheet_switching():
    xlsx_bytes = _build_excel_bytes()
    resp = client.post(
        "/pipeline/upload",
        files={
            "file": (
                "customers.xlsx",
                xlsx_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["format"] == "xlsx"
    assert set(data["sheet_names"]) == {"Customers", "Orders"}
    assert data["selected_sheet"] == "Customers"
    assert data["row_count"] == 6
    assert data["column_count"] == 5

    sid = data["session_id"]
    switch_resp = client.post(f"/pipeline/{sid}/select-sheet", json={"sheet_name": "Orders"})
    assert switch_resp.status_code == 200, switch_resp.text
    switched = switch_resp.json()
    assert switched["selected_sheet"] == "Orders"
    assert switched["row_count"] == 3
    assert switched["column_count"] == 2


@pytest.mark.parametrize(
    "filename,payload,expected_rows,expected_structure",
    [
        (
            "records.json",
            json.dumps([{"id": 1, "val": 10.5}, {"id": 2, "val": None}]).encode("utf-8"),
            2,
            "records_array",
        ),
        (
            "events.json",
            b'{"id": 1, "score": 90}\n{"id": 2, "score": 85}\n{"id": 3, "score": 92}',
            3,
            "ndjson",
        ),
        (
            "columnar.json",
            json.dumps({"id": [1, 2, 3], "city": ["NY", "SF", "LA"]}).encode("utf-8"),
            3,
            "columnar_dict",
        ),
    ],
)
def test_json_formats_ingestion(filename, payload, expected_rows, expected_structure):
    resp = client.post(
        "/pipeline/upload",
        files={"file": (filename, payload, "application/json")},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["format"] == "json"
    assert body["row_count"] == expected_rows
    assert body["json_structure"] == expected_structure


def test_malformed_and_unsupported_uploads_rejected():
    bad_ext = client.post(
        "/pipeline/upload",
        files={"file": ("notes.txt", b"hello world", "text/plain")},
    )
    assert bad_ext.status_code == 400

    bad_json = client.post(
        "/pipeline/upload",
        files={"file": ("broken.json", b"{not valid json", "application/json")},
    )
    assert bad_json.status_code == 400

    bad_xlsx = client.post(
        "/pipeline/upload",
        files={
            "file": (
                "corrupt.xlsx",
                b"not-an-excel-zip",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert bad_xlsx.status_code == 400


def test_workspace_diagnostics_preview_dryrun_execute_rollback_and_audit():
    csv_data = (
        "customer_id,age,spend,tier,score,email\n"
        "1,28,120.0,gold,88,u1@test.com\n"
        "2,,220.0,Gold,76,u2@test.com\n"
        "3,35,280.0,GOLD,91,u3@test.com\n"
        "3,35,280.0,GOLD,91,u3@test.com\n"
        "4,42,190.0,,84,u4@test.com\n"
        "5,31,14500.0,silver,79,u5@test.com\n"
        "6,29,155.0,SILVER,82,u6@test.com\n"
        "7,38,205.0,bronze,85,u7@test.com\n"
        "8,27,175.0,bronze,80,u8@test.com\n"
        "9,33,165.0,silver,81,u9@test.com\n"
    ).encode("utf-8")

    up = client.post("/pipeline/upload", files={"file": ("clean_me.csv", csv_data, "text/csv")})
    assert up.status_code == 200
    sid = up.json()["session_id"]

    # Workspace listing includes uploaded session
    ws = client.get("/pipeline/sessions")
    assert ws.status_code == 200
    assert any(item["session_id"] == sid for item in ws.json()["sessions"])

    # Run profiling
    _run_task(f"/pipeline/{sid}/analyze")

    # Deep diagnostics & record preview filters
    diag = client.get(f"/pipeline/{sid}/diagnostics")
    assert diag.status_code == 200
    diag_json = diag.json()
    assert "missingness" in diag_json
    assert "anomalies" in diag_json
    assert "histograms" in diag_json

    prev_missing = client.get(f"/pipeline/{sid}/preview?source=original&column=age&filter=missing")
    assert prev_missing.status_code == 200
    assert prev_missing.json()["total_rows"] == 1

    prev_outlier = client.get(f"/pipeline/{sid}/preview?source=original&column=spend&filter=outliers")
    assert prev_outlier.status_code == 200
    assert prev_outlier.json()["total_rows"] >= 1

    # Excessive row drop scenario blocked cleanly by dry-run simulation
    unsafe_actions = [
        {"column": "age", "action": "drop_rows", "reason": "Drop missing", "confidence": 0.9, "parameters": {}},
    ]
    dry_run_safe = client.post(f"/pipeline/{sid}/preview-strategy", json={"actions": unsafe_actions})
    assert dry_run_safe.status_code == 200

    # Full safe cleaning actions covering dedupe, median imputation, category norm, outlier clamp (within scope limit)
    actions = [
        {"column": "customer_id", "action": "remove_duplicates", "reason": "Remove exact duplicate row", "confidence": 0.95, "parameters": {}},
        {"column": "age", "action": "median_imputation", "reason": "Impute missing age", "confidence": 0.9, "parameters": {}},
        {"column": "tier", "action": "standardize_categories", "reason": "Normalize casing", "confidence": 0.9, "parameters": {"case": "title"}},
        {"column": "spend", "action": "cap_outliers", "reason": "Cap upper spend spike", "confidence": 0.88, "parameters": {}},
    ]

    dry_run = client.post(f"/pipeline/{sid}/preview-strategy", json={"actions": actions})
    assert dry_run.status_code == 200
    dry_json = dry_run.json()
    assert dry_json["is_valid"] is True
    assert dry_json["expected_rows_after"] == 9
    assert dry_json["expected_row_loss"] == 1

    # Validate, Execute & Validate Quality
    val_res = _run_task(f"/pipeline/{sid}/validate-strategy", json_body={"actions": actions})
    assert val_res["is_valid"] is True

    exec_res = _run_task(f"/pipeline/{sid}/execute")
    assert exec_res["total_rows_after"] == 9

    qual_res = _run_task(f"/pipeline/{sid}/validate-quality")
    assert "diff_summary" in qual_res
    assert qual_res["diff_summary"]["rows_removed"] == 1
    assert "dimensions_before" in qual_res
    assert "dimensions_after" in qual_res

    # Audit report JSON & CSV + Cleaned exports
    audit_json = client.get(f"/pipeline/{sid}/audit-report?format=json")
    assert audit_json.status_code == 200
    assert audit_json.json()["session_id"] == sid

    audit_csv = client.get(f"/pipeline/{sid}/audit-report?format=csv")
    assert audit_csv.status_code == 200

    dl_xlsx = client.get(f"/pipeline/{sid}/download?format=xlsx")
    assert dl_xlsx.status_code == 200

    # Rollback preserves original dataset while clearing cleaned state
    rb = client.post(f"/pipeline/{sid}/rollback")
    assert rb.status_code == 200
    assert rb.json()["rolled_back"] is True

    state_after_rb = client.get(f"/pipeline/{sid}").json()
    assert state_after_rb["has_cleaned"] is False


def test_excessive_row_drop_and_datatype_conversion():
    csv_data = (
        "id,sparse_col,num_text\n"
        "1,,10\n"
        "2,,20\n"
        "3,,30\n"
        "4,ok,40\n"
        "5,ok,50\n"
    ).encode("utf-8")
    up = client.post("/pipeline/upload", files={"file": ("safety_check.csv", csv_data, "text/csv")})
    assert up.status_code == 200
    sid = up.json()["session_id"]

    # Dropping rows on 60% missing sparse_col exceeds default 20% threshold
    excessive = [{"column": "sparse_col", "action": "drop_rows", "reason": "Remove nulls", "confidence": 0.9, "parameters": {}}]
    dry_excessive = client.post(f"/pipeline/{sid}/preview-strategy", json={"actions": excessive})
    assert dry_excessive.status_code == 200
    assert dry_excessive.json()["is_valid"] is False

    # Safe dtype conversion + constant imputation passes dry-run and executes cleanly
    safe_plan = [
        {"column": "sparse_col", "action": "constant_imputation", "reason": "Fill with Missing", "confidence": 0.9, "parameters": {"value": "Missing"}},
        {"column": "num_text", "action": "convert_datatype", "reason": "Ensure float type", "confidence": 0.95, "parameters": {"target_dtype": "float"}},
    ]
    dry_safe = client.post(f"/pipeline/{sid}/preview-strategy", json={"actions": safe_plan})
    assert dry_safe.status_code == 200
    assert dry_safe.json()["is_valid"] is True

    _run_task(f"/pipeline/{sid}/validate-strategy", json_body={"actions": safe_plan})
    exec_out = _run_task(f"/pipeline/{sid}/execute")
    assert exec_out["total_rows_after"] == 5
    assert exec_out["failed_actions"] == 0


def test_settings_validation_persistence_history_and_reset():
    initial = client.get("/settings")
    assert initial.status_code == 200
    cfg = initial.json()["settings"]
    assert cfg["data_privacy"]["send_raw_rows_to_llm"] is False

    # Reject out-of-range threshold
    bad_cfg = {**cfg, "execution_safety": {**cfg["execution_safety"], "max_row_drop_percentage": 150.0}, "section": "execution_safety"}
    bad_resp = client.put("/settings", json=bad_cfg)
    assert bad_resp.status_code == 400

    # Persist valid update (including trying to flip send_raw_rows_to_llm=True which must stay locked False)
    good_cfg = {
        **cfg,
        "execution_safety": {**cfg["execution_safety"], "max_row_drop_percentage": 12.0},
        "data_privacy": {**cfg["data_privacy"], "send_raw_rows_to_llm": True},
        "section": "execution_safety",
    }
    put_resp = client.put("/settings", json=good_cfg)
    assert put_resp.status_code == 200
    saved = put_resp.json()["settings"]
    assert saved["execution_safety"]["max_row_drop_percentage"] == 12.0
    assert saved["data_privacy"]["send_raw_rows_to_llm"] is False

    hist = client.get("/settings/history")
    assert hist.status_code == 200
    assert len(hist.json()["history"]) >= 1

    reset_resp = client.post("/settings/reset")
    assert reset_resp.status_code == 200
    assert reset_resp.json()["settings"]["execution_safety"]["max_row_drop_percentage"] == 20.0


def test_research_query_modes_and_markdown_export():
    csv_data = (
        "id,metric_a,metric_b\n"
        "1,10,20\n"
        "2,15,30\n"
        "3,20,40\n"
        "4,,50\n"
        "5,120,240\n"
    ).encode("utf-8")
    up = client.post("/pipeline/upload", files={"file": ("metrics.csv", csv_data, "text/csv")})
    assert up.status_code == 200
    sid = up.json()["session_id"]

    # Mode 1: Dataset grounded research
    r1 = client.post(
        "/research/query",
        json={
            "query": "Summarize missingness and anomalies",
            "mode": "data_research",
            "dataset_session_id": sid,
        },
    )
    assert r1.status_code == 200, r1.text
    b1 = r1.json()
    assert b1["statistical_results"]["row_count"] == 5
    chat_id = b1["chat_id"]

    # Mode 2: Deterministic methodology Z-score calculation
    r2 = client.post(
        "/research/query",
        json={
            "query": "Compute Z-score bounds for mean=100 std=10",
            "chat_id": chat_id,
            "mode": "statistical_methodology",
        },
    )
    assert r2.status_code == 200
    b2 = r2.json()
    assert b2["statistical_results"]["upper_3sigma"] == 130.0

    # Export Markdown report
    exp = client.get(f"/research/sessions/{chat_id}/export")
    assert exp.status_code == 200
    assert "Summarize missingness" in exp.text


def test_user_and_admin_auth_portals_and_rbac():
    # Standard User login succeeds on user portal
    u_login = client.post(
        "/auth/login",
        json={"email": "user@agenticdata.ai", "password": "User@1234", "portal": "user"},
    )
    assert u_login.status_code == 200, u_login.text
    u_token = u_login.json()["access_token"]
    assert u_login.json()["user"]["role"] == "user"

    # Standard User cannot log in via Admin portal
    u_admin_attempt = client.post(
        "/auth/login",
        json={"email": "user@agenticdata.ai", "password": "User@1234", "portal": "admin"},
    )
    assert u_admin_attempt.status_code == 403

    # Standard User cannot access /auth/admin/users
    rbac_deny = client.get("/auth/admin/users", headers={"Authorization": f"Bearer {u_token}"})
    assert rbac_deny.status_code == 403

    # Register new standard user & reject duplicate
    reg = client.post(
        "/auth/register",
        json={"name": "New Analyst", "email": "analyst@corp.com", "password": "Password@99"},
    )
    assert reg.status_code == 200
    assert reg.json()["user"]["role"] == "user"

    dup = client.post(
        "/auth/register",
        json={"name": "Dup", "email": "analyst@corp.com", "password": "Password@99"},
    )
    assert dup.status_code == 409

    # Admin login succeeds & lists users + toggles user status
    a_login = client.post(
        "/auth/login",
        json={"email": "admin@agenticdata.ai", "password": "Admin@1234", "portal": "admin"},
    )
    assert a_login.status_code == 200
    a_token = a_login.json()["access_token"]
    assert a_login.json()["user"]["role"] == "admin"

    users_res = client.get("/auth/admin/users", headers={"Authorization": f"Bearer {a_token}"})
    assert users_res.status_code == 200
    users = users_res.json()["users"]
    assert any(u["email"] == "analyst@corp.com" for u in users)

    new_user_id = next(u["id"] for u in users if u["email"] == "analyst@corp.com")
    toggled = client.post(
        f"/auth/admin/users/{new_user_id}/toggle-active",
        headers={"Authorization": f"Bearer {a_token}"},
    )
    assert toggled.status_code == 200
    assert toggled.json()["user"]["is_active"] is False

    # Disabled account cannot sign in
    disabled_login = client.post(
        "/auth/login",
        json={"email": "analyst@corp.com", "password": "Password@99", "portal": "user"},
    )
    assert disabled_login.status_code == 403

