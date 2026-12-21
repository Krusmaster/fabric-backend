"""create_semantic_model, create_views, create_data_agent and app_starter: the modules on the shop schema, the REST
calls mocked the way test_ontology_tools.py mocks create_ontology (create, update, long-running operation, 403 as
missing consent, 404), the views' SQL run on SQLite, and tools/list."""
import datetime
import importlib
import json
import re
import sqlite3

import pytest
import requests

from fabric_backend import app_starter, data_agent, seed, semantic_model, server, views
from fabric_backend.graphql import decode, definition
from fabric_backend.infer import plan
from fabric_backend.schema import Schema
from test_inference_quality import load, names_only

WS = "11111111-1111-1111-1111-111111111111"
SHIP_TO = [{"source": "orders", "source_cols": ["ship_to_id"], "target": "addresses", "target_cols": ["address_id"]}]
deploy = importlib.import_module("fabric_backend.deploy")
INFO = dict(workspace_id=WS, item_id="lh-1", item_name="shop_lh", item_kind="Lakehouse", schema="shop", sql_endpoint="x.datawarehouse.fabric.microsoft.com")


class Resp:
    def __init__(self, status, body=None, headers=None):
        self.status_code, self._body, self.headers = status, body, headers or {}
        self.text = json.dumps(body) if body is not None else ""

    def json(self):
        if self._body is None:
            raise ValueError("no json")
        return self._body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code}", response=self)


@pytest.fixture
def shop(monkeypatch):
    monkeypatch.setattr(server, "_headers", lambda ctx: {"Authorization": "Bearer test-only"})
    monkeypatch.setattr(server, "_workspace_id", lambda workspace, headers: WS)
    monkeypatch.setattr(server.auth, "sql", lambda ctx: "sql-token")
    monkeypatch.setattr(server.auth, "fabric", lambda ctx: "fabric-token")
    monkeypatch.setattr(server, "_resolve_source", lambda ws, src, headers: {"type": "Lakehouse", "id": "lh-1", "displayName": src,
                                                                             "sql_host": "x.datawarehouse.fabric.microsoft.com", "sql_db": src})
    monkeypatch.setattr(server, "_execute_factory", lambda item, tok: (lambda sql: []))
    monkeypatch.setattr(Schema, "from_sql", classmethod(lambda cls, execute, schema="dbo", with_keys=True: seed.schema(schema)))
    monkeypatch.setattr(deploy.time, "sleep", lambda s: None)
    return "Sales", "shop_lh"


# ------------------------------------------------------------------ semantic model -------------

def test_semantic_model_envelope_has_every_part_and_the_platform_file():
    draft = semantic_model.draft(plan(seed.schema("shop")), INFO, "shop_model")
    body = semantic_model.envelope(draft["parts"], "shop_model", "d")
    paths = [p["path"] for p in body["definition"]["parts"]]
    assert body["displayName"] == "shop_model" and body["description"] == "d" and body["definition"]["format"] == "TMDL"
    assert "README.generated.md" not in paths and ".platform" in paths and "definition.pbism" in paths
    assert "definition/model.tmdl" in paths and "definition/tables/orders.tmdl" in paths
    import base64
    platform = json.loads(base64.b64decode(next(p["payload"] for p in body["definition"]["parts"] if p["path"] == ".platform")))
    assert platform["metadata"] == {"type": "SemanticModel", "displayName": "shop_model"} and platform["config"]["version"] == "2.0"
    assert all(p["payloadType"] == "InlineBase64" for p in body["definition"]["parts"])
    assert semantic_model.envelope(draft["parts"], "shop_model") == semantic_model.envelope(draft["parts"], "shop_model")   # deterministic


def test_create_semantic_model_dry_run_creates_nothing(shop, monkeypatch):
    posted = []
    monkeypatch.setattr(requests, "get", lambda url, **k: Resp(200, {"value": []}))   # NET1: the workspace's items, none
    monkeypatch.setattr(requests, "post", lambda url, **k: posted.append(url) or Resp(500))
    out = json.loads(server.create_semantic_model(*shop, name="shop_model", schema="shop"))
    assert out["dry_run"] is True and posted == [] and "error" not in out
    assert out["rest"]["url"].endswith(f"/workspaces/{WS}/semanticModels") and ".platform" in out["rest"]["parts"]
    assert out["rest"]["delegated_scope"] == "SemanticModel.ReadWrite.All or Item.ReadWrite.All"
    assert "definition/tables/orders.tmdl" in out["parts"] and any("Refresh" in s for s in out["after_creation"])
    assert out["summary"]["tables"] == 7


