"""LS1 (B-12, C-14): the synthetic shop (fabric_backend/seed.py) in a lakehouse created WITHOUT schemas, and its twin
created with schemas, both local only. Every row is made up.

A lakehouse without schemas keeps its Delta tables directly under `Tables/` (no schema folder). Its SQL analytics
endpoint shows them in the default schema `dbo`; Spark sees them in the lakehouse's own database (`orders`, not
`dbo.orders`); and a Direct Lake table's partition has no `schemaName`. Fabric's REST answer for such a lakehouse has
no `properties.defaultSchema` ("returned only for schema enabled lakehouse"). docs/LAKEHOUSE-SCHEMAS.md lists what
Krusgraph relies on and what is not verified against a live tenant.

`install(monkeypatch, schemas=False)` replaces only the outer seams, as tests/wb15_fake.py does: the Fabric REST GETs
(the workspace's item list and the lakehouse itself, so the product's own resolve_source decides whether the lakehouse
has schemas), the SQL endpoint (SQLite with the shop's rows in `dbo`, INFORMATION_SCHEMA answered from the same tables)
and the two tokens. A POST, PATCH, PUT or DELETE to any address fails the test. `schemas=True` is the twin: the same
rows in `dbo` of a lakehouse created with schemas (`properties.defaultSchema` = "dbo").
"""
from __future__ import annotations

import datetime
import json
import re
import sqlite3
import threading

from fabric_backend import seed, server
from fabric_backend.dialects import sqlite_sql

WORKSPACE = "shop_ws"
WORKSPACE_ID = "aaaaaaaa-0000-0000-0000-0000000000b0"
LAKEHOUSE = "shop_flat_lh"
LAKEHOUSE_ID = "aaaaaaaa-0000-0000-0000-0000000000b1"
ENDPOINT_ID = "aaaaaaaa-0000-0000-0000-0000000000b2"
SQL_HOST = "shopflat.datawarehouse.fabric.microsoft.com"
SCHEMA = "dbo"                                   # the only schema the SQL endpoint shows for a lakehouse without schemas
WRITES: list = []
_TYPES = {"INT": "int", "STRING": "varchar", "DOUBLE": "float", "DATE": "date", "TIMESTAMP": "datetime2"}


def lakehouse(schemas: bool) -> dict:
    """Get Lakehouse as Fabric answers it (lakehouse/definitions.json): defaultSchema only on one created with schemas."""
    props = {"oneLakeTablesPath": f"https://onelake.dfs.fabric.microsoft.com/{WORKSPACE_ID}/{LAKEHOUSE_ID}/Tables",
             "oneLakeFilesPath": f"https://onelake.dfs.fabric.microsoft.com/{WORKSPACE_ID}/{LAKEHOUSE_ID}/Files",
             "sqlEndpointProperties": {"id": ENDPOINT_ID, "connectionString": SQL_HOST, "provisioningStatus": "Success"}}
    if schemas:
        props["defaultSchema"] = SCHEMA
    return {"id": LAKEHOUSE_ID, "type": "Lakehouse", "displayName": LAKEHOUSE, "workspaceId": WORKSPACE_ID, "properties": props}


