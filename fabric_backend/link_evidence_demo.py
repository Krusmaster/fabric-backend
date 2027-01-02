"""EVID1 (1 January 2027): an invented company in three systems whose column names do not match, with views that use
the tables together, so link_evidence.py has joins to observe and traps to avoid, with a known answer.

SYNTHETIC DEMO DATA. Every company, number and code is made up ("Alpha Cykel AB", "Bravo Cykel AB", ...). No row comes
from a real system, and the table names are plain invented words, not those of any product.

One database, three schemas, one per system, and a fourth with the reporting views somebody wrote over them:

| Schema | System | Tables |
|---|---|---|
| crm | the customer system | kunder, kontakter, koder, säljare |
| erp | the order system | debitor, auftrag, auftrag_pos, artikel, lager_bew |
| bill | the invoicing system | invoice_head, invoice_row |
| rpt | reporting views (definitions only) | ten views, see VIEWS |

The links that are true (TRUTH) are mostly invisible in the names: `erp.auftrag.deb` is the customer of an order,
`bill.invoice_head.payer` is the same customer with leading zeros, `erp.lager_bew.auf + pos` is an order line. The views
use them, which is what link_evidence.py reads.

The traps, each planted as rows and as a view:

- a view that joins wrongly: `rpt.v_orders_by_customer` joins an order's customer number to the CRM's customer number,
  which never match;
- two views that disagree: `rpt.v_invoices` joins an invoice to its customer through `payer`, `rpt.v_invoice_customer`
  through `customer_id`;
- a name that looks right but is wrong: `bill.invoice_head.customer_id` is the invoicing system's own account number;
  some of its values exist as customer numbers by coincidence. `erp.debitor.kund_id` is an old numbering whose every
  value exists in `crm.kunder.kund_id`, and still it is not that customer;
- a join that only holds with a filter: `crm.koder` holds several code lists, and `kod` repeats between them;
- a conversion and leading zeros in the join: `payer` is '000100', `deb_no` is '100';
- a composite key under other names, read through a CTE: `lager_bew.auf + pos`;
- a nested view: `rpt.v_invoice_rows` reads `rpt.v_invoices`;
- views that cannot be read: a PIVOT, and a definition that is not available;
- a column name with odd characters: `[Säljare Nr #]`;
- a view that reads a table outside the three systems (`ext.kalender`).

    tables()   -> {schema: {table: (columns, kinds, rows)}}, as multi_system_demo.tables gives its own
    views()    -> the view definitions as rows of the definitions query (what sql_sums.read returns)
    sqlite()   -> (Schema, execute): the three schemas on one SQLite connection; the definitions query answers views()
    TRUTH      -> the links that are true; FALSE_FRIENDS -> the links that look right and are not
"""
from __future__ import annotations

SCHEMAS = ("crm", "erp", "bill")
SCHEMA = "+".join(SCHEMAS)
NATO = ["Alpha", "Bravo", "Charlie", "Delta", "Echo", "Foxtrot", "Golf", "Hotel", "India", "Juliett", "Kilo", "Lima", "Mike",
        "November", "Oscar", "Papa", "Quebec", "Romeo", "Sierra", "Tango"]
TRADE = ["Cykel", "Verktyg", "Frakt", "Bygg"]

N_KUNDER, N_DEBITOR, N_AUFTRAG, N_ARTIKEL, N_INVOICE = 80, 60, 300, 40, 250

# (source table, source columns, target table, target columns): the links that are true in the rows as they were made
TRUTH = [
    ("crm.kontakter", ["kund_ref"], "crm.kunder", ["kund_nr"]),
    ("crm.kunder", ["segment_kod"], "crm.koder", ["kod"]),                 # only together with koder.typ = the segment list
    ("crm.kunder", ["Säljare Nr #"], "crm.säljare", ["Nr #"]),
    ("erp.debitor", ["crm_ref"], "crm.kunder", ["kund_nr"]),
    ("erp.auftrag", ["deb"], "erp.debitor", ["deb_no"]),
    ("erp.auftrag_pos", ["auf_id"], "erp.auftrag", ["auf_id"]),
    ("erp.auftrag_pos", ["art"], "erp.artikel", ["art_no"]),
    ("erp.lager_bew", ["auf", "pos"], "erp.auftrag_pos", ["auf_id", "pos_nr"]),
    ("bill.invoice_head", ["order_ref"], "erp.auftrag", ["auf_id"]),
    ("bill.invoice_head", ["payer"], "erp.debitor", ["deb_no"]),           # after the leading zeros are removed
    ("bill.invoice_row", ["inv_no"], "bill.invoice_head", ["inv_no"]),
    ("bill.invoice_row", ["item"], "erp.artikel", ["art_no"]),
]
# links that a name or a view suggests and that are NOT true
FALSE_FRIENDS = [
    ("bill.invoice_head", ["customer_id"], "erp.debitor", ["deb_no"]),     # used in a view; the rows say no
    ("erp.auftrag", ["deb"], "crm.kunder", ["kund_nr"]),                   # used in a view; the rows say no
    ("erp.debitor", ["kund_id"], "crm.kunder", ["kund_id"]),               # the same name; every value exists by coincidence
]


