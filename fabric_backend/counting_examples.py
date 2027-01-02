"""VALUE2 (2 January 2027): the three docs pages of the counting notebooks, each on an invented company.

    Do our suppliers deliver when they say?     lead_times_demo.py     Alpha Pumpar AB
    What lies still in the warehouse?           still_stock_demo.py    Beta Lager AB
    Did we pay an invoice twice?                invoice_pairs_demo.py  Gamma Bygg AB

Every number on a page, and its figure, is one run of that notebook's own code (the `*_core.py` file, plain Python) on
the invented rows, made when the page is rendered:

    python -m fabric_backend.counting_examples        prints the three runs: what each notebook says, and the pages' numbers

`placeholders()` fills the {{CONCEPT_LT_...}}, {{CONCEPT_ST_...}} and {{CONCEPT_IP_...}} marks in DOCS.md and `figures()`
draws the figures (inline SVG in the site's colour tokens, `.v2-*` in site.css; a wide and a narrow drawing each).
Nothing a run gives is typed by hand on a page.
"""
from __future__ import annotations

import datetime
from functools import lru_cache
from html import escape as E


def _n(x) -> str:
    return f"{round(x):,}".replace(",", "\u00a0")          # a space that does not break the number over two lines


def _d(x) -> str:
    """A number with a decimal only when it has one (25, 9.5, -1.5)."""
    return "" if x is None else f"{x:g}"


def _pct(x) -> str:
    return "" if x is None else f"{x:.0%}"


def _day(d: datetime.date) -> str:
    return f"{d.day} {d.strftime('%B')} {d.year}"


def _short(supplier: str) -> str:
    return supplier.lstrip("0") or "0"


def _bars(rows: list[dict], narrow: bool, legend: tuple, head: str, said: str, cls: str) -> str:
    """Rows of two bars on one scale: `outer` (an outline) with `inner` (filled) on top of it, both 0 to 1 of the width.

    rows: label, outer, inner, text (at the right), flag (the text is marked). legend: (class, words) pairs."""
    W, fs = (360, 12) if narrow else (760, 14)
    label = max(len(r["label"]) for r in rows) * (fs * 0.62) + 10
    right = max(len(r["text"]) for r in rows) * (fs * 0.56) + 8
    step, bar = 30, 16
    full = W - label - right
    parts, kx, ky = [], 0, 12
    for c, words in legend:
        parts.append(f'<rect class="{c}" x="{kx}" y="{ky - 10}" width="14" height="12" rx="3"/>'
                     f'<text x="{kx + 20}" y="{ky}" font-size="{fs - 1}">{E(words)}</text>')
        if narrow:
            ky += 16
        else:
            kx += 40 + int(len(words) * fs * 0.56)
    top = ky + (22 if narrow else 34)
    parts.append(f'<text class="v2-head" x="{W}" y="{top - 6}" text-anchor="end" font-size="{fs - 2}">{E(head)}</text>')
    y = top + 6
    for r in rows:
        outer, inner = full * r["outer"], full * r["inner"]
        parts.append(f'<text x="0" y="{y + bar - 3}" font-size="{fs}">{E(r["label"])}</text>'
                     f'<rect class="v2-b" x="{label:.1f}" y="{y}" width="{max(outer, 2):.1f}" height="{bar}" rx="4"/>'
                     + (f'<rect class="v2-a" x="{label:.1f}" y="{y}" width="{max(inner, 2):.1f}" height="{bar}" rx="4"/>' if r["inner"] > 0 else "")
                     + f'<text class="{"v2-text v2-flag" if r.get("flag") else "v2-text"}" x="{W}" y="{y + bar - 3}" text-anchor="end" '
                     f'font-size="{fs - 1}">{E(r["text"])}</text>')
        y += step
    return f'<svg class="cx-svg v2-svg {cls}" viewBox="0 0 {W} {y}" width="{W}" role="img" aria-label="{E(said)}">' + "".join(parts) + "</svg>"


