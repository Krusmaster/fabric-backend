"""Round DBEXP1 (27 December 2026): a database outside a data platform, read from a metadata export the customer runs,
behind KRUSGRAPH_DB_EXPORT (off by default; off, every plan, answer, listing and command is as before).

A SQL Server or PostgreSQL database that is in no data platform yet: the customer's database administrator reads
`script("sqlserver")` or `script("postgres")`, runs it in their own tool, and gives Krusgraph the one JSON file it
prints. Nothing here connects to the database and no credential reaches Krusgraph. docs/DB-EXPORT.md has the scripts,
the format and what is and is not read.

    script(engine)                     the read-only export script: catalog views and statistics only, no row is read
    read(export, engine, schema)       the file -> migrate.metadata.SourceModel (ExportModel): tables, columns, the
                                       declared PRIMARY KEY, UNIQUE (constraints and unique indexes) and FOREIGN KEY
                                       with their status (enabled, trusted, NOT VALID, filtered), estimated rows
    landing / column_findings / ...    the Fabric rules for these engines (I4 mirroring, I5 Copy job), from the pages
                                       in DOCS; plan.build uses them for an ExportModel instead of its own
    restate(report, plan, m)           the declared_status and the plan's notes in this engine's words: SQL Server and
                                       PostgreSQL enforce a constraint that is enabled and trusted (convalidated)

The rest is MG1's, unchanged: migrate.plan_migration reads the file through read(), plan.model puts the declared keys
and links into infer.plan first (rule "SQL Server metadata" / "PostgreSQL metadata"), Krusgraph's own rules (K2-K6,
R1-R6) find what is not declared, declared.status sets them side by side, compare.counting_sql writes the counting
query in the engine's spelling, and the hosted migration_plan (KRUSGRAPH_MIGRATION_TOOLS) takes the same file.

The file must hold only what the script writes: a field, a row kind or a top-level entry that is not in FIELDS is
refused, not read, so a file with row values added by hand is not taken. An export over the migration tools' limit
(migration_tools.MAX_EXPORT_BYTES) is refused unread.

Tested on synthetic export files (tests/fixtures/dbexp1/). Round DBRUN1 (27 December 2026) ran the PostgreSQL script on
PostgreSQL 16.16 against a synthetic schema (postgres16.sql) and recorded what it printed (postgres16.json). The SQL
Server script was run by round DBRUN2 (same day) on SQL Server 2022 (16.0.4335.5) against sqlserver2022.sql, recorded as
sqlserver2022.json and, for a case-sensitive database, sqlserver2022cs.json.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from . import dbland
from . import metadata as md

ENV = "KRUSGRAPH_DB_EXPORT"
_ON = ("1", "true", "yes", "on")
ENGINES = ("sqlserver", "postgres")
LABEL = {"sqlserver": "SQL Server", "postgres": "PostgreSQL"}
FORMAT = "krusgraph-db-export"
VERSION = 1


def on(environ=None) -> bool:
    """KRUSGRAPH_DB_EXPORT: plan_migration, the migrate command and (with KRUSGRAPH_MIGRATION_TOOLS) migration_plan take
    a SQL Server or PostgreSQL export. Off by default."""
    return (environ if environ is not None else os.environ).get(ENV, "").strip().lower() in _ON


def sources() -> tuple:
    """The source names plan_migration takes now: MG1's, and these two engines while the switch is on."""
    return md.SOURCES + (ENGINES if on() else ())


class ExportError(ValueError):
    """The file is not a Krusgraph database export, or holds something the script does not write."""


# ------------------------------------------------------------------------------------------------------ the scripts

SQLSERVER_SQL = """-- Krusgraph database export for SQL Server (rounds DBEXP1, DBRUN2, DBRUN3; format krusgraph-db-export, version 1)
-- Read-only. It reads catalog views only: sys.schemas, sys.objects, sys.tables, sys.columns, sys.types, sys.indexes,
-- sys.index_columns, sys.key_constraints, sys.foreign_keys, sys.foreign_key_columns, and sys.partitions for the
-- estimated row count SQL Server keeps per table. It reads no row of any table, writes nothing, creates nothing
-- (no temporary table) and connects to nothing. Read it before you run it. SQL Server 2016 or later (FOR JSON; run on
-- 2022 only, see docs/DB-EXPORT.md).
--
--   sqlcmd -S <server> -d <database> -E -y 0 -f o:65001 -i krusgraph-export-sqlserver.sql -o krusgraph-export.json
--
-- -y 0 keeps the JSON whole on one line, without a column header (sqlcmd cuts long text at 256 characters by default).
-- Add neither -h nor -W: sqlcmd refuses them together with -y 0. -f o:65001 writes UTF-8, so names keep their letters
-- (the Go version of sqlcmd has no -f and writes UTF-8 anyway: leave -f o:65001 out there).
-- The login needs VIEW DEFINITION on the database (GRANT VIEW DEFINITION TO <user>; it gives no right to read rows).
-- With less, SQL Server leaves out the tables the login has no permission on, without an error: sees_all_metadata in
-- the file is then 0, and Krusgraph's plan says so.
-- One schema only: set @only_schema below to its name (NULL exports every user schema).
-- Exact row counts are left out on purpose: they read every row. Krusgraph's plan gives a separate counting query
-- (after_landing.source_sql) to run when you accept that.
SET NOCOUNT ON;
DECLARE @only_schema sysname = NULL;
DECLARE @export nvarchar(max) = (
SELECT
    'krusgraph-db-export' AS [format],
    1 AS [version],
    'sqlserver' AS [engine],
    DB_NAME() AS [database],
    CAST(SERVERPROPERTY('ProductMajorVersion') AS nvarchar(10)) AS [server_version],
    CAST(SERVERPROPERTY('EngineEdition') AS int) AS [server_edition],
    HAS_PERMS_BY_NAME(QUOTENAME(DB_NAME()), 'DATABASE', 'VIEW DEFINITION') AS [sees_all_metadata],
    (SELECT s.name AS table_schema, o.name AS table_name,
            CASE o.type WHEN 'U' THEN 'BASE TABLE' ELSE 'VIEW' END AS table_type,
            (SELECT SUM(p.rows) FROM sys.partitions p
              WHERE p.object_id = o.object_id AND p.index_id IN (0, 1) AND o.type = 'U') AS row_count,
            t.temporal_type_desc AS temporal_type,
            t.is_memory_optimized AS is_memory_optimized,
            t.is_external AS is_external,
            CAST(CASE WHEN EXISTS (SELECT 1 FROM sys.indexes ci WHERE ci.object_id = o.object_id AND ci.type = 5)
                      THEN 1 ELSE 0 END AS bit) AS has_clustered_columnstore
       FROM sys.objects o
       JOIN sys.schemas s ON s.schema_id = o.schema_id
       LEFT JOIN sys.tables t ON t.object_id = o.object_id
      WHERE o.type IN ('U', 'V') AND o.is_ms_shipped = 0
        AND (@only_schema IS NULL OR s.name = @only_schema)
      ORDER BY s.name, o.name
        FOR JSON PATH, INCLUDE_NULL_VALUES) AS [tables],
    (SELECT s.name AS table_schema, o.name AS table_name, c.name AS column_name, c.column_id AS ordinal_position,
            COALESCE(bt.name, ty.name) AS data_type, c.max_length AS max_length, c.[precision] AS [precision], c.scale AS scale,
            c.is_nullable AS is_nullable, c.is_computed AS is_computed, ty.is_user_defined AS is_user_defined
       FROM sys.columns c
       JOIN sys.objects o ON o.object_id = c.object_id
       JOIN sys.schemas s ON s.schema_id = o.schema_id
       JOIN sys.types ty ON ty.user_type_id = c.user_type_id
       LEFT JOIN sys.types bt ON bt.user_type_id = c.system_type_id
      WHERE o.type IN ('U', 'V') AND o.is_ms_shipped = 0
        AND (@only_schema IS NULL OR s.name = @only_schema)
      ORDER BY s.name, o.name, c.column_id
        FOR JSON PATH, INCLUDE_NULL_VALUES) AS [columns],
    (SELECT x.table_schema, x.table_name, x.constraint_name, x.constraint_type, x.column_name, x.ordinal_position,
            x.ref_schema, x.ref_table, x.ref_column, x.is_enabled, x.is_validated, x.has_filter
       FROM (SELECT s.name AS table_schema, o.name AS table_name, COALESCE(kc.name, i.name) AS constraint_name,
                    CASE WHEN i.is_primary_key = 1 THEN 'PRIMARY KEY' WHEN i.is_unique_constraint = 1 THEN 'UNIQUE'
                         ELSE 'UNIQUE INDEX' END AS constraint_type,
                    c.name AS column_name, CAST(ic.key_ordinal AS int) AS ordinal_position,
                    CAST(NULL AS sysname) AS ref_schema, CAST(NULL AS sysname) AS ref_table,
                    CAST(NULL AS sysname) AS ref_column,
                    CAST(CASE WHEN i.is_disabled = 1 THEN 0 ELSE 1 END AS bit) AS is_enabled,
                    CAST(NULL AS bit) AS is_validated, i.has_filter AS has_filter
               FROM sys.indexes i
               JOIN sys.objects o ON o.object_id = i.object_id
               JOIN sys.schemas s ON s.schema_id = o.schema_id
               JOIN sys.index_columns ic ON ic.object_id = i.object_id AND ic.index_id = i.index_id
               JOIN sys.columns c ON c.object_id = ic.object_id AND c.column_id = ic.column_id
               LEFT JOIN sys.key_constraints kc ON kc.parent_object_id = i.object_id AND kc.unique_index_id = i.index_id
              WHERE i.is_unique = 1 AND i.is_hypothetical = 0 AND ic.key_ordinal > 0
                AND o.type = 'U' AND o.is_ms_shipped = 0
                AND (@only_schema IS NULL OR s.name = @only_schema)
             UNION ALL
             SELECT s.name, o.name, fk.name, 'FOREIGN KEY', pc.name, CAST(fkc.constraint_column_id AS int),
                    rs.name, ro.name, rc.name,
                    CAST(CASE WHEN fk.is_disabled = 1 THEN 0 ELSE 1 END AS bit),
                    CAST(CASE WHEN fk.is_not_trusted = 1 THEN 0 ELSE 1 END AS bit),
                    CAST(0 AS bit)
               FROM sys.foreign_keys fk
               JOIN sys.foreign_key_columns fkc ON fkc.constraint_object_id = fk.object_id
               JOIN sys.objects o ON o.object_id = fk.parent_object_id
               JOIN sys.schemas s ON s.schema_id = o.schema_id
               JOIN sys.columns pc ON pc.object_id = fkc.parent_object_id AND pc.column_id = fkc.parent_column_id
               LEFT JOIN sys.objects ro ON ro.object_id = fkc.referenced_object_id
               LEFT JOIN sys.schemas rs ON rs.schema_id = ro.schema_id
               LEFT JOIN sys.columns rc ON rc.object_id = fkc.referenced_object_id AND rc.column_id = fkc.referenced_column_id
              WHERE o.is_ms_shipped = 0
                AND (@only_schema IS NULL OR s.name = @only_schema)) x
      ORDER BY x.table_schema, x.table_name, x.constraint_name, x.ordinal_position
        FOR JSON PATH, INCLUDE_NULL_VALUES) AS [constraints]
    FOR JSON PATH, WITHOUT_ARRAY_WRAPPER, INCLUDE_NULL_VALUES);
SELECT @export AS krusgraph_export;
"""

