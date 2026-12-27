"""2026-12-27, round XL4: rule C1, code lists (fabric_backend/code_lists.py, docs/CODE-LISTS.md).

A currency, country, unit or date column is bound to a shared dimension only when every filled value is in the public
list, counted on the rows; a value outside is a finding with its count, never forced in; a measure that would add two
currencies keeps no plain sum. Behind KRUSGRAPH_CODE_LISTS, off by default. All rows are synthetic: the SAP-shaped demo
(sap_demo.py) and invented tables (Alpha AB style). Nothing here calls Fabric or the network.
"""
from __future__ import annotations

import contextlib
import json

import pytest

from fabric_backend import code_lists, evidence, gold, sap_demo, semantic_model
from fabric_backend.infer import plan
from fabric_backend.schema import Column, Schema, Table

SEK = "UPDATE sap.[sap_vbap] SET WAERK = 'SEK' WHERE POSNR = (SELECT MIN(POSNR) FROM sap.[sap_vbap])"
XYZ = "UPDATE sap.[sap_vbak] SET WAERK = 'XYZ' WHERE VBELN = (SELECT MIN(VBELN) FROM sap.[sap_vbak])"   # two rows: two clients


def _update(ex, sql: str) -> None:
    with contextlib.suppress(TypeError):                   # an UPDATE has no result rows to read
        ex(sql)


def _demo(*updates):
    s, ex = sap_demo.sqlite(full=True)
    for u in updates:
        _update(ex, u)
    return plan(s), ex


def _col(result: dict, table: str, column: str) -> dict:
    return next(c for c in result["columns"] if c["table"] == table and c["column"] == column)


def _measure(d: dict, table: str, name: str) -> dict:
    return next(m for m in d["summary"]["measures"] if m["table"] == table and m["name"] == name)


# ------------------------------------------------------------------------------------------------------ the lists ----
def test_the_lists_are_static_files_with_source_and_date():
    src = code_lists.sources()
    assert set(src) == {"currency", "country", "unit"}
    for s in src.values():
        assert s["source"].startswith("https://github.com/datasets/") and "commit" in s["source"]
        assert s["read"] == "2026-12-27" and s["reuse"] and s["codes"] > 100
    assert {"SEK", "EUR", "CHF", "NOK", "USD"} <= code_lists.codes("currency")["ISO 4217"]
    assert "DEM" not in code_lists.codes("currency")["ISO 4217"]             # withdrawn: not in current use
    country = code_lists.codes("country")
    assert {"SE", "CH", "NO"} <= country["alpha-2"] and {"SWE", "CHE", "NOR"} <= country["alpha-3"]
    assert len(country["alpha-2"]) == len(country["alpha-3"]) == 249
    units = code_lists.codes("unit")["UN/ECE Recommendation 20"]
    assert {"C62", "KGM", "MTR", "LTR", "H87", "EA"} <= units and "ST" not in units


def test_the_columns_by_name_and_type():
    assert code_lists.kind_of("WAERK", "nvarchar") == "currency" and code_lists.kind_of("CurrencyIsoCode", "nvarchar") == "currency"
    assert code_lists.kind_of("LAND1", "nvarchar") == "country" and code_lists.kind_of("country_code", "varchar(2)") == "country"
    assert code_lists.kind_of("country_name", "nvarchar") is None and code_lists.kind_of("country", "int") is None
    assert code_lists.kind_of("MEINS", "nvarchar") == "unit"
    assert code_lists.date_form("order_date", "date") == "typed" and code_lists.date_form("ERDAT", "nvarchar") == "written"
    assert code_lists.date_form("OAORDT", "int") == "written" and code_lists.date_form("NETWR", "decimal") is None
    assert code_lists.kind_of("order_id", "int") is None


# -------------------------------------------------------------------------------------------- a hit, a deviation ----
def test_a_column_whose_every_value_is_in_the_list_is_bound():
    p, ex = _demo()
    r = code_lists.count(p, ex, max_items=100)
    waerk = _col(r, "sap_vbak", "WAERK")
    assert waerk["verdict"] == "bound" and waerk["dimension"] == "dim_currency" and waerk["outside_rows"] == 0
    assert waerk["filled_rows"] == waerk["in_list_rows"] == 3 and waerk["in_list_distinct"] == 1
    assert "sap_vbak.WAERK" in r["dimensions"]["dim_currency"]["columns"]
    assert "sap_kna1.LAND1" in r["dimensions"]["dim_country"]["columns"] and _col(r, "sap_kna1", "LAND1")["form"] == "alpha-2"
    erdat = _col(r, "sap_vbak", "ERDAT")
    assert erdat["verdict"] == "bound" and erdat["first"] == "20261001" and erdat["last"] == "20261003"
    assert r["rule"] == "C1" and r["lists"]["currency"]["file"] == "fabric_backend/code_lists/iso4217.txt"


