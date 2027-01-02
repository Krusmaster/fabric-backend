"""SAPMOD1 (1 January 2027): the SAP modules for inventory, EWM and production behind KRUSGRAPH_SAP_MODULES, their row
checks and their samples. Everything runs on invented rows in SQLite; nothing reads Fabric or an SAP system."""
import hashlib
import json
import re
from pathlib import Path

import jsonschema
import pytest

from fabric_backend import infer, row_checks, sap_links, sap_modules as M, sap_modules_demo as D, sap_pack, pack_manifest
from test_e2e2_second_company import _db

ROOT = Path(__file__).resolve().parents[1]
EWM = {"/SCWM/ORDIM_C", "/SCWM/ORDIM_O", "/SCWM/WHO", "/SCWM/LAGP", "/SCDL/DB_PROCH_O", "/SCDL/DB_PROCI_O", "/SCDL/DB_PROCH_I", "/SCDL/DB_PROCI_I",
       "/SCDL/DB_DLVH_O", "/SCDL/DB_DLVI_O"}
ADDED = {"MKPF", "MSEG", "MATDOC", "MARC", "MARD", "MBEW", "MARM", "AFKO", "AFPO", "RESB", "AFRU", "MAST"} | EWM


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
    assert sap_pack.pack_table("/SCWM/ORDIM_C") is None and sap_pack.pack_table("MSEG") is None
    monkeypatch.setenv(M.FLAG, "1")
    assert ADDED <= set(sap_pack.load("sap")["tables"]) and sap_pack.pack_table("MSEG") == "MSEG"
    assert _digest(sap_pack.shipped("sap")) == off                      # the files as shipped: the manifest and the skill read these
    monkeypatch.delenv(M.FLAG)
    assert _digest(sap_pack.load("sap")) == off and sap_pack.pack_table("MSEG") is None     # no answer is kept from when it was on


@pytest.mark.parametrize("value,want", [("1", True), ("true", True), ("on", True), ("0", False), ("", False), ("no", False)])
def test_the_switch_reads_the_usual_words(monkeypatch, value, want):
    monkeypatch.setenv(M.FLAG, value)
    assert M.on() is want


@pytest.mark.parametrize("sample", D.SAMPLES)
def test_without_the_switch_a_sample_is_planned_as_any_unknown_tables(sample, monkeypatch):
    s = D.schema(sample)
    p = infer.plan(s)
    known = set((p.pack or {}).get("tables", {}).values())
    assert not known & ADDED
    monkeypatch.setenv(row_checks.FLAG, "1")
    assert not [c for c in row_checks.candidates(p) if c["rule"] in M.RULES]


def test_the_manifest_of_the_shipped_pack_does_not_change_with_the_switch(on):
    current = pack_manifest.load("sap")
    assert pack_manifest.problems(current, "sap") == []
    assert pack_manifest.render(pack_manifest.regenerate("sap", current)) == pack_manifest.path("sap").read_text(encoding="utf-8")
    assert not re.search(r"MSEG|SCWM|AFKO", (sap_pack.PACKS / "sap" / "manifest.yaml").read_text(encoding="utf-8"))


# ------------------------------------------------------------------ the module files -------------------------------
def test_the_module_files_follow_the_pack_format_and_name_a_page_for_everything():
    schema = json.loads((sap_pack.PACKS / "pack.schema.json").read_text(encoding="utf-8"))
    assert [m["module"] for m in M.modules()] == ["inventory", "maintenance", "production", "warehouse_ewm"]
    for m in M.modules():
        jsonschema.validate(m, schema)
        assert m["status"] == "documented" and "has been checked against an SAP system" in m["status_note"]
        cited = set()
        for x in m["tables"] + m["relationships"] + m["traps"]:
            assert x["sources"] and set(x["sources"]) <= set(m["sources"]), x
            cited |= set(x["sources"])
        assert cited == set(m["sources"])
        for s in m["sources"].values():
            assert s["url"].startswith("https://help.sap.com/docs/") and s["fetched"] is True and re.match(r"Read (1|2|1 and 2) January 2027\. ", s["note"])
            assert s["publisher"] == "SAP"


