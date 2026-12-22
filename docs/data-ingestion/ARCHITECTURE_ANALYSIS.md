# Architecture Analysis — Existing Data Ingestion & Processing Pipeline

**Audit Date:** 2026-12-22  
**Target Codebase:** AgenticData V2.0 (`backend/` FastAPI + `frontend/` Next.js 16)  
**Purpose:** Phase 1 codebase and hardware audit prior to implementing intelligent file validation, hardware-aware classification, chunked/streaming processing, and real-time job tracking.

---

## 1. Host Hardware & Dependency Baseline

Measured directly on the target Windows host during Phase 1 inspection:

| Metric | Measured Value |
|---|---|
| **OS** | `Windows-11-10.0.26300-SP0` |
| **CPU Logical Cores** | `8` |
| **Total System RAM** | `8,078 MiB` (~7.89 GiB) |
| **Available RAM (under live stack + Ollama)** | `1,138 MiB` (85% memory load) |
| **Workspace Disk Free** | `128.51 GiB` free / `361.33 GiB` total |
| **Installed Processing Libraries** | `pandas 3.0.6`, `numpy 2.5.3`, `pyarrow 25.0.1`, `openpyxl 3.1.5`, `charset_normalizer 3.5.2` |
| **Missing Optional Libraries** | `xlrd` (needed for legacy `.xls`), `duckdb`, `polars`, `psutil`, `ijson`, `python_magic` |

**Critical Hardware Implication:** Because total physical RAM is ~8 GiB and live local services (Ollama + FastAPI + Next.js) leave ~1.1–2.5 GiB free, naive full-DataFrame Pandas loading fails or thrashes swap long before reaching 500 MB–1 GB raw CSVs (Pandas objects typically expand CSV bytes by `2.5x–6x` in memory).

---

## 2. Current End-to-End Ingestion & Processing Architecture

### 2.1 Frontend (`frontend/`)
- **Upload component:** [`IngestionPanel.tsx`](../../frontend/src/components/pipeline/IngestionPanel.tsx) & [`pipeline/page.tsx`](../../frontend/src/app/pipeline/page.tsx).
- **Transport:** `XMLHttpRequest` `POST /api/pipeline/upload` (proxied by Next.js rewrite in `next.config.ts` to `http://localhost:8000/pipeline/upload`).
- **Hardcoded client limits:** `MAX_CLIENT_BYTES = 50 * 1024 * 1024` (50 MB); extension-only client check (`.csv`, `.xlsx`, `.xls`, `.json`).
- **Missing UI capabilities:**
  - No pre-upload classification card showing strategy, hardware compatibility, or encoding/JSON options.
  - Only `uploading` progress bar (0–100% XHR bytes); subsequent `analyze`, `strategy`, `execute`, and `validate-quality` steps have boolean spinners with zero stage/row/duration telemetry and no job cancellation UI.
  - No distinction between exact full-scan metrics and sampled/estimated metrics in `DiagnosticsPanel` / `IngestionPanel`.

### 2.2 Backend API (`backend/app/main.py`, `backend/app/api/routes/datasets.py`)
- **Middleware bottleneck:** `RequestSizeLimitMiddleware` rejects any HTTP body above `MAX_REQUEST_BODY_BYTES = 55 * 1024 * 1024` (55 MB) with `413` before the upload route can stream chunks to disk.
- **Full-memory upload buffer:** `POST /pipeline/upload` calls `contents = await file.read()`, loading the entire uploaded payload into Python RAM.
- **Synchronous analysis/execution under local mode:** `MOCK_CELERY=true` sets `task_always_eager=True` in `celery_app.py`. Only `POST /{session_id}/strategy` uses a background daemon thread (`_LOCAL_TASKS`); `analyze`, `validate-strategy`, `execute`, and `validate-quality` block the API worker synchronously.
- **Export formula injection risk:** `GET /{session_id}/download` streams `cleaned_csv`, `.xlsx`, `.json`, `.parquet` directly without neutralizing leading spreadsheet formula triggers (`=`, `+`, `-`, `@`, `\t`, `\r`).

