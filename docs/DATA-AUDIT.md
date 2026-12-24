# Data audit

Round AUD1, 22 December 2026. **Experimental, off by default** (`KRUSGRAPH_AUDIT`).

"Data audit: what Krusgraph read, counted and could not see." A report on one source in Microsoft Fabric (or on the
synthetic sample shop), put together from what Krusgraph's engine already answered in the session: the tables, what
makes each row unique, how the tables link, what was counted against the rows, what needs a person, and what can be
built from it. It is a draft made by rules; it does not replace a review by a person, and it is not a formal audit or
an attestation of any kind.

## Where it is

In `/app`, while the operator has `KRUSGRAPH_AUDIT` on (`1`, `true`, `yes` or `on`, read on every request). Then `/app`
opens on the audit, and the guided chat is one tap away ("Step by step") and works as before. With the switch off the
page, its files under `/static/audit/` and its address `POST /app/api/audit` are exactly as without the round: the page
is the same bytes, and the address and the files answer the site's ordinary 404.

## The first run

1. **Where is your data?** The start tool's own choosing steps (workspace, source, schema). Where a level holds one name,
   the start tool chooses it and the page shows the place as one row, for example `demo › demo_lh › dbo ✓`, with
   Change. The level's word (workspace, source, schema) is small text next to the name. "Try the sample shop" is on the
   first screen: invented tables, nothing of your Fabric is read.
2. **Audit this data.** The start tool's Check runs, the same count as the chat's: each key and link counted against
   the rows with your own Microsoft sign-in. Nothing is written.
3. **Reading your tables.** The map is drawn from what was counted: the tables first, then each link, grey until its
   count is drawn, then in its state. The states are said in words as well as colour (holds, does not hold, not
   checked). With reduced motion the map is drawn at once.
4. **The result card**, one screen on a phone (390 × 800, no scrolling):
   - the status in words (Ready to build; Ready to build, with N questions left; Needs you first; Not counted yet);
   - three counted numbers: links that hold, keys that hold, things that need you;
   - three sentences, chosen by fixed rules in a fixed order: what holds; the single most interesting finding (a total
     a join repeats first, then a link that does not hold, then a table without a key, then a column no rule links);
     what needs a person. At most 25 words each;
   - "What you can build from this", in everyday words, with the Fabric term in small text: a clean copy of your tables
     (silver notebook), ready-made views for reporting (gold views), a model your reports can share (semantic model), a
     first report page (Power BI report), something you can ask questions (data agent, experimental). Each with its
     state in words: ready; ready, with N links left out until you decide; ready, but a step first (the semantic model's
     own gate); nothing to build yet;
   - two buttons: "See the whole audit" and "Build from this audit".

There is no weighted mark: every figure is a count with the rule behind it.

On the sample shop the first press is "Try the sample shop" and the card follows. On your own data with one lakehouse
and one schema in the workspace, the presses are the workspace and "Audit this data".

## The report

Under the card, on the same page, with a list of its sections:

| Section | What it says | Where it comes from |
| --- | --- | --- |
| Head | the source as you chose it, when it was checked, the engine's version, the plan id and the schema's fingerprint | the review file |
| Summary | the status, the three sentences, the counts, what can be built | the review's counts (`counts.summary`), the fixed rules above, `after_create.model_gate` |
| Where the data is | platform, workspace, source, schema, tables read | the review file |
| Tables and roles | each table's role, subject area, columns and counted rows | `graphs.counted_roles`, `graphs.analyze` |
| Keys | per table: the key, its rule (opens to the rule in words), its state, what was counted; tables without a key | the review's items, `studio_state` |
| Links | per link: both ends, the rule, the state, rows with a value and rows that point at nothing | the review's items |
| What needs a person | the open decisions with why and the counted evidence, the open questions, columns no rule links | `review.open_decisions`, `review.why_decide`, `review.decision_evidence`, `graphs.unlinked_references` |
| Totals a join repeats | header amounts with the join that repeats them, and the count | `amounts.header_amounts`, the review's `other_checks` |
| Personal data | columns that look like personal data, by name and rule (P1–P6) only | `privacy.personal_columns` |
| What was not read or counted | checks not counted, tables without a key, and that no row value was read | the review's counts |
| Next steps | one row per finding, the suggested action, an empty owner, status open | `evidence_report.ACTIONS` |

What is not counted says "not checked", never passed. The report never holds a row value: names, types, rules,
decisions and counts only.

**Print and files.** "Print or save as PDF" uses the browser's print; the print stylesheet leaves the report alone on
the page. "Download …_data_audit.md" and "Download …_data_audit.json" save the same report as Markdown and JSON, from
the page (a Blob each). Krusgraph keeps no copy of the report: it is put together when you ask, from the session's
memory of the Check (at most an hour), and answered with `Cache-Control: no-store`.

## Build from this audit

The button asks for today's dry run: `POST /app/api/build {action: dry_run}` on your own data, the sample's own dry run
step on the sample shop. It writes nothing. Create stays in the step-by-step path, which shows its dry run, lists the
names once more and asks.

## The address

`POST /app/api/audit {action: "report"}` answers the report of the session's last Check; with `sample: true`, of the
sample shop. It takes nothing else. It sits behind `/app`'s locks: this site's Origin and JSON only, a session of an
admitted organisation, a rate limit per person and the organisation's bucket, `no-store` and `noindex`. It runs no
count and makes no call to Fabric; before a Check it answers `{error, kind: "not_found"}`. The log line says that a
report was made, whether it was the sample and how long it took, and nothing about its content.

## Code

- `fabric_backend/audit_report.py`: the composer (`compose`, `card`, `markdown`, `dumps`). Pure and deterministic: no
  clock, no query; the time on the report is the caller's.
- `fabric_backend/guided_audit.py`: the switch, the address and the page parts.
- `fabric_backend/static/audit/`: `audit.js` and `audit.css`, with their own `?v=`.
- Tests: `tests/test_aud1_audit.py` and, in Chromium at 390 and 1280 px with axe-core, `tests/test_aud1_audit_browser.py`.

## Not yet

A whole workspace in one audit, the Sweep section, a management level without column names, a standalone HTML
file, a public address, an MCP tool, any write (for example the report in your own lakehouse) and any change to Create.
