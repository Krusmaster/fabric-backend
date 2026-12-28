"""2026-12-27, round PAYREF1: bank payments matched to invoices (fabric_backend/payment_refs.py), behind
KRUSGRAPH_PAYMENT_REFS, off by default.

The known answer of the demo (payment_refs.demo_files: one synthetic camt.054 of Alpha AB's account; demo_invoices:
Alpha AB's invoices 1001-1010 in Fortnox's shape with OCR = the number and its Luhn digit, and one Peppol invoice in EUR
with an RF reference; demo_bookings: Fortnox's invoicepayments):
- 1001 paid as invoiced (D3, matched);
- the payment meant for 1004 (its OCR 10041 and its amount) is booked against 1003: the bank says 1004 (D3, matched),
  the books say 1003, so PR6 names both and 1003 is unpaid by the bank (FNX2's demo case);
- 1005 paid in two parts that add up (paid_in_parts), 1006 paid in part (partly_paid, -2500.00);
- one payment for 1007 and 1008 with both OCRs (several_invoices, PR2);
- a wrong check digit on 1009's OCR: never a match (PR3), and D4 puts the payment up for review by its text;
- the RF reference in euro matches the Peppol invoice;
- a payment with no reference and one whose valid OCR no invoice holds are unmatched (PR4); 1010 is unpaid (PR5).
"""
from __future__ import annotations

import hashlib
import inspect
import json
import os
import re
import sqlite3
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import pytest

from fabric_backend import bank_files, bank_parse, concept_masters, fortnox_payments, id_checks, ingest_plan, peppol
from fabric_backend import payment_refs as P
from fabric_backend.dialects import DATABRICKS, TSQL

ROOT = Path(__file__).resolve().parent.parent
OTHERS = (bank_files.SWITCH, peppol.SWITCH, id_checks.FLAG, concept_masters.FLAG)
KEY = "camt.054:PAYREF-DEMO-1|{}|1"


@pytest.fixture()
def off(monkeypatch):
    monkeypatch.delenv(P.SWITCH, raising=False)


@pytest.fixture(scope="module")
def demo():
    return P.demo()


def _by(rows, **k):
    return [r for r in rows if all(r[c] == v for c, v in k.items())]


# ------------------------------------------------------------------ the references ---------------------------------
def test_ocr_and_rf_check_digits():
    good = P.ocr("1004")
    assert good == "10041" and P.reference_check(good) == ("OCR", "passed")
    assert P.reference_check(P.wrong(good)) == ("OCR", "failed")
    assert P.reference_check(" 1004 1 ") == ("OCR", "passed")                    # spaces removed
    assert P.reference_check("RF18539007547034") == ("RF", "passed")             # ISO 11649's own example
    assert P.reference_check("rf18 5390 0754 7034") == ("RF", "passed")
    assert P.reference_check("RF19539007547034") == ("RF", "failed")
    assert P.reference_check("RF18") == ("RF", "failed") and P.reference_check("RF1853900754703412345678") == ("RF", "failed")
    assert P.rf_valid(P.rf_make("ALPHA2001")) and P.RF_REF.startswith("RF")
    assert P.reference_check("INV-1001") == ("other", "not_checked") and P.reference_check("7") == ("other", "not_checked")
    assert P.reference_check("1" * 26) == ("other", "not_checked")              # longer than an OCR


def test_d4_finds_an_invoice_number_only_as_a_whole_word():
    assert P.in_text("1009", "Faktura 1009") and P.in_text("1009", "faktura nr. 1009, tack")
    assert P.in_text("INV-2001", "Invoice INV-2001") and P.in_text("INV-2001", "inv 2001")
    assert not P.in_text("1009", "Faktura 10091") and not P.in_text("1009", "A1009")
    assert not P.in_text("100", "Faktura 100")                                    # shorter than MIN_NUMBER
    assert not P.in_text(None, "1009") and not P.in_text("1009", None)


