"""2026-12-27, round PAYREF1: bank payments matched to invoices by their references (docs/PAYMENT-REFERENCES.md).

Behind the operator switch KRUSGRAPH_PAYMENT_REFS (off by default). Off, nothing here is read: the ingest plan has no
`payment_references` part and every answer is the same as without this module. The functions themselves are pure (no
I/O, no network) and can be called with the switch off, as tests do.

**The rules** (no AI, no fuzzy matching; a fixed normalisation, then equality):

| Rule | What | Then |
|---|---|---|
| D3 structured reference | a payment's structured creditor reference (camt `CdtrRefInf/Ref`, a BgMax reference) whose check digit holds (OCR: Luhn mod 10; RF: ISO 11649 mod 97) equals the invoice's payment reference (Peppol `PaymentID` BT-83, Fortnox `OCR`) | a candidate link, counted against the rows; a person accepts it |
| D4 invoice number in free text | the invoice number appears as a whole word in the payment's free text (`RmtInf/Ustrd`, BgMax information records, `RfrdDocInf/Nb`) and the amount and currency are the invoice's | review only, never accepted by a rule |

D0 and D1 (document_links.py) link two systems' documents by a column; D3 and D4 link a payment to an invoice row by
row. A reference whose check digit fails is a finding and never a match, also when D4 finds the invoice by its text.

**The findings** (PR1-PR9, RULES below): the amount differs where the reference matches (a partial payment or a payment
of the wrong invoice), one payment for several invoices, a reference whose check digit fails, payments matched to no
invoice, invoices no payment reaches, the books and the bank disagreeing (a payment booked against another invoice than
the one the bank's reference names; FNX2's demo case) and one reference on more than one invoice.

**The interface.** Payments are read from BANK1's six tables (bank_parse.TABLES). Invoices are rows of INVOICE_COLUMNS,
from any system: `peppol_invoices()` for PEPPOL1's PEPPOL_INVOICE, `fortnox_invoices()` for Fortnox's `invoices` (the
column names of FNX2's PAYMENT_REFERENCES, PR #690; this module does not import it), or the caller's own rows. Bookings
(a payment booked against an invoice in the ledger) are rows of BOOKING_COLUMNS: `fortnox_bookings()` maps Fortnox's
`invoicepayments`.

    reference_form(ref) / reference_check(ref) -> ("OCR" | "RF" | "other", "passed" | "failed" | "not_checked")
    payments(tables, direction)                -> the bank's payments with their references and texts
    match(tables, invoices, direction)         -> {"rows", "counts", "offer"}: one row per pair or finding (the view)
    findings(result, invoices, bookings)       -> PR1-PR9 on the rows
    view_sql(d, ...) / gold_view_draft(...)    -> the same rows as SQL (T-SQL and Spark SQL); a draft, nothing created
    demo()                                     -> synthetic files and invoices with planted cases, matched and checked

Nothing here creates, posts or settles anything. A match says the references agree, not that an invoice is paid in the
ledger: that is the bookkeeping system's decision.
"""
from __future__ import annotations

import os
from decimal import Decimal

from . import id_checks

SWITCH = "KRUSGRAPH_PAYMENT_REFS"
_ON = {"1", "true", "yes", "on"}
VERSION = "PAYREF1-3 (27 December 2026)"     # -2, E2E1: read once, credit notes; -3, REPAMT1: a shorter view

D3, D4 = "D3", "D4"
RULE_NAMES = {D3: "structured reference", D4: "invoice number in free text (review only)"}
RULES = {
    "PR1": "the reference matches but the amount or currency differs (a partial payment, or a payment of the wrong invoice)",
    "PR2": "one payment for several invoices",
    "PR3": "a reference whose check digit fails: never a match",
    "PR4": "a payment matched to no invoice",
    "PR5": "an invoice no payment reaches",
    "PR6": "the books and the bank disagree: a payment booked against another invoice than the bank's reference names",
    "PR7": "one reference on more than one invoice: ambiguous, never linked",
    "PR8": "a credit note: no payment is expected for it, and it can explain an invoice that is paid short",
    "PR9": "a payment that may be in both a BgMax and a camt file, so it may be counted twice",
}
STATUSES = ("matched", "paid_in_parts", "partly_paid", "amount_differs", "several_invoices",
            "several_invoices_amount_differs", "currency_differs", "amount_unknown", "ambiguous", "check_digit_fails",
            "review", "unmatched", "unpaid", "credit_note")
PR1_STATUSES = ("paid_in_parts", "partly_paid", "amount_differs", "several_invoices_amount_differs",
                "currency_differs")

OCR_LENGTHS = tuple(range(2, 26))     # a Swedish OCR reference: 2 to 25 digits, the last a Luhn check digit
RF_MAX = 25                           # ISO 11649: RF, two check digits, up to 21 letters and digits
MIN_NUMBER = 4                        # D4: an invoice number shorter than this is never looked for in a text
SEPARATORS = (",", ";", ":", ".", "/", "#", "-", "(", ")", "\n", "\t", "\r")   # D4: read as a space in text and number
MESSAGES = {"in": ("camt.053", "camt.054", "bgmax"), "out": ("camt.053", "camt.054")}

INVOICE_COLUMNS = ("INVOICE_SYSTEM", "INVOICE_KEY", "INVOICE_NUMBER", "PAYMENT_REFERENCE", "AMOUNT", "CURRENCY")
BOOKING_COLUMNS = ("INVOICE_SYSTEM", "INVOICE_KEY", "AMOUNT")
VIEW_COLUMNS = ("PAYMENT_KEY", "REF_NO", "REFERENCE", "REFERENCE_FORM", "CHECK_RESULT", "INVOICE_SYSTEM", "INVOICE_KEY",
                "MATCH_RULE", "PAYMENT_AMOUNT", "INVOICE_AMOUNT", "CURRENCY", "AMOUNT_DIFFERENCE", "STATUS")
VIEW = "payment_invoice_match"
INVOICE_VIEW = "payment_invoice"

# Fortnox's names, as FNX2 (PR #690, fortnox_payments.PAYMENT_REFERENCES and DOCUMENTS) lists them; read there as
# unverified (a third-party copy of Fortnox's OpenAPI document). The tests check them against that module.
FORTNOX_INVOICES = {"table": "invoices", "key": "DocumentNumber", "number": "DocumentNumber", "reference": "OCR",
                    "amount": "Total", "currency": "Currency"}
FORTNOX_SUPPLIER_INVOICES = {"table": "supplierinvoices", "key": "GivenNumber", "number": "InvoiceNumber", "reference": "OCR",
                             "amount": "Total", "currency": "Currency"}          # E2E1: for direction="out"
FORTNOX_BOOKINGS = {"table": "invoicepayments", "invoice": "InvoiceNumber", "amount": "Amount"}


def on(environ=None) -> bool:
    """KRUSGRAPH_PAYMENT_REFS: payments matched to invoices (D3, D4) in the ingest plan. Read at each call."""
    return (environ if environ is not None else os.environ).get(SWITCH, "").strip().lower() in _ON


# ------------------------------------------------------------------ the references ----------------------------------
def normal(ref) -> str | None:
    """A reference as compared: trimmed, upper case, spaces removed. None stays None."""
    if ref is None:
        return None
    return str(ref).strip().upper().replace(" ", "")


def reference_form(ref) -> str:
    """"RF" (starts with RF), "OCR" (2 to 25 digits) or "other", of the normal form."""
    v = normal(ref) or ""
    if v[:2] == "RF":
        return "RF"
    if len(v) in OCR_LENGTHS and all(ch in id_checks.DIGITS for ch in v):
        return "OCR"
    return "other"


def rf_valid(ref) -> bool:
    """ISO 11649: RF, two digits, then 1 to 21 letters and digits; the first four moved to the end, mod 97 is 1."""
    v = normal(ref) or ""
    return (5 <= len(v) <= RF_MAX and v[:2] == "RF" and all(ch in id_checks.DIGITS for ch in v[2:4])
            and all(ch in id_checks.ALNUM for ch in v) and id_checks.mod97(v[4:] + v[:4]) == 1)


def rf_make(body: str) -> str:
    """The RF reference of `body` (letters and digits): RF, the two check digits, the body. For the demo and tests."""
    b = normal(body)
    return f"RF{98 - id_checks.mod97(b + 'RF00'):02d}{b}"


def reference_check(ref) -> tuple[str, str]:
    """(form, result): an OCR by id_checks.luhn_valid (round IDCHK1), an RF by rf_valid; any other form not_checked."""
    form = reference_form(ref)
    if form == "OCR":
        return form, "passed" if id_checks.luhn_valid(normal(ref)) else "failed"
    if form == "RF":
        return form, "passed" if rf_valid(ref) else "failed"
    return form, "not_checked"


def text_normal(text) -> str:
    """D4: upper case, each separator a space."""
    v = str(text or "").upper()
    for ch in SEPARATORS:
        v = v.replace(ch, " ")
    return v


def number_token(number) -> str:
    """D4: an invoice number as looked for in a text (text_normal, outer spaces removed)."""
    return text_normal(number).strip(" ")


def in_text(number, text) -> bool:
    """D4: the invoice number is a whole word (or words) of the text, after text_normal on both."""
    tok = number_token(number)
    return len(tok) >= MIN_NUMBER and f" {tok} " in f" {text_normal(text)} "


# ------------------------------------------------------------------ the inputs --------------------------------------
def _dec(v) -> Decimal | None:
    if v is None or v == "":
        return None
    return v if isinstance(v, Decimal) else Decimal(str(v))


