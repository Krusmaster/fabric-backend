"""DSO1 (1 January 2027): an invented customer ledger with planted traps, in two shapes.

Every row is made up: fourteen customer numbers with names such as Alpha AB, about twenty months of invoices, and what
was paid when. One story, written once (`story()`), then shown as

    tables()      a general invoice table, a payments table and a customer table (plain names)
    sap_tables()  the same story as SAP's customer ledger: BSID (open items), BSAD (cleared items), KNB1, KNA1, BKPF

so the tests can hold that both shapes give the same call list. `AS_OF` is the day the sample is read on. The traps are
rows, not flags: the notebook's code has to find them.

    paid in parts              1012 pays most invoices in two parts; one invoice is half paid and the rest is overdue
    a credit note for an invoice   1003: part of an invoice credited; 1004: one invoice credited in full (not a payment)
    a credit note for no invoice   1013: an open credit beside an overdue invoice (shown beside, never taken off)
    paid on account            1013: a payment that names no invoice
    a cancelled invoice        1001: a large invoice cancelled three months later (it would look 60 days late)
    two currencies             1010 is invoiced in EUR, 1011 in SEK and in EUR
    no terms                   1005: three invoices without a due date and without terms
    disputed                   1007: a large overdue invoice that is disputed (SAP: a payment block)
    two numbers                1008 and 1014 are one company entered twice
    too few invoices           1009: a new customer with two paid invoices and one overdue
    always late                1002: large, and about 25 days late every time; what is overdue now is as usual
    getting worse              1003: a few days late before, about two weeks late in the last three months
    promised longer            1006: the customer's terms are 30 days, half of its invoices say 60
"""
from __future__ import annotations

import datetime as dt
import random

AS_OF = dt.date(2026, 11, 30)
START = dt.date(2025, 4, 1)
SEED = 20270101
EUR_RATE = 11.5          # only for SAP's local-currency column (DMBTR); nothing is converted in the analysis
CREDIT_MEMO_TYPE = "ZC"  # the sample's own document type for a credit note in the SAP shape (invented)

# number, name, terms days, the invoice currencies, days between invoices, amount from-to, usual days late (mean, spread)
CUSTOMERS = [
    ("1001", "Alpha AB", 30, ("SEK",), 21, (40_000, 90_000), (-1, 2)),
    ("1002", "Beta Bygg AB", 30, ("SEK",), 12, (90_000, 160_000), (25, 4)),
    ("1003", "Gamma Handel AB", 30, ("SEK",), 18, (30_000, 70_000), (3, 2)),
    ("1004", "Delta Livs AB", 45, ("SEK",), 24, (20_000, 60_000), (0, 2)),
    ("1005", "Epsilon Verkstad AB", 30, ("SEK",), 20, (15_000, 45_000), (8, 3)),
    ("1006", "Zeta Transport AB", 30, ("SEK",), 19, (25_000, 65_000), (-12, 3)),
    ("1007", "Eta El AB", 30, ("SEK",), 22, (20_000, 50_000), (5, 3)),
    ("1008", "Theta Måleri AB", 30, ("SEK",), 30, (10_000, 30_000), (4, 3)),
    ("1009", "Iota Data AB", 30, ("SEK",), 40, (35_000, 55_000), (2, 2)),
    ("1010", "Kappa Export GmbH", 30, ("EUR",), 20, (4_000, 12_000), (10, 3)),
    ("1011", "Lambda Nordic AB", 30, ("SEK", "EUR"), 14, (8_000, 40_000), (6, 3)),
    ("1012", "My Plåt AB", 30, ("SEK",), 23, (30_000, 80_000), (7, 3)),
    ("1013", "Ny Kyl AB", 30, ("SEK",), 26, (20_000, 60_000), (3, 3)),
    ("1014", "THETA MÅLERI AB ", 30, ("SEK",), 34, (10_000, 30_000), (6, 3)),
]
# What is stuck: (customer, the invoice is dated this many days before AS_OF or another look-back day, days late it ends up).
# A long delay for a customer that is not usually late; these are what a call is for.
STUCK = [("1001", 48, 75), ("1003", 58, 80), ("1003", 44, 70), ("1012", 52, 60), ("1010", 49, 66), ("1011", 55, 64),
         ("1009", 50, 45), ("1013", 45, 50), ("1007", 40, 30), ("1005", 34, 9), ("1008", 44, 50), ("1014", 47, 55),
         ("1004", 150, 58), ("1007", 166, 62), ("1005", 137, 55), ("1013", 171, 70), ("1001", 196, 52), ("1012", 180, 57),
         ("1006", 122, 40), ("1011", 140, 59), ("1010", 165, 61)]


