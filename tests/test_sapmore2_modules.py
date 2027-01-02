"""SAPMORE2 (2 January 2027): three more SAP modules behind KRUSGRAPH_SAP_MODULES (projects, purchase requisitions,
foreign trade data), their row checks RC33 to RC41 and their samples; the links from an inspection lot and a quality
notification; one line in the sap_pack_draft summary for a source with both kinds of warehouse; and a draft over the
tables of every module that loses no link and no table. Everything runs on invented rows in SQLite; nothing reads Fabric
or an SAP system."""
import hashlib
import json
import os
import re
from pathlib import Path

import jsonschema
import pytest

from fabric_backend import (infer, row_checks, sap_draft_fit, sap_links, sap_modules as M, sap_modules_demo as D0, sap_modules_more as X1,
                            sap_modules_more2 as X, sap_modules_more2_demo as D, sap_modules_more_demo as D1, sap_pack)
from fabric_backend.schema import Schema
from test_e2e2_second_company import _db

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "docs" / "SAP-MODULES-MORE.md").read_text(encoding="utf-8")
FLAT = " ".join(PAGE.split())
ADDED = {"PROJ", "PRPS", "EIKP", "EIPO"}       # EBAN is in the pack without the switch: the planning module adds a link, traps and row checks to it
NAMES = ["projects", "planning", "foreign_trade"]
LIMIT = 60000                                  # server.MAX_RESULT_CHARS, the bound of the sap_pack_draft answer


@pytest.fixture(autouse=True)
def switches(monkeypatch):
    for name in (M.FLAG, sap_links.FLAG, row_checks.FLAG):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv(M.FLAG, "1")


def _digest(pack) -> str:
    return hashlib.sha256(json.dumps(pack, sort_keys=True).encode()).hexdigest()


# ------------------------------------------------------------------ off by default ---------------------------------
def test_without_the_switch_the_pack_is_the_shipped_one(monkeypatch):
    off = _digest(sap_pack.load("sap"))
    assert off == _digest(sap_pack.shipped("sap")) and not ADDED & set(sap_pack.load("sap")["tables"])
    assert all(sap_pack.pack_table(t) is None for t in ADDED)
    monkeypatch.setenv(M.FLAG, "1")
    assert ADDED <= set(sap_pack.load("sap")["tables"]) and sap_pack.pack_table("EIPO") == "EIPO"
    monkeypatch.delenv(M.FLAG)
    assert _digest(sap_pack.load("sap")) == off and sap_pack.pack_table("EIPO") is None


@pytest.mark.parametrize("sample", D.SAMPLES)
def test_without_the_switch_a_sample_is_planned_and_drafted_as_before(sample, monkeypatch):
    p = infer.plan(D.schema(sample))
    assert not set((p.pack or {}).get("tables", {}).values()) & ADDED
    draft = json.dumps(sap_pack.draft(p, source_name="sap"), default=str)
    assert "both SAP ERP Warehouse Management and EWM" not in draft and not re.search(r'"pack_table": "(PROJ|PRPS|EIKP|EIPO)"', draft)
    assert not [r for r in p.relationships if (r.source, r.target) == ("EBAN", "EKPO")]
    monkeypatch.setenv(row_checks.FLAG, "1")
    assert not [c for c in row_checks.candidates(p) if c["rule"] in X.RULES]


# ------------------------------------------------------------------ the module files -------------------------------
def test_the_module_files_follow_the_pack_format_and_name_a_page_for_everything():
    schema = json.loads((sap_pack.PACKS / "pack.schema.json").read_text(encoding="utf-8"))
    assert [m["module"] for m in X.modules()] == NAMES and {t["name"] for m in X.modules() for t in m["tables"]} == ADDED | {"EBAN"}
    assert not set(X.FILES) & set(X1.FILES) and sorted(f.stem for f in X.DIR.glob("*.json")) == sorted(X.FILES + X1.FILES)
    for m in X.modules():
        jsonschema.validate(m, schema)
        assert m["pack"] == "sap" and m["status"] == "documented" and "has been checked against an SAP system" in m["status_note"]
        cited = {s for part in ("tables", "relationships", "traps") for x in m[part] for s in x["sources"]}
        assert cited == set(m["sources"]), m["module"]
        for s in m["sources"].values():
            assert s["url"].startswith("https://help.sap.com/docs/") and s["fetched"] is True and s["note"].startswith("Read 2 January 2027. ")
            assert s["url"] in PAGE, s["url"]


