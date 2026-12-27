"""2026-12-27, round BANK1: bank files (camt.053, camt.054, pain.001, BgMax) as a source behind KRUSGRAPH_BANK_FILES.

Synthetic files only: invented names (Alpha AB, Beta Bygg AB) and computed fictitious IBANs (bank code 999)."""
from __future__ import annotations

import json
from decimal import Decimal

import pytest

from fabric_backend import bank_files as bf, bank_parse as bp, ingest_plan as ip, notebook, privacy, sap_pack
from fabric_backend.schema import Schema

SWITCH = bf.SWITCH


def _iban_ok(iban: str) -> bool:
    """ISO 13616 mod 97, for the fixtures only (the product's IBAN check is round IDCHK1's)."""
    s = iban[4:] + iban[:4]
    return int("".join(str(int(ch, 36)) for ch in s)) % 97 == 1


@pytest.fixture
def switch_on(monkeypatch):
    monkeypatch.setenv(SWITCH, "1")
    yield
    monkeypatch.delenv(SWITCH, raising=False)


@pytest.fixture
def switch_off(monkeypatch):
    monkeypatch.delenv(SWITCH, raising=False)


def _tables(name: str):
    return bp.parse(bf.demo_files()[name], name)


# ------------------------------------------------------------------ parsing ---------------------------------------
def test_the_fixture_ibans_are_fictitious_with_a_valid_check_digit():
    for iban in (bf.OWN_IBAN, bf.PAYER_IBAN, bf.PERSON_IBAN, bf.SUPPLIER_IBAN):
        assert iban.startswith("SE") and iban[4:7] == "999" and _iban_ok(iban)


def test_camt053_is_flattened_into_the_six_tables():
    r = _tables("demo_camt053.xml")
    assert (r["format"], r["version"]) == ("camt.053", "001.08")
    t = r["tables"]
    assert t["BANK_ACCOUNT"] == [{"ACCOUNT_ID": bf.OWN_IBAN, "IBAN": bf.OWN_IBAN, "OTHER_ID": None, "BANKGIRO": None,
                                  "CURRENCY": "SEK", "SOURCE_FORMAT": "camt.053"}]
    assert t["BANK_STATEMENT"][0]["STATEMENT_ID"] == "camt.053:DEMO-STMT-1"
    assert len(t["BANK_ENTRY"]) == 6
    first = t["BANK_ENTRY"][0]
    assert (first["ACCT_SVCR_REF"], first["BOOKING_DATE"], first["AMOUNT"], first["CDT_DBT_IND"]) == (
        "SVC-0001", "2026-12-21", Decimal("1000.00"), "CRDT")
    last = t["BANK_ENTRY"][5]
    assert (last["CDT_DBT_IND"], last["SIGNED_AMOUNT"]) == ("DBIT", Decimal("-300.00"))
    # camt.053.001.08 wraps the debtor in Pty
    assert t["BANK_COUNTERPARTY"][1]["NAME"] == "Beta Bygg AB" and t["BANK_COUNTERPARTY"][1]["IBAN"] == bf.PAYER_IBAN
    assert t["BANK_REFERENCE"][0]["SOURCE_PATH"] == "RmtInf/Strd/CdtrRefInf/Ref"


def test_camt054_reads_the_party_without_pty_and_an_rf_reference_unchecked():
    t = _tables("demo_camt054.xml")["tables"]
    assert t["BANK_STATEMENT"][0]["MESSAGE_VERSION"] == "001.04"
    assert t["BANK_COUNTERPARTY"][0]["NAME"] == "Beta Bygg AB"
    ref = t["BANK_REFERENCE"][0]
    assert (ref["REFERENCE_KIND"], ref["CHECK_RESULT"]) == ("RF", "not_checked")
    assert t["BANK_TRANSACTION"][0]["END_TO_END_ID"] == "E2E-BETA-9"


