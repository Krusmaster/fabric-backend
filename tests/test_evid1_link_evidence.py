"""EVID1: joins observed in views as evidence for a link, and one trail per link (KRUSGRAPH_LINK_EVIDENCE, off by default).

Everything here runs on invented rows in SQLite; the view definitions are text that is parsed, never run by the engine.
"""
from __future__ import annotations

import datetime
import json
import sqlite3

import pytest

from fabric_backend import evidence, graphs, link_evidence as L, link_evidence_demo as D, multi_system_demo, propose
from fabric_backend import sap_sample, seed, server, sql_sums, views
from fabric_backend.dialects import TSQL, sqlite_sql
from fabric_backend.infer import plan as make_plan
from fabric_backend.schema import Schema

TRAIL_KEYS = ["link", "question", "state", "speaks_for", "speaks_against", "not_examined", "would_settle_it"]
STATES = {"use and rows agree", "use and rows agree after a conversion", "use and rows disagree", "used, not counted",
          "named, not counted", "rows agree, no view uses it", "rows disagree, no view uses it"}


def _hosted(monkeypatch, schema, execute, name, tool="suggest_relationships", on=True, **kw) -> str:
    if on:
        monkeypatch.setenv(L.ENV, "1")
    else:
        monkeypatch.delenv(L.ENV, raising=False)
    monkeypatch.setattr(server, "_connected", lambda workspace, source, schema_, ctx, **k: (schema, execute))
    return getattr(server, tool)(workspace="w", source="s", schema=name, **kw)


def _demo(monkeypatch, tool="suggest_relationships", on=True, **kw):
    s, ex = D.sqlite()
    return json.loads(_hosted(monkeypatch, s, ex, D.SCHEMA, tool, on, **kw)), ex


def _with_definitions(execute, rows):
    def run(sql):
        if sql in (sql_sums.DEFINITIONS_SQL, sql_sums.DEFINITIONS_SQL_INFO):
            return rows
        return execute(sql)
    return run


def _link(e: dict) -> tuple:
    return (e["source"], list(e["source_cols"]), e["target"], list(e["target_cols"]))


def _simple(tables: dict[str, list[str]], schema: str = "s") -> Schema:
    return Schema.from_information_schema([(schema, t, c, "int", i) for t, cols in tables.items() for i, c in enumerate(cols, 1)],
                                          schema=schema)


# ------------------------------------------------------------------ off: as before ------------------------------------

def test_off_nothing_is_read_and_the_answers_are_the_ones_without_the_part(monkeypatch):
    for tool, kw in (("suggest_relationships", {}), ("validate_plan", {}), ("validate_plan", {"detail": "full"})):
        s, ex = D.sqlite()
        with monkeypatch.context() as m:
            for f in ("suggest", "validate", "observe", "links", "count", "trail"):
                m.setattr(L, f, lambda *a, **k: (_ for _ in ()).throw(AssertionError("link_evidence called with the switch off")))
            off = _hosted(m, s, ex, D.SCHEMA, tool, on=False, **kw)
        assert ex.definition_reads == 0 and "link_evidence" not in off and '"trail"' not in off
        s, ex = D.sqlite()
        on = json.loads(_hosted(monkeypatch, s, ex, D.SCHEMA, tool, on=True, **kw))
        assert ex.definition_reads == 1
        block = on.pop("link_evidence")
        assert block["views"]["found"] == 10
        if tool == "suggest_relationships":
            assert on["summary"].startswith(json.loads(off)["summary"] + "; ")
            on["summary"] = json.loads(off)["summary"]
            for c in on["candidates"]:
                c.pop("trail", None)
        assert json.dumps(on, indent=2, default=str) == off              # the rest of the answer: the same bytes


def test_the_switch_reads_only_the_words_that_turn_a_switch_on():
    assert not L.on({}) and not L.on({L.ENV: "0"}) and not L.on({L.ENV: ""}) and not L.on({L.ENV: "off"})
    assert all(L.on({L.ENV: v}) for v in ("1", "true", "YES", " on "))


# ------------------------------------------------------------------ what the views join --------------------------------

