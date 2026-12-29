# Business continuity and disaster recovery (BCDR)

Round WL-C2, 4 December 2026. What happens to the hosted Krusgraph service if a part of it fails, and how it comes
back. It states only what is true today and names each gap as a gap. It answers item 2.6 (BCDR, optional at Preview)
of Microsoft's workload publishing requirements (`docs/PUBLISHING-READINESS.md`, stage 3).

**Status: plan written, untested.** No step below has been rehearsed as a recovery. The recovery times are targets,
not measurements and not a promise to a customer; nothing here is an SLA. Nothing was changed in Azure, Entra or
Fabric by this round.

**Round BCDR2 (4 December 2026)** added what can be built without touching Azure: a backup and restore tool for the
Table Storage records (`tools/table_backup.py`), a scheduled workflow that copies them and `deploy/krusgraph.json` to a
container in a second region (`.github/workflows/table-backup.yml`, dormant until the founder sets it up), a rehearsal
runbook with a timing sheet (`docs/BCDR-REHEARSAL.md`) and a service notice on the home page and `/support`. None of it
has run against Azure; the status above still holds. Section 7 says, gap by gap, what is built and what is the founder's.

## 1. What runs where

Read from `deploy/azure_containerapp.py`, `deploy/krusgraph.example.json`, `Dockerfile` and
`fabric_backend/workload_host.py`:

