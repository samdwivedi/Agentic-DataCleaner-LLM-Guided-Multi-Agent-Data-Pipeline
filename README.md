# AgenticData Studio

> **Autonomous Data Cleaning & AI Research Platform — "LLMs recommend; deterministic systems execute."**

![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB.svg?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.110%2B-009688.svg?logo=fastapi&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-16.2-000000.svg?logo=nextdotjs&logoColor=white)
![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-v4-38BDF8.svg?logo=tailwindcss&logoColor=white)
![Celery](https://img.shields.io/badge/Celery-5.4%2B-37814A.svg?logo=celery&logoColor=white)
![Ollama](https://img.shields.io/badge/LLM-Ollama-111827.svg)

**AgenticData Studio** is a production-oriented, multi-agent data quality and research SaaS platform that separates **probabilistic LLM reasoning** from **deterministic data engineering**.

Handing raw datasets directly to an LLM or executing LLM-generated Python/SQL introduces severe risks: silent data hallucination, schema drift, arbitrary code execution, and irreversible data loss. AgenticData eliminates those failure modes by enforcing a strict architectural boundary:

1. **Raw data never leaves deterministic code or enters an LLM prompt.** Deterministic agents extract statistical profiles, schema violations, and IQR/Z-score anomaly metadata.
2. **The LLM acts solely as a constrained Strategist.** It receives statistical metadata and outputs a strictly typed Pydantic `CleaningStrategy` drawn from an explicit `ActionRegistry` allowlist.
3. **Every plan passes deterministic guardrails before execution.** The `StrategyValidator` enforces configurable safety limits, and the `ExecutorAgent` runs pure, parameterized Pandas transformations on a working copy—followed by an automated before/after `QualityAssessor` audit.

---

## Table of Contents

- [System Architecture](#system-architecture)
- [Platform Capabilities](#platform-capabilities)
- [Multi-Agent Pipeline & Action Registry](#multi-agent-pipeline--action-registry)
- [Security & Production Guardrails](#security--production-guardrails)
- [API Reference](#api-reference)
- [Quick Start](#quick-start)
- [Configuration](#configuration)
- [Project Structure](#project-structure)
- [Testing & CI/CD](#testing--cicd)

---

## System Architecture

```mermaid
flowchart LR
    UI["Next.js 16 SaaS Studio\n(/pipeline · /research · /datasets)"] -->|"/api/* proxy"| API["FastAPI API Gateway\n(SlowAPI · Size & Header Guards)"]
    API -->|"Enqueue Task"| Queue["Celery Worker\n(Redis or In-Memory Eager Mode)"]
    API <-->|"Session & BLOB State"| DB[("PostgreSQL / SQLite")]

    subgraph Deterministic_Analysis["1. Deterministic Analysis"]
        Queue --> P["ProfilerAgent"]
        Queue --> SV["SchemaValidator"]
        Queue --> AD["AnomalyDetector"]
    end

    subgraph Probabilistic_Strategy["2. Probabilistic Strategy"]
        P & SV & AD -->|"Metadata Reports Only"| LLM["StrategistAgent\n(Ollama + Tenacity Retries)"]
    end

    subgraph Deterministic_Execution["3. Guarded Execution & Audit"]
        LLM -->|"CleaningStrategy JSON"| V["StrategyValidator"]
        V -->|"Approved"| EX["ExecutorAgent\n(Pure Pandas Ops)"]
        EX --> QA["QualityAssessor\n(Before/After Delta)"]
    end

    QA -->|"CSV · Parquet · XLSX · JSON"| API
```

### Why Separate Reasoning from Execution?

| Responsibility | Deterministic Engine | LLM Strategist |
| :--- | :---: | :---: |
| Statistical profiling & PII detection | ✅ | ❌ |
| Schema inference & violation checks | ✅ | ❌ |
| IQR / Z-score outlier computation | ✅ | ❌ |
| Domain-aware strategy reasoning | ❌ | ✅ |
| Safety threshold enforcement | ✅ | ❌ |
| DataFrame transformations (`pandas`) | ✅ | ❌ |
| Before/after quality scoring | ✅ | ❌ |

---

## Platform Capabilities

* **Interactive Data Cleaning Studio (`/pipeline`):** End-to-end 4-stage workflow (Ingestion → Profiling → LLM Strategy → Cleaned & Audit) with 1-click sample datasets for offline evaluation and 7 Recharts diagnostic visualizations (`DatasetOverview`, `MissingnessHeatmap`, `ColumnProfileCharts`, `AnomalyChart`, `QualityScoreGauge`, `BeforeAfterComparison`, `DataHealthRadar`).
* **AI Research Workspace (`/research`):** Multi-turn research assistant with tool badges, confidence scoring, and structured source citations.
* **Dataset Catalog & Settings (`/datasets`, `/settings`, `/login`):** Workspace view for dataset quality gains, configurable safety thresholds, and authentication flows.
* **Async Task Orchestration:** Long-running profiling, LLM inference, execution, and quality assessment run asynchronously via Celery (`app/tasks.py`) with task polling (`GET /pipeline/task/{task_id}`) and `MOCK_CELERY=true` support for Redis-free local development.
* **Multi-Format Export:** Download deterministically cleaned datasets in **CSV**, **Apache Parquet**, **Excel (`.xlsx`)**, or **JSON** (`orient="records"`).

---

## Multi-Agent Pipeline & Action Registry

| Agent | Role | Input | Output |
| :--- | :--- | :--- | :--- |
| **`ProfilerAgent`** | Computes column dtypes, null rates, distributions, duplicates, and PII flags | `pd.DataFrame` | `ProfilerReport` |
| **`SchemaValidator`** | Infers baseline schema rules (`nullable`, `expected_dtype`) and flags violations | `pd.DataFrame`, `ValidationSchema` | `SchemaReport` |
| **`AnomalyDetector`** | Detects numeric outliers using IQR bounds and Z-score / robust MAD | `pd.DataFrame` | `AnomalyReport` |
| **`StrategistAgent`** | Calls the LLM provider with statistical reports to propose a JSON plan | Evidence reports | `CleaningStrategy` |
| **`StrategyValidator`** | Validates columns, type compatibility, duplicates, and max drop thresholds | `CleaningStrategy` | `ValidatedCleaningStrategy` |
| **`ExecutorAgent`** | Executes allowlisted Pandas operations on a copy with per-step audit logs | `pd.DataFrame`, Validated plan | Clean DataFrame, `ExecutionResult` |
| **`QualityAssessor`** | Scores dataset health before and after cleaning; flags regressions | Original & cleaned DataFrames | `QualityReport` |

### Supported Deterministic Operations (`ActionRegistry`)

The `ExecutorAgent` dispatches strictly against `OPERATION_DISPATCH` in [`backend/app/operations/operations.py`](backend/app/operations/operations.py):

| Category | Actions |
| :--- | :--- |
| **Imputation** | `median_imputation`, `mean_imputation`, `mode_imputation`, `constant_imputation` |
| **Outlier Handling** | `clamp_outliers`, `cap_outliers`, `drop_outliers` |
| **Row / Column Pruning** | `drop_rows`, `drop_column`, `remove_duplicates` |
| **Normalization & Types** | `standardize_categories`, `convert_datatype` |
| **Privacy & Control** | `mask_pii` (email / phone / SSN redaction), `none` |

---

## Security & Production Guardrails

* **Zero Code Execution:** No `eval()`, `exec()`, or LLM-generated Python/SQL. Only parameterized functions registered in `ActionRegistry` can run.
* **SSRF Mitigation:** LLM endpoints are configured strictly server-side via `LLM_PROVIDER_URL`—never accepted from request query parameters or payloads.
* **Upload & Memory Bounds:** Enforces a `55 MB` request body limit (`RequestSizeLimitMiddleware`), `50 MB` CSV limit, `500,000` max rows, `200` max columns, `.csv` extension/MIME checks, and strict UTF-8 decoding.
* **Rate Limiting & HTTP Hardening:** `SlowAPI` rate limiting (`20/minute` default, `120/minute` on task polling, `/health` exempt), restricted CORS origins (`CORS_ORIGINS`), and security response headers (`CSP`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `Permissions-Policy`).
* **Immutable Original Data:** Raw CSV bytes are preserved in `PipelineSession.original_csv`; all cleaning executes on an isolated copy.

---

## API Reference

Interactive OpenAPI documentation is available at `http://localhost:8000/docs` when the backend is running.

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/health` | Service health check (`{"status": "healthy"}`) |
| `POST` | `/pipeline/upload` | Validate UTF-8 CSV upload and initialize a UUID session |
| `POST` | `/pipeline/{session_id}/analyze` | Enqueue `ProfilerAgent`, `SchemaValidator`, and `AnomalyDetector` (`task_id`) |
| `POST` | `/pipeline/{session_id}/strategy` | Enqueue `StrategistAgent` LLM planning (`task_id`) |
| `POST` | `/pipeline/{session_id}/validate-strategy` | Enqueue `StrategyValidator` safety verification (`task_id`) |
| `POST` | `/pipeline/{session_id}/execute` | Enqueue deterministic `ExecutorAgent` run (`task_id`) |
| `POST` | `/pipeline/{session_id}/validate-quality` | Enqueue `QualityAssessor` before/after comparison (`task_id`) |
| `GET` | `/pipeline/task/{task_id}` | Poll Celery task state (`PENDING`, `SUCCESS`, `FAILURE`) and payload |
| `GET` | `/pipeline/{session_id}/download?format=csv` | Download cleaned dataset (`csv`, `parquet`, `xlsx`, `json`) |

---

## Quick Start

### Prerequisites
* **Python 3.12+**
* **Node.js 20+** and `npm`
* **[Ollama](https://ollama.com/)** running locally with `llama3` pulled (`ollama pull llama3`)
* *(Optional)* **Docker & Docker Compose** or **Redis** for distributed Celery execution

### Option A: Local Development (No Redis Required)

Uses `MOCK_CELERY=true` so Celery executes eagerly in-memory with SQLite persistence.

**1. Clone & install backend dependencies:**
```bash
git clone https://github.com/samdwivedi/Agentic-DataCleaner-LLM-Guided-Multi-Agent-Data-Pipeline.git
cd Agentic-DataCleaner-LLM-Guided-Multi-Agent-Data-Pipeline

python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# macOS / Linux:      source .venv/bin/activate
pip install -r backend/requirements.txt
```

**2. Pull the local LLM model (if not already running):**
```bash
ollama pull llama3
```

**3. Start the FastAPI backend:**
```powershell
# Windows PowerShell
cd backend
$env:MOCK_CELERY="true"
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --reload-dir app --port 8000
```
```bash
# macOS / Linux
cd backend
MOCK_CELERY=true uvicorn app.main:app --reload --reload-dir app --port 8000
```

**4. Start the Next.js frontend (new terminal):**
```bash
cd frontend
npm install
npm run dev
```

Open **`http://localhost:3000`** in your browser (`next.config.ts` proxies `/api/*` to `http://localhost:8000/*`).

### Option B: Docker Compose (Full Stack)

Runs **Frontend**, **FastAPI Backend**, **Celery Worker**, **PostgreSQL 15**, and **Redis 7**:

```bash
cd infrastructure
docker compose up --build
```

---

## Configuration

See [`.env.example`](.env.example) for template defaults. Key runtime environment variables:

| Variable | Default | Description |
| :--- | :--- | :--- |
| `DATABASE_URL` | `sqlite:///./pipeline.db` | SQLAlchemy database URI (`postgresql://...` in production) |
| `REDIS_URL` | `redis://localhost:6379/0` | Celery broker and result backend URL |
| `MOCK_CELERY` | `false` | Set `true` to run Celery tasks eagerly without Redis |
| `LLM_PROVIDER_URL` | `http://localhost:11434/api/generate` | Ollama generation endpoint |
| `LLM_MODEL_NAME` | `llama3` | Model name passed to `OllamaProvider` |
| `CORS_ORIGINS` | `http://localhost:3000` | Comma-separated allowed CORS origins |
| `RATE_LIMIT_ENABLED` | `true` | Enable/disable SlowAPI rate limiting |
| `DEFAULT_RATE_LIMIT` | `20/minute` | Default per-IP request limit |
| `APP_BASE_URL` | `http://localhost:3000` | Trusted base URL used in verification and password reset links |
| `SMTP_HOST` | *(unset)* | SMTP relay hostname (e.g., `smtp.sendgrid.net`, `127.0.0.1` for local dev) |
| `SMTP_PORT` | `587` | SMTP port (`587` STARTTLS, `465` implicit TLS, `1025` local dev) |
| `SMTP_USERNAME` | *(unset)* | SMTP authentication username |
| `SMTP_PASSWORD` | *(unset)* | SMTP authentication password / app password |
| `SMTP_FROM_EMAIL` | `no-reply@agenticdata.local` | Verified sender email address |
| `SMTP_FROM_NAME` | `AgenticData` | Display sender name |
| `SMTP_USE_TLS` | `true` | Enable STARTTLS negotiation |
| `SMTP_TIMEOUT` | `15` | SMTP connection/submission timeout (seconds) |

> **Authentication Status:** Google Sign-In is temporarily unavailable. Email and password authentication are currently supported. See [`docs/authentication-smtp/`](docs/authentication-smtp/IMPLEMENTATION_SUMMARY.md) for SMTP setup and OAuth restoration notes.

---

## Project Structure

```text
ai-research-agent/
├── backend/
│   ├── alembic/                  # Database schema migrations
│   ├── app/
│   │   ├── agents/               # profiler, schema_validator, anomaly_detector, strategist, strategy_validator, executor, validator
│   │   ├── api/routes/           # FastAPI endpoints (/pipeline/*)
│   │   ├── config/               # Logging and SlowAPI rate limiter
│   │   ├── llm/                  # BaseLLMProvider & OllamaProvider (Tenacity retries)
│   │   ├── models/               # Frozen Pydantic v2 contracts
│   │   ├── operations/           # Pure Pandas cleaning & PII redaction ops
│   │   ├── orchestration/        # PipelineOrchestrator & CSV safety guards
│   │   ├── persistence/          # SQLAlchemy models & SessionRepository
│   │   ├── celery_app.py         # Celery broker/backend configuration
│   │   ├── main.py               # FastAPI app, security headers, size & rate middleware
│   │   └── tasks.py              # Async Celery task definitions
│   ├── pyproject.toml            # Ruff configuration
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── app/                  # App Router pages (/, /pipeline, /research, /datasets, /settings, /login)
│   │   ├── components/           # UI components & 7 Recharts visualization modules
│   │   └── lib/                  # API client & auth context
│   ├── next.config.ts            # /api/* proxy rewrite to FastAPI
│   └── package.json
├── tests/                        # Unit, extreme-condition, and async E2E pipeline tests
├── infrastructure/
│   └── docker-compose.yml        # Full-stack containers (Next.js, FastAPI, Celery, Postgres, Redis)
├── .github/workflows/            # CI, Security (Trivy/Gitleaks/audits), Docker GHCR, CD pipelines
└── .env.example
```

---

## Testing & CI/CD

### Running Tests & Checks Locally

**Backend test suite (unit, adversarial, extreme conditions, and async E2E pipeline):**
```powershell
# Windows PowerShell
$env:PYTHONPATH="backend"; $env:MOCK_CELERY="true"; $env:RATE_LIMIT_ENABLED="false"
.venv\Scripts\python.exe -m pytest tests/ -v
```

**Frontend lint, type-check, and production build:**
```bash
cd frontend
npm run lint
npx tsc --noEmit
npm run build
```

### Automated Workflows (`.github/workflows/`)

* **[`ci.yml`](.github/workflows/ci.yml):** Runs frontend `eslint`, `tsc --noEmit`, and `next build`, plus backend `ruff check`, `ruff format --check`, `mypy`, and `pytest --cov=app`.
* **[`security.yml`](.github/workflows/security.yml):** Runs Trivy vulnerability scans, Gitleaks secret detection, `pip-audit`, and `npm audit`.
* **[`docker.yml`](.github/workflows/docker.yml):** Validates multi-stage Docker builds and publishes SHA-tagged images to `ghcr.io`.
* **[`cd.yml`](.github/workflows/cd.yml):** Deployment workflow.