def test_the_joins_of_the_demo_views_are_read_through_aliases_a_cte_a_nested_view_and_odd_names():
    s, _ = D.sqlite()
    r = L.observe(make_plan(s), D.views())
    got = {(o["view"], o["a"], o["b"], tuple(o["pairs"])) for o in r["observations"]}
    assert got == {
        ("rpt.v_order_lines", "erp.auftrag_pos", "erp.auftrag", (("auf_id", "auf_id"),)),
        ("rpt.v_order_lines", "erp.auftrag", "erp.debitor", (("deb", "deb_no"),)),
        ("rpt.v_order_lines", "erp.auftrag_pos", "erp.artikel", (("art", "art_no"),)),
        ("rpt.v_stock_moves", "erp.lager_bew", "erp.auftrag_pos", (("auf", "auf_id"), ("pos", "pos_nr"))),
        ("rpt.v_customer_360", "crm.kunder", "erp.debitor", (("kund_nr", "crm_ref"),)),
        ("rpt.v_customer_360", "crm.kunder", "crm.kontakter", (("kund_nr", "kund_ref"),)),
        ("rpt.v_customer_360", "crm.kunder", "crm.koder", (("segment_kod", "kod"),)),
        ("rpt.v_customer_360", "crm.kunder", "crm.säljare", (("Säljare Nr #", "Nr #"),)),
        ("rpt.v_invoices", "bill.invoice_head", "erp.debitor", (("payer", "deb_no"),)),
        ("rpt.v_invoices", "bill.invoice_head", "erp.auftrag", (("order_ref", "auf_id"),)),
        ("rpt.v_invoice_rows", "bill.invoice_row", "bill.invoice_head", (("inv_no", "inv_no"),)),
        ("rpt.v_invoice_rows", "bill.invoice_row", "erp.artikel", (("item", "art_no"),)),
        ("rpt.v_invoice_customer", "bill.invoice_head", "erp.debitor", (("customer_id", "deb_no"),)),
        ("rpt.v_orders_by_customer", "erp.auftrag", "crm.kunder", (("deb", "kund_nr"),)),
    }
    by = {(o["view"], o["b"]): o for o in r["observations"]}
    assert by[("rpt.v_stock_moves", "erp.auftrag_pos")]["through"] == ["a CTE or derived table"]
    assert by[("rpt.v_invoice_rows", "bill.invoice_head")]["through"] == ["the view rpt.v_invoices"]
    assert by[("rpt.v_invoices", "erp.debitor")]["conversion"] == ["CAST"]
    assert by[("rpt.v_customer_360", "crm.koder")]["condition_on"] == ["crm.koder.typ"]
    assert "condition_on" not in by[("rpt.v_invoices", "erp.auftrag")]    # WHERE h.total > 0 is no condition of the join


def test_what_could_not_be_read_is_counted_and_named():
    s, _ = D.sqlite()
    r = L.observe(make_plan(s), D.views())
    assert r["views"] == {"found": 10, "read": 8, "with_joins": 7, "could_not_be_read": 2, "not_reached": 0, "partly_read": 1}
    assert r["could_not_be_read"] == [
        {"view": "rpt.v_sales_pivot", "reason": "PIVOT in FROM", "line": 3},
        {"view": "rpt.v_margins", "reason": "the definition is not available (encrypted, or no permission to see it)", "line": None}]
    assert r["partly_read"] == [{"view": "rpt.v_orders_by_week", "line": None,
                                 "reason": "1 join condition(s) on a computed column or on a table outside the plan"}]
    assert r["outside_the_plan"] == {"ext.kalender": 1}


def test_no_literal_comment_or_sql_text_of_a_view_is_in_any_answer(monkeypatch):
    for tool in ("suggest_relationships", "validate_plan"):
        s, ex = D.sqlite()
        text = _hosted(monkeypatch, s, ex, D.SCHEMA, tool, detail="full") if tool == "validate_plan" else _hosted(monkeypatch, s, ex, D.SCHEMA, tool)
        block = json.dumps(json.loads(text)["link_evidence"], ensure_ascii=False)
        for secret in ("'SEG'", "SEG", "one row per customer", "CREATE VIEW", "LEFT JOIN", "h.payer", "AS int", "A-001", "total > 0", "GROUP BY"):
            assert secret not in block, secret
        for statement in ex.statements:                                   # and nothing of a view goes into a statement
            assert "'SEG'" not in statement and "rpt." not in statement and "CAST(h.payer" not in statement


def test_a_parser_message_never_carries_a_literal_of_the_text():
    p = make_plan(_simple({"a": ["id", "x"], "b": ["id", "a_id"]}))
    r = L.observe(p, texts={"q1": "SELECT * FROM a JOIN 'hunter2' ON a.id = 1", "q2": "SELECT 4711 FROM a UNION 'hunter2'"})
    assert r["views"]["could_not_be_read"] == 2 and "hunter2" not in json.dumps(r) and "4711" not in json.dumps(r)
    assert all("?" in u["reason"] for u in r["could_not_be_read"])


