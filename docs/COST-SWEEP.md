# What runs on your capacity with no use: `cost_sweep`

Round SW4, 1 December 2026. `cost_sweep` reads one Fabric workspace and lists what runs there that nothing seems to
use: schedules that feed nothing downstream, models refreshed for nobody, SQL endpoints queried around the clock by
something that is not a person, eventhouses nothing reads, hours when nothing runs, and items that look like a test or
a copy. Each candidate comes with the evidence it was read from and with what Krusgraph cannot see. It is one ranked
list, not a dashboard, and it changes nothing.

Round SW5 adds one action, in a tool of its own: `sweep_apply` switches off a schedule that `cost_sweep` found, after a
dry run and a yes per item, writes a receipt, and switches it back on from that receipt. See "Switching a schedule off,
and back on". `sweep_apply` never deletes a schedule or an item.

**Status: unit-tested on synthetic reads and faked calls; not yet run against a live workspace.** Both tools are off by
default (see "Switching it on").

## Switching it on

`cost_sweep` is registered only when the operator sets `KRUSGRAPH_SWEEP=1` on the server. It is never in the default
listing of 16 tools; with the setting on it answers when called by name:

```text
cost_sweep(workspace="<workspace name or id>", days=30)                  # the whole workspace, one ranked list
cost_sweep(workspace="<workspace>", source="<lakehouse or warehouse>")   # one SQL endpoint in detail
```

`days` is 1 to 30 (Query Insights keeps 30 days). With the setting on, the next steps after a Create also offer
"What runs here with no use", under More.

With the setting on, `/mcp/read` serves `cost_sweep` too (round SWALL3). An agent there may answer many people, so each
sign-in name is replaced by a number ("user 1", the same number through one answer); at `/mcp` the person who asks sees
the names Query Insights gives them. `sweep_apply` is never served at `/mcp/read`.

`sweep_apply` has its own operator setting, `KRUSGRAPH_SWEEP_APPLY=1`, separate from `KRUSGRAPH_SWEEP` and off by
default. It is never in the default listing either, and `KRUSGRAPH_READ_ONLY=1` leaves it out like every tool that
writes.

## What it never does

- **No change, no delete.** It reads. Every next step is a manual step for a person, or, for a schedule (R3) or a
  model's scheduled refresh (R2), the `switch_off` id that `sweep_apply` takes.