def read_twice(tables: dict[str, list[dict]], direction: str = "in") -> set[tuple]:
    """E2E1: the camt.053 entries that a camt.054 file read beside it already gives: the same account, the bank's own
    reference (AcctSvcrRef), booking date, currency and signed amount, on exactly one statement entry, and a
    notification entry with at least as many transaction details. A bank sends one booking in both files; counted from
    both, every such invoice would look paid twice. Without the bank's reference or a booking date nothing is left out."""
    if not {"camt.053", "camt.054"} <= set(MESSAGES[direction]):
        return set()
    stmt = {s["STATEMENT_ID"]: s["MESSAGE_TYPE"] for s in tables.get("BANK_STATEMENT", [])}
    n_tx: dict[tuple, int] = {}
    for t in tables.get("BANK_TRANSACTION", []):
        n_tx[(t["STATEMENT_ID"], t["ENTRY_NO"])] = n_tx.get((t["STATEMENT_ID"], t["ENTRY_NO"]), 0) + 1
    groups: dict[tuple, dict[str, list[tuple]]] = {}
    for e in tables.get("BANK_ENTRY", []):
        kind, signed = stmt.get(e["STATEMENT_ID"]), _dec(e.get("SIGNED_AMOUNT"))
        key = (e["STATEMENT_ID"], e["ENTRY_NO"])
        if kind not in ("camt.053", "camt.054") or key not in n_tx or signed is None \
                or not (e.get("ACCT_SVCR_REF") and e.get("BOOKING_DATE") and e.get("ACCOUNT_ID")):
            continue
        k = (e["ACCOUNT_ID"], e["ACCT_SVCR_REF"], e["BOOKING_DATE"], signed, e.get("CURRENCY") or "")
        groups.setdefault(k, {}).setdefault(kind, []).append(key)
    return {g["camt.053"][0] for g in groups.values() if len(g.get("camt.053", [])) == 1 and g.get("camt.054")
            and max(n_tx[x] for x in g["camt.054"]) >= n_tx[g["camt.053"][0]]}


def _bgmax_and_camt(tables: dict[str, list[dict]]) -> tuple[list[dict], list[dict]]:
    """DRAFTSUM1: the incoming entries of the BgMax files, and those of the camt files, each with what can be compared:
    the reference the bank or Bankgirot gave it, booking day, currency, signed amount, number of details and the
    payment references as they are matched (normal())."""
    stmt = {s["STATEMENT_ID"]: s["MESSAGE_TYPE"] for s in tables.get("BANK_STATEMENT", [])}
    tx: dict[tuple, list[dict]] = {}
    for t in tables.get("BANK_TRANSACTION", []):
        tx.setdefault((t["STATEMENT_ID"], t["ENTRY_NO"]), []).append(t)
    refs: dict[tuple, set[str]] = {}
    for r in tables.get("BANK_REFERENCE", []):
        if r.get("REFERENCE_KIND") != "document_number" and normal(r["REFERENCE"]):
            refs.setdefault((r["STATEMENT_ID"], r["ENTRY_NO"]), set()).add(normal(r["REFERENCE"]))
    bg, camt = [], []
    for e in tables.get("BANK_ENTRY", []):
        kind, signed, key = stmt.get(e["STATEMENT_ID"]), _dec(e.get("SIGNED_AMOUNT")), (e["STATEMENT_ID"], e["ENTRY_NO"])
        if kind not in ("bgmax", "camt.053", "camt.054") or signed is None or signed <= 0 or key not in tx or not e.get("BOOKING_DATE"):
            continue
        own = tx[key][0].get("TX_ACCT_SVCR_REF") if len(tx[key]) == 1 else None
        (bg if kind == "bgmax" else camt).append({
            "key": key, "svc": own or e.get("ACCT_SVCR_REF"), "details": len(tx[key]), "references": refs.get(key, set()),
            "same": (str(e["BOOKING_DATE"])[:10], e.get("CURRENCY") or "", signed)})
    return bg, camt


def in_bgmax(tables: dict[str, list[dict]], direction: str = "in") -> set[tuple]:
    """DRAFTSUM1: the camt.053 and camt.054 entries that a BgMax file read beside them already gives: one transaction
    detail whose reference from the account servicer (AcctSvcrRef, the detail's or the entry's) is the serial number of
    exactly one BgMax payment (record 20, positions 58-69) of the same booking day, currency and amount. BgMax is kept,
    because it carries every reference of the payment. The amount alone never decides."""
    if not {"bgmax", "camt.054"} <= set(MESSAGES[direction]):
        return set()
    bg, camt = _bgmax_and_camt(tables)
    n: dict[tuple, int] = {}
    for b in bg:
        n[(b["svc"], *b["same"])] = n.get((b["svc"], *b["same"]), 0) + 1
    return {c["key"] for c in camt if c["svc"] and c["details"] == 1 and n.get((c["svc"], *c["same"])) == 1}


def maybe_in_bgmax(tables: dict[str, list[dict]], direction: str = "in") -> list[dict]:
    """DRAFTSUM1: the camt entries that may be a BgMax payment again, where no reference decides it: the same booking day,
    currency and amount as one BgMax payment, and a payment reference in common or none on one of the two; or the sum of
    a BgMax deposit of several payments. All are still counted; a person looks at them (PR9)."""
    if not {"bgmax", "camt.054"} <= set(MESSAGES[direction]):
        return []
    decided = in_bgmax(tables, direction) | read_twice(tables, direction)
    bg, camt = _bgmax_and_camt(tables)
    deposits: dict[str, list[dict]] = {}
    for b in bg:
        deposits.setdefault(b["key"][0], []).append(b)
    sums = {(*d[0]["same"][:2], sum(b["same"][2] for b in d)): s for s, d in sorted(deposits.items(), reverse=True) if len(d) > 1}
    out = []
    for c in camt:
        if c["key"] in decided:
            continue
        row = {"CAMT": f"{c['key'][0]}|{c['key'][1]}", "BOOKED": c["same"][0], "CURRENCY": c["same"][1], "AMOUNT": c["same"][2]}
        fit = [b for b in bg if b["same"] == c["same"] and (not b["references"] or not c["references"] or b["references"] & c["references"])]
        out += [{**row, "BGMAX": f"{b['key'][0]}|{b['key'][1]}",
                 "WHY": "same reference" if b["references"] & c["references"] else "no reference to compare"} for b in fit]
        if not fit and c["same"] in sums:
            out.append({**row, "BGMAX": sums[c["same"]], "WHY": "sum of the deposit"})
    return sorted(out, key=lambda r: (r["CAMT"], r["BGMAX"]))


def payments(tables: dict[str, list[dict]], direction: str = "in") -> list[dict]:
    """The bank's payments of one direction, one per transaction detail: incoming ("in": a positive signed amount in a
    camt.053, camt.054 or BgMax file) or outgoing ("out": a negative one in a camt.053 or camt.054; a pain.001 order is
    not a payment). The amount is the transaction's, or the entry's when the entry has one transaction detail."""
    kinds = MESSAGES[direction]
    twice = read_twice(tables, direction) | in_bgmax(tables, direction)
    stmt = {s["STATEMENT_ID"]: s["MESSAGE_TYPE"] for s in tables.get("BANK_STATEMENT", [])}
    entries = {(e["STATEMENT_ID"], e["ENTRY_NO"]): e for e in tables.get("BANK_ENTRY", [])}
    n_tx: dict[tuple, int] = {}
    for t in tables.get("BANK_TRANSACTION", []):
        n_tx[(t["STATEMENT_ID"], t["ENTRY_NO"])] = n_tx.get((t["STATEMENT_ID"], t["ENTRY_NO"]), 0) + 1
    refs: dict[tuple, list[dict]] = {}
    for r in tables.get("BANK_REFERENCE", []):
        refs.setdefault((r["STATEMENT_ID"], r["ENTRY_NO"], r["TX_NO"]), []).append(r)
    out = []
    for t in tables.get("BANK_TRANSACTION", []):
        e = entries.get((t["STATEMENT_ID"], t["ENTRY_NO"]))
        kind = stmt.get(t["STATEMENT_ID"])
        signed = _dec(e.get("SIGNED_AMOUNT")) if e else None
        if (t["STATEMENT_ID"], t["ENTRY_NO"]) in twice:
            continue
        if e is None or kind not in kinds or signed is None or (signed <= 0 if direction == "in" else signed >= 0):
            continue
        amount = _dec(t.get("AMOUNT"))
        if amount is None and n_tx[(t["STATEMENT_ID"], t["ENTRY_NO"])] == 1:
            amount = _dec(e.get("AMOUNT"))
        texts = []
        text = t.get("REMITTANCE_TEXT") or (e.get("ADDITIONAL_INFO") if kind == "bgmax" else None)
        if text is not None:
            texts.append(text)
        own = sorted(refs.get((t["STATEMENT_ID"], t["ENTRY_NO"], t["TX_NO"]), []), key=lambda r: r["REF_NO"])
        texts += [r["REFERENCE"] for r in own if r.get("REFERENCE_KIND") == "document_number" and r["REFERENCE"] is not None]
        structured = []
        for r in own:
            if r.get("REFERENCE_KIND") == "document_number":
                continue
            form, check = reference_check(r["REFERENCE"])
            structured.append({"REF_NO": r["REF_NO"], "REFERENCE": normal(r["REFERENCE"]), "REFERENCE_FORM": form,
                               "CHECK_RESULT": check})
        out.append({"PAYMENT_KEY": f"{t['STATEMENT_ID']}|{t['ENTRY_NO']}|{t['TX_NO']}", "AMOUNT": amount,
                    "CURRENCY": t.get("CURRENCY") or e.get("CURRENCY"), "references": structured, "texts": texts})
    return out


def _invoice(i: dict) -> dict:
    ref = normal(i.get("PAYMENT_REFERENCE"))
    form, check = reference_check(ref) if ref else ("other", "not_checked")
    return {**{c: i.get(c) for c in INVOICE_COLUMNS}, "AMOUNT": _dec(i.get("AMOUNT")), "REF": ref,
            "REFERENCE_FORM": form, "CHECK_RESULT": check}


