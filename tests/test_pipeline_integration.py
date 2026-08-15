"""End-to-end pipeline test with FakeLLMClient — no network, no API key, deterministic.

Verifies the wiring (PDF -> requirements -> tasks -> ordering -> agent prompts ->
Plan) and the cache short-circuit, without depending on real model behavior.
"""
from __future__ import annotations

from app.core.caching import FileSystemPlanCache
from app.core.plan_service import PlanService
from app.core.schemas import (
    AgentPrompt,
    AgentPromptList,
    Complexity,
    Requirement,
    RequirementList,
    Task,
    TaskList,
)
from app.llm.fake_client import FakeLLMClient
from tests.conftest import build_minimal_pdf


def make_fake_llm() -> FakeLLMClient:
    fake = FakeLLMClient()
    fake.register(
        RequirementList,
        RequirementList(
            requirements=[
                Requirement(id="REQ-1", text="Users can register an account", category="auth"),
                Requirement(id="REQ-2", text="Users receive a welcome email", category="notifications"),
            ]
        ),
    )
    fake.register(
        TaskList,
        TaskList(
            tasks=[
                Task(
                    id="TASK-1",
                    title="Implement User Registration API",
                    description="Build the registration endpoint.",
                    dependencies=[],
                    complexity=Complexity.M,
                    source_requirement_ids=["REQ-1"],
                ),
                Task(
                    id="TASK-2",
                    title="Send welcome email on registration",
                    description="Trigger email after registration succeeds.",
                    dependencies=["TASK-1"],
                    complexity=Complexity.S,
                    source_requirement_ids=["REQ-2"],
                ),
            ]
        ),
    )
    fake.register(
        AgentPromptList,
        AgentPromptList(
            prompts=[
                AgentPrompt(task_id="TASK-1", prompt="Build a FastAPI endpoint for registration..."),
                AgentPrompt(task_id="TASK-2", prompt="Add a post-registration email hook..."),
            ]
        ),
    )
    return fake


def test_full_pipeline_produces_ordered_plan(tmp_path):
    llm = make_fake_llm()
    llm.model = "fake/test-model"
    cache = FileSystemPlanCache(tmp_path)
    service = PlanService(llm=llm, cache=cache)

    pdf_bytes = build_minimal_pdf(["Users can register an account.", "Users receive a welcome email."])
    plan = service.generate_plan(pdf_bytes, filename="prd.pdf")

    assert len(plan.requirements) == 2
    assert [t.id for t in plan.tasks] == ["TASK-1", "TASK-2"]
    assert [t.order for t in plan.tasks] == [1, 2]
    assert plan.tasks[1].dependencies == ["TASK-1"]
    assert plan.tasks[0].agent_prompt and "FastAPI" in plan.tasks[0].agent_prompt
    assert plan.metadata.cache_hit is False
    assert plan.warnings == []

    # One LLM call recorded per pipeline stage, each with the fully rendered
    # prompt (not just the template) and token usage.
    assert [c.stage for c in plan.llm_calls] == [
        "extract_requirements",
        "generate_tasks",
        "generate_agent_prompt",
    ]
    for call in plan.llm_calls:
        assert call.input_tokens == 100
        assert call.output_tokens == 50
        assert call.prompt  # non-empty rendered prompt
    assert "Users can register an account" in plan.llm_calls[0].prompt


def test_identical_pdf_hits_cache_and_skips_llm_calls(tmp_path):
    llm = make_fake_llm()
    llm.model = "fake/test-model"
    cache = FileSystemPlanCache(tmp_path)
    service = PlanService(llm=llm, cache=cache)

    pdf_bytes = build_minimal_pdf(["Users can register an account.", "Users receive a welcome email."])

    first = service.generate_plan(pdf_bytes, filename="prd.pdf")
    assert first.metadata.cache_hit is False
    calls_after_first_run = len(llm.calls)
    assert calls_after_first_run > 0

    second = service.generate_plan(pdf_bytes, filename="prd.pdf")
    assert second.metadata.cache_hit is True
    assert len(llm.calls) == calls_after_first_run  # no new LLM calls on cache hit
    assert [t.id for t in second.tasks] == [t.id for t in first.tasks]
    # The original prompts/token usage are preserved from the cached run, not lost.
    assert second.llm_calls == first.llm_calls


def test_different_model_bypasses_stale_cache(tmp_path):
    cache = FileSystemPlanCache(tmp_path)
    pdf_bytes = build_minimal_pdf(["Users can register an account."])

    llm_a = make_fake_llm()
    llm_a.model = "fake/model-a"
    PlanService(llm=llm_a, cache=cache).generate_plan(pdf_bytes, filename="prd.pdf")

    llm_b = make_fake_llm()
    llm_b.model = "fake/model-b"
    result = PlanService(llm=llm_b, cache=cache).generate_plan(pdf_bytes, filename="prd.pdf")

    assert result.metadata.cache_hit is False  # different model -> not served from model-a's cache entry
    assert len(llm_b.calls) > 0
