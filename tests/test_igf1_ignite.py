"""IGF1 (14 December 2026): three small additions from Microsoft Fabric's Ignite 2026 releases behind one operator
switch, KRUSGRAPH_IGNITE, off by default (fabric_backend/ignite.py, docs/IGNITE.md).

Off: tools/list, every tool answer and the website are byte for byte as before (the golden listing,
tests/golden/hosted_listing.json, is unchanged; the answers below are compared with the switch off and on).
On: (1) retired by PERM1 (22 December 2026): plan_backend's and validate_plan's refresh_metadata is no longer listed,
on or off, and is accepted as an alias of TBL1's sync_sql_endpoint=true (table_gap.sync, the answer's sql_endpoint_sync);
(2) create_data_agent's semantic_model adds the semantic model as another data
source (a dry run first); (3) an answer of kind capacity or throttled names workspace-level surge protection.

Synthetic data only (the shop of seed.py, the SAP demo in SQLite); Fabric's REST API is replaced by test doubles; no
network. None of these calls has been tried against a Fabric tenant by us.
"""
import asyncio
import json
import re

import pytest
import requests

from fabric_backend import errors, evidence, ignite, sap_demo, server
from fabric_backend.infer import plan
from test_creating_tools import FakeFabric, Resp, WS, shop  # noqa: F401  (the shop source and the staging API in memory)

EP = "55555555-5555-5555-5555-555555555555"
MODEL = {"id": "66666666-6666-6666-6666-666666666666", "displayName": "shop_model", "type": "SemanticModel",
         "description": "Created by Krusgraph from shop_lh (shop)"}
NEVER = re.compile(r"\bintegrated\b|\bpartner|\bcertified\b|validated by Microsoft|\bworks with\b|one-click|the only\b|"
                   r"\bfaster\b|\bsaves?\b|\bsaving|\bcost|\bspeed|\bquick|\bproven\b|generally available|\bGA\b|seamless|"
                   r"self-learning", re.I)


@pytest.fixture
def off(monkeypatch):
    monkeypatch.delenv(ignite.ENV, raising=False)


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv(ignite.ENV, "1")


def test_the_switch_is_off_by_default_and_reads_the_usual_words(monkeypatch):
    monkeypatch.delenv(ignite.ENV, raising=False)
    assert ignite.on() is False
    for v, want in (("1", True), ("on", True), ("TRUE", True), ("yes", True), ("0", False), ("", False), ("off", False)):
        assert ignite.on({ignite.ENV: v}) is want


# ------------------------------------------------------------------ the listing ----------------------------------------

def _props(name: str) -> set:
    tools = asyncio.run(server.mcp.list_tools())
    return set(next(t for t in tools if t.name == name).input_schema["properties"])


def test_off_the_new_parameters_are_not_listed_on_they_are(monkeypatch):
    monkeypatch.delenv(ignite.ENV, raising=False)
    for tool, params in ignite.PARAMS.items():
        assert not set(params) & _props(tool)
    monkeypatch.setenv(ignite.ENV, "1")
    for tool, params in ignite.PARAMS.items():
        assert set(params) <= _props(tool)
    monkeypatch.delenv(ignite.ENV)
    assert "semantic_model" not in _props("create_data_agent")          # the registered tool itself was not changed


def test_refresh_metadata_is_never_listed_switch_on_or_off(monkeypatch):
    """PERM1: the undocumented alias stays out of tools/list whatever KRUSGRAPH_IGNITE says."""
    assert ignite.HIDDEN == {"plan_backend": ("refresh_metadata",), "validate_plan": ("refresh_metadata",)}
    for value in ("", "1"):
        monkeypatch.setenv(ignite.ENV, value)
        for tool in ignite.HIDDEN:
            assert "refresh_metadata" not in _props(tool), (tool, value)
    import inspect
    for tool in ("plan_backend", "validate_plan"):                     # still accepted by the function itself
        assert "refresh_metadata" in inspect.signature(getattr(server, tool)).parameters


def test_off_the_listing_equals_the_golden_file(monkeypatch):
    """The same comparison as tests/test_golden.py's hosted listing, here with the switch explicitly off."""
    import inspect
    from pathlib import Path
    monkeypatch.delenv(ignite.ENV, raising=False)
    for k in ("KRUSGRAPH_ADVANCED_TOOLS", "KRUSGRAPH_CHANGES", "KRUSGRAPH_MATCH_RECORDS"):
        monkeypatch.delenv(k, raising=False)
    golden = json.loads((Path(__file__).parent / "golden" / "hosted_listing.json").read_text(encoding="utf-8"))
    tools = asyncio.run(server.mcp.list_tools())
    listed = {t.name: json.loads(t.model_dump_json(exclude_none=True)) for t in tools}
    for entry in golden["tools"]:
        if entry["name"] in listed:
            got = listed[entry["name"]]
            got["description"] = inspect.cleandoc(got.get("description") or "")
            assert got["input_schema"] == entry["input_schema"], entry["name"]


