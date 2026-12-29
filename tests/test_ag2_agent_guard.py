"""AG2 (13 December 2026): query_check reads CTEs and judges a fan-out through a chain of joins; create_data_agent runs
every example query it writes through query_check (Agent Guard) and tells the agent to join only on the plan's
relationships.

The queries are written for these tests over the synthetic shop (fabric_backend.seed, the demo's counts) and the
synthetic SAP demo (fabric_backend.sap_demo in SQLite, counted with evidence.validate). Nothing is read from Fabric."""
import json

import pytest

from fabric_backend import agent_context, data_agent, demo, evidence, query_check, sap_demo, seed, server
from fabric_backend.infer import plan
from test_creating_tools import fake, holds, shop as hosted_shop  # noqa: F401 - fixtures are used by name

INFO = {"item_name": "demo_lh", "item_kind": "Lakehouse", "item_id": "lh-1", "workspace_id": "ws-1"}


@pytest.fixture(scope="module")
def shop():
    return plan(seed.schema("shop"), keys=demo.DEMO_KEYS), demo.demo_validation()


@pytest.fixture(scope="module")
def sap():
    s, execute = sap_demo.sqlite()
    p = plan(s)
    return p, evidence.validate(p, execute, max_items=200)


def _read(out: dict) -> dict:
    assert out["status"] == "read", out
    return out


# ------------------------------------------------------------------ CTEs ----------------------------------------------

def test_shop_a_cte_over_one_table_is_read_as_that_table(shop):
    p, counts = shop
    out = _read(query_check.check(p, """WITH recent AS (SELECT order_id, customer_id FROM shop.orders WHERE order_date > '2026-01-01')
SELECT c.name, COUNT(*) AS n FROM recent r JOIN shop.customers c ON c.customer_id = r.customer_id GROUP BY c.name""", counts))
    [j] = out["joins"]
    assert j["status"] == "matches" and j["relationship"] == "orders.customer_id → customers.customer_id"
    assert j["counts"]["orphans"] == 0
    assert out["unknown_columns"] == [] and out["fan_out"] == []


def test_shop_a_cte_of_a_cte_keeps_the_table_and_its_columns(shop):
    p, counts = shop
    out = _read(query_check.check(p, """WITH o AS (SELECT * FROM shop.orders), o2 AS (SELECT order_id, customer_id AS cust FROM o)
SELECT COUNT(*) FROM o2 JOIN shop.customers c ON c.customer_id = o2.cust""", counts))
    assert out["joins"][0]["status"] == "matches" and out["unknown_columns"] == []
    bad = _read(query_check.check(p, "WITH o AS (SELECT order_id FROM shop.orders) SELECT o.colour FROM o", counts))
    assert bad["unknown_columns"][0]["column"] == "o.colour" and "exposes no column" in bad["unknown_columns"][0]["why"]


def test_shop_a_header_amount_through_a_cte_is_a_fan_out(shop):
    p, counts = shop
    out = _read(query_check.check(p, """WITH prices AS (SELECT product_id, list_price FROM shop.products)
SELECT SUM(pr.list_price) AS revenue FROM shop.order_items oi JOIN prices pr ON pr.product_id = oi.product_id""", counts))
    [w] = out["fan_out"]
    assert w["amount"] == "products.list_price" and w["line_table"] == "order_items" and "too large" in w["warning"]


def test_shop_a_pre_grouped_cte_on_the_header_key_is_not_a_fan_out(shop):
    p, counts = shop
    out = _read(query_check.check(p, """WITH sold AS (SELECT product_id, SUM(quantity) AS qty FROM shop.order_items GROUP BY product_id)
SELECT SUM(p.list_price * s.qty) AS value, SUM(p.list_price) AS list_total
FROM shop.products p JOIN sold s ON s.product_id = p.product_id""", counts))
    assert out["fan_out"] == [] and "not_judged" not in out
    assert out["joins"][0]["status"] == "matches" and "grouped by product_id" in out["joins"][0]["through"][0]


def test_shop_a_header_amount_summed_outside_a_cte_that_joins_the_lines_is_a_fan_out(shop):
    p, counts = shop
    out = _read(query_check.check(p, """WITH flat AS (SELECT p.category_id, p.list_price FROM shop.products p
  JOIN shop.order_items oi ON oi.product_id = p.product_id)
SELECT category_id, SUM(list_price) FROM flat GROUP BY category_id""", counts))
    [w] = out["fan_out"]
    assert w["amount"] == "products.list_price" and w["through"] == "the CTE or derived table flat"


