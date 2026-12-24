"""MLD (docs/SMOOTH/MULTI-SOURCE-WORKLOAD.md, round MLD): links between the schemas of one lakehouse, with the ground
truth, local only. Every row is made up.

Two lakehouses, each one SQLite file per schema ATTACHed under the schema's name on one connection (as
tests/fixtures/same_name_schemas.py), so `[sales].[orders]` is a two-part name and one statement reads two schemas:

**`shop_lh`, schemas `sales+crm+catalog+legacy+ops`.** The synthetic shop of fabric_backend/seed.py split over three
schemas (sales: orders, order_items, audit_log; crm: customers, addresses; catalog: products, categories, with 30
products since round MLE), so the links the engine makes when the shop is one schema and that now cross two schemas are
the truth, plus planted tables:

| Planted | What | Truth |
|---|---|---|
| crm.contacts, sales.tickets | 200 contacts; 403 tickets, 3 of them on contacts 201-203 that do not exist | a link (98.5 % of the values found) |
| ops.plants (declared key `werks`), sales.shipments.werks | the R2 shape: the column has the key's name | a link |
| legacy.customers | an old system's customers, 501-520: `orders.customer_id` answers to it by name too | not a link (0 % found) |
| ops.warehouses, sales.returns.warehouse_id | warehouses 1-3; the returns hold 1-9 | not a link (33 % found) |
| ops.suppliers, sales.returns.supplier_id | the suppliers' key is on two rows for three suppliers | not acceptable: a key that is not unique |
| crm.campaigns, sales.leads.campaign_id | campaigns 1-50; the leads hold 41-100 | not a link (17 % found) |
| ops.regions (text key), crm.addresses.region_id (a number) | the same name, another type | never compared |
| sales.returns.prod_id | an abbreviation of products (an R4 shape), 12 values | a link: rule X4 since round MLE (MLD missed it by design) |
| sales.orders.ship_to_id | the seed's role name for an address (an R5 role shape), 15 values | a link: rule X4 since round MLE |
| MLE: sales.invoices.kund_nr | a Swedish name for the customer (the synonym table), 10 values | a link to crm.customers (X4); not to legacy.customers (0 %) |
| MLE: ops.stock (declared key werks+product_id), sales.shipments.werks+product_id | every column of a composite key (R3 shape) | a link (X4); shipments.product_id and stock.product_id are links by name too |
| MLE: ops.sources (declared key `code`), sales.tickets.code | a bare `code` (a priority A-D) named like the key | not a link: X2 never matches a bare generic name |
| MLE: ops.status, sales.tickets.ticket_status_id | a status 1-4 against states 1-5 (R4 role shape), all found | not a link: 4 values, X4 needs 10 |
| MLE: sales.leads.lead_source_code | letters A-D against sources A-F (R4/R5 shape), all found | not a link: 4 values |
| MLE: crm.employees, ops.employees, sales.leads.emp_id | an abbreviation both employee tables answer to, both hold | not offered: two tables answer |
| MLE: ops.capacity (declared key year+week), sales.leads.year+week | a composite of generic words (R3 shape), all found | not a link: never proposed |
| MLE: sales.leads.cat_id | the synonym `cat` -> category, values 50-59 against categories 1-3 | not a link (0 % found) |

**`sap_lh`, schemas `sd+mm+fi`.** fabric_backend/sap_demo.py's 45 synthetic SAP tables split by area (sales and
distribution, materials management with purchasing, finance with the masters). The truth is the SAP pack's plain key
links in a plan of the 45 tables as one schema that cross the split (computed, `sap_truth()`).

`connect(lakehouse)` gives (combined Schema, execute) for the engine; `install(monkeypatch)` replaces the outer seams
(the Fabric REST readers, the SQL endpoint, the tokens) for the workload API and the MCP tools; a POST, PATCH, PUT or
DELETE fails the test.
"""
from __future__ import annotations

import datetime
import json
import sqlite3
import tempfile
import threading
from pathlib import Path

from fabric_backend import multi_schema, sap_demo, seed, server
from fabric_backend.dialects import sqlite_sql
from fabric_backend.schema import Schema