def _figure(name: str, draw, caption: str):
    def wrap(inner: str) -> str:
        return (f'<figure class="cx-fig" id="{name}"><div class="cx-frame"><div class="cx-wide">{draw(False)}</div>'
                f'<div class="cx-narrow">{draw(True)}</div></div><figcaption class="muted tiny">{E(caption)}</figcaption></figure>\n{inner}')
    return wrap


# ------------------------------------------------------------------ Do our suppliers deliver when they say? ----------
@lru_cache(maxsize=1)
def lead_times() -> dict:
    """The sample read exactly as the notebook reads it: four tables, each once, matched in Python."""
    from . import lead_times_core as C
    from . import lead_times_demo as D
    t = D.sap_tables()
    orders, _ = C.sap_orders(t["EKKO"], t["EKPO"])
    receipts, other = C.sap_receipts(t["EKBE"])
    rows, notes = C.build(orders, C.sap_schedule(t["EKET"]), receipts, D.AS_OF)
    r = C.report(rows, notes, D.AS_OF)
    # the mistake the page shows with numbers: joining order lines, schedule lines and the order history
    sched, hist = {}, {}
    for e in t["EKET"]:
        sched[(e["EBELN"], e["EBELP"])] = sched.get((e["EBELN"], e["EBELP"]), 0) + 1
    for h in t["EKBE"]:
        hist[(h["EBELN"], h["EBELP"])] = hist.get((h["EBELN"], h["EBELP"]), 0) + 1
    keys = [(i["EBELN"], i["EBELP"]) for i in t["EKPO"]]
    r["mistakes"] = {"items": len(keys), "joined_rows": sum(max(1, sched.get(k, 0)) * max(1, hist.get(k, 0)) for k in keys),
                     "ordered": sum(i["MENGE"] for i in t["EKPO"]),
                     "joined_ordered": sum(i["MENGE"] * max(1, sched.get((i["EBELN"], i["EBELP"]), 0)) * max(1, hist.get((i["EBELN"], i["EBELP"]), 0))
                                           for i in t["EKPO"]),
                     "not_receipts": other, "history": len(t["EKBE"])}
    r["tables"] = {k: len(v) for k, v in t.items()}
    return r


def _lt_usual(s: dict) -> str:
    d = s["usually_late"]
    return "on the day" if d == 0 else (f"{_d(d)} days late" if d > 0 else f"{_d(-d)} days early")


def _lt_rows() -> str:
    r = lead_times()
    place = {s["supplier"]: n for n, s in enumerate(r["simple"], 1)}
    return "\n".join(f"| {n} | {_short(s['supplier'])} | {s['lines']} | {s['on_time']} | {s['overdue']} | {_pct(s['share_on_time'])} | "
                     f"{_d(s['days'])} | {_d(s['days_from'])} to {_d(s['days_to'])} | {_d(s['days_longest'])} | {_lt_usual(s)} | "
                     f"{_pct(s['simple_share_on_time'])} | {place[s['supplier']]} |" for n, s in enumerate(r["rule"], 1))


