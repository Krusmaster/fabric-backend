# PostgreSQL (a line-of-business database)

Written 27 December 2026 by round DBPATH1. One page of [the systems overview](../SYSTEMS.md); every system page has the same four parts. Krusgraph reads these tables when the data is in Fabric; it never connects to the system itself, and it is not affiliated with the system's vendor.

**Category:** database. **Keys:** Declared keys, else from the names and the rows. **Switch:** `KRUSGRAPH_DB_EXPORT` (the source card).

**In depth:** [Source cards](../INGEST-PLAN.md#the-source-cards), [My data is not in Fabric yet](../NOT-IN-FABRIC-YET.md).

## What Krusgraph knows

A generic source card (with the switch on): no fixed object list. Name the tables, or land the schema and let `plan_backend` read the names and the rows.

Before the move, a database administrator can run two read-only scripts ([DB-EXPORT.md](../DB-EXPORT.md)): the export (tables, columns, declared keys and links with their state) and the counting script (whether each key and link holds, in whole numbers). The plan then says per table whether mirroring takes it, from its key, its column types and its name.

**Not tried:** both scripts were run on PostgreSQL 16.16 on a local test server only; no other version, no managed service, and no landing in Fabric has been run by Krusgraph.

## Integration options

Grade L: read on Microsoft Learn; O: another public page (second hand where it is a search result); repo: Krusgraph's own code; –: no source, "not read". A route marked I1 to I8 is the one the source card proposes, first rule that fits wins ([INGEST-PLAN.md](../INGEST-PLAN.md#the-route-rules)).

| Option | What | Source | Grade | Read |
|---|---|---|---|---|
| Mirroring (I4) | only from Azure Database for PostgreSQL flexible server, General Purpose or Memory Optimized tier; the Burstable tier is not taken | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/mirroring/azure-database-postgresql) | L | 27 Dec 2026 |
| Mirroring: limits | PostgreSQL 14 to 18; at most 1,000 tables; no views, foreign, partitioned or TimescaleDB tables; the role owns the tables | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/mirroring/azure-database-postgresql-limitations) | L | 27 Dec 2026 |
| Mirroring: tables without a primary key | a unique index on NOT NULL columns, or REPLICA IDENTITY FULL at a cost to the source | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/mirroring/azure-database-postgresql-troubleshoot) | L | 27 Dec 2026 |
| Copy job (I5) | source: full load and watermark incremental; not in the change data capture table | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/copy-job-connectors) | L | 27 Dec 2026 |
| Dataflow Gen2, pipeline | the PostgreSQL connector; gateway none, on-premises or virtual network | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-postgresql-overview) | L | 27 Dec 2026 |
| Metadata export and count (behind `KRUSGRAPH_DB_EXPORT`) | two read-only scripts the database administrator runs; Krusgraph does not connect | [DB-EXPORT.md](../DB-EXPORT.md) | repo | 27 Dec 2026 |
| OneLake shortcut | no database engine of this kind is among the shortcut targets the page names | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/onelake/onelake-shortcuts) | L | 27 Dec 2026 |

The pages disagree on some column types (json, xml, interval, network, range and geometric types): the limitations page lists them as not mirrored, the troubleshooting page as supported. Krusgraph follows the stricter page and says so; try one table first.

## Data products

From this database's tables alone, once the plan is checked: the API for GraphQL, the Power BI semantic model (Direct Lake) and report, the Fabric IQ ontology (preview), T-SQL views, the silver notebook, gold views, a pipeline, the data agent and a drift monitor. Each answers with a dry run first and is created only when you say yes ([Choose what to build](https://krusgraph.com/docs/items)).

With other systems:

- Whatever the landed tables hold: a table that matches a known master's names is read as that master

## Flow sketch

```mermaid
flowchart LR
  S["PostgreSQL (a line-of-business database)"] --> P["Mirroring (Azure flexible server), or Copy job"]
  P --> L["OneLake: lakehouse or mirrored database"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```
