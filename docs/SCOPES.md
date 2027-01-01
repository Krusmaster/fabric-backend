# Delegated permissions per tool

What each tool needs from the signed-in user's token, against what the Entra app asks for today. Nothing here changes
the app: the `az` commands are for the maintainer to run (or not). Scopes are those the Fabric REST specification names
per operation (microsoft/fabric-rest-api-specs, `## Required Delegated Scopes` in each swagger.json, read 25 October 2026).

How to report a vulnerability, which versions are supported and what the service stores: `SECURITY.md` at the
repository root.

## What the app has today (README, deploy check `REQUIRED_SCOPES`)

Generated from `fabric_backend/access.py`, the same table as on /start, /it and /privacy; `tests/test_n146_one_source.py` keeps it equal to `deploy/azure_containerapp.py` `REQUIRED_SCOPES` and to this file.

<!-- access:table -->
Delegated permissions of the hosted app, read from the code on 24 November 2026.

| Permission | Granted | What the tools use it for | Runs or schedules anything? |
| --- | --- | --- | --- |
| `User.Read` (Microsoft Graph) | before 28 October 2026 | sign-in only; nothing else is read from Microsoft Graph | no |
| `Workspace.Read.All` (Fabric) | before 28 October 2026 | `list_workspaces`, and finding a workspace by name for the tools that take a workspace | no |
| `Item.Read.All` (Fabric) | before 28 October 2026 | `list_sources` and item lookups; `lineage` with `runs` reads a pipeline's or notebook's latest runs | no |
| `GraphQLApi.ReadWrite.All` (Fabric) | before 28 October 2026 | `create_backend` creates or updates the one API for GraphQL item named in the call (never deletes); reading an existing API's definition (`describe_backend`, `plan_drift`, `app_starter`, `app_readiness`, `lineage`, `answer_query_draft` with `api`), for which Fabric has no read-only permission | no |
| `GraphQLApi.Execute.All` (Fabric) | before 28 October 2026 | `query_graphql` runs the read-only queries you ask for (mutations are refused); `app_readiness` sends one introspection query | yes: the GraphQL queries you ask for, during the call; nothing is scheduled |
| `Notebook.ReadWrite.All` (Fabric) | since 28 October 2026 | `create_silver_notebook`, `create_gold_views`, `create_drift_monitor` and `create_pipeline` create or update notebook definitions, only with `dry_run=false` | no: a notebook runs only when someone runs it in Fabric |
| `DataPipeline.ReadWrite.All` (Fabric) | since 28 October 2026 | `create_drift_monitor` and `create_pipeline` create or update a pipeline definition, only with `dry_run=false`; `lineage` with `runs` reads a pipeline's activities | no: a pipeline runs only when someone runs or schedules it in Fabric, or, with the opt-in `DataPipeline.Execute.All`, when you confirm Run once or Schedule; `create_drift_monitor` has `schedule=false` by default |
| `Item.ReadWrite.All` (Fabric) | since 28 October 2026 | `create_semantic_model`, `create_ontology` and `create_data_agent` create or update one item, `create_report` creates one report, only with `dry_run=false`; `compare_semantic_model` and `lineage` read semantic model definitions | no: no model is refreshed and no item is run |
| `user_impersonation` (Azure SQL Database) | before 28 October 2026 | reading table and column names from the SQL analytics endpoint; the counting queries of planning (rule R5) and of the checks (`validate_plan`, `suggest_relationships`, `data_dictionary` with `validate=true`); `sample_rows`; `create_views` creates a schema and views, only with `dry_run=false` | yes: SQL queries during the call (counts, up to 20 sample rows, and with `create_views` CREATE SCHEMA and CREATE OR ALTER VIEW); nothing is scheduled |
| `Dataset.Read.All` (Power BI Service) | since 24 November 2026 | `verify_build` reads a semantic model's refresh history and runs its DAX figure queries (one `EVALUATE ROW(...)` per report card), read-only; without it those lines say not checked | no: it only reads; no model is refreshed |

`Dataset.Read.All` was added on 24 November 2026. An organisation whose administrator gave admin consent before that date has to grant admin consent again so that the new permission is included; until then `verify_build` says not checked for the refresh history and the DAX figures, and everything else works as before.

Opt-in: `DataPipeline.Execute.All` (Fabric), opt-in since 11 November 2026; off for this server until the operator turns on `pipeline_execute`. Used by `create_pipeline` with `run_once` or `schedule`: starts one run of the pipeline it made and reads the run's status, or adds (or updates its own) schedule, only after a dry run that shows it and your confirmation. Runs or schedules: yes: one run when you confirm Run once; a schedule when you confirm Schedule; nothing otherwise. Why: Fabric's Job Scheduler runs and schedules a pipeline only with `DataPipeline.Execute.All` or `Item.Execute.All`; Krusgraph asks for the narrower one, which runs pipelines and no other item type.
Opt-in: `Lakehouse.Read.All` (Fabric), opt-in since 22 December 2026; off for this server until the operator turns on `table_compare`. Used by `list_tables`, `plan_backend` and `start` (Check): read Fabric's own list of a lakehouse's tables (Tables - List Tables, preview) and name the Delta tables its SQL analytics endpoint does not show yet. Runs or schedules: no: it only reads. Why: Tables - List Tables accepts `Lakehouse.Read.All` or `Lakehouse.ReadWrite.All`; Krusgraph asks for the read-only one. Without it the comparison lists the lakehouse's Tables/ folder in OneLake instead, where a OneLake sign-in exists, and otherwise says it could not compare.
Opt-in: `OneLake.Read.All` (Fabric), opt-in since 22 December 2026; off for this server until the operator turns on `table_compare`. Used by the same table comparison: lists the shortcuts under a lakehouse's Tables/ (OneLake Shortcuts - List Shortcuts) and names a shortcut whose target cannot be read as a Delta table. Runs or schedules: no: it only reads. Why: List Shortcuts accepts `OneLake.Read.All` or `OneLake.ReadWrite.All`; Krusgraph asks for the read-only one. Without it no shortcut is named as one, and the comparison goes on with the table list or the folder listing.

