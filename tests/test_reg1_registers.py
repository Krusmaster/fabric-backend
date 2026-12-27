"""REG1 (27 December 2026): open registers as a reference side of cross_match, behind KRUSGRAPH_REGISTERS
(fabric_backend/reference.py; docs/REGISTERS.md).

What must hold, on a synthetic register file (reference.demo_tables: fictitious LEIs with correct check digits,
computed organisation numbers, invented names):
- the register confirms a number with its status (ISSUED, LAPSED; REGISTERED, BANKRUPT);
- a well-formed number the register does not have, and an ANNULLED LEI, is a finding; a Swedish number is outside the
  Norwegian register, not missing from it;
- the group tree: two different customers with the same ultimate parent, across two systems; an ended relationship
  and a retired record are not in it;
- the register never creates a candidate or a link, never changes a count or an offer;
- with the switch off: every answer as before, also with KRUSGRAPH_ID_CHECKS, KRUSGRAPH_CONCEPT_MASTERS and
  KRUSGRAPH_CARD_MASTERS on, and the ingest plan's cards as before.

Synthetic rows only; nothing is sent to Fabric and no register is called.
"""
from __future__ import annotations

import json

import pytest

from fabric_backend import concept_masters as CM
from fabric_backend import cross_match as X
from fabric_backend import id_checks as I
from fabric_backend import ingest_plan as IP
from fabric_backend import multi_system_demo as demo
from fabric_backend import reference as R

FLAG = R.FLAG
LEI = "match:sap.KNA1.LEI>bc.CUSTOMER.LEI"
ORG = "match:sap.KNA1.ORGNR>bc.CUSTOMER.REGISTRATION_NUMBER"
OTHERS = ("KRUSGRAPH_ID_CHECKS", "KRUSGRAPH_CONCEPT_MASTERS", "KRUSGRAPH_CARD_MASTERS")


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv(FLAG, "1")
    monkeypatch.setenv("KRUSGRAPH_ID_CHECKS", "1")


def _demo():
    return demo.sqlite(data=R.demo_tables())


def _by_id(res: dict) -> dict:
    return {c["id"]: c for c in res["candidates"]}


def _without_reference(res: dict) -> dict:
    out = {k: v for k, v in res.items() if k not in ("reference", "queries")}
    out["candidates"] = [{k: v for k, v in c.items() if k != "reference"} for c in res["candidates"]]
    return out


# ------------------------------------------------------------------------------------------------ the demo's numbers
def test_the_demo_numbers_are_fictitious_and_hold_their_checks():
    t = R.demo_tables()
    leis = [r[0] for r in t["ref"]["GLEIF_LEI"][2]] + [r[5] for r in t["sap"]["KNA1"][2] if r[5]]
    assert leis and all(I.lei_valid(v) and v.startswith("REG1") for v in leis)
    for r in t["sap"]["KNA1"][2]:
        assert r[4] is None or I.se_orgnr_valid(r[4]) or I.no_orgnr_valid(r[4])
    assert all(I.no_orgnr_valid(r[0]) for r in t["ref"]["BRREG_ENHETER"][2])
    assert I.lei_valid(R.demo_lei("anything")) and len(R.demo_lei("x")) == 20


def test_the_register_tables_are_found_by_their_columns_and_are_no_side():
    s, _ex = _demo()
    found = R.find(s)
    assert {k: v["table"] for k, v in found.items()} == {
        "brreg": "ref.BRREG_ENHETER", "gleif_lei": "ref.GLEIF_LEI", "gleif_rr": "ref.GLEIF_RR"}
    assert list(X.sides(s)) == ["sap", "bc"]                          # the register schema is no side


# ------------------------------------------------------------------------------------------------ confirmation, LAPSED, missing
def test_the_register_confirms_lei_with_its_status_and_lapsed_is_said(on):
    s, ex = _demo()
    c = _by_id(X.count(s, ex))[LEI]
    ref = c["reference"]
    assert ref["register"] == "gleif_lei" and ref["table"] == "ref.GLEIF_LEI"
    sap, bc = ref["sides"]["from"], ref["sides"]["to"]
    # SAP: Alpha, Bravo, Charlie, Delta, Golf have an LEI; Delta's is not in the file
    assert (sap["with_value"], sap["found"], sap["missing"], sap["bad"]) == (5, 4, 1, 0)
    assert sap["status"] == {"ANNULLED": 1, "ISSUED": 2, "LAPSED": 1} and sap["entity_status"] == {"ACTIVE": 4}
    # Business Central: Alpha, Bravo, Delta, Golf (lower case and with a space; IDCHK1's steps read them)
    assert (bc["with_value"], bc["found"], bc["missing"]) == (4, 3, 1)
    assert bc["status"] == {"ANNULLED": 1, "ISSUED": 1, "LAPSED": 1}
    lines = X.evidence(c)
    assert ("GLEIF LEI records (Level 1), ref.GLEIF_LEI: 4 of 5 sap.KNA1 values looked up are in the register "
            "(1 ANNULLED, 2 ISSUED, 1 LAPSED).") in lines