POSTGRES_SQL = """-- Krusgraph database export for PostgreSQL (rounds DBEXP1, DBRUN1; format krusgraph-db-export, version 1)
-- Read-only, and run in a READ ONLY transaction. It reads catalogs only: pg_namespace, pg_class (reltuples: the row
-- estimate the planner keeps), pg_attribute, pg_type, pg_constraint, pg_index and pg_inherits. It reads no row of any
-- table, writes nothing, creates nothing and connects to nothing. Read it before you run it. PostgreSQL 12 or later
-- (run on 16 only; see docs/DB-EXPORT.md).
--
--   psql -X -q -A -t -v ON_ERROR_STOP=1 -d <database> -f krusgraph-export-postgres.sql -o krusgraph-export.json
--
-- One schema only: replace NULL in "params" below with its name in single quotes.
-- The role needs to connect, nothing more: these catalogs show every table to every role.
-- A tool that shows only the last statement's result: run the WITH ... SELECT without BEGIN and COMMIT.
-- Exact row counts are left out on purpose: they read every row. Krusgraph's plan gives a separate counting query
-- (after_landing.source_sql) to run when you accept that.
BEGIN TRANSACTION READ ONLY;
WITH RECURSIVE params AS (
    SELECT CAST(NULL AS text) AS only_schema
),
rels AS (
    SELECT c.oid, n.nspname AS table_schema, c.relname AS table_name, c.relkind
      FROM pg_catalog.pg_class c
      JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
     CROSS JOIN params
     WHERE c.relkind IN ('r', 'p', 'v', 'm', 'f') AND NOT c.relispartition
       AND n.nspname NOT IN ('pg_catalog', 'information_schema')
       AND n.nspname NOT LIKE 'pg\\_toast%' AND n.nspname NOT LIKE 'pg\\_temp%'
       AND (params.only_schema IS NULL OR n.nspname = params.only_schema)
),
parts AS (
    SELECT r.oid AS root, r.oid AS part, CAST('p' AS "char") AS relkind
      FROM rels r
     WHERE r.relkind = 'p'
    UNION ALL
    SELECT p.root, ch.oid, ch.relkind
      FROM parts p
      JOIN pg_catalog.pg_inherits ih ON ih.inhparent = p.part
      JOIN pg_catalog.pg_class ch ON ch.oid = ih.inhrelid
     WHERE p.relkind = 'p'
),
est AS (
    SELECT c.oid, CASE WHEN c.reltuples < 0 THEN NULL
                       WHEN c.reltuples = 0 AND CAST(current_setting('server_version_num') AS int) < 140000 THEN NULL
                       ELSE CAST(c.reltuples AS bigint) END AS estimate
      FROM pg_catalog.pg_class c
     WHERE c.relkind IN ('r', 'm', 'f')
),
tbl AS (
    SELECT r.table_schema, r.table_name,
           CASE r.relkind WHEN 'r' THEN 'BASE TABLE' WHEN 'p' THEN 'PARTITIONED TABLE' WHEN 'v' THEN 'VIEW'
                          WHEN 'm' THEN 'MATERIALIZED VIEW' ELSE 'FOREIGN TABLE' END AS table_type,
           CASE WHEN r.relkind = 'p' THEN (SELECT CASE WHEN bool_or(e.estimate IS NULL) THEN NULL
                                                       ELSE CAST(COALESCE(SUM(e.estimate), 0) AS bigint) END
                                             FROM parts p JOIN est e ON e.oid = p.part
                                            WHERE p.root = r.oid)
                WHEN r.relkind IN ('r', 'm') THEN (SELECT e.estimate FROM est e WHERE e.oid = r.oid)
                ELSE NULL END AS row_count,
           r.relkind <> 'p' AND EXISTS (SELECT 1 FROM pg_catalog.pg_inherits ih WHERE ih.inhparent = r.oid) AS has_children,
           EXISTS (SELECT 1 FROM pg_catalog.pg_inherits ih WHERE ih.inhrelid = r.oid) AS is_child
      FROM rels r
),
typed AS (
    SELECT a.attrelid, a.attnum, a.atttypid AS typid, a.atttypmod AS typmod, a.attnotnull AS not_null
      FROM pg_catalog.pg_attribute a
      JOIN rels r ON r.oid = a.attrelid
     WHERE a.attnum > 0 AND NOT a.attisdropped
    UNION ALL
    SELECT d.attrelid, d.attnum, ty.typbasetype, ty.typtypmod, d.not_null OR ty.typnotnull
      FROM typed d
      JOIN pg_catalog.pg_type ty ON ty.oid = d.typid
     WHERE ty.typtype = 'd'
),
col AS (
    SELECT r.table_schema, r.table_name, a.attname AS column_name, CAST(a.attnum AS int) AS ordinal_position,
           CASE WHEN tn.nspname = 'pg_catalog' THEN format_type(d.typid, d.typmod)
                WHEN el.oid IS NOT NULL THEN el.typname || '[]' ELSE CAST(ty.typname AS text) END AS data_type,
           NOT d.not_null AS is_nullable, a.attgenerated <> '' AS is_generated
      FROM typed d
      JOIN rels r ON r.oid = d.attrelid
      JOIN pg_catalog.pg_attribute a ON a.attrelid = d.attrelid AND a.attnum = d.attnum
      JOIN pg_catalog.pg_type ty ON ty.oid = d.typid AND ty.typtype <> 'd'
      JOIN pg_catalog.pg_namespace tn ON tn.oid = ty.typnamespace
      LEFT JOIN pg_catalog.pg_type el ON el.oid = ty.typelem AND ty.typlen = -1 AND ty.typcategory = 'A'
),
con AS (
    SELECT r.table_schema, r.table_name, k.conname AS constraint_name,
           CASE k.contype WHEN 'p' THEN 'PRIMARY KEY' WHEN 'u' THEN 'UNIQUE' ELSE 'FOREIGN KEY' END AS constraint_type,
           a.attname AS column_name, CAST(u.ord AS int) AS ordinal_position,
           rn.nspname AS ref_schema, rc.relname AS ref_table, ra.attname AS ref_column,
           CAST(NULL AS boolean) AS is_enabled, k.convalidated AS is_validated, false AS has_filter,
           k.condeferrable AS is_deferrable
      FROM pg_catalog.pg_constraint k
      JOIN rels r ON r.oid = k.conrelid
     CROSS JOIN LATERAL unnest(k.conkey, k.confkey) WITH ORDINALITY AS u(attnum, refnum, ord)
      JOIN pg_catalog.pg_attribute a ON a.attrelid = k.conrelid AND a.attnum = u.attnum
      LEFT JOIN pg_catalog.pg_class rc ON rc.oid = k.confrelid
      LEFT JOIN pg_catalog.pg_namespace rn ON rn.oid = rc.relnamespace
      LEFT JOIN pg_catalog.pg_attribute ra ON ra.attrelid = k.confrelid AND ra.attnum = u.refnum
     WHERE k.contype IN ('p', 'u', 'f') AND k.conparentid = 0
    UNION ALL
    SELECT r.table_schema, r.table_name, ic.relname, 'UNIQUE INDEX', a.attname, CAST(u.ord AS int),
           NULL, NULL, NULL, i.indisvalid, NULL, i.indpred IS NOT NULL, NULL
      FROM pg_catalog.pg_index i
      JOIN rels r ON r.oid = i.indrelid
      JOIN pg_catalog.pg_class ic ON ic.oid = i.indexrelid
     CROSS JOIN LATERAL unnest(CAST(i.indkey AS smallint[])) WITH ORDINALITY AS u(attnum, ord)
      JOIN pg_catalog.pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = u.attnum
     WHERE i.indisunique AND i.indexprs IS NULL AND u.ord <= i.indnkeyatts
       AND NOT EXISTS (SELECT 1 FROM pg_catalog.pg_constraint k2
                        WHERE k2.conindid = i.indexrelid AND k2.contype IN ('p', 'u'))
)
SELECT json_build_object(
    'format', 'krusgraph-db-export',
    'version', 1,
    'engine', 'postgres',
    'database', current_database(),
    'server_version', current_setting('server_version_num'),
    'tables', COALESCE((SELECT json_agg(t ORDER BY t.table_schema, t.table_name) FROM tbl t), CAST('[]' AS json)),
    'columns', COALESCE((SELECT json_agg(c ORDER BY c.table_schema, c.table_name, c.ordinal_position) FROM col c),
                        CAST('[]' AS json)),
    'constraints', COALESCE((SELECT json_agg(k ORDER BY k.table_schema, k.table_name, k.constraint_name,
                                             k.ordinal_position) FROM con k), CAST('[]' AS json))
) AS krusgraph_export;
COMMIT;
"""