WORKSPACE = "xlink_demo"
WORKSPACE_ID = "w-xlink"
SHOP, SAP = "shop_lh", "sap_lh"
ITEMS = {SHOP: {"id": "dddddddd-0000-0000-0000-000000000001", "displayName": SHOP, "type": "Lakehouse", "schemas_enabled": True},
         SAP: {"id": "dddddddd-0000-0000-0000-000000000002", "displayName": SAP, "type": "Lakehouse", "schemas_enabled": True}}
SHOP_SCHEMA = "sales+crm+catalog+legacy+ops"
SAP_SCHEMA = "sd+mm+fi"
SHOP_SPLIT = {"sales": ("orders", "order_items", "audit_log"), "crm": ("customers", "addresses"),
              "catalog": ("products", "categories")}
SAP_SPLIT = {
    "sd": ("VBAK", "VBAP", "VBEP", "VBFA", "VBPA", "LIKP", "LIPS", "VBRK", "VBRP", "TVKO", "KONH", "KONP", "PRCD_ELEMENTS",
           "T685", "KNVK"),
    "mm": ("MARA", "MAKT", "EBAN", "EKKO", "EKPO", "EKET", "EKBE", "RBKP", "RSEG", "LFA1", "LFB1", "LFM1", "T024E", "T001W"),
    "fi": ("T001", "T004", "SKA1", "SKB1", "BKPF", "ACDOCA", "KNA1", "KNB1", "TKA01", "CSKS", "CEPC", "BUT000", "BUT020",
           "CVI_CUST_LINK", "ADRC", "ADR6"),
}

# (source table, source columns, target table): the links a person should accept
SHOP_TRUE = {("sales.orders", ("customer_id",), "crm.customers"),
             ("sales.order_items", ("product_id",), "catalog.products"),
             ("sales.audit_log", ("customer_id",), "crm.customers"),
             ("sales.tickets", ("contact_id",), "crm.contacts"),
             ("sales.shipments", ("werks",), "ops.plants"),
             ("sales.shipments", ("product_id",), "catalog.products"),       # MLE's planted stock brings two more by name
             ("ops.stock", ("product_id",), "catalog.products")}
# MLE: true links whose column name does not resemble the target by R1/R2 (rule X4: the R3, R4 and R5 shapes, counted)
SHOP_WEAK_TRUE = {("sales.returns", ("prod_id",), "catalog.products"),               # R4: an abbreviation (prod -> product)
                  ("sales.orders", ("ship_to_id",), "crm.addresses"),                # R5: a role name (ship to -> an address)
                  ("sales.invoices", ("kund_nr",), "crm.customers"),                 # R4: the synonym table (kund -> customer)
                  ("sales.shipments", ("werks", "product_id"), "ops.stock")}         # R3: every column of a composite key
SHOP_ALL_TRUE = SHOP_TRUE | SHOP_WEAK_TRUE
SHOP_BY_DESIGN: dict = {}            # MLD's two misses by design (prod_id, ship_to_id) are rule X4's since round MLE
SHOP_FALSE = {("sales.orders", ("customer_id",), "legacy.customers"), ("sales.returns", ("warehouse_id",), "ops.warehouses"),
              ("sales.returns", ("supplier_id",), "ops.suppliers"), ("sales.leads", ("campaign_id",), "crm.campaigns")}
# MLE: planted look-alikes of the R1/R2 and R3/R4/R5 shapes that must never be offered for Accept
SHOP_WEAK_FALSE = {
    ("sales.tickets", ("code",), "ops.sources"),                # a bare `code` (a priority A-D) named like the key `code`, all found
    ("sales.tickets", ("ticket_status_id",), "ops.status"),     # R4 role shape, a status 1-4 against states 1-5: all found, 4 values
    ("sales.leads", ("lead_source_code",), "ops.sources"),      # R5 code shape, 4 letters all found
    ("sales.leads", ("emp_id",), "crm.employees"),              # R4 synonym shape, two employee tables both hold: ambiguous
    ("sales.leads", ("emp_id",), "ops.employees"),
    ("sales.leads", ("year", "week"), "ops.capacity"),          # R3 shape on a composite of generic words, all found
    ("sales.leads", ("cat_id",), "catalog.categories"),         # R4 synonym shape, 0 % found
    ("sales.invoices", ("kund_nr",), "legacy.customers"),       # R4 synonym shape, the old system's customers: 0 % found
}
SHOP_ALL_FALSE = SHOP_FALSE | SHOP_WEAK_FALSE
SHOP_NOT_SAME_TYPE = {("crm.addresses", ("region_id",), "ops.regions")}