# ------------------------------------------------------------------ (1) metadata sync ----------------------------------

class Lake:
    """The lakehouse and the SQL endpoint's refreshMetadata, in memory, with the order of calls and reads."""

    def __init__(self, refresh=None, result=None, op_status="Succeeded"):
        self.calls, self.refresh, self.result, self.op_status = [], refresh, result, op_status

    def hit(self, method, url, **k):
        path = url.split("/v1/")[1]
        self.calls.append((method, path, k.get("json")))
        if method == "get" and re.search(r"workspaces/[^/]+/lakehouses/lh-1$", path):
            return Resp(200, {"id": "lh-1", "properties": {"sqlEndpointProperties": {"id": EP, "provisioningStatus": "Success"}}})
        if method == "post" and path.endswith(f"sqlEndpoints/{EP}/refreshMetadata"):
            return self.refresh or Resp(200, {"value": [{"tableName": "orders", "status": "Success"},
                                                       {"tableName": "returns", "status": "Failure",
                                                        "error": {"errorCode": "DeltaTableNotFound", "message": "x"}}]})
        if method == "get" and path == "operations/op-1":
            return Resp(200, {"status": self.op_status})
        if method == "get" and path == "operations/op-1/result":
            return Resp(200, self.result or {"value": [{"tableName": "orders", "status": "Success"}]})
        return Resp(404, {"errorCode": "NotFound"})


@pytest.fixture
def lake(monkeypatch, shop):  # noqa: F811
    def install(**kw):
        f = Lake(**kw)
        for m in ("get", "post"):
            monkeypatch.setattr(requests, m, (lambda method: lambda url, **k: f.hit(method, url, **k))(m))
        real = server._execute_factory

        def reading(item, tok):
            f.calls.append(("read", "sql", None))
            return real(item, tok)
        monkeypatch.setattr(server, "_execute_factory", reading)
        return f
    return install


def _posts(f):
    return [c for c in f.calls if c[0] == "post"]


@pytest.mark.parametrize("switch", ["", "1"])
def test_plan_backend_without_the_alias_sends_nothing_and_offers_no_igf1_refresh(switch, monkeypatch, lake, shop):  # noqa: F811
    """PERM1: IGF1's own offer (sql_endpoint_metadata) is gone, switch on or off; TBL1's table_gap offers the sync."""
    monkeypatch.setenv(ignite.ENV, switch)
    f = lake()
    out = json.loads(server.plan_backend(*shop, schema="shop"))
    assert "sql_endpoint_metadata" not in out and "sql_endpoint_sync" not in out and out["summary"]
    assert not _posts(f)


@pytest.mark.parametrize("switch", ["", "1"])
def test_refresh_metadata_true_is_the_sync_sql_endpoint_alias(switch, monkeypatch, lake, shop):  # noqa: F811
    """PERM1: refresh_metadata=true does what sync_sql_endpoint=true does (table_gap.sync before the read, its outcome
    under sql_endpoint_sync, and the table comparison as when the sync was asked for), whatever KRUSGRAPH_IGNITE says."""
    monkeypatch.setenv(ignite.ENV, switch)
    f = lake()
    out = json.loads(server.plan_backend(*shop, schema="shop", refresh_metadata=True))
    s = out["sql_endpoint_sync"]
    assert s["state"] == "synced" and s["tables"] == {"Success": 1, "Failure": 1}
    assert s["not_synced"] == [{"table": "returns", "status": "Failure", "error": "DeltaTableNotFound"}]
    assert "sql_endpoint_metadata" not in out and out["summary"]          # the plan is there as always
    kinds = [c[0] for c in f.calls]
    post = next(i for i, c in enumerate(f.calls) if c[0] == "post")
    assert f.calls[post][2] == {} and "read" in kinds[post:] and "read" not in kinds[:post]   # empty body: all tables; then read
    assert len(_posts(f)) == 1
    # the same outcome sync_sql_endpoint=true gives on list_tables, which is the documented way
    f2 = lake()
    listed = json.loads(server.list_tables(*shop, schema="shop", sync_sql_endpoint=True))
    assert listed["sql_endpoint_sync"] == s and len(_posts(f2)) == 1


