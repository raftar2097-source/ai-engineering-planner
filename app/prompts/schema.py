"""Schema-validated prompt storage.

Prompts are versioned, structured artifacts (YAML), not inline strings buried in
code. This makes them: (1) independently reviewable — PROMPTS.md is generated
straight from these files so it can't drift from what actually runs, (2) part of
the cache key via `version`, and (3) fail-fast at startup if malformed, instead of
breaking mid-request.
"""
from __future__ import annotations

from pathlib import Path

import yaml
from jinja2 import Environment, StrictUndefined
from pydantic import BaseModel, Field

PROMPTS_DIR = Path(__file__).parent


class PromptTemplate(BaseModel):
    id: str
    version: str
    description: str
    template: str
    input_variables: list[str] = Field(default_factory=list)
    output_schema: str = Field(
        description="Name of the app.core.schemas model this prompt's output must validate against"
    )
    model_params: dict = Field(default_factory=dict)

    def render(self, **kwargs) -> str:
        missing = set(self.input_variables) - kwargs.keys()
        if missing:
            raise ValueError(f"Prompt '{self.id}' missing variables: {missing}")
        env = Environment(undefined=StrictUndefined)
        return env.from_string(self.template).render(**kwargs)


class PromptRegistry:
    """Loads and validates every *.yaml prompt file in this directory at construction
    time, so a malformed prompt fails fast on startup rather than on first use."""

    def __init__(self, directory: str | Path = PROMPTS_DIR):
        self._prompts: dict[str, PromptTemplate] = {}
        for path in sorted(Path(directory).glob("*.yaml")):
            raw = yaml.safe_load(path.read_text())
            prompt = PromptTemplate.model_validate(raw)
            if prompt.id in self._prompts:
                raise ValueError(f"Duplicate prompt id '{prompt.id}' in {path}")
            self._prompts[prompt.id] = prompt

    def get(self, prompt_id: str) -> PromptTemplate:
        try:
            return self._prompts[prompt_id]
        except KeyError:
            raise KeyError(
                f"Unknown prompt id '{prompt_id}'. Available: {sorted(self._prompts)}"
            ) from None

    def versions(self) -> dict[str, str]:
        """id -> version, for folding into the plan cache key."""
        return {pid: p.version for pid, p in self._prompts.items()}

    def all(self) -> list[PromptTemplate]:
        return list(self._prompts.values())


registry = PromptRegistry()
