"""From the source's metadata to a migration plan for Microsoft Fabric (round MG1).

For every table and view of the exported schema: the Fabric target (a Lakehouse Delta table or a Warehouse table),
how it can land (what Microsoft's documentation says Fabric offers for that kind of object today, with the page and its
date), the columns whose type does not carry over plainly, and for a view its SQL against Fabric T-SQL (sqlrules.py).
Then the model: the keys and links the source declares become candidates with the rule "Snowflake metadata" or
"Databricks metadata" (provenance "declared by metadata (...)"), the plan is made with them first (infer.plan, the same
way csn.py does for SAP CSN), and validate_plan / the before-and-after comparison count them in the rows.

Every rule below is a fixed lookup; nothing is inferred by a model. What a page says is quoted short and dated; where
no page was read the plan says "not read" instead of filling in.
"""
from __future__ import annotations

import re

from . import metadata as md
from . import sqlrules

READ_ON = "2026-12-27"                   # the day every page in DOCS was opened again and read (round MIGLEARN1)
L = "https://learn.microsoft.com/en-us/fabric"
# Every rule below cites one of these pages. "page_date" is the page's ms.date and, in brackets, its updated_at; "read" is
# the day it was read; "says" is what the plan uses from it, quoted short. A claim no page makes is marked "not stated".
DOCS = {
    "mirror_snowflake": {"url": f"{L}/mirroring/snowflake", "page_date": "2025-09-16 (updated 2026-10-23)", "read": READ_ON,
                         "says": "Managed tables: Yes; Iceberg tables: Yes, 'Requires a storage connection to the underlying Iceberg table storage'; "
                                 "Iceberg table metadata is replicated 'using shortcuts' and OneLake converts the tables to Delta Lake; Views and "
                                 "Materialized Views: Yes, 'Supported with syncs every 12 hours'; External, Transient, Temporary, Dynamic tables: No. "
                                 "'Any granular security established in the source Snowflake warehouse must be re-configured'. Permissions: "
                                 "CREATE STREAM, SELECT table, SHOW tables, DESCRIBE tables"},
    "mirror_snowflake_limits": {"url": f"{L}/mirroring/snowflake-limitations", "page_date": "2026-02-26 (updated 2026-10-23)", "read": READ_ON,
                                "says": "'The maximum number of tables that can be mirrored into Fabric is 1,000 tables'; 'Mirror all data' takes the "
                                        "first 1,000 sorted by schema then table name; any DDL change triggers a reseed; 'Fabric doesn't replicate "
                                        "Snowflake Row-Level Security (RLS) and Column-Level Security (CLS) policies'; mirrored databases are read-only"},
    "mirror_databricks": {"url": f"{L}/mirroring/azure-databricks", "page_date": "2026-10-24 (updated 2026-10-28)", "read": READ_ON,
                          "says": "'there is no data movement or data replication. Only the Azure Databricks catalog structure is mirrored to "
                                  "Fabric and the underlying catalog data is accessed through shortcuts'; tables, materialized views and streaming "
                                  "tables are synced; 'Views and metric views don't appear'; 'External tables that don't support Delta format will "
                                  "not be displayed'"},
    "mirror_databricks_limits": {"url": f"{L}/mirroring/azure-databricks-limitations", "page_date": "2025-12-19 (updated 2026-10-28)", "read": READ_ON,
                                 "says": "Not supported: 'Tables with RLS/CLM policies', 'Lakehouse federated tables', 'Delta sharing tables', 'Views'"},
    "mirror_databricks_security": {"url": f"{L}/mirroring/azure-databricks-security", "page_date": "2026-05-01 (updated 2026-05-02)", "read": READ_ON,
                                   "says": "'Unity Catalog policies and permission aren't mirrored in Fabric'; 'Users must reconfigure Unity Catalog "
                                           "policies and permissions in Fabric'"},
    "iceberg_onelake": {"url": f"{L}/onelake/onelake-iceberg-tables", "page_date": "2026-12-15 (updated 2026-12-16)", "read": READ_ON,
                        "says": "a table shortcut to an Iceberg table folder appears as a Delta Lake table (metadata virtualization); Parquet data "
                                "files only; column renames aren't supported Iceberg to Delta; types with no Delta Lake equivalent (time, Iceberg V3 "
                                "extended types) are dropped; Snowflake-written INT64, double or decimal with precision >= 10 'might not be consumable "
                                "by all Fabric engines'. Where the shortcut goes, the page disagrees with itself: its steps create it under a schema "
                                "of a schema-enabled lakehouse, its troubleshooting says directly under Tables of a lakehouse that is not schema-enabled"},
    "copy_job": {"url": f"{L}/data-factory/copy-job-connectors", "page_date": "2026-11-09 (updated 2026-11-09)", "read": READ_ON,
                 "says": "Snowflake: source and destination, full load, watermark incremental, CDC source. Azure Databricks: source and "
                         "destination, full load, watermark incremental; not in the CDC table. Lakehouse table and Warehouse: automatic table creation"},
    "decision_guide": {"url": f"{L}/fundamentals/decision-guide-lakehouse-warehouse", "page_date": "2026-09-14 (updated 2026-09-17)", "read": READ_ON,
                       "says": "Spark: Lakehouse; T-SQL: Warehouse. Multi-table transactions: Warehouse. 'Unstructured and structured data, or "
                               "you're not sure: Use Lakehouse'; 'Structured data only: Use Warehouse'"},
    "data_types": {"url": f"{L}/data-warehouse/data-types", "page_date": "2026-12-01 (updated 2026-12-01)", "read": READ_ON,
                   "says": "Warehouse tables: json -> 'Use varchar'; datetimeoffset -> 'Use datetime2'; geography/geometry -> lat/long pair, "
                           "varbinary or varchar WKT; SQL analytics endpoint: 'Types that aren't listed in the table aren't represented as the "
                           "table columns' (listed: LONG/BIGINT, BOOLEAN, INT, TINYINT/BYTE/SMALLINT/SHORT, DOUBLE, FLOAT/REAL, DATE, TIMESTAMP, "
                           "CHAR, VARCHAR, STRING, BINARY, DECIMAL); strings map to varchar with the Latin1_General_100_BIN2_UTF8 collation"},
    "tsql": {"url": sqlrules.TSQL_PAGE, "page_date": "2026-09-16 (updated 2026-10-14)", "read": READ_ON,
             "says": "QUALIFY, GROUP BY ALL, ORDER BY ALL and MERGE supported; nested CTEs are a preview feature; recursive queries, "
                     "materialized views and triggers not supported; 'T-SQL regular expression scalar functions are available as a preview "
                     "feature'; 'regular expression table-valued functions aren't available'"},
    "table_constraints": {"url": f"{L}/data-warehouse/table-constraints", "page_date": "2026-09-08 (updated 2026-09-09)", "read": READ_ON,
                          "says": "PRIMARY KEY and UNIQUE only with NONCLUSTERED and NOT ENFORCED, FOREIGN KEY only with NOT ENFORCED; added with "
                                  "ALTER TABLE, not inline in CREATE TABLE"},
    "migration_assistant": {"url": f"{L}/data-warehouse/migration-assistant", "page_date": "2025-08-19 (updated 2026-09-29)", "read": READ_ON,
                            "says": "the Migration Assistant for Data Warehouse lists: Azure Synapse Analytics dedicated SQL pool; SQL Server and "
                                    "other SQL Database Engine platforms; Teradata metadata (preview). Snowflake and Azure Databricks are not listed"},
    "migration_overview": {"url": f"{L}/fundamentals/migration", "page_date": "2026-04-07 (updated 2026-09-29)", "read": READ_ON,
                           "says": "guides for Azure Synapse Analytics (dedicated SQL pools, Spark, Data Explorer), SQL Server and Azure SQL "
                                   "Database; no guide for Snowflake or Azure Databricks is listed"},
    "databricks_constraints": {"url": "https://learn.microsoft.com/en-us/azure/databricks/tables/constraints",
                               "page_date": "2026-12-15 (updated 2026-12-16)", "read": READ_ON,
                               "says": "'Primary key, foreign key, and unique constraints are informational only and aren't enforced'; unique "
                                       "constraints are in Public Preview (Databricks Runtime 18.2 and above); read them from information_schema, "
                                       "DESCRIBE TABLE EXTENDED or SHOW CREATE TABLE"},
}