def test_pain001_reads_end_to_end_id_instr_id_amount_and_creditor():
    r = _tables("demo_pain001.xml")
    assert (r["format"], r["version"]) == ("pain.001", "001.09")
    t = r["tables"]
    tx = t["BANK_TRANSACTION"][0]
    assert (tx["END_TO_END_ID"], tx["INSTR_ID"], tx["PAYMENT_INFO_ID"], tx["AMOUNT"], tx["CURRENCY"]) == (
        "E2E-ALPHA-PAY-1", "DEMO-INSTR-1", "DEMO-PMT-1", Decimal("300.00"), "SEK")
    assert t["BANK_ENTRY"][0]["REQUESTED_DATE"] == "2026-12-21"
    cp = t["BANK_COUNTERPARTY"][0]
    assert (cp["ROLE"], cp["NAME"], cp["IBAN"]) == ("creditor", "Delta Leverans AB", bf.SUPPLIER_IBAN)
    assert t["BANK_REFERENCE"][0]["CHECK_RESULT"] == "passed"


def test_pain001_version_03_has_the_date_in_reqdexctndt_itself():
    xml = ("<Document xmlns=\"urn:iso:std:iso:20022:tech:xsd:pain.001.001.03\"><CstmrCdtTrfInitn><GrpHdr><MsgId>M3</MsgId>"
           "</GrpHdr><PmtInf><PmtInfId>P3</PmtInfId><ReqdExctnDt>2026-12-23</ReqdExctnDt><DbtrAcct><Id><IBAN>"
           f"{bf.OWN_IBAN}</IBAN></Id></DbtrAcct><CdtTrfTxInf><PmtId><EndToEndId>E3</EndToEndId></PmtId>"
           "<Amt><InstdAmt Ccy=\"EUR\">5.5</InstdAmt></Amt></CdtTrfTxInf></PmtInf></CstmrCdtTrfInitn></Document>")
    r = bp.parse(xml.encode(), "p3.xml")
    assert r["version"] == "001.03"
    assert r["tables"]["BANK_ENTRY"][0]["REQUESTED_DATE"] == "2026-12-23"
    assert r["tables"]["BANK_TRANSACTION"][0]["INSTR_ID"] is None


def test_bgmax_records_are_read_by_position():
    r = _tables("demo_bgmax.txt")
    assert (r["format"], r["version"]) == ("bgmax", "01")
    t = r["tables"]
    assert t["BANK_ACCOUNT"][0]["ACCOUNT_ID"] == "BG99999991" and t["BANK_ACCOUNT"][0]["CURRENCY"] == "SEK"
    e1, e2 = t["BANK_ENTRY"]
    assert (e1["AMOUNT"], e1["BOOKING_DATE"], e1["ACCT_SVCR_REF"], e1["RECORD_TYPE"]) == (
        Decimal("400"), "2026-12-22", "000000000101", "20")
    assert e2["AMOUNT"] == Decimal("150")
    assert t["BANK_STATEMENT"][0]["MESSAGE_ID"] == "00001"
    assert t["BANK_COUNTERPARTY"][0]["NAME"] == "Gamma Konsult AB" and t["BANK_COUNTERPARTY"][0]["BANKGIRO"] == "99999992"
    assert t["BANK_REFERENCE"][0]["BGMAX_REFERENCE_CODE"] == "2" and t["BANK_REFERENCE"][0]["CHECK_RESULT"] == "passed"


def test_unknown_bgmax_record_types_are_ignored_and_listed():
    r = _tables("demo_bgmax.txt")
    assert r["ignored"] == [{"line": 8, "record_type": "99"}]
    assert len(r["tables"]["BANK_ENTRY"]) == 2                     # the 99 record changed nothing
    text = bf.demo_files()["demo_bgmax.txt"].decode("latin-1").splitlines()
    extra = text[:3] + ["27Storgatan 1".ljust(80), "XYsomething".ljust(80)] + text[3:]
    r2 = bp.parse_bgmax("\n".join(extra), "x.txt")
    assert [x["record_type"] for x in r2["ignored"]] == ["27", "XY", "99"]
    assert r2["tables"]["BANK_ENTRY"] == r["tables"]["BANK_ENTRY"]


def test_a_file_that_is_not_bgmax_is_refused():
    with pytest.raises(bp.Refused):
        bp.parse_bgmax("05" + " " * 78, "x.txt")


