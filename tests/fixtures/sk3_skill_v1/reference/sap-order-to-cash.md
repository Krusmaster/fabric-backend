# SAP: order to cash

Generated from `fabric_backend/packs/sap/` (pack `sap`, version 0.2.0) by `python -m fabric_backend.skill_reference --write`. Do not edit by hand; change the pack and regenerate.

**Status: proposed.** The pack is written from public documentation and has not been reviewed by its maintainer. Sources opened when the pack was written: 1 of the 4 cited in this file. Links counted on a real system: 0 of 51. No link here has been counted against a real customer system. Every key and link below is a candidate from public documentation, not a fact about your data: count it on your rows before relying on it.

Variants: `ecc`: SAP ERP 6.0 (ECC). Not verified per enhancement package. `s4hana`: SAP S/4HANA (on-premise and private cloud). Not verified per release.

Each link reads `source.columns -> target.columns`. "applied" means the pack joins it for every row; "listed, not applied" means it holds only under its condition.

## Contents

- SAP order to cash: tables, relationships, traps
- Sources

## SAP order to cash

Customers, sales orders, deliveries, billing, document flow, partners.

### Tables (20)

- **KNA1**: Customer master, general data. Level: master. Key: MANDT+KUNNR. Personal data: NAME1 (name), NAME2 (name), STRAS (address), PSTLZ (address), ORT01 (address), TELF1 (telephone), TELFX (telephone). Sources: `sap_help_sd`.
  Note: In S/4HANA customers are maintained as business partners; KNA1 is still the customer table that sales documents point at.
- **KNVV**: Customer master, sales area data. Level: master. Key: MANDT+KUNNR+VKORG+VTWEG+SPART. Sources: `sap_help_sd`.
  Note: One row per customer and sales area (sales organization, distribution channel, division).
- **MARA**: Material master, general data. Level: master. Key: MANDT+MATNR. Sources: `sap_help_sd`.
  Note: MATNR is 18 characters in ECC and 40 in S/4HANA; numeric material numbers are stored with leading zeros.
- **MAKT**: Material descriptions. Level: text. Key: MANDT+MATNR+SPRAS. Sources: `sap_help_sd`.
  Note: One row per material and language: filter on SPRAS before joining, or every order line is repeated once per language.
- **TVKO**: Sales organizations. Level: organization. Key: MANDT+VKORG. Sources: `sap_help_sd`.
- **TVTW**: Distribution channels. Level: organization. Key: MANDT+VTWEG. Sources: `sap_help_sd`.
- **TSPA**: Divisions. Level: organization. Key: MANDT+SPART. Sources: `sap_help_sd`.
- **T001**: Company codes. Level: organization. Key: MANDT+BUKRS. Sources: `sap_help_sd`.
- **VBAK**: Sales document, header. Level: header. Key: MANDT+VBELN. Also unique: MANDT+KNUMV. Amounts: NETWR (header level, currency WAERK). Sources: `sap_help_sd`, `sap_ontology`.
  Note: Orders, quotations, contracts and returns share this table; AUART (and VBTYP) tell them apart.
- **VBAP**: Sales document, items. Level: item. Key: MANDT+VBELN+POSNR. Amounts: NETWR (item level, currency WAERK). Sources: `sap_help_sd`, `sap_ontology`.
- **VBEP**: Sales document, schedule lines. Level: schedule_line. Key: MANDT+VBELN+POSNR+ETENR. Sources: `sap_help_sd`, `sap_ontology`.
  Note: Several schedule lines per item: a join of VBAP and VBEP repeats the item's NETWR once per schedule line.
- **VBUK**: Sales document, header status. Level: status. Key: MANDT+VBELN. Variants: ecc. Sources: `sap_help_sd`, `sap_learning_s4_sales`.
  Note: ECC only: in S/4HANA the status fields moved into VBAK, LIKP and VBRK.
- **VBUP**: Sales document, item status. Level: status. Key: MANDT+VBELN+POSNR. Variants: ecc. Sources: `sap_help_sd`, `sap_learning_s4_sales`.
  Note: ECC only: in S/4HANA the status fields moved into VBAP, LIPS and VBRP.
