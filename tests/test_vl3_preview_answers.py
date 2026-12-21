"""Round VL3: preview answers (fabric_backend/preview_answers.py, create_semantic_model's preview=true).

What each proposed measure would return on the rows before anything is built, in strict mode: counts and sums only, at
most one grouping dimension with a top 5, no group of fewer than 3 rows, no column flagged as personal data. Each answer
carries its SQL, the relationship path with the plan's rules and a fan-out check. All rows are synthetic: the shop
(seed.py), the SAP demo (sap_demo.py, sap_demo36.py) and the doubled-total demo (seed.AMOUNT_DEMO, extended here)."""
from __future__ import annotations

import datetime
import json
import sqlite3

import pytest

from fabric_backend import budget, preview_answers as pa, sap_demo, sap_demo36, sap_flow, seed, semantic_model as sm, server
from fabric_backend.dialects import sqlite_sql
from fabric_backend.infer import plan
from test_amounts import demo_schema
from test_creating_tools import shop  # noqa: F401  (the mocked hosted source)


def _executor(con):
    def execute(sql):
        cur = con.execute(sqlite_sql(sql))
        names = [d[0] for d in cur.description]
        return [dict(zip(names, r)) for r in cur.fetchall()]
    execute.log = []
    return execute


def _shop_db():
    con = sqlite3.connect(":memory:", check_same_thread=False)
    con.execute("ATTACH DATABASE ':memory:' AS shop")
    for name, ddl in seed.SCHEMAS.items():
        con.execute(f"CREATE TABLE shop.[{name}] ({ddl})")
        data = [tuple(v.isoformat() if isinstance(v, (datetime.date, datetime.datetime)) else v for v in r) for r in seed.rows()[name]]
        con.executemany(f"INSERT INTO shop.[{name}] VALUES ({','.join('?' * len(data[0]))})", data)
    return con


@pytest.fixture(scope="module")
def shop_preview():
    p = plan(seed.schema("shop"))
    measures = sm.draft(p, {"schema": "shop"})["summary"]["measures"]
    return p, measures, pa.preview(p, measures, _executor(_shop_db()))


@pytest.fixture(scope="module")
def sap():
    s, ex = sap_demo36.rules_sqlite()
    p = plan(s)
    measures = sm.draft(p, {"schema": "sap"})["summary"]["measures"]
    return p, ex, measures


def _by(out: dict) -> dict[str, dict]:
    return {a["measure"]: a for a in out["answers"]}


# ------------------------------------------------------------------ shop ----------------------------------------------

def test_every_shop_measure_is_previewed_with_its_number(shop_preview):
    p, measures, out = shop_preview
    rows = seed.rows()
    by = _by(out)
    assert out["mode"] == "strict" and "not a forecast" in out["said"] and "not_previewed" not in out
    assert [a["measure"] for a in out["answers"]] == [m["name"] for m in measures]
    assert by["Rows in orders"]["answer"]["value"] == len(rows["orders"]) == 60
    assert by["Rows in order_items"]["answer"]["value"] == len(rows["order_items"])
    assert by["Total quantity"]["answer"]["value"] == sum(r[3] for r in rows["order_items"])
    price = {pr[0]: pr[3] for pr in seed.PRODUCTS}
    amount = by["Order amount"]
    assert amount["form"] == "quantity_price"
    assert amount["answer"]["value"] == round(sum(r[3] * price[r[2]] for r in rows["order_items"]), 2)
    assert amount["path"][0]["from"] == "order_items" and amount["path"][0]["to"] == "products" and amount["path"][0]["rule"] == "R1"


