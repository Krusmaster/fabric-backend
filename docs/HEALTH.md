# Health over time: `krusgraph.health`, drift, alerts and the health word

Round n200, the first build round of [LIFECYCLE-DESIGN.md](LIFECYCLE-DESIGN.md) (section 8, round 1; sections 1.1,
1.2 and 5.3). Written 11 November 2026. The code is `fabric_backend/health.py`; the pipeline notebooks carry it
verbatim, like the check (`pipeline.CHECK_CODE`). No AI, no new permission.

**Status:** unit-tested on SQLite (`tests/test_n200_health.py`, the shop and mill samples) and on a local PySpark
(`tests/test_spark_notebooks.py`). **Not yet run in Fabric:** the Delta table history read, the Key Vault read and the
Adaptive Card post have not run in a Fabric workspace.

## 1. What a pipeline run writes

Every pipeline Krusgraph creates now appends rows to one table in the lakehouse:

- `krusgraph.health` on a lakehouse with schemas (the pipeline needs one);
- `krusgraph_health` on a lakehouse without schemas (the code supports it; the pipeline is not offered there).

The table is made on the first run and only ever appended to. Nothing is deleted or updated.

| Column | Type | Example | Note |
|---|---|---|---|
| `run_id` | string | the pipeline run id | `@pipeline().RunId`, handed to the silver and check notebooks; `manual-<12 hex>` for a notebook run by hand |
| `checked_at` | timestamp | 2026-11-11T06:00:00Z | UTC |
| `plan_id` | string | `plan-0123456789ab` | The plan the outputs were built from, as `outputs.json` records it |
| `schema_fingerprint` | string | `sha256:00112233445566ff` | The same plan's fingerprint |
| `check` | string | `orphans` | One of `key`, `orphans`, `join_rows`, `join_sums`, `row_count`, `freshness`, `quarantine`, `drift` |
| `object` | string | `silver.order_items.order_id` | A table, a view, a column, a relationship's source columns |
| `rule` | string | `R1` | The engine's rule (K0–K6, R0–R6), or the kind of finding (below) |
| `status` | string | `fail` | `pass`, `warn` or `fail` |
| `count` | bigint | 1 | Rows, NULL or duplicate keys, orphans, quarantined rows, minutes, or differing amounts (below) |
| `baseline` | bigint | 0 | The same count in the previous run of the same plan; empty on the first run |

