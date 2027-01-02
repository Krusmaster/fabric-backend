# Did we pay an invoice twice? The counting, in plain Python (no Spark, no pandas, no model), so the same functions run
# anywhere: Krusgraph's tests run this very text on invented rows, and the notebook holds it as one cell.
#
# One list goes in: the supplier invoices, each with its supplier number, reference, invoice date, amount and whether
# it is cleared. Out come pairs of invoices that look alike, each with the reason it is a pair. A pair is something to
# look at. It is never a verdict: two invoices can be alike and both be right.
import datetime as _dt
import re as _re
from collections import defaultdict
from itertools import combinations

EPS = 0.005              # amounts closer than this are the same amount
RECURRING = 3            # this many invoices with one reference and amount on different days: a recurring invoice, one line
MAX_ALIKE = 200          # more invoices than this with one amount and currency are not compared pair by pair
SAME = "the same reference"
OTHER_COMPANY = "the same reference, in another company code"
WRITTEN = "the reference differs only in how it is written"
SAME_DAY = "the same amount and invoice date, another reference"
OTHER_NUMBER = "the same reference, amount and invoice date under another supplier number"
REASONS = (SAME, OTHER_COMPANY, WRITTEN, SAME_DAY, OTHER_NUMBER)
RULE = ("Two invoices are a pair to look at when they have the same amount and currency and one of five things in common, "
        "neither was taken back by a credit memo or a reversal, and they are not a recurring invoice.")
SIMPLE = "Two invoices of one supplier and company code with the same reference, currency and amount."


# ---- small helpers
def as_date(v):
    """A date from a date, a datetime, '2026-10-31' or SAP's '20261031'. SAP's empty date (00000000) is no date."""
    if v is None:
        return None
    if isinstance(v, _dt.datetime):
        return v.date()
    if isinstance(v, _dt.date):
        return v
    s = str(v).strip()[:10].replace("-", "")
    if len(s) != 8 or not s.isdigit() or s[:2] not in ("19", "20"):
        return None
    try:
        return _dt.date(int(s[:4]), int(s[4:6]), int(s[6:8]))
    except ValueError:
        return None


def number(v):
    try:
        return float(v) if v is not None and str(v).strip() != "" else 0.0
    except (TypeError, ValueError):
        return 0.0


def text(v):
    return "" if v is None else str(v).strip()


def written(reference):
    """A reference without the ways of writing it: capitals, no spaces or signs, no zeros in front of a number.
    'INV-00123' and 'inv 123' are the same. The result is only compared, never shown."""
    s = "".join(ch for ch in text(reference).upper() if ch.isalnum())
    return _re.sub(r"(?<![0-9])0+(?=[0-9])", "", s)


def invoice(company, number_, year, supplier, reference, date, amount, currency, cleared=None, credit_memo=False, reversed=False,
            blocked=False, names="", clearing="", lines=1):
    """One supplier invoice (or credit memo). `cleared` is True, False, or None where the table does not say.
    `names` is the invoice a credit memo says it belongs to; `clearing` the document that cleared it."""
    return {"company": text(company), "number": text(number_), "year": text(year), "supplier": text(supplier), "reference": text(reference),
            "date": as_date(date), "amount": round(abs(number(amount)), 2), "currency": text(currency), "cleared": cleared,
            "credit_memo": bool(credit_memo), "reversed": bool(reversed), "blocked": bool(blocked), "names": text(names),
            "clearing": text(clearing), "lines": int(lines)}


# ---- SAP's tables, row by row as the notebook reads them
def sap_items(open_rows, cleared_rows, invoice_side="H", taken_back_types=()):
    """(documents, notes) from BSIK (open items) and BSAK (cleared items).

    The lines of one document are one invoice: an invoice payable in three instalments has three lines and is never
    a pair with itself. A line on the other side is a payment, a credit memo or a reversal: it is a credit memo here
    when its document type is in `taken_back_types` or when it names an invoice (REBZG)."""
    notes, sides = defaultdict(int), defaultdict(lambda: defaultdict(int))
    docs = {}
    for cleared, rows in ((False, open_rows), (True, cleared_rows)):
        for r in rows:
            side = text(r.get("SHKZG"))
            sides[side][text(r.get("BLART"))] += 1
            takes = side != invoice_side
            if takes and not (text(r.get("BLART")) in taken_back_types or text(r.get("REBZG"))):
                notes["other_lines"] += 1                                  # a payment, or something nobody named
                continue
            if text(r.get("UMSKZ")):
                notes["special_lines"] += 1                                # down payments and the like are not invoices
                continue
            key = (text(r.get("client")), text(r.get("BUKRS")), text(r.get("BELNR")), text(r.get("GJAHR")), takes)
            d = docs.get(key)
            if d is None:
                docs[key] = invoice(r.get("BUKRS"), r.get("BELNR"), r.get("GJAHR"), r.get("LIFNR"), r.get("XBLNR"), r.get("BLDAT"),
                                    r.get("WRBTR"), r.get("WAERS"), cleared, takes, False, bool(text(r.get("ZLSPR"))) and not cleared,
                                    r.get("REBZG"), r.get("AUGBL"))
            else:
                d["amount"] = round(d["amount"] + abs(number(r.get("WRBTR"))), 2)
                d["lines"] += 1
                d["cleared"] = d["cleared"] and cleared
                notes["instalment_lines"] += 1
    notes["sides"] = {s: dict(t) for s, t in sorted(sides.items())}
    return list(docs.values()), dict(notes)


