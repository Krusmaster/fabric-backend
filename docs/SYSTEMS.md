# Systems: what Krusgraph knows about each source system

Written 27 December 2026 by round SYSDOC1. The same table is on the website at [krusgraph.com/docs/systems](https://krusgraph.com/docs/systems).

Krusgraph reads tables once they are in Microsoft Fabric. It never connects to a source system itself, never holds a credential for one, and never moves rows. What differs from system to system is what Krusgraph already knows before it has seen your tables: a **knowledge pack** (the keys and links of a known system's tables, [PACKS.md](PACKS.md)), a **source card** (which objects the system has and which route brings them into Fabric, [INGEST-PLAN.md](INGEST-PLAN.md)), a **customer master** for the match across systems ([MULTI-SYSTEM-DEMO.md](MULTI-SYSTEM-DEMO.md)), or a **format** it can read. For any other system the general rules run on the names and the rows, and each key or link they propose carries its rule.

The list has only what is on `main` today. A pack or card is not a connector, and nothing here is a statement by any of these systems' vendors: Krusgraph is independent and is not affiliated with any of them.

## How to read the table

- **Integration options** are the documented paths into Fabric, each with its source on the system's page (L: read on Microsoft Learn; O: another public page; "not read" where there is none). I1 to I8 are the route rules of `sources/_routes.json` (I2 OneLake shortcut, I3 the vendor's own link to Fabric, I4 mirroring, I5 Copy job, I6 Dataflow Gen2, I7 a notebook or tool over the system's API, I8 a file export); the first that fits wins.
- **Keys** are the ones the pack, card or match names. Every key and link is still counted on your rows by `validate_plan`.
- **Data products**: from any one system's checked plan, the API for GraphQL, the semantic model and report, the Fabric IQ ontology, views, notebooks, gold views, a pipeline, the data agent and a drift monitor. The column lists what each system adds with other systems.
- **Switch** is the operator setting a part sits behind (off by default; with it off every answer is as before). The source cards are read by `ingest_plan_draft`, which has a switch of its own, `KRUSGRAPH_INGEST_PLAN` ([INGEST-PLAN.md](INGEST-PLAN.md)): turn it on as well.
- Each system page has the same four parts: what Krusgraph knows, integration options, data products and a flow sketch.

For how several of them add up for one company, see [EXAMPLE-ONE-COMPANY.md](EXAMPLE-ONE-COMPANY.md) and
[EXAMPLE-SECOND-COMPANY.md](EXAMPLE-SECOND-COMPANY.md) (both synthetic).

## The systems

| System | Category | Integration options | Keys | Data products with other systems | Switch | Page |
|---|---|---|---|---|---|---|
| SAP S/4HANA or SAP ECC | ERP | Mirroring via SAP Datasphere (I4); Copy job with SAP Table or SAP HANA (I5); Dataflow Gen2 (SAP HANA, BW) | `KNA1`: `MANDT` + `KUNNR`; the pack's keys | Shared customer; Customer 360 and Quote to cash; products and suppliers | – | [SAP S/4HANA or SAP ECC](systems/SAP.md) |
| Dynamics 365 Business Central | ERP | Its own mirroring (I3, preview); SQL Server mirroring on premises (I4); Dataflow Gen2 (I6) | the company + `No.`; `Document Type` + `No.` for headers | Shared customer; Customer 360 and Quote to cash; products and suppliers | `KRUSGRAPH_CARD_MASTERS` (orders and invoices in the match) | [Dynamics 365 Business Central](systems/BUSINESS-CENTRAL.md) |
| Dataverse (Dynamics 365 Sales, Customer Service) | CRM | Link to Microsoft Fabric (I3); Copy job (I5); Dataflow Gen2; shortcut | `account`: `accountid`, number `accountnumber` | Shared customer; Customer 360 and Quote to cash; products | – | [Dataverse](systems/DATAVERSE.md) |
| Dynamics 365 Finance and Supply Chain | ERP | Link to Microsoft Fabric through Dataverse (I3); Copy job with Dynamics AX (I5) | `CustTable`: `DataAreaId` + `AccountNum` | Shared customer (switch); products | `KRUSGRAPH_CARD_MASTERS` | [Dynamics 365 Finance and Supply Chain](systems/FINANCE-SUPPLY-CHAIN.md) |
| Salesforce (and Younium beside it) | CRM; subscription billing | Copy job (I5); Dataflow Gen2 (I6); not on the mirroring list | `Account`: `Id`, number `AccountNumber` | Shared customer; Customer 360 and Quote to cash; products | – | [Salesforce](systems/SALESFORCE.md) |
| HubSpot | CRM | No connector (L); a notebook or tool over the API (I7); file export (I8) | `companies`: `hs_object_id` | Shared customer (switch); products | `KRUSGRAPH_CARD_MASTERS` | [HubSpot](systems/HUBSPOT.md) |
| Fortnox | ERP | No connector (L); a notebook or tool over the API (I7); file export (I8) | `customers`: `CustomerNumber` | Shared customer (switch); products | `KRUSGRAPH_CARD_MASTERS` | [Fortnox](systems/FORTNOX.md) |
| Infor M3 | ERP | No connector (L); SQL Server mirroring, ODBC or Db2 for the database underneath; open mirroring | `OCUSMA`: `CONO` + `CUNO` | Shared customer; Customer 360 and Quote to cash (orders); products and suppliers | – | [Infor M3](systems/INFOR-M3.md) |
| Oracle E-Business Suite | ERP | Oracle mirroring; Copy job; Dataflow Gen2 (Oracle database) | `HZ_CUST_ACCOUNTS`: `CUST_ACCOUNT_ID`, number `ACCOUNT_NUMBER` | Shared customer; Customer 360 and Quote to cash (orders) | – | [Oracle E-Business Suite](systems/ORACLE-EBS.md) |
| SQL Server (a line-of-business database) | database | Mirroring (I4); Copy job (I5); Dataflow Gen2 | Declared keys, else from the names and the rows | By the tables that land | `KRUSGRAPH_DB_EXPORT` (the export and the count before the move) | [SQL Server](systems/SQL-SERVER.md) |
| PostgreSQL (a line-of-business database) | database | Mirroring from Azure Database for PostgreSQL flexible server (I4); Copy job (I5); Dataflow Gen2 | Declared keys, else from the names and the rows | By the tables that land | `KRUSGRAPH_DB_EXPORT` | [PostgreSQL](systems/POSTGRESQL.md) |
| Oracle Database | database | Mirroring with LogMiner and a gateway (I4); Copy job (I5); Dataflow Gen2 | Declared keys, else from the names and the rows | By the tables that land | `KRUSGRAPH_DB_EXPORT` | [Oracle Database](systems/ORACLE.md) |
| MySQL (a line-of-business or web database) | database | Copy job (I5); Dataflow Gen2; mirroring from Azure Database for MySQL (preview) | Declared keys, else from the names and the rows | By the tables that land | `KRUSGRAPH_DB_EXPORT` | [MySQL](systems/MYSQL.md) |
| IBM Db2 | database | Copy job through a gateway (I5); Dataflow Gen2; not on the mirroring list | Declared keys, else from the names and the rows | By the tables that land | `KRUSGRAPH_DB_EXPORT` | [IBM Db2](systems/DB2.md) |
| Files (Excel or CSV exports) | file format | Shortcut to SharePoint or OneDrive (I2); upload (I8); Dataflow Gen2 | From the names and the rows | By the files that land | – | [Files](systems/FILES.md) |
| Bank files (camt.053, camt.054, pain.001, BgMax) | file format | Shortcut to the file folder (I2); Dataflow Gen2 for XML (I6); upload (I8) | `BANK_ENTRY`: `STATEMENT_ID` + `ENTRY_NO`; the entry's place in its statement | None across systems yet | `KRUSGRAPH_BANK_FILES` | [Bank files](systems/BANK-FILES.md) |
| SIE type 4 files (Swedish accounting export) | file format | File export from the accounting program, uploaded (I8) | `SIE_VOUCHER`: `COMPANY_ID` + `YEAR_NO` + `SERIES` + `VOUCHER_NO`; `COMPANY_ID` is the organisation number | None across systems yet (ledger checks L1-L6 on its own) | `KRUSGRAPH_SIE4` | [SIE type 4 files](systems/SIE4.md) |
| Snowflake, Azure Databricks | data platform | Mirroring (Snowflake; Azure Databricks catalog); Copy job | Declared keys where the platform has them; mirroring brings none | Migration plan, report and counts (switch) | `KRUSGRAPH_MIGRATION_TOOLS` (hosted migration tools) | [Snowflake, Azure Databricks](systems/SNOWFLAKE-DATABRICKS.md) |
| Zendesk | service desk | Dataflow Gen2 with the Zendesk Data connector (I6); not in Copy job; not on the mirroring list | `organizations`: `id` (Zendesk's row id); `external_id` for the match | Shared customer (M0 on external_id); Customer 360 cases (switches) | `KRUSGRAPH_SERVICE_DESKS` | [Zendesk](systems/ZENDESK.md) |
| ServiceNow | service desk | Copy job or pipeline with the ServiceNow connector (I5); no Dataflow Gen2; not on the mirroring list | Not read | None across systems yet | `KRUSGRAPH_SERVICE_DESKS` | [ServiceNow](systems/SERVICENOW.md) |
| CAS genesisWorld | CRM | No connector (L); SQL Server mirroring or Copy job only if the database is SQL Server (not read); file export (I8) | None read | None across systems yet | `KRUSGRAPH_CAS_GENESISWORLD` | [CAS genesisWorld](systems/CAS-GENESISWORLD.md) |
| Identifiers (organisation numbers, VAT ids, LEI, IBAN, GLN, ISIN, BIC, bankgiro, plusgiro) | identifier format | – | – | Check digits before a match on an identifier | `KRUSGRAPH_ID_CHECKS` | [ID-CHECKS.md](ID-CHECKS.md) |

## A database that is not in Fabric yet

The whole path from a database outside Fabric to a checked plan (export, plan, count, land, build), with a section for the database administrator who approves the scripts: [NOT-IN-FABRIC-YET.md](NOT-IN-FABRIC-YET.md).

## Described, with no card or pack

Visma.net and Monitor ERP are described in [NORDIC-PACK.md](NORDIC-PACK.md) and on the website ([Monitor ERP and Krusgraph](https://krusgraph.com/docs/concepts/monitor-erp-and-krusgraph)). Krusgraph has no pack or card for them: the general rules run on whatever lands.

## Moving from Snowflake or Azure Databricks

The move to Fabric, with the migration plan, report and counts, is in [MIGRATE-DATABRICKS-SNOWFLAKE.md](MIGRATE-DATABRICKS-SNOWFLAKE.md), and its flow sketch in [The flow at a glance](MIGRATE-DATABRICKS-SNOWFLAKE.md#the-flow-at-a-glance-migflow1).

## Planned

Other systems and formats are being looked at. None is in this list until it is on `main`; nothing here is a promise of one.

## Sources

- The table is read from the repository on 27 December 2026: `fabric_backend/sources/*.json`, `fabric_backend/packs/`, `fabric_backend/sources/service/`, `fabric_backend/bank_data/`, `cross_match.MASTERS`, `card_masters.py`, `concept_masters.py`, `cross_products.py`, `id_checks.py`.
- Microsoft Learn, read 27 December 2026: the connector overview (updated 25 November 2026), the mirroring overview (updated 2 December 2026) and mirroring from SQL Server (updated 6 July 2026). The cards' own Learn facts were read on 22 December 2026 (round SRC2); Infor M3's on 21 December 2026 (round XSYS1). The pages behind PostgreSQL, Oracle Database, MySQL, IBM Db2 and Azure SQL were read on 27 December 2026 (round DBPATH1).
