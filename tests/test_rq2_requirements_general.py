"""RQ2 (11 December 2026): requirements_draft's general rules, on any validated plan, and the words no rule reads.

Written 11 December 2026 by round RQ2. On the synthetic shop (fabric_backend/seed.py, seven tables, in SQLite) a count,
a sum and a count per month each get a state and T-SQL, and each query is run and compared with the same numbers
counted in Python from seed.rows(). Words no rule reads ("vs budget", "last year", "why", "forecast" ...) are named on a
line "not read: ..." on the shop and on the SAP demo alike, and such a line gets no query. The SAP answers stay as
they were: the golden tests/golden/rq1_sap_demo.json is compared byte for byte by test_rq1_requirements_draft.py, and
here once more. No AI: fixed word lists and answer_query_draft's rules decide.
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import pytest

from fabric_backend import evidence, requirements_draft as rq, sap_demo, seed
from fabric_backend.infer import plan
from fabric_backend.platforms.local import _sqlite_execute
from test_answer_query import run_tsql, sqlite_with_seed

SHOP_LIST = """Requirements for the shop (synthetic):
- Number of orders per customer
- Total quantity per product
- Number of orders per month
"""
UNREAD = [
    ("Number of orders per customer vs budget", "vs budget"),
    ("Total quantity per product compared to last year", "last year"),
    ("Why did the number of orders per month drop", "why"),
    ("Forecast the number of orders per month", "forecast"),
    ("Antal order per kund mot budget", "mot budget"),
    ("Varför minskar antal order per månad", "varför"),
    ("Share of orders per customer", "share"),
    ("Number of orders per customer this year", "this year"),
]


@pytest.fixture(scope="module")
def shop():
    con = sqlite_with_seed()
    p = plan(seed.schema("shop"))
    return p, con, evidence.validate(p, _sqlite_execute(con), max_items=200)


@pytest.fixture(scope="module")
def answer(shop):
    p, _, v = shop
    return rq.draft(p, SHOP_LIST, v, "shop")


@pytest.fixture(scope="module")
def sap():
    s, execute = sap_demo.sqlite()
    p = plan(s)
    return p, evidence.validate(p, execute, max_items=200)


def _one(shop, text: str, validation=True) -> dict:
    p, _, v = shop
    [r] = rq.draft(p, text, v if validation else None, "shop")["requirements"]
    return r


# ------------------------------------------------------------------ count, sum and per month on the shop --------------

def test_three_shop_sentences_get_a_state_and_t_sql(answer):
    got = [(x["id"], x["state"], x["rule"]) for x in answer["requirements"]]
    assert got == [("R1", "answerable", "RQ-G1"), ("R2", "answerable", "RQ-G2"), ("R3", "answerable", "RQ-G1")]
    for x in answer["requirements"]:
        assert x["query"].startswith(f"-- {x['id']}: {x['text']}\n") and "RQ2-1 (11 December 2026)" in x["query"]
        assert x["checked"] is True and x["not_read"] == [] and x["traps"] == []
        assert {j["state"] for j in x["joins"]} <= {"checked"}
    assert answer["counts"] == {"answerable": 3, "trap": 0, "missing": 0, "unclear": 0}
    assert answer["general_rule_version"] == rq.GENERAL_RULE_VERSION and answer["rule_version"] == rq.RULE_VERSION


def test_the_count_per_customer_runs_and_matches_python(shop, answer):
    _, con, _ = shop
    r = answer["requirements"][0]
    assert "COUNT_BIG(*)" in r["query"] and "JOIN [shop].[customers]" in r["query"]
    assert "[name]" not in r["query"]                                       # personal data: the key stands in
    want = Counter(o[1] for o in seed.rows()["orders"])
    assert dict(run_tsql(con, r["query"])) == dict(want)


def test_the_sum_per_product_runs_and_matches_python(shop, answer):
    _, con, _ = shop
    r = answer["requirements"][1]
    assert "SUM(t0.[quantity])" in r["query"] and r["columns"] == ["order_items.quantity"]
    want = defaultdict(float)
    for _, _, product, qty in seed.rows()["order_items"]:
        want[product] += qty
    assert {row[0]: row[2] for row in run_tsql(con, r["query"])} == dict(want)


def test_the_count_per_month_groups_by_the_order_date(shop, answer):
    _, con, _ = shop
    r = answer["requirements"][2]
    assert r["understood"] == "number of orders per month" and r["columns"] == ["orders.order_date (per month)"]
    assert "AS [month]" in r["query"] and "GROUP BY SUBSTRING(" in r["query"]
    assert any(n.startswith("per month: orders.order_date") for n in r["notes"])
    want = Counter(o[2].strftime("%Y%m") for o in seed.rows()["orders"])
    assert dict(run_tsql(con, r["query"])) == dict(want)


def test_a_sum_per_month_reaches_the_date_on_the_header(shop):
    _, con, _ = shop
    r = _one(shop, "Total quantity per month")
    assert r["state"] == "answerable" and "JOIN [shop].[orders]" in r["query"]
    want = defaultdict(float)
    dates = {o[0]: o[2].strftime("%Y%m") for o in seed.rows()["orders"]}
    for order, _, _, qty in seed.rows()["order_items"]:
        want[dates[order]] += qty
    assert dict(run_tsql(con, r["query"])) == dict(want)


def test_an_order_value_without_an_amount_is_a_trap_that_says_so(shop):
    r = _one(shop, "Order value per customer")
    assert r["state"] == "trap" and r["catalog"]["product"] == "sales_order"
    assert r["traps"][0].startswith("no value column") and "quantity] * " in r["query"]


def test_revenue_needs_an_invoice_and_late_deliveries_their_own_rule(shop):
    r = _one(shop, "Revenue per month")
    assert r["state"] == "missing" and r["rule"] == "RQ-G0" and r["missing"][0]["field"].startswith("Customer invoice")
    late = _one(shop, "Late deliveries per customer")
    assert late["state"] == "missing" and late["rule"] == "RQ-X0"
    assert late["not_read"][-1].startswith("not read: late delivery")


def test_a_week_asks_which_period(shop):
    r = _one(shop, "Number of orders per week")
    assert r["state"] == "unclear" and r["rule"] == "RQ-G5" and "day, month or year" in r["question"]


def test_without_counts_nothing_is_called_checked(shop):
    r = _one(shop, "Number of orders per customer", validation=False)
    assert r["state"] == "answerable" and r["checked"] is False
    assert any(n.startswith("Not counted yet") for n in r["notes"])


def test_the_feeds_carry_the_ids_to_the_data_agent(answer):
    f = answer["feeds"]
    assert [x["requirement"] for x in f["create_data_agent"]["example_queries"]] == ["R1", "R2", "R3"]
    assert f["gold_views_draft"]["tables"] == ["customers", "order_items", "orders", "products"]
    assert [q["query"].split(":")[0] for q in rq.example_queries(answer)] == ["-- R1", "-- R2", "-- R3"]


def test_the_answer_is_the_same_byte_for_byte(shop):
    p, _, v = shop
    assert json.dumps(rq.draft(p, SHOP_LIST, v, "shop")) == json.dumps(rq.draft(p, SHOP_LIST, v, "shop"))


def test_no_row_value_leaks(answer):
    values = set()
    for name, rows in seed.rows().items():
        for row in rows:
            values |= {v for v in row if isinstance(v, str) and len(v) >= 4}
    assert values
    text = json.dumps([answer, rq.card(answer)], ensure_ascii=False, default=str)
    assert [v for v in values if re.search(r"(?<!\w)" + re.escape(v) + r"(?!\w)", text)] == []


# ------------------------------------------------------------------ words no rule reads are always named --------------

@pytest.mark.parametrize("text,word", UNREAD)
def test_an_unread_word_is_named_on_the_shop(shop, text, word):
    r = _one(shop, text)
    assert r["state"] == "unclear" and "query" not in r, r
    assert any(x.startswith(f"not read: {word} (") for x in r["not_read"]), r["not_read"]
    assert word in r["question"]


@pytest.mark.parametrize("text,word", [("Revenue per customer vs budget", "vs budget"),
                                       ("Revenue per customer and month compared to last year", "last year"),
                                       ("Why is revenue per customer down", "why"),
                                       ("Forecast of revenue per month", "forecast")])
def test_an_unread_word_is_named_on_the_sap_demo_too(sap, text, word):
    p, v = sap
    [r] = rq.draft(p, text, v, "sap")["requirements"]
    assert r["state"] == "unclear" and r["rule"] == "RQ-U8" and "query" not in r
    assert any(x.startswith(f"not read: {word} (") for x in r["not_read"])


def test_a_word_no_table_or_column_reads_is_named(shop):
    r = _one(shop, "Number of orders per customer in Sweden")
    assert r["state"] == "unclear" and r["not_read"] == ["not read: sweden (no rule, table or column of this plan reads it)"]


def test_an_earlier_period_is_not_read_as_a_grain(shop):
    r = _one(shop, "Total quantity per product last year")
    assert r["understood"] == "quantity by material" and r["not_read"][0].startswith("not read: last year")


def test_the_card_names_what_was_not_read(shop):
    p, _, v = shop
    a = rq.draft(p, "Number of orders per customer vs budget", v, "shop")
    assert "Not read: vs budget (no rule reads a budget" in " ".join(rq.card(a)["notes"][0]["items"])
    assert a["feeds"]["create_data_agent"]["example_queries"] == []


def test_unread_is_a_fixed_list():
    assert rq.unread("Revenue per month") == ("revenue per month", [])
    assert rq.unread("Andel order i %")[1][0].startswith("not read: andel")


# ------------------------------------------------------------------ SAP stays as it was --------------------------------

def test_the_sap_demo_answer_is_unchanged(sap):
    from test_rq1_requirements_draft import DEMO_LIST
    p, v = sap
    out = rq.draft(p, DEMO_LIST, v, "sap")
    text = json.dumps(out, indent=1, sort_keys=True, ensure_ascii=False, default=str) + "\n"
    assert text == (Path(__file__).parent / "golden" / "rq1_sap_demo.json").read_text(encoding="utf-8")
    assert all("not_read" not in x for x in out["requirements"]) and "general_rule_version" not in out
