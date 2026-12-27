"""2026-12-27, round PEPPOL1: Peppol BIS Billing 3.0 e-invoices as a source (fabric_backend/peppol.py, peppol_parse.py),
behind KRUSGRAPH_PEPPOL, off by default.

The known answer of the demo (peppol.demo_files: five synthetic documents and one refused file; peppol.demo_tables:
the six flattened tables in `peppol` and an invented ERP in `erp` with Business Central's master names):
- Alpha AB's EndpointID (0007) holds its check digit: ORGNR filled, M1 pairs it with ERP vendor V1;
- Beta Bygg AB's (0007) has a wrong check digit: EI1 failed, ORGNR empty, never paired with V2 (the right number);
- Gamma Konsult's is under schemeID 9999: EI1 unknown_scheme, never paired with V3 (which holds the same code);
- Delta Verk AS (0192) pairs with V4 by the Norwegian check; Zeta kommun (0088, a GLN) with customer C20;
- CN-1001 credits INV-1001 of the same seller: the preceding-invoice relationship holds, SIGN -1;
- INV-1001 line 1's GTIN pairs with ERP item I1; line 2's GTIN has a wrong check digit (EI2): counted as bad, never
  paired with I2, so the product M1 is a finding (1 of 2 found);
- a file with a DOCTYPE and an ENTITY is refused.
"""
from __future__ import annotations

import json
from decimal import Decimal

import pytest

from fabric_backend import card_masters as CM
from fabric_backend import concept_masters as XL
from fabric_backend import cross_match as X
from fabric_backend import id_checks
from fabric_backend import infer
from fabric_backend import ingest_plan as I
from fabric_backend import multi_system_demo as demo
from fabric_backend import peppol as P
from fabric_backend import peppol_parse as PP
from fabric_backend import sap_pack

SWITCHES = (P.SWITCH, id_checks.FLAG, XL.FLAG, CM.FLAG)


@pytest.fixture()
def off(monkeypatch):
    monkeypatch.delenv(P.SWITCH, raising=False)


@pytest.fixture()
def on(monkeypatch):
    monkeypatch.setenv(P.SWITCH, "1")


@pytest.fixture()
def all_on(monkeypatch):
    for s in SWITCHES:
        monkeypatch.setenv(s, "1")


def _tables():
    return P.demo()["tables"]


def _doc(tables, number):
    return next(d for d in tables["PEPPOL_INVOICE"] if d["INVOICE_ID"] == number)


# ------------------------------------------------------------------------------------------------ off: as before
@pytest.mark.parametrize("others", [(), (id_checks.FLAG, XL.FLAG, CM.FLAG)])
def test_off_nothing_is_added(off, monkeypatch, others):
    for s in others:
        monkeypatch.setenv(s, "1")
    assert P.on() is False and P.cards() == {} and P.packs() == {}
    assert "peppol_bis3" not in I.cards() and "peppol_bis3" not in sap_pack.available()
    assert all(m["system"] != P.SYSTEM for m in CM.masters())
    assert all(d["table"] != "PEPPOL_INVOICE" for d in CM.documents())
    assert all(m["system"] != P.SYSTEM for c in XL.CONCEPTS for m in XL.masters(c))
    if not others:
        assert CM.masters() is X.MASTERS
    s, _ = demo.sqlite(data=P.demo_tables())
    assert "peppol" not in X.sides(s)                                     # the tables are there, Peppol is not read
    assert infer.plan(s).pack is None or "peppol" not in (infer.plan(s).pack.get("by_schema") or {})
    assert not I.detect("our peppol e-invoices")


