"""IDCHK2 (27 December 2026): ISIN, BIC, bankgiro and plusgiro in fabric_backend/id_checks.py (docs/ID-CHECKS.md).

What must hold:
- each check, right and wrong, on the public example numbers docs/ID-CHECKS.md names (ISIN: US0378331005 and
  GB00BYXJL758; BIC: AGRIFRPP882, ABNABE2A, DEUTDEFF; bankgiro: Bankgirot's worked examples 991-2346 and 5555-5551;
  plusgiro: the public test numbers 5402-9681, 28 65 43-4, 410 54 68-5, 90 20 03-3, 4-2);
- the bankgiro and plusgiro SQL steps (T-SQL and Spark SQL, run on SQLite) give what Python gives;
- with KRUSGRAPH_ID_CHECKS off: no bankgiro or plusgiro identifier and the supplier answers as before;
- with it on: a bankgiro or plusgiro number is a supplier identifier for review only, never accepted, and the answers
  without such a column are as IDCHK1 gave them.
ISIN and BIC are functions only: no master with an ISIN exists, and a BIC names a bank, not a company.

Synthetic rows only; nothing is sent to Fabric.
"""
from __future__ import annotations

import pytest

from fabric_backend import concept_masters as CM
from fabric_backend import cross_match as X
from fabric_backend import id_checks as I
from fabric_backend import multi_system_demo as demo
from fabric_backend.dialects import DATABRICKS, TSQL
from tests.test_idchk1_id_checks import _run

BG = "match:sap.LFA1.BANKGIRO~bc.VENDOR.BG"
PG = "match:sap.LFA1.PLUSGIRO~bc.VENDOR.PG"
GIRO = {"sap": {"LFA1": (["MANDT", "LIFNR", "NAME1", "BANKGIRO", "PLUSGIRO"], ["string"] * 5,
                         [("100", "1", "Alpha AB", "991-2346", "28 65 43-4"),
                          ("100", "2", "Beta AB", "5555-5551", "90 20 03-3"),
                          ("100", "3", "Gamma AB", "5555-5552", None)])},
        "bc": {"VENDOR": (["NO", "NAME", "BG", "PG"], ["string"] * 4,
                          [("V1", "Alpha AB", "9912346", "286543-4"), ("V2", "Beta AB", "5555 5551", "902003-3"),
                           ("V3", "Gamma AB", "5555-5552", "410 54 68-6")])}}


@pytest.fixture
def masters(monkeypatch):
    monkeypatch.setenv(CM.FLAG, "1")


def _sup(data):
    s, ex = demo.sqlite(data=data)
    return CM.count(s, ex)["supplier"]


def _by_id(res: dict) -> dict:
    return {c["id"]: c for c in res["candidates"]}


# ------------------------------------------------------------------------------------------------ the checks
@pytest.mark.parametrize("value", ["US0378331005", "us0378331005", "US 0378 3310 05", "GB00BYXJL758"])
def test_an_isin_with_its_luhn_digit(value):
    assert I.isin_valid(value)


@pytest.mark.parametrize("value", ["US0378331003", "US037833100", "US03783310055", "SU0378331005", "ZZ0378331005",
                                   "US037833100A", "U10378331005", "", None])
def test_a_wrong_or_short_isin_is_not(value):
    # SU0378331005 has a valid Luhn sum (a swap of the letters is not caught) but SU is not a country or prefix.
    assert not I.isin_valid(value)


@pytest.mark.parametrize("value,normal", [("AGRIFRPP882", "AGRIFRPP882"), ("ABNA BE 2A", "ABNABE2AXXX"),
                                          ("agrifrpp", "AGRIFRPPXXX"), ("DEUTDEFF", "DEUTDEFFXXX"),
                                          ("DEUTDEFF500", "DEUTDEFF500")])
def test_a_bic_is_a_format_and_eight_characters_are_the_primary_office(value, normal):
    assert I.bic_valid(value) and I.bic_normal(value) == normal


@pytest.mark.parametrize("value", ["AGRIFRPP8", "AGRIF2PP", "AGRIZZPP", "AGR1FRPP", "AGRIFRPP88", "AGRIFRPP!82", "",
                                   None])
def test_a_malformed_bic_is_not(value):
    assert not I.bic_valid(value) and I.bic_normal(value) is None


def test_the_country_lists():
    assert {"SE", "NO", "DK", "FI", "DE", "GB", "US", "XK"} <= I.COUNTRIES and "EU" not in I.COUNTRIES
    assert I.COUNTRIES < I.ISIN_PREFIXES and {"XS", "EU"} <= I.ISIN_PREFIXES
    assert set(I.IBAN_LENGTHS) <= I.COUNTRIES


@pytest.mark.parametrize("value,ok", [("991-2346", True), ("9912346", True), ("5555-5551", True), ("5555 5551", True),
                                      ("991-2347", False), ("5555-5552", False), ("123-456", False),
                                      ("12345-6789", False), ("5555-555A", False), ("", False), (None, False)])
def test_a_bankgiro_number(value, ok):
    assert I.se_bankgiro_valid(value) is ok


@pytest.mark.parametrize("value,ok", [("5402-9681", True), ("28 65 43-4", True), ("2865434", True),
                                      ("410 54 68-5", True), ("90 20 03-3", True), ("4-2", True),
                                      ("410 54 68-6", False), ("1", False), ("123456789", False), ("54O2-9681", False),
                                      ("", False), (None, False)])
def test_a_plusgiro_number(value, ok):
    assert I.se_plusgiro_valid(value) is ok