def _iso(v):
    return v.isoformat() if isinstance(v, (datetime.date, datetime.datetime)) else v


def _seed_tables() -> dict[str, tuple[list[str], list[str], list[str], list[tuple]]]:
    """table -> (columns, SQL types, declared key, rows) of the seed shop."""
    data = seed.rows()
    out = {}
    for name, ddl in seed.SCHEMAS.items():
        cols = [c.strip().split()[0] for c in ddl.split(",")]
        kinds = [c.strip().split()[1].upper().replace("STRING", "TEXT").replace("DOUBLE", "REAL") for c in ddl.split(",")]
        out[name] = (cols, kinds, [], [tuple(_iso(v) for v in r) for r in data[name]])
    return out


def shop_tables() -> dict[str, dict[str, tuple]]:
    """schema -> table -> (columns, SQL types, declared key, rows)."""
    s = _seed_tables()
    t: dict[str, dict[str, tuple]] = {p: {n: s[n] for n in names} for p, names in SHOP_SPLIT.items()}
    cols, kinds, key, rows = t["crm"]["addresses"]
    t["crm"]["addresses"] = (cols + ["region_id"], kinds + ["INT"], key, [r + (1 + i % 3,) for i, r in enumerate(rows)])
    t["crm"]["contacts"] = (["contact_id", "email_domain"], ["INT", "TEXT"], [], [(i, f"example{i % 7}.test") for i in range(1, 201)])
    t["crm"]["campaigns"] = (["campaign_id", "title"], ["INT", "TEXT"], [], [(i, f"Campaign {i}") for i in range(1, 51)])
    t["sales"]["tickets"] = (["ticket_id", "contact_id", "opened"], ["INT", "INT", "TEXT"], [],
                             [(i, 1 + (i * 7) % 200, "2026-11-01") for i in range(1, 401)] + [(400 + k, 200 + k, "2026-11-02") for k in (1, 2, 3)])
    t["sales"]["shipments"] = (["shipment_id", "order_id", "werks", "product_id"], ["INT", "INT", "INT", "INT"], [],
                               [(9000 + i, 100 + i % 60, 1000 + i % 4, 1 + i % 20) for i in range(1, 81)])
    t["sales"]["returns"] = (["return_id", "order_id", "prod_id", "warehouse_id", "supplier_id", "qty"],
                             ["INT", "INT", "INT", "INT", "INT", "REAL"], [],
                             [(i, 100 + i % 60, 1 + i % 12, 1 + i % 9, 1 + i % 3, 1.0) for i in range(1, 46)])
    t["sales"]["leads"] = (["lead_id", "campaign_id", "lead_source_code", "emp_id", "cat_id", "year", "week"],
                           ["INT", "INT", "TEXT", "INT", "INT", "INT", "INT"], [],
                           [(i, 41 + i % 60, "ABCD"[i % 4], 1 + i % 30, 50 + i % 10, 2026, 1 + i % 30) for i in range(1, 121)])
    # MLE: the tickets carry a bare `code` (a priority A-D) and a status 1-4; the invoices name the customer in Swedish
    cols, kinds, key, rows = t["sales"]["tickets"]
    t["sales"]["tickets"] = (cols + ["code", "ticket_status_id"], kinds + ["TEXT", "INT"], key,
                             [r + ("ABCD"[r[0] % 4], 1 + r[0] % 4) for r in rows])
    t["sales"]["invoices"] = (["invoice_id", "kund_nr", "amount"], ["INT", "INT", "REAL"], [],
                              [(7000 + i, 1 + i % 10, 10.0 * i) for i in range(1, 41)])
    cols, kinds, key, rows = t["catalog"]["products"]                  # MLE: 30 products, so a weaker name has 10+ values
    t["catalog"]["products"] = (cols, kinds, key, rows + [(i, f"Product {i}", 1 + i % 3, 5.0 + i) for i in range(len(rows) + 1, 31)])
    t["crm"]["employees"] = (["employee_id", "name"], ["INT", "TEXT"], [], [(i, f"Person {i}") for i in range(1, 41)])
    t["legacy"] = {"customers": (["customer_id", "name"], ["INT", "TEXT"], [], [(500 + i, f"Old customer {i}") for i in range(1, 21)])}
    t["ops"] = {
        "plants": (["werks", "city"], ["INT", "TEXT"], ["werks"], [(1000 + i, f"Plant {i}") for i in range(4)]),
        "warehouses": (["warehouse_id", "city"], ["INT", "TEXT"], [], [(1, "North"), (2, "South"), (3, "East")]),
        "suppliers": (["supplier_id", "name"], ["INT", "TEXT"], [], [(1, "Alpha AB"), (1, "Alpha AB (old)"), (2, "Beta AB"), (2, "Beta Oy"),
                                                                     (3, "Gamma AS")]),
        "regions": (["region_id", "name"], ["TEXT", "TEXT"], [], [("N", "North"), ("S", "South"), ("E", "East")]),
        # MLE's planted tables
        "stock": (["werks", "product_id", "on_hand"], ["INT", "INT", "REAL"], ["werks", "product_id"],
                  [(1000 + w, p, 5.0) for w in range(4) for p in range(1, 21)]),
        "sources": (["code", "title"], ["TEXT", "TEXT"], ["code"], [(c, f"Source {c}") for c in "ABCDEF"]),
        "status": (["status_id", "label"], ["INT", "TEXT"], [], [(i, f"State {i}") for i in range(1, 6)]),
        "employees": (["employee_id", "name"], ["INT", "TEXT"], [], [(i, f"Person {i}") for i in range(1, 41)]),
        "capacity": (["year", "week", "hours"], ["INT", "INT", "REAL"], ["year", "week"], [(2026, w, 40.0) for w in range(1, 53)]),
    }
    return t