@pytest.mark.parametrize("sql,reason", [
    ("WITH RECURSIVE t AS (SELECT order_id FROM shop.orders) SELECT * FROM t", "recursive CTE"),
    ("WITH t AS (SELECT order_id FROM t) SELECT * FROM t", "reads itself"),
    ("WITH t (a) AS (SELECT order_id FROM shop.orders) SELECT * FROM t", "column list"),
    ("WITH t AS (SELECT 1 AS a), t AS (SELECT 2 AS a) SELECT * FROM t", "defined twice"),
    ("WITH t AS (WITH u AS (SELECT 1 AS a) SELECT * FROM u) SELECT * FROM t", "WITH inside a CTE"),
    ("WITH t AS (SELECT order_id FROM shop.orders) DELETE FROM shop.orders", "not a SELECT"),
])
def test_a_cte_it_cannot_read_is_could_not_read_with_the_reason(shop, sql, reason):
    p, counts = shop
    out = query_check.check(p, sql, counts)
    assert out["status"] == "could_not_read" and reason in out["reason"], out


def test_sap_a_cte_grouped_by_the_order_key_is_not_a_fan_out(sap):
    p, counts = sap
    out = _read(query_check.check(p, """WITH items AS (SELECT MANDT, VBELN, COUNT(*) AS n FROM sap.sap_vbap GROUP BY MANDT, VBELN)
SELECT k.KUNNR, SUM(k.NETWR) AS order_value, SUM(i.n) AS items
FROM sap.sap_vbak k JOIN items i ON i.MANDT = k.MANDT AND i.VBELN = k.VBELN GROUP BY k.KUNNR""", counts))
    assert out["fan_out"] == [] and "not_judged" not in out
    assert out["joins"][0]["relationship"] == "sap_vbap.MANDT+VBELN → sap_vbak.MANDT+VBELN"


def test_sap_a_cte_of_the_order_header_joined_to_its_items_is_a_fan_out(sap):
    p, counts = sap
    out = _read(query_check.check(p, """WITH hdr AS (SELECT MANDT, VBELN, KUNNR, NETWR FROM sap.sap_vbak)
SELECT h.KUNNR, SUM(h.NETWR) FROM hdr h JOIN sap.sap_vbap p ON p.MANDT = h.MANDT AND p.VBELN = h.VBELN GROUP BY h.KUNNR""", counts))
    [w] = out["fan_out"]
    assert w["amount"] == "sap_vbak.NETWR" and w["rows_per_header"]["max_lines"] == 3


def test_a_cte_used_twice_is_reported_once(sap):
    p, counts = sap
    out = _read(query_check.check(p, """WITH it AS (SELECT * FROM sap.sap_vbap)
SELECT SUM(a.NETWR) FROM it a JOIN it b ON a.MANDT = b.MANDT AND a.VBELN = b.VBELN""", counts))
    assert len(out["joins"]) == 1
    [w] = out["fan_out"]                      # MEET1: said once, and judged now: two item rows meet only in their order
    assert w["kind"] == "meet_in_parent" and w["parent"] == "sap_vbak" and "not_judged" not in out


# ------------------------------------------------------------------ chains --------------------------------------------

def test_sap_the_order_value_over_items_and_schedule_lines_is_a_chain_fan_out(sap):
    p, counts = sap
    out = _read(query_check.check(p, """SELECT k.KUNNR, SUM(k.NETWR) AS order_value FROM sap.sap_vbak k
JOIN sap.sap_vbap p ON p.MANDT = k.MANDT AND p.VBELN = k.VBELN
JOIN sap.sap_vbep e ON e.MANDT = p.MANDT AND e.VBELN = p.VBELN AND e.POSNR = p.POSNR GROUP BY k.KUNNR""", counts))
    assert [j["status"] for j in out["joins"]] == ["matches", "matches"]
    [w] = out["fan_out"]
    assert w["amount"] == "sap_vbak.NETWR" and w["repeated_per"] == "sap_vbep"
    assert [c["relationship"] for c in w["chain"]] == ["sap_vbap.MANDT+VBELN → sap_vbak.MANDT+VBELN",
                                                       "sap_vbep.MANDT+VBELN+POSNR → sap_vbap.MANDT+VBELN+POSNR"]
    assert "sap_vbap and on to sap_vbep repeats it on every sap_vbep row" in w["warning"]
    assert "not_judged" not in out


