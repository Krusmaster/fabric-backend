# Several schemas and several lakehouses in the workload editor: the plan (ML1, 1 December 2026)

Status: round MLA is built (2 December 2026; see "What MLA built" under round MLA). Round MLB1 is built, the dry run only (2 December 2026; see "What MLB1 built" under round MLB). Round MLC is built up to the dry run (2 December 2026; see "What MLC built" under round MLC), and round MLC2 builds its shared customer on Create (2 December 2026; see "What MLC2 built"). Round MLB2 is built: the shortcuts are created on Create, then planned as one (10 December 2026; see "What MLB2 built" under round MLB); it needs `OneLake.ReadWrite.All` granted to the workload app and has not been run in Fabric. Round MLF reads each shortcut back in Verify what was built and lists them on the Data product page (11 December 2026; see "What MLF built" under round MLB); not run in Fabric. Round MLD is built: links between the schemas of one plan, found by name and key (X2), counted on the rows (X3) and built once accepted (11 December 2026; see "Round MLD"); not run in Fabric. Round MLE is built: the weaker name shapes across schemas (X4), counted the same way with a higher bar (11 December 2026; see "Round MLE" at the end); not run in Fabric. Decided on 1 December 2026: the workload editor gets several schemas and
several lakehouses in one Model item. This page splits the work into rounds, each one PR (round B is two).

This page reads the code on `main` at `aa59eb59`. It builds on `MULTI-LAKEHOUSE.md` (layouts (a)-(c), gaps G1-G8),
`COMBINE-SOURCES.md` (match rules M0-M2 and C1, the product lakehouse) and `../MULTI-SOURCE.md` (rules X0-X3 across items).

## Where we are

The table is the state of 1 December 2026, before the rounds below. MLB and MLC have since changed each "No" in the editor's
column; the status at the top says what is built.

| Part | Chat (start card, MCP tools) | Workload editor |
|---|---|---|
| Several schemas of one lakehouse | **Works** (SM5): `schema="sap+crm"`, tables keyed `sap.KNA1`, one connection, join checks across schemas | **Works** (MLA): `SchemaChoice` (`ModelItemViews.tsx`) is checkboxes; the ticked schemas are one plan |
| Several lakehouses in one product | Partial: plans each lakehouse alone, or a product lakehouse (rule L2) whose schemas are the sources | **No.** The source picker returns one item (`callDatahubOpen` reads `selectedDatahubItem[0]`) |
| Schema shortcuts as a build step (G5) | No | No |
| Match keys across sources (G6) | **Works in part** (SM7, ON1, ON2): M0-M2 counted, one tap to accept, shared gold and ontology | No |

What already helps the editor:

- The API takes `schema` as text and passes it to the engine unchanged (`workload_api._source`, at most 128
  characters). `"sap+crm"` already reaches `multi_schema.read`.
- The review file (`review.py`) already names tables `schema.table` for a combined plan.
- `combine.count` and `combine.card_line` give the match counts and the 25-word line.
- The Fabric picker can select several items: `DatahubSelectorDialogConfig.multiSelectionEnabled` (used as `false`
  today in `controller/DataHubController.ts`).

Workaround until round B: shortcuts into one lakehouse by hand (G5), then round A over its schemas. Cross-source
matching (G6) and three-part T-SQL (G8) are as in MULTI-LAKEHOUSE.md.

## The rounds

| Round | What | Effort | Depends on | Done when |
|---|---|---|---|---|
| **MLA** | Several schemas of one lakehouse in the editor | M (one PR, about 2-3 days) | SC1 merged | Editor test: tick `sap` and `crm` on the fixture's `sales_product_lh`, Find keys, Check shows `sap.KNA1` and `crm.Account`, dry run names both; an item saved with `schema: "dbo"` opens and plans as before |
| **MLB1** | Several lakehouses: the picker, the product lakehouse, shortcuts in the dry run | M (about 2-3 days) | MLA | On the fixture, layout (b): pick `sap_lh` and `crm_lh`, the dry run lists 2 schema shortcuts into the product lakehouse and writes nothing |
| **MLB2** | Shortcuts created on Create, then the plan as in MLA | M (about 2 days) | MLB1, the `OneLake.ReadWrite.All` permission | A fake Fabric records exactly 2 shortcut POSTs with conflict policy `Abort`, no DELETE, then a plan over `sap+crm` on the product lakehouse |
| **MLC** | Match keys across sources by rules, with counted overlap, in the editor | M (about 2-3 days) | MLA (MLB for (b)) | On the fixture, Check shows SM7's match line; one shared `dim_customer` only after Accept and only when the overlap holds |
| **MLD** | Links between schemas by name and key (X2), counted on the rows (X3), in the editor and the MCP tools | M (one PR) | MLA, MLC's cards | On a fixture with a ground truth, every true link across schemas offered for Accept, no planted false one; only accepted links built |
| **MLE** | Links between schemas by a weaker name (X4: the R3, R4 and R5 shapes), counted, same surfaces as MLD | M (one PR) | MLD | MLD's two misses by design offered, no planted look-alike offered, precision and recall before and after |

Order: MLA first, after SC1 (SC1 edits the same editor files now). MLC can go before MLB: it needs only MLA on a
lakehouse that already has the sources as schemas (layout (c)).

Every round:
- keeps `tests/test_wb15_click_through.py` and the editor's ≤ 4 clicks to a dry run (SM3) on the one-lakehouse demo;
- follows `PRINCIPLES.md`: at most 25 words per step besides buttons, no step scrolls at 390 x 800;
- writes nothing in Fabric without a dry run and a second tap; deletes nothing;
- uses the synthetic fixture `tests/fixtures/multi_lakehouse.py`; no customer data.

---

## Round MLA: several schemas of one lakehouse

### UI, in the five steps

