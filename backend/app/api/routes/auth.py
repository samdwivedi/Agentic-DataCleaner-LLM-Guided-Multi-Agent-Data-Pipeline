import logging
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Literal
from urllib.parse import urlencode

import httpx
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
    is_smtp_configured,
    send_password_reset_email,
    send_verification_email,
)
from app.auth.security import (
    generate_opaque_token,
    hash_password,
    hash_token,
    is_valid_email,
    safe_next_url,
    sign_oauth_state,
    validate_password_strength,
    verify_oauth_state,
    verify_password,
)
from app.config.rate_limit import limiter
from app.persistence.database import get_db
from app.persistence.models import (
    AuditEvent,
    AuthSession,
    EmailVerificationToken,
    OAuthIdentity,
    PasswordResetToken,
    PipelineSession,
    UserAccount,
)
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])

_OAUTH_TX_COOKIE = "agentic_oauth_tx"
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


def _frontend_base_url() -> str:
    return os.getenv("APP_BASE_URL", "http://localhost:3000").rstrip("/")


def _google_oauth_config() -> tuple[str, str, str]:
    client_id = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    client_secret = os.getenv("GOOGLE_CLIENT_SECRET", "").strip()
    redirect_uri = os.getenv(
        "GOOGLE_REDIRECT_URI", "http://localhost:3000/api/auth/google/callback"
    ).strip()
    return client_id, client_secret, redirect_uri


def _is_google_oauth_enabled() -> bool:
    cid, csec, _ = _google_oauth_config()
    return bool(cid and csec)


def _admin_allowlist_emails() -> set[str]:
    raw = os.getenv("ADMIN_ALLOWLIST_EMAILS", "")
    return {e.strip().lower() for e in raw.split(",") if e.strip()}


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


# ── Auth Capabilities ─────────────────────────────────────────────────────────


@router.get("/providers", summary="Expose enabled auth capabilities (no secrets)")
async def auth_providers():
    return {
        "google_enabled": _is_google_oauth_enabled(),
        "smtp_configured": is_smtp_configured(),
        "password_min_length": 8,
    }


# ── Registration & Verification ───────────────────────────────────────────────


@router.post("/register", status_code=201, summary="Register a standard workspace User account")
@limiter.limit("10/minute")
async def register(request: Request, payload: RegisterRequest, db: Session = Depends(get_db)):
    if not payload.accept_terms:
        raise HTTPException(status_code=400, detail="You must accept the Terms of Service and Privacy Policy.")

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
    dispatched = send_verification_email(user.email, raw_verify_token)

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

    return {
        "registered": True,
        "verification_required": True,
        "email_dispatched": dispatched,
        "message": (
            "Account created. A verification link has been sent to your email address."
            if dispatched
            else "Account created. SMTP email delivery is not configured on this server; an administrator must configure SMTP_* or verify your email."
        ),
    }


@router.post("/verify-email", summary="Verify account email address using single-use token")
async def verify_email(request: Request, payload: VerifyEmailRequest, db: Session = Depends(get_db)):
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
    if user and user.is_active and not user.email_verified:
        raw_token = _create_verification_token(db, user)
        send_verification_email(user.email, raw_token)

    return {
        "sent": True,
        "message": "If an unverified account matches that email, a new verification link has been sent.",
    }


# ── Email & Password Login + Logout ───────────────────────────────────────────


