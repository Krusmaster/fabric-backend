# Tool errors (`error`, `kind`, `hint`) and `KRUSGRAPH_TOOL_IS_ERROR`

2026-12-26, round ERRDOC1. This page describes what the code answers today; it changes no behaviour. The kinds, the
lists and the hints are taken from `fabric_backend/errors.py`, `fabric_backend/tool_result.py`,
`fabric_backend/confirm_writes.py` and the modules that `tests/test_trouble1_kinds.py` reads. A test,
`tests/test_errdoc1_tool_errors_page.py`, compares the tables below with the code: a kind the code has and this page
lacks fails it, and so does a kind on this page the code does not have.

The site's page [When a call fails](https://krusgraph.com/docs/reference/when-a-call-fails) has one section per kind
with an example answer. This page adds what a client does with each kind and what `isError` says about it.

## The answer

A tool call that cannot be completed answers with one JSON object (`errors.safe`, `errors.explain`):

- `error`: what happened, in plain words. Fabric's own message is quoted only after `errors.scrub`, which removes
  anything that looks like a token or a secret-bearing header and caps the length.
- `kind`: a stable code from the tables below.
- `hint`: what fixes it. Most hints are `errors.HINTS[kind]`; a module that knows more gives its own.

Some kinds add fields: `retry_after` (seconds), `started` (a create that was sent), `scope` (a missing permission),
`schemas`, `capacity_case` and `fixes`, and others named in the tables. No token, request header or stack trace is in
an answer. For the kinds in `errors.FIRST_TIME` (`sign_in`, `consent`, `mfa`, `no_access`, `capacity`,
`schema_not_found`, `sql_sign_in`) the hint ends with "Step by step: " and the link to the site's first-time errors
page.

## Failure or not (`isError`)

`tool_result.is_failure` decides. An answer is a failure when its top level has a non-empty `error` and a `kind` in
`tool_result.FAILURE_KINDS`, and it is none of these:

- a dry run (`dry_run: true`);
- an answer with a gate (`gate`: the build would be of little use, and the answer says which step comes first);
- a schema choice (`choose_schema`).

The kinds in `tool_result.DECISION_KINDS` ask a person for a decision and are never failures. A kind in neither list
is not a failure either, so a new kind changes nothing until it is added to `FAILURE_KINDS` on purpose. A kind that
sits inside another field (`network` and `fabric_failed` under `sql_endpoint_sync`) is not at the top level and does
not make the answer a failure.

The column **isError** below says whether the answer is marked `isError: true` when `KRUSGRAPH_TOOL_IS_ERROR=1`.
With the switch off nothing is marked.

## The kinds

### Sign-in and access

| `kind` | What it means | A typical hint | isError |
|---|---|---|---|
| `sign_in` | No sign-in the server can use: Fabric answered HTTP 401, or the sign-in expired, was revoked or could not be exchanged for a Fabric token | Sign in again in your MCP client (in Claude: Customize → Connectors → Yours → Reconnect). The sign-in has expired or was rejected. | yes |
| `mfa` | Microsoft Entra asked for multi-factor authentication (AADSTS50074, 50076, 50079), or Conditional Access blocked the sign-in (AADSTS53000 to 53003, 530032; the hint then says that signing in again does not change it by itself) | Your organisation requires multi-factor authentication for this app. Sign in again in your MCP client and complete it. | yes |
| `sql_sign_in` | The SQL analytics endpoint refused the sign-in | The SQL analytics endpoint refused the sign-in. Sign in again in your MCP client; if it persists, the account lacks access to the item. | yes |
| `no_access` | Signed in, but Fabric answered HTTP 403: the workspace or item is not shared with the account, or the role is not enough for a create | The signed-in account cannot open it. Ask for access to the workspace (Viewer is enough to plan, Contributor to create), then try again. | yes |
| `consent` | The organisation has not consented to the app (AADSTS65001), or the token lacks a delegated permission; then `scope` names it | An administrator of your Microsoft Entra organisation has to grant consent once, then sign in again. | no (a decision) |
| `tenant_not_allowed` | With `KRUSGRAPH_INVOICES=1`: the operator has turned Krusgraph off for the organisation and the call would create or change something; adds `reason`, `tenant`, `steps` and `pilot_page` | The steps for access for an organisation: admin consent, then trial or access | no (not listed) |
| `upgrade` | With `KRUSGRAPH_ENTITLEMENTS=1` or `KRUSGRAPH_TRIAL=1`: the call needs a feature the organisation does not have on this server; adds `feature` | The page with the plans; the dry run, planning and the drafts stay open | no (a decision) |
| `trial_refused` | The Krusgraph app's own trial request was refused (`app_trial.start`, with `reason`); no MCP tool answers with it | The reason in `error` | no (a decision) |

