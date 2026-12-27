# Infor M3

Written 27 December 2026 by round SYSDOC1. One page of [the systems overview](../SYSTEMS.md); every system page has the same four parts. Krusgraph reads these tables when the data is in Fabric; it never connects to the system itself, and it is not affiliated with the system's vendor.

**Category:** ERP. **Keys:** `OCUSMA`: `CONO` + `CUNO`. **Switch:** –.

**In depth:** [M3 pack design](../M3-PACK-DESIGN.md).

## What Krusgraph knows

`OCUSMA` is a customer master in the match, with its orders; a pack is designed, not built. No source card.

## Integration options

Grade L: read on Microsoft Learn; O: another public page (second hand where it is a search result); repo: Krusgraph's own code; –: no source, "not read". A route marked I1 to I8 is the one the source card proposes, first rule that fits wins ([INGEST-PLAN.md](../INGEST-PLAN.md#the-route-rules)).

| Option | What | Source | Grade | Read |
|---|---|---|---|---|
| Connector or mirroring | no connector and no mirroring source named for Infor or M3 | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) | L | 21 Dec 2026 (round XSYS1) |
| Mirroring for SQL Server, ODBC or IBM Db2 connector | for an M3 on premises whose database is SQL Server or Db2; which one a given M3 uses is not read | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-odbc-overview) | L | 21 Dec 2026 (round XSYS1) |
| Open mirroring | a tool or your own program writes change files into a landing zone (third party) | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/mirroring/open-mirroring-landing-zone-format) | L | 21 Dec 2026 (round XSYS1) |
| The vendor's own data lake | general knowledge only | – | – | not read |

## Data products

From this system's tables alone, once the plan is checked: the API for GraphQL, the Power BI semantic model (Direct Lake) and report, the Fabric IQ ontology (preview), T-SQL views, the silver notebook, gold views, a pipeline, the data agent and a drift monitor. Each answers with a dry run first and is created only when you say yes ([Choose what to build](https://krusgraph.com/docs/items)).

With other systems:

- **The shared customer** (`customer_key` across systems, from the customer links a person accepts) ([MULTI-SYSTEM-DEMO.md](../MULTI-SYSTEM-DEMO.md)): orders (`OOHEAD`) under the customer
- **Customer 360 and Quote to cash** (`gold.customer_360`, `gold.q2c_won`, `gold.q2c_ordered`, `gold.q2c_invoiced`), behind `KRUSGRAPH_CROSS_PRODUCTS`, over the shared customer ([DATA-PRODUCTS-ACROSS-SYSTEMS.md](../DATA-PRODUCTS-ACROSS-SYSTEMS.md)): its orders, with the amount summed from the lines
- **Products and suppliers across systems**, behind `KRUSGRAPH_CONCEPT_MASTERS`: `MITMAS` (products), `CIDMAS` (suppliers)

## Flow sketch

```mermaid
flowchart LR
  S["Infor M3"] --> P["The database underneath, or open mirroring"]
  P --> L["OneLake: lakehouse or mirrored database"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```
