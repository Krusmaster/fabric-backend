"""2026-12-27, round PEPPOL1: Peppol BIS Billing 3.0 e-invoices (UBL Invoice and CreditNote XML) as a source
(docs/PEPPOL.md).

Behind the operator switch KRUSGRAPH_PEPPOL (off by default). Off, nothing here is read: no source card, no pack, no
master, no document header, and every answer is the same as without this module.

On, the switch adds:
- the source card `peppol_bis3` (sources/peppol), read by ingest_plan with the routes file: the XML files the customer's
  e-invoicing service or ERP saves are put in OneLake (I2 shortcut, I8 upload) or read by Dataflow Gen2's XML connector
  (I6), and the plan carries the notebook draft;
- the pack `peppol_bis3` (gated_packs/peppol_bis3) over the six flattened tables: keys (a document is the seller's
  electronic address and the invoice number; a line is the document and the line id), relationships and amounts;
- three masters for cross_match: PEPPOL_BUYER as a customer master; with KRUSGRAPH_CONCEPT_MASTERS (XL1) also on,
  PEPPOL_SELLER as a supplier master and PEPPOL_ITEM as a product master. Their M1 identifiers are the EndpointID read
  by its scheme (0007 and 0192 into ORGNR, 0088 into GLN, each only when the check digit holds, by id_checks) and the
  item's GTIN (StandardItemIdentification with scheme 0160, checked by XL1's gtin_steps in the count). An unknown
  scheme is a finding, never a link;
- PEPPOL_INVOICE as a document header for document_links (concept invoice, number INVOICE_ID within the seller);
- reference_fields(): the seam for round PAYREF1 (PaymentID, the OCR number) and for the purchase-order chain
  (OrderReference). No matching is built here.

    flatten(files)               -> the six tables of {file name: bytes}, with the files refused and why
    findings(tables)             -> rules EI1-EI6 on the rows (endpoint, GTIN, credit note, repeated key, sums, BIS 3)
    reference_fields()           -> the reference columns, for PAYREF1 and the purchase-order chain
    notebook_draft(...)          -> the notebook source (Fabric's notebook-content.py form); nothing is created
    demo() / demo_tables()       -> synthetic invoices with planted traps, flattened, checked, and as SQLite schemas

Krusgraph reads files the customer already has. It does not send or receive e-invoices.
"""
from __future__ import annotations

import json
import os
from decimal import Decimal
from pathlib import Path

from . import peppol_parse

SWITCH = "KRUSGRAPH_PEPPOL"
_ON = {"1", "true", "yes", "on"}
VERSION = peppol_parse.VERSION
CARDS = Path(__file__).with_name("sources") / "peppol"
PACKS = Path(__file__).with_name("gated_packs")
PACK = "peppol_bis3"
SYSTEM = "Peppol"
WORDS = ("peppol",)

# cross_match's masters (MASTERS' form). The endpoint is Peppol's address of the party, which no other system holds as
# its own number (number_is_row_id, as HubSpot's hs_object_id): only the identifiers (ORGNR, GLN, VAT_ID) and the name
# are compared, never the endpoint itself as a customer number.
BUYER = {"system": SYSTEM, "name": SYSTEM, "words": WORDS, "table": "PEPPOL_BUYER", "key": ("ENDPOINT_SCHEME", "ENDPOINT_ID"),
         "number": "ENDPOINT_ID", "name_column": "NAME", "domain": (), "facts": (), "lines": (),
         "require": ("ENDPOINT_CHECK",), "number_is_row_id": True}
SELLER = {**BUYER, "table": "PEPPOL_SELLER"}
ITEM = {"system": SYSTEM, "name": SYSTEM, "words": WORDS, "table": "PEPPOL_ITEM",
        "key": ("SELLER_ENDPOINT_SCHEME", "SELLER_ENDPOINT_ID", "ITEM_REF"), "number": "ITEM_REF", "name_column": "NAME",
        "domain": (), "require": ("GTIN",), "number_is_row_id": True}
DOCUMENT = {"system": "peppol", "name": SYSTEM, "words": WORDS, "kind": "einvoice", "table": "PEPPOL_INVOICE",
            "key": ("SELLER_ENDPOINT_SCHEME", "SELLER_ENDPOINT_ID", "INVOICE_ID"), "number": "INVOICE_ID",
            "company": "SELLER_ENDPOINT_ID", "concept": "invoice"}

