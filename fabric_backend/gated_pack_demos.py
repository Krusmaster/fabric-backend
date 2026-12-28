"""SWALL3 (28 December 2026): the synthetic rows behind the manifests of the knowledge packs an operator switch turns on
(sie4, bank_files, peppol_bis3, zendesk, fortnox; docs/PACKS.md). SYS5: odoo, stripe, woocommerce and dolibarr too, from
card3_demos.

A pack manifest names a module that builds the pack's tables with rows (`fixtures`). The rows of these five exist
already, each in its own round's module: the two SIE files, the bank files, the Peppol invoices and the Zendesk and
Fortnox parts of the multi-system demo. This module gives each of them the shape the manifests' tests read:

    <pack>_tables()  -> {table: (columns, types, rows)}, the pack's own tables only
    <pack>_sqlite()  -> (Schema, execute) over those rows in an in-memory SQLite database
    <PACK>_EXPECTED  -> the number of tables and rows, and what the rows plant for the check that joins see

Every company, person, number and amount is invented. Nothing here reads a switch or connects to anything.
"""
from __future__ import annotations


def _columns(rows: list[dict], cols: list[str]) -> list[str]:
    """A type per column, from its values: decimal for an amount, bigint for a whole number, else string."""
    from decimal import Decimal
    out = []
    for c in cols:
        v = next((r.get(c) for r in rows if r.get(c) is not None), None)
        out.append("decimal(38,6)" if isinstance(v, (Decimal, float)) else "boolean" if isinstance(v, bool)
                   else "bigint" if isinstance(v, int) else "string")
    return out


def _from_dicts(tables: dict[str, list[dict]], names: dict[str, list[str]]) -> dict:
    """Parsed files' tables ({table: [row as a dict]}) in the demo shape, with the parser's own column order."""
    def plain(v, kind):
        return v if v is None or kind != "string" else str(v)
    out = {}
    for name, cols in names.items():
        rows, kinds = tables.get(name) or [], _columns(tables.get(name) or [], cols)
        out[name] = (list(cols), kinds, [tuple(plain(r.get(c), k) for c, k in zip(cols, kinds)) for r in rows])
    return out


def _sqlite(schema: str, tables: dict):
    from . import multi_system_demo
    return multi_system_demo.sqlite(data={schema: tables})


def sie4_tables() -> dict:
    from . import sie4, sie_parse
    return _from_dicts(sie4.read(sie4.demo_files())["tables"], sie_parse.TABLES)


def sie4_sqlite():
    return _sqlite("sie", sie4_tables())


def bank_files_tables() -> dict:
    from . import bank_files, bank_parse
    return _from_dicts(bank_files.flatten(bank_files.demo_files())["tables"], bank_parse.TABLES)


def bank_files_sqlite():
    return _sqlite("bank", bank_files_tables())


def peppol_bis3_tables() -> dict:
    from . import peppol
    return peppol.demo_tables()["peppol"]


def peppol_bis3_sqlite():
    return _sqlite("peppol", peppol_bis3_tables())


def zendesk_tables() -> dict:
    from . import multi_system_demo as demo
    return demo.tables(schemas=("zendesk",))["zendesk"]


def zendesk_sqlite():
    """The schema is named zendesk: ordinary names (tickets, users) are read as Zendesk's only in such a schema."""
    return _sqlite("zendesk", zendesk_tables())


def fortnox_tables() -> dict:
    """The first Fortnox company. A payment's InvoiceNumber is a whole number in the API and the invoice's DocumentNumber
    is text; T-SQL converts when it compares them and SQLite does not, so here it is text on both sides."""
    from . import multi_system_demo as demo
    out = dict(demo.tables(schemas=demo.FORTNOX_PAYMENTS, payments=True)["fortnox"])
    cols, kinds, rows = out["invoicepayments"]
    i = cols.index("InvoiceNumber")
    out["invoicepayments"] = (cols, [*kinds[:i], "string", *kinds[i + 1:]],
                              [(*r[:i], str(r[i]), *r[i + 1:]) for r in rows])
    return out


def fortnox_sqlite():
    return _sqlite("fortnox", fortnox_tables())


def _five(pack: str) -> dict:
    """SYS5: the pack's own tables in card3_demos (Odoo's order-to-invoice bridge is one; WooCommerce's schema is `woo`)."""
    from . import card3_demos
    return card3_demos.BUILD[{"woocommerce": "woo"}.get(pack, pack)]()


def odoo_tables() -> dict:
    return _five("odoo")


def odoo_sqlite():
    return _sqlite("odoo", odoo_tables())


def stripe_tables() -> dict:
    return _five("stripe")


def stripe_sqlite():
    return _sqlite("stripe", stripe_tables())


def woocommerce_tables() -> dict:
    return _five("woocommerce")


def woocommerce_sqlite():
    return _sqlite("woo", woocommerce_tables())


def dolibarr_tables() -> dict:
    return _five("dolibarr")


def dolibarr_sqlite():
    return _sqlite("dolibarr", dolibarr_tables())


# What validate_plan's checks find on the rows: no row whose link finds nothing, and the links
# with no value to count.
SIE4_EXPECTED = {"tables": 12, "rows": 66, "orphans": {}, "no_value": [("SIE_DIMENSION", "PARENT_DIM_NO")]}
BANK_FILES_EXPECTED = {"tables": 6, "rows": 45, "orphans": {}, "no_value": []}
PEPPOL_BIS3_EXPECTED = {"tables": 6, "rows": 26, "orphans": {}, "no_value": []}
ZENDESK_EXPECTED = {"tables": 3, "rows": 115, "orphans": {}, "no_value": []}
FORTNOX_EXPECTED = {"tables": 5, "rows": 43, "orphans": {}, "no_value": []}
# SYS5
ODOO_EXPECTED = {"tables": 13, "rows": 216, "orphans": {}, "no_value": []}
STRIPE_EXPECTED = {"tables": 9, "rows": 68, "orphans": {}, "no_value": []}
WOOCOMMERCE_EXPECTED = {"tables": 6, "rows": 113, "orphans": {}, "no_value": []}
DOLIBARR_EXPECTED = {"tables": 9, "rows": 137, "orphans": {}, "no_value": []}
