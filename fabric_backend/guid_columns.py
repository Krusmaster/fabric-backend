"""Round GUID1, 23 December 2026: a uniqueidentifier column on every path into a Direct Lake semantic model.

What Learn says (read on 23 December 2026):

- Direct Lake overview, https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-overview (updated 17 December
  2026), Considerations and limitations, "Not supported" for Direct Lake on OneLake and on SQL alike: "Binary and GUID
  semantic types are also unsupported. You must convert these data types into strings or other supported data types."
- Data types in Fabric Data Warehouse, https://learn.microsoft.com/en-us/fabric/data-warehouse/data-types (updated
  1 December 2026): "The uniqueidentifier data type is a T-SQL data type without a matching data type in Delta Parquet.
  As a result, it's stored as a binary type. ... Reading uniqueidentifier values in the lakehouse displays a binary
  representation of the original values." The same page's mapping of Delta types to the SQL analytics endpoint has no
  uniqueidentifier: a lakehouse's endpoint shows a Delta string as varchar and a Delta binary as varbinary.
- The mirroring pages (SQL database in Fabric, Azure SQL Database; read the same day) list no uniqueidentifier
  limitation and do not say which Delta type a mirrored uniqueidentifier gets.

So a column the reader reports as uniqueidentifier (a warehouse; a SQL database, which Krusgraph reads through the
database itself) is a GUID to Direct Lake, and in a warehouse its Delta column is binary, which Fabric's create
refuses (BIN1's HTTP 400). Until this round the model wrote it as dataType string, a create that fails.

What Krusgraph does now:

- A fix, always on: `semantic_model.draft` leaves every uniqueidentifier column out of a model that reads the source's
  own tables, with every key and relationship on it, like BIN1 (`drop`), and says so in `summary.guid_columns_left_out`
  and the README. Direct Lake reads the Delta table as it is, so nothing in the model can convert it.
- Behind KRUSGRAPH_GUID1 (off by default; off, every answer is byte for byte as before):
  - the silver notebook reads each uniqueidentifier column that Spark sees as binary as its 36-character text
    (`SPARK_HELPERS`), so the silver tables, the gold views over them and the model on either keep the column as a
    string, with its keys and relationships (both sides of a link become text the same way). A column Spark already
    sees as text is left as it is.
  - the model on the silver layer or on the gold views then keeps the column as a string (`keeps`), and the summary's
    `guid_columns_as_text` says why.
  - create_views casts each uniqueidentifier column it selects to varchar(36) (T-SQL), so a model drafted on those
    views reads text. Joins inside the views stay on the columns as they are.

The byte order of the text: SQL Server's (the first three groups little-endian, then the last eight bytes as they are),
the order `CAST(uniqueidentifier AS binary(16))` gives. Learn does not say which order a warehouse writes to Delta; a
live run compares one value with the warehouse's own text (docs/LIVE-TEST.md).
"""
from __future__ import annotations

import os
import re

SWITCH = "KRUSGRAPH_GUID1"
REASON = "GUID columns are not allowed in a Direct Lake table"
WAREHOUSE_TYPES = "https://learn.microsoft.com/en-us/fabric/data-warehouse/data-types"


def on(environ=None) -> bool:
    """True when the operator turned GUID1 on (KRUSGRAPH_GUID1=1, true, yes or on)."""
    return (os.environ if environ is None else environ).get(SWITCH, "0").strip().lower() in {"1", "true", "yes", "on"}


def is_guid(sql_type: str | None) -> bool:
    """True for SQL's uniqueidentifier, however the reader spells it."""
    return (sql_type or "").strip().lower().split("(")[0].strip() == "uniqueidentifier"


def found(plan) -> dict[str, list[str]]:
    """{table: [column, ...]} of the plan's uniqueidentifier columns, in the table's order; empty when there are none."""
    out: dict[str, list[str]] = {}
    for t in plan.schema:
        cols = [c.name for c in t.columns if is_guid(c.data_type)]
        if cols:
            out[t.name] = cols
    return out


def said(columns: list[dict]) -> str:
    """The line the answers show: which columns were left out and why."""
    return ("GUID (uniqueidentifier) columns are not allowed in a Direct Lake table; Krusgraph left out: "
            + ", ".join(f"{c['table']}.{c['column']}" for c in columns) + ".")


