"""FNX2 (27 December 2026): Fortnox's suppliers, supplier invoices and payments on the Fortnox source card, the Fortnox
supplier as a supplier master, and the payment references a bank-file round can match against later, behind the
operator switch KRUSGRAPH_FORTNOX_PAYMENTS (off by default: every answer stays as before).

**What the switch adds** (to the card `fabric_backend/sources/fortnox.json` as `ingest_plan.cards()` returns it; the
file itself is unchanged):

- four objects: `suppliers` (key `SupplierNumber`, covers `supplier`), `supplierinvoices` (key `GivenNumber`),
  `invoicepayments` (key `Number`, covers `receivable`) and `supplierinvoicepayments` (key `Number`);
- three links: `supplierinvoices` -> `suppliers` (`SupplierNumber`), `invoicepayments` -> `invoices`
  (`InvoiceNumber` -> `DocumentNumber`) and `invoices` -> `customers` (`CustomerNumber`);
- on `invoices`, `payment_reference: ["OCR"]`; on `supplierinvoices`, `["OCR"]` too;
- two traps and one question (which supplier invoice number a supplier invoice payment's `InvoiceNumber` holds: the
  API description read does not say, so no link is drawn for it).

**Where the names come from.** Fortnox's own hosts (api.fortnox.se, apps.fortnox.se, developer.fortnox.se and
www.fortnox.se) were refused by this session's network on 27 December 2026. The resource paths and field names were
read on the same day in a public third-party copy of Fortnox's OpenAPI 3.0.3 document (titled "Fortnox API"), not in
Fortnox's own copy; every fact here is therefore `unverified` and is to be read on api.fortnox.se/apidocs before anything
is built on it (docs/NORDIC-PACK.md, "Fortnox", lists the copy and its sha256). What the copy does not state is marked
"not read" and not used: the meaning of `InvoiceNumber` on a payment is not described there; only the list filter
"filter by invoice number" on `/3/invoicepayments` and the payment's `InvoiceOCR` and `InvoiceCustomerNumber` fields
point at the customer invoice, so that link is a reading of the names, said as such.

**The supplier master.** With KRUSGRAPH_CONCEPT_MASTERS on as well, concept_masters.card_concept_masters reads the
card's `suppliers` object as it reads every card object that covers `supplier`: Fortnox becomes a supplier master next
to M3's `CIDMAS`, SAP's `LFA1` and Business Central's `VENDOR`, with the same rules (M0, M1, M2, M5, M6) and the same bar.
M1 reads `OrganisationNumber` (and `VATNumber`) by cross_match's identifier names; with KRUSGRAPH_ID_CHECKS on too, the
organisation number's check digit (id_checks.py, IDCHK1) is checked first, so a number whose digit fails never pairs and
is a finding. No code of the match is copied here.

**The payment references** (`PAYMENT_REFERENCES`, `payment_references`, `reference_sql`): the seam for the bank-file
rounds (BANK1, PAYREF1). It lists, per landed Fortnox table, the columns that identify a document to a payment: the
customer invoice's `OCR` and `DocumentNumber`, the supplier invoice's `OCR`, `GivenNumber` and the supplier's own
`InvoiceNumber`, and the payments' `InvoiceNumber` and `InvoiceOCR`. `reference_sql` reads the open documents' references
as one statement (direction, table, document, invoice number, OCR, total, all as text). Nothing here matches a bank row,
checks an OCR check digit or decides that something is paid: that belongs to the round that reads the bank file.

**The demo** (`demo`, asked for by name: `multi_system_demo.tables(schemas=multi_system_demo.FORTNOX_PAYMENTS,
payments=True)`): the `fortnox` schema with these tables added, and a second Fortnox company, `fortnox2` (one company
per token, so one schema per company), with its own supplier register. The organisation numbers are invented
(the series 9999xx-xxx plus a Luhn digit), not checked against any register. The planted traps are in
tests/test_fnx2_fortnox_payments.py with the known answer.
"""
from __future__ import annotations

import os

FLAG = "KRUSGRAPH_FORTNOX_PAYMENTS"
_ON = {"1", "true", "yes", "on"}
CARD = "fortnox"
ROLES = ("supplier",)             # the role the supplier object covers, read by concept_masters; ingest_plan has none

_COPY = ("read on 27 December 2026 in a public third-party copy of Fortnox's OpenAPI 3.0.3 document, not on Fortnox's "
         "own host, which this session could not reach")
