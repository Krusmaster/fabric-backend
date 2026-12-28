# WooCommerce

Written 28 December 2026 by round SYS5. It has the four parts of every page under [the systems overview](../../SYSTEMS.md), which does not list it yet. Krusgraph reads these tables when the data is in Fabric; it never connects to the system itself, and it is not affiliated with the system's vendor. A card or pack is not a connector.

**Category:** e-commerce. **Keys:** `wp_wc_orders`: `id`; `wp_wc_customer_lookup`: `customer_id`; `wp_wc_product_meta_lookup`: `product_id`. **Switch:** `KRUSGRAPH_SOURCE_CARDS3`.

**In depth:** [Source cards 3](../../SOURCE-CARDS-3.md), [Source cards](../../INGEST-PLAN.md#the-source-cards).

## What Krusgraph knows

A source card and a knowledge pack (`woocommerce`, 6 tables): the order table WooCommerce keeps itself, and the tables behind its own reports.

### Traps

| Trap | What goes wrong | What Krusgraph does |
|---|---|---|
| `customer_id` means two things: the WordPress user in `wp_wc_orders`, the shop's own customer number in the report tables | joined by name, order 1001 belongs to the shop's manager, and no row is an orphan | links `wp_wc_orders.customer_id` to `user_id` |
| 0 is a guest, and 0 is "no parent order" | counted as rows that find nothing | reads 0 as no reference in those two columns |
| Pending, failed and cancelled orders keep their total | 4,925 where the answer is 3,875 | leaves out the statuses WooCommerce's own reports leave out |
| A refund is a row of its own, already negative | turned once more, or counted as an order | adds it as it is; the count of rows is not the number of orders |
| `wp_wc_order_stats` repeats the orders | revenue twice | says so; use one of the two |

### Not read, and not yet tried live

A shop that still keeps its orders as WordPress posts has no rows in `wp_wc_orders`; those tables were not read. The names have WordPress's default prefix `wp_`; another prefix is not recognised, so rename at landing. What a payment extension writes in `transaction_id` was not read: the count decides. No extension was read, and nothing was compared with a running shop.

## Integration options

Grade L: read on Microsoft Learn; O: another public page or file; repo: Krusgraph's own code; –: no source, "not read". A route marked I1 to I8 is the one the source card proposes, first rule that fits wins ([INGEST-PLAN.md](../../INGEST-PLAN.md#the-route-rules)).

| Option | What | Source | Grade | Read |
|---|---|---|---|---|
| Connector | WooCommerce is not in Fabric's connector overview | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) | L | 28 Dec 2026 |
| Copy job (I5) from MySQL | full load; gateway none, on-premises or virtual network | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-mysql-database-overview) | L | 28 Dec 2026 |
| Copy job: incremental | the Copy job table lists a watermark load for MySQL and MariaDB, the MySQL connector's own page says full load only: the pages disagree, so try one table first | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/copy-job-connectors) | L | 28 Dec 2026 |
| The table and column names | WooCommerce 11.4.1, GPL-3.0. Facts only were taken, no code | [sourceforge.net](https://sourceforge.net/projects/woocommerce.mirror/files/11.4.1/) | O | 28 Dec 2026 |
| WooCommerce's REST API | the way in where the database cannot be reached; its pages were not read | – | – | not read |
| File export (I8) | exported tables uploaded or put in a lakehouse's Files | Krusgraph's file path | repo | 28 Dec 2026 |

Give the sign-in only the `wp_wc_` tables and `wp_woocommerce_order_items`, not the whole WordPress database.

## Data products

From this system's tables alone, once the plan is checked: the API for GraphQL, the Power BI semantic model (Direct Lake) and report, the Fabric IQ ontology (preview), T-SQL views, the silver notebook, gold views, a pipeline, the data agent and a drift monitor. Each answers with a dry run first and is created only when you say yes ([Choose what to build](https://krusgraph.com/docs/items)).

With other systems:

- **Products across systems**, behind `KRUSGRAPH_CONCEPT_MASTERS`: `wp_wc_product_meta_lookup.global_unique_id` as GTIN, `sku` as product number
- **A payment tied to the order**: `transaction_id` against Adyen's `pspReference` or Stripe's `payment_intents.id` (rule D1), counted on the rows and accepted by a person
- The shop's customers are mostly people: no name or address of theirs is matched across systems

## Flow sketch

```mermaid
flowchart LR
  S["WooCommerce"] --> P["Copy job from its MySQL or MariaDB database"]
  P --> L["OneLake: lakehouse or mirrored database"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```
