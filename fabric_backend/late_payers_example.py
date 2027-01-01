"""DSO1 (1 January 2027): the docs page "Who pays late, and who do we call first?".

Every number on the page, and its figure, is one run of the notebook's own code (late_payers_core.py, plain Python) on
the invented ledger of late_payers_demo.py, made when the page is rendered:

    python -m fabric_backend.late_payers_example        prints the run: what the notebook says, and the page's numbers

`run()` is that run. `placeholders()` fills the page's {{CONCEPT_DSO_...}} marks in DOCS.md and `figures()` draws the
figure (inline SVG in the site's colour tokens, `.lp-*` in site.css; a wide and a narrow drawing). Nothing on the page
is typed by hand that the run gives: the thresholds come from late_payers_core, the sentences from the functions that
print them in the notebook.
"""
from __future__ import annotations

import datetime
import hashlib
from functools import lru_cache
from html import escape as E

from . import late_payers as L
from . import late_payers_core as C
from . import late_payers_demo as D

MAIN = "SEK"      # the currency the page's table and figure show; the other one is shown as a second, short list


@lru_cache(maxsize=1)
def run() -> dict:
    """The sample read as the general shape, exactly as the notebook reads it (the customer's name only as a hash)."""
    t = D.tables()
    lines = C.table_lines(t["invoices"], t["payments"], t["customers"])
    pairs = [(c["customer"], hashlib.sha256(c["name"].strip().lower().encode()).hexdigest()) for c in t["customers"]]
    r = C.report(lines, D.AS_OF, pairs)
    # the mistakes the page shows with numbers: a join that repeats the invoice, and taking loose money off what is owed
    inv = [i for i in t["invoices"] if i["currency"] == MAIN and i["amount"] > 0 and not i["cancelled"]]
    pays = {}
    for p in t["payments"]:
        pays[p["invoice"]] = pays.get(p["invoice"], 0) + 1
    joined = sum(max(1, pays.get(i["invoice"], 0)) for i in inv)
    loose = {}
    for key in ("on_account", "open_credit"):
        for (customer, cur), v in r["notes"][key].items():
            if cur == MAIN:
                loose[customer] = loose.get(customer, 0.0) + v
    r["mistakes"] = {"invoices": len(inv), "joined_rows": joined, "invoiced": round(sum(i["amount"] for i in inv), 2),
                     "joined_sum": round(sum(i["amount"] * max(1, pays.get(i["invoice"], 0)) for i in inv), 2), "loose": loose}
    return r


def sap_run() -> dict:
    """The same story read as SAP's ledger (BSID, BSAD, KNB1, BKPF; KNA1's name only as a hash)."""
    s = D.sap_tables()
    agreed = {k["KUNNR"]: k["ZTERM"] for k in s["KNB1"]}
    reversed_with = {b["BELNR"]: b["STBLG"] for b in s["BKPF"]}
    rows = [{**x, "agreed_key": agreed.get(x["KUNNR"]), "reversed_with": reversed_with.get(x["BELNR"], "")} for x in s["BSID"] + s["BSAD"]]
    pairs = [(k["KUNNR"], hashlib.sha256(k["NAME1"].strip().lower().encode()).hexdigest()) for k in s["KNA1"]]
    return C.report(C.sap_lines(rows, credit_memo_types=(D.CREDIT_MEMO_TYPE,)), D.AS_OF, pairs)


# ------------------------------------------------------------------ the page's words ---------------------------------

def _n(x) -> str:
    return f"{round(x):,}".replace(",", "\u00a0")          # a space that does not break the number over two lines


def _d(x) -> str:
    """Days, one decimal only when it has one (25, 9.5, -1.5)."""
    return "" if x is None else f"{x:g}"


def _day(d: datetime.date) -> str:
    return f"{d.day} {d.strftime('%B')} {d.year}"


def _usual(r: dict) -> str:
    if r["usual_days_late"] is None:
        return f"too few to say ({r['invoices']})"
    d = r["usual_days_late"]
    return f"{_d(d)} days late" if d > 0 else ("on the due date" if d == 0 else f"{_d(-d)} days early")