RULES = {
    "EI1": "an EndpointID that is not an organisation number or GLN Krusgraph reads (scheme, shape or check digit)",
    "EI2": "a GTIN whose GS1 check digit fails",
    "EI3": "a credit note whose preceding invoice is not among the documents read",
    "EI4": "a document key (seller and number) read more than once",
    "EI5": "a document whose sum of line amounts is not its LineExtensionAmount (BT-106)",
    "EI6": "a document whose CustomizationID does not name BIS Billing 3.0",
}


def on(environ=None) -> bool:
    """KRUSGRAPH_PEPPOL: Peppol BIS Billing 3.0 files as a source. Read at each call."""
    return (environ if environ is not None else os.environ).get(SWITCH, "").strip().lower() in _ON


def cards(environ=None) -> dict[str, dict]:
    """{card id: card} of the Peppol card; empty with the switch off."""
    if not on(environ):
        return {}
    out = {}
    for p in sorted(CARDS.glob("*.json")):
        data = json.loads(p.read_text(encoding="utf-8"))
        out[data["card"]] = data
    return out


def packs(environ=None) -> dict[str, Path]:
    """{pack: directory} of the Peppol pack; empty with the switch off."""
    return {PACK: PACKS / PACK} if on(environ) else {}


def extend_masters(masters: tuple, environ=None) -> tuple:
    """cross_match's customer masters with Peppol's buyers added; as they are (the same object) with the switch off."""
    return masters + (BUYER,) if on(environ) else masters


def concept_masters(concept: str, environ=None) -> tuple:
    """XL1's masters of a concept that Peppol adds: the sellers as suppliers, the items as products; none off."""
    if not on(environ):
        return ()
    return {"supplier": (SELLER,), "product": (ITEM,)}.get(concept, ())


def own_company(s, sides: dict, execute, d) -> tuple[dict, list[str]]:
    """E2E1: cross_match's sides without the company that owns the files, and what was left out, in words. Files a company
    receives have many sellers and one buyer, itself; files it sends have one seller, itself. Read as a customer (or a
    supplier) that one row gave a finding of 0 % against every other system. Counted, never guessed: a side is left
    out only when it is one row and the other party more than one. Everything as it is with the switch off."""
    if not on():
        return sides, []
    out, said = dict(sides), []
    for schema, v in sides.items():
        mine = v["table"].split(".", 1)[-1].upper()
        other = {"PEPPOL_BUYER": "PEPPOL_SELLER", "PEPPOL_SELLER": "PEPPOL_BUYER"}.get(mine)
        there = next((t.name for t in s if other and t.name.upper() == f"{schema}.{other}".upper()), None)
        if there is None:
            continue
        try:
            n = [int(next(iter(execute(f"SELECT {d.count}(*) AS n FROM {d.table('+', t)}")))["n"]) for t in (v["table"], there)]
        except Exception:                                              # noqa: BLE001 - not counted: the side stays
            continue
        if n[0] == 1 and n[1] > 1:
            del out[schema]
            said.append("The Peppol files name one buyer, your own company, so they hold no customers." if other == "PEPPOL_SELLER"
                        else "The Peppol files name one seller, your own company, so they hold no suppliers.")
    return out, said


# E2E1: what a sum over the document and its lines is multiplied by, and the columns that are no amount to add up.
_NOT_SUMMED = {"SIGN", "PRECEDING_INVOICE_COUNT", "PAYMENT_MEANS_COUNT", "VAT_RATE"}
_CREDITS = "A credit note's amounts are positive in the file, so they are multiplied by -1 here."


