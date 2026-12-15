# Choose how to build: dbt, notebooks, views or Dataflow Gen2

Round DBTC1, 15 December 2026. Krusgraph checks a plan (the keys, the relationships and the traps in your tables,
counted against the rows) and then drafts what a team builds from it. Fabric offers several ways to build, and teams
differ. This page is a guide, not a ranking: it says when each path fits, which Krusgraph draft goes with it, and what
we have and have not tried. Where a sentence rests on Microsoft's or the dbt adapter's documentation, the source and
the date it was read are given; the list is at the end.

In short:

| Your team | Path | Krusgraph's draft | Status of the draft |
| --- | --- | --- | --- |
| writes SQL, keeps it in Git, runs tests in CI, has many marts | dbt (dbt-fabric) on a Fabric Warehouse | `dbt_schema` with `project=true` | built; unit-tested; dbt not run by us |
| works in a lakehouse with Delta tables at volume, MERGE or change data, semi-structured data, ML features | PySpark notebooks | `silver_notebook_draft`, `gold_views_draft` (and `create_silver_notebook`, `create_gold_views` with a dry run) | built; ran in Fabric on 7 November 2026 ([NOTEBOOKS.md](NOTEBOOKS.md)) |
| needs only a thin gold layer over tables that are already clean | T-SQL views | `create_views` (its dry run shows the SQL) | built |
| builds in a low-code tool | Dataflow Gen2 | none; the hand-over: `data_dictionary`, `join_path`, `review_plan` | no dataflow draft (not built) |
| has both kinds of people | notebooks for silver, dbt for gold | both of the above, from one plan | each part as above; the combination not run by us |

## The same checked plan feeds every path

Whichever path the team takes, it starts from the same plan:

- **Keys.** Every key carries the rule that found it (K0 to K5, or a pack's rule). The silver notebook removes
  duplicates only on a key that was declared, given by a person or counted unique in the rows ([NOTEBOOKS.md](NOTEBOOKS.md));
  the dbt staging models keep one row per key and the dbt project tests the key ([DBT.md](DBT.md)).
- **Relationships.** Every link carries its rule (R0 to R5) and, after `validate_plan`, its counts: orphans and
  whether the target key is unique. The dbt marts and the gold views join only over links counted many-to-one; the
  T-SQL views join a fact table to its dimensions through the plan's links.
- **Traps such as header amounts.** An amount of a whole order (a header) repeats on every order line in a join, so a
  sum over the lines counts it several times. `validate_plan` reports it under `amount_levels`. Each draft handles it
  in its own language: the dbt project writes a singular test `<mart>__<amount>_summed_once.sql` and leaves the header
  amount out of the line mart ([DBT.md](DBT.md)); the gold views leave it out of a view with one row per line
  (`fabric_backend/gold.py`); the silver notebook can move a flat table's header amount to a table of its own when you
  accept that fix (`fabric_backend/silver.py`). For Dataflow Gen2 the trap is written down in the hand-over, and the
  person who builds the dataflow applies it.

So the choice of path does not change what was checked; it changes the language the checks are written in.

## dbt on a Fabric Warehouse

**Fits when** the team writes SQL, reviews changes in Git and runs tests in CI, and expects many marts that several
people maintain.

**What Krusgraph drafts.** `dbt_schema` with `project=true` and `check_rows=true` writes a dbt project as files for the
dbt-fabric adapter 1.12 on dbt-core 1.12: a sources file with `unique`, `not_null` and `relationships` tests, typed and
de-duplicated staging models, marts only over relationships counted many-to-one, and singular tests from Krusgraph's
checks (`fabric_backend/dbt.py`, `fabric_backend/dbt_checks.py`; the flow drawn by `fabric_backend/dbt_flow.py`).
Krusgraph writes the files and runs nothing. [DBT.md](DBT.md) says how to run them.

**Limits, honestly.**

- We have not run dbt on these files against a Fabric Warehouse. The SQL is checked to parse as T-SQL and the tests
  are run in SQLite on synthetic data in unit tests ([DBT.md](DBT.md)).
- The models are built in a Warehouse. Microsoft's tutorial for the adapter applies to the Warehouse, and its
  `profiles.yml` example uses `authentication: CLI` ([1]). The T-SQL surface page says that creating tables and
  inserting rows is supported only in a Warehouse, not in a lakehouse's SQL analytics endpoint ([2]); a lakehouse can
  be read as a source.
- Nested CTEs: dbt Labs' page on Fabric configurations says "Nested CTEs (Common Table Expressions) are not supported
  in model materialization" and "Ephemeral materialization is not supported due to T-SQL not supporting nested CTEs"
  ([3]). Microsoft's T-SQL surface page lists nested CTEs as a preview feature of the Warehouse ([2]). The drafted
  models and tests therefore use no CTE at all.
- dbt-utils: the same dbt Labs page says "Not supported at this time. However, dbt-fabric offers some dbt-utils
  macros" ([3]). The dbt-fabric README, read the same day, lists `dbt-labs/dbt_utils` release 1.4.1 in its table of
  reviewed packages with "Existing Fabric overrides" ([4]). The two sources do not say the same thing, so the draft
  needs no package: keys and links over several columns are singular tests in plain T-SQL.
- The 1.12.x adapter series requires dbt-core 1.12 or newer ([4]).

## PySpark notebooks on a lakehouse

**Fits when** the data is in a lakehouse as Delta tables, the volume is large, rows arrive as changes to be merged
(MERGE, change data), some data is semi-structured, or the same tables feed ML features. Microsoft's decision guide
describes Spark as code written in notebooks, for data engineers and integrators, for structured, semi-structured
and unstructured data written to Delta tables ([5]).

**What Krusgraph drafts.** `silver_notebook_draft` writes a PySpark notebook that builds silver Delta tables in a schema
of their own: one row per checked key, every reference checked, broken rows to `krusgraph_quarantine`, each step
commented with its rule. `gold_views_draft` writes the gold layer as materialized lake views over the silver tables.
`create_silver_notebook` and `create_gold_views` create the notebook items after a dry run; `create_pipeline` runs them
in order. See [NOTEBOOKS.md](NOTEBOOKS.md).

**Limits.** The silver notebook overwrites its own tables on every run; it does not write a MERGE for you. A team that
loads changes incrementally adds that step in its own notebook. The gold views need a lakehouse with schemas.

## Views for a thin gold layer

**Fits when** the tables are already clean enough and the team needs a few wide, readable views for reports, without a
new layer of tables.

**What Krusgraph drafts.** `create_views` returns, as a dry run, T-SQL views over the plan for the source's SQL
analytics endpoint or a warehouse: one wide view per fact table with its dimensions, one per header table, in a schema
of their own; it creates them only with `dry_run=false`. Microsoft's T-SQL surface page says views can be created on
top of a lakehouse's tables in its SQL analytics endpoint ([2]). On a lakehouse with silver tables,
`gold_views_draft` and `create_gold_views` give materialized lake views (Spark SQL) instead.

**Limits.** Views do not clean anything: duplicates and orphans in the source stay visible through them. When the check
found any, a silver layer (or dbt staging) comes first.

## Dataflow Gen2 for low-code teams

**Fits when** the people who build know Power Query and prefer a visual editor. Microsoft's decision guide names
Dataflow Gen2 for data engineers, data integrators and business analysts, no code or low code, with Power Query as the
interface ([5]).

**What Krusgraph gives.** No dataflow: Krusgraph does not draft Dataflow Gen2 items. It gives the person who builds one
the checked plan as a hand-over: `data_dictionary` (tables, keys, relationships and the rule behind each), `join_path`
(how two tables connect, with the SQL of the join) and `review_plan` (the plan, the decisions and the checks as a file
for your repository). The header-amount trap and any orphans are written there, to be applied in the dataflow.

**Limits.** Nothing checks that the dataflow follows the plan. Run `validate_plan` again on the tables the dataflow
writes, as on any other source.

## A mixed path: notebooks for silver, dbt for gold

**Fits when** data engineers own the lakehouse and analysts own the marts. The silver notebook writes clean Delta
tables; a dbt project then reads them as sources (through the lakehouse's SQL analytics endpoint) and builds the marts
in a Warehouse. Both drafts come from the same plan, so their keys and links agree. We have not run this combination.

## Questions to ask the team

1. Where does the data land today: a lakehouse, a warehouse, or both?
2. Who builds and who maintains it: people who write SQL, Python, or Power Query?
3. Is every change reviewed in Git and tested in CI before it reaches production?
4. Do rows arrive whole or as changes to be merged? Is any of it semi-structured (JSON, nested records)?
5. How many marts or reports will read the result, and how many people change them?
6. Does the same data also feed ML features?
7. Did the check find duplicates, orphans or header amounts? Then the path needs a cleaning layer, not only views.

The answers point to a row of the table at the top. Two answers that point to different rows are the case for the mixed
path.

## In /app

The guided chat at /app can ask "How do you build today?" after the check, with four answers (SQL and Git, Spark
notebooks, views, low-code). Each answer names the draft above and links to this page; the step calls no tool and
creates nothing. It is switched off unless the operator sets `KRUSGRAPH_BUILD_PATH=1` (`fabric_backend/build_path.py`,
tests in `tests/test_dbtc1_build_path.py` and `tests/test_dbtc1_browser.py`).

## Sources

Read on 15 December 2026.

1. Microsoft Learn, *Set up dbt for Fabric Data Warehouse* (updated 2 September 2026):
   <https://learn.microsoft.com/en-us/fabric/data-warehouse/tutorial-setup-dbt>
2. Microsoft Learn, *T-SQL surface area in Fabric Data Warehouse* (updated 14 October 2026):
   <https://learn.microsoft.com/en-us/fabric/data-warehouse/tsql-surface-area>
3. dbt Labs documentation, *Microsoft Fabric configurations*, from its source in the docs repository on GitHub
   (docs.getdbt.com itself could not be reached from where this was written):
   <https://github.com/dbt-labs/docs.getdbt.com/blob/current/website/docs/reference/resource-configs/fabric-configs.md>
4. microsoft/dbt-fabric, README on the `main` branch: <https://github.com/microsoft/dbt-fabric>
5. Microsoft Learn, *Fabric decision guide: copy activity, dataflow, Eventstream, or Spark* (updated 2 September 2026):
   <https://learn.microsoft.com/en-us/fabric/fundamentals/decision-guide-pipeline-dataflow-spark>
