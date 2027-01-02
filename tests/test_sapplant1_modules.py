"""SAPPLANT1 (2 January 2027): the order hub, operations and work centre in the production module, the maintenance module,
row checks RC13 to RC22, two invented samples and the link through a machine and a time on one of them. Everything runs
on invented rows in SQLite; nothing reads Fabric or an SAP system."""
import json
from pathlib import Path

import jsonschema
import pytest

from fabric_backend import infer, row_checks, sap_links, sap_modules as M, sap_pack, sap_plant, sap_plant_demo as D, time_links
from fabric_backend.dialects import TSQL

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "docs" / "SAP-MODULES.md").read_text(encoding="utf-8")
PRODUCTION = {"AUFK", "AFVC", "AFVV", "CRHD"}
MAINTENANCE = {"QMEL", "QMIH", "AFIH", "EQUI", "EQUZ", "ILOA", "IFLOT"}
KEYS = {"AUFK": ["MANDT", "AUFNR"], "AFVC": ["MANDT", "AUFPL", "APLZL"], "AFVV": ["MANDT", "AUFPL", "APLZL"], "CRHD": ["MANDT", "OBJTY", "OBJID"],
        "QMEL": ["MANDT", "QMNUM"], "QMIH": ["MANDT", "QMNUM"], "AFIH": ["MANDT", "AUFNR"], "EQUI": ["MANDT", "EQUNR"],
        "EQUZ": ["MANDT", "EQUNR", "DATBI", "EQLFN"], "ILOA": ["MANDT", "ILOAN"], "IFLOT": ["MANDT", "TPLNR"]}


@pytest.fixture(autouse=True)
def switches(monkeypatch):
    for name in (M.FLAG, sap_links.FLAG, row_checks.FLAG, time_links.SWITCH):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv(M.FLAG, "1")


@pytest.fixture(scope="module")
def facts():
    return {n: D.facts(n) for n in D.SAMPLES}


# ------------------------------------------------------------------ off by default ---------------------------------
def test_without_the_switch_none_of_the_tables_is_known(monkeypatch):
    assert not (PRODUCTION | MAINTENANCE) & set(sap_pack.load("sap")["tables"])
    monkeypatch.setenv(M.FLAG, "1")
    p = sap_pack.load("sap")
    assert {t: p["tables"][t]["key"] for t in KEYS} == KEYS
    assert {p["tables"][t]["module"] for t in PRODUCTION} == {"production"} and {p["tables"][t]["module"] for t in MAINTENANCE} == {"maintenance"}


@pytest.mark.parametrize("sample", D.SAMPLES)
def test_without_the_switch_a_sample_is_planned_as_any_unknown_tables(sample, monkeypatch):
    p = infer.plan(D.schema(sample))
    assert not set((p.pack or {}).get("tables", {}).values()) & (PRODUCTION | MAINTENANCE)
    monkeypatch.setenv(row_checks.FLAG, "1")
    assert not [c for c in row_checks.candidates(p) if c["rule"] in sap_plant.RULES]


def test_the_samples_leave_the_switches_as_they_were():
    import os
    D.facts("production_orders")
    D.time_link()
    assert not any(os.environ.get(k) for k in (M.FLAG, row_checks.FLAG, time_links.SWITCH))


# ------------------------------------------------------------------ the module files -------------------------------
def test_every_table_link_and_trap_names_a_page_that_was_read(on):
    schema = json.loads((sap_pack.PACKS / "pack.schema.json").read_text(encoding="utf-8"))
    mods = {m["module"]: m for m in M.modules()}
    assert sap_pack.problems(sap_pack.load("sap")) == []
    for name in ("production", "maintenance"):
        m = mods[name]
        jsonschema.validate(m, schema)
        assert m["status"] == "documented" and "has been checked against an SAP system" in m["status_note"]
        for x in m["tables"] + m["relationships"] + m["traps"]:
            assert x["sources"] and set(x["sources"]) <= set(m["sources"]), x
        for s in m["sources"].values():
            assert s["url"].startswith("https://help.sap.com/docs/") and s["fetched"] is True and s["url"] in PAGE, s["url"]
    assert {t["name"] for t in mods["maintenance"]["tables"]} == MAINTENANCE
    assert PRODUCTION <= {t["name"] for t in mods["production"]["tables"]}


