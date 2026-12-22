"""TBL1 (22 December 2026): a lakehouse whose SQL analytics endpoint shows fewer tables than Fabric lists
(fabric_backend/table_gap.py). The gap is said with the names, entries under Tables/ that are not Delta tables are said
as "not a table (no Delta log)", a lakehouse with schemas is skipped honestly, and "Sync SQL endpoint" (the editor's
button, /app's button, sync_sql_endpoint=true on list_tables and start; plan_backend says the gap) is sent only when asked.

Fabric's REST API and OneLake are replaced by test doubles; synthetic shop tables only (seed.py); no network.
"""
import json

import pytest
import requests

from fabric_backend import guided_app, ignite, server, table_gap, workload_api as W
from test_creating_tools import Resp, WS, shop  # noqa: F401  (the shop source with Fabric replaced)

LH = {"type": "Lakehouse", "id": "lh-1", "displayName": "shop_lh", "schemas_enabled": False}
EP = "55555555-5555-5555-5555-555555555555"
SHOP = ["customers", "categories", "products", "addresses", "orders", "order_items", "audit_log"]
REAL_GAP = server._table_gap_of          # tests/conftest.py replaces it for every other test (no network)
NEVER = ("fixed in Fabric", "seamless", "one-click", "verified", "proven", "integrated with")


def _t(name, fmt="Delta", kind="Managed"):
    return {"type": kind, "name": name, "location": f"abfss://ws@onelake.dfs.fabric.microsoft.com/lh-1/Tables/{name}", "format": fmt}


class FakeFabric:
    """List Tables, Get Lakehouse, Refresh Sql Endpoint Metadata and the operation it starts, as Learn describes them."""

    def __init__(self, tables=None, list_status=200, refresh=None, operation="Succeeded", pages=1):
        self.tables, self.list_status, self.refresh, self.operation, self.pages = tables or [], list_status, refresh, operation, pages
        self.calls = []

    shortcuts = None

    def get(self, url, headers=None, timeout=None, **_):
        self.calls.append(("get", url))
        if "/shortcuts?parentPath=Tables" in url:
            if self.shortcuts is None:
                return Resp(403, {"errorCode": "InsufficientScopes"})
            return Resp(200, {"value": self.shortcuts})
        if "/tables" in url:
            if self.list_status != 200:
                return Resp(self.list_status, {"errorCode": "InsufficientScopes", "message": "no scope"})
            if self.pages == 2 and "continuationToken" not in url:
                return Resp(200, {"data": self.tables[:1], "continuationUri": url + "&continuationToken=x"})
            return Resp(200, {"data": self.tables[1:] if self.pages == 2 else self.tables})
        if url.endswith("/lakehouses/lh-1"):
            return Resp(200, {"id": "lh-1", "properties": {"sqlEndpointProperties": {"id": EP}}})
        if "/operations/op-1/result" in url:
            return Resp(200, {"value": [{"tableName": "late_a", "status": "Success"}]})
        if "/operations/op-1" in url:
            return Resp(200, {"status": self.operation})
        return Resp(404, {"errorCode": "NotFound"})

    def post(self, url, headers=None, json=None, timeout=None, **_):
        self.calls.append(("post", url))
        if self.refresh is not None:
            return self.refresh
        return Resp(202, None, {"x-ms-operation-id": "op-1", "Retry-After": "1"})

    @property
    def posts(self):
        return [u for m, u in self.calls if m == "post"]


class FakeLake:
    """csn_onelake.OneLake.list for Tables/ and its folders."""

    def __init__(self, tree):
        self.tree, self.listed = tree, []

    def list(self, folder):
        self.listed.append(folder)
        if folder not in self.tree:
            raise RuntimeError("missing")
        return self.tree[folder]


def _done(op, headers, *a, **k):
    return {"status": "Succeeded"}


# ------------------------------------------------------------------ compare -------------------------------------------

