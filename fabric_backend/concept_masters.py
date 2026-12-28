"""XL1 (27 December 2026): the same product and the same supplier across systems, by cross_match's rules and counts,
behind the operator switch KRUSGRAPH_CONCEPT_MASTERS (off by default: every answer stays as before).

cross_match.py matches one concept, the customer, by its masters (MASTERS, and the source cards' with
KRUSGRAPH_CARD_MASTERS). This module gives it two more concepts, `product` and `supplier`, as lists of masters of the
same shape. cross_match reads them through the same functions (`sides`, `candidates`, `count`, `judge`, `card`,
`decide`, `gold_sql`, `build_spec`) with `concept="product"` or `"supplier"`; nothing of the customer's path is copied.
Rules M0, M1, M2, M5 and M6, the bar (95 %), what Accept joins and what is never joined are the customer's.

**The masters**, by the knowledge packs' table and key names (fabric_backend/packs/, and the catalog mapping
fabric_backend/data_products/mapping.yaml, which maps each to DP1's `product` or `supplier` master); a column the
pack does not name says where it comes from:

| Concept | System | Table | Key | Number | Name | Where the names come from |
|---|---|---|---|---|---|---|
| product | SAP | `MARA` | `MANDT`, `MATNR` | `MATNR` | – (the text is `MAKT`, one row per language) | SAP pack, order_to_cash |
| product | Business Central | `ITEM` | `NO` | `NO` | – | Dynamics 365 pack, business_central (the export's `COMPANY` left out, as for the customer) |
| product | Infor M3 | `MITMAS` | `CONO`, `ITNO` | `ITNO` | `ITDS` | docs/M3-PACK-DESIGN.md: general knowledge, unverified (M3 has no pack) |
| product | Salesforce | `Product2` | `Id` | `ProductCode` | `Name` | Salesforce pack and its Object Reference fixture (PK1) |
| product | Dynamics 365 (Dataverse) | `product` | `productid` | `productnumber` | `name` | Dynamics 365 pack, dataverse; `productnumber` as combine.py (ON1) reads it |
| supplier | SAP | `LFA1` | `MANDT`, `LIFNR` | `LIFNR` | `NAME1` | SAP pack, procure_to_pay |
| supplier | Business Central | `VENDOR` | `NO` | `NO` | `NAME` | Dynamics 365 pack, business_central |
| supplier | Infor M3 | `CIDMAS` | `CONO`, `SUNO` | `SUNO` | `SUNM` | docs/M3-PACK-DESIGN.md: general knowledge, unverified |

The source cards (fabric_backend/sources/*.json) add each object that `covers` product or supplier with a key of its
own (no `pack_table`): Fortnox `articles`, HubSpot `products` (its `hs_object_id` is HubSpot's own row id, so no key
candidate points at it, as for its companies) and Finance and Supply Chain `InventTable`. No card names a supplier
object; Fortnox's card lists no suppliers, so none is read.

**M1 for products: the GTIN.** A column named as a GTIN (`GTIN`, `EAN11`, `UniversalProductCode`, `EAN`, `UPC`) is
compared after the steps `gtin_steps`: trimmed, spaces and dashes removed; a GTIN-8, -12 or -13 padded with leading
zeros to 14 digits (GS1's own rule: the zeros do not change the check digit); then the GS1 check digit is checked
(GS1 General Specifications, the standard check digit calculation: from the right, the digits before the check digit are weighted 3, 1, 3, ...;
the check digit makes the sum a multiple of 10). A value that is not 8, 12, 13 or 14 digits or whose check digit is
wrong is marked and never pairs: it is counted per side (`a_bad`, `b_bad`) and said as a finding on the card. It still
counts as a filled value, so it lowers the share that decides the offer.

**M1 for suppliers** reads the customer's identifiers (VAT id, organisation number, DUNS, GLN) and also Business
Central's `VAT_REGISTRATION_NO` (the pack's name for "VAT Registration No."; the customer's word list does not know it,
and it is not added there, so the customer's answers stay as they were).

**What Accept builds**: as for the customer, `gold.xref_<concept>` and `gold.dim_<concept>` with `<concept>_key`
(cross_match.gold_sql with the concept's names), from the accepted links only; no fact is re-keyed in this round.
The ontology gets `Product` or `Supplier` as a shared entity type bound to the dimension, only when a match of that
concept is accepted (ontology.with_concepts).
"""
from __future__ import annotations

import os

FLAG = "KRUSGRAPH_CONCEPT_MASTERS"
_ON = {"1", "true", "yes", "on"}
CONCEPTS = ("product", "supplier")

