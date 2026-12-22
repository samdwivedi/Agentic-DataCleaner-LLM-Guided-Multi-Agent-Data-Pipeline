# Data Ingestion & Processing Security Assessment

**Scope:** [`file_validation.py`](../../backend/app/orchestration/file_validation.py), [`storage.py`](../../backend/app/persistence/storage.py), [`datasets.py`](../../backend/app/api/routes/datasets.py), [`main.py`](../../backend/app/main.py)

---

## Implemented Safeguards

| Control | Implementation | Verification |
|---|---|---|
| **Original File Immutability** | Uploaded raw payload stored in `original_raw.<ext>` and never overwritten; cleaned data written separately to `cleaned.csv` or `cleaned_csv`. | Automated test & rollback verification |
| **Executable & Polyglot Rejection** | Magic-byte inspection blocks `MZ` (EXE/DLL), `\x7fELF`, Mach-O, `%PDF-`, shebang scripts, RAR/7z/GZIP disguised with `.csv`/`.json`/`.xlsx` extensions. | Covered in `test_ingestion_large_scale.py` |
| **Decompression Bomb Defense** | Inspects `.xlsx` ZIP central directory total uncompressed size (`<= 1,024 MB`) and single-entry ratio (`<= 100:1` above `5 MB`) before `openpyxl` opens XML streams. | Covered in `test_ingestion_large_scale.py` |
| **Macro & Active Content Blocking** | Blocks `.xlsm` extension and any `.xlsx` archive containing `xl/vbaProject.bin`; uses `data_only=True` and never executes Excel formulas or macros. | Covered in `test_ingestion_large_scale.py` |
| **Spreadsheet Formula-Injection Neutralization** | `sanitize_formula_cell` / `sanitize_dataframe_for_export` / `iter_sanitized_csv_chunks` prefix string cells beginning with `=`, `+`, `-`, `@`, `\t`, `\r` with `'` on CSV & XLSX download while preserving pure negative numeric literals (e.g., `-15.5`). | Covered in `test_ingestion_large_scale.py` |
| **Path Traversal Prevention** | `resolve_safe_path()` validates `candidate.relative_to(UPLOAD_STORAGE_ROOT)`; filenames sanitized via `sanitize_filename()`; session IDs strictly UUID-validated; internal disk paths never returned in API responses. | Covered in `test_ingestion_large_scale.py` |
| **Per-User Isolation & IDOR Protection** | Files segmented under `data/uploads/<user_id>/<session_id>/`; `assert_session_owner` enforced on all session routes; task ownership (`owner_id`) enforced on `GET /pipeline/task/{task_id}` and `POST /pipeline/task/{task_id}/cancel`. | Covered in `test_ingestion_large_scale.py` |
| **Per-User Storage Quotas** | `enforce_user_quota()` blocks uploads projected to exceed `AGENTICDATA_USER_QUOTA_MB` (default `2,048 MB`). | Covered in `test_ingestion_large_scale.py` |
| **Temporary Artifact Cleanup** | Abandoned `_tmp/` uploads older than `AGENTICDATA_TEMP_TTL_HOURS` (`24h`) purged on startup via `cleanup_expired_temp_files()`; SQLite dedup indexes and partial `.tmp` cleaning outputs removed in `finally` blocks. | Covered in `test_ingestion_large_scale.py` |
| **Safe Error Handling** | `_safe_error_detail()` returns structured validation messages without Python tracebacks, credentials, or server paths. | Enforced across `datasets.py` |

