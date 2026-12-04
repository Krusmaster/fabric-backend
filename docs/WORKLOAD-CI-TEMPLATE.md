# Fabric workload CI template

4 December 2026, round WLT. Status: **draft**. The template is unit-tested on a synthetic manifest
(`tests/test_wlt_workload_ci_template.py`); the workflow it comes from runs here, the generalised copy has not yet run in
another repository.

[`templates/fabric-workload-ci/`](../templates/fabric-workload-ci/) is a reusable copy of this repository's workload
package automation (the automatic build in `docs/WORKLOAD-PACKAGE-UPDATES.md`), for any Fabric workload developer.
It holds one GitHub Actions workflow and one Python script (standard library only), with no product-specific name,
app id, host or tenant detail: everything comes from repository variables. Its README has the steps, the variables,
the permissions (`contents: write` for the tag, `issues: write` for the issue, nothing else) and a 10-minute adoption.

What it does when the manifest changes on `main`: builds the `.nupkg`, runs the manifest checks, picks a version that
only grows, tags the commit `workload-pkg/<version>` and opens or updates one issue with the diff and the portal upload
steps. The upload itself stays manual: Microsoft documents no API for it (sources and the date read are in the
template's README).

The folder may be copied under the MIT License; it carries its own `LICENSE` and an SPDX header in each file. Our own
workflow (`.github/workflows/workload-package.yml`) and tools are unchanged and do not use the template. The backend
auto-deploy (`docs/AUTO-DEPLOY.md`) is described in the README as a pattern, not packaged.

A separate repository for the template is an option for later; it lives here for now.
