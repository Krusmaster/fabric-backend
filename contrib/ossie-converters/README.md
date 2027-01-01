Round OS2, 1 December 2026. Updated by round OSUP1, 27 December 2026, and round FIX7, 29 December 2026.

# A converter submitted to apache/ossie-converters

This folder holds a converter for Microsoft Fabric semantic views to and from Apache Ossie. It is submitted as a pull
request to [apache/ossie-converters](https://github.com/apache/ossie-converters), approved in review and waiting to be merged. It is laid out as in
that pull request, and it is licensed Apache-2.0 (see [NOTICE.md](NOTICE.md)). `fabric-semantic-view/` is the same as in
the pull request's commit `b1e5753` of 29 December 2026. The steps for submitting it are in [SUBMIT.md](SUBMIT.md).
Krusgraph's own code does not use it.

| Here | In apache/ossie-converters |
| --- | --- |
| `fabric-semantic-view/` (code, tests, `README.md`, `pyproject.toml`, `uv.lock`) | `fabric-semantic-view/` |
| `.github/workflows/converter-fabric-semantic-view-ci.yml` | the same path |
| `upstream-wiring.patch` | the changes to files the repository already has: labeler, dependabot, issue forms, the interop matrix and its CI paths, and the README counts |

To run the tests here, give them an apache/ossie checkout. The target repository has one as its `ossie` submodule.

```bash
cd contrib/ossie-converters/fabric-semantic-view
OSSIE_ROOT=/path/to/apache/ossie PYTHONPATH=src python -m pytest -q
```

Without `OSSIE_ROOT`, the tests that need the schema or the TPC-DS example are skipped. The others still run. The
converter follows the schema that the target repository pins on 27 December 2026 (apache/ossie `7a4b084`, the same
schema as apache/ossie main `f04ba81`). It writes `nonportable_dialects` and reads `dialects` too.
