# Ingestion & Processing Performance Benchmarks

**Benchmark Script:** [`scripts/benchmark_ingestion.py`](../../scripts/benchmark_ingestion.py)  
**Test Conditions:** Executed sequentially against real synthetic datasets on the local development host.

---

## 1. Measured Hardware & Runtime Environment

| Metric | Measured Value |
|---|---|
| **OS** | `Windows-11-10.0.26300-SP0` |
| **Logical CPU Cores** | `8` |
| **Total Physical RAM** | `8,078.3 MB` |
| **Available RAM at Benchmark Start** | `919.6 MB` (`88.0%` memory load) |
| **Safe Per-Job Memory Budget** | `413.8 MB` |
| **Disk Free Space** | `128.52 GB` |

*Note: Process Working Set (`rss_before_mb` / `rss_after_mb`) via `psapi.GetProcessMemoryInfo` reported `0.0` on this Python/Windows build and is omitted below rather than estimated.*

---

## 2. Empirical Results

### CSV Pipeline (Ingestion + Streaming/Direct Profiling + Two-Pass Dedup/Median/Category Cleaning)

| Target Size | Actual Size | Rows | Rows After Clean | Selected Strategy | Ingest (s) | Profile (s) | Clean (s) | Total (s) | Throughput |
|---|---|---|---|---|---|---|---|---|---|
| 10 MB | `10.20 MB` | `300,000` | `299,998` | `memory_aware` | `0.35s` | `0.92s` | `2.98s` | `4.25s` | `2.40 MB/s` |
| 50 MB | `50.12 MB` | `1,450,000` | `1,449,920` | `memory_aware` | `0.69s` | `5.99s` | `14.18s` | `20.86s` | `2.40 MB/s` |
| 100 MB | `101.27 MB` | `2,900,000` | `2,899,717` | `chunked` | `0.74s` | `30.43s` | `42.79s` | `73.96s` | `1.37 MB/s` |
| 250 MB | `251.21 MB` | `7,150,000` | `7,148,591` | `chunked` | `2.42s` | `126.50s` | `139.15s` | `268.07s` | `0.94 MB/s` |
| 500 MB | `500.23 MB` | `14,100,000` | `14,095,513` | `streaming_partitioned` | `4.44s` | `273.38s` | `332.00s` | `609.81s` | `0.82 MB/s` |

### Excel (`.xlsx`) & Streaming NDJSON (`.json`) Ingestion

| Format | Actual Size | Rows | Selected Strategy | Ingest (s) | Throughput |
|---|---|---|---|---|---|
| `XLSX` | `1.63 MB` | `120,000` | `direct` | `8.69s` | `0.19 MB/s` |
| `JSON (NDJSON)` | `12.27 MB` | `250,000` | `memory_aware` | `1.84s` | `6.67 MB/s` |

---

### CSV Chunking + Quantisation Benchmark (`quantize_dataframe` + `QuantizedDistributionSketch` + 4 MiB `QuantizedBloomFilter`)

| Dataset | Rows | Rows After Clean | Ingest (s) | Profile (s) | Clean (s) | Total (s) | Chunk RAM Saved |
|---|---|---|---|---|---|---|---|
| `101.27 MB` | `2,900,000` | `2,899,717` | `0.81s` | `41.74s` | `47.12s` | `89.66s` | `77.4%` (`113.85 MB`) |
| `251.21 MB` | `7,150,000` | `7,148,591` | `3.06s` | `115.55s` | `118.33s` | `236.93s` | `77.4%` (`280.70 MB`) |

Notice at `251.21 MB` (`7.15M` rows), adding the 4 MiB Bloom prefilter, dtype downcasting, and O(1)-memory quantized distribution sketch reduced total end-to-end time from `268.07s` to `236.93s` while cutting working chunk DataFrame memory by `77.4%` (`280.70 MB` cumulative).

---

## 3. Observations & Tradeoffs

- **PyArrow & Streaming Canonicalization:** Even at `500.23 MB` (`14.1M` rows), CSV ingestion/validation/row-counting completed in `4.44s`, and full cross-chunk exact duplicate detection + online stats + two-pass cleaning succeeded reliably despite only `919.6 MB` free physical RAM.
- **SQLite External-Memory Dedup Overhead:** Exact cross-chunk duplicate indexing in SQLite (`INTEGER PRIMARY KEY` on vectorized 64-bit `hash_pandas_object` hashes) keeps peak RAM flat across 14M rows at the cost of linear SQLite probe/insert I/O (`~273s` profile / `~332s` clean at 500 MB).
- **1 GB CSV Ceiling:** Testing up to `500 MB` completed without memory exhaustion (`500.23 MB` succeeded cleanly); `1 GB` was not benchmarked on this host due to 18m runtime at 500 MB and `919.6 MB` free RAM, so `AGENTICDATA_MAX_CSV_MB` remains configurable (`1024 MB` default, hardware-gated by `inspect_hardware()`).

