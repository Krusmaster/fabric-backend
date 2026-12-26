# Platforms: what Krusgraph reads and builds on each

Round PLAT1, 22 December 2026. The public status page of each platform adapter behind the engine
([ARCHITECTURE.md](ARCHITECTURE.md)). The engine (keys K0–K5 and relationships R0–R4 by names, the counting rules R5,
K6 and R6, validation as counting queries, join paths, the dictionary, dbt tests) is the same everywhere; what differs
is how a platform's schema is read, where its SQL runs, and which objects can be drafted or created from the plan.
Status words are the site's: Tested end to end, Experimental, Draft only, Planned. "Nothing built" means there is no
code for that platform at all.

**The hosted server at krusgraph.com reads Microsoft Fabric only.** Every other platform below runs in the local stdio
server (`fabric-backend-mcp`) on your own machine, with your own sign-in to that platform. Krusgraph is independent and
not affiliated with Snowflake, Databricks, Google or the PostgreSQL project.

## At a glance

| Platform | Adapter | Read the schema | Plan (keys, links, rules) | Validate (counts in SQL) | Drafts | Builds (creates) | Tested how | Where |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Microsoft Fabric (lakehouse, warehouse, SQL database, mirrored database) | `platforms/fabric.py` | Tested end to end | Tested end to end | Tested end to end | Tested end to end (semantic model, ontology, notebooks, views, dbt, Git export, ...) | Tried live or dry run per tool (API for GraphQL, semantic model, report, ontology, notebooks, pipeline, data agent) | unit tests, golden answers, live runs against a workspace with synthetic data ([LIVE-TEST.md](LIVE-TEST.md)) | hosted and local |
| SQL Server and a Fabric SQL endpoint over ODBC | `platforms/local.py` | Experimental | Experimental | Experimental | Experimental (the same drafts; Fabric-only ones refused on SQL Server) | `create_views` only, dry run by default | unit tests; five tools ran against SQL Server 2022 in a container | local |
| Files and the synthetic shop (CSV, Excel, SQLite) | `platforms/local.py` | Experimental | Experimental | Experimental | as above | none | unit tests and golden answers; the 20-minute demo is Experimental | local, the demo |
| Databricks (Unity Catalog, SQL warehouse) | `platforms/databricks.py` | Draft only | Draft only | Draft only | Draft only (views, informational constraints, Lakeflow pipeline, metric views, bundle) | Draft only (`create_views`, `create_databricks_constraints`, `create_databricks_pipeline`, dry run by default) | unit tests with the REST API mocked; never run against a workspace ([DATABRICKS.md](DATABRICKS.md)) | local |
| Snowflake (INFORMATION_SCHEMA, SQL API v2) | `platforms/snowflake.py` (PLAT1) | Draft only | Draft only | Draft only | Draft only (views, dbt sources, semantic view YAML) | Draft only (`create_views`, dry run by default) | unit tests with the SQL API mocked; never run against an account ([SNOWFLAKE.md](SNOWFLAKE.md)) | local |
| Google BigQuery | none | Nothing built | Nothing built | Nothing built | Nothing built | Nothing built | — | — |
| PostgreSQL | none | Nothing built | Nothing built | Nothing built | Nothing built | Nothing built | — | — |

Two more ways reach Snowflake and Databricks data today, both on the Fabric side: a Snowflake database or Databricks
catalog **mirrored into Fabric** is read by the hosted server like any other Fabric item (Experimental until a live run),
and `plan_migration` plans a move from **exported metadata files** without connecting to either platform
([MIGRATE-DATABRICKS-SNOWFLAKE.md](MIGRATE-DATABRICKS-SNOWFLAKE.md)).
What a mirrored source brings along and what it leaves out (declared keys, Snowflake semantic views, Databricks views
and metric views), with the Learn pages: https://krusgraph.com/docs/concepts/mirrored-snowflake-databricks (not yet
tried live).

## Parity with Fabric's read → plan → validate → drafts

Fabric's path, which every adapter is measured against: read the schema with declared keys, plan by rules with the
rule on every result, count keys and links in the rows, then draft from the checked plan.

### Databricks: Draft only

- **Has:** Unity Catalog `information_schema` with informational constraints as K0/R0 and column tags for the
  personal-data rules; the SQL Statement Execution API; every read and counting tool; views, constraints, a Lakeflow
  pipeline, metric views, a bundle, lineage from the system tables.
- **Missing for parity:** one run against a real workspace (the live test is written, [LIVE-TEST.md](LIVE-TEST.md#databricks));
  `answer_query_draft` in Databricks SQL (Planned); `analysis_plan` on Databricks SQL; a hosted sign-in (a Databricks
  OAuth app, proposed in DATABRICKS.md, not built).

### Snowflake: Draft only (new in PLAT1)

- **Has:** `INFORMATION_SCHEMA.COLUMNS`, the declared (not enforced) PRIMARY KEY and FOREIGN KEY constraints as K0/R0
  through `SHOW PRIMARY KEYS` and `SHOW IMPORTED KEYS`; the SQL API v2 with key-pair JWT or OAuth; every read and
  counting tool; views, the dbt sources file and a semantic view YAML.
- **Missing for parity:** one run against a real account; personal-data flags from Snowflake object tags (the adapter
  reads names only); `SHOW IMPORTED KEYS`, which has no reference page, and how the semantic view YAML reads a
  lower-case quoted column (SNOWFLAKE.md, Uncertainties); `answer_query_draft` in Snowflake SQL (Planned); a pipeline draft (Dynamic Tables or tasks) carrying
  the silver rules; lineage (`ACCESS_HISTORY`); a hosted sign-in.

### SQL Server over ODBC: Experimental

- **Has:** the whole local tool set over T-SQL.
- **Missing for parity:** a run from a desktop MCP client against a live SQL Server; the Fabric-only drafts do not
  apply.

### BigQuery and PostgreSQL: nothing built

- **Would need:** a `Dialect` (backticks and `project.dataset.table` for BigQuery; double quotes and
  `database.schema.table` for PostgreSQL), a reader of `INFORMATION_SCHEMA` with the declared keys (BigQuery's
  `TABLE_CONSTRAINTS` and `KEY_COLUMN_USAGE` hold unenforced keys; PostgreSQL's are enforced), a connection (the
  BigQuery `jobs.query` REST API; a PostgreSQL driver), tests with the platform mocked at that seam and the shop seed
  in its metadata format, and a doc page with a line per tool. The checklist is in ARCHITECTURE.md, "Adding a platform".
