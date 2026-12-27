# 27 December 2026, round M3KEY1.
"""M3KEY1: the combined key columns (n226, combined_keys.py) in the re-keyed gold order tables of the shared customer
(MLC2, cross_match.gold_sql), computed exactly as the silver step computes them.

Why: with the customer shared across systems, M3's order tables are bound in the ontology to `gold.fact_m3_oohead` and
`gold.fact_m3_ooline`. Those are built from the source tables, so before this round they had CONO, ORNO and PONR but not
the combined columns (CONO_ORNO_key, CONO_ORNO_PONR_key) that only silver wrote; MLC2FIX1 (#671) therefore left the two
entity types keyless and the relationship OOLINE -> OOHEAD out of the shared ontology. Now each re-keyed table gets,
after its source columns, the combined columns the silver step writes for its source table:

- which columns, their names and their parts: `combined_keys.columns(plan)`, the function the silver step calls
  (silver.py), on the same plan, so the names (with `_kg` when a name is taken) and the part order are the silver
  table's;
- the value: `combined_keys.sql_expr`, the Spark SQL twin of the silver notebook's `combined_keys.spark_expr` (the parts
  cast to text, U+001F between them, NULL when a part is NULL: `concat`, not `concat_ws`), as the gold views already
  use it; the type is text, as silver writes it.

A plan without a combined column for an order table (single-column keys, nothing carried) gets an empty answer here,
and cross_match builds exactly what it built before. Nothing is read from rows; nothing is sent to Fabric.
"""
from __future__ import annotations

from . import combined_keys as _combined
from .multi_schema import flat

TYPE = "string"                                       # the silver step writes the combined column as text


def carried(plan) -> dict[str, list[list]]:
    """{flat table name: [[combined column, [parts]], ...]} for every table the silver step gives a combined column, in
    the silver step's order (its key first, then per carried relationship). Empty when nothing is carried, and for a
    plan without keys or relationships (verify_build's read-back passes only a schema)."""
    if not hasattr(plan, "keys") or not hasattr(plan, "relationships"):
        return {}
    return {flat(t): [[c.name, list(c.columns)] for c in cols] for t, cols in _combined.columns(plan).items()}


def of(combined: dict | None, table: str) -> list[list]:
    """The combined columns of source table `table` (dotted `m3.OOHEAD` or flat `m3_OOHEAD`); [] without any."""
    return list((combined or {}).get(flat(table)) or [])


def select(cols: list[list], alias: str, quote) -> str:
    """The SELECT list's tail for these combined columns: `, concat(CAST(f.`CONO` AS STRING), char(31), ...) AS
    `CONO_ORNO_key`` per column; "" without any (the statement is then the one built before)."""
    return "".join(f", {_combined.sql_expr(parts, quote, alias)} AS {quote(name)}" for name, parts in cols)


def typed(cols: list[list]) -> list[tuple[str, str]]:
    """(column, type) of the combined columns a re-keyed table adds. combined_keys.column_name never gives a name the
    source table has (it appends `_kg`), so none collides with the columns read through `f.*`."""
    return [(name, TYPE) for name, _ in cols]
