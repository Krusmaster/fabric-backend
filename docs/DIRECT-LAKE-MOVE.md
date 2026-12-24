# From an Import model to Direct Lake: what blocks the move

Round MIGDL1, round 1 of 2 (22 December 2026). Code: `fabric_backend/directlake_move.py`; the tool
`directlake_move_draft` in `fabric_backend/server.py`; tests: `tests/test_migdl1_directlake_move.py` with the synthetic
fixture `tests/fixtures/directlake_move/`.

A BI developer who has a Power BI semantic model in Import mode and wants it on Direct Lake asks one question first:
what in this model stops the move? `directlake_move_draft` answers it as a read-only report. It never changes the
model or its reports and writes nothing to Fabric.

## What it reads

The model's TMDL definition, from one of the two places `compare_semantic_model` reads it from, with the same code
(`_model_tmdl` in `server.py`):

- `tmdl`: the files themselves, `{path: text}`, as in a PBIP folder or the workspace's Git repository. No call to the
  model and no permission.
- `model`: the model's name or id in the workspace, read through Fabric's Get Semantic Model Definition (format TMDL).
  That needs the delegated scope `SemanticModel.ReadWrite.All` (or `Item.ReadWrite.All`) and write permission on the
  model, the same permission `compare_semantic_model` already uses; a refusal answers `kind: consent` with the scope and
  the `tmdl` way round. [SCOPES.md](SCOPES.md) explains why no read-only REST path returns a model's definition today.

Either way, at most 2,000,000 characters of TMDL are read in one call (paths and texts together; round SEC4a,
`linear_text.py`, the same bound as a Qlik load script; `KRUSGRAPH_MAX_TMDL_CHARS` changes it). More answers
`kind: too_large` with the size, the limit and a hint to pass fewer files in `tmdl`, and nothing is read. Comments and
function calls in a partition's Power Query text are read in time that grows in step with the text's length.

The plan of `workspace`, `source` and `schema` (inferred keys only) (the lakehouse the model should move onto) says which tables exist
there. The model is parsed by `model_compare.from_tmdl`; a small line scan in `directlake_move.py` adds what that
parser does not keep (partition source text, calculation groups, hierarchies, the auto date/time annotation and
`joinOnDateBehavior`). What each measure uses comes from `dax_refs.Model`.

## What it answers

Every table of the model gets one verdict:

| Verdict | When |
|---|---|
| `straight_over` | A table of the source matches it and no rule below applies. A calculation group, and a calculated table that names no model table (a what-if parameter, a field parameter), also stay as they are. |
| `to_redo` | A calculated column, a calculated table that reads model tables, a Power Query step that transforms, an auto date/time table, a binary column, or a column the source table does not have. Each reason names its rule. |
| `missing_from_lakehouse` | No table of the source matches it. The match is `model_compare.map_tables`, as in `compare_semantic_model`: the partition's source table, then the same name, then the name without `dim_`/`fact_` in singular or plural. |

Then:

- `relationships`: each relationship with a detail Direct Lake does not take (rule DL4 or DL6), or with an end on a
  table that does not move straight over.
- `measures`: every measure, by table and name, with `moves: unchanged`. A measure gets `flags` when it uses a table
  being redone or missing, or lives on one, with the path through other measures; a measure whose DAX the scanner
  cannot settle for such a table is flagged "could not be read" rather than passed.
- `rules`: the rules the answer used, each with its Microsoft Learn page.
- `not_checked`: what the report does not judge, and which tool does.

The answer holds names, kinds and Power Query function names only. No string, number or expression text from the
model is copied into it, because a filter step or a measure can hold a value from the rows (a country, a customer
number). The Power Query steps are listed by function name (`Table.SelectRows`), never with their arguments.

## The rules, from Microsoft Learn

Read on 22 December 2026. The Direct Lake overview and development pages were last updated on 25 November 2026, the
auto date/time page on 28 February 2025. Learn notes that Direct Lake's limits change often; the rule texts live in
`directlake_move.RULES` so they can be updated in one place.

The target is Direct Lake on SQL, the form `semantic_model_draft` writes. The overview page has a separate column for
Direct Lake on OneLake; each rule says what that column states.