# ------------------------------------------------------------------ the demo ---------------------------------------
def test_the_demo_file_is_synthetic_and_parses():
    t = P.demo_tables()
    assert len(t["BANK_ENTRY"]) == len(P.DEMO_PAYMENTS) and all(e["CDT_DBT_IND"] == "CRDT" for e in t["BANK_ENTRY"])
    assert t["BANK_ACCOUNT"][0]["IBAN"] == P.OWN_IBAN and P.OWN_IBAN[4:7] == "999" and id_checks.iban_valid(P.OWN_IBAN)
    assert [r["CHECK_RESULT"] for r in t["BANK_REFERENCE"]].count("failed") == 1      # BANK1's own check agrees
    assert all(id_checks.luhn_valid(i["PAYMENT_REFERENCE"]) for i in P.demo_invoices() if i["INVOICE_SYSTEM"] == "Fortnox")


def test_the_demo_known_answer(demo):
    rows = demo["rows"]
    status = {(r["PAYMENT_KEY"], r["INVOICE_KEY"]): (r["MATCH_RULE"], r["STATUS"]) for r in rows}
    assert status[(KEY.format(1), "1001")] == ("D3", "matched")
    assert status[(KEY.format(2), "1004")] == ("D3", "matched")
    assert status[(KEY.format(3), "1005")] == status[(KEY.format(4), "1005")] == ("D3", "paid_in_parts")
    assert status[(KEY.format(5), "1006")] == ("D3", "partly_paid")
    assert status[(KEY.format(6), "1007")] == status[(KEY.format(6), "1008")] == ("D3", "several_invoices")
    assert status[(KEY.format(7), None)] == (None, "check_digit_fails")
    assert status[(KEY.format(7), "1009")] == ("D4", "review")
    assert status[(KEY.format(8), "0007:5599000105:INV-2001")] == ("D3", "matched")
    assert status[(KEY.format(9), None)] == status[(KEY.format(10), None)] == (None, "unmatched")
    assert sorted(r["INVOICE_KEY"] for r in _by(rows, STATUS="unpaid")) == ["1002", "1003", "1010"]
    assert {r["STATUS"] for r in rows} <= set(P.STATUSES)
    want = {"payments": 10, "references": 10, "passed": 9, "failed": 1, "found_one_invoice": 8, "found_none": 1,
            "ambiguous": 0}
    assert {k: demo["counts"][k] for k in want} == want
    assert {f["rule"] for f in demo["findings"]} == {"PR1", "PR2", "PR3", "PR4", "PR5", "PR6"}


def test_a_payment_against_the_wrong_invoice_is_found_by_the_bank_reference(demo):
    """FNX2's demo case: the booking points at 1003, which exists, so the ledger's own link holds; the OCR shows 1004."""
    rows = demo["rows"]
    assert _by(rows, PAYMENT_KEY=KEY.format(2))[0]["INVOICE_KEY"] == "1004"
    assert _by(rows, INVOICE_KEY="1003")[0]["STATUS"] == "unpaid"
    pr6 = next(f for f in demo["findings"] if f["rule"] == "PR6")
    assert pr6["where"] == ["Fortnox 1003: booked 5000.00, by the bank's reference 0",
                            "Fortnox 1004: booked 0, by the bank's reference 5000.00"]


def _fnx2():
    """FNX2's references, demo invoices, demo payments and known answer, from its own module."""
    t, truth = fortnox_payments.demo([(str(n),) for n in range(1, 7)])
    rows = lambda name: [dict(zip(t["fortnox"][name][0], r)) for r in t["fortnox"][name][2]]
    refs = tuple((r["table"], r["column"]) for r in fortnox_payments.PAYMENT_REFERENCES)
    return refs, rows("invoices"), rows("invoicepayments"), truth["payment_meant_for"]


def test_fnx2s_demo_through_the_fortnox_mapping():
    refs, inv_rows, pay_rows, meant_for = _fnx2()
    for table, col in ((P.FORTNOX_INVOICES["table"], P.FORTNOX_INVOICES["reference"]),
                       (P.FORTNOX_INVOICES["table"], P.FORTNOX_INVOICES["number"]),
                       (P.FORTNOX_BOOKINGS["table"], P.FORTNOX_BOOKINGS["invoice"])):
        assert (table, col) in refs
    invoices = P.fortnox_invoices(inv_rows, currency="SEK")
    assert next(i for i in invoices if i["INVOICE_KEY"] == "1004")["PAYMENT_REFERENCE"] == "10041"
    bookings = P.fortnox_bookings(pay_rows)
    meant = {n: next(i for i in invoices if i["INVOICE_KEY"] == doc) for n, doc in meant_for.items()}
    tables = _camt([(m["AMOUNT"], "SEK", (m["PAYMENT_REFERENCE"],), None) for _, m in sorted(meant.items())])
    result = P.match(tables, invoices)
    assert [r["INVOICE_KEY"] for r in result["rows"] if r["STATUS"] == "matched"] == ["1001", "1002", "1004"]
    pr6 = next(f for f in P.findings(result, invoices, bookings) if f["rule"] == "PR6")
    assert [w.split(":")[0] for w in pr6["where"]] == ["Fortnox 1003", "Fortnox 1004"]


