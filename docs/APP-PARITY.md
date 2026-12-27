# /app and the reference app: what each screen does

Round APPAR1, 18 December 2026; brought up to date with main by round APPAR2 the same day (rounds APFEAT1, APPOL1
and APPOL2, each row checked against CHANGELOG.md and the code). The founder built a clickable prototype of the guided studio in an app builder (here
"the reference app"). This page lists what the reference app does, screen by screen, and whether `/app` has it, has it
in part, or not, with the plan. `/app`'s principles stay: no AI model, guided choices, rules decide, rows prove, the
person approves. Since round APMKT1 (21 December 2026), with `KRUSGRAPH_APP_OPEN` on (the default since round APOPEN1, 22 December
2026; `off` closes it), every signed-in work account may use `/app` to find the relationships in its data, and
creating in Fabric needs a subscription or a trial, decided per item as the MCP creating tools decide; tenants on the allow-list (`KRUSGRAPH_APP_TENANTS`) keep full access ([OPERATIONS.md](OPERATIONS.md), section 4.2).

The reference app is a front end only: it plays a fixed script over invented data and fakes the sign-in, Create and the
data agent's answers. `/app` does each of these for real, with the person's own Microsoft sign-in, so a row below that
says "has" means `/app` does the same job with real answers, not that it looks the same.

Words: **has**, **partly** (some of it, said what is missing), **missing**, and **out of scope** (with why).

## The frame

| Reference app | /app | Plan |
| --- | --- | --- |
| Top bar: brand, data product name, theme switch, sign in or account menu | has: the site's header and theme switch; "Signed in as" and Sign out on the chat's head | — |
| Status pill that follows the path (Draft, Dry run ready, Built, Stopped) | has (APPAR1; before: missing): Draft, Stopped, Dry run ready, Created, Not created, Read back as the dry run, Differs from the dry run | done |
| Mode pill "Demo, sample data" or "Your Fabric, signed in" | has (APSAMPLE1; before: partly): beside the status, "Your Fabric" or "Sample shop". The sample is the start tool's synthetic shop (`sample=true`), chosen with "Try the sample" at the first step, and only for the signed-in people `/app` already admits; its access locks are unchanged. On the shop no Fabric is read (the server gives it no token) and nothing is created | done |
| Desktop: chat on the left, live view on the right | has: the split view (VL6, `KRUSGRAPH_STUDIO_SPLIT` with `KRUSGRAPH_STUDIO_VIEW`) | — |
| Phone: one control of three, Guided path, Data agent, Map | has: Guided path, Ask the data agent, Map (VL6, with the switches); the chat's head stays in view in a long chat (APFEAT1) | — |
| Live view tabs: Map, Dry run, Data agent | partly: the map is the live view; the dry run is in the chat and under the map's Dry runs stage; the data agent is a tab of the chat column | later: a Dry run tab in the live view would repeat the chat's cards; not planned until a person asks for it |
| "Nothing is written to Fabric until you confirm a Create" under the chat | has: on the chat's head, as "Nothing is written to Fabric until you confirm." since round LC2 (Reject and Undo in the Lifecycle view also write after their own confirm) | — |

## The guided chat

| Reference app | /app | Plan |
| --- | --- | --- |
| Three mascots (Onto, Thinker, Builder), a bubble per answer, the person's choice as their own bubble | has | — |
| A typing indicator while the next answer comes | has: the busy line ("Reading ...", "Preparing the dry run of each item ...") | — |
| A stopped answer in its own colour with "Stopped" | has: the error bubble; the header's status says Stopped (APPAR1) | — |
| Next-step chips under the chat | has: the start tool's own buttons | — |
| Chips with an icon each | has (APFEAT1; before: missing): a 16 px icon, by fixed rules on the label, on the buttons that start a kind of step (Start over and Try again, Back to ..., Create, a dry run or an update in place, Check); a button that names a workspace, a source or a choice has none, so its label alone says what it is | done |
| A message box for any step: a typed choice is matched to the chips, anything else gets "pick one of the choices" | has (APPAR1 PR 2; before: partly): "Or type a choice" matches the typed text to the buttons shown by fixed rules and presses that button; several or none: a line names the buttons and nothing is pressed | done |
| Explanation chips ("Why is this link unsure?", "Explain this link", "Explain the semantic model", "What can you read?"), answered with fixed text | has (APPAR2 PR 2; before: partly): question chips under the answers open the disclosure on the page that answers them and move the focus there: under the check "What was counted?", "The rules behind the links" and "What can you read?" (a fixed line with the place chosen); under Decide "Why is this link unsure?" (the open card's counts and rule); under the dry run "Where will it build, and why?", "What is in the semantic model?" and "What can the data agent read?" (each item's own definition); under the read-back "What was compared?". No chip adds text of its own | done |
| Free-form questions answered in words | partly (APLLM2, behind `KRUSGRAPH_APP_HANDOFF`, off by default): `/app` itself still uses no AI model and answers no free-form question; after the check and after the dry run a card hands the path over to the person's own assistant: a prompt built by fixed rules (names only), Copy, Open Claude and the VS Code install link, and the decisions made in `/app` are the ones the `start` tool reads for the same sign-in (docs/STUDIO-VIEW.md) | experimental: not yet tried live with a person's own assistant |

