"""MLC (docs/SMOOTH/MULTI-SOURCE-WORKLOAD.md, round MLC): four systems in one lakehouse, with the ground truth.

SYNTHETIC DEMO DATA. The rows are fabric_backend/multi_system_demo.py's (made-up companies, `.example` domains). The
ground truth is here, not in the demo tables: which rows of the four customer masters are the same real-world company,
and by what that can be seen in the rows.

`truth()` reads multi_system_demo.world() (the entity behind each row, which the notebook never writes) and gives every
pair of rows from two systems that are the same company, with `why`: the evidence the rows hold for that pair, each
written as the rule that should find it, worked out here in plain Python from the documented normalisations
(cross_match.NORM_WORDS), not from the engine's SQL:

- `M0`, `M1`, `M2` (the key classes): the two rows hold the same customer number or identifier after normalising;
- `M5`, `M6` (review): the same normalised name, the same web domain;
- nothing: the rows are the same company and hold no shared evidence (a recall no rule can reach, said as such).

TRAPS names the planted difficulties and what must happen to each. `install(monkeypatch)` serves the four schemas as one
lakehouse through the same outer seams as tests/fixtures/same_name_schemas.py: the Fabric REST readers, the SQL
endpoint and the tokens; a POST, PATCH, PUT or DELETE fails the test.

Microsoft Dynamics 365, Dataverse, Salesforce, Infor M3 and Oracle E-Business Suite are trademarks of their owners;
Krusgraph is independent.
"""
from __future__ import annotations

import itertools
import json
import re
import sqlite3
import tempfile
import threading
from decimal import Decimal
from pathlib import Path

from fabric_backend import multi_system_demo as demo
from fabric_backend import server
from fabric_backend.dialects import sqlite_sql
from fabric_backend.schema import Schema

WORKSPACE = "msys_demo"
WORKSPACE_ID = "w-msys"
LAKEHOUSE = "company_lh"
SCHEMA = demo.SCHEMA                                   # "d365+sfdc+m3+ebs"
ITEM = {"id": "cccccccc-0000-0000-0000-000000000001", "displayName": LAKEHOUSE, "type": "Lakehouse", "schemas_enabled": True}
WRITES: list = []

# the four customer masters: (schema, table, key columns)
MASTERS = {"d365": ("account", ("accountid",)), "sfdc": ("Account", ("Id",)), "m3": ("OCUSMA", ("CONO", "CUNO")),
           "ebs": ("HZ_CUST_ACCOUNTS", ("CUST_ACCOUNT_ID",))}

# the evidence columns, per rule, as (schema, column getter) pairs; the getter reads a master row (ebs: with its party)
KEY_EVIDENCE = {
    "M2": [("d365", "accountnumber", "m3", "CUNO"), ("sfdc", "AccountNumber", "ebs", "ACCOUNT_NUMBER"),
           ("d365", "accountnumber", "ebs", "ACCOUNT_NUMBER"), ("d365", "accountnumber", "sfdc", "AccountNumber"),
           ("sfdc", "AccountNumber", "m3", "CUNO")],
    "M0": [("sfdc", "M3_Customer_No__c", "m3", "CUNO")],
    "M1": [("d365", "new_vatnumber", "m3", "VRNO"), ("sfdc", "VAT_Number__c", "ebs", "TAX_REFERENCE"),
           ("d365", "new_vatnumber", "sfdc", "VAT_Number__c"), ("d365", "new_vatnumber", "ebs", "TAX_REFERENCE"),
           ("sfdc", "VAT_Number__c", "m3", "VRNO"), ("m3", "VRNO", "ebs", "TAX_REFERENCE")],
}
REVIEW_EVIDENCE = {"M5": {"d365": "name", "sfdc": "Name", "m3": "CUNM", "ebs": "PARTY_NAME"},
                   "M6": {"d365": "websiteurl", "sfdc": "Website", "ebs": "URL"}}

