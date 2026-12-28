---
name: prepare-data-meeting
description: Prepares a meeting about data - what was found, what is uncertain and which decisions people must make about keys, links and meanings in their Fabric tables. Use when someone needs an agenda, questions or a one-page brief for a talk with the business or IT about the data behind a report - "prepare the meeting about our data", "what should I ask the finance team about these tables", "förbered mötet om datan", "vilka frågor ska jag ta med till verksamheten", "bereite das Meeting über unsere Daten vor". Not for general meeting notes and not for full documentation (handover-documentation).
---

# Prepare the meeting about the data

Turns what the checks found into a short agenda: facts first, then the questions only people can answer.

## Ground rules

Read `${CLAUDE_PLUGIN_ROOT}/reference/ground-rules.md` once per conversation if you can open it: errors, a paused
capacity, a failed sign-in, and how to report counts. The four that always hold:

- Read only, with the user's own sign-in. Create nothing without a dry run and then a yes that names the item.
- Show names and counts. Show row values only when the user asks for them.
- Say what was counted and what was not. A check that was not counted has no result: never call it fine.
- End with one clear answer in plain words and one next step, in the user's language.

## Steps

1. Ask for workspace, source and schema, who will be in the meeting, and the review file from last time if there is one.
2. `review_plan(workspace, source, schema, validate=true, previous=the file)`. Leave `previous` out the first time.
   Use `attention` and `review.open_questions`, and `summary` for the counts.
3. `validate_plan(workspace, source, schema)` for the amounts that repeat in a join (`attention.amount_levels`): often the
   reason two reports disagree.
4. Turn each open item into a question a person can answer without knowing table names. Keep the table name in
   brackets.

## If a tool is not in your list

Both tools are always in the list. If neither answers, there is nothing to bring: say why, and offer the sample.

## Stop and ask

Decisions made in the meeting are the user's. When they tell you what was decided, pass it as `decisions` to
`review_plan`, and read the list back before you do. The file is saved by the user; nothing is written to Fabric.

## The answer

One page:

- What we know: two or three counts.
- What to decide: at most five questions, each with why it matters and who should know.
- What we have not checked.
- What each person should bring.

## Try it without Fabric

`start(sample=true, step="decide")`: one real-looking open question on the invented shop, with its evidence. Build the
page from that and from `found` in `start(sample=true, step="check")`.
