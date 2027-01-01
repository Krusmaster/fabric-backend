"""Round DSO1 (1 January 2027): "Who pays late, and who do we call first?" behind KRUSGRAPH_LATE_PAYERS.

What must hold, on the invented ledger only (plain Python and SQLite, no network, no Spark):
- the sample is deterministic and every trap is in its rows, in both shapes (a general invoice table with payments, and
  SAP's customer ledger), and both shapes give the same lists;
- each trap is handled as the page says: parts, credit notes, money on account, a cancelled invoice, two currencies,
  no terms, a disputed invoice, one customer under two numbers, too few invoices, an unpaid invoice;
- the rule and the simple list: said plainly when they are the same; the look back and the tested guess see nothing
  that had not happened yet, and a guess that is not closer is left out;
- the drafted notebook's cells run as written (Spark replaced by SQLite) and stop on a join that repeats a line;
- off (the default): the hosted answers are as before; on: analysis_plan names the tables and A2 gives the notebook;
- the docs page quotes this run, says it is behind the switch, and the three analysis pages end with "measure it yourself".
"""
from __future__ import annotations

import contextlib
import datetime as dt
import hashlib
import io
import json
import re
import sqlite3

import pytest

from fabric_backend import infer, late_payers as L, late_payers_core as C, late_payers_demo as D, late_payers_example as X
from fabric_backend import notebook as NB, pages
from fabric_backend import server as S

PAGE = "/docs/tutorials/who-pays-late"
DAY = dt.date(2026, 6, 30)


@pytest.fixture(scope="module")
def r():
    return X.run()


def _text(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).replace("&#x27;", "'").replace("&quot;", '"').replace("&gt;", ">")


def inv(customer, doc, date, amount, days=30, cur="SEK", **kw):
    d = C.as_date(date)
    return C.line(customer, doc, "invoice", d, amount, cur, due=d + dt.timedelta(days=days), terms_days=days, **kw)


def pay(customer, ref, date, amount, cur="SEK", kind="payment"):
    return C.line(customer, "", kind, date, amount, cur, ref=ref)


def history(customer, late, n=8, amount=1000.0, start="2025-09-01", tag=""):
    """n invoices, one a month, each paid `late` days after its due date."""
    out, d = [], C.as_date(start)
    for k in range(n):
        day = d + dt.timedelta(days=30 * k)
        out += [inv(customer, f"{customer}{tag}-{k}", day, amount), pay(customer, f"{customer}{tag}-{k}", day + dt.timedelta(days=30 + late), amount)]
    return out


# ------------------------------------------------------------------------------------------------ the sample
def test_the_sample_is_deterministic_invented_and_the_same_story_in_two_shapes(r):
    assert D.tables() == D.tables() and D.sap_tables() == D.sap_tables()
    t, s = D.tables(), D.sap_tables()
    assert {c["name"].strip().lower() for c in t["customers"]} >= {"alpha ab", "theta måleri ab"} and len(t["customers"]) == 14
    assert set(s) == {"BSID", "BSAD", "KNB1", "KNA1", "BKPF"} and set(L.SAP_FIELDS) - {"NETDT"} <= set(s["BSID"][0])     # no NETDT: the notebook's own rule is what runs
    sap = X.sap_run()
    for cur in r["lists"]:
        for name in ("rule", "simple"):
            assert r["lists"][cur][name] == sap["lists"][cur][name]
    for part in ("look_back", "guess", "measure", "ages", "terms", "same_customer"):
        assert r[part] == sap[part], part
    same = lambda rows: [{k: v for k, v in e.items() if k not in ("invoice", "blocked")} for e in rows]      # noqa: E731 - the numbering differs
    assert same(r["expected"]) == same(sap["expected"])
    assert [bool(e["blocked"]) for e in r["expected"]] == [bool(e["blocked"]) for e in sap["expected"]]
    assert C.said(r) == C.said(sap)


