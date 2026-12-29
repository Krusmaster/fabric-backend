# The studio view (experimental)

Status: **experimental**, off by default and not linked from any page. No customer measurements exist for any part of it.

The studio view shows all the steps of one data product at once, as a numbered list of seven stages: Source, Plan,
Decisions, Dry runs, Built items, Read-back and Lineage. Each stage shows its state in words, a line of counts and the
one next step. It adds no rules and no numbers of its own: every word, count and step comes from one JSON file, the
studio state (`fabric_backend/studio_state.py`), which the server assembles from answers the engines already gave.

## The studio state, version 2 (built, experimental)

Round VL4a, 14 December 2026. `studio_state.build(..., version=2)` keeps every section of version 1 as it is and adds:

| Section | What it holds | From |
| --- | --- | --- |
| `stages` | Seven entries: the state (`status` and its word), a line of counts, and `next` (an action from a closed list, a label, whether it writes) or no next step and why | Fixed rules over the other sections |
| `built` | Per item Create made: the kind, the name, the Fabric type, the portal path | What Create answered |
| `verify` | Per item: read back as the dry run, differs (with what differs), or not checked (with why). Checked by rules, not by AI | `verify_build`'s lines |
| `drift` | Tables, columns, types, keys and links that changed since the plan, and the link checks that no longer hold | The review file's comparison with the previous one |
| `source_plan` | Per object: landed, partial (missing columns named) or missing; per requirement: ready, blocked, not counted or a question | The source plan (IN2, IN3) |
| `graph.nodes[].key.counted`, `rule_words`, `personal` | A key's counted rows, distinct values and empty values; each key's and link's rule in words; the columns that look like personal data, by name and rule, never with a value | The review file, the engine's rule texts, the personal-data rules |
| `dry_runs[].ref` | A reference and a digest of an item's definition, in place of the text | The session's dry run |

Version 1 stays the default and its output has not changed; a version 1 file still reads.

The states a stage can have: Not started, Proposed (not counted), Checked, Failed, Waits for you, Dry run ready, Built,
Read back as the dry run, Differs, Needs a permission, Started. A failed or differing stage always says why; a state
without a reason is refused when the state is built.

What is honest about it:

- `verify_build` does not read a data agent back today, so a built data agent's read-back says "not checked" with that
  reason. The silver and gold notebooks are read back with the pipeline that writes them.
- The dry run's difference is the action per item and the lines `verify_build` found different, not a line-by-line diff.
- Lineage and the source plan are shown when they are given. `/app` reads lineage since VL4f (**Read lineage**, below)
  and gives a source plan once requirements are listed (VL4h, below).

## The read endpoint (built, experimental, off by default)

Round VL4b, 14 December 2026. `POST /app/api/studio` answers the studio state of what the signed-in session already
holds. It exists only while `KRUSGRAPH_STUDIO_VIEW` is `1`, `true`, `yes` or `on` (read on every request) and `/app` itself
is open; otherwise it is the site's ordinary 404 for every method, and the site serves the same bytes as without it.

| Action | What it answers |
| --- | --- |
| `{"action": "state", "product"?, "since"?}` | The studio state, version 2; `{"unchanged": true, "state_id"}` when `since` is the state now. `product` is a data product the caretaker found in this session |
| `{"action": "definition", "ref", "state_id"}` | The definition text a dry-run card of the current state refers to |

The locks are `/app`'s, in the same order: allow-listed tenants and Entra sign-in, this site's Origin and JSON only, a
session, a rate limit per person, `no-store` and `noindex` on every answer.

Where the state comes from, and what it does not do:

- From memory only: the review file of the session's last Check (kept while the switch is on), or of its last dry run,
  with the decisions the guided path recorded; the dry run's cards; the items Create made; the last read-back; for a data
  product the caretaker found, the Krusgraph item's review and outputs as the caretaker read them.
- Asking for the state runs no count, no query and no Fabric call, and writes nothing. It is rebuilt on every request
  and stored nowhere; it ends with the session (at most an hour). Several replicas do not share sessions.
- No table row is in the state. Columns that look like personal data are named with their rule, never with a value.
- Before a Check or a dry run in the session, every stage is "Not started".

## The view, read-only (built, experimental, off by default)

