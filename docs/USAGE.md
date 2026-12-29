# Usage – how Krusgraph is used

Ready-made KQL queries for the Log Analytics workspace the console logs go to once statistics are switched on
(`docs/OPERATIONS.md`, section 3). Run them in the Azure portal → the workspace → **Logs**, or all at once:

```bash
bash deploy/usage-report.sh
```

The script (`deploy/usage_report.py`) finds the workspace named in `log_analytics_workspace` in `deploy/krusgraph.json`,
runs the queries below with `az monitor log-analytics query` for the last 7 and 30 days, and prints a short summary (in
Swedish). It changes nothing. `--workspace-id <customerId>` and `--app <name>` override the configuration;
`--print-queries` only prints the queries. The queries here and in the script are the same (a test keeps them in step);
here they are shown for 30 days and the app `krusgraph`. The script's formatting is unit-tested with made-up answers.

`az monitor log-analytics query` needs the Azure CLI extension `log-analytics` (only a preview version exists). The
script adds it first with `az extension add --name log-analytics --yes --only-show-errors`, so az never stops to ask, and
every az call has a timeout of 180 seconds with a message in Swedish. By hand: `az extension add --name log-analytics --yes`.

Every column alias and every column in `order by` is quoted as `["..."]`: `kind`, `views` and `step` are reserved words in
KQL, and unquoted they gave SYN0002 "Query could not be parsed". The errors column is called `error_kind`. A test fails
if an alias or an `order by` column is left unquoted. These queries ran against the real workspace on 29 October 2026,
in the maintainer's Cloud Shell, with the same local fix (quoted aliases, `error_kind`); the committed script with the
fix (round n42) has not run against Azure until the maintainer runs it again.

## What the lines contain

