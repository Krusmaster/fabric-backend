# Privacy policy — {{PRODUCT}}

*Template. Replace {{PRODUCT}}, {{DOMAIN}}, {{CONTACT}} and publish at https://{{DOMAIN}}/privacy before submitting. The
Claude directory rejects a submission without a live privacy policy.*

{{PRODUCT}} is operated by Kruse Consulting AB, Sweden{{ORGNR_PAREN}}. This page explains what passes through the
service, how access tokens and technical logs are handled, and which other services are involved. Contact: {{CONTACT}}.

## Who is responsible

**Kruse Consulting AB**, org. no. {{COMPANY_ORGNR}}, {{COMPANY_ADDRESS}}. E-mail: {{CONTACT}}. We have no data
protection officer; write to the address above about anything on this page.

Kruse Consulting AB is the *controller* for what the service and the website record themselves: the sign-in records,
the usage records, {{#IF ORG_LOG}}the list of organisations that use the service, {{/IF}}the technical logs and e-mail you send us. For what your organisation's Microsoft Fabric returns
while you use a tool (names, counts, sample rows, query results), which the service handles only to answer you,
your organisation decides what is read and Kruse Consulting AB acts on its behalf as a *processor* (see *Data
processing for organisations* below).

## In short

- No table contents are stored: rows pass through memory to your AI client or the Krusgraph item and are discarded.
- Names and counts are kept for a short time in three places: the background operations of the Krusgraph item in Fabric
  and of the guided chat on {{DOMAIN}} (two days), the guided path's decisions (four hours) and files you download from the item (ten
  minutes); see *Background operations and the guided path*.
- No analytics, advertising or tracking tools on the website, and no cookies on its ordinary pages; see
  [Cookies and storage](/cookies).
- The service runs in Microsoft Azure in Sweden (Sweden Central).
- The AI client you connect (Claude, ChatGPT, Copilot or another) is your own or your organisation's choice, under
  its own terms.

## What the service does

{{PRODUCT}} is a remote MCP server. When you use it from Claude (or another MCP client), it reads the metadata of the
Microsoft Fabric items you choose and infers keys and relationships. To do that, the tools that build on that plan
also runs a few read-only counting queries (described below); only the counts come back. Only when you ask for it does
it read rows, run a read-only GraphQL query, create or update an item in your Fabric workspace, or start one run of a
notebook or pipeline it created there (Run now in the Krusgraph item, only on your click).

## Your Microsoft account

You sign in with your own Microsoft Entra work account. The service exchanges that sign-in for Microsoft Fabric and
Azure SQL access tokens on your behalf (OAuth 2.0 on-behalf-of). It acts as you, within two limits: the delegated
permissions your administrator granted (the table below), and what your own account may do in Fabric. It cannot reach anything your account cannot.
Your organization's administrator grants this once and can revoke it at any time in Microsoft Entra ID (Enterprise
applications). A summary for your IT department, with each permission in plain words, is at [/it](/it).

{{ACCESS_SCOPES}}

## Metadata, samples and query results

What the service reads from Fabric depends on the tool you ask for:

- **Metadata.** Workspace, item, table and column names and types, read to build the plan, a draft or the definition
  you asked for. Some tools also read the definitions of items in the workspace (GraphQL APIs, semantic models, data
  agents, views) to describe them or to show what builds on a table.
- **Counting for the plan.** The tools that build on the plan (`plan_backend`, `validate_plan`, the drafts, the
  creating tools, `join_path`, `answer_query_draft` and the others that take a source) applies rule R5: code and role
  columns the names leave unlinked (such as `ship_to_id`) are counted against the table they may point at, at most {{R5_MAX_QUERIES}}
  read-only counting queries per call over at most the first {{R5_SAMPLE}} distinct values of a column. Only the counts come
  back and are used in that call; nothing from them is kept between calls.
- **Checks against the rows.** `validate_plan`, `suggest_relationships` and `data_dictionary` with `validate=true` run
  counting queries in Fabric. Only the counts come back, not the row values.
- **Sample rows.** `sample_rows` returns up to 20 rows of one table, with long text shortened. Columns whose name looks
  like personal data (a person's name, e-mail, telephone, national identity number, address, birth date; one rule per
  pattern, judged by the column's name and never by its values) come back as `***` unless you ask with
  `show_personal_data=true`. `answer_query_draft` and the gold views leave those columns out the same way.
- **Run now.** In the Krusgraph item, Run now starts one run of a notebook or pipeline the item created, as
  you, with Fabric's job scheduler; never on its own. When the run succeeded and wrote a table, the item shows that
  table's row count and first 10 rows, read once as you and masked like `sample_rows`; they pass through the service to
  your browser and are not stored.
- **Sensitivity labels.** When Fabric returns a Microsoft Purview sensitivity label on the source item, it comes with
  the item's metadata as the label's id only; `sample_rows` and `validate_plan` name it. The service does not look the
  label up anywhere else.
- **A semantic model's definition.** `compare_semantic_model` reads the definition of the model you name (its tables,
  columns, measures and relationships; no rows), or the definition files you pass it.
