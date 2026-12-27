"""FNX2 (27 December 2026): Fortnox's suppliers, supplier invoices and payments on the Fortnox source card, the Fortnox
supplier as a supplier master, and the payment-reference seam, behind KRUSGRAPH_FORTNOX_PAYMENTS
(fabric_backend/fortnox_payments.py; docs/NORDIC-PACK.md, "Fortnox").

What must hold:
- with the switch on, the card has the four objects with their keys, the three links, the OCR as a payment reference,
  and every new fact unverified; the cards are still sound (ingest_plan.problems);
- with the switch off, the cards, the masters and the demo are byte for byte as before, with CARD_MASTERS,
  CONCEPT_MASTERS and ID_CHECKS on as well;
- with CONCEPT_MASTERS on too, Fortnox is a supplier master next to XL1's and M1 compares the organisation number;
  with ID_CHECKS on as well, the one number with a wrong check digit never pairs and is a finding;
- the seam lists the OCR and invoice numbers and reads the open documents in one statement;
- the demo's payment against the wrong invoice number passes the link check; only its amount (and later the bank
  file's OCR) shows it.

Synthetic rows only; nothing is sent to Fabric or to Fortnox.
"""
from __future__ import annotations

import hashlib
import json

import pytest

from fabric_backend import card_masters as K
from fabric_backend import concept_masters as CM
from fabric_backend import cross_match as X
from fabric_backend import fortnox_payments as F
from fabric_backend import id_checks as I
from fabric_backend import ingest_plan as IP
from fabric_backend import multi_system_demo as demo
from fabric_backend.dialects import DATABRICKS, TSQL, sqlite_sql
from fabric_backend.ingest_plan import CARDS

ORG = "match:fortnox.suppliers.OrganisationNumber>fortnox2.suppliers.OrganisationNumber"
OTHERS = ("KRUSGRAPH_CARD_MASTERS", "KRUSGRAPH_CONCEPT_MASTERS", "KRUSGRAPH_ID_CHECKS")


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv(F.FLAG, "1")


@pytest.fixture
def off(monkeypatch):
    monkeypatch.delenv(F.FLAG, raising=False)


def _demo():
    return demo.sqlite(data=demo.tables(schemas=demo.FORTNOX_PAYMENTS, payments=True))


def _sha(x) -> str:
    return hashlib.sha256(json.dumps(x, sort_keys=True, default=str).encode()).hexdigest()


# ------------------------------------------------------------------------------------------------ the card
def test_on_the_card_has_the_four_resources_with_their_keys(on):
    c = IP.cards()["fortnox"]
    keys = {o["id"]: o["key"] for o in c["objects"]}
    assert keys["suppliers"] == ["SupplierNumber"] and keys["supplierinvoices"] == ["GivenNumber"]
    assert keys["invoicepayments"] == ["Number"] and keys["supplierinvoicepayments"] == ["Number"]
    by = {o["id"]: o for o in c["objects"]}
    assert by["invoices"]["payment_reference"] == ["OCR"] and by["supplierinvoices"]["payment_reference"] == ["OCR"]
    assert by["suppliers"]["covers"] == ["supplier"]
    assert [(x["from"], x["to"]) for x in c["links"]] == [
        ("supplierinvoices", "suppliers"), ("invoicepayments", "invoices"), ("invoices", "customers")]
    assert all(c["facts"][f]["unverified"] is True for f in F.FACTS)
    assert IP.problems() == []


def test_on_the_supplier_payment_link_is_a_question_not_a_link(on):
    c = IP.cards()["fortnox"]
    assert not any(x["from"] == "supplierinvoicepayments" for x in c["links"])
    assert any("supplier invoice payment's InvoiceNumber" in q["ask"] for q in c["questions"])
    ref = next(r for r in F.PAYMENT_REFERENCES if r["table"] == "supplierinvoicepayments" and r["column"] == "InvoiceNumber")
    assert ref["points_to"] is None


