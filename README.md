# SiteGraph — Construction schedule intelligence on a Relate graph

**Ask the project a question, get an answer from the graph — not from a language model.**

SiteGraph loads a high-speed rail viaduct project into
[Relate](https://relatedb.ai) (Neo4j's embedded graph database) and answers
plain-English questions by running Cypher against the graph: *why is this
pier delayed? what blocks the track slab? which crews are double-booked?
what is the critical path?* Every answer cites the exact graph rows it came
from. No LLM, no API key, no account, no network.

Built for the **Relate by Neo4j Hackathon** — theme *Context, Connected*.

![SiteGraph schedule view](docs/screenshots/schedule.png)

Ask a question and the graph answers, with the evidence attached:

![SiteGraph Q&A](docs/screenshots/ask.png)

## Why a graph

A construction schedule is a web of connections, and the questions a
scheduler asks are all graph questions:

- *Why is this task late?* — walk its predecessors, its risks, its crew.
- *What happens if this slips?* — follow the dependency chain downstream.
- *Who is overloaded?* — find crews assigned to overlapping tasks.
- *What is the critical path?* — the longest chain through the dependencies.

A table can't answer those without joins on joins; a graph answers them
with one traversal. Relate stores the whole project — 33 tasks, 8 crews,
6 pieces of equipment, 8 materials, 10 risks — in a single embedded file,
and the same edges drive both the answers and the CPM calculation.

## How Relate is used, and why this mode

- **Store mode: a single file, `graph.rl`.** The project is a self-contained
  dataset that a judge should be able to clone, build and run with no
  server to install. A file store is exactly that: one file, no signup, no
  daemon. (Relate also runs in-memory and as a directory; the file is the
  right fit here because the demo ships a persistent, inspectable store.)
- **Access: the Python client (`relate-db`)**, DB-API 2.0 style. The CLI,
  the Q&A engine and the web server all open the same `graph.rl`.
- **Queries: Cypher.** Variable-length traversals (`-[:PRECEDES*]->`) for
  blockers and downstream impact, aggregations for crew load, and stored
  CPM results (early/late dates, float) as Task properties.
- **No paid services.** Nothing in this project needs an API key. If a
  judge wants to point an LLM at the graph, Relate also serves MCP
  (`relate serve --mcp stdio --database ./graph.rl --read-only`).

## Quick start

Requires Python 3.12+.

```bash
git clone https://github.com/kkvlove/sitegraph.git
cd sitegraph
python -m venv venv && ./venv/bin/pip install -r requirements.txt

python -m sitegraph load     # build graph.rl from data/project.json (~1s)
python -m sitegraph summary  # project status
python -m sitegraph ask "Why is the P1 pier shaft delayed?"
python -m sitegraph serve    # web UI at http://127.0.0.1:8000
```

## Example questions

```
Why is the P1 pier shaft delayed?
What blocks the track slab?
What depends on the trial pile?
Show me the critical path
Which crews are overloaded?
What is at risk?
What starts next?
Tell me about the P3 bored piles
Project summary
```

Sample answers (from the shipped dataset, as of 2026-11-04):

- *Why is the P1 pier shaft delayed?* — All predecessors are done, so the
  chain isn't holding it back. Two risks bite: **Concrete supply delay**
  (batching plant output capped) and **Labour shortage** (formwork carpenters
  shared with the neighbouring section). It has **2 days of float**, so a
  delay of up to 2 days doesn't move the end date.
- *Which crews are overloaded?* — **Rebar and formwork crew** is
  double-booked: the P2 pile cap overlaps the P3, P4, P5 and P6 caps.
- *Critical path* — 188 days, via the P4 pier line (hard ground makes its
  piles 2 days longer), then deck, track slab, systems and handover.
  21 tasks have zero float.

## The project in the graph

**Weisu High-Speed Rail Viaduct, Section K12+300–K15+800** — six piers,
bored piles → pile caps → pier shafts → precast box girders → deck →
track slab → handover. 33 tasks, 37 dependency edges, 8 crews, 6 equipment
items, 8 materials, 10 risks.

Node labels and relationships:

| Node | Relationships |
|---|---|
| `Task` (33) | `PRECEDES` → Task, `PART_OF` → Phase, `ASSIGNED_TO` → Crew, `USES` → Equipment, `NEEDS` → Material |
| `Risk` (10) | `THREATENS` → Task |
| `Crew` (8), `Equipment` (6), `Material` (8), `Phase` (5) | — |

Task properties include the CPM results: `es`, `ef`, `ls`, `lf`,
`total_float`, `is_critical`, `planned_start`, `planned_finish`.

## Project layout

```
data/project.json        the viaduct dataset (tasks, crews, equipment, materials, risks)
sitegraph/cpm.py         critical path method: forward/backward pass, float, longest chain
sitegraph/loader.py      builds graph.rl from the dataset, stores CPM results on Task nodes
sitegraph/queries.py     intent parser + Cypher queries + answers with cited evidence
sitegraph/server.py      stdlib-only web server + JSON API (/api/graph, /api/ask, /api/summary)
sitegraph/static/        the web UI (no dependencies, works offline)
tests/                   pytest: CPM math + intent parser + end-to-end questions
```

## Tests

```bash
./venv/bin/python -m pytest tests/ -q
# 7 passed
```

## AI use

This project was built with AI coding assistance (Muse). The dataset,
the CPM logic, the queries and the UI were written and reviewed by the
author; the author is responsible for the result. No AI-generated content
is presented as the author's own experience, and no third-party code was
copied without a licence.

## License

MIT. See [LICENSE](LICENSE).
