> 22 December 2026, round OPS1. Code: `fabric_backend/keep_fresh.py` (with `schedules.py` and `pipeline_jobs.py`).
> Tests: `tests/test_ops1_keep_fresh.py`.

# Keep it running and fresh

Built is not the same as running. After Krusgraph builds a data product (the pipeline with its silver, gold and check
notebooks, and a Direct Lake semantic model), three things keep it current without opening Fabric:

1. **A schedule for the pipeline**, proposed in the dry run in plain words ("every day at 06:00 (Europe/Stockholm
   time), starting 23 December 2026") and created only when the person confirms.
2. **A model refresh after a run that succeeded**, never after a failed or unfinished one, so a half-loaded day never
   reaches the reports.
3. **A Direct Lake check**: after a build or a refresh, whether every table of the model is read in Direct Lake or
   falls back to the slower DirectQuery, and why.

Nothing is written without a dry run first and the confirm code that dry run gave. A schedule Krusgraph did not make
is never changed or removed. No item is deleted.

## Where the person sees it

The same function (`keep_fresh.propose`) writes the block everywhere, so the words are the same:

| Surface | Where | What |
| --- | --- | --- |
| MCP tools | `next_steps` after a Create, once a pipeline is built (`after_create.py`, step `keep_fresh`) | the block, and a sentence for the chat: the schedule as a dry run of `create_pipeline` with `schedule`, then the refresh and the Direct Lake check (`verify_build`) |
| MCP `verify_build` | the semantic model's line | one note: all tables in Direct Lake, or which fall back and why (`server._direct_lake_notes`) |
| Workload | `/build` (dry run and Create) and `/verify` answers, key `keep_fresh` | the block; `POST /workload/v1/keep-fresh` for the live actions |
| `/app` | the dry run's card and the after-create (read-back) card; the button *Is it running?* | the block's sentences; the action `keep_fresh` on `/app/api/build` |

`/app`'s action and the workload route call the same `workload_api.run_keep_fresh`, on the items that this `/app`
session or this Krusgraph item created. In `/app`, a write (`dry_run=false`, any op but `status`) goes through the same
billing gate as Create, called only once the confirm code matches a fresh dry run.

## The live actions

`POST /workload/v1/keep-fresh` and `/app/api/build` with `action: keep_fresh` take
`{op, schedule_id?, schedule?, dry_run?, confirm?}` (the workload also `workspace`, `created` and `schedule_ids`):

