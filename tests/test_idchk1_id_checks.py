"""IDCHK1 (27 December 2026): check digits for the identifiers cross_match compares under M1 (organisation number, VAT
id, LEI, IBAN, GLN), behind KRUSGRAPH_ID_CHECKS (fabric_backend/id_checks.py; docs/ID-CHECKS.md).

What must hold:
- each check, right and wrong, with hyphens, spaces, lower case and too short, on the standard bodies' public example
  numbers (docs/ID-CHECKS.md says where each was read) and on computed fictitious ones;
- the SQL steps (T-SQL and Spark SQL, run on SQLite) give what Python gives, value for value;
- with the switch off: no LEI or IBAN identifier, no check, and the customer, product and supplier answers as before;
- on the demo's identifier extension (multi_system_demo.IDS): the placeholder number series with wrong check digits
  pairs without the check (and Accept would join four different companies) and never pairs with it; a wrong check
  digit is a finding and still counts as filled; an IBAN is "same bank account", for review, never accepted.

Synthetic rows only; nothing is sent to Fabric.
"""
from __future__ import annotations

import sqlite3

import pytest

from fabric_backend import concept_masters as CM
from fabric_backend import cross_match as X
from fabric_backend import id_checks as I
from fabric_backend import multi_system_demo as demo
from fabric_backend.dialects import DATABRICKS, TSQL, sqlite_sql

FLAG = I.FLAG
ORG = "match:sap.KNA1.ORGNR>bc.CUSTOMER.REGISTRATION_NUMBER"
VAT = "match:sap.KNA1.STCEG>bc.CUSTOMER.VAT_REGISTRATION_NUMBER"
LEI = "match:sap.KNA1.LEI>bc.CUSTOMER.LEI"
GLN = "match:sap.KNA1.GLN>bc.CUSTOMER.GLN"
IBAN = "match:sap.KNA1.IBAN~bc.CUSTOMER.IBAN"


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv(FLAG, "1")


@pytest.fixture
def off(monkeypatch):
    monkeypatch.delenv(FLAG, raising=False)


def _ids():
    return demo.sqlite(data=demo.tables(schemas=demo.IDS, ids=True))


def _truth() -> dict[tuple, str]:
    t, w = demo.tables(schemas=demo.IDS, ids=True), demo.world(schemas=demo.IDS, ids=True)
    out = {}
    for row, e in zip(t["sap"]["KNA1"][2], w["sap"]["KNA1"]):
        out[("sap", f"{row[0]}|{row[1]}")] = e
    for row, e in zip(t["bc"]["CUSTOMER"][2], w["bc"]["CUSTOMER"]):
        out[("bc", row[0])] = e
    return out


def _by_id(res: dict) -> dict:
    return {c["id"]: c for c in res["candidates"]}


# ------------------------------------------------------------------------------------------------ the checks
# Swedish organisation numbers: Skatteverket's and Bolagsverket's own, and computed ones (559900-000k + Luhn).
@pytest.mark.parametrize("value", ["202100-5448", "2021005448", "202100 5448", "16202100-5448", "162021005448",
                                   "SE2021005448", "2021005489", "559900-0006"])
def test_a_swedish_organisation_number_with_its_luhn_digit(value):
    assert I.se_orgnr_valid(value)


@pytest.mark.parametrize("value", ["202100-5449", "2021005447", "556000-0002", "556000-0003", "202100-544",
                                   "20210054", "172021005448", "202100-544X", "", None])
def test_a_wrong_or_short_swedish_number_is_not(value):
    assert not I.se_orgnr_valid(value)


def test_the_luhn_digit():
    assert I.luhn_check_digit("202100544") == 8 and I.luhn_check_digit("556000000") == 1
    assert I.luhn_valid("79927398713") and not I.luhn_valid("79927398710")


# Norwegian organisation numbers: Brønnøysundregistrene's own (974 760 673) and the worked example 123456785.
@pytest.mark.parametrize("value", ["974760673", "974 760 673", "123456785", "NO974760673MVA", "no 974 760 673 mva"])
def test_a_norwegian_organisation_number_with_its_mod_11_digit(value):
    assert I.no_orgnr_valid(value)


