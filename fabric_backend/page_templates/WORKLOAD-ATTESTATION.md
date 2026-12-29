# Vendor attestation: Krusgraph.Modeler

Last updated 29 December 2026. Every point that says **Not yet** or **To confirm** is open, and the page says so instead of claiming it. Not yet done: a run of Microsoft's validator with the Preview stage from a second tenant, Microsoft's Preview review of the workload, and a public listing in Workload Hub.

This page is Section III of Microsoft's "Fabric Extensibility toolkit vendor attestation template" for the Microsoft Fabric workload **Krusgraph.Modeler** (the item **Krusgraph**), filled in by its publisher, Kruse Consulting AB. Microsoft's template asks for Section III to be hosted on the publisher's website for customers; Sections I and II go to Microsoft with the publishing request. It describes what the workload does as of 3 December 2026 (what is kept outside Fabric: as of 29 December 2026), read from its public source code at https://github.com/Krusmaster/fabric-backend. Krusgraph holds no certification and no audit report, and this page claims none.

## Publish Workload Requirements Attestation Checklist

We, the vendor, Kruse Consulting AB, have reviewed the Publish Workload Requirements of the Microsoft Fabric Extensibility Toolkit. The sections below give the details, exceptions and variances for each requirement, including the ones not met yet.

### Workload Information

| Description | Value |
| --- | --- |
| Workload Version | 1.0.1987 (uploaded on 3 December 2026 and active in the publishing tenant; published to selected pilot tenants and to Microsoft's Fabric test tenant) |
| Workload Name | Krusgraph.Modeler (registered on 3 December 2026, with the upload of version 1.0.1987, and active in the publishing tenant; shown in Workload Hub as "Krusgraph (preview)") |
| Release Date | Not yet publicly released. Published to selected pilot tenants and Microsoft's Fabric test tenant; not yet reviewed by Microsoft for Preview, and not yet listed publicly in Workload Hub. |
| Publisher | Kruse Consulting AB, Sweden |
| Item | Krusgraph item (item type `Krusgraph.Modeler.Model`) |

## Business Requirements

### Value To Customers

The workload provides the following value to customers:

- It reads the table and column names of a lakehouse and proposes keys and relationships, each with the rule that found it.
- The person reviews them, accepts or rejects each one, and can check them against the rows: the check returns counts (orphans, duplicates, empty values), never a row value.
- From what was accepted it builds Fabric items in the same workspace, each shown as a dry run first: a silver notebook, gold views, a pipeline, a semantic model, a report, an API for GraphQL, an ontology, a data agent and a data product over them, with the data flow drawn.
- Nothing is created until the person chooses Create, and every call runs with that person's own Fabric permissions.

### Trial

- [x] Yes
- [ ] No

Krusgraph for Fabric is in Preview. Reading, checks, drafts and dry runs are free. Creating items needs a Team or Business plan; each plan starts with a one-month free trial. The trial is the free trial of the plan in the Microsoft Marketplace offer: an administrator or purchaser subscribes once for the organisation, and the first month is not charged. Without an active plan, Create answers with a link to the offer and nothing is created or changed in Fabric; reading, the check against the rows, the drafts and every dry run keep working.

### Monetization

- [x] Yes
- [ ] No

Krusgraph for Fabric is sold through a transactable Microsoft Marketplace SaaS offer, `krusgraph`, published by Kruse Consulting AB under Microsoft's Standard Contract, with two plans, Team and Business, each with a one-month free trial and two terms: one year, paid monthly (the usual choice, a 12-month commitment), and one month. The offer has been live since 8 December 2026, and a purchase is activated automatically. Marketplace listing: https://marketplace.microsoft.com/en-us/product/kruseconsultingab1793351674921.krusgraph.

## Technical Requirements

### Microsoft Entra Access

- [x] No other authentication and authorization mechanisms are used
- [ ] Different authentication and authorization mechanisms are used for stored data In Fabric

The editor gets every token from the Fabric host through the JavaScript APIs of the Fabric Workload Client SDK (`acquireFrontendAccessToken`); it has no other sign-in library and no password. The engine accepts only Microsoft Entra access tokens issued for the workload's own Entra app and exchanges them with the on-behalf-of flow, so every call to Fabric runs as the signed-in person.

- Entra app (multitenant): application (client) ID `853a0cf0-7d35-42b7-b384-26178755a72a`, registered in tenant `d2fcf72a-9b80-451d-868b-8d47af30d8ae`.
- Engine endpoint: `https://workload.krusgraph.com/workload/v1/`, scope `https://krusgraph.com/workload/workload/Krusgraph.Modeler/user_impersonation`.
- Delegated permissions only; the app has no application permissions. Power BI Service (Fabric): `Fabric.Extend`; `Workspace.Read.All` and `Lakehouse.Read.All` for reading; `Item.ReadWrite.All`, or the narrower `Notebook.ReadWrite.All`, `DataPipeline.ReadWrite.All`, `SemanticModel.ReadWrite.All`, `Report.ReadWrite.All`, `GraphQLApi.ReadWrite.All` and `DataAgent.ReadWrite.All`, for creating the items the person chooses; `Workspace.ReadWrite.All` (since 18 December 2026), only to create the workspace folder the Krusgraph item's outputs go in and, when Archive is switched on, to move Krusgraph's own items into the folder `_Archive` and back (nothing is deleted; Krusgraph never renames, changes settings of or deletes a workspace, though the permission allows changing workspaces). Optional, each only if the customer's administrator wants that choice: `Dataset.ReadWrite.All` (one refresh of the new semantic model), `DataPipeline.Execute.All` (Run once or Schedule for the new pipeline), `Tenant.Read.All` (a preflight read of tenant settings; see Admin REST API), `Capacity.Read.All` (a preflight read of the capacity's SKU before publishing a data agent). Azure SQL Database: `user_impersonation`, for reading column metadata and the counts of the check from the SQL analytics endpoint.
- The Entra app's publisher verification: done. To confirm: the app's name matching the workload.