def test_a_value_outside_the_list_is_a_finding_with_its_count_and_never_bound():
    p, ex = _demo(XYZ)
    r = code_lists.count(p, ex, max_items=100)
    w = _col(r, "sap_vbak", "WAERK")
    assert w["verdict"] == "finding" and w["outside"] == [{"value": "XYZ", "rows": 2}] and w["outside_rows"] == 2
    assert w["in_list_rows"] == 1 and "sap_vbak.WAERK" not in r["dimensions"]["dim_currency"]["columns"]
    f = next(x for x in r["findings"] if x["table"] == "sap_vbak" and x["column"] == "WAERK")
    assert "2 of 3 filled rows hold a value that is not in ISO 4217" in f["said"] and "nothing mapped" in f["said"]
    # SAP's internal unit ST is not a Rec 20 code: a finding, never translated to C62 or H87
    meins = _col(r, "sap_mara", "MEINS")
    assert meins["verdict"] == "finding" and meins["outside"] == [{"value": "ST", "rows": 4}]
    assert "dim_unit" not in r["dimensions"]


def test_the_verdict_from_values_alone():
    j = code_lists.judge
    assert j("currency", [{"v": "SEK  ", "n": 3}, {"v": "eur", "n": 2}])["verdict"] == "bound"
    assert j("currency", [{"v": "SEK  ", "n": 3}, {"v": "eur", "n": 2}])["normalised_rows"] == 5
    assert j("currency", [{"v": "", "n": 2}, {"v": "SEK", "n": 1}])["outside"] == [{"value": "(blank)", "rows": 2}]
    three = j("country", [{"v": "SWE", "n": 5}, {"v": "NOR", "n": 1}, {"v": "SE", "n": 1}])
    assert three["form"] == "alpha-3" and three["verdict"] == "finding" and three["outside"] == [{"value": "SE", "rows": 1}]
    d = j("date", [{"v": "20261231", "n": 4}, {"v": "00000000", "n": 2}, {"v": 0, "n": 1}, {"v": "2026-02-30", "n": 1}])
    assert d["verdict"] == "finding" and d["outside_rows"] == 4 and d["in_list_rows"] == 4
    assert j("date", [{"v": 20240229, "n": 1}, {"v": "2025-01-31", "n": 1}])["verdict"] == "bound"
    assert j("unit", [])["verdict"] == "no_values"


def test_no_row_values_keeps_the_counts_and_removes_the_values(monkeypatch):
    monkeypatch.setenv("KRUSGRAPH_NO_ROW_VALUES", "1")
    p, ex = _demo(XYZ)
    w = _col(code_lists.count(p, ex, max_items=100), "sap_vbak", "WAERK")
    assert w["outside"] == [{"value": "(value removed)", "rows": 2}] and "XYZ" not in json.dumps(w)


# --------------------------------------------------------------------------------------------- no match at all ----
def _tables(cols, rows):
    s = Schema(schema="dbo")
    s.tables["alpha_orders"] = Table("alpha_orders", [Column("order_id", "int", False)] + cols, ["order_id"], [], schema="dbo")
    return plan(s), lambda sql: rows


def test_a_plan_without_such_columns_gets_nothing_and_no_statement(monkeypatch):
    monkeypatch.setenv(code_lists.SWITCH, "1")
    asked = []
    p, _ = _tables([Column("amount", "decimal(10,2)")], [])
    assert code_lists.columns(p) == [] and code_lists.count(p, lambda sql: asked.append(sql) or []) == {} and asked == []


def test_a_currency_column_with_no_value_in_the_list_is_all_finding():
    p, ex = _tables([Column("currency", "nvarchar"), Column("amount", "decimal(10,2)")],
                    [{"v": "Swedish krona", "n": 7}, {"v": "Euro", "n": 3}])
    r = code_lists.count(p, ex)
    c = _col(r, "alpha_orders", "currency")
    assert c["verdict"] == "finding" and c["in_list_rows"] == 0 and c["outside_rows"] == 10 and r["dimensions"] == {}