def test_a_gap_is_said_with_the_names_and_the_offer_to_sync():
    fab = FakeFabric([_t("orders"), _t("customers"), _t("late_a"), _t("late_b"), _t("late_c")])
    gap = table_gap.compare(LH, ["Orders", "customers"], fab, {}, WS)
    assert gap["state"] == "gap" and gap["missing"] == ["late_a", "late_b", "late_c"]
    assert gap["lakehouse_tables"] == 5 and gap["visible"] == 2 and gap["read_from"] == "fabric"
    assert gap["words"][0] == ("3 tables in the lakehouse are not yet visible through its SQL analytics endpoint: "
                               "late_a, late_b, late_c. Sync the endpoint, then read again.")
    assert gap["offer"]["label"] == "Sync SQL endpoint" and gap["offer"]["delegated_scope"] == "Item.ReadWrite.All"
    assert gap["sources"][0]["title"].startswith("Tables - List Tables")
    assert fab.posts == []                                           # comparing never syncs
    assert all(c[1].endswith("/lakehouses/lh-1/tables?maxResults=100") or "/items/lh-1/shortcuts" in c[1] for c in fab.calls)
    assert gap["causes"] == [{"cause": "not_synced", "words": table_gap.CAUSES["not_synced"], "names": ["late_a", "late_b", "late_c"]}]


def test_no_gap_says_so_only_when_asked():
    fab = FakeFabric([_t("orders"), _t("customers")])
    gap = table_gap.compare(LH, ["orders", "customers"], fab, {}, WS)
    assert gap["state"] == "no_gap" and "missing" not in gap and "offer" not in gap
    assert gap["words"] == ["All 2 Delta tables Fabric lists in this lakehouse are visible through its SQL analytics endpoint."]
    assert not table_gap.worth_saying(gap, asked=False) and table_gap.worth_saying(gap, asked=True)


def test_every_page_of_the_list_is_read():
    fab = FakeFabric([_t("orders"), _t("late_a")], pages=2)
    gap = table_gap.compare(LH, ["orders"], fab, {}, WS)
    assert gap["missing"] == ["late_a"] and len([c for c in fab.calls if "/tables" in c[1]]) == 2


def test_a_lakehouse_with_schemas_is_skipped_honestly_and_nothing_is_called():
    fab = FakeFabric([_t("late_a")])
    gap = table_gap.compare({**LH, "schemas_enabled": True}, ["orders"], fab, {}, WS)
    assert gap["state"] == "skipped" and "does not cover a lakehouse with schemas" in gap["words"][0]
    assert "missing" not in gap and fab.calls == [] and gap["offer"]["label"] == "Sync SQL endpoint"
    assert not table_gap.worth_saying(gap, asked=False)


def test_a_warehouse_has_nothing_to_compare():
    assert table_gap.compare({"type": "Warehouse", "id": "wh"}, [], FakeFabric(), {}, WS) is None


def test_entries_that_are_not_delta_tables_are_said_as_not_a_table():
    fab = FakeFabric([_t("orders"), _t("raw_csv", fmt="Csv"), _t("drop", fmt="Parquet")])
    lake = FakeLake({"Tables": [{"name": "lh-1/Tables/orders", "is_dir": True}, {"name": "lh-1/Tables/raw_csv", "is_dir": True},
                                {"name": "lh-1/Tables/sub", "is_dir": True}, {"name": "lh-1/Tables/loose.parquet", "is_dir": False}]})
    gap = table_gap.compare(LH, ["orders"], fab, {}, WS, lake)
    assert gap["state"] == "not_tables" and gap["offer"]["label"] == "Sync SQL endpoint"   # SEE1: offered whenever something is missing
    assert "a sync does not change that" in gap["words"][0]
    names = {x["name"]: x["why"] for x in gap["not_tables"]}
    assert names == {"raw_csv": "format Csv, not Delta", "drop": "format Parquet, not Delta",
                     "sub": "a folder without a Delta log", "loose.parquet": "a file, not a table"}
    assert gap["words"][0].startswith("Not a table (no Delta log): ") and "sub (a folder without a Delta log)" in gap["words"][0]
    assert table_gap.worth_saying(gap, asked=False)


