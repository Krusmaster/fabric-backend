"""MESH1 (28 December 2026): the examples and figures of two Concepts pages, "Domain-driven design for data" and "Data
mesh on Microsoft Fabric".

DOCS.md stays the one source of the text; concepts.fill() puts `placeholders()` in it and concepts.figures() takes
`figures()`. The example is one invented company's thirteen tables (COLUMNS) with made-up rows (`rows()`), run through
the same code as `domain_draft` and `validate_plan`: infer.plan, domains.draft and evidence.validate. Nothing the engine
answers is typed by hand here. The one thing a person wrote is CUT, the four domains a person might choose instead, as
domain_draft's `domains` takes them; the links that cross them are read from the plan. tests/test_mesh1_pages.py pins the answers and runs the contracts' own SQL.
"""
from __future__ import annotations

import html
import re
from functools import lru_cache

SCHEMA, SOURCE = "alpha", "alpha_lh"
COLUMNS = {
    "customers": "customer_id INT, name STRING, country STRING",
    "orders": "order_id INT, customer_id INT, order_date DATE, status STRING",
    "order_lines": "order_id INT, line_no INT, product_id INT, quantity INT",
    "invoices": "invoice_id INT, customer_id INT, order_id INT, invoice_date DATE",
    "invoice_lines": "invoice_id INT, line_no INT, description STRING, amount INT",
    "payments": "payment_id INT, invoice_id INT, paid_at DATE, amount INT",
    "products": "product_id INT, name STRING",
    "warehouses": "warehouse_id INT, name STRING",
    "stock_levels": "warehouse_id INT, product_id INT, on_hand INT",
    "shipments": "shipment_id INT, order_id INT, warehouse_id INT, shipped_at DATE",
    "shipment_lines": "shipment_id INT, line_no INT, product_id INT, quantity INT",
    "returns": "return_id INT, document_no INT, returned_at DATE",
    "status_log": "entity STRING, entity_id INT, status STRING, changed_at TIMESTAMP",
}
CONFIRMED = [{"source": "returns", "source_cols": ["document_no"], "target": "orders", "target_cols": ["order_id"]}]
# What a person who knows the company might decide instead. Not the engine's: domain_draft takes it as `domains`.
CUT = {"sales": ("customers", "orders", "order_lines", "returns"),
       "finance": ("invoices", "invoice_lines", "payments"),
       "product catalogue": ("products",),
       "logistics": ("warehouses", "stock_levels", "shipments", "shipment_lines")}
WITHDRAWN = 11          # a product the catalogue has deleted; stock and shipments still name it

E = html.escape


def schema(columns: dict[str, str] | None = None):
    """The example as a `Schema`, as the engine reads one (no declared keys, like a lakehouse)."""
    from .schema import Column, Schema, Table
    s = Schema(schema=SCHEMA)
    for t, cols in (columns or COLUMNS).items():
        s.tables[t] = Table(t, [Column(c.split()[0], c.split()[1].lower()) for c in cols.split(", ")], schema=SCHEMA)
    return s


def rows() -> dict[str, list[tuple]]:
    """Made-up rows, the same every run."""
    def day(n: int) -> str:
        return f"2026-{n // 28 + 9:02d}-{n % 28 + 1:02d}"
    orders = [(1000 + i, i % 8 + 1, day(i), "shipped" if i <= 30 else "open") for i in range(1, 41)]
    lines = [(o[0], n, (o[0] * 3 + n) % 10 + 1, n + 1) for o in orders for n in range(1, o[0] % 3 + 2)]
    invoices = [(5000 + i, orders[i - 1][1], 1000 + i, day(i + 2)) for i in range(1, 35)]
    shipments = [(7000 + i, 1000 + i, i % 2 + 1, day(i + 1)) for i in range(1, 31)]
    shipped = [(7000 + o - 1000, n, WITHDRAWN if (o, n) in ((1003, 1), (1009, 1), (1012, 1)) else p, q)
               for o, n, p, q in lines if o <= 1030]
    return {
        "customers": [(i, f"Customer {i}", "SE" if i % 2 else "NO") for i in range(1, 9)],
        "orders": orders, "order_lines": lines, "invoices": invoices,
        "invoice_lines": [(v[0], n, "goods" if n == 1 else "freight", 100 * n) for v in invoices for n in (1, 2)],
        "payments": [(9000 + i, 5000 + i, day(i + 20), 300) for i in range(1, 29)]
        + [(9029, None, day(50), 300), (9030, None, day(51), 150)],           # paid, and not yet matched to an invoice
        "products": [(i, f"Product {i}") for i in range(1, 11)],
        "warehouses": [(1, "North"), (2, "South")],
        "stock_levels": [(w, p, 10 * p) for w in (1, 2) for p in (*range(1, 11), WITHDRAWN)],
        "shipments": shipments, "shipment_lines": shipped,
        "returns": [(1, 1002, day(40)), (2, 1005, day(41)), (3, 1008, day(42)), (4, 1013, day(44)), (5, 1021, day(47))],
        "status_log": [("order", 1000 + i, "shipped", day(i)) for i in range(1, 31)],
    }


