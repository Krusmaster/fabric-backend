---
name: check-before-create
description: Goes through what is about to be created in Fabric and gives a clear go or not yet - what would be made, under which name, what it would replace, and which checks failed or were never run. Use right before someone creates or updates a semantic model, report, pipeline or API with Krusgraph - "check before I create anything", "is it safe to create this now", "what would be created in my workspace", "kontrollera innan jag skapar något", "vad skapas om jag säger ja", "prüfe, bevor ich etwas anlege". Not for building from scratch (prepare-report-tables) and not for code or deployment reviews.
---

# Check before I create anything

One last look: the checks, the dry run, and a plain go or not yet. The check itself creates nothing.

## Ground rules

Read `${CLAUDE_PLUGIN_ROOT}/reference/ground-rules.md` once per conversation if you can open it: errors, a paused
capacity, a failed sign-in, and how to report counts. The four that always hold:

- Read only, with the user's own sign-in. Create nothing without a dry run and then a yes that names the item.
- Show names and counts. Show row values only when the user asks for them.
- Say what was counted and what was not. A check that was not counted has no result: never call it fine.
- End with one clear answer in plain words and one next step, in the user's language.

## Steps

1. Ask what is about to be created: workspace, source, schema, kind of item and name.
2. `validate_plan(workspace, source, schema)`: any key or link that fails, and anything not counted.
3. `review_plan(workspace, source, schema)`: questions nobody has answered yet.
4. The dry run of the item in question, with its default `dry_run=true`. One of:
   - `create_pipeline(workspace, source, name, schema)`
   - `create_semantic_model(workspace, source, name, schema)`
   - `create_report(workspace, model, name)`
   - `create_backend(workspace, source, name, schema)`
5. Read from the dry run whether the name exists already, and what an update would replace or remove.

## If a tool is not in your list

- Without the creating tools (the read-only address does not have them): do steps 2 and 3, and say that the dry run was not
  made, so whether the name is taken is not known.

## Stop and ask

Do not create anything as part of the check. If the user reads it and says yes to the named item, make that one call with
`dry_run=false`, and read it back with `verify_build(workspace, source, items)`. "Looks good" is not a yes: ask again with the
name in the question.

## The answer

Start with **Go** or **Not yet**, then the reasons:

- *Not yet* when a key or link in the item failed, when its checks were not counted, or when an update would remove something
  the user has not mentioned.
- *Go* only when the checks were counted and passed. Name what was not checked even then.
- What would be created or replaced, by name and workspace.

## Try it without Fabric

`start(sample=true, step="dry_run")` shows what would be built for the invented shop: six items, by name. Go through them as
above. The sample never creates anything.
