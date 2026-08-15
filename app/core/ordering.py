"""Deterministic implementation-order computation from a task dependency graph.

This is intentionally pure Python with no LLM involvement: an LLM asked to also
output "the order" tends to produce orderings inconsistent with its own stated
dependencies. Instead the model only states dependencies, and we compute the
order here via Kahn's algorithm — which also lets us detect and report cycles
and dangling references instead of silently trusting the model's output.
"""
from __future__ import annotations

from collections import defaultdict, deque

from app.core.schemas import PlanWarning, Task


def order_tasks(tasks: list[Task]) -> tuple[list[Task], list[PlanWarning]]:
    warnings: list[PlanWarning] = []
    task_by_id = {t.id: t for t in tasks}

    # Drop dependencies pointing at task ids that don't exist rather than crashing —
    # the model can hallucinate an id; that's a warning, not a fatal error.
    clean_deps: dict[str, list[str]] = {}
    for task in tasks:
        deps = []
        for dep_id in task.dependencies:
            if dep_id == task.id:
                warnings.append(
                    PlanWarning(
                        code="self_dependency",
                        message=f"{task.id} listed itself as a dependency; ignored.",
                    )
                )
                continue
            if dep_id not in task_by_id:
                warnings.append(
                    PlanWarning(
                        code="dangling_dependency",
                        message=f"{task.id} depends on unknown task '{dep_id}'; ignored.",
                    )
                )
                continue
            deps.append(dep_id)
        clean_deps[task.id] = deps

    in_degree: dict[str, int] = {t.id: 0 for t in tasks}
    dependents: dict[str, list[str]] = defaultdict(list)
    for task_id, deps in clean_deps.items():
        in_degree[task_id] = len(deps)
        for dep_id in deps:
            dependents[dep_id].append(task_id)

    # Stable order among ties: process in original task list order.
    original_order = {t.id: i for i, t in enumerate(tasks)}
    ready = deque(sorted((t.id for t in tasks if in_degree[t.id] == 0), key=original_order.get))

    ordered_ids: list[str] = []
    while ready:
        current = ready.popleft()
        ordered_ids.append(current)
        newly_ready = []
        for dependent_id in dependents[current]:
            in_degree[dependent_id] -= 1
            if in_degree[dependent_id] == 0:
                newly_ready.append(dependent_id)
        for tid in sorted(newly_ready, key=original_order.get):
            ready.append(tid)

    if len(ordered_ids) != len(tasks):
        # A cycle exists among the remaining tasks. Break it by falling back to
        # original declared order for whatever's left, and flag it loudly rather
        # than silently dropping tasks from the plan.
        remaining = [t.id for t in tasks if t.id not in ordered_ids]
        warnings.append(
            PlanWarning(
                code="dependency_cycle",
                message=(
                    "Dependency cycle detected among tasks: "
                    f"{remaining}. Falling back to declared order for these; "
                    "review dependencies manually."
                ),
            )
        )
        ordered_ids.extend(sorted(remaining, key=original_order.get))

    ordered_tasks = []
    for position, task_id in enumerate(ordered_ids, start=1):
        task = task_by_id[task_id].model_copy(
            update={"order": position, "dependencies": clean_deps[task_id]}
        )
        ordered_tasks.append(task)

    return ordered_tasks, warnings
