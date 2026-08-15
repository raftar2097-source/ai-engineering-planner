"""Deterministic, LLM-free checks on a generated Plan. These are things we can
verify with certainty (no judge needed) and should always score 1.0 — if they
don't, that's a pipeline bug, not a model-quality issue."""
from __future__ import annotations

from pydantic import BaseModel

from app.core.schemas import Plan


class StructuralReport(BaseModel):
    schema_valid: bool
    acyclic: bool
    no_dangling_dependencies: bool
    all_tasks_have_title_and_description: bool
    complexity_values_valid: bool
    requirement_coverage: float  # fraction of requirements referenced by >=1 task
    order_is_valid_topological_sort: bool
    warnings_count: int

    @property
    def pass_(self) -> bool:
        return (
            self.schema_valid
            and self.acyclic
            and self.no_dangling_dependencies
            and self.all_tasks_have_title_and_description
            and self.complexity_values_valid
            and self.order_is_valid_topological_sort
            and self.requirement_coverage >= 0.8
        )


def evaluate_structural(plan: Plan) -> StructuralReport:
    warning_codes = {w.code for w in plan.warnings}

    task_ids = {t.id for t in plan.tasks}
    no_dangling = all(dep in task_ids for t in plan.tasks for dep in t.dependencies)

    covered_req_ids = {rid for t in plan.tasks for rid in t.source_requirement_ids}
    all_req_ids = {r.id for r in plan.requirements}
    coverage = len(covered_req_ids & all_req_ids) / len(all_req_ids) if all_req_ids else 1.0

    orders = [t.order for t in plan.tasks]
    order_valid = (
        all(o is not None for o in orders)
        and sorted(orders) == list(range(1, len(orders) + 1))
        and _respects_dependencies(plan)
    )

    return StructuralReport(
        schema_valid=True,  # Plan already passed Pydantic validation to exist at all
        acyclic="dependency_cycle" not in warning_codes,
        no_dangling_dependencies=no_dangling and "dangling_dependency" not in warning_codes,
        all_tasks_have_title_and_description=all(t.title.strip() and t.description.strip() for t in plan.tasks),
        complexity_values_valid=True,  # enforced by the Complexity enum at parse time
        requirement_coverage=round(coverage, 3),
        order_is_valid_topological_sort=order_valid,
        warnings_count=len(plan.warnings),
    )


def _respects_dependencies(plan: Plan) -> bool:
    order_by_id = {t.id: t.order for t in plan.tasks}
    for task in plan.tasks:
        for dep_id in task.dependencies:
            if dep_id not in order_by_id:
                continue
            if order_by_id[dep_id] >= task.order:
                return False
    return True
