# SuperOffice CRM

Written 28 December 2026 by round SYSPAGE2. One page of [the systems overview](../SYSTEMS.md); every system page has the same four parts. Krusgraph reads these tables when the data is in Fabric; it never connects to the system itself, and it is not affiliated with the system's vendor. A card or pack is not a connector.

**Category:** CRM. **Keys:** `Contact`: `ContactId`; `Sale`: `SaleId`; in the database `contact`: `contact_id`, `sale`: `sale_id`. **Switch:** `KRUSGRAPH_SOURCE_CARDS2` (the source card), `KRUSGRAPH_CARD_MASTERS` (the match).

**In depth:** [Source cards 2](../SOURCE-CARDS-2.md).

## What Krusgraph knows

A source card, no pack. SuperOffice calls a company a **contact** and a deal a **sale**; the people are `person`. The card knows the company and the sale by two sets of names: the API's and the database's.

### Two ways in, two sets of names

| | The vendor's cloud | An installation of your own |
|---|---|---|
| Way into Fabric | the REST API (I7) | mirroring (I4) or Copy job (I5), when the database is SQL Server |
| Company | `Contact`: `ContactId`, `Name`, `OrgNr` | `contact`: `contact_id`, `name`, `orgNr` |
| Sale | `Sale`: `SaleId`, the company inside `Contact` | `sale`: `sale_id`, `contact_id` |
| Changed since | `UpdatedDate` | `updated` |

Say `sql_on_premises` to `ingest_plan_draft` when the database is your own SQL Server; the plan then proposes mirroring.

### Traps

- **`SaleHist` holds a copy of a sale for every edit.** Landed next to `sale` it looks like more sales. Leave it out of sums, or use it for what it is: how the amount changed.
- **Deleted rows stay in the table** (`deleted` is not zero). A deleted copy of a company also stops the match: see the example.
- **`OrgNr` is "VAT number or similar".** One company has the organisation number, another the VAT number with country code. They do not compare as they are.
- **Quotes are nested.** A sale has one quote, a quote several versions, a version several alternatives, and the lines are on the alternative. A sum over quote lines counts every version. Take the accepted alternative of the active version.
- **A sale's status** is 1 open, 2 sold, 3 lost, 4 stalled; its amount is in the sale's own currency.
- **The ERP's own keys may already be there.** If SuperOffice is connected to the ERP, `ErpExternalKey.ErpKey` holds them, by way of `ErpInternalKey`, whose `recordId` points at a company, a person or another table by `tableId`. A join on `recordId` alone mixes them. This is worth looking for before any match on names.
- **`number1` and `number2` are free fields**, often used for the ERP's customer number. Ask.

### An example on invented rows

The rows are invented (`tests/fixtures/system_rows.py`) and run through the plan, the counts and the doubled totals in SQLite (`tests/test_syspage2_systems.py`), not in Fabric.

Four companies (one of them a deleted copy of Bravo AB), three sales, two history rows, in the database's names. The count says: 3 of 3 keys unique, 3 of 3 relationships hold without orphans. The doubled total check says that `sale.amount` repeats 2 times on `SaleHist`.

| Question | SEK |
|---|---|
| Sold (`status` 2) in `sale` | 11,000 |
| The same with the history added | 26,000 |

Matched with a [Spiris](SPIRIS.md) of two customers on the organisation number, both are found, but only one would be joined: "1 spiris.customers row shares an identifier with more than one superoffice.contact row: never joined". Without the deleted row, both are joined.

### Not read and not tried

- The vendor's documentation site was not reachable: the sign-in and the limits of the API are not read, nor which databases the vendor takes besides SQL Server.
- Whether your support agreement allows change data capture in the database: ask your supplier.
- No SuperOffice database or API has been read, and nothing has been landed in Fabric. Not yet tried live.

### Where the names come from

Read on 28 December 2026 in the vendor's own packages: [@superoffice/webapi](https://www.npmjs.com/package/@superoffice/webapi) 12.8.1437 on npm (ISC), and the database dictionary in [SuperOffice.NetServer.Core](https://www.nuget.org/packages/SuperOffice.NetServer.Core) 11.13.1541 on NuGet (the vendor's own licence, so only names are taken). The company's API names also on 27 December 2026 in [the vendor's documentation source](https://github.com/SuperOfficeDocs/superoffice-docs/blob/main/docs/en/api/reference/restful/rest/Contact/v1ContactEntity_GetContactEntity.md).

## Integration options

Grade L: read on Microsoft Learn; O: another public page (second hand where it is a search result); repo: Krusgraph's own code; –: no source, "not read". A route marked I1 to I8 is the one the source card proposes, first rule that fits wins ([INGEST-PLAN.md](../INGEST-PLAN.md#the-route-rules)).

| Option | What | Source | Grade | Read |
|---|---|---|---|---|
| Connector | SuperOffice is in neither Fabric's connector overview (page date 30 October 2026) nor Power Query's list (8 October 2026) | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) | L | 28 Dec 2026 |
| A notebook or tool over the REST API (I7) | a notebook in your Fabric, or a data-movement tool you already have (third party) | [npmjs.com](https://www.npmjs.com/package/@superoffice/webapi) | O | 28 Dec 2026 |
| Mirroring (I4) | your own installation on SQL Server: 2016-2022 with change data capture through a gateway, 2025 with Azure Arc | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/mirroring/sql-server) | L | 28 Dec 2026 |
| Copy job (I5) | your own installation on SQL Server, through the gateway, with `updated` as the watermark | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) | L | 28 Dec 2026 |
| File export (I8) | exported tables uploaded or put in a lakehouse's Files | Krusgraph's file path | repo | 28 Dec 2026 |

That the database can be SQL Server is read in the vendor's own package, whose configuration example names it.

## Data products

From this system's tables alone, once the plan is checked: the API for GraphQL, the Power BI semantic model (Direct Lake) and report, the Fabric IQ ontology (preview), T-SQL views, the silver notebook, gold views, a pipeline, the data agent and a drift monitor. Each answers with a dry run first and is created only when you say yes ([Choose what to build](https://krusgraph.com/docs/items)).

With other systems:

- **The shared customer** (`customer_key` across systems, from the customer links a person accepts) ([MULTI-SYSTEM-DEMO.md](../MULTI-SYSTEM-DEMO.md)), with `KRUSGRAPH_CARD_MASTERS`: on `OrgNr` (rule M1), and by name for your review
- Together with an ERP: sold amounts next to invoiced amounts, as two measures. They are never added

## Flow sketch

```mermaid
flowchart LR
  S["SuperOffice CRM"] --> P["API by notebook or tool; or SQL Server mirroring"]
  P --> L["OneLake: lakehouse or mirrored database"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```