def source():
    """The rows in an in-memory SQLite database, as /check reads a file: a Source with .execute and .close."""
    from .browser_check import _sqlite_source
    data = rows()
    return _sqlite_source("sample", SOURCE, SCHEMA,
                          {t: ([c.split()[0] for c in cols.split(", ")], data[t]) for t, cols in COLUMNS.items()}, "made-up rows")


@lru_cache(maxsize=1)
def run() -> dict:
    """Everything the two pages show: the draft, the draft with the confirmed link, the draft after a renamed key, the
    counts, and the links that cross a person's four domains. Deterministic, so cached."""
    from . import domains, evidence
    from .infer import plan
    first = plan(schema())
    p = plan(schema(), confirmed=CONFIRMED)
    src = source()
    try:
        counts = evidence.validate(p, src.execute)
    finally:
        src.close()
    renamed = dict(COLUMNS, products=COLUMNS["products"].replace("product_id", "sku"))
    where = {t: d for d, tables in CUT.items() for t in tables}
    crossing = [{**{k: r[k] for k in ("source", "columns", "target", "target_columns", "rows_with_value", "orphans")},
                 "consumer": where[r["source"]], "provider": where[r["target"]]}
                for r in counts["relationships"] if where[r["source"]] != where[r["target"]]]
    order = list(CUT)
    crossing.sort(key=lambda c: (order.index(c["provider"]), order.index(c["consumer"]), c["source"]))
    return {"plan": p, "draft": domains.draft(first, SCHEMA, SOURCE), "confirmed": domains.draft(p, SCHEMA, SOURCE),
            "checked": domains.draft(p, SCHEMA, SOURCE, counts),
            "renamed": domains.draft(plan(schema(renamed), confirmed=CONFIRMED), SCHEMA, SOURCE),
            "counts": counts, "crossing": crossing}


# ------------------------------------------------------------------ what the pages say ----------------------------

def _listed(xs) -> str:
    xs = list(xs)
    return ", ".join(xs[:-1]) + " and " + xs[-1] if len(xs) > 1 else "".join(xs)


def _code(xs) -> str:
    return _listed(f"`{x}`" for x in xs)


def _link(i: dict) -> str:
    return f"`{i['source']}.{' + '.join(i['source_cols'])}` → `{i['target']}.{' + '.join(i['target_cols'])}`"


def aggregates(d: dict) -> dict[str, str]:
    """{part: the table it is kept with}, read from the draft's own reasons."""
    out = {}
    for x in d["domains"]:
        for t, why in x["reasons"].items():
            m = re.match(r"part of (\w+)'s aggregate", why)
            if m:
                out[t] = m.group(1)
    return out


def shared_words(d: dict) -> dict[str, list[str]]:
    """Column names used in more than one table of the draft's domains, that are in no key and no link: words, not
    references. The draft does not list them; the page does, to show what it leaves to people."""
    p = run()["plan"]
    refs = {(r.source, c) for r in p.relationships for c in r.source_cols} | {(t, c) for t, k in p.keys.items() for c in k[0]}
    out: dict[str, list[str]] = {}
    for x in d["domains"]:
        for t in x["tables"]:
            for c in p.schema[t].column_names:
                if (t, c) not in refs:
                    out.setdefault(c, []).append(t)
    return {c: ts for c, ts in sorted(out.items()) if len(ts) > 1}


