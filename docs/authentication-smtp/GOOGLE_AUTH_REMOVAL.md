# Google Authentication Temporary Removal (`GOOGLE_AUTH_REMOVAL.md`)

> Google Sign-In is temporarily unavailable. Email and password authentication are currently supported.

---

## 1. Frontend Changes

- **[`frontend/src/app/login/page.tsx`](../../frontend/src/app/login/page.tsx):**
  - Removed the `Continue with Google` button and Google SVG mark.
  - Removed `handleGoogleSignIn`, `googleEnabled` polling, and `OAUTH_ERROR_COPY` (`google_cancelled`, `google_auth_failed`, `google_email_unverified`).
  - Login view now renders strictly Email & Password authentication with Remember Me, Forgot Password, and Create Account.
- **[`frontend/src/app/admin/login/page.tsx`](../../frontend/src/app/admin/login/page.tsx):**
  - Removed `Continue with Allowlisted Google Account` button, `handleGoogleAdmin`, `googleEnabled` polling, and Google error handlers.

## 2. Backend Changes

- **[`backend/app/api/routes/auth.py`](../../backend/app/api/routes/auth.py):**
  - `GET /auth/providers` now returns `{"google_enabled": false, "google_disabled_reason": "Google Sign-In is temporarily unavailable. Email and password authentication are currently supported.", ...}`.
  - `GET /auth/google/login` and `GET /auth/google/callback` now record `OAUTH_GOOGLE_DISABLED_BLOCKED` audit events and return **`410 Gone`**. Neither route can exchange tokens, create accounts, or issue session cookies.
  - Removed runtime dependency on `httpx` and `RedirectResponse` from `auth.py`.

## 3. Preserved Artifacts for Future Restoration

- **Database Table Preserved:** `OAuthIdentity` (`oauth_identities`) in `backend/app/persistence/models.py` was **not dropped**, keeping historical `provider_user_id` mappings intact.
- **Crypto State Helpers Preserved:** `sign_oauth_state`, `verify_oauth_state`, and `safe_next_url` remain in `backend/app/auth/security.py`.
- **Retained Env Var Slots (Commented in `.env.example`):**
  - `GOOGLE_CLIENT_ID`
  - `GOOGLE_CLIENT_SECRET`
  - `GOOGLE_REDIRECT_URI`
  - `ADMIN_ALLOWLIST_EMAILS`

## 4. Handling Former Passwordless OAuth Users

If a historical OAuth-only user attempts email/password sign-in without a `password_hash`, `POST /auth/login` instructs them to set a password securely via `/forgot-password` using SMTP recovery.

