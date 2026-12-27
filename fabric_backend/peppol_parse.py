"""2026-12-27, round PEPPOL1: Peppol BIS Billing 3.0 invoices and credit notes (UBL 2.1 XML) flattened into six
tables (docs/PEPPOL.md). Standard library only.

This file is the parser itself and a code cell of peppol.notebook_draft(): the notebook carries this text as it is, so
the code a customer runs in their own Fabric is the code the tests run. The check digits are round IDCHK1's
(fabric_backend/id_checks.py) and XL1's (fabric_backend/concept_masters.py); the notebook carries their source in the
cell before this one.

    parse(data, file_name)   -> {"kind", "tables": {table: [rows]}} for one Invoice or CreditNote
    merge(results)           -> the six tables over many files, each party and item once
    endpoint_check(scheme, value) -> (status, column): how an EndpointID is read under M1

The tables (keys in brackets; gated_packs/peppol_bis3 gives them their keys and links):
    PEPPOL_INVOICE       [SELLER_ENDPOINT_SCHEME, SELLER_ENDPOINT_ID, INVOICE_ID]            the document (Invoice or CreditNote)
    PEPPOL_INVOICE_LINE  [SELLER_ENDPOINT_SCHEME, SELLER_ENDPOINT_ID, INVOICE_ID, LINE_ID]   an InvoiceLine or CreditNoteLine
    PEPPOL_VAT           [SELLER_ENDPOINT_SCHEME, SELLER_ENDPOINT_ID, INVOICE_ID, VAT_NO]    a VAT breakdown (TaxSubtotal)
    PEPPOL_SELLER        [ENDPOINT_SCHEME, ENDPOINT_ID]                                      the seller, by its electronic address
    PEPPOL_BUYER         [ENDPOINT_SCHEME, ENDPOINT_ID]                                      the buyer, by its electronic address
    PEPPOL_ITEM          [SELLER_ENDPOINT_SCHEME, SELLER_ENDPOINT_ID, ITEM_REF]              an item a seller invoices

Only the paths of the BIS syntax that docs/PEPPOL.md lists (each with its business term, BT-n, read in OpenPeppol's
repository at a commit) are read; anything else in a file is left alone. Nothing is guessed: an element that is not
there is None.

XML is read by round BANK1's safe reading (bank_parse.safe_root: the standard library's ElementTree after a check that
refuses a document type declaration or an entity declaration anywhere in the file, so no DTD and no external or
internal entity is read). Before it, this file decodes a UTF-16 or UTF-32 file and looks for the same declarations in
the text, which a check on the bytes alone does not see. No network is opened.
"""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from xml.etree import ElementTree as ET

VERSION = "PEPPOL1-1 (27 December 2026)"
MAX_BYTES = 20_000_000

UBL_INVOICE = "urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
UBL_CREDIT_NOTE = "urn:oasis:names:specification:ubl:schema:xsd:CreditNote-2"
CAC = "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
CBC = "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"
BIS3 = "urn:fdc:peppol.eu:2017:poacc:billing:3.0"       # in CustomizationID (BT-24) of a BIS Billing 3.0 document

# The EAS codes (the schemeID of an EndpointID, BT-34 and BT-49) this parser reads, and the shape Peppol's own
# validation asks of each (PEPPOL-COMMON-R049, R041, R040). Every other code is a finding, never a link.
SCHEMES = {
    "0007": ("ORGNR", 10, "Swedish organisation number"),
    "0192": ("ORGNR", 9, "Norwegian organisation number"),
    "0088": ("GLN", 13, "Global Location Number"),
}
GTIN_SCHEME = "0160"                                    # ICD 0160, GTIN, the schemeID of StandardItemIdentification

