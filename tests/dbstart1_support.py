"""DBSTART1: shared data for tests/test_dbstart1_*.py. Everything is invented (Alpha AB). The landed side is an in-memory
SQLite database with the schema of tests/fixtures/dbpath1/count16.sql, in the way migrate/demo.py stands in for Fabric."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

FIX = Path(__file__).parent / "fixtures"
POSTGRES = (FIX / "dbpath1" / "count16.json").read_text(encoding="utf-8")
COUNTS = (FIX / "dbpath1" / "counts16.txt").read_text(encoding="utf-8")
SQLSERVER = (FIX / "dbexp1" / "sqlserver2022.json").read_text(encoding="utf-8")
DBRUN3 = FIX / "dbrun3"                 # SQL Server 2022: exports and what the counting script printed there
SWITCHES = {"KRUSGRAPH_OUTSIDE_FABRIC": "1", "KRUSGRAPH_DB_EXPORT": "1", "KRUSGRAPH_MIGRATION_TOOLS": "1"}
MARKUP = '<img src=x onerror="window.pwned=1">'

TABLES = {
    "customers": (["customer_id", "name", "country"], [(i, f"Customer {i}", "SE") for i in range(1, 101)]),
    "orders": (["order_id", "customer_id", "ordered_on"],
               [(i, None if i <= 20 else 9000 + i if i <= 27 else 1 + i % 100, "2026-01-01") for i in range(1, 521)]),
    "order_lines": (["order_id", "line_no", "amount", "tags"], [(i, n, 100 * n, "a") for i in range(1, 501) for n in (1, 2, 3)]),
    "shipments": (["shipment_id", "order_id", "line_no"], [(i, i, 1 + i % 3) for i in range(1, 201)]),
    "payments": (["payment_id", "order_id", "amount"], [(i, i, 10) for i in range(1, 301)]),
    "suppliers": (["supplier_code", "name"], [(f"S-{i}", f"Supplier {i}") for i in range(1, 41)]),
    "employees": (["employee_id", "manager_id"], [(i, i // 2 or None) for i in range(1, 61)]),
}                                              # "Kund's Rader", notes and secrets did not land
NOT_LANDED = ["kund's rader", "notes", "secrets"]


def landed():
    """(schema, execute) of the landed tables."""
    from fabric_backend.platforms.local import _sqlite_execute
    from fabric_backend.schema import Schema
    con = sqlite3.connect(":memory:", check_same_thread=False)
    con.execute("ATTACH DATABASE ':memory:' AS [dbo]")
    rows = []
    for t, (cols, data) in TABLES.items():
        con.execute(f"CREATE TABLE [dbo].[{t}] ({', '.join(f'[{c}]' for c in cols)})")
        con.executemany(f"INSERT INTO [dbo].[{t}] VALUES ({','.join('?' * len(cols))})", data)
        rows += [("dbo", t, c, "varchar" if c in ("name", "country", "tags", "supplier_code") else "bigint", i + 1)
                 for i, c in enumerate(cols)]
    return Schema.from_information_schema(rows, schema="dbo"), _sqlite_execute(con)


def with_markup() -> str:
    """The PostgreSQL export with a table, a column, a schema and a database whose names are markup."""
    d = json.loads(POSTGRES)
    d["database"] = MARKUP
    for r in d["tables"] + d["columns"] + d["constraints"]:
        r["table_schema"] = MARKUP
        for k in ("table_name", "ref_table", "ref_table_name"):
            if r.get(k) == "suppliers":
                r[k] = MARKUP
        if "ref_schema" in r and r["ref_schema"]:
            r["ref_schema"] = MARKUP
        if r.get("column_name") == "name":
            r["column_name"] = MARKUP
    return json.dumps(d)
