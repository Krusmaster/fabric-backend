"""E2E2 (27 December 2026): the customer, product and supplier table of a database no pack or card describes (an order
portal, a system the company built itself), for cross_match, behind the operator switch KRUSGRAPH_OWN_MASTERS (off by
default: every answer stays as before).

cross_match knows the masters of named systems. A company's own database has a master too, and nobody has listed it. With
the switch on, a schema in which no named master is found is read once more, by what its tables are called:

- **The table**: one, and only one, whose name is the concept's word (`Customers`, `Kunden`, `dim_customer`, `Artikel`,
  `Leverantorer`; singular or plural, English, Swedish or German), keyed by one column. Two such tables: none is taken.
  A table with a valid-from column is a history, not the master.
- **The number** is that key. Its name, web or e-mail and identifier columns are read by name.
- **Orders** (customers only): a table that points at the master by a link of the plan and has a decimal amount, and
  its line tables, are the `facts` an accepted match re-keys, as for a named system.

The candidates, the counts and the bar are cross_match's own. Nothing is matched that a person has not accepted.

Two things are added for every system while the switch is on: a column that names another system and the concept's word
is a declared number (M0), as `SapDebitor` and `sap_material` are beside `sap_customer_no`; and the VAT id is known by its
German and Swedish column names (`UStIdNr`, `Momsregnr`).
"""
from __future__ import annotations

import os

FLAG = "KRUSGRAPH_OWN_MASTERS"
_ON = {"1", "true", "yes", "on"}
WORDS = {
    "customer": {"customer", "debtor", "debitor", "debitoren", "kund", "kunde", "kunder", "kunden"},
    "product": {"product", "article", "item", "material", "artikel", "artiklar", "produkt", "produkte", "produkter", "sku"},
    "supplier": {"supplier", "vendor", "creditor", "kreditor", "kreditoren", "lieferant", "lieferanten", "leverantor", "leverantorer"},
}
NAMES = ("name", "firma", "firmenname", "company", "companyname", "foretag", "foretagsnamn", "namn", "bezeichnung", "benamning",
         "description", "title")
DOMAINS = ("website", "websiteurl", "webseite", "webbplats", "homepage", "url", "domain", "email", "emailaddress", "epost")
VAT_NAMES = ("ustidnr", "ustidnummer", "umsatzsteuerid", "momsnr", "momsregnr", "momsregistreringsnummer", "vatregno")


def on(environ=None) -> bool:
    return (environ if environ is not None else os.environ).get(FLAG, "").strip().lower() in _ON


def identifiers(base: dict, environ=None) -> dict:
    """cross_match's identifier names with VAT_NAMES; as they are with the switch off."""
    return {**base, "vat id": base.get("vat id", ()) + VAT_NAMES} if on(environ) else base


def names_the_record(words: set[str], concept: str) -> bool:
    """The words of a column that already names another system also say what it holds: `SapDebitor`."""
    return on() and bool(words & WORDS.get(concept, set()))


def _found(names: dict[str, str], wanted: tuple[str, ...], concept: str = "") -> str | None:
    """The first column named as one of `wanted`, alone or after the concept's word (`CustomerName`)."""
    heads = ("",) + tuple(sorted(WORDS.get(concept, ())))
    return next((names[h + w] for w in wanted for h in heads if h + w in names), None)


def master(schema, part: str, tables: dict, concept: str) -> tuple[dict, ...]:
    """A cross_match master for the schema `part` of a combined plan, as a tuple of one; () when there is none. `tables`
    is {name in lower case: Table} of that schema."""
    if not on() or concept not in WORDS:
        return ()
    from .combine import _joined
    from .infer import _HISTORY, _bases, _canon_bases, _norm, infer_keys, infer_relationships
    from .schema import Schema
    from .semantic_model import data_type
    own = {t.name: t for t in tables.values()}
    hits = [t for t in own.values() if (_bases(t.name) | _canon_bases(t.name)) & WORDS[concept]
            and not any(_HISTORY.search(_norm(c)) for c in t.column_names)]
    if len(hits) != 1:
        return ()
    small = Schema(tables=own, schema=part)
    keys = infer_keys(small)
    t, key = hits[0], keys.get(hits[0].name, ([], ""))[0]
    if len(key) != 1:
        return ()
    bare = lambda n: n.split(".", 1)[1]
    names = {_joined(c).lower(): c for c in t.column_names}
    facts, lines = [], []
    if concept == "customer":
        rels = [r for r in infer_relationships(small, keys)[0] if r.source != r.target]
        amount = lambda x: any(data_type(c.data_type) in ("decimal", "double") for c in own[x].columns)
        history = lambda x: any(_HISTORY.search(_norm(c)) for c in own[x].column_names)
        heads = [r for r in rels if r.target == t.name and len(r.source_cols) == 1 and amount(r.source) and not history(r.source)]
        facts = [(bare(r.source), tuple(r.source_cols)) for r in heads if sum(h.source == r.source for h in heads) == 1]
        headed = {f for f, _ in facts}
        lines = [(bare(r.source), tuple(r.source_cols), bare(r.target), tuple(r.target_cols)) for r in rels
                 if bare(r.target) in headed and bare(r.source) not in headed and amount(r.source)]
        lines = [x for x in lines if sum(y[0] == x[0] for y in lines) == 1]
    domain = _found(names, DOMAINS)
    return ({"system": part, "name": part, "words": (), "table": bare(t.name), "key": tuple(key), "number": key[0],
             "name_column": _found(names, NAMES, concept), "domain": (domain,) if domain else (), "facts": tuple(facts),
             "lines": tuple(lines)},)