def test_create_semantic_model_posts_then_updates_in_place(shop, monkeypatch):
    calls = []
    items = {"value": []}
    polls = iter([Resp(200, {"status": "Running"}), Resp(200, {"status": "Succeeded"})])
    monkeypatch.setattr(requests, "get", lambda url, **k: next(polls) if "/operations/" in url else Resp(200, items))
    monkeypatch.setattr(requests, "post", lambda url, **k: calls.append((url, k.get("json"))) or Resp(202, None, {"x-ms-operation-id": "op-1"}))
    out = json.loads(server.create_semantic_model(*shop, name="shop_model", schema="shop", dry_run=False))
    assert out["result"]["status"] == "Succeeded" and out["result"]["mode"] == "created" and "error" not in out
    url, body = calls[0]
    assert url.endswith(f"/workspaces/{WS}/semanticModels") and body["displayName"] == "shop_model" and body["definition"]["format"] == "TMDL"
    assert {p["path"] for p in body["definition"]["parts"]} >= {"definition/model.tmdl", "definition.pbism", ".platform"}
    # second run: the item exists -> updateDefinition on it, never a second create
    items["value"] = [{"id": "sm-1", "displayName": "shop_model", "type": "SemanticModel"}]
    calls.clear()
    monkeypatch.setattr(requests, "post", lambda url, **k: calls.append((url, k.get("json"))) or Resp(200, None))
    out = json.loads(server.create_semantic_model(*shop, name="shop_model", schema="shop", dry_run=False))
    assert out["result"] == {"status": "Succeeded", "mode": "updated", "id": "sm-1"}
    # n87: the existing model's definition is read first (read-only), so the answer can say what the update replaces
    assert calls[0][0].endswith("/semanticModels/sm-1/getDefinition?format=TMDL") and out["replaces"]["existing"] is True
    update = [c for c in calls if c[0].endswith("/semanticModels/sm-1/updateDefinition")]
    assert len(update) == 1 and set(update[0][1]) == {"definition"}


def test_create_semantic_model_403_is_consent_and_404_is_not_found(shop, monkeypatch):
    monkeypatch.setattr(requests, "get", lambda url, **k: Resp(200, {"value": []}))
    monkeypatch.setattr(requests, "post", lambda url, **k: Resp(403, {"errorCode": "InsufficientScopes", "message": "The caller lacks the required scope"}))
    out = json.loads(server.create_semantic_model(*shop, name="shop_model", schema="shop", dry_run=False))
    assert out["kind"] == "consent" and "SemanticModel.ReadWrite.All" in out["hint"] and "docs/SCOPES.md" in out["hint"]
    assert "fabric-token" not in json.dumps(out)
    monkeypatch.setattr(requests, "post", lambda url, **k: Resp(404, {"errorCode": "WorkspaceNotFound", "message": "no such workspace"}))
    out = json.loads(server.create_semantic_model(*shop, name="shop_model", schema="shop", dry_run=False))
    assert out["kind"] == "not_found"
    # the long-running operation failing after acceptance
    polls = iter([Resp(200, {"status": "Failed", "error": {"errorCode": "InvalidDefinition", "message": "bad tmdl"}})])
    monkeypatch.setattr(requests, "get", lambda url, **k: next(polls) if "/operations/" in url else Resp(200, {"value": []}))
    monkeypatch.setattr(requests, "post", lambda url, **k: Resp(202, None, {"x-ms-operation-id": "op-2"}))
    out = json.loads(server.create_semantic_model(*shop, name="shop_model", schema="shop", dry_run=False))
    assert out["result"]["status"] == "Failed" and out["kind"] in ("fabric_error", "unexpected") and "bad tmdl" in out["error"]


# ------------------------------------------------------------------ views ----------------------

def sqlite_with_seed():
    con = sqlite3.connect(":memory:")
    for name, ddl in seed.SCHEMAS.items():
        con.execute(f"CREATE TABLE [{name}] ({ddl})")
        data = [tuple(v.isoformat() if isinstance(v, (datetime.date, datetime.datetime)) else v for v in r) for r in seed.rows()[name]]
        con.executemany(f"INSERT INTO [{name}] VALUES ({','.join('?' * len(data[0]))})", data)
    return con