def story() -> dict:
    """The sample as plain facts: customers, invoices (with what the invoice says) and payments."""
    rnd = random.Random(SEED)
    invoices, payments, n = [], [], 0
    stuck = {}
    for c, back, late in STUCK:
        stuck.setdefault(c, []).append((AS_OF - dt.timedelta(days=back), late))
    for number, _name, days, currencies, gap, (lo, hi), (mean, spread) in CUSTOMERS:
        first = AS_OF - dt.timedelta(days=130) if number == "1009" else START + dt.timedelta(days=rnd.randrange(gap))
        day, k = first, 0
        while day <= AS_OF - dt.timedelta(days=3):
            n += 1
            k += 1
            cur = currencies[k % len(currencies)]
            amount = float(rnd.randrange(lo, hi, 500)) / (10 if cur == "EUR" and len(currencies) > 1 else 1)
            terms = days
            if number == "1006" and k % 2 == 0:
                terms = 60                                              # promised longer on the invoice than in the customer's terms
            late = round(rnd.gauss(mean, spread))
            if number == "1003" and day > AS_OF - dt.timedelta(days=125):
                late = round(rnd.gauss(14, 2))                          # getting worse
            if number == "1006":
                late = round(rnd.gauss(16, 3)) - (terms - 30)           # pays about 46 days after the invoice, whatever it says
            for when, how_late in stuck.get(number, []):
                if abs((day - when).days) <= gap // 2:
                    late, stuck[number] = how_late, [s for s in stuck[number] if s[0] != when]
                    break
            inv = {"invoice": f"INV{n:05d}", "customer": number, "invoice_date": day, "terms_days": terms,
                   "due_date": day + dt.timedelta(days=terms), "amount": amount, "currency": cur, "cancelled": False, "disputed": False,
                   "credit_for": ""}
            paid = inv["due_date"] + dt.timedelta(days=late)
            invoices.append(inv)
            if number == "1012" and k % 3:                               # paid in two parts: 60 % about on time, the rest later
                early = inv["due_date"] + dt.timedelta(days=min(late, 0) - 2)
                part = round(amount * 0.6, 2)
                payments.append({"invoice": inv["invoice"], "customer": number, "paid_date": early, "amount": part, "currency": cur})
                payments.append({"invoice": inv["invoice"], "customer": number, "paid_date": paid, "amount": round(amount - part, 2), "currency": cur})
            else:
                payments.append({"invoice": inv["invoice"], "customer": number, "paid_date": paid, "amount": amount, "currency": cur})
            day += dt.timedelta(days=gap + rnd.randrange(-3, 4))
    by = {i["invoice"]: i for i in invoices}

    def of(customer, nth):                                              # the customer's nth invoice from the end (1 = last)
        return [i for i in invoices if i["customer"] == customer][-nth]

    def unpay(inv):
        payments[:] = [p for p in payments if p["invoice"] != inv["invoice"]]

    # a cancelled invoice: large, "settled" by its cancellation two months after it fell due
    x = of("1001", 9)
    x["amount"], x["cancelled"] = 120_000.0, True
    unpay(x)
    # three invoices without terms
    for nth in (4, 7, 10):
        x = of("1005", nth)
        x["terms_days"], x["due_date"] = None, None
    # a disputed invoice, large and long overdue
    x = of("1007", 4)
    x["amount"], x["disputed"] = 180_000.0, True
    unpay(x)
    # credit notes: part of an invoice, a whole invoice, and one that names no invoice
    x = of("1003", 12)
    credits = [{"invoice": "CRN00001", "customer": "1003", "invoice_date": x["invoice_date"] + dt.timedelta(days=9), "terms_days": None,
                "due_date": None, "amount": -5_000.0, "currency": "SEK", "cancelled": False, "disputed": False, "credit_for": x["invoice"]}]
    for p in payments:
        if p["invoice"] == x["invoice"]:
            p["amount"] = round(x["amount"] - 5_000.0, 2)
    x = of("1004", 6)
    unpay(x)
    credits.append({"invoice": "CRN00002", "customer": "1004", "invoice_date": x["invoice_date"] + dt.timedelta(days=12), "terms_days": None,
                    "due_date": None, "amount": -x["amount"], "currency": "SEK", "cancelled": False, "disputed": False, "credit_for": x["invoice"]})
    credits.append({"invoice": "CRN00003", "customer": "1013", "invoice_date": AS_OF - dt.timedelta(days=20), "terms_days": None,
                    "due_date": None, "amount": -12_000.0, "currency": "SEK", "cancelled": False, "disputed": False, "credit_for": ""})
    # paid on account, naming no invoice
    payments.append({"invoice": "", "customer": "1013", "paid_date": AS_OF - dt.timedelta(days=15), "amount": 50_000.0, "currency": "SEK"})
    invoices += credits
    payments = [p for p in payments if p["paid_date"] <= AS_OF]         # what has not happened yet is not in the tables
    assert by and all(i["invoice_date"] <= AS_OF for i in invoices)
    customers = [{"customer": c[0], "name": c[1], "terms_days": c[2]} for c in CUSTOMERS]
    return {"customers": customers, "invoices": invoices, "payments": payments}


