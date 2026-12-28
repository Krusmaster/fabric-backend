# BCDR rehearsal: rebuild Krusgraph in a second region

Round BCDR2, 4 December 2026. The exact steps to rebuild the hosted Krusgraph service from nothing in a second Azure
region, from this repository and the table backup, and a sheet to time them. It goes with `docs/BCDR.md`, which says
what runs where and what each failure loses.

**Status: written, not run.** No step below has been rehearsed. The backup tool (`tools/table_backup.py`) is
unit-tested against a fake Table service (`tests/test_bcdr2_table_backup.py`); it has not run against Azure, Azurite or
any real table. The scheduled workflow (`.github/workflows/table-backup.yml`) is dormant until part A is done. The
recovery times in `docs/BCDR.md` §6 stay targets until a rehearsal measures them. The `az` commands here follow the
Azure CLI's documented parameters and have not been run either; a rehearsal is also their first test.

A rehearsal builds a **separate copy** under new names in the second region and a rehearsal host name. It does not
touch the live service, its DNS records, its client secret or its table. Everything it creates is deleted in part F.

## What "done" means

A rehearsal is done when all of these are true, and not before:

1. Every row of the timing sheet (part E) has a start and an end time in UTC, or says why it was skipped.
2. The rehearsal host answers `/health` with `{"status":"ok"}` and `bash deploy/krusgraph.sh --doctor` shows no `FEL`
   row.
3. The restore printed its counts and they match the backup's `manifest.json` (entities, less those it reports as
   expired).
4. The **RTO and RPO are measured** (part E, last rows) and written into `docs/BCDR.md` §6 next to the targets, with
   the date. A target that was missed stays in the table as missed.
5. Part F is done: the rehearsal resources, the temporary client secret, the temporary redirect address and the
   rehearsal DNS records are gone.
6. What went wrong or was unclear is written down, as changes to this file or as gaps in `docs/BCDR.md` §7.

A rehearsal that stops part-way is recorded as **partial**, with the step it stopped at; its times are not an RTO.

## Part A. One-time setup of the off-region backup (the founder, about 20 minutes)

Use the Azure portal or Cloud Shell in Krusgraph's directory. Nothing here is a secret; nothing goes into the
repository.

### A1. A storage account in the second region