### OneLake

- [ ] All data and metadata is stored in One Lake or Fabric Data Stores
- [x] Not all data and metadata is stored in One Lake or Fabric Data Stores

The item's state is its own Fabric item definition (`review.json`, `source.json`, `outputs.json`, `item.json`), and everything it builds is an ordinary Fabric item in the customer's workspace. The workload writes nothing to OneLake itself. Table and column names pass through the service's memory during a call; they are saved only in the answers of the editor's background operations (the last point below). The review and the check read counts, not rows, and no table rows are stored.

Outside Fabric, Krusgraph keeps the following in Azure, Sweden Central; https://krusgraph.com/privacy describes them and how long they are kept:

- Usage records and technical logs without content (no table contents, query text, tokens or headers), in Azure Log Analytics.
- Daily counts of use, in Azure Table Storage, with organisations and people counted by salted hashes.
- With Marketplace switched on, one row per subscribing organisation, in Azure Table Storage: its Microsoft Entra tenant id, the subscription (id, offer, plan, quantity, status, term) and the dates of its first steps. A trial, when switched on, has a row of the same kind, with people as salted hashes.
- When switched on, one row per organisation that signs in, in Azure Table Storage: its Microsoft Entra tenant id, days of use, the number of calls, the latest error kind, a name the publisher types, and people as salted hashes. A hash is deleted 30 days after that person's latest day and the row 180 days after the organisation's latest day.
- The state and answer of each background operation the editor starts, such as a review, a check or a Create, in Azure Table Storage: item, table and column names, counts, Fabric's messages and, where the answer shows them, the names and sign-in names of people, such as an item's owner; under a hash of the person and the organisation. No table rows, sample rows or tokens are in them. An answer can hold the first and last date of a semantic model's date columns, a value that Fabric quotes in an error message and, when the customer has loaded a public register to compare with, the key of a row it marks. They can be read for two days. After that they are deleted by a sweep that runs when a new operation or sign-in is written; until it has run, an expired record can remain in the table, no longer readable through the service.
- A file the person downloads from the editor, in the same table, until it is fetched and for at most ten minutes; one that is never fetched is deleted by the same sweep.

### Microsoft Entra Conditional Access

- [ ] The service works in its entirety even if customers enable this functionality
- [ ] The service works with limitations if customers enable this functionality
- [ ] The service doesn't work with Microsoft Entra Conditional Access

Not yet tested with a Conditional Access policy, in the publisher's tenant or any other, so no box above is ticked. What the code does: the editor obtains every token from the Fabric host, and the engine exchanges it with Microsoft Entra's on-behalf-of flow, so a Conditional Access policy is evaluated by Microsoft Entra at the sign-in to Fabric and at the exchange. When Microsoft Entra refuses the exchange because of a multifactor or Conditional Access policy, the engine does not go on with the step that needed the token; it does not retry and does not work around the policy. The editor then shows an error of the kind "mfa" that names the organisation's sign-in policy as the cause, asks the person to sign out of Fabric, sign in again and complete every step Microsoft asks for, and, if it repeats, to ask their Microsoft Entra administrator, with the Reference for support.

