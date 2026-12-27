# ServiceNow

Written 27 December 2026 by round SYSDOC1. One page of [the systems overview](../SYSTEMS.md); every system page has the same four parts. Krusgraph reads these tables when the data is in Fabric; it never connects to the system itself, and it is not affiliated with the system's vendor.

**Category:** service desk. **Keys:** Not read. **Switch:** `KRUSGRAPH_SERVICE_DESKS`.

**In depth:** [Service desks](../SERVICE-DESKS.md).

## What Krusgraph knows

A source card only, behind the switch: the tables `incident`, `task`, `core_company`, `customer_account`, `cmdb_ci`, `sc_req_item` and `sys_user`, each marked "field names not read". No pack, no customer master and no case facts ([SERVICE-DESKS.md](../SERVICE-DESKS.md#the-gate)).

## Integration options

Grade L: read on Microsoft Learn; O: another public page (second hand where it is a search result); repo: Krusgraph's own code; –: no source, "not read". A route marked I1 to I8 is the one the source card proposes, first rule that fits wins ([INGEST-PLAN.md](../INGEST-PLAN.md#the-route-rules)).

| Option | What | Source | Grade | Read |
|---|---|---|---|---|
| Copy job (I5) or pipeline | full load, or a pipeline's copy activity, with the ServiceNow connector; Basic sign-in; no gateway, an on-premises data gateway or a virtual network gateway | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-servicenow-overview) | L | 27 Dec 2026 (round SVC1, in the source card) |
| Actual values | Learn asks for the actual value, not the displayed value | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-servicenow-copy-activity) | L | 27 Dec 2026 (round SVC1, in the source card) |
| Dataflow Gen2 or mirroring | ServiceNow is not a Dataflow Gen2 connector and not on the mirroring list | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/mirroring/overview) | L | 27 Dec 2026 |
| ServiceNow's own documentation | the table fields | – | – | not read |

## Data products

From this system's tables alone, once the plan is checked: the API for GraphQL, the Power BI semantic model (Direct Lake) and report, the Fabric IQ ontology (preview), T-SQL views, the silver notebook, gold views, a pipeline, the data agent and a drift monitor. Each answers with a dry run first and is created only when you say yes ([Choose what to build](https://krusgraph.com/docs/items)).

With other systems:

- None yet: the card names no customer master

## Flow sketch

```mermaid
flowchart LR
  S["ServiceNow"] --> P["Copy job with the ServiceNow connector"]
  P --> L["OneLake: lakehouse or mirrored database"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```