Pick the second region (an EU region; the choice is the founder's). Then:

```bash
BK_RG=rg-krusgraph-backup              # a resource group of its own, in the second region
BK_REGION=<second region>              # for example northeurope
BK_ACCOUNT=<globally unique name>      # 3-24 lower-case letters and digits
BK_CONTAINER=table-backup
az group create --name "$BK_RG" --location "$BK_REGION"
az storage account create --name "$BK_ACCOUNT" --resource-group "$BK_RG" --location "$BK_REGION" \
  --sku Standard_LRS --kind StorageV2 --min-tls-version TLS1_2 \
  --allow-blob-public-access false --allow-shared-key-access false
az storage account blob-service-properties update --account-name "$BK_ACCOUNT" --resource-group "$BK_RG" \
  --enable-versioning true --enable-delete-retention true --delete-retention-days 30 \
  --enable-container-delete-retention true --container-delete-retention-days 30
az storage container create --account-name "$BK_ACCOUNT" --name "$BK_CONTAINER" --auth-mode login
```

Shared keys off and public access off, like the live account. Versioning and soft delete keep a copy for 30 days even
if a backup is overwritten or deleted. Optional: a lifecycle rule that deletes blobs under `krusgraph/` after 90 days
(**Storage account → Data management → Lifecycle management**), and a time-based immutability policy on the container
so that not even the workflow's identity can delete a backup inside the period.

Your own account needs **Storage Blob Data Contributor** on the container to run the commands in part C (Owner on the
resource group does not include data access).

### A2. An identity for the workflow, and only the roles it needs

1. **Microsoft Entra ID → App registrations → New registration.** Name `krusgraph-github-backup`, single tenant, no
   redirect URI. Copy its **Application (client) ID**. Do not reuse `krusgraph-github-deploy`: that one has
   Contributor on the service's resource group, and the backup needs none of it.
2. **Certificates & secrets → Federated credentials → Add credential**, exactly as `docs/AUTO-DEPLOY.md` step 1
   (Organization `Krusmaster`, Repository `fabric-backend`, Entity type *Branch*, branch `main`, the immutable ids),
   name `github-main-backup`. A scheduled run runs on `main`, so the same subject applies:
   `repo:Krusmaster@44801570/fabric-backend@1428587556:ref:refs/heads/main`. No client secret.
3. Role assignments, each on the narrowest scope:

| Role | Scope | Why |
| --- | --- | --- |
| Storage Table Data Reader | the table `krusgraphoauth` in the live storage account (and the subscription table, `KRUSGRAPH_ENTITLEMENTS_TABLE`, when one is set) | read the records |
| Storage Blob Data Contributor | the container `table-backup` in the backup account | write the backup |
| Reader | the live resource group | only if `KRUSGRAPH_BACKUP_CONFIG` is `on`: rebuild `deploy/krusgraph.json` from the running app |

The table scope is `/subscriptions/<sub>/resourceGroups/<rg>/providers/Microsoft.Storage/storageAccounts/<account>/tableServices/default/tables/krusgraphoauth`;
the container scope is `/subscriptions/<sub>/resourceGroups/rg-krusgraph-backup/providers/Microsoft.Storage/storageAccounts/<backup account>/blobServices/default/containers/table-backup`.
Assigning roles needs Owner or User Access Administrator (`docs/OPERATIONS.md` §6).

If the live storage account ever gets a network firewall, GitHub's runners cannot reach it; then run part C's export
from Cloud Shell instead, by hand.

### A3. Repository variables

GitHub → **Krusmaster/fabric-backend → Settings → Secrets and variables → Actions → Variables**. `AZURE_TENANT_ID`
and `AZURE_SUBSCRIPTION_ID` already exist for the deploy workflow (if the backup account is in another subscription,
the workflow cannot reach both; keep it in the same one). Add:

| Name | Value |
| --- | --- |
| `AZURE_BACKUP_CLIENT_ID` | the client ID from A2 |
| `KRUSGRAPH_BACKUP_ACCOUNT` | the backup storage account's name |
| `KRUSGRAPH_BACKUP_CONTAINER` | `table-backup` |
| `KRUSGRAPH_REGISTRATION_STORE` | the app's own value, `https://<account>.table.core.windows.net/krusgraphoauth` |
| `KRUSGRAPH_BACKUP_CONFIG` | `on` to also copy `deploy/krusgraph.json` (needs the Reader role above), otherwise leave it out |
| `KRUSGRAPH_BACKUP` | `on` |

`KRUSGRAPH_RESOURCE_GROUP` and `KRUSGRAPH_APP` from the deploy workflow are reused for the configuration copy. None of
these is a secret. The table addresses are read under the same names the container app uses; which names exist is read
from the code (`python3 tools/table_backup.py list`).

### A4. One test run

**Actions → Table backup → Run workflow** on `main`. The summary should say how many entities were exported per table
and `Uploaded to the backup container as krusgraph/<time>`. Then, in Cloud Shell, list it:

```bash
az storage blob list --auth-mode login --account-name "$BK_ACCOUNT" --container-name table-backup \
  --prefix krusgraph/ --query "[].name" -o tsv | tail -5
```

After that it runs every day at 02:23 UTC. **Pause:** set `KRUSGRAPH_BACKUP` to `off`. **Remove:** delete the
role assignments and the app registration from A2.

### A5. Without the workflow

The same export by hand, from Cloud Shell with your own sign-in (your account needs Storage Table Data Reader on the
table):

```bash
export KRUSGRAPH_REGISTRATION_STORE=https://<account>.table.core.windows.net/krusgraphoauth
python3 tools/table_backup.py export --out ~/table-backup-$(date -u +%Y%m%dT%H%M%SZ)
```

and a copy of `deploy/krusgraph.json` after each change to it:

```bash
az storage blob upload --auth-mode login --account-name "$BK_ACCOUNT" --container-name table-backup \
  --name "config/krusgraph-$(date -u +%Y%m%d).json" --file deploy/krusgraph.json
```

## Part B. Before a rehearsal (the founder, 15 minutes, the day before)

1. **Choose the names**, all new, so nothing collides with the live service: resource group `rg-krusgraph-dr`,
   environment `cae-krusgraph-dr`, app `krusgraph-dr`, identity `krusgraph-dr-pull`, a registry name (globally
   unique), no Key Vault (leave `key_vault` empty for the rehearsal), and a rehearsal host name such as
   `dr.krusgraph.com`.
2. **Check the backup exists** (A4's list command) and note the time of the newest one.
3. **Check the alerts** (`docs/BCDR.md` §7 gap 7), read only:
   `az monitor metrics alert list --resource-group <rg> -o table` and `az monitor scheduled-query list --resource-group <rg> -o table`.
   Write down what exists. A rehearsal does not create them; it records whether they are there.
4. **Have at hand:** Owner (or Contributor plus User Access Administrator) on the subscription, an owner of the
   Entra app (for a temporary client secret), and the registrar login for the rehearsal DNS records.
5. **Print part E** or open it in an editor.

## Part C. The rehearsal (each step is one row of the timing sheet)

Write the time in UTC at the start and end of each step. **T0** is the moment you start step C1: the time a real
outage would be declared.

**C1. A shell and the code.** Open Azure Cloud Shell (Bash) in Krusgraph's directory.

```bash
az account set --subscription <the subscription>
git clone https://github.com/Krusmaster/fabric-backend && cd fabric-backend
```

**C2. The newest backup.** From the second region only; nothing from the live region is read from here on, as if it
were gone.

```bash
BK_ACCOUNT=<backup account>
LATEST=$(az storage blob list --auth-mode login --account-name "$BK_ACCOUNT" --container-name table-backup \
  --prefix krusgraph/ --query "sort_by([], &name)[-1].name" -o tsv | cut -d/ -f2)
az storage blob download-batch --auth-mode login --account-name "$BK_ACCOUNT" --source table-backup \
  --pattern "krusgraph/$LATEST/*" --destination ~/restore
BACKUP=~/restore/krusgraph/$LATEST
python3 -c "import json,sys; m=json.load(open(sys.argv[1])); print(m['exported'], [(t['table'], t['entities']) for t in m['tables']])" "$BACKUP/manifest.json"
```

Write the `exported` time on the sheet: it is the recovery point.

**C3. The configuration.** Start from the copied `krusgraph.json` (`$BACKUP/krusgraph.json`, or the latest
`config/krusgraph-*.json`), and set the rehearsal's names and region:

```bash
cp "$BACKUP/krusgraph.json" deploy/krusgraph.json
python3 - <<'PY'
import json
p = "deploy/krusgraph.json"
c = json.load(open(p))
c.update(location="<second region>", resource_group="rg-krusgraph-dr", environment="cae-krusgraph-dr",
         app="krusgraph-dr", identity="krusgraph-dr-pull", registry="<new registry name>",
         domain="dr.krusgraph.com", include_www=False, key_vault="", log_analytics_workspace="",
         budget_amount=0, budget_email="", workload_host="", min_replicas=1)
json.dump(c, open(p, "w"), indent=2)
PY
```

The workload host is left out of a rehearsal: `workload.krusgraph.com` must keep pointing at the live service.

**C4. Check.** `bash deploy/krusgraph.sh --check` (directory, subscription, app and consents; creates nothing).

**C5. A temporary client secret.** Entra → the app registration → **Certificates & secrets → New client secret**,
description `dr-rehearsal-<date>`, expiry the shortest offered. Adding a secret does not change the existing one. The
value is typed once into the next step and nowhere else.

**C6. The full run.** `bash deploy/krusgraph.sh` creates the resource group, registry, identity, environment and app
in the second region, builds the image from this checkout with `az acr build`, and asks for the client secret.

**C7. DNS.** `bash deploy/krusgraph.sh --status` prints the records for `dr.krusgraph.com`. Add them at the
registrar. Note the time they resolve (`nslookup dr.krusgraph.com`).

**C8. Certificate.** `bash deploy/krusgraph.sh --bind-domain`.

**C9. Client registration and its table.** `bash deploy/krusgraph.sh --client-registration` prints the steps for a new
storage account and table in the second region, the role for the app's identity, a new registration key and the
setting `KRUSGRAPH_REGISTRATION_STORE`. Run them from the top (`docs/OPERATIONS.md` §6 lists what the first run
taught). Give your own account Storage Table Data Contributor on the new table for the next step.

**C10. Restore.** Into the new table:

```bash
export KRUSGRAPH_REGISTRATION_STORE=https://<new account>.table.core.windows.net/krusgraphoauth
python3 tools/table_backup.py restore --from "$BACKUP" --dry-run
python3 tools/table_backup.py restore --from "$BACKUP"
python3 tools/table_backup.py restore --from "$BACKUP"          # again: must say 0 inserted, all kept
```

With the new registration key from C9, the restored consent records match nobody; that is expected (the user hash is
keyed with the old key). The step measures that the records come back. In a real loss of the region they only help if
the registration key survived (part G).

**C11. The rest of the settings.** Usage salt and metrics token (`docs/OPERATIONS.md` §3) if the rehearsal should
cover them; otherwise mark the row skipped.

**C12. Checks.**

```bash
curl -s https://dr.krusgraph.com/health
bash deploy/krusgraph.sh --doctor
```

Optional, to test sign-in: add the web redirect address that `--client-registration` prints for the server's
`/oauth`, with the rehearsal host in place of `krusgraph.com`, to the Entra app; add `https://dr.krusgraph.com/mcp` as
a custom connector in Claude, sign in, and run `list_workspaces`. Write down whether it worked.

**C13. End.** The time the last check of C12 passed is **T_ready**.

## Part D. The service notice, and telling people

**The notice on the site** (built in BCDR2). With the service up but a part of it down, set a short notice; it shows
at the top of the home page and `/support`, escaped, at most 400 characters:

```bash
az containerapp update --name <app> --resource-group <rg> \
  --set-env-vars KRUSGRAPH_SERVICE_NOTICE="Sign-in for MCP clients other than Claude is down since 09:10 UTC. Claude is not affected."
az containerapp update --name <app> --resource-group <rg> --remove-env-vars KRUSGRAPH_SERVICE_NOTICE    # when it is over
```

Each change starts a new revision, so it shows within a minute or two. `--update` and the automatic deploy keep it
(they add and replace only their own variables). It is not a status page: when the whole service or the region is
down, nobody sees it.

**When everything is down,** the site cannot say so. What exists today: the customer notice in
`docs/INCIDENT-RESPONSE.md` §4, sent by the founder. An off-site status page (for example a static page on another host, or a
pinned issue in this repository) is **planned, no date**; the founder decides whether and where. Nothing in this repository
posts anything by itself.

## Part E. Timing sheet

Copy this table for each rehearsal. Times in UTC, `HH:MM`.

| Step | Started | Ended | Minutes | Notes (blocked by, what was unclear) |
| --- | --- | --- | --- | --- |
| T0, C1 shell and code | | | | |
| C2 newest backup; its `exported` time: ______ | | | | |
| C3 configuration | | | | |
| C4 `--check` | | | | |
| C5 temporary client secret | | | | |
| C6 full run | | | | |
| C7 DNS records; resolved at: ______ | | | | |
| C8 `--bind-domain` | | | | |
| C9 client registration and table | | | | |
| C10 restore; inserted ____ kept ____ expired ____ | | | | |
| C11 other settings | | | | |
| C12 checks; sign-in tested yes / no | | | | |
| **T_ready** | | | | |
| **RTO measured** = T_ready − T0 | | | | |
| **RPO measured** = T0 − the backup's `exported` time | | | | |
| Records written after the backup (lost) | | | | see below |

**Records lost.** For a rehearsal, count what the live table got after the backup, read only, from your own
account:

```bash
az storage entity query --account-name <live account> --table-name krusgraphoauth --auth-mode login \
  --filter "PartitionKey eq 'consent' and Timestamp gt datetime'<exported time>'" --select RowKey --query "length(items)"
```

The RTO measured includes the time spent waiting for DNS and for the person; say so in the notes rather than taking
it out. With the daily schedule, the RPO is at most about 24 hours plus the time the run takes; the rehearsal measures
the real figure.

## Part F. After the rehearsal (the founder)

1. Delete the rehearsal resources. Check the name twice; this cannot be undone, and it must never be the live group:
   `az group delete --name rg-krusgraph-dr`
2. Delete the temporary client secret (C5) and, if added, the rehearsal redirect address (C12) in Entra.
3. Remove the `dr` DNS records at the registrar.
4. Delete `~/restore` in Cloud Shell.
5. Write the measured RTO and RPO into `docs/BCDR.md` §6 and the date into its status line, and add a fragment in
   `changelog.d/`.

## Part G. In a real loss of the region: what differs from the rehearsal

- C3 keeps `domain` as `krusgraph.com`, `include_www` as it was, and sets `workload_host`; after C8 run
  `bash deploy/krusgraph.sh --update --workload-host` (`docs/BCDR.md` §4 item 5).
- C5 is a real new client secret, and the same value goes to Anthropic for the Claude directory listing
  (`docs/OPERATIONS.md` §9 item 3).
- C7 changes the live records `@`, `www` and `workload` at the registrar to the new app.
- Before C10, decide about the registration key: restored consents only help if the old key is still available (a
  Key Vault outside the lost region, if the founder keeps one; today none is). Without it, skip C10; users approve their
  client once more.
- Then: customers are told (`docs/INCIDENT-RESPONSE.md` §4); the deploy workflow's variables and role are updated
  (`docs/AUTO-DEPLOY.md` steps 2 and 3); the backup workflow's `KRUSGRAPH_REGISTRATION_STORE` and the Reader role
  point at the new table and group.
