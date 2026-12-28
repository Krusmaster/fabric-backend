---
name: prepare-report-tables
description: Gets raw tables in Fabric ready for a Power BI report - cleaned tables, views for the report, a semantic model and a first report page, each shown as a dry run before anything is created. Use when someone wants to go from tables to a report - "get these tables ready for a report", "build a semantic model from my lakehouse", "make a star schema for Power BI", "gör tabellerna redo för en rapport", "bygg en semantisk modell av mina tabeller", "bereite die Tabellen für einen Bericht vor". Not for a model that exists already (review-power-bi-model) and not for an API or an app (fabric-graph-backend).
---

# Get the tables ready for a report

Checks the tables, shows what would be built, and builds only what the user says yes to.

## Ground rules

Read `${CLAUDE_PLUGIN_ROOT}/reference/ground-rules.md` once per conversation if you can open it: errors, a paused
capacity, a failed sign-in, and how to report counts. The four that always hold:

- Read only, with the user's own sign-in. Create nothing without a dry run and then a yes that names the item.
- Show names and counts. Show row values only when the user asks for them.
- Say what was counted and what was not. A check that was not counted has no result: never call it fine.
- End with one clear answer in plain words and one next step, in the user's language.

## Steps

1. Ask for workspace, source and schema, and what the report should show.
2. `validate_plan(workspace, source, schema, fixes=true)`. If a key or a link fails, stop: show it and ask how to go on. A
   report on a failed key counts wrong.
3. Dry runs, one at a time, with the names the user wants:
   - `create_pipeline(workspace, source, name, schema)`: cleaned tables, views for the report, and a check after each run.
   - `create_semantic_model(workspace, source, name, schema, preview=true)`: the tables, links and measures in Power BI.
   - `create_report(workspace, model, name)`: one first page. It needs the model to exist, so its dry run comes after
     the model is created.
4. After a yes, the same call with `dry_run=false`. `kind: timeout` with `started`: do not send it again, call it with `check`.
5. `verify_build(workspace, source, items)` reads back what was built and compares it with the dry run.

## If a tool is not in your list

- Without the creating tools (the read-only address does not have them): stop after step 2, and give the list of what
  would be needed: `plan_backend(workspace, source, schema)` has the tables and links to build from.
- `kind: consent`: an administrator has to allow that kind of item. The dry run still shows what it would be.

## Stop and ask

Before every `dry_run=false`: "I will create the semantic model `shop_model` in the workspace `Sales`. Yes?" One yes covers
the names in that sentence and nothing more. A name that exists already is updated in place: say what in it would be
replaced. Running the pipeline is a separate yes.

## The answer

- What was checked, and what would be created or was created, by name.
- After a create: what `verify_build` found, and what it did not check.
- One next step, for example "open the report and compare the total with a number you know".

## Try it without Fabric

`start(sample=true, step="dry_run")`: `found.would_build` lists what would be built for the invented shop. The sample never
creates anything.