def _name(i: int) -> str:
    return f"{NATO[i % len(NATO)]} {TRADE[(i // len(NATO)) % len(TRADE)]} AB"


def _crm_of(d: int) -> int | None:
    """The CRM customer (1-based) of debitor d (0-based); None for the five the CRM does not know."""
    return None if d % 12 == 11 else 1 + (d * 7 + 3) % N_KUNDER


def tables() -> dict:
    """{schema: {table: (columns, kinds, rows)}}; deterministic, plain arithmetic."""
    kunder = [(i, f"K{i:04d}", _name(i), "ABC"[i % 3], 1 + i % 6) for i in range(1, N_KUNDER + 1)]
    kontakter = [(i, None if i % 40 == 0 else f"K{1 + (i * 3) % N_KUNDER:04d}", ["inköp", "ekonomi", "vd"][i % 3])
                 for i in range(1, 121)]
    koder = ([("SEG", k, t) for k, t in (("A", "liten"), ("B", "mellan"), ("C", "stor"))]
             + [("LAND", k, t) for k, t in (("A", "AT"), ("B", "BE"), ("C", "CH"), ("S", "SE"))]
             + [("ROLL", k, t) for k, t in (("B", "beställare"), ("C", "chef"))])
    saljare = [(i, f"Säljare {i}") for i in range(1, 7)]
    debitor = []
    for d in range(N_DEBITOR):
        c = _crm_of(d)
        debitor.append((str(100 + d), None if c is None else f"K{c:04d}", d + 1, _name(c or 60 + d)))
    auftrag = [(5001 + i, str(100 + (i * 11) % N_DEBITOR), f"2026-{1 + i % 12:02d}-{1 + i % 27:02d}") for i in range(N_AUFTRAG)]
    pos, bew = [], []
    for i in range(N_AUFTRAG):
        for p in range(1 + i % 3):
            pos.append((5001 + i, 10 * (p + 1), f"A-{1 + (i + p * 5) % N_ARTIKEL:03d}", 1 + (i + p) % 9))
            for m in range((i + p) % 3):                               # none, one or two stock movements per order line
                bew.append((len(bew) + 1, 5001 + i, 10 * (p + 1), -(1 + (i + p + m) % 9)))
    artikel = [(f"A-{i:03d}", f"Artikel {i}") for i in range(1, N_ARTIKEL + 1)]
    head, rows = [], []
    for i in range(N_INVOICE):
        a = (i * 13) % N_AUFTRAG
        deb = 100 + (a * 11) % N_DEBITOR
        head.append((90001 + i, f"{deb:06d}", None if i % 25 == 0 else 5001 + a, str(90 + (i * 7) % 121), 100.0 + i))
        for r in range(1 + i % 3):
            rows.append((90001 + i, r + 1, f"A-{1 + (i + r * 7) % N_ARTIKEL:03d}", 10.0 * (r + 1)))
    return {
        "crm": {
            "kunder": (["kund_id", "kund_nr", "namn", "segment_kod", "Säljare Nr #"], ["bigint", "string", "string", "string", "bigint"], kunder),
            "kontakter": (["kontakt_id", "kund_ref", "roll"], ["bigint", "string", "string"], kontakter),
            "koder": (["typ", "kod", "text"], ["string", "string", "string"], koder),
            "säljare": (["Nr #", "Namn"], ["bigint", "string"], saljare),
        },
        "erp": {
            "debitor": (["deb_no", "crm_ref", "kund_id", "name1"], ["string", "string", "bigint", "string"], debitor),
            "auftrag": (["auf_id", "deb", "ldat"], ["bigint", "string", "date"], auftrag),
            "auftrag_pos": (["auf_id", "pos_nr", "art", "menge"], ["bigint", "bigint", "string", "bigint"], pos),
            "artikel": (["art_no", "bez"], ["string", "string"], artikel),
            "lager_bew": (["bew_id", "auf", "pos", "qty"], ["bigint", "bigint", "bigint", "bigint"], bew),
        },
        "bill": {
            "invoice_head": (["inv_no", "payer", "order_ref", "customer_id", "total"], ["bigint", "string", "bigint", "string", "decimal"], head),
            "invoice_row": (["inv_no", "row", "item", "amount"], ["bigint", "bigint", "string", "decimal"], rows),
        },
    }


