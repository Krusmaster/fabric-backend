# Docs audit, 4 December 2026 (round DOCS4)

Round DOCS4, 4 December 2026. The public docs read as three readers: a **business owner** (wants to know what it is,
whether it is real, what it costs and what to do next), an **IT admin** (permissions, hosting, recovery, how to get it
into the tenant) and a **data engineer** (tools, rules, error kinds, settings). Read on `main` at 7c90005c with the
site rendered by Starlette's TestClient, against `CHANGELOG.md` and the code.

Scope: `fabric_backend/page_templates/` (DOCS.md and the other site pages) and `docs/*.md`. Four docs PRs were open
while this was written (#301 role paths, #302 review, #303 BCDR, #304 Answers pages) and round DOCS3 was running
(glossary, limitations, removal, troubleshooting, what's new); findings they already cover are marked so. This round
fixed only outright factual errors it could prove (section 3); everything else is a proposal.

The lasting part is `tools/docs_lint.py` (run in CI by `tests/test_docs4_docs_lint.py`): links and anchors, tool
names, error kinds, template variables, status words, `KRUSGRAPH_*` settings, rule ranges, banned words, alt text and
statements known to be retired. Its allowlist (each entry with a reason) is listed with `python3 tools/docs_lint.py
--list`; the entries that point at a finding below name it (DOCS4-nn).

## 1. Findings, ranked by reader impact

Impact: **High** = a reader acts on something false or cannot act; **Medium** = a reader is confused or loses time;
**Low** = polish.

| # | Impact | Reader | Page | Quote | Problem | Proposed fix |
| --- | --- | --- | --- | --- | --- | --- |
| DOCS4-01 | High | Business owner, IT admin | /docs (four places), /docs/krusgraph-for-fabric/add-it-to-your-fabric, /docs/troubleshooting, /choose, /getting-started | "Until Microsoft registers the name Krusgraph.Modeler, it runs only in Kruse Consulting AB's own tenant" | False since 3 December 2026: the name is registered (`docs/WORKLOAD-PUBLISH.md`, `docs/MODELER-GO-LIVE.md`; /pilot/fabric already says so, round PV2). A reader concludes they cannot have it. | **Fixed in this round** (section 3), and the lint's `stale` check now fails if the sentence comes back. The editor's own refusal text (`fabric_backend/workload_api.py` `tenant_refusal`, asserted by `tests/test_pp1_public_preview.py`) still says it; not docs, left for a workload round. |
| DOCS4-02 | High | IT admin | /trust vs `docs/BCDR.md` | /trust: "Business continuity and disaster recovery plan: Not written; no RTO or RPO" and question 17 "Planned" | `docs/BCDR.md` (round WL-C2, today): "plan written, untested", with targets. | PR #303 fixes /trust. **The attestation (/workload/attestation, `WORKLOAD-ATTESTATION.md`) says the same and was not edited, as asked: see section 4.** |
| DOCS4-03 | High | Data engineer | /docs overview "Rules you can check" | "documented rules ([K0–K5, R0–R4](#how-relationships-are-inferred))" | The page it links to (the rules table from `infer.RULES`) and /docs/facts list K0–K6 and R0–R6; the same paragraph then names R5. Elsewhere "K0–K5, R0–R5" (the workload item steps in DOCS.md, `docs/START-KRUSGRAPH.md`, `NORDIC-PACK.md`, `SEMANTIC-VIEWS.md` and eight more) is neither range; the MCP server's own instructions (`server.py`, `mcp_server.py`) say K0-K5 and R0-R5 too. Three ranges for one engine. | Say "K0–K6, R0–R6" where the row rules run (hosted, with a connection) and "K0–K5, R0–R4 (the name rules)" where they cannot (/check, the local demo, LOCAL.md). The lint's `rules` check now rejects a mixed range; the eleven existing ones are allowlisted until someone checks each code path. |
| DOCS4-04 | High | IT admin | /docs/hosting-and-permissions/cold-start-and-min-replicas-if-you-run-it-yourself | "If the hosted service has been idle, the first request may take longer while Azure starts the container." | The live configuration keeps one replica (`min_replicas: 1`, `docs/DEPLOY-NEXT.md`; `docs/BCDR.md` section 1), so idle time does not cause a cold start on the hosted service; a new revision or restart can. | "The hosted service keeps one instance running, so idle time does not cause a cold start; a new revision or a restart can still delay the first request." Needs the founder's yes that `min_replicas: 1` stays. |
| DOCS4-05 | High | Business owner, IT admin | /docs/concepts/intent-driven-design ("Krusgraph Connect: planned"; Status: "Bringing in a source: planned, on the roadmap; designed, not built") | "The design is written down; nothing of it is built" | `docs/CONNECT-DESIGN.md` records rounds B2 and B3 (15 November 2026) as built with unit tests: `connect_export.py` (the export SQL) and `connect_files.py` (the file-load notebook); CI runs the Connect file route on Spark. "Nothing of it is built" understates; "not run against a live system" is the true limit. | "Parts are built and unit-tested (export SQL, a notebook that loads uploaded files); none has been run against a customer system, and setting up mirroring or a Copy job is not built." Check with the CONNECT-DESIGN owner first. |
| DOCS4-06 | Medium | All | /start, /it, /terms, /support, /use-cases, /lovable, the footer of every page, /use-cases/build | `href="/docs#test-status"`, `/docs#tool-reference`, `/docs#first-time-errors`, `/docs#tools`, `/docs#app-access`, ... (about ten links) | These are addresses from before the docs were split (n86a). They work only through `static/docs.js`, which reads /docs's anchor map; without JavaScript, or for a crawler, the reader lands on the overview. Tests assert several of them, so they were left. | Link the page itself (`/docs/reference/test-status`, `/docs/reference`, `/docs/get-started/first-time-errors`, `/docs/reference/tools`, `/docs/build-from-a-plan/app-access`) and update the tests that pin the old form (`tests/test_site.py`, `test_n149`, `test_n183`, `test_n196`). The lint accepts them only when the anchor map really leads to a page with that heading. |
| DOCS4-07 | Medium | Data engineer | /docs/reference/tools, /docs/reference/test-status | the tool table has 49 rows (`tool_status.STATUS`) | Five tools that a switch turns on have no status record and no row: `match_records` (`KRUSGRAPH_MATCH_RECORDS`), `cost_sweep` (`KRUSGRAPH_SWEEP`), `sweep_apply` (`KRUSGRAPH_SWEEP_APPLY`), `propose_change` and `apply_change` (`KRUSGRAPH_CHANGES`). Only `match_records` is mentioned in the docs (its own page). An operator who turns a switch on finds no reference. | A short "Tools behind a switch" table on /docs/reference/tools: name, switch, status, what it changes. Or give them `tool_status` records with `available=operator`. |
| DOCS4-08 | Medium | Business owner | /docs/krusgraph-for-fabric/what-the-krusgraph-model-item-does (the outputs table) | "A notebook at the proven grain", "written from the proven keys and links", "once two or more keys and one or more links are proven" | "proven" is on the banned list. It means "counted against the rows". | "the grain checked against the rows", "the keys and links that passed the check". Allowlisted in the lint with this reference. |
| DOCS4-09 | Medium | Business owner | /docs (overview) | "Krusgraph creates silver and gold notebooks, a pipeline, a semantic model, a report and an ontology" (line 9); "What you can build ... in Direct Lake"; "through MCP" | The first screen uses silver, gold, Direct Lake, semantic model, ontology and MCP before any is explained; the explanations are pages away (How it works) or not on the site (Direct Lake, TMDL). | DOCS3's glossary; link each first use to it. On the overview, one plain sentence before the list: "clean copies of your tables (silver), the business views on top (gold), and a Power BI model". |
| DOCS4-10 | Medium | Business owner, IT admin | /it (company facts) | "Member of the Microsoft AI Cloud Partner Program" | "partner" is on the banned list; as a programme's proper name it may be fine, but this round cannot verify the membership is current. | The founder confirms the membership and the wording, or removes the line. Allowlisted with this reference. |
| DOCS4-11 | Medium | IT admin | `docs/GETTING-STARTED.md` (generated from `fabric_backend/tenant_settings.py`) | "[the set-up guide](/start)", "[Krusgraph in Microsoft Fabric](/pilot/fabric)", "/it#permissions" | Site addresses written as paths; on GitHub they resolve to the repository (404). On the site the same text is right. | In `tenant_settings.py`, write the Markdown file's links as `https://krusgraph.com/...` and keep the site's relative. The lint checks these links against the site, so they are not broken there. |
| DOCS4-12 | Medium | All | /docs/reference/tools (4,812 words), /docs/get-started/copilot-studio-joule-and-krusgraph (2,460), /docs/why/vision (2,226), /docs/why/business-first (1,897), /docs/why/business-value (1,834), /docs (1,557) | — | Too long for one sitting; the tool reference is a single table of 49 rows with long cells. | Split the tool reference into Read, Draft and Create (the "What it changes" column already groups them), each with its own table. Split the Copilot Studio page into "What works today" and "The route, in detail". Move the overview's long "Why" into /docs/why and keep the overview to one screen plus links. |
| DOCS4-13 | Medium | All | /docs/get-started/first-time-errors, /docs/troubleshooting, /docs/get-started/what-you-can-ask, /docs/explore-and-check/fix-data-issues, /docs/explore-and-check/keep-your-review, /docs/build-from-a-plan/create-a-dbt-flow, /docs/build-from-a-plan/app-access, /docs/build-from-a-plan/two-steps-stay-manual, /docs/hosting-and-permissions/what-it-accesses, /docs/reference/tools, /docs/get-started (ends on a quote) | the last lines are a table row, a test note or a list item | No next step in the text: the pager's "Next" follows reading order, not the task. | End each with one line: troubleshooting and first-time errors → "Still stuck? [Get help](/support) with the error, kind and hint"; what-you-can-ask → "[Review, check, then create](/docs/explore-and-check/review-check-then-create)"; two-steps-stay-manual → "[Use with Lovable](/docs/build-from-a-plan/use-with-lovable)"; the others → the build or check page that uses them. (DOCS3's troubleshooting work may cover the first two.) |
| DOCS4-14 | Low | Business owner | DOCS.md, /pricing, /terms, /partners | "cost running away"; "at the cost of one always-on instance"; "**Cost:** not on Pricing yet"; "The check and the connector cost nothing"; "Sign-in for partners is not wired yet" | Literal hits on the banned list that are not the claim it bans (an idiom, a denial, a free product, an off-by-default flag). | Reword when the page is next touched: "capacity use running away", "in exchange for one always-on instance", "Price: not on Pricing yet", "are free" (if the founder agrees "free" is not a price claim). All allowlisted with reasons. |
| DOCS4-15 | Low | IT admin | /docs/reference/for-agents | "built and tested in the repository (`plugin/krusgraph`) and coming soon (Planned)" | "coming soon" is a time promise; the status word is "planned, no date". | "built and tested in the repository; publishing it is planned, no date." |
| DOCS4-16 | Low | Data engineer | `docs/DATABRICKS.md`, "Every local tool on Databricks" | "| `create_views` | Draft only |" | The Status column uses the hosted status words with a Databricks meaning; a reader of /docs/reference/tools sees `create_views` as experimental, not draft only. | Rename the column "On Databricks" or "Status on Databricks". Allowlisted. |
| DOCS4-17 | Low | Data engineer | `docs/TRUST.md` (claims and evidence), `docs/RISK-REGISTER.md` | "`fabric_backend/deploy.py` (`create_or_update_api`: \"Never deletes\")" | The function no longer exists; the evidence pointed at nothing. | **Fixed in this round**: `create_item_with_definition` (whose docstring says "Never deletes"). |
| DOCS4-18 | Low | IT admin | /workload/attestation | "...as described at https://krusgraph.com/security; customers ..." | The bare-URL linker took the semicolon into the link, which answered 404. | **Fixed in this round** in `pages._md_to_html` (a closing `; : ! ?` is not part of a bare URL); the page text is unchanged. |

No figure without alt text was found: every `<img>` on the rendered site has an alt, every inline SVG on the docs
pages is `aria-hidden`, labelled or `role="img"`, and every film has a captions track. The lint's `alt` check keeps
`<img>` that way; SVG and video are not checked by it.

## 2. What the lint checks, and what it found on main

| Check | Found on main | Done |
| --- | --- | --- |
| Links and anchors (site crawl from the sitemap and every docs page; docs/*.md relative links and headings) | the `;` link (DOCS4-18); the legacy `/docs#...` links resolve only through the anchor map (DOCS4-06) | fixed / accepted when the map leads to the heading |
| Tool names in backticks | `create_or_update_api` in two docs (DOCS4-17); other products' tool names in `docs/LANDSCAPE.md`; design names | fixed / allowlisted |
| Error kinds | `needs_approval` in a design (`docs/DOMAINS-DESIGN.md`) | allowlisted |
| Template variables | none left on any rendered page | — |
| Status words next to a tool | `docs/DATABRICKS.md` (DOCS4-16) | allowlisted |
| `KRUSGRAPH_*` settings | `KRUSGRAPH_DCR` (history, removed), `KRUSGRAPH_TOOLS` (a dated proposal) | allowlisted |
| Rule ranges | eleven "K0–K5, R0–R5" (DOCS4-03) | allowlisted pending the code-path check |
| Banned words in site prose | see DOCS4-08, -10, -14; the rest are denials ("not ... endorsed by"), SAP's "business partner" and plain English | allowlisted with reasons |
| Retired statements | the registration sentence (DOCS4-01) | fixed |
| `<img>` alt text | none missing | — |

The banned-word check covers the site pages only. `docs/*.md` quote the banned words on purpose (round notes, rules,
reviews), so they are not scanned; text the site renders from Python (claims, why, offering) is covered by the `stale`
check only, not by the banned list.

## 3. What this round changed in the docs

- The workload name's registration (DOCS4-01): DOCS.md (ten places), `offering.py` (/choose), `tenant_settings.py`
  (/getting-started and the regenerated `docs/GETTING-STARTED.md`), and `tests/test_pp1_public_preview.py`, which had
  asserted the old sentence as "true until the name is registered".
- `docs/TRUST.md` and `docs/RISK-REGISTER.md`: the evidence function's name (DOCS4-17).
- `pages._md_to_html`: a bare URL no longer swallows a closing semicolon (DOCS4-18).

## 4. For the founder

- **WORKLOAD-ATTESTATION.md still says there is no BCDR plan** (section "Business Continuity and disaster recovery":
  "Not yet: there is no written business continuity and disaster recovery plan, recovery time objective or recovery
  point objective"). `docs/BCDR.md` now exists ("plan written, untested"). The attestation is a statement you sign,
  so this round did not edit it. Proposed: "A written plan exists (docs/BCDR.md, 4 December 2026), with recovery
  targets that have not been rehearsed; it is not an SLA."
- Confirm the Microsoft AI Cloud Partner Program line on /it (DOCS4-10).
- Decide whether "cost nothing" / "free" on /pricing and /terms is acceptable wording (DOCS4-14).
- Confirm `min_replicas: 1` stays, so the cold-start page can say so (DOCS4-04).

## 5. Not verified

- Whether each "K0–K5, R0–R5" place runs the row rules (DOCS4-03); the code paths were not traced.
- Whether the Connect pieces in DOCS4-05 are reachable by a user today, beyond unit tests and CI's Spark run.
- Links to external sites (Microsoft Learn, GitHub issues, SAP pages): the lint checks internal links only and makes
  no network call.
- The workload editor's own texts (`workload/`), the MCP tools' answers and the server instructions were read only
  where a finding pointed at them.
