"""Round LINK1 (22 December 2026): links whose column is named after the table without a `_id` suffix, a key named
after the last word of the table's name, and /check never saying "Enough to start" while links are missing.

An independent audit found that /check missed `invoices.Customer -> customers.CustomerNo` (and the orphan planted in
it) and still said "Enough to start". The schemas here are synthetic, with invented names.
"""
from __future__ import annotations

from fabric_backend import browser_check as bc, graphs
from fabric_backend.demo_app import verdict
from fabric_backend.infer import RULES, plan
from fabric_backend.platforms.local import pasted_source
from fabric_backend.schema import Schema


def schema(tables: dict[str, list[tuple[str, str]]]) -> Schema:
    rows = [("dbo", t, c, ty, i) for t, cols in tables.items() for i, (c, ty) in enumerate(cols, 1)]
    return Schema.from_information_schema(rows, schema="dbo")


def links(p) -> set[tuple]:
    return {(r.source, tuple(r.source_cols), r.target, tuple(r.target_cols), r.rule) for r in p.relationships}


INVOICES = {"customers": [("CustomerNo", "varchar"), ("Name", "varchar")],
            "invoices": [("InvoiceNo", "varchar"), ("Customer", "varchar"), ("Amount", "decimal")]}


# ------------------------------------------------------------------ R4, the table's name alone ---------------------

def test_a_column_named_after_the_table_points_at_its_key():
    p = plan(schema(INVOICES))
    assert p.keys["customers"] == (["CustomerNo"], "K2")
    assert links(p) == {("invoices", ("Customer",), "customers", ("CustomerNo",), "R4")}
    note = p.relationships[0].note
    assert "named after customers without a key suffix" in note and "the same kind of type" in note and "validate_plan" in note


def test_singular_plural_and_case_do_not_matter():
    p = plan(schema({"Customer": [("CustomerID", "int"), ("Name", "nvarchar")],
                     "Orders": [("OrderID", "int"), ("CUSTOMERS", "int")]}))
    assert links(p) == {("Orders", ("CUSTOMERS",), "Customer", ("CustomerID",), "R4")}


def test_the_table_name_with_number_points_at_a_key_of_another_suffix():
    p = plan(schema({"customers": [("CustomerCode", "varchar")],
                     "invoices": [("InvoiceNo", "varchar"), ("CustomerNumber", "varchar")]}))
    assert links(p) == {("invoices", ("CustomerNumber",), "customers", ("CustomerCode",), "R4")}


def test_number_is_a_key_name_only_when_no_other_key_name_fits():
    assert plan(schema({"customers": [("CustomerNumber", "varchar"), ("Name", "varchar")]})).keys["customers"] == (["CustomerNumber"], "K2")
    assert plan(schema({"customers": [("id", "int"), ("CustomerNumber", "varchar")]})).keys["customers"] == (["id"], "K2")
    assert plan(schema({"customers": [("CustomerNumber", "varchar"), ("CustomerID", "int")]})).keys["customers"] == (["CustomerID"], "K2")


def test_another_type_is_not_linked():
    # Region holds the region's name (text); the Region table is keyed by a number: not a reference
    p = plan(schema({"Region": [("RegionID", "int"), ("RegionDescription", "nchar")],
                     "Customers": [("CustomerID", "nchar"), ("Region", "nvarchar")]}))
    assert links(p) == set() and p.ambiguous == [] and p.proposed == []
    # a date or an alias type is never compared as equal, not even with itself
    p = plan(schema({"customers": [("CustomerNo", "OrderNumber")], "invoices": [("InvoiceNo", "int"), ("Customer", "OrderNumber")]}))
    assert links(p) == set()


def test_types_that_are_not_known_are_not_compared_and_the_note_says_so():
    src = pasted_source("customers.CustomerNo\ncustomers.Name\ninvoices.InvoiceNo\ninvoices.Customer")
    p = plan(src.schema)
    assert links(p) == {("invoices", ("Customer",), "customers", ("CustomerNo",), "R4")}
    assert "the types are not known, so not compared" in p.relationships[0].note


def test_two_tables_named_so_is_ambiguous_and_nothing_is_picked():
    p = plan(schema({"customers": [("CustomerNo", "varchar")], "dim_customer": [("CustomerKey", "varchar")],
                     "invoices": [("InvoiceNo", "varchar"), ("Customer", "varchar")]}))
    assert links(p) == set()
    assert p.ambiguous == [{"table": "invoices", "column": "Customer", "candidates": ["customers", "dim_customer"], "rule": "R4"}]


def test_a_key_not_named_after_the_table_is_not_a_target_but_the_column_is_reported_as_open():
    p = plan(schema({"customers": [("id", "int"), ("name", "varchar")], "invoices": [("id", "int"), ("customer", "int")]}))
    assert links(p) == set()
    assert graphs.unlinked_references(p) == [{"table": "invoices", "column": "customer", "targets": ["customers"],
                                               "why": "its name is customers's name"}]


def test_the_rule_text_names_the_new_shapes():
    assert "`invoices.Customer`" in RULES["R4"] and "same kind" in RULES["R4"]
    assert "`<table>_number`" in RULES["K2"] and "`TerritoryID` in `SalesTerritory`" in RULES["K2"]


# ------------------------------------------------------------------ K2, the last word of the table's name ----------

def test_a_key_named_after_the_last_word_of_the_table():
    p = plan(schema({"SalesTerritory": [("TerritoryID", "int"), ("Name", "nvarchar")],
                     "Customer": [("CustomerID", "int"), ("TerritoryID", "int")]}))
    assert p.keys["SalesTerritory"] == (["TerritoryID"], "K2")
    assert links(p) == {("Customer", ("TerritoryID",), "SalesTerritory", ("TerritoryID",), "R2")}


