<!-- written by tools/system_pages.py from fabric_backend/page_templates/systems/snowflake-databricks.md: edit that file -->
# Snowflake and Azure Databricks tables in Fabric

If Snowflake or Azure Databricks is where your tables live, Fabric can mirror them, and Krusgraph reads the mirror like any other
source. What does not come along is what the platform knew about keys, so they are found again and counted.

**Kind:** Data platforms. **Keys:** None come with the mirror; from the names and the rows. **Switch:** –.

One page of [the systems overview](../SYSTEMS.md); the same page is on the site at [krusgraph.com/docs/systems/snowflake-databricks](https://krusgraph.com/docs/systems/snowflake-databricks).

## From the system to Fabric items

```mermaid
flowchart LR
  S["Snowflake and Azure Databricks tables in Fabric"] --> P["Mirroring"]
  P --> L["OneLake: a mirrored database, or shortcuts to the catalog's tables"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```

## The way into Fabric

- **Snowflake**: mirroring of a database, or of its metadata only: [Learn, the mirroring overview](https://learn.microsoft.com/en-us/fabric/mirroring/overview).
- **Azure Databricks**: the mirrored catalog. The structure is mirrored, and the data is read where it is through shortcuts:
  [Learn, the mirroring overview](https://learn.microsoft.com/en-us/fabric/mirroring/overview).

You set the mirror up. [Tables mirrored from Snowflake or Azure Databricks](https://krusgraph.com/docs/concepts/mirrored-snowflake-databricks) has the
sources, the details and what a plan on such tables can and cannot say.

## Keys to expect

- No declared key or link was found to follow a table into the mirror, so the rules that read declarations (K0 and R0) find
  nothing.
- The names do follow. `CUSTOMER_ID` in two tables is found; a prefix per table, as in `C_CUSTKEY` and `O_CUSTKEY`, is read
  past when what follows it is the same.

## What Krusgraph knows

There is no pack for a platform: it holds whatever you put in it. If the tables are a known system's, say Salesforce objects
loaded with their own names, that system's pack is used. Everything else goes by the general rules, and `validate_plan` counts it.

## Traps

- **A key declared there is not enforced there.** Databricks and Snowflake's standard tables do not stop a duplicate
  because a primary key was declared. Count it, also when you know the declaration.
- **A mirror has every layer.** Raw, cleaned and finished tables can hold the same orders three times. Plan one schema at a time.

## Data products

Krusgraph drafts [every item it builds](https://krusgraph.com/docs/items) from the checked plan of the mirrored tables. The items are made in Fabric and
read the mirror; nothing is written back.

## A first step

Three tables with a prefix per table. Save this as `columns.csv`:

```csv columns.csv
TABLE_NAME,COLUMN_NAME,DATA_TYPE
CUSTOMER,C_CUSTKEY,decimal
CUSTOMER,C_NAME,varchar
ORDERS,O_ORDERKEY,decimal
ORDERS,O_CUSTKEY,decimal
LINEITEM,L_ORDERKEY,decimal
LINEITEM,L_LINENUMBER,decimal
LINEITEM,L_EXTENDEDPRICE,decimal
```

[Install the command](https://krusgraph.com/local) and run:

```bash
krusgraph relationships --columns columns.csv --human
```

```text
source: columns list columns.csv (3 tables) (schema dbo, 3 tables)
3 tables, 3 with keys, 2 relationships
  key CUSTOMER(C_CUSTKEY)  [K2]
  key ORDERS(O_ORDERKEY)  [K2]
  key LINEITEM(L_ORDERKEY, L_LINENUMBER)  [K5]
  ORDERS.O_CUSTKEY -> CUSTOMER.C_CUSTKEY  [R2]
  LINEITEM.L_ORDERKEY -> ORDERS.O_ORDERKEY  [R1]
next: krusgraph plan with the same source checks these against the rows
```

Look at the rule beside each line: it says what the key or link was read from, and [the rules are explained
here](https://krusgraph.com/docs/concepts/how-relationships-are-inferred).

## Not read, not tried

- No mirrored Snowflake or Databricks table has been read by Krusgraph in a customer's Fabric. Not yet tried live.
- That no declared key follows is our reading of the pages; none says so in as many words.

## Sources

- Microsoft Learn: [the mirroring overview](https://learn.microsoft.com/en-us/fabric/mirroring/overview), read 27 December 2026. The other pages are listed on [the page
  about mirrored tables](https://krusgraph.com/docs/concepts/mirrored-snowflake-databricks).
- In the repository, for the two platforms' own side: [Snowflake](../SNOWFLAKE.md), [Databricks](../DATABRICKS.md).
- Krusgraph is independent and not affiliated with Snowflake or Databricks.
