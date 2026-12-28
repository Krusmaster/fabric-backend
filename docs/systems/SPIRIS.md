# Spiris (Visma eEkonomi)

Written 28 December 2026 by round SYSPAGE2. One page of [the systems overview](../SYSTEMS.md); every system page has the same four parts. Krusgraph reads these tables when the data is in Fabric; it never connects to the system itself, and it is not affiliated with the system's vendor. A card or pack is not a connector.

**Category:** ERP. **Keys:** `customers`, `customerinvoices`, `articles`: `Id`; the numbers people see are `CustomerNumber`, `InvoiceNumber` and `Number`. **Switch:** `KRUSGRAPH_SOURCE_CARDS2` (the source card), `KRUSGRAPH_CARD_MASTERS` (the match), `KRUSGRAPH_CONCEPT_MASTERS` (products).

**In depth:** [Source cards 2](../SOURCE-CARDS-2.md), [SIE type 4 files](SIE4.md).

## What Krusgraph knows

A source card, no pack. The program has had several names: Visma eEkonomi, Visma eAccounting and now Spiris; the card answers to all of them. Every name below was read in third parties' clients, not on the vendor's own pages, so the card marks them unverified.

### Keys and links

| Table | Key | Points at |
|---|---|---|
| `customers` | `Id`, number `CustomerNumber` | – |
| `customerinvoices` | `Id`, number `InvoiceNumber` | `CustomerId` to the customer's `Id`, not to the customer number |
| `articles` | `Id`, number `Number` | – |

### Traps

- **The amount holds the VAT.** `TotalAmountInvoiceCurrency` is with VAT. Revenue without VAT is that less `VatAmountInvoiceCurrency`.
- **The amount is in the invoice's currency**, as the name says. With one euro invoice in the table, a plain sum is wrong; `CurrencyRate` is on the row.
- **Credit invoices lie among the invoices** (`IsCreditInvoice`). Whether their amounts are negative was not read: look before you sum.
- **No row says which company it is from.** With two companies in one table, customer 1 is two customers. Add a company column when you land them.
- **GLN has moved.** The client describes `GLN` as obsolete for `EdiGlnNumber`. Krusgraph reads both as a GLN in the match.
- **Private customers.** With `IsPrivatePerson` true the name and the organisation number are a person's. Drafts for tax-reduced household work (ROT and RUT) also hold persons.
- **The fiscal year says invoicing or cash method** (`BookkeepingMethod`). Ask which one it is before you compare the invoices with the ledger.

### An example on invented rows

The rows are invented (`tests/fixtures/system_rows.py`) and run through the plan, the counts and the doubled totals in SQLite (`tests/test_syspage2_systems.py`), not in Fabric.

Two customers, three invoices, one in euros. The plan finds the link by `CustomerId`. The count says: 2 of 2 keys unique, 1 of 1 relationships hold without orphans.

| Question | Answer |
|---|---|
| Sum of `TotalAmountInvoiceCurrency` | 3,850: kronor and euros added, with VAT |
| Invoiced in SEK without VAT | 3,000 |

### Another way in: the SIE file

For the ledger you may not need the API. A Swedish accounting program can write a SIE type 4 file, and Krusgraph reads that with keys, links and six ledger checks ([SIE type 4 files](SIE4.md)). It has no customers or invoices, but it has every voucher. Which menu in Spiris writes it is not read.

### Not read and not tried

- The vendor's API description was not reachable: the sign-in, the limits and every name are to be read there before anything is built.
- Nothing has been landed in Fabric. Not yet tried live.

### Where the names come from

Third parties' open clients, read on 28 December 2026: [@accounty/e-accounting](https://www.npmjs.com/package/@accounty/e-accounting) 0.2.4 on npm (MIT) and [visma](https://pypi.org/project/visma/) 0.1.0 on PyPI (BSD, from 2018). Another client made from the vendor's description was read on 27 December 2026.

## Integration options

Grade L: read on Microsoft Learn; O: another public page (second hand where it is a search result); repo: Krusgraph's own code; –: no source, "not read". A route marked I1 to I8 is the one the source card proposes, first rule that fits wins ([INGEST-PLAN.md](../INGEST-PLAN.md#the-route-rules)).

| Option | What | Source | Grade | Read |
|---|---|---|---|---|
| Connector | Spiris is in neither Fabric's connector overview (page date 30 October 2026) nor Power Query's list (8 October 2026) | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) | L | 28 Dec 2026 |
| A notebook or tool over the REST API (I7) | a notebook in your Fabric, or a data-movement tool you already have (third party) | [npmjs.com](https://www.npmjs.com/package/@accounty/e-accounting) | O (a third party's client) | 28 Dec 2026 |
| REST connector | Copy job and pipelines have a generic REST source; whether it fits Spiris's paging and sign-in is not read | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) | L | 28 Dec 2026 |
| SIE type 4 file (I8) | the ledger as a file, read with `KRUSGRAPH_SIE4` | [SIE4.md](SIE4.md) | repo | 28 Dec 2026 |
| File export (I8) | exported tables uploaded or put in a lakehouse's Files | Krusgraph's file path | repo | 28 Dec 2026 |

## Data products

From this system's tables alone, once the plan is checked: the API for GraphQL, the Power BI semantic model (Direct Lake) and report, the Fabric IQ ontology (preview), T-SQL views, the silver notebook, gold views, a pipeline, the data agent and a drift monitor. Each answers with a dry run first and is created only when you say yes ([Choose what to build](https://krusgraph.com/docs/items)).

With other systems:

- **The shared customer** (`customer_key` across systems, from the customer links a person accepts) ([MULTI-SYSTEM-DEMO.md](../MULTI-SYSTEM-DEMO.md)), with `KRUSGRAPH_CARD_MASTERS`: on `CorporateIdentityNumber`, `VatNumber` and GLN (rule M1), and on `WwwAddress`
- **The shared product**, with `KRUSGRAPH_CONCEPT_MASTERS`: `articles` by `Number`

## Flow sketch

```mermaid
flowchart LR
  S["Spiris (Visma eEkonomi)"] --> P["Notebook or tool over the API"]
  P --> L["OneLake: lakehouse or mirrored database"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```
