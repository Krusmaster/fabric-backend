"""Round VALUE2 (2 January 2027): "Do our suppliers deliver when they say?" behind KRUSGRAPH_SUPPLIER_LEAD_TIMES.

What must hold, on the invented company only (plain Python and SQLite, no network, no Spark):
- the sample is deterministic and every trap is in its rows; each is handled as the page says: several receipts per
  line, parts, a cancelled receipt, a return, several schedule lines, lines never received (shown, and in the count as
  late), a changed promised date, services without a receipt, a deleted line, a closed line, invoices in the history;
- the simple count stands beside the rule, and the notebook says so plainly when the two give the same order;
- the drafted notebook's cells run as written (Spark replaced by SQLite), join nothing, and stop on a repeated order;
- off (the default): the hosted answers are as before; on: analysis_plan names the tables and LEAD_TIMES gives the notebook;
- the docs page quotes this run, says it is behind the switch, and ends with "measure it yourself" and what to do on Monday.
"""
from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

import pytest

from fabric_backend import counting_examples as X, counting_notebooks as N, infer, lead_times as L, lead_times_core as C, lead_times_demo as D
from fabric_backend import pages
from fabric_backend import server as S
from value2_notebook import INFO, run, text

PAGE = "/docs/tutorials/do-suppliers-deliver-on-time"
DAY = dt.date(2026, 6, 30)
ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def r():
    return X.lead_times()


def _one(receipts, schedule=None, today=DAY, **item):
    orders = [C.order_line("PO1", "10", "S1", "M1", "1000", "2026-01-01", item.pop("quantity", 100), **item)]
    sched = [C.schedule_line("PO1", "10", str(n), d, q) for n, (d, q) in enumerate(schedule or [("2026-02-01", 100)], 1)]
    moves = [C.receipt("PO1", "10", d, q, taken_back=q < 0, movement=m) if q > 0 else C.receipt("PO1", "10", d, -q, taken_back=True, movement=m)
             for d, q, m in receipts]
    return C.build(orders, sched, moves, today)


def test_the_sample_is_deterministic_and_invented():
    a, b = D.sap_tables(), D.sap_tables()
    assert a == b and set(a) == {"EKKO", "EKPO", "EKET", "EKBE"}
    assert {h["LIFNR"] for h in a["EKKO"]} == {s[0].zfill(10) for s in D.SUPPLIERS}
    assert not any("NAME" in c for t in a.values() for c in t[0])                  # no names anywhere in the sample
    assert all(re.fullmatch(r"\d{8}", h["BEDAT"]) for h in a["EKKO"])              # dates as SAP's text


def test_every_trap_is_in_the_rows_and_is_said(r):
    n, t = r["notes"], D.sap_tables()
    for key in ("deleted", "no_receipt_expected", "items_with_several_receipts", "items_with_several_schedule_lines", "cancelled_receipts",
                "returns", "closed_short", "closed_without_receipt", "no_schedule_line", "changed_dates", "items_over_delivered"):
        assert n[key] >= 1, key
    assert r["mistakes"]["not_receipts"] == sum(h["VGABE"] != "1" for h in t["EKBE"]) > 0
    assert sum(i["LOEKZ"] != "" for i in t["EKPO"]) == n["deleted"] and sum(i["WEPOS"] == "" for i in t["EKPO"]) == n["no_receipt_expected"]
    said = " ".join(C.said(r))
    for words in ("marked deleted", "expect no goods receipt", "more than one delivery", "more than one schedule line", "Cancelled goods receipts",
                  "Returns to the supplier", "closed with less", "closed with nothing received", "without a schedule line", "two different dates",
                  "Leaving them out would flatter the supplier", "too few to say"):
        assert words in said, words
    assert r["all"]["overdue"] == len(r["overdue"]) >= 7 and r["all"]["partly_received"] >= 1
    assert all(o["status"] == "overdue" and o["overdue_days"] > 0 for o in r["overdue"])


def test_a_line_counts_from_the_day_the_whole_quantity_was_there():
    rows, notes = _one([("2026-01-20", 30, "101"), ("2026-02-10", 70, "101")])
    (x,) = rows
    assert (x["status"], x["first"], x["complete"]) == ("received", dt.date(2026, 1, 20), dt.date(2026, 2, 10))
    assert (x["lead_days"], x["days_late"], x["first_days_late"], x["receipts"]) == (40, 9, -12, 2)      # late, and "on time" the simple way
    assert notes["items_with_several_receipts"] == 1


