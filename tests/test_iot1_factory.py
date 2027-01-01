"""Round IOT1 (1 January 2027): the factory sample, and links through a machine and a time (KRUSGRAPH_TIME_LINKS).

What must hold, on the sample's invented rows only (SQLite, no network):
- the sample: three schemas, deterministic, every planted thing and every trap is in the rows;
- what the engine finds by itself: every key, the links inside each system, the customer number across ERP and CRM;
- off (the default): the hosted answers have no time link, and a time entry in `confirmed` is refused as before;
- on: suggest_relationships counts the candidate and asks about the machine names and the clock; nothing is linked
  without the person's entry with shift_minutes;
- the drafted view has one row per operation, its work hours are the operations' own (a plain join repeats them),
  an operation without a reading keeps its row, and create_views writes it only with dry_run=false;
- a link that cannot be trusted is refused with the reason (no key, a key that repeats, a whole-number date, no shift);
- waiting and work: the press stands out by the stated rule, the paint shop has the longest work and a short wait, five
  customers hold most of the waiting; the deeper analyses say yes, partly and no with the counts;
- docs/FACTORY-LEAD-TIME.md quotes the numbers of this run, and its figures are the ones the code draws.

Infor M3 and Salesforce are trademarks of their owners; Krusgraph is independent.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from fabric_backend import factory_demo as F
from fabric_backend import factory_example as E
from fabric_backend import infer
from fabric_backend import server as S
from fabric_backend import time_links as T
from fabric_backend.infer import PlanInputError

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "FACTORY-LEAD-TIME.md"
CONFIRMED = [{"time": dict(E.ENTRY)}]


@pytest.fixture(scope="module")
def planned():
    s, ex = F.sqlite()
    return infer.plan(s, execute=ex, profile=True), ex


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv(T.SWITCH, "1")


@pytest.fixture
def hosted(monkeypatch):
    monkeypatch.delenv(T.SWITCH, raising=False)
    made = []

    def connected(workspace, source, schema, ctx):
        s, ex = F.sqlite()
        ran: list[str] = []
        ex.statement = ran.append
        made.append(ran)
        return s, ex
    monkeypatch.setattr(S, "_connected", connected)
    return made


def _call(tool, **kw):
    return json.loads(tool(workspace="w", source="factory", schema=F.SCHEMA, **kw))


# ------------------------------------------------------------------------------------------------ the sample
def test_the_sample_is_three_schemas_deterministic_and_made_up():
    t = F.tables()
    assert list(t) == ["iot", "m3", "sfdc"] and F.SCHEMA == "iot+m3+sfdc"
    assert {s: sorted(v) for s, v in t.items()} == {
        "iot": ["machine", "sensor_reading"],
        "m3": ["MITMAS", "OCUSMA", "OOHEAD", "OOLINE", "mo_head", "mo_operation", "work_centre"],
        "sfdc": ["Account", "Case"]}
    assert F.tables() == t and F.tables(seed=8) != t
    assert F.counts() == {"iot.machine": 6, "iot.sensor_reading": 32112, "m3.OCUSMA": 40, "m3.MITMAS": 24, "m3.OOHEAD": 300,
                          "m3.OOLINE": 598, "m3.work_centre": 6, "m3.mo_head": 598, "m3.mo_operation": 3244,
                          "sfdc.Account": 45, "sfdc.Case": 70}
    names = {r[2] for r in t["m3"]["OCUSMA"][2]} | {r[1] for r in t["sfdc"]["Account"][2]}
    assert all(re.fullmatch(r"[A-Z][a-z]+ (Tools|Freight) AB|Prospect \d AB", n) for n in names), names


def test_the_traps_are_in_the_rows():
    p = F.planted()
    assert p["press"] == "WC02" and p["press_stops"] == 5 and p["believed_cause"] == "WC04"
    assert p["machine_written"] == {"erp": "WC02", "sensors": "wc-02", "equal_as_written": 0}
    assert p["clocks"] == {"sensors": "UTC", "erp": "local", "minutes": 60}
    assert p["no_account"] == {"customer": "C0018", "has_orders": True, "customers_without_account": ["C0018"]}
    t = F.tables()
    weld = [r for r in t["iot"]["sensor_reading"][2] if r[1] == "wc-03"]
    other = [r for r in t["iot"]["sensor_reading"][2] if r[1] == "wc-01"]
    assert len(other) - len(weld) == 36 * 4                           # the welding sensor is silent for 36 hours
    assert {r[5] for r in other} == {"running", "idle", "stopped"}


def test_the_notebook_writes_only_its_three_schemas_and_is_dry_by_default():
    cells = F.notebook_cells()
    assert [k for k, _ in cells] == ["markdown", "parameters", "code", "code"]
    assert "DRY_RUN = True" in cells[1][1] and F.GENERATOR in cells[2][1]
    assert "refused" in cells[3][1] and "overwrite" in cells[3][1] and F.OWNER_MARK in cells[3][1]
    assert json.dumps(F.notebook_ipynb())                               # serialisable


def test_the_two_time_functions_are_rewritten_for_sqlite_and_nothing_else():
    assert F.sqlite_time_sql("SELECT DATEDIFF(MINUTE, a.[x], MAX(b.[y])) AS n") == \
        "SELECT CAST(ROUND((julianday(MAX(b.[y])) - julianday(a.[x])) * 1440) AS INTEGER) AS n"
    assert F.sqlite_time_sql("x >= DATEADD(MINUTE, -60, o.[s])") == "x >= datetime(o.[s], (-60) || ' minutes')"
    assert F.sqlite_time_sql("SELECT COUNT_BIG(*) FROM t") == "SELECT COUNT_BIG(*) FROM t"


# ------------------------------------------------------------------------------------------------ by itself
def test_what_the_engine_finds_by_itself(planned):
    p, ex = planned
    from fabric_backend import cross_match as X, evidence
    assert len(p.keys) == 11 and not p.keyless
    assert p.keys["m3.mo_operation"][0] == ["CONO", "mo_number", "sequence_no"]
    links = {(r.source, r.target) for r in p.relationships}
    assert links == {("iot.sensor_reading", "iot.machine"), ("sfdc.Case", "sfdc.Account"), ("m3.OOHEAD", "m3.OCUSMA"),
                     ("m3.OOLINE", "m3.OOHEAD"), ("m3.OOLINE", "m3.MITMAS"), ("m3.mo_head", "m3.MITMAS"),
                     ("m3.mo_head", "m3.OOHEAD"), ("m3.mo_operation", "m3.mo_head"), ("m3.mo_operation", "m3.work_centre")}
    assert evidence.validate(p, ex, max_items=200)["summary"] == "11 of 11 keys unique, 9 of 9 relationships hold without orphans"
    assert not any({r.source.split(".")[0], r.target.split(".")[0]} == {"iot", "m3"} for r in p.relationships)   # the gap
    m0 = next(c for c in X.count(p.schema, ex)["candidates"] if c["rule"] == "M0")
    k = X.judge(m0, m0["counts"])
    assert (k["a_filled"], k["a_found"], k["b_rows"], k["b_found"], k["offer"]) == (39, 39, 40, 39, "accept")


# ------------------------------------------------------------------------------------------------ off
def test_off_the_hosted_answers_have_no_time_link_and_a_time_entry_is_refused_as_before(hosted):
    assert not T.enabled()
    assert T.split_confirmed(CONFIRMED) == (CONFIRMED, [])
    a = _call(S.suggest_relationships)
    assert "time_links" not in a and "error" not in a
    for tool in (S.create_views, S.analysis_plan, S.suggest_relationships):
        refused = _call(tool, confirmed=CONFIRMED)
        assert refused["kind"] == "bad_input" and "source, source_cols and target" in refused["error"]
    plain = _call(S.create_views)
    assert "time_links" not in plain and not any("readings" in v["name"] for v in plain["views"])
    assert "lead_time" not in _call(S.analysis_plan)


def test_on_without_a_time_entry_the_other_answers_are_the_same_bytes(hosted, monkeypatch):
    off = [S.create_views(workspace="w", source="factory", schema=F.SCHEMA),
           S.analysis_plan(workspace="w", source="factory", schema=F.SCHEMA),
           S.plan_backend(workspace="w", source="factory", schema=F.SCHEMA)]
    monkeypatch.setenv(T.SWITCH, "1")
    assert [S.create_views(workspace="w", source="factory", schema=F.SCHEMA),
            S.analysis_plan(workspace="w", source="factory", schema=F.SCHEMA),
            S.plan_backend(workspace="w", source="factory", schema=F.SCHEMA)] == off


# ------------------------------------------------------------------------------------------------ on: count and ask
def test_on_suggest_relationships_counts_the_candidate_and_asks(hosted, on):
    a = _call(S.suggest_relationships)
    (c,) = a["time_links"]["candidates"]
    assert c["rule"] == "T1" and c["state"] == "for your yes"
    assert (c["event"], c["interval"]["table"], c["interval"]["key"]) == (
        {"table": "iot.sensor_reading", "time": "reading_time_utc", "machine": "machine_id"}, "m3.mo_operation",
        ["CONO", "mo_number", "sequence_no"])
    k = c["counts"]
    assert k["machines"] == {"in_interval_table": 6, "equal_as_written": 0, "equal_after_normalising": 6, "normalised": T.NORM}
    assert k["match"]["operations"] == 3244 and k["match"]["without_readings"] == 32 and k["match"]["pairs"] == 22281
    assert [q["about"] for q in c["ask"]] == ["machine", "clock"]
    assert "says UTC" in c["ask"][1]["question"] and "0 of 6 are written the same" in c["ask"][0]["question"]
    assert c["confirmed"]["time"]["shift_minutes"] is None              # the person fills it in
    said = _call(S.suggest_relationships, confirmed=CONFIRMED)["time_links"]["candidates"][0]
    assert said["state"] == "confirmed" and said["counts"]["shift_minutes"] == 60


def test_an_entry_without_a_shift_or_with_a_wrong_column_is_refused_with_the_reason(planned, on):
    p, _ = planned
    with pytest.raises(PlanInputError, match="lacks shift_minutes"):
        T.resolve(p, {**E.ENTRY, "shift_minutes": None})
    with pytest.raises(PlanInputError, match="no column 'nope'"):
        T.resolve(p, {**E.ENTRY, "at": "nope"})
    with pytest.raises(PlanInputError, match="not a time column"):
        T.resolve(p, {**E.ENTRY, "at": "reading_id"})
    with pytest.raises(PlanInputError, match="between -840 and 840"):
        T.resolve(p, {**E.ENTRY, "shift_minutes": 100000})
    with pytest.raises(PlanInputError, match="whole number"):
        T.resolve(p, {**E.ENTRY, "shift_minutes": "an hour"})


def test_a_whole_number_date_is_no_candidate_and_a_repeated_key_blocks_the_view(on):
    data = F.tables()
    cols, kinds, rows = data["m3"]["mo_operation"]
    as_numbers = {**data, "m3": {**data["m3"], "mo_operation": (cols, ["bigint", "string", "bigint", "string", "bigint", "bigint"],
                                                                 [(*r[:4], 20261102, 20261103) for r in rows])}}
    s, ex = F.sqlite(data=as_numbers)
    assert T.candidates(infer.plan(s, execute=ex, profile=True)) == []
    doubled = {**data, "m3": {**data["m3"], "mo_operation": (cols, kinds, rows + rows[:3])}}
    s, ex = F.sqlite(data=doubled)
    p = infer.plan(s, keys={"m3.mo_operation": ["CONO", "mo_number", "sequence_no"]})
    link = T.resolve(p, E.ENTRY)
    k = T.count(p, link, ex)
    assert k["interval"]["duplicate_keys"] == 3 and "match" not in k
    with pytest.raises(PlanInputError, match="key is not unique"):
        T.add_views(p, [E.ENTRY], {"schema": "krusgraph", "views": []}, ex)


# ------------------------------------------------------------------------------------------------ the view
def test_the_view_has_one_row_per_operation_and_its_hours_are_not_repeated(planned, on):
    p, ex = planned
    v = T.view(p, T.resolve(p, E.ENTRY))
    assert v["name"] == "vw_m3_mo_operation_readings" and v["sql"].startswith("CREATE OR ALTER VIEW [krusgraph].[vw_m3_mo_operation_readings] AS\nWITH ")
    assert "DATEADD(MINUTE, -60, o.[started_at])" in v["sql"] and "LEFT JOIN readings_per_operation" in v["sql"]
    assert not re.search(r"\b(DROP|DELETE|INSERT|UPDATE|TRUNCATE)\b", v["sql"])
    rows = ex(v["sql"].split(" AS\n", 1)[1])
    assert len(rows) == 3244 and len({(r["CONO"], r["mo_number"], r["sequence_no"]) for r in rows}) == 3244
    assert list(rows[0]) == v["columns"]
    assert sum(1 for r in rows if r["readings"] is None) == 32 and sum(r["readings"] or 0 for r in rows) == 22281
    f = E.facts()["time_link"]
    assert round(sum(r["work_minutes"] for r in rows) / 60, 1) == f["work_hours"] == 5584.8
    assert f["joined_as_is_rows"] == 22313 and f["work_hours_joined_as_is"] > 11 * f["work_hours"]
    first = [r for r in rows if r["sequence_no"] == 10]
    assert len(first) == 598 and all(r["wait_minutes"] is None for r in first)
    assert all(r["wait_minutes"] >= 0 for r in rows if r["wait_minutes"] is not None)


# ------------------------------------------------------------------------------------------------ corrections to the view
OPS_KEY = {"m3.mo_operation": ["CONO", "mo_number", "sequence_no"]}


def _with_operations(cols=None, kinds=None, rows=None, more=None):
    """The sample with its operations table replaced (columns, kinds, rows), and other iot tables added."""
    data = F.tables()
    c, k, r = data["m3"]["mo_operation"]
    data = {**data, "m3": {**data["m3"], "mo_operation": (cols or c, kinds or k, r if rows is None else rows)}}
    return {**data, "iot": {**data["iot"], **(more or {})}}


def test_waiting_counts_from_the_latest_earlier_finish_and_is_never_below_zero(on):
    d, (a, b) = "2026-11-10 ", sorted({r[1] for r in F.tables()["m3"]["mo_operation"][2]})[:2]
    rows = [(100, a, 10, "WC01", d + "08:00:00", d + "16:00:00"),     # A: 08 to 16
            (100, a, 20, "WC02", d + "09:00:00", d + "10:00:00"),     # B: starts while A runs
            (100, a, 30, "WC03", d + "17:00:00", d + "18:00:00"),     # C: waits from 16, A's finish, not from 10, B's
            (100, b, 10, "WC01", d + "08:00:00", d + "09:00:00"),
            (100, b, 20, "WC02", d + "08:00:00", d + "09:00:00")]     # same start as the one before it
    s, ex = F.sqlite(data=_with_operations(rows=rows))
    p = infer.plan(s, keys=OPS_KEY)
    link = T.resolve(p, E.ENTRY)
    sql = T.select_sql(p, link)[0]
    wait = {(r["mo_number"], r["sequence_no"]): r["wait_minutes"] for r in ex(sql)}
    assert wait == {(a, 10): None, (a, 20): 0, (a, 30): 60, (b, 10): None, (b, 20): 0}
    assert "ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING" in sql and "LAG(" not in sql
    assert "ORDER BY o.[started_at], o.[CONO], o.[mo_number], o.[sequence_no]" in sql      # ties: the same order every time
    r = T.reading(p, link, ex)
    assert r["overlaps"] == 2 and "2 operations start before an earlier one" in r["what"]
    assert all(m["wait_hours"] >= 0 for m in r["machines"]) and r["totals"]["wait_hours"] == 1.0


def test_two_entries_for_one_operations_table_get_two_view_names_and_a_repeat_is_refused(on):
    cols, kinds, rows = F.tables()["iot"]["sensor_reading"]
    s, ex = F.sqlite(data=_with_operations(more={"sensor_reading_b": (cols, kinds, rows[:6000])}))
    p = infer.plan(s, keys=OPS_KEY)
    other = {**E.ENTRY, "event": "iot.sensor_reading_b"}
    one = {"schema": "krusgraph", "views": []}
    assert [x["view"] for x in T.add_views(p, [E.ENTRY], one, ex)] == ["vw_m3_mo_operation_readings"]      # one entry: as before
    two = {"schema": "krusgraph", "views": []}
    said = T.add_views(p, [E.ENTRY, other], two, ex)
    names = [v["name"] for v in two["views"]]
    assert names == ["vw_m3_mo_operation_iot_sensor_reading_readings", "vw_m3_mo_operation_iot_sensor_reading_b_readings"]
    assert [x["view"] for x in said] == names and all(f"[{n}] AS" in v["sql"] for n, v in zip(names, two["views"]))
    again = {"schema": "krusgraph", "views": []}
    with pytest.raises(PlanInputError, match="already used by another view"):
        T.add_views(p, [E.ENTRY, dict(E.ENTRY)], again, ex)
    assert again["views"] == []
    with pytest.raises(PlanInputError, match="already used by another view"):
        T.add_views(p, [E.ENTRY], {"schema": "krusgraph", "views": [{"name": "VW_m3_mo_operation_readings"}]}, ex)


def test_a_column_the_operations_table_already_has_does_not_get_a_twin_in_the_view(on):
    c, k, rows = F.tables()["m3"]["mo_operation"]
    cols = [*c, "work_minutes", "Wait_Minutes", "readings", "vibration_mm_s_avg", "work_minutes_2"]
    s, ex = F.sqlite(data=_with_operations(cols=cols, kinds=[*k, *["bigint"] * 5], rows=[(*r, 1, 2, 3, 4, 5) for r in rows[:400]]))
    p = infer.plan(s, keys=OPS_KEY)
    link = T.resolve(p, E.ENTRY)
    sql, out = T.select_sql(p, link)
    assert len({x.lower() for x in out}) == len(out)
    new = T.added_columns(p, link)
    assert (new["work"], new["wait"], new["readings"]) == ("work_minutes_3", "wait_minutes_2", "readings_2")
    assert ("vibration_mm_s", "vibration_mm_s_avg_2", "vibration_mm_s_max") in new["measures"]
    got = ex(sql)
    assert len(got) == 400 and got[0]["work_minutes"] == 1 and got[0]["work_minutes_3"] > 1      # the table's own, and the view's
    r = T.reading(p, link, ex)
    assert r["totals"]["operations"] == 400 and r["totals"]["work_hours"] == round(sum(x["work_minutes_3"] for x in got) / 60, 1)


def test_no_column_name_is_written_in_a_comment_of_the_view(planned, on):
    """A name with a line break would end a comment early. A read schema already leaves such a column out (the sample
    with one: the column is gone), and the view writes no name in a comment whatever the schema holds."""
    c, k, rows = F.tables()["m3"]["mo_operation"]
    s, _ = F.sqlite(data=_with_operations(cols=["mo\nnumber" if x == "mo_number" else x for x in c], rows=rows[:5]))
    assert "mo\nnumber" not in [x.name for x in s.tables["m3.mo_operation"].columns]
    p, ex = planned
    body = T.view(p, T.resolve(p, E.ENTRY))["sql"].split(" AS\n", 1)[1]
    names = [x.name for t in ("m3.mo_operation", "iot.sensor_reading") for x in p.schema.tables[t].columns]
    comments = [line.split("--", 1)[1] for line in body.splitlines() if "--" in line]
    assert len(comments) == 3
    for text in comments:
        assert not any(re.search(rf"\b{re.escape(n)}\b", text) for n in names), text


def test_the_clock_changes_which_readings_an_operation_gets():
    c = E.facts()["clock"]
    assert c[0]["readings_in_operations"] == c[60]["readings_in_operations"]       # the counts cannot tell the clocks apart
    assert c[0]["share_not_running"] > 0.1 and c[60]["share_not_running"] < 0.01   # what the readings say can


def test_create_views_shows_the_view_in_the_dry_run_and_writes_only_on_dry_run_false(hosted, on):
    dry = _call(S.create_views, confirmed=CONFIRMED)
    assert dry["dry_run"] is True and "applied" not in dry and hosted[-1] == []
    assert dry["views"][-1]["name"] == "vw_m3_mo_operation_readings" and dry["views"][-1]["rule"] == "T1"
    (said,) = dry["time_links"]
    assert said["rows"] == 3244 and said["shift_minutes"] == 60
    assert said["says"] == ("One row per row of m3.mo_operation: 3244. Joined as they are, the 3244 rows would become 22313. "
                            "32 have no reading and keep their row.")
    done = _call(S.create_views, confirmed=CONFIRMED, dry_run=False)
    ran = hosted[-1]
    assert done["result"]["status"] == "Succeeded" and len(ran) == len(done["views"]) + 1
    assert ran[-1] == dry["views"][-1]["sql"] and all("CREATE OR ALTER VIEW [krusgraph]." in x for x in ran[1:])


# ------------------------------------------------------------------------------------------------ waiting, work, analyses
def test_analysis_plan_adds_waiting_work_options_and_the_deeper_analyses(hosted, on):
    (lt,) = _call(S.analysis_plan, confirmed=CONFIRMED)["lead_time"]
    by = {m["machine"]: m for m in lt["machines"]}
    assert lt["stands_out"] == {"machine": "WC02", "share_of_waiting": 0.797, "share_of_operations": 0.078}
    assert max(by.values(), key=lambda m: m["work_hours_per_operation"])["machine"] == "WC04"      # the believed cause
    assert by["WC04"]["wait_hours_per_operation"] < 0.25 and by["WC02"]["wait_hours_per_operation"] > 7
    c = lt["customers"]
    assert c["count"] == 40 and c["top_share_of_waiting"] == 0.809
    assert [x["customer"]["CUNO"] for x in c["top"]] == ["C0018", "C0026", "C0003", "C0012", "C0007"]
    assert sorted(x["customer"]["CUNO"] for x in c["top"]) == sorted(F.PRESSED_BUYERS)
    assert len(lt["options"]) == 3 and all(o["check_first"] for o in lt["options"])
    assert "do not show why" in lt["honest"]
    d = {a["analysis"]: a["supported"] for a in lt["deeper"]["analyses"]}
    assert d == {"L1": "yes", "L2": "partly", "L3": "no", "L4": "yes"}
    why = {a["analysis"]: a["why"] for a in lt["deeper"]["analyses"]}
    assert "7.3 weeks" in why["L3"] and "at most 5 on one machine" in why["L2"]
    assert "drafts no notebook" in lt["deeper"]["note"]


def test_no_machine_stands_out_means_no_options(planned, on):
    assert T._options({"stands_out": None}) == []


def test_the_sign_before_a_stop_is_in_the_vibration_not_in_the_temperature():
    s = E.facts()["sign"]
    assert s["before"]["vibration"] > 2 * s["other"]["vibration"]
    assert abs(s["before"]["temperature"] - s["other"]["temperature"]) < 1


# ------------------------------------------------------------------------------------------------ the page
def test_the_page_quotes_this_run_and_its_figures_are_the_ones_drawn():
    f, page = E.facts(), DOC.read_text(encoding="utf-8")
    L, t, c, m = f["lead"], f["time_link"], f["customers"], f["customer_match"]
    for number in (f"{f['rows']['iot.sensor_reading']:,}", f"{f['rows']['m3.mo_operation']:,}", f"{t['joined_as_is_rows']:,}",
                   f"{t['work_hours']:,}", f"{t['work_hours_joined_as_is']:,}", f"{L['hours']} hours", f"{L['work_hours']} hours",
                   f"{L['wait_hours']} hours", f"{L['through_press']} hours", f"{L['not_through_press']} hours",
                   f"{f['press']['share_of_waiting'] * 100:.0f} %", f"{f['press']['share_of_operations'] * 100:.0f} %",
                   f"{f['paint']['work_hours_per_operation']} hours", f"{f['paint']['wait_hours_per_operation']} hours",
                   f"{c['top_share_of_waiting'] * 100:.0f} %", f"{m['found']} of {m['filled']}",
                   f"{c['late_cases_top']} of the {c['late_cases']}", f"{f['sign']['before']['vibration']}", f"{f['sign']['other']['vibration']}",
                   f"{f['clock'][0]['share_not_running'] * 100:.0f} %", f"{f['counted']['weeks']} weeks"):
        assert number in page, number
    for a in f["analyses"]:
        assert a["name"] in page
    for name, svg in E.figures().items():
        assert (ROOT / "docs" / "img" / name).read_text(encoding="utf-8") == svg
        assert f"img/{name}" in page
        assert not re.search(r"purple|violet|lilac|#[89a-f][0-9a-f][0-6][0-9a-f][c-f][0-9a-f]\b", svg, re.I)
    for banned in ("proves", "proven", "works with", "integrated", "seamless", "caused by"):
        assert banned not in page.lower(), banned
    assert "not affiliated" in page and "KRUSGRAPH_TIME_LINKS" in page
