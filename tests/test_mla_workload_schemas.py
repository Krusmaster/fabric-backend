"""MLA (docs/SMOOTH/MULTI-SOURCE-WORKLOAD.md, round MLA): several schemas of one lakehouse in the Fabric workload editor.

The editor sends `schema: "sap+crm"` through the same API as one schema. What must hold, on the synthetic fixtures:

- review and check through workload_api name the tables `schema.table`; the map groups them by schema;
- nothing is linked across two schemas by a name rule or by the rows alone; a link across schemas a person adds is
  counted in one query on the one connection, waits in Decide until the count passes, and is never built before;
- the dry run's item names hold no "+" (silver_sap_crm);
- two schemas with tables of the same name (tests/fixtures/same_name_schemas.py: web.Customer and store.Customer) get
  distinct, stable names in silver, gold, the model, the ontology and the agent, and every source table is still read
  in its own schema;
- one schema answers exactly as before.

Nothing is written: both fixtures fail any POST, PATCH, PUT or DELETE.
"""
from __future__ import annotations

import json
import re

import pytest
from fixtures import multi_lakehouse as mlh
from fixtures import same_name_schemas as twin

from fabric_backend import infer, multi_schema, review as R, server, workload_api as W
from fabric_backend.dialects import TSQL
from fabric_backend.infer import PlanInputError
from fabric_backend.schema import Column, Schema, Table

E = mlh.EXPECTED["c"]
LINK = E["link"]
ALL = ["silver_notebook", "gold_views", "pipeline", "semantic_model", "graphql", "ontology", "data_agent"]


@pytest.fixture(autouse=True)
def _nothing_written(monkeypatch):
    monkeypatch.setattr(W, "token_scopes", lambda: None)
    yield
    assert mlh.WRITES == [] and twin.WRITES == []


def _base(schema: str = "sap+crm") -> dict:
    return {"workspace": mlh.WORKSPACE_ID, "source": "sales_product_lh", "source_name": "sales_product_lh", "schema": schema}


def _twin(schema: str = twin.SCHEMA) -> dict:
    return {"workspace": twin.WORKSPACE_ID, "source": twin.LAKEHOUSE, "source_name": twin.LAKEHOUSE, "schema": schema}


def _dry_run(base: dict, review: dict, kinds=ALL) -> dict:
    outs = [{"kind": k, "name": f"mla_{k}"} for k in kinds]
    return W.run_build_many(W.build_request({**base, "review": review, "outputs": outs, "dry_run": True}))


def _cards(a: dict) -> dict:
    assert a["refused"] == 0, a
    out = {c["output"]: c["answer"] for c in a["outputs"]}
    assert not [k for k, x in out.items() if x.get("error")], out
    return out


# ------------------------------------------------------------------------------------------------ the request
def test_the_request_takes_several_schemas_and_one_schema_as_before():
    body = {"workspace": "w", "source": "s"}
    assert W._source({**body, "schema": "sap+crm"})["schema"] == "sap+crm"
    assert W._source({**body, "schema": "sap+crm+sap"})["schema"] == "sap+crm"            # repeats dropped
    assert W._source({**body, "schema": " sap , crm "})["schema"] == "sap+crm"
    eleven = "+".join(f"s{i}" for i in range(11))
    with pytest.raises(W.BadRequest, match="at most 10"):
        W._source({**body, "schema": eleven})
    assert W._source({**body, "schema": "+".join(f"s{i}" for i in range(10))})["schema"].count("+") == 9
    with pytest.raises(W.BadRequest, match="letters, digits and underscores"):
        W._source({**body, "schema": "sap+crm-eu"})
    with pytest.raises(W.BadRequest, match="1024"):
        W._source({**body, "schema": "+".join(f"s{i}" + "a" * 120 for i in range(9))})
    # one schema: exactly as before (128 characters, no pattern: a warehouse schema may hold a space)
    assert W._source({**body, "schema": "Sales Data"})["schema"] == "Sales Data"
    assert W._source(body)["schema"] == "dbo"
    with pytest.raises(W.BadRequest, match="at most 128"):
        W._source({**body, "schema": "x" * 129})


