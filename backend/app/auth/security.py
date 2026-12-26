import hashlib
import hmac
import os
import re
import secrets
from typing import Any

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

_ARGON2 = PasswordHasher(time_cost=2, memory_cost=65536, parallelism=2)
_PBKDF2_ITERATIONS = 120_000


def _auth_secret() -> str:
    return os.getenv("AUTH_SECRET", "agenticdata-dev-session-secret-change-in-production")


def hash_password(password: str) -> str:
    """Hash password with Argon2id (OWASP recommended)."""
    return _ARGON2.hash(password)


def verify_password(password: str, stored_hash: str | None) -> tuple[bool, bool]:
    """
    Verify password against Argon2id or legacy PBKDF2-SHA256 hash.
    Returns (is_valid, needs_rehash).
    """
    if not stored_hash:
        return False, False
    if stored_hash.startswith("$argon2"):
        try:
            valid = _ARGON2.verify(stored_hash, password)
            return valid, _ARGON2.check_needs_rehash(stored_hash)
        except VerifyMismatchError:
            return False, False
        except Exception:
            return False, False

    if stored_hash.startswith("pbkdf2_sha256$"):
        try:
            _, salt, digest_hex = stored_hash.split("$", 2)
            candidate = hashlib.pbkdf2_hmac(
                "sha256", password.encode("utf-8"), salt.encode("utf-8"), _PBKDF2_ITERATIONS
            ).hex()
            return hmac.compare_digest(candidate, digest_hex), True
        except Exception:
            return False, False

    return False, False


def generate_opaque_token(nbytes: int = 32) -> str:
    """Generate cryptographically secure URL-safe random token."""
    return secrets.token_urlsafe(nbytes)


def hash_token(raw_token: str) -> str:
    """One-way SHA-256 hex digest for storing session, reset, and verification tokens."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def constant_time_equals(a: str | None, b: str | None) -> bool:
    if not a or not b:
        return False
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def validate_password_strength(password: str) -> str | None:
    """Return error string if password fails policy, else None."""
    if len(password) < 8:
        return "Password must be at least 8 characters long."
    if not re.search(r"[A-Z]", password):
        return "Password must include at least one uppercase letter."
    if not re.search(r"[a-z]", password):
        return "Password must include at least one lowercase letter."
    if not re.search(r"\d", password):
        return "Password must include at least one digit."
    return None


def is_valid_email(email: str) -> bool:
    cleaned = (email or "").strip()
    return bool(re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", cleaned)) and len(cleaned) <= 254


def safe_next_url(next_url: str | None, default: str = "/dashboard") -> str:
    """Prevent open-redirect vulnerabilities by allowing strictly relative single-slash paths."""
    if not next_url:
        return default
    candidate = next_url.strip()
    if not candidate.startswith("/") or candidate.startswith("//") or "\\" in candidate:
        return default
    if any(proto in candidate.lower() for proto in ("http:", "https:", "javascript:", "data:")):
        return default
    return candidate


def sign_oauth_state(payload: dict[str, Any]) -> str:
    serializer = URLSafeTimedSerializer(_auth_secret(), salt="agenticdata-oauth-state")
    return serializer.dumps(payload)


def verify_oauth_state(signed: str, max_age_seconds: int = 600) -> dict[str, Any]:
    serializer = URLSafeTimedSerializer(_auth_secret(), salt="agenticdata-oauth-state")
    try:
        data = serializer.loads(signed, max_age=max_age_seconds)
        if not isinstance(data, dict):
            raise TypeError("Invalid OAuth state payload.")
        return data
    except (BadSignature, SignatureExpired, TypeError) as exc:
        raise ValueError("Invalid or expired OAuth state parameter.") from exc