**Never a row value.** The rows hold names, rules, statuses and counts. No key value, no sample row, no amount. For
`join_sums` the row says only whether the sums match; `count` is the number of amount columns that differ, never a sum.
The quarantine table keeps its rows as before (in the customer's lakehouse); the health table only counts them.

### The checks

| `check` | `object` | `rule` | `count` | `status` |
|---|---|---|---|---|
| `key` | `silver.<table>` | the key's rule | NULL keys plus duplicated values | `fail` when a key silver de-duplicates on does not hold; `warn` for a key guessed from names (n208: silver kept every row, reported, never a failure) |
| `orphans` | `silver.<table>.<column>[+<column>]` | the relationship's rule | rows without their row in the target | `fail` on any orphan |
| `join_rows` | `gold.<view>` | `rows` | the difference between the rows before and after the join | `fail` when it is not 0 |
| `join_sums` | `gold.<view>` (only views with an amount) | `sums` | amount columns whose SUM differs | `fail` when it is not 0 |
| `row_count` | `silver.<table>`, `gold.<view>` | `rows` | rows | `warn` when it fell by 50 % or more against `baseline` (the owner's `ROW_COUNT_DROP`) |
| `row_count` | a silver table or gold view that is not there | `missing` | 0 | `fail` (the check stops the run, after writing) |
| `freshness` | `<source schema>.<table>`, each table silver reads | `minutes since last write` | minutes since the last commit that wrote rows | `warn` after 2 schedule intervals, `fail` after 3 (`FRESHNESS_WARN_INTERVALS`, `FRESHNESS_FAIL_INTERVALS`) |
| `freshness` | the same | `no history` | empty | `warn`: the table has no readable Delta history (a shortcut to files, say) |
| `quarantine` | `silver.<table>` | the rule that put rows there | rows quarantined in this run | `warn` when rows were set aside; one `pass` row (`all`, 0) when none were |
| `drift` | see section 2 | the kind of drift | 1 | `fail` when it breaks silver or gold, `warn` otherwise; one `pass` row (`plan`, 0) without drift |

The schedule interval is the pipeline's own: every N hours gives N × 60 minutes; a daily schedule, or none, gives one
day (`SCHEDULE_MINUTES` in the check notebook).

**Freshness from the table history, not from the rows.** `DESCRIBE HISTORY <table> LIMIT 50` gives Delta's commits;
the first one that wrote rows is used (maintenance commits such as `OPTIMIZE`, `VACUUM`, `SET TBLPROPERTIES` or a
column change are skipped). Only the commit time is read, never a value in the rows.

The **baseline** is the latest earlier run of the same `plan_id` (another plan's runs are never compared). A new
plan starts without a baseline.

## 2. Drift against the plan, before anything is written

The pipeline's silver notebook (only the one Create puts in the pipeline; the stand-alone silver draft is unchanged)
starts with a drift cell. It compares the source tables now (the Spark catalog: tables, columns and types) with the
plan the outputs were built from (written into the cell). Types are compared by family (text, integer, decimal, float,
bool, date, timestamp, binary), because the plan reads them from the SQL endpoint and Spark names them its own way.

| Finding (`rule`) | Breaks the run? |
|---|---|
| `table_removed`: a source table silver reads is gone | Yes |
| `column_removed`: a column a key, a relationship, an ordering column or a gold view uses is gone | Yes |
| `column_removed`: a column nothing Krusgraph built uses is gone | No |
| `type_changed`: another type family | No |
| `column_added` | No |
| `table_added` (a table in the source schema the plan did not have) | No |

A read-only source (n201: a mirrored database, read by its OneLake path) is compared by the same path the silver
notebook reads, `Tables/<schema>/<table>` and else `Tables/<table>`; its freshness is read from the same paths' history,
and new tables are not listed.

A breaking drift writes its rows, sends the alert when one is set, and stops the run with the reason (`DriftBreaks`:
"... so the run stops before anything is written: orders.order_id is gone ..."). No silver table is written. A
non-breaking drift is recorded and the run goes on. Keys and relationships are not re-inferred in the notebook (that
needs this library); the item's review and Update do that.

## 3. Alerts

The drift monitor (`create_drift_monitor`) has an e-mail alert that needs no Key Vault and no webhook: an Office 365
Outlook activity in its pipeline that your own Fabric sends from (Krusgraph never sends e-mail). See
[NOTEBOOKS.md](NOTEBOOKS.md), *The e-mail alert*. The health and rules notebooks below still use the Key Vault path.

### Teams or Power Automate (optional)

1. Make the webhook: in Teams, a workflow "When a Teams webhook request is received" that posts to a channel; or a
   Power Automate flow with an HTTP trigger that sends an e-mail.
2. Put its address in an **Azure Key Vault** secret. The identity that runs the pipeline needs to read that secret.
3. In Fabric, open the pipeline, **Parameters**, and set `alert_key_vault` (`https://<vault>.vault.azure.net/`) and
   `alert_secret_name`. `alert_on` is `fail` (a card when a check fails or a drift breaks the run) or `warn` (warnings
   too).

The address never appears in code, in the notebooks or in the pipeline: the notebook reads the secret at run time
(`notebookutils.credentials.getSecret(vault, name)`, which uses the run's own credentials; Learn,
`data-engineering/microsoft-spark-utilities.md`, ms.date 2026-07-08). The card is an Adaptive Card 1.4 built from the
health rows only (status, check, object, rule, count and last run's count), so it carries no row value. A failed
alert never fails the run and its message never shows the address. A Fabric connection is not offered: notebook code
has no documented way to read one (Unverified).

### Fabric's own e-mail on a failed run (free)

Fabric sends a free e-mail when a **scheduled** run fails (preview; not for manual runs). Learn,
`fabric/admin/monitoring-hub-alerts` (ms.date 2026-09-21):

1. In Fabric, open **Monitor** (the new Monitor experience).
2. Under **Manage**, select **Alerts**, then the **Schedule failure emails** tab, then **+ Configure notifications**.
3. Choose the pipeline, then **Select a scheduled item**.
4. In **Select recipients**, add Entra users or groups, then **Save**.

You need Contributor in the workspace or Write on the pipeline. The pipeline's card (its `steps`) says this after
every Create; the create_pipeline answer also has it under `health`.

## 4. The health word: `POST /workload/v1/health`

A read-only route of the workload engine for the item's data product page (n198 shows it). It runs as the signed-in
user (on-behalf-of, like every workload route) and reads the health table through the lakehouse's SQL analytics
endpoint. It changes nothing in Fabric.

Request:

```json
{
  "workspace": "<workspace id>",
  "source": "<lakehouse id>",
  "source_name": "shop_lh",
  "products": [{"name": "Sales", "plan_id": "plan-0123456789ab"}]
}
```

`products`: 1 to 50 entries; `plan_id` as `outputs.json` records it (`plan-<hex>`); `name` is echoed back.
`source_name` is optional (used in error messages).

Answer (HTTP 200):

```json
{
  "products": [
    {
      "name": "Sales",
      "plan_id": "plan-0123456789ab",
      "health": "red",
      "run_id": "5f0c…",
      "checked_at": "2026-11-11T06:00:00Z",
      "checks": 38,
      "findings": [
        {"check": "orphans", "object": "silver.order_items.order_id", "rule": "R1", "status": "fail", "count": 1, "baseline": 0},
        {"check": "quarantine", "object": "silver.orders", "rule": "K1", "status": "warn", "count": 1, "baseline": 1}
      ]
    }
  ],
  "table": "krusgraph.health",
  "read_as": "the signed-in user",
  "note": "Nothing was created or changed in Fabric. The health table holds names, rules, statuses and counts, never a row value."
}
```

**The Data product page's form** (n198's editor sends it): `{"workspace": "<the Model's workspace id>", "item_id":
"<the Model item's id>", "product": "Sales"}`. The engine reads the Model item's own definition (Get Item Definition,
as the user): `source.json` gives the lakehouse (its `target` for a read-only source such as a mirrored database, the
lakehouse the build wrote to) and `outputs.json` the plan id (`product.plan.plan_id`, else the latest `created[].plan`).
The answer is the one above plus, at the top, the one product's `word` (also as `status`), `words` (a short sentence,
"1 failed, 5 warning(s) in the latest run") and `checked_at`. Without a recorded plan or lakehouse the word is
`not checked yet` and no SQL is sent.

| `health` | When |
|---|---|
| `red` | a row of the latest run of this plan has `fail` |
| `amber` | a row has `warn`, or the run wrote only drift rows (it stopped before the check, or is still running: a finding with `check: "run"` and a `why`) |
| `green` | every row of the latest run passed |
| `not checked yet` | no run of this plan is in the table (or the table does not exist yet; the `note` says so) |

`findings` are the `warn` and `fail` rows of the latest run, failures first. `checked_at` is the latest row's time.
Errors use the workload's usual `{error, kind, hint}` (400 for a bad request; the SQL endpoint's own errors as on the
other routes). The SQL endpoint may show a fresh Delta write a little later (Unverified how long).

