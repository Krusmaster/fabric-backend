"""OSSIE2 (29 December 2026): an aggregation lands only on a column whose type DAX takes (dax_types.py).

A KPI from a declared rules file and a Qlik expression were written as DAX without looking at the type: AVERAGE of a text
column, MIN of a TRUE/FALSE column, SUMX over a comparison. Each is now left out with the reason.
https://learn.microsoft.com/en-us/dax/count-function-dax, .../min-function-dax, .../max-function-dax, .../sum-function-dax"""
from __future__ import annotations

import pytest

import ossie2_support as shop
from fabric_backend import dax_types, declared_rules
from fabric_backend.qlik import measures


@pytest.mark.parametrize("fn, typ, ok", [
    ("COUNT", "bit", False), ("COUNT", "boolean", False), ("COUNT", "varchar(20)", True), ("COUNT", "int", True), ("COUNTA", "bit", True),
    ("MIN", "bit", False), ("MAX", "boolean", False), ("MIN", "date", True), ("MAX", "varchar(10)", True),
    ("SUM", "varchar(20)", False), ("SUM", "date", False), ("SUM", "bit", False), ("SUM", "decimal(18,2)", True), ("AVERAGE", "datetime2(7)", False),
    ("AVERAGE", "float", True), ("DISTINCTCOUNT", "bit", True), ("SUM", "unknown", True), ("MIN", None, True),
])
def test_the_rule(fn, typ, ok):
    assert (dax_types.problem(fn, typ) is None) is ok


def test_a_sql_count_is_counta_where_count_does_not_fit():
    assert dax_types.function_for("COUNT", False, "bit") == ("COUNTA", None)
    assert dax_types.function_for("COUNT", False, "unknown") == ("COUNTA", None)
    assert dax_types.function_for("COUNT", False, "int") == ("COUNT", None)
    assert dax_types.function_for("COUNT", True, "bit") == ("DISTINCTCOUNTNOBLANK", None)
    assert dax_types.function_for("MAX", False, "bit")[0] is None and dax_types.function_for("SUM", True, "int")[0] is None


@pytest.mark.parametrize("aggregate, column, word", [
    ("sum", "order_date", "needs a number"), ("average", "paid", "needs a number"), ("min", "paid", "does not support"), ("max", "paid", "does not support")])
def test_a_declared_kpi_on_a_column_dax_does_not_take_is_no_measure(aggregate, column, word):
    plan, _ = shop.source()
    k = declared_rules._kpi(plan, {"id": "K1", "name": "x", "table": "orders", "column": column, "aggregate": aggregate}, "K1")
    assert k["measure"] is False and word in k["why"] and "expression" not in k


@pytest.mark.parametrize("aggregate, column", [("sum", "amount"), ("average", "amount"), ("min", "order_date"), ("distinct_count", "paid"), ("count", None)])
def test_the_other_declared_kpis_are_as_before(aggregate, column):
    plan, _ = shop.source()
    assert declared_rules._kpi(plan, {"id": "K1", "table": "orders", "column": column, "aggregate": aggregate}, "K1")["measure"] is True


def one(expression: str) -> dict:
    return measures.draft([{"name": "m", "expression": expression}])["measures"][0]


@pytest.mark.parametrize("expression", ["Sum(A > 0)", "-Sum(A > 0)", "Max(A = B)", "Min(not A)", "Avg((A = 1 or B = 2))", "Sum(If(A > 0, B > 1, B > 2))",
                                        "Sum(-(A > 0))", "Sum(A * (B > 1))", "Sum(Num(A > 1))", "Sum(Abs(A > 1))"])
def test_a_qlik_comparison_is_not_aggregated(expression):
    m = one(expression)
    assert m["label"] == measures.NOT_TRANSLATED and "If(condition, 1, 0)" in m["why"] and "dax" not in m


def test_qlik_text_is_not_summed_and_the_rest_is_as_before():
    assert one("Sum(A & B)")["label"] == measures.NOT_TRANSLATED
    assert one("Max(A & 'x')")["dax"] == "MAXX('<table>', '<table>'[A] & \"x\")"
    assert one("Sum(If(A = 'x' and B > 2, C * D))")["dax"] == "SUMX('<table>', IF('<table>'[A] = \"x\" && '<table>'[B] > 2, '<table>'[C] * '<table>'[D]))"
    assert one("Count(A)")["dax"] == "COUNTA('<table>'[A])"
