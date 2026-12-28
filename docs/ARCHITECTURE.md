# Architecture: the engine and the platform adapters

Krusgraph is one engine behind several front ends, and since round n13 the platform-specific code sits behind one
boundary. The engine never talks to a platform; an adapter does, and hands the engine a schema and a connection.

```
front ends      server.py (hosted, Fabric only)   mcp_server.py (local stdio)   cli.py   demo_app.py (20-minute demo)
                        │                                   │                       │            │
adapters        platforms/fabric.py               platforms/local.py  (ODBC string, SQLite, files, columns list)
                                                  platforms/databricks.py  (Unity Catalog, SQL warehouse; Draft only)
                                                  platforms/snowflake.py  (INFORMATION_SCHEMA, SQL API v2; Draft only)
                        │   read a schema · run SQL in a dialect · build objects from a plan
engine          schema · infer · evidence · paths · graphs · drift · dictionary · dbt · privacy · answers ·
                silver · gold · compact · dialects · review · planning · changes
```

## The engine

Platform-neutral and without I/O: inference (K0–K5, R0–R4), validation as counting queries (`evidence.py`),
`join_path` (`paths.py`), `analyze_schema` and `suggest_relationships` (`graphs.py`), `plan_drift` (`drift.py`), the
data dictionary, the dbt tests, the personal-data rules, the question-to-SQL drafts, the silver and gold logic, the
review file (`review.py`: decisions and checks kept apart, read back against a changed schema, on the plan snapshot
`drift.py` keeps), the weekly sales view with its tested forecast (`planning.py`, the first customer demonstration; see
[DEMO-SALES-PLANNING.md](DEMO-SALES-PLANNING.md)), the change contract (`changes.py`: a change to a data product as a small JSON request, its canonical form and id, and its check against the plan; [CHANGES.md](CHANGES.md); no tool uses it yet), and the SQL dialects the engine writes its own queries in (`dialects.py`: T-SQL by default; SQLite reads the T-SQL through
`sqlite_sql`). `tests/test_architecture.py` checks on the source that no engine module imports a network, driver or
subprocess library, an adapter, a server or a front end. Four engine modules borrow from Fabric's pure format modules
(GraphQL field names, the TMDL type families, the notebook file format); the test lists those five imports, so a new one
is a decision.

## What an adapter implements

An adapter is a subclass of `Platform` in `fabric_backend/platforms/base.py`:

| | What | Where Fabric does it |
| --- | --- | --- |
| `name`, `title` | a short id and the platform's name | `fabric`, `Microsoft Fabric` |
| `dialect` | the `Dialect` its SQL is written in: quoting, the 64-bit count, `TOP`/`LIMIT`, three-part names | T-SQL |
| `connect(...)` | opens a connection: the engine's `execute(sql) -> list[dict]`, with `.dialect`, `.close()` and, when the platform lets the tools write, `.statement(sql)` for DDL; `platforms.connection()` builds one | ODBC Driver 18 with an Entra token, login and statement timeouts |
| `read_schema(execute, schema)` | a `Schema`: tables, columns with types, declared primary and foreign keys (they become K0 and R0) | `INFORMATION_SCHEMA` (the default in `base.py`) |
| `builders` | each kind of object it builds from a plan: the draft tool, the create tool, the module, the permission | `platforms/fabric.py` `BUILDERS`: API for GraphQL, semantic model, ontology, views, data agent, notebooks, drift monitor, Git export |
| `unsupported(tool)` | why a tool cannot run here, answered in the tools' error format (`kind: unsupported`) | none |

A builder's draft is pure: it turns a plan into files or SQL and calls nothing. A create tool is dry run by default,
creates or updates under a name and never deletes. Every new tool gets a title, correct annotations, the
`error`/`kind`/`hint` error format and tests.

## The second adapter: Databricks (round n13, Draft only)

