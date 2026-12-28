<!-- written by tools/system_pages.py from fabric_backend/page_templates/systems/oracle.md: edit that file -->
# Oracle Database

Mirroring an Oracle database changes how the database runs: it has to keep its logs, and turning that on can take a restart.
So the first conversation is with the database administrator, and the second choice, a Copy job, needs none of it.

**Kind:** Databases. **Keys:** The declared keys, else from the names and the rows. **Switch:** `KRUSGRAPH_DB_EXPORT`.

One page of [the systems overview](../SYSTEMS.md); the same page is on the site at [krusgraph.com/docs/systems/oracle](https://krusgraph.com/docs/systems/oracle).

## From the system to Fabric items

```mermaid
flowchart LR
  S["Oracle Database"] --> P["Mirroring through a data gateway, or a Copy job"]
  P --> L["OneLake: a mirrored database, or tables in a lakehouse"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```

## The way into Fabric

- **Mirroring** (rule I4) from version 10 with LogMiner: on premises, in a virtual machine, on Oracle Cloud Infrastructure,
  Exadata or Oracle Database@Azure: [Learn](https://learn.microsoft.com/en-us/fabric/mirroring/oracle).
- **What it needs**: an on-premises data gateway in every case, ARCHIVELOG mode, supplemental logging, and a primary key or
  unique index on each table. At most 1,000 tables: [Learn, limits](https://learn.microsoft.com/en-us/fabric/mirroring/oracle-limitations).
- **Copy job** (I5): full load, a watermark column, or change data capture: [Learn, Copy job
  connectors](https://learn.microsoft.com/en-us/fabric/data-factory/copy-job-connectors). Change data capture needs Oracle 11g, ARCHIVELOG mode, supplemental logging
  and gateway 3000.310, each or later: [Learn](https://learn.microsoft.com/en-us/fabric/data-factory/cdc-copy-job-oracle).
- **Dataflow Gen2 and pipelines** have the Oracle database connector: [Learn](https://learn.microsoft.com/en-us/fabric/data-factory/connector-oracle-database-overview).
- **No shortcut** points at an Oracle database: [Learn, shortcuts](https://learn.microsoft.com/en-us/fabric/onelake/onelake-shortcuts).

## Keys to expect

Whatever the database declares. After landing Krusgraph reads names such as `CUSTOMER_ID` in `ORDERS` and in `CUSTOMERS`, and counts
the rows. If a business system owns the database its names may be known already; Oracle's own suite has [a page of its
own](ORACLE-EBS.md).

## What Krusgraph knows

Behind `KRUSGRAPH_DB_EXPORT`, a generic source card: the routes, what each needs from the administrator, and the questions to
ask. There is no export script for Oracle yet, so the declared keys and links cannot be planned or counted before the move.
After landing, `plan_backend` finds them by its rules and `validate_plan` counts them.

## Traps

- **Long names are left out.** Mirroring takes no table whose name has 30 characters or more.
- **So are some columns.** `CLOB`, `BLOB` and plain `TIMESTAMP` are not among the types the limits page lists.
- **`NUMBER` without a precision** can hold more digits than a column in Fabric. Read its largest value before you choose the
  type.
- **The versions differ by page.** Mirroring says 10 and later, the copy activity 11g, Power Query 12c (12.1.0.2). Check the one
  for the route you choose.
- **The archived logs need disk.** They are kept until the mirror has read them.

## Data products

Krusgraph drafts [every item it builds](https://krusgraph.com/docs/items) from the checked plan. With other systems: a table that matches a known
system's names is read as that system's. With `KRUSGRAPH_OWN_MASTERS`, a database with one customer, product or supplier table by
name joins the match.

## A first step

Save this as `columns.csv`:

```csv columns.csv
TABLE_NAME,COLUMN_NAME,DATA_TYPE
CUSTOMERS,CUSTOMER_ID,number
CUSTOMERS,CUST_NAME,varchar2
ORDERS,ORDER_ID,number
ORDERS,CUSTOMER_ID,number
ORDER_ITEMS,ORDER_ID,number
ORDER_ITEMS,LINE_ITEM_ID,number
ORDER_ITEMS,PRODUCT_ID,number
PRODUCTS,PRODUCT_ID,number
```

[Install the command](https://krusgraph.com/local) and run:

```bash
krusgraph relationships --columns columns.csv --human
```

```text
source: columns list columns.csv (4 tables) (schema dbo, 4 tables)
4 tables, 3 with keys, 3 relationships
  key CUSTOMERS(CUSTOMER_ID)  [K2]
  key ORDERS(ORDER_ID)  [K2]
  key PRODUCTS(PRODUCT_ID)  [K2]
  ORDERS.CUSTOMER_ID -> CUSTOMERS.CUSTOMER_ID  [R1]
  ORDER_ITEMS.ORDER_ID -> ORDERS.ORDER_ID  [R1]
  ORDER_ITEMS.PRODUCT_ID -> PRODUCTS.PRODUCT_ID  [R1]
next: krusgraph plan with the same source checks these against the rows
```

`ORDER_ITEMS` got no key: is it `LINE_ITEM_ID` alone, or the order and that number? The names cannot say. You can:

```json plan_backend
{"keys": {"ORDER_ITEMS": ["ORDER_ID", "LINE_ITEM_ID"]}}
```

```text
4 tables, 4 with keys, 3 relationships
  key CUSTOMERS(CUSTOMER_ID)  [K2]
  key ORDERS(ORDER_ID)  [K2]
  key ORDER_ITEMS(ORDER_ID, LINE_ITEM_ID)  [K1]
  key PRODUCTS(PRODUCT_ID)  [K2]
  ORDERS.CUSTOMER_ID -> CUSTOMERS.CUSTOMER_ID  [R1]
  ORDER_ITEMS.ORDER_ID -> ORDERS.ORDER_ID  [R1]
  ORDER_ITEMS.PRODUCT_ID -> PRODUCTS.PRODUCT_ID  [R1]
```

## Not read, not tried

- The card has not been used with a real Oracle database, and no route above has been run by Krusgraph. Not yet tried live.
- Oracle's own documentation of LogMiner and of what each edition allows.

## Sources

- Microsoft Learn, read 27 December 2026: [mirroring](https://learn.microsoft.com/en-us/fabric/mirroring/oracle), [its limits](https://learn.microsoft.com/en-us/fabric/mirroring/oracle-limitations), [Copy
  job connectors](https://learn.microsoft.com/en-us/fabric/data-factory/copy-job-connectors), [change data capture from
  Oracle](https://learn.microsoft.com/en-us/fabric/data-factory/cdc-copy-job-oracle), [the Oracle connector](https://learn.microsoft.com/en-us/fabric/data-factory/connector-oracle-database-overview) and
  [shortcuts](https://learn.microsoft.com/en-us/fabric/onelake/onelake-shortcuts).
- In the repository: [data that is not in Fabric yet](../NOT-IN-FABRIC-YET.md).
- Krusgraph is independent and not affiliated with Oracle.
