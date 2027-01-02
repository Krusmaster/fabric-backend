# SAP: business partner

Generated from `fabric_backend/packs/sap/` (pack `sap`, version 0.2.0) by `python -m fabric_backend.skill_reference --write`. Do not edit by hand; change the pack and regenerate.

**Status: proposed.** The pack is written from public documentation and has not been reviewed by its maintainer. Sources opened when the pack was written: 2 of the 5 cited in this file. Links counted on a real system: 0 of 15. No link here has been counted against a real customer system. Every key and link below is a candidate from public documentation, not a fact about your data: count it on your rows before relying on it.

Variants: `ecc`: SAP ERP 6.0 (ECC). Not verified per enhancement package. `s4hana`: SAP S/4HANA (on-premise and private cloud). Not verified per release.

Each link reads `source.columns -> target.columns`. "applied" means the pack joins it for every row; "listed, not applied" means it holds only under its condition.

## Contents

- SAP business partner: tables, relationships, traps
- Sources

## SAP business partner

The partner, its roles, addresses and relationships, and the link from partner to customer and supplier (customer/vendor integration).

### Tables (9)

- **BUT000**: Business partner, general data. Level: master. Key: CLIENT+PARTNER. Also unique: CLIENT+PARTNER_GUID. Personal data: NAME_FIRST (name), NAME_LAST (name), BIRTHDT (birth date). Sources: `sap_help_bp`.
  Note: The client column is CLIENT, not MANDT. PARTNER_GUID is a second unique identifier, the one the link tables use. TYPE says person, organization or group.
- **BUT100**: Business partner roles. Level: master. Key: CLIENT+PARTNER+RLTYP+DFVAL. Sources: `sap_help_bp`.
  Note: One row per role a partner has (customer, supplier, contact and others): a partner with three roles has three rows.
- **BUT020**: Business partner addresses. Level: master. Key: CLIENT+PARTNER+ADDRNUMBER. Sources: `sap_help_bp`.
  Note: A partner can have several addresses; the address itself is kept in the central address tables under ADDRNUMBER.
- **BUT050**: Relationships between business partners. Level: master. Key: CLIENT+RELNR+PARTNER1+PARTNER2+DATE_TO. Sources: `sap_help_bp`.
  Note: Time-dependent: DATE_TO is in the key. RELTYP says the kind (contact person of, belongs to and so on), and the direction matters.
- **CVI_CUST_LINK**: Link between business partner and customer. Level: master. Key: CLIENT+PARTNER_GUID. Sources: `sap_help_cvi`, `sap_help_cvi_link_tables`.
  Note: One row per partner that is a customer. The partner is named by its GUID, not its number.
- **CVI_VEND_LINK**: Link between business partner and supplier. Level: master. Key: CLIENT+PARTNER_GUID. Sources: `sap_help_cvi`, `sap_help_cvi_link_tables`.
  Note: One row per partner that is a supplier. The partner is named by its GUID, not its number.
- **ADRC**: Addresses (central address management). Level: master. Key: CLIENT+ADDRNUMBER+DATE_FROM+NATION. Personal data: NAME1 (name), NAME2 (name), NAME3 (name), NAME4 (name), STREET (address), HOUSE_NUM1 (address), POST_CODE1 (address), CITY1 (address), TEL_NUMBER (telephone). Sources: `sap_help_address`.
  Note: Shared by customers, suppliers, company codes, business partners and document partners, through an address number. The key also has the start of validity (DATE_FROM) and the version (NATION: blank for the standard version, other values for the same address in another script, such as Latin and Kanji).
- **ADR2**: Telephone numbers of addresses. Level: master. Key: CLIENT+ADDRNUMBER+PERSNUMBER+DATE_FROM+CONSNUMBER. Personal data: TEL_NUMBER (telephone), TEL_EXTENS (telephone), TELNR_LONG (telephone), TELNR_CALL (telephone). Sources: `sap_help_address`.
  Note: Several numbers per address (CONSNUMBER counts them), per person of an organization's address (PERSNUMBER, blank for the address itself). FLGDEFAULT marks the standard number; R3_USER says whether a number is a mobile number.
- **ADR6**: E-mail addresses of addresses. Level: master. Key: CLIENT+ADDRNUMBER+PERSNUMBER+DATE_FROM+CONSNUMBER. Personal data: SMTP_ADDR (e-mail), SMTP_SRCH (e-mail). Sources: `sap_help_address`.
  Note: Several e-mail addresses per address and person, like ADR2. FLGDEFAULT marks the standard one.

### Relationships (15)

