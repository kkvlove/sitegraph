"""Plain-English questions, answered from the Relate graph.

No LLM, no API key: a deterministic intent parser maps a question to a
Cypher query, and every answer cites the exact graph rows it came from.
"""

from __future__ import annotations

import re

import relate

EXAMPLE_QUESTIONS = [
    "Why is the P1 pier shaft delayed?",
    "What blocks the track slab?",
    "What depends on the trial pile?",
    "Show me the critical path",
    "Which crews are overloaded?",
    "What is at risk?",
    "What starts next?",
    "Tell me about the P3 bored piles",
    "Project summary",
]

_INTENT_WORDS = {
    "critical path", "critical", "blocks", "blocking", "blocked", "why",
    "delayed", "delay", "depends", "depend", "impact", "overload",
    "overloaded", "crew", "crews", "risk", "risks", "at risk", "starts",
    "start", "next", "upcoming", "about", "show", "tell", "summary",
    "status", "what", "which", "is", "the", "a", "an", "me", "my",
    "project", "on", "of", "?", "please",
}


def connect(db_path: str):
    return relate.connect(db_path)


def all_tasks(conn) -> list[dict]:
    cur = conn.execute(
        "MATCH (t:Task) RETURN t.id AS id, t.name AS name, t.status AS status, "
        "t.dur AS dur, t.planned_start AS ps, t.planned_finish AS pf, "
        "t.es AS es, t.ef AS ef, t.total_float AS tf, t.is_critical AS crit "
        "ORDER BY t.es, t.id"
    )
    return cur.data()


def resolve_task(conn, text: str) -> tuple[dict | None, list[dict]]:
    """Resolve a task reference in free text.

    Returns (best_match, all_candidates). Prefers an exact id (T07), then
    name matches, preferring work that is not done (delayed first).
    """
    tasks = all_tasks(conn)
    low = text.lower()
    m = re.search(r"\bt(\d{1,2})\b", low)
    if m:
        tid = "T" + m.group(1).zfill(2)
        for t in tasks:
            if t["id"] == tid:
                return t, [t]
    # Strip intent words, keep the rest as a phrase to match on names.
    words = [w for w in re.findall(r"[a-z0-9]+", low) if w not in _INTENT_WORDS]
    phrase = " ".join(words)
    cands: list[dict] = []
    if phrase:
        for t in tasks:
            if phrase in t["name"].lower() or phrase in t["id"].lower():
                cands.append(t)
    if not cands and words:
        # Fall back to any single word matching a name (e.g. "P1").
        for t in tasks:
            if any(w in t["name"].lower() or w == t["id"].lower() for w in words):
                cands.append(t)
    if not cands:
        return None, []
    rank = {"delayed": 0, "in-progress": 1, "planned": 2, "done": 3}
    cands.sort(key=lambda t: (rank.get(t["status"], 9), t["id"]))
    return cands[0], cands


def _rows(conn, cypher: str, params: dict | None = None) -> list[dict]:
    cur = conn.execute(cypher, params or {})
    return cur.data()


def intent_of(question: str) -> str:
    q = question.lower()
    if "critical path" in q or q.strip() in ("critical", "critical path?"):
        return "critical_path"
    if "overload" in q or "crew" in q:
        return "overload"
    if "risk" in q:
        return "risks"
    if "depend" in q or "impact" in q:
        return "downstream"
    if "block" in q or "why" in q or "delay" in q:
        return "blockers"
    if "start" in q or "next" in q or "upcoming" in q:
        return "upcoming"
    if "summary" in q or "status" in q:
        return "summary"
    if "show" in q or "about" in q or "tell" in q or re.search(r"\bt\d{1,2}\b", q):
        return "show"
    return "help"


def ask(conn, question: str) -> dict:
    """Answer a question. Returns {intent, title, answer, evidence, cypher}."""
    intent = intent_of(question)
    if intent == "critical_path":
        return _critical_path(conn)
    if intent == "overload":
        return _overload(conn)
    if intent == "risks":
        return _risks(conn)
    if intent == "upcoming":
        return _upcoming(conn)
    if intent == "summary":
        return _summary(conn)
    if intent in ("blockers", "downstream", "show"):
        task, cands = resolve_task(conn, question)
        if task is None:
            return {
                "intent": intent,
                "title": "Task not found",
                "answer": "I could not match that to a task. Try a task id "
                          "like T07, or a name like 'P1 pier shaft'.",
                "evidence": [],
                "cypher": "",
            }
        if intent == "blockers":
            return _blockers(conn, task, cands)
        if intent == "downstream":
            return _downstream(conn, task, cands)
        return _show(conn, task, cands)
    return {
        "intent": "help",
        "title": "What you can ask",
        "answer": "Ask about this viaduct project, for example:\n"
                  + "\n".join(f"- {q}" for q in EXAMPLE_QUESTIONS),
        "evidence": [],
        "cypher": "",
    }


