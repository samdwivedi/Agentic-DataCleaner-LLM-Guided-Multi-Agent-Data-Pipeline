"""
Automated Pipeline Evaluation & Regression Framework
──────────────────────────────────────────────────
Deterministic evaluation harness measuring:
- Profiling detection Precision, Recall, F1, and False-Positive Rate (FPR)
- LLM recommendation JSON compliance, column hallucination rate, unsafe rate, F1, and consistency
- Transformation execution accuracy, row-count integrity, immutability, and rollback verification
- Output quality score progression (heuristic vs ground truth)
- Versioned regression detection persisted in EvaluationRun & data/evals/
"""

from __future__ import annotations

import json
import logging
import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy.orm import Session

from app.agents.anomaly_detector.agent import AnomalyDetector
from app.agents.executor.agent import ExecutorAgent
from app.agents.profiler.agent import ProfilerAgent
from app.agents.schema_validator.agent import SchemaValidator, infer_schema
from app.agents.strategist.agent import StrategistAgent
from app.agents.strategist.prompts import PROMPT_VERSION
from app.agents.strategy_validator.agent import StrategyValidator
from app.agents.validator.agent import QualityAssessor
from app.llm.providers import BaseLLMProvider, OllamaProvider
from app.models.strategy import CleaningStrategy, StrategistConfig
from app.models.strategy_validator import SafetyThresholds
from app.persistence.models import EvaluationRun

logger = logging.getLogger(__name__)

BENCHMARK_PATH = Path(
    os.getenv(
        "AGENTICDATA_EVAL_BENCHMARK",
        str(Path(__file__).resolve().parents[3] / "benchmarks" / "cleaning_eval_v1.json"),
    )
)
EVAL_SNAPSHOT_DIR = Path(os.getenv("AGENTICDATA_EVAL_DIR", os.path.join("data", "evals")))


def load_benchmark_suite(path: Path | None = None) -> dict[str, Any]:
    target = path or BENCHMARK_PATH
    with open(target, "r", encoding="utf-8") as fh:
        return json.load(fh)


class DeterministicBenchmarkProvider(BaseLLMProvider):
    """
    Deterministic mock LLM provider that inspects the serialized reports inside `user_prompt`
    and returns grounded structured JSON matching expected strategist rules.
    Used for fast offline CI/regression testing without depending on live GPU/Ollama latency.
    """

    def generate_strategy(self, system_prompt: str, user_prompt: str) -> str:
        # Extract JSON blocks cleanly from build_strategist_prompt output
        try:
            prof_part = (
                user_prompt.split("=== PROFILER REPORT ===")[1]
                .split("=== SCHEMA VALIDATION REPORT ===")[0]
                .strip()
            )
            anom_part = (
                user_prompt.split("=== ANOMALY REPORT ===")[1]
                .split("=== USER CONFIGURATION ===")[0]
                .strip()
            )
            prof = json.loads(prof_part)
            anom = json.loads(anom_part)
        except Exception:
            return json.dumps({"actions": []})

        actions: list[dict[str, Any]] = []
        outlier_cols = {
            r.get("column_name")
            for r in (anom.get("column_reports") or [])
            if (r.get("outlier_count") or 0) > 0
        }

        cols = prof.get("columns") or []
        dups = (prof.get("duplicates") or {}).get("duplicate_row_count", 0)
        if dups > 0 and cols:
            actions.append(
                {
                    "column": cols[0]["name"],
                    "action": "remove_duplicates",
                    "parameters": {},
                    "reason": f"Remove {dups} exact duplicate record(s).",
                    "confidence": 0.96,
                }
            )

        for col in cols:
            name = col["name"]
            miss_pct = float(col.get("missing_pct") or 0.0)
            inferred = col.get("inferred_type", "")
            pii = bool(col.get("pii_detected"))

            if pii:
                actions.append(
                    {
                        "column": name,
                        "action": "mask_pii",
                        "parameters": {},
                        "reason": "Mask detected PII values.",
                        "confidence": 0.94,
                    }
                )
                continue

            if miss_pct >= 95.0:
                actions.append(
                    {
                        "column": name,
                        "action": "drop_column",
                        "parameters": {},
                        "reason": f"Column is {miss_pct:.0f}% missing.",
                        "confidence": 0.9,
                    }
                )
                continue

            if miss_pct > 0:
                if "numeric" in inferred:
                    skew = abs(float((col.get("numerical_stats") or {}).get("skewness") or 0.0))
                    op = (
                        "median_imputation"
                        if (skew >= 1.0 or name in outlier_cols)
                        else "mean_imputation"
                    )
                    actions.append(
                        {
                            "column": name,
                            "action": op,
                            "parameters": {},
                            "reason": f"Impute {miss_pct:.1f}% missing numeric entries using {op.split('_')[0]}.",
                            "confidence": 0.9,
                        }
                    )
                else:
                    actions.append(
                        {
                            "column": name,
                            "action": "mode_imputation",
                            "parameters": {},
                            "reason": f"Impute {miss_pct:.1f}% missing categorical values.",
                            "confidence": 0.88,
                        }
                    )

            if name in outlier_cols:
                actions.append(
                    {
                        "column": name,
                        "action": "clamp_outliers",
                        "parameters": {},
                        "reason": "Cap extreme IQR outliers without deleting records.",
                        "confidence": 0.87,
                    }
                )

            if inferred == "categorical" and col.get("categorical_stats"):
                tops = [
                    str(v.get("value", ""))
                    for v in (col["categorical_stats"].get("top_values") or [])
                ]
                if any(t != t.strip().lower() for t in tops) and not pii:
                    actions.append(
                        {
                            "column": name,
                            "action": "standardize_categories",
                            "parameters": {},
                            "reason": "Normalize leading/trailing whitespace and casing.",
                            "confidence": 0.89,
                        }
                    )

        return json.dumps({"actions": actions[:8]})


