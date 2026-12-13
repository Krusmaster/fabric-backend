"""A larger synthetic SAP order-to-cash demo: 36 months, about 300 customers and 500 materials (round AP2, 18 Nov 2026).

The 17 tables and their columns are exactly those of `sap_demo` (sap_t001 ... sap_adr6), so every tool that runs on the
small demo runs on this one. The small demo covers a few days of October 2026 and a handful of customers: enough for
keys, joins and traps, too little for analyses over time (analysis_plan rightly says forecasting has no history).
This one has 36 calendar months (November 2023 to October 2026) with a trend and a yearly season, customers that
start and stop buying, and materials whose value is skewed (a few carry most of the revenue) and whose demand is steady,
seasonal or sporadic, so ABC/XYZ, RFM and a forecast have something to find.

Every value is made up. Names are "Demo Customer 0042", "Demo Material 0137", "Demo Contact 0007"; streets "Demo Street
42"; e-mail addresses at example.com; telephone numbers "+00 000 0042". No real company, person, address or SAP system
is behind any row; the rows are written from the SAP pack's tables and relationships, not read from SAP.

Deterministic: GENERATOR is plain Python on `random.Random(seed)` using only `random()`, so the same seed gives the same
rows on every machine and Python version. The same text is the code cell of the Fabric notebook (notebook_cells), so
what the tests count is what the notebook writes.

Planted (PLANTED lists each; tests/test_ap2_sap_demo36.py checks them):
  - one orphan: an item (VBAP) of order 0000099999, which does not exist in VBAK;
  - one doubled amount: invoice HEADER_DOUBLED's VBRK.NETWR is twice the sum of its items;
  - a few NULLs: three VBRP.MATNR, two KNA1.ORT01, one VBAK.KNUMV;
  - legitimately blank partner fields in VBPA: contact-person rows (PARVW AP) have a blank KUNNR, customer partner rows a
    blank PARNR, and most rows a blank ADRNR (no address typed into the document); these are no reference, not orphans.

    tables(seed=36)            -> {name: (columns, types, rows)} as sap_demo.tables()
    sqlite(seed=36)            -> (Schema, execute) over the rows in SQLite (prefix sap_), for tests and a local run
    notebook_cells(...)        -> the Fabric notebook's cells: DRY_RUN = True by default, writes only in TARGET_SCHEMA
    notebook_source(...)       -> the notebook as Fabric's notebook-content.py (fabricGitSource)
    notebook_ipynb(...)        -> the same as a Jupyter .ipynb (JSON), for Fabric's Import notebook
    sample(folder)             -> the small CSV sample in examples/sap_demo36/ (the first SAMPLE_CUSTOMERS customers' rows)

    python -m fabric_backend.sap_demo36 --ipynb sap_demo36.ipynb      # write the notebook to import in Fabric
"""
from __future__ import annotations

import csv
import json
from decimal import Decimal
from pathlib import Path

from . import notebook as _nb

SEED = 36
DEFAULT_SCHEMA = "sap_demo36"
PREFIX = "sap_"
REFUSED_SCHEMAS = ("dbo", "sap_silver", "sap_gold", "silver", "gold", "krusgraph", "krusgraph_analysis")
OWNER_MARK = "krusgraph.demo"                     # the table property the notebook sets, and checks before it replaces a table
SAMPLE_CUSTOMERS = 4