def test_the_limits_and_the_things_that_are_never_read():
    p = make_plan(_simple({"a": ["id", "x"], "b": ["id", "a_id"]}))
    ok = "CREATE VIEW s.v{} AS SELECT a.x FROM s.a JOIN s.b ON b.a_id = a.id"
    rows = [("s", "v1", ok.format(1)),
            ("s", "long", ok.format("l") + " /*" + "x" * L.MAX_CHARS + "*/"),
            ("s", "dyn", "CREATE VIEW s.dyn AS SELECT * FROM s.a WHERE EXISTS (SELECT 1 FROM OPENROWSET(BULK 'f', SINGLE_BLOB) q)"),
            ("s", "cut", "CREATE VIEW s.cut AS SELECT a.x FROM s.a WHERE a.x = 'never ends"),
            ("s", "or_", "CREATE VIEW s.or_ AS SELECT a.x FROM s.a JOIN s.b ON b.a_id = a.id OR b.id = a.x"),
            ("s", "apply", "CREATE VIEW s.apply AS SELECT a.x FROM s.a CROSS APPLY (SELECT TOP 1 * FROM s.b WHERE b.a_id = a.id) q"),
            ("s", "proc", "CREATE PROCEDURE s.p AS SELECT 1"),
            ("s", "gone", None)]
    r = L.observe(p, rows)
    reasons = {u["view"]: u["reason"] for u in r["could_not_be_read"]}
    assert set(reasons) == {"s.long", "s.dyn", "s.cut", "s.apply", "s.proc", "s.gone"}
    assert reasons["s.long"].startswith("the definition is longer than") and "OPENROWSET" in reasons["s.dyn"]
    assert reasons["s.cut"] == "the definition ends inside a string" and reasons["s.apply"] == "APPLY in FROM"
    assert r["partly_read"] == [{"view": "s.or_", "reason": "a join condition with OR", "line": 1}]
    assert [o["view"] for o in r["observations"]] == ["s.v1"]
    # the INFORMATION_SCHEMA read cuts a definition at 4000 characters: such a one is not read
    padded = ok.format(2) + " " * (sql_sums.INFO_LIMIT - len(ok.format(2)))
    r = L.observe(p, [("s", "v2", padded)], read_with=sql_sums.DEFINITIONS_SQL_INFO)
    assert r["views"]["could_not_be_read"] == 1 and "first 4000 characters" in r["could_not_be_read"][0]["reason"]
    # more views than one call reads, and a call that runs out of time: counted as not reached
    many = [("s", f"v{i}", ok.format(i)) for i in range(L.MAX_VIEWS + 7)]
    assert L.observe(p, many)["views"]["not_reached"] == 7
    ticks = iter(range(0, 10_000, 2))
    late = L.observe(p, many[:10], clock=lambda: next(ticks))
    assert late["views"]["read"] == 2 and late["views"]["not_reached"] == 8
    # a template is not rendered, so it is not read
    r = L.observe(p, texts={"model.sql": "SELECT * FROM {{ ref('a') }} a JOIN {{ ref('b') }} b ON b.a_id = a.id"})
    assert r["could_not_be_read"] == [{"view": "model.sql", "reason": "a template ({{ ... }}) that is not rendered here", "line": None}]


def test_sql_text_a_caller_hands_in_subqueries_unions_stars_and_names_that_are_not_certain():
    p = make_plan(_simple({"orders": ["id", "cust", "rep"], "people": ["id", "boss"], "regions": ["id", "p"]}))
    texts = {
        "exists": "SELECT o.id FROM s.orders o WHERE EXISTS (SELECT 1 FROM s.people p WHERE p.id = o.cust)",
        "star": "SELECT * FROM (SELECT * FROM s.orders) x JOIN s.people pp ON pp.id = x.rep",
        "union": "SELECT u.k FROM (SELECT cust AS k FROM s.orders UNION ALL SELECT rep FROM s.orders) u JOIN s.people p ON p.id = u.k",
        "self": "SELECT e.id FROM s.people e JOIN s.people m ON e.boss = m.id",
        "same": "SELECT a.id FROM s.people a JOIN s.people b ON a.id = b.id",
        "elsewhere": "SELECT o.id FROM otherdb.s.orders o JOIN s.people p ON p.id = o.cust",
        "equals": "SELECT k = o.cust, o.id FROM s.orders o",
        "comma": "SELECT 1 FROM s.orders o, s.regions r WHERE r.id = o.cust AND r.p = 3",
        "agg": "SELECT 1 FROM (SELECT MAX(cust) AS c FROM s.orders) m JOIN s.people p ON p.id = m.c",
    }
    r = L.observe(p, texts=texts)
    got = {(o["view"], o["a"], o["b"], tuple(o["pairs"])) for o in r["observations"]}
    assert got == {("exists", "people", "orders", (("id", "cust"),)),
                   ("star", "orders", "people", (("rep", "id"),)),
                   ("self", "people", "people", (("boss", "id"),)),
                   ("same", "people", "people", (("id", "id"),)),
                   ("comma", "orders", "regions", (("cust", "id"),))}
    assert r["outside_the_plan"] == {"otherdb.s.orders": 1}               # a three-part name may be another database
    assert {x["view"] for x in r["partly_read"]} == {"union", "elsewhere", "agg"}   # branches that differ, and a MAX: computed
    found = L.links(p, r)
    assert [_link(x) for x in found if x["source"] == x["target"]] == [("people", ["boss"], "people", ["id"])]   # not id = id
    comma = next(o for o in r["observations"] if o["view"] == "comma")
    assert comma["condition_on"] == ["regions.p"]


