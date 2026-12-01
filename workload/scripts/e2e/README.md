# The Model editor, end to end (W13)

The real Krusgraph Model editor (`ModelItemEditor`) runs in Chromium with a stand-in Fabric host (`harness.tsx`). It
calls the real `/workload/v1` routes, which `engine.py` serves on `tests/golden_support.py`'s Fabric and SQL doubles
(the golden workspace, lakehouse `demo_lh`, and `seed.py`'s synthetic shop rows). No tenant, no secret, no network.
`run.js` walks every flow and writes a screenshot per step and `results.json` (pass or fail, with evidence).

From the repository root (needs the test extras in the Python you pass, and `npm ci` in `workload/Workload`):

```sh
node workload/scripts/e2e/run.js <out dir> --python <python>            # this branch
node workload/scripts/e2e/run.js <out dir> --python <python> --before   # the same steps on an older editor (no W13 checks)
```

| Scenario (`POST /e2e/scenario`) | What the doubles do |
| --- | --- |
| `shop` | the golden workspace (default); the schema `dbo` exists and has no tables |
| `forbidden` | Fabric answers 403 to every workspace read |
| `big` | `shop` has 240 more tables (247 tables, 493 suggestions) |

W14 adds two flows at phone width (390 px), on a context of their own: **18** a decision in the review is saved
without Save (one more `updateItemDefinition`, the line says `✓ Saved hh:mm UTC` in a `role="status"` region, no
horizontal scroll), and **19** a decision made in a tab that is closed while its save is still on its way
(`?slowsave=60000`) comes back on the next opening, with the note "Recovered changes from …", and is saved then. The
autosave itself is `Workload/app/items/ModelItem/autosave.ts` (unit tests in `autosave.test.ts` and, in the real editor,
`autosave.editor.test.tsx`, which also covers another session's save in the meantime and a save Fabric refuses).

WB3 adds flow **23** at phone width (F6, the founder's yes of 18 November 2026): **Accept all**, the line goes from
`• Saving…` to `✓ Saved hh:mm UTC` with one more `updateItemDefinition`; the tab is closed without Save and with no
draft left in this browser; the next opening shows every decision from Fabric's copy (`Accept all (0)`, no "Recovered
changes" note). No `/workload/v1/` route is called for the decisions and the doubles receive no item.

WB10 adds flow **20**: the editor inside `frame.html`, an iframe with Fabric's default sandbox (`allow-same-origin
allow-scripts`: no `allow-downloads`, no `allow-popups`; Microsoft Learn, "How to relax the iFrame", ms.date 12/15/2025).
A `data:` link with `download` clicked in the frame saves nothing there, as in Fabric (Gustav's live test, 18 Nov 2026).
**Download as draw.io** then goes through the engine's single-use link (`POST /workload/v1/file`), which the stand-in
host's `openBrowserTab` hands to the top frame to open, as Fabric's host does: one `.drawio` file is saved, and a second
GET of the same link answers 410. Flow **21**: the Data Science starter's **Dry run** says what would be created
and that Krusgraph trains no model; **Create** sends one notebook to the doubles (#64).

WB14 adds flow **24** at 390 px, light and dark: with `?onelake=1` (the meta tag the hosting server adds with
`KRUSGRAPH_ONELAKE_SAVE=on`) **Save to lakehouse Files** under the map shows the dry run (the full path
`demo_lh › Files/krusgraph/shop_model/…`, no call sent), **Save** sends create (with `If-None-Match: "*"`), append and
flush, a second Save gets 409 and asks **Replace**, and Replace overwrites. OneLake's endpoint is answered in the browser
(`page.route`); nothing leaves the machine.

SM3 adds flow **26**, at desktop width and at 390 px: a fresh item, from opening it to the dry run of the pipeline, the
semantic model and the data agent, with every click counted and the seconds from the first click to the dry run on the
page (results.json, `lazy`). It fails above 4 clicks. With `--before` it counts the same goal on an older editor.
The main path follows the five steps: the check runs on its own after Find keys, the defaults are ticked on Choose
(Decide), and the button is Dry run.

BL58 adds flow **27** at 390 px, keyboard only, on the `sap` scenario: with only the semantic model chosen, the dry run's
model card lists the row-level security roles (BUKRS, MANDT) as tick boxes, unticked, each named by the role and described
by its column, rule and tables; the dry run's request has no `roles`; Space ticks BUKRS, and **Dry run again** and Create
send `roles: ["BUKRS"]` on the semantic_model output (`27-roles-phone.png`).

A network failure is made in the browser (`page.route(...).abort()`). What the doubles cannot show: a data agent
(the double has no route for it, so its card shows Try again), real Fabric ids (Look for leftovers expects GUIDs),
Fabric's own frame (the iframe's width, theme, the picker's look). `tests/test_w13_workload_e2e.py` checks the scenarios
without a browser.

U1 changes the main path and adds flow **26b**, at desktop width and at 390 px. Next on the review is the dry run of
the suggested set (`stepWords.SUGGESTED_SET`, every output but the App), shown as one summary card per output with
Show details folded; **Change** opens "Choose what to build" in a drawer (step 5 checks the ticks, the fold, the
suggested data products, and that Escape closes it with the focus back on Change); a next step's Dry run (flows 9
and 22, now the App's card, since the suggested set built the ontology) goes straight to its dry run. Flow 26b counts
the backlog's acceptance test (U-01): from a fresh item on the shop sample to **Create 8 items**, the clicks are
Choose a source, Find keys and relationships, Accept all that passed, Next: Dry run, Create 8 items (5); it fails above
7 and checks that Create sent the eight outputs. Flows 25 and 27 untick the defaults inside the drawer.

U2 (backlog U-02 and U-04) splits the review into **Check** (the map, after the check that runs on its own) and
**Decide** (the evidence with Accept and Reject on each row, behind "Show the 13, one by one"). Each step's one primary
is in a foot bar: Next: Decide, then **Accept all 13 that passed**, which also starts the dry run, then Create 8 items.
Flow 26 reaches the dry run in 4 clicks (Choose a source, Find keys and relationships, Next: Decide, Accept all 13 that
passed) and flow 26b Creates 8 items in 5. Flows 18, 19 and 23 decide on Decide (a reopened item lands there); flow 23
allows the dry run's own calls (`/build`, `/operation`) after Accept all. Flow 15 checks that the ribbon keeps its labels
at 390 px, with what does not fit in More.
