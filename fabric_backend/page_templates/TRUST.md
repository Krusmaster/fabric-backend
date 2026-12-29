# Security and data

For a buyer's security, privacy and procurement team: what passes through {{PRODUCT}}, what is stored, where it runs,
the permissions it asks for, how to take them back, and what is and is not in place today. Written from the
[trust pack]({{GITHUB}}/blob/main/docs/TRUST-PACK.md) in the repository, where every statement names the file that
shows it.

**{{PRODUCT}} holds no certification.** There is no ISO 27001 certificate, no SOC 2 report and no penetration test yet.
Nothing on this page claims a certification, an audit or a partnership with Microsoft or anyone else. {{PRODUCT}} is
published by Kruse Consulting AB, Sweden, run by one person, and its code is public, source-available under the Business Source License 1.1
(versions up to and including 24 December 2026 stay MIT; [in plain words]({{GITHUB}}/blob/main/docs/LICENSING.md)):
everything below can be checked in the code.

## In short

- No table contents are stored. The sample rows or query results you ask for pass through the service's memory to your
  own tool and are not kept. Names and counts are kept for up to two days by the item in Fabric and the guided
  path: [what, and when it is deleted](/privacy#background-operations-and-the-guided-path).
- Every call runs as the signed-in person, with that person's own Fabric rights (delegated permissions only).
- The hosted service runs in Microsoft Azure, Sweden Central (EU).
- Nothing is created in Fabric without a dry run first and your explicit go-ahead. The MCP tools never delete. In
  Fabric, only the data product page's Delete from Fabric removes items, and only items that Krusgraph item built,
  after a dry run that lists them and the data product's name typed by you.
- An administrator can revoke access in Microsoft Entra at any time.

## What passes through, and what is stored

{{PRODUCT}} reads workspace, lakehouse, schema, table and column names and data types, and the counts from the check
against your rows: rows, empty values, duplicates, references with no matching row. The check returns counts, never a
value. In {{PRODUCT}} for Claude (the MCP connector), when you ask, it also reads up to 20 sample rows of one table and
the results of read-only GraphQL queries; columns that look like personal data by name are masked unless you ask for
them.

| What | Where | What it holds | How long |
| --- | --- | --- | --- |
| Table contents | Nowhere | Nothing: rows and results pass through memory during the call | Not kept |
| The reviewed plan (Krusgraph for Fabric) | The Krusgraph item, in your own Fabric workspace | Accepted keys and relationships, the chosen source, the ids of items built. No token, no row value | Until you delete the item |
| Items {{PRODUCT}} builds | Your own Fabric workspace | Ordinary Fabric items (notebooks, views, pipeline, semantic model, report, API, ontology, data agent) | Until you delete them, yourself or with Delete from Fabric on the data product page (a dry run, then the data product's name typed); never a lakehouse, a warehouse or a table |
| Background operations of the Krusgraph item in Fabric and of the guided chat on {{DOMAIN}}, such as a check or a Create | Azure Table Storage, Sweden Central | The step, its state and its answer: item, table and column names, counts, Fabric's messages, and names of people where the answer shows them; you as a hash. No table rows, no token | Readable for two days, then deleted by a sweep that runs when a new operation or sign-in is written |
| The guided path's decisions | Azure Table Storage, Sweden Central | The step, and the keys and links accepted or rejected, with table and column names; you as a hash | Four hours after the latest change, then deleted by the same sweep |
| A file downloaded from the Krusgraph item | Azure Table Storage, Sweden Central | The file | Until it is fetched, at most ten minutes; then deleted by the same sweep |
| Access tokens | Server memory only | The access token your client sends, and the on-behalf-of tokens for Fabric and SQL | Until shortly before they expire; never written to disk or logs |
| Usage and route logs | Azure Log Analytics, Sweden Central, when switched on | Tool or route, outcome, duration. No user id, no IP address, no table contents, no item names | The configured retention (shown on [For your IT department](/it#stored)) |
{{#IF ORG_LOG}}| A row per organisation that signs in | Azure Table Storage, Sweden Central | The Microsoft Entra tenant id, days of first and latest use, the number of tool calls, the latest error kind, and people as salted hashes, read only as a number. No user id, no name of a person, no item names | 180 days after the organisation's latest day; the hashes 30 days |
{{/IF}}| Sign-in records for clients that sign in at `/mcp/connect` (Claude's connector dialog and other MCP clients) | Azure Table Storage, Sweden Central, encrypted (AES-256-GCM) with {{PRODUCT}}'s own key | The sign-in in progress, Microsoft's tokens until the client collects them, and Microsoft's refresh token, never given to the client | 10 minutes for a sign-in; 60 seconds for the collected tokens; the refresh token is used for as long as the client keeps renewing, at most 90 days from the first sign-in, and deleted by a sweep after that, {{SWEEP_WHEN}}. A Claude connector added earlier at `/mcp` leaves no refresh token |

[Check my tables](/check) runs entirely in your browser: the files you drop are not uploaded.

## Where it runs

- Microsoft Azure, region Sweden Central (EU), one Azure Container App.
- Fabric public cloud. Customers in every Fabric region reach the same service in Sweden Central; names and counts are
  processed there.
- What {{PRODUCT}} builds stays in your workspace, in your region.
- You can run the same open-source code in your own Azure subscription and region, so that nothing passes
  through Kruse Consulting. [The steps]({{GITHUB}}/blob/main/docs/SELF-HOSTING.md) are written, and have not been run
  outside our own tenant yet.

## Sub-processors

| Sub-processor | What | Where |
| --- | --- | --- |
| Microsoft (Azure) | Container Apps (the service), Log Analytics (logs, when switched on), Table Storage (MCP sign-in records), Key Vault, Container Registry | Sweden Central |

Microsoft Fabric is your own Microsoft service, not a sub-processor of {{PRODUCT}}. When you use {{PRODUCT}} from an
AI client such as Claude, the tools' answers go to that client and its AI provider (Anthropic for Claude) under your
own agreement with them: {{PRODUCT}} sends no data to an AI provider itself. Krusgraph for Fabric uses no AI model.

## Sign-in and delegated permissions

- Microsoft Entra ID only, with the person's own work account. No local accounts, no passwords.
- Delegated permissions only: {{PRODUCT}} exchanges the person's token on their behalf for a Fabric or SQL token, so it
  can reach nothing that person cannot reach. Neither Entra app has application permissions.
- Tokens are checked before anything runs: signature against Microsoft's keys, expiry, audience, issuer, the delegated
  scope and the tenant allow-list.
- No long-lived tokens for Krusgraph for Fabric. The one exception is on the MCP path: for a client that signs in at
  `/mcp/connect`, the address given for Claude's connector dialog and for other MCP clients, Microsoft's refresh token is
  kept encrypted, is used for at most 90 days from the first sign-in and is deleted by a sweep after that. A Claude connector added earlier at `/mcp` leaves none:
  Claude renews that sign-in with Microsoft itself.

The permissions the Krusgraph app asks for, and why each one, are listed on
[For your IT department](/it#permissions); per tool, with the Fabric REST operation behind each, in
[the permission list in the repository]({{GITHUB}}/blob/main/docs/SCOPES.md). The Fabric workload's permissions are in the
[trust pack]({{GITHUB}}/blob/main/docs/TRUST-PACK.md) (section 5).

## How to revoke access

| Step | Who | Effect |
| --- | --- | --- |
| Remove admin consent, or delete the app (Entra admin centre → Enterprise applications → the Krusgraph app) | Your Entra admin | No new tokens; a token already issued expires within 60 to 90 minutes. A refresh token kept for a sign-in at `/mcp/connect` is refused at its next renewal, and its record is deleted then |
| Revoke the person's sessions (Entra admin centre → Users → the person → Revoke sessions) | Your Entra admin | Microsoft refuses the next renewal of a refresh token kept for that person's sign-in at `/mcp/connect`, and the record is deleted then |
| Disconnect the connector | The person | Their AI client stops calling {{PRODUCT}}. A refresh token kept for a sign-in at `/mcp/connect` stays encrypted and unused until it expires, at most 90 days after the first sign-in, and is deleted by a sweep after that |
| Delete the Krusgraph items and anything {{PRODUCT}} built | A user or workspace admin | Removes the stored plan and the items; {{PRODUCT}} deletes nothing on its own |
| Turn off the tenant setting for additional workloads | Your Fabric admin | The workload is hidden |
| Ask us to remove your tenant from the allow-list | Kruse Consulting AB | The engine stops answering your tenant at once |

## What is and is not in place

| Item | Status today |
| --- | --- |
| ISO/IEC 27001 | Not held. A self-assessment against the Annex A controls exists; it is not a certification |
| SOC 2 | Not held |
| Penetration test or independent security assessment | Not done |
| Fabric workload vendor attestation (Krusgraph.Modeler) | Published at [/workload/attestation](/workload/attestation), following Microsoft's template, last updated 9 December 2026; each open point is marked Not yet or To confirm. Not signed; Microsoft's Preview review not done yet |
| Fabric workload name Krusgraph.Modeler | Registered and active in the publishing tenant (version 1.0.1987); published to selected pilot tenants and to Microsoft's Fabric test tenant, where Workload Hub shows it as "Krusgraph (preview)". Not listed publicly in Workload Hub yet |
| Entra publisher verification, Krusgraph app (MCP) | Verified publisher Kruse Consulting AB, as shown on [For your IT department](/it#verified-publisher); it confirms who publishes the app, not its security |
| Entra publisher verification, workload app | Done. Whether the app's name matches the workload is still to be confirmed |
| Microsoft Marketplace offer | The SaaS offer `krusgraph` has been live since 8 December 2026, with a Team and a Business plan, each with a one-month free trial: [{{PRODUCT}} in Microsoft Marketplace]({{MARKETPLACE_OFFER_URL}}) |
| Privacy review | Not done |
| Conditional Access | Not tested |
| Data processing agreement | A project draft exists; the legal text is to be written with a lawyer |
| Business continuity and disaster recovery plan | Written ([docs/BCDR.md]({{GITHUB}}/blob/main/docs/BCDR.md)); not rehearsed. Its recovery time and recovery point objectives are targets, not measurements. A rehearsal is described in [BCDR-REHEARSAL.md]({{GITHUB}}/blob/main/docs/BCDR-REHEARSAL.md), not yet run |
| Service level agreement | None during Preview. Support by email, best effort, one person |

## Standards

Buyers ask first about certifications and standards. The short answer: {{PRODUCT}} holds no certification and has had
no external audit and no penetration test. What it has is written down in the open, so you can read it before you
ask. A self-assessment below is the maintainer's own reading of the repository, not an auditor's.

| Standard or requirement | What {{PRODUCT}} has | What it does not have | What would come next |
| --- | --- | --- | --- |
| ISO/IEC 27001:2022 | A [self-assessment against the 93 Annex A controls]({{GITHUB}}/blob/main/docs/ISO27001-SELF-ASSESSMENT.md), each marked in place, partly, missing or not applicable, with the file that shows it | No certification, no certification body, no external audit; several controls are marked missing (for example access review and the maintainer's own devices) | Close the missing rows, then an independent review (control 5.35) before any certification is considered |
| NIS2 and the Swedish cybersecurity act (SFS 2025:1506) | A [supplier security pack]({{GITHUB}}/blob/main/docs/SECURITY-SUPPLIER.md) with roles, subcontractors and the Article 21 measures against what is in place, and a written [incident process]({{GITHUB}}/blob/main/docs/INCIDENT-RESPONSE.md) | No assessment by an authority or a lawyer; the time to notify customers is a proposal; no penetration test; no service level agreement | Re-read the legal sources against the primary texts, confirm the notification time, then an external penetration test |
| GDPR | The [privacy policy](/privacy), no table contents stored, a list of sub-processors, data in Azure Sweden Central (EU), and a [data processing agreement draft]({{GITHUB}}/blob/main/docs/DPA-DRAFT.md) | The data processing agreement is a draft, not legal text and not signed; no privacy review by a lawyer | The agreement written with a lawyer and offered for signature |
| Microsoft's publisher requirements for Fabric workloads and Marketplace | Entra publisher verification for the Krusgraph app (MCP), shown on [For your IT department](/it#verified-publisher), and for the workload app; the workload name Krusgraph.Modeler registered; the [vendor attestation of the Fabric workload](/workload/attestation), following Microsoft's template; the [Microsoft Marketplace offer]({{MARKETPLACE_OFFER_URL}}), live since 8 December 2026 | The attestation is not signed and not reviewed by Microsoft; Microsoft's Preview review of the workload is not done; no public listing in Workload Hub; whether the workload app's name matches the workload is still to be confirmed | A run of Microsoft's validator with the Preview stage from a second tenant, then Microsoft's Preview review |
| Accessibility (WCAG 2.1, levels A and AA) | An automated check with every change to the code: axe-core 4.14.0, an open-source checker, runs its rules for WCAG 2.0 and 2.1 levels A and AA on every page of this site and on the Fabric editor's pages kept for the tests, at 375 and 1280 pixels wide, light and dark; what it found, what was fixed and what is open is in the [accessibility statement](/accessibility) and [docs/ACCESSIBILITY.md]({{GITHUB}}/blob/main/docs/ACCESSIBILITY.md) | No statement that the site or the editor meets WCAG: automated rules find only part of the problems; no test with a screen reader, a magnifier or voice control; the editor not checked inside Fabric's own frame and themes; one finding in the editor's dry run is still open | A manual pass with a screen reader and the keyboard over the site and the editor, then the editor checked in Fabric's light and dark themes |

Publisher verification confirms who publishes an app, not its security. None of these documents states that
{{PRODUCT}} meets a standard; each says what exists and what does not.

## Search engines and AI crawlers

Our [robots.txt](/robots.txt) lets every crawler read this site, search engines and AI crawlers alike, including those
their vendors describe as collecting AI training data (for example GPTBot, ClaudeBot, Google-Extended and CCBot), and
keeps private paths such as the MCP endpoints and sign-in out; robots.txt is a request that well-behaved crawlers
follow, not a technical block.

## Answers to a standard security questionnaire

Today = in place. Planned = written down as a step, not done. Open = not stated here yet; ask us and we answer in
writing.

| # | Question | Status | Answer |
| --- | --- | --- | --- |
| 1 | How do users authenticate? | Today | Microsoft Entra ID only, the person's own work account. No local accounts, no passwords |
| 2 | Is MFA supported or enforced? | Today | Enforced by your own Entra policies at sign-in; {{PRODUCT}} does not weaken them |
| 3 | Conditional Access? | Planned | Not tested yet |
| 4 | Least privilege, role-based access? | Today | Delegated permissions only; every call runs with the person's own Fabric rights; creating needs the person's own role in the workspace |
| 5 | Can access be revoked? | Today | Remove admin consent or delete the app in Entra; existing tokens expire within 60 to 90 minutes |
| 6 | Tenant isolation? | Today | Tokens are validated per tenant; the workload engine serves only allow-listed tenants; on-behalf-of tokens are cached per user, never shared |
| 7 | Encryption in transit? | Today | HTTPS only; plain HTTP is refused; HSTS; storage TLS 1.2 minimum |
| 8 | Encryption at rest? | Today, partly | No table contents are stored. MCP sign-in records are encrypted by the application with its own key; background operations and the guided path's decisions (names and counts) are not. Azure's own encryption at rest for Storage and Log Analytics: Open |
| 9 | Key and secret management? | Today, partly | The client secret can live in Azure Key Vault, read by managed identity, and is never logged. Whether the live service uses Key Vault: Open |
| 10 | What customer data do you store? | Today | None from tables. Metadata and counts pass through memory during a call; the item's state stays in your workspace |
| 11 | Do you use customer data to train AI models? | Not applicable | {{PRODUCT}} trains no model; Krusgraph for Fabric uses no AI model |
| 12 | Data location? | Today | Azure Sweden Central (EU) only |
| 13 | Data deletion on request or at contract end? | Today, partly | You delete your items yourself; we remove your tenant id from our lists; logs age out at the retention setting. Deleting log lines earlier on request: Open |
| 14 | Logging and monitoring? | Today, partly | Content-free usage and route logs and a health endpoint; alerting is written down but not yet switched on |
| 15 | Log retention? | Open | A setting from 30 to 730 days; the live value is on [For your IT department](/it#stored) |
| 16 | Backups? | Planned | No backup of our own records (the MCP sign-in table) is taken today. A daily copy of the tables to a second region is built and can be switched on by the operator; it is not on today. Your state lives in your Fabric, not with us, and the service is rebuilt from the public repository with one script |
| 17 | Business continuity and disaster recovery? | Today, partly | A written [plan]({{GITHUB}}/blob/main/docs/BCDR.md) with recovery time and recovery point objectives as targets; not rehearsed, and the targets are not measurements. A rehearsal in a second region is described and not yet run |
| 18 | Incident response? | Today, partly | A reporting address, a [disclosure policy](/security), security.txt and a written [incident process]({{GITHUB}}/blob/main/docs/INCIDENT-RESPONSE.md); the time to notify customers is a proposal, not yet confirmed |
| 19 | Breach notification to customers? | Open | To be set in the data processing agreement (channel and time limit) |
| 20 | Vulnerability management? | Today | Pinned dependencies, a weekly audit of them, Dependabot, an SBOM on every push |
| 21 | Penetration testing? | Planned | Not done |
| 22 | Secure development? | Today | Open source; automated tests on every push, including token validation; error text scrubbed of tokens |
| 23 | Who has access to production? | Open | One person maintains the service; Azure and Entra admin sign-in use Microsoft's mandatory MFA |
| 24 | Background checks, security training? | Not applicable | One-person company |
| 25 | Container and host hardening? | Today | Runs as an unprivileged user; request bodies capped; framing and CORS limited to Fabric and Power BI; no cookies |
| 26 | Rate limiting, abuse protection? | Today, partly | Per user and per tenant on MCP tool calls |
| 27 | Sub-processors? | Today | Microsoft Azure only, for the hosted service |
| 28 | Certifications? | Not held | No ISO 27001, no SOC 2, no other |
| 29 | Private Link, private networking? | Not applicable today | The service is on the public internet; you can run the MCP server in your own Azure instead |
| 30 | Change management? | Today | Every change is a commit on GitHub with tests in CI; versions in the changelog |

## For customers under NIS2 and the Swedish cybersecurity act

If your organisation is covered by NIS2 or the Swedish cybersecurity act (cybersäkerhetslagen, SFS 2025:1506), you
have to manage security in your supply chain and will ask {{PRODUCT}}, as a supplier, what is in place. Kruse
Consulting AB is a one-person company and probably not itself covered; {{PRODUCT}} holds no certification and no decision
from any authority, and this is not legal advice.

| Document | What it says | Status |
| --- | --- | --- |
| [Supplier security pack]({{GITHUB}}/blob/main/docs/SECURITY-SUPPLIER.md) | What {{PRODUCT}} is in your supply chain, roles (you are information owner of your data; Kruse Consulting AB is system owner of the hosted service), what is and is not in place, subcontractors, and a table against the Article 21 measures | Written; the legal sources are to be re-read against the primary texts before it is sent |
| [Incident response]({{GITHUB}}/blob/main/docs/INCIDENT-RESPONSE.md) | How an incident is detected, assessed, contained and told to affected customers, and what the notice contains | Written; the notification time is a proposal, not yet confirmed |
| [Vulnerability disclosure policy](/security) and [security.txt](/.well-known/security.txt) | How to report a security problem | In place |

Not in place yet: a signed data processing agreement, an external penetration test, a service level agreement and any
certification.

## Reporting a security issue

Write to [{{CONTACT}}](mailto:{{CONTACT}}); the rules are in the [vulnerability disclosure policy](/security) and in
[SECURITY.md]({{GITHUB}}/blob/main/SECURITY.md). See also
the [privacy policy](/privacy) and [For your IT department](/it).
