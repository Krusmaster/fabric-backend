"""Round DBPATH1 (27 December 2026): which tables of a database export Fabric's mirroring takes, by the pages of the
database it is: Azure SQL Database, Azure SQL Managed Instance, the SQL Server editions and PostgreSQL. Behind
KRUSGRAPH_DB_EXPORT with dbexport.py, which calls this module; SQL Server's own table rules stay there.

Fixed rules from Microsoft Learn, read on 27 December 2026 (DOCS). What the export does not say (Managed Instance's
update policy, which index is clustered, where PostgreSQL runs) is written as a question or a condition, never assumed.
"""
from __future__ import annotations

import re

READ_ON = "2026-12-27"
L = "https://learn.microsoft.com/en-us"
DOCS = {
    "mirror_azure_sql": {"url": f"{L}/fabric/mirroring/azure-sql-database", "page_date": "2026-10-08 (updated 2026-11-06)", "read": READ_ON,
                         "says": "Azure SQL Database, single or in an elastic pool; every service tier of the vCore model; in the DTU model "
                                 "databases in 'Free, Basic, or Standard service tiers with fewer than 100 DTUs are not supported'; behind a "
                                 "firewall a virtual network or an on-premises data gateway"},
    "mirror_azure_sql_limits": {
        "url": f"{L}/fabric/mirroring/azure-sql-database-limitations", "page_date": "2026-10-08 (updated 2026-11-06)", "read": READ_ON,
        "says": "'only supported on a writable primary database'; not with change data capture, Azure Synapse Link for SQL or delayed "
                "transaction durability on, nor when already mirrored in another workspace; at most 1,000 tables; 'Starting in April 2025, a "
                "table can be mirrored even if it doesn't have a primary key'; not mirrored: tables whose primary key (or clustered index, "
                "without one) is on computed columns, user-defined types, geometry, geography, hierarchyid, sql_variant, timestamp, "
                "datetime2(7), datetimeoffset(7) or time(7), clustered columnstore, temporal and ledger history, Always Encrypted, in-memory, "
                "graph and external tables, tables with json or vector columns; columns not mirrored: computed, image, text/ntext, xml, "
                "rowversion/timestamp, sql_variant, user-defined types, geometry, geography; the login needs ALTER ANY EXTERNAL MIRROR; the "
                "server's managed identity must be its primary identity; same Microsoft Entra tenant"},
    "mirror_azure_mi": {"url": f"{L}/fabric/mirroring/azure-sql-managed-instance", "page_date": "2025-05-08 (updated 2026-05-21)", "read": READ_ON,
                        "says": "every service tier of the vCore model; behind a firewall a virtual network or an on-premises data gateway"},
    "mirror_azure_mi_limits": {
        "url": f"{L}/fabric/mirroring/azure-sql-managed-instance-limitations", "page_date": "2026-04-03 (updated 2026-07-06)", "read": READ_ON,
        "says": "update policy Always up to date or SQL Server 2025: the change feed; update policy SQL Server 2022: 'should use Fabric Mirroring "
                "for SQL Server 2016-2022, which uses CDC', and a data gateway; writable primary only, no geo-disaster recovery; not with change "
                "data capture (for the change feed), transactional replication or delayed transaction durability on; at most 1,000 tables; "
                "'Starting in May 2025, a table can be mirrored even if it doesn't have a primary key'; the same key types and table kinds as "
                "Azure SQL Database are not mirrored; a table with a json column is not mirrored (vector is not mentioned); 'Views and "
                "Materialized views aren't supported'; CONTROL or db_owner; the system-assigned managed identity, not a user-assigned one"},
    "mi_update_policy": {"url": f"{L}/azure/azure-sql/managed-instance/update-policy", "page_date": "2026-12-10 (updated 2026-12-10)", "read": READ_ON,
                         "says": "SELECT SERVERPROPERTY('ProductUpdateType'): CU is the SQL Server 2022 or 2025 update policy, Continuous is "
                                 "Always-up-to-date"},
    "engine_edition": {"url": f"{L}/sql/t-sql/functions/serverproperty-transact-sql", "page_date": "2026-01-08 (updated 2026-11-19)", "read": READ_ON,
                       "says": "EngineEdition: 2 Standard, Web and Business Intelligence; 3 Evaluation, Developer and Enterprise; 4 Express; 5 SQL "
                               "Database; 6 and 11 Azure Synapse; 8 Azure SQL Managed Instance; 9 Azure SQL Edge; 12 SQL database in Fabric"},
    "mirror_postgres_troubleshoot": {
        "url": f"{L}/fabric/mirroring/azure-database-postgresql-troubleshoot", "page_date": "2025-11-17 (updated 2026-04-30)", "read": READ_ON,
        "says": "a table without a primary key takes 'a non-nullable unique index'; 'Nullable unique indexes will cause an error during "
                "replication phase'; with neither, REPLICA IDENTITY FULL is needed, 'which can cause performance problems and additional WAL "
                "usage'; time with time zone not as a primary key; a space in a table's or column's name is not supported; 'Only columns with "
                "following types are supported' (its list has json, jsonb, xml, interval, network, range and geometric types, which the "
                "limitations page lists as not supported)"},
    "mirror_postgres_azure": {
        "url": f"{L}/azure/postgresql/integration/concepts-fabric-mirroring", "page_date": "2026-07-15 (updated 2026-09-18)", "read": READ_ON,
        "says": "wal_level logical and the azure_cdc extension, set from the Azure portal with a restart; the role owns the tables it mirrors"},
}
SQL_DB, MANAGED_INSTANCE = 5, 8
_FEW_SYMBOLS = re.compile(r"[ ,;{}()\n\t=]")
# The Fabric troubleshooting page's list, less what the Fabric limitations page takes back (the stricter page is followed).
POSTGRES_TYPES = {"BIGINT", "BIGSERIAL", "BOOLEAN", "BYTEA", "CHARACTER", "CHARACTER VARYING", "CHAR", "VARCHAR", "DATE", "DOUBLE PRECISION", "INTEGER",
                  "NUMERIC", "DECIMAL", "REAL", "SERIAL", "OID", "MONEY", "SMALLINT", "SMALLSERIAL", "TEXT", "TIME", "TIME WITHOUT TIME ZONE",
                  "TIME WITH TIME ZONE", "TIMESTAMP", "TIMESTAMP WITHOUT TIME ZONE", "TIMESTAMP WITH TIME ZONE", "UUID"}
