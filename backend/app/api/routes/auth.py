import asyncio
import logging
import os
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

from app.auth.dependencies import (
    CSRF_COOKIE_NAME,
    SESSION_COOKIE_NAME,
    client_ip,
    ensure_utc,
    record_audit_event,
    require_admin_user,
    require_current_user,
    resolve_session_from_request,
    utcnow,
)
from app.auth.email_service import (
    get_smtp_diagnostics,
    is_smtp_configured,
    send_password_reset_email,
    send_password_reset_email_async,
    send_security_notification_email_async,
    send_test_email_async,
    send_verification_email,
    send_verification_email_async,
)
from app.auth.security import (
    generate_opaque_token,
    hash_password,
    hash_token,
    is_valid_email,
    validate_password_strength,
    verify_password,
)
from app.config.rate_limit import limiter
from app.persistence.database import get_db
from app.persistence.models import (
    AuditEvent,
    AuthSession,
    EmailVerificationToken,
    PasswordResetToken,
    PipelineSession,
    UserAccount,
)
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])

_GOOGLE_DISABLED_MSG = "Google Sign-In is temporarily unavailable. Email and password authentication are currently supported."
_ORIG_SEND_VERIFICATION = send_verification_email
_ORIG_SEND_RESET = send_password_reset_email

_MAX_FAILED_LOGIN_ATTEMPTS = 5
_LOCKOUT_MINUTES = 15
_SESSION_SHORT_HOURS = 8
_SESSION_REMEMBER_DAYS = 30
_VERIFY_TOKEN_HOURS = 24
_RESET_TOKEN_MINUTES = 30


def _cookie_secure() -> bool:
    return os.getenv("COOKIE_SECURE", "false").lower() == "true" or (
        os.getenv("ENVIRONMENT", "development").lower() == "production"
    )


def _serialize_user(u: UserAccount) -> dict[str, Any]:
    return {
        "id": u.user_id,
        "email": u.email,
        "name": u.name,
        "role": u.role,
        "organization": u.organization,
        "email_verified": bool(u.email_verified),
        "account_status": u.account_status,
        "is_active": bool(u.is_active),
        "last_login": u.last_login_at.isoformat() if u.last_login_at else None,
        "created_at": u.created_at.isoformat() if u.created_at else None,
    }


def _issue_session_cookies(
    *,
    response: Response,
    db: Session,
    user: UserAccount,
    remember_me: bool,
    request: Request,
) -> tuple[str, str]:
    raw_session_token = generate_opaque_token(32)
    csrf_token = generate_opaque_token(24)
    ttl = (
        timedelta(days=_SESSION_REMEMBER_DAYS)
        if remember_me
        else timedelta(hours=_SESSION_SHORT_HOURS)
    )
    expires_at = utcnow() + ttl
    max_age = int(ttl.total_seconds())

    db.add(
        AuthSession(
            id=f"sess_{uuid.uuid4().hex[:16]}",
            user_id=user.user_id,
            token_hash=hash_token(raw_session_token),
            csrf_token=csrf_token,
            remember_me=bool(remember_me),
            ip_address=client_ip(request),
            user_agent=(request.headers.get("user-agent") or "")[:250],
            expires_at=expires_at,
        )
    )
    db.commit()

    secure = _cookie_secure()
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw_session_token,
        httponly=True,
        secure=secure,
        samesite="lax",
        max_age=max_age,
        path="/",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,
        secure=secure,
        samesite="lax",
        max_age=max_age,
        path="/",
    )
    return raw_session_token, csrf_token


def _clear_session_cookies(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    response.delete_cookie(CSRF_COOKIE_NAME, path="/")


def _create_verification_token(db: Session, user: UserAccount) -> str:
    # Invalidate earlier unused verification tokens
    db.query(EmailVerificationToken).filter(
        EmailVerificationToken.user_id == user.user_id,
        EmailVerificationToken.used_at.is_(None),
    ).update({"used_at": utcnow()})

    raw_token = generate_opaque_token(32)
    db.add(
        EmailVerificationToken(
            id=f"evt_{uuid.uuid4().hex[:16]}",
            user_id=user.user_id,
            token_hash=hash_token(raw_token),
            expires_at=utcnow() + timedelta(hours=_VERIFY_TOKEN_HOURS),
        )
    )
    db.commit()
    return raw_token


# ── Pydantic Payloads ─────────────────────────────────────────────────────────


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=1, max_length=200)
    portal: Literal["user", "admin"] = "user"
    remember_me: bool = False


class RegisterRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=8, max_length=200)
    confirm_password: str = Field(..., min_length=8, max_length=200)
    organization: str = Field("Personal Workspace", max_length=120)
    accept_terms: bool = False


class VerifyEmailRequest(BaseModel):
    token: str = Field(..., min_length=10, max_length=512)


class ResendVerificationRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)


class ForgotPasswordRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=10, max_length=512)
    password: str = Field(..., min_length=8, max_length=200)
    confirm_password: str = Field(..., min_length=8, max_length=200)


class RoleUpdateRequest(BaseModel):
    role: Literal["user", "admin"]


class SmtpTestRequest(BaseModel):
    recipient_email: str = Field(..., min_length=3, max_length=254)


async def _dispatch_verification_email(
    to_email: str, raw_token: str, *, idempotency_key: str, db: Session
) -> bool:
    if send_verification_email is not _ORIG_SEND_VERIFICATION:
        return bool(send_verification_email(to_email, raw_token))
    return await send_verification_email_async(
        to_email, raw_token, idempotency_key=idempotency_key, db=db
    )


async def _dispatch_reset_email(
    to_email: str, raw_token: str, *, idempotency_key: str, db: Session
) -> bool:
    if send_password_reset_email is not _ORIG_SEND_RESET:
        return bool(send_password_reset_email(to_email, raw_token))
    return await send_password_reset_email_async(
        to_email, raw_token, idempotency_key=idempotency_key, db=db
    )


def _schedule_security_notification(to_email: str, *, event_summary: str, details: str) -> None:
    if not is_smtp_configured():
        return
    try:
        asyncio.get_running_loop()
        asyncio.create_task(
            send_security_notification_email_async(
                to_email,
                event_summary=event_summary,
                details=details,
            )
        )
    except RuntimeError:
        pass


# ── Auth Capabilities ─────────────────────────────────────────────────────────


@router.get("/providers", summary="Expose enabled auth capabilities (no secrets)")
async def auth_providers():
    return {
        "google_enabled": False,
        "google_disabled_reason": _GOOGLE_DISABLED_MSG,
        "smtp_configured": is_smtp_configured(),
        "password_min_length": 8,
    }


# ── Registration & Verification ───────────────────────────────────────────────