- BUT100.CLIENT+PARTNER -> BUT000.CLIENT+PARTNER · many-to-one · applied. Sources: `sap_help_bp`.
- BUT020.CLIENT+PARTNER -> BUT000.CLIENT+PARTNER · many-to-one · applied. Sources: `sap_help_bp`.
- BUT050.CLIENT+PARTNER1 -> BUT000.CLIENT+PARTNER · many-to-one · applied · role partner_1. Sources: `sap_help_bp`.
- BUT050.CLIENT+PARTNER2 -> BUT000.CLIENT+PARTNER · many-to-one · applied · role partner_2. Sources: `sap_help_bp`.
- CVI_CUST_LINK.CLIENT+CUSTOMER -> KNA1.MANDT+KUNNR · one-to-one · applied · role customer. Sources: `sap_help_cvi`.
- CVI_VEND_LINK.CLIENT+VENDOR -> LFA1.MANDT+LIFNR · one-to-one · applied · role supplier. Sources: `sap_help_cvi`.
- CVI_CUST_LINK.CLIENT+PARTNER_GUID -> BUT000.CLIENT+PARTNER_GUID · one-to-one · applied · role business_partner · on a unique key of the target, not its primary key. Note: Join on the GUID, never on PARTNER = CUSTOMER; both sides must carry the GUID in the same form. Sources: `sap_help_cvi`.
- CVI_VEND_LINK.CLIENT+PARTNER_GUID -> BUT000.CLIENT+PARTNER_GUID · one-to-one · applied · role business_partner · on a unique key of the target, not its primary key. Note: Join on the GUID, never on PARTNER = VENDOR; both sides must carry the GUID in the same form. Sources: `sap_help_cvi`.
- BUT020.CLIENT+ADDRNUMBER -> ADRC.CLIENT+ADDRNUMBER · many-to-one · applied · role address · the target row valid on the date of the query (DATE_FROM to DATE_TO) · only where target NATION is blank. Note: The standard version (NATION blank, however the tool wrote it) of the address row valid on the date of the call (DATE_FROM to DATE_TO). A report for another date needs that date instead. Sources: `sap_help_address`.
- KNA1.MANDT+ADRNR -> ADRC.CLIENT+ADDRNUMBER · many-to-one · applied · role address · the target row valid on the date of the query (DATE_FROM to DATE_TO) · only where target NATION is blank · a blank or all-zero value means no reference. Note: The standard version (NATION blank, however the tool wrote it) of the address row valid on the date of the call (DATE_FROM to DATE_TO). A report for another date needs that date instead. Sources: `sap_help_address`.
- LFA1.MANDT+ADRNR -> ADRC.CLIENT+ADDRNUMBER · many-to-one · applied · role address · the target row valid on the date of the query (DATE_FROM to DATE_TO) · only where target NATION is blank · a blank or all-zero value means no reference. Note: The standard version (NATION blank, however the tool wrote it) of the address row valid on the date of the call (DATE_FROM to DATE_TO). A report for another date needs that date instead. Sources: `sap_help_address`.
- T001.MANDT+ADRNR -> ADRC.CLIENT+ADDRNUMBER · many-to-one · applied · role address · the target row valid on the date of the query (DATE_FROM to DATE_TO) · only where target NATION is blank · a blank or all-zero value means no reference. Note: The standard version (NATION blank, however the tool wrote it) of the address row valid on the date of the call (DATE_FROM to DATE_TO). A report for another date needs that date instead. Sources: `sap_help_address`.
- VBPA.MANDT+ADRNR -> ADRC.CLIENT+ADDRNUMBER · many-to-one · applied · role document_address · the target row valid on the date of the query (DATE_FROM to DATE_TO) · only where target NATION is blank · a blank or all-zero value means no reference. Note: VBPA.ADRNR is set only when a document carries its own address for the partner (an address typed into the order); a blank ADRNR is no reference, and the partner's master address applies. The standard version (NATION blank, however the tool wrote it) of the address row valid on the date of the call (DATE_FROM to DATE_TO). A report for another date needs that date instead. Sources: `sap_help_address`.
- ADR2.CLIENT+ADDRNUMBER+DATE_FROM -> ADRC.CLIENT+ADDRNUMBER+DATE_FROM · many-to-one · applied · role address · only where target NATION is blank. Note: The address row of the communication's own validity (DATE_FROM is in both keys) in the standard version (NATION blank). An address has several numbers or e-mail addresses (CONSNUMBER), so ADRC joined to them repeats once per number: filter FLGDEFAULT for the standard one. Sources: `sap_help_address`.
- ADR6.CLIENT+ADDRNUMBER+DATE_FROM -> ADRC.CLIENT+ADDRNUMBER+DATE_FROM · many-to-one · applied · role address · only where target NATION is blank. Note: The address row of the communication's own validity (DATE_FROM is in both keys) in the standard version (NATION blank). An address has several numbers or e-mail addresses (CONSNUMBER), so ADRC joined to them repeats once per number: filter FLGDEFAULT for the standard one. Sources: `sap_help_address`.

### Traps (9)