def test_ocr_mod10():
    assert bp.ocr_mod10("10002343") and bp.ocr_mod10("10002350")
    assert not bp.ocr_mod10("10002344") and not bp.ocr_mod10("") and not bp.ocr_mod10("12A4")


# ------------------------------------------------------------------ safe XML --------------------------------------
@pytest.mark.parametrize("head", [
    "<!DOCTYPE Document [<!ENTITY xxe SYSTEM \"file:///etc/passwd\">]>",
    "<!doctype Document>",
    "<!DOCTYPE Document [<!ENTITY a \"aaaa\"><!ENTITY b \"&a;&a;&a;&a;\">]>",
    "<!ENTITY x SYSTEM \"http://example.invalid/x\">",
])
def test_a_doctype_or_entity_is_refused_before_parsing(head):
    xml = f"<?xml version=\"1.0\"?>{head}<Document><BkToCstmrStmt/></Document>".encode()
    with pytest.raises(bp.Refused, match="DOCTYPE or an ENTITY"):
        bp.parse(xml, "evil.xml")
    flat = bf.flatten({"evil.xml": xml})
    assert flat["refused"] == [{"file": "evil.xml", "why": "the file declares a DOCTYPE or an ENTITY; bank files need neither, so it is not read"}]
    assert all(rows == [] for rows in flat["tables"].values())


def test_an_unknown_message_and_broken_xml_are_refused():
    with pytest.raises(bp.Refused, match="not camt.053"):
        bp.parse(b"<Document><Other/></Document>", "x.xml")
    with pytest.raises(bp.Refused, match="well-formed"):
        bp.parse(b"<Document><BkToCstmrStmt>", "x.xml")


# ------------------------------------------------------------------ the demo traps --------------------------------
def test_the_demo_finds_every_planted_trap():
    d = bf.demo()
    by = {f["rule"]: f for f in d["findings"]}
    assert sorted(by) == sorted(bf.TRAPS) == ["B1", "B2", "B3", "B4", "C1"]
    assert by["B1"]["where"] == ["camt.053:DEMO-STMT-1 entry 1"]
    assert sorted(by["B2"]["where"]) == ["bgmax:20261222061500000000:99999991:00001 entry 2: 10002369 (mod 10)",
                                         "camt.053:DEMO-STMT-1 entry 2: 10002344 (mod 10)"]
    assert by["B3"]["reference"] == "10002350" and by["B3"]["amounts"] == ["500.00", "500.00"]
    assert by["B4"]["end_to_end_id"] == "E2E-PRIV-1" and by["B4"]["rows"] == 2
    assert by["C1"]["currencies"] == ["EUR", "SEK"] and by["C1"]["account"] == bf.OWN_IBAN
    assert d["ignored"] == [{"file": "demo_bgmax.txt", "line": 8, "record_type": "99"}]


def test_notprovided_is_never_an_end_to_end_id():
    t = bf.flatten(bf.demo_files())["tables"]["BANK_TRANSACTION"]
    assert not any(x["END_TO_END_ID"] == "NOTPROVIDED" for x in t)
    assert [x["END_TO_END_ID_PLACEHOLDER"] for x in t if x["END_TO_END_ID_PLACEHOLDER"]] == ["NOTPROVIDED"]


def test_a_payment_order_and_its_statement_entry_are_not_a_b4_duplicate():
    d = bf.demo()
    assert not any(f["rule"] == "B4" and f["end_to_end_id"] == "E2E-ALPHA-PAY-1" for f in d["findings"])


