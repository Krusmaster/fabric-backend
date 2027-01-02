# SAP: order to cash

Generated from `fabric_backend/packs/sap/` (pack `sap`, version 0.2.0) by `python -m fabric_backend.skill_reference --write`. Do not edit by hand; change the pack and regenerate.

**Status: proposed.** The pack is written from public documentation and has not been reviewed by its maintainer. Sources opened when the pack was written: 14 of the 17 cited in this file. Links counted on a real system: 0 of 51. No link here has been counted against a real customer system. Every key and link below is a candidate from public documentation, not a fact about your data: count it on your rows before relying on it.

Variants: `ecc`: SAP ERP 6.0 (ECC). Not verified per enhancement package. `s4hana`: SAP S/4HANA (on-premise and private cloud). Not verified per release.

Each link reads `source.columns -> target.columns`. "applied" means the pack joins it for every row; "listed, not applied" means it holds only under its condition.

## Contents

- SAP order to cash: tables, relationships, traps
- Sources

## SAP order to cash

Customers, sales orders, deliveries, billing, document flow, partners.

### Tables (20)

- **KNA1**: Customer master, general data. Level: master. Key: MANDT+KUNNR. Personal data: NAME1 (name), NAME2 (name), STRAS (address), PSTLZ (address), ORT01 (address), TELF1 (telephone), TELFX (telephone). Sources: `sap_help_customer_tables`.
  Note: In S/4HANA customers are maintained as business partners; KNA1 is still the customer table that sales documents point at.
- **KNVV**: Customer master, sales area data. Level: master. Key: MANDT+KUNNR+VKORG+VTWEG+SPART. Sources: `sap_help_customer_tables`.
  Note: One row per customer and sales area (sales organization, distribution channel, division).
- **MARA**: Material master, general data. Level: master. Key: MANDT+MATNR. Sources: `sap_help_material_tables`.
  Note: MATNR is 18 characters in ECC and 40 in S/4HANA; numeric material numbers are stored with leading zeros.
- **MAKT**: Material descriptions. Level: text. Key: MANDT+MATNR+SPRAS. Sources: `sap_help_material_tables`.
  Note: One row per material and language: filter on SPRAS before joining, or every order line is repeated once per language.
- **TVKO**: Sales organizations. Level: organization. Key: MANDT+VKORG. Sources: `sap_help_sd`.
- **TVTW**: Distribution channels. Level: organization. Key: MANDT+VTWEG. Sources: `sap_help_sd`.
- **TSPA**: Divisions. Level: organization. Key: MANDT+SPART. Sources: `sap_help_sd`.
- **T001**: Company codes. Level: organization. Key: MANDT+BUKRS. Sources: `sap_help_sd`.
- **VBAK**: Sales document, header. Level: header. Key: MANDT+VBELN. Also unique: MANDT+KNUMV. Amounts: NETWR (header level, currency WAERK). Sources: `sap_help_bor_sales_key`, `sap_ontology`.
  Note: Orders, quotations, contracts and returns share this table; AUART (and VBTYP) tell them apart.
- **VBAP**: Sales document, items. Level: item. Key: MANDT+VBELN+POSNR. Amounts: NETWR (item level, currency WAERK). Sources: `sap_help_bor_sales_key`, `sap_help_batch_object_keys`, `sap_ontology`.
- **VBEP**: Sales document, schedule lines. Level: schedule_line. Key: MANDT+VBELN+POSNR+ETENR. Sources: `sap_help_sd`, `sap_ontology`.
  Note: Several schedule lines per item: a join of VBAP and VBEP repeats the item's NETWR once per schedule line.
- **VBUK**: Sales document, header status. Level: status. Key: MANDT+VBELN. Variants: ecc. Sources: `sap_help_sd`, `sap_learning_s4_sales`, `sap_help_s4_simplification`.
  Note: ECC only: in S/4HANA the status fields moved into VBAK, LIKP and VBRK.
