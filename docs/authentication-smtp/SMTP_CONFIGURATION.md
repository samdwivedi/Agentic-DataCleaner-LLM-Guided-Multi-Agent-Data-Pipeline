# SMTP Configuration Guide (`SMTP_CONFIGURATION.md`)

**Email Transport Engine:** `aiosmtplib>=5.0.0` (`backend/app/auth/email_service.py`)

---

## 1. Required & Supported Environment Variables

| Variable | Required | Default | Purpose |
| :--- | :--- | :--- | :--- |
| `SMTP_HOST` | Yes | *(empty)* | SMTP relay hostname (e.g., `smtp.sendgrid.net`, `email-smtp.us-east-1.amazonaws.com`, or `127.0.0.1` for dev server) |
| `SMTP_PORT` | Yes | `587` | `587` (STARTTLS), `465` (Implicit TLS/SSL), or `1025` (Local Dev SMTP) |
| `SMTP_USERNAME` *(alias `SMTP_USER`)* | Provider-dependent | *(empty)* | SMTP authentication username (required alongside `SMTP_PASSWORD` for authenticated relays) |
| `SMTP_PASSWORD` | Provider-dependent | *(empty)* | SMTP password or API key (never exposed to frontend or logged) |
| `SMTP_FROM_EMAIL` *(alias `SMTP_FROM`)* | Yes | `no-reply@agenticdata.local` | Verified sender email address |
| `SMTP_FROM_NAME` | No | `AgenticData` | Display name in `From:` header |
| `SMTP_USE_TLS` | No | `true` | Enables STARTTLS on non-465 ports |
| `SMTP_TIMEOUT` | No | `15` | Connection/submission timeout in seconds (`3.0` to `60.0`) |
| `APP_BASE_URL` | Yes | `http://localhost:3000` | Trusted origin for verification and reset links (never uses untrusted `Host` headers) |

---

## 2. Example Provider Configurations

### Option A: Local Development Relay (`dev_smtp_server.py`)
```env
APP_BASE_URL=http://localhost:3000
SMTP_HOST=127.0.0.1
SMTP_PORT=1025
SMTP_USERNAME=
SMTP_PASSWORD=
SMTP_FROM_EMAIL=no-reply@agenticdata.local
SMTP_FROM_NAME=AgenticData
SMTP_USE_TLS=false
SMTP_TIMEOUT=15
```
Start the local SMTP + Web Inbox server:
```powershell
$env:PYTHONPATH="backend"; .venv\Scripts\python.exe -m app.auth.dev_smtp_server
```
View captured verification & reset emails at `http://127.0.0.1:1080`.

### Option B: Gmail (App Password) / STARTTLS
```env
APP_BASE_URL=https://app.yourdomain.com
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USERNAME=your-account@gmail.com
SMTP_PASSWORD=<16-char-google-app-password>
SMTP_FROM_EMAIL=your-account@gmail.com
SMTP_FROM_NAME=AgenticData
SMTP_USE_TLS=true
SMTP_TIMEOUT=15
```

### Option C: AWS SES / SendGrid / Postmark
```env
SMTP_HOST=smtp.sendgrid.net
SMTP_PORT=587
SMTP_USERNAME=apikey
SMTP_PASSWORD=<provider-api-key>
SMTP_FROM_EMAIL=no-reply@verified-domain.com
SMTP_FROM_NAME=AgenticData
SMTP_USE_TLS=true
SMTP_TIMEOUT=15
```

## 3. Startup Validation & Live Verification

- `validate_smtp_config()` runs automatically in FastAPI `lifespan` (`backend/app/main.py`) and checks host, port integer parsing, sender format, and paired credentials without printing secrets.
- An administrator must run **Send Test Email** from `/admin/dashboard` (`POST /auth/admin/smtp-test`) to mark `verified: true` after real connection, TLS/AUTH, and submission checks pass.

