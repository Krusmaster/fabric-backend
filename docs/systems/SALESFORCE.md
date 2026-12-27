# Salesforce (and Younium beside it)

Written 27 December 2026 by round SYSDOC1. One page of [the systems overview](../SYSTEMS.md); every system page has the same four parts. Krusgraph reads these tables when the data is in Fabric; it never connects to the system itself, and it is not affiliated with the system's vendor.

**Category:** CRM; subscription billing. **Keys:** `Account`: `Id`, number `AccountNumber`. **Switch:** –.

**In depth:** [Salesforce pack](../SALESFORCE.md), [Younium pack](../YOUNIUM-SALESFORCE.md).

## What Krusgraph knows

The `salesforce` pack (21 standard objects with their keys and links); `Account` is a customer master in the match. The `younium_salesforce` pack reads Younium's subscription tables beside it.

## Integration options

Grade L: read on Microsoft Learn; O: another public page (second hand where it is a search result); repo: Krusgraph's own code; –: no source, "not read". A route marked I1 to I8 is the one the source card proposes, first rule that fits wins ([INGEST-PLAN.md](../INGEST-PLAN.md#the-route-rules)).

| Option | What | Source | Grade | Read |
|---|---|---|---|---|
| Copy job or pipeline (I5) | "Salesforce objects" and Salesforce Service Cloud as sources | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) | L | 27 Dec 2026 |
| Dataflow Gen2 (I6) | Salesforce objects and Salesforce reports | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) | L | 27 Dec 2026 |
| Mirroring | Salesforce is not on the mirroring list | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/mirroring/overview) | L | 27 Dec 2026 |
| Younium | no route is read for Younium | – | – | not read |

## Data products

From this system's tables alone, once the plan is checked: the API for GraphQL, the Power BI semantic model (Direct Lake) and report, the Fabric IQ ontology (preview), T-SQL views, the silver notebook, gold views, a pipeline, the data agent and a drift monitor. Each answers with a dry run first and is created only when you say yes ([Choose what to build](https://krusgraph.com/docs/items)).

With other systems:

- **The shared customer** (`customer_key` across systems, from the customer links a person accepts) ([MULTI-SYSTEM-DEMO.md](../MULTI-SYSTEM-DEMO.md)): opportunities under the customer
- **Customer 360 and Quote to cash** (`gold.customer_360`, `gold.q2c_won`, `gold.q2c_ordered`, `gold.q2c_invoiced`), behind `KRUSGRAPH_CROSS_PRODUCTS`, over the shared customer ([DATA-PRODUCTS-ACROSS-SYSTEMS.md](../DATA-PRODUCTS-ACROSS-SYSTEMS.md)): won opportunities, orders (`Order`) and cases (`Case`)
- **Products and suppliers across systems**, behind `KRUSGRAPH_CONCEPT_MASTERS`: `Product2`

## Flow sketch

```mermaid
flowchart LR
  S["Salesforce (and Younium beside it)"] --> P["Copy job or Dataflow Gen2"]
  P --> L["OneLake: lakehouse or mirrored database"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```