def test_a_long_running_sync_is_waited_for_and_its_result_read(lake, shop, monkeypatch):  # noqa: F811
    f = lake(refresh=Resp(202, None, {"x-ms-operation-id": "op-1", "Retry-After": "1", "Location": "x"}))
    s = json.loads(server.plan_backend(*shop, schema="shop", refresh_metadata=True))["sql_endpoint_sync"]
    assert s["state"] == "synced" and s["operation"] == "op-1" and s["tables"] == {"Success": 1}
    assert ("get", "operations/op-1/result", None) in f.calls
    lake(refresh=Resp(202, None, {"x-ms-operation-id": "op-1"}), op_status="Failed")
    s = json.loads(server.plan_backend(*shop, schema="shop", refresh_metadata=True))["sql_endpoint_sync"]
    assert s["state"] == "failed" and s["kind"] == "fabric_failed"


def test_a_refused_sync_is_said_and_the_plan_still_answers(lake, shop):  # noqa: F811
    lake(refresh=Resp(403, {"errorCode": "InsufficientScopes", "message": "scope"}))
    out = json.loads(server.plan_backend(*shop, schema="shop", refresh_metadata=True))
    s = out["sql_endpoint_sync"]
    assert s["state"] == "failed" and s["kind"] == "consent" and "Item.ReadWrite.All" in json.dumps(s)
    assert out["summary"] and "kind" not in out


def test_a_source_that_is_not_a_lakehouse_gets_the_sync_refusal_and_nothing_is_sent(lake, shop, monkeypatch):  # noqa: F811
    f = lake()
    monkeypatch.setattr(server, "_resolve_source", lambda ws, src, headers: {"type": "Warehouse", "id": "wh-1", "displayName": src,
                                                                             "sql_host": "x", "sql_db": src})
    out = json.loads(server.plan_backend(*shop, schema="shop", refresh_metadata=True))
    assert out["sql_endpoint_sync"]["kind"] == "bad_input" and "sql_endpoint_metadata" not in out and not _posts(f)


@pytest.fixture
def sap_check(monkeypatch, shop):  # noqa: F811
    s, execute = sap_demo.sqlite()
    p = plan(s)

    class Execute:
        def __call__(self, sql):
            return execute(sql)

        def close(self):
            pass
    order = []

    def connected(workspace, source, schema, ctx, **kw):
        order.append("read")
        return p.schema, Execute()
    monkeypatch.setattr(server, "_connected", connected)
    monkeypatch.setattr(server, "_hosted_plan", lambda s, keys, confirmed, ex: p)
    return order


@pytest.mark.parametrize("switch", ["", "1"])
def test_validate_plan_takes_the_alias_and_syncs_before_counting(switch, monkeypatch, sap_check, shop):  # noqa: F811
    f = Lake()
    for m in ("get", "post"):
        monkeypatch.setattr(requests, m, (lambda method: lambda url, **k: (sap_check.append(method), f.hit(method, url, **k))[1])(m))
    monkeypatch.setenv(ignite.ENV, switch)
    before = server.validate_plan("Sales", "shop_lh", schema="sap")
    assert "post" not in sap_check and "sql_endpoint_sync" not in json.loads(before)
    sap_check.clear()
    out = json.loads(server.validate_plan("Sales", "shop_lh", schema="sap", refresh_metadata=True))
    assert out["sql_endpoint_sync"]["state"] == "synced" and "sql_endpoint_metadata" not in out
    assert sap_check.index("post") < sap_check.index("read")
    assert {k: v for k, v in out.items() if k != "sql_endpoint_sync"} == json.loads(before)


# ------------------------------------------------------------------ (2) the semantic model as a data source ------------

class WithModel(FakeFabric):
    def _hit(self, method, url, **k):
        if method == "post" and url.endswith("/staging/datasources") and (k.get("json") or {}).get("type") == "FabricItem":
            self.calls.append((method, url.split("/v1/")[1], k.get("json"), k.get("params")))
            if "model" in self.fail:
                return self.fail["model"]
            ds = {"id": "ds-model", **k["json"], "fabricItemType": "SemanticModel"}
            self.datasources.append(ds)
            return Resp(201, ds)
        return super()._hit(method, url, **k)


