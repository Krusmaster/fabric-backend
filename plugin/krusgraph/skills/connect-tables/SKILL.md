---
name: connect-tables
description: Shows which tables in a Fabric source belong together and on which columns, and counts whether the link holds. Use when someone building a report asks how to join or relate their tables - "which tables belong together", "how do I connect orders to customers", "what does this id column point at", "vilka tabeller hör ihop", "hur kopplar jag order till kund", "welche Tabellen gehören zusammen", "wie verbinde ich Aufträge und Kunden". Not for the same customer kept in two systems (match-customers) and not for a tour of a whole model (explain-model).
---

# Which tables belong together?

Gives the columns that connect two or more tables, the rule that found them, and the count that shows if they hold.

## Ground rules

Read `${CLAUDE_PLUGIN_ROOT}/reference/ground-rules.md` once per conversation if you can open it: errors, a paused
capacity, a failed sign-in, and how to report counts. The four that always hold:

- Read only, with the user's own sign-in. Create nothing without a dry run and then a yes that names the item.
- Show names and counts. Show row values only when the user asks for them.
- Say what was counted and what was not. A check that was not counted has no result: never call it fine.
- End with one clear answer in plain words and one next step, in the user's language.

## Steps

1. Ask for workspace, source and schema, and which tables the report needs.
2. `plan_backend(workspace, source, schema)`: `relationships` with the rule behind each, `ambiguous` columns, `keyless` tables.
3. `validate_plan(workspace, source, schema, tables=[the tables])`: does each link hold, and on how many rows.
4. Two tables that are far apart: `join_path(start, end, workspace, source, schema)` gives the chain between them.
5. A column that looks like a reference but has no link: `suggest_relationships(workspace, source, schema)` counts how
   many of its values are found in the other table. `plan_backend` lists some of these under `proposed`. A suggestion is a
   question for the user, not a link.

## If a tool is not in your list

- Without `join_path`: follow the links in `plan_backend`'s `relationships` from one table to the other, and say that
  you read the chain from the plan.
- Without `suggest_relationships`: name the `proposed` links and `ambiguous` columns from `plan_backend`, and the open questions from
  `review_plan(workspace, source, schema, validate=true)`. Say that the share of values found was not counted for them.

## Stop and ask

Ask before you use a suggested link. When the user says yes, pass it as `confirmed` to `plan_backend` and
`validate_plan`. Nothing is written to Fabric by that.

## The answer

- One line per link: `orders.customer_id` to `customers.customer_id`, holds for 60 of 60 rows.
- Links that do not hold, with the number of rows that point at nothing.
- Columns nobody has decided on, as one question each.

## Try it without Fabric

`start(sample=true, step="decide")`: the invented shop asks whether `orders.ship_to_id` points at `addresses`, with the
count behind the question. Offline: `krusgraph relationships --sample shop --human`.
