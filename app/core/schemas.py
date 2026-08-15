"""Domain models for the engineering plan produced from a PRD.

These are the contracts LLM output is validated against (LLMClient.generate_structured
always returns one of these), and what the API/CLI return to callers.
"""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum

from pydantic import BaseModel, Field


class Complexity(str, Enum):
    S = "S"
    M = "M"
    L = "L"


class Requirement(BaseModel):
    id: str = Field(description="Stable short id, e.g. 'REQ-1'")
    text: str = Field(description="The functional requirement, in one sentence")
    category: str = Field(
        default="general",
        description="Rough grouping, e.g. 'auth', 'api', 'data', 'ui'",
    )


class RequirementList(BaseModel):
    """Wrapper so structured-output calls have a single top-level object."""

    requirements: list[Requirement]


class Task(BaseModel):
    id: str = Field(description="Stable short id, e.g. 'TASK-1'")
    title: str
    description: str
    dependencies: list[str] = Field(
        default_factory=list,
        description="IDs of tasks that must be completed before this one",
    )
    complexity: Complexity
    source_requirement_ids: list[str] = Field(
        default_factory=list,
        description="Requirement id(s) this task fulfills, for coverage checks",
    )

    # Populated after LLM generation by the deterministic ordering step —
    # never trust the model to compute this itself.
    order: int | None = None
    agent_prompt: str | None = None


class TaskList(BaseModel):
    tasks: list[Task]


class AgentPrompt(BaseModel):
    task_id: str
    prompt: str


class AgentPromptList(BaseModel):
    prompts: list[AgentPrompt]


class PlanWarning(BaseModel):
    code: str
    message: str


class LLMCallRecord(BaseModel):
    """One real LLM call made while generating this plan: which pipeline stage,
    the fully rendered prompt actually sent (PRD/task content included, not just
    the template), and token usage as reported by the provider."""

    stage: str = Field(description="Prompt id, e.g. 'extract_requirements'")
    prompt: str
    input_tokens: int | None = None
    output_tokens: int | None = None


class PlanMetadata(BaseModel):
    pdf_sha256: str
    pdf_filename: str
    model: str
    prompt_versions: dict[str, str]
    cache_hit: bool = False
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class Plan(BaseModel):
    metadata: PlanMetadata
    requirements: list[Requirement]
    tasks: list[Task]
    warnings: list[PlanWarning] = Field(default_factory=list)
    llm_calls: list[LLMCallRecord] = Field(default_factory=list)