TABLES = {
    "PEPPOL_INVOICE": ["SELLER_ENDPOINT_SCHEME", "SELLER_ENDPOINT_ID", "INVOICE_ID", "DOCUMENT_KIND", "TYPE_CODE",
                       "SIGN", "CUSTOMIZATION_ID", "ISSUE_DATE", "DUE_DATE", "CURRENCY", "TAX_CURRENCY",
                       "BUYER_ENDPOINT_SCHEME", "BUYER_ENDPOINT_ID", "BUYER_REFERENCE", "ORDER_REFERENCE",
                       "SALES_ORDER_REFERENCE", "PRECEDING_INVOICE_ID", "PRECEDING_INVOICE_COUNT", "PAYMENT_MEANS_CODE",
                       "PAYMENT_ID", "PAYMENT_MEANS_COUNT", "LINE_EXTENSION_AMOUNT", "TAX_EXCLUSIVE_AMOUNT",
                       "TAX_AMOUNT", "TAX_INCLUSIVE_AMOUNT", "PAYABLE_AMOUNT", "FILE_NAME"],
    "PEPPOL_INVOICE_LINE": ["SELLER_ENDPOINT_SCHEME", "SELLER_ENDPOINT_ID", "INVOICE_ID", "LINE_ID", "DOCUMENT_KIND",
                            "QUANTITY", "UNIT_CODE", "LINE_EXTENSION_AMOUNT", "CURRENCY", "ORDER_LINE_REFERENCE",
                            "ITEM_NAME", "ITEM_REF", "SELLERS_ITEM_CODE", "STANDARD_ITEM_IDENTIFIER",
                            "STANDARD_ITEM_SCHEME", "GTIN", "VAT_CATEGORY", "VAT_RATE"],
    "PEPPOL_VAT": ["SELLER_ENDPOINT_SCHEME", "SELLER_ENDPOINT_ID", "INVOICE_ID", "VAT_NO", "VAT_CATEGORY", "VAT_RATE",
                   "TAXABLE_AMOUNT", "TAX_AMOUNT", "CURRENCY", "EXEMPTION_REASON_CODE"],
    "PEPPOL_SELLER": ["ENDPOINT_SCHEME", "ENDPOINT_ID", "ENDPOINT_CHECK", "NAME", "TRADING_NAME", "VAT_ID", "ORGNR",
                      "GLN", "LEGAL_REGISTRATION", "LEGAL_REGISTRATION_SCHEME"],
    "PEPPOL_BUYER": ["ENDPOINT_SCHEME", "ENDPOINT_ID", "ENDPOINT_CHECK", "NAME", "TRADING_NAME", "VAT_ID", "ORGNR",
                     "GLN", "LEGAL_REGISTRATION", "LEGAL_REGISTRATION_SCHEME"],
    "PEPPOL_ITEM": ["SELLER_ENDPOINT_SCHEME", "SELLER_ENDPOINT_ID", "ITEM_REF", "SELLERS_ITEM_CODE", "GTIN",
                    "STANDARD_ITEM_IDENTIFIER", "STANDARD_ITEM_SCHEME", "NAME"],
}
INTEGER_COLUMNS = frozenset({"SIGN", "PRECEDING_INVOICE_COUNT", "PAYMENT_MEANS_COUNT", "VAT_NO"})
DECIMAL_COLUMNS = frozenset({"QUANTITY", "LINE_EXTENSION_AMOUNT", "TAX_EXCLUSIVE_AMOUNT", "TAX_AMOUNT",
                             "TAX_INCLUSIVE_AMOUNT", "PAYABLE_AMOUNT", "TAXABLE_AMOUNT", "VAT_RATE"})
_REFUSE_TEXT = re.compile(r"<!\s*(DOCTYPE|ENTITY)", re.IGNORECASE)

try:                                    # the check digits are IDCHK1's and XL1's (fabric_backend/id_checks.py)
    from fabric_backend.id_checks import gln_valid as _gln, no_orgnr_valid as _no, se_orgnr_valid as _se
except ImportError:                     # in the notebook draft the cell before this one carries their source
    _se, _no, _gln = globals()["se_orgnr_valid"], globals()["no_orgnr_valid"], globals()["gln_valid"]
_CHECK = {"0007": _se, "0192": _no, "0088": _gln}
try:                                    # the safe XML reading is round BANK1's (fabric_backend/bank_parse.py)
    from fabric_backend import bank_parse as _bank
except ImportError:                     # in the notebook draft the cell before this one carries bank_safe_root
    _bank = None


class Refused(ValueError):
    """A file the parser will not read, and why (a DOCTYPE, an ENTITY, not UBL Invoice or CreditNote, too large)."""


def empty() -> dict[str, list[dict]]:
    return {t: [] for t in TABLES}


def _row(table: str, **values) -> dict:
    return {c: values.get(c) for c in TABLES[table]}


def _decimal(text):
    if text is None or not str(text).strip():
        return None
    try:
        return Decimal(str(text).strip())
    except InvalidOperation:
        return None


