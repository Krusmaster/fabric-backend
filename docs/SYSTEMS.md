# Systems: what Krusgraph knows about each source system

Written 27 December 2026 by round SYSDOC1; since 28 December 2026 (round SYSPAGE1) the table and the pages it links are written from one file per system, which is also the page on the website: [krusgraph.com/docs/systems](https://krusgraph.com/docs/systems).

Krusgraph reads tables once they are in Microsoft Fabric. It never connects to a source system itself, never holds a credential for one, and never moves rows. What differs from system to system is what Krusgraph already knows before it has seen your tables: a **knowledge pack** (the keys and links of a known system's tables, [PACKS.md](PACKS.md)), a **source card** (which objects the system has and which route brings them into Fabric, [INGEST-PLAN.md](INGEST-PLAN.md)), a **customer master** for the match across systems ([MULTI-SYSTEM-DEMO.md](MULTI-SYSTEM-DEMO.md)), or a **format** it can read. For any other system the general rules run on the names and the rows, and each key or link they propose carries its rule.

The list has only what is on `main` today. A pack or card is not a connector, and nothing here is a statement by any of these systems' vendors: Krusgraph is independent and is not affiliated with any of them.

## How to read the table

- **Way into Fabric** is the documented paths into Fabric, each with its source and read date on the system's page (L: read on Microsoft Learn; "not read" where no source was opened). I1 to I8 are the route rules of `sources/_routes.json` (I2 OneLake shortcut, I3 the vendor's own link to Fabric, I4 mirroring, I5 Copy job, I6 Dataflow Gen2, I7 a notebook or tool over the system's API, I8 a file export); the first that fits wins.
- **Keys** are the ones the pack, card or match names. Every key and link is still counted on your rows by `validate_plan`.
- **With other systems**: from any one system's checked plan, the API for GraphQL, the semantic model and report, the Fabric IQ ontology, views, notebooks, gold views, a pipeline, the data agent and a drift monitor. The column lists what each system adds with other systems.
- **Switch** is the operator setting a part sits behind (off by default; with it off every answer is as before). The source cards are read by `ingest_plan_draft`, which has a switch of its own, `KRUSGRAPH_INGEST_PLAN` ([INGEST-PLAN.md](INGEST-PLAN.md)): turn it on as well.
- Each system page has the same parts: the flow, the way into Fabric, the keys to expect, what Krusgraph knows, the traps, the data products, a first step, what is not read or not tried, and the sources.

For how several of them add up for one company, see [EXAMPLE-ONE-COMPANY.md](EXAMPLE-ONE-COMPANY.md) and
[EXAMPLE-SECOND-COMPANY.md](EXAMPLE-SECOND-COMPANY.md) (both synthetic).

## The systems

<!-- systems:start (written by tools/system_pages.py) -->

### Business systems

| System | Way into Fabric | Keys | With other systems | Switch |
|---|---|---|---|---|
| [Dynamics 365 Business Central](systems/BUSINESS-CENTRAL.md) | Its own mirroring (I3, preview); SQL Server mirroring on premises (I4); Dataflow Gen2 (I6) | the company + `No.`; the company + `Document Type` + `No.` for sales and purchase headers | Shared customer; Customer 360 and Quote to cash; products and suppliers | `KRUSGRAPH_CARD_MASTERS` (its orders in the match) |
| [Dolibarr](systems/DOLIBARR.md) | No connector in Fabric (L); Copy job from its MySQL, MariaDB or PostgreSQL database (I5); a notebook or tool over the API (I7) | `rowid` in every table; the number people know is `ref`, on third parties `code_client` | Shared customer; products (switches) | `KRUSGRAPH_SOURCE_CARDS3` (card and pack), `KRUSGRAPH_CARD_MASTERS` and `KRUSGRAPH_CONCEPT_MASTERS` (the match) |
| [Dynamics 365 Finance and Supply Chain](systems/FINANCE-SUPPLY-CHAIN.md) | Link to Microsoft Fabric through Dataverse (I3); Copy job with Dynamics AX (I5) | `CustTable`: `DataAreaId` + `AccountNum` | Shared customer (switch); products | `KRUSGRAPH_CARD_MASTERS` |
| [Fortnox](systems/FORTNOX.md) | No connector in Fabric (L); a notebook or tool over the API (I7); file export (I8) | `customers`: `CustomerNumber`; `invoices`: `DocumentNumber`; a voucher needs series + number + year | Shared customer; products; suppliers (switches) | `KRUSGRAPH_CARD_MASTERS` (the match), `KRUSGRAPH_FORTNOX_PAYMENTS` (the pack, suppliers and payments) |
| [Infor M3](systems/INFOR-M3.md) | No connector (L); the database underneath through SQL Server mirroring, ODBC or Db2; open mirroring | `OCUSMA`: `CONO` + `CUNO` | Shared customer; Customer 360 and Quote to cash (orders); products and suppliers | – |
| [Monitor ERP](systems/MONITOR.md) | No connector in Fabric (L); depends on the database engine; a notebook or tool over the API; file export (I8) | None known: inferred from the names and the rows | None by name; a customer table of your own (`KRUSGRAPH_OWN_MASTERS`) | None: no card, no pack |
| [Odoo](systems/ODOO.md) | No connector in Fabric (L); Copy job from its PostgreSQL database (I5); a notebook or tool over the API (I7) | `id` in every table; the number people know is `name` on orders and invoices, `ref` on contacts | Shared customer; products; payments tied to Stripe or Adyen (switches) | `KRUSGRAPH_SOURCE_CARDS3` (card and pack), `KRUSGRAPH_CARD_MASTERS` and `KRUSGRAPH_CONCEPT_MASTERS` (the match) |
| [Oracle E-Business Suite](systems/ORACLE-EBS.md) | Mirroring for Oracle; Copy job; Dataflow Gen2 (Oracle database) | `HZ_CUST_ACCOUNTS`: `CUST_ACCOUNT_ID`; the number people know is `ACCOUNT_NUMBER` | Shared customer; Customer 360 and Quote to cash (orders) | – |
| [Oracle NetSuite](systems/NETSUITE.md) | No connector in Fabric (L); a third party's tool for open mirroring (L); a tool you have (I7); file export (I8) | None on the card; `id` on each table, in the names third parties give | None by name; a customer table of your own (`KRUSGRAPH_OWN_MASTERS`) | `KRUSGRAPH_SOURCE_CARDS2` (the card) |
| [SAP S/4HANA or SAP ECC](systems/SAP.md) | Mirroring through SAP Datasphere (I4); Copy job with SAP Table or SAP HANA (I5); Dataflow Gen2 (SAP HANA, SAP BW) | `KNA1`: `MANDT` + `KUNNR`; `VBAK`: `MANDT` + `VBELN`; the pack has the rest | Shared customer; Customer 360 and Quote to cash; products and suppliers | – |
| [Spiris (formerly Visma eEkonomi)](systems/SPIRIS.md) | No connector in Fabric (L); a notebook or tool over the API (I7); SIE type 4 file or other export (I8) | `customers`, `customerinvoices`, `articles`: `Id`; people see `CustomerNumber`, `InvoiceNumber` and `Number` | Shared customer; products (switches) | `KRUSGRAPH_SOURCE_CARDS2` (the card), `KRUSGRAPH_CARD_MASTERS` (the match), `KRUSGRAPH_CONCEPT_MASTERS` (products) |
| [Visma Business](systems/VISMA-BUSINESS.md) | SQL Server of your own: mirroring (I4), Copy job (I5); file export (I8) | `Actor`: `CustNo`, for customers alone; `Ord`: `OrdNo`; `OrdLn`: `OrdNo` + `LnNo` | Shared customer, by name (switch) | `KRUSGRAPH_SOURCE_CARDS2` (the card), `KRUSGRAPH_CARD_MASTERS` (the match) |
| [Visma.net](systems/VISMA-NET.md) | No connector in Fabric (L); a notebook or tool over the API (I7); file export (I8) | `customer`: `number`; `customerdocument`: `documentType` + `referenceNumber`; `salesorder`: `orderType` + `orderNo` | Shared customer; products (switches) | `KRUSGRAPH_SOURCE_CARDS2` (the card), `KRUSGRAPH_CARD_MASTERS` (the match), `KRUSGRAPH_CONCEPT_MASTERS` (products) |

### CRM

| System | Way into Fabric | Keys | With other systems | Switch |
|---|---|---|---|---|
| [CAS genesisWorld](systems/CAS-GENESISWORLD.md) | No connector in Fabric (L); SQL Server mirroring or Copy job if its database is SQL Server (not read); file export (I8) | None read | None yet | `KRUSGRAPH_CAS_GENESISWORLD` |
| [Dataverse (Dynamics 365 Sales, Customer Service)](systems/DATAVERSE.md) | Link to Microsoft Fabric (I3); Copy job (I5); Dataflow Gen2; OneLake shortcut | `account`: `accountid`; the number people know is `accountnumber` | Shared customer; Customer 360 and Quote to cash; products | – |
| [HubSpot](systems/HUBSPOT.md) | No connector in Fabric (L); a notebook or tool over the API (I7); file export (I8) | `companies`: `hs_object_id`, HubSpot's own row id | Shared customer; products (switches) | `KRUSGRAPH_CARD_MASTERS` |
| [Pipedrive](systems/PIPEDRIVE.md) | No connector in Fabric (L); a notebook or tool over the API (I7); file export (I8) | `organizations`, `deals`, `deal_products`, `products`: `id`; the product number is `code` | Shared customer, by name; products (switches) | `KRUSGRAPH_SOURCE_CARDS2` (the card), `KRUSGRAPH_CARD_MASTERS` (the match), `KRUSGRAPH_CONCEPT_MASTERS` (products) |
| [Salesforce (and Younium beside it)](systems/SALESFORCE.md) | Copy job (I5); Dataflow Gen2 (I6); not on the mirroring list | `Account`: `Id`; the number people know is `AccountNumber` | Shared customer; Customer 360 and Quote to cash; products | – |
| [SuperOffice](systems/SUPEROFFICE.md) | No connector in Fabric (L); a notebook or tool over the API (I7); mirroring (I4) or Copy job (I5) for a SQL Server of your own; file export (I8) | API: `Contact`: `ContactId`, `Sale`: `SaleId`; database: `contact`: `contact_id`, `sale`: `sale_id` | Shared customer (switch) | `KRUSGRAPH_SOURCE_CARDS2` (the card), `KRUSGRAPH_CARD_MASTERS` (the match) |

### Service desks

| System | Way into Fabric | Keys | With other systems | Switch |
|---|---|---|---|---|
| [ServiceNow](systems/SERVICENOW.md) | Copy job or pipeline with the ServiceNow connector (I5); no Dataflow Gen2; not on the mirroring list | `sys_id`, not read in ServiceNow's documentation | None yet | `KRUSGRAPH_SERVICE_DESKS` |
| [Zendesk](systems/ZENDESK.md) | Dataflow Gen2 with the Zendesk Data connector (I6); not in Copy job; not on the mirroring list | `organizations`: `id`, Zendesk's row id; `external_id` for the match | Shared customer; Customer 360 cases (switches) | `KRUSGRAPH_SERVICE_DESKS` |

### Webshops

| System | Way into Fabric | Keys | With other systems | Switch |
|---|---|---|---|---|
| [Shopify](systems/SHOPIFY.md) | No connector in Fabric (L); a notebook or tool over the Admin API (I7); file export (I8) | `orders`, `line_items`, `customers`, `products`, `variants`: `id`; the product number is the variant's `sku` | Shared customer; products (switches) | `KRUSGRAPH_SOURCE_CARDS2` (the card), `KRUSGRAPH_CARD_MASTERS` (the match), `KRUSGRAPH_CONCEPT_MASTERS` (products) |
| [WooCommerce](systems/WOOCOMMERCE.md) | No connector in Fabric (L); Copy job from the shop's MySQL or MariaDB database (I5); a notebook or tool over the API (I7) | `wp_wc_orders`: `id`; `wp_wc_customer_lookup`: `customer_id`; `wp_wc_product_meta_lookup`: `product_id` | Products; payments tied to Adyen or Stripe (switches) | `KRUSGRAPH_SOURCE_CARDS3` (card and pack), `KRUSGRAPH_CONCEPT_MASTERS` (products) |

### Payments

| System | Way into Fabric | Keys | With other systems | Switch |
|---|---|---|---|---|
| [Adyen](systems/ADYEN.md) | No connector in Fabric (L); a notebook or service that lands the webhook (I7); file export (I8) | `pspReference`, which you give: the plan proposes none | Payments tied to Odoo, WooCommerce or Dolibarr (switch) | `KRUSGRAPH_SOURCE_CARDS3` (card and payment links) |
| [Stripe](systems/STRIPE.md) | No connector in Fabric (L); a notebook or tool over the API (I7); file export (I8) | `id` in every table, a text such as `pi_…` or `ch_…` | Payments tied to Odoo or WooCommerce; shared customer, for review (switches) | `KRUSGRAPH_SOURCE_CARDS3` (card, pack and payment links), `KRUSGRAPH_CARD_MASTERS` (the match) |

### Databases

| System | Way into Fabric | Keys | With other systems | Switch |
|---|---|---|---|---|
| [IBM Db2](systems/DB2.md) | Copy job through a gateway (I5); Dataflow Gen2; not on the mirroring list | The declared keys, else from the names and the rows | By the tables that land | `KRUSGRAPH_DB_EXPORT` |
| [MySQL (a line-of-business or web database)](systems/MYSQL.md) | Copy job (I5); Dataflow Gen2; mirroring from Azure Database for MySQL (preview) | The declared keys, else from the names and the rows | By the tables that land | `KRUSGRAPH_DB_EXPORT` |
| [Oracle Database](systems/ORACLE.md) | Mirroring with LogMiner and a gateway (I4); Copy job (I5); Dataflow Gen2 | The declared keys, else from the names and the rows | By the tables that land | `KRUSGRAPH_DB_EXPORT` |
| [PostgreSQL (a line-of-business database)](systems/POSTGRESQL.md) | Mirroring from Azure Database for PostgreSQL flexible server (I4); Copy job (I5); Dataflow Gen2 | The declared keys, else from the names and the rows | By the tables that land | `KRUSGRAPH_DB_EXPORT` |
| [SQL Server (a line-of-business database)](systems/SQL-SERVER.md) | Mirroring (I4); Copy job (I5); Dataflow Gen2 | The declared keys, else from the names and the rows | By the tables that land | `KRUSGRAPH_DB_EXPORT` (the export and the count before the move; the card needs none) |

### Files and formats

| System | Way into Fabric | Keys | With other systems | Switch |
|---|---|---|---|---|
| [Bank files (camt.053, camt.054, pain.001, BgMax)](systems/BANK-FILES.md) | Shortcut to the file folder (I2); Dataflow Gen2 for XML (I6); upload (I8) | `BANK_ENTRY`: `STATEMENT_ID` + `ENTRY_NO`, the entry's place in its statement | Payments matched to invoices (switch) | `KRUSGRAPH_BANK_FILES` |
| [Files (Excel or CSV exports)](systems/FILES.md) | Shortcut to SharePoint or OneDrive (I2); upload (I8); Dataflow Gen2 | From the names and the rows | By what the files hold | – |
| [Peppol BIS Billing 3.0 (e-invoices)](systems/PEPPOL.md) | OneLake shortcut to the folder (I2); Dataflow Gen2 with the XML connector (I6); upload (I8) | `PEPPOL_INVOICE`: `SELLER_ENDPOINT_SCHEME` + `SELLER_ENDPOINT_ID` + `INVOICE_ID` | Shared customer; suppliers; products; payments matched to invoices (switches) | `KRUSGRAPH_PEPPOL` |
| [SIE type 4 files (Swedish accounting export)](systems/SIE4.md) | File export from the accounting program, uploaded (I8) | `SIE_VOUCHER`: `COMPANY_ID` + `YEAR_NO` + `SERIES` + `VOUCHER_NO` | None yet | `KRUSGRAPH_SIE4` |

### Open registers

| System | Way into Fabric | Keys | With other systems | Switch |
|---|---|---|---|---|
| [Brønnøysundregistrene (Enhetsregisteret)](systems/BRREG.md) | File download and upload (I8) | `enheter`: `organisasjonsnummer` | Evidence on a match by organisation number | `KRUSGRAPH_REGISTERS` |
| [GLEIF (the LEI register)](systems/GLEIF.md) | File download and upload (I8) | LEI records: `LEI`; relationships: child + type + parent | Evidence on a match by LEI; the group tree | `KRUSGRAPH_REGISTERS`; the match on LEI also needs `KRUSGRAPH_ID_CHECKS` |

### Data platforms

| System | Way into Fabric | Keys | With other systems | Switch |
|---|---|---|---|---|
| [Snowflake and Azure Databricks tables in Fabric](systems/SNOWFLAKE-DATABRICKS.md) | Mirroring for Snowflake; the mirrored Azure Databricks catalog | None come with the mirror; from the names and the rows | By the tables that are mirrored | – |

<!-- systems:end -->

Identifiers (organisation numbers, VAT ids, LEI, IBAN, GLN, ISIN, BIC, bankgiro, plusgiro) are no system, but their check digits can be counted before a match, behind `KRUSGRAPH_ID_CHECKS`: [ID-CHECKS.md](ID-CHECKS.md).

## A database that is not in Fabric yet

The whole path from a database outside Fabric to a checked plan (export, plan, count, land, build), with a section for the database administrator who approves the scripts: [NOT-IN-FABRIC-YET.md](NOT-IN-FABRIC-YET.md).

## A page, with no card or pack

[Monitor ERP](systems/MONITOR.md) has a page but no card and no pack: the general rules run on whatever lands. What a pack would take is in [NORDIC-PACK.md](NORDIC-PACK.md) and on the website ([Monitor ERP and Krusgraph](https://krusgraph.com/docs/concepts/monitor-erp-and-krusgraph)).

## Add a system

One file per system, `fabric_backend/page_templates/systems/<slug>.md`, is both the page on the site and the page here.

1. Copy a file for a system of the same kind. The file's name is the address: `/docs/systems/<slug>`.
2. Fill in the front matter: `name`, `menu` (a shorter name for the menu, if the title is long), `kind` (one of `KINDS` in
   `fabric_backend/system_pages.py`), `repo` (the file under `docs/systems/`), the table's `options`, `keys`, `across` and
   `switch`, and `route` and `lands` for the flow sketch. Alphabetical order is by `menu`; nothing else lists the page.
3. Write the parts. They have the same headings on every page, and a missing one stops the build with a message. The first
   paragraph is also the page's description in search results, so say what is particular about the system.
4. Give the first step a real example: the files as ` ```csv data/NAME.csv ` blocks, then a ` ```bash ` command or a
   ` ```json plan_backend ` call, then an empty ` ```text ` block. `python3 tools/system_pages.py --fill <slug>` runs it and
   writes the answer. Invented rows only.
5. Run `python3 tools/system_pages.py` to write the page here and the table above. Do not edit those by hand.
6. Run `python3 -m pytest -q tests/test_syspage1_system_pages.py` and `python3 tools/docs_lint.py`.

The menu, the sitemap, `/llms.txt`, `/llms-full.txt` and the page's Markdown version follow from the file.

## Tables mirrored from Snowflake or Azure Databricks

How such tables are read, and what does not come along: [the page on the site](https://krusgraph.com/docs/concepts/mirrored-snowflake-databricks). The move to Fabric is another subject: [MIGRATE-DATABRICKS-SNOWFLAKE.md](MIGRATE-DATABRICKS-SNOWFLAKE.md).

## Planned

Other systems and formats are being looked at. None is in this list until it is on `main`; nothing here is a promise of one.

## Sources

- The table is read from the repository on 27 December 2026: `fabric_backend/sources/*.json`, `fabric_backend/packs/`, `fabric_backend/sources/service/`, `fabric_backend/bank_data/`, `cross_match.MASTERS`, `card_masters.py`, `concept_masters.py`, `cross_products.py`, `id_checks.py`; and on 28 December 2026 (round SYSPAGE2): `fabric_backend/sources/cards2/`, `fabric_backend/sources/registers/`, `fabric_backend/sources/peppol/`.
- Odoo, Stripe, Adyen, WooCommerce and Dolibarr: `fabric_backend/sources/cards3/` and `fabric_backend/gated_packs/`, read from the repository on 28 December 2026 ([SOURCE-CARDS-3.md](SOURCE-CARDS-3.md)).
- Microsoft Learn, read 27 December 2026: the connector overview (updated 25 November 2026), the mirroring overview (updated 2 December 2026) and mirroring from SQL Server (updated 6 July 2026). The cards' own Learn facts were read on 22 December 2026 (round SRC2); Infor M3's on 21 December 2026 (round XSYS1). The pages behind PostgreSQL, Oracle Database, MySQL, IBM Db2 and Azure SQL were read on 27 December 2026 (round DBPATH1).