`platforms/databricks.py` implements the same interface: `DATABRICKS` in `dialects.py`, `connect()` over the SQL
Statement Execution API, `read_schema()` from Unity Catalog's `information_schema` (declared constraints as K0/R0, column
tags for the personal-data rules), `unsupported()` for the Fabric-only tools, and its builders in
`databricks_drafts.py`. The engine did not change for it beyond what the dialect needed (`views.py` takes a dialect for
the CREATE VIEW). [DATABRICKS.md](DATABRICKS.md) has the tools and their status.

## The third adapter: Snowflake (round PLAT1, Draft only)

`platforms/snowflake.py`: `SNOWFLAKE` in `dialects.py` (double quotes, `COMMENT = '...'` on a view), `connect()` over the
SQL API v2 with key-pair JWT or OAuth, `read_schema()` from `INFORMATION_SCHEMA.COLUMNS` with the declared, not enforced,
keys from `SHOW PRIMARY KEYS` / `SHOW IMPORTED KEYS`, `unsupported()` for the Fabric-only tools, and the semantic view
draft in `snowflake_drafts.py`. The engine did not change for it; the dialect gained one field (`comment_equals`).
[SNOWFLAKE.md](SNOWFLAKE.md) has the tools and their status, [PLATFORMS.md](PLATFORMS.md) every platform side by side.

## Adding a platform

1. `fabric_backend/platforms/<name>.py` with a `Platform` subclass and, if its SQL differs, a `Dialect` in
   `dialects.py` (cite the platform's documentation for each piece of syntax).
2. Tests with the platform mocked at its outermost seam (its REST client or driver), and a fixture of the shop seed in
   the platform's own metadata format that gives the same plan as Fabric.
3. Front ends choose the adapter; the hosted server stays Fabric-only until the platform has its own sign-in.
4. A line per tool with its status in the site's words (Tested end to end, Experimental, Draft only, Available when
   enabled by the operator, Planned) in the platform's doc page.

## Proof that the move changed nothing

`tests/golden/` holds every answer of the engine (shop schema and the eleven benchmark fixtures), of every hosted and
local tool (Fabric REST and the SQL endpoint doubled at `requests` and `pyodbc`), the tool listings, the hosted
server's instructions, the demo and the CLI, committed before the code moved (`tests/test_golden.py`). The move did
not touch those files. A deliberate change of an answer regenerates them (`KRUSGRAPH_UPDATE_GOLDEN=1`) in the same
commit, where the diff shows it.

## The APIs Krusgraph calls in Fabric

Round APIDOC1, 28 December 2026, read from the code. The hosted Krusgraph has no access of its own to Fabric: each call
below is made with a token of the person who signed in, so Fabric applies that person's own rights. The permissions, with who
has them today, are in [SCOPES.md](SCOPES.md); this section says which API is called, when, and what switches it on.

![Diagram, top to bottom: you, in an AI client, the item in Fabric or the Krusgraph app, sign in and reach the Krusgraph server, which plans, checks and shows a dry run. The server gets one token per API from Microsoft Entra ID and calls, as you, the Fabric REST API, the SQL analytics endpoint, the Power BI REST API and OneLake.](img/fabric-apis.svg)

