"""OSSIE2 (29 December 2026): the example, the figure and the status sentence of the docs page "Ossie and Krusgraph".

DOCS.md stays the one source of the text; concepts.fill() puts `placeholders()` in it and concepts.figures() takes
`figures()`. The example is one invented shop's four tables with made-up rows and a Fabric semantic view that declares
their links; the answers are ossie_check.check's and ossie.export's, run on those rows, so no number is typed by hand.
tests/test_ossie2_page.py pins them.

STATUS is the only place the site says where the converter stands. When the pull request is merged, that one line changes."""
from __future__ import annotations

import html
from functools import lru_cache

PULL_REQUEST = "https://github.com/apache/ossie-converters/pull/858"
STATUS = (f"We have written a converter between Fabric semantic views and Apache Ossie (incubating). It is submitted as "
          f"[a pull request]({PULL_REQUEST}) to the Ossie converters repository. It has been approved in review and is still open.")

SCHEMA = "dbo"
COLUMNS = {
    "customers": {"customer_id": "int", "country": "varchar(2)"},
    "orders": {"order_id": "int", "customer_id": "int", "paid": "bit", "amount": "decimal(10,2)"},
    "order_lines": {"order_id": "int", "line_no": "int", "product_id": "int", "quantity": "int"},
    "products": {"product_id": "int", "sku": "varchar(20)"},
}
# order 12 names customer 9, who is not there; order 13 names no customer
ROWS = {"customers": [(1, "SE"), (2, "NO"), (3, "SE")],
        "orders": [(10, 1, 1, 5), (11, 2, 0, 6), (12, 9, 1, 7), (13, None, 1, 7)],
        "order_lines": [(10, 1, 100, 1), (10, 2, 101, 2), (11, 1, 100, 1)],
        "products": [(100, "A-1"), (101, "A-2")]}
VIEW = """\
version: 0.2.0.dev0
name: orders
datasets:
- name: orders
  source: dbo.orders
- name: customers
  source: dbo.customers
- name: order_lines
  source: dbo.order_lines
- name: products
  source: dbo.products
relationships:
- name: orders_to_customers
  from: orders
  to: customers
  from_columns: [customer_id]
  to_columns: [customer_id]
- name: lines_to_orders
  from: order_lines
  to: orders
  from_columns: [order_id]
  to_columns: [order_id]
- name: lines_to_products
  from: order_lines
  to: products
  from_columns: [product_id]
  to_columns: [product_id]
- name: orders_to_campaigns
  from: orders
  to: campaigns
  from_columns: [campaign_id]
  to_columns: [campaign_id]
metrics:
- name: total amount
  expression:
    dialects:
    - dialect: DAX
      expression: "SUM('orders'[amount])"
- name: paid orders
  expression:
    dialects:
    - dialect: DAX
      expression: "COUNT('orders'[paid])"
"""
E = html.escape


@lru_cache(maxsize=1)
def run() -> dict:
    """The check's answer for VIEW and the plan as an Ossie file, both on the made-up rows. Deterministic, so cached."""
    import sqlite3
    from . import evidence, ossie, ossie_check
    from .infer import plan
    from .platforms.local import _sqlite_execute
    from .schema import Schema
    p = plan(Schema.from_information_schema([(SCHEMA, t, c, ty, i) for t, cs in COLUMNS.items()
                                             for i, (c, ty) in enumerate(cs.items(), 1)], schema=SCHEMA))
    con = sqlite3.connect(":memory:", check_same_thread=False)
    try:
        con.execute(f"ATTACH DATABASE ':memory:' AS [{SCHEMA}]")
        for t, cs in COLUMNS.items():
            con.execute(f"CREATE TABLE [{SCHEMA}].[{t}] ({', '.join(f'[{c}]' for c in cs)})")
            con.executemany(f"INSERT INTO [{SCHEMA}].[{t}] VALUES ({','.join('?' * len(cs))})", ROWS[t])
        execute = _sqlite_execute(con)
        checked = ossie_check.check(p, execute, VIEW)
        file = ossie.export(p, evidence.validate(p, execute), name="shop")
    finally:
        con.close()
    return {"check": checked, "file": next(iter(file["parts"].values()))}


def view_md() -> str:
    """The view as the page shows it: the datasets left out, every link and metric kept."""
    return VIEW[VIEW.index("relationships:"):].rstrip()