def test_a_cancelled_receipt_is_not_a_delivery_and_a_return_keeps_the_day():
    (x,), notes = _one([("2026-01-25", 100, "101"), ("2026-01-26", -100, "102"), ("2026-02-20", 100, "101")])
    assert x["complete"] == dt.date(2026, 2, 20) and x["days_late"] == 19 and notes["cancelled_receipts"] == 1
    assert x["first_any"] == dt.date(2026, 1, 25) and x["first_days_late"] == -7   # the simple count still sees the receipt that was undone
    (x,), notes = _one([("2026-01-25", 100, "101"), ("2026-02-05", -40, "122")])
    assert x["complete"] == dt.date(2026, 1, 25) and x["received"] == 100 and notes["returns"] == 1 and not notes.get("cancelled_receipts")
    (x,), notes = _one([("2026-01-25", 100, "101"), ("2026-01-28", -40, "102")])   # a part was cancelled: the line is not complete
    assert x["status"] == "not due yet" or x["complete"] is None
    assert x["received"] == 60


def test_never_received_is_shown_and_counts_as_late():
    rows, notes = _one([], today=dt.date(2026, 3, 1))
    (x,) = rows
    assert x["status"] == "overdue" and x["overdue_days"] == 28 and x["first_days_late"] is None
    rep = C.report(rows, notes, dt.date(2026, 3, 1))
    assert rep["all"]["lines"] == 1 and rep["all"]["share_on_time"] == 0.0 and rep["all"]["simple_lines"] == 0      # the simple count cannot see it
    assert rep["overdue"] == rows
    (x,), _ = _one([], today=dt.date(2026, 1, 15))
    assert x["status"] == "not due yet"                                            # not late before its date
    (x,), _ = _one([("2026-01-20", 30, "101")], today=dt.date(2026, 3, 1))
    assert x["status"] == "overdue" and x["received"] == 30                        # partly received and past its date: still late


def test_schedule_lines_are_counted_one_by_one_and_filled_in_date_order():
    rows, notes = _one([("2026-02-01", 50, "101"), ("2026-02-20", 50, "101"), ("2026-03-10", 50, "101")], quantity=150,
                       schedule=[("2026-02-01", 50), ("2026-02-15", 50), ("2026-03-01", 50)])
    assert [x["days_late"] for x in rows] == [0, 5, 9] and notes["items_with_several_schedule_lines"] == 1
    assert [x["lead_days"] for x in rows] == [31, 50, 68]


def test_closed_deleted_services_and_lines_without_a_schedule_line():
    (x,), notes = _one([("2026-01-30", 80, "101")], closed=True)
    assert x["status"] == "closed short" and x["complete"] == dt.date(2026, 1, 30) and notes["closed_short"] == 1
    (x,), notes = _one([], closed=True, today=dt.date(2026, 6, 1))
    assert x["status"] == "closed without receipt" and x["overdue_days"] is None
    assert C.report([x], notes, dt.date(2026, 6, 1))["all"]["lines"] == 0          # neither late nor on time
    rows, notes = _one([], deleted=True)
    assert rows == [] and notes["deleted"] == 1
    rows, notes = _one([], expects_receipt=False)
    assert rows == [] and notes["no_receipt_expected"] == 1
    rows, notes = C.build([C.order_line("PO1", "10", "S1", category="9", ordered="2026-01-01", quantity=1)], [], [], DAY, no_receipt_categories=("9",))
    assert rows == [] and notes["no_receipt_expected"] == 1
    rows, notes = C.build([C.order_line("PO1", "10", "S1", ordered="2026-01-01", quantity=10)], [], [C.receipt("PO1", "10", "2026-01-11", 10)], DAY)
    assert rows[0]["lead_days"] == 10 and rows[0]["days_late"] is None and notes["no_schedule_line"] == 1


