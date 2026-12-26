from datetime import datetime, timezone
from typing import Any, overload

from app.auth.security import constant_time_equals, hash_token
from app.persistence.database import get_db
from app.persistence.models import AuditEvent, AuthSession, UserAccount
from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

SESSION_COOKIE_NAME = "agentic_session"
CSRF_COOKIE_NAME = "agentic_csrf"
_MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


@overload
def ensure_utc(dt: datetime) -> datetime: ...


@overload
def ensure_utc(dt: None) -> None: ...


def ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()[:64]
    return request.client.host if request.client else None


def record_audit_event(
    db: Session,
    *,
    action: str,
    actor_id: str | None = None,
    actor_email: str | None = None,
    target: str | None = None,
    status: str = "success",
    ip_address: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> None:
    try:
        db.add(
            AuditEvent(
                actor_id=actor_id,
                actor_email=actor_email,
                action=action,
                target=target,
                status=status,
                ip_address=ip_address,
                metadata_json=metadata,
            )
        )
        db.commit()
    except Exception:
        db.rollback()


def resolve_session_from_request(
    request: Request,
    db: Session,
    *,
    enforce_csrf: bool = True,
) -> tuple[AuthSession, UserAccount]:
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    source = "cookie"
    if not raw_token:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.lower().startswith("bearer "):
            raw_token = auth_header.split(" ", 1)[1].strip()
            source = "bearer"

    if not raw_token:
        raise HTTPException(status_code=401, detail="Authentication required.")

    token_digest = hash_token(raw_token)
    auth_session = (
        db.query(AuthSession)
        .filter(AuthSession.token_hash == token_digest, AuthSession.revoked_at.is_(None))
        .first()
    )
    if not auth_session:
        raise HTTPException(status_code=401, detail="Invalid or revoked session.")

    expires_at = ensure_utc(auth_session.expires_at)
    if expires_at is not None and expires_at <= utcnow():
        raise HTTPException(status_code=401, detail="Session has expired. Please sign in again.")

    user = db.query(UserAccount).filter(UserAccount.user_id == auth_session.user_id).first()
    if not user:
        raise HTTPException(status_code=401, detail="User account no longer exists.")

    if not user.is_active or user.account_status == "disabled":
        raise HTTPException(status_code=403, detail="Account has been disabled.")

    if user.account_status == "locked" and user.locked_until:
        if ensure_utc(user.locked_until) > utcnow():
            raise HTTPException(status_code=423, detail="Account is temporarily locked.")

    if enforce_csrf and source == "cookie" and request.method.upper() in _MUTATING_METHODS:
        csrf_header = request.headers.get("X-CSRF-Token")
        if not constant_time_equals(csrf_header, auth_session.csrf_token):
            record_audit_event(
                db,
                action="CSRF_VALIDATION_FAILED",
                actor_id=user.user_id,
                actor_email=user.email,
                target=str(request.url.path),
                status="blocked",
                ip_address=client_ip(request),
            )
            raise HTTPException(status_code=403, detail="CSRF verification failed.")

    return auth_session, user


async def require_current_user(
    request: Request,
    db: Session = Depends(get_db),
) -> UserAccount:
    _, user = resolve_session_from_request(request, db, enforce_csrf=True)
    return user


async def require_verified_user(
    request: Request,
    user: UserAccount = Depends(require_current_user),
    db: Session = Depends(get_db),
) -> UserAccount:
    if not user.email_verified:
        record_audit_event(
            db,
            action="UNVERIFIED_ACCESS_BLOCKED",
            actor_id=user.user_id,
            actor_email=user.email,
            target=str(request.url.path),
            status="blocked",
            ip_address=client_ip(request),
        )
        raise HTTPException(
            status_code=403,
            detail="Please verify your email address before accessing workspace resources.",
        )
    return user


async def require_admin_user(
    request: Request,
    user: UserAccount = Depends(require_verified_user),
    db: Session = Depends(get_db),
) -> UserAccount:
    if (user.role or "").lower() != "admin":
        record_audit_event(
            db,
            action="FORBIDDEN_ADMIN_ACCESS",
            actor_id=user.user_id,
            actor_email=user.email,
            target=str(request.url.path),
            status="blocked",
            ip_address=client_ip(request),
        )
        raise HTTPException(status_code=403, detail="Administrator privileges required.")
    return user
