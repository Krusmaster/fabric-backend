"""GOLD2 (a tester's run in the Fabric workload, 18 December 2026): 10 of 10 keys and no link, so no fact table, an
empty gold schema after a green run, no data product suggestion and nothing said. Now: the reason is said from the plan
(gold.no_fact_reason, workload_api.no_products_reason), gold holds one entity view per table with a key instead, and a
link the rows proposed is asked about in the review (review.proposed_questions), so it can be accepted."""
import json
import sqlite3

import pytest

from fabric_backend import gold, review, seed, server, workload_api
from fabric_backend.infer import PlanInputError, plan
from fabric_backend.schema import Column, Schema, Table

INFO = dict(workspace_id="ws", item_id="lh-1", item_name="sales_lh", item_kind="Lakehouse", schema="sales", schemas_enabled=True)


def _t(name, cols):
    return Table(name, [Column(c, t) for c, t in cols], schema="sales")


def no_link_schema():
    """Three tables, each keyed by a bare `id`, and a reference column no name rule reads (R2 skips `id`, R1 needs
    `customers_id`): the tester's shape, synthetic."""
    return Schema({t.name: t for t in [
        _t("customers", [("id", "int"), ("name", "string"), ("country", "string")]),
        _t("orders", [("id", "int"), ("buyer", "int"), ("amount", "double"), ("ordered", "date")]),
        _t("products", [("id", "int"), ("title", "string")]),
    ]}, schema="sales")


def no_link_plan():
    p = plan(no_link_schema())
    assert p.relationships == [] and all(k[0] == ["id"] for k in p.keys.values())
    return p


# ------------------------------------------------------------------ gold: the reason and the entity views -----------

def test_no_fact_gives_one_entity_view_per_keyed_table_and_says_why():
    s = gold.spec(no_link_plan(), INFO)
    assert s["views"] == []                                                # still no fact view
    assert [v["name"] for v in s["entity_views"]] == ["gold.customers", "gold.orders", "gold.products"]
    assert all(v["kind"] == "entity" and v["joins"] == [] and v["filters"] == [] for v in s["entity_views"])
    nf = s["no_fact"]
    assert nf["kind"] == "no_fact" and nf["links"] == 0 and nf["keyed"] == 3 and nf["tables"] == 3
    assert nf["words"].startswith("No links between these tables were found, so no table is a fact table: gold holds no fact "
                                  "view, and there are no data product suggestions.")
    assert "Gold holds 3 entity or dimension view(s) instead" in nf["words"]
    why = " ".join(nf["why"])
    assert "R0: the source declares no foreign keys" in why
    assert "R2 does not link on a key named just `id`, and 3 table(s) are keyed by `id`" in why
    assert any("Check against the rows" in f for f in nf["fix"])
    assert not any(w in json.dumps(nf) for w in ("create_backend", "plan_backend", "confirmed="))   # no tool names in the editor's words


def test_the_entity_views_keep_the_guards_and_the_owner():
    s = gold.spec(no_link_plan(), INFO)
    src = gold.notebook_source(s)
    assert 'WRITES = ["customers", "orders", "products"]' in src           # the guard checks every name before anything is created
    assert "is_ours_or_absent" in src and "was not created by this notebook" in src
    sql = gold.statements(s)[1]["sql"]
    assert 'TBLPROPERTIES ("krusgraph.gold"="lh-1/sales")' in sql
    assert "CONSTRAINT orders_key_present CHECK (`id` IS NOT NULL) ON MISMATCH DROP" in sql
    assert "Krusgraph gold entity view of orders" in sql and "entity view (no fact table found)" in sql
    assert "No fact table in this plan, so 3 entity view(s) instead" in src
    assert gold.written(s) == ["gold.customers", "gold.orders", "gold.products"]
    with pytest.raises(PlanInputError):                                     # never onto a silver table
        gold.spec(no_link_plan(), INFO, gold_schema="silver")
    with pytest.raises(PlanInputError):                                     # never onto a source table
        gold.spec(no_link_plan(), INFO, gold_schema="sales")


def test_an_entity_view_runs_on_sqlite_and_drops_a_row_without_its_key():
    s = gold.spec(no_link_plan(), INFO)
    con = sqlite3.connect(":memory:")
    con.execute("ATTACH DATABASE ':memory:' AS silver")
    con.execute("CREATE TABLE silver.`orders` (`id`, `buyer`, `amount`, `ordered`)")
    con.executemany("INSERT INTO silver.`orders` VALUES (?, ?, ?, ?)", [(1, 7, 10.0, "2026-12-01"), (None, 8, 5.0, "2026-12-02")])
    con.row_factory = sqlite3.Row
    orders = next(v for v in s["entity_views"] if v["fact"] == "orders")
    rows = gold.run_select(orders, s, lambda sql: [dict(r) for r in con.execute(sql).fetchall()])
    assert rows == [{"id": 1, "buyer": 7, "amount": 10.0, "ordered": "2026-12-01"}]


def test_a_plan_with_fact_tables_is_as_before():
    s = gold.spec(plan(seed.schema("shop")), dict(INFO, schema="shop"))
    assert s["views"] and "entity_views" not in s and "no_fact" not in s
    d = gold.spec(plan(seed.schema("shop")), dict(INFO, schema="shop"), dimensions=True)
    assert "entity_views" not in d and all(v["kind"] == "dimension" for v in d["dimension_views"])