def test_sap_rows_are_read_by_their_fields_and_invoices_are_not_receipts():
    head = [{"EBELN": "1", "LIFNR": "S1", "BEDAT": "20260101", "AEDAT": "20260103"}]
    items = [{"EBELN": "1", "EBELP": "10", "MATNR": "M", "WERKS": "1000", "MENGE": 5.0, "LOEKZ": "", "ELIKZ": "", "WEPOS": "X"},
             {"EBELN": "9", "EBELP": "10", "MENGE": 1.0}]
    orders, orphans = C.sap_orders(head, items)
    assert orphans == 1 and orders[0]["ordered"] == dt.date(2026, 1, 1) and orders[0]["expects_receipt"]
    assert C.sap_orders(head, items, order_date="AEDAT")[0][0]["ordered"] == dt.date(2026, 1, 3)
    moves, other = C.sap_receipts([{"EBELN": "1", "EBELP": "10", "VGABE": "1", "SHKZG": "S", "BWART": "101", "BUDAT": "20260110", "MENGE": 5.0},
                                   {"EBELN": "1", "EBELP": "10", "VGABE": "1", "SHKZG": "H", "BWART": "102", "BUDAT": "20260111", "MENGE": 5.0},
                                   {"EBELN": "1", "EBELP": "10", "VGABE": "2", "SHKZG": "S", "BUDAT": "20260120", "MENGE": 5.0}])
    assert other == 1 and [m["taken_back"] for m in moves] == [False, True]
    assert C.as_date("00000000") is None and C.as_date("2026-02-30") is None


def test_the_rule_the_simple_count_and_saying_when_they_are_the_same(r):
    by = {s["supplier"].lstrip("0"): s for s in r["suppliers"]}
    assert by["300003"]["share_on_time"] == 0 and by["300003"]["simple_share_on_time"] > 0.8        # parts: flattered by the first receipt
    assert by["300004"]["simple_share_on_time"] == 1.0 and by["300004"]["share_on_time"] < 0.8 and by["300004"]["overdue"] == 7
    assert by["300002"]["days_to"] - by["300002"]["days_from"] < by["300005"]["days_to"] - by["300005"]["days_from"]   # steady against wide
    assert not by["300006"]["enough"] and by["300006"] in r["few"] and by["300006"] not in r["rule"]
    assert all(s["simple_share_on_time"] >= s["share_on_time"] for s in r["rule"])                 # the simple count never says less
    assert not r["same_order"] and "hold another supplier" in C.same_list_words(r)
    whole = [C.order_line(f"P{k}", "10", f"S{k % 2}", ordered="2026-01-01", quantity=10) for k in range(12)]
    sched = [C.schedule_line(f"P{k}", "10", "1", "2026-02-01", 10) for k in range(12)]
    moves = [C.receipt(f"P{k}", "10", "2026-02-03" if k % 2 else "2026-01-30", 10) for k in range(12)]
    same = C.report(*C.build(whole, sched, moves, DAY), DAY)
    assert same["same_order"] and "The simple count is enough here" in C.same_list_words(same)
    assert C.middle_half([1, 2, 3, 4, 5, 6, 7, 8]) == (2.5, 6.5) and C.middle_half([4]) == (4, 4)


def test_two_dates_are_both_counted_and_the_promise_can_be_the_statistical_one(r):
    t = r["two_dates"]
    assert t["on_time_by_statistical"] < t["on_time_by_delivery"] and r["notes"]["changed_dates"] > 10
    orders = [C.order_line("P", "10", "S", ordered="2026-01-01", quantity=10)]
    sched = [C.schedule_line("P", "10", "1", "2026-02-10", 10, statistical="2026-02-01")]
    moves = [C.receipt("P", "10", "2026-02-08", 10)]
    assert C.build(orders, sched, moves, DAY)[0][0]["days_late"] == -2
    assert C.build(orders, sched, moves, DAY, promise="statistical")[0][0]["days_late"] == 7


# ------------------------------------------------------------------------------------------------ the notebook
def _run(tables=None, more=""):
    schema, _ = D.sqlite(tables)
    s = L.spec(infer.plan(schema), INFO)
    return run(L.notebook_source(s), tables or D.sap_tables(), f"AS_OF = {D.AS_OF.isoformat()!r}\n" + more)


