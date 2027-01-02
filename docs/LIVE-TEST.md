# Live test checklist

For the maintainer, after `bash deploy/krusgraph.sh --update`, against the demo workspace `demo`, the lakehouse
`demo_lh` and the schema `shop` (the synthetic data of `fabric_backend/seed.py`), from Claude with the connector
signed in. The workspace id is not written here; the protocol of a run stays outside the repository. Fill in the
**Result** (✓, or what came instead) and the **Date**; a row is passed when the answer says what **Expected** says.
"27 Oct" marks the rows that passed on 27 October 2026 (from Claude through the hosted build `src-df29c45febaec4b0`,
main 5adace8: 30 tools read-only, as drafts or as dry runs, then one creating call, `create_backend` updating `shop_api`
in place, with the maintainer's approval); "26 Oct" the 14 steps of the day before. The rows filled in with
2 November 2026 ran through the hosted build `src-69aa8afa445e6c97` (section 6, *2 November 2026: round n81's path*),
except row 6's result, which comes from the second run that day, after round n87's deployment (section 6, *2 November
2026: after round n87*). The rows filled in with 26 November 2026 ran from Claude (claude.ai, the custom connector at
`/mcp/connect`) through the build deployed on 26 November 2026 (section *26 Nov 2026 LV1*); the run did not read
`/healthz`, so the build id is not recorded.
The status words follow from this file through `fabric_backend/tool_status.py` (section 5).

## 0. The service answers

| Check | Command | Expected | Result | Date |
| --- | --- | --- | --- | --- |
| Uptime endpoint | `curl -s https://krusgraph.com/health` | `{"status":"ok"}` | | |
| The new build is live | `curl -s https://krusgraph.com/healthz` | `"ok": true`, `"auth": "entra"`, and `"build"` equal to the tag `--update` printed | | |
| Sign-in challenge | `curl -s -i -X POST https://krusgraph.com/mcp` | `401` with a `WWW-Authenticate` header naming `resource_metadata` | | |
| OAuth metadata | `curl -s https://krusgraph.com/.well-known/oauth-protected-resource` | `authorization_servers` with `login.microsoftonline.com`, `scopes_supported` with `…/user_impersonation` | | |

## 1. One row per tool

| # | Tool | Question in Claude | Expected | Earlier | Result | Date |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | `list_workspaces` | *"Which Fabric workspaces can I see?"* | `demo` among them, with its capacity | 26, 27 Oct | | |
| 2 | `list_sources` | *"List the data sources in the demo workspace."* | `demo_lh` (Lakehouse) and the API `shop_api` | 26, 27 Oct | | |
| 3 | `list_tables` | *"Which tables and columns are in demo_lh, schema shop?"* | 7 tables: customers, categories, products, addresses, orders, order_items, audit_log, with types | 27 Oct | | |
| 4 | `plan_backend` | *"Plan a backend over demo_lh, schema shop."* | 7 tables, 6 with keys, 7 relationships (6 R1, and `orders.ship_to_id → addresses.address_id` by R5, counted in the rows); `audit_log` without a key; `order_items` keyed `order_id + line_no` (K5) | 26, 27 Oct (6 relationships, before R5) | | |
| 5 | `sample_rows` | *"Show me five rows of customers in demo_lh, schema shop."* | 5 rows; `name` shows `***` with a `personal_data` notice (rule P1) and the parameter `show_personal_data`; the lakehouse's sensitivity label id if it has one | 26 Oct (before masking), 27 Oct (masked) | | |
| 6 | `validate_plan` | *"Check the plan against the data."* | 6 of 6 keys unique, 7 of 7 relationships hold without orphans (R5's `ship_to_id` among them) | 26, 27 Oct, 2 Nov with build `src-69aa8afa445e6c97` (6 of 6 relationships, before R5 reached validate_plan), 2 Nov after n87 (✓ 6 of 6 keys unique, 7 of 7 relationships without orphans; on schema `dbo` 17 of 17 keys and 32 of 34 relationships) | ✓ 6 of 6 keys held, 7 of 7 links held, no orphans; 13 passed, 0 failed, 0 not checked | 26 November 2026 |
| 7 | `create_backend` | *"Update shop_api from demo_lh, schema shop, and keep orders.ship_to_id → addresses.address_id. Dry run first, then update."* | dry run (the default since n111): `would: update`, the changes and the checks passed; with `dry_run=false`: `mode: updated`, the endpoint; nothing dropped (see section 3) | 27 Oct (`Succeeded`, `updated`, after `would_remove`; see sections 2 and 3) | as a new item, not an update: from the `validate_plan` card, the dry run of `shop_api_2` said it would be new, then "✓ Created shop_api_2, an API for GraphQL, in Fabric."; `verify_build` on it: verified; no query run against it yet (section *26 Nov 2026 LV1*) | 26 November 2026 |
| 8 | `describe_backend` | *"What can I query in shop_api?"* | the types of the seven tables with fields and relationship names | 26, 27 Oct | | |
| 9 | `query_graphql` | *"Using shop_api, list five orders with their customer."* | 5 orders, each with its customer object; a mutation asked for is refused | 26, 27 Oct | | |
| 10 | `query_graphql` with `question` | *"Using shop_api, how many orders per customer? Run it."* | the suggested query beside the result, grouped by `customer_id` | 27 Oct (in Swedish; the counts add up to 60) | | |
| 11 | `rayfin_connector` | *"Generate Rayfin connector entities for demo_lh, schema shop."* | 9 files: 7 entity classes, `schema.ts`, `README.generated.md` | 27 Oct | | |
| 12 | `ontology_draft` | *"Draft a Fabric IQ ontology from demo_lh, schema shop."* | 7 entity types (5 with a key; `order_items` and `audit_log` noted), 6 relationship types, a Turtle file | 27 Oct | | |
| 13 | `semantic_model_draft` | *"Draft a Power BI semantic model for demo_lh, schema shop."* | 7 Direct Lake tables plus `Calendar` (marked as date table), 6 relationships plus `orders.order_date → Calendar.Date`, 4 suggested measures each with its reason, `ship_to_id` not summed | 26 Oct (before measures), 27 Oct | | |
| 14 | `join_path` | *"How do customers and categories connect?"* | 4 hops, each R1, and the T-SQL | 26, 27 Oct; 2 Nov, after round n87: `orders` to `addresses` through `ship_to_id`, rule R5 (section 6) | | |
| 15 | `data_dictionary` | *"Write the data dictionary for schema shop, with the checks."* Then *"Only for orders."* | Markdown with the 7 tables and the counts of row 6; with `tables=["orders"]`, `orders` is a fact table and the subject area lists all seven tables | 26, 27 Oct (with `tables`: see section 2) | | |
| 16 | `dbt_schema` | *"Give me the dbt sources file for schema shop."* | `models/sources/shop.yml` with `unique`, `not_null` and `relationships` tests | 26, 27 Oct | | |
| 17 | `plan_drift` | *"What would change in shop_api if I re-ran create_backend?"* | the `ship_to_id → addresses` relationship the plan does not infer, with its `confirmed` entry | 26, 27 Oct | | |
| 18 | `create_semantic_model` | *"Create the semantic model shop_model from demo_lh, schema shop. Dry run first, then create."* | dry run: the parts and the REST call; create: `kind: consent` naming `SemanticModel.ReadWrite.All` (or `Item.ReadWrite.All`) | 27 Oct (dry run); 29 Oct created `shop_model_live`; 30 Oct updated `shop_model` in place from Lovable (section 6) | | |
| 19 | `create_views` | *"Which views would create_views make in demo_lh, schema shop? Dry run."* | `vw_order_items`, `vw_orders`; with `ship_to_id` confirmed also a view named after the relationship's field (`vw_orders_ship_to` with the entry of section 3; 27 October showed `vw_orders_address`, the field name Claude passed) | 26, 27 Oct (dry run) | | |
| 20 | `create_views` (create) | *"Create those views."* (only if a test schema `krusgraph` on `demo_lh` is wanted) | schema `krusgraph` and the views created; `list_tables` with schema `krusgraph` lists them | — | | |
| 21 | `create_data_agent` | *"Draft a data agent over demo_lh, schema shop. Dry run."* | instructions, the source with the plan's tables, 10 example questions with T-SQL; no example selects or groups by `customers.name` (`customer_id` instead) and `personal_data.left_out` names it, unless `show_personal_data=true`; asked to create: `kind: consent` | 27 Oct (dry run; see section 2) | created `shop_agent` from the Start Krusgraph card (step 5, after the dry run and the confirmed name); not yet read back by `verify_build` (section *26 Nov 2026 LV1*) | 26 November 2026 |
| 22 | `create_ontology` | *"Create the ontology shop_ontology. Dry run first."* | dry run: the parts and the call; create: the item `shop_ontology`, or `kind: feature_disabled` quoting `FeatureNotAvailable` while "Users can create Ontology (preview) items" is off in the tenant (section 6) | 28 Oct (dry run; created after the tenant setting: section 6); 2 Nov (with `dry_run=false`: created `shop_ontology_n81`, status Succeeded, mode created, then updated it, mode updated) | the dry run of `shop_ontology` said the name already existed and offered `shop_ontology_2`; with `dry_run=false` Fabric was still working when the call returned, and *Check status* read "shop_ontology_2 is in Fabric now: an ontology"; `verify_build` passed (section *26 Nov 2026 LV1*) | 26 November 2026 |
| 23 | `app_starter` | *"Give me the starter pack for an app on shop_api."* | a Lovable prompt, five queries, the Supabase edge function | 26 Oct (prompt and queries), 27 Oct | | |
| 24 | `app_readiness` | *"What does shop_api still need before an app can use it?"* | introspection on or off (one probe), the types without a key, permissions reported as unknown with the portal path | 27 Oct | | |
| 25 | `analyze_schema` | *"Read demo_lh, schema shop, as a graph."* | 3 fact tables (orders, order_items, audit_log), 4 dimensions, 7 relationships of which 6 are active at once and 1 inactive, 1 cycle (orders → addresses → customers ← orders, through R5's `ship_to_id`) | 26, 27 Oct (6 relationships, no cycles, before R5) | | |
| 26 | `lineage` | *"What builds on the tables in demo_lh, schema shop?"* | `shop_api` on the seven tables; the views on the SQL endpoint (`krusgraph.vw_order_items` is there already); an item that could not be read is listed with Fabric's `error`, its `reason` and a `hint` | 27 Oct (`shop_api` skipped: see section 2) | 7 tables and 7 objects, none skipped | 2 November 2026 |
| 27 | `suggest_relationships` | *"Which columns look like references but are in no relationship? Check the best against the data."* | `orders.ship_to_id → addresses.address_id` first, holding for every value | 26, 27 Oct | | |
| 28 | `silver_notebook_draft` | *"Draft the silver notebook for demo_lh, schema shop."* | steps for 7 tables in schema `silver`, quarantine `krusgraph_quarantine`, `customers.name` and `addresses.city` masked in quarantine | 27 Oct | | |
| 29 | `create_silver_notebook` | *"Create it as silver_shop. Dry run first, then create."* | dry run: the notebook and the call; create: `kind: consent` naming `Notebook.ReadWrite.All` (or `Item.ReadWrite.All`) | 28 Oct (with `dry_run=false`: created `silver_shop`, not run in Fabric; section 6) | | |
| 30 | `drift_monitor_draft` | *"Draft a nightly drift monitor for demo_lh, schema shop."* | a notebook, a pipeline `<name>_nightly` and a daily schedule at 02:00; the `%pip` cell installs `.../archive/v<version>.zip` (the server's version), and the note says `library_ref="main"` follows main | 27 Oct (see section 2) | | |
| 31 | `create_drift_monitor` | *"Create it as drift_shop. Dry run."* | the items and the three REST calls; asked to create: `kind: consent` | 28 Oct (with `dry_run=false` and `schedule=false`: created `drift_shop` and `drift_shop_nightly`, neither run in Fabric; section 6) | | |
| 32 | `answer_query_draft` | *"How many orders per customer in demo_lh, schema shop? Only the query."* | T-SQL grouped by `customer_id`, with `customers.name` left out by the privacy rule; with `api=shop_api` also the GraphQL | 27 Oct | | |
| 33 | `compare_semantic_model` | *"Draft the semantic model for demo_lh, schema shop, then compare it with the plan using its files."* | through `tmdl`: the 6 relationships agree, nothing missing or contradicted, `Calendar` outside the plan | — | | |
| 34 | `compare_semantic_model` (by name) | *"Compare the semantic model <a model in demo> with the plan for demo_lh, schema shop."* | without the permission: `kind: consent` naming `SemanticModel.ReadWrite.All (or Item.ReadWrite.All)` and the `tmdl` way round | 27 Oct (`not_found`: no model in `demo`) | | |
| 35 | `gold_views_draft` | *"Draft the gold views for demo_lh, schema shop."* | `gold.audit_log`, `gold.order_items`, `gold.orders`, each with its constraints and their rules; `customers.name` left out | 27 Oct | | |
| 36 | `create_gold_views` | *"Create the gold notebook gold_shop. Dry run first."* | dry run: the notebook and the call; create: `kind: consent` naming `Notebook.ReadWrite.All` | 28 Oct (with `dry_run=false`: created `gold_shop`, not run in Fabric; section 6) | | |
| 37 | `export_item_definitions` | *"Export what you would create for demo_lh, schema shop, in Fabric's Git format."* | folders `demo_lh_api.GraphQLApi`, `demo_lh_model.SemanticModel`, `silver_shop.Notebook`, `drift_monitor_shop.Notebook`, `drift_monitor_shop_nightly.DataPipeline`, `gold_shop.Notebook`, `krusgraph-sql/`; the largest file named under `omitted` | 27 Oct | | |
| 38 | `review_plan` | *"Keep this review as a file: confirm orders.ship_to_id → addresses.address_id as the ship-to address, reject audit_log → customers as log only, and run the checks."* Save the file; then add a column to `orders` in the lakehouse and ask *"Read back the review file and tell me what changed."* | first answer: 6 keys and 7 relationships, the ship-to relationship `accepted` with its reason, `audit_log` as an open question, every check `passed` with the time, no row values in the file; second answer: the new column under `since_previous`, the checks on `orders` and its relationships `stale`, the others `passed` with their first date, the decisions still there | 27 Oct (first answer only) | | |
| 39 | `create_report` | *"Create the report shop_report_visuals on shop_model_live. Dry run first, then create."* Then *"Create the report shop_report_blank on shop_model_live with an empty page."* | dry run: the call with a `definition` (PBIR parts) and `visuals`: cards per count measure, a clustered column chart by `Calendar` Month, a clustered bar chart (for shop: Total quantity by `categories.name`) and a table sorted by a measure, with `left_out` naming any header amount; create: status Succeeded, mode created, the page shows those visuals bound to the model; with `empty_page=true`: the call with `creationPayload.semanticModelReference`, one blank page; a second call with the same name answers `kind: already_exists` | 30 Oct, before the page with visuals (dry run, then created `shop_report_live` with one blank page; `shop_report` from Lovable: section 6). 7 Nov: the page with visuals of n144, `shop_report_visuals` on `shop_model`, and `shop_report_lovable` from Lovable (section 6). Next: the page of n151 (plain titles, the theme, slicers, the date table's Year Month; see section 6) | | |
| 40 | `create_pipeline` | *"Create the pipeline pipeline_shop for demo_lh, schema shop. Dry run first, then create."*, then run `pipeline_shop` in Fabric | dry run: the three notebooks, the pipeline and the calls; create: status Succeeded for each item; the run: all three activities succeed | 7 Nov (created `pipeline_shop` and its three notebooks; run 9de8bc49 in Fabric, all three steps succeeded; section 2) | | |

## 2. Fixed after the 27 October run, unit-tested only

The 27 October run found these; each is fixed and covered by unit tests, and none has run live since (the
`create_backend` row: the live update went through with `reverse_name`, the fix is that it is no longer needed). The three
fixes after the 26 October run (`summarizeBy: none` on `ship_to_id` in 77c9cbc, the ranking of `suggest_relationships`
in 7791941, the three views of `create_views` in 961f8b6) passed on 27 October.

| What the run showed | Fixed in | Question in Claude | Expected now | Result | Date |
| --- | --- | --- | --- | --- | --- |
| `lineage` skipped `shop_api` with `reason: fabric_error` while `describe_backend` read the same definition | 2be055c | *"What builds on the tables in demo_lh, schema shop?"* | `shop_api` on the seven tables; if a read still fails, the skipped entry carries Fabric's `error` and a `hint` (it is read twice first) | | |
| `create_data_agent`'s examples grouped on `customers.name` (P1) | 470fc98 | *"Draft a data agent over demo_lh, schema shop. Dry run."* | the examples group customers by `customer_id`; `personal_data.left_out` names `customers.name` and `addresses.city` | | |
| `data_dictionary` with `tables=["orders"]` called `orders` isolated next to two of its relationships | 4b05704 | *"Write the data dictionary for orders in demo_lh, schema shop."* | `orders` a fact table, the subject area with all seven tables, the whole schema's counts and a line saying what is shown | | |
| `create_backend shop_api` with the ship-to relationship confirmed (`field_name: "address"`) stopped with `would_remove`: the plan named the reverse field `orders_as_ship_to`, the API has `orders`, and `keep_with_confirmed` was empty | 2aeb238 | *"Update shop_api from demo_lh, schema shop, and keep orders.ship_to_id → addresses.address_id."* | `Succeeded`, `updated`, with `names_kept_from_api` naming `addresses.orders`; the API's fields unchanged; `plan_drift` first says no drift | | |
| `drift_monitor_draft` installed the library from `main` by default | cfee096 | *"Draft a nightly drift monitor for demo_lh, schema shop."* | the `%pip` cell installs `.../archive/v<version>.zip`; the tag must exist on GitHub (docs/PUBLISHING.md) | | |

The first pipeline run, 7 November 2026 (`create_pipeline` of n120 created `pipeline_shop` in `demo`, default lakehouse
`demo_lh`; run in Fabric Runtime 2.0: Spark 4.1, Delta 4.2, Python 3.13):
`silver_shop` succeeded (1m59s), `gold_shop` succeeded (1m36s), `pipeline_shop_check` failed with `ImportError: cannot
import name 'pipeline' from 'fabric_backend'`: its `%pip` installed the published release, which is older than `main` and
has no `pipeline` module. Fixed in n140: the check notebook is self-contained (plain PySpark and Python, no `%pip`, no
import of the library), unit-tested on SQLite and on a local Spark.

| What the run showed | Fixed in | Question in Claude | Expected now | Result | Date |
| --- | --- | --- | --- | --- | --- |
| `pipeline_shop_check` failed importing `fabric_backend.pipeline` | n140 | *"Create the pipeline pipeline_shop for demo_lh, schema shop."*, then run `pipeline_shop` in Fabric | all three activities succeed; the check's output starts with `Keys in silver: 6 of 6` and ends with `The check holds.` | ✓ run 9de8bc49: all three activities succeeded (the check's output is not recorded here) | 7 November 2026 |

Still open after n140: the drift monitor's notebook (`drift_monitor_draft`, `create_drift_monitor`) installs the library
with `%pip` from GitHub at the tag of the server's version and imports it, so a run needs internet access and the tag, and
runs that release's inference, not `main`'s. It cannot be inlined the way the check was (it runs the whole inference,
lineage and `plan_drift`); left for a round of its own.

Seen, not changed: `demo_lh` already holds the view `krusgraph.vw_order_items`, so `create_views` has created a view
there at some point, but no protocol of that run exists. Creating with `create_views` stays Experimental until row 20
is run and written down.

UX1 (23 December 2026, unit-tested only; not run in a Fabric tenant): to confirm in the editor in Fabric, in a live workspace, after a dry run: that Next: Create (the Dry run step's foot bar and the ribbon) leaves the workspace unchanged and shows the Create step with the item count, the names, the workspace and folder lines and "This writes to Fabric."; that items appear only after the Create step's "Create N items"; that Back to Dry run writes nothing; and that an item closed while a Create was running reopens with "Continue the interrupted Create?", writes nothing until Continue (a step still running in Fabric is read, not sent again), and that Not now leaves the workspace as it was.

UX1b (23 December 2026, unit-tested only; not run in a Fabric tenant): to confirm in the editor in Fabric, with an item whose pipeline run succeeded while it was closed and whose data agent has no tables selected yet: that reopening it leaves the data agent unchanged (no tables selected, nothing sent); that the Data product page and the data agent's card show "Select tables now" with the line "The pipeline has finished; the data agent's tables can be selected now."; and that one click selects the agent's tables in Fabric, as before.

REV1 (23 December 2026, unit-tested only; not run in a Fabric tenant): to confirm in the editor in Fabric, after a dry run that says "Create is off: ...": that the ribbon's Next: Create is off as the foot bar's is, and that the Create step, if reached, shows the same line and keeps Create N items off, so the workspace stays unchanged until the blocker is fixed.

FOLD2 (23 December 2026, unit-tested only; not run in a Fabric tenant): to confirm in the editor in Fabric, with an item named krusgraph_cert on a lakehouse with schemas and a sign-in that has `Workspace.ReadWrite.All`: that Create makes one folder krusgraph_cert and every created notebook, the pipeline, the API for GraphQL, the data agent, the semantic model and the report are in it; that the ontology is at the top of the workspace and its card says so; that the result's folder line names the folder; and, with a sign-in without that permission and no such folder, that the folder line says the items go to the top of the workspace and why. Not seen in Fabric: whether folder names are compared without letter case, and where Fabric puts items it makes by itself next to a created item.

PRESCAN1 (23 December 2026, unit-tested only; not run in a Fabric tenant; needs `KRUSGRAPH_PRESCAN=1` on the server): to confirm in the editor in Fabric, opening a new item without a source in a workspace with a few lakehouses: that the line "Reading the names of the tables in this workspace…" and Stop show; that the SQL analytics endpoint's query insights list only the schema list and the INFORMATION_SCHEMA queries, none on a table; that each card lists its tables, the keys found by name rules and its open items; that Plan this opens the review of that lakehouse and schema with the suggestion ticked and no check started; that reopening saves nothing until a click; and, with a second person who cannot open one of the lakehouses, that its card is left out for them. Not seen in Fabric: how long a pass takes on a cold endpoint, and how a warehouse or a mirrored database answers the schema list.

PERF1 (23 December 2026, measured locally on the shop doubles with invented latencies; not run in a Fabric tenant): to confirm in the editor in Fabric that it opens with the next steps loaded after the first paint (the panel after a Create and Advanced analytics show skeleton rows for a moment at most); that a review, a check and a dry run answer as before; and, with `KRUSGRAPH_PERF1=1` on the server, that the editor's files and the engine's answers arrive gzipped, that a Create step soon after a review logs in to the SQL analytics endpoint no second time, and that the check's statements sent ahead (at most 4 at once) are not refused or throttled by the endpoint. Not seen in Fabric: how long an idle SQL connection stays usable on a paused or scaled capacity, and whether a gateway in front of the server compresses on its own already.

TBL1/SEE1 (22 December 2026, unit-tested only): to confirm in a live tenant, on a lakehouse without schemas with a Delta table written minutes ago, a folder and a CSV file under `Tables/`, and a shortcut under `Tables/` to a target the person cannot read: that `list_tables` (and the item's review, and /app's Check) names the unsynced table, the folder, the file and the shortcut each under its cause; whether Tables - List Tables and List Shortcuts answer the tokens of the hosted connector and of the item in Fabric (they need `Lakehouse.Read.All` and `OneLake.Read.All`, which docs/SCOPES.md does not list) or the comparison falls back or says it could not compare; and that Sync SQL endpoint (`sync_sql_endpoint=true`) syncs with `Item.ReadWrite.All` and Contributor, answers `consent` or `no_access` without them, and that the table appears on the read after it.

BIND1 (22 December 2026, unit-tested only, with `KRUSGRAPH_BIND1=1`; not run in Fabric): to confirm in a live tenant, with a workspace Test holding a copy of a Krusgraph-built model and report from Dev (a deployment pipeline or Git sync, the binding left unchanged): that `verify_build` on Test says "The semantic model … in workspace Test reads from workspace Dev …" for a Direct Lake on OneLake model (ids in `AzureStorage.DataLake`, with and without text parameters) and "reads from another workspace" for a Direct Lake on SQL model (another workspace's `Sql.Database` host), that the report still bound to Dev's model is named, that `plan_drift` on Test names the same model and leaves out models Krusgraph did not build, that a model that reads Test gives no line, and that Fabric's getDefinition returns `expressions.tmdl` and `definition.pbir` in the forms read here (a Git-synced report may carry `byPath`).

DLK1 (22 December 2026, unit-tested only; `KRUSGRAPH_DLK1=1`): not run in Fabric. To confirm in a live tenant: that `INFORMATION_SCHEMA.TABLES` on a lakehouse's SQL analytics endpoint lists a view as `VIEW` and a materialized lake view not as one (a `create_semantic_model` dry run on a schema with one view should name it as a `view` warning, the gold views of a build should not); that the definition Fabric gives back writes the setting as `directLakeBehavior: directLakeOnly` in `definition/model.tmdl` after it is set in the model's Properties pane (Krusgraph reads it case-insensitively; no Learn page shows the line itself); and that `EVALUATE TABLETRAITS()` agrees with the verdict on the shop sample (`[DirectLakeFallbackInfo]` None for every table).

SEE2 (22 December 2026, unit-tested only, behind `KRUSGRAPH_SEE2`): not run in Fabric. To confirm in a live tenant: that Tables - List Tables returns a table written by path (`CREATE TABLE ... LOCATION` over `Files/`) as type External or with a location outside `Tables/`, and that `list_tables` names it as written by path, not as not synced; that a shortcut under `Tables/` is never named so; that after Sync SQL endpoint on a lakehouse whose OneLake security role names a dropped table, the answer adds the line with the click path and the click path matches the portal; that `sp_help_change_feed` runs with the person's own sign-in on a Fabric SQL database (db_owner, and refused without it), has the documented columns as one result set, and that a table beyond the 1,000-table limit or a Not supported table (json or vector column) is named; and that a 429 or 5xx from Refresh Sql Endpoint Metadata is sent once more and two failures give one message.

BIN1 (23 December 2026, unit-tested only; always on, a fix): not run in Fabric. A live create on gold views was refused with HTTP 400 "Column '...' with binary data type is not allowed in Direct Lake table '...'"; every semantic model Krusgraph writes now leaves binary, varbinary and image columns out and names them in `summary.binary_columns_left_out`. To confirm in a live tenant: a `create_semantic_model` on a lakehouse with a binary column (a photo carried onto a fact view) is created, and its dry run names the column.

BIN2 (23 December 2026, unit-tested and run on a local PySpark 3.5.3 and 4.0.1, behind `KRUSGRAPH_BIN2`): not run in Fabric. To confirm in a live tenant: that the gold notebook's materialized lake views with the `<column>_image` expression are created and refreshed in Fabric Runtime 1.3; that a semantic model on them with `dataCategory: ImageUrl` is created in Direct Lake; that a table, a matrix and a multi-row card show a JPEG, PNG, GIF and BMP data URI as a picture, and whether a WEBP data URI would show (Learn lists BMP, JPG, JPEG, GIF, PNG and SVG; Krusgraph leaves WEBP empty until then); and that a data URI near the 32,000-character limit loads and shows.

GUID1 (23 December 2026, unit-tested and run on a local PySpark 3.5.3; leaving the columns out is always on, the text conversion is behind `KRUSGRAPH_GUID1`): not run in Fabric. To confirm in a live tenant: that a `create_semantic_model` on a warehouse table with a uniqueidentifier column is created with the column left out, and that the same create without the fix is refused (and with which message); which Delta type a SQL database in Fabric and a mirrored database give a uniqueidentifier, and what their SQL analytics endpoint reports; with the switch on, that the silver notebook's text for one value equals `CAST(<column> AS varchar(36))` in the warehouse (the byte order), that a model on the silver tables and on the gold views is created with the column as a string and its relationship active, and that a model on create_views views with the CAST is created.

POL1 (23 December 2026, unit-tested only; not run in a Fabric tenant): to confirm in the editor in Fabric, with `KRUSGRAPH_BIN2` on and a source with a binary column, that the dry run's gold views and semantic model cards each show the image columns line, and with the switch off that they show nothing new; and that Onto's cheer for a milestone does not come again after the item is closed and opened in the same Create.

DPO1 (23 December 2026, unit-tested only; not run in a Fabric tenant): to confirm in the editor in Fabric, with `KRUSGRAPH_DPO1` on, that the Data product page shows About this data product, that a purpose, a refresh and a contact are kept after the item is closed and opened again, that Publish to OneLake catalog then offers `handover/data-product.md` and contracts with `team`, `support` and `slaProperties` while its writes to Fabric are the same as without them, and that a data agent built after that has the About section at the end of its instructions; and with the switch off and nothing typed, that the page, the dry runs and the catalog answer show nothing new.

POL2 (23 December 2026, unit-tested only; not run in a Fabric tenant): to confirm in the editor in Fabric: that the semantic model's dry-run card shows the GUID columns line (left out, or kept as text with `KRUSGRAPH_GUID1` on and a model on the silver tables or gold views) for a warehouse source with a uniqueidentifier column, and nothing new without one; and, with an item whose Create stopped while a step was still running in Fabric, that Not now, a new dry run and Create leave the workspace unchanged and show "An earlier Create may still be running" naming the step, that Check reads again and sends nothing, that Create is offered again once the step has ended, and that Continue goes on with the earlier Create without a second item of the same name.

DUP1 (24 December 2026, unit-tested only; not run in a Fabric tenant): to confirm with `KRUSGRAPH_DUP1=1` on the server, in the editor in Fabric, that a Create started in a second browser tab while a step of the first tab's Create is still running sends nothing to Fabric and shows "An earlier Create may still be running" naming that step, that Continue there goes on with the first Create without a second item of the same name, and that a Create after the step has ended goes on as before; and with the switch off, that nothing changes. Not seen: two requests landing on two engine replicas at the same moment (not covered by the lock), and how long a real step stays running before it ends.

SEC4a (24 December 2026, unit-tested only; not run in a Fabric tenant): to confirm in the editor in Fabric, with the server's default limits, that opening an item, Review, Check, a dry run and a Create of four or more outputs run with no "Too many" answer; and that `directlake_move_draft` and `compare_semantic_model` on a large real model's TMDL answer as before. Not seen: the limits with two engine replicas (each counts its own), and how the editor words a 429 answer for a step.

GUID2 (24 December 2026, unit-tested on SQLite only; not run in a Fabric tenant): to confirm with `KRUSGRAPH_GUID2=1` on the server, on a lakehouse or warehouse whose customer table has a `uniqueidentifier` column named after the table (`customer_guid`) next to a number column K2 also takes (`customer_no`), and whose order table holds the same GUID column: that `plan_backend` keys the customer table by the GUID column (step "K2 GUID tie-break" in `guid_keys`), plans the order table's GUID column to it, and that `validate_plan` counts the GUID key and the link on the SQL endpoint as it counts any other; that a GUID landed as text (`varchar(36)`) is linked the same way; and with the switch off, that nothing changes. Not seen: how the SQL endpoint compares a `uniqueidentifier` column with a text column holding the same GUID in upper case.

GRAPH2a (24 December 2026, unit-tested only; not run in a Fabric tenant; needs `KRUSGRAPH_JOIN_TREE=1` on the server): to confirm from an MCP client against a lakehouse with synthetic data that `join_path` lists `tables` in its parameters only with the switch on, that `join_path` with `start="customers"`, `end="products"` and `tables=["categories"]` answers with the tree, the grain `order_items` and SQL that the SQL analytics endpoint accepts, and that an answer for two tables is the same as with the switch off. Not seen: how the SQL runs on large tables, and the answer size on a source with hundreds of tables.

GRAPH2b (24 December 2026, unit-tested only; not run in a Fabric tenant): to confirm with `KRUSGRAPH_PATH_AGREEMENT=1` on the server that `validate_plan` on the shop lakehouse answers `path_agreement` with one pair, `orders.customer_id -> customers` against `orders.ship_to_id -> addresses -> customers`, counted 60, 60, 60, 0, 0 (rows, compared, same, only first, only second) as SQLite counts it, that the T-SQL statement runs on the SQL analytics endpoint within the call's time budget, and the CPU time Query Insights shows for it; and with the switch off, that the answer is as before. Not seen: the Spark SQL form on a Databricks SQL warehouse, a plan with more than one pair, and the capacity cost on a large fact table.

## 3. Before the next `create_backend shop_api`

`shop_api` carries `orders.ship_to_id → addresses.address_id` as the fields `orders.address` and `addresses.orders`.
Since round n87 every tool plans with rule R5, which finds this relationship by counting the rows, so the plan has it
and an update keeps the API's names for it. Should R5 not count it (the 20 counting queries of a call used up), the
next `create_backend` with the name `shop_api` must pass the relationship, or it is dropped (the tool then stops with `kind: would_remove`, nothing is written, and `keep_with_confirmed` gives the
entry with both names). Since the fix of finding 7 the entry needs no field names: an update keeps the names the API
has for the same relationship, and the answer lists them under `names_kept_from_api`.

```json
"confirmed": [{"source": "orders", "source_cols": ["ship_to_id"], "target": "addresses", "target_cols": ["address_id"]}]
```

In Claude: *"Update shop_api from demo_lh, schema shop, and keep orders.ship_to_id → addresses.address_id. Dry run first,
then update."* (row 7; since round n111 the update needs `dry_run=false`).
On 27 October, before that fix, the update stopped at `would_remove` until the entry also carried
`"field_name": "address", "reverse_name": "orders"`; with those it answered `Succeeded`, `updated`. Pass `field_name` or
`reverse_name` only to rename a field on purpose; a rename removes the field an app queries today, so the update then
stops at `would_remove` until `allow_removals=true`.

### 3a. Ontology format check (B2, 15 November 2026; before 31 January 2027)

Learn says the old ontology experience (entity-type JSON) retires on 31 January 2027. Krusgraph writes the TMDL format
only; this step confirms what Fabric holds for `shop_ontology`. Read-only; the maintainer runs it.

1. Find the ontology's id: `az rest --method get --resource https://api.fabric.microsoft.com --url
   "https://api.fabric.microsoft.com/v1/workspaces/<workspace id>/ontologies"` and take `id` where `displayName` is
   `shop_ontology`.
2. Get its definition (Items - Get Ontology Definition, delegated scope `Item.ReadWrite.All`, long-running):
   `az rest --method post --resource https://api.fabric.microsoft.com --url
   "https://api.fabric.microsoft.com/v1/workspaces/<workspace id>/ontologies/<ontology id>/getDefinition" >
   shop_ontology.json`. If the answer is empty (202), call the `Location` URL with `/result` appended
   (`.../v1/operations/<operation id>/result`) after the `Retry-After` seconds, and save that answer instead.
3. `python tools/ontology_compare.py shop_ontology.json`. It prints the format (TMDL or old), the parts only Fabric or
   only Krusgraph has, and per shared part "same" or how many lines differ (lineage tags and line ends ignored). Exit 0
   means TMDL.
4. Write the date, the format and the differences in section 6. An old-format answer means the item is re-created from
   Krusgraph before 31 January 2027; a TMDL answer with differences means each is taken over only after a live try,
   as `tests/test_ontology_windfarm.py` says.

## 4. Clients

Prepared, not switched on: `bash deploy/krusgraph.sh --client-redirects` prints the commands, and
`docs/OPERATIONS.md` section 5 has the sources. After registering the addresses:

| Client | How | Expected | Result | Date |
| --- | --- | --- | --- | --- |
| Claude Code | `claude mcp add --transport http --client-id <APP_ID> --callback-port 8080 krusgraph https://krusgraph.com/mcp`, then `claude mcp login krusgraph`; ask *"Which Fabric workspaces can I see?"* | Microsoft sign-in in the browser, then `demo` in the answer | | |
| VS Code (GitHub Copilot agent mode) | `mcp.json` with `"oauth": {"clientId": "<APP_ID>"}`; *MCP: List Servers* → Start; ask the same in agent mode | the same | | |
| Cursor | `~/.cursor/mcp.json` with `"auth": {"CLIENT_ID": "<APP_ID>"}`; sign in from the MCP settings; note the `redirect_uri` in the address that opens | the same, and a `redirect_uri` that is registered | | |

Through client registration instead (`docs/OPERATIONS.md` section 6, after `bash deploy/krusgraph.sh
--client-registration`), all at `https://krusgraph.com/mcp/connect` with the test account:

| Client | How | Expected | Result | Date |
| --- | --- | --- | --- | --- |
| Claude (connector) | sign in and ask *"Which Fabric workspaces can I see?"* after switching on | exactly as before: Microsoft sign-in, no Krusgraph page, `demo` | | |
| VS Code (GitHub Copilot agent mode) | `mcp.json` with only `"url": "https://krusgraph.com/mcp/connect"`; *MCP: List Servers* → Start | Krusgraph's page names Visual Studio Code, `vscode.dev`, a program on this computer; Allow; Microsoft sign-in; `demo` | works (the maintainer) | 27 October 2026 |
| Cursor | register once with `http://localhost:8787/callback` (section 6), `"auth": {"CLIENT_ID": "<kgdcr.…>"}` | the page says the name is not verified and shows `http://localhost:8787/callback`; `demo` | works (the maintainer) | 27 October 2026 |
| Glama | add `https://krusgraph.com/mcp/connect` in Glama's connector | the page shows `glama.ai` as where the answer goes; `demo` in Glama | works: Glama identified itself with its client ID metadata document; its connection test "Healthy" at 17:59 | 27 October 2026 |
| VS Code: the *Add to VS Code* button | the button on the site's Connect menu (*Other clients*) | VS Code opens and offers to add the server | works in VS Code (the founder) | 2 November 2026 |
| Cursor: the *Add to Cursor* button | the button on the site's Connect menu (*Other clients*) | Cursor opens its install dialog for the server | works in Cursor (the founder) | 2 November 2026 |
| Lovable (custom MCP) | add `https://krusgraph.com/mcp/connect` as a custom MCP connector in Lovable (OAuth), from a phone | Microsoft sign-in through Krusgraph's OAuth (dynamic client registration), then the tools in Lovable's chat | works: signed in with Entra and ran `plan_backend`, `validate_plan`, `create_backend`, `create_semantic_model` and `create_report` against `demo` (section 6) | 30 October 2026 |
| GitHub Copilot in VS Code (agent mode) | `.vscode/mcp.json` or user settings with `"type": "http"` and `"url": "https://krusgraph.com/mcp/connect"`; sign in when asked; ask in Copilot Chat in agent mode | Krusgraph's approval page, Microsoft sign-in, the tools in agent mode | works (the founder); which tools were run is not recorded here | 8 December 2026 |
| Claude (custom connector) | in claude.ai: "+" → Plugins → Add → Add custom connector, named Krusgraph, URL `https://krusgraph.com/mcp/connect` | Krusgraph's page, then Microsoft's consent | works: Krusgraph's approval page ("Allow Claude to use Krusgraph as you?"), then Microsoft's consent screen showing the app Krusgraph by Kruse Consulting AB with the verified-publisher badge; then the runs of section *26 Nov 2026 LV1* | 26 November 2026 |

28 October 2026: VS Code, Cursor and Glama work through `/mcp/connect` (the rows above); they stay *Experimental* for
now in `fabric_backend/tool_status.CLIENTS`, which the hub, the docs' overview and the start page follow. 30 October 2026:
Lovable too, as a custom MCP connector; it stays *Experimental* as well, with its own row in `CLIENTS` next to the row
for the GraphQL API it reads. 2 November 2026: the founder verified that the *Add to VS Code* and *Add to Cursor* buttons on the
site's Connect menu work in their clients (the two rows above); that is all the rows say, and `tool_status.CLIENTS`
carries the same sentence in both clients' notes. Later on 2 November 2026 the founder decided that VS Code and Cursor are
no longer marked *Experimental* (he has verified them), and that Lovable is not either, since its flow ran live on
30 October 2026 (`docs/LOVABLE-END-TO-END.md`): the three are **Tested end to end** in `tool_status.CLIENTS` (both of
Lovable's rows), with "status set by the founder on 2 November 2026" in their notes (`CLIENTS_DECIDED`), and the Connect
menu no longer puts "Experimental:" before them. Glama and Claude Code are unchanged (*Experimental*); section 6 has
the decision.
| Claude Code (optional) | `claude mcp add --transport http krusgraph-connect https://krusgraph.com/mcp/connect` | the page names Claude Code from `claude.ai`; `demo` | | |
| Deny | choose Deny on the page once | the client reports access denied | | |

What the run of 27 October 2026 found on the way, each fixed or written down: the approval form was refused with
`Origin: null` because the page said `Referrer-Policy: no-referrer` (fixed, 295b436); the sign-in table refused every
write (the expiry as an Edm.Int64 number, no `x-ms-date`; fixed, 15bd7fd); the container app's identity had no role on
the table because the maintainer's account is Contributor, which cannot assign roles (assigned by the subscription's
Owner); and a company laptop's web filter stopped the sign-in page in the browser (`ERR_SSL_VERSION_OR_CIPHER_MISMATCH`)
while the server answered normally (a private computer worked).

## 5. From the filled-in checklist to the status words

1. A tool whose rows in section 1 all passed is **Tested end to end**; a draft **Tested end to end (a draft; creates
   nothing)**; when only its dry run ran, *tested end to end as a dry run* after its word, while creating keeps its
   status. A creating tool that answered `consent` stays **Available when enabled by the operator** until it has
   created something live. A row that did not pass keeps the tool where it is, and the difference goes to an issue.
2. In `fabric_backend/tool_status.py`: `LIVE_RUN_DATE`, `LIVE_RUN_BUILD`, `LIVE_RUN` (the tools in run order),
   `LIVE_RUN_PARTLY`, and each tool's `dry_run_only` and `note`. The docs' Status column and *Test status*, `llms.txt`,
   the use-case tasks and outputs, the home page's test line, the server's instructions and the notes in the tools'
   own answers render from there.
3. By hand: the README's *Status* section and `deploy/SUBMISSION.md` row 5.
4. In `tests/test_site.py`, `test_docs_give_every_tool_a_status_in_the_shared_words`: the set `tested`.
5. A row in section 2 that passed: drop "unit-tested only" for that fix in the README's *Status* section.
6. A client in section 4 that worked: name it where the site says the hosted service supports Claude (/docs *Connect*,
   /start, `llms.txt`), with the date.
7. `python -m pytest -q`, push, and `bash deploy/krusgraph.sh --update`.

## 6. Test history behind the status words

What the site and the docs now give only as a status word, with the run behind it.

- **`create_ontology`, 28 October 2026.** Run live against the demo workspace with `dry_run=false`, after the Entra app
  got `Item.ReadWrite.All`. The dry run ran without errors. The first create was stopped by HTTP 403: first read as
  `kind: consent`, then, once round n33 quoted Fabric's own answer, as `errorCode` `FeatureNotAvailable`: the ontology
  (preview) was turned off in that tenant's settings. After n36, the founder turned on "Users can create Ontology (preview)
  items" in Kruse Consulting's tenant settings, and the hosted connector ran it again with `dry_run=false` (workspace
  `demo`, lakehouse `demo_lh`, schema `shop`, with the confirmed relationship `orders.ship_to_id → addresses.address_id`).
  Fabric answered status Succeeded, mode created: the item `shop_ontology` with 7 entity types (5 with a key), 7
  relationship types and 0 skipped relationships. Notes: `AuditLog` has no key; `OrderItems` has a composite key and was
  left keyless. On 29 October 2026 the founder reviewed the item in the Fabric portal; his verdict: "ontology ser väldigt bra
  ut". No single part (entity types, keys, relationships, data bindings) was recorded as checked on its own, and no
  ontology agent or question has used it. The site says "created live; reviewed in Fabric" next to the offer; the tool
  table in the docs gives the long form from `fabric_backend/tool_status.py`.

- **`create_semantic_model`, 29 October 2026.** Run live through the hosted connector with `dry_run=false` (workspace
  `demo`, lakehouse `demo_lh`, schema `shop`, name `shop_model_live`, with the confirmed relationship
  `orders.ship_to_id → addresses.address_id`). Fabric answered status Succeeded, mode created: 7 tables, 6 active and 1
  inactive relationship (`addresses.customer_id → customers`, which would close a cycle), Direct Lake, 4 measures and
  the date table `Calendar`. On 29 October 2026 the founder refreshed (framed) both `shop_model_live` and `shop_model` in the Fabric portal, and the refresh succeeded. Afterwards he opened `shop_model_live` in the model view and confirmed that the relationships look right (7 tables plus `Calendar`, 6 active relationships, the inactive `addresses.customer_id → customers` dashed, 4 measures). No report or query has used the model. The site says "created live; reviewed in Fabric" next to the offer, as for `create_ontology`.

- **`create_silver_notebook`, `create_gold_views` and `create_drift_monitor`, 28 October 2026.** Run live against the demo
  workspace (lakehouse `demo_lh`, schema `shop`) with `dry_run=false`, after the Entra app got `Notebook.ReadWrite.All`,
  `DataPipeline.ReadWrite.All` and `Item.ReadWrite.All` (`docs/SCOPES.md`): `create_silver_notebook` created the notebook
  `silver_shop`, `create_gold_views` the notebook `gold_shop`, and `create_drift_monitor` with `schedule=false` created
  `drift_shop` and `drift_shop_nightly`. None of them was run in Fabric that day; the schedule needs
  `DataPipeline.Execute.All`. `silver_shop` and `gold_shop` ran in Fabric for the first time as steps of `pipeline_shop`
  on 7 November 2026 (section 2). This entry records in this file what `fabric_backend/tool_status.LATER_LIVE` and
  `docs/SCOPES.md` already said (round STATUS1, 26 December 2026).

### 30 October 2026: `create_report`, Lovable as an MCP client, two updates in place

Everything below ran in the workspace `demo` (lakehouse `demo_lh`, schema `shop`, synthetic data), through the hosted
connector or through Lovable as an MCP client.

- **`create_report`.** The coordinator (Claude through the hosted connector) ran it with `dry_run=true` and then
  `dry_run=false` against `shop_model_live`. Fabric answered status Succeeded, mode created: the report
  `shop_report_live` (id `792145bf-8f5a-4ee2-86e7-20a1831d04f3`), one blank page bound to the model. Later the same day
  Lovable, as an MCP client, created `shop_report` on `shop_model`. The founder updated `shop_model`, opened `shop_report` in
  the Fabric portal, added a visualisation (Calendar) and saw data. Status: *Experimental; created live on 30 October
  2026 (shop_report_live, shop_report), opened and reviewed in the Fabric portal by the founder the same day*; next to the
  offer, "created live; reviewed in Fabric", as for `create_ontology` and `create_semantic_model`.
- **`create_backend`.** `shop_api` was updated in place from Lovable on 30 October 2026, and a Lovable app reads the
  API live: orders, customers and the ship-to address through `ship_to_id → addresses`. Creating a new API has still
  not run live. The long form now adds "consumed live by a Lovable app on 30 October 2026".
- **`create_semantic_model`.** `shop_model` was updated in place from Lovable on 30 October 2026 (after
  `shop_model_live` was created on 29 October). The same day Power BI Desktop opened the shop project from `/check`;
  the SAP project stopped on a TMDL error (a `relationships.tmdl` holding only comments), fixed by round n67 in
  181452e and not opened in Power BI Desktop since.
- **Lovable as a client.** Lovable connected to `https://krusgraph.com/mcp/connect` with an Entra sign-in through
  Krusgraph's OAuth (dynamic client registration), from a phone, and ran `plan_backend`, `validate_plan`,
  `create_backend`, `create_semantic_model` and `create_report`. It has a row of its own in
  `fabric_backend/tool_status.CLIENTS` ("via MCP (/mcp/connect)", *Experimental* at the time, works since 30 October
  2026; **Tested end to end** since the founder's decision of 2 November 2026, below) next to the row for the GraphQL API it
  reads through its own Fabric connector. The Entra app is a verified publisher since
  the same day (`docs/SCOPES.md`).

### 2 November 2026: three clients without Experimental, and Ontology Playground

- **VS Code, Cursor and Lovable.** The founder decided on 2 November 2026 that VS Code and Cursor are not to be marked
  *Experimental*: he has verified them (their sign-in and tool runs at `/mcp/connect` on 27 October 2026, section 4,
  and the *Add to VS Code* and *Add to Cursor* buttons the same morning). Lovable loses the word too, because its flow
  ran live on 30 October 2026 (`docs/LOVABLE-END-TO-END.md`, and the section above): as an MCP client, and with a
  Lovable app reading the API for GraphQL that create_backend updated. In `fabric_backend/tool_status.CLIENTS` the three are **Tested end to end** with
  "status set by the founder on 2 November 2026" (`CLIENTS_DECIDED`); /docs, /start, /lovable, the home page, the Connect
  menu and the llms files render from there. Claude Code (not tried) and Glama stay *Experimental*. On the same day
  Glama's connection test went from Healthy to "Missing credentials" around 07:16 UTC; that is investigated in
  `docs/REFRESH-ROTATION.md` and does not change Glama's word.
- **Ontology Playground.** On 2 November 2026 the founder opened the RDF/XML file from `/check` (the download "ontology for
  Microsoft's Ontology Playground", `ontology.ontology_rdfxml`) in Microsoft's Ontology Playground, with a good result
  (source: the founder). That is what was tried: a file import in the Playground, not a Fabric item. The file stays
  **Draft** (`tool_status.ONTOLOGY_RDFXML`). Since n95 the download on `/check` no longer says it; the record is here
  and in `tool_status.ONTOLOGY_RDFXML_TRIED`: "the founder tried a file from /check there on 2 November 2026, with a good
  result". Nothing more is claimed: no partnership with Microsoft and no relation to
  the Playground's project beyond the code taken from it under its licence (`docs/ECOSYSTEM-WATCHLIST.md`).

### 2 November 2026: round n81's path against Fabric

On 2 November 2026 the hosted build `src-69aa8afa445e6c97` ran three tools against the demo workspace `demo`, the
lakehouse `demo_lh` and the schema `shop` (synthetic data; rows 6, 22 and 26 of section 1):

- **`validate_plan`**: 6 of 6 keys unique and 6 of 6 relationships without orphans.
- **`lineage`**: 7 tables and 7 objects, none skipped.
- **`create_ontology`** with `dry_run=false`: created `shop_ontology_n81`, status Succeeded, mode created, with the
  item's id taken from the operation's result; a second call updated it, mode updated. The id is not written here.

That is round n81's way of waiting for a long-running Fabric operation (`deploy.py`: the 202, polling the operation,
the created item's id from `GET /operations/{id}/result`) run against real Fabric, without throttling. `Retry-After`
and the answer 429 have been tried only against fake answers in the unit tests, not against Fabric.

### 2 November 2026: after round n87

Later on 2 November 2026, after round n87 was deployed (every tool plans with R5), against the same workspace and
lakehouse (synthetic data):

- **`validate_plan`** on schema `shop`: 6 of 6 keys unique and 7 of 7 relationships without orphans.
- **`validate_plan`** on schema `dbo`: 17 of 17 keys unique and 32 of 34 relationships without orphans.
- **`join_path`** from `orders` to `addresses`: the direct step through `ship_to_id`, rule R5.

The same run found that a negation such as *"customers who have not placed any orders"* still gave a plain join and
that `amount_levels` said "about 1 times too large" where every header has one line; both are fixed in round n88 and
covered by unit tests only, not yet run live.

### 7 November 2026: `create_report` with visuals

Workspace `demo` (id `6c07e0a5-cea9-4749-846b-69dc30201a17`), synthetic data, after round n144 was deployed.

- **`create_report` from Claude.** Through the hosted connector, `create_report` created `shop_report_visuals` on
  `shop_model` with the page drawn from the model's measures (round n144): status Succeeded. The founder opened it in Power BI
  and every figure was right: 60 orders, 134 order lines and 40 `audit_log` rows on the cards; units by category (Tea,
  Accessories, Bikes); a table of products by units (59 at the top down to 24, total 324). This is the first time a page
  with visuals was created in Fabric.
- **`create_report` from Lovable.** The same way, Lovable created `shop_report_lovable` (id
  `832e3687-ac27-449f-8ded-696129dfeb91`) through the Krusgraph connector.
- **What the review found, fixed in round n151 and unit-tested only:** the titles were the measures' names ("Rows in
  audit_log", "Total quantity"), a log table had a card, the counts and units showed decimals ("59,00"), the column chart
  by month was not on the page and nothing took its place, and the page had no title, theme or slicers. Not run live
  since: the n151 page (plain titles, cards of business tables, the grid, whole-number formats, the Krusgraph theme, the
  page title and footnote, the date table's range from the data and its Year Month, the slicers, data labels and the
  table's total row). Existing reports in Fabric were not touched.
- **For the next run.** `create_semantic_model` on `demo_lh` (schema `shop`) as a new model, then `create_report` on
  it: check that the calendar's range is 2026 (`read_from_rows` in the answer), that Units shows 324 without decimals,
  that the month chart and both slicers are on the page, and that Fabric accepts the theme (the first definition with a
  `StaticResources` part sent to Fabric).

## 17-18 Nov 2026 LT1: SAP sample + CSN

The first run after the automatic deploy, through the hosted Krusgraph connector in Claude, against the workspace `demo`
and its lakehouse `demo_lh` (synthetic data only). The round was started for build `src-23bfb353c764af68` (as its brief
says); the run did not read `/healthz` itself. Times are UTC from the session clock, between calls, so they include the client.
Facts observed, nothing else.

**What was there.** `demo_lh` has the schemas `dbo` (18 tables), `gold` (3), `krusgraph` (1), `shop` (7) and `silver` (8).
The 17 synthetic SAP demo tables of round n32 (`sap_t001` … `sap_vbrp`, a few rows each) were already in `dbo` and were
reused; nothing was loaded. The n202 sample (`sap_sd`, `sap_mm`) is not in this lakehouse. `Files/krusgraph/csn/` does not
exist: the connector has no tool that writes to *Files*, so no CSN file was uploaded (see "For the maintainer"). Issue #55 also covers `verify_build` comparing a pipeline with the default schemas and the unrelated model in `next_steps`.

| # | Tool and inputs | What a user sees | Result |
| --- | --- | --- | --- |
| 1 | `list_workspaces`, `list_sources demo` | 4 workspaces; one source, `demo_lh`, and 8 GraphQL APIs | as expected |
| 2 | `list_tables demo_lh dbo` | 18 tables with types (17 `sap_*` and `sys_dq_metrics`) | as expected |
| 3 | `plan_backend demo_lh dbo` | 17 keys by the SAP pack, all 17 counted unique in the same call; 24 relationships plus 10 extended (VBFA, ADRC); `sys_dq_metrics` keyless; no `csn` block (no file, silent as documented) | as expected |
| 4 | `validate_plan` with `csn_path=Files/krusgraph/csn`, `max_items=200` (22:31:39, 45 s budget not used up) | "17 of 17 keys unique, 32 of 34 relationships hold without orphans"; `sap_vbap` → `sap_vbak` 1 of 6 rows point at nothing (the planted orphan); `sap_vbfa` → `sap_vbak` no rows with a value; three header amounts (VBAK.NETWR over VBAP, VBAP.NETWR over VBEP, VBRK.NETWR/MWSBK over VBRP "2 times too large"); `csn.lakehouse.not_read`: kind `missing`, "not found in the lakehouse" | as the n32 checklist (0.2, 0.3) expects. The OneLake read answered "missing", not a permission error, so the storage sign-in reached the lakehouse; whether a file is read and applied is not shown |
| 5 | `sample_rows sap_vbak`, `sap_kna1` (n=5) | 3 and 4 rows (all there are); `NAME1`, `STRAS`, `PSTLZ`, `ORT01`, `TELF1` of `sap_kna1` shown as `***`, each naming the SAP pack | as expected |
| 6 | `suggest_relationships demo_lh dbo` | 0 candidates; coverage names `sap_knvk.LIFNR` as an unlinked reference (no `LFA1` in the schema) | no CSN candidate to check, since no CSN was read |
| 7 | `sap_pack_draft demo_lh dbo` | 17 tables recognised, 34 pack relationships apply, 6 listed not applied (VBPA conditional), 27 pack tables missing | as expected |
| 8 | `create_silver_notebook sap_lt1_silver`, 17 tables, `silver_schema=sap_silver`: dry run, then create (22:34:18) | `result: Succeeded, mode created`; the notebook (53 290 characters) is too long for the answer and is left out | created. **Bug:** the text said the 17 keys "were not declared, given or counted in the rows" while the same answer's coverage said "17 with a counted key" (fixed in the LT1 pull request) |
| 9 | `create_gold_views sap_lt1_gold`, all 17 tables, dry run | error `bad_input`: only fact tables get a gold view; the hint says to check keys and confirmed, which is not the cause | refused; with the 4 fact tables (`sap_lips`, `sap_vbap`, `sap_vbpa`, `sap_vbrp`) the dry run and the create succeeded. Issue #55 |
| 10 | `create_semantic_model sap_lt1_model`, dry run | the model reads `silver.<table>` (41 combined key columns exist only in silver), whatever schema the silver notebook was given; the tool has no `silver_schema` | a model on `sap_silver` was not possible. Issue #54. The silver and gold notebooks were moved to `silver` by the next row |
| 11 | `create_pipeline sap_lt1_pipeline`, `silver_schema=silver`, `gold_schema=sap_gold`, dry run then create | silver and gold notebooks updated in place, `sap_lt1_pipeline_check` and the pipeline created; gold now has 5 views (`sap_vbrk` too); nothing run or scheduled | `status: Succeeded` for all four items |
| 12 | `create_semantic_model sap_lt1_model`, 17 tables, create | 17 tables, 24 relationships (13 active, 11 inactive), 18 measures; the four header amounts with `summarizeBy: none` and TREATAS measures | `Succeeded, mode created`; not refreshed (the silver tables it reads do not exist until the pipeline runs) |
| 13 | `create_report sap_lt1_report` on `sap_lt1_model`, dry run then create (22:36:34) | one page: 4 cards, a bar chart and a table by `sap_kna1[ADRNR]` (the customer name is personal data, so the address number was chosen as the category), a slicer; the column chart by month left out (no date table); `sap_vbap[Total NETWR]` left out as a header amount | `Succeeded, mode created` |
| 14 | `verify_build` for the model, the report and the pipeline | model: definition as the dry run; whether it was refreshed not read, HTTP 401 (the app lacks the Power BI permission Dataset.Read.All); report: 7 visuals as the dry run, 4 figures not checked (`Invalid object name 'silver.sap_lips'`, the pipeline has not run); pipeline: "never ran"; the three notebooks "differ" on 913, 399 and 970 lines | **Bug:** the first difference is in the first markdown cell (Fabric `# # Generated by Krusgraph …`, the dry run `#`), and the comparison was by position, so one line added or gone made every later line count as different. Fixed in the LT1 pull request (markdown cells skipped, lines counted by a diff); not re-run live |

**Not done in this run.** No CSN file in `Files/krusgraph/csn/`, so `declared by metadata (CSN)` was not seen live and the
CSN links were not counted against the rows in Fabric. The pipeline was not run (a run needs `run_once` with the person's
`confirm_jobs` after the dry run, and DataPipeline.Execute.All), so no silver table, gold view or refreshed figure exists;
nothing here shows the notebooks run in Fabric. No speed is claimed.

**Smaller observations, no change made.** The `next_steps` after `create_pipeline` proposed to verify `demo_lh_model_3`, an
older model in the workspace that this plan did not build (fixed in WB2: after a pipeline, a model counts only when its
description carries this plan's marker, which `create_semantic_model` now writes). In `sap_lt1_model` the link `sap_vbap` → `sap_vbak` is inactive
(it would close a cycle through `sap_vbrp`, `sap_vbrk` and `sap_kna1`). `validate_plan`'s check card gave three amount
checks the same id `amount:sap_vbap` (fixed in the LT1 pull request).

**Left in the workspace `demo`** (not deleted): the notebooks `sap_lt1_silver`, `sap_lt1_gold` and `sap_lt1_pipeline_check`,
the data pipeline `sap_lt1_pipeline`, the semantic model `sap_lt1_model` and the report `sap_lt1_report`.

**For the maintainer, about 10 minutes.**
1. In `demo_lh`, *Files*: create `krusgraph/csn` and upload `examples/sap_demo/csn/sap_demo_o2c.json`.
2. In Claude: *"Check the plan of demo_lh, schema dbo, against the data."* Expected: a `csn` block with 4 keys and 3 links
   (rule "CSN metadata", `provenance: "declared by metadata (CSN)"`), `sap_vbap` → `sap_vbak` still 1 orphan of 6.
3. *"Which columns look like references but are in no relationship?"* (`suggest_relationships`): note whether CSN links
   appear and are counted.
4. In Fabric: open `sap_lt1_pipeline` and Run. Then refresh `sap_lt1_model` once, open `sap_lt1_report`.
5. In Claude: *"Verify sap_lt1_model, sap_lt1_report and sap_lt1_pipeline."* With the LT1 fix deployed the notebooks
   should no longer differ on every line. Since WB2 (issues #54, #55) `verify_build` reads the schemas from the
   notebooks' parameter cells (`SILVER_SCHEMA`, `GOLD_SCHEMA`) and rebuilds the dry run with them, so a pipeline built
   with `sap_silver`/`sap_gold` is no longer "differs" for its schemas alone. The call:
   `verify_build(workspace="demo", source="demo_lh", schema="dbo",
   items={"pipeline": "sap_lt1_pipeline"})`, with the same `tables`, `keys` and `confirmed` the `create_pipeline` call
   had, if it had any. Expected: `sap_lt1_pipeline`, `sap_lt1_silver`, `sap_lt1_gold` and `sap_lt1_pipeline_check`
   verified; the pipeline's line says which schemas it compared with. `sap_lt1_model` was built reading `silver`: if the
   pipeline writes `sap_silver`, the model differs (rightly). `create_semantic_model` now reads the pipeline's
   `SILVER_SCHEMA` by itself (or `silver_schema=`); its dry run says where the schema came from (`summary.reads.schema_from`).

## 19-20 Nov 2026 AP3: analysis_plan

The first live run of the analysis pack of round AP2 (PR #86), through the hosted Krusgraph connector in Claude, against
the workspace `demo` and its lakehouse `demo_lh` (synthetic data only). Before the run: `docs/ANALYSIS-PLAN.md` is on
`main`, the Deploy runs after the AP2 merge and after the latest commit on `main` succeeded, and the connector lists
`analysis_plan` and `analysis_notebook_draft`. The run could not read `/healthz` itself (the session's network does not
reach krusgraph.com), so the build id was not compared by hand; Deploy's own health check compares it. Facts observed,
nothing else; no speed or accuracy is claimed.

**What was there.** The 17 synthetic SAP tables of LT1 in `dbo` were reused; nothing was loaded. `demo_lh` now also has
`sap_silver` (18 tables) and `sap_gold` (5). The 36-month demo of AP2 (`sap_demo36`) is not in the lakehouse: loading
it means importing a notebook in the Fabric portal (`docs/ANALYSIS-PLAN.md`, section 6), and the connector has no tool
for that.

| # | Tool and inputs | What a user sees | Result |
| --- | --- | --- | --- |
| 1 | `analysis_plan demo_lh dbo` (profile on, `max_items` 20) | "0 of 10 analyses ready (none), 0 partial, 10 missing; top: A1 Margin by customer and product (missing, score 0.0)". Each analysis has "Not recommended yet because: …": A1 no cost (VBRP.WAVWR, KONV/PRCD_ELEMENTS or ACDOCA); A2 and A9 no BSID/BSAD or ACDOCA; A3 "Only 2 materials sold; below 20 an ABC split is a list"; A4 "at least 12 months of history (1 now)"; A5 no LIKP.WADAT_IST; A6 no KONV/PRCD_ELEMENTS; A7 "Only 1 month(s) of billing documents history; forecasting needs at least 12 and about 24"; A8 "Only 0 customers with documents; RFM needs at least 50"; A10 not applicable (no G2/RE in `sap_vbrk.FKART`). `land_next`: BSID + BSAD or ACDOCA (unlocks A2, A9), more months of history (A4, A7), a cost (A1), the requested and goods issue dates (A5), conditions (A6). The dataset found is billing (`sap_vbrk` + `sap_vbrp`, joined on MANDT, VBELN by the SAP pack). Counts: billing 2 rows, 1 month, 1 document, 1 customer, 2 materials, 0 orphans on its three joins; orders `sap_vbap` → `sap_vbak` 1 orphan of 6 | as the AP2 golden for the small demo expects, except A8. **Bug:** `not_counted` says `per_customer: the count could not run (ProgrammingError)` for both datasets, and A8's "Only 0 customers" contradicts the totals' 1 customer. Cause: the per-customer statement named a column `top`, a reserved word in T-SQL that SQLite (the tests) accepts. Fixed in the AP3 pull request (the column renamed; a count that did not run is no longer read as zero) |
| 2 | `analysis_plan demo_lh sap_silver` | the same ranking and reasons; orders `sap_vbap` → `sap_vbak` 0 orphans of 5 (silver dropped the planted orphan item) | same per-customer `ProgrammingError` |
| 3 | `analysis_notebook_draft` A7, A8, A3 on `dbo` | refused, kind `bad_input`, with the analysis's missing line (for example "A7 is not ready on this data: Only 1 month(s) …") | as designed: no notebook for a missing analysis. **Bug:** the hint was "Check the keys and confirmed you passed …", which is not the cause; fixed in the AP3 pull request (the hint points at `analysis_plan` and `land_next`) |

**Not done in this run.** No phase-1 analysis is ready on this data, so no notebook was drafted, and none was created:
`analysis_notebook_draft` creates and runs nothing, and no Krusgraph tool creates an analysis notebook in a workspace.
Nothing was written to the workspace. The notebooks have still not run in Fabric.

**Left in the workspace `demo`:** nothing new. The LT1 items are unchanged.

**For the maintainer, about 15 minutes.**
1. After the AP3 fix is deployed, in Claude: *"Which SAP analyses does demo_lh, schema dbo, support?"* Expected: no
   `per_customer` in `not_counted`, and A8 "Only 1 customers with documents".
2. To see a ready analysis: load `sap_demo36` as in `docs/ANALYSIS-PLAN.md`, section 6 (import the notebook, run with
   `DRY_RUN = False`), then `analysis_plan` with `schema="sap_demo36"`. The unit tests expect A7, A8, A3 and A4 ready.
3. Then `analysis_notebook_draft` for A7, import its `notebook-content.py` in Fabric and run it.

## 26 Nov 2026 LV1: Start Krusgraph, create_ontology, verify_build and a new API from Claude

The founder's runs of 26 November 2026 in Claude (claude.ai, the custom connector at `https://krusgraph.com/mcp/connect`),
against the workspace `demo`, the lakehouse `demo_lh` and the schema `shop` (synthetic data only), through the build
deployed on 26 November 2026. Recorded by round LV1 from the founder's screenshots: what they show, nothing more. No
endpoint, workspace id or item id is written here.

| # | Tool and inputs | What a user sees | Result |
| --- | --- | --- | --- |
| 1 | Connector set-up in Claude: "+" → Plugins → Add → Add custom connector, named Krusgraph, URL `/mcp/connect` | Krusgraph's approval page "Allow Claude to use Krusgraph as you?", then Microsoft's consent screen with the app Krusgraph by Kruse Consulting AB and the verified-publisher badge | as expected |
| 2 | `start`: the Start Krusgraph card, steps 1 to 5, on `demo`, `demo_lh`, `shop` | step 2: "6 tables, 7 links, 1 needs you" and "13 of 13 checks hold"; step 3 asked "orders.ship_to_id → addresses", 60 of 60 found, and it was accepted; step 4: the dry run; step 5: the names `shop_pipeline`, `shop_model` and `shop_agent` confirmed, then "Yes, create … in Fabric" for each, with progress lines, ending in "Done. What next?" and "Open in Fabric" | as shown. The screenshots do not show each item's final state on its own. `shop_agent` is the first recorded live create of `create_data_agent`: created from the start card; not yet read back by `verify_build` |
| 3 | `create_ontology` `shop_ontology`, dry run | the name already existed (from 28 October 2026), so the card offered `shop_ontology_2` and no Create on the existing name | as designed |
| 4 | `create_ontology` `shop_ontology_2`, `dry_run=false` | Fabric was still working when the call returned: "Nothing needs to be sent again; check its status in a moment". *Check status* then read "shop_ontology_2 is in Fabric now: an ontology", and only read | created. In the Fabric portal `shop_ontology_2` showed 7 entity types and 7 relationship types (OrdersHasAddresses, AddressesHasCustomers, AuditLogHasCustomers, OrderItemsHasOrders, OrderItemsHasProducts, OrdersHasCustomers, ProductsHasCategories), and the graph view "7 of 7 entities \| 7 of 7 relationships" |
| 5 | `verify_build` from *Verify what was built* | it verified `shop_ontology` rather than `shop_ontology_2`; "passed", by rules, with no AI | passed, on the older item rather than the one just created: a known issue, being fixed in round SC1 |
| 6 | `verify_build`: *"verify shop_ontology_2"* | 7 entity types (5 with a key), 7 relationships and 14 data bindings, all matching, and its own graph item; "passed", by rules, with no AI | passed. The first recorded live run of `verify_build` that passed (LT1's of 17-18 November 2026 found a bug); Claude, the model, said it had not seen the create made with the card's button (a known issue for round SC1). Claude also read back the older `shop_ontology` on its own: 7 entity types (5 with a key), 7 relationships, 14 bindings, verified; both ontologies match the plan |
| 7 | `validate_plan` on `demo`, `demo_lh`, `shop` | 6 of 6 keys held, 7 of 7 links held, no orphans; 13 passed, 0 failed, 0 not checked | as expected (row 6) |
| 8 | `create_backend` `shop_api_2` from the `validate_plan` card ("Create an API for GraphQL (shop_api_2)", named so because `shop_api` exists), dry run | "Dry run of shop_api_2: nothing was created. It would be new."; 1 link accepted by decision; "It would add 7 tables and 14 relationship fields."; "The keys and links were not checked against the rows in this step."; "4 checks passed before the dry run." | as designed |
| 9 | `create_backend` `shop_api_2`: Create, then "Yes, create shop_api_2 in Fabric" | a progress line, then "✓ Created shop_api_2, an API for GraphQL, in Fabric.", the endpoint and "3 steps are left to do in the Fabric portal". Next steps on the card: Open in Fabric, Verify what was built, Refresh the model once, Create a data agent (experimental), A Rayfin App (preview), Add a drift monitor, Register it as a data product, dbt project draft. "Already built" listed `shop_pipeline` and `shop_overview` | created: the first live run of the `create_backend` new-item path |
| 10 | `verify_build` on `shop_api_2` alone, run by Claude itself | verified: 7 types and 14 relationships match a fresh dry run of the shop plan; 0 differ, 0 not checked | verified. `shop_api_2` is created and verified live; no query has been run against it yet |
| 11 | `verify_build` from the card's *Verify what was built*, right after `shop_api_2` was created (the whole data product) | "8 items: 6 verified, 2 differ, 0 not checked. Figures: 3 verified, 0 differ, 0 not checked." | the two items that differ are not identified in this run (not guessed here). The figures, 3 of 3 counted again from the rows, are the first live run of the figure part of `verify_build` |
| 12 | `verify_build` over the whole shop data product, run by the founder | **`shop_model_film`** (semantic model) differs: two relationships have swapped active and inactive, `addresses.customer_id → customers.customer_id` inactive in the plan and active in Fabric, `orders.ship_to_id → addresses.address_id` active in the plan and inactive in Fabric; never refreshed, fix offered: Refresh now, once; its figures still match the source rows (`audit_log` 40 rows, `order_items` 134, `orders` 60, total quantity 324, no doubled totals). **`shop_pipeline`** differs: its definition matches the plan (all 3 steps), but it has never been run, so the silver tables and gold views it writes do not exist yet; fix offered: run it once. **Verified:** `shop_model`, `shop_ontology`, `shop_ontology_2`, `shop_api`, `shop_api_2`, `demo_api`, `demo_lh_api`, and the notebooks `silver_shop`, `gold_shop` and `shop_pipeline_check`. **Not checked:** `shop_report`, because no item with that name exists in the workspace | `verify_build` has now returned verified, a real, unplanted differs at relationship level, and not checked with its reason, live. It looked for `shop_report`; the data product's report is named `shop_overview` (the card's "Already built" said so), so the report itself was not checked |
| 13 | `verify_build` on `shop_overview` (report) | 6 visuals; all three figures match the source rows: 324 units, 60 orders and 134 order lines, no doubled totals; bound to `shop_model`, not to `shop_model_film` | verified |
| 14 | *"Run shop_pipeline once"* (`create_pipeline`'s Run once, from the chat) | refused: the signed-in token lacks the delegated permission `DataPipeline.Execute.All` (Power BI Service); Krusgraph can create and update pipelines but not start them | only the dry run happened; nothing changed. A known limitation of the current app registration: running a pipeline from the chat needs `DataPipeline.Execute.All` and admin consent (the opt-in `pipeline_execute`, `docs/SCOPES.md`). The run of `pipeline_shop` on 7 November 2026 (section 2) was started in Fabric, not from the chat |

The runs as section 6 words them (`fabric_backend/tool_status.LATEST_LIVE` quotes the first):

- **`validate_plan`** on schema `shop`: 6 of 6 keys held, 7 of 7 links held, no orphans; 13 passed, 0 failed, 0 not checked.
- **`verify_build`** on `shop_ontology_2`: passed, by rules: 7 entity types (5 with a key), 7 relationships and 14 data bindings as the dry run.
- **`verify_build`** on `shop_api_2`: verified, 7 types and 14 relationships, 0 differ, 0 not checked; on the whole data product: 8 items, 6 verified, 2 differ, 0 not checked; figures 3 verified, 0 differ, 0 not checked.
- **`verify_build`** over the whole shop data product: `shop_model_film` differs (two relationships with active and inactive swapped), `shop_pipeline` differs (never run), 10 items verified, `shop_report` not checked (no item of that name).

**Not shown, so not claimed.** Each item's final state after step 5 (`shop_pipeline`, `shop_model`, `shop_agent`) on its
own; `shop_agent` has not been read back by `verify_build` on its own, and no question or query has used `shop_agent` or
`shop_api_2`. Which two items differed in row 11 is not recorded. `shop_pipeline` has never been run and
`shop_model_film` never refreshed (row 12); no fix offered there was applied in these rows, and running the pipeline
from the chat was refused (row 14). No speed is claimed.

**Known issues, for round SC1.** *Verify what was built* chose `shop_ontology` over the newer `shop_ontology_2`; the
model in the chat did not see the create made with the card's button. Also seen: the whole-product `verify_build` looked
for `shop_report` while the product's report is `shop_overview`.

**Left in the workspace `demo`** (not deleted): `shop_ontology_2`, `shop_api_2`, and whatever step 5 created of
`shop_pipeline`, `shop_model` and `shop_agent`.

## 29 Nov 2026 VF1: verify_build over a whole data product, with the verify card

The founder's run of 29 November 2026, about 12:15 CET, in Claude against the hosted service: the workspace `demo`, the
lakehouse `demo_lh`, the schema `shop` (synthetic data only). Recorded by round VF1 from the founder's report of the
answer: what it shows, nothing more. No endpoint, workspace id or item id is written here.

| # | Tool and inputs | What a user sees | Result |
| --- | --- | --- | --- |
| 1 | `start` | the workspaces listed; `demo_lh` found, with 7 schemas | as expected |
| 2 | `verify_build` with `items` {ontology: `shop_ontology_2`, api: `shop_api_2`, semantic_model: `shop_model_film`, pipeline: `shop_pipeline`, report: `shop_overview`} | "8 items: 3 verified, 4 differ, 1 not checked". **Verified:** `shop_overview` (report): 6 visuals, the figures Units = 324, Orders = 60 and Order lines = 134 counted again from the rows, no doubled total; `shop_ontology_2`: 7 entity types (5 with a key), 7 relationship types, 14 data bindings; `shop_api_2`: 7 types, 14 relationships. **Differ:** `shop_model_film`: its definition as the dry run, but never refreshed; `shop_pipeline`: never run; the notebooks `silver_shop` and `gold_shop`: built by an earlier version of Krusgraph (their plan id and comment lines differ). **Not checked:** `shop_pipeline_check`: the call's time budget ran out (the call took 47.4 s against a budget of 45 s) | the first live run of `verify_build` over a whole product of five kinds at once. The differences are real ones: a model never refreshed, a pipeline never run, two notebooks of an earlier version; none was planted |
| 3 | The verify card's data (round SC2) in the same answer | the `verify` block with the head "Some differ" and one plain `line` per item | present live: the first live record of the SC2 card's data. The picture itself in Claude is not recorded here |

**What round VF1 changed after this run** (unit-tested only, not yet run live): the card's sentence for the item not
checked read "Krusgraph for this item alone reads it" (a tool name swapped for the product's name) and now reads
"Check this item on its own to read it"; a notebook whose only differences are ones a version change writes (a comment,
the plan id, a parameter later versions add) keeps the state "differs" but is said apart: "Built by an earlier version
— update in place" with a neutral icon, counted apart in the summary ("2 built by an earlier version"), its differences
still under Show details; and verify_build reads the items' definitions side by side, each once per call (the pipeline's
definition and its check notebook were read three times, the item list three times), with the report compared last. The
time budget is still 45 s.

**Not tested live in this run, so not claimed.** The "from the card" note to Claude (round SC2: it needs a button press
in a card in Claude); `match_records` (off by default); the demo capacity on demand (round CA1: not yet switched on).
No fix offered was applied: `shop_model_film` is still not refreshed and `shop_pipeline` not run. No speed is claimed.

## Change by chat (LFD) live run

*Written by round LFD9, 25 November 2026. Not run yet.* For the maintainer, in the demo workspace `demo`, synthetic data
only. The script for the recording is [demo/CHANGE-BY-CHAT.md](demo/CHANGE-BY-CHAT.md); every step and number below is
what `krusgraph demo change` gives against an in-memory Fabric (`tests/test_lfd9_demo_e2e.py`). Nothing in rounds
LFD1–LFD9 has run against Fabric before this checklist. No workspace or tenant id is written here.

**1. Switch the setting on, for the demo only.** `propose_change` and `apply_change` exist only with
`KRUSGRAPH_CHANGES=1`; the card needs `KRUSGRAPH_MCP_APPS=1` as well. The hosted server is shared, so every signed-in
user sees the two tools while the setting is on: choose a quiet hour and switch it off right after. Note first
whether `KRUSGRAPH_MCP_APPS` is already on (`az containerapp show`), so step 7 puts it back as it was.

```bash
az containerapp update -n krusgraph -g rg-krusgraph --set-env-vars KRUSGRAPH_CHANGES=1 KRUSGRAPH_MCP_APPS=1
```

The tools are registered when the server starts, so wait for the new revision. Reconnect the connector in Claude and
check that it lists `propose_change` and `apply_change`. From reading `deploy/azure_containerapp.py` (not tried): a
deploy with `--update`, and the automatic deploy, keep a variable set by hand; a full run without `--update` drops
`KRUSGRAPH_CHANGES`, which is not among its operator settings.

**2. Load the samples.** There is no loader for `shop_lfd` or `sap_lfd` in a lakehouse: `seed.seed()` writes the
shop, the mill and the SAP samples, not these two. The minimal steps, written from `seed.py`'s own pattern and not run:
create a lakehouse `lfd_lh` with *Lakehouse schemas* in `demo`, attach a notebook to it
([Python 3.12 or later](USE-IN-A-NOTEBOOK.md#1-choose-the-notebook)), and run

```python
%pip install git+https://github.com/Krusmaster/fabric-backend
from decimal import Decimal
from fabric_backend import lfd_demo, sap_demo

spark.sql("CREATE SCHEMA IF NOT EXISTS shop_lfd")
shop = lfd_demo.shop_rows(True)
for name, ddl in lfd_demo.SHOP_SCHEMAS.items():
    spark.createDataFrame(shop[name], ddl).write.mode("overwrite").option("overwriteSchema", "true") \
        .saveAsTable(f"shop_lfd.{name}")

spark.sql("CREATE SCHEMA IF NOT EXISTS sap_lfd")
for name, (cols, kinds, rows) in lfd_demo.sap_tables().items():
    ddl = ", ".join(f"`{c}` {k.upper()}" for c, k in zip(cols, kinds))
    data = [tuple(Decimal(str(v)) if k.startswith("decimal") and v is not None else v for v, k in zip(r, kinds))
            for r in rows]
    spark.createDataFrame(data, ddl).write.mode("overwrite").option("overwriteSchema", "true") \
        .saveAsTable(f"sap_lfd.{sap_demo.PREFIX}{name.lower()}")
```

Expected: 7 tables in `shop_lfd` (12 customers, 66 orders, 146 order lines) and 17 in `sap_lfd` (3 rows in
`sap_vbrk`). A new lakehouse and the schema names `shop_lfd` and `sap_lfd` keep the items apart from the earlier
`shop` builds in `demo`: the items are found by name (`silver_<schema>`, `gold_<schema>`, `pipeline_<schema>_check`,
`pipeline_<schema>`, `<schema>_model`).

**3. Build first.** In Claude: *"Create the pipeline pipeline_shop_lfd for lfd_lh, schema shop_lfd. Dry run first."*,
then create it, run it once, and *"Create the semantic model shop_lfd_model for lfd_lh, schema shop_lfd."*, dry run,
then create. Create the pipeline first: the model's dry run should say it reads the silver tables of `pipeline_shop_lfd`
(`summary.reads`); a model made before the pipeline reads the source tables, and its report would not follow A2. Use exactly these two names; `apply_change` finds only the names the diff gives. Expected: `silver_shop_lfd`,
`gold_shop_lfd`, `pipeline_shop_lfd_check`, `pipeline_shop_lfd` and `shop_lfd_model` in `demo`.

**4. Run A2 to A6** as the script says. Fill in Result and Date.

| # | Step | Expected | Result | Date |
| --- | --- | --- | --- | --- |
| L1 | A2 *"Remove the test customers."* | two questions (the column `is_test`, then the 4 tables that point at customers), then the card: customers 12 → 10, addresses 19 → 17, orders 66 → 60, order lines 146 → 134, order amount 56 834.70 → 51 296.70 (−5 538.00); pipeline run needed | | |
| L2 | A2 Yes | `silver_shop_lfd` written, one run of `pipeline_shop_lfd`, one refresh; definition verified; numbers verified after the run: silver holds 10 customers, 60 orders, 134 lines | | |
| L2b | After L2's run, refresh `shop_lfd_model` (if L2 said "refresh not run") and open the report | the report shows 10 customers, 60 orders and an order amount of 51 296.70 | | |
| L3 | A3 *"Add region from addresses to orders."* | if the plan counted `orders.ship_to_id` (R5, 60 of 60): the card at once, `gold_shop_lfd` updated; otherwise the link question first, then the link applied (silver, check and gold notebooks and the model), then the column | | |
| L4 | A3 Yes | `gold_shop_lfd` written, one run, one refresh; `gold.orders` has `addresses_region`, 2 values, 60 rows; order amount 51 296.70 before and after the join | | |
| L5 | A4 *"Add a measure: order value per customer."* | `shop_lfd_model` only, 5 129.67 (4 736.23 on the source); no run | | |
| L6 | A4 Yes | the model written and refreshed once; no pipeline run; the measure is in the model, and the report shows 5 129.67 | | |
| L7 | A6 *"Undo removing the test customers."* | *Takes out the filter on customers.*; the undone change's numbers, 12 → 10, read back | | |
| L8 | A6 Yes | `silver_shop_lfd` written, one run, one refresh; silver holds 12 customers, 66 orders and 146 lines again; region and the measure stay; after the refresh the report shows 12 customers and 4 736.23 | | |
| L9 | B on `sap_lfd` (build as in step 3 with `pipeline_sap_lfd` and `sap_lfd_model`), *"Leave out cancelled billing documents and their cancellations."* | `sap_vbrk` 3 → 1, `sap_vbrp` 4 → 2, `sap_vbrk.NETWR` 600.00 → 400.00; `sap_vbak` 4 rows and 950.00 untouched; Yes writes `silver_sap_lfd`, runs, refreshes | | |

**5. The points not verified yet** (docs/CHANGES.md). Note what happens at each:

- **The real updateDefinition.** The fake Fabric takes any definition. Fabric may answer 202 and finish later, or
  refuse a part. After each Yes, open the item in Fabric and check the change is there (the filter step in the silver
  notebook, `addresses_region` in the gold notebook, the measure in the model). `verify_build` reads them back too.
- **The 30-second run wait.** `apply_change` reads the run for 30 seconds. A Fabric pipeline run takes longer, so
  expect "numbers not checked" and "refresh not run" on L2, L4 and L8. Then refresh the model by hand after the run, or
  call `apply_change` again with the same list (it writes nothing the second time) or `verify_build`.
- **Refresh and Direct Lake framing after a new gold column.** After L4, check that `addresses_region` reaches the
  gold view, and that a refresh (framing) of the model shows the silver tables' new rows. The model that
  `create_semantic_model` builds over the pipeline reads the silver tables (round LFD9b), so it shows the filter but not
  the new column, which is in the gold views only.
- **Items under other names.** Items built under other names, by the Model editor (a model on gold), or in another
  lakehouse are not written: `apply_change` answers `not_built` or `items_differ` and writes nothing. Note it if a
  step answers that instead of writing. Do not try it on the earlier `shop` builds in `demo`: those items carry
  Krusgraph's marker and could be written.

**6. What to record.** The Claude window at 390 px and at desktop width, light and dark: each card closed, then the
Numbers fold open; the Yes answer for L2, L4, L6 and L8; one Fabric screen of the silver notebook's filter step.
Cut at each pipeline run (A2, A3, A6). Write down the build id from `/healthz`, the date, and every row above.

**7. Switch it off.**

```bash
az containerapp update -n krusgraph -g rg-krusgraph --remove-env-vars KRUSGRAPH_CHANGES
```

Remove `KRUSGRAPH_MCP_APPS` the same way only if it was off before the demo (note it in step 1). Check that the
connector lists neither `propose_change` nor `apply_change` (16 tools by default). The items in `lfd_lh` and `demo`
stay; nothing deletes them.

## match_records live run

*Written by round MR1, 9 December 2026. Not run yet.* The checklist is its own file,
[LIVE-TEST-MATCH-RECORDS.md](LIVE-TEST-MATCH-RECORDS.md): two lakehouses `crm_lh` and `erp_lh` in one test workspace
loaded with the synthetic customers of `seed.RECORDS`, the switch `KRUSGRAPH_MATCH_RECORDS` on through
`deploy/krusgraph.json`, the calls with three-part names, the expected count per bucket, the cross-workspace refusal
and the OneLake shortcut. Its result is recorded here, in a section of its own, once it has run.

## Keep it running and fresh (OPS1, 22 December 2026)

After a build of `pipeline_shop` and `shop_model` on `demo_lh`, schema `shop` (from `/app`, or the editor inside Fabric;
[OPERATIONS-KEEP-FRESH.md](OPERATIONS-KEEP-FRESH.md)). None of these calls has been sent to a workspace yet.

| # | Step | Expected | Result | Date |
| --- | --- | --- | --- | --- |
| K1 | The dry run after the build | the block *Keep it running and fresh*: "Run pipeline_shop every day at 06:00 (Europe/Stockholm time), starting …"; a missing permission named as consent | | |
| K2 | `keep-fresh` op `schedule`, dry run, then with its `confirm` | one schedule in the pipeline's Schedule pane, Daily 06:00 W. Europe; the pipeline's description carries `[Krusgraph schedule <id>]` | | |
| K3 | op `status` | "Krusgraph's schedule runs it every day at 06:00 …"; a schedule added by hand in Fabric listed as someone else's | | |
| K4 | op `pause` on Krusgraph's schedule, then on the hand-made one | Krusgraph's shows Off in Fabric with the same times; the hand-made one answers `not_ours` and is unchanged | | |
| K5 | op `remove` on Krusgraph's schedule | gone from the Schedule pane; the marker gone from the description; the pipeline unchanged | | |
| K6 | Run the pipeline once; op `refresh` while it runs, then after it succeeded | waiting; then a dry run that would refresh; with `confirm` a refresh in the model's refresh history | | |
| K7 | Break the check (a key that fails), run, op `refresh` | skipped: "… So shop_model was not refreshed" | | |
| K8 | op `status` after the refresh | "All N table(s) of shop_model are read in Direct Lake …"; does `EVALUATE TABLETRAITS()` answer through Execute Queries, and what are the exact `[DirectLakeFallbackInfo]` values (record them for `keep_fresh.FALLBACK`)? | | |
| K9 | A model on a SQL view (`create_views`), op `status` | the view's table falls back, "because the table is a SQL view" | | |
| K10 | The editor's Semantic model refresh step added by hand; `getDefinition` of the pipeline | record the activity's JSON shape (type `PBISemanticModelRefresh`) for a later round; Krusgraph writes none today | | |
| K11 | `verify_build` from Claude on `shop_model` | the model's line has the Direct Lake note | | |

## Server start with the production switches (DEPLOY2, 24 December 2026)

`tests/test_deploy2_start.py` starts the server with `KRUSGRAPH_MCP_APPS=1` and the other production switches, with dummy values. Not run in Azure: the next automatic deploy is the live check (its `/healthz` should report the new build), and `/mcp/read`'s initialize from a real MCP client has not been read.

## The commit on /healthz (HEALTH1, 24 December 2026)

`tests/test_health1_commit.py` covers the server's answer, the Dockerfile's build argument and the argument the deploy script gives `az acr build`, with a fake `az`. Not run in Azure: no image has been built with `--build-arg KRUSGRAPH_COMMIT=…` in the registry, so that `curl -s https://krusgraph.com/healthz` shows `"commit"` equal to the deployed commit, and that `"build"` is still the tag `--update` printed, is to be read after the next deploy.

## The docs pages per built item (ITEMS1, 24 December 2026)

Docs only: the pages under `/docs/items` call nothing in Fabric, so there is nothing of theirs to run live. What they say about Fabric's limits and preview status was read on Microsoft Learn on 24 December 2026 and not tried in a tenant; what they say each creating tool does was read from the code and its tests, and is as far tested live as the lines for that tool above. Not run by us at all: dbt on the drafted project, publishing a drafted semantic view, and the Databricks and Snowflake drafts the pages name as alternatives.

## The docs page "When you do not need Krusgraph" (NOTNEED1, 24 December 2026)

Docs only: the page at `/docs/concepts/when-you-do-not-need-krusgraph` calls nothing in Fabric. The alternatives it names (a model generated into an ontology, declared keys in a warehouse, Copilot in Fabric and Power BI, semantic link, Microsoft's MCP servers) are linked to Microsoft Learn as read on 24 December 2026 and none of them was run by us in a tenant, alone or next to Krusgraph.

## The docs page "A worked example" (CASE1, 24 December 2026)

Docs only: the page at `/docs/concepts/worked-example` calls nothing in Fabric and changes no tool's answer. Its figures are the code's answers on the synthetic shop of `fabric_backend/seed.py`, with the SQL run on SQLite (`tests/test_case1_worked_example.py` recomputes them). Not run in Fabric for this page: `plan_backend`, `validate_plan` and the dry run of `create_semantic_model` on a lakehouse seeded with the same rows, so whether a SQL analytics endpoint gives the same counts, the same R5 link for `orders.ship_to_id` and the same dry-run summary (6 active relationships, 1 inactive, 14 definition files) has not been compared.

## The docs page "A worked example on SAP tables" (CASE2, 25 December 2026)

Docs only: the page at `/docs/concepts/sap-worked-example` calls nothing in Fabric and changes no tool's answer. Its figures are the code's answers on the synthetic SAP-shaped tables of `fabric_backend/sap_demo.py`, with the SQL run on SQLite (`tests/test_case2_sap_worked_example.py` recomputes them). Not run in Fabric for this page: `plan_backend`, `sap_pack_draft` and `validate_plan` on a lakehouse loaded with the same rows, and the page's four SQL statements on a SQL analytics endpoint. Not run on an SAP system or an SAP extract: the sample's rows are written from the pack, so the page shows how the tools answer on SAP-shaped tables, not that the pack is right about SAP.

## Two tables that only meet in a third, and the docs page about the Power BI error (MEET1, 29 December 2026)

Tested locally only; Not yet tried live. The warning of `validate_plan` with `query` (and of Agent Guard) for two tables that only meet in a shared parent reads the text of the query and the plan. It was held against answers of SQLite on invented rows (`tests/test_meet1_meet_in_parent.py`). Not run: the same query through a SQL analytics endpoint, a data agent created with Agent Guard's new reading, and `compare_semantic_model` on a published model with a relationship that filters both ways and shares its dimension. The page `/docs/answers/cant-determine-relationships` calls nothing in Fabric; its SQL and its figure are recomputed in `tests/test_meet1_docs_page.py`. Not opened in Power BI: the error itself on the page's three tables, the visual after a many-to-many relationship (220 and 150 over 220), the visual with a plain sum on every channel, and the `CROSSFILTER` measure. Those are stated from the rules on Microsoft Learn as read on 29 December 2026. Two pages of Learn differ on relating two such tables directly many-to-many; the page quotes both.

## Three docs pages from users' questions (DOCS3, 25 December 2026)

Docs only: the pages at `/docs/answers/bridge-table-many-to-many`, `/docs/answers/merge-gives-duplicates` and `/docs/answers/total-is-not-the-sum-of-the-rows` call nothing in Fabric and change no tool's answer. Their figures are the answers of the SQL on each page and of the code on the synthetic shop of `fabric_backend/seed.py` (and, for one key that is not unique, `fabric_backend/shop_faults.py`), run on SQLite (`tests/test_docs3_forum_pages.py` recomputes them). Not run in Fabric, Power BI or Power Query for these pages: the same SQL on a SQL analytics endpoint, a merge in Power Query on the same rows, a Direct Lake model with a bridge table and a filter in both directions, and the visual in which every category row would show all 60 orders (stated from Learn's rule for filter direction, and said on the page not to have been run). What the pages say about Power BI, Power Query and Direct Lake is from Microsoft Learn as read on 25 December 2026.

## Databricks

For a trial workspace of your own (Databricks Free Edition or a trial account), from the **local** stdio server with
`KRUSGRAPH_PLATFORM=databricks` (set-up in [DATABRICKS.md](DATABRICKS.md)); the hosted server reads Fabric only. Every
row is Draft only until it has passed here. Synthetic data only: the seed below, no customer data.

**Preparation, in a Python notebook of the workspace** (serverless compute; the catalog `workspace` is Free Edition's
default per community posts, use the one your workspace has):

```python
%pip install git+https://github.com/Krusmaster/fabric-backend
from fabric_backend.seed import SCHEMAS, rows
spark.sql("CREATE SCHEMA IF NOT EXISTS workspace.shop")
for name, data in rows().items():
    spark.createDataFrame(data, SCHEMAS[name]).write.mode("overwrite").saveAsTable(f"workspace.shop.{name}")
```

Rights for the signed-in user: CAN USE on the SQL warehouse; USE CATALOG, USE SCHEMA, SELECT; CREATE SCHEMA on the
catalog and ownership of the `shop` tables (you created them) for rows D9–D12. For D15: read access to
`system.access`.

| # | Tool | Question in Claude | Expected | Result | Date |
| --- | --- | --- | --- | --- | --- |
| D1 | `list_tables` | *"Which tables and columns are in schema shop?"* | the 7 tables, types as `int`, `string`, `date`, `double`, `timestamp` | | |
| D2 | `plan_backend` | *"Plan schema shop."* | 7 tables, 6 with keys, 6 relationships; `order_items` keyed `order_id + line_no` (K5); the same as row 4 on Fabric | | |
| D3 | `validate_plan` | *"Check the plan against the data."* | 6 of 6 keys unique, 6 of 6 relationships hold; the counting SQL uses backticks and `COUNT` | | |
| D4 | `sample_rows` | *"Show five rows of customers."* | 5 rows (`LIMIT 5`), `name` masked (P1) | | |
| D5 | `join_path` | *"How do customers and categories connect?"* | 4 hops, R1, and Databricks SQL with `workspace`.`shop`.… and `LIMIT 100` | | |
| D6 | `suggest_relationships` | *"Which columns look like references but are in no relationship?"* | `orders.ship_to_id → addresses.address_id` with inclusion 1.0 | | |
| D7 | `databricks_constraints_draft` | *"Draft the constraints for schema shop, checked against the data."* | 6 primary keys and 6 foreign keys, each `RELY`, or the keys left out with the reason "may hold NULLs" (the seed's columns are nullable) | | |
| D8 | `databricks_constraints_draft` with `set_not_null=true` | *"The same, and add NOT NULL where the data allows it."* | `ALTER COLUMN … SET NOT NULL` before each primary key | | |
| D9 | `create_databricks_constraints` | *"Add those constraints. Dry run first, then for real with set_not_null."* | dry run: the statements; then `result: Succeeded`; `DESCRIBE TABLE EXTENDED workspace.shop.orders` shows the constraints | | |
| D10 | `plan_backend` again | *"Plan schema shop again."* | keys K0 and relationships R0 (declared now) | | |
| D11 | `create_views` | *"Create the views for schema shop. Dry run first, then create."* | `workspace.krusgraph.vw_order_items` and `vw_orders`; `SELECT * FROM workspace.krusgraph.vw_orders LIMIT 5` works | | |
| D12 | `create_databricks_pipeline` | *"Create the pipeline shop_layers for schema shop, order_by orders: order_date. Dry run first."* | dry run: two notebooks; then the pipeline in Jobs & Pipelines; start it by hand: `workspace.silver.*`, `workspace.silver.krusgraph_quarantine` (empty on the clean seed), `workspace.gold.order_items` | | |
| D13 | `databricks_metric_view_draft` | *"Draft metric views for schema shop."* | `order_items_metrics` with `Rows in order_items` and `Total quantity`; run its SQL and `SELECT MEASURE(\`Total quantity\`) FROM workspace.krusgraph.order_items_metrics` | | |
| D14 | `export_databricks_bundle` | *"Export a bundle for schema shop."* | 9 files; in a folder with them, `databricks bundle validate -t dev` passes (set the host first) | | |
| D15 | `databricks_lineage` | first in SQL: `DESCRIBE system.access.table_lineage`; then *"What reads from schema shop?"* | the columns used (`source_table_full_name`, `target_table_full_name`, `entity_type`, `entity_id`, `event_time`, `event_date`) exist; after D12 the pipeline's reads and writes | | |
| D16 | a Fabric-only tool | *"Draft a Power BI semantic model for schema shop."* | `kind: unsupported`, pointing to `databricks_metric_view_draft` | | |
| D17 | `databricks_metric_view_draft` with `validate=true` | *"Draft metric views for schema shop, checked against the data."* | `fields:` (not `dimensions:`); `rely: {at_most_one_match: true}` on the `orders` and `products` joins of `order_items_metrics` and on no join whose counts fail; the view is created on Databricks Runtime 18.1 or a current SQL warehouse (DBXDRIFT1, 26 December 2026; unit-tested only, not run in a Databricks workspace) | | |

A row that passes moves that tool's status in [DATABRICKS.md](DATABRICKS.md) from Draft only to Experimental (the
local server against a real workspace); nothing on the site changes before that.

## LIVE-A: the parts that are built but have never run live (prepared 22 December 2026)

Five parts are unit-tested with Fabric faked and have never run against a workspace: `cost_sweep` (rules R1 to R7) and
`sweep_apply` (a schedule off, its receipt, back on), behind `KRUSGRAPH_SWEEP` and `KRUSGRAPH_SWEEP_APPLY`; the
caretaker (the "Since last time" report in /app); the drift monitor (`create_drift_monitor`'s notebook and pipeline);
and retire on the data product page in Fabric (`product_life.py`: soft, and the soft delete of what Krusgraph built). `tools/live_a.py`
runs each of them once, as the engine's own functions, against one demo workspace, with the maintainer's own sign-in
on his own machine. No agent runs it. **Status: prepared; not run yet.**

What the harness does and refuses:

- Read-only and dry runs by default. A write runs only when `--write` names its step, and only after you type the
  words it shows. Each write has its undo, which the harness runs right after and checks by reading Fabric back:
  `apply` switches the schedule off and back on from its receipt; `retire-soft` reads each schedule Krusgraph made,
  removes it, then creates it again from what it read; `retire-delete` soft-deletes one item (never `hardDelete`) and
  recovers it with Recoverable Items - Recover Item.
- Every request goes through one guard: only the workspace named with `--workspace` (the workspace list is read once to
  find it by name), only Fabric, Power BI, OneLake and the Microsoft sign-in, and no change but the one request a
  confirmed step announced.
- It deletes only an item that is in the Krusgraph Model item's `outputs.json`, is a type Krusgraph makes, is not where data
  lives (lakehouse, warehouse, SQL database, mirrored database and the others in `product_life.NEVER`) and whose
  description in Fabric carries Krusgraph's plan marker (`[Krusgraph plan …]`). `product_life.retire` applies the
  same rule since this round: an item without the marker is skipped and named "not built by Krusgraph (no plan
  marker), left as it is" in the dry run and the answer. It never deletes data.
- Writes `report.md` (paste it back), one JSON receipt per write and `calls.json` (method, address and status of every
  request; never a token or a body) to the `--out` folder. Nothing is sent anywhere else.

### Prerequisites

1. The demo capacity is running (`docs/DEMO-CAPACITY-ON-DEMAND.md`); pause it afterwards.
2. In the demo workspace, with the synthetic data of `fabric_backend/seed.py`:
   - a test data product built from a Krusgraph Model item, with its pipeline and the schedule Create made (Schedule ticked);
   - the planted findings for `cost_sweep`: a notebook on an hourly schedule that writes to a lakehouse nothing else
     reads (R3), a semantic model with a scheduled refresh and no report bound to it (R2), an item named like a copy,
     for example `shop_silver_copy` (R7);
   - the drift monitor: `create_drift_monitor` with `dry_run=false` from Claude (a new one; it carries the plan marker,
     one made before 22 December 2026 does not and retire leaves it alone), its pipeline run once by hand (the
     first run saves the baseline), and, for one night, its schedule (Fabric's Schedule pane, or `schedule=true` with
     the opt-in permission);
   - for the caretaker, one deliberately broken run: rename a column the silver notebook reads, then run the pipeline.
3. A checkout of this repository with `pip install -e .`, the Azure CLI signed in to the demo tenant
   (`az login --tenant <tenant>`), and for the caretaker's SQL sections the ODBC Driver 18 for SQL Server.
4. Scopes. The harness signs in with **your** token (`--token-source az`, the default; `env` reads
   `KRUSGRAPH_LIVE_TOKEN_FABRIC`, `KRUSGRAPH_LIVE_TOKEN_POWERBI`, `KRUSGRAPH_LIVE_TOKEN_SQL` and
   `KRUSGRAPH_LIVE_TOKEN_ONELAKE`; `msal` signs in with a public client of your own,
   untested). The report's first table decodes what that token carries next to what each part needs. A call that works
   there can still be refused in the product: the last column of the table below says what the product's own Entra app
   has today. For the live run, the scopes the parts need beyond today's apps are:
   - `Dataset.ReadWrite.All` (Power BI Service, delegated): `sweep_apply` on a model's scheduled refresh (and being its
     owner), the caretaker's "Refresh the model once";
   - `Item.Execute.All` (Fabric, delegated): `sweep_apply` on a notebook's schedule (the generic route takes no narrower
     scope);
   - `DataPipeline.Execute.All` (opt-in, `pipeline_execute`): `sweep_apply` on a pipeline's schedule, the caretaker's
     "Run the pipeline once", `create_drift_monitor` with `schedule=true`, and re-creating a schedule (retire-soft's undo);
   - Azure Storage `user_impersonation` on the hosted app (R2's unused-objects lists in OneLake): the Fabric item's app
     has it, the hosted app does not.

### Commands

```text
python3 tools/live_a.py --workspace demo --out live-a-read                       # 1. every read step, nothing written
python3 tools/live_a.py --workspace demo --steps sweep --write apply \
    --target <item id>/<schedule id> --pause --out live-a-apply                  # 2. one schedule off and back on
python3 tools/live_a.py --workspace demo --steps retire --write retire-soft \
    --model "<Model item>" --out live-a-soft                                 # 3. retire soft, then the schedules back
python3 tools/live_a.py --workspace demo --steps retire --write retire-delete \
    --model "<Model item>" --item <item id> --pause --out live-a-delete       # 4. one item deleted, then recovered
python3 tools/live_a.py --workspace demo --steps care,monitor --out live-a-night # 5. after the broken run and one night
```

The `--target` ids come from the `switch_off` column of step 1's cost_sweep table (`<model id>/refresh` for a model's
scheduled refresh). For step 4 pick a report or a notebook of the test data product, not the pipeline its schedule hangs
on. `--pause` waits for Enter between a write and its undo, to look at it in Fabric.

### Expected results

| Step | Expected | Result | Date |
| --- | --- | --- | --- |
| Token and scopes | The table shows every call; "Your token lacks" lists nothing, or only what the founder chose not to consent | | |
| cost_sweep (read-only) | PASS: the three planted findings ranked, no "Not read" line, "the same ids" on both schedule routes of every pipeline | | |
| sweep_apply: off, receipt, back on | PASS: switched off and read back as expected, then switched back on equal to the receipt; two receipts | | |
| Caretaker report (read-only) | The test data product found; Pipeline runs says failed with Fabric's message; Update the build in place proposed first | | |
| Drift monitor (read-only) | PASS: the manual run Completed, then one Scheduled run Completed the next night | | |
| Retire (read-only) | Status rows read; the delete dry run lists the product's items, each with the marker; an item without it and the lakehouse refused | | |
| Retire soft | PASS: the schedule Krusgraph made removed, created again with the same configuration (a new id) | | |
| Retire delete | PASS: deleted (not listed), recovered, listed again with the same id | | |

### Reading the report

The top table has one line per step: PASS (what Expected says), FAIL (a write or its undo did not end as expected, or the
two schedule routes name different schedules), CHECK (something was not read; the lines say what), SKIPPED (not
confirmed, or nothing to do), ERROR (the step stopped; the line has the exception) and INFO. Each step's section has the
engine's own words. "Requests the harness refused" lists every request the guard stopped: any line there that is not
one you expected is a finding. "Changes sent" lists every write with its HTTP status: after a full run, each change has
its undo next to it. A switched-on schedule whose start time is in the past may start a run at once (Fabric documents
that for a new schedule); a re-created schedule (retire-soft's undo) gets a new id, so the Model item's
`outputs.json` still names the old one until the next Create.

### The calls and scopes per part

Read from the code on 22 December 2026; the Learn page names are Microsoft's own. "hosted" is the Entra app of the MCP
server and /app (`fabric_backend/access.py`), "fabric item" the app the Model item in Fabric signs in through
(`fabric_backend/admin_steps.py`). `tools/live_a.py` holds the same table (`CALLS`) and prints it with your token's
column.

| Part | Call | Learn page | Needs (delegated) | Writes | Signs in through | That app has it today |
| --- | --- | --- | --- | --- | --- | --- |
| cost_sweep | `GET /v1/workspaces` | Workspaces - List Workspaces (Core) | (Workspace.Read.All or Workspace.ReadWrite.All) | no | hosted | yes |
| cost_sweep | `GET /v1/workspaces/{ws}/items` | Items - List Items (Core) | (Workspace.Read.All or Workspace.ReadWrite.All) | no | hosted | yes |
| cost_sweep | `GET /v1/workspaces/{ws}/items/{id}/jobs/{Pipeline|RunNotebook}/schedules` | Job Scheduler - List Item Schedules (Core) | (Item.Read.All or Item.ReadWrite.All) | no | hosted | yes |
| cost_sweep | `GET /v1/workspaces/{ws}/items/{id}/jobs/instances` | Job Scheduler - List Item Job Instances (Core) | (Item.Read.All or Item.ReadWrite.All) | no | hosted | yes |
| cost_sweep | `POST /v1/workspaces/{ws}/{notebooks|dataPipelines|semanticModels|reports|dataAgents|items}/{id}/getDefinition` | Items - Get Item Definition (Core), and the item type's own | Item.ReadWrite.All | no | hosted | yes |
| cost_sweep | `GET /v1/operations/{op}, /v1/operations/{op}/result` | Long Running Operations - Get Operation State / Result (Core) | none named | no | hosted | yes |
| cost_sweep | `GET /v1/workspaces/{ws}/kqlDatabases` | Items - List KQL Databases (KQLDatabase) | (Workspace.Read.All or Workspace.ReadWrite.All) | no | hosted | yes |
| cost_sweep | `GET Power BI /groups/{ws}/datasets/{id}/refreshSchedule` | Datasets - Get Refresh Schedule In Group (Power BI) | (Dataset.Read.All or Dataset.ReadWrite.All) | no | hosted | yes |
| cost_sweep | `GET Power BI /groups/{ws}/datasets/{id}/refreshes?$top=100` | Datasets - Get Refresh History In Group (Power BI) | (Dataset.Read.All or Dataset.ReadWrite.All) | no | hosted | yes |
| cost_sweep | `SQL queryinsights.exec_requests_history (with source=, and R1/C1 in the workspace pass)` | Query insights in Fabric Data Warehousing | user_impersonation (Azure SQL Database) | no | hosted | yes |
| cost_sweep | `GET OneLake DFS Files/krusgraph/unused/ (R2 class B)` | OneLake access with ADLS Gen2 APIs | user_impersonation (Azure Storage) | no | hosted | no (only the Fabric item's app has Azure Storage) |
| sweep_apply | `GET /v1/workspaces/{ws}/dataPipelines/{id}/jobs/execute/schedules/{sid}` | Background Jobs - Get Execute Schedule (DataPipeline) | (DataPipeline.Read.All or DataPipeline.ReadWrite.All or Item.Read.All or Item.ReadWrite.All) | no | hosted | yes |
| sweep_apply | `PATCH /v1/workspaces/{ws}/dataPipelines/{id}/jobs/execute/schedules/{sid}` | Background Jobs - Update Execute Schedule (DataPipeline) | (DataPipeline.Execute.All or Item.Execute.All) and (DataPipeline.ReadWrite.All or Item.ReadWrite.All) | yes | hosted | optional, off unless consented |
| sweep_apply | `GET /v1/workspaces/{ws}/items/{id}/jobs/RunNotebook/schedules/{sid}` | Job Scheduler - Get Item Schedule (Core) | (Item.Read.All or Item.ReadWrite.All) | no | hosted | yes |
| sweep_apply | `PATCH /v1/workspaces/{ws}/items/{id}/jobs/RunNotebook/schedules/{sid}` | Job Scheduler - Update Item Schedule (Core) | Item.Execute.All and Item.ReadWrite.All | yes | hosted | no |
| sweep_apply | `GET Power BI /groups/{ws}/datasets/{id}/refreshSchedule` | Datasets - Get Refresh Schedule In Group (Power BI) | (Dataset.Read.All or Dataset.ReadWrite.All) | no | hosted | yes |
| sweep_apply | `PATCH Power BI /groups/{ws}/datasets/{id}/refreshSchedule` | Datasets - Update Refresh Schedule In Group (Power BI); the model's owner | Dataset.ReadWrite.All | yes | hosted | no |
| caretaker | `GET /v1/workspaces, /v1/workspaces/{ws}/items` | Workspaces - List Workspaces; Items - List Items (Core) | (Workspace.Read.All or Workspace.ReadWrite.All) | no | hosted | yes |
| caretaker | `POST /v1/workspaces/{ws}/items/{model}/getDefinition (outputs.json, source.json, review.json)` | Items - Get Item Definition (Core) | Item.ReadWrite.All | no | hosted | yes |
| caretaker | `GET /v1/workspaces/{ws}/items/{id}/jobs/instances` | Job Scheduler - List Item Job Instances (Core) | (Item.Read.All or Item.ReadWrite.All) | no | hosted | yes |
| caretaker | `POST /v1/workspaces/{ws}/datapipelines/pipelineruns/{run}/queryactivityruns` | REST API capabilities for pipelines, Query activity runs (Data Factory) | none named | no | hosted | yes |
| caretaker | `SQL health table, INFORMATION_SCHEMA, the plan's counts (health, drift, re-check, verify)` | SQL analytics endpoint | user_impersonation (Azure SQL Database) | no | hosted | yes |
| caretaker | `GET/POST Power BI /groups/{ws}/datasets/{id}/refreshes?$top=1, /executeQueries (verify)` | Datasets - Get Refresh History In Group; Execute Queries In Group (Power BI) | (Dataset.Read.All or Dataset.ReadWrite.All) | no | hosted | yes |
| caretaker | `POST /v1/workspaces/{ws}/items/{pipeline}/jobs/Pipeline/instances (Run the pipeline once)` | Job Scheduler - Run On Demand Item Job (Core) | (DataPipeline.Execute.All or Item.Execute.All) | yes | hosted | optional, off unless consented |
| caretaker | `POST Power BI /groups/{ws}/datasets/{id}/refreshes (Refresh the model once)` | Datasets - Refresh Dataset In Group (Power BI) | Dataset.ReadWrite.All | yes | hosted | no |
| drift_monitor | `POST /v1/workspaces/{ws}/notebooks, .../notebooks/{id}/updateDefinition` | Items - Create Notebook; Update Notebook Definition (Notebook) | (Notebook.ReadWrite.All or Item.ReadWrite.All) | yes | hosted | yes |
| drift_monitor | `POST /v1/workspaces/{ws}/dataPipelines, .../dataPipelines/{id}/updateDefinition` | Items - Create Data Pipeline; Update Data Pipeline Definition (DataPipeline) | (DataPipeline.ReadWrite.All or Item.ReadWrite.All) | yes | hosted | yes |
| drift_monitor | `GET /v1/workspaces/{ws}/dataPipelines/{id}/jobs/execute/schedules (schedule=true)` | Background Jobs - List Execute Schedules (DataPipeline) | (DataPipeline.Read.All or DataPipeline.ReadWrite.All or Item.Read.All or Item.ReadWrite.All) | no | hosted | yes |
| drift_monitor | `POST /v1/workspaces/{ws}/dataPipelines/{id}/jobs/execute/schedules (schedule=true)` | Background Jobs - Schedule Execute (DataPipeline) | (DataPipeline.Execute.All or Item.Execute.All) and (DataPipeline.ReadWrite.All or Item.ReadWrite.All) | yes | hosted | optional, off unless consented |
| drift_monitor | `GET in the notebook, each night: /v1/workspaces/{ws}/items, getDefinition of APIs for GraphQL` | Items - List Items; Get Item Definition (Core); notebookutils getToken('pbi') | none named | no | the identity that runs the notebook | n/a |
| retire | `GET /v1/workspaces/{ws}/items` | Items - List Items (Core) | (Workspace.Read.All or Workspace.ReadWrite.All) | no | fabric item | yes |
| retire | `GET /v1/workspaces/{ws}/roleAssignments` | Workspaces - List Workspace Role Assignments (Core) | (Workspace.Read.All or Workspace.ReadWrite.All) | no | fabric item | yes |
| retire | `POST /v1/workspaces/{ws}/items/{model}/getDefinition (other Models, for leftovers)` | Items - Get Item Definition (Core) | Item.ReadWrite.All | no | fabric item | yes |
| retire | `DELETE /v1/workspaces/{ws}/dataPipelines/{id}/jobs/execute/schedules/{sid} (soft)` | Background Jobs - Delete Execute Schedule (DataPipeline) | (DataPipeline.ReadWrite.All or Item.ReadWrite.All) | yes | fabric item | yes |
| retire | `DELETE /v1/workspaces/{ws}/items/{id} (delete; never hardDelete)` | Items - Delete Item (Core); write permission on the item | Item.ReadWrite.All | yes | fabric item | yes |
| retire | `POST /v1/workspaces/{ws}/recoverableItems/{id}/recover (the undo; not sent by the product)` | Recoverable Items - Recover Item (Core); Admin, Member or Contributor | Item.ReadWrite.All | yes | fabric item | yes |

Mismatches with the documented API found in the same reading, and fixed (tests in `tests/test_livea_live_kit.py`):
Run On Demand Item Job now takes the job type in the path (`/jobs/{jobType}/instances`; the query parameter is kept by
Fabric for backward compatibility), which the caretaker's "Run the pipeline once" now sends; a notebook schedule's
`executionData` (new in the schedule's documented shape) is sent back unchanged when `sweep_apply` switches it; a
deleted item's result names Recoverable Items - Recover Item as its undo; `create_drift_monitor` reads every page of a
pipeline's schedules before it adds one. By the maintainer's decision, retire now also requires the plan marker, and
`create_drift_monitor` writes it on the notebook and pipeline it creates (an update in place leaves the description, so
an older monitor stays without it).

## REG1: the server card's address (24 December 2026)

`KRUSGRAPH_CARD_CONNECT_URL=1` touches no Fabric API, so there is nothing to run in Fabric. Not run on krusgraph.com:
the switch is off there, and no MCP client has been tried against a card that names `/mcp/connect`. The registry publish
of 0.8.1 is the founder's step and has not been run.

## FK1: keys for the data agent (24 December 2026)

Not run in Fabric: the `keys_for_agent` draft of `create_data_agent` (validate=true, `KRUSGRAPH_FK1`). Krusgraph runs none of its
statements; nobody has yet run the script in a warehouse or on a SQL analytics endpoint, tried a nullable key column,
or checked the `sys.key_constraints` and `sys.foreign_keys` guards there (docs/CONSTRAINTS.md).

## GRAPH2d: bearing tables and links (24 December 2026)

Not run in Fabric. `analyze_schema` and `lineage` with `KRUSGRAPH_CRITICAL_TABLES` on (bearing tables, bearing links,
blocks with a cycle, the fact × dimension matrix; `lineage` with `table` adds `impact.schema_graph`) are unit-tested on
synthetic plans and the shop sample only (`tests/test_graph2d_critical.py`). To try: switch it on, then *"Read demo_lh,
schema shop, as a graph"* and *"What builds on orders in demo_lh, schema shop?"*; expected with R5's `ship_to_id`: 4
bearing tables, 4 bearing links, one block {addresses, customers, orders}, and orders and order_items reaching customers
by 2 paths each.

MATH1 (24 December 2026): the mathematics page (`fabric_backend/page_templates/ALGORITHMS.md`, on the site at
/docs/concepts/mathematics) is documentation only, with no change to any tool's behaviour; its worked examples are
recomputed from the synthetic samples on SQLite (`tests/test_math1_docs.py`). None of its numbers has been counted in
Fabric, and the typeset page was looked at in Chromium only (Playwright, desktop and phone width, light and dark).

SEC4b (24 December 2026, unit-tested only): not run against Fabric. To confirm in a live tenant: with `KRUSGRAPH_READ_NO_SYNC=1`, that `list_tables` at `/mcp/read` lists no `sync_sql_endpoint` and starts no sync when one is sent; with `KRUSGRAPH_NAME_CHECK=1`, that `create_data_agent`'s dry run on a warehouse with a column whose name is a sentence lists it under `names_to_check`; that the hosted editor's start-up error box still shows the error's message (the editor's own build and its vitest suite were not run here).

SEC4c (24 December 2026, unit-tested only): not run against Fabric. To confirm in a live tenant: with
`KRUSGRAPH_PAGE_HOST=1`, that a workspace with more items than one page lists them all (Fabric's next page is on the
same host); with `KRUSGRAPH_ALERT_GUARD=1`, that the drift monitor's e-mail shows a table name holding `<` or `&` as
text, and that its line breaks read as before (whether the Office 365 Outlook activity reads the body as HTML has not
been tried); with `KRUSGRAPH_BIN2_OWN=1`, that a model on the gold views still shows its pictures; with
`KRUSGRAPH_CREATE_FRESH=1` and `KRUSGRAPH_PERF1=1`, that a Create right after a review sends the counting statements
again.

ONB1 (24 December 2026): the way in for a new user in the docs (the overview's "Try it first", Connect, First-time
errors) is documentation only, with no change to any tool's behaviour. Nothing in it was run in Fabric or in an AI
client: the error kinds and their hints are read from `fabric_backend/errors.py`, the sample from
`fabric_backend/start_flow.py`, and the texts were not followed by a first-time user.

ONB2 (24 December 2026, unit-tested only): not run against Fabric or Microsoft Entra. To confirm in a live tenant: that a sign-in blocked by a Conditional Access policy (AADSTS53003, or 53000-53002 and 530032) answers kind `mfa` with the Conditional Access hint, and a multifactor step (AADSTS50076) still the multifactor one; that the start tool's step 1 for an account with no workspace role says so and offers the sample first, and for an account whose workspaces have no capacity says that and offers the sample first.

START3 (24 December 2026, unit-tested only): not run against Fabric. The corrected note in the start tool's sample (step check) is read from the code and from the seed rows in SQLite; that `plan_backend` on a lakehouse applies `orders.ship_to_id -> addresses` by rule R5 has not been read again in a live tenant in this round.

SEO1 (25 December 2026, unit-tested only): meta descriptions of the docs pages and eleven more links in `/llms.txt`. Site text only: no tool answer changes and nothing was run in Fabric. Not confirmed on the deployed service: the descriptions as krusgraph.com serves them after a deploy, and what a search engine shows for them.

A11Y1 (25 December 2026, tested locally only): one rule in `site.css` (the docs pages' "On this page" links are 24 px high or more) and an accessibility audit of eleven pages (`docs/ACCESSIBILITY.md`). No answer changed, so nothing new to run in Fabric. Not confirmed on the deployed service: the same checks against krusgraph.com itself, and `/app` behind its sign-in, which the local audit could not open.

ONTO2 (25 December 2026, unit-tested only; `KRUSGRAPH_ONTOLOGY_HONEST_CHECK=1`): not run in Fabric. To confirm in a live
tenant: which item type the workspace's item list gives a graph that a person built from an ontology (Home > Manage >
Graph), and what it is named (the check looks for the types GraphModel and Graph and for the ontology's name in the
graph's name; both come from earlier rounds, not from a live read in this one); and that an ontology without a graph
answers questions through its bindings, as Learn says. No call that reads which entity types a graph holds was found on
Learn, so the graph check stays a read of the item list.

ONTO5 (25 December 2026, unit-tested only; `KRUSGRAPH_ONTOLOGY_HONEST_CHECK=1`): not run in Fabric. Open question: what Fabric names the graph item of an ontology. Microsoft Learn says where it is ("locate the graph model associated with your ontology (preview) item", https://learn.microsoft.com/en-us/fabric/iq/ontology/how-to-use-ontology-graph, page updated 17 November 2026, read 25 December 2026) and gives no name. With the setting on, `verify_build` takes a graph item for the ontology's only when its name is the ontology's name, or that name, one of `_`, `-`, a space or `.`, and `graph` or `graphmodel`, without regard to letter case (`fabric_backend/ontology_graph_name.py`); that is a narrow guess, not a rule read from Fabric. To confirm in a live tenant: the display name and the type of the graph item after Home > Manage > Graph on an ontology, whether two ontologies named `x` and `x_2` each get a graph whose name tells them apart, and whether the workspace's item list gives anything that ties a graph to its ontology other than the name. If Fabric names it in another way, the rule here is changed to that name before the setting becomes the default.

SLASH1 and ONTO4 (25 December 2026, unit-tested only): not run against the deployed site or in Fabric. SLASH1 is tested with the app in the test client; not confirmed on krusgraph.com: that `/docs/` answers 301 to `/docs` there (a proxy in front could answer first). ONTO4 (`KRUSGRAPH_ONTOLOGY_HONEST_CHECK=1`) changes a fix's words only; not confirmed in a live tenant: that Home > Manage > Graph is where the ontology item shows its graph, as Learn says.

FLAKE1 (25 December 2026, unit-tested only): no change to any answer, so nothing new to run in Fabric. `review_plan`'s
`checked_at` is read from one function (`review.now_minute()`, UTC to the minute, as before); not re-run live.

SITEIMG1 (24 December 2026, unit-tested only): five docs sketches (`/docs/concepts/worked-example`, "What is an MCP server for Microsoft Fabric?", "Architecture"). Nothing was run in Fabric: the numbers in the worked example's sketches are recomputed from `fabric_backend/seed.py` in SQLite (`tests/test_siteimg1_figures.py`). Not confirmed on the deployed service: that `/mcp/read` and `/app`, the first drawn in the architecture sketch and the second named there as the Krusgraph app, answer on krusgraph.com (`docs/MCP-REGISTRY.md` says `/mcp/read` answered 404 there on 24 December 2026), and how the sketches look in a browser with Segoe UI (they were rendered with Chromium's fallback fonts).

ICON1 (25 December 2026, unit-tested only): the sketches "How Krusgraph runs" and "What MCP is" redrawn in `site.css` colours with Microsoft's Fabric item icons beside Lakehouse, Warehouse and SQL database (`tests/test_icon1.py`). Nothing was run in Fabric and no tool changed. Not confirmed on the deployed service: that the two docs pages show the new files after a deploy (a browser may hold the old picture until its cache expires), and how the sketches look in a browser other than Chromium, which is the only one they were opened in.

WORD2 (25 December 2026, unit-tested only): `KRUSGRAPH_PLAIN_STATES=1` changes shown words in `verify_build`'s answer and
on its cards ("matches the dry run", "agrees with the rows"); no state, count or field changes. Not run in Fabric and not
seen in a chat client: the cards' labels with the setting on are read from the card's HTML in the tests, not from a host.

APPDL1, words (28 December 2026, unit-tested only): the setting above is on by default, and `KRUSGRAPH_PLAIN_STATES=0` gives
"verified" in the text again. No state, count or field changes. Not yet tried live: a `verify_build` answer after a build in
Fabric in the new wording, its card in a chat client, and the label "Matches" in the Fabric item's read-back view.

TOKEN1 (25 December 2026, unit-tested only): texts only, no change to what the service keeps. Not read from the running service: that krusgraph.com has `KRUSGRAPH_CLIENT_REGISTRATION=1` and a Table Storage address in `KRUSGRAPH_REGISTRATION_STORE` today (the texts follow `docs/OPERATIONS.md` section 6), and that a refresh-token record in that table is gone 90 days after its first sign-in.

TOKEN2 (25 December 2026, unit-tested only): texts, and one check in `Layer._refresh` (a renewal after the line's `until` is refused). Not read from the running service: when the sweep for expired sign-in records last ran in the table at krusgraph.com, whether any record there is past its 90 days, and whether the app's identity may delete rows (a sweep that fails writes no log line).

RECOLOR1 (25 December 2026, unit-tested only): colours and font stacks of the three sketches on `/docs/concepts/worked-example`; no tool or answer changes and nothing was run in Fabric. Not confirmed in a browser that has Fredoka and Nunito installed or Segoe UI as its system font: a picture file cannot load the site's font files, so the sketches were rendered with Chromium's fallback fonts on Linux only, and the dark theme shows them as light pictures, as before.

SWEEP1 (25 December 2026, unit-tested only): `KRUSGRAPH_TOKEN_SWEEP_TIMER=1`, the sweep for expired sign-in records on a timer (`fabric_backend/token_sweep.py`), tested against a table faked in memory with ETags and a clock the tests move. Not run against Azure Table Storage or the table at krusgraph.com: that the listing filter and the delete with `If-Match` answer as the fake does (200, 204, 404, 412), that the app's identity may delete rows, how many expired records the table holds today and how long a first run over them takes, and that the two console lines reach the log. Nothing here calls Fabric.

WHATSNEW1 (25 December 2026, unit-tested only): the docs page `/docs/whats-new` restates changes already on main and calls nothing in Fabric; no tool or answer changes. Not checked against the running service: which of the week's changes are deployed on krusgraph.com (the page says "merged that week", and the monthly `/docs/reference/what-s-new` lists what is live).

WORDS1 (25 December 2026, unit-tested only): wording only, in `create_report`'s answer note, `/start`, `/mcp/connect`, the trial path's page for a personal Microsoft account, two sketches and two status sentences; nothing is called in Fabric and no tool's behaviour changes. Not looked at on krusgraph.com: the reworded pages as served there, and the two sketches as a browser draws them.

TROUBLE1 (25 December 2026, unit-tested only): the docs page `/docs/reference/when-a-call-fails` lists the error kinds of the code with example answers; nothing is called in Fabric and no tool or answer changes. Not run in Fabric: none of the example answers was provoked against a live workspace; their `hint` texts are the code's, and the `error` texts follow the code's wording with invented names. Not looked at on krusgraph.com.

KINDS2 (25 December 2026, unit-tested only): the docs page `/docs/reference/when-a-call-fails` gets sections for seven kinds of the helper modules (`too_large`, `outside_organisation`, `nothing_named`, `too_many`, `network`, `fabric_failed`, `not_available_here`), and its test guards the module list; nothing is called in Fabric and no tool or answer changes. Not run in Fabric: none of the seven example answers was provoked against a live workspace or at `/mcp/read`; their `hint` texts are the code's, and which tool reaches which helper was read from the call paths, not observed live. Not looked at on krusgraph.com.

A11Y2 (25 December 2026, tested locally only): accessibility fixes in the site's HTML and CSS after an axe-core audit (the connector address on `/start` wraps on a phone, heading levels on `/mcp/connect` and three `/sources` pages, names of table regions, `role="group"` on two named elements; `docs/ACCESSIBILITY.md`). No tool or answer changed, so nothing new to run in Fabric. Not looked at on the deployed service: the same audit against krusgraph.com itself, and `/app` behind its sign-in.

GLOSS1 (25 December 2026, unit-tested only): the docs page `/docs/reference/glossary` has more terms, a rule table taken from `infer.RULES` and a table of operator switches; nothing is called in Fabric and no tool or answer changes. Not run in Fabric: nothing, since the page is text; not looked at on krusgraph.com after a deploy.

GLOSS1, second pass (26 December 2026, unit-tested only): seven more glossary terms and one paragraph on `KRUSGRAPH_CONFIRM_WRITES` in "What it accesses"; no tool or answer changes. Not run in Fabric: nothing, since the page is text; confirmed writes themselves are not tried live (see CONFIRM1). Not looked at on krusgraph.com after a deploy.

HEAD2 (25 December 2026, tested locally only): the heading of a film on a docs page is an `h2` directly under the page's `h1` and an `h3` inside a section (`fabric_backend/heading_order.py`); HTML and CSS only, and no tool or answer changed, so nothing new to run in Fabric. Not looked at on krusgraph.com after a deploy, and not read with a screen reader.

EXAMPLES1 (25 December 2026, unit-tested only): the docs page `/docs/reference/example-calls` shows one call and part of its answer for 34 tools, made by `tools/tool_examples.py` on the synthetic shop sample offline (SQLite in place of the SQL endpoint, a stand-in for the Fabric REST API); 17 tools have no example, each with the reason on the page. No tool or answer changes. Not run in Fabric: every one of the 34 calls, so no excerpt shows what a live workspace answers; not looked at in a browser.

WEEK2 (25 December 2026, unit-tested only): the section "25 December 2026" on the docs page `/docs/whats-new` restates changes already on main and calls nothing in Fabric; no tool or answer changes. Not checked against the running service: which of that day's changes are deployed on krusgraph.com.

SAPDOC1 (25 December 2026, unit-tested only): the docs page `/docs/concepts/sap-on-fabric` lists the SAP pack's 79 tables with their key columns and its 189 links, made from `fabric_backend/packs/sap` by `tools/sap_pack_table.py`; no tool or answer changes. Not run in Fabric: nothing, since the page is text from the pack's files. Not run against an SAP system: the pack itself, as before; the table says what the pack holds, not that it is right about SAP. Not looked at on krusgraph.com after a deploy.

LINKS2 (26 December 2026, unit-tested only): `tests/test_links2_discovery.py` reads `/llms.txt`, `/llms-full.txt`, `/sitemap.xml` and the docs menu from the app in the test process, with client registration off and on; no page, tool or answer changes. Not run in Fabric: nothing, since the round calls nothing there. Not checked against the running service: that krusgraph.com serves the same three lists as this commit.

WEEK3 (26 December 2026, unit-tested only): the section "25 December 2026" on `/docs/whats-new` has eight more lines (the SAP pack list, the ontology graph check and the token sweep behind their switches, `review_plan`'s clock, the sketches and the page descriptions), restating changes already on main; no tool or answer changes. Not run in Fabric: nothing, since the lines call nothing. Not checked against the running service: which of these changes are deployed on krusgraph.com, and whether either switch is set there.

FAQ2 (26 December 2026, unit-tested only): the docs page `/docs/faq` restates, in ten short answers, what other docs pages already say and calls nothing in Fabric; no tool or answer changes. Not run in Fabric: nothing, since the page is text. Not checked against the running service: that krusgraph.com serves the page, and that each statement it repeats still holds there.

BACKUPTXT1 (26 December 2026, unit-tested only): texts only; nothing about the service changes. Not run against Azure: the table backup itself (`tools/table_backup.py`, `.github/workflows/table-backup.yml`), which stays dormant, so no backup exists to restore from. Not read from the running service: that krusgraph.com/trust shows the new row 16. When the operator has done part A of `docs/BCDR-REHEARSAL.md` and one run has written a copy, row 16 of `/trust` and of `docs/TRUST-PACK.md` is to be changed by hand.

RULES2 (26 December 2026, unit-tested only): the rule IDs named in the servers' instructions, `plan_backend`'s description, the ontology's comment, the silver notebook's first cell and the semantic model's README are now K0–K6 and R0–R6, read from `infer.RULES`; the wording of those texts changes and nothing else. Not run in Fabric: nothing new is called; an ontology, a silver notebook and a semantic model with the new sentence have not been created or imported in a workspace. Not checked against the running service: that krusgraph.com's `tools/list` and instructions carry the new numbers after a deploy.

TESTSPEED1 (26 December 2026, unit-tested only): `pages.docs_pages()` keeps the heading ids of each docs page per Markdown text and no longer renders every page on each call; in the test process every address the site serves answered byte for byte as before, with client registration off and on. Six test files read a docs page once per settings (`tests/conftest.py`, `OnceClient`); no assertion changes. Not run in Fabric: nothing, since the change calls nothing in Fabric. Not checked against the running service: that krusgraph.com serves each docs page as before once this is deployed.

SKIP1 (26 December 2026, tests only): `tests/test_skip1_skip_reasons.py` reads every skip in `tests/` with `ast` and checks its reason against a list in the same file; the licence cutoff test (`tests/test_lic1_licence_cutoff.py`) and the second half of the skill benchmark test (`tests/test_sk3_skill_benchmark.py`) compare recorded git blob ids and a fixture instead of reading git history, so they run on a one-commit checkout. Not run in Fabric: nothing, since the change calls nothing in Fabric. Not measured: which tests CI skips; the groups marked as gaps are read from what the CI job installs, not from a CI log.

BLOBFIX1 (26 December 2026, unit-tested only): the package tool's `--previous-ref <ref>` reads the manifest folder at that ref with `git archive --prefix=<folder>/ <ref>:<folder>`, so a partial clone no longer downloads the files it lacks outside the folder (in CI's sparse checkout, the film sources under `social/`). The files read are the same: compared for four commits in a full clone, and a test makes a small partial clone and fails when a file outside the folder is downloaded. Not run in Fabric: nothing, since the change calls nothing in Fabric. Not run here: the package workflow on GitHub with this change.

WEEK4 (26 December 2026, unit-tested only): the section "26 December 2026" on `/docs/whats-new` has ten lines (the FAQ page, the rule IDs K0–K6 and R0–R6 in the tool texts, the backup row on `/trust`, and seven lines on the repository's own checks, tests and tools), restating changes already on main; no tool or answer changes. Not run in Fabric: nothing, since the lines call nothing. Not checked against the running service: which of these changes are deployed on krusgraph.com.

DEADSKIP1 (26 December 2026, tests only): seven skips whose condition was a file, a function, a page or a plan of this repository are now assertions, so a missing `docs/M3-PACK-DESIGN.md`, a missing `discovery.llms_txt`, a page that answers 404 or a plan the rules no longer give fails its test instead of skipping it; `tests/test_n108_combined_relationships.py` gains a test that names the eleven schema fixtures its seeded comparison runs on. Not run in Fabric: nothing, since the change calls nothing in Fabric. Not measured: which tests CI skips; no CI log with `-rs` was read.

TPLARCH1 (26 December 2026, unit-tested only): the package CI template's script reads the manifest folder at `--previous-ref <ref>` with `git archive --prefix=<folder>/ <ref>:<folder>`, as the package tool does since BLOBFIX1, so a copy of the template that runs in a partial clone no longer downloads the files it lacks outside the folder. The files read are the same: compared for five commits in a full clone, and a test makes a small partial clone and fails when a file outside the folder is downloaded. `export-ignore` and `export-subst` set outside the manifest folder no longer apply to that reading; the template's README says so. Not run in Fabric: nothing, since the change calls nothing in Fabric. Not run here: the template's own job on GitHub, in a full or a partial clone.

MIRRORDOC1 (26 December 2026, unit-tested only): the docs page `/docs/concepts/mirrored-snowflake-databricks` says what Microsoft Learn lists as mirrored from Snowflake and from Azure Databricks Unity Catalog, what the lists leave out (declared keys, Snowflake semantic views, Databricks views and metric views) and that rules K0 and R0 then find nothing; no tool or answer changes. Not run in Fabric: a plan or `validate_plan` on a mirrored Snowflake database or a mirrored Azure Databricks catalog, so that declared keys do not come along is a reading of Learn, not something counted. Not checked against the running service: that krusgraph.com serves the page.

SNOWDRIFT1 (26 December 2026, unit-tested only): `snowflake_semantic_view_draft` takes `validate` and `max_items`. With `validate=true` only a relationship whose count held is written under `relationships:` (every row with a value found its row, and the key it points at was counted unique); one that failed or was not counted is listed in a comment block at the end of the YAML with its rule, the count and the reason. Without it every relationship is written as before and marked `# not counted`, and the answer's `note` says so. Not run in Fabric: nothing, since the tool reads Snowflake and calls nothing in Fabric. Not run against a Snowflake account: the counting queries, `verify_sql` on a YAML with these comments, and whether `SYSTEM$CREATE_SEMANTIC_VIEW_FROM_YAML` keeps the comments; Snowflake is mocked at its SQL API in the tests.

MCPERR1 (26 December 2026, unit-tested only; not tried with a live MCP client and not run in a Fabric tenant): to confirm with `KRUSGRAPH_TOOL_IS_ERROR=1` on the server that a failed call (for instance `list_tables` with a source name the workspace does not have, kind `not_found`) comes back in Claude, Copilot Studio and Lovable with `isError: true` and the same `{error, kind, hint}` text, that the client shows the text to the model and the user as before, and that a dry run, a gate and a consent answer are not shown as failures; that a card's button whose call fails says the answer's `error` sentence; and with `KRUSGRAPH_PROGRESS=1`, whether any of these clients sends a `progressToken` and shows the `notifications/progress` of `validate_plan` ("<n> of <total> keys and relationships counted") and of `create_backend` and `create_semantic_model` ("plan read", "definition built", "sending to Fabric", "Fabric answered"; `create_ontology` the last two). With both switches off, every answer is as before. Not seen: progress over the hosted Streamable HTTP transport (the tests use the SDK's in-process client) and how a client shows `isError` on a card's own first answer.

EVAL1 (26 December 2026, tests only): `tests/test_eval1_tool_choice.py` ranks the registered tools' descriptions by BM25 against 40 questions in `tests/data/tool_choice_eval.json` and holds a top-3 floor. Not run in Fabric: nothing, since the eval calls no tool. Not run: the script's manual mode against a real model, so no model's choices are recorded.

SNOWDOC2 (26 December 2026, docs only): "Sources" and the README say which key rules apply to Snowflake and Databricks by how the tables are read; no tool or answer changes. Not run in Fabric: a plan on a mirrored Snowflake database or a mirrored Azure Databricks catalog. Not run against a Snowflake account or a Databricks workspace: the local adapters' reading of declared keys (`SHOW PRIMARY KEYS`, `SHOW IMPORTED KEYS`, Unity Catalog `information_schema`) and `plan_from(execute=...)` on a Snowflake connection; all are mocked in the tests.

CONFIRM1 (26 December 2026, unit-tested only; not tried live; needs `KRUSGRAPH_CONFIRM_WRITES=1` on the server): to confirm from a client that shows elicitation forms that `create_backend` and `create_views` with `dry_run=false` show a form naming the item, the workspace and the counts, that No writes nothing (kind `not_confirmed`), and that Yes creates as before; and from a client without elicitation that the dry run carries `confirm_token` and that `dry_run=false` without it answers kind `confirm_needed`. Not run in Fabric: any of it. Not seen: how the MCP clients in use show the form, whether a client declares elicitation but cannot show it, and the token across a restart or two replicas with and without `KRUSGRAPH_CONFIRM_KEY`.

FOLLOW1 (26 December 2026, unit-tested only; not tried live; needs `KRUSGRAPH_CONFIRM_WRITES=1` and `KRUSGRAPH_PROGRESS=1` on the server): to confirm from a client that shows elicitation forms that `create_semantic_model`, `create_report`, `create_ontology`, `create_data_agent`, `create_silver_notebook`, `create_gold_views`, `create_pipeline`, `create_drift_monitor` and `publish_catalog` with `dry_run=false` show a form naming the items, the workspace and the counts, that No writes nothing (kind `not_confirmed`) and Yes creates as before; from a client without elicitation that the dry run carries `confirm_token` (for `publish_catalog` next to its own `confirm`, the sentence in `confirm_step`) and that `dry_run=false` without it answers kind `confirm_needed`; and whether a client shows the four progress steps of these tools. Not run in Fabric: any of it. Not seen: `publish_catalog` past its own guard (the recorded shop has no catalog writes), a pipeline or drift monitor run with Run once or Schedule after a token, and the editor in Fabric with the switch on (the tests check only that its functions are not wrapped).

HASHGAP1 (26 December 2026, unit-tested only; not tried live; needs `KRUSGRAPH_CONFIRM_WRITES=1` on the server): to confirm against Fabric that a `confirm_token` from a dry run of `create_backend` whose definition was too long for one answer still creates the API when nothing changed, and answers `confirm_needed` (`does_not_match`) when the source's tables changed in a way only the definition shows; the same for a long notebook of `create_silver_notebook` or `create_gold_views`, and for `create_data_agent` with `layer` silver or gold. Not run in Fabric: any of it. Not seen: the shared ontology and the shared gold pipeline on a real pair of sources, and `publish_catalog` past its own guard.

QCHECK1 (26 December 2026, unit-tested only; not tried live): to confirm from a client that `validate_plan` with `query` set to `SELECT SUM(oi.quantity * p.list_price) FROM shop.order_items oi JOIN shop.products p ON p.product_id = oi.product_id` on the shop lakehouse answers no fan-out warning, and that `SUM(p.list_price)` over the same join still warns with the counts of its lines per product. The check reads the query text only and runs no query of its own beyond validate_plan's counts.

INTENT2 (26 December 2026, docs only): the docs page "Intent-driven design" has a part "How to work with it in data". Its worked example comes from the general rules of `requirements_draft`, `plan_backend`, `validate_plan` and `semantic_model_draft` run offline on the synthetic shop (`fabric_backend/seed.py`). Not run in Fabric: `requirements_draft` on the shop in a lakehouse (its `sample=true` reads the SAP demo), and the loop as a whole, from a pasted request through the build to `verify_build`. No tool, answer or switch changes.

APPGAP1 PR 1 (27 December 2026, tested locally only; not tried live): the studio view's map on the sample shop and the stage marked Now, with `KRUSGRAPH_STUDIO_VIEW` and `KRUSGRAPH_STUDIO_SPLIT` on, in Chromium against test doubles (`tests/test_appgap1_sample_map.py`). The sample reads no Fabric, so nothing is to be run there. Not confirmed on krusgraph.com behind the sign-in: that the map beside the chat follows the sample's Check, Decide and dry run there, and that "Use my own Fabric" empties it; both switches are off in production.

APPGAP1 PR 2 (27 December 2026, tested locally only; not tried live): the drawn map of tables and links in the studio view, in Chromium against test doubles and the sample shop (`tests/test_appgap1_sample_map.py`). It draws from the state the server already answers and calls nothing. Not confirmed on krusgraph.com behind the sign-in, and not looked at on a real schema with many tables (only the sample's 7 and the tests' SAP demo).

APPGAP1 PR 3 (27 December 2026, tested locally only; not tried live): Decide's answers brought into view in the chat column, and the view's tabs sticky below 1100 px, in Chromium at 1280, 1440 and 390 px against test doubles (`tests/test_appgap1_sample_map.py`). Nothing is called in Fabric. Not confirmed on krusgraph.com behind the sign-in or on a real phone (iOS Safari's sticky headers were not tried).

APPGAP2 PR 1 (27 December 2026, tested locally only; not yet tried live): the studio view's skeleton while the map's first state is read, and the Source and Lineage stages' words for someone who has only /app, with `KRUSGRAPH_STUDIO_VIEW` and `KRUSGRAPH_STUDIO_SPLIT` on, in Chromium at 1280, 1440 and 390 px against test doubles and the sample shop (`tests/test_appgap2_map.py`). Nothing is called in Fabric and nothing new is read. Not confirmed on krusgraph.com behind the sign-in, where the first read is slower than on localhost; both switches are off in production.

COPY1 (26 December 2026, unit-tested only; not tried live): to confirm in a Fabric data agent that the example "How many order items are there per customer?" (order_items -> orders -> customers, no addresses join) is Valid on the SQL analytics endpoint after create_data_agent writes it.

LINKCHK1 (27 December 2026, tests and lint only): `tools/docs_lint.py` reads more kinds of internal links on the site as the test client renders it and in docs/. Nothing calls Fabric, so nothing is to be run there. Not checked: links in blocks shown only with an operator switch other than `KRUSGRAPH_CLIENT_REGISTRATION` (for example the link to /welcome on /start), and the pages behind the sign-in (/app).

A11Y2 queue item 175 (27 December 2026, tested locally only; not tried live): axe-core over every served page in Chromium against a local server (`tests/test_a11y2_axe.py`). Nothing is called in Fabric. Not run against krusgraph.com itself, and not with a screen reader.

LINKCHK2 (27 December 2026, tests and lint only): `tools/docs_lint.py` also renders the site with the switches that add links to public pages on, and the static links of /app's page are checked for a test user signed in through the test doubles. Nothing calls Fabric or Microsoft, so nothing is to be run there. Not checked: links built in JavaScript, and the pages Microsoft's sign-in leads to.

TESTGAP3 (27 December 2026, tests only; nothing to run live): new unit tests for `fabric_backend/evidence.py` and `fabric_backend/graphql.py` on invented plans and a connection double that answers fixed counts (`tests/test_testgap3_validate.py`, `tests/test_testgap3_graphql.py`). Not run in Fabric: how the SQL analytics endpoint fails or times out under these statements, and how Fabric answers a GraphQL definition in which two columns share one field; no tool, answer or switch changes.

TESTGAP2 (27 December 2026, tests only; nothing to run live): new unit tests for `fabric_backend/tenant_access.py` and `fabric_backend/privacy.py` on invented tenant ids, rows in the in-memory store and invented schemas (`tests/test_testgap2_tenant_access.py`, `tests/test_testgap2_privacy.py`). Not run in Fabric or Azure: Azure Table Storage's answers under concurrent writes, and which column tags a real Unity Catalog returns; no tool, answer or switch changes.

TESTGAP1 (27 December 2026, tests only; nothing to run live): new unit tests for `fabric_backend/errors.py` and `fabric_backend/confirm_writes.py` on invented exceptions and dry-run shapes (`tests/test_testgap1_error_kinds.py`, `tests/test_testgap1_confirm_gates.py`). Not run in Fabric: that Fabric and the SQL analytics endpoint return these exact messages; no tool, answer or switch changes.

ERRFIX1 (27 December 2026, tested locally only; not tried live): `errors.explain()` now checks `KeyError` before `LookupError`, so a field missing from an answer is reported as kind `fabric_error` ("was missing") instead of `not_found`. Tested on invented exceptions (`tests/test_testgap1_error_kinds.py`). Not run in Fabric: which real Fabric answers lack a field the code reads, and how often.

APPGAP2 PR 2 (27 December 2026, tested locally only; not yet tried live): in the studio view's split the conversation ends at the bottom of the chat column, right above its buttons, and below 1100 px a fixed "Go to your next step" brings the step's buttons into view, with `KRUSGRAPH_STUDIO_VIEW` and `KRUSGRAPH_STUDIO_SPLIT` on, in Chromium at 1280, 1440 and 390 px against test doubles and the sample shop (`tests/test_appgap2_chat.py`). Nothing is called in Fabric. Not confirmed on krusgraph.com behind the sign-in or on a real phone (iOS Safari's fixed buttons over its toolbar and the home bar's inset were not tried).

DOCSGAP1 (27 December 2026, docs and tests only; not yet tried live): the docs page Tools has a part "Tools an operator switch registers" with an entry and one example call for `match_records`, `analyze_repo`, `ingest_plan_draft`, `cost_sweep`, `sweep_apply`, `propose_change` and `apply_change`, each marked not yet tried live; the entries for `match_records`, `analyze_repo`, `propose_change` and `apply_change` are shown only while their switch is on. Nothing is called in Fabric; the example calls have not been sent to a workspace. `tests/test_docsgap1_switch_tools_docs.py` checks the entries against the code offline.

APPGAP4 (27 December 2026, tested locally only; Not yet tried live): the studio view's next-step buttons ("Open the Decide answers", "Go to the chat: <step>"), which only move the focus to the chat's own button, with `KRUSGRAPH_STUDIO_VIEW` and `KRUSGRAPH_STUDIO_SPLIT` on, in Chromium at 1280, 1440 and 390 px against test doubles and the sample shop (`tests/test_appgap4_map_buttons.py`). Nothing is called in Fabric and nothing is written. Not confirmed on krusgraph.com behind the sign-in, on a real phone or with a screen reader; the Create button was pressed only on an invented state drawn into the view, never next to a real dry run.

APPGAP3 (27 December 2026, tested locally only; Not yet tried live): the sample shop as its own choice at the start tool's first step (first and primary where no workspace can be used) and the `skipped` line on every sample answer, in the start tool, the MCP card and /app, against test doubles and the sample shop in Chromium (`tests/test_appgap3_sample_start.py`, `tests/test_apsample1_browser.py`). Nothing is called in Fabric. Not confirmed on krusgraph.com behind the sign-in, or in an MCP client that draws the start card.

MAPCOUNT1 (27 December 2026, tested locally only; not yet tried live): with `KRUSGRAPH_STUDIO_VIEW` on, the studio map on the sample shop says "Links 6 of 6 hold, 1 to decide" after Check and "1 accepted by you (60 of 60 found, 100%)" after Accept, as the chat counts them, through /app/api/step and /app/api/studio against test doubles (`tests/test_mapcount1_map_counts.py`; its Chromium walk at 1280 px runs in CI). Nothing is called in Fabric. Not yet tried live on krusgraph.com behind the sign-in.

DOCSFIX1 (27 December 2026, docs and tests only; not yet tried live): the docs pages render with each operator switch that registers a tool (`KRUSGRAPH_CHANGES`, `KRUSGRAPH_REPO_HINTS`, `KRUSGRAPH_MATCH_RECORDS`, `KRUSGRAPH_INGEST_PLAN`, `KRUSGRAPH_SWEEP`, `KRUSGRAPH_SWEEP_APPLY`), and the tool table has rows for `propose_change`, `apply_change` and `analyze_repo` while their switch is on, in a test client offline (`tests/test_docsfix1_switch_tools_render.py`). Nothing is called in Fabric. Not checked on krusgraph.com or on the LFD demo with `KRUSGRAPH_CHANGES=1` set.

PRIVFIX1 (27 December 2026, tested locally only; Not yet tried live): a catalog column tag with a leading prefix (`classification: pii`, `class.pii`) is read as the tag without it, so `sample_rows` masks the column and `databricks_metric_view_draft` leaves it out. Tested on invented Unity Catalog tags with Databricks mocked at its REST API (`tests/test_privfix1_prefixed_tags.py`). Nothing is called in Databricks or Fabric. Not confirmed on a real Unity Catalog: which tag names and values customers use there.

NAMEFIX3 (27 December 2026, tested locally only; Not yet tried live): the ontology item definition (`create_ontology`) gives two tables that give one entity name, and two columns whose names differ only in case, their own names (`_2`), the same entity names as the ontology drafts, listed under `renamed_names` in the dry run; two tables whose gold views would share a lower-case name get `gold.<table>_2`, listed under `renamed_views`. Tested on invented plans (`tests/test_namefix3_unique_names.py`). Nothing is called in Fabric. Not yet tried live: creating an ontology or the gold views notebook in Fabric over a source with such names, and whether Fabric accepts the `_2` names.

TTLFIX1 (27 December 2026, tested locally only; Not yet tried live): the Turtle ontology draft gives every class, property and relationship its own IRI, the same as the RDF/XML draft, and the dbt project draft gives two marts or two reference tests whose names would be the same their own name (`_2`, `_3`, ...), on invented plans (`tests/test_ttlfix1_unique_iris.py`). Nothing is called in Fabric. Not confirmed: importing such a `.ttl` into a Fabric IQ ontology in the portal, or running the dbt project in a Fabric Data Warehouse.

FINDFIX2 (27 December 2026, tested locally only; not yet tried live): GraphQL field names are unique within a type (`kund-nr`/`kund_nr` gives `kund_nr_2`/`kund_nr`; `__id`/`id` gives `id_2`/`id`), listed under `renamed_fields` in `create_backend`'s dry run, and `fell_back` in validate_plan's combined statements says what ran. Tested on invented plans and a counting double (`tests/test_findfix2_unique_fields.py`, `tests/test_testgap3_graphql.py`, `tests/test_testgap3_validate.py`). Not yet tried live: creating an API for GraphQL in Fabric over a source with two such columns, and whether Fabric accepts the `_2` field.

FLAKE1 (27 December 2026, tested locally only; not yet tried live): the studio view sends one read of the map's state at a time, so a second first read (Map pressed, then the chat's read after a step) waits for the first instead of taking the skeleton away, with `KRUSGRAPH_STUDIO_VIEW` and `KRUSGRAPH_STUDIO_SPLIT` on, in Chromium at 1280, 1440 and 390 px against test doubles and the sample shop (`tests/test_appgap2_map.py`). Nothing is called in Fabric. Not confirmed on krusgraph.com behind the sign-in, where reads are slower than on localhost; both switches are off in production.

MLC2FIX1 (27 December 2026, tested locally only; Not yet tried live): with the customer shared across systems (MLC2), the ontology definition no longer gives M3's order tables, bound to `gold.fact_m3_oohead` and `gold.fact_m3_ooline`, a key column those tables do not have (`CONO_ORNO_key`, `CONO_ORNO_PONR_key`); they are keyless entity types (composite key CONO + ORNO), and the dry run's summary says so. Tested on the synthetic four-system demo (`tests/test_mlc2fix1_ontology_columns.py`). Nothing is called in Fabric. Not yet tried live: creating the shared ontology in Fabric over the built gold, and whether Fabric accepts the two keyless entity types there.

M3KEY1 (27 December 2026, tested locally only; Not yet tried live): with the customer shared across systems (MLC2), the gold notebook writes the combined key columns into `gold.fact_m3_oohead` (`CONO_ORNO_key`) and `gold.fact_m3_ooline` (`CONO_ORNO_PONR_key`, `CONO_ORNO_key`) with the same expression as silver, and the shared ontology is keyed and related on them. Tested on the synthetic four-system demo, with the gold SQL run in SQLite (`tests/test_m3key1_gold_combined_keys.py`). Nothing is called in Fabric. Not yet tried live: running the gold notebook in Spark on Fabric, and whether Fabric accepts the shared ontology's keys and the relationship `M3OOLINE -> M3OOHEAD` over the built gold.

XSRC1 (27 December 2026, tested locally only; Not yet tried live): with `KRUSGRAPH_CARD_MASTERS` on, the customer masters the source cards name (Fortnox `customers`, HubSpot `companies`, Finance and Supply Chain `CustTable`) take part in the match across systems after landing, Business Central's `SALES_HEADER` and `SALES_LINE` are re-keyed order facts, and `SALES_HEADER` and `SALES_INVOICE_HEADER` are document headers for D0 and D1, tested on SQLite with the synthetic five-schema demo and invented Business Central rows (`tests/test_mlc_cross_match.py`, `tests/test_src2_ingest_plan.py`). Nothing is called in Fabric. Not confirmed on landed Fortnox, HubSpot or Finance and Supply Chain tables, on a Business Central mirror (its table, column and company names are not documented), or on Spark and the SQL analytics endpoint; the five-schema notebook has not been run.

XL4 (27 December 2026, tested locally only; Not yet tried live): rule C1 behind `KRUSGRAPH_CODE_LISTS` counts currency, country, unit and date columns against static ISO 4217, ISO 3166-1 and UN/ECE Rec 20 lists and binds a column to a shared dimension only when every filled value is in the list; a semantic model measure over two or more currencies keeps no plain sum, and the gold views draft names the column that splits each amount. Tested on the synthetic SAP-shaped demo in SQLite and invented tables (`tests/test_xl4_code_lists.py`). Nothing is called in Fabric. Not confirmed: the GROUP BY statements on a Fabric SQL analytics endpoint or warehouse (types, padded CHAR values, time), and the guarded measures in Power BI.

XL1 (27 December 2026, tested locally only; Not yet tried live): with `KRUSGRAPH_CONCEPT_MASTERS` on, Check also counts products (GTIN with the GS1 check digit under M1) and suppliers (VAT id under M1) across the systems' masters, and an accepted match builds `gold.xref_<concept>`, `gold.dim_<concept>` and a shared `Product` or `Supplier` in the ontology. Run on SQLite over the synthetic supply extension of the multi-system demo only; the gold cells, the ontology binding and the GTIN statement have not run on a Fabric SQL endpoint or in a Fabric notebook.

IDCHK1 (27 December 2026, tested locally only; Not yet tried live): with `KRUSGRAPH_ID_CHECKS` on, rule M1 checks the check digits of organisation numbers, VAT ids, LEI, IBAN and GLN, and an IBAN is only for review. Run on SQLite (T-SQL and Spark SQL forms) over synthetic values and the demo's identifier extension only; the check statements have not run on a Fabric SQL endpoint or in a Fabric notebook.

IDCHK2 (27 December 2026, tested locally only; Not yet tried live): with `KRUSGRAPH_ID_CHECKS` on, a supplier's bankgiro or plusgiro number is an M1 identifier for review only, checked by mod 10 first; `isin_valid`, `bic_valid` and `bic_normal` are functions only. Run on SQLite (T-SQL and Spark SQL forms) over synthetic values only; the bankgiro and plusgiro statements have not run on a Fabric SQL endpoint or in a Fabric notebook, and no Fortnox supplier export has been read.

FNX2 (27 December 2026, tested locally only; Not yet tried live): with `KRUSGRAPH_FORTNOX_PAYMENTS` on, the Fortnox card lists suppliers, supplier invoices and payments, Fortnox `suppliers` is a supplier master under `KRUSGRAPH_CONCEPT_MASTERS`, and `fortnox_payments.reference_sql` reads the invoices' OCR and numbers. Run on SQLite over the synthetic demo only; the field names were read in a third-party copy of Fortnox's OpenAPI document, not on Fortnox's host; no Fortnox extract has landed in Fabric and the statement has not run on a Fabric SQL endpoint.

XDP1 (27 December 2026, tested locally only; Not yet tried live): with `KRUSGRAPH_CROSS_PRODUCTS` on and a customer link accepted, Dataverse's cases and invoices, Salesforce's orders and cases, SAP's billing documents and Business Central's posted invoices are re-keyed to `customer_key`, and the gold notebook builds `gold.customer_360` and the quote-to-cash facts `gold.q2c_won`, `gold.q2c_ordered`, `gold.q2c_invoiced` over `gold.dim_customer` and `gold.q2c_period`, with measures per system in the model on gold and the data agent told what must not be added and what a row link is. Tested on the extended synthetic demo with the gold SQL run in SQLite (`tests/test_xdp1_cross_products.py`). Nothing is called in Fabric. Not yet tried live: the gold notebook in Spark on Fabric, the model's measures and relationships in Power BI, and the agent's instructions in a Fabric data agent.

MIGREP1 (27 December 2026, tested locally only; Not yet tried live): with `KRUSGRAPH_MIGRATION_TOOLS=1`, `migration_plan` with `report` and `fabric-backend migrate ... --migration-report DIR` write the migration report (plan, what mirroring does not carry, declared keys and links against what was counted, decisions, before/after counts, what was built, what a person does by hand) from the synthetic exports in `tests/fixtures/mg1/` (`tests/test_migrep1_migration_report.py`). Not run on an export from a Snowflake account or a Databricks workspace, not run with a real `migration_compare` or `verify_build` answer from Fabric, and not tried from Claude.

MIGHOST1 (27 December 2026, tested locally only; Not yet tried live): with `KRUSGRAPH_MIGRATION_TOOLS=1`, the hosted tools `migration_plan` (a Snowflake or Databricks metadata export given as text, planned for Fabric, dry run) and `migration_compare` (the source's before-counts next to the same counts on the landed tables in Fabric) are tested with Fabric mocked (SQLite) on the synthetic exports in `tests/fixtures/mg1/` (`tests/test_mighost1_migration_tools.py`). Not run against Fabric, not run on an export from a Snowflake account or a Databricks workspace, and not tried from Claude.

MIGLEARN1 (27 December 2026, tested locally only; Not yet tried live): the migration plan's rules were read again on Microsoft Learn and now carry their page and read date; nothing was run in Fabric, Snowflake or Azure Databricks. Not confirmed live: that a OneLake table shortcut to a Snowflake-written Iceberg folder appears as a Delta table, which of its columns the conversion drops or cannot read, and whether a mirrored database keeps any declared key (no Learn page read says).

MIGKEYS1 (27 December 2026, tested locally only; Not yet tried live): with `KRUSGRAPH_MIGRATION_KEYS=1`, `declared_status` per declared key and link in `plan_migration`, `migration_plan` and `migration_compare`, and with `KRUSGRAPH_FK1=1` the `NOT ENFORCED` draft for those that hold, are tested with Fabric mocked (SQLite) on synthetic Snowflake and Databricks exports (`tests/test_migkeys1_declared_status.py`). Not run against Fabric, not run on an export from a Snowflake account or a Databricks workspace, the draft statements not run in a warehouse or SQL analytics endpoint, and not tried from Claude.

DOCTRUE1 (27 December 2026, documentation and tests only; Not yet tried live): nothing new to run in Fabric. Still open from the reading: a drift monitor notebook drafted by a 0.8.1 server installs the library at the tag `v0.8.1`, which does not exist yet, so its first live run needs the tag, or `library_ref` set to a commit; and the self-hosting steps of [SELF-HOSTING.md](SELF-HOSTING.md) have been run in no tenant but the maintainer's.

MIGSEM1 (27 December 2026, tested locally only; Not yet tried live): with `KRUSGRAPH_MIGRATION_SEMANTIC=1`, a semantic-layer file in the export of `plan_migration`, `migration_plan` and `migration_compare` (an Ossie document in the versions 0.1.1, 0.2.0.dev0 or 0.3.0.dev0, a Snowflake semantic view in its own YAML, a Databricks metric view in specification 0.1 or 1.1) gives `semantic_layer`: its keys and relationships counted by validate_plan's call with Fabric mocked (SQLite), and its measures and dimensions as text, on the synthetic files in `tests/fixtures/migsem1/` (`tests/test_migsem1_semantic_layer.py`). Not run on a file returned by SYSTEM$READ_OSSIE_YAML_FROM_SEMANTIC_VIEW in a Snowflake account or on a metric view from a Databricks workspace, not run against Fabric, and not tried from Claude.

DBEXP1 (27 December 2026, tested locally only; Not yet tried live): with `KRUSGRAPH_DB_EXPORT=1`, the read-only export scripts for SQL Server and PostgreSQL ([DB-EXPORT.md](DB-EXPORT.md)) and the reader that plans their one JSON file for Fabric (`plan_migration`, `fabric-backend migrate`, and `migration_plan` with `KRUSGRAPH_MIGRATION_TOOLS=1`) are tested on the synthetic files in `tests/fixtures/dbexp1/` (`tests/test_dbexp1_db_export.py`); the PostgreSQL script was run with psql on PostgreSQL 16.16 on 27 December 2026 (round DBRUN1) and the SQL Server script with sqlcmd on SQL Server 2022 (16.0.4335.5, Linux container) the same day (rounds DBRUN2 and DBRUN3), each against a synthetic schema on a throwaway local server, and their output is among those files. Not run: any other version of either, SQL Server on Windows, Azure SQL, a managed PostgreSQL service, a customer's database or export; nothing landed in Fabric from it, and not tried from Claude.

DBPATH1 (27 December 2026, tested locally only; Not yet tried live): with `KRUSGRAPH_DB_EXPORT=1`, the counting script for a SQL Server or PostgreSQL database before the move, the reader of its result, the landing rules for Azure SQL Database, Azure SQL Managed Instance and PostgreSQL's keys and types, and the source cards for PostgreSQL, Oracle, MySQL and Db2 ([DB-EXPORT.md](DB-EXPORT.md) section 10, [NOT-IN-FABRIC-YET.md](NOT-IN-FABRIC-YET.md)). The PostgreSQL counting script was run on PostgreSQL 16.16 on a local test server with planted faults and one table of 3 million rows (`tests/test_dbpath1_count.py`, `tests/test_dbpath1_land.py`), and the SQL Server counting script with sqlcmd 18 and its Go version on SQL Server 2022 (16.0.4335.5, Linux container) on 27 December 2026 (round DBRUN3, `tests/test_dbrun3_count.py`): planted faults, a case-sensitive database, a login with SELECT and VIEW DEFINITION and one with SELECT only, tables of up to 6 million rows, locks with and without row versioning, and results that were stale, cut or incomplete. Nothing is called in Fabric. Not run: the SQL Server counting script on any other version, on Windows, in Azure SQL or in Management Studio; either script on a customer's database or a managed service. Not confirmed live: any landing rule (they are read from Microsoft Learn), a mirrored database or Copy job from any of the five databases, and that the counts are the same after landing.

COLLIN1 (29 December 2026, tested locally only; Not yet tried live): with `KRUSGRAPH_COLUMN_LINEAGE=1`, the page `/trace`, which traces every column in SQL files and notebooks back to its source ([COLUMN-TRACE.md](COLUMN-TRACE.md)). The page was clicked through in Chromium at 390 and 1280 pixels, light and dark, by keyboard; 47 mappings worked out by hand are compared with the answer in `tests/test_collin1_column_trace.py`; for random SELECTs one source column at a time was changed in SQLite, and no output column changed whose mapping did not list it; the example of the docs and its PySpark by hand were run in Spark 3.5.3 on invented rows and gave the same rows; the reader was run on the public T-SQL and notebooks of two MIT-licensed sample repositories, with 60 of the columns it called certain checked by hand. The download was opened with openpyxl and LibreOffice, where names that begin with `=`, `+`, `-` or `@` stayed text. Not run: any of the SQL in Fabric, a customer's files, the download in Excel itself (Swedish or English) or in a browser version of it, Firefox and Safari, a Fabric Git folder dropped from Windows, and a screen reader used by a person. To try it: (1) open `/trace` with the switch on, press "Show me an example" and download the file; open it in Excel with Swedish and with English settings, expect five sheets, no warning, text in every cell and no formula; (2) in a test workspace with a few invented tables, connect Git, clone, and drop the folder on the page; expect the notebooks listed by their folder's name; (3) pick one gold column you know, and compare each step with the code; write down every step that is wrong, not only those that are missing; (4) for a `SELECT *`, run the query for the columns in the SQL analytics endpoint, paste its result with the headings and trace again; expect the stars settled; (5) put `Password=test;` in a copy of a file, open it and expect that file refused and the word not repeated; (6) with the browser's network log open, repeat (2) and expect only the page's own files to be fetched, once.

SUPA1 (29 December 2026, tested locally only; Not yet tried live): with `KRUSGRAPH_CHECK_POSTGRES=1`, the panel for Supabase and PostgreSQL on `/check` ([CHECK-POSTGRES.md](CHECK-POSTGRES.md)). Both queries and the proposed SQL were run with psql on PostgreSQL 16.16 on a throwaway local server with an invented shop: `python tools/check_postgres_live.py` starts its own server, runs everything and compares with the recordings in `tests/fixtures/supa1/`, which `tests/test_supa1_check_postgres.py` reads (CI has no PostgreSQL server; with `--record` the recordings are written again), and the page was clicked through in Chromium with their results. Not run: in a Supabase project, in Supabase's own SQL editor (its Export menu was read in its source code; the copied forms are made by hand in the tests), behind a Lovable app, on PostgreSQL 17 or 18, on a large database, in Firefox or Safari, and with a screen reader used by a person. To try it, in a free Supabase project made for the test: (1) in the SQL Editor, run `tests/fixtures/supa1/shop.sql` without its lines about the schema `auth` and with `auth.users` left as Supabase made it (no rows in `profiles`); (2) on `/check` with the switch on, open "Supabase or PostgreSQL?", copy the first query, run it, choose Export, Copy as JSON, and paste; expect 12 tables, 13 links and `profiles.id` pointing at `auth.users` outside the schema; (3) write the counting query with what is ticked, run it, paste the result; expect 7 of 500 orders without their customer and `Invoice(Id)` broken; (4) run "First: add the keys", then "Then, on its own: check the old rows"; expect no error, and a new first query to show the added keys as declared; (5) repeat (2) with Copy as CSV and Copy as Markdown; (6) paste the project's connection string without its password and expect a refusal and an empty box; (7) delete the project.

CHKSRC1 (1 January 2027, tested locally only; Not yet tried live): with `KRUSGRAPH_CHECK_SNOWFLAKE=1`, `KRUSGRAPH_CHECK_DATABRICKS=1` and `KRUSGRAPH_CHECK_MYSQL=1`, the choices under "Where is your data?" on `/check` ([CHECK-SOURCES.md](CHECK-SOURCES.md)). `python tools/check_sources_live.py <database>` runs one invented shop with planted faults, and `tests/test_chksrc1_check_sources.py` reads its recordings in `tests/fixtures/chksrc1/`; the faults and their numbers are the same in all four. MySQL 8.0.46 and MariaDB 10.11.14, on throwaway local servers without a network port: both queries, the SELECTs for broken rows and the proposed keys and links were run, and the pastes from the mysql client are the client's own. Databricks: no Databricks was used. Apache Spark 4.1.4 ran the first query on hand-made tables shaped as information_schema, ran the counting query and the SELECTs for broken rows, and parsed the proposed SQL. Snowflake: no Snowflake was used. The counting query and the last SELECT of the first query were translated to DuckDB 2.0.1, with the replacements listed in the tool, and run there; SHOW, `->>` and the proposed SQL were only compared with the documentation or parsed by sqlglot 30.41.0. The page was clicked through in Chromium at 1280 and 390 pixels, by keyboard, with the recorded results. Not run: anything in a Snowflake account or a Databricks workspace, the copied and downloaded forms of Snowsight, the Databricks SQL editor, MySQL Workbench and phpMyAdmin (made by hand in the tests), MySQL 5.7, 8.4 and 9, other MariaDB versions, a hosted MySQL, and large tables. Not read: dev.mysql.com, mariadb.com and docs.phpmyadmin.net (not reachable), and Snowflake's pages for SHOW UNIQUE KEYS and SHOW IMPORTED KEYS (not found at their addresses).

Steps for a person with a trial account of their own, and invented data only:

1. Start the site with the three switches on, open `/check` and choose the database under "Where is your data?".
2. In the account, make a schema for the test and two tables in it. In Snowflake, in a worksheet with a warehouse, a database and the schema chosen:

   ```sql
   CREATE TABLE customers (id INT, name VARCHAR(50));
   CREATE TABLE orders (id INT, customer_id INT);
   ALTER TABLE customers ADD CONSTRAINT customers_pk PRIMARY KEY (id);
   INSERT INTO customers VALUES (1, 'Alpha AB'), (2, 'Beta AB');
   INSERT INTO orders VALUES (10, 1), (11, 2), (12, 99), (13, NULL);
   ```

   In Databricks, choose a catalog in Unity Catalog (not hive_metastore), and write `id INT NOT NULL` in `customers`, because a primary key needs it there. In MySQL or MariaDB the statements run as they are.
3. Copy the first query from the page and run it. Paste the cell. Expect two tables, the key of `customers` as declared, and the link from `orders` to `customers` found by its name. Do it once more with the result downloaded as CSV.
4. Tick everything, copy the counting query, run it and paste the result. Expect: `orders(customer_id)` broken, 1 of 3 rows points at a row that is not there, and 1 row has no value; both keys hold.
5. Delete order 12, run the counting query again and paste. The link now holds, and the page proposes a key for `orders` and the link. Run that SQL in the test schema. Run the first query again: the key and the link are now declared.
6. In Databricks, choose hive_metastore and run the first query: paste the error and expect the page to say that it has no list of tables.
7. Drop the test schema. Write down the database's version, the tool and which form was pasted, here.

DBSTART1 (27 December 2026, tested locally only; Not yet tried live): with `KRUSGRAPH_OUTSIDE_FABRIC=1`, the choice "My data is not in Fabric yet" in the start tool and in `/app` ([NOT-IN-FABRIC-YET.md](NOT-IN-FABRIC-YET.md#where-to-begin)). The path was clicked through in Chromium on a local server with the synthetic exports for SQL Server and PostgreSQL; the landed tables were an in-memory SQLite database (`tests/test_dbstart1_outside.py`, `tests/test_dbstart1_app.py`, `tests/test_dbstart1_browser.py`). Not run: the path with a real sign-in, a customer's export, tables landed in Fabric by Mirroring or a Copy job, the comparison against a lakehouse or a warehouse, a screen reader used by a person, and any MCP client showing the start tool's answers.

FLAKE2 (27 December 2026, tested locally only; not yet tried live): the studio view's map keeps the keyboard focus on its stage when it is drawn again, in Chromium at 1280, 1440 and 390 px against test doubles and the sample shop (`tests/test_appgap4_map_buttons.py`, the map's read held open until the focus is on a stage). Nothing is called in Fabric. Not confirmed with a screen reader, nor on krusgraph.com behind the sign-in; `KRUSGRAPH_STUDIO_VIEW` is off in production.

SIE1 (27 December 2026, tested locally only; Not yet tried live): with `KRUSGRAPH_SIE4` on, the source card `sie4` in the ingest plan, the pack `sie4` (keys and links of the twelve tables, read by `sap_pack.match_any` and `privacy`) and `sie4.notebook_draft()`, whose code cells were run here against a stand-in for Spark on the two synthetic companies of `sie4.demo()` (`tests/test_sie1_sie4.py`). Nothing is called in Fabric. Not yet tried live: the notebook in Spark on Fabric (`binaryFile` over the lakehouse's Files, `saveAsTable`), a SIE file exported by a real accounting program, a file with a control total (`#KSUMMA`) made by another program, and `plan_backend` and `validate_plan` on landed SIE tables.

BANK1 (27 December 2026, tested locally only; Not yet tried live): with `KRUSGRAPH_BANK_FILES=1`, the source cards `bank_iso20022` and `bgmax`, the pack `bank_files` and a notebook draft that flattens camt.053, camt.054, pain.001 and BgMax files into six tables. Tested on synthetic files with planted traps (`tests/test_bank1_bank_files.py`). Nothing is called in Fabric. Not confirmed: the notebook draft in a Fabric notebook (the lakehouse's Files path, the Delta writes), the Dataflow Gen2 XML connector on a camt file, the shortcut route for bank files, and a bank's real files against the paths in [BANK-FILES.md](BANK-FILES.md).

OSUP1 (27 December 2026, tested locally only; not yet tried live): the semantic view files that `contrib/ossie-converters/fabric-semantic-view` exports have not been published in a Fabric workspace. The converter is not part of Krusgraph and is tested offline against synthetic fixtures and the Ossie schema.

MIGFLOW1 (27 December 2026, docs only; Not yet tried live): a flow sketch of the Snowflake or Azure Databricks migration (Mermaid and `docs/img/migration-flow.svg`); it describes what MIGHOST1, MIGKEYS1, MIGREP1, MIGSEM1 and XDP1 already do. Nothing was run in Fabric, Snowflake or Azure Databricks, and none of the routes in it has been tried end to end.

SVC1 (27 December 2026, tested locally only; Not yet tried live): with `KRUSGRAPH_SERVICE_DESKS=1`, the Zendesk and ServiceNow source cards, the Zendesk pack, `organizations.external_id` as rule M0 and, with `KRUSGRAPH_CROSS_PRODUCTS` too, Zendesk tickets as cases in `gold.customer_360`. Tested on the demo's `zendesk` schema with the gold SQL run in SQLite (`tests/test_svc1_service_desks.py`). Nothing is called in Zendesk, ServiceNow or Fabric. Not yet tried live: a Dataflow Gen2 with the Zendesk Data connector and the names it gives the landed tables and columns, a ServiceNow Copy job, and the gold notebook in Spark on Fabric with Zendesk tickets.

SELFHOST4 (27 December 2026, a docs page only; not yet tried live): the steps in [SELF-HOSTING.md](SELF-HOSTING.md) for running Krusgraph in another organisation's own Azure tenant (image built from source, own app registration, Container Apps, client connection) have not been run in any tenant other than the maintainer's own, and nothing in Fabric was run for this page.

SYSDOC1 (27 December 2026, tested locally only; Not yet tried live): with `KRUSGRAPH_CAS_GENESISWORLD` on (and `KRUSGRAPH_INGEST_PLAN` for the tool), the CAS genesisWorld source card (`fabric_backend/sources/cas_genesisworld.json`) is read by `ingest_plan_draft` (`tests/test_sysdoc1_systems.py`). No CAS genesisWorld database has been mirrored, copied or exported into Fabric, its tables have not been read, and the route's assumption that the database is SQL Server is not read on CAS Software's pages.

PEPPOL1 (27 December 2026, tested locally only; Not yet tried live): with `KRUSGRAPH_PEPPOL=1`, the source card `peppol_bis3`, the pack `peppol_bis3`, a notebook draft that flattens Peppol BIS Billing 3.0 invoices and credit notes into six tables, and the buyers, sellers and items as masters for rule M1. Tested on synthetic documents with planted traps and an invented ERP in SQLite (`tests/test_peppol1_peppol.py`). Nothing is called in Fabric. Not yet tried live: the notebook draft in a Fabric notebook (the lakehouse's Files path, the Delta writes), the Dataflow Gen2 XML connector on a UBL invoice, the shortcut route for a folder of XML files, and real files from a customer's e-invoicing service against the paths in [PEPPOL.md](PEPPOL.md).

PAYREF1 (27 December 2026, tested locally only; Not yet tried live): with `KRUSGRAPH_PAYMENT_REFS=1`, bank payments from BANK1's tables matched to invoices by D3 (an OCR or RF reference whose check digit holds) and D4 (the invoice number in the free text, review only), with findings PR1-PR7 and a draft of the gold views `gold.payment_invoice` and `gold.payment_invoice_match` in T-SQL and Spark SQL. Tested on a synthetic camt.054 file and invented invoices, with the views run in SQLite and compared with the Python rows (`tests/test_payref1_payment_refs.py`). Nothing is called in Fabric. Not yet tried live: the views in a warehouse or the SQL analytics endpoint and in Spark on Fabric, real bank files, a real Peppol PaymentID, and Fortnox's real column names ([PAYMENT-REFERENCES.md](PAYMENT-REFERENCES.md)).

REG1 (27 December 2026, tested locally only; Not yet tried live): with `KRUSGRAPH_REGISTERS` on, a GLEIF or Enhetsregisteret file the customer has loaded adds evidence to the M1 candidates on an LEI or an organisation number and gives the group tree by LEI parent. Run on SQLite (T-SQL form for the counts, Spark SQL for the gold draft) over a synthetic register file only; no real Golden Copy or Enhetsregisteret file has been loaded into a lakehouse, and the statements have not run on a Fabric SQL endpoint or in a Fabric notebook.

CARD2 (27 December 2026, tested locally only; Not yet tried live): with `KRUSGRAPH_SOURCE_CARDS2=1`, the seven source cards in `fabric_backend/sources/cards2/` (SuperOffice, Pipedrive, Visma.net ERP, Spiris, Visma Business, Shopify, NetSuite) are read by the ingest plan, and their customer and product masters by the match across systems, on invented tables (`tests/test_card2_source_cards.py`). No system's API was called, nothing was landed or mirrored in Fabric, and no card's field names were compared with a real tenant's tables; the Visma.net, Spiris and Visma Business names are from third parties.

SYS5 (28 December 2026, tested locally only; Not yet tried live): with `KRUSGRAPH_SOURCE_CARDS3=1`, the cards and packs for Odoo, Stripe, Adyen, WooCommerce and Dolibarr are read on invented rows in SQLite (`tests/test_sys5_source_cards.py`), and the suggested sums are compared with an answer key by a small DAX reader in the test (`tests/test_sys5_totals.py`), not by Power BI. No such system was called, nothing was landed in Fabric, no semantic model was created from these tables, and no table was compared with a real installation.

PAYDOC1 (29 December 2026, tested locally only; Not yet tried live): the facts about Stripe and Adyen were completed from docs.stripe.com and docs.adyen.com, read on that date. Not run: a shortcut to a storage account that Stripe's export writes to, a Settlement details report from an Adyen account loaded to a lakehouse, the suggested sums over such a table in Power BI, and the document link on real webhook rows. The payout check is counted on invented rows in SQLite (`tests/test_paydoc1_payout.py`). Not said by the documentation: Fabric as a destination of Stripe's export, the full column list of the exported files, a rule for currencies with three decimals at Stripe, and a unique column in Adyen's report.

FIRST3 (27 December 2026, tested locally only; Not yet tried live): the query /check shows for listing the columns of a lakehouse's SQL analytics endpoint or a warehouse has not been run in Fabric, and the paste from the SQL query editor's Copy menu has not been tried; the shapes are read from invented lists (`tests/test_first3_first_answer.py`).

SELFHOST5 (27 December 2026, tested locally only; Not yet tried live): the start check that refuses a self-hosted or single-tenant server without the complete Entra sign-in ([OPERATIONS.md](OPERATIONS.md) section 10) has been run in local processes with invented settings, not in a container host: how Azure Container Apps shows a revision that refuses to start, and that the reason can be read in its console log, have not been tried.

SELFHOST1 (27 December 2026, tested locally only; Not yet tried live): `KRUSGRAPH_TENANT_MODE=single` with `KRUSGRAPH_TENANT_ID`, and `KRUSGRAPH_SELF_HOSTED=1` ([OPERATIONS.md](OPERATIONS.md) section 10) have not been run in any tenant: no sign-in through a tenant's own endpoint with an app for one organisation, no on-behalf-of exchange in another tenant, no self-hosted container in a customer's subscription and no `deploy/krusgraph.sh --check` against such an app. The tests use invented tokens signed in the test and a faked network.

E2E1 (27 December 2026, tested locally only; Not yet tried live): one synthetic company in seven sources followed from the ingest plan to the drafts ([EXAMPLE-ONE-COMPANY.md](EXAMPLE-ONE-COMPANY.md)), with the drafted SQL run in SQLite (`tests/test_e2e1_one_company.py`). Nothing is called in Fabric. Not yet tried live: `same_across_systems` in `plan_backend` and `validate_plan` (`KRUSGRAPH_PLAN_MATCHES`) over landed schemas, the shared gold views and the payment view on Spark or the SQL analytics endpoint (about 14,500 characters since round REPAMT1; 155,000 before), rule L7's query against a mirrored ledger, the Fortnox pack on landed tables, and the semantic model's credit note sums in Power BI.

SECREV1 (27 December 2026, tested locally only; Not yet tried live): the size check before reading in the notebook drafts for bank, Peppol and SIE 4 files (`length` of `binaryFile`, `os.path.getsize` on the lakehouse's Files path) has run against a stand-in for Spark and local folders only (`tests/test_secrev1_input_limits.py` and the drafts' own tests), and no draft with a `$$` in a name has been run in Snowflake or Azure Databricks.

SWALL1 (27 December 2026, tested locally only; Not yet tried live): several switches on at once (`tests/test_swall1_all_switches.py`): the bank, Peppol, service desk and SIE packs read beside a schema's own pack, and the ingest plan's answer with several notebook drafts. Run on invented tables and SQLite only. Not yet tried live: a lakehouse in Fabric whose one schema holds both SAP tables and the flattened bank, Peppol or SIE tables.

SWALL2 (27 December 2026, tested locally only; Not yet tried live): the switches together ([SWITCHES.md](SWITCHES.md)), with the suite run with 82 and then 87 of them on. Not yet tried live: a create from the card in a chat client with `KRUSGRAPH_CONFIRM_WRITES` and `KRUSGRAPH_MCP_APPS` both on (the second click sends the dry run's token), `/app` with `KRUSGRAPH_STUDIO_SPLIT` beside `KRUSGRAPH_AUDIT` or `KRUSGRAPH_SWEEP`, a lakehouse whose one schema holds both SAP and Fortnox tables with `KRUSGRAPH_FORTNOX_PAYMENTS` on, and the bank and Peppol notebook drafts as a client receives them.

NBDOC1 (27 December 2026, tested locally only; Not yet tried live): the guide [USE-IN-A-NOTEBOOK.md](USE-IN-A-NOTEBOOK.md). Its cells ran on a local PySpark 4.1.4 with Delta Lake 4.2 and Python 3.13, its SQL cell on a stand-in in SQLite, and its two creating cells against invented answers. Nothing has been run in Fabric. The live check, on synthetic data in a workspace of your own:

1. New lakehouse with schemas, new PySpark notebook on Runtime 2.0, lakehouse attached. Run the `%pip` line of step 2 with the newest commit. Expected: the last lines say `Successfully installed`, and `import fabric_backend` works. Note whether `git` is there for the Git line, and how large a download the session accepts.
2. `from fabric_backend import seed; seed.seed(spark, "shop")`, then steps 3 to 7 as written. Expected: the outputs on the page. New here: what `spark.catalog` answers in Fabric for `schema="shop"`, for no `schema`, and for `database="other_lakehouse.shop"`; the counting queries in Fabric's Spark; files in the lakehouse's Files.
3. `in_notebook.small_wheel(...)`, then the wheel in an environment on Runtime 2.0 (full mode, then quick mode). Expected: the import works in a notebook with the environment attached and no `%pip`. Note whether the portal takes the full wheel (about 230 MB) too.
4. A Python notebook on kernel 3.12: the `%pip` line, then step 8. Expected: the page's output. New here: what `connect_to_artifact(...).query` returns for empty values and whole numbers.
5. The same `%pip` line on Runtime 1.3. Expected: `requires a different Python: 3.11`.
6. Step 9, the dry run and then the create under a new name. Expected: the dry run leaves the workspace unchanged; the create gives one API for GraphQL. Try `token_provider` with `pbi` as well. Then delete the item.

REPAMT1 (27 December 2026, tested locally only; Not yet tried live): the page "Amounts" on the report draft (`KRUSGRAPH_REPORT_AMOUNTS`), whose figures were worked out over invented rows by a small reading of the DAX in Python (`tests/fixtures/dax_eval.py`), not by Power BI; the guards on the bank, SIE 4 and Business Central sums; the shorter payment view, with the same rows as the longer one in SQLite only; the comparison of a SIE file with the ledger inside `validate_plan`, and the row keys on a register finding. Not yet tried live: creating the two-page report and opening it in Power BI, and creating the payment view on a warehouse, the SQL analytics endpoint and Spark.

HARDEN1 (27 December 2026, tested locally only; Not yet tried live): a lakehouse with a column whose name holds a control character has not been read in Fabric, so what the SQL analytics endpoint lists for such a column is not seen; nor has `sample_rows` over two schemas at once with SAP tables in one of them. The tests use invented schemas (`tests/test_harden1_control_names.py`, `tests/test_harden1_many_tables.py`, `tests/test_harden1_personal_columns.py`).

E2E2 (27 December 2026, tested locally only; Not yet tried live): a second synthetic company, SAP, Dynamics 365 Sales and a SQL Server export, followed from the ingest plan to the drafts ([EXAMPLE-SECOND-COMPANY.md](EXAMPLE-SECOND-COMPANY.md)), with the drafted SQL run in SQLite (`tests/test_e2e2_second_company.py`). Nothing is called in Fabric. Not yet tried live: the counts behind `KRUSGRAPH_LINK_CHECK` and `KRUSGRAPH_ROW_CHECKS` on a SQL analytics endpoint or a SQL warehouse, their time on large tables, and the shared gold views over a database matched with `KRUSGRAPH_OWN_MASTERS`.

GOLDSUM1 (28 December 2026, tested locally only; Not yet tried live): totals of the gold views and the semantic model draft behind `KRUSGRAPH_TRUE_TOTALS`, three SAP links and one key behind `KRUSGRAPH_SAP_LINKS`, and three accounting checks behind `KRUSGRAPH_ROW_CHECKS` ([EXAMPLE-SECOND-COMPANY.md](EXAMPLE-SECOND-COMPANY.md)). The view SQL, the rules of the silver notebook and the pipeline's check ran in SQLite and in memory (`tests/test_goldsum1_gold_totals.py`), and the silver notebook, the views' SELECTs and the check notebook on a local PySpark (`tests/test_spark_notebooks.py`). Nothing is called in Fabric. Not yet tried live: the notebooks in a workspace, creating and refreshing a materialized lake view with the `missing_links` column and with the subquery on the SAP company codes, the measures in Power BI, and the new checks on a SQL analytics endpoint and on large tables.

DPROD1 (28 December 2026, tested locally only; Not yet tried live): suggestions of data products behind `KRUSGRAPH_PRODUCT_SUGGESTIONS` ([DATA-PRODUCT-CATALOG.md](DATA-PRODUCT-CATALOG.md)), on invented rows in SQLite (`tests/test_dprod1_product_suggestions.py`). Nothing is called in Fabric. Not yet tried live: the counts on a SQL analytics endpoint, the answers in a chat client, the contracts in a catalog, and the tables of the source cards against a system.

DRAFTSUM1 (28 December 2026, tested locally only; Not yet tried live): the rules of `KRUSGRAPH_TRUE_TOTALS` in the drafts for Databricks, Snowflake and dbt, the T-SQL and semantic views, the shared customer, the drafted query, the analysis notebook and the agents' instructions; the check RC6 on `ACDOCA` behind `KRUSGRAPH_ROW_CHECKS`; and a payment that is in both a BgMax and a camt file ([PAYMENT-REFERENCES.md](PAYMENT-REFERENCES.md)). The drafted SQL ran in SQLite (`tests/test_draftsum1_totals.py`) and part of it on a local PySpark (`tests/test_spark_notebooks.py`). Nothing is called in Fabric, Databricks or Snowflake. Not yet tried live: a metric view and a semantic view whose source is a query, the pipeline's expectations that keep a row, `dbt build` on the marts, RC6 on a large `ACDOCA`, and whether a bank writes the BgMax serial number in `AcctSvcrRef`.

CLEAN1 (28 December 2026, tested locally only; Not yet tried live): the calm `/app` page behind `KRUSGRAPH_APP_CLEAN` ([STUDIO-VIEW.md](STUDIO-VIEW.md)) and the map's links that run between the tables, in Chromium on the sample shop and invented plans (`tests/test_clean1_app_shell.py`). Not yet tried live: the page on a person's own workspace, with its longer names, many tables, a create and its read-back.

APIDOC1 (28 December 2026, docs only; Not yet tried live): [The APIs Krusgraph calls in Fabric](ARCHITECTURE.md#the-apis-krusgraph-calls-in-fabric) and the additions to [SCOPES.md](SCOPES.md) describe calls read from the code (`tests/test_apidoc1_fabric_apis.py` checks that each one is there). Nothing was called in Fabric; the calls that have run against stand-ins only are named under TEXT1 below.

APPDL1, downloads (28 December 2026, tested locally only; Not yet tried live): the files behind `KRUSGRAPH_APP_DOWNLOADS` in `/app` ([STUDIO-VIEW.md](STUDIO-VIEW.md)) have not been made from tables in Fabric. The tests use the synthetic SAP demo and an in-memory Fabric (`tests/test_appdl1_app_downloads.py`). Not yet tried live: a file from a large lakehouse, how long the tables take to read again, and running the downloaded gold views' SQL in a Spark notebook.

OSSMIG1 (29 December 2026, tested locally only; Not yet tried live): with `KRUSGRAPH_MIGRATION_SEMANTIC=1`, a Snowflake semantic view, a Databricks metric view and dbt's `semantic_manifest.json`, each as it is and as an Ossie file, to `semantic_layer.model` ([MIGRATE-DATABRICKS-SNOWFLAKE.md](MIGRATE-DATABRICKS-SNOWFLAKE.md) section 4e). The files are written by hand for an invented shop, the Ossie files by the converters in `apache/ossie-converters` run on a developer's machine, and Fabric is SQLite (`tests/test_ossmig1_chain.py`). dbt's documentation site was not read; the manifest's form is from the package metricflow 0.214.0. No semantic view, metric view or dbt project in an account was read. To try, on test data, with `KRUSGRAPH_MIGRATION_TOOLS=1` too: 1. take the file from the platform (for dbt, `dbt parse`, then `target/semantic_manifest.json`) and export the tables and columns as section 2 says; 2. land the tables with mirroring or a Copy job; 3. `migration_plan` with the file in `export`: every key and link should be `not_counted`, and every name you know should be under `datasets`, `defines` or `not_used`; note anything that is in none of them; 4. `migration_compare` with `detail="full"`: compare its links and measures with the old platform's own list, one by one; 5. run three of the metrics on the old platform and the same measures in a test model made from the draft's files, one of them a count of a TRUE/FALSE column with empty values, and compare the numbers; 6. break one link on purpose in the landed copy and see that it leaves the draft; 7. note the size of a real manifest (over 512 KB is not opened) and whether the client sends it whole; 8. a source whose names differ in case or prefix after landing, and see which datasets match.

OSSMIG2 (1 January 2027, tested locally only; Not yet tried live): with `KRUSGRAPH_MIGRATION_SEMANTIC=1`, `KRUSGRAPH_MIGRATION_METRICS=1` and `KRUSGRAPH_MIGRATION_TOOLS=1`, a semantic layer's metrics as measures in `create_semantic_model` and compared in `migration_compare` ([MIGRATE-DATABRICKS-SNOWFLAKE.md](MIGRATE-DATABRICKS-SNOWFLAKE.md) section 4f). The SQL ran in SQLite, DuckDB 2.0.1 and Spark 4.3.0 on invented rows; the DAX was worked out by `tests/dax_reference.py`, written from Microsoft's pages. No DAX engine, no Snowflake or Databricks account and no Fabric was used. Two rules are not on a page that was read and are taken as so: SUM over rows that are all blank is blank, and DIVIDE with a blank numerator is blank. To try, on test data: 1. in a model's DAX query view, on a table with a column where every row is empty, run `EVALUATE ROW("a", ISBLANK(SUM('T'[empty])), "b", ISBLANK(DIVIDE(BLANK(), 2)))`: both should be True; 2. take a real semantic view as YAML (`SYSTEM$READ_YAML_FROM_SEMANTIC_VIEW`) and as SQL (`GET_DDL`), and a real metric view's YAML, and land their tables; 3. `create_semantic_model` with the file in `metrics`: compare `measures` and `not_carried_over` with the file, one by one, and note anything in neither; 4. the same call with `dry_run=false` under a new name, refresh once, and open the model: each measure should have its description and format, and no measure should show an error; 5. change one measure's DAX in the model by hand, make the dry run again and see it under `same_name`; `dry_run=false` should be refused and the model unchanged; 6. `migration_compare` with the file in `export` and `by` as a text column: run `source_sql` in the source and `dax` in the DAX query view, add both results to `before`, call again; every row should be equal or too small to tell; note each one that is not; 7. include a ratio whose divisor is zero for one group, a TRUE/FALSE column with empty values, and a text column with two spellings of one word: the last should hold its metrics back; 8. the T-SQL counts on a large table: note how long they take and what they use; 9. a currency format such as `#,0.00 \S\E\K` in a report: the code should stand after the number.

OSSIE2 (29 December 2026, tested locally only; Not yet tried live): an Ossie file and a Fabric semantic view counted by `validate_plan(ossie=...)`, the plan as an Ossie file from `review_plan(ossie=true)`, and the card behind `KRUSGRAPH_APP_OSSIE` in `/app` ([OSSIE.md](OSSIE.md)). The tests use synthetic rows and hand-written documents (`tests/test_ossie2_check.py`, `tests/test_ossie2_app.py`). To try live, on test data: 1. a semantic view saved from a lakehouse in Fabric, given to `validate_plan` unchanged; note every line under `not_read`; 2. a view with one relationship that is wrong on purpose, and see that it does not hold; 3. an Ossie file of about 200 KB through ChatGPT and Claude, to see whether the client sends it whole; 4. the plan's Ossie file opened in another Ossie tool; 5. COUNTA in a semantic model on a TRUE/FALSE column, against COUNT in the SQL endpoint; 6. the card in `/app` with a person's own file.

SKILLS1 (28 December 2026, tested locally only; Not yet tried live): the twelve job skills in `plugin/krusgraph/skills`. Their tool calls ran on the invented shop, SAP and four-system demos in SQLite with an in-memory Fabric (`tests/test_skills1_jobs.py`). Which skill Claude picks for a sentence was judged by reading (`tests/data/skill_triggers.json`), never measured with a model. `suggest-data-products` ran with `KRUSGRAPH_PRODUCT_SUGGESTIONS` off and on. Not yet tried live: any of the skills in a Claude session on a Fabric workspace, the upload of the plugin to claude.ai with these skills, and whether `${CLAUDE_PLUGIN_ROOT}` resolves there (each skill repeats the four rules it cannot be without).

SWALL3 (28 December 2026, tested locally only; Not yet tried live): `ingest_plan_draft` and `cost_sweep` at `/mcp/read`, the listing with `KRUSGRAPH_SHORT_SCHEMAS`, and the manifests of the packs behind switches ([SWITCHES.md](SWITCHES.md), [PACKS.md](PACKS.md)). Nothing is called in Fabric: `cost_sweep` ran on recorded shapes with invented names, and the packs on invented rows in SQLite (`tests/test_swall3_read_tools.py`, `tests/test_swall3_short_schemas.py`, `tests/test_swall3_gated_manifests.py`). Not yet tried live: `cost_sweep` through `/mcp/read` on a real endpoint, a client that draws its own form from the shorter schemas, and the session count at `/mcp/connect`.

LEFT1 (28 December 2026, tested locally only; Not yet tried live): columns named `TABLE~FIELD`, the size of a model draft, the totals of `answer_query_draft`, `requirements_draft` and the preview of answers behind `KRUSGRAPH_TRUE_TOTALS` ([CURRENCY-AND-UNITS.md](CURRENCY-AND-UNITS.md)), and the next choice under the download card in `/app`. The drafted SQL ran in SQLite (`tests/test_left1_answer_totals.py`, `tests/test_left1_tilde_columns.py`) and the page in Chromium (`tests/test_left1_next_choice_browser.py`). Nothing is called in Fabric. Not yet tried live: the drafted queries on a SQL analytics endpoint, a source with `TABLE~FIELD` columns in a lakehouse, and the `%pip` line with GitHub's archive in a scheduled notebook.

SYSPAGE1 (28 December 2026, docs; Not yet tried live): the first step on each page under [krusgraph.com/docs/systems](https://krusgraph.com/docs/systems) ran on invented rows on a developer's machine only (`tests/test_syspage1_system_pages.py`). None of the ways into Fabric on those pages was run, and no source system was read.

SYSPAGE2 (28 December 2026, tested locally only; Not yet tried live): the deeper cards behind `KRUSGRAPH_SOURCE_CARDS2` and `KRUSGRAPH_REGISTERS` and the pages for SuperOffice, Pipedrive, Visma.net, Spiris, Visma Business, Shopify, NetSuite, Peppol, GLEIF, Enhetsregisteret and Monitor ERP in [docs/systems](systems/). Their examples are invented rows in SQLite (`tests/test_syspage2_systems.py`). Not yet tried live: a table landed in Fabric from any of these systems, its real column names after landing, and the match on them.

LINKR1 (28 December 2026, tested locally only; Not yet tried live): R4 counts the column's own table among the tables a role or an abbreviation fits, so `transaction.tranid` is no link to `transactionline`. To try: `plan_backend` on a lakehouse with a header table and its line table, where the header has a short own number; the number is not linked, and the line's link to its header is as before.

MESH1 (28 December 2026, docs; Not yet tried live): the examples on [Domain-driven design for data](https://krusgraph.com/docs/concepts/domain-driven-design-for-data) and [Data mesh on Microsoft Fabric](https://krusgraph.com/docs/concepts/data-mesh-on-microsoft-fabric) ran on a made-up company's rows in SQLite (`fabric_backend/mesh_pages.py`, `tests/test_mesh1_pages.py`). No Fabric domain, workspace assignment, endorsement or shortcut was made or read, and `domain_draft` has not been run in Fabric.

FIX6 (29 December 2026, tested locally only; Not yet tried live): six corrections on invented rows (`tests/test_fix6_*.py`). To try: `validate_plan` on a lakehouse, where `data_products.suggestions` is filled on the server, which has no PyYAML; `domain_draft` with and without `check_rows`, which gives the same names, and once with your own `domains`; `plan_backend` on tables keyed by `rowid`; `requirements_draft` with "Quantity per product"; and `krusgraph plan --strict` in a job on a source with no keys, which ends with exit code 7.

FIX7 (29 December 2026, tested locally only; Not yet tried live): `krusgraph plan` and the Stripe pack on invented rows (`tests/test_fix7_*.py`). To try: `krusgraph plan --strict` in a job on a source where one table cannot be read or is too slow, which should end with exit code 8 and name the table; and, with `KRUSGRAPH_SOURCE_CARDS3` on, `plan_backend`, `validate_plan` and `semantic_model_draft` on a folder that Stripe's data export wrote. The export's names come from the query pages of docs.stripe.com: Stripe shows the full list of columns only to a signed-in account, and the diagrams on the pages were not read.

TOPICS1 (29 December 2026, tested locally only; Not yet tried live): topic drafts and AI instructions for a semantic model, behind `KRUSGRAPH_TOPICS`, on the invented shop and SAP rows (`tests/test_topics1_topic_drafts.py`). Microsoft's pages were read on that date; nothing was saved to a model, Microsoft's context-authoring skill was not run, and no question was asked of Copilot. To try, on a test model in a workspace on an F capacity: `semantic_model_draft` with `topics=true` and `validate=true` on the source of a model made with `create_semantic_model`; `app_readiness` on that model; paste the prompt with one approved draft into the context-authoring skill and see whether it takes the title, summary, keywords and body as they are; then ask the same three questions before and after, as a Contributor. Which skill a model picks for "make my model ready for Copilot" was judged by reading only.

COPREAD1 (1 January 2027, tested locally only; Not yet tried live): who can ask AI about a model, behind `KRUSGRAPH_AI_REACH`, on the shop sample and invented Power BI answers; lost leading zeros, behind `KRUSGRAPH_LOST_ZEROS`, on invented rows in SQLite and DuckDB. Not run: the statements on a SQL analytics endpoint, the clicks in Fabric, the REST call, and an Excel shortcut. To try, in a test workspace with invented data:

1. Turn both switches on for a test server and sign in as a person with write permission.
2. Run `create_semantic_model` as a dry run. Read `ai_reach`: the sentences, the clicks and the REST call. The card shows one line beside Create.
3. Create the model. The REST call now has the model's id. Open the model's settings in Fabric and check that **Explore and AI access** and the setting's name are as the answer says.
4. Run `verify_build` on the model. The note should say that nobody has changed the setting. If it says "not read", note the reason.
5. Turn the setting off in Fabric and run `verify_build` again. The note should say that it is turned off, and the line's state should be the same. Then turn it on by hand.
6. Run `verify_build` as a person with only read permission on the model. The note should say that the setting was not read.
7. Put a workbook with a column `001245`, `001246` and so on, formatted as text, in a lakehouse folder, and make a table of it with a shortcut and the Excel transformation. Write down the column's type and if the zeros are left: Microsoft does not say if the format helps.
8. Land a second table with the same keys as text, and run `validate_plan`. Read `lost_zeros`: the count, the state, and the list under `from_excel_files`. Run the answer's `sql` and the expression yourself in the SQL analytics endpoint and compare the counts.

## Renewal watch (RENEW1, 29 December 2026)

Run in tests against a fake Marketplace API only; not run against Microsoft. The steps need the publisher's own test
purchase with recurring billing off, and its end day as the Microsoft 365 admin center shows it. Write no tenant,
subscription or organisation in this file.

| # | Step | Expected | Result | Date |
| --- | --- | --- | --- | --- |
| 1 | Set `KRUSGRAPH_RENEWAL_WATCH=1` beside `KRUSGRAPH_MARKETPLACE=1` and `KRUSGRAPH_METRICS_TOKEN`, and restart. Wait two minutes, then open `/privacy` | No line `renewal watch:` in the console log: Get subscription answered. `/privacy` says that the renewal watch is switched on | | |
| 2 | Before 2 January 2027: open `/admin/customers` with the token | The purchase under *Renewal off*, "Renewal off, ends 9 January 2027", or the day before (Learn calls `endDate` the last valid day), "Notice: due" seven days before that day, and no `renewal_off` in the console log | | |
| 3 | Press **Draft mail**, then **Copy mail** in both languages | The right day, free trial or subscription as it is, "is off" and not "turned off", blanks for the names, and the text on the clipboard | | |
| 4 | From 2 January 2027 (the day step 2 showed), after the next sweep | One console line `{"krusgraph":"billing","event":"renewal_off",...}`, `kind` as the purchase is, one card if the webhook is set, and "Notice: sent" on the page | | |
| 5 | Restart the server and wait for the next sweep | No second `renewal_off` | | |
| 6 | Turn recurring billing on in the admin center; restart and wait two minutes | One `renewal_on_again`, and the purchase is gone from *Renewal off* | | |
| 7 | Turn it off again; restart and wait two minutes | The purchase is back in the list, now with "Renewal was turned off", and no new `renewal_off` in this term | | |
| 8 | After the end day | The webhook's Unsubscribe has come, and the purchase is in neither *Renewal off* nor *Microsoft's last answer*. If it has not come: a mark there, and the day it came, if it does | | |

## Limits moved here from the guides (TEXT1, 28 December 2026)

The guides and the website say what a part does. What has not been tried is said here. These lines stood in the guides
until this date and are moved, not resolved.

- **Fabric calls run against stand-ins only:** Delete from Fabric and removing a schedule (`product_life.py`,
  `keep_fresh.py`), running and scheduling a pipeline (`pipeline_jobs.py`), `sweep_apply`, Archive and Restore
  (`archive.py`), the OneLake calls (`csn_onelake.py`, `lifecycle.py`) and the data agent's own address
  (`KRUSGRAPH_AGENT_PANE`).
- **Not run in Fabric:** the switches `KRUSGRAPH_DLK1`, `KRUSGRAPH_GUID1`, `KRUSGRAPH_BIN2`, `KRUSGRAPH_BANK_FILES`,
  `KRUSGRAPH_DB_EXPORT`, `KRUSGRAPH_ID_CHECKS`, `KRUSGRAPH_REGISTERS` and `KRUSGRAPH_MIGRATION_TOOLS`; the payment
  reference views; the SIE, bank, Peppol and Zendesk drafts; the advanced analytics and analysis notebooks; the health
  history, its alerts, its semantic model and report; the drift monitor; `cost_sweep`; the guide to Krusgraph in a
  notebook; the two example companies; the tutorial on public data.
- **Not read by the app in Fabric:** a real mirrored database (Azure SQL, Snowflake, open mirroring) or SAP data mirrored
  through SAP Datasphere. The landing shapes, the `~` names and the CSN reader are tested on synthetic files.
- **Not run on the source system:** SAP, Dynamics 365 and Business Central, Salesforce, Younium, Fortnox, Visma,
  ServiceNow, Zendesk, Odoo, Stripe, Adyen, WooCommerce, Dolibarr and a customer's Qlik; Databricks and Snowflake (mocked at their APIs); dbt on the generated files.
- **Local server:** SQL Server on Windows with Windows sign-in, and Claude Desktop starting the server.
- **Database export:** any SQL Server but 2022, any PostgreSQL but 16, Azure SQL, a managed PostgreSQL service and a
  customer's database.
- **Source types:** a Snowflake database, a mirrored Snowflake database, a mirrored Azure Databricks catalog and a
  mirrored catalog for Unity Catalog: the item types, routes and `sqlEndpointProperties` follow Microsoft's published REST
  specification, and a live run of them is pending (this stood in the README).
- **Clients not tried:** Microsoft 365 Copilot, Copilot in Teams, Copilot Studio, Azure AI Foundry and Codex. So neither
  has `/mcp/read` with an agent built in Foundry or Copilot Studio, which address Copilot Studio registers, nor the known
  issues Learn lists for MCP tools there. How the cards show in other MCP clients than Claude, and where Claude on the
  web, in the desktop app and on mobile lists the prompts, is not seen.
- **Asking from Microsoft's Copilot:** a data agent, semantic model or report that Krusgraph built, asked from Microsoft
  365 Copilot or Teams, end to end; the requirement notes from a Copilot Workspace, end to end; alerts with Fabric
  Activator.
- **Joule:** no route from SAP Joule to Krusgraph, through Copilot Studio or over Agent2Agent, is tried or confirmed.
- **Conditional Access:** a sign-in to Krusgraph under a customer's policy.
- **Data not run on:** output from Business Process Solutions, data from Monitor ERP (its integrations page was not
  opened), and dictionary, text and customizing tables from an SAP system.
- **Other tools on what Krusgraph built:** Measure Killer on a model Krusgraph created, a board or dashboard tool on a
  built item, the SQL of the page about one source for boards, and an Ossie file in another Ossie tool.
- **Apps:** the generated Rayfin files deployed to Fabric or opened in a browser, an app published from a `blankapp`
  project, reading through the Rayfin browser client (it needs `Item.Execute.All`), and the edge function deployed.
- **Reports and reading back:** the look of round n151 (row 39) in a live report; a review file read back from the
  workspace, or carried between the item and an assistant; `fixes=true` on a live workspace; `compare_semantic_model` on
  the generated dbt model; whether a report draws a WEBP picture; `publish_catalog` past its own guard.
- **Ontology and requirements:** the shared ontology across systems and its notebook, sent to Fabric; the ontology
  agent's own checks compared with `validate_plan` on the same data; the loop from a pasted requirement to the read-back.
- **The skill plugin** installed from GitHub.
- **Operation:** the recovery plan, and the token sweep's timer against Azure Table Storage.
- **Clients at `/mcp/connect`:** Claude Code and ChatGPT; the token and the form of `confirm_token` and `isError` in a
  live client.
- **Self-hosting:** the steps in a tenant other than the maintainer's, the single-tenant sign-in, the self-hosted mode,
  an internal-only network and another Log Analytics workspace.
- **Guests:** the guest trial with a guest, and `Krusgraph.Modeler` in a customer's tenant.
- **Pages of vendors not opened when a pack or card was written:** help.sap.com and api.sap.com, the Salesforce Help
  article on queues, Younium's, ServiceNow's, Fortnox's, Visma's and Oracle's own pages, docs.snowflake.com,
  docs.databricks.com, iso20022.org, Bankgirot's BgMax manual, docs.peppol.eu, SIE 4C, the API
  documentation of Odoo, WooCommerce and Dolibarr, and the documentation site of Klarna. Each pack's or card's source
  entries keep the flag.

CONSENT1 (29 December 2026, tested locally only; Not yet tried live): the answer of kind `consent` without a `scope`, with `approval_link`, `message_to_admin` and `help`, was made from an invented refusal by Microsoft Entra. Not run: a sign-in from an organisation that has not approved the app, and an administrator opening the link from the answer.

ORGLOG1 (29 December 2026, tested locally only; Not yet tried live): with `KRUSGRAPH_ORG_LOG=1`, the row per organisation and the page `/admin/organisations` ([USAGE.md](USAGE.md#which-organisations-have-used-it-adminorganisations)). The counting, the page, the changes and the sweep were run against the in-memory store and invented tenant ids (`tests/test_orglog1_organisations.py`). Nothing in it is a Fabric call. Not run: against the Azure table, with two replicas in Azure, the write when a replica is stopped, and the sweep after 30 and 180 real days.

COACH1 (29 December 2026, tested locally only; Not yet tried live): three ways on when a person comes back to the same place, behind `KRUSGRAPH_STUCK_COACH` with `KRUSGRAPH_MCP_APPS`, on the invented shop and a fake Fabric (`tests/test_coach1_stuck.py`, ten whole conversations). To try, signed in, on a test workspace: (1) ask twice for a lakehouse that is not there; expect A, B and C the second time, the workspace's name in A, and that prompt to lead to the list of sources. (2) `validate_plan` twice on tables where a key repeats; expect "See what repeats" with the table's name. (3) The start card on a workspace whose capacity is paused, then Check again; expect the text for the capacity's administrator as a button. (4) The same at `/mcp/read`; expect no creating step. (5) A second person in the same organisation makes the first mistake once; expect no offer. (6) The prompt "I am stuck" in the client's prompt menu. (7) See whether the assistant passes the options on, and in which words, in Claude on the web, on a phone and in a client that shows only text. Not known: how often two replicas delay the offer.

ERCLEAN1 (29 December 2026, tested locally only; Not yet tried live): the cards without purple and the map's corrected legend, words and long names, drawn in Chromium under a fake host on invented plans of 7, 15 and 24 tables (`tests/test_erclean1_clean_map.py`). Not run: in Claude, in the ChatGPT app, or in the Model editor in Fabric. To try: `validate_plan` on a test schema where a key repeats; expect white tables with a grey border, green lines with a check mark and their columns, an amber line that says "! key repeats" and the same words in the legend, and the same in the host's dark theme.

SAPMOD1 (1 January 2027, tested locally only; Not yet tried live): three more modules of the SAP pack behind `KRUSGRAPH_SAP_MODULES` (inventory, the warehouse in SAP EWM, production) and six row checks (RC7 to RC12, with `KRUSGRAPH_ROW_CHECKS`), on four invented samples in SQLite (`tests/test_sapmod1_modules.py`, `python -m fabric_backend.sap_modules_demo`). Every table, key and link names a page of SAP Help Portal read on 1 January 2027; none was compared with an SAP system, and the samples are written from the pack, so they show what the checks say and not that the pack is right. Three things rest on less than a table's own definition: the key of `/SCWM/ORDIM_O` and of the `/SCDL/` tables (the identity SAP's API and DataSources name), the columns of `AFRU` and `RESB` beyond their keys (read from two export structures), and `AFPO` and `RESB` keys (read in the portal's search result, the page itself did not open). Not in the modules, because no page read states a key: `T156`, `MCHB`, `STKO`, `STPO`, `/SCWM/QUAN`, `/LIME/NQUAN`, `/SCWM/AQUA`, `/SCWM/HUHDR`, `/SCWM/HUREF`, `/SCDL/DB_REFDOC`; so there is no link from a warehouse request to the ERP delivery, from a task to its request, or to stock per bin. Not run: in Fabric, on a lakehouse with landed EWM tables, on T-SQL or Spark (the six statements ran in SQLite only), on real MATDOC rows (whether the signed quantity column is `STOCK_QTY` or `STOCK_QT`: two SAP pages spell it differently). To try, with both switches on, on a test schema holding `MSEG` and `MKPF` or `SCWM_ORDIM_C` and `SCWM_WHO`: `plan_backend`, expect the keys with the rule `SAP pack`; `validate_plan`, expect `row_checks` with RC7 on `MSEG` and the count of lines whose `SHKZG` is `H`.

SAPMIG1 (2 January 2027, tested locally only; Not yet tried live): behind `KRUSGRAPH_SAP_MOVE`, a move from SAP ERP to SAP S/4HANA seen from two schemas of landed tables: the mapping of old tables and columns to new ones in `sap_pack_draft`, the comparison of counts and totals in `validate_plan`, the items that read a changed table in `lineage`, and tables from SAP BW recognised by name; on one invented company in SQLite (`tests/test_sapmig1_move.py`, `tests/test_sapmig1_bw.py`, `python -m fabric_backend.sap_move_demo`). Every row of the mapping names the section of SAP's Simplification List for SAP S/4HANA 2023 it was read in, and every SAP BW naming rule a page of SAP Help Portal, all read on 2 January 2027; no row was compared with an SAP ERP, SAP S/4HANA or SAP BW system, and no table copied from one was read. The invented rows are written to fit the mapping, so they show what the answers say and not that the mapping is right. The mapping covers eleven sections of the list, not the list; column lengths are not compared, because the schema read gives type names only; a custom field is known by its name (ZZ or YY) alone. Not run in Fabric: the two-schema read through a SQL analytics endpoint, the counting statements in T-SQL on real volumes, and `lineage` on real item definitions.

SAPCHK1 (1 January 2027, read on help.sap.com and tested locally only; Not yet tried live): the five oldest modules of the SAP pack (order to cash, procure to pay, finance, pricing, business partner) compared with pages of SAP Help Portal, claim by claim (`tests/test_sapchk1_recheck.py`, the counts in `docs/SAP.md`). 61 of 232 claims cite a page that states them; 171 were not found on a page, 23 of those with a page that states part. Nothing was compared with an SAP system: a page that agrees with the pack shows what SAP writes, not what a system holds. The pages are table lists in SAP's support content, fields of origin of BW DataSources, ABAP examples and application pages; none is a table's Data Dictionary definition. Not read: api.sap.com (refused by the network policy, tried once), community.sap.com and learning.sap.com (refused), SAP Notes, the Simplification List for 2025 (not found in the portal's search; the list for 2023 Feature Pack Stack 3 was read), and two pages that did not open (a field list of SAP Customer Activity Repository and the pages of the SAP Fieldglass add-on). No page found for: any key of the business partner and address tables and the name of their client column, the keys of `BSID`, `BSAD`, `BSIK`, `BSAK`, `BKPF`, `BSEG`, `CSKS`, `CEPC`, `SKA1`, `SKB1`, `T001`, `TVKO`, `VBRK`, `VBRP`, `VBEP`, `VBPA`, `VBFA`, `EKET`, `EKBE`, `EBAN` and `PRCD_ELEMENTS`, and the document category values of `VBFA` in SAP S/4HANA. To try on a test schema with `VBAK` and `VBAP`: `sap_pack_draft`, expect the source of `VBAK` to be a page under help.sap.com/docs with `fetched` true; `validate_plan` is still the only check against rows.

ANALYS1 (1 January 2027, run locally only; Not yet tried live): the forecasting and grouping code of the generated notebooks (`advanced_stages.py`, `analysis_notebook.py`) on the synthetic SAP demo (`sap_demo36`) and the shop sample, with pandas 2.3.3, scikit-learn 1.10.0 and, for A7, A8 and A3, a local PySpark 4.0.1 with statsmodels (`tests/test_aa1_advanced_stages.py`, `tests/test_spark_notebooks.py`, `tests/test_analys1_docs_pages.py`). Not run in Fabric: any of the notebooks after these corrections (whole weeks only, the stop on mostly empty weeks, the stop on customers that do not differ, the header key counted before the read, whole months in A7, the customers in a fixed order in A8), MLflow's logging and PREDICT, and the editor's Advanced analytics section with the regenerated templates (`advancedStages.generated.ts`). CI's test job has no scikit-learn, so the backtest and k-means checks are skipped there; the pandas-only checks run in the notebooks job. To try on a test workspace: create and run the three forecast stages on a table that ends mid-week, and expect the printed line "The week that starts … is left out"; load one header row twice and expect the A7 notebook to stop with "… more than once".

IOT1 (1 January 2027, tested locally only; Not yet tried live): links through a machine and a time behind `KRUSGRAPH_TIME_LINKS`, on the invented factory of `fabric_backend/factory_demo.py` ([FACTORY-LEAD-TIME.md](FACTORY-LEAD-TIME.md)). Run: the plan, the counting statements, the drafted view's SELECT and the waiting and work queries, all in SQLite with `DATEDIFF` and `DATEADD` rewritten for it (`tests/test_iot1_factory.py`); the hosted `suggest_relationships`, `create_views` and `analysis_plan` with the connection replaced by that SQLite. Not run: the same T-SQL on a SQL analytics endpoint or a warehouse (`CREATE OR ALTER VIEW` with two CTEs, `LAG` over a partition, `DATEDIFF`/`DATEADD` by the minute, `COUNT(DISTINCT CONCAT(...))`); the sample's notebook in Fabric (it writes timestamp columns from text); an eventstream or an eventhouse copy as the source of the readings (read on Learn only); the local server, which is not wired; readings by the second, where the view may be slow; an agent in Copilot Studio asking the question. Known and left as it is: `suggest_relationships` lists an order's line number against the reading ids as a candidate (three distinct values). To try, in a test workspace with invented data: run the sample notebook with `DRY_RUN = False`; with the switch on, `suggest_relationships` on `iot+m3+sfdc` and expect one `time_links` candidate with 0 of 6 machines written the same and 6 of 6 after normalising; `create_views` with the entry and `shift_minutes` 60 and expect 3,244 rows in `krusgraph.vw_m3_mo_operation_readings` after `dry_run=false`; `analysis_plan` with the entry and expect WC02 to stand out.

DSO1 (1 January 2027, tested locally only; Not yet tried live): "who pays late, and who do we call first" behind `KRUSGRAPH_LATE_PAYERS`, on the invented ledger of `fabric_backend/late_payers_demo.py` in two shapes (an invoice table with payments, and SAP's `BSID`/`BSAD`/`KNB1`/`KNA1`/`BKPF`). Run: the counting (`fabric_backend/late_payers_core.py`, plain Python) on both shapes, with the same lists from both; every cell of the drafted notebook as written, with `spark.sql` answered by SQLite (`sha2` and `lower` supplied by the test) and `WRITE_OUTPUT = False`; the hosted `analysis_plan` and `analysis_notebook_draft` with the connection replaced by that SQLite, switch off and on (`tests/test_dso1_late_payers.py`); the same cells on a local PySpark 4.0.1 for both shapes, writing the two tables as parquet, marking them, replacing them on a second run and refusing a table of the same name without the mark (`tests/test_spark_notebooks.py`). Not run: the notebook in Fabric (so not Delta with `overwriteSchema`, the table property on a Delta table, a lakehouse without schemas, or the driver's memory near `MAX_LINES`); a real SAP ledger (dates as `DATS` or as dates after a copy tool, amounts as decimals, `NETDT` present, a client column, several company codes); `ACDOCA` as the source (not supported: use the invoice shape); the order's terms in SAP (not read); the local server's two tools beyond import; the editor in Fabric, which is not wired. Not read on an SAP page: which of `ZBD1T`, `ZBD2T` and `ZBD3T` gives the net due date. The notebook's rule (the last one filled, or `NETDT` where the table has it) is its own and the docs page says so; compare with a few invoices in the system. The rule did better than "most overdue first" on the sample's SEK list in the look back, and the sample was written to contain that case; on a real ledger this is unknown. To try, in a test workspace with invented or masked data: land `BSID` and `BSAD` (or an invoice and a payments table), turn the switch on, call `analysis_plan` and expect `late_payers.readiness` `ready`; call `analysis_notebook_draft` with `A2`, import the notebook, check the names in the first cell, run it with `WRITE_OUTPUT = False` first; compare three invoices' due dates and one customer's overdue amount with the source system; then run with `WRITE_OUTPUT = True` and expect `late_payers_customers` and `late_payers_open_invoices` in the schema `krusgraph_analysis`.

EVID1 (1 January 2027, tested locally only; Not yet tried live): the joins that views make as evidence for a link, and one trail per link, behind `KRUSGRAPH_LINK_EVIDENCE`, on an invented company of three systems with ten views in SQLite and on the SAP-shaped sample, the shop and the four-system sample (`tests/test_evid1_link_evidence.py`). Not run: the read of view definitions (`sys.sql_modules`, with `INFORMATION_SCHEMA.VIEWS` as the fallback) against a Fabric warehouse, a lakehouse's SQL analytics endpoint or a SQL database; a source with hundreds of views; views written in Spark SQL. To try, in a test installation with the switch on and a test schema that has views: (1) `suggest_relationships`; expect a part `link_evidence` whose summary counts the views found and read, each view it could not read named with a reason, and no literal or SQL text of a view anywhere in the answer. (2) Write one view that joins two tables on columns whose names do not match; expect that join as a candidate with its count and a trail. (3) Write one view that joins wrongly; expect "use and rows disagree". (4) `validate_plan`; expect a trail for each link, those with something against them first. (5) Sign in as a person who may not see view definitions; expect the answer to say so and the rest unchanged. (6) Note how long the two calls take with the switch off and on.

SAPMORE1 (2 January 2027, read on help.sap.com and tested locally only; Not yet tried live): four more modules of the SAP pack behind `KRUSGRAPH_SAP_MODULES` (the classic warehouse of SAP ERP, shipments and handling units, quality and batches, cost postings and credit) and ten row checks (RC23 to RC32, with `KRUSGRAPH_ROW_CHECKS`), on four invented samples in SQLite (`tests/test_sapmore1_modules.py`, `python -m fabric_backend.sap_modules_more_demo`). Every table, key and link names a page of SAP Help Portal read on 1 or 2 January 2027; none was compared with an SAP system, and the samples are written from the pack, so they show what the checks say and not that the pack is right. Several things rest on less than a table's own definition: the keys of `VTTK`, `VEPO`, `COBK`, `UKMBP_CMS_SGM` and `UKM_TOTALS` (SAP's pages list the fields and do not call them the key), the delivery column of `VTTP` (named on an interface page), the columns of `QALS` beside the lot number (read from SAP's extract for usage decisions), and the columns of `LTAK`, `LTAP` and `LQUA` beyond their keys (read from two example programs on SAP's support pages). Whether the amounts of `COEP` carry a sign for credits was not on a page read; the sample writes a minus and RC29 only counts. The meaning of `UNVEL` in `VEPO` is given by one field label. To try: a landed copy of each module's tables from an SAP ERP or SAP S/4HANA system, `validate_plan` with both switches on, and a comparison of each key and link with the system's own dictionary; a source with both kinds of warehouse; `sap_pack_draft` on such a source, to see that the answer still names what it leaves out.

SAPMORE2 (2 January 2027, read on help.sap.com and tested locally only; Not yet tried live): three more modules of the SAP pack behind `KRUSGRAPH_SAP_MODULES` (projects with `PROJ` and `PRPS`; purchase requisitions, where `EBAN` was in the pack and a link, traps and counts are added; foreign trade data with `EIKP` and `EIPO`), nine row checks (RC33 to RC41, with `KRUSGRAPH_ROW_CHECKS`), ten links from an inspection lot (`QALS`) and a quality notification (`QMEL`) to what they were made for, one sentence in the `sap_pack_draft` summary when a source holds both kinds of warehouse, and two more steps in the shortening of that answer, on three invented samples in SQLite (`tests/test_sapmore2_modules.py`, `python -m fabric_backend.sap_modules_more2_demo`). Every table, key and link names a page of SAP Help Portal read on 2 January 2027; none was compared with an SAP system, and the samples are written from the pack. Several things rest on less than a table's own definition: the keys of `PROJ` and `PRPS` (SAP's pages read a row by the internal number and do not call it the key; one page prints the table of the WBS fields as PSPR where the others say PRPS), the column `AUFK.PSPEL` (named on an extractor page and in an example program), the columns of `QALS` and `QMEL` that the ten links use (each from one page that lists fields), and `EIKP` and `EIPO`, whose pages describe SAP ERP: whether a given SAP S/4HANA system still fills them was not on a page read. That an operation without an actual finish means unfinished work is the sample's own reading of late. A draft over the tables of every module at once (50 tables in one source) is 147,647 characters whole and 50,053 as sent, with every link and table on one line each and the rest named under `left_out`; that size was measured on the samples' columns only, and a real source with more columns per link can be larger. To try: a landed copy of the Project System tables, of `EBAN` with `EKPO`, and of `EIKP` and `EIPO` with deliveries and billing documents from an SAP ERP system, `validate_plan` with both switches on, and a comparison of each key and link with the system's own dictionary; the same on SAP S/4HANA, to see whether the foreign trade tables hold rows there; `sap_pack_draft` on a source with many modules.

SAPPLANT1 (2 January 2027, read on help.sap.com and tested locally only; Not yet tried live): `sap_pack_draft` lists each source once and points to it by id, and says under `left_out` what it shortened (`tests/test_sapplant1_draft_room.py`, on the seventeen-table and the 45-table SAP samples in SQLite); the production module gains `AUFK`, `AFVC`, `AFVV` and `CRHD` and a maintenance module holds `QMEL`, `QMIH`, `AFIH`, `EQUI`, `EQUZ`, `ILOA` and `IFLOT`, behind `KRUSGRAPH_SAP_MODULES`, with row checks RC13 to RC22 and two invented samples (`tests/test_sapplant1_modules.py`, `python -m fabric_backend.sap_plant_demo`). None of it has been run in Fabric or compared with an SAP system, and the samples are written from the pack, so they show what the checks say and not that the pack is right. Four things rest on less than a table's own definition: nine of the eleven keys are the fields a page names as identifying the row or reads the table by, without the word key (each table's note says so); `MANDT` on the new tables follows the pack's convention and was read for `AFVC` only; the breakdown duration and its unit are printed under two pairs of names (`AUSZT` with `MAUEH`, `AUSZT1` with `SUNIT`), and RC20 reads whichever pair the table has; and RC21 (one stop on two notifications) is this project's own count, with no SAP page behind it. The link through a machine and a time was run on two prepared tables of the maintenance sample, where a date and a time are already one timestamp and the machine has the plant's own name; on SAP's own columns (date and time apart, equipment number against work centre) it needs that preparation first. To try: land `AUFK`, `AFKO`, `AFVC`, `AFVV`, `AFRU`, `QMEL`, `QMIH`, `EQUI` and `EQUZ` from one system in a lakehouse, turn the two switches on, run `plan_backend` and `validate_plan`, and compare every key and RC13 to RC22 with counts made in SAP.

VALUE2, delivery days (2 January 2027, tested locally only; Not yet tried live): "do our suppliers deliver when they say" behind `KRUSGRAPH_SUPPLIER_LEAD_TIMES`, on the invented company of `fabric_backend/lead_times_demo.py` as SAP's `EKKO`, `EKPO`, `EKET` and `EKBE`. Run: the counting (`fabric_backend/lead_times_core.py`, plain Python); every cell of the drafted notebook as written, with `spark.sql` answered by SQLite and `WRITE_OUTPUT = False`; the hosted `analysis_plan` and `analysis_notebook_draft` with the connection replaced by that SQLite, switch off and on (`tests/test_value2_lead_times.py`). Not run: the notebook in Fabric or on any Spark (so not the write of its three tables, the table property, a lakehouse without schemas, or the driver's memory near `MAX_LINES`); a real SAP system (dates as `DATS` or as dates after a copy tool, quantities as decimals, several clients, an order history with one row per account assignment, which would count a receipt once per assignment); scheduling agreements and contracts, which are only counted by category; order confirmations (`EKES`), which are not read; CDS views instead of the tables; the local server's two tools beyond import; the editor in Fabric, which is not wired. The notebook's own choices, to compare with a few order lines in the system before the list is used: receipts fill schedule lines in date order; a cancellation is taken off the receipt before it; a line without the goods receipt indicator expects no goods; the promise is the schedule line's delivery date. The simple count and the rule gave different orders of suppliers on the sample, and the sample was written to contain those cases; on real orders this is unknown. To try, in a test workspace with invented or masked data: land the four tables, turn the switch on, call `analysis_plan` and expect `supplier_lead_times.readiness` `ready`; call `analysis_notebook_draft` with `LEAD_TIMES`, import the notebook, check the names and choices in the first cell, run it with `WRITE_OUTPUT = False` first; compare five order lines' dates and quantities with the purchase order history in the system; then run with `WRITE_OUTPUT = True` and expect `lead_times_suppliers`, `lead_times_supplier_items` and `lead_times_open_lines` in the schema `krusgraph_analysis`.

VALUE2, still stock (2 January 2027, tested locally only; Not yet tried live): "what lies still in the warehouse" behind `KRUSGRAPH_STILL_STOCK` with `KRUSGRAPH_SAP_MODULES`, on the invented company of `fabric_backend/still_stock_demo.py` as SAP ERP's `MKPF`, `MSEG`, `MARD` and `MBEW` and as SAP S/4HANA's `MATDOC`. Run: the counting (`fabric_backend/still_stock_core.py`, plain Python); every cell of the drafted notebook as written on both shapes, with `spark.sql` answered by SQLite and `WRITE_OUTPUT = False`; the hosted `analysis_plan` and `analysis_notebook_draft` with the connection replaced by that SQLite, switches off and on (`tests/test_value2_still_stock.py`). Not run: the notebook in Fabric or on any Spark; a real SAP system. Not read on any SAP page, and so the notebook's own choices to check against the system before the list is used: that the row of `MBEW` without a valuation type is the one for the whole item; that the plant is the valuation area (it can be the company code: `VALUATION_AREA_OF` in the first cell); which movement types a system has beyond the list SAP publishes for one of its products (sales deliveries, stock counts and a company's own types are read by their direction only, so a cancelled one of those still counts as a use); how `MSEG` ties a cancellation to its original (it is matched by type, quantity and time); special stocks (consignment, project and sales order stock are in other tables and are not read); batches; and material types, so spare parts are only what the person names. `MBEW`'s prices are today's, not those of the day the item last moved. To try, in a test workspace with invented or masked data: land the tables, turn both switches on, expect `still_stock.readiness` `ready` from `analysis_plan`; draft with `STILL_STOCK`, import, read the printed list of movement types first and move any that are read wrongly into the right list; run with `WRITE_OUTPUT = False`; compare five items' stock, value and last goods issue with the system's own stock overview and material document list.

VALUE2, invoice pairs (2 January 2027, tested locally only; Not yet tried live): "did we pay an invoice twice" behind `KRUSGRAPH_INVOICE_PAIRS`, on the invented company of `fabric_backend/invoice_pairs_demo.py` as `BSIK` and `BSAK`, and as `RBKP`. Run: the comparing (`fabric_backend/invoice_pairs_core.py`, plain Python); every cell of the drafted notebook as written on both shapes, with `spark.sql` answered by SQLite and `WRITE_OUTPUT = False`; that no reference of the sample is in anything the notebook prints or would write; that the simple list counts what row check RC4 counts on the same `RBKP` rows; the hosted `analysis_plan` and `analysis_notebook_draft` with the connection replaced by that SQLite, switch off and on (`tests/test_value2_invoice_pairs.py`). Not run: the notebook in Fabric or on any Spark; a real SAP system. Not read on any SAP page, and so taken from the person in the first cell and to be checked before the list is used: which value of `SHKZG` an invoice line has on a supplier account (the notebook assumes `H` and prints the lines per side); which document types are credit memos, reversals and payments (none is assumed); how a reversal is marked on the line items (it is found only through the document types named, or through `RBKP.STBLG`); whether a partial payment fills `REBZG` (then it would be read as a credit memo, and the pair would be set apart, not dropped). Not covered: one supplier under two numbers with different references; invoices in different currencies; the Universal Journal and CDS views instead of the tables; one-time suppliers; a ledger too large for the driver (it stops above `MAX_LINES`, and an amount shared by more than 200 invoices is not compared pair by pair). The result tables hold supplier numbers and document numbers and no names; the operator decides who may read their schema. To try, in a test workspace with invented or masked data: land `BSIK` and `BSAK`, turn the switch on, expect `invoice_pairs.readiness` `ready`; draft with `INVOICE_PAIRS`, import, read the printed document types and name the credit memo and reversal types, run with `WRITE_OUTPUT = False`, and open five pairs in the system to see that the two documents are what the pair says.