Round VL4c, 14 December 2026. While `KRUSGRAPH_STUDIO_VIEW` is on, the `/app` page gains a **Chat | Map** control. The
chat stays the default view; the map is a second view of the same session, beside it.

- **The list is the page.** The seven stages are one numbered list in the order of the journey. Each stage is a button
  that opens its evidence: the tables read and the personal-data columns by name; the keys and links with their rule
  and what was counted; what waits for a decision; what a Create would do, with the definition on request; what was
  built, with a link to it in Fabric; what was read back; the lineage when it was read. From 900 px wide the same list
  is laid out as a map; **As list** keeps the list on a wide screen (remembered in this browser only).
- **Read-only.** Every button on the map reads: Chat | Map, Read again, As list, a stage's evidence, Show definition. A
  stage's next step is a button that goes to the chat's own button for it (since round APPGAP4, see "The next-step
  buttons" below); the steps themselves stay in the chat. The map has no buttons that write. (Since round APPGAP1 a drawing of the tables and links sits above the counts; see
  "The drawn map" below.)
- **Accessible.** Each stage is announced with its number, name, state in words and counts; the marks are hidden from
  screen readers; Enter or Space opens a stage, Escape closes it and returns focus; one polite live region says what
  changed after Read again, and nothing when nothing changed. Targets are at least 44 px high; nothing scrolls sideways
  at 320 px. Checked with axe-core in Chromium on every node state, with the evidence closed and open, at 1280 and
  390 px, light and dark. A pass with a screen reader by a person has not been done yet.
- **Names are text.** Names from a schema are drawn as text, never as markup. The Content-Security-Policy is unchanged:
  the view's two files are served from this site (`/static/studio/`), and only while the switch is on.
- **When the map cannot be shown** (the script did not load, or the state could not be read), the chat works as
  before, with one sentence saying so.

## The next-step buttons (built, experimental, off by default)

Round APPGAP4 (VL4d), 27 December 2026, only while `KRUSGRAPH_STUDIO_VIEW` is on. A stage's next step, from the studio
state's closed list, is a button on the map that goes to the chat. It never takes the step itself and sends nothing to
the server: it shows the chat (below 1100 px the Chat view; in the split both stay shown), brings the chat's buttons into
view and moves the focus there. The person's own press in the chat takes the step.

| Next step | The map's button | Where the focus goes |
| --- | --- | --- |
| Decide | Open the Decide answers | The waiting card's first answer in the chat; before the card is open, the chat's "Next: Decide" |
| Every other step but Read lineage (Count again, Run the dry run, Create, Read back, Update the build in place, ...) | Go to the chat: the step | The chat's own button for that step, found by its words; where the chat does not offer that step now, its first button, and a polite line says so |
| Read lineage | Read lineage (VL4f, unchanged) | Read in the view, read-only |

- **Writes stay where they were.** A step that writes (Create, Update the build in place, a refresh, a pipeline run) is
  only pointed at: its note says it writes only after the dry run and your confirm in the chat. Create's dry run and
  its confirm dialog are the chat's, unchanged.
- **No message is filled in.** /app has no message box (its chat is buttons, with a box only for a typed name), so no
  button writes a suggested message.
- **Keyboard and screen readers.** Each button is a real button of at least 44 px, reached with Tab after its stage, with
  the view's focus ring; Enter or Space presses it. A polite live region outside the map says where the focus went and
  that nothing is sent until the chat's button is pressed. Checked in Chromium with axe-core at 1280 px light, 1440 px
  dark and 390 px dark (`tests/test_appgap4_map_buttons.py`). Not tried with a screen reader by a person, and not on
  krusgraph.com.

## The sample shop and the stage marked Now (built, experimental, off by default)

Round APPGAP1, 27 December 2026. Both come only while `KRUSGRAPH_STUDIO_VIEW` is on.

