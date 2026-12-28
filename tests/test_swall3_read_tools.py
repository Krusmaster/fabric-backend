"""SWALL3: ingest_plan_draft, cost_sweep and sweep_apply have a status while their switch is on, so /mcp/read serves the two
that only read and refuses the one that writes. The switches are read when the server is imported, so the server is
started in a process of its own; nothing here calls Fabric."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from fabric_backend import read_address as ra

ROOT = Path(__file__).resolve().parents[1]
FLAGS = ("KRUSGRAPH_INGEST_PLAN", "KRUSGRAPH_SWEEP", "KRUSGRAPH_SWEEP_APPLY")
CODE = r'''
import json
from starlette.testclient import TestClient
from fabric_backend import pages, server, sweep_readers, tool_status as ts
NEW = ("ingest_plan_draft", "cost_sweep", "sweep_apply")
H = {"accept": "application/json, text/event-stream", "host": "127.0.0.1:8000"}
def ask(c, path, method, params=None):
    r = c.post(path, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}, headers=H)
    lines = [x[5:] for x in r.text.splitlines() if x.startswith("data:")]
    return json.loads(lines[-1] if lines else r.text)["result"]
reached = []
server._headers = lambda ctx: reached.append(1) or {}
with TestClient(server.build_app()) as c:
    out = {"mcp": [t["name"] for t in ask(c, "/mcp", "tools/list")["tools"]],
           "read": [t["name"] for t in ask(c, "/mcp/read", "tools/list")["tools"]]}
    r = ask(c, "/mcp/read", "tools/call", {"name": "sweep_apply", "arguments": {"workspace": "w", "switch_off": ["a/b"], "dry_run": False}})
    out["refused"] = [r["isError"], json.loads(r["content"][0]["text"])["kind"] if r["content"][0]["text"].startswith("{") else r["content"][0]["text"], list(reached)]
    r = ask(c, "/mcp/read", "tools/call", {"name": "ingest_plan_draft", "arguments": {"need": "revenue per customer", "systems": ["fortnox"]}})
    out["plan"] = json.loads(r["content"][0]["text"]) if "ingest_plan_draft" in out["read"] else None
    server._workspace_id = lambda w, h: "ws"
    sweep_readers.workspace_sweep = lambda *a: {"readers": [{"login_name": "gamma@example.com"}], "says": "as login gamma@example.com, program X"}
    call = {"name": "cost_sweep", "arguments": {"workspace": "w"}}
    out["sweep"] = [ask(c, p, "tools/call", call)["content"][0]["text"] for p in ("/mcp", "/mcp/read")] if "cost_sweep" in out["read"] else None
out["status"] = {n: [ts.STATUS[n].kind, ts.word(n), ts.SWITCHED[n], ts.titled(n, "T")] for n in NEW if n in ts.STATUS}
md = pages.docs_md()
out["rows"] = [n for n in NEW if f"\n| `{n}` | " in md.split("#### Tools an operator switch registers")[0]]
out["none_on"] = "None of these switches is set on this server" in md
print("\n" + json.dumps(out))
'''


def _server(*on: str) -> dict:
    env = {k: v for k, v in os.environ.items() if not k.startswith("KRUSGRAPH_")}
    env |= {"KRUSGRAPH_ADVANCED_TOOLS": "1", **{n: "1" for n in on}}
    r = subprocess.run([sys.executable, "-c", CODE], env=env, cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-2000:]
    return json.loads(r.stdout.splitlines()[-1])


def test_on_the_two_that_read_are_served_and_sweep_apply_never():
    got = _server(*FLAGS)
    assert {"ingest_plan_draft", "cost_sweep", "sweep_apply"} <= set(got["mcp"])
    assert {"ingest_plan_draft", "cost_sweep"} <= set(got["read"]) and "sweep_apply" not in got["read"]
    assert got["refused"] == [True, "not_available_here", []]                    # refused before anything was read
    assert got["plan"]["systems"][0]["id"] == "fortnox"
    at_mcp, at_read = got["sweep"]
    assert "gamma@example.com" in at_mcp and "gamma" not in at_read and "as login user 1, program X" in at_read
    assert got["status"] == {
        "ingest_plan_draft": ["draft", "Draft only", "KRUSGRAPH_INGEST_PLAN", "T (experimental)"],
        "cost_sweep": ["reads", "Experimental", "KRUSGRAPH_SWEEP", "T (experimental)"],
        "sweep_apply": ["creates", "Experimental", "KRUSGRAPH_SWEEP_APPLY", "T (experimental)"]}
    assert got["rows"] == ["ingest_plan_draft", "cost_sweep", "sweep_apply"] and not got["none_on"]


def test_off_none_of_them_has_a_status_a_row_or_a_place():
    got = _server()
    assert got["none_on"]                                    # the docs' section says so, in place of an empty list
    assert not {"ingest_plan_draft", "cost_sweep", "sweep_apply"} & (set(got["mcp"]) | set(got["read"]))
    assert got["status"] == {} and got["rows"] == [] and got["plan"] is None


def test_with_read_only_sweep_apply_is_not_registered_anywhere():
    got = _server(*FLAGS, "KRUSGRAPH_READ_ONLY")
    assert "sweep_apply" not in got["mcp"] and "sweep_apply" not in got["read"]
    assert {"ingest_plan_draft", "cost_sweep"} <= set(got["read"])


# ------------------------------------------------------------------ who signs in is a number at /mcp/read -------------

def _sweep_answer(login: str) -> dict:
    """cost_sweep's own answer for one reader that never stops, from sweep_readers' rows (tests/test_sw2_cost_sweep.py)."""
    from fabric_backend import sweep_readers as sw
    from datetime import datetime, timedelta, timezone
    now = datetime(2026, 12, 1, tzinfo=timezone.utc)
    rows = [{"day": (now - timedelta(days=d)).date().isoformat(), "hour": h, "login_name": who, "program_name": "App",
             "statements": 10, "cpu_ms": 1000, "elapsed_ms": 1000, "failed": 0}
            for d in range(1, 8) for h in range(24) for who in (login, None)]
    shapes = [{"login_name": login, "program_name": "App", "query_hash": "0x1", "label": None, "statements": 100, "cpu_ms": 10}]
    return sw.sweep(lambda sql: shapes if "query_hash" in sql else rows, {"displayName": "lh", "type": "Lakehouse"}, 7, now)


def test_a_sign_in_name_is_a_number_in_the_rows_and_in_the_sentences():
    answer = _sweep_answer("alpha.person@example.com")
    text = json.dumps(answer, default=str)
    assert answer["findings"] and text.count("alpha.person@example.com") >= 3
    got = ra.without_logins(text)
    assert "alpha.person" not in got and "as login user 1" in got
    assert {r["login_name"] for r in json.loads(got)["readers"]} == {"user 1", "(no login)"}
    assert json.loads(got.replace("user 1", "alpha.person@example.com")) == json.loads(text)     # nothing else changed


def test_a_long_answer_that_lost_its_rows_and_a_text_that_is_not_json_have_no_name_either():
    says = "Name the source: find the app that connects as login beta@example.com, program App, then switch it off."
    for text in (json.dumps({"findings": [{"next_step": says}]}), says):
        assert "beta@example.com" not in ra.without_logins(text) and "as login user 1, program App" in ra.without_logins(text)


def test_an_answer_without_sign_in_names_is_untouched_and_one_name_is_not_read_inside_another():
    for text in ('{"a":  1}', "plain words", json.dumps({"readers": [{"login_name": "(no login)"}]}), None):
        assert ra.without_logins(text) == text
    got = json.loads(ra.without_logins(json.dumps({"readers": [{"login_name": "sam"}], "says": "the same sample, as login sam, program X"})))
    assert got["says"] == "the same sample, as login user 1, program X"


def test_the_docs_describe_what_the_server_registered_when_a_switch_is_set_after_the_import(monkeypatch):
    """KRUSGRAPH_SWEEP is also read on each request (/app's Clean up view); the docs page then raised KeyError."""
    from fabric_backend import pages, tool_status
    before = pages.docs_md()
    if "cost_sweep" in tool_status.STATUS:
        monkeypatch.delenv("KRUSGRAPH_SWEEP")
    else:
        monkeypatch.setenv("KRUSGRAPH_SWEEP", "1")
    assert pages.docs_md() == before and ("- **`cost_sweep`** (switch" in before) is ("cost_sweep" in tool_status.STATUS)


def test_a_long_bank_plan_is_fitted_twice_without_an_error(monkeypatch):
    """With KRUSGRAPH_BANK_FILES and KRUSGRAPH_PAYMENT_REFS the tool shortens its answer and the hosted limit then shortens
    it again; the statements already named by their digest stay as they are."""
    from fabric_backend import directory, server
    from test_swall2_switches import NEED, PACK_SWITCHES
    for name in (*PACK_SWITCHES, "KRUSGRAPH_PAYMENT_REFS"):
        monkeypatch.setenv(name, "1")
    systems = ["bank_iso20022", "bgmax"]
    answer = server.ingest_plan_draft(NEED, systems=systems)
    out = json.loads(directory.bounded(answer, "ingest_plan_draft", directory.takes(server.ingest_plan_draft)))
    kept = out["payment_references"]["gold_view_draft"]["maybe_read_twice"]["sql"]
    assert kept and all(isinstance(x, str) or len(x["sha256"]) == 64 for x in kept.values())