def _list_rows(cur: str) -> str:
    x = run()["lists"][cur]
    place = {r["customer"]: n for n, r in enumerate(x["simple"], 1)}
    return "\n".join(f"| {n} | {r['customer']} | {_n(r['overdue'])} | {_n(r['later_than_usual'])} | {r['oldest_days']} | {_usual(r)} | "
                     f"{r['trend']} | {r['invoices']} | {place[r['customer']]} |" for n, r in enumerate(x["rule"], 1))


def placeholders() -> dict:
    """{mark: a function that gives its text}, as concepts.fill() wants them."""
    return {k: (lambda v=v: v) for k, v in _words().items()}


def _words() -> dict[str, str]:
    r = run()
    n, x, lb, g, t, m, mk = r["notes"], r["lists"][MAIN], r["look_back"], r["guess"], r["terms"], r["measure"], r["mistakes"]
    other = next(c for c in r["lists"] if c != MAIN)
    said = C.said(r)
    moved = next(c for c in x["simple"] if c["customer"] in x["only_simple"])           # the customer the rule moves down
    place = lambda rows, c: 1 + [q["customer"] for q in rows].index(c)                  # noqa: E731
    first = x["rule"][0]
    longer = t["by_customer"][0]
    loose_c, loose_v = max(mk["loose"].items(), key=lambda kv: kv[1])
    owes = next(c for c in x["rule"] if c["customer"] == loose_c)
    few = next(c for c in x["rule"] if c["usual_days_late"] is None)
    twice = r["same_customer"][0]
    ages = "\n".join(f"| {name} | {_n(r['ages'][MAIN][name])} | {_n(r['ages'][other][name])} |" for _, name in C.AGES)
    return {
        "CONCEPT_DSO_SWITCH": L.SWITCH, "CONCEPT_DSO_AS_OF": _day(r["today"]),
        "CONCEPT_DSO_INVOICES": str(len(r["invoices"])), "CONCEPT_DSO_CUSTOMERS": str(len(D.CUSTOMERS)), "CONCEPT_DSO_PAID": str(r["paid"]),
        "CONCEPT_DSO_OPEN": str(sum(1 for i in r["invoices"] if i["open"] > C.CENT)),
        "CONCEPT_DSO_MIN_INVOICES": str(C.MIN_INVOICES), "CONCEPT_DSO_HISTORY_MONTHS": str(C.HISTORY_MONTHS),
        "CONCEPT_DSO_RECENT_MONTHS": str(C.RECENT_MONTHS), "CONCEPT_DSO_WORSE_DAYS": str(C.WORSE_DAYS),
        "CONCEPT_DSO_WAIT_DAYS": str(C.WAIT_DAYS), "CONCEPT_DSO_TEST_MONTHS": str(C.TEST_MONTHS),
        "CONCEPT_DSO_MEASURE_MONTHS": str(C.MEASURE_MONTHS), "CONCEPT_DSO_VERY_LATE": str(C.VERY_LATE),
        "CONCEPT_DSO_LOOK_BACK_DAYS": ", ".join(str(b) for b in sorted(C.LOOK_BACK_DAYS)[:-1]) + f" and {max(C.LOOK_BACK_DAYS)}",
        "CONCEPT_DSO_RULE": C.RULE, "CONCEPT_DSO_MAIN": MAIN, "CONCEPT_DSO_OTHER": other,
        "CONCEPT_DSO_LIST": _list_rows(MAIN), "CONCEPT_DSO_LIST_OTHER": _list_rows(other), "CONCEPT_DSO_BLOCKED": _n(x["blocked"]),
        "CONCEPT_DSO_FIRST": first["customer"], "CONCEPT_DSO_FIRST_OVERDUE": _n(first["overdue"]),
        "CONCEPT_DSO_FIRST_LATER": _n(first["later_than_usual"]), "CONCEPT_DSO_FIRST_USUAL": _d(first["usual_days_late"]),
        "CONCEPT_DSO_MOVED": moved["customer"], "CONCEPT_DSO_MOVED_OVERDUE": _n(moved["overdue"]), "CONCEPT_DSO_MOVED_DAYS": str(moved["oldest_days"]),
        "CONCEPT_DSO_MOVED_USUAL": _d(moved["usual_days_late"]), "CONCEPT_DSO_MOVED_SIMPLE": str(place(x["simple"], moved["customer"])),
        "CONCEPT_DSO_MOVED_RULE": str(place(x["rule"], moved["customer"])),
        "CONCEPT_DSO_SAME": C.same_list_words(MAIN, r["lists"]), "CONCEPT_DSO_SAME_OTHER": C.same_list_words(other, r["lists"]),
        "CONCEPT_DSO_LOOK": C.look_back_words(MAIN, lb), "CONCEPT_DSO_LOOK_OTHER": C.look_back_words(other, lb),
        "CONCEPT_DSO_GUESS": C.guess_words(g),
        "CONCEPT_DSO_SAID": "\n".join("> " + s + "\n>" for s in said[:-1 - 2 * len(r["lists"]) - 3]).rstrip(">\n"),
        "CONCEPT_DSO_TERMS_LONGER": str(t["longer_terms"]), "CONCEPT_DSO_TERMS_COMPARED": str(t["compared"]), "CONCEPT_DSO_TERMS_CUSTOMER": longer["customer"],
        "CONCEPT_DSO_TERMS_EXTRA": _d(longer["extra_days"]), "CONCEPT_DSO_TERMS_CUSTOMER_LONGER": str(longer["longer_terms"]),
        "CONCEPT_DSO_TERMS_CUSTOMER_INVOICES": str(longer["invoices"]), "CONCEPT_DSO_TERMS_CUSTOMER_PROMISED": str(longer["promised_longer"]),
        "CONCEPT_DSO_TERMS_CUSTOMER_LATE": str(longer["late"]),
        "CONCEPT_DSO_M_DAYS": _d(m[MAIN]["days_late_weighted"]), "CONCEPT_DSO_M_SHARE": f"{m[MAIN]['share_very_late']:.1%}",
        "CONCEPT_DSO_AGES": ages,
        "CONCEPT_DSO_JOIN_INVOICES": _n(mk["invoices"]), "CONCEPT_DSO_JOIN_ROWS": _n(mk["joined_rows"]),
        "CONCEPT_DSO_JOIN_SUM": _n(mk["joined_sum"]), "CONCEPT_DSO_JOIN_TRUE": _n(mk["invoiced"]),
        "CONCEPT_DSO_LOOSE_CUSTOMER": loose_c, "CONCEPT_DSO_LOOSE": _n(loose_v), "CONCEPT_DSO_LOOSE_OWES": _n(owes["overdue"]),
        "CONCEPT_DSO_PARTS": str(n["paid_in_parts"]), "CONCEPT_DSO_NO_TERMS": str(sum(v[0] for v in n["no_terms"].values())),
        "CONCEPT_DSO_FEW": few["customer"], "CONCEPT_DSO_FEW_INVOICES": str(few["invoices"]), "CONCEPT_DSO_FEW_OVERDUE": _n(few["overdue"]),
        "CONCEPT_DSO_TWICE": " and ".join(twice["customers"]),
        "CONCEPT_DSO_TWICE_EACH": " and ".join(_n(v) for v in twice["overdue"][MAIN].values()),
        "CONCEPT_DSO_TWICE_SUM": _n(sum(twice["overdue"][MAIN].values())),
        "CONCEPT_DSO_MAX_LINES": _n(L.MAX_LINES), "CONCEPT_DSO_TABLES": " and ".join(f"`{t}`" for t in L.OUTPUT),
    }


