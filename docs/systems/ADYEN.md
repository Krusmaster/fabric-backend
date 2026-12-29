<!-- written by tools/system_pages.py from fabric_backend/page_templates/systems/adyen.md: edit that file -->
# Adyen

Adyen reports a payment as events: the authorisation, the capture and a refund are three messages, each with a positive amount.
Add them up and one sale counts two or three times. Take one kind of event at a time, and the fees and the payout from the settlement report.

**Kind:** Payments. **Keys:** `pspReference` with `eventCode`, which you give: the plan proposes none. **Switch:** `KRUSGRAPH_SOURCE_CARDS3` (card and payment links).

One page of [the systems overview](../SYSTEMS.md); the same page is on the site at [krusgraph.com/docs/systems/adyen](https://krusgraph.com/docs/systems/adyen).

## From the system to Fabric items

```mermaid
flowchart LR
  S["Adyen"] --> P["A notebook or service that lands the webhook"]
  P --> L["OneLake: tables in a lakehouse, with names you choose"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```

## The way into Fabric

- **No connector.** Adyen is not in [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview).
- **The standard webhook** (rule I7), received by a service of yours and landed as one row per item. A webhook is not a table: the
  names `notification_items`, `amount_value` and `amount_currency` on this page are Krusgraph's own, so land it so, or rename.
- **The Settlement details report** (I8), a CSV file per payout batch and merchant account. A `REPORT_AVAILABLE` event says when it is
  ready and where it is. Put the files in a lakehouse and load them to one table, `settlement_details`, with the first row as
  column names: [Learn, Load to tables](https://learn.microsoft.com/en-us/fabric/data-engineering/load-to-tables). `Net Credit (NC)`
  then gets underscores where a name cannot have a space or a bracket, and Krusgraph reads either.

## Keys to expect

- `notification_items`: `pspReference` with `eventCode`. A `REFUND_FAILED` has the same `pspReference` as its `REFUND`, so the
  reference alone is not enough.
- `originalReference`: the `pspReference` of the payment that a capture, refund or chargeback belongs to.
- `merchantReference`: what your own system sent, an order or invoice number.
- `settlement_details`: Adyen names no column that is unique per row, so load a batch once and in full.
- **The two references change places.** In the report `Psp Reference` is the payment and `Modification Reference` the capture, refund or
  chargeback. In the webhook those are `originalReference` and `pspReference`.

## What Krusgraph knows

Behind `KRUSGRAPH_SOURCE_CARDS3`:

- **A source card**: the webhook's fields, the report's columns, the traps and the questions to ask.
- **A suggested sum** for the webhook, divided by what each row's currency has, for one `eventCode` and one currency at a time, without
  refused events.
- **Suggested sums** for the report, per currency and without the payout's own row, so that net credits less net debits are the payout.
- **Links to the sale** by reference, in both directions, read on the authorisations, counted on the rows and accepted by a person.

## Traps

In the webhook:

- **Every amount is positive**, a refund's and a chargeback's too.
- **The smallest unit.** 5000 is 50.00 in euro, 5,000 in yen and 5.000 in Kuwaiti dinars.
- **Adyen counts some decimals its own way**, and says to follow its table and not ISO 4217: CLP and ISK have two, CVE and IDR none.
- **The same event can arrive twice**, with the same `eventCode` and `pspReference` and another `eventDate`. Keep the latest.
- **A refused authorisation keeps its amount.** `success` is the text `false`.
- **`success` on a `REFUND` is not the end.** The refund was accepted and sent. A `REFUND_FAILED` or `REFUNDED_REVERSED` can still follow.
- **No event says that a payment was settled.** That is in the report.
- **`merchantReference` is yours.** It is as good as what your system sends, and nothing makes it unique.

In the settlement report:

- **Amounts have decimals here.** 100.00 is a hundred. Divide nothing.
- **The payout is a row of its own batch**, `Type` `MerchantPayout`. With it the batch adds up to zero.
- **The fees are already in the net.** `Commission (NC)`, or `Markup (NC)`, `Scheme Fees (NC)` and `Interchange (NC)`, are what lies between
  gross and net. Do not take them off again.
- **Some rows belong to no payment**, such as `Fee` and `InvoiceDeduction`. Join the report to the payments and the payout no longer adds up.
- **One batch can pay out in several currencies.** Compare per `Batch Number`, `Merchant Account` and `Net Currency`.
- **Payments settled by another acquirer** are in another report, the External settlement detail report.

## Data products

Krusgraph drafts [every item it builds](https://krusgraph.com/docs/items) from the checked plan. The two tables give a semantic model with its sums. They
give no gold view: those need a key and a table to link to.

**A payout, taken apart.** An invented batch in euro:

| Type | Gross Debit (GC) | Gross Credit (GC) | Commission (NC) | Net Debit (NC) | Net Credit (NC) |
|---|---|---|---|---|---|
| Settled | | 100.00 | 1.00 | | 99.00 |
| Settled | | 50.00 | 0.50 | | 49.50 |
| Refunded | 20.00 | | | 20.00 | |
| Fee | | | | 3.00 | |
| MerchantPayout | | | | 125.50 | |

148.50 in net credits less 23.00 in net debits is 125.50, the payout. Its `Modification Reference` holds a reference written `TX…XT`, which
is also on the bank statement.

With other systems, once a person has accepted the links:

- **The sale behind a payment**: `merchantReference` against the order or invoice number in [Odoo](ODOO.md),
  [WooCommerce](WOOCOMMERCE.md) or [Dolibarr](DOLIBARR.md), and their stored reference against `pspReference`.

## A first step

An authorisation, its capture and a refund, and the order they belong to. Save the two files:

`data/notification_items.csv`:

```csv data/notification_items.csv
pspReference,originalReference,merchantReference,eventCode,success,amount_value,amount_currency
NRDL000001ADYN82,,1001,AUTHORISATION,true,5000,EUR
NRDL000101ADYN82,NRDL000001ADYN82,1001,CAPTURE,true,5000,EUR
NRDL000201ADYN82,NRDL000001ADYN82,1001,REFUND,true,1000,EUR
```

`data/orders.csv`:

```csv data/orders.csv
order_id,total
1001,50
```

No name here says that `pspReference` with `eventCode` is the key, or that `merchantReference` is an order. Give `plan_backend` both:

```json plan_backend
{"keys": {"notification_items": ["pspReference", "eventCode"]},
 "confirmed": [{"source": "notification_items", "source_cols": ["merchantReference"], "target": "orders", "target_cols": ["order_id"]}]}
```

```text
2 tables, 2 with keys, 1 relationships
  key notification_items(pspReference, eventCode)  [K1]
  key orders(order_id)  [K2]
  notification_items.merchantReference -> orders.order_id  [confirmed]
```

`validate_plan` then counts whether an event is there twice and whether each finds its order. The sale is 50.00 with 10.00 paid back; the sum of the column is 11000.

## Sources

- Adyen's Node library 32.3.0 on [npm](https://www.npmjs.com/package/@adyen/api-library/v/32.3.0) (MIT), read 28 December 2026. Facts were taken, no code.
- Adyen's documentation, read 29 December 2026: [the Settlement details report](https://docs.adyen.com/reporting/settlement-reconciliation/transaction-level/settlement-details-report),
  [reconciling per transaction](https://docs.adyen.com/reporting/settlement-reconciliation/transaction-level),
  [handling webhook events](https://docs.adyen.com/development-resources/webhooks/handle-webhook-events),
  [refunds](https://docs.adyen.com/online-payments/refund) and [currency codes](https://docs.adyen.com/development-resources/currency-codes).
- Microsoft Learn: [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview), read 28 December 2026, and
  [Load to tables](https://learn.microsoft.com/en-us/fabric/data-engineering/load-to-tables), read 29 December 2026.
- In the repository: [source cards 3](../SOURCE-CARDS-3.md), with the invented set, the answer key and the rules for the sums.
- Krusgraph is independent and not affiliated with Adyen.