def test_a_missing_and_an_annulled_lei_are_findings(on):
    s, ex = _demo()
    ref = _by_id(X.count(s, ex))[LEI]["reference"]
    assert ref["findings"] == [
        "1 sap.KNA1 value is not in the register file you loaded: a finding.",
        "1 sap.KNA1 value is ANNULLED in the register: a finding.",
        "1 bc.CUSTOMER value is not in the register file you loaded: a finding.",
        "1 bc.CUSTOMER value is ANNULLED in the register: a finding."]
    assert R.NEVER in ref["lines"] and R.SOURCE["gleif_lei"] in ref["lines"]


def test_a_norwegian_number_is_looked_up_in_brreg_and_a_swedish_one_is_outside(on):
    s, ex = _demo()
    ref = _by_id(X.count(s, ex))[ORG]["reference"]
    sap = ref["sides"]["from"]
    # SAP: Bravo (REGISTERED), Echo (BANKRUPT), Foxtrot (not in the file); four Swedish numbers; Golf has none
    assert (sap["found"], sap["missing"], sap["outside"]) == (2, 1, 4)
    assert sap["status"] == {"BANKRUPT": 1, "REGISTERED": 1}
    bc = ref["sides"]["to"]                                            # written with spaces; Charlie is not in BC
    assert (bc["found"], bc["missing"], bc["outside"]) == (2, 1, 3)
    assert "1 bc.CUSTOMER value is not in the register file you loaded: a finding." in ref["findings"]
    assert R.NLOD in ref["lines"]


def test_a_value_that_fails_its_check_digit_is_not_looked_up(on):
    t = R.demo_tables()
    cols, kinds, rows = t["bc"]["CUSTOMER"]
    good = next(r for r in rows if r[3])
    rows = rows + [("K9999", "India Systems AB", None, good[3][:-1] + str((int(good[3][-1]) + 1) % 10))]
    t["bc"]["CUSTOMER"] = (cols, kinds, rows)
    s, ex = demo.sqlite(data=t)
    bc = _by_id(X.count(s, ex))[LEI]["reference"]["sides"]["to"]
    assert bc["bad"] == 1 and bc["missing"] == 1                       # the typo is not counted as missing


# ------------------------------------------------------------------------------------------------ never a link
def test_the_register_never_adds_a_candidate_or_changes_a_count(on, monkeypatch):
    s, ex = _demo()
    with_reg = X.count(s, ex)
    monkeypatch.delenv(FLAG)
    without = X.count(s, ex)
    assert _without_reference(with_reg) == _without_reference(without)
    assert [c["id"] for c in with_reg["candidates"]] == [c["id"] for c in without["candidates"]]
    assert not any(c["from"]["schema"] == "ref" or c["to"]["schema"] == "ref" for c in with_reg["candidates"])


def test_a_register_alone_with_one_master_makes_no_candidate(on):
    t = R.demo_tables()
    s, ex = demo.sqlite(data={"sap": t["sap"], "ref": t["ref"]})
    res = X.count(s, ex)
    assert res["candidates"] == [] and list(res["sides"]) == ["sap"]
    assert res["reference"]["group_tree"]["rows_with_lei"] == 5        # the tree reads the one master; it links nothing


def test_two_customers_with_one_ultimate_parent_stay_two_customers(on):
    s, ex = _demo()
    res = X.count(s, ex)
    items = X.decide(X.merge([X.card(c) for c in res["candidates"]], None), [])
    assert X.accepted(items) == [] and X.shared_entity(items) is None


# ------------------------------------------------------------------------------------------------ the group tree
def test_the_group_tree_counts(on):
    s, ex = _demo()
    g = X.count(s, ex)["reference"]["group_tree"]
    assert {k: g[k] for k in ("rows_with_lei", "in_register", "with_direct_parent", "with_ultimate_parent",
                              "shared_groups", "customers_in_shared_groups", "groups_across_systems",
                              "more_than_one")} == {
        "rows_with_lei": 9, "in_register": 7, "with_direct_parent": 3, "with_ultimate_parent": 3, "shared_groups": 1,
        "customers_in_shared_groups": 2, "groups_across_systems": 1, "more_than_one": 0}
    assert g["lines"][1] == ("1 ultimate parent is shared by 2 different customers; 1 across two or more systems. "
                             "They stay customers of their own: the tree links no customer to another.")
    assert not any(R.demo_lei("PU") in line or "UNIFORM" in line for line in g["lines"])   # counts only