# ------------------------------------------------------------------------------------------------ parsing
def test_the_demo_parses_into_six_tables():
    d = P.demo()
    t = d["tables"]
    assert d["read"] == 5 and [f for f, _ in d["refused"]] == ["refused-doctype.xml"]
    assert {k: len(v) for k, v in t.items()} == {"PEPPOL_INVOICE": 5, "PEPPOL_INVOICE_LINE": 6, "PEPPOL_VAT": 5,
                                                 "PEPPOL_SELLER": 4, "PEPPOL_BUYER": 2, "PEPPOL_ITEM": 4}
    inv = _doc(t, "INV-1001")
    assert (inv["SELLER_ENDPOINT_SCHEME"], inv["SELLER_ENDPOINT_ID"]) == ("0007", P.ALPHA)
    assert (inv["BUYER_ENDPOINT_SCHEME"], inv["BUYER_ENDPOINT_ID"]) == ("0007", P.KUND)
    assert inv["DOCUMENT_KIND"] == "invoice" and inv["TYPE_CODE"] == "380" and inv["SIGN"] == 1
    assert inv["ISSUE_DATE"] == "2026-11-02" and inv["DUE_DATE"] == "2026-12-02" and inv["CURRENCY"] == "SEK"
    assert inv["ORDER_REFERENCE"] == "PO-501" and inv["PAYMENT_ID"] == P.OCR and inv["PAYMENT_MEANS_CODE"] == "30"
    assert inv["LINE_EXTENSION_AMOUNT"] == Decimal("1500.00") and inv["TAX_AMOUNT"] == Decimal("375.00")
    assert inv["PAYABLE_AMOUNT"] == Decimal("1875.00") and inv["PAYMENT_MEANS_COUNT"] == 1
    lines = [x for x in t["PEPPOL_INVOICE_LINE"] if x["INVOICE_ID"] == "INV-1001"]
    assert [(x["LINE_ID"], x["SELLERS_ITEM_CODE"], x["GTIN"], x["QUANTITY"], x["UNIT_CODE"]) for x in lines] == [
        ("1", "A-100", P.GTIN_OK, Decimal("10"), "EA"), ("2", "A-200", P.GTIN_BAD, Decimal("5"), "EA")]
    vat = [x for x in t["PEPPOL_VAT"] if x["INVOICE_ID"] == "INV-1001"]
    assert [(v["VAT_NO"], v["VAT_CATEGORY"], v["VAT_RATE"], v["TAXABLE_AMOUNT"]) for v in vat] == [
        (1, "S", Decimal("25"), Decimal("1500.00"))]
    gamma = next(x for x in t["PEPPOL_INVOICE_LINE"] if x["INVOICE_ID"] == "INV-3001")
    assert gamma["ITEM_REF"] is None and gamma["GTIN"] is None                       # a line without an item


def test_a_credit_note_reads_its_own_paths():
    cn = _doc(_tables(), "CN-1001")
    assert cn["DOCUMENT_KIND"] == "credit_note" and cn["TYPE_CODE"] == "381" and cn["SIGN"] == -1
    assert cn["PRECEDING_INVOICE_ID"] == "INV-1001" and cn["PRECEDING_INVOICE_COUNT"] == 1
    assert cn["DUE_DATE"] is None and cn["PAYMENT_ID"] is None
    line = next(x for x in _tables()["PEPPOL_INVOICE_LINE"] if x["INVOICE_ID"] == "CN-1001")
    assert line["QUANTITY"] == Decimal("2") and line["DOCUMENT_KIND"] == "credit_note"


def test_parties_and_items_are_read_once():
    t = _tables()
    sellers = {(p["ENDPOINT_SCHEME"], p["ENDPOINT_ID"]) for p in t["PEPPOL_SELLER"]}
    assert len(sellers) == len(t["PEPPOL_SELLER"]) == 4
    items = [(i["SELLER_ENDPOINT_ID"], i["ITEM_REF"]) for i in t["PEPPOL_ITEM"]]
    assert sorted(items) == sorted([(P.ALPHA, "A-100"), (P.ALPHA, "A-200"), (P.BETA, "B-1"), (P.DELTA, "D-7")])


def test_another_root_is_refused():
    with pytest.raises(PP.Refused, match="not a UBL"):
        PP.parse(b'<?xml version="1.0"?><Order xmlns="urn:example"/>')
    with pytest.raises(PP.Refused, match="well-formed"):
        PP.parse(b"<Invoice")


