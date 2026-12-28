"""2026-12-26, round FOLLOW1: confirmed writes (KRUSGRAPH_CONFIRM_WRITES, confirm_writes.py) and progress
(KRUSGRAPH_PROGRESS, tool_result.py) in the creating tools CONFIRM1 and MCPERR1 left out: create_semantic_model,
create_report, create_ontology, create_data_agent, create_silver_notebook, create_gold_views, create_pipeline,
create_drift_monitor and publish_catalog.

- Both switches off: the registered tool is the module's own function, the listing has no confirm_token, and the answer
  through the MCP client is the module function's answer (tests/test_golden.py holds the golden files; run it next to
  this file).
- Switch on, the token (no elicitation), per tool: missing, valid, for other arguments and for another tool. Nothing is
  sent to Fabric unless the token holds.
- Switch on, elicitation (the python-sdk's in-process client with an elicitation callback), per tool: accept writes,
  decline writes nothing; the form names items, the workspace and counts, no SQL and no rows.
- Progress with a progressToken and KRUSGRAPH_PROGRESS=1, per tool: the main steps; nothing without a token.
- With the switch on the module's function, which the Fabric workload's editor calls, is not wrapped.
Fabric is the recorded shop of tests/golden_support.py; nothing reaches the network.
"""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from mcp import Client
from mcp.server.mcpserver import MCPServer
from mcp_types import ElicitResult
from test_golden import (  # noqa: F401  (the hosted server against the synthetic shop workspace)
    SRC,
    fabric,
)

from fabric_backend import confirm_writes as cw
from fabric_backend import server, tool_result

ROOT = Path(__file__).resolve().parents[1]

# The nine tools of this round and arguments the recorded shop answers.
CALLS = {
    "create_semantic_model": {**SRC, "name": "shop_model_v2"},
    "create_report": {"workspace": "demo", "model": "shop_model", "name": "shop_report"},
    "create_ontology": {**SRC, "name": "shop_onto"},
    "create_data_agent": {**SRC, "name": "shop_agent"},
    "create_silver_notebook": {**SRC, "name": "shop_silver"},
    "create_gold_views": {**SRC, "name": "shop_gold"},
    "create_pipeline": {**SRC, "name": "shop_pipe"},
    "create_drift_monitor": {**SRC, "name": "shop_drift"},
    "publish_catalog": dict(SRC),
}
TOOLS = sorted(CALLS)
OTHER_NAME = {"publish_catalog": ("owner", "data team")}  # an argument that changes the call; else the item's name


@pytest.fixture(autouse=True)
def _switches_off(monkeypatch):
    for name in (cw.SWITCH, tool_result.PROGRESS, tool_result.IS_ERROR):
        monkeypatch.delenv(name, raising=False)


def _sent(fabric) -> int:  # noqa: F811
    """Calls that would change Fabric: POST and PATCH, but not getDefinition (a read the report's dry run makes)."""
    return sum(1 for m, path in fabric.calls if m.upper() in ("POST", "PATCH") and "getDefinition" not in path)


def _no_clock(text: str) -> dict:
    data = json.loads(text)
    (data.get("name_check") or {}).pop("checked_at", None)   # create_report's dry run says when it checked the name
    return data


def _other(tool: str) -> dict:
    key, value = OTHER_NAME.get(tool, ("name", CALLS[tool].get("name", "x") + "_other"))
    return {**CALLS[tool], key: value}


def test_all_nine_tools_are_opted_in():
    assert set(TOOLS) <= set(cw.OPT_IN)
    assert set(cw.OPT_IN) == set(TOOLS) | {"create_backend", "create_views"}
    for tool in TOOLS:
        assert tool in cw.ORIGINALS


# ------------------------------------------------------------------ both switches off ---------------------------------

def _registered_chain(tool: str) -> list:
    fn, chain = server.mcp._tool_manager._tools[tool].fn, []
    while fn is not None:
        chain.append(fn)
        fn = getattr(fn, "__wrapped__", None)
    return chain


@pytest.mark.parametrize("tool", TOOLS)
def test_off_the_registered_tool_is_the_module_function(tool):
    """Off, opt_in hands fn back and _titled_tool registers the same guarded function as before: one object."""
    assert any(f is getattr(server, tool) for f in _registered_chain(tool))
    assert cw.opt_in(tool, cw.ORIGINALS[tool]) is cw.ORIGINALS[tool]


def _mcp(name: str, args: dict, token=None, seen=None):
    async def on_progress(progress, total, message):
        if seen is not None:
            seen.append((progress, total, message))

    async def go():
        async with Client(server.mcp) as c:
            return await c.call_tool(name, args, progress_callback=on_progress,
                                     **({"meta": {"progress_token": token}} if token is not None else {}))
    return asyncio.run(go())