- **What is deleted, precisely.** The MCP tools never delete. The workload's retire (the Krusgraph item's data product
  page in Fabric) can soft-delete only items Krusgraph built, after a dry run and the data product's name typed. Built
  means both: the item is in the Krusgraph item's `outputs.json` and its Fabric description carries Krusgraph's plan
  marker (`[Krusgraph plan …]`); an item without the marker is skipped and named in the dry run and the answer ("not
  built by Krusgraph (no plan marker), left as it is"), and so are its schedules. Drift monitors made before
  22 December 2026 carry no marker and stay untouched; `create_drift_monitor` writes it on new ones. Fabric
  keeps a soft-deleted item for the workspace's retention period, and Recoverable Items - Recover Item puts it back.
  Data is never deleted: no lakehouse, warehouse, SQL database, mirrored database, table or view's data.
- **No money it has not measured.** It counts load: run and refresh minutes, statements and CPU seconds. CPU time is not
  capacity units (CU), and on a provisioned capacity less load lowers consumption, not the bill, until someone pauses
  the capacity or picks a smaller size. Hours without activity come with the arithmetic to apply to your own bill,
  never with an amount.
- **No admin role, no Azure permission, no tenant-wide scan.** One workspace at a time, with your own sign-in and the
  permissions Krusgraph already asks for ([SCOPES.md](SCOPES.md)). It does not read the Capacity Metrics app, Azure
  Cost Management or the administrator's activity log.
- **No AI in the rules.** Fixed thresholds: the same reads give the same answer.

## What it reads, and what the pass itself costs

| Read | Gives | Needs |
| --- | --- | --- |
| The workspace's items | Types, names, ids | Viewer on the workspace |
| Job Scheduler: schedules and latest runs of pipelines and notebooks | On or off, interval; runs, minutes, failures | Viewer (`Item.Read.All`) |
| Power BI: refresh schedule and history of semantic models | Refreshes by type, minutes | `Dataset.Read.All` |
| Item definitions (notebooks, pipelines, models, reports, APIs for GraphQL, data agents, eventstreams, KQL querysets and dashboards) | What names a lakehouse, an endpoint or an eventhouse; reports bound to a model; two items with the same definition | As Krusgraph's lineage reads them |
| List KQL Databases | Which KQL database belongs to which eventhouse | `Workspace.Read.All` |
| `queryinsights.exec_requests_history` on each lakehouse's and warehouse's SQL endpoint (at most 5 per pass) | Statements and CPU seconds per login, program, day and hour | **Contributor** or higher; with less, that endpoint is listed as not read |
| `krusgraph.health` in a lakehouse, when a pipeline Krusgraph made writes it | Whether each check run found new source data | As above |

The REST reads cost nothing on the capacity. The SQL statements do: two on each endpoint read, and one or two more on a
lakehouse for the health table. They are billable, wake an idle endpoint and show in Query Insights within about 15
minutes under the program name `Krusgraph`. Every answer says, at the top, how many statements it ran and on which
endpoints. Reads are capped (40 pipelines and notebooks, 30 models, 60 definitions, the unused-objects lists of 5
lakehouses, 5 SQL endpoints); a cap that was reached is said.

## The ranked list

Findings are ranked by **evidence class**, then by the load counted (minutes per 30 days of run or refresh time, or of
the CPU time of SQL statements), then by rule. Every finding carries `basis`: *counted* (the condition was counted from
the reads) or *indication* (it rests on what Krusgraph cannot see), or *to check*.

| Class | Means | Rules |
| --- | --- | --- |
| A | Load counted with no user: statements around the clock that nothing in the workspace explains | R1 |
| B | Runs on a clock for nothing seen downstream, or counted load that something in the workspace may explain | R3, C1, R2 with a list, R1 with a reader Krusgraph can name |
| C | No use Krusgraph can see | R2 without a list, R4, R5 |
| D | Looks like a test or a copy, or a setting to check | R7, R6 (last) |

| Rule | Holds when (counted) | Class | Next step (manual) |
| --- | --- | --- | --- |
| R1, SQL load with no users | A reader of an endpoint has statements on at least 80 % of its days (3 at least), in at least 20 of the 24 hours and on weekend days, and the steady readers sign in as at most two logins or come from one program; and no API for GraphQL, semantic model or data agent in the workspace names the endpoint. If one does, the finding names it and drops to B | A (B) | Name the source: the app or service that connects as that login or program |
| R2, model refreshed with no use Krusgraph can see | Refreshed in the window, and named as unused in a list in `Files/krusgraph/unused/` ([MODEL-HYGIENE.md](MODEL-HYGIENE.md)), or no report in the workspace bound to it and no data agent naming it | B with a list, C without | Switch off its scheduled refresh once its owner agrees |
| R3, schedule that runs for nothing downstream | An enabled schedule with runs; what it writes (a notebook's default lakehouse, a pipeline's notebooks) is named by nothing else in the workspace, or only by R2 models. C1, its second branch: fewer than 1 check run in 4 found new source data (14 days, 4 runs at least) | B | Switch the schedule off, or run it less often, once its owner agrees |
| R4, eventhouse nothing reads or writes | No eventstream, KQL queryset, KQL dashboard, pipeline, notebook, semantic model or data agent in the workspace names the eventhouse or its KQL databases | C, indication (the weakest rule) | Check Always-On and the minimum capacity in its settings |
| R5, hours with no activity | No run, refresh or SQL statement in the same hours on every day of at least 14 days, at least 4 hours in a row, or none on every weekend day; only when every run and every SQL endpoint of the workspace was read | C, indication | A person decides whether to pause the capacity then |
| R6, default semantic model | A semantic model has the name of a lakehouse or warehouse in the workspace | D, to check | See whether the endpoint's setting "Sync the default Power BI semantic model" is there and on |
| R7, test, copy or duplicate | The name matches `test`, `tmp`, `copy`, `_old` or `(1)` with no enabled schedule; or two items of one type have the same definition (every part but `.platform`) and one of them has no enabled schedule | D, indication | Ask the owner whether it is still needed |

Beside the ranked list, three tips from the runs: C2 (the median run fills more than 80 % of the interval), C3 (failed
runs and refreshes, those that read as a capacity limit counted apart) and C7 (hours with no run or refresh).

R5 does not know whether the capacity is on around the clock, its size or its price: that needs `Capacity.Read.All` or
Azure Cost Management, which Krusgraph does not ask for. Its arithmetic is for your own bill: a pay-as-you-go capacity
paused in those hours runs the remaining hours of the week. A paused reserved capacity saves nothing, and a pause adds
the remaining smoothed load to the bill (Microsoft Learn, `enterprise/pause-resume.md`).

## Every finding has the same shape

`rank`, `rule`, `title`, `class`, `basis`, `item` (or `items`), `condition` (the rule in words), `evidence` (the counted
facts and their `source`), `frees` (the load and its `level`; `money` always says no amount was measured), `load`
(minutes per 30 days and of what, or none), `says` (one line), `next_step`, `cannot_see`; R1 also `lineage`; R3, and R2
when the model has a scheduled refresh that is on, also `switch_off` (the ids `sweep_apply` takes). Around the
list: `read` (REST reads, statements run, endpoints queried), `covered`, `ranking`, `sql` (per endpoint), `tips`,
`not_checked` (a rule that could not be concluded, and why), `not_read` (a read that failed, and why) and `cannot_see`.

## An example, on synthetic reads

The unit test `tests/test_sw4_cost_sweep.py::test_one_ranked_answer_over_the_workspace` builds a workspace from the
synthetic shop names and invented ids. Abridged:

```json
{
  "read": {"statements_run": 3, "endpoints_queried": ["shop_lh"]},
  "findings": [
    {"rank": 1, "rule": "R1", "class": "A", "basis": "counted", "item": {"name": "shop_lh", "type": "Lakehouse"},
     "says": "shop_lh: about 48 statements and 5.8 CPU seconds a day from 1 steady reader(s), around the clock and at weekends.",
     "lineage": {"checked": true, "explained_by": "nothing in this workspace: no API for GraphQL, semantic model or data agent names the endpoint"},
     "load": {"minutes_per_30_days": 2.9, "of": "CPU time of SQL statements"}},
    {"rank": 2, "rule": "R3", "class": "B", "basis": "indication", "item": {"name": "load_orders", "type": "Notebook"},
     "says": "load_orders ran 20 times (800 minutes) in 30 days and writes to shop_lh, which nothing else in this workspace uses.",
     "load": {"minutes_per_30_days": 800.0, "of": "run time"}},
    {"rank": 3, "rule": "R2", "class": "C", "basis": "indication", "item": {"name": "sales_model", "type": "SemanticModel"},
     "load": {"minutes_per_30_days": 120.0, "of": "refresh time"}},
    {"rank": 4, "rule": "R4", "class": "C", "basis": "indication", "item": {"name": "telemetry_eh", "type": "Eventhouse"}},
    {"rank": 5, "rule": "R7", "class": "D", "basis": "indication", "same_definition": [{"type": "Notebook", "items": ["prep_a", "prep_b"]}]},
    {"rank": 6, "rule": "R6", "class": "D", "basis": "to check", "items": [{"name": "shop_lh", "type": "SemanticModel"}]}
  ]
}
```

R1 ranks above R3 although R3 counted more minutes: class comes first, and inside a class the load decides.

## Switching a schedule off, and back on: `sweep_apply`

`sweep_apply` changes one thing: whether a schedule is on. Nothing else is ever sent.

| What | From | Request | Delegated permission (Microsoft's reference) | The hosted app has it? |
| --- | --- | --- | --- | --- |
| A pipeline's schedule | R3 | `PATCH /v1/workspaces/{ws}/dataPipelines/{id}/jobs/execute/schedules/{scheduleId}` with `{"enabled": false, "configuration": <as it is>}` | (`DataPipeline.Execute.All` or `Item.Execute.All`) and (`DataPipeline.ReadWrite.All` or `Item.ReadWrite.All`) | `DataPipeline.ReadWrite.All` yes; `DataPipeline.Execute.All` **no** (the opt-in `pipeline_execute`, [SCOPES.md](SCOPES.md)) |
| A notebook's schedule | R3 | `PATCH /v1/workspaces/{ws}/items/{id}/jobs/RunNotebook/schedules/{scheduleId}`, the same body | `Item.Execute.All` and `Item.ReadWrite.All` | `Item.ReadWrite.All` yes; `Item.Execute.All` **no** (not requested) |
| A semantic model's scheduled refresh | R2 | Power BI `PATCH /groups/{ws}/datasets/{id}/refreshSchedule` with `{"value": {"enabled": false}}`; you must own the model | `Dataset.ReadWrite.All` | **no** (the app has `Dataset.Read.All`) |

Sources: microsoft/fabric-rest-api-specs (dataPipeline `BackgroundJobs_UpdateExecuteSchedule`, platform
`JobScheduler_UpdateItemSchedule`) and the Power BI REST reference (`Datasets - Update Refresh Schedule In Group`: "A
request that disables the refresh schedule should contain no other changes"), read 1 December 2026. The dry run reads
each schedule at the same address the change writes to, with the permissions the app has (`Item.Read.All`,
`Dataset.Read.All`).

So today every switch needs a permission the hosted app does not have. Until an administrator adds it, the dry run still
works and says which one is missing; asked to change, the tool answers `kind: consent` naming the permission (as the
creating tools do), sends nothing, and gives the way to do it in Fabric (the item's Schedule pane, or the model's
Scheduled refresh). Adding a permission is the operator's decision; Krusgraph changes nothing in Entra.

### A dry run, then a yes per item

`cost_sweep`'s R3 findings, and R2 findings whose model has a scheduled refresh that is on, carry `switch_off`: the ids
to send, `"<item id>/<schedule id>"` or `"<model id>/refresh"`.

```text
sweep_apply(workspace="<workspace>", switch_off=["<item id>/<schedule id>", "<model id>/refresh"])        # dry run
sweep_apply(workspace="<workspace>", switch_off=[...the same ids...], dry_run=false,
            confirmed=["off-c39af6583b"])                                                              # the yes
```

1. **Dry run** (the default). Each schedule is read as it is now. Per item the answer gives what would change
   (`enabled` true to false, nothing else), the exact request, the permission it needs and a **confirm code** bound to
   the schedule as read. Nothing is sent.
2. **A yes per item.** The person is asked about each item on its own. With `dry_run=false`, only the items whose
   confirm code is in `confirmed` change. An item without its code (not in the dry run, or its schedule changed since)
   is refused and nothing is sent for it. There is no "all" shortcut, and at most 10 schedules go in one call.
3. **Not enabled.** A schedule that is off already answers `not_enabled` and is left as it is.
4. **The receipt.** Every change answers one receipt row: what (the item, the schedule, the request sent), when (UTC),
   by whom (the signed-in user's name from the token), the previous schedule exactly as Fabric or Power BI returned it,
   the schedule read back after the change, and how to undo it. The answer also gives the rows as a Markdown table to
   keep. As with what the creating tools make, Krusgraph keeps no copy of its own: the receipt is in the answer, and the
   switched-off schedule stays in Fabric with its configuration.

### Undo: `switch_on`

```text
sweep_apply(workspace="<workspace>", switch_on=[<the receipt's undo.switch_on entry>])                     # dry run
sweep_apply(workspace="<workspace>", switch_on=[...the same...], dry_run=false, confirmed=["on-f11df68c63"])
```

`switch_on` takes the receipt back, with its own dry run and yes. It reads the schedule in Fabric and puts the previous
schedule back exactly (the pipeline's or notebook's `configuration`, or the model's days, times, time zone and notify
option, with `enabled` true), then reads it back. It refuses a receipt whose fields were changed after it was given or
that belongs to another workspace, and a schedule in Fabric that is no longer the one switched off (switching it on would
then not restore the previous schedule).

Two things it cannot put back: Fabric records whoever changed a schedule last as its owner, so after the change the
owner is you; and Microsoft does not document whether switching on a schedule whose start time is in the past starts a
run at once, as creating one does.

### An example, on synthetic data

From `tests/test_sw5_sweep_apply.py`, with the calls faked. The dry run for a pipeline's hourly schedule (abridged):

```json
{"target": "bbbbbbbb-0000-0000-0000-000000000002/dddddddd-0000-0000-0000-000000000002", "action": "switch_off",
 "item": {"id": "bbbbbbbb-0000-0000-0000-000000000002", "name": "nightly_copy", "type": "DataPipeline",
          "schedule_id": "dddddddd-0000-0000-0000-000000000002"},
 "now": {"enabled": true, "configuration": {"type": "Cron", "interval": 60, "startDateTime": "2026-11-01T06:00:00",
                                           "endDateTime": "2036-11-01T23:59:00", "localTimeZoneId": "UTC"}},
 "status": "ready",
 "would": "Switch this schedule of nightly_copy (DataPipeline) off: enabled true -> false; nothing else changes.",
 "request": {"method": "PATCH",
             "url": "https://api.fabric.microsoft.com/v1/workspaces/0f0f0f0f-.../dataPipelines/bbbbbbbb-.../jobs/execute/schedules/dddddddd-...",
             "body": {"enabled": false, "configuration": {"type": "Cron", "interval": 60, "...": "as it is"}}},
 "needs": "(DataPipeline.Execute.All or Item.Execute.All) and (DataPipeline.ReadWrite.All or Item.ReadWrite.All)",
 "confirm": "off-c39af6583b"}
```

The receipt after the yes (abridged), and its Markdown row:

```json
{"receipt": "rcpt-82890443dc79", "action": "switch_off", "at": "2026-12-01T10:00:00Z", "by": "Alpha Tester",
 "workspace": "0f0f0f0f-0000-0000-0000-000000000001",
 "target": "bbbbbbbb-0000-0000-0000-000000000002/dddddddd-0000-0000-0000-000000000002",
 "previous": {"enabled": true, "configuration": {"type": "Cron", "interval": 60, "...": "as it was"}},
 "after": {"enabled": false, "configuration": {"type": "Cron", "interval": 60, "...": "unchanged"}},
 "verified": true,
 "undo": {"tool": "sweep_apply", "switch_on": [{"receipt": "rcpt-82890443dc79", "action": "switch_off", "...": "the fields above"}]}}
```

```text
| When (UTC) | By | Action | Item | Id | Previous schedule | Receipt |
| 2026-12-01T10:00:00Z | Alpha Tester | switch_off | nightly_copy (DataPipeline) | `bbbbbbbb-…/dddddddd-…` | `{"configuration":{…,"interval":60,"type":"Cron"},"enabled":true}` | `rcpt-82890443dc79` |
```

### What it never does

- Delete anything: `sweep_apply` never deletes a schedule or an item. It never runs, refreshes or adds anything either.
- Change a schedule before a dry run and that item's own yes, or change anything but `enabled`.
- Change who owns a model, a capacity's state or size, or anything in Entra or Azure.

## The Clean up view in /app and the Krusgraph item

Round SWV1, 22 December 2026. The same findings, and the same switch, without calling a tool by name: a "Clean up"
section at the end of /app (below the chat), and a "Clean up" tab in the Krusgraph item in Fabric (the ribbon's Clean
up, on the item's own workspace). Code: `fabric_backend/guided_cleanup.py` (it calls `sweep_readers` and `sweep_apply`;
none of their rules is repeated), `fabric_backend/static/cleanup/`, and in the item `CleanupView.tsx`.

- **Off by default, and unchanged when off.** The view exists only with `KRUSGRAPH_SWEEP=1`: without it /app's page
  is the same bytes as before, `/app/api/cleanup` and `/static/cleanup/` answer the site's 404, the workload has no
  `/workload/v1/cleanup` route and its `/access` answer is as before. With `KRUSGRAPH_SWEEP=1` alone the view reads
  and shows; the yes or no per schedule, the dry run and the confirm need `KRUSGRAPH_SWEEP_APPLY=1` too.
- **What it shows.** Per finding: the rule and its title, the item, what the rule found and why, the evidence the
  sweep counted (load in minutes per 30 days, not capacity units or money), and what Krusgraph cannot see.
- **Yes or no per schedule, then a dry run.** Only the schedules the read offered can be chosen, at most 10. The dry
  run reads each one as it is now and shows the exact request; nothing is written.
- **A typed confirm.** "switch off" (case and spaces aside) sends only the PATCHes the dry run showed: a request the
  dry run did not announce is refused before it leaves the server. A dry run's confirm is used once. In /app the
  confirm passes /app's own write gate, as Create does; in the item the workload's licence gate, as Lifecycle's
  Approve does.
- **A receipt with Undo.** Each switched schedule gets a receipt (when, by whom, the schedule before and after, read
  back). Undo is its own dry run and a typed "switch on"; it puts back the schedule the receipt kept. The view holds
  receipts for an hour; the receipt as a Markdown row is there to keep.
- **A missing permission is said in plain words.** Without Item.Execute.All (a notebook's schedule) or
  Dataset.ReadWrite.All (a model's refresh), the dry run still shows the change, says which permission is missing, the
  steps an administrator takes in Entra for the app the person signed in to (/app: the Krusgraph MCP app; the item: the
  workload's app), how to do it in Fabric by hand, and the documented call to copy. Nothing is sent for that row.
- **Never.** The view only switches a schedule off, and back on from its receipt. It deletes nothing: no schedule, no
  item, no data. The MCP tools never delete; the Krusgraph item's retire soft-deletes only items Krusgraph built, and
  only those that carry its plan marker.

Tests: `tests/test_swv1_cleanup_view.py`, `tests/test_swv1_cleanup_browser.py` (Chromium at 1280 and 390 px, axe-core),
`workload/Workload/app/items/ModelItem/swv1Cleanup.test.tsx`.

## What it cannot see

- Capacity units per item: they are only in the Capacity Metrics app. Run, refresh and CPU time are time, not CU.
- System load on an endpoint ("Run by System"): Query Insights stores only statements run in a user's context.
- Who opens reports, and reports, Excel workbooks or apps in other workspaces that use a model here.
- Shortcuts and readers outside the workspace, and other workspaces on the same capacity.
- Spark job definitions, dataflows, copy jobs, lakehouse maintenance, materialized lake views and eventstreams' own
  schedules; an eventhouse's own queries and ingestion.
- Runs older than the 100 most recent per item (Fabric keeps no more); statements older than 30 days or from the last
  15 minutes or so.
- Whether anyone needs the freshness a schedule gives, and whether a name tells the truth.

More on finding what drives a capacity's cost, with or without Krusgraph: [CAPACITY-COST.md](CAPACITY-COST.md). Code:
`fabric_backend/sweep_readers.py`, `fabric_backend/sweep_apply.py`; tests: `tests/test_sw2_cost_sweep.py`,
`tests/test_sw3_cost_sweep.py`, `tests/test_sw4_cost_sweep.py`, `tests/test_sw5_sweep_apply.py`.