- **VBPA**: Partners of sales, delivery and billing documents. Level: partner. Key: MANDT+VBELN+POSNR+PARVW. Sources: `sap_help_sd`.
  Note: One row per document, item and partner function. POSNR 000000 holds the partners of the whole document. PARVW is the internal function code (AG sold-to, WE ship-to, RE bill-to, RG payer; shown as SP, SH, BP, PY in English logons). Sold-to, ship-to and payer may be three different customers.
- **LIKP**: Delivery, header. Level: header. Key: MANDT+VBELN. Sources: `sap_help_sd`.
- **LIPS**: Delivery, items. Level: item. Key: MANDT+VBELN+POSNR. Sources: `sap_help_sd`.
- **VBRK**: Billing document, header. Level: header. Key: MANDT+VBELN. Also unique: MANDT+KNUMV. Amounts: NETWR (header level, currency WAERK); MWSBK (header level, currency WAERK). Sources: `sap_help_sd`.
  Note: Cancellations and credit memos are billing documents too; FKART and the cancellation flag decide whether to count them.
- **VBRP**: Billing document, items. Level: item. Key: MANDT+VBELN+POSNR. Amounts: NETWR (item level, currency VBRK.WAERK). Sources: `sap_help_sd`.
  Note: The currency of an item amount is the header's WAERK: join VBRK before converting or adding across documents.
- **VBFA**: Sales document flow. Level: document_flow. Key: MANDT+VBELV+POSNV+VBELN+POSNN+VBTYP_N. Sources: `sap_help_sd`, `sap_learning_s4_sales`.
  Note: The key as documented for ECC; S/4HANA simplified the table and its key may differ by release (not verified). A link table between any preceding and any subsequent document: an order item can have several deliveries and a delivery can serve several orders. VBTYP_V and VBTYP_N say which kind of document each side is.
- **KNVK**: Contact persons. Level: master. Key: MANDT+PARNR. Personal data: NAMEV (name), NAME1 (name), TELF1 (telephone), GBDAT (birth date). Sources: `sap_help_sd`.
  Note: One row per contact person of a customer (KUNNR) or a supplier (LIFNR); NAMEV is the first name, NAME1 the last name. Every row is about a person.

### Relationships (51)

