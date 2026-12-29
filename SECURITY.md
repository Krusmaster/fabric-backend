# Security policy

## Reporting a vulnerability

Email **hello@krusgraph.com** — the same address as in `https://krusgraph.com/.well-known/security.txt`, whose
Policy is the disclosure policy at `https://krusgraph.com/security` (scope, testing rules, what to expect). Please
include what you found, how to reproduce it, and which version or commit it concerns. Do not open a public GitHub
issue for a vulnerability, and do not test against other people's tenants or data.

Krusgraph is maintained by one person (Kruse Consulting AB). There is no fixed response time and no bug bounty; reports
are read and handled as soon as possible, and you are credited in `CHANGELOG.md` if you wish.

## Supported versions

Only the latest version is supported: the hosted service at krusgraph.com, which runs the current `main`, and the
most recent version in `CHANGELOG.md` (the `version` in `pyproject.toml`). Fixes are not backported to older versions.

## What the service stores

No tables, rows, queries or query results. The server reads a customer's Fabric metadata and data on the signed-in user's
behalf. Names and counts are kept for a short time in Azure Table Storage, under a hash of the user and the tenant:

- the background operations of the Fabric editor and of `/app`, with their answers (names, counts, Fabric's messages, and
  people's names where the answer shows them), for two days (`fabric_backend/operations.py`);
- the guided path's step and decisions, with table and column names, for four hours (`fabric_backend/flow_state.py`);
- a file downloaded from the editor, until it is fetched, at most ten minutes (`fabric_backend/file_links.py`).

They hold no token. An expired one can no longer be read through the service; the sweep described below deletes it, and
a new operation or sign-in starts that sweep. `PRIVACY.md` lists the few values from rows that an answer can hold. Access tokens and on-behalf-of tokens are held in
memory only, keyed by a hash, until shortly before they expire. One kind of token is stored: for a client that signs in
at `/mcp/connect` (`KRUSGRAPH_CLIENT_REGISTRATION=1`; on at krusgraph.com, where it is the address given for Claude's
connector dialog and for other MCP clients), Microsoft's refresh token is kept encrypted, is used for at most 90 days
from the first sign-in and is deleted by a sweep after that (AES-256-GCM, in Azure Table Storage), and is never given to
the client. The 90 days limit use, not storage: a renewal after them is refused, and the record is deleted by the sweep
for expired records, not on the day itself. Without `KRUSGRAPH_TOKEN_SWEEP_TIMER=1` (off by default) that sweep has
no timer of its own: it starts when a sign-in at
`/mcp/connect` writes a new record, at most once every 10 minutes per replica, takes at most 200 records of each kind
at a time, and is not retried before the next one if it fails. With no new sign-in no sweep runs, so an expired record
can stay in the table, encrypted and unused, until one does. With the switch on, each replica also sweeps on a timer,
every 10 to 12 minutes, in batches until no expired record is left or 5 000 deletions were tried in that run, and
writes a log line with counts when it deletes records and one with the error's type and a count when it fails; an
expired record can then stay until the next timer sweep that succeeds. A Claude connector added earlier
at `/mcp` leaves no refresh token. Usage lines carry the tool name, the outcome and the
duration, and at most a salted hash of the tenant id. Details: `docs/SECURITY.md` (sign-in and the MCP endpoint) and
`docs/OPERATIONS.md` section 3 (usage statistics).

## What the repository does

- Dependabot watches the Python dependencies and the GitHub Actions used here (`.github/dependabot.yml`).
- A weekly `pip-audit` checks the image's exact versions in `deploy/constraints.txt` (`.github/workflows/audit.yml`).
- A CycloneDX SBOM of those versions is built on every push to `main` and on every version tag, and kept as a workflow
  artifact (`.github/workflows/sbom.yml`).

Krusgraph holds no security certification (no SOC 2, no ISO 27001). If a report shows that customers may be affected,
they are told under `docs/INCIDENT-RESPONSE.md`; customers under NIS2 or the Swedish cybersecurity act will find the
supplier view in `docs/SECURITY-SUPPLIER.md`.
