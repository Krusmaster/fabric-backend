"""SAPMORE1 (2 January 2027): four more SAP modules behind KRUSGRAPH_SAP_MODULES (the classic warehouse, shipments and
handling units, quality and batches, cost postings and credit), their row checks and their samples. Everything runs on
invented rows in SQLite; nothing reads Fabric or an SAP system."""
import hashlib
import json
import re
from pathlib import Path

import jsonschema
import pytest

from fabric_backend import compact, infer, row_checks, sap_links, sap_modules as M, sap_modules_demo as D0, sap_modules_more as X, sap_modules_more_demo as D, sap_pack
from fabric_backend.schema import Schema
from test_e2e2_second_company import _db

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "docs" / "SAP-MODULES-MORE.md").read_text(encoding="utf-8")
ADDED = {"LTAK", "LTAP", "LQUA", "VTTK", "VTTP", "VEKP", "VEPO", "QALS", "MCHA", "COBK", "COEP", "UKMBP_CMS_SGM", "UKM_TOTALS"}
NAMES = ["finance_two", "quality_batch", "transport", "warehouse_wm"]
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
    assert ADDED <= set(sap_pack.load("sap")["tables"]) and sap_pack.pack_table("LTAP") == "LTAP"
    monkeypatch.delenv(M.FLAG)
    assert _digest(sap_pack.load("sap")) == off and sap_pack.pack_table("LTAP") is None


@pytest.mark.parametrize("sample", D.SAMPLES)
def test_without_the_switch_a_sample_is_planned_as_any_unknown_tables(sample, monkeypatch):
    p = infer.plan(D.schema(sample))
    assert not set((p.pack or {}).get("tables", {}).values()) & ADDED
    monkeypatch.setenv(row_checks.FLAG, "1")
    assert not [c for c in row_checks.candidates(p) if c["rule"] in X.RULES]


# ------------------------------------------------------------------ the module files -------------------------------
def test_the_module_files_follow_the_pack_format_and_name_a_page_for_everything():
    schema = json.loads((sap_pack.PACKS / "pack.schema.json").read_text(encoding="utf-8"))
    assert [m["module"] for m in X.modules()] == NAMES and {t["name"] for m in X.modules() for t in m["tables"]} == ADDED
    for m in X.modules():
        jsonschema.validate(m, schema)
        assert m["pack"] == "sap" and m["status"] == "documented" and "has been checked against an SAP system" in m["status_note"]
        cited = {s for part in ("tables", "relationships", "traps") for x in m[part] for s in x["sources"]}
        assert cited == set(m["sources"]), m["module"]
        for s in m["sources"].values():
            assert s["url"].startswith("https://help.sap.com/docs/") and s["fetched"] is True and re.match(r"Read [12] January 2027\. ", s["note"])
            assert s["url"] in PAGE, s["url"]


def test_the_pack_with_the_modules_has_no_problem(on):
    p = sap_pack.load("sap")
    assert sap_pack.problems(p) == []
    names = [m["module"] for m in p["modules"]]
    assert names[names.index(NAMES[0]):][:4] == NAMES and names[-3:] == [m["module"] for m in M.modules()][-3:]    # the first modules keep their place at the end
    assert all(p["tables"][t]["module"] in NAMES for t in ADDED)
    assert all(p["tables"][t]["module"] not in NAMES for t in ("MSEG", "MARD", "LIKP", "BUT000", "ACDOCA"))       # what the pack had is not replaced


def test_no_link_is_made_twice_and_every_target_is_a_key(on):
    p = sap_pack.load("sap")
    mine = [r for r in p["relationships"] if r.get("module") in NAMES]
    assert len(mine) == sum(len(m["relationships"]) for m in X.modules()) == 37      # 27, and SAPMORE2's ten from an inspection lot and a notification
    assert len({(r["source"], tuple(r["source_cols"]), r["target"]) for r in p["relationships"]}) == len(p["relationships"])
    for r in mine:
        assert p["tables"][r["target"]]["key"] == r["target_cols"], r


def test_no_column_that_holds_a_persons_name_is_in_the_modules():
    """The pages read name a user, a driver and a credit analyst on these tables; none of them is a column of the pack."""
    text = json.dumps(X.modules())
    assert not re.search(r'"(ERNAM|AENAM|USNAM|BNAME|NAMEF|COORDINATOR|QNAME|PERNR)"', text)


