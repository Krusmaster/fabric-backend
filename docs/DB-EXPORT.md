# A database outside a data platform: the metadata export (DBEXP1)

Written 27 December 2026 by round DBEXP1. Behind the operator switch `KRUSGRAPH_DB_EXPORT` (off by default; off, every
plan, answer, command and the tools listing are as before). Tested on synthetic export files only; Not yet tried live
([LIVE-TEST.md](LIVE-TEST.md)).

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
report, `migration_tools.py`'s size limits and hosted answer). Tests: `tests/test_dbexp1_db_export.py`, on
`tests/fixtures/dbexp1/` (an invented Alpha AB).

## 1. The steps

1. Get the script: `fabric-backend db-export-sql sqlserver` or `fabric-backend db-export-sql postgres` (switch on), or
   copy it from section 2. Read it: it is short on purpose.
2. Run it in the database, as a role that may read the catalog (no read access to the tables' rows is needed for the
   catalog views it reads; see section 4 for what each engine shows a role):
   - SQL Server: `sqlcmd -S <server> -d <database> -E -y 0 -h -1 -W -i krusgraph-export-sqlserver.sql -o krusgraph-export.json`
   - PostgreSQL: `psql -X -q -A -t -d <database> -f krusgraph-export-postgres.sql -o krusgraph-export.json`
3. Read the file before you send it: it holds names, types and numbers of rows the engine estimates, nothing else.
4. Plan it, on your machine or on the hosted server:
   - `fabric-backend migrate krusgraph-export.json --source sqlserver` (or `postgres`; `--json plan.json` writes it all),
     or the local MCP tool `plan_migration` with `source` = `sqlserver` or `postgres`;
   - hosted, with `KRUSGRAPH_MIGRATION_TOOLS` on as well: `migration_plan` with `source_system` = `sqlserver` or
     `postgres` and `export` = `{"krusgraph-export.json": "<the file's text>"}`. No new tool: section 6.
5. Land the tables in Fabric as each table's `landing` says (a person sets up the mirroring or the Copy job), then count
   them with `migration_compare` or `plan_migration` with `fabric_schema`, as for a Snowflake migration.

## 2. The scripts

Both scripts read catalog views and statistics only. Neither counts rows: an exact count reads every row of a table, so
it is left out on purpose. The plan writes a separate counting query (`after_landing.source_sql`, in the engine's own
spelling) to run when you accept that.

### SQL Server: `krusgraph-export-sqlserver.sql`

```sql
-- Krusgraph database export for SQL Server (round DBEXP1; format krusgraph-db-export, version 1)
-- Read-only. It reads catalog views only: sys.schemas, sys.objects, sys.tables, sys.columns, sys.types, sys.indexes,
-- sys.index_columns, sys.key_constraints, sys.foreign_keys, sys.foreign_key_columns, and sys.partitions for the
-- estimated row count SQL Server keeps per table. It reads no row of any table, writes nothing, creates nothing
-- (no temporary table) and connects to nothing. Read it before you run it. SQL Server 2016 or later (FOR JSON).
--
--   sqlcmd -S <server> -d <database> -E -y 0 -h -1 -W -i krusgraph-export-sqlserver.sql -o krusgraph-export.json
--
-- -y 0 keeps the JSON whole (sqlcmd cuts long text at 256 characters by default); -h -1 prints no column header;
-- -W drops trailing spaces.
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
            ty.name AS data_type, c.max_length AS max_length, c.[precision] AS [precision], c.scale AS scale,
            c.is_nullable AS is_nullable, c.is_computed AS is_computed, ty.is_user_defined AS is_user_defined
       FROM sys.columns c
       JOIN sys.objects o ON o.object_id = c.object_id
       JOIN sys.schemas s ON s.schema_id = o.schema_id
       JOIN sys.types ty ON ty.user_type_id = c.user_type_id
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
               JOIN sys.objects ro ON ro.object_id = fkc.referenced_object_id
               JOIN sys.schemas rs ON rs.schema_id = ro.schema_id
               JOIN sys.columns rc ON rc.object_id = fkc.referenced_object_id AND rc.column_id = fkc.referenced_column_id
              WHERE o.is_ms_shipped = 0
                AND (@only_schema IS NULL OR s.name = @only_schema)) x
      ORDER BY x.table_schema, x.table_name, x.constraint_name, x.ordinal_position
        FOR JSON PATH, INCLUDE_NULL_VALUES) AS [constraints]
    FOR JSON PATH, WITHOUT_ARRAY_WRAPPER, INCLUDE_NULL_VALUES);
SELECT @export AS krusgraph_export;
```