# What mirroring carries over, per source, as the pages read on READ_ON say it. "not stated": no page read says it either way.
MIRRORING = {
    "snowflake": [
        {"what": "managed tables", "carried": "yes: rows replicated into OneLake as Delta/Parquet", "doc": "mirror_snowflake"},
        {"what": "Iceberg tables", "carried": "yes, with a storage connection: the Iceberg metadata goes through shortcuts and OneLake shows "
                                              "the tables as Delta; the rows stay in the Iceberg storage", "doc": "mirror_snowflake"},
        {"what": "views and materialized views", "carried": "their data, synced every 12 hours; the page says nothing about carrying the "
                                                            "view definition (not stated): rebuild the logic in Fabric", "doc": "mirror_snowflake"},
        {"what": "external, transient, temporary and dynamic tables", "carried": "no", "doc": "mirror_snowflake"},
        {"what": "more than 1,000 tables", "carried": "no: at most 1,000 tables", "doc": "mirror_snowflake_limits"},
        {"what": "row-level and column-level security (RLS, CLS)", "carried": "no: 'Fabric doesn't replicate' them", "doc": "mirror_snowflake_limits"},
        {"what": "other granular security", "carried": "no: 'must be re-configured' in Fabric", "doc": "mirror_snowflake"},
        {"what": "primary, unique and foreign keys", "carried": "not stated on the mirroring pages: Krusgraph takes them from the source's "
                                                                "export, not from the mirrored database", "doc": "mirror_snowflake_limits"},
    ],
    "databricks": [
        {"what": "Delta tables, materialized views and streaming tables", "carried": "the catalog structure; the data is read through "
                                                                                     "shortcuts ('no data movement or data replication')",
         "doc": "mirror_databricks"},
        {"what": "views and metric views", "carried": "no: they 'don't appear'", "doc": "mirror_databricks"},
        {"what": "external tables that are not Delta", "carried": "no: 'will not be displayed'", "doc": "mirror_databricks"},
        {"what": "tables with row filters or column masks (RLS/CLM), federated tables, Delta sharing tables", "carried": "no: not supported",
         "doc": "mirror_databricks_limits"},
        {"what": "Unity Catalog policies and permissions", "carried": "no: they 'aren't mirrored in Fabric'", "doc": "mirror_databricks_security"},
        {"what": "primary, unique and foreign keys", "carried": "not stated on the mirroring pages: Krusgraph takes them from the source's "
                                                                "export, not from the mirrored database", "doc": "mirror_databricks_limits"},
    ],
}

