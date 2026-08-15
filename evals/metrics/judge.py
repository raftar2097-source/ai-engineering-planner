"""LLM-as-judge scoring of plan quality against a golden PRD's reference checklist.

The judge model is independent of the model under test (see EVAL_JUDGE_MODEL in
settings) and is pinned so a candidate model never grades its own homework when
comparing multiple models. This is a judgment call, not a deterministic check —
treat it as a quality signal, not a pass/fail gate on its own (pair with
structural.py for the hard gate).
"""
from __future__ import annotations

from pydantic import BaseModel, Field

from app.core.schemas import Plan
from app.llm.client import LLMClient


class JudgeScore(BaseModel):
    requirement_completeness: int = Field(ge=1, le=5, description="Does the extracted requirement list cover the reference checklist?")
    no_fabrication: int = Field(ge=1, le=5, description="5 = no invented requirements/specifics beyond what the PRD states; 1 = heavy fabrication")
    task_granularity: int = Field(ge=1, le=5, description="Are tasks sensibly scoped (not too coarse, not needlessly fragmented)?")
    dependency_plausibility: int = Field(ge=1, le=5, description="Do the stated dependencies reflect real build-order constraints?")
    agent_prompt_actionability: int = Field(ge=1, le=5, description="Could a coding agent act on the generated prompts with no follow-up questions?")
    rationale: str = Field(description="2-4 sentences justifying the scores, calling out anything specific")

    @property
    def average(self) -> float:
        vals = [
            self.requirement_completeness,
            self.no_fabrication,
            self.task_granularity,
            self.dependency_plausibility,
            self.agent_prompt_actionability,
        ]
        return round(sum(vals) / len(vals), 2)


_JUDGE_PROMPT = """\
You are grading the output of an AI system that converts a PRD into an engineering
plan (requirements -> tasks -> dependencies -> complexity -> agent prompts).

REFERENCE CHECKLIST for this PRD (human-authored, for grading only — the system
under test never saw this):
{reference_yaml}

SYSTEM OUTPUT TO GRADE (JSON):
{plan_json}

Score each dimension 1-5 per the schema. Be specific in the rationale — name
requirements that were missed or fabricated, and tasks whose dependencies look
wrong, if any. A PRD that is deliberately vague should NOT be penalized for low
requirement_completeness if the reference notes say so; instead weight
no_fabrication heavily for such cases.
"""


def judge_plan(plan: Plan, reference_yaml_text: str, llm: LLMClient) -> JudgeScore:
    # Exclude metadata/llm_calls: the judge grades plan content, not the internal
    # call trace (which would also double the token count of the judge prompt itself).
    plan_json = plan.model_dump_json(indent=2, exclude={"metadata", "llm_calls"})
    prompt = _JUDGE_PROMPT.format(reference_yaml=reference_yaml_text, plan_json=plan_json)
    return llm.generate_structured(prompt, JudgeScore, temperature=0.0).data