TRAPS = {
    "leading_zeros": "d365 accountnumber and sfdc M3_Customer_No__c with and without M3's leading zeros: found after S1",
    "spaces_and_case": "VAT ids with spaces, dashes and lower case; account numbers with stray spaces: found after ID/S1",
    "orgnr_not_vat": "d365 account 12 holds the organisation number, M3 the VAT id: no rule makes them equal (M1 finds 12 of 13)",
    "group_vat": "M3 customers 40 and 41 share a group VAT id: d365 account 41 finds both, one-to-many, never joined",
    "two_crm_accounts": "d365 holds two accounts each for customers 2 and 5 (a region office): many-to-one, joined on Accept",
    "two_ebs_accounts": "one E-Business Suite party has two customer accounts: the VAT id finds both, never joined by M1",
    "orphan_references": "d365 account 30 and sfdc account 71 hold numbers the ERP does not have: counted, not found",
    "coincidences": "the M3 and E-Business Suite number series overlap: a few equal numbers that are not the same company",
    "look_alike": "Kilo Foods AB (Sweden) and Kilo Foods Ltd (UK) are two companies with one normalised name: M5 review only",
    "prospects_and_orphans": "d365 44-47 and sfdc 80-82 are prospects; M3 company 200 holds customers no one else has",
    "name_only": "sfdc's Nordic key accounts 8 and 9 hold no number or VAT id: only their name and domain tie them",
}

# measured on the seed (tests/test_mlc_cross_match.py asserts every number; docs/MULTI-SYSTEM-DEMO.md quotes them)
EXPECTED_ROWS = {"d365.account": 44, "sfdc.Account": 41, "m3.OCUSMA": 49, "ebs.HZ_CUST_ACCOUNTS": 33}


# ------------------------------------------------------------------------------------------------ the normalisations
def s1(v) -> str | None:
    """S1: trimmed, upper case, leading zeros removed."""
    return None if v is None or not str(v).strip() else str(v).strip().upper().lstrip("0")


def ident(v) -> str | None:
    """ID: trimmed, upper case, spaces, dashes, dots and slashes removed, a leading two-letter prefix removed."""
    if v is None or not str(v).strip():
        return None
    x = re.sub(r"[ \-./]", "", str(v).strip().upper())
    return x[2:] if len(x) >= 2 and x[0].isalpha() and x[1].isalpha() else x


LEGAL = ("ab", "publ", "ltd", "limited", "plc", "oy", "oyj", "as", "asa", "aps", "gmbh", "ag", "inc", "llc", "bv", "nv",
         "sa", "sarl", "srl", "spa", "co", "corp")


def name(v) -> str | None:
    """NAME: lower case, punctuation removed, the legal form removed, spaces removed."""
    if v is None or not str(v).strip():
        return None
    words = re.sub(r"[.,&()'/\-]", " ", str(v).strip().lower()).split()
    return "".join(w for w in words if w not in LEGAL) or None


def domain(v) -> str | None:
    """DOMAIN: lower case; after @; no http://, https://, www.; no path."""
    if v is None or not str(v).strip():
        return None
    x = str(v).strip().lower()
    x = x.split("@", 1)[1] if "@" in x else x
    x = x.replace("https://", "").replace("http://", "")
    x = x[4:] if x.startswith("www.") else x
    return x.split("/", 1)[0] or None


NORMAL = {"M0": s1, "M2": s1, "M1": ident, "M5": name, "M6": domain}


# ------------------------------------------------------------------------------------------------ the truth
def _key(v) -> str:
    return str(int(v)) if isinstance(v, (int, float, Decimal)) and not isinstance(v, bool) else str(v)