NOT_ON_AZURE_LIST = ("HIERARCHYID", "CLR")      # in the SQL Server page's column list, not in the two Azure pages' column lists


def azure(m) -> bool:
    return m.source == "sqlserver" and m.server_edition in (SQL_DB, MANAGED_INSTANCE)


def copy_text(m) -> str | None:
    """The Copy job text of the two Azure SQL databases, by their own connector names; None: dbexport's text."""
    if not azure(m):
        return None
    name = "Azure SQL DB" if m.server_edition == SQL_DB else "Azure SQL Managed Instance"
    return f"Copy job (I5; {name} source: full load, watermark incremental, CDC)"


def limits_doc(m) -> str:
    """The page with the table and column limits of this database."""
    if m.source == "postgres":
        return "mirror_postgres_limits"
    return {SQL_DB: "mirror_azure_sql_limits", MANAGED_INSTANCE: "mirror_azure_mi_limits"}.get(m.server_edition, "mirror_sqlserver_limits")


def no_edition(m) -> dict | None:
    """The EngineEdition that no mirroring page lists as a source, as a landing without its Copy job text; else None."""
    ed = m.server_edition
    if m.source != "sqlserver" or ed is None or ed in (2, 3, SQL_DB, MANAGED_INSTANCE):
        return None
    if ed == 12:
        return {"how": "nothing to land: this is a SQL database in Fabric", "rule": "I4/I5 do not apply", "mirroring": "not needed",
                "alternative": None, "doc": "engine_edition", "note": "the export says EngineEdition 12; plan on the database where it is"}
    name = {4: "SQL Server Express", 6: "Azure Synapse Analytics", 9: "Azure SQL Edge", 11: "Azure Synapse serverless"}.get(ed, f"EngineEdition {ed}")
    return {"how": None, "rule": "I5", "mirroring": f"not supported ({name}: the page lists the Standard, Enterprise and Developer editions)",
            "alternative": None, "doc": "mirror_sqlserver", "note": f"the export says {name}"}


def _clustered(t) -> str:
    return ("; the page also excludes a table without a primary key whose clustered index is on such a type, and the export does not say "
            "which index is clustered") if not t.primary_key else ""


def azure_landing(m, t, whys: list[str], copy: str) -> dict:
    """One table of Azure SQL Database or Managed Instance. `whys`: what dbexport found that no SQL Server page takes."""
    db = m.server_edition == SQL_DB
    limits = limits_doc(m)
    vector = [w for w in whys if w == "a vector column"]
    if not db:
        whys = [w for w in whys if w not in vector]
    if whys:
        return {"how": copy, "rule": "I5", "mirroring": f"not supported ({'; '.join(whys)})", "alternative": None, "doc": limits,
                "note": "the limitations page lists " + "; ".join(whys) + " as not mirrored"}
    if db:
        return {"how": "Mirroring (I4; Azure SQL Database)", "rule": "I4", "alternative": copy, "doc": limits,
                "mirroring": "supported" + ("" if t.primary_key else " (without a primary key too, since April 2025)"),
                "note": "not in the DTU tiers Free, Basic or Standard under 100 DTU, and not with change data capture, Azure Synapse Link or "
                        "delayed durability on: the export does not say; the login needs ALTER ANY EXTERNAL MIRROR" + _clustered(t)}
    return {"how": "Mirroring (I4; Azure SQL Managed Instance)", "rule": "I4", "alternative": copy, "doc": limits,
            "mirroring": ("supported" if t.primary_key else "supported without a primary key only on the update policy Always-up-to-date or SQL "
                          "Server 2025; on SQL Server 2022 it needs one, so a Copy job there") + (
                              "; the page does not mention vector columns" if vector else ""),
            "note": "the export does not say the update policy (SELECT SERVERPROPERTY('ProductUpdateType')): Always-up-to-date and SQL Server 2025 "
                    "use the change feed, SQL Server 2022 uses change data capture through a data gateway; the login needs CONTROL or db_owner"
                    + _clustered(t)}