# The generator, verbatim in the notebook's code cell. Plain Python and the standard library only.
GENERATOR = r'''
import math
import random
from datetime import date, timedelta
from decimal import Decimal

D = "decimal(15,2)"
FIRST_MONTH, MONTHS = (2023, 11), 36            # November 2023 to October 2026
LAST_DAY = date(2026, 10, 31)
FOREVER, START = "99991231", "00010101"
N_CUSTOMERS, N_MATERIALS = 300, 500
ORPHAN_ORDER = "0000099999"
COLUMNS = {
    "T001": ["MANDT", "BUKRS", "KTOPL", "WAERS", "ADRNR"],
    "TVKO": ["MANDT", "VKORG", "BUKRS", "WAERS"],
    "KNA1": ["MANDT", "KUNNR", "NAME1", "STRAS", "PSTLZ", "ORT01", "LAND1", "TELF1", "ADRNR"],
    "MARA": ["MANDT", "MATNR", "MTART", "MEINS"],
    "MAKT": ["MANDT", "MATNR", "SPRAS", "MAKTX"],
    "VBAK": ["MANDT", "VBELN", "AUART", "VBTYP", "KUNNR", "VKORG", "NETWR", "WAERK", "ERDAT", "AEDAT", "KNUMV"],
    "VBAP": ["MANDT", "VBELN", "POSNR", "MATNR", "NETWR", "WAERK", "KWMENG", "VRKME", "ERDAT"],
    "VBEP": ["MANDT", "VBELN", "POSNR", "ETENR", "EDATU", "WMENG", "VRKME"],
    "LIKP": ["MANDT", "VBELN", "LFART", "KUNNR", "KUNAG", "VKORG", "ERDAT"],
    "LIPS": ["MANDT", "VBELN", "POSNR", "MATNR", "VGBEL", "VGPOS", "LFIMG", "VRKME"],
    "VBRK": ["MANDT", "VBELN", "FKART", "KUNAG", "KUNRG", "VKORG", "BUKRS", "NETWR", "MWSBK", "WAERK", "FKDAT", "KNUMV"],
    "VBRP": ["MANDT", "VBELN", "POSNR", "MATNR", "AUBEL", "AUPOS", "VGBEL", "VGPOS", "NETWR", "FKIMG", "VRKME"],
    "VBFA": ["MANDT", "VBELV", "POSNV", "VBELN", "POSNN", "VBTYP_N", "VBTYP_V", "RFMNG"],
    "VBPA": ["MANDT", "VBELN", "POSNR", "PARVW", "KUNNR", "PARNR", "ADRNR"],
    "KNVK": ["MANDT", "PARNR", "KUNNR", "LIFNR", "NAMEV", "NAME1", "TELF1", "PAFKT"],
    "ADRC": ["CLIENT", "ADDRNUMBER", "DATE_FROM", "NATION", "DATE_TO", "NAME1", "STREET", "POST_CODE1", "CITY1", "COUNTRY"],
    "ADR6": ["CLIENT", "ADDRNUMBER", "PERSNUMBER", "DATE_FROM", "CONSNUMBER", "SMTP_ADDR", "FLGDEFAULT"],
}
DECIMALS = {"VBAK": ("NETWR",), "VBAP": ("NETWR", "KWMENG"), "VBEP": ("WMENG",), "LIPS": ("LFIMG",), "VBRK": ("NETWR", "MWSBK"),
            "VBRP": ("NETWR", "FKIMG"), "VBFA": ("RFMNG",)}


def generate(seed=36):
    """{name: (columns, types, rows)}: the same rows for the same seed, everywhere."""
    rng = random.Random(seed)
    r = rng.random

    def pick(n):                                  # 0 .. n-1
        return min(int(r() * n), n - 1)

    def normal():                                 # Box-Muller on r() only, so no library version changes the rows
        return math.sqrt(-2.0 * math.log(1.0 - r())) * math.cos(2.0 * math.pi * r())

    def weighted(cum):                            # an index by cumulative weights
        x, lo, hi = r() * cum[-1], 0, len(cum) - 1
        while lo < hi:
            mid = (lo + hi) // 2
            if cum[mid] < x:
                lo = mid + 1
            else:
                hi = mid
        return lo

    def num(n, width=10):
        return str(n).zfill(width)

    def money(cents):
        return Decimal(cents) / 100

    def ymd(d):
        return d.strftime("%Y%m%d")

    def month_start(i):
        y, m = FIRST_MONTH[0] + (FIRST_MONTH[1] - 1 + i) // 12, (FIRST_MONTH[1] - 1 + i) % 12 + 1
        return date(y, m, 1)

    t = {name: [] for name in COLUMNS}
    t["T001"].append(("100", "1000", "DEMO", "EUR", "0000000001"))
    t["TVKO"].append(("100", "1000", "1000", "EUR"))
    t["ADRC"].append(("100", "0000000001", START, "", FOREVER, "Demo Company Code", "Demo Street 1", "10000", "Demo City", "DE"))

    # Customers: when they start and stop buying, and how often they buy (a few buy a lot: RFM has something to rank)
    customers = []
    countries = ("DE", "SE", "AT", "NL", "DK")
    for i in range(1, N_CUSTOMERS + 1):
        kunnr, adrnr = num(i), num(100000 + i)
        start = 0 if r() < 0.55 else pick(MONTHS - 3)
        stop = MONTHS if r() < 0.8 else start + 3 + pick(max(1, MONTHS - start - 3))
        rate = 0.15 + 2.5 * r() ** 3                                  # orders per month while active: skewed
        customers.append((kunnr, start, stop, rate))
        city = None if i in (17, 211) else f"Demo City {1 + i % 40}"  # planted: two NULL cities
        country = countries[pick(len(countries))]
        t["KNA1"].append(("100", kunnr, f"Demo Customer {i:04d}", f"Demo Street {i}", f"{10000 + i}", city, country,
                          f"+00 000 {i:04d}", adrnr))
        t["ADRC"].append(("100", adrnr, START, "", FOREVER, f"Demo Customer {i:04d}", f"Demo Street {i}", f"{10000 + i}",
                          city or "Demo City", country))
        t["ADR6"].append(("100", adrnr, "", START, "001", f"orders@customer{i:04d}.example.com", "X"))
        if i % 3 == 0:                                                # a contact person for every third customer
            parnr = num(700000 + i)
            t["KNVK"].append(("100", parnr, kunnr, "", "Demo", f"Contact {i:04d}", f"+00 000 9{i:03d}", "01"))
    contacts = {row[2]: row[1] for row in t["KNVK"]}
    cust_cum, acc = [], 0.0
    for c in customers:
        acc += c[3]
        cust_cum.append(acc)

    # Materials: a skewed price and popularity (ABC), and a demand pattern (XYZ): steady, seasonal or sporadic
    materials = []
    for i in range(1, N_MATERIALS + 1):
        matnr = num(i, 18)
        price = max(150, int(round(math.exp(8.2 + 1.1 * normal()))))  # cents, lognormal: a long tail of dear materials
        popularity = 1.0 / (i ** 0.85)
        pattern = "steady" if r() < 0.45 else ("seasonal" if r() < 0.55 else "sporadic")
        months_on = {m for m in range(MONTHS) if pattern != "sporadic" or r() < 0.3}
        materials.append((matnr, price, popularity, pattern, months_on))
        t["MARA"].append(("100", matnr, "FERT" if i % 4 else "HAWA", "ST"))
        t["MAKT"].append(("100", matnr, "E", f"Demo Material {i:04d}"))
        t["MAKT"].append(("100", matnr, "D", f"Demo Material {i:04d} (D)"))
    mat_cum, acc = [], 0.0
    for m in materials:
        acc += m[2]
        mat_cum.append(acc)

    order_no, delivery_no, invoice_no, knumv = 10000, 80000000, 90000000, 500000
    for month in range(MONTHS):
        first = month_start(month)
        days = (month_start(month + 1) - first).days if month + 1 < MONTHS else 31
        season = 1.0 + 0.3 * math.cos(2.0 * math.pi * (first.month - 11) / 12.0)   # peak in November, low in May
        trend = 1.0 + 0.5 * month / (MONTHS - 1)
        n_orders = int(round(95 * season * trend * (0.9 + 0.2 * r())))
        active = [k for k, c in enumerate(customers) if c[1] <= month < c[2]]
        for _ in range(n_orders):
            k = weighted(cust_cum)
            if k not in active:
                k = active[pick(len(active))]
            kunnr = customers[k][0]
            order_no += 1
            knumv += 1
            vbeln = num(order_no)
            erdat = first + timedelta(days=pick(days))
            items, total = [], 0
            for pos in range(1, 2 + pick(4)):
                for _try in range(20):
                    mi = weighted(mat_cum)
                    if month in materials[mi][4]:
                        break
                matnr, price, _, pattern, _ = materials[mi]
                factor = 1.0 + (0.6 * math.cos(2.0 * math.pi * (first.month - 12) / 12.0) if pattern == "seasonal" else 0.0)
                qty = max(1, int(round((1 + pick(8)) * factor)))
                net = qty * price
                total += net
                items.append((num(pos * 10, 6), matnr, qty, net))
            t["VBAK"].append(("100", vbeln, "TA", "C", kunnr, "1000", money(total), "EUR", ymd(erdat), ymd(erdat),
                              None if order_no == 10077 else num(knumv)))          # planted: one NULL KNUMV
            t["VBPA"].append(("100", vbeln, "000000", "AG", kunnr, "", ""))
            t["VBPA"].append(("100", vbeln, "000000", "WE", kunnr, "", num(900000 + order_no) if order_no % 25 == 0 else ""))
            t["VBPA"].append(("100", vbeln, "000000", "RG", kunnr, "", ""))
            if kunnr in contacts and r() < 0.5:                                    # a contact person: KUNNR blank
                t["VBPA"].append(("100", vbeln, "000000", "AP", "", contacts[kunnr], ""))
            if order_no % 25 == 0:                                                 # an address typed into the order
                t["ADRC"].append(("100", num(900000 + order_no), START, "", FOREVER, "Demo Ship-to", f"Dock {order_no % 97}",
                                  "19999", "Demo Harbour", "DE"))
            for posnr, matnr, qty, net in items:
                t["VBAP"].append(("100", vbeln, posnr, matnr, money(net), "EUR", Decimal(qty), "ST", ymd(erdat)))
                t["VBEP"].append(("100", vbeln, posnr, "0001", ymd(erdat + timedelta(days=7)), Decimal(qty), "ST"))
            delivered = erdat + timedelta(days=2 + pick(9))
            if delivered > LAST_DAY:
                continue                                                           # still open at the end of October 2026
            delivery_no += 1
            likp = num(delivery_no)
            t["LIKP"].append(("100", likp, "LF", kunnr, kunnr, "1000", ymd(delivered)))
            t["VBPA"].append(("100", likp, "000000", "WE", kunnr, "", ""))
            billed = delivered + timedelta(days=pick(4))
            if billed > LAST_DAY:
                for posnr, matnr, qty, net in items:
                    t["LIPS"].append(("100", likp, posnr, matnr, vbeln, posnr, Decimal(qty), "ST"))
                    t["VBFA"].append(("100", vbeln, posnr, likp, posnr, "J", "C", Decimal(qty)))
                continue
            invoice_no += 1
            vbrk = num(invoice_no)
            tax = int(round(total * 0.19))
            t["VBRK"].append(("100", vbrk, "F2", kunnr, kunnr, "1000", "1000", money(total), money(tax), "EUR", ymd(billed),
                              num(knumv + 400000)))
            for posnr, matnr, qty, net in items:
                t["LIPS"].append(("100", likp, posnr, matnr, vbeln, posnr, Decimal(qty), "ST"))
                t["VBRP"].append(("100", vbrk, posnr, matnr, vbeln, posnr, likp, posnr, money(net), Decimal(qty), "ST"))
                t["VBFA"].append(("100", vbeln, posnr, likp, posnr, "J", "C", Decimal(qty)))
                t["VBFA"].append(("100", vbeln, posnr, vbrk, posnr, "M", "C", Decimal(qty)))

    # Planted, at fixed places
    t["VBAP"].append(("100", ORPHAN_ORDER, "000010", materials[0][0], Decimal("10.00"), "EUR", Decimal(1), "ST", "20261015"))
    doubled = 25                                                                   # the 25th invoice's header counts twice
    row = t["VBRK"][doubled]
    t["VBRK"][doubled] = row[:7] + (row[7] * 2,) + row[8:]
    nulls = 0
    for i, row in enumerate(t["VBRP"]):
        if i % 4001 == 1000 and nulls < 3:                                         # three billing items without a material
            t["VBRP"][i] = row[:3] + (None,) + row[4:]
            nulls += 1
    out = {}
    for name, cols in COLUMNS.items():
        kinds = [D if c in DECIMALS.get(name, ()) else "string" for c in cols]
        out[name] = (cols, kinds, t[name])
    return out
'''.strip("\n") + "\n"

