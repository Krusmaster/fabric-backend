<!-- written by tools/system_pages.py from fabric_backend/page_templates/systems/files.md: edit that file -->
# Files (Excel or CSV exports)

A file declares nothing: no keys, no types, no links. That makes files the case where counting the rows matters most, and also
the easiest one to try, since a folder of CSV files is all Krusgraph needs to make a plan on your own machine.

**Kind:** Files and formats. **Keys:** From the names and the rows. **Switch:** –.

One page of [the systems overview](../SYSTEMS.md); the same page is on the site at [krusgraph.com/docs/systems/files](https://krusgraph.com/docs/systems/files).

## From the system to Fabric items

```mermaid
flowchart LR
  S["Files (Excel or CSV exports)"] --> P["A shortcut to the folder, or an upload"]
  P --> L["OneLake: tables in a lakehouse"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```

## The way into Fabric

- **A OneLake shortcut** (rule I2) to a SharePoint or OneDrive folder, with the csvToDelta transform, which
  makes Delta tables of the CSV files: [Learn, create a shortcut](https://learn.microsoft.com/en-us/rest/api/fabric/core/onelake-shortcuts/create-shortcut).
- **Upload** (I8): Krusgraph's file path, or a lakehouse's Files.
- **Dataflow Gen2** has connectors for Excel workbooks, text and CSV, folders and SharePoint folders: [the connector
  overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview).
- **An Excel workbook** is not taken by the shortcut transform. Use Dataflow Gen2, or upload it.

## Keys to expect

A column named after the sheet, such as `Customer No` in `customers.csv`. The plan proposes it from the name, and the count says
whether it is unique. Decide first what one row is: a customer, or a customer per year.

## What Krusgraph knows

A generic source card and a file path that plans CSV and Excel files, no switch needed. You can try three tables without an
account on [the check page](https://krusgraph.com/check), and a folder of files with [the local install](https://krusgraph.com/local).

## Traps

- **An export is a picture of one day.** It is out of date tomorrow unless someone exports again.
- **Excel changes numbers.** Leading zeros disappear and long numbers are rounded, so `0010001` and 10001 no longer meet. Export
  numbers that are names as text.
- **A total row is a row.** A last line that says "Total" is summed with the others. Take it out.
- **Two exports, two days.** An order can be in one file before its customer is in the other. The count shows it as a row that
  points at nothing.

## Data products

Krusgraph drafts [every item it builds](https://krusgraph.com/docs/items) from the checked plan. With other systems: if the files are a known
system's tables, with their own names, they are read as that system's.

## A first step

Order 3 is for a customer who is not in the customer file. Save the two files:

`data/customers.csv`:

```csv data/customers.csv
Customer No,Name
1001,Alpha AB
1002,Bravo AB
1003,Charlie AS
```

`data/orders.csv`:

```csv data/orders.csv
Order No,Customer No,Amount
1,1001,250
2,1001,100
3,1004,500
```

[Install the command](https://krusgraph.com/local) and run:

```bash
krusgraph plan --folder data --human
```

```text
source: 2 table(s) from data (schema data, 2 tables)
NEEDS A LOOK: 2 of 2 keys unique, 0 of 1 relationships hold without orphans
  key customers(Customer No): unique in all 3 rows
  key orders(Order No): unique in all 3 rows
  orders.Customer No -> customers: 1 of 3 rows (33.3%) point at nothing
Counts and verdicts only, never a row value. Read-only.
```

A report that joins the two shows 350, and the files hold 850. Now you know before the report does.

## Not read, not tried

- How the shortcut transform handles a changed column, or a file with another separator, was not read.
- Not yet tried live: the shortcut and its transform have not been run by Krusgraph.

## Sources

- Microsoft Learn: [create a shortcut](https://learn.microsoft.com/en-us/rest/api/fabric/core/onelake-shortcuts/create-shortcut), read 22 December 2026; [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview), read 27 December 2026.
- The card: [source cards](../INGEST-PLAN.md#the-source-cards).
- Krusgraph is independent and not affiliated with Microsoft.
