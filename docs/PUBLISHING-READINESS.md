# Publishing readiness: the Krusgraph Fabric workload

Round W11, 15 November 2026. Where the workload stands against Microsoft's publishing flow, one table per stage: what
Microsoft requires, our status (**met**, **gap**, **unknown**), the evidence, the smallest fix and who does it (a round or
the founder). It updates `docs/HUB-READINESS.md` (n178, 9 November) and sits next to the founder's runbook
`docs/WORKLOAD-PUBLISH.md` (n195), which keeps the click-by-click steps. Nothing was uploaded, created, changed or
submitted in Fabric, Entra, Azure or Partner Center by this round. Business matters (contacts, customers, prices) are in
the private repository, not here.

**Status words.** *met*: the repository or a recorded run shows it. *gap*: known to be missing. *unknown*: nothing here
proves it either way, usually because it needs a run in Fabric or a page we could not open. A "met" on an attestation
point means the draft answers it truthfully, not that Microsoft accepted it.

## Sources (read 15 November 2026)

Microsoft Learn, `learn.microsoft.com/fabric/extensibility-toolkit/…` (ms.date / last update as shown on the page):

| # | Page | ms.date / updated |
| --- | --- | --- |
| R1 | `publish-workload-flow`: now redirects to `publishing-overview` | 2026-04-08 / 2026-09-29 |
| R2 | `publishing-requirements-overview` | 2026-04-08 / 2026-09-29 |
| R3 | `publishing-requirements-general` | 2025-12-15 / 2026-02-17 |
| R4 | `publishing-requirements-workload` (learn.microsoft.com/fabric/extensibility-toolkit/publishing-requirements-workload) | 2026-02-24 / 2026-03-11 |
| R5 | `publishing-requirements-item` | 2026-02-24 / 2026-03-04 |
| R6 | `publishing-vendor-attestation-template` | 2026-02-24 / 2026-08-30 |
| R7 | `tutorial-publish-workload` | 2025-11-18 / 2026-09-29 |
| R8 | `tutorial-validate-workload` | 2025-12-15 / 2026-02-17 |
| R9 | `manifest-overview`, `manifest-workload`, `manifest-product`, `manifest-item` | 2025-12-15 / 2026-03-04 to 2026-09-29 |
| R10 | `how-to-configure-workload-media-section`, `how-to-monetize-workload` | 2025-12-15 / 2026-02-17 |

Partner Center, `learn.microsoft.com/partner-center/marketplace-offers/…`: P1 `create-new-saas-offer` (2026-07-22 /
2026-10-01), P2 `plan-saas-offer` (2026-07-22), P3 `create-new-saas-offer-listing` (2025-01-29 / 2025-09-25), P4
`create-new-saas-offer-technical` (2026-08-10 / 2026-09-01).