def sap_tables() -> dict[str, dict[str, tuple]]:
    full = sap_demo.tables(full=True)
    out: dict[str, dict[str, tuple]] = {}
    for part, names in SAP_SPLIT.items():
        out[part] = {}
        for n in names:
            cols, kinds, rows = full[n]
            out[part][n] = (cols, ["TEXT" if k == "string" else "REAL" for k in kinds], [], [tuple(_iso(v) for v in r) for r in rows])
    return out


TABLES = {SHOP: shop_tables, SAP: sap_tables}


def sap_truth() -> set[tuple]:
    """The SAP pack's plain key links in a plan of the 45 tables as one schema that cross the split."""
    from fabric_backend.infer import PACK_RULE, plan
    info = []
    for part, tables in sap_tables().items():
        for name, (cols, kinds, _, _) in tables.items():
            info += [("sap", name, c, "nvarchar" if k == "TEXT" else "decimal", i) for i, (c, k) in enumerate(zip(cols, kinds), 1)]
    p = plan(Schema.from_information_schema(info, schema="sap"))
    where = {n: part for part, names in SAP_SPLIT.items() for n in names}
    return {(f"{where[r.source]}.{r.source}", tuple(r.source_cols), f"{where[r.target]}.{r.target}") for r in p.relationships
            if r.rule == PACK_RULE and where[r.source] != where[r.target]}


