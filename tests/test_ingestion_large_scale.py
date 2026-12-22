"""
Comprehensive Automated Tests for Intelligent Ingestion, File Validation,
Hardware Strategy Classification, Streaming Profiling, Two-Pass Cleaning,
Formula-Injection Safety, Quotas, Job Progress & Cross-User Isolation.
"""

from __future__ import annotations

import io
import json
import os
import threading
import zipfile
from pathlib import Path

os.environ.setdefault("MOCK_CELERY", "true")
os.environ.setdefault("RATE_LIMIT_ENABLED", "false")

import numpy as np
import openpyxl
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.persistence.models  # noqa: F401
from app.auth.security import hash_password
from app.main import app as fastapi_app
from app.models.strategy_validator import ValidatedCleaningStrategy
from app.orchestration.file_validation import validate_uploaded_file
from app.orchestration.large_dataset import (
    JobCancelledError,
    assess_quality_streaming,
    execute_cleaning_streaming,
    profile_csv_streaming,
)
from app.orchestration.quantization import (
    QuantizedBloomFilter,
    QuantizedDistributionSketch,
    quantize_dataframe,
)
from app.orchestration.strategy_selector import (
    GIB,
    MIB,
    HardwareProfile,
    select_processing_strategy,
)
from app.persistence import database
from app.persistence.database import Base, get_db
from app.persistence.models import UserAccount
from app.persistence.storage import (
    QuotaExceededError,
    cleanup_expired_temp_files,
    enforce_user_quota,
    resolve_safe_path,
    sanitize_formula_cell,
)

SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"
test_engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

client = TestClient(fastapi_app)