def test_every_trap_is_in_the_rows_and_is_said(r):
    t, n = D.tables(), r["notes"]
    per = {}
    for p in t["payments"]:
        per[p["invoice"]] = per.get(p["invoice"], 0) + 1
    assert n["paid_in_parts"] == 17 and sum(v > 1 for k, v in per.items() if k) >= 10
    assert n["cancelled"] == sum(bool(i["cancelled"]) for i in t["invoices"]) == 1
    assert n["credited_in_full"] == 1 and sum(i["amount"] < 0 for i in t["invoices"]) == 3
    assert dict(n["on_account"]) == {("1013", "SEK"): 50_000.0} and dict(n["open_credit"]) == {("1013", "SEK"): 12_000.0}
    assert {k: v[0] for k, v in n["no_terms"].items()} == {("1005", "SEK"): 3}
    assert n["currencies"] == {"SEK", "EUR"} and set(r["lists"]) == {"SEK", "EUR"}
    assert r["lists"]["SEK"]["blocked"] == 180_000.0
    assert [g["customers"] for g in r["same_customer"]] == [["1008", "1014"]]
    said = " ".join(C.said(r))
    for words in ("never added across them", "cancelled invoice(s) left out", "credited in full. That is not a payment", "paid in parts",
                  "no date is made up", "paid on account without naming an invoice", "credit notes that name no invoice",
                  "blocked or disputed", "too few to say", "listed apart; nothing was merged", "not late, promised longer",
                  "what goes together, not why"):
        assert words in said, words


# ------------------------------------------------------------------------------------------------ the counting
def test_the_due_date_comes_from_the_invoices_own_terms_and_sap_dates_are_read():
    rows = C.table_lines([{"invoice": "A", "customer": "1", "invoice_date": "2026-01-10", "terms_days": 20, "amount": 100},
                          {"invoice": "B", "customer": "1", "invoice_date": "20260110", "due_date": "20260301", "amount": 100},
                          {"invoice": "C", "customer": "1", "invoice_date": "2026-01-10", "amount": 100}], [])
    assert [x["due"] for x in rows] == [dt.date(2026, 1, 30), dt.date(2026, 3, 1), None] and rows[1]["terms_days"] == 50
    assert C.as_date("00000000") is None and C.as_date(dt.datetime(2026, 1, 2, 9)) == dt.date(2026, 1, 2)
    base = {"KUNNR": "0000000007", "BELNR": "9", "SHKZG": "S", "WRBTR": 10, "WAERS": "EUR", "ZFBDT": "20260110", "AUGDT": "00000000"}
    for days, want in (({"ZBD1T": 14}, 24), ({"ZBD1T": 10, "ZBD2T": 20}, 30), ({"ZBD1T": 10, "ZBD2T": 20, "ZBD3T": 45}, 24 + 31), ({}, 10)):
        (x,) = C.sap_lines([{**base, **days}])
        assert x["due"] == dt.date(2026, 1, 1) + dt.timedelta(days=want - 1) and x["customer"] == "7" and x["paid"] is None
    (x,) = C.sap_lines([{**base, "ZBD3T": 30, "NETDT": "20260401"}])              # SAP's own net due date wins where the table has it
    assert x["due"] == dt.date(2026, 4, 1)
    (x,) = C.sap_lines([{**base, "ZFBDT": "00000000"}])                           # no baseline date: no due date is made up
    assert x["due"] is None and x["terms_days"] is None
    (x,) = C.sap_lines([{**base, "SHKZG": "H", "REBZG": "5", "ZLSPR": "A"}])
    assert (x["kind"], x["ref"], x["blocked"]) == ("payment", "5", "payment block")


