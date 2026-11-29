# SAP: procure to pay

Generated from `fabric_backend/packs/sap/` (pack `sap`, version 0.2.0) by `python -m fabric_backend.skill_reference --write`. Do not edit by hand; change the pack and regenerate.

**Status: proposed.** The pack is written from public documentation and has not been reviewed by its maintainer. Sources opened when the pack was written: 0 of the 3 cited in this file. Links counted on a real system: 0 of 25. No link here has been counted against a real customer system. Every key and link below is a candidate from public documentation, not a fact about your data: count it on your rows before relying on it.

Variants: `ecc`: SAP ERP 6.0 (ECC). Not verified per enhancement package. `s4hana`: SAP S/4HANA (on-premise and private cloud). Not verified per release.

Each link reads `source.columns -> target.columns`. "applied" means the pack joins it for every row; "listed, not applied" means it holds only under its condition.

## Contents

- SAP procure to pay: tables, relationships, traps
- Sources

## SAP procure to pay

Suppliers, requisitions, purchase orders, purchase order history, supplier invoices.

### Tables (12)

- **LFA1**: Supplier master, general data. Level: master. Key: MANDT+LIFNR. Personal data: NAME1 (name), NAME2 (name), STRAS (address), PSTLZ (address), ORT01 (address), TELF1 (telephone), TELFX (telephone). Sources: `sap_help_mm`, `sap_help_s4_bp`.
  Note: In S/4HANA suppliers are maintained as business partners; LFA1 is still the supplier table that purchasing documents point at.
- **LFB1**: Supplier master, company code data. Level: master. Key: MANDT+LIFNR+BUKRS. Sources: `sap_help_mm`.
- **LFM1**: Supplier master, purchasing organization data. Level: master. Key: MANDT+LIFNR+EKORG. Sources: `sap_help_mm`.
- **T024E**: Purchasing organizations. Level: organization. Key: MANDT+EKORG. Sources: `sap_help_mm`.
- **T001W**: Plants. Level: organization. Key: MANDT+WERKS. Sources: `sap_help_mm`.
- **EBAN**: Purchase requisition, items. Level: item. Key: MANDT+BANFN+BNFPO. Sources: `sap_help_mm`.
  Note: A requisition has no header table of its own: BANFN groups the items.
- **EKKO**: Purchasing document, header. Level: header. Key: MANDT+EBELN. Also unique: MANDT+KNUMV. Sources: `sap_help_mm`.
  Note: Purchase orders, contracts and scheduling agreements share this table; BSTYP and BSART tell them apart.
- **EKPO**: Purchasing document, items. Level: item. Key: MANDT+EBELN+EBELP. Amounts: NETWR (item level, currency EKKO.WAERS). Sources: `sap_help_mm`.
  Note: The currency of the item's net value is the header's WAERS. LOEKZ marks deleted items, which stay in the table.
- **EKET**: Purchasing document, schedule lines. Level: schedule_line. Key: MANDT+EBELN+EBELP+ETENR. Sources: `sap_help_mm`.
  Note: Several schedule lines per item: a join of EKPO and EKET repeats the item's NETWR once per schedule line.
- **EKBE**: Purchase order history. Level: document_flow. Key: MANDT+EBELN+EBELP+ZEKKN+VGABE+GJAHR+BELNR+BUZEI. Amounts: WRBTR (item level, currency WAERS); DMBTR (item level, currency company code currency (T001.WAERS)). Sources: `sap_help_mm`.
  Note: One row per event on an order item: goods receipts, invoices, reversals. VGABE says which kind; SHKZG says the direction, and amounts are unsigned.
- **RBKP**: Supplier invoice, header (logistics invoice verification). Level: header. Key: MANDT+BELNR+GJAHR. Amounts: RMWWR (header level, currency WAERS); WMWST1 (header level, currency WAERS). Sources: `sap_help_mm`.
  Note: BELNR here is the invoice document number, from another number range than the accounting document's BELNR in BKPF; the two meet only through BKPF.AWKEY.
- **RSEG**: Supplier invoice, items. Level: item. Key: MANDT+BELNR+GJAHR+BUZEI. Amounts: WRBTR (item level, currency RBKP.WAERS). Sources: `sap_help_mm`.

### Relationships (25)

