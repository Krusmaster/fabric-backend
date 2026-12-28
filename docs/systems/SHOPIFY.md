# Shopify

Written 28 December 2026 by round SYSPAGE2. One page of [the systems overview](../SYSTEMS.md); every system page has the same four parts. Krusgraph reads these tables when the data is in Fabric; it never connects to the system itself, and it is not affiliated with the system's vendor. A card or pack is not a connector.

**Category:** e-commerce. **Keys:** `orders`, `customers`, `products`, `variants`, `line_items`: `id`; the product number is the variant's `sku`. **Switch:** `KRUSGRAPH_SOURCE_CARDS2` (the source card), `KRUSGRAPH_CARD_MASTERS` (the match), `KRUSGRAPH_CONCEPT_MASTERS` (products).

**In depth:** [Source cards 2](../SOURCE-CARDS-2.md).

## What Krusgraph knows

A source card, no pack. It names five objects by the names of Shopify's own library: `orders`, `line_items`, `customers`, `variants` and `products`. Shopify has no invoice in these resources: the order is the sale.

### Keys and links

| Table | Key | Points at |
|---|---|---|
| `orders` | `id` | the customer lies inside the order: keep its id as `customer_id` when you flatten it |
| `line_items` | `id` | a list inside the order: keep the order's id as `order_id`; `variant_id` to `variants` |
| `variants` | `id`, number `sku` | `product_id` to `products` |
| `transactions` | `id` | `order_id` to `orders`; `parent_id` to the transaction before it |
| `customers` | `id` | Shopify's own row id: no other system points at it |

`customer_id` and `variant_id` are added by the loading step in the example below; the other names are read.

### Traps

- **Three totals on one order.** `total_price` is the order as placed. `current_total_price` is what is left after returns, removed lines and edits. What was paid is a third number, in `transactions`. A report has to say which one it means.
- **Tax inside or on top.** `taxes_included` is said per order. One table can hold both kinds, so `total_price` less `total_tax` is the amount without tax, not a rule for the whole shop.
- **Test and cancelled orders are rows like any other**: `test`, `cancelled_at`.
- **Authorization and capture.** One payment can be two transactions of the same amount. Count `capture` and `sale`, not `authorization`.
- **A line's quantity keeps the units that came back.** In the GraphQL API `quantity` includes refunded and removed units; `currentQuantity` does not.
- **`sku` is compared with case**, and nothing makes it filled or unique. `A-1` and `a-1` are two numbers in Shopify and often one in the ERP.
- **The barcode is moving.** In the Admin GraphQL API 2026-10 the single `barcode` is deprecated for a list, `barcodes`. A landing on that version has another column.
- **The order's `name` (#1001) is unique in one shop.** With two shops the key needs the shop.
- **Customers are mostly people.** Names, e-mail, telephone and addresses are masked as personal data, and Krusgraph does not match people across systems. A company customer (B2B) has an `externalId` that can hold the ERP's customer number: ask what your shop puts there.

### An example on invented rows

The rows are invented (`tests/fixtures/system_rows.py`) and run through the plan, the counts and the doubled totals in SQLite (`tests/test_syspage2_systems.py`), not in Fabric.

Five orders, seven lines, two variants, five transactions. The plan links lines to orders, lines to variants, variants to products and transactions to orders. The count says: 6 of 6 keys unique, 6 of 6 relationships hold without orphans. The doubled total check says that `orders` has 1.4 lines per order on average, so its amounts repeat in a join.

| Question | SEK |
|---|---|
| Sum of `total_price` over all orders | 12,549 |
| The same sum after a join with the lines | 14,349 |
| Without the test order and the cancelled one | 2,300 |
| The same orders after returns (`current_total_price`) | 2,100 |
| Transactions that are not refunds | 3,300 |
| Captures and sales alone | 2,300 |

One test order of 9,999 makes the first sum five times too large. No name shows it: a person has to say that test orders are left out.

### Not read and not tried

- Shopify's documentation site was not reachable: the sign-in, the limits and how a bulk export is run are not read.
- No order from a real shop has been read, and nothing has been landed in Fabric. Not yet tried live.

### Where the names come from

Read on 28 December 2026 in Shopify's own packages on npm: [@shopify/shopify-api](https://www.npmjs.com/package/@shopify/shopify-api) 15.2.0 (MIT; Admin REST resources 2026-07) and [@shopify/dev-mcp](https://www.npmjs.com/package/@shopify/dev-mcp) 1.19.8 (ISC; the Admin GraphQL schema 2026-10). Names only; no text is copied.

## Integration options

Grade L: read on Microsoft Learn; O: another public page (second hand where it is a search result); repo: Krusgraph's own code; –: no source, "not read". A route marked I1 to I8 is the one the source card proposes, first rule that fits wins ([INGEST-PLAN.md](../INGEST-PLAN.md#the-route-rules)).

| Option | What | Source | Grade | Read |
|---|---|---|---|---|
| Connector | Shopify is in neither Fabric's connector overview (page date 30 October 2026) nor Power Query's list (8 October 2026) | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) | L | 28 Dec 2026 |
| A notebook or tool over the Admin API (I7) | a notebook in your Fabric, or a data-movement tool you already have (third party) | [npmjs.com](https://www.npmjs.com/package/@shopify/shopify-api) | O | 28 Dec 2026 |
| Bulk export | the GraphQL API has a bulk operation whose result is a file of JSON lines; how it is run and paged is not read | [npmjs.com](https://www.npmjs.com/package/@shopify/dev-mcp) | O | 28 Dec 2026 |
| REST connector | Copy job and pipelines have a generic REST source; whether it fits Shopify's paging and sign-in is not read | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) | L | 28 Dec 2026 |
| File export (I8) | exported tables uploaded or put in a lakehouse's Files | Krusgraph's file path | repo | 28 Dec 2026 |

## Data products

From this system's tables alone, once the plan is checked: the API for GraphQL, the Power BI semantic model (Direct Lake) and report, the Fabric IQ ontology (preview), T-SQL views, the silver notebook, gold views, a pipeline, the data agent and a drift monitor. Each answers with a dry run first and is created only when you say yes ([Choose what to build](https://krusgraph.com/docs/items)).

With other systems:

- **The shared customer** (`customer_key` across systems, from the customer links a person accepts) ([MULTI-SYSTEM-DEMO.md](../MULTI-SYSTEM-DEMO.md)), with `KRUSGRAPH_CARD_MASTERS`: the shop's customers are a side with their own row id; no name or number of a person is compared
- **The shared product**, with `KRUSGRAPH_CONCEPT_MASTERS`: `variants` by `sku` against the ERP's item number
- Together with an ERP: web orders next to invoices, as two measures. They are never added

## Flow sketch

```mermaid
flowchart LR
  S["Shopify"] --> P["Notebook or tool over the API"]
  P --> L["OneLake: lakehouse or mirrored database"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```