1. **Your data.** `SchemaChoice` shows checkboxes instead of radios.
   - The preselection is today's rule (`preselect`): the only schema with tables is ticked. Nothing else is ticked for
     you.
   - Krusgraph's own schemas (`*_silver`, `*_gold`, `krusgraph_*`) stay last and marked, as today. Ticking one together
     with a source schema shows one line: "silver is Krusgraph output; plan it with its source?"
   - Under the list, one line: "2 schemas, 38 tables, one plan."
   - Find keys is disabled with nothing ticked. At most 10 schemas (the same cap as round B's shortcuts).
   - A typed schema (the field shown when the list cannot be read) takes `sap+crm` as today.
2. **Check.** The map and the row check as today; table names are `schema.table`. The map groups tables by schema.
3. **Decide.** As today. A relationship across schemas is never proposed by name (SM5). One the person adds is counted
   on the rows on the one connection, and stays "Waiting for you" until the count passes. A failed or uncounted link
   across schemas is never built.
4. **Dry run.** Every output names its tables `schema.table`. Item names use the schemas joined by `_`
   (`silver_sap_crm`, `pipeline_sap_crm`), never `+`.
5. **Create.** As today. The plan mark (`plan_mark`) records `sap+crm`.

### Item definition and migration

- `source.json` keeps `schema: string` and gains `schemas?: string[]`.
- On save: `schemas` is the ticked list in the order shown; `schema` is `schemas.join("+")`. An older editor that
  reads the item sees `schema: "sap+crm"` and sends it unchanged, which the API already plans.
- On load (`migrate` in `ModelItemDefinition.ts`): when `schemas` is missing, it is `parts(schema || "dbo")`. When both
  are there and differ, `schemas` wins and `schema` is rewritten. Empty or invalid names are dropped; an empty list
  becomes `["dbo"]`, as today's default.
- `DEFINITION_VERSION` stays 1: the field is optional and the old field keeps its meaning.
- The cached schema list (`item.cache.schemas`) is unchanged.

### API and engine

- `workload_api._source`: `schema` up to 1 024 characters; each part checked against the schema-name pattern (letters,
  digits, `_`; Learn's rule for lakehouse schemas); at most 10 parts; repeats dropped (`multi_schema.parts`).
- A name rule `multi_schema.slug("sap+crm") == "sap_crm"`, used by `workload_api._names` and by every
  `f"silver_{schema}"` default in `server.py` (the chat has the same gap).
- `_exact` and `_schema_used` (n175, the schema as the metadata spells it) per part.
- The generators over a combined plan **without** a match: silver, gold, model, agent and GraphQL are first run on the
  fixture's layout (c) and every place where `sap.KNA1` leaks into a name is fixed. Two tables of the same name in two
  schemas (`sap.Customer`, `crm.Customer`) get distinct names in silver and in the model (`sap_Customer`,
  `crm_Customer`). This is the largest part of MLA; nothing in ML1 measured it.
- No new endpoint.

### Tests

- `ModelItemDefinition.test.ts`: an item saved as `{schema: "dbo"}`, as `{schema: "sap"}` and as `{schema: "sap+crm"}`
  loads with `schemas` `["dbo"]`, `["sap"]`, `["sap","crm"]`, and saves back the same `schema` string.
- A new `mlaSchemas.test.tsx`: checkboxes, the preselection, the one-line count, Find keys disabled with none ticked,
  the request body's `schema` is `"sap+crm"`, at most 10.
- A new `tests/test_mla_workload_schemas.py`: `review` and `check` through `workload_api` on the fixture's
  `sales_product_lh` with `sap+crm`; tables `schema.table`; a person-added cross-schema link counted in one query and
  not built until it passes; the dry run's item names have no `+`; two same-named tables get distinct silver and model
  names; a single-schema request answers exactly as before (golden).
- The click-through and the editor's ≤ 4 clicks stay green.

### What MLA built (2 December 2026)

As planned, with these differences:

- `schemas` is written only for two or more schemas. An item with one schema is saved exactly as before MLA (`schema`
  alone), and `schemasOf` reads the list from `schema`; the definition tests check `schemasOf` for `dbo`, `sap` and
  `sap+crm`. This keeps every single-schema item and test byte for byte as it was.
- The generators get the combined plan with its tables named `<schema>_<table>` (`multi_schema.flatten`, in
  `server._source_inputs`) for every table, not only for two tables of the same name: the name then depends only on the
  schema and the table, so it stays the same when a table or a schema is added. `unflat` reads the source table back
  (`Dialect.table`, the silver notebook's `SOURCE_NAMES`, the model's and the ontology's `schemaName`); a plan whose names
  would collide or not read back (schemas `a` and `a_b`) is refused rather than guessed. The dry run's silver steps name
  the source table `sap.KNA1` beside the silver table `silver.sap_KNA1`.
- The name rules (R1-R4, R3), R5 and R6 link only inside one schema; before, two schemas with a `Customer` each made
  `Orders.CustomerId` an open question naming both.
- A link across schemas a person adds waits in Decide until its count passes (`review.needs_decision`) and is left out of
  a build until then (`workload_api.apply_review`).
- The map gives each table its schema and lists them schema by schema; the editor's map has no separate group headings.
- Not done: the notebooks' headings and the pipeline's description still name the source as `lakehouse.sap+crm` (text
  only; no item name holds `+`). Nothing was run in Fabric: the generated notebooks over a combined plan are tested as
  text on the fixtures, not run on Spark.

### Out of scope

Several lakehouses (MLB); matching across schemas (MLC); a combined model with shared dimensions (MLC, SM7);
warehouses and SQL databases with several schemas (the same code may work; not tested here).

### Fabric facts it depends on

- Lakehouse schema names "can only contain letters, numbers, and underscores (_)". Source: *What are lakehouse
  schemas?*, ms.date 2026-02-24, https://learn.microsoft.com/fabric/data-engineering/lakehouse-schemas
- A schema-enabled lakehouse's SQL analytics endpoint lists every schema; one connection reads them with two-part
  names (already relied on by SM5). Cross-database three-part names work only "in the current active workspace".
  Source: *Query the Warehouse or SQL analytics endpoint*, ms.date 2026-01-06,
  https://learn.microsoft.com/fabric/data-warehouse/query-warehouse

---

## Round MLB: several lakehouses (MLB1 dry run, MLB2 create)

The idea (COMBINE-SOURCES.md section 1): the sources become schemas of **one product lakehouse** through schema
shortcuts. After that, everything is round MLA on one item.

```
sales_product_lh (schema-enabled)
  sap  -> schema shortcut to sap_lh / Tables/sap_silver   (another workspace is fine)
  crm  -> schema shortcut to crm_lh / Tables/crm_silver
```

### UI, in the five steps

1. **Your data.**
   - Under the chosen lakehouse: **Add a lakehouse**. It opens the Fabric picker with `multiSelectionEnabled: true`
     and workspace navigation on, so any workspace the person can read is offered.
   - Each lakehouse is one row with its schemas as MLA's checkboxes, and Remove.
   - With two or more lakehouses, one line names where they meet: "Combined in sales_product_lh · Change".
     - The suggestion: a schema-enabled lakehouse named as a product (rule L2) in the item's workspace.
     - Otherwise "a new lakehouse, `<item>_product`, made on Create".
     - Change opens the picker for one lakehouse. One that is not schema-enabled is refused in one line: "Fabric cannot
       add schemas to this lakehouse. Choose another or a new one."
   - Each ticked source schema gets a schema name in the product lakehouse: the source schema's name, or
     `<lakehouse>_<schema>` when two would clash. Letters, digits and `_` only.
2. **Check.** Before Create the shortcuts do not exist, so the plan is read per lakehouse and combined under the
   product's schema names (`sap.KNA1`, `crm.Account`). Keys and links inside one source are counted on that source's
   own connection. Links across sources are not counted yet: one line says "Links between sources are counted after
   the shortcuts are made."
3. **Decide.** As in MLA, inside each source.
4. **Dry run.** Shortcuts come first, one line each, then the outputs:
   - "2 schema shortcuts in sales_product_lh: sap → sap_lh.sap_silver, crm → crm_lh.crm_silver. Nothing copied."
   - A new product lakehouse, when one is made: "New lakehouse sales_product_lh, with schemas."
   - One line on identity, when a semantic model is ticked: "The model reads the shortcuts as its owner."
5. **Create.** In order: the product lakehouse (if new), the shortcuts, a wait until the SQL analytics endpoint lists
   the new schemas, a plan over `sap+crm` on the product lakehouse, then the outputs as in MLA. When that plan's
   fingerprint differs from the one Decided on, Create stops before the outputs and goes back to Check.

### Item definition

- `source.json` gains `sources?: {workspaceId, itemId, displayName, schemas: string[], as: string[]}[]` (one entry per
  lakehouse; `as` is the schema name each gets in the product) and `product?: {workspaceId, itemId?, displayName,
  create?: true}`.
- The existing fields then describe the product lakehouse: `itemId` is the product's, `schemas` is the `as` names.
  An item with one source has neither new field and reads as today.
- `outputs.json` records each shortcut created as a `created` entry of type `Shortcut` (path and name, never a token),
  so the data product page lists it and Retire leaves it alone (no delete in this round).

### API and engine

- **MLB1.** A new `POST /shortcuts/plan` (read-only):
  - reads each source (`GET` lakehouse: `properties.defaultSchema` present means schema-enabled; the schemas from its
    SQL endpoint, as `run_schemas`);
  - reads the product lakehouse and its existing shortcuts (`GET .../items/{id}/shortcuts`);
  - answers the list of shortcuts to create, the ones already there with the same target (reused), and the clashes.
    An existing shortcut or schema of the same name with another target is a clash: the dry run names it and Create is
    off. Nothing is overwritten.
- The combined plan before Create: `multi_schema.read` gets a sibling that reads N connections and combines them under
  the `as` names (`multi_schema.combine` already re-keys).
- **MLB2.** Create, only with `dry_run=false` and the dry run's confirm code:
  - a new product lakehouse with `creationPayload.enableSchemas: true` when the person ticked one;
  - one `POST /v1/workspaces/{ws}/items/{product}/shortcuts` per schema, body
    `{path: "Tables", name: "<as>", target: {oneLake: {workspaceId, itemId, path: "Tables/<schema>"}}}`, with
    `shortcutConflictPolicy=Abort` (never `CreateOrOverwrite`, `OverwriteOnly` or `GenerateUniqueName`);
  - a wait, with the editor's wait line, until the SQL endpoint lists the schemas (Learn: up to a minute for the Table
    API); then MLA's plan.
- No DELETE, ever. A failed shortcut leaves the others; the answer lists what exists.
- The delegated permission `OneLake.ReadWrite.All` is added to the workload's Entra app and to the permission table in
  `WORKLOAD-DEV.md`. Without it, Create answers `kind: consent` and the dry run still works.
- A `verify_build` line: each shortcut read back (`GET .../shortcuts/{path}/{name}`) and compared with the dry run.

### Tests

- MLB1, `tests/test_mlb_shortcut_plan.py` on the fixture: layout (b) proposes exactly 2 shortcuts, names, paths and
  targets; a non-schema product lakehouse is refused; a clash (same name, other target) turns Create off; an existing
  identical shortcut is reused; at most 10; a source in another workspace is allowed; no POST, PATCH, PUT or DELETE.
- MLB2, `tests/test_mlb_shortcut_create.py` with the recording fake Fabric: exact bodies, `Abort` on every call, no
  DELETE; a 409 on the second shortcut keeps the first and says so; missing scope gives `kind: consent`; after the
  wait, the plan is `sap+crm` on the product.
- Editor: `mlbLakehouses.test.tsx`: Add a lakehouse with two picked, Remove, the product line and Change, the refusal
  line, the dry run's shortcut lines within 25 words each.
- Definition: an item with `sources` and `product` round-trips; an item without them is unchanged.

### What MLB1 built (2 December 2026)

The dry run only; no shortcut is created. As planned, with these differences:

- **Shortcut names.** The stable rule `<lakehouse>_<schema>` (`sap_lh_sap_silver`), as MLA's `flat`: the name depends
  only on the lakehouse and the schema, so it does not change when a lakehouse is added. The plan's "the source
  schema's name, or `<lakehouse>_<schema>` when two would clash" would rename a schema when a second source arrives.
  Two names that would collide (case aside, `a` + `b_c` and `A_b` + `c`), or a name the product already uses for
  another target or a schema of its own, are a clash: named in the dry run, never renamed, and Create is off. A
  shortcut already in the product with the same target is reused under its own name (on the fixture, the simulated
  `sap` and `crm`, so the schema stays `sap+crm`).
- **Check before Create is not built.** MLA's multi-schema path reads every schema on one SQL connection to one item;
  before the shortcuts exist the lakehouses are separate items, and three-part names (G8) only reach the current
  workspace. So the dry run lists the shortcuts and says plainly that keys and links are found once the shortcuts
  exist; Find keys waits while several lakehouses are chosen. Reading each lakehouse on its own connection and
  combining under the shortcut names (the plan's step 2) is left for MLB2.
- **The API.** `POST /workload/v1/shortcuts/plan` (`workload_api.run_shortcuts_plan`, the rules in
  `fabric_backend/shortcut_plan.py`) reads each lakehouse with `GET` (schemas enabled from
  `properties.defaultSchema`, its schemas from the SQL endpoint), the product's shortcuts with
  `GET .../items/{id}/shortcuts`, and, when no product is chosen, the item's workspace's items for rule L2's suggestion
  (one lakehouse named as a product). `product: "new"` asks for a new one; `<item>_product` is then proposed. The
  answer holds the shortcuts with their target `{oneLake: {workspaceId, itemId, path: "Tables/<schema>"}}`, the
  refusals, the clashes, the scope (`OneLake.ReadWrite.All`, read from the token's `scp`; missing today), conflict
  policy `Abort`, `deletes: 0`, `create.ready: false` with why, and the editor's lines (each at most 25 words).
  `/schemas` with `with_kind: true` also says whether a lakehouse has schemas; without it, it answers as before.
- **The editor.** Add a lakehouse (`callDatahubOpenMany`: `multiSelectionEnabled` and `workspaceNavigationEnabled`),
  a row per added lakehouse with MLA's checkboxes (its only schema with tables ticked) and Remove; a lakehouse without
  schemas shows "No schemas: Fabric documents no schema shortcut from a lakehouse without schemas. Choose one with
  schemas." With two or more: the count line, "Combined in ..." with Change and Use a new lakehouse, and Dry run the
  shortcuts with the engine's lines (`LakehousesView.tsx`, `lakehouseWords.ts`). Add a lakehouse is shown only for a
  lakehouse source.
- **The definition.** `sources` lists every lakehouse, the first the source's own (written again from `itemId` and
  `schemas` on save), and `product` is `{workspaceId, itemId, displayName}` or `{..., create: true}`. Until MLB2 the
  existing fields still describe the first lakehouse, not the product. `as` is not stored: the dry run gives the names
  by the stable rule each time. An item with one lakehouse has neither field and is saved byte for byte as before.
- **Tests.** `tests/test_mlb_shortcut_plan.py` (layout (b): 2 shortcuts, names, paths and targets; reuse; clash;
  colliding names; a source and a product without schemas; a new product; another workspace; at most 10; every
  `requests` entry point fails on anything but GET) and `mlbLakehouses.test.tsx`.
- Not done: the new product's name is not checked against the workspace's item names (Create, MLB2, does that);
  nothing was run in Fabric.

### What MLB2 built (10 December 2026)

As planned, with these differences:

- **The route.** `POST /workload/v1/shortcuts/create` (`workload_api.run_shortcuts_create`) takes MLB1's request with
  `dry_run` (true by default) and `confirm`. It always reads everything again as the dry run does
  (`run_shortcuts_plan`); the dry run now answers `confirm` (`shortcut_plan.confirm_code`, over the product and the
  exact bodies) when Create can go ahead, and `create.ready` is true then. Create refuses, writing nothing, without
  `OneLake.ReadWrite.All` on the token's `scp` (`kind: consent`, the scope and the Entra steps), with another confirm
  code, or while the dry run names a clash, a refused lakehouse, more than 10 or a product without schemas.
- **The calls.** A new product first (`POST .../lakehouses`, `creationPayload.enableSchemas: true`), then one
  `POST .../items/{product}/shortcuts?shortcutConflictPolicy=Abort` per shortcut to make (`shortcut_plan.create_body`);
  reused shortcuts get no call. A failed one stops the rest: those made stay, the answer names them and what was not
  sent; nothing is deleted. A 403 that names a scope is answered as `consent` too (when the token's scopes cannot be
  read). The wait polls the SQL endpoint's schemas every 5 seconds for up to 90; when they are not listed by then the
  shortcuts stay and the answer says to choose Find keys in a minute. Then `server._plan` over `a+b` on the product.
- **The new product's name** is checked against the workspace's items in the dry run: a lakehouse of that name is used
  as the product (an earlier Create may have made it), another item of that name turns Create off.
- **Check before Create is still not built** (MLB1's reason holds: the lakehouses are separate items until the shortcuts
  exist). So the editor's order is: dry run the shortcuts, **Create the shortcuts**, then the item reads the product
  lakehouse with the shortcuts' schemas and Find keys runs at once; Check, Decide, the dry run and Create of the outputs
  follow as in MLA. The plan's fingerprint check of step 5 is therefore not needed: Decide happens on the product.
- **The definition.** After the shortcuts exist, `source.json` describes the product (`itemId`, `schema` `a+b`,
  `schemas`) and `sources` and `product` go: keeping them would make the editor treat the product as the first of
  several lakehouses again. Each shortcut is kept in `outputs.json`'s new optional `shortcuts` (type `Shortcut`, path,
  name, target; never a token), not in `created`: a shortcut is not an output, and an entry in `created` would change
  how the item opens and what Create sends. Retire never deletes one either way.
- **The permission.** `OneLake.ReadWrite.All` (Power BI Service, delegated) is in `WORKLOAD-DEV.md`'s table (step 7.1);
  the editor's sign-in takes `.default`, so no code or manifest change asks for it: an administrator adds it to the
  workload's Entra app and consents.
- **Tests.** `tests/test_mlb_shortcut_create.py` with a recording fake Fabric on the fixture: the dry run writes
  nothing; exactly 2 shortcut POSTs with these bodies, `Abort` on each, no DELETE, PUT or PATCH; a new product made
  first; the name check; a 409 on the second keeps the first; consent without the scope (and from a 403); a clash keeps
  Create off; a second Create reuses and sends nothing; the wait; then the plan over
  `sap_lh_sap_silver+crm_lh_crm_silver` on `sales_product_lh` (38 tables, 17 and 21), and the review route over the same.
  `mlb2ShortcutCreate.test.tsx`: the confirm code sent back, the item then reading the product and Find keys on it,
  the consent with its steps, Create off with its reasons, the definition.
- Not done: the `verify_build` line that reads each shortcut back; the Data product page does not list the shortcuts;
  nothing was run in Fabric (the 10-per-path cap, the minute's wait and a shortcut across workspaces wait for SM8).
  Round MLF built the first two (below).

### What MLF built (11 December 2026)

MLB2's two leftovers. Not run in Fabric.

- **The readback.** The editor's Verify what was built sends outputs.json's `shortcuts` with `created`
  (`verifyBuilt.verifyBody`); `POST /workload/v1/verify` checks them (`workload_api.verify_shortcuts_request`: the
  record's fields only, ids that fit in a URL, a schema name by `shortcut_plan.NAME`, at most 50) and reads each with
  one `GET /v1/workspaces/{ws}/items/{product}/shortcuts/{path}/{name}` (OneLake Shortcuts - Get Shortcut;
  `workload_api.read_shortcuts_back`). Never a POST, PUT, PATCH or DELETE. The comparison is
  `verify_build.compare_shortcut` and `shortcut_line`, by rules: the expected side is the record, which Create wrote from
  the dry run's own body (`shortcut_plan.create_body`), so it is what the dry run promised. Present with the same
  workspace, item and path (ids and paths without regard to case or outer slashes) is **verified**; a 404 is
  **differs**, "missing"; present with another workspace, item, path or a target that is not OneLake is **differs**, one
  difference per field; any other failure (403, the network, an answer that cannot be read) is **not checked**, with
  the reason (a 403 names `OneLake.Read.All` or `OneLake.ReadWrite.All`). The shortcuts' lines come first, then the
  items' lines; a Krusgraph item that has made shortcuts and built nothing else can be verified too (the button counts
  both).
- **The Data product page** has a section *Shortcuts it reads*, shown only when there are shortcuts: one row per
  shortcut, the source as workspace / lakehouse / schema → the schema in the product lakehouse, with no button and no
  checkbox (Retire never touches one). Create the shortcuts now keeps the source's names in each record (`source`:
  workspace, lakehouse, schema); a record from before shows the ids instead.
- **Tests.** `tests/test_mlf_shortcut_readback.py`: the three outcomes and not checked, field by field, the names, one
  GET per shortcut to its own path and every write refused, the request's checks, the route with only shortcuts and
  beside built items, and end to end with MLB2's recording fake Fabric (what Create posted reads back as verified; one
  removed by hand reads back as missing). `mlfShortcutReadback.test.tsx`: the names kept, the rows (names, or ids for
  an older record), the page section without a control, the verify body, the line shown.
- Not done: the hosted MCP tool `verify_build` has no shortcut records to read (Create the shortcuts is in the workload
  only), so the readback is the editor's; nothing was run in Fabric.

### Out of scope

Warehouses, SQL databases and mirrored databases as sources (schema shortcuts are for lakehouse schemas and folders);
non-schema source lakehouses (see the limits below); external shortcuts (ADLS, S3); cross-tenant shortcuts; deleting or
moving shortcuts; Direct Lake on OneLake (G7); three-part T-SQL checks without shortcuts (G8); links across sources
(MLC).

### Fabric facts it depends on

Verified on 1 December 2026 in the source of Microsoft Learn (`MicrosoftDocs/fabric-docs` at `10d75f320`) and in the
REST API specification (`microsoft/fabric-rest-api-specs` at `bc8ae82`). learn.microsoft.com itself could not be
reached from the round's sandbox; the links below are the published pages of the same files.

- Schema shortcuts "can only be created in schema-enabled lakehouses". Shortcuts in **Tables** "can link to either a
  single table or a schema". A shortcut can point "across items in different workspaces". Deleting a shortcut leaves the
  target unchanged. Source: *Unify data sources with OneLake shortcuts*, ms.date 2026-11-05,
  https://learn.microsoft.com/fabric/onelake/onelake-shortcuts
- Limits on the same page: "A single OneLake path supports up to 10 shortcuts"; names "can't contain "%" or "+""; no
  non-Latin characters; "It might take up to a minute for the Table API to recognize new shortcuts".
- Identity: OneLake uses the calling user's identity, except "Direct Lake over SQL or T-SQL engines in Delegated
  identity mode", where "the calling item's owner's identity is passed". Same page.
- A schema shortcut "creates a new schema in your lakehouse that references Delta tables from another lakehouse".
  Lakehouses made through REST have schemas only with `"enableSchemas": true`. "Migration tools that convert a
  non-schema lakehouse to a schema-enabled lakehouse ... aren't yet available." A schema-enabled lakehouse "can't
  currently be shared directly through workspace-level sharing". Source: *What are lakehouse schemas?*, ms.date
  2026-02-24, https://learn.microsoft.com/fabric/data-engineering/lakehouse-schemas
- In **Tables**, "Shortcuts must be created at the top level (no subdirectories)"; a schema shortcut is "a shortcut to
  a folder containing multiple Delta tables". Source: *Shortcuts in a lakehouse*, ms.date 2026-02-24,
  https://learn.microsoft.com/fabric/data-engineering/lakehouse-shortcuts
- Permissions: Create needs "Item Write permission or OneLake security ReadWrite" on the shortcut path and "OneLake
  security Read" (item ReadAll where OneLake security is not supported) on the target. Source: *Secure and manage
  OneLake shortcuts*, ms.date 2026-07-31, https://learn.microsoft.com/fabric/onelake/onelake-shortcut-security
- The API: `POST /v1/workspaces/{workspaceId}/items/{itemId}/shortcuts`, body `path` ("including either "Files" or
  "Tables""), `name`, `target.oneLake {workspaceId, itemId, path}`; `shortcutConflictPolicy` `Abort` (the default),
  `GenerateUniqueName`, `CreateOrOverwrite`, `OverwriteOnly`; delegated scope `OneLake.ReadWrite.All`; the caller needs
  read and write on the item; 200 calls a minute. Source: *OneLake Shortcuts - Create Shortcut*,
  https://learn.microsoft.com/rest/api/fabric/core/onelake-shortcuts/create-shortcut
- A lakehouse's `properties.defaultSchema` "is returned only for schema enabled lakehouse"; `creationPayload.enableSchemas`
  "Only 'true' is allowed". Source: the Lakehouse REST API (`lakehouse/definitions.json` in the
  specification), *Items - Create Lakehouse*, https://learn.microsoft.com/rest/api/fabric/lakehouse/items/create-lakehouse
- Direct Lake on SQL uses "a single Fabric data source"; Direct Lake on OneLake "one or more". Source: *Direct Lake
  overview*, ms.date 2026-09-02, https://learn.microsoft.com/fabric/fundamentals/direct-lake-overview

### Limits found, and what they mean for MLB

| Limit | Effect | Blocks MLB? |
|---|---|---|
| A non-schema lakehouse cannot be converted | The product lakehouse must be schema-enabled; otherwise Create makes a new one | No: a new lakehouse is a dry-run line and one more create |
| A schema shortcut to a **non-schema source** lakehouse's `Tables` folder is not documented | Such a source cannot be offered until tried | **Yes, for those sources.** MLB offers schema-enabled sources only; SM8 tries the other in the demo tenant |
| 10 shortcuts per OneLake path | At most 10 sources per product (the path is `Tables`) | No: the cap is in the UI. Read as a per-path cap; to confirm in SM8 |
| Up to a minute before new shortcuts are seen | Create waits before the plan | No |
| `OneLake.ReadWrite.All` not in the workload's permissions today | Create answers `consent` until an admin grants it | **Yes, for MLB2**, until granted |
| Direct Lake on SQL reads shortcuts as the model's owner | The viewer's own OneLake permissions do not apply | No; the dry run says it |
| A schema-enabled lakehouse cannot be shared at workspace level | A source reached only through item sharing may not be offered | No; such a source is not listed |

---

## Round MLC: match keys across sources, with counted overlap

The rules exist (`combine.py`, SM7, ON1, ON2). MLC brings them into the editor, on a plan of several schemas (MLA)
or after MLB's shortcuts.

### UI, in the five steps

1. **Your data.** Nothing new.
2. **Check.** One line per concept that has a candidate (customer, product), SM7's `card_line`:
   "SAP has 4 customers, the CRM 5 accounts. 4 accounts match on SAP_Customer_No__c after normalising. 1 only in SAP,
   1 only in the CRM." Ambiguous rows are counted apart (ON1's `match_line`). At most 4 candidates per concept are
   counted (`MAX_CANDIDATES`); the rest are named "not counted".
3. **Decide.** One card per proposed match: the rule, the column on each side, the counts. **Accept the match** /
   **Keep them apart**. Accept is only offered when the overlap holds: at least 95 % of the filled values found
   (`HOLDS`); an M2 match also needs at least 50 distinct values before it counts as strong (`M2_DISTINCT`). A match
   that does not hold is shown with its counts and "Keep them apart" only.
4. **Dry run.** With a match accepted: the shared gold (`xref_customer`, `dim_customer`, re-keyed facts), the shared
   ontology, one line "1 shared Customer from 2 sources; facts are not joined to each other". Without: each source
   apart, as in MLA.
5. **Create.** The ON2 path: the pipeline with the shared gold notebook, run once, then the ontology, then
   `verify_build`.

### Item definition, API and engine

- The decision is stored in `review.json` as items of type `match` (id `match:<concept>:<rule>`, the columns, the
  counts, `review: accepted | rejected`), written by `review.py`, so the chat and the editor read the same file. The
  chat's flow state keeps its own copy (SM7) and is not changed.
- `workload_api.check_request` runs `combine.count` per concept on the same connection when the schema has several
  parts; the counting queries count towards `max_items`.
- `run_build` passes the accepted matches to `create_pipeline`, `create_ontology` and `verify_build` the way the chat's
  flow state does now.
- No row values in any answer: counts only.

### Tests

- `tests/test_mlc_workload_match.py` on the fixture (layout (b) through `sales_product_lh`) and on the SAP + Dynamics
  pair (`tests/fixtures/sap_dynamics.py`): the check answer's counts equal `combine.count`'s; Accept writes a `match`
  item; a match below 95 % is never offered for Accept; with no accepted match the dry run has no shared entity; with
  one, the dry run equals ON2's; ambiguous rows stay apart.
- Editor: `mlcMatch.test.tsx`: the Check line within 25 words, Accept / Keep them apart, the decision saved and
  reloaded.

### What MLC built (2 December 2026)

The founder asked on 2 December for an example with Microsoft Dynamics, Salesforce and Infor M3 or an Oracle ERP. Built,
with these differences from the plan above; the dataset, the rules and the measured result are in
[../MULTI-SYSTEM-DEMO.md](../MULTI-SYSTEM-DEMO.md):

- **Any number of systems, not combine.py's two.** A new module, `fabric_backend/cross_match.py`, finds one customer
  master per schema by its table and key column names (`MASTERS`: Dataverse `account`, Salesforce `Account`, M3
  `OCUSMA`, E-Business Suite `HZ_CUST_ACCOUNTS` with `HZ_PARTIES`, SAP `KNA1`, Business Central `Customer`), since M3
  and E-Business Suite have no pack. combine.py and the chat's two-source path (SM7, ON1, ON2) are unchanged.
- **The rules** are M0, M1 and M2 as in COMBINE-SOURCES.md, plus two review rules the founder asked for as a weaker class:
  M5 (the same name after removing case, punctuation and the legal form) and M6 (the same web or e-mail domain). They
  are never offered for Accept; COMBINE-SOURCES.md's M4 (a name alone as a key) still never makes a match.
- **The counts.** One statement per candidate on the one connection: rows, filled and found on each side (the overlap
  both ways), and the pairs by kind (one-to-one, many-to-one, one-to-many, many-to-many). At most 30 statements, within
  what is left of `max_items`, instead of 4 per concept: four systems give up to 25 candidates. Two M0/M2 candidates over
  the same two columns one each way keep the one found more.
- **Accept** as planned (95 %), and the API refuses any other. What Accept joins: M0 and M2 every row that finds exactly
  one row (two CRM accounts on one ERP customer become one customer); M1 one-to-one pairs only (a VAT id can be shared by
  two legal units). `M2_DISTINCT` (at least 50 distinct values for a strong M2) is not used: the certainty is not shown.
- **The review file** keeps the matches as `matches` beside `items` (not as items of type `match`), so the key and link
  counts, the attention list and the decisions on keys and links stay as they were; a tap `match:...` is applied by
  `cross_match.decide`. `shared` (the Customer across the systems) is written only once a match is accepted.
- **The dry run** (`shared_customer` on `/build`) shows the conformed gold built from the accepted links only:
  `gold.xref_customer` (one row per master row, `source_system`, `customer_key`, transitive through the accepted links
  by label propagation), `gold.dim_customer` (one row per customer with `source_system`, the name and a row count per
  system) and each system's order headers re-keyed; the model's tables and the ontology's entity type `Customer`.
  Create still built each system apart in MLC; round MLC2 builds it (below).
- **The editor**: Check shows one line and the wording; Decide shows a card per match with Accept the link (only where
  it holds), Keep them apart and Undo (`MatchesView.tsx`, `matchWords.ts`). With several schemas ticked and no link
  counted, the map offers Load the multi-system demo (`POST /workload/v1/multi-demo`): a notebook created, never run.
- **Tests**: `tests/test_mlc_cross_match.py` (recall 71 of 71 key-linked true pairs, 0 false pairs offered for Accept,
  the traps, the gold on SQLite), `tests/test_mlc_workload_match.py` (on the four-system fixture
  `tests/fixtures/multi_system.py`, not on `sales_product_lh` or the SAP + Dynamics pair), `mlcMatch.test.tsx`.
- Not run in Fabric.

### What MLC2 built (2 December 2026)

The founder approved MLC2 on 2 December 2026. Create builds what the dry run
shows, from the accepted links only; details and the measured result are in
[../MULTI-SYSTEM-DEMO.md](../MULTI-SYSTEM-DEMO.md#create-builds-the-shared-customer-mlc2-2-december-2026).

- **How it reaches the generators.** `workload_api.run_build_many` (and `run_verify`) set `server.SHARED_CUSTOMER` to the
  review's accepted matches when the build has a gold step, the way MODEL_ON_GOLD carries DPM1's gold. `server._gold`
  and `_pipeline_build` add `cross_match.build_spec` to the gold spec; `gold.cells` builds it after the views (one notebook
  for Gold views and the pipeline); `semantic_model.gold_model` swaps the masters, headers and lines for the conformed
  tables; `ontology.ontology_parts(shared=...)` adds Customer and binds the order tables to gold; `_verify_built_in` adds
  one line read back with `cross_match.readback`. No tool signature changed; without an accepted link nothing differs.
- **Order lines** are re-keyed too (`MASTERS[...]["lines"]`: Dataverse `salesorderdetail`, Salesforce
  `OpportunityLineItem`, M3 `OOLINE`, E-Business Suite `OE_ORDER_LINES_ALL`, SAP `VBAP`), through their header.
- **Survivorship** stays the first system in schema order, named in the dry run; the shared Customer's systems are in
  the schema order.
- **System names**: `MASTERS[...]["name"]` ("Dynamics 365"), carried on every match side as `system_name`
  and on the shared entity as `names`; the editor falls back to `system` without its bracket, then the schema name.
- **The card's line** is at outcome level: no column name; the columns stay in the evidence.
- Not run in Fabric.

### Out of scope

M3 (code-list dimensions); fuzzy or name-only matching (M4 is never a match); resolving ambiguous rows; survivorship
choices beyond the default; the combined semantic model over ON2's gold (still `not_yet`, COMBINE-SOURCES.md section
8); a third source referencing a shared entity (SM9).

### Fabric facts it depends on

- One connection counts across schemas only inside one item; across items it needs the shortcuts of MLB or three-part
  names in one workspace. Source: *Query the Warehouse or SQL analytics endpoint*, ms.date 2026-01-06,
  https://learn.microsoft.com/fabric/data-warehouse/query-warehouse
- The shared gold is Delta tables in the product lakehouse's `gold` schema, which the SQL endpoint and the ontology's
  binding read. Source: *What are lakehouse schemas?*, ms.date 2026-02-24,
  https://learn.microsoft.com/fabric/data-engineering/lakehouse-schemas

---

## Round MLD: links between schemas, by name and key, counted on the rows (11 December 2026)

The founder started MLD on 11 December 2026. MLA links by name only inside one schema; MLC matches only the systems'
customer masters. MLD builds rules X2 and X3 of `../MULTI-SOURCE.md` for a plan over several schemas of one item (after
MLB2, several lakehouses too), in `fabric_backend/cross_links.py`; the rules, the offer and the threshold are in that
module's docstring and in `../MULTI-SOURCE.md`, "What MLD built".

### UI, in the five steps

1. **Your data.** Nothing new.
2. **Check.** One line under MLC's: "Between sales, crm and catalog: 5 links to accept, 5 findings." and the engine's
   wording (`LinkCheckLine`, `linkWords.ts`).
3. **Decide.** MLC's card per link (`LinkCards` reuses `MatchCard`): both tables with their schemas and the rule (X3
   where it holds, else X2), the line ("10 of 10 distinct sales.orders.customer_id values found in crm.customers
   (100 %), unique key. Accept is offered."), The counts (both sides, the reason when not offered), **Accept the
   link** only where the engine's offer is accept, **Leave it out** everywhere, Undo. One line says what Create builds
   from the accepted links.
4. **Dry run.** One line: the accepted links built as rule X3 (`CrossLinksLine`), with their built names
   (`sales_orders.customer_id -> crm_customers`).
5. **Create.** As before: the accepted links are relationships of the plan every output reads.

### Item definition, API and engine

- `review.json` keeps the links as `cross_links` beside `items` and `matches` (id `xlink:<table>.<columns>><table>`);
  a tap `xlink:...` is applied by `cross_links.decide`, which refuses Accept for a link that does not hold (the API,
  not only the editor). A carried Accept whose offer no longer holds goes back to proposed, said.
- `workload_api.run_check` counts the candidates after the key and link checks and MLC's matches, within what is
  left of `max_items`, at most `cross_links.MAX_COUNTED` (20) statements; the rest are named "not counted".
- `workload_api.apply_review` adds the accepted X3 links to the plan, so the semantic model, the ontology, silver,
  gold views and the pipeline, GraphQL and the data agent build them, named `<schema>_<table>` (MLA's `flatten`).
- The MCP tools: `plan_backend` on `a+b` answers `cross_schema` with the X2 candidates (names only); `validate_plan`
  counts them (X3) and gives each link that holds its `confirmed` entry. A plan over one schema answers as before.
- Prerequisite fixed on the way: on a plan over several schemas the name rules read `crm.customers` as its own
  name `customers` (`infer._own_name`), so K2 keys and R1 links now work inside each schema as in a plan over one;
  before, a combined plan had no K2 key on `customer_id` in `customers`. Single-schema plans and the goldens are
  unchanged.

### Measured (tests/test_mld_cross_links.py, tests/fixtures/cross_schema.py)

| Fixture | Truth | X2 proposed | X3 offered for Accept |
|---|---|---|---|
| The seed shop split over `sales+crm+catalog+legacy+ops` with planted traps | 5 true links across schemas | 5 found, 0 missed; also 5 look-alikes (4 planted false and a second legacy column) | 5 found, 0 missed, 0 false |
| `sap_demo` (45 tables) split into `sd+mm+fi` | 20 SAP pack links across the split | 20 found, 0 missed, 0 other | 19 found, 1 missed (KNVK.LIFNR is blank in the demo), 0 false |
| MLA, MLB and MLC fixtures, `sap_sample` sd+mm | none | 0 | 0 |

Missed by design: an abbreviation (`returns.prod_id` -> `catalog.products`, an R4 shape) and a role name
(`orders.ship_to_id` -> `crm.addresses`); a column of another type (int against text) is listed apart and never
compared. Not run in Fabric.

### Out of scope

X0 (relationships an existing model or API declares) and X1 (lineage); links across items without schema shortcuts
(three-part names, two value lists compared); R3/R4 shapes across schemas (round MLE added them as X4); a link whose
target key is composite and not the pack's (round MLE: X4's R3 shape).

---

## Round MLE: links between schemas by a weaker name, counted on the rows (11 December 2026)

The founder approved MLE on 11 December 2026. MLD's X2 read only the R1/R2 shapes across schemas, so a column whose name
does not resemble the other table (`kund_nr` -> `crm.customers`, `prod_id` -> `catalog.products`, `ship_to_id` ->
`crm.addresses`) was missed by design. MLE adds rule X4 to `fabric_backend/cross_links.py`; the shapes, the guards and
the threshold are in that module's docstring and in `../MULTI-SOURCE.md`, "What MLE built".

### UI, in the five steps

1. **Your data.** Nothing new.
2. **Check.** MLD's line counts the X4 links with the rest ("Between sales, crm and catalog: 11 links to accept, 11
   findings."); the engine's wording adds "A weaker name also needs 10 or more values."
3. **Decide.** MLC's card per link, as in MLD, with the rule X4 on it, the shape in the counts ("kund_nr points at
   crm.customers through the synonym table: kund -> customer"), Accept the link only where the engine offers it.
4. **Dry run.** MLD's line names the rule each accepted link is built as ("built as rule X3 or X4").
5. **Create.** As in MLD: accepted X4 links are relationships of rule X4 in the plan every output reads.

### API and engine

- `cross_links.candidates` adds X4 after X2 (`weak_candidates`); `count` counts at most `MAX_WEAK` (10) X4 candidates
  besides `MAX_COUNTED` (20) X2 ones, and `budget` in all (the check's `max_items` left); `judge` needs
  `MIN_DISTINCT_WEAK` (10) distinct values for the R3, R4 and R5 shapes; `_rivals` holds X2 and X4 together.
- `decide` refuses Accept for an X4 finding as for X2; `accepted` and `relationships` build X3 and X4; the dry run's
  line says which rule. `summary` has `weaker` (X4 candidates and those offered).
- `infer.CROSS_RULES` and `graphs.CROSS_WEIGHTS` gain X4 (0.7); `coverage`, `agent_context` and `start_flow` read it as
  X3 (given by a person). Single-schema plans and the goldens are unchanged.

### Measured (tests/test_mle_cross_weak.py, tests/fixtures/cross_schema.py)

The shop fixture gains four true links of the weaker shapes (an abbreviation, a role name, a synonym, a composite key),
two more true links by name that the planted stock table brings (`shipments.product_id`, `stock.product_id`), and eight
planted look-alikes that must not be offered. Offered for Accept means `offer: accept` after counting.

| Fixture | Truth | Before (MLD's rules): offered, true, false | Precision / recall before | After (X2 + X4): offered, true, false | Precision / recall after |
|---|---|---|---|---|---|
| Shop split over `sales+crm+catalog+legacy+ops` | 11 true links (7 by R1/R2, 4 by weaker shapes); 12 planted false | 8, 7, 1 (the bare `code`) | 0.88 / 0.64 | 11, 11, 0 | 1.00 / 1.00 |
| `sap_demo` split into `sd+mm+fi` | 20 SAP pack links | 19, 19, 0 | 1.00 / 0.95 | 19, 19, 0 (no X4 candidate) | 1.00 / 0.95 |
| MLA, MLB and MLC fixtures, `sap_sample` sd+mm | none | 0 | - | 0 (no candidate) | - |

The planted look-alikes, and what stops each: a bare `code` (A-D) against a code list keyed `code` (X2 no longer
matches a bare generic name); `ticket_status_id` 1-4 against states 1-5 and `lead_source_code` A-D against sources
A-F (all values found, 4 distinct: below 10); `emp_id` against two employee tables that both hold (offered in
neither); `year` + `week` against a capacity table keyed by them (a composite of generic words is not proposed);
`cat_id` and `kund_nr` against tables where no value is found (0 %). Not run in Fabric.

### Out of scope

R6's value overlap without a name across schemas (whole numbers fit any surrogate key); links across items without
schema shortcuts; learning the threshold from data. Left: a false link with ten or more values that all happen to be
in a unique key of a table a weaker name points at would be offered; a person decides.