@router.post("/register", status_code=201, summary="Register a standard workspace User account")
@limiter.limit("10/minute")
async def register(request: Request, payload: RegisterRequest, db: Session = Depends(get_db)):
    if not payload.accept_terms:
        raise HTTPException(
            status_code=400, detail="You must accept the Terms of Service and Privacy Policy."
        )

    normalized_email = payload.email.strip().lower()
    if not is_valid_email(normalized_email):
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")

    if payload.password != payload.confirm_password:
        raise HTTPException(status_code=400, detail="Passwords do not match.")

    pw_error = validate_password_strength(payload.password)
    if pw_error:
        raise HTTPException(status_code=400, detail=pw_error)

    existing = db.query(UserAccount).filter(UserAccount.email == normalized_email).first()
    if existing:
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    user = UserAccount(
        user_id=f"usr_{uuid.uuid4().hex[:12]}",
        email=normalized_email,
        name=payload.name.strip(),
        password_hash=hash_password(payload.password),
        role="user",  # Server-enforced default USER role; never accepts client role
        organization=(payload.organization or "Personal Workspace").strip(),
        email_verified=False,
        account_status="pending_verification",
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    raw_verify_token = _create_verification_token(db, user)
    dispatched = await _dispatch_verification_email(
        user.email,
        raw_verify_token,
        idempotency_key=f"verify:{hash_token(raw_verify_token)}",
        db=db,
    )

    record_audit_event(
        db,
        action="REGISTER",
        actor_id=user.user_id,
        actor_email=user.email,
        target=user.user_id,
        status="success",
        ip_address=client_ip(request),
        metadata={"email_dispatched": dispatched},
    )

    smtp_ready = is_smtp_configured()
    return {
        "registered": True,
        "verification_required": True,
        "email_dispatched": dispatched,
        "message": (
            "Account created. A verification link has been sent to your email address."
            if dispatched
            else (
                "Account created, but the verification email could not be delivered right now. Please use Resend Verification or contact your administrator."
                if smtp_ready
                else "Account created. SMTP email delivery is not configured on this server; an administrator must configure SMTP_* or verify your email."
            )
        ),
    }


@router.post("/verify-email", summary="Verify account email address using single-use token")
async def verify_email(
    request: Request, payload: VerifyEmailRequest, db: Session = Depends(get_db)
):
    token_digest = hash_token(payload.token.strip())
    record = (
        db.query(EmailVerificationToken)
        .filter(
            EmailVerificationToken.token_hash == token_digest,
            EmailVerificationToken.used_at.is_(None),
        )
        .first()
    )
    if not record or (ensure_utc(record.expires_at) <= utcnow()):
        raise HTTPException(status_code=400, detail="Verification link is invalid or has expired.")

    user = db.query(UserAccount).filter(UserAccount.user_id == record.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Associated user account no longer exists.")

    now = utcnow()
    record.used_at = now
    user.email_verified = True
    if user.account_status == "pending_verification":
        user.account_status = "active"
    user.updated_at = now
    db.commit()

    record_audit_event(
        db,
        action="EMAIL_VERIFIED",
        actor_id=user.user_id,
        actor_email=user.email,
        target=user.user_id,
        status="success",
        ip_address=client_ip(request),
    )
    return {"verified": True, "message": "Email verified successfully. You may now sign in."}


@router.post("/resend-verification", summary="Resend email verification link")
@limiter.limit("5/minute")
async def resend_verification(
    request: Request, payload: ResendVerificationRequest, db: Session = Depends(get_db)
):
    normalized_email = payload.email.strip().lower()
    user = db.query(UserAccount).filter(UserAccount.email == normalized_email).first()
    dispatched = False
    if user and user.is_active and not user.email_verified:
        raw_token = _create_verification_token(db, user)
        dispatched = await _dispatch_verification_email(
            user.email,
            raw_token,
            idempotency_key=f"verify:{hash_token(raw_token)}",
            db=db,
        )

    return {
        "sent": dispatched if (user and user.is_active and not user.email_verified) else True,
        "message": "If an unverified account matches that email, a new verification link has been processed.",
    }


# ── Email & Password Login + Logout ───────────────────────────────────────────


@router.post("/login", summary="Authenticate User or Admin into HttpOnly cookie session")
@limiter.limit("15/minute")
async def login(
    request: Request, response: Response, payload: LoginRequest, db: Session = Depends(get_db)
):
    normalized_email = payload.email.strip().lower()
    ip = client_ip(request)
    user = db.query(UserAccount).filter(UserAccount.email == normalized_email).first()

    if not user:
        record_audit_event(
            db,
            action="LOGIN_FAILED",
            actor_email=normalized_email,
            status="failed",
            ip_address=ip,
            metadata={"reason": "unknown_account", "portal": payload.portal},
        )
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    # Check active lockout before checking password
    locked_until = ensure_utc(user.locked_until)
    if user.account_status == "locked" and locked_until and locked_until > utcnow():
        raise HTTPException(
            status_code=423,
            detail="Account temporarily locked after repeated failed login attempts. Try again later.",
        )

    if not user.is_active or user.account_status == "disabled":
        record_audit_event(
            db,
            action="LOGIN_BLOCKED_DISABLED",
            actor_id=user.user_id,
            actor_email=user.email,
            status="blocked",
            ip_address=ip,
        )
        raise HTTPException(
            status_code=403, detail="Account has been disabled by an administrator."
        )

    if not user.password_hash:
        raise HTTPException(
            status_code=401,
            detail="Password login is not enabled for this account. Use Forgot Password to set a password.",
        )

    valid_pw, needs_rehash = verify_password(payload.password, user.password_hash)
    if not valid_pw:
        attempts = (user.failed_login_attempts or 0) + 1
        user.failed_login_attempts = attempts
        if attempts >= _MAX_FAILED_LOGIN_ATTEMPTS:
            user.account_status = "locked"
            user.locked_until = utcnow() + timedelta(minutes=_LOCKOUT_MINUTES)
            record_audit_event(
                db,
                action="ACCOUNT_LOCKED",
                actor_id=user.user_id,
                actor_email=user.email,
                status="locked",
                ip_address=ip,
                metadata={"attempts": attempts},
            )
            db.commit()
            raise HTTPException(
                status_code=423,
                detail="Account locked due to multiple failed sign-in attempts. Please wait 15 minutes or reset your password.",
            )

        db.commit()
        record_audit_event(
            db,
            action="LOGIN_FAILED",
            actor_id=user.user_id,
            actor_email=user.email,
            status="failed",
            ip_address=ip,
            metadata={"attempts": attempts, "portal": payload.portal},
        )
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    if not user.email_verified:
        raise HTTPException(
            status_code=403,
            detail="Email address is not verified. Verify your email before signing in.",
        )

    if payload.portal == "admin" and (user.role or "").lower() != "admin":
        record_audit_event(
            db,
            action="FORBIDDEN_ADMIN_ACCESS",
            actor_id=user.user_id,
            actor_email=user.email,
            target="/admin/login",
            status="blocked",
            ip_address=ip,
        )
        raise HTTPException(
            status_code=403,
            detail="Administrator privileges are required to sign in to the Admin Portal.",
        )

    # Clear failed attempt counters and optionally upgrade PBKDF2 -> Argon2id
    user.failed_login_attempts = 0
    user.locked_until = None
    if user.account_status == "locked":
        user.account_status = "active"
    if needs_rehash:
        user.password_hash = hash_password(payload.password)
    user.last_login_at = utcnow()
    db.commit()
    db.refresh(user)

    _issue_session_cookies(
        response=response,
        db=db,
        user=user,
        remember_me=payload.remember_me,
        request=request,
    )

    record_audit_event(
        db,
        action="LOGIN_SUCCESS",
        actor_id=user.user_id,
        actor_email=user.email,
        status="success",
        ip_address=ip,
        metadata={"portal": payload.portal, "role": user.role},
    )

    return {
        "authenticated": True,
        "portal": payload.portal,
        "user": _serialize_user(user),
    }


@router.post("/logout", summary="Invalidate active session and clear cookies")
async def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    try:
        auth_session, user = resolve_session_from_request(request, db, enforce_csrf=True)
        auth_session.revoked_at = utcnow()
        db.commit()
        record_audit_event(
            db,
            action="LOGOUT",
            actor_id=user.user_id,
            actor_email=user.email,
            status="success",
            ip_address=client_ip(request),
        )
    except HTTPException as exc:
        if exc.status_code == 403:
            raise
    _clear_session_cookies(response)
    return {"logged_out": True}


@router.get("/me", summary="Return currently authenticated session profile")
async def get_me(current_user: UserAccount = Depends(require_current_user)):
    return {"user": _serialize_user(current_user)}


# ── Password Recovery ─────────────────────────────────────────────────────────


@router.post("/forgot-password", summary="Request single-use password reset token")
@limiter.limit("5/minute")
async def forgot_password(
    request: Request, payload: ForgotPasswordRequest, db: Session = Depends(get_db)
):
    normalized_email = payload.email.strip().lower()
    user = db.query(UserAccount).filter(UserAccount.email == normalized_email).first()

    if user and user.is_active and user.account_status != "disabled":
        # Invalidate existing unused tokens
        db.query(PasswordResetToken).filter(
            PasswordResetToken.user_id == user.user_id,
            PasswordResetToken.used_at.is_(None),
        ).update({"used_at": utcnow()})

        raw_token = generate_opaque_token(32)
        db.add(
            PasswordResetToken(
                id=f"prt_{uuid.uuid4().hex[:16]}",
                user_id=user.user_id,
                token_hash=hash_token(raw_token),
                expires_at=utcnow() + timedelta(minutes=_RESET_TOKEN_MINUTES),
            )
        )
        db.commit()
        dispatched = await _dispatch_reset_email(
            user.email,
            raw_token,
            idempotency_key=f"reset:{hash_token(raw_token)}",
            db=db,
        )
        record_audit_event(
            db,
            action="PASSWORD_RESET_REQUESTED",
            actor_id=user.user_id,
            actor_email=user.email,
            status="success" if dispatched else "failed",
            ip_address=client_ip(request),
            metadata={"email_dispatched": dispatched},
        )

    # Always return generic message to prevent email enumeration
    return {
        "submitted": True,
        "message": "If an active account is registered with that email, a password reset link has been sent.",
    }


@router.post("/reset-password", summary="Complete password reset and invalidate active sessions")
async def reset_password(
    request: Request,
    response: Response,
    payload: ResetPasswordRequest,
    db: Session = Depends(get_db),
):
    if payload.password != payload.confirm_password:
        raise HTTPException(status_code=400, detail="Passwords do not match.")

    pw_err = validate_password_strength(payload.password)
    if pw_err:
        raise HTTPException(status_code=400, detail=pw_err)

    token_digest = hash_token(payload.token.strip())
    reset_row = (
        db.query(PasswordResetToken)
        .filter(
            PasswordResetToken.token_hash == token_digest,
            PasswordResetToken.used_at.is_(None),
        )
        .first()
    )
    if not reset_row or (ensure_utc(reset_row.expires_at) <= utcnow()):
        raise HTTPException(
            status_code=400, detail="Password reset token is invalid or has expired."
        )

    user = db.query(UserAccount).filter(UserAccount.user_id == reset_row.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User account no longer exists.")

    now = utcnow()
    reset_row.used_at = now
    user.password_hash = hash_password(payload.password)
    user.failed_login_attempts = 0
    user.locked_until = None
    if user.account_status == "locked":
        user.account_status = "active"
    user.updated_at = now

    # Revoke all active sessions after password change
    db.query(AuthSession).filter(
        AuthSession.user_id == user.user_id,
        AuthSession.revoked_at.is_(None),
    ).update({"revoked_at": now})
    db.commit()

    _clear_session_cookies(response)
    record_audit_event(
        db,
        action="PASSWORD_RESET_COMPLETED",
        actor_id=user.user_id,
        actor_email=user.email,
        status="success",
        ip_address=client_ip(request),
    )
    _schedule_security_notification(
        user.email,
        event_summary="Your AgenticData password was reset",
        details="Your account password was changed via password recovery and all previous browser sessions were revoked.",
    )

    return {"reset": True, "message": "Your password has been updated. Please sign in again."}


# ── Google OAuth 2.0 (Temporarily Disabled) ──────────────────────────────────


@router.get("/google/login", summary="Google OAuth 2.0 sign-in (temporarily disabled)")
async def google_login(request: Request, db: Session = Depends(get_db)):
    record_audit_event(
        db,
        action="OAUTH_GOOGLE_DISABLED_BLOCKED",
        target="/auth/google/login",
        status="blocked",
        ip_address=client_ip(request),
    )
    raise HTTPException(status_code=410, detail=_GOOGLE_DISABLED_MSG)


@router.get("/google/callback", summary="Google OAuth 2.0 callback (temporarily disabled)")
async def google_callback(request: Request, db: Session = Depends(get_db)):
    record_audit_event(
        db,
        action="OAUTH_GOOGLE_DISABLED_BLOCKED",
        target="/auth/google/callback",
        status="blocked",
        ip_address=client_ip(request),
    )
    raise HTTPException(status_code=410, detail=_GOOGLE_DISABLED_MSG)


# ── Admin Governance Endpoints (Strict ADMIN RBAC) ────────────────────────────


@router.get("/admin/overview", summary="System, job, user & security metrics for Admin dashboard")
async def admin_overview(
    admin_user: UserAccount = Depends(require_admin_user),
    db: Session = Depends(get_db),
):
    users = db.query(UserAccount).all()
    sessions = db.query(PipelineSession).all()
    recent_events = (
        db.query(AuditEvent)
        .order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
        .limit(25)
        .all()
    )

    failed_audit_count = (
        db.query(AuditEvent).filter(AuditEvent.status.in_(["failed", "blocked", "locked"])).count()
    )

    processing_statuses = {"uploaded", "analyzed", "strategy_ready", "validated"}
    processing_jobs = sum(1 for s in sessions if s.status in processing_statuses)
    failed_jobs = sum(1 for s in sessions if s.status in {"failed", "rejected"})

    return {
        "metrics": {
            "total_users": len(users),
            "active_users": sum(1 for u in users if u.is_active and u.account_status == "active"),
            "disabled_users": sum(
                1 for u in users if not u.is_active or u.account_status == "disabled"
            ),
            "unverified_users": sum(1 for u in users if not u.email_verified),
            "total_datasets_processed": len(sessions),
            "processing_jobs": processing_jobs,
            "failed_jobs": failed_jobs,
            "security_alerts": failed_audit_count,
            "system_status": "healthy",
        },
        "recent_security_events": [
            {
                "id": e.id,
                "actor_id": e.actor_id,
                "actor_email": e.actor_email,
                "action": e.action,
                "target": e.target,
                "status": e.status,
                "ip_address": e.ip_address,
                "metadata": e.metadata_json,
                "created_at": e.created_at.isoformat() if e.created_at else None,
            }
            for e in recent_events
        ],
    }


@router.get("/admin/users", summary="Search and list workspace accounts (Admin only)")
async def list_workspace_users(
    q: str | None = Query(None),
    admin_user: UserAccount = Depends(require_admin_user),
    db: Session = Depends(get_db),
):
    query = db.query(UserAccount)
    if q and q.strip():
        like_term = f"%{q.strip()}%"
        query = query.filter(
            or_(UserAccount.email.ilike(like_term), UserAccount.name.ilike(like_term))
        )
    users = query.order_by(UserAccount.created_at.desc()).all()
    return {"users": [_serialize_user(u) for u in users]}


@router.post(
    "/admin/users/{user_id}/toggle-active", summary="Activate/deactivate account (Admin only)"
)
async def toggle_user_active(
    request: Request,
    user_id: str,
    admin_user: UserAccount = Depends(require_admin_user),
    db: Session = Depends(get_db),
):
    if user_id == admin_user.user_id:
        raise HTTPException(
            status_code=400, detail="Administrators cannot disable their own active session."
        )

    target = db.query(UserAccount).filter(UserAccount.user_id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="User account not found.")

    next_active = not bool(target.is_active)
    target.is_active = next_active
    target.account_status = "active" if next_active else "disabled"
    if next_active:
        target.failed_login_attempts = 0
        target.locked_until = None
    else:
        db.query(AuthSession).filter(
            AuthSession.user_id == target.user_id,
            AuthSession.revoked_at.is_(None),
        ).update({"revoked_at": utcnow()})
    db.commit()
    db.refresh(target)

    record_audit_event(
        db,
        action="ADMIN_TOGGLE_USER",
        actor_id=admin_user.user_id,
        actor_email=admin_user.email,
        target=target.email,
        status="success",
        ip_address=client_ip(request),
        metadata={"is_active": next_active},
    )
    _schedule_security_notification(
        target.email,
        event_summary=f"Your AgenticData account was {'activated' if next_active else 'disabled'}",
        details=f"An administrator ({admin_user.email}) updated your account activation state to {'active' if next_active else 'disabled'}.",
    )
    return {"user": _serialize_user(target)}


@router.post("/admin/users/{user_id}/role", summary="Update account role (Admin only)")
async def update_user_role(
    request: Request,
    user_id: str,
    payload: RoleUpdateRequest,
    admin_user: UserAccount = Depends(require_admin_user),
    db: Session = Depends(get_db),
):
    if user_id == admin_user.user_id and payload.role != "admin":
        raise HTTPException(status_code=400, detail="Administrators cannot demote themselves.")

    target = db.query(UserAccount).filter(UserAccount.user_id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="User account not found.")

    previous_role = target.role
    target.role = payload.role
    db.commit()
    db.refresh(target)

    record_audit_event(
        db,
        action="ADMIN_ROLE_CHANGE",
        actor_id=admin_user.user_id,
        actor_email=admin_user.email,
        target=target.email,
        status="success",
        ip_address=client_ip(request),
        metadata={"previous_role": previous_role, "new_role": payload.role},
    )
    _schedule_security_notification(
        target.email,
        event_summary="Your AgenticData role permissions changed",
        details=f"Your account role was updated from '{previous_role}' to '{payload.role}' by an administrator.",
    )
    return {"user": _serialize_user(target)}


@router.post(
    "/admin/users/{user_id}/verify", summary="Manually verify a pending user's email (Admin only)"
)
async def verify_user_by_admin(
    request: Request,
    user_id: str,
    admin_user: UserAccount = Depends(require_admin_user),
    db: Session = Depends(get_db),
):
    target = db.query(UserAccount).filter(UserAccount.user_id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="User account not found.")

    now = utcnow()
    target.email_verified = True
    if target.account_status == "pending_verification":
        target.account_status = "active"
    target.updated_at = now
    db.query(EmailVerificationToken).filter(
        EmailVerificationToken.user_id == target.user_id,
        EmailVerificationToken.used_at.is_(None),
    ).update({"used_at": now})
    db.commit()
    db.refresh(target)

    record_audit_event(
        db,
        action="ADMIN_VERIFY_USER",
        actor_id=admin_user.user_id,
        actor_email=admin_user.email,
        target=target.email,
        status="success",
        ip_address=client_ip(request),
    )
    return {"user": _serialize_user(target)}


@router.get("/admin/audit-logs", summary="View security and administrative audit logs (Admin only)")
async def get_admin_audit_logs(
    limit: int = Query(100, ge=1, le=500),
    admin_user: UserAccount = Depends(require_admin_user),
    db: Session = Depends(get_db),
):
    events = (
        db.query(AuditEvent)
        .order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
        .limit(limit)
        .all()
    )
    return {
        "events": [
            {
                "id": e.id,
                "actor_id": e.actor_id,
                "actor_email": e.actor_email,
                "action": e.action,
                "target": e.target,
                "status": e.status,
                "ip_address": e.ip_address,
                "metadata": e.metadata_json,
                "created_at": e.created_at.isoformat() if e.created_at else None,
            }
            for e in events
        ]
    }


@router.get(
    "/admin/smtp-status", summary="Inspect SMTP configuration and delivery diagnostics (Admin only)"
)
async def admin_smtp_status(
    admin_user: UserAccount = Depends(require_admin_user),
    db: Session = Depends(get_db),
):
    return get_smtp_diagnostics(db)


@router.post(
    "/admin/smtp-test",
    summary="Run live SMTP connection, TLS, auth, and test submission (Admin only)",
)
async def admin_smtp_test(
    request: Request,
    payload: SmtpTestRequest,
    admin_user: UserAccount = Depends(require_admin_user),
    db: Session = Depends(get_db),
):
    result = await send_test_email_async(payload.recipient_email.strip(), db)
    record_audit_event(
        db,
        action="ADMIN_SMTP_TEST",
        actor_id=admin_user.user_id,
        actor_email=admin_user.email,
        target=payload.recipient_email.strip().lower(),
        status="success" if result.get("accepted") else "failed",
        ip_address=client_ip(request),
        metadata={
            "error_category": result.get("error_category"),
            "smtp_host": result.get("smtp_host"),
        },
    )
    return result