def test_on_open_items_land_the_payments_with_their_link(on):
    s = IP.build("open items per customer from Fortnox")["systems"][0]
    assert "invoicepayments" in [o["object"] for o in s["objects"]]
    assert {"from": "invoicepayments", "to": "invoices"}.items() <= next(
        x for x in s["links"] if x["from"] == "invoicepayments").items()


# ------------------------------------------------------------------------------------------------ the switch off
def test_off_the_card_is_the_file(off):
    on_disk = json.loads((CARDS / "fortnox.json").read_text(encoding="utf-8"))
    assert IP.cards()["fortnox"] == on_disk and F.extend({"fortnox": on_disk}) == {"fortnox": on_disk}
    assert F.roles() == ()


def test_off_everything_is_byte_identical_with_the_other_switches_on(monkeypatch):
    for f in OTHERS:
        monkeypatch.setenv(f, "1")
    monkeypatch.setenv(F.FLAG, "0")
    s, ex = demo.sqlite(data=demo.tables(schemas=demo.SUPPLY))
    before = _sha([IP.cards(), IP.problems(), IP.build("open items and revenue per customer from Fortnox"), K.masters(),
                   CM.masters("supplier"), CM.masters("product"), X.count(s, ex), CM.count(s, ex),
                   demo.tables(schemas=demo.FIVE)])
    monkeypatch.delenv(F.FLAG)
    after = _sha([IP.cards(), IP.problems(), IP.build("open items and revenue per customer from Fortnox"), K.masters(),
                  CM.masters("supplier"), CM.masters("product"), X.count(s, ex), CM.count(s, ex),
                  demo.tables(schemas=demo.FIVE)])
    assert before == after
    assert "Fortnox" not in [m["system"] for m in CM.masters("supplier")]


def test_the_demo_is_added_only_when_asked_for():
    plain = demo.tables(schemas=demo.FIVE)
    assert set(plain["fortnox"]) == {"customers"}
    asked = demo.tables(schemas=demo.FORTNOX_PAYMENTS, payments=True)
    assert asked["fortnox"]["customers"] == plain["fortnox"]["customers"]
    assert set(asked["fortnox"]) == {"customers", "suppliers", "invoices", "invoicepayments", "supplierinvoices"}
    assert set(asked["fortnox2"]) == {"suppliers"}


# ------------------------------------------------------------------------------------------------ M1 for the supplier
def test_fortnox_is_a_supplier_master_next_to_xl1s(on, monkeypatch):
    monkeypatch.setenv(CM.FLAG, "1")
    assert [m["system"] for m in CM.masters("supplier")] == ["Infor M3", "SAP", "Business Central", "Fortnox"]
    fx = CM.masters("supplier")[-1]
    assert fx["table"] == "suppliers" and fx["key"] == ("SupplierNumber",) and fx["card"] == "fortnox"
    monkeypatch.delenv(F.FLAG)
    assert [m["system"] for m in CM.masters("supplier")] == ["Infor M3", "SAP", "Business Central"]


def test_m1_on_the_organisation_number_without_the_check(on, monkeypatch):
    monkeypatch.setenv(CM.FLAG, "1")
    monkeypatch.delenv(I.FLAG, raising=False)
    s, ex = _demo()
    res = CM.count(s, ex)["supplier"]
    assert [c["id"] for c in res["candidates"]] == [ORG]
    c = res["candidates"][0]
    k = c["counts"]
    assert c["rule"] == "M1" and c["identifier"] == "organisation number" and c["norm"] == "ID"
    assert (k["a_filled"], k["b_filled"], k["b_found"], k["pairs"], k["offer"]) == (10, 6, 5, 5, "finding")
    assert "a_bad" not in k and k["warnings"] == []          # the wrong digit is only an unmatched supplier