def test_a_shop_answer_is_grouped_by_one_dimension_with_the_rest_said(shop_preview):
    _, _, out = shop_preview
    a = _by(out)["Total quantity"]
    assert a["grouped_by"]["column"] == "categories.name"
    rows = seed.rows()
    cat = {pr[0]: pr[2] for pr in seed.PRODUCTS}
    names = dict(seed.CATEGORIES)
    want = {}
    for r in rows["order_items"]:
        want[names[cat[r[2]]]] = want.get(names[cat[r[2]]], 0) + r[3]
    assert {g["group"]: g["value"] for g in a["answer"]["top"]} == want
    values = [g["value"] for g in a["answer"]["top"]]
    assert values == sorted(values, reverse=True) and len(values) <= pa.TOP_N
    assert a["answer"]["rest"]["value"] == a["answer"]["value"] - sum(values)
    assert [s["rule"] for s in a["path"]] == ["R1", "R1"] and a["fan_out"]["verdict"] == "no fan-out"
    assert all(j["verdict"].startswith("no fan-out: many-to-one onto the key") for j in a["fan_out"]["joins"])


def test_the_sql_is_deterministic_and_exact(shop_preview):
    p, measures, out = shop_preview
    m = next(x for x in measures if x["name"] == "Order amount")
    one, two = pa.build(p, m), pa.build(p, dict(m))
    assert one["sql"] == two["sql"] and json.dumps(one["path"], default=str) == json.dumps(two["path"], default=str)
    assert one["sql"]["total"] == ("SELECT COUNT_BIG(*) AS row_count, SUM(b.[quantity] * j1.[list_price]) AS answer\n"
                                   "FROM [shop].[order_items] AS b\n"
                                   "LEFT JOIN [shop].[products] AS j1 ON j1.[product_id] = b.[product_id]")
    assert one["sql"]["by_group"] == ("SELECT TOP (5) j2.[name] AS group_label, COUNT_BIG(*) AS row_count, "
                                      "SUM(b.[quantity] * j1.[list_price]) AS answer\n"
                                      "FROM [shop].[order_items] AS b\n"
                                      "LEFT JOIN [shop].[products] AS j1 ON j1.[product_id] = b.[product_id]\n"
                                      "LEFT JOIN [shop].[categories] AS j2 ON j2.[id] = j1.[category_id]\n"
                                      "GROUP BY j2.[name]\nHAVING COUNT_BIG(*) >= 3\nORDER BY answer DESC, group_label ASC")
    again = pa.preview(p, measures, _executor(_shop_db()))
    assert json.dumps(again, sort_keys=True) == json.dumps(out, sort_keys=True)


def test_strict_mode_reads_only_counts_and_sums(shop_preview):
    _, _, out = shop_preview
    for a in out["answers"]:
        for sql in a["sql"].values():
            upper = sql.upper()
            assert "SELECT *" not in upper and "MIN(" not in upper and "MAX(" not in upper and "AVG(" not in upper
            assert "COUNT_BIG(*)" in upper
        if "by_group" in a["sql"]:
            assert f"HAVING COUNT_BIG(*) >= {pa.MIN_ROWS}" in a["sql"]["by_group"]


# ------------------------------------------------------------------ personal data -------------------------------------

def test_a_personal_data_column_is_excluded_and_no_personal_value_is_in_the_output(shop_preview):
    p, _, out = shop_preview
    excluded = {x["column"]: x for x in out["excluded_columns"]}
    assert excluded["customers.name"]["rule"] == "P1"                 # orders -> customers: a person's name, never grouped by
    assert excluded["customers.country"]["rule"] == "strict"          # nothing of a table of people is grouped by
    orders = _by(out)["Rows in orders"]
    assert "grouped_by" not in orders and "by_group" not in orders["sql"]
    for a in out["answers"]:
        assert not a.get("grouped_by", {}).get("column", "").startswith(("customers.", "addresses."))
    text = json.dumps(out, ensure_ascii=False)
    for _, name, _ in seed.CUSTOMERS:
        assert name not in text
    for city in {c for cs in seed.CITIES.values() for c in cs}:
        assert city not in text


def test_a_personal_data_column_is_never_summed(shop_preview):
    p, _, _ = shop_preview
    got = pa.build(p, {"table": "customers", "name": "Total name", "expression": "SUM('customers'[name])"})
    assert got["not_previewed"].startswith("strict mode: customers.name is flagged as personal data (P1")


# ------------------------------------------------------------------ fan-out -------------------------------------------

