# Find what drives your Fabric capacity cost

Round DMS1, 1 December 2026. A method in five steps, for a capacity admin who sees a bill or a utilisation that nobody
can explain. It is general: it works for any F capacity, with or without Krusgraph. What it says about Fabric comes
from Microsoft Learn (the repository `MicrosoftDocs/fabric-docs` at commit `0374a4d`, 23 November 2026; the file is
named at each statement) and, where marked, from Fabric Community threads, which are reports and not documentation.
Nothing here was measured by Krusgraph.

The one code change of the round: every connection Krusgraph opens to a SQL analytics endpoint now carries the
application name `Krusgraph` (`fabric_backend/platforms/fabric.py`, `APPLICATION_NAME`; unit-tested in
`tests/test_server_queries.py`, not yet seen in a live Query Insights view). Step 3 uses it.

## The two things a capacity costs

- **The capacity itself.** An F capacity is an Azure resource billed per second while it is Active, used or not, with
  an optional yearly reservation (`docs/enterprise/licenses.md`). The size you pay for does not change with use.
- **What runs on it.** Every operation draws capacity units (CU). Use does not change the bill of a pay-as-you-go
  capacity, but it decides which size you need, whether you are throttled, and what is added when you pause (step 5).

So "what does it cost" is two questions: is the capacity on when nobody needs it (step 1), and what uses it while it is
on (steps 2 to 4).

## Step 1. Cost Management: cost per meter per day

In the Azure portal: Cost Management, Cost analysis, scope the capacity's resource group, group by **Meter**,
granularity **Daily**. The same from a shell, as a query of the Cost Management Query API (replace the placeholders;
the signed-in account needs Cost Management Reader on the scope):

```bash
az rest --method post \
  --url "https://management.azure.com/subscriptions/<subscription-id>/resourceGroups/<resource-group>/providers/Microsoft.CostManagement/query?api-version=2023-11-01" \
  --body '{
    "type": "ActualCost",
    "timeframe": "Custom",
    "timePeriod": {"from": "<yyyy-mm-dd>", "to": "<yyyy-mm-dd>"},
    "dataset": {
      "granularity": "Daily",
      "aggregation": {"totalCost": {"name": "Cost", "function": "Sum"}},
      "grouping": [{"type": "Dimension", "name": "Meter"}],
      "filter": {"dimensions": {"name": "ResourceId", "operator": "In",
        "values": ["/subscriptions/<subscription-id>/resourceGroups/<resource-group>/providers/Microsoft.Fabric/capacities/<capacity-name>"]}}
    }
  }' --query "properties.rows" -o table
```

What to read from it:

- A flat amount every day is the capacity being Active around the clock. That is step 5, not a workload problem.
- The meter names are the "Azure billing meter" column of `docs/enterprise/fabric-operations.md` (for example
  *Data Warehouse Capacity Usage CU*, *OneLake Storage*). They say which experience, not which item or who.
- A day that costs more than its neighbours on a capacity that was paused that day is the pause adding what was still
  smoothed (step 5).

## Step 2. Capacity Metrics app: which item, which operation, run by whom

Install the Microsoft Fabric Capacity Metrics app (`docs/enterprise/metrics-app-install.md`). On the **Item history**
page (preview, `docs/enterprise/metrics-app-item-history-page.md`) filter by **Experience**, **Operation** and
**Run by**, and sort the items by CU. Three readings matter:

- **Run by.** A user's name is a statement that user, or an app signed in as that user, sent. *System* is what Fabric
  ran on its own.
- **Operation.** For a lakehouse's SQL analytics endpoint it is *SQL Endpoint Query*; for a warehouse, *Warehouse
  Query* (`docs/enterprise/fabric-operations.md`, `docs/data-warehouse/usage-reporting.md`).