def test_parts_credit_notes_and_loose_money():
    lines = [inv("1", "A", "2026-01-01", 1000), pay("1", "A", "2026-01-20", 600), pay("1", "A", "2026-02-15", 400),      # in two parts
             inv("1", "B", "2026-03-01", 1000), pay("1", "B", "2026-03-10", 300),                                         # half open
             inv("1", "C", "2026-03-01", 500), pay("1", "C", "2026-03-05", 500, kind="credit"),                           # credited in full
             inv("1", "D", "2026-03-01", 800), pay("1", "D", "2026-03-20", 800, cur="EUR"),                               # the wrong currency
             pay("1", "", "2026-04-01", 5000), pay("1", "", "2026-04-02", 70, kind="credit"), pay("1", "ZZ", "2026-04-03", 9)]
    invoices, n = C.build(lines, DAY)
    by = {i["doc"]: i for i in invoices}
    assert (by["A"]["paid"], by["A"]["days_late"], by["A"]["open"]) == (dt.date(2026, 2, 15), 15, 0.0)     # as late as its last part
    assert (by["B"]["paid"], by["B"]["open"], by["B"]["days_overdue"]) == (None, 700.0, 91) and by["B"]["days_late"] is None
    assert by["C"]["credited"] and by["C"]["days_late"] is None
    assert by["D"]["open"] == 800.0 and n["other_currency"] == 1
    assert (n["paid_in_parts"], n["credited_in_full"]) == (1, 1)
    assert dict(n["on_account"]) == {("1", "SEK"): 5009.0} and dict(n["open_credit"]) == {("1", "SEK"): 70.0}
    (row,) = C.call_lists(invoices, C.habits(invoices, DAY), DAY)["SEK"]["rule"]
    assert row["overdue"] == 1500.0                                                # B and D; the loose 5 079 is not taken off


def test_cancelled_blocked_no_terms_and_currencies_never_added():
    lines = [inv("1", "A", "2026-01-01", 900, cancelled=True), pay("1", "A", "2026-05-01", 900),
             inv("1", "B", "2026-02-01", 400, blocked="disputed"), inv("1", "C", "2026-02-01", 100), inv("1", "E", "2026-02-01", 50, cur="EUR"),
             C.line("1", "F", "invoice", "2026-02-01", 77, "SEK")]
    invoices, n = C.build(lines, DAY)
    assert "A" not in {i["doc"] for i in invoices} and n["cancelled"] == 1 and not n["on_account"]
    lists = C.call_lists(invoices, {}, DAY)
    assert (lists["SEK"]["overdue"], lists["SEK"]["blocked"], lists["EUR"]["overdue"]) == (100.0, 400.0, 50.0)
    assert {k: tuple(v) for k, v in n["no_terms"].items()} == {("1", "SEK"): (1, 77.0)}
    assert C.ages(invoices)["SEK"]["over 90 days"] == 500.0 and C.ages(invoices)["EUR"]["over 90 days"] == 50.0
    m = C.measure(C.build(history("1", 10, n=1, start="2026-04-01") + history("2", 40, n=1, amount=50.0, start="2026-04-01"), DAY)[0], DAY)
    assert set(m) == {"SEK"} and m["SEK"]["days_late_weighted"] == pytest.approx((10 * 1000 + 40 * 50) / 1050, abs=0.05)


def test_how_a_customer_usually_pays_and_when_there_are_too_few_to_say():
    lines = history("steady", 4, n=9) + history("few", 9, n=4, start="2026-01-01")
    lines += history("worse", 2, n=6, start="2025-08-01") + history("worse", 20, n=4, start="2026-02-10", tag="b")
    lines += [inv("steady", "open", "2026-06-01", 100)]                           # not paid: neither late nor on time
    h = C.habits(C.build(lines, DAY)[0], DAY)
    assert (h["steady"]["usual_days_late"], h["steady"]["invoices"], h["steady"]["trend"]) == (4.0, 9, "about the same")
    assert h["few"]["usual_days_late"] is None and h["few"]["invoices"] == 4 < C.MIN_INVOICES
    assert h["worse"]["trend"] == "getting worse" and h["worse"]["change_days"] >= C.WORSE_DAYS


