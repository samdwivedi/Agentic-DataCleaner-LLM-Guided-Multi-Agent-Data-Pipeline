"""
Deep Deterministic Diagnostics, Strategy Preview & Audit Helpers
──────────────────────────────────────────────────────────────
Computes real statistical diagnostics (histograms, missingness patterns &
co-occurrence, multi-method anomalies, correlations), simulates action impact
before approval, and builds comprehensive before/after verification diffs.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from app.agents.executor.agent import ExecutorAgent
from app.agents.strategy_validator.agent import StrategyValidator
from app.models.strategy import CleaningStrategy
from app.models.strategy_validator import SafetyThresholds
from app.orchestration.ingestion import _json_safe_value, dataframe_preview_rows


def _compute_numeric_histogram(series: pd.Series, bins: int = 10) -> list[dict[str, Any]]:
    clean = pd.to_numeric(series, errors="coerce").dropna()
    if clean.empty:
        return []
    counts, edges = np.histogram(clean.to_numpy(dtype=float), bins=bins)
    histogram: list[dict[str, Any]] = []
    for i in range(len(counts)):
        lo = float(edges[i])
        hi = float(edges[i + 1])
        histogram.append(
            {
                "bin_start": round(lo, 4),
                "bin_end": round(hi, 4),
                "label": f"{lo:.2g}–{hi:.2g}",
                "count": int(counts[i]),
            }
        )
    return histogram


def compute_missingness_diagnostics(df: pd.DataFrame) -> dict[str, Any]:
    """Compute column-level, row-level, co-occurrence, and correlation missingness metrics."""
    total_rows = len(df)
    total_cols = len(df.columns)
    if total_rows == 0 or total_cols == 0:
        return {
            "columns": [],
            "row_missing_distribution": [],
            "co_occurrence": [],
            "correlation_pairs": [],
            "pattern_assessment": {
                "classification": "empty",
                "summary": "Dataset is empty; no missingness patterns to evaluate.",
                "caveat": "Exploratory missingness statistics require non-empty data.",
            },
        }

    null_df = df.isna()
    col_stats = []
    cols_with_nulls: list[str] = []
    for col in df.columns:
        missing_count = int(null_df[col].sum())
        missing_pct = round((missing_count / total_rows) * 100.0, 2)
        if missing_count > 0:
            cols_with_nulls.append(str(col))
        if missing_pct == 0:
            rec = "none_needed"
        elif pd.api.types.is_numeric_dtype(df[col]) and not pd.api.types.is_bool_dtype(df[col]):
            skew = float(df[col].dropna().skew()) if df[col].dropna().shape[0] > 2 else 0.0
            rec = "median_imputation" if abs(skew) >= 1.0 else "mean_imputation"
            if missing_pct > 40.0:
                rec = "manual_review"
        else:
            rec = "mode_imputation" if missing_pct <= 20.0 else "constant_imputation"

        col_stats.append(
            {
                "column": str(col),
                "dtype": str(df[col].dtype),
                "missing_count": missing_count,
                "missing_pct": missing_pct,
                "present_count": total_rows - missing_count,
                "recommended_handling": rec,
            }
        )

    # Row-level missing distribution
    row_null_counts = null_df.sum(axis=1)
    vc = row_null_counts.value_counts().sort_index()
    row_dist = [
        {
            "missing_columns_in_row": int(k),
            "row_count": int(v),
            "row_pct": round((int(v) / total_rows) * 100.0, 2),
        }
        for k, v in vc.items()
    ]

    # Co-occurrence & null-indicator correlations among columns with nulls
    co_occurrence: list[dict[str, Any]] = []
    correlation_pairs: list[dict[str, Any]] = []
    if len(cols_with_nulls) >= 2:
        limited = cols_with_nulls[:12]
        sub_null = null_df[limited].astype(int)
        corr_matrix = sub_null.corr()
        for i in range(len(limited)):
            for j in range(i + 1, len(limited)):
                c1, c2 = limited[i], limited[j]
                both_missing = int(((sub_null[c1] == 1) & (sub_null[c2] == 1)).sum())
                corr_val = corr_matrix.loc[c1, c2]
                corr_float = 0.0 if pd.isna(corr_val) else round(float(corr_val), 3)
                if both_missing > 0 or abs(corr_float) >= 0.15:
                    co_occurrence.append(
                        {
                            "column_a": c1,
                            "column_b": c2,
                            "both_missing_count": both_missing,
                            "both_missing_pct": round((both_missing / total_rows) * 100.0, 2),
                        }
                    )
                    correlation_pairs.append(
                        {
                            "column_a": c1,
                            "column_b": c2,
                            "correlation": corr_float,
                        }
                    )

    max_corr = max((abs(p["correlation"]) for p in correlation_pairs), default=0.0)
    if not cols_with_nulls:
        classification = "Complete (No Missing Values)"
        summary = "All columns are 100% populated across all rows."
    elif max_corr >= 0.4:
        classification = "Exploratory: Correlated / Potentially MAR"
        summary = (
            f"Missingness indicators correlate across columns (max |r| = {max_corr:.2f}), "
            "suggesting missingness may depend on other observed fields (MAR) or shared ingestion gaps."
        )
    else:
        classification = (
            "Exploratory: Low Cross-Null Correlation (Consistent with MCAR or Column-Local)"
        )
        summary = (
            "Null indicators show low pairwise correlation across columns; missingness may be "
            "independent across fields or specific to individual column values."
        )

    return {
        "columns": sorted(col_stats, key=lambda x: x["missing_pct"], reverse=True),
        "row_missing_distribution": row_dist,
        "co_occurrence": sorted(co_occurrence, key=lambda x: x["both_missing_count"], reverse=True)[
            :20
        ],
        "correlation_pairs": sorted(
            correlation_pairs, key=lambda x: abs(x["correlation"]), reverse=True
        )[:20],
        "pattern_assessment": {
            "classification": classification,
            "summary": summary,
            "caveat": (
                "Statistical tests on observed data alone cannot definitively distinguish MAR from MNAR "
                "without domain knowledge of unobserved variables."
            ),
        },
    }


def compute_anomaly_diagnostics(
    df: pd.DataFrame,
    *,
    iqr_multiplier: float = 1.5,
    zscore_threshold: float = 3.0,
) -> list[dict[str, Any]]:
    """Compute multi-method (IQR, Z-score, Robust Z-score) outlier details with sample rows."""
    numeric_cols = df.select_dtypes(include=[np.number]).columns
    bool_cols = df.select_dtypes(include=["bool", "boolean"]).columns
    valid_cols = [c for c in numeric_cols if c not in bool_cols]

    results: list[dict[str, Any]] = []
    for col in valid_cols:
        series = df[col].dropna()
        if len(series) < 4:
            continue

        q1 = float(series.quantile(0.25))
        q3 = float(series.quantile(0.75))
        iqr = q3 - q1
        iqr_low = q1 - iqr_multiplier * iqr
        iqr_high = q3 + iqr_multiplier * iqr

        mean = float(series.mean())
        std = float(series.std(ddof=1))
        median = float(series.median())
        mad = float((series - median).abs().median())

        iqr_mask = (df[col] < iqr_low) | (df[col] > iqr_high)
        if std > 0:
            z_mask = ((df[col] - mean).abs() / std) > zscore_threshold
        else:
            z_mask = pd.Series(False, index=df.index)

        if mad > 0:
            robust_z = 0.6745 * (df[col] - median).abs() / mad
            rz_mask = robust_z > 3.5
        else:
            rz_mask = pd.Series(False, index=df.index)

        combined_mask = (iqr_mask | z_mask).fillna(False)
        outlier_count = int(combined_mask.sum())
        if outlier_count == 0 and int(rz_mask.fillna(False).sum()) == 0:
            continue

        outlier_vals = df.loc[combined_mask, col].head(10).tolist()
        sample_indices = [
            int(i) if isinstance(i, (int, np.integer)) else str(i)
            for i in df.index[combined_mask][:8]
        ]

        results.append(
            {
                "column": str(col),
                "iqr_outlier_count": int(iqr_mask.fillna(False).sum()),
                "zscore_outlier_count": int(z_mask.fillna(False).sum()),
                "robust_zscore_outlier_count": int(rz_mask.fillna(False).sum()),
                "combined_outlier_count": outlier_count,
                "outlier_pct": round((outlier_count / max(len(series), 1)) * 100.0, 2),
                "iqr_bounds": {"lower": round(iqr_low, 4), "upper": round(iqr_high, 4)},
                "zscore_threshold": zscore_threshold,
                "expected_range": f"[{iqr_low:.2f}, {iqr_high:.2f}]",
                "actual_min": round(float(series.min()), 4),
                "actual_max": round(float(series.max()), 4),
                "sample_values": [_json_safe_value(v) for v in outlier_vals],
                "sample_row_indices": sample_indices,
                "explanation": (
                    f"{outlier_count} observations fall outside IQR ({iqr_low:.2f}–{iqr_high:.2f}) "
                    f"or |Z| > {zscore_threshold:.1f}. Statistical outliers may represent valid heavy-tail values; review before capping or removing."
                ),
                "recommended_handling": "cap_outliers" if outlier_count > 0 else "flag_anomaly",
            }
        )

    return sorted(results, key=lambda x: x["combined_outlier_count"], reverse=True)


def compute_relationships(df: pd.DataFrame) -> list[dict[str, Any]]:
    """Compute top pairwise Pearson correlations across numeric columns."""
    numeric_cols = [
        c
        for c in df.select_dtypes(include=[np.number]).columns
        if c not in df.select_dtypes(include=["bool", "boolean"]).columns
    ]
    if len(numeric_cols) < 2:
        return []
    corr = df[numeric_cols[:15]].corr()
    pairs: list[dict[str, Any]] = []
    cols = list(corr.columns)
    for i in range(len(cols)):
        for j in range(i + 1, len(cols)):
            val = corr.iloc[i, j]
            if pd.isna(val):
                continue
            r = round(float(val), 4)
            pairs.append(
                {
                    "column_a": str(cols[i]),
                    "column_b": str(cols[j]),
                    "pearson_r": r,
                    "strength": "strong"
                    if abs(r) >= 0.7
                    else "moderate"
                    if abs(r) >= 0.4
                    else "weak",
                }
            )
    return sorted(pairs, key=lambda x: abs(x["pearson_r"]), reverse=True)[:25]


def build_deep_diagnostics(
    df: pd.DataFrame,
    *,
    iqr_multiplier: float = 1.5,
    zscore_threshold: float = 3.0,
) -> dict[str, Any]:
    """Assemble full diagnostic payload for a DataFrame."""
    histograms: dict[str, list[dict[str, Any]]] = {}
    for col in df.select_dtypes(include=[np.number]).columns:
        if col not in df.select_dtypes(include=["bool", "boolean"]).columns:
            histograms[str(col)] = _compute_numeric_histogram(df[col], bins=10)

    return {
        "histograms": histograms,
        "missingness": compute_missingness_diagnostics(df),
        "anomalies": compute_anomaly_diagnostics(
            df,
            iqr_multiplier=iqr_multiplier,
            zscore_threshold=zscore_threshold,
        ),
        "relationships": compute_relationships(df),
    }


def preview_strategy_impact(
    df: pd.DataFrame,
    actions: list[dict[str, Any]],
    column_types: dict[str, str],
    thresholds: SafetyThresholds | None = None,
) -> dict[str, Any]:
    """Deterministically validate & simulate a cleaning strategy without persisting changes."""
    validator = StrategyValidator(
        known_columns=set(df.columns.astype(str)),
        column_types=column_types,
        total_row_count=len(df),
        thresholds=thresholds,
    )
    raw_strategy = CleaningStrategy(actions=actions)
    validated = validator.validate(raw_strategy)

    rows_before = len(df)
    cols_before = set(df.columns.astype(str))

    per_action: list[dict[str, Any]] = []
    working_df = df.copy()

    if validated.is_valid:
        executor = ExecutorAgent()
        cleaned_df, exec_res = executor.execute(working_df, validated)
        for entry in exec_res.log_entries:
            per_action.append(
                {
                    "column": entry.column,
                    "action": entry.action,
                    "execution_status": entry.execution_status.value,
                    "rows_affected": entry.rows_affected,
                    "values_changed": entry.values_changed,
                    "before_state": entry.before_state,
                    "after_state": entry.after_state,
                    "error_message": entry.error_message,
                }
            )
    else:
        cleaned_df = working_df

    rows_after = len(cleaned_df)
    cols_after = set(cleaned_df.columns.astype(str))
    rows_removed = max(0, rows_before - rows_after)
    row_loss_pct = round((rows_removed / rows_before) * 100.0, 2) if rows_before > 0 else 0.0

    dropped_cols = sorted(cols_before - cols_after)
    dtype_changes = [
        {
            "column": col,
            "before_dtype": str(df[col].dtype),
            "after_dtype": str(cleaned_df[col].dtype),
        }
        for col in sorted(cols_before & cols_after)
        if str(df[col].dtype) != str(cleaned_df[col].dtype)
    ]

    return {
        "is_valid": validated.is_valid,
        "violations": [v.model_dump() for v in validated.violations],
        "expected_rows_before": rows_before,
        "expected_rows_after": rows_after,
        "expected_row_loss": rows_removed,
        "expected_row_loss_pct": row_loss_pct,
        "schema_changes": {
            "dropped_columns": dropped_cols,
            "dtype_changes": dtype_changes,
        },
        "per_action_preview": per_action,
        "preview_cleaned_rows": dataframe_preview_rows(cleaned_df, limit=15),
    }


def compute_before_after_diff(df_before: pd.DataFrame, df_after: pd.DataFrame) -> dict[str, Any]:
    """Compute exact row-level & schema differences between original and cleaned DataFrames."""
    rows_before = len(df_before)
    rows_after = len(df_after)
    row_delta = rows_after - rows_before
    rows_added = max(0, row_delta)
    rows_removed = max(0, -row_delta)

    common_cols = [c for c in df_before.columns if c in df_after.columns]
    rows_modified = 0
    if rows_before == rows_after and common_cols:
        b_sub = df_before[common_cols].reset_index(drop=True)
        a_sub = df_after[common_cols].reset_index(drop=True)
        diff_mask = (b_sub != a_sub) & ~(b_sub.isna() & a_sub.isna())
        rows_modified = int(diff_mask.any(axis=1).sum())
    elif common_cols:
        # Compare overlapping leading slice length as conservative lower bound + row removals
        min_len = min(rows_before, rows_after)
        if min_len > 0:
            b_sub = df_before[common_cols].iloc[:min_len].reset_index(drop=True)
            a_sub = df_after[common_cols].iloc[:min_len].reset_index(drop=True)
            diff_mask = (b_sub != a_sub) & ~(b_sub.isna() & a_sub.isna())
            rows_modified = int(diff_mask.any(axis=1).sum())

    cols_before = set(df_before.columns.astype(str))
    cols_after = set(df_after.columns.astype(str))
    dtype_diffs = [
        {"column": c, "before": str(df_before[c].dtype), "after": str(df_after[c].dtype)}
        for c in sorted(cols_before & cols_after)
        if str(df_before[c].dtype) != str(df_after[c].dtype)
    ]

    return {
        "rows_before": rows_before,
        "rows_after": rows_after,
        "row_delta": row_delta,
        "rows_added": rows_added,
        "rows_removed": rows_removed,
        "rows_modified": rows_modified,
        "columns_removed": sorted(cols_before - cols_after),
        "columns_added": sorted(cols_after - cols_before),
        "dtype_changes": dtype_diffs,
    }
