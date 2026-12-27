# Files (Excel or CSV exports)

Written 27 December 2026 by round SYSDOC1. One page of [the systems overview](../SYSTEMS.md); every system page has the same four parts. Krusgraph reads these tables when the data is in Fabric; it never connects to the system itself, and it is not affiliated with the system's vendor.

**Category:** file format. **Keys:** From the names and the rows. **Switch:** –.

**In depth:** [Source cards](../INGEST-PLAN.md#the-source-cards).

## What Krusgraph knows

A generic source card and Krusgraph's file path, which plans uploaded CSV and Excel files.

## Integration options

Grade L: read on Microsoft Learn; O: another public page (second hand where it is a search result); repo: Krusgraph's own code; –: no source, "not read". A route marked I1 to I8 is the one the source card proposes, first rule that fits wins ([INGEST-PLAN.md](../INGEST-PLAN.md#the-route-rules)).

| Option | What | Source | Grade | Read |
|---|---|---|---|---|
| OneLake shortcut (I2) | to a SharePoint or OneDrive folder, with the csvToDelta transform | [learn.microsoft.com](https://learn.microsoft.com/en-us/rest/api/fabric/core/onelake-shortcuts/create-shortcut) | L | 22 Dec 2026 (round SRC2, in the source card) |
| Upload (I8) | Krusgraph's file path, or a lakehouse's Files | Krusgraph's file path | repo | 27 Dec 2026 |
| Dataflow Gen2 | Excel workbook, Text/CSV, Folder and SharePoint folder connectors | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) | L | 27 Dec 2026 |

## Data products

From this system's tables alone, once the plan is checked: the API for GraphQL, the Power BI semantic model (Direct Lake) and report, the Fabric IQ ontology (preview), T-SQL views, the silver notebook, gold views, a pipeline, the data agent and a drift monitor. Each answers with a dry run first and is created only when you say yes ([Choose what to build](https://krusgraph.com/docs/items)).

With other systems:

- Whatever the files hold

## Flow sketch

```mermaid
flowchart LR
  S["Files (Excel or CSV exports)"] --> P["Shortcut, or upload"]
  P --> L["OneLake: lakehouse or mirrored database"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```