def test_the_pack_with_the_modules_has_no_problem(on):
    p = sap_pack.load("sap")
    assert sap_pack.problems(p) == []
    names = [m["module"] for m in p["modules"]]
    at = names.index(X1.FILES[0])
    assert names[at:at + 7] == list(X1.FILES) + NAMES and names[-4:] == [m["module"] for m in M.modules()][-4:]    # after SAPMORE1's, before the first modules
    assert all(p["tables"][t]["module"] in NAMES for t in ADDED)
    mine = next(t for m in X.modules() for t in m["tables"] if t["name"] == "EBAN")
    assert p["tables"]["EBAN"]["module"] == "procure_to_pay" and p["tables"]["EBAN"]["key"] == mine["key"]         # the pack's own entry is kept
    homes = {t["id"]: t["module"] for t in p["traps"] if t.get("id", "").startswith(("pl_", "ps_", "ft_"))}
    assert len(homes) == 19 and {homes["pl_open_is_a_quantity"], homes["ps_two_budgets"], homes["ft_code_is_copied"]} == {"procure_to_pay", "projects", "foreign_trade"}
    assert all(p["tables"][t]["module"] not in NAMES for t in ("AUFK", "EKPO", "LIKP", "VBRK", "T001", "COEP"))    # what the pack had is not replaced


def test_no_link_is_made_twice_and_every_target_is_a_key(on):
    p = sap_pack.load("sap")
    mine = [r for r in p["relationships"] if r.get("module") in NAMES]
    assert sum(len(m["relationships"]) for m in X.modules()) == 12 and len(mine) == 10      # two of planning's three were in the pack already
    assert len({(r["source"], tuple(r["source_cols"]), r["target"]) for r in p["relationships"]}) == len(p["relationships"])
    for r in mine:
        assert p["tables"][r["target"]]["key"] == r["target_cols"], r
    links = {(r["source"], r["target"]) for r in mine}
    assert {("PRPS", "PROJ"), ("AUFK", "PRPS"), ("EBAN", "EKPO"), ("EIPO", "EIKP"), ("LIKP", "EIKP"), ("VBRK", "EIKP")} <= links
    assert not [r for r in p["relationships"] if "OBJNR" in r["source_cols"] + r["target_cols"]]       # the object number is a trap, not a link


def test_an_inspection_lot_and_a_notification_name_what_they_were_made_for(on):
    p = sap_pack.load("sap")
    got = {(r["source"], tuple(r["source_cols"][1:]), r["target"]): r for r in p["relationships"] if r.get("module") == "quality_batch"}
    for key in (("QALS", ("AUFNR",), "AUFK"), ("QALS", ("EBELN", "EBELP"), "EKPO"), ("QALS", ("MBLNR", "MJAHR"), "MKPF"), ("QALS", ("LS_VBELN",), "LIKP"),
                ("QMEL", ("KUNUM",), "KNA1"), ("QMEL", ("LIFNUM",), "LFA1"), ("QMEL", ("VBELN",), "VBAK"), ("QMEL", ("LS_VBELN",), "LIKP"),
                ("QMEL", ("EBELN", "EBELP"), "EKPO"), ("QMEL", ("MATNR",), "MARA")):
        r = got[key]
        assert r["optional"] is True and r["condition"] and p["tables"][r["target"]]["key"] == r["target_cols"], key
        assert set(r["sources"]) <= {"sap_qb_lot_fields", "sap_qb_notification_fields"}
    assert not [k for k in got if {k[0], k[2]} == {"QALS", "QMEL"}]                                  # no page read joins the two


