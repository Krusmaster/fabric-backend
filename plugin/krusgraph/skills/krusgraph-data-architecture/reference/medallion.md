# Medallion layers: bronze, silver, gold

## Bronze: as it landed

- Bronze holds the source tables as the extract or the mirror wrote them: the same rows, the same columns, the system's
  own names and formats.
- Nothing is cleaned in bronze. It is the evidence that later layers are checked against.

## Silver: checked on the keys

Silver holds one clean copy of each source table. What makes it clean is counted, not assumed:

- **Rows without a key** are set aside, not dropped silently.
- **Rows that share a key** are reduced to one only when the key is known to hold: declared by the source, confirmed
  by a person, or counted unique on the rows. A key guessed from names keeps every row, because two identical-looking
  rows can be two real events.
- **References that find no row** in their parent table are set aside with the reason. An empty reference stays: it
  means "unknown", not "wrong".
- **Formats** are made comparable where joins need it (leading zeros, trimmed text), and the rule is written down.
- A composite key can be written as one combined key column, so that later layers that relate tables on one column
  per side can use it.

Rows that are set aside go to a quarantine table with the table, the rule and the reason, and are counted on every
run. A number in silver can then be explained: so many rows in bronze, so many set aside, for these reasons.

## Gold: a stated grain for a stated question

- Gold holds facts and dimensions at the grain a report or an application needs, built from silver.
- Each gold table states its grain. Amounts are summed at their own grain before tables are combined.
- Gold is where business rules live (which document types count as revenue, which ledger is reported), each written
  once and named.

## What belongs where

| Question | Layer |
| --- | --- |
| Is this what the source sent? | Bronze |
| Is the key unique, does the reference find its row? | Silver |
| What is revenue per customer and month? | Gold |
