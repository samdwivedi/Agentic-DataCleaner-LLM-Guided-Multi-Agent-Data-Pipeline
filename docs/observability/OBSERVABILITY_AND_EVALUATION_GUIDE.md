# AI Evaluation & Production Observability Guide

**System:** AgenticData V2.0  
**Related Inspection Report:** [REPOSITORY_INSPECTION.md](./REPOSITORY_INSPECTION.md)

---

## 1. Architecture Overview

```mermaid
flowchart LR
    REQ["HTTP API Request"] --> MW["ObservabilityMiddleware (X-Request-ID, W3C trace_id, API Metrics)"]
    MW --> PIPE["7-Stage Pipeline Orchestrator"]
    PIPE --> TRACE["PipelineTrace & PipelineSpan (OTel-compatible SQL)"]
    PIPE --> AUDIT["PipelineAuditRecord (SHA-256 Hash Chain)"]
    PIPE --> LOG["Structured JSONL Logger (logs/agent.jsonl)"]
    PIPE --> LLM["OllamaProvider -> LlmInvocationLog (Tokens, Latency, Retries)"]
    EVAL["Evaluation Framework (benchmarks/cleaning_eval_v1.json)"] --> ERUN["EvaluationRun + Regression Diff"]
    TRACE --> SNAP["Observability Snapshot"]
    LLM --> SNAP
    ERUN --> SNAP
    SNAP --> ALERTS["Threshold Alert Engine -> AlertIncident"]
    SNAP --> UI["Admin Observability Console (/admin/observability)"]
```

---

## 2. Automated Evaluation Framework ([`framework.py`](../../backend/app/evaluation/framework.py))

### Benchmark Dataset ([`cleaning_eval_v1.json`](../../benchmarks/cleaning_eval_v1.json))
Versioned (`"1.0.0"`) synthetic suite containing `5` curated ground-truth cases covering numeric skewed/mean missingness, duplicates, inconsistent string formatting, PII detection, deprecated null columns, conservative financial records, and a clean reference case for false-positive rate calibration.

### Formulas & Metrics
- **Profiling Detection:** Comparing detected `(issue_kind, column)` signals (`missing`, `outlier`, `pii`, `duplicate`) against ground truth:
  - $\text{Precision} = \frac{TP}{TP + FP}$, $\text{Recall} = \frac{TP}{TP + FN}$, $\text{F1} = \frac{2 \cdot P \cdot R}{P + R}$, $\text{FPR} = \frac{FP}{FP + TN}$
- **LLM Recommendation Evaluation:** Evaluates JSON compliance, unsupported `ActionRegistry` usage, hallucinated column rate, `StrategyValidator` unsafe violation rate, expected `(column, acceptable_actions)` F1, and 2-run Jaccard **Consistency Score**.
- **Output Quality Score:** Composite weighted score (`25%` missingness, `15%` uniqueness, `20%` schema conformance, `15%` IQR outlier prevalence, `25%` completeness). Quality score reflects internal structural hygiene rather than external real-world accuracy unless verified against labeled ground truth.
- **Regression Detection:** Automatically compares each run against the latest prior run under the same `provider_mode`, flagging regressions when Profiling F1 drops `> 0.03`, LLM F1 drops `> 0.05`, Transform Pass drops `> 0.05`, or Hallucination rate increases `> 0.02`.

### Running Locally
```powershell
$env:PYTHONPATH="backend"
.venv\Scripts\python.exe scripts/run_evaluation.py --mode mock   # Fast deterministic baseline
.venv\Scripts\python.exe scripts/run_evaluation.py --mode live   # Live Ollama model evaluation
```

---

## 3. Structured Logging Conventions ([`logging.py`](../../backend/app/config/logging.py))

Rotating JSON Lines written to `logs/agent.jsonl` (`5 MB x 3` backups) alongside `logs/agent.log` and stderr:
- Standard fields: `timestamp` (UTC ISO-8601), `severity`, `service` (`agenticdata-api`), `environment`, `request_id`, `job_id`, `trace_id`, `span_id`, `event_name`, `status`, `error_category`, `message`.
- Redaction: `redact_sensitive()` strips keys matching `password`, `token`, `secret`, `cookie`, `authorization`, `api_key`, `credential`, `preview_rows`, `raw_rows`.

---

## 4. Distributed Tracing & Tamper-Evident Audits

- **7 Tracked Pipeline Stages ([`tracer.py`](../../backend/app/observability/tracer.py)):** `file_ingestion`, `data_profiling`, `llm_reasoning`, `policy_validation`, `transformation_execution`, `output_verification`, `report_generation`.
- **Tamper-Evident Ledger ([`audit.py`](../../backend/app/observability/audit.py)):** Every `PipelineAuditRecord` hashes canonical metadata + `prev_hash` with SHA-256. Any post-hoc modification breaks continuity detectable by `verify_audit_chain()`.
- **Access Control:** Ordinary users access only their own jobs (`GET /observability/my-jobs/{session_id}/audit`); all `/observability/admin/*` endpoints and `/admin/observability` enforce `ADMIN` role (`403 Forbidden` for `USER`).

---

## 5. Alerting Configuration ([`alerts.py`](../../backend/app/observability/alerts.py))

Configurable via Admin UI (`Alerts & Audit` -> Save Alert Thresholds) or `PUT /observability/admin/alerts/thresholds`:

| Alert Key | Default Threshold | Trigger Condition |
|---|---|---|
| `api_error_burst` | `max_api_error_rate_pct = 10.0` | `>= 3` 5xx responses and error rate exceeds limit |
| `high_job_failure_rate` | `max_job_failure_rate_pct = 25.0` | `>= 3` traced jobs and failure rate exceeds limit |
| `abnormal_latency` | `max_stage_latency_ms = 60000.0` | Peak stage duration exceeds threshold |
| `llm_provider_failure` | `max_llm_error_rate_pct = 30.0` | `>= 2` LLM invocations and error/timeout rate exceeds limit |
| `resource_pressure` | `max_memory_load_pct = 92.0`, `min_disk_free_gb = 5.0` | RAM load above ceiling or free disk below floor |
| `evaluation_regression` | `min_eval_f1 = 0.75` | Latest `EvaluationRun` regressed or `profiling_f1 < threshold` |
| `verification_failure` | `0` allowed in 24h | Any post-cleaning validation marked unsuccessful |

---

## 6. Runbook — Investigating a Failed Cleaning Job

1. Open **`/admin/observability`** -> **Job Traces** (filter `Status = Error`) and click the failed `trace_id` to inspect the failing stage in the span waterfall modal.
2. Check **`error_category`** and **`error_message`** on the failed span (e.g., `llm_provider_error`, `timeout`, `validation_error`, `user_cancelled`).
3. Copy the **`trace_id`** into **Failures & Logs** (`logs/agent.jsonl` filtered by `ERROR`) or **Alerts & Audit** (`PipelineAuditRecord` chain) to correlate HTTP `X-Request-ID`, LLM invocation attempts (`LlmInvocationLog`), and pre-failure stage outputs—without inspecting private user row contents.