def endpoint_check(scheme, value) -> tuple[str, str | None]:
    """(status, column) of an EndpointID: `passed` and the column it is written to (ORGNR or GLN) when its scheme is
    0007, 0192 or 0088, its shape is the one Peppol's validation asks for and its check digit holds; `failed` (the
    check digit), `shape` (not the scheme's number of digits), `unknown_scheme` (any other schemeID) or `missing`
    (no value), each with no column: such a value is a finding and never a link."""
    v = (value or "").strip()
    s = (scheme or "").strip()
    if not v:
        return "missing", None
    if s not in SCHEMES:
        return "unknown_scheme", None
    column, n, _ = SCHEMES[s]
    if not (len(v) == n and v.isdigit()):
        return "shape", None
    return ("passed", column) if _CHECK[s](v) else ("failed", None)


# ------------------------------------------------------------------ XML --------------------------------------------
def _decode_for_check(data: bytes) -> str:
    """The file as text, only to look for a DOCTYPE or ENTITY: UTF-32 and UTF-16 by their byte order mark, else UTF-8
    with errors replaced (ElementTree reads the declared encoding itself)."""
    for bom, enc in ((b"\x00\x00\xfe\xff", "utf-32-be"), (b"\xff\xfe\x00\x00", "utf-32-le"),
                     (b"\xfe\xff", "utf-16-be"), (b"\xff\xfe", "utf-16-le")):
        if data.startswith(bom):
            return data.decode(enc, errors="replace")
    if data[:4] in (b"\x00<\x00?", b"<\x00?\x00"):          # UTF-16 without a byte order mark
        return data.decode("utf-16-be" if data[0] == 0 else "utf-16-le", errors="replace")
    return data.decode("utf-8", errors="replace")


def safe_root(data: bytes):
    """The root element of an XML file, or Refused: a DOCTYPE or ENTITY declaration anywhere (in UTF-8, UTF-16 or
    UTF-32), more than MAX_BYTES, or not well formed. The parsing itself is bank_parse.safe_root (round BANK1)."""
    if not isinstance(data, (bytes, bytearray)):
        raise Refused("not bytes")
    if len(data) > MAX_BYTES:
        raise Refused(f"larger than {MAX_BYTES} bytes")
    if _REFUSE_TEXT.search(_decode_for_check(bytes(data))):
        raise Refused("a DOCTYPE or ENTITY declaration: refused (no DTD and no entities are read)")
    if _bank is None:
        return globals()["bank_safe_root"](bytes(data))
    try:
        return _bank.safe_root(bytes(data))
    except _bank.Refused as e:
        raise Refused(str(e)) from None


def _q(ns: str, name: str) -> str:
    return f"{{{ns}}}{name}"


def _path(el, *steps):
    """The first element down a path of (namespace, name) steps written 'cac:Party' or 'cbc:ID'; None when absent."""
    for step in steps:
        if el is None:
            return None
        prefix, name = step.split(":")
        el = el.find(_q(CAC if prefix == "cac" else CBC, name))
    return el


def _all(el, step: str) -> list:
    if el is None:
        return []
    prefix, name = step.split(":")
    return el.findall(_q(CAC if prefix == "cac" else CBC, name))


def _text(el, *steps):
    e = _path(el, *steps)
    if e is None or e.text is None:
        return None
    t = e.text.strip()
    return t or None


def _attr(el, attr: str, *steps):
    e = _path(el, *steps)
    v = e.get(attr) if e is not None else None
    return v.strip() if v is not None and v.strip() else None


def _party(party_el, table: str) -> dict:
    """A seller or buyer (cac:AccountingSupplierParty or cac:AccountingCustomerParty) as a row of its table."""
    p = _path(party_el, "cac:Party")
    scheme, value = _attr(p, "schemeID", "cbc:EndpointID"), _text(p, "cbc:EndpointID")
    status, column = endpoint_check(scheme, value)
    return _row(table, ENDPOINT_SCHEME=scheme, ENDPOINT_ID=value, ENDPOINT_CHECK=status,
                NAME=_text(p, "cac:PartyLegalEntity", "cbc:RegistrationName"),                       # BT-27, BT-44
                TRADING_NAME=_text(p, "cac:PartyName", "cbc:Name"),                                  # BT-28, BT-45
                VAT_ID=_text(p, "cac:PartyTaxScheme", "cbc:CompanyID"),                              # BT-31, BT-48
                ORGNR=value if column == "ORGNR" else None, GLN=value if column == "GLN" else None,
                LEGAL_REGISTRATION=_text(p, "cac:PartyLegalEntity", "cbc:CompanyID"),                # BT-30, BT-47
                LEGAL_REGISTRATION_SCHEME=_attr(p, "schemeID", "cac:PartyLegalEntity", "cbc:CompanyID"))


