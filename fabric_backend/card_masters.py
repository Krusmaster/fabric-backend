"""XSRC1 (27 December 2026): the customer masters the source cards name, for cross_match and document_links, behind
the operator switch KRUSGRAPH_CARD_MASTERS (off by default: every answer stays as before).

cross_match.MASTERS knows six customer masters by their table and column names. The source cards
(fabric_backend/sources/*.json, round SRC2) name the customer master of three more systems in their `match`: Fortnox
`customers`, HubSpot `companies` and Dynamics 365 Finance and Supply Chain `CustTable`. ingest_plan_draft already reads
those names to list the candidates before anything has landed. With the switch on, cross_match.sides reads the same
names once the tables have landed, so the same candidates (M0, M1, M2, M5, M6, the same rules and the same bar) are
named on the real tables and counted on the rows. A link is always proposed and counted, never assumed.

**Which tables.** A card's master is taken only when its table and every column the card names for it (key, number,
name, identifiers, web or e-mail) are there, names compared without case; a generic table name (`customers`) with other
columns is not taken. A card with `match_master` (Dataverse, Salesforce, SAP, Business Central) is already in
cross_match.MASTERS and is not read twice. HubSpot's `hs_object_id` is HubSpot's own row id (`number_is_row_id`): no
other system holds it, so no key candidate points at it, as in ingest_plan.

**Business Central's orders** (Learn, base application table reference, ms.date 2024-10-01, read 27 December 2026:
Sales Header (36) has `Document Type`, `No.` and `Sell-to Customer No.`; Sales Line (37) `Document Type` and
`Document No.`; Sales Invoice Header (112) `No.` and `Sell-to Customer No.`). The names are
the Dynamics 365 pack's (fabric_backend/packs/dynamics365/business_central.json): the AL names in upper case with
underscores, compared without case. The keys are the pack's, read in Microsoft's AL source, not on Learn; the
`$Company` column an export adds is left out, since the mirror's naming of it is not documented. With the switch on:

- `SALES_HEADER` (through `SELL_TO_CUSTOMER_NO`) and its `SALES_LINE` are Business Central's `facts` in cross_match, so
  an accepted link re-keys them to `customer_key` as the other systems' orders are. Sales Header holds quotes, orders,
  invoices and credit memos told apart by `DOCUMENT_TYPE`; the re-keyed table keeps that column, and nothing in the
  gold sums across it.
- `SALES_HEADER` (concept order, key `DOCUMENT_TYPE` + `NO`) and `SALES_INVOICE_HEADER` (concept invoice, key `NO`) are
  document headers in document_links, so D0 and D1 can point at them, with the same bar (95 %, 10 distinct values, a
  unique number). `NO` is unique only within a document type: two types with one number are counted as a duplicated
  number, which takes Accept away.
"""
from __future__ import annotations

import os

FLAG = "KRUSGRAPH_CARD_MASTERS"
_ON = {"1", "true", "yes", "on"}

# Business Central, by the pack's names (see the module text). Read only with the switch on.
BC_FACTS = (("SALES_HEADER", ("SELL_TO_CUSTOMER_NO",)),)
BC_LINES = (("SALES_LINE", ("DOCUMENT_TYPE", "DOCUMENT_NO"), "SALES_HEADER", ("DOCUMENT_TYPE", "NO")),)
BC_DOCUMENTS = (
    {"system": "business_central", "name": "Business Central", "words": ("bc", "businesscentral"), "kind": "erp",
     "table": "SALES_HEADER", "key": ("DOCUMENT_TYPE", "NO"), "number": "NO", "concept": "order"},
    {"system": "business_central", "name": "Business Central", "words": ("bc", "businesscentral"), "kind": "erp",
     "table": "SALES_INVOICE_HEADER", "key": ("NO",), "number": "NO", "concept": "invoice"},
)


def on(environ=None) -> bool:
    """KRUSGRAPH_CARD_MASTERS: read the cards' customer masters and Business Central's orders. Read at each call."""
    return (environ if environ is not None else os.environ).get(FLAG, "").strip().lower() in _ON