def test_the_pack_with_the_modules_has_no_problem(on):
    p = sap_pack.load("sap")
    assert sap_pack.problems(p) == []
    assert [m["module"] for m in p["modules"]][-4:] == ["inventory", "maintenance", "production", "warehouse_ewm"]
    assert all(p["tables"][t]["module"] in ("inventory", "production", "warehouse_ewm") for t in ADDED)
    assert p["tables"]["MATDOC"]["variants"] == ["s4hana"] and p["tables"]["MATDOC"]["key"] == ["MANDT", "KEY1", "KEY2", "KEY3", "KEY4", "KEY5", "KEY6"]
    assert p["tables"]["MSEG"]["key"] == ["MANDT", "MBLNR", "MJAHR", "ZEILE"] and p["tables"]["/SCWM/ORDIM_C"]["key"] == ["MANDT", "LGNUM", "TANUM", "TAPOS"]


def test_no_link_is_made_that_no_page_states(on):
    """The hop from a warehouse request's GUID or number to the ERP delivery, from a task to its request, and the stock and
    bill of material tables without a stated key are left to the rows."""
    p = sap_pack.load("sap")
    for left_out in ("/SCWM/QUAN", "/LIME/NQUAN", "/SCWM/AQUA", "/SCWM/HUHDR", "/SCWM/HUREF", "/SCDL/DB_REFDOC", "T156", "MCHB", "STKO", "STPO"):
        assert left_out not in p["tables"]
    links = {(r["source"], r["target"]) for r in p["relationships"]}
    assert not [x for x in links if x[0].startswith("/SCDL/") and x[1] in ("LIKP", "LIPS")]
    assert not [x for x in links if x[0].startswith("/SCWM/") and x[1].startswith("/SCDL/")]


def test_both_sap_switches_together(monkeypatch, on):
    alone = sap_pack.load("sap")
    monkeypatch.setenv(sap_links.FLAG, "1")
    p = sap_pack.load("sap")
    assert sap_pack.problems(p) == [] and p["tables"]["MARD"] == alone["tables"]["MARD"] and p["tables"]["MARD"]["module"] == "inventory"
    links = [(r["source"], tuple(r["source_cols"]), r["target"]) for r in p["relationships"]]
    assert len(links) == len(set(links)) and ("MARD", ("MANDT", "MATNR"), "MARA") in links and ("LFB1", ("MANDT", "BUKRS", "AKONT"), "SKB1") in links


# ------------------------------------------------------------------ names with a slash -----------------------------
@pytest.mark.parametrize("name", ["/SCWM/ORDIM_C", "SCWM_ORDIM_C", "_SCWM_ORDIM_C", "scwm__ordim_c", "bronze.sap_scwm_ordim_c", "dbo.[/SCWM/ORDIM_C]",
                                  "P01_SCWM_ORDIM_C", "scwm_ordim_c_800"])
def test_a_namespace_table_is_known_however_the_slashes_were_landed(on, name):
    assert sap_pack.pack_table(name) == "/SCWM/ORDIM_C"


@pytest.mark.parametrize("name", ["ORDIM_C", "SCWM_ORDIM", "ORDIM_C_SCWM", "0SCWM0ORDIM_C"])
def test_a_name_without_the_namespace_is_not_guessed(on, name):
    assert sap_pack.pack_table(name) is None


def test_the_warehouse_sample_gives_the_same_answer_under_saps_own_names():
    landed, own = D.facts("warehouse_ewm"), D.facts("warehouse_ewm", slashes=True)
    assert set(own["keys"]) == {"/SCWM/LAGP", "/SCWM/WHO", "/SCWM/ORDIM_C", "/SCWM/ORDIM_O", "/SCDL/DB_PROCH_O", "/SCDL/DB_PROCI_O"}
    name = lambda t: t.replace("/SCWM/", "SCWM_").replace("/SCDL/", "SCDL_")
    assert {name(t): k for t, k in own["keys"].items()} == landed["keys"]
    assert [(name(o["source"]), name(o["target"]), o["orphans"]) for o in own["orphans"]] == [(o["source"], o["target"], o["orphans"]) for o in landed["orphans"]]
    assert [(r["rule"], r["found"]) for r in own["row_checks"]] == [(r["rule"], r["found"]) for r in landed["row_checks"]]
    assert own["numbers"] == landed["numbers"]