Limitation: the engine does not hand Microsoft Entra's claims challenge back to the editor, and the editor does not ask Fabric for a new token with it. A policy that asks for more than the person's sign-in to Fabric already gave cannot be met from inside the editor; signing in to Fabric again helps only when that sign-in meets the policy. This behaviour is covered by automated tests only. What a user sees in the editor under a real policy has not been tried. Planned test: in a second tenant with a Conditional Access policy; no date fixed yet. This point will be updated with the result.

### Admin REST API

- [x] Microsoft Fabric Admin APIs are being used (/admin/*)
- [ ] No Microsoft Fabric Admin APIs are being used

One read-only call, and only as a preflight: List Tenant Settings (`GET /v1/admin/tenantsettings`, delegated `Tenant.Read.All`) checks whether a tenant setting that an output needs is on (Fabric App items for the App output, the Copilot settings for publishing a data agent). Fabric answers it only for a Fabric administrator; for anyone else the editor says the setting could not be read and goes on. The workload changes no tenant setting and calls no other `/admin/*` endpoint.

### Customer Facing Monitoring & Diagnostic

- [ ] Minimum 30 days requirement is adhered to
- [ ] Vendor stores the data for __ days beyond the minimum requirement

Not yet: log retention in the running service is not yet confirmed at 30 days or more. Health and telemetry logs are kept for the deployment's `log_retention_days` (30 to 730 days); https://krusgraph.com/it shows the live value. The logs hold no table names, column names, rows, queries or results.

Activity ID: every request from the editor to the Krusgraph engine carries one correlation ID. The engine writes it on every log line of that request, also on the lines written while the request's work goes on in the background, and returns it in every error, including a refusal of the on-behalf-of exchange. The editor shows it as "Reference for support" in its error bar and on each card of a Create. With that reference, support finds the request's log lines within the retention period; the steps are written down in the public source (`docs/OPERATIONS.md`, section 4.1). Not yet confirmed: whether Microsoft accepts this correlation ID as the activity ID. In the Fabric Extensibility Toolkit the editor calls the engine directly, so those calls carry no Fabric activity ID; when Fabric itself calls the engine and sends its ActivityId and RequestId, they are logged beside the correlation ID. This is covered by automated tests and has not yet been observed in a published version of the workload, in the publisher's tenant or any other.

Diagnostic for the customer: each error in the editor names its kind (for example sign-in, consent, no access, already exists) and the step that fixes it.

### B2B

- [ ] Cross tenant B2B collaboration supported
- [ ] Workload Item Access only within the tenant

Not yet tested. The engine answers only the tenants on its allow-list; how a B2B guest's token is handled has not been tried.

### Business Continuity and disaster recovery

A written business continuity and disaster recovery plan exists in the public source (`docs/BCDR.md`, 4 December 2026): what runs where, what state exists, the redeploy steps, and recovery time and recovery point objectives stated as targets. Not yet: no step of the plan has been rehearsed as a recovery, and the targets are not measurements. The service is one Azure Container App in Sweden Central, rebuilt from the public repository with one script. The workload keeps no customer state of its own (the item's state is in the customer's Fabric workspace), so a rebuild restores the service. Terms: https://krusgraph.com/terms.

### Performance

- [ ] Performance Metrics on workload performance are available via the monitoring hub
- [ ] Workload includes a separate monitoring UI to test and track performance
- [x] Performance tracking isn't currently available to the end user however vendor support personnel can monitor, test, track performance via their internal instrumentation and monitoring systems

Usage records and the container's metrics in Azure. Not yet measured: the editor's load time inside Fabric.

### Presence

- [x] Service availability and colocation/alignment in the following fabric regions

Microsoft Azure, region Sweden Central (EU), only; Fabric public cloud only. Customers in every Fabric region reach the same service in Sweden Central.

- [ ] All or part of the service doesn't reside in Azure

Everything runs in Microsoft Azure: Azure Container Apps for the editor and the engine, Azure Log Analytics for logs.

### Public APIs

- [x] The workload uses Fabric Public APIs

Fabric REST (`https://api.fabric.microsoft.com/v1`) for workspaces, items, definitions and, when the person asks for it, a pipeline run or schedule; the lakehouse's SQL analytics endpoint for column metadata and counts. Always on the signed-in person's behalf.

## Design / UX Requirements

### Common UX

- [ ] The following variance and/or exceptions have been granted by Microsoft

None requested or granted. The editor is built on Microsoft's Fabric Extensibility Toolkit starter kit with Fluent UI: one sticky ribbon with Home as its first tab. The three mascots and the map are our own drawings inside the canvas.

### Item Creation Experience

- [x] Yes
- [ ] No

Fabric's own create dialog (`createItemDialogConfig`), offered on Home, in the Creation Hub and in the workspace's + New menu. Not yet tested under `*.powerbi.com`.

### Monitoring Hub

- [ ] Yes
- [x] No

The Krusgraph item does not report to the Monitoring hub (`supportedInMonitoringHub: false`). Builds run during the call. A pipeline the person chooses to run once or schedule is a Fabric pipeline, and its runs show in the Monitoring hub as that pipeline's runs.

### Trial Experience

- [x] Trial Supported
- [ ] Trial Not Supported

Krusgraph for Fabric is in Preview. Reading, checks, drafts and dry runs are free. Creating items needs a Team or Business plan; each plan starts with a one-month free trial. See Trial.

### Monetization Experience

- [x] The monetization experience is integrated with the market place
- [ ] Bring Your Own License (BYOL)
- [ ] Free / Freemium
- [ ] Other

Marketplace: Krusgraph for Fabric is in Preview. Reading, checks, drafts and dry runs are free. Creating items needs a Team or Business plan; each plan starts with a one-month free trial. Microsoft handles the purchase and the billing; the offer has been live in Microsoft Marketplace since 8 December 2026: https://marketplace.microsoft.com/en-us/product/kruseconsultingab1793351674921.krusgraph. Terms: https://krusgraph.com/terms (preview terms). Pricing: https://krusgraph.com/pricing.

### Accessibility

- [ ] The user experience follows the guidelines
- [x] The following limitations exist

No accessibility audit has been done. What exists: Fluent UI components; the map has a List view with the same keys and relationships as rows for the keyboard and screen readers; each box of the data flow opens with a click, Enter or Space; the mascots can be switched off. Not yet checked: contrast in Fabric's themes, screen-reader names on the map and the flow, focus order.

### World Readiness / Internationalization

- [x] English is the only supported language
- [ ] The following languages are supported

### Item Settings

- [ ] Yes
- [x] No

### Samples

- [x] Samples not provided
- [ ] Samples for preconfiguration of items provided

A synthetic sample dataset can be loaded with a notebook described in the documentation; it is not offered inside the workload.

### Custom Actions

- [x] Custom Actions aren't implemented
- [ ] Custom Actions implemented as part of Workload

### Workspace settings

- [ ] Supported
- [x] Not Supported

### Global Search

- [ ] Supported
- [x] Not supported

## Security / Compliance Requirements

### Security general

Variance: the security review completed so far is the publisher's own, not an independent one. No external security assessment and no penetration test has been done.

What has been done: a review by the publisher of the sign-in and token handling, with each case tied to an automated test (`docs/SECURITY.md`); a code review by the publisher dated 8 November 2026, whose stated gaps are listed in the public repository; a weekly dependency audit, and a software bill of materials on every change to the main branch; the editor's host sends a Content-Security-Policy whose `frame-ancestors` allows only `*.fabric.microsoft.com` and `*.powerbi.com`, CORS only for those origins, HSTS, and sets no cookie; the engine accepts only Microsoft Entra version 2 access tokens for its own audience and calls Fabric with the signed-in user's own permissions. A self-assessment against ISO 27001 controls exists; it is not a certification and claims none. The source is public at https://github.com/Krusmaster/fabric-backend. Krusgraph holds no certification and no audit report.

What is planned: an external penetration test of the engine, the sign-in layer and the MCP endpoint; planned, no date fixed yet. The publisher's own review is repeated before each release that changes sign-in, token handling or what is stored. Vulnerabilities can be reported as described at https://krusgraph.com/security; customers affected by a security issue are told without a fixed time limit.

Security contact: hello@krusgraph.com (also in https://krusgraph.com/.well-known/security.txt).

### Privacy

- [x] Publisher attests that only essential HTTP-only cookies are used by the Workload and only after positively authenticating the user. The workload's host sets no cookie at all.
- [x] Publisher attests that it's not using or relying on third-party cookies as part of their solution.
- [x] Publisher attests that it's obtaining any Microsoft Entra token using the JavaScript APIs provided by the Fabric Workload Client SDK.

Variance: the privacy assessment completed so far is the publisher's own. No review by a person independent of the author, and no review by a lawyer or a data protection specialist, has been done.

What has been done: the publisher has written down what the workload receives, what passes through memory and what is stored, and checked it against the code (https://krusgraph.com/privacy and https://krusgraph.com/it). Table rows and query results are not stored by the workload; table and column names are kept outside Fabric only in the answers of background operations, which can be read for two days (see OneLake); the item's state stays in the customer's own Fabric workspace. The workload's route logs and the usage records hold no user ID, IP address, table, column or item names, queries or results. A draft data processing agreement exists and is not yet legal text.

What is planned: a review of the privacy page, the record of processing and the data processing agreement by a lawyer; planned, no date fixed yet. The publisher's own assessment is repeated before each release that changes what is received or stored.

Privacy policy: https://krusgraph.com/privacy.

### Data Residency

- The service runs in Microsoft Azure, Sweden Central (EU), only.
- What reaches it from the customer's tenant: lakehouse table and column names, data types, constraint metadata and counts; the person's token for the on-behalf-of exchange. Rows reach it only when the person chooses Run now: the first 10 rows of the table the run wrote, shown in the editor and not stored.
- What it stores: no token; names and counts only in the answers of background operations, which can be read for two days (see OneLake). The item's state and everything it builds stay in the customer's own workspace, in the customer's region. The records kept outside Fabric (see OneLake) stay in Sweden Central.
- For a tenant outside the EU, its metadata (names and counts) is processed in Sweden in transit. There is no other region today.
- Details: https://krusgraph.com/it and https://krusgraph.com/privacy.

### Compliance

None. Krusgraph holds no certification or audit report (no ISO 27001, SOC 2, HIPAA or other). It is operated by Kruse Consulting AB in Sweden under the EU General Data Protection Regulation. Security and data handling: https://krusgraph.com/it.

## Support

### Live site

Microsoft direct vendor outreach:

| Contact | Value |
| --- | --- |
| Contact Name/Team | Kruse Consulting AB, Krusgraph support |
| Number | Not provided |
| Email alias | hello@krusgraph.com (contact, privacy requests and support) |
| Self Service portal | https://krusgraph.com/support |

### Supportability

- [ ] Vendor attests that support information is published to the marketplace offering and available to user/customers directly via the workload

Not yet: there is no service level agreement during Preview. The workload page links help (https://krusgraph.com/support) and documentation (https://krusgraph.com/docs). Support is by email, best effort, from one person; no fixed response time.

### Service Health and Availability

Not yet: there is no service health dashboard. The service answers `GET https://krusgraph.com/health`.

## Fabric Features

### Application Life Cycle Management (ALM)

- [ ] Supported
- [x] Not Supported

Not yet tested. The item definition is small JSON parts with a version field and no token or row value, designed for Git, but Fabric Git integration and deployment pipelines have not been tried with it.

### CI/CD (Continuous Integration / Continuous Deployment)

- [ ] CI/CD is supported via the Fabric CICD manifest section
- [x] CI/CD is not supported

### Item Definition Portability

- [ ] Items can be restored with their definition in other workspaces
- [ ] Items cannot be restored in other workspaces

Not yet tested. By design, `source.json` names the source lakehouse and `outputs.json` the items built, so a copy in another workspace points at the original lakehouse until the person chooses another.

### Private Links

- [ ] Supported
- [x] Not Supported

The editor and the engine are on the public internet at workload.krusgraph.com.

### Data Hub

- [ ] Supported
- [x] Not Supported

The Krusgraph item is not a data item. The items it builds are Fabric's own and appear in the OneLake catalog as usual.

### Data Lineage

- [ ] Supported
- [x] Not Supported

Not in Fabric's lineage view. The item draws its own data flow from bronze to gold and what is built on it.

### Sensitivity Labels

- [ ] Supported
- [x] Not Supported

The item exports no data; its Copy button copies generated code, never row values. Not yet tested: Sensitivity Labels on the Krusgraph item.

## Extra Notes

The workload's code is public and source-available under the Business Source License 1.1: https://github.com/Krusmaster/fabric-backend (versions published up to and including 24 December 2026 stay under the MIT licence; see docs/LICENSING.md). Every creating action is a dry run first and runs only when the person chooses Create. A pipeline is run or scheduled only when the person ticks Run once or Schedule.

## References

- Website: https://krusgraph.com
- For IT departments (permissions, data, retention): https://krusgraph.com/it
- Documentation: https://krusgraph.com/docs
- Support: https://krusgraph.com/support
- Privacy policy: https://krusgraph.com/privacy
- Terms: https://krusgraph.com/terms
- Source code: https://github.com/Krusmaster/fabric-backend
- Marketplace offer: https://marketplace.microsoft.com/en-us/product/kruseconsultingab1793351674921.krusgraph
- Service health dashboard: not yet