def test_the_wrong_check_digit_is_a_finding_and_never_pairs(on, monkeypatch):
    monkeypatch.setenv(CM.FLAG, "1")
    monkeypatch.setenv(I.FLAG, "1")
    t = demo.tables(schemas=demo.FORTNOX_PAYMENTS, payments=True)
    bad = [r for r in t["fortnox"]["suppliers"][2] if not I.se_orgnr_valid(r[2])]
    assert [r[0] for r in bad] == [F.demo(t["fortnox"]["customers"][2])[1]["bad_orgnr"][1]] == ["5"]
    assert all(I.se_orgnr_valid(r[2]) for r in t["fortnox2"]["suppliers"][2])   # hyphen, none, space: all valid
    s, ex = _demo()
    c = CM.count(s, ex)["supplier"]["candidates"][0]
    k = c["counts"]
    assert c["id"] == ORG and c["norm"] == "ORGNR"
    assert (k["a_bad"], k["b_bad"], k["b_found"], k["share"], k["offer"]) == (1, 0, 5, 0.8333, "finding")
    assert k["warnings"] == ["1 fortnox.suppliers value fails the organisation number's check digit: a finding, never a match"]
    pairs = ex(X.pairs_sql(c, X.sides(s, "supplier")))
    names = {r[0]: r[1] for r in t["fortnox"]["suppliers"][2]} | {r[0]: r[1] for r in t["fortnox2"]["suppliers"][2]}
    assert len(pairs) == 5 and all(names[r["a0"]] == names[r["b0"]] for r in pairs)   # each pair is the same company
    assert "Echo Electronics AB" not in {names[r["a0"]] for r in pairs}


# ------------------------------------------------------------------------------------------------ the OCR seam
def test_the_seam_lists_the_ocr_and_invoice_numbers():
    s, _ = _demo()
    got = {(r["table"], r["column"], r["kind"]) for r in F.payment_references(s)}
    assert got == {("fortnox.invoices", "OCR", "ocr"), ("fortnox.invoices", "DocumentNumber", "document_number"),
                   ("fortnox.invoicepayments", "InvoiceNumber", "paid_document_number"),
                   ("fortnox.supplierinvoices", "OCR", "ocr"),
                   ("fortnox.supplierinvoices", "GivenNumber", "document_number"),
                   ("fortnox.supplierinvoices", "InvoiceNumber", "supplier_invoice_number")}


def test_the_seam_reads_the_open_documents_in_one_statement():
    s, ex = _demo()
    sql = F.reference_sql(s)
    rows = ex(sql)
    assert len(rows) == 6 + 4
    inv = {r["document"]: r for r in rows if r["direction"] == "in"}
    assert inv["1004"]["ocr"] == "10041" and I.luhn_valid(inv["1004"]["ocr"]) and inv["1004"]["total"] == "5000.00"
    out = [r for r in rows if r["direction"] == "out"]
    assert {r["invoice_number"] for r in out} == {"F-26-301", "F-26-302", "F-26-303", "F-26-304"}
    assert "CAST(`OCR` AS STRING)" in F.reference_sql(s, DATABRICKS) and "NVARCHAR(4000)" in sql
    assert sqlite_sql(F.reference_sql(s, TSQL))
    only = demo.sqlite(data={"fortnox2": demo.tables(schemas=demo.FORTNOX_PAYMENTS, payments=True)["fortnox2"]})[0]
    assert F.reference_sql(only) is None and F.payment_references(only) == []


def test_a_payment_against_the_wrong_invoice_passes_the_link_check():
    s, ex = _demo()
    t = demo.tables(schemas=demo.FORTNOX_PAYMENTS, payments=True)
    truth = F.demo(t["fortnox"]["customers"][2])[1]["payment_meant_for"]
    found = ex("SELECT COUNT(*) AS n FROM [fortnox].[invoicepayments] p JOIN [fortnox].[invoices] i "
               "ON CAST(p.[InvoiceNumber] AS TEXT) = i.[DocumentNumber]")[0]["n"]
    assert found == 3                                         # every payment points at an invoice that exists
    booked = {r["Number"]: (r["InvoiceNumber"], r["Amount"]) for r in ex("SELECT * FROM [fortnox].[invoicepayments]")}
    totals = {r["document"]: float(r["total"]) for r in ex(F.reference_sql(s)) if r["direction"] == "in"}
    wrong = [n for n, (inv, amount) in booked.items() if str(inv) != truth[n]]
    assert wrong == ["3"] and booked["3"][0] == 1003
    assert booked["3"][1] != totals["1003"] and booked["3"][1] == totals["1004"]