def draft_md(d: dict) -> str:
    out = [f"- **{x['name']}**: {_code(x['tables'])}. Why the name: {x['name_reason']}." for x in d["domains"]]
    out += [f"- **Interface**: {_link(i)} (rule {i['rule']}): {i['consumer']} uses the key {i['provider']} owns." for i in d["interfaces"]]
    out += [f"- **Unassigned**: `{u['table']}`, {u['reason']}." for u in d["unassigned"]]
    return "\n".join(out)


def aggregates_md() -> str:
    d = run()["draft"]
    keys = run()["plan"].keys
    return "\n".join(["| Table | Its key | Kept with |", "| --- | --- | --- |"]
                     + [f"| `{t}` | `{' + '.join(keys[t][0])}` | `{root}` |" for t, root in sorted(aggregates(d).items())])


def crossing_md() -> str:
    out = ["| Holds the reference | Owns the key | Link | Rows with a value | Find nothing |", "| --- | --- | --- | --- | --- |"]
    out += [f"| {c['consumer']} | {c['provider']} | `{c['source']}.{c['columns'][0]}` → `{c['target']}` | {c['rows_with_value']} | "
            f"{c['orphans']} |" for c in run()["crossing"]]
    return "\n".join(out)


def rule_md() -> str:
    """The rule for shipment_lines.product_id, cut from the contract the engine wrote after the rows were counted."""
    text = next(c for c in run()["checked"]["contracts"].values() if "- name: shipment_lines_product_id_no_orphans" in c).splitlines()
    at = text.index("      - name: shipment_lines_product_id_no_orphans")
    end = next(n for n in range(at + 1, len(text)) if not text[n].startswith("        "))
    return "\n".join(ln[6:] for ln in text[at:end])


def cut_md() -> str:
    pairs: dict[tuple[str, str], list[dict]] = {}
    for c in run()["crossing"]:
        pairs.setdefault((c["consumer"], c["provider"]), []).append(c)
    out = [f"- **{d}**: {_code(ts)}." for d, ts in CUT.items()]
    for (a, b), cs in pairs.items():
        bad = sum(c["orphans"] for c in cs)
        out.append(f"- **{a}** refers to **{b}**: {len(cs)} link{'s' if len(cs) > 1 else ''}, "
                   + (f"{bad} rows find nothing." if bad else "every row with a value finds its row."))
    return "\n".join(out)


def placeholders() -> dict:
    return {"CONCEPT_DDD_DRAFT": lambda: draft_md(run()["draft"]), "CONCEPT_DDD_AGGREGATES": aggregates_md,
            "CONCEPT_MESH_CUT": cut_md, "CONCEPT_MESH_CROSSING": crossing_md, "CONCEPT_MESH_RULE": rule_md}


# ------------------------------------------------------------------ the figures -----------------------------------

def _svg(width: int, height: float, mark: str, said: str, parts: list[str]) -> str:
    return (f'<svg class="cx-svg cx-svg-fit" viewBox="0 0 {width} {height:.0f}" width="{width}" role="img" aria-label="{E(said)}">'
            f'<defs><marker id="{mark}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
            '<path d="M0 0 10 5 0 10z" class="cx-ah"/></marker></defs>' + "".join(parts) + "</svg>")


def _figure(wide: str, narrow: str, caption: str, inner: str) -> str:
    return (f'<figure class="cx-fig cx-doms"><div class="cx-frame"><div class="cx-wide">{wide}</div>'
            f'<div class="cx-narrow">{narrow}</div></div><figcaption class="muted tiny">{caption}</figcaption></figure>' + inner)


# the order the tables are drawn in, so that no arrow crosses another: (side by side, under each other)
_ORDER = {"orders": (("customers", "orders", "order_lines", "invoices", "invoice_lines", "payments"),) * 2,
          "products": (("warehouses", "shipments", "shipment_lines", "products", "stock_levels"),
                       ("warehouses", "products", "stock_levels", "shipments", "shipment_lines"))}