def for_sqlite(sql: str) -> str:
    """SQLite has no schemas across databases in a view and no CREATE OR ALTER; the rest of the T-SQL is portable."""
    return re.sub(r"\[(shop|krusgraph)\]\.", "", sql).replace("CREATE OR ALTER VIEW", "CREATE VIEW")


def test_views_sql_only_touches_the_views_schema_and_runs_on_the_seed_rows():
    p = plan(seed.schema("shop"), confirmed=SHIP_TO)
    st = views.statements(p)
    assert st["schema"] == "krusgraph" and st["schema_sql"] == "IF NOT EXISTS (SELECT 1 FROM sys.schemas WHERE name = 'krusgraph') EXEC('CREATE SCHEMA [krusgraph]')"
    names = [v["name"] for v in st["views"]]
    assert names == ["vw_order_items", "vw_orders", "vw_orders_ship_to"]           # the fact table, its header, and the hand-given link
    wide = st["views"][0]
    assert wide["tables"] == ["order_items", "orders", "products", "addresses", "customers", "categories"]
    assert wide["sql"].startswith("CREATE OR ALTER VIEW [krusgraph].[vw_order_items] AS\nSELECT\n    f.[order_id] AS [order_id]")
    assert "LEFT JOIN [shop].[customers] AS d4 ON d1.[customer_id] = d4.[customer_id]" in wide["sql"]
    assert "d5.[name] AS [categories_name]" in wide["sql"] and "[customers_name]" not in wide["sql"]   # n87: customers.name is P1, left out
    assert [x["column"] for x in st["personal_left_out"]] == ["city", "name"]
    for v in st["views"]:
        assert "DROP" not in v["sql"].upper() and v["sql"].count("CREATE OR ALTER VIEW [krusgraph].") == 1
        assert re.findall(r"CREATE OR ALTER VIEW \[(\w+)\]", v["sql"]) == ["krusgraph"]
    con = sqlite_with_seed()
    for v in st["views"]:
        con.execute(for_sqlite(v["sql"]))
    assert con.execute("SELECT COUNT(*) FROM [vw_order_items]").fetchone()[0] == 134
    assert con.execute("SELECT COUNT(*) FROM [vw_order_items] WHERE [customers_country] IS NULL").fetchone()[0] == 0
    assert con.execute("SELECT COUNT(*) FROM [vw_orders_ship_to]").fetchone()[0] == 60
    # the header view: one row per order, with the customer who placed it and the address it was shipped to
    header = st["views"][1]
    assert header["tables"] == ["orders", "addresses", "customers"] and "order_items holds its lines" in header["why"]
    assert "LEFT JOIN [shop].[addresses] AS d1 ON f.[ship_to_id] = d1.[address_id]" in header["sql"]
    assert "LEFT JOIN [shop].[customers] AS d2 ON f.[customer_id] = d2.[customer_id]" in header["sql"]   # the orderer, not the address's
    assert con.execute("SELECT COUNT(*) FROM [vw_orders]").fetchone()[0] == 60
    assert con.execute("SELECT COUNT(*) FROM [vw_orders] WHERE [addresses_address_id] IS NULL OR [customers_country] IS NULL").fetchone()[0] == 0
    assert con.execute("SELECT [addresses_address_id] FROM [vw_orders] WHERE [order_id] = 103").fetchone()[0] == next(
        o[3] for o in seed.rows()["orders"] if o[0] == 103)                               # addresses.city (P5) is left out, its key stays
    # without the confirmed link the header view still has its customer, and no address
    plain = {v["name"]: v for v in views.statements(plan(seed.schema("shop")))["views"]}
    assert set(plain) == {"vw_order_items", "vw_orders"} and plain["vw_orders"]["tables"] == ["orders", "customers"]
    assert views.statements(p) == st                                                # deterministic
    # names come from the metadata; a quote in a name is escaped, not interpreted
    s = Schema.from_information_schema([("dbo", "a]b", "x", "int", 1), ("dbo", "a]b", "c_id", "int", 2), ("dbo", "a]b", "d_id", "int", 3),
                                        ("dbo", "c", "c_id", "int", 1), ("dbo", "d", "d_id", "int", 1)])
    st2 = views.statements(plan(s), "my_views")
    assert st2["views"][0]["sql"].startswith("CREATE OR ALTER VIEW [my_views].[vw_a]]b] AS") and "[dbo].[a]]b] AS f" in st2["views"][0]["sql"]
    with pytest.raises(ValueError):
        views.schema_sql("bad;name")