def _summary(conn) -> dict:
    counts = _rows(
        conn,
        "MATCH (t:Task) RETURN t.status AS status, count(t) AS n ORDER BY status",
    )
    proj = _rows(conn, "MATCH (p:Project) RETURN p.name AS name, p.duration_days AS dur, p.as_of AS as_of")[0]
    crit = _rows(conn, "MATCH (t:Task) WHERE t.is_critical RETURN count(t) AS n")[0]["n"]
    risks = _rows(
        conn,
        "MATCH (r:Risk)-[:THREATENS]->(t:Task) WHERE t.status <> 'done' "
        "AND r.impact = 'high' RETURN count(DISTINCT r) AS n",
    )[0]["n"]
    by_status = {r["status"]: r["n"] for r in counts}
    total = sum(by_status.values())
    answer = (
        f"{proj['name']}\n"
        f"Planned duration: {proj['dur']} days. As of {proj['as_of']}: "
        f"{by_status.get('done', 0)} of {total} tasks done, "
        f"{by_status.get('in-progress', 0)} in progress, "
        f"{by_status.get('delayed', 0)} delayed, "
        f"{by_status.get('planned', 0)} planned.\n"
        f"{crit} tasks sit on the critical path (zero float), and "
        f"{risks} high-impact risks still threaten unfinished work."
    )
    return {
        "intent": "summary",
        "title": "Project summary",
        "answer": answer,
        "evidence": [f"{s}: {n} tasks" for s, n in sorted(by_status.items())],
        "cypher": "MATCH (t:Task) RETURN t.status, count(t)",
    }


def _critical_path(conn) -> dict:
    proj = _rows(conn, "MATCH (p:Project) RETURN p.critical_path AS chain, p.duration_days AS dur")[0]
    ids = proj["chain"].split(",")
    tasks = {t["id"]: t for t in all_tasks(conn)}
    names = [f"{i} {tasks[i]['name']} ({tasks[i]['dur']}d)" for i in ids]
    crit_count = _rows(conn, "MATCH (t:Task) WHERE t.is_critical RETURN count(t) AS n")[0]["n"]
    answer = (
        f"The critical path runs {proj['dur']} days, end to end:\n"
        + "\n".join(f"  {n}" for n in names)
        + f"\n{crit_count} tasks have zero float. The six pier lines run in "
          "parallel, so a slip on any pier's piles, cap, shaft or girder "
          "moves the deck, the track slab and handover by the same amount."
    )
    return {
        "intent": "critical_path",
        "title": "Critical path",
        "answer": answer,
        "evidence": names,
        "cypher": "MATCH (p:Project) RETURN p.critical_path, p.duration_days",
    }


def _blockers(conn, task: dict, cands: list[dict]) -> dict:
    tid = task["id"]
    preds = _rows(
        conn,
        "MATCH (b:Task)-[:PRECEDES*]->(t:Task {id: $id}) "
        "RETURN DISTINCT b.id AS id, b.name AS name, b.status AS status, "
        "b.planned_finish AS pf, b.es AS es ORDER BY es",
        {"id": tid},
    )
    risks = _rows(
        conn,
        "MATCH (r:Risk)-[:THREATENS]->(t:Task {id: $id}) "
        "RETURN r.name AS name, r.likelihood AS lik, r.impact AS imp, r.detail AS detail",
        {"id": tid},
    )
    undone = [p for p in preds if p["status"] != "done"]
    lines = [f"{task['name']} [{task['id']}] is {task['status']}."]
    if undone:
        lines.append(
            "It cannot start / finish until these predecessors are done:\n"
            + "\n".join(
                f"  - {p['name']} [{p['id']}] — {p['status']}, planned finish {p['pf']}"
                for p in undone
            )
        )
    else:
        lines.append("All of its predecessors are done, so the dependency chain is not holding it back.")
    if risks:
        lines.append(
            "Risks on this task:\n"
            + "\n".join(
                f"  - {r['name']} ({r['lik']} likelihood, {r['imp']} impact): {r['detail']}"
                for r in risks
            )
        )
    if task["status"] == "delayed" and not undone and not risks:
        lines.append("No predecessor or recorded risk explains the delay — check the crew and equipment.")
    if task["tf"] and task["tf"] > 0:
        lines.append(
            f"It has {task['tf']} days of float, so a delay of up to {task['tf']} days "
            "does not move the project end date — past that, it does."
        )
    elif task.get("crit"):
        lines.append(
            "It is on the critical path (zero float), so any slip here moves the end date by the same amount."
        )
    evidence = [f"{p['id']} {p['name']} ({p['status']})" for p in preds] + [
        f"risk: {r['name']}" for r in risks
    ]
    return {
        "intent": "blockers",
        "title": f"What blocks {task['name']}",
        "answer": "\n".join(lines),
        "evidence": evidence,
        "cypher": "MATCH (b:Task)-[:PRECEDES*]->(t:Task {id: $id}) RETURN b",
    }


