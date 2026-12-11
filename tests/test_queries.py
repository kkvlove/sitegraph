"""Tests for the question parser and graph queries (in-memory Relate)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import relate  # noqa: E402
from sitegraph import queries  # noqa: E402
from sitegraph.loader import build_graph  # noqa: E402


def _conn():
    # Build the real project graph into a temp file store, then open it.
    tmp = Path(__file__).resolve().parent / "tmp_test.rl"
    build_graph(tmp)
    return relate.connect(str(tmp)), tmp


def test_intent_of():
    assert queries.intent_of("Show me the critical path") == "critical_path"
    assert queries.intent_of("Which crews are overloaded?") == "overload"
    assert queries.intent_of("What is at risk?") == "risks"
    assert queries.intent_of("What depends on T04?") == "downstream"
    assert queries.intent_of("Why is the P1 pier shaft delayed?") == "blockers"
    assert queries.intent_of("What starts next?") == "upcoming"
    assert queries.intent_of("Project summary") == "summary"
    assert queries.intent_of("Tell me about T13") == "show"


def test_resolve_task():
    conn, tmp = _conn()
    try:
        t, cands = queries.resolve_task(conn, "Tell me about T13")
        assert t["id"] == "T13"
        t, cands = queries.resolve_task(conn, "Why is the P1 pier shaft delayed?")
        assert t["id"] == "T07"
        t, cands = queries.resolve_task(conn, "What blocks the track slab?")
        assert t["id"] == "T30"
        t, cands = queries.resolve_task(conn, "What depends on the trial pile?")
        assert t["id"] == "T04"
    finally:
        conn.close()


def test_ask_end_to_end():
    conn, tmp = _conn()
    try:
        r = queries.ask(conn, "Why is the P1 pier shaft delayed?")
        assert r["intent"] == "blockers"
        assert "Concrete supply delay" in r["answer"]
        assert "2 days of float" in r["answer"]

        r = queries.ask(conn, "What depends on the trial pile?")
        assert r["intent"] == "downstream"
        assert "29 tasks depend" in r["answer"]

        r = queries.ask(conn, "Show me the critical path")
        assert r["intent"] == "critical_path"
        assert "188 days" in r["answer"]

        r = queries.ask(conn, "Which crews are overloaded?")
        assert r["intent"] == "overload"
        assert "Rebar and formwork crew" in r["answer"]

        r = queries.ask(conn, "What is at risk?")
        assert r["intent"] == "risks"
        assert "Concrete supply delay" in r["answer"]

        r = queries.ask(conn, "Project summary")
        assert r["intent"] == "summary"
        assert "7 of 33 tasks done" in r["answer"]

        r = queries.ask(conn, "Tell me about the P3 bored piles")
        assert r["intent"] == "show"
        assert "Underground utility conflict" in r["answer"]

        r = queries.ask(conn, "What blocks the moon?")
        assert "could not match" in r["answer"]
    finally:
        conn.close()
