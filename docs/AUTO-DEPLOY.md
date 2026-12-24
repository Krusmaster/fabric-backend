# Automatic deployment: the one-time setup

CD1, 16 November 2026. `.github/workflows/deploy.yml` deploys `main` to the container app behind krusgraph.com after CI
is green. It does what the maintainer does by hand with `bash deploy/krusgraph.sh --from-azure --update` in Cloud Shell,
using the same code in `deploy/azure_containerapp.py`:

1. `az acr build` of the commit, in Azure, tagged with the source tag;
2. the container app pointed at the new image, with `KRUSGRAPH_BUILD` set to that tag. Nothing else changes: no
   secret, domain, certificate, Entra setting, scale setting or other environment variable;
3. the checks of `--update`: `/healthz` reports the new build, then the home page, `/docs`, `/privacy`, the OAuth
   metadata and `POST /mcp` answering 401 with the login requirement.

When a step fails after the snapshot, the workflow points the app back at the image that ran before
(`deploy/auto_deploy.py rollback`), runs the same checks against the old build, and opens an issue with the outcome.
One deployment runs at a time. A newer commit replaces one that is still waiting, and a commit that is no longer
`main`'s tip is skipped. A running deployment is never cancelled.

Still manual: the Fabric workload package upload, changes in `deploy/krusgraph.json` (scale, flags, workload or
marketplace settings), `--workload-host`, `--key-vault`, secrets and domains. Those are `bash deploy/krusgraph.sh --update`
in Cloud Shell as before.

Until the steps below are done, the workflow is dormant. Every run stops in its first job with the line "Automatic
deployment is not set up" and makes no Azure call.

## The steps (about 10 minutes)

Use the Azure portal in Krusgraph's directory (the tenant the container app is in).

### 1. An identity for GitHub (3 min)

1. **Microsoft Entra ID → App registrations → New registration.** Name `krusgraph-github-deploy`, *Accounts in this
   organizational directory only*, no redirect URI. **Register.**
2. On its Overview page, copy the **Application (client) ID** and the **Directory (tenant) ID**.
3. **Certificates & secrets → Federated credentials → Add credential.**
   - Scenario: *GitHub Actions deploying Azure resources*
   - Organization `Krusmaster`, Repository `fabric-backend`, Entity type *Branch*, GitHub branch name `main`
   - **Organization ID** `44801570` and **Repository ID** `1428587556` (the form's immutable-ID fields; see below).
   - Name `github-main`. The subject shown must be exactly
     `repo:Krusmaster@44801570/fabric-backend@1428587556:ref:refs/heads/main`.
   - **Add.**

   GitHub's OIDC token for this repository carries that immutable-ID subject (owner and repository, each with its
   numeric id). A credential with the name-only subject `repo:Krusmaster/fabric-backend:ref:refs/heads/main` does
   not match it, and azure/login fails with `AADSTS700213: No matching federated identity record found`. The first run
   on 17 November 2026 failed that way until the subject was changed. azure/login prints the subject it presents
   ("subject claim - ...") in the *deploy* job's log; the credential must match it character for character.

   The two ids, if they ever need checking: open `https://api.github.com/repos/Krusmaster/fabric-backend` (no login
   needed for a public repository). `owner.id` is the Organization ID and the top-level `id` is the Repository ID. In
   Cloud Shell: `curl -s https://api.github.com/repos/Krusmaster/fabric-backend | jq '{owner_id: .owner.id, repo_id: .id}'`.

Do not create a client secret: GitHub signs in with a short-lived token that only runs from `main` of this repository
can get.

(Instead of an app registration you can use a user-assigned managed identity: **Managed Identities → Create** in the
same resource group, then **Federated credentials → Add credential** with the same values. Use its client ID below.
Do not reuse the identity the container app pulls images with.)

### 2. Access to the resource group only (2 min)

1. **Resource groups →** the group that holds the container app, registry and environment → **Access control (IAM)
   → Add → Add role assignment.**
2. Role **Contributor** (tab *Privileged administrator roles*). Members: *User, group, or service principal* →
   **Select members** → `krusgraph-github-deploy`. **Review + assign.**

Assign it on the resource group, not on the subscription. Contributor cannot assign roles or read Entra, so the
workflow can build images and update the app, and nothing else in the subscription.

### 3. GitHub repository variables (4 min)

GitHub → **Krusmaster/fabric-backend → Settings → Secrets and variables → Actions → Variables tab → New repository
variable**, six times:

| Name | Value |
| --- | --- |
| `AZURE_CLIENT_ID` | Application (client) ID from step 1 |
| `AZURE_TENANT_ID` | Directory (tenant) ID from step 1 |
| `AZURE_SUBSCRIPTION_ID` | the subscription of the resource group |
| `KRUSGRAPH_RESOURCE_GROUP` | the resource group's name |
| `KRUSGRAPH_APP` | the container app's name |
| `KRUSGRAPH_AUTO_DEPLOY` | `on` |

