# Apache Ossie: the plan as Ossie YAML, and Ossie YAML as candidates

Round OS1, 1 December 2026, and round OSSIE2, 29 December 2026. Status: library, command line, two arguments of hosted
tools and a card in `/app` behind a switch. In plain words, with a worked example, a drawn flow and what we have submitted
to the Ossie project: [Ossie and Krusgraph](https://krusgraph.com/docs/build-from-a-plan/ossie-and-krusgraph).

[Apache Ossie](https://github.com/apache/ossie) (incubating), formerly Open Semantic Interchange (OSI), is an open
YAML/JSON specification for semantic models: datasets with keys and fields, relationships between them, and metrics.
Fabric's [semantic views](SEMANTIC-VIEWS.md) are based on it. Krusgraph writes and reads Ossie YAML (version
0.3.0.dev0, at the commit below), tested against that commit's JSON schema on synthetic samples. It is not certified by,
or affiliated with, the Apache Software Foundation, and no other tool has read its output in a test.

## Which version, and from where

- Source: github.com/apache/ossie at commit `7504e1899cad5af2910cf319a327f6b382bd2f36` (1 December 2026):
  `core-spec/spec.md`, `core-spec/ossie-schema.json`, `core-spec/expression_language.md` and `docs/spec_changes.md`.
- The version there is **0.3.0.dev0, an unreleased draft** ("schema may change before 0.3.0 is released"). The only
  release is 0.1.1 (December 2025). 0.2.0.dev0, which Fabric's semantic views declare, was a development label that
  0.3.0.dev0 replaced on 9 November 2026; there will be no 0.2.0 release.
- The schema is kept unmodified in `tests/fixtures/ossie/ossie-schema.json` (Apache License 2.0; the licence and the
  project's NOTICE beside it), and every export in the tests is validated against it.

The spec moves quickly (on 1 December 2026 alone, `expression.dialects` became `nonportable_dialects`). When it changes,
`fabric_backend/ossie.py` and the schema fixture are updated together.

## Export: the plan as vendor-neutral Ossie

```
python -m fabric_backend.ossie export --sample shop --name shop --out shop.ossie.yaml
python -m fabric_backend.ossie export --schema-file columns.csv --schema dbo --name sales
```

Library: `fabric_backend.ossie.export(plan, validation=None, name=..., tables=None, show_personal_data=False)`. One
document, `<name>.ossie.yaml`:

- one dataset per table: `name`, `source` (`schema.table`), `primary_key` (the plan's key, composite keys too), a
  `description` with the table's role and its key's rule, and `fields`: every column as a field whose `expression.sql`
  is the column (quoted with ANSI double quotes when it is not a plain identifier or is a keyword), with `datatype` where
  the SQL type maps plainly. Ossie's keys and relationships name fields, not source columns, so the fields are needed;
- every key join of the plan as a relationship, **composite ones included** (SAP's MANDT+VBELN), which a Fabric
  semantic view cannot hold. A join onto a unique column set that is not the key (a pack's `unique` kind) is written
  with that set under the target's `unique_keys`;
- each relationship's rule and counts as a YAML comment and under `nonportable_extensions` with the vendor name
  `KRUSGRAPH` (`rule`, `state`, `rows_with_value`, `matched`, `orphans`); each dataset's key rule and validate_plan's
  verdict there too. The spec says consumers must preserve this data and may ignore it; no core meaning depends on it;
- the row count of each fact table as a dataset-scoped metric: `COUNT(*)` in OSSIE_SQL_2026, with DAX's `COUNTROWS`
  kept as a non-portable dialect. Sums are left out, as in the semantic model draft.

With validate_plan's counts (`validation=`), a key the rows show is not unique is not written (an Ossie `primary_key`
says the rows are unique) and is listed under `not_exported`; every relationship onto it is listed under `not_unique`
(it would be many-to-many, which Ossie does not support). Columns named like personal data are not fields unless
`show_personal_data`, and keys and relationships on them are listed.

## Import: Ossie YAML from another tool as declared candidates

```
python -m fabric_backend.ossie import --schema-file columns.csv model.ossie.yaml
```

Library: `ossie.read(path_or_text)`, `ossie.candidates(schema, read_result)` and `ossie.plan(schema, document)`, the same
pattern as the Dataverse `$metadata` reader (BL42) and the CSN reader: **a declared relationship is never trusted until it
is counted.** The document's keys go into the plan as keys and its relationships as confirmed links, both with the rule
`Ossie YAML` and the note "declared by an Ossie document, not counted"; validate_plan then counts them against the rows
like any other, and a declared link the rows contradict shows its orphans.

- Datasets map to the schema's tables by the last part of `source`, then by `name` (without case and underscores, a
  leading layer word dropped, `--prefix` honoured). Two datasets on one table, or a dataset matching two tables, are
  reported, not resolved.
- A field maps to a column when its expression is one column (`sql`, or an `OSSIE_SQL_2026`/`ANSI_SQL` dialect entry).
  A computed field cannot carry a key or a link and is listed.
- `cardinality: OneToMany` is read from the many side; `OneToOne` is kept as a link with a note.
- A link is applied only when it points at its target's declared key; otherwise it is listed.
- Fabric's 0.2.0.dev0 flavour (no fields, no keys, relationships on columns) is read with a note: the names are read as
  columns, and a table's key is taken from the `to` side of its relationships when they agree. The 0.1.x
  `semantic_model` wrapper with one model is unwrapped; with several it is refused rather than reading the first.
  `dialects` and `custom_extensions` are read under their old names and listed under `old_names`.
- **Nothing is dropped silently.** Properties the spec does not define are listed under `unknown`; metrics, `unique_keys`
  besides the key, `ai_context` and other tools' `nonportable_extensions` are read and listed under `read_not_applied`.

This command and these functions read YAML with PyYAML (in the test extra, not in the hosted image), and a JSON document
without it. The hosted tools use their own reader, below. A URL is refused: nothing is fetched.

## Hosted: a document counted, and the plan as a file

Round OSSIE2. No new tool: two arguments of tools that already do this work.

| Call | What it does |
| --- | --- |
| `validate_plan(workspace, source, schema, ossie="<the text>")` | reads an Ossie document (YAML or JSON) or a Fabric semantic view and counts every key and link it declares against the rows |
| `review_plan(workspace, source, schema, ossie=true)` | the plan as an Ossie document, the decisions applied; `validate=true` adds the counts |

Both also work on the read-only address. `ossie_check.py` answers the first:

- `links`: per declared link `holds`, `does not hold`, `nothing to check` or `not counted`, with `rows_with_value`,
  `orphans` and a sentence. A link onto a side that is not unique does not hold, whatever its orphans say.
- `keys`: per declared key (`primary_key`, `unique_keys`, and the one side of a link) the rows, NULLs and distinct values.
- `not_read`: every dataset, key, link or property that was not understood or not used, with the reason. `matched_by_name_only`,
  `other_schema` and `inferred_datasets` say when a dataset was matched on less than its source.
- `metrics`: a metric that is one aggregation of one column, or a row count, is held against the column's real type
  (`dax_types.py`). One with no DAX equivalent is listed with the reason: COUNT of a TRUE/FALSE column, MIN or MAX of one,
  SUM or AVERAGE of anything but a number. Nothing is computed and no measure is made.
- `use`: only what held, as `keys` and `confirmed` for `plan_backend` or `review_plan`, if the person agrees.
- `left` with `resume_from` when there was more than one call counts.

**The document is untrusted.** `safe_yaml.py` reads it: a strict part of YAML, at most 512 KB, with a limit on depth and on
values, and no anchors, aliases, merge keys, tags, directives or several documents. What it does not read is refused with
the line. The document is read before anything in Fabric is. Its names go into SQL only as columns the schema already has.
Its descriptions are not repeated in the answer, and a name is shortened. A declared link is never used in a plan by this
call.

In `/app`, the card **Check an Ossie file** does the same two things for the session's Check, behind `KRUSGRAPH_APP_OSSIE`
(off by default; [STUDIO-VIEW.md](STUDIO-VIEW.md#check-an-ossie-file-built-off-by-default)).

## One writer for both flavours

`semantic_view_draft` (Fabric's flavour) writes through the same module: the YAML writer `ossie.dump`, the dataset
names, the dataset descriptions, the relationship names and comments, the counts and the choice of metrics. Fabric's
constraints then decide what goes in: version 0.2.0.dev0, datasets with name, source and description only (Publish
omits fields and keys), one column per side, only the semantic model's active set and only onto a key counted unique,
and each metric at the model root in DAX. The Fabric file is byte for byte what it was before
(`tests/golden/semantic_view_bl64.json`).

## What is not supported

- `semantic_view_draft` has no `flavour` argument: the plan as Ossie is `review_plan(ossie=true)`.
- In the hosted check, YAML outside the strict part described above.
- Fields are plain columns only. Computed fields, dimensions (`is_time`), labels, `ai_context` and synonyms are not
  written; on import they are listed, not applied.
- Metrics: only row counts are written. Imported metrics are listed, not turned into measures.
- Joins that are not equality on columns (a pack's filtered joins, joins valid on a date) cannot be written in Ossie and
  are listed under `not_exported`.
- A dataset whose `source` is a query, or another dataset, is matched by name only, if at all.
- Ontology documents and mapping documents (`ontology/` in the Ossie repository) are not read or written.
- The Relational and Wide Table Query Interfaces (Ossie's layers 2 and 3) are not implemented.
- The tests import hand-written documents. Open an export in your own Ossie tool before you build on it.


## What was checked, and how

`tests/test_os1_ossie.py`, on the synthetic shop, the SAP-shaped samples `sap_demo` and `sap_sd`, and the Nordic ERP CSV
rehearsal fixture (`tests/erp_csv_rehearsal.py`), with validate_plan counted on SQLite:

- every export validates against the schema at the commit above and names only declared fields;
- plan to Ossie to plan gives the same keys and relationships, without counts and with them (the ERP fixture's planted
  duplicate customer keeps `kunder`'s key and the links onto it out, listed);
- a hand-written document in another tool's style becomes candidates, its unknown property, computed field, metric,
  unique key, `ai_context` and foreign extension are listed, and validate_plan finds the orphans of a declared link that
  is wrong;
- Fabric's own draft reads back as candidates with its keys from the `to` sides;
- the command line exports and imports, and no HTTP call is made.
