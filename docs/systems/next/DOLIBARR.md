# Dolibarr

Written 28 December 2026 by round SYS5. It has the four parts of every page under [the systems overview](../../SYSTEMS.md), which does not list it yet. Krusgraph reads these tables when the data is in Fabric; it never connects to the system itself, and it is not affiliated with the system's vendor. A card or pack is not a connector.

**Category:** ERP. **Keys:** `rowid` in every table; the number a person reads is `ref`, on third parties `code_client`. **Switch:** `KRUSGRAPH_SOURCE_CARDS3`.

**In depth:** [Source cards 3](../../SOURCE-CARDS-3.md), [Source cards](../../INGEST-PLAN.md#the-source-cards).

## What Krusgraph knows

A source card and a knowledge pack (`dolibarr`, 10 tables). The key is `rowid` and the references are called `fk_soc` or `fk_facture`, so the general name rules find none of them; the pack gives 9 on the invented set.

### Traps

| Trap | What a plain sum gives | What the draft does |
|---|---|---|
| Drafts, pro forma invoices (`type` 4) and replaced invoices (`close_code` `replaced`) share `llx_facture` with the real ones | 19,750 where the answer is 9,750 | leaves them out |
| A credit note (`type` 2) is stored negative | right as it is; turned once more it is wrong | adds it as it is |
| One payment can cover several invoices | the payment's amount once per invoice | says that the share is `llx_paiement_facture.amount` |
| `entity` is the company, and `ref` is unique within it | two companies added | a total only where the rows share one `entity` |

Dolibarr's own invoice statistics count drafts; the drafted sum does not. Whether deposit invoices (`type` 3) are revenue is a setting in the installation: the draft counts them, so ask first.

### Not read, and not yet tried live

The names have the default prefix `llx_`; another prefix is not recognised, so rename at landing. Modules outside the core, supplier invoices' lines and stock were not read into the pack. `ext_payment_id` holds several ids in one text for a Stripe payment, so no link from it to Stripe is proposed. Nothing was compared with a running installation.

## Integration options

Grade L: read on Microsoft Learn; O: another public page or file; repo: Krusgraph's own code; –: no source, "not read". A route marked I1 to I8 is the one the source card proposes, first rule that fits wins ([INGEST-PLAN.md](../../INGEST-PLAN.md#the-route-rules)).

| Option | What | Source | Grade | Read |
|---|---|---|---|---|
| Connector | Dolibarr is not in Fabric's connector overview | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) | L | 28 Dec 2026 |
| Copy job (I5) from MySQL | full load; gateway none, on-premises or virtual network | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-mysql-database-overview) | L | 28 Dec 2026 |
| Copy job: incremental | the Copy job table lists a watermark load for MySQL and MariaDB, the MySQL connector's own page says full load only: the pages disagree, so try one table first | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/copy-job-connectors) | L | 28 Dec 2026 |
| Copy job (I5) from PostgreSQL | where Dolibarr runs on PostgreSQL: full load, or incremental on `tms` | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-postgresql-overview) | L | 28 Dec 2026 |
| The table and column names | Dolibarr 24.0.4, GPL-3.0-or-later. Facts only were taken, no code | [sourceforge.net](https://sourceforge.net/projects/dolibarr/files/) | O | 28 Dec 2026 |
| Dolibarr's REST API | the way in where the database cannot be reached; its pages were not read | – | – | not read |
| File export (I8) | exported tables uploaded or put in a lakehouse's Files | Krusgraph's file path | repo | 28 Dec 2026 |

The sign-in to the database is made by whoever runs the server, and kept in your Fabric connection.

## Data products

From this system's tables alone, once the plan is checked: the API for GraphQL, the Power BI semantic model (Direct Lake) and report, the Fabric IQ ontology (preview), T-SQL views, the silver notebook, gold views, a pipeline, the data agent and a drift monitor. Each answers with a dry run first and is created only when you say yes ([Choose what to build](https://krusgraph.com/docs/items)).

With other systems:

- **The shared customer** (`customer_key` across systems, from the customer links a person accepts) ([MULTI-SYSTEM-DEMO.md](../../MULTI-SYSTEM-DEMO.md)), with `KRUSGRAPH_CARD_MASTERS`: `llx_societe`, by VAT number (`tva_intra`); name and web domain go to a person
- **Products across systems**, behind `KRUSGRAPH_CONCEPT_MASTERS`: `llx_product.barcode` as GTIN, `ref` as product number

## Flow sketch

```mermaid
flowchart LR
  S["Dolibarr"] --> P["Copy job from its MySQL, MariaDB or PostgreSQL database"]
  P --> L["OneLake: lakehouse or mirrored database"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```