# Microsoft's own migration routes for these two sources, as the pages say them.
ROUTES = [
    {"what": "Fabric Migration Assistant for Data Warehouse", "says": "covers Azure Synapse Analytics dedicated SQL pool, SQL Server and "
     "other SQL Database Engine platforms, and Teradata metadata (preview); Snowflake and Azure Databricks are not listed",
     "doc": "migration_assistant"},
    {"what": "Fabric migration overview", "says": "no migration guide for Snowflake or Azure Databricks is listed", "doc": "migration_overview"},
    {"what": "keys in Fabric", "says": "PRIMARY KEY, UNIQUE and FOREIGN KEY only as NOT ENFORCED, added with ALTER TABLE", "doc": "table_constraints"},
]


def cite(doc: str) -> dict:
    """{doc, source, read}: the page a rule rests on and the day it was read."""
    return {"doc": doc, "source": DOCS[doc]["url"], "read": DOCS[doc]["read"]}


def _cited(rows: list[dict]) -> list[dict]:
    return [{**r, "source": DOCS[r["doc"]]["url"], "read": DOCS[r["doc"]]["read"]} for r in rows]


_SEMI = ("VARIANT", "OBJECT", "ARRAY", "MAP", "STRUCT")
_NUMERIC = ("NUMBER", "NUMERIC", "DECIMAL", "INT", "INTEGER", "BIGINT", "SMALLINT", "TINYINT", "BYTEINT", "FLOAT", "DOUBLE", "REAL",
            "FLOAT4", "FLOAT8", "LONG", "SHORT", "BYTE")
