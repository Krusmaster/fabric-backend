"""A Snowflake account answered from memory, for tests/test_plat1_snowflake.py: the SQL API v2 backed by SQLite with
the shop seed, INFORMATION_SCHEMA.COLUMNS and the SHOW PRIMARY KEYS / SHOW IMPORTED KEYS output as rows.

What it imitates of Snowflake (docs/SNOWFLAKE.md cites the pages): every value is a JSON string typed by
resultSetMetaData.rowType (FIXED with a scale, REAL, TEXT, BOOLEAN, DATE as days since 1970); an unquoted alias comes
back in upper case; a slow statement answers 202 with a statementHandle and statementStatusUrl and is polled; a large
result comes in partitions read with ?partition=n; an error answers 422 with code and message.

Snowflake SQL runs on SQLite after one translation: the database part of a three-part name is dropped (SQLite attaches
one database per schema). Double-quoted names, COUNT, LIMIT and CASE SQLite reads as they are.
"""
from __future__ import annotations

import datetime as _dt
import json
import re
import sqlite3
from urllib.parse import parse_qs, urlsplit

from fabric_backend import seed

ACCOUNT = "myorg-myaccount"
HOST = f"https://{ACCOUNT}.snowflakecomputing.com"
DATABASE = "ANALYTICS"
WAREHOUSE = "KRUSGRAPH_WH"
TOKEN = "test-only"

# INFORMATION_SCHEMA.COLUMNS spelling of the seed's types: (DATA_TYPE, NUMERIC_PRECISION, NUMERIC_SCALE)
TYPES = {"INT": ("NUMBER", 38, 0), "STRING": ("TEXT", None, None), "DATE": ("DATE", None, None), "DOUBLE": ("FLOAT", None, None),
         "TIMESTAMP": ("TIMESTAMP_NTZ", None, None)}


def columns_rows(schema: str = "shop") -> list[dict]:
    out = []
    for t, spec in seed.SCHEMAS.items():
        for i, col in enumerate(spec.split(", "), 1):
            name, typ = col.split()
            dt, p, s = TYPES[typ]
            out.append({"TABLE_SCHEMA": schema, "TABLE_NAME": t, "COLUMN_NAME": name, "DATA_TYPE": dt, "NUMERIC_PRECISION": p,
                        "NUMERIC_SCALE": s, "ORDINAL_POSITION": i, "IS_NULLABLE": "YES"})
    return out


# SHOW PRIMARY KEYS output columns, as the SHOW PRIMARY KEYS reference page lists them. SHOW IMPORTED KEYS has no
# reference page; its columns are those Snowflake's drivers read for getImportedKeys (docs/SNOWFLAKE.md, Uncertainties).
def pk(table: str, cols: list[str], schema: str = "shop") -> list[dict]:
    return [{"database_name": DATABASE, "schema_name": schema, "table_name": table, "column_name": c, "key_sequence": i,
             "constraint_name": f"PK_{table}", "comment": None} for i, c in enumerate(cols, 1)]


def fk(table: str, cols: list[str], ref: str, ref_cols: list[str], schema: str = "shop", ref_schema: str = "shop",
       ref_database: str = DATABASE) -> list[dict]:
    return [{"pk_database_name": ref_database, "pk_schema_name": ref_schema, "pk_table_name": ref, "pk_column_name": rc,
             "fk_database_name": DATABASE, "fk_schema_name": schema, "fk_table_name": table, "fk_column_name": c, "key_sequence": i,
             "fk_name": f"FK_{table}_{'_'.join(cols)}", "pk_name": f"PK_{ref}", "rely": "false"}
            for i, (c, rc) in enumerate(zip(cols, ref_cols), 1)]


class Response:
    def __init__(self, status: int = 200, body=None, content: bytes | None = None):
        self.status_code, self._body = status, body
        self.text = json.dumps(body) if body is not None else ""
        self.content = content if content is not None else self.text.encode()

    def json(self):
        if self._body is None:
            raise ValueError("not JSON")
        return self._body