def test_what_is_left_out_is_named():
    for name in ("LAGP", "LTBK", "LTBP", "VTTS", "/SCMTMS/", "QAVE", "QAMR", "MCH1", "MCHB", "CHVW", "SER01", "OBJK", "ANLA", "ANEP", "COSP"):
        assert f"`{name}`" in PAGE, name
    assert not {"LAGP", "LTBK", "MCHB", "QAVE", "ANLA", "SER01"} & {t["name"] for m in X.modules() for t in m["tables"]}


# ------------------------------------------------------------------ which warehouse --------------------------------
@pytest.mark.parametrize("names,kind", [(["LTAK", "LTAP", "MARA"], "classic"), (["dbo.ltap"], "classic"), (["/SCWM/ORDIM_C"], "ewm"),
                                        (["bronze.sap_scwm_ordim_o"], "ewm"), (["LQUA", "SCWM_ORDIM_C"], "both"), (["MARA", "VBAK"], "none"), ([], "none")])
def test_which_warehouse_a_source_uses_is_read_from_the_names(names, kind):
    got = X.warehouse(names)
    assert got["kind"] == kind and got["note"] and (kind != "both" or "count differently" in got["note"])
    assert bool(got["classic"]) == (kind in ("classic", "both")) and bool(got["ewm"]) == (kind in ("ewm", "both"))


# ------------------------------------------------------------------ the samples ------------------------------------
@pytest.fixture(scope="module")
def facts():
    return {n: D.facts(n) for n in D.SAMPLES}


@pytest.mark.parametrize("sample", D.SAMPLES)
def test_a_sample_gives_its_expected_findings(sample, facts):
    f, want = facts[sample], D.EXPECTED[sample]
    assert f["tables"] == want["tables"] and f["keys_unique"] == f["keys_checked"]
    assert all(k["rule"] == "SAP pack" for t, k in f["keys"].items()) and f["keyless"] == (["MCHB"] if sample == "quality_batch" else [])
    assert [(o["source"], o["target"], o["orphans"]) for o in f["orphans"]] == want["orphans"]
    assert {r["rule"]: r["found"] for r in f["row_checks"]} == want["row_checks"]
    assert f["numbers"] == want["numbers"]
    assert f["warehouse"]["kind"] == want.get("warehouse", "none")
    assert ADDED & set(f["pack_tables"])


def test_the_samples_leave_the_switches_as_they_were(monkeypatch):
    import os
    D.facts("transport")
    assert M.FLAG not in os.environ and row_checks.FLAG not in os.environ
    monkeypatch.setenv(M.FLAG, "0")
    D.facts("transport")
    assert os.environ[M.FLAG] == "0"


def test_every_sample_column_of_a_key_or_link_is_in_the_sample(on):
    p = sap_pack.load("sap")
    for sample in D.SAMPLES:
        tables = {sap_pack.pack_table(t) or t: cols for t, (cols, _types, _rows) in D.tables(sample).items()}
        for t, cols in tables.items():
            if t in ADDED:
                assert set(p["tables"][t]["key"]) <= set(cols), (sample, t)
                for q in p["tables"][t].get("quantities", []) + p["tables"][t].get("amounts", []):
                    assert q["column"] not in cols or q.get("unit", q.get("currency")) in cols or " " in q.get("currency", ""), (sample, t, q)
        for r in p["relationships"]:
            if r.get("module") in NAMES and r["source"] in tables and r["target"] in tables:
                assert set(r["source_cols"]) <= set(tables[r["source"]]) and set(r["target_cols"]) <= set(tables[r["target"]]), (sample, r)


# ------------------------------------------------------------------ the row checks ---------------------------------
def _checked(monkeypatch, tables, modules=True, numbers=()):
    monkeypatch.setenv(row_checks.FLAG, "1")
    monkeypatch.setenv(M.FLAG, "1") if modules else monkeypatch.delenv(M.FLAG, raising=False)
    typed = {t: ({c: "decimal" if c in numbers else "nvarchar" for c in cols}, rows) for t, (cols, rows) in tables.items()}
    s, ex = _db(typed, "sap")
    p = infer.plan(s, execute=ex)
    done = row_checks.check(p, ex) or {}
    assert "not_counted" not in done
    return {f["rule"]: (f["found"], f["what"]) for f in done.get("findings", [])}


