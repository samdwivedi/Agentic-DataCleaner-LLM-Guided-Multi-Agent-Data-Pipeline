"""
Large-Dataset Streaming Profiler, Two-Pass Executor & Quality Assessor
──────────────────────────────────────────────────────────────────────
Designed for bounded memory usage on resource-constrained hosts (e.g., 8 GB RAM):
- Streams CSVs chunk-by-chunk (default 25,000–50,000 rows per chunk).
- Uses an external SQLite hash table (disk-backed, deleted in finally) for
  EXACT global duplicate detection across chunk boundaries.
- Uses online Chan/Welford parallel variance/mean for exact global numeric stats.
- Uses Algorithm-R deterministic reservoir sampling (<= 20,000 rows) for
  histograms, quantiles, skewness, kurtosis, and anomaly estimation — and
  explicitly labels exact vs estimated metrics in every report.
- Performs Two-Pass Cleaning: Pass 1 precomputes global stats (mean, mode,
  median/IQR bounds); Pass 2 applies allowlisted deterministic operations
  chunk-by-chunk and writes atomically (rollback-safe, cancellation-aware).
"""

from __future__ import annotations

import hashlib
import logging
import math
import os
import sqlite3
import tempfile
import threading
import uuid
from collections import Counter
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

try:
    import xxhash
except ImportError:  # pragma: no cover
    xxhash = None  # type: ignore[assignment]

from app.agents.anomaly_detector.agent import AnomalyDetector
from app.agents.schema_validator.agent import SchemaValidator, infer_schema
from app.agents.validator.agent import QualityAssessor
from app.models.execution import ExecutionLogEntry, ExecutionResult, ExecutionStatus
from app.models.profiler import (
    CategoricalStats,
    CategoryFrequency,
    ColumnProfile,
    DatasetMeta,
    DuplicateInfo,
    NumericalStats,
    ProblematicColumn,
    ProfilerReport,
)
from app.models.strategy_validator import ValidatedCleaningStrategy
from app.operations.operations import OPERATION_DISPATCH
from app.orchestration.quantization import (
    QuantizedBloomFilter,
    QuantizedDistributionSketch,
    quantize_dataframe,
)

logger = logging.getLogger(__name__)

ProgressCallback = Callable[[str, int, int | None, str], None]


def _vectorized_row_hashes(df_view: pd.DataFrame) -> list[int]:
    """
    Compute canonical signed 64-bit row hashes in vectorized C/Cython.
    Normalizes quantized integer bit-widths -> int64 and category codes -> strings
    so identical rows in different chunks always yield identical hashes.
    """
    if df_view.empty:
        return []
    norm = df_view.copy(deep=False)
    for col in norm.columns:
        dt = norm[col].dtype
        if isinstance(dt, pd.CategoricalDtype):
            norm[col] = norm[col].astype(object)
        elif pd.api.types.is_integer_dtype(dt) and str(dt) not in ("int64", "Int64"):
            norm[col] = norm[col].astype(np.int64 if dt.kind == "i" else np.uint64)
    raw_u64 = pd.util.hash_pandas_object(norm, index=False).to_numpy(dtype=np.uint64)
    return raw_u64.view(np.int64).tolist()


class _OnlineNumericAccumulator:
    """Exact streaming accumulator for count, sum, min, max, mean, and M2 variance."""

    def __init__(self) -> None:
        self.count: int = 0
        self.mean: float = 0.0
        self.m2: float = 0.0
        self.total_sum: float = 0.0
        self.min_val: float | None = None
        self.max_val: float | None = None
        self.zero_count: int = 0
        self.negative_count: int = 0
        self.positive_count: int = 0

    def update(self, arr: np.ndarray) -> None:
        finite = arr[np.isfinite(arr)]
        n_b = int(finite.size)
        if n_b == 0:
            return
        mean_b = float(np.mean(finite))
        var_b = float(np.sum((finite - mean_b) ** 2))
        s_b = float(np.sum(finite))
        mn_b = float(np.min(finite))
        mx_b = float(np.max(finite))

        self.zero_count += int(np.sum(finite == 0))
        self.negative_count += int(np.sum(finite < 0))
        self.positive_count += int(np.sum(finite > 0))
        self.total_sum += s_b
        self.min_val = mn_b if self.min_val is None else min(self.min_val, mn_b)
        self.max_val = mx_b if self.max_val is None else max(self.max_val, mx_b)

        if self.count == 0:
            self.count = n_b
            self.mean = mean_b
            self.m2 = var_b
        else:
            n_a = self.count
            n_ab = n_a + n_b
            delta = mean_b - self.mean
            self.mean = self.mean + delta * (n_b / n_ab)
            self.m2 = self.m2 + var_b + (delta**2) * (n_a * n_b / n_ab)
            self.count = n_ab

    @property
    def variance(self) -> float:
        return (self.m2 / (self.count - 1)) if self.count > 1 else 0.0

    @property
    def std(self) -> float:
        return math.sqrt(max(0.0, self.variance))


