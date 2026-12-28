# Krusgraph workload for Microsoft Fabric (phase 1)

The **Krusgraph** item: in a Fabric workspace, **+ New item → Krusgraph** opens this editor inside Fabric.
Choose a lakehouse, review the keys and relationships Krusgraph found (open items first, K and R rule pills, Accept and
Reject), see a dry run and create what you tick (an API for GraphQL, a pipeline with its notebooks, a semantic model and
more). The engine is the Python server in this repository
(`fabric_backend/workload_api.py`); the editor calls it with a token Fabric issues for the workload's own Entra app.

- How to run it in your own tenant, and remove it again: [`docs/WORKLOAD-DEV.md`](../docs/WORKLOAD-DEV.md)
- Why it is built this way: [`docs/WORKLOAD-FEASIBILITY.md`](../docs/WORKLOAD-FEASIBILITY.md)
- Unit tests: `cd Workload && npm ci --ignore-scripts && npm test` (definition load and save, the version field)

## Origin and licence

A fork of Microsoft's starter kit [`microsoft/fabric-extensibility-toolkit`](https://github.com/microsoft/fabric-extensibility-toolkit)
at commit `dacab1b391d03010ba61a0446126d05515c487f0` (6 August 2026), MIT, Copyright (c) Microsoft Corporation. The
licence text is in [`LICENSE`](LICENSE) and travels with the copied files; Microsoft's own README is
[`README.starter-kit.md`](README.starter-kit.md). Copied: the kit's `Workload/`, `scripts/` and `tools/`. Changed: the
HelloWorld item is now the Model item (`Workload/Manifest/items/ModelItem/`, `Workload/app/items/ModelItem/`), the
manifest texts, and lines marked `Krusgraph:` (engine settings in `.env.template` and `webpack.config.js`, the dev
server's forwarding of `/workload/v1`, the test set-up).

The package builds as `Krusgraph.Modeler` (W12; the one constant `WORKLOAD_NAME` in `scripts/build_package.py`), the
permanent name the founder decided. The development workload `Org.Krusgraph` is built with `--name Org.Krusgraph` until
it is retired. Only the founder uploads, and only by `docs/MODELER-GO-LIVE.md`: the first confirmed upload reserves the
name for good. `scripts/validate_package.py <file>.nupkg` checks a package offline.
