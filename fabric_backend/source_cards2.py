"""CARD2 (27 December 2026): seven more source cards with their customer and product masters, behind the operator
switch KRUSGRAPH_SOURCE_CARDS2 (off by default: every answer stays as before, byte for byte).

The cards lie in fabric_backend/sources/cards2/ (docs/SOURCE-CARDS-2.md): SuperOffice, Pipedrive, Visma.net ERP,
Spiris (Visma eEkonomi), Visma Business, Shopify and NetSuite. With the switch on, ingest_plan.cards() reads them with
the cards in sources/, so ingest_plan_draft names them and their candidates before landing; with
KRUSGRAPH_CARD_MASTERS also on, cross_match reads their customer masters (the card's `match`) once the tables have
landed, and with KRUSGRAPH_CONCEPT_MASTERS their product masters (the first object that covers `product`). The rules
(M0, M1, M2, M5, M6), the bar and what Accept builds are cross_match's; nothing here counts or joins.

What the switch adds besides the cards, and only with it on:
- `require_columns` in a card's `match` or object: columns that must also be there before a table is taken as that
  master, so a generic name (`customers`, `organizations`) with other columns is not taken;
- `number` on an object: the product number a concept master compares (Shopify's `sku`), instead of the key's last part;
- three names for rule M1 (EXTRA_IDENTIFIERS): Spiris's `CorporateIdentityNumber` as an organisation number and its
  `EdiGlnNumber` as a GLN, and Visma.net's `vatRegistrationId` as a VAT id; the joined words of the other systems are
  already known;
- `match_also` in a card: the same customer by the names of a second way in (SuperOffice's own database next to its API);
- the cards' `personal_columns` as personal data in privacy.personal_columns, for a table with the object's name and
  the columns its card names (Visma.net's `mainContact` says nothing to the name rules), masked as the rules' findings.

Every field name is from a public source with its read date (the card's facts). A fact read in a third party's copy or
summary is `unverified`; the NetSuite card names no
field for the match, since none was read in Oracle's own text.
"""
from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path

FLAG = "KRUSGRAPH_SOURCE_CARDS2"
_ON = {"1", "true", "yes", "on"}
DIR = Path(__file__).with_name("sources") / "cards2"
EXTRA_IDENTIFIERS = {"organisation number": ("corporateidentitynumber",), "vat id": ("vatregistrationid",),
                     "GLN": ("ediglnnumber",)}      # SYSPAGE2: Spiris's GLN is obsolete for EdiGlnNumber
READS = ("vendor_file", "third_party_file")        # fact reads these cards use besides ingest_plan's four


def on(environ=None) -> bool:
    """KRUSGRAPH_SOURCE_CARDS2: read the cards in sources/cards2/. Read at each call."""
    return (environ if environ is not None else os.environ).get(FLAG, "").strip().lower() in _ON


@lru_cache(maxsize=1)
def _load() -> dict[str, dict]:
    out = {}
    for p in sorted(DIR.glob("*.json")):
        data = json.loads(p.read_text(encoding="utf-8"))
        out[data["card"]] = {**data, "card_path": f"sources/cards2/{p.name}"}
    return out


def cards(environ=None) -> dict[str, dict]:
    """{card id: card} of sources/cards2/ with the switch on (a copy); {} with it off."""
    return json.loads(json.dumps(_load())) if on(environ) else {}


def identifiers(base: dict[str, tuple[str, ...]], environ=None) -> dict[str, tuple[str, ...]]:
    """cross_match's identifier names, with EXTRA_IDENTIFIERS added to their kinds when the switch is on."""
    if not on(environ):
        return base
    return {k: v + tuple(x for x in EXTRA_IDENTIFIERS.get(k, ()) if x not in v) for k, v in base.items()}


def personal(schema, wanted: set[str] | None) -> dict[tuple[str, str], dict]:
    """{(table, column): finding} for the columns a card names as personal data, on a table with the object's name
    that has every one of the card's key columns; empty with the switch off."""
    if not on():
        return {}
    from . import multi_schema
    from .privacy import RULES, classify
    out = {}
    tables = {}
    for t in schema:                                   # a combined plan names its tables <schema>.<table>
        tables.setdefault(t.name.lower(), []).append(t)
        own = multi_schema.unflat(schema.schema, t.name)[1]           # HARDEN1: and <schema>_<table> where it is built
        if own != t.name:
            tables.setdefault(own.lower(), []).append(t)
        elif "." in t.name:
            tables.setdefault(t.name.split(".", 1)[1].lower(), []).append(t)
    for cid, c in sorted(_load().items()):
        for o in c.get("objects") or []:
            if not o.get("personal_columns"):
                continue
            for t in tables.get(o["id"].lower(), []):
                if wanted is not None and t.name.lower() not in wanted:
                    continue
                have = {x.lower(): x for x in t.column_names}
                if not all(k.lower() in have for k in o.get("key") or []):
                    continue
                for p in o["personal_columns"]:
                    col = have.get(p.lower())
                    if col:
                        f = classify(t.name, col)
                        rule = f["rule"] if f else (o.get("personal_rules") or {}).get(p, "P1")
                        out[(t.name, col)] = {"rule": rule, "what": RULES[rule],
                                              "why": f"the {c['system']} source card names {o['id']}.{p} personal data"}
    return out