| Event | Fields | Written by |
| --- | --- | --- |
| `krusgraph.tool_call` | `tool`, `outcome` (`ok` or the error's `kind`), `ms`, `dry_run` for the creating tools, `org` (16 characters of SHA-256 of salt + tenant id, only with `KRUSGRAPH_USAGE_SALT`) | `fabric_backend/usage.py`, one per tool call |
| `krusgraph.page_view` | `path`: one of `/`, `/check`, `/start`, `/partners` | the server, when it serves the page as HTML |
| `krusgraph.check` | `step`: `loaded` (the engine started in the visitor's browser) or `done` (a check finished) | `/check`, as an image request to `/check/event?e=…` |

Never content, files, file names, workspace, table or column names, queries, results, user ids, e-mail or IP
addresses. In these lines organisations are only the salted hash; without the salt there is no `org` and that count is 0. The
row per organisation, off by default, is described [at the end](#which-organisations-have-used-it-adminorganisations).

Reading the numbers:

- Pages are served with `Cache-Control: max-age=300`: a visitor who reloads within five minutes is often not counted again.
- Search engines and other robots count as page views; the line has no user agent to tell them apart.
- The `/check` events need the visitor's browser to load the image; a blocker can stop them.
- If the table in your workspace is `ContainerAppConsoleLogs` (without `_CL`), the columns are `Log` and `ContainerAppName`.

## Calls per day (and how many ended in an error)

```kusto
ContainerAppConsoleLogs_CL
| where TimeGenerated > ago(30d) and ContainerAppName_s == "krusgraph" and Log_s startswith "{\"event\":\"krusgraph."
| extend e = parse_json(Log_s) | extend ev = tostring(e.event)
| where ev == "krusgraph.tool_call"
| summarize ["calls"] = count(), ["errors"] = countif(tostring(e.outcome) != "ok") by ["day"] = startofday(TimeGenerated)
| order by ["day"] asc
```

## Per tool: calls, errors, median and 95th percentile

```kusto
ContainerAppConsoleLogs_CL
| where TimeGenerated > ago(30d) and ContainerAppName_s == "krusgraph" and Log_s startswith "{\"event\":\"krusgraph."
| extend e = parse_json(Log_s) | extend ev = tostring(e.event)
| where ev == "krusgraph.tool_call"
| summarize ["calls"] = count(), ["errors"] = countif(tostring(e.outcome) != "ok"), ["p50_ms"] = percentile(toint(e.ms), 50), ["p95_ms"] = percentile(toint(e.ms), 95) by ["tool"] = tostring(e.tool)
| order by ["calls"] desc
```

## Errors per `kind` (the column is `error_kind`)

```kusto
ContainerAppConsoleLogs_CL
| where TimeGenerated > ago(30d) and ContainerAppName_s == "krusgraph" and Log_s startswith "{\"event\":\"krusgraph."
| extend e = parse_json(Log_s) | extend ev = tostring(e.event)
| where ev == "krusgraph.tool_call" and tostring(e.outcome) != "ok"
| summarize ["calls"] = count() by ["error_kind"] = tostring(e.outcome)
| order by ["calls"] desc
```

## Totals: response time, distinct organisations (salted hash), and the share ending in consent, no_access, rate_limited

```kusto
ContainerAppConsoleLogs_CL
| where TimeGenerated > ago(30d) and ContainerAppName_s == "krusgraph" and Log_s startswith "{\"event\":\"krusgraph."
| extend e = parse_json(Log_s) | extend ev = tostring(e.event)
| where ev == "krusgraph.tool_call"
| summarize ["calls"] = count(), ["p50_ms"] = percentile(toint(e.ms), 50), ["p95_ms"] = percentile(toint(e.ms), 95), ["orgs"] = dcountif(tostring(e.org), isnotempty(tostring(e.org))), ["consent"] = countif(tostring(e.outcome) == "consent"), ["no_access"] = countif(tostring(e.outcome) == "no_access"), ["rate_limited"] = countif(tostring(e.outcome) == "rate_limited")
```

## Page views for /, /check, /start, /partners

```kusto
ContainerAppConsoleLogs_CL
| where TimeGenerated > ago(30d) and ContainerAppName_s == "krusgraph" and Log_s startswith "{\"event\":\"krusgraph."
| extend e = parse_json(Log_s) | extend ev = tostring(e.event)
| where ev == "krusgraph.page_view"
| summarize ["views"] = count() by ["path"] = tostring(e.path)
| order by ["views"] desc
```

## /check: engine loaded and check done

```kusto
ContainerAppConsoleLogs_CL
| where TimeGenerated > ago(30d) and ContainerAppName_s == "krusgraph" and Log_s startswith "{\"event\":\"krusgraph."
| extend e = parse_json(Log_s) | extend ev = tostring(e.event)
| where ev == "krusgraph.check"
| summarize ["events"] = count() by ["step"] = tostring(e.step)
```

## Daily counts and /metrics

Since round UM1 (18 November 2026) the server also keeps anonymous counts per UTC day (`fabric_backend/usage_metrics.py`),
so usage can be read without Log Analytics. They are shown at `/metrics`, for the operator only.

**What is counted, per UTC day.** Distinct organisations (the Entra tenant id as a salted hash: HMAC-SHA256 with
`KRUSGRAPH_USAGE_SALT`, 16 hex characters, never the id); distinct signed-in users (a salted hash of tenant and object
id, used only to count them); MCP sessions (the `initialize` requests to `/mcp`, `/mcp/connect` and `/mcp/read`; only `/mcp` before 28 December 2026); the MCP client's name if the client
sends one in `initialize` (`clientInfo.name`, such as `claude-ai` or `cursor`; anything else than a short plain name is
counted as `(other)`); tool calls per tool name; errors per tool and error kind; Fabric workload API calls per route and
how many answered with an error. Without `KRUSGRAPH_USAGE_SALT` no hash is made and organisations and users are not
counted.

**What is never kept.** User names, e-mail addresses, IP addresses, user agents, workspace, item, table or column names,
row values, prompts, tool arguments or tool answers. The tool's answer is read only for its error kind; the MCP request
body only for `method` and `clientInfo.name`.

**Where and how long.** In the Azure table the client registration already uses (`KRUSGRAPH_REGISTRATION_STORE`, the
container app's managed identity), under its own PartitionKey `usage`: no new Azure resource or role. Each replica
writes one row per day with its own totals, at most once a minute, and the page adds the rows up, so restarts and a
second replica are covered. Without that table the counts are in memory only and the page says "since the last
restart". The salted hashes are kept 35 days (enough for a 30-day distinct count); then the day keeps only the numbers.
Daily numbers are deleted after 400 days.

**The page.** `GET /metrics` with `Authorization: Bearer <KRUSGRAPH_METRICS_TOKEN>`: HTML for a browser, JSON with
`?format=json`, and for any other client usage.py's Prometheus text as before (`?format=prometheus` forces it). In a
browser without the header, `/metrics` shows a form; the token typed there is sent in the POST body, never in the
address. 404 when `KRUSGRAPH_METRICS_TOKEN` is unset (or shorter than 32 characters), 401 for a wrong token; the
comparison is constant-time. The page loads no script and nothing from elsewhere, and no page of the site links to it.

**Switching it off.** `KRUSGRAPH_METRICS=off` counts nothing and writes nothing (the per-call console line
`krusgraph.tool_call` and the Prometheus totals stop too); the page still shows what was stored before.

## Which organisations have used it: /admin/organisations

Off by default (round ORGLOG1, 29 December 2026). `/metrics` counts organisations as hashes, so it cannot say who they are or how
far each got. With `KRUSGRAPH_ORG_LOG=1` the server also keeps one row per organisation (`fabric_backend/org_log.py`). The order
for turning it on is in [OPERATIONS.md](OPERATIONS.md), section 3: the privacy text live first, then the switch.

**What is counted.** Sign-ins and tool calls at `/mcp`, `/mcp/connect`, `/mcp/read` and `/app`, and in the Krusgraph item in
Fabric. For the item, each request that ran, or that the licence check refused, is a call; its status polling, its sign-in check
and rate-limited requests are not. A tool that another tool runs is a call too, as on `/metrics`. A
connection that never signs in, and a sign-in that was refused, has no organisation and
is not counted, so the MCP sessions of `/metrics` can be more than the organisations here explain.

**What the page shows, per organisation.**

| Column | Meaning |
| --- | --- |
| Organisation | the name the operator typed, and the Entra tenant id. Names are never looked up |
| Latest day, First day | UTC days with a sign-in or a call. The newest activity comes first |
| Days active | how many different days |
| Tool calls | how many since the row began |
| People, 30 days | how many different people, never who |
| How far | the furthest of: first sign-in, first tool call without an error, first `validate_plan` (or Check in the item), first create in Fabric. **Edit** shows the day of each |
| Latest call's error | the error's kind when the latest call written ended in one (`consent`, `capacity`, ...), else "none" |

The guided path's own check (`start`, also on `/app`) is a tool call and not the step "First validate_plan": that is the
`validate_plan` tool or the item's Check.

**Calls the usage record has no `org` for.** The `krusgraph.tool_call` line, and the organisations of `/metrics`, know only the
sign-in on the MCP request. A tool that `/app` runs for the signed-in person (`start`, the creates) or that the Fabric item runs
(`create_*`) has none, and neither do the two Qlik drafts, so those lines have no `org`. This log counts them: `/app`'s under the
session's tenant, the item's once by its request, the Qlik drafts by their request's sign-in. A call with no sign-in at all is on the line **Not signed in**, never
guessed; the hosted addresses refuse such a call before a tool runs, so there the line should stay at 0.

First days that other rows already hold (the onboarding funnel, the activity days of a subscription or trial) are used when
they are earlier. Organisations that used Krusgraph before the switch was turned on, and not since, are not listed: `/metrics`
kept only hashes of them.

**The page.** The same form and token as `/admin/customers`: 404 without `KRUSGRAPH_METRICS_TOKEN`, 403 without the token. While
the switch is off the address is an unknown address like any other. As JSON:
`curl -s -H "Authorization: Bearer $TOKEN" https://$DOMAIN/admin/organisations?format=json`. **Edit** on a row types a name or
ticks **Ours**; `KRUSGRAPH_ORG_LOG_OURS` (tenant ids separated by commas) marks several without a tick, also before their
first call. Our own organisations are listed apart and left out of the totals. The buttons post a key derived from the
token and the day, never the token. With the token: `-d "action=save&tenant=<id>&name=<name>&ours=1"` (without `ours` the mark is
cleared).

**Deleting.** **Edit** → tick the box → **Delete** removes the organisation's row and its onboarding days at once (with the
token: `-d "action=delete&tenant=<id>&confirm=1"`). A subscription, trial or invoice row is not touched. A second replica can
still hold up to five minutes of calls and write them after the deletion: look again after five minutes. If the organisation
calls again, a new row starts. For an organisation that objects to being counted, first add its tenant id to
`KRUSGRAPH_ORG_LOG_SKIP` (App setting, mode `add`), then delete its row: it can still use Krusgraph and is never counted. **Delete every row** at the bottom
empties the log before the switch is turned off.

**How long.** A row is deleted 180 days after the organisation's latest day: long enough that an organisation that tried
Krusgraph and comes back within half a year is recognised, and no longer. Each person's hash is deleted 30 days after that
person's latest day, the trial's window. A sweep on each replica does both every six hours, while the switch is on.
`tools/table_backup.py` leaves the rows out, so a deleted row does not live on in a backup.

**Where, and how often.** The table of the trials and subscriptions (`KRUSGRAPH_ENTITLEMENTS_TABLE`), PartitionKey `orglog`: no
new Azure resource or role. Each replica adds up in memory and writes an organisation's row at most once in five minutes. It adds
to what the row holds, with the row's etag, so two replicas do not lose each other's counts. A table that cannot be reached
never stops a call; the numbers wait in memory, and are lost if the replica stops before the table is back.

**What is never kept.** A user id, a person's name or e-mail address, an IP address, a time of day (Azure stamps each row with
the time it was last written), a workspace, item, table or column name, a row value, a prompt, a tool argument or an answer. No
log line names a tenant id.
