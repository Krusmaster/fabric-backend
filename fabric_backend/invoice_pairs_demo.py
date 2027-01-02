"""VALUE2 (2 January 2027): an invented builder, Gamma Bygg AB, with planted traps, as SAP's supplier line items.

Every row is made up: twenty-one supplier numbers, a year of supplier invoices in two company codes, as the open items
(BSIK) and the cleared items (BSAK), or as the invoice headers of purchasing (RBKP). No names, no bank details and no
texts are in the sample: the notebook never reads any. The document types are this invented company's own (K1 an
invoice, K2 a credit memo, K8 a reversal, K9 a payment). The traps are rows, not flags.

    the same invoice entered twice: the same reference, amount and supplier (four pairs; cleared, half cleared, open)
    the reference written in another way: INV-00123 and inv 123 (three pairs)
    the same amount and invoice date, another reference or none (two pairs)
    the same invoice under another supplier number: 400021 is 400005 once more (two pairs)
    the same invoice in the other company code (one pair)
    and what is not a pair to act on: an invoice reversed and entered again; two pairs where a credit memo took one
    back; invoices payable in three instalments (three lines of one document); two rents with one reference and
    amount every month; a supplier with a price list, so many invoices of one amount; down payments; payments
"""
from __future__ import annotations

import datetime as dt
import random

AS_OF = dt.date(2026, 11, 30)
START = dt.date(2025, 12, 1)
SEED = 20270102
COMPANY = "Gamma Bygg AB"
TAKEN_BACK_TYPES = ("K2", "K8")


def _documents():
    """[(document dict, lines)] in the order they were entered."""
    rnd = random.Random(SEED)
    docs = []
    n = [5100000000]

    def add(supplier, reference, day, amount, company="1000", kind="K1", cleared=True, parts=1, names="", block="", special="", clearing=None,
            reversed_by=""):
        n[0] += 1
        number = str(n[0])
        if cleared and clearing is None:
            clearing = "20" + number[2:]                                 # the payment that cleared it
        docs.append({"BUKRS": company, "BELNR": number, "GJAHR": str(day.year), "LIFNR": supplier, "XBLNR": reference, "BLDAT": day,
                     "BUDAT": day + dt.timedelta(days=2), "BLART": kind, "WAERS": "SEK", "amount": float(amount), "parts": parts,
                     "cleared": cleared, "AUGBL": clearing or "", "REBZG": names, "ZLSPR": block, "UMSKZ": special, "STBLG": reversed_by})
        return number

    def day():
        return START + dt.timedelta(days=rnd.randrange(0, 350))

    for k in range(1, 21):                                               # ordinary invoices
        supplier = f"{400000 + k}"
        listed = [1250.0, 2480.0, 4990.0] if k == 7 else None            # supplier 400007 has a price list: many equal amounts
        for i in range(rnd.randrange(12, 24)):
            d = day()
            amount = rnd.choice(listed) if listed else round(rnd.uniform(800, 90000), 2)
            add(supplier, f"{k:02d}{rnd.randrange(10000, 99999)}-{i}", d, amount, company="2000" if k % 4 == 0 else "1000",
                cleared=d < AS_OF - dt.timedelta(days=35))
    for k, (state, block) in enumerate((("cc", ""), ("cc", ""), ("co", ""), ("oo", "A")), 1):      # entered twice
        d = dt.date(2026, 3 + k, 12) if state == "cc" else dt.date(2026, 11, 3 + k)
        for j in (0, 1):
            add(f"{400000 + k}", f"F-2026-{700 + k}", d, 18400.0 + 3111.5 * k, cleared=state[j] == "c", block=block if j else "")
    for k, (a, b) in enumerate((("INV-00123", "inv 123"), ("2026/0456", "20260456"), ("F 778", "F778")), 1):   # written in another way
        d = dt.date(2026, 4, 2 * k)
        add(f"{400008 + k}", a, d, 7300.0 * k + 45)
        add(f"{400008 + k}", b, d + dt.timedelta(days=9 * k), 7300.0 * k + 45, cleared=k < 3)
    for k, (a, b) in enumerate((("88214", "88214B"), ("55102", "")), 1):                          # the same amount and date
        d = dt.date(2026, 6, 10 + k)
        add(f"{400012 + k}", a, d, 12650.0 + 980 * k)
        add(f"{400012 + k}", b, d, 12650.0 + 980 * k)
    for k in (1, 2):                                                     # the same supplier under another number
        d = dt.date(2026, 7, 4 * k)
        add("400005", f"R-{9100 + k}", d, 31200.0 + 415 * k)
        add("400021", f"R-{9100 + k}", d, 31200.0 + 415 * k, cleared=k == 1)
    d = dt.date(2026, 8, 19)                                             # the other company code
    add("400006", "K-33017", d, 9875.0)
    add("400006", "K-33017", d, 9875.0, company="2000")
    d = dt.date(2026, 5, 6)                                              # reversed and entered again: not a pair to act on
    first = add("400015", "A-5512", d, 22140.0, clearing="R1")
    back = add("400015", "A-5512", d + dt.timedelta(days=3), 22140.0, kind="K8", clearing="R1")
    docs[-2]["STBLG"] = back
    add("400015", "A-5512", d + dt.timedelta(days=4), 22140.0)
    for k in (1, 2):                                                     # a credit memo took the second one back
        d = dt.date(2026, 9, 5 + k)
        add(f"{400016 + k}", f"C-{4400 + k}", d, 15300.0 + 77 * k)
        second = add(f"{400016 + k}", f"C-{4400 + k}", d + dt.timedelta(days=6), 15300.0 + 77 * k, clearing=f"S{k}")
        add(f"{400016 + k}", f"CM-{k}", d + dt.timedelta(days=20), 15300.0 + 77 * k, kind="K2", names=second, clearing=f"S{k}")
    for k in (1, 2, 3):                                                  # three instalments: three lines of one document
        add(f"{400001 + k}", f"T-{610 + k}", dt.date(2026, 2, 3 * k), 45000.0 * k, parts=3)
    for k, supplier in enumerate(("400019", "400020"), 1):               # rent: one reference and amount every month
        for month in range(12):
            y, m = divmod(2025 * 12 + 11 + month, 12)
            add(supplier, f"AVTAL-{70 + k}", dt.date(y, m + 1, 1), 28500.0 * k, cleared=month < 11)
    for k in (1, 2, 3):                                                  # down payments: lines with a special G/L indicator
        add(f"{400002 + k}", f"DP-{k}", day(), 50000.0, special="A", cleared=False)
    assert first
    return docs


