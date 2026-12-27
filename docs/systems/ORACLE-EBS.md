# Oracle E-Business Suite

Written 27 December 2026 by round SYSDOC1. One page of [the systems overview](../SYSTEMS.md); every system page has the same four parts. Krusgraph reads these tables when the data is in Fabric; it never connects to the system itself, and it is not affiliated with the system's vendor.

**Category:** ERP. **Keys:** `HZ_CUST_ACCOUNTS`: `CUST_ACCOUNT_ID`, number `ACCOUNT_NUMBER`. **Switch:** –.

**In depth:** [Multi-system demo](../MULTI-SYSTEM-DEMO.md).

## What Krusgraph knows

`HZ_CUST_ACCOUNTS` (with `HZ_PARTIES` for the name) is a customer master in the match, with its orders. No pack and no source card.

## Integration options

Grade L: read on Microsoft Learn; O: another public page (second hand where it is a search result); repo: Krusgraph's own code; –: no source, "not read". A route marked I1 to I8 is the one the source card proposes, first rule that fits wins ([INGEST-PLAN.md](../INGEST-PLAN.md#the-route-rules)).

| Option | What | Source | Grade | Read |
|---|---|---|---|---|
| Mirroring for Oracle | Oracle is on the mirroring list (database mirroring) | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/mirroring/overview) | L | 27 Dec 2026 |
| Copy job or pipeline | Oracle database as a source | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) | L | 27 Dec 2026 |
| Dataflow Gen2 | the Oracle database connector | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) | L | 27 Dec 2026 |
| What Oracle allows on the E-Business Suite database | change capture on the suite's own schema | – | – | not read |

## Data products

From this system's tables alone, once the plan is checked: the API for GraphQL, the Power BI semantic model (Direct Lake) and report, the Fabric IQ ontology (preview), T-SQL views, the silver notebook, gold views, a pipeline, the data agent and a drift monitor. Each answers with a dry run first and is created only when you say yes ([Choose what to build](https://krusgraph.com/docs/items)).

With other systems:

- **The shared customer** (`customer_key` across systems, from the customer links a person accepts) ([MULTI-SYSTEM-DEMO.md](../MULTI-SYSTEM-DEMO.md)): orders (`OE_ORDER_HEADERS_ALL`) under the customer
- **Customer 360 and Quote to cash** (`gold.customer_360`, `gold.q2c_won`, `gold.q2c_ordered`, `gold.q2c_invoiced`), behind `KRUSGRAPH_CROSS_PRODUCTS`, over the shared customer ([DATA-PRODUCTS-ACROSS-SYSTEMS.md](../DATA-PRODUCTS-ACROSS-SYSTEMS.md)): its orders, with the amount summed from the lines

## Flow sketch

```mermaid
flowchart LR
  S["Oracle E-Business Suite"] --> P["Oracle mirroring, or Copy job"]
  P --> L["OneLake: lakehouse or mirrored database"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```
