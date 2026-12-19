"""
Comprehensive Authentication, Google OAuth, Password Recovery, RBAC & OWASP Security Tests.
"""

from __future__ import annotations

import os
from unittest.mock import MagicMock, patch

import httpx

os.environ.setdefault("MOCK_CELERY", "true")
os.environ.setdefault("RATE_LIMIT_ENABLED", "false")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.persistence.models  # noqa: F401
from app.auth.security import hash_password
from app.main import app as fastapi_app
from app.persistence import database
from app.persistence.database import Base, get_db
from app.persistence.models import AuditEvent, AuthSession, OAuthIdentity, PasswordResetToken, UserAccount

SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"
sec_engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=sec_engine)


@pytest.fixture(autouse=True)
def isolated_sec_db(monkeypatch):
    Base.metadata.drop_all(bind=sec_engine)
    Base.metadata.create_all(bind=sec_engine)

    def _override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    prev = fastapi_app.dependency_overrides.get(get_db)
    fastapi_app.dependency_overrides[get_db] = _override_get_db
    monkeypatch.setattr(database, "SessionLocal", TestingSessionLocal)
    yield
    if prev is not None:
        fastapi_app.dependency_overrides[get_db] = prev
    else:
        fastapi_app.dependency_overrides.pop(get_db, None)


def _new_client() -> TestClient:
    return TestClient(fastapi_app)


def _seed_account(
    *,
    user_id: str,
    email: str,
    password: str,
    role: str = "user",
    verified: bool = True,
    active: bool = True,
) -> None:
    db = TestingSessionLocal()
    db.add(
        UserAccount(
            user_id=user_id,
            email=email.lower(),
            name=f"{role.title()} Account",
            password_hash=hash_password(password),
            role=role,
            organization="Security Org",
            email_verified=verified,
            account_status="active" if (verified and active) else ("disabled" if not active else "pending_verification"),
            is_active=active,
        )
    )
    db.commit()
    db.close()


# ── Phase 12A: User Registration, Verification, Login, Reset & Logout ─────────


def test_user_registration_verification_login_password_reset_and_logout():
    client = _new_client()
    captured_verify_tokens: list[str] = []
    captured_reset_tokens: list[str] = []

    def _capture_verify(email: str, raw_token: str) -> bool:
        captured_verify_tokens.append(raw_token)
        return True

    def _capture_reset(email: str, raw_token: str) -> bool:
        captured_reset_tokens.append(raw_token)
        return True

    with patch("app.api.routes.auth.send_verification_email", side_effect=_capture_verify):
        # Reject short (<8) -> 422 and weak (no uppercase/digit) -> 400
        short_pw = client.post(
            "/auth/register",
            json={
                "name": "Alice",
                "email": "alice@example.com",
                "password": "weak",
                "confirm_password": "weak",
                "accept_terms": True,
            },
        )
        assert short_pw.status_code == 422

        weak = client.post(
            "/auth/register",
            json={
                "name": "Alice",
                "email": "alice@example.com",
                "password": "weakpassword",
                "confirm_password": "weakpassword",
                "accept_terms": True,
            },
        )
        assert weak.status_code == 400

        # Reject missing terms acceptance
        no_terms = client.post(
            "/auth/register",
            json={
                "name": "Alice",
                "email": "alice@example.com",
                "password": "StrongPass1!",
                "confirm_password": "StrongPass1!",
                "accept_terms": False,
            },
        )
        assert no_terms.status_code == 400

        # Successful registration -> unverified, USER role forced
        reg = client.post(
            "/auth/register",
            json={
                "name": "Alice",
                "email": "alice@example.com",
                "password": "StrongPass1!",
                "confirm_password": "StrongPass1!",
                "role": "admin",  # Attempted privilege injection ignored
                "accept_terms": True,
            },
        )
        assert reg.status_code == 201
        assert len(captured_verify_tokens) == 1

        # Duplicate email rejected
        dup = client.post(
            "/auth/register",
            json={
                "name": "Alice 2",
                "email": "alice@example.com",
                "password": "StrongPass1!",
                "confirm_password": "StrongPass1!",
                "accept_terms": True,
            },
        )
        assert dup.status_code == 409

    # Login blocked before email verification
    unverified_login = client.post(
        "/auth/login",
        json={"email": "alice@example.com", "password": "StrongPass1!", "portal": "user"},
    )
    assert unverified_login.status_code == 403

    # Verify email using single-use token
    v_resp = client.post("/auth/verify-email", json={"token": captured_verify_tokens[0]})
    assert v_resp.status_code == 200
    assert v_resp.json()["verified"] is True

    # Replay verification token fails
    replay_v = client.post("/auth/verify-email", json={"token": captured_verify_tokens[0]})
    assert replay_v.status_code == 400

    # Login succeeds with HttpOnly cookie + CSRF cookie
    login_resp = client.post(
        "/auth/login",
        json={"email": "alice@example.com", "password": "StrongPass1!", "portal": "user"},
    )
    assert login_resp.status_code == 200
    assert login_resp.json()["user"]["role"] == "user"
    assert "agentic_session" in client.cookies
    assert "agentic_csrf" in client.cookies
    assert "access_token" not in login_resp.json()  # No raw token leaked to body

    me = client.get("/auth/me")
    assert me.status_code == 200
    assert me.json()["user"]["email"] == "alice@example.com"

    # Forgot Password always returns generic 200 for unknown or real emails
    with patch("app.api.routes.auth.send_password_reset_email", side_effect=_capture_reset):
        unknown_fp = client.post("/auth/forgot-password", json={"email": "nobody@example.com"})
        assert unknown_fp.status_code == 200
        assert len(captured_reset_tokens) == 0

        real_fp = client.post("/auth/forgot-password", json={"email": "alice@example.com"})
        assert real_fp.status_code == 200
        assert len(captured_reset_tokens) == 1

    # Verify reset token is hashed in DB (plaintext never persisted)
    db = TestingSessionLocal()
    reset_row = db.query(PasswordResetToken).first()
    assert reset_row is not None
    assert reset_row.token_hash != captured_reset_tokens[0]
    db.close()

    # Complete Password Reset -> revokes old sessions
    reset_ok = client.post(
        "/auth/reset-password",
        json={
            "token": captured_reset_tokens[0],
            "password": "NewStrongPass2!",
            "confirm_password": "NewStrongPass2!",
        },
    )
    assert reset_ok.status_code == 200

    # Token reuse blocked
    reset_replay = client.post(
        "/auth/reset-password",
        json={
            "token": captured_reset_tokens[0],
            "password": "NewStrongPass3!",
            "confirm_password": "NewStrongPass3!",
        },
    )
    assert reset_replay.status_code == 400

    # Old password fails, new password works, logout invalidates session
    old_pw = client.post(
        "/auth/login",
        json={"email": "alice@example.com", "password": "StrongPass1!", "portal": "user"},
    )
    assert old_pw.status_code == 401

    new_login = client.post(
        "/auth/login",
        json={"email": "alice@example.com", "password": "NewStrongPass2!", "portal": "user"},
    )
    assert new_login.status_code == 200
    csrf_tok = client.cookies["agentic_csrf"]

    out_resp = client.post("/auth/logout", headers={"X-CSRF-Token": csrf_tok})
    assert out_resp.status_code == 200
    assert client.get("/auth/me").status_code == 401