def peppol_invoices(tables: dict[str, list[dict]]) -> list[dict]:
    """PEPPOL1's invoices as INVOICE_COLUMNS: the key is the seller's endpoint and the invoice number, the payment
    reference PaymentID (BT-83), the amount PayableAmount (BT-115). Credit notes are left out (nothing is paid by one)."""
    return [{"INVOICE_SYSTEM": "Peppol",
             "INVOICE_KEY": f"{d['SELLER_ENDPOINT_SCHEME']}:{d['SELLER_ENDPOINT_ID']}:{d['INVOICE_ID']}",
             "INVOICE_NUMBER": d["INVOICE_ID"], "PAYMENT_REFERENCE": d["PAYMENT_ID"], "AMOUNT": d["PAYABLE_AMOUNT"],
             "CURRENCY": d["CURRENCY"]}
            for d in tables.get("PEPPOL_INVOICE", []) if d.get("DOCUMENT_KIND") == "invoice"]


def peppol_credit_notes(tables: dict[str, list[dict]]) -> list[dict]:
    """E2E1: PEPPOL1's credit notes for PR8, the amount negative (SIGN), CREDITS the invoice BT-25 names, or None."""
    return [{"INVOICE_SYSTEM": "Peppol",
             "INVOICE_KEY": f"{d['SELLER_ENDPOINT_SCHEME']}:{d['SELLER_ENDPOINT_ID']}:{d['INVOICE_ID']}",
             "AMOUNT": -abs(_dec(d["PAYABLE_AMOUNT"]) or Decimal(0)), "CURRENCY": d["CURRENCY"],
             "CREDITS": (f"{d['SELLER_ENDPOINT_SCHEME']}:{d['SELLER_ENDPOINT_ID']}:{d['PRECEDING_INVOICE_ID']}"
                         if d.get("PRECEDING_INVOICE_ID") else None)}
            for d in tables.get("PEPPOL_INVOICE", []) if d.get("DOCUMENT_KIND") == "credit_note"]


def fortnox_supplier_invoices(rows: list[dict], currency: str | None = None) -> list[dict]:
    """E2E1: Fortnox's supplier invoices (`supplierinvoices`) as INVOICE_COLUMNS, for match(..., direction="out"). The key is
    GivenNumber (Fortnox's own), the number InvoiceNumber (the supplier's). Two suppliers can use one OCR: PR7 then."""
    return fortnox_invoices(rows, currency, FORTNOX_SUPPLIER_INVOICES)


def fortnox_invoices(rows: list[dict], currency: str | None = None, columns: dict = FORTNOX_INVOICES) -> list[dict]:
    """Fortnox's customer invoices (`invoices`, FORTNOX_INVOICES' columns) as INVOICE_COLUMNS. `currency` is used when
    a row has no Currency (the person states the company's currency; it is never guessed)."""
    c = columns
    return [{"INVOICE_SYSTEM": "Fortnox", "INVOICE_KEY": str(r[c["key"]]), "INVOICE_NUMBER": str(r[c["number"]]),
             "PAYMENT_REFERENCE": r.get(c["reference"]), "AMOUNT": r.get(c["amount"]),
             "CURRENCY": r.get(c["currency"]) or currency} for r in rows]


def fortnox_bookings(rows: list[dict]) -> list[dict]:
    """Fortnox's payments of customer invoices (`invoicepayments`) as BOOKING_COLUMNS: the invoice the payment was
    booked against (InvoiceNumber, compared as text with the invoice's DocumentNumber) and the amount."""
    c = FORTNOX_BOOKINGS
    return [{"INVOICE_SYSTEM": "Fortnox", "INVOICE_KEY": str(r[c["invoice"]]), "AMOUNT": r.get(c["amount"])}
            for r in rows if r.get(c["invoice"]) is not None]


# ------------------------------------------------------------------ the match ---------------------------------------
def _row(**v) -> dict:
    return {c: v.get(c) for c in VIEW_COLUMNS}


def match(tables: dict[str, list[dict]], invoices: list[dict], direction: str = "in") -> dict:
    """D3 and D4 over the bank tables and the invoices: the rows of the gold view (view_sql gives the same rows), the
    counts and whether Accept would be offered for D3. Nothing is accepted here."""
    pays = payments(tables, direction)
    inv = [_invoice(i) for i in invoices]
    by_ref: dict[str, list[dict]] = {}
    for i in inv:
        if i["REF"]:
            by_ref.setdefault(i["REF"], []).append(i)
    key = lambda i: (i["INVOICE_SYSTEM"], i["INVOICE_KEY"])
    rows: list[dict] = []
    d3: list[tuple[dict, dict, dict]] = []
    hit_payments, hit_invoices = set(), set()
    counts = {"payments": len(pays), "with_structured_reference": 0, "references": 0, "passed": 0, "failed": 0,
              "not_checked": 0, "found_one_invoice": 0, "ambiguous": 0, "found_none": 0}
    for p in pays:
        counts["with_structured_reference"] += bool(p["references"])
        for r in p["references"]:
            counts["references"] += 1
            counts[r["CHECK_RESULT"]] += 1
            base = dict(PAYMENT_KEY=p["PAYMENT_KEY"], REF_NO=r["REF_NO"], REFERENCE=r["REFERENCE"],
                        REFERENCE_FORM=r["REFERENCE_FORM"], CHECK_RESULT=r["CHECK_RESULT"], PAYMENT_AMOUNT=p["AMOUNT"])
            if r["CHECK_RESULT"] == "failed":
                rows.append(_row(**base, CURRENCY=p["CURRENCY"], STATUS="check_digit_fails"))
                continue
            if r["CHECK_RESULT"] != "passed":
                continue
            found = by_ref.get(r["REFERENCE"], [])
            if len(found) == 1:
                counts["found_one_invoice"] += 1
                d3.append((p, r, found[0]))
            elif len(found) > 1:
                counts["ambiguous"] += 1
                for i in found:
                    hit_invoices.add(key(i))
                    rows.append(_row(**base, INVOICE_SYSTEM=i["INVOICE_SYSTEM"], INVOICE_KEY=i["INVOICE_KEY"], MATCH_RULE=D3,
                                     INVOICE_AMOUNT=i["AMOUNT"], CURRENCY=p["CURRENCY"] or i["CURRENCY"],
                                     STATUS="ambiguous"))
                hit_payments.add(p["PAYMENT_KEY"])
            else:
                counts["found_none"] += 1
    # the sums: per payment over its invoices, per invoice over the payments that reach it alone, in its currency
    per_pay: dict[str, list[dict]] = {}
    for p, _, i in d3:
        per_pay.setdefault(p["PAYMENT_KEY"], []).append(i)
    per_inv: dict[tuple, list[dict]] = {}
    for p, _, i in d3:
        if len(per_pay[p["PAYMENT_KEY"]]) == 1 and p["AMOUNT"] is not None and (p["CURRENCY"] or "") == (i["CURRENCY"] or ""):
            per_inv.setdefault(key(i), []).append(p)
    for p, r, i in d3:
        hit_payments.add(p["PAYMENT_KEY"])
        hit_invoices.add(key(i))
        mine = per_pay[p["PAYMENT_KEY"]]
        diff = None
        if p["AMOUNT"] is None:
            status = "amount_unknown"
        elif (p["CURRENCY"] or "") != (i["CURRENCY"] or ""):
            status = "currency_differs"
        elif len(mine) > 1:
            total = sum((x["AMOUNT"] for x in mine if x["AMOUNT"] is not None), Decimal(0))
            diff = p["AMOUNT"] - total
            status = "several_invoices" if diff == 0 else "several_invoices_amount_differs"
        else:
            paid = per_inv[key(i)]
            total = sum((x["AMOUNT"] for x in paid), Decimal(0))
            diff = None if i["AMOUNT"] is None else total - i["AMOUNT"]
            if diff is None:
                status = "amount_unknown"
            elif diff == 0:
                status = "matched" if len({x["PAYMENT_KEY"] for x in paid}) == 1 else "paid_in_parts"
            else:
                status = "partly_paid" if diff < 0 else "amount_differs"
        rows.append(_row(PAYMENT_KEY=p["PAYMENT_KEY"], REF_NO=r["REF_NO"], REFERENCE=r["REFERENCE"],
                         REFERENCE_FORM=r["REFERENCE_FORM"], CHECK_RESULT=r["CHECK_RESULT"],
                         INVOICE_SYSTEM=i["INVOICE_SYSTEM"], INVOICE_KEY=i["INVOICE_KEY"], MATCH_RULE=D3,
                         PAYMENT_AMOUNT=p["AMOUNT"], INVOICE_AMOUNT=i["AMOUNT"], CURRENCY=p["CURRENCY"] or i["CURRENCY"],
                         AMOUNT_DIFFERENCE=diff, STATUS=status))
    d3_payments = {p["PAYMENT_KEY"] for p, _, _ in d3}
    failed = {r["PAYMENT_KEY"] for r in rows if r["STATUS"] == "check_digit_fails"}
    d4_payments = set()
    for p in pays:
        if p["PAYMENT_KEY"] in d3_payments or p["AMOUNT"] is None:
            continue
        seen = set()
        for i in inv:
            if key(i) in seen or i["AMOUNT"] is None or i["AMOUNT"] != p["AMOUNT"] or (p["CURRENCY"] or "") != (i["CURRENCY"] or "") \
                    or p["CURRENCY"] is None or not any(in_text(i["INVOICE_NUMBER"], t) for t in p["texts"]):
                continue
            seen.add(key(i))
            d4_payments.add(p["PAYMENT_KEY"])
            hit_invoices.add(key(i))
            rows.append(_row(PAYMENT_KEY=p["PAYMENT_KEY"], INVOICE_SYSTEM=i["INVOICE_SYSTEM"], INVOICE_KEY=i["INVOICE_KEY"],
                             MATCH_RULE=D4, PAYMENT_AMOUNT=p["AMOUNT"], INVOICE_AMOUNT=i["AMOUNT"], CURRENCY=p["CURRENCY"],
                             AMOUNT_DIFFERENCE=p["AMOUNT"] - i["AMOUNT"], STATUS="review"))
    for p in pays:
        if p["PAYMENT_KEY"] not in hit_payments | failed | d4_payments:
            rows.append(_row(PAYMENT_KEY=p["PAYMENT_KEY"], PAYMENT_AMOUNT=p["AMOUNT"], CURRENCY=p["CURRENCY"],
                             STATUS="unmatched"))
    for i in inv:
        if key(i) not in hit_invoices:
            rows.append(_row(INVOICE_SYSTEM=i["INVOICE_SYSTEM"], INVOICE_KEY=i["INVOICE_KEY"], INVOICE_AMOUNT=i["AMOUNT"],
                             CURRENCY=i["CURRENCY"],
                             STATUS="credit_note" if i["AMOUNT"] is not None and i["AMOUNT"] < 0 else "unpaid"))
    twice = read_twice(tables, direction) | in_bgmax(tables, direction)
    maybe = maybe_in_bgmax(tables, direction)
    if twice:                                                        # E2E1: said only where it happened
        counts["read_twice"] = len(twice)
    if maybe:                                                        # DRAFTSUM1: counted twice, perhaps; nothing is left out
        counts["maybe_read_twice"] = len({m["CAMT"] for m in maybe})
    counts["invoices"] = len(inv)
    counts["invoices_with_reference"] = sum(1 for i in inv if i["REF"])
    counts["distinct_found"] = len({r["REFERENCE"] for _, r, _ in d3})
    return {"payment_refs_version": VERSION, "direction": direction, "rows": sort_rows(rows), "counts": counts,
            "offer": offer(counts), **({"maybe_read_twice": maybe} if maybe else {}), "unmatched_payments": sorted(p["PAYMENT_KEY"] for p in pays
                                                                  if p["PAYMENT_KEY"] not in d3_payments | d4_payments)}