def test_sap_the_item_value_over_its_schedule_lines_is_flagged_once(sap):
    p, counts = sap
    out = _read(query_check.check(p, """SELECT SUM(p.NETWR) FROM sap.sap_vbak k
JOIN sap.sap_vbap p ON p.MANDT = k.MANDT AND p.VBELN = k.VBELN
JOIN sap.sap_vbep e ON e.MANDT = p.MANDT AND e.VBELN = p.VBELN AND e.POSNR = p.POSNR""", counts))
    [w] = out["fan_out"]
    assert w["amount"] == "sap_vbap.NETWR" and w["line_table"] == "sap_vbep" and "chain" not in w
    assert "not_judged" not in out


def test_sap_one_item_by_its_number_still_repeats_per_schedule_line(sap):
    p, counts = sap
    out = _read(query_check.check(p, """SELECT SUM(k.NETWR) FROM sap.sap_vbak k
JOIN sap.sap_vbap p ON p.MANDT = k.MANDT AND p.VBELN = k.VBELN AND p.POSNR = 10
JOIN sap.sap_vbep e ON e.MANDT = p.MANDT AND e.VBELN = p.VBELN AND e.POSNR = p.POSNR""", counts))
    [w] = out["fan_out"]
    assert w["repeated_per"] == "sap_vbep"
    one = _read(query_check.check(p, """SELECT SUM(k.NETWR) FROM sap.sap_vbak k
JOIN sap.sap_vbap p ON p.MANDT = k.MANDT AND p.VBELN = k.VBELN AND p.POSNR = 10""", counts))
    assert one["fan_out"] == [] and "not_judged" not in one                       # one item per order: one row


def test_sap_a_chain_the_plan_does_not_decide_stays_not_judged(sap):
    p, counts = sap
    out = _read(query_check.check(p, """SELECT SUM(k.NETWR) FROM sap.sap_vbak k
JOIN sap.sap_vbep e ON e.MANDT = k.MANDT AND e.VBELN = k.VBELN""", counts))
    assert out["fan_out"] == [] and "not judged" in out["not_judged"][0]["reason"]
    assert out["joins"][0]["status"] == "not_covered"


def test_shop_one_to_one_steps_in_a_chain_add_no_warning(shop):
    p, counts = shop
    out = _read(query_check.check(p, """SELECT cat.name, SUM(p.list_price) FROM shop.categories cat
JOIN shop.products p ON p.category_id = cat.id
JOIN shop.order_items oi ON oi.product_id = p.product_id
JOIN shop.orders o ON o.order_id = oi.order_id
JOIN shop.customers cu ON cu.customer_id = o.customer_id GROUP BY cat.name""", counts))
    [w] = out["fan_out"]
    assert w["line_table"] == "order_items" and "chain" not in w and "not_judged" not in out


# ------------------------------------------------------------------ Agent Guard ---------------------------------------

def test_the_instructions_tell_the_agent_to_join_only_on_the_plans_relationships(sap, shop):
    for p, counts in (sap, shop):
        d = data_agent.draft(p, INFO, "agent", p.schema.schema, validation=counts)
        line = next(x for x in d["instructions"].split("\n") if x.startswith("- Relationships (Agent Guard)"))
        for r in p.relationships:
            assert f"{r.source}.{'+'.join(r.source_cols)} -> {r.target}.{'+'.join(r.target_cols)}" in line
        assert len(d["instructions"]) <= agent_context.MAX_INSTRUCTIONS


def test_the_guard_line_keeps_within_its_budget(sap):
    p, _ = sap
    line = agent_context.guard_line(p, limit=400)
    assert len(line) <= 400 and line.endswith(f"and {len(p.relationships) - 3} more in the data source instructions.")
    from dataclasses import replace
    assert "no relationship" in agent_context.guard_line(replace(p, relationships=[]))


@pytest.mark.parametrize("which", ["shop", "sap"])
def test_every_example_krusgraph_writes_passes_the_guard(which, request):
    p, counts = request.getfixturevalue(which)
    for v in (None, counts):
        d = data_agent.draft(p, INFO, "agent", p.schema.schema, validation=v)
        before = (len(d["fewshots"]), len(d["templates"]))
        g = data_agent.guard(d, p, v)
        assert g["dropped"] == [] and g["not_read"] == [], g
        assert (len(d["fewshots"]), len(d["templates"])) == before


