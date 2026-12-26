<div align="center">

<img src="frontend/src/assets/branding/agenticdata-logo.svg" alt="AgenticData" width="240" />

<h3>Autonomous Data Intelligence, Statistical Profiling &amp; Deterministic Cleaning Platform</h3>

<p>
  An AI-assisted data quality platform combining statistical profiling, explainable LLM strategy reasoning, policy-gated validation, deterministic dataset transformations, tamper-evident audit trails, and production AI observability.
</p>

<p>
  <img src="https://img.shields.io/badge/Python-3.12%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.12+" />
  <img src="https://img.shields.io/badge/FastAPI-0.110%2B-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/Next.js-16.2-000000?style=flat-square&logo=nextdotjs&logoColor=white" alt="Next.js 16.2" />
  <img src="https://img.shields.io/badge/React-19.2-20232A?style=flat-square&logo=react&logoColor=61DAFB" alt="React 19.2" />
  <img src="https://img.shields.io/badge/Tailwind_CSS-v4-38BDF8?style=flat-square&logo=tailwindcss&logoColor=white" alt="Tailwind CSS v4" />
  <img src="https://img.shields.io/badge/Celery-5.4%2B-37814A?style=flat-square&logo=celery&logoColor=white" alt="Celery 5.4+" />
  <img src="https://img.shields.io/badge/Ollama-Local_LLM-6D28D9?style=flat-square" alt="Ollama Local LLM" />
</p>

<p>
  <a href="#website-preview">Product Preview</a> ·
  <a href="#system-architecture">Architecture</a> ·
  <a href="#installation-and-setup">Quick Start</a> ·
  <a href="#api-documentation">API Reference</a> ·
  <a href="#security-and-privacy">Security</a>
</p>

</div>

---

## Why AgenticData?

Handing raw datasets directly to an LLM or executing LLM-generated Python/SQL creates silent hallucination risks, schema corruption, arbitrary code execution, and irreversible data loss. **AgenticData V2.0** addresses this with an explicit architectural boundary:

1. **Metadata-Only LLM Prompts:** Deterministic agents compute null distributions, duplicate counts, schema constraints, and IQR/Z-score outliers locally. Raw dataset rows are never sent to external LLMs.
2. **Allowlisted Strategy Reasoning:** The LLM acts solely as an advisory Strategist, outputting structured JSON actions bound to a static Pandas `ActionRegistry` (`median_imputation`, `clamp_outliers`, `mask_pii`, etc.).
3. **Human-in-the-Loop Safety Gate:** `StrategyValidator` checks row-loss caps, column existence, and type compatibility, and lets operators simulate dry-run impact and approve or edit each action prior to execution.
4. **Deterministic Execution & Verification:** Pure Python/Pandas transformations execute against a transactional copy (with two-pass streaming support for large CSVs), leaving original uploads immutable and computing a before/after composite quality delta with rollback support.

---

<h2 id="website-preview">Website Preview</h2>

| Landing Overview | Workspace Dashboard |
| :---: | :---: |
| <img src="docs/assets/screenshots/landing-page.png" alt="AgenticData Landing Page" width="100%" /> | <img src="docs/assets/screenshots/dashboard.png" alt="AgenticData Workspace Dashboard" width="100%" /> |

---

## Table of Contents