def offer(counts: dict) -> dict:
    """Whether Accept would be offered for D3 as a whole, by document_links' bar (HOLDS of the checked references find
    exactly one invoice, and MIN_DISTINCT distinct references are found). Never accepted by the rule itself."""
    from .document_links import HOLDS, MIN_DISTINCT
    share = counts["found_one_invoice"] / counts["passed"] if counts["passed"] else 0.0
    ok = share >= HOLDS and counts["distinct_found"] >= MIN_DISTINCT
    why = (f"{counts['found_one_invoice']} of {counts['passed']} references whose check digit holds find exactly one "
           f"invoice ({share:.0%}); {counts['distinct_found']} distinct references found. The bar: {HOLDS:.0%} and "
           f"{MIN_DISTINCT} distinct (document_links' D0/D1 bar).")
    return {"rule": D3, "accept_offered": ok, "share": round(share, 4), "why": why,
            "decided_by": "a person, in Decide; D4 is never offered"}


def sort_rows(rows: list[dict]) -> list[dict]:
    """The view's rows in a fixed order (payment, reference number, invoice, rule, status)."""
    k = lambda r: tuple("" if r[c] is None else str(r[c]) for c in ("PAYMENT_KEY", "REF_NO", "INVOICE_SYSTEM",
                                                                       "INVOICE_KEY", "MATCH_RULE", "STATUS"))
    return sorted(rows, key=k)


# ------------------------------------------------------------------ the findings ------------------------------------
def credit_notes(result: dict, extra: list[dict] | None = None) -> dict | None:
    """E2E1, PR8: the credit notes (an invoice row with a negative amount no payment reaches, and `extra`, for a source
    whose mapping leaves them out: peppol_credit_notes), and the partly paid invoices short by exactly one of them."""
    notes = [{"INVOICE_SYSTEM": r["INVOICE_SYSTEM"], "INVOICE_KEY": r["INVOICE_KEY"], "AMOUNT": r["INVOICE_AMOUNT"],
              "CURRENCY": r["CURRENCY"], "CREDITS": None} for r in result["rows"] if r["STATUS"] == "credit_note"]
    notes += [{**n, "AMOUNT": _dec(n["AMOUNT"])} for n in extra or []]
    if not notes:
        return None
    where = [f"{n['INVOICE_SYSTEM']} {n['INVOICE_KEY']} ({n['AMOUNT']} {n['CURRENCY']})" for n in notes]
    explains = []
    for r in result["rows"]:
        if r["STATUS"] != "partly_paid":
            continue
        fit = [n for n in notes if n["INVOICE_SYSTEM"] == r["INVOICE_SYSTEM"] and n["AMOUNT"] == r["AMOUNT_DIFFERENCE"]
               and n["CURRENCY"] == r["CURRENCY"] and n["CREDITS"] in (None, r["INVOICE_KEY"])]
        if len(fit) == 1:
            how = "names it" if fit[0]["CREDITS"] else "has the same amount; ask whether it is for this invoice"
            explains.append(f"{r['INVOICE_KEY']} is paid {-r['AMOUNT_DIFFERENCE']} short, and credit note {fit[0]['INVOICE_KEY']} {how}")
    return {"rule": "PR8", "what": RULES["PR8"], "rows": len(notes), "where": where, "explains": explains,
            "then": "A credit note is not an unpaid invoice: no payment is expected for it. An invoice paid short by exactly a "
                    "credit note's amount is listed under `explains`; the amounts are compared, nothing is settled here."}


def _moved(differ: list[tuple]) -> list[str]:
    """PR6 in words, where exactly one invoice has too much booked and exactly one too little by the same amount."""
    over = [(s, k, a - b) for (s, k), a, b in differ if a > b]
    under = [(s, k, b - a) for (s, k), a, b in differ if b > a]
    out = []
    for s, k, d in over:
        same, back = [u for u in under if u[0] == s and u[2] == d], [o for o in over if o[0] == s and o[2] == d]
        if len(same) == 1 and len(back) == 1:
            out.append(f"{d} is booked on invoice {k}; the bank's reference says it was paid for invoice {same[0][1]}")
    return out


def findings(result: dict, invoices: list[dict] | None = None, bookings: list[dict] | None = None,
             credits: list[dict] | None = None) -> list[dict]:
    """PR1-PR9 on match()'s rows; PR3 also over the invoices' own references, PR6 over the bookings, PR8 also over
    `credits` (peppol_credit_notes)."""
    rows = result["rows"]
    out: list[dict] = []

    def where(rs):
        return [f"{r['PAYMENT_KEY'] or '-'} -> {r['INVOICE_KEY'] or '-'}: {r['STATUS']}"
                + (f" ({r['AMOUNT_DIFFERENCE']})" if r["AMOUNT_DIFFERENCE"] not in (None, 0) else "") for r in rs]
    pr1 = [r for r in rows if r["MATCH_RULE"] == D3 and r["STATUS"] in PR1_STATUSES]
    if pr1:
        out.append({"rule": "PR1", "what": RULES["PR1"], "rows": len(pr1), "where": where(pr1),
                    "then": "Not settled here. paid_in_parts: the payments add up to the invoice. partly_paid: less "
                            "than the invoice. amount_differs: more than the invoice (paid twice, or meant for another "
                            "invoice). Compare with the ledger before anything is booked."})
    pr2 = [r for r in rows if r["STATUS"] in ("several_invoices", "several_invoices_amount_differs")]
    if pr2:
        out.append({"rule": "PR2", "what": RULES["PR2"], "payments": len({r["PAYMENT_KEY"] for r in pr2}),
                    "rows": len(pr2), "where": where(pr2),
                    "then": "One payment carries several references. AMOUNT_DIFFERENCE is the payment less the sum of "
                            "the invoices; the amount is not split over them here."})
    bad = [r for r in rows if r["STATUS"] == "check_digit_fails"]
    bad_inv = [i for i in (_invoice(x) for x in invoices or []) if i["CHECK_RESULT"] == "failed"]
    if bad or bad_inv:
        out.append({"rule": "PR3", "what": RULES["PR3"], "rows": len(bad) + len(bad_inv),
                    "where": [f"payment {r['PAYMENT_KEY']}: {r['REFERENCE']} ({r['REFERENCE_FORM']})" for r in bad]
                    + [f"invoice {i['INVOICE_KEY']}: {i['REF']} ({i['REFERENCE_FORM']})" for i in bad_inv],
                    "then": "Kept and marked: never compared with an invoice's reference. D4 may still put the payment "
                            "up for review by its text."})
    if result["unmatched_payments"]:
        out.append({"rule": "PR4", "what": RULES["PR4"], "rows": len(result["unmatched_payments"]),
                    "where": result["unmatched_payments"],
                    "then": "No reference found one invoice and no text named one with the same amount: for a person."})
    unpaid = [r for r in rows if r["STATUS"] == "unpaid"]
    if unpaid:
        out.append({"rule": "PR5", "what": RULES["PR5"], "rows": len(unpaid),
                    "where": [f"{r['INVOICE_SYSTEM']} {r['INVOICE_KEY']} ({r['INVOICE_AMOUNT']} {r['CURRENCY']})"
                              for r in unpaid],
                    "then": "No payment in the files read reaches the invoice: unpaid, paid outside them, or paid with "
                            "a wrong reference (PR3)."})
    if bookings is not None:
        # what the bank's references say each invoice received: a payment of one invoice its amount; a payment of
        # several whose amount is their sum, each invoice's own amount; an ambiguous or uneven one nothing
        systems = {b["INVOICE_SYSTEM"] for b in bookings}
        bank: dict[tuple, Decimal] = {}
        for r in rows:
            if r["MATCH_RULE"] != D3 or r["INVOICE_SYSTEM"] not in systems or r["PAYMENT_AMOUNT"] is None:
                continue
            got = {"several_invoices": r["INVOICE_AMOUNT"]}.get(r["STATUS"], r["PAYMENT_AMOUNT"])
            if r["STATUS"] in ("ambiguous", "several_invoices_amount_differs") or got is None:
                continue
            k = (r["INVOICE_SYSTEM"], r["INVOICE_KEY"])
            bank[k] = bank.get(k, Decimal(0)) + _dec(got)
        books: dict[tuple, Decimal] = {}
        for b in bookings:
            k = (b["INVOICE_SYSTEM"], str(b["INVOICE_KEY"]))
            books[k] = books.get(k, Decimal(0)) + (_dec(b["AMOUNT"]) or Decimal(0))
        differ = [(k, books.get(k, Decimal(0)), bank.get(k, Decimal(0))) for k in sorted(set(bank) | set(books))
                  if books.get(k, Decimal(0)) != bank.get(k, Decimal(0))]
        if differ:
            out.append({"rule": "PR6", "what": RULES["PR6"], "rows": len(differ),
                        "where": [f"{s} {k}: booked {a}, by the bank's reference {b}" for (s, k), a, b in differ],
                        "in_words": _moved(differ),
                        "then": "The booking points at an invoice that exists, so a link check on the ledger alone "
                                "holds; the bank's reference shows the payment was for another invoice. For the "
                                "person who keeps the books: nothing is rebooked here."})
    amb = [r for r in rows if r["STATUS"] == "ambiguous"]
    if amb:
        out.append({"rule": "PR7", "what": RULES["PR7"], "references": len({(r["PAYMENT_KEY"], r["REF_NO"]) for r in amb}),
                    "rows": len(amb), "where": where(amb),
                    "then": "An OCR is unique per creditor, not across companies: read the invoices of the one company "
                            "that owns the bank account (one invoice view per company)."})
    pr8 = credit_notes(result, credits)
    if pr8:
        out.append(pr8)
    maybe = result.get("maybe_read_twice") or []
    if maybe:
        out.append({"rule": "PR9", "what": RULES["PR9"], "rows": len({m["CAMT"] for m in maybe}),
                    "where": [f"{m['CAMT']} and {m['BGMAX']}: {m['AMOUNT']} {m['CURRENCY']}, {m['BOOKED']} ({m['WHY']})" for m in maybe],
                    "then": "Both rows are still counted, so a total of payments may hold the amount twice. Two payments can have the "
                            "same day and amount: look at them, and load the account from one of the two files if they are the same."})
    return out