def test_a_key_the_page_does_not_call_a_key_says_so(on):
    """Nine of the eleven tables are identified by a field the page names and reads the table by; the note says which."""
    tables = {t["name"]: t for m in M.modules() for t in m["tables"]}
    for name in ("AUFK", "AFVV", "CRHD", "QMIH", "AFIH", "EQUI", "EQUZ", "ILOA", "IFLOT"):
        assert "none uses the word key" in tables[name]["note"], name
        assert f"| `{name}` |" in PAGE and "not called a key" in next(ln for ln in PAGE.splitlines() if ln.startswith(f"| `{name}` | ") and ln.count("|") == 5)


def test_what_no_page_states_is_not_in_the_pack(on):
    """No key was read for the bill of material, the routing, the planned order, or the items, causes and tasks of a
    notification; and nothing links a machine to a work centre or a notification to an order."""
    p = sap_pack.load("sap")
    for left_out in ("STKO", "STPO", "STAS", "PLKO", "PLPO", "PLAS", "MAPL", "PLAF", "AFVU", "QMFE", "QMUR", "QMSM", "QMMA", "JEST"):
        assert left_out not in p["tables"]
    pairs = {(r["source"], r["target"]) for r in p["relationships"]}
    for a, b in (("EQUI", "CRHD"), ("QMIH", "AFIH"), ("QMEL", "AFIH"), ("QMEL", "AUFK"), ("QMIH", "ILOA"), ("AFIH", "ILOA"), ("AFVC", "AFKO")):
        assert (a, b) not in pairs and (b, a) not in pairs
    for name in ("`STKO`", "`PLPO`", "`PLAF`", "From a machine to the production orders it held up", "From a notification to its order"):
        assert name in PAGE


def test_the_work_centre_link_names_the_object_type_and_the_reporter_is_masked(on):
    p = sap_pack.load("sap")
    r = next(r for r in p["relationships"] if (r["source"], r["target"]) == ("AFVC", "CRHD"))
    assert r["where"] == [{"side": "target", "column": "OBJTY", "in": ["A"]}] and r["source_cols"] == ["MANDT", "ARBID"]
    assert {"column": "QMNAM", "rule": "P1"} in p["tables"]["QMEL"]["personal"]


# ------------------------------------------------------------------ the samples ------------------------------------
@pytest.mark.parametrize("sample", D.SAMPLES)
def test_the_sample_is_read_by_the_pack_and_every_key_and_link_holds(sample, facts):
    f, want = facts[sample], D.EXPECTED[sample]
    assert f["tables"] == want["tables"] and f["orphans"] == want["orphans"]
    assert f["keys_unique"] == f["keys_checked"] and f["links_held"] == f["links_checked"]
    assert all(k["rule"] == "SAP pack" for k in f["keys"].values())
    assert f["keyless"] == (["stop_events", "operation_times"] if sample == "maintenance" else [])
    assert {r["rule"]: r["found"] for r in f["row_checks"]} == want["row_checks"]


@pytest.mark.parametrize("sample", D.SAMPLES)
def test_every_number_the_sample_states_is_counted_from_its_rows(sample, facts):
    want = {k: v for k, v in D.EXPECTED[sample].items() if k not in ("tables", "orphans", "row_checks", "time_link")}
    assert facts[sample]["numbers"] == want