# ------------------------------------------------------------------ the samples ------------------------------------
@pytest.mark.parametrize("sample", D.SAMPLES)
def test_a_sample_gives_its_expected_findings(sample):
    f, want = D.facts(sample), D.EXPECTED[sample]
    assert f["tables"] == want["tables"] == len(f["pack_tables"]) and f["keyless"] == []
    assert all(k["rule"] == "SAP pack" for k in f["keys"].values()) and f["keys_unique"] == f["keys_checked"] == f["tables"]
    assert all(x["rule"] == "SAP pack" for x in f["links"])
    assert sorted((o["source"], o["target"], o["orphans"]) for o in f["orphans"]) == sorted(want["orphans"])
    assert f["links_checked"] - f["links_held"] == len(want["orphans"])
    assert {r["rule"]: r["found"] for r in f["row_checks"]} == want["row_checks"]
    for k, v in want.items():
        if k not in ("tables", "orphans", "row_checks"):
            got = f["numbers"][k]
            assert ({x: got[x] for x in v} if isinstance(v, dict) else got) == v, k


def test_the_numbers_the_documentation_quotes():
    inv, s4, ewm = (D.facts(n)["numbers"] for n in ("inventory", "inventory_s4", "warehouse_ewm"))
    assert inv["lines_per_week"] == {"50": 5, "51": 3} and inv["stock_over_the_join"] == 290.0
    assert s4["material_1"]["signed_column"] == 90.0
    assert (ewm["picks_on_14_december_utc"], ewm["picks_on_14_december_warehouse"]) == (4, 3)


def test_the_samples_leave_the_switches_as_they_were(monkeypatch):
    import os
    D.facts("production")
    assert M.FLAG not in os.environ and row_checks.FLAG not in os.environ
    monkeypatch.setenv(M.FLAG, "0")
    D.facts("production")
    assert os.environ[M.FLAG] == "0"


def test_every_sample_column_of_a_key_or_link_is_in_the_sample(on):
    """A sample written from the pack carries the key and every link's columns of the tables it has."""
    p = sap_pack.load("sap")
    for sample in D.SAMPLES:
        have = {sap_pack.pack_table(t): set(cols) for t, (cols, _, _) in D.tables(sample).items()}
        assert None not in have, sample
        for t, cols in have.items():
            assert set(p["tables"][t]["key"]) <= cols, (sample, t)


# ------------------------------------------------------------------ the row checks ---------------------------------
def _checked(monkeypatch, tables: dict, modules: bool = True):
    monkeypatch.setenv(row_checks.FLAG, "1")
    if modules:
        monkeypatch.setenv(M.FLAG, "1")
    typed = {t: ({c: "decimal" if c in ("MENGE", "ERFMG", "NISTM", "VSOLM") else "nvarchar" for c in cols}, rows) for t, (cols, rows) in tables.items()}
    s, ex = _db(typed, "sap")
    p = infer.plan(s, execute=ex)
    done = row_checks.check(p, ex) or {}
    assert "not_counted" not in done
    return {f["rule"]: (f["found"], f["what"]) for f in done.get("findings", [])}


_LINE = ["MANDT", "MBLNR", "MJAHR", "ZEILE", "SHKZG", "MENGE", "MEINS", "ERFMG", "ERFME"]
_HEAD = (["MANDT", "MBLNR", "MJAHR"], [("100", "1", "2026")])