def test_no_employee_data_is_in_the_modules():
    """Time sheets and the people on a project are left out; the two name columns the pack marks are masked by rule P1."""
    text = json.dumps(X.modules())
    assert not re.search(r'"(ERNAM|AENAM|USNAM|BNAME|PERNR|VERNR|ASTNR|AFNAM|ERNAM_AUS)"', text)
    assert not {"CATSDB", "PA0001", "AFRU", "PRPS_R"} & {t["name"] for m in X.modules() for t in m["tables"]}
    marked = {(t["name"], c["column"], c["rule"]) for m in X.modules() for t in m["tables"] for c in t.get("personal", [])}
    assert marked == {(t, c, "P1") for t in ("PROJ", "PRPS") for c in ("VERNA", "ASTNA")}
    for sample in D.SAMPLES:
        assert not {"VERNA", "ASTNA", "VERNR", "ERNAM", "AFNAM"} & {c for cols, _t, _r in D.tables(sample).values() for c in cols}


def test_what_is_left_out_is_named():
    for name in ("PRHI", "PRTE", "MLST", "RPSCO", "BPGE", "BPJA", "EBKN", "PLAF", "PBIM", "PBED", "MDKP", "MDTB", "EIUV", "/SAPSLL/CUHD", "VEDA", "QMFE", "MSR_D_HEAD"):
        assert f"`{name}`" in PAGE, name
    assert not {"PRTE", "RPSCO", "PLAF", "EIUV", "VEDA", "QMFE"} & set(json.loads(json.dumps([t["name"] for m in X.modules() for t in m["tables"]])))
    assert "Service and returns have no module of their own" in FLAT and "`UKM_TOTALS`, `PROJ` and `PRPS`" in FLAT


# ------------------------------------------------------------------ the samples ------------------------------------
@pytest.fixture(scope="module")
def facts():
    return {n: D.facts(n) for n in D.SAMPLES}


@pytest.mark.parametrize("sample", D.SAMPLES)
def test_a_sample_gives_its_expected_findings(sample, facts):
    f, want = facts[sample], D.EXPECTED[sample]
    assert f["tables"] == want["tables"] and f["keys_unique"] == f["keys_checked"] == want["tables"]
    assert all(k["rule"] == "SAP pack" for k in f["keys"].values()) and f["keyless"] == []
    assert all(link["rule"] == "SAP pack" for link in f["links"])
    assert [(o["source"], o["target"], o["orphans"]) for o in f["orphans"]] == want["orphans"]
    assert {r["rule"]: r["found"] for r in f["row_checks"]} == want["row_checks"]
    assert f["numbers"] == want["numbers"]
    assert (ADDED | {"EBAN"}) & set(f["pack_tables"])


def test_the_samples_leave_the_switches_as_they_were(monkeypatch):
    D.facts("planning")
    assert M.FLAG not in os.environ and row_checks.FLAG not in os.environ
    monkeypatch.setenv(M.FLAG, "0")
    D.facts("planning")
    assert os.environ[M.FLAG] == "0"


def test_every_column_of_a_key_or_link_is_in_the_sample(on):
    p = sap_pack.load("sap")
    for sample in D.SAMPLES:
        tables = {sap_pack.pack_table(t) or t: cols for t, (cols, _types, _rows) in D.tables(sample).items()}
        for t, cols in tables.items():
            assert set(p["tables"][t]["key"]) <= set(cols), (sample, t)
        for r in p["relationships"]:
            if r.get("module") in NAMES and r["source"] in tables and r["target"] in tables:
                assert set(r["source_cols"]) <= set(tables[r["source"]]) and set(r["target_cols"]) <= set(tables[r["target"]]), (sample, r)


# ------------------------------------------------------------------ row checks RC33 to RC41 ------------------------
def _checked(monkeypatch, tables, modules=True, numbers=()):
    monkeypatch.setenv(row_checks.FLAG, "1")
    monkeypatch.setenv(M.FLAG, "1") if modules else monkeypatch.delenv(M.FLAG, raising=False)
    typed = {t: ({c: "decimal" if c in numbers else "nvarchar" for c in cols}, rows) for t, (cols, rows) in tables.items()}
    s, ex = _db(typed, "sap")
    p = infer.plan(s, execute=ex)
    done = row_checks.check(p, ex) or {}
    assert "not_counted" not in done
    return {f["rule"]: (f["found"], f["what"]) for f in done.get("findings", [])}