def test_the_planted_traps_change_the_answer(facts):
    po, pm = facts["production_orders"]["numbers"], facts["maintenance"]["numbers"]
    op = po["operation_0020"]
    assert op["yield_over_all_rows"] > op["yield_without_cancelled"] == op["yield"] and op["yield"] + op["scrap"] == op["planned"]
    assert op["yield_rows_plus_operation_total"] == 2 * op["yield"]                          # confirmations added to the final total
    assert po["late_operations"]["without_the_order_category"] > po["late_operations"]["production_or_process"]
    assert po["orders"]["in_aufk"] > po["orders"]["production_or_process"]
    h = pm["press_hours"]
    assert h["duration_column_summed"] > h["converted_by_unit"] == h["from_start_and_end"] > h["once_per_stop"]    # minutes as hours; a stop twice
    assert h["by_dates_alone"] != h["from_start_and_end"] and h["once_per_stop_with_the_open_one"] > h["once_per_stop"]
    assert pm["stops_by_dates"]["Saw"] == 1 and "Saw" not in pm["stops_by_indicator"]        # the indicator that was not set
    assert pm["robot_stops"]["joined_without_a_date"] == 2 and pm["robot_stops"]["joined_on_the_date"] == 1
    assert pm["notifications"]["all"] - pm["notifications"]["maintenance"] == 1              # the quality notification


def test_the_samples_are_invented_and_hold_no_person():
    for n in D.SAMPLES:
        for name, (cols, _types, rows) in D.tables(n).items():
            assert not {"QMNAM", "ERNAM", "AENAM", "PERNR"} & set(cols), name
            for r in rows:
                assert len(r) == len(cols), name
    assert {r[2] for r in D.tables("maintenance")["KNA1"][2]} == {"Alpha AB", "Bravo AB"}
    with pytest.raises(ValueError):
        D.tables("nope")


# ------------------------------------------------------------------ the row checks ---------------------------------
def test_the_rules_are_ten_and_each_statement_returns_counts_only(on, monkeypatch):
    monkeypatch.setenv(row_checks.FLAG, "1")
    assert sap_plant.RULES == tuple(f"RC{i}" for i in range(13, 23)) and M.RULES[-10:] == sap_plant.RULES and len(set(M.RULES)) == len(M.RULES)
    seen = set()
    for n in D.SAMPLES:
        src = D.source(n)
        try:
            p = infer.plan(src.schema)
            for c in (c for c in row_checks.candidates(p) if c["rule"] in sap_plant.RULES):
                q = sap_plant.sql(c, src.schema.schema, TSQL)
                assert q.lstrip().upper().startswith("SELECT") and q.count(";") == 0 and " JOIN " not in q.upper()
                row = src.execute(q)[0]
                assert set(row) == {"n", "hits"} and all(isinstance(v, int) for v in row.values()), c["rule"]
                seen.add(c["rule"])
        finally:
            src.close()
    assert seen == set(sap_plant.RULES)


def test_a_finding_says_what_to_do_and_names_no_value(facts):
    for n in D.SAMPLES:
        for r in facts[n]["row_checks"]:
            assert r["found"] > 0 and len(r["what"]) > 80
            assert "Alpha" not in r["what"] and "000" not in r["what"]
    both = [r for r in facts["maintenance"]["row_checks"] if r["rule"] == "RC21"][0]["what"]
    assert "may be" in both                                                   # a candidate, not a verdict


def test_the_rules_are_quiet_on_clean_rows(on, monkeypatch):
    """The sample without its faults: only the shared order table (RC13) and the robot's move (RC22) are left to say."""
    monkeypatch.setenv(row_checks.FLAG, "1")
    import sqlite3
    from fabric_backend.platforms.local import _sqlite_execute
    t = D.tables("maintenance")
    cols, _types, rows = t["QMIH"]
    clean = [r for r in rows if r[1].endswith("10000001") or r[1].endswith("10000007")]
    con = sqlite3.connect(":memory:")
    con.execute("ATTACH DATABASE ':memory:' AS [sap]")
    con.execute(f"CREATE TABLE [sap].[QMIH] ({', '.join(cols)})")
    con.executemany(f"INSERT INTO [sap].[QMIH] VALUES ({','.join('?' * len(cols))})", [tuple(str(v) if hasattr(v, "isoformat") else v for v in r) for r in clean])
    run = _sqlite_execute(con)
    from fabric_backend.schema import Column, Schema, Table
    s = Schema({"QMIH": Table("QMIH", [Column(c, "string") for c in cols], schema="sap")}, "sap")
    out = row_checks.check(infer.plan(s), run) or {"findings": []}
    assert out["findings"] == []