def test_list_tables_refused_falls_back_to_onelake_and_finds_delta_folders():
    fab = FakeFabric(list_status=403)
    lake = FakeLake({"Tables": [{"name": "lh-1/Tables/orders", "is_dir": True}, {"name": "lh-1/Tables/late_a", "is_dir": True},
                                {"name": "lh-1/Tables/sub", "is_dir": True}, {"name": "lh-1/Tables/x.csv", "is_dir": False}],
                     "Tables/late_a": [{"name": "lh-1/Tables/late_a/_delta_log", "is_dir": True}],
                     "Tables/sub": [{"name": "lh-1/Tables/sub/t1", "is_dir": True}]})
    gap = table_gap.compare(LH, ["orders"], fab, {}, WS, lake)
    assert gap["state"] == "gap" and gap["read_from"] == "onelake" and gap["missing"] == ["late_a"]
    assert {x["name"] for x in gap["not_tables"]} == {"sub", "x.csv"}
    assert "Tables/orders" not in lake.listed                                   # a visible table is not looked into


def test_neither_list_readable_is_said_as_not_read_with_the_scope():
    gap = table_gap.compare(LH, ["orders"], FakeFabric(list_status=403), {}, WS, None)
    assert gap["state"] == "not_read" and gap["scope"] == "Lakehouse.Read.All or Lakehouse.ReadWrite.All"
    assert "could not read Fabric's own list" in gap["words"][0] and not table_gap.worth_saying(gap, asked=False)


# ------------------------------------------------------------------ sync ----------------------------------------------

def test_sync_ok_waits_for_the_operation_and_says_so(monkeypatch):
    fab = FakeFabric()
    out = table_gap.sync(fab, {"Authorization": "Bearer user"}, WS, LH, None, wait=_done)
    assert out["state"] == "synced" and "read again" in out["words"] and out["tables"] == {"Success": 1}
    assert fab.posts == [f"{ignite.FABRIC}/v1/workspaces/{WS}/sqlEndpoints/{EP}/refreshMetadata"]


def test_sync_with_a_200_answer(monkeypatch):
    fab = FakeFabric(refresh=Resp(200, {"value": [{"tableName": "a", "status": "Success"},
                                                   {"tableName": "b", "status": "Failure", "error": {"errorCode": "DeltaTableNotFound"}}]}))
    out = table_gap.sync(fab, {}, WS, LH)
    assert out["state"] == "synced" and out["not_synced"][0]["table"] == "b" and "Not synced: b (Failure)" in out["words"]


def test_sync_timeout_is_said_plainly(monkeypatch):
    out = table_gap.sync(FakeFabric(), {}, WS, LH, wait=lambda *a, **k: {"status": "Timeout"})
    assert out["state"] == "failed" and out["kind"] == "timeout" and "may still finish in Fabric" in out["error"]


@pytest.mark.parametrize("code,body,kind", [
    (403, {"errorCode": "InsufficientScopes", "message": "scope"}, "consent"),
    (403, {"errorCode": "InsufficientPrivileges", "message": "role"}, "no_access"),
    (429, {"errorCode": "TooManyRequests"}, "rate_limited"),
    (409, {"errorCode": "LockConflict"}, "fabric_refused"),
])
def test_sync_failure_is_said_with_its_kind(code, body, kind):
    out = table_gap.sync(FakeFabric(refresh=Resp(code, body)), {}, WS, LH)
    assert out["state"] == "failed" and out["kind"] == kind and out["error"]
    if kind == "consent":
        assert out["scope"] == "Item.ReadWrite.All"
    if kind == "no_access":
        assert "Contributor" in out["hint"]


def test_a_failed_operation_is_said():
    out = table_gap.sync(FakeFabric(), {}, WS, LH, wait=lambda *a, **k: {"status": "Failed"})
    assert out["state"] == "failed" and out["kind"] == "fabric_failed"