Not requested: `Item.Execute.All` (running any item type; for pipelines Krusgraph asks for the narrower `DataPipeline.Execute.All`, opt-in); `Workspace.ReadWrite.All` (changing workspaces; the hosted app does not ask for it, only the workload's own app does, to create folders and, when Archive is switched on, to move Krusgraph's own items into `_Archive` and back (below)); `SensitivityLabel.Read` (reading a sensitivity label's name from Microsoft Graph (the label's id comes with the item)). The app has no application permissions: every call runs as the signed-in person.

The Krusgraph for Fabric workload (the item inside Fabric) signs in through its own Entra app. Since 18 December 2026 that app also asks for `Workspace.ReadWrite.All` (Power BI Service, delegated): it creates workspace folders, the one the Krusgraph item's outputs go in and, when the operator switches Archive on, the folder `_Archive`; when Archive is switched on, it also moves Krusgraph's own items into `_Archive` and back. Nothing is deleted, and Krusgraph never renames, changes settings of or deletes a workspace. Microsoft's permission is broader than that: it allows changing workspaces, as far as the signed-in person's own workspace role allows; Krusgraph uses it only to create folders and, with Archive on, to move its own items. An organisation that gave admin consent to the workload app before that date grants it again; until then Create puts the items at the top of the workspace and says so. Since 21 December 2026 that app also asks for `user_impersonation` (Azure Storage, delegated): the Lifecycle tab reads and writes its record in a lakehouse's Files as the person, creating files only, never overwriting or deleting one, and Save to lakehouse Files writes the files you save; the person's own workspace role decides what can be written. Without it the tab keeps the record in Krusgraph's server memory for two hours at most and says so, and Download stays. The hosted app in the table above does not ask for it.

