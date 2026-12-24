# Table and column descriptions in the lakehouse

Round DESC1, 22 December 2026 (round 1). Status: a draft. Krusgraph writes a notebook; you read it and run it. Krusgraph
does not create the notebook in Fabric, does not run it and writes nothing to Fabric or OneLake. The notebook has been
run in the tests against a stand-in for Spark, not yet in a Fabric workspace.

## Why

A lakehouse table and its columns can carry a comment. Fabric shows it in the lakehouse's table view, and the OneLake
catalog and a data agent can read it. `data_dictionary` already writes, by fixed rules, what the plan knows about each
table and column, but that text stayed in a Markdown file. With `comments=true` the same text comes back as a notebook
that puts it on the tables.

## How to get it

`data_dictionary` with `comments=true` (hosted tool; same `workspace`, `source`, `schema`, `keys`, `confirmed` and
`tables` as without it). The answer holds:

- `notebook`: the notebook in Fabric's Git format (`notebook-content.py`), to import or paste into a notebook attached to
  the lakehouse;
- `descriptions`: one entry per table and per column with something to say: `table`, `column` (none for the table),
  `text`, `rules` (the rules behind the text) and `personal` (the privacy rule that flagged the column, if any);
- `counts`, `left_out_tables` (tables left out to keep the answer small; pass `tables` to draft them next), `summary`
  and `next`.

In Python: `fabric_backend.descriptions.notebook(plan, source, schema)` and `descriptions.texts(plan)`.

## What the texts say

Only what the plan's rules give; no text is written by an AI model and nothing is guessed about business meaning.

- A table: its key and rule (or "No key found (rule K3)"), its role from the graph analysis (fact, dimension, bridge),
  its subject area, the tables it refers to and the tables that refer to it, and one sentence saying Krusgraph wrote it
  from the names.
- A column: "Key of orders (rule K2)." or "Part of the key order_id+line_no of order_items (rule K5).", "Refers to
  customers.customer_id (rule R1).", and the text a landed SAP text table or a declared rules file gives the column (as
  in `data_dictionary`, marked with where it is declared). A column with none of these gets no comment.
- A column that looks like personal data by name (rules P1 to P6 in `fabric_backend/privacy.py`) gets only its neutral description: its key and reference, and "Looks like personal
  data by name: an e-mail address (rule P2)." A declared text is left out for it, and no row value is ever part of a
  text.

Every text is one line (newlines and runs of spaces become one space) of at most 1 024 characters, Krusgraph's own cap;
a longer text is cut and ends with "…". The same input gives the same notebook, byte for byte.

## What the notebook does

1. A parameters cell: `WRITE = False` and `USE_SCHEMA = True` (set it to `False` for a lakehouse without schemas).
2. `DESCRIPTIONS`: the texts as a Python list, one line per table or column, with the rules.
3. For each table it runs `DESCRIBE TABLE EXTENDED` once (metadata, no rows) and reads the table's comment and its
   columns' comments.
4. A table or column that already has a comment is kept as it is: the notebook never overwrites a comment. A table or
   column that is not there is skipped; nothing is created.
5. With `WRITE = False` it changes nothing and prints each statement it would run. With `WRITE = True` it runs, as you
   and with your permissions:
   - `ALTER TABLE <name> SET TBLPROPERTIES ('comment' = '<text>')` for a table;
   - `ALTER TABLE <name> ALTER COLUMN <column> COMMENT '<text>'` for a column.
6. It prints the counts: set, would set, kept, not found.

Each statement sets one comment to one fixed text, so running it twice gives the same result; and a second run keeps
every comment the first one set. Names are quoted with backticks (a backtick in a name is doubled) and texts are Spark
SQL string literals (a backslash and a single quote are escaped).

Run it once as it is, read what it would set, then set `WRITE = True` and run it again.

## The data agent

`create_data_agent` already tells the agent each table's key and grain and the joins with their rules. Since DESC1 its
data source instructions also carry a section "Column descriptions (declared)" with the column texts a landed SAP text
table or a declared rules file gives, columns flagged as personal data left out. It is the first section cut when the
instructions would pass their budget. A plan without declared texts gets exactly the instructions it got before. The
tool's parameters and listing are unchanged.

Next step, not built: Fabric's data agent also takes descriptions per schema element. When its API for them is
documented, the same `descriptions.texts` can fill them.

## Round 2: writing through OneLake (a later decision)

OneLake has an API for extra table metadata (preview). Writing the same texts through it, after a dry run that shows
what is there now and what would be there, never over an existing description, is round 2. It needs a reading of the
permission that API asks for, and whether the app already has it. Whether to build it is the founder's later decision;
until then Krusgraph stops at the notebook draft.

## Limits

- The statements follow Spark SQL and Delta Lake syntax; they have not been run in a Fabric workspace yet.
- A comment set by the notebook is a Delta table property; what the lakehouse's table view, the OneLake catalog and the
  SQL analytics endpoint show of it is Fabric's.
- The local stdio server's `data_dictionary` does not have `comments` yet; use the library function.
- `validate=true` does not change the texts: they carry rules, not counts.
