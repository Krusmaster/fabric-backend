# Live test checklist: the SAP pack against real SAP tables

> **Since 14 December 2026 (round SAPX1)** the SAP pack is part of the hosted Krusgraph service and is not in the
> open-source repository: its module files (`packs/sap/`), the SAP Data Dictionary, texts and customizing rules
> (`ddic`, `sap_terms`) and the declared rules file reader (`declared_rules`) are in a private package the hosted
> service installs. This repository runs without it: the SAP pack's rules do not fire, only the generic rules
> apply, and `sap_pack_draft` says the pack is not installed (`fabric_backend/private_ext.py`). File names below that
> point into `fabric_backend/packs/sap/` describe the hosted service's pack.

For the maintainer. This is the first test of whether the SAP pack ([SAP.md](SAP.md)) is right about SAP. The unit
tests only show that the engine applies the pack as written, against a schema generated from the pack itself. Fill in
**Result** (✓, or what came instead) and **Date** for each row; a row passes when the answer says what **Expected**
says. As in [LIVE-TEST.md](LIVE-TEST.md), the protocol of a run stays outside the repository; what goes in is the
`verified` entry per relationship (step 6), written by `fabric-backend sap-verify --write`.

## Before you start

- **A system you may describe.** Use an SAP sandbox, a training or demo system, or a mirror of one, whose tables you
  are allowed to read and whose existence you may mention. The `where` you record (step 5) describes it without naming
  a company: "SAP S/4HANA sandbox, demo data", "SAP ECC training system". Never a customer's or an employer's system
  unless they have agreed in writing, and even then no names in the repository.
- **The tables in Fabric.** The SAP tables sit in a lakehouse, a mirrored database (Fabric mirroring of SAP through
  SAP Datasphere) or a warehouse, in one schema. Names may carry a prefix (`sap_vbak`) or not. The more of the order-to-cash tables
  there are, the more relationships get checked: at least `KNA1`, `MARA`, `VBAK`, `VBAP`, `LIKP`, `LIPS`, `VBRK`,
  `VBRP` and `VBFA`.
- **The client column.** Note whether the extract kept `MANDT`. If it did not, the pack drops it on both sides and
  says so (`client_dropped`).
- **A deployed build** from main at or after round n31 (`curl -s https://krusgraph.com/healthz`).

## 0. A synthetic run first (round n32)

Before a real system, run the whole chain on synthetic SAP-shaped tables in the demo workspace. That shows the tools
work on SAP-shaped data in Fabric: the prefix `sap_`, the client column, the extended relationships, the masking.
It does **not** show that the pack is right about SAP, because the rows are written from the pack;
`sap-verify --write` refuses to record such a run.

1. **The quickest way (round n33):** open
   [`examples/sap_demo/load_sap_demo_inline.py`](../examples/sap_demo/load_sap_demo_inline.py) on GitHub, copy all of
   it, paste it into one cell of a new notebook attached to `demo_lh`, and run it. The rows are inside the cell;
   nothing to upload. It writes the same 17 tables as below. Then go to step 3.

   Or, on your machine: `fabric-backend sap-demo --out sap_demo` writes 17 CSV files, `_types.json` and
   `load_sap_demo.py` (every value made up: "Demo Customer 10", e-mail at `example.invalid`).
2. In Fabric: upload the files to `demo_lh` under `Files/sap_demo`, open `load_sap_demo.py` as a notebook attached to
   `demo_lh`, run it. It writes `sap_t001`, `sap_kna1`, `sap_vbak` … as Delta tables (replacing tables of those names).
3. In Claude, against `demo_lh` and the schema the tables landed in (`dbo` unless the lakehouse has schemas):

