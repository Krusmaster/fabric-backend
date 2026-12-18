"""Round NAMES1: name rules for star schemas and landing prefixes (fabric_backend/infer.py).

A ten-table lakehouse gave keys but no links, so no fact table, no gold view and no data product. The cases below are
synthetic schemas with invented names in the shapes such lakehouses have:

- a star with `dimension_<x>` tables, `<X>Key` / `<X> Key` keys and a `fact_sale` fact table (the table and column
  names follow Microsoft's public lakehouse tutorial, learn.microsoft.com/fabric/data-engineering/
  tutorial-lakehouse-data-preparation; the other columns follow the shape of the WideWorldImportersDW star);
- an AdventureWorksLT-like `SalesLT` schema, and the same tables landed with a shared `saleslt_` prefix;
- every table under one landing word (`bronze_`, `src_`) keyed by a bare `id`;
- references across suffixes (`customer_id` to a table keyed by `customer_key`).

Each case is pinned with what must stay as it was: ambiguity stays open, and a shared word that is a table's own name
is not stripped.
"""
from __future__ import annotations

import re

from fabric_backend import gold, graphs
from fabric_backend.infer import plan, shared_prefix
from fabric_backend.schema import Schema

INFO = dict(workspace_id="ws", item_id="lh-1", item_name="star_lh", item_kind="Lakehouse", schema="dbo", schemas_enabled=True)


def schema(tables: dict, name: str = "dbo") -> Schema:
    rows = []
    for t, cols in tables.items():
        for i, c in enumerate(cols):
            col, typ = c if isinstance(c, tuple) else (c, "int" if re.search(r"(Key|ID|_id|_key|^id)$", c) else "varchar")
            rows.append((name, t, col, typ, i + 1))
    return Schema.from_information_schema(rows, schema=name)


def links(p) -> list[str]:
    return sorted(f"{r.source}.{'+'.join(r.source_cols)} -> {r.target} [{r.rule}]" for r in p.relationships)


def star(spaced: bool = False, with_order: bool = False) -> Schema:
    sp = (lambda s: re.sub(r"(?<=[a-z])(?=[A-Z])", " ", s)) if spaced else (lambda s: s)
    t = {
        "dimension_city": ["CityKey", "WWICityID", "City", "StateProvince", "SalesTerritory", ("ValidFrom", "datetime2"), "LineageKey"],
        "dimension_customer": ["CustomerKey", "WWICustomerID", "Customer", "BillToCustomer", "Category", "BuyingGroup", "LineageKey"],
        "dimension_date": [("Date", "date"), ("DayNumber", "int"), "Day", "ShortMonth", "CalendarMonthLabel", ("CalendarYear", "int")],
        "dimension_employee": ["EmployeeKey", "WWIEmployeeID", "Employee", "PreferredName", ("IsSalesperson", "boolean"), "LineageKey"],
        "dimension_stock_item": ["StockItemKey", "WWIStockItemID", "StockItem", "Color", "Brand", ("UnitPrice", "decimal"), "LineageKey"],
        "fact_sale": ["SaleKey", "CityKey", "CustomerKey", "BillToCustomerKey", "StockItemKey", ("InvoiceDateKey", "date"),
                      ("DeliveryDateKey", "date"), "SalespersonKey", "WWIInvoiceID", "Description", ("Quantity", "int"),
                      ("UnitPrice", "decimal"), ("TotalExcludingTax", "decimal"), ("TaxAmount", "decimal"), ("Profit", "decimal"),
                      ("TotalIncludingTax", "decimal"), "LineageKey"],
    }
    if with_order:
        t["fact_order"] = ["OrderKey", "CityKey", "CustomerKey", "StockItemKey", ("OrderDateKey", "date"), "SalespersonKey",
                           "WWIOrderID", ("Quantity", "int"), ("TotalExcludingTax", "decimal"), "LineageKey"]
    return schema({name: [(sp(c[0]), c[1]) if isinstance(c, tuple) else sp(c) for c in cols] for name, cols in t.items()})


# ------------------------------------------------------------------ the star -------------------------------------------

STAR_LINKS = ["fact_sale.BillToCustomerKey -> dimension_customer [R4]", "fact_sale.CityKey -> dimension_city [R1]",
              "fact_sale.CustomerKey -> dimension_customer [R1]", "fact_sale.DeliveryDateKey -> dimension_date [R4]",
              "fact_sale.InvoiceDateKey -> dimension_date [R4]", "fact_sale.StockItemKey -> dimension_stock_item [R1]"]


