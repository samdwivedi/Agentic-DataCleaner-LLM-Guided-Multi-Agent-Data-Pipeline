# Large Dataset Architecture (Chunked Profiling, Exact Dedup & Two-Pass Cleaning)

**Modules:**
- [`backend/app/orchestration/large_dataset.py`](../../backend/app/orchestration/large_dataset.py)
- [`backend/app/persistence/storage.py`](../../backend/app/persistence/storage.py)
- [`backend/app/orchestration/pipeline.py`](../../backend/app/orchestration/pipeline.py)

---

## 1. Out-of-Core Streaming Lifecycle

Large datasets never pass through SQLite BLOBs (`original_csv` / `cleaned_csv` BLOB columns stay `b""` under `storage_mode="disk"`). Instead:

1. **Streaming Multipart Upload:** `POST /pipeline/upload` reads `UploadFile` in `1 MiB` chunks directly into staging storage under `data/uploads/_tmp/`, enforcing format size caps and per-user disk quotas incrementally during upload.
2. **Immutable Staging & Normalization:** Raw upload moves atomically into `data/uploads/<user_id>/<session_id>/original_raw.<ext>`. Non-CSV inputs (`.xlsx`, `.xls`, `.json`/`.ndjson`) stream to `original.csv` in UTF-8 comma format; comma UTF-8 CSVs copy directly without DataFrame parsing.
3. **Chunked Hybrid Profiling (`profile_csv_streaming`):**
   - Streams `original.csv` in `25,000`–`50,000` row chunks.
   - **Exact Global Computation:** Row counts, column counts, per-column missing counts, numeric `min`/`max`/`sum`/`zero`/`negative`/`positive`, Welford/Chan online parallel `mean`/`variance`/`std`, and **cross-chunk duplicate row detection** via an external disk-backed SQLite `WITHOUT ROWID` hash table (`_DiskRowDedupIndex`, deleted in `finally`).
   - **Deterministic Reservoir Sampling (`max_sample_rows=20,000`, seed `42`):** Computes medians, Q1/Q3/IQR, skewness, kurtosis, histograms, schema checks, and correlation diagnostics.
   - **Explicit Disclosure (`metrics_provenance`):** Every large-dataset profiler/diagnostic/quality payload declares `exact_metrics`, `estimated_metrics`, `sample_size`, `sampling_method`, and `limitations`—never disguising sampled estimates as full-dataset exact counts.
4. **Two-Pass Deterministic Cleaning Engine (`execute_cleaning_streaming`):**
   - **Pass 1 (`_precompute_global_action_params`):** Scans required columns only (`usecols`) across chunks to compute exact global mean, global mode, median, and outlier IQR bounds (`lower`, `upper`) so chunk boundaries never introduce chunk-local statistical drift.
   - **Pass 2:** Reads chunks sequentially, checks `cancel_event.is_set()` on each chunk, dispatches through `OPERATION_DISPATCH` (or `_DiskRowDedupIndex` for exact cross-chunk `remove_duplicates`), and streams transformed chunks into `cleaned.csv.<run>.tmp`.
   - **Transactional Safety Gate:** Verifies total row loss percentage against `SafetyThresholds.max_row_drop_percentage` before atomically calling `os.replace(tmp_output, output_csv)`. If validation fails or user cancels, the temp artifact is deleted and `original.csv` remains untouched.

---

## 2. Real-Time Job Progress & Cancellation

Under `MOCK_CELERY=true` local server execution, `analyze`, `strategy`, `validate-strategy`, `execute`, and `validate-quality` execute in tracked daemon worker threads reporting real state to `GET /pipeline/task/{task_id}`:

- `stage`: Explicit stage identifier (`data_profiling`, `statistical_analysis`, `strategy_generation`, `safety_validation`, `cleaning_pass1_global_stats`, `cleaning_execution`, `verification`, `completed`, `cancelled`, `failed`).
- `records_processed` & `total_records`: Actual scanned/processed counts emitted by chunk callbacks.
- `progress_pct`: Computed from `records_processed / total_records` when `total_records` is known (`null` otherwise—never fabricated).
- `POST /pipeline/task/{task_id}/cancel`: Owner-verified cancellation signal triggering safe cleanup.