### The workspace and its capacity

| `kind` | What it means | A typical hint | isError |
|---|---|---|---|
| `capacity` | The workspace has no active Fabric capacity; `capacity_case` is `not_active`, `no_capacity` or `unknown`, and `fixes` lists each fix with who does it | Assign the workspace to an active capacity (...); a trial capacity is fine. Krusgraph never assigns a capacity for you. | yes |
| `capacity_starting` | With `KRUSGRAPH_DEMO_CAPACITY_ID` set: the demo capacity was asleep and this call started it; adds `retry_after` (60) and `capacity_state` | The demo capacity is starting. Wait the seconds in retry_after and call the same tool again. | yes |
| `feature_disabled` | Fabric refused a create because the item type is turned off in the tenant settings | A Fabric administrator enables this item type in the admin portal's tenant settings; the token's permissions are not the problem. | yes |

### Something was not found

| `kind` | What it means | A typical hint | isError |
|---|---|---|---|
| `not_found` | Fabric answered HTTP 404, or the workspace, source, API or model is not among those the account can see | Check the workspace id and the source name: list_sources shows what the signed-in account can see. | yes |
| `source_not_ready` | The source has no SQL analytics endpoint yet, or none of its tables is visible through it yet | Fabric is still provisioning the SQL analytics endpoint for this source. Wait a minute and try again. | yes |
| `schema_not_found` | The schema has no tables for this sign-in | list_tables with another schema shows that schema's tables; a lakehouse's default schema is 'dbo' unless it was created with schemas. (...) | yes |
| `schema_ambiguous` | The schema name matches two or more schemas that differ only by case; adds `schemas` | Ask the user which schema they mean, then call again with schema spelled exactly as one of these. Nothing was read from the tables or changed. | no (a decision) |
| `table_not_found` | The table is not in the schema, or the SQL endpoint has no such object | Check the table name in the SQL analytics endpoint. A table created minutes ago may not be exposed there yet: (...) | yes |
| `column_not_found` | The SQL endpoint has no such column, for example a key passed in `keys` | Check the column names: the keys you passed must exist in the table. | yes |

### Waiting and limits

| `kind` | What it means | A typical hint | isError |
|---|---|---|---|
| `timeout` | Fabric or the SQL endpoint did not answer in time. After a create that was sent, adds `started` with the item's `name`, the `operation` id and the value to pass as `check` | Fabric or the SQL endpoint did not answer in time. Try again; a paused capacity or a cold SQL endpoint can cause this. With `started`: do not run the create again (...) call the same tool with `check` set; that only reads. | yes |
| `time_limit` | The call's own time budget (`budget.py`) or a tool's time limit ran out | Nothing more was read after the budget ran out. Narrow the call (tables=[...], a schema with fewer tables) or call again; (...) | yes |
| `rate_limited` | The server's own limit for the account or the organisation (`limits.py`); adds `retry_after` in seconds | Try again in 21 seconds. Nothing was run for this call. (...) | yes |
| `throttled` | Fabric itself is limiting requests (HTTP 429 or a throttling code) because the capacity is busy | Fabric is rate-limiting requests: the capacity is busy. Wait a little and try again; (...) | yes |
| `unreachable` | The server could not open a connection to Fabric or to the SQL endpoint | The server could not reach Fabric. Try again in a moment. | yes |
| `fabric_unavailable` | Fabric answered with a server error (HTTP 500 or higher) | Fabric answered with a server error. Try again in a few minutes. | yes |
| `network` | Inside `sql_endpoint_sync` (`sync_sql_endpoint=true`): the sync request could not be sent; the tables were still read | Try again. | no (not listed; nested) |