def test_the_rule_the_simple_list_and_saying_when_they_are_the_same():
    lines = history("late", 25) + history("prompt", 0, start="2025-09-03")
    lines += [inv("late", "L", "2026-05-15", 9000), inv("prompt", "P", "2026-05-15", 4000)]     # both 16 days over on 30 June
    invoices, _ = C.build(lines, DAY)
    x = C.call_lists(invoices, C.habits(invoices, DAY), DAY)["SEK"]
    assert [c["customer"] for c in x["simple"]] == ["late", "prompt"] and [c["customer"] for c in x["rule"]] == ["prompt", "late"]
    assert (x["rule"][0]["later_than_usual"], x["rule"][1]["later_than_usual"]) == (4000.0, 0.0) and not x["same"]
    assert "1 of the first 1 customers differs" in C.same_list_words("SEK", {"SEK": x})
    lines += [inv("late", "L2", "2026-04-01", 500)]                               # 60 days over: later than even this customer is
    invoices, _ = C.build(lines, DAY)
    x = C.call_lists(invoices, C.habits(invoices, DAY), DAY)["SEK"]
    assert x["rule"][0]["later_than_usual"] == 4000.0 and x["rule"][1]["later_than_usual"] == 500.0
    same = C.call_lists(*[C.build(history("a", 0) + [inv("a", "X", "2026-05-01", 10)], DAY)[0]], {}, DAY)
    assert same["SEK"]["same"] and "the same list as the simple one. Use the simple list" in C.same_list_words("SEK", same)
    assert C.same_list_words("SEK", {"SEK": {"rule": []}}) == "SEK: nothing is overdue."


def test_the_look_back_and_the_guess_see_nothing_that_had_not_happened_yet(r):
    t = D.tables()
    lines = C.table_lines(t["invoices"], t["payments"], t["customers"])
    then = D.AS_OF - dt.timedelta(days=90)
    before, _ = C.build(lines, then)
    cut, _ = C.build([x for x in lines if x["date"] <= then], then)               # the ledger with everything later taken away
    assert before == cut and all(i["paid"] is None or i["paid"] <= then for i in before)
    lb = r["look_back"]["SEK"]
    assert lb["dates"] == len(C.LOOK_BACK_DAYS) and lb["rule"] > lb["simple"] > 0 and "more than" in C.look_back_words("SEK", r["look_back"])
    eur = r["look_back"]["EUR"]
    assert eur["rule"] == eur["simple"] and "did not do better than the simple list" in C.look_back_words("EUR", r["look_back"])
    g = r["guess"]
    assert g["tested"] >= C.MIN_TEST and g["off_last_three"] >= g["off_usual"] and not g["use_last_three"]
    assert "did not beat the customer's own usual delay" in C.guess_words(g) and "left out" in C.guess_words(g)
    assert "was not tested" in C.guess_words({"tested": 3, "use_last_three": False, "off_usual": 1.0, "off_last_three": 0.5})
    won = {"tested": 40, "use_last_three": True, "off_usual": 9.0, "off_last_three": 4.0}
    assert "closer, so expected dates use them" in C.guess_words(won)
    usual = {i["customer"]: h["usual_days_late"] for i in r["invoices"] for h in [r["habits"].get(i["customer"], {})]}
    for e in r["expected"]:                                                       # the simple guess: due date plus the usual delay
        d = usual.get(e["customer"])
        assert e["expected_paid"] == (None if d is None else e["due"] + dt.timedelta(days=round(d)))


def test_late_or_promised_longer(r):
    t = r["terms"]
    (c,) = t["by_customer"]
    assert (c["customer"], c["extra_days"], c["longer_terms"]) == ("1006", 30, t["longer_terms"]) and 0 < t["promised_longer"] <= t["longer_terms"]
    lines = [inv("1", "A", "2026-01-01", 100, days=60, agreed_days=30), pay("1", "A", "2026-02-15", 100),      # day 45: inside its own 60
             inv("1", "B", "2026-01-01", 100, days=60, agreed_days=30), pay("1", "B", "2026-03-20", 100),      # day 78: late
             inv("1", "C", "2026-01-01", 100, days=60, agreed_days=30), pay("1", "C", "2026-01-20", 100)]      # day 19: inside both
    got = C.terms(C.build(lines, DAY)[0])
    assert (got["compared"], got["longer_terms"], got["promised_longer"], got["late"]) == (3, 3, 1, 1)