- LFB1.MANDT+LIFNR -> LFA1.MANDT+LIFNR · many-to-one · applied. Sources: `sap_help_mm`.
- LFB1.MANDT+BUKRS -> T001.MANDT+BUKRS · many-to-one · applied. Sources: `sap_help_mm`.
- LFM1.MANDT+LIFNR -> LFA1.MANDT+LIFNR · many-to-one · applied. Sources: `sap_help_mm`.
- LFM1.MANDT+EKORG -> T024E.MANDT+EKORG · many-to-one · applied. Sources: `sap_help_mm`.
- EBAN.MANDT+MATNR -> MARA.MANDT+MATNR · many-to-one · applied. Note: Requisitions for services or free-text items leave MATNR empty. Sources: `sap_help_mm`.
- EBAN.MANDT+WERKS -> T001W.MANDT+WERKS · many-to-one · applied. Sources: `sap_help_mm`.
- EKKO.MANDT+LIFNR -> LFA1.MANDT+LIFNR · many-to-one · applied · role supplier. Sources: `sap_help_mm`.
- EKKO.MANDT+BUKRS -> T001.MANDT+BUKRS · many-to-one · applied. Sources: `sap_help_mm`.
- EKKO.MANDT+EKORG -> T024E.MANDT+EKORG · many-to-one · applied. Sources: `sap_help_mm`.
- EKKO.MANDT+LIFNR+EKORG -> LFM1.MANDT+LIFNR+EKORG · many-to-one · applied · role supplier_purchasing_org. Sources: `sap_help_mm`.
- EKPO.MANDT+EBELN -> EKKO.MANDT+EBELN · many-to-one · applied. Sources: `sap_help_mm`.
- EKPO.MANDT+MATNR -> MARA.MANDT+MATNR · many-to-one · applied. Note: Service and free-text items leave MATNR empty. Sources: `sap_help_mm`.
- EKPO.MANDT+WERKS -> T001W.MANDT+WERKS · many-to-one · applied. Sources: `sap_help_mm`.
- EKPO.MANDT+BANFN+BNFPO -> EBAN.MANDT+BANFN+BNFPO · many-to-one · applied · role requisition_item. Note: Only items created from a requisition; the others leave BANFN empty. Sources: `sap_help_mm`.
- EKET.MANDT+EBELN+EBELP -> EKPO.MANDT+EBELN+EBELP · many-to-one · applied. Sources: `sap_help_mm`.
- EKBE.MANDT+EBELN+EBELP -> EKPO.MANDT+EBELN+EBELP · many-to-one · applied. Sources: `sap_help_mm`.
- EKBE.MANDT+BELNR+GJAHR -> RBKP.MANDT+BELNR+GJAHR · many-to-one · applied · role supplier_invoice · only where source VGABE in 2. Note: History rows of invoice receipts (VGABE '2'); for goods receipts BELNR is a material document, another number range. Sources: `sap_help_mm`.
- RBKP.MANDT+LIFNR -> LFA1.MANDT+LIFNR · many-to-one · applied · role invoicing_party. Sources: `sap_help_mm`.
- RBKP.MANDT+BUKRS -> T001.MANDT+BUKRS · many-to-one · applied. Sources: `sap_help_mm`.
- RSEG.MANDT+BELNR+GJAHR -> RBKP.MANDT+BELNR+GJAHR · many-to-one · applied. Sources: `sap_help_mm`.
- RSEG.MANDT+EBELN+EBELP -> EKPO.MANDT+EBELN+EBELP · many-to-one · applied · role order_item. Sources: `sap_help_mm`.
- RSEG.MANDT+MATNR -> MARA.MANDT+MATNR · many-to-one · applied. Note: Items without a material leave MATNR empty. Sources: `sap_help_mm`.
- EKKO.MANDT+LIFNR+BUKRS -> LFB1.MANDT+LIFNR+BUKRS · many-to-one · applied · role supplier_company_code. Sources: `sap_help_mm`.
- RBKP.MANDT+LIFNR+BUKRS -> LFB1.MANDT+LIFNR+BUKRS · many-to-one · applied · role invoicing_party_company_code. Sources: `sap_help_mm`.
- T024E.MANDT+BUKRS -> T001.MANDT+BUKRS · many-to-one · applied. Note: A purchasing organization that buys for several company codes leaves BUKRS empty. Sources: `sap_help_mm`.

### Traps (6)

- **MANDT in every join, here too** (`client_p2p`). Every procure-to-pay table starts its key with the client; the pack's keys and relationships carry it. Sources: `sap_help_client`.
- **The purchase order history multiplies order items** (`po_history`). EKBE has a row per goods receipt, invoice and reversal of an order item. Summing EKPO.NETWR over a join with EKBE counts the item once per event (Krusgraph's 'the total that doubles' check names it). Aggregate EKBE per item first, and use VGABE and SHKZG: amounts are unsigned and reversals are rows of their own. Sources: `sap_help_mm`.
- **The invoice's gross amount sits on the header** (`invoice_header_amount`). RBKP.RMWWR is the gross amount of the whole supplier invoice, RSEG.WRBTR that of one item. Summing RMWWR over RSEG rows counts each invoice once per item. Sources: `sap_help_mm`.
- **Two different BELNR** (`two_belnr`). RBKP.BELNR is the invoice document number; BKPF.BELNR is the accounting document number, from another number range. Joining them on BELNR (and BUKRS, GJAHR, which RBKP also has) matches unrelated documents. The accounting document points back through BKPF.AWTYP and AWKEY, a key built from the invoice number and year; the pack names that link but does not apply it. Sources: `sap_help_mm`.
- **Document numbers repeat across fiscal years** (`fiscal_year_key`). RBKP, RSEG and EKBE carry GJAHR in the key: an invoice number is unique only within its year. A join without GJAHR pairs invoices of different years. Sources: `sap_help_mm`.
- **Deleted order items stay in EKPO** (`deleted_items`). EKPO.LOEKZ marks deleted or blocked items. They stay in the table and in a sum unless filtered. Sources: `sap_help_mm`.

## Sources

- `sap_help_client`: SAP Help Portal: ABAP keyword documentation, client handling (the client column as the first key field of client-specific tables). SAP. https://help.sap.com/doc/abapdocu_latest_index_htm/latest/en-US/index.htm Not opened; cited from public knowledge and unverified. Not fetched in the writing session (network policy).
- `sap_help_mm`: SAP Help Portal: SAP ERP and SAP S/4HANA product documentation, Materials Management (purchasing documents, purchase order history, logistics invoice verification). SAP. https://help.sap.com/docs/SAP_ERP Not opened; cited from public knowledge and unverified. help.sap.com could not be reached from the session that wrote this module (network policy); cited from public knowledge of the documentation, to be re-checked.
- `sap_help_s4_bp`: SAP Help Portal: SAP S/4HANA, business partner as the maintenance object for customers and suppliers. SAP. https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE Not opened; cited from public knowledge and unverified. Not fetched in the writing session (network policy).
