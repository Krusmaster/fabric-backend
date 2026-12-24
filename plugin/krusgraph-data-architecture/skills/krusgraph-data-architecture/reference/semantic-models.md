# Semantic models

A semantic model (Power BI, Fabric) sits on tables and lets people slice measures by dimensions. Its rules decide how
source tables must be prepared. The statements about Power BI and Direct Lake below are from Microsoft's public
documentation as listed under Sources; none of those pages could be opened when this file was written, and Direct
Lake changes often. Check the current page before a design depends on one of them.

## Contents

- One column per side
- The "one" side must be counted
- Filters flow one way
- One active path
- Measures on the right grain
- Dates
- Direct Lake
- Krusgraph
- Sources

## One column per side

- A relationship in a Power BI semantic model joins one column on each side.
- A composite key (SAP's MANDT + VBELN, BKPF's four columns) cannot be expressed as such a relationship. The usual
  answer is a combined key column: the key's parts joined into one text value, written into the table before the
  model reads it, with the same expression on both sides.
- Join the parts with a separator that no business key contains, or two different keys can give the same text
  (`1|23` and `12|3`). An empty part should make the combined value empty, not be skipped.
- Give both sides of a relationship the same data type in the tables. A number on one side and text on the other is
  the same key to a person and not to the model.
- A relationship that cannot be expressed should be listed as such, with the reason. A model that leaves it out
  silently answers some questions wrongly.

## The "one" side must be counted

- A one-to-many relationship says the key is unique on the "one" side. Count it before the relationship is declared.
- When the model reports duplicate values on the "one" side, find the rows: a key that is only unique within a
  client, a company or a year; rows per language or per validity period; deleted rows that landed too. Do not change
  the relationship to many-to-many to make the message go away. A many-to-many relationship repeats amounts the way a
  join that matches more than one row does.

## Filters flow one way

- By default a relationship filters from the "one" side to the "many" side: a customer filters its orders, an order
  header filters its items. It does not filter the other way.
- A measure on the header table (an order's header amount) is therefore not filtered by a dimension that hangs on the
  items (a product). Sliced by product it shows the same total on every row.
- Setting the relationship to filter both ways does not give the product's share either. It gives, per product, the
  whole amount of every order that holds the product, each order once. Those figures can add up to more than the
  total.
- An amount per product comes from the item table. Keep the header amount for questions at the header's grain.
- Filtering both ways also opens more than one path between tables. Keep it off unless a measure needs it, and then
  set it in the measure, not on the relationship.

## One active path

- Between two tables a model allows one active path. A second path (an order's ship-to and bill-to customer, both to
  the customer table) is kept inactive and used by a measure that names it (`USERELATIONSHIP` in DAX), or the
  dimension is loaded a second time under the role's name.
- Decide which role is the active one and say so in the model's description.
- An inactive relationship in a model says how reports filter by default. It does not say the link is wrong: the
  column still points at its table, and SQL on the same tables joins on it as on any other.

## Measures on the right grain

- A measure sums an amount over the rows of its own table. The same amount copied onto the item table counts once
  per item.
- A measure that sums across currencies gives a number with no meaning. Filter or convert by the currency column the
  system files name.
- Unit prices and list prices are prices, not amounts. Do not sum them. An amount that is not stored is quantity ×
  price per item row, summed afterwards (`SUMX` over the item table in DAX).
- A distinct count, an average and a ratio are not additive: define each as a measure over the rows, never as a
  column that is summed.
- A balance or stock level is summed across accounts or products, not across dates.

## Dates

- Use one date table with one row per day, without gaps, covering every date the facts hold, and mark it as the
  model's date table. Time comparisons (year to date, same period last year) assume it.
- A fact with several dates (order date, delivery date, invoice date) has several relationships to the date table;
  one is active and the others are roles, as above.

## Direct Lake

Direct Lake is a storage mode in which the model reads the Delta tables in OneLake directly instead of importing a
copy. What follows from that for the tables:

- **What the model needs must be in the table.** A calculated column or calculated table in the model cannot refer to
  the columns of a Direct Lake table. A combined key column, a cleaned code or a derived date therefore has to be
  written into the Delta table itself, for example by the silver step. (A preview of calculated columns for Direct
  Lake on OneLake has been reported; it was not verified for this file. Check before relying on either statement.)
- **A view is not a table.** Direct Lake reads Delta tables. Microsoft describes two variants. Direct Lake on SQL
  endpoints can answer a query through the SQL analytics endpoint instead (DirectQuery fallback), and does so for a
  SQL view; the query then runs at DirectQuery speed. Direct Lake on OneLake has no fallback and cannot use a view as
  a source. Logic that lives in a view should be written out as a table in gold.
- **Fallback hides problems.** With Direct Lake on SQL endpoints, a table over the capacity's limits (rows per table,
  files, model size; Microsoft calls them guardrails and lists them per capacity size) or security defined in the SQL
  endpoint also falls back to DirectQuery. The report still works and is slower. Find out which mode a query ran in
  before blaming the model.
- **The model reads a version of the table.** A Direct Lake model points at the version of each Delta table it was
  last refreshed to (Microsoft calls this framing); a refresh moves the pointer and copies no data. With automatic
  updates on, the model follows each new commit. A pipeline that rewrites several tables one after another can then
  be read half-done. For such a pipeline, turn automatic updates off and refresh the model as the pipeline's last
  step.
- **Columns are loaded when they are used.** A column that no query touches is not loaded into memory. A wide table
  costs less than in an import model, but the first query on a cold column waits for it.

## Krusgraph

Krusgraph's silver notebook draft writes one combined key column per composite key and per composite link, and its
semantic model draft relates the tables on those columns when the model reads the silver layer. This is built and
tested on Krusgraph's synthetic SAP sample, not run on an SAP system.

## Sources

None of these pages could be opened from the writing session of 30 November 2026 (the host was not reachable); they
are cited from public knowledge and from that day's web search results, and are unverified.

- Microsoft Learn, "Direct Lake overview": https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-overview
  (the two variants; calculated columns and tables cannot refer to columns of Direct Lake tables; guardrails).
- Microsoft Learn, "How Direct Lake works": https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-how-it-works
  (framing, automatic updates, DirectQuery fallback only for Direct Lake on SQL endpoints, column loading).
- Microsoft Learn, "Model relationships in Power BI Desktop":
  https://learn.microsoft.com/en-us/power-bi/transform-model/desktop-relationships-understand (one column per side,
  cross-filter direction, active and inactive relationships, many-to-many).
- Microsoft Learn, "Create date tables in Power BI Desktop":
  https://learn.microsoft.com/en-us/power-bi/guidance/model-date-tables (the date table).