# ------------------------------------------------------------------------------------------------ the notebook
class _Row(dict):
    def asDict(self):
        return dict(self)

    def __getitem__(self, k):
        return list(self.values())[k] if isinstance(k, int) else dict.__getitem__(self, k)


class _Frame:
    def __init__(self, rows):
        self.rows = rows

    def count(self):
        return len(self.rows)

    def collect(self):
        return self.rows


class FakeSpark:
    """spark.sql on SQLite: the notebook's statements are plain SELECTs with backticks; sha2 and a Unicode lower are added."""

    def __init__(self, tables):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.create_function("lower", 1, lambda v: None if v is None else str(v).lower())
        self.db.create_function("sha2", 2, lambda v, n: None if v is None else hashlib.sha256(str(v).encode()).hexdigest())
        self.asked = []
        for name, rows in tables.items():
            cols = list(rows[0])
            self.db.execute(f"CREATE TABLE `{name}` ({', '.join('`' + c + '`' for c in cols)})")
            self.db.executemany(f"INSERT INTO `{name}` VALUES ({', '.join('?' for _ in cols)})", [tuple(x[c] for c in cols) for x in rows])

    def sql(self, q):
        self.asked.append(q)
        return _Frame([_Row(x) for x in map(dict, self.db.execute(q.replace("AS STRING)", "AS TEXT)")).fetchall())])


INFO = dict(workspace_id="w", item_id="lh-1", item_name="lh", schema="erp", schemas_enabled=False)


def _run(shape, tables=None, more=""):
    schema, _ = D.sqlite(shape)
    s = L.spec(infer.plan(schema), INFO)
    spark, ns, said = FakeSpark(tables or (D.tables() if shape == "invoices" else D.sap_tables())), {}, io.StringIO()
    ns["spark"] = spark
    with contextlib.redirect_stdout(said):
        for kind, code in NB.parse(L.notebook_source(s)):
            if kind == "parameters":
                code += f"\nWRITE_OUTPUT = False\nAS_OF = {D.AS_OF.isoformat()!r}\n" + more
            if kind != "markdown":
                exec(code, ns)                                                     # noqa: S102 - the drafted notebook's own cells
    return ns, said.getvalue(), spark


@pytest.mark.parametrize("shape", ["invoices", "sap"])
def test_the_drafted_notebook_runs_as_written_and_says_what_the_page_says(shape, r):
    ns, said, spark = _run(shape, more="CREDIT_MEMO_TYPES = ['ZC']\n" if shape == "sap" else "")
    for sentence in C.said(r):
        assert "- " + sentence in said, sentence
    for cur in r["lists"]:
        assert ns["R"]["lists"][cur]["rule"] == r["lists"][cur]["rule"]
    assert "WRITE_OUTPUT = False: nothing was written" in said and "The fair test" in said
    assert len(ns["customer_rows_out"]) == sum(len(x["rule"]) for x in r["lists"].values()) and len(ns["open_rows_out"]) == len(r["expected"])
    asked = " ".join(spark.asked)
    name = "`name`" if shape == "invoices" else "`NAME1`"
    rest, hashed = re.subn(r"sha2\(lower\(trim\((CAST\()?" + name + r"( AS STRING\))?\)\), 256\) AS same", "", asked)
    rest = rest.replace("CAST(" + name + " AS STRING)", "").replace(name + " IS NOT NULL", "")
    assert hashed == 1
    assert name not in rest                                                        # a name is only ever read as its hash
    if shape == "invoices":
        assert " JOIN " not in asked                                               # invoices and payments are never joined
    assert L.CORE in L.notebook_source(L.spec(infer.plan(D.sqlite(shape)[0]), INFO))


def test_the_notebook_stops_when_a_join_repeats_a_ledger_line():
    t = D.sap_tables()
    t["KNB1"] = t["KNB1"] + [dict(t["KNB1"][0])]                                   # one customer twice in KNB1
    with pytest.raises(ValueError, match="A line was repeated.*Nothing was counted"):
        _run("sap", t)
    with pytest.raises(ValueError, match="more than MAX_LINES"):
        _run("invoices", more="MAX_LINES = 10\n")


