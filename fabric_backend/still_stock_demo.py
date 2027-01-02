"""VALUE2 (2 January 2027): an invented wholesaler, Beta Lager AB, with planted traps, as SAP's inventory tables.

Every row is made up: two plants, a year of goods movements, the stock per storage location and a price per item and
valuation area. `AS_OF` is the day the sample is read on. The traps are rows, not flags: the notebook's code has to
find them.

    A-...   in use: receipts and issues all year (some issues with a movement type of the company's own, Z61)
    B-...   still, and nothing has moved: both lists name them
    C-...   still, but moved between the two plants or between storage locations last month: a transfer is not use
    D-...   still, but bought again last month: a receipt is not use
    E-...   still, but an issue was posted by mistake and cancelled last month: a cancelled issue is not use
    F-...   still, and a part was scrapped last month: scrapping is not use
    N-...   new: first received a few weeks ago, no use yet
    SP-...  spare parts kept for a breakdown: they should lie still, and are on the list the person gives
    H-...   stock, and no movement at all in the year read: the history starts after the stock was built
    also    prices per 100 and per 1 000 units, standard and moving average prices, an item with two valuation types,
            an item without a valuation row, an item whose stock is zero, movements entered in boxes (the quantity in
            the base unit is another number), and stock in several storage locations and in blocked stock
"""
from __future__ import annotations

import datetime as dt
import random

AS_OF = dt.date(2026, 11, 30)
START = dt.date(2025, 12, 1)
SEED = 20270102
COMPANY = "Beta Lager AB"
PLANTS = ("1000", "2000")
EXPECTED_STILL = ("SP-01", "SP-02", "SP-03", "SP-04")


def _rows():
    rnd = random.Random(SEED)
    moves, stock, prices = [], {}, []
    doc = [4900000000]

    def post(day, lines):
        """One material document: (material, plant, location, type, S or H, quantity, boxes of)."""
        doc[0] += 1
        for n, (material, plant, loc, bwart, shkzg, qty, box) in enumerate(lines, 1):
            moves.append({"MBLNR": str(doc[0]), "MJAHR": str(day.year), "ZEILE": f"{n:04d}", "BUDAT": day, "BWART": bwart, "MATNR": material,
                          "WERKS": plant, "LGORT": loc, "SHKZG": shkzg, "MENGE": float(qty), "MEINS": "ST",
                          "ERFMG": float(qty) / box, "ERFME": "KAR" if box > 1 else "ST"})
            key = (material, plant, loc)
            stock[key] = stock.get(key, 0.0) + (qty if shkzg == "S" else -qty)

    def price(material, plant, each, unit=1, control="S", types=()):
        for bwtar in ("",) + tuple(types):
            prices.append({"MATNR": material, "BWKEY": plant, "BWTAR": bwtar, "VPRSV": control, "PEINH": float(unit),
                           "STPRS": round(each * unit, 2) if control == "S" else 0.0, "VERPR": round(each * unit, 2) if control == "V" else 0.0,
                           "LBKUM": 0.0, "SALK3": 0.0})

    def ago(days):
        return AS_OF - dt.timedelta(days=days)

    def item(name, plant, opening, each, unit=1, control="S", box=1, opened=True):
        if opened:
            post(START, [(name, plant, "0001", "561", "S", opening, box)])
        else:                                                           # the stock was there before the history begins
            stock[(name, plant, "0001")] = float(opening)
        price(name, plant, each, unit, control)

    for k in range(1, 31):                                              # A: in use all year
        name, plant = f"A-{k:02d}", PLANTS[k % 2]
        box = 12 if k % 5 == 0 else 1
        item(name, plant, 240, rnd.choice((4, 9, 18, 35, 60)), unit=100 if k % 7 == 0 else 1, control="V" if k % 3 == 0 else "S", box=box)
        day = START + dt.timedelta(days=rnd.randrange(5, 25))
        while day <= AS_OF:
            if rnd.random() < 0.3:
                post(day, [(name, plant, "0001", "101", "S", 120, box)])
            else:
                post(day, [(name, plant, "0001", rnd.choice(("261", "201", "Z61")), "H", rnd.choice((12, 24, 36)), box)])
            day += dt.timedelta(days=rnd.randrange(9, 30))
    for k in range(1, 9):                                               # B: still, nothing has moved
        name, plant = f"B-{k:02d}", PLANTS[k % 2]
        item(name, plant, 300, rnd.choice((8, 20, 45)), unit=1000 if k == 3 else 1)
        post(ago(rnd.randrange(200, 330)), [(name, plant, "0001", "261", "H", 40, 1)])
    for k in range(1, 6):                                               # C: still, but transferred last month
        name = f"C-{k:02d}"
        item(name, "1000", 200, rnd.choice((15, 30, 70)))
        post(ago(rnd.randrange(210, 300)), [(name, "1000", "0001", "201", "H", 20, 1)])
        if k <= 3:                                                      # between the plants: out of one, into the other
            price(name, "2000", 15)
            post(ago(rnd.randrange(10, 40)), [(name, "1000", "0001", "301", "H", 60, 1), (name, "2000", "0001", "301", "S", 60, 1)])
        else:                                                           # between two storage locations of one plant
            post(ago(rnd.randrange(10, 40)), [(name, "1000", "0001", "311", "H", 50, 1), (name, "1000", "0002", "311", "S", 50, 1)])
    for k in range(1, 4):                                               # D: still, but bought again last month
        name = f"D-{k:02d}"
        item(name, "2000", 150, rnd.choice((25, 55)), control="V")
        post(ago(rnd.randrange(220, 320)), [(name, "2000", "0001", "261", "H", 30, 1)])
        post(ago(rnd.randrange(8, 35)), [(name, "2000", "0001", "101", "S", 100, 1)])
    for k in range(1, 3):                                               # E: still, an issue posted by mistake and cancelled
        name = f"E-{k:02d}"
        item(name, "1000", 90, 120)
        post(ago(250 + k), [(name, "1000", "0001", "201", "H", 10, 1)])
        post(ago(21 + k), [(name, "1000", "0001", "201", "H", 25, 1)])
        post(ago(20 + k), [(name, "1000", "0001", "202", "S", 25, 1)])
    for k in range(1, 3):                                               # F: still, a part scrapped last month
        name = f"F-{k:02d}"
        item(name, "2000", 400, 6, unit=100)
        post(ago(240 + k), [(name, "2000", "0001", "261", "H", 50, 1)])
        post(ago(15 + k), [(name, "2000", "0001", "551", "H", 80, 1)])
    for k in range(1, 5):                                               # N: new
        name, plant = f"N-{k:02d}", PLANTS[k % 2]
        price(name, plant, 40)
        post(ago(rnd.randrange(12, 60)), [(name, plant, "0001", "101", "S", 100, 1)])
    for k, name in enumerate(EXPECTED_STILL, 1):                        # SP: spare parts, they should lie still
        item(name, "1000", 6, 900 + 150 * k)
        if k == 1:
            post(ago(300), [(name, "1000", "0001", "201", "H", 1, 1)])
    for k in range(1, 4):                                               # H: stock with no movement in the year read
        item(f"H-{k:02d}", "2000", 75 * k, 33, opened=False)
    item("X-01", "1000", 120, 10)                                       # two valuation types: the row for the whole item is used
    price("X-01", "1000", 14, types=("EIGEN", "FREMD"))
    del prices[-3]                                                      # ... once
    post(ago(260), [("X-01", "1000", "0001", "261", "H", 20, 1)])
    post(START, [("X-02", "1000", "0001", "561", "S", 80, 1)])          # no valuation row: the value is unknown, the item is shown
    post(ago(270), [("X-02", "1000", "0001", "261", "H", 10, 1)])
    item("X-03", "2000", 50, 12)                                        # used up: no stock, nothing lies there
    post(ago(280), [("X-03", "2000", "0001", "261", "H", 50, 1)])
    return moves, stock, prices