# ------------------------------------------------------------------ the SQL -----------------------------------------
def _txt(x: str, d) -> str:
    return f"CAST({x} AS STRING)" if d.name == "databricks" else f"CAST({x} AS NVARCHAR(4000))"


def _pos(needle: str, hay: str, d) -> str:
    return f"INSTR({hay}, {needle})" if d.name == "databricks" else f"CHARINDEX({needle}, {hay})"


def _char(ch: str) -> str:
    return f"CHAR({ord(ch)})" if ch in "\n\t\r" else "'" + ch.replace("'", "''") + "'"


def _norm_sql(x: str) -> str:
    return f"REPLACE(UPPER(LTRIM(RTRIM({x}))), ' ', '')"


def _text_sql(x: str) -> str:
    y = f"UPPER({x})"
    for ch in SEPARATORS:
        y = f"REPLACE({y}, {_char(ch)}, ' ')"
    return y


def _no_digits(x: str) -> str:
    """x with its digits taken away: '' when it holds digits only (or nothing)."""
    for ch in id_checks.DIGITS:
        x = f"REPLACE({x}, '{ch}', '')"
    return x


def _form_sql(x: str) -> str:
    return (f"CASE WHEN SUBSTRING({x}, 1, 2) = 'RF' THEN 'RF' WHEN SUBSTRING({x}, {OCR_LENGTHS[0]}, 1) <> '' "
            f"AND SUBSTRING({x}, {OCR_LENGTHS[-1] + 1}, 1) = '' AND {_no_digits(x)} = '' THEN 'OCR' ELSE 'other' END")


# REPAMT1: the check digits over one string of digits, right-aligned in a fixed width with leading zeros (zeros change
# neither a Luhn sum nor a number mod 97). An RF is rearranged and its letters written as numbers first (ISO 7064: A is
# 10, Z is 35), so each position has one fixed weight. The statement had one branch per length before: 155,000 characters.
WIDTH = 2 * (RF_MAX - 4) + 2 * 2 + 2                  # an RF of 25: 21 letters, R and F, two check digits


def _number_sql(x: str, form: str) -> str:
    """The digits the check reads: an RF's characters from 5 on, then its first four, letters as numbers; else x."""
    y = f"CONCAT(SUBSTRING({x}, 5, {RF_MAX - 4}), SUBSTRING({x}, 1, 4))"
    for n, ch in enumerate(id_checks.LETTERS, 10):
        y = f"REPLACE({y}, '{ch}', '{n}')"
    return f"CASE WHEN {form} = 'RF' THEN {y} ELSE {x} END"


def _aligned_sql(n: str, d) -> str:
    """The last WIDTH characters of WIDTH zeros and n. The position of a mark after n is its length plus one, where they
    begin (no length function: T-SQL's LEN does not count trailing spaces)."""
    return f"SUBSTRING(CONCAT('{'0' * WIDTH}', {n}), {_pos(chr(39) + '|' + chr(39), f'CONCAT({n}, {chr(39)}|{chr(39)})', d)}, {WIDTH})"


def _check_sql(x: str, form: str, number: str, z: str, d) -> str:
    """CHECK_RESULT from the reference x, its form, its number (_number_sql) and that number aligned (_aligned_sql)."""
    at = lambda i, alphabet=id_checks.DIGITS: id_checks._at(f"SUBSTRING({z}, {i}, 1)", alphabet, d)
    n = OCR_LENGTHS[-1]                               # each position's digit is its place in the alphabet, less one
    luhn = " + ".join(at(i, id_checks.LUHN2 if (WIDTH - i) % 2 else id_checks.DIGITS) for i in range(WIDTH - n + 1, WIDTH + 1))
    weights = [pow(10, WIDTH - i, 97) for i in range(1, WIDTH + 1)]
    mod97 = " + ".join(f"{w} * {at(i)}" for i, w in enumerate(weights, 1))
    ok = (f"SUBSTRING({x}, 5, 1) <> '' AND SUBSTRING({x}, {RF_MAX + 1}, 1) = '' "
          f"AND {id_checks._all(x, 3, 4, id_checks.DIGITS, d)} AND {_no_digits(number)} = '' "
          f"AND ({mod97} - {sum(weights)}) % 97 = 1")
    return (f"CASE WHEN {form} = 'OCR' THEN CASE WHEN ({luhn} - {n}) % 10 = 0 THEN 'passed' ELSE 'failed' END "
            f"WHEN {form} = 'RF' THEN CASE WHEN {ok} THEN 'passed' ELSE 'failed' END ELSE 'not_checked' END")


def _day_sql(alias: str, q) -> str:
    return f"SUBSTRING({alias}.{q('BOOKING_DATE')}, 1, 10)"


def maybe_sql(d=None, silver: str = "silver") -> str:
    """DRAFTSUM1: maybe_in_bgmax() as a SELECT to run beside the view: the camt entries with the booking day, currency and
    amount of a BgMax payment, or of a deposit's sum, that no reference decides. It lists; it leaves nothing out."""
    from .dialects import TSQL
    d = d or TSQL
    q = d.quote
    t = lambda name: d.table(silver, name)                                                    # noqa: E731
    c = lambda a, x: f"{a}.{q(x)}"                                                             # noqa: E731
    ref = _norm_sql(f"r.{q('REFERENCE')}")
    def entries(name, kinds):
        return (f"{name} AS (\n  SELECT {c('e', 'STATEMENT_ID')} AS SID, {c('e', 'ENTRY_NO')} AS ENO, {_day_sql('e', q)} AS BOOKED, "
                f"COALESCE({c('e', 'CURRENCY')}, '') AS CUR, {c('e', 'SIGNED_AMOUNT')} AS SIGNED, x.N, "
                f"COALESCE(NULLIF(CASE WHEN x.N = 1 THEN x.OWN END, ''), {c('e', 'ACCT_SVCR_REF')}) AS SVC, COALESCE(y.R, 0) AS R\n"
                f"  FROM {t('bank_entry')} AS e JOIN {t('bank_statement')} AS s ON {c('s', 'STATEMENT_ID')} = {c('e', 'STATEMENT_ID')}\n"
                f"  JOIN tx AS x ON x.SID = {c('e', 'STATEMENT_ID')} AND x.ENO = {c('e', 'ENTRY_NO')}\n"
                f"  LEFT JOIN (SELECT SID, ENO, COUNT(*) AS R FROM refs GROUP BY SID, ENO) AS y ON y.SID = x.SID AND y.ENO = x.ENO\n"
                f"  WHERE {c('s', 'MESSAGE_TYPE')} IN ({kinds}) AND {c('e', 'SIGNED_AMOUNT')} > 0 AND {c('e', 'BOOKING_DATE')} IS NOT NULL)")
    same = lambda a, b: f"{a}.BOOKED = {b}.BOOKED AND {a}.CUR = {b}.CUR AND {a}.SIGNED = {b}.SIGNED"    # noqa: E731
    num = lambda x: _txt(x, d)                                                                 # noqa: E731
    return f"""WITH tx AS (
  SELECT {q('STATEMENT_ID')} AS SID, {q('ENTRY_NO')} AS ENO, COUNT(*) AS N, MAX({q('TX_ACCT_SVCR_REF')}) AS OWN
  FROM {t('bank_transaction')} GROUP BY {q('STATEMENT_ID')}, {q('ENTRY_NO')}
), refs AS (
  SELECT DISTINCT r.{q('STATEMENT_ID')} AS SID, r.{q('ENTRY_NO')} AS ENO, {ref} AS REF
  FROM {t('bank_reference')} AS r WHERE r.{q('REFERENCE_KIND')} <> 'document_number' AND {ref} <> ''
), {entries('b', "'bgmax'")}, {entries('m', "'camt.053', 'camt.054'")},
svc AS (SELECT SVC, BOOKED, CUR, SIGNED FROM b GROUP BY SVC, BOOKED, CUR, SIGNED HAVING COUNT(*) = 1),
c AS (SELECT m.* FROM m LEFT JOIN svc ON m.SVC = svc.SVC AND {same('m', 'svc')} AND m.N = 1 WHERE svc.SVC IS NULL),
com AS (SELECT DISTINCT x.SID AS CS, x.ENO AS CE, y.SID AS BS, y.ENO AS BE FROM refs AS x JOIN refs AS y ON y.REF = x.REF),
one AS (
  SELECT c.SID, c.ENO, c.BOOKED, c.CUR, c.SIGNED, CONCAT(b.SID, '|', {num('b.ENO')}) AS BGMAX,
         CASE WHEN com.CS IS NULL THEN 'no reference to compare' ELSE 'same reference' END AS WHY
  FROM c JOIN b ON {same('c', 'b')} LEFT JOIN com ON com.CS = c.SID AND com.CE = c.ENO AND com.BS = b.SID AND com.BE = b.ENO
  WHERE com.CS IS NOT NULL OR c.R = 0 OR b.R = 0),
dep AS (
  SELECT MIN(z.SID) AS SID, z.BOOKED, z.CUR, z.SIGNED FROM (
    SELECT SID, MIN(BOOKED) AS BOOKED, MIN(CUR) AS CUR, SUM(SIGNED) AS SIGNED FROM b GROUP BY SID HAVING COUNT(*) > 1) AS z
  GROUP BY z.BOOKED, z.CUR, z.SIGNED)
SELECT CONCAT(SID, '|', {num('ENO')}) AS CAMT, BOOKED, CUR AS CURRENCY, SIGNED AS AMOUNT, BGMAX, WHY FROM one
UNION ALL
SELECT CONCAT(c.SID, '|', {num('c.ENO')}), c.BOOKED, c.CUR, c.SIGNED, dep.SID, 'sum of the deposit'
FROM c JOIN dep ON {same('c', 'dep')} LEFT JOIN one ON one.SID = c.SID AND one.ENO = c.ENO WHERE one.SID IS NULL"""