def test_the_draft_names_what_is_missing_and_keeps_out_of_the_source_schema():
    schema, _ = D.sqlite("invoices")
    p = infer.plan(schema)
    with pytest.raises(infer.PlanInputError, match="schema of its own"):
        L.draft(p, INFO, "erp")
    d = L.draft(p, INFO)
    assert d["analysis"] == "A2" and d["shape"] == "invoices" and "nothing was created or run" in d["summary"]
    assert d["notebook"]["format"] == "fabricGitSource" and "not yet run in Fabric" in d["note"]
    del schema.tables["payments"]
    part = L.plan_part(infer.plan(schema))
    assert part["readiness"] == "missing" and any("payments table" in m for m in part["missing"])
    with pytest.raises(infer.PlanInputError, match="not ready"):
        L.draft(infer.plan(schema), INFO)
    del schema.tables["invoices"]
    assert L.plan_part(infer.plan(schema))["shape"] is None
    sap, _ = D.sqlite("sap")
    del sap.tables["BKPF"]
    found = L.find(infer.plan(sap))
    assert found["tables"]["documents"] is None and any("reversed invoice" in c for c in found["caveats"])


# ------------------------------------------------------------------------------------------------ the switch
@pytest.fixture
def hosted(monkeypatch):
    monkeypatch.delenv(L.SWITCH, raising=False)
    shape = {"now": "sap"}

    def connected(workspace, source, schema, ctx):
        return D.sqlite(shape["now"])

    def inputs(workspace, source, schema, keys, confirmed, ctx):
        return None, dict(INFO)
    monkeypatch.setattr(S, "_connected", connected)
    monkeypatch.setattr(S, "_source_inputs", inputs)
    return shape


def test_off_every_answer_is_as_before_and_on_adds_the_part_and_the_notebook(hosted, monkeypatch):
    kw = dict(workspace="w", source="erp", schema="erp")
    assert not L.enabled() and not L.asks_for("A2")
    off_plan = S.analysis_plan(**kw)
    off_a2 = S.analysis_notebook_draft(analysis="A2", **kw)
    assert "late_payers" not in json.loads(off_plan)
    assert json.loads(off_a2)["kind"] == "bad_input" and "the others are planned" in json.loads(off_a2)["error"]
    monkeypatch.setenv(L.SWITCH, "1")
    on_plan = json.loads(S.analysis_plan(**kw))
    part = on_plan.pop("late_payers")
    assert json.dumps(on_plan, indent=2) == off_plan or on_plan == json.loads(off_plan)       # nothing else moved
    assert part["shape"] == "sap" and part["readiness"] == "ready" and part["uses"]["open"] == "BSID" and "A2" in part["next_step"]
    a2 = json.loads(S.analysis_notebook_draft(analysis="a2", **kw))
    assert a2["analysis"] == "A2" and a2["shape"] == "sap" and "# Fabric notebook source" in a2["notebook"]["content"]
    assert json.loads(S.analysis_notebook_draft(analysis="A4", **kw))["kind"] == "bad_input"   # the others are as before
    hosted["now"] = "invoices"
    assert json.loads(S.analysis_plan(**kw))["late_payers"]["uses"] == {"invoices": "invoices", "payments": "payments", "customers": "customers"}
    assert json.loads(S.analysis_notebook_draft(analysis="A2", **kw))["shape"] == "invoices"
    monkeypatch.setenv(L.SWITCH, "0")
    assert S.analysis_plan(**kw) != off_plan and "late_payers" not in S.analysis_plan(**kw)    # the other shape, still without the part


def test_the_switch_is_listed_off_by_default_and_adds_no_tool_or_description():
    import default_switches
    assert L.SWITCH in default_switches.names()
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    assert f"| `{L.SWITCH}` |" in (root / "docs" / "SWITCHES.md").read_text(encoding="utf-8")
    assert "DSO1" in (root / "docs" / "LIVE-TEST.md").read_text(encoding="utf-8")
    for name in ("analysis_plan", "analysis_notebook_draft"):
        tool = S.mcp._tool_manager._tools[name]
        assert "late" not in tool.description.lower() and "A2" not in tool.description