| # | Question in Claude | Expected (the same as `tests/test_sap_demo.py` finds in SQLite) | Result | Date |
| --- | --- | --- | --- | --- |
| 0.1 | *"Which SAP tables does the SAP pack recognise in demo_lh?"* (`sap_pack_draft`) | 17 tables, from `sap_t001` to `sap_adr6`; keys with `MANDT` (`CLIENT` for `ADRC`, `ADR6`) | as expected (earlier run, PR #4) | earlier run |
| 0.2 | *"Check the plan of demo_lh against the data, max_items 200."* (`validate_plan`) | 17 of 17 keys unique, 32 of 34 relationships hold without orphans; `sap_vbap` → `sap_vbak` has 1 orphan (the planted item of order 0000000009) | summary verbatim "17 of 17 keys unique, 32 of 34 relationships hold without orphans"; `sap_vbap` → `sap_vbak` "1 of 6 rows (16.7%) point at nothing"; `sap_vbfa` → `sap_vbak` (VBTYP_N A–L) "no rows with a value: nothing to check"; no SQL Server error 130 | 29 Oct 2026, build src-6423dd7301bf53c2 (747768a) |
| 0.3 | (same answer) `amount_levels` | `sap_vbak.NETWR` over `sap_vbap` rows, up to 3 lines per order; the explanation names the referenced header values and how many of them are in `sap_vbak` ("4 referenced header value(s), 3 of them in sap_vbak": the fourth is the orphan order 0000000009); `min_lines` 1 and `max_lines` 3, so the explanation names no factor: the orders have between 1 and 3 lines, and the average number of lines is not the ratio of the sums (on `/check?example=sap` the sums are 1 950 against 750, 2.6 times). Where every invoice has 2 lines (`sap_vbrk.NETWR` over `sap_vbrp`) it says "comes out 2 times too large" | `sap_vbak.NETWR` over `sap_vbap`, avg_lines 1.5, max_lines 3; also `sap_vbap.NETWR` over `sap_vbep`, `sap_lips` and `sap_vbrp`, and `sap_vbrk.NETWR`, `MWSBK` over `sap_vbrp` with 2 rows. The explanation then said "(4 row(s) of sap_vbak referenced)" although `sap_vbak` has 3 rows; reworded in n50. It also said "comes out about 1.5 times too large", the average number of lines, not the ratio of the sums; fixed in n89 | 29 Oct 2026, build src-6423dd7301bf53c2 (747768a) |
| 0.4 | (same answer) `sap_kna1` → `sap_adrc` | 3 rows with a value, 0 orphans, 0 matching twice (version I and the expired period are left out) | rows_with_value 3, orphans 0, several 0 (valid_on, NATION blank) | 29 Oct 2026, build src-6423dd7301bf53c2 (747768a) |
| 0.5 | *"Show five rows of sap_adr6."* (`sample_rows`) | `SMTP_ADDR` shown as `***`, the reason naming the SAP pack | as expected (earlier run, PR #4) | earlier run |
| 0.6 | `fabric-backend sap-verify validation.json --where "synthetic SAP demo" --when YYYY-MM-DD` | 32 verified, 1 review (`VBAP` → `VBAK`), 1 no evidence (`VBFA` → `VBAK`), 6 not checked; with `--write` it refuses | not run yet: needs validation.json locally | remains |

The counts assume the schema holds only these 17 tables; other tables in it add their own keys and relationships to the answer. They can also differ from SQLite in one way: Spark reads an empty CSV field as `NULL`, SQLite keeps `''`. The
checks treat both as no value, so the expected numbers are the same.

### 0b. The SAP full demo (round SAPD1, 21 Nov 2026)

The same chain on 45 tables: the 17 above plus 28 of procure to pay (`LFA1`, `LFB1`, `LFM1`, `T024E`, `T001W`, `EBAN`,
`EKKO`, `EKPO`, `EKET`, `EKBE`, `RBKP`, `RSEG`), finance (`T004`, `SKA1`, `SKB1`, `KNB1`, `TKA01`, `CSKS`, `CEPC`,
`BKPF`, `ACDOCA`), the business partner (`BUT000`, `BUT020`, `CVI_CUST_LINK`) and pricing (`T685`, `KONH`, `KONP`,
`PRCD_ELEMENTS`). Every value is made up, and every table and column name is one the pack has. Write it with
`fabric-backend sap-demo --full --out sap_demo` (45 CSV files) or `--full --notebook <file>` (one cell); in Python
`fabric_backend.sap_demo.tables(full=True)`. Use a schema of its own, so the counts of part 0 above stay as they are.

| # | Question in Claude | Expected (the same as `tests/test_sapd1_sap_full_demo.py` finds in SQLite) | Result | Date |
| --- | --- | --- | --- | --- |
| 0b.1 | `sap_pack_draft` | 45 tables; variant hint S/4HANA (`ACDOCA`, `PRCD_ELEMENTS`); `ACDOCA` keyed by `RCLNT`, the business partner tables by `CLIENT` | not run yet | remains |
| 0b.2 | `validate_plan`, max_items 200 | "45 of 45 keys unique, 80 of 88 relationships hold without orphans"; review: `VBAP` → `VBAK` and `EKPO` → `EKKO` (the planted items), and `EKKO` → `T024E`, `LFM1`, `LFB1`, `EKPO` → `T001W` (client 200's purchase order, whose supplier has no data in client 200) | not run yet | remains |
| 0b.3 | (same answer) `amount_levels` | also `sap_rbkp.RMWWR`, `WMWST1` over `sap_rseg` (up to 2 items) and `sap_ekpo.NETWR` over `sap_ekbe` (goods and invoice receipt per item) | not run yet | remains |
| 0b.4 | `domain_draft` | five data products: procure-to-pay, order-to-cash, finance, customer master, pricing | not run yet | remains |

### 0c. The same tables through open mirroring (round TB2, 11 December 2026)

Krusgraph has read a mirrored database only through a fake in the tests. This part lands the same 17 synthetic tables
in a real **open mirrored database** in the demo workspace, the way SAP extraction tools that use open mirroring land
SAP tables, without an SAP system and without any such tool. The loader (`fabric_backend/sap_landing.py`) writes
Microsoft's landing-zone format as Learn describes it ("Open mirroring landing zone requirements and formats",
learn.microsoft.com/fabric/mirroring/open-mirroring-landing-zone-format, ms.date 2025-09-09, updated 2026-02-03): per
table a folder with `_metadata.json` (`keyColumns`: the SAP pack's key, `MANDT` first) and the data files
`00000000000000000001` (every row, no `__rowMarker__`) and, for `KNA1` and `VBAK`, `00000000000000000002` with
`__rowMarker__` as the last column: an update (1), an upsert (4), an insert (0) and the delete (2) of that insert.
Applied in order they change two values and nothing else (`TELF1` of customer 0000000011, `AEDAT` of order 0000000002),
so the expected counts are those of part 0. **Nothing of this has run in Fabric yet**: the format is written from the
Learn page and tested on local files and a fake upload (`tests/test_tb2_sap_landing.py`).

1. In the demo workspace (F2): **+ New item → Mirrored database (open mirroring)** ("Tutorial: Configure open
   mirroring", learn.microsoft.com/fabric/mirroring/open-mirroring-tutorial). Name it `sap_mirror_demo`. Copy the
   **Landing zone** URL from its Home page (`https://onelake.dfs.fabric.microsoft.com/<workspace id>/<mirrored database
   id>/Files/LandingZone`). Use a new, empty mirrored database: the loader never overwrites or deletes a file, and stops
   at the first one that is already there.
2. On your machine: `fabric-backend sap-demo mirror --out sap_demo_landing` writes the files (CSV by default, no
   dependency; `--format parquet` needs `pip install pyarrow`). Look at `VBAK/_metadata.json` and
   `VBAK/00000000000000000002.csv`.
3. `az login` (the tenant of the workspace), then a dry run:
   `fabric-backend sap-demo mirror --landing-zone <URL>` (the same files, built in memory). It prints every call it would send
   (PUT to create a file, PATCH to append and flush), 108 for 36 files, and sends nothing. The token is for the Azure
   Storage audience (`az account get-access-token --resource https://storage.azure.com`, or `ONELAKE_TOKEN`) and is never
   printed.
4. The same command with `--upload`. It answers "sent 108 calls for 36 files", or names the
   call it stopped at and why.
5. Wait until the mirrored database's **Monitor replication** shows the 17 tables running and rows replicated (Learn: the
   number is cumulative, inserts, updates and deletes together, not a row count). Then in its SQL analytics endpoint:
   `SELECT COUNT(*) FROM dbo.VBAK` is 3, `SELECT AEDAT FROM dbo.VBAK WHERE MANDT = '100' AND VBELN = '0000000002'` is
   `20261005`, and order `0000000003` is not there. If the endpoint shows columns the files do not have, or an empty
   SAP field as `NULL`, write it down: the checks treat both as no value.
6. In Claude, against `sap_mirror_demo`, schema `dbo`:

| # | Question in Claude | Expected | Result | Date |
| --- | --- | --- | --- | --- |
| 0c.1 | *"Which SAP tables does the SAP pack recognise in sap_mirror_demo?"* (`sap_pack_draft`) | 17 tables, `T001` to `ADR6`, under their plain SAP names; keys with `MANDT` (`CLIENT` for `ADRC`, `ADR6`) | not run yet | remains |
| 0c.2 | *"Plan sap_mirror_demo, schema dbo."* (`plan_backend`) | keys and relationships with rule `SAP pack`, `MANDT` in every key and join | not run yet | remains |
| 0c.3 | *"Check the plan against the data, max_items 200."* (`validate_plan`) | as 0.2: "17 of 17 keys unique, 32 of 34 relationships hold without orphans"; `VBAP` → `VBAK` 1 orphan; `KNA1` → `ADRC` 3 rows with a value, 0 orphans, 0 matching twice | not run yet | remains |
| 0c.4 | *"Show five rows of ADR6."* (`sample_rows`) | `SMTP_ADDR` as `***`, the reason naming the SAP pack | not run yet | remains |
| 0c.5 | *"Create an API for GraphQL sap_mirror_api from sap_mirror_demo, schema dbo. Dry run first."* (`create_backend`) | the dry run: the tables, keys and relationships it would build, nothing created | not run yet | remains |
| 0c.6 | the same with `dry_run=false`, then *"Verify the build of sap_mirror_api."* (`verify_build`) | created; `verify_build` compares what was built with the dry run, rule by rule | not run yet | remains |
| 0c.7 | The Krusgraph item: **+ New item → Krusgraph → After mirroring: choose a mirrored database** → `sap_mirror_demo`, `dbo` → Find keys and relationships → Check → one output → Dry run → Create (the workspace needs a lakehouse to write to) | the pack's keys and links marked "from the SAP pack"; the same check numbers as 0c.3; the dry run names the target lakehouse | not run yet | remains |

7. Afterwards: pause the F2 capacity (Azure portal → the Fabric capacity → **Pause**, or `az fabric capacity suspend
   --resource-group <group> --capacity-name <name>`). While it is paused nothing in the workspace answers and mirroring
   does not replicate; resume before the next run. Delete `sap_mirror_demo` and `sap_mirror_api` yourself when they are
   no longer needed: the loader and Krusgraph never delete an item.

**`TABLE~FIELD` names (round TB3).** Some SAP extractions name columns `TABLE~FIELD` (`VBAK~VBELN`; Theobald-style
`PrefixedCode` names). `fabric-backend sap-demo mirror --tilde-names` writes the tables that way (`keyColumns` too).
Since round TB3 Krusgraph reads a column as its field when the part before the tilde is the table's own SAP name
(without case, after the usual prefix or suffix: `VBAK~VBELN` in `VBAK` or `sap_vbak`); keys, pack links and the name
rules match on the field. A foreign `X~Y` (`KNA1~NAME1` in `VBAK`) is left as it is and listed under `prefixed_names`
in `plan_backend` and `sap_pack_draft`. The source column is never renamed: every query reads `[VBAK~VBELN]` (backticks
in Spark), and what Krusgraph builds names it `VBELN` (`VBAK_VBELN` when the table also has a `VBELN`): the GraphQL
fields, the semantic model's columns (their `sourceColumn` stays `VBAK~VBELN`), the ontology's properties, the views'
and gold views' columns and the combined key columns the silver notebook writes (`MANDT_VBELN_key`). The silver tables
keep the source's column names. **Tried on our synthetic data only** (`tests/test_tb3_tilde_names.py`, and
`tests/test_spark_notebooks.py` on a local Spark): the 17 tables with tilde names give the same keys, links and counts
as with plain names. To try it in Fabric, use a second mirrored database (`sap_mirror_tilde`; `keyColumns` cannot be
changed once set) and expect the answers of 0c.1 to 0c.6 with `VBAK~VBELN` where 0c says `VBELN`.

### 0d. The same tables as Iceberg tables in a lakehouse (round TB2)

The other route: native Iceberg tables written through OneLake's Iceberg REST catalog, which OneLake shows as Delta
tables. `fabric-backend sap-demo iceberg` (`fabric_backend/sap_iceberg.py`) follows Learn's PyIceberg sample ("Iceberg
table API samples", learn.microsoft.com/fabric/onelake/table-apis/iceberg-table-apis-get-started, ms.date 2026-10-09):
endpoint `https://onelake.table.fabric.microsoft.com/iceberg`, `warehouse` = `<workspace id>/<lakehouse id>`, a token for
`https://storage.azure.com/.default`, vended credentials. Status: Learn's overview (ms.date 2026-10-09) marks the
additional table metadata API and the table read API as preview and the Iceberg metadata API without a preview mark;
read it again before the run. PyIceberg is not a dependency of Krusgraph. **Not run in Fabric**: the table definitions,
the catalog settings and the order of calls are tested with a fake catalog only.

1. A new lakehouse **without** schemas in the demo workspace, `sap_iceberg_lh`. The tenant setting "Users can access
   data stored in OneLake with apps external to Fabric" must be on.
2. `pip install "pyiceberg[pyarrow]>=0.12.0" adlfs` (Learn's line), `az login`.
3. Dry run: `fabric-backend sap-demo iceberg --workspace-id <guid> --lakehouse-id <guid>`: 17 tables `dbo.T001` …
   `dbo.ADR6`, the catalog settings without a token, nothing created.
4. The same with `--write`: per table create and append; a table that exists is skipped and named, never dropped or
   replaced (Learn's sample ends with `drop_table`, which deletes the table's folder; the loader never calls it).
5. Wait 5 seconds to 2 minutes, then check `Tables/<table>/_delta_log/latest_conversion_log.txt` (**View files**) for
   each table. Then run 0c.1 to 0c.6 against `sap_iceberg_lh`, schema `dbo`; the expected numbers are those of part 0
   (no change files here). Pause the capacity afterwards as in 0c step 7.

Known traps (Learn, "Use Iceberg tables with OneLake", learn.microsoft.com/fabric/onelake/onelake-iceberg-tables, ms.date
2026-07-30): the Delta metadata takes **5 seconds to 2 minutes**, and writes more often than every 2 minutes can show
an inconsistent table; **equality deletes make the conversion fail** (the loader only appends); **column renames are not
supported**, recreate the table instead; **not supported with private links**; not yet in Qatar Central and Norway West.
**Schema-enabled lakehouses:** the table API has one namespace level, the schema, and a lakehouse without schemas
answers with a fixed `dbo`; the shortcut route converts only "directly under the Tables folder of a non-schema-enabled
lakehouse", and Learn does not say whether a native table created through the catalog in a schema-enabled lakehouse is
converted the same way. Use a lakehouse without schemas first; a schema-enabled one (`--namespace sap`) is a second,
separate test.

`--tilde-names` writes the Iceberg columns as `TABLE~FIELD` too. Krusgraph reads them as in 0c (round TB3), **tried
only on our synthetic data**: nothing has run against Iceberg tables with such names in Fabric, and whether OneLake's
Delta conversion keeps a `~` in a column name is Unverified; use a separate lakehouse for that test.

## 1. What the pack recognises

| # | Tool | Question in Claude | Expected | Result | Date |
| --- | --- | --- | --- | --- | --- |
| 1 | `list_tables` | *"Which tables are in <source>, schema <schema>?"* | the SAP tables with their columns | | |
| 2 | `sap_pack_draft` | *"Which SAP tables does the SAP pack recognise in <source>, schema <schema>?"* | the tables named above; `variant_hint` ecc or s4hana if a table only one variant has is there; `missing_columns` empty or explained | | |
| 3 | `sap_pack_draft` on a source **without** SAP tables | *"…and in demo_lh, schema shop?"* | begins "no SAP tables recognised": the pack does not touch other schemas | | |
| 4 | `plan_backend` | *"Plan <source>, schema <schema>."* | keys with `MANDT` and rule `SAP pack`; `extended_relationships` present if `VBFA`, `ACDOCA`/`CSKS`, `ADRC` or the CVI tables are there | | |

## 2. Against the rows

| # | Tool | Question in Claude | Expected | Result | Date |
| --- | --- | --- | --- | --- | --- |
| 5 | `validate_plan` | *"Check the plan of <source>, schema <schema> against the data, max_items 200, detail full."* | a verdict per key and relationship; save the whole JSON answer (`detail="full"`: `sap-verify` needs every check, not the summary) to a file on your machine, not in the repository | | |
| 6 | `validate_plan` → `amount_levels` | (same answer) | `VBAK.NETWR` over `VBAP` rows named, with the line rows per order counted | | |
| 7 | `sample_rows` | *"Show five rows of ADR6"* (or `KNA1`) | `SMTP_ADDR` (or `TELF1`, `STRAS`) shown as `***`, the reason naming the SAP pack | | |

## 3. From counts to a status

| # | Command (on your machine, in the repository) | Expected | Result | Date |
| --- | --- | --- | --- | --- |
| 8 | `fabric-backend sap-verify validation.json --where "SAP S/4HANA sandbox, demo data" --when YYYY-MM-DD` | a table: *verified* (held for every row with a value), *review* (orphans, or rows matching twice), *no evidence* (no values), *not checked* (listed only, or past max_items) | | |
| 9 | Read every *review* row | its condition explains the orphans (order-related billing, partner rows of other documents, empty references), or it does not: then the pack is wrong there, and the relationship needs a fix or a condition | | |
| 10 | `fabric-backend sap-verify validation.json --where "…" --when YYYY-MM-DD --write` | `verified: …` per relationship; `git diff krusgraph_sap_pack/packs/sap/` in the SAP pack's repository shows a `verified` entry with where, when and the number of rows | | |
| 11 | `python -m pytest -q tests/test_sap_pack.py` in the SAP pack's repository | green: the entries follow the format | | |

Commit the `verified` entries with a message that names the system as described in `where` and the date. A module's
`status` stays `documented` until the relationships that matter to it are verified; then change it to `verified` by
hand and say in `status_note` where and when.

## What a run does not show

- That a relationship means what the pack says: counts show that values match, not that the join answers a question.
- That it holds elsewhere: another release, another configuration or a customer's own conventions can differ. A
  `verified` entry says where and when, and nothing more.
- Anything about the `Z*`/`Y*` tables of the system; the pack does not describe them and never will.