FACTS = {
    "fx_payments": {"says": "the paths /3/suppliers/{SupplierNumber}, /3/supplierinvoices/{GivenNumber}, "
                            "/3/invoicepayments/{Number} and /3/supplierinvoicepayments/{Number}, and the field names "
                            "used here, were " + _COPY,
                    "url": "https://api.fortnox.se/apidocs", "read": "general", "unverified": True},
    "fx_payment_links": {"says": "the copy does not describe what a payment's InvoiceNumber holds; the list filter 'filter "
                                 "by invoice number' and the fields InvoiceOCR and InvoiceCustomerNumber point at the "
                                 "customer invoice. Which supplier invoice number a supplier invoice payment holds is "
                                 "not read",
                         "url": "https://api.fortnox.se/apidocs", "read": "general", "unverified": True},
}
OBJECTS = (
    {"id": "suppliers", "what": "suppliers", "covers": ["supplier"], "key": ["SupplierNumber"], "fact": "fx_payments"},
    {"id": "supplierinvoices", "what": "supplier invoices", "covers": [], "key": ["GivenNumber"],
     "payment_reference": ["OCR"], "fact": "fx_payments"},
    {"id": "invoicepayments", "what": "payments of customer invoices", "covers": ["receivable"], "key": ["Number"],
     "fact": "fx_payments"},
    {"id": "supplierinvoicepayments", "what": "payments of supplier invoices", "covers": [], "key": ["Number"],
     "fact": "fx_payments"},
)
LINKS = (
    {"from": "supplierinvoices", "to": "suppliers", "how": "SupplierNumber is the supplier's SupplierNumber",
     "fact": "fx_payments"},
    {"from": "invoicepayments", "to": "invoices", "how": "InvoiceNumber is the invoice's DocumentNumber (a whole number "
     "on the payment, text on the invoice: compared as text)", "fact": "fx_payment_links"},
    {"from": "invoices", "to": "customers", "how": "CustomerNumber is the customer's CustomerNumber", "fact": "fx_payments"},
)
TRAPS = (
    {"what": "a supplier invoice has two numbers: GivenNumber is Fortnox's own key, InvoiceNumber the supplier's",
     "fact": "fx_payments"},
    {"what": "a payment booked against the wrong invoice number still points at an invoice that exists: the link holds, "
             "and only the bank file's reference (the OCR) shows the mistake", "fact": "fx_payment_links"},
)
QUESTIONS = (
    {"ask": "Which supplier invoice number does a supplier invoice payment's InvoiceNumber hold, GivenNumber or the "
            "supplier's InvoiceNumber? Not read on Fortnox's page.", "when_role": "supplier"},
)

# The seam for the bank-file rounds: per Fortnox table, the columns that tie a document to a payment.
PAYMENT_REFERENCES = (
    {"table": "invoices", "column": "OCR", "kind": "ocr", "direction": "in", "document": "DocumentNumber"},
    {"table": "invoices", "column": "DocumentNumber", "kind": "document_number", "direction": "in",
     "document": "DocumentNumber"},
    {"table": "supplierinvoices", "column": "OCR", "kind": "ocr", "direction": "out", "document": "GivenNumber"},
    {"table": "supplierinvoices", "column": "GivenNumber", "kind": "document_number", "direction": "out",
     "document": "GivenNumber"},
    {"table": "supplierinvoices", "column": "InvoiceNumber", "kind": "supplier_invoice_number", "direction": "out",
     "document": "GivenNumber"},
    {"table": "invoicepayments", "column": "InvoiceNumber", "kind": "paid_document_number", "direction": "in",
     "document": "Number", "points_to": "invoices.DocumentNumber"},
    {"table": "invoicepayments", "column": "InvoiceOCR", "kind": "ocr", "direction": "in", "document": "Number"},
    {"table": "supplierinvoicepayments", "column": "InvoiceNumber", "kind": "paid_document_number", "direction": "out",
     "document": "Number", "points_to": None},
    {"table": "supplierinvoicepayments", "column": "InvoiceOCR", "kind": "ocr", "direction": "out", "document": "Number"},
)
# The documents reference_sql reads: (table, direction, document, invoice number, OCR, total).
DOCUMENTS = (("invoices", "in", "DocumentNumber", "DocumentNumber", "OCR", "Total"),
             ("supplierinvoices", "out", "GivenNumber", "InvoiceNumber", "OCR", "Total"))


def on(environ=None) -> bool:
    """KRUSGRAPH_FORTNOX_PAYMENTS: Fortnox's suppliers, supplier invoices and payments on its card. Read at each call."""
    return (environ if environ is not None else os.environ).get(FLAG, "").strip().lower() in _ON