def test_wbs_elements_that_take_no_postings_and_a_project_without_a_finish(monkeypatch):
    proj = (["MANDT", "PSPNR", "PSPID", "PLSEZ"], [("100", "1", "P-1", "2026-12-31"), ("100", "2", "P-2", None), ("100", "3", "P-3", "0000-00-00")])
    wbs = (["MANDT", "PSPNR", "PSPHI", "BELKZ", "XSTAT"], [("100", "11", "1", "X", ""), ("100", "12", "1", " ", ""), ("100", "13", "2", "X", "X"), ("100", "14", "2", None, None)])
    got = _checked(monkeypatch, {"PROJ": proj, "PRPS": wbs})
    assert {k: v[0] for k, v in got.items()} == {"RC33": 1, "RC34": 2, "RC35": 2}
    assert "1 of 4 WBS elements in PRPS is statistical" in got["RC33"][1] and "2 of 4 WBS elements in PRPS are not account assignment elements" in got["RC34"][1]
    assert "2 of 3 projects in PROJ have no planned finish" in got["RC35"][1]
    assert _checked(monkeypatch, {"PROJ": proj, "PRPS": wbs}, modules=False) == {}
    assert set(_checked(monkeypatch, {"PROJ": (proj[0][:3], [r[:3] for r in proj[1]]), "PRPS": (wbs[0][:4], [r[:4] for r in wbs[1]])})) == {"RC34"}


def test_requisition_items_deleted_closed_short_or_ordered_in_part(monkeypatch):
    cols = ["MANDT", "BANFN", "BNFPO", "MENGE", "BSMNG", "LOEKZ", "EBAKZ"]
    rows = [("100", "1", "10", 10, 10, "", ""), ("100", "2", "10", 10, 4, "", ""), ("100", "3", "10", 10, 0, "X", ""), ("100", "4", "10", 10, 2, "", "X"),
            ("100", "5", "10", 10, 3, "X", ""), ("100", "6", "10", 10, 12, "", "X")]
    plant = (["MANDT", "WERKS"], [("100", "1000")])
    got = _checked(monkeypatch, {"T001W": plant, "EBAN": (cols, rows)}, numbers=("MENGE", "BSMNG"))
    assert {k: v[0] for k, v in got.items()} == {"RC36": 2, "RC37": 1, "RC38": 1}          # a deleted or closed item is not counted as ordered in part
    assert "2 of 6 requisition items in EBAN are deleted" in got["RC36"][1] and "is closed (EBAKZ) with less ordered than asked for (BSMNG, MENGE)" in got["RC37"][1]
    assert "1 of 6 requisition items in EBAN is ordered in part" in got["RC38"][1]
    assert _checked(monkeypatch, {"T001W": plant, "EBAN": (cols, rows)}, modules=False) == {}
    short = _checked(monkeypatch, {"T001W": plant, "EBAN": (cols[:5], [r[:5] for r in rows])}, numbers=("MENGE", "BSMNG"))
    assert {k: v[0] for k, v in short.items()} == {"RC38": 3}                               # without the two indicators the rule counts by the quantities alone


def test_foreign_trade_items_without_a_code_or_a_value_and_headers_not_complete(monkeypatch):
    head = (["MANDT", "EXNUM", "AUSOK"], [("100", "1", "X"), ("100", "2", ""), ("100", "3", None)])
    item = (["MANDT", "EXNUM", "EXPOS", "STAWN", "GRWRT"], [("100", "1", "10", "84224000", 5), ("100", "1", "20", " ", 5), ("100", "2", "10", "84224000", 0), ("100", "3", "10", None, None)])
    got = _checked(monkeypatch, {"EIKP": head, "EIPO": item}, numbers=("GRWRT",))
    assert {k: v[0] for k, v in got.items()} == {"RC39": 2, "RC40": 2, "RC41": 2}
    assert "2 of 4 foreign trade items in EIPO have no commodity code" in got["RC39"][1] and "2 of 3 foreign trade headers in EIKP are not complete" in got["RC40"][1]
    assert "not free goods" in got["RC41"][1]
    assert _checked(monkeypatch, {"EIKP": head, "EIPO": item}, modules=False) == {}


