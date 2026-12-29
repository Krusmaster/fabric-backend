"""OSSMIG1 (29 December 2026): the example and the figure of the docs section "The semantic layer you already have"
(/docs/concepts/in-a-move-to-microsoft-fabric).

DOCS.md stays the one source of the text; concepts.fill() puts `placeholders()` in it and concepts.figures() takes
`figures()`. The example is the invented shop of ossie_page.py, its rows as landed tables and an Ossie file as an old
platform's semantic layer; the answer is migrate.plan_migration's own, run on those rows, so no number is typed by hand.
tests/test_ossmig1_page.py pins it."""
from __future__ import annotations

import html
from functools import lru_cache

from .ossie_page import COLUMNS, ROWS, SCHEMA, _box

FILE = "shop.ossie.yaml"
LAYER = """\
version: 0.3.0.dev0
name: shop
datasets:
- name: customers
  source: sales.customers
  primary_key: [customer_id]
- name: orders
  source: sales.orders
  primary_key: [order_id]
- name: order_lines
  source: sales.order_lines
  primary_key: [order_id, line_no]
- name: products
  source: sales.products
  primary_key: [product_id]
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
metrics:
- name: total amount
  expression: {sql: SUM(orders.amount)}
- name: orders with a payment flag
  expression: {sql: COUNT(orders.paid)}
- name: amount per order
  expression: {sql: SUM(orders.amount) / COUNT(DISTINCT orders.order_id)}
"""
E = html.escape


@lru_cache(maxsize=1)
def run() -> dict:
    """migration_compare's `semantic_layer` for LAYER on the made-up rows. Deterministic, so cached."""
    import sqlite3
    from .migrate import plan_migration
    from .platforms.local import _sqlite_execute
    from .schema import Schema
    tables = [{"table_schema": SCHEMA, "table_name": t, "table_type": "BASE TABLE"} for t in COLUMNS]
    columns = [{"table_schema": SCHEMA, "table_name": t, "column_name": c, "ordinal_position": i, "data_type": ty.split("(")[0]}
               for t, cs in COLUMNS.items() for i, (c, ty) in enumerate(cs.items(), 1)]
    landed = Schema.from_information_schema([(SCHEMA, r["table_name"], r["column_name"], COLUMNS[r["table_name"]][r["column_name"]], r["ordinal_position"])
                                             for r in columns], schema=SCHEMA)
    con = sqlite3.connect(":memory:", check_same_thread=False)
    try:
        con.execute(f"ATTACH DATABASE ':memory:' AS [{SCHEMA}]")
        for t, cs in COLUMNS.items():
            con.execute(f"CREATE TABLE [{SCHEMA}].[{t}] ({', '.join(f'[{c}]' for c in cs)})")
            con.executemany(f"INSERT INTO [{SCHEMA}].[{t}] VALUES ({','.join('?' * len(cs))})", ROWS[t])
        out = plan_migration({"tables": tables, "columns": columns}, "snowflake", SCHEMA, fabric_schema=landed, fabric_execute=_sqlite_execute(con),
                             fabric_dialect="sqlite", semantic_files=[{"name": FILE, "bytes": len(LAYER), "text": LAYER}])
    finally:
        con.close()
    return out["report"]["semantic_layer"]


def layer_md() -> str:
    """The file as the page shows it: the datasets left out, every link and metric kept."""
    return LAYER[LAYER.index("relationships:"):].rstrip()


def result_md() -> str:
    a = run()
    m = a["model"]
    inside = {x["relationship"] for x in m["links"]}
    rows = ["| The file says | Counted, or read | In the draft |", "| --- | --- | --- |"]
    for e in a["links"]:
        x = e["plan"]
        rows.append(f"| link `{x['source']}.{x['source_cols'][0]}` → `{x['target']}.{x['target_cols'][0]}` | {e['says']} | {'yes' if e['relationship'] in inside else 'no'} |")
    rows += [f"| metric `{x['metric']}` | `{x['dax']}` | yes |" for x in m["measures"]]
    rows += [f"| metric `{x['metric']}` | {x['why']} | no |" for x in m["metrics_not_in_it"]]
    return "\n".join(rows)


def says_md() -> str:
    return run()["model"]["says"]


def measure_md() -> str:
    """The first measure in the draft's TMDL, as semantic_model.draft wrote it."""
    text = run()["model"]["parts"]["definition/tables/orders.tmdl"].splitlines()
    at = next(i for i, ln in enumerate(text) if ln.startswith("\tmeasure "))
    return "\n".join(ln.removeprefix("\t").replace("\t", "    ") for ln in text[at - 1:at + 2])


def placeholders() -> dict:
    return {"CONCEPT_MIGLAYER_FILE": layer_md, "CONCEPT_MIGLAYER_RESULT": result_md, "CONCEPT_MIGLAYER_SAYS": says_md, "CONCEPT_MIGLAYER_TMDL": measure_md}


# ------------------------------------------------------------------ the figure ------------------------------------

def _counts() -> tuple[str, str]:
    m = run()["model"]
    n = lambda k, word: f"{k} {word}{'s' if k != 1 else ''}"   # noqa: E731
    return (f"{n(len(m['links']), 'link')}, {n(len(m['measures']), 'metric')}",
            f"{n(len(m['links_not_in_it']), 'link')}, {n(len(m['metrics_not_in_it']), 'metric')}")