def _downstream(conn, task: dict, cands: list[dict]) -> dict:
    tid = task["id"]
    rows = _rows(
        conn,
        "MATCH (t:Task {id: $id})-[:PRECEDES*]->(d:Task) "
        "RETURN DISTINCT d.id AS id, d.name AS name, d.status AS status, "
        "d.planned_start AS ps, d.es AS es ORDER BY es",
        {"id": tid},
    )
    total = sum(1 for _ in rows)
    if not rows:
        answer = f"Nothing depends on {task['name']} [{tid}]. It is a terminal task."
    else:
        last = rows[-1]
        answer = (
            f"{total} tasks depend on {task['name']} [{tid}], directly or through "
            f"the chain, down to {last['name']} [{last['id']}] "
            f"(planned start {last['ps']}). If {tid} slips by a day, every "
            "task on this chain slips by a day unless it has float."
        )
    return {
        "intent": "downstream",
        "title": f"What depends on {task['name']}",
        "answer": answer,
        "evidence": [f"{r['id']} {r['name']} ({r['status']})" for r in rows],
        "cypher": "MATCH (t:Task {id: $id})-[:PRECEDES*]->(d:Task) RETURN d",
    }


def _overload(conn) -> dict:
    rows = _rows(
        conn,
        "MATCH (t:Task)-[:ASSIGNED_TO]->(c:Crew) WHERE t.status <> 'done' "
        "RETURN c.id AS crew, c.name AS name, c.capacity AS cap, "
        "t.id AS tid, t.name AS tname, t.es AS es, t.ef AS ef, t.status AS status",
    )
    by_crew: dict[str, dict] = {}
    for r in rows:
        by_crew.setdefault(r["crew"], {"name": r["name"], "cap": r["cap"], "tasks": []})
        by_crew[r["crew"]]["tasks"].append(r)
    overloaded = []
    for cid, c in by_crew.items():
        ts = sorted(c["tasks"], key=lambda x: (x["es"], x["tid"]))
        conflicts = []
        for i in range(len(ts)):
            for j in range(i + 1, len(ts)):
                a, b = ts[i], ts[j]
                if a["es"] < b["ef"] and b["es"] < a["ef"]:
                    conflicts.append((a, b))
        if conflicts:
            overloaded.append((cid, c, conflicts))
    if not overloaded:
        return {
            "intent": "overload",
            "title": "Crew overload",
            "answer": "No crew is double-booked on overlapping unfinished work.",
            "evidence": [],
            "cypher": "MATCH (t:Task)-[:ASSIGNED_TO]->(c:Crew) WHERE t.status <> 'done' RETURN c, t",
        }
    lines = []
    evidence = []
    for cid, c, conflicts in sorted(overloaded, key=lambda x: -len(x[2])):
        lines.append(f"{c['name']} [{cid}] ({c['cap']} workers) is double-booked:")
        for a, b in conflicts:
            lines.append(
                f"  - {a['tname']} [{a['tid']}] overlaps {b['tname']} [{b['tid']}]"
            )
            evidence.append(f"{cid}: {a['tid']} overlaps {b['tid']}")
    answer = "\n".join(lines) + (
        "\nOverlapping means the same crew is scheduled on two tasks at the "
        "same time — one of them will wait."
    )
    return {
        "intent": "overload",
        "title": "Crew overload",
        "answer": answer,
        "evidence": evidence,
        "cypher": "MATCH (t:Task)-[:ASSIGNED_TO]->(c:Crew) WHERE t.status <> 'done' RETURN c, t",
    }