def test_the_rules_are_counts_only_and_are_named_where_the_others_are():
    text = (ROOT / "fabric_backend" / "row_checks.py").read_text(encoding="utf-8")
    assert X.RULES == tuple(f"RC{n}" for n in range(33, 42)) and not set(X.RULES) & (set(M.RULES) | set(X1.RULES)) and "RC33 to RC41" in text
    from fabric_backend.dialects import TSQL
    for rule, (table, _kind, names, _what) in X._SPEC.items():
        assert f"| {rule} | {table} |" in X.__doc__ and f"| {rule} | `{table}` |" in PAGE
        c = {"rule": rule, "table": table, "column": names[0], "columns": list(names), "live": ["LOEKZ", "EBAKZ"] if rule == "RC38" else []}
        q = X.sql(c, "sap", TSQL)
        assert q.startswith("SELECT COUNT_BIG(*) AS n, SUM(CASE WHEN ") and q.count(";") == 0 and "SELECT *" not in q and q.count("SELECT") == 1
        for hits in (1, 2):
            said = X.words(c, 5, hits)
            assert said.startswith(f"{hits} of 5 ") and f" in {table} " in said and not re.search(r"\d{3,}", said)


# ------------------------------------------------------------------ sap_pack_draft -------------------------------
def _draft(schema):
    d = sap_pack.draft(infer.plan(schema), source_name="sap")
    return json.loads(json.dumps(d, default=str)), json.loads(sap_draft_fit.fit(d, LIMIT))


def _links(out: dict) -> set[str]:
    long = {f"{r['source']} ({', '.join(r['source_cols'])}) -> {r['target']} ({', '.join(r['target_cols'])})" for r in out["relationships"]}
    return long | {line.split("), ")[0] + ")" for line in out.get("relationships_short", [])}


def _every() -> Schema:
    every = Schema(schema="sap")
    for demo in (D0, D1, D):
        for sample in demo.SAMPLES:
            for name, table in demo.schema(sample).tables.items():
                every.tables.setdefault(name, table)
    return every


def test_the_summary_says_when_a_source_holds_both_kinds_of_warehouse(monkeypatch):
    both, ewm = D1.schema("warehouse_wm"), D0.schema("warehouse_ewm")
    off = sap_pack.draft(infer.plan(both), source_name="sap")["summary"]
    assert "Warehouse Management" not in off                                          # with the switch off the summary is as it was
    monkeypatch.setenv(M.FLAG, "1")
    said = sap_pack.draft(infer.plan(both), source_name="sap")["summary"]
    assert said.endswith(X1.warehouse(["LTAP", "SCWM_ORDIM_C"])["note"]) and "both SAP ERP Warehouse Management and EWM" in said and "count differently" in said
    for one in (ewm, D1.schema("transport"), D.schema("planning")):
        assert "Warehouse Management and EWM" not in sap_pack.draft(infer.plan(one), source_name="sap")["summary"]


@pytest.mark.parametrize("sample", D.SAMPLES)
def test_the_draft_of_one_module_keeps_every_table_and_link_whole(sample, on):
    whole, sent = _draft(D.schema(sample))
    assert "truncated" not in sent and len(json.dumps(sent, indent=2)) <= LIMIT
    assert sent["tables"] == whole["tables"] and sent["relationships"] == whole["relationships"]
    assert {t["pack_table"] for t in sent["tables"]} >= (ADDED | {"EBAN"}) & {sap_pack.pack_table(t) for t in D.tables(sample)}
    here = {t["module"] for t in whole["tables"]}
    assert all("text" in t for t in sent["traps"] if t.get("module") in here)          # the traps of its own modules keep their text
    if sent != whole:
        assert len(sent["left_out"]) == 2 and "trap(s) about modules this schema has no table of" in sent["left_out"][0]


