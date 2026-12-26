"""
Strategist Providers
────────────────────
LLM Provider abstractions. Allows plugging in different models/APIs
(Ollama, OpenAI, Anthropic, etc.) without altering the strategist logic.
"""

from __future__ import annotations

import json
import logging
import time
from abc import ABC, abstractmethod
from typing import Any

import httpx
from app.models.strategy import ActionRegistry, StrategistConfig
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

logger = logging.getLogger(__name__)

_STRATEGY_JSON_SCHEMA = {
    "type": "object",
    "properties": {
        "actions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "column": {"type": "string"},
                    "action": {
                        "type": "string",
                        "enum": [action.value for action in ActionRegistry],
                    },
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "value": {"type": ["number", "string", "boolean"]},
                            "target_dtype": {"type": "string"},
                            "lower": {"type": "number"},
                            "upper": {"type": "number"},
                        },
                        "additionalProperties": True,
                    },
                    "reason": {"type": "string"},
                    "confidence": {"type": "number"},
                },
                "required": ["column", "action", "parameters", "reason", "confidence"],
            },
        }
    },
    "required": ["actions"],
}


class BaseLLMProvider(ABC):
    """Abstract base class for LLM providers."""

    def __init__(self, config: StrategistConfig):
        self.config = config
        self.last_usage: dict[str, Any] = {}

    @abstractmethod
    def generate_strategy(self, system_prompt: str, user_prompt: str) -> str:
        """
        Sends the prompts to the LLM and returns the raw string response.
        Should handle its own network timeouts and raise exceptions on hard failures.
        """


class OllamaProvider(BaseLLMProvider):
    """Concrete implementation for local Ollama."""

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type((httpx.RequestError, httpx.TimeoutException)),
        reraise=True,
    )
    def generate_strategy(self, system_prompt: str, user_prompt: str) -> str:
        """Call Ollama /api/generate endpoint."""
        model_lower = (self.config.model_name or "").lower()
        temp = self.config.temperature if self.config.temperature > 0 else 0.1
        options = {
            "temperature": temp,
            "repeat_penalty": 1.15,
        }

        payload = {
            "model": self.config.model_name,
            "system": system_prompt,
            "prompt": user_prompt,
            "stream": False,
            "format": _STRATEGY_JSON_SCHEMA,
            "keep_alive": "30m",
            "options": options,
        }
        if "qwen3" in model_lower:
            payload["think"] = False

        t0 = time.perf_counter()
        self.last_usage = {}
        try:
            with httpx.Client(timeout=self.config.timeout_seconds) as client:
                response = client.post(self.config.endpoint_url, json=payload)
                response.raise_for_status()
                data = response.json()
                latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                prompt_tok = data.get("prompt_eval_count")
                comp_tok = data.get("eval_count")
                self.last_usage = {
                    "prompt_tokens": int(prompt_tok) if isinstance(prompt_tok, int) else None,
                    "completion_tokens": int(comp_tok) if isinstance(comp_tok, int) else None,
                    "tokens_estimated": not (
                        isinstance(prompt_tok, int) and isinstance(comp_tok, int)
                    ),
                    "latency_ms": latency_ms,
                    "model_name": self.config.model_name,
                }
                return data.get("response", "")
        except httpx.TimeoutException:
            self.last_usage = {
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                "error_category": "timeout",
            }
            logger.error("Ollama API timed out after %s seconds.", self.config.timeout_seconds)
            raise RuntimeError(f"LLM Provider Timeout ({self.config.timeout_seconds}s)")
        except httpx.HTTPStatusError as e:
            detail = ""
            try:
                detail = e.response.text[:300]
            except Exception:
                pass
            self.last_usage = {
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                "error_category": f"http_{e.response.status_code}",
            }
            logger.error("Ollama API HTTP %s: %s", e.response.status_code, detail)
            raise RuntimeError(f"LLM Provider HTTP {e.response.status_code}: {detail}")
        except httpx.RequestError as e:
            self.last_usage = {
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                "error_category": "network_error",
            }
            logger.error("Ollama API request failed: %s", e)
            raise RuntimeError(f"LLM Provider Request Failed: {e!s}")
        except json.JSONDecodeError:
            self.last_usage = {
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                "error_category": "invalid_json_envelope",
            }
            logger.error("Failed to decode JSON response from Ollama API.")
            raise RuntimeError("LLM Provider returned invalid JSON in API envelope.")
