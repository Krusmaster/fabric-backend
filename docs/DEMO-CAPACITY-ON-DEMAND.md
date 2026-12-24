# The demo capacity on demand

Round CA1, 29 November 2026. `fabric_backend/demo_capacity.py`, `fabric_backend/capacity_idle.py`,
`deploy/demo-capacity-job.sh`, `tests/test_ca1_capacity_on_demand.py`.

## The problem

The demo workspace that Anthropic's connector reviewers use runs on one F2 Fabric capacity, an Azure resource of type
`Microsoft.Fabric/capacities`. Azure bills it for every hour it is Active, whether anyone uses it or not; a Paused
capacity costs nothing. A reviewer may open the connector at any hour of the review window, so pausing it by hand
either costs a reviewer a failed call or keeps the capacity on for weeks.

## What it does

Off by default: nothing here runs until the operator sets `KRUSGRAPH_DEMO_CAPACITY_ID` on the container app.

1. **Wake on demand.** A tool call whose `workspace` is one of `KRUSGRAPH_DEMO_CAPACITY_WORKSPACES` first reads the
   capacity's state from Azure Resource Manager (kept 60 s per replica while Active). When it is Paused or Suspended,
   one resume is sent for both replicas (a record added to the shared store only once), and the call:
   - waits up to `KRUSGRAPH_DEMO_CAPACITY_WAIT_SECONDS` (default 20) for Active and then runs, when it reads (the wait
     counts against the call's own 45-second budget, `budget.py`, so no call waits longer than before);
   - otherwise answers in the usual envelope, without running:

     ```json
     {"error": "Fabric is starting for the demo; try again in about a minute.", "kind": "capacity_starting",
      "retry_after": 60, "hint": "...", "capacity_state": "Resuming"}
     ```

   A creating call (`dry_run=false`) never waits. `start`, `list_workspaces` and `list_sources` read only Fabric's
   metadata and run at once while the capacity starts, so the first step of the guided path already wakes it.
   A call that still fails with kind `capacity` or `timeout` reads the state again: asleep, it is woken; woken in the
   last five minutes, the answer is `capacity_starting` too (Fabric's SQL endpoints answer a little after Azure says
   Active).
2. **Record use.** Every answer without an error on a demo workspace writes `used` to the shared store, at most once
   a minute per replica. A create that answered `started` (Fabric still working) keeps the capacity on for ten
   minutes (`inflight`), as long as the server waits for such a create (`server.RECENT_SECONDS`).
3. **Suspend when idle.** `python -m fabric_backend.capacity_idle`, run every 10 minutes by an Azure Container Apps job
   with the app's image and identity, suspends the capacity when it is Active, `used` is older than
   `KRUSGRAPH_DEMO_CAPACITY_IDLE_MINUTES` (default 30, at least 10), no create is in flight, no wake was sent in the
   last three minutes and `KRUSGRAPH_DEMO_CAPACITY_KEEP_AWAKE_UNTIL` has passed. Without a record of use it writes one
   and waits a full idle period; without the shared store it does nothing.

Only the one configured capacity is ever read, resumed or suspended. A customer's workspace never wakes anything, and
no other capacity id is called. If Azure cannot be reached, or the identity lacks the role, the call runs exactly as
it would without this feature, and the container log has a `demo_capacity.*` line.

### Why the app scales to zero is not a problem

The app may run no replica at all for hours, so a timer inside it cannot be the one that suspends. The job is its own
container, started by Azure on the schedule. The state the app and the job share (last use, in flight, wake sent) is
the store the flow state already uses across replicas (BL44, `docs/FLOW-STATE-REPLICAS.md`): Azure Table Storage,
records of kind `democap` holding times only.

### A demo workspace on another capacity

AUTO2: a call on a demo workspace that fails with kind `capacity` while the demo capacity is Active, and was not woken
in the last five minutes, means the workspace is no longer on the demo capacity (someone moved it, or it was made on
another one). The answer then starts with "This demo workspace is not on the demo capacity", says that waking the demo
capacity does not help, and carries `"demo_capacity": {"state": "Active", "workspace_on_other_capacity": true}`; one
log line `demo_capacity.workspace_on_other_capacity` names the workspace as configured and the capacity id Fabric
quoted. Knowing only the capacity's Azure (ARM) id, this cannot be told apart from a capacity that is still starting
until those five minutes have passed.

AUTO3: the optional app setting `KRUSGRAPH_DEMO_CAPACITY_FABRIC_ID` closes that gap. It is the demo capacity's id in
Fabric, the GUID that `GET https://api.fabric.microsoft.com/v1/capacities` returns as `id` (Learn, "Capacities - List
Capacities"), which is not the ARM id. When it is set and Fabric's `capacity` error names a capacity by a GUID
("Capacity <id> is not active") other than that one, the answer says at once that the workspace is on another
capacity: Azure is not asked for the state, nothing waits for the five minutes, and the demo capacity is not woken for
this answer. The answer reads "Fabric names capacity <the GUID Fabric quoted>, which is not the configured demo
capacity", with `"demo_capacity": {"state": "not read", "workspace_on_other_capacity": true, "by": "capacity id"}`;
the configured id itself is never put in an answer, only compared. The log line adds `"by": "fabric_id"`. When Fabric
names the demo capacity's own GUID, or no GUID at all, or the setting is unset or not a GUID (logged once as
`demo_capacity.bad_setting` and ignored), everything goes on exactly as AUTO2 left it. A call whose capacity was asleep
before it ran is still woken before the call, as in step 1: that happens before Fabric's answer is known.

## What Fabric answers for a paused capacity

- **Fabric REST:** the error code `CapacityNotActive`. It is not in Microsoft's published Fabric REST specs
  (`microsoft/fabric-rest-api-specs` at commit `bc8ae82`, read 29 November 2026, lists `CapacityNotFound`,
  `WorkspaceHasNoCapacityAssigned`, `InvalidCapacityState` and others, not this one); it is the code Fabric's community
  forum reports as `ServerError_CapacityNotActive`, and the one this repository already reads as kind `capacity`
  (`errors.classify_http`, `server._consent`, `run_results.py`). `GET /v1/capacities` shows a paused capacity with
  state `Inactive` (Fabric REST specs, `platform/definitions/platform.json`, `CapacityState`: `Active`, `Inactive`).
- **SQL analytics endpoint:** no documented code; a sign-in or a read that fails or times out. That is why a `timeout`
  answer on a demo workspace also makes the server look at the state.
- **Azure Resource Manager** is the source this feature trusts: `properties.state` of the capacity
  (`azure-rest-api-specs`, `specification/fabric/resource-manager/Microsoft.Fabric/Fabric/stable/2023-11-01/fabric.json`
  at commit `7d33abc`, read 29 November 2026, `ResourceState`: Active, Provisioning, Failed, Updating, Deleting,
  Suspending, Suspended, Pausing, Paused, Resuming, Scaling, Preparing). Resume and suspend are
  `POST {id}/resume` and `POST {id}/suspend` with `api-version=2023-11-01`, answering 200 or 202.

## What suspending also stops

Suspending stops everything on the capacity: also a notebook, a pipeline or a refresh someone runs directly in the
Fabric portal on it, which Krusgraph does not see. Scheduled items on the demo workspace (a nightly drift monitor)
do not run while it sleeps and do not wake it. For a demo, set `KRUSGRAPH_DEMO_CAPACITY_KEEP_AWAKE_UNTIL` to an ISO
time on the app (and the job), for example `2026-12-03T18:00:00+01:00`; leave it empty again afterwards.

The Fabric workload's editor (`/workload/v1/...`) and the `/app` page do not wake the capacity: they are not MCP tool
calls. A long Create from the editor keeps the capacity on only as long as MCP calls are made or until the idle limit;
the demo for reviewers is the MCP connector.

## Settings

| App setting | Default | Meaning |
| --- | --- | --- |
| `KRUSGRAPH_DEMO_CAPACITY_ID` | unset (off) | `/subscriptions/<sub>/resourceGroups/<rg>/providers/Microsoft.Fabric/capacities/<name>` |
| `KRUSGRAPH_DEMO_CAPACITY_WORKSPACES` | unset (never wakes) | the demo workspaces on it, by id or name, comma-separated |
| `KRUSGRAPH_DEMO_CAPACITY_IDLE_MINUTES` | 30 | quiet minutes before the job suspends (at least 10) |
| `KRUSGRAPH_DEMO_CAPACITY_WAIT_SECONDS` | 20 | how long a reading call waits after a wake (0 to 30) |
| `KRUSGRAPH_DEMO_CAPACITY_KEEP_AWAKE_UNTIL` | unset | never suspended before this time |
| `KRUSGRAPH_DEMO_CAPACITY_FABRIC_ID` | unset | optional: the demo capacity's Fabric id (GUID from `GET /v1/capacities`), so that a workspace on another capacity is said at once ([above](#a-demo-workspace-on-another-capacity)) |

The app also needs `KRUSGRAPH_REGISTRATION_STORE` (Table Storage) and `AZURE_CLIENT_ID` (its user-assigned identity),
which it has when client registration is on. `deploy/krusgraph.sh` carries the demo settings over in a full run, like
the other hand-set values (`OPERATOR_VALUES`); `demo_capacity_id` and the others can also go in `deploy/krusgraph.json`.

`KRUSGRAPH_DEMO_CAPACITY_FABRIC_ID` is in `OPERATOR_VALUES` too (AUTO4), as `demo_capacity_fabric_id`: the
maintainer adds it as an app setting by hand once, and a full deploy run carries it over like the other demo settings
(or put `demo_capacity_fabric_id` in `deploy/krusgraph.json`):

```bash
# The demo capacity's Fabric id: its `id` in the list, matched by displayName (your own sign-in; nothing is changed).
az rest --method get --url https://api.fabric.microsoft.com/v1/capacities --resource https://api.fabric.microsoft.com \
  --query "value[?displayName=='<capacity name>'].id" -o tsv
az containerapp update -n "$APP" -g "$RG" --set-env-vars "KRUSGRAPH_DEMO_CAPACITY_FABRIC_ID=<that id>"
```

The idle job does not need it.

## Operator steps (the founder, once)

No id belongs in this repository; fill in your own. All of it is in `deploy/demo-capacity-job.sh`, which prints the
commands without `--apply` and runs them with it:

```bash
RG=<resource group of the container app> APP=<container app name> \
CAPACITY_ID=$(az resource list --resource-type Microsoft.Fabric/capacities --query "[?name=='<capacity name>'].id" -o tsv) \
WORKSPACES="<demo workspace id>,<demo workspace name>" \
bash deploy/demo-capacity-job.sh            # prints; then the same with --apply
```

The same steps by hand:

```bash
# 0. The app's identity (user-assigned; deploy/krusgraph.sh created it) and the operations' names.
IDENTITY_ID=$(az containerapp show -n "$APP" -g "$RG" --query "properties.configuration.registries[0].identity" -o tsv)
PRINCIPAL=$(az identity show --ids "$IDENTITY_ID" --query principalId -o tsv)
CLIENT=$(az identity show --ids "$IDENTITY_ID" --query clientId -o tsv)
az provider operation show --namespace Microsoft.Fabric --query "resourceTypes[?name=='capacities'].operations[].name" -o tsv

# 1. A role with read, suspend and resume only. No built-in role is narrower: Contributor could also delete or scale
#    the capacity. A custom role's assignable scope is the resource group; the assignment below is on the capacity.
cat > role.json <<JSON
{"Name": "Krusgraph demo capacity on demand", "IsCustom": true,
 "Description": "Read, suspend and resume a Fabric capacity (Krusgraph's demo capacity on demand).",
 "Actions": ["Microsoft.Fabric/capacities/read", "Microsoft.Fabric/capacities/suspend/action",
             "Microsoft.Fabric/capacities/resume/action"],
 "NotActions": [], "AssignableScopes": ["${CAPACITY_ID%/providers/*}"]}
JSON
az role definition create --role-definition @role.json

# 2. For the app's identity, on the one capacity.
az role assignment create --assignee-object-id "$PRINCIPAL" --assignee-principal-type ServicePrincipal \
  --role "Krusgraph demo capacity on demand" --scope "$CAPACITY_ID"

# 3. Switch it on in the app (a new revision).
az containerapp update -n "$APP" -g "$RG" --set-env-vars "KRUSGRAPH_DEMO_CAPACITY_ID=$CAPACITY_ID" \
  "KRUSGRAPH_DEMO_CAPACITY_WORKSPACES=$WORKSPACES" KRUSGRAPH_DEMO_CAPACITY_IDLE_MINUTES=30 "AZURE_CLIENT_ID=$CLIENT"

# 4. The idle job: every 10 minutes (UTC), the app's image, registry and identity, the same store.
ENV_ID=$(az containerapp show -n "$APP" -g "$RG" --query properties.environmentId -o tsv)
IMAGE=$(az containerapp show -n "$APP" -g "$RG" --query "properties.template.containers[0].image" -o tsv)
REGISTRY=$(az containerapp show -n "$APP" -g "$RG" --query "properties.configuration.registries[0].server" -o tsv)
STORE=$(az containerapp show -n "$APP" -g "$RG" \
  --query "properties.template.containers[0].env[?name=='KRUSGRAPH_REGISTRATION_STORE'].value | [0]" -o tsv)
az containerapp job create -n krusgraph-demo-idle -g "$RG" --environment "$ENV_ID" \
  --trigger-type Schedule --cron-expression "*/10 * * * *" \
  --replica-timeout 120 --replica-retry-limit 0 --replica-completion-count 1 --parallelism 1 \
  --image "$IMAGE" --registry-server "$REGISTRY" --registry-identity "$IDENTITY_ID" --mi-user-assigned "$IDENTITY_ID" \
  --cpu 0.25 --memory 0.5Gi --command python --args "-m" "fabric_backend.capacity_idle" \
  --env-vars "AZURE_CLIENT_ID=$CLIENT" "KRUSGRAPH_REGISTRATION_STORE=$STORE" \
    "KRUSGRAPH_DEMO_CAPACITY_ID=$CAPACITY_ID" KRUSGRAPH_DEMO_CAPACITY_IDLE_MINUTES=30
```

Check, after the next deploy that contains CA1:

```bash
az containerapp job start -n krusgraph-demo-idle -g "$RG"         # one run now
az containerapp job execution list -n krusgraph-demo-idle -g "$RG" -o table
# its log line: {"event": "demo_capacity.idle", "action": "none" | "suspended", "reason": ...}
```

Then, with the capacity paused, call `list_tables` on the demo workspace from Claude: the first answer is
`capacity_starting` (or the tables, when the capacity became Active within the wait), the next one a minute later the
tables. The job's image is the app's image when the job was made; after a deploy that changes `capacity_idle.py`, run
the script again (it updates the job's image).

**To switch it off:** `az containerapp job delete -n krusgraph-demo-idle -g "$RG"` and
`az containerapp update -n "$APP" -g "$RG" --remove-env-vars KRUSGRAPH_DEMO_CAPACITY_ID`; the role assignment can stay
or be removed with `az role assignment delete --assignee "$PRINCIPAL" --scope "$CAPACITY_ID"`.

## Verified, and how

`tests/test_ca1_capacity_on_demand.py`, with a fake identity endpoint and a fake Azure Resource Manager: off by
default (no ARM call, the answer unchanged); paused → one resume for two "replicas" sharing one store, and the
envelope; a wait that sees Active runs the tool; active → no resume; another workspace → nothing called; `used`
written at most once a minute; the idle job suspends only when idle, never with a create in flight, before the
keep-awake time, without a shared store or before a first record of use; a failing Azure leaves the call as it was;
no id in the new files. AUTO3, in `tests/test_auto3_click_paths.py` with synthetic answers: with the Fabric id set,
another GUID is said at once without reading the state or waking a paused capacity; the same GUID, no GUID, an unset or
malformed setting behave as before. **Not run against Azure:** the identity's token for Azure Resource Manager, the custom role's
operation names, the resume and suspend calls, the job and the time Fabric needs after a resume were not tried live
(no round calls Azure). The first live check is the one above.
