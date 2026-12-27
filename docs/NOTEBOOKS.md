# From understanding to building: notebooks, the drift monitor and query suggestions

For a data engineer who has a checked plan (keys and relationships, each with the rule behind it) and wants to build from
it. This page covers three things, all from the same plan and all with a draft that creates nothing:

| Tool | Gives | Creates |
| --- | --- | --- |
| `silver_notebook_draft` / `create_silver_notebook` | a PySpark notebook that builds clean silver tables | one notebook item (dry run by default) |
| `drift_monitor_draft` / `create_drift_monitor` | a nightly notebook and pipeline that report schema changes to a webhook | a notebook, a pipeline and a daily schedule (dry run by default) |
| `answer_query_draft`, `query_graphql(question=...)` | a T-SQL or GraphQL query for a question, over the safest join path | nothing |

Status: unit-tested. The generated notebooks also run on a local PySpark 4.0.1 against the shop seed
(`tests/test_spark_notebooks.py`: in the sandbox with Java 21 on 26 October 2026, and in CI's `notebooks` job with
Java 17). In Fabric, on synthetic data: the silver notebook and the drift monitor's two items were created on 28 October
2026, and a pipeline with the silver, gold and check notebooks ran on 7 November 2026. The drift monitor has not run in
Fabric. The local stdio server has `answer_query_draft` (T-SQL) and
`silver_notebook_draft` too; the creating tools and the drift monitor need Fabric item ids and are hosted only.

## Use the library in a notebook

Krusgraph's engine is a Python library, `fabric_backend`, and a Fabric notebook can import it. Then you plan in the
notebook itself, without the chat or a server.

**It needs Python 3.12 or later** (`requires-python` in `pyproject.toml`). Which notebook has that, on Microsoft Learn as
read on 27 December 2026:

| Notebook | Python | Can it install the library? |
| --- | --- | --- |
| PySpark, Fabric Runtime 2.0 (the default for new workspaces) | 3.13 | yes |
| PySpark, Fabric Runtime 1.3 | 3.11 | **no**: `%pip` stops with "requires a different Python" |
| Python notebook (no Spark) | 3.12 by default; 3.10 and 3.11 can be chosen | with 3.12 only, and `spark=` below does not exist there |