def _map_svg(stacked: bool) -> str:
    d = run()["draft"]
    agg = {t: r for t, r in aggregates(d).items() if t.endswith("_lines")}        # a header and its lines, drawn as one
    W, H, PAD, HEAD, STEP, GX = 188, 32, 14, 40, 40, 128
    mark = "ddd-n-ah" if stacked else "ddd-ah"
    parts, pos, y, bottom = [], {}, 8, 0
    for n, x in enumerate(d["domains"]):
        tables = sorted(x["tables"], key=_ORDER.get(x["name"], (x["tables"],) * 2)[stacked].index)
        gx, gh = (8 if stacked else 8 + n * (W + 2 * PAD + GX)), HEAD + len(tables) * STEP + 8
        gy = y if stacked else 8
        parts.append(f'<g class="cx-dom cx-dom-{"ab"[n % 2]}"><rect x="{gx}" y="{gy}" width="{W + 2 * PAD}" height="{gh}" rx="18"/>'
                     f'<text x="{gx + PAD}" y="{gy + 27}" class="cx-n">{E(x["name"])}</text></g>')
        for k, t in enumerate(tables):
            part = t in agg
            tx, ty, w = gx + PAD + (22 if part else 0), gy + HEAD + k * STEP, W - (22 if part else 0)
            pos[t] = (gx + PAD, ty)
            if part:                                                              # the lines hang under their header
                parts.append(f'<path class="cx-edge" d="M{gx + PAD + 10} {ty - STEP + H} V{ty + H / 2} H{tx}"/>')
            parts.append(f'<g class="cx-tab"><rect x="{tx}" y="{ty}" width="{w}" height="{H}" rx="9"/>'
                         f'<text x="{tx + 12}" y="{ty + 21}" class="cx-s">{E(t)}</text></g>')
        bottom = max(bottom, gy + gh)
        y = gy + gh + 22
    for i in d["interfaces"]:
        (sg, sy), (tg, ty) = pos[i["source"]], pos[i["target"]]
        y1, y2 = sy + H / 2, ty + H / 2
        name = i["source_cols"][0]
        if stacked:
            x0, bend = sg + W, sg + W + (122 if abs(sy - ty) > 300 else 84)      # the long arrow goes outside the short
            parts.append(f'<path class="cx-edge cx-if" d="M{x0} {y1:.0f} C{bend} {y1:.0f} {bend} {y2:.0f} {x0 + 6} {y2:.0f}" '
                         f'marker-end="url(#{mark})"/>')
            continue
        x1, x2 = (sg + W, tg - 6) if sg < tg else (sg, tg + W + 6)
        mx = (x1 + x2) / 2
        parts.append(f'<path class="cx-edge cx-if" d="M{x1} {y1:.0f} C{mx:.0f} {y1:.0f} {mx:.0f} {y2:.0f} {x2} {y2:.0f}" marker-end="url(#{mark})"/>'
                     f'<text x="{mx:.0f}" y="{min(y1, y2) - 9:.0f}" text-anchor="middle" class="cx-s cx-if-l">{E(name)}</text>')
    y, x0 = bottom + 16, 8
    for u in d["unassigned"]:
        short = "no key" if u["reason"].startswith("no key") else "no link found"
        parts.append(f'<g class="cx-node cx-nokey"><rect x="{x0}" y="{y}" width="{W + 2 * PAD}" height="{H + 6}" rx="12"/>'
                     f'<text x="{x0 + 12}" y="{y + 24}" class="cx-s">{E(u["table"])}: {short}</text></g>')
        if stacked:
            y += H + 16
        else:
            x0 += W + 2 * PAD + GX
    width = 8 + W + 2 * PAD + 90 if stacked else 16 + 2 * (W + 2 * PAD) + GX
    said = ("The proposed domains of the example as a context map: "
            + "; ".join(f"{x['name']} with {_listed(x['tables'])}" for x in d["domains"]) + ". "
            + f"Kept together as a header and its lines: {_listed(f'{r} and {t}' for t, r in sorted(agg.items()))}. "
            + " ".join(f"Interface: {i['source']}.{i['source_cols'][0]} in {i['consumer']} points at {i['target']} in {i['provider']}." for i in d["interfaces"])
            + " " + " ".join(f"Unassigned: {u['table']}, {u['reason'].split(':')[0]}." for u in d["unassigned"]))
    return _svg(width, (y if stacked else y + H + 14), mark, said, parts)