PRODUCT_MASTERS = (
    {"system": "Dynamics 365 (Dataverse)", "name": "Dynamics 365", "words": ("d365", "dynamics", "dataverse"),
     "table": "product", "key": ("productid",), "number": "productnumber", "name_column": "name", "domain": ()},
    {"system": "Salesforce", "name": "Salesforce", "words": ("sfdc", "salesforce"), "table": "Product2", "key": ("Id",),
     "number": "ProductCode", "name_column": "Name", "domain": ()},
    {"system": "Infor M3", "name": "Infor M3", "words": ("m3",), "table": "MITMAS", "key": ("CONO", "ITNO"),
     "number": "ITNO", "name_column": "ITDS", "domain": ()},
    {"system": "SAP", "name": "SAP", "words": ("sap",), "table": "MARA", "key": ("MANDT", "MATNR"), "number": "MATNR",
     "name_column": None, "domain": ()},
    {"system": "Business Central", "name": "Business Central", "words": ("bc", "businesscentral"), "table": "ITEM",
     "key": ("NO",), "number": "NO", "name_column": None, "domain": ()},
)
SUPPLIER_MASTERS = (
    {"system": "Infor M3", "name": "Infor M3", "words": ("m3",), "table": "CIDMAS", "key": ("CONO", "SUNO"),
     "number": "SUNO", "name_column": "SUNM", "domain": ()},
    {"system": "SAP", "name": "SAP", "words": ("sap",), "table": "LFA1", "key": ("MANDT", "LIFNR"), "number": "LIFNR",
     "name_column": "NAME1", "domain": ()},
    {"system": "Business Central", "name": "Business Central", "words": ("bc", "businesscentral"), "table": "VENDOR",
     "key": ("NO",), "number": "NO", "name_column": "NAME", "domain": ()},
)
BUILT_IN = {"product": PRODUCT_MASTERS, "supplier": SUPPLIER_MASTERS}

GTIN_NAMES = ("gtin", "gtin8", "gtin12", "gtin13", "gtin14", "ean", "ean8", "ean11", "ean13", "ean14", "upc",
              "universalproductcode", "globaltradeitemnumber")
SUPPLIER_EXTRA = {"vat id": ("vatregistrationno",)}
GTIN_LENGTHS = (8, 12, 13, 14)


def on(environ=None) -> bool:
    """KRUSGRAPH_CONCEPT_MASTERS: match products and suppliers across systems as customers are. Read at each call."""
    return (environ if environ is not None else os.environ).get(FLAG, "").strip().lower() in _ON


# ------------------------------------------------------------------------------------------------ the masters
def card_concept_masters(concept: str) -> tuple[dict, ...]:
    """The source cards' masters of a concept: each object that covers it with a key of its own (not a pack table)."""
    from .combine import _words
    from .ingest_plan import cards
    out = []
    for cid, card in sorted(cards().items()):
        for o in card.get("objects", []):
            if concept not in o.get("covers", []) or o.get("pack_table") or not o.get("key"):
                continue
            words = sorted({w for a in card["aliases"] for w in _words(a) if len(w) >= 2} | {cid.split("_")[0]})
            out.append({"system": card["system"], "name": card["system"], "words": tuple(words), "table": o["id"],
                        "key": tuple(o["key"]), "number": o.get("number") or o["key"][-1], "name_column": None, "domain": (),
                        "card": cid, "number_is_row_id": o["key"] == ["hs_object_id"],
                        **({"require": tuple(o["require_columns"])} if o.get("require_columns") else {}),   # CARD2
                        **({"gtin": tuple(o["gtin_columns"])} if o.get("gtin_columns") else {})})                # SYS5
            break
    return tuple(out)


def masters(concept: str, environ=None) -> tuple[dict, ...]:
    """The masters cross_match.sides reads for a concept: none with the switch off; with it on the built-in ones, then
    the cards'."""
    if concept not in BUILT_IN or not on(environ):
        return ()
    from .peppol import concept_masters as peppol         # PEPPOL1: Peppol's sellers and items, only with KRUSGRAPH_PEPPOL
    return BUILT_IN[concept] + card_concept_masters(concept) + peppol(concept, environ)