def _lt_words() -> dict[str, str]:
    from . import lead_times as L
    from . import lead_times_core as C
    from . import lead_times_demo as D
    r = lead_times()
    n, a, mk = r["notes"], r["all"], r["mistakes"]
    by = {_short(s["supplier"]): s for s in r["suppliers"]}
    place = lambda rows, c: 1 + [_short(q["supplier"]) for q in rows].index(c)                     # noqa: E731
    parts, never, steady, wide, few = by["300003"], by["300004"], by["300002"], by["300005"], by["300006"]
    items = sorted(r["items"], key=lambda i: (i["share_on_time"], i["supplier"], i["material"]))
    item_rows = "\n".join(f"| {_short(i['supplier'])} | {i['material']} | {i['lines']} | {i['on_time']} | {i['overdue']} | {_pct(i['share_on_time'])} | "
                          f"{_d(i['days'])} | {_d(i['days_from'])} to {_d(i['days_to'])} |" for i in items[:6])
    open_rows = "\n".join(f"| {_short(o['supplier'])} | {o['order']} | {o['material']} | {o['promised'].isoformat()} | {o['overdue_days']} | "
                          f"{_d(o['quantity'])} | {_d(o['received'])} |" for o in r["overdue"][:5])
    t = r["two_dates"]
    said = C.said(r)
    return {
        "CONCEPT_LT_SWITCH": L.SWITCH, "CONCEPT_LT_ANALYSIS": L.ANALYSIS, "CONCEPT_LT_KEY": L.KEY, "CONCEPT_LT_COMPANY": D.COMPANY,
        "CONCEPT_LT_AS_OF": _day(r["today"]),
        "CONCEPT_LT_ORDERS": str(r["tables"]["EKKO"]), "CONCEPT_LT_SCHEDULE": str(r["tables"]["EKET"]), "CONCEPT_LT_HISTORY": str(r["tables"]["EKBE"]),
        "CONCEPT_LT_SUPPLIERS": str(len(r["suppliers"])),
        "CONCEPT_LT_MIN_LINES": str(C.MIN_LINES), "CONCEPT_LT_HISTORY_MONTHS": str(C.HISTORY_MONTHS), "CONCEPT_LT_MEASURE_MONTHS": str(C.MEASURE_MONTHS),
        "CONCEPT_LT_RULE": C.RULE, "CONCEPT_LT_SIMPLE": C.SIMPLE, "CONCEPT_LT_MONDAY": L.MONDAY,
        "CONCEPT_LT_LIST": _lt_rows(), "CONCEPT_LT_ITEMS": item_rows, "CONCEPT_LT_ITEM_PAIRS": str(len(r["items"])),
        "CONCEPT_LT_ITEMS_FEW": str(r["items_too_few"]), "CONCEPT_LT_OPEN": open_rows,
        "CONCEPT_LT_SAID": "\n".join("> " + s + "\n>" for s in said[:-1]).rstrip(">\n"),
        "CONCEPT_LT_SAME": C.same_list_words(r), "CONCEPT_LT_FLATTER": C.flatter_words(r),
        "CONCEPT_LT_OVERDUE": str(a["overdue"]), "CONCEPT_LT_PARTLY": str(a["partly_received"]),
        "CONCEPT_LT_PARTS": "300003", "CONCEPT_LT_PARTS_SIMPLE": _pct(parts["simple_share_on_time"]), "CONCEPT_LT_PARTS_SHARE": _pct(parts["share_on_time"]),
        "CONCEPT_LT_PARTS_DAYS": _d(parts["days"]), "CONCEPT_LT_PARTS_SIMPLE_DAYS": _d(parts["simple_days"]),
        "CONCEPT_LT_PARTS_LATE": _d(parts["usually_late"]), "CONCEPT_LT_PARTS_PLACE": str(place(r["rule"], "300003")),
        "CONCEPT_LT_PARTS_SIMPLE_PLACE": str(place(r["simple"], "300003")),
        "CONCEPT_LT_NEVER": "300004", "CONCEPT_LT_NEVER_OVERDUE": str(never["overdue"]), "CONCEPT_LT_NEVER_SIMPLE": _pct(never["simple_share_on_time"]),
        "CONCEPT_LT_NEVER_SHARE": _pct(never["share_on_time"]), "CONCEPT_LT_NEVER_OLDEST": str(never["oldest_overdue_days"]),
        "CONCEPT_LT_NEVER_RECEIVED": str(never["received"]), "CONCEPT_LT_NEVER_LINES": str(never["lines"]),
        "CONCEPT_LT_STEADY": "300002", "CONCEPT_LT_STEADY_LATE": _d(steady["usually_late"]), "CONCEPT_LT_STEADY_FROM": _d(steady["days_from"]),
        "CONCEPT_LT_STEADY_TO": _d(steady["days_to"]),
        "CONCEPT_LT_WIDE": "300005", "CONCEPT_LT_WIDE_FROM": _d(wide["days_from"]), "CONCEPT_LT_WIDE_TO": _d(wide["days_to"]),
        "CONCEPT_LT_WIDE_DAYS": _d(wide["days"]), "CONCEPT_LT_WIDE_LONGEST": _d(wide["days_longest"]),
        "CONCEPT_LT_FEW": "300006", "CONCEPT_LT_FEW_LINES": str(few["lines"]),
        "CONCEPT_LT_MOVED": "300008", "CONCEPT_LT_CHANGED": str(n["changed_dates"]),
        "CONCEPT_LT_TWO_LINES": str(t["lines"]), "CONCEPT_LT_TWO_DELIVERY": str(t["on_time_by_delivery"]),
        "CONCEPT_LT_TWO_STATISTICAL": str(t["on_time_by_statistical"]),
        "CONCEPT_LT_JOIN_ITEMS": _n(mk["items"]), "CONCEPT_LT_JOIN_ROWS": _n(mk["joined_rows"]), "CONCEPT_LT_JOIN_TRUE": _n(mk["ordered"]),
        "CONCEPT_LT_JOIN_SUM": _n(mk["joined_ordered"]), "CONCEPT_LT_NOT_RECEIPTS": str(mk["not_receipts"]),
        "CONCEPT_LT_SEVERAL": str(n["items_with_several_receipts"]), "CONCEPT_LT_CANCELLED": str(n["cancelled_receipts"]),
        "CONCEPT_LT_SERVICES": str(n["no_receipt_expected"]), "CONCEPT_LT_DELETED": str(n["deleted"]),
        "CONCEPT_LT_SHORT": str(n["closed_short"]), "CONCEPT_LT_CLOSED_EMPTY": str(n["closed_without_receipt"]),
        "CONCEPT_LT_M_SHARE": _pct(r["measure"]["share_on_time"]), "CONCEPT_LT_M_LINES": str(r["measure"]["lines"]),
        "CONCEPT_LT_M_OVERDUE": str(r["measure"]["overdue_now"]),
        "CONCEPT_LT_MAX_LINES": _n(2_000_000), "CONCEPT_LT_TABLES": ", ".join(f"`{t}`" for t in L.OUTPUT[:-1]) + f" and `{L.OUTPUT[-1]}`",
    }


