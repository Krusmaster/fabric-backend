# Bank files (camt.053, camt.054, pain.001, BgMax)

Written 27 December 2026 by round SYSDOC1. One page of [the systems overview](../SYSTEMS.md); every system page has the same four parts. Krusgraph reads these tables when the data is in Fabric; it never connects to the system itself, and it is not affiliated with the system's vendor.

**Category:** file format. **Keys:** `BANK_ENTRY`: `STATEMENT_ID` + `ENTRY_NO`; the entry's place in its statement. **Switch:** `KRUSGRAPH_BANK_FILES`.

**In depth:** [Bank files](../BANK-FILES.md).

## What Krusgraph knows

Two source cards (`bank_iso20022`, `bgmax`), the `bank_files` pack over six tables (`BANK_ACCOUNT`, `BANK_STATEMENT`, `BANK_ENTRY`, `BANK_TRANSACTION`, `BANK_REFERENCE`, `BANK_COUNTERPARTY`) and a notebook draft that flattens the files in your own Fabric. All behind the switch ([BANK-FILES.md](../BANK-FILES.md)).

## Integration options

Grade L: read on Microsoft Learn; O: another public page (second hand where it is a search result); repo: Krusgraph's own code; –: no source, "not read". A route marked I1 to I8 is the one the source card proposes, first rule that fits wins ([INGEST-PLAN.md](../INGEST-PLAN.md#the-route-rules)).

| Option | What | Source | Grade | Read |
|---|---|---|---|---|
| OneLake shortcut (I2) | to the folder the files land in (SharePoint, OneDrive or ADLS Gen2); the files stay files | [learn.microsoft.com](https://learn.microsoft.com/en-us/rest/api/fabric/core/onelake-shortcuts/create-shortcut) | L | 27 Dec 2026 (round BANK1, in the source card) |
| Dataflow Gen2 (I6), XML files only | the XML connector (`Xml.Tables`, `Xml.Document`); how it reads a camt file is not tried | [learn.microsoft.com](https://learn.microsoft.com/en-us/power-query/connectors/xml) | L | 27 Dec 2026 (round BANK1, in the source card) |
| Upload (I8) | the files put in a lakehouse's Files; the notebook draft writes the six tables | Krusgraph's file path | repo | 27 Dec 2026 |
| The banks' own implementation guides | the message definitions and the Nordic banks' guides | – | – | not read |

## Data products

From this system's tables alone, once the plan is checked: the API for GraphQL, the Power BI semantic model (Direct Lake) and report, the Fabric IQ ontology (preview), T-SQL views, the silver notebook, gold views, a pipeline, the data agent and a drift monitor. Each answers with a dry run first and is created only when you say yes ([Choose what to build](https://krusgraph.com/docs/items)).

With other systems:

- None yet beyond the plan of the six tables

## Flow sketch

```mermaid
flowchart LR
  S["Bank files (camt.053, camt.054, pain.001, BgMax)"] --> P["Shortcut to the file folder, or upload"]
  P --> L["OneLake: lakehouse or mirrored database"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```