def test_views_on_tpch_and_an_empty_plan():
    p = plan(names_only(load("tpch")))
    st = views.statements(p)
    names = [v["name"] for v in st["views"]]
    assert names[0] == "vw_LINEITEM" and any(n.startswith("vw_PARTSUPP_") or n.startswith("vw_ORDERS_") for n in names)   # R2 links are "hard"
    assert "LEFT JOIN [dbo].[ORDERS] AS d1 ON f.[L_ORDERKEY] = d1.[O_ORDERKEY]" in st["views"][0]["sql"]
    lonely = plan(Schema.from_information_schema([("dbo", "t", "id", "int", 1), ("dbo", "t", "x", "int", 2)]))
    assert views.statements(lonely)["views"] == []


def test_create_views_tool_dry_run_then_applies_through_the_statement_runner(shop, monkeypatch):
    ran = []

    def factory(item, tok):
        def execute(sql):
            return []
        execute.statement = lambda sql: ran.append(sql)
        return execute
    monkeypatch.setattr(server, "_execute_factory", factory)
    out = json.loads(server.create_views(*shop, schema="shop", confirmed=SHIP_TO))
    assert out["dry_run"] is True and ran == [] and [v["name"] for v in out["views"]] == ["vw_order_items", "vw_orders", "vw_orders_ship_to"]
    from fabric_backend import tool_status
    assert out["schema_sql"].startswith("IF NOT EXISTS") and tool_status.answer_note("create_views") in out["note"] and "creating has no recorded live run" in out["note"]
    out = json.loads(server.create_views(*shop, schema="shop", confirmed=SHIP_TO, dry_run=False))
    assert out["result"] == {"status": "Succeeded", "views": 3, "schema": "krusgraph"}
    assert [a["status"] for a in out["applied"]] == ["ok", "ok", "ok", "ok"] and ran[0].startswith("IF NOT EXISTS") and len(ran) == 4
    out = json.loads(server.create_views(*shop, schema="shop", views_schema="reporting", confirmed=SHIP_TO))
    assert all("[reporting]." in v["sql"] for v in out["views"])
    bad = json.loads(server.create_views(*shop, schema="shop", views_schema="x;drop"))
    assert bad["kind"] in ("unexpected", "bad_input") and "DROP" not in json.dumps(bad).upper().replace("X;DROP", "")


def test_create_views_explains_a_refusing_endpoint_and_suggests_a_warehouse(shop, monkeypatch):
    def factory(item, tok):
        def execute(sql):
            return []

        def statement(sql):
            raise RuntimeError("('42000', \"[42000] [Microsoft][ODBC Driver 18 for SQL Server][SQL Server]CREATE VIEW permission denied in database 'shop_lh'. (262)\")")
        execute.statement = statement
        return execute
    monkeypatch.setattr(server, "_execute_factory", factory)
    out = json.loads(server.create_views(*shop, schema="shop", dry_run=False))
    assert out["kind"] in ("sql_error", "no_access", "unexpected") and "warehouse" in out["hint"] and "result" not in out


# ------------------------------------------------------------------ data agent -----------------

def holds(p) -> dict:
    """validate_plan's answer as if every relationship held when counted (verdicts only, no row values)."""
    from fabric_backend import amounts
    return {"relationships": [{"source": r.source, "columns": r.source_cols, "target": r.target, "target_columns": r.target_cols,
                               "rule": r.rule, "verdict": "holds for all 5 rows with a value"} for r in p.relationships],
            "amount_levels": amounts.check(p)}


def runnable(shots):
    con = sqlite_with_seed()
    for f in shots:
        sql = re.sub(r"\[shop\]\.", "", f["query"]).replace("COUNT_BIG(", "COUNT(")
        sql = re.sub(r"SELECT TOP \((\d+)\) (.*)", lambda m: f"SELECT {m.group(2)} LIMIT {m.group(1)}", sql, flags=re.S)
        assert con.execute(sql).fetchall() is not None, f["question"]