VALUES = {
    "BANKGIRO": ["991-2346", "9912346", "5555-5551", "5555 5551", "5555-5552", "991-2347", "123-456", "12345-6789",
                 "5555-555A", "0991-2346", "  ", "", None],
    "PLUSGIRO": ["5402-9681", "28 65 43-4", "410 54 68-5", "90 20 03-3", "4-2", "410 54 68-6", "1", "123456789",
                 "54O2-9681", "00004-2", "", None],
}


@pytest.mark.parametrize("norm", list(VALUES))
@pytest.mark.parametrize("d", [TSQL, DATABRICKS], ids=["tsql", "spark"])
def test_the_sql_steps_give_what_python_gives(norm, d):
    assert _run(norm, d, VALUES[norm]) == [I.normal(norm, v) for v in VALUES[norm]]


def test_the_steps_mark_what_fails_and_keep_what_holds():
    got = dict(zip(VALUES["BANKGIRO"], _run("BANKGIRO", TSQL, VALUES["BANKGIRO"])))
    assert got["991-2346"] == got["9912346"] == "9912346" and got["5555-5552"] == "#55555552"
    assert got["123-456"] == "#123456" and got[""] == "" and got[None] is None
    pg = dict(zip(VALUES["PLUSGIRO"], _run("PLUSGIRO", DATABRICKS, VALUES["PLUSGIRO"])))
    assert pg["4-2"] == "42" and pg["123456789"] == "#123456789" and pg["410 54 68-6"] == "#4105468" + "6"


# ------------------------------------------------------------------------------------------------ the switch
def test_off_no_giro_identifier(monkeypatch, masters):
    monkeypatch.delenv(I.FLAG, raising=False)
    assert I.supplier_identifiers() == {} and CM.identifier_for("supplier")("BANKGIRO") is None
    assert CM.identifier_for("supplier")("PG") is None
    res = _sup(GIRO)
    assert [c["id"] for c in res["candidates"]] == ["match:sap.LFA1.NAME1~bc.VENDOR.NAME"]


def test_on_giro_is_a_supplier_identifier_only(monkeypatch):
    monkeypatch.setenv(I.FLAG, "1")
    sup = CM.identifier_for("supplier")
    assert [sup(c) for c in ("BANKGIRO", "BG", "Vendor_Bankgiro", "PG", "PLUSGIRO", "PGNR", "IBAN", "BGC")] == \
        ["bankgiro number", "bankgiro number", "bankgiro number", "plusgiro number", "plusgiro number",
         "plusgiro number", "IBAN", None]
    assert X.identifier_of("BANKGIRO") is None and X.identifier_of("BG") is None    # not for customers
    assert X._norm_of("M1", "bankgiro number") == "BANKGIRO" and X._norm_of("M1", "plusgiro number") == "PLUSGIRO"


def test_on_a_giro_number_is_for_review_only(monkeypatch, masters):
    monkeypatch.setenv(I.FLAG, "1")
    res = _sup(GIRO)
    got = _by_id(res)
    bg, pg = got[BG], got[PG]
    assert bg["rule"] == pg["rule"] == "M1" and bg["class"] == pg["class"] == "review"
    assert bg["rule_name"] == "same bankgiro number" and pg["rule_name"] == "same plusgiro number"
    assert bg["counts"]["offer"] == "review" and bg["counts"]["a_bad"] == 1 and bg["counts"]["b_bad"] == 1
    assert pg["counts"]["b_bad"] == 1 and pg["counts"]["a_filled"] == 2
    assert "by the same bankgiro number. For your review." in X.line(bg)
    assert any("never a key on its own" in e for e in X.evidence(pg))
    assert "1 bc.VENDOR value fails the bankgiro number's check digit (mod 10): a finding, never a match" in \
        bg["counts"]["warnings"]
    with pytest.raises(X.MatchDecisionError, match="review only"):
        X.decide(X.merge([X.card(bg)], None), [{"item": BG}])
    items = X.decide(X.merge([X.card(c) for c in res["candidates"]], None), [])
    assert X.accepted(items) == []


def test_on_the_answers_without_a_giro_column_are_as_before(monkeypatch, masters):
    """With the switch on, only the new candidates are added: drop them, and the answer is the one without the columns."""
    monkeypatch.setenv(I.FLAG, "1")
    full = _sup(GIRO)
    cut = {"sap": {"LFA1": (["MANDT", "LIFNR", "NAME1"], ["string"] * 3, [r[:3] for r in GIRO["sap"]["LFA1"][2]])},
           "bc": {"VENDOR": (["NO", "NAME"], ["string"] * 2, [r[:2] for r in GIRO["bc"]["VENDOR"][2]])}}
    plain = _sup(cut)
    assert [c for c in full["candidates"] if c["id"] not in (BG, PG)] == plain["candidates"]


def test_idchk1_answers_do_not_change(monkeypatch, masters):
    """IDCHK1's demo (customers) and the supply demo give the same answers whether the giro names exist or not."""
    monkeypatch.setenv(I.FLAG, "1")
    s, ex = demo.sqlite(data=demo.tables(schemas=demo.IDS, ids=True))
    before = X.count(s, ex)
    monkeypatch.setattr(I, "SUPPLIER_IDENTIFIERS", {})
    assert X.count(s, ex) == before
    s2, ex2 = demo.sqlite(data=demo.tables(schemas=demo.SUPPLY))
    monkeypatch.setattr(I, "SUPPLIER_IDENTIFIERS", {})
    a = CM.count(s2, ex2)
    monkeypatch.undo()
    monkeypatch.setenv(CM.FLAG, "1")
    monkeypatch.setenv(I.FLAG, "1")
    assert CM.count(s2, ex2) == a