def signed_measures(chosen, measures: list[dict]) -> list[dict]:
    """The model's suggested sums with credit notes taken away instead of added (the pack's trap credit_note_sign): over
    PEPPOL_INVOICE by its SIGN, over PEPPOL_INVOICE_LINE by its DOCUMENT_KIND. PEPPOL_VAT carries neither, so its sums are
    left out (the document's TAX_AMOUNT is there). No sum of SIGN, of a count of references or of a VAT rate. As they are
    with the switch off, and without a Peppol table."""
    if not on():
        return measures
    from .semantic_model import _dax_column, _dax_table
    by = {}
    for t in chosen:
        bare = next((b for b in ("PEPPOL_INVOICE_LINE", "PEPPOL_INVOICE", "PEPPOL_VAT") if t.name.upper().endswith(b)), None)
        cols = {c.upper(): c for c in t.column_names}
        if bare == "PEPPOL_INVOICE" and "SIGN" in cols:
            by[t.name] = f"{_dax_table(t.name)}[{_dax_column(cols['SIGN'])}]"
        elif bare == "PEPPOL_INVOICE_LINE" and "DOCUMENT_KIND" in cols:
            by[t.name] = f"IF({_dax_table(t.name)}[{_dax_column(cols['DOCUMENT_KIND'])}] = \"credit_note\", -1, 1)"
        elif bare == "PEPPOL_VAT":
            by[t.name] = None
    out = []
    for m in measures:
        c = m.get("column")
        if m["table"] not in by or not c:
            out.append(m)
            continue
        if by[m["table"]] is None or c.upper() in _NOT_SUMMED:
            continue
        ref = f"{_dax_table(m['table'])}[{_dax_column(c)}]"
        out.append({**m, "expression": m["expression"].replace(f"SUM({ref})", f"SUMX({_dax_table(m['table'])}, {ref} * {by[m['table']]})"),
                    "why": f"{m['why']}. {_CREDITS}"})
    return out


def extend_documents(documents: tuple, environ=None) -> tuple:
    """document_links' headers with PEPPOL_INVOICE added; as they are with the switch off."""
    return documents + (DOCUMENT,) if on(environ) else documents


def reference_fields() -> list[dict]:
    """The seam for round PAYREF1 and the purchase-order chain: the columns that hold another party's reference. Each
    names its business term; what they are matched with, and how, is not decided here."""
    return [
        {"table": "PEPPOL_INVOICE", "column": "PAYMENT_ID", "business_term": "BT-83", "what": "remittance information: "
         "the payment reference the buyer is to give (an OCR number in Sweden, a KID in Norway)", "for": "PAYREF1",
         "key": list(DOCUMENT["key"])},
        {"table": "PEPPOL_INVOICE", "column": "ORDER_REFERENCE", "business_term": "BT-13", "what": "the buyer's "
         "purchase order number", "for": "purchase order to supplier invoice", "key": list(DOCUMENT["key"])},
        {"table": "PEPPOL_INVOICE_LINE", "column": "ORDER_LINE_REFERENCE", "business_term": "BT-132", "what": "the "
         "buyer's purchase order line", "for": "purchase order to supplier invoice",
         "key": list(DOCUMENT["key"]) + ["LINE_ID"]},
    ]


def references(tables: dict[str, list[dict]]) -> list[dict]:
    """The reference values of the documents, one row per document with a PaymentID or an OrderReference, for PAYREF1
    to read. Nothing is matched."""
    out = []
    for d in tables.get("PEPPOL_INVOICE", []):
        if d["PAYMENT_ID"] or d["ORDER_REFERENCE"]:
            out.append({**{k: d[k] for k in DOCUMENT["key"]}, "DOCUMENT_KIND": d["DOCUMENT_KIND"],
                        "PAYMENT_ID": d["PAYMENT_ID"], "ORDER_REFERENCE": d["ORDER_REFERENCE"],
                        "PAYABLE_AMOUNT": d["PAYABLE_AMOUNT"], "CURRENCY": d["CURRENCY"]})
    return out


# ------------------------------------------------------------------ flattening and findings -------------------------
def flatten(files: dict[str, bytes]) -> dict:
    """{tables, read, refused}: the six tables over the files that parse, and [file, why] for each refused one."""
    results, refused = [], []
    for name in sorted(files):
        try:
            results.append(peppol_parse.parse(files[name], name))
        except peppol_parse.Refused as e:
            refused.append([name, str(e)])
    return {"tables": peppol_parse.merge(results), "read": len(results), "refused": refused}


def _doc(row: dict) -> str:
    return f"{row['SELLER_ENDPOINT_SCHEME']}:{row['SELLER_ENDPOINT_ID']} {row['INVOICE_ID']}"