### PostgreSQL: `krusgraph-export-postgres.sql`

```sql
-- Krusgraph database export for PostgreSQL (round DBEXP1; format krusgraph-db-export, version 1)
-- Read-only. It reads information_schema.columns and the catalogs pg_namespace, pg_class (reltuples: the row
-- estimate the planner keeps), pg_constraint, pg_index, pg_attribute and pg_inherits. It reads no row of any table,
-- writes nothing, creates nothing and connects to nothing. Read it before you run it. PostgreSQL 11 or later.
--
--   psql -X -q -A -t -d <database> -f krusgraph-export-postgres.sql -o krusgraph-export.json
--
-- One schema only: replace NULL in "params" below with its name in single quotes.
-- information_schema.columns lists only the columns of tables the signed-in role has some privilege on.
-- Exact row counts are left out on purpose: they read every row. Krusgraph's plan gives a separate counting query
-- (after_landing.source_sql) to run when you accept that.
WITH params AS (
    SELECT CAST(NULL AS text) AS only_schema
),
rels AS (
    SELECT c.oid, n.nspname AS table_schema, c.relname AS table_name, c.relkind, c.reltuples
      FROM pg_catalog.pg_class c
      JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
     CROSS JOIN params
     WHERE c.relkind IN ('r', 'p', 'v', 'm', 'f') AND NOT c.relispartition
       AND n.nspname NOT IN ('pg_catalog', 'information_schema')
       AND n.nspname NOT LIKE 'pg\_toast%' AND n.nspname NOT LIKE 'pg\_temp%'
       AND (params.only_schema IS NULL OR n.nspname = params.only_schema)
),
tbl AS (
    SELECT r.table_schema, r.table_name,
           CASE r.relkind WHEN 'r' THEN 'BASE TABLE' WHEN 'p' THEN 'PARTITIONED TABLE' WHEN 'v' THEN 'VIEW'
                          WHEN 'm' THEN 'MATERIALIZED VIEW' ELSE 'FOREIGN TABLE' END AS table_type,
           CASE WHEN r.relkind = 'p' THEN (SELECT CAST(SUM(GREATEST(ch.reltuples, 0)) AS bigint)
                                             FROM pg_catalog.pg_inherits ih
                                             JOIN pg_catalog.pg_class ch ON ch.oid = ih.inhrelid
                                            WHERE ih.inhparent = r.oid)
                WHEN r.relkind IN ('r', 'm') AND r.reltuples >= 0 THEN CAST(r.reltuples AS bigint)
                ELSE NULL END AS row_count
      FROM rels r
),
col AS (
    SELECT c.table_schema, c.table_name, c.column_name, c.ordinal_position, c.data_type, c.udt_name,
           c.character_maximum_length, c.numeric_precision, c.numeric_scale, c.datetime_precision,
           c.is_nullable, c.is_generated
      FROM information_schema.columns c
      JOIN rels r ON r.table_schema = c.table_schema AND r.table_name = c.table_name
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
     WHERE k.contype IN ('p', 'u', 'f')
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
```

## 3. The format