| API | Address in the code | The token is for | What Krusgraph uses it for |
| --- | --- | --- | --- |
| [Fabric REST API](#fabric-rest-api) | `https://api.fabric.microsoft.com` | `https://api.fabric.microsoft.com/.default` | lists workspaces and items, reads definitions, creates and updates items |
| [SQL analytics endpoint](#sql-analytics-endpoint) | the item's own SQL address, read from the Fabric REST API | `https://database.windows.net/.default` | table and column names, counting queries, sample rows, views |
| [Power BI REST API](#power-bi-rest-api) | `https://api.powerbi.com/v1.0/myorg` | `https://analysis.windows.net/powerbi/api/.default` | a semantic model's refreshes, DAX figures |
| [OneLake](#onelake) | `https://onelake.dfs.fabric.microsoft.com` | `https://storage.azure.com/.default` | files under `Files/krusgraph` in a lakehouse |

### From one sign-in to one token per API

1. The person signs in with Microsoft Entra ID. The token the client sends is for Krusgraph's own Entra app, not for
   Fabric. The server checks it before anything runs ([SECURITY.md](SECURITY.md)).
2. The first time a call needs an API, the server exchanges that token at `https://login.microsoftonline.com` for one
   addressed to that API: the
   [on-behalf-of flow](https://learn.microsoft.com/entra/identity-platform/v2-oauth2-on-behalf-of-flow). The new token
   still names the person, and carries only the delegated permissions consented for the app.
3. Each token is kept in the server's memory, per person and API, until shortly before it expires. An API
   that no call has needed gets no token.

The hosted MCP server and the app at `/app` share one Entra app; the item in Fabric signs in through the workload's own,
with other permissions ([WORKLOAD-DEV.md](WORKLOAD-DEV.md) section 7). A server you run yourself without the Entra
sign-in can take the tokens another way ([SELF-HOSTING.md](SELF-HOSTING.md)). The code is `fabric_backend/entra.py`,
`fabric_backend/server.py` (`Auth`) and `fabric_backend/workload_api.py`.

### How a create runs

```mermaid
sequenceDiagram
    participant P as You
    participant K as Krusgraph
    participant F as Fabric REST API
    P->>K: Create it
    K-->>P: Dry run: names, definitions, calls
    P->>K: Yes (dry_run=false)
    K->>F: Is there an item of this name?
    K->>F: POST a new item, or updateDefinition
    alt done at once
        F-->>K: 201 or 200
    else long-running
        F-->>K: 202 with an operation id
        K->>F: GET /v1/operations/{id}, until it ends
    end
    K-->>P: The item, or what Fabric answered
    P->>K: verify_build
    K->>F: Read it back
    K-->>P: Compared with the plan
```

1. **Dry run.** A creating tool answers with what it would send. Nothing is written.
2. **Yes.** The same tool is called again with `dry_run=false`, or the person confirms in the editor or in `/app`.
3. **Create or update.** `fabric_backend/deploy.py` looks for an item of that type and name. If there is none it sends
   `POST /v1/workspaces/{ws}/graphQLApis` (or the item type's own route); if there is one, `POST …/{id}/updateDefinition`
   on it. `create_report` only creates: a report of the same name is left alone.
4. **201 or 202.** A 201 or 200 is the answer. A 202 is a
   [long-running operation](https://learn.microsoft.com/rest/api/fabric/articles/long-running-operation): Krusgraph polls
   `GET /v1/operations/{id}` and then reads `GET /v1/operations/{id}/result`. It waits about three minutes at most, less in
   a hosted tool call. When the wait ends first, the answer says so; the operation goes on in Fabric.
5. **Read back.** `verify_build` is a call of its own, offered as the next step: it reads the item's definition and
   compares it with the plan.

**When Fabric does not answer as hoped** (`send` in `fabric_backend/deploy.py`):

- Only HTTP 429 and 503 are sent again: a write at most three times in all, a read at most four. The pause is Fabric's
  `Retry-After` ([throttling](https://learn.microsoft.com/rest/api/fabric/articles/throttling)), or 5, 10 and 20 seconds
  without one. If the pause does not fit in the time left, the 429 or 503 is the answer.
- A write that got no answer (a timeout, a dropped connection) is never sent again, nor is one Fabric answered with any
  other status. It may have arrived, so the answer asks you to look for the item in Fabric before you try again.
- A 202 without an operation id counts as unknown, and is not sent again.
- The data agent's staging calls, the report's create and the drift monitor's schedule do not go through `send`: each
  is sent once, and an error is reported as it is.

### Fabric REST API

`{ws}` is the workspace's id and `{id}` the item's. "Yes" under *When it runs* means after a dry run and your yes.
[SCOPES.md](SCOPES.md) has the permission per tool, and says which of the two Entra apps has it.

| Call | When it runs | Permission (delegated) | Reads or writes | On by default? |
| --- | --- | --- | --- | --- |
| `GET /v1/workspaces` | `list_workspaces`, and finding a workspace by name | `Workspace.Read.All` | reads | on |
| `GET /v1/workspaces/{ws}/items` | `list_sources`, and finding an item by name | `Item.Read.All` | reads | on |
| `GET /v1/workspaces/{ws}/lakehouses/{id}` (and the warehouse's, SQL database's and mirrored database's own route) | finding the item's SQL address | `Item.Read.All` | reads | on |
| `POST /v1/workspaces/{ws}/items/{id}/getDefinition` (or the item type's own route) | reading back, comparing, `lineage` | the item type's `ReadWrite.All`, or `Item.ReadWrite.All` | reads | on |
| `POST /v1/workspaces/{ws}/graphQLApis` | `create_backend`; yes | `GraphQLApi.ReadWrite.All` | writes | on |
| `POST /v1/workspaces/{ws}/semanticModels`, `POST /v1/workspaces/{ws}/reports`, `POST /v1/workspaces/{ws}/ontologies` | `create_semantic_model`, `create_report`, `create_ontology`; yes | `Item.ReadWrite.All` | writes | on |
| `POST /v1/workspaces/{ws}/notebooks`, `POST /v1/workspaces/{ws}/dataPipelines` | `create_silver_notebook`, `create_gold_views`, `create_pipeline`, `create_drift_monitor`; yes | `Notebook.ReadWrite.All`, `DataPipeline.ReadWrite.All` | writes | on |
| `POST /v1/workspaces/{ws}/dataAgents`, then its `staging` routes and `POST /v1/workspaces/{ws}/dataAgents/{id}/staging/publish` | `create_data_agent`; yes | `Item.ReadWrite.All` | writes | on; experimental |
| `POST /v1/workspaces/{ws}/graphqlapis/{id}/graphql` | `query_graphql`, `app_readiness`; mutations are refused | `GraphQLApi.Execute.All` | reads | on |
| `POST /v1/workspaces/{ws}/sqlEndpoints/{id}/refreshMetadata` | `sync_sql_endpoint=true`, and building a data agent | `Item.ReadWrite.All` | asks Fabric to refresh the endpoint's table list | on, when asked for |
| `POST /v1/workspaces/{ws}/lakehouses` | the item in Fabric and `/app`: a lakehouse for the outputs or for the shortcuts, when chosen; yes | `Lakehouse.ReadWrite.All` or `Item.ReadWrite.All` | writes | on |
| `POST /v1/workspaces/{ws}/items/{id}/shortcuts` | the item in Fabric and `/app`: several lakehouses as schemas; yes | `OneLake.ReadWrite.All` | writes; an existing shortcut is never replaced | on |
| `GET /v1/workspaces/{ws}/folders`, `POST /v1/workspaces/{ws}/folders` (preview) | the item in Fabric: the folder its outputs go in; yes | `Workspace.ReadWrite.All` | reads, writes | on |
| `POST /v1/workspaces/{ws}/appBackends` (preview) | the item in Fabric: an empty App item; yes | `Item.ReadWrite.All` | writes | on |
| `PATCH /v1/workspaces/{ws}/items/{id}` | the item in Fabric: the plan marker in the description of what it created; Keep it fresh: its schedule's id in the pipeline's description | `Item.ReadWrite.All` | writes the description | on |
| `GET /v1/capacities`, `GET /v1/admin/tenantsettings` | checks before publishing a data agent or an App | `Capacity.Read.All`, `Tenant.Read.All`; both optional | reads | on; without the permission the line says it could not be read |
| `GET /v1/tags`, `PATCH /v1/workspaces/{ws}/items/{id}`, `POST /v1/workspaces/{ws}/items/{id}/applyTags` | `publish_catalog`: description and existing tags; yes | `Tag.Read.All`, `Item.ReadWrite.All` | reads, writes | writes nowhere until `KRUSGRAPH_CATALOG_WRITE_WORKSPACES` names the workspace |
| `POST /v1/workspaces/{ws}/dataPipelines/{id}/jobs/execute/instances` | `create_pipeline` with `run_once`; yes | `DataPipeline.Execute.All` | runs the pipeline once | hosted app: off, `KRUSGRAPH_PIPELINE_EXECUTE` |
| `POST /v1/workspaces/{ws}/dataPipelines/{id}/jobs/execute/schedules` (and `PATCH` on Krusgraph's own) | `create_pipeline` with `schedule`, `create_drift_monitor` with `schedule=true`, Keep it fresh; yes | `DataPipeline.Execute.All` and `DataPipeline.ReadWrite.All` | writes a schedule | hosted app: off, `KRUSGRAPH_PIPELINE_EXECUTE` |
| `POST /v1/workspaces/{ws}/items/{id}/jobs/{jobType}/instances` | the item in Fabric: Run now, one click | `Notebook.Execute.All` or `DataPipeline.Execute.All`, or `Item.Execute.All` | runs one item Krusgraph made | on, with the permission |
| `GET /v1/workspaces/{ws}/items/{id}/jobs/instances` | the latest runs of a notebook or a pipeline | `Item.Read.All` | reads | on |
| `GET /v1/workspaces/{ws}/lakehouses/{id}/tables` (preview), `GET /v1/workspaces/{ws}/items/{id}/shortcuts` | comparing Fabric's table list with the endpoint's | `Lakehouse.Read.All`, `OneLake.Read.All` | reads | off, `KRUSGRAPH_TABLE_COMPARE` |
| `GET /v1/workspaces/{ws}/kqlDatabases`, `GET /v1/workspaces/{ws}/items/{id}/jobs/{jobType}/schedules` | `cost_sweep` | `Workspace.Read.All`, `Item.Read.All` | reads | off, `KRUSGRAPH_SWEEP` |
| `PATCH /v1/workspaces/{ws}/items/{id}/jobs/{jobType}/schedules/{scheduleId}` (a pipeline's under `dataPipelines`) | `sweep_apply`: one schedule off, or back on; yes | `Item.Execute.All` and `Item.ReadWrite.All` | writes only `enabled` | off, `KRUSGRAPH_SWEEP_APPLY` |
| `POST /v1/workspaces/{ws}/items/{id}/move` | the data product page: Archive and Restore; yes | `Item.ReadWrite.All` and `Workspace.ReadWrite.All` | moves items Krusgraph made | off, `KRUSGRAPH_ARCHIVE` |
| `POST /v1/mcp/workspaces/{ws}/dataagents/{id}/agent` | `/app`: one question to a data agent | not confirmed against Fabric | reads | off, `KRUSGRAPH_AGENT_PANE`; experimental |
| `GET /v1/workspaces/{ws}/roleAssignments` | the data product page: the names to pick an owner from | `Workspace.Read.All` | reads | on |
| `DELETE /v1/workspaces/{ws}/dataPipelines/{id}/jobs/execute/schedules/{scheduleId}` | the data product page and Keep it fresh: a schedule Krusgraph made; yes | `DataPipeline.ReadWrite.All` or `Item.ReadWrite.All` | removes the schedule | on |
| `DELETE /v1/workspaces/{ws}/items/{id}` | the data product page: Delete from Fabric; yes, and the data product's name typed | the item type's `ReadWrite.All`, or `Item.ReadWrite.All` | deletes items Krusgraph made | on |

**Deleting.** No MCP tool deletes an item. The last two rows are the only deletes in this table, and what they can and
cannot reach is in [SCOPES.md](SCOPES.md#what-can-be-deleted-and-from-where). A lakehouse or a warehouse is never deleted.

### SQL analytics endpoint

ODBC Driver 18 with an Entra token. The permission is Azure SQL Database `user_impersonation`; the
person also needs the SQL right for what is read or created.

| Call | When it runs | Reads or writes | On by default? |
| --- | --- | --- | --- |
| `INFORMATION_SCHEMA` views | every plan: tables, columns, types, declared keys | reads names, no rows | on |
| Counting queries | `validate_plan`, `suggest_relationships` and the plan's own checks: rows, empty keys, duplicates, links with no match; with `preview=true`, also what a measure would return | reads counts and totals | on |
| `SELECT TOP` | `sample_rows`: at most 20 rows; Run now in the item in Fabric: the output table's first 10. Columns that look personal by name masked | reads rows; they go to your client and are not kept | on |
| `CREATE SCHEMA`, `CREATE OR ALTER VIEW` | `create_views`; after a dry run and your yes | writes views; never `DROP`, never a table | on |

### Power BI REST API

| Call | When it runs | Permission (delegated) | Reads or writes | On by default? |
| --- | --- | --- | --- | --- |
| `GET /groups/{ws}/datasets/{id}/refreshes` | `verify_build`, Keep it fresh and `cost_sweep`: how the latest refreshes ended | `Dataset.Read.All` | reads | on |
| `POST /groups/{ws}/datasets/{id}/executeQueries` | `verify_build`: one DAX `EVALUATE` per figure; Keep it fresh: one check of a Direct Lake model | `Dataset.Read.All` | reads | on |
| `POST /groups/{ws}/datasets/{id}/refreshes` | `create_semantic_model` with `refresh=true`, the item in Fabric once after a new model, Keep it fresh | `Dataset.ReadWrite.All`; the hosted app does not ask for it | starts one refresh | on, with the permission; otherwise the answer says to refresh in Fabric |
| `GET /groups/{ws}/datasets/{id}/refreshSchedule` | `cost_sweep` | `Dataset.Read.All` | reads | off, `KRUSGRAPH_SWEEP` |
| `PATCH /groups/{ws}/datasets/{id}/refreshSchedule` | `sweep_apply`; after a dry run and your yes | `Dataset.ReadWrite.All` | writes only `enabled` | off, `KRUSGRAPH_SWEEP_APPLY` |

### OneLake

The [ADLS Gen2 calls OneLake takes](https://learn.microsoft.com/fabric/onelake/onelake-access-api), on
`https://onelake.dfs.fabric.microsoft.com`. The permission is Azure Storage `user_impersonation`: the item in Fabric's
app asks for it, the hosted app does not. Without it the reads are left out and the answer says so.

| Call | When it runs | Reads or writes | On by default? |
| --- | --- | --- | --- |
| List and read `Files/krusgraph/csn` | a plan of a lakehouse: SAP CSN files put there ([SAP-CSN.md](SAP-CSN.md)) | reads | on; `KRUSGRAPH_LAKEHOUSE_CSN=0` turns the folder off |
| List and read `Files/krusgraph/unused` | dry runs: lists of unused measures and columns ([MODEL-HYGIENE.md](MODEL-HYGIENE.md)) | reads | on; `KRUSGRAPH_LAKEHOUSE_UNUSED=0` turns it off |
| Create a file under `Files/krusgraph/lifecycle` | the item's Lifecycle tab, after you confirm ([LIFECYCLE-DESIGN.md](LIFECYCLE-DESIGN.md)) | writes a new file; never overwrites or deletes one | on |
| Save a file to the lakehouse's `Files` | the editor's Save to lakehouse Files, sent by the browser, not by the server | writes; replaces a file only when you choose Replace | off, `KRUSGRAPH_ONELAKE_SAVE` |

### What has not been run against Fabric

The tables say what the code sends, not what has been tried. What was run, when and how it went is in
[LIVE-TEST.md](LIVE-TEST.md). By their own notes in the code, these have been tested with stand-ins for Fabric only, not
in a live workspace: Delete from Fabric and removing a schedule (`product_life.py`, `keep_fresh.py`), running and
scheduling a pipeline (`pipeline_jobs.py`), `sweep_apply` (`sweep_apply.py`), Archive and Restore (`archive.py`) and the OneLake calls (`csn_onelake.py`,
`lifecycle.py`). "On by default" is about the code as it is published; what a server has switched on is its operator's
choice ([OPERATIONS.md](OPERATIONS.md)).
