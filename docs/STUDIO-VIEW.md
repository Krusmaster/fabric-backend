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
- Lineage and the source plan are shown when they are given; `/app` does not read either yet.

## The read endpoint (built, experimental, off by default)

Round VL4b, 14 December 2026. `POST /app/api/studio` answers the studio state of what the signed-in session already
holds. It exists only while `KRUSGRAPH_STUDIO_VIEW` is `1`, `true`, `yes` or `on` (read on every request) and `/app` itself
is open; otherwise it is the site's ordinary 404 for every method, and the site serves the same bytes as without it.

| Action | What it answers |
| --- | --- |
| `{"action": "state", "product"?, "since"?}` | The studio state, version 2; `{"unchanged": true, "state_id"}` when `since` is the state now. `product` is a data product the caretaker found in this session |
| `{"action": "definition", "ref", "state_id"}` | The definition text a dry-run card of the current state refers to |

The locks are `/app`'s, in the same order: allow-listed tenants and Entra sign-in, this site's Origin and JSON only, a
session, a rate limit per session, `no-store` and `noindex` on every answer.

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
  stage's next step is shown as words ("Next step, in the chat: Count again"); the steps themselves stay in the chat.
  The map has no buttons that write and no drawn graph of tables.
- **Accessible.** Each stage is announced with its number, name, state in words and counts; the marks are hidden from
  screen readers; Enter or Space opens a stage, Escape closes it and returns focus; one polite live region says what
  changed after Read again, and nothing when nothing changed. Targets are at least 44 px high; nothing scrolls sideways
  at 320 px. Checked with axe-core in Chromium on every node state, with the evidence closed and open, at 1280 and
  390 px, light and dark. A pass with a screen reader by a person has not been done yet.
- **Names are text.** Names from a schema are drawn as text, never as markup. The Content-Security-Policy is unchanged:
  the view's two files are served from this site (`/static/studio/`), and only while the switch is on.
- **When the map cannot be shown** (the script did not load, or the state could not be read), the chat works as
  before, with one sentence saying so.

Not in the view: the next-step buttons (round VL4d, planned, no date).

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
