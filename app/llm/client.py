"""The only interface the domain/core code is allowed to depend on for LLM calls.

Keeping this narrow (one method, in -> validated Pydantic model + usage out) is
what makes the pipeline both model-agnostic (swap the concrete implementation)
and testable (swap in FakeLLMClient, no network, no cost, deterministic).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Generic, Protocol, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class LLMError(Exception):
    """Raised when a model fails to produce schema-valid output after retries."""


@dataclass
class LLMUsage:
    input_tokens: int | None = None
    output_tokens: int | None = None


@dataclass
class StructuredResponse(Generic[T]):
    data: T
    usage: LLMUsage = field(default_factory=LLMUsage)


class LLMClient(Protocol):
    def generate_structured(self, prompt: str, schema: type[T], **model_params) -> StructuredResponse[T]:
        """Send `prompt`, return an instance of `schema` parsed from the model's
        response plus token usage. Implementations are responsible for enforcing
        the schema (natively or via retry/repair) — callers should never see
        malformed output."""
        ...
