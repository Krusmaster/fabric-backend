"""AG1 (11 December 2026): validate_plan's `query`, an agent's SQL checked against the checked plan (query_check.py).

The queries are written for these tests over the synthetic shop (fabric_backend.seed, the demo's counts) and the
synthetic SAP demo (fabric_backend.sap_demo in SQLite, counted with evidence.validate). Nothing is read from Fabric."""
import json

import pytest

from fabric_backend import demo, evidence, query_check, sap_demo, seed
from fabric_backend.infer import plan


@pytest.fixture(scope="module")
def shop():
    return plan(seed.schema("shop"), keys=demo.DEMO_KEYS), demo.demo_validation()


@pytest.fixture(scope="module")
def sap():
    s, execute = sap_demo.sqlite()
    p = plan(s)
    return p, evidence.validate(p, execute), execute


def _one_join(out: dict) -> dict:
    assert out["status"] == "read", out
    assert len(out["joins"]) == 1, out["joins"]
    return out["joins"][0]


# ------------------------------------------------------------------ the shop ------------------------------------------

def test_shop_a_join_on_the_relationship_matches_with_its_rule_and_counts(shop):
    p, counts = shop
    out = query_check.check(p, """SELECT c.name, COUNT(*) AS orders
FROM shop.orders o JOIN shop.customers c ON c.customer_id = o.customer_id
GROUP BY c.name ORDER BY orders DESC""", counts)
    j = _one_join(out)
    assert j["status"] == "matches"
    assert j["relationship"] == "orders.customer_id → customers.customer_id" and j["rule"] == "R1"
    assert j["counts"] == {"rows_with_value": 60, "orphans": 0, "verdict": "holds for all 60 rows with a value"}
    assert j["target_key"] == "customers: unique in all 10 rows"
    assert out["fan_out"] == [] and out["unknown_tables"] == [] and out["unknown_columns"] == []
    assert out["summary"].startswith("1 join(s): 1 matching a relationship of the plan")


def test_shop_a_join_on_other_columns_is_not_covered_and_names_the_plans_relationship(shop):
    p, counts = shop
    j = _one_join(query_check.check(p, "SELECT o.order_id FROM shop.orders o JOIN shop.customers c ON c.customer_id = o.order_id",
                                    counts))
    assert j["status"] == "not_covered"
    assert "no relationship on these columns" in j["why"]
    assert j["plan_relationships"][0]["relationship"] == "orders.customer_id → customers.customer_id"
    assert j["plan_relationships"][0]["orphans"] == 0


def test_shop_a_sum_of_a_header_amount_over_its_lines_is_a_fan_out_warning(shop):
    p, counts = shop
    out = query_check.check(p, """SELECT p.name, SUM(p.list_price) AS revenue
FROM shop.order_items oi JOIN shop.products p ON p.product_id = oi.product_id
GROUP BY p.name""", counts)
    assert _one_join(out)["status"] == "matches"
    [w] = out["fan_out"]
    assert w["aggregate"] == "SUM(p.list_price)" and w["amount"] == "products.list_price"
    assert w["line_table"] == "order_items" and w["rule"] == "R1"
    assert "too large" in w["warning"]
    assert w["rows_per_header"]["max_lines"] == 27


def test_shop_avg_over_the_lines_is_flagged_and_the_header_alone_is_not(shop):
    p, counts = shop
    avg = query_check.check(p, "SELECT AVG(p.list_price) FROM shop.order_items oi JOIN shop.products p ON p.product_id = oi.product_id", counts)
    assert "weights" in avg["fan_out"][0]["warning"]
    alone = query_check.check(p, "SELECT category_id, SUM(list_price) FROM shop.products GROUP BY category_id", counts)
    assert alone["fan_out"] == [] and alone["joins"] == []


def test_shop_unknown_table_and_column(shop):
    p, counts = shop
    out = query_check.check(p, """SELECT r.refund_id, c.colour
FROM shop.refunds r JOIN shop.customers c ON c.customer_id = r.customer_id""", counts)
    assert [t["table"] for t in out["unknown_tables"]] == ["shop.refunds"]
    assert [c["column"] for c in out["unknown_columns"]] == ["c.colour"]
    assert out["joins"][0]["status"] == "not_covered" and "not a table of the plan" in out["joins"][0]["why"]


def test_shop_a_table_in_another_schema_is_not_the_plans(shop):
    p, counts = shop
    out = query_check.check(p, "SELECT * FROM staging.orders", counts)
    assert "another schema" in out["unknown_tables"][0]["why"]