def findings(tables: dict[str, list[dict]]) -> list[dict]:
    """The findings on the flattened rows, by rules EI1-EI6 (RULES), in that order. A finding is never a link."""
    from .concept_masters import gtin_valid
    out = []
    for table in ("PEPPOL_SELLER", "PEPPOL_BUYER"):
        for p in tables.get(table, []):
            if p["ENDPOINT_CHECK"] != "passed":
                out.append({"rule": "EI1", "table": table, "scheme": p["ENDPOINT_SCHEME"], "value": p["ENDPOINT_ID"],
                            "status": p["ENDPOINT_CHECK"], "what": RULES["EI1"]})
    for line in tables.get("PEPPOL_INVOICE_LINE", []):
        if line["GTIN"] is not None and not gtin_valid(line["GTIN"]):
            out.append({"rule": "EI2", "table": "PEPPOL_INVOICE_LINE", "document": _doc(line), "line": line["LINE_ID"],
                        "value": line["GTIN"], "what": RULES["EI2"]})
    docs = tables.get("PEPPOL_INVOICE", [])
    have = {(d["SELLER_ENDPOINT_SCHEME"], d["SELLER_ENDPOINT_ID"], d["INVOICE_ID"]) for d in docs}
    for d in docs:
        if d["DOCUMENT_KIND"] == "credit_note" and d["PRECEDING_INVOICE_ID"] and \
                (d["SELLER_ENDPOINT_SCHEME"], d["SELLER_ENDPOINT_ID"], d["PRECEDING_INVOICE_ID"]) not in have:
            out.append({"rule": "EI3", "table": "PEPPOL_INVOICE", "document": _doc(d),
                        "preceding": d["PRECEDING_INVOICE_ID"], "what": RULES["EI3"]})
    seen: dict = {}
    for d in docs:
        k = (d["SELLER_ENDPOINT_SCHEME"], d["SELLER_ENDPOINT_ID"], d["INVOICE_ID"])
        seen[k] = seen.get(k, 0) + 1
    for k, n in sorted(seen.items(), key=lambda kv: tuple(str(x) for x in kv[0])):
        if n > 1:
            out.append({"rule": "EI4", "table": "PEPPOL_INVOICE", "document": f"{k[0]}:{k[1]} {k[2]}", "times": n,
                        "what": RULES["EI4"]})
    lines: dict = {}
    for line in tables.get("PEPPOL_INVOICE_LINE", []):
        k = (line["SELLER_ENDPOINT_SCHEME"], line["SELLER_ENDPOINT_ID"], line["INVOICE_ID"])
        lines[k] = lines.get(k, Decimal(0)) + (line["LINE_EXTENSION_AMOUNT"] or Decimal(0))
    for d in docs:
        k = (d["SELLER_ENDPOINT_SCHEME"], d["SELLER_ENDPOINT_ID"], d["INVOICE_ID"])
        if d["LINE_EXTENSION_AMOUNT"] is not None and lines.get(k, Decimal(0)) != d["LINE_EXTENSION_AMOUNT"]:
            out.append({"rule": "EI5", "table": "PEPPOL_INVOICE", "document": _doc(d), "lines": str(lines.get(k, 0)),
                        "stated": str(d["LINE_EXTENSION_AMOUNT"]), "what": RULES["EI5"]})
    for d in docs:
        if peppol_parse.BIS3 not in (d["CUSTOMIZATION_ID"] or ""):
            out.append({"rule": "EI6", "table": "PEPPOL_INVOICE", "document": _doc(d), "value": d["CUSTOMIZATION_ID"],
                        "what": RULES["EI6"]})
    return out


