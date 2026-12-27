# Confirmed writes (`KRUSGRAPH_CONFIRM_WRITES`)

2026-12-26, round CONFIRM1; extended the same day in round FOLLOW1 to the other creating tools. An operator switch, off
by default. Off, the tools, the tool listing and every answer are as before.

## Why

Every creating tool answers with a dry run by default and changes Fabric only with `dry_run=false`. Nothing ties that
second call to a dry run the user has seen: a model can call `dry_run=false` straight away. With the switch on, the user
sees what will be created (the item names, the workspace and the counts from the dry run) before anything changes in
Fabric, and says yes to it.

Eleven tools take part: `create_backend` and `create_views` (CONFIRM1), and since FOLLOW1 `create_semantic_model`,
`create_report`, `create_ontology`, `create_data_agent`, `create_silver_notebook`, `create_gold_views`,
`create_pipeline`, `create_drift_monitor` and `publish_catalog` (see [The tools](#the-tools)).

## How it works

With `KRUSGRAPH_CONFIRM_WRITES=1` on the server, a call of one of these tools with `dry_run=false`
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
  `dry_run`, `check` and the token itself left out) and a hash of the dry run's plan (what the write would send; per
  tool in [The tools](#the-tools)), with an expiry;
- `confirm_expires_at`: when the token stops holding, 15 minutes after the dry run (UTC);
- `confirm`: a sentence for the model: show the user what would be created, and on their yes call again with the same
  arguments, `dry_run=false` and this token. `publish_catalog`'s dry run already has a `confirm` of its own (the hash of
  its writes, which its write needs as before), so there the sentence is in `confirm_step` and `confirm` stays the
  tool's.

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
| `KRUSGRAPH_CONFIRM_WRITES` | `0` | The switch: `1`, `true`, `yes` or `on` turns confirmed writes on for the eleven tools above |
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

## With the cards

With `KRUSGRAPH_MCP_APPS` on as well (SWALL2), the dry run's Create button on the card carries the dry run's token, and the
second click on it sends the token with the call: that click is the person's yes. In a client with the form no token is
made, and the form comes after the click. Not yet tried in a live client.

## What it does not change

- With the switch off: nothing. `tests/test_golden.py` holds the listing and the answers byte for byte.
- With the switch on: the dry run itself, the other tools, the read-only address `/mcp/read` (it lists no creating
  tool), the local stdio server, and the Fabric workload's editor. The editor has its own review and Create: its build
  route calls the engine (`create_backend`) or the module's functions of the other tools, and FOLLOW1 registers the
  confirmed form only as the MCP tool, so the module's functions stay as they were.
- A call with `check` set (how a started create went) reads only and is not asked about.
- An answer `not_confirmed` or `confirm_needed` is counted as a dry run in the usage and activity records, since nothing
  was written.

## The tools

Each creating tool opts in with one entry in `confirm_writes.OPT_IN` (the function that reads the names and counts and
the plan from that tool's dry run) and `confirm=True` where `server.py` registers it (CONFIRM1's two tools use the
`opt_in` call there). The form and `would_create` show the names, the workspace and the counts below; the hash covers
the plan column.

| Tool | Form and `would_create` | Plan hash |
|---|---|---|
| `create_backend` | the API's name; create or update; tables, relationships | the request body `deploy()` sends (every definition part as sent, also when the answer leaves the definition out), the REST call, what changes |
| `create_views` | the views' names and schema; views | the schema and each view's SQL |
| `create_semantic_model` | the model's name; create, update or refresh; tables, relationships, measures | the REST call, every definition part, the request body with its description, the refresh and what an update replaces |
| `create_report` | the report's name and its semantic model; pages, visuals | the visuals, the REST call and the PBIR parts |
| `create_ontology` | the ontology's name; entity types, relationship types | the summary, the REST call and every definition part, also on the shared ontology's path |
| `create_data_agent` | the agent's name; tables, relationships, example queries | the agent's instructions, data source, tables, examples, topics and templates, the REST calls, the ontology or semantic model it adds, and every field of the spec that `data_agent.apply` sends (the silver and gold layers' own texts, the published description) |
| `create_silver_notebook` | the notebook's name; silver tables | the request body (the whole notebook and its description), the REST call and the steps |
| `create_gold_views` | the notebook's name; gold views | the request body (the whole notebook and its description), the REST call and each view's SQL |
| `create_pipeline` | the notebooks' and the pipeline's names; notebooks, data pipelines, runs and schedules when asked | every notebook's text (also on the shared gold path), the pipeline definition, the REST calls and the jobs with their `confirm` |
| `create_drift_monitor` | the notebook's and the pipeline's names; notebooks, data pipelines, schedules when asked | the notebook, the pipeline, the description with the plan marker, the schedule when asked, the alert and the REST calls; with `health_model=true` the whole dry run but its note, and both items' parts and the model's description |
| `publish_catalog` | the data products' names; data products, writes | its own `confirm`, every write (also those `_bounded` would cut) and the diff |

What a dry run leaves out to fit one answer (a semantic model's or an ontology's table parts, a pipeline's notebooks
past the answer's size, a gold or drift monitor notebook that `_bounded` would shorten) the tool hands to
`confirm_writes.unshown` during the dry run, so the hash covers what the write would send, not only what the answer
shows. `create_report`'s `name_check.checked_at` (the time of the check) is not in the hash.

Round HASHGAP1 (26 December 2026) checked each tool's dry run against what its write sends and closed these gaps:

- `create_backend`: the API definition was in the hash only as the answer showed it, so a definition the answer left
  out (too long for one answer) was not covered, and the answer shows `graphql-definition.json` parsed, not the bytes
  sent. The dry run now hands `deploy.request_body(env)`, the body `deploy()` sends, to `unshown`.
- `create_silver_notebook` and `create_gold_views`: a long notebook's content is left out of the answer before the
  hash was taken. The request body (the whole notebook and its description) is now in the hash.
- `create_data_agent`: with `layer` silver or gold, `data_agent.apply` sends that layer's instructions, examples,
  topics and templates, which the answer's `agent` does not show; also the published description. The spec's fields
  that `apply` reads are now in the hash.
- `create_semantic_model` and `create_drift_monitor`: the description sent carries Krusgraph's plan marker, which the
  answer does not show. It is now in the hash; for the health model also both items' parts, which `_bounded` may cut.
- The shared ontology (ON1) and the shared gold pipeline (ON2): their dry runs leave parts and the notebook out to fit,
  and now hand them to `unshown` as the main paths do.
- `publish_catalog`: its `confirm` already covers the writes; every write is now also in the token's hash directly.

Checked and left as they were: `create_views` (the answer holds every statement it runs), `create_report` (the
answer holds the parts and the body's name and description), `create_ontology` on its main path and `create_pipeline`
on its main path (FOLLOW1's `unshown` covers what they leave out). Two things a dry run cannot hold are not in the
hash: the ids Fabric gives a notebook or a model when it is created, which the pipeline and the health model's report
take in place of a placeholder, and anything that changes in Fabric between the dry run the wrapper makes to check
the token and the write right after it.

Two tools have a confirm code of their own: `publish_catalog`'s `confirm` (over its writes) and `create_pipeline`'s
`confirm_jobs` (over what runs and when). Each is empty in the dry run and set in the write, so it is not one of the
token's arguments; the code is in the plan hash and the tool still checks it as before. A valid token never replaces
it: `publish_catalog` still needs its `confirm` and a workspace on its allow list, `create_pipeline` still needs
`confirm_jobs` for Run once or Schedule.

## Not tried live

Unit-tested only, with the python-sdk's in-process client in both protocol forms and the recorded Fabric doubles of
`tests/golden_support.py` (`tests/test_confirm1_confirm_writes.py`, for the nine tools of FOLLOW1
`tests/test_follow1_confirm_progress.py`, and for the plan hash of HASHGAP1 `tests/test_hashgap1_plan_hash.py`). The recorded shop has no catalog writes, so `publish_catalog` is tested up to
its own guard. Not run against Fabric, and not tried from an MCP client that shows elicitation
forms ([LIVE-TEST.md](LIVE-TEST.md)).
