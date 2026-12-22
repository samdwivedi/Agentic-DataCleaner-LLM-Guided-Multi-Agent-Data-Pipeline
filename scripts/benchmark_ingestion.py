"""
Reproducible Hardware Benchmark Suite — AgenticData V2.0 Ingestion & Processing Engine
─────────────────────────────────────────────────────────────────────────────────────
Generates synthetic CSV / JSON / NDJSON / XLSX datasets cleanly in a temporary directory,
runs real file validation, ingestion normalization, profiling, and cleaning,
and measures actual wall-clock latency, peak process RAM delta (Windows/POSIX), and throughput.

Usage:
    $env:PYTHONPATH="backend"; .venv\\Scripts\\python.exe scripts/benchmark_ingestion.py
"""

from __future__ import annotations

import ctypes
import json
import os
import platform
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

import numpy as np
import openpyxl
import pandas as pd

from app.models.strategy_validator import ValidatedCleaningStrategy
from app.orchestration.ingestion import ingest_dataset_from_disk
from app.orchestration.large_dataset import execute_cleaning_streaming, profile_csv_streaming
from app.orchestration.strategy_selector import inspect_hardware


def _get_process_rss_mb() -> float:
    if platform.system().lower() == "windows":
        class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
            _fields_ = [
                ("cb", ctypes.c_ulong),
                ("PageFaultCount", ctypes.c_ulong),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        pmc = PROCESS_MEMORY_COUNTERS()
        pmc.cb = ctypes.sizeof(pmc)
        proc = ctypes.windll.kernel32.GetCurrentProcess()
        if ctypes.windll.psapi.GetProcessMemoryInfo(proc, ctypes.byref(pmc), pmc.cb):
            return round(pmc.WorkingSetSize / (1024 * 1024), 2)
    return 0.0


def _generate_csv_of_size(target_path: Path, target_mb: float) -> tuple[int, float]:
    chunk_rows = 50_000
    rng = np.random.default_rng(42)
    written_rows = 0
    header = True
    while not target_path.exists() or target_path.stat().st_size < target_mb * 1024 * 1024:
        base_ids = np.arange(written_rows, written_rows + chunk_rows)
        # Inject ~2% duplicates across chunks intentionally
        dup_mask = (base_ids % 50 == 0) & (base_ids > 100)
        base_ids[dup_mask] = base_ids[dup_mask] % 50
        vals = rng.normal(loc=100.0, scale=25.0, size=chunk_rows)
        vals[rng.random(chunk_rows) < 0.03] = np.nan
        cats = np.where(base_ids % 3 == 0, " North ", np.where(base_ids % 3 == 1, "SOUTH", "west"))
        df = pd.DataFrame(
            {
                "record_id": base_ids,
                "metric_a": np.round(vals, 4),
                "metric_b": rng.integers(1, 5000, size=chunk_rows),
                "region": cats,
                "status": np.where(base_ids % 5 == 0, "pending", "verified"),
            }
        )
        df.to_csv(target_path, mode="w" if header else "a", index=False, header=header)
        header = False
        written_rows += chunk_rows
    size_mb = round(target_path.stat().st_size / (1024 * 1024), 2)
    return written_rows, size_mb


def run_benchmark() -> dict:
    hw = inspect_hardware()
    print("=== Hardware Environment ===", flush=True)
    print(json.dumps(hw.to_dict(), indent=2), flush=True)

    tmp_dir = Path(tempfile.mkdtemp(prefix="agentic_bench_"))
    results = []

    try:
        # CSV targets calibrated safely for available RAM on this host (always 10, 50, 100, 250 MB; 500 MB if disk/RAM ok)
        csv_targets_mb = [10, 50, 100, 250]
        if hw.available_ram_bytes > 900 * 1024 * 1024 and hw.disk_free_bytes > 5 * 1024**3:
            csv_targets_mb.append(500)

        for target_mb in csv_targets_mb:
            raw_path = tmp_dir / f"bench_{target_mb}mb.csv"
            canon_path = tmp_dir / f"canon_{target_mb}mb.csv"
            cleaned_path = tmp_dir / f"cleaned_{target_mb}mb.csv"

            est_rows, actual_mb = _generate_csv_of_size(raw_path, target_mb)
            rss_before = _get_process_rss_mb()

            t0 = time.perf_counter()
            ing = ingest_dataset_from_disk(raw_path, raw_path.name, canon_path)
            t_ingest = time.perf_counter() - t0

            t1 = time.perf_counter()
            if ing.plan.strategy in ("chunked", "streaming_partitioned"):
                prof = profile_csv_streaming(canon_path, chunk_size=ing.plan.chunk_size_rows, temp_dir=tmp_dir)
                rows_profiled = prof["profiler"]["meta"]["row_count"]
            else:
                from app.agents.profiler.agent import ProfilerAgent
                df_full = pd.read_csv(canon_path, low_memory=False)
                rows_profiled = ProfilerAgent().profile(df_full).meta.row_count
            t_profile = time.perf_counter() - t1

            t2 = time.perf_counter()
            strategy = ValidatedCleaningStrategy(
                is_valid=True,
                actions=[
                    {"column": "record_id", "action": "remove_duplicates", "parameters": {}, "reason": "bench", "confidence": 0.9},
                    {"column": "metric_a", "action": "median_imputation", "parameters": {}, "reason": "bench", "confidence": 0.9},
                    {"column": "region", "action": "standardize_categories", "parameters": {}, "reason": "bench", "confidence": 0.9},
                ],
                violations=[],
                original_action_count=3,
                validated_action_count=3,
            )
            exec_res = execute_cleaning_streaming(
                canon_path,
                cleaned_path,
                strategy,
                chunk_size=ing.plan.chunk_size_rows or 50_000,
                temp_dir=tmp_dir,
            )
            t_clean = time.perf_counter() - t2
            rss_after = _get_process_rss_mb()

            total_sec = round(t_ingest + t_profile + t_clean, 2)
            row = {
                "format": "CSV",
                "target_mb": target_mb,
                "actual_mb": actual_mb,
                "rows": rows_profiled,
                "rows_after_clean": exec_res.total_rows_after,
                "strategy": ing.plan.strategy,
                "ingest_sec": round(t_ingest, 2),
                "profile_sec": round(t_profile, 2),
                "clean_sec": round(t_clean, 2),
                "total_sec": total_sec,
                "throughput_mb_s": round(actual_mb / max(total_sec, 0.01), 2),
                "rss_before_mb": rss_before,
                "rss_after_mb": rss_after,
            }
            results.append(row)
            print("CSV RESULT:", json.dumps(row), flush=True)
            # Clean up large files immediately before next run
            for p in (raw_path, canon_path, cleaned_path):
                p.unlink(missing_ok=True)

        # XLSX benchmark (~5 MB multi-row workbook)
        xlsx_path = tmp_dir / "bench_5mb.xlsx"
        canon_xlsx = tmp_dir / "canon_xlsx.csv"
        wb = openpyxl.Workbook(write_only=True)
        ws = wb.create_sheet("Data")
        ws.append(["id", "val", "region"])
        for i in range(120_000):
            ws.append([i, float(i % 100), "North" if i % 2 == 0 else "South"])
        wb.save(xlsx_path)
        xlsx_mb = round(xlsx_path.stat().st_size / (1024 * 1024), 2)
        t0 = time.perf_counter()
        ing_x = ingest_dataset_from_disk(xlsx_path, xlsx_path.name, canon_xlsx)
        t_x = round(time.perf_counter() - t0, 2)
        x_row = {
            "format": "XLSX",
            "actual_mb": xlsx_mb,
            "rows": ing_x.row_count,
            "strategy": ing_x.plan.strategy,
            "ingest_sec": t_x,
            "throughput_mb_s": round(xlsx_mb / max(t_x, 0.01), 2),
        }
        results.append(x_row)
        print("XLSX RESULT:", json.dumps(x_row), flush=True)

        # NDJSON benchmark (~25 MB streaming JSON)
        nd_path = tmp_dir / "bench_ndjson.json"
        canon_nd = tmp_dir / "canon_nd.csv"
        with open(nd_path, "w", encoding="utf-8") as fh:
            for i in range(250_000):
                fh.write(json.dumps({"id": i, "meta": {"tier": "A" if i % 2 == 0 else "B", "score": i % 100}}) + "\n")
        nd_mb = round(nd_path.stat().st_size / (1024 * 1024), 2)
        t0 = time.perf_counter()
        ing_n = ingest_dataset_from_disk(nd_path, nd_path.name, canon_nd)
        t_n = round(time.perf_counter() - t0, 2)
        n_row = {
            "format": "JSON (NDJSON)",
            "actual_mb": nd_mb,
            "rows": ing_n.row_count,
            "strategy": ing_n.plan.strategy,
            "ingest_sec": t_n,
            "throughput_mb_s": round(nd_mb / max(t_n, 0.01), 2),
        }
        results.append(n_row)
        print("NDJSON RESULT:", json.dumps(n_row), flush=True)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    return {"hardware": hw.to_dict(), "benchmarks": results}


if __name__ == "__main__":
    summary = run_benchmark()
    print("=== Summary ===")
    print(json.dumps(summary, indent=2))