# ------------------------------------------------------------------------------------------------ safe XML
@pytest.mark.parametrize("data", [
    b'<?xml version="1.0"?>\n<!DOCTYPE Invoice SYSTEM "http://example.invalid/x.dtd">\n<Invoice/>',
    b'<?xml version="1.0"?><!DOCTYPE lol [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;&a;">]><Invoice>&b;</Invoice>',
    b'<?xml version="1.0"?><!doctype Invoice><Invoice/>',
    b'<?xml version="1.0"?><Invoice><!ENTITY x "y"></Invoice>',
    '<?xml version="1.0" encoding="UTF-16"?><!DOCTYPE Invoice [<!ENTITY a "a">]><Invoice/>'.encode("utf-16"),
])
def test_a_doctype_or_entity_is_refused(data):
    with pytest.raises(PP.Refused, match="DOCTYPE or ENTITY"):
        PP.parse(data)


def test_the_xml_is_read_by_bank1s_safe_reading(monkeypatch):
    from fabric_backend import bank_parse
    seen = []
    real = bank_parse.safe_root
    monkeypatch.setattr(bank_parse, "safe_root", lambda data: seen.append(len(data)) or real(data))
    PP.parse(P.demo_files()["alpha-INV-1001.xml"])
    assert seen and PP._bank is bank_parse


@pytest.mark.parametrize("encoding", ["utf-16", "utf-16-le", "utf-16-be", "utf-32", "utf-32-le", "utf-32-be"])
@pytest.mark.parametrize("head", ['<!DOCTYPE Document [<!ENTITY a "aaaa">]>', '<!ENTITY x SYSTEM "http://example.invalid/x">'])
def test_bank_safe_root_decodes_utf16_and_utf32_before_it_refuses(encoding, head):
    """bank_parse.safe_root (round BANK1) refuses a DOCTYPE or ENTITY in a UTF-16 or UTF-32 camt file, and the Peppol
    parser through it; the same file without the declaration is read as before (UTF-16), or not read as before (UTF-32,
    which ElementTree does not read)."""
    from fabric_backend import bank_files, bank_parse
    camt = ('<?xml version="1.0" encoding="{enc}"?>{head}<Document xmlns="urn:iso:std:iso:20022:tech:xsd:camt.053.001.08">'
            '<BkToCstmrStmt/></Document>')
    bad = camt.format(enc=encoding.split("-")[0].upper() + "-" + encoding.split("-")[1][:2], head=head).encode(encoding)
    with pytest.raises(bank_parse.Refused, match="DOCTYPE or an ENTITY"):
        bank_parse.safe_root(bad)
    assert bank_files.flatten({"evil.xml": bad})["refused"][0]["file"] == "evil.xml"
    good = camt.format(enc=encoding.split("-")[0].upper() + "-" + encoding.split("-")[1][:2], head="").encode(encoding)
    if encoding.startswith("utf-16"):
        assert bank_parse.safe_root(good).tag.endswith("Document")
    else:                                      # ElementTree reads no UTF-32, with or without this check
        with pytest.raises(bank_parse.Refused, match="well-formed"):
            bank_parse.safe_root(good)
    inv = '<?xml version="1.0" encoding="UTF-16"?>' + head + '<Invoice/>'
    with pytest.raises(PP.Refused, match="DOCTYPE or ENTITY"):
        PP.parse(inv.encode(encoding))


def test_a_file_too_large_is_refused(monkeypatch):
    monkeypatch.setattr(PP, "MAX_BYTES", 10)
    with pytest.raises(PP.Refused, match="larger"):
        PP.parse(P.demo_files()["alpha-INV-1001.xml"])


def test_the_parser_opens_no_network(monkeypatch):
    import socket

    def refuse(*a, **k):
        raise AssertionError("network")
    monkeypatch.setattr(socket, "socket", refuse)
    assert P.demo()["read"] == 5