The pages: [Apache Spark runtimes in Fabric](https://learn.microsoft.com/en-us/fabric/data-engineering/runtime) and
[Python notebooks](https://learn.microsoft.com/en-us/fabric/data-engineering/using-python-experience-on-notebook). A
workspace on Runtime 1.3 changes runtime in its settings; check your other notebooks first, since they change with it.

**1. Install**, in the first cell. It restarts Python, so variables from earlier cells are gone:

```python
%pip install "fabric-backend[deploy] @ git+https://github.com/Krusmaster/fabric-backend"
```

**2. Plan only.** In a PySpark notebook with the lakehouse attached. It reads the names of tables and columns from the
Spark catalog, no rows, and creates nothing:

```python
import fabric_backend as fb

p = fb.plan_from(spark=spark, schema="shop", database="shop")
print(p.summary())
for r in p.relationships:
    print(r.rule, r.source, r.source_cols, "->", r.target)
```

In a lakehouse with schemas, give the schema's name twice, as here: `database` is what Spark reads, `schema` is what the
plan calls it. With `schema` alone the library reads Spark's current schema, and the plan can come out empty. In a
lakehouse without schemas, leave both out.

The links come from names here; no row has been counted. `validate_plan` in the chat counts them.

**3. See what would be created**, before anything is:

```python
out = fb.create(workspace="<workspace id>", source="shop_lh", name="shop_api",
                spark=spark, schema="shop", database="shop", dry_run=True)
print(out["plan"].summary())
print(out["definition"]["displayName"])
```

`dry_run=True` looks the lakehouse up in Fabric's REST API as the person who runs the notebook, builds the definition of
the API for GraphQL and stops. **The default is `dry_run=False`, which creates the item**, or updates the one that already
has that name. Leave `dry_run=True` out only when you have read the plan.

**What has been run.** On 27 December 2026 the code in steps 2 and 3 ran on a local Spark 4.0.1 with Python 3.13, on the
synthetic shop, with Fabric's answers replaced by invented ones; `pip` refused the package on Python 3.11. **Not run in
Fabric:** steps 2 and 3 as they stand here, and anything in a Python notebook. What Fabric has seen is older: version
0.1.1 created and updated an API for GraphQL on 21 October 2026, and a notebook on Runtime 2.0 installed a published
release with `%pip` on 7 November 2026 ([LIVE-TEST.md](LIVE-TEST.md)).

## Silver tables (`silver_notebook_draft`, `create_silver_notebook`)

For a lakehouse (other sources: put the tables in a lakehouse as OneLake shortcuts first), the notebook does, per
table, in the order of the relationships (parents first):

1. **Read** the source table. Sources are only read: the targets are in `silver_schema` (default `silver`; on a
   lakehouse without schemas the tables are prefixed `silver_`), the tool refuses a silver schema that is the source
   schema or a target name that is a source table, and the notebook checks the same again before it writes anything.
   On a lakehouse without schemas the `silver_*` tables and the quarantine table sit beside the sources, so a plan made
   after the first run lists them; they are treated as the notebook's own outputs, not as sources, and the run-time mark
   (step 4) keeps the notebook off any such table it did not write.
2. **Key** (rule K0–K6): rows whose key is NULL go to quarantine; of rows that share a key, the latest by the ordering
   column wins and the others go to quarantine. The ordering column is `order_by` (`{"orders": "updated_at"}`), else
   a column named like `updated_at`, `modified`, `ingested_at`, `loaded_at` or `created_at`; without one the kept row
   is chosen by a content hash, so a re-run keeps the same row. Keyless tables (K3) are copied as they are.
3. **References** (rule R0–R6 or `confirmed`): rows whose reference has no row in the parent's silver table go to
   quarantine with the reason (`customer_id has no row in customers (orders.customer_id = customers.customer_id)`);
   a NULL reference stays. Because parents are written first, an order whose customer was quarantined takes its order
   lines with it. A table that points at itself (`employees.manager_id`) is checked against its own rows again until no
   more rows drop out, so the people under a quarantined manager follow the manager there.
4. **Write** a Delta table, overwritten on every run, marked with the table property `krusgraph.silver` set to the
   source it was built from (`<lakehouse id>/<schema>`). A target that exists without that mark, or with another
   source's, is never overwritten: the notebook stops before writing anything, with "was not written by this
   notebook". Two notebooks for two schemas of one lakehouse therefore need two silver schemas.

At the end `krusgraph_quarantine` (`source_table`, `rule`, `reason`, `row_json`, `checked_at`) is rewritten with this
run's rows, and a summary per table is printed (read, written, quarantined per reason). Every step is commented in the
notebook with the rule that motivates it. Re-running rewrites the same tables from the source (idempotent).

The format is the one Fabric uses for a PySpark notebook in Git and in its item definition (`notebook-content.py`,
`fabricGitSource`), with the source lakehouse as the default lakehouse. `create_silver_notebook` sends it with
`POST /v1/workspaces/{id}/notebooks` (or `.../notebooks/{id}/updateDefinition` for a notebook of that name) and runs
nothing; open it in Fabric and Run all, or add it to a pipeline.

Sources: microsoft/fabric-rest-api-specs (commit a96c37a, read 26 October 2026) `notebook/swagger.json`
(`Items_CreateNotebook`, `Items_UpdateNotebookDefinition`: long-running, delegated scope `Notebook.ReadWrite.All` or
`Item.ReadWrite.All`, Contributor on the workspace, a Fabric capacity) and `notebook/definitions.json` (formats `ipynb`
and `fabricGitSource`); MicrosoftDocs/fabric-docs (commit 0b9f0f8) `fundamentals/understand-best-practices-fabric-cicd.md`
(the `# Fabric notebook source` header and the default-lakehouse metadata).

Tested: the same steps in Python on the shop seed with a NULL key, an exact duplicate, a newer version of an order,
an order with an unknown customer and its line, an orphan line and a NULL reference added (`silver.simulate`); the
generated notebook on a local Spark against the same rows gives the same tables and quarantine, a second run gives
the same again, and the two guards stop a run before anything is written (`tests/test_spark_notebooks.py`); a test
checks over both lakehouse kinds and several schema names that no source table is ever a write target.

## The nightly drift monitor (`drift_monitor_draft`, `create_drift_monitor`)

A notebook and a pipeline. Every night the pipeline runs the notebook, which:

1. reads the lakehouse's tables and columns from the Spark catalog and infers today's plan with the same rules;
2. compares it with the plan the last run saved (`fabric_backend.monitor.diff`: tables, columns, types, keys and
   relationships added or removed);
3. when something changed, finds what it reaches: the GraphQL APIs, semantic models, data agents and (when the
   runtime has the Fabric Data Warehouse connector) views that use the changed tables, with `lineage`'s logic, and per
   GraphQL API what a `create_backend` re-run would drop, with `plan_drift`'s comparison;
4. when `webhook_url` is set, sends a short summary there ("Column country in table customers disappeared — used by
   GraphQL API shop_api, view krusgraph.vw_orders.") as an Adaptive Card message, only when something changed
   (`notify = "always"` for every night);
5. saves today's plan as a new row in `krusgraph.plans` (`krusgraph_plans` on a lakehouse without schemas). A failed
   webhook stops the run before the save, so the next night reports the same changes again;
6. hands `alert`, the title and the summary to the pipeline in its exit value; the pipeline e-mails it (below).

### The e-mail alert (default; no Key Vault, no webhook)

Since round ALERT1 the pipeline has, after the Notebook activity, an **If Condition** ("If the run found changes") with
one **Office 365 Outlook** activity ("E-mail the summary", type `Office365Email`). It sends the notebook's title and
summary to the pipeline parameter `alert_email` when the run found changes (or every night with `notify = "always"`).

- **Who gets it.** By default your own address, read from your sign-in (`preferred_username`, else `upn`); the dry run
  shows it under `alert.to`. Pass `alert_email` to choose one to five other addresses (separated by `;`), or
  `alert_email="off"` for no e-mail activity: the pipeline is then exactly the one from before ALERT1. In Fabric the
  address is the pipeline parameter `alert_email` and can be changed there. It is not written in the notebook, and
  Krusgraph does not log it.
- **Who sends it.** Krusgraph never sends e-mail. Your own Fabric sends it, during a pipeline run, from the account of
  the Outlook connection on the activity. Nothing is sent when the items are created.
- **The one step in Fabric.** Krusgraph cannot create the Outlook connection: that needs `Connection.ReadWrite.All`,
  which the app does not ask for. So the activity is created **Inactive** (marked Succeeded, so a run is not affected).
  Open it, choose or create an Office 365 Outlook connection under Settings (your own sign-in), and set it Active. If
  you already have such a connection, pass its id as `alert_connection` and the activity is created Active with it.
- **When the e-mail fails.** The plan is already saved, so the next night does not repeat the changes; the pipeline run
  shows the failed activity. A failed notebook is a failed run: Fabric's own free e-mail for failed scheduled runs (see
  [HEALTH.md](HEALTH.md), section 3) covers that.
- **The webhook stays.** `webhook_url` works as before and can be set as well as the e-mail.

The activity's JSON follows Learn's *DataPipeline definition - Microsoft Fabric REST APIs* (`Office365Email` with `to`,
`subject`, `body` and `externalReferences.connection`; `IfCondition` with an `Expression`; `state` and
`onInactiveMarkAs`). The Outlook activity itself is described in *Office 365 Outlook activity - Microsoft Fabric*.
Unverified until the first live run: the notebook's exit value at `output.result.exitValue` (the Notebook activity page
does not name the path), and whether Fabric accepts an Inactive `Office365Email` activity without a connection.

Why this option (Learn, read 22 December 2026): *NotebookUtils (former MSSparkUtils) for Fabric* has no e-mail or
notification function (`notebookutils.businessEvents` needs an event schema set and a consumer); *Set up job alerts in
the Monitor hub (preview)* and *Job Scheduler in Microsoft Fabric* describe the free failure e-mail, set in the portal
only, for scheduled runs only; *Reflex definition - Microsoft Fabric REST APIs* and *Items - Create Reflex* allow an
Activator by REST with `Item.ReadWrite.All`, but its sources are eventstreams, KQL, the Real-Time hub and a simulator,
not a lakehouse table, and Learn says to copy a rule's template from one made in the portal.

The logic is the library's (`fabric_backend.monitor`, `lineage`, `drift`), installed in the notebook with
`%pip install "fabric-backend @ git+https://github.com/Krusmaster/fabric-backend@v<version>"` (the version in `pyproject.toml`, `v0.8.1` today): by
default the tag of the server's own version, so every night runs the code that drafted the notebook and saved its first plan, and nothing
pushed later changes what the monitor does until you choose it. `library_ref` names another tag or a commit, or
`main` to follow the main branch (which moves with every push). The tag is made with each release
([PUBLISHING.md](PUBLISHING.md)); without it the `%pip` cell fails and the run stops there. **On 27 December 2026 the tag `v0.8.1` had
not been made** (the newest is `v0.8.0`), so a notebook drafted by a 0.8.1 server needs `library_ref` set to a commit on
`main` until it is. The pipeline passes
`_inlineInstallationEnabled = true`, which a pipeline run needs for `%pip`. The notebook needs
[Python 3.12 or later](#use-the-library-in-a-notebook), so not Fabric Runtime 1.3.

**No secret in the code.** The webhook address is a pipeline parameter with an empty default; you set it in Fabric
(pipeline, Parameters, `webhook_url`). The Notebook activity has `secureInput` on, so the pipeline's run history does not
show the address, and a failed webhook call reports only the kind of failure, never the address (it carries its own
`sig=` key). Not checked: whether Fabric's snapshot of a notebook run shows the parameter cell the pipeline injects;
treat the snapshot as readable by whoever can open the run, and rotate the workflow's URL if that matters. The
activity does not retry, so a run that sent its message and then failed cannot send it twice. For Teams: a workflow "When a Teams webhook request is received" that posts to a channel. For e-mail
without the webhook, see the e-mail alert above. The Fabric REST calls of
step 3 use the identity that runs the notebook (`notebookutils.credentials.getToken('pbi')`).

`create_drift_monitor` creates or updates the notebook (`name`) and the pipeline (`name_nightly`), then adds a daily
schedule at `at` in `time_zone` (a Windows time zone id, default `W. Europe Standard Time`) unless a daily schedule at
that time exists. After creating: choose the Outlook connection on the e-mail activity and set it Active (unless you
passed `alert_connection`), optionally set `webhook_url`, open the Notebook activity once and check its Connection
(choose your account or the workspace identity if Fabric asks), and run the pipeline once by hand to save the baseline.

Sources: fabric-rest-api-specs a96c37a `dataPipeline/swagger.json` (`Items_CreateDataPipeline`,
`Items_UpdateDataPipelineDefinition`, `BackgroundJobs_ScheduleExecute`; at most 20 schedules per pipeline; the
schedule needs `DataPipeline.Execute.All` or `Item.Execute.All` and `DataPipeline.ReadWrite.All` or
`Item.ReadWrite.All`), `common/job_scheduling.json` (`DailyScheduleConfig`); fabric-docs 0b9f0f8
`notebookutils-credentials.md`, `library-management.md`, `notebook-limitation.md`, `spark-data-warehouse-connector.md`.
The Notebook activity's JSON (`TridentNotebook`, `notebookId`, `workspaceId`, `parameters`) is not in the
specification; it follows pipelines exported from Fabric, and is the part most likely to need a correction on the
first live run.

Tested: the comparison, what a change reaches and the message on the shop schema (`tests/test_drift_monitor.py`); the
generated notebook ran two nights on a local Spark with Fabric's REST answers stood in: the first night saved a
baseline and sent nothing, the second (a column dropped) sent one message naming the column, the GraphQL API that uses
it and what `create_backend` would drop, and a third night without change sent nothing.

## Query suggestions (`answer_query_draft`, `query_graphql` with `question`)

A question in Swedish or English plus the tables it is about. From the question the tool reads the aggregate (count,
sum, average), the grouping ("per", "by", "för varje", "efter"), the counted table ("how many orders", "antal
ordrar"), top N ("top 5", "vilka 5 kunder") and "latest"/"senaste"; words are matched to tables and columns through
the same names and synonym table the inference uses (`kund` → customers, `land` → country). The join path is the
safest one (`join_path`'s cost 1/certainty per rule), and every step carries its rule. Everything it assumed is listed.

- **T-SQL** always: `SELECT … FROM [schema].[table] … JOIN … GROUP BY … ORDER BY …`, with `DISTINCT` on the key when a
  step goes one-to-many and a note when a sum could count a value twice.
- **GraphQL** with `api`: a list walks the API's relationship fields (many-to-one as an object, one-to-many as a
  connection with `items`); an aggregate uses `groupBy(fields: [...])` and `aggregations { count(field: ...) }`.
  Fabric's GraphQL groups only by a table's own columns, so "total quantity per category" over order lines answers with
  the reason and the T-SQL instead (fabric-docs `api-graphql-aggregations.md`).
- `query_graphql(workspace, api, question=..., tables=[...], source=...)` builds the GraphQL suggestion and runs it,
  and shows the query beside the result.

Tested on the shop schema with eight questions in both languages: the T-SQL runs on the seed rows in SQLite and the
counts, sums and the order of the latest orders match the same numbers computed in Python; the GraphQL validates
against a schema built from the API's own definition in the shape Fabric generates (`tests/test_answer_query.py`).

**Characters an agent reads** for the same question, without and with the suggestion (without: `describe_backend` and
`join_path`, before writing the query itself; a token is about four characters). Measured 26 October 2026 on the shop
schema; this is input for the measurement rig in Krusmaster/fabric-eval, not a claim about every schema:

| Question | describe_backend + join_path | answer_query_draft |
| --- | --- | --- |
| How many orders per customer? | 4 851 | 1 529 |
| Total quantity per category | 5 569 | 1 512 |
| De 10 senaste ordrarna med kund | 4 851 | 1 319 |

Since 26 October 2026 (round n12) the two questions about customers carry a short `personal_data` note: `customers.name`
looks like a person's name by the privacy rules, so the query groups and lists by `customer_id` instead unless
`show_personal_data=true`. Before that change the same answers were 1 323 and 1 082 characters.

## Permissions

`create_silver_notebook` needs `Notebook.ReadWrite.All` (or `Item.ReadWrite.All`); `create_drift_monitor` needs that
plus `DataPipeline.ReadWrite.All` and, for the schedule, `DataPipeline.Execute.All` (or `Item.Execute.All`). The hosted
app has had `Notebook.ReadWrite.All`, `DataPipeline.ReadWrite.All` and `Item.ReadWrite.All` since 28 October 2026
(`fabric_backend/access.py`); it does not ask for `DataPipeline.Execute.All`, so `create_drift_monitor` has
`schedule=false` by default and a schedule is added in Fabric. Where a permission is missing (your own Entra app), the
dry runs work and the creates answer `kind: consent` naming the scope; `docs/SCOPES.md` has the commands to add them.