# ── Phase 12B: Brute-Force Lockout, CSRF & Open Redirect ──────────────────────


def test_bruteforce_lockout_csrf_protection_and_open_redirect(monkeypatch):
    _seed_account(user_id="usr_lock_1", email="victim@corp.com", password="CorrectPassword1!")
    client = _new_client()

    # 4 failed attempts return 401, 5th locks account with 423
    for idx in range(4):
        r = client.post(
            "/auth/login",
            json={"email": "victim@corp.com", "password": "WrongPassword1!", "portal": "user"},
        )
        assert r.status_code == 401, idx

    fifth = client.post(
        "/auth/login",
        json={"email": "victim@corp.com", "password": "WrongPassword1!", "portal": "user"},
    )
    assert fifth.status_code == 423

    # Even correct password is locked until expiry
    locked = client.post(
        "/auth/login",
        json={"email": "victim@corp.com", "password": "CorrectPassword1!", "portal": "user"},
    )
    assert locked.status_code == 423

    # Seed verified active user to test CSRF + Open Redirect
    _seed_account(user_id="usr_csrf_1", email="csrf@corp.com", password="StrongPassword1!")
    assert (
        client.post(
            "/auth/login",
            json={"email": "csrf@corp.com", "password": "StrongPassword1!", "portal": "user"},
        ).status_code
        == 200
    )

    # Cookie mutation without X-CSRF-Token header -> 403
    no_csrf = client.post("/pipeline/upload", files={"file": ("t.csv", b"a,b\n1,2\n", "text/csv")})
    assert no_csrf.status_code == 403

    # Cookie logout without X-CSRF-Token header -> 403
    no_csrf_out = client.post("/auth/logout")
    assert no_csrf_out.status_code == 403

    # Open Redirect check on Google OAuth init (validates next= strictly relative)
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "test-cid.apps.googleusercontent.com")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "test-secret")
    oauth_init = client.get(
        "/auth/google/login?portal=user&next=https://evil.example.com/phish",
        follow_redirects=False,
    )
    assert oauth_init.status_code == 302
    assert "agentic_oauth_tx" in oauth_init.cookies

    from app.auth.security import verify_oauth_state

    signed_tx = oauth_init.cookies["agentic_oauth_tx"]
    tx = verify_oauth_state(signed_tx)
    assert tx["next"] == "/dashboard"  # Evil external URL neutralized