MIRROR_TABLE_LIMIT = 1000


def _base(t: str) -> str:
    return re.split(r"[\s(<]", (t or "").strip().upper(), maxsplit=1)[0]


def column_findings(source: str, t: md.SrcTable) -> list[dict]:
    """The columns whose type does not land plainly, with what the data types page says."""
    out = []
    for c in t.columns:
        b = _base(c.data_type)
        why = None
        if b in _SEMI:
            why = (f"{b}: no persisted Warehouse type (the page: json -> varchar); on a Lakehouse SQL analytics endpoint a type not in "
                   "the mapping table is not represented as a column. Keep it in a Lakehouse and read it from Spark, or land it as JSON text")
        elif b in ("TIMESTAMP_TZ", "TIMESTAMP_LTZ") or (b == "TIMESTAMP" and "TIME ZONE" in c.data_type.upper()):
            why = f"{b}: Warehouse tables have no datetimeoffset ('Use datetime2'): the offset is not kept; store it in its own column if it matters"
        elif b == "TIMESTAMP_NTZ" and source == "databricks":
            why = "TIMESTAMP_NTZ is not in the SQL analytics endpoint's mapping table (TIMESTAMP is): the column would not be represented there"
        elif b in ("GEOGRAPHY", "GEOMETRY"):
            why = f"{b}: the page proposes a (latitude, longitude) pair, varbinary with well-known binary, or varchar with well-known text"
        elif b == "INTERVAL":
            why = "INTERVAL: not in the mapping table; not represented on the SQL analytics endpoint"
        if why:
            out.append({"column": c.name, "type": c.data_type, "short": b, "finding": why, **cite("data_types")})
        if source == "snowflake" and "iceberg" in t.flags:
            ice = _iceberg_finding(c.data_type, b)
            if ice:
                out.append({"column": c.name, "type": c.data_type, "short": b, "finding": ice, **cite("iceberg_onelake")})
    return out


_WIDE = ("FLOAT", "FLOAT4", "FLOAT8", "DOUBLE", "REAL", "BIGINT", "LONG", "INT", "INTEGER")


def _iceberg_finding(data_type: str, b: str) -> str | None:
    """A Snowflake Iceberg table's column as the OneLake Iceberg page describes it once virtualized as Delta. Which Iceberg
    type Snowflake writes for a Snowflake type is not read here (Snowflake's pages: unverified); the type name decides."""
    if b == "TIME":
        return "TIME in an Iceberg table: types with no Delta Lake equivalent (the page names time) are dropped when OneLake shows it as Delta"
    m = re.match(r"^\s*(?:NUMBER|NUMERIC|DECIMAL)\s*(?:\(\s*(\d+))?", data_type or "", re.I)
    if b in _WIDE or (b in ("NUMBER", "NUMERIC", "DECIMAL") and (m is None or m.group(1) is None or int(m.group(1)) >= 10)):
        return (f"{b} in a Snowflake-written Iceberg table: the page says INT64, double or decimal with precision >= 10 'might not be "
                "consumable by all Fabric engines' and gives workarounds (SQL analytics endpoint view; Spark vectorized reader off)")
    return None


def landing(source: str, t: md.SrcTable) -> dict:
    """How this object can land in Fabric, from the pages in DOCS: {how, mirroring, alternative, doc, note, source, read}."""
    out = _landing(source, t)
    return {**out, **cite(out["doc"])}