def test_the_gold_draft_gives_the_known_tree(on):
    s, ex = _demo()
    sql = R.group_tree_sql(s)["group_tree_customer"]
    assert sql.startswith("CREATE OR REPLACE TABLE `gold`.`group_tree_customer` AS")
    con = ex.connection
    con.execute("ATTACH DATABASE ':memory:' AS gold")
    con.execute(sql.replace("CREATE OR REPLACE TABLE", "CREATE TABLE").replace(" AS STRING)", " AS TEXT)")
                .replace("`", '"'))
    rows = con.execute("SELECT source_system, source_key, legal_name, lei_status, direct_parent_name, "
                       "ultimate_parent_name FROM gold.group_tree_customer ORDER BY source_system, source_key").fetchall()
    by = {(r[0], r[2]): r for r in rows}
    assert by[("sap", "ALPHA TRADING AB")][4:] == ("PAPA HOLDING AB", "UNIFORM HOLDING LTD")
    assert by[("bc", "ALPHA TRADING AB")][4:] == ("PAPA HOLDING AB", "UNIFORM HOLDING LTD")
    assert by[("sap", "CHARLIE TRADING AB")][4:] == ("UNIFORM HOLDING LTD", "UNIFORM HOLDING LTD")
    assert by[("sap", "BRAVO SYSTEMS AS")][3:] == ("LAPSED", None, None)             # the ended relationship is not there
    assert by[("sap", "GOLF TRADING GMBH")][3:] == ("ANNULLED", None, None)          # nor the retired record
    assert len(rows) == 9 and sum(1 for r in rows if r[2] is None) == 2            # Delta, not in the file, in both


def test_without_a_relationship_file_there_is_no_tree(on):
    t = R.demo_tables()
    del t["ref"]["GLEIF_RR"]
    s, ex = demo.sqlite(data=t)
    res = X.count(s, ex)
    assert "group_tree" not in res["reference"] and R.group_tree_sql(s) == {}
    assert _by_id(res)[LEI]["reference"]["sides"]["from"]["found"] == 4


def test_suppliers_get_the_reference_too(on, monkeypatch):
    monkeypatch.setenv("KRUSGRAPH_CONCEPT_MASTERS", "1")
    s, ex = demo.sqlite(data=demo.tables(schemas=demo.SUPPLY))
    for res in CM.count(s, ex).values():                               # no register in this plan: nothing is added
        assert "reference" not in res and not any("reference" in c for c in res["candidates"])


# ------------------------------------------------------------------------------------------------ the cards
def test_the_cards_are_read_only_with_the_switch_on(monkeypatch):
    monkeypatch.delenv(FLAG, raising=False)
    off = IP.cards()
    assert not set(off) & {"gleif_lei", "gleif_rr", "brreg"}
    monkeypatch.setenv(FLAG, "1")
    got = IP.cards()
    assert set(got) - set(off) == {"gleif_lei", "gleif_rr", "brreg"} and IP.problems() == []
    for cid in ("gleif_lei", "gleif_rr", "brreg"):
        assert [r["rule"] for r in got[cid]["routes"]] == ["I8"] and got[cid]["category"] == "register"
    assert got["brreg"]["attribution"] == R.NLOD
    plan = IP.build("customers and their LEI parents", systems=["sap", "gleif", "brreg"])
    by = {x["id"]: x for x in plan["systems"]}
    assert by["gleif_lei"]["route"]["route"] == "file_export" and by["gleif_lei"]["card"] == "sources/registers/gleif_lei.json"
    assert by["brreg"]["credentials"][0]["to_krusgraph"] == "never"


# ------------------------------------------------------------------------------------------------ the switch off
@pytest.mark.parametrize("others", [(), OTHERS])
def test_off_every_answer_is_as_with_no_switch(monkeypatch, others):
    for o in others:
        monkeypatch.setenv(o, "1")
    s, ex = _demo()
    s2, ex2 = demo.sqlite(data=demo.tables(schemas=demo.SUPPLY))
    monkeypatch.delenv(FLAG, raising=False)
    absent = json.dumps([X.count(s, ex), X.count(s2, ex2), CM.count(s2, ex2), IP.cards(),
                         IP.build("orders and customers", systems=["sap", "salesforce"])], sort_keys=True, default=str)
    monkeypatch.setenv(FLAG, "0")
    zero = json.dumps([X.count(s, ex), X.count(s2, ex2), CM.count(s2, ex2), IP.cards(),
                       IP.build("orders and customers", systems=["sap", "salesforce"])], sort_keys=True, default=str)
    assert zero == absent and '"reference"' not in absent and "gleif" not in absent.lower()


