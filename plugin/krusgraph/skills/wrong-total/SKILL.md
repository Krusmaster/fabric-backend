---
name: wrong-total
description: Finds out why a number in a Power BI report or a Fabric query is too high, doubled or does not match, by counting how many rows each join adds. Use when someone says a total, sum or count from their own Fabric or Power BI tables looks wrong - "why is this total too high", "revenue doubled after I added a table", "varför är summan för hög", "summan stämmer inte", "warum ist die Summe zu hoch", "der Umsatz ist doppelt". Not for reviewing a whole model (review-power-bi-model) and not for general SQL help.
---

# Why is this total wrong?

The usual cause: an amount that sits once per order is joined to a table with several rows per order, and is then
summed once per row. This skill counts whether that happens in the user's tables.

## Ground rules

Read `${CLAUDE_PLUGIN_ROOT}/reference/ground-rules.md` once per conversation if you can open it: errors, a paused
capacity, a failed sign-in, and how to report counts. The four that always hold:

- Read only, with the user's own sign-in. Create nothing without a dry run and then a yes that names the item.
- Show names and counts. Show row values only when the user asks for them.
- Say what was counted and what was not. A check that was not counted has no result: never call it fine.
- End with one clear answer in plain words and one next step, in the user's language.

## Steps

1. Ask for what is missing: workspace, source, schema, which number, and which tables it uses. If the user has the
   query behind the number, ask for that too. A DAX measure cannot be read here: ask which columns and tables it uses.
2. `validate_plan(workspace, source, schema, tables=[the tables], query=the SQL)`. Leave `query` out when there is none.
   - `attention.amount_levels`: each amount that repeats in a join, with `rows_per_header` (average and most rows) and
     `do_instead`.
   - `query_check.fan_out`: the sums in the user's own query that repeat an amount.
   - failed keys (duplicates) and failed links (rows that point at nothing) also change a total.
3. `answer_query_draft(question, tables, workspace, source, schema)` for a query that sums at the right level. It is
   a draft: nothing runs it.

## If a tool is not in your list

- Without `answer_query_draft`: give `do_instead` from step 2 in plain words. `validate_plan` alone answers the
  question; only the drafted query is left out.

## Stop and ask

Nothing is created here, so there is no yes to ask for. If the user wants a corrected measure or view in Fabric, hand
over to the skill prepare-report-tables.

## The answer

- The cause in one sentence, with the two tables and the count: "`orders.amount` repeats on every order line, 2.2 lines
  per order on average." The average number of lines is not the size of the error: say so when it matters.
- What to do instead, in one sentence.
- If every check passed: "The joins do not repeat this amount." Then name what was not looked at (filters, dates,
  currency, the DAX itself). Do not guess a cause.

## Try it without Fabric

`start(sample=true, step="check")` on the invented shop. `found.doubled` has a price summed over order lines, next to
the same sum taken once per product. Offline: `krusgraph plan --sample sap --human`.