def _landing(source: str, t: md.SrcTable) -> dict:
    f = set(t.flags)
    if source == "snowflake":
        doc = "mirror_snowflake"
        if t.kind == "materialized view":
            return {"how": "rebuild as a Fabric view from the translated SQL, or as a table a pipeline refreshes",
                    "mirroring": "supported, 'syncs every 12 hours'", "alternative": "mirror its rows during the parallel run", "doc": "tsql",
                    "note": "the T-SQL surface area page lists materialized views as not supported in Fabric Data Warehouse; the mirroring "
                            "page lists materialized views as mirrored (their data, every 12 hours)"}
        if t.kind == "view":
            return {"how": "rebuild as a Fabric view from the translated SQL", "mirroring": "supported, 'syncs every 12 hours'",
                    "alternative": "mirror its rows during the parallel run", "doc": doc,
                    "note": "the view's logic must exist in Fabric after the move; the mirroring page speaks of view data, not of the "
                            "view's definition"}
        blocked = sorted(f & {"transient", "temporary", "dynamic", "external"})
        if blocked:
            return {"how": "Copy job (Snowflake source: full load, watermark incremental, CDC)", "mirroring": f"not supported ({', '.join(blocked)} table)",
                    "alternative": "recreate where it is produced", "doc": "copy_job",
                    "note": f"the mirroring page lists {', '.join(blocked)} tables as not supported"}
        if "iceberg" in f:
            return {"how": "Mirroring (Snowflake), Iceberg table through a storage connection",
                    "mirroring": "supported with a storage connection: the Iceberg metadata is mirrored through shortcuts and OneLake shows "
                                 "the table as Delta",
                    "alternative": "OneLake table shortcut to the Iceberg table folder (it appears as a Delta table; no rows copied); or Copy job",
                    "doc": doc, "note": "only Iceberg tables reachable through the same storage connection mirror together; see the "
                                        "Iceberg page (iceberg_onelake) for what does not convert: column renames, time and Iceberg V3 types, "
                                        "Parquet data files only"}
        return {"how": "Mirroring (Snowflake)", "mirroring": "supported (managed table)",
                "alternative": "Copy job (full load, watermark incremental, CDC)", "doc": doc,
                "note": "mirroring replicates the rows into OneLake as Delta; Snowflake RLS and CLS policies are not replicated"}
    doc = "mirror_databricks"
    if t.kind == "view":
        return {"how": "rebuild as a Fabric view from the translated SQL", "mirroring": "not supported ('Views and metric views don't appear')",
                "alternative": None, "doc": doc, "note": "metric view: rebuild as measures in a semantic model" if "metric view" in f else None}
    if "federated" in f or t.kind == "foreign":
        return {"how": "land from the system it federates (manual)", "mirroring": "not supported (Lakehouse federated tables)",
                "alternative": None, "doc": "mirror_databricks_limits", "note": "the rows live in another system; Krusgraph does not read it"}
    if f & {"row filter", "column mask"}:
        return {"how": "Copy job (Azure Databricks source: full load, watermark incremental)", "mirroring": "not supported (Tables with RLS/CLM policies)",
                "alternative": None, "doc": "mirror_databricks_limits",
                "note": "the row filter or column mask is not carried: design OneLake or model security for it (manual)"}
    if t.format and t.format != "DELTA":
        return {"how": "Copy job (Azure Databricks source: full load, watermark incremental)", "mirroring": f"not shown ({t.format}, not Delta)",
                "alternative": None, "doc": doc, "note": "external tables that are not Delta are not displayed by mirroring"}
    return {"how": "Mirroring (Azure Databricks Unity Catalog) for the parallel run, then Copy job to own the data in Fabric",
            "mirroring": "supported (catalog structure mirrored; data read through shortcuts, no data movement)",
            "alternative": "OneLake shortcut to the Delta folder", "doc": doc,
            "note": "with mirroring alone the data stays in Databricks storage; a Copy job (not CDC for Azure Databricks) moves it"}


def target(t: md.SrcTable, prefer: str) -> dict:
    """{target, rule, doc, source, read}."""
    out = _target(t, prefer)
    return {**out, **cite(out["doc"])}