# ------------------------------------------------------------------ the notebook draft ------------------------------
def _check_source() -> str:
    """The source of the check digits the parser uses (id_checks and concept_masters) and of round BANK1's safe XML
    reading (bank_parse.safe_root, as bank_safe_root), for the notebook's own cell, so neither is written twice.
    gln_valid's import of gtin_check_digit is the cell itself; bank_safe_root raises the parser's Refused."""
    import inspect

    from . import concept_masters, id_checks
    gln = inspect.getsource(id_checks.gln_valid).replace("    from .concept_masters import gtin_check_digit\n", "")
    parts = [f"DIGITS = {id_checks.DIGITS!r}\nNO_WEIGHTS = {id_checks.NO_WEIGHTS!r}\n"]
    parts += [inspect.getsource(f) for f in (id_checks.clean, id_checks._digits, id_checks.luhn_valid,
                                             id_checks.se_orgnr, id_checks.se_orgnr_valid,
                                             id_checks.no_orgnr_check_digit, id_checks.no_orgnr_valid,
                                             concept_masters.gtin_check_digit)]
    from . import bank_parse
    bank = inspect.getsource(bank_parse._decoded) + "\n\n" + inspect.getsource(bank_parse.safe_root)
    bank = bank.replace("def safe_root(", "def bank_safe_root(").replace("_decoded(", "_bank_decoded(")
    bank = bank.replace("_REFUSE", "_BANK_REFUSE").replace("MAX_BYTES", "_BANK_MAX_BYTES")
    bank = bank.replace("_BOMS", "_BANK_BOMS").replace("_NO_BOM", "_BANK_NO_BOM")
    bank = (f"import re\nfrom xml.etree import ElementTree as ET\n\n_BANK_MAX_BYTES = {bank_parse.MAX_BYTES!r}\n"
            f"_BANK_REFUSE = re.compile({bank_parse._REFUSE.pattern!r}, re.IGNORECASE)\n"
            f"_BANK_REFUSE_TEXT = re.compile({bank_parse._REFUSE_TEXT.pattern!r}, re.IGNORECASE)\n"
            f"_BANK_BOMS = {bank_parse._BOMS!r}\n_BANK_NO_BOM = {bank_parse._NO_BOM!r}\n\n\n{bank}")
    return "\n\n".join(parts + [gln, bank])


def notebook_draft(files_folder: str = "Files/peppol", target_schema: str = "silver") -> dict:
    """A PySpark notebook (Fabric's notebook-content.py) that flattens the Peppol XML files in `files_folder` of the
    default lakehouse into the six tables in `target_schema`. A draft: nothing is created and nothing runs here."""
    from . import notebook as _nb
    parser = Path(peppol_parse.__file__).read_text(encoding="utf-8")
    params = f"files_folder = {files_folder!r}\ntarget_schema = {target_schema!r}"
    run = '''import os
from pyspark.sql import types as T

root = os.path.join("/lakehouse/default", files_folder)
files = {}
for dirpath, _, names in os.walk(root):
    for n in sorted(names):
        if n.lower().endswith(".xml"):
            files[os.path.relpath(os.path.join(dirpath, n), root)] = os.path.join(dirpath, n)

results, refused = [], []
for name in sorted(files):
    if os.path.getsize(files[name]) > MAX_BYTES:      # before the file is read into memory
        refused.append((name, f"the file is larger than {MAX_BYTES} bytes"))
        continue
    try:
        with open(files[name], "rb") as fh:
            results.append(parse(fh.read(), name))
    except Refused as e:
        refused.append((name, str(e)))
tables = merge(results)

def spark_type(col):
    if col in INTEGER_COLUMNS:
        return T.IntegerType()
    if col in DECIMAL_COLUMNS:
        return T.DecimalType(38, 6)
    return T.StringType()

spark.sql(f"CREATE SCHEMA IF NOT EXISTS {target_schema}")
for table, cols in TABLES.items():
    schema = T.StructType([T.StructField(c, spark_type(c), True) for c in cols])
    rows = [tuple(r[c] for c in cols) for r in tables[table]]
    df = spark.createDataFrame(rows, schema)
    df.write.mode("overwrite").format("delta").saveAsTable(f"{target_schema}.{table.lower()}")

print(f"files read: {len(results)}, refused: {len(refused)}")
for name, why in refused:
    print(f"refused {name}: {why}")
'''
    md = ("Peppol e-invoices to tables (draft by Krusgraph, round PEPPOL1). Reads the UBL Invoice and CreditNote XML "
          "files (Peppol BIS Billing 3.0) in the default lakehouse's Files and writes six Delta tables. Not run by "
          "Krusgraph: read it, change it, run it. It overwrites the six tables in target_schema on every run. XML with a "
          "DOCTYPE or ENTITY declaration is refused. An EndpointID is written to ORGNR (schemes 0007, 0192) or GLN "
          "(0088) only when its check digit holds; any other scheme is left out of both.")
    cells = [("markdown", md), ("parameters", params), ("code", _check_source()), ("code", parser), ("code", run)]
    source = _nb.fabric_source(cells, _nb.notebook_metadata())
    return {"kind": "draft", "creates": [], "runs": False, "files_folder": files_folder, "target_schema": target_schema,
            "writes": [f"{target_schema}.{t.lower()}" for t in peppol_parse.TABLES], "source": source,
            "note": "A draft for the customer's own Fabric. Krusgraph creates no notebook and runs nothing here."}