def test_data_agent_draft_has_instructions_examples_and_rest_plan():
    p = plan(seed.schema("shop"), confirmed=SHIP_TO)
    d = data_agent.draft(p, INFO, "shop_agent", "shop")
    assert d["datasource"] == {"type": "LakehouseTables", "lakehouseReference": {"referenceType": "ById", "itemId": "lh-1", "workspaceId": WS}}
    assert d["instructions"].startswith("## Objective\nYou answer questions about the shop_lh data") and "square brackets" in d["instructions"]
    ds = d["datasource_instructions"]
    assert "- shop.order_items (OrderItems): one row per order_id+line_no (rule K5); columns order_id, line_no, product_id, quantity" in ds
    assert "- orders -> customers: orders.customer_id = customers.customer_id (rule R1): inferred from the names; not counted" in ds
    assert "- orders -> addresses: orders.ship_to_id = addresses.address_id (rule confirmed): confirmed by you; not counted" in ds
    assert "audit_log" in ds and d["datasource_description"].startswith("shop_lh, schema shop: ")
    assert 3 <= len(d["fewshots"]) <= 5 and all("JOIN" not in f["query"] for f in d["fewshots"])     # nothing counted: one table each
    assert d["fewshots"][0]["question"] == "How many order items are there?"
    assert d["tables_to_select"] == ["customers", "categories", "products", "addresses", "orders", "order_items", "audit_log"]
    assert d["rest"][0].startswith(f"POST /v1/workspaces/{WS}/dataAgents") and d["delegated_scope"].startswith("Item.ReadWrite.All")
    assert data_agent.draft(p, INFO, "shop_agent", "shop") == d
    wh = data_agent.draft(p, {**INFO, "item_kind": "Warehouse"}, "a", "dbo")
    assert wh["datasource"]["type"] == "FabricItem" and wh["datasource"]["itemReference"]["itemId"] == "lh-1"
    runnable(d["fewshots"])                                                          # the SQL runs (on SQLite, rewritten)
    checked = data_agent.draft(p, INFO, "shop_agent", "shop", validation=holds(p))
    assert any("JOIN [shop].[customers]" in f["query"] for f in checked["fewshots"]) and 3 <= len(checked["fewshots"]) <= 5
    runnable(checked["fewshots"])



class FakeFabric:
    """The data agent staging API as the specification describes it, in memory."""

    def __init__(self, existing_agent=None, fail=None):
        self.calls = []
        self.agents = {existing_agent: {"id": "da-1", "displayName": existing_agent, "type": "DataAgent"}} if existing_agent else {}
        self.settings, self.datasources, self.fewshots, self.published, self.selected = {}, [], [], [], []
        self.topics = {}                                            # DA2: Staging - Upload Datasource Topic, by file name
        self.fail = fail or {}

    def _hit(self, method, url, **k):
        self.calls.append((method, url.split("/v1/")[1], k.get("json"), k.get("params")))
        for needle, resp in self.fail.items():
            if needle in url:
                return resp
        if method == "get" and url.endswith("/items?type=DataAgent"):
            return Resp(200, {"value": list(self.agents.values())})
        if method == "post" and url.endswith("/dataAgents"):
            self.agents["new"] = {"id": "da-2", "displayName": k["json"]["displayName"], "type": "DataAgent"}
            return Resp(201, self.agents["new"])
        if method == "patch" and url.endswith("/staging/settings"):
            self.settings = k["json"]
            return Resp(200, k["json"])
        if method == "get" and url.endswith("/staging/datasources"):
            return Resp(200, {"value": self.datasources})
        if method == "post" and url.endswith("/staging/datasources"):
            ds = {"id": "ds-1", **k["json"]}
            self.datasources.append(ds)
            return Resp(201, ds)
        if method == "patch" and url.endswith("/staging/datasources/ds-1"):
            return Resp(200, k["json"])
        if method == "get" and url.endswith("/elements"):
            root = (k.get("params") or {}).get("rootId")
            tree = {None: [{"id": "T", "type": "Tables", "displayName": "Tables", "hasSubElements": True}],
                    "T": [{"id": "t-orders", "type": "Table", "displayName": "orders", "isSelected": False, "hasSubElements": True},
                          {"id": "t-customers", "type": "Table", "displayName": "customers", "isSelected": True, "hasSubElements": True},
                          {"id": "t-other", "type": "Table", "displayName": "other", "isSelected": False, "hasSubElements": True}]}
            return Resp(200, {"value": tree.get(root, [])})
        if method == "patch" and url.endswith("/elements"):
            self.selected.append(k["params"]["id"])
            return Resp(200, {})
        if method == "get" and url.endswith("/fewshots"):
            return Resp(200, {"value": self.fewshots})
        if method == "post" and url.endswith("/fewshots"):
            shot = {"id": f"fs-{len(self.fewshots) + 1}", **k["json"]}
            self.fewshots.append(shot)
            return Resp(201, shot)
        if method == "patch" and "/fewshots/" in url:
            fid = url.rsplit("/", 1)[1]
            for f in self.fewshots:
                if f["id"] == fid:
                    f.update(k["json"])
            return Resp(200, {})
        if method == "put" and url.endswith("/topics"):
            self.topics[k["params"]["fileName"]] = k["data"].decode("utf-8")
            return Resp(200, None, {"ETag": '"1"'})
        if method == "post" and url.endswith("/staging/publish"):
            self.published.append(k["json"])
            return Resp(200, k["json"])
        return Resp(404, {"message": f"unexpected {method} {url}"})


