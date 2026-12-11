"""Critical Path Method (CPM) over the project task graph.

Pure Python: forward pass (early start/finish), backward pass (late
start/finish), total float, and the longest (critical) chain. The graph
itself lives in Relate; this module only needs the task list (id, duration,
predecessors) so it can also be unit-tested without a database.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class TaskCPM:
    id: str
    dur: int
    preds: list[str] = field(default_factory=list)
    es: int = 0  # early start (days from project start)
    ef: int = 0  # early finish
    ls: int = 0  # late start
    lf: int = 0  # late finish
    total_float: int = 0
    is_critical: bool = False


def topo_order(tasks: dict[str, TaskCPM]) -> list[str]:
    """Topological order of task ids (dependencies first). Raises on cycles."""
    order: list[str] = []
    state: dict[str, int] = {}  # 0 unvisited, 1 visiting, 2 done

    def visit(tid: str) -> None:
        s = state.get(tid, 0)
        if s == 2:
            return
        if s == 1:
            raise ValueError(f"cycle in dependencies at {tid}")
        state[tid] = 1
        for p in tasks[tid].preds:
            if p not in tasks:
                raise ValueError(f"task {tid} depends on unknown task {p}")
            visit(p)
        state[tid] = 2
        order.append(tid)

    for tid in tasks:
        visit(tid)
    return order


def compute(tasks: dict[str, TaskCPM]) -> tuple[int, list[TaskCPM]]:
    """Run forward + backward pass. Returns (project_duration_days, tasks).

    Mutates the TaskCPM objects in place.
    """
    order = topo_order(tasks)
    succs: dict[str, list[str]] = {tid: [] for tid in tasks}
    for t in tasks.values():
        for p in t.preds:
            succs[p].append(t.id)

    # Forward pass.
    for tid in order:
        t = tasks[tid]
        t.es = max((tasks[p].ef for p in t.preds), default=0)
        t.ef = t.es + t.dur
    duration = max(t.ef for t in tasks.values())

    # Backward pass.
    for tid in reversed(order):
        t = tasks[tid]
        t.lf = min((tasks[s].ls for s in succs[tid]), default=duration)
        t.ls = t.lf - t.dur
        t.total_float = t.ls - t.es
        t.is_critical = t.total_float == 0
    return duration, list(tasks.values())


def critical_chain(tasks: dict[str, TaskCPM]) -> list[str]:
    """One representative longest chain: walk back from the terminal task.

    At each step pick the critical predecessor with the largest early
    finish; ties prefer delayed/in-progress work, then the lowest id, so
    the answer is deterministic.
    """
    status = {tid: getattr(t, "status", "") for tid, t in tasks.items()}
    # Terminal critical task with the largest early finish (lowest id on ties).
    terminal = sorted(
        (t for t in tasks.values() if t.is_critical),
        key=lambda t: (-t.ef, t.id),
    )[0]
    chain = [terminal.id]
    cur = terminal
    while cur.preds:
        crit_preds = [tasks[p] for p in cur.preds if tasks[p].is_critical]
        if not crit_preds:
            break
        # The predecessor that actually drives this task's early start.
        driving = [p for p in crit_preds if p.ef == cur.es]
        pool = driving if driving else crit_preds
        cur = sorted(
            pool,
            key=lambda p: (
                -p.ef,
                0 if status.get(p.id) in ("delayed", "in-progress") else 1,
                p.id,
            ),
        )[0]
        chain.append(cur.id)
    chain.reverse()
    return chain
