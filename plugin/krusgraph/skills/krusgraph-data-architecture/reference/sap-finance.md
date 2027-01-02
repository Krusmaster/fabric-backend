# SAP: finance, accounting document, pricing

Generated from `fabric_backend/packs/sap/` (pack `sap`, version 0.2.0) by `python -m fabric_backend.skill_reference --write`. Do not edit by hand; change the pack and regenerate.

**Status: proposed.** The pack is written from public documentation and has not been reviewed by its maintainer. Sources opened when the pack was written: 11 of the 17 cited in this file. Links counted on a real system: 0 of 54. No link here has been counted against a real customer system. Every key and link below is a candidate from public documentation, not a fact about your data: count it on your rows before relying on it.

Variants: `ecc`: SAP ERP 6.0 (ECC). Not verified per enhancement package. `s4hana`: SAP S/4HANA (on-premise and private cloud). Not verified per release.

Each link reads `source.columns -> target.columns`. "applied" means the pack joins it for every row; "listed, not applied" means it holds only under its condition.

## Contents

- SAP finance: tables, relationships, traps
- SAP accounting document: tables, relationships, traps
- SAP pricing: tables, relationships, traps
- Sources

## SAP finance

Charts of accounts and G/L accounts, customer and supplier open items, cost and profit centers, and how journal lines point at them.

### Tables (11)

- **T004**: Charts of accounts. Level: organization. Key: MANDT+KTOPL. Sources: `sap_help_fi_gl`.
- **SKA1**: G/L account, chart of accounts segment. Level: master. Key: MANDT+KTOPL+SAKNR. Sources: `sap_help_fi_gl`.
  Note: An account number means something only within its chart of accounts (KTOPL).
- **SKB1**: G/L account, company code segment. Level: master. Key: MANDT+BUKRS+SAKNR. Sources: `sap_help_fi_gl`.
  Note: Has no chart of accounts column: the chart comes from the company code (T001.KTOPL).
- **BSID**: Customer open items. Level: item. Key: MANDT+BUKRS+KUNNR+UMSKS+UMSKZ+AUGDT+AUGBL+ZUONR+GJAHR+BELNR+BUZEI. Amounts: WRBTR (item level, currency WAERS); DMBTR (item level, currency company code currency (T001.WAERS)). Variants: ecc. Sources: `sap_help_fi_gl`, `sap_help_s4_finance`, `sap_help_s4_simplification`.
  Note: Copies of customer lines of BSEG that are still open; cleared ones move to BSAD. Marked ECC: in S/4HANA the table is replaced by a compatibility view of the same name, which can be read but not written.
- **BSAD**: Customer cleared items. Level: item. Key: MANDT+BUKRS+KUNNR+UMSKS+UMSKZ+AUGDT+AUGBL+ZUONR+GJAHR+BELNR+BUZEI. Amounts: WRBTR (item level, currency WAERS); DMBTR (item level, currency company code currency (T001.WAERS)). Variants: ecc. Sources: `sap_help_fi_gl`, `sap_help_s4_finance`, `sap_help_s4_simplification`.
- **BSIK**: Supplier open items. Level: item. Key: MANDT+BUKRS+LIFNR+UMSKS+UMSKZ+AUGDT+AUGBL+ZUONR+GJAHR+BELNR+BUZEI. Amounts: WRBTR (item level, currency WAERS); DMBTR (item level, currency company code currency (T001.WAERS)). Variants: ecc. Sources: `sap_help_fi_gl`, `sap_help_s4_finance`, `sap_help_s4_simplification`.
- **BSAK**: Supplier cleared items. Level: item. Key: MANDT+BUKRS+LIFNR+UMSKS+UMSKZ+AUGDT+AUGBL+ZUONR+GJAHR+BELNR+BUZEI. Amounts: WRBTR (item level, currency WAERS); DMBTR (item level, currency company code currency (T001.WAERS)). Variants: ecc. Sources: `sap_help_fi_gl`, `sap_help_s4_finance`, `sap_help_s4_simplification`.
- **TKA01**: Controlling areas. Level: organization. Key: MANDT+KOKRS. Sources: `sap_help_co`.
- **CSKS**: Cost center master. Level: master. Key: MANDT+KOKRS+KOSTL+DATBI. Sources: `sap_help_co`.
  Note: Time-dependent: one row per validity period, ending at DATBI. A cost center number alone matches every period.