def parse(data: bytes, file_name: str = "") -> dict:
    """One UBL Invoice or CreditNote (Peppol BIS Billing 3.0) as rows of the six tables. Refused for a DOCTYPE or
    ENTITY, for XML that is not well formed and for any other root element."""
    root = safe_root(data)
    if root.tag == _q(UBL_INVOICE, "Invoice"):
        kind, type_tag, line_tag, qty_tag = "invoice", "cbc:InvoiceTypeCode", "cac:InvoiceLine", "cbc:InvoicedQuantity"
    elif root.tag == _q(UBL_CREDIT_NOTE, "CreditNote"):
        kind, type_tag, line_tag, qty_tag = "credit_note", "cbc:CreditNoteTypeCode", "cac:CreditNoteLine", "cbc:CreditedQuantity"
    else:
        raise Refused("not a UBL Invoice or CreditNote")
    out = empty()
    seller = _party(_path(root, "cac:AccountingSupplierParty"), "PEPPOL_SELLER")
    buyer = _party(_path(root, "cac:AccountingCustomerParty"), "PEPPOL_BUYER")
    out["PEPPOL_SELLER"].append(seller)
    out["PEPPOL_BUYER"].append(buyer)
    key = {"SELLER_ENDPOINT_SCHEME": seller["ENDPOINT_SCHEME"], "SELLER_ENDPOINT_ID": seller["ENDPOINT_ID"]}
    invoice_id = _text(root, "cbc:ID")                                                               # BT-1
    currency = _text(root, "cbc:DocumentCurrencyCode")                                               # BT-5
    means = _all(root, "cac:PaymentMeans")                                                           # BG-16, 0..n
    preceding = _all(root, "cac:BillingReference")                                                   # BG-3, 0..n
    totals = _all(root, "cac:TaxTotal")                                                              # 1..2
    in_currency = [t for t in totals if _attr(t, "currencyID", "cbc:TaxAmount") in (currency, None)]
    main_total = (in_currency or totals or [None])[0]
    due = _text(root, "cbc:DueDate") if kind == "invoice" else _text(means[0], "cbc:PaymentDueDate") if means else None
    money = _path(root, "cac:LegalMonetaryTotal")                                                    # BG-22
    out["PEPPOL_INVOICE"].append(_row(
        "PEPPOL_INVOICE", **key, INVOICE_ID=invoice_id, DOCUMENT_KIND=kind, TYPE_CODE=_text(root, type_tag),   # BT-3
        SIGN=1 if kind == "invoice" else -1, CUSTOMIZATION_ID=_text(root, "cbc:CustomizationID"),    # BT-24
        ISSUE_DATE=_text(root, "cbc:IssueDate"), DUE_DATE=due,                                       # BT-2, BT-9
        CURRENCY=currency, TAX_CURRENCY=_text(root, "cbc:TaxCurrencyCode"),                          # BT-6
        BUYER_ENDPOINT_SCHEME=buyer["ENDPOINT_SCHEME"], BUYER_ENDPOINT_ID=buyer["ENDPOINT_ID"],
        BUYER_REFERENCE=_text(root, "cbc:BuyerReference"),                                           # BT-10
        ORDER_REFERENCE=_text(root, "cac:OrderReference", "cbc:ID"),                                 # BT-13
        SALES_ORDER_REFERENCE=_text(root, "cac:OrderReference", "cbc:SalesOrderID"),                 # BT-14
        PRECEDING_INVOICE_ID=_text(preceding[0], "cac:InvoiceDocumentReference", "cbc:ID") if preceding else None,  # BT-25
        PRECEDING_INVOICE_COUNT=len(preceding),
        PAYMENT_MEANS_CODE=_text(means[0], "cbc:PaymentMeansCode") if means else None,               # BT-81
        PAYMENT_ID=_text(means[0], "cbc:PaymentID") if means else None,                              # BT-83
        PAYMENT_MEANS_COUNT=len(means),
        LINE_EXTENSION_AMOUNT=_decimal(_text(money, "cbc:LineExtensionAmount")),                     # BT-106
        TAX_EXCLUSIVE_AMOUNT=_decimal(_text(money, "cbc:TaxExclusiveAmount")),                       # BT-109
        TAX_AMOUNT=_decimal(_text(main_total, "cbc:TaxAmount")),                                     # BT-110
        TAX_INCLUSIVE_AMOUNT=_decimal(_text(money, "cbc:TaxInclusiveAmount")),                       # BT-112
        PAYABLE_AMOUNT=_decimal(_text(money, "cbc:PayableAmount")),                                  # BT-115
        FILE_NAME=file_name or None))
    for n, sub in enumerate(_all(main_total, "cac:TaxSubtotal"), 1):                                 # BG-23
        out["PEPPOL_VAT"].append(_row(
            "PEPPOL_VAT", **key, INVOICE_ID=invoice_id, VAT_NO=n,
            VAT_CATEGORY=_text(sub, "cac:TaxCategory", "cbc:ID"), VAT_RATE=_decimal(_text(sub, "cac:TaxCategory", "cbc:Percent")),
            TAXABLE_AMOUNT=_decimal(_text(sub, "cbc:TaxableAmount")), TAX_AMOUNT=_decimal(_text(sub, "cbc:TaxAmount")),
            CURRENCY=_attr(sub, "currencyID", "cbc:TaxAmount"),
            EXEMPTION_REASON_CODE=_text(sub, "cac:TaxCategory", "cbc:TaxExemptionReasonCode")))      # BT-118-121
    items: dict = {}
    for line in _all(root, line_tag):                                                                # BG-25
        item = _path(line, "cac:Item")                                                               # BG-31
        code = _text(item, "cac:SellersItemIdentification", "cbc:ID")                                # BT-155
        std = _text(item, "cac:StandardItemIdentification", "cbc:ID")                                # BT-157
        std_scheme = _attr(item, "schemeID", "cac:StandardItemIdentification", "cbc:ID")
        gtin = std if std_scheme == GTIN_SCHEME else None
        ref = code if code else (f"GTIN {gtin}" if gtin else None)
        name = _text(item, "cbc:Name")                                                               # BT-153
        out["PEPPOL_INVOICE_LINE"].append(_row(
            "PEPPOL_INVOICE_LINE", **key, INVOICE_ID=invoice_id, LINE_ID=_text(line, "cbc:ID"),       # BT-126
            DOCUMENT_KIND=kind, QUANTITY=_decimal(_text(line, qty_tag)), UNIT_CODE=_attr(line, "unitCode", qty_tag),  # BT-129, 130
            LINE_EXTENSION_AMOUNT=_decimal(_text(line, "cbc:LineExtensionAmount")),                  # BT-131
            CURRENCY=_attr(line, "currencyID", "cbc:LineExtensionAmount"),
            ORDER_LINE_REFERENCE=_text(line, "cac:OrderLineReference", "cbc:LineID"),                # BT-132
            ITEM_NAME=name, ITEM_REF=ref, SELLERS_ITEM_CODE=code, STANDARD_ITEM_IDENTIFIER=std,
            STANDARD_ITEM_SCHEME=std_scheme, GTIN=gtin,
            VAT_CATEGORY=_text(item, "cac:ClassifiedTaxCategory", "cbc:ID"),                         # BT-151
            VAT_RATE=_decimal(_text(item, "cac:ClassifiedTaxCategory", "cbc:Percent"))))             # BT-152
        if ref is not None and ref not in items:
            items[ref] = _row("PEPPOL_ITEM", **key, ITEM_REF=ref, SELLERS_ITEM_CODE=code, GTIN=gtin,
                              STANDARD_ITEM_IDENTIFIER=std, STANDARD_ITEM_SCHEME=std_scheme, NAME=name)
    out["PEPPOL_ITEM"] = list(items.values())
    return {"kind": kind, "tables": out}


def merge(results: list[dict]) -> dict[str, list[dict]]:
    """The six tables over many parsed files. A party (by scheme and endpoint) and an item (by seller and ITEM_REF)
    appear once, as first read; every document, line and VAT row is kept, so a file read twice shows as a repeated
    key that validate_plan counts."""
    out = empty()
    seen: dict[str, set] = {"PEPPOL_SELLER": set(), "PEPPOL_BUYER": set(), "PEPPOL_ITEM": set()}
    keys = {"PEPPOL_SELLER": ("ENDPOINT_SCHEME", "ENDPOINT_ID"), "PEPPOL_BUYER": ("ENDPOINT_SCHEME", "ENDPOINT_ID"),
            "PEPPOL_ITEM": ("SELLER_ENDPOINT_SCHEME", "SELLER_ENDPOINT_ID", "ITEM_REF")}
    for r in results:
        for table, rows in r["tables"].items():
            for row in rows:
                if table in seen:
                    k = tuple(row[c] for c in keys[table])
                    if k in seen[table]:
                        continue
                    seen[table].add(k)
                out[table].append(row)
    return out