@pytest.mark.parametrize("side,unit,want", [("S", "ST", set()), ("H", "ST", {"RC7"}), ("h ", "ST", {"RC7"}), ("S", "KAR", {"RC8"}), ("H", "KAR", {"RC7", "RC8"}),
                                            ("S", "", set()), ("S", "st", set())])
def test_a_movement_line_that_takes_from_stock_or_is_in_another_unit(monkeypatch, side, unit, want):
    got = _checked(monkeypatch, {"MKPF": _HEAD, "MSEG": (_LINE, [("100", "1", "2026", "1", "S", 5, "ST", 5, "ST"), ("100", "1", "2026", "2", side, 5, "ST", 5, unit)])})
    assert set(got) == want
    if "RC7" in got:
        assert got["RC7"][0] == 1 and "1 of 2 lines in MSEG takes from stock" in got["RC7"][1]


def test_the_checks_need_both_switches_and_the_columns(monkeypatch):
    tables = {"MKPF": _HEAD, "MSEG": (_LINE, [("100", "1", "2026", "1", "H", 5, "ST", 5, "KAR")])}
    assert _checked(monkeypatch, tables, modules=False) == {}
    assert set(_checked(monkeypatch, tables)) == {"RC7", "RC8"}
    no_unit = {"MKPF": _HEAD, "MSEG": (_LINE[:7], [("100", "1", "2026", "1", "H", 5, "ST")])}
    assert set(_checked(monkeypatch, no_unit)) == {"RC7"}
    monkeypatch.delenv(row_checks.FLAG)
    assert row_checks.check(infer.plan(D.schema("inventory")), lambda sql: []) is None


def test_matdoc_counts_document_lines_only(monkeypatch):
    cols = ["MANDT", "KEY1", "KEY2", "KEY3", "KEY4", "KEY5", "KEY6", "RECORD_TYPE", "SHKZG", "MENGE", "CANCELLED"]
    row = lambda i, kind, side, x="": ("100", str(i), "", "", "", "", "", kind, side, 5, x)
    got = _checked(monkeypatch, {"MARA": (["MANDT", "MATNR"], [("100", "1")]),
                                 "MATDOC": (cols, [row(1, "MDOC", "S"), row(2, "MDOC", "H", "X"), row(3, "MIG_DELTA", "H"), row(4, "ARC_DELTA", "S")])})
    assert {k: v[0] for k, v in got.items()} == {"RC7": 1, "RC9": 2, "RC10": 1}
    assert "1 of 2 lines" in got["RC7"][1] and "2 of 4 rows in MATDOC are not document lines" in got["RC9"][1] and "1 of 2 lines" in got["RC10"][1]


def test_a_warehouse_task_in_another_unit_or_with_a_difference(monkeypatch):
    cols = ["MANDT", "LGNUM", "TANUM", "TAPOS", "MEINS", "ALTME", "VSOLM", "NISTM"]
    who = (["MANDT", "LGNUM", "WHO"], [("100", "W001", "1")])
    rows = [("100", "W001", "1", "1", "ST", "ST", 5, 5), ("100", "W001", "2", "1", "ST", "KAR", 5, 5), ("100", "W001", "3", "1", "ST", "ST", 5, 4),
            ("100", "W001", "4", "1", "ST", "", 5, 5)]
    for name in ("/SCWM/ORDIM_C", "SCWM_ORDIM_C"):
        got = _checked(monkeypatch, {name.replace("ORDIM_C", "WHO"): who, name: (cols, rows)})
        assert {k: v[0] for k, v in got.items()} == {"RC11": 1, "RC12": 1} and f"1 of 4 tasks in {name}" in got["RC11"][1]


def test_the_rule_numbers_are_the_ones_the_pages_name():
    text = (ROOT / "fabric_backend" / "row_checks.py").read_text(encoding="utf-8") + M.__doc__
    for rule in M.RULES:
        assert f"| {rule} |" in M.__doc__ and rule in text


# ------------------------------------------------------------------ the page and what is beside the pack -----------
PAGE = (ROOT / "docs" / "SAP-MODULES.md").read_text(encoding="utf-8")