- VBAP.MANDT+VBELN -> VBAK.MANDT+VBELN · many-to-one · applied. Sources: `sap_help_sd`, `sap_ontology`.
- VBEP.MANDT+VBELN+POSNR -> VBAP.MANDT+VBELN+POSNR · many-to-one · applied. Sources: `sap_help_sd`, `sap_ontology`.
- VBUK.MANDT+VBELN -> VBAK.MANDT+VBELN · one-to-one · listed, not applied · variants ecc. Condition: VBUK also holds the status of deliveries and billing documents; only rows of sales documents find a VBAK row. Sources: `sap_help_sd`.
- VBUP.MANDT+VBELN+POSNR -> VBAP.MANDT+VBELN+POSNR · one-to-one · listed, not applied · variants ecc. Condition: VBUP also holds item status of deliveries and billing documents; only rows of sales documents find a VBAP row. Sources: `sap_help_sd`.
- VBAK.MANDT+KUNNR -> KNA1.MANDT+KUNNR · many-to-one · applied · role sold_to. Sources: `sap_help_sd`.
- VBAK.MANDT+VKORG -> TVKO.MANDT+VKORG · many-to-one · applied. Sources: `sap_help_sd`.
- VBAK.MANDT+VTWEG -> TVTW.MANDT+VTWEG · many-to-one · applied. Sources: `sap_help_sd`.
- VBAK.MANDT+SPART -> TSPA.MANDT+SPART · many-to-one · applied. Sources: `sap_help_sd`.
- VBAK.MANDT+KUNNR+VKORG+VTWEG+SPART -> KNVV.MANDT+KUNNR+VKORG+VTWEG+SPART · many-to-one · applied · role sold_to_sales_area. Sources: `sap_help_sd`.
- VBAP.MANDT+MATNR -> MARA.MANDT+MATNR · many-to-one · applied. Sources: `sap_help_sd`.
- MAKT.MANDT+MATNR -> MARA.MANDT+MATNR · many-to-one · applied. Sources: `sap_help_sd`.
- KNVV.MANDT+KUNNR -> KNA1.MANDT+KUNNR · many-to-one · applied. Sources: `sap_help_sd`.
- KNVV.MANDT+VKORG -> TVKO.MANDT+VKORG · many-to-one · applied. Sources: `sap_help_sd`.
- TVKO.MANDT+BUKRS -> T001.MANDT+BUKRS · many-to-one · applied. Sources: `sap_help_sd`.
- LIPS.MANDT+VBELN -> LIKP.MANDT+VBELN · many-to-one · applied. Sources: `sap_help_sd`.
- LIPS.MANDT+VGBEL+VGPOS -> VBAP.MANDT+VBELN+POSNR · many-to-one · applied · role order_item. Note: VGBEL/VGPOS name the reference document; for deliveries created from sales orders that is the order item. Deliveries without an order reference leave them empty. Sources: `sap_help_sd`.
- LIPS.MANDT+MATNR -> MARA.MANDT+MATNR · many-to-one · applied. Sources: `sap_help_sd`.
- LIKP.MANDT+KUNNR -> KNA1.MANDT+KUNNR · many-to-one · applied · role ship_to. Sources: `sap_help_sd`.
- LIKP.MANDT+KUNAG -> KNA1.MANDT+KUNNR · many-to-one · applied · role sold_to. Sources: `sap_help_sd`.
- VBRP.MANDT+VBELN -> VBRK.MANDT+VBELN · many-to-one · applied. Sources: `sap_help_sd`.
- VBRP.MANDT+AUBEL+AUPOS -> VBAP.MANDT+VBELN+POSNR · many-to-one · applied · role order_item. Sources: `sap_help_sd`.
- VBRP.MANDT+VGBEL+VGPOS -> LIPS.MANDT+VBELN+POSNR · many-to-one · applied · role delivery_item. Note: Only for delivery-related billing; for order-related billing VGBEL/VGPOS name the order item instead. Sources: `sap_help_sd`.
- VBRP.MANDT+MATNR -> MARA.MANDT+MATNR · many-to-one · applied. Sources: `sap_help_sd`.
- VBRK.MANDT+KUNAG -> KNA1.MANDT+KUNNR · many-to-one · applied · role sold_to. Sources: `sap_help_sd`.
- VBRK.MANDT+KUNRG -> KNA1.MANDT+KUNNR · many-to-one · applied · role payer. Sources: `sap_help_sd`.
- VBRK.MANDT+VKORG -> TVKO.MANDT+VKORG · many-to-one · applied. Sources: `sap_help_sd`.
- VBPA.MANDT+KUNNR -> KNA1.MANDT+KUNNR · many-to-one · applied · a blank or all-zero value means no reference. Note: Customer partners only; contact persons, vendors and employees as partners use other columns and leave KUNNR empty. Sources: `sap_help_sd`.
- VBPA.MANDT+VBELN -> VBAK.MANDT+VBELN · many-to-one · listed, not applied. Condition: VBPA also holds the partners of deliveries and billing documents; only rows of sales documents find a VBAK row. Sources: `sap_help_sd`.
- VBFA.MANDT+VBELV+POSNV -> VBAP.MANDT+VBELN+POSNR · many-to-one · applied · role preceding_order_item · only where source VBTYP_V in A, B, C, E, G, H, I, K, L. Note: Rows whose preceding document is a sales document (VBTYP_V). Document category values as documented for ECC; that S/4HANA uses the same values is not verified. Sources: `sap_help_sd`.
- VBFA.MANDT+VBELN+POSNN -> LIPS.MANDT+VBELN+POSNR · many-to-one · applied · role subsequent_delivery_item · only where source VBTYP_N in J, T. Note: Rows whose subsequent document is a delivery (VBTYP_N). Document category values as documented for ECC; that S/4HANA uses the same values is not verified. Sources: `sap_help_sd`.
- VBFA.MANDT+VBELN+POSNN -> VBRP.MANDT+VBELN+POSNR · many-to-one · applied · role subsequent_billing_item · only where source VBTYP_N in M, N, O, P, S, U. Note: Rows whose subsequent document is a billing document (VBTYP_N). Document category values as documented for ECC; that S/4HANA uses the same values is not verified. Sources: `sap_help_sd`.
- VBRK.MANDT+BUKRS -> T001.MANDT+BUKRS · many-to-one · applied. Sources: `sap_help_sd`.
- KNVV.MANDT+VTWEG -> TVTW.MANDT+VTWEG · many-to-one · applied. Sources: `sap_help_sd`.
- KNVV.MANDT+SPART -> TSPA.MANDT+SPART · many-to-one · applied. Sources: `sap_help_sd`.
- LIKP.MANDT+VKORG -> TVKO.MANDT+VKORG · many-to-one · applied. Sources: `sap_help_sd`.
- VBUP.MANDT+VBELN -> VBUK.MANDT+VBELN · many-to-one · applied · variants ecc. Sources: `sap_help_sd`.
- VBUK.MANDT+VBELN -> LIKP.MANDT+VBELN · one-to-one · listed, not applied · variants ecc. Condition: Only status rows of deliveries find a LIKP row. Sources: `sap_help_sd`.
- VBUK.MANDT+VBELN -> VBRK.MANDT+VBELN · one-to-one · listed, not applied · variants ecc. Condition: Only status rows of billing documents find a VBRK row. Sources: `sap_help_sd`.
- VBUP.MANDT+VBELN+POSNR -> LIPS.MANDT+VBELN+POSNR · one-to-one · listed, not applied · variants ecc. Condition: Only item status rows of deliveries find a LIPS row. Sources: `sap_help_sd`.
- VBUP.MANDT+VBELN+POSNR -> VBRP.MANDT+VBELN+POSNR · one-to-one · listed, not applied · variants ecc. Condition: Only item status rows of billing documents find a VBRP row. Sources: `sap_help_sd`.
- VBPA.MANDT+VBELN -> LIKP.MANDT+VBELN · many-to-one · listed, not applied. Condition: Only partner rows of deliveries find a LIKP row. Sources: `sap_help_sd`.
- VBPA.MANDT+VBELN -> VBRK.MANDT+VBELN · many-to-one · listed, not applied. Condition: Only partner rows of billing documents find a VBRK row. Sources: `sap_help_sd`.
- VBPA.MANDT+VBELN+POSNR -> VBAP.MANDT+VBELN+POSNR · many-to-one · listed, not applied. Condition: Only item-level partner rows (POSNR not 000000) of sales documents find a VBAP row. Sources: `sap_help_sd`.
- VBPA.MANDT+VBELN+POSNR -> LIPS.MANDT+VBELN+POSNR · many-to-one · listed, not applied. Condition: Only item-level partner rows of deliveries find a LIPS row. Sources: `sap_help_sd`.
- VBPA.MANDT+VBELN+POSNR -> VBRP.MANDT+VBELN+POSNR · many-to-one · listed, not applied. Condition: Only item-level partner rows of billing documents find a VBRP row. Sources: `sap_help_sd`.
- VBFA.MANDT+VBELN -> VBAK.MANDT+VBELN · many-to-one · applied · only where source VBTYP_N in A, B, C, E, G, H, I, K, L. Note: Rows whose subsequent document is a sales document (VBTYP_N). Document category values as documented for ECC; that S/4HANA uses the same values is not verified. Sources: `sap_help_sd`.
- VBFA.MANDT+VBELN -> LIKP.MANDT+VBELN · many-to-one · applied · only where source VBTYP_N in J, T. Note: Rows whose subsequent document is a delivery (VBTYP_N). Document category values as documented for ECC; that S/4HANA uses the same values is not verified. Sources: `sap_help_sd`.
- VBFA.MANDT+VBELN -> VBRK.MANDT+VBELN · many-to-one · applied · only where source VBTYP_N in M, N, O, P, S, U. Note: Rows whose subsequent document is a billing document (VBTYP_N). Document category values as documented for ECC; that S/4HANA uses the same values is not verified. Sources: `sap_help_sd`.
- KNVK.MANDT+KUNNR -> KNA1.MANDT+KUNNR · many-to-one · applied · role customer · a blank or all-zero value means no reference. Note: Contact persons of suppliers leave KUNNR blank. Sources: `sap_help_sd`.
- KNVK.MANDT+LIFNR -> LFA1.MANDT+LIFNR · many-to-one · applied · role supplier · a blank or all-zero value means no reference. Note: Contact persons of customers leave LIFNR blank. Sources: `sap_help_sd`.
- VBPA.MANDT+PARNR -> KNVK.MANDT+PARNR · many-to-one · applied · role contact_person · a blank or all-zero value means no reference. Note: Partner rows of contact-person functions only; the others leave PARNR blank. Sources: `sap_help_sd`.