def view_sql(d=None, silver: str = "silver", invoices: str | None = None, direction: str = "in") -> str:
    """The rows of match() as one SELECT over BANK1's tables in `silver` (bank_statement, bank_entry, bank_transaction,
    bank_reference) and an invoice view of INVOICE_COLUMNS (`invoices`, default `<silver>.payment_invoice`). T-SQL for
    the SQL analytics endpoint or a warehouse; Spark SQL with dialects.DATABRICKS. A draft: nothing is created."""
    from .dialects import TSQL
    d = d or TSQL
    q = d.quote
    t = lambda name: d.table(silver, name)
    inv_table = d.table(*invoices.split(".", 1)) if invoices else t(INVOICE_VIEW)
    kinds = ", ".join(f"'{k}'" for k in MESSAGES[direction])
    sign = "> 0" if direction == "in" else "< 0"
    dec = "DECIMAL(38, 2)"
    key = (f"CONCAT(t.{q('STATEMENT_ID')}, '|', {_txt('t.' + q('ENTRY_NO'), d)}, '|', {_txt('t.' + q('TX_NO'), d)})")
    pad = lambda x: f"CONCAT(' ', {x}, ' ')"
    bg = bgj = bgw = ""
    if "bgmax" in MESSAGES[direction]:                               # DRAFTSUM1: in_bgmax
        bg = f"""), bg AS (
  SELECT e.{q('ACCT_SVCR_REF')} AS SVC, {_day_sql('e', q)} AS BOOKED, e.{q('SIGNED_AMOUNT')} AS SIGNED, COALESCE(e.{q('CURRENCY')}, '') AS CUR
  FROM {t('bank_entry')} AS e JOIN {t('bank_statement')} AS s ON s.{q('STATEMENT_ID')} = e.{q('STATEMENT_ID')}
  WHERE s.{q('MESSAGE_TYPE')} = 'bgmax' AND e.{q('ACCT_SVCR_REF')} <> ''
  GROUP BY e.{q('ACCT_SVCR_REF')}, {_day_sql('e', q)}, e.{q('SIGNED_AMOUNT')}, COALESCE(e.{q('CURRENCY')}, '') HAVING COUNT(*) = 1
"""
        bgj = f"""
  LEFT JOIN bg AS b ON b.SVC = COALESCE(NULLIF(t.{q('TX_ACCT_SVCR_REF')}, ''), e.{q('ACCT_SVCR_REF')}) AND b.BOOKED = {_day_sql('e', q)}
    AND b.SIGNED = e.{q('SIGNED_AMOUNT')} AND b.CUR = COALESCE(e.{q('CURRENCY')}, '') AND n.N = 1 AND s.{q('MESSAGE_TYPE')} <> 'bgmax'"""
        bgw = " AND b.SVC IS NULL"
    return f"""WITH ntx AS (
  SELECT {q('STATEMENT_ID')} AS STATEMENT_ID, {q('ENTRY_NO')} AS ENTRY_NO, COUNT(*) AS N
  FROM {t('bank_transaction')} GROUP BY {q('STATEMENT_ID')}, {q('ENTRY_NO')}
), twice AS (
  SELECT e.{q('ACCOUNT_ID')} AS ACCOUNT_ID, e.{q('ACCT_SVCR_REF')} AS SVC, e.{q('BOOKING_DATE')} AS BOOKED,
         e.{q('SIGNED_AMOUNT')} AS SIGNED, COALESCE(e.{q('CURRENCY')}, '') AS CUR
  FROM {t('bank_entry')} AS e
  JOIN {t('bank_statement')} AS s ON s.{q('STATEMENT_ID')} = e.{q('STATEMENT_ID')}
  JOIN ntx AS n ON n.STATEMENT_ID = e.{q('STATEMENT_ID')} AND n.ENTRY_NO = e.{q('ENTRY_NO')}
  WHERE s.{q('MESSAGE_TYPE')} IN ('camt.053', 'camt.054') AND e.{q('ACCT_SVCR_REF')} <> '' AND e.{q('BOOKING_DATE')} IS NOT NULL
  GROUP BY e.{q('ACCOUNT_ID')}, e.{q('ACCT_SVCR_REF')}, e.{q('BOOKING_DATE')}, e.{q('SIGNED_AMOUNT')}, COALESCE(e.{q('CURRENCY')}, '')
  HAVING SUM(CASE WHEN s.{q('MESSAGE_TYPE')} = 'camt.053' THEN 1 ELSE 0 END) = 1
     AND MAX(CASE WHEN s.{q('MESSAGE_TYPE')} = 'camt.054' THEN n.N ELSE 0 END) >= MAX(CASE WHEN s.{q('MESSAGE_TYPE')} = 'camt.053' THEN n.N ELSE 0 END)
{bg}), pay AS (
  SELECT {key} AS PAYMENT_KEY, t.{q('STATEMENT_ID')} AS STATEMENT_ID, t.{q('ENTRY_NO')} AS ENTRY_NO, t.{q('TX_NO')} AS TX_NO,
         CAST(COALESCE(t.{q('AMOUNT')}, CASE WHEN n.N = 1 THEN e.{q('AMOUNT')} END) AS {dec}) AS AMOUNT,
         COALESCE(t.{q('CURRENCY')}, e.{q('CURRENCY')}) AS CURRENCY,
         COALESCE(t.{q('REMITTANCE_TEXT')}, CASE WHEN s.{q('MESSAGE_TYPE')} = 'bgmax' THEN e.{q('ADDITIONAL_INFO')} END) AS PTEXT
  FROM {t('bank_transaction')} AS t
  JOIN {t('bank_entry')} AS e ON e.{q('STATEMENT_ID')} = t.{q('STATEMENT_ID')} AND e.{q('ENTRY_NO')} = t.{q('ENTRY_NO')}
  JOIN {t('bank_statement')} AS s ON s.{q('STATEMENT_ID')} = t.{q('STATEMENT_ID')}
  JOIN ntx AS n ON n.STATEMENT_ID = t.{q('STATEMENT_ID')} AND n.ENTRY_NO = t.{q('ENTRY_NO')}
  LEFT JOIN twice AS w ON w.ACCOUNT_ID = e.{q('ACCOUNT_ID')} AND w.SVC = e.{q('ACCT_SVCR_REF')} AND w.BOOKED = e.{q('BOOKING_DATE')}
    AND w.SIGNED = e.{q('SIGNED_AMOUNT')} AND w.CUR = COALESCE(e.{q('CURRENCY')}, '') AND s.{q('MESSAGE_TYPE')} = 'camt.053'{bgj}
  WHERE s.{q('MESSAGE_TYPE')} IN ({kinds}) AND e.{q('SIGNED_AMOUNT')} {sign} AND w.SVC IS NULL{bgw}
), ref AS (
  SELECT p.PAYMENT_KEY, br.{q('REF_NO')} AS REF_NO, {_norm_sql('br.' + q('REFERENCE'))} AS REF
  FROM pay AS p JOIN {t('bank_reference')} AS br ON br.{q('STATEMENT_ID')} = p.STATEMENT_ID
    AND br.{q('ENTRY_NO')} = p.ENTRY_NO AND br.{q('TX_NO')} = p.TX_NO
  WHERE br.{q('REFERENCE_KIND')} <> 'document_number' AND br.{q('REFERENCE')} IS NOT NULL
), refc AS (
  SELECT x.PAYMENT_KEY, x.REF_NO, x.REF, x.FORM, {_check_sql('x.REF', 'x.FORM', 'x.NUM', 'x.Z', d)} AS CHK
  FROM (SELECT n.*, {_aligned_sql('n.NUM', d)} AS Z
        FROM (SELECT f.*, {_number_sql('f.REF', 'f.FORM')} AS NUM
              FROM (SELECT r.PAYMENT_KEY, r.REF_NO, r.REF, {_form_sql('r.REF')} AS FORM FROM ref AS r) AS f) AS n) AS x
), inv AS (
  SELECT {q('INVOICE_SYSTEM')} AS INVOICE_SYSTEM, {q('INVOICE_KEY')} AS INVOICE_KEY, {q('INVOICE_NUMBER')} AS INVOICE_NUMBER,
         CAST({q('AMOUNT')} AS {dec}) AS AMOUNT, {q('CURRENCY')} AS CURRENCY, {_norm_sql(q('PAYMENT_REFERENCE'))} AS REF
  FROM {inv_table}
), hit AS (
  SELECT r.PAYMENT_KEY, r.REF_NO, r.REF, r.FORM, i.INVOICE_SYSTEM, i.INVOICE_KEY
  FROM refc AS r JOIN inv AS i ON i.REF = r.REF WHERE r.CHK = 'passed'
), nhit AS (
  SELECT PAYMENT_KEY, REF_NO, COUNT(*) AS N FROM hit GROUP BY PAYMENT_KEY, REF_NO
), d3 AS (
  SELECT h.* FROM hit AS h JOIN nhit AS n ON n.PAYMENT_KEY = h.PAYMENT_KEY AND n.REF_NO = h.REF_NO WHERE n.N = 1
), pinv AS (
  SELECT d3.PAYMENT_KEY, COUNT(*) AS NINV, SUM(i.AMOUNT) AS INV_SUM
  FROM d3 JOIN inv AS i ON i.INVOICE_SYSTEM = d3.INVOICE_SYSTEM AND i.INVOICE_KEY = d3.INVOICE_KEY
  GROUP BY d3.PAYMENT_KEY
), ipay AS (
  SELECT d3.INVOICE_SYSTEM, d3.INVOICE_KEY, COUNT(DISTINCT d3.PAYMENT_KEY) AS NPAY, SUM(p.AMOUNT) AS PAY_SUM
  FROM d3 JOIN pay AS p ON p.PAYMENT_KEY = d3.PAYMENT_KEY
  JOIN pinv ON pinv.PAYMENT_KEY = d3.PAYMENT_KEY
  JOIN inv AS i ON i.INVOICE_SYSTEM = d3.INVOICE_SYSTEM AND i.INVOICE_KEY = d3.INVOICE_KEY
  WHERE pinv.NINV = 1 AND p.AMOUNT IS NOT NULL AND COALESCE(p.CURRENCY, '') = COALESCE(i.CURRENCY, '')
  GROUP BY d3.INVOICE_SYSTEM, d3.INVOICE_KEY
), d3rows AS (
  SELECT d3.PAYMENT_KEY, d3.REF_NO, d3.REF, d3.FORM, d3.INVOICE_SYSTEM, d3.INVOICE_KEY, p.AMOUNT AS PAYMENT_AMOUNT,
         i.AMOUNT AS INVOICE_AMOUNT, COALESCE(p.CURRENCY, i.CURRENCY) AS CURRENCY,
         CASE WHEN p.AMOUNT IS NULL OR COALESCE(p.CURRENCY, '') <> COALESCE(i.CURRENCY, '') THEN NULL
              WHEN pinv.NINV > 1 THEN p.AMOUNT - pinv.INV_SUM
              ELSE ip.PAY_SUM - i.AMOUNT END AS AMOUNT_DIFFERENCE,
         CASE WHEN p.AMOUNT IS NULL THEN 'amount_unknown'
              WHEN COALESCE(p.CURRENCY, '') <> COALESCE(i.CURRENCY, '') THEN 'currency_differs'
              WHEN pinv.NINV > 1 THEN CASE WHEN p.AMOUNT = pinv.INV_SUM THEN 'several_invoices'
                                           ELSE 'several_invoices_amount_differs' END
              WHEN i.AMOUNT IS NULL THEN 'amount_unknown'
              WHEN ip.PAY_SUM = i.AMOUNT THEN CASE WHEN ip.NPAY = 1 THEN 'matched' ELSE 'paid_in_parts' END
              WHEN ip.PAY_SUM < i.AMOUNT THEN 'partly_paid'
              ELSE 'amount_differs' END AS STATUS
  FROM d3 JOIN pay AS p ON p.PAYMENT_KEY = d3.PAYMENT_KEY
  JOIN inv AS i ON i.INVOICE_SYSTEM = d3.INVOICE_SYSTEM AND i.INVOICE_KEY = d3.INVOICE_KEY
  JOIN pinv ON pinv.PAYMENT_KEY = d3.PAYMENT_KEY
  LEFT JOIN ipay AS ip ON ip.INVOICE_SYSTEM = d3.INVOICE_SYSTEM AND ip.INVOICE_KEY = d3.INVOICE_KEY
), txt AS (
  SELECT PAYMENT_KEY, PTEXT AS T FROM pay WHERE PTEXT IS NOT NULL
  UNION ALL
  SELECT p.PAYMENT_KEY, br.{q('REFERENCE')} AS T
  FROM pay AS p JOIN {t('bank_reference')} AS br ON br.{q('STATEMENT_ID')} = p.STATEMENT_ID
    AND br.{q('ENTRY_NO')} = p.ENTRY_NO AND br.{q('TX_NO')} = p.TX_NO
  WHERE br.{q('REFERENCE_KIND')} = 'document_number' AND br.{q('REFERENCE')} IS NOT NULL
), d4 AS (
  SELECT DISTINCT p.PAYMENT_KEY, i.INVOICE_SYSTEM, i.INVOICE_KEY, p.AMOUNT AS PAYMENT_AMOUNT, i.AMOUNT AS INVOICE_AMOUNT,
         p.CURRENCY
  FROM pay AS p JOIN txt ON txt.PAYMENT_KEY = p.PAYMENT_KEY
  JOIN inv AS i ON i.AMOUNT = p.AMOUNT AND i.CURRENCY = p.CURRENCY
  LEFT JOIN (SELECT DISTINCT PAYMENT_KEY FROM d3) AS m ON m.PAYMENT_KEY = p.PAYMENT_KEY
  WHERE m.PAYMENT_KEY IS NULL AND i.INVOICE_NUMBER IS NOT NULL
    AND SUBSTRING(LTRIM(RTRIM({_text_sql('i.INVOICE_NUMBER')})), {MIN_NUMBER}, 1) <> ''
    AND {_pos(pad(f'LTRIM(RTRIM({_text_sql("i.INVOICE_NUMBER")}))'), pad(_text_sql('txt.T')), d)} > 0
), seen AS (
  SELECT PAYMENT_KEY FROM hit UNION SELECT PAYMENT_KEY FROM refc WHERE CHK = 'failed' UNION SELECT PAYMENT_KEY FROM d4
), reached AS (
  SELECT INVOICE_SYSTEM, INVOICE_KEY FROM hit UNION SELECT INVOICE_SYSTEM, INVOICE_KEY FROM d4
)
SELECT PAYMENT_KEY, REF_NO, REF AS REFERENCE, FORM AS REFERENCE_FORM, 'passed' AS CHECK_RESULT, INVOICE_SYSTEM, INVOICE_KEY,
       'D3' AS MATCH_RULE, PAYMENT_AMOUNT, INVOICE_AMOUNT, CURRENCY, AMOUNT_DIFFERENCE, STATUS
FROM d3rows
UNION ALL
SELECT h.PAYMENT_KEY, h.REF_NO, h.REF, h.FORM, 'passed', h.INVOICE_SYSTEM, h.INVOICE_KEY, 'D3', p.AMOUNT, i.AMOUNT,
       COALESCE(p.CURRENCY, i.CURRENCY), NULL, 'ambiguous'
FROM hit AS h JOIN nhit AS n ON n.PAYMENT_KEY = h.PAYMENT_KEY AND n.REF_NO = h.REF_NO
JOIN pay AS p ON p.PAYMENT_KEY = h.PAYMENT_KEY
JOIN inv AS i ON i.INVOICE_SYSTEM = h.INVOICE_SYSTEM AND i.INVOICE_KEY = h.INVOICE_KEY
WHERE n.N > 1
UNION ALL
SELECT r.PAYMENT_KEY, r.REF_NO, r.REF, r.FORM, 'failed', NULL, NULL, NULL, p.AMOUNT, NULL, p.CURRENCY, NULL,
       'check_digit_fails'
FROM refc AS r JOIN pay AS p ON p.PAYMENT_KEY = r.PAYMENT_KEY WHERE r.CHK = 'failed'
UNION ALL
SELECT PAYMENT_KEY, NULL, NULL, NULL, NULL, INVOICE_SYSTEM, INVOICE_KEY, 'D4', PAYMENT_AMOUNT, INVOICE_AMOUNT, CURRENCY,
       PAYMENT_AMOUNT - INVOICE_AMOUNT, 'review'
FROM d4
UNION ALL
SELECT p.PAYMENT_KEY, NULL, NULL, NULL, NULL, NULL, NULL, NULL, p.AMOUNT, NULL, p.CURRENCY, NULL, 'unmatched'
FROM pay AS p LEFT JOIN seen ON seen.PAYMENT_KEY = p.PAYMENT_KEY WHERE seen.PAYMENT_KEY IS NULL
UNION ALL
SELECT NULL, NULL, NULL, NULL, NULL, i.INVOICE_SYSTEM, i.INVOICE_KEY, NULL, NULL, i.AMOUNT, i.CURRENCY, NULL,
       CASE WHEN i.AMOUNT < 0 THEN 'credit_note' ELSE 'unpaid' END
FROM inv AS i LEFT JOIN reached AS x ON x.INVOICE_SYSTEM = i.INVOICE_SYSTEM AND x.INVOICE_KEY = i.INVOICE_KEY
WHERE x.INVOICE_KEY IS NULL"""


