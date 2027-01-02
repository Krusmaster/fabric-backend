"""VALUE2 (2 January 2027): an invented buying company, Alpha Pumpar AB, with planted traps, as SAP's purchasing tables.

Every row is made up: eight supplier numbers, about fourteen months of purchase orders, their schedule lines and the
goods receipts in the order history. `AS_OF` is the day the sample is read on. The traps are rows, not flags: the
notebook's code has to find them.

    300001  delivers whole and on the day, with a small spread
    300002  about six days late every time, whole
    300003  the first part arrives on time, the rest weeks later (several receipts per line): the simple count calls it on time
    300004  good when it delivers; seven lines were never received and are overdue: leaving them out flatters it
    300005  a wide spread: early, on time and weeks late
    300006  a new supplier with three lines: too few to say
    300007  goods, and service lines that expect no goods receipt
    300008  the delivery date was moved later on many lines: on time by the delivery date, late by the statistical date
    also    a receipt that was cancelled and received again later, a return to the supplier, an order line with three
            schedule lines, a deleted order line, a line closed short, a line closed with nothing received, a line
            that received more than ordered, an order line without a schedule line, and invoice rows in the order
            history, which are not receipts
"""
from __future__ import annotations

import datetime as dt
import random

AS_OF = dt.date(2026, 11, 30)
START = dt.date(2025, 10, 1)
SEED = 20270102
COMPANY = "Alpha Pumpar AB"
# supplier, materials, days between orders, promised days after the order, (mean days late, spread)
SUPPLIERS = [
    ("300001", ("P-1001", "P-1002", "P-1003"), 9, 21, (-2, 1)),
    ("300002", ("P-2001", "P-2002"), 12, 28, (6, 1.5)),
    ("300003", ("P-3001", "P-3002"), 11, 30, (0, 2)),
    ("300004", ("P-4001", "P-4002"), 13, 35, (-3, 1.5)),
    ("300005", ("P-5001", "P-5002"), 12, 25, (4, 14)),
    ("300006", ("P-6001",), 40, 20, (1, 2)),
    ("300007", ("P-7001", "SERVICE"), 14, 14, (-2, 1.5)),
    ("300008", ("P-8001", "P-8002"), 12, 30, (12, 3)),
]


def _d(day: dt.date) -> str:
    return day.strftime("%Y%m%d")