_NS: dict = {}
exec(compile(GENERATOR, "<sap_demo36 generator>", "exec"), _NS)
COLUMNS = _NS["COLUMNS"]
ORPHAN_ORDER = _NS["ORPHAN_ORDER"]


def tables(seed: int = SEED) -> dict[str, tuple[list[str], list[str], list[tuple]]]:
    """{name: (columns, types, rows)}, the shape of sap_demo.tables(); decimals as Decimal, dates as 'YYYYMMDD' text."""
    return _NS["generate"](seed)


def planted(seed: int = SEED) -> dict:
    """What GENERATOR plants, found in its own rows (so a changed seed still says where)."""
    t = tables(seed)
    vbrk, vbrp = t["VBRK"][2], t["VBRP"][2]
    items: dict[str, object] = {}
    for row in vbrp:
        items[row[1]] = items.get(row[1], 0) + row[8]
    doubled = [row[1] for row in vbrk if row[1] in items and row[7] == 2 * items[row[1]]]
    return {"orphan": {"table": "VBAP", "VBELN": ORPHAN_ORDER, "missing_in": "VBAK"},
            "doubled_amount": {"table": "VBRK", "VBELN": doubled, "column": "NETWR", "times": 2},
            "nulls": {"VBRP.MATNR": sum(1 for r in vbrp if r[3] is None),
                      "KNA1.ORT01": sum(1 for r in t["KNA1"][2] if r[5] is None),
                      "VBAK.KNUMV": sum(1 for r in t["VBAK"][2] if r[10] is None)},
            "blank_partners": {"VBPA.KUNNR": sum(1 for r in t["VBPA"][2] if r[4] == ""),
                               "VBPA.PARNR": sum(1 for r in t["VBPA"][2] if r[5] == "")}}


def sqlite(seed: int = SEED, prefix: str = PREFIX, schema: str = "sap", data: dict | None = None, indexed: bool = False):
    """(Schema, execute) over the rows in an in-memory SQLite database, like sap_demo.sqlite(); `data` replaces the
    generated tables (the tests change a column or a row). indexed=True (VL2) adds one index per table on its MANDT,
    VBELN and POSNR columns: the same answers, and validate_plan's counting runs in seconds instead of minutes."""
    import sqlite3

    from .dialects import sqlite_sql
    from .schema import Schema
    con = sqlite3.connect(":memory:")
    con.execute(f"ATTACH DATABASE ':memory:' AS {schema}")
    info = []
    for name, (cols, kinds, rows) in (data if data is not None else tables(seed)).items():
        t = prefix + name.lower()
        con.execute(f"CREATE TABLE {schema}.[{t}] ({', '.join(f'[{c}]' for c in cols)})")
        con.executemany(f"INSERT INTO {schema}.[{t}] VALUES ({','.join('?' * len(cols))})",
                        [tuple(float(v) if k != "string" and v is not None else v for v, k in zip(r, kinds)) for r in rows])
        info += [(schema, t, c, "decimal" if k != "string" else "nvarchar", i) for i, (c, k) in enumerate(zip(cols, kinds), 1)]
        on = [c for c in ("MANDT", "VBELN", "POSNR") if c in cols]
        if indexed and on:
            con.execute(f"CREATE INDEX {schema}.[ix_{t}] ON [{t}] ({', '.join(f'[{c}]' for c in on)})")

    def execute(sql: str):
        cur = con.execute(sqlite_sql(sql))
        names = [d[0] for d in cur.description]
        return [dict(zip(names, r)) for r in cur.fetchall()]
    return Schema.from_information_schema(info, schema=schema), execute


# ------------------------------------------------------------------ round SR2: the business-rules extension ----------
# The same rows as tables(), plus what the SAP business-rules checks read (fabric_backend/ddic.py): the Data Dictionary
# tables DD02L, DD03L, DD08L and DD05S for the landed tables, a customer table (Z table) the SAP pack does not know, the
# item category VBAP.PSTYV, and a second client with a few rows under the same document numbers. tables() is unchanged,
# so every test and the notebook on the plain demo keep their numbers; rules_tables() is what the rules tests read.
# Every row is made up: the dictionary rows describe the synthetic tables of this file, in the shape the checks read,
# not copied from an SAP system. RULES_PLANTED says what is planted; rules_planted() finds each one in the rows.

RULES_CLIENT = "200"                      # the second client: a few rows under the same document numbers as client 100
Z_TABLE = "ZORDER_EXT"                    # a customer table: client and order number as its key, two fields of its own
Z_COLUMNS = ["MANDT", "VBELN", "ZZPRIO", "ZZCHANNEL"]
DD_COLUMNS = {
    "DD02L": ["TABNAME", "AS4LOCAL"],
    "DD03L": ["TABNAME", "FIELDNAME", "AS4LOCAL", "POSITION", "KEYFLAG", "ROLLNAME", "CHECKTABLE", "DOMNAME"],
    "DD08L": ["TABNAME", "FIELDNAME", "AS4LOCAL", "CHECKTABLE", "CARDLEFT", "CARD"],
    "DD05S": ["TABNAME", "FIELDNAME", "AS4LOCAL", "PRIMPOS", "FORTABLE", "FORKEY", "CHECKTABLE", "CHECKFIELD"],
    "DD04T": ["ROLLNAME", "DDLANGUAGE", "DDTEXT"],                       # round SR4
    "DD07T": ["DOMNAME", "DDLANGUAGE", "DOMVALUE_L", "DDTEXT"],          # round SR4
}
# The foreign keys the synthetic dictionary declares: (table, field, check table, [(field, check field)], cardinality
# left, cardinality right). The right side is how many rows of the table may point at one check table row (SAP's
# [n,m] notation: 1, C at most one, N at least one, CN any).
RULES_FOREIGN_KEYS = [
    ("VBAP", "VBELN", "VBAK", [("MANDT", "MANDT"), ("VBELN", "VBELN")], "1", "N"),
    ("VBAK", "KUNNR", "KNA1", [("MANDT", "MANDT"), ("KUNNR", "KUNNR")], "1", "N"),     # planted D3: a customer without orders
    ("VBAK", "VKORG", "TVKO", [("MANDT", "MANDT"), ("VKORG", "VKORG")], "1", "CN"),
    ("VBAK", "AUART", "TVAK", [("MANDT", "MANDT"), ("AUART", "AUART")], "1", "CN"),    # SR4: TVAK has landed; an orphan code
    ("VBAP", "PSTYV", "TVAP", [("MANDT", "MANDT"), ("PSTYV", "PSTYV")], "1", "CN"),    # SR4: TVAP has landed
    ("VBAP", "MATNR", "MARA", [("MANDT", "MANDT"), ("MATNR", "MATNR")], "1", "CN"),
    ("TVKO", "BUKRS", "T001", [("MANDT", "MANDT"), ("BUKRS", "BUKRS")], "1", "CN"),
    ("KNA1", "LAND1", "T005", [("MANDT", "MANDT"), ("LAND1", "LAND1")], "1", "CN"),    # T005 has not landed: D6
    ("VBRP", "MATNR", "MAKT", [("MANDT", "MANDT"), ("MATNR", "MATNR")], "1", "CN"),    # not MAKT's whole key: listed only
    (Z_TABLE, "VBELN", "VBAK", [("MANDT", "MANDT"), ("VBELN", "VBELN")], "1", "C"),
]
RULES_PLANTED = {
    "not_in_dictionary": ("VBAK", "AEDAT"),          # a landed column the dictionary does not describe
    "not_landed": ("VBAK", "ERNAM"),                 # a field the dictionary describes that has not landed
    "include_row": ("VBAK", ".INCLUDE"),             # an include row in DD03L: not a field
    "inactive": Z_TABLE,                             # an inactive DD02L row and an inactive DD03L row that marks ZZPRIO as a key
    "client_orphan": "the 4th order's first item in client 200, whose order exists only in client 100",
    "customer_without_orders": "one customer in client 200 with no order",
}
_SAP_KEYS = {"T001": ["MANDT", "BUKRS"], "TVKO": ["MANDT", "VKORG"], "KNA1": ["MANDT", "KUNNR"], "MARA": ["MANDT", "MATNR"],
             "MAKT": ["MANDT", "MATNR", "SPRAS"], "VBAK": ["MANDT", "VBELN"], "VBAP": ["MANDT", "VBELN", "POSNR"],
             "VBEP": ["MANDT", "VBELN", "POSNR", "ETENR"], "LIKP": ["MANDT", "VBELN"], "LIPS": ["MANDT", "VBELN", "POSNR"],
             "VBRK": ["MANDT", "VBELN"], "VBRP": ["MANDT", "VBELN", "POSNR"],
             "VBFA": ["MANDT", "VBELV", "POSNV", "VBELN", "POSNN", "VBTYP_N"], "VBPA": ["MANDT", "VBELN", "POSNR", "PARVW"],
             "KNVK": ["MANDT", "PARNR"], "ADRC": ["CLIENT", "ADDRNUMBER", "DATE_FROM", "NATION"],
             "ADR6": ["CLIENT", "ADDRNUMBER", "PERSNUMBER", "DATE_FROM", "CONSNUMBER"], Z_TABLE: ["MANDT", "VBELN"],
             "BKPF": ["MANDT", "BUKRS", "BELNR", "GJAHR"],
             "TVAK": ["MANDT", "AUART"], "TVAKT": ["MANDT", "SPRAS", "AUART"], "TVAP": ["MANDT", "PSTYV"],
             "TVAPT": ["MANDT", "SPRAS", "PSTYV"]}