def postgres_identity(m, t) -> dict:
    """How PostgreSQL's mirroring tells this table's rows apart: {state: primary key | unique index | none | nullable | type, says}."""
    types = {c.name.lower(): c for c in t.columns}

    def bad(cols):
        return [c for c in cols if (x := types.get(c.lower())) is not None and (_type(x) not in POSTGRES_TYPES or (
            x.data_type.upper().startswith("TIME(") or x.data_type.upper().startswith("TIME ")) and "WITH TIME ZONE" in x.data_type.upper())]

    if t.primary_key:
        b = bad(t.primary_key)
        if b:
            return {"state": "type", "says": f"its primary key uses {', '.join(b)}, of a type mirroring does not take in a key"}
        return {"state": "primary key", "says": "it has a primary key"}
    free = lambda cols: [c for c in cols if (x := types.get(c.lower())) is None or x.nullable is not False]
    if any(not free(u) and not bad(u) for u in t.uniques):
        return {"state": "unique index", "says": "no primary key, but a unique index without NULLs, which mirroring uses instead"}
    if t.uniques:
        return {"state": "nullable", "says": "no primary key, and its only unique indexes allow NULL, which 'will cause an error during replication phase'"}
    return {"state": "none", "says": "no primary key and no unique index: it needs REPLICA IDENTITY FULL, 'which can cause performance problems and "
                                     "additional WAL usage'"}


def _type(c) -> str:
    """The type without its length; an array or a user-defined type keeps a name no list has."""
    s = (c.data_type or "").strip().upper()
    return s if "[" in s else re.sub(r"\s*\([^)]*\)", "", s).strip()


def postgres_table(m, t, copy: str) -> dict | None:
    """What the table's own key and name decide; None when mirroring from the flexible server takes it as it is."""
    who = postgres_identity(m, t)
    page = "mirror_postgres_troubleshoot"
    if _FEW_SYMBOLS.search(t.name):
        return {"how": copy, "rule": "I5", "mirroring": "not supported (a space or one of ,;{}()= in the table's name)", "alternative": None, "doc": page,
                "note": "the troubleshooting page gives the table an error for its name"}
    if who["state"] in ("type", "nullable"):
        return {"how": copy, "rule": "I5", "mirroring": f"not supported ({who['says']})", "alternative": None, "doc": page,
                "note": "give it a primary key, or a unique index on NOT NULL columns, to mirror it" if who["state"] == "nullable" else who["says"]}
    return None


def postgres_note(m, t) -> str:
    """What to add to a table that can be mirrored: its identity, and columns that the pages disagree on."""
    who, out = postgres_identity(m, t), ""
    if who["state"] != "primary key":
        out += "; " + who["says"]
    odd = [c.name for c in t.columns if _FEW_SYMBOLS.search(c.name)]
    if odd:
        out += f"; the troubleshooting page gives an error for a column name with a space or one of ,;{{}}()= ({', '.join(odd)}): try this table first"
    no = [c.name for c in t.columns if _type(c) not in POSTGRES_TYPES]
    if no:
        out += (f"; {', '.join(no)}: of a type that is not mirrored. The limitations page leaves out the column, the troubleshooting page counts "
                "an unsupported type as an error for the whole table: try this table first")
    return out


def postgres_column(c) -> str | None:
    """A type in neither page's list (an array, an enum, an extension's or your own type)."""
    return None if _type(c) in POSTGRES_TYPES else (f"{c.data_type.lower()}: not in the troubleshooting page's list of types that mirroring takes")


def _azure_rows(doc: str, db: bool) -> list[dict]:
    return [
        {"what": "tables, with or without a primary key", "carried": "yes: rows replicated into OneLake" + (
            "" if db else " (without a primary key not on the update policy SQL Server 2022)"), "doc": doc},
        {"what": "temporal and ledger history, in-memory, graph and external tables, Always Encrypted, clustered columnstore", "carried": "no", "doc": doc},
        {"what": "computed columns, xml, image, text/ntext, geometry, geography, sql_variant, rowversion and user-defined type columns",
         "carried": "no: the column is not mirrored (json" + (" or vector" if db else "") + ": the table is not mirrored)", "doc": doc},
        {"what": "more than 1,000 tables", "carried": "no: at most 1,000 tables", "doc": doc},
        {"what": "row-level security, object-level permissions, dynamic data masking", "carried": "no: 'not propagated' to OneLake", "doc": doc},
        {"what": "views, primary, unique and foreign keys", "carried": ("not stated on the mirroring pages" if db else
         "views: not supported; keys: not stated on the mirroring pages") + ": Krusgraph takes the keys from the export", "doc": doc},
    ]


def mirroring_rows(m) -> list[dict] | None:
    """The plan's `mirroring` list for the two Azure SQL databases; None: dbexport.MIRRORING's."""
    if not azure(m):
        return None
    return _azure_rows(limits_doc(m), m.server_edition == SQL_DB)
