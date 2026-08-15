from app.core.ordering import order_tasks
from app.core.schemas import Complexity, Task


def make_task(id_, deps=None):
    return Task(id=id_, title=id_, description="d", dependencies=deps or [], complexity=Complexity.S)


def test_linear_chain_orders_correctly():
    tasks = [make_task("A"), make_task("B", ["A"]), make_task("C", ["B"])]
    ordered, warnings = order_tasks(tasks)
    assert [t.id for t in ordered] == ["A", "B", "C"]
    assert [t.order for t in ordered] == [1, 2, 3]
    assert warnings == []


def test_independent_tasks_keep_declared_order():
    tasks = [make_task("A"), make_task("B"), make_task("C")]
    ordered, warnings = order_tasks(tasks)
    assert [t.id for t in ordered] == ["A", "B", "C"]
    assert warnings == []


def test_diamond_dependency_respects_all_parents():
    # D depends on both B and C, which both depend on A.
    tasks = [make_task("A"), make_task("B", ["A"]), make_task("C", ["A"]), make_task("D", ["B", "C"])]
    ordered, warnings = order_tasks(tasks)
    order_map = {t.id: t.order for t in ordered}
    assert order_map["A"] < order_map["B"]
    assert order_map["A"] < order_map["C"]
    assert order_map["B"] < order_map["D"]
    assert order_map["C"] < order_map["D"]
    assert warnings == []


def test_cycle_is_detected_and_flagged_not_dropped():
    tasks = [make_task("A", ["B"]), make_task("B", ["A"])]
    ordered, warnings = order_tasks(tasks)
    assert {t.id for t in ordered} == {"A", "B"}  # nothing silently dropped
    assert any(w.code == "dependency_cycle" for w in warnings)


def test_dangling_dependency_is_dropped_and_flagged():
    tasks = [make_task("A", ["NOPE-999"])]
    ordered, warnings = order_tasks(tasks)
    assert ordered[0].dependencies == []
    assert any(w.code == "dangling_dependency" for w in warnings)


def test_self_dependency_is_dropped_and_flagged():
    tasks = [make_task("A", ["A"])]
    ordered, warnings = order_tasks(tasks)
    assert ordered[0].dependencies == []
    assert any(w.code == "self_dependency" for w in warnings)
