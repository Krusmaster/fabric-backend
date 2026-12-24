# AGENTS.md

For coding agents working in this repository. [CONTRIBUTING.md](CONTRIBUTING.md) holds the rules and wins where the two
differ; read it before your first commit.

## What this repository is

`fabric-backend`, the source of [Krusgraph](https://krusgraph.com): the engine (`fabric_backend/infer.py` and its
neighbours), the MCP server (`fabric_backend/server.py` hosted, `fabric_backend/mcp_server.py` local), the website
(`fabric_backend/pages.py`, `fabric_backend/page_templates/`, `fabric_backend/discovery.py`) and the deployment
(`deploy/`). Business Source License 1.1; code up to the cutoff commit of 24 December 2026 stays MIT (`NOTICE`). The architecture: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Set up and test

```bash
pip install -c deploy/constraints.txt -e ".[server,test]"
python -m pytest -q tests/test_<area>.py     # the tests of what you changed
python -m pytest -q                          # the whole suite, before a push (CI runs it with -n auto)
python tools/third_party_notices.py --check  # after a dependency change
```

## Things that are generated, not edited by hand

- A tool's status words (Tested end to end, Tried live, Experimental, ...) come from `fabric_backend/tool_status.py`;
  the README's status blocks are pasted from `readme_status_md()` and `readme_glance_md()`.
- The default `tools/list` is `fabric_backend/tool_listing.py` (`DEFAULT`); `tests/golden/hosted_listing.json` must match
  the server's listing byte for byte.
- `THIRD_PARTY_NOTICES.md` comes from `tools/third_party_notices.py`.

## Never

- Customer or employer data, secrets or tokens in the repository; tests use the synthetic shop in `fabric_backend/seed.py`.
- Claims the product cannot back (see CONTRIBUTING.md, "What never goes into the repository").
- Deploying, publishing, or calling Azure, Entra or Fabric with real credentials.