# ------------------------------------------------------------------------------------------------ M1 per scheme
@pytest.mark.parametrize("scheme, value, want", [
    ("0007", P.ALPHA, ("passed", "ORGNR")),
    ("0007", P.BETA, ("failed", None)),
    ("0007", P.ALPHA[:6] + "-" + P.ALPHA[6:], ("shape", None)),          # Peppol asks 10 digits (R049)
    ("0007", P.DELTA, ("shape", None)),                                   # a Norwegian number under the Swedish code
    ("0192", P.DELTA, ("passed", "ORGNR")),
    ("0192", P._wrong(P.DELTA), ("failed", None)),
    ("0088", P.ZETA_GLN, ("passed", "GLN")),
    ("0088", P._wrong(P.ZETA_GLN), ("failed", None)),
    ("9999", P.GAMMA, ("unknown_scheme", None)),
    ("0208", "0123456749", ("unknown_scheme", None)),                     # an EAS code Krusgraph does not read
    (None, P.ALPHA, ("unknown_scheme", None)),
    ("0007", "", ("missing", None)),
])
def test_endpoint_check_per_scheme(scheme, value, want):
    assert PP.endpoint_check(scheme, value) == want


def test_the_checks_are_id_checks_own():
    assert id_checks.se_orgnr_valid(P.ALPHA) and not id_checks.se_orgnr_valid(P.BETA)
    assert id_checks.no_orgnr_valid(P.DELTA) and id_checks.gln_valid(P.ZETA_GLN)
    assert PP._CHECK == {"0007": id_checks.se_orgnr_valid, "0192": id_checks.no_orgnr_valid, "0088": id_checks.gln_valid}


def test_m1_pairs_by_scheme_and_never_a_finding(all_on):
    s, ex = demo.sqlite(data=P.demo_tables())
    assert X.sides(s)["peppol"]["table"] == "peppol.PEPPOL_BUYER"
    assert X.sides(s, "supplier")["peppol"]["table"] == "peppol.PEPPOL_SELLER"
    assert X.sides(s, "product")["peppol"]["table"] == "peppol.PEPPOL_ITEM"
    got = {}
    for concept in ("customer", "supplier", "product"):
        r = X.count(s, ex, concept=concept)
        sd = X.sides(s, concept)
        for c in r["candidates"]:
            if c["rule"] != "M1":
                continue
            pairs = ex(X.pairs_sql(c, sd))
            got[(concept, c["identifier"])] = (c["counts"], sorted(str(p["b0"]) for p in pairs))
    sup = got[("supplier", "organisation number")]
    assert sup[1] == ["V1", "V4"]                                           # Alpha (0007) and Delta (0192); not Beta, Gamma
    assert (sup[0]["a_filled"], sup[0]["a_found"], sup[0]["offer"]) == (2, 2, "accept")
    assert got[("customer", "organisation number")][1] == ["C10"]           # Kund AB (0007)
    assert got[("customer", "GLN")][1] == ["C20"]                           # Zeta kommun (0088)
    prod = got[("product", "GTIN")]
    assert prod[1] == ["I1"] and prod[0]["a_bad"] == 1 and prod[0]["offer"] == "finding"


def test_an_unknown_scheme_or_a_wrong_check_digit_is_never_a_key_link(all_on):
    s, ex = demo.sqlite(data=P.demo_tables())
    sd = X.sides(s, "supplier")
    for c in X.count(s, ex, concept="supplier")["candidates"]:
        if c["class"] != "key":
            continue
        partners = {str(p["b0"]) for p in ex(X.pairs_sql(c, sd))}
        assert not partners & {"V2", "V3"}, c["id"]


# ------------------------------------------------------------------------------------------------ findings: the traps
def test_the_demo_traps_are_found():
    f = P.demo()["findings"]
    by = sorted((x["rule"], x.get("status") or x.get("value")) for x in f)
    assert by == [("EI1", "failed"), ("EI1", "unknown_scheme"), ("EI2", P.GTIN_BAD)]
    assert {x["value"] for x in f if x["rule"] == "EI1"} == {P.BETA, P.GAMMA}
    t = _tables()
    alpha = next(p for p in t["PEPPOL_SELLER"] if p["ENDPOINT_ID"] == P.ALPHA)
    beta = next(p for p in t["PEPPOL_SELLER"] if p["ENDPOINT_ID"] == P.BETA)
    gamma = next(p for p in t["PEPPOL_SELLER"] if p["ENDPOINT_ID"] == P.GAMMA)
    assert alpha["ORGNR"] == P.ALPHA and beta["ORGNR"] is None and gamma["ORGNR"] is None and gamma["GLN"] is None
    assert set(P.TRAPS) == {"orgnr_ok", "check_digit", "unknown_scheme", "credit_note", "gtin", "per_scheme", "doctype"}