def tables() -> dict:
    """The general shape: `invoices`, `payments`, `customers` as lists of rows (dates as ISO text, as a file would have them)."""
    s = story()
    iso = lambda d: d.isoformat() if d else None                        # noqa: E731
    return {"customers": s["customers"],
            "invoices": [{**i, "invoice_date": iso(i["invoice_date"]), "due_date": iso(i["due_date"])} for i in s["invoices"]],
            "payments": [{**p, "paid_date": iso(p["paid_date"])} for p in s["payments"]]}


def _ymd(d) -> str:
    return d.strftime("%Y%m%d") if d else "00000000"


def sap_tables() -> dict:
    """The same story as SAP's customer ledger. Field names as SAP's documentation lists them for customer line items
    (docs page, Sources); the values are invented. A line that is cleared is in BSAD, every other line in BSID."""
    s = story()
    key = {30: "Z030", 45: "Z045", 60: "Z060"}
    by_inv = {}
    for p in s["payments"]:
        by_inv.setdefault(p["invoice"], []).append(p)
    credit_for = {}
    for i in s["invoices"]:
        if i["credit_for"]:
            credit_for.setdefault(i["credit_for"], []).append(i)
    bsid, bsad, bkpf, doc = [], [], [], [1800000000]

    def number():
        doc[0] += 1
        return str(doc[0])

    def row(customer, belnr, day, amount, cur, side, base=None, days=None, clear=None, clearing="", ref="", block="", special="", blart="DR", zterm=""):
        local = round(amount * (EUR_RATE if cur == "EUR" else 1), 2)
        three = days if days is not None and int(belnr) % 2 else 0       # the net days in ZBD3T on some lines, in ZBD1T on others
        return {"MANDT": "100", "BUKRS": "1000", "KUNNR": customer.zfill(10), "UMSKS": "", "UMSKZ": special, "AUGDT": _ymd(clear),
                "AUGBL": clearing, "ZUONR": "", "GJAHR": str(day.year), "BELNR": belnr, "BUZEI": "001", "BUDAT": _ymd(day), "BLDAT": _ymd(day),
                "CPUDT": _ymd(day), "WAERS": cur, "BLART": blart, "SHKZG": side, "DMBTR": local, "WRBTR": round(amount, 2),
                "ZFBDT": _ymd(base), "ZTERM": zterm, "ZBD1T": 0 if three else (days or 0), "ZBD2T": 0, "ZBD3T": three,
                "ZLSPR": block, "MANSP": "", "REBZG": ref, "REBZJ": str(day.year) if ref else ""}

    def header(belnr, day, blart, reversed_with=""):
        bkpf.append({"MANDT": "100", "BUKRS": "1000", "BELNR": belnr, "GJAHR": str(day.year), "BLART": blart, "BUDAT": _ymd(day),
                     "STBLG": reversed_with})

    numbers = {i["invoice"]: number() for i in s["invoices"]}
    for i in s["invoices"]:
        if i["credit_for"] or i["amount"] < 0:
            continue
        belnr, cur, c = numbers[i["invoice"]], i["currency"], i["customer"]
        parts = sorted(by_inv.get(i["invoice"], []), key=lambda p: p["paid_date"])
        credits = credit_for.get(i["invoice"], [])
        got = sum(p["amount"] for p in parts) + sum(-x["amount"] for x in credits)
        cleared = got >= i["amount"] - 0.005
        last = max([p["paid_date"] for p in parts] + [x["invoice_date"] for x in credits]) if cleared else None
        clearing = number() if cleared else ""
        base = i["invoice_date"] if i["terms_days"] is not None else None
        args = dict(base=base, days=i["terms_days"], zterm=key.get(i["terms_days"], ""), block="A" if i["disputed"] else "")
        if i["cancelled"]:                                               # reversed: both documents name each other in BKPF
            rev, day = number(), i["due_date"] + dt.timedelta(days=60)
            bsad.append(row(c, belnr, i["invoice_date"], i["amount"], cur, "S", clear=day, clearing=rev, **args))
            bsad.append(row(c, rev, day, i["amount"], cur, "H", clear=day, clearing=rev, blart="AB"))
            header(belnr, i["invoice_date"], "DR", rev)
            header(rev, day, "AB", belnr)
            continue
        header(belnr, i["invoice_date"], "DR")
        (bsad if cleared else bsid).append(row(c, belnr, i["invoice_date"], i["amount"], cur, "S", clear=last, clearing=clearing, **args))
        for x in credits:                                                # a credit note for this invoice
            b = numbers[x["invoice"]]
            header(b, x["invoice_date"], CREDIT_MEMO_TYPE)
            (bsad if cleared else bsid).append(row(c, b, x["invoice_date"], -x["amount"], cur, "H", clear=last, clearing=clearing, ref=belnr,
                                                   blart=CREDIT_MEMO_TYPE))
        for n, p in enumerate(parts):
            b = clearing if cleared and n == len(parts) - 1 else number()   # the last payment is the clearing document
            header(b, p["paid_date"], "DZ")
            is_part = len(parts) > 1 or not cleared or credits
            (bsad if cleared else bsid).append(row(c, b, p["paid_date"], p["amount"], cur, "H", clear=last, clearing=clearing,
                                                   ref=belnr if is_part else "", blart="DZ"))
    for i in s["invoices"]:                                              # a credit note that names no invoice: an open credit line
        if i["amount"] < 0 and not i["credit_for"]:
            header(numbers[i["invoice"]], i["invoice_date"], CREDIT_MEMO_TYPE)
            bsid.append(row(i["customer"], numbers[i["invoice"]], i["invoice_date"], -i["amount"], i["currency"], "H", blart=CREDIT_MEMO_TYPE))
    for p in by_inv.get("", []):                                         # paid on account: an open credit line from a payment
        b = number()
        header(b, p["paid_date"], "DZ")
        bsid.append(row(p["customer"], b, p["paid_date"], p["amount"], p["currency"], "H", blart="DZ"))
    knb1 = [{"MANDT": "100", "KUNNR": c["customer"].zfill(10), "BUKRS": "1000", "ZTERM": key[c["terms_days"]], "AKONT": "0000140000"}
            for c in s["customers"]]
    kna1 = [{"MANDT": "100", "KUNNR": c["customer"].zfill(10), "NAME1": c["name"], "LAND1": "DE" if "GmbH" in c["name"] else "SE"}
            for c in s["customers"]]
    return {"BSID": bsid, "BSAD": bsad, "KNB1": knb1, "KNA1": kna1, "BKPF": bkpf}