def invoice_sql(source: str, d=None, schema: str = "silver", currency: str | None = None) -> str:
    """A drafted SELECT of INVOICE_COLUMNS from one invoice source: "peppol" (PEPPOL1's peppol_invoice, invoices only),
    "fortnox" (Fortnox's invoices, FORTNOX_INVOICES' columns; `currency` when the table has no Currency column) or
    "fortnox_supplier" (its supplier invoices, for direction="out")."""
    from .dialects import TSQL
    d = d or TSQL
    q = d.quote
    if source == "peppol":
        key = f"CONCAT({q('SELLER_ENDPOINT_SCHEME')}, ':', {q('SELLER_ENDPOINT_ID')}, ':', {q('INVOICE_ID')})"
        return (f"SELECT 'Peppol' AS INVOICE_SYSTEM, {key} AS INVOICE_KEY, {q('INVOICE_ID')} AS INVOICE_NUMBER, "
                f"{q('PAYMENT_ID')} AS PAYMENT_REFERENCE, {q('PAYABLE_AMOUNT')} AS AMOUNT, {q('CURRENCY')} AS CURRENCY\n"
                f"FROM {d.table(schema, 'peppol_invoice')} WHERE {q('DOCUMENT_KIND')} = 'invoice'")
    if source in ("fortnox", "fortnox_supplier"):
        c = FORTNOX_INVOICES if source == "fortnox" else FORTNOX_SUPPLIER_INVOICES
        cur = d.literal(currency) if currency else q(c["currency"])
        return (f"SELECT 'Fortnox' AS INVOICE_SYSTEM, {_txt(q(c['key']), d)} AS INVOICE_KEY, "
                f"{_txt(q(c['number']), d)} AS INVOICE_NUMBER, {q(c['reference'])} AS PAYMENT_REFERENCE, "
                f"{q(c['amount'])} AS AMOUNT, {cur} AS CURRENCY\nFROM {d.table(schema, c['table'])}")
    raise ValueError(source)


