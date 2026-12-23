"""
Local CLI Runner for AgenticData Automated Pipeline Evaluation & Regression Suite.

Usage:
    $env:PYTHONPATH="backend"; .venv\\Scripts\\python.exe scripts/run_evaluation.py --mode mock
    $env:PYTHONPATH="backend"; .venv\\Scripts\\python.exe scripts/run_evaluation.py --mode live
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.evaluation.framework import run_benchmark_suite
from app.persistence.database import Base, SessionLocal, engine, ensure_schema_columns


def main() -> int:
    parser = argparse.ArgumentParser(description="Run AgenticData evaluation suite")
    parser.add_argument("--mode", choices=["mock", "live"], default="mock")
    parser.add_argument("--model", default=None)
    args = parser.parse_args()

    Base.metadata.create_all(bind=engine)
    ensure_schema_columns(engine)
    db = SessionLocal()
    try:
        provider_mode = "deterministic_mock" if args.mode == "mock" else "ollama_live"
        result = run_benchmark_suite(
            db,
            provider_mode=provider_mode,
            model_name=args.model,
            triggered_by="cli",
        )
        print(json.dumps(result, indent=2))
        return 1 if result.get("regression_detected") else 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())