def sqlite(shape: str = "invoices"):
    """(Schema, execute) on one in-memory SQLite connection: the general shape ("invoices") or SAP's ledger ("sap").
    Every column is text or a number as a landed file would give it; dates are text."""
    import sqlite3

    from .schema import Schema
    data = tables() if shape == "invoices" else sap_tables()
    con = sqlite3.connect(":memory:")
    info = []
    for name, rows in data.items():
        cols = list(rows[0])
        con.execute(f"CREATE TABLE [{name}] ({', '.join(f'[{c}]' for c in cols)})")
        con.executemany(f"INSERT INTO [{name}] VALUES ({','.join('?' * len(cols))})", [tuple(r[c] for c in cols) for r in rows])
        kinds = {c: ("decimal(15,2)" if isinstance(rows[0][c], float) else "int" if isinstance(rows[0][c], (int, bool)) else "varchar")
                 for c in cols}
        info += [("erp", name, c, kinds[c], i) for i, c in enumerate(cols, 1)]

    def execute(sql: str):
        from .dialects import sqlite_sql
        cur = con.execute(sqlite_sql(sql))
        names = [d[0] for d in cur.description or []]
        return [dict(zip(names, r)) for r in cur.fetchall()]
    execute.connection = con
    return Schema.from_information_schema(info, schema="erp"), execute