### 2.3 Orchestration, Persistence & Cleaning (`backend/app/orchestration/`, `backend/app/persistence/`)
- **BLOB persistence (`models.py`, `repository.py`):** `PipelineSession` stores `original_csv`, `original_raw`, and `cleaned_csv` as SQLite `LargeBinary` BLOBs inside `pipeline.db`.
- **Duplicate parsing & memory amplification:** Every call to `analyze()`, `get_deep_diagnostics()`, `get_preview()`, `preview_strategy()`, `validate_strategy()`, `execute_strategy()`, and `validate_quality()` loads `original_csv` bytes from SQLite and parses them from scratch into a full Pandas `DataFrame` via `pd.read_csv(io.BytesIO(csv_bytes))`.
- **Profiler deep copy:** `ProfilerAgent.profile(df)` takes an unconditional `df.copy(deep=True)`, doubling peak RAM during profiling.
- **Hardcoded ingestion bounds (`ingestion.py`):**
  - `MAX_UPLOAD_BYTES = 50 * 1024 * 1024`
  - `MAX_UPLOAD_ROWS = 500_000`
  - `MAX_UPLOAD_COLUMNS = 200`
- **Validation gaps (`ingestion.py`):**
  - Relies on filename extension + strict UTF-8-only decoding for CSV/JSON (rejecting valid Latin-1 / Windows-1252 / UTF-16 CSVs instead of detecting encoding via `charset_normalizer`).
  - No delimiter auto-detection (`pd.read_csv` assumes `,` unless handled; fails on `;`, `\t`, `|`).
  - No decompression-bomb check on `.xlsx` ZIP containers before calling `openpyxl`.
  - No binary/executable magic-byte signature guard (`MZ`, `\x7fELF`, `%PDF`, ZIP non-xlsx).
  - No `xlrd` installed for `.xls` workbooks.
  - No configurable JSON normalization limit or array-of-objects streaming/depth reporting.
- **Cleaning gaps (`operations.py`, `executor/agent.py`):**
  - All cleaning operations assume an in-memory DataFrame (`df.copy()`); no chunked/two-pass execution for global median, global duplicates across chunk boundaries, or global IQR bounds on large files.

---

## 3. Target Redesign Summary

1. **Streaming Disk-Backed Storage + Backwards-Compatible BLOB Support:** Stream multipart uploads in 1 MiB chunks directly to per-user isolated storage (`data/uploads/<user_id>/<session_id>/`) with SHA-256 checksum, per-user disk quota enforcement, and TTL temp cleanup, while keeping legacy SQLite BLOB read compatibility intact.
2. **Defense-in-Depth Format & Security Validator (`file_validation.py`):** Magic-byte executable/binary rejection, `.xlsx` Zip-bomb ratio/uncompressed-size inspection (`read_only=True`, no macro execution), `.xls` parser (`xlrd` + safe sheet bounds), `charset_normalizer` encoding detection + CSV delimiter sniffing, and JSON structure detection/flattening controls.
3. **Hardware-Aware Processing Intelligence (`strategy_selector.py`):** Live RAM/CPU/disk probe selects `Direct Processing` (< 10 MB / ample RAM), `Memory-Aware Arrow Processing` (10–100 MB using PyArrow zero-copy types & compressed Parquet working artifact), `Chunked Incremental Processing` (100–500 MB via CSV chunking + SQLite external-memory exact deduplication + P²/exact 2-pass global stats), or `Streaming / Partitioned Processing` (> 500 MB up to host-safe disk budget, rejecting cleanly if free RAM or disk quota is exceeded).
4. **Two-Pass Large-Dataset Cleaning Engine:** Global statistics computed in Pass 1 (or external-memory hash index for duplicates), deterministic chunk-by-chunk transformations written cleanly in Pass 2 without overwriting `original_raw` or `original_csv`.
5. **Real Stage-by-Stage Job Progress & Export Safety:** Unified background job tracker across `analyze`, `strategy`, `validate`, `execute`, and `validate_quality` with stage names, processed row/byte counts, cancellation flags, and CSV/XLSX formula-injection sanitization on export.