@router.post("/login", summary="Authenticate User or Admin into HttpOnly cookie session")
@limiter.limit("15/minute")
async def login(request: Request, response: Response, payload: LoginRequest, db: Session = Depends(get_db)):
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
        raise HTTPException(status_code=403, detail="Account has been disabled by an administrator.")

    if not user.password_hash:
        raise HTTPException(
            status_code=401,
            detail="This account uses Google Sign-In or requires a password reset.",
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
        send_password_reset_email(user.email, raw_token)
        record_audit_event(
            db,
            action="PASSWORD_RESET_REQUESTED",
            actor_id=user.user_id,
            actor_email=user.email,
            status="success",
            ip_address=client_ip(request),
        )

    # Always return generic message to prevent email enumeration
    return {
        "submitted": True,
        "message": "If an active account is registered with that email, a password reset link has been sent.",
    }


@router.post("/reset-password", summary="Complete password reset and invalidate active sessions")
async def reset_password(
    request: Request, response: Response, payload: ResetPasswordRequest, db: Session = Depends(get_db)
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
        raise HTTPException(status_code=400, detail="Password reset token is invalid or has expired.")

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

    return {"reset": True, "message": "Your password has been updated. Please sign in again."}


# ── Real Google OAuth 2.0 ─────────────────────────────────────────────────────


@router.get("/google/login", summary="Initiate Google OAuth 2.0 sign-in flow")
async def google_login(
    portal: Literal["user", "admin"] = Query("user"),
    next_path: str | None = Query(None, alias="next"),
):
    client_id, client_secret, redirect_uri = _google_oauth_config()
    if not client_id or not client_secret:
        raise HTTPException(
            status_code=503,
            detail="Google OAuth is not configured on the server (set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET).",
        )

    default_dest = "/admin/dashboard" if portal == "admin" else "/dashboard"
    validated_next = safe_next_url(next_path, default=default_dest)
    state_nonce = generate_opaque_token(24)
    oidc_nonce = generate_opaque_token(24)

    signed_tx = sign_oauth_state(
        {
            "state": state_nonce,
            "nonce": oidc_nonce,
            "portal": portal,
            "next": validated_next,
        }
    )

    auth_params = urlencode(
        {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "openid email profile",
            "state": state_nonce,
            "nonce": oidc_nonce,
            "access_type": "online",
            "prompt": "select_account",
        }
    )
    redirect_resp = RedirectResponse(
        url=f"https://accounts.google.com/o/oauth2/v2/auth?{auth_params}",
        status_code=302,
    )
    redirect_resp.set_cookie(
        key=_OAUTH_TX_COOKIE,
        value=signed_tx,
        httponly=True,
        secure=_cookie_secure(),
        samesite="lax",
        max_age=600,
        path="/",
    )
    return redirect_resp


@router.get("/google/callback", summary="Handle Google OAuth 2.0 callback safely")
async def google_callback(
    request: Request,
    code: str | None = Query(None),
    state: str | None = Query(None),
    error: str | None = Query(None),
    db: Session = Depends(get_db),
):
    fe_base = _frontend_base_url()
    tx_cookie = request.cookies.get(_OAUTH_TX_COOKIE)
    portal = "user"
    login_path = "/login"

    if error:
        return RedirectResponse(url=f"{fe_base}/login?error=google_cancelled", status_code=302)

    if not tx_cookie or not code or not state:
        record_audit_event(
            db,
            action="OAUTH_GOOGLE_FAILED",
            status="failed",
            ip_address=client_ip(request),
            metadata={"reason": "missing_state_or_code"},
        )
        raise HTTPException(status_code=400, detail="Invalid OAuth callback parameters.")

    try:
        tx_data = verify_oauth_state(tx_cookie)
    except (ValueError, TypeError) as exc:
        record_audit_event(
            db,
            action="OAUTH_GOOGLE_FAILED",
            status="failed",
            ip_address=client_ip(request),
            metadata={"reason": "invalid_signed_tx"},
        )
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    portal = tx_data.get("portal", "user")
    login_path = "/admin/login" if portal == "admin" else "/login"

    if not secrets.compare_digest(state, str(tx_data.get("state", ""))):
        record_audit_event(
            db,
            action="OAUTH_GOOGLE_FAILED",
            status="blocked",
            ip_address=client_ip(request),
            metadata={"reason": "state_mismatch"},
        )
        raise HTTPException(status_code=400, detail="OAuth state mismatch.")

    client_id, client_secret, redirect_uri = _google_oauth_config()
    if not client_id or not client_secret:
        raise HTTPException(status_code=503, detail="Google OAuth is not configured.")

    try:
        async with httpx.AsyncClient(timeout=15.0) as http_client:
            token_resp = await http_client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "code": code,
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "redirect_uri": redirect_uri,
                    "grant_type": "authorization_code",
                },
            )
            token_resp.raise_for_status()
            token_data = token_resp.json()

            id_token = token_data.get("id_token")
            access_token = token_data.get("access_token")
            if not id_token and not access_token:
                raise ValueError("Missing Google identity token.")

            claims: dict[str, Any] = {}
            if id_token:
                ti_resp = await http_client.get(
                    "https://oauth2.googleapis.com/tokeninfo",
                    params={"id_token": id_token},
                )
                ti_resp.raise_for_status()
                claims = ti_resp.json()
                if claims.get("aud") != client_id:
                    raise ValueError("Google token audience mismatch.")
                if tx_data.get("nonce") and claims.get("nonce") and claims.get("nonce") != tx_data.get("nonce"):
                    raise ValueError("Google OIDC nonce mismatch.")

            if access_token and not claims.get("email"):
                ui_resp = await http_client.get(
                    "https://openidconnect.googleapis.com/v1/userinfo",
                    headers={"Authorization": f"Bearer {access_token}"},
                )
                ui_resp.raise_for_status()
                claims = ui_resp.json()

    except Exception as exc:
        logger.warning("Google OAuth exchange failed: %s", exc)
        record_audit_event(
            db,
            action="OAUTH_GOOGLE_FAILED",
            status="failed",
            ip_address=client_ip(request),
            metadata={"reason": "token_exchange_error"},
        )
        return RedirectResponse(url=f"{fe_base}{login_path}?error=google_auth_failed", status_code=302)

    google_sub = str(claims.get("sub") or "")
    email = str(claims.get("email") or "").strip().lower()
    email_verified = str(claims.get("email_verified", "")).lower() == "true" or claims.get("email_verified") is True
    full_name = str(claims.get("name") or email.split("@")[0]).strip()

    if not google_sub or not email or not email_verified:
        return RedirectResponse(url=f"{fe_base}{login_path}?error=google_email_unverified", status_code=302)

    # Find linked OAuth identity or verified UserAccount by email
    identity = (
        db.query(OAuthIdentity)
        .filter(OAuthIdentity.provider == "google", OAuthIdentity.provider_user_id == google_sub)
        .first()
    )
    user = None
    if identity:
        user = db.query(UserAccount).filter(UserAccount.user_id == identity.user_id).first()
    if not user:
        user = db.query(UserAccount).filter(UserAccount.email == email).first()

    # Admin portal gate: never allow arbitrary Google accounts admin privileges
    if portal == "admin":
        allowlisted = email in _admin_allowlist_emails()
        is_provisioned_admin = bool(user and (user.role or "").lower() == "admin")
        if not (allowlisted or is_provisioned_admin):
            record_audit_event(
                db,
                action="FORBIDDEN_ADMIN_ACCESS",
                actor_id=user.user_id if user else None,
                actor_email=email,
                target="/admin/login",
                status="blocked",
                ip_address=client_ip(request),
                metadata={"provider": "google"},
            )
            return RedirectResponse(url=f"{fe_base}/admin/login?error=admin_unauthorized", status_code=302)

    if not user:
        new_role = "admin" if (portal == "admin" and email in _admin_allowlist_emails()) else "user"
        user = UserAccount(
            user_id=f"usr_{uuid.uuid4().hex[:12]}",
            email=email,
            name=full_name,
            password_hash=None,
            role=new_role,
            organization="Google Workspace",
            email_verified=True,
            account_status="active",
            is_active=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)

    if not user.is_active or user.account_status == "disabled":
        return RedirectResponse(url=f"{fe_base}{login_path}?error=account_disabled", status_code=302)

    if not identity:
        db.add(
            OAuthIdentity(
                id=f"oid_{uuid.uuid4().hex[:14]}",
                user_id=user.user_id,
                provider="google",
                provider_user_id=google_sub,
                email_at_provider=email,
            )
        )

    user.email_verified = True
    if user.account_status == "pending_verification":
        user.account_status = "active"
    user.last_login_at = utcnow()
    db.commit()
    db.refresh(user)

    next_dest = safe_next_url(
        tx_data.get("next"),
        default="/admin/dashboard" if portal == "admin" else "/dashboard",
    )
    redirect_resp = RedirectResponse(url=f"{fe_base}{next_dest}", status_code=302)
    redirect_resp.delete_cookie(_OAUTH_TX_COOKIE, path="/")
    _issue_session_cookies(
        response=redirect_resp,
        db=db,
        user=user,
        remember_me=True,
        request=request,
    )

    record_audit_event(
        db,
        action="OAUTH_GOOGLE_SUCCESS",
        actor_id=user.user_id,
        actor_email=user.email,
        status="success",
        ip_address=client_ip(request),
        metadata={"portal": portal},
    )
    return redirect_resp


