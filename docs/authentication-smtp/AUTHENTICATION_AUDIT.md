# Authentication Audit (`docs/authentication-smtp/AUTHENTICATION_AUDIT.md`)

**Status:** Post-Implementation Audit — AgenticData V2.0  
**Scope:** Backend FastAPI (`backend/app/auth/`, `backend/app/api/routes/auth.py`), Persistence (`backend/app/persistence/models.py`), Next.js App Router (`frontend/src/app/`, `frontend/src/middleware.ts`).

---

## 1. Existing System Inventory

- **Password Hashing (`backend/app/auth/security.py`):** Argon2id via `argon2-cffi` (`PasswordHasher(time_cost=2, memory_cost=65536, parallelism=2)`), with automatic transparent upgrade support for legacy `pbkdf2_sha256$` hashes upon sign-in.
- **Session Management (`backend/app/auth/dependencies.py`, `backend/app/api/routes/auth.py`):**
  - Server-side `auth_sessions` records storing SHA-256 digests (`hash_token(raw_token)`).
  - Delivered via `HttpOnly`, `SameSite=lax` cookie (`agentic_session`) paired with a non-HttpOnly double-submit CSRF cookie (`agentic_csrf`) validated against `X-CSRF-Token` on `POST`/`PUT`/`PATCH`/`DELETE`.
  - Default session lifetime: 8 hours (`remember_me=false`) or 30 days (`remember_me=true`).
- **Database Schema (`backend/app/persistence/models.py`):**
  - `user_accounts`: `user_id`, `email`, `name`, `password_hash`, `role` (`user`|`admin`), `organization`, `email_verified`, `account_status`, `is_active`, `failed_login_attempts`, `locked_until`, `last_login_at`, `created_at`, `updated_at`.
  - `oauth_identities`: Preserved for historical provider mappings (`provider`, `provider_user_id`, `email_at_provider`) while Google OAuth endpoints are disabled.
  - `auth_sessions`, `email_verification_tokens`, `password_reset_tokens`, `audit_events`, and new `email_delivery_logs`.
- **Middleware & RBAC (`frontend/src/middleware.ts`, `backend/app/auth/dependencies.py`):**
  - Next.js edge middleware validates `agentic_session` via `/auth/me` against FastAPI before rendering protected workspace routes (`/dashboard`, `/overview`, `/pipeline`, `/datasets`, `/research`, `/settings`, `/audit`, `/admin/*` except `/admin/login`).
  - Public informational routes (`/`, `/docs`, `/about`, `/privacy`, `/terms`, `/security`) and auth routes (`/login`, `/register`, `/forgot-password`, `/reset-password`, `/verify-email`, `/admin/login`) remain accessible without login.

## 2. Findings Addressed in This Update

1. **Google OAuth Removal:** Disabled `/auth/google/login` and `/auth/google/callback` (`410 Gone`) and removed Google Sign-In UI from `/login` and `/admin/login` while preserving `oauth_identities` records.
2. **Email / SMTP Upgrades (`backend/app/auth/email_service.py`):** Replaced synchronous plain-text `smtplib` sending with async `aiosmtplib` delivery, responsive multipart HTML + plain-text templates, bounded exponential backoff on transient failures, idempotency protection, durable `email_delivery_logs`, startup validation, and live Admin SMTP diagnostics.