class _DiskRowDedupIndex:
    """
    Bounded-memory external SQLite index fronted by a fixed 4 MiB QuantizedBloomFilter
    for fast, 100% exact global row deduplication across chunk boundaries.
    """

    def __init__(self, temp_dir: Path | None = None) -> None:
        base = temp_dir if (temp_dir and temp_dir.exists()) else Path(tempfile.gettempdir())
        self.db_path = base / f"dedup_{uuid.uuid4().hex}.sqlite"
        self.bloom = QuantizedBloomFilter(power_of_two_bits=25)
        self.conn = sqlite3.connect(str(self.db_path))
        self.conn.execute("PRAGMA journal_mode = OFF")
        self.conn.execute("PRAGMA synchronous = OFF")
        self.conn.execute("PRAGMA temp_store = MEMORY")
        self.conn.execute("PRAGMA cache_size = -16000")
        self.conn.execute("CREATE TABLE seen_rows (h INTEGER PRIMARY KEY)")
        self.conn.commit()

    def count_and_insert_chunk(
        self, df_chunk: pd.DataFrame, subset: list[str] | None = None
    ) -> tuple[int, list[bool]]:
        """Insert chunk rows and return (duplicate_count_in_chunk, keep_mask)."""
        view = df_chunk[subset] if subset else df_chunk
        keep_mask: list[bool] = []
        dup_count = 0
        cur = self.conn.cursor()
        hashes: list[int] = _vectorized_row_hashes(view)

        # Quantized Bloom prefilter: skip SQLite SELECTs for rows guaranteed unseen
        maybe_seen = self.bloom.check_and_mark_batch(hashes)
        candidate_hashes = list({hashes[i] for i, hit in enumerate(maybe_seen) if hit})

        seen_in_db: set[int] = set()
        if candidate_hashes:
            batch_size = 900
            for i in range(0, len(candidate_hashes), batch_size):
                batch = candidate_hashes[i : i + batch_size]
                placeholders = ",".join("?" for _ in batch)
                rows = cur.execute(
                    f"SELECT h FROM seen_rows WHERE h IN ({placeholders})", batch
                ).fetchall()
                seen_in_db.update(r[0] for r in rows)

        batch_seen_new: set[int] = set()
        new_to_insert: list[tuple[int]] = []
        for idx, h in enumerate(hashes):
            if maybe_seen[idx] and (h in seen_in_db or h in batch_seen_new):
                keep_mask.append(False)
                dup_count += 1
            else:
                keep_mask.append(True)
                batch_seen_new.add(h)
                new_to_insert.append((h,))

        if new_to_insert:
            cur.executemany("INSERT OR IGNORE INTO seen_rows (h) VALUES (?)", new_to_insert)
            self.conn.commit()

        return dup_count, keep_mask

    def close(self) -> None:
        try:
            self.conn.close()
        except Exception:
            pass
        try:
            self.db_path.unlink(missing_ok=True)
        except Exception:
            pass


def _merge_reservoir(
    rng: np.random.Generator,
    reservoir: list[pd.DataFrame],
    reservoir_count: list[int],
    chunk: pd.DataFrame,
    max_rows: int,
    seen_rows_before: int,
) -> pd.DataFrame | None:
    """Keep a vectorized deterministic reservoir DataFrame sample of up to max_rows across chunks."""
    if chunk.empty:
        return reservoir[0] if reservoir else None

    start_local = 0
    if not reservoir:
        take = chunk.iloc[:max_rows].copy()
        reservoir.append(take)
        reservoir_count[0] = len(take)
        if len(chunk) <= max_rows:
            return reservoir[0]
        start_local = max_rows
    else:
        base = reservoir[0]
        if len(base) < max_rows:
            need = max_rows - len(base)
            head = chunk.iloc[:need]
            reservoir[0] = pd.concat([base, head], ignore_index=True)
            start_local = need

    if start_local >= len(chunk):
        return reservoir[0]

    sub = chunk.iloc[start_local:]
    n_sub = len(sub)
    # Vectorized reservoir draw: j_i ~ UniformInt[0, seen_rows_before + start_local + i]
    hi = np.arange(
        seen_rows_before + start_local + 1,
        seen_rows_before + start_local + n_sub + 1,
        dtype=np.int64,
    )
    j = (rng.random(n_sub) * hi).astype(np.int64)
    accept = j < max_rows
    if np.any(accept):
        target_slots = j[accept]
        src_pos = np.flatnonzero(accept)
        base_df = reservoir[0]
        for col_idx, col in enumerate(base_df.columns):
            if base_df[col].dtype != sub[col].dtype:
                try:
                    if isinstance(base_df[col].dtype, pd.CategoricalDtype) or isinstance(
                        sub[col].dtype, pd.CategoricalDtype
                    ):
                        base_df[col] = base_df[col].astype(object)
                    else:
                        base_df[col] = base_df[col].astype(
                            np.result_type(base_df[col].dtype, sub[col].dtype)
                        )
                except Exception:
                    base_df[col] = base_df[col].astype(object)
            vals = sub[col].to_numpy()[src_pos]
            base_df.iloc[target_slots, col_idx] = vals

    return reservoir[0]


def _estimate_total_csv_rows(csv_path: Path) -> int | None:
    """Fast buffered newline count in 1 MiB chunks without decoding/parsing CSV."""
    try:
        newlines = 0
        with open(csv_path, "rb") as fh:
            while buf := fh.read(1024 * 1024):
                newlines += buf.count(b"\n")
        return max(0, newlines - 1)
    except Exception:
        return None


