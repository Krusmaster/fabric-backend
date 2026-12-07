"""MLA (docs/SMOOTH/MULTI-SOURCE-WORKLOAD.md, round MLA): one schema-enabled lakehouse whose two schemas hold tables of
the same name, local only. Every row is made up.

`twin_lh` has two schemas:

| Schema | Tables |
|---|---|
| web | Customer, Orders (-> web.Customer), Product |
| store | Customer, Orders (-> store.Customer, store.Store), Store |

So a plan over `web+store` has `web.Customer` and `store.Customer`, `web.Orders` and `store.Orders`: every output built
over it needs two distinct, stable names for each pair (silver, gold, the model, the ontology, the agent). The links are
declared foreign keys inside each schema; nothing points across the two.

How it is built: as tests/fixtures/multi_lakehouse.py, one SQLite file per schema, ATTACHed under the schema's name on
one connection, so `[web].[Customer]` is a two-part name. `install(monkeypatch)` replaces the same outer seams (the
Fabric REST readers, the SQL endpoint, the tokens); a POST, PATCH, PUT or DELETE fails the test.
"""
from __future__ import annotations

import json
import sqlite3
import tempfile
import threading
from pathlib import Path

from fabric_backend import server
from fabric_backend.dialects import sqlite_sql
from fabric_backend.schema import Schema

WORKSPACE = "twin_demo"
WORKSPACE_ID = "w-twin"
LAKEHOUSE = "twin_lh"
ITEM = {"id": "bbbbbbbb-0000-0000-0000-000000000001", "displayName": LAKEHOUSE, "type": "Lakehouse", "schemas_enabled": True}

# schema -> table -> (columns, kinds, primary key, foreign keys [(columns, target, target columns)], rows)
TABLES: dict[str, dict[str, tuple]] = {
    "web": {
        "Customer": (["CustomerId", "Segment"], ["int", "nvarchar"], ["CustomerId"], [],
                     [(1, "retail"), (2, "retail"), (3, "trade")]),
        "Product": (["ProductId", "Title"], ["int", "nvarchar"], ["ProductId"], [],
                    [(10, "Lamp"), (11, "Chair")]),
        "Orders": (["OrderId", "CustomerId", "ProductId", "Amount"], ["int", "int", "int", "decimal"], ["OrderId"],
                   [(["CustomerId"], "Customer", ["CustomerId"]), (["ProductId"], "Product", ["ProductId"])],
                   [(100, 1, 10, 12.5), (101, 2, 11, 40.0), (102, 1, 11, 40.0), (103, 3, 10, 12.5)]),
    },
    "store": {
        "Customer": (["CustomerId", "Region"], ["int", "nvarchar"], ["CustomerId"], [],
                     [(1, "north"), (2, "south")]),
        "Store": (["StoreId", "City"], ["int", "nvarchar"], ["StoreId"], [],
                  [(7, "Alpha"), (8, "Beta")]),
        "Orders": (["OrderId", "CustomerId", "StoreId", "Amount"], ["int", "int", "int", "decimal"], ["OrderId"],
                   [(["CustomerId"], "Customer", ["CustomerId"]), (["StoreId"], "Store", ["StoreId"])],
                   [(500, 1, 7, 9.0), (501, 2, 8, 3.5), (502, 2, 7, 3.5)]),
    },
}
SCHEMA = "web+store"
SAME = ["Customer", "Orders"]                       # the table names both schemas hold
WRITES: list = []


class Workspace:
    def __init__(self):
        self._dir = tempfile.TemporaryDirectory(prefix="mla_twin_")
        self.folder = Path(self._dir.name)
        self.connections: list[Connection] = []
        for schema, tables in TABLES.items():
            con = sqlite3.connect(self.file(schema))
            for name, (cols, _, _, _, rows) in tables.items():
                con.execute(f"CREATE TABLE [{name}] ({', '.join(f'[{c}]' for c in cols)})")
                con.executemany(f"INSERT INTO [{name}] VALUES ({','.join('?' * len(cols))})", rows)
            con.commit()
            con.close()

    def file(self, schema: str) -> str:
        return str(self.folder / f"{schema}.db")

    def schemas(self) -> list[dict]:
        return [{"schema": s, "tables": len(t)} for s, t in sorted(TABLES.items())]

    def read_schema(self, schema: str) -> Schema:
        exact = next((s for s in TABLES if s.lower() == str(schema).lower()), None)
        if exact is None:
            return Schema(schema=schema)
        cols, keys = [], []
        for name, (columns, kinds, pk, fks, _) in TABLES[exact].items():
            cols += [(exact, name, c, k, i) for i, (c, k) in enumerate(zip(columns, kinds), 1)]
            keys += [{"table_name": name, "constraint_type": "PRIMARY KEY", "column_name": c, "ordinal_position": i,
                      "constraint_name": f"pk_{name}"} for i, c in enumerate(pk, 1)]
            for n, (fc, target, tc) in enumerate(fks):
                keys += [{"table_name": name, "constraint_type": "FOREIGN KEY", "column_name": a, "ordinal_position": i,
                          "constraint_name": f"fk_{name}_{n}", "ref_table": target, "ref_column": b, "ref_schema": exact}
                         for i, (a, b) in enumerate(zip(fc, tc), 1)]
        return Schema.from_information_schema(cols, keys, schema=exact)

    def close(self):
        self._dir.cleanup()


