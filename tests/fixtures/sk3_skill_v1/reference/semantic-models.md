# Semantic models

A semantic model (Power BI, Fabric) sits on tables and lets people slice measures by dimensions. Three of its rules
decide how source tables must be prepared.

## One column per side

- A relationship in a Power BI semantic model joins one column on each side.
- A composite key (SAP's MANDT + VBELN, BKPF's four columns) cannot be expressed as such a relationship. The usual
  answer is a combined key column: the key's parts joined into one text value, written into the table before the
  model reads it, with the same expression on both sides.
- Join the parts with a separator that no business key contains, or two different keys can give the same text
  (`1|23` and `12|3`). An empty part should make the combined value empty, not be skipped.
- In Direct Lake mode a model cannot add a calculated column, so the combined column must exist in the table itself,
  for example written by the silver step.
- A relationship that cannot be expressed should be listed as such, with the reason. A model that leaves it out
  silently answers some questions wrongly.

## One active path

- Between two tables a model allows one active path. A second path (an order's ship-to and bill-to customer, both to
  the customer table) is kept inactive and used by a measure that names it.
- Decide which role is the active one and say so in the model's description.

## Measures on the right grain

- A measure sums an amount over the rows of its own table. A header amount summed over a model filtered through items
  counts once per header, as it should; the same amount copied onto the item table counts once per item.
- A measure that sums across currencies gives a number with no meaning. Filter or convert by the currency column the
  system files name.
- Unit prices and list prices are prices, not amounts. Do not sum them.

## Krusgraph

Krusgraph's silver notebook draft writes one combined key column per composite key and per composite link, and its
semantic model draft relates the tables on those columns when the model reads the silver layer. This is built and
tested on Krusgraph's synthetic SAP sample, not run on an SAP system.