- **Query results.** `query_graphql` returns the results of the query you ran.
- **What you create.** The creating tools write the definition you asked for into your Fabric workspace.
  `export_item_definitions` returns the same definitions as files and sends them nowhere: no call goes to GitHub, Azure
  DevOps or any other Git provider.

All of this passes through the service's memory on its way to your MCP client or the Krusgraph item, in the response
to your request. Sample rows, query results and the first rows after a Run now are then discarded. Names, counts and
Fabric's messages are discarded too, except in the records described under *Background operations and the guided path*
below. The service writes nothing to its own disk.{{#IF NO_CLIENT_REGISTRATION}} Where no table is set up for those records, the service has no database, no cache on disk and no file storage of its own.{{/IF}} It counts how its
tools are used, anonymously: which tool, how the call ended and how long it took (see *Usage statistics* below), never
what you asked or what came back.{{#IF ORG_LOG}} It also keeps a list of the organisations that use it, by tenant id (see
*Organisations that use the service* below).{{/IF}}

## Background operations and the guided path

Three things that Fabric returns, or that you decide, are kept for a short time:

- **Background operations, two days.** Most requests from the Krusgraph item in Microsoft Fabric (a review, a check, a dry
  run, a Create) run in the background, so that no request has to wait for Fabric. So does each item you confirm, or fix,
  in the guided chat on {{DOMAIN}}. The service keeps the operation with its answer: the step, its state and times, the
  Krusgraph item's id, the names of workspaces, items, tables and columns, counts, Fabric's own messages and, where the
  answer shows them, the names and sign-in names of people, such as an item's owner.
- **The guided path, four hours after the latest change.** The guided path, in your AI client (the `start` tool) and in
  the guided chat on {{DOMAIN}}, keeps the step you are on, the keys and links you accepted or rejected, with their table and column names, and the
  names of what was built.
- **A file you download from the Krusgraph item, ten minutes at most.** It is deleted when it is fetched.

Operations and decisions are kept under a hash of your user and organisation ids, not the ids themselves, and the service
gives them back only to you. The answers to other tools you call from your AI client are not kept.

No table rows, sample rows or query results are in these records, and no tokens. A few values that come from rows can be: the first
and last date of the date columns a semantic model's calendar covers, a value that Fabric quotes in an error message and,
if you loaded a public register to compare with, the key of a row it marks.

They are kept {{#IF CLIENT_REGISTRATION}}in {{REGISTRATION_WHERE}}{{/IF}}{{#IF NO_CLIENT_REGISTRATION}}in our Azure table, or in the server's memory when no table is set up{{/IF}}. After its time a record can no longer be read through the
service. It is deleted by a sweep, which runs when a new operation or sign-in is written, at most every ten
minutes. Until a sweep has run, an expired record can remain in the table.

## Access tokens

{{#IF NO_CLIENT_REGISTRATION}}What is kept depends on the client you sign in from. From Claude, the service holds no refresh token and writes no
token anywhere: tokens live in memory only.{{/IF}}{{#IF CLIENT_REGISTRATION}}What is kept depends on the address your client signs in at. Access tokens live in memory only, whatever the
client. A Claude connector added at {{DOMAIN}}/mcp leaves no refresh token with the service. A client that signs in at
{{DOMAIN}}/mcp/connect, the address this site gives for Claude's connector dialog and for other MCP clients, goes
through the service's own sign-in, and a few records are kept encrypted: Microsoft's refresh token is kept encrypted, is
used for at most 90 days from the first sign-in and is deleted by a sweep after that. The 90 days are how long it can be
used: a renewal after them is refused.{{/IF}}{{#IF SWEEP_ON_PUT}} The record is deleted by a sweep for expired records, which runs when someone
signs in at {{DOMAIN}}/mcp/connect and not on a timer; until it has run, the record can stay, encrypted and unused,
past the 90 days.{{/IF}}{{#IF SWEEP_ON_TIMER}} The record is deleted by a sweep for expired records, which runs on a timer, every {{SWEEP_MINUTES}} minutes, and when
someone signs in at {{DOMAIN}}/mcp/connect; until one has run, the record can stay, encrypted and unused,
past the 90 days.{{/IF}}{{#IF CLIENT_REGISTRATION}} In the table below, the rows marked /mcp/connect apply to every client that
signs in there, Claude included. The 60-second window below is how long a stored answer may be reused; it is not when the
record is deleted.{{/IF}} Each token, per client:

{{ACCESS_TOKENS}}

## What we process

| Data | Why | Kept |
| --- | --- | --- |
| Access tokens from Claude, and the Fabric and SQL tokens exchanged for you from any client | to call Fabric and SQL as you | in memory only, never written to disk or logs: Claude's token for the request (only its SHA-256 stays, as the key of the cache); the exchanged tokens are reused until 120 seconds before the expiry Microsoft gives them and never after, and dropped when the cache is trimmed or the server restarts |
| Workspace, item, table and column names, item definitions, and counts from the checks | to build the plan, the draft or the definition you asked for, and to answer you | for the duration of the request, except in the next three rows |
| Background operations of the Krusgraph item in Fabric and of the guided chat on {{DOMAIN}}, with their answers: names, counts, Fabric's messages, and names of people where the answer shows them; under a hash of your user and organisation ids | letting you see how a check or a Create went, also after you close the page | two days, then deleted by a sweep (see *Background operations and the guided path*) |
| The guided path's step and decisions, with table and column names; under a hash of your user and organisation ids | going on where you were | four hours after the latest change, then deleted by the same sweep |
| A file you download from the Krusgraph item | Fabric's page cannot save a file itself, so the browser fetches it from the service | until it is fetched, at most ten minutes; one that is never fetched is deleted by the same sweep |
| Sample rows and query results you request, and the first rows after a Run now | returned to your MCP client or the Krusgraph item | not stored |
{{#IF CLIENT_REGISTRATION}}| Sign-in records for clients that sign in at {{DOMAIN}}/mcp/connect (Claude's connector dialog and other MCP clients): a sign-in in progress (the client's address, its redirect address and its request); the Microsoft tokens of a finished sign-in, encrypted; Microsoft's refresh token, encrypted, with a hash of the refresh token your client holds; after each renewal, the answer your client got (a Microsoft access token and the next refresh token), encrypted, with a hash of the refresh token it replaced | signing in from Claude's connector dialog, VS Code, Cursor and other MCP clients through {{DOMAIN}}/mcp/connect; answering a client's repeated renewal request the same way | in {{REGISTRATION_WHERE}}: the sign-in in progress 10 minutes and the tokens of a finished sign-in 60 seconds, each deleted once used; the refresh token is used for at most 90 days from the first sign-in and deleted by a sweep after that, as described above; the answer to a renewal is used for at most 60 seconds and overwritten at the next renewal |
| Your approval of an MCP client that receives the answer at a web address: a keyed hash of your user and organisation ids (not the ids themselves), the client's address, name and redirect address, and the date | not asking you again at every sign-in | the same place, 180 days |
| A cookie in your browser on {{DOMAIN}} with the same keyed hash, signed; and two short-lived cookies that protect the approval form and the sign-in | recognising your earlier approval; stopping forged approvals | 180 days, and 10 minutes, in your browser |
| The IP address of a sign-in request, as a salted hash | limits on sign-in attempts per network | in memory only, about an hour; never written anywhere |
{{/IF}}{{#IF RATE_LIMITS}}| Your user id and organisation id from the sign-in (`oid`, `tid`), as salted hashes | fair-use limits: how many calls per user and per organisation in the last minute and hour | in memory only, until about an hour after your last call; never written anywhere |
{{/IF}}| A usage record per tool call: the tool's name, the outcome (`ok` or the error kind), the duration, and for the creating tools whether it was a dry run{{#IF USAGE_ORG}}; plus a salted hash of your organisation's tenant id, so organisations can be counted{{/IF}} | counting use, errors and response times per tool | {{#IF LOGS_KEPT_DAYS}}in our Log Analytics workspace for {{LOGS_KEPT_DAYS}} days; totals in memory until the server restarts{{/IF}}{{#IF LOGS_NOT_KEPT}}not stored: the console stream only; totals in memory until the server restarts{{/IF}} |
| A page-view record when one of the pages `/`, `/check`, `/start` or `/partners` is served: the path and nothing else (no IP address, referrer, browser or query string, except on `/check` the campaign tags `utm_source`, `utm_medium` and `utm_campaign`); on `/check`, a record that the engine loaded and one that a check finished (on an example or on your own input), without any file, file name, table or column name | counting visits to the site and how often /check is used | {{#IF LOGS_KEPT_DAYS}}in our Log Analytics workspace for {{LOGS_KEPT_DAYS}} days{{/IF}}{{#IF LOGS_NOT_KEPT}}not stored: the console stream only{{/IF}} |
| Activity dates per organisation, when switched on: the day of the first and the latest check and Create, with the tenant id | seeing which organisations have stopped using the service or have not got started (see *Activity dates* below) | in the trial or subscription row, as long as that row |
| Whether a subscription renews, when switched on: Microsoft's last answer (status, last day of the term, renewal on or off), the days it was read and first seen, and which notice was sent to us | asking what was missing and offering help before a subscription ends, and seeing a status that differs from Microsoft's (see *When a subscription is not set to renew* below) | in the subscription row, as long as that row |
| A row per organisation that signs in, when switched on, with the tenant id written out: days of first and latest use, number of tool calls, the latest error kind, a name we type ourselves, and a salted hash per person | seeing which organisations use the service, how far each has come and where one is stuck (see *Organisations that use the service* below) | in our Azure table until 180 days after the organisation's latest day; each person's hash until 30 days after that person's latest day |
{{#IF LOGS_NOT_KEPT}}| Technical console log: time, method, path, HTTP status and the connection's IP address — no headers, no tokens, no query text | operating and securing the service | not forwarded or stored by us; see *Technical logs* below |
{{/IF}}{{#IF LOGS_KEPT_DAYS}}| Technical console log: the usage records above, server errors and the platform's start/stop messages — no IP addresses, headers, tokens or query text | operating and securing the service | in our Log Analytics workspace for {{LOGS_KEPT_DAYS}} days; see *Technical logs* below |
{{/IF}}
We do not store your tables or their rows. We do not use your data to train models, do not sell or share it, and do not combine it with other
data. Row values pass through the service only when you ask for sample rows or run a query, and only in the response
to you.

## Usage statistics

For each tool call the server records exactly these fields: `tool` (the tool's name), `outcome`
(`ok`, or the error kind such as `not_found` or `rate_limited`), `ms` (the duration) and, for the tools that create
something, `dry_run` (true or false){{#IF USAGE_ORG}}, and `org`: the first 16 characters of a SHA-256 hash of your
organisation's tenant id combined with a secret salt that stays on the server, which lets us count organisations without
writing the tenant id in this record{{/IF}}. Nothing else: no user id, no name or e-mail, no IP address, no workspace, item, table or
column names, no queries, no plans and no results. The record is one line on the server's console; the totals since the
server started are kept in memory and, when the operator turns it on, readable at a protected `/metrics` address.

The server also adds these up per UTC day, for all its replicas together: how many organisations and how many signed-in users (each counted by a salted hash, never by the id itself; the hashes are kept 35 days, then only the number), how many MCP connections and the name the MCP client gives for itself (such as `claude-ai`), calls and errors per tool and error kind, and calls per route of the Fabric workload's API. The daily numbers are kept in our Azure storage for 400 days and only the operator can read them, at the protected `/metrics` address. Nothing else: no names, e-mail, IP addresses, workspace, table or column names, prompts or tool arguments. A list of organisations by tenant id is kept apart from these numbers, and only when it is switched on: see *Organisations that use the service* below.

The site writes one more kind of line: `path` when `/`, `/check`, `/start` or `/partners` is served, and on
`/check` a `step` that is either `loaded` (the engine started in your browser) or `done` (a check finished). `/check`
sends this as a request for an image whose address carries only that word; your files, their names and their tables and
columns stay in your browser. When you open `/check` from a link with campaign tags, we count per day and per tag (`utm_source`, `utm_medium`, `utm_campaign`) the visit and whether you ran a check, with no cookie, no IP address and nothing that identifies you.{{#IF LOGS_KEPT_DAYS}} Like the usage records, these lines are deleted after {{LOGS_KEPT_DAYS}} days.{{/IF}}

The start page can download `/check`'s engine (Pyodide and the engine, the same files `/check` loads) before you open `/check`, so that it
starts sooner: only when your pointer or keyboard focus reaches a link to `/check`, or when the page has been still for a
few seconds on a fast connection that has not asked to save data. These are ordinary requests for public files; they
carry nothing from you, write no usage record, and the files stay in your browser's cache.

The demo chat behind the button "Try a demo" fetches one public file, `/demo/plan.json`, the example shop, and nothing
else; it sets no cookie and writes no usage record. So that it can pick up where you were on the next page, it keeps
which of its buttons you clicked and whether it was open in your browser's `sessionStorage`, under one key, for this tab
only: the names of its own steps, nothing from your files or from the page. That storage stays in your browser and is
never sent to us; it is gone when you close the tab, and *Start over* in the chat clears the steps.

## Trial and subscription

This section applies only when the hosted service's 30-day trial is switched on; it is not switched on yet. Then the
service keeps, per organisation, one row in its own Azure table: your organisation's Microsoft Entra tenant id, the date
of its first use, the date its trial ends, which product was used first, and the dates notices were sent. It keeps no
names, no e-mail addresses and no object ids. To count how many people in your organisation used the service in the
last 30 days (plans are by number of users), each person is kept only as a salted hash: the first 24 characters of an
HMAC-SHA256 of the tenant id and the person's object id, with a secret salt that stays on the server, and the last day
seen. Entries older than 30 days are deleted at the next use. With the salt, a known object id could be hashed and
compared; without it, the hashes say nothing. Kruse Consulting receives a notice with the tenant id when an organisation
starts a trial, 7 days before it ends, and when an organisation uses more people than its plan covers. If you subscribe,
Microsoft Marketplace handles the purchase and billing; the service keeps of the subscription
the subscription id, offer, plan and status per tenant, the end day and unit of its current term (a calendar day such
as 2027-12-08 and a unit such as one year, as Microsoft gives them), and no user data. Kruse Consulting reads the term
end on the same protected page as the activity dates below, to see the terms that end within 60 days and contact the
organisation itself before then; the service sends nothing on the basis of it. The same row also holds the day the
subscription was first recorded and, once Kruse Consulting has added your organisation to the workload's publish list in Fabric (so
that the Krusgraph item appears in your tenant), the day it marked that on the same protected page. Both are calendar
days about your organisation's tenant, not about a person, and nothing is sent on the basis of them. While the
subscription is active, the service answers your organisation's sign-ins on the basis of this row, without a manual
step.

### Activity dates

{{#IF NO_ACTIVITY_DATES}}This is not switched on yet. {{/IF}}{{#IF ACTIVITY_DATES}}This is switched on. {{/IF}}When the
operator switches it on, the service adds four dates to the row it already keeps for your organisation (the subscription
row, or else the trial row described above, keyed by your organisation's Microsoft Entra tenant id): the day of the
first check (`validate_plan`, or Check in the Krusgraph item in Fabric), the day of the first Create that succeeded (a
creating tool called with `dry_run=false`, or Create in the item), the day of the latest check or Create, and the day
of the latest Create. Each is a calendar day (year, month and day, in UTC): no time of day, no user id, name or e-mail
address, no workspace, item, table or column names, and nothing about what was checked or created. The tenant id comes
from the sign-in token. The day of the latest check or Create is written at most once a day per organisation. An
organisation with neither a subscription row nor a trial row gets no dates, and no row is created for them. Kruse
Consulting reads these dates on a protected page that needs the operator's token, to see which organisations have not
used the service for 30 days, have bought without an administrator's approval of the app, are in a free month without
a first check, or have a suspended subscription, so that it can offer help. The service sends nothing on the basis of
these dates: no e-mail and no notification. The dates are kept as long as the row they are in.

### When a subscription is not set to renew

{{#IF NO_RENEWAL_WATCH}}The renewal watch is not switched on yet. {{/IF}}{{#IF RENEWAL_WATCH}}The renewal watch is switched on. {{/IF}}When
the operator switches it on, the service asks Microsoft Marketplace every six hours about each subscription that has not
been cancelled, and keeps in the subscription row described above:

- **Microsoft's last answer:** the subscription's status, the last day of its term, whether renewal is on or off, and the
  day it was read.
- **When renewal is off:** the last day of the term, the day this was first seen, whether it is a free trial, and the day
  from which a notice to us is due. This is removed when renewal is on again.
- **The first day renewal was seen on,** and for which term a notice was sent to us.

Each day is a calendar day in UTC, about the subscription and not about a person. Microsoft's answer also holds the
e-mail addresses and user ids of the person who bought the subscription and the person it was bought for; the service
does not store, log or show them.

Kruse Consulting receives a notice with your organisation's tenant id, the subscription id, the plan and the last day when
renewal has been turned off, when a subscription that does not renew is near its end, and when renewal is on again after
such a notice. The notice is a line on the server's console{{#IF LOGS_KEPT_DAYS}}, kept in our Log Analytics workspace for {{LOGS_KEPT_DAYS}} days{{/IF}}{{#IF LOGS_NOT_KEPT}}, which is not stored{{/IF}}, and, when we have set one up, a message in our own
Microsoft 365. Kruse Consulting reads the same facts on the protected page described above, so that it can ask what was missing and offer help, and see a
subscription whose status here differs from Microsoft's. If we write to you, a person does it, and you can say no to more
mail. The service itself sends you nothing on the basis of this. What is in the row is kept as long as the row it is in.

### Organisations that use the service

{{#IF NO_ORG_LOG}}This list is not switched on yet. {{/IF}}{{#IF ORG_LOG}}This list is switched on. {{/IF}}When the operator
switches it on, the service keeps one row per organisation that signs in, in our own Azure table in Sweden Central. The
row is kept under your organisation's Microsoft Entra tenant id, written out and not as a hash. It holds:

- **Days.** The day of the organisation's first sign-in, first tool call without an error, first check and first Create
  that succeeded; the latest day; the latest 40 days with a sign-in or a call, and how many such days there have been.
- **Calls.** How many tool calls the organisation has made and, when the latest one ended in an error, the kind of error
  (such as `consent` or `capacity`).
- **The number of people.** To count how many people used the service in the last 30 days, each person is kept only as a
  salted hash (the first 24 characters of an HMAC-SHA256 of the tenant id and the person's object id, with a secret salt
  that stays on the server) and the latest day seen. We read only the number. The hash is deleted 30 days after that
  day, by a sweep that runs every six hours. With the salt, a known object id could be hashed and compared, so the hash
  is a pseudonym and not anonymous.
- **What we type ourselves.** The organisation's name, and a mark on the organisations that are our own. The service
  looks no name up.

Sign-ins and calls are counted from AI clients at {{DOMAIN}}/mcp{{#IF CLIENT_REGISTRATION}}, /mcp/connect{{/IF}} and /mcp/read, on the page {{DOMAIN}}/app
and in the Krusgraph item in Fabric. Calls with no sign-in at all, if there are any, are one number in a row of its own that
names no organisation. A day is a calendar day in UTC; we store no time of day, but Azure stamps each row
with the time it was last written. The row holds no user id, no name or e-mail address of a person, no IP address, no
workspace, item, table or column names, no row values, and nothing of what was asked or answered.

Kruse Consulting reads the rows on a protected page that needs the operator's token, to see which organisations use the
service, how far each has come and where one is stuck, so that it can improve the service and offer help. The service
sends nothing on the basis of them. A row is deleted 180 days after the organisation's latest day. Your organisation can
ask us to delete it sooner at {{CONTACT}}; if it uses the service again after that, a new row starts. If your organisation
objects to the row, we delete it and count the organisation no more; its tenant id then stands in a setting of the
service, for that purpose only.

## Signing up for a free trial on the website

This section applies only when the website's signup form is switched on; it is not switched on yet.

**Signing up for a free trial on the website.** If you sign up on krusgraph.com for a free trial, we store the work e-mail address you enter, its domain, your organisation's Microsoft Entra tenant id (looked up from the domain in Microsoft Entra's public directory information), the page you signed up on, the version of the consent text and the time. We use it only to contact you about the trial, including automatic e-mails about the trial (a welcome, reminders and a note when the trial ends), and to give your organisation the trial. The legal basis is your consent (GDPR Article 6(1)(a)), which you give with the checkbox on the form and can withdraw at any time by writing to {{CONTACT}}; withdrawing does not affect what was done before. We keep the address until 12 months after your organisation's trial ends, or until you ask us to delete it, whichever comes first. Your IP address is used for a few minutes in the server's memory to limit repeated signups and is never stored. We do not send marketing e-mail from the website, only e-mails about the trial, and do not share the address with anyone. It is stored in Microsoft Azure (Sweden Central), like the rest of the service's data. When the automatic trial e-mails are switched on, they are sent through Microsoft Azure Communication Services (Email), with its data kept in the EU; they are not switched on yet. You have the rights to access, rectification, erasure, restriction, data portability and to lodge a complaint with the Swedish Authority for Privacy Protection (IMY).

## Technical logs

{{#IF LOGS_NOT_KEPT}}The server writes a technical access line per request to its console (time, method, path, HTTP status and
the connection's IP address; never headers, tokens or query text), the usage record above, and the hosting platform keeps its own system log
about starting and stopping containers. The service runs in Azure Container Apps in an environment created *without a
log destination*: console and system logs are not sent to Log Analytics or to any storage we control, and we keep no
copy. The operator can watch the live console stream of a running container; nothing persists beyond that.{{/IF}}{{#IF LOGS_KEPT_DAYS}}The
server's console (the usage records above, server errors, and the hosting platform's messages about starting and stopping
containers) is sent to a Log Analytics workspace of ours in the same Azure region and deleted after {{LOGS_KEPT_DAYS}} days.
The per-request access line with IP addresses is turned off, so no IP address is kept there. Only the operator can read
the workspace.{{/IF}} We do not claim "zero logs": Microsoft retains platform-level metrics and diagnostics for Azure
resources under Microsoft's own terms, and Microsoft Entra ID records sign-ins in your organization's own tenant.

{{#IF CLIENT_REGISTRATION}}## Sign-in from MCP clients other than Claude

A Claude connector added at {{DOMAIN}}/mcp signs in directly with Microsoft. A client that signs in at
{{DOMAIN}}/mcp/connect (Claude's connector dialog since 8 November 2026, VS Code, Cursor, Glama and others) signs in through the
service's own sign-in at {{DOMAIN}}/oauth, in front of Microsoft. Before you are sent to Microsoft, {{PRODUCT}} shows a page
naming the client, its domain and where the answer goes, and asks you to approve it. For a client that receives the
answer at a web address, the approval is remembered for that client and that address for 180 days; for a program on
your own computer you are asked every time. To identify a client, the service fetches the client's published
metadata document from the client's own domain (for example vscode.dev); that request carries nothing about you.

What is stored, and for how long, is in the table above: no names, no e-mail addresses, no IP addresses and no
tokens in clear. The records live in {{REGISTRATION_WHERE}}, which only the service can read.
The cookies are strictly necessary for the sign-in and are not used for anything else. To withdraw an approval or
end a client's sign-in, write to {{CONTACT}}; your organisation's administrator can also revoke the app in Microsoft
Entra ID, which ends every renewal.

{{/IF}}## Third parties: Microsoft and your MCP client

The service runs on Microsoft Azure in the EU (Sweden Central). It calls Microsoft Fabric, Microsoft Entra ID and Azure
SQL on your behalf; Microsoft handles that under its own terms. Your MCP client receives the responses: when you use
the service from Claude, Anthropic's privacy policy covers what Claude does with them; from ChatGPT, OpenAI's; from
Microsoft Copilot or GitHub Copilot, Microsoft's or GitHub's; from VS Code or another MCP client, that client's
provider's. Which client you connect is your own or your organisation's choice, and the provider you choose receives
the answers under its terms with you, not ours. The website loads no third-party
resources: fonts, scripts and images are served from {{DOMAIN}}, and there is no third-party analytics or tracking.
The one exception is the demo film on the home page: it is hosted on YouTube, and your browser loads YouTube's player
(from youtube-nocookie.com) only when you press play, after which YouTube's own terms and privacy policy apply to it.
The service counts only what *Usage statistics* above lists: the tool-call records, the page-view records of four pages and
the two /check events, written by the service itself to its own console{{#IF LOGS_KEPT_DAYS}} and its own Log Analytics workspace{{/IF}}{{#IF ORG_LOG}}, and the list
under *Organisations that use the service* above, in our Azure table{{/IF}}.

Where the tools' answers go, hosted and self-hosted:

{{ACCESS_FLOWS}}

## Why we may process it (legal bases)

| What | Purpose | Legal basis (GDPR Art. 6(1)) |
| --- | --- | --- |
| Passing your Fabric metadata, counts, sample rows and query results through to your AI client or the Krusgraph item, and keeping background operations, the guided path's decisions and downloads for the short times above | answering the request you made | (b) the contract with you or your organisation; for your organisation's data we act as its processor (Art. 28) |
| Access tokens, sign-in records, rate-limit hashes | signing you in as yourself and keeping the service available and secure | (b) contract, and (f) our legitimate interest in a secure service |
| Usage records, page-view records, technical logs | running, fixing and securing the service, counting use | (f) legitimate interest; the records carry no user id, name or e-mail |
| Trial and subscription records (when switched on) | trials, plans, billing through Microsoft Marketplace | (b) contract, and (c) legal obligation for bookkeeping |
| Activity dates per organisation (when switched on) | seeing which organisations have stopped using the service or have not got started, to offer help | (f) legitimate interest; dates per organisation, no user id, name or e-mail |
| Whether a subscription renews (when switched on) | asking what was missing and offering help before a subscription ends, and noticing when our record differs from Microsoft's | (f) legitimate interest; per subscription, no user id, name or e-mail |
| The row per organisation that uses the service (when switched on) | seeing which organisations use the service, how far each has come and where one is stuck, to improve it and offer help | (f) legitimate interest; per organisation, people only as salted hashes for 30 days |
| Free-trial signups on the website (when switched on) | contacting you about the trial and giving your organisation the trial | (a) your consent, given with the form's checkbox |
| E-mail you send us | answering you | (f) legitimate interest, or (b) when it concerns a contract |

You can object to processing based on legitimate interest by writing to {{CONTACT}}.

## Who else processes it

| Who | What for | Where |
| --- | --- | --- |
| Microsoft (Azure: Container Apps, Table Storage, Log Analytics; Microsoft Entra ID) | hosting the service, the sign-in records, the background operations and the guided path's decisions, the logs, {{#IF ORG_LOG}}the list of organisations, {{/IF}}signing you in | EU (Sweden Central) for the service; Entra ID per your organisation's tenant |
| Microsoft (Azure Communication Services Email; only when the automatic trial e-mails are switched on) | sending the automatic e-mails about a free trial you signed up for | EU |
| Microsoft Marketplace (when you buy there) | the purchase, billing and invoices | under Microsoft's terms |
| The AI client you connect (for example Anthropic, OpenAI, Microsoft, GitHub) | receives the tools' answers in your chat | your choice, under that provider's terms |
| GitHub (only if you open an issue there) | the issue tracker | under GitHub's terms |

Microsoft processes data for Azure under its Products and Services Data Protection Addendum. Your own Microsoft
Fabric, Entra ID and Purview stay under your organisation's agreement with Microsoft.

## Transfers outside the EU and EEA

The service and its records stay in Azure's Sweden Central region. A transfer outside the EU/EEA happens when you
connect an AI client whose provider processes data elsewhere (for example in the United States); that is part of the
client you chose and is covered by that provider's terms. Microsoft may handle support and security data outside the
EU under its own safeguards (the EU Standard Contractual Clauses and the EU-U.S. Data Privacy Framework, where it
relies on them).

## How long it is kept

In short: sample rows and query results, only for the request; names and counts, for the request, and in background operations two days, in the guided path four hours and in a downloaded file at most ten minutes, each deleted by a sweep after that; daily counts of use 400 days, and the hashes behind them 35 days; access tokens, in memory until shortly before they expire;
sign-in records, {{#IF CLIENT_REGISTRATION}}used for 10 minutes to 90 days and deleted once used or by a sweep after that,{{/IF}}{{#IF NO_CLIENT_REGISTRATION}}10 minutes to 90 days{{/IF}} and approvals 180 days (see the table above); usage records, page-view records
and logs{{#IF LOGS_KEPT_DAYS}} {{LOGS_KEPT_DAYS}} days{{/IF}}{{#IF LOGS_NOT_KEPT}}, not stored{{/IF}}; trial and subscription records while the subscription lasts and then as long as
bookkeeping rules require; activity dates, as long as the row they are in; whether a subscription renews (when switched on), as long as the subscription row; the row per organisation that uses the service (when switched on), until 180 days after its latest day, and its hashes of people 30 days; free-trial signups, until 12 months after the trial ends or until you ask us to delete them; e-mail, as long as needed for the matter.

## Data processing for organisations

When your organisation uses {{PRODUCT}} on its own Fabric data, Kruse Consulting AB processes that data only to answer
the requests your users make, on your organisation's instructions. It keeps no table rows; names and counts are kept for
at most two days before they are swept (see *Background operations and the guided path*). The
sub-processor is Microsoft Azure, listed above. A data processing agreement (Art. 28 GDPR) can be signed before a pilot
or a subscription; ask for the current draft at {{CONTACT}}. Running {{PRODUCT}} in your own Azure tenant from the open
code avoids us as a processor altogether.

## Contact and requests

**Your rights.** Under the GDPR you can ask what we hold about you (access), have it corrected or deleted, restrict or
object to its use, and receive data you gave us in a portable form; in practice we hold nothing
about you beyond the console log described above, the background operations and the guided path's decisions, kept for two
days and four hours under a hash of your ids{{#IF CLIENT_REGISTRATION}} and, when your client signs in at {{DOMAIN}}/mcp/connect, the
sign-in records described above{{/IF}}{{#IF ORG_LOG}} and the salted hash described under *Organisations that use the
service*{{/IF}}, and the usage records carry no user id. Write to {{CONTACT}}; we answer within one month.
If you think we handle your data wrongly, you can complain to the Swedish Authority for Privacy Protection
(Integritetsskyddsmyndigheten, IMY, imy.se), or to the authority where you live or work: in Switzerland the Federal
Data Protection and Information Commissioner (FDPIC, edoeb.admin.ch), in the United Kingdom the Information
Commissioner's Office (ICO, ico.org.uk). Swiss users have the same rights under the Swiss Federal Act on Data Protection.

**Cookies.** The website writes to your browser's storage only when you ask for it, and sets cookies only on the sign-in
and purchase pages. The full list is on [Cookies and storage](/cookies).

**Changes.** We date every change to this page. Last updated: 2026-12-29 (*When a subscription is not set to renew*: what is kept of Microsoft's answer about a subscription, and *Organisations that use the service*: a row per organisation, by tenant id, both described before they are switched on. *Background operations and the guided path*: this page said that names and counts are not kept after the request; it now says what is kept for two days, four hours and ten minutes. The code has kept background operations since 10 November 2026, downloaded files since 18 November and the guided path's decisions in the table since 23 November; earlier, {{#IF CLIENT_REGISTRATION}}2026-12-25: wording only, nothing new is kept: the sign-in records at /mcp/connect are said to cover Claude's connector dialog too, as they have since 8 November 2026, and the 90 days of Microsoft's refresh token are said to be how long it is used, with deletion by a sweep after that; earlier, 2026-12-14: signing up{{/IF}}{{#IF NO_CLIENT_REGISTRATION}}2026-12-14: signing up{{/IF}} for a free trial on the website, and the automatic e-mails about the trial; the home page's demo film, loaded from YouTube only when you press play; earlier, 2026-12-09: the day a subscription was first recorded, and the mark that your organisation was added to the workload's publish list in Fabric; earlier, 2026-11-16: campaign counts on /check; earlier, 2026-11-15: who is responsible, legal bases, who else processes data, transfers, retention, data processing for organisations, your rights and authorities, cookies; earlier, 2026-11-07: tokens per client, the permissions table, what is counted, the two data flows).
