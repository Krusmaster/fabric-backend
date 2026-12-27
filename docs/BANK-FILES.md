# Bank files as a source: camt.053, camt.054, pain.001 and BgMax

2026-12-27, round BANK1. Behind the operator switch `KRUSGRAPH_BANK_FILES` (off by default). Off, nothing on this
page is read and every answer is the same as before. Not yet tried live: nothing here has run in Fabric.

Every company with a bank account has these files. They carry the keys that are missing between systems: the payer's
own reference (`EndToEndId`), the bank's reference for an entry (`AcctSvcrRef`), the account (IBAN) and the structured
creditor reference (OCR, KID or RF). BANK1 lands the files and flattens them into six tables. It does not link a
payment to an invoice: that is round PAYREF1 (section 7).

## 1. What the switch adds

- Two source cards, read by the ingest plan (`ingest_plan_draft`, with `KRUSGRAPH_INGEST_PLAN=1`):
  `bank_iso20022` (camt.053, camt.054, pain.001) and `bgmax`, in `fabric_backend/bank_data/cards/`.
  Routes, by the rules I1-I8 of [INGEST-PLAN.md](INGEST-PLAN.md):
  - **I2, a OneLake shortcut** to the folder the files land in (SharePoint, OneDrive or ADLS Gen2). Create Shortcut
    takes these targets and, for every target but OneLake, an existing connection
    ([Learn](https://learn.microsoft.com/en-us/rest/api/fabric/core/onelake-shortcuts/create-shortcut)). The files stay
    files in the lakehouse's Files; the notebook draft flattens them.
  - **I6, Dataflow Gen2, for the XML files only.** Fabric's connector overview lists XML as a Dataflow Gen2 source, not
    as a destination ([Learn](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview), read
    27 December 2026). The XML connector's functions are `Xml.Tables` and `Xml.Document`; ragged or nested XML needs
    extra shaping, and a folder of files is read with the Folder or SharePoint folder connector
    ([Learn](https://learn.microsoft.com/en-us/power-query/connectors/xml), read 27 December 2026). The connector page
    lists Excel, Power BI semantic models and Power Query Online as its products; the Fabric overview lists it for
    Dataflow Gen2. How it reads a camt file in practice is not tried.
  - **I8, an upload** of the files to a lakehouse's Files.
- The pack `bank_files` over the six tables (`fabric_backend/bank_data/packs/bank_files/`), read by `sap_pack` like any
  other pack: keys, relationships, amounts with their level and currency, and the personal-data columns. A schema
  whose tables are the six (in any schema, any case) is recognised by `match_any`, so `plan_backend` takes the keys
  and links under the rule "Bank files pack", and `validate_plan` counts them on the rows.
- A notebook draft (`bank_files.notebook_draft()`, also in the ingest plan's answer for a bank card): a PySpark
  notebook for the customer's own Fabric that reads the files in the default lakehouse's `Files/bank` and writes the six
  Delta tables to `silver`. Its parser cell is `fabric_backend/bank_parse.py` as it is, and the cell before it carries
  `id_checks.luhn_valid`, so the code the customer runs is the code the tests run. Krusgraph creates no notebook and runs nothing.
- A privacy rule P7, "a bank account number", named only by this pack (section 5).

No tool is added and no tool description changes.

## 2. The tables and their keys

| Table | Key | One row is |
|---|---|---|
| `BANK_ACCOUNT` | `ACCOUNT_ID` | an account the files are about: the IBAN, else the other id, else `BG` and the bankgiro number |
| `BANK_STATEMENT` | `STATEMENT_ID` | a camt.053 statement (`Stmt`), a camt.054 notification (`Ntfctn`), a pain.001 message, a BgMax deposit |
| `BANK_ENTRY` | `STATEMENT_ID`, `ENTRY_NO` | a camt entry (`Ntry`), a pain.001 credit transfer (`CdtTrfTxInf`), a BgMax payment (20) or deduction (21) record |
| `BANK_TRANSACTION` | `STATEMENT_ID`, `ENTRY_NO`, `TX_NO` | a camt transaction detail (`TxDtls`); one per entry for pain.001 and BgMax |
| `BANK_REFERENCE` | `STATEMENT_ID`, `ENTRY_NO`, `TX_NO`, `REF_NO` | a structured reference (`CdtrRefInf/Ref`, `RfrdDocInf/Nb`) or a BgMax reference |
| `BANK_COUNTERPARTY` | `STATEMENT_ID`, `ENTRY_NO`, `TX_NO`, `ROLE` | the debtor or creditor of a transaction |

Relationships (many-to-one): entry to statement, entry to account, statement to account (optional: a pain.001 message
with payments from several accounts has none), transaction to entry, reference and counterparty to transaction.

Why these keys: `EndToEndId` is chosen by the payer, need not be unique and can be `NOTPROVIDED`; `AcctSvcrRef` is the
bank's own reference and is often unique, but the files do not promise it. So the key is the entry's place in its
statement, and both references stay columns. BgMax's BGC serial number (positions 58-69) is held in `ACCT_SVCR_REF`:
both are the servicer's own number for the entry.

## 3. The fields, with their source and read date

The message definitions on iso20022.org, the Nordic banks' implementation guides (MIGs) and Bankgirot's technical
manual for BgMax **could not be opened** from the session that wrote this round (27 December 2026: www.iso20022.org,
the banks' sites and www.bankgirot.se are outside its allowed network). They are marked O below.
No field is built from them. The XML paths rest on Microsoft's published import and export definitions; the BgMax
positions on two open-source parsers that agree.

Sources:

- **L1** Business Central, "Field mapping when importing SEPA CAMT files",
  https://learn.microsoft.com/en-us/dynamics365/business-central/across-field-mapping-when-importing-sepa-camt-files
  (read 27 December 2026; page updated 1 April 2026).
- **L2** Dynamics 365 Finance, "Import ISO20022 files" (camt.054.001.002 and pain.002.001.003),
  https://learn.microsoft.com/en-us/dynamics365/finance/localizations/europe/emea-iso20022-file-formats (read 27 December 2026).
- **L3** Dynamics 365 Finance, "Swiss QR-bills" (the reference in the `Ref` tag of `RmtInf` in camt.054),
  https://learn.microsoft.com/en-us/dynamics365/finance/localizations/switzerland/emea-che-swiss-qr-bills (read 27 December 2026).
- **L4** Dynamics AX 2012, "Import BG Max payments to a payment journal" (BgMax is the file of the Bankgiro receivables
  service), https://learn.microsoft.com/en-us/dynamicsax-2012/appuser-itpro/swe-import-bg-max-payments-to-a-payment-journal
  (read 27 December 2026).
- **C1** microsoft/BCApps at commit `37d70ff`, data exchange definition `SEPA CAMT 053-08.xml` (namespace
  `camt.053.001.08`), https://github.com/microsoft/BCApps/blob/37d70ff7fcd5cb420af4847fde981b3b84c10fcf/src/Layers/W1/BaseApp/.resources/DataExchangeDefinitions/SEPA%20CAMT%20053-08.xml (read 27 December 2026).
- **C2** the same commit, `SEPA CAMT 054.xml` (namespace `camt.054.001.04`),
  https://github.com/microsoft/BCApps/blob/37d70ff7fcd5cb420af4847fde981b3b84c10fcf/src/GDL/CH/App/DemoTool/Pictures/PostingExchangeDefinitions/SEPA%20CAMT%20054.xml (read 27 December 2026).
- **C3** the same commit, XMLport `SEPA CT pain.001.001.09` (W1 and CH layers) and `SEPA CT pain.001.001.03` (W1),
  https://github.com/microsoft/BCApps/blob/37d70ff7fcd5cb420af4847fde981b3b84c10fcf/src/Layers/CH/BaseApp/Bank/DirectDebit/SEPACTpain00100109.XmlPort.al (read 27 December 2026).
- **C4** two BgMax parsers: an MIT-licensed BgMax parser on GitHub, `bgmax-parser` (read 2026-12-27, commit
  `379544899a1a5e97554bb5efa5a0c09c9a2ce90d`, file `config.js`), and an MIT-licensed BgMax parser on GitHub,
  `bankgiro_inbetalningar` (read 2026-12-27, commit `4327ed18b7149f62c1d8d932f2baa7229603e553`, file
  `lib/bankgiro_inbetalningar/parser.rb`). Their owners' names are left out here; the commit identifies each. Their positions agree for every record type read here; both skip record types they do
  not know. Unverified against the technical manual.
- **O** not opened: iso20022.org's message definitions (https://www.iso20022.org/iso-20022-message-definitions), the
  Nordic banks' MIGs, Bankgirot's technical manual
  (https://www.bankgirot.se/globalassets/dokument/tekniska-manualer/bankgiroinbetalningar_tekniskmanual_sv.pdf).

### camt.053 and camt.054

| Column | Path (under `Stmt` or `Ntfctn`) | Source |
|---|---|---|
| `BANK_STATEMENT.STATEMENT_ID` | `Id` | C1, C2 |
| `BANK_STATEMENT.CREATED_AT` | `CreDtTm` | L1, C1, C2 |
| `BANK_STATEMENT.MESSAGE_VERSION` | the namespace `urn:iso:std:iso:20022:tech:xsd:camt.053.001.08` | C1, C2 |
| `BANK_ACCOUNT.IBAN`, `OTHER_ID` | `Acct/Id/IBAN`, `Acct/Id/Othr/Id` | C1, C2 |
| `BANK_ACCOUNT.CURRENCY` | `Bal/Amt` attribute `Ccy` (camt.053 only) | C1 |
| `BANK_ENTRY.AMOUNT`, `CURRENCY` | `Ntry/Amt`, its attribute `Ccy` | L1, C1, C2 |
| `BANK_ENTRY.CDT_DBT_IND`, `SIGNED_AMOUNT` | `Ntry/CdtDbtInd`; `DBIT` is the negative sign | L1, C1 |
| `BANK_ENTRY.BOOKING_DATE` | `Ntry/BookgDt/Dt`, else `BookgDt/DtTm` | L1, C1, C2 |
| `BANK_ENTRY.VALUE_DATE` | `Ntry/ValDt/Dt`, else `ValDt/DtTm` | L1, C1, C2 |
| `BANK_ENTRY.ACCT_SVCR_REF` | `Ntry/AcctSvcrRef` | C1, C2 |
| `BANK_ENTRY.ADDITIONAL_INFO` | `Ntry/AddtlNtryInf` | L1, C1, C2 |
| `BANK_TRANSACTION.END_TO_END_ID` | `Ntry/NtryDtls/TxDtls/Refs/EndToEndId` | L1, C1, C2 |
| `BANK_TRANSACTION.TX_ACCT_SVCR_REF`, `UETR` | `TxDtls/Refs/AcctSvcrRef`, `TxDtls/Refs/UETR` (camt.053) | C1 |
| `BANK_TRANSACTION.INSTR_ID` | `TxDtls/Refs/InstrId`: read when present; named in pain.001 (C3), not in the camt definitions | C3 |
| `BANK_TRANSACTION.REMITTANCE_TEXT` | `TxDtls/RmtInf/Ustrd` | L1, C1, C2 |
| `BANK_COUNTERPARTY.NAME` | `TxDtls/RltdPties/Dbtr/Pty/Nm` (camt.053.001.08) or `RltdPties/Dbtr/Nm` (camt.054.001.04); the same for `Cdtr` | L1, C1, C2 |
| `BANK_COUNTERPARTY.IBAN`, `OTHER_ID` | `RltdPties/DbtrAcct/Id/IBAN`, `.../Othr/Id`; the same for `CdtrAcct` | C1, C2 |
| `BANK_REFERENCE.REFERENCE` | `TxDtls/RmtInf/Strd/CdtrRefInf/Ref`; `RmtInf/Strd/RfrdDocInf/Nb` as a document number (camt.053) | C1, C2, L3 |

Versions met in the sources: camt.053.001.02, .001.04 and .001.08 (C1 and its sibling files), camt.054.001.02 (L2) and
.001.04 (C2). L1 says that from November 2025 most EU countries and regions, Switzerland included, require
camt.053.001.08. The table of versions per bank is O.

Not read, because no source opened names it: `Acct/Ccy`, `TxDtls/Amt`, the party's `Id` (whether a payer is an
organisation or a person), bank transaction codes, the balance types beyond `Bal/Amt`.

### pain.001

| Column | Path (under `CstmrCdtTrfInitn`) | Source |
|---|---|---|
| `BANK_STATEMENT.MESSAGE_ID`, `CREATED_AT` | `GrpHdr/MsgId`, `GrpHdr/CreDtTm` | C3 |
| `BANK_ACCOUNT.IBAN` | `PmtInf/DbtrAcct/Id/IBAN` | C3 |
| `BANK_ENTRY.REQUESTED_DATE` | `PmtInf/ReqdExctnDt/Dt` (001.09), `PmtInf/ReqdExctnDt` (001.03) | C3 |
| `BANK_ENTRY.AMOUNT`, `CURRENCY` | `CdtTrfTxInf/Amt/InstdAmt`, its attribute `Ccy` | C3 |
| `BANK_TRANSACTION.PAYMENT_INFO_ID` | `PmtInf/PmtInfId` | C3 |
| `BANK_TRANSACTION.END_TO_END_ID`, `INSTR_ID` | `CdtTrfTxInf/PmtId/EndToEndId`, `CdtTrfTxInf/PmtId/InstrId` (CH layer) | C3 |
| `BANK_COUNTERPARTY.NAME`, `IBAN` (role creditor) | `CdtTrfTxInf/Cdtr/Nm`, `CdtTrfTxInf/CdtrAcct/Id/IBAN` | C3 |
| `BANK_REFERENCE.REFERENCE` | `CdtTrfTxInf/RmtInf/Strd/CdtrRefInf/Ref` (CH layer) | C3 |

Versions met: pain.001.001.03 and .001.09 (C3; Business Central supports both,
[Learn](https://learn.microsoft.com/en-us/dynamics365/business-central/finance-make-payments-with-bank-data-conversion-service-or-sepa-credit-transfer), read 27 December 2026).

### BgMax

Positions are 1-based and inclusive (C4). The file is read as UTF-8, else ISO 8859-1 (the encoding is O).

| Record | Positions read | Column |
|---|---|---|
| 01 start | 3-22 layout name `BGMAX`, 23-24 version, 25-44 timestamp | `BANK_STATEMENT.MESSAGE_VERSION`, `CREATED_AT` |
| 05 opening | 3-12 receiving bankgiro, 23-25 currency | `BANK_ACCOUNT.BANKGIRO`, `CURRENCY` |
| 20 payment, 21 deduction | 3-12 sender bankgiro, 13-37 reference, 38-55 amount in öre, 56 reference code, 58-69 BGC serial number | `BANK_COUNTERPARTY.BANKGIRO`, `BANK_REFERENCE.REFERENCE`, `BANK_ENTRY.AMOUNT`, `BANK_REFERENCE.BGMAX_REFERENCE_CODE`, `BANK_ENTRY.ACCT_SVCR_REF` |
| 22, 23 extra reference | 13-37 reference, 56 reference code | `BANK_REFERENCE` |
| 25 information | 3-52 | `BANK_ENTRY.ADDITIONAL_INFO` |
| 26 name | 3-37 name, 38-72 extra name | `BANK_COUNTERPARTY.NAME` |
| 29 organisation number | 3-14 | `BANK_COUNTERPARTY.ORG_NUMBER` |
| 15 deposit | 3-37 bank account, 38-45 payment date, 46-50 deposit serial number | `BANK_ACCOUNT.OTHER_ID`, `BANK_ENTRY.BOOKING_DATE`, `BANK_STATEMENT.MESSAGE_ID` |
| 70 end | not read | |

Records 27 and 28 (the payer's address) are known but not read, so the address is not landed. Every other record type
is ignored and listed with its line number. That both parsers skip unknown types is C4; that the manual says to
ignore them is O (a search result's summary).

A deduction record (21) gets a negative `SIGNED_AMOUNT`. That 21 is a deduction is C4's name for it; what the manual
says about its sign is O. The meaning of each reference code (positions 56) is O, so it is kept as a number and never
used by a rule.

## 4. The rules on the rows (the demo's traps)

`bank_files.findings(tables)` reads the flattened rows by fixed rules; `bank_files.demo()` plants one of each in
synthetic files (invented names, fictitious IBANs with bank code 999 and a valid check digit):

| Rule | Planted | What happens |
|---|---|---|
| B1 | `EndToEndId` `NOTPROVIDED` | moved to `END_TO_END_ID_PLACEHOLDER`; never compared, so two such payments are not read as one |
| B2 | a wrong OCR (10002344 in camt.053, 10002369 in BgMax) | the mod 10 check fails; kept and marked `failed`, never used to find an invoice |
| B3 | a partial payment: OCR 10002350 paid as 500.00 twice | one reference on two entries: partial payments or the same payment twice; the files cannot tell, PAYREF1 compares with the invoice |
| B4 | two entries with `EndToEndId` E2E-PRIV-1 | not a key: the entries stay apart. Business Central also expects it unique within an open reconciliation (L1) |
| C1 | an 80.00 EUR entry on the SEK account | no plain sum over the account; sum per currency (rule C1 of [CODE-LISTS.md](CODE-LISTS.md); currencies against its ISO 4217 list) |

B3 and B4 compare within one message type: camt.054 and camt.053 can report the same payment, and a pain.001 order
shares its `EndToEndId` with the statement entry it became on purpose (that pair is PAYREF1's).

Check digits are round IDCHK1's module (`fabric_backend/id_checks.py`). The OCR mod 10 check (Luhn) is
`id_checks.luhn_valid`, and `bank_files.iban_check` is `id_checks.iban_valid`; this round writes no check digit of its
own. The notebook draft runs in the customer's Fabric without Krusgraph, so it carries the source of `luhn_valid` in a
cell of its own, before the parser. That a BgMax or camt OCR reference carries a mod 10 check digit is O (the manual not
opened). A KID can carry mod 11, which is not checked. RF references (ISO 11649, mod 97) are marked `not_checked`: the
standard was not opened.

## 5. Personal data

The counterparty's name and account are personal data when a person pays or is paid. A file does not reliably say
which (the party's `Id`, which could, is not read: no opened source names it), so they are treated as personal data
always. The pack names `BANK_COUNTERPARTY.NAME` under P1 and `IBAN` and `OTHER_ID` under P7, "a bank account number".
A sole trader's organisation number is a personal identity number, so `ORG_NUMBER` is named under P4, and the free
texts that can hold a payer's name (`BANK_TRANSACTION.REMITTANCE_TEXT`, `BANK_ENTRY.ADDITIONAL_INFO`) under P1.
`privacy.personal_columns` reads them through the pack, as for SAP and Salesforce, so `sample_rows` masks them and the
drafted queries and gold views leave them out unless `show_personal_data=true`. `bank_files.masked` and
`bank_files.queries` do the same for the flattened rows and the drafted SQL. The notebook draft writes the columns:
the customer restricts who reads `bank_counterparty`.

## 6. Safe XML

The standard library has no defusedxml here, so `bank_parse.safe_root` refuses any file that declares a `DOCTYPE` or
an `ENTITY`, before ElementTree reads a byte of it; it decodes the file as UTF-8, UTF-16 or UTF-32 before it looks.
Bank files need neither. No external entity, no DTD, no entity
expansion; a file over 50 MB is refused too, before it is read, and so is a file in an encoding that is not read here.
Refused files are listed with the reason and add no rows. An amount is digits with an optional sign and decimal point;
any other text in its place leaves the amount empty.

## 7. What PAYREF1 connects

Round PAYREF1 builds the link from a payment to an invoice, behind `KRUSGRAPH_PAYMENT_REFS`
([PAYMENT-REFERENCES.md](PAYMENT-REFERENCES.md)):

- **D3, reference to invoice:** `BANK_REFERENCE.REFERENCE` against the invoice's OCR or RF reference (Peppol's
  PaymentID, Fortnox's OCR), only when its check digit holds (RF references are checked there, mod 97). B3's several
  payments for one reference are summed against the invoice amount, per currency.
- **D4, invoice number in free text:** the invoice number in `REMITTANCE_TEXT`, with the same amount and currency; for
  review only.
- Not built yet: the pain.001 order to the statement entry it became (`END_TO_END_ID` on the same account, never with
  B1's placeholder).
- Each link is a proposal counted on the rows, as every link in Krusgraph; a person accepts it.

## 8. Open questions

- Read iso20022.org, the banks' MIGs and the BgMax technical manual once the hosts are allowed, and compare them with
  section 3.
- Whether the I6 Dataflow route reads a camt file well enough, or the notebook draft should replace it.
