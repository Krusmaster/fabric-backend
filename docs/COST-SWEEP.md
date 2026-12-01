# What runs on your capacity with no use: `cost_sweep`

Round SW4, 1 December 2026. `cost_sweep` reads one Fabric workspace and lists what runs there that nothing seems to
use: schedules that feed nothing downstream, models refreshed for nobody, SQL endpoints queried around the clock by
something that is not a person, eventhouses nothing reads, hours when nothing runs, and items that look like a test or
a copy. Each candidate comes with the evidence it was read from and with what Krusgraph cannot see. It is one ranked
list, not a dashboard, and it changes nothing.

**Status: unit-tested on synthetic reads; not yet run against a live workspace.** The tool is off by default (see
"Switching it on").

## Switching it on

`cost_sweep` is registered only when the operator sets `KRUSGRAPH_SWEEP=1` on the server. It is never in the default
listing of 16 tools; with the setting on it answers when called by name:

```text
cost_sweep(workspace="<workspace name or id>", days=30)                  # the whole workspace, one ranked list
cost_sweep(workspace="<workspace>", source="<lakehouse or warehouse>")   # one SQL endpoint in detail
```

`days` is 1 to 30 (Query Insights keeps 30 days). With the setting on, the next steps after a Create also offer
"What runs here with no use", under More.

## What it never does

- **No change, no delete.** It reads. Every next step is a manual step for a person; Krusgraph never deletes an item.
  Switching a schedule off from Krusgraph, with a dry run and a yes per item, is a later round.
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
(minutes per 30 days and of what, or none), `says` (one line), `next_step`, `cannot_see`; R1 also `lineage`. Around the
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
`fabric_backend/sweep_readers.py`; tests: `tests/test_sw2_cost_sweep.py`, `tests/test_sw3_cost_sweep.py`,
`tests/test_sw4_cost_sweep.py`.