Also asked for at sign-in: `offline_access` (OpenID Connect, not an API permission of the app; Entra's consent screen shows it as keeping access), so that a sign-in can be renewed without a new login. Claude keeps its own refresh token; what is kept for other MCP clients, where they are switched on, is in the token table.
<!-- /access:table -->

## What each tool needs

| Tool | Fabric REST operation(s) | Delegated permission | Have it? |
| --- | --- | --- | --- |
| `create_backend` | `graphQLApis` create / `updateDefinition` | `GraphQLApi.ReadWrite.All` | yes; `shop_api` updated in place on 27 October 2026 and again from Lovable on 30 October 2026 |
| `create_semantic_model` | `semanticModels` create (`Items_CreateSemanticModel`), `updateDefinition` | `SemanticModel.ReadWrite.All` **or** `Item.ReadWrite.All` | yes (`Item.ReadWrite.All`, since 28 October 2026); created live on 29 October 2026 (`shop_model_live`), refreshed and reviewed in the Fabric portal by the founder the same day; `shop_model` updated in place from Lovable on 30 October 2026 |
| `create_report` (dry run by default) | `reports` create (`Items_CreateReport`, `creationPayload.semanticModelReference`; no definition) | `Report.ReadWrite.All` **or** `Item.ReadWrite.All` | yes (`Item.ReadWrite.All`, since 28 October 2026; `Report.ReadWrite.All` is not added); created live on 30 October 2026 (`shop_report_live`, then `shop_report` from Lovable), opened and reviewed in the Fabric portal by the founder the same day |
| `create_views` | none — T-SQL on the SQL analytics endpoint / warehouse | Azure SQL `user_impersonation` (have), plus the SQL right to create objects: Contributor on the workspace, or `CREATE VIEW` / `ALTER SCHEMA` granted on the endpoint | yes (scope); rights are per workspace |
| `create_data_agent` | `dataAgents` create, `staging/settings`, `staging/datasources`, `…/elements`, `…/fewshots`, `staging/publish` | `Item.ReadWrite.All` (create/update); the staging routes also accept `DataAgent.ReadWrite.All`, but creating the item needs `Item.ReadWrite.All` | yes (since 28 October 2026) |
| `create_ontology` (dry run by default) | `ontologies` create / `updateDefinition` | `Item.ReadWrite.All` | yes (since 28 October 2026); also the tenant setting "Users can create Ontology (preview) items"; created live on 28 October 2026 (`shop_ontology`) once it was on, after HTTP 403 `FeatureNotAvailable` while it was off |
| `create_silver_notebook` (dry run by default) | `notebooks` create (`Items_CreateNotebook`) / `updateDefinition` | `Notebook.ReadWrite.All` **or** `Item.ReadWrite.All` | yes (since 28 October 2026) |
| `create_pipeline` (dry run by default) | `notebooks` create / `updateDefinition` for its three notebooks; `dataPipelines` create (`Items_CreateDataPipeline`) / `updateDefinition` | `Notebook.ReadWrite.All` and `DataPipeline.ReadWrite.All` (or `Item.ReadWrite.All`); with `run_once` or `schedule` (n220, after a dry run and the person's confirmation, `confirm_jobs`) also `dataPipelines/{id}/jobs/execute/instances` (`BackgroundJobs_RunOnDemandExecute`) and `.../jobs/execute/schedules` (`BackgroundJobs_ScheduleExecute`), which need `DataPipeline.Execute.All` **or** `Item.Execute.All` | yes (since 28 October 2026); created `pipeline_shop`, which was then run in Fabric on 7 November 2026 (run 9de8bc49, all three steps succeeded) |
| `create_drift_monitor` (dry run by default) | `notebooks` create / `updateDefinition`; `dataPipelines` create (`Items_CreateDataPipeline`) / `updateDefinition`; `dataPipelines/{id}/jobs/execute/schedules` (`BackgroundJobs_ScheduleExecute`) | `Notebook.ReadWrite.All` and `DataPipeline.ReadWrite.All` (or `Item.ReadWrite.All` for both); the schedule also `DataPipeline.Execute.All` **or** `Item.Execute.All` | yes for the notebook and the pipeline (since 28 October 2026); **no** for the schedule: `DataPipeline.Execute.All` is not added, so `schedule=false` is the default. With `health_model=true` (round HL1): `semanticModels` and `reports` create / `updateDefinition` instead, `SemanticModel.ReadWrite.All` and `Report.ReadWrite.All` (or `Item.ReadWrite.All`); without them the create answers `kind: consent` naming the step's scope |
| `answer_query_draft`, `query_graphql` with `question` | the plan (SQL endpoint) and, with an API, `items/{id}/getDefinition`; then the GraphQL endpoint | what the app has (`GraphQLApi.ReadWrite.All` for the definition, `GraphQLApi.Execute.All`, Azure SQL `user_impersonation`) | yes |
| `app_starter` | `items/{id}/getDefinition` on the GraphQL API | `GraphQLApi.ReadWrite.All` (getDefinition has no read-only scope) | yes |
| `lineage` | `semanticModels/{id}/getDefinition` for the semantic models it reads | `SemanticModel.ReadWrite.All` **or** `Item.ReadWrite.All`; without it those models are listed under "could not be read" | yes (`Item.ReadWrite.All`, since 28 October 2026) |
| `compare_semantic_model` | `semanticModels/{id}/getDefinition` (`Items_GetSemanticModelDefinition`, format TMDL); with `tmdl` given, none | `SemanticModel.ReadWrite.All` **or** `Item.ReadWrite.All`, and read and write permission on the model; answers `kind: consent` with that scope without it | yes (`Item.ReadWrite.All`, since 28 October 2026) |
| `list_tables`, `plan_backend`, `start` (Check): the table comparison of round TBL1 (`fabric_backend/table_gap.py`; a lakehouse only) | *Tables - List Tables* (`GET /v1/workspaces/{ws}/lakehouses/{id}/tables`, preview; not for a lakehouse with schemas) | `Lakehouse.Read.All` **or** `Lakehouse.ReadWrite.All` | **opt-in, off by default** (PERM1, `table_compare`; below). Without it Fabric refuses the list and the comparison lists the lakehouse's `Tables/` folder in OneLake instead (*Path - List*, where a OneLake sign-in exists); with neither, the answer says it could not compare |
| the same comparison: shortcuts under `Tables/` | *OneLake Shortcuts - List Shortcuts* (`GET /v1/workspaces/{ws}/items/{id}/shortcuts?parentPath=Tables`) | `OneLake.Read.All` **or** `OneLake.ReadWrite.All` | **opt-in, off by default** (PERM1, `table_compare`; below). Without it no shortcut is named as one; the comparison goes on with the table list or the folder listing |
| `list_tables`, `start` with `sync_sql_endpoint=true` (round TBL1; only when asked) | *Items - Refresh Sql Endpoint Metadata* (`POST .../sqlEndpoints/{id}/refreshMetadata`) | `Item.ReadWrite.All`, and Contributor on the workspace | yes (since 28 October 2026) |
| `gold_views_draft` | metadata reads only | what the app has | yes |
| `create_gold_views` (dry run by default) | `notebooks` create / `updateDefinition` | `Notebook.ReadWrite.All` **or** `Item.ReadWrite.All` | yes (since 28 October 2026) |
| `export_item_definitions` | metadata reads only (and the SQL endpoint id, as `create_backend`) | what the app has | yes |
| `sample_rows`, `validate_plan` (the sensitivity label) | the label comes with the item `_resolve_source` already reads (`Item.sensitivityLabel`, id only) | what the app has | yes |
| all `*_draft`, `join_path`, `data_dictionary`, `dbt_schema`, `plan_drift` | metadata reads only | what the app has | yes |
| `sweep_apply` (round SW5; dry run by default; only with `KRUSGRAPH_SWEEP_APPLY=1`) | reads: `dataPipelines/{id}/jobs/execute/schedules/{id}` (`BackgroundJobs_GetExecuteSchedule`), `items/{id}/jobs/RunNotebook/schedules/{id}` (`JobScheduler_GetItemSchedule`), Power BI *Get Refresh Schedule In Group*; writes, only with `dry_run=false` and a yes per item: `BackgroundJobs_UpdateExecuteSchedule`, `JobScheduler_UpdateItemSchedule`, Power BI *Update Refresh Schedule In Group* (only `enabled`; never a delete) | reads: `Item.Read.All`, `Dataset.Read.All`; a pipeline's schedule: (`DataPipeline.Execute.All` or `Item.Execute.All`) and (`DataPipeline.ReadWrite.All` or `Item.ReadWrite.All`); a notebook's schedule: `Item.Execute.All` and `Item.ReadWrite.All`; a model's scheduled refresh: `Dataset.ReadWrite.All` (and owning the model) | reads yes; writes **no**: `DataPipeline.Execute.All` (opt-in, not granted), `Item.Execute.All` and `Dataset.ReadWrite.All` (not requested). Without them the dry run says which is missing and a change answers `kind: consent` naming it; nothing is added here (docs/COST-SWEEP.md) |
| Archive and Restore on the data product page (round ARCH1; workload route only, no MCP tool; dry run by default; only with `KRUSGRAPH_ARCHIVE=1`) | reads: *Items - List Items*, *Items - Get Item*, *Folders - List Folders* (preview), *Job Scheduler - List Item Schedules*; writes, only with `dry_run=false`, the dry run's confirm and the data product's name typed: *Items - Get Item Definition* (a read sent as POST), *Folders - Create Folder* (preview, once, the folder `_Archive`), *Items - Move Item*, and the schedule switch of `sweep_apply` (only `enabled`; never a delete) | `Workspace.ReadWrite.All` (Create Folder, Move Item) and Contributor; `Item.ReadWrite.All` (definition); a schedule as for `sweep_apply` | `Workspace.ReadWrite.All`: the workload's own app only (FOLDER1), not the hosted app; schedules as for `sweep_apply`. No new permission; without one the dry run names it and the item is left alone (docs/LIFECYCLE-DESIGN.md section 6a) |

On 28 October 2026 the Entra app got `Notebook.ReadWrite.All`, `DataPipeline.ReadWrite.All` and `Item.ReadWrite.All` with
an administrator's consent in Kruse Consulting's tenant. The same day, against the demo workspace (lakehouse `demo_lh`,
schema `shop`), with `dry_run=false`: `create_silver_notebook` created `silver_shop`, `create_gold_views` created
`gold_shop` and `create_drift_monitor` with `schedule=false` created `drift_shop` and `drift_shop_nightly`.
`create_ontology` first got HTTP 403 and answered `kind: consent` although the token carried `Item.ReadWrite.All` after
reconnecting; Fabric's `errorCode` was `FeatureNotAvailable`: the ontology (preview) was turned off in the tenant's
settings, not a missing permission (docs/LIVE-TEST.md, section 6). After the tenant setting "Users can create Ontology
(preview) items" was turned on, it created `shop_ontology` the same day (7 entity types, 7 relationship types); on 29
October 2026 the founder reviewed the item in the Fabric portal. Since round n33 a refusal like the first one quotes
Fabric's own `errorCode` and `message` and says `consent` only for `InsufficientScopes` (`fabric_backend/server.py`
`_consent`). On 29 October 2026 `create_semantic_model` created `shop_model_live` with `dry_run=false` (7 tables, 6 active
and 1 inactive relationship, Direct Lake, 4 measures, the date table `Calendar`); the same day the founder refreshed it
and reviewed it in the Fabric portal. `create_data_agent` created `shop_agent` once, from the Start Krusgraph card on 26
November 2026 (`docs/LIVE-TEST.md`, *26 Nov 2026 LV1*).

A deployment whose Entra app lacks a permission still works in `dry_run=true` (the default); asked to create, the tool
answers `kind: consent` with the permission's name when Fabric says `InsufficientScopes`.

`Item.ReadWrite.All` covers the semantic model, the data agent, the ontology, the notebooks and the pipeline at once;
`SemanticModel.ReadWrite.All`, `Notebook.ReadWrite.All` and `DataPipeline.ReadWrite.All` are narrower and cover one item
type each. The narrow choice is the better one for a connector that is listed publicly; `Item.ReadWrite.All` is one
consent for all of them. Scheduling the drift monitor's pipeline also needs `DataPipeline.Execute.All` (or
`Item.Execute.All`): an execute permission, so the app could then run pipelines as the user; leave `schedule=false` and
add the schedule in the portal if that is not wanted.