def drop(plan):
    """(plan', left_out) as direct_lake_columns.drop, for uniqueidentifier columns; (plan, None) when there are none."""
    cols = found(plan)
    if not cols:
        return plan, None
    from .direct_lake_columns import drop_found
    p, out = drop_found(plan, {t: {c.lower() for c in cs} for t, cs in cols.items()}, "GUID", REASON, said)
    out["stored_as"] = WAREHOUSE_TYPES
    return p, out


def keeps(plan, reads_krusgraph_layer: bool, environ=None) -> dict | None:
    """With the switch on and a model on the silver tables or the gold views: the summary's note that the columns stay,
    as text the silver notebook wrote. None otherwise (then `drop` applies)."""
    cols = found(plan)
    if not (cols and reads_krusgraph_layer and on(environ)):
        return None
    listed = [{"table": t, "column": c} for t, cs in cols.items() for c in cs]
    return {"columns": listed,
            "said": ("GUID (uniqueidentifier) columns stay in the model as text: the silver notebook writes each as its "
                     "36-character text (KRUSGRAPH_GUID1), so Direct Lake reads a string: "
                     + ", ".join(f"{c['table']}.{c['column']}" for c in listed) + "."),
            "source": "https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-overview"}


def readme(left_out: dict) -> list[str]:
    """The README lines, under Decisions to check."""
    lines = [f"- **{left_out['said']}** Direct Lake takes no GUID column ({left_out['source']}), and a warehouse stores a "
             f"uniqueidentifier as a binary type in Delta ({left_out['stored_as']}). To keep one, convert it to text before the "
             "model reads it: a silver step (with KRUSGRAPH_GUID1 on, the silver notebook writes it as text) or a column "
             "`CAST(<column> AS varchar(36))` in a view or table of your own."]
    lines += [f"- `{k['table']}` key `{'+'.join(k['columns'])}` is not in the model: {k['why']}." for k in left_out.get("keys", [])]
    lines += [f"- `{r['source']}.{'+'.join(r['columns'])} -> {r['target']}.{'+'.join(r['target_columns'])}` is not in the model: {r['why']}."
              for r in left_out.get("relationships", [])]
    return lines


def view_expr(expr: str, sql_type: str | None, tsql: bool, environ=None) -> str:
    """create_views: the select expression of a column; CAST(... AS varchar(36)) for a uniqueidentifier with the switch on."""
    if tsql and is_guid(sql_type) and on(environ):
        return f"CAST({expr} AS varchar(36))"
    return expr


# ------------------------------------------------------------------ the silver notebook ------------------------------

SPARK_HELPERS = '''

# GUID1: a uniqueidentifier column is stored as 16 bytes in Delta ("Data types in Fabric Data Warehouse", Microsoft Learn),
# and Direct Lake takes no binary or GUID column ("Direct Lake overview"). Each such column that Spark reads as binary is
# read as its 36-character text, the bytes in SQL Server's order (the first three groups little-endian); a column that is
# already text is left as it is. Both sides of a link are read the same way, so keys and references still match.
GUID_COLUMNS = __GUIDS__


def guid_text(df, columns):
    from pyspark.sql.types import BinaryType
    for c in columns:
        name = next((x for x in df.columns if x.lower() == c.lower()), None)
        if name is None or not isinstance(df.schema[name].dataType, BinaryType):
            continue
        h = F.lower(F.hex(col(name)))
        b = lambda i: F.substring(h, 2 * i + 1, 2)
        text = F.concat(b(3), b(2), b(1), b(0), F.lit("-"), b(5), b(4), F.lit("-"), b(7), b(6), F.lit("-"),
                        F.substring(h, 17, 4), F.lit("-"), F.substring(h, 21, 12))
        df = df.withColumn(name, F.when(F.length(col(name)) == 16, text))
    return df


def read_source(table):
    return guid_text(spark.read.table(source(table)), GUID_COLUMNS.get(table, []))'''

_READ = re.compile(r"spark\.read\.table\(source\(([^()]+)\)\)")


def silver_cells(cells: list[tuple[str, str]], guids: dict[str, list[str]], setup_index: int) -> list[tuple[str, str]]:
    """The silver notebook's cells with the GUID helpers after the setup cell's own and every source read through
    read_source; `cells` unchanged when `guids` is empty."""
    if not guids:
        return cells
    from .codegen import py_literal
    out = []
    for i, (kind, text) in enumerate(cells):
        if kind == "code":
            text = _READ.sub(r"read_source(\1)", text)
            if i == setup_index:
                text = text + SPARK_HELPERS.replace("__GUIDS__", py_literal(guids))
        out.append((kind, text))
    return out