- **VBUP**: Sales document, item status. Level: status. Key: MANDT+VBELN+POSNR. Variants: ecc. Sources: `sap_help_sd`, `sap_learning_s4_sales`, `sap_help_s4_simplification`.
  Note: ECC only: in S/4HANA the item status fields moved into VBAP and LIPS; the status of a billing document is on VBRK.
- **VBPA**: Partners of sales, delivery and billing documents. Level: partner. Key: MANDT+VBELN+POSNR+PARVW. Sources: `sap_help_sd`.
  Note: One row per document, item and partner function. POSNR 000000 holds the partners of the whole document. PARVW is the internal function code (AG sold-to, WE ship-to, RE bill-to, RG payer; shown as SP, SH, BP, PY in English logons). Sold-to, ship-to and payer may be three different customers.
- **LIKP**: Delivery, header. Level: header. Key: MANDT+VBELN. Sources: `sap_help_gpd_object_keys`.
- **LIPS**: Delivery, items. Level: item. Key: MANDT+VBELN+POSNR. Sources: `sap_help_batch_object_keys`.
- **VBRK**: Billing document, header. Level: header. Key: MANDT+VBELN. Also unique: MANDT+KNUMV. Amounts: NETWR (header level, currency WAERK); MWSBK (header level, currency WAERK). Sources: `sap_help_sd`.
  Note: Cancellations and credit memos are billing documents too; FKART and the cancellation flag decide whether to count them.
- **VBRP**: Billing document, items. Level: item. Key: MANDT+VBELN+POSNR. Amounts: NETWR (item level, currency VBRK.WAERK). Sources: `sap_help_sd`.
  Note: The currency of an item amount is the header's WAERK: join VBRK before converting or adding across documents.
- **VBFA**: Sales document flow. Level: document_flow. Key: MANDT+VBELV+POSNV+VBELN+POSNN+VBTYP_N. Sources: `sap_help_sd`, `sap_learning_s4_sales`, `sap_help_s4_simplification`.
  Note: The key as documented for ECC; S/4HANA simplified the table and its key may differ by release (not verified). A link table between any preceding and any subsequent document: an order item can have several deliveries and a delivery can serve several orders. VBTYP_V and VBTYP_N say which kind of document each side is.
- **KNVK**: Contact persons. Level: master. Key: MANDT+PARNR. Personal data: NAMEV (name), NAME1 (name), TELF1 (telephone), GBDAT (birth date). Sources: `sap_help_customer_tables`, `sap_help_bw_contact_person`.
  Note: One row per contact person of a customer (KUNNR) or a supplier (LIFNR); NAMEV is the first name, NAME1 the last name. Every row is about a person.

### Relationships (51)