def test_a_token_known_to_lack_the_scope_answers_consent_and_sends_nothing():
    fab = FakeFabric()
    out = table_gap.sync(fab, {}, WS, LH, scopes={"Item.Read.All", "Workspace.Read.All"})
    assert out["kind"] == "consent" and out["scope"] == "Item.ReadWrite.All" and fab.calls == []
    assert table_gap.sync(FakeFabric(), {}, WS, LH, scopes={"Item.ReadWrite.All"}, wait=_done)["state"] == "synced"


def test_only_a_lakehouse_is_synced():
    fab = FakeFabric()
    assert table_gap.sync(fab, {}, WS, {"type": "Warehouse", "id": "w"})["kind"] == "bad_input" and fab.calls == []


def test_igf1s_refresh_answer_is_unchanged_without_keep_body():
    r = ignite.refresh(FakeFabric(refresh=Resp(403, {"errorCode": "InsufficientScopes"})), {}, WS, "lh-1")
    assert r["state"] == "refused" and "body" not in r


# ------------------------------------------------------------------ the tools -----------------------------------------

@pytest.fixture
def fabric(shop, monkeypatch):  # noqa: F811
    fab = FakeFabric([_t(n) for n in SHOP] + [_t("late_a"), _t("late_b")])
    monkeypatch.setattr(server, "_table_gap_of", REAL_GAP)
    monkeypatch.setattr(requests, "get", fab.get)
    monkeypatch.setattr(requests, "post", fab.post)
    monkeypatch.setattr(server.auth, "onelake", lambda ctx: None)
    monkeypatch.setattr(ignite, "POLL_SECONDS", 0)
    import importlib
    monkeypatch.setattr(importlib.import_module("fabric_backend.deploy"), "wait_operation", _done)
    return fab


def test_list_tables_says_the_gap_and_does_not_sync_without_the_flag(fabric):
    out = json.loads(server.list_tables("Sales", "shop_lh", schema="shop"))
    assert out["table_gap"]["missing"] == ["late_a", "late_b"] and "sql_endpoint_sync" not in out
    assert fabric.posts == []


def test_list_tables_syncs_only_with_the_flag(fabric):
    out = json.loads(server.list_tables("Sales", "shop_lh", schema="shop", sync_sql_endpoint=True))
    assert out["sql_endpoint_sync"]["state"] == "synced" and len(fabric.posts) == 1
    assert out["table_gap"]["state"] == "gap"                        # the fake endpoint still shows 7: said again


def test_plan_backend_carries_the_gap_and_never_syncs(fabric):
    out = json.loads(server.plan_backend("Sales", "shop_lh", schema="shop"))
    assert out["table_gap"]["missing"] == ["late_a", "late_b"] and fabric.posts == []
    assert "list_tables or start" in out["table_gap"]["offer"]["argument"]


def test_no_gap_leaves_the_answer_as_it_was(fabric):
    fabric.tables = [_t(n) for n in SHOP]
    assert "table_gap" not in json.loads(server.list_tables("Sales", "shop_lh", schema="shop"))
    assert "table_gap" not in json.loads(server.plan_backend("Sales", "shop_lh", schema="shop"))


def test_a_failed_list_is_quiet_unless_asked(fabric):
    fabric.list_status = 403
    assert "table_gap" not in json.loads(server.list_tables("Sales", "shop_lh", schema="shop"))
    fabric.refresh = Resp(403, {"errorCode": "InsufficientScopes", "message": "x"})
    out = json.loads(server.list_tables("Sales", "shop_lh", schema="shop", sync_sql_endpoint=True))
    assert out["table_gap"]["state"] == "not_read" and out["sql_endpoint_sync"]["kind"] == "consent"


def test_the_tools_list_the_flag():
    import asyncio
    tools = {t.name: t for t in asyncio.run(server.mcp.list_tools())}
    assert "sync_sql_endpoint" not in tools["plan_backend"].input_schema["properties"]   # the read-only listing's cap
    for name in ("list_tables", "start"):
        assert "sync_sql_endpoint" in tools[name].input_schema["properties"]
        assert tools[name].input_schema["properties"]["sync_sql_endpoint"].get("default") is False


# ------------------------------------------------------------------ the workload editor and /app ----------------------

BASE = {"workspace": WS, "source": "lh-1", "source_name": "shop_lh", "schema": "shop"}


