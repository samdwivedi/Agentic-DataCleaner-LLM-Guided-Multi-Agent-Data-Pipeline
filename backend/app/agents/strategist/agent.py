"""
Strategist Engine
─────────────────
The main orchestration layer for the LLM Strategist Agent.
Injects reports, calls the provider, and robustly parses the output into
a strict Pydantic CleaningStrategy.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any

from app.agents.strategist.prompts import (
    PROMPT_VERSION,
    STRATEGIST_SYSTEM_PROMPT,
    build_strategist_prompt,
)
from app.llm.providers import BaseLLMProvider, OllamaProvider
from app.models.strategy import CleaningStrategy, StrategistConfig
from pydantic import ValidationError

logger = logging.getLogger(__name__)


class StrategistAgent:
    """Orchestrates LLM calls to generate cleaning strategies."""

    def __init__(
        self, config: StrategistConfig | None = None, provider: BaseLLMProvider | None = None
    ):
        self.config = config or StrategistConfig()
        # Default to OllamaProvider if not injected
        self.provider = provider or OllamaProvider(self.config)
        self.last_attempts: list[dict[str, Any]] = []

    def generate_strategy(
        self,
        profiler_report_dict: dict[str, Any],
        schema_report_dict: dict[str, Any],
        anomaly_report_dict: dict[str, Any],
        user_config: dict[str, Any] | None = None,
    ) -> CleaningStrategy:
        """
        Takes deterministic reports (dicts), sends them to the LLM, and
        returns a strongly-typed CleaningStrategy.

        Parameters
        ----------
        profiler_report_dict : dict
            Serialized ProfilerReport.
        schema_report_dict : dict
            Serialized SchemaReport.
        anomaly_report_dict : dict
            Serialized AnomalyReport.
        user_config : dict, optional
            Optional user-provided preferences (e.g. preferred actions).
        """
        logger.info(
            "StrategistAgent starting (prompt v%s, model=%s, provider=%s)",
            PROMPT_VERSION,
            self.config.model_name,
            self.config.provider,
        )

        # 1. Prepare reports — serialize to compact JSON strings (safely converting NumPy scalars)
        def _json_default(obj: Any) -> Any:
            if hasattr(obj, "item"):
                return obj.item()
            return str(obj)

        prof_json = json.dumps(profiler_report_dict, separators=(",", ":"), default=_json_default)
        schem_json = json.dumps(schema_report_dict, separators=(",", ":"), default=_json_default)
        anom_json = json.dumps(anomaly_report_dict, separators=(",", ":"), default=_json_default)
        user_cfg_json = (
            json.dumps(user_config, separators=(",", ":"), default=_json_default)
            if user_config
            else None
        )

        user_prompt = build_strategist_prompt(prof_json, schem_json, anom_json, user_cfg_json)
        self.last_attempts = []

        # 2. Retry loop
        for attempt in range(1, self.config.max_retries + 1):
            t0 = time.perf_counter()
            try:
                logger.info(
                    "Strategist calling LLM (attempt %d/%d)...", attempt, self.config.max_retries
                )

                raw_response = self.provider.generate_strategy(
                    system_prompt=STRATEGIST_SYSTEM_PROMPT, user_prompt=user_prompt
                )
                usage = getattr(self.provider, "last_usage", {}) or {}
                lat_ms = float(
                    usage.get("latency_ms") or round((time.perf_counter() - t0) * 1000.0, 2)
                )
                p_tok = usage.get("prompt_tokens")
                c_tok = usage.get("completion_tokens")
                est_tok = bool(usage.get("tokens_estimated", p_tok is None))

                # 3. Parse JSON
                try:
                    # The model might include markdown code blocks despite instructions,
                    # so we strip them just in case.
                    clean_response = raw_response.strip()
                    clean_response = clean_response.removeprefix("```json")
                    clean_response = clean_response.removeprefix("```")
                    clean_response = clean_response.removesuffix("```")

                    parsed_json = json.loads(clean_response)
                except json.JSONDecodeError as e:
                    logger.warning("Attempt %d: LLM returned malformed JSON: %s", attempt, str(e))
                    self.last_attempts.append(
                        {
                            "attempt": attempt,
                            "status": "validation_failed",
                            "structured_valid": False,
                            "error_category": "malformed_json",
                            "latency_ms": lat_ms,
                            "prompt_tokens": p_tok,
                            "completion_tokens": c_tok,
                            "tokens_estimated": est_tok,
                        }
                    )
                    continue  # Try again

                # 4. Validate with Pydantic
                strategy = CleaningStrategy.model_validate(parsed_json)
                self.last_attempts.append(
                    {
                        "attempt": attempt,
                        "status": "success",
                        "structured_valid": True,
                        "error_category": None,
                        "latency_ms": lat_ms,
                        "prompt_tokens": p_tok,
                        "completion_tokens": c_tok,
                        "tokens_estimated": est_tok,
                    }
                )
                logger.info(
                    "Successfully generated CleaningStrategy with %d actions.",
                    len(strategy.actions),
                )
                return strategy

            except ValidationError as e:
                logger.warning(
                    "Attempt %d: LLM output failed Pydantic validation: %s", attempt, str(e)
                )
                usage = getattr(self.provider, "last_usage", {}) or {}
                self.last_attempts.append(
                    {
                        "attempt": attempt,
                        "status": "validation_failed",
                        "structured_valid": False,
                        "error_category": "schema_validation_failed",
                        "latency_ms": float(
                            usage.get("latency_ms") or round((time.perf_counter() - t0) * 1000.0, 2)
                        ),
                        "prompt_tokens": usage.get("prompt_tokens"),
                        "completion_tokens": usage.get("completion_tokens"),
                        "tokens_estimated": bool(usage.get("tokens_estimated", True)),
                    }
                )
                continue  # Try again

            except RuntimeError as e:
                # Network errors, timeouts. Don't retry these infinitely in a tight loop.
                logger.error("LLM Provider failed: %s", str(e))
                usage = getattr(self.provider, "last_usage", {}) or {}
                err_cat = str(
                    usage.get("error_category")
                    or ("timeout" if "timeout" in str(e).lower() else "provider_error")
                )
                self.last_attempts.append(
                    {
                        "attempt": attempt,
                        "status": "timeout" if "timeout" in err_cat else "error",
                        "structured_valid": False,
                        "error_category": err_cat,
                        "latency_ms": float(
                            usage.get("latency_ms") or round((time.perf_counter() - t0) * 1000.0, 2)
                        ),
                        "prompt_tokens": usage.get("prompt_tokens"),
                        "completion_tokens": usage.get("completion_tokens"),
                        "tokens_estimated": True,
                    }
                )
                break

        # 5. Fallback
        logger.error(
            "Strategist failed to generate a valid strategy after %d attempts. Returning fallback.",
            self.config.max_retries,
        )
        return CleaningStrategy(
            actions=[],
            status="error",
            error_message="Failed to generate valid strategy. Check LLM availability or prompt constraints.",
        )