def _row_type(name: str, values: list) -> dict:
    v = next((x for x in values if x is not None), "")
    if isinstance(v, bool):
        return {"name": name, "type": "boolean"}
    if isinstance(v, int):
        return {"name": name, "type": "fixed", "precision": 38, "scale": 0}
    if isinstance(v, float):
        return {"name": name, "type": "real"}
    if isinstance(v, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
        return {"name": name, "type": "date"}
    return {"name": name, "type": "text"}


def _encode(v, rt: dict):
    if v is None:
        return None
    if rt["type"] == "date":
        return str((_dt.date.fromisoformat(v) - _dt.date(1970, 1, 1)).days)
    if rt["type"] == "boolean":
        return "true" if v else "false"
    return str(v)


def snowflake_names(sql: str, names: list[str]) -> list[str]:
    """An unquoted alias comes back in upper case, as Snowflake stores it."""
    unquoted = {a.lower() for a in re.findall(r"\bAS\s+([A-Za-z_][A-Za-z0-9_]*)\b", sql, re.I)}
    return [n.upper() if n.lower() in unquoted else n for n in names]


class FakeSnowflake:
    """requests.get/post for the SQL API routes. `columns`, `primary` and `imported` are the metadata rows; other SQL
    runs on the SQLite shop. `pending` makes every statement answer 202 that many polls first; `partition` splits a
    result into partitions of that many rows; `fail` maps a statement to (status, body)."""

    def __init__(self, columns=None, primary=None, imported=None, pending: int = 0, partition: int | None = None,
                 still_running: int = 202, gzipped: bool = False):
        self.columns = columns if columns is not None else columns_rows()
        self.primary, self.imported = primary or [], imported or []
        self.pending, self.partition = pending, partition
        self.still_running, self.gzipped = still_running, gzipped
        self.statements: list[str] = []
        self.bodies: list[dict] = []
        self.headers: list[dict] = []
        self.calls: list[tuple[str, str]] = []
        self.ddl: list[str] = []
        self.fail: dict[str, tuple[int, dict]] = {}
        self._handles: dict[str, dict] = {}
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        for s in ("shop", "krusgraph"):
            self.db.execute(f"ATTACH DATABASE ':memory:' AS {s}")
        for name, spec in seed.SCHEMAS.items():
            cols = [c.split()[0] for c in spec.split(", ")]
            self.db.execute(f'CREATE TABLE shop."{name}" ({", ".join(chr(34) + c + chr(34) for c in cols)})')
            self.db.executemany(f'INSERT INTO shop."{name}" VALUES ({",".join("?" * len(cols))})',
                                [tuple(v.isoformat() if isinstance(v, (_dt.date, _dt.datetime)) else v for v in r)
                                 for r in seed.rows().get(name, [])])

    def _rows(self, sql: str) -> tuple[list[str], list[tuple]]:
        if "INFORMATION_SCHEMA.COLUMNS" in sql:
            schema = re.search(r"UPPER\('([^']*)'\)", sql).group(1)
            names = ["TABLE_SCHEMA", "TABLE_NAME", "COLUMN_NAME", "DATA_TYPE", "NUMERIC_PRECISION", "NUMERIC_SCALE", "ORDINAL_POSITION", "IS_NULLABLE"]
            rows = [r for r in self.columns if r["TABLE_SCHEMA"].upper() == schema.upper()]
            return names, [tuple(r[n] for n in names) for r in rows]
        if sql.startswith("SHOW PRIMARY KEYS"):
            names = ["created_on", "database_name", "schema_name", "table_name", "column_name", "key_sequence", "constraint_name", "rely", "comment"]
            return names, [tuple(r.get(n) for n in names) for r in self.primary]
        if sql.startswith("SHOW IMPORTED KEYS"):
            names = ["created_on", "pk_database_name", "pk_schema_name", "pk_table_name", "pk_column_name", "fk_database_name",
                     "fk_schema_name", "fk_table_name", "fk_column_name", "key_sequence", "update_rule", "delete_rule", "fk_name",
                     "pk_name", "deferrability", "rely", "comment"]
            return names, [tuple(r.get(n) for n in names) for r in self.imported]
        if re.match(r"\s*(ALTER|CREATE|DROP|CALL)\b", sql, re.I):
            self.ddl.append(sql)
            return ["status"], [("ok",)]
        cur = self.db.execute(sql.replace(f'"{DATABASE}".', ""))
        return ([d[0] for d in cur.description] if cur.description else []), cur.fetchall()

    def _result(self, handle: str, sql: str) -> dict:
        names, rows = self._rows(sql)
        if names and not names[0].startswith(("TABLE_", "created_on")) and not sql.startswith("SHOW"):
            names = snowflake_names(sql, names)
        row_type = [_row_type(n, [r[i] for r in rows]) for i, n in enumerate(names)]
        data = [[_encode(v, rt) for v, rt in zip(r, row_type)] for r in rows]
        size = self.partition or max(len(data), 1)
        parts = [data[i:i + size] for i in range(0, len(data), size)] or [[]]
        self._handles[handle]["parts"] = parts
        return {"resultSetMetaData": {"numRows": len(data), "format": "jsonv2", "rowType": row_type,
                                      "partitionInfo": [{"rowCount": len(p)} for p in parts]},
                "data": parts[0], "code": "090001", "statementHandle": handle, "sqlState": "00000",
                "message": "Statement executed successfully.", "statementStatusUrl": f"/api/v2/statements/{handle}"}

    def _answer(self, handle: str) -> Response:
        st = self._handles[handle]
        if st["polls"] > 0:
            st["polls"] -= 1
            return Response(self.still_running, {"code": "333334", "message": "Asynchronous execution in progress.", "statementHandle": handle,
                                  "statementStatusUrl": f"/api/v2/statements/{handle}"})
        if st["sql"] in self.fail:
            status, body = self.fail[st["sql"]]
            return Response(status, {**body, "statementHandle": handle})
        return Response(200, self._result(handle, st["sql"]))

    def _route(self, method: str, url: str, body=None, params=None, headers=None) -> Response:
        parts = urlsplit(url)
        path = parts.path
        self.calls.append((method, path))
        self.headers.append(dict(headers or {}))
        assert url.startswith(HOST), url
        if method == "POST" and path == "/api/v2/statements":
            self.statements.append(body["statement"])
            self.bodies.append(body)
            handle = f"01b-{len(self.statements)}"
            self._handles[handle] = {"sql": body["statement"], "polls": self.pending}
            return self._answer(handle)
        m = re.match(r"^/api/v2/statements/([^/]+)(/cancel)?$", path)
        if m and m.group(2):
            return Response(200, {"code": "000604", "message": "Statement cancelled."})
        if m and method == "GET":
            handle = m.group(1)
            q = dict(params or {})
            q.update({k: v[0] for k, v in parse_qs(parts.query).items()})
            if "partition" in q:
                rows = self._handles[handle]["parts"][int(q["partition"])]
                if self.gzipped:                     # "Handling responses": a further partition is gzip-compressed JSON
                    import gzip
                    return Response(200, None, gzip.compress(json.dumps(rows).encode()))
                return Response(200, {"data": rows})
            return self._answer(handle)
        return Response(404, {"code": "390404", "message": f"no route {method} {path}"})

    def get(self, url, headers=None, params=None, timeout=None, **kw):
        assert headers and headers.get("Authorization") == f"Bearer {TOKEN}"
        return self._route("GET", url, params=params, headers=headers)

    def post(self, url, headers=None, json=None, params=None, timeout=None, **kw):
        assert headers and headers.get("Authorization") == f"Bearer {TOKEN}"
        return self._route("POST", url, json, params, headers=headers)
