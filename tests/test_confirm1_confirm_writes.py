"""2026-12-26, round CONFIRM1: confirmed writes behind KRUSGRAPH_CONFIRM_WRITES (fabric_backend/confirm_writes.py).

- Off (the default here): opt_in gives the function back unchanged, and tests/test_golden.py holds the listing and
  every answer byte for byte (run it next to this file).
- On, with a client that declares form elicitation (an in-process python-sdk Client with an elicitation callback),
  both protocol forms: accept with confirm writes, decline, cancel and accept without confirm answer not_confirmed.
- On, with a client without elicitation: the dry run's confirm_token; no token, a valid token, an expired token, a token
  for other arguments and one for another tool.
- The token and the key are never in the logs.
- The real create_backend and create_views (tests/golden_support.py doubles, no network) wrapped the way server.py wraps
  them with the switch on.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import subprocess
import sys
from pathlib import Path

import pytest
from mcp import Client
from mcp.server.mcpserver import Context, MCPServer
from mcp_types import ElicitResult

from fabric_backend import confirm_writes as cw

ROOT = Path(__file__).resolve().parents[1]
MODES = ["legacy", "2026-07-28"]


# ------------------------------------------------------------------ a fake creating tool -------------------------------

class Fake:
    def __init__(self):
        self.writes: list[dict] = []
        self.dry_runs = 0

    def make(self, label: str):
        fake = self

        def create_backend(workspace: str, source: str, name: str, schema: str = "dbo", dry_run: bool = True,
                           check: str = "", ctx: Context = None) -> str:
            if dry_run:
                fake.dry_runs += 1
                return json.dumps({"dry_run": True, "summary": "4 tables, 4 with keys, 3 relationships\nmore", "would": "create",
                                   "exists": False, "rest": {"url": f"/workspaces/{workspace}/graphQLApis", "tool": label},
                                   "definition": {"tables": ["a", "b", "c", "d"], "schema": schema}})
            fake.writes.append({"tool": label, "workspace": workspace, "name": name})
            return json.dumps({"dry_run": False, "result": {"status": "Succeeded", "id": "new"}})
        return create_backend


def _server(fake: Fake) -> MCPServer:
    srv = MCPServer("confirm-test")
    srv.tool(name="create_backend")(cw.wrap("create_backend", fake.make("create_backend")))
    other = fake.make("create_views")
    srv.tool(name="create_views")(cw.wrap("create_backend", other))      # same facts, its own tool name in the token
    return srv


ARGS = {"workspace": "ws1", "source": "lh1", "name": "shop_api"}


def _text(result) -> dict:
    assert not result.is_error, result
    return json.loads(result.content[0].text)


def _elicit(action: str, content=None, seen=None):
    async def callback(context, params):
        if seen is not None:
            seen.append(params)
        return ElicitResult(action=action, content=content)
    return callback


async def _call(srv, tool, args, mode="legacy", callback=None):
    async with Client(srv, mode=mode, elicitation_callback=callback) as c:
        return _text(await c.call_tool(tool, args))


# ------------------------------------------------------------------ off ------------------------------------------------

def test_off_gives_the_function_back_unchanged(monkeypatch):
    monkeypatch.delenv(cw.SWITCH, raising=False)
    monkeypatch.setattr(cw, "ORIGINALS", dict(cw.ORIGINALS))              # the server's own entries stay
    fn = Fake().make("x")
    assert cw.opt_in("create_backend", fn) is fn
    assert cw.held(json.dumps({"kind": "confirm_needed", "dry_run": False})) is False
    monkeypatch.setenv(cw.SWITCH, "1")
    assert cw.opt_in("create_backend", fn) is not fn
    assert cw.opt_in("plan_backend", fn) is fn                           # not a creating tool: as before (FOLLOW1 opted
    #                                                                      create_report in, so a tool outside OPT_IN stands here)


def test_off_the_server_lists_no_confirm_token():
    from fabric_backend import server
    tools = {t.name: t for t in asyncio.run(server._list_every_tool())}
    for name in cw.OPT_IN:
        assert "confirm_token" not in tools[name].input_schema["properties"]
        assert "confirmation" not in tools[name].input_schema["properties"]
        assert cw.ORIGINALS[name] is not None


def test_on_the_server_lists_confirm_token_and_nothing_else_new():
    code = ("import asyncio, json\nfrom fabric_backend import server\n"
            "t = {x.name: x for x in asyncio.run(server._list_every_tool())}\n"
            "print(json.dumps({n: {'props': list(t[n].input_schema['properties']), 'desc': t[n].description, "
            "'title': t[n].title} for n in t}))\n")
    env = {**os.environ, cw.SWITCH: "1"}
    on = json.loads(subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, check=True,
                                   cwd=ROOT).stdout.strip().splitlines()[-1])
    from fabric_backend import server
    off = {x.name: x for x in asyncio.run(server._list_every_tool())}
    for n in cw.OPT_IN:                                                   # FOLLOW1: every opted-in tool, not two
        assert on[n]["props"] == list(off[n].input_schema["properties"]) + ["confirm_token"]
        assert on[n]["desc"] == off[n].description and on[n]["title"] == off[n].title
    for n in set(off) - set(cw.OPT_IN):                                   # and every other tool exactly as before
        assert on[n]["props"] == list(off[n].input_schema["properties"]), n
        assert on[n]["desc"] == off[n].description and on[n]["title"] == off[n].title, n


# ------------------------------------------------------------------ on, elicitation -----------------------------------

@pytest.mark.parametrize("mode", MODES)
def test_elicitation_accept_with_confirm_writes(mode):
    fake, seen = Fake(), []
    out = asyncio.run(_call(_server(fake), "create_backend", {**ARGS, "dry_run": False}, mode,
                            _elicit("accept", {"confirm": True}, seen)))
    assert out["result"]["status"] == "Succeeded"
    assert fake.writes == [{"tool": "create_backend", "workspace": "ws1", "name": "shop_api"}]
    assert len(seen) == 1
    msg = seen[0].message
    assert "'shop_api'" in msg and "'ws1'" in msg and "4 tables, 3 relationships" in msg and "create" in msg
    assert seen[0].requested_schema["properties"]["confirm"]["type"] == "boolean"


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("action,content,said", [("decline", None, "decline"), ("cancel", None, "cancel"),
                                                 ("accept", {"confirm": False}, "accept without confirm")])
def test_elicitation_no_writes_nothing(mode, action, content, said):
    fake = Fake()
    out = asyncio.run(_call(_server(fake), "create_backend", {**ARGS, "dry_run": False}, mode, _elicit(action, content)))
    assert out["kind"] == "not_confirmed" and out["answer"] == said and "error" not in out
    assert out["dry_run"] is False and out["would_create"]["item"] == "shop_api"
    assert fake.writes == []


@pytest.mark.parametrize("mode", MODES)
def test_elicitation_dry_run_asks_nothing_and_carries_no_token(mode):
    fake, seen = Fake(), []
    out = asyncio.run(_call(_server(fake), "create_backend", ARGS, mode, _elicit("accept", {"confirm": True}, seen)))
    assert out["dry_run"] is True and "confirm_token" not in out and seen == [] and fake.writes == []


# ------------------------------------------------------------------ on, no elicitation: the token ---------------------

async def _token_flow(srv, dry_args, write_args, tool="create_backend", write_tool=None):
    async with Client(srv) as c:
        dry = _text(await c.call_tool(tool, dry_args))
        token = dry["confirm_token"]
        out = _text(await c.call_tool(write_tool or tool, {**write_args, "dry_run": False, "confirm_token": token}))
        return dry, out


def test_no_token_is_confirm_needed():
    fake = Fake()
    out = asyncio.run(_call(_server(fake), "create_backend", {**ARGS, "dry_run": False}))
    assert out["kind"] == "confirm_needed" and out["reason"] == "missing" and "error" not in out
    assert out["would_create"] == {"item": "shop_api", "item_type": "API for GraphQL", "action": "create", "workspace": "ws1",
                                   "source": "lh1", "counts": {"tables": 4, "relationships": 3}}
    assert "dry_run=true" in out["hint"] and fake.writes == []


def test_a_valid_token_writes():
    fake = Fake()
    dry, out = asyncio.run(_token_flow(_server(fake), ARGS, ARGS))
    assert dry["confirm_token"].startswith("kgc1.") and dry["confirm_expires_at"].endswith("Z") and "confirm" in dry
    assert out["result"]["status"] == "Succeeded" and len(fake.writes) == 1


def test_defaults_spelled_out_are_the_same_arguments():
    fake = Fake()
    _dry, out = asyncio.run(_token_flow(_server(fake), ARGS, {**ARGS, "schema": "dbo"}))
    assert out["result"]["status"] == "Succeeded"


def test_an_expired_token_is_confirm_needed(monkeypatch):
    fake = Fake()
    srv = _server(fake)

    async def flow():
        async with Client(srv) as c:
            token = _text(await c.call_tool("create_backend", ARGS))["confirm_token"]
            later = cw._now() + cw.TOKEN_SECONDS + 1
            monkeypatch.setattr(cw, "_now", lambda: later)
            return _text(await c.call_tool("create_backend", {**ARGS, "dry_run": False, "confirm_token": token}))
    out = asyncio.run(flow())
    assert out["kind"] == "confirm_needed" and out["reason"] == "expired" and fake.writes == []


def test_a_token_for_other_arguments_is_confirm_needed():
    fake = Fake()
    _dry, out = asyncio.run(_token_flow(_server(fake), ARGS, {**ARGS, "name": "other_api"}))
    assert out["kind"] == "confirm_needed" and out["reason"] == "does_not_match" and fake.writes == []
    _dry, out = asyncio.run(_token_flow(_server(fake), ARGS, {**ARGS, "schema": "sales"}))
    assert out["reason"] == "does_not_match" and fake.writes == []


def test_a_token_for_another_tool_is_confirm_needed():
    fake = Fake()
    _dry, out = asyncio.run(_token_flow(_server(fake), ARGS, ARGS, tool="create_views", write_tool="create_backend"))
    assert out["kind"] == "confirm_needed" and out["reason"] == "does_not_match" and fake.writes == []


def test_a_forged_or_garbled_token_is_confirm_needed():
    fake = Fake()
    srv = _server(fake)
    for bad in ("x", "kgc1.notanumber.abc", f"kgc1.{int(cw._now()) + 60}.AAAA", "kgc2.1.2"):
        out = asyncio.run(_call(srv, "create_backend", {**ARGS, "dry_run": False, "confirm_token": bad}))
        assert out["kind"] == "confirm_needed" and out["reason"] == "does_not_match"
    assert fake.writes == []


def test_a_plan_that_changed_after_the_dry_run_is_confirm_needed():
    tool = Fake().make("create_backend")
    dry = json.loads(tool(**ARGS))
    _facts, plan = cw._backend(dry, ARGS)
    args_text = cw.normalized_args(tool, ARGS)
    token, _ = cw.make_token("create_backend", args_text, cw.plan_hash(plan))
    assert cw.check_token(token, "create_backend", args_text, cw.plan_hash(plan)) is None
    changed = {**plan, "would": "update"}
    assert cw.check_token(token, "create_backend", args_text, cw.plan_hash(changed)) == "does_not_match"


def test_a_set_key_holds_across_processes_and_the_process_key_does_not(monkeypatch):
    monkeypatch.setenv(cw.KEY_ENV, "k" * 40)
    a = cw.make_token("create_backend", "{}", "h")[0]
    monkeypatch.setattr(cw, "_process_key", None)
    assert cw.check_token(a, "create_backend", "{}", "h") is None          # same key: holds
    monkeypatch.delenv(cw.KEY_ENV)
    b = cw.make_token("create_backend", "{}", "h")[0]
    monkeypatch.setattr(cw, "_process_key", None)                          # a restart: a new random key
    assert cw.check_token(b, "create_backend", "{}", "h") == "does_not_match"


def test_the_token_and_the_key_are_never_logged(caplog, monkeypatch):
    key = "secret-key-for-the-test-" + "z" * 20
    monkeypatch.setenv(cw.KEY_ENV, key)
    fake = Fake()
    with caplog.at_level(logging.DEBUG):
        dry, out = asyncio.run(_token_flow(_server(fake), ARGS, ARGS))
        asyncio.run(_call(_server(fake), "create_backend", {**ARGS, "dry_run": False, "confirm_token": dry["confirm_token"] + "x"}))
    assert out["result"]["status"] == "Succeeded"
    text = caplog.text + "".join(str(r.args) for r in caplog.records)
    assert dry["confirm_token"] not in text and dry["confirm_token"].split(".")[2] not in text
    assert key not in text


# ------------------------------------------------------------------ the real tools, wrapped ----------------------------

@pytest.fixture
def fabric(monkeypatch):
    import golden_support as gs
    import requests

    from fabric_backend import server
    fake = gs.FakeFabric()
    for verb in ("get", "post", "patch"):
        monkeypatch.setattr(requests, verb, getattr(fake, verb))
    odbc = gs.fake_pyodbc()
    monkeypatch.setitem(sys.modules, "pyodbc", odbc)
    monkeypatch.setattr(server.auth, "fabric", lambda ctx: "fabric-token")
    monkeypatch.setattr(server.auth, "sql", lambda ctx: "sql-token")
    monkeypatch.setattr(server, "limiter", None)
    fake.odbc = odbc
    return fake


SRC = {"workspace": "demo", "source": "demo_lh", "schema": "shop"}


def _posts(fabric) -> list:
    return [c for c in fabric.calls if str(c).find("graphQLApis") >= 0 and "POST" in str(c).upper()]


def test_real_create_views_needs_the_token(fabric):
    tool = cw.wrap("create_views", cw.ORIGINALS["create_views"])
    held = json.loads(tool(**SRC, dry_run=False))
    assert held["kind"] == "confirm_needed" and fabric.odbc.ddl == []
    assert held["would_create"]["views_schema"] == "krusgraph" and held["would_create"]["counts"]["views"] >= 1
    assert all(n.startswith("vw_") for n in held["would_create"]["items"])
    shown = json.dumps(held["would_create"])                               # names and counts, no SQL, no rows
    assert "SELECT" not in shown and "CREATE" not in shown
    dry = json.loads(tool(**SRC))
    out = json.loads(tool(**SRC, dry_run=False, confirm_token=dry["confirm_token"]))
    assert out["result"]["status"] == "Succeeded" and fabric.odbc.ddl


def test_real_create_backend_needs_the_token(fabric):
    tool = cw.wrap("create_backend", cw.ORIGINALS["create_backend"])
    args = {**SRC, "name": "shop_api_v2"}
    before = len(fabric.created)
    held = json.loads(tool(**args, dry_run=False))
    assert held["kind"] == "confirm_needed" and len(fabric.created) == before
    assert held["would_create"]["item"] == "shop_api_v2" and held["would_create"]["action"] == "create"
    assert held["would_create"]["counts"] == {"tables": 7, "relationships": 7}
    dry = json.loads(tool(**args))
    assert dry["would"] == "create" and dry["confirm_token"]
    out = json.loads(tool(**args, dry_run=False, confirm_token=dry["confirm_token"]))
    assert out["result"]["status"] == "Succeeded" and len(fabric.created) == before + 1


# ------------------------------------------------------------------ the hosted server, switch on ------------------------

ON_SERVER = r'''
import asyncio, json, logging, sys
logging.basicConfig(level=logging.DEBUG, stream=sys.stderr)
sys.path.insert(0, "tests")
import golden_support as gs, requests
from fabric_backend import server
from mcp import Client
from mcp_types import ElicitResult
fake = gs.FakeFabric()
for v in ("get", "post", "patch"):
    setattr(requests, v, getattr(fake, v))
odbc = gs.fake_pyodbc()
sys.modules["pyodbc"] = odbc
server.auth.fabric = lambda ctx: "t"
server.auth.sql = lambda ctx: "t"
server.limiter = None
SRC = {"workspace": "demo", "source": "demo_lh", "schema": "shop"}
async def decline(c, p): return ElicitResult(action="decline")
async def accept(c, p): return ElicitResult(action="accept", content={"confirm": True})
def body(r): return json.loads(r.content[0].text)
async def main():
    out = {}
    for mode in ("legacy", "2026-07-28"):
        async with Client(server.mcp, mode=mode, elicitation_callback=decline) as c:
            out[mode + "_decline"] = body(await c.call_tool("create_views", {**SRC, "dry_run": False})).get("kind")
            out[mode + "_decline_ddl"] = len(odbc.ddl)
        async with Client(server.mcp, mode=mode) as c:
            out[mode + "_no_token"] = body(await c.call_tool("create_views", {**SRC, "dry_run": False})).get("kind")
            d = body(await c.call_tool("create_views", SRC))
            out["tokens"] = out.get("tokens", []) + [d["confirm_token"]]
            out[mode + "_token"] = body(await c.call_tool("create_views", {**SRC, "dry_run": False,
                                                                           "confirm_token": d["confirm_token"]})).get("result", {}).get("status")
        async with Client(server.mcp, mode=mode, elicitation_callback=accept) as c:
            out[mode + "_accept"] = body(await c.call_tool("create_views", {**SRC, "dry_run": False})).get("result", {}).get("status")
    print("RESULT " + json.dumps(out))
asyncio.run(main())
'''


def test_the_hosted_server_with_the_switch_on_asks_or_needs_the_token():
    env = {**os.environ, cw.SWITCH: "1", "PYTHONPATH": str(ROOT)}
    env.pop(cw.KEY_ENV, None)
    run = subprocess.run([sys.executable, "-c", ON_SERVER], env=env, capture_output=True, text=True, check=True, cwd=ROOT)
    line = [x for x in run.stdout.splitlines() if x.startswith("RESULT ")][-1]
    out = json.loads(line[len("RESULT "):])
    for mode in MODES:
        assert out[mode + "_decline"] == "not_confirmed" and out[mode + "_no_token"] == "confirm_needed"
        assert out[mode + "_token"] == "Succeeded" and out[mode + "_accept"] == "Succeeded"
    assert out["legacy_decline_ddl"] == 0                                  # declined: nothing ran
    logs = run.stderr + run.stdout.replace(line, "")
    for token in out["tokens"]:
        assert token.split(".")[2] not in logs                             # never in the server's logs