class Connection:
    def __init__(self, ws: Workspace):
        self.lakehouse = LAKEHOUSE
        self.queries: list[str] = []
        self._lock = threading.Lock()
        self._con = sqlite3.connect(":memory:", check_same_thread=False)
        for schema in TABLES:
            self._con.execute(f"ATTACH DATABASE ? AS [{schema}]", (ws.file(schema),))

    def __call__(self, sql: str, *a, **k):
        with self._lock:
            self.queries.append(sql)
            cur = self._con.execute(sqlite_sql(sql))
            names = [d[0] for d in cur.description or []]
            return [dict(zip(names, r)) for r in cur.fetchall()]

    def close(self):
        with self._lock:
            self._con.close()


class _Response:
    ok, headers, status_code = True, {}, 200

    def __init__(self, body=None):
        self._body = body if body is not None else {"value": []}
        self.text = json.dumps(self._body)
        self.content = self.text.encode()

    def json(self):
        return self._body

    def raise_for_status(self):
        return None


def install(monkeypatch) -> Workspace:
    """The tools over the fixture. Returns the Workspace (its `connections` keep every query that ran)."""
    import requests
    ws = Workspace()

    def get(url, *a, **k):
        if str(url).rstrip("/").endswith(f"/workspaces/{WORKSPACE_ID}/items"):
            return _Response({"value": [{k: v for k, v in ITEM.items() if k != "schemas_enabled"}]})
        if f"/lakehouses/{ITEM['id']}" in str(url) and str(url).rstrip("/").endswith(ITEM["id"]):
            return _Response({**ITEM, "properties": {"defaultSchema": "dbo", "sqlEndpointProperties": {
                "id": "ep-twin", "connectionString": "twin.datawarehouse.fabric.microsoft.com", "provisioningStatus": "Success"}}})
        return _Response()

    def no_write(*a, **k):
        WRITES.append(a[:1])
        raise AssertionError(f"MLA: a write was attempted: {a[:1]}")

    def resolve(workspace, source, headers):
        if str(source).strip() not in (LAKEHOUSE, ITEM["id"]):
            raise LookupError(f"no lakehouse {source!r} in {WORKSPACE}")
        return {**ITEM, "sql_host": "twin.datawarehouse.fabric.microsoft.com",
                "onelake_tables_path": f"https://onelake.dfs.fabric.microsoft.com/{WORKSPACE_ID}/{ITEM['id']}/Tables"}

    def execute_factory(item, token):
        con = Connection(ws)
        ws.connections.append(con)
        return con

    WRITES.clear()
    monkeypatch.setattr(requests, "get", get)
    for verb in ("post", "patch", "put", "delete"):
        monkeypatch.setattr(requests, verb, no_write)
    monkeypatch.setattr(server.auth, "fabric", lambda ctx: "fabric-token")
    monkeypatch.setattr(server.auth, "sql", lambda ctx: "sql-token")
    monkeypatch.setattr(server, "limiter", None)
    monkeypatch.setattr(server, "_workspaces", lambda headers: [{"id": WORKSPACE_ID, "name": WORKSPACE, "capacity_id": "cap-1"}])
    monkeypatch.setattr(server, "_workspace_id", lambda workspace, headers: WORKSPACE_ID)
    monkeypatch.setattr(server, "_resolve_source", resolve)
    monkeypatch.setattr(server, "_execute_factory", execute_factory)
    monkeypatch.setattr(server, "_item_names", lambda workspace, ctx: [])
    monkeypatch.setattr(server, "_source_schemas", lambda workspace, source, ctx: ws.schemas())
    monkeypatch.setattr(server._fabric.PLATFORM, "read_schema", lambda ex, name: ws.read_schema(name))
    return ws