## Running and scheduling the pipeline from the chat: `DataPipeline.Execute.All`, opt-in (round n220)

On 11 November 2026 `create_pipeline` created a pipeline from Claude, and Run once answered HTTP 403: the hosted MCP app
had no execute permission, while the Fabric workload (its own app) already runs and schedules pipelines. Fabric's scopes,
read 11 November 2026: microsoft/fabric-rest-api-specs `dataPipeline/swagger.json`, `BackgroundJobs_RunOnDemandExecute`
"DataPipeline.Execute.All or Item.Execute.All"; `BackgroundJobs_ScheduleExecute` and `BackgroundJobs_UpdateExecuteSchedule`
"(DataPipeline.Execute.All or Item.Execute.All) and (DataPipeline.ReadWrite.All or Item.ReadWrite.All)";
`BackgroundJobs_GetExecuteJobInstance` (reading the run) "DataPipeline.Read.All or DataPipeline.ReadWrite.All or
Item.Read.All or Item.ReadWrite.All". Learn, Job Scheduler - Run On Demand Item Job (fabric-rest-apis-docs b4d803a):
"Generic scope: Item.Execute.All; Specific scope: itemType.Execute.All"; Create Item Schedule (89f63b1): "Item.Execute.All
and Item.ReadWrite.All".

On 26 November 2026 the same held: asked to run `shop_pipeline` once from the chat, Krusgraph answered that the signed-in
token lacks the delegated `DataPipeline.Execute.All`, so only the dry run happened and nothing changed
(`docs/LIVE-TEST.md`, *26 Nov 2026 LV1*, row 14). The hosted app's registration does not hold the opt-in below yet;
creating and updating pipelines works without it, running them from the chat does not.

Krusgraph asks for the narrower `DataPipeline.Execute.All` (it runs pipelines, no other item type) as an **opt-in**: the
deploy switch `pipeline_execute` in `deploy/krusgraph.json` makes the deploy check demand it with admin consent
(`OPTIONAL_SCOPES`) and sets `KRUSGRAPH_PIPELINE_EXECUTE=1` on the server, which says so on /it. `Item.Execute.All` in a
token is accepted too, never asked for. Steps for an Entra admin, in the portal:

1. Entra admin center > App registrations > the Krusgraph MCP app > API permissions.
2. Add a permission > APIs my organization uses > Power BI Service > Delegated permissions > `DataPipeline.Execute.All` >
   Add permissions.
3. Grant admin consent for the organisation.
4. Reconnect Krusgraph in Claude (Customize > Connectors > Yours > Reconnect), so the new permission is in the token.

Until then a token without it gets no bare 403: the dry run already says the permission is missing, Create makes the
items and does not ask Fabric to run them, and the answer gives the steps above and "Run it in the Fabric portal".

## Comparing a lakehouse's tables: `Lakehouse.Read.All` and `OneLake.Read.All`, opt-in (round PERM1)

