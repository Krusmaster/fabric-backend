# Operations: limits, Key Vault, usage statistics, health, alerts, client sign-in, version tags, doctor, budget, backup and continuity

Everything here is run by the maintainer in Azure Cloud Shell (Bash), from a checkout of this repository with
`deploy/krusgraph.json` in place (or built from the running app with `--from-azure`, section 0). The hosted service
itself deploys from `main` ([AUTO-DEPLOY.md](AUTO-DEPLOY.md)). The steps you run by hand here were written on 26 October
2026 from the source of azure-cli (commit 003e032) and the application-insights extension (commit 40c323a), not against
a live subscription; the server code is unit-tested, and a section says so where a step has still not been run. Run the
steps in order; each one can be run again.

The variables used below (adjust to `deploy/krusgraph.json`):

```bash
RG=rg-krusgraph; LOC=swedencentral; ENV=cae-krusgraph; APP=krusgraph; DOMAIN=krusgraph.com
LAW=log-krusgraph; APPI=appi-krusgraph; AG=ag-krusgraph; EMAIL=<the address that gets the alerts>
```

## 0. Deploy this version

The limits, `/health`, `/metrics`, the usage lines and the Key Vault support are in the server image:

```bash
git pull
bash deploy/krusgraph.sh --update
curl -s https://$DOMAIN/health                       # {"status":"ok"}
```

From a temporary Cloud Shell (no storage, so no `deploy/krusgraph.json`, and a default subscription that is not the
one Krusgraph runs in), paste this block instead:

```bash
git clone https://github.com/Krusmaster/fabric-backend && cd fabric-backend &&
bash deploy/krusgraph.sh --from-azure --update &&
curl -s https://krusgraph.com/health
```

`--from-azure` reads the configuration from the container app that already runs (the one with `krusgraph` in its
name), shows it and saves it as `deploy/krusgraph.json` when that file is missing (an existing one is replaced only
with `--overwrite-config`). With it, `--update` changes the image and `KRUSGRAPH_BUILD` and nothing else: the other
environment variables and `min_replicas` stay as the app has them, and no secret is read, written or shown. If the app
is in another subscription, the script searches the others, stops without changing anything and prints
`az account set --subscription <id>`: run that line as printed, then, still in `fabric-backend`,
`bash deploy/krusgraph.sh --from-azure --update && curl -s https://krusgraph.com/health`. An app without `krusgraph`
in its name is given with `--app <name> --resource-group <group>`. Unit-tested against a faked `az`
(`tests/test_deploy_from_azure.py`), not yet run against Azure.

## 1. Fair-use limits (on by default)

Signed-in calls are limited per user (`oid`) and per organisation (`tid`); a refused call answers
`kind: rate_limited` with `retry_after` (seconds) and runs nothing. Only tool calls count; `initialize`,
`tools/list`, the site and the 401 sign-in challenge are never limited. Defaults, per replica:

| Scope | Default | Variable |
| --- | --- | --- |
| user | 30 calls per minute, 600 per hour | `KRUSGRAPH_RATE_USER="30/minute,600/hour"` |
| organisation | 120 calls per minute, 3000 per hour | `KRUSGRAPH_RATE_ORG="120/minute,3000/hour"` |
| all | on | `KRUSGRAPH_RATE_LIMITS=0` turns them off |

To change them (a malformed value stops the new revision at startup, and the old one keeps serving):

```bash
az containerapp update -n $APP -g $RG --set-env-vars KRUSGRAPH_RATE_USER="60/minute,1000/hour"
```

With `maxReplicas` 2 a user can briefly reach twice the limit; the counters are in memory and start empty on a new
revision.

### 1.1 The Fabric editor's API, `/workload/v1/*` (round SEC4a, on by default)

Every signed-in request to the editor's API passes three limits per user (tenant and `oid`) and per organisation
(`tid`) before its body is read (`fabric_backend/workload_limits.py`). A request over a limit runs nothing and answers
HTTP 429 with `kind: rate_limited`, `retry_after` (seconds) and a `Retry-After` header, the shape the MCP tools use. A
place is given back when the call or the background operation ends: answered, failed or timed out. Per replica, in
memory, under salted hashes of the ids.

| Limit | Default | Variable | Why this number |
| --- | --- | --- | --- |
| requests per user | 300 per minute, 6000 per hour | `KRUSGRAPH_WORKLOAD_RATE_USER` | the editor reads each running step on a schedule (0.3, 0.7, 1, 1.5, 2, 3 s, then every 5 s; `engineClient.ts` `OPERATION_POLL_MS`); a Create of four steps at once (`CREATE_AT_ONCE`) read for a whole hour, with a review, a check and a dry run before it, is about 3,000 requests in that hour and at most a few dozen in a minute |
| requests per organisation | 1200 per minute, 30000 per hour | `KRUSGRAPH_WORKLOAD_RATE_ORG` | four such people of one organisation at the same time |
| calls answered at once, per user | 12 | `KRUSGRAPH_WORKLOAD_CALLS_USER` | of the server's 40 request threads; the editor has at most four reads of its steps and a page's two or three reads open at once |
| calls answered at once, per organisation | 24 | `KRUSGRAPH_WORKLOAD_CALLS_ORG` | leaves 16 of the 40 threads to other organisations |
| background operations running, per user | 8 | `KRUSGRAPH_WORKLOAD_OPS_USER` | a Create runs at most four steps at once; twice that, for a review or a check in a second tab |
| background operations running, per organisation | 16 | `KRUSGRAPH_WORKLOAD_OPS_ORG` | of the 24 operation threads per replica (`operations.MAX_THREADS`), so one organisation never takes them all |
| all of them | on | `KRUSGRAPH_WORKLOAD_LIMITS=0` (or `off`) turns them off | |

The check's statements sent ahead four at a time (PERF1, `perf1.WORKERS`) run inside one request and are not counted
again. `tests/test_sec4a_workload_limits.py` replays the editor's own sequence (open, review, check, dry run, a Create
of four steps at once, every step read until it ends) and an hour of reads on the editor's schedule with these defaults,
and neither is refused. The variables are read when the server starts; a value that is not a whole number of 1 or more
(or a rate `limits.parse` cannot read) stops it at startup with the variable's name, as `KRUSGRAPH_RATE_USER` does.

## 2. The client secret in Azure Key Vault (optional)

Today `ENTRA_CLIENT_SECRET` is a secret of the container app. With Key Vault, the server reads it at the first
sign-in exchange with the container app's managed identity (the user-assigned identity the app already uses to pull
images), keeps it in memory for an hour, and reads it again at once if Entra says it is wrong or expired. Without
the setting, the server works exactly as before.

1. Pick a vault name (globally unique, 3–24 letters, digits and hyphens) and put it in `deploy/krusgraph.json`:
   `"key_vault": "kv-krusgraph-<something>"`.
2. Run the step. It creates the vault with RBAC if it does not exist (tagged `managed-by=krusgraph-deploy`), gives
   you "Key Vault Secrets Officer" and the app's identity "Key Vault Secrets User" on that vault only, asks for the
   client secret's **value** (hidden, as in the first deployment), stores it as `entra-client-secret`, and sets
   `ENTRA_CLIENT_SECRET_KEYVAULT_URI` and `AZURE_CLIENT_ID` on the app:

   ```bash
   bash deploy/krusgraph.sh --key-vault
   ```

3. Check it: in Claude, open the Krusgraph connector and run `list_workspaces`. A wrong setup answers
   `kind: server_config` with the reason ("needs the role 'Key Vault Secrets User'", "no such secret", …).
4. Only after step 3 works, remove the old copy from the container app (the server no longer reads it):

   ```bash
   az containerapp update -n $APP -g $RG --remove-env-vars ENTRA_CLIENT_SECRET
   az containerapp secret remove -n $APP -g $RG --secret-names entra-secret
   ```

Rotating later: create a new client secret in Entra, run `bash deploy/krusgraph.sh --key-vault` again with the new
value (a new version of the same Key Vault secret), and give Anthropic the new value for the directory listing; the
server picks it up within the hour, or at once when Entra rejects the old one. Delete the old secret in Entra last.
A full deployment run (`deploy/krusgraph.sh` without a flag) puts a container-app secret back; repeat step 4 after one.

## 3. Usage statistics

Each tool call writes one JSON line on stdout and nothing else:

```json
{"event":"krusgraph.tool_call","tool":"plan_backend","outcome":"ok","ms":2140}
{"event":"krusgraph.tool_call","tool":"create_views","outcome":"consent","ms":830,"dry_run":false}
```

`outcome` is `ok` or the error `kind`. With a salt configured (below) a line also carries `org`, a 16-character
salted SHA-256 hash of the tenant id. Never user ids, names, IP addresses, workspace/table/column names, queries or
results (`fabric_backend/usage.py`; a test checks it). `/privacy` describes exactly this, and changes with the
settings below.

The Container Apps environment was created with `--logs-destination none`, so until this is switched on these lines
are only in the live console stream, and `/metrics` starts from zero at every restart. The site writes two more kinds
of line, with nothing else in them: `{"event":"krusgraph.page_view","path":"/check"}` when `/`, `/check`,
`/start` or `/partners` is served, and `{"event":"krusgraph.check","step":"loaded"}` / `"step":"done"` from `/check`
(an image request carrying only the step; `/check` still sends no file, file name, table or column name).

To keep all of them in Log Analytics (n39):

1. In `deploy/krusgraph.json` set both keys, then run the update. The server is told first (so `/privacy` says the logs
   are kept for 30 days and the per-request access line with IP addresses is switched off), then the script creates
   the workspace in the same resource group and region if it is missing, sets its retention to `log_retention_days`
   (30 to 730), and points the environment at it:

   ```json
   "log_retention_days": 30,
   "log_analytics_workspace": "law-krusgraph"
   ```

   ```bash
   bash deploy/krusgraph.sh --update
   curl -s https://$DOMAIN/privacy.md | grep -A2 "Logs"     # "... deleted after 30 days"
   ```

   `bash deploy/krusgraph.sh --log-analytics` runs only the Log Analytics part. Every step is rerunnable: an existing
   workspace is kept (its retention corrected if it differs), and the environment is changed only when it does not
   already send to that workspace. Without `log_analytics_workspace` nothing about logs changes, and no run of the
   script ever sets the destination back to `none`; switching it off is a manual `az containerapp env update
   --logs-destination none`.