def test_the_demo_relationships_hold_on_its_rows():
    t = bf.flatten(bf.demo_files())["tables"]
    keys = {"BANK_ENTRY": {(e["STATEMENT_ID"], e["ENTRY_NO"]) for e in t["BANK_ENTRY"]},
            "BANK_TRANSACTION": {(x["STATEMENT_ID"], x["ENTRY_NO"], x["TX_NO"]) for x in t["BANK_TRANSACTION"]}}
    assert all((x["STATEMENT_ID"], x["ENTRY_NO"]) in keys["BANK_ENTRY"] for x in t["BANK_TRANSACTION"])
    for table in ("BANK_REFERENCE", "BANK_COUNTERPARTY"):
        assert all((x["STATEMENT_ID"], x["ENTRY_NO"], x["TX_NO"]) in keys["BANK_TRANSACTION"] for x in t[table])
    accounts = {a["ACCOUNT_ID"] for a in t["BANK_ACCOUNT"]}
    assert all(e["ACCOUNT_ID"] in accounts for e in t["BANK_ENTRY"])
    for table, key in (("BANK_ENTRY", ("STATEMENT_ID", "ENTRY_NO")), ("BANK_COUNTERPARTY", ("STATEMENT_ID", "ENTRY_NO", "TX_NO", "ROLE"))):
        rows = [tuple(r[c] for c in key) for r in t[table]]
        assert len(rows) == len(set(rows))


# ------------------------------------------------------------------ masking ---------------------------------------
def test_the_counterparty_name_and_iban_are_masked_unless_asked():
    d = bf.demo()
    cps = d["tables"]["BANK_COUNTERPARTY"]
    assert all(c["NAME"] in (None, bf.MASK) and c["IBAN"] in (None, bf.MASK) for c in cps)
    assert {(p["column"], p["rule"]) for p in d["personal_data"]} == {
        ("NAME", "P1"), ("IBAN", "P7"), ("OTHER_ID", "P7"), ("ORG_NUMBER", "P4"), ("REMITTANCE_TEXT", "P1"), ("ADDITIONAL_INFO", "P1")}
    assert bf.PERSON_IBAN not in json.dumps(d) and "Private Payer" not in json.dumps(d)
    shown = bf.demo(show_personal_data=True)
    assert bf.PERSON_IBAN in json.dumps(shown["tables"])


def test_drafted_queries_leave_out_personal_columns_unless_asked():
    hidden = " ".join(q["sql"] for q in bf.queries())
    assert "c.NAME" not in hidden and "c.IBAN" not in hidden and "c.OTHER_ID" not in hidden
    shown = " ".join(q["sql"] for q in bf.queries(show_personal_data=True))
    assert "c.NAME" in shown and "c.IBAN" in shown


def _flat_schema() -> Schema:
    rows = [("silver", t.lower(), c, "nvarchar", i) for t, cs in bp.TABLES.items() for i, c in enumerate(cs, 1)]
    return Schema.from_information_schema(rows, schema="silver")


def test_privacy_flags_the_counterparty_through_the_pack_with_the_switch(switch_on):
    got = privacy.personal_columns(_flat_schema())
    assert got[("bank_counterparty", "NAME")]["rule"] == "P1"
    assert got[("bank_counterparty", "IBAN")] == {"rule": "P7", "what": "a bank account number",
                                                  "why": "the bank_files pack names BANK_COUNTERPARTY.IBAN a bank account number"}


def test_privacy_without_the_switch_flags_what_it_flagged_before(switch_off):
    got = privacy.personal_columns(_flat_schema())
    assert ("bank_counterparty", "IBAN") not in got and ("bank_counterparty", "NAME") not in got


# ------------------------------------------------------------------ pack, cards, notebook -------------------------
def test_the_pack_follows_the_pack_schema_and_has_no_problems(switch_on):
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads((sap_pack.PACKS / "pack.schema.json").read_text(encoding="utf-8"))
    path = bf.DATA / "packs" / bf.PACK / "bank_files.json"
    assert list(jsonschema.Draft7Validator(schema).iter_errors(json.loads(path.read_text(encoding="utf-8")))) == []
    assert sap_pack.problems(sap_pack.load(bf.PACK)) == []


def test_the_pack_matches_the_flattened_tables_with_its_keys_and_links(switch_on):
    m = sap_pack.match_any(_flat_schema())
    assert m is not None and m.pack == bf.PACK and len(m.tables) == 6
    assert bf.PACK in sap_pack.available()


