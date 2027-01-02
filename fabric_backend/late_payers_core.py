# Who pays late, and who do we call first? The counting, in plain Python (no Spark, no pandas, no model), so the same
# functions run anywhere: Krusgraph's tests run this very text on invented rows, and the notebook holds it as one cell.
#
# One list of lines goes in, whatever the source: an invoice, a credit note or a payment per line. Out come the
# invoices with what is still open, how each customer usually pays, the call list and the simple list beside it.
# Amounts in different currencies are never added: every amount is kept per currency.
import datetime as _dt
from collections import defaultdict
from statistics import median

HISTORY_MONTHS = 12      # "usually" means: the invoices paid in the last 12 months
RECENT_MONTHS = 3        # "lately" means: the last 3 of them
MIN_INVOICES = 5         # fewer paid invoices than this: too few to say how the customer usually pays
MIN_TREND = 3            # paid invoices needed lately, and before, to say better or worse
WORSE_DAYS = 5           # lately this many days later than before: "getting worse" (earlier: "getting better")
CALL_TOP = 10            # how many customers the two lists are compared on
LOOK_BACK_DAYS = (120, 90, 60)   # the look-back: the lists as they would have been this many days ago
WAIT_DAYS = 30           # ... and what was still unpaid this many days after that
TEST_MONTHS = 3          # the guess is tested on invoices paid in the last 3 months
MIN_TEST = 20            # fewer tested invoices than this: the guess is not tested and not used
MEASURE_MONTHS = 6       # "measure it yourself": the invoices paid in the last 6 months
VERY_LATE = 30           # ... and the share of their amount paid more than 30 days late
CENT = 0.005             # amounts closer than this are the same amount
AGES = ((0, "not due yet"), (30, "1 to 30 days"), (60, "31 to 60 days"), (90, "61 to 90 days"), (None, "over 90 days"))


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
        return float(v) if v is not None and str(v).strip() != "" else None
    except (TypeError, ValueError):
        return None


def text(v):
    return "" if v is None else str(v).strip()


def months_back(day, months):
    y, m = divmod(day.year * 12 + day.month - 1 - months, 12)
    last = (_dt.date(y + (m == 11), (m + 1) % 12 + 1, 1) - _dt.timedelta(days=1)).day
    return _dt.date(y, m + 1, min(day.day, last))


def line(customer, doc, kind, date, amount, currency="", due=None, paid=None, ref="", cancelled=False, blocked="",
         special="", terms_days=None, agreed_days=None, terms_key="", agreed_key=""):
    """One line. kind: 'invoice', 'credit' (a credit note) or 'payment'. ref: the invoice a credit or payment is for."""
    return {"customer": text(customer), "doc": text(doc), "kind": kind, "date": as_date(date), "amount": abs(number(amount) or 0.0),
            "currency": text(currency), "due": as_date(due), "paid": as_date(paid), "ref": text(ref), "cancelled": bool(cancelled),
            "blocked": text(blocked), "special": text(special), "terms_days": terms_days, "agreed_days": agreed_days,
            "terms_key": text(terms_key), "agreed_key": text(agreed_key)}


