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

## Pictures in binary columns as image columns

*Round BIN2, 23 December 2026. Behind the operator switch `KRUSGRAPH_BIN2` (off by default; off, every answer is as
before). Unit-tested and run on a local PySpark 3.5.3 and 4.0.1; not run in Fabric yet ([LIVE-TEST.md](LIVE-TEST.md)).*

With `KRUSGRAPH_BIN2=1`, the gold notebook (`gold_views_draft`, `create_gold_views`, and the gold views a model on gold
reads) adds a text column `<column>_image` for each binary column a gold view carries, such as `products_photo_image` on
a fact view next to the `products_photo` it carries from the products table (`fabric_backend/image_columns.py`). The
value is a data URI, `data:image/<format>;base64,<base64>`. The format is read from the first bytes: JPEG (`FF D8 FF`),
PNG (`89 50 4E 47`), GIF (`47 49 46 38`) and BMP (`42 4D`). WEBP is not read: Learn's Image URL page does not list it, so a WEBP picture is
NULL until a live test shows a report draws one. The expression uses
Spark SQL's own functions (`SUBSTRING`, `HEX`, `BASE64`, `OCTET_LENGTH`, `CONCAT`), with no UDF, which a materialized
lake view does not allow. A value that is no such picture is NULL, not an error.

The semantic model takes each `<column>_image` text column that sits next to a binary column of the same name as a
string column with `dataCategory: ImageUrl`, so a table, a matrix, a slicer or a multi-row card shows the picture. The
binary column stays out of the model (BIN1). The dry runs say which binary columns get an image column
(`image_columns` in the gold answer and in the model's summary, and a line in the notebook and in `README.generated.md`):
"Values that are not JPEG, PNG, GIF or BMP pictures, or longer than 32,000 characters as a data URI, are left
empty". Which values those are cannot be known before the notebook runs.

**The length limit is 32,000 characters.** What Learn says (read on 23 December 2026):

- [Direct Lake overview](https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-overview) (updated
  17 December 2026), Considerations and limitations, for both Direct Lake modes: "The length of string column values is
  limited to 32,764 Unicode characters."
- [Data types in Power BI](https://learn.microsoft.com/en-us/power-bi/transform-model/desktop-data-types) (updated
  7 October 2026), Text type: "The practical maximum limit for string length is approximately 32,000 Unicode
  characters, based on Power BI's underlying Power Query engine".

The two pages disagree by 764 characters; Krusgraph takes the lower, so a value fits under both. A data URI of 32,000
characters holds a picture of about 23,980 bytes. A larger picture is left empty in the image column. Splitting one
picture over several text columns, which a report would join again, is a possible later step and is not built.

Also on Learn, and not tried in Fabric:

- [Display images in a table, matrix, or slicer](https://learn.microsoft.com/en-us/power-bi/create-reports/power-bi-images-tables)
  (updated 20 November 2026) sets the column's Data category to Image URL and says "The image needs to be in one of these
  file formats: BMP, JPG, JPEG, GIF, PNG, or SVG." The page speaks of URLs and does not mention data URIs, and WEBP is not
  in its list. Whether a report shows a data URI is what the live test has to show; WEBP is left out until then.
- [Data types in Fabric Data Warehouse](https://learn.microsoft.com/en-us/fabric/data-warehouse/data-types) (updated
  1 December 2026): a Delta `STRING` column is `varchar(8000)` in a lakehouse's SQL analytics endpoint. A Direct Lake
  model on a materialized lake view reads the Delta table; a T-SQL query on the endpoint sees the column as
  `varchar(8000)`.
- [BASE64_ENCODE](https://learn.microsoft.com/en-us/sql/t-sql/functions/base64-encode-transact-sql) (updated
  19 October 2026) applies to the SQL analytics endpoint and the Warehouse, so a T-SQL view could build the same text.
  The Direct Lake overview says a Direct Lake on OneLake table cannot be based on a non-materialized SQL view, and Direct
  Lake on SQL falls back to DirectQuery for one. So the image column is built in the gold notebook only; the silver
  notebook and `create_views` are not changed.