# ── Admin Governance Endpoints (Strict ADMIN RBAC) ────────────────────────────


@router.get("/admin/overview", summary="System, job, user & security metrics for Admin dashboard")
async def admin_overview(
    admin_user: UserAccount = Depends(require_admin_user),
    db: Session = Depends(get_db),
):
    users = db.query(UserAccount).all()
    sessions = db.query(PipelineSession).all()
    recent_events = (
        db.query(AuditEvent).order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc()).limit(25).all()
    )

    failed_audit_count = (
        db.query(AuditEvent)
        .filter(AuditEvent.status.in_(["failed", "blocked", "locked"]))
        .count()
    )

    processing_statuses = {"uploaded", "analyzed", "strategy_ready", "validated"}
    processing_jobs = sum(1 for s in sessions if s.status in processing_statuses)
    failed_jobs = sum(1 for s in sessions if s.status in {"failed", "rejected"})

    return {
        "metrics": {
            "total_users": len(users),
            "active_users": sum(1 for u in users if u.is_active and u.account_status == "active"),
            "disabled_users": sum(1 for u in users if not u.is_active or u.account_status == "disabled"),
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


@router.post("/admin/users/{user_id}/toggle-active", summary="Activate/deactivate account (Admin only)")
async def toggle_user_active(
    request: Request,
    user_id: str,
    admin_user: UserAccount = Depends(require_admin_user),
    db: Session = Depends(get_db),
):
    if user_id == admin_user.user_id:
        raise HTTPException(status_code=400, detail="Administrators cannot disable their own active session.")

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
