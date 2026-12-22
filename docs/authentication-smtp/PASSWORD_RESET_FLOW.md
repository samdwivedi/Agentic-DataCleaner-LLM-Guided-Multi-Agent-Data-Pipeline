# Password Reset Workflow (`PASSWORD_RESET_FLOW.md`)

**Routes:** `/forgot-password`, `/reset-password`  
**API Endpoints:** `POST /api/auth/forgot-password`, `POST /api/auth/reset-password`

---

## Workflow Guarantees

1. **Request Reset (`POST /auth/forgot-password`):**
   - Rate-limited (`5/minute`).
   - For unknown, disabled, or active accounts, always returns a uniform HTTP `200` message (`"If an active account is registered with that email, a password reset link has been sent."`) to prevent account enumeration.
   - Invalidates any existing unused `PasswordResetToken` rows for the target user, generates a fresh 32-byte token, stores only its SHA-256 hash (`expires_at = now + 30 minutes`), and sends the `Reset your AgenticData password` multipart email via async SMTP.
   - Token URLs are built strictly from configured `APP_BASE_URL`, never untrusted HTTP `Host` headers, and tokens are not logged when SMTP is configured.
2. **Complete Reset (`POST /auth/reset-password`):**
   - Validates new password strength (`>=8` chars, upper, lower, digit) and confirmation match.
   - Verifies token SHA-256 digest exists, `used_at IS NULL`, and `expires_at > utcnow()`.
   - Updates `user.password_hash` with Argon2id, resets `failed_login_attempts=0`, clears temporary lockout if any, marks `used_at = utcnow()` (single-use), and **revokes all active `AuthSession` rows** for that user (`revoked_at = utcnow()`).
   - Clears browser cookies and schedules a security notification email (`Important security notification for your AgenticData account`).
   - Works identically for both `user` and provisioned `admin` accounts.

