# A graph over several sources in one workspace: design note

Status: X2 and X3 are built for a plan over several schemas of one item (round MLD, 11 December 2026; see *What MLD
built* at the end), which after round MLB2 covers several lakehouses too, as schema shortcuts in one product lakehouse.
X0, X1 and links across items that share no SQL endpoint are still design only. Not run in Fabric. The rest of this
note is the design as written on 26 October 2026 (see *What the code does today*). A plan covers one schema of one
source item; `lineage` (added with this note) reads which objects build on that source. This note is about the next step: relationships *between*
lakehouses, warehouses and SQL databases in the same workspace, how they would be derived, labelled and validated.

## What the code does today (checked 26 October 2026, round n12)

- `plan_backend`, `validate_plan` and `join_path` take one `source` (a lakehouse, warehouse, SQL database, Snowflake
  database or mirrored item) and one `schema`. `Schema.from_sql` reads `INFORMATION_SCHEMA` filtered to that schema, a
  declared foreign key into another schema is left out rather than mis-linked (`schema.py`), and the plan keys every
  table by its bare name. The T-SQL `join_path` and `validate_plan` write is `[schema].[table]` on that one endpoint.
- **Shortcuts work today.** Tables a lakehouse holds as OneLake shortcuts in its Tables section (to another lakehouse,
  a warehouse, ADLS or S3) are listed by its SQL analytics endpoint like its own tables (fabric-docs a2de7f9
  `data-engineering/lakehouse-sql-analytics-endpoint.md`: "Use OneLake shortcuts to reference Delta tables in other
  lakehouses or warehouses, then join them in a single query"). So a lakehouse with shortcuts to a warehouse's tables
  is planned, checked and joined as one source, and the notebooks' refusal for non-lakehouse sources already points
  there.
- `lineage` reads the whole workspace, and `compare_semantic_model` lists a model's relationships whose tables are not
  in the planned source under `outside_the_plan`: the first sight of links across items, read-only.
- Warehouses answer three-part names across databases in the same workspace (fabric-docs
  `data-warehouse/query-warehouse.md`, "Write a cross-database query"); nothing in Krusgraph writes them yet.

Building several sources into one plan inside the Engine without changing today's answers is not possible as a
contained change: the bare table name is the key in `infer.py`, `graphs.py` and every generator (GraphQL datasources,
TMDL partitions with one expression, the views', silver and gold SQL with one schema). The smallest next step, if a user
asks for it, is below under *Recommendation*; the shortcut route covers the common case now.

## Why it comes up

A workspace often holds a bronze lakehouse, a warehouse built from it and a SQL database for an app. The same
customer id appears in all three. A question like "which app tables depend on this lakehouse column" or "join the
warehouse's orders to the lakehouse's customers" crosses item boundaries, and a semantic model may already do so.

## What a cross-source relationship would be

`source_item.schema.table.column -> target_item.schema.table.column`, with the same shape as today's relationships
plus the item on both ends. Rules, in the order they would be tried:

| Rule | Evidence | Certainty (as in `graphs.WEIGHTS`) |
| --- | --- | --- |
| X0 declared | a semantic model in the workspace already relates the two tables across items (its TMDL names both partitions), or a GraphQL API's definition has both items as datasources with a relationship between them | 1.0, like R0 and `confirmed` |
| X1 lineage | the target table is a copy or a view of the source table (`lineage`: a view in the warehouse over a lakehouse table via a shortcut, a mirrored table), so a key in the source is the same key in the target | 0.9 |
| X2 name and key | the target has a single key column whose name matches the source column the way R1 matches inside a source (`<table>_id`, singular forms, suffixes), and the two columns have the same type | 0.6, like R2: the name alone is weaker across items than inside one, because naming conventions differ between a bronze layer and an app database |
| X3 verified | X2 plus an inclusion check: the share of the source column's values that exist in the target key, run as one query when both items share a SQL analytics endpoint host, or as two distinct-value lists compared on the server when they do not | raises X2 to 0.9 when the share is 1.0 with many distinct values |

Weaker name matches (R3, R4 equivalents) would not be used across items: the false-positive rate inside one source
is already the reason they carry 0.5, and across items there is no shared convention to lean on.

## Labelling

Every cross relationship carries the item on both ends, the rule, and for X3 the counts. In `analyze_schema` the
graph gets one node per table with a `source` attribute; roles and centrality run over the union; a subject area that
spans two items is reported as such. In `join_path` a hop across items is marked and its T-SQL uses three-part names
when the items share a SQL endpoint host (`[lakehouse].[schema].[table]`) and is refused with an explanation when
they do not (no cross-host join in T-SQL).

## Validation

- X2 candidates are listed as suggestions first, the way `suggest_relationships` works today, and become X3 only
  after the inclusion check. Nothing is applied without the user's `confirmed`.
- A cross relationship is never written into a GraphQL API that has one datasource; `create_backend` with several
  sources is a separate decision (the API item supports several datasources, each object belongs to one).
- The semantic model draft would keep one active path per table pair over the union; cross edges compete by the
  same certainty.

## What it needs that does not exist today

- A plan with several schemas and items: `Plan` is one schema; the engine's name index would need the item as part
  of the table key. This is the largest change and the reason to decide first whether the use case is real.
- Reading several sources per call: one SQL connection per item (each has its own endpoint host for a lakehouse and
  warehouse in the same workspace they usually share one host, a SQL database does not).
- A cost model: inclusion checks across items multiply the counting queries; a cap like today's `max_items`.

## Recommendation

Do not build the general case now. Two narrow steps give most of the value: (1) `lineage` across the workspace
(done with this change, read-only), (2) X0 from semantic models and APIs that already relate tables across items,
surfaced in `analyze_schema` as "related in model M" without any inference. X2/X3 only if a user asks for a join
across items that neither a model nor an API already has.

## What MLD built (11 December 2026)

Rules X2 and X3 for a plan over several schemas of one item (`sales+crm`), in `fabric_backend/cross_links.py`, as
designed above with these choices:

- **Across schemas, not items.** Both schemas are in one item (or, after MLB2, shortcuts in one product lakehouse), so
  every count is one statement on the one SQL endpoint with two-part names. Three-part names across items and the
  two-list comparison for items on different hosts are not built.
- **X2** proposes a column of schema A whose name matches the single key of a table in schema B as R1 does inside a
  schema (`<table>_id`, singular forms, the suffixes) or as R2 does (the key's own name, not `id`), and the SAP pack's
  plain key links between tables that landed in two schemas (VBAP.MATNR -> MARA.MATNR with SD and MM apart), of the
  same type family. A column that is its table's own key, already linked or left ambiguous inside its schema is not
  proposed. R3/R4 shapes are never used across schemas, as above.
- **X3** counts each candidate in one statement (the source's rows, filled rows and distinct values; how many of the
  values and the rows find the target key; the target's rows, distinct keys and keys on more than one row), at most 20
  per check within what is left of `max_items`. A blank text value (SAP's initial value) counts as empty, as in
  `validate_plan`.
- **The offer.** Accept is offered at 95 % or more of the distinct values and of the filled rows found, a unique target
  key and at least two distinct values (one for a pack link, whose evidence is SAP's documentation). Below that it is a
  finding with its counts. A column that holds in two schemas' tables is offered in neither. Why 95 % and not 100 %:
  two schemas come from two loads, and rows added between them leave a few values unfound on a true link; they show as
  blank in a model and are counted on the card. A key on two rows is never offered: a join on it repeats rows.
- **Nothing by a rule.** A person accepts, in the editor's Decide (MLC's cards) or in the chat by passing the
  candidate's `confirmed` entry; only accepted links whose offer still holds are built, as rule X3, with the
  certainty 0.9 above. Measured on synthetic fixtures (`tests/fixtures/cross_schema.py`): the shop split over five
  schemas, 5 of 5 true links offered and 0 of 4 planted false ones; the 45-table SAP demo split into SD, MM and FI,
  20 of 20 of the pack's links across the split proposed and 19 offered (the 20th has no value in the demo rows); the
  fixtures of MLA, MLB and MLC, no candidate. Not run in Fabric.

