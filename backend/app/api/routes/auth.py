import base64
import hashlib
import hmac
import json
import os
import secrets
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from app.persistence.database import get_db
from app.persistence.models import UserAccount
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

router = APIRouter(prefix="/auth", tags=["auth"])

_PBKDF2_ITERATIONS = 120_000
_TOKEN_TTL_SECONDS = 60 * 60 * 24  # 24 hours


def _auth_secret() -> bytes:
    return os.getenv("AUTH_SECRET", "agenticdata-dev-auth-secret-change-in-prod").encode("utf-8")


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), _PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algo, salt, digest_hex = stored_hash.split("$", 2)
        if algo != "pbkdf2_sha256":
            return False
        candidate = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt.encode("utf-8"), _PBKDF2_ITERATIONS
        ).hex()
        return hmac.compare_digest(candidate, digest_hex)
    except Exception:
        return False


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(raw: str) -> bytes:
    pad = "=" * (-len(raw) % 4)
    return base64.urlsafe_b64decode((raw + pad).encode("ascii"))


def create_access_token(user: UserAccount) -> str:
    payload = {
        "sub": user.user_id,
        "email": user.email,
        "name": user.name,
        "role": user.role,
        "exp": int(time.time()) + _TOKEN_TTL_SECONDS,
    }
    encoded = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = hmac.new(_auth_secret(), encoded.encode("ascii"), hashlib.sha256).digest()
    return f"{encoded}.{_b64url_encode(sig)}"


def decode_access_token(token: str) -> dict[str, Any]:
    try:
        encoded, sig_b64 = token.split(".", 1)
        expected_sig = hmac.new(_auth_secret(), encoded.encode("ascii"), hashlib.sha256).digest()
        provided_sig = _b64url_decode(sig_b64)
        if not hmac.compare_digest(expected_sig, provided_sig):
            raise ValueError("Invalid token signature.")
        payload = json.loads(_b64url_decode(encoded).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            raise ValueError("Session token has expired.")
        return payload
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("Malformed authentication token.") from exc


def _serialize_user(u: UserAccount) -> dict[str, Any]:
    return {
        "id": u.user_id,
        "email": u.email,
        "name": u.name,
        "role": u.role,
        "organization": u.organization,
        "is_active": bool(u.is_active),
        "last_login": u.last_login_at.isoformat() if u.last_login_at else None,
        "created_at": u.created_at.isoformat() if u.created_at else None,
    }


def ensure_default_accounts(db: Session) -> None:
    """Seed local workspace User & Admin accounts idempotently if missing."""
    defaults = [
        (
            os.getenv("DEFAULT_USER_EMAIL", "user@agenticdata.ai").strip().lower(),
            "Workspace Analyst",
            os.getenv("DEFAULT_USER_PASSWORD", "User@1234"),
            "user",
            "Analytics Team",
        ),
        (
            os.getenv("DEFAULT_ADMIN_EMAIL", "admin@agenticdata.ai").strip().lower(),
            "Platform Administrator",
            os.getenv("DEFAULT_ADMIN_PASSWORD", "Admin@1234"),
            "admin",
            "Platform Governance",
        ),
    ]
    changed = False
    for email, name, password, role, org in defaults:
        if not db.query(UserAccount).filter(UserAccount.email == email).first():
            db.add(
                UserAccount(
                    user_id=f"usr_{uuid.uuid4().hex[:12]}",
                    email=email,
                    name=name,
                    password_hash=hash_password(password),
                    role=role,
                    organization=org,
                    is_active=True,
                )
            )
            changed = True
    if changed:
        db.commit()


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=1, max_length=200)
    portal: Literal["user", "admin"] = "user"


class RegisterRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=8, max_length=200)
    organization: str = Field("Personal Workspace", max_length=120)


def _get_current_user(
    authorization: str | None = Header(None),
    db: Session = Depends(get_db),
) -> UserAccount:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Authentication credentials required.")
    token = authorization.split(" ", 1)[1].strip()
    try:
        payload = decode_access_token(token)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc

    user = db.query(UserAccount).filter(UserAccount.user_id == payload.get("sub")).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="Account is inactive or no longer exists.")
    return user


def _require_admin(current_user: UserAccount = Depends(_get_current_user)) -> UserAccount:
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Administrator role required.")
    return current_user


@router.post("/login", summary="Authenticate into User or Admin portal")
async def login(payload: LoginRequest, db: Session = Depends(get_db)):
    ensure_default_accounts(db)
    normalized_email = payload.email.strip().lower()
    user = db.query(UserAccount).filter(UserAccount.email == normalized_email).first()

    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account has been deactivated by an administrator.")

    if payload.portal == "admin" and user.role != "admin":
        raise HTTPException(
            status_code=403,
            detail="Administrator privileges are required to sign in to the Admin Portal.",
        )

    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(user)

    token = create_access_token(user)
    return {
        "access_token": token,
        "token_type": "bearer",
        "portal": payload.portal,
        "user": _serialize_user(user),
    }


@router.post("/register", summary="Register a standard workspace User account")
async def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    ensure_default_accounts(db)
    normalized_email = payload.email.strip().lower()
    if "@" not in normalized_email or "." not in normalized_email.split("@")[-1]:
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")

    if db.query(UserAccount).filter(UserAccount.email == normalized_email).first():
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    user = UserAccount(
        user_id=f"usr_{uuid.uuid4().hex[:12]}",
        email=normalized_email,
        name=payload.name.strip(),
        password_hash=hash_password(payload.password),
        role="user",
        organization=(payload.organization or "Personal Workspace").strip(),
        is_active=True,
        last_login_at=datetime.now(timezone.utc),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user)
    return {
        "access_token": token,
        "token_type": "bearer",
        "portal": "user",
        "user": _serialize_user(user),
    }


@router.get("/me", summary="Get currently authenticated User or Admin session")
async def get_me(current_user: UserAccount = Depends(_get_current_user)):
    return {"user": _serialize_user(current_user)}


@router.get("/admin/users", summary="List workspace accounts (Admin only)")
async def list_workspace_users(
    admin_user: UserAccount = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    users = db.query(UserAccount).order_by(UserAccount.created_at.desc()).all()
    return {"users": [_serialize_user(u) for u in users]}


@router.post("/admin/users/{user_id}/toggle-active", summary="Toggle account active status (Admin only)")
async def toggle_user_active(
    user_id: str,
    admin_user: UserAccount = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    if user_id == admin_user.user_id:
        raise HTTPException(status_code=400, detail="Administrators cannot deactivate their own active session.")

    target = db.query(UserAccount).filter(UserAccount.user_id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="User account not found.")

    target.is_active = not bool(target.is_active)
    db.commit()
    db.refresh(target)
    return {"user": _serialize_user(target)}

