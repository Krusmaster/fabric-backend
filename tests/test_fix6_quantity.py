"""Round FIX6 (29 December 2026): requirements_draft reads "quantity per product" as the sum of the quantity column, keeps
"number of orders" as a count, and asks when several columns fit or none does. Every table and row is invented."""
import sqlite3

import pytest

from fabric_backend import demo, requirements_draft, seed
from fabric_backend.infer import plan
from fabric_backend.schema import Schema


def _plan(text: str):
    rows = []
    for part in text.split(";"):
        table, cols = part.strip().rstrip(")").split("(")
        for i, c in enumerate(cols.split(), 1):
            name, _, kind = c.partition(":")
            rows.append(("dbo", table, name, kind or "int", i))
    return plan(Schema.from_information_schema(rows, schema="dbo"))


@pytest.fixture(scope="module")
def shop():
    return plan(seed.schema("shop"), keys=demo.DEMO_KEYS)


SWEDISH = "artiklar(artikel_id namn:varchar); order(order_id orderdatum:date kund_id); kunder(kund_id namn:varchar); " \
          "orderrader(orderrad_id order_id artikel_id antal belopp:decimal)"
TWO = "products(product_id name:varchar); orders(order_id order_date:date); order_lines(order_line_id order_id product_id quantity); " \
      "shipments(shipment_id order_id); shipment_lines(shipment_line_id shipment_id product_id quantity); stock(stock_id bin:varchar quantity)"
NONE = "products(product_id name:varchar); orders(order_id order_date:date); order_lines(order_line_id order_id product_id amount:decimal)"


def _one(p, text):
    return requirements_draft.draft(p, [text], None, "dbo")["requirements"][0]


@pytest.mark.parametrize("text, rule, understood", [
    ("Quantity per product", "RQ-G2", "sum of order_items.quantity by products"),
    ("quantity per month", "RQ-G2", "sum of order_items.quantity per month"),
    ("Per product: quantity", "RQ-G2", "sum of order_items.quantity by products"),
    ("Quantity per product and month", "RQ-G2", "sum of order_items.quantity by products per month"),
    ("Units sold per product", "RQ-G2", "sum of order_items.quantity by products"),
    ("Number of pieces per product", "RQ-G2", "sum of order_items.quantity by products"),
    ("Volume per category", "RQ-G2", "sum of order_items.quantity by categories"),
    ("Kvantitet per produkt", "RQ-G2", "sum of order_items.quantity by products"),
    ("Antal sålda per produkt", "RQ-G2", "sum of order_items.quantity by products"),
    ("Antal per produkt", "RQ-G2", "sum of order_items.quantity by products"),
    ("Total quantity per product", "RQ-G2", "sum of order_items.quantity by products"),
    ("Average quantity per product", "RQ-G3", "average of order_items.quantity by products"),
    ("Number of orders per customer", "RQ-G1", "number of orders by customers"),
    ("Number of order lines per product", "RQ-G1", "number of order_items by products"),
    ("Number of order_items with quantity per product", "RQ-G1", "number of order_items by products"),
    ("Antal order per kund", "RQ-G1", "number of orders by customers"),
])
def test_what_each_line_is_read_as(shop, text, rule, understood):
    r = _one(shop, text)
    assert (r["state"], r["rule"], r["understood"]) == ("answerable", rule, understood) and not r["not_read"]


def test_the_query_gives_the_sum_and_the_same_as_the_line_that_says_total(shop):
    a, b = _one(shop, "Quantity per product")["query"], _one(shop, "Total quantity per product")["query"]
    assert a.split("\n", 2)[2] == b.split("\n", 2)[2]
    con = sqlite3.connect(":memory:")
    con.execute("ATTACH ':memory:' AS shop")
    con.execute("CREATE TABLE shop.products (product_id INT, name TEXT, category_id INT, list_price REAL)")
    con.execute("CREATE TABLE shop.order_items (order_item_id INT, order_id INT, product_id INT, quantity INT)")
    con.executemany("INSERT INTO shop.products VALUES (?, ?, 1, 1.0)", [(1, "a"), (2, "b")])
    con.executemany("INSERT INTO shop.order_items VALUES (?, 1, ?, ?)", [(1, 1, 5), (2, 1, 7), (3, 2, 4)])
    got = con.execute(a).fetchall()
    assert sorted(r[-1] for r in got) == [4, 12]                 # 2 and 1 are the numbers of order lines


@pytest.mark.parametrize("text", ["Antal per artikel", "Antal sålda per artikel", "Quantity per product", "Total quantity per artikel"])
def test_a_column_called_antal_is_summed_and_not_read_as_a_count(text):
    r = _one(_plan(SWEDISH), text)
    assert (r["state"], r["understood"]) == ("answerable", "sum of orderrader.antal by artiklar") and "SUM(" in r["query"]


@pytest.mark.parametrize("text, understood", [("Antal order per kund", "number of order by kunder"),
                                              ("Antal orderrader per artikel", "number of orderrader by artiklar")])
def test_antal_with_something_to_count_stays_a_count(text, understood):
    r = _one(_plan(SWEDISH), text)
    assert (r["rule"], r["understood"]) == ("RQ-G1", understood)


def test_several_columns_get_a_question_and_its_own_example_answers_it():
    p = _plan(TWO)
    r = _one(p, "Quantity per product")
    assert r["state"] == "unclear" and "query" not in r
    assert "order_lines.quantity, shipment_lines.quantity?" in r["question"] and "stock.quantity" not in r["question"]
    example = r["question"].split("for example: ")[1].rstrip(".")
    assert _one(p, example)["understood"] == "sum of order_lines.quantity by products"
    assert _one(p, "Total shipment_lines quantity per product")["understood"] == "sum of shipment_lines.quantity by products"
    assert _one(p, "Order quantity per product")["understood"] == "sum of order_lines.quantity by products"
    assert _one(p, "Total quantity per product")["state"] == "unclear"             # the first of them was taken before


def test_a_column_named_in_full_is_the_one_that_is_summed():
    p = _plan("products(product_id name:varchar); order_lines(order_line_id product_id order_qty delivered_qty)")
    assert _one(p, "Delivered qty per product")["understood"] == "sum of order_lines.delivered_qty by products"
    assert _one(p, "order_qty per product")["understood"] == "sum of order_lines.order_qty by products"
    assert "order_lines.order_qty, order_lines.delivered_qty?" in _one(p, "Quantity per product")["question"]


def test_no_quantity_column_gets_a_question():
    r = _one(_plan(NONE), "Quantity per product")
    assert r["state"] == "unclear" and "no numeric column of this plan is named as a quantity" in r["question"] and "query" not in r


def test_a_line_that_groups_by_the_quantity_or_asks_for_two_measures_gets_a_question(shop):
    assert "not what it is per" in _one(shop, "Products by quantity")["question"]
    r = _one(shop, "Number of orders and quantity per product")       # the quantity was left out before, with no word about it
    assert r["state"] == "unclear" and "order count and quantity. Write one measure per line" in r["question"]