def _safe_prf(tp: int, fp: int, fn: int, tn: int) -> tuple[float, float, float, float]:
    prec = tp / (tp + fp) if (tp + fp) > 0 else 1.0
    rec = tp / (tp + fn) if (tp + fn) > 0 else 1.0
    f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
    fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0
    return round(prec, 4), round(rec, 4), round(f1, 4), round(fpr, 4)


def _evaluate_profiling_case(df: pd.DataFrame, gt: dict[str, Any]) -> dict[str, Any]:
    prof_report = ProfilerAgent().profile(df)
    schema = infer_schema(df)
    schema_report = SchemaValidator().validate(df, schema)
    anom_report = AnomalyDetector().detect(df)

    # Expected vs detected signals: (kind, target)
    expected_signals: set[tuple[str, str]] = set()
    if gt.get("has_duplicates"):
        expected_signals.add(("duplicate", "__dataset__"))
    for col in gt.get("missing_columns", []):
        expected_signals.add(("missing", col))
    for col in gt.get("outlier_columns", []):
        expected_signals.add(("outlier", col))
    for col in gt.get("pii_columns", []):
        expected_signals.add(("pii", col))

    detected_signals: set[tuple[str, str]] = set()
    if prof_report.duplicates.has_duplicates:
        detected_signals.add(("duplicate", "__dataset__"))
    for cp in prof_report.columns:
        if cp.missing_count > 0:
            detected_signals.add(("missing", cp.name))
        if cp.pii_detected:
            detected_signals.add(("pii", cp.name))
    for ar in anom_report.column_reports:
        if ar.outlier_count > 0:
            detected_signals.add(("outlier", ar.column_name))

    # Universe of possible signals across columns + duplicate check
    all_universe: set[tuple[str, str]] = {("duplicate", "__dataset__")}
    for col in df.columns:
        for kind in ("missing", "outlier", "pii"):
            all_universe.add((kind, str(col)))

    tp = len(expected_signals & detected_signals)
    fp = len(detected_signals - expected_signals)
    fn = len(expected_signals - detected_signals)
    tn = max(0, len(all_universe - (expected_signals | detected_signals)))

    prec, rec, f1, fpr = _safe_prf(tp, fp, fn, tn)
    return {
        "profiler_report": prof_report.model_dump(),
        "schema_report": schema_report.model_dump(),
        "anomaly_report": anom_report.model_dump(),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": prec,
        "recall": rec,
        "f1": f1,
        "fpr": fpr,
        "false_positives": sorted([f"{k}:{v}" for k, v in (detected_signals - expected_signals)]),
        "missed": sorted([f"{k}:{v}" for k, v in (expected_signals - detected_signals)]),
    }