SCRIPTS = {"sqlserver": SQLSERVER_SQL, "postgres": POSTGRES_SQL}
FILE_NAMES = {"sqlserver": "krusgraph-export-sqlserver.sql", "postgres": "krusgraph-export-postgres.sql"}
# What the scripts read, the only objects they name (tests/test_dbexp1_db_export.py parses each script and checks).
READS = {
    "sqlserver": ("sys.schemas", "sys.objects", "sys.tables", "sys.columns", "sys.types", "sys.indexes", "sys.index_columns",
                  "sys.key_constraints", "sys.foreign_keys", "sys.foreign_key_columns", "sys.partitions"),
    "postgres": ("pg_catalog.pg_namespace", "pg_catalog.pg_class", "pg_catalog.pg_attribute", "pg_catalog.pg_type",
                 "pg_catalog.pg_constraint", "pg_catalog.pg_index", "pg_catalog.pg_inherits"),
}


def script(engine: str) -> str:
    """The export script to hand to the database administrator, as text."""
    return SCRIPTS[_engine(engine)]


def _engine(engine) -> str:
    e = str(engine or "").strip().lower()
    if e not in ENGINES:
        raise ValueError(f"engine must be one of {', '.join(ENGINES)}, not {engine!r}")
    return e


# ------------------------------------------------------------------------------------------------------ the format

TOP = {"format", "version", "engine", "database", "server_version", "server_edition", "sees_all_metadata", "tables", "columns", "constraints"}
FIELDS = {
    "sqlserver": {
        "tables": ("table_schema", "table_name", "table_type", "row_count", "temporal_type", "is_memory_optimized",
                   "is_external", "has_clustered_columnstore"),
        "columns": ("table_schema", "table_name", "column_name", "ordinal_position", "data_type", "max_length", "precision",
                    "scale", "is_nullable", "is_computed", "is_user_defined"),
        "constraints": ("table_schema", "table_name", "constraint_name", "constraint_type", "column_name", "ordinal_position",
                        "ref_schema", "ref_table", "ref_column", "is_enabled", "is_validated", "has_filter"),
    },
    "postgres": {
        "tables": ("table_schema", "table_name", "table_type", "row_count", "has_children", "is_child"),
        "columns": ("table_schema", "table_name", "column_name", "ordinal_position", "data_type", "is_nullable", "is_generated"),
        "constraints": ("table_schema", "table_name", "constraint_name", "constraint_type", "column_name", "ordinal_position",
                        "ref_schema", "ref_table", "ref_column", "is_enabled", "is_validated", "has_filter", "is_deferrable"),
    },
}
TABLE_TYPES = {"BASE TABLE": "table", "VIEW": "view", "PARTITIONED TABLE": "table", "MATERIALIZED VIEW": "materialized view",
               "FOREIGN TABLE": "foreign"}
CONSTRAINT_TYPES = ("PRIMARY KEY", "UNIQUE", "UNIQUE INDEX", "FOREIGN KEY")
INCOMPLETE = ("the export may lack tables: the login that ran it has no VIEW DEFINITION on the database, and SQL Server leaves out, "
              "without an error, each table the login has no permission on. Run it again after GRANT VIEW DEFINITION TO <user>, or "
              "check the list of tables by hand")
NO_VIEW_SQL = "the export holds no view definition: rebuild the view in Fabric from its source by hand"


@dataclass
class ExportModel(md.SourceModel):
    """migrate.metadata.SourceModel with what a database export adds: the engine's version, each declared constraint's
    status, the computed columns, and what the reader found that a person should read."""
    database: str | None = None
    server_version: int | None = None            # SQL Server ProductMajorVersion (13 = 2016 ... 17 = 2025); PostgreSQL server_version_num
    server_edition: int | None = None            # SQL Server EngineEdition (5 Azure SQL Database, 8 Azure SQL Managed Instance)
    constraints: list[dict] = field(default_factory=list)
    computed: dict[str, list[str]] = field(default_factory=dict)   # table -> generated / computed columns
    user_types: dict[str, list[str]] = field(default_factory=dict)  # SQL Server: table -> columns of an alias or CLR type
    sees_all: bool | None = None                 # SQL Server: the login has VIEW DEFINITION on the database (None: not in the file)
    findings: list[str] = field(default_factory=list)
    layout: list = field(default_factory=list, repr=False)       # DBPATH1: every column row of the schema as exported (dbcount.py)
    n_objects: int = 0                           # DBPATH1: the tables and views the file lists in this schema
    format: str = "krusgraph-db-export"


def is_export(doc) -> bool:
    """True when `doc` (parsed JSON, or a {file name: text} upload holding one) is a Krusgraph database export."""
    if isinstance(doc, dict) and doc.get("format") == FORMAT:
        return True
    if isinstance(doc, dict) and len(doc) == 1:
        body = next(iter(doc.values()))
        if isinstance(body, str) and body.lstrip("\ufeff").lstrip()[:1] == "{":
            try:
                return json.loads(body.lstrip("\ufeff")).get("format") == FORMAT
            except (ValueError, AttributeError):
                return False
        return isinstance(body, dict) and body.get("format") == FORMAT
    return False


def as_read(export) -> dict | None:
    """The export's one object as read, or None when `export` is not a Krusgraph database export (MIGREP1's digest)."""
    try:
        doc = _text_of(export)[0]
    except (ExportError, OSError, UnicodeDecodeError):
        return None
    return doc if isinstance(doc, dict) and doc.get("format") == FORMAT else None


def _limit() -> int:
    from ..migration_tools import MAX_EXPORT_BYTES
    return MAX_EXPORT_BYTES


def _decode(data: bytes, where: str) -> str:
    """UTF-8, or UTF-16 with its byte-order mark (sqlcmd -u). Anything else is refused: guessing a code page changes names."""
    try:
        return data.decode("utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig")
    except UnicodeDecodeError:
        raise ExportError(f"{where}: not UTF-8. Run sqlcmd with -f o:65001 (or -u), so that names keep their letters") from None


def _text_of(export) -> tuple[object, str]:
    """(parsed document or CSV text, where it came from), refusing anything over the migration tools' limit unread."""
    limit = _limit()
    if isinstance(export, Path) or (isinstance(export, str) and "\n" not in export.strip()
                                    and export.lstrip("\ufeff").lstrip()[:1] not in ("{", "[") and export.strip()):
        p = Path(export)
        if not p.is_file():
            raise ExportError(f"{p}: no such file (the export is one file, the one the script printed)")
        if p.stat().st_size > limit:
            raise ExportError(f"{p}: over {limit} bytes; export one schema (the script's only_schema)")
        raw, where = _decode(p.read_bytes(), str(p)), str(p)
    elif isinstance(export, dict):
        if export.get("format") == FORMAT:
            raw, where = export, "the export"
        elif len(export) == 1:
            name, body = next(iter(export.items()))
            raw, where = body, str(name)
        else:
            raise ExportError("the export is one file: give {\"krusgraph-export.json\": \"<the file's text>\"}")
    elif isinstance(export, str):
        raw, where = export, "the export"
    else:
        raise ExportError("give the export as the file's text, the file's path, or {file name: text}")
    size = len(raw.encode("utf-8")) if isinstance(raw, str) else len(json.dumps(raw, default=str).encode("utf-8"))
    if size > limit:
        raise ExportError(f"{where}: over {limit} bytes; export one schema (the script's only_schema)")
    if isinstance(raw, str):
        text = raw.lstrip("\ufeff").strip()
        if not text:
            raise ExportError(f"{where}: the file is empty")
        if text[:1] not in ("{", "["):
            return text, where                    # perhaps round B2's CSV (connect_export); _from_b2 decides
        try:
            raw = json.loads(text)
        except json.JSONDecodeError as e:
            raise ExportError(f"{where}: not valid JSON ({e.msg} at line {e.lineno}, column {e.colno}); save the script's "
                              "output unchanged (sqlcmd needs -y 0, or the JSON is cut)") from None
    if not isinstance(raw, dict):
        raise ExportError(f"{where}: the export is one JSON object")
    return raw, where