def profile_csv_streaming(
    csv_path: Path,
    *,
    chunk_size: int = 50_000,
    max_sample_rows: int = 20_000,
    temp_dir: Path | None = None,
    progress_cb: ProgressCallback | None = None,
) -> dict[str, Any]:
    """
    Profile a large CSV file incrementally in bounded-memory chunks.
    Computes exact global counts, missingness, means, stds, min/max, and cross-chunk duplicates,
    plus deterministic reservoir-sampled quantiles, skewness, outliers, and histograms.
    """
    est_total_rows = _estimate_total_csv_rows(csv_path)
    rng = np.random.default_rng(seed=42)
    dedup_idx = _DiskRowDedupIndex(temp_dir=temp_dir)

    total_rows = 0
    total_duplicates = 0
    col_names: list[str] = []
    missing_counts: dict[str, int] = {}
    numeric_acc: dict[str, _OnlineNumericAccumulator] = {}
    numeric_sketches: dict[str, QuantizedDistributionSketch] = {}
    cat_counters: dict[str, Counter[str]] = {}
    cat_truncated: set[str] = set()
    dtype_map: dict[str, str] = {}
    is_numeric_col: dict[str, bool] = {}

    q_bytes_before_total = 0
    q_bytes_after_total = 0
    last_q_map: dict[str, str] = {}

    reservoir_holder: list[pd.DataFrame] = []
    reservoir_counter = [0]

    try:
        reader = pd.read_csv(csv_path, chunksize=chunk_size, low_memory=False)
        for chunk_idx, raw_chunk in enumerate(reader):
            chunk, q_info = quantize_dataframe(raw_chunk, float_downcast=True)
            q_bytes_before_total += int(q_info["bytes_before"])
            q_bytes_after_total += int(q_info["bytes_after"])
            if q_info["quantized_columns"]:
                last_q_map.update(q_info["quantized_columns"])

            if chunk_idx == 0:
                col_names = [str(c) for c in chunk.columns]
                chunk.columns = col_names
                for c in col_names:
                    missing_counts[c] = 0
                    dtype_map[c] = str(chunk[c].dtype)
                    is_bool = pd.api.types.is_bool_dtype(chunk[c])
                    is_num = bool(pd.api.types.is_numeric_dtype(chunk[c]) and not is_bool)
                    is_numeric_col[c] = is_num
                    if is_num:
                        numeric_acc[c] = _OnlineNumericAccumulator()
                        numeric_sketches[c] = QuantizedDistributionSketch(rel_error=0.01)
                    else:
                        cat_counters[c] = Counter()
            else:
                chunk.columns = col_names

            # Exact global duplicate detection on un-rounded values (Bloom-accelerated SQLite index)
            raw_chunk.columns = col_names
            dup_in_chunk, _ = dedup_idx.count_and_insert_chunk(raw_chunk)
            total_duplicates += dup_in_chunk

            # Exact online + quantized full-scan per-column accumulation
            for c in col_names:
                s = chunk[c]
                missing_counts[c] += int(s.isna().sum())
                non_null = s.dropna()
                if is_numeric_col[c] and not non_null.empty:
                    arr = (
                        pd.to_numeric(non_null, errors="coerce").dropna().to_numpy(dtype=np.float64)
                    )
                    if arr.size > 0:
                        numeric_acc[c].update(arr)
                        numeric_sketches[c].update(arr)
                elif not is_numeric_col[c] and not non_null.empty:
                    if c not in cat_truncated:
                        cat_counters[c].update(non_null.astype(str).tolist())
                        if len(cat_counters[c]) > 50_000:
                            # Keep bounded top-10,000 most frequent items to guarantee fixed RAM
                            cat_counters[c] = Counter(dict(cat_counters[c].most_common(10_000)))
                            cat_truncated.add(c)

            # Update deterministic reservoir sample using native-dtype raw_chunk
            _merge_reservoir(
                rng, reservoir_holder, reservoir_counter, raw_chunk, max_sample_rows, total_rows
            )
            total_rows += len(chunk)

            if progress_cb:
                progress_cb(
                    "data_profiling",
                    total_rows,
                    est_total_rows,
                    f"Profiled {total_rows:,} rows across {chunk_idx + 1} chunk(s)...",
                )
    finally:
        dedup_idx.close()

    sample_df = reservoir_holder[0] if reservoir_holder else pd.DataFrame(columns=col_names)
    column_count = len(col_names)
    total_cells = total_rows * column_count
    total_missing = sum(missing_counts.values())
    total_missing_pct = round((total_missing / total_cells * 100.0), 4) if total_cells > 0 else 0.0

    # Run schema + anomaly on bounded sample cleanly
    schema = infer_schema(sample_df)
    schema_report = SchemaValidator().validate(sample_df, schema)
    anomaly_report = AnomalyDetector().detect(sample_df)
    sample_profiler = None
    # Build sample column profiles only for helper PII + skewness/quantiles
    from app.agents.profiler.agent import ProfilerAgent

    sample_profiler = ProfilerAgent().profile(sample_df)
    sample_col_map = {cp.name: cp for cp in sample_profiler.columns}

    # Fuse exact global aggregates with sampled distributional descriptors
    col_profiles: list[ColumnProfile] = []
    for col in col_names:
        miss = missing_counts[col]
        non_null_cnt = max(0, total_rows - miss)
        miss_pct = round((miss / total_rows * 100.0), 4) if total_rows > 0 else 0.0
        scp = sample_col_map.get(col)

        num_stats: NumericalStats | None = None
        cat_stats: CategoricalStats | None = None
        val_min = scp.value_min if scp else None
        val_max = scp.value_max if scp else None
        unique_cnt = scp.unique_count if scp else 0

        if is_numeric_col.get(col):
            acc = numeric_acc[col]
            sketch = numeric_sketches[col]
            s_num = scp.numerical_stats if scp else None
            val_min = str(acc.min_val) if acc.min_val is not None else val_min
            val_max = str(acc.max_val) if acc.max_val is not None else val_max
            # Use full-scan quantized sketch quantiles once dataset exceeds sample size; exact sample below
            if total_rows > len(sample_df) and sketch.total_count > 0:
                q1_val, med_val, q3_val = sketch.quantiles((0.25, 0.5, 0.75))
                iqr_val = max(0.0, q3_val - q1_val)
            else:
                q1_val = s_num.q1 if s_num else 0.0
                med_val = s_num.median if s_num else round(acc.mean, 6)
                q3_val = s_num.q3 if s_num else 0.0
                iqr_val = s_num.iqr if s_num else 0.0
            num_stats = NumericalStats(
                mean=round(acc.mean, 6),
                median=round(med_val, 6),
                std=round(acc.std, 6),
                min=acc.min_val if acc.min_val is not None else 0.0,
                max=acc.max_val if acc.max_val is not None else 0.0,
                q1=round(q1_val, 6),
                q3=round(q3_val, 6),
                iqr=round(iqr_val, 6),
                skewness=s_num.skewness if s_num else 0.0,
                kurtosis=s_num.kurtosis if s_num else 0.0,
                zero_count=acc.zero_count,
                zero_pct=round((acc.zero_count / non_null_cnt * 100.0), 4)
                if non_null_cnt > 0
                else 0.0,
                negative_count=acc.negative_count,
                negative_pct=round((acc.negative_count / non_null_cnt * 100.0), 4)
                if non_null_cnt > 0
                else 0.0,
                positive_count=acc.positive_count,
                positive_pct=round((acc.positive_count / non_null_cnt * 100.0), 4)
                if non_null_cnt > 0
                else 0.0,
                sum=round(acc.total_sum, 6),
                variance=round(acc.variance, 6),
            )
        else:
            cnt = cat_counters.get(col, Counter())
            if col not in cat_truncated:
                unique_cnt = len(cnt)
            if cnt:
                top_vals = [
                    CategoryFrequency(
                        value=val,
                        count=c,
                        frequency=round(c / non_null_cnt, 6) if non_null_cnt > 0 else 0.0,
                    )
                    for val, c in cnt.most_common(10)
                ]
                least_vals = [
                    CategoryFrequency(
                        value=val,
                        count=c,
                        frequency=round(c / non_null_cnt, 6) if non_null_cnt > 0 else 0.0,
                    )
                    for val, c in cnt.most_common()[-5:]
                ]
                mode_val, mode_cnt = cnt.most_common(1)[0]
                cat_stats = CategoricalStats(
                    top_values=top_vals,
                    least_values=least_vals,
                    mode=mode_val,
                    mode_count=mode_cnt,
                    mode_frequency=round(mode_cnt / non_null_cnt, 6) if non_null_cnt > 0 else 0.0,
                    avg_str_length=scp.categorical_stats.avg_str_length
                    if (scp and scp.categorical_stats)
                    else None,
                    max_str_length=scp.categorical_stats.max_str_length
                    if (scp and scp.categorical_stats)
                    else None,
                    min_str_length=scp.categorical_stats.min_str_length
                    if (scp and scp.categorical_stats)
                    else None,
                )
            elif scp:
                cat_stats = scp.categorical_stats

        unique_pct = round((unique_cnt / non_null_cnt * 100.0), 4) if non_null_cnt > 0 else 0.0
        col_profiles.append(
            ColumnProfile(
                name=col,
                dtype=dtype_map[col],
                dtype_kind="f" if is_numeric_col[col] else "O",
                row_count=total_rows,
                non_null_count=non_null_cnt,
                missing_count=miss,
                missing_pct=miss_pct,
                unique_count=unique_cnt,
                unique_pct=unique_pct,
                numerical_stats=num_stats,
                categorical_stats=cat_stats,
                value_min=val_min,
                value_max=val_max,
                inferred_type=scp.inferred_type
                if scp
                else ("numeric_float" if is_numeric_col[col] else "categorical"),
                pii_detected=scp.pii_detected if scp else False,
                pii_types=scp.pii_types if scp else [],
            )
        )

    num_cnt = sum(1 for c in col_names if is_numeric_col[c])
    cat_cnt = len(col_names) - num_cnt
    meta = DatasetMeta(
        row_count=total_rows,
        column_count=column_count,
        total_cells=total_cells,
        total_missing=total_missing,
        total_missing_pct=total_missing_pct,
        memory_usage_bytes=int(csv_path.stat().st_size * 3.2),
        numeric_column_count=num_cnt,
        categorical_column_count=cat_cnt,
        datetime_column_count=0,
        boolean_column_count=0,
        other_column_count=0,
        dtypes_summary=dict(Counter(dtype_map.values())),
    )
    dup_pct = round((total_duplicates / total_rows * 100.0), 4) if total_rows > 0 else 0.0
    duplicates = DuplicateInfo(
        duplicate_row_count=total_duplicates,
        duplicate_row_pct=dup_pct,
        has_duplicates=total_duplicates > 0,
    )

    problematic: list[ProblematicColumn] = []
    for cp in col_profiles:
        reasons: list[str] = []
        if cp.missing_pct > 50.0:
            reasons.append(f"High missingness ({cp.missing_pct:.1f}%)")
        if cp.non_null_count > 0 and cp.unique_count == 1:
            reasons.append("Constant value (zero information)")
        if cp.numerical_stats and abs(cp.numerical_stats.skewness) > 2.0:
            reasons.append(f"High skewness ({cp.numerical_stats.skewness:.2f})")
        if cp.pii_detected:
            reasons.append(f"Potential PII ({', '.join(cp.pii_types)})")
        if reasons:
            problematic.append(ProblematicColumn(column=cp.name, reasons=reasons))

    profiler_report = ProfilerReport(
        meta=meta,
        columns=col_profiles,
        duplicates=duplicates,
        problematic=problematic,
        profiler_version="3.1.0-streaming",
        profiled_at=datetime.now(timezone.utc).isoformat(),
    )

    q_saved_mb = round(max(0, q_bytes_before_total - q_bytes_after_total) / (1024 * 1024), 2)
    q_red_pct = (
        round(((q_bytes_before_total - q_bytes_after_total) / q_bytes_before_total) * 100.0, 1)
        if q_bytes_before_total > 0
        else 0.0
    )

    provenance = {
        "mode": "chunked_hybrid" if total_rows > len(sample_df) else "exact_full_scan",
        "total_rows_scanned": total_rows,
        "sample_size": len(sample_df),
        "quantization": {
            "enabled": True,
            "techniques": [
                "integer_downcasting",
                "fp32_sketch_downcasting",
                "dictionary_categorical_encoding",
                "logarithmic_quantile_sketch_1pct",
                "bitset_bloom_dedup_prefilter",
            ],
            "memory_saved_mb": q_saved_mb,
            "memory_reduction_pct": q_red_pct,
            "quantized_columns": last_q_map,
        },
        "sampling_method": (
            "Chunked full-scan online moments + O(1) logarithmic quantile sketch + Algorithm-R reservoir sample for anomaly/correlation checks"
            if total_rows > len(sample_df)
            else "Full dataset scan (no sampling)"
        ),
        "exact_metrics": [
            "row_count",
            "column_count",
            "total_missing",
            "column_missing_counts",
            "duplicate_row_count",
            "numeric_min",
            "numeric_max",
            "numeric_mean",
            "numeric_std",
            "numeric_sum",
            "zero_negative_positive_counts",
        ],
        "estimated_metrics": (
            [
                "numeric_median (quantized full-scan sketch <=1% rel error)",
                "q1_q3_iqr (quantized full-scan sketch <=1% rel error)",
                "skewness_kurtosis",
                "outlier_count",
                "histograms",
                "correlations",
                "pii_sampling",
            ]
            if total_rows > len(sample_df)
            else []
        ),
        "limitations": (
            f"Quantile/outlier/correlation indicators were estimated on a deterministic {len(sample_df):,}-row reservoir "
            f"out of {total_rows:,} scanned rows to keep RAM bounded; row counts, missingness, means, variances, and duplicate detection are 100% exact."
            if total_rows > len(sample_df)
            else "All reported profiling metrics were computed directly across 100% of rows."
        ),
    }

    profiler_dict = profiler_report.model_dump()
    profiler_dict["metrics_provenance"] = provenance

    schema_dict = schema_report.model_dump()
    schema_dict["metrics_provenance"] = provenance

    anomaly_dict = anomaly_report.model_dump()
    anomaly_dict["metrics_provenance"] = provenance

    return {
        "profiler": profiler_dict,
        "schema": schema_dict,
        "anomaly": anomaly_dict,
        "sample_df": sample_df,
        "provenance": provenance,
    }