# Round SR3: the process flow (fabric_backend/sap_flow.py, rules F1 to F8). VBFA gets the delivery-to-invoice rows the
# plain demo leaves out, VBRK the accounting document it was posted to (BELNR, GJAHR) and BKPF one row per posted
# invoice. Planted, each found by flow_planted():
FLOW_PLANTED = {
    "only_in_references": "the first invoice item's delivery item has no delivery-to-invoice row in VBFA; VBRP.VGBEL says it was invoiced",
    "only_in_flow": "one delivery item (LIPS) whose VGBEL/VGPOS are blank; VBFA still records its order item",
    "partial_delivery": "one order item delivered with one unit less than ordered (LIPS.LFIMG and VBFA.RFMNG)",
    "unit_differs": "one order item whose sales unit (VBAP.VRKME) differs from its delivery's (LIPS.VRKME)",
    "unknown_category": "one VBFA row with a document category (VBTYP_N) that is not in the SAP pack's lists",
    "credit_memo": "one credit memo (VBTYP_N 'O') after an invoice, with its VBRK, VBRP and BKPF rows",
    "not_posted": "the last invoice by billing date has no accounting document (VBRK.BELNR blank)",
}
FLOW_UNKNOWN_CATEGORY = "Y"
FLOW_CREDIT = "0095000001"


def rules_tables(seed: int = SEED) -> dict[str, tuple[list[str], list[str], list[tuple]]]:
    """tables(seed) with the business-rules extension (round SR2): VBAP gets PSTYV, the second client RULES_CLIENT gets a
    few rows, and the Z table and the dictionary tables are added. Deterministic: no random numbers are drawn here."""
    t = tables(seed)
    cols, kinds, rows = t["VBAP"]
    at = cols.index("VRKME") + 1
    t["VBAP"] = (cols[:at] + ["PSTYV"] + cols[at:], kinds[:at] + ["string"] + kinds[at:],
                 [r[:at] + ("TAN",) + r[at:] for r in rows])
    # the second client: the first three orders with their items, customers and materials; T001 and TVKO
    c2 = RULES_CLIENT
    orders = t["VBAK"][2][:3]
    o_ids = {r[1] for r in orders}
    items = [r for r in t["VBAP"][2] if r[1] in o_ids]
    custs = {r[4] for r in orders}
    mats = {r[3] for r in items}
    add = {
        "T001": [(c2,) + r[1:] for r in t["T001"][2]],
        "TVKO": [(c2,) + r[1:] for r in t["TVKO"][2]],
        "KNA1": [(c2,) + r[1:] for r in t["KNA1"][2] if r[1] in custs],
        "MARA": [(c2,) + r[1:] for r in t["MARA"][2] if r[1] in mats],
        "VBAK": [(c2,) + r[1:] for r in orders],
        "VBAP": [(c2,) + r[1:] for r in items],
    }
    spare = next(r for r in t["KNA1"][2] if r[1] not in custs)            # planted: a customer in client 200 with no order
    add["KNA1"].append((c2,) + spare[1:])
    fourth = t["VBAK"][2][3][1]                                            # planted: an item of an order client 200 lacks
    first_item = next(r for r in t["VBAP"][2] if r[1] == fourth)
    add["VBAP"].append((c2,) + first_item[1:])
    add["MARA"] += [(c2,) + r[1:] for r in t["MARA"][2] if r[1] == first_item[3] and r[1] not in mats]
    for name, extra in add.items():
        c, k, r = t[name]
        t[name] = (c, k, r + extra)
    # the Z table: an extension row for every tenth order of client 100
    z = [("100", r[1], str(1 + i % 3), ("WEB", "SHOP", "EDI")[i % 3]) for i, r in enumerate(t["VBAK"][2][:600:10])]
    t[Z_TABLE] = (list(Z_COLUMNS), ["string"] * len(Z_COLUMNS), z)
    _flow(t)
    _terms(t)
    t.update(_dictionary(t))
    return t


def _flow(t: dict) -> None:
    """Round SR3: the delivery-to-invoice rows of VBFA, the accounting documents, and the gaps of FLOW_PLANTED."""
    def col(name, c):
        return t[name][0].index(c)

    def put(name, rows):
        c, k, _ = t[name]
        t[name] = (c, k, rows)
    vbrp, lips, vbfa, vbap = list(t["VBRP"][2]), list(t["LIPS"][2]), list(t["VBFA"][2]), list(t["VBAP"][2])
    # VBFA: delivery item -> invoice item for every delivery-related invoice item, except the first (planted)
    vg, vp, fk = col("VBRP", "VGBEL"), col("VBRP", "VGPOS"), col("VBRP", "FKIMG")
    for i, r in enumerate(r for r in vbrp if r[0] == "100" and r[vg]):
        if i == 0:
            continue                                                          # planted: only in the reference fields
        vbfa.append(("100", r[vg], r[vp], r[1], r[2], "M", "J", r[fk]))
    # planted: a delivery item without its reference fields (the 6th), still in the flow
    lv, lp, lq = col("LIPS", "VGBEL"), col("LIPS", "VGPOS"), col("LIPS", "LFIMG")
    blank = 5
    lips[blank] = lips[blank][:lv] + ("", "") + lips[blank][lp + 1:]
    # planted: a partial delivery (the first delivery item with at least two units, after the one above)
    part = next(i for i, r in enumerate(lips) if i > blank and r[lq] >= 2)
    order, pos = lips[part][lv], lips[part][lp]
    less = lips[part][lq] - 1
    lips[part] = lips[part][:lq] + (less,) + lips[part][lq + 1:]
    vbfa = [r[:7] + (less,) if (r[1], r[2], r[3], r[4], r[5]) == (order, pos, lips[part][1], lips[part][2], "J") else r
            for r in vbfa]
    # planted: an order item whose sales unit differs from its delivery's (the next delivered item of another order)
    other = next(r for i, r in enumerate(lips) if i > part and r[lv] and r[lv] != order)
    ku = col("VBAP", "VRKME")
    vbap = [r[:ku] + ("KAR",) + r[ku + 1:] if (r[0], r[1], r[2]) == ("100", other[lv], other[lp]) else r for r in vbap]
    # planted: a document category no list knows, after the first order item
    first = vbap[0]
    vbfa.append(("100", first[1], first[2], "0070000001", "000010", FLOW_UNKNOWN_CATEGORY, "C", Decimal(1)))
    # VBRK: the accounting document of each invoice, BKPF one row per posted invoice; the last by date not posted
    vbrk_c = t["VBRK"][0]
    bu, fd = vbrk_c.index("BUKRS"), vbrk_c.index("FKDAT")
    vbrk = list(t["VBRK"][2])
    # planted: a credit memo after the first invoice's first item, with its billing rows
    inv = next(r for r in vbrp if r[0] == "100" and r[vg])
    head = next(r for r in vbrk if r[1] == inv[1])
    vbrk.append(head[:1] + (FLOW_CREDIT, "G2") + head[3:])
    vbrp.append(inv[:1] + (FLOW_CREDIT, "000010") + inv[3:vg] + ("", "") + inv[vp + 1:])
    vbfa.append(("100", inv[1], inv[2], FLOW_CREDIT, "000010", "O", "M", inv[fk]))
    last = max(range(len(vbrk)), key=lambda i: (vbrk[i][fd], vbrk[i][1]) if vbrk[i][1] != FLOW_CREDIT else ("", ""))
    with_doc, bkpf = [], []
    for i, r in enumerate(vbrk):
        if i == last:
            with_doc.append(r + ("", ""))
            continue
        belnr, gjahr = f"{9000000000 + i + 1:010d}", r[fd][:4]
        with_doc.append(r + (belnr, gjahr))
        bkpf.append((r[0], r[bu], belnr, gjahr, "VBRK", r[1]))
    t["VBRK"] = (vbrk_c + ["BELNR", "GJAHR"], t["VBRK"][1] + ["string", "string"], with_doc)
    t["BKPF"] = (["MANDT", "BUKRS", "BELNR", "GJAHR", "AWTYP", "AWKEY"], ["string"] * 6, bkpf)
    put("VBRP", vbrp)
    put("LIPS", lips)
    put("VBFA", vbfa)
    put("VBAP", vbap)