def card_master(cid: str, card: dict, match: dict | None = None) -> dict | None:
    """A cross_match.MASTERS entry from a card's `match` (None for a card without one, or with `match_master`).
    SYSPAGE2: `match` gives another of the card's masters (`match_also`) instead."""
    from .combine import _words
    m = match or card.get("match")
    if not m or card.get("match_master") or card.get("masters_from"):     # SVC1: service_desks gives Zendesk's master
        return None
    words = sorted({w for a in card["aliases"] for w in _words(a) if len(w) >= 2} | {cid.split("_")[0]})
    need = []
    for x in [*m["key"], m["number"], m.get("name_column"), *m.get("identifier_columns", []), *m.get("domain_columns", []),
              *m.get("require_columns", [])]:                  # CARD2: columns that must be there, read only from cards2
        if x and x not in need:
            need.append(x)
    return {"system": card["system"], "name": card["system"], "words": tuple(words), "table": m["table"],
            "key": tuple(m["key"]), "number": m["number"], "name_column": m.get("name_column"),
            "domain": tuple(m.get("domain_columns", [])), "facts": (), "lines": (), "card": cid, "require": tuple(need),
            "number_is_row_id": bool(m.get("number_is_row_id"))}


def card_masters() -> tuple[dict, ...]:
    """The cards' customer masters, in card id order. SYSPAGE2: a card of sources/cards2/ may name the same customer by the
    names of a second way in (`match_also`: SuperOffice's own database next to its API)."""
    from .ingest_plan import cards
    return tuple(x for cid, c in sorted(cards().items()) for m in (None, *c.get("match_also", []))
                 if (x := card_master(cid, c, m)) is not None)


def masters(environ=None) -> tuple[dict, ...]:
    """cross_match's masters: MASTERS as it is with the switch off; with it on, Business Central with its orders, then
    the cards' masters."""
    from .cross_match import MASTERS
    from .cross_products import extend_masters          # XDP1: cases and invoices as facts, only with its own switch
    from .service_desks import extend_masters as service  # SVC1: Zendesk's organizations, only with its own switch
    from .peppol import extend_masters as peppol          # PEPPOL1: Peppol's buyers, only with KRUSGRAPH_PEPPOL
    if not on(environ):
        return extend_masters(peppol(service(MASTERS, environ), environ), environ)
    bc = tuple({**m, "facts": BC_FACTS, "lines": BC_LINES} if m["system"] == "Business Central" else m for m in MASTERS)
    from .fortnox_payments import with_facts            # E2E1: Fortnox's invoices, only with KRUSGRAPH_FORTNOX_PAYMENTS
    return extend_masters(peppol(service(bc + with_facts(card_masters(), environ), environ), environ), environ)


def identifiers(base: dict, environ=None) -> dict:
    """E2E1: M1's identifier names. The Business Central card names `VAT_Registration_No` as the customer's identifier, and
    cross_match's word list does not hold it, so the VAT number was read as key-shaped and compared with the other
    systems' customer numbers (M2, never found). With the switch on it is a VAT id, as XL1 reads it for vendors."""
    if not on(environ):
        return base
    return {**base, "vat id": base.get("vat id", ()) + ("vatregistrationno",)}


def documents(environ=None) -> tuple[dict, ...]:
    """document_links' headers: DOCUMENTS as it is with the switch off; with it on, Business Central's two as well."""
    from .document_links import DOCUMENTS
    from .peppol import extend_documents                  # PEPPOL1: PEPPOL_INVOICE, only with KRUSGRAPH_PEPPOL
    from .source_cards3 import extend_documents as five   # SYS5: Odoo's to Dolibarr's, only with KRUSGRAPH_SOURCE_CARDS3
    return five(extend_documents(DOCUMENTS + BC_DOCUMENTS if on(environ) else DOCUMENTS, environ), environ)