def test_dimension_tables_are_keyed_and_the_fact_table_points_at_them():
    p = plan(star())
    assert {t: k for t, (k, _r) in p.keys.items()} == {
        "dimension_city": ["CityKey"], "dimension_customer": ["CustomerKey"], "dimension_date": ["Date"],
        "dimension_employee": ["EmployeeKey"], "dimension_stock_item": ["StockItemKey"], "fact_sale": ["SaleKey"]}
    assert {r for _k, r in p.keys.values()} == {"K2"}
    assert links(p) == STAR_LINKS
    assert p.ambiguous == [] and p.name_prefix is None             # dimension_ is a kind word, not a shared landing word


def test_the_same_star_with_spaced_names():
    p = plan(star(spaced=True))
    assert p.keys["dimension_stock_item"][0] == ["Stock Item Key"]
    assert len(p.relationships) == 6 and {r.target for r in p.relationships} == {
        "dimension_city", "dimension_customer", "dimension_date", "dimension_stock_item"}


def test_the_star_has_fact_tables_and_gold_gets_a_view_per_fact():
    p = plan(star(with_order=True))
    roles = graphs.analyze(p)["roles"]
    assert sorted(t for t, r in roles.items() if r["role"] == "fact") == ["fact_order", "fact_sale"]
    assert roles["dimension_customer"]["role"] == "dimension"
    views = gold.spec(p, INFO)["views"]
    assert sorted(v["fact"] for v in views) == ["fact_order", "fact_sale"]
    sale = next(v for v in views if v["fact"] == "fact_sale")
    assert {"dimension_city", "dimension_customer", "dimension_date", "dimension_stock_item"} <= set(sale["tables"])


def test_a_source_system_id_is_still_not_a_reference_and_an_unnamed_role_stays_unlinked():
    p = plan(star(with_order=True))
    cols = {(r.source, r.source_cols[0]) for r in p.relationships}
    assert ("fact_sale", "WWIInvoiceID") not in cols and ("fact_order", "WWIOrderID") not in cols
    assert ("fact_sale", "SalespersonKey") not in cols                 # no name says employee: left to the rows (R6) or a person


def test_a_date_table_is_keyed_by_date_only_when_the_column_is_a_date():
    p = plan(schema({"dimension_date": [("Date", "varchar"), "Month"], "fact_sale": ["SaleKey", ("InvoiceDateKey", "date")],
                     "dimension_city": ["CityKey", "City"]}))
    assert "dimension_date" not in p.keys
    p = plan(schema({"calendar": [("Date", "date"), "Month"], "sales": ["sales_id", ("order_date_key", "date")],
                     "region": ["region_id", "name"]}))
    assert p.keys["calendar"] == (["Date"], "K2")


def test_two_tables_answer_to_one_name_and_the_column_stays_open():
    p = plan(schema({"dimension_customer": ["CustomerKey", "Name"], "dim_customer": ["customer_key", "name"],
                     "fact_sale": ["SaleKey", "CustomerKey", ("Amount", "decimal")]}))
    assert p.relationships == []
    assert p.ambiguous == [{"table": "fact_sale", "column": "CustomerKey", "candidates": ["dimension_customer", "dim_customer"], "rule": "R1"}]


# ------------------------------------------------------------------ AdventureWorksLT-like SalesLT -----------------------

def saleslt(prefix: str = "", name: str = "SalesLT") -> Schema:
    p = prefix
    return schema({
        p + "Customer": ["CustomerID", "FirstName", "CompanyName"],
        p + "Address": ["AddressID", "AddressLine1", "City"],
        p + "CustomerAddress": ["CustomerID", "AddressID", "AddressType"],
        p + "ProductCategory": ["ProductCategoryID", "ParentProductCategoryID", "Name"],
        p + "ProductModel": ["ProductModelID", "Name"],
        p + "Product": ["ProductID", "Name", ("ListPrice", "money"), "ProductCategoryID", "ProductModelID"],
        p + "SalesOrderHeader": ["SalesOrderID", ("OrderDate", "datetime"), "CustomerID", "ShipToAddressID", "BillToAddressID", ("TotalDue", "money")],
        p + "SalesOrderDetail": ["SalesOrderID", "SalesOrderDetailID", ("OrderQty", "int"), "ProductID", ("LineTotal", "money")],
    }, name)


