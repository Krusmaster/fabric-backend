# Adyen

Written 28 December 2026 by round SYS5. It has the four parts of every page under [the systems overview](../../SYSTEMS.md), which does not list it yet. Krusgraph reads these tables when the data is in Fabric; it never connects to the system itself, and it is not affiliated with the system's vendor. A card or pack is not a connector.

**Category:** payments. **Keys:** `pspReference`, by the source card; the plan itself proposes no key for it. **Switch:** `KRUSGRAPH_SOURCE_CARDS3`.

**In depth:** [Source cards 3](../../SOURCE-CARDS-3.md), [Source cards](../../INGEST-PLAN.md#the-source-cards).

## What Krusgraph knows

A source card, no pack. What was read is the standard webhook's item: one message per event with `pspReference`, `originalReference`, `merchantReference`, `eventCode`, `success` and an amount. A webhook is not a table, so the names `notification_items`, `amount_value` and `amount_currency` are this card's own: land it under those names, or rename.

### Traps

| Trap | What a plain sum gives | What the draft does |
|---|---|---|
| The amount is a whole number in the currency's smallest unit | 5000 for 50.00 EUR | divides by what the row's currency has |
| Yen have no decimals | 9,000 yen read as 90 | divides JPY by 1 |
| Authorisation, capture, refund and chargeback are rows of their own, all positive | one sale counted two or three times | a total for one `eventCode` at a time |
| A refused authorisation keeps its amount | it counts | counts `success` true only |

### Not read, and not yet tried live

docs.adyen.com was refused from the session. The settlement report, which has the fees and says which payments a payout is made of, is therefore **not read**: with this card a payout cannot be taken apart. Whether one event can be sent twice was not read either, so count `pspReference` before you use it as a key. How Adyen counts decimals per currency is second hand, from Odoo 19.0's source: CLP and ISK two, CVE and IDR none. No gold view is drafted from this one table alone.

## Integration options

Grade L: read on Microsoft Learn; O: another public page or file; repo: Krusgraph's own code; –: no source, "not read". A route marked I1 to I8 is the one the source card proposes, first rule that fits wins ([INGEST-PLAN.md](../../INGEST-PLAN.md#the-route-rules)).

| Option | What | Source | Grade | Read |
|---|---|---|---|---|
| Connector | Adyen is not in Fabric's connector overview | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) | L | 28 Dec 2026 |
| The field names (I7: a notebook or a service that receives the webhook) | Adyen's Node library 32.3.0, MIT licence. Facts only were taken, no code | [npmjs.com](https://www.npmjs.com/package/@adyen/api-library/v/32.3.0) | O | 28 Dec 2026 |
| Adyen's reports | the settlement report's columns and how it is fetched | – | – | not read |
| File export (I8) | exported tables uploaded or put in a lakehouse's Files | Krusgraph's file path | repo | 28 Dec 2026 |

The sign-in to Adyen is yours. Krusgraph never takes it.

## Data products

From this system's tables alone, once the plan is checked: the API for GraphQL, the Power BI semantic model (Direct Lake) and report, the Fabric IQ ontology (preview), T-SQL views, the silver notebook, gold views, a pipeline, the data agent and a drift monitor. Each answers with a dry run first and is created only when you say yes ([Choose what to build](https://krusgraph.com/docs/items)). On the invented set the semantic model has its sums; gold views need more tables than this one.

With other systems:

- **A payment tied to the sale**: `merchantReference` against the order or invoice number of Odoo, WooCommerce or Dolibarr, and the other way from their stored payment reference to `pspReference` (rule D1), counted on the rows and accepted by a person

## Flow sketch

```mermaid
flowchart LR
  S["Adyen"] --> P["Notebook or service that lands the webhook"]
  P --> L["OneLake: lakehouse or mirrored database"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```
