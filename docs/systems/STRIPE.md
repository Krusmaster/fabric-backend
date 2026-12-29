<!-- written by tools/system_pages.py from fabric_backend/page_templates/systems/stripe.md: edit that file -->
# Stripe

Stripe gives amounts as whole numbers in the currency's smallest unit, so 125000 is 1,250.00 in kronor and 125,000 in yen, which
have no decimals. Dividing everything by 100 is right until the first yen payment.

**Kind:** Payments. **Keys:** `id` in every table, a text such as `pi_…` or `ch_…`. **Switch:** `KRUSGRAPH_SOURCE_CARDS3` (card, pack and payment links), `KRUSGRAPH_CARD_MASTERS` (the match).

One page of [the systems overview](../SYSTEMS.md); the same page is on the site at [krusgraph.com/docs/systems/stripe](https://krusgraph.com/docs/systems/stripe).

## From the system to Fabric items

```mermaid
flowchart LR
  S["Stripe"] --> P["A notebook or tool over the API"]
  P --> L["OneLake: tables in a lakehouse, named after the API's objects"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```

## The way into Fabric

- **No connector.** Stripe is not in [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview).
- **The API** (rule I7), read by a notebook in your own Fabric or a tool you already have. The key is yours: keep it in Azure Key
  Vault or a Fabric connection, never with Krusgraph.
- **Stripe's own export**, Data Pipeline. It writes Parquet files to Azure Blob Storage, Amazon S3 or Google Cloud Storage, and to Snowflake,
  Amazon Redshift, Databricks and BigQuery. Fabric is not on the list, so let it write to your Azure Blob Storage and reach the files with
  a shortcut: [Learn, Blob shortcut](https://learn.microsoft.com/en-us/fabric/onelake/shortcuts/create-blob-shortcut).
  - **Each run is the whole table again.** Read the latest run, never all of them together.
  - **Live and test data** are in `livemode` and `testmode`. A `coreapi_SUCCESS` file says that a run is complete.
  - **The files can be encrypted** with a PGP key of yours. Then they have to be decrypted before anything in Fabric reads them.
- **A file export** (I8) for a first try, such as the payout reconciliation report: put the files in a lakehouse's Files.

## Keys to expect

- Every table: `id`, a text that says what it is: `cus_` a customer, `pi_` a payment intent, `ch_` a charge, `po_` a payout.
- **From the API** the references have no suffix: `charges.customer`, `charges.payment_intent`, `refunds.charge`.
- **In the export's files** they end in `_id`: `charges.customer_id`, `refunds.charge_id`, `balance_transactions.source_id`. Payouts are rows of
  `transfers`, metadata is in tables of its own such as `charges_metadata`.
- `balance_transactions` has one row for everything that moves the balance, with `fee` and `net`.
- `invoices.number` is Stripe's own invoice number, a series beside the ERP's.

**Which payout a balance transaction went into**, for automatic payouts:

- From the API: list the balance transactions with the parameter `payout`, and keep the payout's id with each row. The object has no field for it.
- In the export: `balance_transactions.automatic_transfer_id`.
- In the payout reconciliation report: `automatic_payout_id`.

For manual and instant payouts Stripe cannot say which transactions are in them. `payouts.automatic` tells them apart.

## What Krusgraph knows

Behind `KRUSGRAPH_SOURCE_CARDS3`:

- **A source card**: the objects, the ways in, the traps and the questions to ask.
- **A pack** of 12 tables, with the API's names and the export's. The name rules alone find no link between the API's tables, because the
  references are called `customer` and `charge`.
- **Suggested sums** divided by what each row's currency has, for one currency at a time, without failed and void rows.

With the export's files:

- **Links.** The pack reads the names on Stripe's query pages: `charges.customer_id`, `refunds.charge_id`, `refunds.balance_transaction_id` and
  `balance_transactions.automatic_transfer_id`. Stripe does not publish a list of every column, so the name rules read the other references, such as
  `disputes.charge_id`.
- **Sums.** The amounts are in the smallest unit there too. With the switch on they are divided per currency, also in `transfers`. With it off
  they are not: divide first.
- **`balance_transactions.source_id`** names a charge, a refund or a payout. It is no link to the export's table `sources`, although a name rule can
  propose that: the check then shows rows that point at nothing.
- **`transfers`** also has a platform's transfers to connected accounts, if you use Stripe Connect. Keep them out of the payouts.

## Traps

Amounts:

- **The smallest unit is not always a hundredth.** Yen are divided by 1. ISK and UGX have no decimals and are still written with two, so they
  are divided by 100. The list is on [Stripe's page of currencies](https://docs.stripe.com/currencies).
- **Stripe's reports are in whole currency.** `gross`, `fee` and `net` in the payout reconciliation report, and `itemized_fees` in the export, are never
  divided.
- **A failed charge keeps its amount.** So does a payment intent that never succeeded.

What counts twice:

- **A refund** is in `charges.amount_refunded` and a row of `refunds`. Take off one of them.
- **A fee** is in `fee`, in `fee_details` and already out of `net`. Use one. A `stripe_fee` row is a fee of its own.
- **A dispute** is a balance transaction of `type` `adjustment`, and one more if you win and the money comes back. `disputes.amount` is what the
  customer disputes, not what was booked. `reporting_category` tells disputes from other adjustments.
- **The payout is a row in `balance_transactions` too.** Added with the rest it brings `net` to zero.

Documents:

- **A payout matches no invoice.** It is the sum of `net`, after fees and refunds. On the invented set 96,308.00 is paid out of
  97,500.00 in kronor and one yen payment.
- **A credit note is positive**, and a void one keeps its amount.
- **Stripe's invoices can be the same sales as the ERP's.** Count revenue in one place.

## Data products

Krusgraph drafts [every item it builds](https://krusgraph.com/docs/items) from the checked plan. What these tables carry: payments, refunds, fees and payouts.

With other systems, once a person has accepted the links:

- **The sale behind a payment**: `payment_intents.id` against the payment reference in [Odoo](ODOO.md) or
  [WooCommerce](WOOCOMMERCE.md).
- **One customer**, with `KRUSGRAPH_CARD_MASTERS`: by name and e-mail domain, which always go to a person. No organisation number was read on
  Stripe's customer.

## A first step

Two charges, one of them failed, and a refund of a charge that was never loaded. Save the four files:

`data/customers.csv`:

```csv data/customers.csv
id,name,metadata
cus_A1,Alpha AB,{}
cus_B2,Bravo AB,{}
```

`data/payment_intents.csv`:

```csv data/payment_intents.csv
id,amount,amount_received,currency,customer,status
pi_1,125000,125000,sek,cus_A1,succeeded
pi_2,30000,0,jpy,cus_B2,requires_payment_method
```

`data/charges.csv`:

```csv data/charges.csv
id,amount,currency,customer,payment_intent,balance_transaction,status
ch_1,125000,sek,cus_A1,pi_1,,succeeded
ch_2,30000,jpy,cus_B2,pi_2,,failed
```

`data/refunds.csv`:

```csv data/refunds.csv
id,amount,currency,charge,payment_intent,status
re_1,25000,sek,ch_1,pi_1,succeeded
re_2,9900,sek,ch_7,pi_1,succeeded
```

[Install the command](https://krusgraph.com/local) and run it with the switch on:

```bash
KRUSGRAPH_SOURCE_CARDS3=1 krusgraph plan --folder data --human
```

```text
source: 4 table(s) from data (schema data, 4 tables)
NEEDS A LOOK: 4 of 4 keys unique, 3 of 4 relationships hold without orphans
  key charges(id): unique in all 2 rows
  key customers(id): unique in all 2 rows
  key payment_intents(id): unique in all 2 rows
  key refunds(id): unique in all 2 rows
  payment_intents.customer -> customers: holds for all 2 rows with a value
  charges.payment_intent -> payment_intents: holds for all 2 rows with a value
  charges.customer -> customers: holds for all 2 rows with a value
  refunds.charge -> charges: 1 of 2 rows (50.0%) point at nothing
Counts and verdicts only, never a row value. Read-only.
```

The refund without its charge is a gap in the load. What came in, in kronor, is 1,250.00. The yen charge failed, and it was for
30,000 yen, not 300.

## Sources

- Stripe's Python library 17.2.0, API version 2026-12-16.endive, on [PyPI](https://pypi.org/project/stripe/17.2.0/) (MIT), read 28 December 2026. Facts were taken, no code.
- Stripe's documentation, read 29 December 2026: [the export's destinations](https://docs.stripe.com/data/access-data-in-warehouse),
  [its files](https://docs.stripe.com/data/access-data-in-warehouse/cloud-storage/file-organization) and [Azure Blob Storage](https://docs.stripe.com/data/access-data-in-warehouse/cloud-storage/azure-blob-storage),
  [the tables and their columns](https://docs.stripe.com/data/query-transactions), [disputes](https://docs.stripe.com/data/query-disputes-and-fraud-data),
  [Connect](https://docs.stripe.com/data/query-connect-data) and [what the schema does not promise](https://docs.stripe.com/data/schema), [payout reconciliation](https://docs.stripe.com/payouts/reconciliation),
  [its report](https://docs.stripe.com/reports/payout-reconciliation), [currencies](https://docs.stripe.com/currencies),
  [the balance transaction](https://docs.stripe.com/api/balance_transactions/object), [the refund](https://docs.stripe.com/api/refunds/object), [the dispute](https://docs.stripe.com/api/disputes/object)
  and [reporting categories](https://docs.stripe.com/reports/reporting-categories).
- Microsoft Learn: [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview), read 28 December 2026, and [Blob shortcut](https://learn.microsoft.com/en-us/fabric/onelake/shortcuts/create-blob-shortcut), read 29 December 2026.
- In the repository: [source cards 3](../SOURCE-CARDS-3.md), with the invented set, the answer key and the rules for the sums.
- Krusgraph is independent and not affiliated with Stripe.
