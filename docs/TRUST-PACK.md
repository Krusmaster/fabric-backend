# Krusgraph trust pack

For a buyer's security, privacy and procurement team. Round n199, 10 November 2026. Written from the repository as it
stands at commit `7c2a2b3` (main). Every statement names the file that shows it. Where the repository cannot show
something, the row says **To confirm by the founder**. Nothing here claims a certification, an audit, compliance with a
standard, or a partnership with or endorsement by Microsoft, Anthropic or anyone else.

Krusgraph is published by Kruse Consulting AB, Sweden. Its code is public and source-available under the Business Source License 1.1 (`LICENSE`);
versions published up to and including commit `1046e2e723ca726dfd7c2c0571dcfcdb72d3db31` (24 December 2026) stay
under the MIT licence (`NOTICE`, `docs/LICENSING.md`). It is run by one person (`SECURITY.md`).

Updated in round n212 (11 November 2026): a Standards table at the end of section 9, the same as on `/trust`, and the
lines that still said no tool deletes anything (the data product page's Delete from Fabric came in round n198).

Updated in round TR1 (9 December 2026): the status rows for the attestation, the workload name, the workload app's
publisher verification, the Marketplace offer and the BCDR plan, as `WORKLOAD-ATTESTATION.md` states them on 9 December
2026 (round AT1).

Related files, read for this pack: `docs/TRUST.md` (every statement with its source), `docs/SECURITY.md` (sign-in
review), `docs/SCOPES.md` (permissions per tool), `docs/DPA-DRAFT.md`, `docs/ISO27001-SELF-ASSESSMENT.md`,
`docs/WORKLOAD-PUBLISH.md`, the attestation `fabric_backend/page_templates/WORKLOAD-ATTESTATION.md`,
`docs/LIFECYCLE-DESIGN.md`, `docs/CONNECT-DESIGN.md`. How a pilot starts and ends: `docs/PILOT-ONBOARDING.md`.

## 1. The two ways a customer uses Krusgraph

| | Krusgraph for Fabric (the workload) | Krusgraph for Claude (the MCP server) |
| --- | --- | --- |
| What it is | The item **Krusgraph** inside Microsoft Fabric | An MCP server the person adds to Claude or another MCP client |
| Code | `workload/` (editor), `fabric_backend/workload_api.py`, `fabric_backend/workload_host.py` (engine routes) | `fabric_backend/server.py`, `fabric_backend/mcp_server.py` |
| Address | `https://workload.krusgraph.com` | `https://krusgraph.com/mcp` |
| Entra app | `Krusgraph workload (dev)`, client id `853a0cf0-7d35-42b7-b384-26178755a72a` (`docs/WORKLOAD-PUBLISH.md`) | the Krusgraph app; its client id is set at deploy time and shown on `https://krusgraph.com/it` (`deploy/azure_containerapp.py`) |
| AI model | None (`fabric_backend/offering.py`, `NO_AI`) | The person's own AI client (for example Claude) receives the tools' answers |
| Status | Public preview. The name `Krusgraph.Modeler` was registered on 3 December 2026 and is published to an organisation's tenant on request; the listing in Fabric's Workload Hub is pending (`docs/PUBLISHING-READINESS.md`) | Live at krusgraph.com |

Both run on the same engine (`fabric_backend/`) and the same hosted service.

## 2. What Krusgraph reads, and what it never stores

**Krusgraph for Fabric** reads:

- workspace, lakehouse, schema, table and column names and data types (`workload_api.py`, `run_schemas`, `run_review`);
- counts from the check against the rows: rows, empty values, duplicates, orphans. The check "returns counts, never a
  value" (`workload_api.py`, `run_check`, `check_totals`);
- the item's own state and the items it built, in the customer's workspace.

It reads counts, not rows, for the review and the check, and stores no rows
(`fabric_backend/page_templates/WORKLOAD-ATTESTATION.md`, "OneLake" and "Data Residency").

**Krusgraph for Claude** reads the same metadata and counts. In addition, when the person asks, it reads up to 20 sample
rows (`sample_rows`) and the results of read-only GraphQL queries (`query_graphql`). These pass through the server's
memory to the person's MCP client and are not kept (`SECURITY.md`, `docs/SCOPES.md`). Columns that look like personal
data by name are masked unless the person asks (`fabric_backend/privacy.py`).

**What is stored, and where:**

| What | Where | Holds | Kept | Source |
| --- | --- | --- | --- | --- |
| `review.json`, `source.json`, `outputs.json`, `item.json` | The Krusgraph item's own definition, in the customer's Fabric workspace | The accepted keys and relationships, the chosen lakehouse and schema, the choices and ids of items built, the last Create's summary. No token, no row value | Until the customer deletes the item | `WORKLOAD-ATTESTATION.md` ("OneLake", "Item Definition Portability"), `workload/Workload/app/items/ModelItem/` |
| The items Krusgraph builds (notebooks, views, pipeline, semantic model, report, API for GraphQL, ontology, data agent, App) | The customer's workspace | Ordinary Fabric items | Until the customer deletes them | `docs/LIFECYCLE-DESIGN.md` §0 |
| Background operations of the Krusgraph item and of `/app` | Azure Table Storage, Sweden Central | The step, its state and its answer: names, counts, Fabric's messages, people's names where shown; the person as a hash. No table rows, no token | Readable for 2 days, then deleted by the sweep, which a new operation or sign-in starts | `fabric_backend/operations.py`, `fabric_backend/page_templates/PRIVACY.md` |
| The guided path's decisions | Same | The step, and the keys and links accepted or rejected, with table and column names; the person as a hash | 4 hours after the latest change, then the same sweep | `fabric_backend/flow_state.py` |
| A file downloaded from the Krusgraph item | Same | The file | Until it is fetched, at most 10 minutes; then the same sweep | `fabric_backend/file_links.py` |
| Access tokens | Server memory only, keyed by a hash | The access token the client sends, and the on-behalf-of tokens for Fabric and SQL | Until shortly before they expire; never written to disk or logs | `fabric_backend/entra.py`, `docs/SECURITY.md` |
| Workload console log | Azure Log Analytics, Sweden Central, when switched on | One JSON line per route: route, output, kind, duration. "No token, no body, no table contents, no item names" | `log_retention_days`, 30 to 730 days; 0 means not stored | `workload_api.py` (`log`), `deploy/azure_containerapp.py`, `deploy/krusgraph.example.json` |
| MCP usage record | Same | Tool name, outcome kind, duration, dry run, optionally a salted hash of the tenant id. No user id, no IP address | Same | `fabric_backend/usage.py`, `fabric_backend/page_templates/PRIVACY.md` |
| A row per organisation that signs in (off by default, `KRUSGRAPH_ORG_LOG`) | Azure Table Storage, Sweden Central | The tenant id, days of first and latest use, the number of calls, the latest error kind, a name the operator types, and people as salted hashes. No user id, no IP address, no item names | 180 days after the organisation's latest day; the hashes 30 days | `fabric_backend/org_log.py`, `fabric_backend/page_templates/PRIVACY.md` |
| Rate-limit counters | Server memory, per replica | Salted hashes of user id and tenant id | Rolling minutes and hours | `fabric_backend/limits.py` |
| Sign-in records for clients that sign in at `/mcp/connect` (Claude's connector dialog since n169, and other MCP clients) | Azure Table Storage, Sweden Central, encrypted (AES-256-GCM) with Krusgraph's own key | The sign-in in progress, Microsoft's tokens, Microsoft's refresh token | 10 minutes; 60 seconds; the refresh token is used for at most 90 days from the first sign-in and deleted by a sweep after that, which starts when a new sign-in record is written and, only with `KRUSGRAPH_TOKEN_SWEEP_TIMER=1` (off by default), also on a timer, every 10 to 12 minutes per replica | `fabric_backend/registration_store.py`, `docs/CLIENT-REGISTRATION.md` |
| The pilot's tenant id | `deploy/krusgraph.json` (`workload_allowed_tenants`), git-ignored, never in the repository | The tenant id only | Until the pilot ends | `docs/WORKLOAD-PUBLISH.md`, A2 |

The live log retention is not in the repository. `https://krusgraph.com/it` renders the live value. **To confirm by the
founder** before a pilot: the value is 30 days or more and Log Analytics is switched on (`docs/WORKLOAD-PUBLISH.md`,
TODO 8).

## 3. Where it runs

- Microsoft Azure, region **Sweden Central** (EU), one Azure Container App. The region is the `location` key that
  `deploy/krusgraph.sh` passes to `deploy/azure_containerapp.py` (`deploy/krusgraph.example.json`:
  `"location": "swedencentral"`).
- Fabric public cloud only. Customers in every Fabric region reach the same service in Sweden Central. For a tenant
  outside the EU, its names and counts are processed in Sweden in transit (`WORKLOAD-ATTESTATION.md`, "Data Residency").
- Everything Krusgraph builds stays in the customer's workspace, in the customer's region.
- A customer can run the same code in its own Azure subscription and region ([SELF-HOSTING.md](SELF-HOSTING.md); on
  27 December 2026 nobody has run the steps outside the maintainer's tenant). Krusgraph for Fabric is not part of that self-hosted option today (`offering.py`).

## 4. How it signs in

- Microsoft Entra ID only. The person signs in with their own work account. The Fabric editor gets every token from the
  Fabric host (`acquireFrontendAccessToken`); it has no sign-in library and no password (`WORKLOAD-ATTESTATION.md`).
- **Delegated permissions only.** Every call runs as the signed-in person, with that person's own Fabric rights. The
  engine exchanges the person's token on their behalf (on-behalf-of) for a Fabric or SQL token (`entra.OnBehalfOf` in
  `fabric_backend/entra.py`). Krusgraph can reach nothing the person cannot reach. Neither app has application
  permissions.
- **No long-lived tokens.** "Krusgraph holds no long-lived tokens. Every call runs as the signed-in user, on behalf of
  that user, while the item is open" (`docs/LIFECYCLE-DESIGN.md`, §0). Anything that runs while nobody is looking runs
  inside the customer's Fabric, under the customer's own identity, in the pipeline Krusgraph made.
  The one exception is on the MCP path: for a client that signs in at `/mcp/connect` (Claude's connector dialog
  included), Microsoft's refresh token is kept encrypted, is used for at most 90 days from the first sign-in and is deleted by a
  sweep after that (section 2); a
  Claude connector added earlier at `/mcp` leaves none. Krusgraph for Fabric keeps no refresh token.
- Tokens are checked before anything runs: RS256 signature against Microsoft's keys, expiry, audience, issuer, the
  delegated scope, and the tenant allow-list. 20 cases are tested (`docs/SECURITY.md`, `tests/test_security.py`,
  `tests/test_entra.py`).
- Only allowed tenants are served. The workload engine answers only tenants on `KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS`
  (`fabric_backend/entra.py`). Any other tenant sees "Krusgraph is not turned on for your organisation yet." and nothing
  is read (`docs/WORKLOAD-PUBLISH.md`, A2).
- Creating is never automatic. Every creating action is a dry run first. Nothing is created until the person chooses
  Create (Fabric) or calls a tool with `dry_run=false` (MCP). The MCP tools never delete (`docs/TRUST.md`, "What
  the tools may change"). In Fabric, only the data product page's Delete from Fabric removes items: only items listed in
  that Model's `outputs.json` and of the types Krusgraph makes, never a lakehouse, warehouse or table, only in the data
  product's own workspace, after a dry run and the data product's name typed by the person (`fabric_backend/product_life.py`,
  `tests/test_n198_product_page.py`, `tests/test_n210_retire_ids.py`).

## 5. Delegated permissions, and why

### Krusgraph for Fabric: the workload app `853a0cf0-…`

From the attestation (`WORKLOAD-ATTESTATION.md`, "Microsoft Entra Access") and `docs/WORKLOAD-DEV.md` (§7).
Which of the narrow or broad scopes are granted on the app today is **To confirm by the founder** (Entra → App
registrations → API permissions); the customer's admin sees the exact list on the consent screen.

| Permission (API) | Why | Needed? |
| --- | --- | --- |
| `Fabric.Extend` (Power BI Service) | The workload runs inside Fabric | Yes |
| `Workspace.Read.All` (Power BI Service) | List the workspace and its lakehouses | Yes |
| `Lakehouse.Read.All` (Power BI Service) | Read the lakehouse and its SQL endpoint | Yes |
| `Item.ReadWrite.All`, or the narrower `Notebook.ReadWrite.All`, `DataPipeline.ReadWrite.All`, `SemanticModel.ReadWrite.All`, `Report.ReadWrite.All`, `GraphQLApi.ReadWrite.All`, `DataAgent.ReadWrite.All` (Power BI Service) | Create or update only the items the person chooses, after the dry run | Yes, for Create |
| `Workspace.ReadWrite.All` (Power BI Service) | Since 18 December 2026: create workspace folders, the one the Krusgraph item's outputs go in and, when Archive is switched on, `_Archive`; when Archive is switched on, move Krusgraph's own items into `_Archive` and back. Nothing is deleted, and Krusgraph never renames, changes settings of or deletes a workspace; the permission itself allows changing workspaces, within the person's own workspace role | Yes, for the folder (without it the items go to the top of the workspace) and for Archive |
| `user_impersonation` (Azure SQL Database) | Read column metadata and run the counting queries of the check on the SQL analytics endpoint | Yes |
| `Dataset.ReadWrite.All` (Power BI Service) | One refresh of the new semantic model after Create | Optional |
| `DataPipeline.Execute.All` (Power BI Service) | Run once or Schedule the new pipeline, only when the person ticks it | Optional |
| `Tenant.Read.All` (Power BI Service) | One read-only preflight: List Tenant Settings, to say whether a setting an output needs is on. Answers only for a Fabric administrator | Optional |
| `Capacity.Read.All` (Power BI Service) | Read the capacity's SKU before publishing a data agent | Optional |

### Krusgraph for Claude: the Krusgraph app

From `fabric_backend/access.py`. All rows but `Dataset.Read.All` equal `REQUIRED_SCOPES` in
`deploy/azure_containerapp.py` (kept equal by `tests/test_n146_one_source.py`). Detail per tool: `docs/SCOPES.md`.

| Permission (API) | Why |
| --- | --- |
| `User.Read` (Microsoft Graph) | Sign-in only |
| `Workspace.Read.All` (Fabric) | List workspaces, find a workspace by name |
| `Item.Read.All` (Fabric) | List items; read a pipeline's latest runs for lineage |
| `GraphQLApi.ReadWrite.All` (Fabric) | Create or update the one API for GraphQL named in the call; read an API's definition (Fabric has no read-only scope for it) |
| `GraphQLApi.Execute.All` (Fabric) | Run the read-only GraphQL queries the person asks for; mutations are refused |
| `Notebook.ReadWrite.All` (Fabric) | Create or update notebooks, only with `dry_run=false` |
| `DataPipeline.ReadWrite.All` (Fabric) | Create or update a pipeline definition, only with `dry_run=false` |
| `Item.ReadWrite.All` (Fabric) | Create or update a semantic model, report, ontology or data agent, only with `dry_run=false`; read semantic model definitions |
| `user_impersonation` (Azure SQL Database) | Column names, counting queries, up to 20 sample rows on request, and `create_views` with `dry_run=false` |
| `Dataset.Read.All` (Power BI Service, since 24 November 2026) | Read-only: `verify_build` reads a semantic model's refresh history and runs the report cards' DAX figures. An organisation that consented before that date grants admin consent again; until then those lines say not checked |

Opt-in on this app (round n220, 11 November 2026), demanded by the deploy check only when `pipeline_execute` is on in
`deploy/krusgraph.json` (`OPTIONAL_SCOPES` in `deploy/azure_containerapp.py`, `OPT_IN` in `fabric_backend/access.py`):

| Permission (API) | Why |
| --- | --- |
| `DataPipeline.Execute.All` (Fabric, shown as Power BI Service in Entra) | Run once or Schedule the pipeline `create_pipeline` made, from the chat, only after a dry run that shows what runs and when and the person's confirmation. Fabric's Job Scheduler runs and schedules a pipeline only with `DataPipeline.Execute.All` or `Item.Execute.All` (microsoft/fabric-rest-api-specs `dataPipeline/swagger.json`; Learn, Job Scheduler, read 11 November 2026); the narrower one runs pipelines and no other item type. A schedule also needs `DataPipeline.ReadWrite.All`, granted above |

Without it the hosted MCP app creates the pipeline but does not run or schedule it: the answer names the permission, the
admin's steps (API permissions, add the delegated permission, grant admin consent, reconnect) and "Run it in the Fabric
portal". Not requested on this app: `Item.Execute.All`, `Workspace.ReadWrite.All` (`docs/SCOPES.md`).

## 6. "No AI" by default, and the opt-in paths

| Path | AI model? | Who receives data | Source |
| --- | --- | --- | --- |
| Krusgraph for Fabric (default) | **None.** The keys and relationships come from the engine's named rules; the check counts rows | Krusgraph's service (Sweden Central) and the customer's Fabric. Nothing goes to an AI provider | `offering.py` (`NO_AI`), `fabric_backend/infer.py`, `docs/INFERENCE.md` |
| A data agent Krusgraph creates | Fabric's own AI, when someone asks the agent | Microsoft, under the customer's Fabric terms. Krusgraph is not involved after Create | `offering.py` (`NO_AI`) |
| Krusgraph for Claude (opt-in: the person adds the connector) | The person's own AI client | The tools' answers (names, counts, and the sample rows and query results the person asks for) go to the person's client and its AI provider: **Anthropic** when the client is Claude. Krusgraph does not send data to Anthropic itself; the customer's own agreement with the client vendor covers it | `fabric_backend/access.py` (`flows_md`), `offering.py` (`WAYS`) |
| The Claude agent in the customer's own Azure | **Design only, not built.** Off by default, opt-in per tenant, runs on Claude in Microsoft Foundry in the customer's own Azure subscription. Anthropic's page says prompts and completions stay within Azure for "Hosted on Azure", and only usage metadata and content flagged by Anthropic's safety systems go to Anthropic | `docs/LIFECYCLE-DESIGN.md` §7 |

Anthropic holds the OAuth client credentials of the Claude connector directory listing. That is a sign-in credential,
not a flow of customer data from Krusgraph to Anthropic (`docs/TRUST.md`, "Subprocessors").

## 7. Sub-processors

| Sub-processor | What | Where | When |
| --- | --- | --- | --- |
| Microsoft (Azure) | Container Apps (the service), Log Analytics (logs, when switched on), Table Storage (MCP sign-in records), Key Vault (client secret, when switched on), Container Registry (the image) | Sweden Central | Always, for the hosted service (`deploy/azure_containerapp.py`, `docs/DPA-DRAFT.md` §6) |
| Anthropic | None for Krusgraph for Fabric. For Krusgraph for Claude, Anthropic is the customer's own AI vendor, not Krusgraph's sub-processor. For the designed Claude agent, Anthropic would be reached through the customer's own Foundry deployment | — | Only when the customer opts in to a Claude path (section 6) |

Microsoft Fabric is the customer's own Microsoft service, not a sub-processor of Krusgraph. Whether the DPA should
list Anthropic at all for the Claude paths is a question for the lawyers (section 9).

## 8. How to revoke access

| Step | Who | Where | Effect |
| --- | --- | --- | --- |
| Remove admin consent, or delete the app | The customer's Entra admin | Entra admin centre → **Enterprise applications** → the Krusgraph app (or Krusgraph workload app) → **Permissions** or **Properties → Delete** | No new tokens. A token already issued stays valid until it expires (60 to 90 minutes; `docs/SECURITY.md`, open question 1) |
| Delete the Krusgraph items | A user or workspace admin | The Fabric workspace | Removes `review.json`, `outputs.json` and the rest |
| Delete the items Krusgraph built, if not wanted | A user or workspace admin | The Fabric workspace, or Delete from Fabric on the data product page (a dry run, then the data product's name typed) | Krusgraph deletes nothing on its own (`fabric_backend/product_life.py`) |
| Turn off the tenant setting | The customer's Fabric admin | Admin portal → Tenant settings → Additional workloads | The workload is hidden |
| Remove the tenant from Krusgraph's lists | Krusgraph | `workload_allowed_tenants`, Fabric's Publish tab (`docs/WORKLOAD-PUBLISH.md`, "Withdrawing a pilot") | The engine stops answering at once |
| Disconnect the connector | The person | Their MCP client | Their client stops calling |

## 9. Status: what is and is not in place

| Item | Status | Source |
| --- | --- | --- |
| Microsoft Entra publisher verification, Krusgraph app (MCP) | The /it page states it is verified (Kruse Consulting AB, domain krusgraph.com). The record is in Entra, not in the repository. **To confirm by the founder** with a screenshot of the consent screen | `fabric_backend/page_templates/it.html` (`#verified-publisher`), `docs/TRUST.md` |
| Microsoft Entra publisher verification, workload app `853a0cf0-…` | **Done.** Whether the app's name matches the workload is **to confirm** | `WORKLOAD-ATTESTATION.md`, "Microsoft Entra Access"; `docs/WORKLOAD-PUBLISH.md`, step 2 |
| Fabric workload vendor attestation (`Krusgraph.Modeler`) | **Published**, last updated 9 December 2026, no longer marked Draft. Open points marked Not yet or To confirm. Not signed; Microsoft's Preview review not done | `fabric_backend/page_templates/WORKLOAD-ATTESTATION.md`, `docs/WORKLOAD-PUBLISH.md`, step 6 |
| Fabric workload name `Krusgraph.Modeler` | **Registered** on 3 December 2026 by the upload of version 1.0.1987, active in the publisher's tenant; published to selected pilot tenants and to Microsoft's Fabric test tenant, shown in Workload Hub as "Krusgraph (preview)". Not yet: the validator run with the Preview stage from a second tenant, Microsoft's Preview review, a public listing in Workload Hub | `WORKLOAD-ATTESTATION.md`, "Workload Information"; `docs/WORKLOAD-PUBLISH.md`, steps 1, 3 and 4 |
| Microsoft Marketplace offer | **Live** since 8 December 2026: the transactable SaaS offer `krusgraph`, Team and Business plans, each with a one-month free trial, activated automatically on purchase | `WORKLOAD-ATTESTATION.md`, "Monetization"; `fabric_backend/offering.py` (`MARKETPLACE_LISTING_URL`) |
| ISO/IEC 27001 | **Not held.** A self-assessment against the 93 Annex A controls exists; it is not a certification | `docs/ISO27001-SELF-ASSESSMENT.md`, `SECURITY.md` |
| SOC 2 | **Not held** | `SECURITY.md` |
| Penetration test, independent security assessment | **Not done.** A penetration test is planned; no date fixed yet | `WORKLOAD-ATTESTATION.md`, "Security general"; `docs/WORKLOAD-PUBLISH.md`, TODO 5 |
| Privacy review | **Not done.** A review by a lawyer is planned; no date fixed yet | `docs/WORKLOAD-PUBLISH.md`, TODO 6 |
| Conditional Access | **Not tested** | `WORKLOAD-ATTESTATION.md` |
| GDPR roles | Working position: the customer is the **controller**; Kruse Consulting AB is the **processor** for the hosted service. `docs/DPA-DRAFT.md` notes this should be confirmed by each side's lawyer, since Krusgraph holds no table contents | `docs/DPA-DRAFT.md` |
| Data processing agreement | **Template to be drafted with a lawyer.** `docs/DPA-DRAFT.md` is a project draft, not legal text and not reviewed | `docs/DPA-DRAFT.md` |
| Business continuity and disaster recovery plan | **Written, not rehearsed.** RTO and RPO stated as targets, not measurements; a rehearsal is described, not yet run | `docs/BCDR.md`, `docs/BCDR-REHEARSAL.md`, `WORKLOAD-ATTESTATION.md` |
| Service level agreement | **None** during Preview. Support by email, best effort, one person | `SECURITY.md`, `WORKLOAD-ATTESTATION.md` |

### Standards, one row each (round n212)

The founder, 11 November 2026: buyers ask first about certifications, ISO and standards, so this is public on `/trust`
(`fabric_backend/page_templates/TRUST.md`, "Standards") with the same rows. A self-assessment is the maintainer's own
reading of the repository; none of these rows says Krusgraph meets a standard.

| Standard or requirement | What Krusgraph has | What it does not have | What would come next |
| --- | --- | --- | --- |
| ISO/IEC 27001:2022 | A self-assessment against the 93 Annex A controls (`docs/ISO27001-SELF-ASSESSMENT.md`, updated in n212 for the incident process and the supplier pack) | No certification, no certification body, no external audit; controls marked missing remain (access review, the maintainer's devices, independent review) | Close the missing rows; an independent review (5.35); the certification decision stays **To confirm by the founder** (below) |
| NIS2 (Directive (EU) 2022/2555) and the cybersäkerhetslag (SFS 2025:1506) | `docs/SECURITY-SUPPLIER.md` (roles, subcontractors, Article 21 measures), `docs/INCIDENT-RESPONSE.md`, the disclosure policy at `/security` | No assessment by an authority or a lawyer; the notification time is a proposal; no penetration test; no SLA | Re-read the legal sources against the primary texts; the founder confirms the notification time; an external penetration test |
| GDPR | `/privacy` (`fabric_backend/page_templates/PRIVACY.md`), no table contents stored (section 2), the sub-processor list (section 7), data in Sweden Central, `docs/DPA-DRAFT.md` | The DPA is a project draft, not legal text and not signed; no privacy review | The DPA written with a lawyer (clauses below); a privacy review |
| Microsoft's publisher requirements for Fabric workloads and Marketplace | Entra publisher verification of the Krusgraph app (MCP), stated on `/it` (screenshot **To confirm by the founder**); the vendor attestation at `/workload/attestation` (`fabric_backend/page_templates/WORKLOAD-ATTESTATION.md`, Microsoft's template, `docs/HUB-ATTESTATION.md`); the Marketplace policy notes (`docs/MARKETPLACE-CERTIFICATION-NOTES.md`) | The attestation is not signed and not reviewed by Microsoft; Microsoft's Preview review not done; no public listing in Workload Hub; the workload app's name matching the workload is to confirm. Done since: publisher verification of the workload app, the name registered, the Marketplace offer live (8 December 2026) | The validator run with the Preview stage from a second tenant (`docs/WORKLOAD-PUBLISH.md`, step 7), then Microsoft's Preview review |
| Accessibility (WCAG 2.1, levels A and AA; round A11Y1, 30 November 2026) | axe-core 4.14.0 (pinned in `tests/fixtures/a11y1_axe/`) in CI on every sitemap page and the editor's fixture pages (`tests/fixtures/n198/`, `n225/`), at 375 and 1280 px, light and dark (`tests/test_a11y1_axe.py`); the live editor in the W13 harness when the workload's packages are installed; findings in `docs/ACCESSIBILITY.md`, the statement at `/accessibility` | No statement that the site or the editor meets WCAG; no screen-reader, magnifier or voice-control test; the editor not checked in Fabric's own frame and themes; the dry run's data flow boxes (FlowView) left to round U1 | A manual screen-reader and keyboard pass, then the editor in Fabric's light and dark themes |

`/trust` also says in one sentence what `/robots.txt` asks (rounds n212 and SE1): every crawler may read the site,
AI training crawlers included (the founder's decision of 29 November 2026, replacing n212's opt-out); private paths
(the MCP endpoints, sign-in) are kept out; it is a request, not a technical block (`fabric_backend/discovery.py`, `docs/SITE.md`).

**When ISO 27001 or SOC 2 would make sense.** A certification is a cost in money and time for a one-person company.
It makes sense when buyers make it a hard gate in procurement, more than once; when there is revenue to pay for the
audit and the yearly surveillance; and when there is more than one person, so roles can be separated. For Nordic and EU
buyers ISO 27001 is the more common ask; SOC 2 is more common in the United States. The self-assessment
(`docs/ISO27001-SELF-ASSESSMENT.md`) lists the gaps to close first. The decision is **To confirm by the founder**.

**What the DPA needs (clauses to list, not legal text).** For the lawyer to draft:

1. Parties and roles (controller, processor), and the case where Krusgraph holds no personal data.
2. Subject matter, duration, nature and purpose (per path: Fabric workload, MCP server).
3. Types of personal data and data subjects (users' identity claims; personal data in names or sample rows on the MCP
   path).
4. Documented instructions: the person's own actions in the item or tool calls.
5. Confidentiality of the people who process the data.
6. Technical and organisational measures (annex; from this pack and `docs/TRUST.md`).
7. Sub-processors: the list, notice of changes, the right to object.
8. International transfers (none planned beyond Sweden Central; Microsoft's own terms).
9. Help with data subjects' requests.
10. Breach notification: channel and time limit.
11. Help with impact assessments and prior consultation.
12. Deletion or return at the end.
13. Audit and information rights, sized for a one-person processor.
14. Liability, term, governing law (Sweden), venue.
15. What happens on the opt-in AI paths (who is whose vendor).

**Customers under NIS2 and the Swedish cybersecurity act** (round n211). A customer covered by NIS2 (Directive (EU)
2022/2555) or the cybersäkerhetslag (SFS 2025:1506) must manage security in its supply chain and will ask Krusgraph
as a supplier. Three documents answer that, with their status:

| Document | Status |
| --- | --- |
| `docs/SECURITY-SUPPLIER.md`: what Krusgraph is in the customer's supply chain, roles (customer information owner, Kruse Consulting AB system owner of the hosted service), what is and is not in place, subcontractors, and the Article 21 measures against what Krusgraph has | Written. Its legal sources were partly **Unverified** (primary hosts not reachable when written): re-read before it is sent |
| `docs/INCIDENT-RESPONSE.md`: detect, assess, contain, notify affected customers, review | Written. The notification target is a proposal: **To confirm by the founder** |
| The disclosure policy at `/security` (`fabric_backend/page_templates/SECURITY-POLICY.md`) and `/.well-known/security.txt` (RFC 9116, Policy pointing at `/security`) | In place |

Neither document says Krusgraph meets the act; Kruse Consulting AB is probably not itself an entity under it (to confirm
with a lawyer). `/trust` has the same section for the public.

## 10. Answers to a standard vendor security questionnaire

Today = in place, with the file that shows it. Planned = written down as a step, not done. Not applicable = does not
apply to how Krusgraph works. **To confirm by the founder** = the repository cannot show it.

| # | Question | Status | Answer | File |
| --- | --- | --- | --- | --- |
| 1 | How do users authenticate? | Today | Microsoft Entra ID only, the person's own work account. No local accounts, no passwords | `fabric_backend/entra.py`, `WORKLOAD-ATTESTATION.md` |
| 2 | Is MFA supported or enforced? | Today | Enforced by the customer's own Entra policies at sign-in; Krusgraph does not weaken them | `docs/SECURITY.md` |
| 3 | Conditional Access? | Planned | Not tested yet | `docs/WORKLOAD-PUBLISH.md`, TODO 7 |
| 4 | Least privilege, role-based access? | Today | Delegated permissions only; every call runs with the person's own Fabric rights; no application permissions; creating needs the person's own Contributor role | `docs/SCOPES.md`, `docs/TRUST.md` |
| 5 | Can access be revoked? | Today | Remove admin consent or delete the app in Entra; existing tokens expire within 60 to 90 minutes | `fabric_backend/page_templates/it.html`, `docs/SECURITY.md` |
| 6 | Tenant isolation? | Today | Tokens are validated per tenant; the workload engine serves only allow-listed tenants; on-behalf-of tokens are cached per user, never shared | `fabric_backend/entra.py`, `tests/test_security.py` |
| 7 | Encryption in transit? | Today | HTTPS only; the ingress refuses plain HTTP (`allowInsecure: False`); HSTS; storage account TLS 1.2 minimum | `deploy/azure_containerapp.py`, `docs/SECURITY.md` |
| 8 | Encryption at rest? | Today, partly | No table contents are stored by Krusgraph. MCP sign-in records are encrypted by the application with its own key; background operations and the guided path's decisions (names and counts) are not. Azure's own encryption at rest for Storage and Log Analytics is Microsoft's platform default, **to confirm by the founder** against Microsoft's documentation | `fabric_backend/registration_store.py` |
| 9 | Key and secret management? | Today, partly | Client secret can live in Azure Key Vault, read by managed identity; never logged. Whether the live service uses Key Vault: **To confirm by the founder** (`--doctor`) | `fabric_backend/keyvault.py`, `docs/OPERATIONS.md` §2 |
| 10 | What customer data do you store? | Today | None from tables. Metadata and counts pass through memory during a call. The item's state stays in the customer's workspace | `SECURITY.md`, section 2 above |
| 11 | Do you use customer data to train AI models? | Not applicable | Krusgraph for Fabric uses no AI model. Krusgraph trains no model | `offering.py` (`NO_AI`) |
| 12 | Data location? | Today | Azure Sweden Central (EU) only | `deploy/krusgraph.example.json`, `deploy/azure_containerapp.py` |
| 13 | Data deletion on request or at contract end? | Today, partly | The customer deletes its items itself. Krusgraph removes the tenant id from its lists. Logs age out at the retention setting; deleting log lines earlier on request: **To confirm by the founder** | `docs/WORKLOAD-PUBLISH.md`, `docs/DPA-DRAFT.md` §5 |
| 14 | Logging and monitoring? | Today, partly | Content-free usage and route logs; `/health`; alert commands written but not yet run. A correlation id per workload request on every log line and in every error (since WB8, 23 November 2026; not yet seen live); the Fabric activity id is logged beside it only when Fabric sends one | `fabric_backend/usage.py`, `workload_api.py` (`log`), `docs/OPERATIONS.md` §4, `docs/SECURITY.md` open question 11 |
| 15 | Log retention? | To confirm by the founder | A setting from 30 to 730 days; the live value is on `/it` | `deploy/azure_containerapp.py`, `docs/TRUST.md` "Logs" |
| 16 | Backups? | Planned | No backup of Krusgraph's own records is taken today. A daily copy of the tables to a second region is built and can be switched on by the operator; it is not on today. `--backup` exports the MCP sign-in table by hand; not yet run against the live subscription. Customer state lives in the customer's Fabric, not with Krusgraph, and the service is rebuilt from the public repository with one script | `docs/BCDR.md` §5, `docs/OPERATIONS.md` §8.3, `WORKLOAD-ATTESTATION.md` |
| 17 | Business continuity and disaster recovery? | Today, partly | A written plan with RTO and RPO as targets, not rehearsed; a rehearsal is described, not yet run. A continuity section says what someone else needs if the maintainer is unavailable | `docs/BCDR.md`, `docs/BCDR-REHEARSAL.md`, `docs/OPERATIONS.md` §9 |
| 18 | Incident response? | Today, partly | A reporting address, a disclosure policy (`/security`), `security.txt` and a written process for a one-person supplier (detect, assess, contain, notify, review). The time to notify customers is a proposal: **To confirm by the founder**. Alerts not yet switched on | `SECURITY.md`, `docs/INCIDENT-RESPONSE.md`, `docs/ISO27001-SELF-ASSESSMENT.md` 5.24 to 5.28 |
| 19 | Breach notification to customers? | To confirm by the founder | To be set in the DPA (channel and time limit) | `docs/DPA-DRAFT.md` §5 |
| 20 | Vulnerability management? | Today | Pinned Python dependencies, weekly `pip-audit`, Dependabot for Python, GitHub Actions and the editor's npm packages (monthly; npm major versions are left out and moved in rounds of their own), an SBOM on every push | `deploy/constraints.txt`, `.github/workflows/audit.yml`, `.github/dependabot.yml`, `.github/workflows/sbom.yml` |
| 21 | Penetration testing? | Planned | Not done. Planned; no date fixed yet (the attestation states this variance, 3 December 2026) | `WORKLOAD-ATTESTATION.md` "Security general"; `docs/WORKLOAD-PUBLISH.md` TODO 5 |
| 22 | Secure development? | Today | Open source; automated tests on every push, including token validation; security review of sign-in with each case tied to a test; error text scrubbed of tokens | `.github/workflows/ci.yml`, `docs/SECURITY.md`, `fabric_backend/errors.py` |
| 23 | Who has access to production? Staff access? | To confirm by the founder | One person maintains the service. The roles needed are named; who holds them is outside the repository. Azure and Entra admin sign-in use Microsoft's mandatory MFA | `SECURITY.md`, `docs/ISO27001-SELF-ASSESSMENT.md` 5.17, 8.2 |
| 24 | Background checks, security training? | Not applicable / To confirm by the founder | One-person company | `SECURITY.md` |
| 25 | Container and host hardening? | Today | The server runs as an unprivileged user (`USER 10001`); request bodies capped at 4 MiB; CSP `frame-ancestors` only Fabric and Power BI; CORS only for those origins; no cookies | `Dockerfile`, `fabric_backend/server.py`, `WORKLOAD-ATTESTATION.md` |
| 26 | Rate limiting, abuse protection? | Today, partly | Per user and per tenant on MCP tool calls; unauthenticated requests are not limited by the app | `fabric_backend/limits.py`, `docs/SECURITY.md` open question 3 |
| 27 | Sub-processors? | Today | Microsoft Azure only for the hosted service; see section 7 | `docs/TRUST.md`, `docs/DPA-DRAFT.md` |
| 28 | Certifications? | Not held | No ISO 27001, no SOC 2, no other | `SECURITY.md` |
| 29 | Private Link, private networking? | Not applicable today | The editor and engine are on the public internet. Customers whose data may not leave their Azure can self-host the MCP server | `WORKLOAD-ATTESTATION.md` "Private Links", `offering.py` |
| 30 | Change management? | Today | Every change is a commit on GitHub with tests in CI; versions in `CHANGELOG.md`; only the latest version is supported | `SECURITY.md`, `CHANGELOG.md` |

## 11. Keeping this pack true

When a file named here changes, the row changes in the same commit. Any row marked **To confirm by the founder** is
answered by the founder, with the date, before this pack is sent to a buyer.