Round TBL1 (22 December 2026, `fabric_backend/table_gap.py`) compares the tables a lakehouse's SQL analytics endpoint
shows with Fabric's own lists, so that a Delta table the endpoint has not synced yet, a shortcut that cannot be read and a
folder or file that is not a table are each named. Two of those reads need a permission the hosted MCP app does not
hold. Both are **opt-in and off by default**, behind one switch, `table_compare` (`KRUSGRAPH_TABLE_COMPARE=1` on the
server, which says so on /it); no default sign-in asks for more than before, because the server asks Entra for
`https://api.fabric.microsoft.com/.default` and names no opt-in permission in a sign-in or consent request.

| Permission | Microsoft Learn | What it is for | Without it |
| --- | --- | --- | --- |
| `Lakehouse.Read.All` (Power BI Service, delegated) | [Tables - List Tables](https://learn.microsoft.com/en-us/rest/api/fabric/lakehouse/tables/list-tables) (preview; "Lakehouse.Read.All or Lakehouse.ReadWrite.All"; read 22 December 2026) | Fabric's own list of the lakehouse's tables, each with its format, to name the Delta tables the endpoint does not show yet | the comparison lists `Tables/` in OneLake instead ([Path - List](https://learn.microsoft.com/en-us/rest/api/storageservices/datalakestoragegen2/path/list)) where a OneLake sign-in exists, and reads each folder's `_delta_log`; with neither, the answer says Krusgraph could not compare and offers Sync SQL endpoint |
| `OneLake.Read.All` (Power BI Service, delegated) | [OneLake Shortcuts - List Shortcuts](https://learn.microsoft.com/en-us/rest/api/fabric/core/onelake-shortcuts/list-shortcuts) ("OneLake.Read.All or OneLake.ReadWrite.All"; read 22 December 2026) | the shortcuts under `Tables/`, to name one whose target cannot be read as a Delta table | no shortcut is named as one; the comparison goes on with the table list or the folder listing, and without either says it could not compare |

Both only read; nothing is run, written or deleted with them. Krusgraph asks for the read-only permission each time,
never the `ReadWrite` one. The Fabric workload's own app is not changed by this. The explicit Sync SQL endpoint
(`sync_sql_endpoint=true`) needs `Item.ReadWrite.All`, which the hosted app already has.

Steps for an Entra admin, in the portal, only if the operator wants the comparison on the hosted app:

1. Entra admin center > App registrations > the Krusgraph MCP app > API permissions.
2. Add a permission > APIs my organization uses > Power BI Service > Delegated permissions > `Lakehouse.Read.All` and
   `OneLake.Read.All` > Add permissions.
3. Grant admin consent for the organisation.
4. Reconnect Krusgraph in Claude, so the new permissions are in the token, and set `KRUSGRAPH_TABLE_COMPARE=1` on the
   server so that /it says they are on.

## Verifying what was built: two Power BI reads, and one refresh (round n229)

`verify_build` reads back what was built with the permissions the creating tools already have (getDefinition of each
item, the workspace's item list, a pipeline's job instances, the SQL analytics endpoint for the counts). Two of its checks
go to the Power BI REST API instead, with a token for `https://analysis.windows.net/powerbi/api` (on-behalf-of, the same
exchange as for Fabric):

| Check | Call | Delegated permission | Without it |
| --- | --- | --- | --- |
| a figure's number in the model, beside the count from the rows | *Datasets - Execute Queries In Group*, one `EVALUATE ROW(...)` per card | `Dataset.Read.All` (or `Dataset.ReadWrite.All`), Read and Build on the model, and the tenant setting for the Execute Queries REST API | the figure from the rows is shown and the line says "not checked", with the reason; never "verified" |
| whether the model was ever refreshed | *Datasets - Get Refresh History In Group* | `Dataset.Read.All` or `Dataset.ReadWrite.All` | "not checked", with the reason |
| who may use AI on the model, with `KRUSGRAPH_AI_REACH` only | *Datasets - Get Dataset In Group* | `Dataset.Read.All` or `Dataset.ReadWrite.All`; the setting comes back only to people with write permission on the model | a note that it was not read, with the reason; the line's state is the same |

`create_semantic_model(refresh=true)` asks for one refresh (*Datasets - Refresh Dataset In Group*), which needs
`Dataset.ReadWrite.All`; without it the answer is `refresh.status = "not_run"` with the permission's name and "refresh it
once in Fabric". None of these is in `REQUIRED_SCOPES`: the hosted app works without them, and each answer says what
it could not read. To add them: the steps of the section above with `Dataset.Read.All` (and `Dataset.ReadWrite.All` for
the refresh) in step 2. The hosted app has `Dataset.Read.All` since 24 November 2026 (W7 below), and `verify_build` read a
model's refresh state live on 26 and 29 November 2026 (`docs/LIVE-TEST.md`, LV1 and VF1); it does not have
`Dataset.ReadWrite.All`, so the refresh has not run from the hosted server.

**W4 (24 November 2026).** In the founder's tenant test, reading a semantic model's refresh history answered HTTP 401:
the MCP app's registration has no Power BI dataset permission. The server now asks for the two reads' token with the
delegated scope by name, `https://analysis.windows.net/powerbi/api/Dataset.Read.All` (`server.POWERBI_READ_SCOPE`), and
falls back to `.default` when that is not consented (a consented `Dataset.ReadWrite.All` also reads). When Power BI still
refuses (HTTP 401 or 403, or Entra asks for consent), `verify_build` answers `consent` = `{kind: "consent", scope:
"Dataset.Read.All", error, hint, steps}` beside its lines, as the creating tools answer `kind consent`, and the model's
`state_check` carries `kind: "consent"`; the lines that need no Power BI read are checked as before. The operator's step,
once, in the Microsoft Entra admin centre (Krusgraph changes nothing in Entra):

1. Entra admin centre (entra.microsoft.com) > App registrations > All applications > the Krusgraph MCP app (the app
   registration the MCP server signs in with).
2. API permissions > Add a permission > Microsoft APIs > **Power BI Service** > **Delegated permissions** > tick
   **Dataset.Read.All** (under Dataset) > Add permissions.
3. **Grant admin consent** for the organisation (a Global Administrator, Application Administrator or Cloud Application
   Administrator) > Yes. The status column shows "Granted".
4. Reconnect Krusgraph in Claude (Customize > Connectors > Yours > Reconnect), so the next token carries the permission;
   then call `verify_build` again.

**W7 (24 November 2026).** The hosted app has `Dataset.Read.All` since 24 November 2026, and the table at the top
(`access.BEYOND_DEPLOY_CHECK`) lists it with /it, /start and /privacy: read-only, nothing is run or scheduled with it. An
organisation whose administrator consented before that date grants admin consent again
(`https://login.microsoftonline.com/<tenant id>/adminconsent?client_id=<the app's client id>`, the client id /it shows),
so that its approval includes the new permission. It is still not in `REQUIRED_SCOPES` (`deploy/azure_containerapp.py`,
which would stop a deploy until it is granted); adding it there is the maintainer's choice after the step above.

## Where a model reads from (round BIND1)

After items move between workspaces (Dev, Test, Prod), a model can still read the tables of the workspace it came from,
and a report can still be bound to the model there. With `KRUSGRAPH_BIND1=1` (off by default; off, both answers are as
before) `verify_build` and `plan_drift` add a `bindings` block: one line per model or report that points outside its
own workspace, for example "The semantic model sales_model in workspace Test reads from workspace Dev (item …).", and
`verify_build` adds the same sentences to `result_lines`. Workspace names are shown when the call gave them by name;
otherwise ids. Nothing is changed: the binding is yours to change. Read from the definitions (`fabric_backend/model_binding.py`):

- **Direct Lake on OneLake:** `AzureStorage.DataLake("https://onelake.dfs.fabric.microsoft.com/<workspace-id>/<item-id>", …)`,
  also with the text parameters deployment pipelines use (`WorkspaceId`, `LakehouseId`, `OneLakeSourceUrl`)
  ([Develop Direct Lake semantic models](https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-develop)).
- **Direct Lake on SQL:** `Sql.Database(<SQL analytics endpoint connection string>, "<lakehouse name or id>")`; "The first
  part of the SQL analytics endpoint connection string is always unique to a specific workspace"
  ([Best practices for CI/CD](https://learn.microsoft.com/en-us/fabric/fundamentals/understand-best-practices-fabric-cicd)).
  A host is matched to a workspace only through the source's SQL endpoint the call already read; an endpoint that cannot
  be placed gives a "not checked" line, never a guess. The `OneLake.SqlAnalytics()` connector that page also names is not
  read (its arguments are not shown there).
- **A report:** `definition.pbir`'s `datasetReference.byConnection.connectionString` (`semanticmodelid=`, and
  `Data Source="powerbi://…/myorg/<workspace>"` when present). `byPath` gives no line: Fabric Git integration writes it
  only when the report and the model share a workspace
  ([Power BI Desktop project report folder](https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-report)).

Permissions: only what `compare_semantic_model` already needs. `verify_build` uses the definitions it reads anyway;
`plan_drift` reads each semantic model's TMDL definition in the API's workspace (`SemanticModel.ReadWrite.All` or
`Item.ReadWrite.All`, below) and keeps the models Krusgraph built (its lineage tags). Reports are checked only in
`verify_build`. A build Create made in another workspace than the source, on purpose (`source_workspace`), is not a
mismatch for reading the source's workspace; its model's own SQL endpoint may then not be placed and says "not checked".

## Calls that no MCP tool makes: deleting, schedules, refreshes and the rest (round APIDOC1)

The generated table above is about the hosted app and its tools. The item in Fabric (the workload) and the app at `/app`
also make the calls below, as the signed-in person. [ARCHITECTURE.md](ARCHITECTURE.md#the-apis-krusgraph-calls-in-fabric)
shows every API side by side; this section adds the permissions. The workload app's own list, output by output, is in
[WORKLOAD-DEV.md](WORKLOAD-DEV.md), section 7, step 1.

### What can be deleted, and from where

No MCP tool deletes an item, a view or a table. A person can remove two things, from two places:

| What | Where | Call | Delegated permission | What it takes |
| --- | --- | --- | --- | --- |
| An item Krusgraph made | the data product page of the Krusgraph item, Delete from Fabric (`fabric_backend/product_life.py`) | *Items - Delete Item* (`DELETE /v1/workspaces/{ws}/items/{id}`), [Learn](https://learn.microsoft.com/rest/api/fabric/core/items/delete-item) | the item type's `ReadWrite.All`, or `Item.ReadWrite.All` | a dry run that lists each item, its confirmation, and the data product's name typed |
| A schedule Krusgraph made | the same page, and Keep it fresh in the item and in `/app` (`fabric_backend/keep_fresh.py`) | *Background Jobs - Delete Execute Schedule* (`DELETE /v1/workspaces/{ws}/dataPipelines/{id}/jobs/execute/schedules/{scheduleId}`) | `DataPipeline.ReadWrite.All` or `Item.ReadWrite.All` | a dry run and its confirmation |

- **Which items.** Only one that carries Krusgraph's plan marker in its Fabric description and is listed in that
  Krusgraph item's `outputs.json`; or a leftover: an item with the marker that no Krusgraph item lists. An item without
  the marker is skipped and named. The types are notebook, pipeline, semantic model, report, API for GraphQL, ontology,
  data agent and App.
- **Never.** A lakehouse, a warehouse, a SQL database, a mirrored database or a SQL analytics endpoint, marker or not. A
  schedule Krusgraph did not make is not removed.
- **Soft delete.** Krusgraph never sends `hardDelete`, so Fabric soft-deletes the item types that support it. The answer
  shows the call that puts an item back,
  [*Recover Item*](https://learn.microsoft.com/rest/api/fabric/core/recoverable-items/recover-item)
  (`POST /v1/workspaces/{ws}/recoverableItems/{id}/recover`); Krusgraph does not send it.
- **No switch.** Both are part of the code as published. Neither has been run against a live workspace; the tests use a
  stand-in for Fabric.

### The other calls outside the tools table

| Call | Used by | Delegated permission | When |
| --- | --- | --- | --- |
| *Items - Create Lakehouse* (`POST /v1/workspaces/{ws}/lakehouses`, with schemas) | the item in Fabric and `/app` | `Lakehouse.ReadWrite.All` or `Item.ReadWrite.All` | a new lakehouse for the outputs or for the shortcuts, only when chosen; dry run and yes |
| *OneLake Shortcuts - Create Shortcut* (`POST /v1/workspaces/{ws}/items/{id}/shortcuts`) | the item in Fabric and `/app` | `OneLake.ReadWrite.All`; without it the answer is `kind: consent` and the dry run still works | several lakehouses met as schemas; at most 10; conflict policy Abort, so none is replaced |
| *Folders - List Folders*, *Create Folder* (preview) | the item in Fabric | `Workspace.ReadWrite.All`; without it the items go to the top of the workspace | the folder a Create puts its items in |
| *Items - Create App Backend* (`POST /v1/workspaces/{ws}/appBackends`, preview) | the item in Fabric | `Item.ReadWrite.All` | an empty App item; you deploy the package with your own commands |
| *Items - Update Item* (`PATCH /v1/workspaces/{ws}/items/{id}`) | the item in Fabric, Keep it fresh | `Item.ReadWrite.All` | the plan marker, or the schedule's id, in the description |
| the same, *Tags - List Tags* and *Tags - Apply Tags* (`POST /v1/workspaces/{ws}/items/{id}/applyTags`) | `publish_catalog`, an MCP tool | `Item.ReadWrite.All`; `Tag.Read.All` to list the tags, which no app here has: the ids then come from the tags already on the workspace's items | a description and existing tags; dry run and yes, and only in a workspace that `KRUSGRAPH_CATALOG_WRITE_WORKSPACES` names (none by default). [CATALOG-WRITE-SCOPE.md](CATALOG-WRITE-SCOPE.md) |
| *Datasets - Refresh Dataset In Group* (Power BI) | the item in Fabric once after a new model, Keep it fresh, `create_semantic_model` with `refresh=true` | `Dataset.ReadWrite.All`; the hosted app does not ask for it | one refresh; without the permission the answer says to refresh in Fabric |
| *Job Scheduler - Run On Demand Item Job* (`POST /v1/workspaces/{ws}/items/{id}/jobs/{jobType}/instances`) | the item in Fabric, Run now | `Notebook.Execute.All`, `DataPipeline.Execute.All` or `Item.Execute.All` | one run of a notebook or pipeline Krusgraph made, one click |
| *Workspaces - List Workspace Role Assignments* (`GET /v1/workspaces/{ws}/roleAssignments`) | the data product page | `Workspace.Read.All` | the names to pick an owner from; only the chosen one is kept, in the item |
| *Workspaces - Get Workspace*, *Capacities - List Capacities*, *Tenants - List Tenant Settings* | the checks before a data agent or an App is published | `Workspace.Read.All`; `Capacity.Read.All` and `Tenant.Read.All`, both optional | reads; a line that cannot be read says so |
| the data agent's own address (`POST /v1/mcp/workspaces/{ws}/dataagents/{id}/agent`) | `/app`, behind `KRUSGRAPH_AGENT_PANE` (off by default; experimental) | the data agent's own | one question to a data agent |

### OneLake: Azure Storage `user_impersonation`

The item in Fabric's app asks for it; the hosted app does not. It lets the server call OneLake
(`onelake.dfs.fabric.microsoft.com`) as the person, whose own rights in the workspace decide what can be read or written.

| Folder or file | Reads or writes | Without the permission |
| --- | --- | --- |
| `Files/krusgraph/csn` (`fabric_backend/csn_onelake.py`; on unless `KRUSGRAPH_LAKEHOUSE_CSN=0`) | reads SAP CSN files | the plan is made without them and says so |
| `Files/krusgraph/unused` (`fabric_backend/unused_objects.py`; on unless `KRUSGRAPH_LAKEHOUSE_UNUSED=0`) | reads lists of unused measures and columns | the dry run is made without them |
| `Files/krusgraph/lifecycle` (`fabric_backend/lifecycle.py`; the Lifecycle tab) | writes new files after you confirm; never overwrites or deletes one | the record is kept in the server's memory for two hours at most |
| a file you save with Save to lakehouse Files (`KRUSGRAPH_ONELAKE_SAVE`, off by default) | your browser writes it; replaces one only when you choose Replace | Download stays |


## Reading an existing semantic model: why getDefinition (round n12)

`compare_semantic_model` needs a model's relationships with cardinality, direction and active state. The paths checked
on 26 October 2026, least privilege first:

| Path | Scope and permission | Returns relationships? |
| --- | --- | --- |
| Power BI REST *Datasets - Execute Queries In Group* with the DAX `INFO.VIEW.*` functions | `Dataset.Read.All` (read-only), Read and Build on the model; the tenant setting *Semantic Model Execute Queries REST API* | Not as documented: the reference says "Only DAX queries are supported at this time. MDX, INFO functions and DMV queries are not supported" (microsoft/PowerBI-CSharp `sdk/swaggers/swagger.json`, release 5.1.0) |
| XMLA endpoint, read-only | Build on the model; Premium or Fabric capacity | No: "Users with Build semantic model permissions … cannot see internal semantic model metadata" (fabric-docs `enterprise/powerbi/service-premium-connect-tools.md`) |
| Fabric *Get Semantic Model Definition* (TMDL) | `SemanticModel.ReadWrite.All` or `Item.ReadWrite.All`, read and write on the model (fabric-rest-api-specs a96c37a `semanticModel/swagger.json`) | Yes |
| The model's TMDL files from a PBIP folder or Git, passed as `tmdl` | none | Yes |

So the tool reads through getDefinition, the one documented REST path, and takes `tmdl` for anyone without that
permission. `SemanticModel.ReadWrite.All` is the narrower of the two scopes and is the one `create_semantic_model` needs
too. Microsoft's Fabric IQ MCP server reads model metadata with `Item.Read.All` and `Item.Execute.All`
(fabric-docs `iq/connectors/fabric-iq-mcp.md`), but as an MCP server, not a REST API this server can call.

## Sensitivity labels: what is read and what would need more

The Fabric Items API returns an item's Microsoft Purview label as `sensitivityLabel.id` (read-only, `common/definitions.json`
`Item`), so `sample_rows` and `validate_plan` name the id with the scopes the app has. Its display name needs Microsoft
Graph: `GET /security/dataSecurityAndGovernance/sensitivityLabels/{id}` with the delegated `SensitivityLabel.Read`
(admin consent required; microsoft-graph-docs `sensitivitylabel-get.md`). The app does not ask for it, and nothing
calls Graph for labels. No Fabric API exposes column-level labels.

## Adding a permission (maintainer only — not run by any agent)

The permission ids are properties of the Fabric service principal in the tenant, so they are looked up rather than
copied from here. With the app's client id in `$APP_ID`:

```bash
FABRIC=00000009-0000-0000-c000-000000000000

# the id of each delegated permission (oauth2PermissionScopes) on the Fabric service principal
for scope in SemanticModel.ReadWrite.All Item.ReadWrite.All DataAgent.ReadWrite.All Notebook.ReadWrite.All \
             DataPipeline.ReadWrite.All DataPipeline.Execute.All; do
  printf '%s %s\n' "$scope" "$(az ad sp show --id $FABRIC --query "oauth2PermissionScopes[?value=='$scope'].id" -o tsv)"
done

# add what is needed (pick one line, or both); =Scope marks it delegated
az ad app permission add --id "$APP_ID" --api $FABRIC \
  --api-permissions "$(az ad sp show --id $FABRIC --query "oauth2PermissionScopes[?value=='SemanticModel.ReadWrite.All'].id" -o tsv)=Scope"
az ad app permission add --id "$APP_ID" --api $FABRIC \
  --api-permissions "$(az ad sp show --id $FABRIC --query "oauth2PermissionScopes[?value=='Item.ReadWrite.All'].id" -o tsv)=Scope"

# the notebooks and the drift monitor, narrow (or rely on Item.ReadWrite.All above for the first two)
for scope in Notebook.ReadWrite.All DataPipeline.ReadWrite.All DataPipeline.Execute.All; do
  az ad app permission add --id "$APP_ID" --api $FABRIC \
    --api-permissions "$(az ad sp show --id $FABRIC --query "oauth2PermissionScopes[?value=='$scope'].id" -o tsv)=Scope"
done

# check the registration
az ad app permission list --id "$APP_ID" -o table
```

Admin consent for the whole app (the same URL `admin_consent_url()` in `fabric_backend/entra.py` builds; it consents
every configured permission, for the tenant whose admin opens it):

```
https://login.microsoftonline.com/organizations/adminconsent?client_id=<APP_ID>
```

or for one tenant: `https://login.microsoftonline.com/<tenant id>/adminconsent?client_id=<APP_ID>`.

The links on the site ([/start](https://krusgraph.com/start), step 1, and the Connect section of
[/docs](https://krusgraph.com/docs)) add `redirect_uri=https://krusgraph.com/consent/done` (round n68 for /start, n73 for
/docs): Microsoft sends the administrator back to that page with `admin_consent=True&tenant=<id>` when the consent was
granted, or with `error=<code>&error_description=<text>` when it was not, and the page says which and what to do next
(`fabric_backend/pages.py`, `consent_done_html`; not indexed, not cached, nothing stored). Microsoft Entra accepts a
`redirect_uri` on the admin consent endpoint only when it is one of the app's registered redirect URIs, so
`https://krusgraph.com/consent/done` has to be on the app's Web platform in the portal (Authentication → Web → Redirect
URIs); `deploy/krusgraph.sh` does not add it, and `admin_consent_url()` in `fabric_backend/entra.py` still builds the
link without a return address. Without the registration Microsoft shows its own error page instead of returning.

After consent, users sign in again (Claude: Customize → Connectors → Yours → Reconnect) so the new token
carries the scope. `deploy/krusgraph.sh --check` compares the registration against `REQUIRED_SCOPES` in
`deploy/azure_containerapp.py`; add the new scope there in the same change so the check keeps passing.

## Notes

- The connector directory listing names every item the connector can create and the permission behind it
  (`deploy/SUBMISSION.md`, answer 3).
- `create_views` needs no new Entra scope. Whether the signed-in user may create a schema and views on a given
  endpoint is a Fabric workspace/SQL permission; Contributor on the workspace is enough on a warehouse and on a
  lakehouse's SQL analytics endpoint.
- `Workspace.ReadWrite.All` is not needed by any tool of the hosted app. Only the workload's own app asks for it: to
  create workspace folders and, when Archive is switched on, to move Krusgraph's own items into `_Archive` and back;
  nothing is deleted with it (the workload paragraph in the generated table above; what can be deleted, and with which
  permission: [What can be deleted, and from where](#what-can-be-deleted-and-from-where)).

## Verified publisher (30 October 2026)

The Entra app Krusgraph (client ID `6b92ed27-66e7-4767-8e72-eeb4b66da277`) is a verified publisher: publisher domain
krusgraph.com, linked to Partner Center, publisher display name Kruse Consulting AB (Microsoft Entra publisher
verification). This verifies who publishes the app, not that it is secure, and it changes no permission: a customer's
administrator can still require admin consent before anyone signs in. The site shows the line on `/it` and does not
print the Partner Center id.
