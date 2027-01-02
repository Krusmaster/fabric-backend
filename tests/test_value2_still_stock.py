"""Round VALUE2 (2 January 2027): "What lies still in the warehouse?" behind KRUSGRAPH_STILL_STOCK (with KRUSGRAPH_SAP_MODULES).

What must hold, on the invented company only (plain Python and SQLite, no network, no Spark):
- every trap is in the rows and is handled as the page says: the sign of a movement, the unit of entry, the price unit,
  cancelled issues, transfers between plants and storage locations, a receipt of an unused item, scrapping, new items,
  spare parts the person names, a history that starts after the stock was built, an item without a price (shown);
- the simple list stands beside the rule, and the notebook says so plainly when the two name the same items;
- the drafted notebook's cells run as written on SAP ERP's and on SAP S/4HANA's tables and give the same answer;
- off (the default): the hosted answers are as before; on: analysis_plan names the tables and STILL_STOCK gives the notebook;
- the docs page quotes this run, never speaks of optimising stock, and ends with "measure it yourself" and Monday.
"""
from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

import pytest

from fabric_backend import counting_examples as X, counting_notebooks as N, infer, pages, still_stock as L, still_stock_core as C
from fabric_backend import server as S
from fabric_backend import still_stock_demo as D
from value2_notebook import INFO, run, text

PAGE = "/docs/tutorials/what-lies-still"
DAY = dt.date(2026, 11, 30)
ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def r():
    return X.still_stock()


@pytest.fixture
def modules(monkeypatch):
    monkeypatch.setenv(L.MODULES, "1")


def _m(day, qty, adds, type, material="M", plant="P", **kw):
    return C.movement(material, plant, day, qty, adds, type, **kw)


def _status(moves, stock=10.0, **kw):
    rows, notes = C.build([_m("2025-06-01", 1, True, "561", material="OTHER")] + moves, {("M", "P"): stock}, {("M", "P"): (2.0, "")}, DAY, **kw)
    return rows[0], notes


def test_the_sample_is_deterministic_and_the_two_shapes_hold_the_same_movements():
    assert D.sap_tables() == D.sap_tables()
    ecc, s4 = D.sap_tables("ecc"), D.sap_tables("s4")
    assert set(ecc) == {"MKPF", "MSEG", "MARD", "MBEW"} and set(s4) == {"MATDOC", "MARD", "MBEW"}
    assert len(ecc["MSEG"]) == sum(m["RECORD_TYPE"] == "MDOC" for m in s4["MATDOC"]) < len(s4["MATDOC"])
    a = C.sap_movements(ecc["MSEG"], headers=ecc["MKPF"])[0]
    b, notes = C.sap_movements(s4["MATDOC"])
    assert notes["not_document_lines"] == 3
    strip = lambda ms: [{k: v for k, v in m.items() if k not in ("cancelled", "reversal")} for m in ms]          # noqa: E731
    assert strip(a) == strip(b) and all(m["cancelled"] is None for m in a) and sum(m["cancelled"] for m in b) == 2


def test_use_is_not_a_transfer_a_receipt_a_scrapping_or_a_cancelled_issue():
    old = _m("2026-03-01", 5, False, "261")
    x, _ = _status([old])
    assert (x["status"], x["days_since_use"], x["simple_still"], x["value"]) == ("still", 274, True, 20.0)
    for later, kind in ((_m("2026-11-10", 5, False, "301"), "transfer"), (_m("2026-11-10", 5, True, "311"), "transfer"),
                        (_m("2026-11-10", 5, True, "101"), "receipt"), (_m("2026-11-10", 5, False, "551"), "scrap")):
        x, _ = _status([old, later])
        assert (x["status"], x["simple_still"], x["last_movement_kind"]) == ("still", False, kind), kind
    x, notes = _status([old, _m("2026-11-10", 7, False, "201"), _m("2026-11-11", 7, True, "202")])
    assert x["status"] == "still" and x["last_use"] == dt.date(2026, 3, 1) and notes["cancelled_uses"] == 1
    x, notes = _status([old, _m("2026-11-10", 7, False, "201", cancelled=True, reversal=False),
                        _m("2026-11-11", 7, True, "202", cancelled=False, reversal=True)])        # the table says so itself
    assert x["status"] == "still" and notes["cancelled_uses"] == 1
    x, _ = _status([old, _m("2026-11-10", 7, False, "201")])
    assert x["status"] == "in use" and x["days_since_use"] == 20
    x, _ = _status([old, _m("2026-11-10", 7, False, "Z99")])                       # a type nobody named: read by its direction
    assert x["status"] == "in use"
    x, _ = _status([old, _m("2026-11-10", 7, False, "Z99")], transfers=C.TRANSFERS + ("Z99",))
    assert x["status"] == "still"
    _, notes = _status([_m("2026-11-11", 7, True, "202")])
    assert notes["reversals_without_original"] == 1