# ------------------------------------------------------------------ a machine and a time ---------------------------
def test_the_plan_itself_links_no_stop_to_an_operation(facts):
    """The switch for time links is off by default, and the pack has no key for it: the plan of the sample holds no link
    to or from the two prepared tables."""
    assert not time_links.enabled()
    assert not [x for x in facts["maintenance"]["links"] if {x["source"], x["target"]} & {"stop_events", "operation_times"}]


def test_the_time_link_carries_a_stop_to_the_orders_on_the_machine(facts):
    t = facts["maintenance"]["time_link"]
    assert t["numbers"] == D.EXPECTED["maintenance"]["time_link"]
    assert t["candidates"] == [{"event": "stop_events", "at": "stopped_at", "interval": "operation_times", "from": "started_at", "to": "finished_at",
                                "on": ["machine", "machine"]}]
    assert t["asked"] == ["machine", "clock"]                                 # a person confirms the machine and the clock first
    held = {(int(h["order"]), h["operation"]): h for h in t["orders_on_the_machine_when_it_stopped"]}
    assert set(held) == {(1000001, "0010"), (1000001, "0020"), (1000002, "0020"), (1000002, "0030"), (1000003, "0010")}
    assert held[(1000001, "0020")]["stops"] == 2 and held[(1000001, "0020")]["different_stops"] == 1        # the stop reported twice
    assert {h["customer"] for h in held.values()} == {"Alpha AB", "Bravo AB", ""}
    assert sum(h["stops"] for h in held.values()) == t["numbers"]["pairs"]


# ------------------------------------------------------------------ the page ---------------------------------------
def test_the_page_quotes_what_the_samples_give(facts):
    for n, f in facts.items():
        row = next(ln for ln in PAGE.splitlines() if ln.startswith(f"| `{n}` |"))
        assert f"| {f['tables']} " in row and f"{f['keys_unique']} of {f['keys_checked']} keys unique" in row
        assert f"{f['links_held']} of {f['links_checked']} links hold" in row
        for r in f["row_checks"]:
            assert f"{r['rule']}: {r['found']}" in row, (n, r["rule"])
    po, pm, tl = facts["production_orders"]["numbers"], facts["maintenance"]["numbers"], facts["maintenance"]["time_link"]["numbers"]
    op, h = po["operation_0020"], pm["press_hours"]
    for text in (f"`AFRU` has\n  {op['confirmation_rows']} rows for it: {op['yield_over_all_rows']:g} summed plainly, {op['yield_without_cancelled']:g} without",
                 f"to the operation's own total, {op['yield_rows_plus_operation_total']:g}.",
                 f"{po['late_operations']['without_the_order_category']} without the order category, {po['late_operations']['production_or_process']} with it",
                 f"Over all confirmations {po['hours_confirmed']['all_rows']:g} hours; {po['hours_confirmed']['without_cancelled']:g} without",
                 f"The duration column summed: {h['duration_column_summed']:g},", f"by the unit: {h['converted_by_unit']:g} hours",
                 f"Each stop once: {h['once_per_stop']:g} hours", f"08:00: {h['once_per_stop_with_the_open_one']:g} hours",
                 f"{tl['stops']} stops and {tl['operations']} operations", f"in {tl['pairs']} pairs",
                 f"{tl['stops_in_no_operation']} stop fell in no operation"):
        assert text in PAGE, text
    for rule in sap_plant.RULES:
        assert f"| {rule} | `" in PAGE


def test_the_public_page_names_the_tables_and_claims_nothing():
    text = (ROOT / "fabric_backend" / "page_templates" / "systems" / "sap.md").read_text(encoding="utf-8")
    for name in ("`AUFK`", "`AFVC`", "`QMIH`", "`EQUZ`", "No key leads from a stopped machine"):
        assert name in text
    new = PAGE[PAGE.index("## Deeper production, and maintenance"):PAGE.index("## Sources")]
    for word in ("certified", "validated", "verified by SAP", "official", "partner", "compatible", "works with", "integrated with", "proven",
                 "seamless", "one-click", "the only"):
        assert word not in new.lower() and word not in text.lower(), word