- VBAP.MANDT+VBELN -> VBAK.MANDT+VBELN · many-to-one · applied. Sources: `sap_help_bor_sales_key`, `sap_ontology`.
- VBEP.MANDT+VBELN+POSNR -> VBAP.MANDT+VBELN+POSNR · many-to-one · applied. Sources: `sap_help_sd`, `sap_ontology`.
- VBUK.MANDT+VBELN -> VBAK.MANDT+VBELN · one-to-one · listed, not applied · variants ecc. Condition: VBUK also holds the status of deliveries and billing documents; only rows of sales documents find a VBAK row. Sources: `sap_help_sd`.
- VBUP.MANDT+VBELN+POSNR -> VBAP.MANDT+VBELN+POSNR · one-to-one · listed, not applied · variants ecc. Condition: VBUP also holds item status of deliveries and billing documents; only rows of sales documents find a VBAP row. Sources: `sap_help_sd`.
- VBAK.MANDT+KUNNR -> KNA1.MANDT+KUNNR · many-to-one · applied · role sold_to. Sources: `sap_help_bw_sales_header`.
- VBAK.MANDT+VKORG -> TVKO.MANDT+VKORG · many-to-one · applied. Sources: `sap_help_sd`.
- VBAK.MANDT+VTWEG -> TVTW.MANDT+VTWEG · many-to-one · applied. Sources: `sap_help_sd`.
- VBAK.MANDT+SPART -> TSPA.MANDT+SPART · many-to-one · applied. Sources: `sap_help_sd`.
- VBAK.MANDT+KUNNR+VKORG+VTWEG+SPART -> KNVV.MANDT+KUNNR+VKORG+VTWEG+SPART · many-to-one · applied · role sold_to_sales_area. Sources: `sap_help_bw_sales_header`.
- VBAP.MANDT+MATNR -> MARA.MANDT+MATNR · many-to-one · applied. Sources: `sap_help_bw_sales_item`.
- MAKT.MANDT+MATNR -> MARA.MANDT+MATNR · many-to-one · applied. Sources: `sap_help_ds_mara_makt`.
- KNVV.MANDT+KUNNR -> KNA1.MANDT+KUNNR · many-to-one · applied. Sources: `sap_help_customer_tables`.
- KNVV.MANDT+VKORG -> TVKO.MANDT+VKORG · many-to-one · applied. Sources: `sap_help_sd`.
- TVKO.MANDT+BUKRS -> T001.MANDT+BUKRS · many-to-one · applied. Sources: `sap_help_sd`.
- LIPS.MANDT+VBELN -> LIKP.MANDT+VBELN · many-to-one · applied. Sources: `sap_help_batch_object_keys`.
- LIPS.MANDT+VGBEL+VGPOS -> VBAP.MANDT+VBELN+POSNR · many-to-one · applied · role order_item. Note: VGBEL/VGPOS name the reference document; for deliveries created from sales orders that is the order item. Deliveries without an order reference leave them empty. Sources: `sap_help_sd`.
- LIPS.MANDT+MATNR -> MARA.MANDT+MATNR · many-to-one · applied. Sources: `sap_help_bw_delivery_item`.
- LIKP.MANDT+KUNNR -> KNA1.MANDT+KUNNR · many-to-one · applied · role ship_to. Sources: `sap_help_bw_delivery_item`.
- LIKP.MANDT+KUNAG -> KNA1.MANDT+KUNNR · many-to-one · applied · role sold_to. Sources: `sap_help_bw_delivery_item`.
- VBRP.MANDT+VBELN -> VBRK.MANDT+VBELN · many-to-one · applied. Sources: `sap_help_sd`.
- VBRP.MANDT+AUBEL+AUPOS -> VBAP.MANDT+VBELN+POSNR · many-to-one · applied · role order_item. Sources: `sap_help_bw_billing_item`.
- VBRP.MANDT+VGBEL+VGPOS -> LIPS.MANDT+VBELN+POSNR · many-to-one · applied · role delivery_item. Note: Only for delivery-related billing; for order-related billing VGBEL/VGPOS name the order item instead. Sources: `sap_help_sd`.
- VBRP.MANDT+MATNR -> MARA.MANDT+MATNR · many-to-one · applied. Sources: `sap_help_bw_billing_item`.
- VBRK.MANDT+KUNAG -> KNA1.MANDT+KUNNR · many-to-one · applied · role sold_to. Sources: `sap_help_bw_billing_header`.
- VBRK.MANDT+KUNRG -> KNA1.MANDT+KUNNR · many-to-one · applied · role payer. Sources: `sap_help_bw_billing_header`.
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
- KNVK.MANDT+KUNNR -> KNA1.MANDT+KUNNR · many-to-one · applied · role customer · a blank or all-zero value means no reference. Note: Contact persons of suppliers leave KUNNR blank. Sources: `sap_help_bw_contact_person`.
- KNVK.MANDT+LIFNR -> LFA1.MANDT+LIFNR · many-to-one · applied · role supplier · a blank or all-zero value means no reference. Note: Contact persons of customers leave LIFNR blank. Sources: `sap_help_sd`.
- VBPA.MANDT+PARNR -> KNVK.MANDT+PARNR · many-to-one · applied · role contact_person · a blank or all-zero value means no reference. Note: Partner rows of contact-person functions only; the others leave PARNR blank. Sources: `sap_help_sd`.