One JSON object, `krusgraph-db-export` version 1. The reader refuses a file with any entry or field that is not listed
here (so a file with row values added by hand is refused, not read), a file over 2 MiB (the migration tools' limit,
`migration_tools.MAX_EXPORT_BYTES`; export one schema with the script's `only_schema`), and a file whose `engine` is not
the source asked for. Each refusal names the reason. Round B2's CSV export for SQL Server
(`connect_export.EXPORT_SQL`, INFORMATION_SCHEMA only) is read too, without unique indexes, constraint status or row
estimates.

| Entry | Holds |
|---|---|
| `format`, `version`, `engine` | `krusgraph-db-export`, `1`, `sqlserver` or `postgres` |
| `database`, `server_version` | the database's name; SQL Server's major version (13 = 2016 ... 17 = 2025) or PostgreSQL's `server_version_num` |
| `server_edition` | SQL Server only: `EngineEdition` (5 Azure SQL Database, 8 Azure SQL Managed Instance) |
| `tables` | one row per table or view: `table_schema`, `table_name`, `table_type` (BASE TABLE, VIEW; PostgreSQL also PARTITIONED TABLE, MATERIALIZED VIEW, FOREIGN TABLE), `row_count` (the engine's estimate); SQL Server also `temporal_type`, `is_memory_optimized`, `is_external`, `has_clustered_columnstore` |
| `columns` | one row per column: `table_schema`, `table_name`, `column_name`, `ordinal_position`, `data_type`, `is_nullable`; SQL Server `max_length`, `precision`, `scale`, `is_computed`, `is_user_defined`; PostgreSQL `udt_name`, `character_maximum_length`, `numeric_precision`, `numeric_scale`, `datetime_precision`, `is_generated` |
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

What a role sees: SQL Server shows a role the metadata of the objects it has some permission on (metadata visibility;
`sys.partitions` needs only membership in public). PostgreSQL's `information_schema.columns` lists only the columns of
tables the role has a privilege on; the catalogs list every table. A table the role cannot see is not in the file, and
the plan says what it found missing (a table with no columns, a foreign key whose target is not in the file).

## 5. Security

- No credential reaches Krusgraph: the customer runs the script with their own sign-in, in their own tool.
- Nothing connects to the database: not the local CLI, not the local MCP server, not the hosted server. The plan reads
  the file only.
- The customer reviews the script before running it (it is printed in full above and by `db-export-sql`) and the file
  before sending it.
- The scripts only read: a SET or DECLARE of their own variables and SELECTs on catalog views; no temporary table, no
  dynamic SQL, no EXEC. The test parses each script (sqlglot) and checks that every object it names is one of the
  catalog views listed in its header.
- The hosted server keeps nothing after the call (MIGHOST1) and refuses an export over 2 MiB unread.

## 6. The hosted tool and the listing

No new tool. With `KRUSGRAPH_MIGRATION_TOOLS` and `KRUSGRAPH_DB_EXPORT` on, `migration_plan` and `migration_compare`
take `source_system` = `sqlserver` or `postgres`; the answer adds `source_status` (each table's estimated rows and
primary key, each constraint's state and whether the plan used it, the findings). With `KRUSGRAPH_DB_EXPORT` alone on,
the tools listing has the same sha256 as with it off (85 747 characters of read-only tools, under the 86 250 cap); with
both on, the only change is the two values added to `source_system`'s enum (46 characters in the read-only listing).
`tests/test_dbexp1_db_export.py` checks both in fresh processes.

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
| [sqlcmd](https://learn.microsoft.com/en-us/sql/tools/sqlcmd/sqlcmd-utility) | 2026-10-10 (2026-10-20) | `-y 0` (default 256 characters for nvarchar(max)), `-h -1`, `-i`, `-o` |

Where the sources disagree or are silent:

- The PostgreSQL limitations page's metadata says 2026-02-27 (updated 2026-11-05); its footer says 2026-04-30.
- The PostgreSQL mirroring pages do not say whether a table needs a primary key; the SQL Server page says it does on
  2016-2022 and says nothing either way for 2025. The plan says "not stated" and does not guess.
- The mirroring pages name only Azure Database for PostgreSQL flexible server. A PostgreSQL elsewhere lands by Copy job;
  the export cannot tell where PostgreSQL runs, so the plan names both and says so.
- Azure SQL Database and Managed Instance have their own mirroring pages, not read in this round: for an export whose
  `server_edition` says Azure SQL, the plan offers Copy job and asks to read that page first.
- PostgreSQL's own catalog documentation (`pg_constraint.convalidated`, `pg_class.reltuples`, `pg_index.indpred`) could
  not be opened from this session: those column meanings are Unverified here, and the script is not run against a
  PostgreSQL server.

## 9. Not done, not run

- The scripts are not run against SQL Server or PostgreSQL in this round: parsed with sqlglot only. The FOR JSON nesting,
  sqlcmd's output with `-y 0` and psql's output are as the pages describe, not tried.
- Nothing is created in Fabric and no Fabric call is made; landing and counting are MG1's and MIGHOST1's, tried on mocks.
- Oracle and MySQL are not covered.