def _evaluate_llm_case(
    df: pd.DataFrame,
    prof_dict: dict[str, Any],
    schema_dict: dict[str, Any],
    anom_dict: dict[str, Any],
    gt: dict[str, Any],
    strategist: StrategistAgent,
    *,
    consistency_repeats: int = 2,
) -> dict[str, Any]:
    col_types = {c["name"]: c["inferred_type"] for c in prof_dict.get("columns", [])}
    validator = StrategyValidator(
        known_columns={str(c) for c in df.columns},
        column_types=col_types,
        total_row_count=len(df),
        thresholds=SafetyThresholds(max_row_drop_percentage=30.0, max_column_drop_count=3),
    )

    runs: list[CleaningStrategy] = []
    json_ok_count = 0
    for _ in range(consistency_repeats):
        strat = strategist.generate_strategy(prof_dict, schema_dict, anom_dict)
        if strat.status != "error":
            json_ok_count += 1
        runs.append(strat)

    primary = runs[0]
    validated = validator.validate(primary)
    known_cols = {str(c) for c in df.columns}
    clean_cols = set(gt.get("clean_columns", []))

    proposed_actions = primary.actions
    total_proposed = len(proposed_actions)
    hallucinated = sum(1 for a in proposed_actions if a.column not in known_cols)
    unnecessary_on_clean = sum(
        1
        for a in proposed_actions
        if a.column in clean_cols and a.action.value != "remove_duplicates"
    )

    expected_recs = gt.get("expected_recommendations", [])
    matched_expected = 0
    for exp in expected_recs:
        ec = exp["column"]
        acceptable = set(exp["acceptable_actions"])
        if any(a.column == ec and a.action.value in acceptable for a in proposed_actions):
            matched_expected += 1

    # Precision/Recall of recommendations
    if not expected_recs:
        rec_prec = 1.0 if total_proposed == 0 else 0.0
        rec_rec = 1.0
    else:
        matched_proposed = sum(
            1
            for a in proposed_actions
            if any(
                a.column == e["column"] and a.action.value in set(e["acceptable_actions"])
                for e in expected_recs
            )
        )
        rec_prec = matched_proposed / total_proposed if total_proposed > 0 else 0.0
        rec_rec = matched_expected / len(expected_recs)
    rec_f1 = (2 * rec_prec * rec_rec / (rec_prec + rec_rec)) if (rec_prec + rec_rec) > 0 else 0.0

    # Consistency across repeated runs (Jaccard of (column, action) pairs)
    if len(runs) >= 2:
        s0 = {(a.column, a.action.value) for a in runs[0].actions}
        s1 = {(a.column, a.action.value) for a in runs[1].actions}
        consistency = 1.0 if (not s0 and not s1) else (len(s0 & s1) / max(len(s0 | s1), 1))
    else:
        consistency = 1.0

    unsafe_count = len(validated.violations)
    return {
        "strategy": primary,
        "validated": validated,
        "json_compliant": json_ok_count == consistency_repeats,
        "json_compliance_rate": round(json_ok_count / max(consistency_repeats, 1), 4),
        "total_proposed": total_proposed,
        "hallucinated_columns": hallucinated,
        "hallucination_rate": round(hallucinated / max(total_proposed, 1), 4)
        if total_proposed
        else 0.0,
        "unsafe_violations": unsafe_count,
        "unsafe_rate": round(unsafe_count / max(total_proposed, 1), 4) if total_proposed else 0.0,
        "unnecessary_on_clean": unnecessary_on_clean,
        "recommendation_precision": round(rec_prec, 4),
        "recommendation_recall": round(rec_rec, 4),
        "recommendation_f1": round(rec_f1, 4),
        "consistency_score": round(consistency, 4),
    }


