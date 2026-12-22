# The build screen in /app: "Build from this audit"

Round BLD1, 22 December 2026. Experimental, behind `KRUSGRAPH_BUILD_ALL` (off by default). Code:
`fabric_backend/build_all.py`, `fabric_backend/static/buildall/`, small hooks in `guided_build.py` and `guided_app.py`.
Tests: `tests/test_bld1_build_all.py` and its Chromium driver `tests/bld1_build_all_browser.js`.

**One screen, one confirmation: every item in one dry run, created only when you confirm the names.** The screen is
`/app`'s dry run in a mode, followed by `/app`'s own confirm dialog, Create and `verify_build`. Rules propose, counts
decide, and nothing is created without a dry run and a confirmation that lists the names. Counted from the dry run's
bubble it is two presses: "Build from this audit", then "Yes, create them" in the dialog.

## What the screen shows, from the top

1. **Where it builds**: the workspace and lakehouse of the dry run it came from ("Builds in: workspace › lakehouse").
2. **Every item, in build order, with a tick box**: the silver notebook, the gold views, the pipeline, the semantic
   model, the report, the API for GraphQL, the ontology and the data agent. The API and the ontology are offered here
   without the studio view's switch (`KRUSGRAPH_STUDIO_VIEW`), only while `KRUSGRAPH_BUILD_ALL` is on. Each item keeps
   its badge (New, Update in place, Already built, Waits for your choice, Not written) and "Show definition".
   - Ticked: every item the dry run would write.
   - Marked **Experimental**: an item whose creating tool `tool_status.py` records as experimental, and a new API for
     GraphQL while creating a new API is experimental. Experimental items are ticked; the mark says it.
   - Unticked, with the reason: an item behind a gate (`after_create.model_gate`, `ontology_gate`: the build would be
     of little use, and the gate says what comes first). It can be ticked only after its own "Create anyway" box.
   - Unticked with its model: the report, when this build would write the semantic model and the model is unticked
     (a report binds to its model).
   - No tick box: an item the dry run would not write (already built, waits for a choice, refused).
3. **Left out until you decide (N)**: every link that waits for a person's decision (the rule in
   `review.needs_decision`: a failed or stale check, a weaker rule, an item left open) and has none, with why it waits,
   and the questions the plan leaves open (an ambiguous column, a table without a key, a link proposed from the rows
   only). They are left out of the plan the build uses and never accepted for the person. "Left out by your decisions"
   lists what the person rejected.
4. **Before you build**: the organisation's trial or subscription, as Create would find it, and the capacity.
   - The trial or subscription is read without starting a trial or recording a use: the allow-list, then
     `billing.py`'s subscription and trial row (read only; `billing.decide` is not called), or the entitlement check.
     Where neither can be read on the server it says "Trial or subscription: not checked."
   - The capacity: `/app` does not ask for `Capacity.Read.All`, so whether the capacity is running is said only when
     Fabric answered the dry run with throttling ("Capacity: busy"); otherwise "Capacity: not checked", with the line
     that creating, runs and refreshes use the organisation's Fabric capacity. No money and no capacity units.
5. **The button**: "Create these N items…", N the ticked items. It opens Create's confirm dialog with its words
   unchanged: "Create these N items in Fabric?", the names in order, "as you, with your own Microsoft sign-in", and
   that nothing is deleted; "Yes, create them".

After Create the items are made one after the other with their progress, then `verify_build` reads them back
("Checked by rules, not by AI"), and **Get the receipt** offers two files to save.

## What stays as it was