def test_the_other_rules_fire_on_planted_rows():
    t = json.loads(json.dumps(_tables(), default=str))
    for d in t["PEPPOL_INVOICE"]:
        for k in ("LINE_EXTENSION_AMOUNT",):
            d[k] = Decimal(d[k]) if d[k] is not None else None
    for x in t["PEPPOL_INVOICE_LINE"]:
        x["LINE_EXTENSION_AMOUNT"] = Decimal(x["LINE_EXTENSION_AMOUNT"])
    cn = next(d for d in t["PEPPOL_INVOICE"] if d["INVOICE_ID"] == "CN-1001")
    cn["PRECEDING_INVOICE_ID"] = "INV-9999"                                 # EI3: an invoice never read
    t["PEPPOL_INVOICE"].append(dict(next(d for d in t["PEPPOL_INVOICE"] if d["INVOICE_ID"] == "INV-2001")))  # EI4
    t["PEPPOL_INVOICE"][0]["LINE_EXTENSION_AMOUNT"] += 1                    # EI5
    t["PEPPOL_INVOICE"][0]["CUSTOMIZATION_ID"] = "urn:example"              # EI6
    rules = sorted({x["rule"] for x in P.findings(t)})
    assert rules == ["EI1", "EI2", "EI3", "EI4", "EI5", "EI6"]


def test_the_credit_note_is_linked_to_its_invoice(on):
    s, ex = demo.sqlite(data=P.demo_tables())
    p = infer.plan(s)
    assert p.pack["by_schema"]["peppol"] == "peppol_bis3"
    rels = {(r.source, tuple(r.source_cols), r.target, tuple(r.target_cols)) for r in p.relationships
            if r.source.startswith("peppol.")}
    assert ("peppol.PEPPOL_INVOICE", ("SELLER_ENDPOINT_SCHEME", "SELLER_ENDPOINT_ID", "PRECEDING_INVOICE_ID"),
            "peppol.PEPPOL_INVOICE", ("SELLER_ENDPOINT_SCHEME", "SELLER_ENDPOINT_ID", "INVOICE_ID")) in rels
    rows = ex("SELECT c.[INVOICE_ID] AS cn, i.[INVOICE_ID] AS inv, c.[SIGN] * c.[PAYABLE_AMOUNT] + i.[SIGN] * i.[PAYABLE_AMOUNT] AS net "
              "FROM [peppol].[PEPPOL_INVOICE] c JOIN [peppol].[PEPPOL_INVOICE] i ON i.[SELLER_ENDPOINT_SCHEME] = "
              "c.[SELLER_ENDPOINT_SCHEME] AND i.[SELLER_ENDPOINT_ID] = c.[SELLER_ENDPOINT_ID] AND i.[INVOICE_ID] = "
              "c.[PRECEDING_INVOICE_ID]")
    assert [(r["cn"], r["inv"], r["net"]) for r in rows] == [("CN-1001", "INV-1001", 1625.0)]   # 1875 - 250


# ------------------------------------------------------------------------------------------------ the pack, card, plan
def test_the_pack_is_valid_and_keys_are_the_task(on):
    jsonschema = pytest.importorskip("jsonschema")
    pack = json.loads((P.PACKS / P.PACK / f"{P.PACK}.json").read_text(encoding="utf-8"))
    jsonschema.validate(pack, json.loads((sap_pack.PACKS / "pack.schema.json").read_text(encoding="utf-8")))
    s, _ = demo.sqlite(data=P.demo_tables())
    keys = {t: k[0] for t, k in infer.plan(s).keys.items() if t.startswith("peppol.")}
    assert keys["peppol.PEPPOL_INVOICE"] == ["SELLER_ENDPOINT_SCHEME", "SELLER_ENDPOINT_ID", "INVOICE_ID"]
    assert keys["peppol.PEPPOL_INVOICE_LINE"] == ["SELLER_ENDPOINT_SCHEME", "SELLER_ENDPOINT_ID", "INVOICE_ID", "LINE_ID"]
    assert {t["name"]: t["key"] for t in pack["tables"]} == {
        t: (["ENDPOINT_SCHEME", "ENDPOINT_ID"] if t in ("PEPPOL_SELLER", "PEPPOL_BUYER") else
            keys[f"peppol.{t}"]) for t in PP.TABLES}
    cols = {t: set(c) for t, c in PP.TABLES.items()}
    for r in pack["relationships"]:
        assert set(r["source_cols"]) <= cols[r["source"]] and set(r["target_cols"]) <= cols[r["target"]]


