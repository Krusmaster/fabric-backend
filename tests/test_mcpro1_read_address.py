"""2026-12-22, round MCPRO1: the read-only MCP address /mcp/read for agents a customer builds (fabric_backend/read_address.py).

The address serves only tools that never write to Fabric and never return row values, chosen from the code's own
metadata (tool_status.py and the tools' annotations, as switches.py does for the whole server); a tool that is not
classified fails here. A creating tool called by name answers kind not_available_here with a link to /app; sample_rows
and query_graphql are absent; the sign-in is that of /mcp; the rate limits are those of /mcp; and /mcp's tools/list and
initialize are the same bytes with the address installed as without it. Throw-away keys and fakes; nothing here calls
Entra or Fabric."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

jwt = pytest.importorskip("jwt")
from starlette.testclient import TestClient  # noqa: E402

from fabric_backend import limits, read_address as ra, server, switches, tool_status  # noqa: E402
from fabric_backend.entra import challenge, protected_resource_metadata  # noqa: E402
from test_operations import ACCEPT, CFG, entra, keys, tok  # noqa: E402,F401  (Entra faked; list_workspaces without Fabric)
from test_golden import SRC, fabric  # noqa: E402,F401  (the hosted server against the synthetic shop workspace)

ROOT = Path(__file__).resolve().parents[1]
INIT = {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "mcpro1-test", "version": "1"}}


def _rpc(c, path, method, params=None, token=None, rid=1):
    headers = {**ACCEPT, **({"Authorization": f"Bearer {token}"} if token else {})}
    r = c.post(path, json={"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}}, headers=headers)
    assert r.status_code == 200, (path, r.status_code, r.text)
    return r, _payload(r.text)


def _payload(text: str) -> dict:
    lines = [ln[5:].strip() for ln in text.splitlines() if ln.startswith("data:")]
    return json.loads(lines[-1] if lines else text)


def _tools(c, path, token=None) -> list[dict]:
    return _rpc(c, path, "tools/list", token=token)[1]["result"]["tools"]


def _call(c, name, arguments=None, token=None, path=ra.PATH):
    result = _rpc(c, path, "tools/call", {"name": name, "arguments": arguments or {}}, token=token)[1]["result"]
    return result, json.loads(result["content"][0]["text"])


@pytest.fixture
def local(monkeypatch):
    """The server without Entra (a local run): /mcp and /mcp/read answer without a token."""
    monkeypatch.setattr(server.auth, "entra", None)
    with TestClient(server.build_app()) as c:
        yield c


# the hosted server's tools (switches.KNOWN also holds the local stdio server's, once mcp_server.py is imported)
HOSTED = {t.name: t.annotations for t in server.mcp._tool_manager.list_tools()}
CREATING = sorted(n for n, a in HOSTED.items() if switches.creates(n, a))


# ------------------------------------------------------------------ classification ---------------------------------

def test_every_registered_tool_is_classified_and_its_status_and_annotations_agree():
    """A new tool must have a status in tool_status.py with kind reads, draft or creates, and annotations whose
    read_only_hint says the same; else this fails (and the read address leaves the tool out: why_not says unclassified)."""
    assert len(HOSTED) >= 40
    for name, annotations in HOSTED.items():
        status = tool_status.STATUS.get(name)
        assert status is not None, f"{name} has no status in tool_status.py: classify it (reads, draft or creates)"
        assert annotations is not None and annotations.read_only_hint in (True, False), f"{name}: no read_only_hint"
        assert (status.kind == tool_status.CREATES) == (annotations.read_only_hint is False), (
            f"{name}: tool_status says {status.kind} but read_only_hint is {annotations.read_only_hint}")
        assert ra.why_not(name, annotations) != ra.UNCLASSIFIED, name


def test_the_selection_comes_from_the_metadata():
    assert {"create_backend", "create_semantic_model", "create_report", "create_ontology", "create_views",
            "create_data_agent", "create_silver_notebook", "create_gold_views", "create_pipeline", "create_drift_monitor",
            "publish_catalog"} <= set(CREATING)
    for name in CREATING:
        assert ra.why_not(name, HOSTED[name]) == ra.CREATES
    assert ra.why_not("sample_rows", HOSTED["sample_rows"]) == ra.ROW_VALUES
    assert ra.why_not("query_graphql", HOSTED["query_graphql"]) == ra.ROW_VALUES
    # fail closed: no status, a status that creates, or annotations that do not say read-only
    from mcp.types import ToolAnnotations
    ro = ToolAnnotations(read_only_hint=True)
    assert ra.why_not("brand_new_tool", ro) == ra.UNCLASSIFIED
    assert ra.why_not("list_tables", None) == ra.UNCLASSIFIED
    assert ra.why_not("list_tables", ToolAnnotations()) == ra.UNCLASSIFIED
    assert ra.why_not("list_tables", ToolAnnotations(read_only_hint=False)) == ra.CREATES
    assert ra.why_not("list_tables", ro) is None


# ------------------------------------------------------------------ discovery ---------------------------------------

def test_tools_list_shows_only_the_allowed_tools(local):
    main = {t["name"]: t for t in _tools(local, "/mcp")}
    read = {t["name"]: t for t in _tools(local, ra.PATH)}
    expected = [n for n in main if ra.served(n, HOSTED.get(n))]
    assert list(read) == expected and len(read) >= 30
    for name in CREATING + ["sample_rows", "query_graphql"]:
        assert name in main and name not in read, name
    assert not any(n.startswith("create_") for n in read)
    for name, t in read.items():
        assert t["annotations"]["readOnlyHint"] is True, name
        assert not set(ra.ROW_VALUE_FLAGS) & set(t["inputSchema"].get("properties", {})), name
        assert not set(ra.ROW_VALUE_FLAGS) & set(t["inputSchema"].get("required", [])), name
        assert t["description"] == main[name]["description"]
    # the flag is gone from the read listing only
    assert "show_personal_data" in main["gold_views_draft"]["inputSchema"]["properties"]
    assert "show_personal_data" not in read["gold_views_draft"]["inputSchema"]["properties"]


def test_the_default_listing_is_filtered_the_same_way(monkeypatch):
    monkeypatch.delenv("KRUSGRAPH_ADVANCED_TOOLS", raising=False)                   # SM4: the default listing
    monkeypatch.setattr(server.auth, "entra", None)
    with TestClient(server.build_app()) as c:
        main = [t["name"] for t in _tools(c, "/mcp")]
        read = [t["name"] for t in _tools(c, ra.PATH)]
    assert read == [n for n in main if ra.served(n, HOSTED.get(n))] and set(read) < set(main)


def test_initialize_says_the_address_is_read_only(local):
    _, body = _rpc(local, ra.PATH, "initialize", INIT)
    info, text = body["result"]["serverInfo"], body["result"]["instructions"]
    assert info["name"] == ra.NAME and "read-only" in info["name"] and "read-only" in info["title"]
    assert "read-only" in text and ra.PATH in text and ra.KIND in text and "sample_rows" in text
    _, main = _rpc(local, "/mcp", "initialize", INIT)
    assert main["result"]["serverInfo"]["name"] == "fabric-backend"
    assert main["result"]["instructions"] == server.mcp._lowlevel_server.instructions != text


# ------------------------------------------------------------------ refusals ----------------------------------------

@pytest.mark.parametrize("name", CREATING)
def test_each_creating_tool_is_refused_with_a_link_to_the_app(local, monkeypatch, name):
    from fabric_backend import ways_in
    monkeypatch.setattr(ways_in, "app_linked", lambda: True)
    monkeypatch.setenv("MCP_PUBLIC_URL", "https://example.test/mcp")
    for dry_run in (True, False):
        result, body = _call(local, name, {"workspace": "Sales", "source": "lh", "schema": "shop", "dry_run": dry_run})
        assert result["isError"] is True
        assert body["kind"] == "not_available_here" and name in body["error"] and body["hint"]
        assert body["open_in_app"] == "https://example.test/app"
        assert body["place"] == {"workspace": "Sales", "source": "lh", "schema": "shop"}


def test_without_the_app_the_refusal_names_no_link(local, monkeypatch):
    from fabric_backend import ways_in
    monkeypatch.setattr(ways_in, "app_linked", lambda: False)
    _, body = _call(local, "create_backend", {"workspace": "Sales", "source": "lh"})
    assert body["kind"] == "not_available_here" and "open_in_app" not in body


def test_a_refused_create_runs_nothing(local, monkeypatch):
    ran = []
    monkeypatch.setattr(server, "_headers", lambda ctx: ran.append(1) or {})
    for name in CREATING:
        _call(local, name, {"workspace": "Sales", "source": "lh", "dry_run": False})
    assert ran == []


@pytest.mark.parametrize("name", ["sample_rows", "query_graphql"])
def test_row_value_tools_are_absent_and_refused(local, name):
    assert name not in [t["name"] for t in _tools(local, ra.PATH)]
    result, body = _call(local, name, {"workspace": "Sales", "source": "lh", "table": "orders", "api": "a", "query": "{ x }"})
    assert result["isError"] is True and body["kind"] == "not_available_here" and "row values" in body["error"]
    assert "open_in_app" not in body


def test_a_row_value_flag_set_to_true_is_refused(local):
    result, body = _call(local, "gold_views_draft", {"workspace": "Sales", "source": "lh", "show_personal_data": True})
    assert result["isError"] is True and body["kind"] == "not_available_here" and "show_personal_data" in body["error"]


def test_an_unknown_name_gets_the_same_error_as_at_mcp(local):
    a, _ = _rpc(local, ra.PATH, "tools/call", {"name": "no_such_tool", "arguments": {}})
    b, _ = _rpc(local, "/mcp", "tools/call", {"name": "no_such_tool", "arguments": {}})
    assert _payload(a.text)["result"] == _payload(b.text)["result"]


def test_answers_lose_row_values_and_steps_to_tools_not_served_here():
    text = json.dumps({"summary": "s", "rows": [{"a": 1}, {"a": 2}], "nested": {"rows": [[1, 2]]},
                       "error": "the value 'ACME AB' did not convert", "hint": "h",
                       "next_steps": [{"tool": "create_backend"}, {"tool": "validate_plan"}, {"tool": "sample_rows"},
                                      "read the docs"]})
    body = json.loads(ra.answer_text(text))
    assert body["rows"] == {"count": 2, "values": switches.REMOVED} and body["nested"]["rows"]["count"] == 1
    assert "ACME" not in body["error"]
    assert body["next_steps"] == [{"tool": "validate_plan"}, "read the docs"]
    assert ra.answer_text("plain words") == "plain words"


def test_a_served_tool_answers_as_at_mcp(entra):
    with TestClient(server.build_app()) as c:
        a = tok(entra[0])
        assert _call(c, "list_workspaces", token=a)[1] == _call(c, "list_workspaces", token=a, path="/mcp")[1]


# ------------------------------------------------------------------ start, the guided path --------------------------

def test_start_is_listed_without_create_and_confirm(local):
    main = {t["name"]: t for t in _tools(local, "/mcp")}["start"]["inputSchema"]["properties"]
    read = {t["name"]: t for t in _tools(local, ra.PATH)}["start"]["inputSchema"]["properties"]
    assert {"create", "confirm"} <= set(main) and not {"create", "confirm"} & set(read)
    assert {"workspace", "source", "schema", "step", "plan", "sample"} <= set(read)


def _walk_tools(v):
    if isinstance(v, dict):
        if "tool" in v:
            yield v.get("tool"), (v.get("arguments") or {}) if isinstance(v.get("arguments"), dict) else {}
        for x in v.values():
            yield from _walk_tools(x)
    elif isinstance(v, list):
        for x in v:
            yield from _walk_tools(x)


@pytest.mark.parametrize("arguments", [{"step": "dry_run"}, {"step": "create"}, {"step": "done"}, {"step": "Dry_Run "},
                                       {"step": "decide", "confirm": True},
                                       {"step": "decide", "create": ["silver_shop"]}])
def test_start_never_offers_a_dry_run_or_create_on_real_data_shaped_fakes(fabric, monkeypatch, arguments):  # noqa: F811
    from fabric_backend import ways_in
    monkeypatch.setattr(ways_in, "app_linked", lambda: True)
    monkeypatch.setattr(server.auth, "entra", None)
    with TestClient(server.build_app()) as c:
        result, body = _call(c, "start", {**SRC, **arguments})
    assert result["isError"] is True and body["kind"] == "not_available_here"
    assert body["open_in_app"].endswith("/app") and body["place"] == SRC and "dry run" in body["error"].lower()


@pytest.mark.parametrize("step", ["", "check", "decide"])
def test_start_steps_point_to_the_app_instead_of_a_dry_run(fabric, monkeypatch, step):  # noqa: F811
    from fabric_backend import ways_in
    monkeypatch.setattr(ways_in, "app_linked", lambda: True)
    monkeypatch.setattr(server.auth, "entra", None)
    with TestClient(server.build_app()) as c:
        result, body = _call(c, "start", {**SRC, "step": step})
        _, main = _call(c, "start", {**SRC, "step": step}, path="/mcp")
    assert not result.get("isError") and "error" not in body
    for tool, args in _walk_tools({"actions": body.get("actions"), "after": body.get("after")}):
        assert ra.served(tool, HOSTED.get(tool)), tool
        assert not (tool == "start" and ra.start_refused(args)), args
    leads = [a for a in main.get("actions", []) + [main.get("after")] if ra._leads_to_building(a)]
    if leads:                                                      # /mcp offered the dry run: here, the app instead
        assert body["after"]["kind"] == "not_available_here" and body["after"]["open_in_app"].endswith("/app")
        assert body["after"]["place"] == SRC
    if step == "decide":
        assert leads, "the decide step at /mcp leads to the dry run"
    assert "create_" not in json.dumps(body.get("actions"))


def test_start_on_the_sample_stops_before_the_dry_run(local):
    _, body = _call(local, "start", {"sample": True, "step": "decide"})
    assert body["after"]["kind"] == "not_available_here"
    assert all(not ra._leads_to_building(a) for a in body["actions"])
    assert _call(local, "start", {"sample": True, "step": "dry_run"})[1]["kind"] == "not_available_here"


# ------------------------------------------------------------------ sign-in and limits ------------------------------

def test_the_sign_in_is_that_of_mcp(entra):
    priv = entra[0]
    with TestClient(server.build_app()) as c:
        for path in ("/mcp", ra.PATH):
            r = c.post(path, json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": INIT}, headers=ACCEPT)
            assert r.status_code == 401 and r.headers["www-authenticate"] == challenge(CFG), path
            r = c.post(path, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
                       headers={**ACCEPT, "Authorization": "Bearer x.y.z"})
            assert r.status_code == 401 and r.headers["www-authenticate"] == challenge(CFG, "invalid_token"), path
            r = c.post(path, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
                       headers={**ACCEPT, "Authorization": "Bearer " + tok(priv, tid="cccccccc-0000-0000-0000-000000000000",
                                                                            )[:-4] + "AAAA"})
            assert r.status_code == 401, path
            assert _rpc(c, path, "initialize", INIT, token=tok(priv))[0].status_code == 200
        # a browser without a token: the same 401, no page
        assert c.get(ra.PATH, headers={"Accept": "text/html"}).status_code == 401
        # the same protected resource metadata: the same resource (audience), authorization server and scopes
        for path in ("/.well-known/oauth-protected-resource", "/.well-known/oauth-protected-resource/mcp",
                     "/.well-known/oauth-protected-resource/mcp/read"):
            assert c.get(path).json() == protected_resource_metadata(CFG), path


def test_the_rate_limits_are_those_of_mcp(entra, monkeypatch):
    monkeypatch.setattr(server, "limiter", limits.Limiter([(2, 60)], [(10, 60)]))
    with TestClient(server.build_app()) as c:
        a = tok(entra[0], oid="alice")
        assert "workspaces" in _call(c, "list_workspaces", token=a, path="/mcp")[1]
        assert "workspaces" in _call(c, "list_workspaces", token=a)[1]                   # the same bucket at both
        assert _call(c, "list_workspaces", token=a)[1]["kind"] == "rate_limited"
        assert _call(c, "list_workspaces", token=a, path="/mcp")[1]["kind"] == "rate_limited"


# ------------------------------------------------------------------ /mcp unchanged ----------------------------------

def _main_bytes(c, token=None):
    return (_rpc(c, "/mcp", "tools/list", token=token)[0].text, _rpc(c, "/mcp", "initialize", INIT, token=token)[0].text)


@pytest.mark.parametrize("advanced", [True, False])
def test_mcp_is_the_same_bytes_with_the_read_address_as_without(monkeypatch, advanced):
    if not advanced:
        monkeypatch.delenv("KRUSGRAPH_ADVANCED_TOOLS", raising=False)
    monkeypatch.setattr(server.auth, "entra", None)
    with TestClient(server.build_app()) as c:
        with_it = _main_bytes(c)
        _tools(c, ra.PATH)                                       # listing the read address changes nothing shared
        _call(c, "gold_views_draft", {"workspace": "w", "source": "s"})
        assert _main_bytes(c) == with_it
        assert c.post(ra.PATH, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
                      headers=ACCEPT).status_code == 200
    monkeypatch.setattr(server, "_read_only_address", lambda app, host: None)
    with TestClient(server.build_app()) as c:
        assert _main_bytes(c) == with_it
        assert c.post(ra.PATH, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
                      headers=ACCEPT).status_code == 404


# ------------------------------------------------------------------ docs ----------------------------------------------

def test_the_docs_describe_the_address_without_claiming_a_test():
    from fabric_backend import discovery, pages
    docs = pages.docs_md()
    section = docs.split("### Read-only address for agents you build yourself", 1)[1].split("\n### ", 1)[0]
    assert "/mcp/read" in section and ra.KIND in section and "untested" in section.lower()
    assert "Foundry" in section and "Copilot Studio" in section and "{{" not in section
    for name in ("sample_rows", "query_graphql", "publish_catalog", "show_personal_data"):
        assert name in section, name
    llms = discovery.llms_txt()
    line = next(ln for ln in llms.splitlines() if "/mcp/read" in ln)
    assert "untested" in line and ra.KIND in line and "#read-only-address-for-agents-you-build-yourself" in line
    for text in (section, line):
        low = text.lower()
        assert not re.search(r"(?<!un)tested with", low)
        for banned in ("works with", "verified", "validated", "certified", "seamless", "the only",
                       "one-click", "official", "partner", "proven"):
            assert banned not in low, banned