# ------------------------------------------------------------------------------------------------ the card
def extend_card(card: dict) -> dict:
    """The Fortnox card with the objects, links, traps, question and facts above (a new dict; `card` is not changed)."""
    import copy
    c = copy.deepcopy(card)
    have = {o["id"] for o in c.get("objects", [])}
    for o in c.get("objects", []):
        if o["id"] == "invoices":
            o["payment_reference"] = ["OCR"]
    c["objects"] = c.get("objects", []) + [copy.deepcopy(o) for o in OBJECTS if o["id"] not in have]
    c["links"] = c.get("links", []) + [dict(x) for x in LINKS]
    c["traps"] = c.get("traps", []) + [dict(x) for x in TRAPS]
    c["questions"] = c.get("questions", []) + [dict(x) for x in QUESTIONS]
    c["facts"] = {**c.get("facts", {}), **copy.deepcopy(FACTS)}
    return c


def extend(cards: dict, environ=None) -> dict:
    """ingest_plan.cards(): as they are with the switch off; with it on, the Fortnox card extended."""
    if not on(environ) or CARD not in cards:
        return cards
    return {**cards, CARD: extend_card(cards[CARD])}


# E2E1: cross_match's facts of the Fortnox customer: with KRUSGRAPH_CARD_MASTERS on too, an accepted match re-keys the
# invoices to customer_key, so what is invoiced in Fortnox is summed per customer of the ERP. Before, only orders were.
CUSTOMER_FACTS = (("invoices", ("CustomerNumber",)),)
INVOICES = {"concept": "invoice", "amount": "Total", "currency": "Currency", "date": ("InvoiceDate",),
            "where": "docs/NORDIC-PACK.md, \"Fortnox\" (unverified): a credit note is a row with a negative Total; Total includes VAT"}


def with_facts(masters: tuple, environ=None) -> tuple:
    """card_masters' masters with Fortnox's invoices as a customer fact; as they are with the switch off."""
    if not on(environ):
        return masters
    return tuple({**m, "facts": CUSTOMER_FACTS} if m.get("card") == CARD else m for m in masters)


def packs(environ=None) -> dict:
    """E2E1: {pack: directory} of the Fortnox pack (OBJECTS' keys and LINKS as a plan reads them); empty with the switch
    off. Without it the plan drew no link from a payment to its invoice."""
    from pathlib import Path
    return {CARD: Path(__file__).with_name("gated_packs") / CARD} if on(environ) else {}


def roles(environ=None) -> tuple[str, ...]:
    """The roles a card object may cover beyond ingest_plan.ROLES: `supplier` with the switch on, none with it off."""
    return ROLES if on(environ) else ()


# ------------------------------------------------------------------------------------------------ the seam
def _fortnox_tables(s) -> dict[tuple[str, str], object]:
    """{(schema part, table name lower): table} for the tables of `s` that carry a Fortnox reference table's name."""
    names = {r["table"] for r in PAYMENT_REFERENCES}
    out = {}
    for t in s:
        part, base = (t.name.split(".", 1) if "." in t.name else (s.schema, t.name))
        if base.lower() in names:
            out[(part, base.lower())] = t
    return out


def payment_references(s) -> list[dict]:
    """The payment references present on the landed tables of `s`: one entry per PAYMENT_REFERENCES column found
    (names compared without case), with the schema, the table's own name and the column's own spelling."""
    found = _fortnox_tables(s)
    out = []
    for (part, base), t in sorted(found.items()):
        cols = {c.name.lower(): c.name for c in t.columns}
        for r in PAYMENT_REFERENCES:
            if r["table"] == base and r["column"].lower() in cols and r["document"].lower() in cols:
                out.append({**r, "schema": part, "table": t.name, "column": cols[r["column"].lower()],
                            "document": cols[r["document"].lower()]})
    return out


def reference_sql(s, d=None) -> str | None:
    """One statement over the landed customer and supplier invoices of `s`: system, schema, direction ('in' for a
    customer invoice, 'out' for a supplier invoice), table, document, invoice_number, ocr, total, all as text; a column
    that is not there is NULL. None when no invoice table with its document column has landed."""
    from .dialects import TSQL
    d = d or TSQL
    text = (lambda x: f"CAST({x} AS STRING)") if d.name == "databricks" else (lambda x: f"CAST({x} AS NVARCHAR(4000))")
    found = _fortnox_tables(s)
    parts = []
    for (part, base), t in sorted(found.items()):
        for table, direction, doc, number, ocr, total in DOCUMENTS:
            if table != base:
                continue
            cols = {c.name.lower(): c.name for c in t.columns}
            if doc.lower() not in cols:
                continue

            def col(name, cols=cols):
                return text(d.quote(cols[name.lower()])) if name.lower() in cols else "NULL"
            parts.append(d.select(f"'Fortnox' AS system, {d.literal(part)} AS schema_name, '{direction}' AS direction, "
                                  f"{d.literal(t.name)} AS table_name, {col(doc)} AS document, {col(number)} AS invoice_number, "
                                  f"{col(ocr)} AS ocr, {col(total)} AS total", f" FROM {d.table(s.schema, t.name)}"))
    return "\nUNION ALL\n".join(parts) if parts else None


