# SIE type 4 files (Swedish accounting export)

Written 27 December 2026 by round SYSDOC1. One page of [the systems overview](../SYSTEMS.md); every system page has the same four parts. Krusgraph reads these tables when the data is in Fabric; it never connects to the system itself, and it is not affiliated with the system's vendor.

**Category:** file format. **Keys:** `SIE_VOUCHER`: `COMPANY_ID` + `YEAR_NO` + `SERIES` + `VOUCHER_NO`; `COMPANY_ID` is the organisation number. **Switch:** `KRUSGRAPH_SIE4`.

**In depth:** [SIE type 4 files](../SIE4.md).

## What Krusgraph knows

A source card, twelve tables with their keys (`SIE_COMPANY`, `SIE_ACCOUNT`, `SIE_VOUCHER`, `SIE_TRANSACTION` and more), a notebook draft that reads the file into Delta tables in your own Fabric, and the ledger checked against itself (rules L1-L6). All behind the switch ([SIE4.md](../SIE4.md)).

## Integration options

Grade L: read on Microsoft Learn; O: another public page (second hand where it is a search result); repo: Krusgraph's own code; –: no source, "not read". A route marked I1 to I8 is the one the source card proposes, first rule that fits wins ([INGEST-PLAN.md](../INGEST-PLAN.md#the-route-rules)).

| Option | What | Source | Grade | Read |
|---|---|---|---|---|
| Upload (I8) | a SIE type 4 file exported from the accounting program, put in a lakehouse's Files; the notebook draft reads it | Krusgraph's file path | repo | 27 Dec 2026 |
| The file format | SIE file format version 4B (SIE-gruppen) | [sie.se](https://sie.se/wp-content/uploads/2020/05/SIE_filformat_ver_4B_080930.pdf) | O | 27 Dec 2026 (round SIE1, in the source card) |
| Which programs export it | SIE-gruppen's list of approved programs | – | – | not read |

## Data products

From this system's tables alone, once the plan is checked: the API for GraphQL, the Power BI semantic model (Direct Lake) and report, the Fabric IQ ontology (preview), T-SQL views, the silver notebook, gold views, a pipeline, the data agent and a drift monitor. Each answers with a dry run first and is created only when you say yes ([Choose what to build](https://krusgraph.com/docs/items)).

With other systems:

- None yet: the organisation number is not offered to the match across systems in this version

## Flow sketch

```mermaid
flowchart LR
  S["SIE type 4 files (Swedish accounting export)"] --> P["File export, uploaded"]
  P --> L["OneLake: lakehouse or mirrored database"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```