- **The sample shop.** The sample's steps ("Try the sample") used to run outside the studio state, so the map stayed on
  "Not started" while the chat said "7 tables, 6 links, 1 needs you". Now each sample step keeps the decisions made on
  the sample and, after its dry run, the names of the items it names (`fabric_backend/studio_sample.py`), and the state
  is made from the shop's review file as the sample's Check counted it on seed.py's rows: 6 of 6 keys, 6 of 6 links hold
  and 1 to decide (the proposed link; round MAPCOUNT1 says it apart, as the chat does, and once accepted as "accepted by
  you" with R5's count, "60 of 60 found"), then 3 items in the dry run. The state carries
  `sample: true`; the Built stage says the sample builds nothing in place of offering Create, the Lineage stage says
  there is no workspace to read, and the head says "counted on its synthetic rows, not your Fabric". The plan's
  question about audit_log's key is left out, as the chat's sample does not ask it. No Fabric is read and nothing is
  written; the first step on your own data drops the shop from the map.
- **Now.** The stage the chat has reached is the furthest stage that has started (a fixed rule; the view counts
  nothing). It carries a "Now" tag after its name, `aria-current="step"` and a ring in the stage's own ink, and is
  scrolled into view in the map's column when it changes (without smooth scrolling under reduced motion). Below
  1100 px pressing Map opens on it.

## The drawn map (built, experimental, off by default)

Round APPGAP1 PR 2, 27 December 2026, only while `KRUSGRAPH_STUDIO_VIEW` is on. Above "What was counted", a drawing
with one box per table and one line per link, from the studio state's own graph: the view draws, it counts nothing and
adds no link. A table that points at others stands to the left of the tables it points at (its column is how many links
deep the chain beyond it goes; a cycle stops the count). A line's look says its check, never by colour alone: solid
green holds, red fails, dashed amber waits for you (thicker while Decide asks about it), dotted grey not counted; a
rejected link is not drawn; a table without a key has a dashed box. Each box and line has its full name, rule and
check as a tooltip. A caption and the image's label say the counts in words ("7 tables, 6 links that hold, 1 that
waits for you."), and a legend names only the looks drawn. Above 24 tables nothing is drawn and the caption says the
Plan stage lists every key and link. Wider than its column, the drawing scrolls sideways on its own (a focusable
region), never the page. At the Plan and Decide stages the drawing is what comes into view. Names are drawn as text.

## The chat column's start and the next step on a phone (built, experimental, off by default)

Round APPGAP2 PR 2, 27 December 2026, only while `KRUSGRAPH_STUDIO_VIEW` is on.

- **The start in the split view.** From 1100 px the conversation ends at the bottom of the chat column, right above the
  buttons it asks about, as a chat does. At the first step Onto's question used to stand at the top with most of the
  column empty between it and the buttons. A long conversation scrolls in its column as before and its top stays
  reachable (`align-content: safe end`; a browser without the `safe` keyword keeps the start).
- **Go to your next step.** Below 1100 px, while the chat is shown and the step's buttons are below the window (a long
  Decide card, for example), a fixed button at the bottom says "Go to your next step" and names them: the waiting
  card's answers ("Accept, Reject or Skip for now"), else the primary button ("Next: Dry run"), else the group's
  legend. Pressing it brings them into view and focuses the first one; it takes no step itself. It is gone when the
  buttons are in view, with Map or the agent pane shown, and in the split view.

## The tabs on a phone (built, experimental, off by default)

Round APPGAP1 PR 3, 27 December 2026, only while `KRUSGRAPH_STUDIO_VIEW` is on. Below 1100 px the view's tabs (Chat | Map,
or the three with the agent pane) stay in view while a long chat scrolls: sticky under the site's header, with the
chat's own sticky head right under them (its offset is the bar's measured height). From 1100 px, with the split view,
the bar is hidden as before. A tab pressed from far down a long chat shows its view from the top, under the header, the
tabs and the chat's head (a jump, not the site's smooth scroll).

## The words for someone who has only /app, and the skeleton while the map is read (built, experimental, off by default)

Round APPGAP2 PR 1, 27 December 2026, only while `KRUSGRAPH_STUDIO_VIEW` is on.

- **Source without a requirements list.** Where the view takes no list (the sample shop, or a session that has not
  chosen a workspace, source and schema), the Source stage says the list is not needed for the next step, to go on in
  the chat, and that a list is checked against the source by your own AI assistant with Krusgraph added as a connector.
  It said only that /app does not offer it yet.
- **No bare "MCP client".** Where the Source and Lineage stages name the place a step is done outside /app, they say
  "your own AI assistant with Krusgraph added as a connector (an MCP client)", not "your MCP client".
- **A skeleton while the map is read.** Until the first state arrives, the map's column shows grey blocks where the
  drawing, the counts and the seven stages will stand (decoration, hidden from screen readers), the section is
  `aria-busy` and its head says "Reading the map…". The blocks pulse only when reduced motion is not asked for. Any
  answer or error takes them away; a later read (after a step, or Read again) keeps the map as drawn.