- **The dry run's token and the confirm.** The screen's dry run is `guided_build.dry_run` with every item kind and the
  open decisions left out; its token is `token_of` as before. Ticking and unticking (`build_pick`) changes which of
  the dry run's items Create's confirm must name, makes no Fabric call and keeps the token. The confirm makes the dry
  run again the same way and writes nothing if anything changed ("Something changed since this dry run, so nothing
  was written."), as today.
- **The billing gate.** `App._gate` still runs once the confirm's own checks have passed and just before the first
  write, and again before each item's Create. Its kinds are the ticked items (`App._kinds` reads the confirmed list),
  so `write_refusal` asks the MCP creating tool of each ticked item (`app_tools`). A refusal is 402 kind upgrade and
  keeps the token. Neither the screen nor the ticks ask it.
- **Create's engine**: `workload_api.run_build_many` and `run_build_background`, one item per request, in the dry run's
  order; nothing is deleted; an item someone else made is never written.
- **Today's dry run**: with the switch on, the ordinary dry run answers exactly as with it off.

## Open decisions: what today's dry run does, recorded

`workload_api.apply_review` leaves out only what a person rejected (and a link between two schemas whose check has not passed). A link a
rule proposed whose check failed, and that nobody decided, is therefore built by today's dry run as the rule proposed
it. The build screen does not do that: `build_all.hold_open` leaves every such link out before the dry run, and the
screen lists it. `tests/test_bld1_build_all.py` records both: the model of today's dry run on the synthetic SAP demo
holds the combined key of the open link `sap_vbap → sap_vbak`, the screen's does not, and neither does the model
Create writes from the screen.

## The receipt

`POST /app/api/build {action: "receipt"}`, after `verify_build` on a Create from the screen. Two files, made from the
session's memory and given to the person: `<stem>_build_receipt.json` and `<stem>_build_receipt.md`. They hold who
(the signed-in person's display name) and when (UTC), the source, where it was built, the plan's id, the dry run's
token, each item built (kind, name, type, id, workspace), what was not ticked and why, what was left out until a
decision and by the person's decisions, and `verify_build`'s summary, counts and lines. Names, kinds, rules and
counts only: no row value. The receipt is not written to Fabric in this round; writing it to the customer's
lakehouse with its own tick is a later round (BLD3).

## The address

`POST /app/api/build` with the actions below, behind exactly the build endpoint's locks (this site's Origin and JSON
only, a session of an admitted tenant, the build endpoint's rate limit per session, no-store and noindex):

| Action | Body | What it does |
| --- | --- | --- |
| `build_all` | `{workspace, source, schema, target?}`, or `{}` for the session's last dry run's place | The screen's dry run. Writes nothing. Not on the sample shop, not for an update in place of a data product |
| `build_pick` | `{token, ticked: [kind], anyway?: [kind]}` | The ticks. A gated kind needs `anyway`; the report needs its model when the build writes the model |
| `receipt` | `{}` | The receipt, after `verify_build` |

Create itself is `/app`'s own `confirm`, `create`, `state` and `verify`.

## Off

With `KRUSGRAPH_BUILD_ALL` off the three actions are `/app/api/build`'s answer to any unknown action (400, "The request
is not readable."), the files under `/static/buildall/` are the site's 404, and the `/app` page is byte for byte the
page without this round (its files live under `static/buildall/`, outside the site's asset hash). For another place to
open the screen (the data audit's report), `build-all.js` gives `window.KrusgraphBuildAll.open({workspace, source,
schema, target?})`.

## A refused Create

When the billing gate refuses the screen's confirm (402 kind upgrade), the screen says why and links to Microsoft
Marketplace; nothing is written and the token stays good. APBUY1's way back (`app_subscribe.remember`, `?back=build`)
keeps the place of the dry run, and on the way back `/app` makes today's ordinary dry run again, not the build screen;
the person presses "Build from this audit" once more. The screen does not draw APBUY1's subscribe step itself.

## Not checked in this round

- A live run against a Fabric tenant. The tests use the synthetic SAP demo and an in-memory Fabric.
- With open decisions left out, `verify_build` can report the silver notebook and the pipeline's check notebook as
  "differs" on the plan's id in their code. Today's path shows the same after a rejected link, so it is not new here;
  it is reported for a later round.
