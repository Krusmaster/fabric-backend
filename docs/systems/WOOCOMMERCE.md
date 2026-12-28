<!-- written by tools/system_pages.py from fabric_backend/page_templates/systems/woocommerce.md: edit that file -->
# WooCommerce

In WooCommerce `customer_id` means two things. On the order it is the WordPress user, in the report tables it is the shop's own
customer number. The two series overlap, so a join by name finds a row for every order and gives some of them the wrong person.

**Kind:** Webshops. **Keys:** `wp_wc_orders`: `id`; `wp_wc_customer_lookup`: `customer_id`; `wp_wc_product_meta_lookup`: `product_id`. **Switch:** `KRUSGRAPH_SOURCE_CARDS3` (card and pack), `KRUSGRAPH_CONCEPT_MASTERS` (products).

One page of [the systems overview](../SYSTEMS.md); the same page is on the site at [krusgraph.com/docs/systems/woocommerce](https://krusgraph.com/docs/systems/woocommerce).

## From the system to Fabric items

```mermaid
flowchart LR
  S["WooCommerce"] --> P["Copy job from the shop's MySQL or MariaDB database"]
  P --> L["OneLake: tables in a lakehouse, with the prefix `wp_`"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```

## The way into Fabric

- **No connector.** WooCommerce is not in [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview). The shop's database is MySQL or MariaDB, and both are in [Learn, Copy job connectors](https://learn.microsoft.com/en-us/fabric/data-factory/copy-job-connectors).
- **Copy job** (rule I5): [Learn, MySQL](https://learn.microsoft.com/en-us/fabric/data-factory/connector-mysql-database-overview). Learn's pages disagree on incremental load, so try one table first.
- **A narrow sign-in.** Give it the `wp_wc_` tables and `wp_woocommerce_order_items`, not the whole WordPress database.
- **WooCommerce's API** (I7), read by a notebook in your own Fabric or a tool you already have, where nobody can reach the database.

## Keys to expect

- `wp_wc_orders`: `id`. Refunds are rows in the same table, with `parent_order_id`.
- `wp_wc_customer_lookup`: `customer_id`, and `user_id` for the WordPress user. A guest has no `user_id`.
- `wp_wc_product_meta_lookup`: `product_id`; `sku` is your product number and `global_unique_id` the GTIN, if filled in.
- `wp_wc_order_product_lookup`: `order_item_id` + `order_id`, one row per product on an order.

## What Krusgraph knows

Behind `KRUSGRAPH_SOURCE_CARDS3`:

- **A source card**: the tables, the ways in, the traps and the questions to ask.
- **A pack** of 6 tables. It links the order's `customer_id` to `user_id`, and reads 0 as "no customer" and "no parent order".
- **Suggested sums** without the statuses that WooCommerce's own reports leave out: pending, failed, cancelled, drafts and trash.

## Traps

- **`customer_id` on the order is `user_id` in the customer table**, never its `customer_id`. No count of missing rows shows the mistake.
- **Cancelled and failed orders keep their total.** On the invented set a plain sum gives 4,925 where the answer is 3,875.
- **A refund is negative already**, and a row of its own: the number of rows is not the number of orders.
- **`wp_wc_order_stats` repeats the orders** for the reports. Use it or `wp_wc_orders`, never both in one total.
- **Orders can still be WordPress posts.** Then `wp_wc_orders` is empty. Ask before anything is landed.

## Data products

Krusgraph drafts [every item it builds](https://krusgraph.com/docs/items) from the checked plan. What these tables carry: orders and refunds, products per order, and customers.

With other systems, once a person has accepted the links:

- **Products**, behind `KRUSGRAPH_CONCEPT_MASTERS`: `global_unique_id` as GTIN, `sku` as product number.
- **The payment behind an order**: `transaction_id` against [Adyen](ADYEN.md) or [Stripe](STRIPE.md). Which id a payment
  extension writes there is counted, not assumed.
- The customers are mostly people, so no name or address is matched across systems.

## A first step

Customer 1 is WordPress user 101, and customer 101 is the shop's manager. Save the two files:

`data/wp_wc_customer_lookup.csv`:

```csv data/wp_wc_customer_lookup.csv
customer_id,user_id,country
1,101,SE
2,102,DE
101,1,SE
```

`data/wp_wc_orders.csv`:

```csv data/wp_wc_orders.csv
id,status,currency,type,total_amount,customer_id,parent_order_id
1001,wc-completed,EUR,shop_order,50,101,0
1002,wc-cancelled,EUR,shop_order,900,102,0
1003,wc-completed,EUR,shop_order,75,0,0
1004,wc-completed,EUR,shop_order_refund,-10,0,1001
1005,wc-completed,EUR,shop_order,60,103,0
```

[Install the command](https://krusgraph.com/local) and run it with the switch on:

```bash
KRUSGRAPH_SOURCE_CARDS3=1 krusgraph plan --folder data --human
```

```text
source: 2 table(s) from data (schema data, 2 tables)
NEEDS A LOOK: 2 of 2 keys unique, 1 of 2 relationships hold without orphans
  key wp_wc_customer_lookup(customer_id): unique in all 3 rows
  key wp_wc_orders(id): unique in all 5 rows
  wp_wc_orders.parent_order_id -> wp_wc_orders: holds for all 1 rows with a value
  wp_wc_orders.customer_id -> wp_wc_customer_lookup: 1 of 3 rows (33.3%) point at nothing
Counts and verdicts only, never a row value. Read-only.
```

Order 1001 is customer 1's, although there is a customer 101. The guest's 0 is not counted against the link; user 103, who is
missing from the customer table, is.

## Not read, not tried

- The default prefix `wp_` is what the pack knows, with or without it. Another prefix is not recognised; rename at landing.
- WooCommerce's API documentation, orders kept as WordPress posts, and every extension were not read, so not what a payment
  extension writes in `transaction_id` either.
- Not yet tried live.

## Sources

- WooCommerce's source, 11.4.1, from [SourceForge](https://sourceforge.net/projects/woocommerce.mirror/files/11.4.1/) (GPL-3.0), read 28 December 2026. Facts were taken, no code.
- Microsoft Learn: [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview), [Learn, Copy job connectors](https://learn.microsoft.com/en-us/fabric/data-factory/copy-job-connectors) and [Learn, MySQL](https://learn.microsoft.com/en-us/fabric/data-factory/connector-mysql-database-overview), read 28 December 2026.
- In the repository: [source cards 3](../SOURCE-CARDS-3.md), with the invented set, the answer key and the rules for the sums.
- Krusgraph is independent and not affiliated with WooCommerce.