- **Experience or workload "DMS".** The app's own name for the Warehouse workload: "The table entry for **DMS** is
  your Warehouse workload" (`docs/data-warehouse/how-to-observe-utilization.md`). Microsoft Learn does not spell the
  abbreviation out. It covers the warehouse and the SQL analytics endpoint of a lakehouse, because both run on the same
  SQL engine.

What Learn says is charged under those operations:

- "Compute charge for all user-generated and system-generated T-SQL statements" (`usage-reporting.md`). System-generated
  statements include metadata sync and other background tasks (`docs/data-warehouse/pause-resume.md`) and data
  compaction (`usage-reporting.md`).
- "Queries on system catalog views and dynamic management views are billable queries", and a cross-database query is
  reported against the item it started from (`usage-reporting.md`).
- Most Warehouse operations are *background* and smoothed over 24 hours, so the timepoint page lists operations that
  ran up to a day earlier (`usage-reporting.md`, `docs/data-warehouse/compute-capacity-smoothing-throttling.md`). CU
  shown at a quiet hour is often yesterday's work, not something running now.

On the **Timepoint** page, select a background operation of a warehouse item and use **Monitor in warehouse**
(`docs/enterprise/metrics-app-timepoint-page.md`) to go from the CU to the queries.

## Step 3. Query Insights: which statements

Run this on the warehouse or SQL analytics endpoint that step 2 pointed at, for the hours it pointed at. Query Insights
keeps 30 days (`docs/data-warehouse/query-insights.md`).

```sql
SELECT   CAST(start_time AS date)              AS day,
         login_name,
         program_name,
         COUNT(*)                              AS statements,
         SUM(allocated_cpu_time_ms) / 1000.0   AS cpu_seconds,
         MIN(start_time)                       AS first_seen,
         MAX(end_time)                         AS last_seen
FROM     queryinsights.exec_requests_history
WHERE    start_time >= '<yyyy-mm-dd>' AND start_time < '<yyyy-mm-dd>'
GROUP BY CAST(start_time AS date), login_name, program_name
ORDER BY cpu_seconds DESC;
```

Then the statements themselves, for the top row:

```sql
SELECT TOP 50 start_time, allocated_cpu_time_ms, row_count, label, command
FROM   queryinsights.exec_requests_history
WHERE  program_name = '<program name>' AND start_time >= '<yyyy-mm-dd>'
ORDER  BY allocated_cpu_time_ms DESC;
```

- `program_name` is the application name of the connection (Learn's own example filters on it in
  `docs/data-warehouse/configure-custom-sql-pools-api.md`). Krusgraph's connections say `Krusgraph` from this round on;
  an API for GraphQL, a data agent, a Power BI model, SSMS and VS Code each say their own.
- `allocated_cpu_time_ms` is CPU time, not CU. Use it to rank and to compare, not to recompute the bill.
- Statements counted here do not have to add up to the app's CU: the *System* part of step 2 may not appear as rows
  you can read. When the user rows are small and *System* is large, go to step 4 and, if nothing there fits, open a
  support request with the item id and the hours.
- This query is itself a billable query (a view in `queryinsights`), and it wakes an idle endpoint.

Microsoft's Query Capacity Correlation report puts steps 2 and 3 on one time axis
(`docs/data-warehouse/correlate-capacity-metrics-query-insights.md`, the `microsoft/fabric-toolbox` repository).

### Who reads a SQL endpoint: `cost_sweep` (round SW2)

Krusgraph can run step 3 for you on one lakehouse SQL analytics endpoint or warehouse, with your own sign-in and the
**Contributor** role or higher (Query Insights needs it; with less the answer is `kind: no_access`). It is registered
only when the operator sets `KRUSGRAPH_SWEEP=1` (off by default) and is never in the default listing of 16 tools; with
the setting on it answers when called by name: `cost_sweep(workspace=..., source=..., days=30)` (1 to 30 days). It is
read-only, changes nothing and states no money. Unit-tested on synthetic Query Insights rows; not yet run against a
live workspace.

