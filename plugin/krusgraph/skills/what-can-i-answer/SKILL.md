---
name: what-can-i-answer
description: Tells which business questions the tables in a Fabric source can answer, which are a trap and which lack data. Use when someone asks what they can report on with the data they have - "what can I answer with this data", "can we show margin per product", "is there enough data for this report", "vad kan jag svara på med den här datan", "räcker datan till rapporten", "welche Fragen kann ich mit diesen Daten beantworten". Not for computing the answer itself and not for grouping tables into data products (suggest-data-products).
---

# What can I answer with this data?

Sorts the user's questions into: can be answered, can be answered but with a trap, and data is missing.

## Ground rules

Read `${CLAUDE_PLUGIN_ROOT}/reference/ground-rules.md` once per conversation if you can open it: errors, a paused
capacity, a failed sign-in, and how to report counts. The four that always hold:

- Read only, with the user's own sign-in. Create nothing before a dry run and a yes that names the item.
- Show names and counts. Show row values only when the user asks for them.
- Say what was counted and what was not. A check that was not counted has no result: never call it fine.
- End with one clear answer in plain words and one next step, in the user's language.

## Steps

1. Ask for workspace, source and schema, and for the questions, one per line. If the user has none, go to step 3.
2. `requirements_draft(requirements, workspace, source, schema)`. Each question comes back as answerable, trap, missing
   or unclear, with the joins counted. Read `understood` back to the user in plain words before you say "yes": it
   names the column, for example "sum of order_items.quantity by products" for "quantity per product". A line that says
   "number of" counts rows. If it is not what they meant, ask them to name the table and the column, for example "total
   order_items quantity per product".
3. No questions yet: `validate_plan(workspace, source, schema)` has `data_products.processes`, each with `can_answer` and
   `missing`. Offer three to five of those questions.
4. SAP order to cash: `analysis_plan(workspace, source, schema)` ranks ten analyses and says what each one lacks.

## If a tool is not in your list

- Without `analysis_plan`: `requirements_draft` and `validate_plan` cover the same tables; only the ranking is left out.

## Stop and ask

Nothing is created here. If a question is unclear, ask the user; do not choose a meaning for them.

## The answer

- Three short lists: can answer, can answer with care (and the trap in one sentence), cannot answer (and which table or
  column is missing).
- Never fill a gap with a guess such as an assumed cost price.

## Try it without Fabric

`requirements_draft(requirements="Order value per customer\nMargin per product", sample=true)` on the invented SAP data:
the first can be answered, the second lacks a cost.