- **CEPC**: Profit center master. Level: master. Key: MANDT+PRCTR+DATBI+KOKRS. Sources: `sap_help_co`.
  Note: Time-dependent like CSKS; the controlling area is the last key column.
- **KNB1**: Customer master, company code data. Level: master. Key: MANDT+KUNNR+BUKRS. Sources: `sap_help_customer_tables`, `sap_help_bw_knb1`.
  Note: One row per customer and company code: the reconciliation account (AKONT) and payment terms the receivables of that company use.

### Relationships (39)

- T001.MANDT+KTOPL -> T004.MANDT+KTOPL · many-to-one · applied. Sources: `sap_help_fi_gl`.
- SKA1.MANDT+KTOPL -> T004.MANDT+KTOPL · many-to-one · applied. Sources: `sap_help_fi_gl`.
- SKB1.MANDT+BUKRS -> T001.MANDT+BUKRS · many-to-one · applied. Sources: `sap_help_fi_gl`.
- BSEG.MANDT+BUKRS+HKONT -> SKB1.MANDT+BUKRS+SAKNR · many-to-one · applied · role gl_account · variants ecc. Sources: `sap_help_fi_gl`.
- BSEG.MANDT+KUNNR -> KNA1.MANDT+KUNNR · many-to-one · applied · variants ecc. Note: Customer lines only; other lines leave KUNNR empty. Sources: `sap_help_fi_gl`.
- BSEG.MANDT+LIFNR -> LFA1.MANDT+LIFNR · many-to-one · applied · variants ecc. Note: Supplier lines only; other lines leave LIFNR empty. Sources: `sap_help_spend_extractors`.
- ACDOCA.RCLNT+RBUKRS+RACCT -> SKB1.MANDT+BUKRS+SAKNR · many-to-one · applied · role gl_account · variants s4hana. Sources: `sap_help_s4_finance`.
- ACDOCA.RCLNT+RBUKRS -> T001.MANDT+BUKRS · many-to-one · applied · variants s4hana. Sources: `sap_help_s4_finance`.
- ACDOCA.RCLNT+KUNNR -> KNA1.MANDT+KUNNR · many-to-one · applied · variants s4hana. Note: Customer lines only; other lines leave KUNNR empty. Sources: `sap_help_s4_finance`.
- ACDOCA.RCLNT+LIFNR -> LFA1.MANDT+LIFNR · many-to-one · applied · variants s4hana. Note: Supplier lines only; other lines leave LIFNR empty. Sources: `sap_help_s4_finance`.
- ACDOCA.RCLNT+KOKRS+RCNTR -> CSKS.MANDT+KOKRS+KOSTL · many-to-one · applied · role cost_center · the target row valid on the source's BUDAT (DATAB to DATBI) · variants s4hana. Note: The cost center row whose validity period (DATAB to DATBI) holds the line's posting date BUDAT. Lines without a cost center leave RCNTR empty. Dates compare as text in SAP's YYYYMMDD form; both sides must have the same type. Sources: `sap_help_s4_finance`, `sap_help_co`.
- ACDOCA.RCLNT+PRCTR+KOKRS -> CEPC.MANDT+PRCTR+KOKRS · many-to-one · applied · role profit_center · the target row valid on the source's BUDAT (DATAB to DATBI) · variants s4hana. Note: The profit center row whose validity period (DATAB to DATBI) holds the line's posting date BUDAT. Lines without a profit center leave PRCTR empty. Sources: `sap_help_s4_finance`, `sap_help_co`.
- BSID.MANDT+KUNNR -> KNA1.MANDT+KUNNR · many-to-one · applied · variants ecc. Sources: `sap_help_bw_ar_items`.
- BSID.MANDT+BUKRS+BELNR+GJAHR -> BKPF.MANDT+BUKRS+BELNR+GJAHR · many-to-one · applied · variants ecc. Sources: `sap_help_fi_gl`.
- BSAD.MANDT+KUNNR -> KNA1.MANDT+KUNNR · many-to-one · applied · variants ecc. Sources: `sap_help_bw_ar_items`.
- BSAD.MANDT+BUKRS+BELNR+GJAHR -> BKPF.MANDT+BUKRS+BELNR+GJAHR · many-to-one · applied · variants ecc. Sources: `sap_help_fi_gl`.
- BSIK.MANDT+LIFNR -> LFA1.MANDT+LIFNR · many-to-one · applied · variants ecc. Sources: `sap_help_bw_ap_items`.
- BSIK.MANDT+BUKRS+BELNR+GJAHR -> BKPF.MANDT+BUKRS+BELNR+GJAHR · many-to-one · applied · variants ecc. Sources: `sap_help_fi_gl`.
- BSAK.MANDT+LIFNR -> LFA1.MANDT+LIFNR · many-to-one · applied · variants ecc. Sources: `sap_help_bw_ap_items`.
- BSAK.MANDT+BUKRS+BELNR+GJAHR -> BKPF.MANDT+BUKRS+BELNR+GJAHR · many-to-one · applied · variants ecc. Sources: `sap_help_fi_gl`.
- CSKS.MANDT+KOKRS -> TKA01.MANDT+KOKRS · many-to-one · applied. Sources: `sap_help_co`.
- CSKS.MANDT+BUKRS -> T001.MANDT+BUKRS · many-to-one · applied. Sources: `sap_help_co`.
- CEPC.MANDT+KOKRS -> TKA01.MANDT+KOKRS · many-to-one · applied. Sources: `sap_help_co`.
- BSEG.MANDT+LIFNR+BUKRS -> LFB1.MANDT+LIFNR+BUKRS · many-to-one · applied · role supplier_company_code · variants ecc. Note: Supplier lines only; other lines leave LIFNR empty. Sources: `sap_help_fi_gl`.
- ACDOCA.RCLNT+LIFNR+RBUKRS -> LFB1.MANDT+LIFNR+BUKRS · many-to-one · applied · role supplier_company_code · variants s4hana. Note: Supplier lines only; other lines leave LIFNR empty. Sources: `sap_help_s4_finance`.
- BSIK.MANDT+LIFNR+BUKRS -> LFB1.MANDT+LIFNR+BUKRS · many-to-one · applied · variants ecc. Sources: `sap_help_bw_ap_items`.
- BSAK.MANDT+LIFNR+BUKRS -> LFB1.MANDT+LIFNR+BUKRS · many-to-one · applied · variants ecc. Sources: `sap_help_bw_ap_items`.
- BSID.MANDT+BUKRS+BELNR+GJAHR+BUZEI -> BSEG.MANDT+BUKRS+BELNR+GJAHR+BUZEI · one-to-one · applied · role journal_line · variants ecc. Sources: `sap_help_fi_gl`.
- BSAD.MANDT+BUKRS+BELNR+GJAHR+BUZEI -> BSEG.MANDT+BUKRS+BELNR+GJAHR+BUZEI · one-to-one · applied · role journal_line · variants ecc. Sources: `sap_help_fi_gl`.
- BSIK.MANDT+BUKRS+BELNR+GJAHR+BUZEI -> BSEG.MANDT+BUKRS+BELNR+GJAHR+BUZEI · one-to-one · applied · role journal_line · variants ecc. Sources: `sap_help_fi_gl`.
- BSAK.MANDT+BUKRS+BELNR+GJAHR+BUZEI -> BSEG.MANDT+BUKRS+BELNR+GJAHR+BUZEI · one-to-one · applied · role journal_line · variants ecc. Sources: `sap_help_fi_gl`.
- KNB1.MANDT+KUNNR -> KNA1.MANDT+KUNNR · many-to-one · applied. Sources: `sap_help_customer_tables`.
- KNB1.MANDT+BUKRS -> T001.MANDT+BUKRS · many-to-one · applied. Sources: `sap_help_fi_gl`.
- KNB1.MANDT+BUKRS+AKONT -> SKB1.MANDT+BUKRS+SAKNR · many-to-one · applied · role reconciliation_account. Sources: `sap_help_fi_gl`.
- BSEG.MANDT+KUNNR+BUKRS -> KNB1.MANDT+KUNNR+BUKRS · many-to-one · applied · role customer_company_code · variants ecc. Note: Customer lines only; other lines leave KUNNR empty. Sources: `sap_help_fi_gl`.
- ACDOCA.RCLNT+KUNNR+RBUKRS -> KNB1.MANDT+KUNNR+BUKRS · many-to-one · applied · role customer_company_code · variants s4hana. Note: Customer lines only; other lines leave KUNNR empty. Sources: `sap_help_s4_finance`.
- BSID.MANDT+KUNNR+BUKRS -> KNB1.MANDT+KUNNR+BUKRS · many-to-one · applied · variants ecc. Sources: `sap_help_bw_ar_items`.
- BSAD.MANDT+KUNNR+BUKRS -> KNB1.MANDT+KUNNR+BUKRS · many-to-one · applied · variants ecc. Sources: `sap_help_bw_ar_items`.
- VBRK.MANDT+KUNRG+BUKRS -> KNB1.MANDT+KUNNR+BUKRS · many-to-one · applied · role payer_company_code. Note: The receivable of a billing document is posted to the payer in the billing document's company code. Sources: `sap_help_bw_billing_header`.

