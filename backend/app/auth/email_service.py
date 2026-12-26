from __future__ import annotations

import asyncio
import html
import logging
import os
import ssl
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import formataddr
from typing import Any

import aiosmtplib
from app.auth.security import is_valid_email
from app.persistence.models import EmailDeliveryLog
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

_MAX_RETRY_ATTEMPTS = 3
_RETRY_BACKOFF_SECONDS = (0.5, 1.5)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _app_base_url() -> str:
    raw = os.getenv("APP_BASE_URL", "http://localhost:3000").strip().rstrip("/")
    if raw.startswith(("http://", "https://")):
        return raw
    return "http://localhost:3000"


@dataclass(frozen=True)
class SmtpConfig:
    host: str
    port: int
    username: str
    password: str
    from_email: str
    from_name: str
    use_tls: bool
    timeout_seconds: float
    tls_mode: str  # implicit_tls | starttls | plain
    is_configured: bool
    config_error: str | None = None


def get_smtp_config() -> SmtpConfig:
    host = os.getenv("SMTP_HOST", "").strip()
    port_raw = os.getenv("SMTP_PORT", "587").strip()
    username = (os.getenv("SMTP_USERNAME") or os.getenv("SMTP_USER") or "").strip()
    password = os.getenv("SMTP_PASSWORD", "")
    from_email = (
        os.getenv("SMTP_FROM_EMAIL")
        or os.getenv("SMTP_FROM")
        or username
        or "no-reply@agenticdata.local"
    ).strip()
    # Allow "Name <email>" in SMTP_FROM cleanly
    if "<" in from_email and ">" in from_email:
        from_email = from_email.split("<", 1)[1].split(">", 1)[0].strip()

    from_name = (os.getenv("SMTP_FROM_NAME") or "AgenticData").strip()
    use_tls = os.getenv("SMTP_USE_TLS", "true").strip().lower() == "true"

    try:
        port = int(port_raw)
    except ValueError:
        port = 587
        return SmtpConfig(
            host=host,
            port=port,
            username=username,
            password=password,
            from_email=from_email,
            from_name=from_name,
            use_tls=use_tls,
            timeout_seconds=15.0,
            tls_mode="starttls",
            is_configured=False,
            config_error=f"Invalid SMTP_PORT value: '{port_raw}'.",
        )

    try:
        timeout_seconds = max(3.0, min(60.0, float(os.getenv("SMTP_TIMEOUT", "15").strip())))
    except ValueError:
        timeout_seconds = 15.0

    if port == 465:
        tls_mode = "implicit_tls"
    elif use_tls:
        tls_mode = "starttls"
    else:
        tls_mode = "plain"

    if not host:
        return SmtpConfig(
            host="",
            port=port,
            username=username,
            password=password,
            from_email=from_email,
            from_name=from_name,
            use_tls=use_tls,
            timeout_seconds=timeout_seconds,
            tls_mode=tls_mode,
            is_configured=False,
            config_error="SMTP_HOST is not configured.",
        )

    if not is_valid_email(from_email):
        return SmtpConfig(
            host=host,
            port=port,
            username=username,
            password=password,
            from_email=from_email,
            from_name=from_name,
            use_tls=use_tls,
            timeout_seconds=timeout_seconds,
            tls_mode=tls_mode,
            is_configured=False,
            config_error="SMTP_FROM_EMAIL is not a valid email address.",
        )

    if (username and not password) or (password and not username):
        return SmtpConfig(
            host=host,
            port=port,
            username=username,
            password=password,
            from_email=from_email,
            from_name=from_name,
            use_tls=use_tls,
            timeout_seconds=timeout_seconds,
            tls_mode=tls_mode,
            is_configured=False,
            config_error="Both SMTP_USERNAME and SMTP_PASSWORD must be provided together when SMTP authentication is used.",
        )

    return SmtpConfig(
        host=host,
        port=port,
        username=username,
        password=password,
        from_email=from_email,
        from_name=from_name,
        use_tls=use_tls,
        timeout_seconds=timeout_seconds,
        tls_mode=tls_mode,
        is_configured=True,
        config_error=None,
    )