def test_the_workload_review_carries_the_gap_and_syncs_only_on_the_button(fabric, monkeypatch):
    monkeypatch.setattr(W, "token_scopes", lambda: None)
    rv = W.run_review(W.review_request(BASE))
    assert rv["table_gap"]["missing"] == ["late_a", "late_b"] and "sql_endpoint_sync" not in rv and fabric.posts == []
    rv = W.run_review(W.review_request({**BASE, "sync_sql_endpoint": True}))
    assert rv["sql_endpoint_sync"]["state"] == "synced" and len(fabric.posts) == 1
    with pytest.raises(W.BadRequest):
        W.review_request({**BASE, "sync_sql_endpoint": "yes"})


def test_the_workload_review_shows_the_skipped_state_next_to_the_button(fabric, monkeypatch):
    monkeypatch.setattr(W, "token_scopes", lambda: None)
    monkeypatch.setattr(server, "_resolve_source", lambda ws, src, h: {**LH, "displayName": src, "schemas_enabled": True,
                                                                       "sql_host": "x", "sql_db": src})
    rv = W.run_review(W.review_request(BASE))
    assert rv["table_gap"]["state"] == "skipped" and rv["table_gap"]["offer"]["label"] == "Sync SQL endpoint"


def test_the_workload_token_without_the_scope_answers_consent(fabric, monkeypatch):
    monkeypatch.setattr(W, "token_scopes", lambda: {"Item.Read.All"})
    rv = W.run_review(W.review_request({**BASE, "sync_sql_endpoint": True}))
    assert rv["sql_endpoint_sync"]["kind"] == "consent" and fabric.posts == []


def test_app_view_draws_the_gap_and_the_button_only_sends_the_flag_on_check():
    out = {"stage": "check", "say": "x", "chosen": {}, "map": {}, "counts": {},
           "table_gap": {"state": "gap", "words": ["2 tables in the lakehouse are not yet visible ..."]},
           "sql_endpoint_sync": {"state": "failed", "error": "e", "kind": "timeout", "hint": "h"},
           "actions": [{"kind": "call", "label": "Sync SQL endpoint", "tool": "start", "hint": "does",
                        "arguments": {"workspace": "Sales", "source": "shop_lh", "schema": "shop", "step": "check",
                                      "sync_sql_endpoint": True}}]}
    v = guided_app.view(out)
    assert v["table_gap"]["words"] and v["sql_endpoint_sync"]["kind"] == "timeout"
    sync = [b for b in v["buttons"] if b["label"] == "Sync SQL endpoint"]
    assert sync and sync[0]["arguments"]["sync_sql_endpoint"] is True and sync[0]["arguments"]["step"] == "check"
    assert guided_app._args({"step": "schema", "sync_sql_endpoint": True}) == {"step": "schema"}   # never elsewhere
    assert "sync_sql_endpoint" not in guided_app._args({"step": "check", "sync_sql_endpoint": "true"})


def test_start_offers_the_sync_on_check_and_sends_it_only_when_pressed(fabric, monkeypatch):
    calls = []
    monkeypatch.setattr(server, "_start_review", lambda *a, **k: (server._SEEN_TABLES.set(list(SHOP)), None)[1])
    monkeypatch.setattr(server, "_sql_sync", lambda w, s, ctx: calls.append((w, s)) or {"state": "synced", "words": "ok"})
    out = json.loads(server.start("Sales", "shop_lh", "shop", step="check"))
    assert out["stage"] == "check" and out["table_gap"]["missing"] == ["late_a", "late_b"] and calls == []
    act = [a for a in out["actions"] if a.get("label") == "Sync SQL endpoint"]
    assert act and act[0]["arguments"]["sync_sql_endpoint"] is True
    out = json.loads(server.start("Sales", "shop_lh", "shop", step="check", sync_sql_endpoint=True))
    assert calls == [("Sales", "shop_lh")] and out["sql_endpoint_sync"]["state"] == "synced"