# ---- a general invoice table and a payments table
def table_lines(invoices, payments, customers=()):
    """Rows of an invoice table, a payments table and (if there is one) a customer table, as lines.

    invoices: invoice, customer, invoice_date, amount, and where the table has them: due_date, terms_days, currency,
    cancelled, credit_for (the invoice a credit note is for), disputed, order_terms_days. A negative amount is a credit note.
    payments: customer, paid_date, amount, and where they exist: invoice (empty: paid on account), currency.
    customers: customer, terms_days (what the customer was promised in general).
    """
    agreed = {text(c.get("customer")): number(c.get("terms_days")) for c in customers}
    out = []
    for r in invoices:
        amount, day, due = number(r.get("amount")) or 0.0, as_date(r.get("invoice_date")), as_date(r.get("due_date"))
        days = number(r.get("terms_days"))
        if due is None and days is not None and day is not None:
            due = day + _dt.timedelta(days=int(days))                    # the due date from the invoice's own terms
        if days is None and due is not None and day is not None:
            days = (due - day).days
        promised = number(r.get("order_terms_days"))
        if promised is None:
            promised = agreed.get(text(r.get("customer")))
        credit = amount < 0 or text(r.get("credit_for")) != ""
        out.append(line(r.get("customer"), r.get("invoice"), "credit" if credit else "invoice", day, amount, r.get("currency"), due,
                        ref=r.get("credit_for"), cancelled=truthy(r.get("cancelled")), blocked="disputed" if truthy(r.get("disputed")) else "",
                        terms_days=None if days is None else int(days), agreed_days=None if promised is None else int(promised)))
    for r in payments:
        out.append(line(r.get("customer"), "", "payment", r.get("paid_date"), r.get("amount"), r.get("currency"), ref=r.get("invoice")))
    return out


def truthy(v):
    return text(v).lower() in ("1", "true", "yes", "y", "x", "cancelled", "canceled", "void", "disputed")


# ---- SAP's customer ledger: open items (BSID) and cleared items (BSAD)
def sap_net_days(r):
    """The days to the net due date: the last of the three day fields that is filled (ZBD3T, else ZBD2T, else ZBD1T)."""
    for f in ("ZBD3T", "ZBD2T", "ZBD1T"):
        d = number(r.get(f))
        if d:
            return int(d)
    return 0


def sap_lines(rows, debit="S", credit_memo_types=()):
    """Rows of BSID and BSAD (SAP's field names; `agreed_key` from KNB1 and `reversed_with` from BKPF where they were
    read) as lines. A debit line is an invoice, a credit line a payment or a credit note. The due date is SAP's own
    (NETDT) where the table has it, else the baseline date plus the net days."""
    out = []
    for r in rows:
        base = as_date(r.get("ZFBDT"))
        days = sap_net_days(r)
        due = as_date(r.get("NETDT")) or (base + _dt.timedelta(days=days) if base else None)
        is_debit = text(r.get("SHKZG")).upper() == debit
        kind = "invoice" if is_debit else ("credit" if text(r.get("BLART")) in credit_memo_types else "payment")
        blocked = " and ".join(w for w, f in (("payment block", "ZLSPR"), ("dunning block", "MANSP")) if text(r.get(f)))
        out.append(line(text(r.get("KUNNR")).lstrip("0") or text(r.get("KUNNR")), r.get("BELNR"), kind,
                        r.get("BLDAT") or r.get("BUDAT"), r.get("WRBTR"), r.get("WAERS"), due if is_debit else None, r.get("AUGDT"),
                        ref="" if is_debit else r.get("REBZG"), cancelled=text(r.get("reversed_with")) != "", blocked=blocked,
                        special=r.get("UMSKZ"), terms_days=days if base else None, terms_key=r.get("ZTERM"),
                        agreed_key=r.get("agreed_key")))
    return out


