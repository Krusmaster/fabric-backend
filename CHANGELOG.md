# Changelog

Dates are the commit dates on `main`. Versions are the `version` in `pyproject.toml`, mirrored in
`fabric_backend/__init__.py` and `server.json` (a test keeps them equal).

## Not yet deployed — after build `src-8d6c473bf26f45f9` (6 November 2026, main up to n111)

Rounds n114, n115, n116 and n120 are listed under 0.8.0 below and are not deployed either. Round n126 was added to
the list after it was written (round n127). `docs/DEPLOY-NEXT.md` is the checklist for the
next deploy.

- Round WLT: **a reusable Fabric workload CI template** (4 December 2026, `templates/fabric-workload-ci/`). A product-neutral copy of the workload package automation for any Fabric workload developer: one GitHub Actions workflow and one standard-library Python script that, when the manifest changes on `main`, build the `.nupkg`, run the manifest checks, pick a version that only grows, tag the commit and open or update one issue with the diff and the portal upload steps. The upload stays manual (Microsoft documents no API for it; sources read 4 December 2026). Everything specific comes from repository variables; least-privilege permissions (`contents: write`, `issues: write`); MIT, with its own `LICENSE` and a header in each file. The backend auto-deploy is described as a pattern. Our own workflows are unchanged. Draft: unit-tested on a synthetic manifest, not yet run in another repository. New page `docs/WORKLOAD-CI-TEMPLATE.md`; tests in `tests/test_wlt_workload_ci_template.py`.
- Round DOCS4: **a docs lint in CI, and an audit of the public docs** (4 December 2026). New `tools/docs_lint.py`, run by `tests/test_docs4_docs_lint.py` in about 15 s, reads `fabric_backend/page_templates/` and `docs/*.md` and names each finding as file:line: every internal link and #anchor on the site resolves (the site rendered with Starlette's TestClient, crawled from the sitemap and every docs page; `/docs#x` counts only when /docs's anchor map leads to a page with that heading), relative links and headings in `docs/*.md` exist, every tool name in backticks is a registered tool, every error kind and every `KRUSGRAPH_*` setting named exists in the code, no `{{VARIABLE}}` is left on a rendered page, a status word next to a tool matches `tool_status`, a rule range is the name rules (K0–K5, R0–R4) or every rule (K0–K6, R0–R6) of `infer.RULES` and not a mix, no word ROUND-RULES bans is in site prose, every `<img>` has alt text, and no page repeats a statement known to be retired. What is not a clear fix today is in a commented allowlist with the reason (`--list`); an entry that matches nothing is printed (`--strict` fails on it). Fixed on the way: the docs, /choose and /getting-started still said the workload name Krusgraph.Modeler was not registered (it was on 3 December 2026; `tests/test_pp1_public_preview.py` had pinned the old sentence), `docs/TRUST.md` and `docs/RISK-REGISTER.md` cited a function that no longer exists (`create_item_with_definition` now), and a bare URL before a semicolon on /workload/attestation linked with the semicolon (404). The audit, `docs/DOCS-AUDIT-2026-12-04.md`, lists 18 findings for a business owner, an IT admin and a data engineer, ranked by impact, with what Gustav decides (the attestation still says no BCDR plan exists; not edited).
- Round DOCS3: **four docs pages for readers and IT, and a troubleshooting table for MCP clients** (4 December 2026). Under Tool reference: **Glossary** (`/docs/reference/glossary`, 30 terms in plain words, from lakehouse and OneLake to consent and delegated permissions, each with the page that says more; linked from the first paragraph of Business first), **Known limitations** (`/docs/reference/known-limitations`: the limits stated across the docs and the code in one place, each with its number and source: `validate_plan`'s `max_items` and R5's sample from `server.py` through the template variables, the 45-second budget of `budget.py`, the fair-use limits of `limits.py`, the 60 000-character answers, sources that are experimental, the SAP pack and order-to-cash-only matching, no row-level security in the API for GraphQL, the experimental data agent, nothing deleted by the tools, one region, Krusgraph for Fabric in Kruse Consulting AB's own tenant until the name is registered, Copilot Studio and Joule not tried) and **What's new** (`/docs/reference/what-s-new`: October, November and December 2026 in plain words, only what is live; checked against the deploy workflow's runs, which deployed every tip of `main` up to `7c90005`, since this file's "Not yet deployed" heading is older than the automatic deploy). Under Hosting and permissions: **Stop using Krusgraph** (`/docs/hosting-and-permissions/stop-using-krusgraph`: revoking admin consent and deleting the enterprise application, with the Microsoft Learn pages read on 4 December 2026; removing the item, what it built and the workload; disconnecting the connector; what remains in your Fabric and repository; what Kruse Consulting AB keeps, from the privacy policy, `/trust` and `docs/BCDR.md`, and how to ask for deletion). Troubleshooting gets a second table for Claude and other MCP clients (`/mcp` against `/mcp/connect` with client registration on, `sign_in`, `consent`, `no_access`, `capacity`, `schema_not_found`, `timeout` with and without `started` and the `check` parameter, `time_limit`, `rate_limited` with `retry_after`, `throttled`), linking First-time errors instead of repeating it. The sitemap and llms.txt list the pages from the docs as before. `tests/test_docs3_glossary_limits_removal.py`: every internal link on the new pages, Troubleshooting and Business first answers 200 through the Starlette TestClient and lands on an id that exists, with client registration on and off; the numbers on Known limitations are the code's. Docs only; nothing in Azure, Entra or Fabric was changed.
- Round AGT2: **the machine-readable side of being found and picked by agents** (4 December 2026). `tests/data/tool_selection_eval.jsonl`: 57 prompts (39 English, 18 Swedish; business and technical wording) and the tool a good agent should pick first; `tests/test_agt2_machine_discovery.py` checks offline that each tool exists, that the guided-path ones are in the default `tools/list` and the others are not, and runs a lexical check (shared key terms between prompt and description, no AI model) whose eight misses are recorded as findings, not fixed by adding keywords (six Swedish prompts, lineage's impact wording, and "What can you do?"). The README's first screen now says what Krusgraph is, who it is for, how to connect (`https://krusgraph.com/mcp/connect`) and the default tools' status words, generated by the new `tool_status.readme_glance_md()`. A short `AGENTS.md` for coding agents points at CONTRIBUTING.md and the generated files. `docs/DISCOVERY-SETTINGS.md` lists what the site already serves for machines (llms.txt, llms-full.txt, sitemap, robots.txt, the MCP Server Card, the AI Catalog, OAuth metadata, JSON-LD; nothing new was needed, robots.txt keeps round SE1's policy) and drafts the GitHub description, topics and social preview with the steps for the maintainer; nothing outside the repository was changed. Stacked on round DISC.
- Round DISC: **seven new Answers pages and tool descriptions in the words people use** (4 December 2026). Under `/docs/answers`: how to build a Power BI semantic model from SAP tables, check lakehouse relationships before a report, create a Fabric data agent, what a dry run is, give business users numbers they can trace, find tables that should join without foreign keys, and keep a semantic model correct when the source changes; each with a short answer first, the steps, what Krusgraph does, each part's status word (checked against `tool_status` by `tests/test_ai1_ai_readable.py`) and links, with FAQ and TechArticle structured data, in the sitemap and `/llms.txt`. The SQL of the join page is run in SQLite by the test. Every question page's meta description is now its short answer (before, they all had the generic docs description; the test compared against the unfilled template and missed it). Tool descriptions: `plan_backend` names primary and foreign keys, lakehouse, warehouse, SQL database and the SAP pack; `validate_plan` the header amounts that double a total; `create_semantic_model` Power BI and the plan's relationships; `create_ontology` entity and relationship types; `domain_draft` its inputs (C1's E3), all within the read-only listing cap of `tests/test_n123_switches.py`; the local `plan_backend` primary and foreign keys. No tool name or schema changed; the golden listings follow. `docs/DIRECTORY-SUBMISSION.md` and `docs/MCP-REGISTRY.md` refreshed to today's product (Business first, Krusgraph for Fabric in public preview, the default listing of 16 tools, the registry read on 4 December 2026: 0.8.0 latest, 0.8.1 prepared and not published), each ending with Gustav's steps. `server.json` unchanged at 0.8.1. Nothing published or submitted.
- Round DOCS2: **a way in per role, one question end to end, and why a client lists fewer tools** (4 December 2026). The docs overview (`/docs`) opens with "Start here: pick your role": three short paths in reading order, one line per link, for a business owner (Business first, Business value, the guided demo, What you can ask, From question to decision), an IT or platform owner (Add it to your Fabric, Permissions in plain words, What it accesses, Network hosts, Security and data on /trust, and the BCDR plan in `docs/BCDR.md`) and a data engineer (The short version, How relationships are inferred, Review, check, then create, One plan, five Fabric pieces, Keep your review, Tool reference). A new page under Get started after What you can ask, `/docs/get-started/from-question-to-decision`, follows "Which customers are we losing money on?" on the synthetic shop sample through the five steps of Start Krusgraph to the report and back to the rows with `verify_build` and `lineage`, with each step's status from the tool table and the numbers the sample path answers; it says plainly that the shop holds no purchase price, so the margin part cannot be answered from it. The tool table now says that an MCP client may list fewer tools than the table: by default the hosted server lists the guided path's tools (`tool_listing.DEFAULT`, round SM4), the others answer when called by name, and `KRUSGRAPH_ADVANCED_TOOLS=1` lists them all; the count and names come from `tool_listing.default_names()`. Tests: `tests/test_docs2_role_paths.py` (every role link on the site answers 200, the page's order, statuses and numbers against `start` on the sample) and `tests/test_ds1_docs_structure.py`.
- Round DOC-BF: **a docs page, "Business first"** (4 December 2026, `/docs/why/business-first`, under Why after Business value). The business need in short (one number everyone trusts, ask in your own words, see why a number is what it is, stay in control, keep it right as the business changes) and the direction: people who are not technical owning and looking after their own data and deciding on checked numbers, with the Fabric work done under the hood by rules. Three swimlane sketches, each with a portrait version: `static/business-first-hood.svg` (above and under the Fabric hood), `static/business-first-owners.svg` (who owns what: business owner, platform owner, Krusgraph, Fabric) and `static/business-first-trace.svg` (a decision traced down to the rows). At the founder's request the same three stories are also told as calm infographics for readers who are not technical, under "In three pictures" and added next to the detailed sketches: `static/business-first-simple-hood.svg` (you ask, say yes and decide; before and after your yes, what is done for you), `static/business-first-simple-owners.svg` (you, your IT once, Krusgraph) and `static/business-first-simple-trace.svg` (seven steps from the decision to your data), each with a portrait version, our own line icons and no Microsoft icon. "What it takes today" says what still needs a platform owner, and a table gives the state of each piece of work under the hood; no saving or speed is claimed. The Fabric icons it adds (lakehouse) are listed in `THIRD_PARTY_NOTICES.md`; `tests/test_ds1_docs_structure.py` lists the page and its sketches.
- Rounds WL-C2 and WL-D: **a BCDR plan and a screenshot guide for the workload listing** (4 December 2026). `docs/BCDR.md` states what runs where (one container app, registry, Table Storage table and Key Vault, all in Sweden Central), what state Krusgraph holds and what stays in the customer's Fabric, what a container-app or region failure loses, the redeploy commands from `deploy/krusgraph.sh`, the backups that exist and those that do not, and proposed recovery targets, none rehearsed; `docs/PUBLISHING-READINESS.md` row 2.6 now reads "plan written, untested". `docs/WORKLOAD-SCREENSHOTS.md` is the founder's guide for 1 to 5 PNG screenshots at exactly 1280×720 of the editor in Fabric on the synthetic shop sample: each shot's step and state, what must and must not be visible, a caption of at most 100 characters, and the DevTools device size; the stage 4 row points to it. Documentation only; nothing captured, uploaded or changed in Azure, Entra or Fabric.
- Round DOC-BIZ2: **business flows on the Business Process Solutions and Measure Killer pages** (4 December 2026). Each page gains "The business flow", a swimlane sketch with a portrait version: `static/bps-business-flow.svg` (standard SAP content first, then what is outside it, checked by Krusgraph; not yet run on Business Process Solutions output) and `static/mk-business-flow.svg` (Krusgraph before the model, Measure Killer after it, each decision kept to explain later). No logo of either product.
- Round DOC-ROUTES: **two routes on the Joule page, and Joule on the roadmap** (4 December 2026). The sketch `static/assistant-business-flow.svg` (and its portrait version) is redrawn as two routes from one question: live questions to SAP through a Joule agent (A2A or SAP's MCP gateway; SAP's and Microsoft's route, not Krusgraph's) and analysis on SAP data in OneLake, checked by Krusgraph. The section is renamed "Two routes from one question". "Intent-driven design" gains, under On the roadmap, "Joule as the first step: planned": Joule names the process, the integration candidates and their schemas, and Krusgraph plans the lakehouse from them. Not built, not tried, no date.
- Round DOC-BIZ: **the business flow on "Business value"** (4 December 2026, `/docs/why/business-value`, after the needs sketch). A swimlane, `static/business-flow.svg` with a portrait version: need, requirement, check against the data, decision, build, answers and watch, in three lanes (the business, Krusgraph on OneLake, Microsoft Fabric), with a worked margin example and what the business has after each step. Each step's status is in the text under it. The Fabric icons it uses are listed in `THIRD_PARTY_NOTICES.md`. With DOC-CJBIZ: the same flow through an assistant on "Copilot Studio, Joule and Krusgraph", `static/assistant-business-flow.svg` with a portrait version, four lanes (the business, the assistant, Krusgraph on OneLake, Microsoft Fabric), the gap from Microsoft Learn drawn as a dashed line.
- Round DOC-ID: **a docs page, "Intent-driven design"** (4 December 2026, `/docs/concepts/intent-driven-design`, under How it works after Monitor ERP and Krusgraph). From a KPI request in plain words to what the end user needs: the request matched to data by `requirements_draft`, what is missing named, the plan checked and the items built with each request's id; a worked example on the synthetic SAP demo. Connecting to source systems (Krusgraph Connect) is marked planned, on the roadmap, with no date. A sketch, `static/intent-flow.svg` with a portrait version. `tests/test_ds1_docs_structure.py` and `tests/test_n86b_concepts.py` list the page.
- Round DOC-UC: **a docs page, "Business value"** (with DOC-NEEDS: at the top, `static/needs-hourglass.svg`, the business's needs above a thin layer of Krusgraph working directly on OneLake, the source systems below, each need with its status; Microsoft's Fabric icons, used as Microsoft permits in architecture diagrams and documentation, the other icons our own) (4 December 2026, `/docs/why/business-value`, under Why after Why choose Krusgraph). Laid out as Microsoft's Architecture Center lays out a reference architecture: architecture, dataflow, components, scenario details, potential use cases, considerations and status. What a CFO, CIO or CEO gets: a number that can be traced to a rule, a count and a person's yes; no saving or speed is claimed. Two sketches: `static/value-flow.svg` (from a business question to a number you can defend) and `static/fabric-items.svg` (what Krusgraph builds in Fabric, each item's status from `tool_status.py`, and the three gaps it fills), each with a portrait version. `tests/test_ds1_docs_structure.py` lists the page.
- Round DOC-MK3: **the gap Krusgraph fills, and a flow sketch for Measure Killer** (3 December 2026). A section "The gap Krusgraph fills" on "Measure Killer and Krusgraph", "Business Process Solutions and Krusgraph" and "Monitor ERP and Krusgraph": the step from landed tables to a model (keys and links worked out and counted on the rows) that the other tools leave to a person, and what using both gives, at outcome level, with what is not yet tried. A flow sketch on the Measure Killer page, "Before the model and after it" (`static/build-audit-flow.svg`, portrait `static/build-audit-flow-portrait.svg`), in the look of the Monitor sketch. `tests/test_doc_mk_measure_killer_page.py`; the section-order tests of the three pages list the new section.
- Round DOC-MON2: **the Monitor ERP film on its docs page** (3 December 2026). "Monitor ERP and Krusgraph" (a little over a minute, drawn screens, AI-generated voice, no logos) plays under the opening of the page "Monitor ERP and Krusgraph", before the flow sketch, with a poster, English captions offered, an MP4 link as the fallback and a note: illustrations, made with AI, no data from Monitor ERP or any customer, not affiliated with Monitor ERP System AB or Microsoft. `tests/test_mon_film.py` pins the place, the player and the file sizes.
- Round DOC-MON: **a docs page, "Monitor ERP and Krusgraph"** (3 December 2026, `/docs/concepts/monitor-erp-and-krusgraph`, under How it works after Business Process Solutions and Krusgraph, in the docs menu and the sitemap, with a Markdown twin). For a company that runs Monitor ERP and wants its data in Microsoft Fabric: what Krusgraph does at outcome level, both forms and Connect; Monitor ERP described only as a Swedish ERP system for manufacturing companies by Monitor ERP System AB (its site could not be read from the round, and the integrations page is said to be not verified); the three routes into Fabric with their state (the API notebook and the Copy job designed, not built; the file-export load notebook built, not run in Fabric; nothing built for Monitor specifically); what Krusgraph does on the landed tables, that there is no Monitor pack and the three sources one would be built from; where the rows stay; the open vendor questions as questions to Monitor ERP System AB; the status; the independence and trademark lines. A flow sketch (`static/erp-flow.svg`, portrait `static/erp-flow-portrait.svg`) under the opening, in the look of the Business Process Solutions sketch. Sources: `docs/NORDIC-PACK.md`, `docs/CONNECT-DESIGN.md`, these docs and the trust page. `tests/test_doc_mon_monitor_erp_page.py`; `tests/test_ds1_docs_structure.py` lists the page.
- Round DOC-BPS6: **a sketch of how Business Process Solutions and Krusgraph fit, on the Business Process Solutions page** (3 December 2026). Under "How they could fit together", a left-to-right flow (`static/bps-flow.svg`, portrait `static/bps-flow-portrait.svg`) with a caption and the five steps in words: SAP systems as the source; Business Process Solutions in Fabric, as Microsoft Learn describes it (extraction and transformation into bronze, silver and gold layers in OneLake; data models, and for its standard areas semantic models and Power BI reports); the tables it lands; Krusgraph reading them with the user's own permissions, keys and links by rule, counted on the rows, a dry run and a yes; and what Krusgraph builds for what you add beyond the standard areas. The status in the line styles of the Copilot Studio sketches: not yet run on Business Process Solutions output, the SAP pack tested on synthetic SAP-shaped data. No logos, no table or column names. `tests/test_bps_docs_page.py` pins the place, the steps and the files.
- Round DOC-CJ: **a docs page, "Copilot Studio, Joule and Krusgraph"** (3 December 2026, `/docs/get-started/copilot-studio-joule-and-krusgraph`, under Get started after Connect, in the docs menu and the sitemap; Connect links to it). The page follows the route the founder set out: Joule and Microsoft 365 Copilot talk to each other, an agent built in Copilot Studio connects to the Krusgraph MCP server (the bridge), and Krusgraph works in Microsoft Fabric. A table gives each step its status: the Joule and Copilot integration is available (Microsoft Learn); agents built in Copilot Studio aren't routed through it (the gap, quoted from Learn); A2A on the SAP side is being tested with selected customers according to a Microsoft page in German, not confirmed; Copilot Studio supports remote MCP servers (Streamable transport, OAuth 2.0 per user, tools and resources, generative orchestration on; Learn) but has not been tried with Krusgraph; what Joule reads on the SAP side is SAP's description, not verified by us. The page says plainly "Not yet tried end to end" (no "planned setup" label, the founder's change of 3 December 2026), and Learn's known MCP issues (reference-type inputs, fields with several types, enums, long results) are listed as what the test will check. What Krusgraph does over MCP is stated at outcome level (keys and links by rule, counted on the rows, notebooks and a pipeline after a dry run and a yes). A sketch of the route (`static/cj-route.svg`, and `static/cj-route-portrait.svg` on a narrow screen) sits above the table, with the same content in words. A second sketch, "One request, end to end" (`static/cj-request.svg`, portrait `static/cj-request-portrait.svg`), sits under "Copilot Studio and the Krusgraph MCP server" with a caption and the six steps in words: the user asks, the hop to a Copilot Studio agent (not confirmed for this route), the MCP call with the user's own sign-in (not yet tried with Krusgraph), plan, check and dry run with the user's own Fabric permissions, the items created only after a yes (nothing deleted), and the answer back the same way. The film "Copilot Studio, Joule and Krusgraph" (about 105 seconds, drawn screens, AI-generated voice, made with AI, synthetic data; `static/media/krusgraph-cj-route.mp4`, 6.7 MB, faststart, with a webp poster and WebVTT captions, `preload="none"`) plays under the opening, before the first section, with the note that the screens are drawn and Krusgraph is independent. A new section, "Sign-in and permissions", before Status: a third sketch, "Who signs in, and what each layer controls" (`static/cj-layers.svg`, portrait `static/cj-layers-portrait.svg`), with the nine layers in words and a table under it (layer, who controls it, what it decides, source): Entra sign-in and Conditional Access (Learn; with Krusgraph not tested yet), the agent author's OAuth 2.0 choice in Copilot Studio, Power Platform data policies over the connector (Learn), delegated permissions only, Fabric workspace roles, consent for creating, the dry run and the user's yes, masked personal-data columns in sample rows, and what the Krusgraph server keeps (the trust page). Status, the independence line and trademark lines close the page. No SAP page was read, so the page states nothing SAP documents. `tests/test_doc_cj_copilot_studio_joule_page.py` pins the place, the sections, the sources, the quotes, the status lines, the permissions sketch and table and the wording rules; `tests/test_doc_cj_film.py` pins the film, its player and its files; `tests/test_n157_overview_film.py` lists the film's files; `tests/test_ds1_docs_structure.py` lists the Get started pages.
- Round DOC-MK2: **the Measure Killer film on its docs page** (3 December 2026). "Measure Killer and Krusgraph" (about 140 seconds, drawn screens, AI-generated voice) plays under the opening of the page "Measure Killer and Krusgraph", with a poster, English captions offered, an MP4 link as the fallback and a note: illustrations, made with AI, synthetic data, not affiliated with Brunner BI or Microsoft. `tests/test_mk_film.py` pins the place, the player and the file sizes.
- Round DOC-BPS5: **the Business Process Solutions offer in its own box** (3 December 2026). On the Business Process Solutions and Krusgraph page the offer now stands in a box right under the opening, labelled "Limited-time offer", with the headline "Already using Business Process Solutions? Use Krusgraph for Fabric free for your first 90 days." and the mail link as a button; the terms are unchanged. `tests/test_bps_docs_page.py` pins the box and its place.
- Round DOC-BPS3: **film A, "Business Process Solutions explained", on the Business Process Solutions page** (3 December 2026). The founder asked for the film about Business Process Solutions under the offer instead of the two workload films, which stay on the Krusgraph for Fabric pages. About three minutes, described from Microsoft Learn with drawn screens tagged as illustrations, AI voice, captions burned in and offered as WebVTT, `preload="none"`. `tests/test_bps_film_a.py` pins the place, the player and the files.
- Round DOC-BPS4: **the Business Process Solutions offer says 90 days** (3 December 2026). The limited-time workload offer on the Business Process Solutions and Krusgraph page now reads "free for your first 90 days" instead of three months; nothing else changes.
- Round DOC-BPS2: **a limited-time offer for users of Business Process Solutions** (3 December 2026). The Business Process Solutions and Krusgraph page now says, under its opening: organisations that already use Business Process Solutions get their first three months of Krusgraph for Fabric, the workload, free by emailing the contact address; the three months start when the workload runs in their tenant, and what applies after the three months is agreed with them before they end. No price, discount or later terms are stated. The two workload films play under the offer. A test in `tests/test_bps_docs_page.py` pins the sentences and the films.
- Round DOC-MK: **a docs page, "Measure Killer and Krusgraph"** (3 December 2026, `/docs/build-from-a-plan/measure-killer-and-krusgraph`, last under Build, in the docs menu and the sitemap). What Measure Killer is (a Power BI tool by Brunner BI, described from the maker's public pages as of 30 November 2026, with links), what Krusgraph does, how they fit (build and check with Krusgraph, then clean up and audit with Measure Killer), the overlap at the semantic model's lineage, that the tools are not integrated today, two ideas named as ideas only, the status, and the independence and trademark lines. Outcome level: no column names, no prices. `tests/test_doc_mk_measure_killer_page.py`; `tests/test_site.py` lets the independence line ("not affiliated with, endorsed by or sponsored by") through its word check.
- Round DOC-BPS: **a docs page, "Business Process Solutions and Krusgraph"** (3 December 2026, `/docs/concepts/business-process-solutions-and-krusgraph`, under How it works after SAP on Fabric, in the docs menu and the sitemap). It opens for someone using Business Process Solutions in Microsoft Fabric who wants to go further, names both forms (the Krusgraph MCP server and Krusgraph for Fabric) and links to Connect. Then: what Microsoft's Business Process Solutions is, described from Microsoft Learn with links; what Krusgraph does on SAP tables in Fabric; how the two could fit together, with the overlap stated (semantic model, report, data agent: for the standard areas, start with what Business Process Solutions ships); the status in plain words (not yet run on Business Process Solutions output, the SAP pack tested on synthetic SAP-shaped data, a test planned, Krusgraph for Fabric in public preview); and the independence and trademark lines. SAP on Fabric links to it. Outcome level: no table or column names. `tests/test_bps_docs_page.py` pins the order, the Learn sources, the status lines and the wording rules.
- Round MLC2: **one customer across your systems, built from the links you accepted** (2 December 2026, backlog B-30, `docs/MULTI-SYSTEM-DEMO.md`, `docs/SMOOTH/MULTI-SOURCE-WORKLOAD.md`). After you accept links between systems, Create builds what the dry run showed: the gold notebook (Gold views or the Pipeline) builds `xref_customer`, `dim_customer` with `source_system` and a stable `customer_key`, and each system's order headers and lines re-keyed to it, then checks them (a source customer with two keys, a key that is two rows, a key that did not settle, or an order table with another number of rows than its source fails the run); the semantic model on gold relates each re-keyed order table to `dim_customer` only; the ontology binds Customer to `dim_customer` and each order table to its re-keyed gold table. A row that matches several rows is never joined, and the dry run and the notebook say so; links not accepted stay apart; survivorship (first system in schema order) is named in the dry run. `verify_build` reads the built gold back on the SQL endpoint and compares it with the dry run. The editor says each system by its name ("Customer across Dynamics 365, Salesforce, Infor M3 and Oracle E-Business Suite"), and the Check and Decide lines are at outcome level. Accepting nothing builds each system apart, exactly as before. Measured on the four-system fixture, built on SQLite: one key per accepted group (99 keys for 88 companies), no key holds two companies, every order and order line once with one key, totals per customer equal to the source orders. Not run in Fabric. Tests: `tests/test_mlc2_shared_customer.py`, `mlc2SystemNames.test.tsx`.
- Round DV1: **the films that suit the website, in the docs** (2 December 2026). A new docs page, Videos (`/docs/get-started/videos`, in the sitemap with the other docs pages): the six tutorials on Krusgraph in Claude and the first two films on Krusgraph for Fabric as players, each with its length, its WebVTT captions file and a transcript read from the track; the docs explainers listed with the page each plays on; the four published parts of "Fabric explained" as plain links to YouTube (no embed: the pages' CSP is `default-src 'self'` and the privacy text says they load nothing from elsewhere). The first tutorial is also on Connect, the doubled-total tutorial on "Why is my Power BI total doubled?" and the two Fabric films on "What the Krusgraph Model item does". DW1's player pattern (controls, playsinline, no autoplay, `preload="none"`, poster, captions offered, download fallback, the note as a figcaption) under its own class `dv-film`. Eight 16:9 films in `static/media` (3.0 to 3.4 MB each, faststart, about 26 MB together) with webp posters and WebVTT tracks. Workload films 3 to 6 wait for the workload registration (WT1-3). `pages.GUIDE_FILMS`, `tests/test_dv1_docs_videos.py`, `tests/test_dv1_videos_browser.py`.
- Round MLC: **the links between your systems, found and counted, and a four-system demo** (2 December 2026, backlog B-30, `docs/MULTI-SYSTEM-DEMO.md`, `docs/SMOOTH/MULTI-SOURCE-WORKLOAD.md`). If a link is in the rows, by a shared key or identifier, the check finds it and counts it; weaker matches go to you for review. On a plan of several schemas, Check also counts the candidate links between the systems' customer masters (`fabric_backend/cross_match.py`: rules M0 declared, M1 same identifier, M2 key-shaped, and M5 same name and M6 same domain for review), one statement each on the one connection, with the overlap both ways and the one-to-one, many-to-one, one-to-many and many-to-many pairs; Accept is offered only at 95 % or more (the API refuses any other), names and domains are review items, and a shared Customer exists only after Accept; the dry run then shows the conformed gold (`xref_customer`, `dim_customer` with `source_system`, re-keyed order headers), the model's tables and the ontology's entity type, from the accepted links only. Create still builds each system apart (MLC2). A synthetic company in four systems (Dynamics 365, Salesforce, Infor M3, Oracle E-Business Suite; `fabric_backend/multi_system_demo.py`), created on request as a notebook Krusgraph never runs (`POST /workload/v1/multi-demo`), with the ground truth in `tests/fixtures/multi_system.py`: 71 of 71 key-linked true pairs found, 0 false pairs offered for Accept. Microsoft Dynamics 365, Dataverse, Salesforce, Infor M3 and Oracle E-Business Suite are trademarks of their owners; Krusgraph is independent. Not run in Fabric. Tests: `tests/test_mlc_cross_match.py`, `tests/test_mlc_workload_match.py`, `mlcMatch.test.tsx`.
- Round IR1: **the item is shown as "Krusgraph"** (2 December 2026), as in the films. Display strings only: the item's display name and plural (`translations.json`: "Krusgraph", "Krusgraph items"), the editor's words, the Hub texts and images, the site and the docs ("Krusgraph Model item" becomes "Krusgraph item"). The workload name `Krusgraph.Modeler` (`Org.Krusgraph` in development), the item type `<workload>.Model`, the editor path and the stored JSON keep their names, so items already created keep opening; the docs page keeps its address. Takes effect in Fabric with the next upload of the workload package. `tests/test_ir1_display_name.py`.
- Round CG1: **"Connect an app or agent" at `/mcp/connect`, and `INSTALL.md`** (2 December 2026, the founder's request, modelled on ElevenLabs' connect guide). A browser opening `/mcp/connect` (GET or HEAD, Accept text/html, no Authorization header) while client registration is on gets a guide: the clients on the left (Claude, Claude Code, Cursor, VS Code, Lovable, other MCP clients), three steps on the right (add it, sign in with Microsoft with no key to copy, type Start Krusgraph), copy buttons, chips for what you get from the real tools. Every other request to the address is the MCP endpoint as before; with registration off it stays a 404. `INSTALL.md` at the root is generated from the same source (`python -m fabric_backend.connect_guide --write`), with the line for coding agents. `fabric_backend/connect_guide.py`, `tests/test_cg1_connect_guide.py`, `tests/cg1_connect_browser.js`.
- Round MLB1: **several lakehouses in the Model editor, the dry run only** (2 December 2026, backlog B-29 part 1, `docs/SMOOTH/MULTI-SOURCE-WORKLOAD.md`). Choose a source gets Add a lakehouse: Fabric's picker with several items and any workspace the person can read. Each added lakehouse is a row with its schemas as checkboxes and Remove; one without schemas shows why and offers nothing. With two or more, Find keys waits, one line names where they meet (Change, or a new lakehouse) and Dry run the shortcuts asks the new read-only `POST /workload/v1/shortcuts/plan`: one schema shortcut per ticked schema into one schema-enabled product lakehouse, named `<lakehouse>_<schema>`, clashes named and never renamed, identical ones reused, at most 10; the scope `OneLake.ReadWrite.All` (missing), conflict policy Abort, nothing deleted, up to a minute before they appear, and the Direct Lake identity. No shortcut is created (round MLB2), and no plan across lakehouses is made before the shortcuts exist. `source.json` gains optional `sources` and `product`; an item with one lakehouse is saved exactly as before.
- Round MLA: **several schemas of one lakehouse in the Model editor** (2 December 2026, backlog B-28, `docs/SMOOTH/MULTI-SOURCE-WORKLOAD.md`). Choose a source lists the schemas as checkboxes instead of radios; the ticked ones are one plan, sent as `sap+crm` (the engine has planned that since SM5). The preselection is as before (the only schema with tables), at most 10 can be ticked, two or more show "2 schemas, 38 tables, one plan.", a Krusgraph output schema ticked with a source schema asks one line, and Find keys waits with a plain line while none is ticked (SC1). `source.json` keeps `schema` and gains `schemas` (two or more; one schema is saved exactly as before; no version bump; SC1's `withSchema` reads both, so a recovered draft and a migrated item agree). The API takes up to 10 schema names (letters, digits, `_`) joined by `+`; default item names join them with `_` (`silver_sap_crm`, never `+`). The name rules and the row rule R6 link only inside one schema (two `CustomerId` columns no longer ask which schema's `Customer` they mean); a link a person adds across schemas waits in Decide and is built only once Check against the rows passed. What is built over a combined plan names each table `<schema>_<table>` (`multi_schema.flat`): two schemas' `Customer` tables become `web_Customer` and `store_Customer` in silver, gold, the model, the ontology and the agent, and every source table is still read in its own schema (the silver notebook's `SOURCE_NAMES`, the model's and the ontology's `schemaName`, the agent's examples, GraphQL's `sourceObject`). One schema is planned and built as before; the goldens are unchanged. Tests: `tests/test_mla_workload_schemas.py` with the new fixture `tests/fixtures/same_name_schemas.py`, `mlaSchemas.test.tsx`.
- Round SW5: **switch a schedule off, and back on (`sweep_apply`)** (1 December 2026). A new tool behind its own operator setting `KRUSGRAPH_SWEEP_APPLY=1` (off by default, separate from `KRUSGRAPH_SWEEP`, outside the default listing, left out with `KRUSGRAPH_READ_ONLY=1`; listing caps unchanged). It switches off a pipeline's or a notebook's schedule (R3) or a semantic model's scheduled refresh (R2) that `cost_sweep` found: a dry run reads each schedule and gives the exact request and a confirm code per item; `dry_run=false` changes only the items whose code is in `confirmed`, sends `enabled: false` and nothing else, reads the schedule back and answers a receipt row (what, when, by whom from the token's name claim, the previous schedule as returned, how to undo). `switch_on` takes the receipt back and restores the previous schedule exactly, after its own dry run and yes. `cost_sweep`'s R3 and R2 findings carry the `switch_off` ids. Every write needs a permission the hosted app does not have (`DataPipeline.Execute.All`, `Item.Execute.All`, `Dataset.ReadWrite.All`): the tool answers `kind: consent` naming it, and none was added. Never a delete. Unit-tested with the calls faked; not run against Fabric. `fabric_backend/sweep_apply.py`, `tests/test_sw5_sweep_apply.py`, `docs/COST-SWEEP.md`.
- Round SC1: **the Model editor sends the schema it shows, and two stale lines** (1 December 2026). Seen live: after "Recovered changes … that were not saved in Fabric yet" the Schema radio group showed a schema, yet Find keys and relationships answered "'schema' is required". A draft recovered from the browser was not read through `migrate`, so its source could have no schema while the radio group showed the editor's own fallback; the editor kept the schema twice. Now the recovered draft gets the rule every definition from Fabric gets (no schema reads as dbo), the radio group shows the source's schema (the one the requests send), and Find keys waits with one plain line while there is none. The recovery note says "were saved in Fabric at …" once the save is confirmed (it stayed "being saved now"). Change's "Built on" for the semantic model now follows the dry run's diagram (the gold views when the build has the gold views or the pipeline, `workload_api.model_on_gold`), not the silver tick. README and `docs/START-KRUSGRAPH.md` give Claude's current path "+ → Plugins → Add → Add custom connector". `sc1SchemaRecovery.test.tsx`, `sc1BuiltOn.test.tsx`.
- Round SW4: **`cost_sweep` over a workspace as one ranked list** (1 December 2026). Without a source, the workspace pass now also reads who queries each lakehouse's and warehouse's SQL endpoint (R1, at most 5 endpoints, two statements each, plus the health table for C1; the statements are counted at the top of the answer) and checks R1's last condition: when an API for GraphQL, a semantic model or a data agent in the workspace names the endpoint, the finding names it and drops from class A to B. New rules as the SW1 design defines them: R4 (an eventhouse nothing in the workspace reads or writes, an indication), R5 (hours with no run, refresh or SQL statement on every day of at least 14 days, 4 in a row at least; hours, never an amount; whether the capacity is on around the clock is not read), R6 (a default semantic model: check its sync setting, last) and R7's second branch (two items of one type with the same definition). Every finding has one shape (rank, class, basis, condition, evidence, frees, load, says, next step, cannot see) and the list is ranked by evidence class, then by the load counted. With the switch on, the next steps after a Create offer it under More. Still read-only, per workspace, no admin role, no Azure permission, no money, no change, behind `KRUSGRAPH_SWEEP=1` and outside the default listing of 16 tools. Unit tests on synthetic reads; not run against Fabric. New page `docs/COST-SWEEP.md`.
- Round SW3: **what runs in a workspace for no use (`cost_sweep` without a source, Krusgraph Sweep's second piece)** (1 December 2026). REST reads only, as the signed-in user, no SQL statement: the schedules and latest runs of pipelines and notebooks, the refresh schedules and history of semantic models, and getDefinition of the items that can name a lakehouse or bind a model. Rules R3 (an enabled schedule whose item writes only to lakehouses nothing else in the workspace names, or only unused models do), R2 (a model refreshed with no report or data agent bound to it, class C, or named in an unused-objects list with the new kind `model`, class B) and R7 (names like test, tmp, copy, _old, (1), without a schedule); tips C2 (runs that fill the interval), C3 (failed runs, capacity limits counted apart) and C7 (hours with no run on every day of at least 14). With a lakehouse as the source, C1 from its krusgraph.health table (fewer than 1 check run in 4 found new source data; two more statements). Evidence, run and refresh minutes, "cannot see", what was not read or not checked; no money, no change, nothing deleted. Still behind `KRUSGRAPH_SWEEP=1`, never in the default listing. Unit tests on synthetic reads; not run against Fabric. `docs/CAPACITY-COST.md`, "What runs in a workspace for no use".
- Round SW2: **who reads a SQL endpoint (`cost_sweep`, Krusgraph Sweep's first piece)** (1 December 2026). Two read-only statements on `queryinsights.exec_requests_history` for one lakehouse SQL analytics endpoint or warehouse, over 1 to 30 days: per login and program, statements, CPU and elapsed seconds per day, first and last seen, hours and weekend days; rows without a login kept apart; the heaviest query shapes with literals masked; rule R1, background load with no users, by fixed thresholds, with evidence and what it cannot see. No money stated. Registered only with `KRUSGRAPH_SWEEP=1` (off by default), never in the default listing. Unit tests on synthetic rows (SQLite); not run against Fabric. `docs/CAPACITY-COST.md`, "Who reads a SQL endpoint".
- Round DMS1: **a guide to what drives a Fabric capacity's cost, and Krusgraph's SQL connections named** (1 December 2026). New `docs/CAPACITY-COST.md`: five steps for a capacity admin (cost per meter per day in Cost Management, the Capacity Metrics app by Run by, Operation and Experience with what "DMS" means, a Query Insights query by `program_name`, common causes and what to do, pause, reserve or the pay-per-use F0 in preview), from Microsoft Learn with the file named at each statement; nothing in it was measured by Krusgraph. Every connection Krusgraph opens to a SQL analytics endpoint now carries `APP=Krusgraph` (`platforms/fabric.py`, `APPLICATION_NAME`), so its statements can be told apart in `queryinsights.exec_requests_history`; unit-tested, not yet seen in a live view. Linked from the README.
- Round U2: **the Model editor's steps, foot bar and ribbon (U-02), and the review as Check and Decide (U-04)** (1 December 2026). The review is two screens, named as the chat's steps 2 and 3: **Check** is the map with Onto's totals and the row check that runs on its own after Find keys (its list has no Accept or Reject); **Decide** is the evidence (passed, failed, not checked, the proof strip, Thinker's questions) with Accept and Reject on each key and link, behind "Show the 13, one by one". Every step has one primary action, in a foot bar that sticks to the canvas with Back and one line saying what happens (full width and 44 px high on a narrow canvas): Next: Decide; **Accept all 13 that passed**, which also starts the dry run (Review the ones that failed comes first when something failed); Create 8 items. The step indicator no longer says Decide for the Change drawer (part of Dry run). The rule that found a key or link opens in a popover (tap, Enter or Space). The ribbon keeps its labels at every width: what does not fit moves, with its label, into **More** (Fluent Overflow), and the kit's ribbon buttons are subtle (Learn 3.2); Back left the ribbon. An item reopened with a review lands on Decide. Create 8 items on the shop sample is still 5 clicks (e2e flow 26b; at most 7). Tests: `u2Steps.test.tsx`, the n225 page `decide` at 375, 412 and 1280 px, the live editor axe scan with Decide (0 findings).
- Round MK2: **unused measures and columns left out of the next build, on a yes (I-47)** (1 December 2026). A list of unused objects in the lakehouse's `Files/krusgraph/unused/` (found the way CSN files are; no new tool or parameter) in a tool-neutral format (`table`, `column_or_measure`, `kind`, `source_tool`, `reason`; CSV or JSON, adapter `generic`) is read with every hosted plan. The dry runs of `create_semantic_model`, `create_views` and `create_gold_views` list each object under "Left out (proposed)" (`left_out_proposed`) as `proposed_exclusion` with its file, row and reason; it is left out only when `confirmed` carries `{"leave_out": "all"}` or its id. A key or a column a link joins on is refused: needed for a link. Measure Killer's own export format is pending: its adapter is a placeholder that recognises nothing; not tested with that tool. `fabric_backend/unused_objects.py`, `docs/MODEL-HYGIENE.md` (linked from the data architecture skill's `reference/model-hygiene.md`), `tests/test_mk2_unused_objects.py`.
- Round OS1: **Apache Ossie YAML out and in** (1 December 2026). New `fabric_backend/ossie.py` and `python -m fabric_backend.ossie export|import`: the plan as vendor-neutral Ossie YAML (version 0.3.0.dev0, a draft, at github.com/apache/ossie commit 7504e18), with keys, every column as a field, composite keys and relationships (which a Fabric semantic view cannot hold), row-count metrics, and each relationship's rule and counts as comments and under `nonportable_extensions` (`KRUSGRAPH`); and an Ossie document from another tool as declared candidates with the rule `Ossie YAML`, counted by validate_plan before anything trusts them, with what is not understood or not applied listed (BL42's and the CSN reader's pattern). `semantic_view_draft`'s Fabric flavour is now written by the same writer with Fabric's constraints; its file is unchanged (the BL64 golden file). Every export is validated against the spec's JSON schema (`tests/fixtures/ossie/`, Apache-2.0); round trips on the shop, `sap_demo`, `sap_sd` and the ERP CSV rehearsal fixture keep the same keys and relationships. No hosted tool; not tested with another Ossie tool. `docs/OSSIE.md`, `tests/test_os1_ossie.py`.
- Round AM1: **the after-mirroring path in the Model item (U-26)** (30 November 2026). The first screen offers **After mirroring: choose a mirrored database**, a source picker for mirrored databases only; the review shows what landed the tables (I-41's `landing`, shown and never applied) with the path's steps (the mirrored database, the pack by its key columns, the optional CSN file, Check, Dry run, Create), and the dry run shows the same beside its summary card. `workload/.../afterMirroring.ts`, `AfterMirroringViews.tsx`, `afterMirroring.test.tsx`; `tests/test_am1_after_mirroring.py` runs review, check, dry run and Create on the fake SAP-shaped mirror with and without the client column. The phone-page fixtures in `tests/fixtures/n225/` carry the new styles. Not run in Fabric.
- Round SK3: **the data architecture skill measured as far as it can be offline, its weakest references mended, and a model hygiene reference** (30 November 2026). `examples/agent_benchmark/` has two more arms on the same 30 questions: S, the schema plus the skill's `SKILL.md` and the general reference files it routes to, as text, and T, S plus Krusgraph's map, next to A (no skill); `--arms A,S,T` runs them, with the replay client offline or with a model as a local command that needs a key and is not run in CI. The new `--coverage` reads off each arm's text, by rules and without a model, which of the 43 join conditions of the gold SQL it states and which of eleven general rules (one or more per kind of trap in the questions): the map states 43 of 43 joins and the skill none, as it should; the skill as SK2 shipped it stated 4 of the 11 rules and covered 1 of 8 kinds of trap, and now states all 11, by construction. **No model was called and no accuracy was measured.** In the skill (plugin 0.2.0; `krusgraph` 0.7.1 for its copy): `grain-and-keys.md` gains a table without a key, same-named columns, rows that are no longer live and more key traps; `doubled-totals.md` a chain of joins hop by hop, two paths to one table, counts and averages, amounts that are not stored, and balances; `semantic-models.md` is rewritten with filter direction and a Direct Lake section, replacing two sentences that were too absolute or wrong, and cites its sources as not opened; `counting.md` replaces a two-argument `LTRIM` that is not portable to Spark SQL and adds two counts; every SAP, Salesforce, Dynamics 365 and Younium detail in the general files now names the system file and trap or table that carries its source. New `reference/model-hygiene.md`: unused measures and columns, model size, and when to clean a Power BI model before or after building from a plan; it names Measure Killer once, neutrally, as one third-party tool, with no partnership or endorsement. Nothing is published. `tests/test_sk3_skill_benchmark.py` (no network).
- Round LS1: **lakehouses without schemas, read, planned and built from like those with schemas** (30 November 2026). A lakehouse created without schemas keeps its tables directly under `Tables/`; Fabric's REST answer has no `defaultSchema`, which `resolve_source` already read. Three places still went wrong there: the ontology's Direct Lake on OneLake partitions said `schemaName: dbo` (a wrong address; now omitted, and the bindings name the bare table), Start Krusgraph's dry run offered `create_pipeline` first, which answers `unsupported` without schemas (now the silver notebook takes its place, with one sentence why, XA1 of the 13 November findings), and the workload build's semantic model and report failed with the gold views' refusal (now the model reads the source tables and says why in `gold_left_out`). The plan, the counts, the rows and the other drafts were already right and are now tested side by side on a new fixture, the synthetic shop in a lakehouse without schemas and its twin with schemas (`tests/fixtures/shop_flat_lakehouse.py`, `tests/test_ls1_schemaless_lakehouse.py`). `docs/LAKEHOUSE-SCHEMAS.md` lists the sources and what is not verified against a live tenant.
- Round NR1: **a rehearsal kit for a one-day pilot on CSV exports** (30 November 2026, backlog I-02). Synthetic exports shaped like a Swedish manufacturing ERP's sales exports (`tests/fixtures/erp_csv_rehearsal/`: `;`, decimal commas, windows-1252 and UTF-8 with a byte order mark, an .xlsx, four planted traps), the load notebook generated from them, and `docs/PILOT-REHEARSAL.md` for the live run. The load notebook (`connect_files.py`) reads windows-1252 on Spark 4 (as ISO-8859-1, the 32 differing characters put right), gets `ENCODING = "auto"` as its default, names the separator a wrongly split file's header holds, and can be written from the export files (`python -m fabric_backend.connect_files FOLDER`). K2 no longer takes `ordernr` as the key of a line table such as `orderrader` that has a line number; K5 makes it (ordernr, radnr) and R2 links it to `orderhuvud`. Verified offline (local PySpark, the hosted tools over SQLite); not run in Fabric.
- Round A11Y1: **axe-core on every site page and the editor's pages in CI** (30 November 2026, backlog X-12). `tests/test_a11y1_axe.py` runs axe-core 4.14.0 (pinned in `tests/fixtures/a11y1_axe/`, read from disk) with the WCAG 2.0 and 2.1 A and AA rules on the 84 sitemap pages and the sample check, and on the editor's fixture pages (`tests/fixtures/n198/`, `n225/`), at 375 and 1280 px, light and dark, and on the live editor in the W13 harness when the workload's packages are installed. Fixed: the brand link's and the map's names hold the words they show (WCAG 2.5.3), the Data product page's Refresh name and its state colours in a dark browser inside Fabric's light theme. Open: the dry run's data flow boxes (left to U1). /trust has an Accessibility row in Standards that says what was checked and makes no claim; the findings are in `docs/ACCESSIBILITY.md`.
- Round AM1: **after-landing detection (I-41)** (30 November 2026). `fabric_backend/landing.py` reads the source item's type and the table and column names, nothing else, and names what landed the tables: a mirrored database, SAP tables with or without MANDT (CDS views are never called "without MANDT"), an SAP Datasphere replication flow (its three change columns), a content package's tables (business names over SAP field names; without a modelling word it is reported as ambiguous with renamed extracts), Business Central (bc2adls, the per-company SQL tables, or Business Central's Fabric mirroring) and Dataverse (Link to Microsoft Fabric, or the Web API). It says which pack fits and whether it is the one the plan reads, and which metadata file is optional (CSN, Dataverse `$metadata`, open mirroring's `_metadata.json`). `plan_backend` and the Model item's review and check show it as `landing`, a hint with `applied: false`; the plan is the same without it, and no tool or tool description was added or lengthened. Ten synthetic shapes in `tests/fixtures/landing/shapes.json`, `tests/test_am1_landing.py`. The Tables folder layout of a real mirror stays Unverified (I-25); nothing was run against a real mirror or landing.
- Round U1: **the Model editor's dry run as summary cards, with a Change drawer and the suggested set** (30 November 2026, backlog U-01, `docs/WORKLOAD-UX-DESIGN.md` 4.4 and 10 A). Next on the review goes straight to the dry run. One summary card says how many outputs, the data product, whether it is the suggested set and what is left out, with **Change**, which opens what was the page "Choose what to build" in a drawer (Dry run again; Escape gives the focus back to Change). Each output is a card with its icon, its state in a word (Would be created, Would be updated, Create will ask, Refused), its name and one sentence from the dry run's own counts (`outputSummary.ts`); the full card is behind Show details and opens by itself when the card needs you. A new item starts with `stepWords.SUGGESTED_SET`, every output but the App (Gustav's decision, one list to change); the chat keeps its three. The primary says "Create 8 items". A next step's Dry run goes straight to its dry run. Verified with vitest, the n225 pages (a new `dry-run` page at 375, 412 and 1280 px) and the editor's e2e on the doubles: flow 26b reaches Create 8 items in 5 clicks on the shop sample (it fails above 7).
- Round MB1: **an agent benchmark harness, with and without Krusgraph's map, offline** (29 November 2026). `examples/agent_benchmark/` asks an AI agent whose one tool runs SQL on a local SQLite copy of the synthetic shop (and `seed.AMOUNT_DEMO` as schema `amount_demo`) 30 business questions with gold answers from gold SQL (`questions.json`; 13 built around a trap query that doubles a total, follows the wrong address or counts lines), in three arms: A the schema only, B plus Krusgraph's checked plan rendered by the engine (grain, relationships with rules and counts, join paths, the amounts a join repeats, the order amount, same-named columns; no row counts), C plus the semantic model draft's relationships and measures. It scores answers with a numeric tolerance and counts tool calls, SQL errors, turns, tokens and wall time per model and arm over repeats, with a pluggable client (the Claude Messages API, or a replay for tests and `--model replay-gold`), `--estimate` for the cost of a full run, and a results JSON and markdown report. Not run against a model yet; the README gives the design, the threats to validity and what may be claimed afterwards. `tests/test_mb1_agent_benchmark.py` (no network).
- Round SK2: **the data architecture skill, v1** (29 November 2026). A new Agent Skill, `krusgraph-data-architecture`, as SK1's design (krusgraph-business PR #92) set out for version 1: knowledge only, no scripts, no engine change, nothing published. `SKILL.md` gives the rule that a link from the skill is a candidate to count, the working order (grain, key, link, amounts, then sum), which statement wins, and one row per system file; six hand-written reference files cover grain and keys, totals that double, star schema, medallion layers, semantic models and links between systems, and a seventh the four counts as SQL. Nine system files are generated from `fabric_backend/packs/` by the new `python -m fabric_backend.skill_reference --write` (148 tables, 404 relationships, 82 traps, each in exactly one file, with its sources and whether each was opened), each opening with "Status: proposed." from its pack's manifest and the count of links checked on a real system (0). The skill is its own plugin without an MCP server (`plugin/krusgraph-data-architecture/`) and a generated copy in `plugin/krusgraph` (now 0.7.0, its description and `fabric-graph-backend`'s naming the boundary), and the new `.claude-plugin/marketplace.json` lists both plugins; `claude plugin validate --strict` passes for all three. `docs/DATA-ARCHITECTURE-SKILL.md` covers installing in Claude Code, claude.ai and the Claude API, checked against Anthropic's pages of 29 November 2026 (they disagree on whether the Free plan has custom skills; both are quoted). `tests/test_sk2_data_architecture_skill.py`.
- Round GQ1: **"Why a graph, and why GraphQL", the third film on the graph theory page** (29 November 2026). The approved 16:9 master (55 s, AI voice and music, captions burned in, a footnote citing Brito, Mombach & Valente, SANER 2019) is copied unchanged as `static/media/krusgraph-docs-why-a-graph.mp4` (4.7 MB, faststart) with a webp poster converted from the PNG poster and a WebVTT track converted from the SRT, in DW1's player pattern (`pages.DOCS_FILMS`, the figure `docs-film-why-a-graph` in `page_templates/DOCS.md`), under its own heading after "Under the hood: the algorithms" on "How Krusgraph uses graph theory": REST call after call against one nested GraphQL query, why Fabric's API for GraphQL needs its relationships, and Krusgraph inferring and counting them before writing the definition. No third party's name in a file name. Tests: the new `tests/test_gq1_why_a_graph_film.py`, the film lists in `tests/test_dw1_docs_films.py` (up to 16 cues).
- Round PB1: **three newer explainer films, each a docs page's second film** (29 November 2026). The approved 16:9 masters (54 to 55 s, AI voice and music, captions burned in) are copied unchanged as `static/media/krusgraph-docs-<slug>.mp4` (3.5 to 4.7 MB, faststart) with a webp poster converted from each PNG poster and a WebVTT track converted from each SRT, in DW1's player pattern (`pages.DOCS_FILMS`, the figures `docs-film-<slug>` in `page_templates/DOCS.md`): "From business to builder" (keys, joins and doubled totals for someone who knows the business but not SQL) after the text of "The short version"; "The API from any MCP client" (create_backend, describe_backend and query_graphql; the film shows Grok as the client and says Grok has not been tried yet) after the text of "Use with Lovable", whose text is about an MCP client creating the API for GraphQL; and "Under the hood: a call from Claude" (sign-in, token exchange, tool call, cards, dry run) at the end of the Answers page "What is an MCP server for Microsoft Fabric?". No third party's name in a file name: the Claude film is `krusgraph-docs-under-the-hood.*`. Tests: the new `tests/test_pb1_new_docs_films.py`, the film lists in `tests/test_dw1_docs_films.py`.
- Round DW1: **the 17 docs explainer films on their docs pages** (29 November 2026). Each approved 16:9 master (40 to 49 s, AI voice and music, captions burned in, already at the series audio standard) is copied unchanged as `static/media/krusgraph-docs-<slug>.mp4` (2.3 to 3.8 MB, faststart) with a webp poster and a WebVTT track converted from its SRT; `pages.DOCS_FILMS` and the figures `docs-film-<slug>` in `page_templates/DOCS.md` put each on its page in VS1's pattern (controls, playsinline, no autoplay, `preload="none"`, the track offered but not on by default, a download fallback, an aria-label naming the AI voice and music, the note "Made with AI. Synthetic data."): a page's first film at the top under one short line ("In 43 seconds: ..."; on the two Answers pages after the short answer), a second or third film under its own heading where the text reaches its subject: "After the build: verify" on "Review, check, then create", "Under the hood: the algorithms" on the graph theory page, "The data agent" and "Before a change: lineage and drift" on "One plan, five Fabric pieces". The pipeline is now called created live (7 November 2026, run 9de8bc49, as `docs/LIVE-TEST.md` and `tool_status` say) on "How they connect", "Where it runs" and in llms-full.txt, as the Answers facts already did (`concepts._pipeline_words`). Tests: `tests/test_dw1_docs_films.py`, the media list in `tests/test_n157_overview_film.py`.
- Round VF1: **verify_build's fixes from the live run of 29 November 2026** (29 November 2026). The card's words no longer swap a tool name for the bare word "Krusgraph" (it read "Krusgraph for this item alone reads it"; now "Check this item on its own to read it"): every tool has its own plain words in `mcp_apps_words.plain`, and sentences about a tool are rewritten whole. A notebook whose every differing line is one a version change writes (a comment, the plan id, a parameter later versions add) stays "differs" but is marked `earlier_version`, counted apart in the summary ("2 built by an earlier version") and drawn neutral on the card ("Built by an earlier version — update in place"), its differences still under Show details; a real difference beside it stays a difference. verify_build reads the definitions side by side and each once per call (the pipeline, its check notebook and the item list were read three times), with the report compared last; the 45 s budget is unchanged. `docs/LIVE-TEST.md` records the run; `tests/test_vf1_verify_fixes.py`.
- Round CN1: **/start as a step-by-step connect guide** (29 November 2026). A client picker (Claude, Cursor, VS Code; tabs that are links, the hash remembers the choice, arrow keys move between them) shows one client's numbered steps at a time, each one action with a copy button where something is pasted and a line "You should see"; the Claude tab has the founder's own screenshots (cropped, the target ringed in coral, workspace names blurred, webp under `static/start/`) and the short film "Add Krusgraph to Claude" (`static/media/krusgraph-connect-short*`, preload="none", captions offered, audio remastered to -14 LUFS / -3.5 dBTP with the video copied); Cursor and VS Code get the docs' JSON and menu names, no pictures. Then a box for the IT admin (admin consent in plain words, the permissions from `access.py`, the consent link, an e-mail with placeholders to copy) and the first-time errors as what you see and what to do. The old anchors #step-1 and #step-3 still land; the menu path in Claude is one constant (`start_guide.CLAUDE_PATH`) for /start, the docs, the home page and llms.txt. `fabric_backend/start_guide.py`, `tests/test_cn1_start_guide.py`.
- Round VS1: **the four vision films on the docs page "Vision"** (29 November 2026). /docs/why/vision opens with the line "Where Krusgraph is going, and why, in four short films; the plan in words follows them." and the section "The vision in four films": 1. Data is a business question, 2. A golden record you can prove, 3. Far more with far less, 4. Why we do this, each with one line under its heading (`pages.vision_films_html`). The three new films are the approved 16:9 masters copied unchanged (`static/media/krusgraph-vision-business.mp4`, `-less-waste.mp4`, `-purpose.mp4`, 3.4 to 4.7 MB, faststart, audio already at the series standard) with a webp poster each (a still frame with no caption on screen) and a WebVTT track converted from the SRT; film 2 reuses GR2's golden record files. Every player is in GR2's pattern (controls, playsinline, no autoplay, `preload="none"` so only the four posters load, the track offered but not on by default, a download fallback, an aria-label naming the AI voice and music, the note "A vision of where Krusgraph is going. Made with AI. Synthetic data."), one column at every width; the page's text below is unchanged. Tests: `tests/test_vs1_vision_films.py`, the media list and the docs sub-pages test in `tests/test_n157_overview_film.py`, the only-on-this-page test in `tests/test_gr2_golden_record_film.py`.
- Round GR2: **the golden record vision film on "Match records across systems"** (29 November 2026). The film (one customer in a CRM, an ERP and master data; 45 s, 16:9, synthetic example, AI voice and music, already at the series audio standard and copied unchanged) is `static/media/krusgraph-golden-record.mp4` with a webp poster (the golden record card) and a WebVTT track converted from its SRT; `pages.golden_film_html` shows it at the top of /docs/explore-and-check/match-records-across-systems in the MF2 pattern (controls, playsinline, no autoplay, `preload="none"`, the track offered but not on by default as the captions are burned in, a download fallback) under the line "Where this is heading: a golden record you can prove." and over the note "A vision of where Krusgraph is going. Made with AI. Synthetic data." The page now says the tool is not yet switched on in the hosted service and is available in a pilot on request; the setting `KRUSGRAPH_MATCH_RECORDS=1` stays in a note for operators. Tests: `tests/test_gr2_golden_record_film.py`, the media list in `tests/test_n157_overview_film.py`.
- Round SE1: **search engines and AI crawlers find krusgraph.com** (29 November 2026). `/robots.txt` lets every crawler in, AI training crawlers included (the founder's decision of 29 November 2026, replacing n212's opt-out), and names Googlebot, Bingbot, Applebot, DuckDuckBot, OAI-SearchBot, ChatGPT-User, Claude-SearchBot, Claude-User, PerplexityBot, Perplexity-User, GPTBot, ClaudeBot, Google-Extended, Applebot-Extended, CCBot and Meta-ExternalAgent in one group with the same rules as `*`; private paths stay out for every crawler (the MCP endpoints, `/oauth/`, `/consent/`, `/marketplace/`, `/workload/v1/`, `/admin/`, `/metrics`, `/check/event`, as before `/mascots` and `/example/`); it names `/llms.txt`; the sitemap's lastmod is each page's last commit (`tools/sitemap_dates.py`, `fabric_backend/sitemap_dates.json`, run by the deploy); the IndexNow key file at `/97893d19abee8602adda322a9d8f2a0d.txt` and `tools/indexnow.py`, the deploy's last, non-blocking step; `server.json` names `https://krusgraph.com/mcp/connect`, version 0.8.1 (not published; steps in `docs/INDEXING.md`); Bing Webmaster Tools' site verification (`discovery.BING_SITE_AUTH`: the home page's `msvalidate.01` meta and `/BingSiteAuth.xml`); `glama.json` at the repository root, the maintainer's claim of the Glama entry for this repository.
- Round CA1: **the demo Fabric capacity on demand, off by default** (29 November 2026). New `fabric_backend/demo_capacity.py`: with `KRUSGRAPH_DEMO_CAPACITY_ID` (the capacity's ARM id) and `KRUSGRAPH_DEMO_CAPACITY_WORKSPACES` set, a tool call on a demo workspace reads the capacity's state from Azure Resource Manager with the app's managed identity; Paused, it sends one resume for both replicas (the shared store, records of kind `democap`), waits up to 20 s inside the call's budget and otherwise answers kind `capacity_starting` with `retry_after` 60; answers without an error record the last use at most once a minute, and a create that answered `started` keeps it on for ten minutes. New `python -m fabric_backend.capacity_idle` suspends it after `KRUSGRAPH_DEMO_CAPACITY_IDLE_MINUTES` (30) of quiet, never with a create in flight or before `KRUSGRAPH_DEMO_CAPACITY_KEEP_AWAKE_UNTIL`, run every 10 minutes by a Container Apps job (`deploy/demo-capacity-job.sh`, prints the `az` commands, runs them with `--apply`); the settings are carried by a full deploy run (`OPERATOR_VALUES`). Only the configured capacity is ever called. `docs/DEMO-CAPACITY-ON-DEMAND.md`, `tests/test_ca1_capacity_on_demand.py`; not run against Azure.
- Round MF2: **the manifesto film on /docs/why** (29 November 2026). The film chosen by the founder (voice Lucy, 42 s, 16:9) is `static/media/krusgraph-why.mp4` with a webp poster (the belief line) and a WebVTT track converted from its SRT; `pages.why_film_html` shows it at the top in the ON3 pattern (controls, playsinline, no autoplay, but `preload="none"`: with "metadata" Chromium fetched about 10 s of the film before play; the track offered, not on by default, as the captions are burned in) with the note "Made with AI. Synthetic data." Its audio was remastered to the series standard (I -14 LUFS, true peak -3.4 dBTP, stereo 48 kHz AAC 192k), the video copied unchanged. Tests: `tests/test_mf1_why_page.py` (the film, poster, track, note, sizes, faststart, only on this page; still nothing without the file).
- Round BX1: **an eighth tile in the docs' "What you can build" grid: T-SQL views** (28 November 2026). `create_views`' wide views on the SQL analytics endpoint or a warehouse fill the empty slot of the two-column grid on /docs and the row in /docs.md (`fabric_backend/claims.py`); its chip, Experimental, comes from `tool_status` as the other tiles' do (no recorded creating run), and More goes to /docs/reference/tools. The gold views are not a tile of their own: `create_gold_views` writes a notebook, which the "Notebooks and a pipeline" tile covers. Test: `tests/test_n194_site.py`.
- Round AI1: **Krusgraph easier for AI assistants to read and cite** (28 November 2026). A new docs part, Answers: "Krusgraph in brief" at `/docs/facts` (thirteen facts, each with its source page; the test status, rule ranges and clients generated by the new `fabric_backend/answer_pages.py` from `tool_status` and `infer.RULES`) and four question pages under `/docs/answers/` (doubled totals, keys in a lakehouse, a Fabric IQ ontology, what an MCP server for Fabric is), each with a short answer, synthetic rows and the SQL whose numbers `tests/test_ai1_ai_readable.py` runs in SQLite, and TechArticle and FAQPage JSON-LD; every docs page now has a Markdown twin at `<path>.md`; `/llms-full.txt` adds the security policy and the blog's articles; `/llms.txt` links the facts first and names R5, K6 and R6; the home page's SoftwareApplication names itself an MCP server for Microsoft Fabric and links the code and LinkedIn.
- Round FX1: **The home page goes quiet before it fetches /check's engine ahead** (28 November 2026). The film under the headline downloads itself (2.3 MB); site.js fetched /check's engine (14 MB) six still seconds after the load event, so on a line slower than about 3 Mbit/s the two overlapped and browser tests waiting for networkidle on `/` timed out after 30 s (CI on PRs #221 and #224). The six seconds now count from when no film on the page is fetching, then wait for the browser's idle time (at most 2 s), and `prefers-reduced-data: reduce` counts as asking to save data; a pointer or focus on a link to /check still fetches at once. Reproduced with Chromium's network throttling: at 2 Mbit/s `main` never went quiet, the branch after 11.8 s with the engine fetched at 17.3 s. Test: `tests/test_fx1_home_idle.py` (with `tests/fx1_home_idle_browser.js`).
- Round GR1: **match_records, the same customer in two or three systems counted on the rows** (27 November 2026). New `fabric_backend/record_match.py`: keys normalised by the named rules N1-N4 (proposed by column name, always shown), per pair and for all sides matched, only in one side, duplicated within a side and conflicts on compare columns, with the SQL of each count, masked example keys and exact-name candidates for a person; never merges, never fuzzy-matches. Sides in two items of one workspace use three-part names over one connection; other workspaces and SQL hosts answer `cross_workspace` / `cross_source` with a OneLake shortcut hint. `sample=true` runs on `seed.RECORDS` (a synthetic CRM, ERP and MDM; `seed(records=True)` writes it). Registered only with `KRUSGRAPH_MATCH_RECORDS=1`, so the listing, counts and goldens are unchanged. Section "Match records across systems" in the docs; tests/test_gr1_record_match.py. Not run against Fabric.
- Round SC2: **the verify card as a picture, and Claude told what the card's buttons created** (27 November 2026). verify_build's card draws `kg_card.verify` (`mcp_apps_words.verify_view`, `mcp_apps_verify.py`): a pill with the overall state (all verified, a sage check; some differ, a mustard triangle; not checked, a muted dash), one row per item with an icon of its kind, its name, the state's icon and one plain line ("Matches the plan", "2 relationships differ: active and inactive swapped", "Never run — run the pipeline once, then check again"), and under a differing row's Show details the plan beside what Fabric has (a relationship drawn solid when active, dashed when inactive) with the counts as numbers. Every word comes from the answer; the text lines stay for other clients. The cards' size budget in `tests/test_n170_card_pictures.py` goes from 134,000 to 143,000 characters (the picture's script and styles are about 8.7 kB in the shared result script; the review card was 36 characters under the old budget). A card's tools/call now carries `_meta` `{"io.krusgraph/from": "card"}`; the server keeps a line for each create or check a card ran (`flow_state.card_did`, per person, in the shared store across replicas) and the next answer to a call without the mark says it once under `from_the_card` ("Since your last message, from the card: created shop_ontology_2 (ontology)."), then forgets it. Unit and browser tests on synthetic data (`tests/test_sc2_verify_card.py`); not tried in claude.ai: whether a host forwards `_meta` on a card's call is not known, and without it nothing is said.
- Round DS2: **The signature on /docs/why in Alex Brush** (29 November 2026). `static/signature-gustav.svg` is drawn again from the OFL font Alex Brush (the founder's choice) instead of Herr Von Muellerhoff: the outlines of "Gustav Kruse" as one path with fontTools, currentColor, the same widths; `static/fonts/OFL-AlexBrush.txt` and its row in `THIRD_PARTY_NOTICES.md` replace Herr Von Muellerhoff's.
- Round DS1: **The docs menu in six groups, and /docs/why laid out in sections** (27 November 2026). Why (the manifesto, Why choose Krusgraph, Vision with "Where Krusgraph is heading" as its part), Get started (with "Which Krusgraph should I use?"), How it works (with how relationships are inferred, graph theory, sources and SAP on Fabric), Check, Build, and Run and reference (Krusgraph for Fabric, Hosting and permissions, Tool reference, Support, Troubleshooting). The groups keep their addresses, so `/docs/build-from-a-plan/shared-ontology` is unchanged; the eight pages that moved answer 301 (`pages.docs_redirects`) and the renamed groups' anchors keep landing (`DOCS_ANCHOR_ALIASES`). /docs/why: the same words in six sections (the belief, the problem and its turn, five numbered cards, a pair of beliefs, the values as two sides, the close, signed with the founder's name as an SVG signature drawn from the OFL font Herr Von Muellerhoff). "How it works" opens with "The short version" (the old address answers 301). Tests: `tests/test_ds1_docs_structure.py`.
- Round MF1: **"Why Krusgraph", a short manifesto page, first in the docs** (27 November 2026). `/docs/why`, a new "##" section of `page_templates/DOCS.md` right after the overview, its address in `pages.DOCS_PATHS`; W8's eight points follow it at their old address `/docs/why-krusgraph` (menu label "Why choose Krusgraph"). The founder's text as written, the belief line large, a calm "See it" row (the guided demo, the shared-ontology page, the set-up guide) and one small mark. A place for its film at the top renders nothing until `static/media/krusgraph-why.mp4` exists. The overview's own `#why-krusgraph` stays on `/docs`. Test: `tests/test_mf1_why_page.py`.
- **Home: the two buttons and the connector address share one width, with Copy inside the field** (27 November 2026). On the home page the "Check my tables" and "Connect to my Fabric" buttons sit on a two-column grid as wide as the address field below them (460 px, one column under 480 px), and the field is one rounded box with the Copy button inside it. Claude's current path for adding a connector is written as "+ → Plugins → Add → Add custom connector" on the home page, /start, the docs and the server's connect text. CSS and text only.
- Round SC1: **step 5 of the start card also offers the ontology and an API for GraphQL, and a creating tool outside the path has its own heading** (26 November 2026, the founder's live run on the demo workspace with synthetic data). `create_ontology`'s card said "Step 4 of 5: Build silver and gold"; now `create_ontology`, `create_backend`, `create_report` (and the other creating tools outside the coach's build path) show their own heading ("Ontology", "API for GraphQL", "Report") with no "Step n of 5" and a mascot line that fits; the start path's labels are unchanged. Step 5's confirmation lists the three defaults ticked and `<stem>_api` and `<stem>_ontology` unticked; the names ticked are confirmed, then each gets its own Create (a second tap creates). On the dry run, Create and Done the start tool reads the workspace's item names: a taken name moves to `_2` (said plainly), no Create is offered when the names cannot be read, and "Done. What next?" lists what was made and what is not in Fabric yet. After a Create, the verify step names the item just created, and `verify_build` says which item it checked (`checked_items`) and names the others built from the same plan (`also_built`). Unit and Chromium tests at 390 px: `tests/test_sc1_start_step5.py`; not run against Fabric.
- Round LV1: **the live runs of 26 November 2026 recorded** (from Claude through the custom connector at `/mcp/connect`, the demo workspace, synthetic data, the build deployed that day). `docs/LIVE-TEST.md` section *26 Nov 2026 LV1*: the connector set-up with Microsoft's consent and the verified publisher; the Start Krusgraph card's steps 1 to 5; `create_ontology` created `shop_ontology_2` (portal: 7 entity types, 7 relationship types); `verify_build` passed on it (7 entity types, 7 relationships, 14 data bindings), after *Verify what was built* read the older `shop_ontology` (a known issue, round SC1), verified `shop_api_2` (7 types, 14 relationships) and, over the whole shop data product, 10 items verified, `shop_model_film` differs (two relationships with active and inactive swapped), `shop_pipeline` differs (never run), `shop_report` not checked (no item of that name; the report is `shop_overview`, verified when named: 6 visuals, 3 figures as the rows); figures 3 of 3 verified, its first live figures check; running `shop_pipeline` from the chat was refused for lack of `DataPipeline.Execute.All` (opt-in, admin consent), so nothing ran; `validate_plan` 13 passed, 0 failed, 0 not checked; a new API, `shop_api_2`, was made with `create_backend`, its first new-item run, verified, not yet queried; `create_data_agent` created `shop_agent` from the start card, not yet read back. `fabric_backend/tool_status.py`: `start` and `verify_build` are Tried live, and the records of `create_ontology`, `validate_plan`, `create_backend`, `create_data_agent` and the Claude client follow; no item's status rises to created live or tested end to end from these runs. The evidence register (E24, E25, new E34), `docs/MISSING-EVIDENCE.md`, `docs/SCOPES.md`, `deploy/SUBMISSION.md` row 5 and the README follow.
- Round ON3: **a docs page on one shared Fabric IQ ontology over SAP and Dynamics 365, with the approved film** (26 November 2026). `/docs/build-from-a-plan/shared-ontology`, a new section of `page_templates/DOCS.md`: the problem, the match rules (M0, M1, M2, normalisation, SAP's client, the 95 % threshold, Link to Fabric's system columns never a key, ambiguous rows kept apart, the person's yes), the shared gold built by one notebook with its failing last cell (a small HTML figure, light and dark, stacked at 390 px), the ontology, the safeguards, the synthetic pair's numbers as ON1 and ON2 assert them, the status (unit tests only, not run against Fabric) and the calls in order. The film (16:9, poster, English WebVTT track offered but not on by default, since the film's captions are burned in) is in `static/media/krusgraph-shared-ontology*`; the line under it says the example is synthetic and the voice and music AI-generated. No CSP change (same-origin media falls under `default-src 'self'`). Test: `tests/test_on3_shared_ontology_page.py`.
- **The site footer links to Krusgraph on Instagram, TikTok and LinkedIn** (26 November 2026). Under the logo on every page: three small monochrome icons with their names, linking to instagram.com/krusgraph.mcp, tiktok.com/@krusgraph and Krusgraph's LinkedIn page (`pages.INSTAGRAM`, `pages.TIKTOK`, `pages.LINKEDIN`). Test: `test_footer_links_to_instagram_tiktok_and_linkedin` in tests/test_site.py.
- Round ON2: **the pipeline builds the shared gold, and `create_ontology` creates the shared SAP and Dynamics 365 ontology once it exists** (25 November 2026, builds on ON1). With a match accepted on the path, `create_pipeline` writes one notebook (`<name>_shared_gold`, `fabric_backend/shared_gold.py`) and a one-step pipeline that build `gold.dim_customer`, `gold.dim_product` and the re-keyed facts as Delta tables (`combine.gold_sql(apart=True)`): an ambiguous row is never merged and keeps its own key, as ON1 counts it, and the notebook's last cell fails the run when a source row has two keys or an ambiguous row was merged. `create_ontology` with `dry_run=false` reads the lakehouse's gold schema and creates the shared ontology by the usual create path when every bound table and column is there, else answers `not_yet` naming `create_pipeline`; `verify_build` reads it back and compares it with the dry run. On the synthetic pair: dim_customer 9 rows, dim_product 5. The combined semantic model is not built (still `not_yet`). Fake Fabric that records writes and the gold SQL on SQLite (`tests/test_on2_shared_gold.py`); not run against Fabric. `docs/SMOOTH/COMBINE-SOURCES.md` section 8.
- Round ON1: **one shared Fabric IQ ontology over SAP and Dynamics 365, matched by rules and counted** (25 November 2026, issue #152). `combine.py` matches each concept on its own: the customer (KNA1 against Dataverse `account` or Business Central `Customer`) and, new, the product (MARA against Dataverse `product` or Business Central `Item`, `concept="product"`), with the same rules and normalisation. Dataverse's lower-case names are read by fixed steps (`accountnumber` is key-shaped, `new_sapcustomerno` names SAP), Link to Fabric's system columns (`Id`, `versionnumber`, ...) are never a candidate, and every count now has the ambiguous rows apart (`ambiguous`, `matched`, `match_line`; a line in the decision's evidence). The new `shared_ontology.py` drafts one ontology over the combined plan: one entity type per concept of DP1's catalog, shared (`Customer`, `Product`, bound to `gold.dim_*` with both sources and the counted match) once the person accepted the match, single-source otherwise (`SapOrder`, `D365Order`, `D365Opportunity`, `SapDelivery`), and no relationship the plan does not prove. `create_ontology` answers with it as a dry run when a match is accepted on the path; `dry_run=false` answers `not_yet` until the pipeline builds the gold. On the synthetic pair `tests/fixtures/sap_dynamics.py`: customers 3 matched, 2 ambiguous, 2 only in SAP, 1 only in Dynamics 365; products 2, 0, 2, 1; 9 entity types and 7 relationship types. Unit tests only (`tests/test_on1_shared_ontology.py`); not run against Fabric. SM7's answers and the ontology goldens are unchanged apart from the new count fields. `docs/SMOOTH/COMBINE-SOURCES.md` section 7, `docs/DYNAMICS365.md`, `docs/FABRIC-IQ-AT-SCALE.md` section 9.
- Round LFD9b: **the change-by-chat model reads the pipeline's silver tables, so the report shows the chat's numbers** (25 November 2026). `create_semantic_model` chose the silver layer only for composite keys, so over `pipeline_shop` the model still read the source tables and a `filter_rows` never reached it (the report kept 12 customers and 4 736.23). Now, when a Krusgraph pipeline of the source writes into the lakehouse, `create_semantic_model`, the diff and `apply_change` draft the model on that pipeline's silver tables (`semantic_model.draft(on_silver=True)`, `server._model_on_silver`), and `apply_change` compares a model's "now" on the layer it was built on, so a model built before its pipeline is neither refused as `items_differ` nor moved. Without a pipeline every model is byte for byte as before; the only golden change is one more `GET /items` (the pipeline lookup) per `create_semantic_model` call in `tests/golden/hosted_tools.json`'s REST trace. The demo asserts the model's measure over the fake's silver tables: 5 129.67 after A2 and A4, 4 736.23 after the undo. `docs/CHANGES.md`, "The model over a pipeline reads silver (LFD9b)".
- Round AP3b: **the caretaker report's fixes from the founder's live run of /app** (25 November 2026). The report's sections are block flow, so a long "What was built, read back" no longer runs under the next section when the page is printed (Chromium fragmented the nested grid across pages). verify_build looks an item up by the id a Krusgraph Model recorded and names it by its name (also the MCP tool, given an id); an App is "not checked" by name, plainly. Notebooks are compared cell source by cell source, without Fabric's markers and metadata blocks; a notebook an earlier Krusgraph wrote is said to be one. "Update the build in place" names the items verify_build found different, and its dry run updates those and says "Unchanged" for the rest (one rule, guided_care.verdicts). The four parts of a report are read at once under one 40 s budget; a late part is "Not read in time" with Read again; two products are read at a time; the busy line ticks each part; the page stops waiting after 50 s. "Nothing yet" in the health check says why (a pipeline built before its check wrote health rows). The verify card's "Refresh the model once" only refreshes, after a preview and a confirm; create_semantic_model(refresh=true) on an existing model says one thing: refresh only (`mode: refresh_only`), no definition sent. Tests: tests/test_ap3b_care_fixes.py, tests/test_ap3b_notebook_format.py, tests/test_ap3b_browser.py.
- Round LFD9: **the change-by-chat demo end to end** (25 November 2026, behind `KRUSGRAPH_CHANGES`, off by default). `tests/test_lfd9_demo_e2e.py` runs scenario A on shop_lfd (build, remove the test customers, region over a confirmed link, order value per customer, undo) and B on sap_lfd through `create_pipeline`, `create_semantic_model`, `propose_change` and `apply_change` against an in-memory Fabric (`fabric_backend/change_demo.py`), with every number of `docs/SAMPLE-LFD.md` asserted, no network, about 6 seconds. `krusgraph demo change [--sap]` prints it as the chat shows it; `docs/demo/CHANGE-BY-CHAT.md` is the recording script and `docs/LIVE-TEST.md` has the live checklist. Fixed on the way: applying a revert wrote nothing (the sides of the numbers layer were kept the other way round), the check after a run compared tables a filter leaves untouched, and two labels of the diff card. `docs/CHANGES.md`, "The demo end to end (LFD9)".
- Round LFD8: **the diff card for propose_change** (25 November 2026, behind `KRUSGRAPH_MCP_APPS` and `KRUSGRAPH_CHANGES`, both off by default). `fabric_backend/mcp_apps_change.py` draws the answer as one card: a sentence that says what the change does, the Plan, Items (with each unified diff) and Numbers folds, Yes (the only primary; it calls `apply_change` with the confirm token, and is disabled until that tool is listed and registered), No (calls nothing) and Undo (proposes a `revert`); a question shows its choices, a denial its reason. Measured with `tools/smooth_measure.py --change` at 390 px, light and dark; `tests/test_lfd8_card.py` with a Chromium click test. With either setting off nothing changes. `docs/CHANGES.md`, "The diff card (LFD8)".
- Round W8: **why Krusgraph, in eight points, on the home page and at `/docs/why-krusgraph`** (24 November 2026, the founder's list). One source, the new `fabric_backend/why.py`: nothing is guessed (named rules K0–K6 and R0–R6, read from `infer.RULES`, or the SAP pack), a person decides and owns the result, built from Fabric's own pieces (silver, gold, pipeline, Direct Lake, with the Microsoft Learn page the repository already cites), no AI tokens of its own, runs on your own machines too, free to try with the Fabric workload a pilot (preview) and Marketplace planned, who makes it (the footer's wording), not tied to one platform (Databricks: draft only). Each point is one line with links to the pages that back it; the docs page is the second entry of the docs menu (`DOCS_GROUPS`), in the sitemap and `llms.txt`, and the overview's "Why" links it; the home page has a compact section between the three steps and the developer note. No speed, saving or price is claimed. `tests/test_w8_why.py`.
- Round AP2b: **`/app` fixes from the founder's live test on his phone** (25 November 2026). One greeting (the start tool's own "Hi! ..."; the coach's line only when the first answer does not greet). Schemas: Krusgraph's own output is labelled with the Model editor's words ("written by Krusgraph" for krusgraph and krusgraph_*, "looks like Krusgraph output" for silver, gold and <name>_silver/_gold; the new `workload_api.krusgraph_schema`, held equal to sourceWords.ts by a test), listed after the source schemas and never suggested; system schemas are left out; no combined chip mixes Krusgraph's output with sources (the sources together stay a chip). The check counted the tables with a key in its tiles and sentence (one review item per key) but every table in the map: both now count every table, and one line names the tables without a key; a plan over several schemas names them instead of "the two sources". A typed name that is not on screen but was listed earlier in the session is said where it is, with a chip to go there (no new Fabric read). The header says nothing is written until a Create is confirmed, and the closing line says what this session created, or that nothing was written. Tests: `tests/test_ap2b_*`, Chromium at 390 px dark and light.
- Round AP3: **the caretaker in `/app`** (25 November 2026; the founder's decision: "we run it for the customer", with the rule engine as the agent and no AI model). New `fabric_backend/guided_care.py` and `POST /app/api/care` behind AP1's locks (the site's 404 unless signed in from an allow-listed tenant, this site's Origin, JSON, a session, a rate limit). When the signed-in person has built data products (Krusgraph Model items' `outputs.json`, `source.json` and `review.json` in the workspaces they can see, else this session's own Create), Onto greets with a "Since last time" report per product, each part naming its source: the last pipeline run (`run_results`: status, start, duration, the failed step with Fabric's message and the catalog's heuristic, failures in the run history), the health check's latest run (`run_health`), `verify_build` (definitions, figures, the model's refresh, the build in another workspace) and the source against the plan (`review.build`'s `since_previous`: tables, columns, types, keys and links, with the link checks that no longer hold). Fixed rules then propose at most three fixes as buttons: Run the pipeline once (only with the operator's opt-in switch `pipeline_execute` on, else the manual step and the link), Update the build in place (AP2's dry run, confirm and Create on the product's own review, items and names: `guided_build` takes a basis), Re-check the links (counts only) and Refresh the model once. A fix that writes has a preview that writes nothing and gives a one-use, 15-minute token; the confirm dialog names the item; the preview is made again and must match, else nothing is written. Nothing runs on a schedule. Tests: `tests/test_ap3_care.py` (unit, with `tests/ap3_support.py`), the Chromium click-through `tests/test_ap3_care_browser.py` at 1280 px and 390 px, light and dark. Unit-tested and browser-tested with test doubles only; not run against a live workspace.
- Round AP2: **decide, dry run, create and verify in `/app`** (24 November 2026; the founder's decision stands: no AI model, guided choices, rules decide, rows prove, the person approves). The writing half of the guided chat, with no rules of its own (new `fabric_backend/guided_build.py`, a new endpoint `POST /app/api/build` behind AP1's locks: the site's 404 unless signed in from an allow-listed tenant, Origin and JSON checks, a session, a rate limit). After the check, **Decide** shows each open decision as a card: the question, the rule that proposed it in words, the counted evidence and each option with the count behind it ("Keeps the link: 5 of 6 rows join; 1 goes to quarantine"); a tap runs the `start` tool again with its own card's button for that option, so the decision is recorded in the guided path's shared state (`flow_state`) exactly as on the Start Krusgraph card, and the card says "Decided by you". The **dry run** is the Fabric workload's build (`workload_api.build_request` and `run_build_many`, each item through its MCP tool) on review_plan's file with the person's decisions: silver and gold notebooks, the pipeline, the semantic model, the report and the data agent, each marked New, Update in place, Already built, Waits for your choice or Not written (`decision_of`), with "Show definition" and the exact target ("build › build_lh"); "Change where to build" picks another workspace and one of its lakehouses (the workload's `target`), as the founder builds in a separate workspace. **Create** only after a modal confirm dialog that lists each item by name: the page sends back the dry run's token and those names; the token is the digest of what the dry run showed, kept for this session only, used once and fresh for 15 minutes, and the dry run is made again before anything is written, so a changed decision, an item that appeared in the workspace or a changed plan writes nothing. Each item is then one background operation (`operations.py`, `workload_api.run_build_background`: capacity throttling waited out, an item Fabric has not finished answered as Started, consent as kind consent with the Entra steps), in the dry run's order, each once, as the signed-in person (on-behalf-of; `SessionTokens.powerbi` for a new model's one refresh); the workload's rules hold (another's item is never written, a report never updated, nothing deleted). Progress per item, the result with Open in Fabric links (W2's portal paths, `mcp_apps_build.item_url`) and what is left in the portal. **After Create**, `verify_build` through `workload_api.run_verify` (W4/W5: across workspaces) on what this session created, as a card "Checked by rules, not by AI" with its next steps. The header line and the check's last bubble now say that nothing is changed until the names are confirmed after a dry run; `/app/api/step` takes Decide and still refuses the dry run and Create (`wrong_step`). Tests: `tests/test_ap2_guided_build.py` (decisions recorded as the start tool records them; the dry run equals the workload's build and the data agent tool's own dry run for the same inputs; Create refused without, with another, a stale, an old or a used token, and with other names, writing nothing; only the dry run's items written, in order, once, never a delete; a second dry run says Already built; Started and consent; a foreign tenant gets 404 and no session; no token or tenant id in answers or logs), the Chromium click-through `tests/test_ap2_browser.py` with `tests/ap2_app_browser.js` (the whole path on the synthetic SAP demo with a simulated sign-in and an in-memory Fabric, `tests/ap2_support.py`, desktop and 390 px, light and dark, a build workspace chosen), and AP1's tests where the path changed on purpose (the check now offers Next: Decide). Nothing was run against Fabric, Azure or Entra.
- Round LFD7: **versions and undo of the change list** (25 November 2026). The list is versions v0 (no change), v1, v2 … with an id of their content (`changes.versions`, `version_id`, `version`, `since`). A `revert` names an earlier change: of an unknown id it is denied (`unknown_change`), of one already reverted too (`already_reverted`, new), and when a later change stands on it (a column or cascade over the link an `add_link` confirmed, a ratio over the measure an `add_measure` added) it is a question naming that change (`revert_dependent`, new). v0 + c1 + c2 − c2 gives every draft byte for byte as v0 + c1. The review file carries the list as `changes` with `since_previous` (`review.build(changes=)`, a section in the report); each notebook carries the changes it applies in its parameters cell (`CHANGE_LIST`: silver its `filter_rows`, the gold views its `add_column`), and `silver.read_changes` / `gold.read_changes` read them back from the notebook's text or item definition; a change of another type leaves a notebook as it is; `change_diff.propose` shows a revert's removal in the plan, items and numbers layers (the counter called the other way round; a confirmed link's revert plans again without it). An empty list gives today's review file and notebook byte for byte; no golden file changes. No tool and no server change. `tests/test_lfd7_undo.py` (scenario A6 on shop_lfd: undo *remove test customers*), `docs/CHANGES.md` (*Versions and undo (LFD7)*).
- Round LFD6: **the counted numbers in `propose_change`, and `apply_change` through Update, behind `KRUSGRAPH_CHANGES` (off by default)** (25 November 2026). `server._propose_change` and `mcp_server.propose_change` pass round LFD4's counter as the diff's numbers layer (`change_numbers.count` over every change of the list, on the source's SQL endpoint); the receipt is summarised and the SQL of each number leaves before the unified diffs when an answer is too long, and every answer says whether a pipeline run is needed. The new creating tool `apply_change` (hosted only, dry run by default, left out by `KRUSGRAPH_READ_ONLY`) proposes the change again and, with `dry_run=false` and the proposal's own `confirm`, updates in place only the items the diff marks, in order: notebooks, one pipeline run when rows change, the semantic model, one refresh. Never a delete; never an item Krusgraph did not make or whose definition in Fabric is not the diff's "now"; the plan marker gets the change list (`, 2 changes (sha256:…)`; a marker without it reads as zero changes). Afterwards "definition verified" and "numbers verified after a run" are two states. New `fabric_backend/change_apply.py`, `_pipeline_build(..., changes=)`, `tests/test_lfd6_apply.py` on a fake Fabric with shop_lfd (scenario A applied as A5); off, every listing is as before (16 tools). Not run against Fabric. `docs/CHANGES.md`, "Applying a change (LFD6)".
- Round LFD5: **the three-layer diff and the read-only `propose_change` tool, behind `KRUSGRAPH_CHANGES` (off by default)** (25 November 2026). The new `fabric_backend/change_diff.py` compares the change list before and with a new change: the plan (keys and links by `drift.snapshot_diff`; filters, copied columns and measures from the lists), each Fabric item the drafts give (silver notebook, check notebook, gold views, pipeline, semantic model) marked "update in place" with a short summary and the unified diff, or "unchanged", and the numbers from an injected counter (round LFD4's `change_numbers.py`, wired by whichever pull request merges last; without it "not counted yet"). `propose_change` (hosted and local) plans, checks the change with `changes.apply`, passes a question or a denial through, plans again with a new confirmed link, and answers the diff with a confirm value for a later `apply_change`; it never writes to Fabric. Off, nothing changes: `tests/golden/hosted_listing.json` byte for byte and 16 tools listed by default; on, 17, and the default read-only listing is 23 364 characters (cap 23 500). `tests/test_lfd5_propose.py`; docs/CHANGES.md, *Proposing a change*.
- Round LFD4: **the numbers before and after each change, counted on the rows** (25 November 2026). New engine module `fabric_backend/change_numbers.py`: `count(applied, plan, execute)` takes `changes.apply`'s ok answer and gives, per change, the numbers before it and after it, each with the SELECT statement that counted it and a receipt row per statement (`receipt.markdown`): for `filter_rows` the rows of the filtered and cascade tables, their distinct references and the sums of the plan's amounts (amounts.order_amount_measures and the header amounts) with difference and share, the rest untouched; for `add_column` the view's rows before and after the join (equal), the rows without a value and the distinct values of the new column, and the doubling check (every amount that reaches the table summed before and after the join); for `add_measure` its value (a ratio as DIVIDE), also on the source as it is, and the other measures unchanged. `count_path` counts a path as written, also one denied as fan_out (shop_lfd: 60 orders become 103). Only SELECT statements in the engine's dialects; counts and sums, never a row value; with `KRUSGRAPH_NO_ROW_VALUES=1` a sum over fewer than three rows is hidden; one time budget per call (budget.py), and what it does not reach is "not counted (time)". `verify_build.measure_sql` translates `DIVIDE(a, b)`. No tool, nothing run against Fabric; `tests/test_lfd4_numbers.py` checks scenario A (12 → 10 customers, 66 → 60 orders, 146 → 134 lines, 56 834.70 → 51 296.70; region 60 → 60 rows, 0 of 60 missing, 2 distinct; 5 129.67 per customer, 4 736.23 with the test customers) and scenario B (3 → 1 billing documents, 4 → 2 items, 600.00 → 400.00; orders 4 and 950.00 untouched) on SQLite.
- Round LFD3: **the change list applied to the silver, gold and semantic model drafts** (25 November 2026). `changes.apply(changes, plan)` validates a list of changes in order against the current plan and answers `ok` (the entries in the list's order, repeats once, reverts applied), `replan` (an `add_link` not in the plan yet: the `confirmed` entries for plan_backend) or the first denial or question. The drafts take its answer as `changes=`: `filter_rows` is a step of the silver notebook and of `silver.simulate` (the rows go to the quarantine with the change's id as the rule, the cascade follows the plan's links, a table outside the cascade keeps its rows, the source is only read); `add_column` joins the `via` path in the gold view as `<from>_<column>` (a LEFT JOIN, reused where the view already has the step); `add_measure` is a measure in the TMDL with DAX built from the contract's form. An empty list gives every draft byte for byte as before; no golden file changes and no tool is added. On shop_lfd scenario A gives 10 customers, 60 orders and 134 lines in silver, 60 rows with the region in the gold view of orders and `DIVIDE([Order amount], DISTINCTCOUNT('orders'[customer_id]))`. Verified with unit tests in SQLite and the silver notebook on a local PySpark 4.0.1, not against a Fabric workspace. `docs/CHANGES.md`, `tests/test_lfd3_apply.py`.
- Round LFD1: **two synthetic samples for the change-by-chat demo, `shop_lfd` and `sap_lfd`** (24 November 2026). `fabric_backend/lfd_demo.py` builds them from the shop (seed 42) and the SAP demo, which stay as they are, as do the golden files. `shop_lfd` adds `customers.is_test`, `addresses.region` (North, South) and two test customers with one address each and six orders of 923.00 (12 lines): 12 customers, 19 addresses, 66 orders, 146 lines, order value 56 834.70; without the test customers it is the shop, plan and check byte for byte (10, 60, 134, 51 296.70). `sap_lfd` adds sales organization 2000 with one order (200.00) and a cancelled billing document (`FKSTO` X) with its cancellation (`SFAKN`), 100.00 each: billed 600.00, or 400.00 without the two; that `FKSTO`, `SFAKN` and `VBTYP` mean this in a real SAP system is not verified. `lfd_demo.EXPECTED` locks what the plan, the check and the numbers give; `docs/SAMPLE-LFD.md`, `tests/test_lfd1_samples.py`. The demo itself is not part of this round.
- Round AP1: **a hidden guided chat at `/app`, read-only** (24 November 2026, the founder's decision "5a"). A person signs in with Microsoft Entra and is walked through the read-only half of the Start Krusgraph path as a chat: Onto, the Thinker and the Builder say each step, the person answers with buttons (or types a name, matched by fixed rules: the same name, else the one name it starts, else the one name that contains it). Workspace, source and schema, then the check: the map, the row counts and the doubled totals, drawn as the site's check tiles; the last bubble says "Next: decide and dry run (coming next)". No AI model: every answer is the `start` tool's own (`server.start`, `start_flow.guide`), run with the person's own tokens; Decide, the dry run and Create are refused here (AP2). New `fabric_backend/guided_app.py`, `static/app.js`, `static/app.css`. Sign-in: authorization code with PKCE as a confidential client of the existing MCP Entra app (`ENTRA_CLIENT_ID`), redirect `<origin>/app/callback`, the access token validated like one at /mcp and exchanged on-behalf-of by the same cache; the browser holds one `__Host-` session cookie (HttpOnly, Secure, SameSite=Lax, at most an hour, never past the token), the token stays in server memory, no refresh token. Closed by default: every `/app` address is the site's own 404 (also for a wrong method) until `KRUSGRAPH_APP_TENANTS` names a tenant id, and for any tenant not on it; noindex, not in the sitemap, robots.txt, llms.txt or any navigation. A deploy carries `KRUSGRAPH_APP_TENANTS` like `KRUSGRAPH_CATALOG_WRITE_WORKSPACES` (`deploy/azure_containerapp.py` `OPERATOR_VALUES`, key `app_tenants`). `server._flow_who` takes the session's person inside an /app call, so the guided path's shared state is theirs. The cookie policy lists the two new cookies without naming the page (`legal.py`). Tests: `tests/test_ap1_guided_app.py`, `tests/test_ap1_deploy_setting.py` and the Chromium click-through `tests/test_ap1_browser.py` (desktop and 390 px, light and dark, synthetic SAP demo).
- Round LFD2: **the change contract: a change to a data product as a small JSON request, checked by fixed rules** (24 November 2026, the founder's decision of the same day; the contract only: no tool, nothing applied, not run against Fabric). New engine module `fabric_backend/changes.py`, pure functions without I/O or clock, and `docs/CHANGES.md`. Five change types: `filter_rows` (a structured predicate over named columns: `equals`, `is_true`, `is_not_empty`, combined with `any`/`all`; optional `cascade` to the tables that point at the filtered one), `add_column` (target table, source table, columns, optional `via` links), `add_link` (becomes a confirmed relationship), `add_measure` (`count`, `distinct_count`, `sum`, and `ratio` of those or of existing measures) and `revert`. `canonical` gives one form for every spelling of a request (sorted keys, trimmed NFC names, sorted set-like lists) and `change_id` is `chg-` plus sixteen hex digits of the SHA-256 of that JSON: same input, same id, no timestamp. `validate(change, plan)` answers `ok` (the normalised change in the plan's own spelling, naming the current plan), `question` (five kinds: the filter column with candidate flag columns, the cascade, the path, the link, the link's direction; counts in candidates are handed in by the caller) or `denied` (unknown type, table or column; SQL or any expression as text; a name that reads like an instruction, rules N1-N3, never repeated in the answer; personal-data columns by `privacy.py`; a stale `base` against `review.plan_id`; a join path that fans out, by the direction of the plan's relationships and `amounts.py`'s one-to-one exception and rule text; an amount copied to the rows that point at it, `amounts.py`'s doubling rule). `changes` joins the engine modules in `tests/test_architecture.py` and `docs/ARCHITECTURE.md`. The tool listing is unchanged. `tests/test_lfd2_contract.py` (50 tests: every denial, every question kind, 20 contracts with the same id twice and under reordered keys, the canonical round trip, the shop scenario).
- Round W7: **the SAP film in the docs, a docs menu that keeps its place, `Dataset.Read.All` on /it** (24 November 2026, the founder's requests). (1) The approved SAP film of /sap is also on the docs' page *SAP on Fabric* (`/docs/explore-and-check/sap-on-fabric`), under its heading: the same `<video>` as /sap (controls, playsinline, `preload="none"`, the poster, English captions on, the MP4 link as fallback; `pages.sap_film_video()`, a test compares the two because n242 holds `sap.html`), the disclosure, and a link to /sap; /docs.md links the film. A docs page's description no longer takes a film's fallback text as its first paragraph. (2) The docs menu: body's `overflow-x:hidden` made body a scroll container that never scrolls, so the menu and "On this page", sticky from 960 px, scrolled away with the page; body clips at every width now (n148 did it under 760 px), with hidden as the fallback. On load, `site.js` scrolls the menu, and only the menu, so that the current page's link is in view: the window's scroll and #hash links are untouched, nothing is stored, and under 960 px the closed "Docs menu" is as before. (3) /it, /start, /privacy, the docs and `docs/SCOPES.md`: a row for `Dataset.Read.All` (Power BI Service, delegated, since 24 November 2026), with which `verify_build` reads a semantic model's refresh history and runs its DAX figure queries; it only reads. A sentence says that an organisation that consented before that date grants admin consent again, and /it shows the adminconsent link with the client id. The row is `access.BEYOND_DEPLOY_CHECK`, not `access.GRANTED`, which stays equal to `REQUIRED_SCOPES` (`deploy/azure_containerapp.py`, unchanged); "read from the code on" is 24 November 2026. `tests/test_n146_one_source.py` and `tests/test_site.py` now expect the extra row, on purpose. `tests/test_w7_docs_sap_film.py`, `tests/test_w7_docs_sidebar.py` (with `tests/w7_docs_browser.js`: 1280 × 800 light and dark, 390 × 844), `tests/test_w7_it_dataset_read.py`.
- Round W6: **the connector address on the home page, and `/connect`** (24 November 2026, the founder's request). Under the hero's two buttons the home page shows the connector address in the same copy row as step 3 of /start, with a Copy button and one line of how (“In Claude: Customize → Connectors → Add custom connector”, “keep Register automatically” while client registration is on; other clients: the set-up guide). The address follows /start exactly: `/mcp/connect` with client registration on, `/mcp` with it off. `/connect` redirects (301) to `/start#step-3`; `/mcp/connect`, the OAuth paths and the metadata are unchanged. The film moves down by the row (about 65 px): `tests/test_n196_home_film.py` and `tests/test_n154_replay_and_widget.py` measure its gap from the address now and asks for at least 35 % of the film in the first screen at 1280 × 720 (was 50 %; 1440 × 900 keeps 50 %). No header link: the nav already wraps below 1100 px. `tests/test_w6_connect_home.py`.
- Round W5: **`verify_build` compares the pipeline's notebooks with the keys Create used** (24 November 2026, seen live after W4). The Krusgraph Model's Create builds the silver and check notebooks on the keys its row check passed (`workload_api.checked_keys` into `Plan.checked_keys`), while `verify_build` rebuilt the dry run from the plan alone, so those keys came out guessed (`not_enforced`) and both notebooks read "differs" with nothing changed in Fabric. The dry run is now rebuilt on the key checks the Model that built the items recorded (its `review.json`, found through `outputs.json` in the build's or the source's workspace; the editor's own Verify hands its review's checks); else, when the notebooks in Fabric enforce keys the plan only guessed, on the keys counted again against the rows (read-only, the dates of the checks not compared); else the two notebooks say "not checked" (key validation unknown). Each line says which basis was used. In a build in another workspace (`source_workspace`), the refresh and run steps name the build's workspace, where the item is, and no longer suggest a creating tool on the source's workspace. Unit tests (`tests/test_w5_verify_validated_keys.py`); no tool description changed.
- Round W4: **follow-ups from the tenant test of 24 November 2026** (real tenant, synthetic data; source in one workspace, the build in another). (1) The data agent: the Data product page and its flow no longer say it reads the source tables (bronze). What it reads comes from the recorded build: the card's own words, the created item's new `reads` in outputs.json (`workload_api._created_ids`), else the request's layer (silver by default); the finish, which runs no tool, used to fall back to the source. The flow draws the agent from the silver tables (or the gold views), from bronze only while the layer is not filled and only when the source is in the same lakehouse, and the last column is titled by what its items read ("Built on silver", "Built on the source and silver", "Built on gold"). An agent whose layer is in another workspace's lakehouse says it never reads the source. (2) Manage (the Data product page): items Retire deleted are folded under "Removed (n)", closed by default, below the live items. (3) `verify_build`: `source_workspace` for a source in another workspace than the build (`workspace` is where the items are; silver and gold in the lakehouse there the Model's notebooks are attached to, else the first by name, as Create chose); a semantic model whose tables read the gold schema is compared with the dry run of a build with gold views, not with the model on the source (the false "differs"); a pipeline in another workspace is read and its activities compared with the dry run, its notebooks too when the build's lakehouse is known; the Model editor's verify no longer skips such a pipeline. Rules only, read-only. (4) The two Power BI reads (refresh history, DAX) ask for `Dataset.Read.All` by name and fall back to `.default`; a refused read answers `consent` (kind consent, scope Dataset.Read.All, the Entra steps). docs/SCOPES.md has the operator's one step: Power BI Service > Dataset.Read.All (delegated) on the MCP app's registration, and admin consent. Unit tests (`tests/test_w4_tenant_followups.py`, `w4Removed.test.tsx`) with Fabric and Power BI as test doubles; nothing ran against the tenant.
- Round W3: **the catalog step, the cheer and the Copilot step after Gustav's run of 23 November 2026** (real tenant, synthetic data). Publish to OneLake catalog: the box and Write sit right under Prepare again, after a short summary and a link "See the N changes" to the list, which stays where it was; while Write cannot be used the words beside it say what is missing ("Tick that you checked the changes.", or writing off in this workspace). After a write Onto cheers once in place of the bare "x, description: written" list, the receipt follows in one line, and "Open the workspace" opens `/groups/<workspace>/list` with "Find it in OneLake catalog" (no documented address opens the catalog at an item). No description carries the owner's name any more (it stays on the card, the contract and the handover). The Krusgraph Model item's own description is in the dry run and written the same way (Update Item, the dry run's confirm, the allow list; no tags): "Krusgraph data product <name> over <source>: k of k keys unique, l of l links holding, checked <date>. Built: <items>." Onto's happy line at three milestones (catalog written, the pipeline's run succeeded, the agent ready), once per milestone per Create (outputs.json `cheered`), only with Mascots on. The data agent card: Thinker says what to do without tables ("Choose Select tables now, or tick the 7 silver tables in the agent (not krusgraph_quarantine)"); once it has its tables and valid examples Builder recommends publishing and the card offers Make it available in Copilot: POST `/workload/v1/agent-publish` reuses `agent_publish.py`, a dry run that only reads (the agent, the Copilot preflight), then publishing in Fabric only with the dry run's confirm after the person ticks and chooses Publish as me; Publish to Agent Store stays the person's step in Fabric. Deploy: `KRUSGRAPH_CATALOG_WRITE_WORKSPACES` is carried over by a full run and kept by --update (`catalog_write_workspaces` in deploy/krusgraph.json sets it). Tests: `tests/test_w3_*.py`, `w3Catalog.test.tsx`, `w3Copilot.test.tsx`, three new phone pages in `tests/fixtures/n225/`, e2e step 11.
- Round W2: **the Krusgraph Model item after Gustav's Create of 23 November 2026** (in another workspace than the source, with a new build lakehouse). (1) Open in Fabric uses the portal addresses Gustav copied from his workspace list: data agent `aiskills/{id}` (was `dataagents`, Fabric's 404 page), semantic model `datasets/{id}/details` (was `semanticmodels`), SQL analytics endpoint `sqlanalyticsendpoints/{id}` (was `lakewarehouses`), a workload item by its own type; the same table in the engine (`mcp_apps_build.TYPE_PATHS`, `item_url`), and `create_data_agent` answers with the agent's address. (2) The data agent's tables: after the pipeline's run (and on the card's new "Select tables now", at most three times) the engine asks Fabric once to sync the build lakehouse's SQL analytics endpoint and reads the data source's tree again after 10, 20 and 30 s; the card names the tables not listed yet. `krusgraph_quarantine` is never selected. (3) The pipeline's gold notebook now creates the dimension views too when the model reads gold (`server._pipeline_build` had no `dimensions`, so the pipeline step replaced the gold notebook with the fact views only and the model's refresh failed on the four missing views); the model card offers "Refresh now" when its refresh failed. (4) The plan marker is written into the pipeline's and notebooks' descriptions before Run once starts, not after ("Pipeline was modified after this run"). (5) Reopening the item after a run that succeeded selects the agent's tables again when none were selected, counted with the clicks (outputs.json `agent_tables`). (6) Health: the check time is read as UTC (the SQL endpoint's datetime2 has no zone, and the browser read it as local time: a check at 20:06 UTC showed as 19:06 UTC, before the Create, so "not checked since this Create"); a pipeline without a schedule writes a stale source as a warning, not a failure (Gustav's seven failures were the source tables' freshness against a daily interval); red names the failed checks and their tables. The gold notebook's description names where its views go and the source they come from. Tests: `tests/test_w2_links_refresh.py`, `workload/Workload/app/items/ModelItem/w2AfterRun.test.ts`.
- Round W1: **the Model editor after Gustav's test in a real tenant** (23 November 2026, synthetic shop sample). Choose a source: system schemas (`_rsc` and any name starting with `_`; sys, INFORMATION_SCHEMA, queryinsights) are left out of the schema list (editor `sourceWords.schemaOptions`, engine `workload_api.system_schema` on both list queries); source schemas come first and Krusgraph's own are labelled "written by Krusgraph" (`krusgraph`, `krusgraph_*`) or "looks like Krusgraph output" (`silver`, `gold`, `<name>_silver`, `<name>_gold`), still selectable; a schema named in a request is read as before. A lakehouse whose schemas are all empty shows one plain sentence (SQL analytics endpoint, Refresh, Load to Tables) with the docs link, instead of "Schema 'dbo' has no tables in '<id>' ... list_tables"; the MCP tool's error text is unchanged. Decide: the Suggested data products block draws each part on its own line, in plain words (`SUGGEST_RULE` names no method), as wide as the output cards (880 px). The data agent card's sentences no longer run together, and a Create that selected 0 tables says so and what to do; the data flow box and note say what the agent card says (silver when filled, the source until then). The editor's dry run shows BL54's workspace roles line, and the data contract line when the build has a data product. After Create, a started run is followed in Next (also when its first read was Unknown), the pipeline card drops "Run the pipeline once", and the Data Factory card counts the silver and gold notebooks the pipeline wrote. Data product step: "Advanced analytics" and the stages' line are a heading and paragraphs that wrap; the analyses say "one row per order" and "the text columns of orders" (`advanced_stages.one_row_of`, the same rule in `advancedStages.ts`); Manage no longer lists an item the pipeline saved under its name as "no id saved". Tests: `w1Words.test.tsx`, `tests/test_w1_editor_words.py`, e2e steps 5 and 6.
- Round E3: **the default tool listing, measured and held** (23 November 2026). Tests only; no tool, text or listing changes. The 84 596-character read-only listing that BL64 and BL65 capped is the full listing an operator gets with `KRUSGRAPH_ADVANCED_TOOLS=1`; what a client receives on connect is SM4's default of 16 tools, whose read-only part is 21 494 characters. Its cap in `tests/test_n123_switches.py` goes down from 25 000 to 23 500, so the room is not used up unseen. `tests/test_sm4_fewer_doors.py` now checks every one of the 33 tools outside the default listing: absent from `tools/list`, and still answering when called by its own name.
- Round E5: **R3 with several targets: the counts decide** (23 November 2026, XB1, Gustav's option (b) on BL51/BL63). When R3 links the same columns to several tables, `validate_plan` counts every target in the same answer (`evidence.check_order` keeps a group together and a `max_items` cut never splits it) and says what the counts decide in a new `r3_targets` field: exactly one target with matches is the one, none refutes the R3 link, two or more are left to a person (`confirmed`), by BL51 rule 2. The model summary carries the same under `active_by_counts.r3_targets`, and the README a line per group. On `sap_sd` the counts pick `ZSD_ORDER_EXT -> VBAK` (300 of 301 rows match) and refute `LIKP` and `VBRK` (0 of 301). The plan is unchanged (every R3 target applied, none listed as ambiguous), and without counts every answer and golden file is as before. `tests/test_e5_r3_counted_targets.py`, `docs/INFERENCE.md`.
- Round BL65: **`semantic_view_draft` on the silver layer's combined key columns** (23 November 2026). With `silver=true` (library: `semantic_view.draft(..., combined=True)`) the view reads the silver tables, named as the silver notebook draft names them, and relates each composite-key link on one combined key column per side, the columns the silver step writes (n226, `combined_keys.py`, the same calls the semantic model draft makes). A relationship is written only when `validate_plan` counted the composite key on its `to` side unique; otherwise it is listed. On `sap_sd` the view gets 12 relationships instead of none (VBAP to VBAK, LIPS to LIKP, VBRP to VBRK, VBAK to KNA1 and the rest of the counted active set) and 7 inactive ones are listed. The answer says that the silver notebook must have run in Fabric before the view is published (`before_publish`), and the hosted tool says when the silver schema is not in the source yet. Without `silver` the file is BL64's, byte for byte (`tests/golden/semantic_view_bl64.json`); `needs_key_column` now names, for each entry, the silver column that would fix it and points to `silver_notebook_draft` and `create_silver_notebook`. The hosted listing golden changes on purpose: the new `silver` argument, with the tool's description and two of its parameter texts cut so the read-only listing stays under its cap (84 596 of 84 600 characters). `docs/SEMANTIC-VIEWS.md`, `tests/test_bl65_semantic_view_silver.py`. Not run against Fabric.
- Round BL64: **`semantic_view_draft`, the plan as Fabric semantic view YAML** (23 November 2026). New `fabric_backend/semantic_view.py` and a hosted read-only tool (49 tools, 38 read-only): one file for the lakehouse folder `Context/Semantic Views/<name>/` with a dataset per table, the semantic model draft's active relationships (`semantic_model.active_set`; with `validate_plan`'s counts, the default, the counts decide as in BL51) whose `to` side was counted unique, one column per side, each with its rule and counts as a YAML comment, and the row count of each fact table as a DAX metric. Composite-key links are listed under `needs_key_column`, inactive ones under `not_in_view_inactive`; columns named like personal data are listed and not used. Nothing is written to OneLake and nothing is published; both are left for a later round. Format from Microsoft's "Semantic view YAML syntax reference" (fabric-docs 0374a4d, ms.date 2026-10-20). `docs/SEMANTIC-VIEWS.md`, `tests/test_bl64_semantic_view.py`; the hosted listing golden is regenerated for the new tool.
- Round BL63: **follow-ups to BL51, as Gustav decided its open questions** (23 November 2026). (1) A declared or confirmed link that `validate_plan` counts with no match stays inactive and now carries a warning with its counts (`graphs.confirmed_without_match`): in the model's `active_by_counts.confirmed_without_match` and on its row, under the README's "What the counts decided", in `analyze_schema`'s answer and in `validate_plan`'s answer (`confirmed_without_match`, hosted and local). Counts only, never a row value. (2) No threshold: one matching row is "counted with matches" (tests say so). (3) With counts, the model on the gold views (DPM1) counts each gold relationship as the source link it was made from (`gold_model`'s `made_from`; `counted_link` in the summary), and `graphs.analyze` (analyze_schema, the data dictionary) and `paths.join_path` follow the same counted active set: join_path marks each step `active` and takes its safest path over active relationships where they connect. Without counts every answer is byte for byte as before. Golden answers changed on purpose, with counts only: the shop's model on gold (`demo.json`, `dpm1_shop_model_on_gold.json`) and the data dictionary with `validate=true` (`hosted_tools.json`, `local_tools.json`); `tests/test_graphs.py`'s join_path case with counts now expects the path over the declared chain, which the counted active set keeps. XB1 in `plan_backend` itself is not done. `docs/INFERENCE.md`, `tests/test_bl63_counts_follow_ups.py`.
- Round BL54: **the dry run shows the workspace roles and sensitivity labels proposed, and that a data contract comes along** (23 November 2026, backlog B-25 and P-29; finishes BL35, PR #155). The start flow's dry-run step, on your own data and on the synthetic shop sample, carries two lines of at most 25 words next to BL40's tenant-settings line: `access` (`workspace_access.dry_run_line`: the least workspace role per placeholder group, labels read and never set, the report inheriting the model's) and `contract` (an ODCS v3.1.0 draft from the counted checks, `data_contract.draft`), both saying nothing is written. The Start card does not show them yet. `tests/test_bl54_workspace_roles_dry_run.py` runs the step on `shop` and on the SAP demo, including the "Dry run everything" calls, and fails on any POST, PATCH, PUT or DELETE.
- Round BL51: **the counts decide which relationships of the semantic model are active** (23 November 2026, backlog C-33; F1 B7, XA2, XB1). With `validate_plan`'s answer, `semantic_model.draft` (and `model_compare`) choose the active set by the counts (`graphs.counted_active_set`): a link counted with no match is never active; columns that point at several tables keep the one the counts confirm, and when two or more match none is active and a person chooses with `confirmed`; then declared or confirmed, counted with matches, not counted; a pack's link above a guess by name; an item's link to its header and a link to a dimension above one between two other tables. Links are kept unless a filter would reach a table by a second route (Power BI's rule for single-direction relationships), so two facts sharing two dimensions both stay active; the calendar follows the same rule. On `sap_sd`, `VBAP -> VBAK` and `VBAK -> KNA1` are active and the two R3 links matching 0 of 301 rows are not; on `shop_faults` the planted link with 0 of 8 matches is inactive. The summary's `active_by_counts` and the README's "What the counts decided" give each relationship's counted state, numbers and why (counts only, never a row value). Without counts, with an answer that counted none of the links, and on the model on gold, the output is byte for byte as before. `docs/INFERENCE.md`, `tests/test_bl51_active_relationships.py`. `analyze_schema` and `join_path` still rank by certainty.
- Round BL58: **row-level security roles as tick boxes on the model's dry run in the workload editor** (23 November 2026, BL46 follow-up). The semantic model card on the Dry run step shows one tick box per role the dry run proposes (BL46's `roles` on the card), unticked by default: the role's name, and under it the column, the rule, the tables it filters (names only, never a row value) and whether it fits the model's tables; a role that does not fit is disabled with the reason. A tick is saved in the item's outputs.json (`roles` on the semantic model's choice, column names only) and sent as `roles` on the build's semantic_model output; a line in a live region and a *Dry run again* button say when Create would differ from the dry run shown. After a dry run only the offered roles that fit stay ticked (a model refused for its roles loses them). Without a tick the request is exactly as before. After Create the card lists each role as added or not. `RolesView.tsx`, `roleWords.ts`, `bl58RoleTicks.test.tsx`; e2e flow 27 on the SAP sample, keyboard only at 390 px.
- Round BL53: **getting started for a first pilot tenant** (23 November 2026, backlog C-28). /getting-started (and `docs/GETTING-STARTED.md`, generated from the same module) now opens with "Two ways to run it" (the hosted MCP server, available now; the Krusgraph Model item in Fabric, whose Workload Hub listing is pending, with its administrator steps on /pilot/fabric), six steps in order with who does each (Entra administrator, Fabric administrator, data lead) and the error `kind`s a missing step answers with (consent and the app's delegated permissions read from `access.py`; capacity and workspace role; the tenant settings from the table; connect and the synthetic sample with `start` `sample=true`, or the item's self-check; workspace, source and schema with the check against the rows; dry run, create and `verify_build`), and "What Krusgraph never does". `tenant_settings.steps()` holds the steps; the stale "Next step" section now says what BL40's dry-run line shows. The page is in the docs menu and linked from the home page's IT question. `tests/test_bl53_pilot_getting_started.py` keeps every kind and tool named equal to the code and checks every link on the page answers.
- Round BL56 (PR #167, backlog U-24): **Editor e2e flows 21 and 25 brought up to AA1 / ED3, and Go to Advanced analytics moves the focus** (23 November 2026). Flow 25 (WB4, keyboard only at 390 px) waited for Recommended analyses in the result view, where ED3 had left only the link "Go to Advanced analytics on the Data product step", and timed out on `main` since `0d1bc31`. It now presses that link with Enter and finds the ranking in the Advanced analytics section; its checks stay (A7, A8, A3, A4 first of 10, Ready / Partly ready / Not ready yet, the notebook download, the not-ready list, the screen reader names, no horizontal scroll, analysis only after the check) and each wait names what it waited for. The editor fix: the link only scrolled, and the button pressed went with the view, so the focus fell to the page's body and a keyboard user started again at the top of the Data product page; `goAnalytics` now waits for the section and puts the focus on its heading (`tabIndex=-1`), which flow 25 checks. Flow 21 (the Data Science starter) still looked for ED3's removed "Created the notebook" sentence after Create (WB8 had made its dry-run check accept either sentence): it now checks the dry run's "runs it only when you choose Run now", the card's "Krusgraph trains no model", the created notebook's Open in Fabric and Run now, and that Create started no Fabric job. After merging `main` (BL36 to BL44) all 29 records of the harness pass, axe-core finds nothing serious or critical, and with the editor fix reverted flow 25 fails with "left the focus on BODY".
- Round BL47: **an older start card folds when the path moved on in a newer card** (23 November 2026, issue #104, second part). The start tool takes `step="latest"`: a read-only answer `{latest: {seq, step}}` from the new `flow_state.latest` (no sequence number taken, nothing recorded, no Fabric call, no coach); the hosted answer's text says it is the card's own check. The start card asks it when its first answer is drawn, when it comes back into view (IntersectionObserver) and when the page is shown again, at most once every 4 s, only where the host runs tools from the card and never while a call of its own runs, and folds to "Moved on: step N" when the flow's number is newer than the one it drew. So a card folds also where two cards cannot share a BroadcastChannel, and a reloaded conversation folds its old cards. One sentence added to the `step` parameter's description. `docs/FLOW-STATE-REPLICAS.md`, `tests/test_bl47_card_fold.py` (with `tests/bl47_card_fold.js` in Chromium). Not yet tried on the phone in claude.ai.
- Round BL46: **security-role candidates in the model dry run, accepted like a key or a link** (23 November 2026, backlog B-24, BL43 follow-up). `create_semantic_model`'s dry run lists the roles `security_roles.candidates` proposes as `role_candidates` (role, column, rule, the tables it filters, why, fits, added; names only, never a row value); nothing is added unless the caller passes `roles=["BUKRS"]`, and the workload build takes the same `roles` on its semantic model output and shows them on the model card. An unknown role is refused with kind `bad_input` before anything is read. Without `roles` the model is unchanged, and a source with no candidate (the shop) answers exactly as before; the hosted tool listing golden gains the new optional argument. `tests/test_bl46_roles_dry_run.py`.
- Round WB6 (part A, needs-gustav; section 5 of `docs/WORKLOAD-TEST-2026-11-17.md`): **the Workload Hub page** (23 November 2026). Three Get started cards instead of one ("Find and prove keys and links", "Build Fabric items from the review", "Next steps with other workloads"), each linking to its docs page; a second At a glance image (the next-steps cards); two card images and the slide are crops of the e2e harness's screenshots on synthetic data (`build_manifest_images.py --from-e2e`). New docs page *Next steps with other workloads* with its screenshot. `compatibleItemTypes` unchanged: SQL databases and mirrored databases are not names Learn documents for the field (n214's check). Not merged until Gustav approves the manifest and its public text.
- Round BL43: **security roles in the semantic model draft, off by default** (23 November 2026, backlog B-24, BL17 follow-up). `semantic_model.draft(..., roles=[column])` adds BL17's row-level role and the `security_user_map` table with its "fill this in" note; the summary's `security_roles` says what was added and what not (a role whose tables are not all in the model is left out). Without `roles` the model output is unchanged. `tests/test_bl43_model_roles.py`: unchanged by default, BUKRS on the SAP demo gives one role that model_compare's reader parses, the shop gives none.
- Round BL44: **the guided path's state survives a second replica** (23 November 2026, issue #104, first part). With `KRUSGRAPH_REGISTRATION_STORE` set (the hosted service) `flow_state` keeps each flow as one record of kind `flow` in the registration store (Azure Table Storage), under a hashed key, written back with `If-Match` and retried when the other replica wrote in between; sequence numbers are per flow. Without it, memory as before. `docs/FLOW-STATE-REPLICAS.md` (the choice: a shared store, not state in the card's arguments, which WB15 had to leave). `tests/test_bl44_flow_state_store.py`: two module copies sharing only a store replay the taps to the same state as one. The card-fold part of #104 is still open.
- Round BL42: **Dataverse `$metadata` fed to the plan** (23 November 2026, backlog I-43, BL25 follow-up). New `dataverse_meta.plan(schema, model)`: the keys and plain lookups a `$metadata` file declares go into `infer.plan` as keys and confirmed links with the rule "Dataverse metadata", as CSN's do, and `validate_plan` counts them; multi-table lookups and many-to-manys are listed in `plan.dataverse`, not applied; a key the caller gives wins. `krusgraph plan --dataverse-metadata FILE` (a local file, never a URL) adds the report to its JSON. `plan.summary()` says what was declared. Hosted wiring (Files in the lakehouse) is the next step. `tests/test_bl42_dataverse_plan.py`; the CSN and BL25 tests are unchanged.
- BL41 (backlog C-36): the chat's check card shows the read-only query behind every counted number (receipt.build, BL1), not only behind a failure, with a "Select" button beside it and one line on what the queries are; `fabric_backend/receipt_card.py`, `tests/test_bl41_receipt_card.py`. The copy-to-clipboard and "Download notebook" buttons of the brief are not built: the card's rules ban `navigator.` and `url(` (tests/test_n119_mcp_apps.py), and loosening them is Gustav's decision.
- Round BL39: **validate_plan's summary says the one count** (23 November 2026, backlog C-31, BL3 follow-up). The hosted `validate_plan` answer's `summary` is now `counts.summary`'s sentence ("Keys: 5 of 6 hold, 1 fails. Links: 2 of 7 hold, 5 fail."), the same the review, the receipt and the cards say, with what followed the counts kept after it (checked n of m, the time budget). Before, it wrote its own numbers: on the planted-faults shop "5 of 7 relationships hold" where a link to a table whose key is not unique fails, and with max_items "2 of 2 keys" where 15 of 17 were not counted. One golden answer (three summaries) and two tests' expected text and sizes change. The local `mcp_server` and the CLI keep `evidence.validate`'s line for now. `tests/test_bl39_tool_counts.py`.
- Round BL40: **the dry run names the tenant settings; Schedule shows its draft** (23 November 2026, backlog C-29, B-26). On the guided path's dry-run step, `needs` is one line of at most 25 words from `tenant_settings.dry_run_line`: the settings the dry-run outputs need, by short name, and that they were not checked (the live value takes a Fabric admin); it never blocks, and says "could not check" if the line itself fails. In the closing step, "Schedule it" carries `schedules.draft`'s preview (the pipeline daily at 02:00 UTC from tomorrow, the model's refresh as its last step, placeholder ids) and creates nothing. Taps to the dry run unchanged (measured with `tools/smooth_measure.py`). `tests/test_bl40_dry_run_settings.py`.
- Round BL38: **a data contract beside the product, from the counted checks** (23 November 2026, backlog P-29). New `fabric_backend/data_contract.py`: `draft(plan, validation, counted_on=...)` writes an Open Data Contract Standard v3.1.0 contract (columns and types, primary keys, links as foreign keys, one SQL quality rule per counted key and link with `mustBe: 0`, the counted value, date and passed or failed), keys and links not counted as "declared, not counted", header amounts as a text rule; no row value, byte-equal on two runs, no new dependency. `docs/DATA-CONTRACT.md` with an example on the planted-faults shop. The ODCS JSON schema is vendored as a test fixture (Apache 2.0; THIRD_PARTY_NOTICES.md). `tests/test_bl38_data_contract.py`.
- Round BL36: **the evidence register after the workload rounds of 23 November** (backlog C-24, C-25). Five claims added, E29-E33, each with its file, text and test (class U, 23 November 2026): one correlation id per workload request (WB8), a CSN from the editor never logged (WB5), Load SAP demo data creates one notebook and never runs it (WB5), the pilot self-check only reads (WB9), the licence check gates nothing while off and only Create while on (WB7). `docs/TRUST.md` states the last four in its tables. `docs/MISSING-EVIDENCE.md` is unchanged: none of its rows is proved by these rounds, and nothing is called live (none of them is deployed yet).
- Round WB8: **a correlation id per workload request, and an accessibility check over every step** (23 November 2026). (1) Requirement 2.4: the editor sends a fresh `x-krusgraph-correlation-id` with every engine call; the engine keeps it (or a new UUID when missing or malformed) for the whole request, writes it as `cid` on every log line, returns it in the answer's header and as `correlation_id` in every error, and logs Fabric's `ActivityId`/`RequestId` beside it when Fabric sends them (Microsoft Learn, WDK and Extensibility Toolkit supportability pages; the toolkit's frontend-to-backend calls carry no Fabric id). The editor's error bar shows it as *Reference for support*. `docs/OPERATIONS.md`: confirming the 30-day retention live and finding one request by its reference. (2) Requirement 2.9: axe-core (WCAG 2.1 A and AA) runs after every step of the e2e harness on every page a flow opens, light and dark, desktop and 390 px; serious or critical findings fail the run. It finds none; Fluent UI's Tabster focus guards (`data-tabster-dummy`) are counted apart. Flow 21's check follows ED3's sentence. `tests/test_wb8_correlation.py`, `correlation.test.tsx`.
- Round WB6 (part B, F7 in `docs/WORKLOAD-TEST-2026-11-17.md`): **Onto on the item's first screen** (23 November 2026). The kit's check-mark picture (`EditorEmpty.svg`) is replaced by Onto, the 3D figure the editor's other screens use, with one plain sentence (`stepWords.ONTO_EMPTY`); the figure is decorative (`alt=""`), the sentence is text, and with the mascots off neither shows (the title and first line say the same). The n225 phone fixtures are refreshed for the two new CSS rules. `emptyOnto.test.tsx`.
- Round WB7: **the Marketplace licence check, ready to switch on and off by default** (23 November 2026). A Create (dry_run=false) on the workload's `/starter`, `/sap-demo` and `/catalog` now counts as writing, like `/build` and `/product` retire: refused with `kind: upgrade` once the trial has ended without a subscription (`billing.CREATE_ROUTES`), and under `KRUSGRAPH_ENTITLEMENTS` without the trial as well (the same licence gate as `/build`). Dry runs, reads and `/run` stay free. The editor's error bar shows a refused Create as a warning with a *Subscribe in Microsoft Marketplace* link (https only). `docs/MARKETPLACE-SETUP.md` section 5a: the settings for a test revision and the DEV offer test, step by step; production keeps `marketplace`, `entitlements` and `trial` false. `tests/test_wb7_marketplace_gate.py` (webhook lifecycle to engine on every create route, trial start and end, flags off), `upgradeLink.test.tsx`.
- Round WB9: **the pilot pack** (23 November 2026). A self-check on the item's first screen, *Is everything ready? Check this workspace* (`SelfCheck.tsx`, `POST /workload/v1/selfcheck`, `workload_api.run_selfcheck`): admin consent (the permissions on the user's token), a Fabric capacity (List Workspaces' `capacityId`), access to the workspace's items and a lakehouse, each OK or Missing in one sentence; the tenant setting for unvalidated workloads is said to be unknown, since no documented API reads it without a Fabric admin. Read only. `docs/PILOT-DAY.md`: Krusgraph's checklist for a pilot day (tenant id, Selected tenants and the ~10 minutes, the self-check, a 30-minute session on the shop sample or SAP demo data, notes kept privately). `tests/test_wb9_selfcheck.py`, `selfCheck.test.tsx`.
- Round WB5: **SAP in the Model item** (23 November 2026). (1) A CSN file chosen in the review (`csnUpload.ts`, `SapViews.tsx`): read in the browser, checked (a `definitions` object and a version marker, at most 5 MB), kept only in the item's source.json and sent with review and check as `csn_upload`; the engine checks it again, uses it like a CSN in the lakehouse's Files (`csn_onelake.from_upload`, reported as "a file uploaded in the editor") and never logs it. (2) The SAP fields in plain words under the review (`mirroring.sap_fields`): only what the SAP pack documents, a key column ("part of the key"; MANDT "SAP client: part of every key and every link") and a link column with its link's role ("links to the customer"); fields the pack says nothing about are left out. (3) Load SAP demo data, for a source without SAP tables: `POST /workload/v1/sap-demo` creates the sap_demo36 generator notebook (dry run, then Create with the confirm value), never runs it; the notebook writes nothing until DRY_RUN = False and refuses dbo, sap_silver, sap_gold. `tests/test_wb5_sap_item.py`, `csnUpload.test.ts`, `sapFields.test.ts`.
- Round AA1: **from the feature table to a model and predictions in gold** (22 November 2026; Gustav ran the Data Science starter in Fabric on 21 November). ED3's Advanced analytics section on the Data product step shows each analysis the rules recommend on the Data Science card's grain (weekly orders forecast, customer segments, top 10 drivers) in three stages, Feature table -> Model -> Predictions in gold, each with Dry run, Create (as a notebook in the workspace, recorded as `ds_model` / `ds_predictions`) and Download, and once created ED3's Open in Fabric and Run now. The notebooks come from `fabric_backend/advanced_stages.py`'s templates (the editor fills the same ones): a seasonal naive baseline and a scikit-learn regression backtested on 8 weeks, k-means on RFM with k by a stated silhouette rule, a descriptive top 10; MLflow autologging, the model registered, scoring through Fabric's PREDICT into gold with model version and run id on every row. Below 200 orders the editor and the notebook say once that there are too few rows for a model and the feature table is still useful (the shop sample). The semantic model on gold adds a prediction table only when it exists in gold, related on the proven customer key (SAP: the combined key column) or the calendar, with one measure in the display folder `Advanced analytics`, and the report one visual for each. Metrics stay in the experiment ("Open the experiment"): Fabric's REST API has no runs or metrics. `docs/ADVANCED-ANALYTICS.md`, `tests/test_aa1_advanced_stages.py`, `advancedStages.test.tsx`.
- Round DPM1: **the semantic model is built on gold, grouped by data product** (22 November 2026; Gustav on the shop sample's data flow: "ska vi inte använda dataprodukterna för den semantiska modellen?"). When a build has gold views and a semantic model, the gold notebook adds one dimension view per dimension table (`gold.spec(dimensions=True)`; a composite key through silver's combined key column) and the model reads the gold views as a star schema (`semantic_model.draft_on_gold`): each data product of `domains.data_products` is a perspective, its tables carry `Krusgraph_DataProduct` and its measures a display folder of its name, the interface between two data products is a relationship marked `Krusgraph_Interface`, a table in no data product (the shop's audit_log) stays out with one line why, no relationship between two facts, and only onto keys the row check counted unique when it ran. The model annotation names the reserved display folder `Advanced analytics` (round AA1). The data flow card's last column is "Built on gold" with a line from each gold view the model reads; the dry run and the card say what the model reads in one line; a model without gold says "bronze ... no gold views in this build". The silver boxes say "key checked: N of N unique" when the row check ran (the demo and the editor's Check against the rows), "not checked" only when it did not. `docs/MODEL-ON-GOLD.md`, `tests/test_dpm1_model_on_gold.py`.
- Round SM7: **combine SAP + CRM in one data product** (21 November 2026, docs/SMOOTH/PLAN.md row 6). New `fabric_backend/combine.py`: match rules M0-M2 between the sources' customer tables (DP1's catalog), counted on the rows; on a plan over several schemas Check says the counts in one line, Decide asks Accept the match / Keep them apart (kept in the flow state), and with an accepted match the semantic model dry run has facts from both sources sharing one `dim_customer`, no link between facts, with the gold SQL. Create of the combined model, schema shortcuts, M3 and the gold in the pipeline are issue #152. DP2's coverage reads each schema's own pack.
- Round BL35: **workspace roles and sensitivity labels proposed, dry run only** (`docs/WORKSPACE-ACCESS.md`, 21 November 2026, backlog B-25). `fabric_backend/workspace_access.py`: `propose(outputs, groups)` gives per built item the least workspace role each placeholder group needs (data engineers Contributor, report readers Viewer, access managers Member; Admin never), with the Learn row it rests on, and one role per group for the workspace; `request_bodies` writes the Add Workspace Role Assignment body per group with the group's id left for a person (needs `Workspace.ReadWrite.All`, not asked for today); `labels` says per item whether a sensitivity label is inherited (the report from its semantic model upon creation; the Direct Lake model not from its source; the rest not stated), always set by a person, never by Krusgraph; `markdown` is the dry-run text. Nothing is sent or written; not wired into the dry run yet (after the chain). `tests/test_bl35_workspace_access.py`.
- Round BL33: **one count everywhere: the receipt, the counts, the daily rules and the receipt notebook agree** (21 November 2026, backlog C-31). `tests/test_bl33_one_count.py` runs the plan and validate_plan once on the synthetic `shop`, `shop_faults` and `sap_demo` samples and feeds the same answer to `counts.summary`, `receipt.build`, `health.daily_rules` and `receipt_notebook.cells`: the same keys and links by the same ids, each number equal everywhere, every receipt statement and notebook cell giving its stated count back, every daily rule passing on the rows it was made from. One mismatch found and fixed: when validate_plan stopped at `max_items` (or scope or time), `counts.summary` said the items it did not reach were not counted, while the receipt (and so the notebook) and the daily rules left them out without a word. `receipt.build` now lists them as not counted, with no number and no statement, and `health.daily_rules` lists them under `not_rules`; both take the list from `counts.summary` (`receipt.not_reached`).
- Round BL30: **`/scores`, the regression corpus's numbers on the site as they are** (21 November 2026, backlog C-09). The page reads `docs/scores.json` when it is opened (never rewrites it) and shows per corpus the keys right, wrong, missed and extra and the links found, missed and wrong, the misses next to the hits; it says the corpora are synthetic rows or public schemas and links `docs/SCORES.md` for how to run them again, and gives the commit and date of the numbers from git in a full clone or the file's history on GitHub otherwise. In the sitemap, not yet linked from the home page or /trust. The image carries the package only, so a deployed build says it does not carry the file until `docs/scores.json` ships with it. `tests/test_bl30_scores_page.py`.
- Round BL31: **why the deploy of `48f735d` failed, and the deploy checklist brought up to date** (`docs/DEPLOY-NEXT.md`, 21 November 2026, backlog C-01, issue #135). The failure was a one-off timeout of GitHub's OIDC token service in `azure/login`, before any Azure call; every later tip of `main` deployed, and `main` up to `27ea969` is live as build `src-bc278814ec357d5d` (21:15 UTC), so this heading's "not yet deployed" no longer holds for the lines above it at that time. Docs only; the troubleshooting table and a proposed `azure/login` retry for `docs/AUTO-DEPLOY.md` wait in PR #150 (needs-gustav).
- Round SM6: **write to the right lakehouse** (21 November 2026, docs/SMOOTH/PLAN.md row 5). `target_lakehouse` and `gold_lakehouse` on `create_pipeline`, `create_silver_notebook` and `create_gold_views`: with one lakehouse per layer (`bronze_lh`, `silver_lh`, `gold_lh`) the silver notebook goes to `silver_lh` and reads the source through its OneLake path, and the gold views and the check go to `gold_lh` and read the silver tables by their three-part name. `create_semantic_model` and `create_ontology` take `target_lakehouse` and read the silver tables there; `create_data_agent` reads the layer's lakehouse. Start passes them when the names say so, and the dry run says "silver → silver_lh, gold → gold_lh". Without the new parameters nothing changes. Tested on the synthetic fixture only; not yet run in Fabric.
- Round BL29: **a dated quality line and stable tags in the catalog draft** (`docs/CATALOG-ACCELERATOR.md`, 21 November 2026, backlog P-15). Every description `fabric_backend/catalog.py` drafts for the OneLake catalog now ends with one line from `counts.summary`, kept whole when the text is shortened: "Quality checked 2026-11-21: keys 6 of 6 hold; links 7 of 7 hold." (ISO date, counts only, no row value, no column name), or "Quality: not checked yet." without a check. The tags come from a fixed, documented set (`Krusgraph`, `krusgraph-checked`, one per knowledge pack such as `krusgraph-sap`, `domain: <name>`), never with a date. The draft answer gains `quality` and `tag_set`. Nothing is sent.
- Round BL25: **keys and links from the customer's own Dataverse `$metadata`** (`docs/DYNAMICS365.md`, "Keys and links from your own `$metadata`", 21 November 2026, backlog I-43). `fabric_backend/dataverse_meta.py` reads a Dataverse Web API CSDL `$metadata` file the customer exports: entity keys (inherited through `BaseType`), lookups from `NavigationProperty` with `ReferentialConstraint` on the column Link to Fabric lands (`_customerid_value` as `customerid`), multi-table lookups as filtered links on their type column, many-to-many listed and not applied. The output has the CSN reader's candidate shape, marked "declared by Dataverse metadata, not counted", with what does not map to the lake. Reads a file only, refuses a URL; unit tests on a synthetic `$metadata` against the synthetic Dynamics 365 demo (`tests/test_bl25_dataverse_meta.py`). Not fed to the plan yet (next step, touches `infer.py`).
- Round BL27: **schedules drafted, the pipeline's daily run and the model refresh after it** (`docs/SCHEDULES.md`, 21 November 2026, backlog B-26). `fabric_backend/schedules.py`: `draft(outputs, timezone, time)` gives the Fabric Job Scheduler body for the pipeline's daily run and the semantic model refresh as the pipeline's last step after the check (or a Power BI refresh schedule when there is no pipeline), with the reason, the Learn pages and the delegated scopes per call marked against what the app has; `preview` says each in one short sentence. A dry run only: nothing is sent, and Create does not use it yet.
- Round BL23: **the pilot scan notebook, names and counts only** (`docs/PILOT-SCAN.md`, 21 November 2026, backlog S-04, I-35). `fabric_backend/pilot_scan.py` builds a plain-Python Fabric notebook (no `%pip`, no network) that reads the Spark catalog of the attached lakehouse(s): databases, tables, column names and types and one `COUNT(*)` per table, names the tables a knowledge pack knows by name, links tables by name and suggests the 20 with the most links, and writes one JSON and one markdown file to `Files/krusgraph/pilot-scan/`. No row values. Tests run the cells on a fake catalog with the synthetic SAP demo and shop. Not yet run in Fabric (a founder step).
- Round SM5: **several lakehouses in one workspace** (21 November 2026, docs/SMOOTH/PLAN.md row 4). A synthetic fixture, `tests/fixtures/multi_lakehouse.py`, holds six lakehouses (one per layer, one per source, one product lakehouse with the sources as schemas). Start suggests the source by name rules (L1: the one raw layer, such as `bronze_lh`; L2: the one product lakehouse) and takes it like a single option, so layout (a) starts on "mlh_demo › bronze_lh › sap ✓" with no extra tap. `schema="sap+crm"` plans several schemas of one lakehouse in one plan, tables keyed `schema.table`, one pack per schema, and the join check counts a link across the schemas on one connection (`fabric_backend/multi_schema.py`). Writing to other lakehouses and combining sources come in SM6 and SM7.
- Round BL21: **`krusgraph demo faults`, the planted-faults walk as one command** (`docs/demo/PLANTED-FAULTS-WALK.md`, 21 November 2026, backlog C-37, C-38). Builds the synthetic `shop_faults` sample in memory, runs the plan and `validate_plan`'s checks, and prints per planted fault what was planted, what Krusgraph said (its own answer, not expected text) and the receipt SQL that counted it; F5 (currency) prints "not found yet". JSON when piped. Read-only, offline; `tests/test_bl21_demo_faults.py`.
- Round BL19: **the receipt as a notebook the customer runs** (21 November 2026, backlog C-36 next step, P-27). `fabric_backend/receipt_notebook.py` turns a receipt into `krusgraph-receipt.ipynb` (nbformat 4): per number a markdown cell with the sentence and a code cell that runs its Spark SQL statement (`receipt.build` with the Databricks dialect) with `spark.sql` and prints "stated N, now M, same" or "changed", and a summary cell. Plain Python, no `%pip`, no import, no write, no row value; nothing is uploaded. Every cell ran against a fake `spark` over SQLite with the synthetic shop and SAP demo, and a planted extra row prints "changed" (`tests/test_bl19_receipt_notebook.py`); not run in Fabric yet. `docs/RECEIPTS.md` says how a buyer imports and runs it; the download in the card and editor is the next step.
- Round DP2: **data products suggested for any table** (`docs/DATA-PRODUCT-CATALOG.md`, 21 November 2026). `data_product_match.suggest` gives each table no pack knows a catalog data product and role by rules: names in English, German and Swedish (also inside compounds), business-key columns, header and line pairs, and the row counts validate_plan runs; each suggestion has a confidence (high only when the rows confirm it) and its evidence. A coverage answer per process says how many products are present and which questions cannot be answered ("Order to cash: 5 of 7 products present; receivables and payables and payment missing ..."). It appears as `data_products` in plan_backend and validate_plan, as one line on the start card's Check step, and in requirements_draft's RQ-X0 answers. Golden answers on the three pack demos, an invented German ERP, WideWorldImporters, a Swedish schema and random tables (`tests/test_dp2_product_match.py`).
- Round BL17: **row-level and object-level security drafted from the plan** (`docs/SECURITY-ROLES.md`, 21 November 2026, backlog B-24). `fabric_backend/security_roles.py` proposes the columns a role would filter on by name rules and the packs (SAP's BUKRS, VKORG, WERKS, MANDT; Business Central's $Company; a company, region or country column in several tables or a key), drafts a TMDL role per column with a DAX filter through a `security_user_map` table the customer fills in, reaches other tables over counted links only and lists those it does not reach, and drafts object-level security (`metadataPermission: none`) for every column privacy.py flags. The SAP demo proposes BUKRS and VKORG; the shop proposes none. Nothing is written, no row value is read; not wired into the model dry run yet (next step, after the smooth chain).
- Round BL14: **the proven rules as a daily check with history** (21 November 2026, backlog P-27). `health.daily_rules` makes a rule set from `validate_plan`'s answer: each key counted unique stays unique, each counted link's orphans stay at or below the counted number, each counted header amount stays one value per header. `monitor.daily_rules_cells` is a nightly notebook (plain Python, no `%pip`) that appends one row per rule to `krusgraph.health` (check `proven`; rule id, pass or fail, count, time, last run's count; no row value) and posts which rule broke and since when to the existing webhook. Tested on SQLite and a local Spark with a break planted between two runs (`tests/test_bl14_daily_rules.py`); not run in Fabric, and no tool creates the notebook yet (`docs/HEALTH.md` section 6).
- Round SM4: **fewer doors** (`docs/SMOOTH/AUDIT.md` section 11, 21 November 2026). The hosted server lists 16 tools by default instead of 48 (`fabric_backend/tool_listing.py`); the other 32 stay registered and answer when called by name, and `KRUSGRAPH_ADVANCED_TOOLS=1` lists all 48. A card's draft step names its creating tool's dry run; a card with no way on hands back to the Start Krusgraph card at the right step (0 dead ends, from 1). The list of hidden tools is in `docs/DIRECTORY-READINESS.md`.
- Round DBT1: **dbt tests from Krusgraph's checks** (`docs/DBT.md`, 21 November 2026). `dbt_schema(project=true)` also writes `tests/krusgraph_checks/`: a duplicate test on the source per composite key, an orphan test per relationship over several columns (counted as validate_plan counts it), and per header amount that `amount_levels` found (and the pack trap with check `amount_level`) a sum test on the header's mart or a grain test on the line's mart; each file starts with the check it comes from. T-SQL for dbt-fabric, no CTE, no dbt-utils. The rest of the project is unchanged apart from one README line. Verified in unit tests on the synthetic SAP, Salesforce and Dynamics 365 demos in SQLite (`tests/test_dbt1_singular_tests.py`); dbt was not run. `docs/DBT.md` and `docs/demo/DBT-DEMO.md` say how to run the project yourself with dbt-core-mcp, a separate open-source project Krusgraph does not depend on. A spike compares sqlglot and sqllens for mining joins from existing SQL (`docs/spikes/SQL-LINEAGE-SPIKE.md`; report only).
- Round BL10: **measures that respect currency, unit and sign** (21 November 2026, backlog C-16). The semantic model draft keeps every suggested sum within one currency or unit: a currency or unit column in the same table or the document header (WAERK, VRKME, VBRK.WAERK for VBRP, RWCUR for WSL) turns `SUM` into `IF(HASONEVALUE(<currency>), SUM(...))` unless the rows were counted with one value; a price per unit (NETPR, unit_price) is never summed; an amount whose currency is in no table of the model (EKBE.DMBTR) gets no sum; a debit/credit indicator (SHKZG) is noted in the description. `docs/CURRENCY-AND-UNITS.md`, `tests/test_bl10_currency.py`; the benchmark and Salesforce goldens change only by the dropped price sums and the currency guards.
- Round DBTV1: **the dbt flow opens larger in the demo chat** (21 November 2026). The dbt project's flow has the same "Open larger" as the data flow: the same overlay over the page (Back to the chat or Esc returns, the focus goes back to the button), the same boxes with larger text, each still opening its SQL or YAML. One button helper and one overlay in `static/chat-demo.js` now serve both flows. `tests/test_dbtv1_enlarge.py` opens and closes every picture in the chat at 390 px (light and dark) and 1280 px.
- Round ED3, part 1: **Open in Fabric, Run now and Advanced analytics in the Model item** (`docs/SMOOTH/AUDIT.md` section 16, 21 November 2026). Every created item opens in a new tab; a notebook or pipeline Krusgraph created can be run on one click with its state and, after success, the output's first rows (not stored); one line after Create; the stale check said once; starters and analysis notebooks are created in the item's workspace on the data product's lakehouse; Advanced analytics is one section on the Data product step; a same-name lakehouse is reused after a 409.
- Round ED3, part 2: **the Data product step and Publish to OneLake catalog ask once** (`docs/SMOOTH/AUDIT.md` section 12, 21 November 2026). One owner, filled; what the latest Create built is found by its plan marker and added; failed rows point to Fix and finish; the catalog writes only what the data product built (the source is opt-in), never an e-mail address in a description, one grouping and one contract per data product, one description template, writing off said beside the button; the Purview retirement sentence quoted word for word from Learn.
- Round ED2: **Dry run and Create finish or explain once** (`docs/SMOOTH/AUDIT.md` section 10, 21 November 2026). The dry run uses the freshest review and check; the owner is the signed-in person by default, said the same everywhere; with no lakehouse the dry run names the one Create makes, checked against the workspace (a taken name moves to the next free one, said once); outputs are built in order and what is built on a failed one waits; Create stays off with one fix while a known blocker remains; Fix and finish builds only what is missing; an error shared by several outputs is said once; the report waits longer for a new model; this item's own items from an older plan are updated in place; Run once by default; this build's items apart from earlier builds; one grouping of data products everywhere.
- Round BL12: **the evidence register, checked by a test** (21 November 2026, backlog C-24). `tools/evidence_register.py` keeps 28 claims from the README, `docs/TRUST.md`, `fabric_backend/claims.py` and `docs/MISSING-EVIDENCE.md`, each with the file and text that state it, its test, its `docs/LIVE-TEST.md` row, date and class (U unit test, S synthetic run, C customer; no C row yet), writes `docs/EVIDENCE-REGISTER.md`, and `--check` fails on a missing file, text, test or row; `tests/test_bl12_evidence_register.py` runs it.
- Round ED1: **Gustav's editor test, fixed** (`docs/SMOOTH/AUDIT.md` section 9, 21 November 2026). The output cards' Fabric icons are carried in the editor bundle (no broken image); no sentence runs into the next; no "Plan ?"; Choose shows 4 decisions instead of 16 (three ticks and Change), with one line for where silver and gold go and the names shown, not asked; the report says "Built on: <the semantic model above>" by default, with a picker of the workspace's models under Change; Keys and links hides an accept-all at 0, says which items were not checked and why, and says the doubled totals in plain words.
- Round BL8: **SAP tables found with any prefix or suffix** (21 November 2026, backlog C-10). `sap_pack.match` and `pack_table` find a known SAP table with a system id, client, date, version or landing word before or after its name (`ecc_VBAK`, `VBAK_800`, `P01_VBAK`, `bronze.P01_VBAK_prd`), and say why ("VBAK matched as P01_VBAK, prefix P01_"). A table under an unknown name with a pack table's key columns (`MANDT` + `KUNNR`) is reported by the new `sap_pack.recognise` as a suggestion, not applied, so the `sap_renamed` corpus keeps its scores; two tables pointing at one pack table, or a key that fits several, are reported in `Match.ambiguous`, never guessed. No existing SAP test or corpus score changes. Section in `docs/SAP.md`; `tests/test_bl8_sap_names.py`.
- Round SM3: **the same path in the Fabric editor** (`docs/SMOOTH/AUDIT.md` section 8, 21 November 2026). The Model editor uses the chat's five steps and words (Your data · Check · Decide · Dry run · Create) and the same default build (the pipeline with its silver and gold notebooks, the semantic model and the data agent; the API for GraphQL is no longer preticked). The check against the rows runs on its own after Find keys; "Accept all that passed the check" is the only accept-all; Choose shows the three defaults and folds the other six outputs under More outputs; Preview is called Dry run; the drift monitor's "Copy the request for Claude" card is hidden. Open to the dry run: 4 clicks and 2.3 s locally (from 8 and 3.6-3.8 s), flow 26 of the editor's e2e; `tests/test_sm3_same_path.py` reads both surfaces.
- Round SM2: **the start card in five steps** (`docs/SMOOTH/AUDIT.md` section 7, 21 November 2026). Your data · Check · Decide · Dry run · Create instead of nine steps. One usable workspace, source or schema is chosen by the start tool itself ("demo › demo_lh › dbo ✓", Change on tap); Check runs the map, the row check and the doubled totals on its own and says them in one line each; one Dry run everything button runs the pipeline, model and agent dry runs; after Create a closing step offers Open in Fabric, Add a source and Schedule it; the sample has the same dry-run button. Measured locally with `tools/smooth_measure.py` on the synthetic SAP demo: Start to all three dry runs 10 taps and 4.2 s before, 4 taps and 2.8 s after; at most 25 words and 3 buttons plus Next per step; no step scrolls at 390 x 800. The click-through `tests/test_wb15_click_through.py` follows the new path (light and dark); the coach goldens and the hosted listing (the start tool's description) regenerated. Not yet run in claude.ai or Fabric.
- Round BL3: **one count, and "not counted" never reads as passed** (21 November 2026, backlog C-31, C-07). `fabric_backend/counts.py` puts every key and link of a plan in one of four states (holds, fails, no rows to check, not counted) from `validate_plan`'s answer, with one sentence ("Links: 32 of 34 hold, 1 fails, 1 has no rows to check (24 in the plan, 10 the SAP pack lists with a condition)"); a link to a non-unique target never holds. `review.py` writes its totals, check statuses and "Needs attention" from it, so a review can no longer say "Nothing open" with a check not counted (F1 A4, B5, B6, B10). Section in `docs/INFERENCE.md`; `tests/test_bl3_counts.py`.
- Round BL1: **a receipt for every number** (21 November 2026, backlog C-36). `fabric_backend/receipt.py` lists each count `validate_plan` states (keys, links, extended links, amount levels) with the sentence, the exact SQL from the same builders (`evidence.py`, `amounts.py`), the counts, the dialect and the UTC time; `krusgraph receipt` prints it as JSON or as `krusgraph-receipt.md` (`--human`). Tests re-run every statement on the synthetic shop and SAP demo to its stated count and check that no row value is in a receipt (`tests/test_bl1_receipt.py`); `docs/RECEIPTS.md` says how a buyer re-runs one. Not wired into the chat card or the editor yet.
- Round BL5: **planted faults, the shop with five known faults** (21 November 2026, backlog C-37). The new `fabric_backend/shop_faults.py` is the synthetic shop with a duplicate customer key, orphan order lines, an order total on the header of its lines, a link whose values match no row and two currencies in one amount column, each documented with the finding Krusgraph should give. `tests/test_bl5_shop_faults.py` asserts the first four word for word (also through the local `validate_plan` tool) and that nothing else is flagged; the currency fault is not detected yet and the test and `docs/PLANTED-FAULTS.md` say so. New corpus case `tests/corpus/shop_faults.json`; no existing score changes.
- Round BL2: **tenant settings per output, and the getting-started page** (21 November 2026). The new `fabric_backend/tenant_settings.py` lists, per output (lakehouse, notebook, pipeline, semantic model, report, ontology, data agent, API for GraphQL, OneLake catalog write), the Fabric tenant settings it needs, each with its Microsoft Learn page read on 21 November 2026 or marked unverified; `for_outputs` and `markdown` say what to ask the admin for, in order. The live value is not read (the Admin API needs admin permission): every row says "could not be read; ask your admin". `docs/GETTING-STARTED.md` is generated from the module and the new page `/getting-started` (in the sitemap) renders the same; `tests/test_bl2_tenant_settings.py` keeps the three equal. Showing the settings in the dry-run card is the next step, after the SM chain.
- Round DP1: **a catalog of classic data products, and what the packs cover of it** (21 November 2026). `fabric_backend/data_products/catalog.yaml` lists 30 products (customer, sales order, invoice, journal entry, opportunity, subscription ...) with grain, business key, conformed dimensions, measures and their level, typed traps and questions, written from general data-modelling knowledge; `mapping.yaml` places every table of the sap, salesforce, dynamics365 and younium_salesforce packs in it (role, key mapping, confidence, the pack's own evidence) or lists it as not a data product with a reason. `fabric_backend/data_product_catalog.py` loads and checks both and computes coverage per source; `docs/DATA-PRODUCT-CATALOG.md` has the coverage matrix, the gaps per source, the products that need a conformed key across systems, and a design for a rule-based matcher and coverage answer (not built). Data, a loader and tests only: no tool, page or Workload change, no Fabric call; nothing verified on a customer system. `tests/test_dp1_data_product_catalog.py`.
- Round SAPD1: **the SAP full demo, five data products instead of two** (21 November 2026). `sap_demo.tables(full=True)` (and `fabric-backend sap-demo --full`) adds 28 synthetic tables of the SAP pack's procure-to-pay, finance (S/4HANA `BKPF`/`ACDOCA`, cost and profit centers), business partner and pricing (`PRCD_ELEMENTS`) modules to the 17 order-to-cash tables, with planted traps (`EXPECTED_FULL`). `domains.py` names SAP domains of procure-to-pay, finance and pricing; /sources now shows the engine's five SAP data products on the 45-table demo. The 17-table demo is unchanged.
- Round WB4: **Recommended analyses in the Krusgraph Model item** (20 November 2026). Under Next, with other Fabric workloads (and on the Data product page), once a key or link has passed the check, the item ranks the ten SAP order-to-cash analyses of `analysis_plan` (round AP2) on its reviewed plan: a readiness word (never colour alone), one line "Recommended because …", what is missing, and one action. A ready A7, A8 or A3 offers its notebook (Download .ipynb, Copy the code); the rest offer the request to copy into Claude; the not-ready ones say what data would make them ready. New read-only route `POST /workload/v1/analysis` (counts only, nothing created or run, no AI). No Create in the workspace (no create path exists for analysis notebooks); no manifest change. Tests: `wb4Analyses.test.tsx`, `tests/test_wb4_analysis_route.py`, e2e flow 25 on the synthetic SAP sample at 390 px by keyboard; the n225 phone pages regenerated for the new styles. `docs/ANALYSIS-PLAN.md` section 7. Not yet run in Fabric.
- Round CL1: **`krusgraph`, a read-only command line for agents** (20 November 2026). `krusgraph check`, `relationships`, `plan` (validate_plan), `sap` (sap_pack_draft) and `analysis` (analysis_plan) over the local engine, JSON when piped and text with `--human`, stable exit codes 0-6, `--sample sap|sap36|shop` offline, `--folder`, `--columns`, or the ODBC string in `FABRIC_ODBC` (never as an argument). `--apply` is refused; nothing writes to Fabric. Agent instructions in `fabric_backend/skills/SKILL.md`; `docs/CLI.md` on how it follows HKUDS/CLI-Anything's harness conventions and sits next to Microsoft's `fab`; a CLI-Hub entry drafted in `docs/drafts/cli-hub-entry.md`, not submitted. The server is unchanged; no new dependency. `tests/test_cl1_cli.py`.
- Round WB14: **Save to lakehouse Files, behind a switch that is off** (issue #108, 20 November 2026). Beside Download and Copy of every generated file the Model editor can write the file to `Files/krusgraph/<item name>/<file>` in the lakehouse the item targets, through OneLake's DFS API as the signed-in person (delegated Azure Storage `user_impersonation`, asked of the Fabric host). A dry run shows the full path first; a file already there is replaced only after Replace; without the permission the editor says so and Download keeps working; the console gets the status and OneLake's request id only. On only with `KRUSGRAPH_ONELAKE_SAVE=on` on the hosting server; no manifest change. `docs/ONELAKE-SAVE-SETUP.md` has the permission, Gustav's Entra click-list, the test on demo_lh and how to turn it off. Tests: `onelakeSave.test.tsx`, `tests/test_wb14_onelake_save.py`, e2e flow 24. Not run against Fabric.
- Round DIR1: **the hosted connector against the Claude connector directory's review criteria** (`docs/DIRECTORY-READINESS.md`, 20 November 2026). Every tool answer used to tell the model what to do (the Coach block's "Say in one short sentence ... Offer one next step", the lead's "For the assistant, not for the user: please do not repeat", next steps such as "run verify_build with ..."), and the server's instructions did too; now answers, next steps and instructions state options and facts for the user ("Possible next step for the user: ...", "Verify what was built (verify_build with ...)") and leave the choice to the user and Claude. The cards' buttons still call the tools through the host bridge. New `fabric_backend/directory.py`: the last pass over every answer (an instruction to call a tool said as an option; an answer past 40,000 characters folded, its longest texts and lists shortened with a `folded` note). Largest text a model reads: 152,344 characters before, 44,830 after (33-table WideWorldImporters schema); SAP demo 63,824 to 41,772. Fixed: `review_plan` on a large schema answers with groups of tables instead of refusing; `plan_backend` with a `detail` that is not a string answers `bad_input`, not `unexpected`. New: `tools/directory_measure.py`, `tests/test_dir1_directory_readiness.py` (titles and annotations, no imperative to call a tool in any description or answer, every tool on valid input, sizes). Nothing was submitted to the directory and the listing was not edited; no Fabric tenant was read or written.
- Round SM1: **the guided path measured, and the direction for the next rounds** (`docs/SMOOTH/`, 20 November 2026). AUDIT.md walks the path in the chat card and in the Model editor on the synthetic SAP demo and shop: 10 taps and 4.2 s (local, fake host) from Start to the three dry runs, of which 6 taps answer nothing; the dry-run step shows 151-193 words and scrolls at 390 px; the editor needs 9 clicks and preticks only API for GraphQL; 48 tools, about 15 needed by default. MULTI-LAKEHOUSE.md: one lakehouse per layer or per source cannot be written to or combined today (a source lakehouse writes into itself; one source per model, ontology and agent); schemas in one lakehouse work one at a time. COMBINE-SOURCES.md designs SAP + CRM in one data product by counted rules; PLAN.md orders SM2-SM9 with measurable done-lines; PRINCIPLES.md is the list every UI round checks. Fixed: the shop sample's steps 4, 5, 7, 8 and 9 each say their own sentence (step 7 said step 6's). New: `tools/smooth_measure.py`. Nothing was run in claude.ai or Fabric.
- Rounds W12 and MOD1: **the workload package builds as `Krusgraph.Modeler` by default** (PR #26, opened 16 November, brought up to date with `main` and merged 20 November 2026). `workload/scripts/build_package.py` takes the name from one constant, `WORKLOAD_NAME`; `Org.Krusgraph`, the live development workload, is built with `--name Org.Krusgraph`, and the Dockerfile's fallback stays `Org.Krusgraph`. The new `workload/scripts/validate_package.py` checks a `.nupkg` offline (parts, name, version, the kit's XSDs, the publishing fields). CI's workload job builds, validates and keeps `Krusgraph.Modeler.1.0.<N>` as an artifact on every push to `main`, with no repository variable; `.github/workflows/workload-package.yml` (WP1) now builds `Org.Krusgraph` explicitly, so the two never offer packages for the same name. `docs/MODELER-GO-LIVE.md` has the 19 November upload result (the package passed Fabric's checks up to the name registration, which waits on Microsoft), the admin path and the download steps. Nothing was uploaded or registered.
- Round WB15: **one living start card, after Gustav's second phone test of 19 November 2026** (`docs/CHAT-TEST-2026-11-19.md`,
  second section). The guided path had regressed since 12 November: a new card after every choice, two numberings ("of
  9" and "of 8"), small mascots and much text. Now a card button runs the next step inside the same card; one usable
  workspace, source or schema comes chosen with Next on (A); one numbering, "Step N of 9", in the card, the Coach block
  and the lead (B, F); a card that hands a step to the chat folds to "Moved on: step N" (C); the lead asks Claude not to
  repeat the card (D); decisions are ordered by tap in a shared in-memory state (`flow_state.py`) and the buttons are off
  while a call runs (E); every building tool leaves a rejected link out and says so ("23 relationships; 1 left out by
  your decision") (G); the cards send plain words only, never a tool call (H); step 9 suggests the names and confirms
  them (11). Per step: the mascot at the top, one sentence, two or three buttons, Next, and one Details fold. Tests:
  the required click-through `tests/test_wb15_click_through.py` (390 px, light and dark, synthetic SAP demo); older card
  tests follow the new numbering and layout; the coach goldens regenerated. Not yet run in claude.ai.
- Round AP3: **`analysis_plan` counts customers on Fabric** (19-20 November 2026, the first live run of the analysis pack, `docs/LIVE-TEST.md`). The per-customer count named a column `top`, a reserved word in T-SQL, so it failed on the SQL analytics endpoint and A8 said "Only 0 customers"; the column is renamed, and a count that did not run is no longer read as zero (A8, A4 and A3 say which count did not run). `analysis_notebook_draft`'s "not ready" error now hints at `analysis_plan` and `land_next` instead of the keys. Tests: `tests/test_ap3_analysis_live.py`.
- Round RQ1: **`requirements_draft`, a pasted requirements list matched to the checked SAP data by rules** (19 November
  2026). A list the business wrote (for example one Copilot summarised in a Copilot Workspace; nothing is read from the
  Workspace, whose content Microsoft Learn documents no API for) is read one requirement per line (R1, R2 ...) and
  matched by fixed English and Swedish word lists, the SAP pack's table names and a small field glossary, with no AI:
  answerable now, answerable with a trap (a header amount that repeats on every line, a join with rows that point at
  nothing, quantities in several units), missing data (the table or field named: LIKP.WADAT_IST, BSID, VBAP.WAVWR) or
  unclear (one question). Each answerable one gets a T-SQL query starting with its id, the counted evidence from
  validate_plan and the tables for `gold_views_draft` and `semantic_model_draft`; `create_data_agent` takes the same list
  as `requirements=` and adds the answerable ones as example queries. `sample=true` runs it offline on the synthetic
  SAP demo. Read-only, never a row value (a test checks every answer against the demo's rows). On the build card with
  the next steps as buttons (390 px, light and dark). 48 tools (37 read-only); the read-only listing cap 81 500 -> 83 000
  characters, deliberately. Docs: `docs/REQUIREMENTS-TO-FABRIC.md`, `docs/demo/REQUIREMENTS-DEMO.md`. Tests:
  `tests/test_rq1_requirements_draft.py`, golden `tests/golden/rq1_sap_demo.json`. Not yet run against a live workspace.
- Round WB3: **every review decision in the Model item is saved without Save** (F6 in
  `docs/WORKLOAD-TEST-2026-11-17.md`, the founder's yes of 18 November 2026). Accept, reject, a key or a link and Accept
  all are saved to the item's definition a moment later; the line says Saving… and Saved; a save Fabric does not confirm
  is tried once more, then one sentence says so and Save still saves the decisions. An autosave never starts Create.
  **Look for leftovers** words ids that are not GUIDs for a person (F5). PR #99; e2e flow 23.
- Round WB2: **every output that reads silver or gold reads the schemas the pipeline wrote** (issues #54 and #55, from
  LT1 in `docs/LIVE-TEST.md`). The semantic model, the ontology and the data agent take `silver_schema` (the agent also
  `gold_schema`), else the schemas the source's Krusgraph pipeline sets in its notebooks' parameter cells (`pipeline=`
  names one; pipelines that disagree are never guessed between), else `silver` and `gold`; the answer says where the
  schema came from. `verify_build` reads a pipeline's notebooks first and rebuilds the dry run with their
  `SILVER_SCHEMA` and `GOLD_SCHEMA`, so `sap_silver`/`sap_gold` no longer make every notebook "differs"; it also takes
  `silver_schema` for the model. The Model editor's build and verify requests take `silver_schema` and `gold_schema`
  and pass them to the dry run and to Create alike (no field in the editor yet). After `create_pipeline` the next steps
  name a semantic model only when its description carries this plan's marker, which `create_semantic_model` now
  writes. A wrong `tables=` gets a hint about `tables=` instead of keys. New module `fabric_backend/layer_schemas.py`
  (rules only); tests in `tests/test_wb2_layer_schemas.py` with `sap_silver`/`sap_gold` and with the defaults.
- Round WB1: **gold keeps one row per silver row on the SAP path, on Spark 3.5 and 4.0** (F8 in
  `docs/WORKLOAD-TEST-2026-11-17.md`). A gold view's join rule now counts SAP's initial value (a blank, and zeros only in
  an optional field) as no reference, as silver has since AP2: `sap_gold.sap_vbpa` dropped every partner row with a blank
  `KUNNR` or `PARNR` (all five of the demo's), on any Spark; the check notebook's row count caught it. The Salesforce
  pack's views get the same rule. The failure F8 reported on PySpark 3.5.3 was the test's own `SELECT * EXCEPT`, which
  only Spark 4 parses; no join repeated a row. New: the SAP demo through silver, gold and the check notebook on a local
  Spark, and CI's notebooks job on PySpark 3.5.3 with Python 3.11 (Fabric Runtime 1.3) next to 4.0.1. SAP gold built
  before this needs a regenerated gold notebook run again.
- Round CO1: **the coach: one guided path, said like the home page's demo chat** (`docs/COACHING.md`). Every card shows
  "Step N of 8: <stage>" and one mascot line in plain words, one primary button and at most two others, with rule codes
  and the table of checks under Details; every tool result's text carries a short Coach block for the host model;
  "help me with my SAP data in Fabric" starts the path. Fixed rules in `fabric_backend/coach.py`, no LLM.
- Round WB13: **the chat cards after Gustav's phone test of 19 November 2026** (`docs/CHAT-TEST-2026-11-19.md`, issues
  #66, #71, #76 and #89-#93). Every card reports the height of its content, also after a section opens or closes
  (`mcp_apps_size.py`); the check results travel into the review and each card says what its numbers count; every
  card ends with the one most useful next step first, chosen by fixed rules from the plan state (`next_rules.py`);
  step 6 of the start card asks about each open link on your own data, with review_plan's evidence; a map of more
  than eight tables is drawn small first with "Show the map"; the Turtle file sits behind "Show the ontology file";
  the next-step buttons come right after the summary; step 1 says what each workspace holds where documented APIs say it.
- Round DA2: **data agent topics and example-query templates from checked joins.** `create_data_agent` now also writes
  one topic file per business area (Fabric preview, SQL sources on the preview runtime; Staging - Upload Datasource
  Topic) with the tables, what their fields point at, the joins validate_plan counted with their match rates, and the
  known traps (a header total that doubles over its lines), and one example query per checked join with comments where
  a customer, a period or another filter goes. Rules only, no AI; dry run by default; only `krusgraph-*.md` topic
  files are written, nothing is deleted. Unit-tested; not tested live. Sources and the parts that stay design:
  `docs/DATA-AGENT-TOPICS-TEMPLATES.md`. The Domains REST calls Krusgraph prepares were checked: none uses the removed
  preview version.
- Round FA1: **`app_readiness` for a semantic model**, before an app is built from it in Power BI Desktop for Apps
  (preview). With `semantic_model` (read with getDefinition, TMDL), the tool checks tables, measures, format
  strings, relationships, keys and the date table, and names what Fabric's API cannot read (Build and Read permission,
  three tenant settings, a workspace on Fabric capacity). Each check says whether it rests on a Microsoft Learn page
  (linked), on Krusgraph's own rule, or on nothing Microsoft documents. The Model editor's next steps add "Build an app
  in Power BI Desktop for Apps" (guide only) once a semantic model is built. Sources: `docs/APP-READINESS-MODEL.md`.
- Round AP2: **the analysis pack, phase 1** (Gustav's yes of 18 November 2026 to the design's phase 1). Two new tools,
  local and hosted: `analysis_plan` ranks ten SAP order-to-cash analyses by deterministic rules over the plan and counts
  of the rows (never a value; no AI), each with readiness ready/partial/missing, a score, "Recommended because …", what
  is missing, the tables and columns used and the next step, plus `land_next`; `analysis_notebook_draft` writes the
  Fabric notebook for A7 forecasting, A8 RFM segmentation or A3 ABC/XYZ, wired to those tables, with a data check and
  every run logged to an ML experiment (MLflow; AutoML for A7, k-means for A8); it creates and runs nothing. Rules as
  data in `fabric_backend/analysis/o2c.json`. New `fabric_backend/sap_demo36.py`: a seeded synthetic SAP demo with the
  same 17 tables over 36 months (300 customers, 500 materials), as a Fabric notebook (dry run by default, writes only
  its own schema, default `sap_demo36`) and a small CSV sample in `examples/sap_demo36/`. Read-only listing cap raised
  from 75 900 to 81 000 characters for the two tools. `docs/ANALYSIS-PLAN.md`; tests `tests/test_ap2_*.py`, goldens
  `tests/golden/ap2_*.json`, a PySpark case in `tests/test_spark_notebooks.py`. Not yet run in Fabric.
- Round AP2: **a blank partner field in SAP data is no reference, not an orphan** (found 18 November 2026 in the live demo run of
  `sap_lt1_pipeline`, where the silver notebook quarantined 5 `sap_vbpa` rows whose `KUNNR` or `PARNR` was blank). The
  silver notebook (and `silver.simulate`) and the pipeline's check notebook now count a NULL, a blank (`''` or spaces) or,
  where the SAP pack marks the relationship `optional` (VBPA -> KNA1, VBPA -> KNVK, KNVK -> KNA1/LFA1, the `ADRNR` links
  to ADRC), a value of zeros only as "no link" for SAP pack relationships, as `validate_plan` already did for blanks; it
  counts the zeros the same way now. Only a set value without a parent row is quarantined: the item of order 0000000009
  without a `sap_vbak` header still is. `tests/test_ap2_blank_partner.py` and a PySpark case in
  `tests/test_spark_notebooks.py`.
- Round WB11: **more Fabric item icons in the Model editor** (Gustav, 18 November 2026). The icons n184 put on the
  output cards, from Microsoft's `@fabric-msft/svg-icons@12.0.0`, now stand beside every Fabric item type the editor
  names: the next steps' cards (workload and item types at the top left), the Data product page's Built list, Retire,
  the catalog's "What would be written as you" and the source and target buttons. Item icons only, always beside the
  type's name, `alt=""` there; API for GraphQL and Activator use the package's generic item icon.
  `docs/WORKLOAD-DEV.md`, section 13.
- Round WB10: **Gustav's live test of the Model item in Fabric, 18 November 2026: the catalog step's owner, counts,
  dates and descriptions** (issues #58-#61). The owner field is the Data product page's people picker with Me, has
  autocomplete off and refuses an item's name (editor and engine). Every key and link count on the page comes from the
  check recorded in the item, with links between data products stated separately, and every sentence states that
  check's time. The catalog keeps each item's own first sentence and appends the data-product sentence; items
  Krusgraph did not build are offered unticked. `docs/WORKLOAD-TEST-2026-11-17.md`, section 8.
- Round WB10, next steps (issues #62-#64): the Data product page says "No pipeline built for this data product" and
  points to the Data Factory step; the Data Factory card says what is left when the silver notebook is built and ticks
  only that; the Data Science starter has Dry run, then Create of the notebook in the workspace (never run by Krusgraph).
- Round WB12: **The start cards in claude.ai, after Gustav's chat test of 18 November 2026** (issues #66-#77,
  `docs/CHAT-TEST-2026-11-18.md`). Step 6 has Accept, Reject and Skip per open decision with the counted evidence
  (share of values found, distinct values), the decision travels into steps 7-9, and Next is secondary until every
  decision is answered or skipped. Sums are formatted (`fabric_backend/number_words.py`: thousands grouped by a thin
  space, two decimals, the factor such as "about 13.6x") with one plain sentence, and validate_plan's fan-out sums are
  rounded where they are made (`fix_plan.py`). The card reports the height of its content, not of its frame, so frames
  no longer keep blank space. The text the client model reads after `start` says the card already shows the step and
  asks for one short sentence and the step's question. Step 5 shows the item's proof tiles and the 2.2x line; step 4
  says each rule code in words; the "Steps 1-8 only read" sentence is in full on the first card only; finished and
  later steps fold into one line each; steps 1-3 are "skipped (sample)" on the sample; step 9 on the sample offers
  "Start on my data" and "Show the dry run again". The prompt's argument is `use_sample` ("Use the synthetic shop
  sample? Type yes. Leave empty to use your own Fabric data."). Steps 1-3 list the workspaces, sources and schemas
  (with table counts; a schema without tables disabled) as buttons, with a search box over eight, read by `start`
  itself (names and counts only, so `start` is now listed with `open_world_hint: true`); Next waits for the choice.
- Round WB10, downloads (issue #57): every download in the Model editor works inside Fabric's sandboxed frame. The
  engine keeps the file ten minutes behind a signed, single-use link (`POST /workload/v1/file`), the Fabric host opens it
  in a new tab, and it is served once as an attachment; Copy falls back to a visible text area. E2E flow 20 runs the
  editor in an iframe sandboxed as Fabric's.
- Round Q2: **Krusgraph Migrate, from Qlik to Power BI: three tools, a public test corpus and the design of a
  workload of its own.** The founder decided on 16 November 2026 that Migrate becomes its own Fabric workload
  (name proposal `Krusgraph.Migrate`; "Qlik" not in the registered name), with chat tools and a guided page built
  first because name registration is still blocked. **Tools** (hosted and local, read-only, fixed rules, no AI model,
  no connection to Qlik; status "draft only", titles end in "(experimental)"): `qlik_plan` (a Qlik load script as
  tables, keys and associations, each synthetic key in one of five cases, circular references, a proposed star schema,
  and `plan.keys` and `plan.confirmed` for the planning and building tools; with a workspace and a source the keys and
  links are counted in the landed tables), `qlik_measures_draft` (expressions as DAX, labelled translated, suggested
  or not translated with the reason) and `qlik_reconcile_draft` (one T-SQL statement per KPI that compares values
  exported from Qlik with the migrated tables, and the comparison table; it runs nothing and names no reason for a
  difference). 44 hosted tools (41 before), 27 local (24 before); the read-only listing guard goes from 69 000 to
  75 500 characters. **Corpus**: 58 public load scripts from four repositories under the MIT licence as fixtures with
  attribution (`tests/fixtures/qlik/SOURCES.md`); of 1 856 statements the reader reads 1 092, lists 722 as control flow
  and 29 as includes, and leaves 13 not read (813 before the fixes). The reader (`migration_read.py`, the Qlik part) now
  lists control statements and includes on their own, reads variables with built names, `REPLACE`/`ADD` loads, labels
  built by dollar-sign expansion and `CROSSTABLE`, and no longer cuts `lib://` in an Include as a comment. A tool that
  writes its own `kg_card` has it shown as it is (`mcp_apps_words.card`). **Docs**: `docs/MIGRATE-WORKLOAD-DESIGN.md`
  (item type, editor flow, how it shares the engine with Modeler, manifest and Entra, the ask-list for Microsoft; nothing
  built and the name in no build), `docs/MIGRATE-GUIDED-PAGE-DRAFT.md` (a draft, not a page of the site), and section 0
  and 3b of `docs/QLIK-MIGRATION-PRODUCT.md`. Not tested: no script, measure or number came from a Qlik installation;
  the DAX was not run; the statements ran on SQLite, not on Fabric; nothing was deployed.
- Round n227: **The chat cards after the founder's test in claude.ai.** The founder tried the MCP Apps cards on
  12 November 2026 (deploy `src-37ff21adce4ff691`): the Start stepper and its buttons worked and real items were
  created, but the cards drew the raw `summary` where the answer already held plain words in `kg_card`. Now every card
  reads `kg_card` first and every tool has one (with `KRUSGRAPH_MCP_APPS=1` every tool's answer is also
  `structuredContent`; the text answer is unchanged): one result line, at most five lines, repeated notes collapsed
  ("24 links need a combined key column; Krusgraph can add them in a gold view", the list behind Show), details as
  readable lines with the raw JSON behind a second toggle, and never "no summary in it". No tool's name in a button or
  a sentence a person reads; "SAP pack: Krusgraph's list of known SAP keys" the first time it appears; numbers agree
  with their nouns ("1 table", "1 row") and no label is doubled. A sentence the mascot says is on the card only with
  the mascots off. Before the check a plan leads with one primary button, Check against the rows; the builds come
  after a check whose keys hold, and a name ending in `_3` says why. The schema choice never offers
  `krusgraph_quarantine`, and the card no `silver` or `gold` layer while a source schema is there. While a tool runs
  the card says who works on what and for how long (no CSS animation; still under reduced motion), and a create's
  result names the item ("Created shop_api_3, an API for GraphQL, in Fabric."), not the plan again. **A create answers
  in time:** `create_backend`, `create_semantic_model`, `create_ontology` and `create_report` end their wait for
  Fabric 40 seconds after the call began and answer `started` (kind `timeout`, as before) with the operation's id; the
  new parameter `check` on these four reads how it went and creates nothing; Create is never offered or sent a second
  time while the first one's outcome is unknown. "Open in Fabric" is the item's own address for each kind
  (`ontologies/{id}` from Microsoft Learn; `graphql/{id}` is Unverified and the card also offers the workspace's
  list). A created ontology is drawn as a static SVG with its keys marked, readable at 375 px. The text lead is a
  numbered list ("Reply 1, 2 or 3") for clients that draw no card, and the servers' instructions ask the model, with
  the reason, not to repeat a card nor add what the answer does not hold. `docs/MCP-APPS-N227.md` has each point with
  its before and after. Verified by unit tests and Chromium at 375 px under a fake host
  (`tests/test_n227_cards.py`); not tried in claude.ai, and not deployed.
- Round n229: **a verifier of what was built, next steps after every Create, and a gate before a build of little
  use.** The founder, 12 November 2026, in claude.ai with the hosted connector: "an agent that double-checks Krusgraph's
  deployed proposals", "no more suggestions after we built what was proposed", and a Create he pressed although the dry
  run said "Relationships: 0 active, 0 inactive, 24 not expressible". Krusgraph for Fabric uses no AI model, so the first
  is a verifier by rules, and every answer says so. **A, `verify_build`** (new tool, read-only; `verify_build.py`):
  each built item named in `items` is read back with getDefinition and compared with its dry run, built again by the
  same rules from the same plan: a semantic model's tables, columns (the combined key columns of a composite key among
  them), relationships (active or inactive, cardinality, cross-filter) and measures with the table each sits on; a
  report's visuals and the model it is bound to; an ontology's entity types, keys, relationship types and data bindings;
  an API for GraphQL's types, fields and relationships; a pipeline's steps and its three notebooks, line by line. Each
  card of the report (or each measure of a model without one) is counted again from the rows with one SQL statement and
  put beside the model's own number (one DAX query; without a Power BI answer the figure is shown and the line reads
  "not checked", never "verified"). A SUM of a header's amount repeated on every line, a SUMX over line rows of a RELATED
  header amount and a figure equal to a header amount summed over its lines are flagged as doubled totals with both
  sums. State: a model never refreshed, a pipeline never run, an ontology with no graph item beside it, an App still
  empty, each with its one action. One line per item (verified, differs, or not checked with the reason), the counts,
  every SQL statement, and the call's time budget: what it does not reach is "not checked (time)". The answer invites an
  AI client to add its own review under its own heading, apart from Krusgraph's states. 41 tools, 31 read-only; the
  read-only listing's guard goes from 66 700 to 69 000 characters for it. `answer_query_draft`: a sum or average of a
  header's column now starts at the header ("total NETWR per sales order" over sap_vbak and sap_vbap sums on sap_vbak
  alone; the join it replaces dropped orders without lines), a column that is on both the lines and the table the
  question groups by is read as the group's own, and when two of the tables carry the summed column the answer says
  which one was used and how to get the other (F1's B1 and the first half of B2). **B, after a Create** (`after_create.py`): the answer of every creating
  tool ends with `next_steps` in the order of what the data product still lacks (verify what was built; refresh the model
  once; the pipeline with Run once or Schedule; the report; the data agent; the Rayfin App, said as an empty App item and
  one package command that opens inside Fabric only; a drift monitor; register as a data product), each with one sentence
  from the mascot who says it; an item that exists from this plan (read from its type and the description Krusgraph
  wrote) is listed as "already built", and "Download a dbt project draft" is under More, labelled a draft. No step
  writes: a read, a dry run, or a sentence for the chat. `create_semantic_model(refresh=true)` refreshes a new model once
  and only refreshes one that exists. On the build card the steps are buttons in that order. **C, the gate:** a semantic
  model's dry run with no expressible relationship (or most not), or one that reads silver tables that are not there
  yet, and an ontology with most entity types keyless, carry `gate`: one sentence, the step that fixes it first (the
  silver step that writes the combined key columns, n226) and Create second as "Create anyway", no longer the filled
  button. **In the Model editor:** "Verify what was built" under Built in Fabric (`POST /workload/v1/verify`) with the
  result lines, Show the SQL and the next steps. Verified by unit tests on synthetic data with Fabric, the SQL endpoint
  and Power BI replaced by test doubles (`tests/test_n229_verify_build.py`, `tests/test_n229_after_create.py` with the
  card in a real browser, the editor's `verifyBuilt.test.tsx`). Not run against Fabric or Power BI, and not deployed. The
  two Power BI reads and the refresh need `Dataset.Read.All` and `Dataset.ReadWrite.All` (docs/SCOPES.md); the ontology
  graph's state is judged from the workspace's item list, since no documented call gives it. Not done, n227 holds them:
  the server instructions' own sentence inviting Claude's review (it is in the tool's answer instead) and the cards'
  own tests.
- Round F1: **A first-user test without Fabric, and its small fixes.** `docs/FINDINGS-13NOV.md` ranks what a first user
  meets in the hosted and the local MCP server (on the synthetic shop and the synthetic SAP tables), on the site at 375,
  768 and 1280 px and in the Model editor, each with where it is, the fix and the round that should take it, and ends
  with five ideas. Fixed: `fabric-backend-mcp --help` and `--version` answer and return (they started the stdio server,
  which waits and prints nothing); the local server says what to set or install when `FABRIC_ODBC`, the ODBC driver or
  the Azure CLI is missing (kind `server_config` or `sign_in` with the step, where it said "Contact the operator" or
  "Try again"); `docs/LOCAL.md` section 4 lists the 24 local tools as the code has them; four texts in the Model editor
  (the page title, "1 person or group has", "1 try", the source sentence); the health test that read the real clock and
  failed from 14 November 2026 on. Tests: `tests/test_f1_findings_fixes.py`, `f1Words.test.ts`.
- Round n228: **Krusgraph's diagrams as draw.io files.** The founder, 12 November 2026, looking at the semantic model
  draft card in claude.ai: "can I see this as a draw.io file/flow if I want?" The new `fabric_backend/drawio.py` writes
  three diagrams as draw.io's uncompressed mxfile XML, by rules, with the standard library only: the map (tables with
  their key, "no key" marked, composite keys in full; arrows labelled with the column and the rule: R1, R5, SAP pack),
  the semantic model draft (fact and dimension tables in two colours, many-to-one relationships, inactive ones dashed,
  the ones a tabular model cannot express dotted red with the reason, the date table, the measures in their table's
  box; read from the draft's own relationships.tmdl and summary) and the data flow (data_flow.py's nodes and edges:
  bronze, silver, gold, the items on the source, a report on the model, an app on the API). Left to right in columns;
  an edge runs in the gutters between columns and passes a column in a row of its own, so no edge goes through a box
  and no boxes overlap (checked by `drawio.problems()` on 60 and 200 synthetic tables). Ids come from the names and
  every cell is one line, so a re-export of an unchanged plan is the same text. **In the chat:**
  `plan_backend(..., drawio="map" | "model" | "flow")` answers `{filename, mime_type, content, boxes, arrows}` and reads
  what the plain call reads; no tool was added (40 tools, 30 read-only) and the read-only listing is at its cap of
  66 700 characters, which took three small cuts in `plan_backend`'s own words. A file over the answer's 60 000
  characters is left out with how to get a part (`tables`). **In the Model editor:** "Download as draw.io" under the map
  and under the data flow; `POST /workload/v1/drawio` turns what the editor shows into the file and calls nothing in
  Fabric. Not done, because n227 holds the chat cards: the button on the MCP Apps cards and the card map's own routing
  (sap_vbap -> sap_vbak drawn through sap_t001). Verified by unit tests (`tests/test_n228_drawio.py`, golden files in
  `tests/golden/drawio/`; the editor's `drawioDownload.test.tsx`); not yet opened in draw.io itself, and not deployed.
- Round n225: **the Krusgraph Model editor, from the founder's phone test in Fabric of 12 November 2026** (package
  1.0.1074). The Data product page: the plan of every Create is recorded in outputs.json (`plan`, `productWords.withPlan`)
  even when the finish did not answer, and shown with its date; the items are every item that plan built, from every
  Create, with another plan's items listed apart and an output the latest Create built without a saved id listed too
  (Look for leftovers finds it); Retire with nothing chosen takes this plan's items only. The editor's saves:
  `callUpdateItemDefinition` answers undefined when Fabric refuses a save, which the editor took for saved; now such a
  save is tried again (`saveState.saveWithRetry`, an older copy is never sent after a newer one) and the page says Saved,
  Saving or Not saved with Save again. Health: the page sends its plan id (`/workload/v1/health` takes `plan_id`), the
  answer names the run and the plan, and a result older than the latest Create, or another plan's, reads "not checked
  since this Create" before what that run found. The owner says why it matters. Open in Fabric for an ontology goes to
  `/groups/<workspace>/ontologies/<id>` (Learn, "Use Ontology MCP Server"; it went to `/ontologys/`, an error page). The
  App card says before Create, in one sentence by Builder, that Create makes an empty App item, that the package's
  command is the one step left, and that the app opens inside Fabric only; the App stays unticked by default. On a
  phone: the editor's page has a viewport, and at 600 px and below its pages stack to one column, wrap long names, keep
  text at 14 px or more and tap targets at 44 px or more. Tests: `n225DataProduct.test.ts`, `phonePages.test.tsx` (pages in
  `tests/fixtures/n225/`), `tests/test_n225_phone.py` with `tests/n225_browser.js` (Chromium at 375, 412 and 1280 px);
  the n198 pages rendered again.
- Round F2: **count before claiming, the data proposes, and a regression corpus with published scores**
  (`docs/SCOPE-REVIEW.md` section 6, items 4 and 5; unit tests only, not run in Fabric). With a connection the hosted
  plan counts every key by name or from a pack in the same call (`plan.profile`, evidence state "counted unique" in
  `plan_backend`'s own answer); K6 gives a keyless table a key from the rows (the identifier-named or first column
  that is unique and never NULL, else the shortest unique combination of the leading columns); R6 links a column the
  names left ambiguous or unlinked when every value is in one key and the name supports it, and proposes the rest
  with counts; a relationship with orphans is re-counted once under trim, case fold, leading-zero strip and cast
  (`recount` in `validate_plan`: "N of M rows with a value match after stripping leading zeros"); a table the SAP
  pack does not know by name is recognised by its key columns (`plan.pack.by_signature`). The profile uses at most
  half of the call's time budget and 60 statements (`KRUSGRAPH_PROFILE_QUERIES`, `0` turns it off). New
  `fabric_backend/propose.py`; hooks in `infer.py`, `evidence.py`, `coverage.py`, `profile.py`,
  `platforms/local.py` and `server.py`'s `_hosted_plan`. The corpus: `tests/f2_corpus.py`, `tests/corpus/*.json`
  (AdventureWorks with rows generated from its declared constraints, the shop, the two SAP-shaped samples, the same
  with renamed tables, a Nordic-ERP-like and a Business-Central-like shape), `tests/test_f2_corpus.py` and
  `tests/test_f2_propose.py`; the scores are `docs/SCORES.md` and `docs/scores.json`, written from the expected files
  and kept equal by a test. AdventureWorks: keys 47 of 71 before, 62 after; links 62 of 90 before, 87 after; wrong
  links 17 before, 6 after. All rows are synthetic.
- Round n226: **evidence state and coverage, one time budget per call, composite keys carried through**
  (`docs/SCOPE-REVIEW.md` section 6, items 1 to 3; unit tests only, not run in Fabric). Every key and link of
  plan_backend and validate_plan says its evidence state (counted unique, counted and holds, by name only, not counted:
  <reason>, not checked (time), ...) and every tool that makes a plan carries one `coverage` headline. Each read-only call
  has one 45 s budget (`budget.py`): SQL and REST reads are cut to it, the check returns what it counted, "not checked
  (time)" for the rest and a `resume_from`; a failed query is "not counted: <reason>" for its item, not an aborted call.
  The check counts links by importance, each after its target's key (260 keyed tables, max_items=200: 100 keys and 100
  links, before 200 keys and 0 links), and `tables=` scopes it. The silver step writes one combined key column per
  composite key and link, and the semantic model and the ontology relate on them, reading silver: on the synthetic SAP
  sample sap_sd the model goes from 0 relationships (19 not expressible) to 19, the ontology from 0 keyed entity types
  and 0 relationships to 10 and 19. AdventureWorks name-rule scores unchanged (keys 47 of 71, 4 wrong, 20 missed; links
  62 of 90, 17 wrong). Needs a redeploy; no new package or setting.
- Round n223: **the Krusgraph Model editor says what it waits for, and opens with less to wait for**. One loading component
  (`OntoWait.tsx`, words in `waitWords.ts`) for the first load, the review, the check, the dry run, the schema list and
  the Data product page: Onto at the top with a gentle motion (still under reduced motion; a spinner with the mascots
  off), the step's name ("Reading the tables in shop…"), progress where the parts are known (the check: "3 of 7 keys and
  links counted", from `evidence.validate`'s new `on_step` and `workload_api.check_progress`), skeleton rows instead of a
  blank page. After 10 s one line from what the code waits on (the SQL endpoint, a busy capacity (429), a Fabric
  operation, reads that did not get through, else "Still working on it."); after 30 s Keep waiting, See the steps so far
  and, for steps that only read, Cancel (nothing in Fabric changes). Light and dark, keyboard, aria-live polite. Loading:
  the item and its definition are read together; reopening an item with a review shows the saved review and the map kept
  in item.json at once and reads it again behind it (decisions made meanwhile are kept); the schema list is kept in the
  item and listed only where Choose source shows it; the engine's token is asked of the Fabric host once (it was asked
  on every request and every read of an operation); a background step is first read after 300 ms (was 1 s). The map,
  the data flow and the Data product page are their own chunks, prefetched after the editor opens, and the empty view no
  longer pulls in Fluent UI 8: what the editor downloads before it draws went from 1,099,659 to 1,051,956 bytes (313.8
  to 300.1 KB gzip). The manifest did not change: a redeploy, no new package.
- Round n221: **the Krusgraph Model builds in its own workspace, and a key that passed the row check de-duplicates
  silver**. From the founder's live test of 11 November 2026: a Model in a new workspace read a lakehouse of another
  workspace and every output went to that other workspace, "already built from this plan". Now Choose what to build has
  "Build in: this item's workspace (default) / the source's workspace"; the dry run's first line names the workspace;
  "already built" is looked up there; silver, gold and the pipeline's check go to a lakehouse of that workspace (chosen,
  the first by name, or made by Create with Lakehouse schemas when ticked, after the dry run named it) and read the source
  through OneLake; the model, API, ontology, agent and report are created there. The data product and Delete use the
  workspace the items were built in. After Check against the rows, a key whose check passed (or accepted in the review)
  is de-duplicated on in silver and the card says "one row per key: key ... checked against the rows on <date>".
  `docs/WORKLOAD-DEV.md` section 19 with the Learn sources; `tests/test_n221_build_in.py`, `buildPlace.test.ts`. The
  editor changed; the manifest did not, so no new package is needed.
- Round n219: **Start Krusgraph, a guided path in the chat.** After connecting, a customer types *start Krusgraph* (or picks the connector's prompt **Start Krusgraph**): the new read-only `start` tool leads through workspace, source, schema (every schema listed), the map of keys and links with their rules, the check against the rows, accept/reject, doubled totals and a dry run of what would be built (silver, gold, the pipeline with its check, semantic model, report, API, ontology, data agent, with the data flow). Each step is an existing tool; `start` itself reads and creates nothing, and hands over a writing call only for names the user confirmed after the dry run. *Show me on the synthetic shop sample* runs it without Fabric. With KRUSGRAPH_MCP_APPS=1 the answer is a stepper card whose buttons run the steps. The server's instructions offer it on a vague first message. /start, /docs, README and docs/START-KRUSGRAPH.md say *type start Krusgraph*. Forty tools; the read-only listing cap is 66 500 characters.
- Round n216: **one look for the mascots: the glossy 3D figures of the overview film everywhere the products and the
  workload show them**. New `tools/mascot_renders.py` cuts Onto, Thinker and Builder out of the film's closing frame
  (112 x 112 px, transparent ground, own soft shadow so they work on dark pages) into `fabric_backend/static/mascots/`
  and `workload/Workload/app/assets/mascots/`. The four product cards ("Choose how you work", home page and /choose) show
  the 3D figure at 56 px (2x) with the product's prop as a small badge and one alt text per card. The workload's banner,
  Get started card and quick look use the 3D figures (the banner at the render's own 112 px, so it stays sharp); the
  item icon, workload icon and favicon stay the logo mark, which reads at 16-32 px. In the Krusgraph Model editor Onto,
  Thinker and Builder are the 3D figures at 48 px, the pose kept as a small lean, tilt or hop (still under reduced
  motion), the Mascots on/off switch as before. The Claude card no longer says "or another MCP client": with
  /mcp/connect off it says only Claude signs in to the hosted service; with it on it names VS Code and Cursor and
  /mcp/connect, in "Who it is for", "What you need", "How you work" and the VS Code row of the decision guide.
  `docs/MASCOT-ART-NEEDED.md` lists what is still flat and the renders that would replace it (props, poses, 512 px,
  transparent). The manifest images changed, so a new package is needed.
- Round n220: **run and schedule the pipeline from the chat, and a report name already taken**, after the founder's
  chat of 11 November 2026 (Run once answered 403; create_report refused a name the dry run had found free). The hosted
  MCP app may now hold `DataPipeline.Execute.All` as an **opt-in** permission (deploy switch `pipeline_execute`, server
  `KRUSGRAPH_PIPELINE_EXECUTE`; the deploy check then demands it with admin consent), listed with why on /it, in
  `docs/SCOPES.md` and `docs/TRUST-PACK.md` section 5; scope names cited from microsoft/fabric-rest-api-specs
  `dataPipeline/swagger.json` and Learn's Job Scheduler pages (read 11 November 2026). `create_pipeline` runs or schedules
  only after a dry run that shows what runs and when and the person's yes: the dry run's `jobs.confirm` passed back as
  `confirm_jobs` (the Model editor confirms in its own review); the run is read by polling the job instance. A token
  without the permission gets no bare 403: the dry run already says so, Create makes the items without asking Fabric to
  run them, and the answer names the app, the permission, admin consent and reconnecting, with "Run it in the Fabric
  portal". `create_report` with a taken name offers the next free name (checked), the existing report, says whether
  Krusgraph made it on this model and whether the name was free at the dry run, and checks the name again right before
  the create. Every error or refusal now ends with 1 to 3 next steps, on n218's cards too (`mcp_apps_next.error_steps`):
  the answer's own steps first (a dry run under the free name, a link opened with `ui/open-link`, or a sentence sent to
  the chat), else Try again and "Explain this and what to do"; a step never writes, and review_plan's card still opens no
  link. The build card offers "Use <name>_N" as a dry run where the name is taken. `tests/test_n220_run_from_chat.py`.
  Redeploy; the founder adds the permission in Entra (`docs/SCOPES.md`).
- Round n202: **a synthetic, SAP-shaped sample for demos, /check and films, with customer-specific Z tables**. New
  `fabric_backend/sap_sample.py`: `sap_sd` (order to invoice: `T001`, `KNA1`, `MARA`, `MAKT`, `VBAK`, `VBAP`, `LIKP`,
  `LIPS`, `VBRK`, `VBRP`) and `sap_mm` (purchase to pay: `T001`, `LFA1`, `MARA`, `MAKT`, `EKKO`, `EKPO`, `EKBE`), from a
  seed, a few hundred rows per table, two years of dates, every standard table and column a name the SAP pack already has
  (no `MATDOC`: the pack does not describe it; `MAKT` has its key only). Invented Z tables: `ZSD_ORDER_EXT` (MANDT +
  VBELN, one planted orphan), `ZSD_KAM_ASSIGN` (custom names only, `ZZ_KUNDE_NR`), `ZMM_PO_CONF` (confirmed dates for the
  late-delivery KPI). Planted: `VBAK.NETWR` over `VBAP` (the doubled total, with a wrong and a right gold view that
  `sql_sums` tells apart), orphan items, late goods receipts. Measured on Z tables: no key by name (K3); links through the
  standard key fields by R3, the rows confirming `ZSD_ORDER_EXT` -> `VBAK` and `ZMM_PO_CONF` -> `EKKO`/`EKPO` and
  rejecting `ZSD_ORDER_EXT` -> `LIKP`/`VBRK`; nothing found by the row checks alone (R5 and suggest_relationships look
  at single-column keys, SAP keys start with `MANDT`); `ZZ_KUNDE_NR` -> `KNA1` not found. `seed(spark, sap=True)` writes
  both (default off); /check offers "SAP-shaped sample (synthetic)"; `docs/SAMPLE-SAP.md` (tables and pack sources,
  findings, film scripts with the engine's numbers); `/docs` answers "Does Krusgraph work on customised SAP tables (Z
  tables)?"; `tests/test_sap_sample.py`. Synthetic, SAP-shaped, not SAP data. Redeploy for /check and /docs.
- Round n213: **a 30-day trial per organisation, then a Microsoft Marketplace subscription**, off until
  `KRUSGRAPH_TRIAL=1` (`docs/BILLING-MODEL.md`). The first authenticated call from an Entra tenant on the hosted MCP
  server or the Fabric workload starts its trial (one row in the subscriptions' table, no names or e-mail); after 30 days
  without a subscription, writing to Fabric is refused in plain words with the offer link and reading, checks and dry
  runs still run (`fabric_backend/billing.py`, one decision for tools and routes). The publisher's tenant (and a guest in
  it) and the pilot tenants are exempt. Users per organisation are counted as salted hashes only (`/privacy`); over a
  plan's cap the users and the founder are told, nothing is blocked. Founder events with an Azure Monitor alert in
  `docs/OPERATIONS.md`; `POST /workload/v1/access` and one quiet line in the editor; `/pricing` says it is planned;
  `deploy/krusgraph.sh --update --dry-run` lists what is missing. What Microsoft Learn allows for terms and notice, with
  sources, and a recommendation (no monthly plan with a three-month notice exists) are in the doc. No prices.
- Round n212: **standards on `/trust`, an opt-out for AI training crawlers, and a trust page comparison**. `/trust`
  and `docs/TRUST-PACK.md` get a Standards table: one row each for ISO/IEC 27001, NIS2 and the Swedish cybersecurity
  act, GDPR and Microsoft's publisher requirements (publisher verification, the workload attestation), each with what
  Krusgraph has (linked), what it does not have and what would come next. `/robots.txt` keeps search engines and the
  fetchers AI assistants use for a person's question, and asks GPTBot, ClaudeBot, Google-Extended, Applebot-Extended,
  CCBot and Meta-ExternalAgent out of everything (sources and dates in `docs/SITE.md`; only Anthropic's page could be
  opened, the others are marked Unverified); `/trust` says in one sentence that it is a request, not a block. Stale
  lines fixed: "no tool deletes anything" (`/trust`, `/docs`, the trust pack, `docs/TRUST.md`,
  `docs/PILOT-ONBOARDING.md`) now names the data product page's Delete from Fabric (n198); the ISO 27001
  self-assessment knows the incident process and the supplier pack of n211 (5.25 and 5.28 from missing to partly).
  New `docs/TRUST-PAGE-COMPARISON.md` (Modern Requirements' public trust and pricing material, from search snippets
  since the host was blocked, and five improvements for `/trust` and `/pricing`). No claim of certification or
  compliance. Site and docs only; redeploy for `/trust`, `/docs` and `/robots.txt`.
- Round n211: **a supplier security pack for customers under NIS2 and the Swedish cybersecurity act**. New
  `docs/SECURITY-SUPPLIER.md` (what the texts say with sources, Krusgraph's place in a customer's supply chain, roles,
  what is and is not in place, subcontractors, the Article 21 measures against what Krusgraph has) and
  `docs/INCIDENT-RESPONSE.md` (detect, assess, contain, notify, review; the notification time is a proposal for the
  founder). The site serves a vulnerability disclosure policy at `/security` (and `/security.md`), and
  `/.well-known/security.txt` names it as its Policy instead of the file on GitHub. `/trust` and `docs/TRUST-PACK.md`
  get a section linking them; questionnaire row 18 moves from Planned to Today, partly. No claim of compliance,
  certification or approval. Docs and site only; redeploy for the new page and the security.txt Policy line.
- Round n210: **verification of the integrated main before the first guest users** (n197 to n209). Security: Turn off
  (the Data product page's soft retire) used a schedule id from outputs.json unchecked in a DELETE path, so a crafted id
  could become a hard delete of another item while the dry run said "Remove the schedule"; only GUID ids are used now,
  and Delete from Fabric leaves an item recorded in another workspace alone. Guests: "by whom" and **Me** fall back to
  the token's email (and a guest `#EXT#` sign-in name read back), tests with guest-shaped tokens, and
  `docs/GUEST-TRIAL.md` says which tenant id the allowed list needs. The page asks for health with the Model's own
  workspace (it sent the source's, which failed when they differ). `build-package` stops in a shallow clone instead of
  giving a version below the one in Fabric. An end-to-end test of the mill sample read from a mirrored database. Unit
  tests and test doubles only; redeploy for the engine and the editor, the workload manifest did not change.
- Round n209: **the Krusgraph Model ready for the first outside users** (the founder's live tests of 10 November 2026).
  The dry run and Create take one decision (`workload_api.existing_decision`, each card's `decision`): items built from
  this plan, also by another Krusgraph Model item, are "already built from this plan, will be skipped" in both; red only
  for an item someone else made; "would be updated" only where Create writes. Gold views no longer repeat the join keys
  (`orders_order_id` and the like); the orphan rule moved to the view's WHERE with the same rows kept and dropped. The
  review says "This link holds in the rows: 0 of N rows point at nothing." next to Reject and what rejecting such a link
  costs the semantic model, the API and the ontology. An App already built keeps its choices and package link on reopen.
  With Run once ticked the data agent's example queries are checked and the agent published only after the run
  succeeded; a failure to connect is retried once and reads "not checked yet", never "invalid". An end-to-end test of
  review, dry run, Create, the Data product page with health, Update and Retire (n198, n200, n201 together).
  `docs/GUEST-TRIAL.md` (new) and a section on /pilot/fabric: B2B guests in the publisher's tenant before the workload
  name is registered, cited to Microsoft Learn with Unverified where Learn is silent. Not run against a live workspace.
  Redeploy for the engine and the editor; the workload manifest did not change.
- Round n201: **the Krusgraph Model reads mirrored databases**, SAP mirrored through SAP Datasphere among them, and
  warehouses and SQL databases (the founder, 10 November 2026: the detail page said "Compatible with: Lakehouse"
  only). The source picker offers the four item types; review and check read the SQL analytics endpoint, read-only.
  A read-only source's silver notebook, gold views and pipeline (with its check) write to a lakehouse the person picks
  (Target lakehouse; default the first lakehouse of the workspace, said in the dry run), and the silver notebook reads
  the mirrored tables at `oneLakeTablesPath` (Get Mirrored Database on Learn) in OneLake, with no copy outside Fabric
  and no shortcut. For SAP tables the review marks the SAP pack's keys (with MANDT) and links "from the SAP pack" with
  the pack's public sources, and says what mirroring delivers (Initial and Delta, Parquet) and that SAP Datasphere
  Premium Outbound Integration is the customer's licence matter. Both workload packages list MirroredDatabase,
  Warehouse and SQLDatabase as compatible item types, show the founder's overview film first on the detail page, and
  point the "Certification" link at the attestation page, which says "Draft." at the top. New: `fabric_backend/mirroring.py`,
  `docs/SAP-MIRRORING.md`, `tests/test_n201_mirrored.py`, `tests/test_n201_manifest.py`, `sourceWords.ts`. Not run
  against a mirrored database in Fabric, and no SAP Datasphere was available. A new workload package is needed.
- Round n198: **the Data product page** in the Krusgraph Model item (the founder's question of 10 November 2026: how to
  remove items, update ontologies and data products, and look after the workspace after Create). An item with outputs
  opens on it: name, owner (picked from the workspace's people, kept in the item), health (n200's route when present,
  else "not checked yet"), the pipeline's last run, the plan id and every item with its state in words (built, pending,
  failed, changed outside Krusgraph, missing, removed) and Open in Fabric. *Check against the rows again* lists what is
  out of date with the existing Update path (an App only under a new name). *Retire* turns off the schedules Krusgraph
  made, then *Delete from Fabric*: a dry run of exactly what goes, the data product's name typed, Delete Item per item;
  only items in outputs.json, never a lakehouse, a table or a view's data; each removal recorded with when and by whom.
  *Clean up leftovers* finds items with Krusgraph's plan marker that no Krusgraph Model lists (such as demo_lh_model4)
  and offers Adopt or Delete. `fabric_backend/product_life.py`, `POST /workload/v1/product`, `DataProductView.tsx`,
  `productWords.ts`; `docs/PROMOTE-DESIGN.md` (dev → test → prod with Fabric's Git integration and deployment pipelines,
  design only). Not run against a live workspace yet. Redeploy and build a new workload package to see it.
- Round n200: **health over time and alerts** (Lifecycle round 1, `docs/LIFECYCLE-DESIGN.md` section 8;
  `docs/HEALTH.md`). The pipeline's check notebook appends one row per check to `krusgraph.health`
  (`krusgraph_health` without schemas): run id, time, plan id and fingerprint, check, object, rule, status, count and
  the previous run's count of the same plan. Checks: keys, orphans, rows and sums through each gold view's join (pass or
  fail only, never the sums), row counts of every silver table and gold view (warn when one falls by 50 % or more),
  freshness of each source table from Delta's table history (a commit time; warn after 2 schedule intervals, fail after
  3) and quarantine counts per rule. Never a row value. The pipeline's silver notebook starts with a drift step against
  the plan the outputs were built from: a source table or a used column gone stops the run before anything is written,
  with the reason; anything else is recorded. Optional alert: an Adaptive Card to a Teams workflow or Power Automate
  HTTP trigger whose address is an Azure Key Vault secret the owner names on the pipeline (`alert_key_vault`,
  `alert_secret_name`, `alert_on`), never in code; the pipeline card gives the steps for Fabric's free e-mail on a failed
  scheduled run. `POST /workload/v1/health` returns one health word per data product (green, amber, red, not checked
  yet) and the open findings, read as the signed-in user. All notebook code is written into the cells verbatim (no
  `%pip`, no import of this library), tested on SQLite and a local PySpark; not yet run in Fabric.
  Redeploy, then Create again to give an existing pipeline the health step.
- Round n205: **trust, honest labels, a comparison and findability** before the launch of 11 November 2026, after a
  reviewer's report of 10 November ("the biggest obstacle is trust, not technology"). `/trust` ("Security and data",
  Markdown twin `/trust.md`), written from `docs/TRUST-PACK.md`: what passes through, that no table contents are
  stored, the region, sub-processors, delegated permissions, how to revoke, what is and is not in place (no
  certification held, the attestation a draft, no penetration test) and the questionnaire answers; linked from the
  footer, `/pricing` and `/choose`, in the sitemap and llms.txt. Every hosted tool whose status is neither "tested end
  to end" nor "created live" has "(experimental)" at the end of its title (`tool_status.experimental`, applied in
  `_titled_tool`; today `domain_draft`, `sap_pack_draft`, `create_views`, `create_data_agent`,
  `compare_semantic_model`); `create_pipeline`'s short status is "created live" (it created and ran `pipeline_shop` on
  7 November). The README's status block per tool is generated from `tool_status` and tested equal; the README's
  first line says what Krusgraph does and that this is its source, and a Roadmap section lists what is planned.
  `/choose` has "Why not just Microsoft's tools?" (five rows, linked from `/docs`); `/pricing` says what is free today
  and that a Marketplace team plan is planned with no price. `docs/FOUNDER-TODO.md` lists the GitHub settings only the
  founder can change. Two titles were shortened to keep the read-only listing under its 64 500-character cap.
- Round n204: **the Marketplace landing page accepts personal Microsoft accounts as well as work accounts**, as
  Microsoft requires of a SaaS offer sold through Microsoft (Learn, "Plan a SaaS offer", Technical requirements;
  certification policy 1000.3). With `KRUSGRAPH_MARKETPLACE_SIGNIN_CLIENT_ID` (deploy key
  `marketplace_signin_client_id`) and its secret (`marketplace_signin_secret_keyvault_uri` or the container-app secret
  `marketplace-signin-secret`) the buyer signs in through `/common` with a new, separate Entra app, *Krusgraph
  Marketplace sign-in* (work or school accounts of any organisation and personal Microsoft accounts), scopes `openid
  profile email`; unset, the page works as before (`/organizations`, the site's app, `openid profile`). The site's main
  app keeps its audience (`AzureADMultipleOrgs`). The ID token's issuer is checked for the consumer tenant
  (`9188040d-6c67-4c5b-b112-36a304b66dad`) and for organisational tenants; a token for another app is refused. A
  personal account resolves, sees and activates the subscription exactly like a work account (the beneficiary tenant
  comes from resolve), and the page says that Fabric needs a work account in the tenant shown, with that tenant's
  admin-consent link. The landing page's cookies are now signed (a hand-made cookie naming another subscription is
  refused), and the access log line of `/marketplace/` drops the query (the purchase token). `docs/MARKETPLACE-SETUP.md`
  section 2a: the founder's Entra steps; `docs/MARKETPLACE-CERTIFICATION-NOTES.md`: the *Notes for certification*
  draft and the listing checklist (policies 100.1–100.7, 1000.x). `tests/test_n204_marketplace_personal_accounts.py`.
  Redeploy to use it: create the app, set the two keys, `bash deploy/krusgraph.sh --update`.
- Round n197: **Create runs in the background, follows the pipeline run and finishes on its own.** Every editor request
  answers at once (202 and an operation id) and the editor reads the operation until it ends: no request is held open
  longer than 30 s, so the 230 s "no answer" and the phone's "Failed to fetch" are gone. Operations live in the client
  registration's store (Table Storage across replicas), so a reload, a closed tab or a phone asleep resumes the same run.
  Throttling (429, PFE_FABRIC_THROTTLED) is "waiting for capacity" and retried; Fabric's long-running operations are
  followed ("still running in Fabric", never failed) and adopted; items are recorded as pending before they are sent.
  With Run once ticked the run is followed on the pipeline's card, then the model is refreshed, the report made, the
  agent's examples checked and the agent published if ticked; a failed run stops them with the reason. Try again on
  every red card, Create the rest on the result; truthful dry run and Next; the App with one Cloud Shell command.
  `docs/WORKLOAD-DEV.md` section 15. Redeploy: `bash deploy/krusgraph.sh --from-azure --update`.
- Round n196: **The film at the top of the home page, under the headline.** The overview film moves from its section
  below the hero to directly under the headline, the sentence and the two buttons, centred, up to 960 px wide on a
  desktop (narrower on a short screen, so the headline, the buttons and at least the top half of the film fit at
  1280 x 720) and the full content width on a phone, where the 4:5 version still plays (n161). It is muted, loops, plays
  inline, preloads only its metadata, and has a visible Pause/Play button with an accessible name; site.js starts it
  unless the visitor prefers reduced motion, when the poster stays and nothing plays until asked. It is on the home page
  once; /docs keeps its own. Three blocks leave the home page: the before/after chip with the three points and the SAP
  line (the sentence and the points now open /docs as "What Krusgraph does", before "Which Krusgraph should I use?"; the
  SAP line stays on /docs and /sap), "Which Krusgraph should I use?" with its rows and the no-AI paragraph (on /docs and
  /choose already), and "What Krusgraph reads" (its two paragraphs and three points are now "Data and access" on the /docs start page).
  The footer on every page says "Krusgraph is a preview service" with links to the test status per tool and to how data
  and access are handled. A customer quote, Swedish with the English translation, anonymous by request and published
  with the person's written permission, on /docs' Get started page only; the docs' Markdown renders "> " as a quiet
  blockquote. No new copy otherwise. Tests: tests/test_n196_home_film.py and tests/n196_browser.js (375, 768, 1280 and
  1440 px, light and dark; reduced motion; the button by keyboard); the tests that pinned the old places moved with the
  blocks. Redeploy to see it live: `bash deploy/krusgraph.sh --from-azure --update`.
- Round n195: **Krusgraph.Modeler ready for Microsoft's publishing review, as far as the repository can make it.**
  The vendor attestation (Section III of Microsoft's template, filled from what the code does: no row values, delegated
  permissions only, Azure Container Apps in Sweden Central, the one read-only admin call, and every open point marked
  "Not yet") is a page at `/workload/attestation` with a Markdown twin, marked **Draft** and `noindex` until the
  founder removes the marker, not linked from the home page or the navigation. The Krusgraph.Modeler package's
  `Product.json` points `productDetail.supportLink.certification.url` (the attestation link Microsoft's review and
  validator read) at it; `Org.Krusgraph`'s package is byte for byte as before. `build_package.py` refuses a
  Krusgraph.Modeler package without what the review reads and we can fill (publisher, en-US texts, https links, icon
  and banner sizes, learning material) and prints the one gap it cannot fill (no Marketplace offer); the CI `workload`
  job builds both packages. `docs/WORKLOAD-PUBLISH.md` is now the founder's runbook: the name-registration blocker and
  a support ticket text, publisher verification, the upload with the name letter by letter, Microsoft's test tenant
  and pilots on the Publish tab, the target tenant's setting and consent, the form's page 2 answers and a TODO list.
  `tests/test_n195_attestation.py`. **To put the page live, redeploy** (`bash deploy/krusgraph.sh --from-azure
  --update`), **then build Krusgraph.Modeler again.**
- Round n192: **a synthetic manufacturing sample, 'mill', beside the shop.** `fabric_backend/mill.py` generates a
  fictional Swedish workshop (Ystervik Mekaniska) from a seed: sixteen tables with names of our own (customers,
  suppliers, items, bill_of_materials, work_centers, sales, purchase and production orders with their lines and
  operations, inventory_transactions, deliveries, item_prices, a staging table and an event log), 5 012 rows, two
  years of dates. It has single keys, two composite keys (order + line), role columns (bill-to and ship-to customer,
  parent and component item), a code key (`work_center_code`), a self-reference the engine does not link, and planted
  problems: four orphan rows, a duplicate id in `stg_supplier_prices`, 12 late deliveries and a keyless event log
  (`tests/fixtures/mill/planted_issues.json`). /check offers it as **Manufacturing sample** (`/check?example=mill`);
  `seed(spark, mill=True)` writes it to a schema `mill` (off by default; the shop stays the default).
  `tests/test_mill.py` pins the plan's 15 keys and 24 relationships with their rules, the exact findings, and runs the
  KPI queries of `docs/SAMPLE-MILL.md` (on-time delivery, order backlog, inventory value, work center load, BOM cost
  roll-up). **To see the button live, redeploy:** `bash deploy/krusgraph.sh --from-azure --update`.
- Round n194: **the home page from before n190 is back.** The founder looked at the live site after n190 and kept the
  previous home page: the film, the session replay, the hub, the FAQ and the developer note are on it again, with
  n188's navigation and the "Connect to my Fabric" label (n190's commits 868e063 and 3c3a9e2 reverted). Kept from
  n190: n190's **What you can build** grid (seven outputs, each with its status chip from `fabric_backend/claims.py`,
  the chip legend and the sentence on dry run, opt-in Run once or Schedule and /check's drafts), unchanged in look, now
  at the top of /docs after *Which Krusgraph should I use?* and the film, and in /docs.md; /choose no longer says Krusgraph for Fabric
  never runs the pipeline. Not kept: the chips on /start, /choose and /pricing and /check's `intent=` landing.
  `docs/WEBSITE_UX_AUDIT.md`, `WEBSITE_COPY_REWRITE.md` and `WEBSITE_IMPLEMENTATION_PLAN.md` stay as reference, marked
  not applied. The tests n190 retired or changed are back as they were; `tests/test_n194_site.py` replaces
  `test_n190_site.py` and `n190_browser.js`. **To see the old home page live, redeploy:**
  `bash deploy/krusgraph.sh --from-azure --update`.
- Round n190: **the home page redesigned after the outside UX review of 9 November 2026.** One promise ("Your data
  already has connections. Krusgraph finds them.") with **Try the free demo** (the guided demo, no account) and
  **Connect Microsoft Fabric** (the label is now that everywhere); four intent tiles (Find broken relationships,
  Understand how my tables connect, Build a Power BI model, Prepare my data for an AI agent) that open /check on the
  sample with `intent=…` and land on the findings, the map, the Power BI draft or the ontology and evidence; the
  engine's map of the sample under the hero; a before and after computed from the engine's run, with each issue in
  plain words and its check and rule on expand; **What you can build** with one status chip per output (Tested live,
  Preview, Experimental) from the new `fabric_backend/claims.py`, derived from `tool_status.py`, and the same chips on
  /start, /choose, /pricing, the docs' *Test status* and the Markdown twins; one sentence on running and scheduling
  (only Krusgraph for Fabric, opt-in, with `DataPipeline.Execute.All`), which resolves the contradiction the review
  found; /choose no longer says Krusgraph for Fabric never runs the pipeline (n185 added Run once and Schedule). The
  navigation is Product, Examples, How it works, Pricing, Docs and **Try free demo**. /check, the blog, the pilot,
  GitHub and the legal pages are in the footer. The session replay, the hub, the film, the FAQ and the developer
  note left the home page (the film stays on /docs). `docs/WEBSITE_UX_AUDIT.md`, `docs/WEBSITE_COPY_REWRITE.md` and
  `docs/WEBSITE_IMPLEMENTATION_PLAN.md`; tests in `tests/test_n190_site.py` and `tests/n190_browser.js` (375, 768
  and 1440 px, light and dark). Redeploy to publish.
- Round n188: the home page's points are three: **Checked against your rows**, **Errors before anyone sees them** and
  **One checked plan, every starting point** (what the Krusgraph Model item creates from the reviewed plan; the silver
  and gold tables fill when the pipeline runs; /check gives drafts). The SAP point moved to its own page, **/sap**: the
  keys with MANDT and the links of VBAK, VBAP and their neighbours from the SAP pack, each with its public source, linked
  from the home page in one line. /check's *Go further with these tables* has four tiles, 2 x 2 from 760 px and stacked
  below: Build a Power BI model, See it as an app, **Build a Fabric IQ ontology** (the RDF/XML download, with its ?) and
  **Hand over the evidence** (the evidence report). The docs start page and the docs menu begin with **Which Krusgraph
  should I use?**. Redeploy to publish.
- Round n185: **Run once and Schedule** for the pipeline the Krusgraph Model creates, both off by default. Run once
  starts one run after Create and shows each step with its duration and a link. Schedule is daily or every N hours, in
  a time zone (default Europe/Stockholm), with the next run time; a Krusgraph schedule is updated, never doubled, and
  others are never touched. Both need `DataPipeline.Execute.All`; without it they are shown disabled with the steps.
  Run and schedule ids are kept in `outputs.json`. The MCP tool `create_pipeline` takes `run_once` and `schedule` with
  the same dry-run wording.
- Round n185: the **data agent reads one layer** (silver, gold or the source, never two copies of a table; the founder
  saw shop and silver ticked together). Its examples' validation is shown, and the card says Fabric shows them as
  *Example queries*, not as the chat's suggestions. **Publish the agent in Fabric** and **Also make it available in
  Microsoft 365 Copilot** are separate ticks, both off. Publishing happens only with one layer and, with Run once, after
  the run succeeded. Copilot has no API and gets a preflight (capacity, tenant settings, licences).
  `docs/DATA-AGENT-PUBLISH.md`, also on the agent's MCP tab. The report's footer line and the last table row have room
  at 1280 x 720. `docs/WORKLOAD-DEV.md` step 14. Needs a redeploy, `DataPipeline.Execute.All` with consent in the Entra
  portal (only for Run once and Schedule), and a new workload package version.
- Round n184: the Krusgraph Model editor's **output cards show the Fabric icon of the item type** each creates (Notebook
  for the silver notebook and the gold views, Pipeline, Semantic model, Report, Ontology, Data agent, App; the generic
  Fabric item icon for the API for GraphQL, which Microsoft's package has no icon for), 20 px left of the title, with
  the item type as alt text, on *Choose what to build* and on the dry-run and Create cards. The icons are Microsoft's,
  unmodified, from the npm package `@fabric-msft/svg-icons@12.0.0` that Microsoft Learn offers for Fabric platform
  extension development; *About and notices* in the editor and `THIRD_PARTY_NOTICES.md` carry the terms and the
  trademark line. **Default names** follow one pattern from the lakehouse (`demo_lh_api`, no longer `demo_api`).
  `docs/WORKLOAD-DEV.md` step 13. Needs a redeploy and a new workload package version.
- Round n184, additions from the founder's live Create: while Create runs, the line counts "4 of 9 created, 1 creating,
  4 waiting"; the data product lists the pipeline's notebooks as notebooks; no card step names a tool ("Run
  demo_lh_silver first"), the report asks for a refresh only when Create's refresh did not happen; the report's visuals
  are counted alike in the dry run and on Create, with what was not drawn and why; a pipeline that did not exist says
  created; the App card says the App item is empty and puts its commands under "Still to do (in a terminal with Node)".
  **Create ends clearly**: a banner ("Done: 9 of 9 created in demo", or "Done with problems" with the reasons), the
  mascots celebrating (mascot switch and reduced motion respected), a green, amber or red mark on each card, *Next* and
  *Keep it up to date*, kept in `outputs.json` and shown again with its date when the item is reopened.
- Round n183: the **product diagram is a data flow**, on the home page and on `/choose`: your tables in Fabric
  (lakehouse, warehouse, mirrored databases) → one Krusgraph engine (keys and links, checked against your rows) → built
  in Fabric (semantic model, report, ontology, API for GraphQL, pipeline and notebooks, data agent, App (Rayfin, preview),
  data product). The four products sit above the engine as the ways to drive it, each with its "Data passes:" line;
  on a phone everything stacks in that order. "The diagram in words" is a collapsed `<details>` under it. Each product
  card has its **mascot hugging a symbol** we draw ourselves (the founder's decision): Onto with a data table for
  Fabric, the Thinker with a speech bubble for Claude, the Builder with an app screen for Lovable, Onto with code
  brackets for Open Source, with "for ..." under it; inline SVG with alt text, hidden by the mascot switch, and no
  partner logo anywhere. The **home page is calmer**: hero, demo, the diagram, the five-row guide ("We code in VS Code or
  Cursor" → Krusgraph for Claude (any MCP client)) and one line, "Krusgraph is a preview service. Test status per
  tool."; the "Build on the relationships you've reviewed" list moved to the docs' *How it works*, the long status
  paragraph to the docs' *Test status*, which now also says what the Krusgraph Model item creates, the App included.
  The **Krusgraph Model item icon** is Fluent-style (a rounded container, a soft gradient, a slight depth, the three
  connected nodes in Krusgraph's colours), sized by Microsoft's item icon guideline, and is the editor's logo at the top
  left. The workload's banner has no text, so the workload page's own text no longer runs into it. Needs a redeploy and
  a new workload package version (new icons and banner): `docs/WORKLOAD-DEV.md`, section 12.
- Round n181: **App (Rayfin, preview)** is one more output of the Krusgraph Model item. Preview first checks the tenant
  setting "Enable Fabric App Items (preview)". When it is off, a plain card names the setting and says where an
  administrator turns it on, and nothing more happens. Fabric's own 403 "The feature is not available" gets the same
  card. The person ticks key figures, list pages and charts; these are rules over the plan, use no AI and are stored in
  outputs.json. The dry run shows the pages and the read-only connector. Its API has queries only and no mutation
  types, and carries every link, R5 ship_to_id included. A package for the `dataapp` template comes with it, with
  `rayfin/tsconfig.json`; CI runs `tsc --noEmit` on it. It also gives the `rayfin login`, `connector add` and
  `rayfin up` commands. Create makes the App item with Microsoft's documented call (Create App Backend,
  Item.ReadWrite.All) and records its id and plan. The pages are published with the package, because no App item
  definition is documented. The MCP tool `rayfin_connector` runs the same preflight first and answers with the admin card
  when App items are off (no new parameter: the tool listing stays under its size cap). Sources: `docs/RAYFIN-APP.md`.
- Round n177, follow-up (the founder, 9 November 2026, evening): **four product names** on `/choose`, in the diagram and
  in the workload docs: Krusgraph for Fabric (the Krusgraph Model item), Krusgraph for Claude (the MCP connector, which
  works in other MCP clients too), Krusgraph for Lovable and Krusgraph Open Source. The docs group is now *Krusgraph for
  Fabric* (`/docs/krusgraph-for-fabric`). There is one Krusgraph logo, the site's own, on the engine: no product icons,
  no mascot per product, and partner names as plain text only. `/choose` says that the chat demo and /check are ways to
  try it, that the drift monitor, the SAP pack and the dbt export are features, and that buying through Microsoft
  Marketplace is planned.
- Round n177: **Which Krusgraph should I use?** A new page, `/choose` (and `/choose.md`), compares the four ways: in
  Claude, in other AI agents over MCP, run it yourself, and the Krusgraph Model item in Fabric. For each it says who it
  is for, what you need, how you work, what it builds, where the data passes, what is free or paid (only what /pricing
  says), its status (from tool_status and LIVE-TEST) and what it lacks today, followed by the founder's four-line decision
  guide. It says plainly that the Fabric item uses no AI model. The **product offering diagram** (one engine in the
  middle, the four ways around it, what is built in Fabric on the right) is on the home page and on `/choose`. It is
  inline HTML and SVG in the site's colours, stacks on a phone, has a list in words under it, and each way is a link
  with a focus ring. All of it is rendered from `fabric_backend/offering.py`. The docs have a new group, **Krusgraph in
  Fabric**: what the item does, with four screenshots of the editor's own components on synthetic data
  (`workload/scripts/screens/`), how to add it (pilot on request, `/pilot/fabric`; Workload Hub listing planned, not
  available), permissions in plain words (from `workload_api.KINDS`), network hosts and troubleshooting. `/start` has
  **Use it in Fabric** next to Claude and the other agents, in the path cards. Fixes from the
  founder (8-9 November):
  - In full screen the film is letterboxed (`object-fit: contain`), and its file follows the orientation: 16:9 in
    landscape, 4:5 upright.
  - The chat demo says "That is the demo" only after the last step.
  - The fixes and dbt steps' status sentences say what LIVE-TEST records: the option is unit-tested, and the tool
    without it ran live (`tool_status.LIVE_OPTIONS`; a test reads LIVE-TEST).
  - On the /check map, linked tables take neighbouring seats. Interface lines read "interface · product_id", and the
    dashed "?" line has hover text.
  - The dbt step in the chat demo and a new `dbt_schema` MCP Apps card draw the project's flow (sources → staging →
    marts → model, boxes folded, a click shows the SQL or YAML; `fabric_backend/dbt_flow.py`). The chat and the card
    share one renderer.
- Round n176: **Krusgraph.Modeler**, the permanent workload name (the founder's decision of 9 November 2026), for up to
  20 selected tenants. `workload/scripts/build-package --name Krusgraph.Modeler` builds it (item type
  `Krusgraph.Modeler.Model`); `Org.Krusgraph` stays the default, and every other `Krusgraph.*`
  name is refused. The name is written once, in the build. The hosted editor reads the workload from the item it opens,
  so one image serves both names; `KRUSGRAPH_WORKLOAD_APP_ID_URI` takes a comma list and tokens for each URI are accepted.
  A user from a tenant outside `KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS` gets a 403 with `kind: tenant_not_allowed` and a plain
  message in the editor, no longer a 401 sign-in answer. `docs/WORKLOAD-PUBLISH.md` (the founder's steps: Entra, server,
  upload with the irreversible name dialog, Selected tenants, next pilot, withdrawing; keep the existing app as the
  production app), `docs/PILOT-ONBOARDING.md` and the page `/pilot/fabric` (the pilot administrator's five steps).
- Round n180: in the Krusgraph Model, "already built" means built from this plan. Every item a Create writes records
  the plan it was built from (plan id, schema fingerprint, exact schema, links) in outputs.json and at the end of its
  Fabric description. On a re-run, an item built from another plan gets the card "built from a different plan (schema
  Shop, 6 links; now shop, 7 links)", and one built before plans were recorded "built by Krusgraph, plan unknown"; nothing
  is written for either, and the card offers Update (where the tool updates in place; a dry run first, whose
  `confirm_update` the engine requires before it writes) or Choose a new name. Cards of existing items show what the item
  holds (notebook cells and views, report pages and visuals, model tables, data agent example questions) or no count,
  never "0 visual(s)" for a report that has them. Addition 4: Create refreshes a semantic model it has just created once
  (Power BI REST Refresh Dataset In Group, `Dataset.ReadWrite.All`), waits up to two minutes and says refreshed,
  refreshing, refresh failed with the reason, or the missing permission with the Entra steps, before the report is
  built; the dry run says so. The report's title names the model, not its id, and its cards and slicers are sized so
  their captions fit at 1280 x 720. Needs a redeploy, a new workload package version and `Dataset.ReadWrite.All` on the
  workload's Entra app.
- Round n179: Create in the Krusgraph Model sends one request per output (the model before its report), each card with
  its own progress and result; a lost answer says "no answer yet, it may still be running in Fabric" on its card instead
  of "Failed to fetch" for the page; the created ids are saved after each output. A re-run (`skip_built`) shows the
  outputs already in the workspace (built by this Model, or with Krusgraph's description from a Create whose answer was
  lost) as already built and writes nothing for them. The report tries a new model's definition again before it says
  why (`source_not_ready`). Every error on `/workload/v1` is JSON with the CORS headers, and the console log has one
  JSON line per output, failure and server start. `POST /workload/v1/schemas` lists the lakehouse's schemas with their
  tables; the editor offers them as a list (the only schema with tables preselected) and the free-text schema field is
  gone unless the list cannot be read. The semantic model's card is in words (it showed "[object Object]"); generated
  gold SQL names the rule without the certainty number; the flow says plainly that the model, API, ontology and agent
  read bronze even when gold views are built, and that building them on gold is a later option; the permissions are
  folded into a Permissions note. Needs a redeploy (`docs/WORKLOAD-DEV.md`, Hosted, step 9).
- Round n175: a schema typed in another case than the source spells it (`Shop` for the lakehouse schema `shop`) is
  read and queried under the metadata's spelling on every path: the MCP tools, the editor's review, check and build,
  R5's counting queries and the creating tools' definitions. Live on 9 November 2026 the check had failed with
  `Invalid object name 'Shop.addresses'` (42S02) and the review had shown 6 links instead of 7. Table and column names
  in `keys` and `confirmed` are spelled as the metadata spells them too. The answer says which name was used
  (`schema_used`: asked, used, note); the editor saves the exact name and shows a notification. Two schemas that differ
  only by case answer `kind: schema_ambiguous` with both names, and nothing is counted. The workload's page in Fabric:
  the Krusgraph logo mark as the workload icon (64 px), favicon (32 px), item icon and a distinct active item icon (48 px) and the New item card's 24 px icon, sizes Microsoft's validator approves, a banner in the
  site's style with the mascots, the getting-started steps, the editor's map as the quick look
  (`workload/scripts/build_manifest_images.py` draws all eight), a description of every output, the data product and the
  data flow, publisher Kruse Consulting AB, and the hosts IT must allow. The editor's loading view shows the Krusgraph
  mark instead of the Fabric logo. The site's /it has **Network: hosts to allow** (`workload.krusgraph.com` and
  `krusgraph.com`, 443, TLS 1.2 or later) with the symptom "Krusgraph Model keeps loading"; the docs' first-time errors
  and `docs/WORKLOAD-DEV.md` have it too. Needs a redeploy and a new package version (`docs/WORKLOAD-DEV.md`, Hosted,
  step 8).
- Round n174: the Krusgraph Model item builds everything the MCP tools build. **Choose what to build** offers the silver
  notebook, the gold views, the pipeline, the semantic model, a report (on that model or an existing one), the API for
  GraphQL, the ontology and the data agent (left unpublished); `POST /workload/v1/build` takes `outputs: [{kind, name}]`
  and calls each output's MCP tool (`create_silver_notebook`, `create_gold_views`, `create_pipeline`,
  `create_semantic_model`, `create_report`, `create_backend`, `create_ontology`, `create_data_agent`) on the plan the
  review left, on-behalf-of the user, dry run first: one card per output, the data flow first, the model before its
  report. It never writes over an item of the same name that this Model did not build (`already_exists`), and a report
  is never updated in place. Each card lists the delegated permissions the output needs; when the user's token lacks
  one the dry run says so and Create refuses that output with `kind: consent`, the permission and the Entra steps for
  the workload app. Nothing is run or scheduled; no Execute permission is used. **Data product**: an optional name over
  the build, with the domains `domain_draft` proposes, an owner nobody has chosen yet and the plan's version, kept in
  `outputs.json` with the created ids; a re-opened item shows it and offers **Update** where the tool updates in place.
  **The data flow, drawn**: bronze tables → silver tables (one row per key, the links each checks) → gold views (which
  silver tables each joins, on which columns, with the rule) → what is built on the source, and the pipeline's steps
  below; dashed where the build does not make it; Builder presents it. A click, Enter or Space on a box unfolds its code,
  exactly the dry run's: the notebook cell, the CREATE MATERIALIZED LAKE VIEW, the pipeline activity, the model's
  relationships and measures (`fabric_backend/data_flow.py`, `FlowView.tsx`). Not added to the Claude cards: the three
  flow tools have no MCP Apps card yet. Phase 1's form (`name` with `["graphql"]`) answers as before. Needs a redeploy,
  new Entra permissions on the workload app and a new package version (`docs/WORKLOAD-DEV.md`, Hosted, step 7).
- Round n173: the Krusgraph Model editor in Fabric (workload.krusgraph.com), from the founder's run on 8 November
  2026. **Check against the rows** in the review (Home ribbon and a button): a new route, `POST /workload/v1/check`
  (same workload audience and on-behalf-of path as `/review`), runs the counting queries on the reviewed plan and
  writes each key's and link's check into `review.json`: passed (green), failed with its orphans, duplicates or empty
  values (red), not checked (grey); the dry run then says what passed instead of "Not checked: validate_plan". The
  review draws the plan as the MCP Apps cards' map (the cards' own code, copied by `workload/scripts/build_card_map.py`
  and checked current by a test) with the review and check states; **List** keeps the rows. Onto, Thinker and Builder
  speak in the editor with the site's figures and colours; Thinker's question about a table without a key comes with
  its choices inline (`/review` takes the person's `keys` and `confirmed`). **Accept all** and **Accept all that passed
  the check**. Plain-English summary and rows; rule codes stay as pills with a tooltip. Needs a redeploy, then a new
  package version in Fabric (`docs/WORKLOAD-DEV.md`, Hosted, step 6). The MCP cards, the site and Marketplace are
  unchanged.
- Round n172: the MCP Apps cards polished for the film (`docs/MCP-APPS-POLISH.md`), from the founder's try in Claude on
  8 November 2026. A read on the SQL analytics endpoint that fails with a transient connection error (SQLSTATE 08S01,
  the TCP Provider's 0x2714 and other socket errors, Azure SQL's transient error numbers) is tried again on a fresh
  connection, at most three tries with 1 s and 3 s between them; the sign-in, syntax errors and timeouts never are.
  When every try fails, `plan_backend` says the count could not run (`proposed[].not_counted: "failed"`, a summary
  line, `counted_in_rows.failed`), the card draws the link grey, "not counted", and the Thinker offers **Count again**.
  The cards: the map's labels sit on their lines and cover no table; Onto says the plan in short sentences once ("7
  tables, 6 with a key. 7 links: 6 by name, 1 found from the values ..."), the Thinker and the Builder speak plain
  English and never show arguments (the buttons carry them; text clients keep each action's `say`); the titles are
  "Plan" and "Plan check"; the Plan check card shows the Builder's three builds with the drafts under **More**; how a
  tool was tested and "certainty" are left out of the cards (still in the text answer), the rule shown instead;
  `create_semantic_model`'s inactive relationships now carry their `rule`. Fixed: in Claude no **Create** appeared under
  a build's dry run (all four builds): the MCP SDK passes every default to the tool, so the Create action carried
  arguments the card had not sent; buttons are now built from the arguments the call changed, and the card compares
  effective arguments.
- Round n171: Krusgraph can be bought through Microsoft Marketplace, all off by default (`KRUSGRAPH_MARKETPLACE`,
  `docs/MARKETPLACE-SETUP.md`). `/marketplace/landing` signs the buyer in (the existing Entra app, `openid profile`
  only), resolves the purchase with the SaaS fulfilment API v2 and activates on the buyer's click (nothing to activate
  with auto activation); `/marketplace/webhook` checks Microsoft's bearer token (issuer and `tid` our tenant, `aud` the
  fulfilment app, `appid`/`azp` the Marketplace SaaS API), confirms each event with Get operation, records it once per
  operation id and acknowledges ChangePlan, ChangeQuantity and Reinstate. One row per beneficiary tenant in the
  entitlements table (subscription id, offer, plan, status, updated_at; no user data). With `KRUSGRAPH_ENTITLEMENTS=1`
  as well, creating calls (`dry_run=false`) in the MCP tools and the Fabric editor's Create (`/workload/v1/build`, HTTP
  402) answer `kind: upgrade` with the offer's link when the tenant has no active subscription; reads and dry runs stay
  free; the card's Create shows the message and a button to the offer. `deploy/krusgraph.sh --update` carries the new
  variables over and lists by name what is still missing. Not tried against a real offer yet.
- Round n170: the chat demo's pictures in the MCP Apps cards (the founder's ask of 8 November 2026,
  `docs/MCP-APPS-PICTURES.md`). With `KRUSGRAPH_MCP_APPS=1`: `plan_backend`, `validate_plan` and `review_plan` draw the
  map of tables and links (key columns, rule and column pair on each link, passed green, failed red with the orphan
  count, not checked grey, rejected dashed); `ontology_draft` and `create_ontology`'s dry run draw the ontology proposal
  with the keyless entity types and why; `domain_draft` (now on the build card) draws the data products, each a card with
  its tables, no owner yet and dry-run buttons for an API for GraphQL and a semantic model over its tables. The drawing
  is cut from `chat-demo.js` when the card is built; the pictures' data is in `structuredContent` only, so the text
  answer is unchanged. "Try in Claude" on the home page and `/start`: copies the first question and opens claude.ai/new
  (claude.ai documents no prefilled chat for the web), with "Open in Claude Desktop", which does
  (`claude://claude.ai/new?q=`), and "connect Krusgraph first" pointing at step 3. Not tried in Claude yet.
- Round n169: the mascots' next steps on the MCP Apps cards are buttons (the founder's ask of 8 November 2026,
  `docs/MCP-APPS-BUTTONS.md`). With `KRUSGRAPH_MCP_APPS=1`, `plan_backend` and the creating tools (`create_semantic_model`,
  `create_ontology`, `create_backend`, `create_report`) get a build card and every card ends with the Thinker's and the
  Builder's buttons, built from the answer's new `actions`: "Check against the rows", "Build a semantic model", "Create
  an ontology", "Create an API for GraphQL", each a dry run under a free name derived from the source (shop_model_2,
  never one the workspace has), then "Create" on the dry run's card only, with the same arguments and `dry_run=false`;
  after a create "Open in Fabric" and, after a semantic model, "Create a report on it". A host without app tool calls
  gets the button's prompt as a chat message (`ui/message`). `plan_backend` without `schema` on a source with several
  schemas asks which (`choose_schema`) instead of planning one. Claude's sign-in: `/start`, `/docs`, the connect
  chooser, `llms.txt` and `/consent/done` give Claude `https://krusgraph.com/mcp/connect` with "Register automatically",
  with one line on why; `/mcp` keeps working for existing connectors. Not tried in Claude yet.
- Round n164: the mascots' names follow their colours differently (the founder's decision of 7-8 November 2026).
  Onto is green (the wide, low figure; maps how the data connects and says the numbers), the Thinker violet (the round
  pear; checks against the rows, finds what does not hold, asks the questions), the Builder coral (the upright egg;
  builds, always after a dry run). Each role stays where it was; `KINDS` in `static/mascots.js` is the one place where a
  name meets its colour and figure, `site.css` has `--onto`, `--thinker` and `--builder` (with `-soft`, `-ink`, `-d`)
  from the palette, and the chat demo's names, the notes on `/demo`, `/mascots`, the MCP Apps cards and the alt texts
  follow. Two placeholders that named a "maker" (no such mascot; they drew Onto) now draw the Builder. The logo is
  unchanged. `docs/MASCOTS-RENAME-LOVABLE.md` has the prompt for the Shop Desk app in Lovable and what to change by hand.
- Round n154: n149 partly undone after the founder's feedback of 8 November 2026. The replay ("A replay of a session in
  Claude") is back in the home page's hero, under the two buttons as before n149 (on a phone directly under them), with
  the small 2 000 → 1 000 card under it; its first round starts with question 1 already sent and answered, and the
  thread starts under the panel's heading, so the panel no longer opens on about 200 px of empty space (same questions,
  answers and note). The chat's "Try a demo" button is back on the home page, now also on /check, and on every page the site
  renders (the blog included); on /check, whose policy still lets the page fetch nothing, the chat reads the same plan
  from the page, and the button steps aside while it would cover the drop area. In the chat, "Fix data issues" and
  "Write dbt tests" (until now "Create a dbt flow", both marked Planned) link the docs of what exists today: the silver
  notebook with its quarantine table (/docs/build-from-a-plan/one-plan-five-fabric-pieces) and dbt_schema's schema.yml
  with tests (/docs/reference/tools); only a whole dbt project is said to be planned. n149's headline, labels, Blog
  link, /check card and /start line stay. `tests/test_n154_replay_and_widget.py` (with tests/n154_browser.js).
- Round n151: create_report's default page reads like a report, after the first live run with visuals on 7 November
  2026 (`shop_report_visuals` on `shop_model`, every figure right; `shop_report_lovable` from Lovable; both recorded in
  docs/LIVE-TEST.md, and create_report's own note no longer says the page was not yet created in Fabric). Plain titles
  from a tested mapping ("Rows in orders" -> "Orders", "Rows in order_items" -> "Order lines" when order_items points at
  orders, a sum of a quantity column -> "Units"; any other measure keeps its name); cards only for business tables (not
  `audit_log`), at most four; a grid that fills 1280 × 720 between even margins, the category chart taking the month
  chart's width when there is none, the table across the page with its columns sized to fill it and a total row; data
  labels; a month and a category slicer when the fields exist; the page title "Overview · <model>", a dated footnote
  "Created by Krusgraph from the checked plan", and a Krusgraph theme in the site's colours (`StaticResources/
  RegisteredResources/Krusgraph.json`, registered in report.json). create_semantic_model formats counts and sums of whole
  numbers as `#,0`, reads (read-only) the first and last date of the related date columns so the calendar spans the
  data's years, and whether a decimal quantity column holds whole numbers only (the shop's `quantity` is DOUBLE), and its
  calendar has `Year Month`. Every PBIR part is validated against Microsoft's schemas, copied from microsoft/json-schemas
  eecc60d into tests/fixtures/pbir_schemas (MIT). Not run live yet. `tests/test_n151_report_look.py`.
- Round n149: the home page and /check lead with the problem (the UX review of 7 November 2026). The home hero asks
  "Why is your total twice what finance says?" and shows the 2 000 → 1 000 before and after as a small card under its
  two buttons; the replay moved down, after the steps. One primary and one secondary way in with the same labels
  everywhere: "Check my tables" (/check) and "Connect to my Fabric" (/start), in the hero, the middle section, the
  closing card, after a /check result, on /pricing, in the navigation and the footer. The client chooser (Claude,
  Lovable, VS Code, Cursor) moved from the hero's "Connect ▾" to step 3 of /start ("Choose your client"); /start opens
  with "Coming from /check?" and a jump to that step, the requirements folded under it. No floating "Try a demo" on the
  home page (nor /check, as before); one "Try the guided demo" button, after the total that doubles. The test status is
  said once, by the tools list. /check: a card after a result leads to /start and says what it needs (a Microsoft work
  account; an admin approves once, linking /it); the footer's "Run it locally" is a text link and its demo button is
  gone; at 375 px the drop area and the privacy line come before the example cards. Blog is in the main navigation; the
  article on the total that doubles is linked from the home page's example and /check's example cards (there is no
  /join-validation page). The data line on the home page and /pricing is n146's. `tests/test_n149_lead_with_problem.py`.

- Round n146: one source for permissions, data flow and test status, after the outside review of 7 November 2026.
  `fabric_backend/access.py` holds the app's delegated permissions (equal to the deploy check's `REQUIRED_SCOPES`, read
  7 November 2026), what each tool uses them for and whether anything runs or is scheduled, the tokens kept per client
  with their lifetimes from the code, and the two data flows (hosted, self-hosted); /start, /it, /privacy, llms.txt and
  docs/SCOPES.md render from it. create_semantic_model, create_ontology, create_data_agent and compare_semantic_model are
  no longer "available when enabled by the operator": the app has had Item.ReadWrite.All since 28 October 2026. Each
  tool now has separate fields (status word, where available, last operation tried live, date, result, still open);
  "Experimental" is kept for tools never tried live, and tools with a dated live run after 27 October 2026 (or a partial
  one that day) are "Tried live", create_pipeline among them. Planning is described with R5's bounded counting queries,
  the checks with what stays unchecked, the analytics line as "no third-party analytics", /start's step anchors work,
  /local separates what was tried on SQL Server 2022 from what was not, and Claude Code gets one connect instruction.
  Text only: no behaviour, scope or storage changed. `tests/test_n146_one_source.py` fails when two pages state
  different permission lists, status words or Claude Code advice; the texts in page_templates/DOCS.md and README.md that
  still contradict it (held by another round) are strict xfails there.
- Round n146, second part (after n145 released README.md, DOCS.md and LIVE-TEST.md): DOCS.md's "What it accesses" shows
  the generated permission table, the planning and checking sentences and the two data flows; "For agents" and "Other MCP
  clients" give Claude Code `{{CLAUDE_CODE_CONNECT}}`; the status definitions add "Tried live" and say no tool needs an
  operator-enabled permission; README's permission list and "not granted" lines follow access.py, and it records the
  pipeline run of 7 November 2026 (also filled in docs/LIVE-TEST.md). The promise line is now "every proposal shows its
  basis, and the checks you run show their results" on the home page, /docs, llms.txt and the README. By Gustav's
  decision of 7 November 2026, `amount_levels`, `plan_sql_server` and the local server's plan_backend, validate_plan,
  data_dictionary, dbt_schema and answer_query_draft are "Tried live" (SQL Server 2022 in a container, 28 Oct 2026;
  not run from Windows/Claude Desktop yet); the other local tools stay Experimental. The consistency test has no xfails.
- Round n143: lineage with runs=<pipeline or notebook> reads the item's latest runs (Fabric's job-instance list), each
  Notebook activity's status (its notebook's own run in the pipeline run's time window, a heuristic), the error text as
  Fabric returns it, and a category with a next step from a catalog of Spark/Fabric errors (import, table not found,
  permission, capacity paused or throttled, timeout), marked as a heuristic. Only GETs and getDefinition; Item.Read.All,
  which the hosted app has. Unit-tested only (docs/RUN-RESULTS.md). The catalog's layout follows FreelexHo/power-bi-mcp
  8d2e873 (MIT). create_pipeline's status now says pipeline_shop ran live on 7 November 2026 (run 9de8bc49, all three
  steps succeeded).
- Round n140: create_pipeline's check notebook is self-contained. Seen live on 7 November 2026: pipeline_shop's
  silver_shop and gold_shop succeeded, pipeline_shop_check failed with "ImportError: cannot import name 'pipeline' from
  'fabric_backend'", because its %pip installed the published release, which is older than main and has no pipeline
  module. The check (keys unique and never NULL, orphans, gold rows and sums against the silver fact table) is now plain
  PySpark and Python in the notebook (`pipeline.CHECK_CODE`), with no %pip and no import of the library; it still raises
  on a failed check, so the pipeline run fails, and prints a summary when the check holds. The check activity no
  longer sets _inlineInstallationEnabled. The drift monitor's notebook still installs the library (docs/LIVE-TEST.md).
- Round n139: dbt_schema project=true writes valid staging SQL. Seen live on 7 November 2026 on the shop schema: a
  column the draft keeps as the source has it (varchar without a length in the endpoint's metadata) carried a trailing
  comment, and the separating comma came after it, inside the comment, so the next select item followed without one
  (stg_shop__addresses, audit_log, categories, customers, products). `dbt._select_list` now writes the comma before
  the comment, and comment text is kept on one line. Only the staging models of the dbt project draft had the problem;
  the marts, the T-SQL views, gold views, join paths, evidence queries, data agent examples, answer drafts and fixes put
  their comments on lines of their own. `tests/test_n139_sql_parses.py` parses every SQL file and SQL draft for the shop
  schema (as the seed and as a SQL endpoint reports it), n138's synthetic 15-table fixture and every schema fixture
  (4 to 71 tables) with sqlglot's T-SQL parser (gold's Spark SQL with its spark dialect), 1 968 pieces, so a dropped
  comma or bracket fails CI.
- Round n138: MCP Apps card polish after the first live run (Claude desktop app, 6 November 2026, demo_lh/shop), still
  only with `KRUSGRAPH_MCP_APPS=1`. review_plan's ER diagram drew orders.customer_id → customers through the audit_log
  box and put labels on top of each other; it is now a layered layout (`mcp_apps_review.LAYOUT_JS`, inline SVG, no
  loads): referenced tables above the tables that refer to them, edges at right angles through the gaps between tables
  and rows, each label on its own edge on a track of its own. validate_plan's card with nothing to attend to says
  "Nothing needs attention." under Needs attention and the result sentence once, in the summary line. The buttons
  ("Run <tool>", "Record decision") send the specification's `tools/call` request only to a host whose
  `ui/initialize` answer has `hostCapabilities.serverTools`; a host without it, a JSON-RPC error, a result with
  `isError` and a host that does not answer within 20 s each give a sentence on the card (`mcp_apps.CALL_JS`). What a
  button's tool answers is no longer one large JSON block (seen live with semantic_model_draft and ontology_draft): a
  short summary read from names and counts only, never a row value (`mcp_apps.RESULT_JS`): semantic_model_draft its
  tables by role, relationships, measures and notes; ontology_draft its entity types with their keys, relationship
  types, and its notes as questions to the user; any other tool its `summary`; the whole answer behind a collapsed
  "Show details". The same on the review card for an answer without a review file. Tool
  count and listing cap unchanged. `tests/test_n138_card_polish.py` (Chromium) checks the diagram geometrically for
  the shop and a synthetic 15-table fixture, wide and light and narrow and dark, plus the empty-attention line and the
  request shape in each host mode, and the summaries with the live shapes of both draft answers.
- Round n137: the MCP Apps cards read the tool result. Seen live in Claude on the web and in the Claude desktop app on
  6 November 2026: validate_plan's card listed the whole answer as one JSON string under "Needs attention" (no
  mascots, no next-step buttons) and review_plan's card said it held no review file. Cause: the tools return `str`, so
  the SDK derives the output schema `{"result": string}` and sends `structuredContent: {"result": "<JSON text>"}`; the
  cards parsed only the text content and listed the wrapper's `result` as an attention line. Both cards now read the
  result in every form a host may deliver (`mcp_apps.READ_JS`): `structuredContent` when it holds the answer, else the
  text content as JSON, unwrapping `{"result": "<JSON text>"}` in either place; what cannot be read gives one short
  sentence, never a JSON dump, and a mascot never says a JSON text. validate_plan's card shows an all-passed answer's
  `result` sentence under the counts instead of under "Needs attention". With `KRUSGRAPH_MCP_APPS=1`, validate_plan and
  review_plan also return the answer as `structuredContent` (text content unchanged) and are listed without the derived
  output schema; with the flag off nothing changes. Tool count unchanged. Browser tests
  (`tests/test_n137_card_reads_result.py`, Chromium) feed both cards each payload shape with the live shop answers.
- Round n136: the site's mascots on both MCP Apps cards (`fabric_backend/mcp_apps_mascots.py`), still only with
  `KRUSGRAPH_MCP_APPS=1`. Onto says the counts (the answer's `summary`), the Thinker the first thing that needs
  attention, the Builder the next step (validate_plan's first next step; review_plan's `note`, now also shown under
  "Next steps"). Each sentence is a string of the text answer and is also on the card; a figure with nothing to say is
  not shown. Glad (celebrate, heart) only when every check passed and nothing needs attention; never on a failed or
  stale check, an error or a cancelled call. A visible "Mascots: on/off" button on each card hides them; no storage.
  The figures are inline SVG built from the shapes in `static/mascots.js` inside the package (flat colours, no `url()`
  references, no animation); nothing outside `fabric_backend/` is read. Text answers, tool count and listing size are
  unchanged. Unit and browser tests (`tests/test_n136_card_mascots.py`, Chromium at 340 and 480 px, light and dark,
  under the specification's default CSP); not yet tried in a real MCP Apps host.
- Round n126: column-level usage in semantic models (LANDSCAPE idea 5, `fabric_backend/dax_refs.py`). A small DAX
  reference scanner reads the measures and calculated columns of a model's TMDL: `Table[Column]`, `[Measure]`, quoted
  names and measures over measures, followed to the end with the path; strings and comments are skipped. A name it
  cannot settle (several candidates, unknown, SELECTEDMEASURE and other dynamic references, unsupported syntax) is
  listed as could not be read, never guessed, and so is every expression that depends on one. `plan_drift` adds
  `column_usage` when a removed column or lost table reaches a semantic model (the model's definition is read again);
  `compare_semantic_model` adds it for each model column whose source column is gone. No new tool; still the same
  count. Calculation groups, calculated tables, format string expressions, roles, sortByColumn and hierarchies are
  not read. Unit-tested on a TMDL fixture over the shop schema and on the shop model draft; not run against a model
  in Fabric.
- Round n122: `dbt_schema` takes `quality` (`"gx"`, `"soda"` or `"both"`) and writes the plan's key and relationship
  checks as a Great Expectations suite per table and as SodaCL checks, each with its rule and counts, as drafts.
  `profile=true` adds a dbt-fabric `profiles.yml` beside the n114 project, with placeholders and no secret. No new tool.
  Unit-tested; not run against GX, Soda or a Warehouse, not deployed.
- Round n125: `lineage` takes `format="openlineage"` and then returns its graph as OpenLineage run events instead of
  its own graph (the default, `format="graph"`, is unchanged). Tables become datasets with their column names and types,
  each object Krusgraph found or created becomes a job, and a Krusgraph facet carries the edges and each checked
  relationship's rule and counts. No row values. Tested against the OpenLineage 2-0-2 schema in unit tests; not deployed.
- Round n124: a second MCP Apps card, for `review_plan`: its answer drawn as an ER diagram (tables, keys, relationships
  with their rule and counts, failed or stale checks and open items highlighted), with one button per undecided item
  that asks the client to call `review_plan` with that decision. Off unless the operator sets `KRUSGRAPH_MCP_APPS=1`;
  the text answer is the same either way. Unit-tested and checked in Chromium; not deployed.
- Round n123: two server-wide operator settings, both off by default. `KRUSGRAPH_READ_ONLY=1` leaves out every tool
  that creates or changes something in Fabric. `KRUSGRAPH_NO_ROW_VALUES=1` leaves out `sample_rows` and takes row values
  out of the other answers, keeping names and counts. `/healthz` gains a `mode` field, and the server's instructions,
  `/llms.txt` and the Hosting and permissions section of `/docs` name the two settings. With both off the tools are as
  before. Unit-tested on the hosted and the local server; not deployed.
- Round n121: `docs/SEGMENTATION.md`, an internal note with candidate customer segments, where each would run, what
  exists and what is missing. Prices, customers and demand are unknown and the note says so. No change to the service.
- Round n119: the first MCP Apps card: `validate_plan`'s summary as a card in clients that show MCP Apps (counts per kind
  of check, what needs attention, next steps as buttons for read and draft tools only). Off unless the operator sets
  `KRUSGRAPH_MCP_APPS=1`; the text answer and the tool count are the same either way. Unit-tested and checked in
  Chromium; not deployed.
- Round n118: `docs/LANDSCAPE.md`, an internal scan of 33 MCP servers and frameworks near Krusgraph, with licences as
  read from their LICENSE files and five ranked ideas (idea 3 became round n123). No change to the service.
- Round n117: a new page in the docs' Concepts group, Where it runs (`/docs/concepts/where-it-runs`): what can be
  checked, drafted, created and reviewed in the browser, on your own computer, in your own Azure tenant and on the
  hosted service, each cell read from the code. Unit-tested; not deployed.
- Round n113: `docs/COMPARISON-MYRIADE.md`, an internal note on how Myriade infers relationships beside Krusgraph on
  the shop data, from public sources only. No change to the service.
- Round n86b: a Concepts group in `/docs` with pages on how it works, ontologies, data products, how they connect and
  the vision (`/docs/concepts/...`), with examples rendered from the engine on the shop schema, three architecture
  diagrams (layers, sign-in and request flow, plan to Fabric items) and a small explanation that opens next to
  "ontology" and "data products" in the chat demo and on `/check`. Every old docs anchor still leads to the same text.
  Unit-tested; not deployed.

## 0.8.0 — 2026-10-28

- Round n120: `create_pipeline` creates the pipeline of the n110 draft (a new tool; 39). It creates or updates in place
  the silver and gold notebooks the existing tools create, the check notebook, and a data pipeline that runs them in
  that order, each step only after the one before succeeded, so a failed check fails the run. `dry_run=true` (the
  default) makes no write call and returns the definitions and the REST calls; `dry_run=false` sends the same
  definitions with the notebook ids in place of their placeholders. It never runs or schedules the pipeline and says
  so. It uses the notebook and data pipeline create/updateDefinition calls the code already makes and needs
  `Notebook.ReadWrite.All` and `DataPipeline.ReadWrite.All` (or `Item.ReadWrite.All`), which the hosted app has.
  Unit-tested with a test double for Fabric's REST API; not created or run in Fabric, not deployed.
- Round n116: a OneLake catalog draft (`fabric_backend/catalog.py`). `export_item_definitions(items=["catalog"])` lists
  each Fabric item the plan touches with the description and tags it would get, and the exact REST calls for them. The
  items are the source lakehouse or warehouse and the API, model, notebooks and pipelines the creating tools would
  make. The calls are `PATCH /v1/workspaces/{id}/items/{id}` (Update Item, description at most 256 characters) and
  `POST .../items/{id}/applyTags`, which takes tag ids that `GET /v1/tags` finds. Tags that do not exist yet need
  `POST /v1/admin/tags/bulkCreateTags`, which only a Fabric administrator can call. A description holds table and
  entity names, roles, key and relationship rules, validate_plan's counts with `check_rows=true`, and the proposed
  domains. It never holds a column name or a row value. The tags are "Krusgraph" plus one per proposed domain.
  `catalog` alone answers without files; with other items the files stay. Nothing is set on lakehouse tables, T-SQL
  views, the SQL analytics endpoint or endorsement, because no public operation covers them. Sources:
  fabric-rest-api-specs 6f817cb, fabric-docs 28d4ff3 and microsoft/mcp 42c66a2, all read on 6 Nov 2026. No tool sends
  the calls; still 38 tools. Writing would also need `Tag.Read.All`. Unit-tested on the shop; not sent to Fabric.
- Round n115: a fix suggestion for each of validate_plan's findings (`fabric_backend/fixes.py`), as drafts. Each row of
  the evidence report's checklist carries `fix`, and the report has a "Fix suggestions" section. A fix is a mechanical
  step with a stated rule: rows with a NULL key and exact copies go to quarantine, one row per key stays, and an amount
  a flat table repeats on every row of a header value moves to `<table>_per_<header>` in silver. A choice is two such
  steps with none chosen: an orphan row goes to quarantine, or stays with its reference set to NULL. A question is a
  business decision with no default: which of two differing rows with one key wins, whether an orphan's target exists
  elsewhere, which table an amount belongs to. Counts before and after come from the check's own counts and its query.
  `silver.apply_fixes` puts the steps into the silver notebook draft: the decisions are None in its parameters cell,
  and the run stops before writing anything while one the data needs is None. Only the silver tables and
  `krusgraph_quarantine` are written, never a source table, and nothing here runs. n106's flat-table amounts are a
  checklist finding of their own. No tool added (38). Unit-tested on the synthetic shop and flat-table rows, and the
  draft ran on a local PySpark 4.0.1 with the counts it states; not run in Fabric, not deployed.
- Round n114: `dbt_schema` writes a whole dbt project draft with `project=true` (no new tool; still 38). The files are
  dbt_project.yml, the sources file with its tests from the plan's keys and relationships, one staging view per table
  (cast to Fabric Data Warehouse types where the metadata says enough, de-duplicated on the key) and marts in one folder
  per proposed domain. The marts join only over relationships whose target key `check_rows=true` counted unique, and
  child tables are summed to the fact's key before the join, so a header amount is never summed over its lines.
  Written for dbt-fabric 1.12.0 on dbt-core 1.12, T-SQL without CTEs. Untemplated parts (a table without a key, a type
  without an equivalent) and the customer's TODOs (business rules, which duplicate to keep) are listed. It creates and
  runs nothing. `dbt parse` passed on the shop project with dbt-core 1.12.6 and dbt-fabric 1.12.0 on 6 November 2026;
  not run against a Warehouse. Unit-tested; not deployed.
- Round n111: `create_backend` has a dry run, `dry_run` with the default of the other creating tools (`true`), in the
  hosted and the local server. It answers whether an item of that name exists and would be updated or created, the
  definition and what changes in it, and the checks that passed, reading only. A call that should create or update
  now passes `dry_run=false`; what a real create writes is unchanged. `tool_status.NO_DRY_RUN` is empty and the texts
  that said create_backend has no dry run say otherwise. Unit-tested with the Fabric test double; not deployed.
- Round n90: Claude's connectors page moved to Customize. The Connect button opens
  `https://claude.ai/customize/connectors` instead of `https://claude.ai/settings/connectors`, which now only says that
  Connectors moved; the instructions say Customize → Connectors → Add → Add custom connector, and for a new sign-in
  Customize → Connectors → Yours → Reconnect. Tried in Claude on the web on 2 November 2026; instructions for other
  clients unchanged. Unit-tested; not deployed.
- Round n89: `amount_levels` writes a factor only when it is true. The counting query also returns `min_lines`; where
  every referenced header has the same number of lines (`min_lines` = `max_lines` > 1) the sum "comes out n times too
  large", exactly; otherwise no factor, because the average number of lines is not the ratio of the sums (the SAP
  example said "about 1.5 times" beside 1 950 against 750). `/check` shows the ratio from the two counted sums;
  `validate_plan` still sums nothing. Unit-tested on synthetic data; not deployed.
- Round n88: a negation such as "customers who have not placed any orders" or "haven't placed an order" gives an
  anti-join (NOT EXISTS), and a "not", "n't", "never", "inte", "ej" or "aldrig" no marker ties to a table gives no query
  and says so; `amount_levels` says no row is repeated today where every header has one line; lineage's note names
  the live run of 2 November 2026; `/privacy` says that the tools that build on the plan run rule R5's counting queries
  (at most 20 per call, only counts, nothing kept between calls); `docs/LIVE-TEST.md` rows 4, 6 and 25 expect 7
  relationships, with the results of 2 November 2026 after round n87. Unit-tested on synthetic data; not deployed.
- Round n87: the ten findings of the live review of 2 November 2026 (negation, R5 in every plan-based tool, the
  counting query SQL Server refused, per X, value columns, silent replacements, personal data, contradicting notes,
  small errors, the operation result in lineage). Unit-tested on synthetic data and fake answers.
- Round n85: the evidence report downloaded on `/check` carries the decisions taken on the page (the guided demo's
  Accept and Reject): what, the decision, the browser's time and "by: not recorded", the latest choice when it changes,
  as of each download. They stay in the browser (nothing is sent or saved) and a new run starts without them. An
  accepted relationship is "accepted, not checked in the rows": it is not added to the relationships or the checks.
  Without a decision the report is the same as before. The four example buttons' descriptions fit on two lines at
  375 px, 1000 px (where the four sit in one row) and 1280 px; "Subscription billing" reads "Younium + Salesforce
  invoices". Browser tests in `tests/test_check_decisions.py`. `docs/LIVE-TEST.md` records the run of 2 November 2026
  (build `src-69aa8afa445e6c97`): `validate_plan`, `lineage`, and `create_ontology` creating and updating
  `shop_ontology_n81`, round n81's path against real Fabric without throttling; `Retry-After` and 429 tried only
  against fake answers.
- Round n84 (Deployment): the Dependabot PRs of November merged one at a time on green CI, `main` checked after each:
  actions/checkout v5 → v7 (its breaking change, no checkout of a fork's PR under `pull_request_target` or
  `workflow_run`, does not apply to these workflows), and opentelemetry-api 1.45.2, pydantic 2.14.2 and pydantic-core
  2.50.2 in `deploy/constraints.txt` (the image), with `THIRD_PARTY_NOTICES.md` regenerated (#16; #15, the same three
  pins from the `/deploy` entry of `dependabot.yml`, closed as a duplicate). A new CI job, `notices`,
  runs `tools/third_party_notices.py --check --from-installed`: a stale `THIRD_PARTY_NOTICES.md` or an AGPL/SSPL
  dependency, now in the extras too, stops the build; `--from-installed` names a package's home page the way PyPI does,
  so both modes write the same file.
- Round n83: a 60-second overlap window on the refresh-token rotation at `/mcp/connect` (`Layer._refresh`, the
  proposal of `docs/REFRESH-ROTATION.md`): the refresh token just replaced, from the same client id, gets the same
  answer again (no Entra call, no new rotation, `refresh_replayed` in the log), so a client's retry after a lost answer
  no longer signs the user out; after the window, reuse ends the line as before. An ETag conflict, and a final Entra
  refusal on a line another request has just renewed, answer with that request's answer instead of signing out or
  deleting the line. The answer is kept encrypted in the line (with the server's key and a key derived from the
  replaced token) and never opened after the window. The consequence, said in /privacy, `docs/CLIENT-REGISTRATION.md`,
  `docs/TRUST.md`, `docs/RISK-REGISTER.md` (R9) and `docs/REFRESH-ROTATION.md`: a stolen old refresh token used within
  60 seconds is not detected, and an encrypted access token now sits in the row after every refresh. Claude's path
  through `/mcp` is unchanged. Tested against a mocked Entra and store only; not deployed.
- Round n82: by Gustav's decision of 2 November 2026 VS Code and Cursor (verified by him) and Lovable (its flow ran live
  on 30 October 2026, `docs/LOVABLE-END-TO-END.md`) are **Tested end to end** in `tool_status.CLIENTS`, with the date in
  their notes; the Connect menu, the hub, /docs, /start, /lovable and the llms files follow, and "Experimental:" is gone
  from the three menu items. Claude Code and Glama are unchanged. Gustav opened an RDF/XML file from `/check` in
  Microsoft's Ontology Playground the same day, with a good result (`docs/LIVE-TEST.md`; one sentence at the download);
  the file stays Draft. `docs/REFRESH-ROTATION.md` with `tests/test_refresh_rotation.py`: an investigation of Glama's
  sign-out (a refresh token sent twice ends the whole line; what a deployment does to the lines and the key; the causes
  ranked; an overlap window proposed, not implemented). `tests/test_pack_label.py` freezes the evidence report's clock.
- Round n80: a simpler Connect menu (Claude first and open with one large button, Copy URL and a first question to copy
  that only reads; Lovable under it; VS Code and Cursor folded under *Other clients*; the admin line last with a note to
  copy for the admin: the consent link, what is approved, `/it`). No address is printed; each copy button holds its
  client's. `/consent/done` gives one next step, Connect and the question. At `/mcp/connect`, a sign-in Entra stops for
  want of admin consent shows a page that says so, with the same note, instead of an unexplained error in the client.
  Gustav verified on 2 November 2026 that the *Add to VS Code* and *Add to Cursor* buttons work in their clients
  (`tool_status.CLIENTS`, `docs/LIVE-TEST.md`). `/check` says "app starter for Lovable" without the word Supabase (the
  zip is unchanged). `ontology.ontology_rdfxml`: the plan as RDF/XML for Microsoft's Ontology Playground, which reads
  RDF/XML and not Turtle, written after its RDF/XML subset at commit 7bf7acb (MIT), with its validation rules ported to
  `tests/playground_rdf.py` and one official catalogue file as a fixture; a Draft download on `/check`, opened in the
  Playground with a file import; no new MCP tool. Not tried in the Playground app itself.
- Round n79: the pack's own name where a person reads the rule (Subscription billing on `/check`, the data dictionary,
  the Power BI README, the contracts, the Rayfin comments say *Younium + Salesforce pack*; the `rule` fields of the
  answers keep `SAP pack`, and the SAP texts are unchanged). Masking goes through the pack the engine reads, so the
  Younium + Salesforce pack's personal columns (Contact's and the accounts' names, e-mail and telephone numbers) are
  masked like SAP's; the account names were added to the pack. The evidence report
  (`fabric_backend/evidence_report.py`), a pilot's hand-over as JSON and Markdown from the plan and validate_plan's
  counts, with "not checked" for whatever was not counted and no row values: a Draft download on `/check` and
  `evidence-report.md`/`.json` from `fabric-backend demo`; no new MCP tool.
- Round n78: the engine reads the Younium + Salesforce pack. `infer._pack` calls `sap_pack.match_any`, so a schema the
  pack recognises gets its keys and applied relationships with the rule `SAP pack` (one rule for every pack) and the
  pack's name and source on each note, and `plan.pack` carries its tables, amounts and traps. The pack's ordinary table
  names (accounts, invoices, Contact and the like) are marked `common_name`, and a pack is taken only when one table it
  recognises has a name of the system's own, so the shop, SAP, crm and traps plans are the ones before (tested against
  the SAP-only engine). The benchmark's younium row: recall from 0/18 to 15/18 at precision 15/15, orphans 1/1 and
  doubled totals 2/2; the other rows unchanged. `/check` has a fourth example, *Subscription billing* (Younium +
  Salesforce, synthetic data). The pack is still written from sources that could not be opened, and the demo rows from
  the pack.
- Round n77: one manifest per knowledge pack, `fabric_backend/packs/<pack>/manifest.yaml` (`sap`, `younium_salesforce`), in one
  shape for every pack and checked by `packs/manifest.schema.json`: id, version, title, source systems, scope, sharing
  (public-synthetic), sources with `accessed` and `verified` (false wherever the pack's files say the page was not read),
  entities with their key candidates and sources, candidate relationships with the rule, the sources and which of
  `validate_plan`'s checks can confirm them (referential integrity, cardinality, amount level), traps with the check that
  shows them, the fixture module and the benchmark facit, and `review_status` with `reviewed_by`/`reviewed_at` empty until
  the maintainer has reviewed it. The loader `fabric_backend/pack_manifest.py` derives the four claim sections from the
  module files and `tests/test_pack_manifest.py` checks that every rule in the files has a row in the manifest and the
  other way round, that the fixtures build and the pack recognises every fixture table, and that the facit of
  `examples/benchmark` and the manifest's candidate relationships agree (the three links by number of the younium set
  are candidates listed as not applied). `sap_pack_draft` answers with a `pack_manifest` field (id, version, review
  status), read without a YAML library; nothing else in a tool's answer changes. `docs/PACKS.md` describes the format,
  how a pack is added (public sources, synthetic fixtures, never customer data), the review step, and what a pack is
  beside a connector and a finished analysis. The benchmark table is unchanged.
- Round n75: the sales path's last P1 items and the coverage lines. The home page offers two paths after the demo card:
  "Try it yourself" (`/check` and the Connect chooser) and "Get help with one number" (`/partners`), one sentence each and
  no new promise. `/partners` separates the first assessment (you describe one question, one data area and what the
  number is compared with; the answer is one of five words: ready to start, a business question must be decided, material
  missing, access missing, not supported) from the pilot ("Bring one number your team cannot agree on": the plan, the
  checks, the explanation of the number, a reviewed model, the contract and the hand-over; accepted when the number is
  explained with evidence, every relationship has a rule or a decision and the model opens in Power BI Desktop and
  refreshes in Fabric; the customer's part is one data owner with read access; "Quoted after a 30-minute scoping call;
  invoiced.", no amounts), and shows an illustrative delivery on synthetic data whose figures are the engine's own run
  of `seed.AMOUNT_DEMO` (`amounts.demo`), not typed into the page; `/pricing` carries the same price sentence. Coverage:
  every finding card on `/check` says how much of the rows its check read, from the result itself ("Checked on all 60
  rows of orders: 60 with a value", "Counted on all rows of products and order_items: …", "Not counted: a list of columns
  has no rows"), a line under the state says whether every key and relationship of the plan was counted, and the docs'
  `plan_backend` and `validate_plan` sentences carry R5's sample and query budget and `validate_plan`'s default
  `max_items` read from `server.py`. The Fabric IQ FAQ n73 put on `/docs` was checked and left as it is.
- Round n76: trust, risk and licences, as documents. `docs/RISK-REGISTER.md` (internal): eight risk hypotheses with
  cause, event, consequence, area, the existing controls with their file or function in the repository, action, owner
  and next review; probability and impact "not assessed" wherever the repository holds nothing to carry a value; product
  risks apart from business obstacles. `docs/TRUST.md`: the material for a public /trust page, every statement with its
  source in the repository and Microsoft's attestations marked as Microsoft's; the line "Krusgraph is not ISO 27001 or
  SOC 2 certified; here is what we do instead"; the subprocessor list (Microsoft Azure; the AI client is the customer's
  own vendor). `docs/ISO27001-SELF-ASSESSMENT.md`: the 93 Annex A controls, each in place, partly, missing or not
  applicable with its file, and no score. `docs/DPA-DRAFT.md`: a data processing agreement template as a draft, not legal
  advice. `THIRD_PARTY_NOTICES.md` generated from `deploy/constraints.txt` and the extras by `tools/third_party_notices.py`
  (`--check` for CI; the workflow step is left for the Deployment area), with the vendored Pyodide and fonts and the
  image's components; a "Reusing external code" section in `CONTRIBUTING.md` (verified licence file at a pinned commit,
  notices kept, no AGPL or SSPL, nothing from a repository whose licence cannot be verified). `docs/ECOSYSTEM-WATCHLIST.md`:
  the related MCP servers (Microsoft's Fabric MCP Server, Fabric IQ MCP, the Power BI modeling server, the warehouse
  and Real-Time Intelligence servers; datumnova/ms-fabric-mcp and Jasuni69/ms-core-mcp with no licence file found,
  mkoziel2000/mcp-fabric-api under the AGPL) with licence as observed or not verified, what is worth referring to, what
  is not copied, and the date. `docs/COMPANION-MCP.md`: Krusgraph beside Microsoft's servers in the same client, a
  complement with no server-to-server connection, cited from fabric-docs because Learn could not be opened.
- Round n73: the polish from the external review, on the site. `/check` shows the finding first: after a run the state
  line ("Enough to start · 4 things to check"), the most important finding and the folded list come right under the
  status line and before the map, and the engine's steps are a closed `<details>` under the map ("How the engine got
  here"), in the three examples and for the visitor's own files; a browser test reads the finding at 1280 px without
  scrolling. One order runs through "A total that doubles": the engine reads one header row per amount finding from the
  rows (its key, its amount, how many line rows point at it, what a join counts it as: `order_id 1`, 1 000, twice,
  2 000) and the finding's text, Onto's "Why does this total come out twice?", the Power BI preview and the domain's
  ODCS contract (a top-level `customProperties` entry, `amountLevel.<table>.<column>`) all repeat that row; the preview no
  longer shows a second total of its own. Every download button on `/check` says what the file holds and its status
  word from `tool_status` (the Power BI project, the app starter, the contract). `/lovable` is rewritten after the path
  that ran on 30 October 2026: Krusgraph as a custom MCP connector in Lovable at `/mcp/connect` (plan, check, create),
  the three portal steps (an app registration with a secret, Contributor on the workspace, introspection on the item:
  the one with no API), then Lovable's Microsoft Fabric connector; its status words come from Lovable's two rows in
  `tool_status.CLIENTS`. "Connect to Claude" is "Connect" everywhere (the footer, the session links, the closing card,
  `/check`'s answer, `/use-cases`, the consent pages), pointing at the n68 chooser (`/#connect`, which opens it and
  focuses its button); `/start` is "the set-up guide". Docs: the admin consent link on `/docs` carries
  `redirect_uri=https://krusgraph.com/consent/done` like `/start`, and the Fabric IQ section answers "Why not just Fabric
  IQ / the Fabric ontology?" with what Microsoft Learn says about filling an ontology item (by hand, from a semantic
  model, with the ontology agent; links to Learn) and the one angle of `docs/FAQ-COMPETITION.md`: Krusgraph creates the
  ontology item; the evidence step comes before it. `domains.draft` and `domains.contract` take an optional `extra`
  (more top-level custom properties) for `/check`. `docs/SCOPES.md` was not touched: Docs and submission is n72's.
- Round n72: a second knowledge pack, `younium_salesforce` (`fabric_backend/packs/younium_salesforce/`, modules `younium` and
  `salesforce`): Younium's API v2 objects (accounts, products with charge plans and charges, subscriptions with versions
  and charges, sales orders, invoices with lines, payments) beside the Salesforce standard objects the Younium connector
  meets (Account, Contact, Opportunity, OpportunityLineItem, Product2, PricebookEntry, Order, OrderItem, Contract), 20
  tables, 33 relationships (the Younium account to its Salesforce Account through External CRM Id; the links an invoice
  line carries by number are listed, not applied) and 13 traps (versions, amounts on lines, MRR/ARR as measures, one
  currency per account, usage charges, 15- against 18-character Salesforce ids, one customer as two account rows).
  Every source is marked unverified with the date: developer.younium.com, support.younium.com and
  developer.salesforce.com could not be opened from the session that wrote it (`docs/YOUNIUM-SALESFORCE.md` has the
  list and the questions for someone who runs the integration). The loader reads a system prefix (`younium_`, `sf_`,
  `salesforce_`, `crm_`) past like `sap_`, compares columns without case or underscores (`externalCrmId` and
  `external_crm_id` alike), and gains `match_any` (the pack that recognises most of a schema) and `plan_with` (a plan with
  a pack's keys and relationships as the caller's); the engine still calls `match` for the SAP pack alone, so the new
  pack is not applied by `plan_backend` or `/check` yet. The pack schema gets an optional `area` per table, which the
  domain proposal uses for a domain's name (billing, customers and sales), an optional Swedish name, and the level
  `version`. A synthetic demo, `fabric_backend/younium_demo.py` (14 tables, 58 rows, no real party), with a planted
  15-character id and an invoice total over three lines; the benchmark gains it as a fifth set, the four rows from
  before unchanged.
- Round n71: the amount that is not there. A line table with a quantity (`order_items.quantity`) and no amount of its own,
  pointing at a table that carries the price (`products.list_price`), gets the measure `Order amount` =
  `SUMX('order_items', 'order_items'[quantity] * RELATED('products'[list_price]))` in `semantic_model_draft` and
  `create_semantic_model`, with a note on where the price comes from (a list price as it stands at query time, not
  necessarily the price paid); the price column is not summed on its own (`summarizeBy: none`), and `data_dictionary`
  and the ODCS contracts name the measure (`customProperties`). Names: quantity/qty/menge/antal and
  price/list_price/unit_price/netpr (`fabric_backend/amounts.py`). A line that carries an amount (`net_amount`, SAP's
  `VBAP.NETWR`) keeps it and gets no product; a price per unit no longer counts as a measure when a table's role is
  decided, so a products table with a list price stays a dimension. The synthetic shop's products have a `list_price`
  (the live shop's model had shown only a total quantity). The hosted `plan_backend` runs rule R5 over its open
  connection, bounded: the first 200 distinct values of a candidate column, one counting query per candidate target,
  at most 20 per call (on 30 October 2026 it had not found `orders.ship_to_id → addresses`, because R5 needed rows only
  `validate_plan` read); the answer gains `counted_in_rows` and, for candidates it could not confirm or count,
  `proposed` with the reason and the next step. Name, title and annotations of the tool are unchanged; the other tools
  plan by names as before. The benchmark table is unchanged.
- Round n69: the status words after the live runs of 30 October 2026, text only (no tool's name, title, annotations
  or behaviour changed). `create_report` is "Experimental; created live on 30 October 2026 (shop_report_live,
  shop_report), opened and reviewed in the Fabric portal by Gustav the same day" and, next to the offer, "created live;
  reviewed in Fabric" (`LATER_LIVE`, `REVIEWED`). `create_backend`'s long form adds that `shop_api` was updated in
  place again from Lovable and is consumed live by a Lovable app on 30 October 2026; `create_semantic_model`'s that
  `shop_model` was updated in place from Lovable the same day. Lovable has a second row in `tool_status.CLIENTS`: via
  MCP (/mcp/connect), Experimental, signed in with Entra through Krusgraph's OAuth (dynamic client registration) and ran
  plan, check and creates on 30 October 2026; the /mcp/connect sentence names it with its date. The server's test
  status sentence names the tools that have created items live since the run of 27 October instead of saying creating is
  unit-tested only, and `semantic_model_draft`'s note no longer says the item is not yet created live. Docs: a 30 October
  section in docs/LIVE-TEST.md (and a `create_report` row and a Lovable client row), `create_report` in docs/SCOPES.md,
  the README's tool list and status, deploy/SUBMISSION.md row 5, and step 1 of docs/LOVABLE-END-TO-END.md no longer
  blocks. The Fabric REST API was not called in this round.
- Round n67: the TMDL writer never writes a document that holds only comments. On 30 October 2026 Power BI
  Desktop 2.151 opened the shop project from /check but refused the SAP one with "InvalidLineType ... Document:
  ./relationships, line 1": with no expressible relationship, `relationships.tmdl` had been one comment line. The file
  is now left out when there is nothing to put in it, the rule (`has_object`) is applied to every part of the draft, and
  `README.generated.md` says why. Composite keys (SAP's MANDT+VBELN) are listed in the summary as `not_expressible`
  with the reason: one column per side, no calculated columns in Direct Lake, so the lakehouse needs a combined key
  column (a gold view, `create_gold_views`) before the relationship can exist; the old "or a calculated column" advice
  is gone. The zip's README and the model's README say to extract the whole zip before opening the `.pbip` (opening it
  from inside the zip gives "definition.pbism is missing"). Tests: a TMDL document check over every generated document
  for the shop, the SAP demo and Salesforce + ERP, and the zip from /check holds `.pbip`, `definition.pbism`, both
  `.platform` files and the report folder for all three. The Fabric REST API was not called in this round; the SAP
  draft after the change has not been opened in Power BI Desktop yet.
- Round n66: three contradictions in the trust texts, found by an external review of the live site on 30 October
  2026, text only. "Your data stays in your tenant" (home, /it, /pricing) is replaced by the same sentence on all
  three pages: Krusgraph stores no table contents; names, counts and requested sample rows pass through in memory and
  reach the AI client; EU hosting, or your own Azure to keep everything in your tenant ("stays in your tenant" is
  now a banned phrase in tests). /it and /docs say about tokens exactly what /privacy says: Claude's in memory only;
  other MCP clients' sign-ins encrypted in Table Storage for the times /privacy gives, linked. The dry-run sentence
  on /terms, home, /it and /docs renders from `tool_status.NO_DRY_RUN` (create_backend has none), and a test holds it
  to the signatures in server.py. `build_word` and `short` count a tool created live after the run (`LATER_LIVE`)
  as created, so the hub and the docs no longer say "draft" beside "created live" for the ontology and the
  silver notebooks; the docs' hand-written statuses render from tool_status. The Power BI project from /check was
  opened in Power BI Desktop on 30 October 2026, and /check and its README say so. Anchor links in the docs
  Markdown render as links.
- Round n65: `deploy/krusgraph.sh --doctor` prints one table of the service's state (server and build, the
  certificate's expiry, the Entra client secret's expiry as dates only, replicas, domain binding, Log Analytics,
  budget), reads only; `--budget` creates a cost budget on the resource group with e-mail from two new keys,
  `budget_amount` and `budget_email` (empty = nothing); `--backup` exports the registration table's consent records
  to a git-ignored file, with the restore in `docs/OPERATIONS.md` section 8, and section 9 is the continuity
  checklist. Unit-tested against a faked `az`, not run against Azure. `docs/NORDIC-PACK-SPIKE.md` writes down the
  spike of 30 October 2026 on a Nordic ERP pack (Business Central first).
- Round n60: `SECURITY.md` at the repository root (report to gustav@krusgraph.com, as in security.txt; only the latest
  version supported; no customer data stored; no fixed response time, no certification). Dependabot for pip and
  GitHub Actions. `.github/workflows/sbom.yml` builds a CycloneDX SBOM of `deploy/constraints.txt` on every push to
  `main` and on a tag `vX.Y.Z`, kept as an artifact; on a tag it checks the version against `pyproject.toml` and puts
  the CHANGELOG section in the run summary. How to tag: `docs/OPERATIONS.md` section 7. No tag created yet.
- The start page's row under the hero is a hub (the brief of 27 October 2026): "Your data in Fabric" (Lakehouse,
  Warehouse, SQL database) and "What Krusgraph builds in Fabric" (GraphQL API, Power BI semantic model, Fabric IQ
  ontology, views, data agent, silver notebooks) on the left, Krusgraph in the middle ("one plan, the rule behind every
  relationship"), "Where you build" on the right, joined by lines as in the graph and stacked with Krusgraph in the
  middle on a phone. Every status comes from `tool_status.py` (`SOURCES`, `BUILDS`, `build_word()`): "creates" only for
  what has been created live on the hosted service (the GraphQL API), "draft" for the rest; the warehouse and the SQL
  database are marked experimental. Text names only, a text version for screen readers, and the "Independent
  product…" line, which names Anysphere when Cursor is shown. Checked in a browser at 375, 768, 1280 and 1440 px.
- Client registration is on at krusgraph.com since 27 October 2026, and the maintainer's live test that day signed in
  from Glama (client ID metadata document), VS Code and Cursor at `/mcp/connect`. With client registration on, the
  site names them: the hub lists Claude, VS Code and Cursor via MCP (`tool_status.CLIENTS_TESTED`,
  `clients_working()`), `/start`, `/docs` (a new section, *Other MCP clients*) and `llms.txt` send them to
  `/mcp/connect` with the date of the test, and the home page says Krusgraph connects Claude, VS Code and Cursor. With
  it off, the pages say what they said before. The run's findings are in `docs/CLIENT-REGISTRATION.md` and
  `docs/LIVE-TEST.md`; the README, `docs/OPERATIONS.md` and `docs/SECURITY.md` follow.

- Round n17: the guided demo ("Where should each order be delivered?") moved from the start page to a page of its own,
  `/demo`, unchanged in what it does: the four steps, the graph with its mascots, the details, the relationship list
  and the "Demo · synthetic data" pill, with its own title, description, canonical link and sitemap row, and links on to
  `/explore` and `/start`. The start page keeps a short way in (the heading, one sentence, "Try the guided demo"), and
  the hero's button goes to `/demo`; at 1280 px the start page is 3,132 px tall instead of 4,582. Old links into the
  demo on the start page (`/#guide`, `/#demo`, a step's or the graph's id) go on to the same anchor on `/demo`. The
  step headings are `h2` now, under the page's `h1`. `/demo` is not in the menu: it made the open menu at 375 px longer
  and wrapped the header at 768 px; the footer, `/docs`, `llms.txt` and the README link it.
- Under the start page's hero, a row of what Krusgraph connects: Microsoft Fabric (your tables), Power BI (model drafts)
  and Fabric IQ (ontology drafts) on one side, Claude (MCP) and Lovable (via the GraphQL API) on the other, as text
  names on tiles joined by a line, with no third-party logos or icons, a text version for screen readers and the line
  "Independent product. Not affiliated with or endorsed by Microsoft, Anthropic or Lovable." Claude is the only client
  named: the one MCP client tested against the hosted service; Lovable uses the API Krusgraph creates, not Krusgraph.

- Round n16: sign-in for MCP clients other than Claude, behind `KRUSGRAPH_CLIENT_REGISTRATION` (off by default;
  `docs/CLIENT-REGISTRATION.md`, turning it on in `docs/OPERATIONS.md` section 6). The clients use
  `https://<domain>/mcp/connect`, whose metadata names Krusgraph's own authorization server at `/oauth` in front of the
  one Entra app: Client ID Metadata Documents (VS Code, Claude Code, ChatGPT), strict dynamic registration with its own
  flag (Cursor, Glama), redirect addresses https or loopback only, Krusgraph's consent page per client before Entra
  (remembered per user and client for https addresses, shown every time for a program on the user's computer), no
  redirect to a client before it is approved, PKCE S256, single-use state and codes, rotating refresh tokens of its
  own, `iss` in every answer, and the same token validation as `/mcp`. An independent security review found eight
  problems before release, all fixed with tests (the list is in `docs/CLIENT-REGISTRATION.md`). Records in Azure Table Storage (`registration_store.py`).
  Claude's `/mcp`, its metadata and its 401 are the same in both modes (tests lock them). `/privacy` describes the
  records when the flag is on. `deploy/krusgraph.sh --client-registration` prints the commands (one web redirect
  address on the Entra app, the table, the key, the settings) and runs nothing. The earlier facade (`KRUSGRAPH_DCR`,
  `fabric_backend/dcr.py`, `docs/AUTH-DCR.md`) is removed: it handed out the Entra app's client id without a consent of
  its own and changed Claude's metadata when switched on. Unit-tested against a mocked Entra; not deployed.

## 0.7.0 — 2026-10-27

- Home page, round 1 of the brief of 27 October 2026: a shorter lede and a guided example in four steps that follows
  one order to its delivery address. The suggestion for `orders.ship_to_id` is now the engine's own
  (`suggest_relationships` on the synthetic sample, `demo.demo_suggestions()`), with its data check (all 60 orders have
  a `ship_to_id` in addresses, 15 different addresses) and the next candidate that does not hold (customers, 35 of 60).
  The visitor's review is a separate step from the check: accepting decides what the column means in the demo only,
  never "checked", and the graph below follows the same decision. The last step is a result card (what was reviewed,
  what the data shows, the decision, what is still open, next tools with their status) with a summary to copy. Every
  step is in the HTML, so the page reads without JavaScript. The headline and the mascots are unchanged.
- Finding 8 of 27 October 2026: the Glama catalog lists Krusgraph and asks the owner to confirm it with a file.
  `GET /.well-known/glama.json` serves the maintainer's claim (`$schema` and `claim`, a token made to be public) as
  `application/json`, without sign-in and outside the 401 in front of `/mcp`, only when the public host from
  `MCP_PUBLIC_URL` is krusgraph.com; any other host, or none, gets a 404, so a self-hosted copy claims nothing.
- Finding 7 of the live test of 27 October 2026, after a live `create_backend` the maintainer approved: an update of
  `shop_api` with the ship-to relationship confirmed stopped with `would_remove`, because the plan named the reverse
  field `orders_as_ship_to` where the API has `orders`, and `keep_with_confirmed` was empty. `create_backend` and
  `plan_drift` now keep an existing API's field names for the same relationship (the same columns in the same
  direction) unless `confirmed` names them otherwise (`names_kept_from_api` says which), and every `keep_with_confirmed`
  entry carries `field_name` and `reverse_name`. `/docs` and the README document both names in `confirmed`.
  `create_backend` is **Tested end to end (27 October 2026: update in place of shop_api with confirmed)**; creating a
  new API has not run live, and the pages that offer it say both (`tool_status.create_api_status()`).
- Round n15, the live test of 27 October 2026 (Claude through the hosted build `src-df29c45febaec4b0`, main 5adace8,
  against demo / demo_lh / shop; 30 tools read-only, as drafts or as dry runs, no creating call). Status words from
  `tool_status.py`: the tools that ran are **Tested end to end**, the drafts **Tested end to end (a draft; creates
  nothing)**, `create_views`, `create_semantic_model` and `create_data_agent` *tested end to end as a dry run* with
  creating as before; `create_backend` stays Experimental. The notes in the tools' answers now come from
  `tool_status.answer_note()`, so they follow the status instead of saying "not yet run against a live workspace";
  the docs' test status, `llms.txt`, the use cases, the home page's test line and the server's instructions render
  from the same fields. Fixes for what the run found, each reproduced in a test first: `lineage` reads a definition
  once more when Fabric's first answer could change and keeps Fabric's message in a skipped item (`error`, `reason`,
  `hint`); `create_data_agent`'s instructions and examples follow the privacy rules (the key in place of
  `customers.name`; `show_personal_data`); `data_dictionary` with `tables` takes roles and subject areas from the whole
  plan; the drift monitor's notebook installs the tag of the server's version (`v0.6.0`) by default, `main` only when
  asked (the tag is made with each release, docs/PUBLISHING.md).
- Round n13, the Databricks adapter (Draft only: unit-tested with Databricks mocked at its REST API, not yet run against
  a workspace; local stdio server only, `KRUSGRAPH_PLATFORM=databricks`; docs/DATABRICKS.md). Reads a Unity Catalog
  schema through `information_schema`: informational PRIMARY KEY / FOREIGN KEY constraints become K0 / R0 as on a Fabric
  warehouse, column tags feed the personal-data rules (`class.email_address` → P2; a bare `pii` tag → `tag`). Runs the
  checks in Databricks SQL on a SQL warehouse through the Statement Execution API, signed in with Databricks' own
  unified authentication (`databricks-sdk`, `pip install "fabric-backend[databricks]"`). Seven new local tools:
  `databricks_constraints_draft` and `create_databricks_constraints` (RELY only where validate_plan's counts hold; only
  ADD, never DROP; dry run by default), `databricks_pipeline_draft` and `create_databricks_pipeline` (a Lakeflow
  pipeline with the silver and gold rules of the Fabric notebooks as expectations and a quarantine; creates or updates
  the pipeline in place, starts nothing; dry run by default), `databricks_metric_view_draft`, `export_databricks_bundle`
  and `databricks_lineage` (system.access.table_lineage). `create_views` writes Databricks views there. The tools that
  build Fabric items answer `unsupported` on Databricks with the tool that does. The pipeline's SQL ran on SQLite in the
  tests with the same quarantine, per table and rule, as the Fabric silver notebook. One line about it in the hosted
  server's instructions and a section on /docs; nothing else on the site changes before a live run.
- CI runs Python 3.12, which keeps docstring indentation; the golden tool listings compare descriptions after
  `inspect.cleandoc`, so they hold on 3.12 and 3.13 alike.
- Round n13, platform adapters (no answer changed). The engine (inference, validation as counting queries, join paths,
  the graph, drift, dictionary, dbt, the silver logic) is separated from what is platform-specific: reading a source's
  schema, running SQL and building objects now sit behind `fabric_backend/platforms/` (`base.py` the interface,
  `fabric.py` the first adapter, moved out of `server.py`; `local.py` the ODBC string, SQLite, file and columns-list
  sources of the stdio server and the demo, moved out of `mcp_server.py` and `demo_app.py`). The counting, sample and join
  SQL is written through `dialects.py` in the dialect of the connection (T-SQL by default). `docs/ARCHITECTURE.md` says
  what a new adapter implements; `tests/test_architecture.py` checks that the engine imports no I/O library and no
  adapter. `tests/golden/` holds every answer of the engine, of all hosted and local tools, the listings, the
  instructions, the demo and the CLI, committed before the move and unchanged by it.
- Round n12, the layer on top of Microsoft's own Fabric MCP servers (unit-tested; nothing of it has run in Fabric).
  `compare_semantic_model` (read-only): an existing Power BI semantic model against the plan — relationships the model
  lacks, ones a rule or the data contradicts (with the rule or the count), other cardinality, both-way filters, active
  against the plan's spanning forest, links the plan lacks with a `confirmed` entry, columns summed against the
  `summarizeBy` rule, and the suggested measures it lacks; read from the model's TMDL through getDefinition
  (`SemanticModel.ReadWrite.All` or `Item.ReadWrite.All`; the read-only executeQueries is documented as not supporting
  the INFO functions, docs/SCOPES.md) or from `tmdl` files, which need no permission. `semantic_model_draft` suggests
  measures with their reason (row count per fact table, sums only where `summarizeBy` sums) and a `Calendar` table marked
  as the date table, related to `date` columns of fact tables. `gold_views_draft` and `create_gold_views` (dry run by
  default): materialized lake views over the silver tables, one wide view per fact table over the safest many-to-one
  paths, with `CONSTRAINT … CHECK … ON MISMATCH DROP` per key and relationship, each commented with its rule, never over
  a source, silver or foreign table; syntax and status from fabric-docs a2de7f9 (generally available since September
  2026); the SQL ran on SQLite and a local PySpark 4.0.1. `export_item_definitions` (read-only): what the creating tools
  would create, as folders in Fabric's Git format, `create_views`' SQL as a script beside them. Personal data
  (`fabric_backend/privacy.py`): one rule per name pattern (P1–P6), masked in `sample_rows` (hosted and local), left out
  of drafted queries and gold views, masked in the silver quarantine, named in `validate_plan`;
  `show_personal_data=true` shows them; the source's sensitivity label id is named. `deploy/krusgraph.sh
  --client-redirects` prints the az commands for Claude Code, VS Code and Cursor (docs/OPERATIONS.md section 5), runs
  nothing. `docs/LIVE-TEST.md`: the checklist for the next live run. /docs: a section on using Krusgraph beside
  Microsoft's Fabric MCP servers, and what is read about personal data and labels. Thirty-four tools.
- /use-cases no longer calls the GraphQL API and the SQL views "tested end to end": creating the API is Experimental
  (`create_backend` has not been run live; querying an existing API with `describe_backend` and `query_graphql` is tested
  end to end) and the views were tested as a dry run only. The README's note of 25 October and docs/LOVABLE-END-TO-END.md
  said the same of `create_backend`; a test now scans the site, its Markdown and llms texts, the README, docs/ and the
  server instructions for either claim.
- Fixes from an independent review of round n12's code, each with a test: a question grouped by a personal column of a
  table without a key no longer groups by it (one total, and the reason); a mixed-case `gold_schema` is one lower-case
  name for the notebook's guard and its CREATE statements, and the notebook's SQL is a plain string with backslashes and
  triple quotes escaped; the calendar never adds a second active path (a line table whose header already relates to it
  stays inactive); the privacy rules read numbered and qualified names (`phone_no`, `email1`, `address2`, `birth_dt`) and a
  person named in another table (`orders.customer_name`); a suggested measure is matched by its column, so `Amount (EUR)`
  is not re-suggested; `--client-redirects` changes nothing when the app's list cannot be read; `export_item_definitions`
  keeps the gold views to the exported `tables` and refuses two items in one folder; gold views name a personal key they
  keep for a join.
- The status words follow the 26 October protocol (14 steps, no creating call): 16 tools are Tested end to end,
  `create_views` as a dry run; `create_backend` and `list_tables` are Experimental; texts that said the 22 tools of that day
  were tested, or that `create_views` created a schema and a view, are corrected. /local says exactly what leaves the
  machine. The menu says "Pilot projects" (/partners unchanged); the home page's JSON-LD has no price line.

- Drift monitor: the last saved plan is the one with the highest run number for the source (a new `run` column in
  `krusgraph.plans`), then the latest `taken_at`, now kept to the microsecond. Two runs in the same second (the run time
  was cut to whole seconds) could make the next run compare with the older plan and report the same changes again;
  CI's `notebooks` job failed on it once. A plans table from before the column gets it added on the next save.
- A column linked by a `confirmed` entry is settled: it is no longer also inferred to another table or listed in
  `plan.ambiguous`, and a confirmed header link counts for the line key (K5) as the inferred one did (confirming
  `order_items.order_id -> orders` moved the key to `product_id, line_no`). Confirmed entries take the schema's own
  spelling of table and column names, as `check_input` already accepted any case.
- Fixes from an independent review of this round's code, each with a test: the silver notebook can be generated again
  after its first run on a lakehouse without schemas (its own `silver_*` tables are no longer read as sources); its
  ownership mark names the source (`krusgraph.silver = <lakehouse id>/<schema>`), so two notebooks never overwrite each
  other's tables; a table that points at itself is checked until no more rows drop out. The drift monitor never shows
  the webhook address in an error, survives a failed listing of the workspace's items, does not retry (no double
  message), and refuses a `library_ref` that is not a plain ref. Only `--key-vault` switches the app to Key Vault (a
  `key_vault` in the config alone changed the app on `--update`); the full run keeps what `--key-vault` set. Rate limits:
  a zero window is refused at startup, `retry_after` is the slowest bucket's, idle ids are dropped about an hour after
  the last call (as `/privacy` says). Key Vault: a failed re-read after the hour keeps the secret held. Links built
  from `MCP_PUBLIC_URL` (docs, pricing) are parsed instead of split on "/mcp", which broke on a host like
  `mcp.example.com`. The paid-plan check counts `create_drift_monitor`'s dry run as the paid feature it gives away.
  `answer_query_draft` reads markers as whole words ("beräkna" is not "räkna"), takes top N only with a ranking word,
  prefers a column for "per order date", knows "order lines" means the table holding the lines, never groups a table by
  itself, counts per group when no aggregate is named, and lists every number or condition it did not apply.
- `Schema.from_spark` uses `listColumns` with one quoted name (the two-argument form is deprecated since Spark 3.4).
- The local stdio server has `answer_query_draft` (T-SQL only; GraphQL needs an API in Fabric) and, for a lakehouse,
  `silver_notebook_draft` (the notebook without a default lakehouse, since the item ids are not known locally; a schema
  other than `dbo` implies a lakehouse with schemas when `FABRIC_SCHEMAS_ENABLED` is not set). CI has a `notebooks` job
  that installs PySpark 4.0.1 with Java 17 and runs the generated silver notebook and the drift monitor on a local Spark
  (`tests/test_spark_notebooks.py`), so they no longer run only in a sandbox.
- From understanding to building ([docs/NOTEBOOKS.md](docs/NOTEBOOKS.md)); thirty tools. `silver_notebook_draft` and
  `create_silver_notebook` (dry run by default): a Fabric PySpark notebook generated from the plan that writes silver
  tables in a schema of their own, de-duplicated on each key (the latest row by `order_by` or a column named like
  `updated_at` wins), every relationship checked with the rows whose reference is missing in `krusgraph_quarantine`
  with the rule and the reason, each step commented with its rule, idempotent, and guarded twice against writing over a
  source table or a table it did not write. `drift_monitor_draft` and `create_drift_monitor` (dry run by default): a
  notebook and a pipeline with a daily schedule that compare the plan with the last saved one, save it in
  `krusgraph.plans`, and send what changed and which APIs, models and views it reaches to a webhook set as a pipeline
  parameter in Fabric (no secret in the code); the comparison is `plan_drift`'s and `lineage`'s logic as a library
  (`fabric_backend/monitor.py`). `answer_query_draft`: a question in Swedish or English about some tables as T-SQL over
  the safest join path with the rule per step, and as GraphQL for an existing API (or why GraphQL cannot answer it);
  `query_graphql` takes `question`/`tables`/`source` and runs the suggested query. Created through the notebook and data
  pipeline REST APIs (fabric-rest-api-specs a96c37a); without `Notebook.ReadWrite.All` / `DataPipeline.*` the creates
  answer `kind: consent` with the exact scope (docs/SCOPES.md). Unit-tested; the generated silver notebook and the drift
  monitor (two nights) also ran on a local PySpark 4.0.1 against the shop seed; nothing has run in Fabric yet.
- `lineage` (and `plan_drift`'s impact) now finds a GraphQL API over a lakehouse: the API names the lakehouse's SQL
  analytics endpoint as its source item, and the comparison used only the lakehouse's id. Reading the workspace's items
  moved to `lineage.py` (`workspace_edges`, `rest_*`), so the drift monitor uses the same code.
- `create_views` describes its header views (`vw_orders`) in the tool description, the docs page and the README; the
  hosted `sample_rows` passes the column types to the sampling SQL, as the local server does (binary as its size, CLR
  types as text). The plugin skill names the new tools and when to ask; `docs/PUBLISHING.md` notes the open question
  about `argument-hint` in plugin commands on claude.ai.
- Operations before real customers (unit-tested; nothing deployed or run against Azure). Fair-use limits per signed-in
  user (`oid`) and per organisation (`tid`): token buckets, 30/minute and 600/hour per user, 120/minute and 3000/hour per
  organisation by default, configurable or off (`KRUSGRAPH_RATE_*`); a refused call runs nothing and answers
  `kind: rate_limited` with `retry_after`, and only tool calls count, so `initialize`, `tools/list` and Claude's 401
  sign-in challenge are untouched. Anonymous usage statistics (`fabric_backend/usage.py`): one JSON line per tool call
  with tool, outcome kind, duration and dry run, optionally a salted organisation hash, nothing about users or data;
  `/metrics` in the Prometheus format, a 404 unless a token is configured. `/health` for uptime checks, without sign-in
  and without anything about the server. The Entra client secret can be read from Azure Key Vault with the container
  app's managed identity (`fabric_backend/keyvault.py`; as before when not configured), and
  `deploy/krusgraph.sh --key-vault` sets that up. `/privacy` lists exactly what is counted and says whether console
  logs are kept, from the deployment's own settings. `docs/OPERATIONS.md` has the commands, in order, for Key Vault,
  Log Analytics, the 5xx alert and the availability alert; `docs/SECURITY.md` says what is closed and what is open.
- A dormant paid-plan check (`fabric_backend/entitlements.py`, off unless `KRUSGRAPH_ENTITLEMENTS=1`): per organisation,
  from an environment variable or Azure Table Storage; paid features answer `kind: upgrade` with a link to a pricing
  page that does not exist yet, dry runs stay free. With the flag off nothing changes, and a test locks that.
  `docs/PRICING-NOTES.md` says how to switch it on.

- A faster first time: `/start` follows the design sketch (the three steps beside the current step, one at a time
  with JavaScript and all three without it; the real actions are the admin-consent link and the connector URL, no
  sign-in on the site) and its "What will Krusgraph access?" names every scope with the tools that use it, including
  the one the app does not ask for. The first-time error kinds (`sign_in`, `consent`, `no_access`, `capacity`,
  `schema_not_found`, `sql_sign_in`) carry a link to the new docs section "First-time errors", which gives the exact
  clicks per kind. Five first questions for an undocumented lakehouse in the server instructions and on the docs page.
- Fewer tokens per answer (before/after per tool in `docs/INFERENCE.md`): `analyze_schema` no longer repeats the
  constant rule weights and the three per-table centrality maps (the ten most central tables keep their numbers, every
  role its own); `plan_backend` leaves empty notes out and takes `mermaid=false`; `semantic_model_draft`,
  `data_dictionary` and `dbt_schema` take `tables` as names or patterns and are bounded at 60 000 characters (the
  document is cut on a line and the answer says so) instead of answering with a megabyte on 300 tables.
- Naming from the real world (`fabric_backend/infer.py`): a documented synonym table (abbreviations such as `cust`,
  `prod`, `ord`, `emp`; Swedish and German business words in singular and plural), transliteration of `å ä ö ü ß`,
  irregular English plurals (`People` → `person`), the table-kind prefixes `dim_`/`fact_`/`tbl_`/`stg_`/`vw_`, the
  `_sk`/`_bk` key suffixes, Swedish and German line words for K5, a suffix tie-break between two tables that answer to
  the same name, and a suffix guard for the weakest rule. Synonym matches count as R4, carry a `note` on the
  relationship and are listed under `plan.synonyms`; the five public benchmark schemas are unchanged to the number.
  Benchmark: WideWorldImporters (OLTP, 33 tables) and WideWorldImportersDW (star schema, 14 tables) from Microsoft's
  samples, plus four synthetic naming fixtures; before/after per schema in `docs/INFERENCE.md`.
- Compact answers for large schemas (`fabric_backend/compact.py`): `list_tables`, `plan_backend` and `analyze_schema`
  (remote and stdio) take `tables` (names or fnmatch patterns) and `detail` (`auto` = full up to 60 tables and a
  summary above, `full`, `summary`); every answer is bounded at 60 000 characters, a plan that is too large loses its
  diagram first, and the cut says to narrow with `tables`. Measured on 300 and 1 000 synthetic tables in
  `docs/INFERENCE.md` (plan_backend 443 kB → 44 kB, analyze_schema 747 kB → 21 kB at 300 tables).
- `create_ontology` is a regular tool now, dry run by default, no environment flag: it creates the Fabric IQ ontology
  (preview) item from the plan or updates the one of that name (`POST /workspaces/{id}/ontologies`, `updateDefinition`;
  delegated scope `Item.ReadWrite.All`, Contributor on the workspace, a Fabric capacity; checked in
  microsoft/fabric-rest-api-specs `ontology/swagger.json` on 26 October 2026, where the item is marked preview and the
  generation-2 example has the same part layout as the draft). Without the permission it answers `consent` naming the
  scope. The instructions and the docs page tell the one-plan story: API for GraphQL, Power BI semantic model, Fabric IQ
  ontology, wide views and data agent from the same plan, each with a dry run first. Twenty-five tools.
- `suggest_relationships` ranks before the data check: the 26 October live run gave every candidate for
  `orders.ship_to_id` the same score. Role words judged against the target's name and key column (`ship_to` names an
  address), weighted triangular closure (the certainty product of the two links that close the triangle, including a
  shared parent: orders → customers ← addresses), and penalties from the plan (a line table already joins the two, the
  target is a fact table, the source already refers to it). On shop without data: addresses 3.94, the rest 1.5 or less.
  After the check, `final_score` adds the inclusion damped below ten distinct values to the name score.
- `create_views` adds one view per header table: the table a fact table holds the lines of, with its own dimensions
  (`vw_orders` with the customer and, once confirmed, the ship-to address). Found in every benchmark schema: Orders,
  Invoice, ORDERS, SalesOrderHeader and PurchaseOrderHeader.
- TMDL drafts no longer sum CamelCase ids (`PersonID`, `TerritoryID`, `SalesPersonID` in AdventureWorks), codes or label
  numbers (`Status`, `RevisionNumber`, `TaxType`, `ExpYear`); no key, relationship column or id is summed in any
  benchmark schema. A reference with no id word that no rule links is summed until confirmed (pinned by a test).
- The local server's `sample_rows` reads SQL Server's hierarchyid, geography, geometry and sql_variant as text and binary
  columns as their size, so pyodbc's unsupported-type error does not fail the call. SQL text unit-tested only.
- Plugin: `supportUrl` is the issue tracker; the plugin passes `claude plugin validate --strict` (Claude Code 2.1.295,
  26 October 2026).
- `fabric-backend demo`: the 20-minute demo on a laptop (`fabric_backend/demo_app.py`, `docs/DEMO-20-MIN.md`). One local
  page on 127.0.0.1 in the graph explorer's design, four steps with a time budget: connect (a SQL Server over ODBC, a
  folder of CSV / Excel files loaded into SQLite in memory with a standard-library .xlsx reader, a columns list, or the
  synthetic shop schema), the map (plan, roles, subject areas), the health check (validate_plan and
  suggest_relationships as findings with what we saw / what it means / next step / evidence, Accept and Skip, the plan
  updating at once), the value (five questions proposed from the graph and run locally with the SQL, exports:
  dictionary, dbt, a Lovable prompt, the plan, the ER diagram). No account, no cloud, no external script; the figures
  follow the motion brief and prefers-reduced-motion. The site's graph gained a layered layout for any schema. Tests on
  the shop seed and on a CSV / Excel folder; a test that the server binds to 127.0.0.1 only.
- Site: `/local` (the local server over ODBC: SQL Server with Windows sign-in or a Fabric SQL endpoint, what it needs,
  the Claude Desktop configuration, what works locally, the CSV path), the MCP Registry listing named on the home page,
  the docs page and llms.txt, the Claude plugin mentioned as coming soon. `docs/PRICING-NOTES.md` (internal): what a
  free and a paid tier could contain, what would have to be measured per user, what it requires; nothing built.
- `lineage` (read-only, new): which GraphQL APIs, semantic models, views and data agents in the workspace build on a
  source's tables, from each object's own definition (`fabric_backend/lineage.py`), with what a change to one table
  reaches; `plan_drift` adds `impact` for the tables and columns a re-run would drop. `docs/MULTI-SOURCE.md` is the
  design note for a graph over several sources (not built).
- Local server against SQL Server on-prem: the constraint query joins INFORMATION_SCHEMA on the constraint schema too
  (two schemas may share constraint names) and leaves out foreign keys into another schema; `FABRIC_SOURCE_KIND=SQLServer`
  makes the Fabric-only drafts (Direct Lake semantic model, Fabric IQ ontology) answer with an explanation instead of
  wrong output. Tested against recorded INFORMATION_SCHEMA rows (spaces in names, composite declared keys, nvarchar(max),
  datetimeoffset, uniqueidentifier, computed columns, views); no SQL Server was available to run live.
- Claude plugin in `plugin/krusgraph/` (connector reference, skill `fabric-graph-backend`, commands plan / document /
  explain-schema, README, tests); not published; `docs/PUBLISHING.md` says how it is submitted as a plugin bundle.
- Lovable on Fabric without getting stuck: `docs/LOVABLE-END-TO-END.md` maps every step of the chain with its owner,
  whether it is automated and what blocks, with sources. New read-only tool `app_readiness` (keyless and unlinked types,
  write access, one introspection probe, "unknown" with the click path for what Fabric's API cannot read). `app_starter`
  adds the backend piece: a Supabase edge function (client credentials, secrets as Supabase secrets, mutations refused),
  the frontend helper, the per-user alternative and a checklist that starts with the app's own Entra registration.
  Dynamic client registration for agents outside Claude behind `KRUSGRAPH_DCR=1` (`fabric_backend/dcr.py`, design and
  alternatives in `docs/AUTH-DCR.md`): RFC 8414 metadata pointing at Entra, an RFC 7591 registration endpoint that
  answers the app's public client id for allow-listed redirect URIs, nothing stored; off by default, Claude's sign-in
  unchanged. Introspection cannot be set through the Fabric REST API (spec read 26 October 2026), so it stays a
  documented click.
- Review fixes in the stdio server and CLI: the CLI's `semantic-model` writes `schemaName` exactly when the lakehouse has
  schemas (it never did for a lakehouse); a Rayfin `metadata.json` source labels every command's output with the schema
  it read, and `plan`/`definition` accept it too; `views` prints `GO` between batches; a missing `FABRIC_ODBC` answers
  `server_config`; the ODBC string is parsed with braces, quotes and the Server/Database synonyms; `FABRIC_SOURCE_KIND`
  is read without case; a string without a database keeps the drafts' placeholders; every stdio tool opens one
  connection and closes it; a bad `views_schema` is `bad_input`; a failing `create_views` keeps the partial log and the
  warehouse hint (remote too); the stdio tools carry titles and read-only/destructive hints; a missing or wrong columns
  file is one line and exit 2 in the CLI.
- Live run of the consultant, graph and creating tools against the demo workspace (26 October 2026): read-only tools and
  dry runs, then `create_views` for real (schema and one view) and the two other creates answering `consent`; the tool answers, the docs page and the README say what has run live and what has not.
  Site texts updated to the current rules (K0–K5, R0–R4) and the twenty-two tools.

## 0.6.0 — 2026-10-26

- The local stdio server (`fabric-backend-mcp`) gets the SQL-only tools of the remote one over the connection in
  `FABRIC_ODBC`: `validate_plan`, `sample_rows`, `semantic_model_draft`, `join_path`, `data_dictionary`, `dbt_schema`,
  `analyze_schema`, `suggest_relationships` and `create_views` (dry run by default; the ODBC connection gained
  `statement` and `close`). The SQL endpoint host and database come from the ODBC string, the item kind from
  `FABRIC_SOURCE_KIND`, the schemas flag from `FABRIC_SCHEMAS_ENABLED`. The tools that need Fabric item ids stay remote.
- CLI commands from a columns CSV, nothing created: `semantic-model`, `join-path`, `dictionary`, `dbt`, `analyze`,
  `views`. Tested on the synthetic shop schema, including the views applied in SQLite.
- `suggest_relationships` treats an inclusion query that answers no rows as no evidence instead of failing.
- Graph theory on the plan (`fabric_backend/graphs.py`, pure Python, deterministic): certainty per rule (R0/confirmed 1.0,
  verified 0.9, R1 0.8, R2 0.6, R3/R4 0.5) and cost 1/certainty; `analyze_schema` (roles with the numbers behind them,
  degree/betweenness/PageRank, subject areas by label propagation, cycles and multi-path pairs, maximum spanning forest
  of active relationships); `suggest_relationships` (candidate columns ranked by name, type and triangular closure,
  checked against the data with an inclusion count in evidence.py; suggestions only). `join_path` adds the safest path
  next to the shortest; `semantic_model_draft` takes its active set and table roles from the graph; `data_dictionary`
  gets a roles/areas/ambiguity section.
- Review pass: the semantic model draft writes `schemaName` for a lakehouse created with schemas (the REST property
  `properties.defaultSchema`, lakehouse/definitions.json) and omits it for one without, instead of guessing from the
  schema name alone; the Direct Lake expression opens the database name the SQL endpoint actually has (a Fabric SQL
  database's `properties.databaseName`), as `_resolve_source` already resolved it.
- Creating tools with a dry run first: `create_semantic_model` (SemanticModel item from the TMDL draft via
  `POST /semanticModels` / `updateDefinition`), `create_views` (`CREATE OR ALTER VIEW` in a schema of its own on the SQL
  analytics endpoint or warehouse: a wide view per fact table, one per hard-to-read relationship; never DROP), and
  `create_data_agent` (a Fabric data agent through the staging REST API: instructions from the plan, the source as data
  source with the tables selected, example question/T-SQL pairs, publish); `app_starter` (read-only) for an app on a
  created API. A 401/403 from a create answers `kind: consent` naming the missing delegated permission; `docs/SCOPES.md`
  lists permissions per tool and the `az` commands. The SQL connection gained a `statement` runner for DDL.
- Five read-only consultant tools from the same plan, nothing created: `semantic_model_draft` (Power BI model in TMDL,
  Direct Lake on the SQL analytics endpoint, active/inactive relationships, README with decisions), `join_path`
  (shortest relationship chain with T-SQL, or the missing link), `data_dictionary` (Markdown hand-over with optional
  counts), `dbt_schema` (sources with unique/not_null/relationships tests), `plan_drift` (plan vs an existing API's
  definition). New modules semantic_model.py, paths.py, dictionary.py, dbt.py, drift.py; server.py has thin wrappers.
- Security review of the sign-in path (`docs/SECURITY.md`, `tests/test_security.py`): issuer tenant ids compare
  without case; an empty `Bearer` answers `invalid_request`; chunked request bodies are capped at 4 MiB like declared
  ones; the on-behalf-of cache evicts expired entries first and then the oldest half instead of emptying; a token
  endpoint answer without `access_token` is a `TokenError`. Tests cover wrong audience/issuer/tenant/scope, expired and
  immature tokens, `alg: none` and key confusion, altered signatures, path variants around `/mcp`, oversized headers
  and bodies, cache isolation between users, and that no token or secret reaches logs or output.
- Engine: an inference benchmark on Northwind, Chinook, TPC-H, AdventureWorks and Sakila (official DDL as ground
  truth, `tests/fixtures/schemas/`, numbers in `docs/INFERENCE.md`) and the rules it led to: table-wide column
  prefixes (`N_NATIONKEY`), `_code` suffixes, `<X>Header` names, abbreviations of four letters or more, a role before
  the target's name (`manager_staff_id` → staff, rule R4), junction keys (K4) and header-plus-line keys (K5). The shop
  schema's `order_items` now gets `order_id + line_no` by rule K5 without an override. GraphQL field names for
  previously matched columns are unchanged. `plan_backend` suggests `reference + start_date` keys for history tables.

## 0.5.0 — 2026-10-25

- Fabric IQ: `ontology_draft` writes the plan as an ontology (preview) draft: entity types with a key and properties,
  relationship types, data bindings, in the item's generation-2 definition (TMDL parts for `POST /ontologies` or Git),
  plus a Turtle file for the portal's Import ontology and a binding checklist with the rule behind every key and link.
  `create_ontology` exists behind `KRUSGRAPH_ONTOLOGY_WRITE=1` (needs `Item.ReadWrite.All`). CLI `ontology` command and
  `fabric_backend.ontology_files`. Deploy config `ontology_write` turns the create tool on; a large schema's draft keeps
  summary and bindings and says what it left out. Checked against recorded definitions, not live yet.
- Site: robots.txt names the AI crawlers, `/llms-full.txt` serves every Markdown page in one file, llms.txt has a
  Connect section, pages link their Markdown twin with `rel=alternate`, the home page declares the WebSite; the hero
  names the sources it works with and the home graph scrolls inside its card on phones.
- Snowflake and Databricks: Snowflake database items, mirrored Azure Databricks catalogs and mirrored catalogs (preview) are
  source item types next to mirrored databases, each read through its SQL analytics endpoint as Microsoft's REST
  specification documents it; the schema reader's schema match is case-insensitive on every dialect and a missing
  `KEY_COLUMN_USAGE` view (Snowflake) means "no declared keys", so the library, CLI and stdio server plan Snowflake
  and Unity Catalog schemas directly. Docs describe the two routes.
- `list_workspaces`: the workspaces the signed-in account can see, with id and capacity; every other tool now takes
  the workspace by name as well as by id (a duplicate name is reported with the ids to choose from).
- HSTS and `X-Content-Type-Options: nosniff` on every response, the MCP endpoint and the 401 challenge included.
- A request that announces a body over 4 MB is refused with 413 before anything reads it.
- The local stdio server (`fabric-backend-mcp`) answers failures with the same `error`/`kind`/`hint` as the remote
  one and never echoes the ODBC string; the CLI prints an input error as one line and exits 2.
- Input checks: `keys`, `confirmed` and `tables` must name tables and columns that exist (case does not matter);
  a typo is answered as `bad_input` instead of becoming a definition Fabric rejects or an API with missing tables.
  The schema name is escaped inside its SQL literal.
- Engine: the R2 lookup is indexed once instead of rescanning every key per column; a 1 000-table schema plans in
  a tenth of a second instead of ten seconds, with identical output.
- Exact package versions for the server image in `deploy/constraints.txt` (resolved for CPython 3.12 on manylinux,
  audited); the Dockerfile and CI install with it, a weekly workflow audits it, and it is part of the source tag.

## 0.4.0 — 2026-10-25
- Tool errors a user can act on: every MCP tool answers a failure with `error` (plain words), `kind` (a stable code
  such as `not_found`, `no_access`, `capacity`, `sign_in`, `consent`, `schema_not_found`, `table_not_found`,
  `timeout`) and `hint` (what to do next). Fabric's message is quoted only after tokens and secret-bearing headers
  are removed; stack traces never appear. The server's MCP instructions describe the format.
- Deploy check waits for the build it just deployed: the server echoes `KRUSGRAPH_BUILD` on `/healthz`, the deploy
  script sets it to the image's source tag in the full run and in `--update`, and the check passes only when the
  live server reports that tag. `--status` says whether the live build is the one in the checkout.
- `--update` respects `min_replicas` (0 scales to zero, 1 keeps an instance warm); health probes start after a
  second instead of ten so a cold start takes seconds. Seed works on lakehouses without schemas.
- SQL analytics endpoint: 30 s login timeout, 120 s per metadata query, connection closed after the plan.
- Waiting for Fabric's long-running operation tolerates 429/5xx and reports a lost sign-in at once.
- Large `query_graphql` results come back as valid JSON with lists cut to their first items and a `truncated` note.
- CI: plain `pytest` finds `deploy/` (every run since the deployment tests failed at collection); current action
  majors. Tests for the Fabric plumbing, the four tools end to end on the demo schema, the Python API, deployment
  polling and the deploy script's Python 3.8 compatibility. 202 tests.

## 0.3.0 — 2026-10-25

- The "Little Connections" site served by the same process: `/`, `/explore` (the engine's own plan of a synthetic
  shop schema, with the rule behind every link), `/start`, `/support`, `/partners`, restyled `/docs` and
  `/privacy`, styled 404, `sitemap.xml`, `robots.txt`, `llms.txt`, MCP server card, `/lovable`. Self-hosted fonts,
  dark mode, no external resources, CSP, gzip, accessibility audits and browser tests.
- Deploy: `krusgraph.sh --update` (new image only, no Entra, secrets or domains), `--status`, `--check`,
  `company_orgnr` in the config, deploy check covers the site pages and waits for the new revision.
- Privacy page states the logging setup (`--logs-destination none`) and the data path; `docs/PILOT.md` and
  `docs/FET-PLAN.md`.
- Honest wording about which MCP clients are tested today.

## 0.2.0 — 2026-10-21

- Rayfin (Fabric Apps) connector entities from the same plan: entity classes with typed fields, keys and
  `@one`/`@many` relationships, `schema.ts`; CLI, library and MCP tool. Verified with `npx rayfin up`.
- Remote MCP server (Streamable HTTP) with six annotated tools including read-only `query_graphql`; Entra sign-in
  with 401 challenge, protected resource metadata, token validation and on-behalf-of to Fabric and SQL;
  Dockerfile with ODBC Driver 18; Azure Container Apps deploy script.

## 0.1.1 — 2026-10-21

- Fixes from the first live run: by-name lookup skips the SQL analytics endpoint that shares the lakehouse's
  name, create tolerates Fabric's `202` with an empty body, every action spelled out in the definition, SQL
  endpoint accepted as a resolved source.

## 0.1.0 — 2026-10-21

- Tables in a Fabric lakehouse, warehouse or SQL database → an API for GraphQL item with inferred keys and
  relationships (rules K0–K3, R0–R3, ambiguity reported rather than guessed); library, CLI and MCP server.