# The reporting views. T-SQL as somebody would write it; nothing here is run by Krusgraph, it is parsed.
VIEWS = {
    "v_order_lines": """CREATE VIEW rpt.v_order_lines AS
SELECT p.auf_id, p.pos_nr, d.name1, ar.bez, p.menge
FROM erp.auftrag_pos AS p
JOIN erp.auftrag AS a ON a.auf_id = p.auf_id
JOIN erp.debitor AS d ON a.deb = d.deb_no
LEFT JOIN erp.artikel ar ON p.art = ar.art_no""",
    "v_stock_moves": """CREATE VIEW rpt.v_stock_moves AS
WITH pos AS (SELECT auf_id, pos_nr, art FROM erp.auftrag_pos)
SELECT b.bew_id, pos.art, b.qty
FROM erp.lager_bew b
JOIN pos ON b.auf = pos.auf_id AND b.pos = pos.pos_nr""",
    "v_customer_360": """CREATE OR ALTER VIEW rpt.v_customer_360 AS
-- one row per customer and contact
SELECT k.kund_nr, k.namn, d.deb_no, c.roll, s.[text] AS segment, sl.Namn AS saljare
FROM crm.kunder k
JOIN erp.debitor d ON d.crm_ref = k.kund_nr
LEFT JOIN crm.kontakter c ON c.kund_ref = k.kund_nr
JOIN crm.koder s ON s.kod = k.segment_kod AND s.typ = 'SEG'
JOIN crm.[säljare] sl ON sl.[Nr #] = k.[Säljare Nr #]""",
    "v_invoices": """CREATE VIEW rpt.v_invoices AS
SELECT h.inv_no, h.total, d.deb_no, d.name1, a.ldat
FROM bill.invoice_head h
JOIN erp.debitor d ON CAST(h.payer AS int) = CAST(d.deb_no AS int)
LEFT JOIN erp.auftrag a ON a.auf_id = h.order_ref
WHERE h.total > 0""",
    "v_invoice_rows": """CREATE VIEW rpt.v_invoice_rows AS
SELECT i.inv_no, i.name1, ar.bez, r.amount
FROM bill.invoice_row r
JOIN rpt.v_invoices i ON i.inv_no = r.inv_no
JOIN erp.artikel ar ON ar.art_no = r.item""",
    "v_invoice_customer": """CREATE VIEW rpt.v_invoice_customer AS
SELECT h.inv_no, d.name1
FROM bill.invoice_head h, erp.debitor d
WHERE h.customer_id = d.deb_no""",
    "v_orders_by_customer": """CREATE VIEW rpt.v_orders_by_customer AS
SELECT k.namn, COUNT(*) AS orders
FROM erp.auftrag a
JOIN crm.kunder k ON a.deb = k.kund_nr
GROUP BY k.namn""",
    "v_orders_by_week": """CREATE VIEW rpt.v_orders_by_week AS
SELECT cal.vecka, COUNT(*) AS orders
FROM erp.auftrag a
JOIN ext.kalender cal ON cal.datum = a.ldat
GROUP BY cal.vecka""",
    "v_sales_pivot": """CREATE VIEW rpt.v_sales_pivot AS
SELECT * FROM (SELECT r.item, h.payer, r.amount FROM bill.invoice_row r JOIN bill.invoice_head h ON h.inv_no = r.inv_no) s
PIVOT (SUM(amount) FOR item IN ([A-001], [A-002])) AS p""",
    "v_margins": None,                                  # the definition is not available to the caller
}


def views(schema: str = "rpt") -> list[dict]:
    """The definitions as rows of the view-definitions query (sql_sums.DEFINITIONS_SQL)."""
    return [{"VIEW_SCHEMA": schema, "VIEW_NAME": n, "VIEW_DEFINITION": sql} for n, sql in VIEWS.items()]


def sqlite(with_views: bool = True):
    """(Schema, execute): the three schemas on one in-memory SQLite connection (multi_system_demo.sqlite does the
    work), tables keyed `schema.table`. The view-definitions query answers views(); the views themselves are not
    created, since only their text is read."""
    from . import sql_sums
    from .multi_system_demo import sqlite as _sqlite
    schema, inner = _sqlite(data=tables())

    def execute(sql: str):
        if sql in (sql_sums.DEFINITIONS_SQL, sql_sums.DEFINITIONS_SQL_INFO):
            execute.definition_reads += 1
            return views() if with_views else []
        execute.statements.append(sql)
        return inner(sql)
    execute.definition_reads = 0
    execute.statements = []
    execute.connection = inner.connection
    return schema, execute