- **What it runs:** two `SELECT`s on `queryinsights.exec_requests_history` over the window (statements per day, hour,
  `login_name` and `program_name`; and the 25 heaviest `query_hash` and `label` shapes). The answer says it ran two;
  they are billable, wake an idle endpoint and show in Query Insights within about 15 minutes.
- **What it answers:** per login and program (rows without a login kept apart as `(no login)`, Krusgraph's own as
  `kind: krusgraph`): statements, CPU and elapsed seconds, per day and per hour of the day (UTC), first and last seen,
  weekend days; the ten heaviest query shapes with every literal replaced by `?`; `cannot_see`; and `empty` for a
  window without statements.
- **Rule R1, background load with no users**, by fixed thresholds: a reader is *steady* when it has statements on at
  least 3 days, on at least 80 % of the days from its first to its last, in at least 20 of the 24 hours, and on a
  weekend day whenever its days include one; R1 holds when the steady readers sign in as at most two login names (no
  login counts none) or come from one program. The finding shows the readers, their share of statements and CPU, the
  heaviest shapes, what switching them off would free in statements and CPU seconds per day, and a manual next step.
  Whether lineage or schedules explain the load is not checked yet, and the finding says so.
- **What it cannot see:** the *System* part of step 2, CU (CPU seconds are never converted), why an app queries, other
  items on the capacity, statements older than 30 days or from the last 15 minutes. A Fabric SQL database has no Query
  Insights and is refused.

Code: `fabric_backend/sweep_readers.py`; tests: `tests/test_sw2_cost_sweep.py`.

### What runs in a workspace for no use: `cost_sweep` without a source (round SW3)