def test_new_items_expected_items_and_a_history_that_starts_late():
    x, _ = _status([_m("2026-10-20", 10, True, "101")])
    assert x["status"] == "new" and not x["simple_still"]
    x, _ = _status([_m("2026-03-01", 5, False, "261")], expected=("M",))
    assert x["status"] == "expected to lie still"
    x, notes = _status([])                                                         # stock, and no movement in the history read
    assert x["status"] == "still" and x["days_since_use"] is None and x["at_least_days"] == 547 and x["never_used_in_history"]
    assert not x["history_explains_stock"] and notes["stock_not_explained"] == 1
    rows, notes = C.build([_m("2026-09-01", 1, True, "561", material="OTHER")], {("M", "P"): 5.0}, {}, DAY)
    assert rows[0]["status"] == "cannot say" and rows[0]["value"] is None and notes["no_price"] == 1      # 90 days of history: too short
    assert any("less than 180 days" in s for s in C.said(C.report(rows, notes, DAY)))
    moves = [_m("2026-01-01", 9, True, "561", plant="A"), _m("2026-02-01", 1, False, "261", plant="A"),
             _m("2026-11-01", 4, False, "301", plant="A"), _m("2026-11-01", 4, True, "301", plant="B")]
    rows, notes = C.build([_m("2025-06-01", 1, True, "561", material="OTHER")] + moves, {("M", "A"): 4.0, ("M", "B"): 4.0}, {}, DAY)
    assert [(x["plant"], x["status"], x["days_since_use"]) for x in rows] == [("A", "still", 302), ("B", "still", 302)]
    assert notes["moved_in"] == 1                                                  # it came by a transfer: not new, and not used


def test_stock_is_added_over_storage_locations_and_the_price_is_divided_by_its_unit():
    stock = C.sap_stock([{"MATNR": "M", "WERKS": "P", "LGORT": "1", "LABST": 5.0, "SPEME": 2.0}, {"MATNR": "M", "WERKS": "P", "LGORT": "2", "LABST": 3.0}])
    assert stock == {("M", "P"): 10.0}
    prices = C.sap_prices([{"MATNR": "A", "BWKEY": "P", "BWTAR": "", "VPRSV": "S", "STPRS": 250.0, "VERPR": 9.0, "PEINH": 100.0},
                           {"MATNR": "B", "BWKEY": "P", "BWTAR": "", "VPRSV": "V", "STPRS": 9.0, "VERPR": 40.0, "PEINH": 1.0},
                           {"MATNR": "C", "BWKEY": "P", "BWTAR": "", "VPRSV": "", "LBKUM": 4.0, "SALK3": 10.0},
                           {"MATNR": "D", "BWKEY": "P", "BWTAR": "X", "VPRSV": "S", "STPRS": 1.0, "PEINH": 1.0},
                           {"MATNR": "D", "BWKEY": "P", "BWTAR": "Y", "VPRSV": "S", "STPRS": 2.0, "PEINH": 1.0},
                           {"MATNR": "E", "BWKEY": "P", "BWTAR": "", "VPRSV": "S", "STPRS": 7.0, "PEINH": 1.0},
                           {"MATNR": "E", "BWKEY": "P", "BWTAR": "X", "VPRSV": "S", "STPRS": 99.0, "PEINH": 1.0}])
    assert [prices[(m, "P")][0] for m in "ABCDE"] == [2.5, 40.0, 2.5, None, 7.0] and "several valuation types" in prices[("D", "P")][1]
    rows, _ = C.build([_m("2026-01-01", 1, True, "561")], {("M", "P"): 10.0}, {("M", "AREA"): (3.0, "")}, DAY, area_of={"P": "AREA"})
    assert rows[0]["value"] == 30.0
    rows, notes = C.build([], {("M", "P"): 0.0, ("N", "P"): -2.0}, {}, DAY)
    assert rows == [] and notes["no_stock"] == 1 and notes["negative_stock"] == 1