## The path

| Reference app | /app | Plan |
| --- | --- | --- |
| Pick a workspace, then a schema; a workspace without a lakehouse, or an empty schema, said in words | has (MLAPP1; before: has, with one schema or a combined chip): workspace, source, schema, from the start tool. The schema step ticks two to four schemas for one plan; the source step ticks two or more lakehouses, which become schema shortcuts in one lakehouse with schemas after a dry run (the shortcuts and their names, what is refused and why, the permission) and a confirm, then the schema step goes on over that lakehouse. The sample shop shows the same choice on invented names | done |
| A paused capacity stops the path, with Check again and Start over | has (CAP2) | — |
| The map drawn: keys and links by fixed rules, each with its rule, not counted yet | has: the Check's map and the rules behind the links | — |
| Check the keys: keys and links counted against the rows, one open item | has: the Check's counts and "What was counted" | — |
| One decision with two choices and the evidence | has: Decide's cards, the start tool's own choices, recorded | — |
| The dry run: each item with its type, New or Created, Show definition | has | — |
| Before a dry run: an empty state that says what comes first | has: the map's Dry runs stage, Not started, with its next step | — |
| Create: a confirm dialog that names every item | has | — |
| Change where to build | has: another workspace and lakehouse, then a new dry run | — |
| After Create: read back, "8 as the dry run, 0 differ" | has: verify_build's card, item by item | — |
| Start over at any step | has | — |
| "Try this on your own tables": a sign-in card after the demo's dry run | has (APSAMPLE1; before: out of scope): after the sample's dry run, Create is shown as not available ("This is the sample shop, not your Fabric: it builds nothing.") and "Use my own Fabric" goes to your workspaces. No sign-in card: the person is signed in already | done |