### What the call asked for

| `kind` | What it means | A typical hint | isError |
|---|---|---|---|
| `bad_input` | An argument does not fit the plan: a name not in the schema, a table in the wrong role, a review file that cannot be read | Check the keys and confirmed you passed: table and column names must match list_tables (case does not matter). | yes |
| `bad_request` | An argument has a value the tool does not take (a `layer` other than source, silver or gold, a schedule that cannot be read) | The argument and the value to use or leave out | yes |
| `unsupported` | The item or request is of a type the tool does not handle | Choose a lakehouse, warehouse, SQL database or mirrored database as the source. | yes |
| `invalid_query` | `query_graphql` got text that is not valid GraphQL, several operations, or a query the API refused | Split several operations into separate calls. | yes |
| `read_only` | `query_graphql` got a mutation or a subscription | Ask a question instead (a query). (...) | yes |
| `not_understood` | `query_graphql` got a question in words and part of it could not be turned into a query; adds `not_understood`, `understood` and `tsql` | Rephrase without it, or take the T-SQL from answer_query_draft and add the condition. (...) | no (not listed) |
| `cross_workspace` | `match_records` got sides in different workspaces | Create a OneLake shortcut to the other workspace's table in a lakehouse of this workspace (...) | no (not listed) |
| `cross_source` | `match_records` got sources without one SQL endpoint host; adds `sources` | Create a OneLake shortcut to the table in a lakehouse of the workspace, or mirror the database (...) | no (not listed) |
| `too_large` | `compare_semantic_model` or `directlake_move_draft` got more TMDL than one call reads; adds `limit_chars` | Pass fewer TMDL files in `tmdl`: the files of the tables you want checked and relationships.tmdl. | no (not listed) |
| `nothing_named` | `sweep_apply` (with `KRUSGRAPH_SWEEP_APPLY=1`) got neither `switch_off` nor `switch_on` | Run cost_sweep on the workspace; each R2 or R3 finding carries the switch_off ids to send here. | no (not listed) |
| `too_many` | `sweep_apply` got more than 10 schedules | Send them in smaller groups, each with its own dry run. | no (not listed) |
| `not_available_here` | At the read-only address `/mcp/read`: a tool, a `start` step or an option that address does not serve; adds `place` for a creating tool | Creating is done by a person, from the Krusgraph app or from an MCP client at /mcp that asks before each tool call; this address only reads and drafts. | no (not listed) |

### A create that stopped before writing

