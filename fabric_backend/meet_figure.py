"""MEET1 (29 December 2026): the figure on the docs page about "Can't determine relationships between the fields".

Two tables that only meet in a shared parent, row by row: three contact rows and three invoice rows, each with a line to
its customer, and under them the two sums, drawn to scale. One inline SVG in the site's colour tokens (site.css, `.mp-*`),
so light and dark mode follow; drawn twice, for a wide page and for a phone (`cx-wide` / `cx-narrow`, as the Concepts
figures do). The words of the picture are the list inside the figure markers in DOCS.md. Every number is computed here
from the page's rows, and tests/test_meet1_docs_page.py runs the page's SQL on the same rows.
"""
from __future__ import annotations

from html import escape as E

CUSTOMERS = ((1, "Alpha AB"), (2, "Beta AB"))
CONTACTS = ((1, 1, "email"), (2, 1, "phone"), (3, 2, "email"))              # contact_id, customer_id, channel
INVOICES = ((1, 1, 100), (2, 1, 50), (3, 2, 70))                            # invoice_id, customer_id, amount
ONCE = sum(a for _i, _c, a in INVOICES)
JOINED = sum(a for _i, c, a in INVOICES for _k, c2, _ch in CONTACTS if c == c2)
PAIRS = sum(1 for _i, c, _a in INVOICES for _k, c2, _ch in CONTACTS if c == c2)
CAPTION = "Two tables on the many side of the same table. The two bars are drawn to scale."
ALT = (f"Three tables side by side. contact_info has three rows: email and phone for Alpha AB, email for Beta AB. invoices "
       f"has three rows: 100 and 50 for Alpha AB, 70 for Beta AB. Lines join each row to its customer in the middle, and no "
       f"line joins a contact to an invoice. Under the tables, two bars drawn to scale: invoices summed once, {ONCE}; "
       f"invoices summed after both tables are joined through customers, {JOINED}, because the two invoices of Alpha AB are "
       "read once for each of its two contacts.")


def svg(narrow: bool = False) -> str:
    width, bw, rh, fs = (360, 100, 32, 13) if narrow else (760, 190, 36, 15)
    pad, head = 2, 34
    xs = (pad, (width - bw) / 2, width - bw - pad)
    top = 6
    parts: list[str] = []

    def table(x: float, name: str, rows: list[str], y: float, tone: str) -> list[float]:
        """One table: its name, then its rows. Returns the middle of each row."""
        h = head + rh * len(rows) + 6
        parts.append(f'<g class="mp-t mp-{tone}"><rect x="{x:.0f}" y="{y:.0f}" width="{bw}" height="{h}" rx="10"/>'
                     f'<text x="{x + bw / 2:.0f}" y="{y + 23:.0f}" class="mp-n" font-size="{fs}">{E(name)}</text>')
        mids = []
        for i, r in enumerate(rows):
            m = y + head + rh * i + rh / 2
            parts.append(f'<path class="mp-rule" d="M{x:.0f} {m - rh / 2:.0f} h{bw}"/>'
                         f'<text x="{x + bw / 2:.0f}" y="{m + 5:.0f}" font-size="{fs}">{E(r)}</text>')
            mids.append(m)
        parts.append("</g>")
        return mids

    left = table(xs[0], "contact_info", [ch for _k, _c, ch in CONTACTS], top, "side")
    mid = table(xs[1], "customers", [n for _c, n in CUSTOMERS], top + rh / 2, "mid")
    right = table(xs[2], "invoices", [str(a) for _i, _c, a in INVOICES], top, "side")
    at = {c: mid[n] for n, (c, _name) in enumerate(CUSTOMERS)}
    for (_k, c, _ch), y in zip(CONTACTS, left):
        parts.append(f'<path class="mp-l mp-l{c}" d="M{xs[0] + bw:.0f} {y:.0f} L{xs[1]:.0f} {at[c]:.0f}"/>')
    for (_i, c, _a), y in zip(INVOICES, right):
        parts.append(f'<path class="mp-l mp-l{c}" d="M{xs[2]:.0f} {y:.0f} L{xs[1] + bw:.0f} {at[c]:.0f}"/>')
    y = top + head + rh * 3 + 6 + 34
    full = width - 2 * pad - 60
    for words, n, tone in (("invoices summed once", ONCE, "ok"),
                           (f"summed after the join: {PAIRS} pairs of rows", JOINED, "bad")):
        w = full * n / JOINED
        parts.append(f'<g class="mp-{tone}"><text x="{pad}" y="{y:.0f}" class="mp-w" font-size="{fs}">{E(words)}</text>'
                     f'<rect x="{pad}" y="{y + 10:.0f}" width="{w:.1f}" height="28" rx="6"/>'
                     f'<text x="{pad + w + 10:.1f}" y="{y + 31:.0f}" class="mp-v" font-size="{fs + 5}">{n}</text></g>')
        y += 74
    return (f'<svg class="cx-svg mp-svg" viewBox="0 0 {width} {y - 28:.0f}" width="{width}" role="img" aria-label="{E(ALT)}">'
            + "".join(parts) + "</svg>")


def figure_html(inner: str) -> str:
    """The figure on the docs page: the drawing (wide and narrow), its caption, and the list of DOCS.md under it."""
    return ('<figure class="cx-fig" id="meet-in-parent"><div class="cx-frame">'
            f'<div class="cx-wide">{svg()}</div><div class="cx-narrow">{svg(narrow=True)}</div></div>'
            f'<figcaption class="muted tiny">{E(CAPTION)}</figcaption></figure>\n{inner}')


def figures() -> dict:
    return {"meet-in-parent": figure_html}