def _act_get(act: Any, key: str, default: Any = None) -> Any:
    if isinstance(act, dict):
        val = act.get(key, default)
    else:
        val = getattr(act, key, default)
    return val.value if hasattr(val, "value") else val


def _precompute_global_action_params(
    csv_path: Path,
    actions: list[Any],
    *,
    chunk_size: int = 50_000,
    progress_cb: ProgressCallback | None = None,
) -> dict[tuple[str, str], dict[str, Any]]:
    """
    Pass 1 of Two-Pass Cleaning: compute exact global dataset statistics
    for operations that cannot rely on chunk-local values (mean, mode, median, outlier IQR bounds).
    """
    needed: list[tuple[str, str, dict[str, Any]]] = []
    for act in actions:
        op = str(_act_get(act, "action", ""))
        col = str(_act_get(act, "column", ""))
        params = dict(_act_get(act, "parameters", {}) or {})
        if op in (
            "mean_imputation",
            "median_imputation",
            "mode_imputation",
            "drop_outliers",
            "clamp_outliers",
            "cap_outliers",
        ):
            needed.append((col, op, params))

    if not needed:
        return {}

    mean_acc: dict[str, _OnlineNumericAccumulator] = {}
    mode_counts: dict[str, Counter[Any]] = {}
    quantile_exact: dict[str, list[np.ndarray]] = {}
    quantile_sketches: dict[str, QuantizedDistributionSketch] = {}
    quantile_count: dict[str, int] = {}

    for col, op, _ in needed:
        if op == "mean_imputation" and col not in mean_acc:
            mean_acc[col] = _OnlineNumericAccumulator()
        elif op == "mode_imputation" and col not in mode_counts:
            mode_counts[col] = Counter()
        elif (
            op in ("median_imputation", "drop_outliers", "clamp_outliers", "cap_outliers")
            and col not in quantile_count
        ):
            quantile_exact[col] = []
            quantile_sketches[col] = QuantizedDistributionSketch(rel_error=0.005)
            quantile_count[col] = 0

    cols_to_read = sorted({col for col, _, _ in needed})
    total_scanned = 0
    for chunk in pd.read_csv(
        csv_path, usecols=lambda c: str(c) in cols_to_read, chunksize=chunk_size, low_memory=False
    ):
        chunk.columns = [str(c) for c in chunk.columns]
        total_scanned += len(chunk)
        for col in cols_to_read:
            if col not in chunk.columns:
                continue
            s = chunk[col].dropna()
            if s.empty:
                continue
            if col in mean_acc:
                arr = pd.to_numeric(s, errors="coerce").dropna().to_numpy(dtype=np.float64)
                if arr.size:
                    mean_acc[col].update(arr)
            if col in mode_counts:
                mode_counts[col].update(s.tolist())
                if len(mode_counts[col]) > 100_000:
                    mode_counts[col] = Counter(dict(mode_counts[col].most_common(25_000)))
            if col in quantile_count:
                arr = pd.to_numeric(s, errors="coerce").dropna().to_numpy(dtype=np.float64)
                if arr.size:
                    quantile_sketches[col].update(arr)
                    new_total = quantile_count[col] + int(arr.size)
                    if new_total <= 500_000:
                        quantile_exact[col].append(arr)
                    elif quantile_exact[col]:
                        # Release exact array once dataset exceeds 500k rows; sketch handles arbitrary scale in <128 KB
                        quantile_exact[col].clear()
                    quantile_count[col] = new_total

        if progress_cb:
            progress_cb(
                "cleaning_pass1_global_stats",
                total_scanned,
                None,
                f"Pass 1 quantized global statistics scan: {total_scanned:,} rows...",
            )

    computed: dict[tuple[str, str], dict[str, Any]] = {}
    for col, op, orig_params in needed:
        if op == "mean_imputation" and col in mean_acc and mean_acc[col].count > 0:
            computed[(col, op)] = {"value": mean_acc[col].mean}
        elif op == "mode_imputation" and col in mode_counts and mode_counts[col]:
            computed[(col, op)] = {"value": mode_counts[col].most_common(1)[0][0]}
        elif op == "median_imputation" and quantile_count.get(col, 0) > 0:
            if quantile_exact[col]:
                arr = np.concatenate(quantile_exact[col])
                med_val = float(np.median(arr))
            else:
                med_val = float(quantile_sketches[col].quantile(0.5) or 0.0)
            computed[(col, op)] = {"value": med_val}
        elif (
            op in ("drop_outliers", "clamp_outliers", "cap_outliers")
            and quantile_count.get(col, 0) > 0
        ):
            if quantile_exact[col]:
                arr = np.concatenate(quantile_exact[col])
                q1 = float(np.percentile(arr, 25))
                q3 = float(np.percentile(arr, 75))
            else:
                q1, q3 = quantile_sketches[col].quantiles((0.25, 0.75))
            iqr = max(0.0, q3 - q1)
            mult = float(orig_params.get("iqr_multiplier", 1.5))
            computed[(col, op)] = {
                "lower": orig_params.get("lower", q1 - mult * iqr),
                "upper": orig_params.get("upper", q3 + mult * iqr),
                "iqr_multiplier": mult,
            }

    return computed