def is_smtp_configured() -> bool:
    return get_smtp_config().is_configured


def validate_smtp_config() -> dict[str, Any]:
    """Validate SMTP configuration on startup without logging secret credentials."""
    cfg = get_smtp_config()
    if not cfg.is_configured:
        logger.warning("SMTP startup validation: unconfigured/invalid (%s).", cfg.config_error)
        return {"configured": False, "error": cfg.config_error}

    logger.info(
        "SMTP startup validation passed (host=%s, port=%s, tls_mode=%s, from=%s, auth=%s).",
        cfg.host,
        cfg.port,
        cfg.tls_mode,
        cfg.from_email,
        bool(cfg.username),
    )
    return {
        "configured": True,
        "host": cfg.host,
        "port": cfg.port,
        "tls_mode": cfg.tls_mode,
        "from_email": cfg.from_email,
    }


def _classify_smtp_error(exc: Exception) -> tuple[str, bool]:
    """
    Classify error into (category, is_transient).
    Permanent failures (auth, TLS cert/handshake, rejected sender/recipient) must not be retried blindly.
    """
    if isinstance(exc, aiosmtplib.SMTPAuthenticationError):
        return "auth_error", False
    if isinstance(exc, (aiosmtplib.SMTPRecipientsRefused, aiosmtplib.SMTPSenderRefused)):
        return "recipient_rejected", False
    if isinstance(exc, ssl.SSLError):
        return "tls_error", False
    if isinstance(exc, aiosmtplib.SMTPResponseException):
        if exc.code and 400 <= exc.code < 500:
            return "transient_smtp_error", True
        if exc.code == 535:
            return "auth_error", False
        if exc.code and exc.code >= 500:
            return "provider_rejected", False
    if isinstance(exc, (asyncio.TimeoutError, TimeoutError, aiosmtplib.SMTPTimeoutError)):
        return "timeout", True
    if isinstance(
        exc,
        (
            ConnectionError,
            OSError,
            aiosmtplib.SMTPConnectError,
            aiosmtplib.SMTPServerDisconnected,
        ),
    ):
        msg_lower = str(exc).lower()
        if "ssl" in msg_lower or "tls" in msg_lower or "certificate" in msg_lower:
            return "tls_error", False
        return "connection_error", True
    return "unknown", False