def _camt(payments) -> dict:
    """BANK1's tables of one synthetic camt.054 with the given (amount, currency, references, text) entries."""
    keep = P.DEMO_PAYMENTS
    try:
        P.DEMO_PAYMENTS = tuple((f"case {n}", str(a), c, refs, text) for n, (a, c, refs, text) in enumerate(payments, 1))
        return bank_files.flatten({"x.xml": P._demo_camt054()})["tables"]
    finally:
        P.DEMO_PAYMENTS = keep


def _inv(number, amount, currency="SEK", system="Fortnox", ref=None):
    return {"INVOICE_SYSTEM": system, "INVOICE_KEY": number, "INVOICE_NUMBER": number,
            "PAYMENT_REFERENCE": ref or P.ocr(number), "AMOUNT": Decimal(amount), "CURRENCY": currency}


def test_a_partial_payment_and_an_overpayment():
    tables = _camt([("400.00", "SEK", (P.ocr("2001"),), None), ("900.00", "SEK", (P.ocr("2002"),), None)])
    rows = P.match(tables, [_inv("2001", "1000.00"), _inv("2002", "500.00")])["rows"]
    got = {r["INVOICE_KEY"]: (r["STATUS"], r["AMOUNT_DIFFERENCE"]) for r in rows}
    assert got == {"2001": ("partly_paid", Decimal("-600.00")), "2002": ("amount_differs", Decimal("400.00"))}


def test_one_payment_for_two_invoices_whose_sum_differs():
    tables = _camt([("1400.00", "SEK", (P.ocr("3001"), P.ocr("3002")), None)])
    result = P.match(tables, [_inv("3001", "1000.00"), _inv("3002", "500.00")])
    assert {r["STATUS"] for r in result["rows"]} == {"several_invoices_amount_differs"}
    assert {r["AMOUNT_DIFFERENCE"] for r in result["rows"]} == {Decimal("-100.00")}
    pr = {f["rule"] for f in P.findings(result)}
    assert {"PR1", "PR2"} <= pr


def test_a_wrong_check_digit_is_never_a_match_even_when_an_invoice_holds_it():
    bad = P.wrong(P.ocr("4001"))
    tables = _camt([("100.00", "SEK", (bad,), None)])
    result = P.match(tables, [_inv("4001", "100.00", ref=bad)])          # the invoice holds the same wrong digits
    assert sorted(r["STATUS"] for r in result["rows"]) == ["check_digit_fails", "unpaid"]
    pr3 = next(f for f in P.findings(result, [_inv("4001", "100.00", ref=bad)]) if f["rule"] == "PR3")
    assert pr3["rows"] == 2 and any(w.startswith("invoice 4001") for w in pr3["where"])


def test_currency_must_agree_and_d4_is_never_offered():
    tables = _camt([("100.00", "EUR", (P.ocr("5001"),), None), ("250.00", "SEK", (), "invoice 5002")])
    result = P.match(tables, [_inv("5001", "100.00"), _inv("5002", "250.00")])
    got = {r["INVOICE_KEY"]: (r["MATCH_RULE"], r["STATUS"]) for r in result["rows"]}
    assert got == {"5001": ("D3", "currency_differs"), "5002": ("D4", "review")}
    assert result["offer"]["accept_offered"] is False and "never offered" in result["offer"]["decided_by"]


def test_d3_is_offered_by_the_document_links_bar_and_never_accepted():
    n = 10
    tables = _camt([("10.00", "SEK", (P.ocr(str(6000 + k)),), None) for k in range(n)])
    result = P.match(tables, [_inv(str(6000 + k), "10.00") for k in range(n)])
    assert result["offer"]["accept_offered"] is True and result["offer"]["share"] == 1.0
    assert all(r["STATUS"] == "matched" for r in result["rows"])
    assert "accepted" not in json.dumps(result["rows"], default=str)


