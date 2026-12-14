# Start and pause the Fabric capacity from GitHub (CAP1)

14 December 2026. `.github/workflows/capacity.yml` starts (`resume`), pauses (`suspend`) or reads (`status`) one
Fabric capacity, so the maintainer does not need the Azure portal or Cloud Shell for it. A paused capacity keeps its
workspaces and items; they cannot run until it is started again.

How it runs:

- **By hand:** Actions → Capacity → Run workflow → choose `status`, `resume` or `suspend`. Or the REST dispatch,
  `POST /repos/Krusmaster/fabric-backend/actions/workflows/capacity.yml/dispatches` with
  `{"ref":"main","inputs":{"action":"resume"}}`.
- **In the evening (optional):** at 20:17 UTC it pauses the capacity if it is still running, only when the
  repository variable `KRUSGRAPH_CAPACITY_AUTOSTOP` is `on`.

Until the steps below are done the workflow is dormant: every run ends in its first job with one line and makes no
Azure call. The run summary shows the capacity's name, size and state, never its resource id (the repository is
public).

## One-time setup (about 5 minutes, in Cloud Shell)

The workflow signs in as the deploy identity of `docs/AUTO-DEPLOY.md` (`krusgraph-github-deploy`, the federated
credential for `main`), so no new identity or secret is needed. It gets a custom role on the one capacity that can
read, start and pause it, and nothing else: it cannot scale, delete or reassign the capacity.

1. The capacity's resource id (replace the resource group and name if yours differ):

   ```bash
   CAP=$(az resource show -g rg-krusgraph-dev -n krusgraphdev --resource-type Microsoft.Fabric/capacities --query id -o tsv); echo "$CAP"
   ```

2. The custom role, scoped to that capacity:

   ```bash
   cat > cap-role.json <<EOF
   {"Name": "Krusgraph capacity start and pause",
    "Description": "Read, resume and suspend one Fabric capacity.",
    "Actions": ["Microsoft.Fabric/capacities/read", "Microsoft.Fabric/capacities/resume/action",
                "Microsoft.Fabric/capacities/suspend/action"],
    "AssignableScopes": ["$CAP"]}
   EOF
   az role definition create --role-definition @cap-role.json
   ```

3. The role for the deploy identity, on the capacity only:

   ```bash
   APPID=$(az ad app list --display-name krusgraph-github-deploy --query "[0].appId" -o tsv)
   az role assignment create --assignee "$APPID" --role "Krusgraph capacity start and pause" --scope "$CAP"
   ```

   A new role can take a few minutes to be known; if step 3 says the role does not exist, wait a minute and repeat it.

4. GitHub → Settings → Secrets and variables → Actions → Variables: `KRUSGRAPH_CAPACITY_ID` = the value printed in
   step 1. Optionally `KRUSGRAPH_CAPACITY_AUTOSTOP` = `on` for the evening pause.

Then Actions → Capacity → Run workflow → `status` checks the setup without changing anything.

## Remove access

Delete the role assignment of step 3 (and the role of step 2), and the variable `KRUSGRAPH_CAPACITY_ID`.

## When it fails

| Message | Cause | Fix |
|---|---|---|
| `AuthorizationFailed` on `capacities/read` | step 3 not done, or the role is on another capacity | repeat step 3 with the id from step 1 |
| `AADSTS700213: No matching federated identity record found` | the run was not from `main` | run it from `main` |
| state stays `Resuming` after 10 minutes | Fabric is slow to start | run `status` a little later |
