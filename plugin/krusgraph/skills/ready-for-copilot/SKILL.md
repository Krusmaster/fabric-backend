---
name: ready-for-copilot
description: Prepares a Power BI semantic model for questions in Copilot or an agent - checks the keys and links against the rows, lists what the model lacks, drafts topics and AI instructions from the plan, and collects the questions its owner has to answer. Use when someone wants a model ready before people ask it questions - "make my model ready for Copilot", "draft topics for my semantic model", "write AI instructions for this model", "gör min modell redo för Copilot", "skriv ämnen till min semantiska modell", "mach mein Modell bereit für Copilot". Not for comparing a model with its source (review-power-bi-model), not for one wrong number (wrong-total) and not for setting up Copilot or licences.
---

# Make my model ready for Copilot

Checks first, drafts second, and the person decides. Krusgraph saves nothing in the model: Microsoft's own skill does that.

## Ground rules

Read `${CLAUDE_PLUGIN_ROOT}/reference/ground-rules.md` once per conversation if you can open it: errors, a paused
capacity, a failed sign-in, and how to report counts. The four that always hold:

- Read only, with the user's own sign-in. Create nothing before a dry run and a yes that names the item.
- Show names and counts. Show row values only when the user asks for them.
- Say what was counted and what was not. A check that was not counted has no result: never call it fine.
- End with one clear answer in plain words and one next step, in the user's language.

## Steps

1. Ask for workspace, source and schema, and for the model's name if there is one already.
2. `validate_plan(workspace, source, schema)`: keys and links counted against the rows, and totals a join would repeat. A
   key or link that fails comes before any topic: say what it is and who can fix it.
3. `app_readiness(workspace, semantic_model=…)`: what the model lacks, such as descriptions or a date table. Skip it when
   there is no model yet, and say so.
4. `semantic_model_draft(workspace, source, schema=…, validate=true, topics=true)`: `topics`, `ai_instructions` and `to_decide`.
   Show each topic's title, summary and body, and say which lines were counted (`sources[].state`).
5. Ask the questions in `to_decide`, a few at a time. An answer becomes a line in the topic, with the person as its source.
   A question without an answer stays a question and never goes into a topic.
6. Hand over: `prompt_to_paste` with the approved drafts goes to Microsoft's context-authoring skill (Skills for Fabric),
   and the AI instructions into Prep data for AI. The person saves both.

## If a tool is not in your list

- Without `app_readiness`: say that the readiness list was not read. It is no reason to stop.
- Without `semantic_model_draft`, or when its answer has no `topics` (the drafts are off unless the operator turned them on):
  say that no topics were drafted. Give the counts from step 2, the totals that repeat and the open questions from
  `review_plan(workspace, source, schema)`. Do not write topics of your own and call them checked.

## Stop and ask

Before the hand-over, read `before_you_save` to the person. The important one: topics are used only for people with the
Contributor role or higher, and row-level security does not apply to them. Never advise giving report readers that role.

## The answer

- "3 of 5 drafts can go in now. 2 wait for an answer from the model's owner", and then the drafts and the questions.
- What was counted and what was not. A line that says it rests on an uncounted link keeps those words.
- Never say that Copilot will answer right. Suggest three questions with known answers to ask after saving.

## Try it without Fabric

`start(sample=true, step="check")` shows the counts for the invented shop. `sample/topics.md` in this skill's folder holds the
drafts for the same shop: five topics, the AI instructions and nine questions. Say that it is a stored answer.