def test_a_transfer_order_item_in_another_unit_or_with_another_quantity(monkeypatch):
    cols = ["MANDT", "LGNUM", "TANUM", "TAPOS", "MEINS", "ALTME", "NSOLA", "NISTA"]
    rows = [("100", "W1", "1", "1", "ST", "ST", 5, 5), ("100", "W1", "1", "2", "ST", "kar ", 5, 5), ("100", "W1", "2", "1", "ST", "ST", 5, 4),
            ("100", "W1", "3", "1", "ST", "", 5, 0)]
    head = (["MANDT", "LGNUM", "TANUM"], [("100", "W1", "1"), ("100", "W1", "2"), ("100", "W1", "3")])
    got = _checked(monkeypatch, {"LTAK": head, "LTAP": (cols, rows)}, numbers=("NSOLA", "NISTA"))
    assert {k: v[0] for k, v in got.items()} == {"RC23": 1, "RC24": 2}
    assert "1 of 4 transfer order items in LTAP has another unit" in got["RC23"][1] and "2 of 4 transfer order items in LTAP have another quantity" in got["RC24"][1]
    assert _checked(monkeypatch, {"LTAK": head, "LTAP": (cols, rows)}, modules=False) == {}
    assert set(_checked(monkeypatch, {"LTAK": head, "LTAP": (cols[:6], [r[:6] for r in rows])})) == {"RC23"}          # no quantity columns: RC24 is not asked


def test_a_quant_that_is_not_free_and_a_batch_number_of_two_materials(monkeypatch):
    quants = (["MANDT", "LGNUM", "LQNUM", "BESTQ"], [("100", "W1", "1", ""), ("100", "W1", "2", "Q"), ("100", "W1", "3", " "), ("100", "W1", "4", "S")])
    batches = (["MANDT", "MATNR", "WERKS", "CHARG"], [("100", "1", "1000", "B1"), ("100", "2", "1000", "B1"), ("100", "1", "1000", "B2"), ("200", "1", "1000", "B2")])
    got = _checked(monkeypatch, {"LQUA": quants, "MCHA": batches})
    assert {k: v[0] for k, v in got.items()} == {"RC25": 2, "RC28": 1}                  # B2 is in two clients, which is not two materials
    assert "2 of 4 quants in LQUA have a stock category" in got["RC25"][1] and "1 of 3 batch numbers in MCHA is used by more than one material or plant" in got["RC28"][1]


def test_a_delivery_on_two_shipments_and_a_handling_unit_in_another(monkeypatch):
    items = (["MANDT", "TKNUM", "TPNUM", "VBELN"], [("100", "1", "1", "80"), ("100", "1", "2", "81"), ("100", "2", "1", "81"), ("100", "2", "2", "")])
    packed = (["MANDT", "VENUM", "VEPOS", "UNVEL"], [("100", "1", "1", ""), ("100", "1", "2", "2"), ("100", "2", "1", None)])
    got = _checked(monkeypatch, {"VTTK": (["MANDT", "TKNUM"], [("100", "1"), ("100", "2")]), "VTTP": items, "VEKP": (["MANDT", "VENUM"], [("100", "1"), ("100", "2")]), "VEPO": packed})
    assert {k: v[0] for k, v in got.items()} == {"RC26": 1, "RC27": 1}
    assert "1 of 2 deliveries in VTTP is on more than one shipment item" in got["RC26"][1] and "1 of 3 handling unit items in VEPO is another handling unit" in got["RC27"][1]


def test_cost_lines_and_credit_accounts(monkeypatch):
    lines = (["MANDT", "KOKRS", "BELNR", "BUZEI", "BEKNZ", "OWAER", "TWAER"], [("100", "1000", "1", "1", "S", "EUR", "EUR"), ("100", "1000", "1", "2", "h", "EUR", "EUR"),
                                                                              ("100", "1000", "2", "1", "A", "EUR", "SEK"), ("100", "1000", "2", "2", "L", "EUR", "")])
    accounts = (["CLIENT", "PARTNER", "CREDIT_SGMNT", "XBLOCKED"], [("100", "P1", "0000", ""), ("100", "P1", "1000", "X"), ("100", "P2", "0000", "")])
    got = _checked(monkeypatch, {"COBK": (["MANDT", "KOKRS", "BELNR"], [("100", "1000", "1"), ("100", "1000", "2")]), "COEP": lines, "UKMBP_CMS_SGM": accounts})
    assert {k: v[0] for k, v in got.items()} == {"RC29": 3, "RC30": 1, "RC31": 1, "RC32": 1}
    assert "3 of 4 lines in COEP are credits" in got["RC29"][1] and "1 of 2 business partners in UKMBP_CMS_SGM has a credit account in more than one" in got["RC31"][1]


