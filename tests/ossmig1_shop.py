"""OSSMIG1: one invented shop as a Snowflake or Databricks metadata export and as landed rows (SQLite in memory). No
customer data; nothing reaches Fabric, Snowflake, Databricks or dbt. What is planted: product 999 on one order line is not
in PRODUCTS (a declared link that does not hold); ORDER_LINES has a key of two columns, and SHIPMENTS points at both;
ORDERS.IS_PAID is TRUE/FALSE with a NULL in it; CUSTOMERS.EMAIL looks like personal data."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from fabric_backend.platforms.local import _sqlite_execute
from fabric_backend.schema import Schema

FIX = Path(__file__).resolve().parent / "fixtures" / "ossmig1"
# column: (Snowflake's type, Databricks' type, the landed type)
N, T, B, D, A = ("NUMBER", "INT", "int"), ("TEXT", "STRING", "varchar(50)"), ("BOOLEAN", "BOOLEAN", "bit"), ("DATE", "DATE", "date"), ("NUMBER", "DECIMAL(10,2)", "decimal(10,2)")
TABLES = {
    "CUSTOMERS": ({"CUSTOMER_ID": N, "COUNTRY": T, "EMAIL": T}, [(1, "SE", "a@example.com"), (2, "NO", "b@example.com"), (3, "SE", None)]),
    "ORDERS": ({"ORDER_ID": N, "CUSTOMER_ID": N, "ORDER_DATE": D, "IS_PAID": B, "AMOUNT": A},
               [(10, 1, "2026-01-02", 1, 50), (11, 2, "2026-01-03", 0, 60), (12, 1, "2026-01-04", None, 70)]),
    "ORDER_LINES": ({"ORDER_ID": N, "LINE_NO": N, "PRODUCT_ID": N, "QUANTITY": N}, [(10, 1, 100, 1), (10, 2, 101, 2), (11, 1, 100, 1), (12, 1, 999, 4)]),
    "PRODUCTS": ({"PRODUCT_ID": N, "SKU": T}, [(100, "A-1"), (101, "A-2")]),
    "SHIPMENTS": ({"SHIPMENT_ID": N, "ORDER_ID": N, "LINE_NO": N}, [(1, 10, 1), (2, 10, 2), (3, 11, 1), (4, 11, 1)]),
}
PLATFORM = {"snowflake": ("SALES", str.upper, 0), "databricks": ("sales", str.lower, 1)}


def export(source: str, *files: str) -> dict:
    """The metadata export (tables and columns, no declared key) and the named files of tests/fixtures/ossmig1."""
    schema, case, ty = PLATFORM[source]
    tables = [{"table_schema": schema, "table_name": case(t), "table_type": "BASE TABLE" if ty == 0 else "MANAGED",
               **({"data_source_format": "DELTA"} if ty else {})} for t in TABLES]
    columns = [{"table_schema": schema, "table_name": case(t), "column_name": case(c), "ordinal_position": str(i),
                "data_type": x[ty].split("(")[0], **({"full_data_type": x[ty]} if ty else {}), "is_nullable": "YES"}
               for t, (cols, _) in TABLES.items() for i, (c, x) in enumerate(cols.items(), 1)]
    up = str.upper if ty == 0 else str.lower
    out = {f"{k}.json": json.dumps([{up(a): b for a, b in r.items()} for r in rows]) for k, rows in (("tables", tables), ("columns", columns))}
    return {**out, **{f: (FIX / f).read_text(encoding="utf-8") for f in files}}


def landed(source: str) -> Schema:
    schema, case, _ = PLATFORM[source]
    return Schema.from_information_schema([(schema, case(t), case(c), x[2], i) for t, (cols, _) in TABLES.items()
                                           for i, (c, x) in enumerate(cols.items(), 1)], schema=schema)


def fabric(source: str):
    """(connection, execute) of the landed rows."""
    schema, case, _ = PLATFORM[source]
    con = sqlite3.connect(":memory:", check_same_thread=False)
    con.execute(f"ATTACH DATABASE ':memory:' AS [{schema}]")
    for t, (cols, rows) in TABLES.items():
        con.execute(f"CREATE TABLE [{schema}].[{case(t)}] ({', '.join(f'[{case(c)}]' for c in cols)})")
        con.executemany(f"INSERT INTO [{schema}].[{case(t)}] VALUES ({','.join('?' * len(cols))})", rows)
    return con, _sqlite_execute(con)


def chain(source: str, *files: str) -> dict:
    """migrate.plan_migration with the files in the export and the landed rows counted: the whole answer."""
    from fabric_backend.migrate import plan_migration
    con, execute = fabric(source)
    try:
        return plan_migration(export(source, *files), source, PLATFORM[source][0], fabric_schema=landed(source),
                              fabric_execute=execute, fabric_dialect="sqlite")
    finally:
        con.close()
