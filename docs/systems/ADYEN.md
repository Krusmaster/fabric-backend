<!-- written by tools/system_pages.py from fabric_backend/page_templates/systems/adyen.md: edit that file -->
# Adyen

Adyen reports a payment as events: the authorisation, the capture and a refund are three messages, each with a positive amount.
Add them up and one sale counts two or three times. Take one kind of event at a time.

**Kind:** Payments. **Keys:** `pspReference`, which you give: the plan proposes none. **Switch:** `KRUSGRAPH_SOURCE_CARDS3` (card and payment links).

One page of [the systems overview](../SYSTEMS.md); the same page is on the site at [krusgraph.com/docs/systems/adyen](https://krusgraph.com/docs/systems/adyen).

## From the system to Fabric items

```mermaid
flowchart LR
  S["Adyen"] --> P["A notebook or service that lands the webhook"]
  P --> L["OneLake: a table in a lakehouse, with names you choose"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```

## The way into Fabric

- **No connector.** Adyen is not in [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview).
- **The standard webhook** (rule I7), received by a service of yours and landed as one row per item. A webhook is not a table: the
  names `notification_items`, `amount_value` and `amount_currency` on this page are Krusgraph's own, so land it so, or rename.
- **Adyen's reports**, as files (I8). The settlement report says what a payout is made of. Its columns were not read.

## Keys to expect

- `pspReference`: Adyen's id for the event, 16 characters. Whether one event can be sent twice was not read, so count it before you
  use it as a key.
- `originalReference`: the `pspReference` of the payment that a capture, refund or chargeback belongs to.
- `merchantReference`: what your own system sent, an order or invoice number.

## What Krusgraph knows

Behind `KRUSGRAPH_SOURCE_CARDS3`:

- **A source card**: the webhook's fields, the traps and the questions to ask. No pack, since one table was read.
- **A suggested sum** divided by what each row's currency has, for one `eventCode` and one currency at a time, without refused events.
- **Links to the sale** by reference, in both directions, counted on the rows and accepted by a person.

## Traps

- **Every amount is positive**, a refund's and a chargeback's too.
- **The smallest unit.** 5000 is 50.00 in euro and 5,000 in yen.
- **A refused authorisation keeps its amount.** `success` is the text `false`.
- **Adyen can count decimals its own way.** Second hand, from Odoo's source: CLP and ISK have two, CVE and IDR none.
- **`merchantReference` is yours.** It is as good as what your system sends, and nothing makes it unique.

## Data products

Krusgraph drafts [every item it builds](https://krusgraph.com/docs/items) from the checked plan. This one table gives a semantic model with its sums. It gives no gold view: those need a key and a table to link to.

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

No name here says that `pspReference` is a key, or that `merchantReference` is an order. Give `plan_backend` both:

```json plan_backend
{"keys": {"notification_items": ["pspReference"]},
 "confirmed": [{"source": "notification_items", "source_cols": ["merchantReference"], "target": "orders", "target_cols": ["order_id"]}]}
```

```text
2 tables, 2 with keys, 1 relationships
  key notification_items(pspReference)  [K1]
  key orders(order_id)  [K2]
  notification_items.merchantReference -> orders.order_id  [confirmed]
```

`validate_plan` then counts whether each event finds its order. The sale is 50.00 with 10.00 paid back; the sum of the column is 11000.

## Not read, not tried

- Adyen's documentation site was refused when this page was written. Not read: the settlement report, so a payout cannot be taken apart
  with this card, and the fees are not in it.
- Which currencies Adyen counts its own way is second hand. Check one known payment per such currency.
- Not yet tried live.

## Sources

- Adyen's Node library 32.3.0 on [npm](https://www.npmjs.com/package/@adyen/api-library/v/32.3.0) (MIT), read 28 December 2026. Facts were taken, no code.
- Decimals: [Odoo's source](https://archive.ubuntu.com/ubuntu/pool/universe/o/odoo/), second hand, 28 December 2026.
- Microsoft Learn: [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview), read 28 December 2026.
- In the repository: [source cards 3](../SOURCE-CARDS-3.md), with the invented set, the answer key and the rules for the sums.
- Krusgraph is independent and not affiliated with Adyen.