# ── Phase 12C: Google OAuth Callback Security & Admin Allowlist ───────────────


def test_google_oauth_flow_state_tampering_and_admin_allowlist(monkeypatch):
    client = _new_client()

    # Unconfigured OAuth -> 503
    monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)
    monkeypatch.delenv("GOOGLE_CLIENT_SECRET", raising=False)
    assert client.get("/auth/google/login", follow_redirects=False).status_code == 503

    monkeypatch.setenv("GOOGLE_CLIENT_ID", "cid-123")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "csec-123")
    monkeypatch.setenv("ADMIN_ALLOWLIST_EMAILS", "boss@enterprise.ai")

    # Tampered state blocked cleanly (400)
    init_user = client.get("/auth/google/login?portal=user", follow_redirects=False)
    assert init_user.status_code == 302
    tampered_cb = client.get("/auth/google/callback?code=abc&state=tampered", follow_redirects=False)
    assert tampered_cb.status_code == 400

    # Mock Google token + tokeninfo response for normal user
    from app.auth.security import verify_oauth_state

    tx_user = verify_oauth_state(init_user.cookies["agentic_oauth_tx"])

    async def _fake_post(self, url, **kwargs):
        m = MagicMock()
        m.raise_for_status = MagicMock()
        m.json.return_value = {"id_token": "fake-jwt", "access_token": "fake-at"}
        return m

    async def _fake_get_regular(self, url, **kwargs):
        m = MagicMock()
        m.raise_for_status = MagicMock()
        m.json.return_value = {
            "aud": "cid-123",
            "nonce": tx_user["nonce"],
            "sub": "google-sub-001",
            "email": "regular.google@gmail.com",
            "email_verified": "true",
            "name": "Regular Google User",
        }
        return m

    with patch.object(httpx.AsyncClient, "post", new=_fake_post), patch.object(
        httpx.AsyncClient, "get", new=_fake_get_regular
    ):
        cb = client.get(
            f"/auth/google/callback?code=goodcode&state={tx_user['state']}",
            follow_redirects=False,
        )
        assert cb.status_code == 302
        assert cb.headers["location"].endswith("/dashboard")

    # Verify OAuthIdentity & USER role created
    me = client.get("/auth/me")
    assert me.status_code == 200
    assert me.json()["user"]["role"] == "user"

    # Attempt Admin Google OAuth with non-allowlisted Gmail -> blocked to /admin/login?error=admin_unauthorized
    client2 = _new_client()
    init_admin_bad = client2.get("/auth/google/login?portal=admin", follow_redirects=False)
    tx_admin_bad = verify_oauth_state(init_admin_bad.cookies["agentic_oauth_tx"])

    async def _fake_get_non_admin(self, url, **kwargs):
        m = MagicMock()
        m.raise_for_status = MagicMock()
        m.json.return_value = {
            "aud": "cid-123",
            "nonce": tx_admin_bad["nonce"],
            "sub": "google-sub-001",
            "email": "regular.google@gmail.com",
            "email_verified": "true",
            "name": "Regular Google User",
        }
        return m

    with patch.object(httpx.AsyncClient, "post", new=_fake_post), patch.object(
        httpx.AsyncClient, "get", new=_fake_get_non_admin
    ):
        cb_bad = client2.get(
            f"/auth/google/callback?code=goodcode&state={tx_admin_bad['state']}",
            follow_redirects=False,
        )
        assert cb_bad.status_code == 302
        assert "admin_unauthorized" in cb_bad.headers["location"]
        assert client2.get("/auth/me").status_code == 401


# ── Phase 12D: Admin RBAC & Cross-User Dataset IDOR Prevention ────────────────