### Traps (6)

- **Open items are copies of journal lines** (`open_items_twice`). BSID, BSAD, BSIK and BSAK hold copies of customer and supplier lines of BSEG, split by open and cleared. Adding them to BSEG (or ACDOCA) counts the same posting twice, and open plus cleared together are all items: use one source per question. An item moves from the open to the cleared table when it is cleared, so a delta load on one table alone sees it disappear. Sources: `sap_help_fi_gl`, `sap_help_bseg_index_tables`.
- **Cost and profit centers have validity periods** (`time_dependent`). CSKS and CEPC have DATBI (valid to) in the key: one cost center number has a row per period. Joining a journal line on the number alone multiplies it by the number of periods; pick the period in which the posting date falls. The pack applies these links as relationships of kind valid_on: the cost or profit center row whose DATAB..DATBI holds the posting date (round n25; before, they were only listed). Sources: `sap_help_co`.
- **An account number needs its chart of accounts** (`chart_of_accounts`). SAKNR is unique only within a chart of accounts (KTOPL), and SKB1 and journal lines carry no KTOPL: it comes from the company code, T001.KTOPL. Join SKA1 (for the account's name) through T001, not on SAKNR alone. Sources: `sap_help_fi_gl`.
- **Debit and credit** (`signs`). BSEG and the open-item tables store amounts without a sign and say debit or credit in SHKZG; ACDOCA stores signed amounts. A sum over ECC lines without SHKZG adds credits as debits. Sources: `sap_help_fi_gl`, `sap_help_s4_finance`, `sap_help_bw_gl_items`.
- **Special G/L transactions in the open items** (`special_gl`). UMSKZ marks down payments, guarantees and other special G/L transactions in the open-item tables. A receivables total usually leaves them out or shows them apart. Sources: `sap_help_fi_gl`.
- **Customer and supplier data per company code** (`company_code_master`). KNB1 (customers) and LFB1 (suppliers) hold one row per company code: the reconciliation account, payment terms and dunning data differ by company. Join open items and journal lines to them on the customer or supplier and the company code together. Sources: `sap_help_fi_gl`, `sap_help_customer_tables`.

## SAP accounting document

The link from billing to accounting, in ECC (BKPF/BSEG) and S/4HANA (BKPF/ACDOCA).

### Tables (3)

- **BKPF**: Accounting document, header. Level: header. Key: MANDT+BUKRS+BELNR+GJAHR. Sources: `sap_help_fi`.
  Note: BELNR is unique only within company code and fiscal year: all three are needed, with MANDT.
- **BSEG**: Accounting document, line items. Level: item. Key: MANDT+BUKRS+BELNR+GJAHR+BUZEI. Amounts: WRBTR (item level, currency BKPF.WAERS); DMBTR (item level, currency company code currency (T001.WAERS)). Variants: ecc. Sources: `sap_help_fi`.
  Note: Amounts are unsigned; SHKZG says debit or credit.
- **ACDOCA**: Universal journal, line items. Level: item. Key: RCLNT+RLDNR+RBUKRS+GJAHR+BELNR+DOCLN. Amounts: WSL (item level, currency RWCUR); HSL (item level, currency RHCUR). Variants: s4hana. Sources: `sap_help_s4_finance`.
  Note: The client column of ACDOCA is RCLNT, not MANDT, and the ledger RLDNR is part of the key: one posting has a line per ledger. Amounts are signed. Filter on one ledger (RLDNR) before summing, or each posting counts once per ledger.

### Relationships (4)

- BSEG.MANDT+BUKRS+BELNR+GJAHR -> BKPF.MANDT+BUKRS+BELNR+GJAHR · many-to-one · applied · variants ecc. Sources: `sap_help_fi`.
- ACDOCA.RCLNT+RBUKRS+BELNR+GJAHR -> BKPF.MANDT+BUKRS+BELNR+GJAHR · many-to-one · applied · variants s4hana. Sources: `sap_help_s4_finance`.
- VBRK.MANDT+BUKRS+BELNR+GJAHR -> BKPF.MANDT+BUKRS+BELNR+GJAHR · one-to-one · applied · role accounting_document. Note: Set once the billing document has been posted to accounting; empty before that. Sources: `sap_help_fi`.
- BKPF.MANDT+BUKRS -> T001.MANDT+BUKRS · many-to-one · applied. Sources: `sap_help_fi`.

### Traps (2)

- **One line per ledger in ACDOCA** (`ledger`). ACDOCA carries the ledger in its key; a company with a leading and a parallel ledger has each posting twice. Pick a ledger before summing. Sources: `sap_help_s4_finance`.
- **The client column is not always called MANDT** (`client_name`). ACDOCA names its client column RCLNT and its company code RBUKRS. The pack maps them to MANDT and BUKRS of BKPF explicitly. Sources: `sap_help_s4_finance`.

## SAP pricing

The condition lines of sales, billing and purchasing documents (KONV in ECC, PRCD_ELEMENTS in S/4HANA) and the condition records behind them.

### Tables (5)

- **KONV**: Document conditions (pricing lines of a document). Level: item. Key: MANDT+KNUMV+KPOSN+STUNR+ZAEHK. Amounts: KWERT (item level, currency WAERS). Variants: ecc. Sources: `sap_help_konv_cluster`.
  Note: One row per condition (price, discount, surcharge, tax, subtotal) per item of a document; KPOSN 000000 holds conditions of the whole document. The document finds its conditions through its own KNUMV column, not through its document number.
- **PRCD_ELEMENTS**: Document conditions (pricing lines of a document), S/4HANA. Level: item. Key: MANDT+KNUMV+KPOSN+STUNR+ZAEHK. Amounts: KWERT (item level, currency WAERS). Variants: s4hana. Sources: `sap_help_pricing`, `sap_learning_s4_sales`, `sap_help_s4_simplification`.
  Note: Takes KONV's place in S/4HANA with the same key.
- **KONH**: Condition record, header. Level: header. Key: MANDT+KNUMH. Sources: `sap_help_condition_idoc`.
  Note: Validity (DATAB, DATBI) and the condition type of a price or discount record.
- **KONP**: Condition record, items (rates). Level: item. Key: MANDT+KNUMH+KOPOS. Sources: `sap_help_pricing`, `sap_help_condition_idoc`.
  Note: KBETR is a rate, not an amount: a price per KPEIN units of KMEIN, or a percentage, as KONWA and KRECH say.
- **T685**: Condition types. Level: organization. Key: MANDT+KVEWE+KAPPL+KSCHL. Sources: `sap_help_pricing`.
  Note: The key carries usage (KVEWE) and application (KAPPL): pricing in sales is usage A, application V; purchasing is application M. Document conditions carry only KSCHL, so the link is listed, not applied.

### Relationships (11)

- KONP.MANDT+KNUMH -> KONH.MANDT+KNUMH · many-to-one · applied. Sources: `sap_help_condition_idoc`.
- KONV.MANDT+KNUMH -> KONH.MANDT+KNUMH · many-to-one · applied · role condition_record · variants ecc. Note: Manual conditions, subtotals and conditions without a record leave KNUMH empty. Sources: `sap_help_pricing`.
- PRCD_ELEMENTS.MANDT+KNUMH -> KONH.MANDT+KNUMH · many-to-one · applied · role condition_record · variants s4hana. Note: Manual conditions, subtotals and conditions without a record leave KNUMH empty. Sources: `sap_help_pricing`.
- KONV.MANDT+KNUMV -> VBAK.MANDT+KNUMV · many-to-one · listed, not applied · role sales_document · on a unique key of the target, not its primary key · variants ecc. Condition: Only conditions of sales documents find a row there (billing and purchasing documents have their own KNUMV). For an item's conditions add KPOSN = VBAP.POSNR. Listed, not applied: conditions of other documents share the table, so an applied link would show orphans by design. A filter on the application cannot tell them apart: sales and billing conditions both have KAPPL 'V'. Sources: `sap_help_pricing`.
- KONV.MANDT+KNUMV -> VBRK.MANDT+KNUMV · many-to-one · listed, not applied · role billing_document · on a unique key of the target, not its primary key · variants ecc. Condition: Only billing conditions find a row. Listed, not applied: conditions of other documents share the table, so an applied link would show orphans by design. A filter on the application cannot tell them apart: sales and billing conditions both have KAPPL 'V'. Sources: `sap_help_pricing`.
- KONV.MANDT+KNUMV -> EKKO.MANDT+KNUMV · many-to-one · applied · role purchasing_document · on a unique key of the target, not its primary key · only where source KAPPL in M · variants ecc. Note: Conditions of purchasing (application KAPPL 'M'); sales and billing conditions share the table. Sources: `sap_help_pricing`.
- PRCD_ELEMENTS.MANDT+KNUMV -> VBAK.MANDT+KNUMV · many-to-one · listed, not applied · role sales_document · on a unique key of the target, not its primary key · variants s4hana. Condition: Only conditions of sales documents find a row there. For an item's conditions add KPOSN = VBAP.POSNR. Listed, not applied: conditions of other documents share the table, so an applied link would show orphans by design. A filter on the application cannot tell them apart: sales and billing conditions both have KAPPL 'V'. Sources: `sap_help_pricing`, `sap_learning_s4_sales`.
- PRCD_ELEMENTS.MANDT+KNUMV -> VBRK.MANDT+KNUMV · many-to-one · listed, not applied · role billing_document · on a unique key of the target, not its primary key · variants s4hana. Condition: Only billing conditions find a row. Listed, not applied: conditions of other documents share the table, so an applied link would show orphans by design. A filter on the application cannot tell them apart: sales and billing conditions both have KAPPL 'V'. Sources: `sap_help_pricing`, `sap_learning_s4_sales`.
- PRCD_ELEMENTS.MANDT+KNUMV -> EKKO.MANDT+KNUMV · many-to-one · applied · role purchasing_document · on a unique key of the target, not its primary key · only where source KAPPL in M · variants s4hana. Note: Conditions of purchasing (application KAPPL 'M'); sales and billing conditions share the table. Sources: `sap_help_pricing`, `sap_learning_s4_sales`.
- KONV.MANDT+KAPPL+KSCHL -> T685.MANDT+KAPPL+KSCHL · many-to-one · applied · role condition_type · only where target KVEWE in A · variants ecc. Note: Condition types of pricing (usage KVEWE 'A'), for the condition's own application KAPPL. Sources: `sap_help_pricing`.
- PRCD_ELEMENTS.MANDT+KAPPL+KSCHL -> T685.MANDT+KAPPL+KSCHL · many-to-one · applied · role condition_type · only where target KVEWE in A · variants s4hana. Note: Condition types of pricing (usage KVEWE 'A'), for the condition's own application KAPPL. Sources: `sap_help_pricing`.

### Traps (5)

- **Documents find their conditions through KNUMV** (`knumv`). VBAK, VBRK and EKKO carry a condition number KNUMV; their conditions are the KONV (ECC) or PRCD_ELEMENTS (S/4HANA) rows with that KNUMV, and an item's are those with KPOSN equal to the item number. Joining on the document number VBELN or EBELN finds nothing. Sources: `sap_help_pricing`.
- **Summing all condition values is not the net value** (`condition_sum`). A document's conditions include prices, discounts, surcharges, taxes, subtotals and statistical conditions. Adding every KWERT counts subtotals and statistical lines on top of the lines they summarise. Pick condition types (KSCHL), leave out inactive (KINAK) and statistical (KSTAT) lines, and remember that header conditions (KPOSN 000000) are also distributed to the items. Sources: `sap_help_pricing`.
- **KBETR is a rate, KWERT a value** (`rate_vs_value`). KBETR is a price per pricing unit or a percentage (the calculation type KRECH says which), stored in its own scale; KWERT is the resulting amount in the document currency. Summing KBETR adds rates of different kinds. Sources: `sap_help_pricing`.
- **KONV in ECC, PRCD_ELEMENTS in S/4HANA** (`pricing_variant`). S/4HANA keeps document conditions in PRCD_ELEMENTS with the same key. A pipeline that extracts KONV from an S/4HANA system may get no rows; extract the table the variant has. Sources: `sap_help_pricing`, `sap_learning_s4_sales`, `sap_help_s4_simplification`.
- **Condition records are valid for a period** (`condition_validity`). A condition record (KONH) has a validity period; the record a document used is the one in its KNUMH, not the one valid today. Sources: `sap_help_pricing`.

## Sources

- `sap_help_bseg_index_tables`: SAP Help Portal: SAP support content, How SAP has addressed the performance issues with cluster table BSEG?. SAP. https://help.sap.com/docs/SUPPORT_CONTENT/abaphowto/3353523831.html Opened. Read 1 January 2027. Calls BSID, BSAD, BSIK and BSAK secondary index tables of BSEG: customers open and cleared items, vendors open and cleared items. States no key, and does not describe how an item moves between them.
- `sap_help_bw_ap_items`: SAP Help Portal: BI Content, Accounts Payable: Line Items (fields of origin). SAP. https://help.sap.com/docs/BI_CONTENT_757/a8bf810ad0e94bb4a6527e93881dab18/53c88953d7363d58e10000000a174cb4.html Opened. Read 1 January 2027. Says the line items are read from BSIK (open items) and BSAK (cleared items), and names the company code, the account number of the vendor, the accounting document number, its year and its line among their fields. States no key.
- `sap_help_bw_ar_items`: SAP Help Portal: BI Content, Accounts Receivable: Line Items (fields of origin). SAP. https://help.sap.com/docs/BI_CONTENT_757/a8bf810ad0e94bb4a6527e93881dab18/2fea8953d7363d58e10000000a174cb4.html Opened. Read 1 January 2027. Says the line items are read from BSID (open items) and BSAD (cleared items), and names the company code, the customer number, the accounting document number, its year and its line among their fields. States no key.
- `sap_help_bw_billing_header`: SAP Help Portal: BI Content, Extraction SD Sales: Billing Document - Header Data (fields of origin). SAP. https://help.sap.com/docs/BI_CONTENT_757/05535c1b453c4901acc0e53ca0191744/188595d918904438993b95484269d4a2.html Opened. Read 1 January 2027. Names VBRK-KUNAG as the sold-to party, VBRK-KUNRG as the payer, and VBRK-VKORG and VBRK-BUKRS as the sales organization and company code of a billing document. States no key.
- `sap_help_bw_gl_items`: SAP Help Portal: BI Content, General Ledger: Direct Line Items (fields of origin). SAP. https://help.sap.com/docs/BI_CONTENT_757/a8bf810ad0e94bb4a6527e93881dab18/67ad8953b97a3d58e10000000a174cb4.html Opened. Read 1 January 2027. Builds the debit amount, the credit amount and the signed amount of a line each from BSEG-SHKZG together with BSEG-DMBTR. Says nothing of ACDOCA.
- `sap_help_bw_knb1`: SAP Help Portal: SAP ERP 6.0, Customer Number Compounded with Company Code (fields of origin). SAP. https://help.sap.com/docs/SAP_ERP/72b431fb78a649da9c8b46951e64fb88/d1c33d51f7d5246ee10000000a445394.html Opened. Read 1 January 2027. Marks KNB1-KUNNR and KNB1-BUKRS as key and names KNB1-AKONT as the reconciliation account in the general ledger.
- `sap_help_co`: SAP Help Portal: SAP ERP Controlling, controlling area, cost center and profit center master data (validity periods). SAP. https://help.sap.com/docs/SAP_ERP Not opened; cited from public knowledge and unverified. Not one page but the product documentation as a whole. On 1 January 2027 the claims that still cite this entry were looked for on help.sap.com and no page that states them was found; they stand as cited from public knowledge of the documentation, to be re-checked.
- `sap_help_condition_idoc`: SAP Help Portal: SAP ERP 6.0, conditions, Inbound Processing. SAP. https://help.sap.com/docs/SAP_ERP/04ed152d92884a6da49c778a13aecb21/a78dc95360267214e10000000a174cb4.html Opened. Read 1 January 2027. Says the key of KONH is the client and the condition record number (KNUMH), and the key of KONP is the client, the condition record number and a current number; it does not print the column name of that number.
- `sap_help_customer_tables`: SAP Help Portal: SAP support content, Sales and Distribution, Customer master data (the main tables and their keys). SAP. https://help.sap.com/docs/SUPPORT_CONTENT/sd/3362915401.html Opened. Read 1 January 2027. Lists the main customer master tables with their key: KNA1 by KUNNR (general data), KNB1 by KUNNR and BUKRS (company code), KNVV by KUNNR, sales organization, VTWEG and SPART (sales area), KNVK by PARNR (contact person). The page prints the sales organization column of KNVV as VKOGRG.
- `sap_help_fi`: SAP Help Portal: SAP ERP Financial Accounting, accounting document header and line items. SAP. https://help.sap.com/docs/SAP_ERP Not opened; cited from public knowledge and unverified. help.sap.com could not be reached from the session that wrote this pack (network policy).
- `sap_help_fi_gl`: SAP Help Portal: SAP ERP Financial Accounting, general ledger accounts (chart of accounts and company code segments), customer and vendor open items. SAP. https://help.sap.com/docs/SAP_ERP Not opened; cited from public knowledge and unverified. Not one page but the product documentation as a whole. On 1 January 2027 the claims that still cite this entry were looked for on help.sap.com and no page that states them was found; they stand as cited from public knowledge of the documentation, to be re-checked.
- `sap_help_konv_cluster`: SAP Help Portal: SAP HANA Smart Data Integration, SQL Pushdown for Pooled and Cluster Tables. SAP. https://help.sap.com/docs/HANA_SMART_DATA_INTEGRATION/7952ef28a6914997abc01745fef1b607/1cb1397441444ee790f417fe4caae787.html Opened. Read 1 January 2027. Says the cluster table KONV has the keys MANDT, KNUMV, KPOSN, STUNR and ZAEHK, and sits in the table cluster KOCLU.
- `sap_help_pricing`: SAP Help Portal: SAP ERP Sales and Distribution / Materials Management, pricing and the condition technique (condition types, condition records, document conditions). SAP. https://help.sap.com/docs/SAP_ERP Not opened; cited from public knowledge and unverified. Not one page but the product documentation as a whole. On 1 January 2027 the claims that still cite this entry were looked for on help.sap.com and no page that states them was found; they stand as cited from public knowledge of the documentation, to be re-checked.
- `sap_help_s4_finance`: SAP Help Portal: SAP S/4HANA Finance, the universal journal (ACDOCA) as the line-item table of accounting. SAP. https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE Not opened; cited from public knowledge and unverified. Not fetched in the writing session (network policy).
- `sap_help_s4_simplification`: SAP Help Portal: Simplification List for SAP S/4HANA 2023 Feature Pack Stack 3 (PDF). SAP. https://help.sap.com/doc/c34b5ef72430484cb4d8895d5edd12af/2023/en-US/SIMPL_OP2023.pdf Opened. Read 1 January 2027. Says for SAP S/4HANA: the status tables VBUK and VBUP are eliminated and their fields moved to VBAK and VBAP for sales documents, LIKP and LIPS for deliveries and VBRK for billing documents; the data element of the document category changed from one character to four; the document flow table VBFA was simplified and its content changes incompatibly; KONV is replaced as the stored table by PRCD_ELEMENTS and its content migrated; BSID, BSAD, BSIK, BSAK, BSIS and BSAS are removed and replaced by compatibility views of the same name that can be read but not written. States no key of any of these tables.
- `sap_help_spend_extractors`: SAP Help Portal: SAP Spend Control Tower, SAP ERP Central Core (SAP ECC) Extractor Program Reference. SAP. https://help.sap.com/docs/SPENDCT/2e1595bda0f14a6a82c519269e180e83/ea7429f4d67646658fa5af397f9fa5c2.html Opened. Read 1 January 2027. Names BSEG-LIFNR as the supplier of an accounting document line, and BKPF-BUKRS, BKPF-BELNR and BKPF-GJAHR as the company code, document number and fiscal year of an accounting document. States no key.
- `sap_learning_s4_sales`: SAP Learning: Exploring functions and innovations in SAP S/4HANA Sales, lesson 'Identifying data model simplifications in SAP S/4HANA' (document conditions moved from KONV to PRCD_ELEMENTS). SAP. https://learning.sap.com/learning-journeys/exploring-functions-and-innovations-in-sap-s-4hana-sales/identifying-data-model-simplifications-in-sap-s-4hana_fd1c3867-7016-40f1-9e98-3d44a5e81f25 Not opened; cited from public knowledge and unverified. Found in a web search on 28 October 2026; the search summary named a pricing change on this page. The page itself could not be fetched (network policy).
