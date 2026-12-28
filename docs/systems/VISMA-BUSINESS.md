# Visma Business

Written 28 December 2026 by round SYSPAGE2. One page of [the systems overview](../SYSTEMS.md); every system page has the same four parts. Krusgraph reads these tables when the data is in Fabric; it never connects to the system itself, and it is not affiliated with the system's vendor. A card or pack is not a connector.

**Category:** ERP. **Keys:** `Actor`: `CustNo`; `Ord`: `OrdNo`; `OrdLn`: `OrdNo` + `LnNo`. **Switch:** `KRUSGRAPH_SOURCE_CARDS2` (the source card), `KRUSGRAPH_CARD_MASTERS` (the match).

**In depth:** [Source cards 2](../SOURCE-CARDS-2.md).

## What Krusgraph knows

A source card, no pack. Visma Business runs on your own SQL Server, so this is a database that can be mirrored, not an API to read. The names below come from a search engine's summary of a third party's guide. No table reference from the vendor was found, and no open package names a table: read your own schema first.

### Keys and links

| Table | Key | Points at |
|---|---|---|
| `Actor` | `CustNo`, for customers alone | – |
| `Ord` | `OrdNo` | the customer; the column's name is not read |
| `OrdLn` | `OrdNo` + `LnNo` | `OrdNo` to `Ord` |

### Traps

- **Customers and suppliers share one table.** `Actor` has a customer number and a supplier number on the same row. A supplier has `CustNo` 0, a customer `SupNo` 0, and a company can be both. Neither number is a key for the whole table.
- **So count customers with a condition**: `CustNo` above zero. A count of `Actor` counts suppliers as customers.
- **Orders of all kinds share one table too.** `TrTp` tells a sales order (1) from the others. A sum over all orders adds purchases to sales.
- **Short names.** `Nm`, `OrdLn` and `TrTp` say little to a rule that reads names. Expect more questions from the plan here than from a system with long names, and answer them with `keys` and `confirmed`.
- **The change time is two columns**, `ChDt` and `ChTm`. A load by watermark on the date alone reads the last day again.
- **Change data capture in an ERP's database** needs a yes from whoever supports it.

### An example on invented rows

The rows are invented (`tests/fixtures/system_rows.py`) and run through the plan, the counts and the doubled totals in SQLite (`tests/test_syspage2_systems.py`), not in Fabric. The order's `CustNo` and the line's `Amount` are assumed, since no source names them.

Three customers and three suppliers in five rows, two sales orders, one purchase order. With the row profile the plan takes `CustNo` + `SupNo` together as the key of `Actor`, since both repeat on 0, and so it draws no link from the order to the customer. It does link `OrdLn` to `Ord`.

With `Actor` landed as customers alone (a view where `CustNo` is above zero), `CustNo` is unique in all 3 rows, and the confirmed link from `Ord` leaves 1 order without a customer: the purchase order.

| Question | SEK |
|---|---|
| Sum over all order lines | 2,400 |
| Sales orders alone (`TrTp` 1) | 1,500 |

### Not read and not tried

- Everything about the tables, from the vendor. The organisation number's column in `Actor` is not known.
- Visma Business NXT is not on this card and was not read.
- Nothing has been landed in Fabric. Not yet tried live.

### Where the names come from

[A warehouse vendor's integration guide](https://support.bitlogwms.com/support/solutions/articles/2100048597-visma-business), in a search engine's summary, 27 December 2026; the page itself was not reachable. npm was searched on 28 December 2026 without a result.

## Integration options

Grade L: read on Microsoft Learn; O: another public page (second hand where it is a search result); repo: Krusgraph's own code; –: no source, "not read". A route marked I1 to I8 is the one the source card proposes, first rule that fits wins ([INGEST-PLAN.md](../INGEST-PLAN.md#the-route-rules)).

| Option | What | Source | Grade | Read |
|---|---|---|---|---|
| Mirroring (I4) | SQL Server 2016-2022 with change data capture through a gateway, 2025 with Azure Arc | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/mirroring/sql-server) | L | 28 Dec 2026 |
| Copy job (I5) | SQL Server through the gateway, by a watermark column | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) | L | 28 Dec 2026 |
| Metadata export and count (behind `KRUSGRAPH_DB_EXPORT`) | two read-only scripts the database administrator runs before the move; Krusgraph does not connect | [DB-EXPORT.md](../DB-EXPORT.md) | repo | 28 Dec 2026 |
| Connector by name | Visma Business is in neither Fabric's connector overview nor Power Query's list | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) | L | 28 Dec 2026 |
| File export (I8) | exported tables uploaded or put in a lakehouse's Files | Krusgraph's file path | repo | 28 Dec 2026 |

The export of the metadata is the first step here: it gives the names this card lacks.

## Data products

From this system's tables alone, once the plan is checked: the API for GraphQL, the Power BI semantic model (Direct Lake) and report, the Fabric IQ ontology (preview), T-SQL views, the silver notebook, gold views, a pipeline, the data agent and a drift monitor. Each answers with a dry run first and is created only when you say yes ([Choose what to build](https://krusgraph.com/docs/items)).

With other systems:

- **The shared customer** (`customer_key` across systems, from the customer links a person accepts) ([MULTI-SYSTEM-DEMO.md](../MULTI-SYSTEM-DEMO.md)), with `KRUSGRAPH_CARD_MASTERS`: by name (rule M5), for your review, until the organisation number's column is known

## Flow sketch

```mermaid
flowchart LR
  S["Visma Business on SQL Server"] --> P["Mirroring or Copy job"]
  P --> L["OneLake: lakehouse or mirrored database"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```