def test_rbac_admin_governance_and_cross_user_isolation():
    _seed_account(user_id="usr_a", email="usera@corp.com", password="UserAPass1!", role="user")
    _seed_account(user_id="usr_b", email="userb@corp.com", password="UserBPass1!", role="user")
    _seed_account(user_id="adm_1", email="admin@corp.com", password="AdminPass1!", role="admin")
    _seed_account(
        user_id="adm_disabled",
        email="disabledadmin@corp.com",
        password="AdminPass1!",
        role="admin",
        active=False,
    )

    unauth_client = _new_client()
    assert unauth_client.get("/pipeline/sessions").status_code == 401
    assert unauth_client.post("/pipeline/upload", files={"file": ("a.csv", b"a,b\n1,2\n", "text/csv")}).status_code == 401
    assert unauth_client.get("/pipeline/task/fake-id").status_code == 401
    assert unauth_client.get("/settings").status_code == 401
    assert unauth_client.put("/settings", json={"section": "general"}).status_code == 401
    assert unauth_client.post("/settings/reset").status_code == 401
    assert unauth_client.post("/settings/test-connection").status_code == 401
    assert unauth_client.post("/research/query", json={"query": "hello"}).status_code == 401
    assert unauth_client.get("/research/sessions").status_code == 401
    assert unauth_client.get("/auth/me").status_code == 401
    assert unauth_client.get("/auth/admin/overview").status_code == 401
    assert unauth_client.get("/auth/admin/users").status_code == 401
    assert unauth_client.get("/auth/admin/audit-logs").status_code == 401
    assert unauth_client.post("/auth/admin/users/fake/toggle-active").status_code == 401

    # Disabled admin cannot sign in
    assert (
        unauth_client.post(
            "/auth/login",
            json={"email": "disabledadmin@corp.com", "password": "AdminPass1!", "portal": "admin"},
        ).status_code
        == 403
    )

    # User A logs in, uploads a dataset
    client_a = _new_client()
    assert (
        client_a.post(
            "/auth/login",
            json={"email": "usera@corp.com", "password": "UserAPass1!", "portal": "user"},
        ).status_code
        == 200
    )
    client_a.headers["X-CSRF-Token"] = client_a.cookies["agentic_csrf"]

    # Standard user cannot log in to Admin portal or invoke Admin / Settings endpoints
    assert (
        client_a.post(
            "/auth/login",
            json={"email": "usera@corp.com", "password": "UserAPass1!", "portal": "admin"},
        ).status_code
        == 403
    )
    assert client_a.get("/auth/admin/overview").status_code == 403
    assert client_a.get("/auth/admin/users").status_code == 403
    assert client_a.post("/auth/admin/users/usr_b/role", json={"role": "admin"}).status_code == 403
    assert client_a.put("/settings", json={"section": "general"}).status_code == 403

    up_a = client_a.post(
        "/pipeline/upload",
        files={"file": ("secret_a.csv", b"id,val\n1,100\n2,200\n", "text/csv")},
    )
    assert up_a.status_code == 200
    sid_a = up_a.json()["session_id"]

    # User B logs in & attempts IDOR on User A's dataset & session -> strictly 403!
    client_b = _new_client()
    assert (
        client_b.post(
            "/auth/login",
            json={"email": "userb@corp.com", "password": "UserBPass1!", "portal": "user"},
        ).status_code
        == 200
    )
    client_b.headers["X-CSRF-Token"] = client_b.cookies["agentic_csrf"]

    assert client_b.get("/pipeline/sessions").json()["summary"]["total_datasets"] == 0
    assert client_b.get(f"/pipeline/{sid_a}").status_code == 403
    assert client_b.delete(f"/pipeline/{sid_a}").status_code == 403
    assert (
        client_b.post(
            "/research/query",
            json={"query": "Inspect A", "mode": "data_research", "dataset_session_id": sid_a},
        ).status_code
        == 403
    )

    # Admin logs in -> accesses /auth/admin/overview, /audit-logs, toggles User B & updates settings,
    # while User A's private dataset remains isolated unless owned!
    admin_client = _new_client()
    assert (
        admin_client.post(
            "/auth/login",
            json={"email": "admin@corp.com", "password": "AdminPass1!", "portal": "admin"},
        ).status_code
        == 200
    )
    admin_client.headers["X-CSRF-Token"] = admin_client.cookies["agentic_csrf"]

    ov = admin_client.get("/auth/admin/overview")
    assert ov.status_code == 200
    assert ov.json()["metrics"]["total_users"] == 4
    assert ov.json()["metrics"]["total_datasets_processed"] == 1

    # Admin cannot self-disable or self-demote
    assert admin_client.post("/auth/admin/users/adm_1/toggle-active").status_code == 400
    assert admin_client.post("/auth/admin/users/adm_1/role", json={"role": "user"}).status_code == 400

    # Admin disables User B -> User B active session revoked (401) and re-login blocked (403)
    disable_b = admin_client.post("/auth/admin/users/usr_b/toggle-active")
    assert disable_b.status_code == 200
    assert disable_b.json()["user"]["is_active"] is False
    assert client_b.get("/auth/me").status_code == 401
    assert (
        client_b.post(
            "/auth/login",
            json={"email": "userb@corp.com", "password": "UserBPass1!", "portal": "user"},
        ).status_code
        == 403
    )

    # Audit logs capture cross-user denial and admin action
    logs = admin_client.get("/auth/admin/audit-logs")
    assert logs.status_code == 200
    actions = {ev["action"] for ev in logs.json()["events"]}
    assert "CROSS_USER_ACCESS_DENIED" in actions
    assert "ADMIN_TOGGLE_USER" in actions
    assert "FORBIDDEN_ADMIN_ACCESS" in actions