@pytest.fixture
def fake(monkeypatch):
    def install(**kw):
        f = FakeFabric(**kw)
        for m in ("get", "post", "patch", "put"):
            monkeypatch.setattr(requests, m, (lambda method: lambda url, **k: f._hit(method, url, **k))(m))
        return f
    return install


def test_create_data_agent_creates_configures_and_publishes_then_updates_in_place(shop, fake):
    out = json.loads(server.create_data_agent(*shop, name="shop_agent", schema="shop"))
    assert out["dry_run"] is True and "instructions" in out["agent"] and 3 <= len(out["agent"]["fewshots"]) <= 5
    n = len(out["agent"]["fewshots"])
    f = fake()
    out = json.loads(server.create_data_agent(*shop, name="shop_agent", schema="shop", dry_run=False))
    assert out["result"]["status"] == "Succeeded" and out["result"]["id"] == "da-2" and "error" not in out, out
    log = out["result"]["log"]
    assert log[0].startswith("created data agent 'shop_agent'") and "published" in log and f"examples: {n} added, 0 updated, 0 unchanged" in log
    assert any("selected 2 of 7 tables" in line for line in log)                 # orders selected now, customers already was; 'other' left alone
    assert f.selected == ["t-orders"] and f.settings["aiInstructions"].startswith("## Objective\nYou answer questions about the shop_lh data")
    assert f.datasources[0]["type"] == "LakehouseTables" and f.datasources[0]["lakehouseReference"]["itemId"] == "lh-1"
    assert len(f.fewshots) == n and f.published == [{"publishedDescription": "Published by Krusgraph from the inferred plan"}]
    assert not any(c[0] == "delete" for c in f.calls)
    # run again with one example changed: the agent and data source are reused, one fewshot patched, nothing added twice
    f.agents = {"shop_agent": {"id": "da-2", "displayName": "shop_agent", "type": "DataAgent"}}
    f.fewshots[0]["query"] = "SELECT 1"
    f.calls.clear()
    out = json.loads(server.create_data_agent(*shop, name="shop_agent", schema="shop", dry_run=False, publish=False))
    log = out["result"]["log"]
    assert log[0] == "reused data agent 'shop_agent' (da-2)" and "reused data source ds-1" in log
    assert f"examples: 0 added, 1 updated, {n - 1} unchanged" in log and "published" not in log and len(f.fewshots) == n
    assert not any(c[0] == "post" and c[1].endswith("/dataAgents") for c in f.calls)


def test_the_data_agents_examples_and_instructions_follow_the_privacy_rules(shop):
    """The live test of 27 October 2026: the dry run's examples grouped on customers.name (P1). As in
    answer_query_draft, the key stands in (or the column is left out) unless show_personal_data=true; since n130 the
    examples come from answer_query_draft itself, over checked joins."""
    out = json.loads(server.create_data_agent(*shop, name="shop_agent", schema="shop"))
    agent = out["agent"]
    ds = agent["datasource_instructions"]
    assert "- shop.customers (Customers): one row per customer_id (rule K2); columns customer_id, country" in ds
    assert "- shop.addresses (Addresses): one row per address_id (rule K2); columns address_id, customer_id" in ds
    assert "addresses.city; customers.name" in agent["instructions"]
    assert out["personal_data"]["left_out"] == ["addresses.city (P5: an address)", "customers.name (P1: a person's name)"]
    assert "show_personal_data=true" in out["personal_data"]["notice"]
    p = plan(seed.schema("shop"))
    d = data_agent.draft(p, INFO, "shop_agent", "shop", validation=holds(p))
    shot = next(f for f in d["fewshots"] if f["question"] == "How many order items are there per customer?")
    assert "[name]" not in shot["query"] and "t2.[customer_id], COUNT_BIG(*)" in shot["query"]
    personal = {("customers", "name"), ("addresses", "city")}
    for f in d["fewshots"]:
        for t, c in personal:
            alias = re.findall(rf"\[shop\]\.\[{t}\] AS (\w+)", f["query"])
            assert not any(f"{a}.[{c}]" in f["query"] for a in alias), (f["question"], t, c)
    categories = next(f for f in d["fewshots"] if f["question"] == "How many products are there per category?")
    assert "t1.[name]" in categories["query"]                                         # a category's name is not a person's
    shown = data_agent.draft(p, INFO, "shop_agent", "shop", show_personal_data=True, validation=holds(p))
    shot = next(f for f in shown["fewshots"] if f["question"] == "How many order items are there per customer?")
    assert "t2.[name]" in shot["query"] and "columns customer_id, name, country" in shown["datasource_instructions"]
    assert shown["personal_left_out"] == []
    runnable(d["fewshots"])


