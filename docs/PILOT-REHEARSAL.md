# Rehearsing a one-day pilot on CSV exports

Written 30 November 2026 by round NR1.

This is a rehearsal of a one-day pilot with an ERP customer on CSV exports: a customer with no Fabric of its own,
whose ERP gives only CSV or Excel exports, as an ERP without a public data model may
([NORDIC-PACK.md](NORDIC-PACK.md) names Monitor as one example). The day's route is:

1. upload the exports to the lakehouse's `Files/connect/<table>/`;
2. run Krusgraph's load notebook (`fabric_backend/connect_files.py`, [CONNECT-DESIGN.md](CONNECT-DESIGN.md) §1.4), which
   loads them into `bronze.<table>`;
3. run `list_sources`, `plan_backend` and `validate_plan` with counts;
4. run the semantic model and report dry runs, then create and run `verify_build`.

This guide rehearses that route in your own Fabric tenant on synthetic exports, before the day. It also covers the load
notebook's first run in Fabric. **The notebook has never run in Fabric**, so this rehearsal is that first run.

## The kit

Everything is in the repository and is synthetic. Every company name, article and figure was invented for it
(`tests/erp_csv_rehearsal.py` writes it).

| File (under `tests/fixtures/erp_csv_rehearsal/`) | Shaped like | Format |
| --- | --- | --- |
| `connect/kunder/kunder.csv` | customers, 41 rows | `;`, **windows-1252** (å, ä and ö are single bytes) |
| `connect/artiklar/artiklar.csv` | articles, 60 rows | `;`, **UTF-8 with a byte order mark**, decimal comma with a thousands space (`1 250,00`) |
| `connect/orderhuvud/orderhuvud.csv` | order headers, 120 rows | `;`, UTF-8, decimal comma, dates `yyyy-mm-dd` |
| `connect/orderrader/orderrader.csv` | order rows, 319 rows | `;`, UTF-8, decimal comma |
| `connect/leveranser/leveranser.xlsx` | deliveries, 100 rows | Excel workbook, first sheet, date cells |
| `load_connect_files.ipynb` | the load notebook for these files | import it into Fabric |

Four traps are planted in the files. The rehearsal should find each one:

| Trap | Where | What Krusgraph should say (offline result) |
| --- | --- | --- |
| A duplicate key | customer 10017 is exported twice | `validate_plan`: kunder.kundnr "not unique: 1 duplicate rows (40 distinct values in 41 rows)"; the link orderhuvud → kunder "holds … but the target key of kunder is not unique" |
| An orphan order row | one order row points at order 59999, which has no header | `validate_plan`: orderrader → orderhuvud "1 of 319 rows (0.3%) point at nothing" |
| Leading zeros | article numbers such as `000120`, and two different articles `004711` and `4711` | the notebook loads artikelnr as text, so both articles keep their own key: artiklar.artikelnr "unique in all 60 rows". Read as a number, they collide (tested) |
| A header total that doubles | orderhuvud.ordervarde is the order's total | `validate_plan` `amount_levels`: ordervarde is repeated on up to 4 order rows per order; the semantic model sums it once per order (`Total ordervarde`, `summarizeBy: none` on the column) |

For a real customer's exports, write the notebook from their files the same way. One folder per table, its files in it:

```
python -m fabric_backend.connect_files path/to/connect --out load_connect_files.ipynb
```

The command reads the files and works out the columns, the types, the delimiter and the decimal comma. It prints what
it found and writes one file. It sends nothing anywhere.

## Steps in Fabric