def test_a_view_that_reads_itself_or_goes_too_deep_is_not_followed():
    p = make_plan(_simple({"a": ["id", "x"], "b": ["id", "a_id"]}))
    rows = [("s", "loop", "CREATE VIEW s.loop AS SELECT l.id FROM s.loop l JOIN s.b ON b.a_id = l.id"),
            ("s", "far", f"CREATE VIEW s.far AS SELECT 1 AS n FROM s.d{L.MAX_DEPTH + 1} v JOIN s.b ON b.a_id = v.id"),
            ("s", "near", f"CREATE VIEW s.near AS SELECT 1 AS n FROM s.d{L.MAX_DEPTH - 2} v JOIN s.b ON b.a_id = v.id")]
    chain = [("s", f"d{i}", f"CREATE VIEW s.d{i} AS SELECT id FROM s.{'a' if i == 0 else f'd{i - 1}'}") for i in range(L.MAX_DEPTH + 2)]
    r = L.observe(p, rows + chain[::-1])                                  # the deepest first: nothing is remembered to help
    assert [(o["view"], o["a"], o["b"]) for o in r["observations"]] == [("s.near", "a", "b")]
    assert {x["view"] for x in r["partly_read"]} == {"s.loop", "s.far"}


# ------------------------------------------------------------------ candidates, counted --------------------------------

def test_the_hosted_tool_proposes_what_names_do_not_find_and_says_when_use_and_rows_disagree(monkeypatch):
    on, ex = _demo(monkeypatch)
    block = on["link_evidence"]
    by = {c["trail"]["link"]: c for c in block["candidates"]}
    agree = {k for k, c in by.items() if c["state"] == "use and rows agree"}
    assert agree == {"bill.invoice_head.order_ref -> erp.auftrag.auf_id", "bill.invoice_row.inv_no -> bill.invoice_head.inv_no",
                     "bill.invoice_row.item -> erp.artikel.art_no", "crm.kontakter.kund_ref -> crm.kunder.kund_nr",
                     "erp.auftrag.deb -> erp.debitor.deb_no", "erp.auftrag_pos.art -> erp.artikel.art_no",
                     "erp.debitor.crm_ref -> crm.kunder.kund_nr", "erp.lager_bew.auf + pos -> erp.auftrag_pos.auf_id + pos_nr"}
    for k in agree:                                                       # only these carry the entry a person can pass on
        assert by[k]["confirmed"] == {x: by[k][x] for x in ("source", "source_cols", "target", "target_cols")}
        assert by[k]["trail"]["speaks_for"][0].startswith("Used in 1 view: rpt.")
    assert all("confirmed" not in c for k, c in by.items() if k not in agree)
    assert by["bill.invoice_head.order_ref -> erp.auftrag.auf_id"]["across"] == ["bill", "erp"]
    assert "across" not in by["erp.auftrag.deb -> erp.debitor.deb_no"]
    assert {c["trail"]["link"]: c["state"] for c in block["candidates"] if c["state"] != "use and rows agree"} == {
        "bill.invoice_head.payer -> erp.debitor.deb_no": "use and rows agree after a conversion",
        "bill.invoice_head.customer_id -> erp.debitor.deb_no": "use and rows disagree",
        "crm.kunder.segment_kod -> crm.koder.kod": "use and rows disagree",
        "erp.auftrag.deb -> crm.kunder.kund_nr": "use and rows disagree"}
    assert [x["link"] for x in block["already_in_the_plan"]] == ["crm.kunder.Säljare Nr # -> crm.säljare.Nr #",
                                                                 "erp.auftrag_pos.auf_id -> erp.auftrag.auf_id"]
    assert "12 join(s) observed in views that the plan does not have, 8 of them agreeing with the rows" in on["summary"]
    assert block["counting_statements"] == 2 * 12 + 12 + 1               # two key counts and one link count each, one recount
    assert block["counting_statements"] <= 4 * len(block["candidates"])