# ------------------------------------------------------------------ the demo ----------------------------------------
# Synthetic documents in our own words: invented names (Alpha AB, Beta Bygg AB, Gamma Konsult, Delta Verk AS, Kund AB,
# Zeta kommun) and computed numbers that only have the shape of real ones. GTINs and GLNs start with 20, a GS1 prefix
# for numbers used inside a company. No real company, person, file or account.
def _luhn_body(body: str) -> str:
    from .id_checks import luhn_check_digit
    return f"{body}{luhn_check_digit(body)}"


def _no_body(body: str) -> str:
    from .id_checks import no_orgnr_check_digit
    return f"{body}{no_orgnr_check_digit(body)}"


def _gs1(body: str) -> str:
    from .concept_masters import gtin_check_digit
    return f"{body}{gtin_check_digit(body)}"


def _wrong(number: str) -> str:
    """The number with its last digit changed, so its check digit fails."""
    return number[:-1] + str((int(number[-1]) + 1) % 10)


ALPHA = _luhn_body("559900010")          # seller, 0007, check digit holds
BETA_RIGHT = _luhn_body("559900020")     # seller's number as the ERP holds it
BETA = _wrong(BETA_RIGHT)                # the same number on the invoice with a wrong check digit (EI1 failed)
GAMMA = "GK-4471"                        # seller under schemeID 9999, a code not in the EAS list (EI1 unknown_scheme)
DELTA = _no_body("99100003")             # seller, 0192, check digit holds
KUND = _luhn_body("559900030")           # buyer, 0007
ZETA_GLN = _gs1("200000000001")          # buyer, 0088
GTIN_OK = _gs1("200000001234")           # a line's GTIN, GS1 check digit holds
GTIN_RIGHT = _gs1("200000005678")        # the ERP item's GTIN
GTIN_BAD = _wrong(GTIN_RIGHT)            # the same GTIN on the invoice line with a wrong check digit (EI2)
OCR = _luhn_body("1000234")              # a PaymentID with the shape of an OCR number

_NS = ('xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2" '
       'xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"')


def _party(tag: str, scheme: str, endpoint: str, name: str, vat: str | None = None) -> str:
    tax = (f"<cac:PartyTaxScheme><cbc:CompanyID>{vat}</cbc:CompanyID><cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme>"
           f"</cac:PartyTaxScheme>") if vat else ""
    return (f"<cac:{tag}><cac:Party><cbc:EndpointID schemeID=\"{scheme}\">{endpoint}</cbc:EndpointID>{tax}"
            f"<cac:PartyLegalEntity><cbc:RegistrationName>{name}</cbc:RegistrationName></cac:PartyLegalEntity>"
            f"</cac:Party></cac:{tag}>")


def _line(kind: str, n: str, qty: str, amount: str, name: str, code: str | None = None, gtin: str | None = None) -> str:
    tag, q = ("InvoiceLine", "InvoicedQuantity") if kind == "invoice" else ("CreditNoteLine", "CreditedQuantity")
    ids = (f"<cac:SellersItemIdentification><cbc:ID>{code}</cbc:ID></cac:SellersItemIdentification>" if code else "")
    ids += (f"<cac:StandardItemIdentification><cbc:ID schemeID=\"0160\">{gtin}</cbc:ID></cac:StandardItemIdentification>"
            if gtin else "")
    return (f"<cac:{tag}><cbc:ID>{n}</cbc:ID><cbc:{q} unitCode=\"EA\">{qty}</cbc:{q}>"
            f"<cbc:LineExtensionAmount currencyID=\"SEK\">{amount}</cbc:LineExtensionAmount>"
            f"<cac:Item><cbc:Name>{name}</cbc:Name>{ids}<cac:ClassifiedTaxCategory><cbc:ID>S</cbc:ID>"
            f"<cbc:Percent>25</cbc:Percent><cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme></cac:ClassifiedTaxCategory>"
            f"</cac:Item><cac:Price><cbc:PriceAmount currencyID=\"SEK\">1</cbc:PriceAmount></cac:Price></cac:{tag}>")