def test_the_name_rules():
    assert multi_schema.slug("sap+crm") == "sap_crm" and multi_schema.slug("dbo") == "dbo"
    assert multi_schema.flat("sap.Customer") == "sap_Customer" and multi_schema.flat("orders") == "orders"
    assert multi_schema.unflat("sap+crm", "sap_Customer") == ("sap", "Customer")
    assert multi_schema.unflat("sap+sap_hr", "sap_hr_PA0001") == ("sap_hr", "PA0001")        # the longest schema first
    assert multi_schema.unflat("dbo", "sap_Customer") == ("dbo", "sap_Customer")            # one schema: unchanged
    assert TSQL.table("sap+crm", "crm_Account") == "[crm].[Account]" == TSQL.table("sap+crm", "crm.Account")
    assert TSQL.table("dbo", "crm_Account") == "[dbo].[crm_Account]"
    assert multi_schema.schema_words("sap+crm") == "schemas sap and crm" and multi_schema.schema_words("dbo") == "schema dbo"
    assert W._names({"kind": "pipeline", "name": "p"}, {}, "sap+crm") == [
        ("DataPipeline", "p"), ("Notebook", "silver_sap_crm"), ("Notebook", "gold_sap_crm"), ("Notebook", "p_check")]


def test_a_name_that_would_not_read_back_is_refused_not_guessed():
    s = Schema(schema="a+a_b")
    for key in ("a.b_c", "a_b.c"):                                  # both would be named a_b_c
        s.tables[key] = Table(key, [Column("id")], ["id"], schema="a+a_b")
    with pytest.raises(PlanInputError, match="a_b_c"):
        multi_schema.flatten(infer.plan(s))


# ------------------------------------------------------------------------------------------------ Check and Decide
def test_review_and_check_name_the_tables_schema_dot_table_and_the_map_groups_them(monkeypatch):
    ws = mlh.install(monkeypatch, "c")
    rv = W.run_review(W.review_request(_base()))
    ids = {it["id"] for it in rv["review"]["items"]}
    assert {"key:sap.KNA1", "key:crm.Account"} <= ids
    assert rv["review"]["source"]["schema"] == "sap+crm"
    names = [t["name"] for t in rv["map"]["tables"]]
    assert len(names) == E["tables"] and all(n.split(".")[0] in E["schemas"] for n in names)
    groups = [t["schema"] for t in rv["map"]["tables"]]
    assert groups == sorted(groups, key=["sap", "crm"].index)        # the map: sap's tables, then crm's
    c = W.run_check(W.check_request({**_base(), "review": rv["review"], "max_items": 200}))
    assert c["check"] and len({con.lakehouse for con in ws.connections}) == 1
    assert any("[sap].[KNA1]" in q for con in ws.connections for q in con.queries)


def test_no_name_rule_and_no_row_count_links_two_schemas(monkeypatch):
    ws = twin.install(monkeypatch)
    p = server._hosted_plan(multi_schema.read(lambda ex, n: ws.read_schema(n), None, twin.SCHEMA), None, None,
                            twin.Connection(ws))
    assert p.ambiguous == []                                        # store.Customer is never a candidate for web.Orders
    assert all(multi_schema.same_part(p.schema.schema, r.source, r.target) for r in p.relationships)
    assert all(multi_schema.same_part(p.schema.schema, x["source"], x["target"]) for x in p.proposed if "target" in x)


