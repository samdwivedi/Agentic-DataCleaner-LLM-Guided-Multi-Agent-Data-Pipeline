# Email Verification Workflow (`EMAIL_VERIFICATION_FLOW.md`)

**Endpoints:**
- `POST /api/auth/register`
- `POST /api/auth/verify-email`
- `POST /api/auth/resend-verification`
- `POST /api/auth/admin/users/{user_id}/verify` (Admin override with audit trail)

---

## End-to-End Lifecycle

1. **Registration (`POST /auth/register`):**
   - Rate-limited (`10/minute`).
   - Validates Terms acceptance, email syntax, password confirmation, password strength (`>=8` chars, upper, lower, digit), and duplicate email (`409`).
   - Forces `role="user"`, `email_verified=False`, `account_status="pending_verification"`, and hashes password with Argon2id.
2. **Token Creation (`_create_verification_token`):**
   - Invalidates any prior unused `EmailVerificationToken` rows for the user (`used_at = utcnow()`).
   - Generates a 32-byte URL-safe opaque token (`secrets.token_urlsafe`), stores only its SHA-256 hex digest (`hash_token`), and sets 24-hour expiration.
3. **Async SMTP Delivery:**
   - Sends multipart HTML + plain-text `Verify your AgenticData account` email using `send_verification_email_async` with `idempotency_key="verify:<token_hash>"`.
   - Returns honest `email_dispatched` boolean and failure guidance if SMTP fails or is unconfigured—never marking the account verified prematurely.
4. **Verification (`POST /auth/verify-email`):**
   - Computes `hash_token(token)` and looks up an unused, non-expired `EmailVerificationToken`.
   - Marks `used_at`, sets `email_verified=True`, transitions `account_status` to `"active"`, and records `EMAIL_VERIFIED` audit log.
5. **Resend Verification (`POST /auth/resend-verification`):**
   - Rate-limited (`5/minute`), anti-enumeration generic response, invalidates older unused tokens, and issues + mails a fresh token.