## 5. Where it lives

| Part | File |
|---|---|
| The verbatim notebook code (`ALERT_CODE`, `DRIFT_CODE`, `HEALTH_CODE`), the specs, the read SQL and `summarize` | `fabric_backend/health.py` |
| The daily rules: the rule set (`daily_rules`) and its runner (`RULES_CODE`) | `fabric_backend/health.py` |
| The daily rules notebook (`daily_rules_cells`) | `fabric_backend/monitor.py` |
| The check notebook's parameters and cells, the pipeline's parameters | `fabric_backend/pipeline.py` |
| The drift cell in the pipeline's silver notebook | `fabric_backend/silver.py` (`cells`, when the spec has `drift`) |
| The plan mark handed to the pipeline; `POST /workload/v1/health` | `fabric_backend/workload_api.py` |
| The pipeline card's steps and `health` | `fabric_backend/server.py` (`create_pipeline`, `PIPELINE_HEALTH_STEPS`) |
| HL1: the health model and report on the table (section 7) | `fabric_backend/health_model.py`; `create_drift_monitor(health_model=true)` in `fabric_backend/server.py` |

`export_item_definitions(items=["pipeline"])` exports the check notebook with the health step; its silver notebook stays
the stand-alone draft (no drift cell).

## 6. The proven rules, every day (round BL14, 21 November 2026, backlog P-27)

