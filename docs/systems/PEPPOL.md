# Peppol BIS Billing 3.0 (e-invoices)

Written 28 December 2026 by round SYSPAGE2. One page of [the systems overview](../SYSTEMS.md); every system page has the same four parts. Krusgraph reads these tables when the data is in Fabric; it never connects to the system itself, and it is not affiliated with the system's vendor. A card or pack is not a connector.

**Category:** file format. **Keys:** `PEPPOL_INVOICE`: `SELLER_ENDPOINT_SCHEME` + `SELLER_ENDPOINT_ID` + `INVOICE_ID`. **Switch:** `KRUSGRAPH_PEPPOL`.

**In depth:** [Peppol e-invoices as a source](../PEPPOL.md).

## What Krusgraph knows

A source card, a pack and a parser. Krusgraph reads the XML files you already have, sent or received, and turns them into six tables: invoice, line, VAT row, seller, buyer and item. It sends and receives no e-invoices.

### Keys and links

| Table | Key | Points at |
|---|---|---|
| `PEPPOL_INVOICE` | the seller's address + `INVOICE_ID` | the seller, the buyer; a credit note at the invoice it credits |
| `PEPPOL_INVOICE_LINE` | the document + `LINE_ID` | the document, the item |
| `PEPPOL_VAT` | the document + `VAT_NO` | the document |
| `PEPPOL_SELLER`, `PEPPOL_BUYER` | `ENDPOINT_SCHEME` + `ENDPOINT_ID` | – |

### Traps

- **The invoice number is the seller's.** Two suppliers can both send invoice 1001. The number alone is not a key.
- **A credit note is a document type of its own**, and its amounts say how much is credited. Multiply by `SIGN`, or a credit raises the cost.
- **The electronic address is not always an organisation number.** It is one under scheme 0007 (Sweden) and 0192 (Norway), and a GLN under 0088. Under any other scheme Krusgraph makes no link of it.
- **The same company has two roles.** On what you received the seller is your supplier; on what you sent the buyer is your customer. With both kinds in one folder your own company is in both tables.
- **Three totals.** Without VAT, with VAT, and to pay: the last is less what was paid in advance, plus rounding.
- **A file read twice** is a repeated key and is said as finding EI4, not as more cost.

### An example on invented rows

The invented company of [EXAMPLE-ONE-COMPANY.md](../EXAMPLE-ONE-COMPANY.md) has six documents from four suppliers, one of them a credit note of 250. In SQLite, not in Fabric (`tests/test_syspage2_systems.py`):

| Question | SEK |
|---|---|
| Sum of `PAYABLE_AMOUNT` | 9,425 |
| The same times `SIGN` | 8,925 |

The difference is twice the credit note: it was added where it should be taken away.

### Not read and not tried

- docs.peppol.eu was not reachable. The same specification was read on 27 December 2026 in OpenPeppol's own repository at a fixed commit; it was not read again for this page.
- Attachments, allowances and charges, and the payee are not read by the parser.
- No customer's e-invoice has been read. Not yet tried live.

## Integration options

Grade L: read on Microsoft Learn; O: another public page (second hand where it is a search result); repo: Krusgraph's own code; –: no source, "not read". A route marked I1 to I8 is the one the source card proposes, first rule that fits wins ([INGEST-PLAN.md](../INGEST-PLAN.md#the-route-rules)).

| Option | What | Source | Grade | Read |
|---|---|---|---|---|
| OneLake shortcut (I2) | to the SharePoint, OneDrive or ADLS Gen2 folder where the files are saved; they stay files, and the notebook draft makes the tables | [learn.microsoft.com](https://learn.microsoft.com/en-us/rest/api/fabric/core/onelake-shortcuts/create-shortcut) | L | 22 Dec 2026 (round SRC2) |
| Dataflow Gen2 (I6) | the XML connector; a nested invoice needs shaping in Power Query | [learn.microsoft.com](https://learn.microsoft.com/en-us/power-query/connectors/xml) | L | 27 Dec 2026 |
| Pipeline copy activity | XML is a source format from files in a lakehouse and other file stores | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/format-xml) | L | 27 Dec 2026 |
| Upload (I8) | the files in a lakehouse's Files, then the notebook draft | [PEPPOL.md](../PEPPOL.md) | repo | 28 Dec 2026 |

## Data products

From this system's tables alone, once the plan is checked: the API for GraphQL, the Power BI semantic model (Direct Lake) and report, the Fabric IQ ontology (preview), T-SQL views, the silver notebook, gold views, a pipeline, the data agent and a drift monitor. Each answers with a dry run first and is created only when you say yes ([Choose what to build](https://krusgraph.com/docs/items)).

With other systems:

- **The supplier's chain**: the e-invoice next to the supplier invoice in the ledger and the payment in the bank file, by payment reference ([PAYMENT-REFERENCES.md](../PAYMENT-REFERENCES.md)), with `KRUSGRAPH_PAYMENT_REFS`
- **The shared customer** from the buyers, and **suppliers and products across systems** from the sellers and items, with `KRUSGRAPH_CONCEPT_MASTERS`: on organisation number, GLN, VAT id and GTIN, each only when its check digit holds

## Flow sketch

```mermaid
flowchart LR
  S["E-invoices as XML files"] --> P["Shortcut or upload, then the notebook draft"]
  P --> L["OneLake: lakehouse or mirrored database"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```
