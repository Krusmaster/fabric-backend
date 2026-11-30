# Star schema

## Facts and dimensions

- A fact table has one stated grain (one order item, one invoice line, one journal line) and holds the amounts and
  quantities measured at that grain, with a reference to each dimension.
- A dimension table has one row per key (one customer, one product, one date) and holds the attributes people filter
  and group by.
- Decide the fact's grain before choosing its columns. A header amount does not belong on an item-grain fact table
  unless it is allocated to the items by a stated rule.
- Keep each dimension's key unique. Count it: a dimension with two rows for one key multiplies every fact row that
  points at it.
- Give every fact row a dimension row to point at. A reference that is empty or finds no row is kept and pointed at
  an "unknown" member, so that the fact's amount stays in the total. Dropping such rows in an inner join lowers the
  total without a message.

## What can be summed

- **Additive**: an amount or a quantity of events (sales, postings). It sums across every dimension.
- **Summed across some dimensions only**: a balance, a stock level, a head count. It sums across accounts or products
  on one date, not across dates.
- **Never summed**: a price, a rate, a percentage, an average, a distinct count. Store the parts (the two sums of a
  ratio, the key for a distinct count) on the fact and work the figure out when it is asked for.

## Roles: one dimension, several meanings

One order can point at several customers: the sold-to, ship-to, bill-to and payer parties (SAP keeps them as partner
functions; other systems as separate reference columns). Each is a separate relationship from the fact to the same
customer dimension. Name each role. A report that filters "customer" must say which role it means. SAP's partner
functions are in `sap-order-to-cash.md` (table VBPA, trap `partners`).

A role column is the row's own reference: the order's ship-to party is the one the order names, not every address or
partner its customer has. Joining through the customer instead repeats the order once per address.

## History

- A master table can keep a validity period per row (valid from, valid to). Joining a fact to such a table needs the
  period that holds on the fact's date, or the fact matches every period.
- A dimension that should show attributes as they were at the time of the fact keeps one row per version, with a
  surrogate key per version; a dimension that shows the current state keeps one row per business key. Say which one a
  model uses.

## Many-to-many

- A fact can relate to many rows of another table and that table to many facts (an opportunity with several contact
  roles, a document with several partners). Such a relationship needs a bridge table with one row per pair.
- Through a bridge, an amount is repeated once per pair. A total over the bridge is not the sum of the facts. Report
  it per member, or allocate the amount by a stated rule, and say which.

## From source tables to a star

- Source systems are normalised: a header table, an item table, a schedule line table, texts in a separate table.
  The star flattens the dimensions and keeps the facts at one grain.
- Carry the source keys into the star so that a number can be traced back to its rows.