Written 21 November 2026 by round BL14. A rule is `proven` here, and in the table's `check` column, when
`validate_plan` counted it against the rows and every row held. Each is counted again every day, against the same rows, by a separate nightly notebook. The code is `health.daily_rules` (the rule set), `health.RULES_CODE` (the
runner, written into the notebook verbatim) and `monitor.daily_rules_cells` (the notebook). No AI, no new permission.

**Status:** unit-tested on SQLite and, where PySpark is installed, on a local Spark (`tests/test_bl14_daily_rules.py`,
the shop sample with a break planted between two runs). **Not run in Fabric.** Nothing in this round created,
imported or scheduled a notebook in a workspace. Running health and alerts once in Fabric (backlog P-01) is still
the founder's to do, and comes first.

### The rule set

`health.daily_rules(plan, validation, plan_mark)` turns `validate_plan`'s answer (`evidence.validate`) into rules.
Only what was counted becomes a rule:

| Rule id | What it says | `allowed` |
|---|---|---|
| `key:<table>` | the key counted unique (no NULL, no duplicate) stays so | 0 |
| `orphans:<source>.<cols>:<target>` | the link's orphans stay at or below what was counted | the counted orphans |
| `level:<table>.<amount>` | a counted header amount stays one value per header (its header key counted unique, or a flat table's pattern) | 0 |

A key that was not unique, a link or amount that was not counted and a conditional link are listed under `not_rules`
with the reason, and named at the top of the notebook as not checked. They are never checked as if proven.

Each rule carries its own read-only Spark SQL that returns one count `n`: the same statements `validate_plan` counts
with (`evidence.key_sql`, `evidence.relationship_sql`), in Spark's dialect. So the count a rule shows on day one is the
count `validate_plan` showed (the tests check this on the shop).

### What a run writes

The notebook (plain Python on spark, no `%pip`, no import of this library) runs every rule and appends one row per
rule to the same health table (section 1): `check` = `proven`, `object` = the table or link, `rule` = the rule id,
`status` = `pass` while the count is at or below `allowed`, else `fail`, `count` = the count, `baseline` = the same
rule's count in the last daily run, `checked_at` = the time. A rule whose statement cannot run (a table gone) is a
`fail` with an empty count. No row value is written, and the table's columns are unchanged.

The change against the last run is read from the rows: `first run`, `new break`, `still broken`, `fixed` or
`unchanged`. The notebook prints it per rule. The pipeline's own baseline (section 1) leaves the daily runs out, so the
two do not mix.

### The alert

When a rule breaks, the existing webhook (section 3, a Key Vault secret; empty means no alert) gets one line per broken
rule, built from the rule set and the counts only:

> BROKE orphans:order_items.product_id:products: every order_items row with a value in product_id finds its products
> row, but for at most 0 (rule R1). Now 1 order_items row(s) without their products row, allowed 0 (counted when the
> plan was validated); broken since 2026-11-12 06:00 UTC (1 run(s), new break); last held 2026-11-11 06:00 UTC.

"Since" is the first run of the unbroken row of failing runs of that rule. The text is the same for the same rows.

### What is left

- P-01: one run of health and alerts in Fabric (the founder's). Then the daily rules notebook, imported and scheduled by
  the owner.
- No tool creates or schedules this notebook yet. A later round can add it next to `create_drift_monitor`.
- Seeing the rules day by day: round HL1 (section 7) builds a semantic model and a report on the table.
- The rule set is made from one `validate_plan` answer. A new validation gives a new rule set. Nothing updates it
  automatically.

## 7. The health model and report, per data product (round HL1, 11 December 2026, backlog P-30 step 1)

Written 11 December 2026 by round HL1. P-30 asks for something like Fabric Capacity Metrics for Krusgraph: per data
product, the proven rules day by day. Step 1 is a Direct Lake semantic model and a one-page report on the health table,
in the customer's own workspace. Listing them as an app and packaging them is step 2, later.

**Status: built, not run in Fabric.** Unit-tested (`tests/test_hl1_health_model.py`: the TMDL, the report's PBIR parts
against Microsoft's published schemas, the REST calls mocked, the consent case). No model or report from it has been
created in a workspace, and the health table itself has not been written in Fabric yet (P-01 comes first).

### How to ask for it

`create_drift_monitor` with `health_model=true` (a dry run by default; `dry_run=false` creates):

| Parameter | Meaning |
|---|---|
| `workspace`, `source` | The workspace and the lakehouse that holds the health table (the lakehouse the pipeline writes to) |
| `name` | Base name: the model is `<name>_health`, the report `<name>_health_report`; items of these names are updated in place |
| `product` | The data product's name in titles; default the schema |
| `plan_id` | The data product's plan id (`plan-<hex>`, create_pipeline's `health.plan_id`). Empty: the plan of `source` and `schema`, as create_pipeline records it without `keys` or `confirmed` |

The dry run lists the model (its TMDL parts and measures) and the report (its visuals and PBIR parts) and the two REST
calls. The create makes the model (`SemanticModel.ReadWrite.All`), then the report bound to it by id
(`Report.ReadWrite.All`), or `Item.ReadWrite.All` for both. A missing permission answers `kind: consent` naming the
scope of the step Fabric refused; a model made before a refused report stays and is named in `result`. Nothing is
deleted, refreshed or scheduled.

Why an option on `create_drift_monitor` and not a tool of its own: it belongs with the monitoring (the drift monitor
and the daily rules write and read the same lakehouse), the tool is already outside the default listing of 16 tools
(`tool_listing.DEFAULT`), and a new tool would change the registered tool count and every text that states it.

### The model

One table, `health`, Direct Lake on the lakehouse's SQL analytics endpoint (`krusgraph.health`; `krusgraph_health` on a
lakehouse without schemas). It reads a fixed list of the table's columns: `run_id`, `checked_at`, `plan_id`, `check`,
`object`, `rule`, `status`, `count`, `baseline` (`schema_fingerprint` is left out). None is named like personal data,
and a column added to the table later does not reach the model. No row value is written into the definition: the only
literals are Krusgraph's own words for checks and statuses and the data product's plan id, which every measure filters
on.

| Measure | What it counts, in the latest check run in view |
|---|---|
| Rules holding | proven rules (`check` = `proven`) with status `pass` |
| Rules broken | proven rules with status `fail` |
| Rules checked | proven rules |
| Orphan rows | the counts of the proven `orphans:` rules |
| Doubled totals | proven `level:` rules that fail: a header amount that no longer holds one value per header, so a sum over its line rows would count it more than once |
| Gold sums that differ | the pipeline check's `join_sums` count |
| Last check | the latest `checked_at` of the proven rules (UTC) |
| Change since previous check | Rules holding now minus the run before; blank on the first run |

"Latest check run in view" makes a card show the latest run and a chart over `checked_at` show each run.

### The report

One page, "Health": cards for Rules holding, Rules broken, Doubled totals, the change since the previous check and the
last check; a line chart of Rules holding by check run; a bar chart of Orphan rows by relationship (the rule's
`object`). The same PBIR format and theme as `create_report`'s page.

### What the founder tests in Fabric

1. After P-01 (a pipeline run and the daily rules notebook in a workspace), the dry run with `health_model=true`, then
   `dry_run=false`.
2. The model opens and its Direct Lake table loads; the report's cards match a count of the health table's rows.
3. A second daily run moves the line chart and the change card.

