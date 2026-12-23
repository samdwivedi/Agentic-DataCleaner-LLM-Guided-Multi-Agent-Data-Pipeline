# Phase 1 Repository Inspection Report — AI Evaluation & Production Observability

**Inspection Date:** 2026-12-23  
**Inspector Role:** Principal AI Engineer / LLM Evaluation Engineer / SRE / Observability Architect  
**Codebase:** AgenticData V2.0 (`backend/` FastAPI + SQLAlchemy + Pandas/PyArrow + Ollama; `frontend/` Next.js 16 + React + TypeScript)

---

## 1. Existing Architecture

- **Backend API ([main.py](../../backend/app/main.py)):** FastAPI `2.0.0` exposing four modular routers (`auth`, `datasets`, `settings`, `research`) plus `/health`, `SlowAPI` rate limiting, `SecurityHeadersMiddleware`, and `RequestSizeLimitMiddleware`.
- **Pipeline Orchestration ([pipeline.py](../../backend/app/orchestration/pipeline.py)):** Seven-stage workflow combining deterministic Python engines with local LLM reasoning:
  1. Ingestion & Validation ([file_validation.py](../../backend/app/orchestration/file_validation.py), [ingestion.py](../../backend/app/orchestration/ingestion.py))
  2. Statistical Profiling, Schema Inference & Anomaly Detection ([profiler](../../backend/app/agents/profiler/agent.py), [schema_validator](../../backend/app/agents/schema_validator/agent.py), [anomaly_detector](../../backend/app/agents/anomaly_detector/agent.py), [large_dataset.py](../../backend/app/orchestration/large_dataset.py))
  3. LLM Strategy Reasoning ([strategist](../../backend/app/agents/strategist/agent.py), [prompts.py](../../backend/app/agents/strategist/prompts.py) `PROMPT_VERSION = "1.0.2"`, [providers.py](../../backend/app/llm/providers.py) `OllamaProvider`)
  4. Policy & Safety Validation ([strategy_validator](../../backend/app/agents/strategy_validator/agent.py))
  5. Deterministic Transformation Execution ([executor](../../backend/app/agents/executor/agent.py), [operations.py](../../backend/app/operations/operations.py))
  6. Post-Cleaning Quality Verification ([validator](../../backend/app/agents/validator/agent.py), composite weights 25/15/20/15/25)
  7. Verification, Audit & Export Reports ([datasets.py](../../backend/app/api/routes/datasets.py))
- **Persistence ([models.py](../../backend/app/persistence/models.py), [database.py](../../backend/app/persistence/database.py)):** SQLite (`pipeline.db`, configurable via `DATABASE_URL`) storing `PipelineSession`, `UserAccount`, `AuthSession`, `AuditEvent`, `EmailDeliveryLog`, `PlatformSettings`, `SettingsHistory`, `ResearchSession`, and `ResearchMessage`, alongside disk-staged datasets (`data/uploads/`).
- **RBAC & Admin UI:** HttpOnly session cookies + CSRF validation (`require_verified_user`, `require_admin_user`) and `/admin/dashboard` ([admin/dashboard/page.tsx](../../frontend/src/app/admin/dashboard/page.tsx)).

---

## 2. Current Evaluation Capabilities

- **Existing deterministic tests:** 13 pytest files (`tests/`), covering unit agent contracts (`test_profiler.py`, `test_anomaly.py`, `test_validator.py`, `test_strategy_validator.py`, `test_executor.py`), mocked LLM strategist schema checks (`test_strategist.py`), enterprise API flows (`test_v2_enterprise.py`), large-scale ingestion (`test_ingestion_large_scale.py`), and E2E happy/failure paths (`test_e2e_pipeline.py`).
- **Missing evaluation capabilities:**
  - **No versioned ground-truth evaluation benchmark dataset** with expected issue labels, expected recommendations, and expected cleaned outcomes.
  - **No quantitative profiling precision/recall/F1 or false-positive rate calculation** across missingness, duplicates, schema violations, outliers, and PII.
  - **No LLM strategy recommendation benchmark scorer** measuring JSON compliance, hallucinated columns, unsafe suggestions, context sensitivity (e.g., clinical/financial conservative behavior), and multi-run consistency.
  - **No persisted regression comparison store** correlating evaluation scores against `PROMPT_VERSION`, model name, validator rules, or engine version.

---

## 3. Current Observability Capabilities

- **Logging ([logging.py](../../backend/app/config/logging.py)):** Plain text rotating log file (`logs/agent.log`) + colorized stderr console formatter. No JSON structured logs, no correlation IDs (`request_id`, `trace_id`, `job_id`), and no event/error-category taxonomy.
- **Security Audit Events ([models.py](../../backend/app/persistence/models.py)):** `AuditEvent` table tracks authentication, role/active toggles, SMTP tests, and cross-user denial (`CROSS_USER_ACCESS_DENIED`), plus session-level `execution_result` JSON in `PipelineSession`.
- **Available Dependencies Already Installed:** `opentelemetry-api 1.45.0`, `SQLAlchemy 2.1.1`, `httpx 0.28.1`, `pydantic 2.13.5`, `pandas 3.0.6`.
- **Job Progress (in-memory only):** `_LOCAL_TASKS` dictionary in `datasets.py` tracks transient local background job stage and duration in process memory (lost on restart; no durable trace/span persistence).

