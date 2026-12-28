---
name: explain-model
description: Explains the tables behind a Fabric source or Power BI model to someone new - what each table is, which are central, how they hang together and what to watch out for. Use when someone has to understand or introduce others to an unfamiliar data model - "explain this model to a new colleague", "what is in this lakehouse", "walk me through these tables", "förklara modellen för en ny kollega", "vad finns i det här lakehouset", "erkläre das Datenmodell einem neuen Kollegen". Not for a document to file (handover-documentation) and not for how one pair of tables joins (connect-tables).
---

# Explain this model to a new colleague

A short tour in plain words, for someone who has never seen the tables.

## Ground rules

Read `${CLAUDE_PLUGIN_ROOT}/reference/ground-rules.md` once per conversation if you can open it: errors, a paused
capacity, a failed sign-in, and how to report counts. The four that always hold:

- Read only, with the user's own sign-in. Create nothing without a dry run and then a yes that names the item.
- Show names and counts. Show row values only when the user asks for them.
- Say what was counted and what was not. A check that was not counted has no result: never call it fine.
- End with one clear answer in plain words and one next step, in the user's language.

## Steps

1. Ask for workspace, source and schema, and what the colleague will work with.
2. `analyze_schema(workspace, source, schema)`: `roles` (what happens, and what it is about), `centrality` (where to start) and
   `areas`.
3. `validate_plan(workspace, source, schema)`: which keys and links hold, and which amounts repeat in a join.
4. More than about 15 tables: explain one area, and offer the others.

## If a tool is not in your list

- Without `analyze_schema`: `plan_backend(workspace, source, schema)` has the tables, links and a `mermaid` diagram. The table
  most links point at is a good start. Say that you read the roles from the links.

## Stop and ask

Nothing is created here. If the meaning of a column is unclear, ask someone who knows it. Show rows only if the user
asks for them.

## The answer

- One sentence on what the data is about, from the table and column names. Say that the meaning comes from names.
- The three to seven tables to know first, one sentence each: "one row is one order line".
- How they connect, as one sentence or a small diagram.
- Two things to watch out for: a doubled amount, a table without a key, a column nobody has explained.
- No rule codes such as R1 or K5 unless the reader asks.

## Try it without Fabric

`start(sample=true, step="check")`: seven invented shop tables, six links, and `audit_log` without a key.
Offline: `krusgraph plan --sample shop --human`.
