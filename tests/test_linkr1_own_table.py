"""Round LINKR1 (28 December 2026): R4's weak names (a role, an abbreviation) that fit the column's own table too. The
own table was left out before the fits were counted, so one of two looked like the only one: a document's own number
became a link to its line table. The schemas and rows are synthetic, with invented names."""
from __future__ import annotations

import pytest

import f2_corpus
from fabric_backend import graphs
from fabric_backend.infer import plan
from fabric_backend.schema import Schema


def schema(text: str) -> Schema:
    """`orders(id customer_id); customers(id)`: whole-number columns, or `name:type`."""
    rows = []
    for part in text.split(";"):
        table, cols = part.strip().rstrip(")").split("(")
        for i, c in enumerate(cols.split(), 1):
            name, _, kind = c.partition(":")
            rows.append(("dbo", table, name, kind or "int", i))
    return Schema.from_information_schema(rows, schema="dbo")


def links(p) -> set[str]:
    return {f"{r.source}.{'+'.join(r.source_cols)} -> {r.target} {r.rule}" for r in p.relationships}


def ambiguous(p) -> dict[str, list[str]]:
    return {f"{a['table']}.{a['column']}": a["candidates"] for a in p.ambiguous}


@pytest.mark.parametrize("text, column", [
    ("transaction(id tranid); transactionline(id transaction_id)", "transaction.tranid"),
    ("shipment(id shipid); shipment_line(id shipment_id)", "shipment.shipid"),
    ("categories(id cate_id); category_translations(id category_id)", "categories.cate_id"),
    ("document(id docu_no); document_line(id document_id); document_tax(id document_id)", "document.docu_no"),
])
def test_a_tables_own_number_is_not_a_link_to_the_tables_named_after_it(text, column):
    p = plan(schema(text))
    assert not any(x.startswith(column) for x in links(p)) and ambiguous(p) == {}
    assert all(r.rule == "R1" for r in p.relationships) and p.relationships           # the line still finds its header
    assert column in {f"{u['table']}.{u['column']}" for u in graphs.unlinked_references(p)}       # said, not hidden


def test_the_shared_leading_word_changes_nothing():
    p = plan(schema("erp_transaction(id tranid); erp_transactionline(id transaction_id); erp_item(id)"))
    assert links(p) == {"erp_transactionline.transaction_id -> erp_transaction R1"} and ambiguous(p) == {}


@pytest.mark.parametrize("text, link", [
    ("transaction(id); transactionline(id tranid)", "transactionline.tranid -> transaction R4"),          # line to header
    ("customers(id); customer_orders(id cust_id)", "customer_orders.cust_id -> customers R4"),
    ("staff(id); stores(id manager_staff_id)", "stores.manager_staff_id -> staff R4"),
    ("faktura(id kund_id); fakturarad(id faktura_id); kunder(id)", "faktura.kund_id -> kunder R4"),
    ("Bestellung(ID LieferID); Bestellungsposition(ID BestellungID); Lieferant(ID)", "Bestellung.LieferID -> Lieferant R4"),
])
def test_a_weak_name_of_another_table_still_links(text, link):
    assert link in links(plan(schema(text)))


@pytest.mark.parametrize("text, column, candidates", [
    ("products(id prod_id); producers(id)", "products.prod_id", ["products", "producers"]),
    ("orders(id original_order_id); order_header(id)", "orders.original_order_id", ["orders", "order_header"]),
    ("customers(id parent_customer_id); dim_customer(id)", "customers.parent_customer_id", ["customers", "dim_customer"]),
    ("customer_orders(id cust_id); customer_addresses(id)", "customer_orders.cust_id", ["customer_orders", "customer_addresses"]),
])
def test_a_name_that_fits_both_is_a_question(text, column, candidates):
    p = plan(schema(text))
    assert links(p) == set() and ambiguous(p) == {column: candidates}


def test_an_own_table_without_a_key_counts_too():
    p = plan(schema("customer_orders(cust_id total); customer_addresses(id)"), keys={"customer_orders": ["cust_id", "total"]})
    assert links(p) == set() and ambiguous(p) == {"customer_orders.cust_id": ["customer_orders", "customer_addresses"]}


def _rows(tables, rows):
    return f2_corpus.database("dbo", tables, rows)


@pytest.mark.parametrize("column", ["tranid", "tran_id"])
def test_whole_numbers_that_happen_to_fit_do_not_bring_the_link_back(column):
    """Documents 1-3 and lines 1-5: every document number is also a line's id. The rows alone say nothing here."""
    s, execute, close = _rows({"transaction": [("id", "int"), (column, "int")], "transactionline": [("id", "int"), ("transaction_id", "int")]},
                              {"transaction": [(11, 1), (12, 2), (13, 3)], "transactionline": [(i, 11 + i % 3) for i in range(1, 6)]})
    try:
        p = plan(s, execute=execute, profile=True)
    finally:
        close()
    assert links(p) == {"transactionline.transaction_id -> transaction R1"}
    assert not any(x["source_cols"] == [column] for x in p.proposed)


def test_the_rows_decide_an_ambiguous_one_and_never_for_the_own_table():
    tables = {"products": [("id", "int"), ("prod_id", "int")], "producers": [("id", "int"), ("city", "varchar")]}
    for ids, want in ((range(7, 10), {"products.prod_id -> producers R6"}), (range(1, 4), set())):
        s, execute, close = _rows(tables, {"products": [(i, v) for i, v in enumerate(ids, 1)], "producers": [(i, "x") for i in (7, 8, 9)]})
        try:
            p = plan(s, execute=execute, profile=True)
        finally:
            close()
        assert links(p) == want
        assert not any(x["target"] == "products" for x in p.proposed)
