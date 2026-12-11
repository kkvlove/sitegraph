# Devpost submission — Relate by Neo4j Hackathon

## Project title

SiteGraph — Construction schedule intelligence on a Relate graph

## Tagline

Ask a construction project why it is late — and get the answer from a graph, not a guess.

## Description

A construction schedule is a web of connections, and the questions a
scheduler asks are all graph questions: why is this pier delayed, what
blocks the track slab, which crews are double-booked, what is the critical
path? SiteGraph loads a high-speed rail viaduct project into Relate and
answers those questions in plain English by running Cypher against the
graph. Every answer cites the exact graph rows it came from.

- **33 tasks, 8 crews, 6 equipment items, 8 materials, 10 risks**, connected
  by `PRECEDES`, `ASSIGNED_TO`, `USES`, `NEEDS` and `THREATENS`.
- **No LLM, no API key, no account, no network.** A deterministic intent
  parser maps questions to Cypher; the critical path is a forward/backward
  CPM pass over the same edges. Judges run it with nothing but Python.
- **Real answers, not demos of demos.** "Why is the P1 pier shaft delayed?"
  → its predecessors are all done, two risks bite (concrete supply delay,
  labour shortage), and it has 2 days of float, so the end date hasn't moved
  yet. "Which crews are overloaded?" → the rebar and formwork crew is
  double-booked on five overlapping pile caps.
- **Web UI included**: a Gantt-style schedule graph (click any bar to
  inspect that task), a Q&A box with example questions, and an open-risk
  list — all served by a stdlib-only Python server, no external assets.

## What it does

- `python -m sitegraph load` — build `graph.rl` from the dataset (~1s).
- `python -m sitegraph ask "Why is the P1 pier shaft delayed?"` — answer
  with cited graph evidence and the Cypher used.
- `python -m sitegraph serve` — web UI at http://127.0.0.1:8000.

## How we built it

- **Relate, embedded file store (`graph.rl`).** One file, no server to
  install — the right fit for a self-contained dataset a judge can clone,
  build and run. Accessed through the Python client (`relate-db` 1.6.0,
  DB-API 2.0). Cypher variable-length traversals for blockers and downstream
  impact; stored CPM results (early/late dates, float) as Task properties.
- **Python 3.12, stdlib only** besides `relate-db` (and `pytest` for tests).
  No paid services, no API keys anywhere in the repo.
- **Dataset**: a fictionalised but realistic six-pier viaduct section,
  modelled on high-speed rail construction practice.

## Challenges we ran into

- Relate file stores fsync per autocommit write, so a naive ~200-write load
  took ~28s; wrapping the build in a single transaction cut it to ~1.3s.
- Relate connections are thread-affine, so the multi-threaded web server
  needed one connection per thread.
- Cypher variable-length paths return one row per path, not per node — the
  first "54 tasks depend on the trial pile" count was counting paths; adding
  `DISTINCT` gives the true 29.

## Accomplishments we're proud of

- Every question in the demo is answered from the graph with evidence —
  nothing is hard-coded.
- The delayed-task answer surfaces float, which is the difference between
  "we have a problem" and "the end date moved".
- 7 pytest tests, all passing, including an end-to-end question suite.

## What we learned

A schedule is a graph, and once it lives in one, the questions schedulers
actually ask become one-liners in Cypher.

## What's next

- More intents (cost impact of a slip, material lead-time warnings).
- A browser demo on the Relate WASM build so judges can try it with no install.
- Import from real Primavera P6 / MS Project exports.

## Product capabilities used

- Relate embedded database, file store (`graph.rl`)
- Cypher queries (variable-length traversals, aggregations)
- Python client `relate-db` 1.6.0
- No MCP, no Bolt/HTTP server, no paid services

## Third-party tools

- Python 3.12, pytest 8.3.4 (tests only)
- Headless Chromium and ffmpeg (screenshots and demo video only)

## AI tools used

- Built with AI coding assistance (Muse). The dataset, CPM logic, queries
  and UI were written and reviewed by the author, who is responsible for
  the result.

## Repository

https://github.com/kkvlove/sitegraph

GitHub topics: `relate`, `relate-neo4j-hackathon`

## Demo

- Video: `docs/demo.mp4` in the repository (82 seconds, captioned) —
  the Q&A, the schedule graph and the open-risk list, recorded from the
  running app.
- Screenshots: `docs/screenshots/schedule.png` (schedule graph),
  `docs/screenshots/ask.png` (Q&A answer with cited evidence).
- Run it locally: clone the repository, then see the README quick start
  (`python -m sitegraph load`, `ask`, `serve`).