- **The partner number is not the customer number** (`bp_number`). A business partner and the customer or supplier behind it can have different numbers, depending on how number ranges were set up. Join BUT000 to KNA1 or LFA1 through CVI_CUST_LINK or CVI_VEND_LINK, never on PARTNER = KUNNR. Sources: `sap_help_cvi_settings`, `sap_help_cvi_link_tables`.
- **The link tables use the partner's GUID** (`bp_guid`). CVI_CUST_LINK and CVI_VEND_LINK name the partner by PARTNER_GUID, a 16-byte identifier. Extraction tools may write it as binary, as 32 hex characters or as a dashed GUID; both sides of the join must come out in the same form. Sources: `sap_help_cvi`.
- **CLIENT, not MANDT** (`bp_client`). The business partner tables call the client column CLIENT. The pack pairs it with MANDT of KNA1 and LFA1 explicitly. Sources: `sap_help_bp`.
- **Roles multiply partners** (`bp_roles`). BUT100 has a row per role. Counting partners over a join with BUT100 counts a partner once per role; filter RLTYP to the role you mean. Sources: `sap_help_bp`.
- **Partner relationships have validity and direction** (`bp_relationships`). BUT050 carries DATE_TO in the key and two partners with a direction; pick the period, and read PARTNER1 and PARTNER2 by the relationship type. Sources: `sap_help_bp`.
- **An address has versions and periods** (`address_versions`). ADRC's key has the address number, the start of validity and the version (NATION). Joining customers or suppliers to ADRC on the number alone repeats them once per version and period: filter NATION to the standard version and pick the period valid on the date you report for. The pack applies these links that way, for the date of the call (round n28); a report for another date needs that date instead. Sources: `sap_help_address`.
- **A document can carry its own address** (`document_address`). VBPA.ADRNR is filled when an order or delivery has an address of its own for a partner, such as a one-time ship-to address. Where it is empty, the partner's master address (KNA1.ADRNR) applies. Reports of where goods were shipped need the document address first. Sources: `sap_help_address`.
- **Several numbers and e-mail addresses per address** (`communication_rows`). ADR2 and ADR6 hold one row per number or e-mail address of an address (CONSNUMBER), and per contact person of an organization (PERSNUMBER). A join with them multiplies the address; filter FLGDEFAULT for the standard number, and PERSNUMBER blank for the address itself. Sources: `sap_help_address`.
- **Names, addresses, numbers and e-mail are personal data** (`personal_data`). Customers and suppliers can be people, and ADRC, ADR2 and ADR6 hold their names, streets, telephone numbers and e-mail addresses. The pack names these columns, so sample_rows masks them and drafted queries and gold views leave them out, as for any column the privacy rules flag; show_personal_data=true shows them, and the user's own permissions apply either way. SAP's field names (SMTP_ADDR, TELF1, STRAS) say nothing to the general name rules. Sources: `sap_help_address`.

## Sources

- `sap_help_address`: SAP Help Portal: central address management (business address services): addresses, their versions and validity. SAP. https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE Not opened; cited from public knowledge and unverified. Not one page but the product documentation as a whole. On 1 January 2027 the claims that still cite this entry were looked for on help.sap.com and no page that states them was found; they stand as cited from public knowledge of the documentation, to be re-checked.
- `sap_help_bp`: SAP Help Portal: SAP Business Partner (general data, roles, addresses, relationships between partners). SAP. https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE Not opened; cited from public knowledge and unverified. Not one page but the product documentation as a whole. On 1 January 2027 the claims that still cite this entry were looked for on help.sap.com and no page that states them was found; they stand as cited from public knowledge of the documentation, to be re-checked.
- `sap_help_cvi`: SAP Help Portal: SAP S/4HANA, customer/vendor integration (CVI) between business partner, customer and supplier. SAP. https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE Not opened; cited from public knowledge and unverified. Not one page but the product documentation as a whole. On 1 January 2027 the claims that still cite this entry were looked for on help.sap.com and no page that states them was found; they stand as cited from public knowledge of the documentation, to be re-checked.
- `sap_help_cvi_link_tables`: SAP Help Portal: SAP ERP 6.0, Customer and Vendor Table Checks Prior to Conversion. SAP. https://help.sap.com/docs/SAP_ERP/39615c43587c4405aba2de8ebf33cd66/c6bb9067d3414407a0998a777c98786c.html Opened. Read 1 January 2027. Calls CVI_CUST_LINK the assignment between customer and business partner and CVI_VEND_LINK the assignment between vendor and business partner. Names no column and no key.
- `sap_help_cvi_settings`: SAP Help Portal: SAP ERP 6.0, Making Settings for Customer/Vendor Integration. SAP. https://help.sap.com/docs/SAP_ERP/70d5d8ad6147462e9cf317594d2f0f05/5c8189abfed6435b854f6e73cd53f2f4.html Opened. Read 1 January 2027. Says the business partner and the customer or vendor get identical numbers only when the Same Number indicator is set in the number assignment.