def test_sap_an_example_with_a_fan_out_is_dropped_and_named(sap):
    p, counts = sap
    d = data_agent.draft(p, INFO, "agent", "sap", validation=counts)
    bad = {"question": "What is the order value per customer?",
           "query": "SELECT k.KUNNR, SUM(k.NETWR) AS order_value FROM [sap].[sap_vbak] AS k JOIN [sap].[sap_vbap] AS p "
                    "ON p.MANDT = k.MANDT AND p.VBELN = k.VBELN GROUP BY k.KUNNR"}
    partial = {"question": "How many items per order?",
               "query": "SELECT k.VBELN, COUNT(*) FROM [sap].[sap_vbak] AS k JOIN [sap].[sap_vbap] AS p ON p.VBELN = k.VBELN "
                        "GROUP BY k.VBELN"}
    d["fewshots"] = d["fewshots"] + [bad, partial]
    g = data_agent.guard(d, p, counts)
    assert [x["question"] for x in g["dropped"]] == [bad["question"], partial["question"]]
    assert g["dropped"][0]["why"].startswith("fan-out: SUM(k.NETWR): sap_vbak.NETWR is on sap_vbak")
    assert g["dropped"][1]["why"].startswith("a join on part of a relationship")
    assert bad not in d["fewshots"] and partial not in d["fewshots"]
    assert "2 dropped" in g["summary"]


def test_sap_the_guard_checks_the_silver_layer_on_its_schema_and_leaves_gold_views_alone(sap):
    p, counts = sap
    layers = [{"layer": "silver", "schema": "silver"}, {"layer": "gold", "schema": "gold", "tables": ["sap_vbap_wide"]}]
    d = data_agent.draft(p, INFO, "agent", "sap", validation=counts, layers=layers)
    silver = next(x for x in d["layers"] if x["layer"] == "silver")
    gold = next(x for x in d["layers"] if x["layer"] == "gold")
    gold["templates"] = [{"question": "Rows per order in the gold view", "query": "SELECT COUNT_BIG(*) FROM [gold].[sap_vbap_wide]"}]
    silver["fewshots"].append({"question": "Order value over schedule lines",
                               "query": "SELECT SUM(k.NETWR) FROM [silver].[sap_vbak] k JOIN [silver].[sap_vbap] p ON p.MANDT = k.MANDT "
                                        "AND p.VBELN = k.VBELN JOIN [silver].[sap_vbep] e ON e.MANDT = p.MANDT AND e.VBELN = p.VBELN "
                                        "AND e.POSNR = p.POSNR"})
    g = data_agent.guard(d, p, counts)
    [x] = g["dropped"]
    assert x["where"] == "example queries (silver layer, schema silver)" and "sap_vbep" in x["why"]
    assert len(gold["templates"]) == 1 and "gold views of gold" in g["not_checked"][0]


def test_shop_the_dry_run_drops_a_fan_out_example_and_says_why(hosted_shop, fake, monkeypatch):  # noqa: F811
    real = agent_context.examples
    bad = {"question": "What is the total list price per order?",
           "query": "-- written for AG2's test\nSELECT oi.[order_id], SUM(p.[list_price]) AS total FROM [shop].[order_items] AS oi "
                    "JOIN [shop].[products] AS p ON oi.[product_id] = p.[product_id] GROUP BY oi.[order_id]",
           "tables": ["order_items", "products"], "joins": ["order_items -> products"]}
    monkeypatch.setattr(agent_context, "examples", lambda *a, **k: (real(*a, **k)[0] + [bad], real(*a, **k)[1]))
    monkeypatch.setattr(server._evidence, "validate", lambda p, execute, max_items=200: holds(p))
    out = json.loads(server.create_data_agent(*hosted_shop, name="shop_agent", schema="shop", validate=True))
    guard = out["agent_guard"]
    [x] = guard["dropped"]
    assert x["question"] == bad["question"] and x["where"] == "example queries"
    assert "SUM(p.[list_price])" in x["why"] and "order_items" in x["why"]
    assert all(f["question"] != bad["question"] for f in out["agent"]["fewshots"])
    assert "Relationships (Agent Guard)" in out["agent"]["instructions"]