def _risks(conn) -> dict:
    rows = _rows(
        conn,
        "MATCH (r:Risk)-[:THREATENS]->(t:Task) WHERE t.status <> 'done' "
        "RETURN r.name AS name, r.likelihood AS lik, r.impact AS imp, "
        "r.detail AS detail, collect(t.name) AS tasks ORDER BY r.impact, r.name",
    )
    order = {"high": 0, "medium": 1, "low": 2}
    rows.sort(key=lambda r: (order.get(r["imp"], 9), r["name"]))
    if not rows:
        answer = "No open risks on unfinished work."
    else:
        answer = "Open risks on unfinished work:\n" + "\n".join(
            f"  - {r['name']} ({r['lik']} likelihood, {r['imp']} impact) — "
            f"threatens {', '.join(r['tasks'])}: {r['detail']}"
            for r in rows
        )
    return {
        "intent": "risks",
        "title": "Open risks",
        "answer": answer,
        "evidence": [f"{r['name']} -> {', '.join(r['tasks'])}" for r in rows],
        "cypher": "MATCH (r:Risk)-[:THREATENS]->(t:Task) WHERE t.status <> 'done' RETURN r, t",
    }


def _upcoming(conn) -> dict:
    rows = _rows(
        conn,
        "MATCH (t:Task) WHERE t.status <> 'done' "
        "RETURN t.id AS id, t.name AS name, t.status AS status, "
        "t.planned_start AS ps, t.dur AS dur ORDER BY t.es LIMIT 8",
    )
    answer = "Next up:\n" + "\n".join(
        f"  - {r['name']} [{r['id']}] — {r['status']}, starts {r['ps']}, {r['dur']} days"
        for r in rows
    )
    return {
        "intent": "upcoming",
        "title": "What starts next",
        "answer": answer,
        "evidence": [f"{r['id']} {r['name']} ({r['ps']})" for r in rows],
        "cypher": "MATCH (t:Task) WHERE t.status <> 'done' RETURN t ORDER BY t.es LIMIT 8",
    }


def _show(conn, task: dict, cands: list[dict]) -> dict:
    tid = task["id"]
    preds = _rows(
        conn,
        "MATCH (b:Task)-[:PRECEDES]->(t:Task {id: $id}) "
        "RETURN b.name AS name, b.id AS id, b.status AS status",
        {"id": tid},
    )
    succs = _rows(
        conn,
        "MATCH (t:Task {id: $id})-[:PRECEDES]->(d:Task) "
        "RETURN d.name AS name, d.id AS id, d.status AS status",
        {"id": tid},
    )
    crew = _rows(
        conn,
        "MATCH (t:Task {id: $id})-[:ASSIGNED_TO]->(c:Crew) RETURN c.name AS name",
        {"id": tid},
    )
    equip = _rows(
        conn,
        "MATCH (t:Task {id: $id})-[:USES]->(e:Equipment) RETURN e.name AS name",
        {"id": tid},
    )
    mats = _rows(
        conn,
        "MATCH (t:Task {id: $id})-[:NEEDS]->(m:Material) RETURN m.name AS name",
        {"id": tid},
    )
    risks = _rows(
        conn,
        "MATCH (r:Risk)-[:THREATENS]->(t:Task {id: $id}) RETURN r.name AS name",
        {"id": tid},
    )
    crit = "on the critical path" if task["crit"] else f"{task['tf']} days of float"
    lines = [
        f"{task['name']} [{tid}] — {task['status']}, {task['dur']} days, "
        f"planned {task['ps']} to {task['pf']}, {crit}.",
        f"Crew: {', '.join(c['name'] for c in crew) or '—'}.",
        f"Equipment: {', '.join(e['name'] for e in equip) or '—'}.",
        f"Materials: {', '.join(m['name'] for m in mats) or '—'}.",
        f"Risks: {', '.join(r['name'] for r in risks) or 'none'}.",
        f"Needs first: {', '.join(p['name'] + ' [' + p['id'] + ']' for p in preds) or 'nothing'}.",
        f"Unlocks: {', '.join(s['name'] + ' [' + s['id'] + ']' for s in succs) or 'nothing'}.",
    ]
    if len(cands) > 1:
        lines.append(
            "Note: that name also matches "
            + ", ".join(f"{c['name']} [{c['id']}]" for c in cands[1:4])
            + " — I picked the unfinished one. Use a task id (e.g. T11) to be exact."
        )
    return {
        "intent": "show",
        "title": task["name"],
        "answer": "\n".join(lines),
        "evidence": [f"{p['id']} precedes {tid}" for p in preds]
        + [f"{tid} precedes {s['id']}" for s in succs],
        "cypher": "MATCH (t:Task {id: $id})-[:PRECEDES|ASSIGNED_TO|USES|NEEDS]-() RETURN t",
    }