def test_with_the_tables_of_every_module_in_one_source_no_link_and_no_table_is_lost(on):
    every = _every()
    whole, sent = _draft(every)
    size = len(json.dumps(whole, indent=2))
    assert len(every.tables) == 50 and 140_000 < size < 160_000                        # 147,647 characters when this was written
    text = json.dumps(sent, indent=2)
    assert len(text) <= LIMIT and "truncated" not in sent                              # the general cut, which drops list items, is not reached
    assert len(whole["tables"]) == 49 and len(whole["relationships"]) == 72
    assert _links(sent) == _links(whole) and len(_links(whole)) == 72
    assert len(sent["relationships"]) + len(sent.get("relationships_short", [])) == 72
    assert len(sent["tables"]) + len(sent.get("tables_short", [])) == 49
    named = {t["pack_table"] for t in sent["tables"]} | {line.split(" = ")[1].split(",")[0] for line in sent.get("tables_short", [])}
    assert named == {t["pack_table"] for t in whole["tables"]} and ADDED <= named
    assert {t["module"] for t in whole["tables"]} >= (set(NAMES) - {"planning"}) | set(X1.FILES) | {"inventory", "production", "warehouse_ewm"}
    assert len(sent["not_applied"]) + len(sent.get("not_applied_short", [])) == len(whole["not_applied"])
    assert [t["title"] for t in sent["traps"]] == [t["title"] for t in whole["traps"]]
    assert set(sent["sources"]) == set(whole["sources"]) and all(s["url"].startswith("https://") for s in sent["sources"].values())
    said = " | ".join(sent["left_out"])
    for part in ("the text of all", "the note on", "the long form of all 72 link(s)", "none is dropped", "the long form of all 49 table(s)",
                 "link(s) listed but not applied: each is one line under not_applied_short", "the title of all"):
        assert part in said, part
    assert sent["left_out"][-1] == sap_draft_fit.HOW and sent["summary"] == whole["summary"] and "Warehouse Management and EWM" in sent["summary"]


def test_the_two_last_steps_come_after_the_others_and_each_says_what_it_took():
    body = {"sources": {"s": {"title": "t" * 200, "url": "https://help.sap.com/docs/x", "fetched": True}},
            "tables": [{"table": "a", "pack_table": "A", "key": ["K"], "module": "m1", "sources": ["s"]}],
            "relationships": [{"source": "a", "source_cols": ["X"], "target": "a", "target_cols": ["K"], "cardinality": "many-to-one", "in_plan": "SAP pack", "sources": ["s"]}],
            "not_applied": [{"source": "a", "target": "b", "pack_source_cols": ["MANDT", "Y"], "why": "columns missing: a.Y", "cardinality": "many-to-one",
                             "sources": ["s"], "module": "m1", "kind": "key"}] * 2,
            "traps": []}
    seen = [left[-1] for _b, left in sap_draft_fit.steps(body)]
    assert seen[-2:] == ["the long form of all 2 link(s) listed but not applied: each is one line under not_applied_short", "the title of all 1 source(s); each keeps its address"]
    last = [b for b, _left in sap_draft_fit.steps(body)][-1]
    assert last["not_applied"] == [] and last["not_applied_short"] == ["a (MANDT, Y) -> b: columns missing: a.Y; sources: s"] * 2
    assert last["sources"] == {"s": {"url": "https://help.sap.com/docs/x", "fetched": True}}
    sizes = [len(json.dumps(b, indent=2)) for b, _left in sap_draft_fit.steps(body)]
    assert sizes == sorted(sizes, reverse=True)