@pytest.mark.parametrize("tool", TOOLS)
def test_off_the_answer_is_the_module_functions_and_progress_changes_no_byte(tool, fabric, monkeypatch):  # noqa: F811
    fn = getattr(server, tool)
    direct = _no_clock(server._directory.bounded(fn(**CALLS[tool]), tool, server._directory.takes(fn)))   # DIR1: what the host receives
    plain = _mcp(tool, CALLS[tool])
    assert _no_clock(plain.content[-1].text) == direct
    assert "confirm_token" not in plain.content[-1].text
    monkeypatch.setenv(tool_result.PROGRESS, "1")
    seen: list = []
    stepped = _mcp(tool, CALLS[tool], token="t-1", seen=seen)
    assert seen                                                           # progress went out ...
    assert _no_clock(stepped.content[-1].text) == _no_clock(plain.content[-1].text)   # ... and the answer is the same


# ------------------------------------------------------------------ on: the token -------------------------------------

def _wrapped(tool: str):
    return cw.wrap(tool, cw.ORIGINALS[tool])


@pytest.mark.parametrize("tool", TOOLS)
def test_token_missing_is_confirm_needed_and_sends_nothing(tool, fabric):  # noqa: F811
    before = _sent(fabric)
    held = json.loads(_wrapped(tool)(**CALLS[tool], dry_run=False))
    assert held["kind"] == "confirm_needed" and held["reason"] == "missing" and "error" not in held
    assert _sent(fabric) == before
    would = held["would_create"]
    assert would["workspace"] == CALLS[tool]["workspace"] and would["counts"]
    shown = json.dumps(would)                                             # names and counts: no SQL, no rows, no code
    for word in ("SELECT", "CREATE ", "import ", "spark", "@"):
        assert word not in shown, (tool, word)


@pytest.mark.parametrize("tool", TOOLS)
def test_token_valid_lets_the_tool_answer(tool, fabric, monkeypatch):  # noqa: F811
    tool_fn = _wrapped(tool)
    dry = json.loads(tool_fn(**CALLS[tool]))
    assert dry["confirm_token"].startswith("kgc1.") and dry["confirm_expires_at"].endswith("Z")
    step = "confirm_step" if tool == "publish_catalog" else "confirm"     # publish_catalog keeps its own confirm
    assert "confirm_token" in dry[step]
    before = _sent(fabric)
    extra = {"confirm": dry["confirm"]} if tool == "publish_catalog" else {}
    out = json.loads(tool_fn(**CALLS[tool], **extra, dry_run=False, confirm_token=dry["confirm_token"]))
    assert out.get("kind") not in ("confirm_needed", "not_confirmed"), out
    if tool == "publish_catalog":                                         # its own guard answers: no workspace allowed
        assert out["kind"] == "not_allowed"
    else:
        assert _sent(fabric) > before, tool                               # the write went to the (recorded) Fabric


@pytest.mark.parametrize("tool", TOOLS)
def test_token_for_other_arguments_is_confirm_needed(tool, fabric):  # noqa: F811
    tool_fn = _wrapped(tool)
    token = json.loads(tool_fn(**CALLS[tool]))["confirm_token"]
    before = _sent(fabric)
    out = json.loads(tool_fn(**_other(tool), dry_run=False, confirm_token=token))
    assert out["kind"] == "confirm_needed" and out["reason"] == "does_not_match", out
    assert _sent(fabric) == before


@pytest.mark.parametrize("tool", TOOLS)
def test_token_of_another_tool_is_confirm_needed(tool, fabric):  # noqa: F811
    other = "create_silver_notebook" if tool != "create_silver_notebook" else "create_gold_views"
    token = json.loads(_wrapped(other)(**{**CALLS[other], "workspace": CALLS[tool]["workspace"]}))["confirm_token"]
    before = _sent(fabric)
    out = json.loads(_wrapped(tool)(**CALLS[tool], dry_run=False, confirm_token=token))
    assert out["kind"] == "confirm_needed" and out["reason"] == "does_not_match"
    assert _sent(fabric) == before


def test_the_tools_own_confirm_codes_are_not_part_of_the_arguments():
    """publish_catalog's confirm and create_pipeline's confirm_jobs are empty in the dry run and set in the write."""
    for tool, key in (("publish_catalog", "confirm"), ("create_pipeline", "confirm_jobs")):
        fn = cw.ORIGINALS[tool]
        assert cw.normalized_args(fn, {**CALLS[tool], key: "abc"}, tool) == cw.normalized_args(fn, CALLS[tool], tool)
        assert cw.normalized_args(fn, {**CALLS[tool], key: "abc"}) != cw.normalized_args(fn, CALLS[tool])


