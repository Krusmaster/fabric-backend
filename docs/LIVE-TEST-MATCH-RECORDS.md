# Live test checklist: match_records on two lakehouses

*Written by round MR1, 9 December 2026. Not run yet.* For the maintainer, on synthetic data only. This is the first
time `match_records` (docs: /docs, "Match records across systems") runs against Fabric. Until now it is unit-tested on
the synthetic set and on the multi-lakehouse fixture in SQLite, and its three-part names were checked as SQL text only
(`tests/test_gr1_record_match.py`, `tests/test_mr1_match_records_live.py`). Fill in **Result** (✓, or what came
instead) for each step; a step passes when the answer says what **Expected** says. As in [LIVE-TEST.md](LIVE-TEST.md),
no workspace or tenant id is written here, and the protocol of a run stays outside the repository; what goes in
afterwards is in step 8.

The switch is off in the hosted service. Switching it on lists `match_records` for every signed-in user (it reads and
counts only; nothing is merged or written), so the steps below switch it on, test, and then either keep it on or roll
it back (step 7).

## Before you start

- **Where.** On your own machine, with the Azure CLI, `git` and `python3`, in an up-to-date checkout of `main`
  (`--update` builds the image from the checkout you stand in), signed in to the Azure directory of the hosted service.
- **A test workspace.** A Fabric workspace on a capacity (or a trial) that holds nothing but test data, here called
  *workspace A*. For step 6 a second one, *workspace B*, on the same tenant.
- **The data.** Only the synthetic customers of `fabric_backend/seed.py` (`RECORDS`): invented companies, organisation
  numbers in a made-up format (`QX-nnnn-nn`). The same rows `match_records(sample=true)` counts, so every count below is
  known in advance.

## 1. Two lakehouses in workspace A, loaded with the synthetic set

1. In workspace A create two lakehouses, `crm_lh` and `erp_lh`, each with **Lakehouse schemas** ticked (without it
   the SQL endpoint does not show schema tables, and the notebook stops before writing anything).
2. Create a notebook, set its default lakehouse to `crm_lh`, paste the whole of
   [`examples/match_records_live/load_crm_lh.py`](../examples/match_records_live/load_crm_lh.py) into one cell and run
   it. It writes `crm.accounts` (13 rows).
3. Create a second notebook (or change the default lakehouse) for `erp_lh`, paste
   [`examples/match_records_live/load_erp_lh.py`](../examples/match_records_live/load_erp_lh.py) and run it. It writes
   `erp.KNA1` (12 rows) and `mdm.customer` (13 rows).
4. Wait until each lakehouse's SQL analytics endpoint shows the tables (it syncs the Delta tables after a minute or so).

The two notebooks are generated from `seed.RECORDS` by `python -m fabric_backend.record_match_live
examples/match_records_live`; a test checks that the committed files are the generated ones and that together they
write exactly the sample set, in its order.

| # | Check | Expected | Result |
| --- | --- | --- | --- |
| 1.1 | `crm_lh`: the notebook's output | `crm_lh.crm.accounts 13 rows` | |
| 1.2 | `erp_lh`: the notebook's output | `erp_lh.erp.KNA1 12 rows`, `erp_lh.mdm.customer 13 rows` | |
| 1.3 | The SQL endpoint of `crm_lh`: `SELECT COUNT(*) FROM [erp_lh].[erp].[KNA1]` | 12 (a cross-lakehouse read works on this workspace) | |

## 2. Switch it on

`match_records` is registered only with `KRUSGRAPH_MATCH_RECORDS=1`. The switch is the key `match_records` in
`deploy/krusgraph.json` (false in `deploy/krusgraph.example.json`); `--update` sets the variable to 1 when the key is
true, and to 0 when it is false and the app has it on.

