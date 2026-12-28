<!-- written by tools/system_pages.py from fabric_backend/page_templates/systems/odoo.md: edit that file -->
# Odoo

Odoo keeps customer invoices, credit notes, supplier bills and plain journal entries in one table, `account_move`, and stores a
credit note as a positive amount. A sum over that table looks reasonable and is wrong. The filter on kind and state comes first.

**Kind:** Business systems. **Keys:** `id` in every table; the number people know is `name` on orders and invoices, `ref` on contacts. **Switch:** `KRUSGRAPH_SOURCE_CARDS3` (card and pack), `KRUSGRAPH_CARD_MASTERS` and `KRUSGRAPH_CONCEPT_MASTERS` (the match).

One page of [the systems overview](../SYSTEMS.md); the same page is on the site at [krusgraph.com/docs/systems/odoo](https://krusgraph.com/docs/systems/odoo).

## From the system to Fabric items

```mermaid
flowchart LR
  S["Odoo"] --> P["Copy job from Odoo's PostgreSQL database"]
  P --> L["OneLake: tables in a lakehouse, with Odoo's own names"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```

## The way into Fabric

- **No connector.** Odoo is not in [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview). Its database is PostgreSQL, and that is.
- **Copy job** (rule I5) from the PostgreSQL database: full load, or incremental on `write_date`, with a gateway where the server
  is behind a firewall: [Learn, PostgreSQL](https://learn.microsoft.com/en-us/fabric/data-factory/connector-postgresql-overview). A deleted row leaves no trace for an incremental load, so plan a full one now and then.
- **Mirroring** takes Azure Database for PostgreSQL only, and leaves out `jsonb` columns: [Learn, limits](https://learn.microsoft.com/en-us/fabric/mirroring/azure-database-postgresql-limitations). Odoo keeps product, account and
  journal names in `jsonb`, so the card names Copy job first. Learn's troubleshooting page lists the type as taken; the stricter page is followed here.
- **Odoo's API** (I7), read by a notebook in your own Fabric or a tool you already have, where nobody can reach the database.

## Keys to expect

- Every table: `id`, a number of Odoo's own. The references say `partner_id`, `move_id` or `product_id`.
- `account_move.name` and `sale_order.name` are the numbers people know. An invoice number is unique per journal, and two companies
  in one database can have the same.
- `res_partner`: `ref` is your customer number, if someone has filled it in. `vat` and `company_registry` are what the match across
  systems compares.
- `product_product` is the variant that the lines point at. `product_template` has the name.

## What Krusgraph knows

Behind `KRUSGRAPH_SOURCE_CARDS3`:

- **A source card**: the tables, the ways in, the traps and the questions to ask.
- **A pack** of 16 tables: keys, links, roles and personal columns. The name rules alone find no link between Odoo's tables, because
  every key is called `id`.
- **Suggested sums that know the table**: posted customer documents only, credit notes minus, and a total only where the rows share
  one currency or one company.

## Traps

- **A credit note is positive** in `amount_untaxed` and `amount_total`. The columns that end in `_signed` are negative for it already,
  in the company's own currency.
- **Drafts, cancelled invoices, supplier bills and entries share the table.** On the invented set a plain sum gives 116,400 where
  the answer is 65,500.
- **The lines hold both sides of the entry.** Tax and receivable are lines too, and `balance` adds up to zero.
- **An invoice's total joined to its lines** counts once per line.
- **The variant's ids overlap with the template's.** A join to the wrong one finds a row every time, and the wrong product.

## Data products

Krusgraph drafts [every item it builds](https://krusgraph.com/docs/items) from the checked plan. What these tables carry: orders, invoices with their lines, products, and online payments.

With other systems, once a person has accepted the links:

- **One customer**, with `KRUSGRAPH_CARD_MASTERS`: by VAT number and organisation number.
- **Products**, behind `KRUSGRAPH_CONCEPT_MASTERS`: `barcode` as GTIN, `default_code` as product number.
- **The payment behind an invoice**: `payment_transaction.provider_reference` holds the id at [Stripe](STRIPE.md) or
  [Adyen](ADYEN.md).

## A first step

An invoice, its credit note, and a line whose invoice was never loaded. Save the three files:

`data/res_partner.csv`:

```csv data/res_partner.csv
id,name,commercial_partner_id,customer_rank,supplier_rank
3,Alpha AB,3,1,0
4,Bravo AB,4,1,0
```

`data/account_move.csv`:

```csv data/account_move.csv
id,name,move_type,state,company_id,partner_id,currency_id,amount_untaxed
1,INV/2026/00001,out_invoice,posted,1,3,1,1000
2,RINV/2026/00001,out_refund,posted,1,3,1,200
3,BILL/2026/00001,in_invoice,posted,1,4,1,700
```

`data/account_move_line.csv`:

```csv data/account_move_line.csv
id,move_id,partner_id,account_id,display_type,parent_state,price_subtotal,balance
1,1,3,40,product,posted,1000,-1000
2,2,3,40,product,posted,200,200
3,3,4,50,product,posted,700,700
4,9,3,40,product,posted,300,-300
```

[Install the command](https://krusgraph.com/local) and run it with the switch on:

```bash
KRUSGRAPH_SOURCE_CARDS3=1 krusgraph plan --folder data --human
```

```text
source: 3 table(s) from data (schema data, 3 tables)
NEEDS A LOOK: 3 of 3 keys unique, 3 of 4 relationships hold without orphans
  key account_move(id): unique in all 3 rows
  key account_move_line(id): unique in all 4 rows
  key res_partner(id): unique in all 2 rows
  res_partner.commercial_partner_id -> res_partner: holds for all 2 rows with a value
  account_move.partner_id -> res_partner: holds for all 3 rows with a value
  account_move_line.move_id -> account_move: 1 of 4 rows (25.0%) point at nothing
  account_move_line.partner_id -> res_partner: holds for all 4 rows with a value
Counts and verdicts only, never a row value. Read-only.
```

The line without its invoice is a gap in the load. The answer about revenue here is 800: 1,000 less the credit note of 200, and
without the supplier's 700.

## Not read, not tried

- Odoo Community 19.0 was read. Enterprise modules, other versions, the point of sale and your own fields (`x_` names) were not.
- Odoo's API documentation was not read, nor what a hosting service lets you reach.
- Invoices in a foreign currency are summed per currency. No rate is applied.
- Not yet tried live.

## Sources

- Odoo's source, 19.0, as [packaged by Ubuntu](https://archive.ubuntu.com/ubuntu/pool/universe/o/odoo/) (LGPL-3), read 28 December 2026. Facts were taken, no code.
- Microsoft Learn: [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview), [Learn, PostgreSQL](https://learn.microsoft.com/en-us/fabric/data-factory/connector-postgresql-overview) and [Learn, limits](https://learn.microsoft.com/en-us/fabric/mirroring/azure-database-postgresql-limitations), read 28 December 2026.
- In the repository: [source cards 3](../SOURCE-CARDS-3.md), with the invented set, the answer key and the rules for the sums.
- Krusgraph is independent and not affiliated with Odoo.
