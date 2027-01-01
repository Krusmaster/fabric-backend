# Snowflake or Azure Databricks to Microsoft Fabric with Krusgraph (MG1)

Round MG1, 16 November 2026, written by a scheduled Claude session with no live user, from the founder's question of
the same day: "När ska vi implementera databricks och snowflake migreringen? Vi kan implementera det också." It builds
the first slice of the design in [MIGRATION-PLATFORMS-DESIGN.md](MIGRATION-PLATFORMS-DESIGN.md) (W10): the inventory
from the source's own metadata, a plan per object, and the before-and-after counts. Qlik is out of scope here; it has
its own track ([QLIK-MIGRATION-PRODUCT.md](QLIK-MIGRATION-PRODUCT.md)).

The idea: a customer who moves from Snowflake or Azure Databricks to Fabric should get a checked model and a plan, not
only copied tables. The source already ships much of the model as metadata (layer 2 of the integration strategy):
declared PRIMARY KEY, UNIQUE and FOREIGN KEY constraints that neither platform enforces, table and column comments,
view definitions. Krusgraph reads them, treats them as candidates, and counts them in the rows on both sides.

Code: `fabric_backend/migrate/` (`metadata.py`, `plan.py`, `sqlrules.py`, `compare.py`, `demo.py`). CLI:
`fabric-backend migrate`. Local MCP tool: `plan_migration`. Tests: `tests/test_mg1_migrate.py` on synthetic exports
(`tests/fixtures/mg1/`).

Rules for this text and the code: no AI inside Krusgraph (every step is a rule, a lookup or a count); nothing about
speed or cost of either platform; Snowflake, Databricks and Fabric are product names only, and Krusgraph is not
affiliated with any of them.

---

## The flow at a glance (MIGFLOW1)

Round MIGFLOW1, 27 December 2026. The same flow as a drawn image: [img/migration-flow.svg](img/migration-flow.svg).

```mermaid
flowchart LR
  subgraph SRC[1. Sources]
    ERP[Primary source systems<br/>ERP and CRM, for example<br/>SAP, Business Central, Salesforce]
    SF[Snowflake<br/>tables, views, semantic views<br/>declared keys, not enforced]
    DB[Azure Databricks<br/>Unity Catalog tables, metric views<br/>declared keys, informational]
  end
  subgraph MS[2. Into OneLake, with Microsoft's tools, set up by a person]
    MSF[Mirroring Snowflake]
    MDB[Mirroring Azure Databricks Unity Catalog]
    SC[OneLake shortcuts]
    CJ[Copy job]
  end
  subgraph KG[3. Krusgraph: plans and checks, by rule]
    R[Reads the export and the landed rows]
    C[Counts declared keys and relationships:<br/>holds / duplicates / orphans]
    BA[Compares before and after]
    REP[Writes the migration report]
    DRY[Dry run of what to build]
    R --> C --> BA --> REP --> DRY
  end
  subgraph FAB[4. In Fabric, after the user's yes]
    GQL[API for GraphQL]
    SM[Semantic model, Direct Lake]
    RPT[Report]
    ONT[Fabric IQ ontology]
    V[Views]
    NB[Silver and gold notebooks with a pipeline]
    AG[Data agent]
    DP[New data products:<br/>Customer 360, quote to cash]
  end
  ERP --> CJ
  SF --> MSF
  SF --> CJ
  SF --> SC
  DB --> MDB
  DB --> CJ
  MSF --> R
  MDB --> R
  SC --> R
  CJ --> R
  SF -. metadata export and before-counts, files .-> R
  DB -. metadata export and before-counts, files .-> R
  DRY -->|confirm| GQL & SM & RPT & ONT & V & NB & AG & DP
  NOTE[Krusgraph creates nothing until the user confirms,<br/>and runs with the user's own Microsoft sign-in]
  NOTE -.- DRY
```

The primary systems and Snowflake or Azure Databricks are landed in OneLake with Microsoft's own routes, named as Learn
names them: [Mirroring Snowflake](https://learn.microsoft.com/en-us/fabric/mirroring/snowflake), [Mirroring Azure
Databricks Unity Catalog](https://learn.microsoft.com/en-us/fabric/mirroring/azure-databricks) (data read through
shortcuts; views and metric views don't appear), [OneLake
shortcuts](https://learn.microsoft.com/en-us/fabric/onelake/onelake-shortcuts) (for example a table shortcut to an Iceberg
folder) and [Copy job](https://learn.microsoft.com/en-us/fabric/data-factory/what-is-copy-job), with the per-object rules
and read dates in section 3; Krusgraph does not move the rows itself. Krusgraph reads the customer's metadata export and
the landed rows, counts the declared keys and relationships (holds, duplicates, orphans), compares before and after,
and writes the migration report; from the same plan it drafts the Fabric items and the cross-system data products as a
dry run, and creates them only after the user confirms, with the user's own sign-in. On the hosted server the two
migration tools and the report are behind `KRUSGRAPH_MIGRATION_TOOLS=1`, the declared-then-counted status behind
`KRUSGRAPH_MIGRATION_KEYS=1`, the semantic layer behind `KRUSGRAPH_MIGRATION_SEMANTIC=1` and Customer 360 and quote to
cash behind `KRUSGRAPH_CROSS_PRODUCTS=1`, all off by default. It is unit-tested on
synthetic exports with Fabric mocked.

## 1. The flow

| Step | Who | What |
|---|---|---|
| 1. Export the metadata | The customer, in Snowflake or Databricks | Runs the queries in section 2 and saves each result as a CSV file in one folder. No credentials reach Krusgraph |
| 2. Plan | Krusgraph, locally | `fabric-backend migrate <folder> --source snowflake\|databricks` or the `plan_migration` tool: per object the Fabric target, how it lands, the column types that do not carry, each view's SQL against Fabric T-SQL; the declared keys and links as candidates in a Krusgraph plan |
| 3. Land | The customer, in Fabric | Mirroring, a Copy job or a rebuild, as the plan says. Krusgraph creates nothing |
| 4. Count before | The customer, in the source | Runs `before_<source>.sql` (written by `--counting-sql DIR`) and saves the result, two columns `metric,value` |
| 5. Count after and compare | Krusgraph | Runs `after_fabric.sql` on the Fabric side (the local server over `FABRIC_ODBC`, read-only) or reads its saved result; validate_plan's checks prove keys, links and amounts there; the report puts both sides next to each other |

## 2. The export queries the customer runs

Each result goes into one folder as `<name>.csv` with a header row (or all of them into one JSON file
`{"tables": [...], "columns": [...], ...}`). Column names are read without case and without quotes. Replace `SHOP`
/ `shop` with the database or catalog and `SALES` / `sales` with the schema.

### 2.1 Snowflake

The view and column names below are from public knowledge of Snowflake, and the reader accepts the usual variations. Compare them with Snowflake's pages (`docs.snowflake.com`) before you run the queries.

```sql
-- tables.csv
SELECT TABLE_SCHEMA, TABLE_NAME, TABLE_TYPE, IS_TRANSIENT, IS_ICEBERG, IS_DYNAMIC, ROW_COUNT, COMMENT
FROM SHOP.INFORMATION_SCHEMA.TABLES WHERE TABLE_SCHEMA = 'SALES';

-- columns.csv
SELECT TABLE_SCHEMA, TABLE_NAME, COLUMN_NAME, ORDINAL_POSITION, DATA_TYPE, IS_NULLABLE, COMMENT
FROM SHOP.INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = 'SALES';

-- views.csv
SELECT TABLE_SCHEMA, TABLE_NAME, VIEW_DEFINITION
FROM SHOP.INFORMATION_SCHEMA.VIEWS WHERE TABLE_SCHEMA = 'SALES';

-- functions.csv (user-defined functions: a view that calls one is "manual")
SELECT FUNCTION_SCHEMA, FUNCTION_NAME FROM SHOP.INFORMATION_SCHEMA.FUNCTIONS WHERE FUNCTION_SCHEMA = 'SALES';

-- primary_keys.csv, unique_keys.csv, imported_keys.csv: INFORMATION_SCHEMA has no KEY_COLUMN_USAGE,
-- so the column lists come from SHOW ... KEYS, each saved with RESULT_SCAN
SHOW PRIMARY KEYS IN SCHEMA SHOP.SALES;   SELECT * FROM TABLE(RESULT_SCAN(LAST_QUERY_ID()));
SHOW UNIQUE KEYS IN SCHEMA SHOP.SALES;    SELECT * FROM TABLE(RESULT_SCAN(LAST_QUERY_ID()));
SHOW IMPORTED KEYS IN SCHEMA SHOP.SALES;  SELECT * FROM TABLE(RESULT_SCAN(LAST_QUERY_ID()));
```

### 2.2 Azure Databricks (Unity Catalog)

The information schema and its views (TABLES, COLUMNS, VIEWS, TABLE_CONSTRAINTS, KEY_COLUMN_USAGE,
REFERENTIAL_CONSTRAINTS, ROUTINES, ROW_FILTERS, COLUMN_MASKS) are listed on
https://learn.microsoft.com/en-us/azure/databricks/sql/language-manual/sql-ref-information-schema (ms.date 11 September
2026, read 16 November 2026), which also says it shows only what the reader has privileges on and needs no explicit
`SELECT` grant. The page of each view lists its columns.