def _doubling():
    """seed.AMOUNT_DEMO with three orders of two or three lines each: order_amount is the header's, repeated per line."""
    con = sqlite3.connect(":memory:")
    con.execute("ATTACH DATABASE ':memory:' AS demo")
    for name, (ddl, _) in seed.AMOUNT_DEMO.items():
        con.execute(f"CREATE TABLE demo.[{name}] ({ddl})")
    con.executemany("INSERT INTO demo.[orders] VALUES (?, ?, ?)",
                    [(1, "2026-10-01", 1000.0), (2, "2026-10-02", 500.0), (3, "2026-10-03", 300.0), (4, "2026-10-04", 50.0)])
    con.executemany("INSERT INTO demo.[order_lines] VALUES (?, ?, ?)",
                    [(1, 1, 600.0), (1, 2, 400.0), (2, 1, 250.0), (2, 2, 250.0), (3, 1, 100.0), (3, 2, 100.0), (3, 3, 100.0)])
    return _executor(con)


def test_a_fan_out_measure_is_flagged_with_its_trap_written_out():
    p = plan(demo_schema())
    measures = sm.draft(p, {"schema": "demo"})["summary"]["measures"]
    out = pa.preview(p, measures, _doubling())
    by = _by(out)
    header = by["Total order_amount by order_lines"]
    assert header["form"] == "header_sum"
    assert header["answer"]["value"] == 1800                         # once per order that has lines (order 4 has none)
    assert header["path"][0]["from"] == "order_lines" and header["path"][0]["rule"] == "R1" and "TREATAS" in header["path"][0]["used_as"]
    trap = header["fan_out"]["trap"]
    assert header["fan_out"]["flagged"] == "trap"
    assert (trap["header_rows"], trap["joined_rows"], trap["factor"], trap["joined_sum"]) == (3, 7, 2.33, 3900)
    assert "counts once per line" in trap["said"] and trap["sql"].count("JOIN") == 1
    plain = by["Total order_amount"]
    assert plain["answer"]["value"] == 1850 and plain["fan_out"]["flagged"] == "trap"
    assert plain["fan_out"]["trap"]["header_rows"] == 4
    line = by["Total line_amount"]
    assert "flagged" not in line["fan_out"] and line["answer"]["value"] == 1800


def test_a_join_onto_a_key_the_rows_showed_not_unique_fans_out_and_is_not_run(shop_preview):
    p, measures, _ = shop_preview
    validation = {"keys": [{"table": "products", "columns": ["product_id"], "verdict": "not unique", "rows": 9, "distinct": 8}]}
    ran = []
    ex = _executor(_shop_db())

    def execute(sql):
        ran.append(sql)
        return ex(sql)
    out = pa.preview(p, [m for m in measures if m["name"] == "Order amount"], execute, validation=validation)
    [a] = out["answers"]
    assert a["fan_out"]["verdict"] == "fans out" and a["answer"] is None and "not run" in a["said"]
    assert "not unique on the rows (9 rows, 8 distinct" in a["fan_out"]["joins"][0]["verdict"]
    assert ran == [] and out["queries"] == 0


# ------------------------------------------------------------------ SAP -----------------------------------------------

def test_sap_demo_measures_and_the_six_counting_measures_of_sr3(sap):
    p, ex, measures = sap
    out = pa.preview(p, measures, ex)
    by = _by(out)
    six = ["Order items", "Order items delivered", "Open order items", "Delivered, not invoiced", "Invoiced, not posted",
           "Order items with a credit"]
    assert [a["measure"] for a in out["answers"]][:6] == six
    f1 = next(x for x in sap_flow.check(p, ex)["staircase"] if x["rule"] == "F1")
    assert by["Order items"]["answer"]["value"] == f1["rows"]
    assert by["Order items delivered"]["answer"]["value"] == f1["with_next"]
    assert by["Open order items"]["answer"]["value"] == f1["without"]
    for name in six:
        a = by[name]
        assert a["form"] in ("count", "count_where") and a["path"][0]["view"] == sap_flow.VIEW
        assert a["path"][0]["rule"].startswith("SAP flow") and "not built yet" in a["path"][0]["used_as"]
    netwr = by["Total NETWR"]
    assert netwr["grouped_by"]["column"].endswith(".WAERK") and "total" not in netwr["sql"]
    assert all(g["rows"] >= pa.MIN_ROWS for g in netwr["answer"]["top"])
    assert len(out["answers"]) == pa.MAX_MEASURES
    assert all("limit of 12 measures" in x["why"] for x in out["not_previewed"])


