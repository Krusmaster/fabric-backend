<!-- written by tools/system_pages.py from fabric_backend/page_templates/systems/db2.md: edit that file -->
# IBM Db2

A Db2 database usually belongs to a business system that has been running for a long time, with table and column names of six
or eight letters. The names still carry the links, as long as somebody checks what a short name was taken to mean.

**Kind:** Databases. **Keys:** The declared keys, else from the names and the rows. **Switch:** `KRUSGRAPH_DB_EXPORT`.

One page of [the systems overview](../SYSTEMS.md); the same page is on the site at [krusgraph.com/docs/systems/db2](https://krusgraph.com/docs/systems/db2).

## From the system to Fabric items

```mermaid
flowchart LR
  S["IBM Db2"] --> P["A Copy job, through a data gateway"]
  P --> L["OneLake: tables in a lakehouse"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```

## The way into Fabric

- **Copy job** (rule I5): full load, or incremental by a watermark column. Db2 is a source only and is not in the change data
  capture table: [Learn, Copy job connectors](https://learn.microsoft.com/en-us/fabric/data-factory/copy-job-connectors).
- **A gateway in every case**, also when the database is online: [Learn, the Db2
  connection](https://learn.microsoft.com/en-us/fabric/data-factory/connector-ibm-db2-database).
- **A right in Db2.** The driver's package has to be bound once. On z/OS and IBM i that takes the Db2 administrator:
  [Learn, Power Query's Db2 page](https://learn.microsoft.com/en-us/power-query/connectors/ibm-db2-database).
- **Dataflow Gen2 and pipelines** have the connector too: [Learn](https://learn.microsoft.com/en-us/fabric/data-factory/connector-ibm-db2-database-overview).
- **Not mirroring and not a shortcut**: Db2 is not on [the mirroring list](https://learn.microsoft.com/en-us/fabric/mirroring/overview), nor among [the shortcut
  targets](https://learn.microsoft.com/en-us/fabric/onelake/onelake-shortcuts).

## Keys to expect

Whatever the database declares, and on older systems often nothing. Short names such as `ORDNO` and `CUSTNO` repeat from table to
table, so the links are found. A line number can hide behind a name such as `LINNO`. If the database belongs to Infor M3, start
at [the Infor M3 page](INFOR-M3.md).

## What Krusgraph knows

Behind `KRUSGRAPH_DB_EXPORT`, a generic source card: the route, what the administrator does first and the questions to ask, such as
which Db2 it is (for Linux, UNIX and Windows, for i, or for z/OS). There is no export script for Db2 yet, so its declared keys
cannot be planned or counted before the move.

## Traps

- **A short name can be read wrong.** In the example below the plan takes the item number for part of the key. The count on
  the rows shows it.
- **Two pages, two answers on incremental copy.** The Copy job table gives Db2 a watermark load; the Db2 connector's own page says
  full load only. Try one table before you plan on it.
- **The version is not stated.** Which Db2 versions the connector takes was not found on the pages read.

## Data products

Krusgraph drafts [every item it builds](https://krusgraph.com/docs/items) from the checked plan. With other systems: a table that matches a known
system's names is read as that system's. With `KRUSGRAPH_OWN_MASTERS`, a database with one customer, product or supplier table by
name joins the match.

## A first step

Order 10 has the same item on two lines. Save the three files:

`data/CUST.csv`:

```csv data/CUST.csv
CUSTNO,NAME
1,Alpha AB
2,Bravo AB
```

`data/ORDHDR.csv`:

```csv data/ORDHDR.csv
ORDNO,CUSTNO
10,1
11,2
```

`data/ORDDTL.csv`:

```csv data/ORDDTL.csv
ORDNO,LINNO,ITEMNO
10,1,A
10,2,A
11,1,B
```

[Install the command](https://krusgraph.com/local) and run:

```bash
krusgraph plan --folder data --human
```

```text
source: 3 table(s) from data (schema data, 3 tables)
NEEDS A LOOK: 2 of 3 keys unique, 2 of 2 relationships hold without orphans
  key CUST(CUSTNO): unique in all 2 rows
  key ORDHDR(ORDNO): unique in all 2 rows
  key ORDDTL(ORDNO, ITEMNO): not unique: 1 duplicate rows (2 distinct values in 3 rows)
  ORDDTL.ORDNO -> ORDHDR: holds for all 3 rows with a value
  ORDHDR.CUSTNO -> CUST: holds for all 2 rows with a value
Counts and verdicts only, never a row value. Read-only.
```

The links hold, and the key of `ORDDTL` does not: one order can have the same item twice. The line number is the key. Give it to
`plan_backend`:

```json plan_backend
{"keys": {"ORDDTL": ["ORDNO", "LINNO"]}}
```

```text
3 tables, 3 with keys, 2 relationships
  key CUST(CUSTNO)  [K2]
  key ORDDTL(ORDNO, LINNO)  [K1]
  key ORDHDR(ORDNO)  [K2]
  ORDDTL.ORDNO -> ORDHDR.ORDNO  [R1]
  ORDHDR.CUSTNO -> CUST.CUSTNO  [R1]
```

This is why every key is counted before anything is built on it.

## Not read, not tried

- The card has not been used with a real Db2 database, and no route above has been run by Krusgraph. Not yet tried live.
- IBM's own documentation.

## Sources

- Microsoft Learn, read 27 December 2026: [Copy job connectors](https://learn.microsoft.com/en-us/fabric/data-factory/copy-job-connectors), [the Db2
  connection](https://learn.microsoft.com/en-us/fabric/data-factory/connector-ibm-db2-database), [the Db2
  connector](https://learn.microsoft.com/en-us/fabric/data-factory/connector-ibm-db2-database-overview), [Power Query's Db2 page](https://learn.microsoft.com/en-us/power-query/connectors/ibm-db2-database), [the mirroring
  overview](https://learn.microsoft.com/en-us/fabric/mirroring/overview) and [shortcuts](https://learn.microsoft.com/en-us/fabric/onelake/onelake-shortcuts).
- In the repository: [data that is not in Fabric yet](../NOT-IN-FABRIC-YET.md).
- Krusgraph is independent and not affiliated with IBM.
