"""SWALL3: KRUSGRAPH_SHORT_SCHEMAS takes the generated titles out of the input schemas in tools/list, and nothing else.

Every registered tool is compared, as listed; no network and no Fabric."""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from fabric_backend import server, short_schemas

FLAG = short_schemas.FLAG
ROOT = Path(__file__).resolve().parent.parent


def _listed(monkeypatch, value):
    monkeypatch.setenv("KRUSGRAPH_ADVANCED_TOOLS", "1")
    monkeypatch.delenv(FLAG, raising=False) if value is None else monkeypatch.setenv(FLAG, value)
    return [t.model_dump(mode="json", by_alias=True, exclude_none=True) for t in asyncio.run(server.mcp.list_tools())]


def _differences(before, after, path=()):
    """Every place where the two differ, as (path, before, after)."""
    if isinstance(before, dict) and isinstance(after, dict):
        for key in before.keys() | after.keys():
            if key not in after or key not in before:
                yield path + (key,), before.get(key), after.get(key)
            else:
                yield from _differences(before[key], after[key], path + (key,))
    elif isinstance(before, list) and isinstance(after, list) and len(before) == len(after):
        for i, (b, a) in enumerate(zip(before, after)):
            yield from _differences(b, a, path + (i,))
    elif before != after:
        yield path, before, after


@pytest.mark.parametrize("value", ["", "0", "off", "no"])
def test_off_the_listing_is_the_same_to_the_byte(monkeypatch, value):
    assert json.dumps(_listed(monkeypatch, value)) == json.dumps(_listed(monkeypatch, None))


def test_only_the_generated_titles_of_the_input_schemas_disappear(monkeypatch):
    before, after = _listed(monkeypatch, None), _listed(monkeypatch, "1")
    assert [t["name"] for t in before] == [t["name"] for t in after]
    gone = 0
    for b, a in zip(before, after):
        for path, was, now in _differences(b, a):
            assert path[0] == "inputSchema" and path[-1] == "title" and now is None, (b["name"], path)
            if len(path) == 2:
                assert was == b["name"] + "Arguments"
            else:                                                  # a property's own schema, never a property named title
                assert path[-3] == "properties" and was == short_schemas.generated(path[-2]), (b["name"], path)
            gone += 1
        assert list(b["inputSchema"].get("properties", {})) == list(a["inputSchema"].get("properties", {}))
        assert a["title"] == b["title"] and a["annotations"] == b["annotations"] and a["annotations"]["title"]
    assert gone > 400


def test_a_title_that_says_something_and_a_property_named_title_stay():
    schema = {"type": "object", "title": "Outer", "properties": {
        "title": {"type": "string", "title": "Title", "description": "d"},
        "name": {"type": "string", "title": "The item's name"},
        "a_b": {"anyOf": [{"type": "object", "title": "Kept", "properties": {"in_it": {"title": "In It", "type": "string"}}}],
                "title": "A B", "default": {"properties": {"x": {"title": "X"}}}}}}
    was = json.dumps(schema)
    got = short_schemas.without_titles(schema)
    assert got == {"type": "object", "title": "Outer", "properties": {
        "title": {"type": "string", "description": "d"},
        "name": {"type": "string", "title": "The item's name"},
        "a_b": {"anyOf": [{"type": "object", "title": "Kept", "properties": {"in_it": {"type": "string"}}}],
                "default": {"properties": {"x": {"title": "X"}}}}}}
    assert json.dumps(schema) == was                                # the registered schema is not changed


def test_a_call_is_answered_as_before(monkeypatch):
    answers = []
    for value in ("0", "1"):
        monkeypatch.setenv(FLAG, value)
        out = asyncio.run(server.mcp.call_tool("start", {"sample": True}))
        answers.append(json.dumps(out, default=lambda o: o.model_dump(mode="json") if hasattr(o, "model_dump") else str(o)))
    assert answers[0] == answers[1]


CHILD = """
import json
from starlette.testclient import TestClient
from fabric_backend import server
with TestClient(server.build_app()) as c:
    for path in ("/mcp", "/mcp/read"):
        r = c.post(path, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
                   headers={"accept": "application/json, text/event-stream", "host": "127.0.0.1:8000"})
        tools = json.loads([x[5:] for x in r.text.splitlines() if x.startswith("data:")][-1])["result"]["tools"]
        tools = [t for t in tools if t["annotations"].get("readOnlyHint")]
        print(len(tools), len(json.dumps({"tools": tools}, separators=(",", ":"), ensure_ascii=False)))
"""


def test_with_the_cards_every_tool_switch_fits_under_the_ceiling():
    """docs/SWITCHES.md: the read-only tools stay under the ceiling of tests/test_tool_descriptions.py at both addresses,
    counted as sent; without the short schemas they do not."""
    on = ["ADVANCED_TOOLS", "MCP_APPS", "OUTSIDE_FABRIC", "JOIN_TREE", "SWEEP", "SWEEP_APPLY", "INGEST_PLAN", "CHANGES",
          "MATCH_RECORDS", "REPO_HINTS", "MIGRATION_TOOLS"]
    env = {k: v for k, v in os.environ.items() if not k.startswith(("KRUSGRAPH_", "MCP_", "ENTRA_"))}
    env.update({f"KRUSGRAPH_{name}": "1" for name in on}, PYTHONPATH=str(ROOT))

    def sizes(**more):
        run = subprocess.run([sys.executable, "-c", CHILD], env={**env, **more}, cwd=ROOT, capture_output=True, text=True, timeout=300)
        assert run.returncode == 0, run.stderr[-2000:]
        return [tuple(map(int, line.split())) for line in run.stdout.splitlines()[-2:]]
    long, short = sizes(), sizes(**{FLAG: "1"})
    assert [n for n, _ in long] == [n for n, _ in short] and long[0][0] > 40
    assert max(size for _, size in short) <= 86_250 < long[0][1], (long, short)
