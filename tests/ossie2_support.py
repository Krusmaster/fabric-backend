"""OSSIE2: a small synthetic shop with links that hold and links that do not, for the tests of ossie_check.py, the
hosted tools and the guided chat. Invented names; SQLite in memory; nothing talks to Fabric."""
from __future__ import annotations

import sqlite3
from pathlib import Path

from fabric_backend.infer import plan as infer_plan
from fabric_backend.schema import Schema
from test_bl19_receipt_notebook import _execute

CONVERTER = Path(__file__).resolve().parents[1] / "contrib" / "ossie-converters" / "fabric-semantic-view" / "src"
TYPES = {
    "customers": {"customer_id": "int", "name": "varchar(50)", "vat_no": "varchar(20)"},
    "orders": {"order_id": "int", "customer_id": "int", "paid": "bit", "amount": "decimal(10,2)", "order_date": "date"},
    "order_lines": {"order_id": "int", "line_no": "int", "product_id": "int", "quantity": "int"},
    "products": {"product_id": "int", "sku": "varchar(20)"},
}
ROWS = """
insert into dbo.customers values (1,'Alpha AB','a'),(2,'Beta AB','b'),(3,'Gamma AB',null);
insert into dbo.orders values (10,1,1,5,'2026-01-01'),(11,2,0,6,'2026-01-02'),(12,9,1,7,'2026-01-03'),(13,null,1,7,'2026-01-03');
insert into dbo.order_lines values (10,1,100,1),(10,2,101,2),(11,1,100,1);
insert into dbo.products values (100,'A'),(101,'A');
"""
# customers of orders: order 12 names customer 9, who is not there, so that declared link does not hold
VIEW = """\
version: 0.2.0.dev0
name: orders
description: Orders and their lines.
datasets:
- name: orders
  source: dbo.orders
- name: customers
  source: dbo.customers
- name: order_lines
  source: dbo.order_lines
relationships:
- name: orders_to_customers
  from: orders
  to: customers
  from_columns:
  - customer_id
  to_columns:
  - customer_id
- name: lines_to_orders
  from: order_lines
  to: orders
  from_columns:
  - order_id
  to_columns:
  - order_id
- name: lines_to_products
  from: order_lines
  to: products
  from_columns:
  - product_id
  to_columns:
  - product_id
metrics:
- name: paid orders
  expression:
    dialects:
    - dialect: DAX
      expression: "COUNT('orders'[paid])"
- name: total amount
  expression:
    dialects:
    - dialect: DAX
      expression: "SUM('orders'[amount])"
"""


def schema(types=None) -> Schema:
    return Schema.from_information_schema([("dbo", t, c, ty, i) for t, cs in (types or TYPES).items()
                                           for i, (c, ty) in enumerate(cs.items(), 1)], schema="dbo")


def database():
    con = sqlite3.connect(":memory:", check_same_thread=False)
    con.execute("ATTACH DATABASE ':memory:' AS dbo")
    for t, cs in TYPES.items():
        con.execute(f"CREATE TABLE dbo.{t} ({', '.join(cs)})")
    con.executescript(ROWS)
    return con


def source():
    """(plan, execute) on the synthetic rows; execute.sql lists what was sent."""
    run, sent = _execute(database()), []

    def execute(sql):
        sent.append(sql)
        return run(sql)
    execute.sql = sent
    return infer_plan(schema()), execute


def by(rows, key: str) -> dict:
    return {r[key]: r for r in rows}
