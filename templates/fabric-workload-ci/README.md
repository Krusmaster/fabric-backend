<!-- SPDX-License-Identifier: MIT -->
# Fabric workload CI template

> **License:** everything in this folder may be copied, changed and redistributed under the MIT License. Keep the
> `LICENSE` file in this folder (or its text) with your copy. Derived from the working workflows of the MIT-licensed
> repository [Krusmaster/fabric-backend](https://github.com/Krusmaster/fabric-backend) (see [Origin](#origin)).

**Status:** draft. The script is unit-tested on a synthetic manifest in the source repository
(`tests/test_wlt_workload_ci_template.py`). The workflow it is derived from runs there in production; this
generalised copy has not yet run in another repository.

A GitHub Actions workflow and one Python script (standard library only) for anyone who builds a Microsoft Fabric
workload with the [Fabric Extensibility Toolkit](https://learn.microsoft.com/en-us/fabric/extensibility-toolkit/).
When the workload manifest changes on `main`, it prepares a new workload package so that a Fabric administrator
only downloads it and uploads it in the portal.

## What it does

On every push to `main` that touches the manifest folder (and on a manual run):

1. **Builds the `.nupkg`** from the manifest folder, laid out the way the toolkit's `BuildManifestPackage.ps1` lays it
   out: `*.xml` to `BE/`, `*.json` to `FE/`, `assets/**` to `FE/assets/`, the files in `items/<X>Item/` moved to the
   root, and every `{{PLACEHOLDER}}` filled (`WORKLOAD_NAME`, `WORKLOAD_VERSION`, `FRONTEND_APPID`, `FRONTEND_URL`, ...;
   others with `--set KEY=VALUE`). No `nuget`, `mono` or `npm` is needed. The same inputs give the same bytes.
2. **Runs the manifest checks**: the workload name in `WorkloadManifest.xml`, every item type starting with
   `<name>.`, the frontend app id and an `https` frontend URL, valid XML and JSON, no `localhost` and no unfilled
   placeholder, `Product.json` under 50 KB and the package under 20 MB. A failed check stops the run before anything
   is tagged or offered. Add your own tests (XSD validation, pytest) at the marked place in the workflow.
3. **Picks a version that only grows**: one patch above the highest `workload-pkg/<version>` tag, and never below the
   variable `FABRIC_WORKLOAD_MIN_VERSION`. Fabric refuses a version it already has ("This package has already been
   uploaded").
4. **Tags the commit** `workload-pkg/<version>`, so the next run counts from it. A version is offered once: if the tag
   exists, the push fails and no issue is touched. When nothing but the version would change, it tags nothing and
   opens nothing (a manual run with *offer_unchanged* overrides that).
5. **Opens or updates one issue**, "New workload package ready: `<name> <version>`", with what changes for Fabric
   (name, item types, frontend app and URL, every changed `Product.json` and text field, added or changed assets), a
   link to the run's artifact (the `.nupkg` and the diff, kept 30 days) and the portal upload steps. A changed workload
   name or item type gets a warning. The issue has a box *uploaded*: until it is ticked, a newer package replaces the
   one in the same issue and keeps the same starting point for the diff; once ticked, the next package closes it and
   opens a new one.

## What it does not do: the upload stays manual

**Microsoft documents no API, CLI or PowerShell command that uploads or activates a workload package**, so the
upload is a portal step done by a person with Fabric admin rights. The template never calls Fabric, Entra, Azure or
any undocumented portal endpoint, and it needs no secret.

Sources, read on 4 December 2026:

- [Fabric REST API, Admin > Workloads](https://learn.microsoft.com/en-us/rest/api/fabric/admin/workloads) (updated
  2026-04-13): only Create, Delete and List Workload Assignments, and List Workloads. No upload operation.
- [How to publish and manage a workload](https://learn.microsoft.com/en-us/fabric/extensibility-toolkit/tutorial-publish-workload)
  (updated 2026-09-29): "Go to **OneLake catalog** > **Govern** > **Configurations** > **Workloads**. Select **Upload
  workload**." and "Each uploaded NuGet package must have a unique version number."

If Microsoft documents an upload API later, the place to add it is a step after "Tag the version", gated by an
environment with required reviewers.

## Prerequisites

- A GitHub repository with the workload's manifest folder in the toolkit's layout (`WorkloadManifest.xml`,
  `items/<X>Item/`, `assets/`, optionally `ManifestPackage.nuspec` and `Product.json`).
- The workload's Microsoft Entra app (its Application (client) ID, which is public) and the hosted frontend's URL.
- GitHub Actions enabled, with the default `GITHUB_TOKEN`. No other credential.

## Repository variables

Settings > Secrets and variables > Actions > **Variables** tab. None is a secret; nothing goes under *Secrets*.

| Variable | Required | Value |
| --- | --- | --- |
| `FABRIC_WORKLOAD_NAME` | yes | the workload name, e.g. `Org.MyWorkload` or `Publisher.MyWorkload` |
| `FABRIC_WORKLOAD_FRONTEND_APP_ID` | yes | the workload's Entra app, Application (client) ID |
| `FABRIC_WORKLOAD_FRONTEND_URL` | yes | the hosted frontend, `https://<host>[/<segment>]` |
| `FABRIC_WORKLOAD_MANIFEST_DIR` | no | default `Workload/Manifest` |
| `FABRIC_WORKLOAD_MIN_VERSION` | no | one above the highest version already in Fabric, e.g. `1.0.8` |
| `FABRIC_WORKLOAD_BASELINE_REF` | no | the commit whose manifest you uploaded last; the first diff starts there |

Without the three required variables a run only writes a notice and builds nothing.

## Permissions (least privilege)

The workflow sets `permissions: {}` at the top and gives only the package job:

| Permission | Why |
| --- | --- |
| `contents: write` | to push the `workload-pkg/<version>` tag; nothing is committed |
| `issues: write` | to open, edit, comment on or close the one package issue |

No `id-token`, no `actions`, no `pull-requests`, no secrets. The workflow runs on pushes to `main` and manual runs
only, never on pull requests. Actions are pinned to commit SHAs; update them with your usual tooling.

## Adopt it in 10 minutes

1. **Copy** (1 min), from the root of your repository:
   ```sh
   cp -r <path to this folder>/.github/. .github/
   ```
   This adds `.github/workflows/fabric-workload-package.yml` and `.github/fabric-workload-ci/fabric_workload_ci.py`.
   Keep `LICENSE` from this folder with them (for example as `.github/fabric-workload-ci/LICENSE`).
2. **Path** (1 min): if your manifest is not in `Workload/Manifest`, edit the first line under `paths:` in the workflow
   and set `FABRIC_WORKLOAD_MANIFEST_DIR`.
3. **Try it locally** (3 min):
   ```sh
   python3 .github/fabric-workload-ci/fabric_workload_ci.py package --manifest Workload/Manifest \
     --name Org.MyWorkload --frontend-app-id <app id> --frontend-url https://<your frontend> --out /tmp/pkg
   ```
   It prints the checks, the version and the file. A placeholder without a value stops with the `--set` to add.
4. **Variables** (3 min): set the three required ones, and `FABRIC_WORKLOAD_MIN_VERSION` if you have already
   uploaded a version by hand.
5. **First run** (2 min): Actions > *Fabric workload package* > **Run workflow**. The issue appears with the steps.
   Upload the package, tick *uploaded*, and every later manifest change on `main` starts the next one by itself.

To switch it off: delete one of the required variables, or disable the workflow in the Actions tab.

## How the earlier manifest is read

The diff compares the manifest folder as it is now with the same folder at the starting point (`--previous-ref`: the
last `workload-pkg/<version>` tag, or the baseline kept in the open issue). The script reads that folder with
`git archive --prefix=<folder>/ <ref>:<folder>`, which reads the folder's own files and nothing else in the commit.

- **Partial clones.** The workflow as shipped makes a full clone (`fetch-depth: 0`). If you change the checkout to a
  partial clone (`filter: blob:none`), for example because the repository holds large files, the comparison downloads
  only the manifest folder's files at the starting point, not the rest of the commit.
- **Git attributes.** `export-ignore` and `export-subst` apply to the comparison only when they are set in a
  `.gitattributes` inside the manifest folder (with paths relative to that file). Set in a `.gitattributes` outside
  the folder, they do not apply: the comparison then reads those files as they are committed, which is also how the
  package itself is built, from the files in the checkout.
- A manifest folder that is the repository's top folder is read with `git archive <ref> .`, as before.

## Files

| File | What it is |
| --- | --- |
| `.github/workflows/fabric-workload-package.yml` | the workflow |
| `.github/fabric-workload-ci/fabric_workload_ci.py` | build, check, version, diff and the issue text (`--help`) |
| `LICENSE` | the MIT License for this folder |

## Part 2 (pattern, not packaged): backend auto-deploy with snapshot, health checks and rollback

The source repository also deploys its backend, an Azure Container App, after CI is green on `main`. That code is
tied to its own app (its health pages, its configuration and its maintainer's script), so it is described here as a
pattern rather than shipped as a template. Every step uses documented commands.

1. **Gate (no cloud call).** Stop quietly unless the repository variables exist and a switch variable is `on`.
   Strip spaces and line breaks from each value and refuse an id that is not a GUID, before any login.
2. **Only the tip of `main`, one at a time.** Trigger on the CI workflow's `workflow_run` (completed, success, push
   events) and skip a commit that is no longer `main`'s tip. `concurrency` with `cancel-in-progress: false`, so a
   running deployment is never cut off.
3. **Sign in without a secret.** `azure/login` with GitHub's OIDC token against a federated credential for this
   repository's `main` branch (`permissions: id-token: write` on the deploy job only). Give the identity Contributor on
   the one resource group, not the subscription.
4. **Snapshot.** Record the running image and revision
   (`az containerapp show --query properties.template.containers[0].image`).
5. **Build and update only the image.** `az acr build` of the commit, then `az containerapp update --image <new>`,
   with a build id in one environment variable. Leave secrets, domains, scale and other settings alone.
6. **Health checks.** Poll a health endpoint until it reports the new build id, then check the pages that matter
   (home page, documentation, the sign-in requirement of the API).
7. **Rollback.** If a step after the snapshot fails, point the app back at the snapshot's image and run the same
   checks against it.
8. **Report.** On failure, open an issue that says which step failed and whether the rollback passed its checks.

## Origin

Derived from `.github/workflows/workload-package.yml`, `tools/workload_package.py`,
`tools/workload_package_ci.py` and `workload/scripts/build_package.py` (build, version, diff and issue), and from
`.github/workflows/deploy.yml` with `deploy/auto_deploy.py` (part 2), in
[Krusmaster/fabric-backend](https://github.com/Krusmaster/fabric-backend), MIT License. The product-specific values
(names, app id, hosts, publisher checks and version history) were removed or made into variables.
