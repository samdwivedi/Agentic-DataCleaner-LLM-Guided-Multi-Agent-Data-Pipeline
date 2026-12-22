# Hardware-Aware Processing Strategy Selection

**Module:** [`backend/app/orchestration/strategy_selector.py`](../../backend/app/orchestration/strategy_selector.py)  
**Pre-Upload Endpoint:** `POST /pipeline/classify`

---

## 1. Live Resource Measurement (`inspect_hardware`)

Rather than relying purely on fixed upload thresholds, AgenticData measures live host constraints prior to accepting or processing a dataset:

- **Windows:** Calls `kernel32.GlobalMemoryStatusEx` via `ctypes` for exact physical RAM total, available RAM, and memory load percentage.
- **Linux/Container fallback:** Parses `/proc/meminfo` (`MemTotal`, `MemAvailable`) and `os.cpu_count()`.
- **Disk Check:** Calls `shutil.disk_usage()` on the dataset storage volume and enforces at least `3.5x` the uploaded file size in free disk space (minimum `50 MB`).
- **Safe Per-Job Memory Budget:** Computed conservatively as:
  `safe_memory_budget_bytes = max(64 MiB, min(0.45 * available_ram, 0.25 * total_ram))`

---

## 2. Memory Amplification Modeling

Different formats expand differently when parsed into in-memory objects:

| Format | Conservative Multiplier | Underlying Reason |
|---|---|---|
| `csv` | `3.2x` | String object columns and Python/Pandas index structures |
| `json` | `4.5x` | Parsed AST dictionaries + nested flattening expansion |
| `xls` | `4.0x` | Binary worksheet cell buffer |
| `xlsx` | `8.0x` | Deflated ZIP XML expands dramatically into XML DOM/shared strings |

---

## 3. Size Classification & Strategy Matrix

| Category | Raw Size Range | Default Strategy | Override Condition | Execution Behavior |
|---|---|---|---|---|
| **Small** | `< 10 MB` | `direct` | Moves to `memory_aware`/`chunked` if `est_mem > safe_budget` | Standard in-memory DataFrame, 100% exact profiling & cleaning |
| **Medium** | `10 – 100 MB` | `memory_aware` | Moves to `chunked` if `est_mem > safe_budget` | PyArrow C++ CSV parser (`pyarrow.csv`) + full exact stats |
| **Large** | `100 – 500 MB` | `chunked` | — | Chunked CSV profiling (`25k–50k` rows/chunk), SQLite exact dedup, Two-Pass cleaning |
| **Very Large** | `> 500 MB – Format Max` | `streaming_partitioned` | Rejected if disk `< 3.5x` size or quota exceeded | Bounded-RAM streaming chunks + reservoir sampling disclosed in report |
| **Beyond Capacity** | Exceeds format cap, RAM workbook limit, disk headroom, or user quota | `rejected` | — | Blocked before full ingestion with exact diagnostic reason |

