# SAP: procure to pay

Generated from `fabric_backend/packs/sap/` (pack `sap`, version 0.2.0) by `python -m fabric_backend.skill_reference --write`. Do not edit by hand; change the pack and regenerate.

**Status: proposed.** The pack is written from public documentation and has not been reviewed by its maintainer. Sources opened when the pack was written: 11 of the 14 cited in this file. Links counted on a real system: 0 of 25. No link here has been counted against a real customer system. Every key and link below is a candidate from public documentation, not a fact about your data: count it on your rows before relying on it.

Variants: `ecc`: SAP ERP 6.0 (ECC). Not verified per enhancement package. `s4hana`: SAP S/4HANA (on-premise and private cloud). Not verified per release.

Each link reads `source.columns -> target.columns`. "applied" means the pack joins it for every row; "listed, not applied" means it holds only under its condition.

## Contents

- SAP procure to pay: tables, relationships, traps
- Sources

## SAP procure to pay

Suppliers, requisitions, purchase orders, purchase order history, supplier invoices.

### Tables (12)

- **LFA1**: Supplier master, general data. Level: master. Key: MANDT+LIFNR. Personal data: NAME1 (name), NAME2 (name), STRAS (address), PSTLZ (address), ORT01 (address), TELF1 (telephone), TELFX (telephone). Sources: `sap_help_vendor_tables`, `sap_help_s4_bp`.
  Note: In S/4HANA suppliers are maintained as business partners; LFA1 is still the supplier table that purchasing documents point at.
- **LFB1**: Supplier master, company code data. Level: master. Key: MANDT+LIFNR+BUKRS. Sources: `sap_help_vendor_tables`.
- **LFM1**: Supplier master, purchasing organization data. Level: master. Key: MANDT+LIFNR+EKORG. Sources: `sap_help_vendor_tables`.
- **T024E**: Purchasing organizations. Level: organization. Key: MANDT+EKORG. Sources: `sap_help_mm`.
- **T001W**: Plants. Level: organization. Key: MANDT+WERKS. Sources: `sap_help_mm`.
- **EBAN**: Purchase requisition, items. Level: item. Key: MANDT+BANFN+BNFPO. Sources: `sap_help_mm`.
  Note: A requisition has no header table of its own: BANFN groups the items.
- **EKKO**: Purchasing document, header. Level: header. Key: MANDT+EBELN. Also unique: MANDT+KNUMV. Sources: `sap_help_po_detection`.
  Note: Purchase orders, contracts and scheduling agreements share this table; BSTYP and BSART tell them apart.
- **EKPO**: Purchasing document, items. Level: item. Key: MANDT+EBELN+EBELP. Amounts: NETWR (item level, currency EKKO.WAERS). Sources: `sap_help_gpd_object_keys`, `sap_help_batch_object_keys`.
  Note: The currency of the item's net value is the header's WAERS. LOEKZ marks deleted items, which stay in the table.
- **EKET**: Purchasing document, schedule lines. Level: schedule_line. Key: MANDT+EBELN+EBELP+ETENR. Sources: `sap_help_mm`.
  Note: Several schedule lines per item: a join of EKPO and EKET repeats the item's NETWR once per schedule line.
- **EKBE**: Purchase order history. Level: document_flow. Key: MANDT+EBELN+EBELP+ZEKKN+VGABE+GJAHR+BELNR+BUZEI. Amounts: WRBTR (item level, currency WAERS); DMBTR (item level, currency company code currency (T001.WAERS)). Sources: `sap_help_mm`.
  Note: One row per event on an order item: goods receipts, invoices, reversals. VGABE says which kind; SHKZG says the direction, and amounts are unsigned.
- **RBKP**: Supplier invoice, header (logistics invoice verification). Level: header. Key: MANDT+BELNR+GJAHR. Amounts: RMWWR (header level, currency WAERS); WMWST1 (header level, currency WAERS). Sources: `sap_help_invoice_no_po`.
  Note: BELNR here is the invoice document number, from another number range than the accounting document's BELNR in BKPF; the two meet only through BKPF.AWKEY.
- **RSEG**: Supplier invoice, items. Level: item. Key: MANDT+BELNR+GJAHR+BUZEI. Amounts: WRBTR (item level, currency RBKP.WAERS). Sources: `sap_help_mm`, `sap_help_invoice_no_po`.

