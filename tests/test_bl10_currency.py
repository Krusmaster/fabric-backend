"""2026-11-21, round BL10 (sprint item BL10, backlog C-16): measures that respect currency, unit and sign.

A sum of NETWR over EUR and SEK rows is no amount, and a sum of KWMENG over pieces and kilograms is no quantity. The
semantic model draft keeps every suggested SUM within one currency or one unit (fabric_backend/level_measures.py,
respect_units; the names in fabric_backend/amounts.py). All rows are synthetic: the SAP-shaped demo (sap_demo.py), the
SAP sample (sap_sample.py) and the shop (seed.py). Nothing here calls Fabric; no DAX is evaluated, the TMDL is read back
and every reference resolved as tests/test_n133_level_measures.py does.
"""
from __future__ import annotations

import contextlib
import re

import pytest

from fabric_backend import amounts, level_measures, sap_demo, seed, semantic_model
from fabric_backend.infer import plan
from fabric_backend.schema import Column, Schema, Table
from test_n133_level_measures import _parses_and_resolves

SEK = "UPDATE sap.[sap_vbap] SET WAERK = 'SEK' WHERE POSNR = (SELECT MIN(POSNR) FROM sap.[sap_vbap])"


def _update(ex, sql: str) -> None:
    """sap_demo's execute reads result rows; an UPDATE has none (the statement has run when that read fails)."""
    with contextlib.suppress(TypeError):
        ex(sql)


GUARD = re.compile(r"^IF\((HASONEVALUE\('[^']+'\[[^\]]+\]\)(?: && HASONEVALUE\('[^']+'\[[^\]]+\]\))*), (.+)\)$")


def _draft(full: bool = True, counts: bool = False, rows=None):
    s, ex = sap_demo.sqlite(full=full)
    if rows:
        rows(ex)
    p = plan(s)
    v = {"unit_counts": amounts.unit_counts(p, ex, max_items=100)} if counts else None
    return p, semantic_model.draft(p, {"schema": "sap"}, validation=v)


def _summed(expression: str) -> list[tuple[str, str]]:
    """The (table, column) pairs a measure adds up: SUM('t'[c]), and the price inside SUMX(... * RELATED('t'[c]))."""
    return re.findall(r"SUM\('([^']+)'\[([^\]]+)\]\)", expression) + re.findall(r"RELATED\('([^']+)'\[([^\]]+)\]\)", expression)


@pytest.fixture(scope="module")
def sap():
    return _draft()


def test_names_that_carry_a_currency_or_a_unit():
    for c in ("WAERS", "WAERK", "HWAER", "RWCUR", "RHCUR", "currency", "currency_code", "CurrencyIsoCode", "valuta"):
        assert amounts.is_currency_column(c), c
    for c in ("CurrencyRateDate", "currency_rate", "exchange_rate", "NETWR", "amount"):
        assert not amounts.is_currency_column(c), c
    assert not amounts.is_currency_column("currency", "decimal(10,2)")           # a code is text, never a number
    assert not amounts.is_currency_column("currency_date", "date")
    for c in ("MEINS", "VRKME", "BSTME", "unit", "quantity_unit", "uom", "enhet", "unit_of_measure"):
        assert amounts.is_unit_column(c), c
    for c in ("unit_price", "units_in_stock", "UnitPrice", "KWMENG"):
        assert not amounts.is_unit_column(c), c
    for c in ("NETPR", "KBETR", "unit_price", "UnitPrice", "list_price"):
        assert amounts.is_unit_price(c), c
    assert not amounts.is_unit_price("NETWR") and not amounts.is_unit_price("TotalPrice")
    assert all(amounts.is_quantity_like(c) for c in ("MENGE", "KWMENG", "LFIMG", "FKIMG", "quantity", "antal"))


def test_the_sum_the_guard_prevents_is_a_real_mix():
    """The same rows in SQL: with one line in SEK, the plain sum adds EUR and SEK; per currency they stay apart."""
    s, ex = sap_demo.sqlite()
    _update(ex, SEK)
    per = ex("SELECT WAERK, SUM(NETWR) AS s FROM sap.[sap_vbap] GROUP BY WAERK ORDER BY WAERK")
    total = ex("SELECT SUM(NETWR) AS s FROM sap.[sap_vbap]")[0]["s"]
    assert [r["WAERK"] for r in per] == ["EUR", "SEK"] and round(sum(r["s"] for r in per), 2) == round(total, 2)
    assert amounts.unit_counts(plan(s), ex)["sap_vbap.WAERK"] == 2
    assert "COUNT_BIG(DISTINCT [WAERK]) AS u0" in amounts.unit_counts_sql("sap", "sap_vbap", ["WAERK", "VRKME"])


def test_a_price_per_unit_is_never_summed():
    s = Schema(schema="x")
    s.tables["orders"] = Table("orders", [Column("order_id", "int"), Column("order_date", "date")], schema="x")
    s.tables["order_items"] = Table("order_items", [Column(c, t) for c, t in (
        ("order_id", "int"), ("line_no", "int"), ("product_id", "int"), ("quantity", "int"), ("unit_price", "decimal(10,2)"),
        ("NETPR", "decimal(10,2)"), ("KBETR", "decimal(10,2)"), ("line_amount", "decimal(10,2)"))], schema="x")
    s.tables["products"] = Table("products", [Column("product_id", "int"), Column("name", "nvarchar")], schema="x")
    p = plan(s, keys={"orders": ["order_id"], "order_items": ["order_id", "line_no"], "products": ["product_id"]})
    d = semantic_model.draft(p, {"schema": "x"})
    summed = {c for m in d["summary"]["measures"] for _, c in _summed(m["expression"])}
    assert not summed & {"unit_price", "NETPR", "KBETR"}
    assert {"quantity", "line_amount"} <= summed


def test_the_shop_has_no_currency_column_and_its_measures_do_not_change():
    p = plan(seed.schema())
    d = semantic_model.draft(p, {"schema": "shop"})
    assert d["summary"]["measures"] and not any("HASONEVALUE" in m["expression"] for m in d["summary"]["measures"])
    assert not any(amounts.is_currency_column(c.name, c.data_type) or amounts.is_unit_column(c.name, c.data_type)
                   for t in p.schema for c in t.columns)