def _bool(v, what):
    if v is None or isinstance(v, bool):
        return v
    if v in (0, 1):
        return bool(v)
    if isinstance(v, str) and v.strip().lower() in ("true", "false", "t", "f", "yes", "no", "y", "n", "0", "1"):
        return v.strip().lower() in ("true", "t", "yes", "y", "1")
    raise ExportError(f"{what}: {v!r} is not true or false")


def _int(v, what):
    if v is None or v == "":
        return None
    if isinstance(v, bool):
        raise ExportError(f"{what}: {v!r} is not a number")
    try:
        f = float(v)
        whole = int(f)
    except (TypeError, ValueError, OverflowError):
        raise ExportError(f"{what}: {str(v)[:40]!r} is not a number") from None
    if f != whole:
        raise ExportError(f"{what}: {v!r} is not a whole number")
    return whole


def _name(v, what):
    if not isinstance(v, str) or not v.strip():
        raise ExportError(f"{what}: no name")
    return v


def _rows(doc: dict, kind: str, engine: str, where: str) -> list[dict]:
    rows = doc.get(kind)
    if rows is None:
        return []
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise ExportError(f"{where}: {kind} must be a list of objects, one per row")
    allowed = FIELDS[engine][kind]
    out = []
    for i, r in enumerate(rows, 1):
        got = {str(k).strip().lower(): v for k, v in r.items()}
        extra = sorted(set(got) - set(allowed))
        if extra:
            raise ExportError(f"{where}: {kind} row {i} has field(s) the script does not write: {extra}. The export holds "
                              "names, types, keys and estimated rows only; run the script unchanged")
        out.append({f: got.get(f) for f in allowed})
    return out