@pytest.mark.parametrize("value", ["974760674", "123456789", "97476067", "9747606731", "", None])
def test_a_wrong_or_short_norwegian_number_is_not(value):
    assert not I.no_orgnr_valid(value)


def test_a_remainder_that_asks_for_10_is_never_issued():
    body = next(f"9{n:07d}" for n in range(1000) if I.no_orgnr_check_digit(f"9{n:07d}") is None)
    assert I.no_orgnr_check_digit(body) is None
    assert not any(I.no_orgnr_valid(body + str(d)) for d in range(10))


@pytest.mark.parametrize("value,ok", [("SE202100544801", True), ("se 202100-5448 01", True), ("SE202100544802", False),
                                      ("SE202100544901", False), ("SE2021005448", False), ("NO974760673MVA", True),
                                      ("NO974760673", True), ("NO974760674MVA", False), ("DE123456789", False)])
def test_a_vat_id_carries_the_organisation_number(value, ok):
    assert (I.se_vat_valid(value) or I.no_vat_valid(value)) is ok


# LEI: GLEIF's own (506700GE1G29325QX363) and an LEI used as an example in public code (5493000IBP32UQZ0KL24).
@pytest.mark.parametrize("value", ["506700GE1G29325QX363", "506700ge1g29325qx363", "5067 00GE 1G29 325Q X363",
                                   "5493000IBP32UQZ0KL24", "5493-000I-BP32-UQZ0-KL24"])
def test_an_lei_with_its_check_digits(value):
    assert I.lei_valid(value)


@pytest.mark.parametrize("value", ["506700GE1G29325QX364", "506700GE1G29325QX36", "506700GE1G29325QX3633",
                                   "506700GE1G29325QXA63", "506700GE1G29325QX3A3", "506700GE1G29325Q!363", "", None])
def test_a_wrong_or_short_lei_is_not(value):
    assert not I.lei_valid(value)


# IBAN: the example IBANs of the IBAN registry (SE, DE, GB, NO, FI, DK), printed in groups of four or not.
@pytest.mark.parametrize("value", ["SE4550000000058398257466", "SE45 5000 0000 0583 9825 7466",
                                   "se45 5000 0000 0583 9825 7466", "DE89370400440532013000",
                                   "GB29NWBK60161331926819", "NO9386011117947", "FI2112345600000785",
                                   "DK5000400440116243"])
def test_an_iban_with_its_check_digits(value):
    assert I.iban_valid(value)


@pytest.mark.parametrize("value", ["SE4550000000058398257467", "SE5450000000058398257466", "SE455000000005839825746",
                                   "SE45500000000583982574666", "DE8937040044053201300", "NO938601111794",
                                   "XX89370400440532013000", "1E89370400440532013000", "DEA9370400440532013000",
                                   "DE89", "", None])
def test_a_wrong_or_short_iban_is_not(value):
    assert not I.iban_valid(value)


def test_an_iban_of_a_country_not_in_the_list_needs_15_to_34_characters():
    body = "ZZ00" + "1" * 14
    check = 98 - I.mod97(body[4:] + "ZZ00")
    good = f"ZZ{check:02d}" + body[4:]
    assert I.iban_valid(good) and not I.iban_valid(good[:-4])


@pytest.mark.parametrize("value,ok", [("6291041500213", True), ("629-1041500213", True), ("6291041500214", False),
                                      ("629104150021", False), ("", False)])
def test_a_gln_is_the_gs1_check_digit_on_13_digits(value, ok):
    assert I.gln_valid(value) is ok


