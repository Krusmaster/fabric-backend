# Stripe

Written 28 December 2026 by round SYS5. It has the four parts of every page under [the systems overview](../../SYSTEMS.md), which does not list it yet. Krusgraph reads these tables when the data is in Fabric; it never connects to the system itself, and it is not affiliated with the system's vendor. A card or pack is not a connector.

**Category:** payments. **Keys:** `id` in every table, a text such as `pi_…` or `ch_…`. **Switch:** `KRUSGRAPH_SOURCE_CARDS3`.

**In depth:** [Source cards 3](../../SOURCE-CARDS-3.md), [Source cards](../../INGEST-PLAN.md#the-source-cards).

## What Krusgraph knows

A source card and a knowledge pack (`stripe`, 11 tables). The references are called `customer` or `charge`, without a suffix, so the general name rules find none of them; the pack gives 11 on the invented set. The table names are the plural of the API's objects (`payment_intents`, `charges`), which is how a landing by notebook is expected to name them.

### Traps

| Trap | What a plain sum gives | What the draft does |
|---|---|---|
| Amounts are whole numbers in the currency's smallest unit | 125000 for 1,250.00 SEK | divides by what the row's currency has |
| Some currencies have no decimals | 30,000 yen read as 300 | divides JPY by 1, KWD by 1,000 |
| A failed charge and an unpaid payment intent keep their amount | they count as sales | counts succeeded rows only; for the payment intent `amount_received` |
| A payout is what is left after fees and refunds | no invoice or charge has its amount | `net` over the balance transactions without the payout's own row: 96,308.00 on the invented set, the same as the payout |
| A void credit note, a void or draft invoice | they count | leaves them out |
| Stripe's invoices can be the same sales as the ERP's | revenue twice | says so; you choose where revenue is counted |

### Not read, and not yet tried live

docs.stripe.com was refused from the session. So these are not read: what Stripe's own export to a warehouse or storage calls its tables, where it can write, and Stripe's own list of currencies without decimals. The list used here is the one Odoo 19.0's source has for ISO 4217 and for Stripe; compare one known payment first in any currency that does not have two decimals. The object that says which payout a balance transaction went into was not found: the API lists them per payout, for automatic payouts.

## Integration options

Grade L: read on Microsoft Learn; O: another public page or file; repo: Krusgraph's own code; –: no source, "not read". A route marked I1 to I8 is the one the source card proposes, first rule that fits wins ([INGEST-PLAN.md](../../INGEST-PLAN.md#the-route-rules)).

| Option | What | Source | Grade | Read |
|---|---|---|---|---|
| Connector | Stripe is not in Fabric's connector overview | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) | L | 28 Dec 2026 |
| The field names (I7: a notebook over the API, or a tool you have) | Stripe's Python library 17.2.0 of 17 December 2026, API version 2026-12-16.endive, MIT licence. Facts only were taken, no code | [pypi.org](https://pypi.org/project/stripe/17.2.0/) | O | 28 Dec 2026 |
| Stripe's own export | it exists as a product; its destinations and table names were not read | – | – | not read |
| OneLake shortcut (I2) to files in Azure Blob Storage | only if an export of yours writes there | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/onelake/create-blob-shortcut) | L | 28 Dec 2026 |
| File export (I8) | exported tables uploaded or put in a lakehouse's Files | Krusgraph's file path | repo | 28 Dec 2026 |

The key for the API is made and kept by you, in Azure Key Vault or a Fabric connection. Krusgraph never takes it.

## Data products

From this system's tables alone, once the plan is checked: the API for GraphQL, the Power BI semantic model (Direct Lake) and report, the Fabric IQ ontology (preview), T-SQL views, the silver notebook, gold views, a pipeline, the data agent and a drift monitor. Each answers with a dry run first and is created only when you say yes ([Choose what to build](https://krusgraph.com/docs/items)).

With other systems:

- **The shared customer** (`customer_key` across systems, from the customer links a person accepts) ([MULTI-SYSTEM-DEMO.md](../../MULTI-SYSTEM-DEMO.md)), with `KRUSGRAPH_CARD_MASTERS`: `customers`, by name and e-mail domain, which always go to a person; Stripe has no organisation number on the customer that was read
- **A payment tied to the sale**: Odoo's `payment_transaction.provider_reference` and WooCommerce's `transaction_id` against `payment_intents.id` (rule D1), counted on the rows and accepted by a person

## Flow sketch

```mermaid
flowchart LR
  S["Stripe"] --> P["Notebook or tool over the API"]
  P --> L["OneLake: lakehouse or mirrored database"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```