# Round SR4: business words and customizing (fabric_backend/sap_terms.py, rules D4, D5 and C1 to C6). The texts are
# written in this file's own words, English and German; they describe the synthetic codes, not an SAP system's.
TERMS_ORDER_TYPES = {"TA": ("Standard order", "Normalauftrag"), "RE": ("Return", "Retoure"), "ZOR": None}   # ZOR: no text
TERMS_ITEM_CATEGORIES = {"TAN": ("Standard item", "Normalposition", "A"), "TANN": ("Free item", "Gratisposition", ""),
                         "ZTAN": ("Own item", "Eigene Position", "A")}           # (English, German, billing relevance)
TERMS_ORDER_TYPE_MISSING = "SO"            # planted: an order type in VBAK that TVAK lacks
TERMS_COMPANY_CODE_DIFFERS = "2000"        # planted: the not posted invoice's company code differs from its sales org's
# The data element texts (DD04T): the demo's DD03L names each field's data element after the field itself.
TERMS_ELEMENTS = {
    "MANDT": ("Client", "Mandant"), "VBELN": ("Sales document", "Verkaufsbeleg"), "POSNR": ("Item", "Position"),
    "KUNNR": ("Customer", "Kunde"), "MATNR": ("Material", "Material"), "AUART": ("Order type", "Auftragsart"),
    "PSTYV": ("Item category", "Positionstyp"), "NETWR": ("Net value", None), "WAERK": ("Document currency", "Belegwaehrung"),
    "ERDAT": ("Created on", "Angelegt am"), "KWMENG": ("Ordered quantity", "Auftragsmenge"),
    "VKORG": ("Sales organization", "Verkaufsorganisation"), "BUKRS": ("Company code", "Buchungskreis"),
    "FKART": ("Billing type", "Fakturaart"), "FKDAT": ("Billing date", "Fakturadatum"),
    "LFIMG": ("Delivered quantity", "Liefermenge"), "VBTYP": ("Document category", "Belegtyp"),
}                                          # planted: NETWR has no German text
TERMS_DOMAIN = "VBTYP"                     # the document category's fixed values (DD07T), on VBAK.VBTYP and VBFA.VBTYP_N/_V
TERMS_DOMAIN_FIELDS = {("VBAK", "VBTYP"), ("VBFA", "VBTYP_N"), ("VBFA", "VBTYP_V"), ("TVAK", "VBTYP")}
TERMS_DOMAIN_VALUES = {"C": "Order", "H": "Return", "J": "Delivery", "K": "Credit memo request", "M": "Invoice",
                       "N": "Invoice cancellation", "O": "Credit memo", "P": "Debit memo", "T": "Return delivery",
                       "U": "Pro forma invoice"}  # the VBFA value FLOW_UNKNOWN_CATEGORY is not declared (D5)
TERMS_PLANTED = {
    "order_type_missing": f"order type {TERMS_ORDER_TYPE_MISSING} on a few orders, not in TVAK (C1)",
    "order_type_unused": "order type RE in TVAK with no order (C5)",
    "order_type_without_text": "order type ZOR in TVAK without a text in TVAKT: shown as its code (C1, C6)",
    "free_items_invoiced": "three free items (TANN, not billing relevant) that have an invoice all the same (C3)",
    "company_code_differs": f"the not posted invoice carries company code {TERMS_COMPANY_CODE_DIFFERS}, its sales organization 1000 (C4)",
    "text_missing_in_german": "NETWR's data element has an English text and no German one (D4)",
    "value_not_declared": f"VBFA.VBTYP_N value {FLOW_UNKNOWN_CATEGORY}, not among the domain's fixed values (D5)",
}


def _terms(t: dict) -> None:
    """Round SR4: TVAK, TVAKT, TVAP and TVAPT for both clients, the order types and item categories on the rows, and the
    gaps of TERMS_PLANTED."""
    clients = ("100", RULES_CLIENT)
    tvak, tvakt, tvap, tvapt = [], [], [], []
    for c in clients:
        for code, text in TERMS_ORDER_TYPES.items():
            tvak.append((c, code, "C" if code != "RE" else "H"))
            if text:
                tvakt += [(c, "E", code, text[0]), (c, "D", code, text[1])]
        for code, (en, de, rel) in TERMS_ITEM_CATEGORIES.items():
            tvap.append((c, code, rel))
            tvapt += [(c, "E", code, en), (c, "D", code, de)]
    t["TVAK"] = (["MANDT", "AUART", "VBTYP"], ["string"] * 3, tvak)
    t["TVAKT"] = (["MANDT", "SPRAS", "AUART", "BEZEI"], ["string"] * 4, tvakt)
    t["TVAP"] = (["MANDT", "PSTYV", "FKREL"], ["string"] * 3, tvap)
    t["TVAPT"] = (["MANDT", "SPRAS", "PSTYV", "VTEXT"], ["string"] * 4, tvapt)
    # order types: every 97th order of client 100 (from the 11th) is the customer's own ZOR, every 499th (from the
    # 101st) the missing SO
    vc, vrows = t["VBAK"][0], list(t["VBAK"][2])
    au = vc.index("AUART")
    for i, r in enumerate(vrows):
        if r[0] != "100":
            continue
        code = TERMS_ORDER_TYPE_MISSING if i >= 100 and (i - 100) % 499 == 0 else "ZOR" if i >= 10 and (i - 10) % 97 == 0 else None
        if code:
            vrows[i] = r[:au] + (code,) + r[au + 1:]
    t["VBAK"] = (vc, t["VBAK"][1], vrows)
    # item categories: ten order items without a delivery and three invoiced ones are free items (TANN); five are ZTAN
    flow = t["VBFA"][2]
    delivered = {(r[0], r[1], r[2]) for r in flow if r[6] == "C" and r[5] == "J"}
    inv_deliv = {(r[0], r[1], r[2]) for r in flow if r[6] == "J" and r[5] == "M"}
    invoiced = {(r[0], r[1], r[2]) for r in flow if r[6] == "C" and r[5] == "J" and (r[0], r[3], r[4]) in inv_deliv}
    pc, prow = t["VBAP"][0], list(t["VBAP"][2])
    ps = pc.index("PSTYV")
    mine = [i for i, r in enumerate(prow) if r[0] == "100" and i >= 20]
    free = [i for i in mine if (prow[i][0], prow[i][1], prow[i][2]) not in delivered][:10]
    free += [i for i in mine[::701] if (prow[i][0], prow[i][1], prow[i][2]) in invoiced][:3]
    own = [i for i in mine[350::1000] if i not in free][:5]
    for i in free:
        prow[i] = prow[i][:ps] + ("TANN",) + prow[i][ps + 1:]
    for i in own:
        prow[i] = prow[i][:ps] + ("ZTAN",) + prow[i][ps + 1:]
    t["VBAP"] = (pc, t["VBAP"][1], prow)
    # the not posted invoice: another company code than its sales organization's
    kc, krow = t["VBRK"][0], list(t["VBRK"][2])
    bel, bu = kc.index("BELNR"), kc.index("BUKRS")
    i = next(i for i, r in enumerate(krow) if not r[bel] and r[1] != FLOW_CREDIT)
    krow[i] = krow[i][:bu] + (TERMS_COMPANY_CODE_DIFFERS,) + krow[i][bu + 1:]
    t["VBRK"] = (kc, t["VBRK"][1], krow)