def _document(kind: str, number: str, seller: tuple, buyer: tuple, lines: list[str], net: str, order: str | None = None,
              preceding: str | None = None, issue: str = "2026-11-02") -> bytes:
    root = "Invoice" if kind == "invoice" else "CreditNote"
    ns = ("urn:oasis:names:specification:ubl:schema:xsd:Invoice-2" if kind == "invoice"
          else "urn:oasis:names:specification:ubl:schema:xsd:CreditNote-2")
    vat = (Decimal(net) * Decimal("0.25")).quantize(Decimal("0.01"))
    gross = Decimal(net) + vat
    parts = [f'<?xml version="1.0" encoding="UTF-8"?>\n<{root} xmlns="{ns}" {_NS}>',
             f"<cbc:CustomizationID>urn:cen.eu:en16931:2017#compliant#{peppol_parse.BIS3}</cbc:CustomizationID>",
             "<cbc:ProfileID>urn:fdc:peppol.eu:2017:poacc:billing:01:1.0</cbc:ProfileID>",
             f"<cbc:ID>{number}</cbc:ID><cbc:IssueDate>{issue}</cbc:IssueDate>",
             "<cbc:DueDate>2026-12-02</cbc:DueDate>" if kind == "invoice" else "",
             f"<cbc:{'InvoiceTypeCode' if kind == 'invoice' else 'CreditNoteTypeCode'}>"
             f"{'380' if kind == 'invoice' else '381'}</cbc:{'InvoiceTypeCode' if kind == 'invoice' else 'CreditNoteTypeCode'}>",
             "<cbc:DocumentCurrencyCode>SEK</cbc:DocumentCurrencyCode><cbc:BuyerReference>REF-1</cbc:BuyerReference>",
             f"<cac:OrderReference><cbc:ID>{order}</cbc:ID></cac:OrderReference>" if order else "",
             (f"<cac:BillingReference><cac:InvoiceDocumentReference><cbc:ID>{preceding}</cbc:ID>"
              f"</cac:InvoiceDocumentReference></cac:BillingReference>") if preceding else "",
             _party("AccountingSupplierParty", *seller), _party("AccountingCustomerParty", *buyer),
             f"<cac:PaymentMeans><cbc:PaymentMeansCode>30</cbc:PaymentMeansCode><cbc:PaymentID>{OCR}</cbc:PaymentID>"
             "</cac:PaymentMeans>" if kind == "invoice" else "",
             f"<cac:TaxTotal><cbc:TaxAmount currencyID=\"SEK\">{vat}</cbc:TaxAmount><cac:TaxSubtotal>"
             f"<cbc:TaxableAmount currencyID=\"SEK\">{net}</cbc:TaxableAmount><cbc:TaxAmount currencyID=\"SEK\">{vat}</cbc:TaxAmount>"
             "<cac:TaxCategory><cbc:ID>S</cbc:ID><cbc:Percent>25</cbc:Percent><cac:TaxScheme><cbc:ID>VAT</cbc:ID>"
             "</cac:TaxScheme></cac:TaxCategory></cac:TaxSubtotal></cac:TaxTotal>",
             f"<cac:LegalMonetaryTotal><cbc:LineExtensionAmount currencyID=\"SEK\">{net}</cbc:LineExtensionAmount>"
             f"<cbc:TaxExclusiveAmount currencyID=\"SEK\">{net}</cbc:TaxExclusiveAmount>"
             f"<cbc:TaxInclusiveAmount currencyID=\"SEK\">{gross}</cbc:TaxInclusiveAmount>"
             f"<cbc:PayableAmount currencyID=\"SEK\">{gross}</cbc:PayableAmount></cac:LegalMonetaryTotal>",
             *lines, f"</{root}>"]
    return "".join(p for p in parts if p).encode("utf-8")


_KUND = ("0007", KUND, "Kund AB", f"SE{KUND}01")


