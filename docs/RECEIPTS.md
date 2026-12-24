# Receipts: every number with the query that counted it

21 November 2026, round BL1 (backlog C-36). Code: `fabric_backend/receipt.py` and the `receipt` command in
`fabric_backend/krusgraph_cli.py`. Tests: `tests/test_bl1_receipt.py`. Verified by unit tests on the synthetic shop and
the synthetic SAP demo (SQLite) on 21 November 2026; not yet run against a live Fabric SQL endpoint.

## Why

Krusgraph's claim is that its numbers are counted, not guessed: a key is unique in all 4 rows, a link holds for 6 rows
with 1 orphan, a header has up to 3 line rows. A receipt lets anyone check that claim without us: each number comes
with the exact read-only statement that produced it. An architect, a partner or a reseller in a demo runs that
statement on the same tables and gets the same number back.

## Make one

```bash
krusgraph receipt --sample sap --human > krusgraph-receipt.md      # the synthetic SAP demo, offline
krusgraph receipt --sample shop --json                             # rows as JSON, for an agent or a script
FABRIC_ODBC=... krusgraph receipt --odbc-from-env --schema dbo --human > krusgraph-receipt.md
```

`receipt` runs the same checks as `krusgraph plan` (`validate_plan`), then lists what they counted. The command writes
no file itself (the CLI never does, docs/CLI.md "Safety model"); `--human` prints the Markdown, and the shell writes it.

## From the hosted MCP server (in the chat)

18 December 2026, round RCPT1. Code: `_receipt_answer` in `fabric_backend/server.py`. Tests:
`tests/test_rcpt1_receipt_tool.py`. Unit-tested against the recorded synthetic shop workspace (SQLite behind a fake SQL
endpoint); not yet run against a live Fabric SQL endpoint.

`validate_plan` takes `receipt=true`. The answer is the usual one plus `receipt`:

| Field | What it is |
| --- | --- |
| `filename` | `krusgraph-receipt.md` |
| `markdown` | the receipt as `receipt.markdown` writes it (the sections below) |
| `numbers`, `not_counted` | how many numbers have a statement, and how many items were not counted |
| `dialect` | `tsql` on Fabric's SQL endpoint |
| `note` | counts and names only |
| `truncated` | only when the whole answer would pass 60 000 characters: where the Markdown was cut; `tables=[...]` gives a receipt of fewer tables |

The receipt is built from the answer of the same call: it runs no query of its own, and the endpoint receives the same
statements with and without `receipt`. Its statements are the text validate sent to the SQL endpoint; for links of
one table counted in one combined statement, each link's own statement, which validate lists beside the combined one
under `combined_relationship_queries` (`detail="full"`). With `max_items` or `tables`, the items left out are listed as
not counted. Without `receipt`, or with `receipt=false`, the answer is unchanged.

An agent passes it when the user asks for the receipt, and saves the `markdown` as
`krusgraph-receipt.md` where the client can; the server writes no file.

## What is in it

One row (in JSON) or one section (in Markdown) per number:

| Field | What it is |
| --- | --- |
| `kind` | `key`, `link`, `extended link` (valid on a date, filtered, or on a unique non-key column), `amount level`, `flat amount`, or `not counted` |
| `item` | the id review and validate use: `key:<table>`, `rel:<source>.<cols>><target>`, `amount:<header><<line>` |
| `sentence` | the number as Krusgraph says it ("Key sap_kna1(MANDT, KUNNR): unique in all 4 rows.") |
| `sql` | the statement, built by the same functions validate uses: `evidence.key_sql`, `evidence.relationship_sql`, `evidence.extended_sql`, `amounts.lines_per_header_sql`, `amounts.flat_sql` |
| `counts` | the columns that statement answers, with the values validate got (`n`, `nulls`, `distinct_keys`; `with_value`, `orphans`; ...) |
| `dialect` | `tsql` (Fabric's SQL endpoint, a warehouse, SQL Server), `sqlite` (the local samples and folders), or `databricks` |
| `generated_at` | the UTC time of the receipt; the counts are over the whole tables at that moment |

Where validate counted several links of one table in one combined statement (to read the table once), the receipt
gives each link's own statement. It counts the same numbers; `evidence.combined_relationship_sql` explains why.

Items validate did not count (the time budget ran out, a query failed, beyond `--max-items`) are listed as not counted,
with no number and no statement. A receipt never turns "not counted" into a number.

A receipt holds table names, column names and counts. It holds no row value: a test compares every receipt of the two
samples with every cell value of those samples.

## Re-run one (for a buyer)

1. Open the SQL endpoint of the same lakehouse or warehouse (in Fabric: the SQL query editor, or SSMS / Azure Data
   Studio with your own sign-in). Read access is enough; every statement is a `SELECT` that only counts.
2. Copy the statement from the section's `sql` block and run it.
3. Compare the answer's columns with the section's counts line. `avg_lines` is rounded to two decimals in the receipt.
4. A different number means the rows changed since `generated_at`, or the statement ran on other tables (check the
   schema name in `[schema].[table]`). Run `krusgraph receipt` again to get a new receipt.

On the local samples the statement is already in SQLite's form (`COUNT` instead of `COUNT_BIG`).

## Run it as a notebook (in your own lakehouse)

21 November 2026, round BL19 (backlog C-36 next step, P-27). Code: `fabric_backend/receipt_notebook.py`. Tests:
`tests/test_bl19_receipt_notebook.py`. Verified by unit tests on 21 November 2026: every code cell ran against a fake
`spark` that executes the statements on SQLite with the synthetic shop and SAP demo rows; not yet run in a Fabric or
Databricks notebook.

The strongest receipt is one the buyer re-runs in their own lakehouse, without Krusgraph and without a row leaving
it. The same receipt therefore also comes as a notebook, `krusgraph-receipt.ipynb` (nbformat 4), which a reseller can
also leave behind after a demo:

- a title cell (time, source, how to run);
- one small helper cell, `krusgraph_check`, in plain Python: it runs one statement with `spark.sql`, reads the first
  row and prints, per count, "stated N, now M, same" or "changed";
- per number, a markdown cell with Krusgraph's sentence and a code cell with the statement and the stated counts;
  an item that was not counted gets the markdown cell only;
- a summary cell: "56 of 56 numbers are the same as stated" on the SAP demo, or which numbers changed.

The statements are `receipt.build(..., dialect=DATABRICKS)`: backtick quoting and `COUNT`, which Spark SQL in a Fabric
or Databricks notebook reads. No `%pip`, no import, no network and no write: every statement is a `SELECT` that only
counts. The notebook holds table names, column names and counts, never a row value (a test compares it with every cell
value of both samples).

Make one (the synthetic samples; the command prints, the shell writes the file):

```bash
python -m fabric_backend.receipt_notebook --sample sap > krusgraph-receipt.ipynb
```

For your own source, `receipt_notebook.ipynb(plan, validation)` takes the same plan and `validate_plan` answer as
`receipt.build`. Nothing is uploaded: offering the notebook as a download in the chat card and the Model editor is the
next step, after the smooth chain (those files are the chain's today).

How a buyer runs it:

1. In the Fabric workspace: New item, Import notebook, and choose `krusgraph-receipt.ipynb` (in Databricks: Import in
   the workspace browser).
2. Attach it to the lakehouse the numbers were counted on (Fabric: Lakehouses, Add, Existing lakehouse). Read access
   is enough.
3. Each statement names its tables as `` `schema`.`table` ``. If the tables sit under another schema or database
   name in Spark, change the name in the cells (a find and replace), or make the receipt again from that schema.
4. Run all. Every number prints `same` or `changed`; the last cell counts them. `changed` means the rows changed
   since `generated_at`, or the statement ran on other tables.

## Next step (not in this round)

"Show the query" beside each number in the Model editor, from `receipt.build` (the chat's check card has it since
round BL41, `receipt_card.py`). Then a run of the receipt against a live Fabric SQL endpoint on the synthetic shop
sample, by hand, as the RCPT1 pull request describes.