def _texts() -> dict:
    """DD04T and DD07T rows (round SR4)."""
    dd04 = []
    for el, (en, de) in TERMS_ELEMENTS.items():
        dd04.append((el, "E", en))
        if de:
            dd04.append((el, "D", de))
    dd07 = [(TERMS_DOMAIN, "E", v, txt) for v, txt in TERMS_DOMAIN_VALUES.items()]
    return {"DD04T": dd04, "DD07T": dd07}


def _dictionary(t: dict) -> dict:
    """DD02L, DD03L, DD08L and DD05S describing the landed tables, with the planted gaps of RULES_PLANTED."""
    dd02, dd03, dd08, dd05 = [], [], [], []
    check_of = {(tab, fld): chk for tab, fld, chk, *_ in RULES_FOREIGN_KEYS}
    skip, extra = RULES_PLANTED["not_in_dictionary"], RULES_PLANTED["not_landed"]
    for name in [n for n in t if n in _SAP_KEYS]:
        dd02.append((name, "A"))
        fields = [c for c in t[name][0] if (name, c) != skip]
        if name == extra[0]:
            fields.append(extra[1])
        key = _SAP_KEYS[name]
        ordered = key + [c for c in fields if c not in key]
        for pos, fld in enumerate(ordered, 1):
            dom = TERMS_DOMAIN if (name, fld) in TERMS_DOMAIN_FIELDS else ""
            dd03.append((name, fld, "A", f"{pos:04d}", "X" if fld in key else "", fld, check_of.get((name, fld), ""), dom))
        if name == RULES_PLANTED["include_row"][0]:
            dd03.append((name, RULES_PLANTED["include_row"][1], "A", f"{len(ordered) + 1:04d}", "", "", "", ""))
    z = RULES_PLANTED["inactive"]
    dd02.append((z, "N"))
    dd03.append((z, "ZZPRIO", "N", "0003", "X", "ZZPRIO", "", ""))
    for tab, fld, chk, pairs, left, right in RULES_FOREIGN_KEYS:
        dd08.append((tab, fld, "A", chk, left, right))
        for i, (fk, cf) in enumerate(pairs, 1):
            dd05.append((tab, fld, "A", f"{i:04d}", tab, fk, chk, cf))
    rows = {"DD02L": dd02, "DD03L": dd03, "DD08L": dd08, "DD05S": dd05, **_texts()}
    return {n: (list(DD_COLUMNS[n]), ["string"] * len(DD_COLUMNS[n]), rows[n]) for n in DD_COLUMNS}


def rules_planted(seed: int = SEED) -> dict:
    """What the extension plants, with the counts a check must find, worked out from the rows themselves."""
    t = rules_tables(seed)
    vbak = {(r[0], r[1]) for r in t["VBAK"][2]}
    vbap = t["VBAP"][2]
    orphans = sorted({(r[0], r[1]) for r in vbap if (r[0], r[1]) not in vbak})
    orphan_rows = sum(1 for r in vbap if (r[0], r[1]) not in vbak)
    no_client = sum(1 for r in vbap if r[1] not in {v for _, v in vbak})
    kna1 = {(r[0], r[1]) for r in t["KNA1"][2]}
    with_orders = {(r[0], r[4]) for r in t["VBAK"][2]}
    landed = set(t)
    return {
        "orphans_vbap_vbak": {"rows": orphan_rows, "orders": [list(o) for o in orphans],
                              "rows_without_client": no_client},
        "customers_without_orders": sum(1 for k in kna1 if k not in with_orders),
        "missing_check_tables": sorted({chk for _, _, chk, *_ in RULES_FOREIGN_KEYS if chk not in landed}),
        "not_whole_key": [("VBRP", "MATNR", "MAKT")],
        "z_key": list(_SAP_KEYS[Z_TABLE]),
        **{k: v for k, v in RULES_PLANTED.items() if k in ("not_in_dictionary", "not_landed", "include_row", "inactive")},
    }


def flow_planted(seed: int = SEED) -> dict:
    """The facit of the flow rules (round SR3), worked out in Python from the rows, not by sap_flow's SQL: per client the
    order items with a delivery (F1), the delivery items with an invoice (F2), the invoices with an accounting document
    (F3), the pairs only in the flow or only in the reference fields (F4), the quantities (F5), the unknown category
    (F7) and the credits (F8). Categories: order C, delivery J, invoice M, credit O (the only ones the demo writes)."""
    t = rules_tables(seed)
    flow = t["VBFA"][2]
    step = lambda v, n: {(r[0], r[1], r[2]) for r in flow if r[6] == v and r[5] == n}          # noqa: E731
    delivered, invoiced = step("C", "J"), step("J", "M")
    vbap, lips = t["VBAP"][2], t["LIPS"][2]

    def stair(rows, with_next):
        per = {}
        for r in rows:
            c = per.setdefault(r[0], {"rows": 0, "with_next": 0})
            c["rows"] += 1
            c["with_next"] += (r[0], r[1], r[2]) in with_next
        return per
    vbrk_c = t["VBRK"][0]
    bel = vbrk_c.index("BELNR")
    credit_docs = {(r[0], r[3]) for r in flow if r[5] == "O"}
    bkpf = {(r[0], r[1], r[2], r[3]) for r in t["BKPF"][2]}
    bu, gj = vbrk_c.index("BUKRS"), vbrk_c.index("GJAHR")
    invoices = [r for r in t["VBRK"][2] if (r[0], r[1]) not in credit_docs]
    posted = {(r[0], r[1], "") for r in invoices if r[bel] and (r[0], r[bu], r[bel], r[gj]) in bkpf}
    l_pairs = {(r[0], r[4], r[5], r[1], r[2]) for r in lips if r[4]}
    f_pairs = {(r[0], r[1], r[2], r[3], r[4]) for r in flow if r[6] == "C" and r[5] == "J"}
    vbrp = t["VBRP"][2]
    credit_items = {(r[0], r[3]) for r in flow if r[5] == "O"}
    p_pairs = {(r[0], r[6], r[7], r[1], r[2]) for r in vbrp if r[6] and (r[0], r[1]) not in credit_items}
    i_pairs = {(r[0], r[1], r[2], r[3], r[4]) for r in flow if r[6] == "J" and r[5] == "M"}
    qty, unit = {}, {}
    lips_unit = {(r[0], r[1], r[2]): r[7] for r in lips}
    for r in flow:
        if r[6] == "C" and r[5] == "J":
            k = (r[0], r[1], r[2])
            qty[k] = qty.get(k, 0) + r[7]
            unit.setdefault(k, set()).add(lips_unit.get((r[0], r[3], r[4])))
    kw, vr = t["VBAP"][0].index("KWMENG"), t["VBAP"][0].index("VRKME")
    f5 = {"partly": 0, "fully": 0, "over": 0, "not_counted_unit_differs": 0}
    for r in vbap:
        k = (r[0], r[1], r[2])
        if k not in qty:
            continue
        if unit[k] != {r[vr]}:
            f5["not_counted_unit_differs"] += 1
        else:
            f5["partly" if qty[k] < r[kw] else "fully" if qty[k] == r[kw] else "over"] += 1
    return {"F1": stair(vbap, delivered), "F2": stair(lips, invoiced),
            "F3": stair([(r[0], r[1], "") for r in invoices], posted),
            "F4": {"delivery": {"only_in_flow": len(f_pairs - l_pairs), "only_in_reference_fields": len(l_pairs - f_pairs)},
                   "invoice": {"only_in_flow": len(i_pairs - p_pairs), "only_in_reference_fields": len(p_pairs - i_pairs)}},
            "F5": f5, "F7": {FLOW_UNKNOWN_CATEGORY: sum(1 for r in flow if r[5] == FLOW_UNKNOWN_CATEGORY)},
            "F8": {"O": sum(1 for r in flow if r[5] == "O")}, "planted": dict(FLOW_PLANTED)}