**Unverified (could not open):** the Publishing Request Form `https://aka.ms/fabric_workload_publishing` (outside this
session's network; its page 2 is known only from the founder's reading, `docs/WORKLOAD-PUBLISH.md` step 8);
`create-new-saas-offer-technical-publish` (404); krusgraph.com and workload.krusgraph.com (the proxy refused both, so
no live link was fetched by this round; CI's `hub-readiness` job fetches them). No page read describes test accounts
Microsoft needs for validation, or a review time.

**Microsoft's pages contradict themselves in four places** (worth asking, below): 3.1.2.1 says the product icon is
240×240 while its automated check takes 16 to 64 px; 3.1.5 says the banner is 1920×240 while its check lists the same
16 to 64 px; the image checks allow SVG while the package takes only PNG/JPEG; and `how-to-monetize-workload` allows
billing outside Marketplace while 1.3.1 requires a published Marketplace offer at Preview.

## The flow, in short [R1][R2][R7]

1. Register a `[Publisher].[Workload]` name: at the first upload, in the **Confirm workload Name** dialog; "permanently
   reserved in your tenant after confirmation and can't be changed". The workload part is at most 32 characters.
2. Test cross-tenant: **Publish → Selected tenants**, up to 20 tenant ids, up to 10 minutes to show; each target admin
   turns on *Users can see and work with additional workloads not validated by Microsoft*.
3. Run Microsoft's validator (`microsoft/fabric-extensibility-toolkit-validator`) [R8].
4. **Preview:** submit the Publishing Request Form, answer Microsoft's feedback; the workload is listed in the Workload
   Hub to every tenant with a Preview badge.
5. **General availability:** submit the same form again to remove the badge; 5.1 and 5.2 become required.

The Marketplace offer (1.3.1) is required already at Preview, so Partner Center runs in parallel from step 1.

## Where we are (9 December 2026)

Round TR1, with the facts the attestation states since round AT1 (9 December 2026). The tables below are updated to
match where a row changed.

- **Marketplace offer: met.** The SaaS offer `krusgraph` has been live since 8 December 2026: transactable from the
  start (the founder's decision PUB-2, so no listing-only "Contact me" exception for 1.3.1 is needed), a Team and a
  Business plan, each with a one-month free trial, auto activation. Listing: `https://marketplace.microsoft.com/en-us/product/kruseconsultingab1793351674921.krusgraph` (`offering.MARKETPLACE_LISTING_URL`).
  Still open for 1.3.1 and 1.3.2: a package built with `--offer-url` set to that listing, uploaded and published to the
  selected tenants (not recorded as done).
- **Publisher verification of the workload app: met.** Whether the app's name matches the workload (4.1.4): **to
  confirm**.
- **BCDR (2.6): plan written**, `docs/BCDR.md`, not rehearsed; its targets are not measurements.
- `Krusgraph.Modeler` **1.0.1987**: registered and active in the publishing tenant, published to selected pilot
  tenants and to Microsoft's Fabric test tenant, shown in Workload Hub as **Krusgraph (preview)**.
- Attestation: no longer **Draft**; dated "Last updated 9 December 2026", open points still marked Not yet or To
  confirm, not signed.
- Not done yet: the validator run with the Preview stage from a second tenant; Microsoft's Preview review; a public
  listing in Workload Hub. No service level agreement during Preview.
- General availability: Microsoft has said it expects a few onboarded customers and adoption feedback (Microsoft's
  stated expectation; stage 3 below).

## Where we were (7 December 2026)

Round PV3. What **the founder reported on 7 December 2026**, not confirmed by a file, a ticket answer or a recorded
upload in this repository (**Unverified** until written down as `docs/WORKLOAD-PUBLISH.md` asks):

- The name-registration blocker is resolved, and the founder can add other tenants to `Krusgraph.Modeler` by hand
  (stage 1). This agrees with the 3 December state below; no newer version is recorded.
- The Publishing Request Form was submitted. No reference number came back; the stage, version and whether the
  attestation went with it are not known. Status of the request: **submitted (founder's report), contents unknown**.
  When it was sent, 1.3.1/1.3.2 (offer), 2.1.1/4.1.4 (verified app) and the validator run were still gaps and the
  attestation was still **Draft**, so expect Microsoft's feedback on those.
- Everything else is as on 3 December: no second tenant beyond Microsoft's test tenant recorded, validator not run,
  publisher verification and the Marketplace offer gaps, attestation draft with 2.3 and 2.4 open.

The ordered list of what is left: **Next steps to Preview**, below the ranked blockers.

## Where we were (3 December 2026)

Round PV2. Only the version, the date and status words; the blocker table and the stage tables below are updated to
match.

- `Krusgraph.Modeler` **1.0.1987**, uploaded 3 December 2026: the name is **registered**; status **Active in tenant** in
  the publishing tenant, shown in the Workload Hub there as **Krusgraph (preview)**, publisher Kruse Consulting AB.
- `Org.Krusgraph` **1.0.1395**: still **active** next to it.
- Selected tenants: **published** to Microsoft's test tenant (3 December 2026); pilots **next**. Validator: **not
  run**. Marketplace offer: **gap**. Publisher verification of the workload app: **gap**. Attestation: **draft**, with
  Trial, monetization, 4.1 and 4.2 answered (7 December 2026: reading, checks, drafts and dry runs free; creating
  items needs a Team or Business plan with a one-month free trial; the 4.1 and 4.2 variances stated); 2.3 and 2.4
  open. Preview request: **not started**.

### Before that (15 November 2026)

- `Org.Krusgraph` runs in the company tenant; the last package uploaded was **1.0.1074** (the founder's test of 12
  November 2026, `CHANGELOG.md`, round n225), Entra app `853a0cf0-7d35-42b7-b384-26178755a72a`.
- `Krusgraph.Modeler` is built by CI but has never been accepted by Fabric: its upload on 10 November failed with the
  name-registration error (`docs/WORKLOAD-PUBLISH.md` step 1). Nothing in this repository records the answer to the
  support ticket; **unknown** whether it is solved.
- The Marketplace landing page and webhook exist, off by default (`docs/MARKETPLACE-SETUP.md`); the DEV offer
  `krusgraph-dev` is for preview testing only and never goes live (same page, section 5). No production offer exists.

## Blockers, ranked

| # | Blocker | Stage | Who |
| --- | --- | --- | --- |
Re-ranked 7 December 2026 (PV3). Ranked by what a Preview review cannot pass without, then by how long it takes.

| # | Blocker | Stage | Who |
| --- | --- | --- | --- |
| — | ~~The permanent name is not registered~~ **Solved 3 December 2026:** `Krusgraph.Modeler` 1.0.1987 uploaded, name registered, Active in tenant; the founder reported on 7 December 2026 that the blocker is resolved and tenants can be added by hand | 0 | done (ticket still to close) |
| 1 | ~~No published production Marketplace offer~~ **The offer is live since 8 December 2026** (9 December 2026, TR1). Left: the license link (1.3.1, 1.3.2) in a package built with `--offer-url`, uploaded and published | 2, 4 | one build, then founder (upload) |
| 2 | ~~The workload's Entra app has no publisher verification~~ **Publisher verification done** (9 December 2026, TR1). Left: whether the app's name matches the workload (4.1.4), to confirm | 0, 2 | founder (Entra) |
| 3 | Attestation no longer a draft since 9 December 2026 (AT1), with open points (2.3 Conditional Access not tested live; 2.4 retention not confirmed live at 30 days or more, and whether our correlation id counts as the activity id; 4.1 and 4.2 stated as variances, Microsoft's view unknown), unsigned. The code side of 2.3 and 2.4 was checked in AT1 (7 December 2026), apart from the deploy doctor's retention check | 2 | founder (steps 5, 7, 12); a round allowed in `deploy/` for the doctor check |
| 4 | `Krusgraph.Modeler` is published to selected pilot tenants and Microsoft's Fabric test tenant (9 December 2026); nothing recorded here from a run in a second tenant | 1 | founder, the target tenant's admin |
| 5 | Validator not run against a published `Krusgraph.Modeler` (it asks for a run from a tenant other than the publishing one) | 1, 2 | founder |
| 6 | The request form was sent (founder's report, 7 Dec 2026) before 1 to 5 were met; what it contained is unknown | 2 | founder (record it; answer Microsoft's feedback) |
| 7 | 99.9% uptime SLA stated as a general requirement; one container app, no SLA during Preview | 0, 3 | founder (decision) |

## Next steps to Preview (7 December 2026)

In order. Owner: **founder** (needs the founder's own sign-in or decision), **round** (a build round, repository only),
**Microsoft**. A Preview listing is Microsoft's decision; nothing below claims it.

| # | Step | Owner | What success looks like |
| --- | --- | --- | --- |
| 1 | Write down the state in Fabric: **Govern → Workloads → Krusgraph.Modeler**, active version and status; the tenants on the Publish tab | founder | `docs/WORKLOAD-PUBLISH.md` "Where things stand" names the version, the status and the tenant count, with the date read |
| 2 | Record the submitted request form: stage, workload id, version, attestation URL, Sections I and II attached or not; keep any confirmation e-mail | founder | `docs/WORKLOAD-PUBLISH.md` step 8 has these filled in; replies from Microsoft logged there with dates |
| 3 | Ask support to close ticket 2611201420002110, or say what is still open on their side | founder, then Microsoft | a closing date (or Microsoft's open point) in the ticket log of `docs/WORKLOAD-PUBLISH.md` step 1 |
| 4 | Second-tenant test: add a test tenant on the Publish tab and to `workload_allowed_tenants`, redeploy (runbook step 4, A2); in that tenant the admin steps of `docs/PILOT-ONBOARDING.md` Path B; **+ New item → Krusgraph**; Review on the synthetic shop schema | founder; the test tenant's admin | the item opens and Review answers in the second tenant, with no "not turned on for your organisation" message; the date and version written in `docs/WORKLOAD-PUBLISH.md` |
| 5 | In the same second tenant: a Conditional Access policy (for example, multifactor required) for the test user; one error in the editor followed by its **Reference for support** to a log line | founder | 2.3: what the editor shows under the policy, written down; 2.4: one Reference found in the logs |
| 6 | Proposed round: check 2.3 and 2.4 in code (below, "Proposed round for 2.3 and 2.4") | round | **Done in code, 7 December 2026 (AT1), except the deploy-doctor retention check** (it would live in `deploy/`, which this round may not touch; stays open for a round allowed there). The tests named below pass; the attestation text says what the code does and keeps the live checks open |
| 7 | Log retention live: `log_retention_days` 30 or more with Log Analytics attached (`deploy/azure_containerapp.py`), redeploy | founder | `https://krusgraph.com/it` shows 30 days or more |
| 8 | Publisher verification and rename of the Entra app (runbook step 2). **Publisher verification done** (9 December 2026); the app's name matching the workload still to confirm | founder | the blue verified badge on the consent screen; the app named "Krusgraph" |
| 9 | Production Marketplace offer (D2, D3; `docs/MARKETPLACE-SETUP.md`), published and live. **Done: live since 8 December 2026** | founder, then Microsoft (offer certification) | a live offer page on one of the three Microsoft hosts |
| 10 | Build with `--offer-url <live offer page>`, upload the new version, publish it to the selected tenants | round (build in CI), founder (upload, publish) | `build-package` prints no "not ready" line; the new version is Active in tenant and on the Publish tab |
| 11 | Run Microsoft's validator from the second tenant with `--workload-stage Preview` (runbook step 7). Not done yet | founder | a report with no failed required test, kept next to the runbook |
| 12 | Attestation final: tick 2.3 and 2.4 from steps 5 to 7; ask Microsoft whether the 4.1 and 4.2 variances are accepted at Preview; remove the Draft paragraph, redeploy (**done 9 December 2026, AT1**); Sections I and II filled and signed | founder | `/workload/attestation` without **Draft.**; no point on it says Not yet without Microsoft having accepted it |
| 13 | Give Microsoft the request's final details (version, attestation URL) in the thread of the submitted request, or submit again if Microsoft asks | founder | Microsoft's written acknowledgement of the request with the final version |
| 14 | Microsoft's review: feedback answered until Microsoft decides | Microsoft, founder answers | Microsoft's written decision. Only then may any page say the workload is listed |

Steps 1 to 3 cost minutes and should come first: they say what Microsoft is reviewing. Steps 4 and 5 can run in the
same session. Step 9 is done (the offer is live since 8 December 2026); step 10 builds on it.

### Proposed round for 2.3 and 2.4 (proposed in PV3; done in AT1 on 7 December 2026, except (c))

**What AT1 changed.** 2.4: the correlation id now reaches the error of a background operation and the worker
thread's log lines (`fabric_backend/operations.py`; before AT1 those errors had no reference), the editor keeps the
starting request's id for a lost or unfinished operation and shows the reference on Create's cards and on an error said
once for several cards; (a) is `tests/test_at1_support_reference.py` (sync and background) and `at1Reference.test.tsx`;
(b) is `docs/OPERATIONS.md` section 4.1. (c) is **not done**: the deploy doctor is `deploy/azure_containerapp.py`
`doctor()`, under `deploy/`, which AT1 was not allowed to change; the proposal for that round is to read
`az monitor log-analytics workspace show --query retentionInDays` in the doctor's Log Analytics row (`OK` at 30 or more,
`VARNING` below, "not checked" when `az` has no sign-in; read only). 2.3: the editor's `mfa` answer carried the MCP
client's hint (confirmed by a test); it now has the editor's own words (`workload_api.EDITOR_HINTS`, also for
`sign_in` and `sql_sign_in`, whose MCP hints named the MCP client too); the MCP surface keeps `errors.HINTS`. The claims
challenge is still not handed back: documented in `docs/HUB-ATTESTATION.md` 2.3 with the proposed flow; not built,
because whether the toolkit's host serves `acquireAccessToken` with claims is **Unverified**. Live checks stay steps 5
and 7.

The proposal as PV3 wrote it:

- **2.4, verify what exists.** `fabric_backend/workload_api.py` `correlation_id()` (WB8) and the route wrapper that sets
  the `x-krusgraph-correlation-id` response header and adds `correlation_id` to every error body (`reply()`); the
  editor's `newCorrelationId()` and `CORRELATION_HEADER` in `workload/Workload/app/items/ModelItem/engineClient.ts`
  and the "Reference for support" in `ModelItemViews.tsx`. Tests today: `tests/test_wb8_correlation.py` (id on every
  log line, replaced when missing or odd, Fabric's `ActivityId`/`RequestId` logged beside it, no leak between
  requests, CORS) and `correlation.test.tsx`. A round could add: (a) a test that an on-behalf-of refusal (the error
  path a support call is most likely about) logs the id and returns it; (b) a short support runbook in
  `docs/` with the Log Analytics query that finds a request by its Reference; (c) a check in the deploy doctor that
  `log_retention_days` is 30 or more and a Log Analytics workspace is set, since the id is useless if console logs go
  nowhere (`deploy/azure_containerapp.py`, `log_retention_days`; `/it` reads `KRUSGRAPH_LOG_RETENTION_DAYS`,
  `fabric_backend/pages.py`). Whether Microsoft counts our own id as the activity id stays a question for Microsoft.
- **2.3, verify the error a user sees.** An Entra refusal for multifactor or Conditional Access (AADSTS50076, 50079,
  50074, 53003) is classified as kind `mfa` in `fabric_backend/errors.py` `_aadsts()`. The hint for `mfa` in
  `errors.HINTS` tells the user to sign in again "in your MCP client", which does not fit the editor in Fabric; whether
  the editor shows that hint is **Unverified**. The editor gets tokens only from `acquireFrontendAccessToken`
  (`engineClient.ts`, `FabricAuthenticationService.ts`) and does not pass a claims challenge back to Fabric. A round
  could: confirm with a test which hint the editor's `mfa` answer carries and, if it is the MCP one, give the editor
  its own wording; and document that a claims challenge is not handed back (Microsoft's SDK page says that handling is
  not yet available). The live test stays step 5 above.


## Stage 0. Registration and prerequisites (both stages) [R2][R3][R9]

| Microsoft requires | Status | Evidence | Smallest fix | Who |
| --- | --- | --- | --- | --- |
| `[Publisher].[Workload]` name, workload part ≤ 32 characters, reserved for good at first upload | met | `Krusgraph.Modeler` 1.0.1987 uploaded and confirmed 3 Dec 2026, Active in tenant (`docs/WORKLOAD-PUBLISH.md` step 1, ticket log) | none | — |
| Publishing tenant defined | met | company tenant (`docs/WORKLOAD-PUBLISH.md:14`) | none | — |
| Verified custom domain, no `*.onmicrosoft`; frontend a subdomain with at most one extra segment; HTTPS | met | `build_package.py` `check_frontend_url`; `workload.krusgraph.com` | none | — |
| Entra app multitenant, redirect `{frontend}/close`, Application ID URI on the verified domain | met (Org.Krusgraph); unknown (Krusgraph.Modeler URIs added?) | `docs/WORKLOAD-PUBLISH.md` A1 | run A1 once, then check | founder |
| App type "Web" | unknown | the app has SPA redirects (`docs/HUB-READINESS.md` 1a) | ask Microsoft whether SPA passes 2.1.3 | founder asks |
| Publisher verification on the Entra app, before publishing | met (9 Dec 2026) | `WORKLOAD-ATTESTATION.md`, "Microsoft Entra Access"; `docs/WORKLOAD-PUBLISH.md` step 2 | none | — |
| `/close` runs only `window.close()` | met | `fabric_backend/workload_host.py`; `tests/test_workload_host.py` | none | — |
| CORS for `*.powerbi.com`, `*.fabric.microsoft.com`; CSP frame-ancestors | met | `fabric_backend/workload_api.py` (`FRAME_ANCESTORS`); `tests/test_workload_api.py` | none | — |
| 99.9% uptime SLA | **gap** | one Azure Container App, no SLA (`docs/HUB-READINESS.md` 1a) | decide what to state; the attestation says what is true | founder |
| Page load under 3 s | unknown | not measured in the Fabric frame | measure once in Fabric | round (after upload) |
| Package: only BE/FE, Product.json ≤ 50 KB, package ≤ 20 MB, ≤ 15 assets of ≤ 1.5 MB, PNG/JPEG | met | `build_package.py` `check()` (50 KB, 20 MB); 8 PNG assets in `workload/Workload/Manifest/assets/images/` | none | — |
| Asset file names alphanumeric or hyphen, ≤ 32 characters | unknown | our names have underscores (`Workload_Hub_SlideMedia_1.png`, from the starter kit); Fabric accepted them in every upload up to 1.0.1074 | leave; rename only if Microsoft's review asks | — |
| Unique semantic version per upload | met | `build_package.py` `default_version` (1.0.<commits>) | none | — |

## Stage 1. Selected tenants (testing before the request; no Microsoft review) [R1][R7]

| Microsoft requires | Status | Evidence | Smallest fix | Who |
| --- | --- | --- | --- | --- |
| A registered name to publish beyond the own tenant | met | as stage 0 (3 Dec 2026) | none | — |
| Up to 20 tenant ids on the Publish tab; target admin turns on the "not validated" setting and consents | ready on paper | `docs/WORKLOAD-PUBLISH.md` steps 4–5; `docs/PILOT-ONBOARDING.md` | follow the runbook | founder, target admins |
| Our server answers the target tenant | ready on paper | `workload_allowed_tenants` (`docs/WORKLOAD-PUBLISH.md` A2) | add each tenant id, redeploy | founder |
| Microsoft's test tenant in the audience for a Preview request | met (published 3 Dec 2026); whether the form needs more is unknown | the form, as read by the founder (`docs/WORKLOAD-PUBLISH.md:133`); not on Learn | add it on the Publish tab and to `workload_allowed_tenants`; confirm with Microsoft | founder |
| Validator run, ideally from another tenant | **gap** | not run (`docs/WORKLOAD-PUBLISH.md` step 7); CI pre-check `.github/workflows/hub-readiness.yml` | run it after the first selected-tenant publish | founder |

## Stage 2. Preview listing in the Workload Hub [R4][R5][R6]

Only the points with something to do or to know are listed; the full row-by-row table of every requirement is
`docs/HUB-READINESS.md` section 1, whose statuses still hold except where this table says otherwise.

| # | Microsoft requires | Status | Evidence | Smallest fix | Who |
| --- | --- | --- | --- | --- | --- |
| 1.1 | Clear value | met (draft) | `assets/locales/en-US/translations.json` `Workload_Hub_Description` | none | — |
| 1.2.1 / 1.2.2 | Terms and privacy URLs, HTTPS, 200–399 | met offline; live unknown | `workload/Workload/Manifest/Product.json:86`–`:91`; routes in `fabric_backend/pages.py:51`, `:71`, `:1291` | CI `hub-readiness` fetches them | — |
| 1.3.1 | Published Marketplace offer; license URL on azuremarketplace / appsource / marketplace.microsoft.com | offer met (live since 8 Dec 2026); license link **gap** until the next package | the offer: `offering.MARKETPLACE_LISTING_URL`; the template `Product.json` still holds the MIT licence on GitHub | **W11:** `build-package --offer-url <the listing>` fills it and refuses `krusgraph-dev`, preview links and other hosts (`build_package.py:157`); upload and publish that version | one build, then founder |
| 1.3.2 | Offer link correct | **gap** until the next package | as 1.3.1 | as 1.3.1 | founder |
| 1.3.3 / 1.3.4 | Publisher name clear, the same as the Marketplace listing | met in manifest; the offer is published by Kruse Consulting AB | `Product.json:59` "Kruse Consulting AB"; `WORKLOAD-ATTESTATION.md`, "Monetization" | none | — |
| 1.4.1 | Attestation URL in `supportLink.certification.url`, following the template | met (no longer a draft since 9 Dec 2026, AT1); open points marked Not yet | `build_package.py` `ATTESTATION_URL`; `fabric_backend/page_templates/WORKLOAD-ATTESTATION.md` ("Last updated 9 December 2026") | answer the open points | founder |
| 1.4.2–1.4.5 | Getting started, at a glance, static learning pages, documentation URL | met / 1.4.4 unknown | `Product.json` `learningMaterials`, `slideMedia` (YouTube embed plus one image) | none | — |
| 2.1.1 / 4.1.4 | Verified Entra app; name and publisher aligned with the workload | 2.1.1 met (publisher verification done, 9 Dec 2026); 4.1.4 **to confirm** | `WORKLOAD-ATTESTATION.md`, "Microsoft Entra Access": the app's name matching the workload still to confirm | confirm the app's name in Entra (rename to "Krusgraph" if it is not) | founder |
| 2.1.2 | Static dependency on `Fabric.Extend`, user consent | met (own tenant); other tenants unknown | `docs/HUB-READINESS.md` 1b | confirm on the first selected tenant | founder |
| 2.3 | Conditional Access | unknown | not tested | test once with a CA policy in a test tenant | founder |
| 2.4 | Customer-facing monitoring, ≥ 30 days, activity id | **gap** | a correlation id per request on every log line and in every error since WB8 (`tests/test_wb8_correlation.py`), not yet seen live; 30-day retention not confirmed live; whether an own correlation id counts as the activity id is unknown | confirm retention on /it and follow one Reference for support to a log line; ask Microsoft about the id | founder |
| 2.10 | English default | met | only `assets/locales/en-US` | none | — |
| 3.1.2.1 | Product icon "(240x240)"; the check takes 16–64 px | unknown | `Workload_Icon.png` 64×64, passes the check | ask Microsoft which applies | founder asks |
| 3.1.2.2–3.1.2.7 | Favicon, create, small, tab and active icons | met (files) | 32×32 favicon, 48×48 item, 24×24 small, 48×48 active; `tests/test_workload_manifest.py` | none | — |
| 3.1.5 | Banner 1920×240 | met | `Workload_Hub_Banner.png` 1920×240 | none | — |
| 4.1 / 4.2 | Security assessment, privacy review (attested) | **gap** (variance stated) | since 3 Dec 2026 the attestation states each variance: the publisher's own review and assessment; a penetration test and a review by a lawyer planned, no date fixed yet | whether Microsoft accepts the variance at Preview is unknown; ask | founder |
| 4.4 | Compliance attestation | met (draft) | states none; claims no certification | none | — |
| 5.2.1 / 5.2.2 | Help URL; support contact on the product page | met / unknown | `Product.json:83` → /support (mail link in `page_templates/support.html`) | check in the Hub page after upload | founder |
| 6.1–6.5 | ALM, Private Links, Data Hub, lineage, labels (attested) | draft answers | `docs/HUB-READINESS.md` 1b | Microsoft decides; lineage the likeliest question | founder asks |
| Item 2.6, 2.7, 7.2 | Multitasking; creation under powerbi.com and fabric.microsoft.com; workspace actions | unknown | not tested (`docs/HUB-READINESS.md` 1c) | one manual pass in Fabric, noted in `docs/WORKLOAD-DEV.md` | founder |
| Item 3.x–6.x | Ribbon, canvas, dialogs to the style guide | unknown | starter kit components; manual | the validator's guided manual tests | founder |
| Form | Publishing Request Form (stage, tenant id, workload id, version, attestation URL) | submitted (founder's report, 7 Dec 2026); contents and stage **Unverified**; no reference number | `docs/WORKLOAD-PUBLISH.md` step 8 | record what was sent; answer Microsoft's feedback; give the final version and attestation URL once 1.3.1, 2.1.1 and the validator are done | founder |
| Attestation I + II | Company details and signed letter to Microsoft; only Section III hosted | not started | `docs/WORKLOAD-PUBLISH.md` step 6 | fill and sign when no point says Not yet | founder |

## Stage 3. General availability [R1][R4]

| Microsoft requires | Status | Evidence | Smallest fix | Who |
| --- | --- | --- | --- | --- |
| Everything of stage 2 | gap | above | above | — |
| Same request form again | not started | — | after Preview feedback | founder |
| 5.1 Live-site contacts given to Microsoft | met (draft) | attestation names the support mailbox | confirm the contact | founder |
| Microsoft's stated expectation for GA (said by Microsoft, not a numbered requirement here) | **gap** | a few onboarded customers and adoption feedback | onboard customers and collect their feedback | founder |
| 5.2 Supportability: SLA and contact methods, linked from the workload page, aligned with the Marketplace listing | **gap** | no SLA during Preview; /support has a mail link only | write the support terms; link them from /support and the listing | founder (decision), then a Website round |
| 99.9% uptime SLA (general requirement) | **gap** | as stage 0 | as stage 0 | founder |
| 5.3 Service health page (optional) | gap | `/health` only | optional | — |
| 2.6 BCDR (optional at Preview) | plan written, untested | `docs/BCDR.md` (WL-C2, 4 Dec 2026): what runs where, the state and where it lives, what a container-app or region failure loses, the redeploy commands, backups and their gaps, recovery targets not yet rehearsed | the founder confirms the targets; one rehearsal (`--doctor`, `--backup`, a restore) | founder |

## Stage 4. Marketplace offer in Partner Center (needed at Preview for 1.3.1) [P1]–[P4]

**9 December 2026 (TR1):** the production offer `krusgraph` has been live since 8 December 2026. The rows that this
changes are updated; the other rows are the 15 November checklist and were not re-checked here.

| Microsoft requires | Status | Evidence | Smallest fix | Who |
| --- | --- | --- | --- | --- |
| Partner Center account enrolled in the commercial marketplace, verification complete | met (founder's report) | `docs/WORKLOAD-PUBLISH.md:39` | none | — |
| Separate DEV and production offers; offer id ≤ 50 characters, lowercase, cannot change after Create | production met: `krusgraph`, live since 8 Dec 2026 | `docs/MARKETPLACE-SETUP.md:237` (`krusgraph-dev`, never Go live) | create the production offer with a final offer id | founder |
| Listing option: Contact me / Free trial / Get it now / Sell through Microsoft; transactable cannot become listing-only later | decided: transactable from the start (decision PUB-2) | the live offer | none; no listing-only exception for 1.3.1 needed | — |
| Transactable: landing page, connection webhook, Entra tenant id and app id, MSA + Entra sign-in | met in code, off by default | `fabric_backend/marketplace.py`; `docs/MARKETPLACE-SETUP.md` sections 2–4; `tests/test_marketplace.py`, `tests/test_n204_marketplace_personal_accounts.py` | switch on after the DEV offer test | founder |
| At least one plan; pricing model cannot change after publishing | met | two plans, Team and Business, each with a one-month free trial and auto activation; prices are in Microsoft Marketplace and the private repository | none | — |
| Listing text: name ≤ 200, summary ≤ 100, description ≤ 5,000, getting started ≤ 3,000, privacy URL | gap (not drafted for Partner Center) | the Hub texts in `translations.json` are a start | draft the listing texts in the private repository | round (Opus/Fable) then founder |
| Support and engineering contacts, public support URL | partly | https://krusgraph.com/support | founder names the contacts | founder |
| Logo PNG 216×216 to 350×350, square | **gap** | `fabric_backend/static/icon-512.png` is 512×512 | export a 300×300 PNG of the mark | round |
| 1–5 screenshots PNG 1280×720 with captions | **gap** (guide written) | `docs/screenshots/` has site captures, none of the editor in Fabric at 1280×720; `docs/WORKLOAD-SCREENSHOTS.md` (WL-D, 4 Dec 2026) gives the five shots on the synthetic shop sample, what must not show, the captions and how to get exactly 1280×720 | capture them as the guide says | founder (needs Fabric sign-in) |
| 1–3 PDF documents | gap | none | a one-page PDF of /docs or /it | round |
| Certification policies (general and 1000 SaaS) | unknown | `docs/MARKETPLACE-CERTIFICATION-NOTES.md` | Microsoft's offer certification decides | Microsoft |
| Trial / entitlement in the product | met in code, off by default | `fabric_backend/entitlements.py:50` (`KRUSGRAPH_ENTITLEMENTS`), `:69` (upgrade link from `KRUSGRAPH_MARKETPLACE_OFFER_URL`); `docs/BILLING-MODEL.md` | set the offer URL in the server settings when the offer is live | founder |

## What W11 changed

- `workload/scripts/build_package.py`: `--offer-url`. With the production offer's page it fills
  `productDetail.supportLink.license.url` (1.3.1, 1.3.2) and the build's "not ready" line disappears; it refuses the DEV
  offer `krusgraph-dev`, a preview-audience link (`flightCodes`), the storefront's front page, http and any host but
  the three Microsoft names. Without it the package is byte-for-byte as before. Tests: `tests/test_w11_offer_url.py`.
- This page. No price, no offer, no upload, no submission.

## The switch to Krusgraph.Modeler (decided 15 November 2026)

Every place the name lives, and what it needs. Written 15 November 2026; since 3 December 2026 the name is registered
(1.0.1987 uploaded, Active in tenant), so N3 is done.

| Place | Today | Change | When | Who |
| --- | --- | --- | --- | --- |
| Package build `workload/scripts/build_package.py` | W12: `Krusgraph.Modeler` is the default, from the one constant `WORKLOAD_NAME`; `Org.Krusgraph` only with `--name Org.Krusgraph`; every other `Krusgraph.*` name is refused. Flipped before N3 at the founder's request, so the upload day is one step (`docs/MODELER-GO-LIVE.md`); an upload before Microsoft registers the name still fails with the same error and reserves nothing, and the name dialog still asks before anything is reserved | done | W12 | round (Workload) |
| Manifest templates `workload/Workload/Manifest/` | the name only through `{{WORKLOAD_NAME}}`; item type `<name>.Model` | none | — | — |
| Product.json publisher, links | Kruse Consulting AB; attestation link for both names | none; license link via `--offer-url` (1.3.1) | after the offer | founder, one build |
| CI `.github/workflows/ci.yml` | builds and checks both packages; W12: builds the upload-ready `Krusgraph.Modeler.1.0.<N>` package, validates it offline (`workload/scripts/validate_package.py`, the kit's XSDs included) and keeps it as an artifact with `VALIDATION.md` and `SHA256SUMS.txt` | done | W12 | round (Deployment) |
| Frontend `workload/Workload/app/` | one editor for both names: the workload is read from the item type (`index.worker.ts:45`, `ModelItemEditor.tsx:295`, `engineClient.ts:587`) | none | — | — |
| Editor fallback name `Dockerfile:19` (`WORKLOAD_NAME=Org.Krusgraph`) | used only before an item is open | set to `Krusgraph.Modeler` when `Org.Krusgraph` is retired | after N7 | round (Deployment) |
| Server `KRUSGRAPH_WORKLOAD_APP_ID_URI` (`fabric_backend/entra.py:224`) | a comma list; accepts tokens for either URI | add `https://krusgraph.com/workload/workload/Krusgraph.Modeler` (runbook A2); drop the `Org.Krusgraph` URI at N7 | N2, N7 | founder (`deploy/krusgraph.json`) |
| Entra app `853a0cf0-…` | `Org.Krusgraph` redirect and Application ID URIs | add the four `workloadSignIn/…/Krusgraph.Modeler` redirects and the `Krusgraph.Modeler` URI (runbook A1); rename the app "Krusgraph"; publisher verification | N1, N2 | founder |
| Hosted attestation `fabric_backend/page_templates/WORKLOAD-ATTESTATION.md` | already names `Krusgraph.Modeler`; the Section III contact row and the security contact say `hello@krusgraph.com` (G1, 15 November 2026) | done | G1 | round (Website) |
| Pilot page `page_templates/pilot_fabric.html` | said the item runs as `Org.Krusgraph` until Microsoft registers the name | reworded in PV2 (3 December 2026): the name is registered, the administrator's four steps | done | round (Website) |
| Docs `docs/WORKLOAD-DEV.md`, `docs/WORKLOAD-PUBLISH.md`, this page | `Krusgraph.Modeler` is the listed name throughout | `docs/WORKLOAD-DEV.md` keeps `Org.Krusgraph` as the development path until N7 | after N7 | round (Docs) |
| Tests | pin both names and the refusal of other `Krusgraph.*` names (`tests/test_workload_publish.py`, `tests/test_deploy_workload.py`); W12: the default and the validator (`tests/test_w12_modeler.py`) | done | W12 | round (Tests) |

**Registering `Krusgraph.Modeler`, the founder's steps** (the short version for the day, with what success looks like and a rollback: `docs/MODELER-GO-LIVE.md`):

- N1. Entra: add the `Krusgraph.Modeler` redirect URIs and Application ID URI to the app (runbook A1); rename it "Krusgraph".
- N2. Server: add the `Krusgraph.Modeler` URI to `workload_app_id_uri`, `bash deploy/krusgraph.sh --update` (runbook A2).
- N3. Get the "not registered with Microsoft" upload error resolved (runbook step 1); then build
  `workload/scripts/build-package --name Krusgraph.Modeler --frontend-app-id 853a0cf0-7d35-42b7-b384-26178755a72a`,
  upload it under Govern → Workloads, read the name in **Confirm workload Name** letter by letter (`Krusgraph.Modeler`,
  17 characters), Confirm. From here the name is reserved in the tenant for good.
- N4. Activate the version; in the company tenant create a Krusgraph item under **+ New item** and run Review on the
  synthetic shop schema.
- N5. Publish to selected tenants (stage 1).

**What happens to `Org.Krusgraph`** (Learn [R2][R7]; the rest **Unverified**, check on first run):

- N6. Keep it active until `Krusgraph.Modeler` works end to end; both can be listed side by side, told apart under Govern
  → Workloads.
- Its items (type `Org.Krusgraph.Model`, e.g. in the demo workspace) do not become `Krusgraph.Modeler.Model` items:
  an item type follows its workload name, so a Model is created again under `Krusgraph.Modeler`. Its outputs (notebooks,
  views, models, the API) are ordinary Fabric items and stay.
- N7. Then deactivate `Org.Krusgraph` (the active version cannot be deleted until the workload is deactivated [R7]) and
  remove it; drop its URI from the server and its redirect and Application ID URIs from the Entra app. Whether Fabric
  removes or only hides its existing items on deactivation is **Unverified**: delete the test items by hand first.
- `Org.*` names are internal only, so nothing about `Org.Krusgraph` blocks or competes with the listed name. A new
  `Org.*` workload is the way to test locally later, never a second `Krusgraph.*` name.

## Company details for listing and support fields

Kruse Consulting AB, org. no. 559174-8719, Svartmangatan 4 D, 753 12 Uppsala, Sweden; support and contact
hello@krusgraph.com (the company's public registry details, given by the founder on 15 November 2026). Filled in by W11
in the attestation's Section I (`docs/HUB-ATTESTATION.md`, `docs/WORKLOAD-PUBLISH.md` step 6). The Marketplace listing's
support contact, the attestation's Section III contact and Partner Center's company profile use the same.

## The founder's steps, in order

Decide first (none of these can be taken back once done):

- **D1. The permanent workload name: decided, `Krusgraph.Modeler`** (the founder, 9 November, confirmed 15 November
  2026). `Org.Krusgraph` cannot be listed: `Org.*` is for internal publishing only [R2]. The name is reserved for good at
  the first confirmed upload; the switch is below.
- **D2. The production offer is separate from `krusgraph-dev`.** Its offer id and alias cannot change after Create;
  never press Go live on the DEV offer.
- **D3. The listing option and pricing model** (Contact me, Free trial, Get it now, or transactable; flat rate or per
  user). **Decided** (PUB-2): transactable from the start, Team and Business plans, each with a one-month free trial;
  live since 8 December 2026. Prices stay in the private repository.
- **D4. What to state on SLA and support** (5.2, and the 99.9% general requirement).

Then:

1. ~~Get the name-registration error resolved by Microsoft~~ Done 3 December 2026; the founder reported on 7 December 2026 that tenants can be added by hand. Close the ticket (`docs/WORKLOAD-PUBLISH.md` step 1).
2. Entra: rename the workload app to "Krusgraph", set publisher domain krusgraph.com, verify with the PGA Partner One ID. (Publisher verification done by 9 December 2026; the name still to confirm.)
3. N1 and N2 above: the `Krusgraph.Modeler` addresses on the Entra app and the server; redeploy.
4. N3 and N4 above: build, upload, confirm `Krusgraph.Modeler` letter by letter, activate. Keep `Org.Krusgraph` (N6).
5. Publish to selected tenants: a second test tenant and Microsoft's test tenant; allow them on the server.
6. In the test tenant: turn on the "not validated" setting, admin consent, create a Krusgraph item; check multitasking,
   powerbi.com, rename/delete/share, Conditional Access.
7. Run Microsoft's validator from the test tenant (`--workload-stage Preview`); keep the report.
8. Partner Center: create the production SaaS offer (D2, D3), listing texts, 300×300 logo, 1–5 screenshots at 1280×720,
   contacts, technical configuration (`docs/MARKETPLACE-SETUP.md` section 3).
9. Test the transactable flow with `krusgraph-dev` in preview only; cancel test purchases within 72 hours.
10. Publish the production offer and Go live; wait for Marketplace certification. (Done: live since 8 December 2026.)
11. Build again with `--offer-url <the live offer page>`, upload the new version, publish it to the selected tenants.
12. Answer the attestation's open points, remove the Draft paragraph, redeploy; fill Sections I and II and sign. (The Draft paragraph was removed on 9 December 2026; the open points and the signature remain.)
13. Submit the Publishing Request Form for Preview; answer Microsoft's feedback. (The founder reported on 7 December 2026 that the form was submitted already; see **Next steps to Preview**, steps 2 and 13.)
14. After Preview: SLA and support terms, then the same form again for GA.
15. Once `Krusgraph.Modeler` runs for the test tenants: retire `Org.Krusgraph` (N7).

## What to ask Microsoft's helpers

1. ~~What does our tenant need for `Krusgraph.Modeler` to register at upload?~~ Resolved (3 December 2026). Instead: is anything still open on the support ticket, and what did the submitted request form contain on Microsoft's side?
2. ~~Does a listing-only (Contact me or Free) production offer meet 1.3.1/1.3.2 at Preview, or must it be transactable?~~ Not needed: the offer is transactable from the start (PUB-2) and live since 8 December 2026.
3. Product icon: 240×240 (3.1.2.1 text) or 16–64 px (its check)? Our 64×64 passes the check.
4. SPA redirects on the Entra app: accepted for 2.1.3, or must the app be type Web?
5. Is a 99.9% SLA required at Preview, and how is it evidenced?
6. Must Microsoft's test tenant `afd60f91-…` be in our selected tenants before the Preview request? Any test accounts?
7. Which attestation answers block Preview: "Not supported" for lineage, Private Links, labels; no independent assessment yet?
8. The form's "Workload ID": the full `Krusgraph.Modeler` or `Modeler`? And the expected review time?
