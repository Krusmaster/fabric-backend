<!-- written by tools/system_pages.py from fabric_backend/page_templates/systems/superoffice.md: edit that file -->
# SuperOffice

SuperOffice calls a company a contact, a deal a sale, and the people persons. It also has two sets of names: the API's and the
database's. Which one lands depends on whether SuperOffice runs in the vendor's cloud or on a SQL Server of your own.

**Kind:** CRM. **Keys:** API: `Contact`: `ContactId`, `Sale`: `SaleId`; database: `contact`: `contact_id`, `sale`: `sale_id`. **Switch:** `KRUSGRAPH_SOURCE_CARDS2` (the card), `KRUSGRAPH_CARD_MASTERS` (the match).

One page of [the systems overview](../SYSTEMS.md); the same page is on the site at [krusgraph.com/docs/systems/superoffice](https://krusgraph.com/docs/systems/superoffice).

## From the system to Fabric items

```mermaid
flowchart LR
  S["SuperOffice"] --> P["A notebook or tool over the API, or mirroring of your own SQL Server"]
  P --> L["OneLake: tables in a lakehouse or a mirrored database, in the API's names or the database's"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```

## The way into Fabric

- **No connector.** SuperOffice is in neither [Fabric's connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) nor [Power Query's list](https://learn.microsoft.com/en-us/power-query/connectors/).
- **In the vendor's cloud**: [the REST API](https://www.npmjs.com/package/@superoffice/webapi) (rule I7), read by a notebook in your own Fabric or by a
  data-movement tool you already have.
- **On your own SQL Server**: [mirroring](https://learn.microsoft.com/en-us/fabric/mirroring/sql-server) (I4), from SQL Server 2016 to 2022 with change data
  capture through a gateway, and 2025 with Azure Arc. Copy job (I5) is the other way, with `updated` as the watermark. Say
  `sql_on_premises` to `ingest_plan_draft`, and the plan proposes mirroring.
- **A file export** (I8) for a first try: put the files in a lakehouse's Files, or hand them to Krusgraph's file path.

## Keys to expect

| | From the API | From the database |
|---|---|---|
| Company | `Contact`: `ContactId`, `Name`, `OrgNr` | `contact`: `contact_id`, `name`, `orgNr` |
| Sale | `Sale`: `SaleId`, the company inside `Contact` | `sale`: `sale_id`, `contact_id` |
| Changed since | `UpdatedDate` | `updated` |

## What Krusgraph knows

**A source card**, behind `KRUSGRAPH_SOURCE_CARDS2`: the company and the sale by both sets of names, the two routes and the
questions. **A customer master**, with `KRUSGRAPH_CARD_MASTERS` too: the company, matched on `OrgNr`. There is no pack, so the
general rules find the links.

## Traps

- **`SaleHist` holds a copy of a sale for every edit.** Landed next to `sale` it looks like more sales. Leave it out of sums, or
  use it for how the amount changed.
- **Deleted rows stay in the table** (`deleted` is not zero). A deleted copy of a company also stops the match: two rows share
  the organisation number, and Krusgraph then joins neither.
- **`OrgNr` is "VAT number or similar".** One company has the organisation number, another the VAT number with a country code.
  They do not compare as they are.
- **Quotes are nested.** A sale has a quote, the quote has versions, a version has alternatives, and the lines are on the
  alternative. Take the accepted alternative of the active version, or every version is counted.
- **A sale's status** is 1 open, 2 sold, 3 lost, 4 stalled. Its amount is in the sale's own currency.
- **The ERP's keys may already be there.** When SuperOffice is connected to the ERP, `ErpExternalKey.ErpKey` holds them, by way of
  `ErpInternalKey`. Its `recordId` can be a company or a person: read `tableId` with it. Look for this before any match on names.
- **`number1` and `number2` are free fields**, often used for the ERP's customer number. Ask.

## Data products

Krusgraph drafts [every item it builds](https://krusgraph.com/docs/items) from the checked plan. What these tables carry: companies, the pipeline, sold
amounts, and how an amount changed over time.

With other systems, once a person has accepted the links: **one customer**, with `KRUSGRAPH_CARD_MASTERS`, on the organisation
number and by name for your review. Next to an ERP, sold and invoiced amounts are two measures and are never added.

## A first step

Four companies, one of them a deleted copy, three sales and two history rows, in the database's names. Save the three files:

`data/contact.csv`:

```csv data/contact.csv
contact_id,name,orgNr,deleted
1,Alpha AB,9999001531,0
2,Bravo AB,9999002067,0
3,Charlie AB,SE999900359401,0
4,Bravo AB,9999002067,1
```

`data/sale.csv`:

```csv data/sale.csv
sale_id,contact_id,amount,status
11,1,9000,2
12,2,4000,1
13,3,2000,2
```

`data/SaleHist.csv`:

```csv data/SaleHist.csv
salehist_id,sale_id,amount,updated
91,11,7000,2026-10-01
92,11,8000,2026-10-15
```

[Install the command](https://krusgraph.com/local) and run:

```bash
krusgraph plan --folder data --human
```

```text
source: 3 table(s) from data (schema data, 3 tables)
PASSED: 3 of 3 keys unique, 2 of 2 relationships hold without orphans
  key SaleHist(salehist_id): unique in all 2 rows
  key contact(contact_id): unique in all 4 rows
  key sale(sale_id): unique in all 3 rows
  SaleHist.sale_id -> sale: holds for all 2 rows with a value
  sale.contact_id -> contact: holds for all 3 rows with a value
Counts and verdicts only, never a row value. Read-only.
```

Every link holds, and a total can still be wrong:

| Question | SEK |
|---|---|
| Sold (`status` 2) in `sale` | 11,000 |
| The same with the history added | 26,000 |

The rows are part of [the invented ones the tests run](../../tests/fixtures/system_rows.py).

## Not read, not tried

- The vendor's documentation site could not be opened: the API's sign-in and limits were not read, nor which databases the
  vendor takes besides SQL Server.
- Whether your support agreement allows change data capture in the database: ask your supplier.
- Not yet tried live: no SuperOffice database or API has been read.

## Sources

- The vendor's own packages, read 28 December 2026: [@superoffice/webapi](https://www.npmjs.com/package/@superoffice/webapi) 12.8.1437 on npm (ISC), and the database
  dictionary in [SuperOffice.NetServer.Core](https://www.nuget.org/packages/SuperOffice.NetServer.Core) 11.13.1541 on NuGet, whose configuration example names SQL Server. Names only.
- [The company in the vendor's documentation source](https://github.com/SuperOfficeDocs/superoffice-docs/blob/main/docs/en/api/reference/restful/rest/Contact/v1ContactEntity_GetContactEntity.md), read 27 December 2026.
- Microsoft Learn: [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) (page date 30 October 2026) and [Power Query's list of connectors](https://learn.microsoft.com/en-us/power-query/connectors/)
  (8 October 2026), read 28 December 2026.
  Also [mirroring from SQL Server](https://learn.microsoft.com/en-us/fabric/mirroring/sql-server).
- In the repository: [source cards 2](../SOURCE-CARDS-2.md).
- Krusgraph is independent and not affiliated with SuperOffice.