---

## 4. Missing Instrumentation

1. **No request correlation or OpenTelemetry trace propagation:** Incoming API calls and multi-stage pipeline runs lack `request_id`, W3C `trace_id`, `span_id`, and durable stage-level span waterfall records.
2. **Discarded LLM Telemetry:** `OllamaProvider.generate_strategy()` and `_try_local_ollama()` extract only the text `response`, discarding `prompt_eval_count`, `eval_count`, token latencies, retry counts, structured-output parse failures, and error categories.
3. **No durable System/API/Quality time-series metrics:** No API request latency percentiles, HTTP 4xx/5xx error rate tracking, upload success/failure metrics, recommendation acceptance vs rejection rate tracking, or CPU % measurement.
4. **No tamper-evident hash chain on audit trails** covering the full pipeline lifecycle (`JOB_CREATED`, `DATASET_VERSION`, `PROFILING`, `RECOMMENDATIONS`, `APPROVAL`, `EXECUTION`, `VERIFICATION`, `ROLLBACK`).
5. **No Admin AI Observability Dashboard or Automated Alerting Engine** for API error spikes, job failure rates, abnormal stage latency, LLM provider outages, resource exhaustion, verification failures, or evaluation regressions.

---

## 5. Integration Risks

- **Privacy & Secret Exposure Risk:** Logging raw request bodies, LLM user prompts containing value samples, auth cookies/CSRF headers, or filesystem paths could leak sensitive data. Logs, spans, and observability endpoints MUST strip credentials and restrict dataset values (metadata & column names only; never row samples for other users in Admin views).
- **Non-Breaking Persistence Upgrade:** Existing `pipeline.db` relies on runtime `Base.metadata.create_all()` + `ensure_schema_columns()`. All new trace, span, LLM telemetry, alert, evaluation, and hash-chained audit tables/columns must migrate safely without dropping existing user or session rows.
- **Zero External Infrastructure Bloat:** No Prometheus/Jaeger/OTLP daemon runs in the local Windows stack, so OpenTelemetry-compatible tracing and metrics must persist locally inside SQLite + rotating `logs/agent.jsonl` while using standard `opentelemetry.trace` context/W3C IDs so external OTLP exporters can attach cleanly later.

---

## 6. Recommended Implementation Architecture

1. **`backend/app/observability/`:**
   - `context.py` + `logging.py` upgrade: `contextvars` correlation (`request_id`, `trace_id`, `span_id`, `job_id`, `event_name`), safe sanitization filter, dual stderr + structured JSON Lines (`logs/agent.jsonl`).
   - `tracer.py`: OpenTelemetry-API-compatible tracer + durable SQL `PipelineTrace` & `PipelineSpan` lifecycle recording across all 7 pipeline stages (`file_ingestion`, `data_profiling`, `llm_reasoning`, `policy_validation`, `transformation_execution`, `output_verification`, `report_generation`).
   - `metrics.py`: Real system telemetry (Windows `GetSystemTimes` / `/proc/stat` CPU %, `inspect_hardware()` RAM & Disk), HTTP request/latency/error tracker, durable `LlmInvocationLog`, upload/job counters, and data-quality recommendation acceptance metrics.
   - `audit.py`: Hash-chained (`prev_hash` + SHA-256 `entry_hash`) immutable `PipelineAuditRecord` chain covering job creation through rollback, verifying chain integrity via `/observability/admin/audit-verify`.
   - `alerts.py`: Configurable threshold evaluator (`AlertRuleConfig` + `AlertIncident` with deduplication/acknowledge workflow) triggering on API errors, job failures, latency, LLM failures, CPU/RAM/disk pressure, evaluation regressions, and verification failures.
2. **`backend/app/evaluation/` + `benchmarks/cleaning_eval_v1.json`:**
   - Versioned synthetic ground-truth suite (`cleaning_eval_v1.json`) + `EvaluationRunner` scoring Profiling (P/R/F1/FPR), LLM Strategy (JSON validity, registry compliance, hallucination rate, unsafe suggestions, consistency), Transformation (affected-row/delta integrity, rollback, source immutability), Output Quality (explicitly separating heuristic score from ground-truth fidelity), and Regression diffing persisted in `EvaluationRun`.
3. **`backend/app/api/routes/observability.py` + `frontend/src/app/admin/observability/page.tsx`:**
   - Strictly `require_admin_user`-protected endpoints (`/observability/admin/*`) feeding an 8-panel Admin AI Observability console (`System Health`, `Pipeline Metrics`, `LLM Performance`, `Evaluation & Regressions`, `Job Traces`, `Failure Analysis`, `Quality Trends`, `Alerts & Thresholds`) with date-range filters (`24h`, `7d`, `30d`, `all`), job trace waterfall drill-down, zero hardcoded metrics, and zero private dataset row leakage.