### Relationships (25)

- LFB1.MANDT+LIFNR -> LFA1.MANDT+LIFNR · many-to-one · applied. Sources: `sap_help_ldb_vendor`.
- LFB1.MANDT+BUKRS -> T001.MANDT+BUKRS · many-to-one · applied. Sources: `sap_help_mm`.
- LFM1.MANDT+LIFNR -> LFA1.MANDT+LIFNR · many-to-one · applied. Sources: `sap_help_vendor_tables`.
- LFM1.MANDT+EKORG -> T024E.MANDT+EKORG · many-to-one · applied. Sources: `sap_help_mm`.
- EBAN.MANDT+MATNR -> MARA.MANDT+MATNR · many-to-one · applied. Note: Requisitions for services or free-text items leave MATNR empty. Sources: `sap_help_mm`.
- EBAN.MANDT+WERKS -> T001W.MANDT+WERKS · many-to-one · applied. Sources: `sap_help_mm`.
- EKKO.MANDT+LIFNR -> LFA1.MANDT+LIFNR · many-to-one · applied · role supplier. Sources: `sap_help_foreign_trade_fields`.
- EKKO.MANDT+BUKRS -> T001.MANDT+BUKRS · many-to-one · applied. Sources: `sap_help_mm`.
- EKKO.MANDT+EKORG -> T024E.MANDT+EKORG · many-to-one · applied. Sources: `sap_help_purchasing_tables`.
- EKKO.MANDT+LIFNR+EKORG -> LFM1.MANDT+LIFNR+EKORG · many-to-one · applied · role supplier_purchasing_org. Sources: `sap_help_po_detection`.
- EKPO.MANDT+EBELN -> EKKO.MANDT+EBELN · many-to-one · applied. Sources: `sap_help_po_detection`.
- EKPO.MANDT+MATNR -> MARA.MANDT+MATNR · many-to-one · applied. Note: Service and free-text items leave MATNR empty. Sources: `sap_help_bw_purchasing_item`.
- EKPO.MANDT+WERKS -> T001W.MANDT+WERKS · many-to-one · applied. Sources: `sap_help_mm`.
- EKPO.MANDT+BANFN+BNFPO -> EBAN.MANDT+BANFN+BNFPO · many-to-one · applied · role requisition_item. Note: Only items created from a requisition; the others leave BANFN empty. Sources: `sap_help_pr_to_po`.
- EKET.MANDT+EBELN+EBELP -> EKPO.MANDT+EBELN+EBELP · many-to-one · applied. Sources: `sap_help_mm`.
- EKBE.MANDT+EBELN+EBELP -> EKPO.MANDT+EBELN+EBELP · many-to-one · applied. Sources: `sap_help_mm`.
- EKBE.MANDT+BELNR+GJAHR -> RBKP.MANDT+BELNR+GJAHR · many-to-one · applied · role supplier_invoice · only where source VGABE in 2. Note: History rows of invoice receipts (VGABE '2'); for goods receipts BELNR is a material document, another number range. Sources: `sap_help_mm`.
- RBKP.MANDT+LIFNR -> LFA1.MANDT+LIFNR · many-to-one · applied · role invoicing_party. Sources: `sap_help_bw_invoice_verification`.
- RBKP.MANDT+BUKRS -> T001.MANDT+BUKRS · many-to-one · applied. Sources: `sap_help_mm`.
- RSEG.MANDT+BELNR+GJAHR -> RBKP.MANDT+BELNR+GJAHR · many-to-one · applied. Sources: `sap_help_invoice_no_po`.
- RSEG.MANDT+EBELN+EBELP -> EKPO.MANDT+EBELN+EBELP · many-to-one · applied · role order_item. Sources: `sap_help_bw_invoice_verification`.
- RSEG.MANDT+MATNR -> MARA.MANDT+MATNR · many-to-one · applied. Note: Items without a material leave MATNR empty. Sources: `sap_help_bw_invoice_verification`.
- EKKO.MANDT+LIFNR+BUKRS -> LFB1.MANDT+LIFNR+BUKRS · many-to-one · applied · role supplier_company_code. Sources: `sap_help_po_detection`.
- RBKP.MANDT+LIFNR+BUKRS -> LFB1.MANDT+LIFNR+BUKRS · many-to-one · applied · role invoicing_party_company_code. Sources: `sap_help_bw_invoice_verification`.
- T024E.MANDT+BUKRS -> T001.MANDT+BUKRS · many-to-one · applied. Note: A purchasing organization that buys for several company codes leaves BUKRS empty. Sources: `sap_help_mm`.