def test_saleslt_as_a_schema_is_linked_as_before():
    p = plan(saleslt())
    assert len(p.keys) == 8 and len(p.relationships) == 9 and p.name_prefix is None


def test_saleslt_landed_with_a_shared_prefix_gets_the_same_plan_with_a_note():
    plain, prefixed = plan(saleslt()), plan(saleslt("saleslt_", "dbo"))
    assert links(prefixed) == sorted("saleslt_" + ln.replace(" -> ", " -> saleslt_") for ln in links(plain))
    assert {t.replace("saleslt_", ""): v for t, v in prefixed.keys.items()} == plain.keys
    assert prefixed.name_prefix["prefix"] == "saleslt_" and len(prefixed.name_prefix["tables"]) == 8
    assert "share the leading word saleslt_" in prefixed.summary()
    rel = next(r for r in prefixed.relationships if r.source_cols == ["ProductID"])
    assert "saleslt_ read as not part of saleslt_Product's name" in rel.note


# ------------------------------------------------------------------ landing words and bare ids ------------------------

def layered(prefix: str) -> Schema:
    return schema({prefix + "customers": ["id", "name"], prefix + "products": ["id", "name"],
                   prefix + "orders": ["id", "customer_id", ("amount", "decimal")],
                   prefix + "order_lines": ["id", "order_id", "product_id", ("quantity", "int")]})


def test_a_landing_word_shared_by_every_table_is_not_part_of_the_name():
    for word in ("bronze_", "src_", "raw_", "erp_"):
        p = plan(layered(word))
        assert links(p) == [f"{word}order_lines.order_id -> {word}orders [R1]", f"{word}order_lines.product_id -> {word}products [R1]",
                            f"{word}orders.customer_id -> {word}customers [R1]"], word
        assert p.name_prefix["prefix"] == word
        assert sorted(graphs.analyze(p)["roles"][t]["role"] for t in (f"{word}orders", f"{word}order_lines")) == ["fact", "fact"]


def test_all_but_one_table_from_four_tables_up():
    s = layered("bronze_")
    s.tables["calendar"] = schema({"calendar": [("Date", "date"), "Month"]}).tables["calendar"]
    assert shared_prefix(s) == "bronze"
    assert len(plan(s).relationships) == 3


def test_no_shared_word_when_it_is_a_table_s_own_name_or_too_few_tables():
    s = schema({"orders": ["id", "customer_id"], "order_lines": ["id", "order_id"], "order_notes": ["id", "order_id"],
                "order_items": ["id", "order_id"]})
    assert shared_prefix(s) == ""                                       # order_lines belongs to orders, not to "lines"
    assert shared_prefix(schema({"src_a": ["id"], "src_b": ["id"]})) == ""
    assert shared_prefix(schema({"dim_a": ["id"], "dim_b": ["id"], "dim_c": ["id"]})) == ""     # a kind word: read anyway
    assert shared_prefix(schema({"bronze_a": ["id"], "bronze_b": ["id"], "c": ["id"]})) == ""   # three tables: all of them


def test_the_shared_word_does_not_outlive_the_plan():
    plan(layered("bronze_"))
    p = plan(schema({"customers": ["id", "name"], "orders": ["id", "customer_id"], "bronze_x": ["id", "customer_id"]}))
    assert p.name_prefix is None
    assert "orders.customer_id -> customers [R1]" in links(p)


def test_a_reference_to_a_table_keyed_by_a_bare_id():
    p = plan(schema({"customers": ["id", "name"], "products": ["id", "name"], "orders": ["id", "customer_id", "product"]}))
    assert links(p) == ["orders.customer_id -> customers [R1]"]        # `product` without a suffix: not linked by name


def test_a_reference_across_suffixes_when_the_stem_is_the_table_s_name():
    p = plan(schema({"customer": ["customer_key", "name"], "product": ["product_key", "name"],
                     "sales": ["sales_id", "customer_id", "productkey", ("amount", "decimal")]}))
    assert links(p) == ["sales.customer_id -> customer [R1]", "sales.productkey -> product [R1]"]