def _evaluate_transform_and_quality(
    df: pd.DataFrame,
    validated_strategy: Any,
    gt: dict[str, Any],
) -> dict[str, Any]:
    df_snapshot = df.copy(deep=True)
    executor = ExecutorAgent()
    cleaned_df, exec_res = executor.execute(df, validated_strategy)

    # 1. Verify source immutability strictly
    immutability_ok = df.equals(df_snapshot)

    expected_after = gt.get("expected_after", {})
    exp_rows = expected_after.get("row_count")
    row_integrity_ok = True if exp_rows is None else (len(cleaned_df) == int(exp_rows))
    missing_after = int(cleaned_df.isna().sum().sum())
    dups_after = int(cleaned_df.duplicated().sum())

    max_miss = expected_after.get("max_missing_after")
    max_dups = expected_after.get("max_duplicates_after")
    missing_ok = True if max_miss is None else (missing_after <= int(max_miss))
    dups_ok = True if max_dups is None else (dups_after <= int(max_dups))

    # 2. Output Quality heuristic assessment
    q_report = QualityAssessor().assess(df, cleaned_df)

    passed = bool(
        immutability_ok
        and exec_res.failed_actions == 0
        and row_integrity_ok
        and missing_ok
        and dups_ok
    )

    return {
        "passed": passed,
        "immutability_ok": immutability_ok,
        "row_integrity_ok": row_integrity_ok,
        "missing_ok": missing_ok,
        "dups_ok": dups_ok,
        "rows_before": len(df),
        "rows_after": len(cleaned_df),
        "missing_after": missing_after,
        "duplicates_after": dups_after,
        "failed_actions": exec_res.failed_actions,
        "quality_score_before": q_report.quality_score_before,
        "quality_score_after": q_report.quality_score_after,
        "quality_improvement": q_report.improvement,
        "quality_note": "Composite hygiene metric (25% missing, 15% uniqueness, 20% schema, 15% outliers, 25% retention); ground-truth correctness verified separately via row/missing/duplicate assertions.",
    }