def _target(t: md.SrcTable, prefer: str) -> dict:
    semi = [c.name for c in t.columns if _base(c.data_type) in _SEMI]
    if t.kind == "view" and semi:
        return {"target": "view on the SQL analytics endpoint (Lakehouse)", "rule": "T1 a view with semi-structured column(s) " +
                ", ".join(semi) + ": its tables are Lakehouse tables", "doc": "decision_guide"}
    if semi:
        return {"target": "Lakehouse Delta table", "rule": "T1 semi-structured column(s) " + ", ".join(semi) +
                ": the decision guide says Lakehouse for structured and unstructured data; Warehouse tables persist no such type",
                "doc": "decision_guide"}
    if t.kind == "view":
        return {"target": "view on the SQL analytics endpoint" if prefer == "lakehouse" else "Warehouse view",
                "rule": f"T3 a view follows the chosen target ({prefer})", "doc": "decision_guide"}
    if prefer == "warehouse":
        return {"target": "Warehouse table", "rule": "T2 the customer chose Warehouse (T-SQL development, multi-table transactions)", "doc": "decision_guide"}
    return {"target": "Lakehouse Delta table", "rule": "T2 the default, Lakehouse (Spark development; the mirrored rows are Delta in OneLake); "
            "pass target=warehouse for T-SQL development or multi-table transactions", "doc": "decision_guide"}


# ------------------------------------------------------------------------------------------------------ the model

def to_schema(m: md.SourceModel):
    """The tables (not the views) as a Krusgraph Schema, in the source's spelling."""
    from ..schema import Schema
    rows = [(m.schema, t.name, c.name, c.data_type.lower(), i + 1) for t in m.tables.values() if t.kind != "view"
            for i, c in enumerate(t.columns)]
    return Schema.from_information_schema(rows, schema=m.schema)


def finder(schema):
    """name -> the schema's table: by its name without case, else by its letters and digits when only one table has them.
    The names are read once, however many are looked up."""
    tables, plain = {}, {}
    for t in schema:
        tables[t.name.lower()] = t
        plain.setdefault(md.norm(t.name), []).append(t)

    def find(name: str):
        name = str(name)
        if name.lower() in tables:
            return tables[name.lower()]
        hits = plain.get(md.norm(name), [])
        return hits[0] if len(hits) == 1 else None
    return find


def _cols(table, cols: list[str]) -> list[str] | None:
    have = {c.lower(): c for c in table.column_names}
    norm = {md.norm(c): c for c in table.column_names}
    out = []
    for c in cols:
        x = have.get(str(c).lower()) or norm.get(md.norm(c))
        if x is None:
            return None
        out.append(x)
    return out


def candidates(m: md.SourceModel, schema) -> dict:
    """The declared keys and foreign keys in the schema's spelling: {keys, links, not_applied, matched}."""
    keys, links, not_applied, matched = {}, [], [], {}
    find = finder(schema)
    for t in m.tables.values():
        if t.kind == "view":
            continue
        st = find(t.name)
        if st is None:
            if t.primary_key or t.foreign_keys:
                not_applied.append({"object": t.name, "why": "no table of that name on the side the plan is made for"})
            continue
        matched[t.name] = st.name
        k, how = (t.primary_key, "PRIMARY KEY") if t.primary_key else ((t.uniques[0], "UNIQUE") if t.uniques else (None, None))
        if k:
            cols = _cols(st, k)
            if cols is None:
                not_applied.append({"object": f"{t.name} {how} ({', '.join(k)})", "why": f"{st.name} lacks a key column"})
            else:
                keys[st.name] = {"columns": cols, "declared": how}
    for t in m.tables.values():
        for fk in t.foreign_keys:
            label = f"{t.name}.{fk['name'] or '+'.join(fk['columns'])} -> {fk['ref_table']}"
            src, tgt = find(t.name), find(fk["ref_table"])
            if src is None or tgt is None:
                not_applied.append({"object": label, "why": "a table of the foreign key is not on the side the plan is made for"})
                continue
            sc, tc = _cols(src, fk["columns"]), _cols(tgt, fk["ref_columns"])
            if sc is None or tc is None:
                not_applied.append({"object": label, "why": "a column of the foreign key is missing there"})
                continue
            tk = keys.get(tgt.name, {}).get("columns")
            if not tk or [c.lower() for c in tk] != [c.lower() for c in tc]:
                if tk and sorted(c.lower() for c in tk) == sorted(c.lower() for c in tc):
                    order = [[c.lower() for c in tc].index(k.lower()) for k in tk]
                    sc, tc = [sc[i] for i in order], [tc[i] for i in order]
                else:
                    not_applied.append({"object": label, "why": f"it references {', '.join(tc)}, not {tgt.name}'s declared key "
                                                                f"({', '.join(tk) if tk else 'none declared'}); confirm it yourself if it is a link"})
                    continue
            links.append({"source": src.name, "source_cols": sc, "target": tgt.name, "target_cols": tc, "constraint": fk["name"]})
    return {"keys": keys, "links": links, "not_applied": not_applied, "matched": matched}