def terms_planted(seed: int = SEED) -> dict:
    """The facit of the terms and customizing rules (round SR4), worked out in Python from the rows: per order type and
    item category the rows, the codes without customizing or text, unused and customer codes (C1, C2, C5, C6), the free
    items with and without an invoice (C3), the invoices whose company code differs from their sales organization's
    (C4), the data element texts per language (D4) and the values outside the domain (D5). Client 100, language E."""
    t = rules_tables(seed)

    def per(table, col):
        c = t[table][0].index(col)
        out = {}
        for r in t[table][2]:
            if r[0] == "100":
                out[r[c]] = out.get(r[c], 0) + 1
        return out
    codes = lambda table, col: {r[t[table][0].index(col)] for r in t[table][2] if r[0] == "100"}      # noqa: E731
    texts = lambda table, col: {r[2] for r in t[table][2] if r[0] == "100" and r[1] == "E"}           # noqa: E731
    flow = t["VBFA"][2]
    inv_deliv = {(r[0], r[1], r[2]) for r in flow if r[6] == "J" and r[5] == "M"}
    invoiced = {(r[0], r[1], r[2]) for r in flow if r[6] == "C" and r[5] == "J" and (r[0], r[3], r[4]) in inv_deliv}
    invoiced |= {(r[0], r[1], r[2]) for r in flow if r[6] == "C" and r[5] == "M"}
    ps = t["VBAP"][0].index("PSTYV")
    not_relevant = {r[1] for r in t["TVAP"][2] if r[0] == "100" and not r[2]}
    free = [(r[0], r[1], r[2]) for r in t["VBAP"][2] if r[ps] in not_relevant and r[0] == "100"]
    tvko = {(r[0], r[1]): r[2] for r in t["TVKO"][2]}
    kc = t["VBRK"][0]
    vk, bu = kc.index("VKORG"), kc.index("BUKRS")
    differ = sorted(r[1] for r in t["VBRK"][2] if (r[0], r[vk]) in tvko and tvko[(r[0], r[vk])] != r[bu])
    dd04 = {}
    for el, lang, _ in t["DD04T"][2]:
        dd04.setdefault(lang, set()).add(el)
    landed = [(r[0], r[1]) for r in t["DD03L"][2] if r[2] == "A" and not r[1].startswith(".") and r[0] in t
              and r[1] in t[r[0]][0]]
    declared = {r[2] for r in t["DD07T"][2] if r[0] == TERMS_DOMAIN}
    undeclared = {}
    for table, col in sorted(TERMS_DOMAIN_FIELDS):
        c = t[table][0].index(col)
        for r in t[table][2]:
            v = r[c]
            if v and v not in declared:
                undeclared[(table, col, v)] = undeclared.get((table, col, v), 0) + 1
    out = {}
    for kind, (table, col, cust, text) in {"order_type": ("VBAK", "AUART", "TVAK", "TVAKT"),
                                           "item_category": ("VBAP", "PSTYV", "TVAP", "TVAPT")}.items():
        rows, known = per(table, col), codes(cust, col)
        out[kind] = {"rows": rows, "not_in_customizing": {c: n for c, n in rows.items() if c not in known},
                     "without_text": sorted(known - texts(text, col)), "unused": sorted(known - set(rows)),
                     "customer_own": sorted(c for c in known if c[:1] in ("Z", "Y"))}
    return {**out,
            "C3": {"follow": sum(1 for k in free if k not in invoiced), "do_not_follow": sum(1 for k in free if k in invoiced)},
            "C4": {"invoices_differ": differ},
            "D4": {"fields": len(landed), "with_text": {lang: sum(1 for _, f in landed if f in els) for lang, els in dd04.items()},
                   "missing_in_D": sorted(set(dd04["E"]) - set(dd04["D"]))},
            "D5": {f"{a}.{b}": {v: n} for (a, b, v), n in undeclared.items()},
            "planted": dict(TERMS_PLANTED)}


def rules_sqlite(seed: int = SEED, prefix: str = PREFIX, schema: str = "sap", data: dict | None = None):
    """(Schema, execute) over rules_tables() in SQLite, like sqlite()."""
    return sqlite(seed, prefix, schema, data if data is not None else rules_tables(seed))


RULES_SAMPLE_TABLES = ("DD02L", "DD03L", "DD08L", "DD05S", Z_TABLE, "DD04T", "DD07T", "TVAK", "TVAKT", "TVAP", "TVAPT")


def rules_sample(folder: str | Path, seed: int = SEED) -> list[Path]:
    """The extension's own tables as CSV (examples/sap_demo36/rules/): the dictionary rows and the Z table."""
    t = rules_tables(seed)
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    written = []
    for name in RULES_SAMPLE_TABLES:
        cols, _, rows = t[name]
        path = folder / f"{name}.csv"
        with path.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(cols)
            w.writerows(["" if v is None else str(v) for v in r] for r in rows)
        written.append(path)
    return written


# ------------------------------------------------------------------ the Fabric notebook --------------------------------

def _py(v) -> str:
    return json.dumps(v)