def test_the_rules_are_counts_only_and_are_named_where_the_others_are():
    text = (ROOT / "fabric_backend" / "row_checks.py").read_text(encoding="utf-8")
    assert X.RULES == tuple(f"RC{n}" for n in range(23, 33)) and not set(X.RULES) & set(M.RULES) and "RC23 to RC32" in text
    from fabric_backend.dialects import TSQL
    for rule, (table, _kind, names, _what) in X._SPEC.items():
        assert f"| {rule} | {table} |" in X.__doc__ and f"| {rule} | `{table}` |" in PAGE
        c = {"rule": rule, "table": table, "column": names[0], "other_column": names[-1], "client": "MANDT"}
        q = X.sql(c, "sap", TSQL)
        assert q.startswith("SELECT COUNT_BIG(*) AS n, SUM(CASE WHEN ") and q.count(";") == 0 and "SELECT *" not in q


# ------------------------------------------------------------------ sap_pack_draft stays whole or says what it leaves out
def _draft(schema):
    from fabric_backend import sap_draft_fit                # the server's own path: what does not fit is named, no link is dropped
    d = sap_pack.draft(infer.plan(schema), source_name="sap")
    return d, json.loads(sap_draft_fit.fit(d, LIMIT, compact.NARROW_HINT))


@pytest.mark.parametrize("sample", D.SAMPLES)
def test_the_draft_of_one_module_fits_and_loses_nothing(sample, on):
    whole, sent = _draft(D.schema(sample))
    whole = json.loads(json.dumps(whole, default=str))
    assert "truncated" not in sent and len(json.dumps(sent, indent=2)) <= LIMIT
    # SAPMORE2: the pack has seven more modules' traps, so a one-module answer can give up the text of the traps about
    # modules the schema has no table of, and says so; every table, link, note and trap of its own modules stays whole
    here = {t["module"] for t in whole["tables"]}
    assert sent["tables"] == whole["tables"] and sent["relationships"] == whole["relationships"] and sent["sources"] == whole["sources"]
    assert [t["title"] for t in sent["traps"]] == [t["title"] for t in whole["traps"]]
    assert [t for t in sent["traps"] if t.get("module") in here or not t.get("module")] == [t for t in whole["traps"] if t.get("module") in here or not t.get("module")]
    if len(json.dumps(whole, indent=2)) > LIMIT:
        assert len(sent["left_out"]) == 2 and "trap(s) about modules this schema has no table of" in sent["left_out"][0]
    else:
        assert sent == whole
    assert {t["pack_table"] for t in sent["tables"]} >= ADDED & {sap_pack.pack_table(t) for t in D.tables(sample)}


def test_a_draft_too_long_for_one_answer_says_so(on):
    every = Schema(schema="sap")
    for demo in (D, D0):
        for sample in demo.SAMPLES:
            for name, table in demo.schema(sample).tables.items():
                every.tables.setdefault(name, table)
    whole, sent = _draft(every)
    assert len(json.dumps(whole, indent=2, default=str)) > LIMIT                   # all seven modules at once do not fit
    assert "truncated" not in sent and "none is dropped" in " | ".join(sent["left_out"])     # it says what it shortened, and cuts nothing
    assert len(sent["relationships"]) + len(sent["relationships_short"]) == len(whole["relationships"])
    assert len(json.dumps(sent, indent=2)) <= LIMIT and sent["summary"] == whole["summary"]


# ------------------------------------------------------------------ the page ---------------------------------------
def test_the_page_gives_the_packs_keys(on):
    p, seen = sap_pack.load("sap"), set()
    for name, key in re.findall(r"^\| `([A-Z/_0-9]+)` \| [^|]+ \| (`[^|]+`) \|$", PAGE, re.M):
        assert p["tables"][name]["key"] == re.findall(r"`([A-Z0-9_]+)`", key), name
        seen.add(name)
    assert seen == ADDED | {"PROJ", "PRPS", "EBAN", "EIKP", "EIPO"}                 # the page also holds SAPMORE2's tables, and EBAN of the pack itself


