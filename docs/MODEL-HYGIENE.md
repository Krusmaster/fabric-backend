# Unused measures and columns: left out of the next build, on a yes (round MK2)

Backlog item I-47. A Power BI model collects measures and columns nobody uses. Krusgraph does not read report usage, so
it cannot find them itself. It can read a list of them, made by hand or exported from a tool that analyses Power BI
models and reports, and leave those objects out of the next build of the **semantic model**, the **T-SQL views** and
the **gold views**. The dry run shows each object under "Left out (proposed)" with the file and row it came from and
why. **Nothing is left out until you say yes**, and a key or a column a link joins on is never left out.

What "unused" means, what an unused object costs, and when to clean a model before or after building from a plan: the
data architecture skill's `reference/model-hygiene.md`
(`plugin/krusgraph-data-architecture/skills/krusgraph-data-architecture/reference/model-hygiene.md`). This page is how
Krusgraph uses such a list. The code is `fabric_backend/unused_objects.py`; the tests are
`tests/test_mk2_unused_objects.py`.

## 1. Where the list goes

Upload the list to the lakehouse's own Files, under **`Files/krusgraph/unused/`**. That is all: no tool argument names
it. Every plan the hosted tools make of that lakehouse reads the folder, the same way a SAP CSN file in
`Files/krusgraph/csn/` is read (`docs/SAP-CSN.md` section 4, `fabric_backend/csn_onelake.py`):

- read-only, with your own sign-in (OneLake, the Azure Storage audience; the same delegated permission as CSN files),
  in the call only; nothing is kept, and only counts are logged;
- the folder, not its subfolders; `.csv` and `.json` files only, at most 10 files of at most 2 MB and 5 000 rows each;
- a folder that is not there, a warehouse (which has no Files), or a sign-in that cannot read OneLake: the plan is made
  as before and nothing is said;
- `KRUSGRAPH_LAKEHOUSE_UNUSED=0` on the server turns the read off.

This was chosen as the least intrusive way: no new tool, no new parameter, no longer tool descriptions, and without the
folder every answer is exactly as it was.

## 2. The input format (adapter `generic`)

Tool-neutral: one row per object.