def sap_tables(variant: str = "ecc") -> dict:
    """The sample as SAP ERP's MKPF, MSEG, MARD and MBEW ("ecc"), or with SAP S/4HANA's MATDOC for the movements ("s4")."""
    moves, stock, prices = _rows()
    mard = []
    for (material, plant, loc), qty in sorted(stock.items()):
        blocked = 10.0 if material in ("B-02", "A-04") and qty >= 10 else 0.0   # a part of the stock is blocked: it still lies there
        mard.append({"MANDT": "100", "MATNR": material, "WERKS": plant, "LGORT": loc, "LABST": qty - blocked, "INSME": 0.0, "SPEME": blocked,
                     "EINME": 0.0, "UMLME": 0.0, "RETME": 0.0})
    mbew = [dict(MANDT="100", **p) for p in prices]
    ymd = lambda d: d.strftime("%Y%m%d")                                                                          # noqa: E731
    if variant == "ecc":
        heads = {}
        for m in moves:
            heads[(m["MBLNR"], m["MJAHR"])] = {"MANDT": "100", "MBLNR": m["MBLNR"], "MJAHR": m["MJAHR"], "BUDAT": ymd(m["BUDAT"])}
        mseg = [dict(MANDT="100", **{k: v for k, v in m.items() if k != "BUDAT"}) for m in moves]
        return {"MKPF": list(heads.values()), "MSEG": mseg, "MARD": mard, "MBEW": mbew}
    undone = set()                                                      # S/4HANA marks the cancelled line and the cancelling one
    for n, m in enumerate(moves):
        if m["BWART"] == "202":
            undone.add(next(k for k in range(n - 1, -1, -1) if moves[k]["MATNR"] == m["MATNR"] and moves[k]["BWART"] == "201"
                            and moves[k]["MENGE"] == m["MENGE"]))
    matdoc = [dict(MANDT="100", RECORD_TYPE="MDOC", **{**m, "BUDAT": ymd(m["BUDAT"])}, CANCELLED="X" if n in undone else "",
                   REVERSAL_MOVEMENT="X" if m["BWART"] == "202" else "") for n, m in enumerate(moves)]
    extra = [dict(matdoc[k], RECORD_TYPE="MIG_DELTA", MBLNR="", ZEILE="") for k in (0, 40, 90)]     # rows that are not document lines
    return {"MATDOC": matdoc + extra, "MARD": mard, "MBEW": mbew}


def sqlite(tables: dict | None = None, variant: str = "ecc"):
    from .lead_times_demo import sqlite as _sqlite
    return _sqlite(tables or sap_tables(variant))