class Workspace:
    def __init__(self):
        self._dir = tempfile.TemporaryDirectory(prefix="mld_xlink_")
        self.folder = Path(self._dir.name)
        self.connections: list[Connection] = []
        self.tables = {lh: f() for lh, f in TABLES.items()}
        for lh, schemas in self.tables.items():
            for schema, tables in schemas.items():
                con = sqlite3.connect(self.file(lh, schema))
                for name, (cols, kinds, _, rows) in tables.items():
                    con.execute(f"CREATE TABLE [{name}] ({', '.join(f'[{c}] {k}' for c, k in zip(cols, kinds))})")
                    con.executemany(f"INSERT INTO [{name}] VALUES ({','.join('?' * len(cols))})", rows)
                con.commit()
                con.close()

    def file(self, lakehouse: str, schema: str) -> str:
        return str(self.folder / f"{lakehouse}.{schema}.db")

    def schemas(self, lakehouse: str) -> list[dict]:
        return [{"schema": s, "tables": len(t)} for s, t in sorted(self.tables[lakehouse].items())]

    def read_schema(self, lakehouse: str, schema: str) -> Schema:
        exact = next((s for s in self.tables[lakehouse] if s.lower() == str(schema).lower()), None)
        if exact is None:
            return Schema(schema=schema)
        cols, keys = [], []
        for name, (columns, kinds, pk, _) in self.tables[lakehouse][exact].items():
            cols += [(exact, name, c, {"INT": "int", "REAL": "decimal", "TEXT": "nvarchar"}.get(k, k.lower()), i)
                     for i, (c, k) in enumerate(zip(columns, kinds), 1)]
            keys += [{"table_name": name, "constraint_type": "PRIMARY KEY", "column_name": c, "ordinal_position": i,
                      "constraint_name": f"pk_{name}"} for i, c in enumerate(pk, 1)]
        return Schema.from_information_schema(cols, keys, schema=exact)

    def connect(self, lakehouse: str, schema: str):
        """(combined Schema, execute) over `schema` ("sales+crm") of the lakehouse, for the engine."""
        con = Connection(self, lakehouse)
        self.connections.append(con)
        return multi_schema.read(lambda ex, name: self.read_schema(lakehouse, name), con, schema), con

    def close(self):
        for c in self.connections:
            c.close()
        self._dir.cleanup()


class Connection:
    def __init__(self, ws: Workspace, lakehouse: str):
        self.lakehouse = lakehouse
        self.queries: list[str] = []
        self._lock = threading.Lock()
        self._con = sqlite3.connect(":memory:", check_same_thread=False)
        for schema in ws.tables[lakehouse]:
            self._con.execute(f"ATTACH DATABASE ? AS [{schema}]", (ws.file(lakehouse, schema),))

    def __call__(self, sql: str, *a, **k):
        with self._lock:
            self.queries.append(sql)
            cur = self._con.execute(sqlite_sql(sql))
            names = [d[0] for d in cur.description or []]
            return [dict(zip(names, r)) for r in cur.fetchall()]

    def close(self):
        with self._lock:
            try:
                self._con.close()
            except sqlite3.ProgrammingError:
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


def install(monkeypatch) -> Workspace:
    """The tools over the fixture. Returns the Workspace (its `connections` keep every query that ran)."""
    import requests
    ws = Workspace()
    by_id = {it["id"]: lh for lh, it in ITEMS.items()}

    def lakehouse_of(source) -> str:
        s = str(source).strip()
        if s in ITEMS:
            return s
        if s in by_id:
            return by_id[s]
        raise LookupError(f"no lakehouse {source!r} in {WORKSPACE}")

    def get(url, *a, **k):
        if str(url).rstrip("/").endswith(f"/workspaces/{WORKSPACE_ID}/items"):
            return _Response({"value": [{k: v for k, v in it.items() if k != "schemas_enabled"} for it in ITEMS.values()]})
        for lh, it in ITEMS.items():
            if str(url).rstrip("/").endswith(it["id"]):
                return _Response({**it, "properties": {"defaultSchema": "dbo", "sqlEndpointProperties": {
                    "id": f"ep-{lh}", "connectionString": "xlink.datawarehouse.fabric.microsoft.com", "provisioningStatus": "Success"}}})
        return _Response()

    def no_write(*a, **k):
        raise AssertionError(f"MLD: a write was attempted: {a[:1]}")

    def resolve(workspace, source, headers):
        lh = lakehouse_of(source)
        it = ITEMS[lh]
        return {**it, "sql_host": "xlink.datawarehouse.fabric.microsoft.com",
                "onelake_tables_path": f"https://onelake.dfs.fabric.microsoft.com/{WORKSPACE_ID}/{it['id']}/Tables"}

    def execute_factory(item, token):
        con = Connection(ws, item["displayName"])
        ws.connections.append(con)
        return con

    current = {"lh": SHOP}

    def read_schema(ex, name):
        return ws.read_schema(getattr(ex, "lakehouse", current["lh"]), name)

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
    monkeypatch.setattr(server, "_source_schemas", lambda workspace, source, ctx: ws.schemas(lakehouse_of(source)))
    monkeypatch.setattr(server._fabric.PLATFORM, "read_schema", read_schema)
    return ws
