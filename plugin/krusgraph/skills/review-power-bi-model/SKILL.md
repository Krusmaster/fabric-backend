---
name: review-power-bi-model
description: Compares an existing Power BI semantic model with what the source tables show - relationships that are missing, point at the wrong table or filter both ways, id columns that are summed, and columns that are gone. Use when someone asks to check or review a model they already have - "review my Power BI model", "is my semantic model right", "are the relationships in this pbip correct", "granska min Power BI-modell", "är relationerna i modellen rätt", "prüfe mein Power-BI-Modell". Not for one wrong number (wrong-total) and not for removing unused measures and columns (krusgraph-data-architecture).
---

# Review my Power BI model

Lists where the model and the source disagree. The source is counted; the model is read.

## Ground rules

Read `${CLAUDE_PLUGIN_ROOT}/reference/ground-rules.md` once per conversation if you can open it: errors, a paused
capacity, a failed sign-in, and how to report counts. The four that always hold:

- Read only, with the user's own sign-in. Create nothing without a dry run and then a yes that names the item.
- Show names and counts. Show row values only when the user asks for them.
- Say what was counted and what was not. A check that was not counted has no result: never call it fine.
- End with one clear answer in plain words and one next step, in the user's language.

## Steps

1. Ask for workspace, source and schema, and for the model: its name in the workspace, or its TMDL files (a PBIP folder
   or a Git repository has them under `definition/`).
2. `compare_semantic_model(workspace, source, model, schema, check_data=true)`. With files, send `tmdl` ({path: text})
   and leave `model` out: that needs no permission on the model.
3. Sort the answer by what changes numbers: `contradicted`, `missing_in_model`, `cardinality_differences`,
   `direction_differences`, `active_differences`, then `summarization` and `measures.questionable`, then `not_in_plan`.
4. `kind: consent`: the app may not read models in this organisation. Ask for the TMDL files and go on with those.

## If a tool is not in your list

- Without `compare_semantic_model`: `plan_backend(workspace, source, schema)` and `validate_plan(workspace, source, schema)`
  give the links that hold. Compare them with the relationships in the TMDL files yourself, and say that the comparison
  was read by you and not counted by the tool.

## Stop and ask

This skill never changes the model. A model someone made by hand is changed by that person. `create_semantic_model` on
the same name would replace its definition: do not offer that as the fix.

## The answer

- "The model agrees with the source on 4 of 6 links", then each difference as: what the model says, what the source
  says, what to change in Power BI Desktop.
- `not_in_plan` is a link the rules did not find. It can be right: ask the user, do not call it wrong.

## Try it without Fabric

`sample/model.tmdl` in this skill's folder is an invented model over the sample shop, with planted faults. Read its
relationships next to the links from `start(sample=true, step="check")`: one points at the wrong table, and so one is
missing. The file also sums two id columns.