Called without `source`, `cost_sweep(workspace=..., days=30)` reads the workspace with **REST reads only**, as you:
the items, the schedules and latest runs of pipelines and notebooks (Fabric's Job Scheduler, `Item.Read.All`), the
refresh schedule and history of each semantic model (Power BI, `Dataset.Read.All`), and the definitions of the items
that can name a lakehouse or bind a model (notebooks, pipelines, models as TMDL, reports, APIs for GraphQL, data
agents). It runs no SQL statement and wakes no endpoint. Per workspace, no admin role, no Azure permission, nothing
changed, nothing deleted, no money stated. Fixed rules, the same answer twice on the same reads. Unit-tested on
synthetic reads; not yet run against a live workspace.

| Rule | Holds when (counted) | Class | Shows |
| --- | --- | --- | --- |
| R3, schedule that runs for nothing downstream | An enabled schedule with runs in the window; the item writes to lakehouses Krusgraph can name (a notebook's default lakehouse, a pipeline's notebook activities), and nothing else in the workspace names them in its definition (by id, SQL endpoint id or name), or only R2 models do | B, indication | The schedule, runs, scheduled runs, run minutes, failures, what it writes, what is downstream; run minutes per 30 days |
| R2, model refreshed with no use Krusgraph can see | Refreshed in the window and either named as unused in a list (`Files/krusgraph/unused/`, kind `model`, [MODEL-HYGIENE.md](MODEL-HYGIENE.md)) or with no report in the workspace bound to it and no data agent naming it | B with a list, C without | Refreshes by type, refresh minutes, the refresh schedule, the bound reports, where "unused" comes from |
| R7, items named like a test or a copy | The name matches `test`, `tmp`, `copy`, `_old` or `(1)` (whole words) and no enabled schedule is seen | D, indication | The items, the pattern, schedule and downstream as far as read; by name only |
| C2, runs that fill the interval | The median completed run is longer than 80 % of the schedule's interval (3 runs at least) | tip | Median and interval |
| C3, failed and capacity-limited runs | Any failed run or refresh in the window | tip | Failures per item, those whose error reads as a capacity limit (run_results' catalogue, a heuristic), their hours |
| C7, hours when nothing runs | No run or refresh in the same hours on every day of at least 14 days, every run read | tip | The idle hours (UTC), weekends without runs; one input to a pause decision, never the decision |

With a **lakehouse as the source**, the answer also has **C1**, R3's second branch: from the check notebook's
`krusgraph.health` table (a pipeline Krusgraph made), per plan, how many check runs found a source table written since
the run before; fewer than 1 in 4 (at least 4 runs compared, at least 14 days) is a finding. It costs one statement to
ask whether the table is there and one to read it; the answer counts them.

What it does not do: R3 is not concluded for a pipeline with other activities than notebooks (a copy, a dataflow, a
nested pipeline), nor when a definition could not be read; the answer lists those under `not_checked`. It does not read
Spark job definitions, dataflows, copy jobs, lakehouse maintenance or materialized lake views, who opens reports (that
needs the administrator's activity log), SQL readers (that is R1, with `source`), shortcuts or other workspaces. Fabric
keeps about the 100 most recent runs per item; C7 is not concluded when that cut the window. Reads are capped (40
pipelines and notebooks, 30 models, 60 definitions, the lists of 5 lakehouses), and a cap that was reached is said. A
switch-off with a dry run and a yes per item is a later round.

Code: `fabric_backend/sweep_readers.py` (the SW3 section); tests: `tests/test_sw3_cost_sweep.py`.

### One ranked list: `cost_sweep` over a workspace (round SW4)

Since round SW4, `cost_sweep` without a source gives one list for the workspace, ranked by evidence class: it also
reads who queries each lakehouse's and warehouse's SQL endpoint (R1 above, at most 5 endpoints, two statements each,
counted in the answer), checks R1's last condition (no API for GraphQL, semantic model or data agent in the workspace
reads the endpoint), and adds an idle eventhouse (R4), hours with no activity (R5), the default model's sync setting to
check (R6) and items with the same definition (R7). Rules, classes, the evidence format, an example and what it cannot
see: [COST-SWEEP.md](COST-SWEEP.md).

Since round SW5, a schedule or a model's scheduled refresh that it found can be switched off from Krusgraph with
`sweep_apply` (its own operator setting, off by default): a dry run, a yes per item, a receipt, and `switch_on` to put
the previous schedule back. It never deletes anything: [COST-SWEEP.md](COST-SWEEP.md), "Switching a schedule off, and
back on".

## Step 4. Common causes, and what to do

| Cause | How it shows | What to do | Source |
| --- | --- | --- | --- |
| The endpoint keeps itself in sync | *Run by* System on *SQL Endpoint Query*, more after writes to the lakehouse | Write in fewer, larger batches; run table maintenance so the Delta log is short. The new metadata sync has "a background refresh that checks for data updates periodically" and refreshes when a read arrives and the data is not fresh | `docs/data-engineering/sql-analytics-endpoint-metadata-sync.md`, `sql-analytics-endpoint-performance.md` |
| Warm-up after an idle spell | A burst at the first query after a quiet period or a resume | Expect it; do not wake the endpoint on a timer just to keep it warm, since each wake is work | `docs/data-engineering/api-graphql-performance.md` ("Data source warm-up") |
| A semantic model that syncs from the endpoint | CU that follows no user's work | Older endpoints had a setting *Sync the default Power BI semantic model*; one community thread reports that switching it off cut the endpoint's CU. Learn now says there is "no automatic sync for semantic models" from the endpoint, so check whether the item still has the setting | `docs/data-warehouse/manage-semantic-model.md`; Fabric Community, "Shortcut to deltatable on Onelake generates high CU" (a report) |
| Direct Lake falling back to DirectQuery | *SQL Endpoint Query* run by report users, at report times | Direct Lake on SQL falls back for views and for row-level security defined in the endpoint; Direct Lake on OneLake does not fall back. Model on tables, or set the fallback behaviour | `docs/fundamentals/direct-lake-overview.md` |
| An open SSMS or VS Code connection | Small statements on catalog views under one user's name, `program_name` of the tool | Close the object explorer when done. Community reports disagree on how much this costs; the query in step 3 settles it for you | Fabric Community, "Interactive CU usage when connecting SSMS / VS Code to Fabric" (a report) |
| Schedules | The same statements at the same minute every day or hour | List the schedules of pipelines, notebooks, materialized lake views, semantic model refreshes and graph refreshes in the workspace; lower the frequency or stop what nobody reads | `docs/iq/ontology/resources-troubleshooting.md` (graph refresh), each item's Schedule pane |
| An app that reads on every page view | `program_name` of the API or app, many small statements | Cache in the app; ask for fewer fields | step 3 |

What Krusgraph itself runs, so that you can rule it in or out: it sends T-SQL to the endpoint only during a tool call
(reading the schema, counting keys and references, sample rows), on the signed-in user's own connection, now named
`Krusgraph`. It schedules nothing unless you confirm a schedule for a pipeline it made (`fabric_backend/access.py`).
What you build with it (an API for GraphQL, a data agent, a semantic model) reads the endpoint under its own name when
someone uses it.

## Step 5. Pause, reserve, F0, or a smaller capacity

- **Pause** when the capacity is unused for hours at a time. A paused capacity is not billed for compute; OneLake
  storage is. At the pause, "the remaining cumulative overages and smoothed operations on your capacity are summed, and
  added to your Azure bill" (`docs/enterprise/pause-resume.md`), so a capacity that worked hard just before the pause
  pays for that work then. Everything on it stops answering while paused, and the first queries after a resume pay the
  warm-up of step 4. `docs/DEMO-CAPACITY-ON-DEMAND.md` describes how Krusgraph's own demo capacity is resumed on a call
  and suspended when idle.
- **Reserve** when the capacity is needed most of the day. A yearly reservation lowers the price of an F capacity that
  stays on (`docs/enterprise/licenses.md`). A reservation is a commitment for the period, so check in Azure's own
  reservation terms how it counts hours when the capacity is paused before you plan to do both. Take the current
  prices from Azure's pricing page, not from here.
- **F0 (public preview).** A capacity with no provisioned CUs and no upfront cost: you pay for the CU-hours used, at a
  per-workload on-demand rate, with a spend limit and a quota per billing category
  (`docs/enterprise/on-demand-billing.md`, "F0 capacity"; on-demand billing is marked as in preview there). The rate is
  the regional pay-as-you-go price per CU-hour times a multiplier. In Learn's table on 23 November 2026
  (`docs/enterprise/on-demand-billing-meters-multipliers.md`) the multiplier is 1 for notebook and Spark runs and for
  OneLake, 1.2 for Dataflow Gen2, 1.3 for *Warehouse Query* and *SQL Endpoint Query*, 3 for Power BI semantic models
  and reports, and between 1 and 3 for Data Factory operations. Learn says the multipliers can change, so check Microsoft
  Learn for the current multipliers and limits. On F0 every CU-second of steps 2 to 4 is money, at 1.3 times the
  pay-as-you-go rate for the SQL analytics endpoint, so background work on an endpoint matters more there, not less.
- **A smaller provisioned capacity.** F2 is the smallest F capacity with provisioned CUs in Learn's SKU table
  (`docs/enterprise/licenses.md`). A trial capacity is free for 60 days (`docs/fundamentals/fabric-trial.md`). If step 2
  shows a utilisation far below 100 % after smoothing, the next size down is the saving; if it is the *System* part that
  fills a small capacity, fix step 4 first.

## What this guide cannot tell you

- Why *System* consumption appears on an endpoint nobody queried. Learn names the kinds of background work but gives
  no rate and no schedule for them. Two community threads report it without a confirmed cause. Steps 2 and 3 give you
  the item id, the hours and the split by *Run by*, which is what a support request needs.
- CU per statement. Query Insights gives CPU time; the app gives CU per operation and item.
