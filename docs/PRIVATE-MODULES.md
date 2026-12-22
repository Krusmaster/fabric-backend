# Private modules

Round SEAM1, 22 December 2026.

The hosted Krusgraph service may add private modules to this engine. The open-source build runs without them: every
module, knowledge pack and test in this repository stays here, and without a private package installed the engine
behaves exactly as it does without this page's seam.

## How a private module joins

`fabric_backend/private_ext.py` looks for a private Python package installed in the same environment (the names it
looks for are in `PACKAGES`). A package that is absent is not an error. A package that is there but cannot be imported,
or keeps another contract version, is not used at all, and `private_ext.errors()` says why.

A private package keeps this contract (API 1), as module attributes:

| Attribute | What it is |
| --- | --- |
| `API = 1` | the version of the contract |
| `PACKS` | optional: a directory with one sub-directory per knowledge pack, in the format of `fabric_backend/packs/` ([PACKS.md](PACKS.md)). Its packs join the registry (`sap_pack.available()`) |
| `PARTS` | optional: the names of the modules it provides. Code here asks for one with `private_ext.part(name)` and gets the module or `None`. Where a public entry point is needed, it is a thin shim in this repository that asks for the part and works, or says plainly that the part is not installed, without it |
| `BROWSER` | optional, default `False`. `/check` runs its engine in the browser from a public download (`/check/engine.zip`). With `False` the package's files never go into that download; `/check` then runs on the public engine alone |

## Precedence

A private pack with the same name as a public pack in `fabric_backend/packs/` wins: its files are read instead of the
public ones (`sap_pack.pack_dir`, `pack_manifest.path`), and the server logs that once per pack, at level INFO, on the
logger `fabric_backend.private_ext`. Among private packages, the first one in `PACKAGES` wins. `private_ext.shadowed()`
lists the public packs that are replaced.

## Checking the open-source path

- `python -c "from fabric_backend import private_ext as x; print(x.status())"` prints `not installed` in an open-source
  build.
- `KRUSGRAPH_PRIVATE_EXT=off` makes a build with a private package installed behave as the open-source build.
- `tests/test_seam1_private_modules.py` checks both paths with a tiny fake package written to a temporary directory.