def _type_sqlserver(r: dict) -> str:
    t = str(r["data_type"]).lower()
    n, p, s = _int(r.get("max_length"), "max_length"), _int(r.get("precision"), "precision"), _int(r.get("scale"), "scale")
    if t in ("varchar", "char", "varbinary", "binary", "nvarchar", "nchar") and n is not None:
        size = "max" if n == -1 else (n // 2 if t in ("nvarchar", "nchar") else n)
        return f"{t}({size})"
    if t in ("decimal", "numeric") and p is not None:
        return f"{t}({p},{s or 0})"
    if t in ("datetime2", "datetimeoffset", "time") and s is not None:
        return f"{t}({s})"
    return t


def _type_postgres(r: dict) -> str:
    """The type as format_type wrote it (a domain's base type, an array as text[], a user-defined type's own name)."""
    return str(r["data_type"])


def _by_case(names) -> dict[str, str]:
    """{name left out: name kept} for names that differ by case only. The plan compares names without case, so it takes
    one of them: the lower-case spelling when there is one (PostgreSQL's own for an unquoted name), else the first."""
    groups: dict = {}
    for n in sorted(set(names)):
        groups.setdefault(n.lower(), []).append(n)
    out = {}
    for low, g in groups.items():
        keep = low if low in g else g[0]
        out.update({n: keep for n in g if n != keep})
    return out


def _one_spelling(m: "ExportModel", tables: list, columns: list, cons: list) -> tuple[list, list, list]:
    """The rows without the tables and columns that _by_case leaves out, and without the constraints that name one: read
    together, one table would get the other's keys. Each is a finding."""
    lost = _by_case(r["table_name"] for r in tables)
    for n, keep in lost.items():
        m.findings.append(f"{n}: its name differs from {keep} by case only, and the plan compares names without case: {n}, its "
                          "columns and its constraints are left out. Plan it by hand")
        m.ignored.append({"what": f"table {n}", "why": f"its name differs from {keep} by case only"})
    columns = [r for r in columns if r["table_name"] not in lost]
    per: dict = {}
    for r in columns:
        per.setdefault(r["table_name"], []).append(str(r["column_name"]))
    gone = {(t, c): k for t, cs in per.items() for c, k in _by_case(cs).items()}
    for (t, c), keep in gone.items():
        m.findings.append(f"{t}.{c}: its name differs from {keep} by case only, and the plan compares names without case: the "
                          "column and the constraints on it are left out. Plan it by hand")
        m.ignored.append({"what": f"column {t}.{c}", "why": f"its name differs from {keep} by case only"})
    whole = lambda r: (r["table_name"], r.get("constraint_name"), r.get("constraint_type"))
    here = lambda r: r.get("ref_schema") in (None, "", m.schema)
    hit = {whole(r) for r in cons if (r["table_name"], r["column_name"]) in gone
           or (here(r) and (r.get("ref_table") in lost or (r.get("ref_table"), r.get("ref_column")) in gone))}
    for t, n, k in sorted((x for x in hit if x[0] not in lost), key=str):
        m.ignored.append({"what": f"{k} {n} on {t}", "why": "it names a table or column left out for its name (by case only)"})
    return ([r for r in tables if r["table_name"] not in lost],
            [r for r in columns if (r["table_name"], r["column_name"]) not in gone],
            [r for r in cons if r["table_name"] not in lost and whole(r) not in hit])


def read(export, engine: str, schema: str | None = None) -> ExportModel:
    """The export file -> ExportModel for one schema. `export`: the file's path, its text, the parsed object, or
    {file name: text}. `schema`: which schema to keep when the file holds more (None keeps the only one; two or more is
    an error that names them). Raises ExportError (a ValueError) with the reason when the file is not an export."""
    engine = _engine(engine)
    doc, where = _text_of(export)
    if isinstance(doc, str):
        return _from_b2(doc, engine, schema, where)
    if doc.get("format") != FORMAT:
        raise ExportError(f"{where}: not a Krusgraph database export (no \"format\": \"{FORMAT}\"); run the script from "
                          "docs/DB-EXPORT.md unchanged")
    if _int(doc.get("version"), "version") != VERSION:
        raise ExportError(f"{where}: export version {doc.get('version')!r}; this reader reads version {VERSION}")
    if str(doc.get("engine") or "").lower() != engine:
        raise ExportError(f"{where}: the file is a {doc.get('engine')!r} export, not {engine}; say source={doc.get('engine')}")
    extra = sorted(set(doc) - TOP)
    if extra:
        raise ExportError(f"{where}: entries the script does not write: {extra}; run the script unchanged")
    tables, columns, cons = (_rows(doc, k, engine, where) for k in ("tables", "columns", "constraints"))
    if why := md.too_many(tables, columns):
        raise ExportError(why)
    if not tables:
        raise ExportError(f"{where}: no tables: the signed-in role sees no table" + (" (it needs VIEW DEFINITION on the database)"
                          if engine == "sqlserver" else "") + ", or only_schema names none")
    for i, r in enumerate(tables, 1):
        _name(r["table_schema"], f"tables row {i}: table_schema")
        _name(r["table_name"], f"tables row {i}: table_name")
    schemas = sorted({r["table_schema"] for r in tables})
    if schema is None:
        if len(schemas) > 1:
            raise ExportError(f"the export holds {len(schemas)} schemas ({', '.join(schemas)}); say which one")
        schema = schemas[0]
    if schema.lower() not in {s.lower() for s in schemas}:
        raise ExportError(f"schema {schema!r} is not in the export (it has {', '.join(schemas)})")
    if schema not in schemas:                    # as written first: "Sales" and sales can both exist
        near = [s for s in schemas if s.lower() == schema.lower()]
        if len(near) > 1:
            raise ExportError(f"schema {schema!r}: the export has {', '.join(near)}; write the one you mean exactly")
        schema = near[0]
    same = lambda r: str(r.get("table_schema") or "") == schema
    m = ExportModel(source=engine, schema=schema, files=["tables", "columns", "constraints"], database=doc.get("database"),
                    server_version=_int(doc.get("server_version"), "server_version"),
                    server_edition=_int(doc.get("server_edition"), "server_edition"))

    if "sees_all_metadata" in doc and engine == "sqlserver":
        m.sees_all = bool(_bool(doc["sees_all_metadata"], "sees_all_metadata"))
        if not m.sees_all:
            m.findings.append(INCOMPLETE)
    m.other_schemas = sum(1 for r in tables if not same(r))
    m.layout, m.n_objects = [r for r in columns if same(r)], sum(1 for r in tables if same(r))
    tables, columns, cons = _one_spelling(m, *([r for r in rows if same(r)] for rows in (tables, columns, cons)))
    for i, r in enumerate(tables, 1):
        raw = str(r.get("table_type") or "BASE TABLE").upper()
        if raw not in TABLE_TYPES:
            raise ExportError(f"tables row {i}: table_type {raw!r}; the script writes {', '.join(TABLE_TYPES)}")
        t = md.SrcTable(schema=schema, name=r["table_name"], raw_type=raw, kind=TABLE_TYPES[raw],
                        row_count=_int(r.get("row_count"), f"tables row {i}: row_count"))
        if raw == "PARTITIONED TABLE":
            t.flags.append("partitioned")
        if str(r.get("temporal_type") or "").upper() == "HISTORY_TABLE":
            t.flags.append("temporal history")
        for flag, col in (("in-memory", "is_memory_optimized"), ("external", "is_external"),
                          ("clustered columnstore", "has_clustered_columnstore")):
            if _bool(r.get(col), f"tables row {i}: {col}"):
                t.flags.append(flag)
        if _bool(r.get("has_children"), f"tables row {i}: has_children"):
            t.flags.append("inheritance parent")
            m.findings.append(f"{t.name}: other tables inherit from it. A plain SELECT of it, the counting query's too, returns their rows as "
                              "well, but its keys and its estimated rows cover its own rows only (ONLY in the FROM reads those)")
        if raw == "FOREIGN TABLE":
            m.findings.append(f"{t.name}: a foreign table. The counting query reads it through its foreign server; take its lines out if "
                              "that server or your user mapping is not there, or the whole query fails")
        if _bool(r.get("is_child"), f"tables row {i}: is_child"):
            t.flags.append("inheritance child")
        m.tables[t.name] = t

    typer = _type_sqlserver if engine == "sqlserver" else _type_postgres
    for i, r in enumerate(sorted(columns, key=lambda r: (str(r["table_name"]), _int(r.get("ordinal_position"), "ordinal_position") or 0)), 1):
        _name(r["column_name"], f"columns row {i}: column_name")
        _name(r["data_type"], f"columns row {i}: data_type")
        t = m.table(r["table_name"])
        if t is None:
            m.ignored.append({"what": f"column {r['table_name']}.{r['column_name']}", "why": "its table is not in tables"})
            continue
        t.columns.append(md.SrcColumn(r["column_name"], typer(r).upper(), _bool(r.get("is_nullable"), f"columns row {i}: is_nullable")))
        gen = r.get("is_computed") if engine == "sqlserver" else r.get("is_generated")
        if _bool(gen, f"columns row {i}: computed"):
            m.computed.setdefault(t.name, []).append(r["column_name"])
        if _bool(r.get("is_user_defined"), f"columns row {i}: is_user_defined"):
            m.user_types.setdefault(t.name, []).append(r["column_name"])
        if _base(t.columns[-1].data_type) in ("FLOAT", "REAL", "DOUBLE PRECISION"):
            m.findings.append(f"{t.name}.{r['column_name']}: an approximate number ({typer(r)}). The counting query leaves its total out: "
                              "two engines round it differently")
    for t in m.tables.values():
        if not t.columns:
            m.findings.append(f"{t.name}: no columns in the export (" + ("the signed-in role may not see them)" if engine == "sqlserver" else
                              "it has none, or the file is incomplete: the script shows them to every role)"))

    _constraints(m, cons)
    return m


def _from_b2(text: str, engine: str, schema: str | None, where: str) -> ExportModel:
    """Round B2's SQL Server export (connect_export.EXPORT_SQL, INFORMATION_SCHEMA only) read the same way: tables,
    columns, PRIMARY and FOREIGN KEY; it has no unique index, no constraint status and no row estimate."""
    from .. import connect_export as ce
    if engine != "sqlserver":
        raise ExportError(f"{where}: not a Krusgraph database export (a JSON object with \"format\": \"{FORMAT}\")")
    try:
        rows = ce.rows(text)
    except ce.ExportError as e:
        raise ExportError(f"{where}: neither a Krusgraph database export (JSON) nor round B2's schema export (CSV): {e}") from None
    doc = {"format": FORMAT, "version": VERSION, "engine": "sqlserver", "tables": [], "columns": [], "constraints": []}
    seen = set()
    for r in rows:
        s = r["table_schema"] or "dbo"
        if r["kind"] == "column":
            if (s, r["table_name"]) not in seen:
                seen.add((s, r["table_name"]))
                doc["tables"].append({"table_schema": s, "table_name": r["table_name"], "table_type": "BASE TABLE"})
            doc["columns"].append({"table_schema": s, "table_name": r["table_name"], "column_name": r["column_name"],
                                   "ordinal_position": r["ordinal_position"], "data_type": r["data_type"] or "unknown"})
        else:
            doc["constraints"].append({"table_schema": s, "table_name": r["table_name"], "constraint_name": r["constraint_name"],
                                       "constraint_type": r["constraint_type"], "column_name": r["column_name"],
                                       "ordinal_position": r["ordinal_position"], "ref_schema": r["ref_schema"],
                                       "ref_table": r["ref_table"], "ref_column": r["ref_column"]})
    m = read(doc, engine, schema)
    m.files = ["schema export of round B2 (connect_export)"]
    m.findings.append("round B2's export: no unique indexes, no constraint status (disabled, not trusted) and no row "
                      "estimates; the script in docs/DB-EXPORT.md has them")
    return m


def _status(engine: str, ctype: str, enabled, validated, filtered) -> dict:
    """{enforced, state, says} for one declared constraint, in the engine's words."""
    if ctype == "FOREIGN KEY":
        if engine == "sqlserver":
            if enabled is False:
                return {"enforced": False, "state": "disabled",
                        "says": "disabled (is_disabled): not enforced; rows may break it"}
            if validated is False:
                return {"enforced": False, "state": "not trusted",
                        "says": "enabled but not trusted (is_not_trusted): new rows are checked, the rows already there "
                                "were not"}
            if enabled is None and validated is None:
                return {"enforced": None, "state": "status not exported", "says": "its status is not in the export"}
            return {"enforced": True, "state": "enforced", "says": "enforced (enabled and trusted)"}
        if validated is False:
            return {"enforced": False, "state": "NOT VALID",
                    "says": "NOT VALID (convalidated false): new rows are checked, the rows already there were not"}
        if validated is None:
            return {"enforced": None, "state": "status not exported", "says": "its status is not in the export"}
        return {"enforced": True, "state": "enforced", "says": "enforced (convalidated: the rows already there were checked)"}
    if filtered:
        return {"enforced": False, "state": "filtered",
                "says": f"a {'filtered' if engine == 'sqlserver' else 'partial'} unique index: unique only where its filter "
                        "holds, so not a key of the whole table"}
    if enabled is False:
        return {"enforced": False, "state": "disabled" if engine == "sqlserver" else "invalid",
                "says": f"{'disabled (is_disabled)' if engine == 'sqlserver' else 'invalid (indisvalid false)'}: not enforced"}
    return {"enforced": True, "state": "enforced", "says": "enforced"}


def _constraints(m: ExportModel, rows: list[dict]) -> None:
    groups: dict = {}
    for i, r in enumerate(rows, 1):
        ctype = str(r.get("constraint_type") or "").upper()
        if ctype not in CONSTRAINT_TYPES:
            raise ExportError(f"constraints row {i}: constraint_type {ctype!r}; the script writes {', '.join(CONSTRAINT_TYPES)}")
        _name(r["table_name"], f"constraints row {i}: table_name")
        _name(r["column_name"], f"constraints row {i}: column_name")
        key = (r["table_name"], str(r.get("constraint_name") or ""), ctype)
        g = groups.setdefault(key, {"cols": [], "enabled": _bool(r.get("is_enabled"), f"constraints row {i}: is_enabled"),
                                    "validated": _bool(r.get("is_validated"), f"constraints row {i}: is_validated"),
                                    "filtered": _bool(r.get("has_filter"), f"constraints row {i}: has_filter"),
                                    "deferrable": _bool(r.get("is_deferrable"), f"constraints row {i}: is_deferrable"),
                                    "ref_schema": r.get("ref_schema"), "ref_table": r.get("ref_table")})
        g["cols"].append((_int(r.get("ordinal_position"), f"constraints row {i}: ordinal_position") or 0, r["column_name"], r.get("ref_column")))
    for (table, name, ctype), g in sorted(groups.items(), key=lambda kv: (str(kv[0][0]).lower(), kv[0][2] != "PRIMARY KEY", kv[0][1])):
        t = m.table(table)
        st = _status(m.source, ctype, g["enabled"], g["validated"], g["filtered"])
        cols = [c for _, c, _ in sorted(g["cols"])]
        entry = {"table": table, "constraint": name or None, "type": ctype, "columns": cols, **st}
        if g["deferrable"]:
            entry["deferrable"] = True
        if t is None:
            m.ignored.append({"what": f"{ctype} {name} on {table}", "why": "its table is not in tables"})
            continue
        if ctype == "FOREIGN KEY":
            entry.update({"ref_table": g["ref_table"], "ref_columns": [rc for _, _, rc in sorted(g["cols"])]})
            m.constraints.append(entry)
            if not g["ref_table"]:
                entry["used"] = "no: the export does not name its target (the login may not see that table)"
                m.ignored.append({"what": f"foreign key {name} on {table}", "why": "the export does not name its target"})
                m.findings.append(f"{table}.{name}: a foreign key to a table that the login may not see: that table is not in the export")
                continue
            if g["ref_schema"] and g["ref_schema"] != m.schema:
                entry["used"] = f"no: it points into schema {g['ref_schema']}, outside this plan"
                m.ignored.append({"what": f"foreign key {name} on {table}", "why": f"it points into schema {g['ref_schema']}, outside this plan"})
                continue
            md._add_fk(m, table, name, g["ref_table"], g["ref_schema"], sorted(g["cols"]))
            continue
        if st["enforced"] is False:          # a filtered or disabled unique index is not a key of the whole table
            entry["used"] = "no: " + st["says"]
            m.ignored.append({"what": f"{ctype} {name} on {table} ({', '.join(cols)})", "why": st["says"]})
        elif ctype == "PRIMARY KEY":
            t.primary_key = cols
        else:
            t.uniques.append(cols)
        m.constraints.append(entry)
    for t in m.tables.values():                                    # foreign keys whose target has no key on those columns
        for fk in t.foreign_keys:
            ref = m.table(fk["ref_table"])
            if ref is None:
                continue
            want = sorted(str(c).lower() for c in fk["ref_columns"])
            keys = ([ref.primary_key] if ref.primary_key else []) + ref.uniques
            if not any(sorted(str(c).lower() for c in k) == want for k in keys):
                m.findings.append(
                    f"{t.name}.{fk['name'] or '+'.join(fk['columns'])} -> {ref.name}({', '.join(fk['ref_columns'])}): the export shows "
                    f"no enforced PRIMARY KEY or UNIQUE on {ref.name}({', '.join(fk['ref_columns'])}); {LABEL[m.source]} needs one "
                    "for a foreign key, so it is a " + ("filtered or disabled" if m.source == "sqlserver" else "partial or invalid")
                    + " index, or the file is incomplete. Not used as a link")
    for t in m.tables.values():
        if t.kind == "table" and not t.primary_key:
            m.findings.append(f"{t.name}: no declared primary key; " + ("its declared UNIQUE is used as its key" if t.uniques else
                              "Krusgraph's own rules look for one in the names (the plan's keys show what they found)"))


# ------------------------------------------------------------------------------------------------------ the pages

READ_ON = "2026-12-27"
L = "https://learn.microsoft.com/en-us"
# Read on READ_ON (round DBEXP1). page_date: the page's ms.date (updated_at in brackets). says: quoted short.
DOCS_OWN = {
    "mirror_sqlserver": {"url": f"{L}/fabric/mirroring/sql-server", "page_date": "2025-11-05 (updated 2026-07-06)", "read": READ_ON,
                         "says": "SQL Server 2016-2022 (Standard, Enterprise, Developer) through change data capture; SQL Server 2025 on "
                                 "premises with Azure Arc ('currently not supported for SQL Server 2025 instances running in an Azure "
                                 "Virtual Machine', nor on Linux); behind a firewall an on-premises or virtual network data gateway"},
    "mirror_sqlserver_limits": {"url": f"{L}/fabric/mirroring/sql-server-limitations", "page_date": "2026-05-15 (updated 2026-07-06)",
                                "read": READ_ON,
                                "says": "'You can mirror up to 1,000 tables'; 'When mirroring SQL Server 2016-2022, you can't mirror a table if "
                                        "it doesn't have a primary key'; not mirrored: temporal and ledger history tables, Always Encrypted, "
                                        "in-memory, graph and external tables, clustered columnstore indexes, tables with json or vector "
                                        "columns, tables whose primary key uses computed columns, user-defined types, geometry, geography, "
                                        "hierarchyid, sql_variant, timestamp, datetime2(7), datetimeoffset(7) or time(7); columns not "
                                        "replicated: CLR, vector, json, geometry, geography, hierarchyid, sql_variant, timestamp/rowversion, "
                                        "xml, user-defined types, image, text/ntext, computed columns; datetime2(7) and datetimeoffset(7) lose "
                                        "the seventh digit (and the offset); LOB columns over 1 MB are truncated to 1 MB; row-level security, "
                                        "object-level permissions and dynamic data masking are not propagated to OneLake"},
    "mirror_postgres": {"url": f"{L}/fabric/mirroring/azure-database-postgresql", "page_date": "2025-07-15 (updated 2026-05-21)",
                        "read": READ_ON,
                        "says": "the source is Azure Database for PostgreSQL flexible server, General Purpose or Memory Optimized; "
                                "'Burstable compute tier is not supported as source for mirroring'"},
    "mirror_postgres_limits": {"url": f"{L}/fabric/mirroring/azure-database-postgresql-limitations",
                               "page_date": "2026-02-27 (updated 2026-11-05; the page's footer says 2026-04-30)", "read": READ_ON,
                               "says": "PostgreSQL 14, 15, 16, 17 and 18; at most 1,000 tables; 'Mirroring isn't currently not supported for "
                                       "views, materialized views, foreign tables, toast tables or partitioned tables'; columns of these types "
                                       "are not mirrored: bit, varbit, box, cidr, circle, daterange, inet, int4range, int8range, interval, "
                                       "json, jsonb, line, lseg, macaddr, macaddr8, numrange, path, pg_lsn, pg_snapshot, point, polygon, "
                                       "tsquery, tsrange, tstzrange, tsvector, txid_snapshot, xml; numeric data over precision 38 'will appear "
                                       "as NULL'; 'Permissions defined in Azure Database for PostgreSQL flexible server aren't propagated'. "
                                       "The page does not say whether a table needs a primary key; the troubleshooting page does "
                                       "(mirror_postgres_troubleshoot)"},
    "copy_job_db": {"url": f"{L}/fabric/data-factory/copy-job-connectors", "page_date": "2026-11-09 (updated 2026-11-09)", "read": READ_ON,
                    "says": "SQL Server On-premises: source and destination, full load, watermark incremental, CDC source and destination; "
                            "PostgreSQL and Azure PostgreSQL: source and destination, full load, watermark incremental; neither "
                            "PostgreSQL connector is in the CDC table"},
    "sys_foreign_keys": {"url": f"{L}/sql/relational-databases/system-catalog-views/sys-foreign-keys-transact-sql",
                         "page_date": "2017-03-15 (updated 2026-10-19)", "read": READ_ON,
                         "says": "is_disabled: the FOREIGN KEY constraint is disabled; is_not_trusted: it hasn't been verified by the system"},
    "sys_partitions": {"url": f"{L}/sql/relational-databases/system-catalog-views/sys-partitions-transact-sql",
                       "page_date": "2023-10-25 (updated 2026-10-19)", "read": READ_ON,
                       "says": "rows: 'Indicates the approximate number of rows in this partition'; permissions: membership in the public role"},
    "sys_indexes": {"url": f"{L}/sql/relational-databases/system-catalog-views/sys-indexes-transact-sql",
                    "page_date": "2025-11-24 (updated 2026-10-19)", "read": READ_ON,
                    "says": "is_unique, is_primary_key, is_unique_constraint, is_disabled, is_hypothetical, has_filter; type 5 is a "
                            "clustered columnstore index"},
    "for_json": {"url": f"{L}/sql/relational-databases/json/format-query-results-as-json-with-for-json-sql-server",
                 "page_date": "2026-01-28 (updated 2026-10-19)", "read": READ_ON,
                 "says": "INCLUDE_NULL_VALUES keeps NULL properties; WITHOUT_ARRAY_WRAPPER gives one object; 'A large result set splits the "
                         "long JSON string across multiple rows' (the script assigns it to one nvarchar(max) variable)"},
    "sqlcmd": {"url": f"{L}/sql/tools/sqlcmd/sqlcmd-utility", "page_date": "2026-10-10 (updated 2026-10-20)", "read": READ_ON,
               "says": "-y sets SQLCMDMAXVARTYPEWIDTH, default 256 characters for nvarchar(max) ('-y 0' with caution); -h -1 prints no "
                       "headers (sqlcmd refuses it with -y 0: seen in round DBRUN2, not on the page); -f o:65001 output code page; -i input file; -o output file; -W 'Can't be used with the -y or -Y options'"},
}


def docs() -> dict:
    """The pages this plan rests on: these, and MG1's pages it shares (the decision guide, the data types, the T-SQL
    surface, table constraints, the migration assistant and overview)."""
    from . import plan as _plan
    shared = ("decision_guide", "data_types", "tsql", "table_constraints", "migration_assistant", "migration_overview")
    return {**{k: dict(_plan.DOCS[k]) for k in shared}, **{k: dict(v) for k, v in DOCS_OWN.items()},
            **{k: dict(v) for k, v in dbland.DOCS.items()}}


def cite(doc: str) -> dict:
    d = docs()[doc]
    return {"doc": doc, "source": d["url"], "read": d["read"]}


MIRRORING = {
    "sqlserver": [
        {"what": "tables with a primary key", "carried": "yes: rows replicated into OneLake (SQL Server 2016-2022 through CDC; 2025 "
                                                         "through the change feed)", "doc": "mirror_sqlserver"},
        {"what": "tables without a primary key", "carried": "not on SQL Server 2016-2022; the page does not say for 2025", "doc": "mirror_sqlserver_limits"},
        {"what": "temporal and ledger history, in-memory, graph and external tables, clustered columnstore", "carried": "no",
         "doc": "mirror_sqlserver_limits"},
        {"what": "json, vector, xml, geometry, geography, hierarchyid, sql_variant, rowversion, CLR and user-defined type columns; "
                 "computed columns", "carried": "no: the column is not replicated (json or vector: the table is not mirrored)",
         "doc": "mirror_sqlserver_limits"},
        {"what": "more than 1,000 tables", "carried": "no: at most 1,000 tables", "doc": "mirror_sqlserver_limits"},
        {"what": "row-level security, object-level permissions, dynamic data masking", "carried": "no: 'not currently propagated'",
         "doc": "mirror_sqlserver_limits"},
        {"what": "views, primary, unique and foreign keys", "carried": "not stated on the mirroring pages: Krusgraph takes the keys from "
                                                                         "the export, not from the mirrored database", "doc": "mirror_sqlserver_limits"},
    ],
    "postgres": [
        {"what": "tables of Azure Database for PostgreSQL flexible server (14-18, not Burstable)", "carried": "yes: rows replicated into OneLake",
         "doc": "mirror_postgres_limits"},
        {"what": "PostgreSQL that is not Azure Database for PostgreSQL flexible server", "carried": "not by mirroring (the pages read name "
                                                                                                   "only the flexible server): Copy job",
         "doc": "mirror_postgres"},
        {"what": "views, materialized views, foreign tables, partitioned tables", "carried": "no", "doc": "mirror_postgres_limits"},
        {"what": "json, jsonb, xml, interval, range, network, geometric, bit and text-search columns", "carried": "no: the column is not mirrored",
         "doc": "mirror_postgres_limits"},
        {"what": "tables without a primary key", "carried": "yes with a unique index without NULLs; with none, only with REPLICA IDENTITY FULL, at a "
                                                              "cost to the source", "doc": "mirror_postgres_troubleshoot"},
        {"what": "arrays, enums and other types of your own", "carried": "not in the page's list of supported types", "doc": "mirror_postgres_troubleshoot"},
        {"what": "numeric values over precision 38", "carried": "no: 'will appear as NULL'", "doc": "mirror_postgres_limits"},
        {"what": "more than 1,000 tables", "carried": "no: at most 1,000 tables", "doc": "mirror_postgres_limits"},
        {"what": "permissions", "carried": "no: 'aren't propagated'", "doc": "mirror_postgres_limits"},
        {"what": "primary, unique and foreign keys", "carried": "not stated on the mirroring pages: Krusgraph takes them from the export",
         "doc": "mirror_postgres_limits"},
    ],
}

ROUTES = {
    "sqlserver": [
        {"what": "Fabric Migration Assistant for Data Warehouse", "says": "lists SQL Server and other SQL Database Engine platforms as a "
         "source (for a move into a Warehouse)", "doc": "migration_assistant"},
        {"what": "Fabric migration overview", "says": "has guides for SQL Server and Azure SQL Database", "doc": "migration_overview"},
        {"what": "keys in Fabric", "says": "PRIMARY KEY, UNIQUE and FOREIGN KEY only as NOT ENFORCED, added with ALTER TABLE", "doc": "table_constraints"},
    ],
    "postgres": [
        {"what": "Fabric Migration Assistant for Data Warehouse", "says": "PostgreSQL is not listed", "doc": "migration_assistant"},
        {"what": "keys in Fabric", "says": "PRIMARY KEY, UNIQUE and FOREIGN KEY only as NOT ENFORCED, added with ALTER TABLE", "doc": "table_constraints"},
    ],
}

NOT_DONE = [
    "connects to nothing: no SQL Server, PostgreSQL or Fabric connection is opened by the plan; the file is the customer's export",
    "reads no row: the export holds names, types, declared keys with their status and the engine's own row estimates",
    "creates nothing in Fabric: no mirrored database, Copy job, gateway, table or view (dry run only)",
    "moves no rows; Fabric's mirroring or Copy job does, set up by a person",
    "translates no view, stored procedure, trigger or job: the export holds no definitions",
    "applies no security: permissions, row-level security and masking are listed for a person",
    "counts prove counts: equal row counts, key counts and totals do not prove that every value is equal",
]

_SQLSERVER_NO_COLUMN = ("CLR", "VECTOR", "JSON", "GEOMETRY", "GEOGRAPHY", "HIERARCHYID", "SQL_VARIANT", "TIMESTAMP", "ROWVERSION",
                        "XML", "IMAGE", "TEXT", "NTEXT")
_SQLSERVER_NO_TABLE = ("JSON", "VECTOR")
_SQLSERVER_NO_PK = ("GEOMETRY", "GEOGRAPHY", "HIERARCHYID", "SQL_VARIANT", "TIMESTAMP", "ROWVERSION")
_POSTGRES_NO_COLUMN = ("BIT", "BIT VARYING", "VARBIT", "BOX", "CIDR", "CIRCLE", "DATERANGE", "INET", "INT4RANGE", "INT8RANGE",
                       "INTERVAL", "JSON", "JSONB", "LINE", "LSEG", "MACADDR", "MACADDR8", "NUMRANGE", "PATH", "PG_LSN", "PG_SNAPSHOT",
                       "POINT", "POLYGON", "TSQUERY", "TSRANGE", "TSTZRANGE", "TSVECTOR", "TXID_SNAPSHOT", "XML")


def _base(t: str) -> str:
    return re.split(r"[(\[]", (t or "").strip().upper(), maxsplit=1)[0].strip()


def _scale(t: str) -> int | None:
    x = re.search(r"\((\d+)\)\s*$", t or "")
    return int(x.group(1)) if x else None


def column_findings(m: ExportModel, t: md.SrcTable) -> list[dict]:
    """The columns that do not land plainly by mirroring, with the page that says so."""
    out = []
    computed = {c.lower() for c in m.computed.get(t.name, [])}
    for c in t.columns:
        b, why = _base(c.data_type), None
        if m.source == "sqlserver":
            if c.name.lower() in computed:
                why = "a computed column: mirroring does not replicate it; recompute it in Fabric (a view or the silver notebook)"
            elif c.name in m.user_types.get(t.name, []):
                why = f"a user-defined type (over {c.data_type}): mirroring does not replicate user-defined types"
            elif dbland.azure(m) and (b in dbland.NOT_ON_AZURE_LIST or (b == "VECTOR" and m.server_edition == dbland.MANAGED_INSTANCE)):
                why = f"{b}: the page does not list this type among the columns it leaves out, nor say that it carries it: try it on this table first"
            elif b in _SQLSERVER_NO_COLUMN:
                why = f"{b}: mirroring does not replicate this type" + (" (and a table with it is not mirrored)" if b in _SQLSERVER_NO_TABLE else "")
            elif b in ("DATETIME2", "DATETIMEOFFSET", "TIME") and (_scale(c.data_type) is None or _scale(c.data_type) == 7):
                why = f"{c.data_type}: Delta keeps six fractional digits; the seventh is trimmed" + (" and the offset is lost" if b == "DATETIMEOFFSET" else "")
            elif "(MAX)" in c.data_type.upper():
                why = f"{c.data_type}: a value over 1 MB is truncated to 1 MB by mirroring"
            doc = dbland.limits_doc(m)
        else:
            if c.name.lower() in computed:
                why = "a generated column: the mirroring pages do not say how it is carried (not stated); its expression is not in the export"
            elif b in _POSTGRES_NO_COLUMN or b.endswith("RANGE") or b.startswith("INTERVAL"):
                why = f"{b.lower()}: mirroring does not replicate this type"
            elif b == "NUMERIC" and (_scale(c.data_type) is None and "," not in c.data_type):
                why = "numeric without a declared precision: a value over precision 38 appears as NULL in the mirrored database"
            elif b == "NUMERIC" and re.match(r"NUMERIC\((\d+)", c.data_type) and int(re.match(r"NUMERIC\((\d+)", c.data_type).group(1)) > 38:
                why = f"{c.data_type}: a value over precision 38 appears as NULL in the mirrored database"
            doc = "mirror_postgres_limits"
            if why is None and (why := dbland.postgres_column(c)) is not None:          # DBPATH1: arrays, enums, your own types
                doc = "mirror_postgres_troubleshoot"
        if why:
            out.append({"column": c.name, "type": c.data_type, "short": b, "finding": why, **cite(doc)})
    return out


def landing(m: ExportModel, t: md.SrcTable) -> dict:
    """How this object can land in Fabric: {how, mirroring, alternative, rule, doc, note, source, read}. I4 is mirroring,
    I5 a Copy job (the rules of ingest_plan.py)."""
    out = _landing(m, t)
    return {**out, **cite(out["doc"])}


def _copy(engine: str) -> str:
    return ("Copy job (I5; SQL Server source: full load, watermark incremental, CDC)" if engine == "sqlserver"
            else "Copy job (I5; PostgreSQL source: full load, watermark incremental)")


def _landing(m: ExportModel, t: md.SrcTable) -> dict:
    f, e = set(t.flags), m.source
    if t.kind == "view":
        return {"how": "rebuild as a Fabric view (manual: the export holds no view definition)", "rule": "I4/I5 do not apply",
                "mirroring": "not supported (views)" if e == "postgres" or m.server_edition == dbland.MANAGED_INSTANCE else "not stated for views",
                "alternative": None, "doc": dbland.limits_doc(m),
                "note": "rebuild its logic on the landed tables; Krusgraph's create_views or gold views can draft views from the plan"}
    if e == "sqlserver":
        types = {c.name.lower(): _base(c.data_type) for c in t.columns}
        pk = [c.lower() for c in t.primary_key]
        computed = {c.lower() for c in m.computed.get(t.name, [])}
        blocked = sorted(f & {"temporal history", "in-memory", "external", "clustered columnstore"})
        whys = [f"{', '.join(blocked)} table"] if blocked else []
        whys += [f"a {b.lower()} column" for b in sorted({types[c] for c in types if types[c] in _SQLSERVER_NO_TABLE})]
        own = {c.lower() for c in m.user_types.get(t.name, [])}
        seventh = {c.name.lower() for c in t.columns if _base(c.data_type) in ("DATETIME2", "DATETIMEOFFSET", "TIME") and _scale(c.data_type) == 7}
        bad_pk = [c for c in pk if c in computed or c in own or c in seventh or types.get(c) in _SQLSERVER_NO_PK or types.get(c) == "UNKNOWN"]
        if bad_pk:
            whys.append(f"its primary key uses {', '.join(bad_pk)}, of a type mirroring does not take in a key")
        v, ed = m.server_version, m.server_edition
        if ed in (5, 8):                               # DBPATH1: the two Azure SQL databases have pages of their own
            return dbland.azure_landing(m, t, whys, dbland.copy_text(m))
        other = dbland.no_edition(m)
        if other is not None:
            return {**other, "how": other["how"] or _copy(e)}
        if not t.primary_key and (v is None or v < 17):
            whys.append("no primary key" + (" (SQL Server 2016-2022)" if v is not None else " (and the export does not say the version)"))
        if whys:
            return {"how": _copy(e), "rule": "I5", "mirroring": f"not supported ({'; '.join(whys)})", "alternative": None,
                    "doc": "mirror_sqlserver_limits", "note": "the limitations page lists " + "; ".join(whys) + " as not mirrored"}
        if v is not None and v < 13:
            return {"how": _copy(e), "rule": "I5", "mirroring": f"not supported (SQL Server major version {v}; the page lists 2016 and later)",
                    "alternative": None, "doc": "mirror_sqlserver", "note": "mirroring needs SQL Server 2016 or later"}
        how = "2025 through Azure Arc" if v == 17 else ("2016-2022 through change data capture" if v is not None else
                                                       "2016-2022 through change data capture, 2025 through Azure Arc")
        return {"how": "Mirroring (I4; SQL Server)", "rule": "I4", "mirroring": f"supported ({how})", "alternative": _copy(e),
                "doc": "mirror_sqlserver", "note": "on premises it needs an on-premises data gateway; change data capture is set up by a "
                                                   "sysadmin on 2016-2022; an ERP vendor may not allow it on its database: ask first"
                                                   + ("; EngineEdition 2 covers Standard and Web, and the page lists Standard only" if ed == 2 else "")}
    if t.kind == "materialized view" or "partitioned" in f or t.kind == "foreign":
        what = "materialized view" if t.kind == "materialized view" else ("partitioned table" if "partitioned" in f else "foreign table")
        return {"how": _copy(e) if t.kind != "foreign" else "land from the system it points to (manual)", "rule": "I5",
                "mirroring": f"not supported ({what})", "alternative": None, "doc": "mirror_postgres_limits",
                "note": f"the limitations page lists {what}s as not mirrored"}
    v = m.server_version
    if v is not None and not 140000 <= v < 190000:
        return {"how": _copy(e), "rule": "I5", "mirroring": f"not supported (server_version_num {v}; the page lists 14 to 18)",
                "alternative": None, "doc": "mirror_postgres_limits", "note": "mirroring takes PostgreSQL 14 to 18"}
    own = dbland.postgres_table(m, t, _copy(e))         # DBPATH1: the table's key and name
    if own is not None:
        return own
    return {"how": "Mirroring (I4; Azure Database for PostgreSQL flexible server), or " + _copy(e), "rule": "I4",
            "mirroring": "supported only from Azure Database for PostgreSQL flexible server (not Burstable)",
            "alternative": _copy(e), "doc": "mirror_postgres",
            "note": "the export does not say where PostgreSQL runs: on Azure Database for PostgreSQL flexible server mirror it; "
                    "anywhere else use a Copy job" + dbland.postgres_note(m, t)}


def manual_list(m: ExportModel, objects: list[dict], views: list[dict]) -> list[str]:
    out = [INCOMPLETE] if m.sees_all is False else []
    for o in objects:
        if "manual" in o["landing"]["how"] or (o["landing"].get("note") or "").endswith("(manual)"):
            out.append(f"{o['object']}: {o['landing']['how']}; {o['landing']['note']}")
        for c in o["column_findings"]:
            out.append(f"{o['object']}.{c['column']}: {c['short']} does not land as a plain column")
    out.append("Permissions, row-level security and dynamic data masking are not propagated to OneLake: set security in Fabric"
               if m.source == "sqlserver" else "PostgreSQL permissions are not propagated to OneLake: set security in Fabric")
    return out


# ------------------------------------------------------------------------------------------------------ the answer

def source_status(m: ExportModel) -> dict:
    """What the export says about each table and constraint, as the engine reports it (not counted by Krusgraph)."""
    tables = [{"table": t.name, "kind": t.kind, "estimated_rows": t.row_count, "primary_key": list(t.primary_key) or None,
               **({"flags": list(t.flags)} if t.flags else {})}
              for t in sorted(m.tables.values(), key=lambda t: t.name.lower())]
    counts: dict = {}
    for c in m.constraints:
        counts[c["state"]] = counts.get(c["state"], 0) + 1
    return {
        "engine": LABEL[m.source], "database": m.database, "server_version": m.server_version,
        **({"server_edition": m.server_edition} if m.server_edition is not None else {}),
        **({"sees_all_metadata": m.sees_all} if m.sees_all is not None else {}),
        "schema": m.schema, "tables": tables,
        "estimated_rows": "the engine's own estimate (SQL Server sys.partitions.rows, PostgreSQL pg_class.reltuples); none means "
                          "not known (a view, or PostgreSQL has not analyzed the table); not a count",
        "constraints": m.constraints, "constraint_states": counts,
        "findings": list(m.findings),
        "read": "names, types, declared keys with their status, estimated rows; no row value",
        "docs": "docs/DB-EXPORT.md",
    }


def restate(r: dict, p, m: ExportModel) -> None:
    """The declared keys' and links' wording for an engine that enforces its constraints: each entry of
    declared_status says what the engine says of it (enforced, disabled, not trusted, NOT VALID), and the plan's notes
    stop saying "not enforced by the source" where the engine enforces it."""
    label = LABEL[m.source]
    by_key = {(c["table"].lower(), tuple(x.lower() for x in c["columns"])): c for c in m.constraints if c["type"] != "FOREIGN KEY"}
    by_fk = {(c["table"].lower(), str(c["constraint"] or "")): c for c in m.constraints if c["type"] == "FOREIGN KEY"}
    for rel in p.relationships:
        if rel.rule == md.rule(m.source) and "(not enforced by the source)" in (rel.note or ""):
            name = rel.note.split("FOREIGN KEY", 1)[1].replace("(not enforced by the source)", "").strip()
            c = next((v for (t, n), v in by_fk.items() if n == name and t in (rel.source.lower(),)), None)
            if c is not None:
                rel.note = rel.note.replace("(not enforced by the source)", f"({label}: {c['says']})")
    model = r["model"]
    reasons = {x["object"]: x["why"] for x in model["not_applied"]}
    for c in m.constraints:
        if "used" in c:
            continue
        if c["type"] == "FOREIGN KEY":
            label_fk = f"{c['table']}.{c['constraint'] or '+'.join(c['columns'])} -> {c['ref_table']}"
            hit = any(x.get("constraint") == c["constraint"] and x["source"].lower() == str(model["matched"].get(c["table"], c["table"])).lower()
                      for x in model["links"])
            c["used"] = "as a declared link (a candidate, counted after landing)" if hit else "no: " + reasons.get(
                label_fk, "its target's declared key was not used")
        else:
            k = model["keys"].get(model["matched"].get(c["table"], c["table"]))
            c["used"] = ("as the declared key (a candidate, counted after landing)"
                         if k and [x.lower() for x in k["columns"]] == [x.lower() for x in c["columns"]]
                         else "no: the plan takes one key per table (the primary key first)")
    ds = r.get("declared_status")
    if not ds:
        return
    for e in ds["keys"]:
        c = by_key.get((e["table"].lower(), tuple(x.lower() for x in e["columns"])))
        if c is not None:
            e["declared_in"] = f"declared in {label}: {c['says']}"
            e["source_state"] = c["state"]
    for e in ds["links"]:
        c = by_fk.get((e["source"].lower(), str(e.get("constraint") or "")))
        if c is not None:
            e["declared_in"] = f"declared in {label}: {c['says']}"
            e["source_state"] = c["state"]
    for i, x in enumerate(ds["findings"]):
        ds["findings"][i] = x.replace(f"declared in {label}, not enforced", "declared")
    entries = ds["keys"] + ds["links"]
    enforced = sum(1 for e in entries if e.get("source_state") == "enforced")
    old = f"{label} declared {len(ds['keys'])} keys and {len(ds['links'])} links, and enforces none of them. "
    new = (f"{label} declared {len(ds['keys'])} keys and {len(ds['links'])} links; it enforces {enforced} of them "
           f"({'enabled and trusted' if m.source == 'sqlserver' else 'convalidated'}), {len(entries) - enforced} not "
           "(disabled, not trusted, NOT VALID or status not exported). ")
    ds["says"] = ds["says"].replace(old, new)


def demo(engine: str = "sqlserver") -> dict:
    """The synthetic export in tests/fixtures/dbexp1/ planned for Fabric: what docs/DB-EXPORT.md shows."""
    from . import plan_migration
    path = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "dbexp1" / f"{_engine(engine)}.json"
    return plan_migration(path, engine)


if __name__ == "__main__":                                   # python -m fabric_backend.migrate.dbexport [sqlserver|postgres]
    import sys
    r = demo(sys.argv[1] if len(sys.argv) > 1 else "sqlserver")["report"]
    print(json.dumps({k: r[k] for k in ("source", "schema", "counts", "landing_counts", "source_status", "declared_status",
                                        "plan_summary") if k in r}, indent=2, default=str))