def test_a_link_across_schemas_is_counted_in_one_query_waits_and_is_not_built(monkeypatch):
    ws = mlh.install(monkeypatch, "c")
    rv = W.run_review(W.review_request({**_base(), "confirmed": [LINK]}))
    rid = R.rel_id(LINK["source"], LINK["source_cols"], LINK["target"])
    item = next(it for it in rv["review"]["items"] if it["id"] == rid)
    assert R.needs_decision(item) and "Check against the rows" in R.why_decide(item)
    c = W.run_check(W.check_request({**_base(), "review": rv["review"], "max_items": 200}))
    item = next(it for it in c["review"]["items"] if it["id"] == rid)
    assert item["check"]["status"] == "failed"                      # 3 of 4 filled values found: 1 orphan
    q = [x for con in ws.connections for x in con.queries if "SAP_Customer_No__c" in x and "[sap].[KNA1]" in x]
    assert q and "[crm].[Account]" in q[0]                          # one query, two schemas, one connection
    assert R.needs_decision(item)
    kept, left = W.apply_review(infer.plan(multi_schema.combine([ws.read_schema("sales_product_lh", n) for n in ("sap", "crm")]),
                                           confirmed=[LINK]), c["review"])
    assert not any(r.source == LINK["source"] and r.target == LINK["target"] for r in kept.relationships)
    assert any(x["id"] == rid and "only after Check" in x["because"] for x in left)
    passed = json.loads(json.dumps(c["review"]))                    # the same link once the count passes: built
    next(it for it in passed["items"] if it["id"] == rid)["check"]["status"] = "passed"
    kept, _ = W.apply_review(infer.plan(multi_schema.combine([ws.read_schema("sales_product_lh", n) for n in ("sap", "crm")]),
                                        confirmed=[LINK]), passed)
    assert any(r.source == LINK["source"] and r.target == LINK["target"] for r in kept.relationships)
    assert not R.needs_decision(next(it for it in passed["items"] if it["id"] == rid))


# ------------------------------------------------------------------------------------------------ Dry run
def test_the_dry_run_over_sap_and_crm_names_both_and_no_item_name_holds_a_plus(monkeypatch):
    mlh.install(monkeypatch, "c")
    rv = W.run_review(W.review_request(_base()))
    a = _dry_run(_base(), rv["review"], ["pipeline"])               # the pipeline's notebooks get default names
    text = json.dumps(a)
    assert "silver_sap_crm" in text and "gold_sap_crm" in text
    names = re.findall(r'"name": "([^"]+)"', text)
    assert names and not any("+" in n for n in names)
    silver = json.loads(server.silver_notebook_draft(workspace=mlh.WORKSPACE, source="sales_product_lh", schema="sap+crm"))
    assert silver["notebook"]["name"] == "silver_sap_crm"
    steps = {s["writes"] for s in silver["steps"]}
    assert {"silver.sap_KNA1", "silver.crm_Account"} <= steps and not any("+" in s or s.count(".") > 1 for s in steps)
    assert {"sap.KNA1", "crm.Account"} <= {s["table"] for s in silver["steps"]}   # the dry run names the source schema.table


def _identifiers(cards: dict) -> dict[str, set[str]]:
    """The names each output gives the twin fixture's tables."""
    silver = {s["writes"].split(".", 1)[1] for s in cards["silver_notebook"]["steps"]}
    gold = {v["name"].split(".", 1)[1] for v in cards["gold_views"]["views"]}
    model = {k.rsplit("/", 1)[1][:-5] for k in cards["semantic_model"]["parts"] if k.startswith("definition/tables/")}
    ontology = {k.rsplit("/", 1)[1][:-5] for k in cards["ontology"]["parts"] if k.startswith("entities/")}
    agent = set(cards["data_agent"]["agent"]["tables_to_select"])
    return {"silver": silver, "gold": gold, "model": model, "ontology": ontology, "agent": agent}