```sql
-- tables.csv
SELECT table_schema, table_name, table_type, data_source_format, comment
FROM shop.information_schema.tables WHERE table_schema = 'sales';

-- columns.csv
SELECT table_schema, table_name, column_name, ordinal_position, data_type, full_data_type, is_nullable, comment
FROM shop.information_schema.columns WHERE table_schema = 'sales';

-- views.csv
SELECT table_schema, table_name, view_definition FROM shop.information_schema.views WHERE table_schema = 'sales';

-- routines.csv
SELECT routine_schema, routine_name FROM shop.information_schema.routines WHERE routine_schema = 'sales';

-- constraints.csv: one row per key column; a foreign key with the column it references
SELECT tc.table_schema, tc.table_name, tc.constraint_name, tc.constraint_type, kcu.column_name, kcu.ordinal_position,
       rk.table_schema AS ref_schema, rk.table_name AS ref_table, rk.column_name AS ref_column
FROM shop.information_schema.table_constraints tc
JOIN shop.information_schema.key_column_usage kcu
  ON kcu.constraint_catalog = tc.constraint_catalog AND kcu.constraint_schema = tc.constraint_schema
 AND kcu.constraint_name = tc.constraint_name
LEFT JOIN shop.information_schema.referential_constraints rc
  ON rc.constraint_catalog = tc.constraint_catalog AND rc.constraint_schema = tc.constraint_schema
 AND rc.constraint_name = tc.constraint_name
LEFT JOIN shop.information_schema.key_column_usage rk
  ON rk.constraint_catalog = rc.unique_constraint_catalog AND rk.constraint_schema = rc.unique_constraint_schema
 AND rk.constraint_name = rc.unique_constraint_name AND rk.ordinal_position = kcu.position_in_unique_constraint
WHERE tc.table_schema = 'sales';

-- row_filters.csv and column_masks.csv (tables mirroring does not take)
SELECT table_schema, table_name FROM shop.information_schema.row_filters WHERE table_schema = 'sales';
SELECT table_schema, table_name, column_name FROM shop.information_schema.column_masks WHERE table_schema = 'sales';
```

## 3. What Krusgraph does with them

**The model.** A declared PRIMARY KEY (or, without one, the first UNIQUE) becomes the table's key, and a FOREIGN KEY a
link, with the rule `Snowflake metadata` or `Databricks metadata` and the provenance `declared by metadata (Snowflake)` or
`declared by metadata (Databricks)`, the same pattern as the SAP CSN reader ([SAP-CSN.md](SAP-CSN.md)). They are
candidates: Azure Databricks says primary key, foreign key and unique constraints "are informational only and aren't
enforced" (https://learn.microsoft.com/en-us/azure/databricks/tables/constraints, ms.date 15 December 2026, read 27
December 2026; unique constraints are in Public Preview there from Databricks Runtime 18.2); for Snowflake's standard
tables, read its page on constraints. A foreign key whose referenced columns are not the target's declared key is not
applied and is listed with why; keys the caller passes win. Tables without declarations get Krusgraph's name rules as
before. Comments are carried into the report.

**The plan per object.** Every rule is a lookup on the pages below, first opened on 16 November 2026 and each read again
on 27 December 2026 (round MIGLEARN1). In the code every page carries its date and the day it was read
(`plan.DOCS`), and every landing, target and column finding names its page and that day:

| Page | Its date | What it says that the plan uses |
|---|---|---|
| [Mirroring Snowflake](https://learn.microsoft.com/en-us/fabric/mirroring/snowflake) | 2025-09-16, updated 2026-10-23 | Managed and Iceberg tables: yes (Iceberg: a storage connection, the metadata mirrored through shortcuts); views and materialized views: yes, "Supported with syncs every 12 hours"; external, transient, temporary and dynamic tables: no. The Snowflake user needs `CREATE STREAM`, `SELECT`, `SHOW` and `DESCRIBE` on tables |
| [Snowflake mirroring limitations](https://learn.microsoft.com/en-us/fabric/mirroring/snowflake-limitations) | 2026-02-26, updated 2026-10-23 | At most 1,000 tables; "Mirror all data" takes the first 1,000 by schema and table name; a DDL change triggers a reseed; Snowflake RLS and CLS policies are not replicated |
| [Mirroring Azure Databricks](https://learn.microsoft.com/en-us/fabric/mirroring/azure-databricks) | 2026-10-24, updated 2026-10-28 | "there is no data movement or data replication": the catalog structure is mirrored and data read through shortcuts; "Views and metric views don't appear"; external tables that are not Delta are not displayed |
| [Azure Databricks mirroring limitations](https://learn.microsoft.com/en-us/fabric/mirroring/azure-databricks-limitations) | 2025-12-19, updated 2026-10-28 | Not supported: tables with RLS/CLM policies, Lakehouse federated tables, Delta sharing tables, views |
| [Secure mirrored Azure Databricks](https://learn.microsoft.com/en-us/fabric/mirroring/azure-databricks-security) | 2026-05-01, updated 2026-05-02 | "Unity Catalog policies and permission aren't mirrored in Fabric" |
| [Iceberg tables in OneLake](https://learn.microsoft.com/en-us/fabric/onelake/onelake-iceberg-tables) | 2026-12-15, updated 2026-12-16 | A table shortcut to an Iceberg folder appears as a Delta table; column renames not supported; time and Iceberg V3 types dropped; Snowflake-written INT64, double or decimal with precision >= 10 "might not be consumable by all Fabric engines". The page's steps and its troubleshooting disagree on whether the shortcut may sit under a schema |
| [Copy job connectors](https://learn.microsoft.com/en-us/fabric/data-factory/copy-job-connectors) | 2026-11-09 | Snowflake: source and destination, full load, watermark incremental, and a CDC source. Azure Databricks: source and destination, full load, watermark incremental; not in the CDC table |
| [Lakehouse or Warehouse](https://learn.microsoft.com/en-us/fabric/fundamentals/decision-guide-lakehouse-warehouse) | 2026-09-14 | Spark: Lakehouse; T-SQL: Warehouse; multi-table transactions: Warehouse; structured and unstructured data, or not sure: Lakehouse |
| [Data types](https://learn.microsoft.com/en-us/fabric/data-warehouse/data-types) | 2026-12-01 | Warehouse tables: json as varchar, no datetimeoffset ("Use datetime2"), geography as a pair, varbinary or text; on the SQL analytics endpoint a Delta type not in the mapping table is not represented as a column |
| [T-SQL surface area](https://learn.microsoft.com/en-us/fabric/data-warehouse/tsql-surface-area) | 2026-09-16, updated 2026-10-14 | QUALIFY, GROUP BY ALL, ORDER BY ALL and MERGE (Warehouse) are supported; recursive queries and materialized views are not; regular expression scalar functions are a preview feature, the table-valued ones aren't available |
| [Table constraints](https://learn.microsoft.com/en-us/fabric/data-warehouse/table-constraints) | 2026-09-08, updated 2026-09-09 | PRIMARY KEY, UNIQUE and FOREIGN KEY only as NOT ENFORCED, added with ALTER TABLE |
| [Migration Assistant](https://learn.microsoft.com/en-us/fabric/data-warehouse/migration-assistant) | 2025-08-19, updated 2026-09-29 | Lists Azure Synapse Analytics dedicated SQL pool, SQL Server and other SQL Database Engine platforms, and Teradata metadata (preview); not Snowflake or Azure Databricks |
| [Migration overview](https://learn.microsoft.com/en-us/fabric/fundamentals/migration) | 2026-04-07, updated 2026-09-29 | No migration guide for Snowflake or Azure Databricks is listed |
| [Databricks constraints](https://learn.microsoft.com/en-us/azure/databricks/tables/constraints) | 2026-12-15, updated 2026-12-16 | Primary key, foreign key and unique constraints are informational only and aren't enforced |

No page above says whether mirroring carries the source's primary, unique or foreign keys; the plan says "not stated" for
that (`report["mirroring"]`) and takes the keys from the export. `report["microsoft_routes"]` lists what the Migration
Assistant and the migration overview cover.

So, per object:

- **Snowflake managed table**: Mirroring, Copy job as the alternative. **Transient, temporary, dynamic or external**:
  Copy job. **Iceberg**: mirroring through a storage connection, or a OneLake table shortcut to the Iceberg folder; its
  time columns and wide numbers are listed from the Iceberg page. **Materialized view**: rebuilt as a view or a table
  (Fabric Data Warehouse has no materialized views). **Beyond the first 1,000 mirrorable tables**: flagged.
- **Databricks Delta table, materialized view, streaming table**: mirroring for the parallel run (the data stays in
  Databricks storage), then a Copy job to own it in Fabric. **Non-Delta external**, **row filter or column mask**: Copy
  job, and the security is a manual design task. **Federated (FOREIGN)**: manual, from the system it federates.
- **Views of both**: rebuilt as Fabric views from the translated SQL; a Snowflake view's rows can be mirrored meanwhile.
- **Target**: a table with a semi-structured column (VARIANT, OBJECT, ARRAY, MAP, STRUCT) goes to a Lakehouse (rule
  T1); otherwise the caller's choice, Lakehouse by default (T2; `--target warehouse` for T-SQL development or
  multi-table transactions).
- **Columns that do not land plainly**: semi-structured types, time zone timestamps (TIMESTAMP_TZ, TIMESTAMP_LTZ),
  Databricks TIMESTAMP_NTZ (not in the endpoint's mapping table), GEOGRAPHY and GEOMETRY, INTERVAL.

**View SQL.** `sqlrules.py` finds the constructs in each view and gives one of three statuses, with the line:

| Status | What |
|---|---|
| translated by rule | `IFF` and Databricks `if` to `IIF`; `NVL`, `IFNULL` to `COALESCE`; `ZEROIFNULL(x)`; `x::type` and `f(x)::type` to `CAST`; `col:a.b` to `JSON_VALUE(col, '$.a.b')` (with a cast when one follows); `LISTAGG` to `STRING_AGG`; one-argument `TO_DATE`; `CURRENT_TIMESTAMP()`; Databricks `date_add(d, n)`; backticks to brackets; a final `LIMIT n` to `TOP n`; `CREATE [OR REPLACE] VIEW` to `CREATE OR ALTER VIEW` |
| supported in Fabric | `QUALIFY`, `GROUP BY ALL`, `ORDER BY ALL`, `MERGE` (Warehouse), from the T-SQL surface area page |
| manual | `FLATTEN`, `LATERAL VIEW` / `explode`, semi-structured construction and parsing, array aggregation, time travel (`AT`, `BEFORE`, `VERSION AS OF`, `TIMESTAMP AS OF`), recursive queries, sequences, `MATCH_RECOGNIZE`, `PIVOT`, `ILIKE`, `RLIKE` / regular expressions (Fabric's regular expression scalar functions are a preview feature), `MATERIALIZED VIEW`, `NVL2` / `DECODE`, sampling, stages, lambdas, a call to a user-defined function from the export, a path with an index, and any source function or `::` a rule could not rewrite (its argument too complex) |

A view gets a T-SQL draft only when nothing in it is manual; anything a rule did not rewrite makes it manual rather than
passing through. String literals and comments are never rewritten. A draft is still a draft: run it and compare. Each
construct found names the Learn page its Fabric side rests on and the day that page was read, or says "unverified" when it
rests on no Learn page (`sqlrules.BASIS`); the rewrites themselves (`IFF` to `IIF` and the rest) carry that word.

**After landing.** One counting query per side, built from the plan: per table the rows, the key's distinct values and
NULLs, the totals of number columns that are neither key nor link; per link the orphans. On the Fabric side
validate_plan's existing checks run on the same plan (keys unique, links without orphans, header amounts repeated by
a join). Then the two sides next to each other.

## 4. Measured on the synthetic sample

`python -m fabric_backend.migrate.demo` runs it all on the synthetic Snowflake export in `tests/fixtures/mg1/snowflake/`
with made-up rows in two SQLite databases standing in for Snowflake and the Fabric SQL analytics endpoint (planted: a
duplicate customer under a declared key, an order for a customer that does not exist, a line of an order that does not
exist, one line lost in landing, and the transient EVENTS table not landed). Measured 16 November 2026:

- 4 declared keys and 3 declared links became candidates with the rule `Snowflake metadata`.
- Landing: CUSTOMERS, ORDERS, ORDER_LINES and PRODUCTS by mirroring; EVENTS by a Copy job (transient: mirroring does
  not take it); the four views rebuilt. Views: V_LATEST_ORDER and V_TOP_CUSTOMERS translated by rule; V_ORDER_MARGIN
  manual (user-defined function MARGIN_PCT); V_PRODUCT_ATTRIBUTES manual (FLATTEN).
- Checks on the Fabric side: 3 of 4 keys unique, 1 of 3 relationships hold without orphans (CUSTOMERS' declared key
  has a duplicate on both sides; one orphan order and one orphan line, on both sides: the migration kept them, and the
  checks show they were there before).
- The comparison found 4 differences:
  - events: no count after (the table is not on that side, or the query was not run)
  - order_lines: rows 6 before, 5 after (-1)
  - order_lines.quantity: total 12 before, 11 after (-1)
  - order_lines.line_amount: total 2100 before, 1800 after (-300)

The Databricks fixture (`tests/fixtures/mg1/databricks/`) is planned and its views translated in the tests; no rows
are made up for it.

## 4a. On the hosted server (MIGHOST1, behind `KRUSGRAPH_MIGRATION_TOOLS=1`)

Round MIGHOST1, 27 December 2026. With the operator switch `KRUSGRAPH_MIGRATION_TOOLS=1` (off by default) the hosted
server registers two tools that run the same code as `plan_migration` (`fabric_backend/migration_tools.py` around
`migrate.plan_migration`). Off, the hosted server's tools/list, its instructions and the docs are as before.

| Tool | Given | Returns |
|---|---|---|
| `migration_plan` | `export`: the files of section 2 as `{file name: CSV text}` (or JSON rows), `source_system` (`snowflake` or `databricks`), `source_schema` when the export holds more than one | the tables, per object the target and landing, `not_carried` (column types and security that do not carry over), the declared keys and links under `candidates` with the status "declared, not counted", `after_landing.source_sql` (the counting query to run in the source) and `next_steps`. Reads nothing in Fabric; creates nothing |
| `migration_compare` | the same `export`, `before` (the result of `source_sql`, CSV `metric,value`), and `workspace`, `source`, `schema` where the tables landed | the same counts on the Fabric side, read with the signed-in user's own token over the read route `validate_plan` uses, next to `before`: `verdict`, `differences`, per table and link; `fabric_checks` with validate_plan's checks of the declared keys and links. Only counts and sums |

Limits: the export's files together up to 2 MiB, `before` up to 512 KiB; larger is refused unread (kind `bad_input`).
One call reads at most 3,000 tables and views and 5,000 columns of one table (kind `bad_input` over that; choose fewer
tables). A view definition with more than 1,000 `::` casts on a parenthesis is left for a person.
An export the reader cannot read (no `tables.csv`, no `columns.csv`, two schemas without `source_schema`) is refused
with the reason (kind `bad_input`); a Fabric schema with none of the export's tables answers kind `table_not_found`;
Fabric's own refusals keep their kinds (`no_access`, `not_found`, `sign_in`, `rate_limited`, ...).

Equal counts do not prove equal values; both answers say so. Tested with Fabric mocked (SQLite) on the synthetic exports
in `tests/fixtures/mg1/` (`tests/test_mighost1_migration_tools.py`).

## 4b. Declared, then counted (MIGKEYS1, behind `KRUSGRAPH_MIGRATION_KEYS=1`)

Round MIGKEYS1, 27 December 2026. With the operator switch `KRUSGRAPH_MIGRATION_KEYS=1` (off by default) the answers of
`plan_migration` (local), `migration_plan` and `migration_compare` (hosted, with `KRUSGRAPH_MIGRATION_TOOLS=1`) carry
`declared_status`: one entry per PRIMARY KEY, UNIQUE and FOREIGN KEY the export declares, with what the source declared
and what Fabric counted kept apart (`fabric_backend/migrate/declared.py`). Off, every plan and answer is as before; the
tool listing is the same with the switch on or off.

| `declared_status` | When |
|---|---|
| `holds` | a key: unique and without NULLs in every landed row; a link: every row with a value finds its parent |
| `duplicates` | a key with duplicate rows, with `duplicates` (the count) |
| `nulls` | a key with NULLs in its columns, with `nulls` (the count) |
| `orphans` | a link whose rows point at nothing, with `orphans` and `share` (orphans per row with a value) |
| `not_counted` | with `reason`: not landed or not counted yet, the table or a column is missing in Fabric, a second UNIQUE (the plan takes one key per table), or the count failed |

Each entry names the rule (`K0` declared key, `R0` declared foreign key; the plan's own rule `Snowflake metadata` or
`Databricks metadata` as `plan_rule`) and where it was declared, for example "declared in Snowflake, not enforced"
(section 3). Fabric's counts are `fabric_counted` and come from the same `validate_plan` call `migration_compare` and
`plan_migration` with `fabric_schema` already make; nothing else is queried. With the source's before-counts the
source's own duplicates and orphans are under `source_counted`. Only counts leave either side.

Only a declared key or link that holds is listed under `offered`; every other counted status is a sentence under
`findings` ("... declared in Snowflake, not enforced; Fabric counted 1 duplicate rows ...; not offered as a key").
Keys and links Krusgraph's own rules find (K2 to K6, R1 to R6) that the source did not declare are under `undeclared`,
with their rule and `counted_status`, never mixed with the declared ones. `migration_plan` reads no Fabric side, so
there every declared entry is `not_counted` until `migration_compare` counts it.

With `KRUSGRAPH_FK1=1` as well, `declared_status.ddl` holds the `NOT ENFORCED` statements of
[CONSTRAINTS.md](CONSTRAINTS.md) for the declared keys and links that hold, and each entry's `ddl` names its statement (a
link whose target key does not hold gets none, with `ddl_left_out`). It is a draft: Krusgraph runs none of the statements,
and the tools stay dry runs. Tested with Fabric mocked (SQLite) on synthetic Snowflake and Databricks exports
(`tests/test_migkeys1_declared_status.py`).

## 4c. The migration report (MIGREP1, behind `KRUSGRAPH_MIGRATION_TOOLS=1`)

Round MIGREP1, 27 December 2026. One file for the delivery document, in the same form as `review_plan`'s: a JSON file
(`krusgraph-migration.<source>.<schema>.json`, format `krusgraph-migration-report`) and a Markdown report next to it
(`fabric_backend/migrate/report.py`). The same input gives the same bytes; the only date in it is the one the caller
passes. Eight sections:

1. Source and schema, and the export's digest (`sha256:` of its rows as read).
2. The plan: per object the Fabric target and its route (mirroring, shortcut, copy, rebuild or manual), with the
   Learn page and the day it was read.
3. What mirroring does not carry (`mirroring` of section 3), each with its Learn page and read date, and Microsoft's
   own routes.
4. The declared keys and links, each with its counted status and what was counted when the plan's answer has one
   (`declared_status`, per entry or as its `keys` and `links` lists); otherwise "not counted". Nothing is guessed
   from other counts.
5. Decisions made (the Fabric target, a person's accept or reject, with review_plan's item ids) and still open
   (proposed, open questions, declared but not applied).
6. Before and after: rows and totals per table, orphans per link, from the comparison (local) or from
   `migration_compare`'s answer (hosted). Equal counts do not prove equal values.
7. What has been built in Fabric, from a create tool's answer or `verify_build`'s; otherwise "Nothing built".
8. What a person does by hand, and what Krusgraph does not do.

Hosted: `migration_plan` with `report` answers the report instead of the plan: `report={}`, or
`report={"date": "2026-12-27", "decisions": [...], "compare": <migration_compare's answer>, "build": <verify_build's answer>}`
(up to 512 KiB). One argument rather than a new tool, so the read-only listing stays where it was (texts of the two
migration tools were shortened to pay for it). Without `report` the answer is the plan, as before.

Local: `fabric-backend migrate EXPORT --source snowflake --schema SALES --migration-report DIR [--date 2026-12-27]
[--decisions decisions.json] [--build verify.json]` writes both files into `DIR`; with `--before` and `--after` the
report has section 6. The options exist only with `KRUSGRAPH_MIGRATION_TOOLS=1`.

An excerpt, from the synthetic Snowflake export and synthetic rows of section 4 (the whole report is
`tests/golden/migrep1_snowflake_report.md`):

```
## 4. Declared keys and relationships against what was counted

| Declared | Rule | Status | Counted |
| --- | --- | --- | --- |
| key of CUSTOMERS: CUSTOMER_ID (PRIMARY KEY) | Snowflake metadata | not counted | - |
| ORDERS.CUSTOMER_ID → CUSTOMERS.CUSTOMER_ID (FK_ORDERS_CUSTOMER) | Snowflake metadata | not counted | - |

## 6. Before and after

**4 difference(s).** counts and totals, not values: equal numbers do not prove that every value is equal (a row can change and another change back).

| Table | Rows before | Rows after | Totals before → after |
| --- | --- | --- | --- |
| events | 2 | - | not on the after side |
| order_lines | 6 | 5 | quantity 12 → 11; line_amount 2100 → 1800 |

## 7. Built in Fabric

Nothing built.
```

Tested on the synthetic exports in `tests/fixtures/mg1/` (`tests/test_migrep1_migration_report.py`).

## 4d. The semantic layer, declared then counted (MIGSEM1, behind `KRUSGRAPH_MIGRATION_SEMANTIC=1`)

Round MIGSEM1, 27 December 2026. A semantic layer declares keys and joins that nothing enforces. With the operator
switch `KRUSGRAPH_MIGRATION_SEMANTIC=1` (off by default) a semantic-layer file in the export is read
(`fabric_backend/migrate/semantic.py`): its keys and relationships become candidates of the migration plan with a rule
of their own, and the same `validate_plan` call that gives MIGKEYS1's `declared_status` (section 4b) counts them on the
landed rows. The answer carries `semantic_layer`; the migration report (section 4c) has a section "4b. The semantic
layer against what was counted" after section 4. Off, every plan, answer and report is as before, byte for byte (the
same sha256 as `origin/main` for the same export with the YAML files in it), and the tool listing is the same with the
switch on or off.

**Why a switch of its own, not `KRUSGRAPH_MIGRATION_KEYS`.** Reading a new kind of file is a new input. An operator who
has `KRUSGRAPH_MIGRATION_KEYS` on keeps exactly the answers they have today; the semantic layer is counted by the same
code (`declared.py`'s statuses and words), so the two switches can be turned on together.

**How the file is given.** Hosted (`migration_plan`, `migration_compare`): as one more entry of `export`, for example
`{"tables.csv": "...", "columns.csv": "...", "sales.ossie.yaml": "<the YAML text>"}`. A name ending in `.yaml` or
`.yml` is read as a semantic file, and so is a name without `.csv` or `.json` whose text starts with a key such a file
starts with (`version:`, `semantic_model:`, `datasets:`, `tables:`, `source:` and a few more). No new argument. Local
(`plan_migration`, `fabric-backend migrate`): the `.yaml` and `.yml` files in the export folder. Up to 20 files, 512 KiB
each and 2 MiB together; a larger file is not opened and is listed with the reason.

**Formats and versions, as their sources show them:**

| Format | Read | Versions | Keys and relationships | Source (read 27 December 2026) |
|---|---|---|---|---|
| Apache Ossie | one model at the root, or the `semantic_model` array with one model | `0.1.1`, `0.2.0.dev0`, `0.3.0.dev0` | `primary_key`, `unique_keys`; `relationships` (`from`, `to`, `from_columns`, `to_columns`, `cardinality`) | [core-spec/spec.md](https://raw.githubusercontent.com/apache/ossie/main/core-spec/spec.md) (0.3.0.dev0, a draft; its version history names 0.1.1 as the release and says documents that declare 0.2.0.dev0 must declare 0.3.0.dev0) |
| Snowflake's Ossie export | as Ossie | `0.1.1` | as Ossie; the expressions are `SNOWFLAKE` dialect entries | [SYSTEM$READ_OSSIE_YAML_FROM_SEMANTIC_VIEW](https://docs.snowflake.com/en/sql-reference/functions/system_read_ossie_yaml_from_semantic_view) (preview; no page date): returns `version: "0.1.1"` and a `semantic_model` array; "Non-EQUI relationships (ASOF, RANGE)" are "Silently dropped from output" |
| Fabric semantic view | as Ossie, no `fields`, relationships on columns | `0.2.0.dev0` | as Ossie | [Semantic view YAML syntax reference](https://learn.microsoft.com/en-us/fabric/fundamentals/semantic-views-yaml-reference) (updated 2026-11-20) |
| Snowflake semantic view YAML | `tables` (`base_table`, `primary_key.columns`, `unique_keys[].columns`, dimensions, time_dimensions, facts, metrics), view-level `metrics` | the page names no version field | `relationships` (`left_table`, `right_table`, `relationship_columns`); an `asof` or `range` column is not an equality join and is not counted | [YAML specification for semantic views](https://docs.snowflake.com/en/user-guide/views-semantic/semantic-view-yaml-spec) (no page date) |
| Databricks metric view | `source`, `joins` (nested too), `fields` or `dimensions`, `measures` | `0.1`, `1.1` | each join: `on` (equalities joined by AND, each column qualified with `source.`, the parent join's name or the join's own name) or `using`; `cardinality` `many_to_one` (the default) or `one_to_many` | [YAML reference](https://docs.databricks.com/aws/en/uc-semantics/metric-views/yaml-reference) and [feature availability](https://docs.databricks.com/aws/en/uc-semantics/metric-views/feature-availability) (both updated 23 Dec 2026) |

Where the sources disagree: Snowflake writes `0.1.1` with the wrapper; Fabric's semantic views take `0.2.0.dev0` and
say their supported constructs "differ from the Apache Ossie core specification"; the Ossie specification and the
converters are at `0.3.0.dev0`, where keys and relationships name *fields* ("not columns of those datasets' sources").
Krusgraph reads all three: a name that is a field is read as the field's column when the field's expression is one
column (a computed field is listed and not counted); without fields, the names are the table's columns, as Fabric's
flavour has them.

**What becomes a candidate.** A dataset (a Snowflake logical table, a metric view's source or join) maps to the export's
table by the last part of its source; a source that is a query is not a table and is not counted. A key the dataset
declares is one candidate per table (the plan takes one key per table; a second `unique_keys` entry is not counted). The
one side of a relationship (`to` for ManyToOne and OneToOne, `from` for OneToMany, the joined table for `many_to_one`)
is that table's key when the dataset declares none: the cardinality says each row there is matched at most once.
The rules are `semantic layer, Ossie`, `semantic layer, Snowflake semantic view` and `semantic layer, Databricks metric
view`. A key or link the source's metadata already declares wins, and the same declaration in both places is counted
once and named in both (`also`). They never become a person's `keys` or `confirmed` in `review_arguments`, and they are
not listed among MIGKEYS1's `undeclared`.

**What is counted.** The statuses are MIGKEYS1's: `holds`, `duplicates`, `nulls`, `orphans`, `not_counted` with the
reason. A relationship holds when every row with a value finds its parent *and* the one side is unique: a many_to_one
join whose target has duplicate rows is `duplicates` ("so ManyToOne does not hold"). Only what holds is under
`offered`; every other counted status is a sentence under `findings`. A relationship the semantic layer declares and
that does not hold is never offered. Ossie says it itself: "Cardinality is informational and does not imply referential
integrity, join type, or filter propagation" (core-spec/spec.md, Cardinality); Databricks says of `at_most_one_match`
that "This relationship is not validated at runtime", and of joins that "In cases of many-to-many, the engine selects
the first matching row" (the YAML reference and the joins page, 23 Dec 2026).

**Measures and dimensions** are listed under `semantic_layer.defines` as "what the semantic layer defines", each with
its file, dataset, kind and expression as text (an `expr: |` block is kept with its lines). A metric that is one
aggregation of one column is also written in DAX in the model draft (section 4e); Krusgraph has no SQL to DAX translator
for the others. `defines.paths` names possible paths for those, as their own pages describe them: Fabric semantic views publish a metric that carries a DAX dialect entry (the syntax
reference above); Apache Ossie's converter for Power BI ([ossie-converters/microsoft](https://raw.githubusercontent.com/apache/ossie-converters/main/microsoft/README.md),
read 27 December 2026) converts between Ossie and a Power BI semantic model offline; Databricks also publishes a metric view
to Power BI itself, where "Power BI doesn't create relationships for the joins" and DirectQuery is the default (its
page "Publish metric views to Power BI" on docs.databricks.com, updated 23 Dec 2026, read 27 December 2026); that path
is named here and not in the answer.

**What is not read.** A file the YAML reader refuses (anchors, aliases, tags, several documents, a key given twice) is
listed with its line and nothing in it is counted; the rest of the plan goes on. The reader builds data only
(`safe_yaml.py`, the same one `validate_plan(ossie=...)` uses), never objects, and needs no YAML library. A version the
sources above do not show (for example `0.9.0`) is read for its measures, and every key and relationship in it is
`not_counted` with the reason. A file that is not one of the four formats is listed as not read.

An example, the synthetic metric view `tests/fixtures/migsem1/lines.metric_view.yaml` on the synthetic rows of section
4b (ORDERS has a duplicate order, one order line points at a product that is not there), from `migration_compare`:

```
semantic_layer.says: 1 semantic file(s) given, 1 read (Databricks metric view): 3 keys and 3 relationships declared,
  none enforced by a semantic layer. Fabric counted: 3 holds, 2 duplicates, 1 orphans. ...
source->orders    ManyToOne  duplicates  every row finds a parent, but ORDERS (ORDER_ID) is not unique: Fabric counted
                                         1 duplicate rows (2 distinct values in 3 rows), so ManyToOne does not hold
source->products  ManyToOne  orphans     Fabric counted 1 of 3 rows (33.3%) pointing at nothing
source->depots    ManyToOne  holds       Fabric counted a parent for all 3 rows with a value
offered.links: ORDER_LINES(DEPOT_ID) -> DEPOTS
defines.measures: Total quantity = SUM(qty); Lines per order = COUNT(*) / COUNT(DISTINCT order_id)
```

Tested with Fabric mocked (SQLite) on synthetic files (`tests/test_migsem1_semantic_layer.py`).

## 4e. From the semantic layer to a semantic model draft (OSSMIG1, the same switch)

Round OSSMIG1, 29 December 2026. A semantic layer carries meaning, not data. The chain is:

```
Snowflake semantic view      ┐
Databricks metric view       ├─ as it is, or as an Ossie file ─► Krusgraph counts its keys and links ─► semantic model draft
dbt semantic_manifest.json   ┘                                    on the rows landed in Fabric        └► the rest, with the reason
```

With `KRUSGRAPH_MIGRATION_SEMANTIC=1`, and once Fabric has counted (`migration_compare` on the hosted server, or
`plan_migration` with `fabric_schema` in the local one), `semantic_layer` also has `model`: the draft
(`fabric_backend/migrate/to_model.py`), written by the same code as `semantic_model_draft`, on the landed tables the file
names. Nothing is created. `detail="full"` returns its TMDL files; the summary names them. No tool has a new argument.

**Getting the file.**

| Platform | The file | Where it is described |
|---|---|---|
| Snowflake | the semantic view's YAML, or its Ossie export | the pages in section 4d |
| Databricks | the metric view's YAML definition | the pages in section 4d |
| dbt | `target/semantic_manifest.json`, which `dbt parse` writes | the package [metricflow 0.214.0](https://pypi.org/project/metricflow/0.214.0/) (its classes under `metricflow_semantic_interfaces/implementations`) and the [README of Apache Ossie's dbt converter](https://raw.githubusercontent.com/apache/ossie-converters/main/dbt/README.md), both read 29 December 2026 |

Apache Ossie's converters turn each of them into an Ossie file; Krusgraph reads that too, and does not need or run a
converter. If you have the platform's own file, give that one: it says the most. A dbt project's own YAML is not read,
because it names its tables with `ref()`.

**dbt.** A semantic model is a dataset, and `node_relation` its table. A `primary` entity is its key, a `unique` one another
key, and an entity that is `foreign` in one semantic model and primary or unique in another is a link between them. An
entity that joins columns to one text (`order_id || '-' || line_no`) is read as a key or link on those columns, and the
columns are what is counted; any other computed entity is listed. A `natural` entity is a key only within a period of
time and is not counted.

**What follows, and what does not.**

| In the file | In the draft |
|---|---|
| A dataset or logical table | its landed table; one that matches none is under `datasets` with the reason |
| A key | counted; `use.keys` has those that hold |
| A link on one column that holds | a relationship, active or inactive as in any draft |
| A link that does not hold, or was not counted | not in it: `links_not_in_it`, with the count |
| A link on several columns | counted; not in it, because a model's relationship has one column on each side. `create_silver_notebook` writes one combined key column, and a model on the silver tables relates on it |
| `SUM`, `AVG`, `MIN`, `MAX`, `COUNT`, `COUNT(DISTINCT)` of one column; `COUNT(*)` | a measure. The column's own type decides: `COUNT` of a TRUE/FALSE column is [COUNTA](https://learn.microsoft.com/en-us/dax/counta-function-dax), `MIN` and `MAX` of one have [no equivalent](https://learn.microsoft.com/en-us/dax/max-function-dax); `COUNT(DISTINCT)` is DISTINCTCOUNTNOBLANK |
| A ratio, a formula, a median or percentile, a running total, a conversion, a filter, a window | not in it: `metrics_not_in_it`, with its expression |
| Snowflake: `non_additive_dimensions`, `using_relationships`, `private_access` | not in it |
| Databricks: a measure over a joined table | not in it. A metric view reads the joined table through its join, so an order's amount is summed once per line; a model's measure reads the whole table |
| Databricks: any measure when the view has a `filter` | not in it |
| `COUNT(*)` on the whole model, in an Ossie file | not in it: it does not say which dataset's rows |
| A metric on a column that looks like personal data by its name | not in it; its DAX is shown for a person to add. The column itself is in the draft's table and is named under `personal_columns` |
| A metric with a table's or column's name | in it, as `<name> (metric)` |
| Two metrics with the same DAX | both in it, with a note to check the file |
| Descriptions, synonyms, labels, tags, filters, verified queries | `not_used`: how many of each |
| Rows, permissions, pipelines, code, reports | not in a semantic layer's file. Each is a job of its own |

**An example.** `tests/fixtures/ossmig1/dbt.semantic_manifest.json`, one invented shop with a product that is missing:

```
says: A semantic model draft on 5 landed tables: 2 of 4 declared relationships and 5 of 12 metrics are in it; the others are
      listed with the reason. Nothing was created.
links            ORDERS(CUSTOMER_ID) -> CUSTOMERS, ORDER_LINES(ORDER_ID) -> ORDERS
links_not_in_it  order_lines__products__product      Fabric counted 1 of 4 rows (25.0%) pointing at nothing
                 shipments__order_lines__order_line  it holds, but a model's relationship has one column on each side ...
measures         total_amount           SUM('ORDERS'[AMOUNT])
                 order_count            COUNTROWS('ORDERS')
                 orders_with_paid_flag  COUNTA('ORDERS'[IS_PAID])
                 buying_customers       DISTINCTCOUNTNOBLANK('ORDERS'[CUSTOMER_ID])
                 total_quantity         SUM('ORDER_LINES'[QUANTITY])
metrics_not_in_it
                 latest_paid_flag       the column is TRUE/FALSE (bit), which DAX MAX does not support
                 amount_sweden          it has a filter on its rows
                 amount_per_order       it is a ratio of two metrics, not one aggregation of one column
                 amount_running         it is a running total over a window of time, not one aggregation of one column
                 ... and paid_orders, median_amount, emails
```

**Then.** `create_semantic_model` takes `use.keys` and `use.confirmed` with the draft's `tables` (a dry run first). It suggests
its own measures; the ones above are in the draft's files. The same shop as a Snowflake view, a Databricks metric view and
a dbt manifest, each also as an Ossie file, is in `tests/test_ossmig1_chain.py`.

*Krusgraph is independent and not affiliated with Snowflake, Databricks or dbt. Apache, Apache Ossie and Ossie are either
registered trademarks or trademarks of the Apache Software Foundation in the United States and/or other countries;
Krusgraph is independent of the Foundation, which does not endorse it.*

## 4f. Ratios, filters and products as measures, in a model and compared (OSSMIG2, behind `KRUSGRAPH_MIGRATION_METRICS=1`)

Round OSSMIG2, 1 January 2027. Section 4e drafts the metrics that are one aggregation of one column. With
`KRUSGRAPH_MIGRATION_METRICS=1`, together with `KRUSGRAPH_MIGRATION_SEMANTIC=1`, three things are added:

1. more metrics are written in DAX: ratios, sums of products, filters, and metrics that use other metrics;
2. `create_semantic_model` takes the semantic files in `metrics` and puts the measures in the model, dry run first;
3. `migration_compare` gives two queries per measure and says whether the old number and the new one are equal.

It is a switch of its own because it changes the answers of section 4e. With it off, they are as they were.

**How a person does it.**

1. Take the file from the platform (section 4e) and land the tables.
2. Call `create_semantic_model` with `metrics={"shop.yaml": "<the file's text>"}`. Nothing is created. The answer's `metrics`
   lists each measure with the file's own SQL, the DAX, the table, the format and the description, and under
   `not_carried_over` every other metric with the reason.
3. Read the two lists. Then the same call with `dry_run=false`.
4. Run `reconcile.source_sql` in the old platform and `reconcile.dax` on the model, put the rows in one CSV, and give it to
   `migration_compare` as `before`, with the same file in `export`.

**A measure the model already has.** When the model has a measure with a metric's name and other DAX, it is listed under
`same_name`, and `dry_run=false` is refused until you choose: its name in `metrics.replace` (the file's metric takes its
place) or in `metrics.skip` (the metric is left out). An update of a model sends its whole definition; `replaces` lists
what would leave it. A measure Krusgraph suggests itself gives way to a metric with the same name or the same DAX.

**What is read.**

| File | What is read now |
|---|---|
| Snowflake semantic view | the YAML form, and the SQL form [`CREATE SEMANTIC VIEW`](https://docs.snowflake.com/en/sql-reference/sql/create-semantic-view): tables, relationships, facts, dimensions, metrics, synonyms and comments. A private fact or metric is used inside the metrics that name it, and is not a measure of its own |
| Databricks metric view | [joins](https://docs.databricks.com/aws/en/uc-semantics/metric-views/joins), `MEASURE()` references, the view's `filter` (written into every measure), and the [display name, format and synonyms](https://docs.databricks.com/aws/en/uc-semantics/agent-metadata). A window measure is held back |
| Apache Ossie | the metrics' SQL, display names, descriptions and synonyms |
| dbt `semantic_manifest.json` | as in section 4e, with products and conditions inside one aggregation |

A display name becomes the measure's name. A description, and the synonyms after the words "Also called", become the
description of the measure, table or column. A number, currency or percentage format becomes the measure's format; a byte
format and a short form such as 1.2M have no place in a model and are said in the measure's note.

**What is written in DAX, and how the two languages are made to agree.** SQL and DAX differ on empty values. A metric is
translated only when both give the same answer; where they differ by default, the DAX is written so that they do not.

| Case | SQL | DAX | What Krusgraph writes |
|---|---|---|---|
| `SUM(a) - SUM(b)`, one side empty | empty | [the other number](https://learn.microsoft.com/en-us/power-bi/connect-data/desktop-data-types) | `IF(NOT ISBLANK(...) && NOT ISBLANK(...), ...)` |
| `SUM(a) / SUM(b)`, divisor zero | [Snowflake](https://docs.snowflake.com/en/sql-reference/operators-arithmetic) and [Databricks](https://docs.databricks.com/aws/en/sql/language-manual/functions/slashsign) stop with an error | [DIVIDE is empty](https://learn.microsoft.com/en-us/dax/best-practices/dax-divide-function-operator) | `DIVIDE`, with a note. With `NULLIF(SUM(b), 0)` both are empty, and there is no note |
| Whole number / whole number | Snowflake and Databricks keep the decimals, [T-SQL cuts them](https://learn.microsoft.com/en-us/sql/t-sql/language-elements/divide-transact-sql) | keeps them | translated for the first two; held back where the platform is not known |
| `SUM(a * b)` on one table | one product per row | the same with SUMX | `SUMX`, with a number with decimals as a double, because a model's fixed decimal number [has four decimals](https://learn.microsoft.com/en-us/power-bi/connect-data/desktop-data-types) |
| `SUM(CASE WHEN c THEN x END)`, `FILTER (WHERE c)` | rows where `c` is true | the same | `CALCULATE` with [`KEEPFILTERS`](https://learn.microsoft.com/en-us/dax/keepfilters-function-dax), so a filter in the report stays |
| `c < 5`, `c` empty | not true | [empty counts as 0](https://learn.microsoft.com/en-us/dax/dax-operator-reference) | `NOT ISBLANK(c)` added |
| `c = 'SE'` | upper and lower case differ | [they do not](https://learn.microsoft.com/en-us/power-bi/connect-data/desktop-data-types) | `EXACT`, and only when the landed rows have no two spellings of one text |
| `COUNT` of nothing | 0 | [empty](https://learn.microsoft.com/en-us/dax/countrows-function-dax) | 0 inside a calculation; alone it stays empty. Snowflake's [COUNT_IF](https://docs.snowflake.com/en/sql-reference/functions/count_if) is empty on both sides |
| `AVG(x)` | the values that are there | [0 when rows have no value](https://learn.microsoft.com/en-us/dax/average-function-dax) | `DIVIDE(SUM, COUNT)` |

Two things are counted on the landed rows first: texts that differ only in upper and lower case or end with a space, and
decimal columns with more than four decimals. A metric that depends on such a column is held back, with the count. All
pages were read 1 January 2027; the full list of rules is at the top of `fabric_backend/migrate/metric_dax.py`.

**A metric across tables.** It is translated only when every relationship it needs was counted and holds, joins on one
column, is active in the model, and goes from many rows to one. Otherwise it is held back and the reason names the
relationship. A metric that would add a row up several times through the relationship is held back too.

**Held back, with the reason.** Window functions, running totals, `non_additive_dimensions`, `using_relationships`,
medians and percentiles, `ROUND` and every other function not in the table above, text functions, sub-queries, columns
that look like personal data by name, and every metric that uses a metric that is held back.

**An example.** `tests/fixtures/ossmig2/shop.semantic_view.sql`, the invented shop:

```
says: 8 of 13 metrics become measures; 5 are not carried over, each with the reason.
measures          revenue          SUM('ORDERS'[AMOUNT])
                  revenue_since    CALCULATE(SUM('ORDERS'[AMOUNT]), KEEPFILTERS('ORDERS'[ORDER_DATE] >= DATE(2026, 1, 3)))
                  revenue_se       SUMX(FILTER('ORDERS', EXACT(RELATED('CUSTOMERS'[COUNTRY]), "SE")), 'ORDERS'[AMOUNT])
                  units_per_order  DIVIDE(SUM('ORDER_LINES'[QUANTITY]), COUNT('ORDERS'[ORDER_ID]))
                  ... and net_revenue, average_order, paid_share, units_sold
not_carried_over  units_by_sku     it needs the relationship lines_to_products (lines to products), and it does not hold:
                                   Fabric counted 1 of 4 rows (25.0%) pointing at nothing
                  last_balance     it is not added up over orders.day
                  running          it is computed over a window of rows
                  rounded          it uses the function ROUND, which is not translated
                  order_count      it is private in the semantic view: a helper, used inside the metrics that name it
```

**The comparison.** `semantic_layer.reconcile` in the answer of `migration_compare` has three numbers per measure:

| Number | Who runs it |
|---|---|
| `source`: the metric's SQL in the old platform | you, from `source_sql` |
| `landed`: the same calculation in T-SQL on the landed rows | Krusgraph, in Fabric, with your permissions |
| `model`: the measure | you, from `dax`, in the [DAX query view](https://learn.microsoft.com/en-us/power-bi/transform-model/dax-query-view) |

`by="CUSTOMERS.COUNTRY"` also compares each measure per value of one column of a landed table: text, whole numbers or
dates, at most 200 different values, and not a column that looks like personal data. Those values are then in the answer.
A server with `KRUSGRAPH_NO_ROW_VALUES` refuses `by`; the totals are compared without it.

When are two numbers equal? Counts, and sums of whole numbers and decimals: when they are the same. An average, a ratio, a
product of two decimals and everything with floating-point numbers: within 0.0001, or within one part in a thousand
million of a large number, because platforms round at different decimals. Two such numbers under 0.01 that are not the
same are listed as "too small to tell". A time of day is not compared.

**How the rules are tested.** `tests/test_ossmig2_metric_rules.py` makes small tables with empty values, zeros, negative
numbers and repeated rows, and metrics at random from what is supported. Each metric runs as SQL in SQLite, and in DuckDB
and Spark when they are installed, and its DAX is worked out by `tests/dax_reference.py`, a small evaluator written from
the pages above. Both give the same answer, or the metric is held back. The evaluator is not a DAX engine; the comparison
above is where a model's own engine gives its number.

*Krusgraph is independent and not affiliated with Snowflake, Databricks or dbt.*

## 5. What Krusgraph does not do

- It connects to nothing on the source: no Snowflake or Databricks connection, no credentials. The files are the
  customer's exports.
- It creates nothing in Fabric: no mirrored database, Copy job, shortcut, table or view. `plan_migration` refuses
  `dry_run=false`.
- It moves no rows. Mirroring or a Copy job does, set up by a person.
- It translates views only, by the fixed rules above. Stored procedures, tasks, streams, notebooks, jobs, dbt models,
  dashboards and metric views are not translated.
- It applies no security. Snowflake row access and masking policies, Unity Catalog grants, row filters and column
  masks are listed for a person to design in Fabric.
- It does not prove equal values. Equal row counts, key counts, orphan counts and totals are evidence, not a
  row-by-row comparison.
- It is unit-tested on synthetic exports and SQLite (16 November 2026).

## 6. Open

- Compare the export queries and the constraint semantics with Snowflake's pages.
- A first run on a trial account of each source with synthetic data, written up in [LIVE-TEST.md](LIVE-TEST.md).
- The Fabric workload does not offer this yet. The hosted server has it only behind `KRUSGRAPH_MIGRATION_TOOLS=1` (section
  4a).