def notebook_cells(target_schema: str = DEFAULT_SCHEMA, seed: int = SEED, prefix: str = PREFIX) -> list[tuple[str, str]]:
    """The notebook: a markdown cell, the parameters (DRY_RUN = True: generate and count, write nothing), the generator
    (GENERATOR verbatim) and the write cell. It writes only <TARGET_SCHEMA>.<prefix><table>, refuses dbo and the
    silver/gold schemas, and replaces a table only when this notebook wrote it (table property krusgraph.demo)."""
    intro = ("# Krusgraph synthetic SAP demo, 36 months (sap_demo36)\n\n"
             "Synthetic, SAP-shaped, not SAP data: every name, address and e-mail address is made up (example.com). "
             "Generated by `fabric_backend/sap_demo36.py` (round AP2). The 17 tables and columns of the small SAP demo, with "
             "36 monthly periods (November 2023 to October 2026), about 300 customers and 500 materials, a few planted "
             "quality issues (one orphan item, one doubled header amount, a few NULLs) and legitimately blank partner "
             "fields in VBPA.\n\n"
             "**DRY_RUN = True** (the default) generates the rows and prints the counts; nothing is written. Set "
             "DRY_RUN = False to write Delta tables in TARGET_SCHEMA only. dbo and the silver/gold schemas are refused, "
             "and a table this notebook did not write is never replaced.")
    params = (f"DRY_RUN = True                 # True: generate and count only; False: write the tables\n"
              f"TARGET_SCHEMA = {_py(target_schema)}   # a new schema of this lakehouse; never dbo, sap_silver or sap_gold\n"
              f"PREFIX = {_py(prefix)}               # table names: {prefix}vbak, {prefix}kna1, ...\n"
              f"SEED = {int(seed)}                     # the same seed gives the same rows")
    write = f'''# Write the tables (only when DRY_RUN is False), each as a Delta table in TARGET_SCHEMA.
from pyspark.sql.types import DecimalType, StringType, StructField, StructType

REFUSED = {_py(list(REFUSED_SCHEMAS))}
OWNER = "sap_demo36"
if TARGET_SCHEMA.lower() in REFUSED:
    raise ValueError(f"TARGET_SCHEMA {{TARGET_SCHEMA}} is refused: choose a new schema such as sap_demo36. Nothing was written.")

data = generate(SEED)
for name, (cols, kinds, rows) in data.items():
    print(f"{{PREFIX}}{{name.lower():6}} {{len(rows):7}} rows")
TABLE_FORMAT = globals().get("TABLE_FORMAT", "delta")


def q(*parts):
    return ".".join("`" + p.replace("`", "``") + "`" for p in parts)


def ours_or_absent(name):
    if not spark.catalog.tableExists(name):
        return True
    props = {{r[0]: r[1] for r in spark.sql(f"SHOW TBLPROPERTIES {{name}}").collect()}}
    return props.get("{OWNER_MARK}") == OWNER


if DRY_RUN:
    print("DRY_RUN = True: nothing was written. Set DRY_RUN = False to write", len(data), "tables in", TARGET_SCHEMA)
else:
    targets = {{name: q(TARGET_SCHEMA, PREFIX + name.lower()) for name in data}}
    foreign = [t for t in targets.values() if not ours_or_absent(t)]
    if foreign:
        raise ValueError("these tables exist and were not written by this notebook: " + ", ".join(foreign) + ". Nothing was written.")
    spark.sql(f"CREATE SCHEMA IF NOT EXISTS {{q(TARGET_SCHEMA)}}")
    for name, (cols, kinds, rows) in data.items():
        schema = StructType([StructField(c, DecimalType(15, 2) if k != "string" else StringType(), True) for c, k in zip(cols, kinds)])
        df = spark.createDataFrame(rows, schema)
        df.write.mode("overwrite").format(TABLE_FORMAT).option("overwriteSchema", "true").saveAsTable(targets[name])
        spark.sql(f"ALTER TABLE {{targets[name]}} SET TBLPROPERTIES ('{OWNER_MARK}' = '{{OWNER}}')")
        print(targets[name], spark.read.table(targets[name]).count(), "rows written")'''
    return [("markdown", intro), ("parameters", params), ("code", "# The generator (fabric_backend/sap_demo36.py, GENERATOR).\n" + GENERATOR),
            ("code", write)]


def notebook_source(target_schema: str = DEFAULT_SCHEMA, seed: int = SEED, workspace_id: str = "", lakehouse_id: str = "",
                    lakehouse_name: str = "") -> str:
    """notebook-content.py (fabricGitSource); with a lakehouse id, attached to it as the default lakehouse."""
    return _nb.fabric_source(notebook_cells(target_schema, seed), _nb.notebook_metadata(workspace_id, lakehouse_id, lakehouse_name))


def notebook_ipynb(target_schema: str = DEFAULT_SCHEMA, seed: int = SEED) -> dict:
    """The same cells as a Jupyter notebook (nbformat 4), for Fabric's Import notebook; the parameters cell is tagged."""
    return ipynb(notebook_cells(target_schema, seed))


def ipynb(cells: list[tuple[str, str]]) -> dict:
    """Cells as a Jupyter notebook (nbformat 4.5) with the Synapse PySpark kernel Fabric uses; a parameters cell carries
    the "parameters" tag, as Fabric's toggle parameter cell does. Valid JSON; ids are the cell's position."""
    out = []
    for i, (kind, text) in enumerate(cells):
        lines = text.splitlines(keepends=True)
        if kind == "markdown":
            out.append({"cell_type": "markdown", "id": f"cell-{i}", "metadata": {}, "source": lines})
        else:
            out.append({"cell_type": "code", "id": f"cell-{i}", "execution_count": None, "outputs": [], "source": lines,
                        "metadata": {"tags": ["parameters"]} if kind == "parameters" else {}})
    return {"nbformat": 4, "nbformat_minor": 5, "cells": out,
            "metadata": {"kernel_info": {"name": "synapse_pyspark"}, "language_info": {"name": "python"},
                         "kernelspec": {"name": "synapse_pyspark", "display_name": "Synapse PySpark"}}}


def sample(folder: str | Path, seed: int = SEED) -> list[Path]:
    """The small CSV sample kept in the repository (examples/sap_demo36/): every row that belongs to the first
    SAMPLE_CUSTOMERS customers (their master data, orders, deliveries, invoices, flow and partners) plus T001 and TVKO.
    Text as text (leading zeros kept), decimals as written, NULL as an empty field."""
    t = tables(seed)
    keep_cust = {r[1] for r in t["KNA1"][2][:SAMPLE_CUSTOMERS]}
    orders = {r[1] for r in t["VBAK"][2] if r[4] in keep_cust}
    deliveries = {r[1] for r in t["LIKP"][2] if r[3] in keep_cust}
    invoices = {r[1] for r in t["VBRK"][2] if r[4] in keep_cust}
    docs = orders | deliveries | invoices
    mats = {r[3] for r in t["VBAP"][2] if r[1] in orders}
    addr = {r[8] for r in t["KNA1"][2] if r[1] in keep_cust} | {r[6] for r in t["VBPA"][2] if r[1] in docs and r[6]}
    keep = {"T001": lambda r: True, "TVKO": lambda r: True, "KNA1": lambda r: r[1] in keep_cust, "MARA": lambda r: r[1] in mats,
            "MAKT": lambda r: r[1] in mats, "VBAK": lambda r: r[1] in orders, "VBAP": lambda r: r[1] in orders,
            "VBEP": lambda r: r[1] in orders, "LIKP": lambda r: r[1] in deliveries, "LIPS": lambda r: r[1] in deliveries,
            "VBRK": lambda r: r[1] in invoices, "VBRP": lambda r: r[1] in invoices, "VBFA": lambda r: r[1] in orders,
            "VBPA": lambda r: r[1] in docs, "KNVK": lambda r: r[2] in keep_cust, "ADRC": lambda r: r[1] in addr or r[1] == "0000000001",
            "ADR6": lambda r: r[1] in addr}
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    written = []
    for name, (cols, kinds, rows) in t.items():
        path = folder / f"{name}.csv"
        with path.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(cols)
            w.writerows(["" if v is None else str(v) for v in r] for r in rows if keep[name](r))
        written.append(path)
    return written


def main(argv: list[str] | None = None) -> None:
    import argparse
    ap = argparse.ArgumentParser(prog="python -m fabric_backend.sap_demo36", description=__doc__.splitlines()[0])
    ap.add_argument("--ipynb", help="write the Fabric notebook as .ipynb (Import notebook in Fabric)")
    ap.add_argument("--source", help="write the notebook as notebook-content.py (fabricGitSource)")
    ap.add_argument("--sample", help="write the small CSV sample into this folder")
    ap.add_argument("--rules-sample", help="write the business-rules extension's own tables (round SR2) into this folder")
    ap.add_argument("--schema", default=DEFAULT_SCHEMA, help=f"TARGET_SCHEMA in the notebook (default {DEFAULT_SCHEMA})")
    a = ap.parse_args(argv)
    if a.ipynb:
        Path(a.ipynb).write_text(json.dumps(notebook_ipynb(a.schema), indent=1) + "\n", encoding="utf-8")
    if a.source:
        Path(a.source).write_text(notebook_source(a.schema), encoding="utf-8")
    if a.sample:
        sample(a.sample)
    if a.rules_sample:
        rules_sample(a.rules_sample)
    if not (a.ipynb or a.source or a.sample or a.rules_sample):
        for name, (cols, kinds, rows) in tables().items():
            print(f"{PREFIX}{name.lower():6} {len(rows):7} rows")


if __name__ == "__main__":
    main()
