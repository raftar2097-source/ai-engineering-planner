"""Single orchestration point for the whole PRD -> Plan pipeline.

Both the FastAPI endpoint and the CLI call PlanService.generate_plan() — neither
has to know about validation, hashing, caching, or the individual pipeline stages.
"""
from __future__ import annotations

from app.core.caching import PlanCache, compute_cache_key, get_default_cache, hash_pdf
from app.core.ordering import order_tasks
from app.core.pdf_extractor import extract_text
from app.core.prompt_generator import generate_agent_prompts
from app.core.requirement_extractor import extract_requirements
from app.core.schemas import LLMCallRecord, Plan, PlanMetadata
from app.core.task_planner import generate_tasks
from app.core.validation import validate_pdf
from app.llm.client import LLMClient
from app.prompts.schema import PromptRegistry, registry as default_registry


class PlanService:
    def __init__(
        self,
        llm: LLMClient,
        cache: PlanCache | None = None,
        prompt_registry: PromptRegistry = default_registry,
        include_agent_prompts: bool = True,
    ):
        self.llm = llm
        self.cache = cache if cache is not None else get_default_cache()
        self.registry = prompt_registry
        self.include_agent_prompts = include_agent_prompts

    def generate_plan(self, pdf_bytes: bytes, filename: str = "prd.pdf") -> Plan:
        validate_pdf(pdf_bytes, filename)

        model = getattr(self.llm, "model", "unknown")
        prompt_versions = self.registry.versions()
        cache_key = compute_cache_key(pdf_bytes, model, prompt_versions)

        cached = self.cache.get(cache_key)
        if cached is not None:
            return cached.model_copy(update={"metadata": cached.metadata.model_copy(update={"cache_hit": True})})

        call_log: list[LLMCallRecord] = []

        prd_text = extract_text(pdf_bytes, filename)
        requirements = extract_requirements(prd_text, self.llm, self.registry, call_log)
        tasks = generate_tasks(requirements, self.llm, self.registry, call_log)
        ordered_tasks, warnings = order_tasks(tasks)

        if self.include_agent_prompts:
            ordered_tasks = generate_agent_prompts(ordered_tasks, self.llm, self.registry, call_log)

        plan = Plan(
            metadata=PlanMetadata(
                pdf_sha256=hash_pdf(pdf_bytes),
                pdf_filename=filename,
                model=model,
                prompt_versions=prompt_versions,
                cache_hit=False,
            ),
            requirements=requirements,
            tasks=ordered_tasks,
            warnings=warnings,
            llm_calls=call_log,
        )

        self.cache.set(cache_key, plan)
        return plan