### Traps (6)

- **MANDT in every join, here too** (`client_p2p`). Every procure-to-pay table starts its key with the client; the pack's keys and relationships carry it. Sources: `sap_help_client`.
- **The purchase order history multiplies order items** (`po_history`). EKBE has a row per goods receipt, invoice and reversal of an order item. Summing EKPO.NETWR over a join with EKBE counts the item once per event (Krusgraph's 'the total that doubles' check names it). Aggregate EKBE per item first, and use VGABE and SHKZG: amounts are unsigned and reversals are rows of their own. Sources: `sap_help_mm`.
- **The invoice's gross amount sits on the header** (`invoice_header_amount`). RBKP.RMWWR is the gross amount of the whole supplier invoice, RSEG.WRBTR that of one item. Summing RMWWR over RSEG rows counts each invoice once per item. Sources: `sap_help_mm`, `sap_help_bw_invoice_verification`.
- **Two different BELNR** (`two_belnr`). RBKP.BELNR is the invoice document number; BKPF.BELNR is the accounting document number, from another number range. Joining them on BELNR (and BUKRS, GJAHR, which RBKP also has) matches unrelated documents. The accounting document points back through BKPF.AWTYP and AWKEY, a key built from the invoice number and year; the pack names that link but does not apply it. Sources: `sap_help_mm`, `sap_help_invoice_no_po`.
- **Document numbers repeat across fiscal years** (`fiscal_year_key`). RBKP, RSEG and EKBE carry GJAHR in the key: an invoice number is unique only within its year. A join without GJAHR pairs invoices of different years. Sources: `sap_help_mm`, `sap_help_invoice_no_po`.
- **Deleted order items stay in EKPO** (`deleted_items`). EKPO.LOEKZ marks deleted or blocked items. They stay in the table and in a sum unless filtered. Sources: `sap_help_mm`, `sap_help_po_detection`.

## Sources

- `sap_help_batch_object_keys`: SAP Help Portal: SAP ERP 6.0, Define Batch-Related Object Types and Parameters. SAP. https://help.sap.com/docs/SAP_ERP/3db8848948314edeabbea684714e1055/bbfeb753128eb44ce10000000a174cb4.html Opened. Read 1 January 2027. Lists object types with their table and key fields: the delivery item in LIPS by VBELN and POSNR, the sales order item in VBAP by VBELN and POSNR, the purchase order item in EKPO by EBELN and EBELP.
- `sap_help_bw_invoice_verification`: SAP Help Portal: BI Content, Invoice Verification (fields of origin). SAP. https://help.sap.com/docs/BI_CONTENT_757/05535c1b453c4901acc0e53ca0191744/57dad06449114814919000e27dfb255e.html Opened. Read 1 January 2027. Names RBKP-BELNR and RBKP-GJAHR as the document number and fiscal year, RSEG-BUZEI as the item of the invoice document, RBKP-LIFNR as the invoicing party, RBKP-BUKRS as the company code, RSEG-EBELN and RSEG-EBELP as the purchasing document and its item, RSEG-MATNR as the material number and RSEG-WRBTR as the amount in document currency. It prints the gross invoice amount RMWWR with RSEG as the table of origin; another page read the same day (Inbound Processing of IDocs Received) names it RBKP-RMWWR. States no key.
- `sap_help_bw_purchasing_item`: SAP Help Portal: BI Content, Purchasing Data (Item Level) (fields of origin). SAP. https://help.sap.com/docs/BI_CONTENT_757/05535c1b453c4901acc0e53ca0191744/e2487053bbe77c1ee10000000a174cb4.html Opened. Read 1 January 2027. Names EKKO-EBELN as the purchasing document number, EKKO-EKORG as the purchasing organization and EKPO-MATNR as the material number. States no key.
- `sap_help_client`: SAP Help Portal: ABAP keyword documentation, client handling (the client column as the first key field of client-specific tables). SAP. https://help.sap.com/doc/abapdocu_latest_index_htm/latest/en-US/index.htm Not opened; cited from public knowledge and unverified. Not fetched in the writing session (network policy).
- `sap_help_foreign_trade_fields`: SAP Help Portal: SAP support content, Determination of EIKP and EIPO data. SAP. https://help.sap.com/docs/SUPPORT_CONTENT/sd/3362915523.html Opened. Read 1 January 2027. Says the country of the vendor of a purchasing document is read with EKKO-LIFNR from LFA1.
- `sap_help_gpd_object_keys`: SAP Help Portal: SAP ERP 6.0, GPD Archiving ADK-Independent Deletion Phase (which table and fields identify each object). SAP. https://help.sap.com/docs/SAP_ERP/cfff13ea14f3430488af41bbc02dbb69/d3f4c353b677b44ce10000000a174cb4.html Opened. Read 1 January 2027. Lists, per object, the table and fields that say whether it exists: a delivery document in LIKP by VBELN; a purchase order item in EKPO by EBELN and EBELP.
- `sap_help_invoice_no_po`: SAP Help Portal: SAP S/4HANA, Detection Method: Invoice Without Purchase Order Reference. SAP. https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/9b03947b033f4432ba0261c94b73ea45/3d375e53460d0450e10000000a44176d.html Opened. Read 1 January 2027. Says the invoice document number and the fiscal year are the key of RBKP and part of the key of RSEG, that an accounting document of an incoming invoice has AWTYP RMRP and an AWKEY made of those two parts, and that RSEG-EBELN is filled when the invoice refers to a purchase order. Does not name the third key column of RSEG.
- `sap_help_ldb_vendor`: SAP Help Portal: ABAP keyword documentation, LDB - Example of a Logical Database. SAP. https://help.sap.com/docs/ABAP_Cloud/abap-cloud-docs_abap-keyword-documentation_abap_keyword_documentation_classic/abenldb_example.html Opened. Read 1 January 2027. Reads the LFB1 rows of a vendor with a selection on LFB1 where LIFNR equals LFA1-LIFNR.
- `sap_help_mm`: SAP Help Portal: SAP ERP and SAP S/4HANA product documentation, Materials Management (purchasing documents, purchase order history, logistics invoice verification). SAP. https://help.sap.com/docs/SAP_ERP Not opened; cited from public knowledge and unverified. Not one page but the product documentation as a whole. On 1 January 2027 the claims that still cite this entry were looked for on help.sap.com and no page that states them was found; they stand as cited from public knowledge of the documentation, to be re-checked.
- `sap_help_po_detection`: SAP Help Portal: SAP S/4HANA, Detection Scenario: Irregularities in Purchase Orders and Purchase Order Items. SAP. https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/9b03947b033f4432ba0261c94b73ea45/f5e9595335256857e10000000a44538d.html Opened. Read 1 January 2027. Names EKKO-EBELN as the key of a purchase order, with EKKO-BUKRS, EKKO-EKORG and EKKO-LIFNR as its company code, purchasing organization and vendor, and reads only rows whose deletion indicator LOEKZ is empty.
- `sap_help_pr_to_po`: SAP Help Portal: SAP support content, How to analyze Price is not transferred from Purchase requisition to Purchase Order. SAP. https://help.sap.com/docs/SUPPORT_CONTENT/spmm/3362168386.html Opened. Read 1 January 2027. Shows the check that pairs a purchase order item with its requisition item: EBAN-BANFN equals EKPO-BANFN and EBAN-BNFPO equals EKPO-BNFPO.
- `sap_help_purchasing_tables`: SAP Help Portal: SAP support content, Commonly Used Tables in Purchasing. SAP. https://help.sap.com/docs/SUPPORT_CONTENT/spmm/3362168418.html Opened. Read 1 January 2027. Lists important fields with their check table: EKKO-EKORG is checked against T024E. States no key.
- `sap_help_s4_bp`: SAP Help Portal: SAP S/4HANA, business partner as the maintenance object for customers and suppliers. SAP. https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE Not opened; cited from public knowledge and unverified. Not fetched in the writing session (network policy).
- `sap_help_vendor_tables`: SAP Help Portal: SAP support content, Vendor master data (the main tables and their keys). SAP. https://help.sap.com/docs/SUPPORT_CONTENT/sd/3362915361.html Opened. Read 1 January 2027. Lists the main vendor master tables with their key: LFA1 by LIFNR (general data), LFB1 by LIFNR and BUKRS (company code data), LFM1 by LIFNR and EKORG (purchasing data).
