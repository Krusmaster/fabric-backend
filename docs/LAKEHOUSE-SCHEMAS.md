# Lakehouses with and without schemas

Round LS1, 30 November 2026 (backlog B-12 and C-14). How Krusgraph reads, plans on and builds from a lakehouse created
without schemas, next to one created with them, and what is verified and how.

## The two kinds

| | Created with schemas | Created without schemas |
| --- | --- | --- |
| Tables in OneLake | `Tables/<schema>/<table>`, `dbo` always present | `Tables/<table>`, no schema level |
| Fabric REST (Get Lakehouse) | `properties.defaultSchema` present | no `defaultSchema` |
| SQL analytics endpoint | `[schema].[table]` | `[dbo].[table]` (see "Not verified") |
| Spark | `schema.table`, a bare name is `dbo.table` | `table` (or `lakehouse.table`) |
| Direct Lake partition (TMDL) | `entityName` and `schemaName` | `entityName` only |
| Materialized lake views (gold views) | yes | no |

How Krusgraph tells them apart: `platforms/fabric.resolve_source` sets `schemas_enabled` from `defaultSchema`
(the lakehouse REST definition: "returned only for schema enabled lakehouse"). Every tool reads it from there.

## What each part does without schemas

- **list_sources, start, plan_backend, validate_plan, sample_rows**: the SQL analytics endpoint shows the tables in
  `dbo`, so the plan, the counts and the rows are the same as for the same tables in `dbo` of a lakehouse with schemas.
- **semantic_model_draft, create_semantic_model**: no `schemaName` in the partitions (already so before LS1).
- **ontology_draft, create_ontology**: no `schemaName` in the Direct Lake on OneLake partitions; the bindings name the
  table without a schema. **Fixed in LS1**: every partition said `schemaName: dbo`, an address that does not exist in a
  lakehouse without schemas. With composite keys the silver layer is now `silver_<table>` there too (before, a source in
  `dbo` was always taken as having no schemas, whatever the lakehouse was).
- **silver_notebook_draft, create_silver_notebook**: reads bare table names, writes `silver_<table>` beside the
  sources and `krusgraph_quarantine` (already so before LS1).
- **gold_views_draft, create_gold_views, create_pipeline**: answer `kind: unsupported` with the reason, because
  materialized lake views need a lakehouse with schemas. `gold_lakehouse` (a second lakehouse, with schemas) still works.
- **create_backend, create_views, create_data_agent, create_drift_monitor**: work through the SQL analytics
  endpoint's `dbo`, or Spark's bare names (the drift monitor keeps its plans in `krusgraph_plans`).
- **Start Krusgraph** (step 4 and 5): **fixed in LS1** (XA1 of the 13 November findings). The first dry run was
  `create_pipeline`, which cannot work here; now the silver notebook takes its place, the card says why in one
  sentence (`no_gold`), and the closing step offers no schedule (there is no pipeline).
- **The workload engine** (the Model item's build): **fixed in LS1**. A build with the semantic model and gold views or
  the pipeline made the model and its report fail with the gold views' refusal. Now the gold views and the pipeline are
  refused alone, and the model reads the source tables and says why (`gold_left_out`).

Tests: `tests/test_ls1_schemaless_lakehouse.py` on `tests/fixtures/shop_flat_lakehouse.py` (the synthetic shop of
`seed.py` in a lakehouse without schemas and its twin with schemas, outer seams only, no writes).

## Sources

All read in `MicrosoftDocs/fabric-docs` at commit `0374a4d`, on 30 November 2026:

- `docs/data-engineering/lakehouse-schemas.md` (ms.date 02/24/2026): "Features like materialized lake views require
  schema-enabled lakehouses"; "Every schema-enabled lakehouse includes a **dbo** default schema under **Tables**";
  "Reference non-schema lakehouse tables without a schema part — either as `lakehouse.table` or
  `workspace.lakehouse.table`"; the REST API creates a lakehouse without schemas unless `enableSchemas` is true.
- `docs/fundamentals/direct-lake-power-bi-desktop.md` (ms.date 08/01/2025), migrating to Direct Lake on OneLake with
  `AzureStorage.DataLake(...)`: "If the source is a **Lakehouse without schemas**, remove all `schemaName` property
  references."
- `docs/data-engineering/materialized-lake-views/get-started-with-materialized-lake-views.md` (ms.date 07/17/2026):
  a lakehouse with Lakehouse schemas enabled is a prerequisite.

## Not verified against a live tenant

- That the SQL analytics endpoint of a lakehouse without schemas shows its tables as `dbo`. Krusgraph has assumed it
  since n103 (`seed.py`, `semantic_model.py`); the pages above do not say it in so many words.
- That an ontology (preview) item accepts a partition without `schemaName` and binds it to `Tables/<table>`. The
  Direct Lake rule above is written for semantic models; the ontology uses the same partition form, so the same rule
  is applied, but no ontology has been created on a lakehouse without schemas.
- That a semantic view (`semantic_view_draft`, preview) names a table of a lakehouse without schemas as `dbo.<table>`.
- None of the creating tools has been run against a lakehouse without schemas; every result above is from unit tests
  with fakes.