def _lt_svg(narrow: bool) -> str:
    r = lead_times()
    rows = [{"label": f"{n}. {_short(s['supplier'])}", "outer": s["simple_share_on_time"], "inner": s["share_on_time"],
             "text": f"{_pct(s['share_on_time'])} / {_pct(s['simple_share_on_time'])}",
             "flag": s["simple_share_on_time"] - s["share_on_time"] >= 0.1} for n, s in enumerate(r["rule"], 1)]
    flagged = [x["label"].split(". ")[1] for x in rows if x["flag"]]
    first, last = r["rule"][0], r["rule"][-1]
    said = (f"{len(rows)} suppliers, the fewest schedule lines on time first. Each has two bars: the share of lines on time by the rule, and "
            f"the share by the simple count, which is never lower. Supplier {_short(first['supplier'])} is first with {_pct(first['share_on_time'])} "
            f"by the rule and {_pct(first['simple_share_on_time'])} by the simple count; supplier {_short(last['supplier'])} is last with "
            f"{_pct(last['share_on_time'])} and {_pct(last['simple_share_on_time'])}. The two counts differ by ten points or more for "
            f"supplier{'s' if len(flagged) != 1 else ''} {' and '.join(flagged)}.")
    return _bars(rows, narrow, (("v2-a", "on time, by the rule"), ("v2-b", "on time, by the simple count")),
                 "rule / simple" if narrow else "share on time: by the rule / by the simple count", said, "v2-lead-times")