# ------------------------------------------------------------------------------------------------ SQL equals Python
VALUES = {
    "ORGNR": ["202100-5448", "2021005449", "16202100-5448", "16202100-5449", "SE2021005448", "974 760 673",
              "974760674", "556000-0002", "202100-544", "12345678", "HRB 12345", "  ", "", None],
    "VAT": ["SE202100544801", "se 202100-5448 01", "SE202100544802", "SE2021005448", "NO974760673MVA", "no974760673",
            "NO974760674MVA", "NO97476067MVA", "DE123456789", "gb 123 4567 89", "123456789", "", None],
    "LEI": ["506700GE1G29325QX363", "506700ge1g29325qx363", "5067 00GE 1G29 325Q X363", "506700GE1G29325QX364",
            "506700GE1G29325QX36", "506700GE1G29325QX3633", "506700GE1G29325QXA63", "506700GE1G29325Q!363", "", None],
    "IBAN": ["SE4550000000058398257466", "se45 5000 0000 0583 9825 7466", "SE4550000000058398257467",
             "SE455000000005839825746", "DE89370400440532013000", "GB29NWBK60161331926819", "NO9386011117947",
             "NO938601111794", "XX89370400440532013000", "DEA9370400440532013000", "DE89", "", None],
    "GLN": ["6291041500213", "629-1041500213", "6291041500214", "", None],
}


def _run(norm: str, d, values) -> list:
    con = sqlite3.connect(":memory:")
    con.create_function("CHARINDEX", 2, lambda n, t: None if n is None or t is None else str(t).find(str(n)) + 1)
    con.execute("CREATE TABLE t (i INTEGER, v TEXT)")
    con.executemany("INSERT INTO t VALUES (?, ?)", list(enumerate(values)))
    sql = "SELECT i, v AS v FROM t"
    for f in X.steps(norm, d):
        sql = f"SELECT x.i, {f('x.v')} AS v FROM ({sql}) AS x"
    sql = sqlite_sql(sql).replace(" AS STRING)", " AS TEXT)")
    got = dict(con.execute(sql).fetchall())
    return [got[i] for i in range(len(values))]


@pytest.mark.parametrize("norm", list(VALUES))
@pytest.mark.parametrize("d", [TSQL, DATABRICKS], ids=["tsql", "spark"])
def test_the_sql_steps_give_what_python_gives(norm, d):
    assert _run(norm, d, VALUES[norm]) == [I.normal(norm, v) for v in VALUES[norm]]


def test_the_steps_mark_what_fails_and_keep_what_holds():
    got = dict(zip(VALUES["ORGNR"], _run("ORGNR", TSQL, VALUES["ORGNR"])))
    assert got["202100-5448"] == got["16202100-5448"] == got["SE2021005448"] == "2021005448"
    assert got["2021005449"] == "#2021005449" and got["974 760 673"] == "974760673" and got["556000-0002"] == "#5560000002"
    assert got["12345678"] == "12345678" and got["HRB 12345"] == "B12345"      # another shape: compared as before
    vat = dict(zip(VALUES["VAT"], _run("VAT", DATABRICKS, VALUES["VAT"])))
    assert vat["se 202100-5448 01"] == "202100544801" and vat["SE2021005448"] == "#2021005448"
    assert vat["DE123456789"] == "123456789" == vat["123456789"]               # another country's: unchecked
    iban = dict(zip(VALUES["IBAN"], _run("IBAN", TSQL, VALUES["IBAN"])))
    assert iban["se45 5000 0000 0583 9825 7466"] == "SE4550000000058398257466"
    assert iban["DE89"] == "#DE89"


# ------------------------------------------------------------------------------------------------ the switch
def test_off_no_lei_or_iban_and_no_check(off):
    assert X.identifier_of("LEI") is None and X.identifier_of("IBAN") is None
    assert X.identifiers() is X.IDENTIFIERS and "LEI" not in X.IDENTIFIERS
    assert X._norm_of("M1", "organisation number") == "ID" == X._norm_of("M1", "vat id") == X._norm_of("M1", "GLN")