def test_no_banned_words_and_no_fixed_claim():
    import inspect
    text = inspect.getsource(table_gap)
    for w in NEVER:
        assert w.lower() not in text.lower()


# ------------------------------------------------------------------ SEE1: each cause by name ------------------------

def _causes(gap):
    return {c["cause"]: c["names"] for c in gap["causes"]}


def test_each_cause_is_named():
    fab = FakeFabric([_t("orders"), _t("late_a"), _t("raw", fmt="Csv")])
    fab.shortcuts = [{"path": "Tables", "name": "ext_sales", "target": {"type": "AdlsGen2"}},
                     {"path": "Tables", "name": "ext_ok", "target": {"type": "OneLake"}},
                     {"path": "Files", "name": "in_files", "target": {"type": "OneLake"}}]
    lake = FakeLake({"Tables": [{"name": "lh-1/Tables/orders", "is_dir": True}, {"name": "lh-1/Tables/sub", "is_dir": True},
                                {"name": "lh-1/Tables/a.parquet", "is_dir": False}, {"name": "lh-1/Tables/ext_sales", "is_dir": True},
                                {"name": "lh-1/Tables/ext_ok", "is_dir": True}],
                     "Tables/ext_ok": [{"name": "lh-1/Tables/ext_ok/_delta_log", "is_dir": True}]})
    gap = table_gap.compare(LH, ["orders"], fab, {}, WS, lake)
    assert _causes(gap) == {"not_synced": ["late_a", "ext_ok"], "shortcut_unreachable": ["ext_sales"],
                            "folder_no_delta": ["sub"], "file_not_delta": ["raw", "a.parquet"]}
    assert gap["state"] == "gap" and gap["unreachable_shortcuts"] == ["ext_sales"]
    assert any("1 shortcut under Tables/ could not be read as a Delta table: ext_sales" in w for w in gap["words"])
    assert gap["offer"]["label"] == "Sync SQL endpoint"
    assert "in_files" not in json.dumps(gap)                                       # a shortcut under Files/ is not a table


def test_a_shortcut_fabric_does_not_list_without_onelake_is_said_as_unreachable():
    fab = FakeFabric([_t("orders")])
    fab.shortcuts = [{"path": "Tables", "name": "ext_sales", "target": {"type": "AmazonS3"}}]
    gap = table_gap.compare(LH, ["orders"], fab, {}, WS, None)
    assert _causes(gap) == {"shortcut_unreachable": ["ext_sales"]} and gap["state"] == "gap"


def test_a_lakehouse_with_schemas_names_the_tables_in_its_other_schemas():
    gap = table_gap.compare({**LH, "schemas_enabled": True}, ["orders"], FakeFabric(), {}, WS,
                            other_schemas=[{"schema": "sales", "tables": 3}, {"schema": "empty", "tables": 0}])
    assert gap["state"] == "skipped" and _causes(gap) == {"other_schema": ["sales"]}
    assert gap["words"][0] == "Tables in other schemas of this lakehouse: sales (3). Choose that schema to read them."


def test_the_other_schema_cause_reaches_list_tables(fabric, monkeypatch):
    monkeypatch.setattr(server, "_resolve_source", lambda ws, src, h: {**LH, "displayName": src, "schemas_enabled": True,
                                                                       "sql_host": "x", "sql_db": src})
    monkeypatch.setattr(server, "_source_schemas", lambda w, s, c: [{"schema": "shop", "tables": 7}, {"schema": "crm", "tables": 2}])
    out = json.loads(server.list_tables("Sales", "shop_lh", schema="shop"))
    assert out["table_gap"]["causes"][0] == {"cause": "other_schema", "words": table_gap.CAUSES["other_schema"], "names": ["crm"]}
    assert fabric.posts == []


def test_the_sync_does_not_depend_on_the_ignite_switch(fabric, monkeypatch):
    monkeypatch.delenv(ignite.ENV, raising=False)
    out = json.loads(server.list_tables("Sales", "shop_lh", schema="shop", sync_sql_endpoint=True))
    assert out["sql_endpoint_sync"]["state"] == "synced" and len(fabric.posts) == 1