@pytest.fixture
def model_fake(monkeypatch):
    def install(items=(MODEL,), **kw):
        f = WithModel(**kw)
        for m in ("get", "post", "patch", "put"):
            monkeypatch.setattr(requests, m, (lambda method: lambda url, **k: f._hit(method, url, **k))(m))
        monkeypatch.setattr(server, "_list_items", lambda ws, headers: [dict(i) for i in items])
        return f
    return install


def test_off_create_data_agent_ignores_semantic_model_byte_for_byte(off, shop, model_fake):  # noqa: F811
    f = model_fake()
    before = server.create_data_agent(*shop, name="shop_agent", schema="shop")
    assert server.create_data_agent(*shop, name="shop_agent", schema="shop", semantic_model="built") == before
    out = json.loads(server.create_data_agent(*shop, name="shop_agent", schema="shop", semantic_model="built", dry_run=False))
    assert "semantic_model" not in out and "semantic_model" not in out["result"]
    assert not [c for c in f.calls if c[0] == "post" and (c[2] or {}).get("type") == "FabricItem"]


def test_on_the_dry_run_names_the_built_model_and_sends_nothing(on, shop, model_fake):  # noqa: F811
    f = model_fake()
    out = json.loads(server.create_data_agent(*shop, name="shop_agent", schema="shop", semantic_model="built"))
    sm = out["semantic_model"]
    assert sm["found"] is True and sm["id"] == MODEL["id"] and sm["from_this_plan"] is True
    assert "with DAX" in sm["words"] and "preview" in sm["status"] and sm["status"].endswith("Not tried by us.")
    part = sm["definition_part"]
    assert part["path"] == "Files/Config/draft/semantic_model-shop_model/datasource.json"
    assert part["content"] == {"$schema": "1.0.0", "artifactId": MODEL["id"], "workspaceId": WS, "displayName": "shop_model",
                               "type": "semantic_model"}
    assert {d["url"] for d in sm["source"]} >= {"https://learn.microsoft.com/en-us/rest/api/fabric/dataagent/staging/create-datasource",
                                                 "https://learn.microsoft.com/en-us/rest/api/fabric/articles/item-management/definitions/data-agent-definition"}
    assert any("FabricItem" in r and "semantic model" in r for r in out["rest"])
    assert not [c for c in f.calls if c[0] != "get"]
    assert not NEVER.search(json.dumps(sm))


def test_on_create_adds_the_model_before_publishing_and_reuses_it(on, shop, model_fake):  # noqa: F811
    f = model_fake()
    res = json.loads(server.create_data_agent(*shop, name="shop_agent", schema="shop", semantic_model="shop_model",
                                              dry_run=False))["result"]
    assert res["status"] == "Succeeded" and res["semantic_model"]["state"] == "added"
    posts = [c for c in f.calls if c[0] == "post"]
    at = next(i for i, c in enumerate(posts) if (c[2] or {}).get("type") == "FabricItem")
    assert at < next(i for i, c in enumerate(posts) if c[1].endswith("/staging/publish"))
    assert posts[at][2] == {"type": "FabricItem", "itemReference": {"referenceType": "ById", "itemId": MODEL["id"], "workspaceId": WS}}
    assert not [c for c in f.calls if "ds-model" in c[1]]              # no examples, topics or selection on the model
    f.calls.clear()
    res = json.loads(server.create_data_agent(*shop, name="shop_agent", schema="shop", semantic_model=MODEL["id"],
                                              dry_run=False))["result"]
    assert res["semantic_model"]["state"] == "reused"


def test_on_no_such_model_changes_nothing_and_a_refusal_is_said(on, shop, model_fake):  # noqa: F811
    f = model_fake(items=())
    out = json.loads(server.create_data_agent(*shop, name="shop_agent", schema="shop", semantic_model="built", dry_run=False))
    assert out["kind"] == "not_found" and "create_semantic_model" in out["semantic_model"]["words"] and "result" not in out
    assert not [c for c in f.calls if c[0] != "get"]
    model_fake(fail={"model": Resp(400, {"errorCode": "InvalidRequest", "message": "no"})})
    res = json.loads(server.create_data_agent(*shop, name="shop_agent", schema="shop", semantic_model="built", dry_run=False))["result"]
    assert res["status"] == "Succeeded" and res["semantic_model"]["state"] == "refused" and "published" in res["log"]
    model_fake(fail={"model": Resp(403, {"errorCode": "InsufficientScopes", "message": "scope"})})
    out = json.loads(server.create_data_agent(*shop, name="shop_agent", schema="shop", semantic_model="built", dry_run=False))
    assert out["kind"] == "consent" and out["result"]["step"] == "adding the semantic model as a data source"