def test_on_lei_and_iban_are_identifiers_and_the_norms_check(on):
    assert X.identifier_of("LEI") == "LEI" and X.identifier_of("Vendor_IBAN") == "IBAN"
    assert X.identifier_of("REGISTRATION_NUMBER") == "organisation number"
    assert [X._norm_of("M1", k) for k in ("organisation number", "vat id", "LEI", "IBAN", "GLN", "DUNS number")] == \
        ["ORGNR", "VAT", "LEI", "IBAN", "GLN", "ID"]
    assert X._norm_of("M2", "vat id") == "S1"
    assert CM.identifier_for("supplier")("IBAN") == "IBAN"


def test_on_the_extension_is_never_read_with_the_switch_off(off):
    s, ex = _ids()
    res = X.count(s, ex)
    assert [c["id"] for c in res["candidates"]] == [ORG, "match:sap.KNA1.NAME1~bc.CUSTOMER.NAME"]
    assert all("a_bad" not in c["counts"] for c in res["candidates"])


# ------------------------------------------------------------------------------------------------ the demo's trap
def test_the_placeholder_series_pairs_without_the_check(off):
    s, ex = _ids()
    c = _by_id(X.count(s, ex))[ORG]
    assert c["norm"] == "ID" and c["counts"]["offer"] == "accept"           # Accept would be offered...
    truth = _truth()
    pairs = ex(X.pairs_sql(c, X.sides(s), joined_only=True))
    wrong = [r for r in pairs if truth[("sap", f"{r['a0']}|{r['a1']}")] != truth[("bc", r["b0"])]]
    assert len(wrong) == 2                                                    # ...and would join four companies


def test_with_the_check_the_series_never_pairs_and_is_a_finding(on):
    s, ex = _ids()
    c = _by_id(X.count(s, ex))[ORG]
    k = c["counts"]
    assert c["norm"] == "ORGNR" and k["offer"] == "finding" and k["a_bad"] == 2 and k["b_bad"] == 2
    assert k["b_filled"] == 16 and k["b_found"] == 14 and k["share"] < X.HOLDS   # a wrong digit counts as filled
    assert "2 bc.CUSTOMER values fail the organisation number's check digit: a finding, never a match" in k["warnings"]
    truth = _truth()
    pairs = ex(X.pairs_sql(c, X.sides(s)))
    assert pairs and all(truth[("sap", f"{r['a0']}|{r['a1']}")] == truth[("bc", r["b0"])] for r in pairs)
    with pytest.raises(X.MatchDecisionError, match="fewer than 95 %"):
        X.decide(X.merge([X.card(c)], None), [{"item": ORG}])


def test_valid_vat_ids_and_leis_hold_and_a_bad_gln_is_a_finding(on):
    s, ex = _ids()
    got = _by_id(X.count(s, ex))
    assert [got[i]["counts"]["offer"] for i in (VAT, LEI, GLN)] == ["accept", "accept", "finding"]
    assert got[GLN]["counts"]["b_bad"] == 1 and got[VAT]["counts"]["a_bad"] == got[VAT]["counts"]["b_bad"] == 0
    truth = _truth()
    for cid in (VAT, LEI):
        for r in ex(X.pairs_sql(got[cid], X.sides(s), joined_only=True)):
            assert truth[("sap", f"{r['a0']}|{r['a1']}")] == truth[("bc", r["b0"])]
    assert X.line(got[LEI]) == "5 of 5 Business Central customers found in SAP (100 %), by an official identifier. Accept is offered."


def test_an_iban_is_the_same_bank_account_for_review_only(on):
    s, ex = _ids()
    c = _by_id(X.count(s, ex))[IBAN]
    k = c["counts"]
    assert c["rule"] == "M1" and c["class"] == "review" and c["rule_name"] == "same bank account" and k["offer"] == "review"
    assert k["b_bad"] == 1 and "by the same bank account (IBAN). For your review." in X.line(c)
    assert any("never a key on its own" in e for e in X.evidence(c))
    with pytest.raises(X.MatchDecisionError, match="review only"):
        X.decide(X.merge([X.card(c)], None), [{"item": IBAN}])
    truth = _truth()
    pairs = ex(X.pairs_sql(c, X.sides(s)))
    assert any(truth[("sap", f"{r['a0']}|{r['a1']}")] != truth[("bc", r["b0"])] for r in pairs)   # a factoring account