```bash
cd fabric-backend && git checkout main && git pull
cp ~/krusgraph.json deploy/                       # your saved copy; or: bash deploy/krusgraph.sh --from-azure
python3 - <<'PY'
import json
path = "deploy/krusgraph.json"
c = json.load(open(path))
c["match_records"] = True
json.dump(c, open(path, "w"), indent=2); open(path, "a").write("\n")
PY
cp deploy/krusgraph.json ~/krusgraph.json
bash deploy/krusgraph.sh --update --dry-run       # reads the app, changes nothing
bash deploy/krusgraph.sh --update                 # builds this checkout and sets the variable
bash deploy/krusgraph.sh --doctor                 # reads only
```

| # | Check | Expected | Result |
| --- | --- | --- | --- |
| 2.1 | `--update --dry-run` | the list of variables holds `KRUSGRAPH_MATCH_RECORDS=1`; "TORRKÖRNING", nothing built | |
| 2.2 | `--update` | ends with `KLART: ... svarar med bygget src-...` and `Operatörsbrytare på: ... match_records ...` | |
| 2.3 | `--doctor` | a row `Brytare match_records` with `OK` (`KRUSGRAPH_MATCH_RECORDS=1 i appen och "match_records": true i konfigurationen`); every other row as before | |
| 2.4 | The site's docs, "Match records across systems" | **Availability.** "Switched on in the hosted service: `match_records` is in the tool listing." (no longer "Not yet switched on") | |
| 2.5 | The site's tool reference | a row for `match_records`, status experimental, "nothing (counting queries)" | |
| 2.6 | Claude, after reconnecting the connector | `match_records` is among the tools (listed after the guided path's tools) | |

## 3. The sample first

Ask Claude to call `match_records` with `sample=true`. Nothing in Fabric is read; it checks that the hosted tool
answers. Expected: the same counts as in step 5's tables, `where` names the synthetic set.

| # | Check | Expected | Result |
| --- | --- | --- | --- |
| 3.1 | `match_records` with `sample=true` | `all_sides`: 15 keys, 8 in all, 2 in some, 3 in one only, 2 duplicated, 2 conflicts | |

## 4. Two sides in two lakehouses

The call, with workspace A's name or id as `workspace`:

`sides`:

```json
[
{"label": "CRM", "source": "crm_lh", "schema": "crm", "table": "accounts", "key": "org_no", "compare": {"name": "account_name", "country": "country"}},
{"label": "ERP", "source": "erp_lh", "schema": "erp", "table": "KNA1", "key": "STCD1", "compare": {"name": "NAME1", "country": "LAND1"}}
]
```

`entity`: `customer` (the default). Ask for the SQL of the counts too (each count carries its statement).

| # | Check | Expected | Result |
| --- | --- | --- | --- |
| 4.1 | `where` | `connection`: "one SQL connection to crm_lh"; `names`: "three-part names [item].[schema].[table], one item per side" | |
| 4.2 | The rules | both keys N2; ERP's `STCD1` "as for CRM's org_no" | |
| 4.3 | `counts.pairs`, CRM + ERP | the CRM + ERP line of the first table below, every column | |
| 4.4 | `counts.per_side` | the CRM and ERP lines of the second table below | |
| 4.5 | The SQL | reads `[crm_lh].[crm].[accounts]` and `[erp_lh].[erp].[KNA1]`; SELECTs only | |
| 4.6 | Example keys | the CRM + ERP example keys of the last table below (organisation numbers are not masked) | |

## 5. Three sides: CRM, ERP and MDM

The same call with a third side (in `erp_lh`, a second schema):

```json
[
{"label": "CRM", "source": "crm_lh", "schema": "crm", "table": "accounts", "key": "org_no", "compare": {"name": "account_name", "country": "country"}},
{"label": "ERP", "source": "erp_lh", "schema": "erp", "table": "KNA1", "key": "STCD1", "compare": {"name": "NAME1", "country": "LAND1"}},
{"label": "MDM", "source": "erp_lh", "schema": "mdm", "table": "customer", "key": "org_number", "compare": {"name": "customer_name", "country": "country_code"}}
]
```

**Expected counts** (worked out by the engine on the same rows; `tests/test_mr1_match_records_live.py` pins them
against `match_records(sample=true)` and against the live code path with a fake workspace). Compare line by line:

| Pair | keys_total | matched | only_in_a | only_in_b | duplicated | conflicts | of which name | of which country | candidates_for_a_person |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| CRM + ERP | 13 | 8 | 2 | 1 | 2 | 2 | 1 | 1 | 0 |
| CRM + MDM | 14 | 9 | 1 | 3 | 1 | 1 | 0 | 1 | 1 |
| ERP + MDM | 14 | 10 | 0 | 3 | 1 | 1 | 1 | 0 | 0 |

| Side | rows | rows_without_key | keys | keys_duplicated | rows_in_duplicated_keys |
| --- | --- | --- | --- | --- | --- |
| CRM | 13 | 1 | 11 | 1 | 2 |
| ERP | 12 | 0 | 11 | 1 | 2 |
| MDM | 13 | 0 | 13 | 0 | 0 |

| All three (`all_sides`) | keys_total | in_all | in_some | in_one_only | duplicated | conflicts |
| --- | --- | --- | --- | --- | --- | --- |
| CRM, ERP, MDM | 15 | 8 | 2 | 3 | 2 | 2 |

| CRM + ERP example keys | Expected |
| --- | --- |
| only_in_a | `QX101010`, `QX101616` |
| only_in_b | `QX101212` |
| duplicated | `QX100808`, `QX101111` |
| conflicts | `QX100404`, `QX100606` |

What the numbers are, from the synthetic set: Delta Logistik is in Norway in the CRM and in Sweden elsewhere (the
country conflict); Zeta Data has another name in the ERP (the name conflict); Theta Tryck is twice in the CRM and My
Media twice in the ERP (the duplicates); Lambda Lås has no number in the CRM (`rows_without_key`); Kappa Kemi, Ny Nät,
Xi Textil and a mistyped Omikron Optik are in one or two systems only. The one candidate for a person (CRM + MDM) is
Omikron Optik under two different numbers: listed, never matched.

| # | Check | Expected | Result |
| --- | --- | --- | --- |
| 5.1 | `counts.pairs` | the three lines of the first table | |
| 5.2 | `counts.per_side` | the three lines of the second table | |
| 5.3 | `counts.all_sides` | the line of the third table | |
| 5.4 | `counts.summary` | "8 in all 3 once each, 2 in some but not all, 3 in one only, 2 duplicated within a source (cannot match safely); 2 of those 8 differ on a compared field. 1 row has no key." | |
| 5.5 | The next step it names | decide per field which source wins | |
| 5.6 | Speed | not claimed; note the call's time if the answer gives it | |

## 6. Another workspace: refused, then the shortcut

1. In workspace B create a lakehouse `crm_far_lh` with **Lakehouse schemas** and run
   `examples/match_records_live/load_crm_lh.py` in a notebook attached to it (the notebook only prints the name it was
   written for; the rows are the same).
2. Call `match_records` with workspace A as `workspace` and the CRM side moved to workspace B:

```json
[
{"label": "CRM", "workspace": "<workspace B>", "source": "crm_far_lh", "schema": "crm", "table": "accounts", "key": "org_no", "compare": {"name": "account_name", "country": "country"}},
{"label": "ERP", "source": "erp_lh", "schema": "erp", "table": "KNA1", "key": "STCD1", "compare": {"name": "NAME1", "country": "LAND1"}}
]
```

3. The workaround: in workspace A, open `erp_lh`, and under Tables make a OneLake shortcut to workspace B's
   `crm_far_lh`, schema `crm` (a schema shortcut, named `crm`, if the portal offers one; otherwise create the schema
   `crm` in `erp_lh` with `spark.sql("CREATE SCHEMA IF NOT EXISTS crm")` and make a table shortcut to `accounts` inside
   it). Wait for the SQL endpoint to show `crm.accounts` in `erp_lh`.
4. Call again with the CRM side as `{"label": "CRM", "source": "erp_lh", "schema": "crm", "table": "accounts", ...}`
   and the ERP side as in step 4.

| # | Check | Expected | Result |
| --- | --- | --- | --- |
| 6.1 | Step 2 | `kind` `cross_workspace`, "The sides are in different workspaces; nothing was read or counted.", the hint names a OneLake shortcut | |
| 6.2 | Step 4, `where` | "one SQL connection to erp_lh", "two-part names [schema].[table]" | |
| 6.3 | Step 4, CRM + ERP | the same CRM + ERP line as in 4.3 | |
| 6.4 | Which portal path made the shortcut | write down which of the two (schema or table shortcut) worked | |

Remove the shortcut afterwards if workspace A is used for other tests.

## 7. Keep it on, or roll back

To keep it on: nothing more; `deploy/krusgraph.json` and `~/krusgraph.json` hold `"match_records": true`, so later
`--update` runs keep it.

To roll back at once (a new revision, no build):

```bash
cfg() { python3 -c "import json,sys; print(json.load(open('deploy/krusgraph.json')).get(sys.argv[1]) or '')" "$1"; }
az containerapp update -n "$(cfg app)" -g "$(cfg resource_group)" --set-env-vars KRUSGRAPH_MATCH_RECORDS=0 --output none
```

Then set `"match_records": false` in `deploy/krusgraph.json` and `~/krusgraph.json`, so the next `--update` does not
switch it on again (with false, `--update` also sets `KRUSGRAPH_MATCH_RECORDS=0` itself and says "Stänger av
KRUSGRAPH_MATCH_RECORDS"). `--doctor` then shows no `Brytare match_records` row, and the docs say "Not yet switched
on" again.

| # | Check | Expected | Result |
| --- | --- | --- | --- |
| 7.1 | After a roll back, `--doctor` | no `Brytare match_records` row; a `VARNING` row there means the app and the config disagree | |
| 7.2 | After a roll back, Claude | `match_records` no longer listed after reconnecting | |

## 8. Afterwards: what goes into the repository

Only after a run in which the steps above were done and recorded, in a round of its own:

- **docs/LIVE-TEST.md**: a section "match_records live run" with the date, the build (`/healthz`), "workspace A, two
  lakehouses, synthetic data (seed.RECORDS)", and per step the tool, the inputs and what a user sees, in that file's
  table form. The CRM + ERP line and `all_sides` as counted; anything that differed from the tables above, as it came.
  Not tested is said as not tested (for example the shortcut path that was not tried).
- **fabric_backend/tool_status.py**: the fourth field of `_RAW["match_records"]` (today "unit tests on the synthetic
  CRM, ERP and MDM customers (SQLite); not run against Fabric") and an entry in `LIVE` with the date, the operation and
  the result, the same words as docs/LIVE-TEST.md. Only then does its status leave "experimental".
- **The docs page** (`fabric_backend/page_templates/DOCS.md`, "What it does not do yet"): "three-part names were checked
  as SQL text only, and nothing has run against Fabric" becomes what the run shows. The **Availability** line follows
  the switch by itself and needs no edit.
- **If it stays on**: the counts that name the hosted server's tools in text that is not generated from the server
  (`deploy/SUBMISSION.md` "49 tools, 38 read-only", `docs/MCP-REGISTRY.md` and `docs/DIRECTORY-SUBMISSION.md` "49
  tools") become 50 and 39, and "lists 16 of them" becomes 17. The site's own counts and the tool table follow
  `tool_status` and `tool_listing` and change by themselves; the tests that pin 49 count with the switch off.
- Nothing about the run's workspace or tenant ids, and no screenshots with them.