def test_every_trap_is_in_the_sample_and_the_two_lists_are_compared(r):
    n, by = r["notes"], {(x["material"], x["plant"]): x for x in r["rows"]}
    assert n["cancelled_uses"] == 2 and n["stock_not_explained"] == 3 and n["no_price"] == 1 and n["no_stock"] == 1 and n["moved_in"] == 3
    assert n["types"]["Z61"] == {"use": n["types"]["Z61"]["use"]} and n["types"]["301"] == {"transfer": 6}
    for key, status, simple in ((("B-01", "2000"), "still", True), (("C-01", "1000"), "still", False), (("C-01", "2000"), "still", False),
                                (("C-04", "1000"), "still", False), (("D-01", "2000"), "still", False), (("E-01", "1000"), "still", False),
                                (("F-01", "2000"), "still", False), (("N-01", "2000"), "new", False),
                                (("SP-02", "1000"), "expected to lie still", True), (("H-01", "2000"), "still", True), (("A-01", "2000"), "in use", False)):
        assert (by[key]["status"], by[key]["simple_still"]) == (status, simple), key
    assert by[("X-02", "1000")]["value"] is None and by[("X-02", "1000")] in r["still"]      # no price: shown, not dropped
    assert by[("X-01", "1000")]["price"] == 10.0                                   # the row for the whole item, not a valuation type's
    assert by[("B-02", "1000")]["stock"] == 260                                    # blocked stock lies there too
    assert r["hidden_by"] == {"transfer": 8, "receipt": 3, "reversal": 2, "scrap": 2} and not r["same_list"]
    assert {x["material"] for x in r["simple_only"]} == set(D.EXPECTED_STILL)
    for p in r["plants"]:
        assert p["still_items"] == p["simple_items"] - p["expected_items"] + p["hidden_items"]
    mk = r["mistakes"]
    assert mk["joined_stock"] > mk["stock"] and mk["unsigned"] > mk["signed"] and mk["value_without_unit"] > mk["value"] and mk["entered"] < mk["base"]
    same = C.report(*C.build([_m("2025-06-01", 9, True, "561"), _m("2026-03-01", 5, False, "261")], {("M", "P"): 4.0}, {}, DAY), DAY)
    assert same["same_list"] and "The simple list is enough here" in C.same_list_words(same)


# ------------------------------------------------------------------------------------------------ the notebook
def _run(variant="ecc", tables=None, more=""):
    schema, _ = D.sqlite(tables, variant)
    s = L.spec(infer.plan(schema), INFO)
    return run(L.notebook_source(s), tables or D.sap_tables(variant),
               f"AS_OF = {D.AS_OF.isoformat()!r}\nEXPECTED_STILL = {list(D.EXPECTED_STILL)!r}\n" + more)