def test_the_cards_are_sound_and_the_ingest_plan_reads_them(switch_on):
    assert ip.problems() == []
    assert {"bank_iso20022", "bgmax"} <= set(ip.cards())
    plan = ip.build("unpaid invoices from our camt.053 statements and BgMax files")
    systems = {s["id"]: s for s in plan["systems"]}
    assert systems["bank_iso20022"]["route"]["route"] == "dataflow"
    assert systems["bgmax"]["route"]["route"] == "file_export"
    plan2 = ip.build("unpaid invoices from camt.053 files", has=["files_in_sharepoint"])
    assert {s["id"]: s for s in plan2["systems"]}["bank_iso20022"]["route"]["route"] == "shortcut"
    nb = systems["bgmax"]["notebook_draft"]
    assert nb["creates"] == [] and nb["runs"] is False
    assert [o["key"] for o in systems["bgmax"]["objects"] if o["object"] == "bank_entry"] == [["STATEMENT_ID", "ENTRY_NO"]]


def test_the_notebook_draft_carries_the_tested_parser_and_compiles():
    d = bf.notebook_draft()
    cells = notebook.parse(d["source"])
    assert [k for k, _ in cells] == ["markdown", "parameters", "code", "code", "code"]
    parser = (bf.DATA.parent / "bank_parse.py").read_text(encoding="utf-8").strip("\n")
    assert cells[3][1] == parser
    for _, text in cells[1:]:
        compile(text, "<cell>", "exec")
    assert d["writes"] == [f"silver.{t.lower()}" for t in bp.TABLES]


def test_the_ocr_and_iban_checks_are_idchk1s():
    from fabric_backend import id_checks
    assert bp._luhn is id_checks.luhn_valid
    samples = ["10002343", "10002344", "10002350", "10002369", "4455663", "79927398713"]
    assert [bp.ocr_mod10(s) for s in samples] == [id_checks.luhn_valid(s) for s in samples]
    assert bf.iban_check(bf.OWN_IBAN) == "passed" and bf.iban_check("SE9399900000000000000002") == "failed"
    assert bf.iban_check(None) == "not_checked"


def test_the_notebook_carries_idchk1s_luhn_and_its_parser_runs_on_it():
    import inspect
    from fabric_backend import id_checks
    cells = notebook.parse(bf.notebook_draft()["source"])
    assert inspect.getsource(id_checks.luhn_valid).strip("\n") in cells[2][1]
    ns: dict = {}
    exec(compile(cells[2][1], "<luhn cell>", "exec"), ns)          # the notebook's cells share one namespace
    import builtins
    real_import = builtins.__import__

    def no_krusgraph(name, *a, **k):                                 # as in the customer's Fabric
        if name.startswith("fabric_backend"):
            raise ImportError(name)
        return real_import(name, *a, **k)
    builtins.__import__ = no_krusgraph
    try:
        exec(compile(cells[3][1], "<parser cell>", "exec"), ns)
    finally:
        builtins.__import__ = real_import
    assert ns["_luhn"] is ns["luhn_valid"] and ns["luhn_valid"] is not id_checks.luhn_valid
    got = ns["parse"](bf.demo_files()["demo_camt053.xml"], "demo_camt053.xml")
    assert [r["CHECK_RESULT"] for r in got["tables"]["BANK_REFERENCE"]] == ["passed", "failed", "passed", "passed", "passed"]


# ------------------------------------------------------------------ the switch off --------------------------------
def test_with_the_switch_off_nothing_is_added(switch_off):
    assert bf.cards() == {} and bf.packs() == {}
    assert not {"bank_iso20022", "bgmax"} & set(ip.cards())
    assert bf.PACK not in sap_pack.available()
    assert sap_pack.match_any(_flat_schema()) is None or sap_pack.match_any(_flat_schema()).pack != bf.PACK
    plan = ip.build("unpaid invoices from our camt.053 statements and BgMax files")
    assert "notebook_draft" not in json.dumps(plan)


def test_the_switch_reads_only_true_words():
    assert bf.on({SWITCH: "1"}) and bf.on({SWITCH: "true"}) and not bf.on({SWITCH: "0"}) and not bf.on({})