def sap_tables(shape: str = "items") -> dict:
    """The sample as BSIK and BSAK ("items"), or as RBKP ("rbkp": invoices and credit memos, the reversed one marked)."""
    docs = _documents()
    ymd = lambda d: d.strftime("%Y%m%d")                                                                           # noqa: E731
    if shape == "rbkp":
        return {"RBKP": [{"MANDT": "100", "BELNR": d["BELNR"], "GJAHR": d["GJAHR"], "BUKRS": d["BUKRS"], "LIFNR": d["LIFNR"],
                          "XBLNR": d["XBLNR"], "BLDAT": ymd(d["BLDAT"]), "BUDAT": ymd(d["BUDAT"]), "WAERS": d["WAERS"], "RMWWR": d["amount"],
                          "XRECH": "" if d["BLART"] == "K2" else "X", "STBLG": d["STBLG"], "ZLSPR": d["ZLSPR"]}
                         for d in docs if d["BLART"] in ("K1", "K2") and not d["UMSKZ"]]}
    bsik, bsak = [], []
    for d in docs:
        side = "S" if d["BLART"] in ("K2", "K8") else "H"
        for part in range(1, d["parts"] + 1):
            row = {"MANDT": "100", "BUKRS": d["BUKRS"], "BELNR": d["BELNR"], "GJAHR": d["GJAHR"], "BUZEI": f"{part:03d}", "LIFNR": d["LIFNR"],
                   "UMSKZ": d["UMSKZ"], "BLART": d["BLART"], "BLDAT": ymd(d["BLDAT"]), "BUDAT": ymd(d["BUDAT"]), "XBLNR": d["XBLNR"],
                   "REBZG": d["REBZG"], "ZLSPR": d["ZLSPR"], "WAERS": d["WAERS"], "WRBTR": round(d["amount"] / d["parts"], 2), "SHKZG": side,
                   "AUGBL": d["AUGBL"] if d["cleared"] else "", "AUGDT": ymd(d["BLDAT"] + dt.timedelta(days=30)) if d["cleared"] else "00000000"}
            (bsak if d["cleared"] else bsik).append(row)
        if d["cleared"] and d["AUGBL"].startswith("20"):                 # the payment: a line on the other side, cleared with the invoice
            bsak.append({"MANDT": "100", "BUKRS": d["BUKRS"], "BELNR": d["AUGBL"], "GJAHR": d["GJAHR"], "BUZEI": "001", "LIFNR": d["LIFNR"],
                         "UMSKZ": "", "BLART": "K9", "BLDAT": ymd(d["BLDAT"] + dt.timedelta(days=30)), "BUDAT": ymd(d["BLDAT"] + dt.timedelta(days=30)),
                         "XBLNR": "", "REBZG": "", "ZLSPR": "", "WAERS": d["WAERS"], "WRBTR": d["amount"], "SHKZG": "S", "AUGBL": d["AUGBL"],
                         "AUGDT": ymd(d["BLDAT"] + dt.timedelta(days=30))})
    return {"BSIK": bsik, "BSAK": bsak}


def sqlite(tables: dict | None = None, shape: str = "items"):
    from .lead_times_demo import sqlite as _sqlite
    return _sqlite(tables or sap_tables(shape))
