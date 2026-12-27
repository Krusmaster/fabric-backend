# Dataverse (Dynamics 365 Sales, Customer Service)

Written 27 December 2026 by round SYSDOC1. One page of [the systems overview](../SYSTEMS.md); every system page has the same four parts. Krusgraph reads these tables when the data is in Fabric; it never connects to the system itself, and it is not affiliated with the system's vendor.

**Category:** CRM. **Keys:** `account`: `accountid`, number `accountnumber`. **Switch:** –.

**In depth:** [Dynamics 365 pack](../DYNAMICS365.md).

## What Krusgraph knows

The `dataverse` module of the `dynamics365` pack (20 tables and the link's landing form); `account` is a customer master in the match.

## Integration options

Grade L: read on Microsoft Learn; O: another public page (second hand where it is a search result); repo: Krusgraph's own code; –: no source, "not read". A route marked I1 to I8 is the one the source card proposes, first rule that fits wins ([INGEST-PLAN.md](../INGEST-PLAN.md#the-route-rules)).

| Option | What | Source | Grade | Read |
|---|---|---|---|---|
| Link to Microsoft Fabric (I3) | set up in Power Apps by an administrator; tables land as shortcuts and use Dataverse storage | [learn.microsoft.com](https://learn.microsoft.com/en-us/power-apps/maker/data-platform/azure-synapse-link-view-in-fabric) | L | 22 Dec 2026 (round SRC2, in the source card) |
| Copy job or pipeline (I5) | Dataverse and Dynamics 365 as sources | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) | L | 27 Dec 2026 |
| Dataflow Gen2 | the Dataverse connector | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) | L | 27 Dec 2026 |
| OneLake shortcut | Dataverse is a target of Create Shortcut | [learn.microsoft.com](https://learn.microsoft.com/en-us/rest/api/fabric/core/onelake-shortcuts/create-shortcut) | L | 22 Dec 2026 (round SRC2, in the source card) |

## Data products

From this system's tables alone, once the plan is checked: the API for GraphQL, the Power BI semantic model (Direct Lake) and report, the Fabric IQ ontology (preview), T-SQL views, the silver notebook, gold views, a pipeline, the data agent and a drift monitor. Each answers with a dry run first and is created only when you say yes ([Choose what to build](https://krusgraph.com/docs/items)).

With other systems:

- **The shared customer** (`customer_key` across systems, from the customer links a person accepts) ([MULTI-SYSTEM-DEMO.md](../MULTI-SYSTEM-DEMO.md)): orders (`salesorder`) under the customer
- **Customer 360 and Quote to cash** (`gold.customer_360`, `gold.q2c_won`, `gold.q2c_ordered`, `gold.q2c_invoiced`), behind `KRUSGRAPH_CROSS_PRODUCTS`, over the shared customer ([DATA-PRODUCTS-ACROSS-SYSTEMS.md](../DATA-PRODUCTS-ACROSS-SYSTEMS.md)): cases (`incident`) and invoices (`invoice`), open ones counted by `statecode`
- **Products and suppliers across systems**, behind `KRUSGRAPH_CONCEPT_MASTERS`: `product`

## Flow sketch

```mermaid
flowchart LR
  S["Dataverse (Dynamics 365 Sales, Customer Service)"] --> P["Link to Microsoft Fabric"]
  P --> L["OneLake: lakehouse or mirrored database"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```