def test_an_iban_is_never_a_key_even_when_every_value_is_found(on):
    one = {"sap": {"KNA1": (["MANDT", "KUNNR", "NAME1", "IBAN"], ["string"] * 4,
                            [("100", "1", "A", "SE4550000000058398257466"), ("100", "2", "B", "DE89370400440532013000")])},
           "bc": {"CUSTOMER": (["NO", "NAME", "IBAN"], ["string"] * 3,
                               [("K1", "A", "SE4550000000058398257466"), ("K2", "B", "DE89370400440532013000")])}}
    s, ex = demo.sqlite(data=one)
    res = X.count(s, ex)
    c = _by_id(res)[IBAN]
    assert c["counts"]["share"] == 1.0 and c["counts"]["offer"] == "review" and c["counts"]["joined"] == 0
    items = X.decide(X.merge([X.card(x) for x in res["candidates"]], None), [])
    assert X.accepted(items) == [] and X.shared_entity(items) is None


def test_the_gold_of_an_accepted_checked_identifier_leaves_the_marked_values_out(on):
    s, ex = _ids()
    got = _by_id(X.count(s, ex))
    items = X.decide(X.merge([X.card(got[VAT]), X.card(got[LEI])], None), [{"item": VAT}, {"item": LEI}])
    acc = X.accepted(items)
    assert [m["norm"] for m in acc] == ["VAT", "LEI"]
    sql = X.gold_sql(acc, s)["xref_customer"]
    assert "SUBSTRING(a_0.v, 1, 1) <> '#'" in sql and "SUBSTRING(a_1.v, 1, 1) <> '#'" in sql
    con = ex.connection
    con.execute("ATTACH DATABASE ':memory:' AS gold")
    con.execute(sql.replace("CREATE OR REPLACE TABLE", "CREATE TABLE").replace(" AS STRING)", " AS TEXT)"))
    truth = _truth()
    keys: dict = {}
    for system, key, k in con.execute("SELECT source_system, source_key, customer_key FROM gold.xref_customer"):
        keys.setdefault(k, set()).add(truth[(system, key)])
    assert all(len(v) == 1 for v in keys.values())


def test_the_demo_numbers_are_computed_and_hold_their_checks():
    t = demo.tables(schemas=demo.IDS, ids=True)
    cols, _k, rows = t["sap"]["KNA1"]
    ix = {c: i for i, c in enumerate(cols)}
    for r in rows:
        org = r[ix["ORGNR"]]
        if org and I.se_orgnr(org) not in ("5560000002", "5560000003"):
            assert I.se_orgnr_valid(org) or I.no_orgnr_valid(org)
        assert I.iban_valid(r[ix["IBAN"]])
        assert r[ix["LEI"]] is None or I.lei_valid(r[ix["LEI"]])
        assert r[ix["GLN"]] is None or I.gln_valid(r[ix["GLN"]])
    assert not any(I.se_orgnr_valid(p) for p in ("5560000002", "5560000003"))
    assert demo.tables() == demo.tables(schemas=demo.SCHEMAS)                # the four schemas are untouched


def test_off_the_customer_product_and_supplier_answers_are_as_with_no_switch(monkeypatch):
    monkeypatch.setenv(CM.FLAG, "1")
    monkeypatch.setenv("KRUSGRAPH_CARD_MASTERS", "1")
    s, ex = demo.sqlite(data=demo.tables(schemas=demo.SUPPLY))
    monkeypatch.delenv(FLAG, raising=False)
    absent = (X.count(s, ex), CM.count(s, ex))
    monkeypatch.setenv(FLAG, "0")
    assert (X.count(s, ex), CM.count(s, ex)) == absent
    assert not any(c["norm"] in I.NORMS for r in (absent[0], *absent[1].values()) for c in r["candidates"])