def test_the_page_quotes_what_the_samples_give(facts):
    for n, x in facts.items():
        row = next(ln for ln in PAGE.splitlines() if ln.startswith(f"| `{n}` |"))
        assert f"| {x['tables']}" in row and f"{x['keys_unique']} of {x['keys_checked']} keys unique" in row
        assert f"{x['links_held']} of {x['links_checked']} links hold" in row
        for r in x["row_checks"]:
            assert f"{r['rule']}: {r['found']} " in row, (n, r["rule"])
    w, t, q, f = (facts[n]["numbers"] for n in D.SAMPLES)
    m1, p1, g = w["material_1"], f["p1_segment_0000"], lambda v: f"{v:g}"
    for text in (f"`LTAP` has {w['items']} rows", f"{w['rows_of_the_two_main_tables']} together", f"there are {w['moves_all']} moves in all", f"{w['moves_done']} that have moved something",
                 f"asked for {g(m1['asked_for'])} pieces", f"{g(m1['moved'])} were moved", f"gives {g(m1['moved_alternative_sum'])}, because", f"{g(m1['in_the_bins'])} pieces are in the bins and {g(m1['free_to_pick'])} are free",
                 f"material 1 becomes {g(m1['bins_plus_inventory'])}", f"{w['quants']} quants of {w['materials_in_quants']} materials",
                 f"{t['deliveries']} deliveries and {t['shipment_items']} shipment items", f"Of {t['handling_unit_items']} handling unit items", f"{t['items_with_a_material']} name a material",
                 f"is for {g(t['item_80000001_10']['delivered'])} pieces and {g(t['item_80000001_10']['packed'])} are packed", f"`BRGEW`, {g(t['weight_plain_sum'])}, is no weight",
                 f"{q['batches_with_blocked_stock']} batch has", f"{q['customers_by_batch_number']} customers appear", f"With material and plant, {q['customers_by_batch']}.",
                 f"{q['customers_who_have_it']} customer still has", f"has {q['batch_rows_in_the_stock_table']} rows and the batch master {q['batches']} batches", f"{q['lots']} lots, {q['lots_decided']} of them decided",
                 f"actual version is {g(f['actual_version'])}", f"dropped it is {g(f['actual_without_sign'])}", f"alone carries {g(f['cost_center_4711'])}", f"sum to {g(f['all_rows'])}",
                 f"gives {g(f['transaction_amounts_plain'])} in the sample", f"gives {g(f['limits_of_p1'])}", f"limit of {g(p1['limit'])} and an exposure of {g(p1['exposure'])}",
                 f"so {g(p1['left'])} is left", f"becomes {g(p1['limit_over_the_join'])}", f"{f['accounts_over_the_limit']} account is over its limit"):
        assert text in " ".join(PAGE.split()), text


def test_the_page_says_what_every_page_about_a_pack_says():
    assert "off by default" in PAGE and "`KRUSGRAPH_SAP_MODULES`" in PAGE
    assert "A pack is not a connector" in PAGE and "not affiliated with SAP" in PAGE
    assert PAGE.count("```mermaid") == 7                                            # four, and SAPMORE2's three
    assert not re.search(r"purple|lilac|violet|fill:|stroke:", PAGE, re.I)
    assert not re.search(r"\b(certified|validated|verified|official|partnership|compatible|seamless|proven)\b", PAGE, re.I)
    first = (ROOT / "docs" / "SAP-MODULES.md").read_text(encoding="utf-8")
    assert "SAP-MODULES-MORE.md" in first and "SAP-MODULES-MORE.md" in (ROOT / "docs" / "SWITCHES.md").read_text(encoding="utf-8") + (ROOT / "docs" / "OPERATIONS.md").read_text(encoding="utf-8")
    live = (ROOT / "docs" / "LIVE-TEST.md").read_text(encoding="utf-8")
    assert "SAPMORE1 (2 January 2027" in live and "Not yet tried live" in live


def test_the_module_files_are_in_the_package():
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert '"sap_module_data/more/*.json"' in text and sorted(f.name for f in X.DIR.glob("*.json")) == sorted(f"{n}.json" for n in NAMES + ["projects", "planning", "foreign_trade"])
    assert [f.name for f in M.DIR.glob("*.json") if f.name in {f"{n}.json" for n in NAMES}] == []      # the first modules' folder holds only theirs