def gold_view_draft(silver: str = "silver", gold: str = "gold", sources: tuple[str, ...] = ("peppol",),
                    direction: str = "in", currency: str | None = None) -> dict:
    """The gold view payment <-> invoice as drafts: the invoice view over the named sources and the match view, in
    T-SQL and Spark SQL. Nothing is created and nothing runs here."""
    from .dialects import DATABRICKS, TSQL
    out = {}
    for name, d in (("tsql", TSQL), ("spark", DATABRICKS)):
        inv = "\nUNION ALL\n".join(invoice_sql(s, d, silver, currency) for s in sources)
        out[name] = [f"{d.create_view} {d.table(gold, INVOICE_VIEW)} AS\n{inv};",
                     f"{d.create_view} {d.table(gold, VIEW)} AS\n{view_sql(d, silver, f'{gold}.{INVOICE_VIEW}', direction)};"]
    maybe = {"tsql": maybe_sql(TSQL, silver) + ";", "spark": maybe_sql(DATABRICKS, silver) + ";"} if "bgmax" in MESSAGES[direction] else None
    return {"kind": "draft", "creates": [], "runs": False, "views": [f"{gold}.{INVOICE_VIEW}", f"{gold}.{VIEW}"],
            **({"maybe_read_twice": {"sql": maybe, "said": "Run it beside the view: the camt entries that may be a BgMax payment again. The "
                                     "view leaves one out only where the bank's reference says it is the same; these are still in it."}} if maybe else {}),
            "columns": list(VIEW_COLUMNS), "statuses": list(STATUSES), "sql": out,
            "note": ("A draft for the customer's own Fabric: read it, change it, run it. One invoice view per company "
                     "that owns the bank account (an OCR is unique per creditor). D3 rows are candidates a person "
                     "accepts; D4 rows are for review only.")}


# SWALL1: the ingest plan's cards that carry customer invoices -> the invoice source the drafted view reads.
PLAN_SOURCES = {"peppol_bis3": "peppol", "fortnox": "fortnox"}


def plan_section(direction: str = "in", sources: tuple[str, ...] = ("peppol",)) -> dict:
    """The ingest plan's `payment_references` part (with the switch on and a bank card in the plan)."""
    return {"payment_refs_version": VERSION, "rules": {r: RULE_NAMES[r] for r in (D3, D4)},
            "findings": dict(RULES), "gold_view_draft": gold_view_draft(sources=sources, direction=direction),
            "invoice_sources": {"peppol": "PEPPOL1's peppol_invoice: PaymentID (BT-83), PayableAmount (BT-115)",
                                "fortnox": "Fortnox invoices: OCR, Total (FNX2's PAYMENT_REFERENCES; unverified names)"},
            "doc": "docs/PAYMENT-REFERENCES.md"}


def extend_plan(plan: dict, environ=None) -> dict:
    """ingest_plan.build(): as it is with the switch off or without a bank card; with both, `payment_references`."""
    if not on(environ) or not any(s.get("pack") == "bank_files" for s in plan.get("systems", [])):
        return plan
    named = [s.get("id") for s in plan["systems"]]     # SWALL1: the view reads the invoices of the systems in the plan
    sources = tuple(v for k, v in PLAN_SOURCES.items() if k in named) or ("peppol",)
    return {**plan, "payment_references": plan_section(sources=sources)}


# ------------------------------------------------------------------ the demo ----------------------------------------
# Synthetic: invented companies (Alpha AB is the seller and owns the account; Beta Bygg AB, Gamma Konsult AB, Delta
# Verk AB and Epsilon Handel AB pay), a fictitious IBAN with a valid check digit (bank code 999, as BANK1's demo) and
# invoice numbers 1001-1010 with OCR = the number and its Luhn digit (FNX2's demo's rule: 1004 has OCR 10041).
OWN_IBAN = "SE9399900000000000000001"


def ocr(number: str) -> str:
    return f"{number}{id_checks.luhn_check_digit(number)}"


def wrong(reference: str) -> str:
    """The reference with its last digit changed: its check digit fails."""
    return reference[:-1] + str((int(reference[-1]) + 1) % 10)


TOTALS = {str(1000 + n): Decimal(n * 1250) for n in range(1, 11)}
RF_REF = rf_make("ALPHA2001")


def demo_invoices() -> list[dict]:
    """Alpha AB's customer invoices: Fortnox's shape (invoices 1001-1010) and one Peppol invoice in EUR with an RF."""
    rows = [{"DocumentNumber": n, "OCR": ocr(n), "Total": f"{t}.00"} for n, t in TOTALS.items()]
    peppol = [{"SELLER_ENDPOINT_SCHEME": "0007", "SELLER_ENDPOINT_ID": "5599000105", "INVOICE_ID": "INV-2001",
               "DOCUMENT_KIND": "invoice", "PAYMENT_ID": RF_REF, "PAYABLE_AMOUNT": Decimal("400.00"), "CURRENCY": "EUR"}]
    return fortnox_invoices(rows, currency="SEK") + peppol_invoices({"PEPPOL_INVOICE": peppol})


def demo_bookings() -> list[dict]:
    """FNX2's case: the payment meant for 1004 (its amount, and in the bank file its OCR) booked against 1003."""
    rows = [("1", 1001, "1250.00"), ("2", 1003, "5000.00"), ("3", 1005, "3000.00"), ("4", 1005, "3250.00"),
            ("5", 1006, "5000.00"), ("6", 1007, "8750.00"), ("7", 1008, "10000.00")]
    return fortnox_bookings([{"Number": n, "InvoiceNumber": i, "Amount": a} for n, i, a in rows])


# (what, amount, currency, structured references, free text)
DEMO_PAYMENTS = (
    ("paid as invoiced", "1250.00", "SEK", (ocr("1001"),), None),
    ("meant for 1004, booked against 1003", "5000.00", "SEK", (ocr("1004"),), None),
    ("first part of 1005", "3000.00", "SEK", (ocr("1005"),), None),
    ("second part of 1005", "3250.00", "SEK", (ocr("1005"),), None),
    ("part of 1006", "5000.00", "SEK", (ocr("1006"),), None),
    ("one payment for 1007 and 1008", "18750.00", "SEK", (ocr("1007"), ocr("1008")), None),
    ("a wrong check digit; the text names 1009", "11250.00", "SEK", (wrong(ocr("1009")),), "Faktura 1009"),
    ("an RF reference in euro", "400.00", "EUR", (RF_REF,), None),
    ("no reference", "99.00", "SEK", (), "Thank you"),
    ("a valid OCR no invoice holds", "100.00", "SEK", (ocr("9001"),), None),
)


def _demo_camt054() -> bytes:
    entries = []
    for n, (what, amt, ccy, refs, text) in enumerate(DEMO_PAYMENTS, 1):
        strd = "".join(f"<Strd><CdtrRefInf><Ref>{r}</Ref></CdtrRefInf></Strd>" for r in refs)
        ustrd = f"<Ustrd>{text}</Ustrd>" if text else ""
        entries.append(f"<Ntry><Amt Ccy=\"{ccy}\">{amt}</Amt><CdtDbtInd>CRDT</CdtDbtInd><BookgDt><Dt>2027-01-1{n % 10}</Dt>"
                       f"</BookgDt><AcctSvcrRef>DEMO-{n:04d}</AcctSvcrRef><NtryDtls><TxDtls><Refs><EndToEndId>NOTPROVIDED"
                       f"</EndToEndId></Refs><RmtInf>{ustrd}{strd}</RmtInf></TxDtls></NtryDtls>"
                       f"<AddtlNtryInf>{what}</AddtlNtryInf></Ntry>")
    return ("<?xml version=\"1.0\" encoding=\"UTF-8\"?>"
            "<Document xmlns=\"urn:iso:std:iso:20022:tech:xsd:camt.054.001.04\"><BkToCstmrDbtCdtNtfctn>"
            "<GrpHdr><MsgId>PAYREF-DEMO-1</MsgId></GrpHdr>"
            f"<Ntfctn><Id>PAYREF-DEMO-1</Id><CreDtTm>2027-01-20T07:00:00</CreDtTm><Acct><Id><IBAN>{OWN_IBAN}</IBAN></Id>"
            f"</Acct>{''.join(entries)}</Ntfctn></BkToCstmrDbtCdtNtfctn></Document>").encode("utf-8")


def demo_files() -> dict[str, bytes]:
    return {"payref_demo_camt054.xml": _demo_camt054()}


def demo_tables() -> dict[str, list[dict]]:
    from . import bank_files
    return bank_files.flatten(demo_files())["tables"]


def _plain(v):
    return str(v) if isinstance(v, Decimal) else v


def demo() -> dict:
    """The synthetic bank file and invoices matched, with the findings and the planted cases."""
    tables, invoices, bookings = demo_tables(), demo_invoices(), demo_bookings()
    result = match(tables, invoices)
    return {"payment_refs_version": VERSION, "kind": "demo", "synthetic": True,
            "planted": [w for w, *_ in DEMO_PAYMENTS] + ["1010 is not paid"],
            "rows": [{k: _plain(v) for k, v in r.items()} for r in result["rows"]], "counts": result["counts"],
            "offer": result["offer"],
            "findings": [{k: v for k, v in f.items()} for f in findings(result, invoices, bookings)]}