def model(m: md.SourceModel, schema=None, keys=None, confirmed=None):
    """infer.plan with the source's declared keys and links first: (plan, candidates). Keys and links the caller passes
    win. The declared ones carry rule `metadata.rule(source)`; nothing is counted here."""
    from ..infer import plan as _plan
    schema = schema if schema is not None else to_schema(m)
    cand = candidates(m, schema)
    given = {str(k).lower() for k in (keys or {})}
    mine = {t: v["columns"] for t, v in cand["keys"].items() if t.lower() not in given}
    links = [x for x in cand["links"] if x["target"] in mine and [c.lower() for c in mine[x["target"]]] == [c.lower() for c in x["target_cols"]]]
    p = _plan(schema, keys={**mine, **(keys or {})},
              confirmed=[{k: x[k] for k in ("source", "source_cols", "target", "target_cols")} for x in links] + list(confirmed or []))
    r, prov = md.rule(m.source), md.provenance(m.source)
    for t, cols in mine.items():
        if t in p.keys and p.keys[t][1] == "K1" and [c.lower() for c in p.keys[t][0]] == [c.lower() for c in cols]:
            p.keys[t] = (p.keys[t][0], r)
    ours = {(x["source"], tuple(c.lower() for c in x["source_cols"]), x["target"]): x for x in links}
    for rel in p.relationships:
        x = ours.get(rel.key)
        if x is not None and rel.rule == "confirmed":
            rel.rule = r
            rel.note = f"{prov}: FOREIGN KEY {x['constraint'] or ''} (not enforced by the source)".replace("  ", " ")
    cand["keys"] = {t: {**cand["keys"][t], "rule": r} for t in mine}
    cand["links"] = [{**x, "rule": r} for x in links]
    return p, cand


# ------------------------------------------------------------------------------------------------------ the plan

def _engine(m):
    """DBEXP1: the dbexport module for a SQL Server or PostgreSQL export (dbexport.ExportModel), else None."""
    if m.source in ("snowflake", "databricks"):
        return None
    from . import dbexport
    return dbexport if isinstance(m, dbexport.ExportModel) else None