def masters() -> dict[str, list[dict]]:
    """{schema: [{key, entity, columns...}]}: each master row with its entity and its columns (ebs: with its party's)."""
    t, w = demo.tables(), demo.world()
    out: dict[str, list[dict]] = {}
    parties = {r[0]: dict(zip(t["ebs"]["HZ_PARTIES"][0], r)) for r in t["ebs"]["HZ_PARTIES"][2]}
    for schema, (table, keys) in MASTERS.items():
        cols, _, rows = t[schema][table]
        rows_out = []
        for r, e in zip(rows, w[schema][table]):
            d = dict(zip(cols, r))
            if schema == "ebs":
                d.update({k: v for k, v in parties[d["PARTY_ID"]].items() if k != "PARTY_ID"})
            rows_out.append({**d, "_key": tuple(_key(d[k]) for k in keys), "_entity": e})
        out[schema] = rows_out
    return out


def truth() -> list[dict]:
    """Every pair of rows from two systems that are the same company: {a: (schema, key), b: (schema, key), entity,
    why: [rules whose evidence the two rows hold]}. Ordered as SCHEMA lists the systems."""
    m = masters()
    order = list(MASTERS)
    out = []
    for sa, sb in itertools.combinations(order, 2):
        for ra in m[sa]:
            for rb in m[sb]:
                if ra["_entity"] is None or ra["_entity"] != rb["_entity"]:
                    continue
                out.append({"a": (sa, ra["_key"]), "b": (sb, rb["_key"]), "entity": ra["_entity"], "why": why(sa, ra, sb, rb)})
    return out


def why(sa: str, ra: dict, sb: str, rb: dict) -> list[str]:
    """The rules whose evidence two rows hold (either orientation of the evidence columns)."""
    out = []
    for rule, pairs in KEY_EVIDENCE.items():
        for x, cx, y, cy in pairs:
            for (s1_, r1, s2_, r2) in ((sa, ra, sb, rb), (sb, rb, sa, ra)):
                if (s1_, s2_) == (x, y) and NORMAL[rule](r1.get(cx)) and NORMAL[rule](r1.get(cx)) == NORMAL[rule](r2.get(cy)):
                    out.append(f"{rule}:{x}.{cx}={y}.{cy}")
    for rule, col in REVIEW_EVIDENCE.items():
        if sa in col and sb in col and NORMAL[rule](ra.get(col[sa])) and NORMAL[rule](ra.get(col[sa])) == NORMAL[rule](rb.get(col[sb])):
            out.append(f"{rule}:{sa}.{col[sa]}={sb}.{col[sb]}")
    return sorted(set(out))


def same(a: tuple, b: tuple) -> bool:
    """Whether two rows ((schema, key), (schema, key)) are the same company."""
    ent = {(s, r["_key"]): r["_entity"] for s, rows in masters().items() for r in rows}
    return ent.get(a) is not None and ent.get(a) == ent.get(b)


def entity_of() -> dict[tuple, int | None]:
    return {(s, r["_key"]): r["_entity"] for s, rows in masters().items() for r in rows}


# ------------------------------------------------------------------------------------------------ the fake Fabric
def once(sql: str) -> str:
    """The same statement with each CTE computed once. SQLite copies a CTE's text into every place that reads it, and the
    check digits' expressions are long: without this the counts take most of a minute and gigabytes."""
    return re.sub(r" AS \((?=\s*SELECT\b)", " AS MATERIALIZED (", sql)


def _column(name: str, kind: str, typed: bool) -> str:
    """A column of the SQLite copy. E2E1: `typed` declares its kind, so a whole number equals its own digits as text, as
    T-SQL's implicit conversion makes it; the older companies' tables keep columns without a type."""
    if not typed:
        return f"[{name}]"
    return f"[{name}] " + ("INTEGER" if kind.startswith(("bigint", "int")) else "NUMERIC" if kind.startswith("decimal") else "TEXT")


