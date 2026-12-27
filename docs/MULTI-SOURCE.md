# A graph over several sources in one workspace: design note

For an engineer who wants to know how links between two schemas, or two systems, are found and labelled.

Status: X2 and X3 are built for a plan over several schemas of one item (round MLD, 11 December 2026; see *What MLD
built* at the end), which after round MLB2 covers several lakehouses too, as schema shortcuts in one product lakehouse
(round MLF reads those shortcuts back in Verify what was built and lists them on the Data product page; not run in Fabric).
X4, the weaker name shapes across schemas counted the same way, is built too (round MLE, 11 December 2026; see *What MLE
built*).
X0, X1 and links across items that share no SQL endpoint are still design only. Not run in Fabric. The rest of this
note is the design as written on 26 October 2026 (see *What the code did on 26 October 2026*; a plan covered one schema of one
source item that day). `lineage` (added with this note) reads which objects build on that source. This note is about the next step: relationships *between*
lakehouses, warehouses and SQL databases in the same workspace, how they would be derived, labelled and validated.

## What the code did on 26 October 2026 (round n12)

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
| X4 weaker name, counted (added with round MLE) | the R3, R4 and R5 name shapes across schemas, for a column X2 names no table for, always with X3's inclusion check and 10 or more distinct values | 0.7 once accepted |

Weaker name matches (R3, R4 equivalents) would not be used across items: the false-positive rate inside one source
is already the reason they carry 0.5, and across items there is no shared convention to lean on. (Round MLE revisited
this for schemas of one item: they are used as X4, but never without the counts, and with a higher bar; see *What MLE
built*.)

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

## What MLE built (11 December 2026)

Rule X4 in `fabric_backend/cross_links.py`: the links between two schemas of one plan whose column name does not
resemble the other table (`sales.invoices.kund_nr` -> `crm.customers`), which MLD left out by design.

- **The shapes.** For a column X2 names no table for, the weaker shapes the name rules use inside one schema, read
  across schemas: R4 (the synonym table, a role before the table's name, an abbreviation of four letters or more), the
  names of R5 (a code column `<stem>_code` whose table is keyed by `code`, a role name such as `ship_to_id`) and R3
  (every column of a composite key, only when one of the key's columns is named like an identifier: `year` + `week`
  fits every calendar table). `infer.infer_relationships` and `infer._r5_candidates` run over the combined tables as if
  they were one schema and only links from one schema to another are kept, so the shapes are the engine's own, not a
  second copy. Never between two tables a knowledge pack describes, never a target without a key, never a column named
  after its own table (`CUST_ACCOUNT_ID` in `HZ_CUST_ACCOUNTS`), at most 3 tables per column (more is said, not counted).
- **Harder than X2.** The same type family; counting is mandatory (X3's statement); at most 10 X4 statements per check
  besides X2's 20, within `max_items`, X2 first; Accept offered at 95 % of the values and of the rows found, a unique
  key, and **10 or more distinct values** (X2 needs 2). Ten because a code list (a status 1-4, a priority A-D) is found
  whole in any small key: with four values that says nothing; ten is also where `graphs.EVIDENCE_DISTINCT` lets row
  evidence count in full. A column that holds in two tables is offered in neither, counting X2 and X4 together.
- **Value overlap alone is not used.** R6's shape (every value in some key, no name) is not read across schemas: whole
  numbers fit any surrogate key 1..n.
- **X2 hardened on the way.** The R2 shape no longer matches a bare generic name (`code`, `nr`, `no`, `key`, `number`):
  a priority `code` A-D was offered against a code list in MLD's rules.
- **Built as X4.** An accepted X4 link is a relationship of rule X4 with certainty 0.7, below X3's 0.9 and above R4's
  0.5 inside a schema; its note names the shape.
- **Measured** on the synthetic shop split over five schemas, extended with four true links of these shapes (an
  abbreviation, a role name, a synonym, a composite key) and eight planted look-alikes (a bare `code`, a status 1-4, a
  code A-D, one column against two employee tables, `year` + `week`, two with no value found): offered for Accept with
  MLD's rules 8 (7 true, 1 false), precision 0.88, recall 0.64; with X4 11 (11 true, 0 false), precision 1.00, recall
  1.00. The SAP demo split and the MLA, MLB and MLC fixtures get no X4 candidate. Left: a false link with ten or more
  values that all happen to be in a unique key of a table a weaker name points at would be offered; a person decides.
  Not run in Fabric.

## What DL1 built (21 December 2026)

Rules D0 and D1 of [XSYS1-DESIGN.md](XSYS1-DESIGN.md) section 3.4, in `fabric_backend/document_links.py`: a link
between two systems' *documents* (a Salesforce order and the M3 order it became), where X2 to X4 link a column to a
key and MLC's M0 to M2 link two customer masters.

- **The candidates.** D0: a column of a document header that names another system and a document word
  (`Opportunity.M3_Order_No__c` -> `OOHEAD.ORNO`). D1: the standard reference fields the design names (Salesforce
  `Order.OrderReferenceNumber` and `PoNumber` -> an ERP order number; M3 `OOHEAD.CUOR` and SAP `VBAK.BSTNK` -> a
  Salesforce order or quote number). Compared after trimming, upper case and leading zeros removed; an id as it is.
- **The bar.** 95 % of the distinct values and of the filled rows find exactly one document, 10 or more distinct values,
  the target number unique within its company (`document_links.HOLDS`, `MIN_DISTINCT`; confirmed by the owner in chat, 21 December 2026). A value that finds two documents is ambiguous: counted, never linked. A column that holds against two
  tables is offered for neither.
- **Never a relationship.** An accepted document link is a bridge table in gold (`gold.link_<a>_<b>`), keys and names
  only, each source document at most once; it is not in the plan's relationships, so no amount is summed across it.
  Round DL2 puts the bridge in the semantic model on the gold views: a table with no measure, related many to one to
  each document view, the filter one way only (from the document into the bridge), never one document to the other;
  an ERP key on company and number is one column of the bridge (`to_key`). `verify_build` reads the bridges back. `plan_backend` and `validate_plan` answer `document_links`; the Krusgraph item's Check
  counts them, Decide accepts them (`dlink:...`; only there, not from the chat, as the owner decided in chat on 21 December 2026), and Create's gold notebook builds the bridges.
- **Measured** on the multi-system demo (one D1 link offered, five findings) and on small fixtures for the edges.
  Not run in Fabric.