| Part | What | Where | Redundancy today |
| --- | --- | --- | --- |
| The service | One Azure Container App (`app`, default `krusgraph`), Consumption workload profile, 0.25 CPU and 0.5 GiB per replica, `minReplicas` from `min_replicas` (0, 1 or 2; the live configuration has 1, `docs/DEPLOY-NEXT.md`), `maxReplicas` 2 | Azure region from `location`: **Sweden Central** (`swedencentral`) | Up to two replicas in one region. The deploy code sets no zone redundancy and no second region |
| One image, two host names | The same container serves `krusgraph.com` (site, docs, MCP server, OAuth) and `workload.krusgraph.com` (the Fabric editor and its engine API `/workload/v1`); the editor is built into the image (`Dockerfile`, `KRUSGRAPH_WORKLOAD_DIST`) and chosen by the Host header | Same | Same |
| Container Apps environment | `environment`, default `cae-krusgraph` | Same | One |
| Image registry | Azure Container Registry, SKU Basic (`az acr build` builds each commit in Azure) | Same | One registry, no geo-replication |
| Records store | One Azure Table Storage table (default `krusgraphoauth`, `KRUSGRAPH_REGISTRATION_STORE`) in a storage account `Standard_LRS`, no shared keys, no public access; the app reaches it with its managed identity | Same | LRS: copies within one data centre of the region |
| Client secret | The container app secret `entra-secret`, or the Key Vault secret `entra-client-secret` when `key_vault` is set (`docs/OPERATIONS.md` §2, §9) | Same | One |
| Logs | Console lines to Log Analytics when `log_analytics_workspace` is set; retention `log_retention_days` (30 in the live configuration) | Same | One workspace |
| Demo capacity job (optional) | A Container Apps job in the same environment that pauses the demo Fabric capacity (`deploy/demo-capacity-job.sh`) | Same | One |
| Sign-in | The Entra app registrations (the server's app and the workload app) | Microsoft Entra ID, a global service, not in the region | Microsoft's |
| DNS | `krusgraph.com`, `www` and `workload` records at the registrar (Namecheap, `deploy/KRUSGRAPH-START.md`); managed certificates bound by `--bind-domain` and `--update --workload-host` | Registrar; certificates in the Container Apps environment | Registrar's |
| Source code | `Krusmaster/fabric-backend` on GitHub, `main`; automatic deployment of `main` after green CI (`docs/AUTO-DEPLOY.md`) | GitHub | GitHub's, plus every local clone |
| The workload package | `Krusgraph.Modeler` uploaded to Fabric; CI keeps each built package as an artifact for 90 days (`docs/MODELER-GO-LIVE.md`) | The customer's and the publishing tenant's Fabric | Fabric's |

## 2. What state exists, and where it is stored

**What Krusgraph holds.** The only state on Krusgraph's side is in the one Table Storage table, in server memory and in
the logs (`fabric_backend/registration_store.py`, `fabric_backend/operations.py`, `fabric_backend/flow_state.py`,
`docs/TRUST-PACK.md` §2):

| State | Store | Kept | Holds |
| --- | --- | --- | --- |
| `txn`, `code`, `used`, `family` (sign-ins of MCP clients other than Claude) | Table | 10 minutes to at most 90 days | Sign-ins in progress and Microsoft's tokens, encrypted with Krusgraph's registration key |
| `consent` (a user approved a client for a redirect address) | Table | 180 days | A keyed hash of the user, the client id and name, the redirect address, a date |
| `op` (the background operations of the editor and of `/app`, such as a Create in progress; a file downloaded from the editor) | Table | 2 days; a file 10 minutes | Item, table and column names, states, counts and Fabric's messages; the owner as a hash |
| `flow` (the guided path's decisions in the chat) | Table | 4 hours | Accepted and rejected keys and links, the step last shown |
| `democap` (the demo capacity's last use and wake-ups) | Table | Up to 14 days | Times only |
| `orglog` (a row per organisation that uses the service, off by default: `KRUSGRAPH_ORG_LOG`) | Table (`KRUSGRAPH_ENTITLEMENTS_TABLE`) | 180 days after the latest day; the people's hashes 30 days | The tenant id, days, the number of calls, the latest error kind, salted hashes, a typed name. Left out of the backup, so a deleted row stays deleted |
| Tokens for Fabric and SQL | Server memory, per replica | Until shortly before they expire | Never written to disk or logs |
| Rate-limit counters | Server memory, per replica | Rolling minutes and hours | Salted hashes |
| Console and usage lines | Log Analytics | `log_retention_days` | Route, outcome, duration; no token, body, table contents or item names |
| Marketplace subscriptions, entitlements, trials | A Table Storage table (`KRUSGRAPH_ENTITLEMENTS_TABLE`) | — | **Off by default** (`marketplace`, `entitlements` and `trial` were false in the live configuration on 4 December 2026, when this was written). The Marketplace offer is live since 8 December 2026, and a purchase is recorded there: `--doctor` shows what is on now |

**What stays in the customer's Fabric.** The Krusgraph item's own definition (`review.json`, `source.json`,
`outputs.json`, `item.json`: the accepted keys and relationships, the chosen source, what to build and the ids of what
was built) is stored by Fabric with the item, in the customer's workspace
(`workload/Workload/app/items/ModelItem/ModelItemDefinition.ts`). Every item Krusgraph builds (notebooks, views,
pipeline, semantic model, report, API for GraphQL, ontology, data agent) is an ordinary Fabric item in the customer's
workspace. The customer's tables are read in the customer's Fabric; Krusgraph stores none of their rows. Sample rows
and query results that a person asks for in the chat pass through the server's memory to the person's client and are
not kept (`docs/TRUST-PACK.md` §2).

So a failure on Krusgraph's side cannot lose a customer's plan, decisions or built items. It can stop the editor and
the MCP tools from working until the service is back.

## 3. What is lost when something fails

| Failure | What stops | What is lost | What survives |
| --- | --- | --- | --- |
| A replica restarts or a new revision starts | Requests on that replica | Tokens and rate-limit counters in its memory: users of that replica sign in again; a Create that replica was running shows as `lost` | The table; the other replica; the customer's items. A `lost` Create's items may exist in Fabric and are adopted on the next Create through `outputs.json` (`fabric_backend/operations.py`) |
| A bad deployment | The new build | Nothing stored | The previous image in the registry: the automatic deploy rolls back to it when its checks fail (`deploy/auto_deploy.py rollback`, `docs/AUTO-DEPLOY.md`) |
| The container app is deleted or broken beyond a rollback | The site, the MCP server, the editor in Fabric (it loads from `workload.krusgraph.com`) | Memory state; the app's secrets if the client secret lived only in the app (not in Key Vault) | The table, the registry, Key Vault, logs, Entra, DNS, the customer's items and item definitions |
| The storage account or table is lost | MCP sign-ins of clients other than Claude; background operations and the chat's flow state | Every record in the table (sections 2 and 8.3 of `docs/OPERATIONS.md`): users approve their client once more and sign in again; a Create in progress is `lost`; a chat path starts again | Everything in the customer's Fabric |
| **Sweden Central is unavailable** | Everything Krusgraph runs: the site, the MCP server, the editor and its engine | The image registry, the table, Key Vault and its secrets, the logs, until the region returns, or for good if it does not | Entra, DNS, GitHub, every local clone, the workload package in Fabric, and every customer's items and item definitions in their own regions. Fabric items Krusgraph built keep running without Krusgraph |
| GitHub is unavailable | Automatic deployment | Nothing | The running service; any local clone can deploy with `--update` |
| The founder is unavailable | Any recovery that needs a person | Nothing by itself | `docs/OPERATIONS.md` §9 says what someone else needs; **gap:** no deputy is named |

## 4. How to redeploy (the commands in this repository)

All run in Azure Cloud Shell, signed in to the directory and subscription the service runs in.

**A new version, or the same version again** (`docs/OPERATIONS.md` §0):

```bash
git clone https://github.com/Krusmaster/fabric-backend && cd fabric-backend &&
bash deploy/krusgraph.sh --from-azure --update &&
curl -s https://krusgraph.com/health
```

`--from-azure` rebuilds `deploy/krusgraph.json` from the running app; `--update` builds the image with
`az acr build` and points the app at it, then checks `/healthz`, the home page, `/docs`, `/privacy`, the OAuth
metadata and `POST /mcp`.

**Back to the previous build.** The automatic deploy does this by itself when a check fails. By hand: check out the
last good commit of `main` and run `bash deploy/krusgraph.sh --update` (`docs/INCIDENT-RESPONSE.md` §3), or pick the
previous revision under the container app's **Revisions** in the Azure portal. The tagged versions are in
`docs/OPERATIONS.md` §7.

**The state of the service in one table:**

```bash
bash deploy/krusgraph.sh --doctor        # or --from-azure --doctor; reads only
```

**A fresh deployment, for example in another region** (`deploy/KRUSGRAPH-START.md`, `docs/OPERATIONS.md` §9 item 4).
With a saved `deploy/krusgraph.json` (copy it off the region in advance; `--from-azure` needs the running app), set
`location` (and a new `resource_group`, `environment`, `registry` if the old names are still taken) and run:

```bash
bash deploy/krusgraph.sh --check          # directory, subscription, app and consents; creates nothing
bash deploy/krusgraph.sh                  # full run: creates or reuses every resource; asks for the client secret
bash deploy/krusgraph.sh --status         # the DNS records to set at the registrar
bash deploy/krusgraph.sh --bind-domain    # after the records resolve: managed certificates
bash deploy/krusgraph.sh --update --workload-host    # workload.krusgraph.com and the KRUSGRAPH_WORKLOAD_* settings
bash deploy/krusgraph.sh --doctor
```

Then, by hand, what the full run does not bring back:

1. **The client secret.** A new one in Entra (App registrations → Certificates & secrets) when the old value is gone
   with the region; give the same new value to Anthropic for the Claude directory listing (`docs/OPERATIONS.md` §9
   item 3). `--key-vault` moves it into a vault in the new region.
2. **Client registration** (`docs/OPERATIONS.md` §6, printed by `bash deploy/krusgraph.sh --client-registration`):
   a new storage account and table, a new registration key, the setting `KRUSGRAPH_REGISTRATION_STORE`. With a new key,
   every earlier sign-in and consent of an MCP client other than Claude ends; those users sign in again.
3. **The usage salt and the metrics token** (container app secrets `usage-salt` and `metrics-token`,
   `docs/OPERATIONS.md` §3): new values.
4. **Logs and budget:** `--log-analytics` with a workspace in the new region, `--budget`.
5. **The workload:** nothing to upload. The package points at `workload.krusgraph.com`, which follows DNS. The Entra
   workload app and its redirect addresses do not change. The allowed tenants come from `workload_allowed_tenants` in
   the saved `deploy/krusgraph.json`.
6. **Automatic deployment:** update the GitHub variables `KRUSGRAPH_RESOURCE_GROUP` and `KRUSGRAPH_APP`, and give the
   deploy identity Contributor on the new resource group (`docs/AUTO-DEPLOY.md` steps 2 and 3).
7. **The demo capacity job,** if it was set up: `deploy/demo-capacity-job.sh` again.

## 5. Backups

| What | Backup today | Gap |
| --- | --- | --- |
| Code, workload manifest, deploy scripts | GitHub plus local clones; CI keeps each workload package 90 days | None for recovery |
| Images | The registry in the same region; the image can be rebuilt from any commit with `--update` | No copy outside the region, and none is needed while a rebuild from the repository works |
| The table's `consent` records, and its `usage` and `democap` rows | **Built (BCDR2), not yet run:** `tools/table_backup.py export` writes every table the code names to JSON Lines with a manifest; `restore` writes them back, idempotently, leaving expired records out (`docs/BCDR-REHEARSAL.md`). `.github/workflows/table-backup.yml` runs it daily into a blob container in a second region once part A of the runbook is done. The older `bash deploy/krusgraph.sh --backup` (consent only, `docs/OPERATIONS.md` §8.3) still works | **Gap until the founder does part A:** no backup has been taken and none is scheduled. A restore of consents only helps while the registration key is the same. Losing them means each such user approves their client once more |
| The table's other records | None, by design: the sign-in records that carry Microsoft's tokens (`txn`, `code`, `used`, `family`) and the short-lived `op` and `flow` records are left out of the export (`SKIP` in the tool), and so are the `orglog` rows, so that a deletion is final; they expire within minutes to days and a sign-in replaces them | None |
| Marketplace, entitlement and trial tables | Exported by the same tool when their settings are set | **As the consent records above:** no backup has been taken, and since the offer went live (8 December 2026) the table can hold subscriptions |
| `deploy/krusgraph.json` | Git-ignored; rebuilt from the running app with `--from-azure`. **Built (BCDR2), not yet run:** the backup workflow copies it with the same code when `KRUSGRAPH_BACKUP_CONFIG` is `on`; by hand, one `az storage blob upload` (runbook A5) | **Gap until the founder does part A:** with the region gone, `--from-azure` has nothing to read and no copy is kept outside the region yet (it holds ids and names, no secret) |
| Client secret, registration key, usage salt, metrics token | None, by design: each can be replaced with a new value | A new client secret also has to reach Anthropic for the Claude listing |
| Log Analytics | None | Logs of the outage period may be lost with the region |
| Customer plans, decisions and built items | Not Krusgraph's to back up: they are Fabric items and item definitions in the customer's workspace, under the customer's own Fabric backup, Git integration and retention | None on Krusgraph's side |

## 6. Recovery targets (proposed, untested)

**For the founder to confirm.** These are targets, not measurements: none has been rehearsed, and one person does
everything, so each assumes the founder is reachable. Outside working hours, add the time until he is.

| Failure | Recovery time objective (RTO), target | Recovery point objective (RPO), target |
| --- | --- | --- |
| A bad deployment | 30 minutes (the automatic rollback, or `--update` from the last good commit) | Nothing stored is lost |
| The container app broken, region up | 4 hours (`--from-azure --update`, or a full run in the same resource group) | Nothing in the table is lost; memory state is lost |
| The table lost, region up | 1 working day | Since the last backup (today: none, so all of them; with the daily workflow on, up to about 24 hours); the records left out of the backup are not restored |
| Sweden Central lost | 2 working days (a full run in another region, DNS, a new client secret, client registration) | As the row above; Krusgraph holds no customer data whose loss needs a restore |

Measured: nothing yet. `docs/BCDR-REHEARSAL.md` says how to measure RTO and RPO in a rehearsal, and what "done"
means; the measured figures go here, next to the targets, with the date.

Not stated: an uptime figure or SLA. Item 5.2 and the 99.9% general requirement are open decisions (D4 in
`docs/PUBLISHING-READINESS.md`).

## 7. Gaps

Each gap with its state after round BCDR2. "Built" means code or a document in this repository; nothing in it has
run against Azure.

| # | Gap | State | What still needs the founder |
| --- | --- | --- | --- |
| 1 | **Untested.** No recovery has been rehearsed; `--doctor` and `--backup` have not run against the live subscription (`docs/OPERATIONS.md` §8); a full run in a second region has not been tried | **Open.** The runbook is written (`docs/BCDR-REHEARSAL.md`): the steps, a timing sheet, and what "done" means (RTO and RPO measured, not promised) | Run the rehearsal (about half a day, parts B to F) and write the measured figures into section 6 |
| 2 | **One region, no zone redundancy, no standby.** A loss of Sweden Central stops the service until a redeploy | **Open.** Unchanged; the rehearsal is the redeploy in a second region, written out step by step | Decide whether a standby or zone redundancy is wanted; until then, recovery is a redeploy |
| 3 | **No consent backup taken or scheduled,** none kept outside the region | **Built, dormant.** `tools/table_backup.py` (export and idempotent restore, the tables taken from the code, `--dry-run`) and the daily workflow `.github/workflows/table-backup.yml` into a container in a second region, with its own least-privilege identity | Part A of the runbook (storage account, identity, three role assignments, six repository variables, one test run) |
| 4 | **No copy of `deploy/krusgraph.json` outside the region** | **Built, dormant.** The backup workflow copies it with `KRUSGRAPH_BACKUP_CONFIG` on; or by hand (runbook A5) | The same part A, with the Reader role and the variable; or the manual upload after each change |
| 5 | **The client secret** may live only in the container app (`key_vault` is optional); with the region gone it is replaced, and the new value also has to reach Anthropic | **Open.** Unchanged; the runbook names it (part G) | Nothing to build: replacing it is the plan. The registration key is the same question: consents restore usefully only if the old key survives somewhere outside the region |
| 6 | **One person.** No deputy is named (`docs/OPERATIONS.md` §9, `docs/INCIDENT-RESPONSE.md` §6) | **Open.** Nothing to build in code | Name a deputy and give them the access in `docs/OPERATIONS.md` §9 item 1 |
| 7 | **Alerts** (5xx and `/health` from three locations) written but not confirmed switched on (`docs/INCIDENT-RESPONSE.md` §1), so an outage may be noticed by a user first | **Open.** The runbook's part B lists the read-only commands that show whether they exist | Check in the portal or with those commands, and switch them on (`docs/OPERATIONS.md` §4) |
| 8 | **No status page** (item 5.3, optional); `/health` only | **Partly built.** A service notice set by one setting, `KRUSGRAPH_SERVICE_NOTICE`, shows on the home page and `/support` (runbook part D). It cannot show when the whole service is down; an off-site status page is planned, no date | Decide whether an off-site status page is wanted, and where |

## 8. What a customer can rely on, and do

- An outage of Krusgraph stops the Krusgraph editor and the MCP tools. It does not stop or change the items Krusgraph
  built: notebooks, pipelines, semantic models, reports, APIs and agents run in Fabric without Krusgraph.
- The Krusgraph item's plan and decisions stay in the item's definition in the customer's workspace and open again when
  the service is back.
- A customer who wants its own copy of the service can run the same code in its own Azure subscription and region
  (`deploy/KRUSGRAPH-START.md`).
- Incidents and how customers hear about them: `docs/INCIDENT-RESPONSE.md`.
