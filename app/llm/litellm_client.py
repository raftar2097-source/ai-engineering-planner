"""LLMClient implementation backed by litellm, which routes to ~100 providers
(Anthropic, OpenAI, Gemini, local/Ollama, ...) behind one interface. The model is
chosen entirely by the LLM_MODEL env var (litellm "provider/model" string) — no
code change needed to switch models, which is what makes running evals across
multiple models a one-flag operation.
"""
from __future__ import annotations

import json
import os
import re
from typing import TypeVar

import litellm
from pydantic import BaseModel, ValidationError

from app.llm.client import LLMError, LLMUsage, StructuredResponse
from app.settings import settings

T = TypeVar("T", bound=BaseModel)

_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)


def _strip_fences(text: str) -> str:
    return _FENCE_RE.sub("", text).strip()


def _usage_from_response(response) -> LLMUsage:
    usage = getattr(response, "usage", None)
    if usage is None:
        return LLMUsage()
    return LLMUsage(
        input_tokens=getattr(usage, "prompt_tokens", None),
        output_tokens=getattr(usage, "completion_tokens", None),
    )


class LiteLLMClient:
    def __init__(self, model: str | None = None, max_repair_attempts: int = 2):
        self.model = model or os.environ.get("LLM_MODEL", settings.llm_model)
        self.max_repair_attempts = max_repair_attempts

    def generate_structured(self, prompt: str, schema: type[T], **model_params) -> StructuredResponse[T]:
        # 1. Try the provider's native structured-output support first.
        try:
            response = litellm.completion(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                response_format=schema,
                **model_params,
            )
            content = response.choices[0].message.content
            data = schema.model_validate_json(_strip_fences(content))
            return StructuredResponse(data=data, usage=_usage_from_response(response))
        except Exception:
            pass  # provider may not support response_format=<pydantic model>; fall back below.

        # 2. Fallback for providers without native structured output: ask for JSON
        # explicitly, validate, and retry with the error fed back on failure.
        schema_json = json.dumps(schema.model_json_schema())
        current_prompt = (
            f"{prompt}\n\n"
            "Respond with ONLY valid JSON matching this JSON schema — no markdown "
            f"fences, no commentary:\n{schema_json}"
        )
        last_error: Exception | None = None
        for _ in range(self.max_repair_attempts):
            response = litellm.completion(
                model=self.model,
                messages=[{"role": "user", "content": current_prompt}],
                **model_params,
            )
            content = _strip_fences(response.choices[0].message.content or "")
            try:
                data = schema.model_validate_json(content)
                return StructuredResponse(data=data, usage=_usage_from_response(response))
            except (ValidationError, json.JSONDecodeError) as exc:
                last_error = exc
                current_prompt = (
                    f"{prompt}\n\nYour previous response failed schema validation:\n{exc}\n\n"
                    f"Previous response was:\n{content}\n\n"
                    f"Return ONLY valid JSON matching this schema:\n{schema_json}"
                )

        raise LLMError(
            f"Model '{self.model}' failed to produce output matching {schema.__name__} "
            f"after {self.max_repair_attempts} attempts: {last_error}"
        )