def links_md() -> str:
    a = run()["check"]
    out = ["| The file says | Result | Counted on the rows |", "| --- | --- | --- |"]
    out += [f"| `{r['source']}.{r['columns'][0]}` → `{r['target']}.{r['target_columns'][0]}` | {r['result']} | {r['verdict']} |" for r in a["links"]]
    out += [f"| `{i['name']}` | not understood | {i['why']} |" for i in a["not_read"]["items"]]
    return "\n".join(out)


def metrics_md() -> str:
    m = run()["check"]["metrics"]
    return "\n".join([f"- `{x['metric']}`: `{x['dax']}` can be written in DAX as it is." for x in m["dax"]]
                     + [f"- `{x['metric']}`: {x['asked']} of `{x['column']}` has no DAX equivalent: {x['why']}." for x in m["no_dax_equivalent"]])


def file_md() -> str:
    """The first relationship of the plan's Ossie file, as ossie.export wrote it."""
    text = run()["file"].splitlines()
    at = text.index("relationships:")
    names = [n for n, ln in enumerate(text) if n > at and ln.startswith("  - name: ")]
    return "\n".join(text[at:names[1] - 1])                     # up to the comment line of the next one


def placeholders() -> dict:
    return {"CONCEPT_OSSIE_STATUS": lambda: STATUS, "CONCEPT_OSSIE_RESULT": lambda: run()["check"]["result"],
            "CONCEPT_OSSIE_VIEW": view_md, "CONCEPT_OSSIE_LINKS": links_md, "CONCEPT_OSSIE_METRICS": metrics_md,
            "CONCEPT_OSSIE_FILE": file_md}


# ------------------------------------------------------------------ the figure ------------------------------------

def _answer() -> list[tuple[str, str, str]]:
    """(class, mark and words, count) of the answer's three lines, counted on the example."""
    a = run()["check"]
    c = a["counts"]["links"]
    n = sum(i["what"] == "relationship" for i in a["not_read"]["items"])
    link = lambda k: f"{k} link{'s' if k != 1 else ''}"                                     # noqa: E731
    return [("cx-node", "\u2713 holds", link(c["holds"])), ("cx-dom cx-dom-a", "\u2715 does not hold", link(c["does not hold"])),
            ("cx-node cx-nokey", "? not understood", link(n))]


def _said() -> str:
    got = "; ".join(f"{words[2:]}, {count}" for _c, words, count in _answer())
    return ("How it works, from left to right. A Fabric semantic view in YAML goes through the converter and becomes an Ossie "
            "file. An Ossie file from another tool joins there. Krusgraph reads the file as declared, not trusted, and counts its "
            f"keys and links against the rows in Fabric. The answer in the example: {got}. The way back: Krusgraph's plan is "
            "written as an Ossie file, which other tools can read.")


def _box(x: float, y: float, w: float, h: float, title: str, lines=(), cls: str = "cx-tab") -> str:
    return (f'<g class="{cls}"><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12"/><text x="{x + 12}" y="{y + 24}" class="cx-n">{E(title)}</text>'
            + "".join(f'<text x="{x + 12}" y="{y + 43 + 17 * k}" class="cx-s">{E(t)}</text>' for k, t in enumerate(lines)) + "</g>")


