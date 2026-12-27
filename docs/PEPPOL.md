# Peppol e-invoices as a source (round PEPPOL1)

2026-12-27, round PEPPOL1. Behind the operator switch `KRUSGRAPH_PEPPOL` (off by default). Off, every plan, card
list, pack list, master list and answer is byte for byte as before.

Krusgraph reads Peppol BIS Billing 3.0 invoices and credit notes that the customer already has as XML files. It does
not send or receive e-invoices and is not part of the Peppol network. Nothing here is run in Fabric (see
[LIVE-TEST.md](LIVE-TEST.md)).

## 1. Sources, read dates and licence

| What | Where | Read |
|---|---|---|
| UBL Invoice syntax of BIS Billing 3.0 (`structure/syntax/ubl-invoice.xml` and its `part/` files) | [OpenPeppol, peppol-bis-invoice-3 at commit 35f81dfd](https://github.com/OpenPEPPOL/peppol-bis-invoice-3/blob/35f81dfd97a01043af84e4c546686fd6ff824877/structure/syntax/ubl-invoice.xml) | 27 December 2026 (the commit is of 2 December 2026) |
| UBL CreditNote syntax (`structure/syntax/ubl-creditnote.xml`) | [same commit](https://github.com/OpenPEPPOL/peppol-bis-invoice-3/blob/35f81dfd97a01043af84e4c546686fd6ff824877/structure/syntax/ubl-creditnote.xml) | 27 December 2026 |
| Electronic Address Scheme code list (`structure/codelist/eas.xml`, agency CEF) | [same commit](https://github.com/OpenPEPPOL/peppol-bis-invoice-3/blob/35f81dfd97a01043af84e4c546686fd6ff824877/structure/codelist/eas.xml) | 27 December 2026 |
| ICD code list (`structure/codelist/icd.xml`): 0160 is GTIN | [same commit](https://github.com/OpenPEPPOL/peppol-bis-invoice-3/blob/35f81dfd97a01043af84e4c546686fd6ff824877/structure/codelist/icd.xml) | 27 December 2026 |
| Peppol Schematron (`rules/sch/PEPPOL-EN16931-UBL.sch`) | [same commit](https://github.com/OpenPEPPOL/peppol-bis-invoice-3/blob/35f81dfd97a01043af84e4c546686fd6ff824877/rules/sch/PEPPOL-EN16931-UBL.sch) | 27 December 2026 |
| Statement of copyright (`guide/bis/introduction.adoc`) | [same commit](https://github.com/OpenPEPPOL/peppol-bis-invoice-3/blob/35f81dfd97a01043af84e4c546686fd6ff824877/guide/bis/introduction.adoc) | 27 December 2026 |
| Power Query XML connector (ms.date 2024-01-24) | [Learn](https://learn.microsoft.com/en-us/power-query/connectors/xml) | 27 December 2026 |
| Fabric connector overview (ms.date 2026-10-30): XML is a Dataflow Gen2 source, with no destination, and is not listed under pipelines or Copy job | [Learn](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) | 27 December 2026 |
| XML format in a pipeline's copy activity (ms.date 2026-04-24): XML is a source format from Lakehouse Files, ADLS Gen2, SFTP and other file stores | [Learn](https://learn.microsoft.com/en-us/fabric/data-factory/format-xml) | 27 December 2026 |
| OneLake shortcuts (Create Shortcut) | [Learn](https://learn.microsoft.com/en-us/rest/api/fabric/core/onelake-shortcuts/create-shortcut) | as in the routes file (round SRC2) |

docs.peppol.eu could not be opened from the session that wrote this round (the host is outside its allowed network).
The same specification is published by OpenPeppol in its own repository on GitHub, which was read instead, at the
commit above. Where the two might differ is not known: read docs.peppol.eu before a pilot.

**Licence.** The repository has no licence file. Its statement of copyright says that OpenPeppol AISBL holds the
copyright of the BIS, that it is a CIUS of CEN/EN 16931:2017 (copyright CEN and its members), and that the BIS document
"may not be modified, re-distribute, sold or repackaged in any other way without the prior consent of OpenPeppol AISBL".
So nothing of OpenPeppol's text, examples or code lists is copied into this repository: the element paths, business
term numbers, code values (0007, 0088, 0192, 0160) and rule ids are named as facts, in our own words, and the demo
documents are written from scratch. The examples in `rules/examples` were not copied or adapted. Whether OpenPeppol
asks for anything more for naming its paths is a question for the owner (section 8).

## 2. The path into Fabric

```
customer's e-invoicing service or ERP ──saves XML──▶ SharePoint / OneDrive / ADLS Gen2 ──shortcut (I2)──▶ lakehouse Files
                                       └──────────────────────────── upload (I8) ─────────────────────▶ lakehouse Files
lakehouse Files ──notebook draft (peppol.notebook_draft, run by the customer)──▶ six Delta tables ──▶ plan_backend
XML files ──Dataflow Gen2, XML connector (I6), shaped in Power Query──▶ tables (the customer's own shaping)
```

The card is `fabric_backend/sources/peppol/peppol_bis3.json`. Krusgraph creates none of these: it lists the route, who
does what, and the notebook draft in the ingest plan.

## 3. The tables (fabric_backend/peppol_parse.py)

The parser reads only the paths below; anything else in a file is left alone, and an element that is not there is
None. All paths are relative to the root (`Invoice` or `CreditNote`), with UBL's `cac:` and `cbc:` namespaces.

| Column | Path (business term) |
|---|---|
| `INVOICE_ID` | `cbc:ID` (BT-1) |
| `TYPE_CODE` | `cbc:InvoiceTypeCode` or `cbc:CreditNoteTypeCode` (BT-3) |
| `CUSTOMIZATION_ID` | `cbc:CustomizationID` (BT-24) |
| `ISSUE_DATE` | `cbc:IssueDate` (BT-2) |
| `DUE_DATE` | Invoice `cbc:DueDate`; CreditNote `cac:PaymentMeans/cbc:PaymentDueDate` (BT-9) |
| `CURRENCY`, `TAX_CURRENCY` | `cbc:DocumentCurrencyCode` (BT-5), `cbc:TaxCurrencyCode` (BT-6) |
| `SELLER_ENDPOINT_ID` and `_SCHEME` | `cac:AccountingSupplierParty/cac:Party/cbc:EndpointID` and its `@schemeID` (BT-34) |
| `BUYER_ENDPOINT_ID` and `_SCHEME` | `cac:AccountingCustomerParty/cac:Party/cbc:EndpointID` and its `@schemeID` (BT-49) |
| `BUYER_REFERENCE` | `cbc:BuyerReference` (BT-10) |
| `ORDER_REFERENCE`, `SALES_ORDER_REFERENCE` | `cac:OrderReference/cbc:ID` (BT-13), `cac:OrderReference/cbc:SalesOrderID` (BT-14) |
| `PRECEDING_INVOICE_ID` | the first `cac:BillingReference/cac:InvoiceDocumentReference/cbc:ID` (BT-25; BG-3 is 0..n, counted in `PRECEDING_INVOICE_COUNT`) |
| `PAYMENT_MEANS_CODE`, `PAYMENT_ID` | the first `cac:PaymentMeans` (BG-16 is 0..n, counted): `cbc:PaymentMeansCode` (BT-81), `cbc:PaymentID` (BT-83) |
| `LINE_EXTENSION_AMOUNT`, `TAX_EXCLUSIVE_AMOUNT`, `TAX_INCLUSIVE_AMOUNT`, `PAYABLE_AMOUNT` | `cac:LegalMonetaryTotal/cbc:…` (BT-106, BT-109, BT-112, BT-115) |
| `TAX_AMOUNT` | `cac:TaxTotal/cbc:TaxAmount` (BT-110) of the TaxTotal in the document currency (there are two when BT-6 is given) |
| VAT breakdown | that TaxTotal's `cac:TaxSubtotal` (BG-23): `cbc:TaxableAmount` (BT-116), `cbc:TaxAmount` (BT-117), `cac:TaxCategory/cbc:ID` (BT-118), `cbc:Percent` (BT-119), `cbc:TaxExemptionReasonCode` (BT-121) |
| line | `cac:InvoiceLine` or `cac:CreditNoteLine` (BG-25): `cbc:ID` (BT-126), `cbc:InvoicedQuantity` or `cbc:CreditedQuantity` with `@unitCode` (BT-129, BT-130), `cbc:LineExtensionAmount` (BT-131), `cac:OrderLineReference/cbc:LineID` (BT-132) |
| item | `cac:Item` (BG-31): `cbc:Name` (BT-153), `cac:SellersItemIdentification/cbc:ID` (BT-155), `cac:StandardItemIdentification/cbc:ID` with `@schemeID` (BT-157; `GTIN` only when the scheme is 0160), `cac:ClassifiedTaxCategory/cbc:ID` and `cbc:Percent` (BT-151, BT-152) |
| party | `cac:PartyLegalEntity/cbc:RegistrationName` (BT-27, BT-44), `cac:PartyName/cbc:Name` (BT-28, BT-45), `cac:PartyTaxScheme/cbc:CompanyID` (BT-31, BT-48), `cac:PartyLegalEntity/cbc:CompanyID` with `@schemeID` (BT-30, BT-47) |

| Table | Key | One row per |
|---|---|---|
| `PEPPOL_INVOICE` | `SELLER_ENDPOINT_SCHEME`, `SELLER_ENDPOINT_ID`, `INVOICE_ID` | document (`DOCUMENT_KIND` invoice or credit_note, `SIGN` 1 or -1) |
| `PEPPOL_INVOICE_LINE` | the document and `LINE_ID` | line |
| `PEPPOL_VAT` | the document and `VAT_NO` (position) | VAT breakdown |
| `PEPPOL_SELLER`, `PEPPOL_BUYER` | `ENDPOINT_SCHEME`, `ENDPOINT_ID` | party, as first read |
| `PEPPOL_ITEM` | `SELLER_ENDPOINT_SCHEME`, `SELLER_ENDPOINT_ID`, `ITEM_REF` | item a seller invoices (`ITEM_REF` is the seller's item code, else the GTIN) |

The invoice number is unique only within the seller, so the seller's electronic address is part of the key. An
invoice and a credit note of one seller with the same number, or a file read twice, are a repeated key (rule EI4).

**Safe XML.** The file is read by round BANK1's `bank_parse.safe_root`, which decodes UTF-8, UTF-16 or UTF-32 before it
refuses a DOCTYPE or ENTITY declaration anywhere, so no DTD and no entity is ever read; a Peppol file over 20 MB is
refused; nothing opens the network. The standard library only.

## 4. The pack (fabric_backend/gated_packs/peppol_bis3)

Keys as above; relationships: document to seller and to buyer (scheme and endpoint), line and VAT row to document,
line to item, item to seller, and a credit note to its preceding invoice (the seller and `PRECEDING_INVOICE_ID` to the
seller and `INVOICE_ID`; empty when none is named, an orphan when the invoice was never read). Amounts with their
currency column; quantities with their unit. Traps: a credit note credits (sum with `SIGN`), an endpoint is an
organisation number only under its scheme, an invoice number is the seller's.

## 5. Rule M1 through EndpointID

The parser reads an EndpointID by its schemeID and writes it to `ORGNR` or `GLN` only when its shape and check digit
hold. The shapes are the ones Peppol's own validation asks for (PEPPOL-COMMON-R049, R041, R040, all fatal); the check
digits are round IDCHK1's functions, not written again:

| schemeID (EAS) | Column | Shape | Check |
|---|---|---|---|
| 0007 Organisationsnummer (Swedish legal entities) | `ORGNR` | 10 digits | `id_checks.se_orgnr_valid` (Luhn) |
| 0192 Organisasjonsnummer | `ORGNR` | 9 digits | `id_checks.no_orgnr_valid` (mod 11) |
| 0088 Global Location Number | `GLN` | 13 digits | `id_checks.gln_valid` (the GS1 check digit, XL1's `gtin_check_digit`; in cross_match `gtin_steps`) |
| any other code, or none | neither | – | `ENDPOINT_CHECK` unknown_scheme: a finding, never a link |

A value that fails is `failed` (check digit) or `shape`; both leave the columns empty, so the party is never paired by
a key. A Peppol document whose endpoint fails these checks has not passed Peppol's validation; that is why the value is
not kept for matching (unlike a GTIN, below). `ENDPOINT_CHECK` keeps the status on every party row.

cross_match then reads three masters, each through its usual rules and bar:

- `PEPPOL_BUYER` as a **customer** master (`card_masters.masters`, with the switch on);
- `PEPPOL_SELLER` as a **supplier** master and `PEPPOL_ITEM` as a **product** master, with `KRUSGRAPH_CONCEPT_MASTERS`
  (XL1) on as well.

Their identifiers are `ORGNR`, `GLN` and `VAT_ID` (BT-31, BT-48) for parties and `GTIN` for items. The endpoint itself
is Peppol's address of the party, not a number another system holds: no key candidate points at it
(`number_is_row_id`), as for HubSpot's row id. With `KRUSGRAPH_ID_CHECKS` on the count checks the check digits again,
by the same rule. On received invoices the seller is a supplier; on sent invoices the buyer is a customer.

**The item's GTIN** is StandardItemIdentification with scheme 0160 (ICD: GTIN). Peppol's rules at the commit read do
not check its check digit, so it is kept as it is and XL1's `gtin_steps` decides in the count: a wrong check digit is
marked, counted per side (`a_bad`) and never pairs, and it lowers the share (rule EI2 says it as a finding too).

## 6. Findings (peppol.findings)

| Rule | Finding |
|---|---|
| EI1 | an EndpointID that is not an organisation number or GLN Krusgraph reads (scheme, shape or check digit) |
| EI2 | a GTIN whose GS1 check digit fails |
| EI3 | a credit note whose preceding invoice is not among the documents read |
| EI4 | a document key (seller and number) read more than once |
| EI5 | a document whose sum of line amounts is not its LineExtensionAmount (BT-106) |
| EI6 | a document whose CustomizationID does not name BIS Billing 3.0 |

## 7. Seams, and what is not built

- **PAYREF1.** `peppol.reference_fields()` names `PEPPOL_INVOICE.PAYMENT_ID` (BT-83, the OCR or KID the buyer is to
  give), `ORDER_REFERENCE` (BT-13) and `PEPPOL_INVOICE_LINE.ORDER_LINE_REFERENCE` (BT-132); `peppol.references(tables)`
  gives their values per document. Matching them with bank files or purchase orders is not built here.
- **Document header.** `PEPPOL_INVOICE` is a document header for document_links (concept invoice, number
  `INVOICE_ID`, unique within `SELLER_ENDPOINT_ID`), so rules D0 and D1 can point at it with their usual bar. No D1
  reference field is added: the purchase order to supplier invoice chain (K9 in the planning) is not in the code yet.
- Not read: attachments, allowances and charges, delivery, payee, tax representative, prices, line periods, the
  Peppol envelope (SBDH). Not checked: the EN 16931 and Peppol business rules beyond the three endpoint shapes.

## 8. Decisions for the owner

1. Licence: OpenPeppol's statement of copyright restricts redistribution of the BIS document. This round names paths
   and codes as facts and copies no text or example. Is that enough, or should OpenPeppol be asked?
2. A party whose endpoint fails its check digit is left out of matching (never kept marked, as IDCHK1 does for other
   identifiers). Keep it so?
3. A sole trader's Swedish organisation number is a personal identity number (general knowledge, not read for this
   round). The pack marks no Peppol column as personal data. Mark `ORGNR`, `ENDPOINT_ID` and `NAME` of the party
   tables as personal?
4. The document key leaves out `DOCUMENT_KIND`: an invoice and a credit note of one seller with one number are a
   repeated key. Keep it so?

## Sums in the semantic model (round E2E1)

A credit note's amounts are positive in the file. With the switch on, the suggested measures over `PEPPOL_INVOICE`
multiply by `SIGN` and those over `PEPPOL_INVOICE_LINE` by -1 for a credit note. `SIGN`, the counts of references and
payment means and the VAT rate get no sum, and `PEPPOL_VAT`, which carries no sign, gets none either.
The company's own side (the buyer of its purchases) is left out of the customer match, and the answer says so.