def test_the_drafted_notebook_runs_as_written_and_says_what_the_page_says(r):
    ns, said, spark = _run()
    for sentence in C.said(r):
        assert "- " + sentence in said, sentence
    assert ns["R"]["rule"] == r["rule"] and ns["R"]["overdue"] == r["overdue"]
    assert "WRITE_OUTPUT = False: nothing was written" in said and "The fair test" in said and L.MONDAY in said
    assert len(ns["supplier_rows"]) == len(r["suppliers"]) and len(ns["open_rows"]) == len(r["overdue"]) and len(ns["item_rows"]) == len(r["items"])
    asked = " ".join(spark.asked)
    assert len(spark.asked) == 4 and " JOIN " not in asked.upper()                 # four tables, each once, nothing joined
    assert L.CORE in L.notebook_source(L.spec(infer.plan(D.sqlite()[0]), INFO))
    ns2, said2, _ = _run(more='PROMISE = "statistical"\n')
    assert ns2["R"]["all"]["on_time"] < ns["R"]["all"]["on_time"]


def test_the_notebook_stops_on_a_repeated_order_and_on_too_many_rows():
    t = D.sap_tables()
    t["EKKO"] = t["EKKO"] + [dict(t["EKKO"][0])]
    with pytest.raises(ValueError, match="more than once.*Nothing was counted"):
        _run(t)
    with pytest.raises(ValueError, match="more than MAX_LINES"):
        _run(more="MAX_LINES = 10\n")


def test_the_draft_names_what_is_missing_and_keeps_out_of_the_source_schema():
    schema, _ = D.sqlite()
    p = infer.plan(schema)
    with pytest.raises(infer.PlanInputError, match="schema of its own"):
        L.draft(p, INFO, "erp")
    d = L.draft(p, INFO)
    assert d["analysis"] == "LEAD_TIMES" and "nothing was created or run" in d["summary"] and d["on_monday"] == L.MONDAY
    assert d["notebook"]["format"] == "fabricGitSource" and "not yet run in Fabric" in d["note"]
    del schema.tables["EKET"]
    found = L.find(infer.plan(schema))
    assert not found["missing"] and any("no promised date is known" in c for c in found["caveats"])
    ns, said, _ = run(L.notebook_source(L.spec(infer.plan(schema), INFO)), {k: v for k, v in D.sap_tables().items() if k != "EKET"},
                      f"AS_OF = {D.AS_OF.isoformat()!r}\n")
    assert ns["R"]["all"]["lines"] == 0 and ns["R"]["all"]["days_counted"] > 100   # days, but no on time or late
    del schema.tables["EKBE"]
    part = L.plan_part(infer.plan(schema))
    assert part["readiness"] == "missing" and any("EKBE" in m for m in part["missing"])
    with pytest.raises(infer.PlanInputError, match="not ready"):
        L.draft(infer.plan(schema), INFO)
    for name in ("EKKO", "EKPO"):
        del schema.tables[name]
    assert L.plan_part(infer.plan(schema))["readiness"] == "missing" and "uses" not in L.plan_part(infer.plan(schema))


# ------------------------------------------------------------------------------------------------ the switch
@pytest.fixture
def hosted(monkeypatch):
    for m in N._modules():
        monkeypatch.delenv(m.SWITCH, raising=False)
    monkeypatch.setattr(S, "_connected", lambda workspace, source, schema, ctx: D.sqlite())
    monkeypatch.setattr(S, "_source_inputs", lambda workspace, source, schema, keys, confirmed, ctx: (None, dict(INFO)))


def test_off_every_answer_is_as_before_and_on_adds_the_part_and_the_notebook(hosted, monkeypatch):
    kw = dict(workspace="w", source="erp", schema="erp")
    assert not L.enabled() and N.plan_parts(None) == {} and N.draft("LEAD_TIMES", None, {}) is None
    off_plan = S.analysis_plan(**kw)
    off = json.loads(S.analysis_notebook_draft(analysis="LEAD_TIMES", **kw))
    assert L.KEY not in json.loads(off_plan)
    assert off["kind"] == "bad_input" and "the others are planned" in off["error"]
    monkeypatch.setenv(L.SWITCH, "1")
    on_plan = json.loads(S.analysis_plan(**kw))
    part = on_plan.pop(L.KEY)
    assert on_plan == json.loads(off_plan)                                         # nothing else moved
    assert part["readiness"] == "ready" and part["uses"] == {"headers": "EKKO", "items": "EKPO", "schedule": "EKET", "history": "EKBE"}
    assert "LEAD_TIMES" in part["next_step"] and part["on_monday"] == L.MONDAY
    got = json.loads(S.analysis_notebook_draft(analysis="lead_times", **kw))
    assert got["analysis"] == "LEAD_TIMES" and "# Fabric notebook source" in got["notebook"]["content"]
    assert json.loads(S.analysis_notebook_draft(analysis="A4", **kw))["kind"] == "bad_input"   # the others are as before
    monkeypatch.setenv(L.SWITCH, "0")
    assert S.analysis_plan(**kw) == off_plan