def _flow_svg(stacked: bool) -> str:
    from .mesh_pages import _svg
    mark = "ossie-n-ah" if stacked else "ossie-ah"
    parts: list[str] = []
    ossie = "cx-dom cx-dom-b"

    def go(d: str, both: bool = False) -> None:
        parts.append(f'<path class="cx-edge" d="{d}" marker-end="url(#{mark})"' + (f' marker-start="url(#{mark})"' if both else "") + "/>")

    def answer(x: float, y: float, w: float, step: float) -> None:
        for k, (cls, words, count) in enumerate(_answer()):
            top = y + k * step
            one = step < 50
            parts.append(f'<g class="{cls}"><rect x="{x}" y="{top}" width="{w}" height="{step - 8}" rx="10"/>'
                         f'<text x="{x + 10}" y="{top + 21}" class="cx-s cx-if-l">{E(words)}</text>'
                         + (f'<text x="{x + w - 10}" y="{top + 21}" text-anchor="end" class="cx-s">{E(count)}</text>' if one
                            else f'<text x="{x + 10}" y="{top + 38}" class="cx-s">{E(count)}</text>') + "</g>")
    if stacked:
        parts += [_box(8, 8, 156, 58, "Semantic view", ["YAML, from Fabric"]), _box(180, 8, 156, 58, "Another tool", ["writes Ossie"]),
                  _box(8, 98, 156, 58, "Converter", ["view to Ossie"]),
                  _box(8, 188, 328, 58, "Ossie file", ["the keys and links it declares"], ossie),
                  _box(8, 278, 156, 76, "Krusgraph", ["reads it as declared,", "not trusted"], "cx-node"),
                  _box(216, 278, 120, 76, "Your rows", ["in Fabric"])]
        go("M86 66 V91"); go("M258 66 V181"); go("M86 156 V181"); go("M86 246 V271"); go("M171 316 H209", both=True)
        parts.append('<text x="190" y="305" text-anchor="middle" class="cx-s cx-if-l">count</text>')
        go("M86 354 V379")
        answer(8, 386, 328, 40)
        parts.append('<text x="8" y="534" class="cx-n">The way back</text>')
        parts += [_box(8, 546, 328, 58, "Krusgraph\u2019s plan", ["with rules and counts"], "cx-node"),
                  _box(8, 636, 156, 58, "Ossie file", ["the same format"], ossie), _box(204, 636, 132, 58, "Other tools", ["read it"])]
        go("M86 604 V629"); go("M164 665 H197")
        return _svg(344, 702, mark, _said(), parts)
    A, B, C, D, F = (8, 142), (176, 108), (310, 136), (472, 150), (648, 146)
    mid = 118
    parts += [_box(A[0], 8, A[1], 62, "Another tool", ["writes Ossie"]), _box(D[0], 8, D[1], 62, "Your rows", ["in Fabric"]),
              _box(A[0], mid, A[1], 80, "Semantic view", ["YAML, from", "Fabric"]), _box(B[0], mid, B[1], 80, "Converter", ["view to", "Ossie"]),
              _box(C[0], mid, C[1], 80, "Ossie file", ["the keys and links", "it declares"], ossie),
              _box(D[0], mid, D[1], 80, "Krusgraph", ["read as declared,", "not trusted"], "cx-node")]
    go(f"M{A[0] + A[1]} 39 H{C[0] + 68} V{mid - 7}")
    for a, b in ((A, B), (B, C), (C, D), (D, F)):
        go(f"M{a[0] + a[1]} {mid + 40} H{b[0] - 6}")
    go(f"M{D[0] + 75} {mid - 7} V77", both=True)
    parts.append(f'<text x="{D[0] + 87}" y="{mid - 19}" class="cx-s cx-if-l">count</text>')
    answer(F[0], mid - 38, F[1], 54)
    low = 250
    parts += [f'<text x="{A[0]}" y="{low - 14}" class="cx-n">The way back</text>',
              _box(D[0], low, D[1], 62, "Krusgraph\u2019s plan", ["rules and counts"], "cx-node"),
              _box(C[0], low, C[1], 62, "Ossie file", ["the same format"], ossie), _box(A[0], low, B[0] + B[1] - A[0], 62, "Other tools", ["read the file"])]
    go(f"M{D[0] + 75} {mid + 80} V{low - 7}"); go(f"M{D[0]} {low + 31} H{C[0] + C[1] + 6}"); go(f"M{C[0]} {low + 31} H{B[0] + B[1] + 6}")
    return _svg(802, low + 70, mark, _said(), parts)


def _flow(inner: str) -> str:
    from .mesh_pages import _figure
    return _figure(_flow_svg(False), _flow_svg(True),
                   "The counts in the answer are the example's below. Krusgraph also reads a Fabric semantic view as it is; the "
                   "converter is for a tool that reads Ossie files only.", inner)


LOGO = "/static/ossie-logo/logo-mark.svg"           # unmodified; its source, licence and terms: README.md in that folder


def _logo(_inner: str) -> str:
    """The Ossie logo, once and by itself (the ASF's terms): never in the flow, beside another picture or on another page."""
    return (f'<p class="ossie-logo"><a href="https://ossie.apache.org/"><img src="{LOGO}" alt="Apache Ossie (incubating)" '
            'width="110" height="82" loading="lazy" decoding="async"></a></p>')


def figures() -> dict:
    return {"ossie-flow": _flow, "ossie-logo": _logo}
