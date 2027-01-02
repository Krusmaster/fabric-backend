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


# ------------------------------------------------------------------ all three --------------------------------------
def _words() -> dict[str, str]:
    return {**_lt_words()}


def placeholders() -> dict:
    """{mark: a function that gives its text}, as concepts.fill() wants them."""
    return {k: (lambda k=k: _words()[k]) for k in KEYS}


def figures() -> dict:
    return {"lt-on-time": _figure("lead-times-on-time", _lt_svg,
                                  "Suppliers of the example, the fewest schedule lines on time first. The filled bar is the share on time by "
                                  "the rule; the outline is the share the simple count gives. Where the outline is much longer, the simple "
                                  "count flatters the supplier.")}


KEYS = tuple(_words())

if __name__ == "__main__":
    from . import lead_times_core
    for s in lead_times_core.said(lead_times()):
        print("-", s)
    for k, v in _words().items():
        print(f"{k}: {v}")
