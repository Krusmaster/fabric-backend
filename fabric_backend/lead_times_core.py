# Do our suppliers deliver when they say? The counting, in plain Python (no Spark, no pandas, no model), so the same
# functions run anywhere: Krusgraph's tests run this very text on invented rows, and the notebook holds it as one cell.
#
# Three lists go in: the order lines, their schedule lines (each with a promised date and a quantity) and the goods
# receipts from the order history. Out comes one row per schedule line: when the ordered quantity was there, how many
# days that took, and how that compares with the promise. A line that was never received stays in the count.
import datetime as _dt
from collections import defaultdict
from statistics import median

HISTORY_MONTHS = 12      # the count is about schedule lines promised in the last 12 months
MIN_LINES = 5            # fewer counted lines than this for a supplier, or a supplier and item: too few to say
MEASURE_MONTHS = 6       # "measure it yourself": the lines promised in the last 6 months
TOP = 10                 # how many suppliers the two lists are compared on
EPS = 1e-6               # quantities closer than this are the same quantity
RULE = ("A schedule line is delivered on the day the whole ordered quantity has been received, and a line that is past its "
        "promised date and not fully received counts as late.")
SIMPLE = "A line counts from its first goods receipt, and lines without any receipt are left out."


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


def months_back(day, months):
    y, m = divmod(day.year * 12 + day.month - 1 - months, 12)
    last = (_dt.date(y + (m == 11), (m + 1) % 12 + 1, 1) - _dt.timedelta(days=1)).day
    return _dt.date(y, m + 1, min(day.day, last))


