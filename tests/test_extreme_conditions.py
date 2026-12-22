import io

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.persistence.models  # noqa: F401
from app.auth.security import hash_password
from app.main import MAX_UPLOAD_BODY_BYTES
from app.main import app as fastapi_app
from app.orchestration.pipeline import MAX_CSV_COLUMNS
from app.persistence import database
from app.persistence.database import Base, get_db
from app.persistence.models import UserAccount

SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"
test_engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

client = TestClient(fastapi_app)


@pytest.fixture(autouse=True)
def authenticated_client(monkeypatch):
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

    db = TestingSessionLocal()
    db.add(
        UserAccount(
            user_id="usr_extreme_01",
            email="extreme@test.local",
            name="Extreme Tester",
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
        json={"email": "extreme@test.local", "password": "StrongPass1!", "portal": "user"},
    )
    assert login_resp.status_code == 200
    client.headers["X-CSRF-Token"] = client.cookies["agentic_csrf"]

    yield

    if prev is not None:
        fastapi_app.dependency_overrides[get_db] = prev
    else:
        fastapi_app.dependency_overrides.pop(get_db, None)


def test_extreme_column_limit():
    """Test #1: Pipeline rejects files with too many columns."""
    cols = ",".join([f"col_{i}" for i in range(MAX_CSV_COLUMNS + 1)])
    csv_content = f"{cols}\n" + ",".join(["1"] * (MAX_CSV_COLUMNS + 1)) + "\n"
    file_obj = io.BytesIO(csv_content.encode("utf-8"))

    response = client.post(
        "/pipeline/upload",
        files={"file": ("extreme_cols.csv", file_obj, "text/csv")},
    )

    assert response.status_code == 400
    assert "exceeding the maximum" in response.json()["detail"] or "columns" in response.json()["detail"]


def test_extreme_size_limit():
    """Test #2: Pipeline rejects files over the configured streaming upload limit."""
    response = client.post(
        "/pipeline/upload",
        files={"file": ("large.csv", io.BytesIO(b"id,val\n1,2\n"), "text/csv")},
        headers={"content-length": str(MAX_UPLOAD_BODY_BYTES + 1024)},
    )
    assert response.status_code == 413


def test_invalid_utf8_binary_bomb():
    """Test #3: Pipeline rejects non-CSV binary data safely without crashing."""
    binary_data = bytes([0x80, 0x81, 0x82, 0x83] * 1000)
    file_obj = io.BytesIO(binary_data)
    response = client.post(
        "/pipeline/upload",
        files={"file": ("bomb.csv", file_obj, "text/csv")},
    )
    assert response.status_code == 400
    assert "valid UTF-8" in response.json()["detail"]