def test_shop_a_cross_join_is_listed(shop):
    p, counts = shop
    out = query_check.check(p, "SELECT o.order_id, c.name FROM shop.orders o CROSS JOIN shop.customers c", counts)
    assert out["joins"][0]["status"] == "not_covered" and "every row meets every row" in out["joins"][0]["why"]


@pytest.mark.parametrize("sql,reason", [
    ("WITH RECURSIVE t AS (SELECT order_id FROM shop.orders) SELECT * FROM t", "recursive CTE"),   # AG2: CTEs are read
    ("SELECT o.order_id FROM shop.orders o JOIN shop.customers c USING (customer_id)", "USING"),
    ("DELETE FROM shop.orders", "not a SELECT"),
    ("SELECT 1; SELECT 2", "more than one statement"),
    ("SELECT o.order_id FROM shop.orders o WHERE o.order_date > 'unterminated", "inside a string"),
    ("", "empty"),
])
def test_shop_sql_it_cannot_read_is_could_not_read(shop, sql, reason):
    p, counts = shop
    out = query_check.check(p, sql, counts)
    assert out["status"] == "could_not_read" and reason in out["reason"]
    assert "Nothing was judged" in out["summary"] and "joins" not in out


def test_spark_sql_quoting_and_limit_are_read(shop):
    p, counts = shop
    out = query_check.check(p, """SELECT `c`.`country`, COUNT(*) AS n
FROM `shop`.`orders` o JOIN `shop`.`customers` c ON c.customer_id = o.customer_id
GROUP BY c.country ORDER BY n DESC LIMIT 10""", counts)
    assert _one_join(out)["status"] == "matches" and out["unknown_columns"] == []


def test_without_counts_the_join_carries_its_rule_only(shop):
    p, _ = shop
    j = _one_join(query_check.check(p, "SELECT 1 FROM shop.orders o JOIN shop.customers c ON c.customer_id = o.customer_id"))
    assert j["rule"] == "R1" and j["counts"]["counted"] is False


def test_select_aliases_and_date_parts_are_not_unknown_columns(shop):
    p, counts = shop
    out = query_check.check(p, """SELECT DATEPART(year, o.order_date) AS y, COUNT(*) total
FROM shop.orders o GROUP BY DATEPART(year, o.order_date) ORDER BY total""", counts)
    assert out["unknown_columns"] == []


# ------------------------------------------------------------------ the SAP demo --------------------------------------


def test_sap_a_wrong_join_is_not_covered(sap):
    p, counts, _ = sap
    j = _one_join(query_check.check(p, """SELECT r.VBELN FROM sap.sap_vbrp r
JOIN sap.sap_vbak k ON k.MANDT = r.MANDT AND k.VBELN = r.VGBEL""", counts))
    assert j["status"] == "not_covered" and "no relationship between sap_vbrp and sap_vbak" in j["why"]


def test_sap_unknown_table_and_unreadable_sql(sap):
    p, counts, _ = sap
    out = query_check.check(p, "SELECT b.BELNR FROM sap.sap_bseg b", counts)
    assert out["unknown_tables"][0]["table"] == "sap.sap_bseg"
    bad = query_check.check(p, "SELECT k.VBELN FROM sap.sap_vbak k CROSS APPLY (SELECT 1 AS x) y", counts)
    assert bad["status"] == "could_not_read" and "APPLY" in bad["reason"]


def test_the_tables_counted_are_the_ones_the_query_names(sap):
    p, _, _ = sap
    assert query_check.tables_named(p, "SELECT 1 FROM sap.sap_vbak k JOIN [sap].[sap_vbap] p ON p.VBELN = k.VBELN") == \
        ["sap_vbak", "sap_vbap"]


# ------------------------------------------------------------------ validate_plan's query ---------------------------

SAP_JOIN = "SELECT SUM(k.NETWR) FROM sap.sap_vbak k JOIN sap.sap_vbap p ON p.MANDT = k.MANDT AND p.VBELN = k.VBELN"


def test_a_column_named_like_a_spark_clause_is_still_read(shop):
    p, counts = shop
    out = query_check.check(p, "SELECT o.sort FROM shop.orders o", counts)
    assert out["status"] == "read" and out["unknown_columns"][0]["column"] == "o.sort"
    bad = query_check.check(p, "SELECT o.order_id FROM shop.orders o SORT BY o.order_id", counts)
    assert bad["status"] == "could_not_read" and "SORT BY" in bad["reason"]