def middle_half(values):
    """(the value a quarter of the way up, the value three quarters up) of a list: half of the values lie between them."""
    xs = sorted(values)
    n = len(xs)
    if n < 2:
        return (xs[0], xs[0]) if xs else (None, None)
    return median(xs[:n // 2]), median(xs[(n + 1) // 2:])


def order_line(order, item, supplier, material="", plant="", ordered=None, quantity=0, deleted=False, closed=False,
               expects_receipt=True, category=""):
    return {"order": text(order), "item": text(item), "supplier": text(supplier), "material": text(material), "plant": text(plant),
            "ordered": as_date(ordered), "quantity": number(quantity), "deleted": bool(deleted), "closed": bool(closed),
            "expects_receipt": bool(expects_receipt), "category": text(category)}


def schedule_line(order, item, line, promised, quantity, statistical=None):
    return {"order": text(order), "item": text(item), "line": text(line), "promised": as_date(promised), "quantity": number(quantity),
            "statistical": as_date(statistical)}


def receipt(order, item, date, quantity, taken_back=False, movement="", doc=""):
    """One goods movement on an order line. taken_back: the line takes the quantity out again (a cancellation or a return)."""
    return {"order": text(order), "item": text(item), "date": as_date(date), "quantity": number(quantity), "taken_back": bool(taken_back),
            "movement": text(movement), "doc": text(doc)}


# ---- SAP's purchasing tables (EKKO, EKPO, EKET, EKBE), read once each and never joined in SQL
def sap_orders(headers, items, order_date="BEDAT"):
    """EKKO and EKPO rows as order lines. The header gives the supplier and the date; it is matched here, by the order
    number, so an item is one row however many schedule lines and receipts it has."""
    head = {(text(h.get("client")), text(h.get("EBELN"))): h for h in headers}
    out, orphans = [], 0
    for i in items:
        h = head.get((text(i.get("client")), text(i.get("EBELN"))))
        if h is None:
            orphans += 1
            continue
        out.append(order_line(text(i.get("client")) + "/" + text(i["EBELN"]) if text(i.get("client")) else i["EBELN"], i["EBELP"],
                              h.get("LIFNR"), i.get("MATNR"), i.get("WERKS"), h.get(order_date) or h.get("BEDAT") or h.get("AEDAT"),
                              i.get("MENGE"), deleted=text(i.get("LOEKZ")) != "", closed=text(i.get("ELIKZ")) != "",
                              expects_receipt=("WEPOS" not in i or i.get("WEPOS") is None or text(i.get("WEPOS")) != ""),
                              category=i.get("PSTYP")))
    return out, orphans


def _order(r):
    return text(r.get("client")) + "/" + text(r["EBELN"]) if text(r.get("client")) else text(r["EBELN"])


def sap_schedule(rows):
    return [schedule_line(_order(r), r["EBELP"], r.get("ETENR"), r.get("EINDT"), r.get("MENGE"), r.get("SLFDT")) for r in rows]


def sap_receipts(rows, goods_receipt="1", debit="S", receipt_date="BUDAT"):
    """EKBE rows as goods movements: only the rows whose transaction type (VGABE) is a goods receipt. Invoices, which
    are rows of the same table, are left out. A line on the other side than `debit` takes the quantity out again."""
    out, other = [], 0
    for r in rows:
        if text(r.get("VGABE")) != goods_receipt:
            other += 1
            continue
        out.append(receipt(_order(r), r["EBELP"], r.get(receipt_date) or r.get("BUDAT") or r.get("CPUDT"), r.get("MENGE"),
                           taken_back=text(r.get("SHKZG")).upper() != debit, movement=r.get("BWART"),
                           doc=text(r.get("BELNR")) + "/" + text(r.get("BUZEI"))))
    return out, other


# ---- the count
def _net(moves, returns, return_cancels, notes):
    """What was received and stayed received: [date, quantity] in date order. A cancellation takes its quantity off the
    receipt closest in time before it. A return to the supplier (and its cancellation) is counted and leaves the
    receipt as it is: the goods did arrive on that day."""
    kept = []
    for m in sorted((m for m in moves if m["date"]), key=lambda m: (m["date"], m["taken_back"])):
        if m["movement"] in returns or m["movement"] in return_cancels:
            notes["returns"] += m["movement"] in returns
            continue
        if not m["taken_back"]:
            kept.append([m["date"], m["quantity"]])
            continue
        notes["cancelled_receipts"] += 1
        left = m["quantity"]
        for k in reversed(kept):
            take = min(k[1], left)
            k[1] -= take
            left -= take
            if left <= EPS:
                break
    return [k for k in kept if k[1] > EPS]


def build(orders, schedule, receipts, today, promise="delivery", returns=("122", "161"), return_cancels=("123", "162"),
          no_receipt_categories=()):
    """One row per schedule line, and what was left out and why.

    promise: "delivery" reads the schedule line's delivery date as the promise, "statistical" its statistical delivery date."""
    notes = defaultdict(int)
    sched, moves = defaultdict(list), defaultdict(list)
    for s in schedule:
        sched[(s["order"], s["item"])].append(s)
    for m in receipts:
        moves[(m["order"], m["item"])].append(m)
    known = {(o["order"], o["item"]) for o in orders}
    notes["receipts_without_order_line"] = sum(len(v) for k, v in moves.items() if k not in known)
    rows = []
    for o in orders:
        key = (o["order"], o["item"])
        if o["deleted"]:
            notes["deleted"] += 1
            continue
        if not o["expects_receipt"] or (o["category"] and o["category"] in no_receipt_categories):
            notes["no_receipt_expected"] += 1
            continue
        got = _net(moves.get(key, []), set(returns), set(return_cancels), notes)
        first_any = min((m["date"] for m in moves.get(key, []) if m["date"] and not m["taken_back"]), default=None)
        lines = sorted(sched.get(key, []), key=lambda s: (s["promised"] or _dt.date.max, s["line"]))
        if not lines:
            notes["no_schedule_line"] += 1
            lines = [schedule_line(o["order"], o["item"], "", None, o["quantity"])]
        if len(lines) > 1:
            notes["items_with_several_schedule_lines"] += 1
        if len(got) > 1:
            notes["items_with_several_receipts"] += 1
        queue = [list(g) for g in got]
        for s in lines:
            need, received, first, complete, parts, last = s["quantity"], 0.0, None, None, 0, None
            while queue and need - received > EPS:
                take = min(queue[0][1], need - received)
                received += take
                queue[0][1] -= take
                first, last, parts = first or queue[0][0], queue[0][0], parts + 1
                if queue[0][1] <= EPS:
                    queue.pop(0)
            if need > EPS and need - received <= EPS:
                complete = last
            promised = s["statistical"] if promise == "statistical" and s["statistical"] else s["promised"]
            row = {"order": o["order"], "item": o["item"], "line": s["line"], "supplier": o["supplier"], "material": o["material"],
                   "plant": o["plant"], "ordered": o["ordered"], "promised": promised, "delivery_date": s["promised"],
                   "statistical_date": s["statistical"], "quantity": need, "received": round(received, 6), "first": first,
                   "complete": complete, "receipts": parts, "first_any": first_any if s is lines[0] else first,
                   "changed": bool(s["statistical"] and s["promised"] and s["statistical"] != s["promised"])}
            if complete:
                row["status"] = "received"
            elif o["closed"] and received > EPS:
                row["status"], row["complete"] = "closed short", last
                notes["closed_short"] += 1
            elif o["closed"]:
                row["status"] = "closed without receipt"
                notes["closed_without_receipt"] += 1
            elif promised is None:
                row["status"] = "open, no promised date"
            elif promised < today:
                row["status"] = "overdue"
            else:
                row["status"] = "not due yet"
            done = row["complete"]
            row["lead_days"] = (done - o["ordered"]).days if done and o["ordered"] else None
            row["first_lead_days"] = (row["first_any"] - o["ordered"]).days if row["first_any"] and o["ordered"] else None
            row["days_late"] = (done - promised).days if done and promised else None
            row["first_days_late"] = (row["first_any"] - promised).days if row["first_any"] and promised else None
            row["overdue_days"] = (today - promised).days if row["status"] == "overdue" else None
            rows.append(row)
        if queue:
            notes["items_over_delivered"] += 1
    notes["lines"] = len(rows)
    notes["changed_dates"] = sum(r["changed"] for r in rows)
    notes["no_promised_date"] = sum(r["promised"] is None for r in rows)
    notes["no_order_date"] = sum(r["ordered"] is None for r in rows)
    return rows, dict(notes)


def _summary(rows):
    """The count for one group of schedule lines: by the rule, and by the simple count beside it."""
    timed = [r for r in rows if r["status"] in ("received", "closed short")]
    leads = [r["lead_days"] for r in timed if r["lead_days"] is not None]
    judged = [r for r in timed if r["days_late"] is not None]
    overdue = [r for r in rows if r["status"] == "overdue"]
    counted = len(judged) + len(overdue)
    on_time = sum(r["days_late"] <= 0 for r in judged)
    touched = [r for r in rows if r["first_days_late"] is not None]
    first_leads = [r["first_lead_days"] for r in rows if r["first_lead_days"] is not None]
    lo, hi = middle_half(leads)
    return {"lines": counted, "received": len(judged), "overdue": len(overdue), "partly_received": sum(r["received"] > EPS for r in overdue),
            "oldest_overdue_days": max((r["overdue_days"] for r in overdue), default=None),
            "on_time": on_time, "late": counted - on_time, "share_on_time": round(on_time / counted, 4) if counted else None,
            "days": median(leads) if leads else None, "days_from": lo, "days_to": hi, "days_longest": max(leads, default=None),
            "days_counted": len(leads), "usually_late": median([r["days_late"] for r in judged]) if judged else None,
            "simple_lines": len(touched), "simple_on_time": sum(r["first_days_late"] <= 0 for r in touched),
            "simple_share_on_time": round(sum(r["first_days_late"] <= 0 for r in touched) / len(touched), 4) if touched else None,
            "simple_days": median(first_leads) if first_leads else None,
            "enough": counted >= MIN_LINES}


def report(rows, notes, today):
    """Per supplier, and per supplier and item: the count by the rule and the simple count; the two lists; what to note."""
    start = months_back(today, HISTORY_MONTHS)
    window = [r for r in rows if r["status"] not in ("not due yet", "closed without receipt", "open, no promised date")
              and ((r["promised"] or r["ordered"] or today) >= start)]
    by, pair = defaultdict(list), defaultdict(list)
    for r in window:
        by[r["supplier"]].append(r)
        pair[(r["supplier"], r["material"])].append(r)
    suppliers = [{"supplier": s, **_summary(v)} for s, v in sorted(by.items())]
    enough = [s for s in suppliers if s["enough"] and s["share_on_time"] is not None]
    few = [s for s in suppliers if not (s["enough"] and s["share_on_time"] is not None)]
    rule = sorted(enough, key=lambda s: (s["share_on_time"], -s["late"], s["supplier"]))
    simple = sorted(enough, key=lambda s: (s["simple_share_on_time"] if s["simple_share_on_time"] is not None else 2, -s["late"], s["supplier"]))
    items = [{"supplier": s, "material": m, **_summary(v)} for (s, m), v in sorted(pair.items())]
    m_start = months_back(today, MEASURE_MONTHS)
    recent = _summary([r for r in window if (r["promised"] or today) >= m_start])
    overdue = sorted((r for r in rows if r["status"] == "overdue"), key=lambda r: (-r["overdue_days"], r["order"], r["item"], r["line"]))
    by_stat = None
    if notes.get("changed_dates"):
        judged = [r for r in window if r["statistical_date"] and (r["complete"] or r["status"] == "overdue")]
        ok = sum(bool(r["complete"]) and r["complete"] <= r["statistical_date"] for r in judged)
        ok_delivery = sum(bool(r["complete"]) and r["delivery_date"] is not None and r["complete"] <= r["delivery_date"] for r in judged)
        by_stat = {"lines": len(judged), "on_time_by_statistical": ok, "on_time_by_delivery": ok_delivery}
    return {"today": today, "from": start, "rows": rows, "notes": notes, "suppliers": suppliers, "rule": rule, "simple": simple, "few": few,
            "items": [i for i in items if i["enough"]], "items_too_few": sum(not i["enough"] for i in items),
            "all": _summary(window), "measure": {"share_on_time": recent["share_on_time"], "lines": recent["lines"], "overdue_now": len(overdue)},
            "overdue": overdue, "two_dates": by_stat,
            "same_order": [s["supplier"] for s in rule[:TOP]] == [s["supplier"] for s in simple[:TOP]]}


# ---- what the notebook says
def _pct(x):
    return "no lines" if x is None else f"{x:.0%}"


def same_list_words(r):
    if not r["rule"]:
        return f"No supplier has {MIN_LINES} counted lines yet, so there is no list."
    n = min(TOP, len(r["rule"]))
    if r["same_order"]:
        return (f"The first {n} suppliers come in the same order both ways. The simple count is enough here: the fuller one "
                "tells you nothing more about who is first.")
    moved = sum(a["supplier"] != b["supplier"] for a, b in zip(r["rule"][:n], r["simple"][:n]))
    return f"{moved} of the first {n} places hold another supplier when the count is the simple one."


def flatter_words(r):
    a = r["all"]
    return (f"Counted the simple way, {_pct(a['simple_share_on_time'])} of {a['simple_lines']} lines were on time. Counted by the rule, "
            f"{_pct(a['share_on_time'])} of {a['lines']} were. The simple count stops at the first receipt of a line and leaves out "
            "the lines that have no receipt at all.")


def said(r):
    n, a = r["notes"], r["all"]
    out = [f"{n['lines']} schedule lines on order lines that expect goods; {a['lines']} of them were promised since {r['from'].isoformat()} "
           f"and are received or overdue, and those are counted."]
    for key, words in (("deleted", "Order lines marked deleted, left out"),
                       ("no_receipt_expected", "Order lines that expect no goods receipt (services and the like), left out because they have no day of arrival"),
                       ("items_with_several_receipts", "Order lines received in more than one delivery, each counted from the day the whole quantity was there"),
                       ("items_with_several_schedule_lines", "Order lines with more than one schedule line, where each schedule line is counted by itself and receipts fill them in date order"),
                       ("cancelled_receipts", "Cancelled goods receipts, each taken off the receipt before it, so a receipt that was undone is not a delivery"),
                       ("returns", "Returns to the supplier, where the receipt keeps its day and the return is only counted here"),
                       ("closed_short", "Schedule lines closed with less than the ordered quantity, counted from their last receipt"),
                       ("closed_without_receipt", "Schedule lines closed with nothing received, shown and not counted as late or on time"),
                       ("no_schedule_line", "Order lines without a schedule line and so without a promised date, whose days are counted but not on time or late"),
                       ("changed_dates", "Schedule lines with two different dates (the delivery date and the statistical delivery date)"),
                       ("items_over_delivered", "Order lines that received more than was ordered, where the rest is not counted"),
                       ("receipts_without_order_line", "Goods movements that name an order line missing from the order table, left out"),
                       ("no_order_date", "Schedule lines without an order date, counted as on time or late but not in days")):
        if n.get(key):
            out.append(f"{words}: {n[key]}.")
    if r["two_dates"]:
        t = r["two_dates"]
        out.append(f"Of the {t['lines']} lines with a statistical delivery date, {t['on_time_by_delivery']} were on time by the delivery date and "
                   f"{t['on_time_by_statistical']} by the statistical date. Say which of the two is your promise in the first cell.")
    out.append(f"Schedule lines past their promised date and not fully received: {a['overdue']} ({a['partly_received']} of them partly "
               "received). They are in the count as late. Leaving them out would flatter the supplier.")
    out.append(flatter_words(r))
    if r["few"]:
        out.append(f"Suppliers with fewer than {MIN_LINES} counted lines, too few to say and shown apart: {len(r['few'])}.")
    out.append(same_list_words(r))
    return out
