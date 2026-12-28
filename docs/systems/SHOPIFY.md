<!-- written by tools/system_pages.py from fabric_backend/page_templates/systems/shopify.md: edit that file -->
# Shopify

A Shopify order has three totals: what was ordered, what is left after returns, and what was paid. Test orders and cancelled
orders are rows like any other. The links between the tables are the easy part; saying which total a report means is not.

**Kind:** Webshops. **Keys:** `orders`, `line_items`, `customers`, `products`, `variants`: `id`; the product number is the variant's `sku`. **Switch:** `KRUSGRAPH_SOURCE_CARDS2` (the card), `KRUSGRAPH_CARD_MASTERS` (the match), `KRUSGRAPH_CONCEPT_MASTERS` (products).

One page of [the systems overview](../SYSTEMS.md); the same page is on the site at [krusgraph.com/docs/systems/shopify](https://krusgraph.com/docs/systems/shopify).

## From the system to Fabric items

```mermaid
flowchart LR
  S["Shopify"] --> P["A notebook or tool over the Admin API, or a file export"]
  P --> L["OneLake: tables in a lakehouse, flattened from the orders by whoever loads them"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```

## The way into Fabric

- **No connector.** Shopify is in neither [Fabric's connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) nor [Power Query's list](https://learn.microsoft.com/en-us/power-query/connectors/).
- **[The Admin API](https://www.npmjs.com/package/@shopify/shopify-api)** (rule I7), read by a notebook in your own Fabric or by a data-movement tool you already have.
- **A bulk export** in [the GraphQL API](https://www.npmjs.com/package/@shopify/dev-mcp) gives a file of JSON lines. How it is run was not read.
- **The generic REST source** in Copy job and pipelines may do. Whether it fits Shopify's paging and sign-in was not read.
- **A file export** (I8) for a first try: put the files in a lakehouse's Files, or hand them to Krusgraph's file path.

## Keys to expect

- `orders`, `line_items`, `products`, `variants`, `customers` and `transactions`: `id`. The product number is the variant's `sku`.
- The lines and the customer lie inside the order. The loading step has to add `order_id` to each line and `customer_id` to each
  order when it flattens them. `variant_id` on the line is an added column in the same way.
- `variants.product_id` is the product. `transactions.order_id` is the order, and `transactions.parent_id` the transaction before.
- The order's `name` (#1001) is unique in one shop. With two shops the key needs the shop.

## What Krusgraph knows

**A source card**, behind `KRUSGRAPH_SOURCE_CARDS2`: five objects by the names of Shopify's own library, the route and the
questions. **A product master** with `KRUSGRAPH_CONCEPT_MASTERS`: `variants`, by `sku`. **A customer master** with
`KRUSGRAPH_CARD_MASTERS`: the shop's customers, by their own row id. There is no pack. Shopify has no invoice in these objects:
the order is the sale.

## Traps

- **Three totals on one order.** `total_price` is the order as placed. `current_total_price` is what is left after returns,
  removed lines and edits. What was paid is in `transactions`.
- **Tax inside or on top**, per order (`taxes_included`). One table can hold both.
- **Test and cancelled orders** are told by `test` and `cancelled_at`, and by nothing else.
- **Authorization and capture.** One payment can be two transactions of the same amount. Count `capture` and `sale`.
- **A line's quantity keeps the units that came back.** In the GraphQL API `currentQuantity` leaves them out.
- **`sku` is compared with case**, and nothing makes it filled or unique. `A-1` and `a-1` are two numbers in Shopify and often one
  in the ERP.
- **The barcode is moving.** In the Admin GraphQL API 2026-10 the single `barcode` is deprecated for a list, `barcodes`.
- **Customers are mostly people.** Names, e-mail and addresses are masked as personal data, and Krusgraph does not match people
  across systems. A company customer has an `externalId` that can hold the ERP's customer number: ask what your shop puts there.

## Data products

Krusgraph drafts [every item it builds](https://krusgraph.com/docs/items) from the checked plan. What these tables carry: orders, lines, products, returns
and payments.

With other systems, once a person has accepted the links:

- **Products**, with `KRUSGRAPH_CONCEPT_MASTERS`: the variant's `sku` against the ERP's item number.
- **One customer**, with `KRUSGRAPH_CARD_MASTERS`: no name or number of a person is compared.
- Next to an ERP, web orders and invoices are two measures and are never added.

## A first step

Five orders, seven lines and five transactions. Order 505 is a test order. Save the three files:

`data/orders.csv`:

```csv data/orders.csv
id,name,total_price,current_total_price,cancelled_at,test
501,#1001,1000,1000,,0
502,#1002,500,300,,0
503,#1003,250,0,2026-11-21,0
504,#1004,800,800,,0
505,#1005,9999,9999,,1
```

`data/line_items.csv`:

```csv data/line_items.csv
id,order_id,sku,quantity
9001,501,A-1,2
9002,501,a-1,1
9003,502,A-1,5
9004,503,a-1,1
9005,504,A-1,4
9006,504,a-1,4
9007,505,A-1,1
```

`data/transactions.csv`:

```csv data/transactions.csv
id,order_id,parent_id,kind,amount
601,501,,authorization,1000
602,501,601,capture,1000
603,502,,sale,500
604,502,603,refund,200
605,504,,sale,800
```

[Install the command](https://krusgraph.com/local) and run:

```bash
krusgraph plan --folder data --human
```

```text
source: 3 table(s) from data (schema data, 3 tables)
PASSED: 3 of 3 keys unique, 2 of 2 relationships hold without orphans
  key line_items(id): unique in all 7 rows
  key orders(id): unique in all 5 rows
  key transactions(id): unique in all 5 rows
  line_items.order_id -> orders: holds for all 7 rows with a value
  transactions.order_id -> orders: holds for all 5 rows with a value
Counts and verdicts only, never a row value. Read-only.
```

Everything passes. Now ask what the shop sold:

| Question | SEK |
|---|---|
| Sum of `total_price` over all orders | 12,549 |
| The same sum after a join with the lines | 14,349 |
| Without the test order and the cancelled one | 2,300 |
| The same orders after returns (`current_total_price`) | 2,100 |
| Transactions that are not refunds | 3,300 |
| Captures and sales alone | 2,300 |

One test order makes the first sum five times too large. Krusgraph counts the join that repeats an order's total, but no rule can
know that test orders are to be left out: a person says so. The rows are part of [the invented ones the tests run](../../tests/fixtures/system_rows.py).

## Not read, not tried

- Shopify's documentation site could not be opened: the sign-in, the limits and how a bulk export is run were not read.
- Not yet tried live: no order from a real shop has been read.

## Sources

- Shopify's own packages on npm, read 28 December 2026: [@shopify/shopify-api](https://www.npmjs.com/package/@shopify/shopify-api) 15.2.0 (MIT; Admin REST resources 2026-07) and
  [@shopify/dev-mcp](https://www.npmjs.com/package/@shopify/dev-mcp) 1.19.8 (ISC; the Admin GraphQL schema 2026-10). Names only.
- Microsoft Learn: [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) (page date 30 October 2026) and [Power Query's list of connectors](https://learn.microsoft.com/en-us/power-query/connectors/)
  (8 October 2026), read 28 December 2026.
- In the repository: [source cards 2](../SOURCE-CARDS-2.md).
- Krusgraph is independent and not affiliated with Shopify.
