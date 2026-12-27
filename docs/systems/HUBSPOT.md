# HubSpot

Written 27 December 2026 by round SYSDOC1. One page of [the systems overview](../SYSTEMS.md); every system page has the same four parts. Krusgraph reads these tables when the data is in Fabric; it never connects to the system itself, and it is not affiliated with the system's vendor.

**Category:** CRM. **Keys:** `companies`: `hs_object_id`. **Switch:** `KRUSGRAPH_CARD_MASTERS`.

**In depth:** [Source cards](../INGEST-PLAN.md#the-source-cards).

## What Krusgraph knows

A source card, no pack; `companies` is a customer master in the match with the switch. `hs_object_id` is HubSpot's own row id, so no other system points at it.

## Integration options

Grade L: read on Microsoft Learn; O: another public page (second hand where it is a search result); repo: Krusgraph's own code; –: no source, "not read". A route marked I1 to I8 is the one the source card proposes, first rule that fits wins ([INGEST-PLAN.md](../INGEST-PLAN.md#the-route-rules)).

| Option | What | Source | Grade | Read |
|---|---|---|---|---|
| Connector | HubSpot is in neither Fabric's connector overview nor Power Query's list | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) | L | 27 Dec 2026 |
| A notebook or tool over the CRM API v3 (I7) | a notebook in your Fabric, or a data-movement tool you already have (third party) | [developers.hubspot.com](https://developers.hubspot.com/docs/developer-tooling/platform/usage-guidelines) | O (search result) | 22 Dec 2026 (round SRC2, in the source card) |
| REST connector | Copy job and pipelines have a generic REST source; whether it fits HubSpot's paging and sign-in is not read | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) | L | 27 Dec 2026 |
| File export (I8) | exported tables uploaded or put in a lakehouse's Files | Krusgraph's file path | repo | 27 Dec 2026 |

## Data products

From this system's tables alone, once the plan is checked: the API for GraphQL, the Power BI semantic model (Direct Lake) and report, the Fabric IQ ontology (preview), T-SQL views, the silver notebook, gold views, a pipeline, the data agent and a drift monitor. Each answers with a dry run first and is created only when you say yes ([Choose what to build](https://krusgraph.com/docs/items)).

With other systems:

- **The shared customer** (`customer_key` across systems, from the customer links a person accepts) ([MULTI-SYSTEM-DEMO.md](../MULTI-SYSTEM-DEMO.md)), with `KRUSGRAPH_CARD_MASTERS`
- **Products and suppliers across systems**, behind `KRUSGRAPH_CONCEPT_MASTERS`: `products`

## Flow sketch

```mermaid
flowchart LR
  S["HubSpot"] --> P["Notebook or tool over the API"]
  P --> L["OneLake: lakehouse or mirrored database"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```