def test_a_join_that_ends_at_a_table_of_people_leaves_their_personal_columns_out():
    from fabric_backend.paths import shortest_paths, sql_for
    p = plan(seed.schema("shop"))
    path = shortest_paths(p, "orders", "customers", limit=1)[0]
    assert "t1.[name]" in sql_for(p, "orders", path)
    sql = sql_for(p, "orders", path, leave_out={("customers", "name")})
    assert "t1.[name]" not in sql and "t1.[customer_id], t1.[country]" in sql
    assert sql_for(p, "orders", path, leave_out={("customers", c) for c in ("customer_id", "name", "country")}).count("t1.[customer_id]") == 2


def test_create_data_agent_403_is_consent_404_is_not_found_and_a_strange_tree_is_reported(shop, fake):
    fake(fail={"/staging/settings": Resp(403, {"errorCode": "InsufficientScopes", "message": "scope"})})
    out = json.loads(server.create_data_agent(*shop, name="shop_agent", schema="shop", dry_run=False))
    assert out["kind"] == "consent" and "Item.ReadWrite.All" in out["hint"] and out["result"]["step"] == "setting the instructions"
    fake(fail={"/dataAgents": Resp(404, {"errorCode": "WorkspaceNotFound", "message": "gone"})})
    out = json.loads(server.create_data_agent(*shop, name="shop_agent", schema="shop", dry_run=False))
    assert out["kind"] == "not_found"
    f = fake(fail={"/elements": Resp(200, {"value": [{"weird": True}]})})
    out = json.loads(server.create_data_agent(*shop, name="shop_agent", schema="shop", dry_run=False))
    assert out["result"]["status"] == "Succeeded" and any("table selection skipped" in line for line in out["result"]["log"])


# ------------------------------------------------------------------ app starter ----------------

def test_app_starter_uses_the_api_definition_names():
    p = plan(seed.schema("shop"), confirmed=SHIP_TO)
    desc = server.describe_definition(decode(definition(p, "shop_api", WS, "ep", "SqlAnalyticsEndpoint")))
    s = app_starter.starter(desc, f"https://api.fabric.microsoft.com/v1/workspaces/{WS}/graphqlapis/x/graphql", "shop_api", WS)
    assert len(s["queries"]) == 5 and len({q["query"].split("(")[0] for q in s["queries"]}) == 5     # five different root types
    assert any("customer { customer_id country }" in q["query"] for q in s["queries"])                  # the field names are the API's; name is P1 (n87)
    assert not any(" name country" in q["query"] for q in s["queries"]) and "customers.name (P1" in " ".join(s["personal_data"]["left_out"])
    assert "ship_to → addresses (ManyToOne)" in s["lovable_prompt"]
    assert all(q["query"].startswith("query { ") and "(first: 10) { items {" in q["query"] for q in s["queries"])
    prompt = s["lovable_prompt"]
    assert 'GraphQL API "shop_api"' in prompt and "- orders (query `orders`, by key, read-only)" in prompt and "order_items" in prompt
    assert "client secret" in prompt and "```graphql" in prompt
    assert s["connection"]["endpoint"].endswith("/graphql") and "api.fabric.microsoft.com/.default" in s["connection"]["auth"]
    assert any("Introspection" in c for c in s["checklist"]) and any("Run Queries and Mutations" in c for c in s["checklist"])
    from fabric_backend import tool_status
    assert tool_status.answer_note("app_starter") in s["note"] and "as a draft; it creates nothing" in s["note"]