def _map(inner: str) -> str:
    return _figure(_map_svg(False), _map_svg(True),
                   "Drawn from the engine's answer (<code>domain_draft</code>) for the example's thirteen tables: a proposal to "
                   "review. Lines hang under their header. A thick arrow is an interface, from the table that holds the "
                   "reference to the table that owns the key; it carries the column's name on a wide screen. A dashed frame is "
                   "a table the draft leaves to you.", inner)


def _cut_svg(stacked: bool) -> str:
    """A person's four domains, and the counted links between them."""
    pairs: dict[tuple[str, str], list[dict]] = {}
    for c in run()["crossing"]:
        pairs.setdefault((c["consumer"], c["provider"]), []).append(c)
    W, HEAD, mark = 184, 34, "mesh-n-ah" if stacked else "mesh-ah"
    size = {d: HEAD + 19 * len(ts) + 10 for d, ts in CUT.items()}
    if stacked:
        at, y = {}, 8
        for d in ("finance", "sales", "product catalogue", "logistics"):
            at[d] = (8, y)
            y += size[d] + 62
        width, height = 8 + W + 158, y - 54
    else:
        at = {"finance": (8, 8), "sales": (290, 8), "product catalogue": (572, 8), "logistics": (431, 210)}
        width, height = 572 + W + 8, 210 + size["logistics"] + 8
    parts = []
    for n, (d, (x, y)) in enumerate(at.items()):
        parts.append(f'<g class="cx-dom cx-dom-{"ab"[n % 2]}"><rect x="{x}" y="{y}" width="{W}" height="{size[d]}" rx="16"/>'
                     f'<text x="{x + 14}" y="{y + 25}" class="cx-n">{E(d)}</text>'
                     + "".join(f'<text x="{x + 14}" y="{y + HEAD + 14 + 19 * k}" class="cx-s">{E(t)}</text>' for k, t in enumerate(CUT[d])) + "</g>")
    if stacked:
        (fy, sy, cy, ly) = (at[d][1] for d in ("finance", "sales", "product catalogue", "logistics"))
        x, r = 100, 8 + W
        path = {("finance", "sales"): (f"M{x} {fy + size['finance']} V{sy - 7}", x + 12, sy - 26, "start"),
                ("sales", "product catalogue"): (f"M{x} {sy + size['sales']} V{cy - 7}", x + 12, cy - 26, "start"),
                ("logistics", "product catalogue"): (f"M{x} {ly} V{cy + size['product catalogue'] + 7}", x + 12, ly - 44, "start"),
                ("logistics", "sales"): (f"M{r} {ly + 40} H{r + 40} V{sy + 60} H{r + 7}", r + 48, (ly + sy) / 2 + 40, "start")}
    else:
        path = {("finance", "sales"): ("M192 50 H283", 237, 40, "middle"),
                ("sales", "product catalogue"): ("M474 50 H565", 519, 40, "middle"),
                ("logistics", "sales"): (f"M470 210 V160 H400 V{8 + size['sales'] + 7}", 392, 172, "end"),
                ("logistics", "product catalogue"): (f"M576 210 V160 H664 V{8 + size['product catalogue'] + 7}", 674, 150, "start")}
    for pair, cs in pairs.items():
        dd, lx, ly_, anchor = path[pair]
        bad = sum(c["orphans"] for c in cs)
        lines = [f"{len(cs)} link{'s' if len(cs) > 1 else ''}"] + ([f"{bad} rows find", "nothing"] if bad else [])
        parts.append(f'<path class="cx-edge cx-if" d="{dd}" marker-end="url(#{mark})"/>'
                     + "".join(f'<text x="{lx}" y="{ly_ + 16 * k:.0f}" text-anchor="{anchor}" class="cx-s cx-if-l">{E(t)}</text>' for k, t in enumerate(lines)))
    said = "Four domains a person might choose, and the links between them. " + " ".join(
        re.sub(r"[*`]", "", ln[2:]) for ln in cut_md().splitlines())
    return _svg(width, height, mark, said, parts)


def _cut(inner: str) -> str:
    return _figure(_cut_svg(False), _cut_svg(True),
                   "The four domains are one person's choice for the example; the links and the counts are the engine's, from "
                   "made-up rows. An arrow goes from the domain that holds the reference to the domain that owns the key.", inner)


def figures() -> dict:
    return {"ddd-map": _map, "mesh-cut": _cut}