def sap_invoices(rows):
    """(documents, notes) from RBKP, the header of the invoices entered in purchasing. It does not say whether an
    invoice is cleared. STBLG names the document that reversed it; XRECH is empty on a credit memo."""
    out = [invoice(r.get("BUKRS"), r.get("BELNR"), r.get("GJAHR"), r.get("LIFNR"), r.get("XBLNR"), r.get("BLDAT"), r.get("RMWWR"),
                   r.get("WAERS"), None, "XRECH" in r and not text(r.get("XRECH")), bool(text(r.get("STBLG"))), bool(text(r.get("ZLSPR"))))
           for r in rows]
    return out, {"sides": {}}


# ---- the counting
def simple_groups(docs):
    """The simple list: invoices of one supplier and company code with one reference, currency and amount. The same
    question validate_plan's row check RC4 counts on RBKP."""
    by = defaultdict(list)
    for d in docs:
        if not d["credit_memo"] and not d["reversed"] and d["reference"]:
            by[(d["company"], d["supplier"], d["reference"], d["currency"], d["amount"])].append(d)
    return [g for g in by.values() if len(g) > 1]


def _id(d):
    return (d["company"], d["number"], d["year"])


def build(docs, today=None):
    """(pairs, recurring, notes)."""
    notes = defaultdict(int)
    invoices, credits = [], []
    for d in docs:
        if d["reversed"]:
            notes["reversed"] += 1
        elif d["credit_memo"]:
            credits.append(d)
        elif d["amount"] <= EPS:
            notes["no_amount"] += 1
        else:
            invoices.append(d)
            notes["instalments"] += d["lines"] > 1
            notes["no_reference"] += not d["reference"]
    notes["invoices"], notes["credit_memos"] = len(invoices), len(credits)
    taken = set()                                                      # invoices a credit memo took back
    named = {(c["company"], c["names"]) for c in credits if c["names"]}
    by_clearing = defaultdict(list)
    for c in credits:
        if c["clearing"]:
            by_clearing[(c["company"], c["supplier"], c["clearing"])].append(c["amount"])
    by_reference = {(c["supplier"], written(c["reference"]), c["amount"]) for c in credits if c["reference"]}
    for d in invoices:
        if ((d["company"], d["number"]) in named
                or any(abs(a - d["amount"]) <= EPS for a in by_clearing.get((d["company"], d["supplier"], d["clearing"]), ()) if d["clearing"])
                or (d["supplier"], written(d["reference"]), d["amount"]) in by_reference):
            taken.add(_id(d))
    alike = defaultdict(list)
    for d in invoices:
        alike[(d["currency"], d["amount"])].append(d)
    recurring, in_recurring = [], set()
    groups = defaultdict(list)
    for d in invoices:
        if d["reference"]:
            groups[(d["supplier"], written(d["reference"]), d["currency"], d["amount"])].append(d)
    for g in groups.values():
        days = [d["date"] for d in g]
        if None not in days and len(set(days)) >= RECURRING:
            recurring.append({"supplier": g[0]["supplier"], "company": g[0]["company"], "amount": g[0]["amount"], "currency": g[0]["currency"],
                              "invoices": len(g), "first": min(days), "last": max(days), "cleared": sum(1 for d in g if d["cleared"])})
            in_recurring.update(_id(d) for d in g)
    pairs = []
    for (currency, amount), ds in sorted(alike.items()):
        if len(ds) > MAX_ALIKE:
            notes["too_many_alike"] += len(ds)
            continue
        for a, b in combinations(sorted(ds, key=lambda d: (d["date"] or _dt.date.min, _id(d))), 2):
            wa, wb = written(a["reference"]), written(b["reference"])
            same_day = a["date"] is not None and a["date"] == b["date"]
            if a["supplier"] == b["supplier"]:
                if a["reference"] and a["reference"] == b["reference"]:
                    reason = SAME if a["company"] == b["company"] else OTHER_COMPANY
                elif wa and wa == wb:
                    reason = WRITTEN
                elif same_day and a["company"] == b["company"]:
                    reason = SAME_DAY
                else:
                    continue
            elif wa and wa == wb and same_day:
                reason = OTHER_NUMBER
            else:
                continue
            if _id(a) in in_recurring and _id(b) in in_recurring and a["supplier"] == b["supplier"] and not same_day:
                notes["pairs_in_recurring"] += 1
                continue
            known = a["cleared"] is not None and b["cleared"] is not None
            status = ("not known" if not known else "both cleared" if a["cleared"] and b["cleared"] else "both open"
                      if not a["cleared"] and not b["cleared"] else "one cleared, one open")
            pairs.append({"reason": reason, "status": status, "amount": amount, "currency": currency,
                          "credited": _id(a) in taken or _id(b) in taken,
                          "simple": reason == SAME, "days_apart": abs((b["date"] - a["date"]).days) if a["date"] and b["date"] else None,
                          "blocked": a["blocked"] or b["blocked"], "first": a, "second": b})
    order = {"both cleared": 0, "one cleared, one open": 1, "not known": 2, "both open": 3}
    pairs.sort(key=lambda p: (order[p["status"]], -p["amount"], _id(p["first"])))
    return pairs, sorted(recurring, key=lambda g: (-g["invoices"], g["supplier"])), dict(notes)


