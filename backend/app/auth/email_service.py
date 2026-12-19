import logging
import os
import smtplib
from email.message import EmailMessage

logger = logging.getLogger(__name__)


def _app_base_url() -> str:
    return os.getenv("APP_BASE_URL", "http://localhost:3000").rstrip("/")


def is_smtp_configured() -> bool:
    return bool(os.getenv("SMTP_HOST", "").strip())


def send_transactional_email(*, to_email: str, subject: str, body_text: str) -> bool:
    """
    Send transactional auth email via configured SMTP server.
    Returns True if delivered via SMTP, False if SMTP is unconfigured or delivery failed.
    Never logs sensitive URLs or tokens in production.
    """
    smtp_host = os.getenv("SMTP_HOST", "").strip()
    if not smtp_host:
        logger.warning(
            "Transactional email skipped for %s (SMTP_HOST is not configured).",
            to_email,
        )
        return False

    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER", "").strip()
    smtp_password = os.getenv("SMTP_PASSWORD", "")
    smtp_from = os.getenv("SMTP_FROM", smtp_user or "no-reply@agenticdata.local")
    use_tls = os.getenv("SMTP_USE_TLS", "true").lower() == "true"

    msg = EmailMessage()
    msg["From"] = smtp_from
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body_text)

    try:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
            if use_tls:
                server.starttls()
            if smtp_user and smtp_password:
                server.login(smtp_user, smtp_password)
            server.send_message(msg)
        return True
    except Exception as exc:
        logger.error("Failed to send email via SMTP to %s: %s", to_email, exc)
        return False


def send_verification_email(to_email: str, raw_token: str) -> bool:
    verify_url = f"{_app_base_url()}/verify-email?token={raw_token}"
    if os.getenv("ENVIRONMENT", "development").lower() == "development" and not is_smtp_configured():
        logger.info("[DEV ONLY] Email verification link generated for %s: %s", to_email, verify_url)
    return send_transactional_email(
        to_email=to_email,
        subject="Verify your AgenticData account",
        body_text=(
            "Welcome to AgenticData.\n\n"
            f"Verify your email address by visiting:\n{verify_url}\n\n"
            "This link expires in 24 hours. If you did not register, please ignore this message."
        ),
    )


def send_password_reset_email(to_email: str, raw_token: str) -> bool:
    reset_url = f"{_app_base_url()}/reset-password?token={raw_token}"
    if os.getenv("ENVIRONMENT", "development").lower() == "development" and not is_smtp_configured():
        logger.info("[DEV ONLY] Password reset link generated for %s: %s", to_email, reset_url)
    return send_transactional_email(
        to_email=to_email,
        subject="Reset your AgenticData password",
        body_text=(
            "A password reset was requested for your AgenticData account.\n\n"
            f"Reset your password by visiting:\n{reset_url}\n\n"
            "This link expires in 30 minutes and can only be used once."
        ),
    )