def sap_tables() -> dict:
    rnd = random.Random(SEED)
    ekko, ekpo, eket, ekbe = [], [], [], []
    order_no, doc_no = 4500000000, 5000000000

    def history(ebeln, ebelp, day, qty, side="S", bwart="101", vgabe="1"):
        nonlocal doc_no
        doc_no += 1
        ekbe.append({"MANDT": "100", "EBELN": ebeln, "EBELP": ebelp, "ZEKKN": "00", "VGABE": vgabe, "GJAHR": str(day.year),
                     "BELNR": str(doc_no), "BUZEI": "0001", "BWART": bwart if vgabe == "1" else "", "BUDAT": _d(day), "CPUDT": _d(day),
                     "MENGE": float(qty), "SHKZG": side})

    def order(supplier, day):
        nonlocal order_no
        order_no += 1
        ebeln = str(order_no)
        ekko.append({"MANDT": "100", "EBELN": ebeln, "BUKRS": "1000", "BSTYP": "F", "BSART": "NB", "LIFNR": supplier.zfill(10),
                     "BEDAT": _d(day), "AEDAT": _d(day), "WAERS": "SEK"})
        return ebeln

    def item(ebeln, ebelp, material, qty, **more):
        row = {"MANDT": "100", "EBELN": ebeln, "EBELP": ebelp, "MATNR": material, "WERKS": "1000", "MENGE": float(qty), "MEINS": "ST",
               "LOEKZ": "", "ELIKZ": "", "PSTYP": "0", "WEPOS": "X"}
        row.update(more)
        ekpo.append(row)
        return row

    def line(ebeln, ebelp, etenr, promised, qty, statistical=None):
        eket.append({"MANDT": "100", "EBELN": ebeln, "EBELP": ebelp, "ETENR": etenr, "EINDT": _d(promised),
                     "SLFDT": _d(statistical or promised), "MENGE": float(qty), "WEMNG": 0.0})

    special = {}                                                        # (supplier, nth order): what is planted there
    for n, what in ((6, "cancelled"), (9, "returned"), (12, "three"), (15, "deleted"), (18, "short"), (21, "never"), (24, "over"), (27, "none")):
        special[("300001", n)] = what
    never = {("300004", n) for n in (8, 12, 16, 19, 22, 24, 25)}        # never received, promised before AS_OF
    for supplier, materials, gap, promise_days, (mean, spread) in SUPPLIERS:
        day = (AS_OF - dt.timedelta(days=100) if supplier == "300006" else START) + dt.timedelta(days=rnd.randrange(gap))
        n = 0
        while day <= AS_OF - dt.timedelta(days=4):
            n += 1
            material = materials[n % len(materials)]
            qty = float(rnd.choice((20, 40, 50, 80, 100, 200)))
            ebeln = order(supplier, day)
            promised = day + dt.timedelta(days=promise_days)
            late = round(rnd.gauss(mean, spread))
            arrives = promised + dt.timedelta(days=late)
            what = special.get((supplier, n))
            if material == "SERVICE":                                  # a service line: no goods receipt is expected, only an invoice
                item(ebeln, "00010", "", 1, MEINS="AU", PSTYP="9", WEPOS="")
                line(ebeln, "00010", "0001", promised, 1)
                history(ebeln, "00010", promised + dt.timedelta(days=20), 1, vgabe="2")
            elif what == "deleted":
                item(ebeln, "00010", material, qty, LOEKZ="L")
                line(ebeln, "00010", "0001", promised, qty)
            elif what == "none":                                       # no schedule line at all
                item(ebeln, "00010", material, qty)
                history(ebeln, "00010", arrives, qty)
            elif what == "three":                                      # one order line, three schedule lines a fortnight apart
                item(ebeln, "00010", material, qty * 3)
                for k in range(3):
                    p = promised + dt.timedelta(days=14 * k)
                    line(ebeln, "00010", f"000{k + 1}", p, qty)
                    history(ebeln, "00010", p + dt.timedelta(days=(0, 3, -1)[k]), qty)
            elif (supplier, n) in never or what == "never":
                row = item(ebeln, "00010", material, qty)
                line(ebeln, "00010", "0001", promised, qty)
                if what == "never":
                    row["ELIKZ"] = "X"                                 # closed with nothing received
            else:
                row = item(ebeln, "00010", material, qty)
                stat = None
                if supplier == "300008" and n % 3:                     # the delivery date was moved to about when the goods came
                    stat, promised = promised, arrives + dt.timedelta(days=rnd.choice((0, 0, 1, 2)))
                line(ebeln, "00010", "0001", promised, qty, stat)
                if arrives > AS_OF:
                    pass                                               # not there yet on the day the sample is read
                elif supplier == "300003":                             # a first part on time, the rest weeks later
                    part = qty * rnd.choice((0.2, 0.25, 0.3))
                    history(ebeln, "00010", arrives - dt.timedelta(days=2), part)
                    rest = arrives + dt.timedelta(days=rnd.randrange(16, 34))
                    if rest <= AS_OF:
                        history(ebeln, "00010", rest, qty - part)
                elif what == "cancelled":                              # received, cancelled the day after, received again later
                    history(ebeln, "00010", arrives, qty)
                    history(ebeln, "00010", arrives + dt.timedelta(days=1), qty, side="H", bwart="102")
                    history(ebeln, "00010", arrives + dt.timedelta(days=19), qty)
                elif what == "returned":
                    history(ebeln, "00010", arrives, qty)
                    history(ebeln, "00010", arrives + dt.timedelta(days=5), qty / 4, side="H", bwart="122")
                elif what == "short":
                    history(ebeln, "00010", arrives, qty * 0.8)
                    row["ELIKZ"] = "X"
                elif what == "over":
                    history(ebeln, "00010", arrives, qty * 1.1)
                else:
                    history(ebeln, "00010", arrives, qty)
                    if rnd.random() < 0.6 and arrives + dt.timedelta(days=12) <= AS_OF:   # the invoice is a row of the same table
                        history(ebeln, "00010", arrives + dt.timedelta(days=12), qty, vgabe="2")
            day += dt.timedelta(days=gap + rnd.randrange(-3, 4))
    received = {}
    for h in ekbe:                                                     # EKET's own received quantity, as the system keeps it
        if h["VGABE"] == "1" and h["BWART"] in ("101", "102"):
            received[(h["EBELN"], h["EBELP"])] = received.get((h["EBELN"], h["EBELP"]), 0.0) + (h["MENGE"] if h["SHKZG"] == "S" else -h["MENGE"])
    for e in eket:
        e["WEMNG"] = min(e["MENGE"], received.get((e["EBELN"], e["EBELP"]), 0.0)) if e["ETENR"] == "0001" else 0.0
    return {"EKKO": ekko, "EKPO": ekpo, "EKET": eket, "EKBE": ekbe}


def sqlite(tables: dict | None = None):
    """(Schema, execute) on one in-memory SQLite connection, as a landed copy would be: dates are text, quantities numbers."""
    import sqlite3

    from .schema import Schema
    data = tables or sap_tables()
    con = sqlite3.connect(":memory:")
    info = []
    for name, rows in data.items():
        cols = list(rows[0])
        con.execute(f"CREATE TABLE [{name}] ({', '.join(f'[{c}]' for c in cols)})")
        con.executemany(f"INSERT INTO [{name}] VALUES ({','.join('?' * len(cols))})", [tuple(r[c] for c in cols) for r in rows])
        kinds = {c: ("decimal(15,3)" if isinstance(rows[0][c], float) else "varchar") for c in cols}
        info += [("erp", name, c, kinds[c], i) for i, c in enumerate(cols, 1)]

    def execute(sql: str):
        from .dialects import sqlite_sql
        cur = con.execute(sqlite_sql(sql))
        names = [d[0] for d in cur.description or []]
        return [dict(zip(names, r)) for r in cur.fetchall()]
    execute.connection = con
    return Schema.from_information_schema(info, schema="erp"), execute
