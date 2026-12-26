# Confirmed writes (`KRUSGRAPH_CONFIRM_WRITES`)

2026-12-26, round CONFIRM1. An operator switch, off by default. Off, the tools, the tool listing and every answer are
as before.

## Why

Every creating tool answers with a dry run by default and changes Fabric only with `dry_run=false`. Nothing ties that
second call to a dry run the user has seen: a model can call `dry_run=false` straight away. With the switch on, the user
sees what will be created (the item names, the workspace and the counts from the dry run) before anything changes in
Fabric, and says yes to it.

Today two tools take part: `create_backend` and `create_views`. The others answer as before (see
[Later](#later)).

## How it works

With `KRUSGRAPH_CONFIRM_WRITES=1` on the server, a call of `create_backend` or `create_views` with `dry_run=false`
goes one of two ways, chosen per call by what the client declared when it connected.

### A client with elicitation

The client declared form elicitation in its capabilities (the MCP specification's `elicitation` capability; a bare
`elicitation: {}` counts as form). The server first works out the dry run, then asks the user with a short form
through the python-sdk's elicitation API (`Resolve` and `Elicit` in `mcp.server.mcpserver.resolve`). The form's text
says what will be created and where, for example:

> Krusgraph create_views will create or alter 3 T-SQL views in schema 'krusgraph': vw_order_items, vw_orders,
> vw_orders_ship_to, in workspace 'demo' from source 'demo_lh' (3 views). Nothing changes in Fabric unless you confirm.

It holds item names, the workspace, the source and counts only: no rows and no SQL. The form has one field, `confirm`
(yes or no).

- Accept with `confirm` set to yes: the tool runs as before with `dry_run=false`.
- Decline, cancel, or accept with `confirm` set to no: nothing is created or changed. The answer is not an error; it has
  `kind: not_confirmed`, `answer` (what the user chose), `would_create` (the names and counts) and a hint.

The SDK carries the question in the form the connection speaks: a separate `elicitation/create` request up to protocol
version 2025-11-25, and an `InputRequiredResult` round from 2026-07-28 on. A dry run (`dry_run=true`) asks nothing.

### A client without elicitation

The dry run's answer carries three more fields:

- `confirm_token`: an HMAC-SHA256 over the tool's name, the call's arguments (defaults filled in, keys sorted;
  `dry_run`, `check` and the token itself left out) and a hash of the dry run's plan (for `create_backend` the API
  definition and the REST call it would make, for `create_views` the views' SQL), with an expiry;
- `confirm_expires_at`: when the token stops holding, 15 minutes after the dry run (UTC);
- `confirm`: a sentence for the model: show the user what would be created, and on their yes call again with the same
  arguments, `dry_run=false` and this token.

`dry_run=false` then needs that token in `confirm_token`. The server works out the dry run again and checks the token
against it. When the token is missing, has expired, or does not match (other arguments, another tool, or a plan that
changed since the dry run, for example a table added to the source), nothing is created or changed. The answer is not an
error; it has `kind: confirm_needed`, `reason` (`missing`, `expired` or `does_not_match`), `would_create` and a hint
to make a new dry run.

A token says that a dry run with these arguments was made in the last 15 minutes. It does not show that a person read
it: a model can pass the token on without asking. The form above is the way that reaches the user directly.

### The key

| Variable | Default | Meaning |
|---|---|---|
| `KRUSGRAPH_CONFIRM_WRITES` | `0` | The switch: `1`, `true`, `yes` or `on` turns confirmed writes on for `create_backend` and `create_views` |
| `KRUSGRAPH_CONFIRM_KEY` | unset | The key of the token's HMAC: a secret (an app setting, or a Key Vault reference), never in a repository. Use a long random value, for example 32 random bytes in hex |

Without `KRUSGRAPH_CONFIRM_KEY` each server process draws a random key the first time it makes or checks a token.
A token then holds only in the process that made it: after a restart, or when the next call lands on another replica,
it does not match and the answer is `confirm_needed`; a new dry run gives a token that works. With several replicas,
set the key.

The server never logs the token or the key; the token appears only in the dry run's answer and in the call that sends
it back. `tests/test_confirm1_confirm_writes.py` checks that neither appears in the logs.

## Turning it on in the hosted app

The switch and the key are app settings of the hosted Container App. Adding them is the operator's step; this
change does not touch the deployment files. Until then the hosted server answers as before.

## What it does not change

- With the switch off: nothing. `tests/test_golden.py` holds the listing and the answers byte for byte.
- With the switch on: the dry run itself, the other tools, the read-only address `/mcp/read` (it lists no creating
  tool), the local stdio server, and the Fabric workload's editor (its build route calls the engine directly, not
  these tools).
- A call with `check` set (how a started create went) reads only and is not asked about.
- An answer `not_confirmed` or `confirm_needed` is counted as a dry run in the usage and activity records, since nothing
  was written.

## Later

Each creating tool opts in with one entry in `confirm_writes.OPT_IN` (the function that reads the names and counts
and the plan from that tool's dry run) and the `opt_in` call where `server.py` registers it. Not yet opted in:
`create_semantic_model`, `create_report`, `create_ontology`, `create_data_agent`, `create_silver_notebook`,
`create_gold_views`, `create_pipeline`, `create_drift_monitor` and `publish_catalog`.

## Not tried live

Unit-tested only, with the python-sdk's in-process client in both protocol forms and the recorded Fabric doubles of
`tests/golden_support.py`. Not run against Fabric, and not tried from an MCP client that shows elicitation
forms ([LIVE-TEST.md](LIVE-TEST.md)).
