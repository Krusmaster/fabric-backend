# Is it still Direct Lake?

*Round DLK1, 22 December 2026. Behind the operator switch `KRUSGRAPH_DLK1` (off by default); not run in Fabric yet
([LIVE-TEST.md](LIVE-TEST.md)).*

With the operator switch `KRUSGRAPH_DLK1=1` (off by default; off, both answers are as before), the `create_semantic_model` dry run and the semantic model's line in `verify_build` carry a `direct_lake` section (`fabric_backend/direct_lake.py`). It says "Direct Lake, no blocker" when nothing Krusgraph can see keeps the model out of Direct Lake (the synthetic shop sample), and otherwise names each cause as a warning:

- `view`: a table reads a view in the SQL analytics endpoint (one read of `INFORMATION_SCHEMA.TABLES`). Direct Lake on SQL answers it through DirectQuery.
- `calculated_column` or `calculated_table`: a calculated column on a Direct Lake table, or a calculated table that references one. Direct Lake on SQL does not support them. The calendar Krusgraph drafts references no Direct Lake table and is allowed.
- `rows_guardrail`: a table's rows, as the plan counted them, are over the rows limit of some capacity SKUs. The SKU is not read (it needs `Capacity.Read.All`), so every SKU's limit is shown.
- `not_framed` (in `verify_build` only): the model was never refreshed.

After the build, `verify_build` reads the model's Direct Lake behavior from `definition/model.tmdl` (`directLakeBehavior`; absent means Automatic, which falls back to DirectQuery without an error) and shows it. The section also gives a line to copy that sets `directLakeBehavior: directLakeOnly` while you test, so a fallback fails instead of passing unseen. Krusgraph never changes the model.

Not checked, and said so in the answer: row-level security, dynamic data masking and object-level security set in the SQL analytics endpoint (Krusgraph reads no security policy), and Parquet files and row groups per table. Sources: [Direct Lake overview](https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-overview), [How Direct Lake works](https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-how-it-works), [DirectLakeBehavior](https://learn.microsoft.com/en-us/dotnet/api/microsoft.analysisservices.tabular.directlakebehavior). The two Learn pages disagree on two points: object-level security in the endpoint (an error in the overview, a fallback in How Direct Lake works) and the scope of a guardrail (per query in the overview, the whole model in How Direct Lake works). Krusgraph follows the stricter reading: one table over the limit keeps the whole model out of Direct Lake.

## Binary columns are left out

*Round BIN1, 23 December 2026. Always on: a model with a binary column can never be created in Direct Lake.*

Every semantic model Krusgraph writes (`semantic_model_draft`, `create_semantic_model`, the Krusgraph item's Create, and the
model on gold views) leaves out each column the model would type as `binary`: SQL's `binary`, `varbinary` and `image`, and
Delta's `binary`, on fact and dimension tables alike (`fabric_backend/direct_lake_columns.py`). A key or a relationship on
such a column is left out too, with the reason. The dry run says which, in the summary's `binary_columns_left_out` and in
`README.generated.md` under Decisions to check: "Binary columns are not allowed in a Direct Lake table; Krusgraph left out:
table.column, ...". A model without binary columns is as before.

Source: the [Direct Lake overview](https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-overview) (last
updated 25 November 2026) says "Binary and GUID semantic types are also unsupported. You must convert these data types
into strings or other supported data types." Fabric's create refuses a binary column with HTTP 400 ("Column '...' with
binary data type is not allowed in Direct Lake table '...'"). Learn says to convert; Krusgraph leaves the column out and
says so, because turning the bytes into text (a file name or a URL in a gold view) is a decision about the data. GUID is
not changed: a Delta table has no GUID type, so such a column reaches the model as a string. Not run in Fabric yet
([LIVE-TEST.md](LIVE-TEST.md)).