def test_the_page_gives_the_packs_keys(on):
    p, seen = sap_pack.load("sap"), set()
    for name, key in re.findall(r"^\| `([A-Z/_0-9]+)` \| [^|]+ \| (`[^|]+`) \|$", PAGE, re.M):
        cols = re.findall(r"`([A-Z0-9_]+)`", key.replace("`KEY1` to `KEY6`", "`KEY1`, `KEY2`, `KEY3`, `KEY4`, `KEY5`, `KEY6`"))
        assert p["tables"][name]["key"] == cols, name
        seen.add(name)
    assert seen == ADDED - {"/SCDL/DB_PROCH_O", "/SCDL/DB_PROCI_O", "/SCDL/DB_PROCH_I", "/SCDL/DB_PROCI_I", "/SCDL/DB_DLVH_O", "/SCDL/DB_DLVI_O"}
    for name in ADDED:
        assert f"`{name}`" in PAGE, name
    for m in M.modules():
        for s in m["sources"].values():
            assert s["url"].replace(" ", "%20") in PAGE, s["url"]


def test_the_page_quotes_what_the_samples_give():
    f = {n: D.facts(n) for n in D.SAMPLES}
    for n, x in f.items():
        row = next(ln for ln in PAGE.splitlines() if ln.startswith(f"| `{n}` |"))
        assert f"| {x['tables']} " in row and f"{x['keys_unique']} of {x['keys_checked']} keys unique" in row
        assert f"{x['links_held']} of {x['links_checked']} links hold" in row
        for r in x["row_checks"]:
            assert r["rule"] in row or n == "inventory_s4", (n, r["rule"])
    inv, ewm = f["inventory"]["numbers"], f["warehouse_ewm"]["numbers"]
    m1 = inv["material_1"]
    assert f"{m1['plain_sum']:.0f} by a plain sum, {m1['signed_sum']:.0f} with the sign, {m1['stock']:.0f} in stock" in PAGE
    assert f"moved {m1['plain_sum']:.0f} pieces by a plain sum" in PAGE and f"become {inv['stock_over_the_join']:.0f}" in PAGE
    e1 = ewm["material_1"]
    assert f"is {e1['all_confirmed']:.0f} pieces over all confirmed" in PAGE and f"and {e1['picks']:.0f} over the picks" in PAGE
    assert (ewm["picks_on_14_december_utc"], ewm["picks_on_14_december_warehouse"]) == (4, 3) and "four picks fall on 14 December by UTC and three" in PAGE
    assert "RC9: 1 of 10 rows is not a document line. RC10: 1 of 9 lines is cancelled" in PAGE
    for rule in M.RULES:
        assert f"| {rule} |" in PAGE


def test_the_page_says_what_every_page_about_a_pack_says():
    assert "off by default" in PAGE and "`KRUSGRAPH_SAP_MODULES`" in PAGE
    assert "A pack is not a connector" in PAGE and "not affiliated with SAP" in PAGE
    assert "```mermaid" in PAGE and PAGE.count("```mermaid") == 3
    assert not re.search(r"purple|lilac|violet|fill:|stroke:", PAGE, re.I)        # the figures take the site's own colours
    system = (ROOT / "docs" / "systems" / "SAP.md").read_text(encoding="utf-8")
    assert "KRUSGRAPH_SAP_MODULES" in system and "off by default" in system and "material documents and budgets are not in the pack" not in system


def test_the_skills_reference_files_and_the_pack_table_do_not_change_with_the_switch(monkeypatch):
    from fabric_backend import skill_reference
    off = [skill_reference.files(), skill_reference.packs_part()]
    monkeypatch.setenv(M.FLAG, "1")
    assert [skill_reference.files(), skill_reference.packs_part()] == off


def test_the_module_files_are_in_the_package():
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert '"sap_module_data/*.json"' in text and sorted(f.name for f in M.DIR.glob("*.json")) == ["inventory.json", "maintenance.json", "production.json", "warehouse_ewm.json"]
