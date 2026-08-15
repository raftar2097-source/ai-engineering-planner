"""Deterministic, no-network LLMClient for unit/integration tests.

Responses are registered per output schema, so each pipeline stage (which calls
generate_structured with a distinct schema type) gets its own canned response,
regardless of prompt content.
"""
from __future__ import annotations

from typing import TypeVar

from pydantic import BaseModel

from app.llm.client import LLMError, LLMUsage, StructuredResponse

T = TypeVar("T", bound=BaseModel)


class FakeLLMClient:
    def __init__(
        self,
        responses: dict[type[BaseModel], BaseModel] | None = None,
        default_usage: LLMUsage | None = None,
    ):
        self.model = "fake/test-model"
        self._responses: dict[type[BaseModel], BaseModel] = dict(responses or {})
        self._default_usage = default_usage or LLMUsage(input_tokens=100, output_tokens=50)
        self.calls: list[tuple[str, type[BaseModel]]] = []

    def register(self, schema: type[T], response: T) -> None:
        self._responses[schema] = response

    def generate_structured(self, prompt: str, schema: type[T], **model_params) -> StructuredResponse[T]:
        self.calls.append((prompt, schema))
        if schema not in self._responses:
            raise LLMError(f"FakeLLMClient has no registered response for {schema.__name__}")
        return StructuredResponse(data=self._responses[schema], usage=self._default_usage)