## Preview answers and lineage in the view (built, experimental, off by default)

Round VL4f, 14 December 2026. Both are read-only and come only while `KRUSGRAPH_STUDIO_VIEW` is on.

- **Preview answers.** `/app`'s dry run asks the semantic model's dry run for its preview answers (round VL3, strict
  mode: counts and sums on the rows as they are now, read with the person's own sign-in; never on a Create). The view
  keeps one number per measure with its row count, the relationship path with each step's rule, and the fan-out
  verdict, and shows them under the Dry runs stage. **Numbers only:** the top groups and their labels are dropped
  before anything is kept, so no value a row holds is in the state. A personal-data column is never summed or grouped
  by (VL3's rules); the columns left out are named with their rule. A preview answer is not a forecast and not what
  the model answers after a refresh.
- **Lineage.** The Lineage stage has one button, **Read lineage**, the view's only button that calls Fabric. It runs
  the lineage tool with the person's own sign-in: it reads the source's table list and which items in the workspace
  (APIs for GraphQL, semantic models, views, data agents) build on them, and writes nothing. The answer is kept in the
  session's memory as names only (no item id) and drawn as a nested list: each item and the tables it builds on, the
  tables nothing uses, and how many items could not be read. An error is shown as a failed stage with its reason.
  Every other next step stays in the chat.

With the switch off, `/app`'s dry run sends the same request as before, the workload API ignores a `preview` key as
before, and `{action: "lineage"}` is the site's 404 like the rest of the route.

## The API for GraphQL and the ontology in `/app`'s build (built, experimental, off by default)

Round VL4e, 14 December 2026. While `KRUSGRAPH_STUDIO_VIEW` is on, `/app`'s build offers two more items after the six it
builds today: an **API for GraphQL** (`<source>_api`, made by `create_backend`) and an **ontology**
(`<source>_ontology`, made by `create_ontology`), through the Fabric workload's build, which already knows both. Nothing
else changes:

- **Dry run first.** Both show in the dry run with their definition (the API's schema summary, the ontology's parts),
  and the dry run writes nothing.
- **The person approves.** Create's confirm dialog lists every item by name, the two new ones included; the confirm is
  every name the dry run would write, or nothing. Each item is then one background operation, as for the six.
- **Steps, not done.** The API's two manual steps in the Fabric portal (Introspection, if an app reads the schema; who
  may run queries) are shown as steps after Create.
- **Permissions.** The ontology needs Item.ReadWrite.All. Without it the dry run says so as kind `consent`, and Create
  writes nothing for it.
- **Read back.** verify_build reads both back. An ontology whose graph is not built yet is said as differing, with
  "Build the ontology's graph" as its fix.

With the switch off, `/app` offers the same six items as before and no request reaches an API for GraphQL or an
ontology.

## The Source stage with a requirements list (built, experimental, off by default)

Round VL4h, 14 December 2026. While `KRUSGRAPH_STUDIO_VIEW` is on and the session has checked a source, the Source
stage's evidence has a box: **Requirements list, one per line**, and **Read the list**. It is the one place the view
takes free text.

- **Read by rules.** The list is read by the source plan (`source_plan.build`, the function `requirements_draft` calls,
  with its fixed word lists and the SAP pack), against the names of the tables the session's plan holds. No AI model,
  no row read, no Fabric call, nothing written; the answer is kept in the session's memory for the next state. At most
  3,000 characters.
- **What it shows.** Each requirement as it was read and the objects it needs; each object landed, partial (with the
  missing columns) or missing; the open questions (SAP ECC or SAP S/4HANA, tables or CDS views); and the Source stage
  as failed, with the missing objects named, until they have landed. The requirements are not counted against the rows
  here: `requirements_draft` in an MCP client does that.
- **SAP order-to-cash only.** The word lists cover SAP order-to-cash. A requirement outside it gets a question, never
  an invented object, and the stage says so.
- **Landing drafts as text.** IN5's drafts for what has not landed (a table list and the checklist for an SAP
  Datasphere replication flow) are shown as text to copy. They are drafts, not run: the view has no button that runs
  them, and a person runs each step with their own sign-in.

