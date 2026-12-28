# Visma.net ERP

Written 28 December 2026 by round SYSPAGE2. One page of [the systems overview](../SYSTEMS.md); every system page has the same four parts. Krusgraph reads these tables when the data is in Fabric; it never connects to the system itself, and it is not affiliated with the system's vendor. A card or pack is not a connector.

**Category:** ERP. **Keys:** `customer`: `number`; `customerdocument`: `documentType` + `referenceNumber`; `salesorder`: `orderType` + `orderNo`. **Switch:** `KRUSGRAPH_SOURCE_CARDS2` (the source card), `KRUSGRAPH_CARD_MASTERS` (the match), `KRUSGRAPH_CONCEPT_MASTERS` (products).

**In depth:** [Source cards 2](../SOURCE-CARDS-2.md), [Nordic ERP guide](../NORDIC-PACK.md).

## What Krusgraph knows

A source card, no pack. Every name below was read in a third party's copy or client, not on Visma's own pages, so the card marks all of them unverified. Two independent third parties agree on the customer's and the item's names.

### Keys and links

| Table | Key | Points at |
|---|---|---|
| `customer` | `number` (`internalId` is the API's own number) | – |
| `customerinvoice` | `referenceNumber` | the customer lies inside the document: keep its number |
| `customerdocument` | `documentType` + `referenceNumber` | the same |
| `salesorder` | `orderType` + `orderNo` | the same |
| `inventory` | `inventoryNumber` | – |

### Traps

- **The customer ledger is one list of everything.** `customerdocument` holds invoices, credit notes, payments, write-offs and refunds, told apart by `documentType`. A payment and an invoice can have the same number, so the number alone is not a key, and a sum of `amount` adds a payment to the invoice it pays.
- **A document on hold is not a debt yet.** `status` is Hold, Balanced, Voided, Open, Closed and more. Read it before you sum `balance`.
- **Two currencies on each row.** `amount` and `balance` are in the company's currency; `amountInCurrency` and `balanceInCurrency` in the document's own.
- **Two numbers for one customer.** `internalId` is unique too, and the rules may take it as the key. Say that the key is `number`: the documents point at that one.
- **Branches.** One company can have several, each with its own organisation number and VAT number.
- **A supplier's `corporateId` is described as a national insurance number.** For a sole trader it is a person's identity number, so treat it as personal data.
- **The customer's organisation number belongs to its default location.** Another location can have another.

### An example on invented rows

The rows are invented (`tests/fixtures/system_rows.py`) and run through the plan, the counts and the doubled totals in SQLite (`tests/test_syspage2_systems.py`), not in Fabric.

Two customers and five ledger documents, one payment with the same number as its invoice. With the row profile the plan takes `documentType` + `referenceNumber` as the key, since the number alone repeats. It takes `internalId` for the customer and so finds no link. With `keys` (`customer`: `number`) and the link confirmed, the count says: 2 of 2 keys unique, 1 of 1 relationships hold without orphans.

| Question | SEK |
|---|---|
| Sum of `amount` over every document | 4,050 |
| Invoices less credit notes, not on hold | 1,250 |
| Sum of `balance` over every document | 1,050 |
| Owed on open documents | 250 |

### Not read and not tried

- Visma's own API description was not reachable: the sign-in, the limits and every name are to be read there before anything is built.
- The sign of a credit note's amount in a real company is not read: in the example it is positive.
- Nothing has been landed in Fabric. Not yet tried live.

### Where the names come from

[Visma.net](https://www.nuget.org/packages/Visma.net) 4.2.1 on NuGet, a third party's open client (MIT), read on 28 December 2026; and [a third party's copy of the vendor's API description](https://github.com/APIs-guru/openapi-directory/blob/main/APIs/visma.net/9.66.02.1023/openapi.yaml), version 9.66.02.1023, read on 27 December 2026.

## Integration options

Grade L: read on Microsoft Learn; O: another public page (second hand where it is a search result); repo: Krusgraph's own code; –: no source, "not read". A route marked I1 to I8 is the one the source card proposes, first rule that fits wins ([INGEST-PLAN.md](../INGEST-PLAN.md#the-route-rules)).

| Option | What | Source | Grade | Read |
|---|---|---|---|---|
| Connector | Visma.net is in neither Fabric's connector overview (page date 30 October 2026) nor Power Query's list (8 October 2026) | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) | L | 28 Dec 2026 |
| A notebook or tool over the REST API (I7) | a notebook in your Fabric, or a data-movement tool you already have (third party) | [nuget.org](https://www.nuget.org/packages/Visma.net) | O (a third party's client) | 28 Dec 2026 |
| REST connector | Copy job and pipelines have a generic REST source; whether it fits Visma.net's paging and sign-in is not read | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) | L | 28 Dec 2026 |
| File export (I8) | exported tables uploaded or put in a lakehouse's Files | Krusgraph's file path | repo | 28 Dec 2026 |

## Data products

From this system's tables alone, once the plan is checked: the API for GraphQL, the Power BI semantic model (Direct Lake) and report, the Fabric IQ ontology (preview), T-SQL views, the silver notebook, gold views, a pipeline, the data agent and a drift monitor. Each answers with a dry run first and is created only when you say yes ([Choose what to build](https://krusgraph.com/docs/items)).

With other systems:

- **The shared customer** (`customer_key` across systems, from the customer links a person accepts) ([MULTI-SYSTEM-DEMO.md](../MULTI-SYSTEM-DEMO.md)), with `KRUSGRAPH_CARD_MASTERS`: on `corporateId`, `vatRegistrationId` and `gln` (rule M1)
- **The shared product**, with `KRUSGRAPH_CONCEPT_MASTERS`: `inventory` by `inventoryNumber`

## Flow sketch

```mermaid
flowchart LR
  S["Visma.net ERP"] --> P["Notebook or tool over the API"]
  P --> L["OneLake: lakehouse or mirrored database"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```
