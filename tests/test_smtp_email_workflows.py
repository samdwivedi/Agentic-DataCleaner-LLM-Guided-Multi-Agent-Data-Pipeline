"""
Comprehensive SMTP Delivery, Error Handling, Template, Expiration, and Admin Diagnostics Tests.
"""

from __future__ import annotations

import asyncio
import base64
import email
import os
import re
import socket
import ssl
import threading
import time
from datetime import timedelta
from email.policy import default as email_policy
from unittest.mock import AsyncMock, patch

import aiosmtplib

os.environ.setdefault("MOCK_CELERY", "true")
os.environ.setdefault("RATE_LIMIT_ENABLED", "false")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.persistence.models  # noqa: F401
from app.auth.dependencies import utcnow
from app.auth.email_service import (
    build_password_reset_email,
    build_security_notification_email,
    build_verification_email,
    get_smtp_diagnostics,
    send_transactional_email_async,
    validate_smtp_config,
)
from app.auth.security import hash_password
from app.main import app as fastapi_app
from app.persistence import database
from app.persistence.database import Base, get_db
from app.persistence.models import (
    AuthSession,
    EmailDeliveryLog,
    EmailVerificationToken,
    PasswordResetToken,
    UserAccount,
)

SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"
smtp_engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=smtp_engine)


@pytest.fixture(autouse=True)
def isolated_smtp_db(monkeypatch):
    Base.metadata.drop_all(bind=smtp_engine)
    Base.metadata.create_all(bind=smtp_engine)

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


def _configure_smtp_env(monkeypatch, *, port: int = 587, use_tls: str = "true") -> None:
    monkeypatch.setenv("SMTP_HOST", "smtp.test.local")
    monkeypatch.setenv("SMTP_PORT", str(port))
    monkeypatch.setenv("SMTP_USERNAME", "mailer@test.local")
    monkeypatch.setenv("SMTP_PASSWORD", "super-secret-pass")
    monkeypatch.setenv("SMTP_FROM_EMAIL", "no-reply@agenticdata.local")
    monkeypatch.setenv("SMTP_FROM_NAME", "AgenticData")
    monkeypatch.setenv("SMTP_USE_TLS", use_tls)
    monkeypatch.setenv("SMTP_TIMEOUT", "5")
    monkeypatch.setenv("APP_BASE_URL", "https://app.agenticdata.example")


def _seed_user(email_addr: str, role: str = "user", verified: bool = True) -> None:
    db = TestingSessionLocal()
    db.add(
        UserAccount(
            user_id=f"usr_{email_addr.split('@')[0]}",
            email=email_addr.lower(),
            name="Test User",
            password_hash=hash_password("StrongPass1!"),
            role=role,
            organization="QA Org",
            email_verified=verified,
            account_status="active" if verified else "pending_verification",
            is_active=True,
        )
    )
    db.commit()
    db.close()


# ── Templates, Config Validation, and XSS Escaping ───────────────────────────


def test_email_templates_html_escaping_and_trusted_base_url(monkeypatch):
    monkeypatch.setenv("APP_BASE_URL", "https://trusted.agenticdata.io/")

    subj, txt, html_out = build_verification_email("alice@example.com", "tok123")
    assert subj == "Verify your AgenticData account"
    assert "https://trusted.agenticdata.io/verify-email?token=tok123" in txt
    assert "24 hours" in html_out
    assert "Agentic" in html_out

    subj2, txt2, html2 = build_password_reset_email("alice@example.com", "rst999")
    assert subj2 == "Reset your AgenticData password"
    assert "https://trusted.agenticdata.io/reset-password?token=rst999" in txt2
    assert "30 minutes" in html2

    subj3, txt3, html3 = build_security_notification_email(
        "<script>alert(1)</script>",
        "Details with <img src=x>",
    )
    assert subj3 == "Important security notification for your AgenticData account"
    assert "<script>" not in html3
    assert "&lt;script&gt;" in html3
    assert "&lt;img src=x&gt;" in html3


def test_startup_smtp_validation_never_leaks_secret(monkeypatch, caplog):
    monkeypatch.delenv("SMTP_HOST", raising=False)
    res_missing = validate_smtp_config()
    assert res_missing["configured"] is False

    _configure_smtp_env(monkeypatch)
    with caplog.at_level("INFO"):
        res_ok = validate_smtp_config()
    assert res_ok["configured"] is True
    assert "super-secret-pass" not in caplog.text


