"""evals/metrics/structural.py is pure logic (no LLM) — worth fast unit tests
alongside the rest of the suite, distinct from the slow/costly evals/run_evals.py."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.core.schemas import Complexity, Plan, PlanMetadata, Requirement, Task
from evals.metrics.structural import evaluate_structural


def make_plan(tasks, requirements=None):
    return Plan(
        metadata=PlanMetadata(pdf_sha256="x", pdf_filename="f.pdf", model="m", prompt_versions={}),
        requirements=requirements or [],
        tasks=tasks,
    )


def test_fully_covered_plan_passes():
    reqs = [Requirement(id="REQ-1", text="do a thing")]
    tasks = [
        Task(id="T-1", title="t", description="d", complexity=Complexity.S, order=1, source_requirement_ids=["REQ-1"])
    ]
    report = evaluate_structural(make_plan(tasks, reqs))
    assert report.requirement_coverage == 1.0
    assert report.pass_


def test_uncovered_requirement_lowers_coverage_and_fails():
    reqs = [Requirement(id="REQ-1", text="a"), Requirement(id="REQ-2", text="b")]
    tasks = [Task(id="T-1", title="t", description="d", complexity=Complexity.S, order=1, source_requirement_ids=["REQ-1"])]
    report = evaluate_structural(make_plan(tasks, reqs))
    assert report.requirement_coverage == 0.5
    assert not report.pass_


def test_order_violating_dependency_fails_topological_check():
    # A depends on B, but is placed BEFORE B in the order — invalid.
    tasks = [
        Task(id="A", title="a", description="d", complexity=Complexity.S, order=1, dependencies=["B"]),
        Task(id="B", title="b", description="d", complexity=Complexity.S, order=2),
    ]
    report = evaluate_structural(make_plan(tasks))
    assert not report.order_is_valid_topological_sort
    assert not report.pass_


def test_empty_title_fails_completeness_check():
    tasks = [Task(id="A", title="  ", description="d", complexity=Complexity.S, order=1)]
    report = evaluate_structural(make_plan(tasks))
    assert not report.all_tasks_have_title_and_description