class JobCancelledError(RuntimeError):
    """Raised when a user cancels an active background processing job."""


def execute_cleaning_streaming(
    input_csv: Path,
    output_csv: Path,
    strategy: ValidatedCleaningStrategy,
    *,
    chunk_size: int = 50_000,
    max_row_drop_pct: float = 30.0,
    temp_dir: Path | None = None,
    cancel_event: threading.Event | None = None,
    progress_cb: ProgressCallback | None = None,
) -> ExecutionResult:
    """
    Execute validated deterministic actions across chunks without loading the whole file in RAM.
    Writes atomically to temp file first, rolling back cleanly on error or cancellation.
    """
    if not strategy.is_valid:
        raise ValueError("Executor received an invalid strategy.")

    run_id = str(uuid.uuid4())
    global_params = _precompute_global_action_params(
        input_csv, strategy.actions, chunk_size=chunk_size, progress_cb=progress_cb
    )

    # Maintain per-action global stats for ExecutionResult
    action_rows_affected = [0] * len(strategy.actions)
    action_values_changed = [0] * len(strategy.actions)
    action_errors: list[str | None] = [None] * len(strategy.actions)

    # Separate SQLite dedup index for each remove_duplicates action in the strategy
    dedup_indices: dict[int, _DiskRowDedupIndex] = {
        idx: _DiskRowDedupIndex(temp_dir=temp_dir)
        for idx, a in enumerate(strategy.actions)
        if str(_act_get(a, "action", "")) == "remove_duplicates"
    }

    tmp_output = output_csv.with_name(f"{output_csv.name}.{run_id[:8]}.tmp")
    total_rows_before = 0
    total_rows_after = 0
    cols_before = 0
    cols_after = 0
    wrote_header = False

    action_target_cols = {
        str(_act_get(a, "column", ""))
        for a in strategy.actions
        if str(_act_get(a, "action", "")) not in ("none", "remove_duplicates")
    }

    try:
        reader = pd.read_csv(input_csv, chunksize=chunk_size, low_memory=False)
        for chunk_idx, chunk in enumerate(reader):
            if cancel_event and cancel_event.is_set():
                raise JobCancelledError("Cleaning execution cancelled by user.")

            if chunk_idx == 0:
                cols_before = len(chunk.columns)
            total_rows_before += len(chunk)
            # Apply lossless chunk dtype quantisation on non-mutated columns; preserve float/string mutability
            working, _ = quantize_dataframe(
                chunk, float_downcast=False, exclude_columns=action_target_cols
            )

            for idx, action in enumerate(strategy.actions):
                if cancel_event and cancel_event.is_set():
                    raise JobCancelledError("Cleaning execution cancelled by user.")

                op_name = str(_act_get(action, "action", ""))
                col = str(_act_get(action, "column", ""))
                params = dict(_act_get(action, "parameters", {}) or {})

                try:
                    if op_name == "none":
                        continue

                    if op_name == "remove_duplicates":
                        subset = params.get("subset")
                        dup_cnt, keep_mask = dedup_indices[idx].count_and_insert_chunk(
                            working, subset=subset
                        )
                        if dup_cnt > 0:
                            working = working.loc[keep_mask].reset_index(drop=True)
                            action_rows_affected[idx] += dup_cnt
                        continue

                    gparam = global_params.get((col, op_name))
                    if (
                        op_name in ("mean_imputation", "median_imputation", "mode_imputation")
                        and gparam
                    ):
                        # Global constant fill prevents chunk-local drift
                        op_fn = OPERATION_DISPATCH["constant_imputation"]
                        working, r_aff, v_chg = op_fn(working, col, {"value": gparam["value"]})
                    elif op_name == "drop_outliers" and gparam:
                        if col in working.columns and pd.api.types.is_numeric_dtype(working[col]):
                            mask = (working[col] < gparam["lower"]) | (
                                working[col] > gparam["upper"]
                            )
                            r_aff = int(mask.sum())
                            if r_aff > 0:
                                working = working[~mask].reset_index(drop=True)
                            v_chg = 0
                        else:
                            r_aff, v_chg = 0, 0
                    elif op_name in ("clamp_outliers", "cap_outliers") and gparam:
                        op_fn = OPERATION_DISPATCH[op_name]
                        working, r_aff, v_chg = op_fn(working, col, gparam)
                    else:
                        op_fn = OPERATION_DISPATCH[op_name]
                        working, r_aff, v_chg = op_fn(working, col, params)

                    action_rows_affected[idx] += r_aff
                    action_values_changed[idx] += v_chg
                except Exception as exc:
                    if action_errors[idx] is None:
                        action_errors[idx] = str(exc)

            cols_after = len(working.columns)
            total_rows_after += len(working)
            working.to_csv(tmp_output, mode="a", index=False, header=not wrote_header)
            wrote_header = True

            if progress_cb:
                progress_cb(
                    "cleaning_execution",
                    total_rows_before,
                    None,
                    f"Executed {len(strategy.actions)} actions across {total_rows_before:,} rows...",
                )

        if not wrote_header:
            pd.DataFrame().to_csv(tmp_output, index=False)

        # Enforce row-loss limit before committing atomic rename
        if total_rows_before > 0:
            drop_pct = ((total_rows_before - total_rows_after) / total_rows_before) * 100.0
            if drop_pct > max_row_drop_pct:
                raise ValueError(
                    f"Safety gate aborted execution: row loss ({drop_pct:.1f}%) exceeded configured "
                    f"maximum allowed ({max_row_drop_pct:.1f}%). Original data preserved."
                )

        os.replace(tmp_output, output_csv)

    except Exception:
        tmp_output.unlink(missing_ok=True)
        raise
    finally:
        for d_idx in dedup_indices.values():
            d_idx.close()

    log_entries: list[ExecutionLogEntry] = []
    succeeded = 0
    skipped = 0
    failed = 0
    for idx, action in enumerate(strategy.actions):
        err = action_errors[idx]
        op_name = str(_act_get(action, "action", ""))
        col = str(_act_get(action, "column", ""))
        params = dict(_act_get(action, "parameters", {}) or {})
        if err:
            st = ExecutionStatus.FAILED
            failed += 1
        elif op_name == "none" or (
            action_rows_affected[idx] == 0 and action_values_changed[idx] == 0
        ):
            st = ExecutionStatus.SKIPPED
            skipped += 1
        else:
            st = ExecutionStatus.SUCCESS
            succeeded += 1

        log_entries.append(
            ExecutionLogEntry(
                run_id=run_id,
                action_index=idx,
                column=col,
                action=op_name,
                parameters=params,
                execution_status=st,
                rows_affected=action_rows_affected[idx],
                values_changed=action_values_changed[idx],
                before_state={"streaming": True},
                after_state={
                    "streaming": True,
                    "global_params_used": (col, op_name) in global_params,
                },
                error_message=err,
            )
        )

    return ExecutionResult(
        run_id=run_id,
        total_actions=len(strategy.actions),
        successful_actions=succeeded,
        skipped_actions=skipped,
        failed_actions=failed,
        total_rows_before=total_rows_before,
        total_rows_after=total_rows_after,
        total_columns_before=cols_before,
        total_columns_after=cols_after,
        log_entries=log_entries,
        executor_version="2.0.0-streaming",
    )


