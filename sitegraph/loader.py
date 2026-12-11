"""Load the project dataset into a Relate graph store.

Builds (or rebuilds) ``graph.rl`` from ``data/project.json`` and stores the
CPM results (early/late start & finish, total float, critical flag, planned
start date) as properties on each Task node, so every later query reads
them straight from the graph.
"""

from __future__ import annotations

import json
import os
import shutil
from datetime import date, timedelta
from pathlib import Path

import relate

from .cpm import TaskCPM, compute, critical_chain

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "project.json"


def _date(base: date, offset_days: int) -> str:
    return (base + timedelta(days=offset_days)).isoformat()


def load_data(path: Path = DATA) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def build_graph(db_path: str | Path, data: dict | None = None) -> dict:
    """(Re)build the graph store. Returns a summary of what was written."""
    data = data or load_data()
    project = data["project"]
    start = date.fromisoformat(project["start_date"])

    # CPM first: dates and float are stored on the Task nodes.
    cpm_tasks: dict[str, TaskCPM] = {}
    status_of: dict[str, str] = {}
    for t in data["tasks"]:
        cpm_tasks[t["id"]] = TaskCPM(id=t["id"], dur=t["dur"], preds=list(t["depends_on"]))
        status_of[t["id"]] = t["status"]
    duration, _ = compute(cpm_tasks)
    for t in cpm_tasks.values():
        setattr(t, "status", status_of[t.id])
    chain = critical_chain(cpm_tasks)

    # "Today" for the demo = the progress frontier: the latest early finish
    # among tasks already done.
    done_ef = max(
        (cpm_tasks[t["id"]].ef for t in data["tasks"] if t["status"] == "done"),
        default=0,
    )
    as_of = _date(start, done_ef)

    db_path = Path(db_path)
    if db_path.exists():
        if db_path.is_dir():
            shutil.rmtree(db_path)
        else:
            db_path.unlink()

    conn = relate.connect(str(db_path))
    # One transaction for the whole build: a file store fsyncs per
    # autocommit write, which makes ~200 single writes take ~30s.
    conn.autocommit = False
    try:
        conn.execute(
            "CREATE (:Project {name: $name, location: $location, "
            "start_date: $start, duration_days: $dur, as_of: $as_of, "
            "critical_path: $chain})",
            {
                "name": project["name"],
                "location": project["location"],
                "start": project["start_date"],
                "dur": duration,
                "as_of": as_of,
                "chain": ",".join(chain),
            },
        )
        for p in data["phases"]:
            conn.execute(
                "CREATE (:Phase {id: $id, name: $name})",
                {"id": p["id"], "name": p["name"]},
            )
        for t in data["tasks"]:
            c = cpm_tasks[t["id"]]
            conn.execute(
                "CREATE (:Task {id: $id, name: $name, phase: $phase, "
                "dur: $dur, status: $status, es: $es, ef: $ef, ls: $ls, "
                "lf: $lf, total_float: $tf, is_critical: $crit, "
                "planned_start: $ps, planned_finish: $pf})",
                {
                    "id": t["id"],
                    "name": t["name"],
                    "phase": t["phase"],
                    "dur": t["dur"],
                    "status": t["status"],
                    "es": c.es,
                    "ef": c.ef,
                    "ls": c.ls,
                    "lf": c.lf,
                    "tf": c.total_float,
                    "crit": c.is_critical,
                    "ps": _date(start, c.es),
                    "pf": _date(start, c.ef),
                },
            )
        for c in data["crews"]:
            conn.execute(
                "CREATE (:Crew {id: $id, name: $name, size: $size, capacity: $cap})",
                {"id": c["id"], "name": c["name"], "size": c["size"], "cap": c["capacity"]},
            )
        for e in data["equipment"]:
            conn.execute(
                "CREATE (:Equipment {id: $id, name: $name, kind: $kind})",
                {"id": e["id"], "name": e["name"], "kind": e["kind"]},
            )
        for m in data["materials"]:
            conn.execute(
                "CREATE (:Material {id: $id, name: $name, unit: $unit, lead_days: $lead})",
                {"id": m["id"], "name": m["name"], "unit": m["unit"], "lead": m["lead_days"]},
            )
        for r in data["risks"]:
            conn.execute(
                "CREATE (:Risk {id: $id, name: $name, detail: $detail, "
                "likelihood: $lik, impact: $imp})",
                {
                    "id": r["id"],
                    "name": r["name"],
                    "detail": r["detail"],
                    "lik": r["likelihood"],
                    "imp": r["impact"],
                },
            )

        # Relationships.
        for t in data["tasks"]:
            conn.execute(
                "MATCH (a:Task {id: $tid}), (b:Phase {id: $pid}) "
                "CREATE (a)-[:PART_OF]->(b)",
                {"tid": t["id"], "pid": t["phase"]},
            )
            conn.execute(
                "MATCH (a:Task {id: $tid}), (b:Crew {id: $cid}) "
                "CREATE (a)-[:ASSIGNED_TO]->(b)",
                {"tid": t["id"], "cid": t["crew"]},
            )
            for dep in t["depends_on"]:
                conn.execute(
                    "MATCH (a:Task {id: $dep}), (b:Task {id: $tid}) "
                    "CREATE (a)-[:PRECEDES]->(b)",
                    {"dep": dep, "tid": t["id"]},
                )
            for eq in t["equipment"]:
                conn.execute(
                    "MATCH (a:Task {id: $tid}), (b:Equipment {id: $eid}) "
                    "CREATE (a)-[:USES]->(b)",
                    {"tid": t["id"], "eid": eq},
                )
            for m in t["materials"]:
                conn.execute(
                    "MATCH (a:Task {id: $tid}), (b:Material {id: $mid}) "
                    "CREATE (a)-[:NEEDS]->(b)",
                    {"tid": t["id"], "mid": m},
                )
            for r in t["risk"]:
                conn.execute(
                    "MATCH (a:Risk {id: $rid}), (b:Task {id: $tid}) "
                    "CREATE (a)-[:THREATENS]->(b)",
                    {"rid": r, "tid": t["id"]},
                )
        conn.commit()
    finally:
        conn.close()

    return verify(db_path, duration, chain, as_of)


def verify(db_path: str | Path, duration: int | None = None,
           chain: list[str] | None = None, as_of: str | None = None) -> dict:
    """Read the store back and count what is in it."""
    conn = relate.connect(str(db_path))
    try:
        def count(label: str) -> int:
            cur = conn.execute(f"MATCH (n:{label}) RETURN count(n) AS c")
            return cur.single()["c"]

        def relcount(rtype: str) -> int:
            cur = conn.execute(f"MATCH ()-[r:{rtype}]->() RETURN count(r) AS c")
            return cur.single()["c"]

        summary = {
            "project": project_name(conn),
            "tasks": count("Task"),
            "crews": count("Crew"),
            "equipment": count("Equipment"),
            "materials": count("Material"),
            "risks": count("Risk"),
            "phases": count("Phase"),
            "precedes": relcount("PRECEDES"),
            "assigned_to": relcount("ASSIGNED_TO"),
            "uses": relcount("USES"),
            "needs": relcount("NEEDS"),
            "threatens": relcount("THREATENS"),
            "part_of": relcount("PART_OF"),
            "duration_days": duration,
            "critical_path": chain,
            "as_of": as_of,
        }
        return summary
    finally:
        conn.close()


def project_name(conn) -> str:
    cur = conn.execute("MATCH (p:Project) RETURN p.name AS name")
    row = cur.single()
    return row["name"] if row else ""