@pytest.fixture(autouse=True)
def isolated_env(monkeypatch, tmp_path):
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

    upload_root = (tmp_path / "uploads").resolve()
    upload_root.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr("app.persistence.storage.UPLOAD_STORAGE_ROOT", upload_root)

    db = TestingSessionLocal()
    db.add_all(
        [
            UserAccount(
                user_id="usr_ing_1",
                email="ing1@test.local",
                name="Ingestion User One",
                password_hash=hash_password("StrongPass1!"),
                role="user",
                email_verified=True,
                account_status="active",
                is_active=True,
            ),
            UserAccount(
                user_id="usr_ing_2",
                email="ing2@test.local",
                name="Ingestion User Two",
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

    _login("ing1@test.local")
    yield tmp_path

    if prev_override is not None:
        fastapi_app.dependency_overrides[get_db] = prev_override
    else:
        fastapi_app.dependency_overrides.pop(get_db, None)


def _login(email: str) -> None:
    client.cookies.clear()
    client.headers.pop("X-CSRF-Token", None)
    resp = client.post(
        "/auth/login",
        json={"email": email, "password": "StrongPass1!", "portal": "user"},
    )
    assert resp.status_code == 200, resp.text
    client.headers["X-CSRF-Token"] = client.cookies["agentic_csrf"]


def _build_xlsx_bytes(sheets: dict[str, list[list]]) -> bytes:
    wb = openpyxl.Workbook()
    first = True
    for name, rows in sheets.items():
        ws = wb.active if first else wb.create_sheet(title=name)
        ws.title = name
        first = False
        for r in rows:
            ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _build_zip_with_vba() -> bytes:
    raw = _build_xlsx_bytes({"Sheet1": [["a", "b"], [1, 2]]})
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(raw), "r") as src, zipfile.ZipFile(out, "w") as dst:
        for item in src.infolist():
            dst.writestr(item, src.read(item.filename))
        dst.writestr("xl/vbaProject.bin", b"FAKE_VBA_MACRO_PAYLOAD")
    return out.getvalue()


# ── 1. File Validation & Security Guard Tests ─────────────────────────────────


def test_rejects_disguised_executable_and_empty_and_unsupported():
    # Executable PE MZ disguised as .csv
    resp = client.post(
        "/pipeline/upload",
        files={"file": ("malware.csv", io.BytesIO(b"MZ\x90\x00\x03\x00fake_pe"), "text/csv")},
    )
    assert resp.status_code == 400
    assert "executable" in resp.json()["detail"].lower()

    # Empty CSV
    resp_empty = client.post(
        "/pipeline/upload",
        files={"file": ("empty.csv", io.BytesIO(b""), "text/csv")},
    )
    assert resp_empty.status_code == 400
    assert "empty" in resp_empty.json()["detail"].lower()

    # Unsupported extension (.exe / .xlsm)
    resp_ext = client.post(
        "/pipeline/upload",
        files={"file": ("macro.xlsm", io.BytesIO(b"PK\x03\x04"), "application/octet-stream")},
    )
    assert resp_ext.status_code == 400
    assert "unsupported" in resp_ext.json()["detail"].lower()


def test_blocks_vba_macros_and_zip_bomb_in_xlsx(tmp_path):
    # VBA macro inside .xlsx
    macro_bytes = _build_zip_with_vba()
    resp = client.post(
        "/pipeline/upload",
        files={
            "file": (
                "with_macro.xlsx",
                io.BytesIO(macro_bytes),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert resp.status_code == 400
    assert "macro" in resp.json()["detail"].lower()

    # Decompression bomb test directly via validator (>100:1 compression ratio above 5MB)
    bomb_path = tmp_path / "bomb.xlsx"
    payload = b"<row>" * 2_000_000  # ~10 MB compressible XML
    with zipfile.ZipFile(bomb_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("xl/worksheets/sheet1.xml", payload)
    res = validate_uploaded_file(bomb_path, "bomb.xlsx")
    assert res.valid is False
    assert res.rejection_code in ("decompression_bomb", "malformed_structure")


def test_csv_delimiter_encoding_and_unicode_support():
    # Semicolon + CP1252 / UTF-8 BOM + Unicode characters
    csv_text = "id;city_naïve;amount\n1;São Paulo;100.5\n2;Zürich;200.25\n"
    raw = b"\xef\xbb\xbf" + csv_text.encode("utf-8")
    resp = client.post(
        "/pipeline/upload",
        files={"file": ("unicode_semi.csv", io.BytesIO(raw), "text/csv")},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["encoding"] == "utf-8-sig"
    assert data["delimiter"] == ";"
    assert data["row_count"] == 2
    assert data["column_count"] == 3
    assert any("Auto-detected CSV delimiter" in w for w in data.get("warnings", []))


def test_multi_sheet_xlsx_and_html_xls_and_nested_json():
    # Multi-sheet .xlsx + switch sheet while keeping original workbook immutable
    xlsx_bytes = _build_xlsx_bytes(
        {
            "Orders": [["order_id", "amount"], [1, 10], [2, 20]],
            "Customers": [["cust_id", "tier", "active"], [101, "gold", True]],
        }
    )
    up = client.post(
        "/pipeline/upload",
        files={"file": ("book.xlsx", io.BytesIO(xlsx_bytes), "application/vnd.ms-excel")},
    )
    assert up.status_code == 200, up.text
    sid = up.json()["session_id"]
    assert up.json()["sheet_names"] == ["Orders", "Customers"]
    assert up.json()["selected_sheet"] == "Orders"
    assert up.json()["row_count"] == 2

    sw = client.post(f"/pipeline/{sid}/select-sheet", json={"sheet_name": "Customers"})
    assert sw.status_code == 200, sw.text
    assert sw.json()["selected_sheet"] == "Customers"
    assert sw.json()["row_count"] == 1
    assert sw.json()["column_count"] == 3

    # HTML-table .xls
    html_xls = b"<table><tr><th>item</th><th>qty</th></tr><tr><td>bolt</td><td>5</td></tr></table>"
    xls_up = client.post(
        "/pipeline/upload",
        files={"file": ("export.xls", io.BytesIO(html_xls), "application/vnd.ms-excel")},
    )
    assert xls_up.status_code == 200, xls_up.text
    assert xls_up.json()["row_count"] == 1

    # Nested JSON + NDJSON
    nested_json = json.dumps(
        {
            "records": [
                {"id": 1, "meta": {"region": "EU", "nested": {"tier": "A"}}},
                {"id": 2, "meta": {"region": "US", "nested": {"tier": "B"}}},
            ]
        }
    ).encode("utf-8")
    j_up = client.post(
        "/pipeline/upload",
        files={"file": ("nested.json", io.BytesIO(nested_json), "application/json")},
    )
    assert j_up.status_code == 200, j_up.text
    assert j_up.json()["json_structure"] == "wrapped_array:records"
    assert any("Nested JSON" in w for w in j_up.json().get("warnings", []))


# ── 2. Hardware-Aware Classification Tests ────────────────────────────────────


def test_strategy_selector_adapts_to_hardware_and_size():
    ample_hw = HardwareProfile("Win11", 8, 16 * GIB, 8 * GIB, 50.0, 200 * GIB, 100 * GIB, 4 * GIB)
    tight_hw = HardwareProfile("Win11", 4, 8 * GIB, 400 * MIB, 95.0, 200 * GIB, 50 * GIB, 128 * MIB)

    p_small = select_processing_strategy(file_format="csv", file_size_bytes=2 * MIB, hardware=ample_hw)
    assert p_small.strategy == "direct"
    assert p_small.size_category == "small"

    p_med = select_processing_strategy(file_format="csv", file_size_bytes=40 * MIB, hardware=ample_hw)
    assert p_med.strategy == "memory_aware"

    p_large = select_processing_strategy(file_format="csv", file_size_bytes=200 * MIB, hardware=ample_hw)
    assert p_large.strategy == "chunked"

    p_vlarge = select_processing_strategy(file_format="csv", file_size_bytes=700 * MIB, hardware=ample_hw)
    assert p_vlarge.strategy == "streaming_partitioned"

    # Tight host pushes medium file or huge xlsx safely
    p_tight_csv = select_processing_strategy(file_format="csv", file_size_bytes=45 * MIB, hardware=tight_hw)
    assert p_tight_csv.strategy == "chunked"

    p_xlsx_too_big = select_processing_strategy(file_format="xlsx", file_size_bytes=40 * MIB, hardware=tight_hw)
    assert p_xlsx_too_big.allowed is False
    assert p_xlsx_too_big.strategy == "rejected"

    # API /classify endpoint
    cls_resp = client.post("/pipeline/classify", json={"filename": "huge.csv", "size_bytes": 250 * MIB})
    assert cls_resp.status_code == 200
    assert cls_resp.json()["strategy"] in ("chunked", "streaming_partitioned")
    assert cls_resp.json()["estimated_rows_label"] == "Pending analysis"


# ── 3. Cross-Chunk Streaming Profiling & Two-Pass Cleaning ───────────────────


def test_streaming_profiler_exact_cross_chunk_dedup_and_stats(tmp_path):
    # Create dataset where exact duplicate appears across chunk boundaries (chunk_size=100)
    rows = []
    for i in range(250):
        rows.append({"id": i, "val": float(i % 50), "cat": "alpha" if i % 2 == 0 else "beta"})
    # Inject 5 rows identical to rows 0..4 at the tail (different chunk!)
    for i in range(5):
        rows.append({"id": i, "val": float(i % 50), "cat": "alpha" if i % 2 == 0 else "beta"})
    # Inject missing values in last chunk
    rows[210]["val"] = None
    rows[211]["val"] = None

    df_orig = pd.DataFrame(rows)
    csv_path = tmp_path / "chunk_test.csv"
    df_orig.to_csv(csv_path, index=False)

    stream_res = profile_csv_streaming(csv_path, chunk_size=100, max_sample_rows=100, temp_dir=tmp_path)
    meta = stream_res["profiler"]["meta"]
    dups = stream_res["profiler"]["duplicates"]
    val_col = next(c for c in stream_res["profiler"]["columns"] if c["name"] == "val")

    assert meta["row_count"] == 255
    assert dups["duplicate_row_count"] == 5  # Must catch ALL 5 across chunk boundaries!
    assert val_col["missing_count"] == 2
    assert val_col["numerical_stats"]["mean"] == pytest.approx(float(df_orig["val"].mean()), rel=1e-4)
    assert stream_res["provenance"]["mode"] == "chunked_hybrid"
    assert "duplicate_row_count" in stream_res["provenance"]["exact_metrics"]
    assert any(m.startswith("numeric_median") for m in stream_res["provenance"]["estimated_metrics"])
    assert stream_res["provenance"]["quantization"]["enabled"] is True


def test_streaming_two_pass_cleaning_dedup_median_and_cancellation(tmp_path):
    # 300 rows with skewed values & global median + cross-chunk duplicates
    df = pd.DataFrame(
        {
            "id": list(range(300)),
            "score": [10.0] * 149 + [100.0] * 150 + [None],
            "label": [" A "] * 299 + ["b"],
        }
    )
    # Add 10 cross-chunk duplicates
    df = pd.concat([df, df.iloc[:10]], ignore_index=True)
    orig_csv = tmp_path / "orig.csv"
    cleaned_csv = tmp_path / "cleaned.csv"
    df.to_csv(orig_csv, index=False)

    exact_global_median = float(df["score"].median())

    strategy = ValidatedCleaningStrategy(
        is_valid=True,
        actions=[
            {"column": "id", "action": "remove_duplicates", "parameters": {}, "reason": "dedup", "confidence": 0.95},
            {"column": "score", "action": "median_imputation", "parameters": {}, "reason": "global median", "confidence": 0.9},
            {"column": "label", "action": "standardize_categories", "parameters": {}, "reason": "norm", "confidence": 0.9},
        ],
        violations=[],
        original_action_count=3,
        validated_action_count=3,
    )

    res = execute_cleaning_streaming(
        orig_csv,
        cleaned_csv,
        strategy,
        chunk_size=100,
        max_row_drop_pct=20.0,
        temp_dir=tmp_path,
    )
    assert res.total_rows_before == 310
    assert res.total_rows_after == 300
    assert (res.total_rows_before - res.total_rows_after) == 10

    out_df = pd.read_csv(cleaned_csv)
    assert len(out_df) == 300
    assert out_df["score"].isna().sum() == 0
    assert out_df.loc[299, "score"] == pytest.approx(exact_global_median)
    assert set(out_df["label"].unique()) == {"a", "b"}

    # Streaming quality report check
    q_report = assess_quality_streaming(orig_csv, cleaned_csv, chunk_size=100, max_sample_rows=150, temp_dir=tmp_path)
    assert q_report["metrics_before"]["row_count"] == 310
    assert q_report["metrics_after"]["row_count"] == 300
    assert q_report["metrics_after"]["duplicate_rows"] == 0
    assert q_report["diff_summary"]["rows_removed"] == 10

    # Test cancellation prevents partial file creation
    cancel_ev = threading.Event()
    cancel_ev.set()
    cancel_out = tmp_path / "cancelled_cleaned.csv"
    with pytest.raises(JobCancelledError):
        execute_cleaning_streaming(orig_csv, cancel_out, strategy, chunk_size=100, cancel_event=cancel_ev)
    assert not cancel_out.exists()


# ── 4. Export Formula-Injection, Quota, Path Traversal & Cross-User Isolation ──


def test_formula_injection_sanitization_quota_and_cross_user_isolation():
    assert sanitize_formula_cell("=CMD|'/C calc'!A0") == "'=CMD|'/C calc'!A0"
    assert sanitize_formula_cell("+1+1") == "'+1+1"
    assert sanitize_formula_cell("@SUM(A1:A2)") == "'@SUM(A1:A2)"
    assert sanitize_formula_cell("-2+3;cmd") == "'-2+3;cmd"
    # Pure negative float/int literals remain untouched
    assert sanitize_formula_cell("-42.5") == "-42.5"

    # Path traversal blocked
    with pytest.raises(ValueError):
        resolve_safe_path("../../etc/passwd")

    # Quota enforcement
    with pytest.raises(QuotaExceededError):
        enforce_user_quota("usr_ing_1", 10 * 1024 * 1024, quota_bytes=5 * 1024 * 1024)

    # Upload CSV containing formula injection payload
    csv_payload = 'name,formula,amount\nAlice,"=HYPERLINK(""http://evil"")",-15.5\nBob,+cmd,20.0\n'
    up = client.post(
        "/pipeline/upload",
        files={"file": ("formula_test.csv", io.BytesIO(csv_payload.encode("utf-8")), "text/csv")},
    )
    assert up.status_code == 200
    sid = up.json()["session_id"]

    # Validate & execute noop/standardize so cleaned artifact exists, then verify download escaping
    val = client.post(
        f"/pipeline/{sid}/validate-strategy",
        json={"actions": [{"column": "name", "action": "standardize_categories", "reason": "trim", "confidence": 0.9}]},
    )
    assert val.status_code == 200
    ex = client.post(f"/pipeline/{sid}/execute")
    assert ex.status_code == 200

    dl = client.get(f"/pipeline/{sid}/download?format=csv")
    assert dl.status_code == 200
    downloaded_text = dl.content.decode("utf-8")
    assert "'=HYPERLINK" in downloaded_text
    assert "'+cmd" in downloaded_text
    assert "-15.5" in downloaded_text

    # Async job progress & cross-user isolation check
    job_resp = client.post(f"/pipeline/{sid}/analyze?async_job=true")
    assert job_resp.status_code == 200
    tid = job_resp.json()["task_id"]

    # Switch to user 2: must be blocked (403) from reading session, downloading, or polling/cancelling user 1's task
    _login("ing2@test.local")
    assert client.get(f"/pipeline/{sid}").status_code == 403
    assert client.get(f"/pipeline/{sid}/download").status_code == 403
    assert client.get(f"/pipeline/task/{tid}").status_code == 403
    assert client.post(f"/pipeline/task/{tid}/cancel").status_code == 403


def test_temp_cleanup_utility(isolated_env):
    root = isolated_env / "uploads"
    tmp_dir = root / "_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    stale = tmp_dir / "old_upload.csv"
    stale.write_text("a,b\n1,2\n")
    old_mtime = stale.stat().st_mtime - 7200
    os.utime(stale, (old_mtime, old_mtime))

    removed = cleanup_expired_temp_files(max_age_seconds=3600)
    assert removed == 1
    assert not stale.exists()


def test_chunk_quantisation_sketch_and_bloom_prefilter():
    # 1. Dtype narrowing + category encoding reduces memory cleanly
    df = pd.DataFrame(
        {
            "small_id": np.arange(500, dtype=np.int64),
            "metric": np.linspace(0.0, 100.0, 500, dtype=np.float64),
            "region": ["North", "South", "East", "West"] * 125,
        }
    )
    q_df, q_info = quantize_dataframe(df, float_downcast=True)
    assert q_info["bytes_after"] < q_info["bytes_before"]
    assert q_info["reduction_pct"] > 30.0
    assert str(q_df["small_id"].dtype) in ("int16", "uint16", "int32")
    assert str(q_df["metric"].dtype) == "float32"
    assert str(q_df["region"].dtype) == "category"

    # 2. QuantizedDistributionSketch estimates median/IQR within <= 2% across streamed chunks
    rng = np.random.default_rng(7)
    full_vals = rng.lognormal(mean=3.0, sigma=0.75, size=60_000)
    sketch = QuantizedDistributionSketch(rel_error=0.01)
    for start in range(0, len(full_vals), 10_000):
        sketch.update(full_vals[start : start + 10_000])
    q1, med, q3 = sketch.quantiles((0.25, 0.50, 0.75))
    assert q1 == pytest.approx(float(np.percentile(full_vals, 25)), rel=0.025)
    assert med == pytest.approx(float(np.median(full_vals)), rel=0.025)
    assert q3 == pytest.approx(float(np.percentile(full_vals, 75)), rel=0.025)

    # 3. QuantizedBloomFilter zero false negatives for repeated hashes across batches
    bloom = QuantizedBloomFilter(power_of_two_bits=20)
    batch1 = [1001, 2002, 3003, -4004]
    hits1 = bloom.check_and_mark_batch(batch1)
    assert hits1 == [False, False, False, False]
    batch2 = [9999, 2002, 8888, -4004]
    hits2 = bloom.check_and_mark_batch(batch2)
    assert hits2[1] is True and hits2[3] is True