def test_the_drafted_notebook_runs_as_written_on_both_shapes_and_says_what_the_page_says(r, modules):
    ns, said, spark = _run()
    for sentence in C.said(r):
        assert "- " + sentence in said, sentence
    assert ns["R"]["still"] == r["still"] and "Z61 use" in said and L.MONDAY in said and "The fair test" in said
    assert "WRITE_OUTPUT = False: nothing was written" in said and len(ns["item_rows"]) == len(r["rows"]) and len(ns["plant_rows"]) == 2
    assert len(spark.asked) == 4 and " JOIN " not in " ".join(spark.asked).upper()
    ns4, said4, spark4 = _run("s4")
    assert ns4["R"]["still"] == r["still"] and ns4["R"]["plants"] == r["plants"] and len(spark4.asked) == 3
    assert "RECORD_TYPE is not MDOC), left out: 3." in said4
    ns5, _, _ = _run(more="DAYS_STILL = 300\n")
    assert 0 < len(ns5["R"]["still"]) < len(r["still"])


def test_the_notebook_stops_on_a_repeated_stock_row_an_empty_stock_table_and_too_many_rows(modules):
    t = D.sap_tables()
    with pytest.raises(ValueError, match="more than once.*Nothing was counted"):
        _run(tables=dict(t, MARD=t["MARD"] + [dict(t["MARD"][0])]))
    empty = dict(t, MARD=[dict(x, LABST=0.0, SPEME=0.0) for x in t["MARD"]])
    with pytest.raises(ValueError, match="holds no stock in any row.*STOCK_FROM"):
        _run(tables=empty)
    ns, said, _ = _run(tables=empty, more='STOCK_FROM = "movements"\n')
    assert "It is the stock only when the history is complete" in said and ns["R"]["notes"].get("stock_not_explained", 0) == 0
    with pytest.raises(ValueError, match="more than one client"):
        _run(tables=dict(t, MARD=t["MARD"] + [dict(t["MARD"][0], MANDT="200")]))
    with pytest.raises(ValueError, match="more than MAX_LINES"):
        _run(more="MAX_LINES = 10\n")


def test_the_draft_names_what_is_missing_and_needs_the_modules_switch(monkeypatch):
    monkeypatch.delenv(L.MODULES, raising=False)
    schema, _ = D.sqlite()
    part = L.plan_part(infer.plan(schema))                                         # the pack does not know the tables without the switch
    assert part["readiness"] == "missing" and L.MODULES in part["needs_switch"]
    with pytest.raises(infer.PlanInputError, match=L.MODULES):
        L.draft(infer.plan(schema), INFO)
    monkeypatch.setenv(L.MODULES, "1")
    p = infer.plan(schema)
    d = L.draft(p, INFO)
    assert d["analysis"] == "STILL_STOCK" and d["on_monday"] == L.MONDAY and "nothing was created or run" in d["summary"]
    assert any("does not say which lines were cancelled" in c for c in d["caveats"])
    with pytest.raises(infer.PlanInputError, match="schema of its own"):
        L.draft(p, INFO, "dbo")
    del schema.tables["MBEW"]
    assert any("every value is unknown" in c for c in L.find(infer.plan(schema))["caveats"])
    del schema.tables["MKPF"]
    part = L.plan_part(infer.plan(schema))
    assert part["readiness"] == "missing" and any("MKPF" in m for m in part["missing"])
    del schema.tables["MARD"]
    assert any("MARD" in m for m in L.plan_part(infer.plan(schema))["missing"])


# ------------------------------------------------------------------------------------------------ the switch
def test_off_every_answer_is_as_before_and_on_adds_the_part_and_the_notebook(monkeypatch, modules):
    for m in N._modules():
        monkeypatch.delenv(m.SWITCH, raising=False)
    monkeypatch.setattr(S, "_connected", lambda workspace, source, schema, ctx: D.sqlite())
    monkeypatch.setattr(S, "_source_inputs", lambda workspace, source, schema, keys, confirmed, ctx: (None, dict(INFO)))
    kw = dict(workspace="w", source="erp", schema="erp")
    off_plan = S.analysis_plan(**kw)
    off = json.loads(S.analysis_notebook_draft(analysis="STILL_STOCK", **kw))
    assert L.KEY not in json.loads(off_plan) and off["kind"] == "bad_input" and "the others are planned" in off["error"]
    monkeypatch.setenv(L.SWITCH, "1")
    on_plan = json.loads(S.analysis_plan(**kw))
    part = on_plan.pop(L.KEY)
    assert on_plan == json.loads(off_plan)                                         # nothing else moved
    assert part["readiness"] == "ready" and part["uses"] == {"movements": "MSEG", "headers": "MKPF", "stock": "MARD", "prices": "MBEW"}
    got = json.loads(S.analysis_notebook_draft(analysis="still_stock", **kw))
    assert got["analysis"] == "STILL_STOCK" and "# Fabric notebook source" in got["notebook"]["content"]
    monkeypatch.delenv(L.SWITCH)
    assert S.analysis_plan(**kw) == off_plan