def test_the_traps(monkeypatch):
    on, _ = _demo(monkeypatch)
    by = {c["trail"]["link"]: c["trail"] for c in on["link_evidence"]["candidates"]}
    # a view that joins wrongly, and the other view that joins the same column rightly
    wrong = by["erp.auftrag.deb -> crm.kunder.kund_nr"]
    assert wrong["speaks_against"][0] == "Counted in the rows: 300 of 300 rows of erp.auftrag with a value in deb find no row in crm.kunder."
    assert "rpt.v_order_lines joins the same column to another table" in wrong["speaks_against"][1] and "all 300 rows find a row" in wrong["speaks_against"][1]
    assert wrong["would_settle_it"].startswith("The rows support the other join (rpt.v_order_lines), not this one")
    right = by["erp.auftrag.deb -> erp.debitor.deb_no"]
    assert right["state"] == "use and rows agree" and "there 300 of 300 rows find nothing" in right["speaks_against"][0]
    assert right["would_settle_it"].startswith("The rows support this join and not the other one (rpt.v_orders_by_customer)")
    # two views that disagree; a name that looks right and is wrong
    friend = by["bill.invoice_head.customer_id -> erp.debitor.deb_no"]
    assert friend["state"] == "use and rows disagree" and "124 of 250 rows" in friend["speaks_against"][0]
    assert "rpt.v_invoices joins the same two tables on other columns" in friend["speaks_against"][1]
    # a conversion and leading zeros
    payer = by["bill.invoice_head.payer -> erp.debitor.deb_no"]
    assert payer["speaks_against"][:2] == [
        "Counted in the rows: 250 of 250 rows of bill.invoice_head with a value in payer find no row in erp.debitor.",
        "The view compares the values through CAST; the count compares them as they are stored."]
    assert "After the values are trimmed, upper case, leading zeros removed, all 250 rows find a row." in payer["speaks_for"]
    assert "Whether erp.debitor.deb_no is still unique once the leading zeros are removed." in payer["not_examined"]
    assert payer["would_settle_it"].startswith("Store bill.invoice_head.payer and erp.debitor.deb_no the same way")
    # a join that only holds with a filter: the list table is the target, it is not unique, and the trail says why
    seg = by["crm.kunder.segment_kod -> crm.koder.kod"]
    assert any(x.startswith("crm.koder.kod is not unique (5 row(s) repeat a value)") for x in seg["speaks_against"])
    assert "In the view the join comes with a condition on crm.koder.typ; the count was made without it." in seg["speaks_against"]
    assert seg["would_settle_it"].startswith("Ask whether crm.koder holds several lists in one table")
    # the same name in two systems, every value found, and still not the link: the view's own join speaks against it
    named = {c["trail"]["link"]: c["trail"] for c in on["candidates"] if "trail" in c}
    old = named["erp.debitor.kund_id -> crm.kunder.kund_id"]
    assert old["state"] == "rows agree, no view uses it"
    assert old["speaks_against"][0] == ("The view rpt.v_customer_360 joins the same two tables on other columns: "
                                        "erp.debitor.crm_ref -> crm.kunder.kund_nr; there all 55 rows find a row.")
    assert old["would_settle_it"].endswith("Do not accept this link on its name.")
    assert "Whether crm.kunder.kund_id is unique in the rows: validate_plan counts the key." in old["not_examined"]
    other = named["erp.debitor.kund_id -> crm.kontakter.kontakt_id"]      # a running number fits every other running number
    assert any(x.startswith("The same column fits another table just as well in the rows") for x in other["speaks_against"])


def test_every_trail_has_the_same_shape_and_no_made_up_share(monkeypatch):
    on, _ = _demo(monkeypatch)
    check, _ = _demo(monkeypatch, "validate_plan", detail="full")
    trails = [c["trail"] for c in on["link_evidence"]["candidates"]] + [c["trail"] for c in on["candidates"] if "trail" in c]
    assert len(trails) == 12 + 8
    for t in trails + check["link_evidence"]["trails"]:
        assert [k for k in t if k != "rule"] == TRAIL_KEYS and t["state"] in STATES
        assert t["question"].endswith("?") and t["would_settle_it"] and t["not_examined"]
        assert all(isinstance(x, str) and x for k in ("speaks_for", "speaks_against", "not_examined") for x in t[k])
        assert any("could not be read" in x for x in t["not_examined"]) and L.NOT_READ_HERE in t["not_examined"]
    text = json.dumps(trails)
    assert "%" not in text and "confidence" not in text and "score" not in text and "probab" not in text


