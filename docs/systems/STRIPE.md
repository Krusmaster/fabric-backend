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
- **Stripe's own export** exists as a product. Where it can write and what its tables are called was not read. If it writes to Azure
  Blob Storage, a shortcut can reach the files: [Learn, Blob shortcut](https://learn.microsoft.com/en-us/fabric/onelake/create-blob-shortcut).
- **A file export** (I8) for a first try: put the files in a lakehouse's Files.

## Keys to expect

- Every table: `id`, a text that says what it is: `cus_` a customer, `pi_` a payment intent, `ch_` a charge, `po_` a payout.
- The references have no suffix: `charges.customer`, `charges.payment_intent`, `refunds.charge`.
- `balance_transactions` has one row for everything that moves the balance, with `fee` and `net`.
- `invoices.number` is Stripe's own invoice number, a series beside the ERP's.

## What Krusgraph knows

Behind `KRUSGRAPH_SOURCE_CARDS3`:

- **A source card**: the objects, the ways in, the traps and the questions to ask.
- **A pack** of 11 tables. The name rules alone find no link here, because the references are called `customer` and `charge`.
- **Suggested sums** divided by what each row's currency has, for one currency at a time, without failed and void rows.

## Traps

- **The smallest unit is not always a hundredth.** Yen are divided by 1 and Kuwaiti dinars by 1,000.
- **A failed charge keeps its amount.** So does a payment intent that never succeeded.
- **A payout matches no invoice.** It is the sum of `net`, after fees and refunds. On the invented set 96,308.00 is paid out of
  97,500.00 in kronor and one yen payment.
- **The payout is a row in `balance_transactions` too.** Added with the rest it brings `net` to zero.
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
id,name,email,metadata
cus_A1,Alpha AB,info@alpha.example,{}
cus_B2,Bravo AB,info@bravo.example,{}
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

## Not read, not tried

- Stripe's documentation site was refused when this page was written. Not read: the export's places and table names, and Stripe's own list
  of currencies without two decimals. The list used comes from Odoo's source, so check one known payment per such currency.
- No field was found that says which payout a balance transaction went into. The API lists them per payout, for automatic payouts.
- Not yet tried live.

## Sources

- Stripe's Python library 17.2.0, API version 2026-12-16.endive, on [PyPI](https://pypi.org/project/stripe/17.2.0/) (MIT), read 28 December 2026. Facts were taken, no code.
- Microsoft Learn: [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) and [Blob shortcut](https://learn.microsoft.com/en-us/fabric/onelake/create-blob-shortcut), read 28 December 2026.
- In the repository: [source cards 3](../SOURCE-CARDS-3.md), with the invented set, the answer key and the rules for the sums.
- Krusgraph is independent and not affiliated with Stripe.
