# MySQL (a line-of-business or web database)

Written 27 December 2026 by round DBPATH1. One page of [the systems overview](../SYSTEMS.md); every system page has the same four parts. Krusgraph reads these tables when the data is in Fabric; it never connects to the system itself, and it is not affiliated with the system's vendor.

**Category:** database. **Keys:** Declared keys, else from the names and the rows. **Switch:** `KRUSGRAPH_DB_EXPORT` (the source card).

**In depth:** [Source cards](../INGEST-PLAN.md#the-source-cards), [My data is not in Fabric yet](../NOT-IN-FABRIC-YET.md).

## What Krusgraph knows

A generic source card (with the switch on): no fixed object list. Name the tables, or land the schema and let `plan_backend` read the names and the rows.

Krusgraph has no export script for MySQL yet, so its declared keys and links are not planned or counted before the move; after landing, `plan_backend` finds them by its rules and `validate_plan` counts them.

**Not tried:** this card has not been used with a real MySQL database, and no route below has been run by Krusgraph.

## Integration options

Grade L: read on Microsoft Learn; O: another public page (second hand where it is a search result); repo: Krusgraph's own code; –: no source, "not read". A route marked I1 to I8 is the one the source card proposes, first rule that fits wins ([INGEST-PLAN.md](../INGEST-PLAN.md#the-route-rules)).

| Option | What | Source | Grade | Read |
|---|---|---|---|---|
| Copy job (I5) | source and destination: full load and watermark incremental; not in the change data capture table. MariaDB is a connector of its own | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/copy-job-connectors) | L | 27 Dec 2026 |
| Dataflow Gen2, pipeline | the MySQL connector; its page says full load only for Copy job | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-mysql-database-overview) | L | 27 Dec 2026 |
| Mirroring (preview; not chosen by I4) | only from Azure Database for MySQL | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/mirroring/azure-database-mysql) | L | 27 Dec 2026 |
| Mirroring (preview): limits | version 8.0 from 8.0.21, not 8.4; no Burstable tier, high availability, read replica or data gateway; a primary key per table; text and blob columns not taken; at most 1,000 tables | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/mirroring/azure-database-mysql-limitations) | L | 27 Dec 2026 |
| OneLake shortcut | no database engine of this kind is among the shortcut targets the page names | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/onelake/onelake-shortcuts) | L | 27 Dec 2026 |

The pages disagree on incremental copy: the Copy job connector table gives MySQL a watermark incremental load, and the connector's own page says full load only. Try one table before you plan on it.

## Data products

From this database's tables alone, once the plan is checked: the API for GraphQL, the Power BI semantic model (Direct Lake) and report, the Fabric IQ ontology (preview), T-SQL views, the silver notebook, gold views, a pipeline, the data agent and a drift monitor. Each answers with a dry run first and is created only when you say yes ([Choose what to build](https://krusgraph.com/docs/items)).

With other systems:

- Whatever the landed tables hold: a table that matches a known master's names is read as that master

## Flow sketch

```mermaid
flowchart LR
  S["MySQL (a line-of-business or web database)"] --> P["Copy job, or mirroring in preview"]
  P --> L["OneLake: lakehouse or mirrored database"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```