def test_the_switch_is_listed_off_by_default():
    import default_switches
    assert L.SWITCH in default_switches.names()
    assert f"| `{L.SWITCH}` |" in (ROOT / "docs" / "SWITCHES.md").read_text(encoding="utf-8")
    assert "VALUE2, still stock" in (ROOT / "docs" / "LIVE-TEST.md").read_text(encoding="utf-8")


# ------------------------------------------------------------------------------------------------ the page
def test_the_page_says_the_switches_and_quotes_this_run(r):
    paths = [p["path"] for p in pages.docs_pages()]
    assert paths.index("/docs/tutorials/do-suppliers-deliver-on-time") < paths.index(PAGE)
    md, page = pages.docs_page_md(PAGE), text(pages.docs_page_html(PAGE))
    assert "CONCEPT_ST_" not in md and f"`{L.SWITCH}`" in md and f"`{L.MODULES}`" in md and "**Behind two switches.**" in md
    template = (pages.HERE / "page_templates" / "DOCS.md").read_text(encoding="utf-8")
    assert set(re.findall(r"\{\{(CONCEPT_ST_\w+)\}\}", template)) == set(X._st_words())
    for sentence in (C.RULE, C.SIMPLE, C.same_list_words(r), L.MONDAY):
        assert sentence in page, sentence
    for x in r["still"]:
        if x["plant"] == r["plants"][0]["plant"]:
            assert f"| {x['plant']} | {x['material']} | {x['stock']:g} |" in md
    for p in r["plants"]:
        assert f"| {p['plant']} | {p['items']} | {X._n(p['value'])} | {p['still_items']} | {X._n(p['still_value'])} |" in md
    assert X._n(r["mistakes"]["value_without_unit"]) in md and X._n(r["mistakes"]["joined_stock"]) in md


def test_the_figure_is_drawn_from_the_run_without_purple(r):
    page = pages.docs_page_html(PAGE)
    assert page.count('class="cx-svg v2-svg v2-still-stock"') == 2 and 'id="still-stock-items"' in page
    mine = [x for x in r["still"] if x["plant"] == r["plants"][0]["plant"] and x["value"] is not None]
    for svg in (X._st_svg(False), X._st_svg(True)):
        assert svg.count('class="v2-b"') == len(mine) + 1 and svg.count('class="v2-a"') == sum(x["simple_still"] for x in mine) + 1
        assert 'role="img"' in svg and "lav" not in svg and not re.search(r"#[0-9A-Fa-f]{6}", svg)


def test_the_words_keep_to_what_the_code_does_and_the_page_ends_with_measure_it_yourself_and_monday():
    md = pages.docs_page_md(PAGE)
    low = md.lower()
    for word in ("accurate", "accuracy", "proven", "guarantee", "certified", "seamless", "faster", "validated", " verified", "saves", "savings",
                 "not tried", "untested", "not yet tried", "not run", "optimi", "predict", "dead stock", "obsolete", "excess"):
        assert word not in low, word
    assert "not affiliated with sap" in low and "it forecasts nothing" in low and "it is not a check of reorder points" in low
    tail = md.split("#### Measure it yourself, before and after")[1]
    for part in ("**Note today.**", "**Compare in three months.**", "**Other things change", "Krusgraph does not promise", "On Monday:"):
        assert part in tail, part
