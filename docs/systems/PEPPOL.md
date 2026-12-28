<!-- written by tools/system_pages.py from fabric_backend/page_templates/systems/peppol.md: edit that file -->
# Peppol BIS Billing 3.0 (e-invoices)

The invoice number on an e-invoice belongs to the seller. Two suppliers can both send invoice 1001, so the key is the number and
the seller's electronic address. Krusgraph reads Peppol invoices and credit notes you already have as XML files; it sends and
receives none.

**Kind:** Files and formats. **Keys:** `PEPPOL_INVOICE`: `SELLER_ENDPOINT_SCHEME` + `SELLER_ENDPOINT_ID` + `INVOICE_ID`. **Switch:** `KRUSGRAPH_PEPPOL`.

One page of [the systems overview](../SYSTEMS.md); the same page is on the site at [krusgraph.com/docs/systems/peppol](https://krusgraph.com/docs/systems/peppol).

## From the system to Fabric items

```mermaid
flowchart LR
  S["Peppol BIS Billing 3.0 (e-invoices)"] --> P["The XML files you have, by shortcut or upload"]
  P --> L["OneLake: XML files, which a notebook writes to six tables"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```

## The way into Fabric

- **[A OneLake shortcut](https://learn.microsoft.com/en-us/rest/api/fabric/core/onelake-shortcuts/create-shortcut)** (rule I2) to the SharePoint, OneDrive
  or ADLS Gen2 folder where the files are saved. They stay files, and the notebook draft makes the tables.
- **Dataflow Gen2** (I6) with [the XML connector](https://learn.microsoft.com/en-us/power-query/connectors/xml). A nested invoice needs
  shaping in Power Query.
- **A pipeline's copy activity** reads [XML as a source format](https://learn.microsoft.com/en-us/fabric/data-factory/format-xml) from a
  lakehouse's Files and other file stores.
- **Upload** (I8): the files in a lakehouse's Files, then the notebook draft.

## Keys to expect

- `PEPPOL_INVOICE`: the seller's address (`SELLER_ENDPOINT_SCHEME` + `SELLER_ENDPOINT_ID`) + `INVOICE_ID`. A credit note is a row
  here too, and points at the invoice it credits.
- `PEPPOL_INVOICE_LINE`: the same three + `LINE_ID`. `PEPPOL_VAT`: the same three + `VAT_NO`.
- `PEPPOL_SELLER` and `PEPPOL_BUYER`: `ENDPOINT_SCHEME` + `ENDPOINT_ID`.

## What Krusgraph knows

Behind `KRUSGRAPH_PEPPOL`: a source card, a pack with the keys and links of six tables (invoice, line, VAT row, seller, buyer and
item), a parser and a notebook draft. [Every element it reads, and the findings EI1 to
EI4](../PEPPOL.md).

## Traps

- **A credit note is a document type of its own**, and its amounts say how much is credited. Multiply by `SIGN`, or a credit
  is read as a purchase. In [the invented company of the examples](../EXAMPLE-ONE-COMPANY.md),
  with six documents:

| Question | SEK |
|---|---|
| Sum of `PAYABLE_AMOUNT` | 9,425 |
| The same times `SIGN` | 8,925 |

- **The electronic address is not always an organisation number.** It is one under scheme 0007 (Sweden) and 0192 (Norway), and a
  GLN under 0088. Krusgraph makes no link of any other scheme.
- **The same company has two roles.** On what you received the seller is your supplier; on what you sent the buyer is your
  customer. With both kinds in one folder, your own company is in both tables.
- **Three totals**: without VAT, with VAT, and to pay. The last is less what was paid in advance, plus rounding.
- **A file read twice** is a repeated key, said as finding EI4, not a second purchase.

## Data products

Krusgraph drafts [every item it builds](https://krusgraph.com/docs/items) from the checked plan. What these tables carry: purchases by supplier and item, or
sales by buyer, with VAT.

With other systems, once a person has accepted the links:

- **The chain of a purchase**: the e-invoice, the supplier invoice in the ledger and the payment in
  [the bank file](BANK-FILES.md), by payment reference, behind `KRUSGRAPH_PAYMENT_REFS`.
- **Suppliers and products**, behind `KRUSGRAPH_CONCEPT_MASTERS`, and **one customer** from the buyers: on organisation number,
  GLN, VAT id and GTIN, each only when its check digit holds.

## A first step

Two sellers with an invoice 1001 each, a credit note, and an invoice from a seller who is not in the seller table. Save the two
files:

`data/PEPPOL_SELLER.csv`:

```csv data/PEPPOL_SELLER.csv
ENDPOINT_SCHEME,ENDPOINT_ID,NAME
0007,9999000001,Delta Supply AB
0088,7300000000001,Echo Freight AB
```

`data/PEPPOL_INVOICE.csv`:

```csv data/PEPPOL_INVOICE.csv
SELLER_ENDPOINT_SCHEME,SELLER_ENDPOINT_ID,INVOICE_ID,TYPE_CODE,PAYABLE_AMOUNT,SIGN
0007,9999000001,1001,380,1000,1
0088,7300000000001,1001,380,500,1
0007,9999000001,1002,381,250,-1
0007,9999000009,1003,380,300,1
```

[Install the command](https://krusgraph.com/local) and run it with the switch on:

```bash
KRUSGRAPH_PEPPOL=1 krusgraph plan --folder data --human
```

```text
source: 2 table(s) from data (schema data, 2 tables)
NEEDS A LOOK: 2 of 2 keys unique, 0 of 1 relationships hold without orphans
  key PEPPOL_INVOICE(SELLER_ENDPOINT_SCHEME, SELLER_ENDPOINT_ID, INVOICE_ID): unique in all 4 rows
  key PEPPOL_SELLER(ENDPOINT_SCHEME, ENDPOINT_ID): unique in all 2 rows
  PEPPOL_INVOICE.SELLER_ENDPOINT_SCHEME+SELLER_ENDPOINT_ID -> PEPPOL_SELLER: 1 of 4 rows (25.0%) point at nothing
Counts and verdicts only, never a row value. Read-only.
```

The two invoices 1001 are two rows with two keys, and the count says that one invoice points at a seller who is not there.

## Not read, not tried

- docs.peppol.eu could not be opened. The same specification was read in OpenPeppol's own repository, at one commit.
- Attachments, allowances and charges, and the payee are not read by the parser.
- Not yet tried live: no real e-invoice has been read, and the notebook draft has not been run in Fabric.

## Sources

- OpenPeppol: [the invoice's syntax](https://github.com/OpenPEPPOL/peppol-bis-invoice-3/blob/35f81dfd97a01043af84e4c546686fd6ff824877/structure/syntax/ubl-invoice.xml),
  at the commit of 2 December 2026, read 27 December 2026.
- Microsoft Learn: [the XML connector](https://learn.microsoft.com/en-us/power-query/connectors/xml) and [XML in a pipeline](https://learn.microsoft.com/en-us/fabric/data-factory/format-xml), read
  27 December 2026; [create a shortcut](https://learn.microsoft.com/en-us/rest/api/fabric/core/onelake-shortcuts/create-shortcut), read 22 December 2026.
- In the repository: [Peppol e-invoices as a source](../PEPPOL.md) and
  [payments matched to invoices](../PAYMENT-REFERENCES.md).
- Krusgraph is independent and not affiliated with OpenPeppol.