def test_too_many_distinct_values_is_not_counted():
    p, ex = _tables([Column("currency", "nvarchar")], [{"v": f"C{i}", "n": 1} for i in range(code_lists.MAX_DISTINCT + 1)])
    c = _col(code_lists.count(p, ex), "alpha_orders", "currency")
    assert c["verdict"] == "not_counted" and "not a code list" in c["why"]


# ------------------------------------------------------------------------------------- the switch and validate ----
def test_off_by_default_validate_is_as_before(monkeypatch):
    monkeypatch.delenv(code_lists.SWITCH, raising=False)
    p, ex = _demo()
    off = evidence.validate(p, ex)
    assert "code_lists" not in off
    monkeypatch.setenv(code_lists.SWITCH, "1")
    on = evidence.validate(p, ex)
    assert on["code_lists"]["rule"] == "C1"
    assert {k: v for k, v in on.items() if k != "code_lists"} == off
    assert evidence.summarize(on, p)["code_lists"]["dimensions"]["dim_currency"]
    assert "code_lists" not in evidence.summarize(off, p)


# --------------------------------------------------------------------------------------------- mixed currencies ----
def _model(monkeypatch, *updates):
    monkeypatch.setenv(code_lists.SWITCH, "1")
    p, ex = _demo(*updates)
    v = evidence.validate(p, ex, max_items=200)
    return semantic_model.draft(p, {"schema": "sap"}, validation=v), v


def test_one_currency_counted_by_c1_keeps_the_plain_sum(monkeypatch):
    d, _ = _model(monkeypatch)
    m = _measure(d, "sap_vbap", "Total NETWR")
    assert m["expression"] == "SUM('sap_vbap'[NETWR])" and "C1 counted sap_vbap.WAERK: 1 ISO 4217 currency" in m["why"]


def test_a_measure_over_two_currencies_gets_no_plain_sum(monkeypatch):
    d, v = _model(monkeypatch, SEK)
    assert _col(v["code_lists"], "sap_vbap", "WAERK")["in_list_distinct"] == 2
    m = _measure(d, "sap_vbap", "Total NETWR")
    assert m["expression"] == "IF(HASONEVALUE('sap_vbap'[WAERK]), SUM('sap_vbap'[NETWR]))"
    assert "2 ISO 4217 currencies" in m["why"] and "is not written" in m["why"]
    assert _measure(d, "sap_vbak", "Total NETWR (sap_vbak)")["expression"] == "SUM('sap_vbak'[NETWR])"   # VBAK: EUR only


def test_a_currency_outside_the_list_gets_no_plain_sum(monkeypatch):
    d, _ = _model(monkeypatch, XYZ)
    m = _measure(d, "sap_vbak", "Total NETWR (sap_vbak)")
    assert m["expression"].startswith("IF(HASONEVALUE('sap_vbak'[WAERK])") and "2 rows outside the list" in m["why"] and "(counted by C1)" in m["why"]


def test_c1_overrides_a_count_that_said_one_value():
    """unit_counts (BL10) of one value, but C1 counted two currencies: the guard stays."""
    p, ex = _demo(SEK)
    v = {"unit_counts": {"sap_vbap.WAERK": 1}, "code_lists": code_lists.count(p, ex, max_items=100)}
    m = _measure(semantic_model.draft(p, {"schema": "sap"}, validation=v), "sap_vbap", "Total NETWR")
    assert m["expression"].startswith("IF(HASONEVALUE(")


def test_gold_views_say_which_column_splits_an_amount():
    p, _ = _demo()
    spec = gold.spec(p, {"schema": "sap"})
    said = code_lists.gold_warnings(spec, p)
    vbap = next(x for x in said if x["table"] == "sap_vbap" and x["column"] == "NETWR")
    assert vbap["split_by"] == ["sap_vbap.WAERK"] and "adds currencies unless it is grouped by that column" in vbap["said"]


def test_the_gold_answer_carries_the_split_only_with_the_switch(monkeypatch):
    from fabric_backend import server
    p, _ = _demo()
    spec = gold.spec(p, {"schema": "sap"})
    info = {"item_name": "Alpha lakehouse", "schema": "sap"}
    monkeypatch.delenv(code_lists.SWITCH, raising=False)
    off = server._gold_answer(p, info, spec, "gold_sap")
    assert "currency_split" not in off
    monkeypatch.setenv(code_lists.SWITCH, "1")
    on = server._gold_answer(p, info, spec, "gold_sap")
    assert on["currency_split"] and {k: v for k, v in on.items() if k != "currency_split"} == off