### Traps (8)

- **MANDT in every join** (`client`). Every client-specific table starts its key with the client (MANDT). One database can hold several clients, so a join on VBELN alone can pair an order of one client with an item of another. The pack's keys and relationships always carry MANDT; when an extract has dropped the column, the pack drops it on both sides and says so. Sources: `sap_help_client`.
- **Header amounts and item amounts are different levels** (`amount_levels`). VBAK.NETWR is the net value of the whole document, VBAP.NETWR that of one item. Summing VBAK.NETWR over a join with VBAP counts each order once per item (Krusgraph's 'the total that doubles' check, amounts.py); summing VBAP.NETWR over a join with VBEP counts each item once per schedule line. Sum each amount on its own table. Sources: `sap_help_sd`.
- **Currency per document** (`currency`). NETWR is in the document currency WAERK, which can differ from document to document. Adding NETWR across documents without converting adds different currencies. VBRP has no currency of its own; its amounts are in VBRK.WAERK. Sources: `sap_help_sd`.
- **Leading zeros in number columns** (`leading_zeros`). Document, customer and material numbers are text columns; numeric values are stored right-aligned with leading zeros (VBELN '0000012345'). A join with a source that stores 12345 as an integer or without zeros finds nothing. Pad or strip on one side, the same way everywhere. Sources: `sap_help_sd`.
- **VBFA is many-to-many** (`document_flow`). An order item can be delivered in several deliveries and a delivery can serve several orders; the same holds between deliveries and invoices. VBFA records each pair. Joining orders to invoices through VBFA multiplies rows on both sides: aggregate on one side first, and filter VBTYP_V/VBTYP_N to the document kinds you mean. Sources: `sap_help_sd`, `sap_learning_s4_sales`, `sap_help_s4_simplification`.
- **Sold-to, ship-to and payer may differ** (`partners`). VBAK.KUNNR is the sold-to party. The ship-to party and the payer are rows of VBPA (PARVW), and on deliveries and billing documents in LIKP.KUNNR and VBRK.KUNRG. 'Revenue per customer' needs a choice of which of them. Sources: `sap_help_sd`, `sap_help_bw_sales_header`.
- **Text tables have one row per language** (`texts`). MAKT has one row per material and language; filter SPRAS before joining. Sources: `sap_help_material_tables`, `sap_help_ds_mara_makt`.
- **Contact persons are people, every row** (`contact_persons`). KNVK holds one row per contact person of a customer or supplier: first and last name, telephone, birth date. Unlike KNA1, where a customer may be a company, every KNVK row is about a person. The pack names these columns as personal data, so sample_rows masks them. Sources: `sap_help_sd`, `sap_help_bw_contact_person`.

## Sources

- `sap_help_batch_object_keys`: SAP Help Portal: SAP ERP 6.0, Define Batch-Related Object Types and Parameters. SAP. https://help.sap.com/docs/SAP_ERP/3db8848948314edeabbea684714e1055/bbfeb753128eb44ce10000000a174cb4.html Opened. Read 1 January 2027. Lists object types with their table and key fields: the delivery item in LIPS by VBELN and POSNR, the sales order item in VBAP by VBELN and POSNR, the purchase order item in EKPO by EBELN and EBELP.
- `sap_help_bor_sales_key`: SAP Help Portal: ABAP Platform, Business Object Repository, Implementation Program for a Virtual Attribute. SAP. https://help.sap.com/docs/ABAP_PLATFORM_NEW/a602ff71a47c441bb3000504ec938fea/94a732a61d4b41a88d7992535cd5af80.html Opened. Read 1 January 2027. Says the key field of the sales document object references VBAK-VBELN and the key fields of the sales document item reference VBAP-VBELN and VBAP-POSNR, and reads the items of a document with a selection on VBAP by VBELN.
- `sap_help_bw_billing_header`: SAP Help Portal: BI Content, Extraction SD Sales: Billing Document - Header Data (fields of origin). SAP. https://help.sap.com/docs/BI_CONTENT_757/05535c1b453c4901acc0e53ca0191744/188595d918904438993b95484269d4a2.html Opened. Read 1 January 2027. Names VBRK-KUNAG as the sold-to party, VBRK-KUNRG as the payer, and VBRK-VKORG and VBRK-BUKRS as the sales organization and company code of a billing document. States no key.
- `sap_help_bw_billing_item`: SAP Help Portal: BI Content, Extraction SD Sales: Billing Document - Item Data (fields of origin). SAP. https://help.sap.com/docs/BI_CONTENT_757/05535c1b453c4901acc0e53ca0191744/429a54a7a7e541b1b5f8036979540339.html Opened. Read 1 January 2027. Names VBRP-AUBEL and VBRP-AUPOS as the sales document and sales document item of a billing item, VBRP-MATNR as the material number, and VBRP-VGBEL and VGPOS as the reference document and its item (the page does not say which kind of document). States no key.
- `sap_help_bw_contact_person`: SAP Help Portal: BI Content, Contact Person (fields of origin). SAP. https://help.sap.com/docs/BI_CONTENT_757/39f153060fa34c0185d35b071c49c2b4/df367e53f33d6359e10000000a174cb4.html Opened. Read 1 January 2027. Names KNVK-PARNR as the contact person number, KNVK-KUNNR as the customer number, KNVK-NAMEV as the first name and KNVK-NAME1 as the name. Does not mention a supplier column.
- `sap_help_bw_delivery_item`: SAP Help Portal: BI Content, Extraction SD Sales: Delivery Item (fields of origin). SAP. https://help.sap.com/docs/BI_CONTENT_757/05535c1b453c4901acc0e53ca0191744/b06a0e5b95e34fc890a515daa03d4b75.html Opened. Read 1 January 2027. Names LIKP-KUNNR as the ship-to party and LIKP-KUNAG as the sold-to party of a delivery, LIPS-MATNR as the material number, and LIPS-VGBEL and VGPOS as the number and item of the reference document (the page does not say which kind of document). States no key.
- `sap_help_bw_sales_header`: SAP Help Portal: BI Content, Extraction SD Sales: Document Header (fields of origin). SAP. https://help.sap.com/docs/BI_CONTENT_757/05535c1b453c4901acc0e53ca0191744/f03baf6718d2427a94ced005f298be06.html Opened. Read 1 January 2027. Names, per extracted field, the table and field of origin: VBAK-KUNNR is the sold-to party, VBAK-VKORG the sales organization, VBAK-VTWEG the distribution channel, VBAK-SPART the division. States no key.
- `sap_help_bw_sales_item`: SAP Help Portal: BI Content, Extraction SD Sales: Document Item (fields of origin). SAP. https://help.sap.com/docs/BI_CONTENT_757/05535c1b453c4901acc0e53ca0191744/3a27b6962129448ebe71fd945cfa8823.html Opened. Read 1 January 2027. Names VBAP-MATNR as the material number of the sales document item. States no key.
- `sap_help_client`: SAP Help Portal: ABAP keyword documentation, client handling (the client column as the first key field of client-specific tables). SAP. https://help.sap.com/doc/abapdocu_latest_index_htm/latest/en-US/index.htm Not opened; cited from public knowledge and unverified. Not fetched in the writing session (network policy).
- `sap_help_customer_tables`: SAP Help Portal: SAP support content, Sales and Distribution, Customer master data (the main tables and their keys). SAP. https://help.sap.com/docs/SUPPORT_CONTENT/sd/3362915401.html Opened. Read 1 January 2027. Lists the main customer master tables with their key: KNA1 by KUNNR (general data), KNB1 by KUNNR and BUKRS (company code), KNVV by KUNNR, sales organization, VTWEG and SPART (sales area), KNVK by PARNR (contact person). The page prints the sales organization column of KNVV as VKOGRG.
- `sap_help_ds_mara_makt`: SAP Help Portal: SAP Data Services, Defining the query with a join between source tables. SAP. https://help.sap.com/docs/SAP_DATA_SERVICES/8df1dcdec88b4df2afc3eb1cc954b3dc/578399426d6d1014b3fc9283b0e91070.html Opened. Read 1 January 2027. Joins the two tables with MARA.MATNR = MAKT.MATNR and adds a condition on SPRAS to pick one language.
- `sap_help_gpd_object_keys`: SAP Help Portal: SAP ERP 6.0, GPD Archiving ADK-Independent Deletion Phase (which table and fields identify each object). SAP. https://help.sap.com/docs/SAP_ERP/cfff13ea14f3430488af41bbc02dbb69/d3f4c353b677b44ce10000000a174cb4.html Opened. Read 1 January 2027. Lists, per object, the table and fields that say whether it exists: a delivery document in LIKP by VBELN; a purchase order item in EKPO by EBELN and EBELP.
- `sap_help_material_tables`: SAP Help Portal: SAP support content, Material Master Data Structures (tables and their keys). SAP. https://help.sap.com/docs/SUPPORT_CONTENT/ldm/3363506132.html Opened. Read 1 January 2027. Lists the material master tables with their key: MARA by MATNR (general material data), MAKT by MATNR and SPRAS (descriptions).
- `sap_help_s4_simplification`: SAP Help Portal: Simplification List for SAP S/4HANA 2023 Feature Pack Stack 3 (PDF). SAP. https://help.sap.com/doc/c34b5ef72430484cb4d8895d5edd12af/2023/en-US/SIMPL_OP2023.pdf Opened. Read 1 January 2027. Says for SAP S/4HANA: the status tables VBUK and VBUP are eliminated and their fields moved to VBAK and VBAP for sales documents, LIKP and LIPS for deliveries and VBRK for billing documents; the data element of the document category changed from one character to four; the document flow table VBFA was simplified and its content changes incompatibly; KONV is replaced as the stored table by PRCD_ELEMENTS and its content migrated; BSID, BSAD, BSIK, BSAK, BSIS and BSAS are removed and replaced by compatibility views of the same name that can be read but not written. States no key of any of these tables.
- `sap_help_sd`: SAP Help Portal: SAP ERP and SAP S/4HANA product documentation, Sales and Distribution (sales, shipping and billing documents). SAP. https://help.sap.com/docs/SAP_ERP Not opened; cited from public knowledge and unverified. Not one page but the product documentation as a whole. On 1 January 2027 the claims that still cite this entry were looked for on help.sap.com and no page that states them was found; they stand as cited from public knowledge of the documentation, to be re-checked.
- `sap_learning_s4_sales`: SAP Learning: Exploring functions and innovations in SAP S/4HANA Sales, lesson 'Identifying data model simplifications in SAP S/4HANA' (document conditions moved from KONV to PRCD_ELEMENTS). SAP. https://learning.sap.com/learning-journeys/exploring-functions-and-innovations-in-sap-s-4hana-sales/identifying-data-model-simplifications-in-sap-s-4hana_fd1c3867-7016-40f1-9e98-3d44a5e81f25 Not opened; cited from public knowledge and unverified. Found in a web search on 28 October 2026; the search summary named a pricing change on this page. The page itself could not be fetched (network policy).
- `sap_ontology`: Krusmaster/sap-ontology README: header/item pairs VBAK -> VBAP (join on VBELN) and VBAP -> VBEP (join on VBELN, POSNR). Krusmaster. https://github.com/Krusmaster/sap-ontology Opened. Used only where it agrees with SAP's public documentation of the same tables.