| Column | Required | What it holds |
| --- | --- | --- |
| `table` | yes | The table the object belongs to, as the plan names it (case does not matter) |
| `column_or_measure` | yes | The column's or the measure's name |
| `kind` | yes | `column` or `measure`; or `model` for a whole semantic model nothing uses (round SW3: then `table` holds the model's name and `column_or_measure` stays empty; only `cost_sweep` reads such a row, rule R2, and no build leaves anything out for it) |
| `source_tool` | no | What produced the row, free text: `Measure Killer`, `by hand`, another tool |
| `reason` | no | Why it is unused, free text (shown as given, at most 300 characters) |

A `.csv` file has a header row and commas, semicolons or tabs between the fields:

```csv
table;column_or_measure;kind;source_tool;reason
customers;country;column;Measure Killer;in no visual of any report
audit_log;Rows in audit_log;measure;by hand;no report uses it
orders;customer_id;column;Measure Killer;in no visual
```

A `.json` file is a list of such objects, or `{"adapter": "generic", "objects": [...]}`:

```json
[{"table": "customers", "column_or_measure": "country", "kind": "column", "source_tool": "by hand"}]
```

A row without `table` or `column_or_measure` (other than a `model` row), or with another `kind`, is skipped and listed with its row number. A file
in another format is skipped as a whole, with why.

## 3. Measure Killer's export: pending

Measure Killer is one third-party tool that analyses Power BI semantic models and reports for unused measures and
columns. It is named here as an example only: Krusgraph has no partnership with it, does not endorse it, and is
not endorsed by it. **Its own export format is not known to this project yet; we have asked its maker.** So:

- `fabric_backend/unused_objects.py` has a second adapter, `measure_killer`, clearly marked as a placeholder. It
  recognises nothing and assumes no column name of that tool. A file that names it (`"adapter": "measure_killer"`) is
  skipped with "its format is pending".
- Until it is filled in, put the export's rows into the generic format above, with `source_tool` set to
  `Measure Killer`.
- **This has not been tested with Measure Killer** or with any file it produced; the tests use synthetic lists over the
  synthetic shop (`fabric_backend/seed.py`).
- What its maker's release notes say about getting results out, as read on 7 December 2026 (not tried here): version
  3.0.3 (4 December 2026) adds a command line, `measurekiller-cli.exe`, installed next to the app; its Excel export of a
  model now names each use's item with its ID and workspace and includes unloaded queries, parameters and functions;
  and the "Export .json" button of the column lineage tabs was removed in favour of "Export for AI". None of this
  documents a file layout this project could rely on, so the adapter stays a placeholder.

What remains once the format is known: write the adapter's `recognises` and `rows` from the documented format, add a
synthetic file in that format and a test, and change this section.

## 4. What the dry run shows

`create_semantic_model`, `create_views` and `create_gold_views` (and `gold_views_draft`, which shares the gold answer)
add `left_out_proposed` to their answer when the plan read a list. Each object is marked `proposed_exclusion` with its
source. On the synthetic shop, with the list in section 2 and a few more rows:

```json
"left_out_proposed": {
  "heading": "Left out (proposed)",
  "looked_in": "Files/krusgraph/unused",
  "files": [{"file": "Files/krusgraph/unused/unused.csv", "rows": 7}],
  "items": [
    {"id": "customers.country", "kind": "column", "table": "customers", "column": "country",
     "status": "proposed_exclusion", "file": "Files/krusgraph/unused/unused.csv", "row": 1,
     "source_tool": "Measure Killer", "why": "in no visual of any report"},
    {"id": "audit_log[Rows in audit_log]", "kind": "measure", "table": "audit_log", "measure": "Rows in audit_log",
     "status": "proposed_exclusion", "file": "Files/krusgraph/unused/unused.csv", "row": 6,
     "source_tool": "Measure Killer", "why": "no report uses it"}
  ],
  "refused": [
    {"id": "orders.customer_id", "kind": "column", "status": "refused", "file": "Files/krusgraph/unused/unused.csv",
     "row": 3, "source_tool": "Measure Killer",
     "why": "orders.customer_id is used by the link orders.customer_id -> customers.customer_id (R1): needed for a link"},
    {"id": "order_items.line_no", "kind": "column", "status": "refused", "file": "Files/krusgraph/unused/unused.csv",
     "row": 4, "source_tool": "Measure Killer", "why": "line_no is the key of order_items (K5): needed for a link"}
  ],
  "not_found": [{"id": "products.colour", "file": "Files/krusgraph/unused/unused.csv", "row": 5,
                 "source_tool": "by hand", "why": "column colour is not in products"}],
  "confirm": {"said": "Nothing is left out yet. To leave these out of this build, call again with this entry added to confirmed (all of them, or the ids you choose).",
              "confirmed": [{"leave_out": "all"}],
              "or": [{"leave_out": ["customers.country", "audit_log[Rows in audit_log]"]}]},
  "said": "2 object(s) in the list proposed for leaving out, 0 confirmed and left out; 2 refused (needed for a link). ..."
}
```

(Shortened. The real answer lists every row, and `skipped` for files and rows that were not used.)

## 5. Saying yes

The yes goes in `confirmed`, the argument that already confirms relationships. Add one entry:

- `{"leave_out": "all"}`: every object in the list that is not refused;
- `{"leave_out": ["customers.country", "audit_log[Rows in audit_log]"]}`: only these ids. A column's id is
  `table.column`, a measure's `table[measure]`.

Relationship entries stay as they are: `confirmed=[{"source": "orders", ...}, {"leave_out": "all"}]` works. Only objects
that are in the list can be left out this way; an id that is not, or that was refused, is listed under `not_in_list`
and nothing happens to it. Then the items say `"status": "left_out"`, and:

- a **column** is left out of the plan the build is made from, so it is not in the semantic model's tables, the views'
  SELECT lists or the gold views. The source tables and the silver tables are not changed: nothing is dropped from a
  Delta table;
- a **measure** is left out of the semantic model only (the views have no measures). The model's summary lists it under
  `left_out_measures`. A measure the list names that this model does not have (Krusgraph drafts its own measures; a
  measure of an older model may not exist here) is marked `"in_this_model": false`.

The dry run with the yes shows the result; the build is made only with `dry_run=false`, as always.

## 6. Keys are never dropped

A column is refused, with the reason, when it is:

- in the key of its table in the plan (any rule: declared, given in `keys`, inferred, CSN or decided), or
- a column a relationship of the plan joins on, on either side, including extended links (a unique column, a validity
  date).

The reason says which key or link: "orders.customer_id is used by the link orders.customer_id -> customers.customer_id
(R1): needed for a link". Leaving such a column out would break the relationship in the model and the join in the
views. Hide it from report authors in the model instead (`reference/model-hygiene.md`, "What not to remove").

## 7. Verified, and how

Unit tests only (`tests/test_mk2_unused_objects.py`, 1 December 2026): the parser and both adapters, the confirmation,
the refusals, and the three tools' dry runs against the golden tests' fake Fabric workspace with the synthetic shop, with
OneLake faked. Not run against a real lakehouse's Files, and not tested with Measure Killer.