/app only, not in the reference app (FD1, 20 December 2026): "Use it in Foundry" after the read-back, and on the
sample shop's dry run marked as the sample, when the build has a data agent, a semantic model or an ontology. It shows
the steps a person takes in Microsoft Foundry through the Fabric IQ tool (preview), the prerequisites, the Learn pages
and text to copy (an instruction text for the Foundry agent, the items' names and ids). Krusgraph does nothing in
Foundry and has not tested the steps. It changes no row and no count below.

/app only, not in the reference app (SWV1, 22 December 2026): the "Clean up" section below the chat, with
`KRUSGRAPH_SWEEP=1` only (off by default; the page is the same without it). It lists what runs in a workspace with no
use the cost sweep can see and, with `KRUSGRAPH_SWEEP_APPLY=1`, switches a schedule off after a dry run and a typed
confirm, with a receipt and Undo. The Krusgraph item has the same view as its Clean up tab. See
[COST-SWEEP.md](COST-SWEEP.md). It changes no row and no count below.

## The map

| Reference app | /app | Plan |
| --- | --- | --- |
| "What was counted": tiles for keys and links, the rows that fail or were not counted, with the rule | has (VL6) | — |
| Tables and links: each table's key, each link's column, the candidate "To confirm" | has: the Plan stage's evidence, the chat's map disclosure | — |
| Seven stages (Source, Plan, Decisions, Dry runs, Built items, Read-back, Lineage), each with its state in words, evidence and the next step | has (VL4c) | — |
| The mascot that owns each stage | has (APFEAT1; before: missing): under each stage's title "Onto's stage", "Thinker's stage" or "Builder's stage", with the figure's still picture as decoration | done |
| Lineage waits after Create | has: Read lineage (VL4f) | — |

## The data agent

| Reference app | /app | Plan |
| --- | --- | --- |
| A chat with the data agent, its answers as text and tables | has (APPAR2 PR 3; before: partly): the agent pane (VL6, `KRUSGRAPH_AGENT_PANE`) sends the question to the person's own Fabric data agent and shows its answer as text, and a table the data agent writes in it (a pipe table) as a table, by fixed rules; the answer is the data agent's, not `/app`'s | done |
| "Not built yet": a note before the data agent exists | has: "No data agent yet", with the way to the dry run | — |
| Suggested questions as chips | has (APFEAT1; before: missing): with a plan in the session, up to four questions built by fixed rules from the plan's own names; a tap puts the question in the box and the person sends it | done |
| Sample answers before the data agent is built | out of scope: `/app` shows no invented answers and uses no AI model | — |

## Counts

| | has | partly | missing | out of scope |
| --- | --- | --- | --- | --- |
| Before APPAR1 | 24 | 5 | 4 | 3 |
| After APPAR1 PR 1 (the status) | 25 | 5 | 3 | 3 |
| After APPAR1 PR 2 (the message box) | 26 | 4 | 3 | 3 |
| Main on 18 December 2026, after APFEAT1 (the icons, the suggested questions, the stage's mascot) | 29 | 4 | 0 | 3 |
| After APPAR2 PR 2 (the explanation chips) | 30 | 3 | 0 | 3 |
| After APPAR2 PR 3 (the data agent's tables) | 31 | 2 | 0 | 3 |
| After APSAMPLE1 (the sample) | 33 | 1 | 0 | 2 |
| After MLAPP1 (several schemas and lakehouses) | 33 | 1 | 0 | 2 |
| After APLLM2 (the hand-over to your own assistant) | 33 | 2 | 0 | 1 |
| After BLD1 (the build screen, behind a switch) | 33 | 2 | 0 | 1 |
| After APPGAP1 PR 1 (the map on the sample shop, the stage marked Now) | 33 | 2 | 0 | 1 |
| After APPGAP1 PR 2 (the drawn map of tables and links) | 33 | 2 | 0 | 1 |
| After APPGAP1 PR 3 (Decide's answers in view, the tabs stay on a phone) | 33 | 2 | 0 | 1 |

The rows changed by APPAR1: the status pill (missing to has) and the message box (partly to has, PR 2). The rows
changed by APFEAT1: the chips' icons, the stage's mascot and the suggested questions (missing to has); its sticky chat
head on a phone is part of the phone row, which already had the three controls. APPAR2 PR 2: the explanation chips (partly to has); PR 3: the data agent's chat (partly to has: its tables). APPOL1 (continue after a reload, the
accessibility audit) and APPOL2 (wording, the map's counts, rough spots in the chat) change no row. The rows changed by
APSAMPLE1: the mode pill (partly to has) and "Try this on your own tables" (out of scope to has). The live view's tabs
stay partly until a person asks for a Dry run tab. MLAPP1 adds several schemas and several lakehouses to the path's first
row, which was already has, so no count changes. APLLM2 moves "Free-form questions answered in words" from out of scope to partly: `/app`
hands the path over to the person's own assistant and still answers no free-form question itself.
BLD1 adds the build screen ("Build from this audit", behind `KRUSGRAPH_BUILD_ALL`, off by default) to rows that were
already has (the dry run, the confirm dialog, the read-back), so no count changes; see [BUILD-ALL.md](BUILD-ALL.md).
APPGAP1 PR 1 (27 December 2026) fixes the live view on the sample shop, which stayed on "Not started" through the
sample's Check, Decide and dry run while the chat counted; with `KRUSGRAPH_STUDIO_VIEW` on it now says what the chat
says, and the map marks the stage the chat has reached with "Now" and scrolls it into view. The live view's tabs row
stays partly (the live view has no tab of its own for the dry run), so no count changes; see [STUDIO-VIEW.md](STUDIO-VIEW.md).
APPGAP1 PR 2 adds a drawing of the tables and links above the map's counts (the reference app's "Tables and links"
row, already has, now also drawn), so no count changes.
APPGAP1 PR 3: on a Decide card taller than the chat column, the waiting card's answers (Accept, Reject) are brought into
view, where they were cut off at 1440 by 900; and on a phone the view's tabs stay in view in a long chat (the phone row,
already has). No count changes.

## Create: /app and the MCP creating tools

Round APOPEN1 (22 December 2026). Not a screen of the reference app, so not counted above. What `/app` builds after the
dry run, compared with the MCP server's creating tools, and the licence of each: the same decision (`server.create_gate`)
for the MCP tool that builds the item, taken from the workload's own map (`workload_api.KINDS`).

- In `/app`, always: the silver notebook (`create_silver_notebook`), the gold views (`create_gold_views`), the pipeline
  (`create_pipeline`), the semantic model (`create_semantic_model`), the report (`create_report`) and the data agent
  (`create_data_agent`), then `verify_build`'s read-back and the data product's next steps, as in the workload.
- In `/app` with the operator's studio view on (`KRUSGRAPH_STUDIO_VIEW`, one switch for every organisation, no tenant
  list): the API for GraphQL (`create_backend`) and the ontology (`create_ontology`), through the same dry run, confirm
  and Create.
- In `/app` with the build screen on (BLD1, `KRUSGRAPH_BUILD_ALL`, off by default; [BUILD-ALL.md](BUILD-ALL.md)): all
  eight of the above in one dry run with a tick box each, including the API and the ontology without the studio view's
  switch. Open decisions are left out of what is built and listed; a gated item is unticked with the gate's reason.
  The confirm, Create, the billing gate and `verify_build` are the ones above, asked for the ticked items only; a
  receipt of what was built (JSON and Markdown) can be downloaded after the read-back.
- Not in `/app` yet: `create_views` (T-SQL views on the SQL endpoint; the workload's build has no such item, and the
  gold views are the guided path's views), `create_drift_monitor` (the pipeline's first step already compares the
  source with the plan on every run, as the workload's editor says; the monitor is a paid feature of its own) and
  `publish_catalog` (it writes only to the workspaces the operator names in `KRUSGRAPH_CATALOG_WRITE_WORKSPACES`, so
  it cannot be offered to every organisation). The App item (`rayfin_connector`) is the workload's, not `/app`'s. Each
  stays reachable through the MCP server with the same licence.

## The caretaker's guided fixes

Round FIX1 (22 December 2026). Not a screen of the reference app, so not counted above. The caretaker's report in
`/app` ("Since last time") now acts on three issue classes it could only name before: `duplicate_keys`,
`sums_mismatch` (doubled totals) and `orphan_spike`. Each gets a Guided fixes card with its counts (no row or key
value) and its options: count another key (reads only), a de-duplication step in the silver notebook, a change of a
relationship's cardinality or direction in the semantic model, or a quarantine step in the silver notebook. Each
writing option is a dry run with the definition's diff, then a confirm that names the item, then exactly that write
and its own Undo ([PIPELINE-CARE.md](PIPELINE-CARE.md), "Guided fixes"). The Krusgraph item's Lifecycle action takes
the same actions on `/workload/v1/lifecycle`, and the view returns the cards in `report.fixes`; the tab's own panel
for them is not drawn yet.

## My data is not in Fabric yet (DBSTART1, off by default)

Round DBSTART1 (27 December 2026). Not a screen of the reference app, so not counted above. With the operator's switch
`KRUSGRAPH_OUTSIDE_FABRIC` on (off, `/app` is byte for byte as before), a button above the chat opens a path for tables in a
database or in files. The words of each step are the start tool's own (`outside_fabric.py`):

- **Which database, and which way.** The start tool: `step` `outside`. The page: the same choices.
- **The plan from the export.** The start tool points to `migration_plan`. The page: the file is read in the browser, sent on
  "Send and plan", and drawn with each key and link as holds, broken or not counted; the report is two files to download.
- **After landing.** The start tool points to `migration_compare`. The page: the place is chosen with the start tool's own
  steps, "Send and compare" counts the landed tables, and "Go on with these tables" opens the chat at that place.

## The data audit (AUD1, experimental, off by default)

Round AUD1 (22 December 2026). Not a screen of the reference app, so not counted above. With the operator's switch
`KRUSGRAPH_AUDIT` on (one switch for every organisation, off by default; off, `/app` is byte for byte as before), `/app`
opens on "Data audit" and the guided chat is one tap away ("Step by step"). What it does, and where the same job is
done elsewhere:

- **Choose the data.** In the audit: "Where is your data?": the start tool's own choosing steps; a level with one name is chosen by the start tool and shown as one row with Change. Elsewhere: the chat's first steps, the same answers.
- **Count the keys, links and totals.** In the audit: the start tool's Check, the same count as the chat's. Elsewhere: the chat's Check, `validate_plan`, `review_plan`.
- **See the result.** In the audit: the result card: the status in words, three counted numbers, three sentences by fixed rules, "What you can build from this". Elsewhere: the chat's Check card; the studio view's stages.
- **The report.** In the audit: every section in one page, a print stylesheet, `.md` and `.json` files ([DATA-AUDIT.md](DATA-AUDIT.md)). Elsewhere: the review file (`review_plan`, "Download the review file"), `data_dictionary`, the evidence report on /check.
- **Build from it.** In the audit: "Build from this audit" opens today's dry run (no Create on the audit page; Create stays in the chat). Elsewhere: the chat's dry run, confirm and Create.
- **The sample shop.** In the audit: the same audit on the synthetic shop, one press from the first screen. Elsewhere: "Try the sample" in the chat.

Not in AUD1: a workspace-wide audit, the Sweep section, the management level, a standalone HTML file, a public
address, an MCP tool, any write and any change to Create.