def test_app_starter_tool_reads_the_definition(shop, monkeypatch):
    existing = decode(definition(plan(seed.schema("shop")), "shop_api", WS, "ep-1", "SqlAnalyticsEndpoint"))
    monkeypatch.setattr(server, "find_item_by_name", lambda ws, name, headers, types=None: {"id": "api-1"} if name == "shop_api" else None)
    monkeypatch.setattr(server, "_graphql_definition", lambda ws, api_id, headers: existing)
    out = json.loads(server.app_starter("Sales", "shop_api"))
    assert out["connection"]["endpoint"] == f"https://api.fabric.microsoft.com/v1/workspaces/{WS}/graphqlapis/api-1/graphql"
    assert len(out["queries"]) == 5 and "shop_api" in out["lovable_prompt"]
    assert json.loads(server.app_starter("Sales", "nope"))["kind"] == "not_found"


# ------------------------------------------------------------------ tools/list -----------------

def test_creating_tools_are_listed_with_write_annotations_and_dry_run_default():
    from starlette.testclient import TestClient
    with TestClient(server.build_app()) as client:
        r = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
                        headers={"Accept": "application/json, text/event-stream"})
        body = r.text
        payload = json.loads(body.split("data: ", 1)[1].split("\n", 1)[0]) if "data: " in body else r.json()
        tools = {t["name"]: t for t in payload["result"]["tools"]}
    for name in ("create_semantic_model", "create_views", "create_data_agent"):
        a = tools[name]["annotations"]
        assert a["readOnlyHint"] is False and a["destructiveHint"] is True and a["idempotentHint"] is True, name
        assert tools[name]["inputSchema"]["properties"]["dry_run"]["default"] is True, name
        assert tools[name]["title"]
    assert tools["app_starter"]["annotations"]["readOnlyHint"] is True
    for word in ("create_semantic_model", "create_views", "create_data_agent", "app_starter"):
        assert word in server.mcp.instructions


def test_app_starter_backend_keeps_every_secret_out_of_the_browser():
    p = plan(seed.schema("shop"), confirmed=SHIP_TO)
    desc = server.describe_definition(decode(definition(p, "shop_api", WS, "ep", "SqlAnalyticsEndpoint")))
    endpoint = f"https://api.fabric.microsoft.com/v1/workspaces/{WS}/graphqlapis/x/graphql"
    s = app_starter.starter(desc, endpoint, "shop_api", WS)
    fn = s["backend"]["edge_function"]["source"]
    front = s["backend"]["frontend"]["source"]
    assert s["backend"]["edge_function"]["path"] == "supabase/functions/fabric-graphql/index.ts"
    for name in ("ENTRA_TENANT_ID", "ENTRA_CLIENT_ID", "ENTRA_CLIENT_SECRET", "FABRIC_GRAPHQL_ENDPOINT"):
        assert f'Deno.env.get("{name}")' in fn and name in s["backend"]["secrets"]
    assert endpoint in fn and "client_credentials" in fn and "https://api.fabric.microsoft.com/.default" in fn
    assert re.search(r"(mutation|subscription)", fn) and "Deno.serve" in fn
    assert not re.search(r"client_secret\s*[:=]\s*['\"][^'\"<]", fn)                     # no literal secret value anywhere
    assert not re.search(r"[0-9a-f]{32}|[A-Za-z0-9~._-]{40,}", fn.replace(WS, ""))          # nor anything that looks like one
    assert "login.microsoftonline.com" not in front and "api.fabric.microsoft.com" not in front and "SECRET" not in front
    assert 'supabase.functions.invoke("fabric-graphql"' in front
    assert fn in s["lovable_prompt"] and front in s["lovable_prompt"] and "ask me to add them, do not put values in code" in s["lovable_prompt"]
    per_user = s["backend"]["per_user_alternative"]
    assert "GraphQLApi.Execute.All" in per_user["source"] and "x-fabric-token" in per_user["source"] and "unverified" in per_user
    assert "docs.lovable.dev/integrations/microsoft-fabric" in s["backend"]["lovable_connector"]
    assert any("Service principals can use Fabric APIs" in c for c in s["checklist"]) and any("app_readiness" in c for c in s["checklist"])
    assert "unit-tested" in s["note"] and "26 October" not in s["note"]