# ── SMTP Error Handling, Retries & Duplicate-Send Prevention ────────────────


def test_smtp_error_classification_retries_and_idempotency(monkeypatch):
    _configure_smtp_env(monkeypatch)
    db = TestingSessionLocal()

    # 1. Invalid credentials -> permanent auth_error, must NOT retry 3x
    mock_auth_fail = AsyncMock(
        side_effect=aiosmtplib.SMTPAuthenticationError(535, "5.7.8 Authentication failed")
    )
    with patch("app.auth.email_service._send_via_aiosmtplib", new=mock_auth_fail):
        ok, info = asyncio.run(
            send_transactional_email_async(
                to_email="u@corp.com",
                subject="Auth Test",
                body_text="hi",
                db=db,
            )
        )
    assert ok is False
    assert info["error_category"] == "auth_error"
    assert mock_auth_fail.await_count == 1

    # 2. TLS failure -> permanent tls_error, fast-fail
    mock_tls_fail = AsyncMock(side_effect=ssl.SSLError("CERTIFICATE_VERIFY_FAILED"))
    with patch("app.auth.email_service._send_via_aiosmtplib", new=mock_tls_fail):
        ok, info = asyncio.run(
            send_transactional_email_async(
                to_email="u@corp.com",
                subject="TLS Test",
                body_text="hi",
                db=db,
            )
        )
    assert ok is False
    assert info["error_category"] == "tls_error"
    assert mock_tls_fail.await_count == 1

    # 3. Invalid recipient / provider 550 rejection -> permanent, no retry
    mock_rcpt_fail = AsyncMock(side_effect=aiosmtplib.SMTPRecipientsRefused({}))
    with patch("app.auth.email_service._send_via_aiosmtplib", new=mock_rcpt_fail):
        ok, info = asyncio.run(
            send_transactional_email_async(
                to_email="bad@corp.com",
                subject="Rcpt Test",
                body_text="hi",
                db=db,
            )
        )
    assert ok is False
    assert info["error_category"] == "recipient_rejected"
    assert mock_rcpt_fail.await_count == 1

    # 4. Transient connection error -> retries with backoff up to 3x, then succeeds
    mock_flaky = AsyncMock(
        side_effect=[
            aiosmtplib.SMTPConnectError("Connection reset"),
            TimeoutError("Socket timed out"),
            "250 2.0.0 OK accepted",
        ]
    )
    with patch("app.auth.email_service._send_via_aiosmtplib", new=mock_flaky), patch(
        "app.auth.email_service.asyncio.sleep", new=AsyncMock()
    ):
        ok, info = asyncio.run(
            send_transactional_email_async(
                to_email="u@corp.com",
                subject="Retry Success",
                body_text="hi",
                idempotency_key="idem-key-1",
                db=db,
            )
        )
    assert ok is True
    assert info["attempt_count"] == 3
    assert mock_flaky.await_count == 3

    # 5. Duplicate-send prevention with same idempotency_key -> does NOT invoke SMTP again
    mock_should_not_call = AsyncMock()
    with patch("app.auth.email_service._send_via_aiosmtplib", new=mock_should_not_call):
        ok2, info2 = asyncio.run(
            send_transactional_email_async(
                to_email="u@corp.com",
                subject="Retry Success",
                body_text="hi",
                idempotency_key="idem-key-1",
                db=db,
            )
        )
    assert ok2 is True
    assert info2.get("duplicate_suppressed") is True
    assert mock_should_not_call.await_count == 0

    # 6. Exhausted timeout -> failed with attempt_count=3
    mock_timeout = AsyncMock(side_effect=TimeoutError("Timed out"))
    with patch("app.auth.email_service._send_via_aiosmtplib", new=mock_timeout), patch(
        "app.auth.email_service.asyncio.sleep", new=AsyncMock()
    ):
        ok3, info3 = asyncio.run(
            send_transactional_email_async(
                to_email="u@corp.com",
                subject="Timeout Exhaust",
                body_text="hi",
                db=db,
            )
        )
    assert ok3 is False
    assert info3["error_category"] == "timeout"
    assert info3["attempt_count"] == 3
    db.close()


# ── Real In-Process Authenticated TCP SMTP Integration Test ──────────────────