def _render_html_shell(
    *,
    title: str,
    badge: str,
    greeting: str,
    intro: str,
    cta_label: str | None = None,
    cta_url: str | None = None,
    expiry_note: str | None = None,
    security_note: str | None = None,
    footer_note: str,
) -> str:
    safe_title = html.escape(title)
    safe_badge = html.escape(badge)
    safe_greeting = html.escape(greeting)
    safe_intro = html.escape(intro)
    safe_footer = html.escape(footer_note)

    cta_block = ""
    fallback_block = ""
    if cta_label and cta_url:
        safe_label = html.escape(cta_label)
        safe_url = html.escape(cta_url, quote=True)
        cta_block = (
            f'<div style="margin:24px 0;">'
            f'<a href="{safe_url}" target="_blank" rel="noopener noreferrer" '
            f'style="display:inline-block;padding:12px 24px;background-color:#6d28d9;color:#ffffff;'
            f'font-size:14px;font-weight:600;text-decoration:none;border-radius:8px;">{safe_label}</a>'
            f"</div>"
        )
        fallback_block = (
            f'<p style="margin:16px 0 0;font-size:12px;color:#64748b;word-break:break-all;">'
            f"If the button above does not work, copy and paste this URL into your browser:<br/>"
            f'<span style="color:#475569;font-family:monospace;">{safe_url}</span></p>'
        )

    expiry_html = (
        f'<p style="margin:16px 0 0;font-size:13px;color:#334155;"><strong>Expiration:</strong> {html.escape(expiry_note)}</p>'
        if expiry_note
        else ""
    )
    security_html = (
        f'<div style="margin:18px 0 0;padding:12px 14px;background-color:#fef3c7;border:1px solid #fde68a;border-radius:8px;font-size:12px;color:#92400e;">'
        f"{html.escape(security_note)}</div>"
        if security_note
        else ""
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{safe_title}</title>
</head>
<body style="margin:0;padding:24px 12px;background-color:#f8fafc;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;color:#0f172a;">
  <table role="presentation" cellpadding="0" cellspacing="0" width="100%" style="max-width:580px;margin:0 auto;background-color:#ffffff;border:1px solid #e2e8f0;border-radius:14px;overflow:hidden;">
    <tr>
      <td style="padding:20px 28px;border-bottom:1px solid #f1f5f9;background-color:#ffffff;">
        <table role="presentation" cellpadding="0" cellspacing="0">
          <tr>
            <td style="width:30px;height:30px;background-color:#6d28d9;border-radius:8px;text-align:center;vertical-align:middle;color:#ffffff;font-weight:700;font-size:15px;">A</td>
            <td style="padding-left:10px;font-size:15px;font-weight:700;color:#0f172a;">Agentic<span style="color:#6d28d9;">Data</span></td>
          </tr>
        </table>
      </td>
    </tr>
    <tr>
      <td style="padding:28px;">
        <span style="display:inline-block;padding:4px 10px;background-color:#f5f3ff;color:#5b21b6;border:1px solid #ddd6fe;border-radius:999px;font-size:11px;font-weight:600;margin-bottom:14px;">{safe_badge}</span>
        <h1 style="margin:0 0 12px;font-size:20px;line-height:1.3;color:#0f172a;">{safe_title}</h1>
        <p style="margin:0 0 12px;font-size:14px;line-height:1.6;color:#334155;">{safe_greeting}</p>
        <p style="margin:0;font-size:14px;line-height:1.6;color:#334155;">{safe_intro}</p>
        {cta_block}
        {expiry_html}
        {security_html}
        {fallback_block}
      </td>
    </tr>
    <tr>
      <td style="padding:18px 28px;background-color:#f8fafc;border-top:1px solid #f1f5f9;font-size:12px;line-height:1.5;color:#64748b;">
        {safe_footer}
      </td>
    </tr>
  </table>
</body>
</html>"""


def build_verification_email(to_email: str, raw_token: str) -> tuple[str, str, str]:
    verify_url = f"{_app_base_url()}/verify-email?token={raw_token}"
    subject = "Verify your AgenticData account"
    text_body = (
        "Welcome to AgenticData.\n\n"
        "Email verification is required before signing in to your workspace.\n\n"
        f"Verify your account by visiting:\n{verify_url}\n\n"
        "This link expires in 24 hours and can only be used once.\n"
        "If you did not create an AgenticData account, please ignore this email."
    )
    html_body = _render_html_shell(
        title="Verify your AgenticData account",
        badge="Account Verification",
        greeting="Welcome to AgenticData.",
        intro="To protect workspace access, email verification is required before signing in. Click the button below to confirm your email address.",
        cta_label="Verify Email Address",
        cta_url=verify_url,
        expiry_note="This verification link expires in 24 hours and can only be used once.",
        footer_note="If you did not create an AgenticData account, you can safely ignore this email.",
    )
    return subject, text_body, html_body


def build_password_reset_email(to_email: str, raw_token: str) -> tuple[str, str, str]:
    reset_url = f"{_app_base_url()}/reset-password?token={raw_token}"
    subject = "Reset your AgenticData password"
    text_body = (
        "A password reset was requested for your AgenticData account.\n\n"
        f"Reset your password by visiting:\n{reset_url}\n\n"
        "This link expires in 30 minutes and can only be used once.\n"
        "Completing a password reset will revoke existing active sessions.\n"
        "If you did not request a password reset, please ignore this email and review your account security."
    )
    html_body = _render_html_shell(
        title="Reset your AgenticData password",
        badge="Password Recovery",
        greeting="Password Reset Request",
        intro="We received a request to reset the password for your AgenticData account. Use the button below to choose a new password.",
        cta_label="Reset Password",
        cta_url=reset_url,
        expiry_note="This reset link expires in 30 minutes and can only be used once.",
        security_note="Security notice: Completing a password reset revokes active browser sessions. If you did not request this reset, ignore this email and contact your administrator.",
        footer_note="Never share your password or reset links with anyone. AgenticData will never ask for your password by email.",
    )
    return subject, text_body, html_body


def build_security_notification_email(event_summary: str, details: str) -> tuple[str, str, str]:
    subject = "Important security notification for your AgenticData account"
    text_body = (
        "AgenticData Security Notification\n\n"
        f"Event: {event_summary}\n"
        f"Details: {details}\n\n"
        "If you did not authorize this change, sign in immediately and change your password or contact an administrator."
    )
    html_body = _render_html_shell(
        title="Important security notification",
        badge="Security Alert",
        greeting=event_summary,
        intro=details,
        security_note="If you did not recognize or authorize this activity, update your password immediately via Forgot Password or contact your workspace administrator.",
        footer_note="This security notification was sent automatically to keep your AgenticData account protected.",
    )
    return subject, text_body, html_body


def _build_mime_message(
    *,
    cfg: SmtpConfig,
    to_email: str,
    subject: str,
    text_body: str,
    html_body: str | None = None,
) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = formataddr((cfg.from_name, cfg.from_email)) if cfg.from_name else cfg.from_email
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(text_body)
    if html_body:
        msg.add_alternative(html_body, subtype="html")
    return msg


async def _send_via_aiosmtplib(cfg: SmtpConfig, msg: EmailMessage) -> str:
    use_implicit_tls = cfg.port == 465
    start_tls = (not use_implicit_tls) and cfg.use_tls

    client = aiosmtplib.SMTP(
        hostname=cfg.host,
        port=cfg.port,
        timeout=cfg.timeout_seconds,
        use_tls=use_implicit_tls,
        start_tls=start_tls,
    )
    await client.connect()
    try:
        if cfg.username and cfg.password:
            await client.login(cfg.username, cfg.password)
        errors, response_message = await client.send_message(msg)
        if errors:
            refused = [
                aiosmtplib.SMTPRecipientRefused(resp.code, resp.message, addr)
                for addr, resp in errors.items()
            ]
            raise aiosmtplib.SMTPRecipientsRefused(refused)
        return str(response_message or "Accepted by SMTP server")
    finally:
        try:
            await client.quit()
        except Exception:
            try:
                client.close()
            except Exception:
                pass


def _update_delivery_log(
    db: Session | None,
    log_row: EmailDeliveryLog | None,
    *,
    status: str,
    attempt_count: int,
    error_category: str | None = None,
    error_message: str | None = None,
    smtp_response: str | None = None,
) -> None:
    if not db or not log_row:
        return
    try:
        log_row.status = status
        log_row.attempt_count = attempt_count
        log_row.error_category = error_category
        log_row.error_message = error_message[:500] if error_message else None
        log_row.smtp_response = smtp_response[:300] if smtp_response else None
        if status == "sent":
            log_row.sent_at = _utcnow()
        log_row.updated_at = _utcnow()
        db.commit()
    except Exception:
        db.rollback()


async def send_transactional_email_async(
    *,
    to_email: str,
    subject: str,
    body_text: str,
    body_html: str | None = None,
    email_type: str = "transactional",
    idempotency_key: str | None = None,
    db: Session | None = None,
) -> tuple[bool, dict[str, Any]]:
    """
    Deliver transactional email asynchronously via aiosmtplib with:
    - Duplicate prevention (optional idempotency_key)
    - Durable EmailDeliveryLog persistence
    - Bounded exponential backoff retries for transient network/timeout errors
    - Fast fail for permanent auth/TLS/recipient rejections
    Never logs passwords or raw token URLs when SMTP is configured.
    """
    if idempotency_key and db is not None:
        existing = (
            db.query(EmailDeliveryLog)
            .filter(EmailDeliveryLog.idempotency_key == idempotency_key)
            .first()
        )
        if existing and existing.status == "sent":
            return True, {
                "duplicate_suppressed": True,
                "delivery_id": existing.id,
                "smtp_response": existing.smtp_response,
            }

    cfg = get_smtp_config()
    log_row: EmailDeliveryLog | None = None
    if db is not None:
        log_row = EmailDeliveryLog(
            id=f"eml_{uuid.uuid4().hex[:14]}",
            idempotency_key=idempotency_key,
            recipient_email=to_email.strip().lower(),
            email_type=email_type,
            subject=subject,
            status="pending",
            attempt_count=0,
            smtp_host=cfg.host or None,
            smtp_port=cfg.port,
            tls_mode=cfg.tls_mode,
        )
        try:
            db.add(log_row)
            db.commit()
        except Exception:
            db.rollback()
            log_row = None

    if not cfg.is_configured:
        logger.warning(
            "Email delivery skipped for %s type=%s (%s).",
            to_email,
            email_type,
            cfg.config_error,
        )
        _update_delivery_log(
            db,
            log_row,
            status="failed",
            attempt_count=0,
            error_category="config_missing",
            error_message=cfg.config_error or "SMTP is not configured.",
        )
        return False, {"error_category": "config_missing", "error": cfg.config_error}

    if not is_valid_email(to_email):
        _update_delivery_log(
            db,
            log_row,
            status="failed",
            attempt_count=0,
            error_category="recipient_rejected",
            error_message="Recipient email format is invalid.",
        )
        return False, {"error_category": "recipient_rejected", "error": "Invalid recipient email."}

    msg = _build_mime_message(
        cfg=cfg,
        to_email=to_email,
        subject=subject,
        text_body=body_text,
        html_body=body_html,
    )

    last_category = "unknown"
    last_error = ""
    for attempt in range(1, _MAX_RETRY_ATTEMPTS + 1):
        try:
            smtp_resp = await _send_via_aiosmtplib(cfg, msg)
            logger.info(
                "SMTP accepted email type=%s recipient=%s attempt=%d host=%s",
                email_type,
                to_email,
                attempt,
                cfg.host,
            )
            _update_delivery_log(
                db,
                log_row,
                status="sent",
                attempt_count=attempt,
                smtp_response=smtp_resp,
            )
            return True, {
                "delivery_id": log_row.id if log_row else None,
                "attempt_count": attempt,
                "smtp_response": smtp_resp,
            }
        except Exception as exc:
            category, is_transient = _classify_smtp_error(exc)
            last_category = category
            last_error = str(exc)
            logger.error(
                "SMTP attempt %d/%d failed type=%s recipient=%s category=%s: %s",
                attempt,
                _MAX_RETRY_ATTEMPTS,
                email_type,
                to_email,
                category,
                last_error,
            )
            if not is_transient or attempt >= _MAX_RETRY_ATTEMPTS:
                break
            _update_delivery_log(
                db,
                log_row,
                status="retrying",
                attempt_count=attempt,
                error_category=category,
                error_message=last_error,
            )
            backoff = _RETRY_BACKOFF_SECONDS[min(attempt - 1, len(_RETRY_BACKOFF_SECONDS) - 1)]
            await asyncio.sleep(backoff)

    _update_delivery_log(
        db,
        log_row,
        status="failed",
        attempt_count=attempt,
        error_category=last_category,
        error_message=last_error,
    )
    return False, {
        "delivery_id": log_row.id if log_row else None,
        "attempt_count": attempt,
        "error_category": last_category,
        "error": last_error,
    }


def _run_async_sync_compat(coro: Any) -> Any:
    """Allow sync callers/tests to invoke async SMTP helpers safely."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    import concurrent.futures

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()


def send_transactional_email(
    *, to_email: str, subject: str, body_text: str, body_html: str | None = None
) -> bool:
    ok, _ = _run_async_sync_compat(
        send_transactional_email_async(
            to_email=to_email,
            subject=subject,
            body_text=body_text,
            body_html=body_html,
        )
    )
    return bool(ok)


async def send_verification_email_async(
    to_email: str,
    raw_token: str,
    *,
    idempotency_key: str | None = None,
    db: Session | None = None,
) -> bool:
    subject, text_body, html_body = build_verification_email(to_email, raw_token)
    ok, _ = await send_transactional_email_async(
        to_email=to_email,
        subject=subject,
        body_text=text_body,
        body_html=html_body,
        email_type="verification",
        idempotency_key=idempotency_key,
        db=db,
    )
    return ok


def send_verification_email(to_email: str, raw_token: str) -> bool:
    return bool(_run_async_sync_compat(send_verification_email_async(to_email, raw_token)))


async def send_password_reset_email_async(
    to_email: str,
    raw_token: str,
    *,
    idempotency_key: str | None = None,
    db: Session | None = None,
) -> bool:
    subject, text_body, html_body = build_password_reset_email(to_email, raw_token)
    ok, _ = await send_transactional_email_async(
        to_email=to_email,
        subject=subject,
        body_text=text_body,
        body_html=html_body,
        email_type="password_reset",
        idempotency_key=idempotency_key,
        db=db,
    )
    return ok


def send_password_reset_email(to_email: str, raw_token: str) -> bool:
    return bool(_run_async_sync_compat(send_password_reset_email_async(to_email, raw_token)))


async def send_security_notification_email_async(
    to_email: str,
    *,
    event_summary: str,
    details: str,
    idempotency_key: str | None = None,
    db: Session | None = None,
) -> bool:
    subject, text_body, html_body = build_security_notification_email(event_summary, details)
    ok, _ = await send_transactional_email_async(
        to_email=to_email,
        subject=subject,
        body_text=text_body,
        body_html=html_body,
        email_type="security_notification",
        idempotency_key=idempotency_key,
        db=db,
    )
    return ok


def send_security_notification_email(to_email: str, *, event_summary: str, details: str) -> bool:
    return bool(
        _run_async_sync_compat(
            send_security_notification_email_async(
                to_email, event_summary=event_summary, details=details
            )
        )
    )


async def send_test_email_async(recipient_email: str, db: Session) -> dict[str, Any]:
    """
    Perform a live SMTP connection, TLS/AUTH check, and test message submission.
    Returns step-by-step verification diagnostics without leaking SMTP credentials.
    """
    cfg = get_smtp_config()
    if not cfg.is_configured:
        return {
            "accepted": False,
            "verified": False,
            "error_category": "config_missing",
            "message": cfg.config_error or "SMTP is not configured.",
            "checks": {
                "configuration": False,
                "connection": False,
                "tls": False,
                "authentication": False,
                "submission": False,
            },
        }

    if not is_valid_email(recipient_email):
        return {
            "accepted": False,
            "verified": False,
            "error_category": "recipient_rejected",
            "message": "Please enter a valid recipient email address.",
            "checks": {
                "configuration": True,
                "connection": False,
                "tls": False,
                "authentication": False,
                "submission": False,
            },
        }

    subject = "AgenticData SMTP Diagnostic Test"
    text_body = (
        f"This is a live SMTP verification test sent from AgenticData.\n"
        f"Host: {cfg.host}:{cfg.port} | TLS mode: {cfg.tls_mode}\n"
        "Note: Acceptance by the SMTP relay indicates message submission succeeded, "
        "not confirmed end-user inbox placement."
    )
    html_body = _render_html_shell(
        title="SMTP Delivery Diagnostic Test",
        badge="Admin SMTP Diagnostic",
        greeting="SMTP configuration test succeeded.",
        intro=f"This test email was submitted through {cfg.host}:{cfg.port} ({cfg.tls_mode}) with sender {cfg.from_email}.",
        footer_note="Note: Successful SMTP server acceptance verifies server submission and credentials, not external mailbox spam-filtering outcomes.",
    )

    ok, info = await send_transactional_email_async(
        to_email=recipient_email.strip().lower(),
        subject=subject,
        body_text=text_body,
        body_html=html_body,
        email_type="test_email",
        db=db,
    )
    cat = info.get("error_category")
    return {
        "accepted": ok,
        "verified": ok,
        "smtp_host": cfg.host,
        "smtp_port": cfg.port,
        "tls_mode": cfg.tls_mode,
        "from_email": cfg.from_email,
        "smtp_response": info.get("smtp_response"),
        "error_category": cat,
        "message": (
            f"SMTP server accepted test submission ({info.get('smtp_response')}). Note: SMTP acceptance does not guarantee external inbox placement."
            if ok
            else f"SMTP delivery test failed ({cat}): {info.get('error', 'Unknown error')}"
        ),
        "checks": {
            "configuration": True,
            "connection": ok or cat not in ("connection_error", "timeout", "config_missing"),
            "tls": (cfg.tls_mode != "plain") and (ok or cat != "tls_error"),
            "authentication": (not cfg.username)
            or (ok or cat not in ("auth_error", "connection_error", "tls_error")),
            "submission": ok,
        },
    }


def get_smtp_diagnostics(db: Session) -> dict[str, Any]:
    """Return non-secret SMTP config status and durable delivery telemetry."""
    cfg = get_smtp_config()
    last_success = (
        db.query(EmailDeliveryLog)
        .filter(EmailDeliveryLog.status == "sent")
        .order_by(EmailDeliveryLog.sent_at.desc(), EmailDeliveryLog.created_at.desc())
        .first()
    )
    last_failure = (
        db.query(EmailDeliveryLog)
        .filter(EmailDeliveryLog.status == "failed")
        .order_by(EmailDeliveryLog.updated_at.desc(), EmailDeliveryLog.created_at.desc())
        .first()
    )
    recent_rows = (
        db.query(EmailDeliveryLog).order_by(EmailDeliveryLog.created_at.desc()).limit(15).all()
    )

    def _serialize_log(r: EmailDeliveryLog | None) -> dict[str, Any] | None:
        if not r:
            return None
        return {
            "id": r.id,
            "recipient_email": r.recipient_email,
            "email_type": r.email_type,
            "subject": r.subject,
            "status": r.status,
            "attempt_count": r.attempt_count,
            "error_category": r.error_category,
            "error_message": r.error_message,
            "smtp_response": r.smtp_response,
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "sent_at": r.sent_at.isoformat() if r.sent_at else None,
        }

    verified = bool(
        cfg.is_configured
        and last_success is not None
        and (
            last_failure is None
            or (
                last_success.sent_at
                and last_failure.updated_at
                and last_success.sent_at >= last_failure.updated_at
            )
        )
    )

    return {
        "configured": cfg.is_configured,
        "verified": verified,
        "config_error": cfg.config_error,
        "host": cfg.host or None,
        "port": cfg.port,
        "tls_mode": cfg.tls_mode,
        "use_tls": cfg.use_tls,
        "from_email": cfg.from_email,
        "from_name": cfg.from_name,
        "auth_enabled": bool(cfg.username),
        "timeout_seconds": cfg.timeout_seconds,
        "last_success": _serialize_log(last_success),
        "last_failure": _serialize_log(last_failure),
        "recent_deliveries": [_serialize_log(r) for r in recent_rows],
    }