Paste each value without spaces or line breaks before or after it (copying from a table or a terminal can bring a
trailing line break along). The gate job removes them, and stops before any Azure call, naming the variable, when a
space or line break is inside a value or an id is not a GUID. On 17 November 2026 `KRUSGRAPH_APP` held
`krusgraph` plus a line break, and --update stopped with "Hittade inte container-appen krusgraph" although the app
exists.

None of these is a secret, and nothing goes under *Secrets*. The subscription, resource group and app names are the
ones `bash deploy/krusgraph.sh --from-azure` prints in Cloud Shell. They stay in GitHub's settings and never go into
the repository.

### 4. One test run (1 min plus the build)

GitHub → **Actions → Deploy → Run workflow** (branch `main`). The *deploy* job takes about as long as `--update` does
in Cloud Shell. It ends with "Hemsida, dokumentation, sekretessida och MCP-inloggningskrav svarar korrekt." and the
build id. After that, every green CI run on `main` deploys on its own.

## Changing one setting

Round ENV1, 17 December 2026. `.github/workflows/app-setting.yml` sets one plain `KRUSGRAPH_` environment variable on
the running app from GitHub, for when the Azure portal or Cloud Shell cannot be reached. It runs only when started by
hand, only from `main`, only for the repository owner, with the same Azure login and gate as the deployment above.

1. GitHub → **Actions** → **App setting** → **Run workflow**.
2. **name**: the variable, for example `KRUSGRAPH_CHECK_CHIPS` or `KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS`.
3. **mode**: `set` replaces the value; `add` or `remove` changes one item of a comma-separated list (one tenant id at
   a time) and keeps the rest.
4. **value**: the value, or the one list item.

`tools/app_setting.py` holds the rules: `KRUSGRAPH_` names only; never a secret (a name with SECRET, TOKEN, KEY, SALT,
PASSWORD or CONNECTION, or a variable the app reads from a secret reference, is refused); one line of plain characters.
Nothing else in the app changes. The change makes a new revision, which signs users out like a deployment, and the run
waits until `/healthz` answers again. A later deployment keeps the value (`--from-azure --update` changes only the image
and `KRUSGRAPH_BUILD`).

## Switch it off

- **Pause:** set the variable `KRUSGRAPH_AUTO_DEPLOY` to `off` (or delete it). Runs then stop in the first job and
  nothing is deployed. Set it back to `on` to resume.
- **Stop the workflow:** Actions → Deploy → **…** → *Disable workflow*.
- **Remove access:** delete the role assignment from step 2 and the federated credential from step 1 (or the whole
  app registration). Deployment is then `bash deploy/krusgraph.sh --update` in Cloud Shell only, as before CD1.

## When a deployment fails

The workflow opens an issue named "Automatic deployment of <commit> failed". It shows which step failed and whether
the rollback brought the previous build back with passing checks. If the rollback did not pass, look at the revisions in
Azure Container Apps and run `bash deploy/krusgraph.sh --doctor` in Cloud Shell.

Read the *deploy* job's log first and find the first step that is not green. Every step after a failed one shows
"skipped", so an issue with all three lines "skipped" means the failure came before the snapshot: in `azure/login` or
`az extension add`, and nothing in Azure changed.

| What the log says | What it means | What to do |
| --- | --- | --- |
| The gate's summary says "Automatic deployment is not set up", or names a variable | the one-time steps above are not done, or a value has a space or line break | steps 1 to 3 above |
| `azure/login`: `AADSTS700213: No matching federated identity record found` | the federated credential's subject does not match | step 1, the immutable-ID subject |
| `azure/login`: `Failed to fetch federated token from GitHub` with `Request timeout: .../idtoken/...` | GitHub's token service did not answer in time; the workflow already has `id-token: write` | nothing to fix: the next commit on `main` deploys by itself, or **Actions → Deploy → Run workflow** once. If it happens three times in a row, see the proposal below |
| `--update`: "Hittade inte container-appen ..." | the app or resource group name is wrong | step 3, `KRUSGRAPH_APP` and `KRUSGRAPH_RESOURCE_GROUP` |
| `--update` fails after "Uppdaterar container-appen" | the new build does not answer the checks; the rollback step ran | the issue says whether the rollback passed; `--doctor` if not |

**Issue #135 (21 November 2026, commit `48f735d`)** was the token timeout in the third row. The gate had passed with
every variable set, the deploy job stopped in `azure/login` after 9 seconds, and the next commit (`215441f`, 15:15 UTC)
deployed with every step green. Every later tip of `main` deployed too; `docs/DEPLOY-NEXT.md` lists the runs and the
live build.

**Proposed, needs the founder (not made):** if token timeouts come back, the `azure/login` step in
`.github/workflows/deploy.yml` could be tried twice before the job fails: give the step `id: login` and
`continue-on-error: true`, then add after it a second `azure/login` step with the same three inputs and
`if: steps.login.outcome == 'failure'`. A second failure stops the job as today, before any Azure call, and the rollback
condition (`steps.before.outcome == 'success'`) is unchanged. This is a workflow change, so it waits for the founder's yes
and the `needs-gustav` label; one timeout in about 200 runs does not need it yet.
