"""Round VALUE2 (2 January 2027): "Did we pay an invoice twice?" behind KRUSGRAPH_INVOICE_PAIRS.

What must hold, on the invented company only (plain Python and SQLite, no network, no Spark):
- pairs carry a reason and a status and are never called a verdict; each trap is handled as the page says: instalments,
  payments, down payments, recurring invoices, a reversal, credit memos, a reference written in another way, another
  supplier number, another company code, no reference;
- no reference, name, bank detail or text is read beyond the reference column, and no reference is printed or written;
- the simple list is what row check RC4 counts on the same RBKP rows: built further, not twice;
- the drafted notebook's cells run as written on both shapes; off (the default) the hosted answers are as before;
- the docs page quotes this run, says what is never read, and ends with "measure it yourself" and Monday.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from fabric_backend import counting_examples as X, counting_notebooks as N, infer, invoice_pairs as L, invoice_pairs_core as C
from fabric_backend import invoice_pairs_demo as D
from fabric_backend import pages
from fabric_backend import server as S
from value2_notebook import INFO, run, text

PAGE = "/docs/tutorials/invoice-paid-twice"
ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def r():
    return X.invoice_pairs()


def _inv(number, supplier="S1", reference="R-1", date="2026-05-01", amount=100.0, company="1000", **kw):
    return C.invoice(company, number, "2026", supplier, reference, date, amount, "SEK", kw.pop("cleared", True), **kw)


def _pairs(*docs):
    return C.report(list(docs))


def test_the_five_reasons_and_what_is_not_a_pair():
    assert [p["reason"] for p in _pairs(_inv(1), _inv(2))["pairs"]] == [C.SAME]
    assert [p["reason"] for p in _pairs(_inv(1), _inv(2, company="2000"))["pairs"]] == [C.OTHER_COMPANY]
    assert [p["reason"] for p in _pairs(_inv(1, reference="INV-00123"), _inv(2, reference="inv 123", date="2026-06-09"))["pairs"]] == [C.WRITTEN]
    assert [p["reason"] for p in _pairs(_inv(1), _inv(2, reference=""))["pairs"]] == [C.SAME_DAY]
    assert [p["reason"] for p in _pairs(_inv(1), _inv(2, supplier="S2"))["pairs"]] == [C.OTHER_NUMBER]
    for other in (_inv(2, amount=100.5), _inv(2, reference="R-2", date="2026-05-02"), _inv(2, supplier="S2", date="2026-05-02"),
                  _inv(2, supplier="S2", reference="R-2"), C.invoice("1000", 2, "2026", "S1", "R-1", "2026-05-01", 100.0, "EUR", True)):
        assert _pairs(_inv(1), other)["pairs"] == [], other                        # alike in one thing only: not a pair
    assert C.written("INV-00123") == C.written("inv 123") == "INV123" and C.written("2026/0456") == C.written("20260456") and C.written(" ") == ""
    assert C.written("A100") != C.written("A1")                                    # a zero inside a number is part of it


def test_status_credit_memos_reversals_and_recurring_invoices():
    for a, b, status in ((True, True, "both cleared"), (True, False, "one cleared, one open"), (False, False, "both open"), (None, True, "not known")):
        assert _pairs(_inv(1, cleared=a), _inv(2, cleared=b))["pairs"][0]["status"] == status
    rep = _pairs(_inv(9, cleared=False), _inv(8, cleared=False), _inv(1), _inv(2), _inv(3, amount=5000.0, reference="Z"), _inv(4, amount=5000.0, reference="Z"))
    assert [(p["status"], p["amount"]) for p in rep["pairs"] if p["amount"] == 5000.0 or p["status"] == "both open"][0] == ("both cleared", 5000.0)
    assert rep["pairs"][-1]["status"] == "both open"                               # both cleared first, then the highest amount
    rep = _pairs(_inv(1), _inv(2, reversed=True))
    assert rep["pairs"] == [] and rep["notes"]["reversed"] == 1                    # reversed and entered again: not a pair
    for memo in (_inv(3, reference="CM", credit_memo=True, names="2"), _inv(3, reference="CM", credit_memo=True, clearing="X"),
                 _inv(3, credit_memo=True)):
        rep = _pairs(_inv(1), _inv(2, clearing="X"), memo)
        assert rep["pairs"] == [] and len(rep["credited"]) == 1 and rep["credited"][0]["credited"], memo
    rep = _pairs(_inv(1), _inv(2), _inv(3, reference="CM", credit_memo=True, amount=40.0, names="7"))
    assert len(rep["pairs"]) == 1 and not rep["credited"]                          # a credit memo for something else
    rent = [_inv(k, date=f"2026-{k:02d}-01") for k in range(1, 7)]
    rep = _pairs(*rent)
    assert rep["pairs"] == [] and rep["recurring"][0]["invoices"] == 6 and rep["notes"]["pairs_in_recurring"] == 15 and rep["simple_pairs"] == 15
    rep = _pairs(*rent, _inv(7, date="2026-06-01"))                                # twice in one month is not the rent
    assert len(rep["pairs"]) == 1 and rep["pairs"][0]["days_apart"] == 0 and rep["recurring"][0]["invoices"] == 7
    same = _pairs(_inv(1), _inv(2))
    assert same["same_list"] and "The simple list is enough here" in C.same_list_words(same)


def test_lines_of_one_document_are_one_invoice_and_payments_are_left_out():
    line = lambda n, part, **kw: {"BUKRS": "1000", "BELNR": n, "GJAHR": "2026", "BUZEI": part, "LIFNR": "S1", "XBLNR": kw.pop("ref", "R"),   # noqa: E731
                                  "BLDAT": "20260501", "WAERS": "SEK", "WRBTR": 100.0, "SHKZG": "H", "BLART": "K1", **kw}
    docs, notes = C.sap_items([line("1", "001"), line("1", "002"), line("1", "003")],
                              [line("2", "001", AUGBL="P"), line("P", "001", SHKZG="S", BLART="K9", ref=""), line("3", "001", UMSKZ="A"),
                               line("4", "001", SHKZG="S", BLART="K2", REBZG="2"), line("5", "001", SHKZG="S", BLART="ZZ")],
                              taken_back_types=("K2",))
    by = {d["number"]: d for d in docs}
    assert set(by) == {"1", "2", "4"} and (by["1"]["amount"], by["1"]["lines"], by["1"]["cleared"]) == (300.0, 3, False)
    assert by["2"]["cleared"] and by["4"]["credit_memo"] and by["4"]["names"] == "2"
    assert notes["other_lines"] == 2 and notes["special_lines"] == 1 and notes["instalment_lines"] == 2
    assert notes["sides"] == {"H": {"K1": 5}, "S": {"K9": 1, "K2": 1, "ZZ": 1}}
    assert C.report(docs)["pairs"] == []                                           # three instalments are not three invoices
    docs, _ = C.sap_items([], [line("4", "001", SHKZG="S", BLART="K2", REBZG="2")])
    assert docs[0]["credit_memo"]                                                  # it names an invoice: no type had to be named


def test_every_trap_is_in_the_sample(r):
    n = r["notes"]
    assert (n["invoices"], n["credit_memos"], n["instalments"], n["special_lines"], n["no_reference"]) == (400, 3, 3, 3, 1)
    assert n["other_lines"] == r["mistakes"]["payments"] > 300 and r["mistakes"]["line_pairs"] == 9
    assert r["by_reason"] == {C.SAME: 4, C.OTHER_COMPANY: 1, C.WRITTEN: 3, C.SAME_DAY: 2, C.OTHER_NUMBER: 2}
    assert r["by_status"] == {"both cleared": 8, "one cleared, one open": 3, "both open": 1} and len(r["first"]) == 8
    assert len(r["credited"]) == 3 and len(r["recurring"]) == 2 and n["pairs_in_recurring"] == 132
    assert r["simple_pairs"] == 139 and r["set_aside"] == 135 and len(r["only_rule"]) == 8 and not r["same_list"]
    assert sum(p["blocked"] for p in r["pairs"]) == 1
    assert not any(p["first"]["supplier"] == "400007" for p in r["pairs"])         # a price list: equal amounts, other references and days
    said = " ".join(C.said(r))
    for words in ("payments and the like", "down payments", "instalments", "Recurring invoices", "taken back by a credit memo or a reversal",
                  "A pair is a question, not an answer"):
        assert words in said, words
    for word in ("fraud", "duplicate payment", "paid twice", "suspicious"):
        assert word not in said.lower(), word                                      # pairs to look at, never a verdict


def test_the_simple_list_is_what_row_check_rc4_counts():
    """Built further, not twice: on the same RBKP rows, RC4's count is the number of groups in the notebook's simple list."""
    from fabric_backend import sap_row_checks
    from fabric_backend import dialects
    schema, execute = D.sqlite(shape="rbkp")
    check = {"rule": "RC4", "table": "RBKP", "column": "XBLNR", "by": ["MANDT", "XRECH", "BUKRS", "LIFNR", "XBLNR", "WAERS", "RMWWR"],
             "reversed": "STBLG"}                                                  # RC4's own question, as candidates() words it
    (got,) = execute(sap_row_checks.sql(check, "erp", dialects.of(execute)).replace("[erp].", ""))
    docs, _ = C.sap_invoices(D.sap_tables("rbkp")["RBKP"])
    assert got["hits"] == len(C.simple_groups(docs)) == C.report(docs)["simple_groups"] == 8
    rep = C.report(docs)
    assert rep["notes"]["reversed"] == 1 and {p["status"] for p in rep["pairs"]} == {"not known"}


# ------------------------------------------------------------------------------------------------ the notebook
def _run(shape="items", tables=None, more=""):
    schema, _ = D.sqlite(tables, shape)
    s = L.spec(infer.plan(schema), INFO)
    return run(L.notebook_source(s), tables or D.sap_tables(shape),
               f"AS_OF = {D.AS_OF.isoformat()!r}\nTAKEN_BACK_TYPES = {list(D.TAKEN_BACK_TYPES)!r}\n" + more)


def _references():
    return {x["XBLNR"] for t in D.sap_tables().values() for x in t if len(x["XBLNR"]) >= 5}


def test_the_drafted_notebook_runs_as_written_and_never_shows_a_reference(r):
    ns, said, spark = _run()
    for sentence in C.said(r):
        assert "- " + sentence in said, sentence
    assert len(ns["R"]["pairs"]) == len(r["pairs"]) and L.MONDAY in said and "WRITE_OUTPUT = False: nothing was written" in said
    assert len(spark.asked) == 2 and " JOIN " not in " ".join(spark.asked).upper()
    written = json.dumps([ns["pair_rows"], ns["recurring_rows"]], default=str)
    refs = _references()
    assert len(refs) > 300 and not any(ref in said or ref in written for ref in refs)
    assert len(ns["pair_rows"]) == len(r["pairs"]) + len(r["credited"]) and len(ns["recurring_rows"]) == 2
    asked = " ".join(spark.asked)
    for never in ("NAME1", "SGTXT", "BKTXT", "BANK", "IBAN", "USNAM", "STCEG"):
        assert never not in asked and never not in L.notebook_source(L.spec(infer.plan(D.sqlite()[0]), INFO))
    ns2, said2, spark2 = _run("rbkp")
    assert len(spark2.asked) == 1 and len(ns2["R"]["pairs"]) == 14 and "not known: 14" in said2
    ns3, said3, _ = _run(more="TAKEN_BACK_TYPES = []\n")
    assert "No document type is named as a credit memo or a reversal" in said3 and len(ns3["R"]["credited"]) == 2    # the two that name their invoice
    ns4, _, _ = _run(more="COMPANY_CODES = ['2000']\nFROM_DATE = '2026-01-01'\n")
    assert ns4["R"]["pairs"] == []


def test_the_notebook_stops_on_a_repeated_line_and_on_too_many_rows():
    t = D.sap_tables()
    with pytest.raises(ValueError, match="more than once.*Nothing was compared"):
        _run(tables=dict(t, BSAK=t["BSAK"] + [dict(t["BSIK"][0])]))               # one line in both tables: an old and a new copy
    with pytest.raises(ValueError, match="more than MAX_LINES"):
        _run(more="MAX_LINES = 10\n")
    rb = D.sap_tables("rbkp")
    with pytest.raises(ValueError, match="a\n?.*pair with itself|more than once"):
        _run("rbkp", tables={"RBKP": rb["RBKP"] + [dict(rb["RBKP"][0])]})


def test_the_draft_names_what_is_missing():
    schema, _ = D.sqlite()
    p = infer.plan(schema)
    d = L.draft(p, INFO)
    assert d["analysis"] == "INVOICE_PAIRS" and d["on_monday"] == L.MONDAY and "nothing was created or run" in d["summary"]
    assert "RC4" in L.plan_part(p)["builds_on"] and any("TAKEN_BACK_TYPES" in c for c in d["caveats"])
    with pytest.raises(infer.PlanInputError, match="schema of its own"):
        L.draft(p, INFO, "erp")
    del schema.tables["BSAK"]
    part = L.plan_part(infer.plan(schema))
    assert part["readiness"] == "missing" and any("BSAK" in m for m in part["missing"])
    with pytest.raises(infer.PlanInputError, match="not ready"):
        L.draft(infer.plan(schema), INFO)
    del schema.tables["BSIK"]
    assert L.plan_part(infer.plan(schema))["readiness"] == "missing" and L.find(infer.plan(schema)) is None
    rb, _ = D.sqlite(shape="rbkp")
    assert any("does not say whether an invoice is cleared" in c for c in L.plan_part(infer.plan(rb))["caveats"])


# ------------------------------------------------------------------------------------------------ the switch
def test_off_every_answer_is_as_before_and_on_adds_the_part_and_the_notebook(monkeypatch):
    for m in N._modules():
        monkeypatch.delenv(m.SWITCH, raising=False)
    monkeypatch.setattr(S, "_connected", lambda workspace, source, schema, ctx: D.sqlite())
    monkeypatch.setattr(S, "_source_inputs", lambda workspace, source, schema, keys, confirmed, ctx: (None, dict(INFO)))
    kw = dict(workspace="w", source="erp", schema="erp")
    off_plan = S.analysis_plan(**kw)
    off = json.loads(S.analysis_notebook_draft(analysis="INVOICE_PAIRS", **kw))
    assert L.KEY not in json.loads(off_plan) and off["kind"] == "bad_input" and "the others are planned" in off["error"]
    monkeypatch.setenv(L.SWITCH, "1")
    on_plan = json.loads(S.analysis_plan(**kw))
    part = on_plan.pop(L.KEY)
    assert on_plan == json.loads(off_plan) and part["readiness"] == "ready" and part["uses"] == {"open": "BSIK", "cleared": "BSAK"}
    got = json.loads(S.analysis_notebook_draft(analysis="invoice_pairs", **kw))
    assert got["analysis"] == "INVOICE_PAIRS" and "# Fabric notebook source" in got["notebook"]["content"]
    monkeypatch.delenv(L.SWITCH)
    assert S.analysis_plan(**kw) == off_plan


def test_the_three_switches_are_listed_off_by_default_and_no_tool_description_names_them():
    import default_switches
    assert [m.SWITCH for m in N._modules()] == ["KRUSGRAPH_SUPPLIER_LEAD_TIMES", "KRUSGRAPH_STILL_STOCK", "KRUSGRAPH_INVOICE_PAIRS"]
    switches = (ROOT / "docs" / "SWITCHES.md").read_text(encoding="utf-8")
    for m in N._modules():
        assert m.SWITCH in default_switches.names() and f"| `{m.SWITCH}` |" in switches
        assert m.MONDAY.startswith("On Monday: ") and m.MONDAY.count(".") == 1     # what a person does on Monday, in one sentence
    assert "VALUE2, invoice pairs" in (ROOT / "docs" / "LIVE-TEST.md").read_text(encoding="utf-8")
    for name in ("analysis_plan", "analysis_notebook_draft"):
        low = S.mcp._tool_manager._tools[name].description.lower()
        assert not any(word in low for word in ("invoice_pairs", "still_stock", "lead_times", "supplier", "warehouse", "twice"))


# ------------------------------------------------------------------------------------------------ the page
def test_the_page_says_the_switch_quotes_this_run_and_shows_no_reference(r):
    paths = [p["path"] for p in pages.docs_pages()]
    assert paths.index("/docs/tutorials/what-lies-still") < paths.index(PAGE)
    md, page = pages.docs_page_md(PAGE), text(pages.docs_page_html(PAGE))
    assert "CONCEPT_IP_" not in md and f"`{L.SWITCH}`" in md and "**Behind a switch.**" in md
    template = (pages.HERE / "page_templates" / "DOCS.md").read_text(encoding="utf-8")
    assert set(re.findall(r"\{\{(CONCEPT_IP_\w+)\}\}", template)) == set(X._ip_words())
    for sentence in (C.RULE, C.SIMPLE, C.same_list_words(r), L.MONDAY):
        assert sentence in page, sentence
    for k, p in enumerate(r["pairs"], 1):
        assert f"| {k} | {p['reason']} | {p['status']} | {X._n(p['amount'])} | {p['first']['supplier']} | {p['first']['number']} |" in md
    assert not any(ref in md for ref in _references() - {"INV-00123"}) and md.count("INV-00123") == 0
    for words in ("**No names.**", "**No bank details.**", "**No texts.**", "It is never a verdict", "RC4"):
        assert words in md, words


def test_the_figure_is_drawn_from_the_run_without_purple(r):
    page = pages.docs_page_html(PAGE)
    assert page.count('class="cx-svg v2-svg v2-invoice-pairs"') == 2 and 'id="invoice-pairs-reasons"' in page
    for svg in (X._ip_svg(False), X._ip_svg(True)):
        assert svg.count('class="v2-b"') == 7 + 1 and svg.count('class="v2-a"') == 5 + 1
        assert 'role="img"' in svg and "lav" not in svg and not re.search(r"#[0-9A-Fa-f]{6}", svg)


def test_the_words_keep_to_what_the_code_does_and_the_page_ends_with_measure_it_yourself_and_monday():
    md = pages.docs_page_md(PAGE)
    low = md.lower()
    for word in ("accurate", "accuracy", "proven", "guarantee", "certified", "seamless", "faster", "validated", " verified", "saves", "savings",
                 "not tried", "untested", "not yet tried", "not run", "fraud", "suspicious", "recover", "anomal", "risk score"):
        assert word not in low, word
    assert "not affiliated with sap" in low and "read 2 january 2027" in low
    tail = md.split("#### Measure it yourself, before and after")[1]
    for part in ("**Note today.**", "**Compare in three months.**", "**Other things change", "Krusgraph does not promise", "On Monday:"):
        assert part in tail, part