Use the demo tenant or your own tenant, never a customer's. Note the start and end time of each step (see
[What to record](#what-to-record)).

1. **Workspace.** Create a workspace on a Fabric capacity (a trial capacity is fine), for example `nr1_rehearsal`.
2. **Lakehouse with schemas.** In the workspace, choose **New item → Lakehouse**, name it `rehearsal_lh` and tick
   **Lakehouse schemas**.
   - If the option is missing or you forget it, the notebook still works: set `SCHEMAS_ENABLED = False` in its setup
     cell, or write it with `--no-schemas`. The tables are then called `bronze_kunder` and so on.
   - The offline rehearsal assumes schemas.
3. **Upload the exports.** In the lakehouse, under **Files**, create the folder `connect`. Open it and choose
   **Upload → Upload folder** once for each of the five folders under `tests/fixtures/erp_csv_rehearsal/connect/`. Each
   table must end up in its own folder, for example `Files/connect/kunder/kunder.csv`. Upload the files as they are:
   do not open them in Excel and save them again, because that changes the encoding and the decimal commas.
4. **Import the load notebook.** In the workspace, choose **Import → Notebook → From this computer** and select
   `load_connect_files.ipynb`. Open the notebook and add `rehearsal_lh` as its **default lakehouse** in the explorer on
   the left.
5. **Check the parameters cell.** It should read `DELIMITER = ";"`, `ENCODING = "auto"` and `DECIMAL_COMMA = True`.
   Leave `TABLE_FORMAT = "delta"` as it is.
6. **Run all.** The last cell prints a summary as JSON. It holds counts, file names, times and reasons, never a value.
   Expected:
   - Every table shows `loaded` with its file and the row counts above, and `refused` is empty.
   - `kunder` shows `"read_as": "windows-1252"`.
   - `leveranser` is read from the .xlsx file, through `/lakehouse/default` with pandas. That mount is one of the three
     things never seen in Fabric.
7. **Run it again.** Every file now shows under `skipped` as "loaded before", and the row counts do not change.
8. **Look at the tables.** In the lakehouse, `bronze` should hold `kunder`, `artiklar`, `orderhuvud`, `orderrader`,
   `leveranser` and the notebook's own record `krusgraph_connect_files`. Open `artiklar` and check that artikelnr reads
   `000120`, not `120`. Open `kunder` and check that the names show å, ä and ö.
9. **Krusgraph, in the chat with the connector.** Run these one at a time and keep each answer:
   1. `list_sources(workspace="nr1_rehearsal")`: `rehearsal_lh` is listed.
   2. `plan_backend(workspace="nr1_rehearsal", source="rehearsal_lh", schema="bronze")`. Expected keys: kunder.kundnr,
      artiklar.artikelnr, orderhuvud.ordernr and leveranser.leveransnr (all K2), and orderrader (ordernr, radnr) (K5).
      Expected links, all R2: orderhuvud.kundnr → kunder, orderrader.ordernr → orderhuvud, orderrader.artikelnr →
      artiklar and leveranser.ordernr → orderhuvud.
   3. `validate_plan(… schema="bronze", detail="full")`. Expected: "Keys: 4 of 5 hold, 1 fails. Links: 2 of 4 hold, 2
      fail.", and the counts in the trap table above.
   4. `create_semantic_model(… schema="bronze", name="erp_model")`, dry run. Expected: 5 tables, 4 active relationships,
      a calendar table, `Total ordervarde` on orderhuvud and `Total belopp` on orderrader.
   5. `create_semantic_model(… dry_run=false)`. Then `create_report(workspace="nr1_rehearsal", model="erp_model",
      name="erp_report")` as a dry run, and again with `dry_run=false`.
   6. `verify_build(workspace="nr1_rehearsal", source="rehearsal_lh", schema="bronze", items={"semantic_model":
      "erp_model", "report": "erp_report"})`.
10. **Open the report** in the portal and check that the cards show figures.

Delta tables can take a moment to appear in the SQL analytics endpoint after the notebook has written them. If
`plan_backend` does not see the `bronze` tables yet, wait a minute and ask again.

## The fallback: the lakehouse's Load to Tables

If the notebook fails on the day and cannot be fixed within a few minutes, load the files by hand:

1. In the lakehouse, open `Files/connect/<table>/` and choose **Load to Tables → New table** on a CSV file.
2. Set the separator to `;` and tick that the first row is a header.
3. Do this once for each file.

This was **not tried** for this guide. On the day, watch these:

- the table may land in the default schema (`dbo`), not `bronze`. Then run the tools with `schema="dbo"`.
- the windows-1252 file may show å, ä and ö wrongly. If so, ask the customer for a UTF-8 export, or save that one
  file as UTF-8 before the upload.
- numbers with a decimal comma may come in as text. Text keeps the keys and links, but amounts in text cannot be
  summed in the semantic model.
- the .xlsx file is not a CSV. Ask for that table as CSV, or leave it out.

The keys, links and orphan counts work on text columns too, so `plan_backend` and `validate_plan` still answer the
day's main question.

## What to record

Copy this into your notes during the run. Write no customer data here. This rehearsal uses only the synthetic files.

| Step | Started | Took | Result (counts, names) | Error text, word for word |
| --- | --- | --- | --- | --- |
| Lakehouse created (with schemas?) | | | | |
| Upload of five folders | | | | |
| Notebook import + default lakehouse | | | | |
| First run: Spark session start | | | | |
| First run: whole notebook | | | per table: loaded / refused, read_as | |
| Second run (nothing loaded twice) | | | | |
| Tables visible in the SQL endpoint | | | | |
| list_sources / plan_backend | | | keys, links | |
| validate_plan | | | the summary line, the four traps | |
| semantic model dry run / create | | | | |
| report dry run / create | | | | |
| verify_build | | | | |

Also record:
- the Fabric runtime version the notebook ran on (shown in the workspace settings under Spark);
- whether `/lakehouse/default` existed for the Excel file;
- anything you had to change in the notebook.

A row that differs from the expected result above is a finding: open an issue without customer data, or note it for
the next round.

## What is verified, and how

**Offline only, 30 November 2026.** CI runs these on every push:

- `tests/test_b3_connect_files_spark.py` runs the committed notebook on the fixture files on a local PySpark, with
  parquet tables instead of Delta. CI's `notebooks` job runs it on PySpark 4.0.1 and 3.5.3 (the Spark line of Fabric
  Runtime 1.3). It checks that:
  - all five tables load with the types above, and bronze holds exactly the generated rows;
  - `kunder` is read as windows-1252;
  - the leading zeros and the quoted field are kept;
  - a comma as delimiter refuses every file with "the header holds ';' and not ','";
  - without the decimal comma the amount columns are refused with counts (ordervarde 120; a_pris 319 and belopp 319);
  - article numbers read as a number collide.
