# Odoo

Written 28 December 2026 by round SYS5. It has the four parts of every page under [the systems overview](../../SYSTEMS.md), which does not list it yet. Krusgraph reads these tables when the data is in Fabric; it never connects to the system itself, and it is not affiliated with the system's vendor. A card or pack is not a connector.

**Category:** ERP. **Keys:** `id` in every table; the number a person reads is `name` on orders and invoices, `ref` on contacts, `default_code` on products. **Switch:** `KRUSGRAPH_SOURCE_CARDS3`.

**In depth:** [Source cards 3](../../SOURCE-CARDS-3.md), [Source cards](../../INGEST-PLAN.md#the-source-cards).

## What Krusgraph knows

A source card and a knowledge pack (`odoo`, 16 tables). Every key in Odoo is called `id` and the references say `partner_id` or `move_id`, so the general name rules find no link on the invented set; the pack gives the 25 that are there.

| Table | What it is |
|---|---|
| `res_partner` | customers, suppliers, contact persons and addresses |
| `product_template`, `product_product` | the product with its name, and the variant the lines point at |
| `sale_order`, `sale_order_line` | quotations and orders |
| `account_move`, `account_move_line` | customer invoices, credit notes, supplier bills and plain journal entries, and all their lines |
| `payment_transaction` | online payments with the provider's reference |

### Traps

Each is planted in the invented set, and the drafted sums are compared with an answer key.

| Trap | What a plain sum gives | What the draft does |
|---|---|---|
| A credit note is stored positive in `amount_untaxed` and `amount_total` | it counts as revenue | turns `out_refund`; leaves the columns ending in `_signed` as they are, since they are negative already |
| Drafts, cancelled invoices, supplier bills and entries share the table | 116,400 where the answer is 65,500 | counts posted customer documents only |
| `account_move_line` has the tax and receivable lines too | `balance` is zero | sums `price_subtotal` with the invoice's sign; `debit`, `credit` and `balance` for posted entries |
| An invoice's total joined to its lines | once per line | sums the header's amount on the header |
| Several companies and currencies in one table, with the same invoice numbers | SEK and EUR added | a total only where the rows share one currency or company |
| `product_id` is the variant, and its ids overlap with the template's | the wrong product, without an orphan | links to `product_product`, then to the template |

### Not read, and not yet tried live

Only Odoo Community 19.0 was read. Enterprise modules, other versions, the point of sale, own fields (`x_`) and what a hosting service lets you read were not. The names were not compared with a running database. Invoices in a foreign currency are summed per currency; no rate is applied.

## Integration options

Grade L: read on Microsoft Learn; O: another public page or file; repo: Krusgraph's own code; –: no source, "not read". A route marked I1 to I8 is the one the source card proposes, first rule that fits wins ([INGEST-PLAN.md](../../INGEST-PLAN.md#the-route-rules)).

| Option | What | Source | Grade | Read |
|---|---|---|---|---|
| Connector | Odoo is not in Fabric's connector overview | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) | L | 28 Dec 2026 |
| Copy job (I5) from PostgreSQL | full load, or incremental with a watermark column (`write_date`); gateway none, on-premises or virtual network | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-postgresql-overview) | L | 28 Dec 2026 |
| Mirroring from Azure Database for PostgreSQL | flexible server only; the limitations page leaves out `json` and `jsonb` columns, and Odoo keeps translated names and the account number in `jsonb`. The card therefore names Copy job first | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/mirroring/azure-database-postgresql-limitations) | L | 28 Dec 2026 |
| The table and field names | Odoo 19.0 source as packaged by Ubuntu, 19.0.0+dfsg-2, LGPL-3. Facts only were taken, no code | [archive.ubuntu.com](https://archive.ubuntu.com/ubuntu/pool/universe/o/odoo/) | O | 28 Dec 2026 |
| Odoo's external API | the way in where the database cannot be reached; its pages were not read | – | – | not read |
| File export (I8) | exported tables uploaded or put in a lakehouse's Files | Krusgraph's file path | repo | 28 Dec 2026 |

A deleted row leaves no trace for a copy on `write_date`: plan a full load now and then. The troubleshooting page for mirroring lists `json` as taken, against the limitations page; Krusgraph follows the stricter one.

## Data products

From this system's tables alone, once the plan is checked: the API for GraphQL, the Power BI semantic model (Direct Lake) and report, the Fabric IQ ontology (preview), T-SQL views, the silver notebook, gold views, a pipeline, the data agent and a drift monitor. Each answers with a dry run first and is created only when you say yes ([Choose what to build](https://krusgraph.com/docs/items)).

With other systems:

- **The shared customer** (`customer_key` across systems, from the customer links a person accepts) ([MULTI-SYSTEM-DEMO.md](../../MULTI-SYSTEM-DEMO.md)), with `KRUSGRAPH_CARD_MASTERS`: `res_partner`, by VAT number (`vat`) and organisation number (`company_registry`); name and web domain go to a person
- **Products across systems**, behind `KRUSGRAPH_CONCEPT_MASTERS`: `product_product.barcode` as GTIN, `default_code` as product number
- **A payment tied to the sale**: `payment_transaction.provider_reference` is Stripe's payment intent or Adyen's PSP reference (rule D1), counted on the rows and accepted by a person

## Flow sketch

```mermaid
flowchart LR
  S["Odoo"] --> P["Copy job from its PostgreSQL database"]
  P --> L["OneLake: lakehouse or mirrored database"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```