### Traps (8)

- **MANDT in every join** (`client`). Every client-specific table starts its key with the client (MANDT). One database can hold several clients, so a join on VBELN alone can pair an order of one client with an item of another. The pack's keys and relationships always carry MANDT; when an extract has dropped the column, the pack drops it on both sides and says so. Sources: `sap_help_client`.
- **Header amounts and item amounts are different levels** (`amount_levels`). VBAK.NETWR is the net value of the whole document, VBAP.NETWR that of one item. Summing VBAK.NETWR over a join with VBAP counts each order once per item (Krusgraph's 'the total that doubles' check, amounts.py); summing VBAP.NETWR over a join with VBEP counts each item once per schedule line. Sum each amount on its own table. Sources: `sap_help_sd`.
- **Currency per document** (`currency`). NETWR is in the document currency WAERK, which can differ from document to document. Adding NETWR across documents without converting adds different currencies. VBRP has no currency of its own; its amounts are in VBRK.WAERK. Sources: `sap_help_sd`.
- **Leading zeros in number columns** (`leading_zeros`). Document, customer and material numbers are text columns; numeric values are stored right-aligned with leading zeros (VBELN '0000012345'). A join with a source that stores 12345 as an integer or without zeros finds nothing. Pad or strip on one side, the same way everywhere. Sources: `sap_help_sd`.
- **VBFA is many-to-many** (`document_flow`). An order item can be delivered in several deliveries and a delivery can serve several orders; the same holds between deliveries and invoices. VBFA records each pair. Joining orders to invoices through VBFA multiplies rows on both sides: aggregate on one side first, and filter VBTYP_V/VBTYP_N to the document kinds you mean. Sources: `sap_help_sd`, `sap_learning_s4_sales`.
- **Sold-to, ship-to and payer may differ** (`partners`). VBAK.KUNNR is the sold-to party. The ship-to party and the payer are rows of VBPA (PARVW), and on deliveries and billing documents in LIKP.KUNNR and VBRK.KUNRG. 'Revenue per customer' needs a choice of which of them. Sources: `sap_help_sd`.
- **Text tables have one row per language** (`texts`). MAKT has one row per material and language; filter SPRAS before joining. Sources: `sap_help_sd`.
- **Contact persons are people, every row** (`contact_persons`). KNVK holds one row per contact person of a customer or supplier: first and last name, telephone, birth date. Unlike KNA1, where a customer may be a company, every KNVK row is about a person. The pack names these columns as personal data, so sample_rows masks them. Sources: `sap_help_sd`.

## Sources

- `sap_help_client`: SAP Help Portal: ABAP keyword documentation, client handling (the client column as the first key field of client-specific tables). SAP. https://help.sap.com/doc/abapdocu_latest_index_htm/latest/en-US/index.htm Not opened; cited from public knowledge and unverified. Not fetched in the writing session (network policy).
- `sap_help_sd`: SAP Help Portal: SAP ERP and SAP S/4HANA product documentation, Sales and Distribution (sales, shipping and billing documents). SAP. https://help.sap.com/docs/SAP_ERP Not opened; cited from public knowledge and unverified. help.sap.com could not be reached from the session that wrote this pack (network policy); cited from public knowledge of the documentation, to be re-checked.
- `sap_learning_s4_sales`: SAP Learning: Exploring functions and innovations in SAP S/4HANA Sales, lesson 'Identifying data model simplifications in SAP S/4HANA' (document conditions moved from KONV to PRCD_ELEMENTS). SAP. https://learning.sap.com/learning-journeys/exploring-functions-and-innovations-in-sap-s-4hana-sales/identifying-data-model-simplifications-in-sap-s-4hana_fd1c3867-7016-40f1-9e98-3d44a5e81f25 Not opened; cited from public knowledge and unverified. Found in a web search on 28 October 2026; the search summary named a pricing change on this page. The page itself could not be fetched (network policy).
- `sap_ontology`: Krusmaster/sap-ontology README: header/item pairs VBAK -> VBAP (join on VBELN) and VBAP -> VBEP (join on VBELN, POSNR). Gustav Kruse. https://github.com/Krusmaster/sap-ontology Opened. Used only where it agrees with SAP's public documentation of the same tables.