def test_bank1s_demo_against_peppols_demo_is_ambiguous_per_seller():
    """PEPPOL1's demo invoices share one PaymentID across four sellers: an OCR is unique per creditor, so D3 links none."""
    invoices = P.peppol_invoices(peppol.demo()["tables"])
    assert len(invoices) == 4 and all(i["PAYMENT_REFERENCE"] == peppol.OCR for i in invoices)   # the credit note left out
    result = P.match(bank_files.flatten(bank_files.demo_files())["tables"], invoices)
    amb = _by(result["rows"], STATUS="ambiguous")
    assert len(amb) == 4 and {r["REFERENCE"] for r in amb} == {peppol.OCR}
    assert not _by(result["rows"], STATUS="matched")
    assert result["counts"]["ambiguous"] == 1
    refs = [r for p in P.payments(bank_files.flatten(bank_files.demo_files())["tables"]) for r in p["references"]]
    assert ("RF18539007547034", "RF", "passed") in {(r["REFERENCE"], r["REFERENCE_FORM"], r["CHECK_RESULT"]) for r in refs}
    assert "PR7" in {f["rule"] for f in P.findings(result)}


def test_outgoing_payments_read_debits_only():
    result = P.match(bank_files.flatten(bank_files.demo_files())["tables"], [], direction="out")
    assert result["counts"]["payments"] == 1 and result["rows"][0]["PAYMENT_AMOUNT"] == Decimal("300.00")


# ------------------------------------------------------------------ SQL equal to Python ----------------------------
def _sqlite(tables, invoices):
    con = sqlite3.connect(":memory:")
    con.create_function("CHARINDEX", 2, lambda n, t: None if n is None or t is None else str(t).find(str(n)) + 1)
    con.execute("ATTACH ':memory:' AS silver")
    val = lambda v: str(v) if isinstance(v, Decimal) else v
    for table, cols in bank_parse.TABLES.items():
        typed = [f"{c} NUMERIC" if c in bank_parse.DECIMAL_COLUMNS else f"{c} INTEGER" if c in bank_parse.INTEGER_COLUMNS
                 else f"{c} TEXT" for c in cols]
        con.execute(f"CREATE TABLE silver.{table.lower()} ({', '.join(typed)})")
        con.executemany(f"INSERT INTO silver.{table.lower()} VALUES ({', '.join('?' * len(cols))})",
                        [[val(r[c]) for c in cols] for r in tables[table]])
    con.execute(f"CREATE TABLE silver.payment_invoice ({', '.join(P.INVOICE_COLUMNS)})")
    con.executemany(f"INSERT INTO silver.payment_invoice VALUES ({', '.join('?' * len(P.INVOICE_COLUMNS))})",
                    [[val(i.get(c)) for c in P.INVOICE_COLUMNS] for i in invoices])
    return con


def _canon(rows):
    def c(col, v):
        if v is None:
            return None
        if col.endswith("AMOUNT") or col == "AMOUNT_DIFFERENCE":
            return str(Decimal(str(v)).quantize(Decimal("0.01")))
        return int(v) if col == "REF_NO" else str(v)
    return sorted((tuple(c(col, r[col]) for col in P.VIEW_COLUMNS) for r in rows), key=lambda t: tuple(str(x) for x in t))


def _run(con, d, direction="in", once=lambda sql: sql):
    sql = once(P.view_sql(d, direction=direction).replace(" AS STRING)", " AS TEXT)"))
    cur = con.execute(sql)
    names = [x[0] for x in cur.description]
    assert names == list(P.VIEW_COLUMNS)
    return [dict(zip(names, r)) for r in cur.fetchall()]


CASES = {
    "demo": lambda: (P.demo_tables(), P.demo_invoices()),
    "bank1_with_peppol": lambda: (bank_files.flatten(bank_files.demo_files())["tables"],
                                  P.peppol_invoices(peppol.demo()["tables"])),
    "uneven": lambda: (_camt([("1400.00", "SEK", (P.ocr("3001"), P.ocr("3002")), None),
                              ("100.00", "EUR", (P.ocr("5001"),), None), ("250.00", "SEK", (), "invoice 5002"),
                              ("900.00", "SEK", (P.ocr("2002"),), None)]),
                       [_inv("3001", "1000.00"), _inv("3002", "500.00"), _inv("5001", "100.00"), _inv("5002", "250.00"),
                        _inv("2002", "500.00")]),
}


