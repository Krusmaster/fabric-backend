# Zendesk

Written 27 December 2026 by round SYSDOC1. One page of [the systems overview](../SYSTEMS.md); every system page has the same four parts. Krusgraph reads these tables when the data is in Fabric; it never connects to the system itself, and it is not affiliated with the system's vendor.

**Category:** service desk. **Keys:** `organizations`: `id` (Zendesk's row id); `external_id` for the match. **Switch:** `KRUSGRAPH_SERVICE_DESKS`.

**In depth:** [Service desks](../SERVICE-DESKS.md).

## What Krusgraph knows

A source card, a knowledge pack (`tickets`, `organizations`, `users`, `organization_memberships`) and a customer master: `organizations.external_id` is rule M0 against other systems' customer numbers. All behind the switch; field names from search summaries of Zendesk's API reference ([SERVICE-DESKS.md](../SERVICE-DESKS.md)).

## Integration options

Grade L: read on Microsoft Learn; O: another public page (second hand where it is a search result); repo: Krusgraph's own code; –: no source, "not read". A route marked I1 to I8 is the one the source card proposes, first rule that fits wins ([INGEST-PLAN.md](../INGEST-PLAN.md#the-route-rules)).

| Option | What | Source | Grade | Read |
|---|---|---|---|---|
| Dataflow Gen2 (I6) | the Zendesk Data connector, which Zendesk owns and provides; Learn's two pages disagree on its release state | [learn.microsoft.com](https://learn.microsoft.com/en-us/power-query/connectors/zendesk-data) | L | 27 Dec 2026 (round SVC1, in the source card) |
| Copy job or pipeline | Zendesk is listed under Dataflow Gen2 only | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) | L | 27 Dec 2026 |
| Mirroring | Zendesk is not on the mirroring list | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/mirroring/overview) | L | 27 Dec 2026 |
| A notebook or tool over Zendesk's API | a notebook in your Fabric, or a data-movement tool you already have (third party) | [developer.zendesk.com](https://developer.zendesk.com/api-reference/ticketing/organizations/organizations/) | O (search result) | 27 Dec 2026 (round SVC1, in the source card) |

## Data products

From this system's tables alone, once the plan is checked: the API for GraphQL, the Power BI semantic model (Direct Lake) and report, the Fabric IQ ontology (preview), T-SQL views, the silver notebook, gold views, a pipeline, the data agent and a drift monitor. Each answers with a dry run first and is created only when you say yes ([Choose what to build](https://krusgraph.com/docs/items)).

With other systems:

- **The shared customer** (`customer_key` across systems, from the customer links a person accepts) ([MULTI-SYSTEM-DEMO.md](../MULTI-SYSTEM-DEMO.md)): through `organizations.external_id` (rule M0), with `KRUSGRAPH_SERVICE_DESKS`
- **Customer 360 and Quote to cash** (`gold.customer_360`, `gold.q2c_won`, `gold.q2c_ordered`, `gold.q2c_invoiced`), behind `KRUSGRAPH_CROSS_PRODUCTS`, over the shared customer ([DATA-PRODUCTS-ACROSS-SYSTEMS.md](../DATA-PRODUCTS-ACROSS-SYSTEMS.md)): tickets as cases, with `KRUSGRAPH_SERVICE_DESKS` too; open tickets are not counted (status values not read)

## Flow sketch

```mermaid
flowchart LR
  S["Zendesk"] --> P["Dataflow Gen2, Zendesk Data connector"]
  P --> L["OneLake: lakehouse or mirrored database"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```
