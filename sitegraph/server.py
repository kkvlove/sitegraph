"""SiteGraph web UI: stdlib-only HTTP server.

Serves the static UI plus a tiny JSON API that reads the Relate graph.
No third-party web framework, no external assets — the page works offline.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from . import queries

STATIC = Path(__file__).resolve().parent / "static"
# Relate connections are thread-affine (DB-API threadsafety = 1), and the
# server is multi-threaded, so each thread opens its own connection.
_local = threading.local()


def _conn_for(db_path: str):
    conn = getattr(_local, "conn", None)
    if conn is None:
        conn = queries.connect(db_path)
        _local.conn = conn
    return conn


def graph_payload(db_path: str) -> dict:
    """Nodes + edges for the visualisation, straight from the graph."""
    conn = _conn_for(db_path)
    tasks = queries.all_tasks(conn)
    edges = conn.execute(
        "MATCH (a:Task)-[:PRECEDES]->(b:Task) "
        "RETURN a.id AS src, b.id AS dst"
    ).data()
    risks = conn.execute(
        "MATCH (r:Risk)-[:THREATENS]->(t:Task) "
        "RETURN r.id AS rid, r.name AS name, r.impact AS impact, t.id AS tid"
    ).data()
    crews = conn.execute(
        "MATCH (t:Task)-[:ASSIGNED_TO]->(c:Crew) "
        "RETURN t.id AS tid, c.id AS cid, c.name AS name"
    ).data()
    proj = conn.execute(
        "MATCH (p:Project) RETURN p.name AS name, p.duration_days AS dur, "
        "p.as_of AS as_of, p.critical_path AS chain"
    ).data()[0]
    nodes = [
        {
            "id": t["id"],
            "kind": "task",
            "label": t["name"],
            "status": t["status"],
            "dur": t["dur"],
            "es": t["es"],
            "ef": t["ef"],
            "tf": t["tf"],
            "crit": bool(t["crit"]),
            "ps": t["ps"],
            "pf": t["pf"],
        }
        for t in tasks
    ]
    links = [{"src": e["src"], "dst": e["dst"], "kind": "precedes"} for e in edges]
    for r in risks:
        if not any(n["id"] == r["rid"] for n in nodes):
            nodes.append(
                {"id": r["rid"], "kind": "risk", "label": r["name"], "impact": r["impact"]}
            )
        links.append({"src": r["rid"], "dst": r["tid"], "kind": "threatens"})
    return {
        "project": proj,
        "nodes": nodes,
        "links": links,
        "crews": crews,
        "critical_path": proj["chain"].split(","),
    }


def summary_payload(db_path: str) -> dict:
    conn = _conn_for(db_path)
    return queries.ask(conn, "project summary")


def ask_payload(db_path: str, question: str) -> dict:
    conn = _conn_for(db_path)
    return queries.ask(conn, question)


def make_handler(db_path: str):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # keep the console quiet
            pass

        def _send_json(self, payload, status: int = 200):
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _send_file(self, path: Path, ctype: str):
            body = path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = urlsplit(self.path).path
            if path in ("/", "/index.html"):
                self._send_file(STATIC / "index.html", "text/html; charset=utf-8")
            elif path == "/app.js":
                self._send_file(STATIC / "app.js", "text/javascript; charset=utf-8")
            elif path == "/style.css":
                self._send_file(STATIC / "style.css", "text/css; charset=utf-8")
            elif path == "/api/graph":
                self._send_json(graph_payload(db_path))
            elif path == "/api/summary":
                self._send_json(summary_payload(db_path))
            else:
                self.send_error(404, "not found")

        def do_POST(self):
            if self.path != "/api/ask":
                self.send_error(404, "not found")
                return
            length = int(self.headers.get("Content-Length", 0))
            try:
                body = json.loads(self.rfile.read(length) or b"{}")
            except json.JSONDecodeError:
                self._send_json({"error": "bad JSON"}, status=400)
                return
            question = (body.get("question") or "").strip()
            if not question:
                self._send_json({"error": "empty question"}, status=400)
                return
            self._send_json(ask_payload(db_path, question))

    return Handler


def run(db_path: str, host: str = "127.0.0.1", port: int = 8000) -> None:
    server = ThreadingHTTPServer((host, port), make_handler(db_path))
    print(f"SiteGraph running at http://{host}:{port}  (Ctrl-C to stop)")
    print("Ask a question, or click a task bar to see what connects to it.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        server.server_close()
