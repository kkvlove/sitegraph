"""Tests for the CPM engine (no database needed)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sitegraph.cpm import TaskCPM, compute, critical_chain, topo_order  # noqa: E402


def test_topo_order():
    tasks = {
        "A": TaskCPM("A", 2, []),
        "B": TaskCPM("B", 3, ["A"]),
        "C": TaskCPM("C", 1, ["A"]),
        "D": TaskCPM("D", 4, ["B", "C"]),
    }
    order = topo_order(tasks)
    assert order.index("A") < order.index("B") < order.index("D")
    assert order.index("A") < order.index("C") < order.index("D")


def test_forward_backward_pass():
    # A(2) -> B(3) -> D(4); A -> C(1) -> D. Longest chain A-B-D = 9.
    tasks = {
        "A": TaskCPM("A", 2, []),
        "B": TaskCPM("B", 3, ["A"]),
        "C": TaskCPM("C", 1, ["A"]),
        "D": TaskCPM("D", 4, ["B", "C"]),
    }
    duration, _ = compute(tasks)
    assert duration == 9
    assert (tasks["A"].es, tasks["A"].ef) == (0, 2)
    assert (tasks["B"].es, tasks["B"].ef) == (2, 5)
    assert (tasks["C"].es, tasks["C"].ef) == (2, 3)
    assert (tasks["D"].es, tasks["D"].ef) == (5, 9)
    # C has 2 days of float; everything else is critical.
    assert tasks["C"].total_float == 2
    assert not tasks["C"].is_critical
    assert tasks["A"].is_critical and tasks["B"].is_critical and tasks["D"].is_critical
    assert tasks["D"].ls == 5 and tasks["C"].ls == 4


def test_critical_chain():
    tasks = {
        "A": TaskCPM("A", 2, []),
        "B": TaskCPM("B", 3, ["A"]),
        "C": TaskCPM("C", 1, ["A"]),
        "D": TaskCPM("D", 4, ["B", "C"]),
    }
    compute(tasks)
    assert critical_chain(tasks) == ["A", "B", "D"]


def test_cycle_raises():
    tasks = {
        "A": TaskCPM("A", 2, ["B"]),
        "B": TaskCPM("B", 3, ["A"]),
    }
    try:
        compute(tasks)
    except ValueError as e:
        assert "cycle" in str(e)
    else:
        raise AssertionError("cycle was not detected")