@pytest.mark.parametrize("case", list(CASES))
@pytest.mark.parametrize("d", [TSQL, DATABRICKS], ids=["tsql", "spark"])
def test_the_sql_view_gives_what_python_gives(case, d):
    tables, invoices = CASES[case]()
    con = _sqlite(tables, invoices)
    assert _canon(_run(con, d)) == _canon(P.match(tables, invoices)["rows"])


def test_the_sql_view_out_and_the_peppol_invoice_view():
    tables = bank_files.flatten(bank_files.demo_files())["tables"]
    con = _sqlite(tables, [])
    assert _canon(_run(con, TSQL, "out")) == _canon(P.match(tables, [], "out")["rows"])
    pt = peppol.demo()["tables"]
    con.execute(f"CREATE TABLE silver.peppol_invoice ({', '.join(pt['PEPPOL_INVOICE'][0])})")
    con.executemany(f"INSERT INTO silver.peppol_invoice VALUES ({', '.join('?' * len(pt['PEPPOL_INVOICE'][0]))})",
                    [[str(v) if isinstance(v, Decimal) else v for v in r.values()] for r in pt["PEPPOL_INVOICE"]])
    got = [dict(zip(P.INVOICE_COLUMNS, r)) for r in con.execute(P.invoice_sql("peppol"))]
    want = P.peppol_invoices(pt)
    assert sorted(json.dumps(g, default=str) for g in got) == sorted(json.dumps({k: str(v) if isinstance(v, Decimal) else v
                                                                                  for k, v in w.items()}) for w in want)


def _refs():
    """References of every length and form around the rules' edges, each with its right and a wrong check digit."""
    out = ["", "1", "18", "RF", "RF1", "RF18", "RF1A5", "RF185", "rf 18 5390 0754 7034", "RF18539007547034X", "12 34", "12-34", "1234|", "A1234",
           "0000", "00", "RFAB12345", "RF00" + "Z" * 21, "RF00" + "Z" * 22, "\u00b22", "RF\u00c51234567", "1" * 26, "9" * 40, "RF" + "9" * 24]
    for n in range(1, 25):
        body = ("7390512846" * 3)[:n]
        good = P.ocr(body)
        out += [good, P.wrong(good), body + "x"]
    for n in range(1, 22):
        for body in (("A1Z9M5" * 4)[:n], ("9" * n), ("Z" * n)):
            good = P.rf_make(body)
            out += [good, good[:2] + f"{(int(good[2:4]) + 1) % 100:02d}" + good[4:], good + "Q"]
    return out


@pytest.mark.parametrize("d", [TSQL, DATABRICKS], ids=["tsql", "spark"])
def test_repamt1_the_short_check_gives_what_python_gives_at_every_length(d):
    refs = [r for r in _refs() if r]
    tables = _camt([("1.00", "SEK", (r,), None) for r in refs])
    want = {P.normal(r): P.reference_check(r) for r in refs}
    con = _sqlite(tables, [_inv(str(9000 + i), "1.00", ref=r) for i, r in enumerate(sorted(want))])
    from fixtures.multi_system import once              # SQLite computes each step once: over 170 references in one bank file
    rows = _run(con, d, once=once)
    assert _canon(rows) == _canon(P.match(tables, [_inv(str(9000 + i), "1.00", ref=r) for i, r in enumerate(sorted(want))])["rows"])
    got = {r["REFERENCE"]: (r["REFERENCE_FORM"], r["CHECK_RESULT"]) for r in rows if r["REFERENCE"] and r["CHECK_RESULT"]}
    assert got == {k: v for k, v in want.items() if v[1] != "not_checked"} and len(got) > 150


def test_repamt1_the_statement_is_short_and_far_below_the_documented_limits():
    """Microsoft Learn: 65,535 constants and identifiers in one expression, counted after views are expanded (error 8632),
    and 32 nested subqueries. The largest expression is the check digit's. docs/PAYMENT-REFERENCES.md has the sources."""
    for d in (TSQL, DATABRICKS):
        assert len(P.view_sql(d)) < 16_000
        chk = P._check_sql("x.REF", "x.FORM", "x.NUM", "x.Z", d)
        assert len(re.findall(r"'[^']*'|\b\d+\b|\b[a-z]\.\w+", chk)) < 500


