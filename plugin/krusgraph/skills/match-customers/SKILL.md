---
name: match-customers
description: Counts how many customers in one system are found in another - in both, in only one, duplicated or with different details - on a shared number such as an organisation number, without merging anything. Use when someone has the same customers in a CRM and an ERP, both read from Microsoft Fabric, and wants to know how well they match - "match customers across two systems", "how many CRM customers are in the ERP", "matcha kunder mellan CRM och affärssystem", "finns samma kunder i båda systemen", "Kunden in zwei Systemen abgleichen". Not for joining tables within one system (connect-tables) and not for cleaning a contact list or spreadsheet.
---

# Match customers across two systems

Counts matches on an exact number. It never merges records and never matches on similar names.

## Ground rules

Read `${CLAUDE_PLUGIN_ROOT}/reference/ground-rules.md` once per conversation if you can open it: errors, a paused
capacity, a failed sign-in, and how to report counts. The four that always hold:

- Read only, with the user's own sign-in. Create nothing without a dry run and then a yes that names the item.
- Show names and counts. Show row values only when the user asks for them.
- Say what was counted and what was not. A check that was not counted has no result: never call it fine.
- End with one clear answer in plain words and one next step, in the user's language.

## Steps

1. Ask for the workspace, and per system: the source, schema, customer table, and the column that holds a number both systems
   share (organisation number, VAT number, or the other system's customer number).
2. `match_records(workspace, sides=[one entry per system])`. Each entry has `source`, `schema`, `table`, `key` and, if wanted,
   `compare`, for example `{"name": "account_name"}`.
3. Read `counts.summary` and each `pairs[].sentence`. Leave the example keys in the answer out: they are values from rows.

## If a tool is not in your list

- Without `match_records` (it is switched off unless the operator turned it on): customers cannot be counted across systems
  in this session. Say that first.
- What still works when both schemas are in one source:
  `validate_plan(workspace, source, schema="crm+erp")` checks the customer key inside each system, and `document_links.candidates`
  shows a column that holds the other system's document number, with its count.
- Then give the user the two columns to compare, and say that the match itself was not counted.

## Stop and ask

Nothing is created here. Which system is right when they differ is a decision for the people who own the customers: ask,
do not choose.

## The answer

- "8 customers are in all three systems, 3 are in one only, 2 numbers are used twice."
- Rows without a number, as a count: they cannot be matched.
- Duplicates first in the next step: a number used twice cannot be matched safely.

## Try it without Fabric

`match_records(sample=true)` counts three invented customer lists. When the tool is off, `sample/answer.md` in this skill's
folder shows what it answers on those lists. Say that it is a stored answer.