def test_what_a_dry_run_leaves_out_is_in_the_plan_hash(fabric):  # noqa: F811
    """create_pipeline's dry run leaves notebooks out to fit one answer; the hash covers their text all the same."""
    fn = cw.ORIGINALS["create_pipeline"]
    text, extra = cw._dry_with_unshown(fn, {**CALLS["create_pipeline"], "dry_run": True})
    shown = json.loads(text)
    left_out = [n["name"] for n in shown["notebooks"] if "omitted" in n]
    assert left_out, "the recorded shop's pipeline no longer leaves a notebook out; pick a bigger case"
    assert set(extra["notebooks"]) == {n["name"] for n in shown["notebooks"]}
    assert all(extra["notebooks"][n] for n in left_out)
    _facts, plan = cw._pipeline(shown, CALLS["create_pipeline"])
    changed = {**extra, "notebooks": {**extra["notebooks"], left_out[0]: extra["notebooks"][left_out[0]] + "\n# changed"}}
    assert cw._digest(plan, extra) != cw._digest(plan, changed)
    assert cw.unshown("x", 1) is None                                     # outside a dry run of the wrapper: nothing kept


def test_unshown_is_collected_for_the_tools_that_cut_their_answer(fabric):  # noqa: F811
    for tool, key in (("create_semantic_model", "parts"), ("create_ontology", "parts"), ("create_gold_views", "gold"),
                      ("create_drift_monitor", "monitor"), ("create_pipeline", "notebooks")):
        _text, extra = cw._dry_with_unshown(cw.ORIGINALS[tool], {**CALLS[tool], "dry_run": True})
        assert extra.get(key), tool


# ------------------------------------------------------------------ on: elicitation -----------------------------------

def _elicit_server() -> MCPServer:
    srv = MCPServer("follow1-test")
    for tool in TOOLS:
        srv.tool(name=tool)(_wrapped(tool))
    return srv


def _ask(srv, tool, args, action, content=None, seen=None, mode="legacy"):
    async def callback(context, params):
        if seen is not None:
            seen.append(params)
        return ElicitResult(action=action, content=content)

    async def go():
        async with Client(srv, mode=mode, elicitation_callback=callback) as c:
            result = await c.call_tool(tool, args)
            assert not result.is_error, result
            return json.loads(result.content[-1].text)
    return asyncio.run(go())


@pytest.mark.parametrize("tool", TOOLS)
def test_elicitation_accept_writes(tool, fabric):  # noqa: F811
    seen: list = []
    before = _sent(fabric)
    out = _ask(_elicit_server(), tool, {**CALLS[tool], "dry_run": False}, "accept", {"confirm": True}, seen)
    assert len(seen) == 1
    msg = seen[0].message
    assert f"Krusgraph {tool} will" in msg and repr(CALLS[tool]["workspace"]) in msg and "unless you confirm" in msg
    for word in ("SELECT", "CREATE ", "import ", "spark"):
        assert word not in msg, (tool, word)
    assert out.get("kind") not in ("confirm_needed", "not_confirmed"), out
    if tool == "publish_catalog":
        assert out["kind"] == "not_allowed"                              # its own guard: no workspace allowed here
    else:
        assert _sent(fabric) > before, tool


@pytest.mark.parametrize("tool", TOOLS)
@pytest.mark.parametrize("action,content", [("decline", None), ("accept", {"confirm": False})])
def test_elicitation_decline_writes_nothing(tool, action, content, fabric):  # noqa: F811
    before = _sent(fabric)
    out = _ask(_elicit_server(), tool, {**CALLS[tool], "dry_run": False}, action, content)
    assert out["kind"] == "not_confirmed" and out["dry_run"] is False and "error" not in out
    assert out["would_create"]["workspace"] == CALLS[tool]["workspace"]
    assert _sent(fabric) == before


@pytest.mark.parametrize("tool", ["create_semantic_model", "create_pipeline", "publish_catalog"])
def test_elicitation_in_the_2026_07_28_form(tool, fabric):  # noqa: F811
    out = _ask(_elicit_server(), tool, {**CALLS[tool], "dry_run": False}, "decline", mode="2026-07-28")
    assert out["kind"] == "not_confirmed"


@pytest.mark.parametrize("tool", TOOLS)
def test_elicitation_dry_run_asks_nothing(tool, fabric):  # noqa: F811
    seen: list = []
    out = _ask(_elicit_server(), tool, CALLS[tool], "accept", {"confirm": True}, seen)
    assert seen == [] and "confirm_token" not in out