def database():
    """execute(sql) over the shop's rows in `dbo` of an in-memory SQLite database, speaking the engine's T-SQL."""
    con = sqlite3.connect(":memory:", check_same_thread=False)
    lock = threading.Lock()
    con.execute(f"ATTACH DATABASE ':memory:' AS {SCHEMA}")
    columns = []
    for name, ddl in seed.SCHEMAS.items():
        cols = [c.split() for c in ddl.split(", ")]
        con.execute(f"CREATE TABLE {SCHEMA}.[{name}] ({', '.join(f'[{c}]' for c, _ in cols)})")
        data = [tuple(v.isoformat() if isinstance(v, (datetime.date, datetime.datetime)) else v for v in r)
                for r in seed.rows()[name]]
        con.executemany(f"INSERT INTO {SCHEMA}.[{name}] VALUES ({','.join('?' * len(cols))})", data)
        columns += [{"TABLE_SCHEMA": SCHEMA, "TABLE_NAME": name, "COLUMN_NAME": c, "DATA_TYPE": _TYPES[t],
                     "ORDINAL_POSITION": i} for i, (c, t) in enumerate(cols, 1)]
    queries: list[str] = []

    def execute(sql: str):
        queries.append(sql)
        if "INFORMATION_SCHEMA.TABLE_CONSTRAINTS" in sql:            # a lakehouse's endpoint declares no keys
            raise RuntimeError("Invalid object name 'INFORMATION_SCHEMA.TABLE_CONSTRAINTS'")
        if "INFORMATION_SCHEMA.TABLES" in sql and "GROUP BY TABLE_SCHEMA" in sql:
            return [{"TABLE_SCHEMA": SCHEMA, "TABLE_COUNT": len(seed.SCHEMAS)}]
        if "INFORMATION_SCHEMA.COLUMNS" in sql:
            m = re.search(r"UPPER\('([^']*)'\)", sql)
            want = (m.group(1) if m else SCHEMA).replace("''", "'").upper()
            return [dict(c) for c in columns if c["TABLE_SCHEMA"].upper() == want]
        with lock:
            cur = con.execute(sqlite_sql(sql))
            names = [d[0] for d in cur.description]
            return [dict(zip(names, r)) for r in cur.fetchall()]
    execute.queries = queries
    return execute


class _Response:
    ok, headers = True, {}

    def __init__(self, body=None, status: int = 200):
        self._body = body if body is not None else {"value": []}
        self.status_code = status
        self.text = json.dumps(self._body)
        self.content = self.text.encode()

    def json(self):
        return self._body

    def raise_for_status(self):
        if self.status_code >= 400:
            import requests
            raise requests.HTTPError(str(self.status_code), response=self)


def install(monkeypatch, schemas: bool = False):
    """The fake seams; returns the SQL endpoint's execute (its `queries` lists every statement sent)."""
    import importlib

    import requests
    deploy = importlib.import_module("fabric_backend.deploy")
    body = lakehouse(schemas)
    execute = database()
    WRITES.clear()

    def get(url, *a, **k):
        u = str(url).split("?")[0].rstrip("/")
        if u.endswith(f"/workspaces/{WORKSPACE_ID}/items"):
            return _Response({"value": [{"id": LAKEHOUSE_ID, "type": "Lakehouse", "displayName": LAKEHOUSE},
                                        {"id": ENDPOINT_ID, "type": "SQLEndpoint", "displayName": LAKEHOUSE}]})
        if u.endswith(f"/lakehouses/{LAKEHOUSE_ID}"):
            return _Response(body)
        if "/lakehouses/" in u or "/warehouses/" in u or "/sqlDatabases/" in u or "/mirrored" in u or "/snowflake" in u:
            return _Response({}, 404)
        return _Response()

    def no_write(*a, **k):
        WRITES.append(a[:1])
        raise AssertionError(f"LS1: a write was attempted: {a[:1]}")
    monkeypatch.setattr(requests, "get", get)
    for verb in ("post", "patch", "put", "delete"):
        monkeypatch.setattr(requests, verb, no_write)
    monkeypatch.setattr(deploy.time, "sleep", lambda s: None)
    monkeypatch.setattr(server.auth, "fabric", lambda ctx: "fabric-token")
    monkeypatch.setattr(server.auth, "sql", lambda ctx: "sql-token")
    monkeypatch.setattr(server, "limiter", None)
    monkeypatch.setattr(server, "_workspaces", lambda headers: [{"id": WORKSPACE_ID, "name": WORKSPACE, "capacity_id": "cap-1"}])
    monkeypatch.setattr(server, "_execute_factory", lambda item, token: execute)
    return execute
