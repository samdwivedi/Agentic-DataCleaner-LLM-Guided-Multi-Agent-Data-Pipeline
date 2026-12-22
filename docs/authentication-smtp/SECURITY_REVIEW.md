# Authentication & Email Security Review (`SECURITY_REVIEW.md`)

---

## Implemented Controls Checklist

| Control | Implementation |
| :--- | :--- |
| **Password Hashing** | Argon2id (`time_cost=2, memory_cost=65536, parallelism=2`), never plaintext |
| **Session Cookies** | `HttpOnly`, `SameSite=lax`, optional `Secure` in production, SHA-256 token hash in `auth_sessions` |
| **CSRF Protection** | Double-submit `agentic_csrf` cookie verified against `X-CSRF-Token` on all mutating cookie requests |
| **Tokens (Verify / Reset)** | `secrets.token_urlsafe(32)`, SHA-256 hashed in DB, single-use (`used_at`), bounded TTL (24h verify / 30m reset) |
| **Open Redirect Prevention** | Strict `safe_next_url` validation allowing relative single-slash paths only |
| **Email Enumeration Defense** | `/auth/forgot-password` and `/auth/resend-verification` return uniform HTTP 200 responses |
| **Rate Limiting & Lockout** | SlowAPI route limits + 5-failure temporary account lockout (`423`, 15 min) |
| **HTML Email Safety** | `html.escape(..., quote=True)` applied to all dynamic template fields and URLs |
| **Trusted Verification Links** | Uses `APP_BASE_URL` env variable only — never `Host` or `X-Forwarded-Host` headers |
| **Credential Protection** | SMTP passwords never stored in frontend bundles, API responses, `EmailDeliveryLog`, or startup logs |
| **Error Classification** | Auth (`535`), recipient (`SMTPRecipientsRefused`), and TLS failures fail fast without retry storms |
| **Privilege Escalation Guard** | Server-enforced `role="user"` on `/auth/register`; strict `require_admin_user` on `/auth/admin/*` |
| **Disabled Google OAuth** | `/auth/google/login` and `/callback` return `410 Gone` and audit `OAUTH_GOOGLE_DISABLED_BLOCKED` |

## Operational Recommendations

1. Set a strong 64+ character `AUTH_SECRET` and `ENVIRONMENT=production` (`COOKIE_SECURE=true`) with HTTPS termination in production.
2. Never use personal/unauthenticated SMTP relays in production; use an authenticated provider with DKIM + SPF verified for `SMTP_FROM_EMAIL`.
3. Provision admin accounts exclusively via `provision_admin.py` environment bootstrap variables or an existing authenticated admin using `POST /auth/admin/users/{user_id}/role`.