With the switch off, `{action: "requirements"}` is the site's 404 like the rest of the route.

## The split view and what was counted (built, experimental, off by default)

Round VL6, 15 December 2026. A second switch, `KRUSGRAPH_STUDIO_SPLIT`, takes effect only while
`KRUSGRAPH_STUDIO_VIEW` is on as well. With both on:

- **Chat left, map right, from 1100 px wide.** The guided chat is the left column and the map the right one, both
  shown; each column fills the window below the site's header and scrolls on its own, and the chat's buttons stay at
  the bottom of its column. Below 1100 px the **Chat | Map** control stays as it was; with the agent pane on as well it
  is one control of three, **Guided path | Ask the data agent | Map**, and the chat column's own two tabs are shown
  only in the split view.
- **The map follows the chat.** After every step the chat takes (a new entry in its conversation), the map reads its
  state again. Reading the state runs no count and no Fabric call, as before.
- **What was counted.** At the top of the map: keys and links that hold out of those counted, how many fail, have no
  rows or were not counted, and each key and link that fails or was not counted, with the rule that produced it (K0-K6,
  R0-R6 or SAP pack) and what was counted. Every key and link is behind a disclosure. With joins the SAP pack lists with a
  condition, the links are said in two parts in the Plan stage's words ("Links in the plan: 23 of 24 hold, 1 fails.
  Joins the SAP pack lists with a condition: 9 of 10 hold, 1 has no rows to check."; `checks.link_parts`, APFIX1). The numbers are the chat's Check
  as the studio state holds it; the view adds no count. A row that changed since the last read is marked (without an
  animation when the system asks for reduced motion), and the polite live region says the new totals. The whole box is
  a disclosure: open while a key or link fails or was not counted, closed when every one holds, with the totals in its
  summary line. If the person opens or closes it, that choice stays until the verdict changes.