def test_two_schemas_with_tables_of_the_same_name_get_distinct_stable_names(monkeypatch):
    ws = twin.install(monkeypatch)
    rv = W.run_review(W.review_request(_twin()))
    assert {"key:web.Customer", "key:store.Customer"} <= {it["id"] for it in rv["review"]["items"]}
    a = _dry_run(_twin(), rv["review"])
    cards = _cards(a)
    got = _identifiers(cards)
    labels = {n["column"]: set() for n in a["flow"]["nodes"]}
    for n in a["flow"]["nodes"]:
        labels[n["column"]].add(n["label"])
    assert {"web.Customer", "store.Customer"} <= labels["bronze"]   # the diagram: the source tables as schema.table ...
    assert {"silver.web_Customer", "silver.store_Customer"} <= labels["silver"]   # ... and the names the build gives them
    assert not any("+" in n["label"] or "+" in n["id"] for n in a["flow"]["nodes"])
    assert {"web_Customer", "store_Customer", "web_Orders", "store_Orders"} <= got["silver"] == got["agent"]
    # a view per fact table and, as the model reads gold, per dimension table (DPM1); lower case, as MLV stores them
    assert got["gold"] == {"web_orders", "store_orders", "web_customer", "store_customer", "web_product", "store_store"}
    assert {"web_Customer", "store_Customer", "web_Orders", "store_Orders"} <= got["model"]
    assert {"WebCustomer", "StoreCustomer", "WebOrders", "StoreOrders"} <= got["ontology"]
    for what, names in got.items():                                 # distinct, and a name a Fabric item can hold
        assert len({n.lower() for n in names}) == len(names) and all(re.fullmatch(r"\w+", n) for n in names), (what, names)
    # every source table is read in its own schema
    silver = server.silver_notebook_draft(workspace=twin.WORKSPACE, source=twin.LAKEHOUSE, schema=twin.SCHEMA)
    text = json.loads(silver)["notebook"]["content"]
    assert '"web_Customer": ["web", "Customer"]' in text and '"store_Customer": ["store", "Customer"]' in text
    assert "def source(table):\n    return q(*SOURCE_NAMES[table])" in text
    gold = cards["gold_views"]["views"]
    assert any("FROM `silver`.`web_Orders` AS f" in v["sql"] and "`silver`.`web_Customer`" in v["sql"] for v in gold)
    graphql = {o["graphqlType"]: o["sourceObject"] for d in cards["graphql"]["definition"]["datasources"] for o in d["objects"]}
    assert graphql["web_Customer"] == "web.Customer" and graphql["store_Customer"] == "store.Customer"
    shots = json.dumps(cards["data_agent"]["agent"]["fewshots"])     # the agent's examples on the source tables
    assert "[web].[Orders]" in shots or "[store].[Orders]" in shots
    assert "web+store" not in shots and "web+store" not in cards["data_agent"]["layer"]
    assert not ws.connections or len({c.lakehouse for c in ws.connections}) == 1
    # stable: the same names in the other order of the schemas
    monkeypatch.undo()
    monkeypatch.setattr(W, "token_scopes", lambda: None)
    twin.install(monkeypatch)
    rv2 = W.run_review(W.review_request(_twin("store+web")))
    assert _identifiers(_cards(_dry_run(_twin("store+web"), rv2["review"]))) == got


def test_the_model_and_ontology_on_the_source_read_each_table_in_its_schema(monkeypatch):
    twin.install(monkeypatch)
    model = json.loads(server.semantic_model_draft(workspace=twin.WORKSPACE, source=twin.LAKEHOUSE, schema=twin.SCHEMA))
    part = model["parts"]["definition/tables/web_Customer.tmdl"]
    assert "entityName: Customer" in part and "schemaName: web" in part
    onto = json.loads(server.create_ontology(workspace=twin.WORKSPACE, source=twin.LAKEHOUSE, schema=twin.SCHEMA, name="o"))
    part = onto["parts"]["tables/StoreCustomer.tmdl"]               # on the source tables: each in its own schema
    assert "entityName: Customer" in part and "schemaName: store" in part
    assert "web+store" not in "".join(v for k, v in onto["parts"].items() if k.startswith("tables/"))


# ------------------------------------------------------------------------------------------------ one schema
def test_one_schema_is_planned_and_built_exactly_as_before(monkeypatch):
    mlh.install(monkeypatch, "c")
    rv = W.run_review(W.review_request(_base("sap")))
    assert all("." not in t["name"] and "schema" not in t for t in rv["map"]["tables"])
    p = infer.plan(Schema.from_information_schema([("dbo", "orders", "id", "int", 1), ("dbo", "orders", "customer_id", "int", 2),
                                                   ("dbo", "customers", "id", "int", 1)], schema="dbo"))
    assert multi_schema.flatten(p) is p
    assert W.apply_review(p, {"items": []})[0].relationships == p.relationships
    silver = json.loads(server.silver_notebook_draft(workspace=mlh.WORKSPACE, source="sales_product_lh", schema="sap"))
    assert silver["notebook"]["name"] == "silver_sap" and {"silver.KNA1"} <= {s["writes"] for s in silver["steps"]}