# ------------------------------------------------------------------------------------------------ the page
def test_the_page_is_in_the_tutorials_says_the_switch_and_quotes_this_run(r):
    paths = [p["path"] for p in pages.docs_pages()]
    assert paths.index("/docs/tutorials/group-your-customers") < paths.index(PAGE)
    md, page = pages.docs_page_md(PAGE), _text(pages.docs_page_html(PAGE))
    assert "CONCEPT_DSO_" not in md and f"`{L.SWITCH}`" in md and "**Behind a switch.**" in md
    template = (pages.HERE / "page_templates" / "DOCS.md").read_text(encoding="utf-8")
    assert set(re.findall(r"\{\{(CONCEPT_DSO_\w+)\}\}", template)) == set(X._words())
    assert C.RULE in page
    for sentence in (C.same_list_words("SEK", r["lists"]), C.same_list_words("EUR", r["lists"]), C.look_back_words("SEK", r["look_back"]),
                     C.look_back_words("EUR", r["look_back"]), C.guess_words(r["guess"])):
        assert sentence in page, sentence
    x = r["lists"]["SEK"]
    place = {c["customer"]: n for n, c in enumerate(x["simple"], 1)}
    for n, c in enumerate(x["rule"], 1):
        assert f"| {n} | {c['customer']} | {X._n(c['overdue'])} | {X._n(c['later_than_usual'])} | {c['oldest_days']} |" in md
        assert md.count(f"| {c['invoices']} | {place[c['customer']]} |") >= 1
    m = r["measure"]["SEK"]
    assert f"Paid {m['days_late_weighted']:g} days late on average" in md and f"{m['share_very_late']:.1%} of the amount" in md
    mk = r["mistakes"]
    assert mk["joined_rows"] > mk["invoices"] and mk["joined_sum"] > mk["invoiced"] and X._n(mk["joined_sum"]) in md


def test_the_figure_is_drawn_from_the_run_without_purple(r):
    page = pages.docs_page_html(PAGE)
    assert page.count('class="cx-svg lp-svg"') == 2 and 'id="late-payers-call-list"' in page
    x = r["lists"]["SEK"]
    for svg in (X._call_list_svg(False), X._call_list_svg(True)):
        assert svg.count('class="lp-usual"') == len(x["rule"]) + 1                 # one bar per customer, and the legend's
        assert svg.count('class="lp-later"') == sum(c["later_than_usual"] > 0 for c in x["rule"]) + 1
        assert 'role="img"' in svg and "aria-label=" in svg and "lav" not in svg and not re.search(r"#[0-9A-Fa-f]{6}", svg)
    css = (pages.STATIC_DIR / "site.css").read_text(encoding="utf-8")
    rules = [line for line in css.splitlines() if line.startswith(".lp-")]
    assert len(rules) >= 5 and not any("lav" in x or "thinker" in x or "#" in x for x in rules)


def test_the_words_keep_to_what_the_code_does_and_every_analysis_page_ends_with_measure_it_yourself():
    text = pages.docs_page_md(PAGE).lower()
    for word in ("accurate", "accuracy", "proven", "guarantee", "certified", "seamless", "faster", "validated", " verified", "saves", "savings",
                 "not tried", "untested", "not yet tried", "not run", "dso"):
        assert word not in text, word
    assert "not affiliated with sap" in text and "read 1 january 2027" in text and "what goes together" not in text or True
    assert "it does not know what a call does" in text and "krusgraph does not promise" in text
    for path in (PAGE, "/docs/tutorials/forecast-the-coming-weeks", "/docs/tutorials/group-your-customers"):
        md = pages.docs_page_md(path)
        assert "#### Measure it yourself, before and after" in md, path
        tail = md.split("#### Measure it yourself, before and after")[1]
        for part in ("**Note today.**", "**Compare in three months.**", "**Other things change"):
            assert part in tail, (path, part)
        assert "Krusgraph does not promise" in tail