def build(m: md.SourceModel, prefer: str = "lakehouse", fabric_schema=None, keys=None, confirmed=None) -> tuple[object, dict]:
    """(plan, report). report: per object the target, the landing, the column findings and the view translation; the
    declared keys and links as candidates; what was not applied; the pages read."""
    prefer = str(prefer or "lakehouse").lower()
    if prefer not in ("lakehouse", "warehouse"):
        raise ValueError("target must be lakehouse or warehouse")
    p, cand = model(m, fabric_schema, keys, confirmed)
    eng = _engine(m)                     # DBEXP1: a SQL Server or PostgreSQL export has its own landing rules and pages
    land_of = (lambda t: eng.landing(m, t)) if eng else (lambda t: landing(m.source, t))
    objects, views = [], []
    mirrorable = sorted((m.schema, t.name) for t in m.tables.values()
                        if t.kind != "view" and land_of(t)["how"].startswith("Mirroring"))
    beyond = set(n for _, n in mirrorable[MIRROR_TABLE_LIMIT:]) if m.source == "snowflake" or eng else set()
    for t in sorted(m.tables.values(), key=lambda t: (t.kind == "view", t.name.lower())):
        land = land_of(t)
        if t.name in beyond:
            land = {**land, "mirroring": "beyond the first 1,000 tables: not mirrored with 'Mirror all data'",
                    **({"how": "Copy job (Snowflake source)", **cite("mirror_snowflake_limits")} if not eng else
                       {"how": eng._copy(m.source), "rule": "I5",
                        **eng.cite("mirror_sqlserver_limits" if m.source == "sqlserver" else "mirror_postgres_limits")})}
        o = {"object": t.name, "kind": t.kind, "source_type": t.raw_type, **({"flags": t.flags} if t.flags else {}),
             **({"comment": t.comment} if t.comment else {}), **target(t, prefer), "landing": land,
             "columns": len(t.columns), "column_findings": eng.column_findings(m, t) if eng else column_findings(m.source, t)}
        if t.kind == "view" or t.view_sql:
            tr = sqlrules.translate(t.view_sql or "", m.source, m.functions, t.name) if t.view_sql else \
                {"view": t.name, "status": "manual", "constructs": [], "tsql": None,
                 "why": eng.NO_VIEW_SQL if eng else "no definition in views.csv"}
            o["sql"] = {"status": tr["status"], "constructs": len(tr["constructs"])}
            views.append(tr)
        objects.append(o)
    counts = {"objects": len(objects), "tables": sum(1 for o in objects if o["kind"] != "view"), "views": sum(1 for o in objects if o["kind"] == "view")}
    by_how: dict[str, int] = {}
    for o in objects:
        h = o["landing"]["how"].split(" (")[0].split(",")[0]
        by_how[h] = by_how.get(h, 0) + 1
    sql_status: dict[str, int] = {}
    for v in views:
        sql_status[v["status"]] = sql_status.get(v["status"], 0) + 1
    report = {
        "source": md.LABEL[m.source], "schema": m.schema, "prefer": prefer, "dry_run": True,
        "counts": counts, "landing_counts": by_how, "sql_counts": sql_status,
        "objects": objects, "views": views,
        "model": {"rule": md.rule(m.source), "provenance": md.provenance(m.source),
                  "status": "declared by metadata, not verified against the rows: validate_plan and the before/after comparison count it",
                  "keys": cand["keys"], "links": cand["links"], "not_applied": cand["not_applied"], "matched": cand["matched"],
                  "comments": {t.name: {"table": t.comment, "columns": {c.name: c.comment for c in t.columns if c.comment}}
                               for t in m.tables.values() if t.comment or any(c.comment for c in t.columns)}},
        "plan_summary": p.summary(),
        "mirroring": _cited(MIRRORING[m.source]) if not eng else [{**r, **eng.cite(r["doc"])} for r in eng.MIRRORING[m.source]],
        "microsoft_routes": _cited(ROUTES) if not eng else [{**r, **eng.cite(r["doc"])} for r in eng.ROUTES[m.source]],
        "docs": {k: dict(v) for k, v in DOCS.items()} if not eng else eng.docs(),
        "manual": manual_list(m, objects, views) if not eng else eng.manual_list(m, objects, views),
        "not_done": NOT_DONE if not eng else eng.NOT_DONE,
        "ignored": m.ignored,
    }
    return p, report


NOT_DONE = [
    "connects to nothing: no Snowflake, Databricks or Fabric connection is opened by the plan; the files are the customer's exports",
    "creates nothing in Fabric: no mirrored database, Copy job, shortcut, table or view (dry run only)",
    "moves no rows; Fabric's mirroring or Copy job does, set up by a person",
    "translates no stored procedure, task, notebook, job, dbt model or dashboard; views only, by fixed rules",
    "applies no security: row access policies, masking, row filters and column masks are listed for a person",
    "counts prove counts: equal row counts, key counts and totals do not prove that every value is equal",
]


def manual_list(m: md.SourceModel, objects: list[dict], views: list[dict]) -> list[str]:
    out = []
    for o in objects:
        if "manual" in o["landing"]["how"] or (o["landing"].get("note") or "").endswith("(manual)"):
            out.append(f"{o['object']}: {o['landing']['how']}; {o['landing']['note']}")
        for c in o["column_findings"]:
            out.append(f"{o['object']}.{c['column']}: {c['short']} does not land as a plain column")
    for v in views:
        if v["status"] == "manual":
            out.append(f"view {v['view']}: {v['why']}")
    if m.source == "snowflake":
        out.append("Snowflake RLS and CLS policies are not replicated by mirroring: reconfigure security in Fabric")
    else:
        out.append("Unity Catalog policies and permissions are not mirrored ('Users must reconfigure Unity Catalog policies and permissions "
                   "in Fabric'); tables with row filters or column masks are not mirrored at all: design Fabric security for them")
    return out