def test_the_last_word_is_not_taken_when_a_table_is_named_after_it_or_after_the_words_before_it():
    # order_items.item_id is the item, since orders is a table
    p = plan(schema({"orders": [("order_id", "int")], "order_items": [("order_id", "int"), ("item_id", "int"), ("qty", "int")]}))
    assert p.keys.get("order_items", ([], ""))[0] != ["item_id"]
    # a territories table owns TerritoryID
    p = plan(schema({"territories": [("territory_id", "int")], "SalesTerritory": [("TerritoryID", "int"), ("Name", "nvarchar")]}))
    assert "SalesTerritory" not in p.keys or p.keys["SalesTerritory"][0] != ["TerritoryID"]


# ------------------------------------------------------------------ /check: the counts and the wording -------------

def _files(ref: str) -> list[tuple[str, bytes]]:
    cust = "CustomerNo,Name\n" + "".join(f"C{100 + i},Customer {i}\n" for i in range(10))
    inv = f"InvoiceNo,{ref},Amount\n" + "".join(f"I{i},C{100 + i % 10},{100 + i}\n" for i in range(20)) + "I99,C999,5\n"
    return [("customers.csv", cust.encode()), ("invoices.csv", inv.encode())]


def test_check_finds_the_audit_case_and_counts_its_orphan():
    r = bc.analyze("files", _files("Customer"))
    assert {(x["source"], tuple(x["source_cols"]), x["target"], x["rule"]) for x in r["relationships"]} == {
        ("invoices", ("Customer",), "customers", "R4")}
    assert any(f["title"] == "invoices.Customer → customers: 1 orphan(s)" for f in r["findings"])
    assert r["verdict"]["headline"]["title"] == "Enough to start"
    assert r["coverage"]["text"].startswith("Counted in the rows: all 2 keys and all 1 relationship")


def test_check_says_what_is_not_linked_instead_of_enough():
    r = bc.analyze("files", _files("KundRef") + [("products.csv", b"ProductNo,Name\nP1,A\n"),
                                                  ("invoice_lines.csv", b"InvoiceNo,LineNo,ProductNo\nI1,1,P1\n")])
    h = r["verdict"]["headline"]
    assert h["state"] == "knowledge" and h["title"] == "We need your knowledge about"
    assert h["text"] == ("4 tables and 2 relationships so far, with rows to count, but not everything is linked: "
                         "1 table(s) linked to no other table (customers). The items below say what to ask about.")
    assert "Enough" not in str(r["verdict"]["items"])


def test_a_reference_like_column_left_unlinked_is_named_with_the_candidate_from_the_values():
    r = bc.analyze("sample")
    h = r["verdict"]["headline"]
    assert h["state"] == "knowledge" and "orders.ship_to_id" in h["text"]
    item = next(i["text"] for i in r["verdict"]["items"] if "ship_to_id" in i["text"])
    assert "candidate from the values: addresses.address_id, 60 of 60 rows with a value found, for you to decide" in item
    # the candidate stays a suggestion: nothing is linked by it
    assert not any(x["source_cols"] == ["ship_to_id"] for x in r["relationships"])
    assert any(s["title"].startswith("Suggested: orders.ship_to_id") for s in r["suggestions"])


def test_names_only_never_say_enough_with_an_unlinked_reference():
    src = pasted_source("customers.customer_id\ncustomers.name\norders.order_id\norders.customer_id\norders.ship_to_id\n"
                        "addresses.address_id\naddresses.customer_id")
    v = verdict(src, plan(src.schema))
    assert v["headline"]["state"] == "knowledge" and "orders.ship_to_id" in v["headline"]["text"]
    assert "from names only" in v["headline"]["text"]


def test_enough_when_everything_is_linked():
    src = pasted_source("customers.customer_id\ncustomers.name\norders.order_id\norders.customer_id")
    v = verdict(src, plan(src.schema))
    assert v["headline"]["title"] == "Enough to start"


def test_a_line_number_is_not_a_last_word_key():
    p = plan(schema({"order_lines": [("order_id", "int"), ("line_no", "int"), ("amount", "decimal")]}))
    assert p.keys.get("order_lines", ([], ""))[0] != ["line_no"]


def test_a_table_another_table_names_by_one_column_is_not_a_junction():
    # SalesPerson starts with two reference columns, but Store.SalesPersonID names it: not keyed by both (K4)
    p = plan(schema({"BusinessEntity": [("BusinessEntityID", "int")],
                     "SalesTerritory": [("TerritoryID", "int"), ("Name", "nvarchar")],
                     "SalesPerson": [("BusinessEntityID", "int"), ("TerritoryID", "int"), ("Bonus", "money")],
                     "Store": [("StoreID", "int"), ("SalesPersonID", "int")]}))
    assert "SalesPerson" not in p.keys
    # a real junction that nothing names keeps its K4 key
    p = plan(schema({"film": [("film_id", "int")], "actor": [("actor_id", "int")],
                     "film_actor": [("actor_id", "int"), ("film_id", "int"), ("last_update", "datetime")]}))
    assert p.keys["film_actor"] == (["actor_id", "film_id"], "K4")


def test_a_column_named_after_its_own_table_points_at_nothing():
    # Account.AccountNumber is the account's own number, not a reference to another system's account table
    p = plan(schema({"account": [("accountid", "varchar"), ("name", "varchar")],
                     "Account": [("Id", "varchar"), ("AccountNumber", "varchar")],
                     "Z_CUST_ACCOUNTS": [("CUST_ACCOUNT_ID", "varchar"), ("ACCOUNT_NUMBER", "varchar")]}))
    assert not any(r.source_cols[0] in ("AccountNumber", "ACCOUNT_NUMBER") for r in p.relationships)
