# Fabric capacity and workspace chores from the command line

Round OPS1, 14 December 2026. `tools/fabric_ops.sh`, `tests/test_ops1_fabric_ops.py`.

A maintainer tool. It replaces the clicks in the Fabric and Azure portals that a demo needs: find the capacity, resume
it, see which capacity the demo workspace is on, move the workspace, check that its lakehouses answer, and suspend the
capacity afterwards. It is not part of the server and no round or workflow runs it.

## How it runs

In Azure Cloud Shell (bash), or anywhere with the Azure CLI and `jq`, after `az login` with your own account. It uses
no service principal, stores no token and holds no secret: every call is `az rest` (Fabric REST, signed in with your
account for `https://api.fabric.microsoft.com`) or `az resource` (Azure Resource Manager). It never prints a token, and
it masks anything token-like in an error that `az` returns.

```bash
git clone https://github.com/Krusmaster/fabric-backend && cd fabric-backend
bash tools/fabric_ops.sh status
bash tools/fabric_ops.sh demo-ready "<demo workspace>" <capacity name>            # prints what it would do
bash tools/fabric_ops.sh demo-ready "<demo workspace>" <capacity name> --apply    # does it
bash tools/fabric_ops.sh after-demo <capacity name> --apply
```

**Every command that changes something prints the exact `az` command first and runs it only with `--apply`.** Without
`--apply` it still reads (to resolve names and show the state) but sends nothing that changes Azure or Fabric, and ends
with "Nothing was changed".

## Commands

| Command | Reads | Changes (only with `--apply`) |
| --- | --- | --- |
| `status [--workspace NAME\|ID]` | `GET /v1/capacities`, `GET /v1/workspaces` (all pages), `az account list`, `az resource list` per subscription | nothing |
| `start CAPACITY` | `az resource show` (`properties.state`) | `az resource invoke-action --action resume --api-version 2023-11-01 --ids <id>`, then waits for `Active` |
| `stop CAPACITY` | as `start` | `--action suspend`, then waits for `Paused` (or `Suspended`) |
| `assign WORKSPACE CAPACITY` | `GET /v1/workspaces`, `GET /v1/capacities`; afterwards `GET /v1/workspaces/<id>` to confirm | `POST /v1/workspaces/<id>/assignToCapacity` with `{"capacityId": "<Fabric capacity id>"}` |
| `demo-ready WORKSPACE CAPACITY` | everything `start` and `assign` read, then `GET /v1/workspaces/<id>/lakehouses` | `start`, a wait until Fabric also reports the capacity `Active`, then `assign` |
| `after-demo CAPACITY` | names the workspaces on the capacity | `stop` |

`status` lists each capacity with its SKU, its state in Fabric (`Active` or `Inactive`), its subscription and resource
group, and each workspace with the capacity it is on. A workspace on a capacity that is not `Active` is marked
`INACTIVE CAPACITY`, followed by the `start` command that fixes it. A workspace whose capacity you cannot see (you are
neither its admin nor a contributor) and one without a Fabric capacity are named as such.

`start` and `stop` do nothing when the capacity is already in the target state. They check the state every 15 seconds
(`--poll`) for up to 600 seconds (`--timeout`), print each state they see, and end with the final state, or with an
error naming the state it is still in. `demo-ready` without `--apply`, when the capacity is already `Active` and the
workspace already on it, runs the smoke check and says "Ready"; otherwise it prints the steps it would take.

## Names, ids and subscriptions

- **CAPACITY** is the capacity's name or its Fabric id. A Fabric capacity's display name is its Azure resource name, so
  the Azure resource (needed for resume and suspend) is found by name in **every enabled subscription** `az account
  list` shows, not only the default one. When the name is in no subscription, or in two, the error says so and lists
  what it found; pass the resource id with `--capacity-id
  /subscriptions/<sub>/resourceGroups/<rg>/providers/Microsoft.Fabric/capacities/<name>`. For a capacity in another
  tenant, `az login --tenant <tenant>` first.
- **WORKSPACE** is a workspace's name or id, among the workspaces you are a member of.
- The assignment uses the **Fabric** capacity id from `GET /v1/capacities`, not the Azure resource id.

No name or id belongs in this repository: type your own on the command line.

## Permissions and the errors it explains

| What | Needs | When it is missing |
| --- | --- | --- |
| resume, suspend | `Microsoft.Fabric/capacities/resume/action` and `/suspend/action` on the capacity: Contributor on it, or the custom role from `deploy/demo-capacity-job.sh` ([DEMO-CAPACITY-ON-DEMAND.md](DEMO-CAPACITY-ON-DEMAND.md)) | Azure answers `AuthorizationFailed`; the script prints that and the role to ask for |
| assign | Admin on the workspace and permission to assign to the capacity (capacity admin, or a contributor in the capacity's settings) | Fabric answers `InsufficientPrivileges`; the script names both roles |
| lists | Fabric REST lists only the capacities you administer or may assign to, and the workspaces you are a member of | a capacity "not found" lists the names you can see |
| sign-in | `az login` | an expired sign-in says to run `az login` again |

A Fabric error `CapacityNotActive` is answered with the `start` command.

## Checked, and how

`tests/test_ops1_fabric_ops.py` runs the script with a fake `az` first on `PATH` that records every call and answers
with canned JSON, with placeholder names only: a capacity found in the second of two subscriptions (a disabled third one
is not searched); a capacity by Fabric id and by `--capacity-id`; a name in no subscription and in two; dry runs of
`start`, `assign` and `demo-ready` that send no changing call; `--apply` sending exactly the resume, suspend or
assignment call; the wait loop through `Resuming` to `Active`, and its timeout; nothing sent when the capacity is already
in the target state; the permission errors with their advice and no token-like text printed; `status` marking a
workspace on an inactive capacity, one without a capacity and one on a capacity you cannot see (on the second page of
the workspace list). The script is shellcheck-clean (0.11.0).

**Not run against Azure or Fabric by a round.** The calls are the ones the maintainer ran by hand on 14 December 2026.
Two things only a live run shows: whether Fabric accepts an assignment to a capacity that is still `Inactive` (the
script waits for `Active` in `demo-ready`, and `assign` alone only warns), and how long Fabric REST takes to report
`Active` after Azure does.