def test_form_texts_name_items_and_counts():
    assert cw.message("create_report", {"item": "r", "item_type": "Power BI report", "action": "create", "workspace": "w",
                                        "source": "", "model": "m", "counts": {"pages": 1, "visuals": 6}}) == (
        "Krusgraph create_report will create the Power BI report 'r' on the semantic model 'm', in workspace 'w' "
        "(1 pages, 6 visuals). Nothing changes in Fabric unless you confirm.")
    assert cw.message("create_pipeline", {"items": ["a", "b"], "item_type": "items (notebooks and a data pipeline)",
                                          "action": "create or update", "workspace": "w", "source": "s",
                                          "counts": {"notebooks": 1, "data pipelines": 1}}) == (
        "Krusgraph create_pipeline will create or update 2 items (notebooks and a data pipeline): a, b, in workspace 'w' "
        "from source 's' (1 notebooks, 1 data pipelines). Nothing changes in Fabric unless you confirm.")


# ------------------------------------------------------------------ progress ------------------------------------------

DRY_STEPS = ["plan read", "definition built"]
WRITE_STEPS = ["plan read", "definition built", "sending to Fabric", "Fabric answered"]


@pytest.mark.parametrize("tool", TOOLS)
def test_progress_with_a_token_reports_the_main_steps_of_a_dry_run(tool, fabric, monkeypatch):  # noqa: F811
    monkeypatch.setenv(tool_result.PROGRESS, "1")
    seen: list = []
    _mcp(tool, CALLS[tool], token="t-1", seen=seen)
    assert [m for _, _, m in seen] == DRY_STEPS
    assert all(t == tool_result.CREATE_TOTAL for _, t, _ in seen)


@pytest.mark.parametrize("tool", TOOLS)
def test_progress_with_a_token_reports_the_send_and_the_answer(tool, fabric, monkeypatch):  # noqa: F811
    monkeypatch.setenv(tool_result.PROGRESS, "1")
    if tool == "publish_catalog":                    # the recorded shop has no catalog writes: let the guard pass
        from fabric_backend import catalog_publish
        monkeypatch.setattr(catalog_publish._writes, "check_write", lambda *a: None)
        monkeypatch.setattr(catalog_publish, "apply", lambda *a: {"results": [], "undo": []})
    seen: list = []
    _mcp(tool, {**CALLS[tool], "dry_run": False}, token="t-1", seen=seen)
    assert [m for _, _, m in seen] == WRITE_STEPS, seen
    assert [p for p, _, _ in seen] == [1, 2, 3, 4]


@pytest.mark.parametrize("tool", TOOLS)
@pytest.mark.parametrize("token,switch", [(None, "1"), ("t-1", None)])
def test_no_progress_without_a_token_or_the_switch(tool, token, switch, fabric, monkeypatch):  # noqa: F811
    if switch:
        monkeypatch.setenv(tool_result.PROGRESS, switch)
    sent: list = []
    monkeypatch.setattr(tool_result._Reporter, "send", lambda self, *a: sent.append(a))
    seen: list = []
    _mcp(tool, CALLS[tool], token=token, seen=seen)
    assert seen == [] and sent == []


def test_create_ontology_now_reports_all_four_steps(fabric, monkeypatch):  # noqa: F811
    monkeypatch.setenv(tool_result.PROGRESS, "1")
    seen: list = []
    _mcp("create_ontology", {**CALLS["create_ontology"], "dry_run": False}, token="t-1", seen=seen)
    assert [m for _, _, m in seen] == WRITE_STEPS


# ------------------------------------------------------------------ the hosted server, switch on -----------------------

ON_SERVER = r'''
import asyncio, inspect, json
from fabric_backend import server, confirm_writes as cw
tools = {t.name: t for t in asyncio.run(server._list_every_tool())}
out = {}
for n in sorted(cw.OPT_IN):
    out[n] = {"listed": "confirm_token" in tools[n].input_schema["properties"],
              "module": "confirm_token" in inspect.signature(getattr(server, n)).parameters}
print("RESULT " + json.dumps(out))
'''


def test_on_the_mcp_tool_asks_and_the_editors_function_does_not():
    """The Fabric workload's editor calls server.create_semantic_model and the others itself, after its own review and
    Create; with the switch on the MCP tool has confirm_token and the module's function stays the tool as before."""
    env = {**os.environ, cw.SWITCH: "1", "PYTHONPATH": str(ROOT)}
    run = subprocess.run([sys.executable, "-c", ON_SERVER], env=env, capture_output=True, text=True, check=True, cwd=ROOT)
    line = [x for x in run.stdout.splitlines() if x.startswith("RESULT ")][-1]
    out = json.loads(line[len("RESULT "):])
    for tool in TOOLS:
        assert out[tool] == {"listed": True, "module": False}, tool
    for tool in ("create_backend", "create_views"):                       # CONFIRM1's two, registered as CONFIRM1 did
        assert out[tool]["listed"] is True
