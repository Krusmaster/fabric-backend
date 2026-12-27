# Dynamics 365 Business Central

Written 27 December 2026 by round SYSDOC1. One page of [the systems overview](../SYSTEMS.md); every system page has the same four parts. Krusgraph reads these tables when the data is in Fabric; it never connects to the system itself, and it is not affiliated with the system's vendor.

**Category:** ERP. **Keys:** the company + `No.`; `Document Type` + `No.` for headers. **Switch:** `KRUSGRAPH_CARD_MASTERS` (orders and invoices in the match).

**In depth:** [Dynamics 365 pack](../DYNAMICS365.md), [Nordic ERP guide](../NORDIC-PACK.md#business-central).

## What Krusgraph knows

The `business_central` module of the `dynamics365` pack (17 tables, their keys with the company, 28 links); `Customer` is a customer master in the match.

## Integration options

Grade L: read on Microsoft Learn; O: another public page (second hand where it is a search result); repo: Krusgraph's own code; –: no source, "not read". A route marked I1 to I8 is the one the source card proposes, first rule that fits wins ([INGEST-PLAN.md](../INGEST-PLAN.md#the-route-rules)).

| Option | What | Source | Grade | Read |
|---|---|---|---|---|
| Business Central's own mirroring (I3) | Business Central online (29.1 or later) mirrors selected tables to an open mirrored database through an extension; Learn calls it a production-ready preview | [learn.microsoft.com](https://learn.microsoft.com/en-us/dynamics365/business-central/admin-fabric) | L | 22 Dec 2026 (round SRC2, in the source card) |
| Mirroring for SQL Server (I4) | Business Central on premises: its SQL Server database, with change data capture, through a gateway | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/mirroring/sql-server) | L | 27 Dec 2026 |
| Dataflow Gen2 (I6) | the Dynamics 365 Business Central connector (Dataflow Gen2 only, not Copy job) | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) | L | 27 Dec 2026 |
| Third party | the archived bc2adls export, still read by the pack's names; no other tool read | – | – | not read |

## Data products

From this system's tables alone, once the plan is checked: the API for GraphQL, the Power BI semantic model (Direct Lake) and report, the Fabric IQ ontology (preview), T-SQL views, the silver notebook, gold views, a pipeline, the data agent and a drift monitor. Each answers with a dry run first and is created only when you say yes ([Choose what to build](https://krusgraph.com/docs/items)).

With other systems:

- **The shared customer** (`customer_key` across systems, from the customer links a person accepts) ([MULTI-SYSTEM-DEMO.md](../MULTI-SYSTEM-DEMO.md))
- **Customer 360 and Quote to cash** (`gold.customer_360`, `gold.q2c_won`, `gold.q2c_ordered`, `gold.q2c_invoiced`), behind `KRUSGRAPH_CROSS_PRODUCTS`, over the shared customer ([DATA-PRODUCTS-ACROSS-SYSTEMS.md](../DATA-PRODUCTS-ACROSS-SYSTEMS.md)): posted invoices (`SALES_INVOICE_HEADER`), with `KRUSGRAPH_CARD_MASTERS` for its orders (`SALES_HEADER`)
- **Products and suppliers across systems**, behind `KRUSGRAPH_CONCEPT_MASTERS`: `ITEM` (products), `VENDOR` (suppliers)

## Flow sketch

```mermaid
flowchart LR
  S["Dynamics 365 Business Central"] --> P["Its own mirroring, or Dataflow Gen2"]
  P --> L["OneLake: lakehouse or mirrored database"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```
