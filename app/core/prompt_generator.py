"""Bonus: turn each task into a ready-to-paste AI coding agent prompt.

Batched into a single LLM call (all tasks at once) rather than one call per task —
cheaper, faster, and lets the model see the whole task list for context when
writing each prompt.
"""
from __future__ import annotations

import json

from app.core.schemas import AgentPromptList, LLMCallRecord, Task
from app.llm.client import LLMClient
from app.prompts.schema import PromptRegistry


def generate_agent_prompts(
    tasks: list[Task], llm: LLMClient, registry: PromptRegistry, call_log: list[LLMCallRecord]
) -> list[Task]:
    prompt_template = registry.get("generate_agent_prompt")
    tasks_json = json.dumps(
        [t.model_dump(include={"id", "title", "description", "dependencies", "complexity"}) for t in tasks],
        indent=2,
    )
    prompt = prompt_template.render(tasks_json=tasks_json)
    response = llm.generate_structured(prompt, AgentPromptList, **prompt_template.model_params)
    call_log.append(
        LLMCallRecord(
            stage=prompt_template.id,
            prompt=prompt,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
        )
    )

    prompt_by_task_id = {p.task_id: p.prompt for p in response.data.prompts}
    return [
        task.model_copy(update={"agent_prompt": prompt_by_task_id.get(task.id)})
        for task in tasks
    ]
