# CAS genesisWorld

Written 27 December 2026 by round SYSDOC1. One page of [the systems overview](../SYSTEMS.md); every system page has the same four parts. Krusgraph reads these tables when the data is in Fabric; it never connects to the system itself, and it is not affiliated with the system's vendor.

**Category:** CRM. **Keys:** None read. **Switch:** `KRUSGRAPH_CAS_GENESISWORLD`.

## What Krusgraph knows

A source card behind `KRUSGRAPH_CAS_GENESISWORLD` (off by default; off, every answer is as before): `fabric_backend/sources/cas_genesisworld.json`, read by `fabric_backend/card_switches.py`. CAS genesisWorld is a CRM from CAS Software AG (Karlsruhe), used mostly in Germany, Austria and Switzerland. With the switch on, `ingest_plan_draft` (itself behind `KRUSGRAPH_INGEST_PLAN`) knows it by "CAS genesisWorld", "genesisWorld" and "genesis world" (not "CAS" alone, which means many things). The card has no fixed object list, since no public table reference was read: the plan asks which tables the need reads, or for the schema to be landed so that `plan_backend` can read it. It names no customer master, so `KRUSGRAPH_CARD_MASTERS` and `KRUSGRAPH_CONCEPT_MASTERS` add nothing for it until a customer's schema shows where the addresses are.

**Which keys are likely.** None is in the card. In a customer's schema, look for the address record's own id, the customer number if the company keeps one, and the organisation number or VAT id if a field holds one. With `KRUSGRAPH_ID_CHECKS` on, a Swedish or Norwegian organisation number or VAT id is checked for its check digit before a match ([ID-CHECKS.md](../ID-CHECKS.md)); a German VAT id (`DE` and nine digits) is compared as it is, unchecked. A web or e-mail domain is for review only, never to accept. CAS genesisWorld's user help says a duplicate check runs each time an address is saved (a search summary of hilfe.cas.de, not opened): addresses a person kept apart can still be one company, so a match across systems is counted on the rows, never assumed.

**Before change data capture** is turned on, the card asks for the yes of whoever maintains the CRM, as for any vendor's database ([CONNECT-DESIGN.md](../CONNECT-DESIGN.md)).

**Not read, and why.** The table names, keys and links: no public data model was found. The API: no public reference was found or opened, so the card has no API route. The supported databases: CAS Software's system requirements and installation guide are on hilfe.cas.de, which this round's network refused; the pages were seen in search results only (27 December 2026). Not yet tried live ([LIVE-TEST.md](../LIVE-TEST.md)).

## Integration options

Grade L: read on Microsoft Learn; O: another public page (second hand where it is a search result); repo: Krusgraph's own code; –: no source, "not read". A route marked I1 to I8 is the one the source card proposes, first rule that fits wins ([INGEST-PLAN.md](../INGEST-PLAN.md#the-route-rules)).

| Option | What | Source | Grade | Read |
|---|---|---|---|---|
| Connector | CAS genesisWorld is not in Fabric's connector overview | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) | L | 27 Dec 2026 |
| Mirroring for SQL Server (I4) | only if its database is SQL Server, which is not read | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/mirroring/sql-server) | L | 27 Dec 2026 |
| Copy job (I5) | SQL Server database as a source, the same condition | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) | L | 27 Dec 2026 |
| File export (I8) | exported tables uploaded or put in a lakehouse's Files | Krusgraph's file path | repo | 27 Dec 2026 |
| An API | a case study mentions a REST API connection in one edition; no API reference was found | [www.casestudies.com](https://www.casestudies.com/company/cas-software/case-study/landweer-de-kleyn-customer-case-study) | O | 27 Dec 2026, search result only |

## Data products

From this system's tables alone, once the plan is checked: the API for GraphQL, the Power BI semantic model (Direct Lake) and report, the Fabric IQ ontology (preview), T-SQL views, the silver notebook, gold views, a pipeline, the data agent and a drift monitor. Each answers with a dry run first and is created only when you say yes ([Choose what to build](https://krusgraph.com/docs/items)).

With other systems:

- None yet: the card names no customer master

## Flow sketch

```mermaid
flowchart LR
  S["CAS genesisWorld"] --> P["SQL Server underneath, or a file export"]
  P --> L["OneLake: lakehouse or mirrored database"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```