def identifier_for(concept: str):
    """M1's identifier names for a concept: a GTIN for products; the customer's identifiers, and Business Central's
    VAT column, for suppliers."""
    from .combine import _joined
    from .cross_match import identifiers

    def product(column: str) -> str | None:
        j = _joined(column)
        return "GTIN" if j in GTIN_NAMES or any(j.endswith(n) and len(n) >= 4 for n in GTIN_NAMES) else None

    def supplier(column: str) -> str | None:
        j = _joined(column)
        from .id_checks import supplier_identifiers         # IDCHK2: bankgiro and plusgiro, suppliers only
        for kind, names in {**identifiers(), **supplier_identifiers()}.items():   # IDCHK1: LEI, IBAN (switch on)
            names = names + SUPPLIER_EXTRA.get(kind, ())
            if j in names or any(j.endswith(n) and len(n) >= 4 for n in names):
                return kind
        return None
    return product if concept == "product" else supplier


# ------------------------------------------------------------------------------------------------ the GS1 check digit
def gtin_check_digit(body: str) -> int:
    """The GS1 check digit of a GTIN's digits without it: from the right, weights 3, 1, 3, ...; (10 - sum mod 10) mod 10."""
    total = sum(int(ch) * (3 if i % 2 == 0 else 1) for i, ch in enumerate(reversed(body)))
    return (10 - total % 10) % 10


def gtin_valid(value) -> bool:
    """True for a GTIN-8, -12, -13 or -14 (spaces and dashes removed) whose last digit is its GS1 check digit."""
    v = str(value or "").strip().replace(" ", "").replace("-", "")
    return v.isdigit() and len(v) in GTIN_LENGTHS and gtin_check_digit(v[:-1]) == int(v[-1])


def gtin_normal(value) -> str | None:
    """The value as M1 compares it (what gtin_steps computes): cleaned, a value of 8, 12 or 13 characters padded with
    zeros to 14; then as it is for a valid GTIN, '#' in front for one that is not."""
    if value is None:
        return None
    v = str(value).strip().replace(" ", "").replace("-", "")
    if v == "":
        return ""
    if len(v) in (8, 12, 13):
        v = v.rjust(14, "0")
    return v if gtin_valid(v) else "#" + v


def gtin_steps(d) -> list:
    """The GTIN normalisation as cross_match steps (one subquery layer each), in SQL that T-SQL, Spark SQL and the
    tests' SQLite all run: no length function, no pattern class. 1: trim, spaces and dashes out. 2: a value of 8, 12 or
    13 characters padded with zeros to 14. 3: 14 digits whose check digit holds stay; anything else is marked '#'."""
    def text(x):
        return f"CAST({x} AS STRING)" if d.name == "databricks" else f"CAST({x} AS NVARCHAR(4000))"

    def clean(x):
        return f"REPLACE(REPLACE(LTRIM(RTRIM({text(x)})), ' ', ''), '-', '')"

    def ends(x, n):
        return f"SUBSTRING({x}, {n}, 1) <> '' AND SUBSTRING({x}, {n + 1}, 1) = ''"

    def pad(x):
        return (f"CASE WHEN {ends(x, 8)} THEN CONCAT('000000', {x}) WHEN {ends(x, 12)} THEN CONCAT('00', {x}) "
                f"WHEN {ends(x, 13)} THEN CONCAT('0', {x}) ELSE {x} END")

    def check(x):
        digits = x
        for ch in "0123456789":
            digits = f"REPLACE({digits}, '{ch}', '')"
        total = " + ".join(f"CAST(SUBSTRING({x}, {i}, 1) AS INT) * {3 if i % 2 else 1}" for i in range(1, 14))
        total += f" + CAST(SUBSTRING({x}, 14, 1) AS INT)"
        return (f"CASE WHEN {x} IS NULL OR {x} = '' THEN {x} WHEN {digits} = '' AND {ends(x, 14)} THEN "
                f"CASE WHEN ({total}) % 10 = 0 THEN {x} ELSE CONCAT('#', {x}) END ELSE CONCAT('#', {x}) END")
    return [clean, pad, check]


# ------------------------------------------------------------------------------------------------ counting and gold
def count(s, execute, d=None, budget: int | None = None, environ=None) -> dict:
    """{concept: cross_match.count result} for each concept with masters in two or more schemas; {} with the switch
    off. `budget` caps the statements over all concepts (each still at most cross_match.MAX_COUNTED)."""
    from . import cross_match as X
    from .dialects import TSQL
    if not on(environ):
        return {}
    left = X.MAX_COUNTED * len(CONCEPTS) if budget is None else max(0, budget)
    out = {}
    for c in CONCEPTS:
        if len(X.sides(s, c)) < 2:
            continue
        r = X.count(s, execute, d or TSQL, limit=max(0, min(X.MAX_COUNTED, left)), concept=c)
        left -= r["queries"]
        if c == "supplier":
            r = changed_accounts(s, r, execute, d or TSQL)            # E2E1: only with KRUSGRAPH_ID_CHECKS
        out[c] = r
    return out


