---
name: SQL Server (a line-of-business database)
menu: SQL Server
kind: database
repo: SQL-SERVER.md
options: Mirroring (I4); Copy job (I5); Dataflow Gen2
keys: The declared keys, else from the names and the rows
across: By the tables that land
switch: `KRUSGRAPH_DB_EXPORT` (the export and the count before the move; the card needs none)
route: Mirroring, or a Copy job
lands: a mirrored database, or tables in a lakehouse
---
Behind many business systems there is a SQL Server database, and it often says what its keys and links are. A copy in Fabric
seldom has those declarations. {{PRODUCT}} can plan from them before the move, from a file your database
administrator makes.

#### The way into Fabric

- **Mirroring for SQL Server** (rule I4): versions 2016 to 2022 use change data capture, and 2025 goes through Azure Arc. A
  server behind a firewall needs a gateway: [Learn](https://learn.microsoft.com/en-us/fabric/mirroring/sql-server).
- **Azure SQL Database**: the vCore tiers, and DTU from 100 DTU. A table without a primary key is taken too. Not while
  change data capture or Azure Synapse Link is on: [Learn, limits](https://learn.microsoft.com/en-us/fabric/mirroring/azure-sql-database-limitations).
- **Azure SQL Managed Instance**: it depends on the update policy. On the SQL Server 2022 policy it uses change data capture
  and needs a primary key: [Learn, limits](https://learn.microsoft.com/en-us/fabric/mirroring/azure-sql-managed-instance-limitations).
- **Copy job** (I5) and **Dataflow Gen2** have SQL Server connectors: [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview).

#### Keys to expect

Whatever the database declares. A landed copy seldom declares anything, so {{PRODUCT}} reads the names (`CustomerID` in
`Orders` and in `Customers`) and then counts the rows. A table without a declared key in the source is worth asking about
before it lands: it may hold duplicates today.

#### What {{PRODUCT}} knows

- **A generic source card**, no switch needed. It has no list of tables, so name the ones your question needs.
- **An export and a count before the move**, behind `KRUSGRAPH_DB_EXPORT`: a read-only script your administrator runs writes
  tables, columns, keys and links to one file, and a second script counts whether they hold. {{PRODUCT}} never connects.
  [How the scripts work](https://github.com/Krusmaster/fabric-backend/blob/main/docs/DB-EXPORT.md).
- **If a known system owns the database**, use its page: [Business Central](/docs/systems/business-central) on premises, for
  example.

#### Traps

- **A vendor's database is not yours to change.** Change data capture is a change. Ask the vendor of the business system before
  you turn it on.
- **A declared link can be untrusted.** SQL Server lets a foreign key be added or re-enabled without checking the rows that are
  there. Count it.
- **A database can lie about its keys by leaving them out.** Many business systems keep their rules in the program and declare
  nothing.

#### Data products

{{PRODUCT}} drafts [every item it builds](/docs/items) from the checked plan. With other systems: a table that matches a known
system's names is read as that system's. With `KRUSGRAPH_OWN_MASTERS`, a database with one customer, product or supplier table by
name joins the match.

#### A first step

Ask for an ingest plan. An operator turns on `KRUSGRAPH_INGEST_PLAN` for the tool; then `ingest_plan_draft` takes:

```json ingest_plan_draft
{"need": "revenue per customer", "systems": ["SQL Server"], "has": ["sql_server:sql_on_premises"]}
```

Its answer, cut to the route and the questions:

```text
SQL Server (an ERP or line-of-business database): route I4, Mirroring for SQL Server (2016-2022 through a gateway; 2025 with Azure Arc; Azure SQL with its managed identity)
  question: Which tables does the need read? A database has no fixed object list: name them, or land the schema and let plan_backend read it.
```

Then see what your column names give. Save a list like this one, which `INFORMATION_SCHEMA.COLUMNS` holds, as `columns.csv`:

```csv columns.csv
TABLE_NAME,COLUMN_NAME,DATA_TYPE
Customers,CustomerID,int
Customers,CompanyName,nvarchar
Orders,OrderID,int
Orders,CustomerID,int
Orders,ShipToID,int
OrderLines,OrderID,int
OrderLines,LineNo,int
OrderLines,Amount,decimal
```

```bash
krusgraph relationships --columns columns.csv --human
```

```text
source: columns list columns.csv (3 tables) (schema dbo, 3 tables)
3 tables, 3 with keys, 2 relationships
  key Customers(CustomerID)  [K2]
  key Orders(OrderID)  [K2]
  key OrderLines(OrderID, LineNo)  [K5]
  Orders.CustomerID -> Customers.CustomerID  [R1]
  OrderLines.OrderID -> Orders.OrderID  [R1]
next: krusgraph plan with the same source checks these against the rows
```

`ShipToID` got no link, because no table here is keyed by it. {{PRODUCT}} leaves it out and does not guess. The command comes with
[the local install](/local).

#### Not read, not tried

- The two scripts were run on SQL Server 2022 with invented data, on no other version.
- Not yet tried live: no customer's database has been mirrored or copied with these steps by {{PRODUCT}}.

#### Sources

- Microsoft Learn: [mirroring for SQL Server](https://learn.microsoft.com/en-us/fabric/mirroring/sql-server), [Azure SQL Database
  limits](https://learn.microsoft.com/en-us/fabric/mirroring/azure-sql-database-limitations), [Managed Instance
  limits](https://learn.microsoft.com/en-us/fabric/mirroring/azure-sql-managed-instance-limitations) and [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview), read 27 December 2026.
- In the repository: [data that is not in Fabric yet](https://github.com/Krusmaster/fabric-backend/blob/main/docs/NOT-IN-FABRIC-YET.md), [the export and the count](https://github.com/Krusmaster/fabric-backend/blob/main/docs/DB-EXPORT.md).
- {{PRODUCT}} is independent and not affiliated with Microsoft.