def test_validate_plan_gives_each_link_of_the_plan_a_trail_and_the_links_between_the_systems(monkeypatch):
    out, ex = _demo(monkeypatch, "validate_plan", detail="full")
    block = out["link_evidence"]
    by = {t["link"]: t for t in block["trails"]}
    assert set(by) == {"erp.debitor.kund_id -> crm.kunder.kund_id", "crm.kunder.Säljare Nr # -> crm.säljare.Nr #",
                       "erp.auftrag_pos.auf_id -> erp.auftrag.auf_id"}
    used = by["crm.kunder.Säljare Nr # -> crm.säljare.Nr #"]
    assert used["rule"] == "R1" and used["state"] == "use and rows agree" and used["speaks_for"] == [
        "Table and column names (rule R1).", "Used in 1 view: rpt.v_customer_360 (line 8).",
        "Counted in the rows: all 80 rows of crm.kunder with a value in Säljare Nr # find a row in crm.säljare.",
        "crm.säljare.Nr # is unique in all 6 rows."]
    # the link between two systems that cross_schema offers for Accept: the same words, and what the views say against it
    x = by["erp.debitor.kund_id -> crm.kunder.kund_id"]
    assert out["cross_schema"]["candidates"][0]["offer"] == "accept" and x["rule"] == "X3"
    assert x["state"] == "rows agree, no view uses it" and x["speaks_for"][1].startswith("Counted in the rows (cross_schema): 60 of 60")
    assert x["speaks_against"] == ["The view rpt.v_customer_360 joins the same two tables on other columns: "
                                   "crm.kunder.kund_nr -> erp.debitor.crm_ref."]
    assert x["would_settle_it"].endswith("Do not accept this link on its name.")
    assert block["trails"][0] is x or block["trails"][0] == x             # what has something against it comes first
    assert len(block["observed_not_in_the_plan"]) == 12 and "12 join(s) in the views that the plan does not have" in block["summary"]
    assert not any("rpt." in s for s in ex.statements)
    short, _ = _demo(monkeypatch, "validate_plan")                        # the summary detail keeps only what is open
    assert [t["link"] for t in short["link_evidence"]["trails"]] == ["erp.debitor.kund_id -> crm.kunder.kund_id"]
    assert "3 link(s) with a trail, 1 of them with something against them, shown here" in short["link_evidence"]["summary"]


def test_the_counting_is_the_counting_that_was_there(monkeypatch):
    s, ex = D.sqlite()
    p = make_plan(s)
    link = next(x for x in L.links(p, L.observe(p, D.views())) if x["source_cols"] == ["auf", "pos"] or x["target_cols"] == ["auf", "pos"])
    before = len(ex.statements)
    got = L.count(p, link, ex)
    made = ex.statements[before:]
    a, ac, b, bc = link["source"], link["source_cols"], link["target"], link["target_cols"]
    assert set(made[:2]) == {evidence.key_sql(D.SCHEMA, a, ac, TSQL), evidence.key_sql(D.SCHEMA, b, bc, TSQL)}
    assert made[2] == evidence.relationship_sql(D.SCHEMA, "erp.lager_bew", ["auf", "pos"], "erp.auftrag_pos", ["auf_id", "pos_nr"], TSQL)
    assert got["statements"] == 3 and (got["source"], got["target"]) == ("erp.lager_bew", "erp.auftrag_pos")
    assert got["target_unique"] and not got["not_found"] and got["rows_with_value"] == 600
    payer = next(x for x in L.links(p, L.observe(p, D.views())) if "payer" in x["source_cols"] + x["target_cols"])
    before = len(ex.statements)
    got = L.count(p, payer, ex)
    assert ex.statements[-1] == propose.recount_sql(D.SCHEMA, "bill.invoice_head", ["payer"], "erp.debitor", ["deb_no"], TSQL)
    assert ex.statements[-2] == evidence.inclusion_sql(D.SCHEMA, "bill.invoice_head", "payer", "erp.debitor", "deb_no", TSQL)
    assert got["statements"] == len(ex.statements) - before == 4 and got["after_normalising"]["matched"] == 250
    assert all(st.lstrip().upper().startswith("SELECT") for st in ex.statements)


def test_types_that_never_compare_equal_and_a_count_that_fails_are_said_not_guessed():
    s = Schema.from_information_schema([("s", "a", "id", "int", 1), ("s", "a", "ref", "uniqueidentifier", 2),
                                        ("s", "b", "id", "int", 1), ("s", "b", "n", "int", 2)], schema="s")
    p = make_plan(s)
    r = L.observe(p, texts={"q": "SELECT 1 FROM s.a JOIN s.b ON a.ref = b.id", "q2": "SELECT 1 FROM s.a JOIN s.b ON a.id = b.n"})
    found = {tuple(x["source_cols"] + x["target_cols"]): x for x in L.links(p, r)}

    def broken(sql):
        raise RuntimeError("Conversion failed when converting the nvarchar value 'x' to data type int.")
    never = L.count(p, next(v for k, v in found.items() if "ref" in k), broken)
    assert never == {"counted": False, "statements": 0,
                     "why": "a.ref (uniqueidentifier) and b.id (int) are of types that never compare equal"}
    failed = L.count(p, next(v for k, v in found.items() if "n" in k), broken)
    assert failed["counted"] is False and failed["why"].startswith("the count failed: ")
    t = L.trail("b", ["n"], "a", ["id"], used=[{"view": "q2", "line": 1}], counted=failed, reading=r)
    assert t["state"] == "used, not counted" and t["not_examined"][0].startswith("The rows: the count failed")