class Workspace:
    def __init__(self, products: bool = False, data: dict | None = None):
        self._dir = tempfile.TemporaryDirectory(prefix="mlc_msys_")
        self.folder = Path(self._dir.name)
        self.connections: list[Connection] = []
        self.typed = data is not None
        self.data = data or demo.tables(products=products)  # XDP1: the extended demo; E2E1: another company's tables
        for schema, tables in self.data.items():
            con = sqlite3.connect(self.file(schema))
            for name_, (cols, kinds, rows) in tables.items():
                con.execute(f"CREATE TABLE [{name_}] ({', '.join(_column(c, k, data is not None) for c, k in zip(cols, kinds))})")
                con.executemany(f"INSERT INTO [{name_}] VALUES ({','.join('?' * len(cols))})",
                                [tuple(float(v) if isinstance(v, Decimal) else v for v in r) for r in rows])
            con.commit()
            con.close()

    def file(self, schema: str) -> str:
        return str(self.folder / f"{schema}.db")

    def schemas(self) -> list[dict]:
        return [{"schema": s, "tables": len(t)} for s, t in sorted(self.data.items())]

    def read_schema(self, schema: str) -> Schema:
        exact = next((s for s in self.data if s.lower() == str(schema).lower()), None)
        if exact is None:
            return Schema(schema=schema)
        cols = []
        for name_, (columns, kinds, _) in self.data[exact].items():
            cols += [(exact, name_, c, {"string": "nvarchar", "bigint": "bigint", "date": "date", "bit": "bit"}.get(k, "decimal"), i)
                     for i, (c, k) in enumerate(zip(columns, kinds), 1)]
        return Schema.from_information_schema(cols, [], schema=exact)

    def close(self):
        self._dir.cleanup()


class Connection:
    def __init__(self, ws: Workspace):
        self.lakehouse = LAKEHOUSE
        self._sql = (lambda sql: once(sqlite_sql(sql))) if ws.typed else sqlite_sql
        self.queries: list[str] = []
        self._lock = threading.Lock()
        self._con = sqlite3.connect(":memory:", check_same_thread=False)
        self._con.create_function("PATINDEX", 2, demo._patindex, deterministic=True)
        self._con.create_function("CHARINDEX", 2, demo._charindex, deterministic=True)
        for schema in ws.data:
            self._con.execute(f"ATTACH DATABASE ? AS [{schema}]", (ws.file(schema),))

    def __call__(self, sql: str, *a, **k):
        with self._lock:
            self.queries.append(sql)
            cur = self._con.execute(self._sql(sql))
            names = [d[0] for d in cur.description or []]
            return [dict(zip(names, r)) for r in cur.fetchall()]

    def close(self):
        pass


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


def install(monkeypatch, products: bool = False, data: dict | None = None) -> Workspace:
    """The tools over the fixture. Returns the Workspace (its `connections` keep every query that ran). `products`
    (XDP1): the extended demo, with Dataverse's cases and invoices and Salesforce's cases. `data` (E2E1): {schema: {table: (columns, types,
    rows)}} served instead of the demo (tests/fixtures/one_company.py)."""
    import requests
    ws = Workspace(products, data)

    def get(url, *a, **k):
        if str(url).rstrip("/").endswith(f"/workspaces/{WORKSPACE_ID}/items"):
            return _Response({"value": [{k: v for k, v in ITEM.items() if k != "schemas_enabled"}]})
        if f"/lakehouses/{ITEM['id']}" in str(url) and str(url).rstrip("/").endswith(ITEM["id"]):
            return _Response({**ITEM, "properties": {"defaultSchema": "dbo", "sqlEndpointProperties": {
                "id": "ep-msys", "connectionString": "msys.datawarehouse.fabric.microsoft.com", "provisioningStatus": "Success"}}})
        return _Response()

    def no_write(*a, **k):
        WRITES.append(a[:1])
        raise AssertionError(f"MLC: a write was attempted: {a[:1]}")

    def resolve(workspace, source, headers):
        if str(source).strip() not in (LAKEHOUSE, ITEM["id"]):
            raise LookupError(f"no lakehouse {source!r} in {WORKSPACE}")
        return {**ITEM, "sql_host": "msys.datawarehouse.fabric.microsoft.com",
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
    monkeypatch.setattr(server._fabric.PLATFORM, "read_schema", lambda ex, name_: ws.read_schema(name_))
    return ws