# ------------------------------------------------------------------ What lies still in the warehouse? ----------------
@lru_cache(maxsize=1)
def still_stock() -> dict:
    """The sample read exactly as the notebook reads it: each table once, matched in Python."""
    from . import still_stock_core as C
    from . import still_stock_demo as D
    t = D.sap_tables()
    moves, read_notes = C.sap_movements(t["MSEG"], headers=t["MKPF"])
    stock = C.sap_stock(t["MARD"])
    rows, notes = C.build(moves, stock, C.sap_prices(t["MBEW"]), D.AS_OF, expected=D.EXPECTED_STILL)
    notes.update(read_notes)
    r = C.report(rows, notes, D.AS_OF)
    # the mistakes the page shows with numbers, each on one item or one plant of the sample
    boxed = next(m["MATNR"] for m in t["MSEG"] if m["ERFME"] != m["MEINS"])
    mine = [m for m in t["MSEG"] if m["MATNR"] == boxed]
    plant = r["plants"][0]["plant"]
    flat = {(p["MATNR"], p["BWKEY"]): p["STPRS"] or p["VERPR"] for p in t["MBEW"] if not p["BWTAR"]}
    r["mistakes"] = {"item": boxed, "lines": len(mine), "stock": sum(q for (m, _), q in stock.items() if m == boxed),
                     "joined_stock": sum(q for (m, _), q in stock.items() if m == boxed) * len(mine),
                     "unsigned": sum(m["MENGE"] for m in mine), "signed": sum(m["MENGE"] if m["SHKZG"] == "S" else -m["MENGE"] for m in mine),
                     "entered": sum(m["ERFMG"] for m in mine if m["SHKZG"] == "H"), "base": sum(m["MENGE"] for m in mine if m["SHKZG"] == "H"),
                     "plant": plant, "value": r["plants"][0]["value"],
                     "value_without_unit": sum(x["stock"] * flat.get((x["material"], x["plant"]), 0.0) for x in rows if x["plant"] == plant),
                     "per_unit": sum(1 for p in t["MBEW"] if p["PEINH"] != 1.0)}
    r["tables"] = {k: len(v) for k, v in t.items()}
    return r


def _st_row(x: dict) -> str:
    days = str(x["days_since_use"]) if x["days_since_use"] is not None else f"at least {x['at_least_days']}"
    return (f"| {x['plant']} | {x['material']} | {_d(x['stock'])} | {'unknown' if x['value'] is None else _n(x['value'])} | {days} | "
            f"{x['last_use'] or 'none in the history'} | {x['last_movement'] or 'none'} | "
            f"{C_KIND.get(x['last_movement_kind'], '')} | {'yes' if x['simple_still'] else 'no'} |")


C_KIND = {"transfer": "transfer", "receipt": "receipt", "reversal": "cancellation", "scrap": "scrapping", "use": "use"}