def test_tables_named_explicitly_get_no_entity_view():
    with pytest.raises(PlanInputError, match="only fact tables get a gold view"):
        gold.spec(no_link_plan(), INFO, tables=["orders"])


def test_no_key_at_all_says_gold_will_hold_0_views():
    p = plan(Schema({"log": _t("log", [("happened", "string"), ("text", "string")])}, schema="sales"))
    s = gold.spec(p, INFO)
    assert gold.all_views(s) == [] and "entity_views" not in s
    assert s["no_fact"]["words"].endswith("Gold will hold 0 views: no table has a key Krusgraph can use.")
    assert s["no_fact"]["fix"][0].startswith("Give a key on Decide")


def test_links_but_no_fact_gives_the_roles_reasons():
    sch = Schema({t.name: t for t in [
        _t("customers", [("customer_id", "int"), ("name", "string")]),
        _t("addresses", [("address_id", "int"), ("customer_id", "int"), ("street", "string")]),
    ]}, schema="sales")
    p = plan(sch)
    assert p.relationships
    s = gold.spec(p, INFO)
    assert not s["views"], ("the rules found a fact table in customers + addresses, so this test has no plan without "
                            f"one to read: {s['views']}")
    nf = s["no_fact"]
    assert nf["words"].startswith("No table in this plan was found to be a fact table")
    assert any(w.startswith("customers: ") for w in nf["why"]) and nf["links"] >= 1


def test_the_draft_answer_and_the_pipeline_carry_the_reason():
    p = no_link_plan()
    s = gold.spec(p, INFO)
    out = server._gold_answer(p, INFO, s, "gold_sales", "create_gold_views")
    assert out["no_fact"] == s["no_fact"]
    assert "no fact table, so 3 entity view(s) instead" in out["summary"]
    assert len(out["views"]) == 3
    build = server._pipeline_build(p, INFO, "sales", "silver", "gold", None, False, "sales_pipeline", "", "")
    assert build["no_fact"]["entity_views"] == ["customers", "orders", "products"]
    shop = server._pipeline_build(plan(seed.schema("shop")), dict(INFO, schema="shop"), "shop", "silver", "gold", None, False, "p", "", "")
    assert "no_fact" not in shop


# ------------------------------------------------------------------ the suggestions ---------------------------------

def test_no_suggestion_says_why_from_the_plan():
    s = workload_api.suggest_products(no_link_plan())
    assert s["products"] == []
    assert s["why_none"] == ("No links between these tables were found, so there is no data product suggestion: 3 of 3 table(s) "
                             "have a key, with 0 link(s) between them. A suggestion is at least 2 tables with a key that link to "
                             "each other; accept or add a link on Decide, or check against the rows so the rows can propose links.")
    assert "why_none" not in workload_api.suggest_products(plan(seed.schema("shop")))


# ------------------------------------------------------------------ the review: a link the rows proposed ------------

def _snap(p):
    return {"tables": {t.name: {} for t in p.schema}}


def test_a_link_the_rows_proposed_becomes_a_question_with_its_counts():
    p = no_link_plan()
    conf = {"source": "orders", "source_cols": ["buyer"], "target": "customers", "target_cols": ["id"]}
    p.proposed = [
        {**conf, "rule": "R6", "kind": "column", "reason": "every value is in customers.id (120 of 120 rows)?", "confirmed": conf},
        {"source": "orders", "source_cols": ["amount"], "target": "products", "target_cols": ["id"], "rule": "R5", "kind": "code",
         "reason": "the rows did not support it", "confirmed": {}},                                    # not supported: not asked
        {"source": "orders", "source_cols": ["buyer"], "target": "products", "target_cols": ["id"], "rule": "R5", "kind": "role",
         "reason": "the rows fit 2 tables (customers, products); which one is for a person to say",
         "confirmed": {"source": "orders", "source_cols": ["buyer"], "target": "products", "target_cols": ["id"]}},
        {"source": "customers", "source_cols": ["id"], "target": "orders", "target_cols": ["id"], "rule": "R6", "kind": "own key",
         "reason": "both keys, named alike", "confirmed": {}},                                       # two keys alike: not asked
    ]
    qs = review.proposed_questions(p, _snap(p))
    assert len(qs) == 1
    q = qs[0]
    assert q["about"] == "orders.buyer"
    assert q["question"].startswith("Which table does orders.buyer refer to: customers or products? Proposed from the rows, not applied: "
                                    "customers (R6): every value is in customers.id (120 of 120 rows)")
    assert q["question"].count("?") == 1                                   # the editor reads the targets up to the one question mark
    assert q["question"].endswith("Add it with confirmed, or leave it unlinked.")
    assert q["proposed"][0] == conf
    assert review.proposed_questions(p, _snap(p), {"orders.buyer"}) == []  # a column already asked about is left alone


def test_an_accepted_link_gives_a_fact_table_and_a_fact_view():
    p = plan(no_link_schema(), None, [{"source": "orders", "source_cols": ["buyer"], "target": "customers", "target_cols": ["id"]}])
    s = gold.spec(p, INFO)
    assert [v["fact"] for v in s["views"]] == ["orders"] and "no_fact" not in s
