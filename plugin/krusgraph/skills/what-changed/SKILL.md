---
name: what-changed
description: Shows what is different in a Fabric source since the last check - new, renamed or removed tables and columns, links that no longer hold, and decisions that need a new look. Use when someone suspects the source has changed under a report, or wants to compare with an earlier review file - "what changed since last time", "did someone change the tables", "the report broke after the weekend load", "vad har ändrats sedan sist", "har någon ändrat tabellerna", "was hat sich seit dem letzten Mal geändert". Not for changes in the numbers themselves, such as why sales fell, and not for Git history.
---

# What changed since last time?

Compares the source now with the review file from last time. Without such a file, today becomes the first one.

## Ground rules

Read `${CLAUDE_PLUGIN_ROOT}/reference/ground-rules.md` once per conversation if you can open it: errors, a paused
capacity, a failed sign-in, and how to report counts. The four that always hold:

- Read only, with the user's own sign-in. Create nothing without a dry run and then a yes that names the item.
- Show names and counts. Show row values only when the user asks for them.
- Say what was counted and what was not. A check that was not counted has no result: never call it fine.
- End with one clear answer in plain words and one next step, in the user's language.

## Steps

1. Ask for workspace, source and schema, and for the review file from last time (`krusgraph-review.<source>.<schema>.json`).
2. With the file: `review_plan(workspace, source, schema, previous=the file, validate=true)`.
   `review.since_previous.changes` has tables, columns, keys and links added, removed or changed.
   `review.since_previous.decisions_no_longer_in_plan` has decisions that no longer fit. `validate=true` counts again.
3. Without a file: `review_plan(workspace, source, schema, validate=true)`, and ask the user to save `review` as
   `file_name`. Say plainly that there is nothing to compare with yet.
4. If an API for GraphQL was built from the source: `plan_drift(workspace, source, api, schema)` compares today's plan with it.

## If a tool is not in your list

- Without `plan_drift`: `review_plan` still compares the tables. Say that the API was not compared.

## Stop and ask

Nothing is created here. Do not update an API or a model to match the change: say what would have to change and ask.

## The answer

- "Two columns are new, one table is gone", then for each: which report, link or decision it touches.
- A renamed column shows as one removed and one added. Say that it may be a rename; do not claim it.
- If nothing changed: "The tables have the same shape as last time." That says nothing about the values in them.

## Try it without Fabric

`sample/last-time.json` in this skill's folder is a review file from an earlier version of the invented shop. Compare its
tables and links with `start(sample=true, step="check")`: a table and two links have been added since.