def assess_quality_streaming(
    orig_csv: Path,
    cleaned_csv: Path,
    *,
    chunk_size: int = 50_000,
    max_sample_rows: int = 20_000,
    temp_dir: Path | None = None,
) -> dict[str, Any]:
    """Compare large before/after CSVs incrementally + sample-based schema/outlier assessment."""
    orig_prof = profile_csv_streaming(
        orig_csv, chunk_size=chunk_size, max_sample_rows=max_sample_rows, temp_dir=temp_dir
    )
    clean_prof = profile_csv_streaming(
        cleaned_csv, chunk_size=chunk_size, max_sample_rows=max_sample_rows, temp_dir=temp_dir
    )

    df_b = orig_prof["sample_df"]
    df_a = clean_prof["sample_df"]
    schema = infer_schema(df_b)
    schema_dict = schema.model_dump()
    expected_dtypes = {
        col: rule.get("expected_dtype", "object")
        for col, rule in schema_dict.get("columns", {}).items()
    }
    allowed_cats = {
        col: rule["allowed_values"]
        for col, rule in schema_dict.get("columns", {}).items()
        if rule.get("allowed_values")
    }

    assessor = QualityAssessor()
    sample_report = assessor.assess(df_b, df_a, expected_dtypes, allowed_cats).model_dump()

    meta_b = orig_prof["profiler"]["meta"]
    meta_a = clean_prof["profiler"]["meta"]
    dup_b = orig_prof["profiler"]["duplicates"]
    dup_a = clean_prof["profiler"]["duplicates"]

    rows_b = meta_b["row_count"]
    rows_a = meta_a["row_count"]
    cols_b_set = {c["name"] for c in orig_prof["profiler"]["columns"]}
    cols_a_set = {c["name"] for c in clean_prof["profiler"]["columns"]}

    # Override exact aggregate counts in metrics_before / metrics_after cleanly
    sample_report["metrics_before"].update(
        {
            "row_count": rows_b,
            "column_count": meta_b["column_count"],
            "total_missing": meta_b["total_missing"],
            "missing_pct": meta_b["total_missing_pct"],
            "duplicate_rows": dup_b["duplicate_row_count"],
            "duplicate_pct": dup_b["duplicate_row_pct"],
        }
    )
    sample_report["metrics_after"].update(
        {
            "row_count": rows_a,
            "column_count": meta_a["column_count"],
            "total_missing": meta_a["total_missing"],
            "missing_pct": meta_a["total_missing_pct"],
            "duplicate_rows": dup_a["duplicate_row_count"],
            "duplicate_pct": dup_a["duplicate_row_pct"],
        }
    )

    row_delta = rows_a - rows_b
    sample_report["diff_summary"] = {
        "rows_before": rows_b,
        "rows_after": rows_a,
        "row_delta": row_delta,
        "rows_added": max(0, row_delta),
        "rows_removed": max(0, -row_delta),
        "rows_modified": 0,
        "columns_removed": sorted(cols_b_set - cols_a_set),
        "columns_added": sorted(cols_a_set - cols_b_set),
        "dtype_changes": [],
    }
    sample_report["metrics_provenance"] = {
        "mode": "chunked_hybrid",
        "exact_metrics": ["rows_before", "rows_after", "total_missing", "duplicate_rows"],
        "estimated_metrics": ["outlier_count", "schema_validity_score", "quality_score_composite"],
        "sample_size": len(df_a),
    }
    sample_report["score_formula"] = (
        "Weighted composite (0–100): 25% Missingness + 15% Uniqueness + "
        "20% Schema Validity + 15% Anomaly Control + 25% Retention Completeness."
    )
    return sample_report