def demo_files() -> dict[str, bytes]:
    """Five synthetic documents and one refused file (TRAPS says what each plants)."""
    alpha = ("0007", ALPHA, "Alpha AB", f"SE{ALPHA}01")
    inv = "invoice"
    return {
        "alpha-INV-1001.xml": _document(inv, "INV-1001", alpha, _KUND, [
            _line(inv, "1", "10", "1000.00", "Bolt box", "A-100", GTIN_OK),
            _line(inv, "2", "5", "500.00", "Nut box", "A-200", GTIN_BAD)], "1500.00", order="PO-501"),
        "alpha-CN-1001.xml": _document("credit_note", "CN-1001", alpha, _KUND, [
            _line("credit_note", "1", "2", "200.00", "Bolt box", "A-100", GTIN_OK)], "200.00", preceding="INV-1001",
            issue="2026-11-09"),
        "beta-INV-2001.xml": _document(inv, "INV-2001", ("0007", BETA, "Beta Bygg AB"), _KUND, [
            _line(inv, "1", "1", "800.00", "Scaffold rental", "B-1")], "800.00", order="PO-502"),
        "gamma-INV-3001.xml": _document(inv, "INV-3001", ("9999", GAMMA, "Gamma Konsult"), _KUND, [
            _line(inv, "1", "4", "4000.00", "Consulting hours")], "4000.00"),
        "delta-INV-4001.xml": _document(inv, "INV-4001", ("0192", DELTA, "Delta Verk AS"), ("0088", ZETA_GLN, "Zeta kommun"), [
            _line(inv, "1", "3", "300.00", "Valve", "D-7")], "300.00"),
        "refused-doctype.xml": (b'<?xml version="1.0"?>\n<!DOCTYPE Invoice [<!ENTITY x "x">]>\n'
                                b'<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2">&x;</Invoice>'),
    }


TRAPS = {
    "orgnr_ok": "Alpha AB's EndpointID is a Swedish organisation number (0007) whose check digit holds: ORGNR is filled and M1 finds the supplier",
    "check_digit": "Beta Bygg AB's EndpointID (0007) has a wrong check digit: EI1 failed, ORGNR empty, never paired with the supplier the ERP holds under the right number",
    "unknown_scheme": "Gamma Konsult's EndpointID is under schemeID 9999, not a code Krusgraph reads: EI1 unknown_scheme, never a link",
    "credit_note": "CN-1001 credits INV-1001 of the same seller: the preceding-invoice relationship holds, SIGN is -1",
    "gtin": "INV-1001 line 1 has a GTIN whose check digit holds (paired with the ERP item); line 2 a GTIN with a wrong check digit (EI2, counted as bad, never paired)",
    "per_scheme": "Delta Verk AS is a Norwegian organisation number (0192) and Zeta kommun a GLN (0088): each read by its own check",
    "doctype": "a file with a DOCTYPE and an ENTITY declaration is refused, not read",
}


def demo() -> dict:
    """The demo flattened, with its findings and reference values."""
    f = flatten(demo_files())
    return {**f, "findings": findings(f["tables"]), "references": references(f["tables"]), "traps": TRAPS}


def _schema_rows(tables: dict[str, list[dict]]) -> dict:
    out = {}
    for t, cols in peppol_parse.TABLES.items():
        kinds = ["bigint" if c in peppol_parse.INTEGER_COLUMNS else "decimal(38,6)" if c in peppol_parse.DECIMAL_COLUMNS
                 else "string" for c in cols]
        out[t] = (list(cols), kinds, [tuple(r[c] for c in cols) for r in tables[t]])
    return out


def demo_tables() -> dict:
    """{schema: {table: (columns, types, rows)}} for multi_system_demo.sqlite: the demo's six tables in `peppol` and an
    invented ERP in `erp` with Business Central's master names (Customer, VENDOR, ITEM; the identifier columns are the
    demo's own): the supplier numbers the right way (Beta's right number too, and Gamma's code), the buyers' numbers and
    the GTINs the right way."""
    t = demo()["tables"]
    s = ["string"]
    erp = {
        "Customer": (["No", "Name", "Registration_Number", "GLN"], s * 4,
                     [("C10", "Kund AB", KUND, None), ("C20", "Zeta kommun", None, ZETA_GLN), ("C30", "Other AB", None, None)]),
        "VENDOR": (["NO", "NAME", "REGISTRATION_NUMBER"], s * 3,
                   [("V1", "Alpha AB", ALPHA), ("V2", "Beta Bygg AB", BETA_RIGHT), ("V3", "Gamma Konsult", GAMMA),
                    ("V4", "Delta Verk AS", DELTA), ("V5", "Epsilon AB", _luhn_body("559900040"))]),
        "ITEM": (["NO", "DESCRIPTION", "GTIN"], s * 3,
                 [("I1", "Bolt box", GTIN_OK), ("I2", "Nut box", GTIN_RIGHT), ("I3", "Washer", _gs1("200000009999"))]),
    }
    return {"peppol": _schema_rows(t), "erp": erp}