2. What the script runs, for reference or to do it by hand:

   ```bash
   az monitor log-analytics workspace create -g $RG -n $LAW -l $LOC --retention-time 30 --tags managed-by=krusgraph-deploy
   LAW_ID=$(az monitor log-analytics workspace show -g $RG -n $LAW --query customerId -o tsv)
   LAW_KEY=$(az monitor log-analytics workspace get-shared-keys -g $RG -n $LAW --query primarySharedKey -o tsv)
   az containerapp env update -n $ENV -g $RG --logs-destination log-analytics --logs-workspace-id $LAW_ID --logs-workspace-key $LAW_KEY
   ```

   Source: Microsoft Learn, *Log storage and monitoring options in Azure Container Apps*
   (<https://learn.microsoft.com/azure/container-apps/log-options>): the destination is set with `--logs-destination`
   (`log-analytics`, `azure-monitor` or `none`) on the environment's create and update commands, with the workspace's
   customer id and shared key for `log-analytics`. The page could not be opened from the session that wrote this (its
   network did not reach learn.microsoft.com; the statement is from the page's search summary), so check
   `az containerapp env update --help` once in Cloud Shell before the first run: it should list `--logs-destination`,
   `--logs-workspace-id` and `--logs-workspace-key`.

   Cost. Log Analytics (Analytics logs, pay-as-you-go) bills per GB ingested; the first 5 GB per billing account and
   month are free, 31 days of retention are included, and queries are free. Source: Azure Monitor pricing
   (<https://azure.microsoft.com/pricing/details/monitor/>); the list price there was about USD 2.30 per GB outside
   the free 5 GB when this was written, but the page itself could not be opened from this session, so read the Sweden
   Central price on that page. At the current volume the estimate is **0 kr a month**: there are no stored numbers
   yet, so as an upper bound, one usage line is about 100 bytes and Container Apps adds some metadata per line, so even
   10 000 tool calls and page views a day (far above today) are roughly 10–30 MB a day, under 1 GB a month, inside the
   free 5 GB. The platform's system log (start and stop of replicas) adds a little more. With retention at 30 days
   (≤ 31) there is no retention charge. Set a daily cap if you want a hard ceiling:
   `az monitor log-analytics workspace update -g $RG -n $LAW --quota 0.5` (GB per day).

   **Confirm it live (WB8, requirement 2.4: logs, with the request's id, kept at least 30 days).** In Cloud Shell:

   ```bash
   az monitor log-analytics workspace show -g $RG -n $LAW --query retentionInDays -o tsv          # 30 or more
   az containerapp env show -n $ENV -g $RG --query properties.appLogsConfiguration.destination -o tsv   # log-analytics
   curl -s https://$DOMAIN/it | grep -o "deleted after [0-9]* days"                                 # the same number
   ```

   **Find one request by its reference.** Every line the workload engine writes for a request carries `cid`, the id
   the editor sent in `x-krusgraph-correlation-id` (or a new one), and every error answer carries it as
   `correlation_id`; the editor shows it as *Reference for support*. Fabric's own `ActivityId` and `RequestId`, when
   Fabric sends them, are logged beside it (`event: fabric_ids`). In the workspace, Logs:

   ```kusto
   ContainerAppConsoleLogs_CL
   | where TimeGenerated > ago(30d) and Log_s has "<the reference>"
   | project TimeGenerated, Log_s
   | order by ["TimeGenerated"] asc
   ```

   The table and column names are those of Container Apps' Log Analytics destination; if the workspace shows the
   newer `ContainerAppConsoleLogs` table instead, use it with its `Log` column.
   What to read in the result, and what to do when nothing comes back: section 4.1.

3. Optional, to count organisations: a salt the server keeps as a container-app secret.

   ```bash
   az containerapp secret set -n $APP -g $RG --secrets usage-salt=$(openssl rand -hex 32)
   az containerapp update -n $APP -g $RG --set-env-vars KRUSGRAPH_USAGE_SALT=secretref:usage-salt
   ```

   Keep the salt where it is: with it, a known tenant id can be hashed and compared; without it, the hashes say nothing.

4. Read the numbers: `bash deploy/usage-report.sh` prints the last 7 and 30 days, and `docs/USAGE.md` has every query
   (calls per day and tool, errors per kind, median and 95th percentile, organisations, consent / no_access /
   rate_limited, page views, /check). One of them, in the workspace (Logs, KQL):

   ```kusto
   ContainerAppConsoleLogs_CL
   | where ContainerAppName_s == "krusgraph" and Log_s startswith "{\"event\":\"krusgraph.tool_call\""
   | extend e = parse_json(Log_s)
   | summarize ["calls"] = count(), ["errors"] = countif(tostring(e.outcome) != "ok"),
               ["p50_ms"] = percentile(toint(e.ms), 50), ["p95_ms"] = percentile(toint(e.ms), 95)
       by ["tool"] = tostring(e.tool), ["day"] = bin(TimeGenerated, 1d)
   | order by ["day"] desc, ["calls"] desc
   ```

   Errors per kind: `| summarize ["calls"] = count() by ["tool"] = tostring(e.tool), ["error_kind"] = tostring(e.outcome)`.
   Organisations per week (with the salt): `| summarize ["orgs"] = dcount(tostring(e.org)) by ["week"] = bin(TimeGenerated, 7d)`.
   Quote every alias and `order by` column as `["..."]`: `kind`, `views` and `step` are reserved in KQL (SYN0002).
   The script needs the az extension `log-analytics` and adds it itself (`az extension add --name log-analytics --yes
   --only-show-errors`). The script's queries ran against the real workspace on 29 October 2026 with the maintainer's
   local fix; the committed fix (n42) has not run against Azure until the maintainer runs it again. If the table in your
   workspace is `ContainerAppConsoleLogs` (without `_CL`), the column is `Log` instead of `Log_s`.

`/metrics` (optional) serves the totals since the replica started in the Prometheus text format. It is a 404 unless a
token of 32 characters or more is set, and then answers only a request that carries it:

```bash
az containerapp secret set -n $APP -g $RG --secrets metrics-token=$(openssl rand -hex 32)
az containerapp update -n $APP -g $RG --set-env-vars KRUSGRAPH_METRICS_TOKEN=secretref:metrics-token
TOKEN=$(az containerapp secret show -n $APP -g $RG --secret-name metrics-token --query value -o tsv)
curl -s -H "Authorization: Bearer $TOKEN" https://$DOMAIN/metrics | head -20
```

With two replicas each one has its own totals; the Log Analytics query above is the complete picture.

**Suggested data products on open (PRESCAN1, off by default).** With `KRUSGRAPH_PRESCAN=1` an item without a source
reads the table and column names of its own workspace when opened (at most 10 sources and 300 tables per pass, no row
read or counted) and shows the suggested data products first; off, the route `/workload/v1/scan` does not exist and the
editor is as before. What it reads and stores: `docs/WORKLOAD-DEV.md` section 22. The server logs one line per pass
(event `prescan_pass`: counts and seconds, no names).

**The read-back's states in plain words (WORD2; on by default since APPDL1, 28 December 2026).** The text a person
reads from `verify_build` says "matches the dry run" for an item and "agrees with the rows" for a figure: the summary,
each item's line, the cards' labels and head ("All match the dry run", "Matches the dry run"), the line a card leaves
for the chat, and three more sentences that used the state's name (`apply_change`, the cross-schema rule X3, the SAP
pack's proposal table). The words say what was compared, and with what; they do not say that the data or the plan is
right. No field changes: `state` is still `verified`, `counts.verified` still counts it, and `check = 'proven'` in the
health table is untouched. With `KRUSGRAPH_PLAIN_STATES=0` (or `false`, `no`, `off`) the text says "verified" again, and
every answer and card is byte for byte as before WORD2. Read at every call for the answers and at start for the cards'
labels, so restart after changing it (`fabric_backend/plain_states.py`). The label beside each line in the Fabric
workload's read-back view follows the line it stands beside: "Matches" or "Verified".

**Quiet and stuck customers (RT1, off by default).** With `KRUSGRAPH_ACTIVITY_DATES=1` the server writes four days per
customer organisation into its existing Marketplace row, else its trial row (`first_check_at`, `first_create_at`,
`last_activity_at`, `last_create_at`; `fabric_backend/activity.py`); no row is created and nothing about who or what is
kept. Switch it on after `/privacy` with its *Activity dates* section is live. `/admin/customers` lists, by tenant id and
plan, active subscriptions without a check or Create in 30 days, purchases without the administrator's approval, a free
month without a first check, and `Suspended` subscriptions. It takes the same token as `/metrics` (404 without the
setting, 403 without the token): in a browser, type the token into its form; otherwise
`curl -s -H "Authorization: Bearer $TOKEN" https://$DOMAIN/admin/customers`. It sends nothing; a contact is a person's
decision.

**Which organisations have used it (ORGLOG1, off by default).** With `KRUSGRAPH_ORG_LOG=1` the server keeps one row per
organisation that signs in, by its Entra tenant id, and shows the rows at `/admin/organisations`: first and latest day, days
active, tool calls, how far it got, the latest call's error kind and the number of people in the last 30 days
(`fabric_backend/org_log.py`). The page has the form and token of `/admin/customers`. On it the operator types a name for an
organisation, marks their own, which are left out of the totals, and deletes a row. What is counted and kept:
[USAGE.md](USAGE.md#which-organisations-have-used-it-adminorganisations). Turn it on in this order:

1. `KRUSGRAPH_ENTITLEMENTS_TABLE` is set (without a table nothing can be kept, and the page says so), and so is
   `KRUSGRAPH_METRICS_TOKEN`. To count people, one of `KRUSGRAPH_USER_HASH_SALT` and `KRUSGRAPH_USAGE_SALT`.
2. `/privacy` is live with its section *Organisations that use the service*. While the switch is off it says "This
   list is not switched on yet".
3. **Actions** → **App setting** → `KRUSGRAPH_ORG_LOG`, mode `set`, value `1`. That makes a new revision. `/privacy` then says
   "This list is switched on", and `/it`, `/trust` and the docs name the row.
4. Open `/admin/organisations`, type the names, and mark your own there or with `KRUSGRAPH_ORG_LOG_OURS`
   (App setting, mode `add`, one tenant id at a time, or `set` with all of them separated by commas).

To turn it off: first **Delete every row** at the bottom of the page, then set the variable to `0` or an empty value. The sweep
that deletes old rows runs only while the switch is on, so rows left behind would stay.

**An ontology's graph, said as far as it was read (ONTO2, off by default).** With `KRUSGRAPH_ONTOLOGY_HONEST_CHECK=1`
two answers of `verify_build`'s graph check for an ontology change. A graph item whose name contains the ontology's
name is `not checked` where it is `verified` today: the name was matched in the workspace's item list and nothing of the
graph was read. No graph item in the workspace is `not checked`, with a note that the graph is optional, where it is
`differs` with the fix "Build the ontology's graph" today; Microsoft Learn says Fabric builds a graph only when a person
chooses it (https://learn.microsoft.com/en-us/fabric/iq/ontology/how-to-use-ontology-graph, read 25 December 2026). With
the setting on, an ontology's line is therefore `not checked` at best, also when its definition is as the dry run, and
`counts` and the summary follow the lines. The definition's own comparison and the two other graph answers keep their
state and words; when graph items exist but none carries the ontology's name, the fix is "Check the ontology's graph
(optional)", pointing to Home > Manage > Graph in the ontology, where Learn says the graph is materialized and refreshed
(ONTO4). With the setting on, a graph item counts as the ontology's only when its name is the ontology's name, or that
name, a separator and `graph` or `graphmodel`, without regard to letter case, so the graph of `shop_ontology_2` is no
longer taken for `shop_ontology`'s; how Fabric names the graph is not on Learn, and the question is open in
`docs/LIVE-TEST.md` (ONTO5, `fabric_backend/ontology_graph_name.py`). Off, every answer is byte for byte as before. Read at every call (`fabric_backend/ontology_honest.py`); it
works beside `KRUSGRAPH_PLAIN_STATES`, which changes shown words only.

**Terms that end within 60 days (AR1).** The Marketplace row also keeps the end day and unit of each subscription's
current term (`term_end`, `term_unit`), read from the `term` that the resolve, Get subscription and the webhook already
carry; no new call or permission. `/admin/customers` lists active subscriptions whose term ends within 60 days, with
the tenant id, plan, term, end day and days left, marked "≤30 days" from 30 days on. One-month terms renew every month
and are not listed; with no end day from Microsoft, nothing is listed. The app does not know whether a customer is on
an introductory private offer: check that in Partner Center. The founder gives notice himself, 60 and 30 days before;
the app sends nothing. Rows written before AR1 get the end day at the next webhook for the subscription (`Renew` at the
latest).

**Renewal watch (RENEW1, off by default).** With `KRUSGRAPH_RENEWAL_WATCH=1` and `KRUSGRAPH_MARKETPLACE=1` the 6-hour sweep
asks Microsoft's Get subscription for each subscription the Marketplace rows do not hold as `Unsubscribed`, and reads the status, `autoRenew`, the
term's end day and `isFreeTrial` (`fabric_backend/renewal_watch.py`). Renewal off gives one founder event per subscription and
term, `renewal_off`: at once when the sweep has seen renewal on for that subscription before, otherwise 30 days before the
end, or 7 for a term of two months or less and for a free trial (`NOTICE_LONG`, `NOTICE_SHORT`). A first look or a late sweep
inside that window tells then. It goes on the channel of section 4 (the console line and the optional card), with the tenant id,
subscription id, plan, free trial or paid, end day and days left. On again clears it, with one `renewal_on_again` if the
notice had been sent. Off a second time in the same term gives no new event, but the page shows it. An answer without a clear `autoRenew` or end day, an
error or a throttle changes nothing; the next sweep asks again. `/admin/customers` lists them under *Renewal off*, and
**Draft mail** opens a mail in English and Swedish to copy. The name and address are blanks, and the app sends nothing to the
customer. Microsoft Learn says that renewal is off by default at purchase
(https://learn.microsoft.com/en-us/partner-center/marketplace-offers/pc-saas-fulfillment-life-cycle, read 29 December
2026), so the notice, the page and the draft say "turned off" only when renewal was seen on, and otherwise that it is off.
The page shows the state all the time, and whether the notice is sent or from which day it is due.
*Microsoft's last answer* on the same page shows our status beside Microsoft's, renewal, end day and "Last checked <day>",
and marks a subscription whose status differs or whose end day has passed. A mark closes nothing: access follows our row,
which the webhook changes, so look it up in Partner Center. Stored in the subscription's entry: Microsoft's last answer
(status, end day, renewal, day read), the end day it is off for, the day it was first seen, the day the notice is due,
the day renewal was first seen on, free trial or not, and which term was told. `/privacy` describes this, on or off (*When a subscription is not set to renew*). Read at every sweep and page view; the draft's address and the sweep's
start need a restart.

**Needs Fabric publishing (AU1).** With `KRUSGRAPH_MARKETPLACE=1` the engine answers a tenant with an active (`Subscribed`)
Marketplace subscription even when it is not on `workload_allowed_tenants` (`docs/WORKLOAD-PUBLISH.md`, A2). What stays
manual is Fabric's publish list, which the app cannot read: `/admin/customers` lists active subscriptions under *Needs
Fabric publishing* with the tenant id, plan and the day the subscription was first recorded (`since`, "not recorded" for
subscriptions recorded before AU1). Add the tenant on the workload's Publish tab, publish, then press **Marked
published** on its row; the day goes into the tenant's Marketplace row as `fabric_published_at` and the row moves to
*Marked published in Fabric* (**Clear the mark** undoes it). The buttons post a key derived from the token and the day,
never the token; with the bearer token, `curl -s -X POST -H "Authorization: Bearer $TOKEN" -d "tenant=<id>&published=1"
https://$DOMAIN/admin/customers` does the same. The app sends nothing.

## 4. Health and alerts

`/health` answers `{"status":"ok"}` without sign-in and says nothing else about the server (no version, no build, no
sign-in mode). `/healthz` stays as it is for the container probes and the deploy script's build check.

`/healthz` also names the git commit (HEALTH1, 24 December 2026): `"build"` is a hash of the image's source files
(`src-…`), which tells two revisions apart but not which commit runs, so the image build takes the checkout's `HEAD`
as the build argument `KRUSGRAPH_COMMIT` (`Dockerfile`; `build_image` in `deploy/azure_containerapp.py`) and
`/healthz` answers `"commit": "<40 hex characters>"` next to `"build"` (`fabric_backend/build_commit.py`). The value
is part of the image, not a setting on the container app, so a rollback to an earlier image shows that image's commit.
Without the argument, or with a value that is not a 40-character hex id, there is no `"commit"` key and the answer is
as before; an image built before this round has none. A checkout with uncommitted changes still reports its `HEAD`.
`/health` says nothing about either.

Two alerts, both to one action group that e-mails `$EMAIL`:

```bash
APP_ID=$(az containerapp show -n $APP -g $RG --query id -o tsv)
az monitor action-group create -n $AG -g $RG --short-name krusgraph --action email operator $EMAIL
AG_ID=$(az monitor action-group show -n $AG -g $RG --query id -o tsv)
```

**The server answers 5xx.** First check that the metric and its dimension have the names used below (the list should
contain `statusCodeCategory`), then create the rule:

```bash
az monitor metrics list-definitions --resource $APP_ID --query "[?name.value=='Requests'].dimensions[].value" -o tsv
az monitor metrics alert create -n krusgraph-5xx -g $RG --scopes $APP_ID \
  --condition "total Requests >= 3 where statusCodeCategory includes 5xx" \
  --window-size 5m --evaluation-frequency 1m --severity 1 --action $AG_ID \
  --description "Krusgraph answered three or more 5xx responses within five minutes"
```

**The server does not answer.** An Application Insights standard availability test calls `https://$DOMAIN/health`
every five minutes from three European locations; the alert fires when fewer than half of the results in five
minutes succeeded (two of three locations failing):

```bash
az extension add --name application-insights --upgrade --yes
az monitor app-insights component create --app $APPI -g $RG -l $LOC --kind web --application-type web --workspace $LAW
APPI_ID=$(az monitor app-insights component show --app $APPI -g $RG --query id -o tsv)
az monitor app-insights web-test create -n krusgraph-health -g $RG -l $LOC \
  --web-test-kind standard --defined-web-test-name krusgraph-health --synthetic-monitor-id krusgraph-health \
  --enabled true --frequency 300 --timeout 30 --retry-enabled true \
  --request-url https://$DOMAIN/health --http-verb GET --expected-status-code 200 \
  --ssl-check true --ssl-lifetime-check 14 \
  --locations Id=emea-nl-ams-azr --locations Id=emea-gb-db3-azr --locations Id=emea-fr-pra-edge \
  --tags "hidden-link:$APPI_ID=Resource"
az monitor metrics alert create -n krusgraph-down -g $RG --scopes $APPI_ID \
  --condition "avg availabilityResults/availabilityPercentage < 50" \
  --window-size 5m --evaluation-frequency 1m --severity 0 --action $AG_ID \
  --description "Krusgraph's /health failed from at least two of three locations"
```

The location ids are West Europe, North Europe and France Central as the availability-test documentation names them;
the portal lists the current ones under the test's Locations. The component needs the Log Analytics workspace from
step 3.2. Cost note: a test every five minutes from three places means a request every couple of minutes, so the
app will rarely scale to zero (the same effect as `"min_replicas": 1`); `--frequency 900` makes that rarer, at the
price of the first request after a quiet spell waiting for a cold start.

To test the alerts without breaking anything: `az monitor metrics alert show -n krusgraph-5xx -g $RG` shows the rule;
the action group's "Test" button in the portal sends a sample e-mail.

**The founder's trial notices (n213, `docs/BILLING-MODEL.md`).** With `KRUSGRAPH_TRIAL=1` the server writes one console
line per event, starting `{"krusgraph":"billing"`: `trial_started` (a new organisation's first call), `trial_ends_soon`
(7 days before a trial ends) and `plan_over_cap` (more users in 30 days than the plan covers). The lines carry the
tenant id, dates and counts, never a name or an e-mail address. SU1 (`fabric_backend/signup.py`, with
`KRUSGRAPH_SIGNUP=1`) adds `signup` (someone signed up on the website): the tenant id, the e-mail domain, the page the
form was on and the address with its local part masked (`a…@alpha.example`); the full address is only in the table
row (`docs/BILLING-MODEL.md`, section 7). SU2 adds `next` to that event (publish to the tenant in Fabric, then mark it
at `/admin/onboarding`) and the event `mail_failed` (an onboarding e-mail failed for good: tenant, step, reason, the
address masked; `docs/ONBOARDING-MAIL.md`). RENEW1 (`KRUSGRAPH_RENEWAL_WATCH=1`) adds `renewal_off` and `renewal_on_again`
(section 3, *Renewal watch*). The e-mails' own lines start `{"krusgraph":"mail"` and are not alerted. A log search alert on the Log Analytics workspace of
step 3.2 e-mails them through the same action group (`$AG_ID` above), checked every 15 minutes:

```bash
LAW_RES=$(az monitor log-analytics workspace show -g $RG -n $LAW --query id -o tsv)
az monitor scheduled-query create -n krusgraph-billing -g $RG --scopes $LAW_RES \
  --condition "count 'Billing' > 0" \
  --condition-query Billing="ContainerAppConsoleLogs_CL | where ContainerAppName_s == '$APP' and Log_s startswith '{\"krusgraph\":\"billing\"' | extend e = parse_json(Log_s) | project TimeGenerated, event = tostring(e.event), tenant = tostring(e.tenant), domain = tostring(e.domain), source = tostring(e.source), next = tostring(e.next), step = tostring(e.step), reason = tostring(e.reason), trial_ends = tostring(e.trial_ends), days_left = toint(e.days_left), plan = tostring(e.plan), users_30_days = toint(e.users_30_days)" \
  --window-size 15m --evaluation-frequency 15m --severity 3 --action-groups $AG_ID \
  --description "Krusgraph trial: a new organisation, a trial ending in 7 days, or a plan over its users"
```

`az monitor scheduled-query` needs the az extension `scheduled-query` (`az extension add --name scheduled-query
--yes`). If the table in your workspace is `ContainerAppConsoleLogs` (without `_CL`), use `ContainerAppName` and `Log`.
The rule has not been created against Azure in this round; `az monitor scheduled-query show -n krusgraph-billing -g $RG`
shows it once made. The e-mail says that the rule fired; the rows (the event, the tenant id, the dates) are in the
alert's "View query results". Optional, as in n200: the container-app secret `founder-webhook` (a Teams workflow or
Power Automate HTTP trigger; `bash deploy/krusgraph.sh --update --dry-run` prints the command) makes the server post the
same event as an Adaptive Card; the address is never logged.

### 4.1 Support: look up a Reference for support (requirement 2.4)

A person who writes to support from the Krusgraph editor in Fabric gives the id after *Reference for support* (the
editor's error bar, a Create card, or the line above the cards when several cards have the same error). It is the
request's correlation id: the engine writes it as `cid` on every line of that request, also on the lines a background
operation writes in its own thread, and puts it as `correlation_id` in every error answer (round AT1;
`tests/test_at1_support_reference.py`, `at1Reference.test.tsx`). Tested in code only; not yet looked up in the live
workspace.

1. Ask for the reference, roughly when it happened, and the error text as shown. The log has no table names, tokens or
   user names, and not Entra's AADSTS code: that code is only in the text the person saw.
2. In the Log Analytics workspace (Logs, KQL), with the reference in place of `<reference>`:

   ```kusto
   ContainerAppConsoleLogs_CL
   | where TimeGenerated > ago(30d) and Log_s has "<reference>"
   | extend e = parse_json(Log_s)
   | project TimeGenerated, ["event"] = tostring(e.event), ["route"] = tostring(e.route), ["error"] = tostring(e.error),
             ["error_kind"] = tostring(e.kind), ["status"] = tostring(e.status), ["http"] = tostring(e.http), Log_s
   | order by ["TimeGenerated"] asc
   ```

   If the workspace has the newer `ContainerAppConsoleLogs` table (without `_CL`), use it with its `Log` column.
3. Read the cause on one line:
   - `run_failed`: the route's work failed; `error` is the exception's type and `error_kind` the kind the editor showed
     (`mfa` means Microsoft Entra refused the on-behalf-of exchange for a multifactor or Conditional Access policy;
     `sign_in`, `consent`, `no_access` and the others as in `fabric_backend/errors.py`). One line per failed request.
   - `route_failed` or `op_failed`: the engine stopped on something it did not expect (the synchronous route or a
     background operation). The type is on the line; the message is not logged.
   - `route_answer` with `status` and no `run_failed`: the request was refused before any work (sign-in, origin, bad
     request, organisation not allowed, licence).
   - `op_done` with `http`: how a background operation ended. `fabric_ids`: Fabric's own `ActivityId` and `RequestId`,
     only on calls Fabric itself made.
4. No rows: the request is older than the retention (`https://krusgraph.com/it` shows the days); the console logs do
   not go to Log Analytics (the commands in section 3, step 2); or the request never reached the engine. The editor
   also shows a reference when no answer came back ("Failed to fetch", no answer in time) or when a background
   operation was lost; then the log may have no line, or only the lines written before the replica stopped.

Nothing here changes Azure. Reading the workspace needs the operator's own Azure sign-in.

### 4.2 The guided chat at `/app` for everyone who can sign in (round APMKT1, 21 December 2026)

The founder's decision of 21 December 2026: "/app works for everyone who can sign in: we can find relationships in the
data, but not create anything." In the site's words: find the relationships in your data for free; create with a
subscription or trial. The code is `fabric_backend/guided_app.py` (`open_to_all`, `admitted`, `write_refusal`).

The switch is `KRUSGRAPH_APP_OPEN`, **on by default** since round APOPEN1 (22 December 2026, the founder's decision
"/app can be used by everyone, and everything after the dry run can be done the same way as in the MCP server and the
workload"): unset, empty, `on`, `1`, `true` or `yes` opens it; `off`, `0`, `false` or `no` closes it to everyone but
`KRUSGRAPH_APP_TENANTS`, and so does any other value (a typo never opens more than meant). It is read on every
request. A new organisation needs no step of the operator's: its people sign in with a work account (an administrator
consents once where the organisation requires it; `/app/callback` says how), and its subscription or trial decides
Create. `KRUSGRAPH_BLOCKED_TENANTS` (round SEC3) still ends a blocked tenant's sessions and refuses its sign-ins.
A tenant the operator already allows elsewhere gets in the same way, also while the switch is `off`, with no list of
`/app`'s own: one on `KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS` (the Fabric workload, read through
`tenant_access.listed_tenants`), on `ENTRA_ALLOWED_TENANTS` (the hosted MCP server, as the Entra configuration reads it)
or with an active Marketplace subscription (`tenant_access.subscribed`). Its Create is decided as for everyone else (the
MCP creating tools' decision), not ungated as for `KRUSGRAPH_APP_TENANTS`; `KRUSGRAPH_BLOCKED_TENANTS` wins over every
list and the switch (`guided_app.admitted`, `known_tenants`).

| Who | `/app` opens? | Reading: workspace, source, map, check, Decide, dry run, drafts | Writing to Fabric (Create, shortcuts, a run or refresh, Reject, Undo) |
| --- | --- | --- | --- |
| a tenant on `KRUSGRAPH_APP_TENANTS` | yes | yes | yes, not gated by billing, as before |
| any other work account the server's sign-in accepts, switch on | yes | yes; starts no trial, asks billing nothing | only when the MCP creating tools would allow it (`server.create_gate`): see below |
| the same, switch `off` | no (the site's 404) | — | — |
| a personal Microsoft account (MSA) | no | — | — |

For a tenant not on the list, a write to Fabric from `/app` (`/app/api/build`'s `confirm`, `create`, `shortcuts_create`;
`/app/api/care`'s `confirm`, `reject`, `undo_confirm`) with `KRUSGRAPH_TRIAL=1` is answered by `billing.decide`, with `product` `"app"`:

| `billing.decide` | The write |
| --- | --- |
| never seen | allowed: this first write starts the organisation's 30-day trial (billing.py's first use) |
| `trial` (running), `subscribed`, `exempt` (the publisher's tenant, `KRUSGRAPH_TRIAL_EXEMPT_TENANTS`) | allowed |
| `ended` (trial over, no active subscription; `Suspended` and `Unsubscribed` count as none) | refused |
| the store cannot be read | refused, "try again in a minute" |
| billing off (`KRUSGRAPH_TRIAL` not `1`) | refused: nothing can say whether there is a subscription or a trial |

With `KRUSGRAPH_TRIAL` not `1` and `KRUSGRAPH_ENTITLEMENTS=1` (the go-live, `docs/MARKETPLACE-GO-LIVE.md` phase B), the
write is answered instead by the paid-feature check the MCP creating tools use (`entitlements.check` with
`dry_run=false`, round APSUB1; since round APOPEN1 for the MCP tool of each item the write builds, from the workload's
own map `workload_api.KINDS`: Create's confirm asks for every item of the dry run, one item's Create for that item, and
the other writes for `create_backend`, as the workload's `/build`): allowed for a tenant with an active Marketplace subscription (with
`KRUSGRAPH_MARKETPLACE=1`) or an entitlement row, refused otherwise and when the subscription cannot be read. Only with
both `KRUSGRAPH_TRIAL` and `KRUSGRAPH_ENTITLEMENTS` off (a dev or demo server) is every write refused as in the last row.
`/app` and the MCP creating tools come to the same answer for the same tenant in every combination of these switches
(`tests/test_apsub1_app_matches_mcp.py`), apart from the list above, which only `/app` reads.

A refusal is HTTP 402 with `kind: upgrade`, in plain words, starting "Finding the relationships in your data stays
free", with the Marketplace offer link (`upgrade_url`), which the page shows as "Subscribe through Microsoft
Marketplace". No price is named. Nothing behind the gate runs. The Lifecycle view's Reject and Undo and the care
endpoint's run and refresh are gated here too, although the workload leaves them open after the trial: in `/app` a
tenant without a subscription or trial changes nothing in Fabric.

Every other `/app` lock stays: the server's own sign-in (the tenant rules of the MCP server apply), PKCE, the `__Host-`
session cookie, this site's Origin and JSON only, the rate limits per person (round SEC2), at most five sessions per
person, `no-store` and `noindex`. Round APOPEN1 adds, before `/app` opens to everyone (SEC2's open decision D4):

| Limit | Default (`guided_app.py`) | Override | Refused call |
| --- | --- | --- | --- |
| per organisation (tenant), every `/app` API call | `ORG_RATE` = 600/minute, 12000/hour | `KRUSGRAPH_APP_RATE_ORG` (e.g. `300/minute,6000/hour`) | 429, `kind: rate_limited`, `retry_after` (as the MCP tools' `limits.answer`) |
| `/app` API calls in flight per tenant | `INFLIGHT_TENANT` = 8 | `KRUSGRAPH_APP_INFLIGHT_TENANT` | 429, `kind: rate_limited`, `retry_after` 5, `Retry-After` header |
| `/app` API calls in flight in all | `INFLIGHT_TOTAL` = 48 (three times the page's 16 threads) | `KRUSGRAPH_APP_INFLIGHT_TOTAL` | the same |

The per-person limits answer in the same shape now (`retry_after`). The overrides are read when the server starts; a
value that cannot be read stops it, as `KRUSGRAPH_RATE_USER` does. Per replica, like the MCP limits.
The getting-started list after a purchase and `/welcome` show a third way in, **In the browser**, while the switch is on.

**Turn it off (the founder):** GitHub → Actions → **App setting** → Run workflow, name `KRUSGRAPH_APP_OPEN`, mode `set`,
value `off` (`docs/AUTO-DEPLOY.md`, "Changing one setting"; a new revision signs people out). Sessions of tenants not on
the list end at their next request. To turn it on again, set it to `on` (or an empty value). **The default is on:** once
this code is deployed (a push to `main` with automatic deployment, or `bash deploy/krusgraph.sh --update`), `/app`
opens to every work account the sign-in accepts. To deploy it closed, set `KRUSGRAPH_APP_OPEN=off` first.

### 4.3 Keep it running and fresh (round OPS1, 22 December 2026)

After a build, Krusgraph proposes the pipeline's daily schedule, refreshes the semantic model only after a run that
succeeded, and reads whether the model's tables stay in Direct Lake; [OPERATIONS-KEEP-FRESH.md](OPERATIONS-KEEP-FRESH.md)
has the rules, the routes (`POST /workload/v1/keep-fresh`, `/app`'s `keep_fresh` action) and the permissions. There is
no switch: every write needs a dry run and its confirm code. What the operator decides: whether to turn on
`pipeline_execute` (`DataPipeline.Execute.All`, for schedule and pause from the hosted app) and whether the hosted app
asks for `Dataset.ReadWrite.All` (for the refresh); without them those steps answer `kind: consent` and are shown, not
done.

## 5. More MCP clients: Claude Code, VS Code (GitHub Copilot agent mode) and Cursor (prepared, not switched on)

Today the hosted service is used from Claude, and the site says so until the clients below have been tried. Each of
them signs in to a remote MCP server itself, with its own redirect address; Entra has no dynamic client registration,
so each one uses this app's client id as a **public client** (PKCE, no secret). Their addresses go under the app's
*Mobile and desktop applications* platform (`publicClient.redirectUris`), next to the unchanged *Web* list that holds
Claude's `https://claude.ai/api/mcp/auth_callback`. No secret is handed to anyone, and "Allow public client flows"
(`isFallbackPublicClient`) stays off: authorization code with PKCE does not need it (entra-docs
`msal-client-applications.md`), and the server's own on-behalf-of call sends the secret.

| Client | Redirect address it sends | Registered as | Client id given in | Source (read 26 October 2026) |
| --- | --- | --- | --- | --- |
| Claude Code | `http://localhost:<port>/callback`, a random port unless `--callback-port` (or `oauth.callbackPort`) fixes it | `http://localhost/callback` | `claude mcp add --transport http --client-id <APP_ID> --callback-port 8080 krusgraph https://krusgraph.com/mcp` | code.claude.com/docs/en/mcp ("Use a fixed OAuth callback port", "Use pre-configured OAuth credentials") |
| VS Code with GitHub Copilot | VS Code's built-in Microsoft sign-in serves `login.microsoftonline.com` servers (MSAL); with `oauth.clientId` set, MSAL's loopback `http://localhost:<random port>` | `http://localhost` | `.vscode/mcp.json`: `{"servers": {"krusgraph": {"type": "http", "url": "https://krusgraph.com/mcp", "oauth": {"clientId": "<APP_ID>"}}}}` (VS Code 1.123 or later) | microsoft/vscode a0e17bd `extensions/microsoft-authentication/src/extension.ts` and `src/common/scopeData.ts`; microsoft/vscode-docs release notes v1_123; MSAL Node `LoopbackClient.ts` |
| Cursor (desktop) | `http://localhost:8787/callback`; older builds `cursor://anysphere.cursor-mcp/oauth/callback` | `http://localhost/callback` (optionally the `cursor://` one too) | `~/.cursor/mcp.json`: `{"mcpServers": {"krusgraph": {"url": "https://krusgraph.com/mcp", "auth": {"CLIENT_ID": "<APP_ID>"}}}}` | Cursor's MCP docs and forum, **through search summaries only**: cursor.com was not reachable from the build environment, so this row is unverified |

On Entra the port of an `http://localhost` redirect address is ignored, so `http://localhost/callback` covers Claude
Code's port and Cursor's 8787 (entra-docs `identity-platform/reply-url.md`, 54c82d4: "Do not register multiple
localhost redirect URIs where only the port differs"; `http` is allowed only for localhost; `[::1]` is not supported).
VS Code on Windows may use the account broker (WAM), which needs `ms-appx-web://Microsoft.AAD.BrokerPlugin/<APP_ID>`;
add it, or set `"microsoft-authentication.implementation": "msal-no-broker"` in VS Code. Without `oauth.clientId`,
VS Code signs in with its own client id instead, which needs consent for that client to this app's
`user_impersonation` (or pre-authorising it under *Expose an API*); the client id route avoids that.

The commands, printed (never run) by the deploy helper:

```bash
bash deploy/krusgraph.sh --client-redirects
```

which prints, for the app in `deploy/krusgraph.json`:

```bash
APP_ID="<client id>"
# what the app has today (changes nothing)
az ad app show --id "$APP_ID" --query "{web:web.redirectUris, publicClient:publicClient.redirectUris, fallback:isFallbackPublicClient}"
# --public-client-redirect-uris replaces the whole list, so the existing one is read first and merged;
# --web-redirect-uris (Claude's callback) is not touched
NEW=("http://localhost" "http://localhost/callback")
# if the read fails (an expired sign-in, throttling), nothing is changed: an empty read would replace the list
if CUR=$(az ad app show --id "$APP_ID" --query "publicClient.redirectUris[]" -o tsv); then
  mapfile -t ALL < <({ printf '%s\n' "$CUR"; printf '%s\n' "${NEW[@]}"; } | grep -v '^$' | sort -u)
  az ad app update --id "$APP_ID" --public-client-redirect-uris "${ALL[@]}"
else
  echo "Could not read the app's list; nothing changed."
fi
# check: the web list unchanged, the new addresses under publicClient, fallback still false or null
az ad app show --id "$APP_ID" --query "{web:web.redirectUris, publicClient:publicClient.redirectUris, fallback:isFallbackPublicClient}"
```

`az ad app update` sends the lists as a PATCH, which replaces a collection as a whole (Azure/azure-cli 003e032,
`role/_params.py` and `_msgrpah/_graph_objects.py`; microsoft-graph-docs `application-update.md`), hence the merge.

**Trying each client** (fill in the result in `docs/LIVE-TEST.md`, section *Clients*):

1. **Claude Code:** the `claude mcp add` line above, then `claude mcp login krusgraph` (or `/mcp` in a session); sign in
   with the work account; ask *"Which Fabric workspaces can I see?"*. `claude mcp get krusgraph` shows the state.
2. **VS Code:** add the `mcp.json` entry, run *MCP: List Servers* → krusgraph → *Start*, sign in when asked; in Copilot
   Chat, agent mode, ask the same question. *Show Output* on the server has the log.
3. **Cursor:** add the `mcp.json` entry, sign in from Cursor's MCP settings, and before signing in look at the
   `redirect_uri` in the address the browser opens: it should be one of the registered addresses.

Things to watch, written down rather than guessed:
- Clients built on the MCP TypeScript SDK add `prompt=consent` when `offline_access` is in the requested scopes
  (modelcontextprotocol/typescript-sdk b415e60, `client/auth.ts`), and the server advertises `offline_access`. In a
  tenant where users may not consent to apps, that can loop on "Approval required" even after admin consent; reported
  for Cursor and in Claude Code issues, not verified here.
- Claude Code 2.1.229 sent `http://127.0.0.1:<port>/callback`; 2.1.231 went back to `localhost` (Claude Code changelog).
  Entra does not say that the port is ignored for `127.0.0.1`.
- Cursor's cloud agents use `https://www.cursor.com/agents/mcp/oauth/callback`, a web address; it is not covered here.

When a client works, its row in `docs/LIVE-TEST.md` gets the date, and the site's "supports Claude" lines can name it.

Section 6 is the other route: the clients sign in at `https://krusgraph.com/mcp/connect` through Krusgraph's own
sign-in in front of Entra, with no client id to configure (except Cursor) and one redirect address on the Entra app
instead of one per client.

## 6. Client registration: VS Code, Cursor, Glama and other MCP clients (on at krusgraph.com since 27 October 2026)

What it is: `docs/CLIENT-REGISTRATION.md`. In short, with `KRUSGRAPH_CLIENT_REGISTRATION=1` the clients that register
themselves use **`https://krusgraph.com/mcp/connect`**, whose metadata names Krusgraph's authorization server
`https://krusgraph.com/oauth`. It accepts Client ID Metadata Documents (VS Code, Claude Code, ChatGPT) and, with
`KRUSGRAPH_CLIENT_REGISTRATION_DCR=1`, strict dynamic registration (Cursor, Glama), shows Krusgraph's own approval page
per client, then sends the user to Microsoft. Since n169 (8 November 2026) new Claude connectors use
`https://krusgraph.com/mcp/connect` too, with "Register automatically": Claude's new custom-connector dialog registers
itself and fails at `/mcp` ("Automatic client registration isn't supported"; with the Entra client id as its own OAuth
client, Entra answers AADSTS7000218 because the app is confidential). Connectors added earlier at
`https://krusgraph.com/mcp` keep signing in exactly as before; neither Entra nor the OAuth flows changed. Switched on at krusgraph.com on 27 October 2026; Glama, VS Code and Cursor signed in
and worked that day (`docs/LIVE-TEST.md` section 4).

What the first run taught, for the next time these steps are run:
- **A new Cloud Shell has nothing**: clone the repository, `az account set --subscription <the one where the app runs>`
  (`--from-azure` names it when another one is selected), then `bash deploy/krusgraph.sh --from-azure` before
  `--client-registration`; the printed steps set `APP_ID` and the rest, so run them from the top.
- **Step 2's role assignment needs Owner or User Access Administrator** on the subscription, the resource group or the
  storage account. Contributor cannot assign roles, and the printed line hides the error (`--output none`); run it
  without that, and check with `az role assignment list --assignee <the identity's principal id> --all -o table`.
- **A company network's web filter can stop the approval page** in the browser (`ERR_SSL_VERSION_OR_CIPHER_MISMATCH`)
  while `curl -sv https://krusgraph.com/health` answers normally; sign in from another network.

**Turning it on.** The deploy helper prints the commands; it runs nothing and calls nothing:

```bash
bash deploy/krusgraph.sh --client-registration
```

The steps it prints, for the app in `deploy/krusgraph.json`:

1. **Entra, one redirect address.** `https://krusgraph.com/oauth/callback` is added to the app's *Web* redirect
   addresses, next to Claude's `https://claude.ai/api/mcp/auth_callback`. `az ad app update --web-redirect-uris`
   replaces the whole list, so the commands read the current list first and merge; if the read fails, nothing changes.
   Nothing else on the app changes: no scopes, no permissions, no public-client addresses, no new secret. The server
   redeems Entra's code with the secret it already holds for the on-behalf-of exchange.
2. **Storage.** A storage account (Standard_LRS, no shared keys, no public access) with one table, `krusgraphoauth`,
   and "Storage Table Data Contributor" on that table for the container app's identity. Cost: per use, öre a month at
   the expected volume (`docs/CLIENT-REGISTRATION.md`, "What is stored, and what it costs").
3. **The server's key.** 32 random bytes from `openssl rand -base64 32`, straight into Key Vault when `key_vault` is in
   `deploy/krusgraph.json` (the identity already reads that vault), otherwise into a container app secret. The value is
   never shown. A full run of the deploy script (not `--update`) drops a container app secret; the layer then stays off
   until steps 3 and 4 run again. Key Vault avoids that.
4. **Switch on.** `KRUSGRAPH_CLIENT_REGISTRATION=1`, `KRUSGRAPH_CLIENT_REGISTRATION_DCR=1`,
   `KRUSGRAPH_REGISTRATION_STORE=https://<account>.table.core.windows.net/krusgraphoauth`, the key setting and
   `AZURE_CLIENT_ID` (the identity's client id, for the managed identity token). `--update` keeps these; a full run keeps
   the plain ones. A setting that is missing or wrong leaves the layer off and writes one line to the console
   (`client registration is switched on but not configured, so it stays off: ...`); Claude is not affected.
5. **Check.** `https://krusgraph.com/.well-known/oauth-authorization-server/oauth` answers with
   `"issuer": "https://krusgraph.com/oauth"`; `https://krusgraph.com/.well-known/oauth-protected-resource` is unchanged
   (Entra only); `curl -si https://krusgraph.com/mcp/connect` answers `401` with a `WWW-Authenticate` that points at
   `/.well-known/oauth-protected-resource/mcp/connect`. Then sign in to Claude once as usual: nothing differs.

**Trying it with the test account** (synthetic data in `demo`; fill in `docs/LIVE-TEST.md` section 4):

1. **VS Code** (GitHub Copilot agent mode). In `.vscode/mcp.json` or *MCP: Open User Configuration*:
   `{"servers": {"krusgraph": {"type": "http", "url": "https://krusgraph.com/mcp/connect"}}}`, with **no**
   `oauth.clientId`. *MCP: List Servers* → krusgraph → *Start*. Expected: the browser opens
   `https://krusgraph.com/oauth/authorize`, the page names "Visual Studio Code", the domain `vscode.dev` and a program
   on this computer (`127.0.0.1`, port 33418 or another); *Allow and sign in with Microsoft*; sign in with the test
   account; back in VS Code, agent mode: *"Which Fabric workspaces can I see?"* → `demo`. Because the answer goes to a
   program on this computer, the page comes back at every new sign-in (not at each refresh); with vscode.dev in the
   browser (`https://vscode.dev/redirect`) the approval is remembered.
2. **Cursor.** Cursor's automatic registration lists `cursor://anysphere.cursor-mcp/oauth/callback`, an https
   callback on cursor.com and `http://localhost:8787/callback`. Since round OAUTH2 the layer leaves the `cursor://`
   address out and registers the other two; Cursor is reported to use the addresses the answer returns. Try that
   first: add only the `url` and sign in; expected: the page shows `http://localhost:8787/callback` (note in
   `docs/LIVE-TEST.md` which address Cursor sent). If the page says `cursor://...` is not registered, or an older
   build registers only that address, register Cursor once with its desktop loopback address and give Cursor the
   client id:

   ```bash
   curl -s https://krusgraph.com/oauth/register -H 'Content-Type: application/json' \
     -d '{"client_name": "Cursor", "redirect_uris": ["http://localhost:8787/callback"], "token_endpoint_auth_method": "none",
          "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"]}'
   ```

   then in `~/.cursor/mcp.json`:
   `{"mcpServers": {"krusgraph": {"url": "https://krusgraph.com/mcp/connect", "auth": {"CLIENT_ID": "<client_id from the answer>"}}}}`.
   Sign in from Cursor's MCP settings. Expected: the page says the name is not verified and shows
   `http://localhost:8787/callback`. If Cursor sends another redirect address, the page refuses it and names it; note it
   in `docs/LIVE-TEST.md`. The client id is not secret and can be reused on every computer.
3. **Glama.** Add `https://krusgraph.com/mcp/connect` in Glama's MCP connector (or its inspector). Glama is reported to
   register itself; expected: the page says the name is not verified and shows `glama.ai` as where the answer goes.
4. **Claude Code** (optional, CIMD): `claude mcp add --transport http krusgraph-connect https://krusgraph.com/mcp/connect`,
   then `/mcp` in a session; the page names "Claude Code" from `claude.ai`.
5. **Deny** once on the page: the client should report that access was denied, and nothing is stored.

What to look at when something fails: the console lines `krusgraph.client_registration.*` (what happened and to which
client host; never a token, an IP address or a user id), the error page's text (it names the refused address or the
reason), and Entra's sign-in log in the tenant.

**Switching it off:** `az containerapp update -n "$APP" -g "$RG" --set-env-vars KRUSGRAPH_CLIENT_REGISTRATION=0`.
`/mcp/connect` and `/oauth/*` disappear; Claude is unaffected. Removing the redirect address from Entra and the
storage account is optional and can wait.

## 7. Tagging a version (maintainer only)

The steps, with the commands, are in [RELEASE-CHECKLIST.md](RELEASE-CHECKLIST.md): before the tag, the tag, what to check
after, how to undo, and how to start the next version. This section says what the tag means and what it starts.

A version tag `vX.Y.Z` marks a commit on `main` whose `pyproject.toml` version is X.Y.Z and whose `CHANGELOG.md` has a
section whose heading starts `## X.Y.Z`. Pushing the tag runs `.github/workflows/sbom.yml` and no other workflow: it fails if
the tag and `pyproject.toml` disagree or the section is missing, writes the section to the run's summary, builds the image
without pushing it, and keeps the CycloneDX SBOMs and the notes (`release-notes.md`) as an artifact for 90 days. It creates
no GitHub release, publishes no package and deploys nothing: the hosted service deploys from `main`
([AUTO-DEPLOY.md](AUTO-DEPLOY.md)). Tags are pushed by the maintainer, or by a round the maintainer asks to do it. On 28
December 2026 the tags were `v0.7.0` and `v0.8.0`, and `main` was ready for 0.8.1. A drift monitor notebook installs the tag
of the server's version by default ([NOTEBOOKS.md](NOTEBOOKS.md)), so a version on `main` should not wait long for its tag.

**An SBOM a buyer can fetch (B3, 16 November 2026).** The workflow now writes three CycloneDX files: `sbom.cdx.json`
(the image's Python versions), `sbom-editor.cdx.json` (the Model editor's npm packages, from its lock file) and, on a
tag or a manual run, `sbom-image.cdx.json` (the built image with its base image's OS packages). A workflow artifact
needs a GitHub sign-in and is gone after 90 days, so on a tag a second job attaches the three files to the tag's
GitHub release **if the maintainer has created one**; it creates no release itself. To publish them, follow
"After the tag" in the checklist: create the release for the tag, then re-run the job `release` in the tag's run. The files are then at
`https://github.com/Krusmaster/fabric-backend/releases/download/vX.Y.Z/sbom.cdx.json` (and the two other names). The
tag path has not run yet: the first tag after this change is its first test. The image is not signed.

The same workflow also builds the SBOM on every push to `main` (artifact `sbom-main-<sha>`); Dependabot and the
weekly `pip-audit` are described in `SECURITY.md` at the repository root.

## 8. Doctor, budget and backup (operations as code; unit-tested against a faked `az`, not yet run against Azure)

Three steps of the deploy helper, added in round n65, for the person on duty. All three read `deploy/krusgraph.json`
(or build it with `--from-azure`, section 0); `--doctor` and `--backup` only read Azure, `--budget` writes one budget.
Tested with a faked `az` and faked network in `tests/test_deploy_doctor.py` (including the shell wrapper end to end
with a fake `az` on `PATH`); none of them has been run against the live subscription yet.

### 8.1 `--doctor`: the state of the service in one table

```bash
bash deploy/krusgraph.sh --doctor                  # or: bash deploy/krusgraph.sh --from-azure --doctor
```

It prints a table with the columns *Kontroll*, *Status* (`OK`, `VARNING`, `FEL`) and *Detalj*, one row per check,
and exits with code 1 when a row is `FEL`. Every check runs even when an earlier one fails. What it reads, and how:

| Row | Source | OK means |
| --- | --- | --- |
| Server (/healthz) | `https://<domain>/healthz` over HTTPS | `ok`, `auth: entra`, and the build is the one this checkout would deploy (`VARNING` names the live build and says `--update`) |
| Certifikat | the certificate `https://<domain>` serves, read in a TLS handshake (no Azure call) | more than 14 days left; the date and the days are shown |
| Entra-klienthemlighet | `az ad app credential list --id <client_id>` | the latest secret has more than 30 days left (`VARNING` within 30, `FEL` when expired or absent). Only dates are printed: never a hint, an id or a value |
| Repliker | `az containerapp show`, `az containerapp replica list` | at least `min_replicas` replicas run; min and max are shown |
| Domänbindning | the app's custom domains | HTTPS (`SniEnabled`) bound for the domain and, with `include_www`, for `www` |
| Registreringslager | the app's `KRUSGRAPH_REGISTRATION_STORE` | informational: which Table Storage `--backup` would export, or that there is none |
| Log Analytics | `az containerapp env show` | the environment's console logs go to Log Analytics (`VARNING` says `--log-analytics`) |
| Budgetlarm | `az consumption budget list --resource-group` | at least one budget on the resource group (`VARNING` says `--budget`) |
| Marketplace (only with `KRUSGRAPH_MARKETPLACE` on in the app) | the app's environment and secret references | every setting the server needs to start and the webhook needs to write is there (`FEL` names what is missing); `VARNING` when no sign-in app is set (personal Microsoft accounts cannot sign in) or the licence check is on without an offer URL. Shows the switches, both apps' ids, where each secret is held and the table, never a value ([MARKETPLACE-GO-LIVE.md](MARKETPLACE-GO-LIVE.md)) |
| Fulfilment-apphemlighet, Inloggningsapphemlighet (same condition) | `az ad app credential list --id <app id>` for the two Marketplace apps | as Entra-klienthemlighet: dates only, `VARNING` within 30 days |
| Fulfilment-appens tjänsthuvudnamn (same condition, with a fulfilment app id set) | `az ad sp show --id <fulfilment app id>` | the fulfilment app has a service principal in the tenant; without one Entra refuses its token (AADSTS7000229), and `FEL` names the fix `az ad sp create --id <app id>` ([MARKETPLACE-GO-LIVE.md](MARKETPLACE-GO-LIVE.md) A1) |

Nothing is changed and no secret is read. A row that cannot be read (the server down, `az` refused) is a `FEL` row
with the first line of the error, and the other rows are still printed. Run it after every `--update`, when a
sign-in fails, and once a month for the two expiry dates.

### 8.2 `--budget`: one cost budget with e-mail

Two new keys in `deploy/krusgraph.json`, empty in the example file:

```json
"budget_amount": 0,
"budget_email": ""
```

`budget_amount` is the amount per month in the subscription's billing currency; `budget_email` gets the mails. With
either empty, `--budget` prints that nothing is created and stops; nothing is ever created without both keys. With
both:

```bash
bash deploy/krusgraph.sh --budget
```

creates the budget `budget-<app>` (for example `budget-krusgraph`) on the resource group: category Cost, monthly,
from the first day of the current month for five years, with an e-mail to `budget_email` when the month's actual
cost reaches 80 % and 100 % of the amount. It reads first (`az consumption budget show --budget-name budget-krusgraph
--resource-group $RG`): the same amount and address already there means nothing is sent; a different one is replaced
under the same name. The write goes through `az rest --method put` to `Microsoft.Consumption/budgets`
(api-version 2023-05-01, the version `az consumption budget` itself uses), because `az consumption budget create`
takes no notifications and a budget without an e-mail alerts nobody. The account needs the right to write budgets on
the resource group (`Microsoft.Consumption/budgets/write`). To check or remove it by hand:

```bash
az consumption budget show --budget-name budget-krusgraph --resource-group $RG
az consumption budget delete --budget-name budget-krusgraph --resource-group $RG     # never done by the script
```

A budget sends mail; it stops nothing. The spending limits of the subscription itself are a separate matter.

### 8.3 `--backup`: the registration table to a file, and how to restore it

BCDR2 (4 December 2026): `tools/table_backup.py` does the same for every table the code names, in JSON Lines with a
manifest, with an idempotent `restore` and `--dry-run`, and `.github/workflows/table-backup.yml` can run it daily into
a container in a second region. Setup and use: `docs/BCDR-REHEARSAL.md`, parts A and C10. Neither has run against
Azure yet. The `--backup` below stays as it is.

Client registration (section 6) keeps its records in the Table Storage table `krusgraphoauth`. Of its five kinds of
record (`docs/CLIENT-REGISTRATION.md`, "What is stored"), only `consent` is worth keeping: a keyed hash of the user,
the client id, the client name, the https redirect address and a date, with no expiry. The other four (`txn`, `code`,
`used`, `family`) carry Entra tokens encrypted with the server's key and expire by themselves within minutes or at
most 90 days; a restore does not need them, because a sign-in replaces them.

```bash
bash deploy/krusgraph.sh --backup                                   # deploy/registration-backup-<date>.json
bash deploy/krusgraph.sh --backup --out ~/clouddrive/consent.json   # somewhere else
```

It reads the storage account and the table from the running app's `KRUSGRAPH_REGISTRATION_STORE` (and stops, without
a file, when the layer is off or in memory), then runs `az storage entity query --auth-mode login --filter
"PartitionKey eq 'consent'"` page by page and writes one JSON document: `exported`, `account`, `table`, `kind`, `count`
and `entities` (`PartitionKey`, `RowKey`, `data`, `exp` per record; the service's `Timestamp` and ETag are dropped).
The file holds no key, no token, no name, e-mail address or IP address, and no value from any other kind of record.
`deploy/registration-backup-*.json` is git-ignored. Your account needs "Storage Table Data Reader" on the table (the
account has shared keys switched off, so `--auth-mode login` is the only way in).

**Restoring.** Into the same table, or a new one made as in section 6 step 2 (the app's identity must have
"Storage Table Data Contributor" on it and the app's `KRUSGRAPH_REGISTRATION_STORE` must point at it). Your account
needs "Storage Table Data Contributor" on the table for this. From a checkout with the file:

```bash
FILE=deploy/registration-backup-2026-10-30.json
ST=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['account'])" "$FILE")
TABLE=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['table'])" "$FILE")
python3 - "$FILE" > consent.tsv <<'PY'
import json, sys
for e in json.load(open(sys.argv[1], encoding="utf-8"))["entities"]:
    print(e["PartitionKey"], e["RowKey"], e["data"], e.get("exp", "0"), sep="\t")
PY
while IFS=$'\t' read -r pk rk data exp; do
  az storage entity insert --account-name "$ST" --table-name "$TABLE" --auth-mode login --if-exists replace \
    --entity PartitionKey="$pk" RowKey="$rk" data="$data" exp="$exp" exp@odata.type=Edm.Int64 --output none
done < consent.tsv
rm consent.tsv
```

`--if-exists replace` makes a rerun harmless. Two things to know: the user hash in each record is keyed with the
server's registration key, so a restore is only useful while the app has the same `KRUSGRAPH_REGISTRATION_KEY` (with
a new key the restored records match nobody and do no harm, as `docs/CLIENT-REGISTRATION.md` says of a key change);
and a restored consent only skips the approval page, so losing the backup costs each user one more click, nothing
else. Not run against Azure yet; the `az` parameters were checked against the source of azure-cli on 30 October 2026
(`storage entity query` returns `items` and `nextMarker`, `--marker nextpartitionkey=… nextrowkey=…` continues it;
`storage entity insert --entity … --if-exists replace`).

### 8.4 Fabric capacity and workspace chores: `tools/fabric_ops.sh`

OPS1 (14 December 2026). Resume or suspend a Fabric capacity by name (found in every subscription you can see), move a
workspace to another capacity, and check that a demo workspace is ready, with your own `az login` in Cloud Shell. It
prints what it would do and does it only with `--apply`. See [FABRIC-OPS.md](FABRIC-OPS.md).

```bash
bash tools/fabric_ops.sh status
bash tools/fabric_ops.sh demo-ready "<demo workspace>" <capacity name> --apply
bash tools/fabric_ops.sh after-demo <capacity name> --apply
```

## 9. Continuity: if the maintainer is unavailable

What someone else needs to keep krusgraph.com running, in the order they will need it. No secret is written here;
each line says where one lives.

1. **Access.** The Azure subscription that holds the resource group in `deploy/krusgraph.json` (Contributor on the
   group, plus the right to assign roles for sections 2 and 6), the Entra app registration (an owner of the app, for
   `--check`, new secrets and redirect addresses), the GitHub organisation Krusmaster, and the registrar of the domain
   (`deploy/KRUSGRAPH-START.md` names it; the DNS records the app needs are in `azure-result.json` after `--status`).
   The list of who has these is kept by the maintainer outside the repository; nothing in the repository grants
   access to anything.
2. **The configuration.** `deploy/krusgraph.json` is git-ignored and tenant-specific. Recreate it from the running
   app, in a Cloud Shell in the right directory (section 0):

   ```bash
   git clone https://github.com/Krusmaster/fabric-backend && cd fabric-backend
   bash deploy/krusgraph.sh --from-azure          # shows and saves deploy/krusgraph.json; no secret is read
   bash deploy/krusgraph.sh --doctor              # the state of the service
   ```

   `--from-azure` fills every key except `log_analytics_workspace`, `budget_amount` and `budget_email`; set those by
   hand from the workspace and budget the portal shows, or leave them empty.
3. **Where the secrets are** (names only). The Entra client secret: the container app's secret `entra-secret`, or
   the Key Vault secret `entra-client-secret` in the vault named by `key_vault` (section 2); its expiry date is in
   `--doctor`. Rotating it is section 2's last paragraph: a new secret in Entra, stored where the old one is, and the
   same new value given to Anthropic for the Claude directory listing. The client registration key: the Key Vault
   secret `krusgraph-registration-key`, or the container app secret `registration-key` (section 6). The usage salt
   and the metrics token: container app secrets `usage-salt` and `metrics-token` (section 3). The Log Analytics
   shared key is never stored; `--log-analytics` reads it when it needs it. None of these values is in git, in a
   backup file or in any log.
4. **Running it.** Deploy a new version: section 0. Health, alerts and mail: section 4 and `--doctor`. Budget:
   `--budget` once (8.2). Before anything that touches the storage account: `--backup` (8.3). A version tag: section 7.
   Security reports: `SECURITY.md` at the repository root. The hosted service is the only deployment; a fresh one in
   another subscription is `deploy/KRUSGRAPH-START.md` from the top (an Entra app with the permissions in
   `docs/SCOPES.md`, a domain, the full run of `deploy/krusgraph.sh`, then `--bind-domain`).
5. **What cannot wait.** The client secret's expiry: an expired one stops every sign-in, and nothing renews it by
   itself. The certificate is the managed one `--bind-domain` ordered from Azure Container Apps; whether Azure has
   renewed it is what the Certifikat row of `--doctor` shows. Both dates are the two rows after the server there.

## 10. Self-hosting switches (round SELFHOST1, 27 December 2026; not yet tried live)

Three settings let the same image run in a customer's own Azure tenant, with the customer's own Entra app. All are off
by default; off, every answer, the tool listing, the metadata and the routes are as before. The guide for a customer is
[SELF-HOSTING.md](SELF-HOSTING.md); this section is only what each switch does (`fabric_backend/self_host.py`).

- `KRUSGRAPH_TENANT_MODE=single` with `KRUSGRAPH_TENANT_ID=<tenant id>`: the protected resource metadata names
  `https://login.microsoftonline.com/<tenant id>/v2.0` as the authorization server instead of `/organizations`; a token
  from any other tenant is refused on `/mcp`, `/mcp/read`, `/mcp/connect`, `/app` and `/workload/v1`; the admin consent
  link and the sign-in of `/mcp/connect` and `/app` use the same tenant. The app registration is then for one
  organisation (`AzureADMyOrg`) with access token version 2. Why the tenant's own endpoint: Microsoft Learn's error
  reference lists AADSTS50194 for an app that is not multitenant on the `/common` endpoint and asks for a
  tenant-specific endpoint ([error codes](https://learn.microsoft.com/en-us/entra/identity-platform/reference-error-codes));
  it does not name `/organizations`, and this has not been tried with Krusgraph. Learn's page on national clouds gives
  the same rule for single-tenant apps: the tenant id in place of `common`
  ([national clouds](https://learn.microsoft.com/en-us/entra/identity-platform/authentication-national-cloud)).
- `KRUSGRAPH_SELF_HOSTED=1`: the server answers only `/mcp`, `/mcp/read`, `/healthz`, `/health`, the protected
  resource metadata and `/workload/v1/*` (with client registration on, also `/mcp/connect`, its metadata and `/oauth/*`);
  every other path is a plain 404. The editor's own host (`KRUSGRAPH_WORKLOAD_HOST`) is served as before.
- The start check: with any of the three set, the server logs one line `{"krusgraph":"server","event":"modes",...}`
  and refuses to start when the settings contradict each other: single without a tenant id, a tenant id without
  single, a second tenant in `ENTRA_ALLOWED_TENANTS` or `KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS`, Marketplace, the trial or
  the signup in single-tenant mode; and, self-hosted, Marketplace, the trial, the signup, e-mail, the paid-plan check,
  invoiced organisations, `KRUSGRAPH_TENANT_ACCESS=table`, the founder's webhook, the demo capacity, `/app`'s tenant
  list, or client registration without `KRUSGRAPH_REGISTRATION_CLIENT_DOMAINS`.
- The sign-in must be complete (round SELFHOST5): in single-tenant or self-hosted mode the server also refuses to start
  while `MCP_PUBLIC_URL`, `ENTRA_CLIENT_ID` or the client secret (`ENTRA_CLIENT_SECRET` or
  `ENTRA_CLIENT_SECRET_KEYVAULT_URI`) is missing or blank, and names the missing ones, never a value. In these modes it
  therefore never answers with the service principal in `FABRIC_TENANT_ID`, `FABRIC_CLIENT_ID` and
  `FABRIC_CLIENT_SECRET`. No setting turns this off. A server with both modes off, and `fabric-backend-server --stdio`,
  start as before.

The deployment script takes two keys in `deploy/krusgraph.json`: `"tenant_mode": "single"` (sets the first two settings
from `tenant_id`, and `--check` then expects an app for one organisation) and `"self_hosted": true`.

## Invoiced organisations

Round INV1 (22 December 2026). Besides Microsoft Marketplace, the publisher can invoice an organisation itself and open
Create for it here. Nothing in this path needs Azure Marketplace, so it also fits customers who will never buy there.
The code is `fabric_backend/invoice_entitlements.py`; the tests are `tests/test_inv1_invoiced_entitlements.py`.

**Switch.** `KRUSGRAPH_INVOICES=1` turns on reading the rows (off by default). Rows can be written while it is off,
but they are not read. The rows live in the entitlement table (`KRUSGRAPH_ENTITLEMENTS_TABLE`), PartitionKey
`invoice`, RowKey `entra:<tenant id>`. Each row holds the plan (Team or Business), the first and last day (UTC,
inclusive), an optional seat count and the invoice reference you write (the invoice number, at most 80 characters,
no e-mail address). It holds no amount and no name. The `entra:` prefix leaves room for another identity later, such as
`snowflake:<organisation>-<account>` or `databricks:<account id>`. Keys of those kinds are refused until a sign-in of
that kind reaches the hosted service.

**What it opens.** An active row counts exactly as an active Marketplace subscription does for Create. It counts in
the MCP server, the Fabric workload (with the workload's access from the table and the static-list bypass) and `/app`.
After its last day it counts no more, and the organisation is back on the trial or subscription rules. When an
organisation has more than one active row, the best one wins: the higher plan (Business, then Team or any paid
Marketplace plan, then the trial), then Marketplace before invoice before trial, then the later end. An unreadable
table counts as no row.

**Revoked comes first.** A tenant whose access was revoked on the admin page (PartitionKey `access`, revoked true) is
refused, in the same order as the workload's access from the table: revoked first, then a subscription, an invoice or
a trial. With `KRUSGRAPH_INVOICES=1` an active invoiced row of a revoked tenant opens nothing, and its writes through
the MCP creating tools and `/app` are refused before any licence decision, so no trial starts either. Dry runs and
reads are not affected. An access row that cannot be read refuses the write. Restoring the access opens the invoice
again.

**What Revoke does not stop.** At `/mcp` and `/app` Revoke stops the writes (Create and the other creating tools). The
reads go on: planning, the row checks, `sample_rows` and `query_graphql` still answer a revoked organisation's
sign-ins, and a background operation already started keeps the token it was given. To stop reads as well, put the
tenant id in `KRUSGRAPH_BLOCKED_TENANTS`, which every validator reads before anything else (a setting, so a new
revision).

**Invoices within Europe only.** For now the publisher invoices only customers whose billing country is in Europe:
the EU and EEA countries, Switzerland and the United Kingdom (`EUROPE` in the module). Everyone else buys through
Microsoft Marketplace. A grant with a country outside that list is refused unless you pass `--force` (on the page,
the box "Grant although the country is outside Europe"). The audit row then records `forced_outside_europe`. A grant
without a country is written with a warning, and the page marks the row "not recorded". The code works out nothing
else from the country, VAT included.

**From the admin page.** Sign in to `/app/admin/tenants` as an operator named in `KRUSGRAPH_APP_ADMINS`
(`<tenant id>:<object id>`). Everyone else gets the site's 404. With `KRUSGRAPH_INVOICES=1` the section "Invoiced
organisations" is on the page. It has:

- **Grant**: tenant id, plan, first day (default today), last day, seats (optional), invoice reference and billing
  country (optional, ISO 3166-1 alpha-2). A grant replaces any earlier row for that organisation, an ended one
  included.
- **Extend**: a new last day, later than the current one.
- **End now**: the row stops counting at once, whatever its last day says.
- the list of rows and the latest changes.

The same actions are on the page's JSON API (`POST /app/api/admin/tenants`, from the page's own origin) as
`invoice-grant`, `invoice-extend`, `invoice-end` and `invoice-list`, with the fields `tenant`, `plan`, `start`, `until`,
`seats`, `ref`, `country` and `force`.

**From a terminal.** The terminal needs only the package, not `deploy/`. The storage account refuses shared keys, so
use an Entra access token for storage. Your account needs Storage Table Data Contributor on the table.

```bash
export KRUSGRAPH_ENTITLEMENTS_TABLE=https://<account>.table.core.windows.net/<table>
export KRUSGRAPH_STORAGE_TOKEN=$(az account get-access-token --resource https://storage.azure.com --query accessToken -o tsv)
python -m fabric_backend.invoice_entitlements grant  --tenant <tenant id> --plan Team --until 2027-12-31 --ref "<invoice no>" --country SE
python -m fabric_backend.invoice_entitlements extend --tenant <tenant id> --until 2028-12-31 --ref "<invoice no>"
python -m fabric_backend.invoice_entitlements end    --tenant <tenant id>
python -m fabric_backend.invoice_entitlements list
unset KRUSGRAPH_STORAGE_TOKEN
```

The token is read from the environment, never from an argument. `--by <object id>` overrides who is recorded. By
default it is the token's own object id (`oid`).

**Record.** Every change first writes a row in PartitionKey `invoice-audit` with when, who (the operator's Entra object
id, never a name), what, the organisation and the detail. Then it makes the change and writes the outcome on that
row. Without that row nothing is changed.

**When it takes effect.** A change on the admin page counts at once on the replica that made it. The other replicas,
and a change from a terminal, follow within 60 seconds (the per-replica cache).

## What the server reads from the environment (summary)

| Variable | Default | Meaning |
| --- | --- | --- |
| `KRUSGRAPH_SERVICE_NOTICE` | unset | BCDR2: a short plain-text notice on the home page and `/support` (`docs/BCDR-REHEARSAL.md` part D) |
| `KRUSGRAPH_RATE_LIMITS` | on | `0` turns the per-user and per-organisation limits off |
| `KRUSGRAPH_RATE_USER`, `KRUSGRAPH_RATE_ORG` | `30/minute,600/hour`, `120/minute,3000/hour` | the limits |
| `ENTRA_CLIENT_SECRET_KEYVAULT_URI`, `AZURE_CLIENT_ID` | unset | read the client secret from Key Vault with this identity |
| `KRUSGRAPH_USAGE_LOG` | on | `0` turns the usage line off |
| `KRUSGRAPH_USAGE_SALT` | unset | counts organisations as salted hashes |
| `KRUSGRAPH_METRICS_TOKEN` | unset (404) | enables `/metrics` for this bearer token (32+ characters) |
| `KRUSGRAPH_ACTIVITY_DATES` | `0` | RT1: four activity days per customer organisation in its existing row; the list at `/admin/customers` |
| `KRUSGRAPH_RENEWAL_WATCH` | `0` | RENEW1: the 6-hour sweep reads whether each active Marketplace subscription renews; one founder event per term, and the list and draft mail at `/admin/customers`. Needs `KRUSGRAPH_MARKETPLACE=1` |
| `KRUSGRAPH_LOG_RETENTION_DAYS` | unset | tells `/privacy` that console logs are kept that many days |
| `KRUSGRAPH_ACCESS_LOG` | on | `0` drops uvicorn's per-request line with the client IP |
| `KRUSGRAPH_PERF1` | `0` | PERF1: gzip for the hosted editor and the engine's answers, SQL connections and the plan's reads (counts and names only) kept a short while between one sign-in's requests, the check's statements sent ahead at most 4 at a time ([PERF1.md](PERF1.md)) |
| `KRUSGRAPH_WORKLOAD_LIMITS` | on | SEC4a: `0` turns off the editor API's limits per user and organisation (section 1.1) |
| `KRUSGRAPH_WORKLOAD_RATE_USER`, `KRUSGRAPH_WORKLOAD_RATE_ORG` | `300/minute,6000/hour`, `1200/minute,30000/hour` | SEC4a: the editor API's request rates |
| `KRUSGRAPH_WORKLOAD_CALLS_USER`, `KRUSGRAPH_WORKLOAD_CALLS_ORG` | `12`, `24` | SEC4a: the editor API's calls answered at once |
| `KRUSGRAPH_WORKLOAD_OPS_USER`, `KRUSGRAPH_WORKLOAD_OPS_ORG` | `8`, `16` | SEC4a: the editor API's background operations running |
| `KRUSGRAPH_MAX_TMDL_CHARS` | `2000000` | SEC4a: the most TMDL characters `directlake_move_draft` and `compare_semantic_model` read in one call; more answers `kind: too_large` |
| `KRUSGRAPH_PAGE_HOST` | `0` | SEC4c: a paged Fabric list follows its next page (`continuationUri`) only when it is https on the host of the page just read; another address is not requested and the list ends there (`fabric_backend/hardening_c.py`) |
| `KRUSGRAPH_ALERT_GUARD` | `0` | SEC4c: the drift monitor's notebook escapes the e-mail body's lines (`html.escape`; the subject is unchanged); the dry run lists `alert_email` recipients outside the signed-in user's domain under `alert.outside_organisation`, and `create_drift_monitor` with `dry_run=false` refuses them, kind `outside_organisation`, nothing sent to Fabric |
| `KRUSGRAPH_ALERT_DOMAINS` | unset | SEC4c: with `KRUSGRAPH_ALERT_GUARD=1`, more domains (comma separated) that count as the organisation's own |
| `KRUSGRAPH_BIN2_OWN` | `0` | SEC4c: with `KRUSGRAPH_BIN2=1`, the semantic model gives Data category Image URL only to the image columns the gold notebook added; any other `<binary column>_image` column stays plain text and is listed under `image_columns_not_marked` |
| `KRUSGRAPH_CREATE_FRESH` | `0` | SEC4c: with `KRUSGRAPH_PERF1=1`, a Create's build step reads the plan's counts and names afresh before it writes instead of reusing a review's reads; a dry run still reuses them |
| `KRUSGRAPH_GUID2` | `0` | GUID2: a GUID column named after its table is a key candidate beside the K2 names; the one other tables point at is the key (step "K2 GUID tie-break"), the other an alternate key; GUID references are linked to it ([INFERENCE.md](INFERENCE.md), GUID keys) |
| `KRUSGRAPH_DUP1` | `0` | DUP1: the engine refuses a Create step of an item while a step of an earlier Create of it still runs (started less than two hours ago), kind `earlier_create_running`, nothing sent to Fabric; one process only, per sign-in ([WORKLOAD-DEV.md](WORKLOAD-DEV.md) section 23) |
| `KRUSGRAPH_CONFIRM_WRITES` | `0` | CONFIRM1, FOLLOW1: the creating tools (`create_backend`, `create_views`, `create_semantic_model`, `create_report`, `create_ontology`, `create_data_agent`, `create_silver_notebook`, `create_gold_views`, `create_pipeline`, `create_drift_monitor`, `publish_catalog`) with `dry_run=false` ask the user first through elicitation, or, for a client without it, need the `confirm_token` of a dry run (15 minutes, these arguments only); otherwise kind `not_confirmed` or `confirm_needed`, nothing written ([CONFIRM-WRITES.md](CONFIRM-WRITES.md)) |
| `KRUSGRAPH_TOOL_IS_ERROR` | `0` | MCPERR1: a failed tool call (an answer with `error` and a kind in `tool_result.FAILURE_KINDS`, such as `not_found`, `no_access`, `timeout`) comes back with `isError: true` on `/mcp`, the read-only address and the local server, with the same `{error, kind, hint}` text; consent, paid-plan and trial answers, `would_remove`, schema choices, gates and dry runs are not marked. Read at every call (`fabric_backend/tool_result.py`; the kinds and which are failures: [TOOL-ERRORS.md](TOOL-ERRORS.md); [LIVE-TEST.md](LIVE-TEST.md), MCPERR1) |
| `KRUSGRAPH_PROGRESS` | `0` | MCPERR1, FOLLOW1: `notifications/progress` for a request with a `progressToken`: `validate_plan` per counted check, the creating tools at plan read, definition built, sending to Fabric and Fabric answered ([PROGRESS.md](PROGRESS.md)) |
| `KRUSGRAPH_CONFIRM_KEY` | unset | CONFIRM1: the secret key of the `confirm_token` HMAC, a secret: set it as a secret app setting (a container-app secret or a Key Vault reference), never as a plain value or in a repository; unset, each process draws a random key, so a token does not hold after a restart or on another replica ([CONFIRM-WRITES.md](CONFIRM-WRITES.md#the-key)) |
| `KRUSGRAPH_CARD_CONNECT_URL` | `0` | REG1: `/mcp/server-card` lists `/mcp/connect`, the address in `server.json`, instead of `/mcp`, while client registration is in effect ([MCP-REGISTRY.md](MCP-REGISTRY.md)) |
| `KRUSGRAPH_FK1` | `0` | FK1: `create_data_agent` with `validate=true` adds `keys_for_agent`, a T-SQL draft of `PRIMARY KEY` / `FOREIGN KEY ... NOT ENFORCED` for the keys and links the counts support; Krusgraph runs none of it ([CONSTRAINTS.md](CONSTRAINTS.md)) |
| `KRUSGRAPH_READ_NO_SYNC` | `0` | SEC4b: the read-only address `/mcp/read` also leaves out the parameters that ask for a sync of the SQL analytics endpoint (`sync_sql_endpoint` and its older alias); a call that sends one runs as if it had not (`fabric_backend/hardening.py`). `/mcp` is not affected |
| `KRUSGRAPH_NAME_CHECK` | `0` | SEC4b: `create_data_agent`'s answer lists, under `names_to_check`, the table and column names that read like text (a line break, more than 64 characters or more than three words), so that a person sees them before the agent's instructions carry them; nothing is refused or renamed (`fabric_backend/hardening.py`) |
| `KRUSGRAPH_ENTITLEMENTS` | `0` | the dormant paid-plan check, see `docs/ENTITLEMENTS.md` |
| `KRUSGRAPH_TRIAL` | `0` | n213: the 30-day trial per organisation, then a Marketplace subscription (`docs/BILLING-MODEL.md`) |
| `KRUSGRAPH_INVOICES` | `0` | INV1: an active invoiced row opens Create like a Marketplace subscription ("Invoiced organisations") |
| `KRUSGRAPH_APP_TENANTS` | unset (404) | AP1: the tenant ids that may sign in to the guided chat at `/app` |
| `KRUSGRAPH_APP_OPEN` | on | APMKT1, APOPEN1: `/app` for every signed-in work account; creating there needs a subscription or trial, as in the MCP tools; `off` closes it (section 4.2) |
| `KRUSGRAPH_APP_RATE_ORG` | `600/minute,12000/hour` | APOPEN1: `/app`'s calls per organisation (section 4.2) |
| `KRUSGRAPH_APP_INFLIGHT_TENANT`, `KRUSGRAPH_APP_INFLIGHT_TOTAL` | `8`, `48` | APOPEN1: `/app`'s calls running at once, per organisation and in all (section 4.2) |
| `KRUSGRAPH_PUBLISHER_TENANT_ID`, `KRUSGRAPH_TRIAL_EXEMPT_TENANTS` | `KRUSGRAPH_MARKETPLACE_TENANT_ID`, unset | the tenants the trial never gates |
| `KRUSGRAPH_SIGNUP` | `0` | SU1: the website's signup for a free trial (`fabric_backend/signup.py`, `docs/BILLING-MODEL.md` section 7); off, the form is not shown and `/signup` is a 404 |
| `KRUSGRAPH_SIGNUP_TRIAL_DAYS`, `KRUSGRAPH_SIGNUP_RATE_IP`, `KRUSGRAPH_SIGNUP_RATE_DOMAIN` | `90`, `5/hour`, `20/day` | SU1: the signup trial's length from first use, and the in-memory limits per network and per e-mail domain |
| `KRUSGRAPH_MAIL` | `0` | SU2: automatic onboarding and trial e-mails (`fabric_backend/mail.py`, `docs/ONBOARDING-MAIL.md`); off, nothing is sent and each would-be send is logged with the address masked |
| `KRUSGRAPH_MAIL_CONNECTION_STRING` or `KRUSGRAPH_MAIL_ENDPOINT` | unset | SU2: Azure Communication Services: the connection string as a container-app secret, or the endpoint with the managed identity |
| `KRUSGRAPH_MAIL_SENDER`, `KRUSGRAPH_MAIL_RATE`, `KRUSGRAPH_MAIL_RATE_TENANT` | `hello@krusgraph.com`, `30/hour,200/day`, `10/day` | SU2: the sender address and the in-memory send limits per replica and per organisation |
| `KRUSGRAPH_SIGNUP_AUTO_ALLOW` | `0` | SU2: organisations with a signup pass the workload's tenant check like `workload_allowed_tenants`; Fabric's Selected tenants list stays manual |
| `KRUSGRAPH_ONBOARD_TOKEN_DAYS` | `120` | SU2: how long an onboarding page link works |
| `KRUSGRAPH_PLAN_USER_CAPS` | unset | `{"<plan id>": <users>}`: the warning over a plan's users |
| `KRUSGRAPH_USER_HASH_SALT`, `KRUSGRAPH_FOUNDER_WEBHOOK_URL` | unset | container-app secrets: the user count's salt; the founder's Teams/Power Automate address |
| `KRUSGRAPH_CLIENT_REGISTRATION` | `0` | sign-in at `/mcp/connect` for MCP clients other than Claude (section 6) |
| `KRUSGRAPH_CLIENT_REGISTRATION_DCR` | `0` | also dynamic client registration at `/oauth/register` |
| `KRUSGRAPH_REGISTRATION_STORE` | unset | `memory` (one replica) or `https://<account>.table.core.windows.net/<table>` |
| `KRUSGRAPH_TOKEN_SWEEP_TIMER` | `0` | SWEEP1: each replica also deletes the expired records of the registration table on a timer, every 10 to 12 minutes, in batches of 200 and at most 5 000 deletions a run (`fabric_backend/token_sweep.py`). Console lines: `krusgraph.client_registration.sweep` with counts per kind when records were deleted, `krusgraph.client_registration.sweep_failed` with the error's type and a count when a run failed (for `http_403`, check the role "Storage Table Data Contributor" of the app's identity on the table). Off, only a new sign-in record starts a sweep, as before ([SECURITY.md](SECURITY.md) item 9). Read once, when the server starts |
| `KRUSGRAPH_REGISTRATION_KEY`, `KRUSGRAPH_REGISTRATION_KEY_KEYVAULT_URI` | unset | the layer's key (32 random bytes, base64), or where Key Vault has it |
| `KRUSGRAPH_REGISTRATION_CLIENT_DOMAINS` | unset (any) | hosts allowed as CIMD client ids |
| `KRUSGRAPH_REGISTRATION_RATE_IP`, `KRUSGRAPH_REGISTRATION_RATE_CLIENT`, `KRUSGRAPH_REGISTRATION_RATE_REGISTER` | `60/minute,600/hour`, `300/minute,6000/hour`, `10/hour` | the sign-in limits |

The rows below were added by round ENVSORT1 (26 December 2026): every setting the server reads now has a row.
`tests/test_envsort1_env_table.py` fails when the code reads a new `KRUSGRAPH_*` setting that has no row here; build
arguments, local-server settings and test-only names are on that test's commented list instead. A switch named "off by
default" is on with `1`, `true`, `yes` or `on` unless its row says otherwise.

### Tools and answers

| Variable | Default | Meaning |
|---|---|---|
| `KRUSGRAPH_READ_ONLY` | `0` | n123: no tool that creates or changes anything in Fabric is registered (`fabric_backend/switches.py`) |
| `KRUSGRAPH_NO_ROW_VALUES` | `0` | n123: `sample_rows` is not registered and the other answers have their row values taken out, keeping names and counts (`fabric_backend/switches.py`) |
| `KRUSGRAPH_ADVANCED_TOOLS` | `0` | SM4: `tools/list` holds every registered tool instead of the default listing of the guided path's tools (`fabric_backend/tool_listing.py`) |
| `KRUSGRAPH_SHORT_SCHEMAS` | `0` | SWALL3: `tools/list` leaves out the argument titles that only repeat the argument's name; tool titles, annotations and descriptions stay (`fabric_backend/short_schemas.py`; sizes in [SWITCHES.md](SWITCHES.md)) |
| `KRUSGRAPH_MCP_APPS` | `0` | n119: the MCP Apps cards (validate_plan's summary and the later cards) for hosts that render MCP Apps; only `1` turns it on, read at start (`fabric_backend/mcp_apps.py`) |
| `KRUSGRAPH_CHANGES` | `0` | LFD5, LFD6: registers the change-by-chat tools `propose_change` and `apply_change` ([CHANGES.md](CHANGES.md)) |
| `KRUSGRAPH_MATCH_RECORDS` | `0` | GR1, MR1: registers `match_records` (the same customer in two or three systems, matched on a key and counted on the rows) |
| `KRUSGRAPH_INGEST_PLAN` | `0` | SRC2: registers `ingest_plan_draft`, a draft that reads nothing and creates nothing ([INGEST-PLAN.md](INGEST-PLAN.md)) |
| `KRUSGRAPH_CARD_MASTERS` | `0` | XSRC1: the match across systems also reads the customer masters the source cards name (Fortnox, HubSpot, Finance and Supply Chain), and Business Central's sales headers and lines as order facts and document headers ([MULTI-SYSTEM-DEMO.md](MULTI-SYSTEM-DEMO.md)) |
| `KRUSGRAPH_CONCEPT_MASTERS` | `0` | XL1: the match across systems also counts products (GTIN with its GS1 check digit) and suppliers by the customer's rules; an accepted match builds `gold.xref_<concept>`, `gold.dim_<concept>` and a shared `Product` or `Supplier` in the ontology ([MULTI-SYSTEM-DEMO.md](MULTI-SYSTEM-DEMO.md)) |
| `KRUSGRAPH_SOURCE_CARDS2` | `0` | CARD2: seven more source cards (SuperOffice, Pipedrive, Visma.net, Spiris, Visma Business, Shopify, NetSuite) for the ingest plan, with their customer and product masters for the match across systems and their personal-data columns ([SOURCE-CARDS-2.md](SOURCE-CARDS-2.md)) |
| `KRUSGRAPH_SOURCE_CARDS3` | `0` | SYS5: source cards for Odoo, Stripe, Adyen, WooCommerce and Dolibarr, knowledge packs for all but Adyen, links from a payment to the sale by the provider's reference, and suggested sums that turn credit notes, leave out drafts and failed payments and divide amounts given in the currency's smallest unit ([SOURCE-CARDS-3.md](SOURCE-CARDS-3.md)) |
| `KRUSGRAPH_ID_CHECKS` | `0` | IDCHK1: rule M1 checks the check digit of Swedish and Norwegian organisation numbers and VAT ids, LEI, IBAN and GLN; a value whose check fails never matches and is a finding; LEI and IBAN become identifiers, and an IBAN is only "same bank account" for review ([ID-CHECKS.md](ID-CHECKS.md)) |
| `KRUSGRAPH_FORTNOX_PAYMENTS` | `0` | FNX2: the Fortnox source card also lists suppliers, supplier invoices, invoice payments and supplier invoice payments with their keys, three links and the invoices' OCR as a payment reference; with `KRUSGRAPH_CONCEPT_MASTERS` on, Fortnox `suppliers` is a supplier master; nothing calls Fortnox's API ([NORDIC-PACK.md](NORDIC-PACK.md), "Fortnox") |
| `KRUSGRAPH_CAS_GENESISWORLD` | `0` | SYSDOC1: the CAS genesisWorld source card is read by `ingest_plan_draft` (no fixed object list, no customer master; mirroring or Copy job only when the customer says the database is SQL Server) ([systems/CAS-GENESISWORLD.md](systems/CAS-GENESISWORLD.md)) |
| `KRUSGRAPH_REPORT_AMOUNTS` | `0` | REPAMT1: the report draft gets a page "Amounts" with the model's sums: per currency, credit notes taken away, one amount where a header and its lines hold the same money, a table per account for a ledger, and a note where the choice is yours; the first page is unchanged ([CURRENCY-AND-UNITS.md](CURRENCY-AND-UNITS.md)) |
| `KRUSGRAPH_REGISTERS` | `0` | REG1: a register file the customer loads (GLEIF LEI records and relationship records, Enhetsregisteret) is a reference for the match across systems: it confirms an LEI or organisation number on an existing M1 candidate with its status, shows a number it does not have (or a retired or annulled LEI) as a finding, and gives the group tree by LEI parent; it never links two systems, and Krusgraph calls no register ([REGISTERS.md](REGISTERS.md)) |
| `KRUSGRAPH_REPO_HINTS` | `0` | SCAN2: keys and links a team's dbt or TMDL files declare, as candidates: `repo_hints` on `plan_backend` and `validate_plan`, and `analyze_repo` on the local server ([REPO-HINTS.md](REPO-HINTS.md)) |
| `KRUSGRAPH_SWEEP` | `0` | SW4, SWV1: registers `cost_sweep` (read-only) and shows the Clean up view in `/app` ([COST-SWEEP.md](COST-SWEEP.md)) |
| `KRUSGRAPH_SWEEP_APPLY` | `0` | SW5: registers `sweep_apply`, which switches a schedule off after a dry run and a yes per item, and adds that step to the Clean up view; separate from `KRUSGRAPH_SWEEP` ([COST-SWEEP.md](COST-SWEEP.md)) |
| `KRUSGRAPH_IGNITE` | `0` | IGF1: the semantic model as a data source of `create_data_agent`, and `surge_protection` in capacity answers ([IGNITE.md](IGNITE.md)) |
| `KRUSGRAPH_TOPICS` | `0` | TOPICS1: `semantic_model_draft` with `topics=true` drafts topics (Microsoft, preview) and AI instructions for the semantic model, for a person to review and save with Microsoft's tool; the tool is then in the default listing, and the command line has `krusgraph topics` ([DATA-AGENT-TOPICS-TEMPLATES.md](DATA-AGENT-TOPICS-TEMPLATES.md), section 6) |
| `KRUSGRAPH_AI_REACH` | `0` | COPREAD1: `semantic_model_draft` and `create_semantic_model` say who can ask AI about the model from the start, where, and how a person turns it off; `verify_build` reads the setting back with `Dataset.Read.All`. Krusgraph never changes the setting ([AI-REACH.md](AI-REACH.md)) |
| `KRUSGRAPH_STUCK_COACH` | `0` | COACH1: when a signed-in person comes back to the same place, the Coach block and the cards offer up to three ways on, each with a prompt; also the MCP prompt "I am stuck". Needs `KRUSGRAPH_MCP_APPS`; the prompt and the start card are read at start ([COACHING.md](COACHING.md#coach1-when-a-person-comes-back-to-the-same-place), `fabric_backend/stuck.py`) |
| `KRUSGRAPH_JOIN_TREE` | `0` | GRAPH2a: `join_path` takes `tables=[...]` and answers the smallest join tree over three or more tables ([INFERENCE.md](INFERENCE.md)) |
| `KRUSGRAPH_PATH_AGREEMENT` | `0` | GRAPH2b: `validate_plan` counts whether two paths between the same tables lead to the same row; only `1` or `true` turns it on |
| `KRUSGRAPH_CODE_LISTS` | `0` | XL4: rule C1 in `validate_plan` and the counting drafts: currency, country, unit and date columns bound to a shared dimension only when every filled value is in the public list, values outside it as findings; the gold views say which column splits an amount ([CODE-LISTS.md](CODE-LISTS.md)) |
| `KRUSGRAPH_LOST_ZEROS` | `0` | COPREAD1: rule Z1 in `validate_plan`: counts how many orphans match when one side is padded with zeros, with the matches to expect by chance and an expression to review; also Microsoft's limits for tables from an Excel shortcut ([LOST-ZEROS.md](LOST-ZEROS.md)) |
| `KRUSGRAPH_CROSS_PRODUCTS` | `0` | XDP1: with a customer link accepted, cases and invoices are re-keyed to the shared customer, and the gold notebook builds Customer 360 (`gold.customer_360`) and Quote to cash (`gold.q2c_won`, `gold.q2c_ordered`, `gold.q2c_invoiced`, `gold.q2c_period`); the model on gold has measures per system only, and the dry run and the data agent keep a row link apart from "same customer and period" ([DATA-PRODUCTS-ACROSS-SYSTEMS.md](DATA-PRODUCTS-ACROSS-SYSTEMS.md)) |
| `KRUSGRAPH_PRODUCT_SUGGESTIONS` | `0` | DPROD1: `data_products` in `plan_backend`, `validate_plan` and the start card also suggests data products (can be built now, with a named gap, or not from these tables), with the counts, the questions, the traps and the next call, and `domain_draft` adds them with a contract per product; fixed rules, no AI model, nothing is created. The catalog is described in [DATA-PRODUCT-CATALOG.md](DATA-PRODUCT-CATALOG.md) |
| `KRUSGRAPH_SIE4` | `0` | SIE1: SIE type 4 files as a source: the source card `sie4` (route I8) in the ingest plan, the pack `sie4` over the twelve tables the parser writes, and `sie4.notebook_draft()`, a PySpark draft that reads the files into those tables in the customer's Fabric and prints the ledger checks L1-L6 as counts ([SIE4.md](SIE4.md)) |
| `KRUSGRAPH_BANK_FILES` | `0` | BANK1: the source cards `bank_iso20022` (camt.053, camt.054, pain.001) and `bgmax` in the ingest plan, the pack `bank_files` over the six flattened bank tables (keys, links, the counterparty's name and IBAN as personal data, P1 and P7) and a notebook draft that flattens the files in the customer's Fabric; nothing is created ([BANK-FILES.md](BANK-FILES.md)) |
| `KRUSGRAPH_SERVICE_DESKS` | `0` | SVC1: Zendesk and ServiceNow source cards in the ingest plan, the Zendesk pack, Zendesk `organizations` as a customer master with `external_id` as rule M0, and (with `KRUSGRAPH_CROSS_PRODUCTS`) Zendesk tickets as cases in Customer 360; ServiceNow is a card only ([SERVICE-DESKS.md](SERVICE-DESKS.md)) |
| `KRUSGRAPH_PEPPOL` | `0` | PEPPOL1: the source card `peppol_bis3` (Peppol BIS Billing 3.0 invoices and credit notes as UBL XML files in OneLake, or Dataflow Gen2's XML connector) in the ingest plan with a notebook draft that flattens them, the pack `peppol_bis3` over six tables, the buyers as a customer master and, with `KRUSGRAPH_CONCEPT_MASTERS`, the sellers as a supplier master and the items as a product master; an EndpointID is an M1 identifier only under schemeID 0007, 0192 or 0088 with its check digit holding. Nothing is sent or received ([PEPPOL.md](PEPPOL.md)) |
| `KRUSGRAPH_PAYMENT_REFS` | `0` | PAYREF1: bank payments matched to invoices by their references: D3 (an OCR or RF reference whose check digit holds equals the invoice's payment reference; a candidate counted on the rows) and D4 (the invoice number in the free text with the same amount and currency; review only), findings PR1-PR9 (PR9: a payment that may be in both a BgMax and a camt file), and in an ingest plan with a bank card a draft of the gold views `gold.payment_invoice` and `gold.payment_invoice_match` (T-SQL and Spark SQL); nothing is created ([PAYMENT-REFERENCES.md](PAYMENT-REFERENCES.md)) |
| `KRUSGRAPH_PLAN_MATCHES` | `0` | E2E1: over several schemas, `plan_backend` and `validate_plan` answer with `same_across_systems`: the same customer, product and supplier across the systems, named by the plan and counted in a sentence by the check, the counts the Krusgraph item's Check step gives; nothing is accepted here ([INGEST-PLAN.md](INGEST-PLAN.md)) |
| `KRUSGRAPH_LINK_CHECK` | `0` | E2E2: a link read from names alone (R1, R2, R4) is counted before it is used, with at most 40 statements more per plan: when none of its values is in the target, it is listed under `proposed` with its count and not applied. Two more names are read: a role before a key's name (`OrderDateKey` to `DateKey`) and another row of the same table (`ParentCategoryId`) ([INFERENCE.md](INFERENCE.md)) |
| `KRUSGRAPH_OWN_MASTERS` | `0` | E2E2: the match across systems also takes in a database Krusgraph has no pack or card for, when it has exactly one customer (product, supplier) table by name with a key of its own; its orders carry the shared key ([EXAMPLE-SECOND-COMPANY.md](EXAMPLE-SECOND-COMPANY.md)) |
| `KRUSGRAPH_ROW_CHECKS` | `0` | E2E2: `validate_plan` adds `row_checks`: rows marked deleted in the source (RC1) and records with more than one current row in a history (RC2), and since GOLDSUM1, for SAP tables, a bill posted in another currency (RC3), a supplier invoice that may be there twice (RC4, a candidate to look at) and a document that does not balance (RC5), and since DRAFTSUM1 a document in `ACDOCA` that does not balance in its ledger (RC6), one statement per table and rule; a drafted sum says when it may add several currencies. Counts only, no values ([EXAMPLE-SECOND-COMPANY.md](EXAMPLE-SECOND-COMPANY.md)) |
| `KRUSGRAPH_TRUE_TOTALS` | `0` | GOLDSUM1: the gold views and the silver notebook keep a row whose link finds nothing and name the link in `missing_links`; a line without its document, a row marked deleted and an SAP client with no company code are left out, with the SQL that counts them; SAP billing amounts get a `_signed` column; the semantic model's sums do the same, and an amount whose currency is in a table of its own is kept within one currency. DRAFTSUM1: the same rules in the drafts for Databricks, Snowflake and dbt, the T-SQL views, the semantic views, the shared customer, the drafted query (its joins become LEFT JOIN; since LEFT1 it leaves out and signs the same rows, and says which), the analysis notebook and the agents' instructions, and credit memo requests and returns get a minus in `VBAK` and `VBAP`. Create the silver notebook, the gold views and the pipeline again after changing it ([EXAMPLE-SECOND-COMPANY.md](EXAMPLE-SECOND-COMPANY.md)) |
| `KRUSGRAPH_SAP_LINKS` | `0` | GOLDSUM1: three more links in the SAP pack (a supplier's reconciliation account, and the plant of an order item and a delivery item) and the stock table `MARD` with the storage location in its key ([EXAMPLE-SECOND-COMPANY.md](EXAMPLE-SECOND-COMPANY.md)) |
| `KRUSGRAPH_SAP_MODULES` | `0` | SAPMOD1: three more modules of the SAP pack: inventory (`MKPF`, `MSEG`, `MATDOC`, `MARC`, `MARD`, `MBEW`, `MARM`), the warehouse in SAP EWM (`/SCWM/ORDIM_C`, `/SCWM/ORDIM_O`, `/SCWM/WHO`, `/SCWM/LAGP` and the warehouse request tables in `/SCDL/`, also under landed names such as `SCWM_ORDIM_C`) and production (`AFKO`, `AFPO`, `RESB`, `AFRU`, `MAST`); with `KRUSGRAPH_ROW_CHECKS` as well, six counts on their rows (RC7 to RC12). SAPPLANT1 adds the order master, operations and work centre (`AUFK`, `AFVC`, `AFVV`, `CRHD`), plant maintenance (`QMEL`, `QMIH`, `AFIH`, `EQUI`, `EQUZ`, `ILOA`, `IFLOT`) and ten more counts (RC13 to RC22). No new tool ([SAP-MODULES.md](SAP-MODULES.md)) SAPMORE1: the same switch adds four modules more: the classic warehouse (`LTAK`, `LTAP`, `LQUA`), shipments and handling units (`VTTK`, `VTTP`, `VEKP`, `VEPO`), quality and batches (`QALS`, `MCHA`), cost postings and credit (`COBK`, `COEP`, `UKMBP_CMS_SGM`, `UKM_TOTALS`), and ten counts (RC23 to RC32). SAPMORE2 adds projects (`PROJ`, `PRPS`), a link and traps for purchase requisitions (`EBAN`), foreign trade data (`EIKP`, `EIPO`) and nine counts (RC33 to RC41), RC7 to RC41 in all ([SAP-MODULES-MORE.md](SAP-MODULES-MORE.md)) |
| `KRUSGRAPH_SAP_MOVE` | `0` | SAPMIG1: a move from SAP ERP to SAP S/4HANA, seen from the tables in Fabric. With two schemas named as `schema="<old>+<new>"`, `sap_pack_draft` adds `sap_move` (which old table and column became which new one, each row with its section of SAP's Simplification List; links to rework, filters to look at, custom tables and fields for a person) and `validate_plan` adds `sap_move` (counts and totals of old and new per company code, year and currency; never a verdict on the move); `lineage` adds the items that read a changed table. Tables named as SAP BW names them (`/BIC/`, `/BI0/`) are described in `sap_bw`. No new tool ([the page on the site](https://krusgraph.com/docs/concepts/sap-ecc-to-s4hana)) |
| `KRUSGRAPH_MIGRATION_TOOLS` | `0` | MIGHOST1: registers `migration_plan` and `migration_compare` on the hosted server: a Snowflake or Databricks metadata export planned for Fabric (dry run) and its before-counts compared with the landed tables ([MIGRATE-DATABRICKS-SNOWFLAKE.md](MIGRATE-DATABRICKS-SNOWFLAKE.md) section 4a) |
| `KRUSGRAPH_MIGRATION_KEYS` | `0` | MIGKEYS1: `plan_migration`, `migration_plan` and `migration_compare` add `declared_status` per declared key and link (holds, duplicates, nulls, orphans or not counted), from validate_plan's count; only what holds is offered ([MIGRATE-DATABRICKS-SNOWFLAKE.md](MIGRATE-DATABRICKS-SNOWFLAKE.md) section 4b) |
| `KRUSGRAPH_MIGRATION_SEMANTIC` | `0` | MIGSEM1: a semantic-layer file in the migration export (an Ossie document, a Snowflake semantic view or a Databricks metric view, `.yaml` or `.yml`, or dbt's `semantic_manifest.json`) is read: its keys and relationships become candidates with their own rule, counted by the same validate_plan call (holds, duplicates, nulls, orphans or not counted), and its measures and dimensions are listed as text under `semantic_layer`. OSSMIG1: once Fabric has counted, the links that hold and the metrics DAX can express are drafted as a semantic model (`semantic_layer.model`; nothing is created) ([MIGRATE-DATABRICKS-SNOWFLAKE.md](MIGRATE-DATABRICKS-SNOWFLAKE.md) sections 4d and 4e) |
| `KRUSGRAPH_MIGRATION_METRICS` | `0` | OSSMIG2, only together with `KRUSGRAPH_MIGRATION_SEMANTIC`: a semantic layer's ratios, filters, sums of products and metrics that use other metrics are written in DAX where SQL and DAX give the same answer, and held back with the reason where not; a Snowflake semantic view is also read in its SQL form. `create_semantic_model` lists `metrics` (semantic files as `{file name: text}`, dry run first), and `migration_compare` lists `by` and answers with `semantic_layer.reconcile`: the queries that compare each measure with its source. Two more arguments are in `tools/list` while it is on ([MIGRATE-DATABRICKS-SNOWFLAKE.md](MIGRATE-DATABRICKS-SNOWFLAKE.md) section 4f) |
| `KRUSGRAPH_DB_EXPORT` | `0` | DBEXP1: `plan_migration`, `fabric-backend migrate` (and, with `KRUSGRAPH_MIGRATION_TOOLS`, `migration_plan` and `migration_compare`) take `sqlserver` or `postgres`: the one JSON file a read-only export script prints (catalog views and the engine's row estimates; `fabric-backend db-export-sql`), planned for Fabric with each constraint's state (enforced, disabled, not trusted, NOT VALID, filtered) and I4 mirroring or I5 Copy job per table; nothing connects to the database ([DB-EXPORT.md](DB-EXPORT.md)). DBPATH1: also a counting script the customer runs before the move (each key and link holds, is broken or is not counted; whole numbers only), landing rules for Azure SQL Database, Managed Instance and PostgreSQL's keys, and source cards for PostgreSQL, Oracle, MySQL and Db2 ([NOT-IN-FABRIC-YET.md](NOT-IN-FABRIC-YET.md)) |
| `KRUSGRAPH_OUTSIDE_FABRIC` | `0` | DBSTART1: "My data is not in Fabric yet" in the start tool (`step` `outside`) and in `/app`: which database, then the export, the same on one's own computer, or landing first ([NOT-IN-FABRIC-YET.md](NOT-IN-FABRIC-YET.md)). The export way also needs `KRUSGRAPH_DB_EXPORT` and `KRUSGRAPH_MIGRATION_TOOLS`; without both, only the other ways are shown |
| `KRUSGRAPH_CRITICAL_TABLES` | `0` | GRAPH2d: `analyze_schema` and `lineage` add the bearing tables and links of the plan ([INFERENCE.md](INFERENCE.md)) |
| `KRUSGRAPH_TIME_LINKS` | `0` | IOT1: `suggest_relationships` adds links through a machine and a time (sensor readings to operations), counted, with what it asks; with such an entry in `confirmed`, `create_views` drafts the view that brings the readings down to one row per operation, and `analysis_plan` adds waiting and work per machine and customer and four deeper analyses ([FACTORY-LEAD-TIME.md](FACTORY-LEAD-TIME.md)) |
| `KRUSGRAPH_LATE_PAYERS` | `0` | DSO1: `analysis_plan` adds a `late_payers` part (the tables found for "who pays late, and who do we call first", and what is missing), and `analysis_notebook_draft` with `A2` writes that notebook instead of answering that A2 is planned. The notebook reads SAP's customer ledger (`BSID`, `BSAD`, with `KNB1`, `BKPF` and `KNA1` when they are there) or an invoice table and a payments table, counts in plain Python inside the notebook, reads a customer's name only as a one-way hash, and writes two marked tables in a schema of its own. No new tool and no changed tool description. Off: both tools answer as before ([the docs page](https://krusgraph.com/docs/tutorials/who-pays-late)) |
| `KRUSGRAPH_SUPPLIER_LEAD_TIMES` | `0` | VALUE2: `analysis_plan` adds a `supplier_lead_times` part (the tables found for "do our suppliers deliver when they say", and what is missing), and `analysis_notebook_draft` with `LEAD_TIMES` writes that notebook instead of answering that the analysis is planned. The notebook reads SAP's purchasing tables (`EKKO`, `EKPO`, `EKBE`, and `EKET` for the promised date) once each, joins nothing in SQL, counts in plain Python inside the notebook, keeps the lines that were never received in the count as late, puts the simple count (first receipt, received lines only) beside it, and writes three marked tables in a schema of its own. It forecasts nothing. No new tool and no changed tool description. Off: both tools answer as before ([the docs page](https://krusgraph.com/docs/tutorials/do-suppliers-deliver-on-time)) |
| `KRUSGRAPH_STILL_STOCK` | `0` | VALUE2: `analysis_plan` adds a `still_stock` part and `analysis_notebook_draft` with `STILL_STOCK` writes the notebook "what lies still in the warehouse". Needs `KRUSGRAPH_SAP_MODULES` too, because the SAP pack knows the inventory tables only with it on; without it the part says so. The notebook reads the goods movements (`MATDOC`, or `MSEG` with `MKPF`), `MARD` and `MBEW` once each, joins nothing in SQL, reads each movement by its type and direction (receipt, use, transfer, scrapping, cancellation), and lists per plant the items with stock and no use for 180 days with their value, beside the simple list (no movement of any kind). New items and the items the person names as meant to lie still are shown apart. It forecasts nothing and proposes no stock level. No new tool and no changed tool description. Off: both tools answer as before ([the docs page](https://krusgraph.com/docs/tutorials/what-lies-still)) |
| `KRUSGRAPH_INVOICE_PAIRS` | `0` | VALUE2: `analysis_plan` adds an `invoice_pairs` part and `analysis_notebook_draft` with `INVOICE_PAIRS` writes the notebook "did we pay an invoice twice". It reads the supplier line items `BSIK` and `BSAK` (or `RBKP` without them) once each and gives pairs of invoices that look alike, with the reason for each pair and whether the two are cleared: pairs to look at, never a verdict. It builds on row check RC4, whose exact match is its simple list. Instalments are one invoice, recurring invoices one line, and a pair one of which a credit memo or a reversal took back is set apart. It reads no name, no bank detail and no text, and never prints or writes a reference. Its two result tables hold document numbers and supplier numbers: keep their schema as closed as the ledger. No new tool and no changed tool description. Off: both tools answer as before ([the docs page](https://krusgraph.com/docs/tutorials/invoice-paid-twice)) |
| `KRUSGRAPH_GUID1` | `0` | GUID1: the silver notebook and `create_views` keep a uniqueidentifier column as its 36-character text, so a model on silver or the views keeps it with its keys and links (`fabric_backend/guid_columns.py`) |
| `KRUSGRAPH_BIN2` | `0` | BIN2: the gold notebook adds a `<column>_image` text column for a picture in a binary column, and the model marks it as an image URL ([DIRECT-LAKE.md](DIRECT-LAKE.md)) |
| `KRUSGRAPH_DLK1` | `0` | DLK1: the `create_semantic_model` dry run and `verify_build` say whether the model runs in Direct Lake, and if not, why (`fabric_backend/direct_lake.py`) |
| `KRUSGRAPH_BIND1` | `0` | BIND1: says, from the definitions alone, whether a semantic model reads the tables of the workspace it sits in and a report is bound to a model there (`fabric_backend/model_binding.py`) |
| `KRUSGRAPH_SEE2` | `0` | SEE2: four more known reasons a table is missing from a SQL analytics endpoint, named instead of "sync, then read again" (`fabric_backend/endpoint_cases.py`) |
| `KRUSGRAPH_ONTOLOGY_HONEST_CHECK` | `0` | ONTO2: what `verify_build` may say about an ontology's graph (section 3) |
| `KRUSGRAPH_PLAIN_STATES` | `1` | WORD2, on by default since APPDL1: plain words for the states of a read-back ("matches the dry run"); shown words only. `0` says the state's name, "verified" (section 3) |
| `KRUSGRAPH_DPO1` | `0` | DPO1: the editor offers "About this data product", and the data agent's instructions carry that section (`fabric_backend/product_about.py`) |
| `KRUSGRAPH_RAYFIN_AUTH_EXPLICIT` | `0` | WS2: the App (Rayfin) package's connector names `delegated` authentication when the caller chose none ([RAYFIN-APP.md](RAYFIN-APP.md)) |
| `KRUSGRAPH_RAYFIN_STUDIO_PAGES` | `0` | RAYF2: the App (Rayfin) package also shows the data product itself, read-only: sources, relationship map and the rest of its pages ([RAYFIN-APP.md](RAYFIN-APP.md)) |
| `KRUSGRAPH_LAKEHOUSE_CSN` | on | CSN2: plans of a lakehouse read SAP CSN files from `Files/krusgraph/csn/`; `0` turns that default folder off, a tool's `csn_path` still reads ([SAP-CSN.md](SAP-CSN.md)) |
| `KRUSGRAPH_LAKEHOUSE_UNUSED` | on | MK2: the dry runs read lists of unused measures and columns from `Files/krusgraph/unused/`; `0` turns the read off ([MODEL-HYGIENE.md](MODEL-HYGIENE.md)) |
| `KRUSGRAPH_PIPELINE_EXECUTE` | `0` | n220: tells the server its Entra app holds the opt-in `DataPipeline.Execute.All`, which running or scheduling a pipeline Krusgraph made needs ([SCOPES.md](SCOPES.md)) |
| `KRUSGRAPH_TABLE_COMPARE` | `0` | PERM1: tells the server its Entra app holds the opt-in `Lakehouse.Read.All` and `OneLake.Read.All` for the table comparison ([SCOPES.md](SCOPES.md)) |
| `KRUSGRAPH_CATALOG_WRITE_WORKSPACES` | unset (none) | CA1: the workspace ids, comma separated, where "Publish to OneLake catalog" may write after its dry run and confirm; empty, no workspace |
| `KRUSGRAPH_CALL_SECONDS` | `45` | the time budget of one tool call in seconds (`fabric_backend/budget.py`) |
| `KRUSGRAPH_PROFILE_QUERIES` | `60` | the most profile statements per call; `0` turns profiling off (`fabric_backend/propose.py`) |
| `KRUSGRAPH_PRIVATE_EXT` | on | SEAM1: `off` ignores installed private packages, a check of the open-source path ([PRIVATE-MODULES.md](PRIVATE-MODULES.md)) |
| `KRUSGRAPH_DEBUG_ERRORS` | unset | any value: a failed tool call's answer also carries `debug`, the exception's module and class name, never its text |

**Several of these switches on at once** (SWALL1 and SWALL2, 27 December 2026; `tests/test_swall1_all_switches.py` turns on
every switch whose default is `0` in this file). [SWITCHES.md](SWITCHES.md) has a row per switch: what it needs, which others
it touches, what has been tested and what has not been run in Fabric.

- The packs behind `KRUSGRAPH_BANK_FILES`, `KRUSGRAPH_FORTNOX_PAYMENTS`, `KRUSGRAPH_PEPPOL`, `KRUSGRAPH_SERVICE_DESKS`, `KRUSGRAPH_SIE4` and
  `KRUSGRAPH_SOURCE_CARDS3` are read beside the pack a schema already had, never instead of it (`fabric_backend/packs_together.py`). `plan.pack` stays the
  SAP pack, for example, and the others are under `plan.pack.also` with their own tables. Two packs never read one table.
- When an ingest plan is over 60 000 characters, its long drafts give way before any system is cut: a notebook that both
  bank cards name is written once, the match view of `KRUSGRAPH_PAYMENT_REFS` is named by its digest, and then the
  notebooks' sources are too (as for SIE files). That view reads the invoices of the systems in the plan (Fortnox, Peppol). A plan for five or six systems can
  still be cut; the answer says so under `truncated` or `folded`.
- The tools the switches add have their own place in the listing. With `KRUSGRAPH_ADVANCED_TOOLS=1` and everything on,
  the read-only tools take 92 697 characters, over the 86 250 that hold with the switches off, and `/mcp/read` 87 806. With
  `KRUSGRAPH_SHORT_SCHEMAS=1` as well they take 85 018 and 80 651. Turn on the tools a customer uses rather than all of them.
- Two switches stop the server at start, and say why: `KRUSGRAPH_MARKETPLACE` when its own settings are missing, and
  `KRUSGRAPH_SELF_HOSTED` together with Krusgraph's own services (section 10).

### `/app`, the editor and the website

| Variable | Default | Meaning |
|---|---|---|
| `KRUSGRAPH_APP_ADMINS` | unset (404) | TENANT1: the people who may open `/app/admin/tenants`, as `<tenant id>:<object id>` pairs separated by commas |
| `KRUSGRAPH_STUDIO_VIEW` | `0` | VL4: the studio view in `/app`, read-only ([STUDIO-VIEW.md](STUDIO-VIEW.md)) |
| `KRUSGRAPH_STUDIO_SPLIT` | `0` | VL6: with `KRUSGRAPH_STUDIO_VIEW` on, chat on the left and the map on the right from 1100 px wide |
| `KRUSGRAPH_AGENT_PANE` | `0` | VL6: the agent pane in `/app`, which asks a Fabric data agent of the chosen workspace with the person's own sign-in; it never creates anything |
| `KRUSGRAPH_APP_CLEAN` | `0` | CLEAN1: a calmer `/app` page: a slim bar in place of the site's menu and footer, the conversation from the bar to the bottom of the window, and a button that hides the map ([STUDIO-VIEW.md](STUDIO-VIEW.md)); no other page changes |
| `KRUSGRAPH_APP_HANDOFF` | `0` | APLLM2: the "Continue in your assistant" card after the check and the dry run, a prompt of names only |
| `KRUSGRAPH_APP_DOWNLOADS` | `0` | APPDL1: the "Download the drafts" card after the dry run: the data dictionary, the gold views' SQL and dbt's sources file of the session's plan ([STUDIO-VIEW.md](STUDIO-VIEW.md#download-the-drafts-built-experimental-off-by-default)) |
| `KRUSGRAPH_APP_OSSIE` | `0` | OSSIE2: the "Check an Ossie file" card under the chat: an Ossie file or a Fabric semantic view counted against the rows of the session's Check, and its plan as an Ossie file ([STUDIO-VIEW.md](STUDIO-VIEW.md#check-an-ossie-file-built-off-by-default)) |
| `KRUSGRAPH_AUDIT` | `0` | AUD1: the data audit in `/app` ([DATA-AUDIT.md](DATA-AUDIT.md)) |
| `KRUSGRAPH_BUILD_ALL` | `0` | BLD1: the build screen in `/app`, "Build from this audit" ([BUILD-ALL.md](BUILD-ALL.md)) |
| `KRUSGRAPH_BUILD_PATH` | `0` | DBTC1: the optional step "How do you build today?" after the check in `/app`; it only routes ([CHOOSE-DBT-OR-NOTEBOOKS.md](CHOOSE-DBT-OR-NOTEBOOKS.md)) |
| `KRUSGRAPH_CHECK_POSTGRES` | `0` | SUPA1: a panel on `/check` for Supabase or any PostgreSQL database, without Fabric and without a sign-in ([CHECK-POSTGRES.md](CHECK-POSTGRES.md)) |
| `KRUSGRAPH_CHECK_SNOWFLAKE` | `0` | CHKSRC1: the check for tables in Snowflake on `/check`, without Fabric and without a sign-in ([CHECK-SOURCES.md](CHECK-SOURCES.md)) |
| `KRUSGRAPH_CHECK_DATABRICKS` | `0` | CHKSRC1: the check for tables in Databricks (Unity Catalog) on `/check`, without Fabric and without a sign-in ([CHECK-SOURCES.md](CHECK-SOURCES.md)) |
| `KRUSGRAPH_CHECK_MYSQL` | `0` | CHKSRC1: the check for tables in MySQL or MariaDB on `/check`, without Fabric and without a sign-in ([CHECK-SOURCES.md](CHECK-SOURCES.md)) |
| `KRUSGRAPH_LINK_EVIDENCE` | `0` | EVID1: `suggest_relationships` reads the joins the source's views make (as text, never run), counts them and proposes the ones the plan lacks; it and `validate_plan` give each link one trail of what speaks for and against it and what was not examined. No new tool ([LINK-EVIDENCE.md](LINK-EVIDENCE.md)) |
| `KRUSGRAPH_COLUMN_LINEAGE` | `0` | COLLIN1: the page `/trace`, where every column in SQL files and notebooks is traced back to its source columns in the browser, without a sign-in, and a link to it on `/check` ([COLUMN-TRACE.md](COLUMN-TRACE.md)) |
| `KRUSGRAPH_CHECK_CHIPS` | `0` | CHK1: next-step chips and a link to `/app` in `/check`'s guided demo ([CHECK-CHIPS.md](CHECK-CHIPS.md)) |
| `KRUSGRAPH_ARCHIVE` | `0` | ARCH1: the Archive and Restore steps on the editor's data product page (`fabric_backend/archive.py`) |
| `KRUSGRAPH_PRESCAN` | `0` | PRESCAN1: suggested data products on open (section 3) |
| `KRUSGRAPH_ONELAKE_SAVE` | `0` | WB14: "Save to lakehouse Files" in the editor ([ONELAKE-SAVE-SETUP.md](ONELAKE-SAVE-SETUP.md)) |
| `KRUSGRAPH_PREVIEW` | `0` | only `1`: serves the noindex preview `/example/sales-planning` ([DEMO-SALES-PLANNING.md](DEMO-SALES-PLANNING.md)) |
| `KRUSGRAPH_ORG_LOG` | `0` | ORGLOG1: a row per organisation (tenant id) that signs in: days, calls, the latest error kind and the number of people, in the entitlements table, shown at `/admin/organisations`; read when the server starts for the page, at every call for the counting (section 3 and [USAGE.md](USAGE.md#which-organisations-have-used-it-adminorganisations)) |
| `KRUSGRAPH_ORG_LOG_OURS` | unset | ORGLOG1: the operator's own tenant ids, separated by commas: listed under "Our own" on `/admin/organisations` and left out of its totals |
| `KRUSGRAPH_ORG_LOG_SKIP` | unset | ORGLOG1: tenant ids, separated by commas, that `KRUSGRAPH_ORG_LOG` never counts (an organisation that objected) |
| `KRUSGRAPH_ONBOARDING_FUNNEL` | `0` | ONB1: per organisation, the day of its first sign-in, first tool call without an error and first `validate_plan` without an error, kept in the entitlements table and shown on `/app/admin/tenants`; days only |
| `KRUSGRAPH_METRICS` | on | UM1: `off` counts nothing and writes nothing for the usage page; the page still shows what is stored |

### Tenants, trials and Marketplace

| Variable | Default | Meaning |
|---|---|---|
| `KRUSGRAPH_BLOCKED_TENANTS` | unset | TENANT1: the emergency block, tenant ids separated by commas, refused by the workload, the MCP server and `/app`; read on every request |
| `KRUSGRAPH_TENANT_ACCESS` | unset | TENANT1: `table` admits the workload's tenants from the table too (an active subscription or trial, unless revoked), not only from `KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS` |
| `KRUSGRAPH_TENANT_AUTO_TRIAL` | `0` | TENANT1: with `KRUSGRAPH_TENANT_ACCESS=table`, a tenant with no trial row gets one on its first opening of the workload |
| `KRUSGRAPH_TENANT_TRIAL_DAYS` | `30` | TENANT1: the length of that trial and the admin page's default, 1 to 366 |
| `KRUSGRAPH_APP_TRIAL_NO_MARKETPLACE` | `0` | APBUY1: a trial for a whole organisation started from `/app`'s Create step, without Marketplace |
| `KRUSGRAPH_APP_TRIAL_DAYS` | `30` | APBUY1: the length of that trial, 1 to 366 |
| `KRUSGRAPH_ENTITLEMENTS_SOURCE` | `env` | where the paid-plan check reads entitlements: `env` (`KRUSGRAPH_ENTITLED_TENANTS`) or `table` (`KRUSGRAPH_ENTITLEMENTS_TABLE`) ([ENTITLEMENTS.md](ENTITLEMENTS.md)) |
| `KRUSGRAPH_ENTITLED_TENANTS` | `{}` | JSON, tenant id to features (`["*"]` for all), for the `env` source |
| `KRUSGRAPH_ENTITLEMENTS_TABLE` | unset | `https://<account>.table.core.windows.net/<table>`: the table of the `table` entitlements, and, unless `KRUSGRAPH_MARKETPLACE_TABLE` names another, of the trials, Marketplace rows, access rows and onboarding funnel; read with the managed identity |
| `KRUSGRAPH_UPGRADE_URL` | `/pricing` on the site | where an upgrade answer links when no Marketplace offer URL applies |
| `KRUSGRAPH_MARKETPLACE` | `0` | AU1: the Marketplace landing page, webhook and store, and subscriptions in the tenant checks ([MARKETPLACE-SETUP.md](MARKETPLACE-SETUP.md)) |
| `KRUSGRAPH_MARKETPLACE_TENANT_ID`, `KRUSGRAPH_MARKETPLACE_CLIENT_ID` | unset | the publisher's Entra tenant id and the fulfilment app's id, both GUIDs |
| `KRUSGRAPH_MARKETPLACE_CLIENT_SECRET` | unset | the fulfilment app's client secret, a secret: a secret app setting (a container-app secret or a Key Vault reference), never a plain value |
| `KRUSGRAPH_MARKETPLACE_CLIENT_SECRET_KEYVAULT_URI` | unset | where Key Vault holds that secret, read with the managed identity; then the variable above is not used |
| `KRUSGRAPH_MARKETPLACE_SIGNIN_CLIENT_ID` | unset | n204: the landing page's own sign-in app; unset keeps the site's app |
| `KRUSGRAPH_MARKETPLACE_SIGNIN_CLIENT_SECRET` | unset | that app's client secret, a secret: a secret app setting, never a plain value |
| `KRUSGRAPH_MARKETPLACE_SIGNIN_CLIENT_SECRET_KEYVAULT_URI` | unset | where Key Vault holds that secret |
| `KRUSGRAPH_MARKETPLACE_OFFER_URL` | unset (the listing) | the offer's Marketplace page, for the site's buy link and the upgrade answer; https only |
| `KRUSGRAPH_MARKETPLACE_TABLE` | `KRUSGRAPH_ENTITLEMENTS_TABLE` | the Marketplace rows' table; the identity needs "Storage Table Data Contributor" on it |

### The Fabric workload's engine and editor

| Variable | Default | Meaning |
|---|---|---|
| `KRUSGRAPH_WORKLOAD_CLIENT_ID`, `KRUSGRAPH_WORKLOAD_APP_ID_URI` | unset (routes off) | n166: the workload's own Entra app and its Application ID URI (a comma list while two workload names share the app); with the secret, all three or none |
| `KRUSGRAPH_WORKLOAD_CLIENT_SECRET` | unset | that app's client secret, a secret: a secret app setting, never a plain value |
| `KRUSGRAPH_WORKLOAD_SCOPE` | `user_impersonation` | the delegated scope the editor asks for |
| `KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS` | unset (any consenting tenant) | the tenant ids, comma separated, the workload answers |
| `KRUSGRAPH_WORKLOAD_HOST` | unset | n168: the host name that serves only the hosted editor, `/close` and `/workload/v1` |

### Demo capacity on demand

All of these are off while `KRUSGRAPH_DEMO_CAPACITY_ID` is unset ([DEMO-CAPACITY-ON-DEMAND.md](DEMO-CAPACITY-ON-DEMAND.md)).

| Variable | Default | Meaning |
|---|---|---|
| `KRUSGRAPH_DEMO_CAPACITY_ID` | unset | CA1: the demo capacity's ARM resource id |
| `KRUSGRAPH_DEMO_CAPACITY_WORKSPACES` | unset | the demo workspaces on it, by id or name, comma separated; only a call on one of them wakes it |
| `KRUSGRAPH_DEMO_CAPACITY_IDLE_MINUTES` | `30` | minutes without use before the idle job suspends it, at least 10 |
| `KRUSGRAPH_DEMO_CAPACITY_WAIT_SECONDS` | `20` | how long a reading call waits for it to become Active after a wake, 0 to 30 |
| `KRUSGRAPH_DEMO_CAPACITY_KEEP_AWAKE_UNTIL` | unset | an ISO time before which it is never suspended |
| `KRUSGRAPH_DEMO_CAPACITY_FABRIC_ID` | unset | AUTO3: the same capacity's Fabric id (a GUID) |

### Keys

| Variable | Default | Meaning |
|---|---|---|
| `KRUSGRAPH_SERVER_KEY` | unset (a fixed built-in string) | the key of the hashes that name who owns an operation and of the signed download links, a secret: a secret app setting, never a plain value |

### Self-hosting

Round SELFHOST1 (section 10). Off by default; not yet tried live.

| Variable | Default | Meaning |
|---|---|---|
| `KRUSGRAPH_TENANT_MODE` | unset (`multi`) | SELFHOST1: `single` signs in through one tenant only, `KRUSGRAPH_TENANT_ID`; tokens from any other tenant are refused (section 10) |
| `KRUSGRAPH_TENANT_ID` | unset | SELFHOST1: the customer's tenant id (a GUID), required with `KRUSGRAPH_TENANT_MODE=single` and refused without it |
| `KRUSGRAPH_SELF_HOSTED` | `0` | SELFHOST1: only `/mcp`, `/mcp/read`, `/healthz`, `/health`, the metadata and `/workload/v1/*` are served; Krusgraph's own services stop the start (section 10) |