def test_the_gold_view_draft_creates_nothing():
    g = P.gold_view_draft(sources=("peppol", "fortnox"), currency="SEK")
    assert g["kind"] == "draft" and g["creates"] == [] and g["runs"] is False
    assert g["views"] == ["gold.payment_invoice", "gold.payment_invoice_match"]
    assert g["sql"]["tsql"][1].startswith("CREATE OR ALTER VIEW [gold].[payment_invoice_match] AS\nWITH ")
    assert g["sql"]["spark"][1].startswith("CREATE OR REPLACE VIEW `gold`.`payment_invoice_match` AS\nWITH ")
    assert "'SEK' AS CURRENCY" in g["sql"]["tsql"][0] and "UNION ALL" in g["sql"]["spark"][0]
    assert "INSTR(" in g["sql"]["spark"][1] and "CHARINDEX(" in g["sql"]["tsql"][1]


# ------------------------------------------------------------------ the switch ------------------------------------
NEED = "unpaid invoices from our camt.054 files and BgMax"


def _plan_bytes() -> bytes:
    return ingest_plan.dumps(ingest_plan.build(NEED, systems=["bank_iso20022", "bgmax", "fortnox"])).encode("utf-8")


@pytest.mark.parametrize("others", [(), OTHERS], ids=["alone", "with_bank_peppol_idchecks_conceptmasters"])
def test_off_the_ingest_plan_is_byte_identical(off, monkeypatch, others):
    for s in others:
        monkeypatch.setenv(s, "1")
    assert not P.on()
    got = hashlib.sha256(_plan_bytes()).hexdigest()
    monkeypatch.setattr(P, "extend_plan", lambda plan, environ=None: plan)        # as if this round were not there
    assert hashlib.sha256(_plan_bytes()).hexdigest() == got
    assert b"payment_references" not in _plan_bytes()


def test_on_the_ingest_plan_carries_the_draft_only_with_a_bank_card(monkeypatch):
    monkeypatch.setenv(P.SWITCH, "1")
    monkeypatch.setenv(bank_files.SWITCH, "1")
    plan = ingest_plan.build(NEED, systems=["bank_iso20022"])
    part = plan["payment_references"]
    assert part["gold_view_draft"]["creates"] == [] and set(part["rules"]) == {"D3", "D4"}
    assert "payment_references" not in ingest_plan.build("our Fortnox invoices", systems=["fortnox"])
    monkeypatch.delenv(bank_files.SWITCH)
    assert "payment_references" not in ingest_plan.build(NEED)


def test_the_switch_reads_only_true_words():
    assert P.on({P.SWITCH: "1"}) and P.on({P.SWITCH: "true"}) and not P.on({P.SWITCH: "0"}) and not P.on({})


def _listing(env: dict) -> str:
    code = ("import asyncio, inspect, json; from fabric_backend import server, mcp_server\n"
            "def dump(m):\n"
            "    out = []\n"
            "    for t in asyncio.run(m.list_tools()):\n"
            "        d = t.model_dump(by_alias=True, exclude_none=True, mode='json')\n"
            "        d['description'] = inspect.cleandoc(d.get('description', ''))\n"
            "        out.append(d)\n"
            "    return out\n"
            "print(json.dumps({'hosted': dump(server.mcp), 'local': dump(mcp_server.mcp)}))")
    full = {k: v for k, v in os.environ.items() if k != P.SWITCH}
    full.update({"KRUSGRAPH_ADVANCED_TOOLS": "1", **env})
    out = subprocess.run([sys.executable, "-c", code], env=full, capture_output=True, text=True, check=True, cwd=ROOT)
    return out.stdout.strip().splitlines()[-1]


def test_the_tools_listing_is_unchanged_by_the_switch():
    off, on = _listing({}), _listing({P.SWITCH: "1"})
    assert hashlib.sha256(off.encode()).hexdigest() == hashlib.sha256(on.encode()).hexdigest()
    ro = [t for t in json.loads(on)["hosted"] if t.get("annotations", {}).get("readOnlyHint")]
    assert len(json.dumps({"tools": ro}, separators=(",", ":"), ensure_ascii=False)) <= 86_250


def test_the_module_imports_nothing_that_calls_out():
    src = inspect.getsource(P)
    for word in ("requests", "urllib", "socket", "http.client", "open("):
        assert word not in src