# ---- from lines to invoices
def build(lines, today):
    """The invoices as they stood on `today`, each with what was still open, and what was left out and why.

    A payment or credit note that names its invoice is taken off that invoice. An invoice is paid on the day the last
    part arrived, so an invoice paid in parts is as late as its last part. Lines dated after `today` are not seen.
    """
    notes = {"cancelled": 0, "credited_in_full": 0, "paid_in_parts": 0, "no_terms": defaultdict(lambda: [0, 0.0]),
             "other_currency": 0, "on_account": defaultdict(float), "open_credit": defaultdict(float), "special": defaultdict(float),
             "currencies": set(), "lines": 0}
    seen = [x for x in lines if x["date"] is None or x["date"] <= today]
    notes["lines"] = len(seen)
    cancelled = {(x["customer"], x["doc"]) for x in seen if x["cancelled"] and x["kind"] == "invoice"}
    docs = {(x["customer"], x["doc"]) for x in seen if x["kind"] == "invoice"}
    for_invoice = defaultdict(list)
    for x in seen:
        if x["kind"] != "invoice" and (x["customer"], x["ref"]) in docs and not x["cancelled"] and not x["special"]:
            for_invoice[(x["customer"], x["ref"])].append(x)
    invoices = []
    for x in seen:
        if x["kind"] != "invoice":
            continue
        if x["cancelled"]:
            notes["cancelled"] += 1
            continue
        if x["special"]:                                               # a down payment request and the like: not an invoice
            notes["special"][(x["customer"], x["currency"])] += x["amount"]
            continue
        notes["currencies"].add(x["currency"])
        parts = sorted(for_invoice.get((x["customer"], x["doc"]), []), key=lambda p: (p["date"] or today, p["kind"]))
        same = [p for p in parts if p["currency"] == x["currency"]]
        notes["other_currency"] += len(parts) - len(same)
        credited = sum(p["amount"] for p in same if p["kind"] == "credit")
        paid, open_amount, got = None, x["amount"], 0.0
        if x["paid"] is not None and x["paid"] <= today:               # the ledger says when it was cleared
            paid, open_amount = x["paid"], 0.0
            n_parts = sum(1 for p in same if p["date"] and p["date"] < paid)
        else:
            n_parts = 0
            for p in same:
                got += p["amount"]
                n_parts += 1
                if got >= x["amount"] - CENT:
                    paid = p["date"]
                    break
            open_amount = 0.0 if paid else x["amount"] - got
            n_parts = n_parts - 1 if paid else n_parts
        full_credit = credited >= x["amount"] - CENT
        if full_credit:
            notes["credited_in_full"] += 1
        elif paid and n_parts > 0:
            notes["paid_in_parts"] += 1
        if x["due"] is None and not full_credit:
            n = notes["no_terms"][(x["customer"], x["currency"])]
            n[0], n[1] = n[0] + 1, n[1] + (open_amount if not paid else 0.0)
        invoices.append({"customer": x["customer"], "doc": x["doc"], "currency": x["currency"], "amount": x["amount"], "date": x["date"],
                         "due": x["due"], "paid": paid, "open": round(open_amount, 2), "credited": full_credit, "blocked": x["blocked"],
                         "terms_days": x["terms_days"], "agreed_days": x["agreed_days"], "terms_key": x["terms_key"],
                         "agreed_key": x["agreed_key"],
                         "days_late": (paid - x["due"]).days if paid and x["due"] and not full_credit else None,
                         "days_overdue": (today - x["due"]).days if not paid and x["due"] and x["due"] < today else 0})
    for x in seen:                                                     # money that names no invoice: shown beside, never taken off
        if x["kind"] == "invoice" or x["cancelled"] or (x["paid"] is not None and x["paid"] <= today):
            continue
        if (x["customer"], x["ref"]) in cancelled:
            continue
        key = (x["customer"], x["currency"])
        if x["special"]:
            notes["special"][key] += x["amount"]
        elif (x["customer"], x["ref"]) not in docs:                    # no invoice named, or one that is not in the table
            notes["on_account" if x["kind"] == "payment" else "open_credit"][key] += x["amount"]
    agreed_days_from_keys(invoices)
    return invoices, notes


def agreed_days_from_keys(invoices):
    """SAP gives the customer's terms as a key, not as days. The days of a key are read from the invoices that carry it:
    the number of days most of them have."""
    days = defaultdict(lambda: defaultdict(int))
    for i in invoices:
        if i["terms_key"] and i["terms_days"] is not None:
            days[i["terms_key"]][i["terms_days"]] += 1
    usual = {k: max(sorted(v), key=lambda d: v[d]) for k, v in days.items()}
    for i in invoices:
        if i["agreed_days"] is None and i["agreed_key"] in usual:
            i["agreed_days"] = usual[i["agreed_key"]]