| op | Writes | What |
| --- | --- | --- |
| `status` | no | the schedules (each marked Krusgraph's or someone else's), the latest run, the latest refresh and the Direct Lake state, in sentences |
| `schedule` | on confirm | the daily schedule (or Krusgraph's own updated); `pipeline_jobs.apply`, marked in the pipeline's description |
| `pause` | on confirm | Krusgraph's schedule disabled: `enabled: false`, the configuration as Fabric has it |
| `remove` | on confirm | Krusgraph's schedule deleted, and its marker taken out of the pipeline's description |
| `refresh` | on confirm | the model refreshed once, only when the latest run succeeded and the model was not refreshed since |

How Krusgraph knows its own schedule: Fabric gives a schedule no name, so Krusgraph keeps its id, in `outputs.json`
(`pipeline_jobs.schedules`) and in the pipeline's description as `[Krusgraph schedule <id>]` (since round n185). An id in
neither is someone else's: `pause` and `remove` answer `kind: not_ours` and send nothing.

The refresh decision, from the latest run (List Item Job Instances) and the latest refresh (Get Refresh History):

| Latest run | Latest refresh | Answer |
| --- | --- | --- |
| none yet | any | waiting: refreshed after the first run that succeeds |
| running or queued | any | waiting |
| failed, cancelled or deduplicated | any | skipped: the model keeps the data of its last refresh |
| succeeded | succeeded after the run ended | fresh: nothing to do |
| succeeded | running | refreshing |
| succeeded | older, failed or never | would refresh (dry run), started (with the code) |

## Why Krusgraph refreshes, and not a pipeline step

Fabric documents a *Semantic model refresh* activity for pipelines, but only in the pipeline editor (Connection,
Workspace, Dataset, Wait on completion). The data pipeline definition article names the activity type and no page
documents its JSON, so Krusgraph does not write one into the pipeline. Instead Krusgraph refreshes the model itself
(Power BI REST, Refresh Dataset In Group) after it has read that the run succeeded. For runs nobody watches, the block
coaches the one editor step: add *Semantic model refresh* after the check, pick the Power BI connection, the workspace
and the model, keep Wait on completion on.

Direct Lake models also have the setting *Keep your Direct Lake data up to date* (on by default), which frames the model
when the Delta tables change. Power BI pauses it after a refresh error it cannot recover from, until an on-demand
refresh succeeds; a failed refresh is therefore said in plain words, with Fabric's error code.

## The Direct Lake check

Learn's *How Direct Lake works*, "Diagnose fallback", documents one DAX query: `EVALUATE TABLETRAITS()`, whose
`[DirectLakeFallbackInfo]` column is `None` for a table in Direct Lake. Krusgraph sends it through Power BI's Execute
Queries In Group (read-only) and says, per table that falls back, the cause and the fix from Learn's table "Fix common
fallback causes" (not framed, a SQL view, a missing table, SQL row-level or object-level security or masking, the
capacity's limits, memory, a passing error). Learn does not list the exact values of the column, so a value Krusgraph
does not recognise is shown as Fabric gave it. Krusgraph's models are Direct Lake on the SQL analytics endpoint, which
can fall back; Direct Lake on OneLake cannot. When the query cannot run (the permission, or the tenant setting *Dataset
Execute Queries REST API*), the answer says "not checked" and the steps to run the query by hand.

## Permissions

| Step | Delegated permission (any one) | Hosted MCP app today | Workload app |
| --- | --- | --- | --- |
| schedule, pause | `DataPipeline.Execute.All` (or `Item.Execute.All`), and `DataPipeline.ReadWrite.All` (or `Item.ReadWrite.All`) | ReadWrite granted; Execute opt-in, off unless the operator turns on `pipeline_execute` | Execute optional |
| remove | `DataPipeline.ReadWrite.All` or `Item.ReadWrite.All` | granted | granted |
| latest run, schedules | `DataPipeline.Read.All`, `Item.Read.All` or their ReadWrite | granted | granted |
| refresh | `Dataset.ReadWrite.All` | not asked for | optional |
| refresh history, Direct Lake check | `Dataset.Read.All` (or `Dataset.ReadWrite.All`) | granted (since 24 November 2026) | through `Dataset.ReadWrite.All` when granted |

A step whose permission is missing answers `kind: consent` naming it, and the dry run still shows the step. When the
sign-in's token can be read, its permissions decide; otherwise the hosted app's state above (from `access.py`).

## Sources (read 22 December 2026)

- Microsoft Learn, Fabric REST API, Core / Job Scheduler: Create, Update, Delete and List Item Schedules, List Item Job
  Instances (Delete Item Schedule updated 10 November 2026).
- microsoft/fabric-rest-api-specs, `dataPipeline/swagger.json`: the `dataPipelines/{id}/jobs/execute/...` routes and
  their scopes, including `BackgroundJobs_DeleteExecuteSchedule` (DataPipeline.ReadWrite.All or Item.ReadWrite.All).
- Microsoft Learn, Data Factory, *Semantic model refresh activity in Data Factory for Microsoft Fabric* (updated
  29 April 2026).
- Microsoft Learn, *How Direct Lake works* (updated 9 September 2026) and *Direct Lake overview* (updated
  17 December 2026).
- Power BI REST API: Datasets - Refresh Dataset In Group, Get Refresh History In Group, Execute Queries In Group.

None of these calls has been sent to a workspace by this module yet; [LIVE-TEST.md](LIVE-TEST.md), section *Keep it
running and fresh*, lists what to confirm live.
