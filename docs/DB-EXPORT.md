# A database outside a data platform: the metadata export (DBEXP1)

Written 27 December 2026 by round DBEXP1. Behind the operator switch `KRUSGRAPH_DB_EXPORT` (off by default; off, every
plan, answer, command and the tools listing are as before). The PostgreSQL script was run on 27 December 2026 (round
DBRUN1) on PostgreSQL 16.16 against a synthetic schema, and the SQL Server script the same day (round DBRUN2) on SQL Server 2022, both on throwaway
local servers: section 9. The counting script was run on both as well (rounds DBPATH1 and DBRUN3): section 10.
Round DBPATH1 (the same day) added the count before the move (section 10) and the landing rules for Azure SQL and PostgreSQL's keys.
No customer database and nothing in Fabric; Not yet tried live ([LIVE-TEST.md](LIVE-TEST.md)).

A SQL Server or PostgreSQL database that sits in no data platform yet is often where a customer's data starts. Krusgraph
does not connect to it. Instead the customer's database administrator reads a short, read-only SQL script, runs it in
their own tool, and gives Krusgraph the one JSON file it prints. From that file Krusgraph plans the move to Fabric the
same way it plans a Snowflake or Databricks migration ([MIGRATE-DATABRICKS-SNOWFLAKE.md](MIGRATE-DATABRICKS-SNOWFLAKE.md)):
tables and columns, the declared keys and links with what the engine says of each, Krusgraph's own key and link rules
on top, and per table how it can land in Fabric (I4 mirroring or I5 Copy job, the rules of
[INGEST-PLAN.md](INGEST-PLAN.md#the-route-rules)).

Code: `fabric_backend/migrate/dbexport.py` (the scripts, the reader, the landing rules for the two engines); the rest is
MG1's code, reused as it is (`migrate/metadata.py`'s model, `migrate/plan.py`'s candidates and `infer.plan`,
`migrate/declared.py`'s declared-against-counted status, `migrate/compare.py`'s counting query, `migrate/report.py`'s
report, `migration_tools.py`'s size limits and hosted answer). `migrate/dbcount.py` is the count before the move and
`migrate/dbland.py` the landing rules of DBPATH1. Tests: `tests/test_dbexp1_db_export.py`, `tests/test_dbpath1_count.py` and
`tests/test_dbpath1_land.py`, on `tests/fixtures/dbexp1/` and `tests/fixtures/dbpath1/` (an invented Alpha AB). The same path
for someone who is not a database administrator: [NOT-IN-FABRIC-YET.md](NOT-IN-FABRIC-YET.md).

## 1. The steps

1. Get the script: `fabric-backend db-export-sql sqlserver` or `fabric-backend db-export-sql postgres` (switch on), or
   copy it from section 2. Read it: it is short on purpose.
2. Run it in the database. No read access to the tables' rows is needed. SQL Server: the login needs VIEW DEFINITION on the
   database, or tables are missing from the file (section 4). PostgreSQL: a role that may connect. With the Go version of
   sqlcmd leave `-f o:65001` out. If sqlcmd refuses the server's certificate, ask whoever runs the server; `-C` trusts it
   without checking:
   - SQL Server: `sqlcmd -S <server> -d <database> -E -y 0 -f o:65001 -i krusgraph-export-sqlserver.sql -o krusgraph-export.json`
   - PostgreSQL: `psql -X -q -A -t -v ON_ERROR_STOP=1 -d <database> -f krusgraph-export-postgres.sql -o krusgraph-export.json`
3. Read the file before you send it: it holds names, types and numbers of rows the engine estimates, nothing else.
4. Plan it, on your machine or on the hosted server:
   - `fabric-backend migrate krusgraph-export.json --source sqlserver` (or `postgres`; `--json plan.json` writes it all),
     or the local MCP tool `plan_migration` with `source` = `sqlserver` or `postgres`;
   - hosted, with `KRUSGRAPH_MIGRATION_TOOLS` on as well: `migration_plan` with `source_system` = `sqlserver` or
     `postgres` and `export` = `{"krusgraph-export.json": "<the file's text>"}`. No new tool: section 6.
5. If you want to know before the move whether the keys and links hold, count them in the source: section 10. It is
   optional, and it reads the tables.
6. Land the tables in Fabric as each table's `landing` says (a person sets up the mirroring or the Copy job), then count
   them with `migration_compare` or `plan_migration` with `fabric_schema`, as for a Snowflake migration.

## 2. The scripts

Both scripts read catalog views and statistics only. Neither counts rows: an exact count reads every row of a table, so
it is left out on purpose. The plan writes a separate counting query (`after_landing.source_sql`, in the engine's own
spelling) to run when you accept that.

### SQL Server: `krusgraph-export-sqlserver.sql`

```sql
-- Krusgraph database export for SQL Server (rounds DBEXP1, DBRUN2, DBRUN3; format krusgraph-db-export, version 1)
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
```

### PostgreSQL: `krusgraph-export-postgres.sql`

```sql
-- Krusgraph database export for PostgreSQL (rounds DBEXP1, DBRUN1; format krusgraph-db-export, version 1)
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
       AND n.nspname NOT LIKE 'pg\_toast%' AND n.nspname NOT LIKE 'pg\_temp%'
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
```

## 3. The format

One JSON object, `krusgraph-db-export` version 1. The reader refuses a file with any entry or field that is not listed
here (so a file with row values added by hand is refused, not read), a file over 2 MiB (the migration tools' limit,
`migration_tools.MAX_EXPORT_BYTES`; export one schema with the script's `only_schema`), and a file whose `engine` is not
the source asked for. It also refuses more than 3,000 tables and views, or more than 5,000 columns of one table. Each
refusal names the reason. Round B2's CSV export for SQL Server
(`connect_export.EXPORT_SQL`, INFORMATION_SCHEMA only) is read too, without unique indexes, constraint status or row
estimates.

| Entry | Holds |
|---|---|
| `format`, `version`, `engine` | `krusgraph-db-export`, `1`, `sqlserver` or `postgres` |
| `database`, `server_version` | the database's name; SQL Server's major version (13 = 2016 ... 17 = 2025) or PostgreSQL's `server_version_num` |
| `server_edition` | SQL Server only: `EngineEdition` (5 Azure SQL Database, 8 Azure SQL Managed Instance) |
| `sees_all_metadata` | SQL Server only: 1 when the login has VIEW DEFINITION on the database, else 0: tables may be missing, and the plan says so |
| `tables` | one row per table or view: `table_schema`, `table_name`, `table_type` (BASE TABLE, VIEW; PostgreSQL also PARTITIONED TABLE, MATERIALIZED VIEW, FOREIGN TABLE), `row_count` (the engine's estimate, null when not known); PostgreSQL also `has_children`, `is_child` (table inheritance, not partitions); SQL Server also `temporal_type`, `is_memory_optimized`, `is_external`, `has_clustered_columnstore` |
| `columns` | one row per column: `table_schema`, `table_name`, `column_name`, `ordinal_position`, `data_type`, `is_nullable`; SQL Server `max_length`, `precision`, `scale`, `is_computed`, `is_user_defined` (`data_type` is then the type under the alias); PostgreSQL `is_generated`. PostgreSQL's `data_type` is written whole (`numeric(18,2)`, `text[]`): a domain as its base type, a user-defined type by its own name |
| `constraints` | one row per key column: `table_schema`, `table_name`, `constraint_name`, `constraint_type` (PRIMARY KEY, UNIQUE, UNIQUE INDEX, FOREIGN KEY), `column_name`, `ordinal_position`, `ref_schema`, `ref_table`, `ref_column`, `is_enabled`, `is_validated`, `has_filter`; PostgreSQL also `is_deferrable` |

The shape follows MG1's Databricks `constraints` export (one row per constraint column, the foreign key's referenced
column on the same row), so `migrate/metadata.py`'s model and its foreign-key check (`_add_fk`) read it unchanged.

What each status means, as the plan says it:

| Engine | Row | State in the plan |
|---|---|---|
| SQL Server | FOREIGN KEY, `is_enabled` false (`is_disabled`) | disabled: not enforced; rows may break it |
| SQL Server | FOREIGN KEY, `is_validated` false (`is_not_trusted`) | not trusted: new rows are checked, the rows already there were not |
| PostgreSQL | FOREIGN KEY, `is_validated` false (`convalidated`) | NOT VALID: new rows are checked, the rows already there were not |
| both | UNIQUE INDEX with `has_filter` (a filtered or partial index) | filtered: not a key of the whole table, not used |
| both | UNIQUE INDEX, `is_enabled` false (a disabled or invalid index) | not enforced, not used |
| both | otherwise | enforced |

Every declared key and link is a candidate either way: Fabric counts it after landing (MIGKEYS1's `holds`,
`duplicates`, `nulls`, `orphans`, `not_counted`). The engine's state is shown next to that count, never instead of it.

## 4. What is read, and what is not

Read: schema, table and column names, data types with their length, precision and scale, nullability, whether a column
is computed (generated), the declared PRIMARY KEY, UNIQUE constraints, unique indexes and FOREIGN KEY constraints with
their state, a few table properties that decide the landing (temporal history, in-memory, external, clustered
columnstore, partitioned, materialized, foreign), and the row count the engine estimates (SQL Server `sys.partitions.rows`,
"the approximate number of rows"; PostgreSQL `pg_class.reltuples`, the planner's estimate, unknown before the table is
analyzed).

Not read: no row of any table, no value, no default, no check clause, no view or procedure definition, no permission, no
user, no statistics histogram, no exact count. Views are listed by name and planned as "rebuild by hand".

Not read either, and not listed by the plan (PostgreSQL): a unique index on an expression (`lower(code)`), an EXCLUDE
constraint, a sequence, and a table's partitions (the partitioned table is listed once, with the sum of its partitions'
estimates).

What a role sees: SQL Server shows a login only the metadata of the objects it has some permission on, and leaves the rest
out **without an error** ([metadata visibility](https://learn.microsoft.com/en-us/sql/relational-databases/security/metadata-visibility-configuration)).
Observed (section 9): of 19 tables and views, a login with SELECT on two tables got 2, a login with SELECT on one column got
that table with all its column names, and a login that may only connect got none. The right that is needed is VIEW
DEFINITION on the database (`GRANT VIEW DEFINITION TO <user>`): with it the file was the same, byte for byte, as the
administrator's. It gives no right to read rows. The file says which it was (`sees_all_metadata`), and with less the plan
starts its findings and its manual list with "the export may lack tables". One case it cannot see: a table on which the
login is denied VIEW DEFINITION is left out while `sees_all_metadata` is still 1; a foreign key to it is then a finding.
PostgreSQL's
catalogs show every table to every role: a role that may only connect got the same file, byte for byte, as the tables'
owner (observed, section 9). That also means that the file names tables the role may not read. The script does not use
`information_schema.columns`: that view left out, without a word, every column of a table the role had no privilege on
and every column of a materialized view.

Names that differ by case only (`orders` and `"Orders"`): the plan compares names without case, so it takes one of them
(the lower-case one) and lists the other as a finding, with its columns and constraints left out. Two such schemas are kept
apart; write the schema's name exactly.

## 5. Security

- No credential reaches Krusgraph: the customer runs the script with their own sign-in, in their own tool.
- Nothing connects to the database: not the local CLI, not the local MCP server, not the hosted server. The plan reads
  the file only.
- The customer reviews the script before running it (it is printed in full above and by `db-export-sql`) and the file
  before sending it.
- The scripts only read: a SET or DECLARE of their own variables and SELECTs on catalog views; no temporary table, no
  dynamic SQL, no EXEC. The PostgreSQL script runs in `BEGIN TRANSACTION READ ONLY`, where PostgreSQL refuses a write. The test parses each script (sqlglot) and checks that every object it names is one of the
  catalog views listed in its header.
- The hosted server keeps nothing after the call (MIGHOST1) and refuses an export over 2 MiB unread.

## 6. The hosted tool and the listing

No new tool. With `KRUSGRAPH_MIGRATION_TOOLS` and `KRUSGRAPH_DB_EXPORT` on, `migration_plan` and `migration_compare`
take `source_system` = `sqlserver` or `postgres`; the answer adds `source_status` (each table's estimated rows and
primary key, each constraint's state and whether the plan used it, the findings). With `KRUSGRAPH_DB_EXPORT` alone on,
the tools listing has the same sha256 as with it off (85 747 characters of read-only tools, under the 86 250 cap); with
both on, the only change is the two values added to `source_system`'s enum (46 characters in the read-only listing).
`tests/test_dbexp1_db_export.py` checks both in fresh processes.

With `KRUSGRAPH_OUTSIDE_FABRIC=1` as well (round DBSTART1), the start tool and `/app` lead a person through these steps
([NOT-IN-FABRIC-YET.md](NOT-IN-FABRIC-YET.md#where-to-begin)). The start tool answers `step` `outside`, `outside:<system>` and
`outside:<system>:export`, `plan`, `count`, `local`, `land` or `compare`. While `KRUSGRAPH_DB_EXPORT` and
`KRUSGRAPH_MIGRATION_TOOLS` are not both on, the steps that need them are not offered. On `/app`, `POST /app/api/outside` takes
the export's text, plans it in the request and keeps nothing; the log line has the action, the system and the outcome, no name
from the file.

## 7. The demo: the synthetic SQL Server export

`python -m fabric_backend.migrate.dbexport sqlserver` (switch on) plans `tests/fixtures/dbexp1/sqlserver.json`, an
invented Alpha AB order database in schema `sales` on SQL Server 2022:

7 tables, 6 with keys, 6 relationships

SQL Server declared 6 keys and 5 links; it enforces 9 of them (enabled and trusted), 2 not (disabled, not trusted, NOT VALID or status not exported).

| Table | Landing | Why |
|---|---|---|
| Customers, Orders, OrderLines, Products, Warehouses | Mirroring (I4; SQL Server) | a primary key, no type that stops mirroring |
| Payments | Copy job (I5) | no primary key: SQL Server 2016-2022 mirroring does not take it; Krusgraph's rule K2 proposes `PaymentId`, listed apart as not declared |
| CustomersHistory | Copy job (I5) | a temporal history table, and no primary key |
| vOpenOrders | rebuild by hand | a view; the export holds no definition |

The constraints it plants: `Payments.FK_Payments_Orders` disabled, `OrderLines.FK_OrderLines_Orders` not trusted (both
stay candidates, counted after landing); `OrderLines.FK_OrderLines_Warehouses` points at `Warehouses(Code)`, which has
only a filtered unique index, so it is not a link and the plan says why; `OrderLines.FK_OrderLines_Products` points at
a unique index that is not the primary key, so the plan (one key per table) does not use it and says so. Column
findings: a computed column, an `xml` column, `datetime2(7)` and `datetimeoffset(7)` (the seventh digit, and the
offset), an `nvarchar(max)` (values over 1 MB truncated). The PostgreSQL file (`postgres.json`) plants a NOT VALID
foreign key, a partial unique index, a partitioned table, a materialized view, `jsonb` and an unbounded `numeric`.

## 8. The pages read

Read on 27 December 2026 on learn.microsoft.com; the page date is its `ms.date`, the update date in brackets. Each
rule in `dbexport.py` cites one of them (`DOCS_OWN`), next to MG1's pages it shares (decision guide, data types, T-SQL
surface, table constraints, migration assistant and overview).

| Page | Date | Used for |
|---|---|---|
| [Mirroring SQL Server](https://learn.microsoft.com/en-us/fabric/mirroring/sql-server) | 2025-11-05 (2026-07-06) | versions 2016-2022 with CDC, 2025 with Azure Arc; a gateway behind a firewall |
| [Mirroring SQL Server: limitations](https://learn.microsoft.com/en-us/fabric/mirroring/sql-server-limitations) | 2026-05-15 (2026-07-06) | 1,000 tables; no primary key on 2016-2022; the tables, keys and column types not mirrored; precision and LOB truncation; security not propagated |
| [Mirroring Azure Database for PostgreSQL](https://learn.microsoft.com/en-us/fabric/mirroring/azure-database-postgresql) | 2025-07-15 (2026-05-21) | the flexible server, not Burstable |
| [Mirroring Azure Database for PostgreSQL: limitations](https://learn.microsoft.com/en-us/fabric/mirroring/azure-database-postgresql-limitations) | 2026-02-27 (2026-11-05) | versions 14-18; 1,000 tables; views, materialized views, foreign and partitioned tables not mirrored; the column types not mirrored; numeric over 38 as NULL |
| [Copy job connectors](https://learn.microsoft.com/en-us/fabric/data-factory/copy-job-connectors) | 2026-11-09 (2026-11-09) | SQL Server: full, watermark, CDC; PostgreSQL: full, watermark, not in the CDC table |
| [sys.foreign_keys](https://learn.microsoft.com/en-us/sql/relational-databases/system-catalog-views/sys-foreign-keys-transact-sql) | 2017-03-15 (2026-10-19) | `is_disabled`, `is_not_trusted` |
| [sys.partitions](https://learn.microsoft.com/en-us/sql/relational-databases/system-catalog-views/sys-partitions-transact-sql) | 2023-10-25 (2026-10-19) | `rows`, "the approximate number of rows"; public role |
| [sys.dm_db_partition_stats](https://learn.microsoft.com/en-us/sql/relational-databases/system-dynamic-management-objects/sys-dm-db-partition-stats-transact-sql) | 2024-02-26 (2026-10-19) | not used: it needs VIEW DATABASE STATE (VIEW DATABASE PERFORMANCE STATE from 2022), so the script reads `sys.partitions` |
| [sys.indexes](https://learn.microsoft.com/en-us/sql/relational-databases/system-catalog-views/sys-indexes-transact-sql) | 2025-11-24 (2026-10-19) | `is_unique`, `is_primary_key`, `is_unique_constraint`, `is_disabled`, `has_filter`; type 5 |
| [sys.key_constraints](https://learn.microsoft.com/en-us/sql/relational-databases/system-catalog-views/sys-key-constraints-transact-sql) | 2017-03-15 (2026-10-19) | the constraint's name for its index |
| [FOR JSON](https://learn.microsoft.com/en-us/sql/relational-databases/json/format-query-results-as-json-with-for-json-sql-server) | 2026-01-28 (2026-10-19) | INCLUDE_NULL_VALUES, WITHOUT_ARRAY_WRAPPER; long results split across rows, so the script assigns one variable |
| [sqlcmd](https://learn.microsoft.com/en-us/sql/tools/sqlcmd/sqlcmd-utility) | 2026-10-10 (2026-10-20) | `-y 0` (default 256 characters for nvarchar(max)), `-f`, `-u`, `-i`, `-o`; not `-W` |
| [HAS_PERMS_BY_NAME](https://learn.microsoft.com/en-us/sql/t-sql/functions/has-perms-by-name-transact-sql) | 2017-07-29 (2026-08-24) | 1, 0 or NULL for a permission on the database |
| [Metadata visibility](https://learn.microsoft.com/en-us/sql/relational-databases/security/metadata-visibility-configuration) | 2025-08-21 (2026-10-20) | what a login without permission sees; VIEW DEFINITION |
| [Mirroring Azure SQL Database](https://learn.microsoft.com/en-us/fabric/mirroring/azure-sql-database) | 2026-10-08 (2026-11-06) | the tiers |
| [Mirroring Azure SQL Database: limitations](https://learn.microsoft.com/en-us/fabric/mirroring/azure-sql-database-limitations) | 2026-10-08 (2026-11-06) | which tables, keys and columns; what must be off at the source; the login's right |
| [Mirroring Azure SQL Managed Instance](https://learn.microsoft.com/en-us/fabric/mirroring/azure-sql-managed-instance) | 2025-05-08 (2026-05-21) | the tiers |
| [Mirroring Azure SQL Managed Instance: limitations](https://learn.microsoft.com/en-us/fabric/mirroring/azure-sql-managed-instance-limitations) | 2026-04-03 (2026-07-06) | the update policy decides the method; which tables and columns; the login's right |
| [Managed Instance update policy](https://learn.microsoft.com/en-us/azure/azure-sql/managed-instance/update-policy) | 2026-12-10 (2026-12-10) | how to read the update policy |
| [SERVERPROPERTY](https://learn.microsoft.com/en-us/sql/t-sql/functions/serverproperty-transact-sql) | 2026-01-08 (2026-11-19) | what `server_edition` in the export means |
| [Mirroring Azure Database for PostgreSQL: troubleshooting](https://learn.microsoft.com/en-us/fabric/mirroring/azure-database-postgresql-troubleshoot) | 2025-11-17 (2026-04-30) | tables without a primary key; names with a space; the list of types |
| [Fabric mirroring in Azure Database for PostgreSQL](https://learn.microsoft.com/en-us/azure/postgresql/integration/concepts-fabric-mirroring) | 2026-07-15 (2026-09-18) | what is switched on in Azure, and the restart |
| [Warehouse collation](https://learn.microsoft.com/en-us/fabric/data-warehouse/collation) | 2025-08-14 (2026-02-17) | a Fabric warehouse and SQL analytics endpoint compare text case-sensitively by default |
| [COUNT_BIG](https://learn.microsoft.com/en-us/sql/t-sql/functions/count-big-transact-sql) | 2026-01-19 (2026-11-02) | a count over 2 147 483 647 rows |
| [SET LOCK_TIMEOUT](https://learn.microsoft.com/en-us/sql/t-sql/statements/set-lock-timeout-transact-sql) | 2017-09-11 (2026-09-21) | error 1222 when a lock is not given in time |
| [SET DEADLOCK_PRIORITY](https://learn.microsoft.com/en-us/sql/t-sql/statements/set-deadlock-priority-transact-sql) | 2022-09-15 (2026-10-19) | LOW: the count gives way in a deadlock |
| [SET TRANSACTION ISOLATION LEVEL](https://learn.microsoft.com/en-us/sql/t-sql/statements/set-transaction-isolation-level-transact-sql) | 2025-09-26 (2026-11-02) | shared locks under READ COMMITTED without row versioning |
| [TRY...CATCH](https://learn.microsoft.com/en-us/sql/t-sql/language-elements/try-catch-transact-sql) | (2026-10-19) | an error that stops a statement from being compiled is not caught at its own level |
| [sys.security_policies](https://learn.microsoft.com/en-us/sql/relational-databases/system-catalog-views/sys-security-policies-transact-sql) | (2026-08-24) | who may see that a table has a policy |
| [Query hints](https://learn.microsoft.com/en-us/sql/t-sql/queries/hints-transact-sql-query) | (2026-10-19) | `MAXDOP`, `MAX_GRANT_PERCENT` |
| [Statistics](https://learn.microsoft.com/en-us/sql/relational-databases/statistics/statistics) | (2026-12-08) | the statistics SQL Server creates by itself (`_WA...`) |
| [String comparison](https://learn.microsoft.com/en-us/sql/t-sql/language-elements/string-comparison-assignment) | (2026-10-19) | spaces at the end are ignored when two texts are compared |
| [Row-level security](https://learn.microsoft.com/en-us/sql/relational-databases/security/row-level-security) | 2025-09-11 (2026-07-20) | a filter predicate hides rows without an error |

Where the sources disagree or are silent:

- The PostgreSQL limitations page's metadata says 2026-02-27 (updated 2026-11-05); its footer says 2026-04-30.
- PostgreSQL's column types: the limitations page lists json, jsonb, xml, interval, network, range and geometric columns as
  not mirrored, the troubleshooting page has them in its list of types that are. The plan follows the stricter page, says so
  on the table, and asks you to try that table first. The limitations page also leaves out only the column, while the
  troubleshooting page gives an error for the table.
- Without a primary key: PostgreSQL's troubleshooting page takes a unique index on NOT NULL columns, or REPLICA IDENTITY FULL
  at a cost to the source. The SQL Server page needs a primary key on 2016-2022 and says nothing either way for 2025.
- The mirroring pages name only Azure Database for PostgreSQL flexible server. A PostgreSQL elsewhere lands by Copy job;
  the export cannot tell where PostgreSQL runs, so the plan names both and says so.
- Azure SQL Database and Managed Instance have pages of their own, read by round DBPATH1: for an export whose
  `server_edition` is 5 or 8 the plan follows those. The two pages differ from the SQL Server page and from each other: no
  primary key is needed on Azure SQL Database (since April 2025), or on Managed Instance (since May 2025) unless its update
  policy is SQL Server 2022; a `vector` column keeps a table out on Azure SQL Database, and Managed Instance's page does not
  mention it; `hierarchyid` columns are in the SQL Server page's list and not in the two others'.
- The export does not say Managed Instance's update policy, a DTU tier, or whether change data capture is on. The plan
  names each as a condition: `SELECT SERVERPROPERTY('ProductUpdateType')` answers the first.
- An edition the SQL Server page does not list (Express, Azure SQL Edge, Synapse) takes a Copy job. `EngineEdition` 2 is
  Standard and Web together, and the page lists only Standard: the plan says so.
- PostgreSQL's own catalog documentation could not be opened from this session. What `convalidated`, `reltuples`,
  `indpred` and `indisvalid` show is therefore written from what PostgreSQL 16.16 showed (section 9), not from its pages.
- The sqlcmd page says that `-W` "Can't be used with the -y or -Y options"; it does not say that `-h` and `-y 0` exclude each
  other, but sqlcmd 18.7 answers so (section 9). The command has neither.

## 9. What was run, and what was not

### PostgreSQL 16.16

Run on 27 December 2026 (round DBRUN1): the PostgreSQL script above (sha256 `44fd93dc1d25...`) with psql on PostgreSQL 16.16
(Ubuntu package), on a throwaway server on this machine, against an invented Alpha AB schema: 24 tables and views in four
schemas (`tests/fixtures/dbexp1/postgres16.sql`). What it printed is `postgres16.json` next to it, and the tests read it.
The plan's counting query was run on the same server, in all four schemas.

| Looked at | What PostgreSQL 16.16 showed |
|---|---|
| `pg_constraint.convalidated` | false after `ADD CONSTRAINT ... NOT VALID`; a new row that breaks it was refused, an orphan already there stayed (the counting query counted it: 1); VALIDATE failed while an orphan was there, and after it succeeded the column was true. `NOT VALID` written inside CREATE TABLE gave true. Primary keys and UNIQUE: true |
| `pg_class.reltuples` | -1 before ANALYZE, also with rows in the table (exported as null); the row count after ANALYZE (0 for an empty table). CREATE INDEX and REFRESH MATERIALIZED VIEW set it too. A partitioned table's own value was -1 until it was analyzed, so the script sums the partitions, at every level, and gives null when one of them is not analyzed |
| `pg_index.indpred` | not null for the partial unique index only |
| `pg_index.indisvalid` | false after a CREATE UNIQUE INDEX CONCURRENTLY that failed on a duplicate: not used as a key |
| A foreign key to a partitioned table | one extra `pg_constraint` row per partition, with `conparentid` set: the script leaves those out |
| Table inheritance | a plain SELECT of the parent returned the children's rows too (12, of which 5 its own), and the parent's primary key did not stop a child's duplicate: a finding |
| Roles | the same file for the owner, for a role with SELECT on two tables, and for a role that may only connect |
| Writes | none: a CREATE TABLE put into the script's transaction was refused ("cannot execute CREATE TABLE in a read-only transaction") |

What was wrong before that run, and is corrected: materialized views had no columns; a role without privileges got tables
without columns; an unanalyzed partitioned table was given as 0 rows; the extra foreign keys per partition; `sales` and
`"Sales"` were read as one schema; `orders` next to `"Orders"` stopped the plan with an error; the counting query summed a
`numeric(10,2)[]` column, which PostgreSQL refuses.

### SQL Server 2022

Run on 27 December 2026 (round DBRUN2): the SQL Server script above (sha256 `022743214de3...`; today's text, sha256 `a5073da740f2...`, was run again the same day by round DBRUN3 and gave the same three files) on SQL Server 2022 RTM-CU28-GDR,
16.0.4335.5, Developer Edition on Linux, from the image `mcr.microsoft.com/mssql/server:2022-latest` (digest
`sha256:aa8b3d8c1fcf...`), in a throwaway local container, against an invented Alpha AB schema: 19 tables and views in four
schemas, and a second database with a case-sensitive collation (`tests/fixtures/dbexp1/sqlserver2022.sql`). What it printed is
`sqlserver2022.json`, `sqlserver2022cs.json` and, for the login with SELECT on two tables, `sqlserver2022two.json`; the tests
read them. The command was the one in section 1, with a SQL login and `-C` in place of `-E`. The plan's counting query was run
on the same server, in every schema.

| Looked at | What SQL Server 2022 showed |
|---|---|
| sqlcmd 18.7 (ODBC) | `-y 0` with `-h -1`: "The -h and the -y 0 options are mutually exclusive", and nothing is written; `-y 0` with `-W`: refused too. `-y 0` alone: one line, no header |
| A long export | 9 016 265 bytes (2,000 tables, 32,000 columns) on one line, whole, from sqlcmd 18.7 and from the Go version 1.11.0 (the same text). Over the reader's 2 MiB limit: such a database is exported one schema at a time |
| Letters outside ASCII | `-f o:65001` gave UTF-8 and `-u` UTF-16 with its mark: both are read. `-f o:1252` gave a file the reader refuses, with the reason. The Go version has no `-f` and wrote UTF-8 |
| `is_disabled`, `is_not_trusted` | `WITH NOCHECK ADD`: not trusted (the orphan was counted: 1). `NOCHECK CONSTRAINT`: disabled. Enabled again with `CHECK CONSTRAINT`: still not trusted; with `WITH CHECK CHECK CONSTRAINT`: trusted |
| `sys.partitions.rows` | the row count, in every table that had rows, also the partitioned, in-memory, columnstore and history tables; null for views, the indexed view too |
| Logins | section 4 |
| Writes | none: with both databases set READ_ONLY the script gave the same files, byte for byte |

What was wrong before that run, and is corrected: the command in the script did not start (`-h -1` with `-y 0`); a login without
VIEW DEFINITION got a file without most tables and nothing said so, and foreign keys to a hidden table were dropped; a column
of an alias type had only the alias's name, and was not listed as a user-defined type that mirroring does not replicate; a
primary key on `datetime2(7)`, `datetimeoffset(7)` or `time(7)` was planned for mirroring, which the limitations page excludes;
a UTF-16 file was not read. In the counting query, for both engines: a total of an `int` column over 2 147 483 647 stops a
T-SQL query, so it is now added as `bigint`; `money` is added with four decimals; totals of `float`, `real` and `double
precision` are left out, with a finding, because two engines round them differently.

Round DBRUN3 corrected one more: for a database with a dot in its name `sees_all_metadata` was 0 also for the administrator,
so the plan warned of missing tables. `HAS_PERMS_BY_NAME` takes such a name in brackets only.

Not listed by the script, and not a defect: synonyms, sequences and the unique index of an indexed view.

### Not run

- The SQL Server script on any version but 2022, on Windows, in Azure SQL or in SQL Server Management Studio; with Windows
  sign-in (`-E`). Graph, external and ledger tables and Always Encrypted were not in the schema. The counting query uses
  `COUNT(*)`, an `int`: not tried on a table with more than 2 147 483 647 rows.
- The PostgreSQL script on any version but 16. It is written for 12 and later. Unverified: on 12 and 13 it reads an estimate
  of 0 as not known; on 18 a foreign key can be declared NOT ENFORCED, which the script does not read.
- No customer database, no managed PostgreSQL service, no tool but psql.
- Nothing is created in Fabric and no Fabric call is made; landing and counting are MG1's and MIGHOST1's, tried on mocks.
- The counting script (section 10) on SQL Server other than 2022, on Windows, in Azure SQL or in Management Studio, with
  Windows sign-in, or in a client that prints its messages in another language (the reader takes them, on invented lines).
- The counting script for PostgreSQL on any version but 16. The largest table had 3 million rows; on SQL Server 6 million.
- Oracle, MySQL and Db2 have no export or counting script; they have source cards ([INGEST-PLAN.md](INGEST-PLAN.md#the-source-cards)).

## 10. Count before the move (DBPATH1)

The export says what the database declares. It does not say whether that holds: a disabled, not trusted or NOT VALID
foreign key can have orphans, and a link that Krusgraph's rules found from the names was never checked by anyone. The plan
therefore comes with a counting script that you may run in your own database before anything is moved. **It is optional.**

### The steps

1. Write the script: `fabric-backend migrate krusgraph-export.json --source postgres --count-sql out` (or `sqlserver`). On the
   hosted server `migration_plan` returns it as `count_before_move.script`; when it does not fit the answer, ask with
   `detail="full"`, or use the command.
2. The database administrator reads it, deletes the parts they do not want, and runs it:
   - PostgreSQL: `psql -X -q -A -t -h <server> -U <role> -d <database> -f krusgraph-count-postgres.sql -o krusgraph-counts.txt`
   - SQL Server: the sqlcmd line at the top of `krusgraph-count-sqlserver.sql`. It is not the export's line: this result is short
     plain lines, and `-t 300` stops a part after five minutes. The login needs SELECT on the tables, and VIEW DEFINITION on the
     database (the export's right), or it does not see whether row-level security hides rows from it.
   - A large part has a file and a line of its own, which writes a result of its own (`krusgraph-counts-t2.txt`).
3. Give the result with the export: `--counts krusgraph-counts.txt` (once per file), the local tool's `before`, or a second file in the hosted
   tool's `export`: `{"krusgraph-export.json": "...", "krusgraph-counts.txt": "..."}`. Lines pasted from a query window read
   the same as the saved file.

### What it costs

Unlike the export script, **this one reads the tables**. A part for a key reads its table from end to end once and groups it
by the key (SQL Server does not group a key it enforces); a part for a link reads both tables and joins them. Every part says in a comment what it reads and how large the
engine estimates that to be.

| Protection | PostgreSQL | SQL Server |
|---|---|---|
| Writes | each part is a READ ONLY transaction | each part is one SELECT, given to `sp_executesql` as fixed text. SQL Server itself may add statistics (`_WA_Sys_...`) on the counted columns, as for any query, when AUTO_CREATE_STATISTICS is on |
| Time | `statement_timeout` 5 minutes per part | sqlcmd's `-t 300`; Management Studio does not stop it |
| Locks | waits at most 5 seconds; takes no lock that stops readers or writers | waits at most 5 seconds, gives way in a deadlock; without row versioning it takes shared locks page by page, and a writer may wait for a moment |
| Changes to a table | an ALTER TABLE waits until the part is done, and those who come after it wait too | the same |
| Memory | `work_mem`, then temporary files | at most 10 % of the workload group's memory grant, then tempdb |
| Processors | no parallel workers | `MAXDOP 1` |
| Side effect | a long part holds back VACUUM's clean-up while it runs | – |
| Failure | a part that fails gives no line, and the next part runs | a part that fails gives a line with the error's number |

- **Run part of it.** Each part stands alone: delete it, or run them one at a time. A part without a line is "not counted".
- **Large tables are apart.** A part over 10 000 000 estimated rows is written to a file of its own (`--count-max-rows N` moves
  the limit, 0 removes it). `--count-skip TABLE` leaves a table out, and `--count-skip-enforced` leaves out what the engine
  enforces itself for every row.
- **A readable copy** of the same database is the better place, with the same database name. The result says when it was counted.

### What comes back

One line per part: a part number and whole numbers. No name, and no value from a row.

```text
krusgraph-count-2|b320ee2b-fb4335069a92|l5|db=1|at=1798407535|shape=1|filled=500|orphans=7|end=1
```

`end=1` closes the line: a line cut inside its last number is refused. SQL Server's lines for a table also hold `kept`, the
rows SQL Server itself keeps count of (`sys.partitions`).

The reader takes these lines and what psql, sqlcmd or a query window prints around them, and refuses everything else by its
line number, without repeating it: it could be a row from a table.

The plan's `count_before_move` then says of each key and link one of three things:

| Status | Example |
|---|---|
| `holds` | counted and holds: all 1 500 rows with a value find a row in orders |
| `broken` | counted and broken: 7 rows of 500 with a value find no row in customers |
| `not_counted` | with the reason: no line, no right to read the table, an empty table, changed columns |

What is broken is also in the plan's list of things a person decides: repair it in the source, or land it as it is and leave
the key or link out. `estimated_rows` is the engine's own estimate and stays apart from `counted_rows`; an estimate is never
given as a count.

### When the result does not belong to the plan

The second field binds the line to its export: a short hash of the engine, database and schema, and one of the columns and of
what each part counts.

| What happened | What the plan says |
|---|---|
| The result is from another database or schema, or the script was run in another database | nothing is counted, and why |
| The result is from an earlier export, and the schema has changed since | nothing is counted: write the script again |
| A table's columns changed after the export | that table's parts are not counted, the others are; export again before landing |
| A table was added or removed, or a type changed | a finding: export again |
| Parts are missing, or stopped by the time limit | those are not counted, the others are |
| The file is cut in the middle of a line | it is refused, with the line's number |
| The result is from the first version of the script (`krusgraph-count-1`) | it is refused: write the script again |

SQL Server compares the number of columns and the length of their names, not the names themselves: two columns that swapped
names of the same length are not noticed. PostgreSQL compares a hash of the names.

### What a count does not say

- It holds for the moment it was made. Rows that arrive before or during the move are not in it: count again after landing
  (`migration_compare`, `validate_plan`).
- **Letters.** SQL Server compares text by its own collation, often without regard to case. A Fabric warehouse and SQL
  analytics endpoint are case-sensitive by default, so a text key that holds in the source can break after landing. The plan
  says so on each text key and link. SQL Server also ignores spaces at the end when it compares (`A1` and `A1  ` are one value);
  a client that compares byte by byte does not.
- **Row-level security.** PostgreSQL's part fails instead of counting too little. SQL Server hides rows without an error,
  and hides the policy too from a login without VIEW DEFINITION. So when the schema has a policy, or the login cannot see whether
  it has, a table of which fewer rows were counted than SQL Server keeps is not counted, nor are its links.
- A link of several columns counts only the rows where all of them have a value, as a foreign key does.

### What was run

**PostgreSQL.** 27 December 2026 (round DBPATH1, and again by round DBRUN3 after the line got its `end=1`: the same numbers), the
script (sha256 `db7d5b72449b...`) with psql on PostgreSQL 16.16, on a throwaway server on this machine, against an invented Alpha
AB schema with planted faults (`tests/fixtures/dbpath1/count16.sql`): 18 keys and links in ten tables. The export and the result
are next to it.

| Planted | Counted |
|---|---|
| 7 orphans in a NOT VALID foreign key, 500 rows with a value | broken: 7 of 500 |
| 3 orphans in a NOT VALID foreign key of two columns | broken: 3 of 190 |
| 5 repeated and 2 missing values in an undeclared key, 300 rows | broken: 5 and 2 |
| 4 rows without a value in a UNIQUE column | broken: 4 of 40 |
| 11 keys and links without a fault | hold |
| A table with row-level security (its key and its link), and one the role may not read | not counted (3) |

Also tried there: a table changed after the export, a new export with the old result, a result from another database, a
locked table (that part gave up, the rest ran), a time limit of one millisecond (every part stopped), DBEXP1's schema
with partitioned and inherited tables, a materialized view, quotes and letters outside ASCII, and a table of 3 million rows.

**SQL Server.** 27 December 2026 (round DBRUN3), the script (sha256 `7790c6982aa4...`) with the documented sqlcmd line (a SQL login
and `-C` in place of `-E`) on SQL Server 2022 RTM-CU28-GDR, 16.0.4335.5, Developer Edition on Linux, image
`mcr.microsoft.com/mssql/server:2022-latest` (digest `sha256:aa8b3d8c1fcf...`), in a throwaway local container, against an
invented Alpha AB schema with planted faults (`tests/fixtures/dbrun3/count2022.sql`): 31 keys and links in 19 tables, and a second
database with a case-sensitive collation. The login had SELECT on the tables and VIEW DEFINITION. The exports and the results
are next to it, and the tests read them.

| Planted | Counted |
|---|---|
| 7 orphans in a not trusted foreign key, 500 rows with a value | broken: 7 of 500 |
| 3 orphans in a not trusted foreign key of two columns | broken: 3 of 190 |
| 5 repeated and 2 missing values in an undeclared key, 300 rows | broken: 5 and 2 |
| 1 row without a value in a UNIQUE column (SQL Server lets one in) | broken: 1 of 40 |
| `A1`, `a1` and `A1  `; an empty text and two spaces; `É4` and `E4` | the first three are one value, the next two one, the last two are two: 3 repeated |
| A price for `a1`, `A1 `, `c3   `; one for `X9` and one for ` A1` with a space before it | the first three find their article, the last two do not |
| Masked columns, for a login without UNMASK | the real values are counted: 3 repeated |
| The case-sensitive database: `A1` and `a1`; a price for `b2` | two values; it finds no `B2` |
| Row-level security that shows 10 of 30 rows | not counted (the key and the link) |
| A table the login may not read; two columns with different collations; an empty table | not counted (3), with the reason |
| 18 keys and links without a fault | hold |

| Looked at | What SQL Server 2022 showed |
|---|---|
| A login with SELECT only | the same numbers; it does not see the policy, so the table with 10 of 30 rows is not counted for that reason |
| No right on a table (229) or a column (230) | that part has a line with the error's number, the rest is counted |
| 6, 5, 3 and 2 million rows | 9 parts in 14 seconds on this machine: the longest 5 to 6 seconds (3 million text keys without an index). The plans read each table once per part, on one processor; a declared key was not grouped, a key without an index was hashed |
| Memory | without a limit a 3 million row text key asked for 611 MB, a quarter of what queries had, and once still wrote 81 MB to tempdb. With `MAX_GRANT_PERCENT = 10` it asked for 60 MB and took about 40 % longer |
| Writers, READ COMMITTED without row versioning | shared locks on a page at a time, never on the table. Of 58,000 single-row writes during three rounds one waited 0.1 second, the rest less |
| Writers, READ_COMMITTED_SNAPSHOT on | no shared row or page locks; the longest write 0.03 seconds |
| A row another transaction holds | without row versioning the parts that read the table gave up after 5 seconds (error 1222) and the rest ran; with it all were counted |
| ALTER TABLE during a part | it waited until the part was done (5 seconds), and an INSERT that came after it waited too |
| `-t 1` | "Timeout expired" for the parts over a second, and the next part ran |
| After the export: a column added, one renamed, one of another type, a table dropped | the parts concerned are not counted, the others are |
| Another database, an earlier export, parts missing, a cut file | as in the table above |
| UTF-16 (`-u`) and sqlcmd's Go version 1.11.0 | the same lines |
| Writes | none by the script: with the databases set READ_ONLY it gave the same lines. In a database that can be written, SQL Server had added its own statistics (29 on user tables in the four test databases) |

The planted faults, the logins, the large tables, `-t 1`, UTF-16, the Go version, the changed schema, the wrong database and READ_ONLY were
run with that exact text. The rows on memory, writers, held rows and ALTER TABLE, the large parts run from files of their own,
and an earlier export were seen the same day with earlier texts of the script, whose counting SELECTs were the same but for
the memory limit and the check for hidden rows.

What was wrong before that run, and is corrected: a table with row-level security was said to hold in the 10 rows of 30 that the login
was shown, and without VIEW DEFINITION nothing said that a policy was there; a missing table, a missing column or two collations gave
sqlcmd's message and no line for the part; the file of a large part had no limit on waiting for a lock, and no line that says how to
run it; the result of parts run apart could not be given together; a result cut inside its last number was read as a smaller
number (both engines); a policy that only blocks writes was taken as one that hides rows; the note about letters was left out where
a text key was broken.
