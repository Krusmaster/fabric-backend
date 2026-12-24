# Totals that double

## Contents

- Why a total doubles, how to see it, what to do
- A chain of joins, hop by hop
- Two paths to the same table
- Counts and averages go wrong the same way
- Amounts that are not stored, and prices
- Balances and stock
- Currencies and units
- Signs and ledgers

## Why a total doubles

A sum is too high for one of two reasons, and both come from joining before summing:

1. **A header amount summed over item rows.** The amount lives on the header (an order's net value, an opportunity's
   amount, an invoice total). Joining the header to its items repeats the header row once per item, and a sum over
   the join counts the header amount once per item.
2. **A join that matches more than one row.** The reference is not unique on the other side: a join on part of a
   composite key, a master table with several validity periods or language rows, a partner table with several roles
   per document. Every matching row repeats the amount.

Some systems keep the same amount at two levels. SAP keeps a net value on the sales order header (VBAK.NETWR) and on
each item (VBAP.NETWR); Salesforce keeps Opportunity.Amount as the total of the opportunity's line items
(`sap-order-to-cash.md`, trap `amount_levels`; `salesforce.md`, trap `sf_rollup_amounts`). Summing both levels, or
the header over the lines, counts the same money twice.

## How to see it

- Sum the amount on its own table, then sum it again after the join. If the two differ, the join repeats rows.
- Count the rows per reference on the other side of the join. More than one row for any reference means the join can
  multiply.
- Check that each amount column is read at the level the system files give for it (header, item, schedule line).

## What to do

- Sum each amount at its own grain first, grouped by the key you will join on, and join the result.
- Take a header amount from the header table, an item amount from the item table. Do not take both into one sum.
- Before joining a table that has several rows per business key (texts per language, addresses per version, periods
  per validity), filter it to one row per key: one language, the standard version, the period valid on the date.
- Two fact tables are never joined to each other directly. Sum each to a shared grain (a customer, a month) and bring
  them together through the dimensions they share.
- A filter does not need a join. "Orders that have at least one item above a value" is a condition on the order
  (`EXISTS`, `IN`), and the order's amount is then summed once. Joining the items in to filter repeats the order.

## A chain of joins, hop by hop

A question that crosses three or four tables is a chain of joins. Check it hop by hop:

- Each hop has a direction. From an item to its order, from an order to its customer: many rows find one row, and
  the row count stays the same. From a customer to its orders, from an order to its items: one row finds many, and
  every amount to the left of the hop is repeated.
- A chain whose hops all go from many to one, starting at the table that holds the amount, is safe. Start the chain
  at the table at the finest grain and walk towards the dimensions.
- One hop that goes from one to many is enough to multiply. Sum before that hop, or do not cross it.
- Count the rows after each hop while building the query. The count should stay at the row count of the table that
  holds the amount.

## Two paths to the same table

Two tables can be reached from each other in more than one way, and the ways answer different questions:

- **The row's own reference.** An order carries the address it was shipped to. One order finds one address.
- **A shared parent.** The order and the address both point at a customer. Joining them on the customer gives every
  address of the order's customer, once each: the order is repeated once per address, and so is its amount.

When there are two paths to a table, follow the row's own reference for the question about that row ("shipped to",
"billed to", "the item's product"). The path through a shared parent answers another question ("every address this
customer has") and repeats rows. If both paths look right, say which one was used and why; if the question does not
decide it, ask.

## Counts and averages go wrong the same way

- **Count the thing, not the joined rows.** After a join to items, `COUNT(*)` counts items. Orders are counted with
  `COUNT(DISTINCT order key)`, customers with `COUNT(DISTINCT customer key)`, or by counting on the table whose rows
  are the thing, before the join.
- **A distinct count is not additive.** Customers per month do not add up to customers per year; a customer who buys
  in two months counts once in the year. Count again at each level; do not sum the counts.
- **An average is taken at the grain of the thing averaged.** An average over the item rows is not an average per
  order: an order with three items weighs three times. For an average order value, sum the amount and divide by the
  number of orders (`COUNT(DISTINCT order key)`), or sum per order first and average the sums.
- **A ratio is the ratio of two sums**, each taken at its own grain, not the sum or the average of row-level ratios.
- **Rows that are missing count too.** "Average per customer" over the customers who bought is not the average over
  all customers. Say which, and take the divisor from the table that holds them all.

## Amounts that are not stored, and prices

- Some sources store no amount on the item: the item has a quantity, and the price sits on another table (a
  product, a price list, a condition). The amount is then quantity × price, worked out per item row and summed
  afterwards. Sum of quantity times sum of price is another number.
- A price is not an amount. A list price or unit price joined to the items is repeated on every item that names the
  product; summing it gives a number with no meaning. Sum a price only on its own table, and say what the sum is for.
- A price can change. If the price table has a validity period or the price is a list price, the amount worked out
  from it is "at list price" or "at the price valid on the date", not what was invoiced. Say which.
- A rate and a value are different columns in some systems (`sap-finance.md`, trap `rate_vs_value`). Sum values.

## Balances and stock

A balance or a stock level is a state at a point in time, not an event. It can be summed across accounts or products
on one date; it cannot be summed across dates. Over time, take the value at the end of the period, or an average, and
say which.

## Currencies and units

- An amount is only comparable with amounts in the same currency. The system files name each amount's currency
  column. Sum per currency, or convert first and say which rate and date were used.
- Quantities have units (a unit of measure column). Summing quantities across units gives a number with no meaning.

## Signs and ledgers

- Some systems store amounts unsigned with a debit or credit flag (SAP's BSEG with SHKZG), others signed (SAP's
  ACDOCA). Apply the flag before summing (`sap-finance.md`, trap `signs`).
- SAP's universal journal (ACDOCA) holds a row per ledger. Filter to one ledger before summing, or each posting counts
  once per ledger (`sap-finance.md`, trap `ledger`).
- Returns, credit memos and reversals can be rows of their own with positive amounts and a type that says they
  subtract. Check how the source marks them before adding everything up.

The SAP and Salesforce statements in this file are written out with their public sources in the system file and trap
named in brackets.