def _said() -> str:
    yes, no = _counts()
    return ("How it works. The old platform's semantic layer is a file with names, keys, links and metrics. It is read as it is, or first "
            "becomes an Ossie file. The rows travel another way: a person sets up mirroring or a copy job, and they land in Fabric. "
            "Krusgraph counts the file's links on the landed rows. What holds, and the metrics that can be written in DAX, go to a semantic model "
            f"draft; in the example {yes}. The rest is listed with the reason; in the example {no}. "
            "Permissions, pipelines, code and reports are not in the file.")


def _flow_svg(stacked: bool) -> str:
    from .mesh_pages import _svg
    mark = "miglayer-n-ah" if stacked else "miglayer-ah"
    yes, no = _counts()
    ossie, good, other = "cx-dom cx-dom-b", "cx-node", "cx-node cx-nokey"
    parts: list[str] = []

    def go(d: str, both: bool = False) -> None:
        parts.append(f'<path class="cx-edge" d="{d}" marker-end="url(#{mark})"' + (f' marker-start="url(#{mark})"' if both else "") + "/>")

    def label(x: float, y: float, text: str, anchor: str = "start") -> None:
        parts.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" class="cx-s cx-if-l">{E(text)}</text>')
    if stacked:
        parts += [_box(8, 8, 328, 58, "Old platform", ["Snowflake, Databricks or dbt"]),
                  _box(8, 122, 156, 76, "Semantic layer", ["names, keys, links", "and metrics: a file"]), _box(180, 122, 156, 76, "Mirroring", ["or a copy job:", "moves the rows"]),
                  _box(8, 254, 112, 58, "Ossie file", ["one format"], ossie), _box(180, 254, 156, 58, "Your rows", ["landed in Fabric"]),
                  _box(8, 368, 328, 58, "Krusgraph", ["counts each link on the rows"], good),
                  _box(8, 482, 156, 76, "Model draft", ["what holds:", yes], "cx-dom cx-dom-b"), _box(180, 482, 156, 76, "Listed", ["with the reason:", no], "cx-dom cx-dom-a"),
                  _box(8, 582, 328, 76, "Not in the file", ["permissions, pipelines,", "code and reports"], other)]
        label(56, 94, "the meaning"); label(288, 94, "the rows", "end")
        go("M46 66 V115"); go("M298 66 V115"); go("M64 198 V247"); go("M64 312 V361"); go("M258 198 V247"); go("M258 361 V319", both=True); go("M148 198 V361")
        label(248, 345, "count", "end")
        go("M86 426 V475"); go("M258 426 V475")
        return _svg(344, 666, mark, _said(), parts)
    A, B, C, D, F = (8, 128), (178, 146), (366, 104), (512, 124), (668, 126)
    top, low = 48, 206
    parts += [_box(A[0], top, A[1], low + 76 - top, "Old platform", ["Snowflake,", "Databricks", "or dbt"]),
              _box(B[0], top, B[1], 76, "Semantic layer", ["names, keys, links", "and metrics: a file"]), _box(C[0], top, C[1], 76, "Ossie file", ["one format"], ossie),
              _box(D[0], top, D[1], 76, "Krusgraph", ["counts each", "link"], good),
              _box(F[0], top - 40, F[1], 74, "Model draft", ["what holds:", yes], "cx-dom cx-dom-b"), _box(F[0], top + 50, F[1], 74, "Listed", ["with the reason:", no], "cx-dom cx-dom-a"),
              _box(B[0], low, B[1], 76, "Mirroring", ["or a copy job:", "moves the rows"]), _box(D[0], low, D[1], 76, "Your rows", ["landed in", "Fabric"]),
              _box(A[0], low + 100, F[0] + F[1] - A[0], 58, "Not in the file", ["permissions, pipelines, code and reports: each is a job of its own"], other)]
    y = top + 38
    go(f"M{A[0] + A[1]} {y} H{B[0] - 6}"); go(f"M{B[0] + B[1]} {y} H{C[0] - 6}"); go(f"M{C[0] + C[1]} {y} H{D[0] - 6}")
    go(f"M{B[0] + 73} {top} V20 H{D[0] + 40} V{top - 7}"); label((B[0] + 73 + D[0] + 40) / 2, 13, "or as it is", "middle")
    go(f"M{D[0] + D[1]} {y - 14} H{F[0] - 6}"); go(f"M{D[0] + D[1]} {y + 18} H{F[0] - 6}")
    go(f"M{A[0] + A[1]} {low + 38} H{B[0] - 6}"); go(f"M{B[0] + B[1]} {low + 38} H{D[0] - 6}")
    go(f"M{D[0] + 62} {low - 7} V{top + 83}", both=True); label(D[0] + 72, 172, "count")
    label(B[0], top + 98, "the meaning"); label(B[0], low - 10, "the rows")
    return _svg(802, low + 166, mark, _said(), parts)


def _flow(inner: str) -> str:
    from .mesh_pages import _figure
    return _figure(_flow_svg(False), _flow_svg(True), "The counts are the example's below. Krusgraph moves no rows; a person sets up the copy.", inner)


def figures() -> dict:
    return {"migration-layer-flow": _flow}