def _st_words() -> dict[str, str]:
    from . import still_stock as L
    from . import still_stock_core as C
    from . import still_stock_demo as D
    r = still_stock()
    n, mk = r["notes"], r["mistakes"]
    p1, p2 = r["plants"][0], r["plants"][1]
    by = r["hidden_by"]
    plant_rows = "\n".join(f"| {p['plant']} | {p['items']} | {_n(p['value'])} | {p['still_items']} | {_n(p['still_value'])} | {_pct(p['still_share'])} | "
                           f"{p['simple_items']} | {_n(p['simple_value'])} | {p['hidden_items']} | {_n(p['hidden_value'])} |" for p in r["plants"])
    first = [x for x in r["still"] if x["plant"] == p1["plant"]]
    said = C.said(r)
    return {
        "CONCEPT_ST_SWITCH": L.SWITCH, "CONCEPT_ST_MODULES": L.MODULES, "CONCEPT_ST_ANALYSIS": L.ANALYSIS, "CONCEPT_ST_KEY": L.KEY,
        "CONCEPT_ST_COMPANY": D.COMPANY, "CONCEPT_ST_AS_OF": _day(r["today"]), "CONCEPT_ST_FROM": _day(n["history_from"]),
        "CONCEPT_ST_HISTORY_DAYS": str(n["history_days"]), "CONCEPT_ST_MOVES": str(r["tables"]["MSEG"]), "CONCEPT_ST_ITEMS": str(len(r["rows"])),
        "CONCEPT_ST_STILL_DAYS": str(C.STILL_DAYS), "CONCEPT_ST_NEW_DAYS": str(C.NEW_DAYS),
        "CONCEPT_ST_RULE": C.RULE, "CONCEPT_ST_SIMPLE": C.SIMPLE, "CONCEPT_ST_MONDAY": L.MONDAY,
        "CONCEPT_ST_PLANTS": plant_rows, "CONCEPT_ST_LIST": "\n".join(_st_row(x) for x in first),
        "CONCEPT_ST_PLANT": p1["plant"], "CONCEPT_ST_PLANT_STILL": str(p1["still_items"]),
        "CONCEPT_ST_SAID": "\n".join("> " + s + "\n>" for s in said[:-1]).rstrip(">\n"),
        "CONCEPT_ST_SAME": C.same_list_words(r),
        "CONCEPT_ST_RULE_ITEMS": str(len(r["still"])), "CONCEPT_ST_HIDDEN": str(len(r["hidden"])),
        "CONCEPT_ST_BY_TRANSFER": str(by.get("transfer", 0)), "CONCEPT_ST_BY_RECEIPT": str(by.get("receipt", 0)),
        "CONCEPT_ST_BY_REVERSAL": str(by.get("reversal", 0)), "CONCEPT_ST_BY_SCRAP": str(by.get("scrap", 0)),
        "CONCEPT_ST_P1_HIDDEN_VALUE": _n(p1["hidden_value"]), "CONCEPT_ST_P1_STILL_VALUE": _n(p1["still_value"]),
        "CONCEPT_ST_P1_SHARE": _pct(p1["still_share"]),
        "CONCEPT_ST_P2": p2["plant"], "CONCEPT_ST_P2_STILL": str(p2["still_items"]), "CONCEPT_ST_P2_STILL_VALUE": _n(p2["still_value"]),
        "CONCEPT_ST_P2_SHARE": _pct(p2["still_share"]),
        "CONCEPT_ST_NEW": str(len(r["new"])), "CONCEPT_ST_EXPECTED": str(len(r["expected"])), "CONCEPT_ST_MOVED_IN": str(n["moved_in"]),
        "CONCEPT_ST_CANCELLED": str(n["cancelled_uses"]), "CONCEPT_ST_UNEXPLAINED": str(n["stock_not_explained"]),
        "CONCEPT_ST_NO_PRICE": str(n["no_price"]),
        "CONCEPT_ST_M_ITEM": mk["item"], "CONCEPT_ST_M_LINES": str(mk["lines"]), "CONCEPT_ST_M_STOCK": _n(mk["stock"]),
        "CONCEPT_ST_M_JOINED": _n(mk["joined_stock"]), "CONCEPT_ST_M_UNSIGNED": _n(mk["unsigned"]), "CONCEPT_ST_M_SIGNED": _n(mk["signed"]),
        "CONCEPT_ST_M_ENTERED": _n(mk["entered"]), "CONCEPT_ST_M_BASE": _n(mk["base"]), "CONCEPT_ST_M_VALUE": _n(mk["value"]),
        "CONCEPT_ST_M_VALUE_FLAT": _n(mk["value_without_unit"]), "CONCEPT_ST_M_PER_UNIT": str(mk["per_unit"]),
        "CONCEPT_ST_MAX_LINES": _n(2_000_000), "CONCEPT_ST_TABLES": " and ".join(f"`{t}`" for t in L.OUTPUT),
    }


def _st_svg(narrow: bool) -> str:
    r = still_stock()
    plant = r["plants"][0]["plant"]
    mine = [x for x in r["still"] if x["plant"] == plant and x["value"] is not None]
    top = max(x["value"] for x in mine)
    rows = [{"label": x["material"], "outer": x["value"] / top, "inner": x["value"] / top if x["simple_still"] else 0,
             "text": _n(x["value"]) if narrow else f"{_n(x['value'])}, {x['days_since_use']} days", "flag": not x["simple_still"]} for x in mine]
    only = [x["label"] for x in rows if x["flag"]]
    said = (f"The {len(rows)} items of plant {plant} that lie still by the rule and have a value, the highest value first, from "
            f"{rows[0]['label']} at {_n(mine[0]['value'])} to {rows[-1]['label']} at {_n(mine[-1]['value'])}. {len(rows) - len(only)} are on the "
            f"simple list too. {len(only)} are named by the rule only, because something else moved them since their last use: "
            f"{', '.join(only)}.")
    return _bars(rows, narrow, (("v2-a", "on both lists"), ("v2-b", "only the rule names it")),
                 "value" if narrow else "value, days since the last use", said, "v2-still-stock")


