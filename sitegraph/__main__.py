"""SiteGraph CLI.

Usage (from the repo root, with the venv active):
    python -m sitegraph load            # rebuild graph.rl from data/project.json
    python -m sitegraph ask "Why is the P1 pier shaft delayed?"
    python -m sitegraph summary         # project summary
    python -m sitegraph serve           # web UI on http://localhost:8000
    python -m sitegraph export          # graph as JSON for the demo page
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sitegraph import queries  # noqa: E402
from sitegraph.loader import build_graph, verify  # noqa: E402

DB = ROOT / "graph.rl"


def _ensure_db() -> None:
    if not DB.exists():
        print("graph.rl not found — building it from data/project.json ...")
        build_graph(DB)


def cmd_load(_args) -> int:
    summary = build_graph(DB)
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


def cmd_ask(args) -> int:
    _ensure_db()
    conn = queries.connect(str(DB))
    try:
        result = queries.ask(conn, args.question)
    finally:
        conn.close()
    print(f"## {result['title']}\n")
    print(result["answer"])
    if result["evidence"]:
        print("\nEvidence from the graph:")
        for e in result["evidence"]:
            print(f"  - {e}")
    if result["cypher"]:
        print(f"\nCypher: {result['cypher']}")
    return 0


def cmd_summary(_args) -> int:
    _ensure_db()
    conn = queries.connect(str(DB))
    try:
        result = queries.ask(conn, "project summary")
    finally:
        conn.close()
    print(result["answer"])
    return 0


def cmd_export(args) -> int:
    _ensure_db()
    from sitegraph.server import graph_payload

    payload = graph_payload(str(DB))
    out = Path(args.output)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"wrote {out} ({len(payload['nodes'])} nodes, {len(payload['links'])} links)")
    return 0


def cmd_serve(args) -> int:
    _ensure_db()
    from sitegraph.server import run

    run(str(DB), host=args.host, port=args.port)
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="sitegraph", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("load", help="rebuild graph.rl from data/project.json")

    pa = sub.add_parser("ask", help="ask a question about the project")
    pa.add_argument("question", help="plain-English question")

    sub.add_parser("summary", help="print the project summary")

    pe = sub.add_parser("export", help="export the graph as JSON")
    pe.add_argument("--output", default="docs/graph.json")

    ps = sub.add_parser("serve", help="start the web UI")
    ps.add_argument("--host", default="127.0.0.1")
    ps.add_argument("--port", type=int, default=8000)

    args = p.parse_args(argv)
    return {
        "load": cmd_load,
        "ask": cmd_ask,
        "summary": cmd_summary,
        "export": cmd_export,
        "serve": cmd_serve,
    }[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())