def test_without_permission_to_read_the_definitions_the_answer_says_so(monkeypatch):
    s, inner = D.sqlite()

    def execute(sql):
        if sql in (sql_sums.DEFINITIONS_SQL, sql_sums.DEFINITIONS_SQL_INFO):
            raise RuntimeError("The SELECT permission was denied on the object 'sql_modules'")
        return inner(sql)
    out = json.loads(_hosted(monkeypatch, s, execute, D.SCHEMA))
    block = out["link_evidence"]
    assert block["read"] is None and block["candidates"] == [] and block["summary"].startswith("the view definitions could not be read: ")
    assert "denied" not in json.dumps(block) or "permission" in block["error"]
    t = next(c["trail"] for c in out["candidates"] if "trail" in c)
    assert t["not_examined"][1].startswith("How the tables are used: the view definitions could not be read")


def test_more_observed_links_than_one_call_counts_are_named_as_not_counted(monkeypatch):
    on, _ = _demo(monkeypatch, check=3)
    states = [c["state"] for c in on["link_evidence"]["candidates"]]
    assert states.count("used, not counted") == 9 and len(states) == 12
    t = next(c["trail"] for c in on["link_evidence"]["candidates"] if c["state"] == "used, not counted")
    assert t["not_examined"][0] == "The rows: more than 3 observed links; raise check." and t["would_settle_it"].startswith("Count it: ")


def test_the_demo_views_are_real_sql_that_runs_on_the_demo_rows():
    _, ex = D.sqlite()
    con = ex.connection
    for name in ("v_order_lines", "v_stock_moves", "v_invoices", "v_invoice_customer", "v_orders_by_customer"):
        body = D.VIEWS[name].split(" AS\n", 1)[1]
        rows = con.execute(f"SELECT COUNT(*) FROM ({body})").fetchone()[0]
        assert (rows > 0) == (name != "v_orders_by_customer"), name      # the wrong join finds nothing
    assert len(D.TRUTH) == 12 and len(D.FALSE_FRIENDS) == 3


# ------------------------------------------------------------------ the comparison the page quotes ---------------------

def _found(out: dict, truth) -> set:
    return {t for t in map(lambda x: (x[0], tuple(x[1]), x[2], tuple(x[3])), truth)
            if any((c["source"], tuple(c["source_cols"]), c["target"], tuple(c["target_cols"])) == t for c in out)}


def test_the_comparison_on_the_invented_company_off_and_on(monkeypatch):
    s, ex = D.sqlite()
    p = server._hosted_plan(s, None, None, ex)
    in_plan = [{"source": r.source, "source_cols": r.source_cols, "target": r.target, "target_cols": r.target_cols} for r in p.relationships]
    off, _ = _demo(monkeypatch, on=False)
    on, _ = _demo(monkeypatch)
    offered_off = [c for c in off["candidates"] if (c.get("evidence") or {}).get("verdict") == "every value exists in the target key"]
    assert len(_found(in_plan, D.TRUTH)) == 2 and len(_found(offered_off, D.TRUTH)) == 0       # off: 2 of 12 true links
    assert len(off["candidates"]) == 8 and len(offered_off) == 3                                # 8 false candidates, 3 the rows do not refute
    assert _found(offered_off, D.FALSE_FRIENDS) == {("erp.debitor", ("kund_id",), "crm.kunder", ("kund_id",))}
    cands = on["link_evidence"]["candidates"]
    agree = [c for c in cands if c["state"] == "use and rows agree"]
    after = [c for c in cands if c["state"] == "use and rows agree after a conversion"]
    disagree = [c for c in cands if c["state"] == "use and rows disagree"]
    assert len(_found(agree, D.TRUTH)) == 8 == len(agree) and len(_found(after, D.TRUTH)) == 1 == len(after)   # on: 2 + 8 + 1 = 11 of 12
    assert len(disagree) == 3 and len(_found(disagree, D.FALSE_FRIENDS)) == 2 and len(_found(disagree, D.TRUTH)) == 1
    assert not _found(agree + after, D.FALSE_FRIENDS)                   # no false link is offered on use and rows
    open_named = [c for c in on["candidates"] if c.get("trail", {}).get("state") == "rows agree, no view uses it"]
    assert len(open_named) == 3 and all(c["trail"]["speaks_against"] for c in open_named)      # the 3 unrefuted ones: now with a reason