# ------------------------------------------------------------------ Did we pay an invoice twice? ---------------------
@lru_cache(maxsize=1)
def invoice_pairs() -> dict:
    """The sample read exactly as the notebook reads it: the open and the cleared items, once each."""
    from . import invoice_pairs_core as C
    from . import invoice_pairs_demo as D
    t = D.sap_tables()
    docs, read_notes = C.sap_items(t["BSIK"], t["BSAK"], taken_back_types=D.TAKEN_BACK_TYPES)
    r = C.report(docs, D.AS_OF)
    r["notes"].update({k: v for k, v in read_notes.items() if k != "sides"})
    lines = [x for x in t["BSIK"] + t["BSAK"] if x["SHKZG"] == "H" and not x["UMSKZ"]]
    by = {}
    for x in lines:                                                      # the mistake: comparing lines, not invoices
        by.setdefault((x["BUKRS"], x["BELNR"], x["GJAHR"], x["WRBTR"]), []).append(x)
    r["mistakes"] = {"lines": len(lines), "line_pairs": sum(len(g) * (len(g) - 1) // 2 for g in by.values()),
                     "payments": r["notes"].get("other_lines", 0), "suppliers": len({x["LIFNR"] for x in lines})}
    r["tables"] = {k: len(v) for k, v in t.items()}
    return r


def _ip_counts() -> list[tuple[str, int, bool, bool]]:
    """(what, pairs, a pair to look at, on the simple list) for the figure and the page."""
    from . import invoice_pairs_core as C
    r = invoice_pairs()
    return ([("a recurring invoice", r["notes"].get("pairs_in_recurring", 0), False, True),
             ("one was taken back", len(r["credited"]), False, True)]
            + [(reason, n, True, reason == C.SAME) for reason, n in r["by_reason"].items()])


def _ip_words() -> dict[str, str]:
    from . import invoice_pairs as L
    from . import invoice_pairs_core as C
    from . import invoice_pairs_demo as D
    r = invoice_pairs()
    n, mk = r["notes"], r["mistakes"]

    def row(k, p):
        a, b = p["first"], p["second"]
        return (f"| {k} | {p['reason']} | {p['status']} | {_n(p['amount'])} | {a['supplier']} | {a['number']} | {a['date']} | "
                f"{b['supplier'] if b['supplier'] != a['supplier'] else 'the same'} | {b['number']} | {p['days_apart']} |")
    said = C.said(r)
    reasons = "\n".join(f"| {what} | {count} | {'yes' if look else 'no, set aside'} | {'yes' if simple else 'no'} |"
                        for what, count, look, simple in _ip_counts())
    return {
        "CONCEPT_IP_SWITCH": L.SWITCH, "CONCEPT_IP_ANALYSIS": L.ANALYSIS, "CONCEPT_IP_KEY": L.KEY, "CONCEPT_IP_COMPANY": D.COMPANY,
        "CONCEPT_IP_AS_OF": _day(r["today"]), "CONCEPT_IP_INVOICES": str(n["invoices"]), "CONCEPT_IP_SUPPLIERS": str(mk["suppliers"]),
        "CONCEPT_IP_RULE": C.RULE, "CONCEPT_IP_SIMPLE": C.SIMPLE, "CONCEPT_IP_MONDAY": L.MONDAY,
        "CONCEPT_IP_LIST": "\n".join(row(k, p) for k, p in enumerate(r["pairs"], 1)), "CONCEPT_IP_REASONS": reasons,
        "CONCEPT_IP_SAID": "\n".join("> " + s + "\n>" for s in said[:-1]).rstrip(">\n"), "CONCEPT_IP_SAME": C.same_list_words(r),
        "CONCEPT_IP_PAIRS": str(len(r["pairs"])), "CONCEPT_IP_BOTH": str(len(r["first"])), "CONCEPT_IP_SIMPLE_PAIRS": str(r["simple_pairs"]),
        "CONCEPT_IP_RECURRING": str(len(r["recurring"])), "CONCEPT_IP_RECURRING_PAIRS": str(n["pairs_in_recurring"]),
        "CONCEPT_IP_CREDITED": str(len(r["credited"])), "CONCEPT_IP_INSTALMENTS": str(n["instalments"]),
        "CONCEPT_IP_LINE_PAIRS": str(mk["line_pairs"]), "CONCEPT_IP_PAYMENTS": str(mk["payments"]), "CONCEPT_IP_SPECIAL": str(n["special_lines"]),
        "CONCEPT_IP_WRITTEN": str(r["by_reason"][C.WRITTEN]), "CONCEPT_IP_OTHER_NUMBER": str(r["by_reason"][C.OTHER_NUMBER]),
        "CONCEPT_IP_SAME_DAY": str(r["by_reason"][C.SAME_DAY]), "CONCEPT_IP_RECURRING_MIN": str(C.RECURRING),
        "CONCEPT_IP_MAX_LINES": _n(2_000_000), "CONCEPT_IP_TABLES": " and ".join(f"`{t}`" for t in L.OUTPUT),
    }


def _ip_svg(narrow: bool) -> str:
    counts = [c for c in _ip_counts() if c[1]]
    top = max(c[1] for c in counts)
    short = {"the same reference, in another company code": "another company code", "the reference differs only in how it is written": "written differently",
             "the same amount and invoice date, another reference": "same amount and date",
             "the same reference, amount and invoice date under another supplier number": "another supplier number"}
    rows = [{"label": short.get(what, what), "outer": n / top,
             "inner": n / top if look else 0, "text": f"{n}" if narrow else f"{n} pair{'' if n == 1 else 's'}", "flag": not simple} for what, n, look, simple in counts]
    look = sum(n for _, n, ok, _ in counts if ok)
    said = ("Pairs of invoices by what they are. " + " ".join(
        f"{what}: {n} pairs, {'to look at' if ok else 'set aside by the rule'}, {'on' if simple else 'not on'} the simple list."
        for what, n, ok, simple in counts) + f" In all {look} pairs to look at.")
    return _bars(rows, narrow, (("v2-a", "a pair to look at"), ("v2-b", "on the simple list, set aside by the rule")),
                 "pairs" if narrow else "pairs (marked: not on the simple list)", said, "v2-invoice-pairs")


# ------------------------------------------------------------------ all three --------------------------------------
def _words() -> dict[str, str]:
    return {**_lt_words(), **_st_words(), **_ip_words()}


def placeholders() -> dict:
    """{mark: a function that gives its text}, as concepts.fill() wants them."""
    return {k: (lambda k=k: _words()[k]) for k in KEYS}


def figures() -> dict:
    return {"lt-on-time": _figure("lead-times-on-time", _lt_svg,
                                  "Suppliers of the example, the fewest schedule lines on time first. The filled bar is the share on time by "
                                  "the rule; the outline is the share the simple count gives. Where the outline is much longer, the simple "
                                  "count flatters the supplier."),
            "st-still": _figure("still-stock-items", _st_svg,
                                "Plant 1000 of the example: the items that lie still by the rule, by value. A filled bar is on the simple "
                                "list too. An outline is an item only the rule names: it was moved, bought again, scrapped in part or had "
                                "an issue cancelled, and nobody used it."),
            "ip-pairs": _figure("invoice-pairs-reasons", _ip_svg,
                                "Pairs of invoices on the example, by what they are. A filled bar is pairs to look at. An outline is pairs "
                                "the simple list holds and the rule sets aside. A marked number is pairs the simple list does not hold.")}


KEYS = tuple(_words())

if __name__ == "__main__":
    from . import invoice_pairs_core, lead_times_core, still_stock_core
    for s in lead_times_core.said(lead_times()) + still_stock_core.said(still_stock()) + invoice_pairs_core.said(invoice_pairs()):
        print("-", s)
    for k, v in _words().items():
        print(f"{k}: {v}")