# ---- how each customer usually pays
def habits(invoices, today):
    """Per customer, from the invoices paid in the last HISTORY_MONTHS: how many days late it usually pays (the middle
    one of them), how many invoices that rests on, the share paid late, and whether it is getting worse."""
    since, lately = months_back(today, HISTORY_MONTHS), months_back(today, RECENT_MONTHS)
    by = defaultdict(list)
    for i in invoices:
        if i["days_late"] is not None and since < i["paid"] <= today:
            by[i["customer"]].append(i)
    out = {}
    for c, rows in by.items():
        late = [i["days_late"] for i in rows]
        recent = [i["days_late"] for i in rows if i["paid"] > lately]
        before = [i["days_late"] for i in rows if i["paid"] <= lately]
        if len(recent) >= MIN_TREND and len(before) >= MIN_TREND:
            change = median(recent) - median(before)
            trend = "getting worse" if change >= WORSE_DAYS else ("getting better" if change <= -WORSE_DAYS else "about the same")
        else:
            change, trend = None, "too few to say"
        out[c] = {"invoices": len(late), "usual_days_late": float(median(late)) if len(late) >= MIN_INVOICES else None,
                  "share_late": sum(1 for d in late if d > 0) / len(late), "trend": trend,
                  "change_days": None if change is None else float(change), "lately": float(median(recent)) if recent else None}
    return out


def amount_in(v, cur):
    """An amount in words with its currency: "50,000 in SEK", "1,250.50 in EUR"; whole amounts without decimals."""
    words = f"{v:,.2f}"
    words = words[:-3] if words.endswith(".00") else words
    return f"{words} in {cur}" if cur else words


# ---- the call list, and the simple list beside it
RULE = ("Call first the customer with the most money that is later than that customer usually pays. "
        "Where two are equal, the one with more overdue comes first.")
SIMPLE = "The simple list: the customer with the most overdue comes first."


def call_lists(invoices, habit, today):
    """Per currency, one row per customer with something overdue, in the order of the rule and of the simple list.

    Overdue: open, past its due date, and not blocked or disputed. Later than usual: overdue by more days than the
    customer usually pays late (a customer with too few invoices to say is compared with paying on the due date).
    """
    rows = {}
    for i in invoices:
        if i["open"] <= CENT or i["credited"] or not i["due"]:
            continue
        key = (i["currency"], i["customer"])
        h = habit.get(i["customer"], {})
        r = rows.setdefault(key, {"customer": i["customer"], "currency": i["currency"], "overdue": 0.0, "invoices_overdue": 0,
                                  "oldest_days": 0, "later_than_usual": 0.0, "blocked": 0.0, "not_due": 0.0,
                                  "usual_days_late": h.get("usual_days_late"), "invoices": h.get("invoices", 0),
                                  "trend": h.get("trend", "too few to say")})
        if i["due"] >= today:
            r["not_due"] += i["open"]
        elif i["blocked"]:
            r["blocked"] += i["open"]
        else:
            r["overdue"] += i["open"]
            r["invoices_overdue"] += 1
            r["oldest_days"] = max(r["oldest_days"], i["days_overdue"])
            if i["days_overdue"] > max(r["usual_days_late"] or 0, 0):
                r["later_than_usual"] += i["open"]
    out = {}
    for cur in sorted({k[0] for k in rows}):
        mine = [r for (c, _), r in rows.items() if c == cur and (r["overdue"] > CENT)]
        for r in mine:
            r["overdue"], r["later_than_usual"] = round(r["overdue"], 2), round(r["later_than_usual"], 2)
        rule = sorted(mine, key=lambda r: (-r["later_than_usual"], -r["overdue"], r["customer"]))
        simple = sorted(mine, key=lambda r: (-r["overdue"], r["customer"]))
        k = first_few(len(mine))
        a, b = [r["customer"] for r in rule[:k]], [r["customer"] for r in simple[:k]]
        out[cur] = {"rule": rule, "simple": simple, "same": [r["customer"] for r in rule] == [r["customer"] for r in simple],
                    "first": k, "only_rule": [c for c in a if c not in b], "only_simple": [c for c in b if c not in a],
                    "blocked": round(sum(r["blocked"] for (c, _), r in rows.items() if c == cur), 2),
                    "not_due": round(sum(r["not_due"] for (c, _), r in rows.items() if c == cur), 2),
                    "overdue": round(sum(r["overdue"] for r in mine), 2)}
    return out