def test_sap_header_level_measures_follow_the_sap_pack_path(sap):
    p, ex, measures = sap
    wanted = [m for m in measures if m["name"] == "Total NETWR by sap_vbap"]
    out = pa.preview(p, wanted, ex, with_sap_flow=False)
    [a] = out["answers"]
    assert a["form"] == "header_sum" and a["path"][0]["rule"] == "SAP pack" and a["path"][0]["from"] == "sap_vbap"
    assert a["fan_out"]["flagged"] == "trap" and a["fan_out"]["trap"]["factor"] > 1
    assert "joined_sum" not in a["fan_out"]["trap"]                    # several currencies: no sum across them
    assert "EXISTS (SELECT 1 FROM [sap].[sap_vbap] AS l WHERE l.[MANDT] = b.[MANDT] AND l.[VBELN] = b.[VBELN])" in a["sql"]["by_group"]


def test_the_small_sap_demo_previews_every_measure_it_reads():
    s, ex = sap_demo.sqlite()
    p = plan(s)
    measures = sm.draft(p, {"schema": "sap"})["summary"]["measures"]
    out = pa.preview(p, measures, ex, max_measures=50)
    assert [x for x in out.get("not_previewed", [])] == []
    assert len(out["answers"]) == len(measures) + len(pa.sap_flow_measures(p)[0])


# ------------------------------------------------------------------ the rest ------------------------------------------

def test_a_measure_of_another_form_is_not_previewed_and_not_guessed(shop_preview):
    p, _, _ = shop_preview
    got = pa.build(p, {"table": "orders", "name": "Average", "expression": "AVERAGE('orders'[order_id])"})
    assert "not one of the forms the preview reads" in got["not_previewed"]
    got = pa.build(p, {"table": "fact_sales", "name": "Rows", "expression": "COUNTROWS('fact_sales')"})
    assert "not a table of the plan" in got["not_previewed"]


def test_no_row_values_mode_leaves_out_the_group_labels(shop_preview, monkeypatch):
    p, measures, _ = shop_preview
    monkeypatch.setenv("KRUSGRAPH_NO_ROW_VALUES", "1")
    out = pa.preview(p, [m for m in measures if m["name"] == "Total quantity"], _executor(_shop_db()))
    [a] = out["answers"]
    assert [g["group"] for g in a["answer"]["top"]] == ["group 1", "group 2", "group 3"] and "Bikes" not in json.dumps(out)


def test_the_time_budget_is_respected(shop_preview):
    p, measures, _ = shop_preview
    t = [0.0]
    with budget.call(seconds=1, clock=lambda: t[0]):
        t[0] = 5.0
        out = pa.preview(p, measures, _executor(_shop_db()))
    assert out["answers"] == [] and all(x["why"] == budget.NOT_CHECKED for x in out["not_previewed"])


@pytest.mark.fabric_unreachable("find_item_by_name", "workspace_items")   # NET1
def test_create_semantic_model_dry_run_answers_preview_answers(shop, monkeypatch):
    ex = _executor(_shop_db())

    def execute(sql):
        try:
            return ex(sql)
        except sqlite3.Error:
            return []
    monkeypatch.setattr(server, "_execute_factory", lambda item, tok: execute)
    out = json.loads(server.create_semantic_model(*shop, name="shop_model", schema="shop", preview=True))
    assert out["dry_run"] is True
    pv = out["preview_answers"]
    assert pv["mode"] == "strict" and {a["measure"] for a in pv["answers"]} >= {"Rows in orders", "Order amount"}
    assert next(a for a in pv["answers"] if a["measure"] == "Rows in orders")["answer"]["value"] == 60
    plain = json.loads(server.create_semantic_model(*shop, name="shop_model", schema="shop"))
    assert "preview_answers" not in plain