def changed_accounts_sql(key: dict, giro: dict, sd: dict, d) -> str:
    """E2E1: how many suppliers that an official identifier pairs one to one hold two different bankgiro (or plusgiro)
    numbers, both well-formed. `key` is the M1 candidate the pairs come from, `giro` the payment account's candidate
    between the same two systems."""
    from . import cross_match as X
    a, b = len(sd[key["from"]["schema"]]["key"]), len(sd[key["to"]["schema"]]["key"])
    on = lambda t, k, n: " AND ".join(f"{t}.k{i} = p1.{k}{i}" for i in range(n))
    ok = lambda t: f"{t}.v <> '' AND SUBSTRING({t}.v, 1, 1) <> '#'"
    return ("WITH " + X._ctes(key, sd, d, "1") + ",\n" + X._ctes(giro, sd, d, "2") + "\n"
            f"SELECT {d.count}(*) AS n FROM p1 JOIN a2 ON {on('a2', 'a', a)} JOIN b2 ON {on('b2', 'b', b)} "
            f"WHERE p1.na = 1 AND p1.nb = 1 AND {ok('a2')} AND {ok('b2')} AND a2.v <> b2.v")


def changed_accounts(s, r: dict, execute, d) -> dict:
    """E2E1: a supplier with one bankgiro number in one system and another in the next: on the giro's card, where before it
    could only be read as `4 of 5 found`. A review item: a new number is often right, and it is also what a false
    invoice asks for. Counts only, never a number. Nothing is counted without a payment account candidate."""
    from . import cross_match as X
    from .id_checks import PAYMENT
    sd, out, extra = X.sides(s, "supplier"), [], 0
    for c in r["candidates"]:
        word = {"bankgiro number": "bankgiro", "plusgiro number": "plusgiro"}.get(c.get("identifier"))
        ends = (c["from"]["schema"], c["to"]["schema"])
        key = next((k for k in r["candidates"] if k["rule"] == "M1" and k.get("identifier") not in PAYMENT and k["class"] == "key"
                    and (k.get("counts") or {}).get("offer") == "accept" and (k["from"]["schema"], k["to"]["schema"]) == ends), None)
        if word and key and c.get("counts"):
            try:
                n = int(next(iter(execute(changed_accounts_sql(key, c, sd, d))))["n"] or 0)
                extra += 1
            except Exception:                                          # noqa: BLE001 - the card stays as counted
                n = 0
            if n:
                a, b = X.system_name(c["from"]), X.system_name(c["to"])
                c = {**c, "counts": {**c["counts"], "changed": n, "warnings": c["counts"]["warnings"] + [
                    f"{n} {X._pl('supplier', n)} with the same {key['identifier']} {X._v('has', n) if n == 1 else 'have'} one {word} number in {a} "
                    f"and another in {b}: ask the supplier, on a telephone number you already had, which is right before you pay"]}}
        out.append(c)
    return {**r, "candidates": out, "queries": r["queries"] + extra}


def cards(results: dict) -> list[dict]:
    """Every counted product and supplier candidate as a cross_match card (each carries its `concept`)."""
    from . import cross_match as X
    return [X.card(c) for r in results.values() for c in r["candidates"]]


def summaries(results: dict) -> dict:
    from . import cross_match as X
    return {c: X.summary(r) for c, r in results.items()}


def shared(matches: list[dict], order: list[str] | None = None) -> list[dict]:
    """The shared Product and Supplier, each only once a match of it is accepted."""
    from . import cross_match as X
    return [se for c in CONCEPTS if (se := X.shared_entity(matches, order, c))]


def dry_runs(matches: list[dict], s, gold: str = "gold") -> dict:
    """{concept: cross_match.dry_run} for each concept that has a match in the review."""
    from . import cross_match as X
    have = {str(m.get("concept")) for m in matches or [] if m.get("concept")}
    return {c: X.dry_run(matches, s, gold, concept=c) for c in CONCEPTS if c in have}


def build_specs(matches: list[dict], s, gold: str = "gold") -> list[dict]:
    """cross_match.build_spec for each concept with an accepted match whose two systems both have a master here."""
    from . import cross_match as X
    out = []
    for c in CONCEPTS:
        have = X.sides(s, c)
        acc = [m for m in X.accepted(matches, c) if m["from"]["schema"] in have and m["to"]["schema"] in have]
        if acc:
            out.append(X.build_spec(acc, s, gold))
    return out