def test_the_switch_is_listed_off_by_default_and_adds_no_tool_or_description():
    import default_switches
    assert L.SWITCH in default_switches.names()
    assert f"| `{L.SWITCH}` |" in (ROOT / "docs" / "SWITCHES.md").read_text(encoding="utf-8")
    assert "VALUE2" in (ROOT / "docs" / "LIVE-TEST.md").read_text(encoding="utf-8")
    for name in ("analysis_plan", "analysis_notebook_draft"):
        tool = S.mcp._tool_manager._tools[name]
        assert "supplier" not in tool.description.lower() and "LEAD_TIMES" not in tool.description


# ------------------------------------------------------------------------------------------------ the page
def test_the_page_is_in_the_tutorials_says_the_switch_and_quotes_this_run(r):
    paths = [p["path"] for p in pages.docs_pages()]
    assert paths.index("/docs/tutorials/who-pays-late") < paths.index(PAGE)
    md, page = pages.docs_page_md(PAGE), text(pages.docs_page_html(PAGE))
    assert "CONCEPT_LT_" not in md and f"`{L.SWITCH}`" in md and "**Behind a switch.**" in md
    template = (pages.HERE / "page_templates" / "DOCS.md").read_text(encoding="utf-8")
    assert set(re.findall(r"\{\{(CONCEPT_LT_\w+)\}\}", template)) == set(X._lt_words())
    for sentence in (C.RULE, C.SIMPLE, C.same_list_words(r), C.flatter_words(r), L.MONDAY):
        assert sentence in page, sentence
    place = {s["supplier"]: n for n, s in enumerate(r["simple"], 1)}
    for n, s in enumerate(r["rule"], 1):
        assert f"| {n} | {s['supplier'].lstrip('0')} | {s['lines']} | {s['on_time']} | {s['overdue']} | {s['share_on_time']:.0%} |" in md
        assert f"| {s['simple_share_on_time']:.0%} | {place[s['supplier']]} |" in md
    m, mk = r["measure"], r["mistakes"]
    assert f"Of the {m['lines']} schedule lines promised in the last {C.MEASURE_MONTHS} months" in md.replace("\n", " ")
    assert mk["joined_rows"] > mk["items"] and mk["joined_ordered"] > mk["ordered"] and X._n(mk["joined_ordered"]) in md


def test_the_figure_is_drawn_from_the_run_without_purple(r):
    page = pages.docs_page_html(PAGE)
    assert page.count('class="cx-svg v2-svg v2-lead-times"') == 2 and 'id="lead-times-on-time"' in page
    for svg in (X._lt_svg(False), X._lt_svg(True)):
        assert svg.count('class="v2-b"') == len(r["rule"]) + 1                     # one outline per supplier, and the legend's
        assert svg.count('class="v2-a"') == sum(s["share_on_time"] > 0 for s in r["rule"]) + 1
        assert 'role="img"' in svg and "aria-label=" in svg and "lav" not in svg and not re.search(r"#[0-9A-Fa-f]{6}", svg)
    css = (pages.STATIC_DIR / "site.css").read_text(encoding="utf-8")
    rules = [line for line in css.splitlines() if line.startswith(".v2-")]
    assert len(rules) >= 5 and not any("lav" in x or "thinker" in x or "#" in x for x in rules)


def test_the_words_keep_to_what_the_code_does_and_the_page_ends_with_measure_it_yourself_and_monday():
    md = pages.docs_page_md(PAGE)
    low = md.lower()
    for word in ("accurate", "accuracy", "proven", "guarantee", "certified", "seamless", "faster", "validated", " verified", "saves", "savings",
                 "not tried", "untested", "not yet tried", "not run", "optimi", "forecasts the", "predict"):
        assert word not in low, word
    assert "not affiliated with sap" in low and "read 2 january 2027" in low and "it forecasts nothing" in low
    assert "it is not a check of reorder points" in low
    tail = md.split("#### Measure it yourself, before and after")[1]
    for part in ("**Note today.**", "**Compare in three months.**", "**Other things change", "Krusgraph does not promise", "On Monday:"):
        assert part in tail, part
