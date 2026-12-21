"""Centralized Gemini Flash client with structured JSON output, retries, and token accounting."""

import json
import logging
import time
from dataclasses import dataclass, field
from typing import Any

from django.conf import settings

from apps.recruitment_ai.prompts import PROMPT_VERSION
from apps.recruitment_ai.prompts.system_prompt import SYSTEM_PROMPT

logger = logging.getLogger(__name__)

# Approximate Gemini 2.5 Flash pricing per 1M tokens (USD) for cost estimation
FLASH_INPUT_COST_PER_M = 0.15
FLASH_OUTPUT_COST_PER_M = 0.60


@dataclass
class GeminiCallResult:
    text: str
    parsed_json: dict[str, Any] | list[Any] | None = None
    model_name: str = ""
    prompt_version: str = PROMPT_VERSION
    prompt_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    estimated_cost_usd: float = 0.0
    used_fallback: bool = False
    usage_dict: dict[str, Any] = field(default_factory=dict)


class GeminiClientService:
    """Wraps google-genai SDK calls with JSON parsing, retry handling, and token logging."""

    MAX_RETRIES = 2
    TIMEOUT_SECONDS = 45

    @staticmethod
    def is_configured() -> bool:
        return bool(getattr(settings, "GEMINI_API_KEY", "").strip())

    @staticmethod
    def get_model_name() -> str:
        return getattr(settings, "GEMINI_CHAT_MODEL", "gemini-2.5-flash").strip()

    @staticmethod
    def estimate_cost(prompt_tokens: int, output_tokens: int) -> float:
        cost = (prompt_tokens / 1_000_000.0) * FLASH_INPUT_COST_PER_M + (
            output_tokens / 1_000_000.0
        ) * FLASH_OUTPUT_COST_PER_M
        return round(cost, 6)

    @classmethod
    def generate_json(
        cls,
        prompt: str,
        system_instruction: str = SYSTEM_PROMPT,
        temperature: float = 0.1,
    ) -> GeminiCallResult:
        """Call Gemini Flash expecting structured JSON output."""
        return cls._call_gemini(
            prompt=prompt,
            system_instruction=system_instruction,
            expect_json=True,
            temperature=temperature,
        )

    @classmethod
    def generate_text(
        cls,
        prompt: str,
        system_instruction: str = SYSTEM_PROMPT,
        temperature: float = 0.3,
    ) -> GeminiCallResult:
        """Call Gemini Flash for natural-language assistant responses."""
        return cls._call_gemini(
            prompt=prompt,
            system_instruction=system_instruction,
            expect_json=False,
            temperature=temperature,
        )

    @classmethod
    def _call_gemini(
        cls,
        prompt: str,
        system_instruction: str,
        expect_json: bool,
        temperature: float,
    ) -> GeminiCallResult:
        api_key = getattr(settings, "GEMINI_API_KEY", "").strip()
        model_name = cls.get_model_name()
        if not api_key:
            return GeminiCallResult(
                text="",
                parsed_json=None,
                model_name=model_name,
                used_fallback=True,
            )

        from google import genai
        from google.genai import types

        client = genai.Client(
            api_key=api_key,
            # google-genai HttpOptions.timeout is measured in milliseconds
            http_options={"timeout": cls.TIMEOUT_SECONDS * 1000},
        )
        config_kwargs: dict[str, Any] = {
            "system_instruction": system_instruction,
            "temperature": temperature,
        }
        if expect_json:
            config_kwargs["response_mime_type"] = "application/json"
        config = types.GenerateContentConfig(**config_kwargs)

        last_exc: Exception | None = None
        for attempt in range(cls.MAX_RETRIES + 1):
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=config,
                )
                raw_text = (getattr(response, "text", None) or "").strip()
                usage = getattr(response, "usage_metadata", None)
                prompt_tok = int(getattr(usage, "prompt_token_count", 0) or 0)
                output_tok = int(getattr(usage, "candidates_token_count", 0) or 0)
                total_tok = int(
                    getattr(usage, "total_token_count", 0) or (prompt_tok + output_tok)
                )
                cost = cls.estimate_cost(prompt_tok, output_tok)

                parsed = None
                if expect_json and raw_text:
                    cleaned = raw_text
                    if cleaned.startswith("```"):
                        cleaned = cleaned.strip("`")
                        if cleaned.startswith("json"):
                            cleaned = cleaned[4:].strip()
                    parsed = json.loads(cleaned)

                usage_dict = {
                    "model_name": model_name,
                    "prompt_version": PROMPT_VERSION,
                    "prompt_tokens": prompt_tok,
                    "output_tokens": output_tok,
                    "total_tokens": total_tok,
                    "estimated_cost_usd": cost,
                }
                logger.info(
                    "Gemini call model=%s prompt_tokens=%d output_tokens=%d cost_usd=%.6f",
                    model_name,
                    prompt_tok,
                    output_tok,
                    cost,
                )
                return GeminiCallResult(
                    text=raw_text,
                    parsed_json=parsed,
                    model_name=model_name,
                    prompt_tokens=prompt_tok,
                    output_tokens=output_tok,
                    total_tokens=total_tok,
                    estimated_cost_usd=cost,
                    used_fallback=False,
                    usage_dict=usage_dict,
                )
            except Exception as exc:
                last_exc = exc
                logger.warning(
                    "Gemini call attempt %d/%d failed: %s",
                    attempt + 1,
                    cls.MAX_RETRIES + 1,
                    exc,
                )
                if attempt < cls.MAX_RETRIES:
                    time.sleep(1.0 * (attempt + 1))

        logger.error("Gemini call failed after retries: %s", last_exc)
        return GeminiCallResult(
            text="",
            parsed_json=None,
            model_name=model_name,
            used_fallback=True,
        )