| `kind` | What it means | A typical hint | isError |
|---|---|---|---|
| `already_exists` | An item of that name is in the workspace and the tool never updates or deletes it | An item of that name is already in the workspace and this tool never updates or deletes it. Choose another name, or open the existing item. | yes |
| `would_remove` | `create_backend` on an existing API would drop relationships it has today; adds `relationships_lost` and `keep_with_confirmed` | They are kept when create_backend runs again with confirmed=keep_with_confirmed (...). To drop them on purpose, call it with allow_removals=true. | no (a decision) |
| `needs_confirmation` | `create_pipeline` with `run_once` or `schedule` and no matching `confirm_jobs`; adds `jobs` | Run the dry run with the same run_once and schedule, show jobs.words, and on a yes pass jobs.confirm as confirm_jobs. | no (not listed) |
| `not_allowed` | `publish_catalog`'s guard refused the write (no matching `confirm`, changed items, or a workspace not switched on) | Nothing was written. The dry run's diff and handover files stay yours to use. | no (not listed) |
| `not_yet` | A build over two combined sources asks for a part that is not there yet | Run the gold SQL of the dry run in the product lakehouse first, or build each source apart (reject the match). | no (not listed) |
| `stale` | A match accepted earlier is no longer found on the rows as they are now | Open Decide on the start card again. | no (not listed) |
| `switched_off` | The operator switched a group of tools off (`KRUSGRAPH_READ_ONLY=1` or `KRUSGRAPH_NO_ROW_VALUES=1`) | The operator of this server decides this setting; tools/list shows the tools it offers. | no (not listed) |
| `outside_organisation` | With `KRUSGRAPH_ALERT_GUARD=1`: `create_drift_monitor` with an `alert_email` outside the organisation's domains | Use an address in your own domain, leave alert_email out (...), or ask the operator to add the domain to KRUSGRAPH_ALERT_DOMAINS. | no (not listed) |
| `not_confirmed` | With `KRUSGRAPH_CONFIRM_WRITES=1`: the user declined or cancelled the form, or answered no; carries `would_create` and `answer`, no `error` | Ask the user what to change, or call the tool again with dry_run=false when they want it. | no (no `error`) |
| `confirm_needed` | With `KRUSGRAPH_CONFIRM_WRITES=1`: `dry_run=false` without a matching `confirm_token`; `reason` is `missing`, `expired` or `does_not_match`; no `error` | Call the tool with dry_run=true, show the user what it would create, and on their yes call it again with (...) the confirm_token of that dry run. | no (no `error`) |

### Fabric, SQL and the server

| `kind` | What it means | A typical hint | isError |
|---|---|---|---|
| `fabric_refused` | Fabric refused a create with an error code this server does not know; the answer quotes it | Fabric refused with an error code this server does not know; the answer quotes it. Check the token's permissions, the workspace role and the tenant settings. | yes |
| `fabric_error` | A Fabric error that fits no other kind, an answer that lacked a field, or a create that ended as failed | Check the message from Fabric above; list_sources and list_tables show what the account can see. | yes |
| `fabric_failed` | Inside `sql_endpoint_sync`: Fabric's sync of the SQL endpoint ended in a state other than done; the tables were still read | Open the SQL analytics endpoint in Fabric and choose Refresh, or try again later. | no (not listed; nested) |
| `sql_error` | The SQL endpoint answered with another error | Check the message from the SQL analytics endpoint above. | yes |
| `server_config` | The connector itself is set up wrongly (its Entra registration, its Key Vault secret, the SQL driver, no sign-in configured) | This is a configuration problem on the connector itself, not with your account. Contact the operator. | yes |
| `unexpected` | The tool failed in a way the server has no kind for | Try again. If it keeps failing, report the kind and the message to the operator. | yes |
| `internal` | The Krusgraph app's start view got no answer (`guided_app.view`), or the command line hit a bug (`krusgraph_cli`); no MCP tool answers with it | A bug in Krusgraph; report it without customer data. | yes |

(...) marks a hint cut short here; the full text is in the code and on the site's page.

## How a client should react

- `rate_limited`, `capacity_starting`: wait the seconds in `retry_after`, then call the same tool with the same
  arguments. Nothing was run or changed.
- `throttled`, `unreachable`, `fabric_unavailable`, `source_not_ready`: wait and try again; these answers have no
  `retry_after`, so the client chooses the wait (the hints say a moment, a minute or a few minutes).
- `timeout`: first look for `started`. With `started`, the create was sent once and Fabric is working on it: do not
  send it again. Call the same tool with the same arguments and `check` set to the value under `started`; that only
  reads and says how it went. Without `started`, try again.
- `time_limit`: narrow the call (`tables=[...]`, a schema with fewer tables) or call again. A check (`validate_plan`)
  answers what it counted with a `resume_from` in place of this kind.
