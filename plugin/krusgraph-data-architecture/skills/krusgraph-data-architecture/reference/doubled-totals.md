# Totals that double

## Why a total doubles

A sum is too high for one of two reasons, and both come from joining before summing:

1. **A header amount summed over item rows.** The amount lives on the header (an order's net value, an opportunity's
   amount, an invoice total). Joining the header to its items repeats the header row once per item, and a sum over
   the join counts the header amount once per item.
2. **A join that matches more than one row.** The reference is not unique on the other side: a join on part of a
   composite key, a master table with several validity periods or language rows, a partner table with several roles
   per document. Every matching row repeats the amount.

Some systems keep the same amount at two levels. SAP keeps a net value on the sales order header (VBAK.NETWR) and on
each item (VBAP.NETWR); Salesforce keeps Opportunity.Amount as the total of the opportunity's line items. Summing both
levels, or the header over the lines, counts the same money twice.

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

## Currencies and units

- An amount is only comparable with amounts in the same currency. The system files name each amount's currency
  column. Sum per currency, or convert first and say which rate and date were used.
- Quantities have units (a unit of measure column). Summing quantities across units gives a number with no meaning.

## Signs and ledgers

- Some systems store amounts unsigned with a debit or credit flag (SAP's BSEG with SHKZG), others signed (SAP's
  ACDOCA). Apply the flag before summing.
- SAP's universal journal (ACDOCA) holds a row per ledger. Filter to one ledger before summing, or each posting counts
  once per ledger.