def test_the_comparison_on_samples_that_were_not_built_for_this(monkeypatch):
    # the SAP-shaped sample and its two gold views: the one join they make is a link the pack already has
    src = sap_sample.source("sap_sd")
    ex = _with_definitions(src.execute, sap_sample.gold_views("sap_sd"))
    off = json.loads(_hosted(monkeypatch, src.schema, ex, "sap_sd", on=False))
    on = json.loads(_hosted(monkeypatch, src.schema, ex, "sap_sd"))
    assert off["candidates"] == [] and on["link_evidence"]["candidates"] == [] and off["summary"] == on["summary"].split("; 0 join(s)")[0]
    assert on["link_evidence"]["already_in_the_plan"] == [{"link": "VBAP.MANDT + VBELN -> VBAK.MANDT + VBELN", "rule": "SAP pack", "views": 2}]
    # with the pack hidden, the same two views give back the one link they use, and no other
    p = make_plan(src.schema, packs=False)
    seen = L.links(p, L.observe(p, sap_sample.gold_views("sap_sd")))
    assert [(x["source"], x["target"], x["in_plan"]) for x in seen] in ([("VBAP", "VBAK", None)], [("VBAK", "VBAP", None)])
    # the shop and the views Krusgraph drafts for it: every join is a link the plan already has
    con = sqlite3.connect(":memory:")
    con.execute("ATTACH DATABASE ':memory:' AS shop")
    for name, ddl in seed.SCHEMAS.items():
        con.execute(f"CREATE TABLE shop.[{name}] ({ddl})")
        data = [tuple(v.isoformat() if isinstance(v, (datetime.date, datetime.datetime)) else v for v in r) for r in seed.rows()[name]]
        con.executemany(f"INSERT INTO shop.[{name}] VALUES ({','.join('?' * len(data[0]))})", data)

    def run(sql):
        cur = con.execute(sqlite_sql(sql))
        return [dict(zip([d[0] for d in cur.description], r)) for r in cur.fetchall()]
    shop = seed.schema("shop")
    drafted = [{"VIEW_SCHEMA": "shop_views", "VIEW_NAME": v["name"], "VIEW_DEFINITION": v["sql"]}
               for v in views.statements(make_plan(shop), "shop_views")["views"]]
    on = json.loads(_hosted(monkeypatch, shop, _with_definitions(run, drafted), "shop"))
    assert on["link_evidence"]["views"]["read"] == 2 and on["link_evidence"]["candidates"] == [] and on["candidates"] == []
    assert len(on["link_evidence"]["already_in_the_plan"]) == 4
    # four systems and no view at all: there is nothing to observe, and the answer says so
    ms, mex = multi_system_demo.sqlite()
    off = json.loads(_hosted(monkeypatch, ms, _with_definitions(mex, []), multi_system_demo.SCHEMA, on=False))
    on = json.loads(_hosted(monkeypatch, ms, _with_definitions(mex, []), multi_system_demo.SCHEMA))
    assert on["link_evidence"]["summary"].startswith("0 of 0 view(s) read") and on["link_evidence"]["candidates"] == []
    assert [_link(c) for c in on["candidates"]] == [_link(c) for c in off["candidates"]] and len(off["candidates"]) == 49
    t = next(c["trail"] for c in on["candidates"] if "trail" in c)
    assert "How the tables are used: the source has no view to read." in t["not_examined"]


def test_a_large_answer_stays_bounded_and_says_what_it_left_out():
    tables = {f"t{i}": ["id", "ref"] for i in range(80)}
    p = make_plan(_simple(tables))
    rows = [("s", f"v{i}", f"CREATE VIEW s.v{i} AS SELECT 1 AS n FROM s.t{i} a JOIN s.t{i + 1} b ON a.ref = b.ref") for i in range(79)]

    def execute(sql):
        if sql in (sql_sums.DEFINITIONS_SQL, sql_sums.DEFINITIONS_SQL_INFO):
            return rows
        return [{"n": 5, "nulls": 0, "distinct_keys": 5, "with_value": 5, "matched": 5, "distinct_values": 5}]
    block = L.suggest(p, execute, {"candidates": []}, check=100)
    assert len(block["candidates"]) + len(block["more_candidates"]) == 79 and len(block["candidates"]) <= L.MAX_LISTED
    assert len(json.dumps(block["candidates"])) < 2 * L.MAX_ANSWER and "more_candidates" in block["listed"]
    assert block["counting_statements"] == 3 * L.MAX_COUNTED


@pytest.mark.parametrize("name", ["LINK-EVIDENCE.md"])
def test_the_page_quotes_this_run(name):
    from pathlib import Path
    text = (Path(__file__).parent.parent / "docs" / name).read_text(encoding="utf-8")
    for quoted in ("2 of 12", "11 of 12", "8 of 10", "`KRUSGRAPH_LINK_EVIDENCE`", "Use and rows disagree", "What it does not see",
                   "img/link-evidence.svg"):
        assert quoted in text, quoted
    svg = (Path(__file__).parent.parent / "docs" / "img" / "link-evidence.svg").read_text(encoding="utf-8").lower()
    for purple in ("purple", "violet", "lilac", "#800080", "#7c3aed", "#8b5cf6", "#a855f7", "#6d28d9", "#9333ea", "#6366f1"):
        assert purple not in svg