- `tests/test_nr1_erp_csv_rehearsal.py` runs the hosted server's own tools on the same rows: `plan_backend`,
  `validate_plan` with `detail="full"`, and the `create_semantic_model` and `create_report` dry runs. Only Fabric's
  REST API, the SQL endpoint (SQLite with the rows) and the tokens are replaced. The counts in this guide come from
  that test.

**Not verified anywhere yet:**
- the notebook on Fabric's own Spark runtime with Delta tables;
- that `Files/connect/...` resolves to the default lakehouse;
- the `/lakehouse/default` mount for the Excel file;
- the SQL endpoint seeing the new `bronze` tables;
- `list_sources`, the creating calls and `verify_build` on these tables;
- Load to Tables with these files.

The SQL that `validate_plan` sends was run on SQLite here, not on the SQL analytics endpoint.

### What the rehearsal changed and found

- **Fixed in the load notebook.** Spark 4 refuses the encoding name `windows-1252`. Such a file is now read as
  ISO-8859-1, and the 32 characters where the two encodings differ (€, typographic quotes, dashes) are put right.
  `ENCODING = "auto"`, the new default, reads each file as UTF-8 and falls back to windows-1252 when a byte is not
  UTF-8. One run can then load a UTF-8 file and a windows-1252 file side by side.
- **Fixed in the load notebook.** A file read with the wrong delimiter used to be refused as "a row has a different
  number of fields than the header". The reason now names the separator its header holds.
- **New.** `python -m fabric_backend.connect_files FOLDER` writes the notebook from the export files, for a customer
  who has no schema export.
- **Fixed in the engine (`infer.py`, K2).** `ordernr` in `orderrader` was taken as the order row's own key, because
  "order" begins the table's name. The link to `orderhuvud` was therefore never proposed, and the orphan row could not
  be counted. A line table with a line number (`radnr`) now gets the key (ordernr, radnr) (K5), and the link
  orderrader → orderhuvud (R2).
- **Found, not changed.** The report's default page shows row counts and units (`Total antal`), but no amount. The
  measures `Total belopp` and `Total ordervarde` are in the model. On the day, put one of them on a card by hand.
