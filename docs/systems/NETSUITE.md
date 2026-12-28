# Oracle NetSuite

Written 28 December 2026 by round SYSPAGE2. One page of [the systems overview](../SYSTEMS.md); every system page has the same four parts. Krusgraph reads these tables when the data is in Fabric; it never connects to the system itself, and it is not affiliated with the system's vendor. A card or pack is not a connector.

**Category:** ERP. **Keys:** none on the card; `id` on each table in the names third parties give. **Switch:** `KRUSGRAPH_SOURCE_CARDS2` (the source card).

**In depth:** [Source cards 2](../SOURCE-CARDS-2.md).

## What Krusgraph knows

A source card with a route, traps and questions, and no object list. Oracle's catalog of records was not reachable, so the card proposes no table. What third parties' open packages say about the tables is below, to help you read your own.

### What third parties say about the tables

| Table | One row is | Columns named |
|---|---|---|
| `transaction` | a document of any type | `id`, `tranid`, `trandate`, `type`, `entity`, `foreigntotal`, `status` |
| `transactionline` | a line of a document | `mainline`, `taxline`, `shipping` |
| `customer`, `vendor`, `item`, `subsidiary`, `currency`, `account` | what the name says | – |

### Traps

- **One table for every document.** Sales orders, invoices, purchase orders and receipts are all in `transaction`, told apart by `type` (`SalesOrd`, `CustInvc`, `PurchOrd`, `VendBill`, `ItemShip`). An order and its invoice are two rows for one sale.
- **The main line.** Among the lines of a document there is one, `mainline` 'T', that stands for the document itself. Next to it are the item lines, and lines for tax and shipping. A sum over all lines counts the sale twice.
- **True and false are 'T' and 'F'**, as text. A filter on 1 or `true` finds nothing.
- **`entity` can be a customer or a supplier**, by the document's type.
- **Subsidiaries and currencies.** One NetSuite can hold several companies. `foreigntotal` is in the document's own currency.
- **Custom fields** have names that begin `custbody_`, `custcol_` or `custentity_`; the label is somewhere else.

### An example on invented rows

The rows are invented (`tests/fixtures/system_rows.py`) and run through the plan, the counts and the doubled totals in SQLite (`tests/test_syspage2_systems.py`), not in Fabric. The line's `transaction` and `amount` and the customer's `companyname` are assumed: the packages do not list them.

Two customers, one order, two invoices, five lines. This is where the count earns its place. From the names alone the plan proposes a link that is wrong, from `tranid` to `transactionline`, and misses the two that are right. The count turns the wrong one down: 3 of 3 rows point at nothing. With `entity` to `customer` and the line's `transaction` to `transaction` confirmed, 2 of 3 relationships hold without orphans, and the third is the wrong one, to reject.

| Question | Amount |
|---|---|
| Sum over all lines | 3,500 |
| Item lines alone | 1,500 |
| Sum of `foreigntotal` over all documents | 3,000 |
| Invoices alone, with tax | 1,750 |

### Not read and not tried

- Oracle's own documentation. Its packages on npm for developers were read and name no table.
- Whether a line's amount is negative on a sale: not read. Look before you sum.
- Nothing has been landed in Fabric. Not yet tried live.

### Where the names come from

Third parties' open packages on npm, read on 28 December 2026: [@lysi/netsuite-mcp](https://www.npmjs.com/package/@lysi/netsuite-mcp) 0.1.0 and netsuite-dev-mcp 1.2.1 (both MIT).

## Integration options

Grade L: read on Microsoft Learn; O: another public page (second hand where it is a search result); repo: Krusgraph's own code; –: no source, "not read". A route marked I1 to I8 is the one the source card proposes, first rule that fits wins ([INGEST-PLAN.md](../INGEST-PLAN.md#the-route-rules)).

| Option | What | Source | Grade | Read |
|---|---|---|---|---|
| Connector | NetSuite is in neither Fabric's connector overview (page date 30 October 2026) nor Power Query's list (8 October 2026) | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) | L | 28 Dec 2026 |
| Open mirroring by a third party's tool | Learn's page on the open mirroring ecosystem (29 May 2026) names one that reads NetSuite | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/mirroring/open-mirroring-partners-ecosystem) | L | 28 Dec 2026 |
| A data-movement tool you already have (I7) | proposed when you say you have one | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/mirroring/open-mirroring-partners-ecosystem) | L | 28 Dec 2026 |
| File export (I8) | exported tables uploaded or put in a lakehouse's Files | Krusgraph's file path | repo | 28 Dec 2026 |

## Data products

From this system's tables alone, once the plan is checked: the API for GraphQL, the Power BI semantic model (Direct Lake) and report, the Fabric IQ ontology (preview), T-SQL views, the silver notebook, gold views, a pipeline, the data agent and a drift monitor. Each answers with a dry run first and is created only when you say yes ([Choose what to build](https://krusgraph.com/docs/items)).

With other systems:

- Not in the match yet: the card names no customer table, since no name was read in Oracle's own text. A schema of your own can be matched by the names it has, with `KRUSGRAPH_OWN_MASTERS` ([SWITCHES.md](../SWITCHES.md))

## Flow sketch

```mermaid
flowchart LR
  S["Oracle NetSuite"] --> P["Your data-movement tool or file export"]
  P --> L["OneLake: lakehouse or mirrored database"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```