- **The chat's log is a list.** While the split or the agent pane is on, the chat's log keeps its polite live region
  but loses `role="log"`, so assistive technology reads its entries as list items (axe-core's `listitem` rule). With
  the switches off the page is unchanged.

With `KRUSGRAPH_STUDIO_SPLIT` off, the page with the view on is byte for byte what it was in round VL5.

## The agent pane (built, experimental, off by default; the live call is to confirm)

Round VL6, 15 December 2026. While `KRUSGRAPH_AGENT_PANE` is on, the chat column of `/app` has two tabs: **Guided path**
(the chat as it is) and **Ask the data agent**. The pane takes a free-text question for a Fabric data agent in the
workspace the guided path chose. It calls the Fabric data agent's API (experimental): the question goes to the data
agent in the person's own workspace with a token from the on-behalf-of exchange of their own sign-in, and the answer
shown is the data agent's own text. Krusgraph hosts no model and sends the question to no other AI service. Neither
the question nor the answer is kept or written to a log line.

- **Only asks and reads.** The pane sends two actions to `POST /app/api/agent`: `agents` (the data agents in the
  chosen workspace) and `ask`. The server's client can send exactly three requests and refuses any other before it
  leaves the process: the workspace list, the workspace's items of type `DataAgent`, and the data agent's MCP endpoint
  with the MCP methods `initialize`, `notifications/initialized`, `tools/list` and `tools/call`. Creating, changing or
  publishing a data agent stays in the guided path: `create_data_agent`, through the dry run, a confirm and Create.
- **Who answered.** Each answer says which data agent answered, in which workspace, and that it ran with the person's
  own sign-in. Only a data agent listed in the chosen workspace is asked.
- **No data agent yet.** The pane says so and offers **Go to the dry run in the guided path**, which moves the focus to
  the chat's dry-run button. It sends no request and does not start the dry run: the person presses that button. The
  dry run shows the data agent Krusgraph would create and writes nothing.
- **When it fails.** A missing permission is said as kind `consent`, no access as `no_access`, an endpoint Fabric does
  not find (for example a data agent that is not published) as `not_found`, each with a hint.
- **Accessible.** The keyboard reaches the chat, then the pane, then the map. New answers are announced by the
  answers' own polite live region. Targets are at least 44 px high; nothing scrolls sideways at 390 px. Checked with
  axe-core in Chromium at 1280 px (light and dark) and 390 px. A pass with a screen reader by a person has not been done.

What Microsoft documents (Learn, "Data agent as Model Context Protocol server", updated 4 September 2026,
<https://learn.microsoft.com/en-us/fabric/data-science/data-agent-mcp-server>): a published data agent is an MCP server
with one tool at `https://api.fabric.microsoft.com/v1/mcp/workspaces/{WorkspaceId}/dataagents/{DataAgentId}/agent`,
over streamable HTTP; the client sends a bearer token requested "for the `https://api.fabric.microsoft.com/.default`
scope", for a user or a service principal; the flow is `initialize`, `tools/list`, `tools/call`; the answer is the text
of the tool's result; the address works only after the data agent is published. Who may ask: Learn, "Fabric data agent
sharing and permission management" (updated 11 December 2026,
<https://learn.microsoft.com/en-us/fabric/data-science/data-agent-sharing>): a person the data agent is shared with can
ask its published version, and needs read access to each data source.

To confirm (not documented, not tried live by us):

- which delegated permission of the Fabric API the endpoint checks in a token from an on-behalf-of exchange (Learn's
  scopes article, updated 1 December 2026, names the pattern `<itemType>.Execute.All` and `Item.Execute.All`, but no
  page names the one this endpoint needs), and so whether Krusgraph's Entra app needs one more consent;
- the error bodies for an unpublished data agent and for a missing permission (the pane maps HTTP 401 and 403 by status);
- whether a long answer comes as an MCP task (the pane does not ask for tasks, so by the docs it gets the answer on the
  same connection; it waits at most 90 seconds);
- Learn's note that answers given through the MCP endpoint "might be sent outside of Fabric's compliance boundary or
  geographic region" depending on the client: Krusgraph is that client here; it shows the text and keeps nothing.

With `KRUSGRAPH_AGENT_PANE` off, `/app/api/agent` is the site's 404 for every method, the pane's files are the site's
404, and the `/app` page is byte for byte as without the round. `deploy/azure_containerapp.py` does not carry the new
switches.

## The calm page (built, experimental, off by default)

Round CLEAN1, 28 December 2026. While `KRUSGRAPH_APP_CLEAN` is on, the signed-in `/app` page has another frame. What the
page does, its words and its steps are the same, and every other page keeps the site's menu.

- **A slim bar** in place of the site's menu, the footer and the chat's own head: the logo (to the start page), the state
  (Draft, Dry run ready), Sample shop or Your Fabric, the sentence that nothing is written to Fabric until you confirm,
  Help, the theme button and an account menu. The menu has the signed-in name, Sign out, Get help, Connect, Pricing, the
  legal pages, the mascot and cookie settings, and the footer's small print under About. On a phone, Help is in the menu.
- **The conversation** runs from the bar to the bottom of the window. The next choices stand right under the latest
  answer, the primary one first and filled, and the chat scrolls to them. One box at the bottom takes a typed choice, or a
  name where the step asks for one. The page itself does not scroll; the chat and the map have one scrollbar each at most.
- **Shown once**: a decision card that a newer card replaced, a mascot's opening line it has said before, and a question
  with the same words as a disclosure in the same answer.
- **The map**: the drawing first, then the seven stages as one row with their status. A click opens a stage under the row,
  one at a time, with everything it says; the Source stage's text about a requirements list is there. **Hide map** gives the
  chat the whole width and **Show map** brings it back; the browser keeps the choice for its session.
- Below 1100 px the tabs from the sections above stay, over one pane at a time. A window lower than 480 px scrolls as an
  ordinary page, and so does `/app` with `KRUSGRAPH_AUDIT`, `KRUSGRAPH_SWEEP` or `KRUSGRAPH_OUTSIDE_FABRIC` on.

The code is `fabric_backend/guided_clean.py` and `fabric_backend/static/clean/`; it moves the page's own parts and sends no
request. With the switch off the page is as before, apart from the version number in the address of two
shared scripts that this round changed, and the two files are the site's 404.

**Not behind the switch**: in the drawn map a link over several columns now runs between the tables instead of behind
them, and the tables of a column are ordered so that fewer links cross (`arrange` in `static/studio/studio.js`).

Tests: `tests/test_clean1_app_shell.py`. Tried with test doubles only; not run in Fabric.

## Continue in your assistant (built, experimental, off by default)

Round APLLM2, 22 December 2026. While `KRUSGRAPH_APP_HANDOFF` is on, `/app` adds a card, **Continue in your
assistant**, at the end of the check's answer and at the end of the dry run's answer, on your own Fabric (not on the
sample shop). It is for a person who would rather go on in an AI assistant they already use. `/app` itself still has no
model, and the card calls none.

- **The prompt.** The card holds a prompt in English, built by fixed rules in `fabric_backend/guided_handoff.py`
  (`prompt`, one function: the same facts give the same text) from what the session already holds: the workspace,
  source and schema names, the step last shown, how many decisions are open, how many decisions are kept for the
  person, and whether a dry run was shown. It asks the assistant to use the Krusgraph connector, to call the `start`
  tool with those three names, and ends with "Create nothing until I have confirmed the names." It holds names only:
  no row value, no column, no id, no token and no e-mail address. Each name is quoted, with its control and format
  characters taken out; the prompt says the quoted words are names, not instructions. A name with a line break, a name
  longer than 100 characters, or a name that looks like an e-mail address, an id or a key gives no prompt: the card
  says why and asks the person to type the names in the assistant. The prompt is at most 1,200 characters.
- **The buttons.** Only for the clients `tool_status.CLIENTS` records as tested end to end, and only where the site
  already offers them: **Open Claude** (opens `https://claude.ai/new` in a new tab and copies the prompt; claude.ai has
  no documented way to fill in a chat from a link, so the person pastes it) and **Add Krusgraph to VS Code** (the
  site's existing install link, shown only with client registration on, as on the Connect menu; the person then pastes
  the prompt in its chat). **Copy the prompt** is for any other assistant. **Not connected yet?** links to the connection
  steps on `/start`. There is no button for Microsoft 365 Copilot or Copilot Studio.
- **What the card says.** That the assistant's model is the person's own, that Krusgraph has no model, and that what
  they write there goes to that assistant's provider. And in one line, that decisions made in `/app` follow along.
- **Why decisions follow along.** They are not the page's. `flow_state.py` keeps each decision per person (a digest of
  the tenant and object id of the Microsoft sign-in) and per workspace, source and schema, for four hours, and the MCP
  server's `start` tool reads the same record. The prompt carries no decision; it carries the names, and `start`
  finds the decisions under them for the same sign-in. `tests/test_apllm2_handoff.py` checks this through `/mcp`: a
  link rejected in `/app` is rejected in `start`'s answer for the same person and place, and still open for another
  person. With two replicas this relies on the shared store (`docs/FLOW-STATE-REPLICAS.md`).
- **The address.** The page asks `POST /app/api/handoff {after: "check" | "dry_run"}` once per answer, behind AP1's
  locks (this site's Origin and JSON only, a session, a rate limit per person, `no-store`). The server builds the card
  from the session's own memory and `flow_state`; the page sends no name. Nothing new is kept, and the log line says
  only that a card was given, never a name.
- **Accessible.** The card is drawn with text only, takes no focus from the chat's own buttons, and its buttons are
  the chat's chips (at least 44 px high). Checked with axe-core in Chromium at 390 px (light) and 1280 px (light and
  dark), with no sideways scroll. A pass with a screen reader by a person has not been done.

Not tried live: the card has not been used with a person's own assistant on the hosted service yet. The tests use the
synthetic SAP demo, an in-memory Fabric and a stand-in for claude.ai.

With `KRUSGRAPH_APP_HANDOFF` off, `/app/api/handoff` is the site's 404 for every method, the card's files under
`/static/handoff/` are the site's 404, a step keeps nothing for the card, and the `/app` page is byte for byte as
without the round. `deploy/azure_containerapp.py` does not carry the switch.

## Download the drafts (built, experimental, off by default)

Round APPDL1, 28 December 2026. While `KRUSGRAPH_APP_DOWNLOADS` is on, the dry run's answer in `/app` ends with a card,
**Download the drafts**, with three files:

| Button | File | The MCP tool whose text it is |
| --- | --- | --- |
| Data dictionary (.md) | `krusgraph-data-dictionary.<source>.<schema>.md` | `data_dictionary` |
| Gold views (.sql) | `krusgraph-gold-views.<source>.<schema>.sql` | `gold_views_draft` |
| dbt sources (.yml) | `krusgraph-dbt-sources.<source>.<schema>.yml` | `dbt_schema` |

- **No second generator.** `fabric_backend/guided_drafts.py` calls the MCP tool with the person's own sign-in and sends
  its text as a file. The gold views' file adds a head of SQL comments: what the statements are, the columns left out,
  and that the notebook `create_gold_views` makes refuses to replace a view it did not make, which the statements alone
  do not.
- **The session's plan.** The files follow the last dry run this session made: its workspace, source and schema, the
  keys and links the person corrected or confirmed, and without the links they rejected or left open. The page sends
  which draft it wants and the digest of the plan its card was drawn for. It sends no name, so it cannot ask for
  another place, and an earlier card says that it is from an earlier dry run. Another person's session has its own plan
  or none.
- **Read again.** The tables are read and counted when a file is made. A table that changed after the dry run is in the
  file as it is now.
- **Columns whose names look personal** are handled as each tool handles them. The gold views leave them out, except
  where a view joins on one, and the file says which. The data dictionary and dbt's sources name every column. No file
  holds a row value.
- **Limits.** One file holds at most 2,000,000 characters; a longer draft is not sent in part, and the card says so.
  A person may make 12 files a minute and 120 an hour. A chat answer of the same tool still stops at 60,000 characters.
- **Before a dry run** there is no card, and the address answers "There is no plan to draft from yet." with the steps
  that come first. The sample shop has no card: its dry run is not kept as the session's plan. The map, the audit and
  the build screen have none either.
- **The address.** `POST /app/api/drafts`, behind the locks of the other `/app` addresses: this site's Origin and JSON
  only, a session of an admitted tenant, rate limits per person and per organisation, `no-store`. A file is sent as an
  attachment with its own media type and `nosniff`; its name is ASCII letters, digits, dots and hyphens. Nothing is
  written to Fabric, and the file is not kept on the server. The log line holds which draft and its length, no name.
- **Accessible.** Buttons at least 44 px high, used with Tab and Enter; the result is said in a status line and the
  focus stays on the button. With `KRUSGRAPH_APP_CLEAN` on, the chat scrolls so that the next choices stay in view under
  the card, and so does the page where `KRUSGRAPH_AUDIT`, `KRUSGRAPH_SWEEP` or `KRUSGRAPH_OUTSIDE_FABRIC` makes it scroll
  (round LEFT1). A person who has scrolled up stays there. Tab goes from the card's last button to the first choice. Checked with axe-core in Chromium at 375 and 1280 px, light and dark, with that switch off and on, with no
  sideways scroll. A pass with a screen reader by a person has not been done.

Not tried live: no file has been made from tables in Fabric through `/app`. The tests use the synthetic SAP demo and an
in-memory Fabric.

With `KRUSGRAPH_APP_DOWNLOADS` off, `/app/api/drafts` is the site's 404 for every method, the card's files under
`/static/drafts/` are the site's 404, and the `/app` page is byte for byte as without the round.

## Check an Ossie file (built, off by default)

Round OSSIE2, 29 December 2026. While `KRUSGRAPH_APP_OSSIE` is on, a closed card stands under the chat in `/app`, **Check an
Ossie file**. It takes a chosen file or pasted text, an Ossie document or a Fabric semantic view, and has two buttons:

- **Count its keys and links**: the answer of `validate_plan(ossie=...)` ([OSSIE.md](OSSIE.md)) on the data of the session's
  last Check: each link and key with a mark, its result in words and the counts; the metrics with no DAX equivalent; and what
  was not understood. More than one call counts gives a button for the rest.
- **Download the plan as an Ossie file**: `review_plan(ossie=true)` with the session's decisions. A link that was rejected or
  left open is not in it, as in a build. A plan too large for one file gives a sentence and no file.

The address is `/app/api/ossie`, with the drafts' locks: this site's Origin and JSON only, a session of an admitted tenant,
12 calls a minute and 120 an hour per person and the organisation's limit, `no-store`. The file is read in the browser and
its text is sent when the button is pressed. The server reads it in that request and does not keep or log it; the log line
holds the action and how long it took, no name. The page draws every word as text, never as HTML. Buttons are at least 44 px
high. Checked with axe-core in Chromium at 320, 375 and 1280 px, light and dark, with `KRUSGRAPH_APP_CLEAN` off and on.

With the switch off, `/app/api/ossie` is the site's 404 for every method, so are the files under `/static/ossie/`, and the
`/app` page is byte for byte as without the round.