def test_the_card_is_sound_and_the_plan_names_the_routes(on):
    assert "peppol_bis3" in I.cards() and I.problems() == []
    c = I.cards()["peppol_bis3"]
    assert [r["rule"] for r in c["routes"]] == ["I2", "I6", "I8"]
    for f in c["facts"].values():
        assert f["read"] != "learn" or f["url"].startswith("https://learn.microsoft.com/")
        assert f["read"] != "spec" or "/35f81dfd97a01043af84e4c546686fd6ff824877/" in f["url"]
    assert I.detect("our peppol e-invoices") == ["peppol_bis3"]
    p = I.build("invoices per customer", systems=["peppol_bis3"])
    s = p["systems"][0]
    assert s["card"] == "sources/peppol/peppol_bis3.json" and s["route"]["route"] == "dataflow"
    assert I.build("invoices per customer", systems=["peppol_bis3"], has=["files_in_sharepoint"])["systems"][0]["route"]["rule"] == "I2"
    nb = s["notebook_draft"]
    assert nb["creates"] == [] and nb["runs"] is False and "def parse(" in nb["source"]
    assert "def se_orgnr_valid(" in nb["source"] and "from .concept_masters" not in nb["source"]


def test_the_notebook_cells_run_without_krusgraph():
    """The check cell and the parser cell, run as the notebook runs them (no fabric_backend), read the demo the same."""
    import builtins
    from fabric_backend import notebook as nb
    cells = [code for kind, code in nb.parse(P.notebook_draft()["source"]) if kind == "code"]
    real = builtins.__import__

    def no_krusgraph(name, *a, **k):
        if name.startswith("fabric_backend"):
            raise ImportError(name)
        return real(name, *a, **k)
    ns: dict = {"__name__": "notebook"}
    builtins.__import__ = no_krusgraph
    try:
        exec(cells[0], ns)
        exec(cells[1], ns)
    finally:
        builtins.__import__ = real
    rows = ns["merge"]([ns["parse"](b, n) for n, b in sorted(P.demo_files().items()) if "refused" not in n])
    assert rows == _tables()


def test_the_reference_fields_are_the_seam_for_payref1():
    f = P.reference_fields()
    assert [(x["table"], x["column"], x["business_term"]) for x in f] == [
        ("PEPPOL_INVOICE", "PAYMENT_ID", "BT-83"), ("PEPPOL_INVOICE", "ORDER_REFERENCE", "BT-13"),
        ("PEPPOL_INVOICE_LINE", "ORDER_LINE_REFERENCE", "BT-132")]
    refs = P.references(_tables())
    assert {r["INVOICE_ID"] for r in refs} == {"INV-1001", "INV-2001", "INV-3001", "INV-4001"}   # not the credit note
    assert all(r["PAYMENT_ID"] == P.OCR for r in refs)


def test_the_invoice_is_a_document_header(all_on):
    from fabric_backend import document_links as DL
    s, _ = demo.sqlite(data=P.demo_tables())
    docs = DL.documents(s)
    assert [d["table"] for d in docs.get("peppol", [])] == ["peppol.PEPPOL_INVOICE"]


def test_no_claim_words_in_the_texts():
    texts = [p.read_text(encoding="utf-8") for p in (P.CARDS / "peppol_bis3.json", P.PACKS / P.PACK / f"{P.PACK}.json")]
    texts.append(json.dumps(P.TRAPS) + json.dumps(P.RULES) + P.notebook_draft()["source"].split("# CELL", 2)[0])
    banned = ("certified", "access point", "integrated with", "works with", "partner", "seamless", "official",
              "verified", "proven", "one-click")
    low = " ".join(texts).lower().replace("\"unverified\"", "")
    assert not [b for b in banned if b in low]