- [Core Features](#core-features)
- [Application Screenshots](#application-screenshots)
- [System Architecture](#system-architecture)
- [Technology Stack](#technology-stack)
- [Project Structure](#project-structure)
- [Installation and Setup](#installation-and-setup)
- [Environment Variables](#environment-variables)
- [Usage Guide](#usage-guide)
- [API Documentation](#api-documentation)
- [Testing &amp; Benchmarking](#testing--benchmarking)
- [Security and Privacy](#security-and-privacy)
- [Roadmap](#roadmap)
- [Contributing](#contributing)
- [License](#license)
- [Contact and Support](#contact-and-support)

---

## Core Features

### Implemented Platform Capabilities

- **Hardware-Aware Data Ingestion:** Drag-and-drop upload supporting **CSV**, **XLSX**, **JSON** (records, nested objects, NDJSON), and **XML/HTML XLS** with magic-byte validation, ZIP-bomb/macro rejection for `.xlsx`, `charset_normalizer` encoding detection, Excel sheet selection, capacity classification (`/pipeline/classify`), and immutable per-user storage.
- **Automated Statistical Profiling:** Column data types, missing counts/percentages, cardinality, uniqueness, min/max/mean/median/std/skewness, missingness pattern co-occurrence heuristics (MCAR/MAR/MNAR indicators), exact deduplication, and Pearson correlations.
- **Multi-Method Anomaly Detection:** IQR fences, Z-score, and Robust MAD outlier analysis paired with per-record inspection before taking action—statistical extremes are flagged rather than assumed erroneous.
- **Explainable AI Recommendations:** Structured JSON cleaning plans via `OllamaProvider` (`StrategistAgent`) displaying statistical rationale, heuristic confidence indicators, parameter inspection, inline editing, and individual action toggles.
- **Pre-Execution Safety Validation & Dry Run:** `StrategyValidator` policy enforcement, row-drop thresholds, dry-run impact simulation (`/preview-strategy`), explicit human approval gate, and deterministic rollback (`/rollback`).
- **Before/After Verification & Exports:** 5-dimension composite quality scoring (*Completeness 25%*, *Uniqueness 15%*, *Schema Validity 20%*, *Anomaly Control 15%*, *Retention Completeness 25%*), Recharts comparisons, CSV/Excel formula-injection neutralization, and multi-format exports (**CSV**, **XLSX**, **JSON**, **Parquet**).
- **Chunking, Quantisation & Background Jobs:** Bounded-memory chunked profiling (`large_dataset.py`), Bloom-filtered SQLite cross-chunk deduplication, lossless dtype narrowing + categorical dictionary encoding + logarithmic distribution sketches (`quantization.py`), two-pass global-stats cleaning, Celery/local task polling, and job cancellation.
- **AI Evaluation & Production Observability:** 7-stage OpenTelemetry-compatible tracing (`PipelineTrace`, `PipelineSpan`), SHA-256 hash-chained `PipelineAuditRecord` ledger, structured JSONL logging with secret redaction, live OS/API/LLM metrics, configurable threshold alerts, and automated evaluation suites (`benchmarks/cleaning_eval_v1.json`) inside an Admin-only Console (`/admin/observability`).
- **Dataset-Aware Research Workspace:** Multi-mode assistant (`/research`) grounding local deterministic statistics and methodology synthesis on selected datasets without transmitting raw rows.
- **Authentication, RBAC & Transactional SMTP:** Email/password registration and login with Argon2id hashing, HttpOnly cookies, CSRF tokens, `user` and `admin` roles, admin user governance + SMTP diagnostics (`/admin/dashboard`), and `aiosmtplib` email verification and password reset flows.

### Partially Implemented / Conditional Features

| Capability | Current Scope &amp; Constraints |
| :--- | :--- |
| **Google OAuth 2.0 Sign-In** | Temporarily disabled across UI and API (`GET /auth/google/*` returns `410 Gone`); historical `oauth_identities` schema preserved for restoration. |
| **Legacy Binary `.xls` (BIFF)** | XML/HTML `.xls` imports work natively; binary OLE2 `.xls` workbooks require enabling optional `xlrd>=2.0.1` in [backend/requirements.txt](backend/requirements.txt). |
| **Large Dataset Exactness (`>= 100 MB`)** | Row counts, null rates, means, variances, and cross-chunk duplicates are exact; quantiles, IQR bounds, and histograms use a deterministic `20,000`-row reservoir sample and logarithmic sketches (disclosed in the UI). |
| **Task Queue Mode** | Supports distributed Redis + Celery workers for multi-worker scale or `MOCK_CELERY=true` eager in-memory background tasks for local Redis-free development. |
| **Quality Score Interpretation** | Measures structural dataset hygiene across 5 dimensions; real-world ground-truth accuracy is measured only in benchmark evaluation runs with labeled expectations. |

---

## Application Screenshots

All screenshots below were captured directly from the live running Next.js + FastAPI + Ollama application (`1440×900`) using synthetic data with zero personal credentials exposed.

<details open>
<summary><strong>1. Landing &amp; Authentication Experience</strong></summary>

#### Landing Page (`/`)
Hero positioning, supported ingestion formats, synthetic before/after audit preview, and workflow breakdown.
<img src="docs/assets/screenshots/landing-page.png" alt="Landing Page" width="900" />

#### Authentication (`/login`)
Split light/dark SaaS login portal with Argon2id verification, CSRF protection, and separate Admin Portal access (`/admin/login`).
<img src="docs/assets/screenshots/login.png" alt="Login Page" width="900" />

</details>

<details open>
<summary><strong>2. Workspace Dashboard &amp; Ingestion</strong></summary>

#### Workspace Dashboard (`/dashboard`)
Authenticated user workspace showing isolated dataset metrics, verification states, average quality score, and quick actions.
<img src="docs/assets/screenshots/dashboard.png" alt="Workspace Dashboard" width="900" />

#### Data Ingestion &amp; Capacity Check (`/pipeline` — Step 1)
Drag-and-drop multi-format ingestion with format limits, encoding detection, schema inference, and sample row preview.
<img src="docs/assets/screenshots/data-ingestion.png" alt="Data Ingestion" width="900" />

</details>

<details open>
<summary><strong>3. Statistical Profiling &amp; Anomaly Detection</strong></summary>

#### Data Profiling Dashboard (`/pipeline` — Step 2 Overview)
Exact scan provenance badge, row/cell/missing/duplicate counters, and inferred column data type distribution.
<img src="docs/assets/screenshots/data-profiling.png" alt="Data Profiling" width="900" />

#### Anomaly Detection (`/pipeline` — Step 2 Anomalies)
Multi-method outlier breakdown (IQR, Z-score, Robust MAD) highlighting flagged numerical columns while warning against blind outlier deletion.
<img src="docs/assets/screenshots/anomaly-detection.png" alt="Anomaly Detection" width="900" />

</details>

<details open>
<summary><strong>4. AI Recommendations, Execution &amp; Verification</strong></summary>

#### AI Cleaning Recommendations (`/pipeline` — Step 3)
Explainable LLM cleaning strategy (`qwen3:4b`) bound to `ActionRegistry` operations with editable parameters, row inspection, and explicit approval gate.
<img src="docs/assets/screenshots/ai-recommendations.png" alt="AI Recommendations" width="900" />

#### Deterministic Cleaning Execution (`/pipeline` — Step 4 Audit Log)
Step-by-step deterministic Pandas transformation results reporting rows affected, values modified, before/after null counts, and mean shift.
<img src="docs/assets/screenshots/cleaning-execution.png" alt="Cleaning Execution Log" width="900" />

#### Before/After Verification (`/pipeline` — Step 4 Overview)
Composite quality score delta, 5-dimension breakdown, interactive gauges/comparisons, multi-format exports, and transactional rollback.
<img src="docs/assets/screenshots/verification.png" alt="Verification and Audit" width="900" />

</details>

<details open>
<summary><strong>5. Configuration, Observability &amp; Research</strong></summary>

#### Settings &amp; Model Configuration (`/settings`)
Model provider configuration, execution safety thresholds, data privacy guardrails, quality rules, and configuration change history.
<img src="docs/assets/screenshots/settings.png" alt="Platform Settings" width="900" />

#### Admin AI Observability Console (`/admin/observability`)
Role-restricted SRE console surfacing live host CPU/RAM/disk/API latency telemetry, 7-stage traces, LLM invocation stats, benchmark evaluations, and operational alerts.
<img src="docs/assets/screenshots/observability.png" alt="Admin Observability Console" width="900" />

#### Dataset-Aware Research Assistant (`/research`)
Multi-mode research workspace separating deterministic Pandas statistics from model interpretation and verified internal/methodology sources.
<img src="docs/assets/screenshots/research-assistant.png" alt="Research Assistant" width="900" />

</details>

---

## System Architecture

```mermaid
flowchart LR
    U["User / Admin"] --> FE["Next.js 16 Frontend\n(React 19 · Tailwind v4 · Recharts)"]
    FE -->|"/api/* rewrite proxy"| API["FastAPI Gateway\n(Auth/RBAC · CSRF · SlowAPI · Size Guard)"]

    API -->|"Pre-check & Stream"| ING["Ingestion & Strategy Selector\n(Magic-Byte · Charset · RAM Budget · Chunking/Quantisation)"]
    ING -->|"Enqueue Job"| Q["Celery Worker\n(Redis or Eager Local Mode)"]
    API <-->|"Sessions, Auth & Telemetry"| DB[("SQLite / PostgreSQL\n+ Isolated Disk Store")]

    subgraph Deterministic_Profiling["Deterministic Analysis Layer"]
        Q --> PR["ProfilerAgent & SchemaValidator"]
        Q --> AN["AnomalyDetector (IQR · Z-Score · MAD)"]
    end

    subgraph LLM_Reasoning["Probabilistic Reasoning Layer (Metadata Only)"]
        PR & AN -->|"Statistical Summaries Only"| ST["StrategistAgent\n(OllamaProvider + Retries)"]
    end

    subgraph Policy_And_Execution["Safety Validation, Execution & Audit"]
        ST -->|"JSON Strategy Plan"| SV["StrategyValidator + Human Gate"]
        SV -->|"Approved Ops Only"| EX["ExecutorAgent / Two-Pass Streaming\n(Pure Pandas Ops · Immutable Source)"]
        EX --> QA["QualityAssessor + SHA-256 Audit Chain"]
    end

    QA -->|"Formula-Safe CSV · XLSX · JSON · Parquet"| API
    API --> OBS["OTel Spans · JSONL Logs · Threshold Alerts · Evals"]
```

---

## Technology Stack

| Layer | Technologies Verified in Repository |
| :--- | :--- |
| **Frontend** | Next.js `16.2.2`, React `19.2.4`, TypeScript `5`, Tailwind CSS `v4`, Lucide React, Framer Motion, React Markdown + Remark GFM |
| **Visualization** | Recharts `3.10.1` (`DatasetOverview`, `MissingnessHeatmap`, `ColumnProfileCharts`, `AnomalyChart`, `QualityScoreGauge`, `BeforeAfterComparison`, `DataHealthRadar`) |
| **Backend API** | Python `3.12+`, FastAPI `0.110+`, Uvicorn, Pydantic `v2.7+`, SlowAPI (rate limiting), Starlette middlewares |
| **Data Processing** | Pandas `2.1+`, NumPy `1.26+`, PyArrow `15.0+`, OpenPyXL `3.1+`, `charset-normalizer` |
| **AI / LLM & Tools** | Ollama local generation API (`qwen3:4b` / `llama3`), `httpx`, Tenacity retries, SymPy (`1.12+`), DuckDuckGo Search, BeautifulSoup4, FAISS / Sentence-Transformers |
| **Database & Queue** | SQLAlchemy `2.0+`, Alembic `1.13+`, SQLite (dev default) / PostgreSQL (`psycopg2-binary`), Celery `5.4+`, Redis `5.0+` |
| **Auth & Email** | `argon2-cffi` (Argon2id), `itsdangerous`, HttpOnly + SameSite cookies, CSRF tokens, `aiosmtplib` (STARTTLS / TLS + dev SMTP server) |
| **Infrastructure & CI** | Docker &amp; Docker Compose (`postgres:15-alpine`, `redis:7-alpine`), GitHub Actions (`ci.yml`, `security.yml`, `docker.yml`, `cd.yml`) |
| **Testing & Quality** | Pytest, Ruff, Mypy, ESLint `9`, TypeScript `tsc`, Trivy, Gitleaks, `pip-audit`, `npm audit` |

---

## Project Structure

```text
ai-research-agent/
├── backend/
│   ├── alembic/                    # Alembic database migrations
│   ├── app/
│   │   ├── agents/                 # profiler, schema_validator, anomaly_detector, strategist, strategy_validator, executor, validator
│   │   ├── api/routes/             # FastAPI routers (auth, datasets, research, settings, observability)
│   │   ├── auth/                   # Argon2id security, RBAC dependencies, aiosmtplib mailer, dev SMTP server, admin bootstrap
│   │   ├── config/                 # Structured JSONL logging + SlowAPI rate limiter
│   │   ├── evaluation/             # Ground-truth evaluation runner & regression checks
│   │   ├── llm/                    # BaseLLMProvider & OllamaProvider
│   │   ├── models/                 # Frozen Pydantic v2 contracts & validation models
│   │   ├── observability/          # OTel-compatible tracer, metrics, alerts, SHA-256 hash-chained audit ledger
│   │   ├── operations/             # Pure deterministic Pandas cleaning & PII redaction functions
│   │   ├── orchestration/          # Ingestion, magic-byte validation, quantisation, chunked engine, diagnostics, pipeline
│   │   ├── persistence/            # SQLAlchemy schema, database engine, repository, isolated disk storage
│   │   ├── celery_app.py           # Celery broker/backend config
│   │   ├── main.py                 # FastAPI entrypoint, security headers, size & observability middleware
│   │   └── tasks.py                # Async task definitions & progress telemetry
│   ├── Dockerfile
│   ├── pyproject.toml
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── app/                    # App Router pages (/, /login, /register, /admin/login, /dashboard, /pipeline, /research, /settings, /admin/dashboard, /admin/observability, /docs, /about, /privacy, /terms, /security)
│   │   ├── assets/branding/        # Original SVG logo suite, favicon & app icon
│   │   ├── components/             # Navbar, Footer, auth guards, branding components, charts, pipeline panels, UI primitives
│   │   ├── design-system/          # Color tokens, typography scale, optical icon sizes & domain icon registry
│   │   └── lib/                    # API client, AuthProvider context, synthetic demo catalog
│   ├── next.config.ts              # /api/* rewrite proxy to FastAPI
│   └── package.json
├── benchmarks/
│   └── cleaning_eval_v1.json       # Versioned ground-truth evaluation cases
├── docs/
│   ├── assets/screenshots/         # Product screenshots referenced in README.md
│   ├── authentication-smtp/        # Auth audit, SMTP setup, verification & security docs
│   ├── branding/                   # Logo concept, design system & icon rules
│   ├── data-ingestion/             # Format policies, large-scale chunking, quantisation & benchmarks
│   ├── observability/              # Evaluation metrics, OTel trace guide & alert runbooks
│   └── qa/                         # QA reports, risk registers & adversarial test script
├── infrastructure/
│   └── docker-compose.yml          # Full-stack Compose definition
├── scripts/                        # Ingestion benchmarks & local evaluation runner
├── tests/                          # Pytest unit, security, SMTP, large-scale, observability & E2E suites
├── .env.example
└── README.md
```

---

## Installation and Setup

### Prerequisites

- **Python 3.12+**
- **Node.js 20+** and `npm`
- **[Ollama](https://ollama.com/)** running locally with a pulled model (e.g., `ollama pull llama3` or `ollama pull qwen3:4b`)
- *(Optional)* **Docker &amp; Docker Compose** or **Redis** when running distributed Celery workers (`MOCK_CELERY=false`)

### Option A: Local Development (Windows PowerShell / macOS / Linux)

1. **Clone the repository and create a Python virtual environment:**
   ```bash
   git clone https://github.com/samdwivedi/Agentic-DataCleaner-LLM-Guided-Multi-Agent-Data-Pipeline.git
   cd Agentic-DataCleaner-LLM-Guided-Multi-Agent-Data-Pipeline

   python -m venv .venv
   # Windows PowerShell: .\.venv\Scripts\Activate.ps1
   # macOS / Linux:      source .venv/bin/activate
   pip install -r backend/requirements.txt
   ```

2. **Configure environment variables:**
   ```bash
   cp .env.example .env
   ```
   Set `AUTH_SECRET` to a random string, and configure `LLM_MODEL_NAME` (for example `qwen3:4b` or `llama3`) plus SMTP variables (or run the included local dev SMTP catcher below).

3. **Start supporting local services (Ollama &amp; optional Dev SMTP server):**
   ```powershell
   # Terminal 1: Start Ollama
   ollama serve

   # Terminal 2: Optional local SMTP catcher on port 1025 for email verification testing
   $env:PYTHONPATH="backend"; .venv\Scripts\python.exe -m app.auth.dev_smtp_server
   ```

4. **Provision an initial Administrator account (optional, via CLI — never hardcoded):**
   ```powershell
   $env:PYTHONPATH="backend"
   .venv\Scripts\python.exe -m app.auth.provision_admin --email admin@example.com --name "Platform Admin"
   ```

5. **Start the FastAPI backend (Terminal 3):**
   ```powershell
   # Windows PowerShell
   $env:PYTHONPATH="backend"; $env:MOCK_CELERY="true"
   .venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --port 8000
   ```
   ```bash
   # macOS / Linux
   PYTHONPATH=backend MOCK_CELERY=true uvicorn app.main:app --app-dir backend --port 8000
   ```

6. **Install frontend dependencies and start Next.js (Terminal 4):**
   ```bash
   cd frontend
   npm install
   npm run build
   npm run start
   ```
   Or use `npm run dev` during active UI development. Open `http://localhost:3000`.

### Option B: Docker Compose

Runs **Frontend**, **FastAPI Backend**, **Celery Worker**, **PostgreSQL 15**, and **Redis 7** from [`infrastructure/docker-compose.yml`](infrastructure/docker-compose.yml):

```bash
cd infrastructure
docker compose up --build
```

---

## Environment Variables

Template defaults are documented in [`.env.example`](.env.example). Never commit `.env` or real credentials to Git.

| Variable | Default / Example Placeholder | Purpose |
| :--- | :--- | :--- |
| `DATABASE_URL` | `sqlite:///./pipeline.db` | SQLAlchemy URI (`postgresql://user:password@host:5432/db` in production) |
| `REDIS_URL` | `redis://localhost:6379/0` | Celery broker and result backend URI |
| `MOCK_CELERY` | `false` | Set `true` for eager in-memory background execution without Redis |
| `LLM_PROVIDER_URL` | `http://localhost:11434/api/generate` | Ollama HTTP endpoint configured strictly server-side |
| `LLM_MODEL_NAME` | `llama3` (or `qwen3:4b`) | Local model identifier passed to `OllamaProvider` |
| `RESEARCH_LLM_TIMEOUT_SEC` | `20.0` | Timeout guard on research synthesis before deterministic fallback |
| `AUTH_SECRET` | `<64-byte-random-secret>` | Secret used for cryptographic token signing |
| `COOKIE_SECURE` | `false` (`true` under HTTPS) | Controls `Secure` flag on HttpOnly auth cookies |
| `APP_BASE_URL` | `http://localhost:3000` | Trusted base URL used in verification and reset links |
| `CORS_ORIGINS` | `http://localhost:3000` | Comma-separated allowed browser origins |
| `RATE_LIMIT_ENABLED` | `true` | Enable/disable SlowAPI rate limits |
| `DEFAULT_RATE_LIMIT` | `20/minute` | Default per-IP request budget |
| `BOOTSTRAP_ADMIN_EMAIL` / `PASSWORD` | *(unset)* | Optional one-time startup admin bootstrap credentials |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USE_TLS` | `587` / `true` | Outbound SMTP relay host, port, and STARTTLS configuration |
| `SMTP_USERNAME`, `SMTP_PASSWORD` | *(unset)* | SMTP relay credentials (never exposed to frontend) |
| `SMTP_FROM_EMAIL`, `SMTP_FROM_NAME` | `no-reply@agenticdata.local` / `AgenticData` | Verified sender identity for transactional mail |
| `AGENTICDATA_MAX_CSV_MB` | `1024` | Max CSV upload cap (MiB); companion limits exist for JSON (`250`), XLSX (`150`), XLS (`50`) |
| `AGENTICDATA_USER_QUOTA_MB` | `2048` | Per-user isolated disk storage quota |

---

## Usage Guide

1. **Register or Sign In:** Create an account at `/register` (verifies email via SMTP) or sign in at `/login` (Admins sign in via `/admin/login`).
2. **Upload a Dataset:** Open `/pipeline` and drag-and-drop a CSV, XLSX, XLS, or JSON file. Inspect the pre-upload hardware capacity classification before starting upload.
3. **Inspect Schema & Preview:** Review detected encoding, delimiter, column types, null counts, and first-25-row sample preview while the original file remains preserved immutably.
4. **Profile & Detect Anomalies:** Click **Run Profiling & Anomaly Analysis** to explore missingness heatmaps, distributions, schema checks, correlations, and IQR/Z-score/MAD outliers.
5. **Generate AI Cleaning Strategy:** Click **Generate Cleaning Strategy** to invoke the metadata-only LLM Strategist and receive allowlisted cleaning proposals with statistical rationale.
6. **Review, Edit & Simulate Impact:** Inspect affected rows, modify action parameters inline, toggle individual selections, and run **Simulate Impact** to preview expected row loss and schema changes.
7. **Approve & Execute:** Check **Explicit Human Approval** and click **Execute Approved Plan** to run deterministic transformations safely.
8. **Verify & Export Results:** Review the before/after Quality Score comparison, 5-dimension breakdown, and **Audit Log**, then export cleaned artifacts (`CSV`, `XLSX`, `JSON`, `Parquet`) or JSON/CSV audit reports—or **Rollback Execution** if needed.
9. **Research & Admin Telemetry:** Query local statistics in `/research` or monitor traces, structured logs, alerts, and automated evaluations as an Admin in `/admin/observability`.

---

## API Documentation

Interactive OpenAPI/Swagger documentation is served at `http://localhost:8000/docs` while FastAPI is running. Next.js proxies browser `/api/*` requests directly to `http://localhost:8000/*`.

| Domain | Endpoints |
| :--- | :--- |
| **Health** | `GET /health` |
| **Authentication &amp; Admin Governance** | `GET /auth/providers`, `POST /auth/register`, `POST /auth/verify-email`, `POST /auth/resend-verification`, `POST /auth/login`, `POST /auth/logout`, `GET /auth/me`, `POST /auth/forgot-password`, `POST /auth/reset-password`, `GET /auth/admin/overview`, `GET /auth/admin/users`, `POST /auth/admin/users/{user_id}/toggle-active`, `POST /auth/admin/users/{user_id}/role`, `POST /auth/admin/users/{user_id}/verify`, `GET /auth/admin/audit-logs`, `GET /auth/admin/smtp-status`, `POST /auth/admin/smtp-test` |
| **Data Pipeline** | `GET /pipeline/sessions`, `POST /pipeline/classify`, `POST /pipeline/upload`, `GET /pipeline/task/{task_id}`, `POST /pipeline/task/{task_id}/cancel`, `GET /pipeline/{session_id}`, `DELETE /pipeline/{session_id}`, `POST /pipeline/{session_id}/select-sheet`, `GET /pipeline/{session_id}/preview`, `GET /pipeline/{session_id}/diagnostics`, `POST /pipeline/{session_id}/analyze`, `POST /pipeline/{session_id}/strategy`, `POST /pipeline/{session_id}/preview-strategy`, `POST /pipeline/{session_id}/validate-strategy`, `POST /pipeline/{session_id}/execute`, `POST /pipeline/{session_id}/validate-quality`, `POST /pipeline/{session_id}/rollback`, `GET /pipeline/{session_id}/audit-report`, `GET /pipeline/{session_id}/download` |
| **Research** | `GET /research/sessions`, `GET /research/sessions/{chat_id}`, `GET /research/sessions/{chat_id}/export`, `POST /research/query` |
| **Settings** | `GET /settings`, `PUT /settings`, `POST /settings/reset`, `GET /settings/history`, `POST /settings/test-connection` |
| **Observability &amp; Evaluation** | `GET /observability/my-jobs/{session_id}/audit`, `GET /observability/admin/summary`, `GET /observability/admin/traces`, `GET /observability/admin/traces/{trace_id}`, `GET /observability/admin/evaluations`, `POST /observability/admin/evaluations/run`, `GET /observability/admin/audit-trail`, `GET /observability/admin/logs`, `POST /observability/admin/alerts/{alert_id}/acknowledge`, `PUT /observability/admin/alerts/thresholds` |

---

## Testing &amp; Benchmarking

The `tests/` directory contains automated Pytest suites covering profiling, anomaly detection, strategy formulation & validation, deterministic executor operations, quality scoring, RBAC & security, SMTP email workflows, large-scale chunked ingestion, observability & evaluation, extreme edge conditions, and async end-to-end pipelines (`test_profiler.py`, `test_anomaly.py`, `test_strategist.py`, `test_strategy_validator.py`, `test_executor.py`, `test_validator.py`, `test_quality.py`, `test_auth_rbac_security.py`, `test_smtp_email_workflows.py`, `test_ingestion_large_scale.py`, `test_evaluation_observability.py`, `test_extreme_conditions.py`, `test_v2_enterprise.py`, `test_e2e_pipeline.py`).

### Run Backend Tests

```powershell
# Windows PowerShell
$env:PYTHONPATH="backend"; $env:MOCK_CELERY="true"; $env:RATE_LIMIT_ENABLED="false"
.venv\Scripts\python.exe -m pytest tests/ -v
```

### Run Ground-Truth Evaluation &amp; Ingestion Benchmarks

```powershell
$env:PYTHONPATH="backend"
.venv\Scripts\python.exe scripts/run_evaluation.py --mode mock
.venv\Scripts\python.exe scripts/benchmark_ingestion.py
```

### Run Frontend Checks

```bash
cd frontend
npm run lint
npx tsc --noEmit
npm run build
```

Automated CI, security scanning (Trivy, Gitleaks, `pip-audit`, `npm audit`), and Docker GHCR builds are configured under [`.github/workflows/`](.github/workflows/).

---

## Security and Privacy

- **Authentication &amp; Session Hardening:** Argon2id password hashing (`argon2-cffi`), HttpOnly cookies with configurable `SameSite` and `COOKIE_SECURE`, CSRF protection, account verification gates, session revocation on password reset, and SlowAPI rate limits.
- **Role-Based Access Control &amp; Isolation:** Strict server-side `USER` vs `ADMIN` enforcement on every protected endpoint; dataset and research sessions enforce strict owner checks (`assert_session_owner`), isolated disk paths (`data/uploads/<user_id>/<session_id>/`), and non-exposure of raw dataset rows in Admin observability routes.
- **Upload &amp; Export Safety:** Magic-byte verification, ZIP decompression-bomb & VBA macro checks on `.xlsx`, strict path-traversal guards, immutable source files, and formula-injection neutralization on exported CSV/Excel cells.
- **Safe AI Boundary &amp; Secret Hygiene:** Zero `eval()`/`exec()` or LLM-generated code execution; server-only LLM and SMTP credential management; automated secret redaction (`password`, `token`, `secret`, `cookie`, `authorization`, `api_key`, `preview_rows`, `raw_rows`) in structured logs (`logs/agent.jsonl`).

*(No formal external compliance certification such as SOC 2 or HIPAA is claimed.)*

---

## Roadmap

### Completed

- [x] Core multi-agent pipeline (`ProfilerAgent`, `SchemaValidator`, `AnomalyDetector`, `StrategistAgent`, `StrategyValidator`, `ExecutorAgent`, `QualityAssessor`)
- [x] Complete Next.js 16 enterprise UI, custom Precision A-Delta branding, and standardized SVG icon system
- [x] Email/password auth, Argon2id sessions, RBAC, Admin portal, password recovery, and async `aiosmtplib` verification + diagnostics
- [x] Hardware-aware ingestion, chunked processing, quantisation sketches, Bloom-backed cross-chunk dedup, and two-pass streaming cleaning
- [x] OpenTelemetry-compatible tracing, SHA-256 hash-chained audit ledger, threshold alerting, evaluation benchmarks, and Admin Observability Console

### In Progress / Conditional

- [ ] Optional binary OLE2 `.xls` support (`xlrd`) enabled cleanly when required by deployment environments
- [ ] Re-enabling Google OAuth 2.0 sign-in once configured OAuth credentials are provisioned (`oauth_identities` schema preserved)

### Planned

- [ ] Distributed multi-worker Celery production deployment guides with external secret managers
- [ ] Additional pluggable cloud LLM adapters beyond local Ollama (`BaseLLMProvider` extensible)

---

## Contributing

Contributions are welcome:

1. Fork the repository and create a feature branch from `main`.
2. Preserve strict separation between LLM reasoning and deterministic Pandas execution.
3. Add or update automated tests in `tests/` (and pass `ruff check`, `mypy`, `pytest`, `eslint`, and `tsc --noEmit`).
4. Never commit `.env` files, credentials, or private datasets.
5. Open a pull request describing the motivation, architectural impact, and verification results.

---

## License

No `LICENSE` file has been added to this repository yet. Until a formal open-source or commercial license file is specified by the repository maintainer, all rights remain reserved by the author.

---

## Contact and Support

- **GitHub Repository:** [samdwivedi/Agentic-DataCleaner-LLM-Guided-Multi-Agent-Data-Pipeline](https://github.com/samdwivedi/Agentic-DataCleaner-LLM-Guided-Multi-Agent-Data-Pipeline)
- **Bug Reports &amp; Feature Requests:** Open an issue in [GitHub Issues](https://github.com/samdwivedi/Agentic-DataCleaner-LLM-Guided-Multi-Agent-Data-Pipeline/issues)
- **Technical Guides:** Browse architecture, authentication/SMTP, branding, ingestion, observability, and QA documentation in [`docs/`](docs/)