- `sign_in`, `mfa`, `sql_sign_in`: the person signs in again in the client. Trying again without that does not help.
- `consent`, `no_access`, `capacity`, `feature_disabled`, `tenant_not_allowed`, `upgrade`, `switched_off`,
  `server_config`: someone else acts (an administrator, the workspace owner or the operator). Show the `hint`, which
  names who; with `consent`, the `scope` too. The dry runs still work for `consent`.
- `schema_ambiguous`, `would_remove`, `needs_confirmation`, `not_confirmed`, `confirm_needed`, a gate: ask the person,
  then call again with what they chose (`schema` from `schemas`; `confirmed` from `keep_with_confirmed` or
  `allow_removals=true`; `confirm_jobs`; a new dry run and its `confirm_token`).
- `not_found`, `schema_not_found`, `table_not_found`, `column_not_found`, `bad_input`, `bad_request`, `unsupported`,
  `invalid_query`, `read_only`, `not_understood`, `too_large`, `too_many`, `nothing_named`, `cross_workspace`,
  `cross_source`: change the arguments as the `hint` says. `list_sources`, `list_tables` and `describe_backend` give
  the exact names.
- `already_exists`: choose another name, or open the existing item.
- `not_available_here`: the read-only address does not serve this; a person creates from the Krusgraph app or from an
  MCP client at `/mcp`.
- `fabric_refused`, `fabric_error`, `sql_error`, `unexpected`, `internal`: show `error` (it quotes Fabric or the SQL
  endpoint where there is a message); if it repeats, report the `kind` and the `error` text to the operator.

A client reads `kind`, not the `error` sentence: the words of `error` and `hint` can change, the kinds do not.

## What `KRUSGRAPH_TOOL_IS_ERROR` changes

Off (the default), nothing: each answer is byte for byte as before, and a failure is a normal tool result whose text
is the JSON above.

With `KRUSGRAPH_TOOL_IS_ERROR=1` (also `true`, `yes`, `on`; read at each call):

- A failure, as defined in [Failure or not](#failure-or-not-iserror), comes back as a `CallToolResult` with
  `isError: true`, as the MCP specification asks for an error in a tool's own execution (server/tools, "Error
  Handling"). The text and `structuredContent` are the same as with the switch off, so a client that reads only the
  text sees no difference.
- It applies on the hosted `/mcp` (`server.py`), the read-only address `/mcp/read` (`read_address.py`) and the local
  server (`mcp_server.py`).
- A card's button whose call fails shows the answer's own `error` sentence (`tool_result.CARD_ERROR_JS`, added to the
  card's script only with the switch on).
- Nothing else is marked: decisions, dry runs, gates, schema choices, nested kinds and kinds outside
  `FAILURE_KINDS`.

The switch is listed in [OPERATIONS.md](OPERATIONS.md#what-the-server-reads-from-the-environment-summary). It has a
sibling for progress, [PROGRESS.md](PROGRESS.md); confirmed writes are on [CONFIRM-WRITES.md](CONFIRM-WRITES.md).

## Where it lives

`fabric_backend/errors.py` (`HINTS`, `explain`, `safe`), `fabric_backend/tool_result.py` (`FAILURE_KINDS`,
`DECISION_KINDS`, `is_failure`, `mark`, `serve`), `fabric_backend/confirm_writes.py` (`NOT_CONFIRMED`,
`CONFIRM_NEEDED`). Tests: `tests/test_mcperr1_is_error_progress.py`, `tests/test_trouble1_kinds.py` and
`tests/test_errdoc1_tool_errors_page.py`.

## Not yet tried live

Not yet tried live. `isError` is unit-tested with the python-sdk's in-process client only: not tried with a live MCP
client and not run in a Fabric tenant ([LIVE-TEST.md](LIVE-TEST.md), MCPERR1). `not_confirmed` and `confirm_needed`
are unit-tested only as well ([LIVE-TEST.md](LIVE-TEST.md), CONFIRM1). Not seen: how a client shows `isError` on a
card's own first answer.
