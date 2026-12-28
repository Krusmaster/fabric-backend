---
name: handover-documentation
description: Writes the documentation for handing over a Fabric source or the data behind a Power BI report - tables, columns, keys, links, what was counted and what is still open - as files the team can keep. Use when someone leaves a project, hands over a report or is asked for a data dictionary - "hand over the documentation", "write a data dictionary for these tables", "document this lakehouse before I leave", "ta fram överlämningsdokumentation", "dokumentera tabellerna", "erstelle die Übergabedokumentation". Not for a spoken introduction (explain-model) and not for documenting code.
---

# Hand over the documentation

Writes files from the source as it is today, with the counts and the open questions in them.

## Ground rules

Read `${CLAUDE_PLUGIN_ROOT}/reference/ground-rules.md` once per conversation if you can open it: errors, a paused
capacity, a failed sign-in, and how to report counts. The four that always hold:

- Read only, with the user's own sign-in. Create nothing without a dry run and then a yes that names the item.
- Show names and counts. Show row values only when the user asks for them.
- Say what was counted and what was not. A check that was not counted has no result: never call it fine.
- End with one clear answer in plain words and one next step, in the user's language.

## Steps

1. Ask for workspace, source and schema, who takes over, and where the files should go.
2. `data_dictionary(workspace, source, schema, validate=true)`: Markdown with tables, columns, keys and links. Save it under
   `path`, or show it.
3. `review_plan(workspace, source, schema, validate=true)`: save `review` as `file_name` and `report` as `report_file_name`. The
   next person uses the file to see what changed.
4. If the team uses dbt: `dbt_schema(workspace, source, schema, source_name)` writes the sources file with tests.

## If a tool is not in your list

- Without `data_dictionary`: `review_plan`'s `report` covers keys, links, counts and open questions; the columns and their types
  are in `review.snapshot.tables`. Write the table list from that.
- Without `dbt_schema`: leave the dbt file out and say so.

## Stop and ask

Before you write over a file that exists, show what would be lost and ask. Nothing is written to Fabric. The dictionary's
Description column is empty on purpose: the people who know the data fill it in. Never fill it in from a guess.

## The answer

- The files, by name, and one sentence on what each is for.
- What the reader still has to be told by a person: empty descriptions, open questions, tables without a key.
- The date the counts were made. They hold for that moment.

## Try it without Fabric

Offline: `krusgraph plan --sample shop --human` gives keys, links and counts for the invented shop. In a chat,
`start(sample=true, step="check")` has the same in `found`. Write a one-page example from it and mark it as sample data.