class _EphemeralAuthSMTP:
    """Real TCP SMTP listener verifying AUTH PLAIN + MIME capture without mocks."""

    def __init__(self, expected_user: str, expected_pass: str) -> None:
        self.expected_user = expected_user
        self.expected_pass = expected_pass
        self.messages: list[dict] = []
        self.port = 0
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()
        self._stop_event: asyncio.Event | None = None

    def start(self) -> int:
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        assert self._ready.wait(timeout=5)
        return self.port

    def stop(self) -> None:
        if self._loop and self._stop_event:
            self._loop.call_soon_threadsafe(self._stop_event.set)
        if self._thread:
            self._thread.join(timeout=3)

    def _run(self) -> None:
        asyncio.run(self._serve())

    async def _serve(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._stop_event = asyncio.Event()
        srv = await asyncio.start_server(self._handle, "127.0.0.1", 0)
        self.port = srv.sockets[0].getsockname()[1]
        self._ready.set()
        async with srv:
            await self._stop_event.wait()

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        async def send(s: str) -> None:
            writer.write(f"{s}\r\n".encode())
            await writer.drain()

        mail_from = ""
        rcpt_to: list[str] = []
        try:
            await send("220 Ephemeral Test SMTP")
            while True:
                raw = await reader.readline()
                if not raw:
                    break
                line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                up = line.upper()
                if up.startswith("EHLO"):
                    await send("250-Ephemeral Test SMTP")
                    await send("250-AUTH PLAIN")
                    await send("250 SIZE 10485760")
                elif up.startswith("AUTH PLAIN"):
                    b64 = line.split(" ", 2)[2].strip() if len(line.split(" ", 2)) > 2 else ""
                    decoded = base64.b64decode(b64).decode("utf-8")
                    _, u, p = decoded.split("\x00", 2)
                    if u == self.expected_user and p == self.expected_pass:
                        await send("235 2.7.0 OK")
                    else:
                        await send("535 5.7.8 Authentication credentials invalid")
                elif up.startswith("MAIL FROM:"):
                    mail_from = line[10:].strip(" <>")
                    await send("250 OK")
                elif up.startswith("RCPT TO:"):
                    rcpt_to.append(line[8:].strip(" <>"))
                    await send("250 OK")
                elif up == "DATA":
                    await send("354 Start mail input")
                    buf = []
                    while True:
                        d = (await reader.readline()).decode("utf-8", errors="replace").rstrip("\r\n")
                        if d == ".":
                            break
                        buf.append(d[1:] if d.startswith("..") else d)
                    msg = email.message_from_string("\r\n".join(buf), policy=email_policy)
                    text_part = ""
                    html_part = ""
                    for part in msg.walk():
                        if part.get_content_type() == "text/plain":
                            text_part = str(part.get_content())
                        elif part.get_content_type() == "text/html":
                            html_part = str(part.get_content())
                    self.messages.append(
                        {
                            "from": mail_from,
                            "to": rcpt_to,
                            "subject": str(msg.get("Subject")),
                            "text": text_part,
                            "html": html_part,
                        }
                    )
                    await send("250 2.0.0 Queued")
                elif up == "QUIT":
                    await send("221 Bye")
                    break
                else:
                    await send("250 OK")
        finally:
            writer.close()


def test_real_tcp_smtp_registration_verification_reset_and_admin_diagnostics(monkeypatch):
    smtp_srv = _EphemeralAuthSMTP("smtp-user@agenticdata.test", "smtp-pass-987")
    port = smtp_srv.start()
    try:
        monkeypatch.setenv("SMTP_HOST", "127.0.0.1")
        monkeypatch.setenv("SMTP_PORT", str(port))
        monkeypatch.setenv("SMTP_USERNAME", "smtp-user@agenticdata.test")
        monkeypatch.setenv("SMTP_PASSWORD", "smtp-pass-987")
        monkeypatch.setenv("SMTP_FROM_EMAIL", "no-reply@agenticdata.test")
        monkeypatch.setenv("SMTP_FROM_NAME", "AgenticData")
        monkeypatch.setenv("SMTP_USE_TLS", "false")
        monkeypatch.setenv("APP_BASE_URL", "https://portal.agenticdata.test")

        client = TestClient(fastapi_app)

        # 1. Register user -> real SMTP email sent!
        reg = client.post(
            "/auth/register",
            json={
                "name": "Real Mail User",
                "email": "realuser@example.com",
                "password": "StrongPass1!",
                "confirm_password": "StrongPass1!",
                "accept_terms": True,
            },
        )
        assert reg.status_code == 201
        assert reg.json()["email_dispatched"] is True
        assert len(smtp_srv.messages) == 1
        assert smtp_srv.messages[0]["subject"] == "Verify your AgenticData account"
        assert "portal.agenticdata.test/verify-email?token=" in smtp_srv.messages[0]["text"]
        assert "<a href=" in smtp_srv.messages[0]["html"]

        first_tok = re.search(r"token=([^\s]+)", smtp_srv.messages[0]["text"]).group(1)

        # 2. Resend verification invalidates first token and sends new real SMTP email
        resend = client.post("/auth/resend-verification", json={"email": "realuser@example.com"})
        assert resend.status_code == 200
        assert len(smtp_srv.messages) == 2
        second_tok = re.search(r"token=([^\s]+)", smtp_srv.messages[1]["text"]).group(1)
        assert second_tok != first_tok

        # First superseded token rejected, second token works
        assert client.post("/auth/verify-email", json={"token": first_tok}).status_code == 400
        assert client.post("/auth/verify-email", json={"token": second_tok}).status_code == 200

        # 3. Verify expired reset token rejection + real reset + session revocation
        login1 = client.post(
            "/auth/login",
            json={"email": "realuser@example.com", "password": "StrongPass1!", "portal": "user"},
        )
        assert login1.status_code == 200

        fp = client.post("/auth/forgot-password", json={"email": "realuser@example.com"})
        assert fp.status_code == 200
        assert len(smtp_srv.messages) == 3
        assert smtp_srv.messages[2]["subject"] == "Reset your AgenticData password"
        reset_tok = re.search(r"token=([^\s]+)", smtp_srv.messages[2]["text"]).group(1)

        # Backdate token to test expiry rejection cleanly
        db = TestingSessionLocal()
        prt = db.query(PasswordResetToken).first()
        prt.expires_at = utcnow() - timedelta(minutes=5)
        db.commit()
        db.close()

        assert (
            client.post(
                "/auth/reset-password",
                json={
                    "token": reset_tok,
                    "password": "UpdatedPass2!",
                    "confirm_password": "UpdatedPass2!",
                },
            ).status_code
            == 400
        )

        # Re-request reset and verify valid token works and invalidates existing sessions
        fp2 = client.post("/auth/forgot-password", json={"email": "realuser@example.com"})
        assert fp2.status_code == 200
        reset_tok2 = re.search(r"token=([^\s]+)", smtp_srv.messages[3]["text"]).group(1)

        assert (
            client.post(
                "/auth/reset-password",
                json={
                    "token": reset_tok2,
                    "password": "UpdatedPass2!",
                    "confirm_password": "UpdatedPass2!",
                },
            ).status_code
            == 200
        )

        # Old client session was revoked on password reset
        assert client.get("/auth/me").status_code == 401

        # 4. Admin SMTP Diagnostics & Live Send Test Email
        _seed_user("admin-smtp@example.com", role="admin", verified=True)
        adm = TestClient(fastapi_app)
        assert (
            adm.post(
                "/auth/login",
                json={"email": "admin-smtp@example.com", "password": "StrongPass1!", "portal": "admin"},
            ).status_code
            == 200
        )
        adm.headers["X-CSRF-Token"] = adm.cookies["agentic_csrf"]

        # Standard user cannot access SMTP diagnostics
        u_client = TestClient(fastapi_app)
        assert (
            u_client.post(
                "/auth/login",
                json={"email": "realuser@example.com", "password": "UpdatedPass2!", "portal": "user"},
            ).status_code
            == 200
        )
        u_client.headers["X-CSRF-Token"] = u_client.cookies["agentic_csrf"]
        assert u_client.get("/auth/admin/smtp-status").status_code == 403
        assert (
            u_client.post("/auth/admin/smtp-test", json={"recipient_email": "x@y.com"}).status_code
            == 403
        )

        # Admin diagnostic test
        test_res = adm.post("/auth/admin/smtp-test", json={"recipient_email": "qa@example.com"})
        assert test_res.status_code == 200
        data = test_res.json()
        assert data["accepted"] is True
        assert data["verified"] is True
        assert data["checks"]["connection"] is True
        assert data["checks"]["authentication"] is True
        assert data["checks"]["submission"] is True

        diag_res = adm.get("/auth/admin/smtp-status")
        assert diag_res.status_code == 200
        diag = diag_res.json()
        assert diag["verified"] is True
        assert diag["configured"] is True
        assert "smtp-pass-987" not in str(diag)
        assert diag["last_success"]["recipient_email"] == "qa@example.com"
    finally:
        smtp_srv.stop()