def test_built_picks_only_a_model_krusgraph_built_from_this_plan():
    other = {**MODEL, "id": "m-2", "displayName": "by_hand", "description": "made by hand"}
    assert ignite.find_model([MODEL, other], "built", ["shop_model"])[0]["id"] == MODEL["id"]
    assert ignite.find_model([other], "built", [])[0] is None
    two = {**MODEL, "id": "m-3", "displayName": "shop_model_2"}
    hit, why = ignite.find_model([MODEL, two], "built", ["shop_model", "shop_model_2"])
    assert hit is None and "name the one" in why
    assert ignite.find_model([other], "BY_HAND", [])[0]["id"] == "m-2"


# ------------------------------------------------------------------ (3) surge protection --------------------------------

@server.safe
def _capacity_tool():
    return json.dumps(errors.capacity_answer("CapacityNotActive", "Capacity is not active"), indent=2)


@server.safe
def _throttled_tool():
    raise RuntimeError("never")  # replaced below


def test_off_a_capacity_answer_is_unchanged(off):
    assert _capacity_tool() == json.dumps(errors.capacity_answer("CapacityNotActive", "Capacity is not active"), indent=2)


def test_on_capacity_and_throttled_answers_name_workspace_level_surge_protection(on, monkeypatch):
    out = json.loads(_capacity_tool())
    sp = out["surge_protection"]
    assert sp["source"]["url"] == "https://learn.microsoft.com/en-us/fabric/enterprise/surge-protection#workspace-level-surge-protection"
    assert "workspace-level surge protection" in sp["words"] and "Govern" in sp["where"] and sp["who"] == "A capacity admin"
    assert out["kind"] == "capacity" and out["hint"] == errors.capacity_answer("CapacityNotActive", "Capacity is not active")["hint"]
    assert not NEVER.search(json.dumps(sp))
    monkeypatch.setattr(errors, "explain", lambda exc, where: errors.classify_http(429, "", "the request"))
    assert json.loads(_throttled_tool())["surge_protection"] == sp
    other = errors.classify_http(404, "", "the item")
    assert ignite.with_surge(json.dumps(other)) == json.dumps(other)      # other kinds are left alone


# ------------------------------------------------------------------ the website ----------------------------------------

def test_the_website_is_the_same_with_the_switch_on_and_off(monkeypatch):
    from starlette.testclient import TestClient
    monkeypatch.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    pages = ("/", "/docs", "/llms.txt", "/sitemap.xml")
    seen = {}
    for value in ("", "1"):
        monkeypatch.setenv(ignite.ENV, value)
        with TestClient(server.build_app()) as c:
            seen[value] = [(c.get(p).status_code, c.get(p).text) for p in pages]
    assert seen[""] == seen["1"]


# ------------------------------------------------------------------ the listing size guard, switch on ------------------

READ_ONLY_CAP = 86_250          # the cap of tests/test_tool_descriptions.py::test_read_only_listing_stays_small (MIGDL1: 86 250)


def _read_only_size() -> int:
    """Measured as test_read_only_listing_stays_small measures it: the read-only tools of tools/list as compact JSON,
    descriptions after inspect.cleandoc (conftest lists every tool, KRUSGRAPH_ADVANCED_TOOLS=1)."""
    import inspect
    ro = [t.model_dump(by_alias=True, exclude_none=True, mode="json") for t in asyncio.run(server.mcp.list_tools())
          if t.annotations and t.annotations.read_only_hint]
    for t in ro:
        t["description"] = inspect.cleandoc(t.get("description", ""))
    return len(json.dumps({"tools": ro}, separators=(",", ":"), ensure_ascii=False))


def test_with_the_switch_on_the_read_only_listing_stays_under_the_cap(monkeypatch):
    """IGF1 follow-up (15 December 2026): refresh_metadata on plan_backend and validate_plan added 352 characters to the
    read-only listing when the switch was on. PERM1 (22 December 2026) no longer lists it, on or off, so the read-only
    listing is the same size with the switch on and off (semantic_model is on create_data_agent, not a read-only tool)."""
    monkeypatch.setenv(ignite.ENV, "1")
    on_size = _read_only_size()
    monkeypatch.delenv(ignite.ENV)
    off_size = _read_only_size()
    assert on_size <= READ_ONLY_CAP, f"read-only tools/list with {ignite.ENV}=1 is {on_size} characters"
    assert off_size == on_size