# ------------------------------------------------------------------------------------------------ the demo
def demo_orgnr(e: int) -> str:
    """An invented Swedish-shaped organisation number: 9999, two digits of e, three more, then the Luhn digit."""
    from .id_checks import luhn_check_digit
    body = f"9999{e:02d}{(e * 37) % 1000:03d}"
    return f"{body}{luhn_check_digit(body)}"


DEMO_SUPPLIERS = ["Alpha Steel AB", "Bravo Packaging AB", "Charlie Chemicals AB", "Delta Logistics AB",
                  "Echo Electronics AB", "Foxtrot Plastics AB", "Golf Paper AB", "Hotel Textiles AB",
                  "India Glass AB", "Juliett Metals AB"]
DEMO_BAD_ORGNR = 4                                # the first company keyed one digit wrong: the Luhn digit fails
DEMO_SECOND = [0, 1, 2, 3, 4, 5]                  # the second company's suppliers, all also the first company's


def _bad(v: str) -> str:
    return v[:-1] + str((int(v[-1]) + 1) % 10)


def demo(customers: list[tuple]) -> tuple[dict, dict]:
    """({"fortnox": {table: (columns, types, rows)}, "fortnox2": {...}}, the known answer). `customers` are the rows of
    the demo's fortnox.customers (CustomerNumber first)."""
    from .id_checks import luhn_check_digit
    sup = []
    for e, name in enumerate(DEMO_SUPPLIERS):
        o = demo_orgnr(e)
        o = _bad(o) if e == DEMO_BAD_ORGNR else o
        sup.append((str(e + 1), name, o[:6] + "-" + o[6:]))
    sup2, sup2_e = [], []
    for i, e in enumerate(reversed(DEMO_SECOND)):          # the second company's own numbers, in its own order
        o = demo_orgnr(e)
        sup2.append((str(201 + i), DEMO_SUPPLIERS[e], [o, o[:6] + "-" + o[6:], o[:6] + " " + o[6:]][i % 3]))
        sup2_e.append(e)
    inv, inv_total = [], {}
    for i, row in enumerate(customers[:6]):
        doc = str(1001 + i)
        total = f"{(i + 1) * 1250}.00"
        inv.append((doc, row[0], doc + str(luhn_check_digit(doc)), total, f"2027-01-{10 + i:02d}"))
        inv_total[doc] = total
    # payments: 1 and 2 as they should be; 3 was meant for invoice 1004 (its amount, and in the bank file its OCR) but
    # was booked against 1003
    from decimal import Decimal
    pays = [("1", 1001, Decimal(inv_total["1001"]), "2027-01-08"), ("2", 1002, Decimal(inv_total["1002"]), "2027-01-09"),
            ("3", 1003, Decimal(inv_total["1004"]), "2027-01-12")]
    sinv = [(str(g), str(1 + (g - 1) % 3), f"F-26-{300 + g}", f"9{g:03d}" + str(luhn_check_digit(f"9{g:03d}")),
             f"{g * 900}.00") for g in range(1, 5)]
    t = {"fortnox": {
        "suppliers": (["SupplierNumber", "Name", "OrganisationNumber"], ["string"] * 3, sup),
        "invoices": (["DocumentNumber", "CustomerNumber", "OCR", "Total", "DueDate"], ["string"] * 5, inv),
        "invoicepayments": (["Number", "InvoiceNumber", "Amount", "PaymentDate"], ["string", "bigint", "decimal(18,2)", "string"],
                            pays),
        "supplierinvoices": (["GivenNumber", "SupplierNumber", "InvoiceNumber", "OCR", "Total"], ["string"] * 5, sinv)},
         "fortnox2": {"suppliers": (["SupplierNumber", "Name", "OrganisationNumber"], ["string"] * 3, sup2)}}
    truth = {"suppliers": {"fortnox": list(range(len(DEMO_SUPPLIERS))), "fortnox2": sup2_e},
             "bad_orgnr": ("fortnox", str(DEMO_BAD_ORGNR + 1)),
             "payment_meant_for": {"1": "1001", "2": "1002", "3": "1004"}}
    return t, truth