# ------------------------------------------------------------------ the figure ---------------------------------------

def _call_list_svg(narrow: bool) -> str:
    x = run()["lists"][MAIN]
    rows = x["rule"]
    place = {r["customer"]: n for n, r in enumerate(x["simple"], 1)}
    W, fs = (360, 12) if narrow else (760, 14)
    label, right = (52, 64) if narrow else (74, 170)
    step, bar, top = (30, 16, 56 if narrow else 46)
    full = W - label - right
    biggest = max(r["overdue"] for r in rows)
    parts = []
    keys = (("lp-later", "later than this customer usually pays"), ("lp-usual", "overdue, but as usual for this customer"))
    kx, ky = 0, 12
    for cls, words in keys:
        parts.append(f'<rect class="{cls}" x="{kx}" y="{ky - 10}" width="14" height="12" rx="3"/>'
                     f'<text x="{kx + 20}" y="{ky}" font-size="{fs - 1}">{E(words)}</text>')
        if narrow:
            ky += 16
        else:
            kx += 40 + int(len(words) * fs * 0.56)
    parts.append(f'<text class="lp-head" x="{W}" y="{top - 6}" text-anchor="end" font-size="{fs - 2}">'
                 f'{"place by amount" if narrow else "place on the simple list (most overdue first)"}</text>')
    y = top + 6
    for n, r in enumerate(rows, 1):
        w, later = full * r["overdue"] / biggest, full * r["later_than_usual"] / biggest
        moved = place[r["customer"]] != n
        parts.append(f'<text class="lp-name" x="0" y="{y + bar - 3}" font-size="{fs}">{n}. {E(r["customer"])}</text>'
                     f'<rect class="lp-usual" x="{label}" y="{y}" width="{max(w, 2):.1f}" height="{bar}" rx="4"/>'
                     + (f'<rect class="lp-later" x="{label}" y="{y}" width="{max(later, 2):.1f}" height="{bar}" rx="4"/>' if later else "")
                     + f'<text class="lp-amount" x="{label + max(w, 2) + 6:.1f}" y="{y + bar - 3}" font-size="{fs - 1}">{_n(r["overdue"])}</text>'
                     f'<text class="{"lp-place lp-moved" if moved else "lp-place"}" x="{W}" y="{y + bar - 3}" text-anchor="end" '
                     f'font-size="{fs}">{place[r["customer"]]}</text>')
        y += step
    moved = [r["customer"] for n, r in enumerate(rows, 1) if place[r["customer"]] != n]
    said = (f"The call list in {MAIN}: {len(rows)} customers in the order of the rule, each with a bar for what is overdue; the darker "
            f"part of the bar is later than that customer usually pays. First is customer {rows[0]['customer']} with {_n(rows[0]['overdue'])} "
            f"overdue, of which {_n(rows[0]['later_than_usual'])} is later than usual. Last is customer {rows[-1]['customer']} with "
            f"{_n(rows[-1]['overdue'])} overdue and nothing later than usual; it is number {place[rows[-1]['customer']]} on the simple list. "
            f"{len(moved)} of the {len(rows)} customers have another place on the simple list.")
    return (f'<svg class="cx-svg lp-svg" viewBox="0 0 {W} {y}" width="{W}" role="img" aria-label="{E(said)}">' + "".join(parts) + "</svg>")


def _figure(inner: str) -> str:
    return (f'<figure class="cx-fig" id="late-payers-call-list"><div class="cx-frame"><div class="cx-wide">{_call_list_svg(False)}</div>'
            f'<div class="cx-narrow">{_call_list_svg(True)}</div></div><figcaption class="muted tiny">'
            + E(f"The {MAIN} call list in the order of the rule. Each bar is what the customer has overdue, drawn to scale; the number "
                "at the right is the customer's place when the list is sorted by the amount alone.")
            + f"</figcaption></figure>\n{inner}")


def figures() -> dict:
    return {"dso-call-list": _figure}


if __name__ == "__main__":
    r = run()
    for s in C.said(r):
        print("-", s)
    for k, v in _words().items():
        print(f"{k}: {v}")
