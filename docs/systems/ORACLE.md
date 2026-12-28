# Oracle Database

Written 27 December 2026 by round DBPATH1. One page of [the systems overview](../SYSTEMS.md); every system page has the same four parts. Krusgraph reads these tables when the data is in Fabric; it never connects to the system itself, and it is not affiliated with the system's vendor.

**Category:** database. **Keys:** Declared keys, else from the names and the rows. **Switch:** `KRUSGRAPH_DB_EXPORT` (the source card).

**In depth:** [Source cards](../INGEST-PLAN.md#the-source-cards), [My data is not in Fabric yet](../NOT-IN-FABRIC-YET.md).

## What Krusgraph knows

A generic source card (with the switch on): no fixed object list. Name the tables, or land the schema and let `plan_backend` read the names and the rows. Oracle E-Business Suite has its own page; its customer master is known, and there is no pack ([ORACLE-EBS.md](ORACLE-EBS.md)).

Krusgraph has no export script for Oracle yet, so its declared keys and links are not planned or counted before the move; after landing, `plan_backend` finds them by its rules and `validate_plan` counts them.

**Not tried:** this card has not been used with a real Oracle database, and no route below has been run by Krusgraph.

## Integration options

Grade L: read on Microsoft Learn; O: another public page (second hand where it is a search result); repo: Krusgraph's own code; –: no source, "not read". A route marked I1 to I8 is the one the source card proposes, first rule that fits wins ([INGEST-PLAN.md](../INGEST-PLAN.md#the-route-rules)).

| Option | What | Source | Grade | Read |
|---|---|---|---|---|
| Mirroring (I4) | version 10 or later with LogMiner: on premises, in a virtual machine, on Oracle Cloud Infrastructure, Exadata, Oracle Database@Azure | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/mirroring/oracle) | L | 27 Dec 2026 |
| Mirroring: limits | an on-premises data gateway; ARCHIVELOG mode; supplemental logging; at most 1,000 tables; a primary key or unique index; no table name of 30 characters or more; a listed set of column types (CLOB, BLOB and plain TIMESTAMP are not in it) | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/mirroring/oracle-limitations) | L | 27 Dec 2026 |
| Copy job (I5) | source and destination: full load, watermark incremental, change data capture as a source | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/copy-job-connectors) | L | 27 Dec 2026 |
| Copy job with change data capture | Oracle 11g or later, ARCHIVELOG mode, supplemental logging, gateway 3000.310 or later | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/cdc-copy-job-oracle) | L | 27 Dec 2026 |
| Dataflow Gen2, pipeline | the Oracle database connector | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-oracle-database-overview) | L | 27 Dec 2026 |
| OneLake shortcut | no database engine of this kind is among the shortcut targets the page names | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/onelake/onelake-shortcuts) | L | 27 Dec 2026 |

Mirroring and change data capture change how the source runs: ARCHIVELOG mode takes a shutdown and restart when it is off, and the archived logs need disk. That is the database administrator's decision; without it the route is a Copy job, in full or by a watermark column. The versions differ from page to page: mirroring says 10 and later, the copy activity 11g and later, Power Query 12c (12.1.0.2) and later.

## Data products

From this database's tables alone, once the plan is checked: the API for GraphQL, the Power BI semantic model (Direct Lake) and report, the Fabric IQ ontology (preview), T-SQL views, the silver notebook, gold views, a pipeline, the data agent and a drift monitor. Each answers with a dry run first and is created only when you say yes ([Choose what to build](https://krusgraph.com/docs/items)).

With other systems:

- Whatever the landed tables hold: a table that matches a known master's names is read as that master

## Flow sketch

```mermaid
flowchart LR
  S["Oracle Database"] --> P["Mirroring through a data gateway, or Copy job"]
  P --> L["OneLake: lakehouse or mirrored database"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```