def first_few(n):
    """How many customers "first" means when the two lists are compared: CALL_TOP, or half the list when the list is
    short (with every customer on both lists there would be nothing to compare)."""
    return min(CALL_TOP, max(1, n // 2))


def same_list_words(cur, lists):
    x = lists[cur]
    if not x["rule"]:
        return f"{cur}: nothing is overdue.".strip()
    if x["same"]:
        return f"{cur}: the rule gives the same list as the simple one. Use the simple list: the rule adds nothing here.".strip()
    if not x["only_rule"]:
        return (f"{cur}: the rule and the simple list put the same {x['first']} customer(s) first, in another order further down. "
                "The rule changes little here.").strip()
    return (f"{cur}: {len(x['only_rule'])} of the first {x['first']} customers differ{'s' if len(x['only_rule']) == 1 else ''}. The rule puts {', '.join(x['only_rule'])} "
            f"there, the simple list {', '.join(x['only_simple'])}. Both lists are shown; you decide which to call from.").strip()


# ---- looking back: did the rule point at more stuck money than the simple list?
def look_back(lines, today):
    """The two lists as they would have been LOOK_BACK_DAYS ago, from what was known then, and how much of the first
    customers' overdue money was still unpaid WAIT_DAYS later. Per currency: the rule's sum and the simple list's."""
    out = defaultdict(lambda: {"rule": 0.0, "simple": 0.0, "dates": 0, "differed": 0, "first": 0})
    for back in LOOK_BACK_DAYS:
        then = today - _dt.timedelta(days=back)
        inv_then, _ = build(lines, then)
        lists = call_lists(inv_then, habits(inv_then, then), then)
        later = {(i["customer"], i["doc"], i["currency"]): i["open"] for i in build(lines, then + _dt.timedelta(days=WAIT_DAYS))[0]}
        for cur, x in lists.items():
            if len(x["rule"]) < 2:
                continue
            k = first_few(len(x["rule"]))
            first = {name: {r["customer"] for r in x[name][:k]} for name in ("rule", "simple")}
            out[cur]["dates"] += 1
            out[cur]["first"] = max(out[cur]["first"], k)
            out[cur]["differed"] += 0 if first["rule"] == first["simple"] else 1
            for name in ("rule", "simple"):
                out[cur][name] += sum(later.get((i["customer"], i["doc"], i["currency"]), 0.0) for i in inv_then
                                      if i["currency"] == cur and i["customer"] in first[name] and i["days_overdue"] > 0
                                      and not i["blocked"])
    return {cur: {**v, "rule": round(v["rule"], 2), "simple": round(v["simple"], 2)} for cur, v in out.items()}


def look_back_words(cur, lb):
    v = lb.get(cur)
    if not v or not v["dates"]:
        return f"{cur}: too little history to look back.".strip()
    if not v["differed"]:
        return (f"{cur}: looking back at {v['dates']} earlier days, the rule and the simple list put the same customers first. "
                "The rule adds nothing here: use the simple list.").strip()
    how = ("more than" if v["rule"] > v["simple"] + CENT else "less than" if v["rule"] < v["simple"] - CENT else "the same as")
    end = ("" if how == "more than" else " The rule did not do better than the simple list here: use the simple list.")
    return (f"{cur}: looking back at {v['dates']} earlier days, the customers the rule put first held {v['rule']:,.0f} that was "
            f"still unpaid {WAIT_DAYS} days later, {how} the {v['simple']:,.0f} held by the simple list's first.{end}").strip()


# ---- a guess for open invoices, tested on later months than it learnt from
def guess_test(invoices, today):
    """Two guesses of how late an invoice will be paid, both made from the invoices paid before the last TEST_MONTHS and
    tested on the ones paid in them. The simple guess: the customer's own usual delay. The other: the middle one of the
    customer's last three. The other is used only if it was closer, on at least MIN_TEST invoices."""
    start = months_back(today, TEST_MONTHS)
    since = months_back(start, HISTORY_MONTHS)
    known, test = defaultdict(list), []
    for i in sorted((i for i in invoices if i["days_late"] is not None), key=lambda i: i["paid"]):
        if since < i["paid"] <= start:
            known[i["customer"]].append(i["days_late"])
        elif start < i["paid"] <= today:
            test.append(i)
    usual, recent = [], []
    for i in test:
        k = known.get(i["customer"], [])
        if len(k) >= MIN_INVOICES:
            usual.append(abs(i["days_late"] - median(k)))
            recent.append(abs(i["days_late"] - median(k[-3:])))
    n = len(usual)
    out = {"tested": n, "off_usual": sum(usual) / n if n else None, "off_last_three": sum(recent) / n if n else None}
    out["use_last_three"] = bool(n >= MIN_TEST and out["off_last_three"] < out["off_usual"])
    return out


def guess_words(g):
    if g["tested"] < MIN_TEST:
        return (f"The guess from a customer's last three invoices was not tested: only {g['tested']} invoices to test it on "
                f"(it takes {MIN_TEST}). It is left out; expected dates use the customer's own usual delay.")
    if g["use_last_three"]:
        return (f"Tested on {g['tested']} invoices paid in the last {TEST_MONTHS} months: the guess from the last three invoices was "
                f"off by {g['off_last_three']:.1f} days, the customer's own usual delay by {g['off_usual']:.1f}. The last three were "
                "closer, so expected dates use them.")
    return (f"Tested on {g['tested']} invoices paid in the last {TEST_MONTHS} months: the guess from the last three invoices did not "
            f"beat the customer's own usual delay (off by {g['off_last_three']:.1f} days against {g['off_usual']:.1f}). It is left "
            "out; expected dates use the usual delay.")


def expected(invoices, habit, guess, today):
    """For each open invoice with a due date: when it is expected to be paid, from how its customer usually pays."""
    last3 = defaultdict(list)
    if guess["use_last_three"]:
        since = months_back(today, HISTORY_MONTHS)
        for i in sorted((i for i in invoices if i["days_late"] is not None and i["paid"] > since), key=lambda i: i["paid"]):
            last3[i["customer"]].append(i["days_late"])
    out = []
    for i in invoices:
        if i["open"] <= CENT or i["credited"] or not i["due"]:
            continue
        h = habit.get(i["customer"], {})
        days = h.get("usual_days_late")
        if guess["use_last_three"] and len(last3[i["customer"]]) >= MIN_INVOICES:
            days = median(last3[i["customer"]][-3:])
        day = i["due"] + _dt.timedelta(days=round(days)) if days is not None else None
        out.append({"customer": i["customer"], "invoice": i["doc"], "currency": i["currency"], "open": i["open"], "due": i["due"],
                    "days_overdue": i["days_overdue"], "blocked": i["blocked"], "expected_paid": day,
                    "later_than_expected": bool(day and day < today)})
    return sorted(out, key=lambda r: (r["currency"], r["customer"], r["due"], r["invoice"]))


# ---- late, or promised longer?
def terms(invoices):
    """Paid invoices whose own terms and the customer's (or the order's) terms are both known: how many were late by
    their own terms, and how many only look late because the invoice gave more days than the customer was promised."""
    out = {"compared": 0, "late": 0, "promised_longer": 0, "longer_terms": 0, "shorter_terms": 0, "by_customer": {}}
    for i in invoices:
        if i["terms_days"] is None or i["agreed_days"] is None or i["credited"]:
            continue
        out["compared"] += 1
        extra = i["terms_days"] - i["agreed_days"]
        c = out["by_customer"].setdefault(i["customer"], {"customer": i["customer"], "invoices": 0, "longer_terms": 0, "extra_days": [],
                                                           "late": 0, "promised_longer": 0})
        c["invoices"] += 1
        if extra > 0:
            out["longer_terms"] += 1
            c["longer_terms"] += 1
            c["extra_days"].append(extra)
        elif extra < 0:
            out["shorter_terms"] += 1
        if i["days_late"] is None:
            continue
        if i["days_late"] > 0:
            out["late"] += 1
            c["late"] += 1
        elif extra > 0 and i["days_late"] + extra > 0:                  # after the customer's terms, inside the invoice's
            out["promised_longer"] += 1
            c["promised_longer"] += 1
    rows = []
    for c in out["by_customer"].values():
        if c["longer_terms"]:
            rows.append({**c, "extra_days": median(c["extra_days"])})
    out["by_customer"] = sorted(rows, key=lambda c: (-c["promised_longer"], -c["longer_terms"], c["customer"]))
    return out


# ---- open amounts by age, and the two numbers to note today
def ages(invoices):
    out = defaultdict(lambda: {name: 0.0 for _, name in AGES})
    for i in invoices:
        if i["open"] <= CENT or i["credited"] or not i["due"]:
            continue
        name = next(n for top, n in AGES if top is None or i["days_overdue"] <= top)
        out[i["currency"]][name] += i["open"]
    return {cur: {k: round(v, 2) for k, v in row.items()} for cur, row in out.items()}


def measure(invoices, today):
    """Per currency, for the invoices paid in the last MEASURE_MONTHS: the days late weighted by amount (a large invoice
    counts for more), and the share of the amount that was paid more than VERY_LATE days late."""
    since = months_back(today, MEASURE_MONTHS)
    by = defaultdict(lambda: [0.0, 0.0, 0.0, 0])
    for i in invoices:
        if i["days_late"] is None or not since < i["paid"] <= today:
            continue
        b = by[i["currency"]]
        b[0] += i["amount"]
        b[1] += i["amount"] * i["days_late"]
        b[2] += i["amount"] if i["days_late"] > VERY_LATE else 0.0
        b[3] += 1
    return {cur: {"invoices": b[3], "amount": round(b[0], 2), "days_late_weighted": round(b[1] / b[0], 1) if b[0] else None,
                  "share_very_late": round(b[2] / b[0], 3) if b[0] else None} for cur, b in sorted(by.items())}


# ---- one customer under two numbers: reported, never merged
def same_customer(pairs, lists):
    """pairs: (customer number, a value that is the same for the same company, already made unreadable). Numbers that
    share a value are listed together with what each has overdue. Nothing is added up across them in the lists."""
    groups = defaultdict(set)
    for customer, value in pairs:
        if text(value):
            groups[text(value)].add(text(customer).lstrip("0") or text(customer))
    out = []
    for numbers in sorted((sorted(g) for g in groups.values() if len(g) > 1)):
        over = {cur: {r["customer"]: r["overdue"] for r in x["rule"] if r["customer"] in numbers} for cur, x in lists.items()}
        out.append({"customers": numbers, "overdue": {cur: v for cur, v in over.items() if v}})
    return out


# ---- everything at once
def report(lines, today, pairs=()):
    invoices, notes = build(lines, today)
    habit = habits(invoices, today)
    lists = call_lists(invoices, habit, today)
    guess = guess_test(invoices, today)
    lb = look_back(lines, today)
    return {"today": today, "invoices": invoices, "notes": notes, "habits": habit, "lists": lists, "guess": guess,
            "look_back": lb, "expected": expected(invoices, habit, guess, today), "terms": terms(invoices),
            "ages": ages(invoices), "measure": measure(invoices, today), "same_customer": same_customer(pairs, lists),
            "paid": sum(1 for i in invoices if i["days_late"] is not None)}


def said(r):
    """What the notebook prints, sentence by sentence: what was read, what was left out and why, and the lists."""
    n, out = r["notes"], []
    curs = sorted(c for c in n["currencies"])
    out.append(f"{len(r['invoices'])} invoices as of {r['today']}: {r['paid']} paid with a due date, "
               f"{sum(1 for i in r['invoices'] if i['open'] > CENT)} with something open.")
    if len(curs) > 1:
        out.append(f"{len(curs)} currencies ({', '.join(c or 'none named' for c in curs)}): every amount is shown per currency and "
                   "never added across them.")
    if n["cancelled"]:
        out.append(f"{n['cancelled']} cancelled invoice(s) left out. They were never owed, so they are neither late nor on time.")
    if n["credited_in_full"]:
        out.append(f"{n['credited_in_full']} invoice(s) were credited in full. That is not a payment: left out of how customers pay.")
    if n["paid_in_parts"]:
        out.append(f"{n['paid_in_parts']} invoice(s) were paid in parts. Each counts as paid on the day the last part arrived.")
    if n["no_terms"]:
        k = sum(v[0] for v in n["no_terms"].values())
        out.append(f"{k} invoice(s) of {len({c for c, _ in n['no_terms']})} customer(s) have no due date and no terms. They are left "
                   "out of late and overdue: no date is made up for them.")
    if n["other_currency"]:
        out.append(f"{n['other_currency']} payment(s) in another currency than their invoice were not taken off it.")
    for key, words in (("on_account", "paid on account without naming an invoice"), ("open_credit", "as credit notes that name no invoice"),
                       ("special", "as special items such as down payments")):
        if n[key]:
            per = defaultdict(float)
            for (_c, cur), v in n[key].items():
                per[cur] += v
            out.append("; ".join(amount_in(v, cur) for cur, v in sorted(per.items())) + f" {words}, from "
                       f"{len({c for c, _ in n[key]})} customer(s). It is shown beside what they owe and not taken off it.")
    blocked = {cur: x["blocked"] for cur, x in r["lists"].items() if x["blocked"] > CENT}
    if blocked:
        out.append("; ".join(amount_in(v, cur) for cur, v in sorted(blocked.items())) + " overdue is blocked or disputed. "
                   "It is kept out of the call list and shown beside it: settle the dispute first.")
    few = sum(1 for x in r["lists"].values() for c in x["rule"] if c["usual_days_late"] is None)
    if few:
        out.append(f"{few} customer(s) on the list have fewer than {MIN_INVOICES} paid invoices: too few to say how they usually pay. "
                   "They are compared with paying on the due date.")
    for g in r["same_customer"]:
        out.append(f"Customers {' and '.join(g['customers'])} look like one company under {len(g['customers'])} numbers. They are "
                   "listed apart; nothing was merged.")
    t = r["terms"]
    if t["compared"]:
        out.append(f"Terms: {t['longer_terms']} of {t['compared']} invoices gave more days than the customer's own terms. "
                   f"{t['promised_longer']} of them were paid after the customer's terms but inside the invoice's: not late, promised longer.")
    out.append("The rule: " + RULE)
    out.append(SIMPLE)
    for cur in r["lists"]:
        out.append(same_list_words(cur, r["lists"]))
        out.append(look_back_words(cur, r["look_back"]))
    out.append(guess_words(r["guess"]))
    out.append("This shows what goes together, not why. A customer can be late because of a dispute, a lost invoice or a "
               "holiday: the rows do not say. You decide who to call.")
    return out