# ------------------------------------------------------------------ the page ---------------------------------------
def test_the_page_quotes_what_the_samples_give(facts):
    for n, x in facts.items():
        row = next(ln for ln in PAGE.splitlines() if ln.startswith(f"| `{n}` |"))
        assert f"| {x['tables']} |" in row and f"{x['keys_unique']} of {x['keys_checked']} keys unique" in row
        assert f"{x['links_held']} of {x['links_checked']} links hold" in row
        for r in x["row_checks"]:
            assert f"{r['rule']}: {r['found']} " in row, (n, r["rule"])
    pj, pl, ft = (facts[n]["numbers"] for n in D.SAMPLES)
    g, p100, seven = (lambda v: f"{v:g}"), pj["p100"], pl["item_7"]
    for text in (f"The sample has {pj['projects']} projects and {pj['wbs_elements']} WBS elements", f"{pj['planned_finish_passed']} projects have a planned finish",
                 f"so {pj['late']} is late", f"{pj['without_a_planned_finish']} project has no planned finish", f"sum to {g(p100['on_wbs_elements'])}.",
                 f"carries {g(p100['on_its_networks'])} more", f"{g(p100['booked'])} is booked on the project", f"alone show {g(p100['with_the_plan_version'])}.",
                 f"finds {pj['found_by_the_visible_number']} of the sample's {pj['found_by_the_internal_number']} WBS elements",
                 f"The sample's {pj['cost_lines']} lines sum to {g(pj['all_rows'])}, and {pj['lines_of_no_project']} of them are on a cost center",
                 f"Of the {pj['orders']} orders in the sample, {pj['networks']} are networks and {pj['orders_on_a_wbs_element']} name a WBS element",
                 f"The sample has {pl['items']} requisition items", f"{g(pl['asked_for'])} pieces are asked for and {g(pl['ordered'])} are ordered: {g(pl['plain_difference'])} by subtraction",
                 f"{g(pl['on_deleted_items'])} pieces are on a deleted item. {g(pl['given_up'])} are the rest", f"{g(pl['waiting'])} pieces are waiting, on {pl['items_waiting']} items",
                 f"made from are {pl['items_by_status_n']}, with {g(pl['waiting_by_status_n'])} pieces", f"{pl['items_with_an_rfq_only']} of them has a request for quotation",
                 f"ordered with {seven['orders']} purchase orders, {g(seven['ordered_by_the_link'])} pieces in all", f"names holds {g(seven['on_the_order_it_names'])} of them",
                 f"The sample has {ft['deliveries']} deliveries, {ft['deliveries_abroad']} of them to a customer abroad, and {ft['with_foreign_trade_data']} with foreign trade data",
                 f"{ft['deliveries_lacking_a_code']} delivery has an item without a commodity code", f"{ft['materials_lacking_a_code']} material has no code in its plant",
                 f"{ft['items_without_a_value']} item has no statistical value", f"{ft['invoices_with_their_own_data']} invoice has its own",
                 f"sum to {g(ft['value_plain_sum'])}, where the deliveries carry {g(ft['value_of_the_deliveries'])} and the invoices are for {g(ft['value_of_the_invoices'])}",
                 f"{ft['headers_not_complete']} of {ft['headers']} in the sample"):
        assert text in FLAT, text
    q = D1.facts("quality_batch")
    assert f"{q['links_held']} of {q['links_checked']} links hold: 1 lot names" in FLAT


def test_the_page_and_the_other_pages_name_the_three_modules():
    for head in ("## Projects", "## Purchase requisitions", "## Foreign trade data"):
        assert f"\n{head}\n" in PAGE
    assert "off by default" in PAGE and "A pack is not a connector" in PAGE and "not affiliated with SAP" in PAGE
    assert not re.search(r"purple|lilac|violet|fill:|stroke:", PAGE, re.I)
    assert not re.search(r"\b(certified|validated|verified|official|partnership|compatible|seamless|proven)\b", PAGE, re.I)
    assert "Time sheets and the people who work on a project are not read" in FLAT
    both = (ROOT / "docs" / "SWITCHES.md").read_text(encoding="utf-8") + (ROOT / "docs" / "OPERATIONS.md").read_text(encoding="utf-8")
    assert "RC7 to RC41" in both and "purchase requisitions" in both and "foreign trade" in both
    for name in ("docs/systems/SAP.md", "fabric_backend/page_templates/systems/sap.md"):
        text = " ".join((ROOT / name).read_text(encoding="utf-8").split())
        assert "purchase requisitions" in text and "foreign trade" in text and "SAP-MODULES-MORE.md" in text, name
    live = (ROOT / "docs" / "LIVE-TEST.md").read_text(encoding="utf-8")
    assert "SAPMORE2 (2 January 2027" in live and "Not yet tried live" in live
