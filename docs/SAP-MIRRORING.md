# Mirrored databases and SAP mirrored through SAP Datasphere

Round n201 (11 November 2026). The Krusgraph item, the Fabric workload's item, works with data mirrored into Fabric:
a mirrored database (Azure SQL, SQL Server, Snowflake, open mirroring and the rest of Learn's list), SAP data mirrored
through SAP Datasphere among them, as well as a warehouse and a SQL database. Before n201 it read lakehouses only, and
the workload's detail page said "Compatible with: Lakehouse".

This page says what works, how it was tested, what was not tested, and the steps for a customer. Krusgraph holds no
SAP or Microsoft certification and has no partnership with or endorsement from either; it reads what Fabric has
mirrored, with the signed-in person's own Fabric permissions.

## What Microsoft Learn says (read 11 November 2026)

- [Microsoft Fabric mirrored databases from SAP](https://learn.microsoft.com/fabric/mirroring/sap) (ms.date 26 February
  2026): "Mirroring creates a mirrored database and a SQL analytics endpoint in your Fabric workspace. The mirrored
  database manages replication of data into OneLake and conversion to Parquet". The endpoint "provides a read-only
  analytical experience on top of the Delta tables created by the mirroring process". Via SAP Datasphere a replication
  flow "extracts data (initial snapshot and changed records) from your SAP source system and lands it in an Azure Data
  Lake Storage (ADLS) Gen2 container", and the mirroring engine "continuously merges the data with the mirrored
  database tables in OneLake". Sources: SAP S/4HANA, SAP ECC, SAP BW/4HANA, SAP BW and SAP Datasphere itself. "SAP
  Datasphere Premium Outbound Integration pricing applies when mirroring SAP data via SAP Datasphere."
- [Limitations](https://learn.microsoft.com/fabric/mirroring/sap-limitations) (26 February 2026): target settings
  Group Delta None and File Type Parquet; load type "Initial and Delta" or "Initial Only".
- [Tutorial: SAP via SAP Datasphere](https://learn.microsoft.com/fabric/mirroring/sap-datasphere-tutorial) (26 February
  2026): prerequisites are a Fabric capacity and "An SAP Datasphere environment with Premium Outbound Integration"; the
  mirrored database is "a read-only, continuously replicated copy of your SAP data in OneLake".
- [Get Mirrored Database](https://learn.microsoft.com/rest/api/fabric/mirroreddatabase/items/get-mirrored-database)
  (page updated 6 November 2026): `properties.oneLakeTablesPath`, "OneLake path to the mirrored database tables
  directory", `sqlEndpointProperties` (connection string, id, provisioning status) and `defaultSchema`.
- [How do I connect to OneLake?](https://learn.microsoft.com/fabric/onelake/onelake-access-api) (18 May 2026): items can
  be addressed by workspace and item GUIDs, and the ABFS form is `abfss://<workspace>@onelake.dfs.fabric.microsoft.com/<item>/<path>`.
- [Explore data in your mirrored database with notebooks](https://learn.microsoft.com/fabric/mirroring/explore-onelake-shortcut)
  (19 November 2024): the other documented route, a OneLake shortcut in a lakehouse to the mirrored tables.
- [Mirroring overview](https://learn.microsoft.com/fabric/mirroring/overview) (28 August 2026): database, metadata and
  open mirroring; the list of sources.

## What works

1. **Source.** The item's source picker offers lakehouses, warehouses, SQL databases and mirrored databases (the same
   item types `list_sources` lists). Review, Check against the rows and the plan read the item's SQL analytics endpoint,
   read-only, exactly as for a lakehouse; nothing is written to the source. The review says that the source is
   read-only and, for a mirrored database, what mirroring delivers.
2. **Target.** A mirrored database is read-only, so the silver notebook, the gold views and the pipeline (with its
   check notebook) write to a lakehouse the person picks under **Target lakehouse**: by default the first lakehouse of
   the same workspace by name, and the dry run says which one and that it is the default. A workspace with no
   lakehouse gets a plain refusal and nothing is written. The semantic model, the API for GraphQL, the ontology and the
   data agent read the mirrored tables, as they read a lakehouse's.
3. **How the silver notebook reads the mirror.** At the documented path: `oneLakeTablesPath` from Get Mirrored
   Database, in the ABFS form of the OneLake URI page, read by Spark in Fabric. No data is copied outside Fabric and no
   shortcut is created, so there is nothing extra to consent to. Learn does not document how the folders under
   `Tables` are laid out per schema, so the notebook reads `Tables/<schema>/<table>` when that folder holds a Delta log
   and `Tables/<table>` otherwise (**Unverified** against a real mirror).
4. **SAP.** When the tables are SAP's (two or more tables the SAP pack describes, such as VBAK, VBAP, KNA1, MARA, EKKO,
   EKPO), the review offers the SAP pack's keys (with the client column MANDT where the pack says so) and its links,
   each marked "from the SAP pack" with the pack's public source, beside the keys and links the name rules found. The
   person accepts or rejects each as any other item, and Check against the rows counts them. Nothing is guessed beyond
   the pack (`docs/SAP.md`; the SAP pack is part of the hosted Krusgraph service and is not in the open-source repository). The review also shows what mirroring delivers (Initial and
   Delta loads, Parquet, per Learn) and that SAP Datasphere Premium Outbound Integration is the customer's licence
   matter with SAP; Krusgraph needs no SAP licence and does not check one.
5. **The detail page.** Both workload packages (`Org.Krusgraph` and `Krusgraph.Modeler`) list Lakehouse,
   MirroredDatabase, Warehouse and SQLDatabase as compatible item types, and the detail page's text says "Works with
   data mirrored into Fabric". Learn shows `compatibleItemTypes` with Fabric item type names and gives no list of
   accepted values, so how Fabric renders the three new names is **Unverified** until the founder uploads the package.

## What landed the tables (round AM1, 30 November 2026)

`plan_backend` and the Model item's review and check carry `landing` when the names say how the tables arrived. It is
read from the source item's type and the table and column names only (`fabric_backend/landing.py`): no rows, no vendor
page, no call. It is a hint that is shown, not applied (`applied: false`); the plan's keys and links are the same
without it, and the pack the plan reads is still the one the engine picks.

One case is applied (round DV1, 9 December 2026): Dataverse tables landed by Link to Microsoft Fabric whose names are
ordinary words (`account`, `contact`). The engine itself reads that landing (rule `Link to Fabric landing`: `IsDelete`
and `SinkCreatedOn` or `SinkModifiedOn` on at least two of the matched tables and on at least half of them; see
`docs/PACKS.md`, step 6) and reads the dynamics365 pack; `landing` then says `applied: true`, the Dataverse shape is
marked applied, and the note says so. Every other landing stays a hint. Unit-tested on synthetic fixtures, not run on a
real Link to Fabric landing.

| Shape | Read from | Said as |
| --- | --- | --- |
| Mirrored database | the item type MirroredDatabase | "These look like mirrored SAP tables without MANDT" (with the system when the names show one) |
| SAP, with or without the client | the SAP pack's table names; MANDT, RCLNT or CLIENT per table, from the pack's key | "SAP tables with MANDT (the SAP client)" / "SAP tables without MANDT"; CDS views have no client by design and are said as CDS views |
| SAP Datasphere replication flow | its change columns `__operation_type`, `__sequence_number`, `__timestamp` (`docs/SAP-CDS.md`) | ", replicated by an SAP Datasphere replication flow"; a mirror without them may still have come through Datasphere, and the answer says it cannot tell |
| A content package's tables | business names over SAP field names the pack documents as keys (VBELN, KUNNR, MATNR), with a modelling word (dim, fact) | "tables a prepared content package made from SAP data"; without a modelling word it is ambiguous with renamed SAP extracts |
| Business Central | the dynamics365 pack's Business Central tables; `-<id>` names or `$Company` (bc2adls), `$` in the name (per-company SQL tables) | "Business Central tables exported with bc2adls" |
| Dataverse | the pack's Dataverse tables; the Link to Fabric system columns, or `_<name>_value` lookups | "Dataverse tables landed by Link to Microsoft Fabric" |

The answer also says which pack fits and whether the plan reads it, and which metadata file is optional: a CSN file for
SAP (for a mirrored database, chosen in the Model item, which has no Files area of its own), the Dataverse `$metadata`,
or open mirroring's `_metadata.json`. Shapes it cannot tell apart are listed under `ambiguous` and the sentence says
"Ambiguous": some tables with MANDT and some without, SAP and Dynamics 365 tables in one schema, the pack's own
ambiguous tables, and business names without a modelling word.

Unverified: every shape is tested on synthetic names only (`tests/fixtures/landing/shapes.json`, `tests/test_am1_landing.py`);
none has been read from a real mirror, Datasphere replication, content package, Business Central or Dataverse landing.
How a mirror lays out its Tables folder per schema stays unverified (item 3 above), and what a particular vendor's
content package creates is not documented here.

### The after-mirroring path in the Model item (round AM1, U-26)

The Model item's first screen has **After mirroring: choose a mirrored database** under Choose a source. It asks the
source picker for mirrored databases only (the picker's name for one is not documented, so the REST name and the
workload client's two candidates are passed; Unverified until tried in Fabric). Then:

1. **Mirrored database.** The schema is chosen as for any source; Find keys and links reads its SQL analytics endpoint.
2. **What landed the tables.** The review shows the engine's `landing` above the SAP fields ("These look like mirrored
   SAP tables without MANDT"), with the path's steps; it is shown, never applied.
3. **Pack by key columns.** The pack's keys and links are marked "from the SAP pack" with their sources, as in item 4
   above; the person accepts or rejects each.
4. **CSN file, optional.** The existing Choose a CSN file in the review; without one the pack's keys are used.
5. **Check, Dry run, Create**, as on every path. The dry run shows the landing and the steps beside its summary card,
   names the target lakehouse, and Create writes only there.

`tests/test_am1_after_mirroring.py` runs review, check, dry run and Create on n201's fake SAP-shaped mirror with and
without the client column; `afterMirroring.test.tsx` renders the button, the hint and the steps. Not run in Fabric.

## Other routes for SAP data into Fabric

- **Open mirroring.** Learn's open mirroring partner page lists SAP extraction tools that write change data into a
  mirrored database through open mirroring (for example dab Nexus, Simplement Roundhouse, SNP Glue, Theobald Xtract
  Universal, ASAPIO, AecorSoft). What they create is a mirrored database, so items 1 to 4 above cover it. This page
  names them only as routes a customer may use; Krusgraph has no relation to any of them.
- **The "SAP mirroring" workload in the Workload Hub.** The founder saw a workload of that name in Fabric's Workload
  Hub. Its public pages could not be identified from this session (the Fabric community site was not reachable and no
  Learn page names it), so what item it creates is **Unverified**. If it lands data as a mirrored database or as
  lakehouse tables, Krusgraph reads it today through items 1 to 4. If it creates its own item type with a SQL endpoint,
  reading it would need: the item type's REST route and a Get call that returns `sqlEndpointProperties` (as
  `deploy.ENDPOINT_ITEM_ROUTES` holds for the mirrored catalog types), its type name in the editor's picker and in
  `compatibleItemTypes`, and a OneLake path for the silver notebook. That is left out of this round.

## What was tested, and how

- `tests/test_n201_mirrored.py`: a fake mirrored database (Get Mirrored Database's answer as Learn's REST page shows it,
  and a SQL analytics endpoint on SQLite that refuses every write) with SAP-named tables built only from the SAP pack's
  public table and column names and made-up values (`sap_demo.tables()` plus EKKO, EKPO and LFA1); the review with the
  pack's keys with MANDT and its links, each marked "from the SAP pack" with a source URL; accepting and rejecting pack
  items; the check; the dry run that names the default target lakehouse; a chosen target, an unknown one and a
  workspace without a lakehouse; Create of the silver notebook on the target lakehouse; the notebook's setup run with
  stand-ins for Spark and `notebookutils`, which reads `Tables/dbo/VBAK` or `Tables/EKKO` under the mirror's OneLake
  path. A second fake mirror built from the mill sample (no SAP names) plans as a normal source.
- `tests/test_n201_manifest.py`: both packages build and validate with the new compatible item types, the film first,
  the attestation link, and refuse a slide Fabric would not show.
- `workload/Workload/app/items/ModelItem/sourceWords.test.ts`: the editor's words for sources, the target and the SAP
  marks.

## What was not tested

- **No SAP Datasphere was available to us.** Nothing here has run against SAP data mirrored through SAP Datasphere, or
  against any real SAP system. The SAP-named tables in the tests are synthetic.
- No mirrored database in Fabric has been read by the workload yet: not Azure SQL, not Snowflake, not open mirroring.
  The engine's read of a mirrored database's SQL analytics endpoint is the same code the MCP tools use (`list_sources`,
  `resolve_source`), which has not been run against a mirror either.
- The silver notebook has not run in Fabric against a mirror; the folder layout under `Tables` and Spark's read of a
  Delta table by its OneLake path (`delta.` followed by the path in backquotes) are Unverified there.
- The source picker's item type names for a mirrored database and a SQL database are not documented for the workload
  client; the editor asks for several candidates and takes the real type from the engine's answer (**Unverified** until
  tried in Fabric).

## Steps for a customer

1. Mirror the source into Fabric with Fabric's own tools. For SAP via SAP Datasphere, follow Learn's tutorial: a
   replication flow to ADLS Gen2 (Group Delta None, File Type Parquet, load type Initial and Delta or Initial Only), a
   lakehouse shortcut to the container, then New item → Mirrored SAP. SAP Datasphere with Premium Outbound
   Integration is needed; that licence is between you and SAP.
2. Wait until the mirrored database shows rows replicated and its SQL analytics endpoint lists the tables.
3. Make sure the workspace has a lakehouse for what Krusgraph builds (with Lakehouse schemas if you want the gold views).
4. + New item → Krusgraph → Choose a source → the mirrored database, and its schema (usually `dbo`).
5. Choose **Target lakehouse**, or leave the default (the first lakehouse of the workspace; the dry run names it).
6. Find keys and relationships. For SAP tables, the pack's keys and links are marked "from the SAP pack" with their
   source; accept or reject each, then Check against the rows.
7. Choose the outputs, read the dry run (it names the target lakehouse and how the mirror is read), then Create.

## Trying it without SAP

**Open mirroring with the synthetic SAP tables (round TB2).** `fabric-backend sap-demo mirror` writes the 17 tables of
the SAP demo (every value made up) in the open mirroring landing-zone format, `_metadata.json` with the SAP pack's
`keyColumns` and sequentially numbered data files, with one change file each for `KNA1` and `VBAK`; with
`--landing-zone <URL>` it shows what it would send to a mirrored database's landing zone, and only with `--upload`
sends it with your own OneLake token (it never overwrites or deletes a file). `fabric-backend sap-demo iceberg` writes
the same tables as Iceberg tables in a lakehouse through OneLake's Iceberg REST catalog (PyIceberg, installed by hand).
The steps, the expected counts and the known traps are in [LIVE-TEST-SAP.md](LIVE-TEST-SAP.md), parts 0c and 0d.
Neither has run in Fabric yet.

**Columns named `TABLE~FIELD` (round TB3).** Some SAP extractions write a column as table and field joined by a tilde
(`VBAK~VBELN`, `MAKT~MAKTX`; Theobald-style `PrefixedCode` names). Krusgraph reads such a column as its field only when the part before the tilde is the table's own
SAP name, without case and after the usual prefix or suffix (`VBAK~VBELN` in `VBAK`, `sap_vbak` or `P01_VBAK`): the
pack's keys and links, the name rules and the client column match on `VBELN`. Any other `X~Y` (`KNA1~NAME1` in `VBAK`)
is left as it is and reported (`prefixed_names` in `plan_backend` and `sap_pack_draft`). The source column is never
renamed; every query reads the original name, quoted. What Krusgraph builds gets a safe name: `VBELN`, or `VBAK_VBELN`
when the table also has a `VBELN` (a foreign `X~Y` becomes `X_Y`), so no `~` reaches a GraphQL field, a semantic model
column (its `sourceColumn` stays `VBAK~VBELN`), an ontology property, a view or gold view column, or a combined key
column the silver notebook writes. Tried on synthetic data only: `fabric-backend sap-demo mirror --tilde-names` and the
same 17 tables in SQLite and on a local Spark give the same keys, links and counts as plain names
(`tests/test_tb3_tilde_names.py`); not run against an SAP extraction or in Fabric.

An Azure SQL mirror of the mill sample (`docs/SAMPLE-MILL.md`, sixteen synthetic tables) needs no SAP: load the mill
tables into an Azure SQL Database, mirror it into Fabric (Learn: Tutorial: Azure SQL Database), add a lakehouse to the
same workspace, and run the steps above from step 4. The review plans it like any other source, with no SAP pack.