def report(docs, today=None):
    pairs, recurring, notes = build(docs, today)
    look = [p for p in pairs if not p["credited"]]
    credited = [p for p in pairs if p["credited"]]
    simple = simple_groups(docs)
    simple_pairs = sum(len(g) * (len(g) - 1) // 2 for g in simple)
    by_reason = {r: sum(1 for p in look if p["reason"] == r) for r in REASONS}
    by_status = defaultdict(int)
    for p in look:
        by_status[p["status"]] += 1
    only_rule = [p for p in look if not p["simple"]]
    set_aside = simple_pairs - sum(1 for p in look if p["simple"])
    return {"today": today, "notes": notes, "pairs": look, "credited": credited, "recurring": recurring, "simple_groups": len(simple),
            "simple_pairs": simple_pairs, "by_reason": by_reason, "by_status": dict(by_status), "only_rule": only_rule,
            "set_aside": set_aside, "same_list": not only_rule and set_aside == 0,
            "first": [p for p in look if p["status"] == "both cleared"]}


def same_list_words(r):
    """One plain sentence: does the simple list hold the same pairs as the rule?"""
    if r["same_list"]:
        return (f"The simple list holds the same {len(r['pairs'])} pairs as the rule. The simple list is enough here; it is easier to "
                "explain.")
    out = f"The rule gives {len(r['pairs'])} pairs to look at and the simple list {r['simple_pairs']}."
    if r["only_rule"]:
        out += (f" {len(r['only_rule'])} pairs are not on the simple list: the reference is written in another way or is another, or "
                "the supplier number or the company code is another.")
    if r["set_aside"]:
        out += (f" {r['set_aside']} pairs of the simple list are set aside by the rule: they are a recurring invoice, or one of the two "
                "was taken back by a credit memo or a reversal.")
    return out


def said(r):
    """What the notebook says before its list, in plain sentences."""
    n = r["notes"]
    out = [f"Supplier invoices read: {n.get('invoices', 0)}. Credit memos: {n.get('credit_memos', 0)}."]
    for key, words in (("other_lines", "Lines on the other side that no document type names as a credit memo and that name no invoice "
                                       "(payments and the like), left out"),
                       ("special_lines", "Lines with a special G/L indicator (down payments and the like), left out"),
                       ("instalments", "Invoices with more than one line (instalments), each counted as one invoice with the lines added"),
                       ("reversed", "Reversed invoices, left out because an invoice that was reversed and entered again is not a pair"),
                       ("no_reference", "Invoices without a reference, which can only be a pair by amount and invoice date"),
                       ("no_amount", "Invoices without an amount, left out"),
                       ("pairs_in_recurring", "Pairs inside a recurring invoice, shown as one line per recurring invoice and not as pairs"),
                       ("too_many_alike", "Invoices of an amount that more than 200 invoices share, not compared pair by pair")):
        if n.get(key):
            out.append(f"{words}: {n[key]}.")
    if r["recurring"]:
        out.append(f"Recurring invoices (one supplier, reference and amount on {RECURRING} or more different days), each shown as one "
                   f"line: {len(r['recurring'])}.")
    if r["credited"]:
        out.append(f"Pairs where one of the two was taken back by a credit memo or a reversal, shown apart: {len(r['credited'])}.")
    reasons = "; ".join(f"{k}: {v}" for k, v in r["by_reason"].items() if v)
    out.append(f"Pairs to look at: {len(r['pairs'])}." + (f" By reason: {reasons}." if reasons else ""))
    if r["pairs"]:
        out.append("By status: " + "; ".join(f"{k}: {v}" for k, v in sorted(r["by_status"].items())) + ". A pair where both are cleared "
                   "is the one to open first. A pair is a question, not an answer: two invoices can be alike and both be right.")
    out.append(same_list_words(r))
    return out