def test_on_answers_without_a_register_are_as_before(monkeypatch):
    s, ex = demo.sqlite(data=demo.tables(schemas=demo.IDS, ids=True))
    monkeypatch.delenv(FLAG, raising=False)
    off = X.count(s, ex)
    monkeypatch.setenv(FLAG, "1")
    assert X.count(s, ex) == off                                       # no register table in the plan: nothing changes


# ------------------------------------------------------------------------------------------------ REPAMT1: which rows
def _with_customers(*rows, key="NO"):
    t = R.demo_tables()
    cols, kinds, old = t["bc"]["CUSTOMER"]
    t["bc"]["CUSTOMER"] = (cols, kinds, old + list(rows))
    return demo.sqlite(data=t)


def test_repamt1_a_finding_names_its_row_by_key_and_never_the_number(on):
    s, ex = _demo()
    by = _by_id(X.count(s, ex))
    lines = by[ORG]["reference"]["row_lines"]
    assert lines == ["BANKRUPT, 1 sap.KNA1 row by key: MANDT 100, KUNNR 0000030004.",
                     "Not in the register file, 1 sap.KNA1 row by key: MANDT 100, KUNNR 0000030005.",
                     "BANKRUPT, 1 bc.CUSTOMER row by key: NO K2004.",
                     "Not in the register file, 1 bc.CUSTOMER row by key: NO K2005."]
    text = json.dumps([by[ORG]["reference"], by[LEI]["reference"]], default=str)
    assert R.demo_no(4) not in text and R.demo_lei("E") not in text and "Echo" not in text


def test_repamt1_a_key_that_can_be_personal_data_is_masked(on):
    bad = R.demo_no(90)                                                  # a well-formed number that is not in the file
    s, ex = _with_customers((bad, "Kilo Consulting", bad, None), ("19811218-9876", "Lima Consulting", R.demo_no(91), None),
                            ("K9001", "Mike Consulting", R.demo_no(92), None))
    lines = _by_id(X.count(s, ex))[ORG]["reference"]["row_lines"]
    mine = next(x for x in lines if x.startswith("Not in the register file, 4 bc.CUSTOMER"))
    assert sorted(mine[:-1].split("by key: ")[1].split("; ")) == ["NO ***", "NO ***", "NO K2005", "NO K9001"]
    assert bad not in json.dumps(lines) and "9876" not in json.dumps(lines) and lines[-1].startswith("*** is a key")


def test_repamt1_more_rows_than_five_are_counted_not_listed(on):
    s, ex = _with_customers(*((f"K91{i:02d}", f"November {i}", R.demo_no(60 + i), None) for i in range(8)))
    lines = _by_id(X.count(s, ex))[ORG]["reference"]["row_lines"]
    mine = next(x for x in lines if x.startswith("Not in the register file, 9 bc.CUSTOMER"))
    assert mine.count(";") == R.MAX_NAMED - 1 and mine.endswith("and 4 more.")


def test_repamt1_the_review_file_keeps_the_counts_without_the_keys(on):
    from fabric_backend import workload_api as W
    s, ex = _demo()
    fresh = {"cards": [X.card(c) for c in X.count(s, ex)["candidates"]]}
    rv = W.with_matches({"source": {"schema": "sap+bc+ref"}}, None, [], fresh=fresh)
    view = W.match_view(rv)
    assert W._with_row_keys(view, fresh["cards"])
    assert "K2004" in json.dumps(view) and "K2004" not in json.dumps(rv) and "row_keys" not in json.dumps(rv)
    assert not W._with_row_keys(W.match_view(rv), [{k: v for k, v in c.items() if k != "row_keys"} for c in fresh["cards"]])


@pytest.mark.parametrize("switch,table,key", [("KRUSGRAPH_SIE4", "SIE_COMPANY", "COMPANY_ID"), ("KRUSGRAPH_BANK_FILES", "BANK_COUNTERPARTY", "ORG_NUMBER")])
def test_repamt1_a_key_a_pack_names_as_personal_data_is_masked(monkeypatch, switch, table, key):
    """Round HARDEN1's columns: the finding says which row, and never the number."""
    from fabric_backend import bank_parse, privacy, sie_parse
    from fabric_backend.schema import Column, Schema, Table
    monkeypatch.setenv(switch, "1")
    tables = (sie_parse if table.startswith("SIE") else bank_parse).TABLES
    s = Schema(schema="x")
    for t, cols in tables.items():
        s.tables[t] = Table(t, [Column(c[0] if isinstance(c, (tuple, list)) else c, "varchar(50)") for c in cols], schema="x")
    mine = {c.lower() for _t, c in privacy.personal_columns(s, [table])}
    assert R._row_key({"key": [key, "SEQ"]}, {"k0": "A-77", "k1": 3, "v": "5560000001"}, mine) == f"{key} ***, SEQ 3"