| Rule | What Learn states | Direct Lake on OneLake | Learn page |
|---|---|---|---|
| DL1 | Calculated columns on Direct Lake tables: not supported. | "Supported with User Context only." **Unclear:** the page does not say what User Context only allows, so the report flags the column and does not judge OneLake. | [overview, considerations and limitations](https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-overview#considerations-and-limitations) |
| DL2 | Calculated tables that reference Direct Lake columns or tables: not supported. Calculated tables that reference none, including calculation groups, what-if parameters and field parameters: supported. | Calculated tables that reference Direct Lake tables: supported (preview). | [overview, considerations and limitations](https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-overview#considerations-and-limitations) |
| DL3 | A Direct Lake partition has mode `directLake` and reads its table through a shared expression; data preparation is done upstream in the lake, while Import mode supports Power Query defined in the model. | The same. | [develop, Direct Lake model metadata](https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-develop#direct-lake-model-metadata); [overview, when to use Direct Lake](https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-overview#when-should-you-use-direct-lake-storage-mode) |
| DL4 | Auto date/time makes a hidden calculated table per date column, which DAX cannot reference directly; turning the option off for the file removes those tables. Auto date/time relationships on only the date part of a datetime column: not supported. Marking your own date table and relating date columns: supported. | Date-part relationships: supported. | [auto date/time, how it works](https://learn.microsoft.com/en-us/power-bi/transform-model/desktop-auto-date-time#how-it-works); [overview, considerations and limitations](https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-overview#considerations-and-limitations) |
| DL5 | Complex Delta column types, and the Binary and GUID semantic types, are not supported; convert them. | The same. | [overview, considerations and limitations](https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-overview#considerations-and-limitations) |
| DL6 | Related columns must have matching data types. | The same. | [overview, considerations and limitations](https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-overview#considerations-and-limitations) |
| DL7 | User-defined hierarchies on Direct Lake tables are not supported in Analyze in Excel and other MDX clients; on Import tables they are. **Unclear for Power BI reports:** Learn states the limit for MDX clients only, so a hierarchy is a note, not a blocker. | The same. | [overview, considerations and limitations](https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-overview#considerations-and-limitations) |
| DL8 | Direct Lake on SQL reads a single supported Fabric data source with a SQL analytics endpoint; a table from another source (a workbook, an on-premises database) has to land in the lakehouse first. | One or more Fabric items whose OneLake storage resolves to Delta tables, natively or through shortcuts. | [overview, compare storage mode capabilities](https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-overview#compare-storage-mode-capabilities) |
| DL9 | Model tables are based on the table in the source item; a Direct Lake column reads a column of that table. A column the table does not have (one a Power Query step renamed or added) has to exist there first or be left out. | The same. | [develop, model tables](https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-develop#model-tables) |

What is Krusgraph's reading and not Learn's:

- **How a table is recognised as auto date/time.** Learn describes the hidden tables but not their TMDL. The report
  takes a table named `LocalDateTable_...` or `DateTableTemplate_...`, or one with the annotation
  `__PBI_LocalDateTable` or `__PBI_TemplateDateTable`, as Power BI Desktop writes them, and a relationship with
  `joinOnDateBehavior: datePartOnly` as a date-part relationship.
- **Which Power Query steps transform.** Learn says data preparation belongs upstream, not which steps count. The
  report counts a call in the M libraries that change values (`Table.`, `List.`, `Text.`, `Date.`, `Value.` and the
  like) as a transformation; any other dotted call (`Sql.Database`, `Excel.Workbook`) only says where the rows come
  from, and navigation to a table (`Source{[Schema="shop",Item="orders"]}[Data]`) is not a step. When the only steps
  rename, choose, order or type columns (`Table.RenameColumns`, `Table.SelectColumns`, `Table.RemoveColumns`,
  `Table.ReorderColumns`, `Table.TransformColumnTypes`), the reason says `shape_only: true`: the Direct Lake model can
  name and leave out columns itself, and the types come from the Delta table, so those are checked rather than
  rebuilt.
- **Whether a calculated table reads model tables.** The DAX is scanned for table names (`dax_refs.scan`); names
  inside `NAMEOF(...)` do not count, since Learn lists field parameters as tables that reference none. `CALENDARAUTO()`
  counts, because it reads every date column of the model.

## What it does not judge

- One-side columns must hold unique values, or queries fail (Learn). That is a question about the rows:
  `validate_plan` counts it.
- String length (32,764 characters) and NaN values (Learn): values, which this report does not read.
- Row-level security, the capacity's guardrails, and a source workspace in another region (Learn): not in the TMDL
  read here.
- Calculation items, format string expressions, security roles and perspectives: `dax_refs` does not read them, so a
  calculation item that names an auto date/time table is not flagged.
- Whether queries fall back to DirectQuery once the model is built. Round OPS1 (pull request 513, not merged yet) adds
  that check after a build in `keep_fresh.py`; this report does not repeat it. Run that check after the move.

## Why a tool of its own

`compare_semantic_model` answers "does this model agree with the plan"; this answers "what stops this model from
moving". A mode of `compare_semantic_model` would have mixed two answers in one result. A separate draft tool reuses
the same reading path and the same permission, and leaves `compare_semantic_model` as it is.

It is registered by default (decided 22 December 2026) and, like `compare_semantic_model`, is not in the default
listing of 16: it is listed with `KRUSGRAPH_ADVANCED_TOOLS=1` and answers when called by name. Adding it followed the
repository's way of adding a tool: the golden listing regenerated, the tool counts in the prose updated and a status
in `tool_status.py` (draft only). Its listing texts are kept short (no `keys` or `confirmed`, which only change
relationships and not which tables match), and the read-only listing cap was raised by the rest (86 250, room for the KRUSGRAPH_IGNITE=1 listing too).

## Next: round 2

Not built. A Direct Lake model draft made from the tables that move straight over (the same TMDL
`semantic_model_draft` writes, with the model's measures carried over unchanged), and a draft that compares three
numbers between the Import model and the Direct Lake draft, so the developer can see the two agree before any report
is pointed at the new model. Round 2 still creates nothing; pointing reports at the new model stays the
developer's step.
