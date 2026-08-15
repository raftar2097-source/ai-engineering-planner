"""Requirements -> engineering tasks (title, description, dependencies, complexity).

Deliberately NOT chunked like requirement extraction: task breakdown needs a
holistic view of all requirements at once to produce sensible cross-cutting
dependencies (e.g. "auth task" as a dependency of several feature tasks).
"""
from __future__ import annotations

import json

from app.core.schemas import LLMCallRecord, Requirement, Task, TaskList
from app.llm.client import LLMClient
from app.prompts.schema import PromptRegistry


def generate_tasks(
    requirements: list[Requirement], llm: LLMClient, registry: PromptRegistry, call_log: list[LLMCallRecord]
) -> list[Task]:
    prompt_template = registry.get("generate_tasks")
    requirements_json = json.dumps([r.model_dump() for r in requirements], indent=2)
    prompt = prompt_template.render(requirements_json=requirements_json)
    response = llm.generate_structured(prompt, TaskList, **prompt_template.model_params)
    call_log.append(
        LLMCallRecord(
            stage=prompt_template.id,
            prompt=prompt,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
        )
    )
    return response.data.tasks