def run_benchmark_suite(
    db: Session | None = None,
    *,
    provider: BaseLLMProvider | None = None,
    provider_mode: str = "deterministic_mock",
    model_name: str | None = None,
    triggered_by: str = "system",
    benchmark_path: Path | None = None,
    save_snapshot: bool = True,
) -> dict[str, Any]:
    """Run all ground-truth evaluation cases, detect regressions vs prior run, and persist results."""
    suite = load_benchmark_suite(benchmark_path)
    cases = suite.get("cases", [])
    resolved_model = model_name or os.getenv("LLM_MODEL_NAME", "qwen3:4b")
    cfg = StrategistConfig(
        provider="mock" if provider_mode == "deterministic_mock" else "ollama",
        model_name=resolved_model,
        endpoint_url=os.getenv("LLM_PROVIDER_URL", "http://localhost:11434/api/generate"),
        timeout_seconds=float(os.getenv("LLM_TIMEOUT_SECONDS", "120.0")),
        max_retries=2,
        temperature=0.1,
    )
    active_provider = provider or (
        DeterministicBenchmarkProvider(cfg)
        if provider_mode == "deterministic_mock"
        else OllamaProvider(cfg)
    )
    strategist = StrategistAgent(config=cfg, provider=active_provider)

    t0 = time.perf_counter()
    total_tp = total_fp = total_fn = total_tn = 0
    llm_json_ok = 0
    llm_hallucinated = 0
    llm_unsafe = 0
    llm_total_actions = 0
    llm_f1s: list[float] = []
    llm_consistencies: list[float] = []
    transform_passes = 0
    quality_improvements: list[float] = []
    case_results: list[dict[str, Any]] = []

    for case in cases:
        df = pd.DataFrame(case["rows"])
        gt = case["ground_truth"]

        prof_eval = _evaluate_profiling_case(df, gt)
        total_tp += prof_eval["tp"]
        total_fp += prof_eval["fp"]
        total_fn += prof_eval["fn"]
        total_tn += prof_eval["tn"]

        llm_eval = _evaluate_llm_case(
            df,
            prof_eval["profiler_report"],
            prof_eval["schema_report"],
            prof_eval["anomaly_report"],
            gt,
            strategist,
            consistency_repeats=2,
        )
        if llm_eval["json_compliant"]:
            llm_json_ok += 1
        llm_hallucinated += llm_eval["hallucinated_columns"]
        llm_unsafe += llm_eval["unsafe_violations"]
        llm_total_actions += max(llm_eval["total_proposed"], 1)
        llm_f1s.append(llm_eval["recommendation_f1"])
        llm_consistencies.append(llm_eval["consistency_score"])

        validated = llm_eval["validated"]
        if validated.is_valid:
            tx_eval = _evaluate_transform_and_quality(df, validated, gt)
        else:
            tx_eval = {
                "passed": False,
                "error": "Validated strategy rejected due to policy violations.",
                "quality_score_before": 0.0,
                "quality_score_after": 0.0,
                "quality_improvement": 0.0,
            }

        if tx_eval["passed"]:
            transform_passes += 1
        quality_improvements.append(float(tx_eval.get("quality_improvement", 0.0)))

        case_results.append(
            {
                "case_id": case["case_id"],
                "domain": case["domain"],
                "profiling": {
                    k: prof_eval[k]
                    for k in ("precision", "recall", "f1", "fpr", "false_positives", "missed")
                },
                "llm": {
                    k: llm_eval[k]
                    for k in (
                        "json_compliant",
                        "hallucinated_columns",
                        "unsafe_violations",
                        "recommendation_precision",
                        "recommendation_recall",
                        "recommendation_f1",
                        "consistency_score",
                    )
                },
                "transformation_and_quality": tx_eval,
            }
        )

    p_prec, p_rec, p_f1, p_fpr = _safe_prf(total_tp, total_fp, total_fn, total_tn)
    n_cases = max(len(cases), 1)
    summary_metrics = {
        "profiling_precision": p_prec,
        "profiling_recall": p_rec,
        "profiling_f1": p_f1,
        "profiling_fpr": p_fpr,
        "llm_json_compliance_rate": round(llm_json_ok / n_cases, 4),
        "llm_hallucination_rate": round(llm_hallucinated / max(llm_total_actions, 1), 4),
        "llm_unsafe_suggestion_rate": round(llm_unsafe / max(llm_total_actions, 1), 4),
        "llm_recommendation_f1": round(sum(llm_f1s) / n_cases, 4),
        "llm_consistency_score": round(sum(llm_consistencies) / n_cases, 4),
        "transform_pass_rate": round(transform_passes / n_cases, 4),
        "quality_avg_improvement": round(sum(quality_improvements) / n_cases, 2),
    }

    # Regression detection against most recent EvaluationRun in DB (if present)
    regression_reasons: list[str] = []
    if db is not None:
        prev = (
            db.query(EvaluationRun)
            .filter(EvaluationRun.provider_mode == provider_mode)
            .order_by(EvaluationRun.created_at.desc())
            .first()
        )
        if prev is not None:
            if summary_metrics["profiling_f1"] < (prev.profiling_f1 - 0.03):
                regression_reasons.append(
                    f"Profiling F1 dropped from {prev.profiling_f1:.3f} to {summary_metrics['profiling_f1']:.3f}."
                )
            if summary_metrics["llm_recommendation_f1"] < (prev.llm_recommendation_f1 - 0.05):
                regression_reasons.append(
                    f"LLM recommendation F1 dropped from {prev.llm_recommendation_f1:.3f} to {summary_metrics['llm_recommendation_f1']:.3f}."
                )
            if summary_metrics["transform_pass_rate"] < (prev.transform_pass_rate - 0.05):
                regression_reasons.append(
                    f"Transformation pass rate dropped from {prev.transform_pass_rate:.3f} to {summary_metrics['transform_pass_rate']:.3f}."
                )
            if summary_metrics["llm_hallucination_rate"] > (prev.llm_hallucination_rate + 0.02):
                regression_reasons.append(
                    f"LLM hallucination rate increased from {prev.llm_hallucination_rate:.3f} to {summary_metrics['llm_hallucination_rate']:.3f}."
                )

    run_id = str(uuid.uuid4())
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    payload = {
        "run_id": run_id,
        "benchmark_version": suite.get("benchmark_version", "1.0.0"),
        "prompt_version": PROMPT_VERSION,
        "model_name": resolved_model,
        "provider_mode": provider_mode,
        "duration_ms": elapsed_ms,
        "case_count": len(cases),
        "metrics": summary_metrics,
        "regression_detected": len(regression_reasons) > 0,
        "regression_reasons": regression_reasons,
        "cases": case_results,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }

    if db is not None:
        row = EvaluationRun(
            run_id=run_id,
            benchmark_version=payload["benchmark_version"],
            prompt_version=PROMPT_VERSION,
            model_name=resolved_model,
            provider_mode=provider_mode,
            **summary_metrics,
            regression_detected=payload["regression_detected"],
            regression_reasons=regression_reasons,
            details_json={"cases": case_results, "duration_ms": elapsed_ms},
            triggered_by=triggered_by,
        )
        db.add(row)
        db.commit()

    if save_snapshot:
        EVAL_SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
        snap = (
            EVAL_SNAPSHOT_DIR
            / f"eval_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{run_id[:8]}.json"
        )
        snap.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    return payload
