# More source systems, and links between them: Salesforce, Infor M3 and every system already in the repository

*Status, 28 December 2026: built since, each behind an operator switch that is off by default: product and supplier masters
(XL1, `KRUSGRAPH_CONCEPT_MASTERS`), code lists (XL4, [CODE-LISTS.md](CODE-LISTS.md)) and the first products across systems (XL7,
[DATA-PRODUCTS-ACROSS-SYSTEMS.md](DATA-PRODUCTS-ACROSS-SYSTEMS.md)). Document links and counts per company (XL2, XL3) are in
section 3.4. There is still no M3 pack. [SYSTEMS.md](SYSTEMS.md) is the current list of systems.*

Round XSYS1, 21 December 2026. **A design text: no code, no pack file, no tool and no answer changed in this round.**
One test was added that keeps this page's wording and links in order (`tests/test_xsys1_design_doc.py`).

The question from the founder: how are Salesforce's and M3's tables used once they are in Fabric, which data products
can be made from them, and how are the tables of these systems, and of every system Krusgraph already knows, connected
to each other?

The short answer:

- **Salesforce** already has a pack (round PK1: 21 standard objects, read against Salesforce's Object Reference). What
  is missing for the data products people ask for is history and forecast objects, and a way to read an org's own
  custom fields. Section 1.
- **Infor M3** has no pack. Three M3 tables exist as a customer master and synthetic rows for the cross-system match.
  The general rules find nothing on M3-shaped names (measured: 0 keys, 0 relationships), so M3 needs a pack as SAP
  did. With the rows counted, K6 and R6 do give the demo's three M3 tables their keys and one link (round CK1, see the
  M3 page), as candidates a person accepts; a pack is still what declares them. The design is its own page: [M3-PACK-DESIGN.md](M3-PACK-DESIGN.md). Section 2 is the summary.
  This round's own row-profile run on the `m3` schema alone counted nothing (its SQLite helper could not run a
  statement). Measured again on 21 December 2026 (round DEMO2, helper fixed): `plan_backend` and `validate_plan` on
  the `m3` schema alone, row profile on, give 3 keys (K6), 1 link (R6), 1 link proposed and 0 keyless tables, and
  3 of 3 keys and 1 of 1 link hold; before the fix, 0 keys, 0 links, 3 keyless tables and 3 of 3 counting
  statements failed.
- **Across systems**, the same *customer* is already matched by rules and counted on the rows (rules M0 to M2, six
  systems) and the same *product* for three of them. What is missing is the product, supplier and organisation match
  for all systems, links between *documents* (a won opportunity and the ERP order it became), and code-list
  dimensions. Section 3 is the design, and it is where most of the new value is.

Salesforce, Infor M3, SAP, Microsoft Dynamics 365, Dataverse, Oracle E-Business Suite, Younium and Qlik are trademarks
of their owners. Krusgraph is independent and not affiliated with any of them. Nothing here comes from a customer's
system. Sources and what could not be checked are at the end; **M3 facts are from general knowledge, unverified in
this round**, and so are the Salesforce objects that the existing pack does not hold.

## 0. The systems the repository already knows

| System | What exists | Where | Customer master and key | Product master and key |
| --- | --- | --- | --- | --- |
| SAP ERP and S/4HANA (tables) | pack, six modules, 45-table synthetic demo | `packs/sap/`, [SAP.md](SAP.md) | `KNA1`: `MANDT`, `KUNNR` | `MARA`: `MANDT`, `MATNR` |
| SAP S/4HANA (released CDS views) | pack, three modules | `packs/sap/cds_*.json`, [SAP-CDS.md](SAP-CDS.md) | `I_CUSTOMER` | `I_PRODUCT` |
| SAP metadata shipped with the data | CSN reader, data dictionary reader | `csn.py`, `ddic.py`, [SAP-CSN.md](SAP-CSN.md) | declared by the file | declared by the file |
| Salesforce (standard objects) | pack, one module, 21 objects, synthetic demo | `packs/salesforce/`, [SALESFORCE.md](SALESFORCE.md) | `Account`: `Id` | `Product2`: `Id` |
| Dynamics 365 Sales and Customer Service (Dataverse) | pack module, `$metadata` reader, landing evidence | `packs/dynamics365/dataverse.json`, `dataverse_meta.py`, [DYNAMICS365.md](DYNAMICS365.md) | `account`: `accountid` | `product`: `productid` |
| Dynamics 365 Business Central | pack module, 17 tables | `packs/dynamics365/business_central.json` | `Customer`: `No` (per company) | `Item`: `No` |
| Younium with Salesforce | pack, reads nine Salesforce objects from the Salesforce pack | `packs/younium_salesforce/`, [YOUNIUM-SALESFORCE.md](YOUNIUM-SALESFORCE.md) | `ACCOUNTS` | `PRODUCTS` |
| Infor M3 | a customer master entry and three synthetic tables; **no pack** | `cross_match.MASTERS`, `multi_system_demo.py` | `OCUSMA`: `CONO`, `CUNO` | `MITMAS`: `CONO`, `ITNO` (not in the code) |
| Oracle E-Business Suite | a customer master entry and four synthetic tables; no pack | `cross_match.MASTERS`, `multi_system_demo.py` | `HZ_CUST_ACCOUNTS`: `CUST_ACCOUNT_ID` | not in the code |
| Fortnox, Visma.net, Monitor, D365 Finance and SCM | investigated, not built | [NORDIC-PACK.md](NORDIC-PACK.md) | – | – |
| Qlik Sense | a reader for a load script and its data model, for migration | `fabric_backend/qlik/`, [QLIK-MIGRATION-PRODUCT.md](QLIK-MIGRATION-PRODUCT.md) | not a system of record | – |
| Databricks, Snowflake | platforms a plan can read or migrate from | `platforms/`, `migrate/`, [MIGRATION-PLATFORMS-DESIGN.md](MIGRATION-PLATFORMS-DESIGN.md) | not a system of record | – |

And the machinery for several systems in one plan, all built and unit-tested on synthetic rows, none of it run on a
customer's systems:

| Piece | Where | What it does |
| --- | --- | --- |
| A plan over several schemas, and several lakehouses as schema shortcuts in one product lakehouse | `multi_schema.py`, `shortcut_plan.py`, [SMOOTH/MULTI-SOURCE-WORKLOAD.md](SMOOTH/MULTI-SOURCE-WORKLOAD.md) | one SQL connection, tables keyed `schema.table` |
| The same customer across systems, rules M0, M1, M2 (key) and M5, M6 (review only) | `cross_match.py`, [MULTI-SYSTEM-DEMO.md](MULTI-SYSTEM-DEMO.md) | six customer masters; counted both ways; a person accepts; builds the shared Customer in gold |
| Customer and product across pack-known systems, the shared ontology and gold | `combine.py`, `shared_ontology.py`, `shared_gold.py`, [SMOOTH/COMBINE-SOURCES.md](SMOOTH/COMBINE-SOURCES.md) | `xref_customer`, `dim_customer`, `xref_product`, `dim_product`, facts re-keyed |
| Ordinary foreign keys across schemas, rules X2, X3, X4 | `cross_links.py`, [MULTI-SOURCE.md](MULTI-SOURCE.md) | a column named after a table of another schema, counted, offered at 95 % |
| A match the person declares, two or three sides, with named normalisations N1 to N3 | `record_match.py` (tool `match_records`, off by default) | counts matched, only-in, conflicts |
| The catalog of 30 classic data products and seven processes | `data_products/`, `data_product_match.py`, [DATA-PRODUCT-CATALOG.md](DATA-PRODUCT-CATALOG.md) | which product a table is; which processes a schema covers |

## 1. Salesforce

### 1.1 How the objects land in Fabric

Re-read on Microsoft Learn on 21 December 2026 (paths under `learn.microsoft.com/en-us/`; the first reading was round
PK1, [SALESFORCE.md](SALESFORCE.md)):

| What | What the page says | Page (ms.date) |
| --- | --- | --- |
| Salesforce objects connector | Dataflow Gen2 as a source; pipeline copy activity (source and destination) and lookup; Copy job (source and destination) with full load, append and upsert; organisational account sign-in; no gateway, on-premises or virtual network gateway | `fabric/data-factory/connector-salesforce-objects-overview` (2025-07-09) |
| What the copy activity reads | an object by its API name, a report by its id, or a SOQL query; an option to include deleted records; the Bulk API 2.0 is used | `fabric/data-factory/connector-salesforce-copy-activity` (2026-03-30) |
| Salesforce Service Cloud connector | a second connector: pipeline copy activity and lookup, Copy job with full load, append and upsert | `fabric/data-factory/connector-salesforce-service-cloud-overview` (2025-02-11) |
| Salesforce reports | a separate connector exists in the list | `fabric/data-factory/connector-overview` (2026-10-30) |
| Mirroring | the list of sources has no Salesforce source | `fabric/mirroring/overview` (2026-11-19) |
| Copy job modes | full copy; incremental copy by a watermark column or change data capture where the connector has it; append, merge by key, overwrite | `fabric/data-factory/what-is-copy-job` (2026-09-17) |

Two things follow for Krusgraph, both already in the pack: a Copy job lands one table per object with the object's API
name and the fields' API names (`Account`, `OpportunityLineItem`, `AccountId`), and a copy can carry deleted records
(`IsDeleted`, trap `sf_deleted_rows`). One thing is not stated on the pages read: the Salesforce objects overview
lists full load, append and upsert for Copy job and does not list incremental load (the Amazon S3 connector's page
does list it). Whether a Copy job from Salesforce can use `SystemModstamp` as a watermark is **not confirmed**; it
matters for history (1.3) and is a question for the first real landing.

### 1.2 The objects, their keys and relationships: what the pack already declares

`packs/salesforce/salesforce.json`: 21 objects, 96 relationships of which 55 are applied, 13 traps; each object's key
is the 18-character `Id`. The full table is in [SALESFORCE.md](SALESFORCE.md). The parts that carry the data products
below:

| Object | Links the pack applies | Amount (level) |
| --- | --- | --- |
| `Account` | `OwnerId` → `User` (`ParentId` listed, not applied) | – |
| `Contact` | `AccountId` → `Account` | – |
| `Lead` | `ConvertedAccountId`, `ConvertedContactId`, `ConvertedOpportunityId` | – |
| `Opportunity` | `AccountId` → `Account`, `OwnerId` → `User`, `Pricebook2Id`, `CampaignId`, `ContractId` | `Amount` (header) |
| `OpportunityLineItem` | `OpportunityId` → `Opportunity`, `Product2Id` → `Product2`, `PricebookEntryId` → `PricebookEntry` | `TotalPrice` (item) |
| `Quote`, `QuoteLineItem` | `OpportunityId`, `AccountId`; `QuoteId`, `Product2Id` | `TotalPrice`, `GrandTotal` (header); `TotalPrice` (item) |
| `Order`, `OrderItem` | `AccountId`, `OpportunityId`, `QuoteId`, `ContractId`; `OrderId`, `Product2Id` | `TotalAmount` (header); `TotalPrice` (item) |
| `Case` | `AccountId`, `ContactId`, `AssetId`, `ProductId` | – |
| `Campaign`, `CampaignMember` | `CampaignId`, `LeadId`, `ContactId` | campaign roll-ups (header) |
| `Task`, `Event` | `AccountId` (`WhoId`, `WhatId` listed per target, not applied: polymorphic) | – |

These names were read against Salesforce's Object Reference in round PK1 (17 November 2026,
`tests/fixtures/pk1/salesforce_reference.json`); they were not re-read in this round because Salesforce's
documentation was not reachable from this session.

### 1.3 Data products on Salesforce, and what each still lacks

| Data product | Built from | State with today's pack | What a later round adds |
| --- | --- | --- | --- |
| **Pipeline, as of now** | `Opportunity` (`StageName`, `IsClosed`, `IsWon`, `ForecastCategory`, `Probability`, `CloseDate`, `Amount`), `Account`, `User`, the lines by `Product2` | Buildable. Open pipeline, weighted pipeline, won and lost per owner, account, product family and close month. The header `Amount` is kept at opportunity level and the lines at line level (trap `sf_rollup_amounts`). | – |
| **Sales funnel with conversion and time in stage** | the above plus the stage list and the stage history | Not buildable: the pack has the current stage only. | `OpportunityStage` (the order of the stages and which are closed or won) and `OpportunityHistory` (one row per stage change). Both from general knowledge, unverified in this round. |
| **Lead to cash** | `Lead` → `Opportunity` → `Quote` → `Order`, `Campaign` | Buildable within Salesforce (catalog process *Lead to cash* minus the invoice). | The invoice is in the ERP or billing system: section 3. |
| **Account 360** | `Account` with `Contact`, `Opportunity`, `Case`, `Order`, `Contract`, `Asset`, `Task`, `Event` | Buildable as one dimension with a fact per object. The facts are never joined to each other row by row: one account with 3 opportunities and 4 cases would give 12 rows. | The account hierarchy (`ParentId`) as a parent-child dimension: listed, not applied. |
| **Case and service** | `Case` with `Account`, `Contact`, `Asset`, `Product2`, `User` | Buildable: open and closed cases, age, per origin, priority, product and owner. | First-response and resolution against a service level needs `CaseHistory`, `Entitlement`, `CaseMilestone` and `BusinessHours`. From general knowledge, unverified in this round. Owners that are queues are already a listed trap. |
| **Campaign result** | `Campaign`, `CampaignMember`, `Lead`, `Opportunity.CampaignId` | Buildable for the primary campaign. | Multi-touch influence is another object, not in the pack. |
| **Forecast against actual** | forecast and quota rows per user and period, against won opportunities | Not buildable: no forecast or quota object in the pack. The catalog's *Budget and plan* product is covered by no pack today. | `ForecastingItem`, `ForecastingQuota`, `ForecastingType`, `Period` (from general knowledge, unverified in this round). "Actual" inside Salesforce is won opportunities; the actual a finance team means is invoiced revenue in the ERP: section 3. |
| **Sales activity** | `Task`, `Event` per account and owner | Buildable per account. Per opportunity or case only through the polymorphic `WhatId`, one target at a time. | – |

### 1.4 An org's own fields: the missing layer

Every real org has custom objects and fields (`__c`), and the fields that tie Salesforce to an ERP are nearly always
custom: `SAP_Customer_No__c`, `M3_Customer_No__c`, `ERP_Order_Number__c`. No pack can name them. Two things help, and
only the first exists:

- **By name, counted** (built): `cross_match` rule M0 reads a column that names another system and an identifier word
  and counts it against that system's customer number.
- **By the org's own metadata** (proposed): Salesforce describes every object through its API, and a field's
  description says whether it is a reference and to which object, and whether the administrator marked it as an
  external id (from general knowledge, unverified in this round). A file with those descriptions, exported by the
  customer and placed in the lakehouse's Files, would be read as the Dataverse `$metadata` file and SAP's CSN are
  today: custom lookups as declared relationships, and every external-id field as a declared candidate for a link to
  another system. Declared is not accepted: each is still counted on the rows.

### 1.5 What a later round would build for Salesforce

| Round | What | Files | Tests | Size |
| --- | --- | --- | --- | --- |
| SF2 | A second module: stage list and stage history, forecast and quota, period, and the role hierarchy, read against the Object Reference from a session that can open it; the catalog mapping for *Budget and plan* | `packs/salesforce/sales_history.json`, `manifest.yaml`, `data_products/mapping.yaml`, `salesforce_demo.py` (history rows with a known funnel) | `tests/test_pk1_salesforce_pack.py` extended with the reference facts of the new objects; goldens | M |
| SF3 | Funnel and forecast gold views: stage conversion, time in stage, forecast against won | `gold.py` drafts for a pack-known history table; `level_measures.py` | golden views on the demo | S |
| SF4 | The describe-file reader as declared candidates (1.4) | `fabric_backend/salesforce_meta.py`, as `dataverse_meta.py`; read in `infer.plan(declared=...)` | a hand-written fixture in the documented shape | M |
| SF5 | The first real landing: a Copy job into a lakehouse, `validate_plan`, the names as they land, whether incremental copy is offered | [SALESFORCE.md](SALESFORCE.md) "Next" | a recorded run | S, needs an org that may be described without naming a company |

## 2. Infor M3 (summary of [M3-PACK-DESIGN.md](M3-PACK-DESIGN.md))

- **Tables** (from general knowledge, unverified in this round): customers `OCUSMA`, suppliers `CIDMAS`, items
  `MITMAS` with `MITFAC` (cost per facility) and `MITBAL` (stock per warehouse); customer orders `OOHEAD`/`OOLINE`,
  deliveries `ODHEAD`/`ODLINE`, sales statistics `OSBSTD`; purchase orders `MPHEAD`/`MPLINE` with receipts `MPLIND`;
  stock transactions `MITTRA`; the ledgers `FGLEDG`, `FSLEDG`, `FPLEDG` with the accounting identities `FCHACC`; the
  organisation `CMNDIV`, `CFACIL`, `MITWHL`.
- **Keys** are composite and start with the company `CONO`, the way SAP's start with the client; finance tables add
  the division `DIVI`. A pack would set `client_column: "CONO"`.
- **The column prefix** is M3's own difficulty: the customer number is `OKCUNO` in `OCUSMA` and `OACUNO` in `OOHEAD`,
  unless the landing dropped the prefixes. A pack needs one new field, `column_prefix`, so both forms are read.
- **How it reaches Fabric**: Microsoft Learn lists no connector named for Infor or M3 (read 21 December 2026). The
  generic routes are SQL Server mirroring and the ODBC or Db2 connectors for an on-premises database, and files,
  shortcuts or open mirroring for a cloud landing. Which one an installation uses is unknown until a pilot.
- **Data products**: order to cash, delivery precision, margin (on `OSBSTD`), procure to pay, inventory (a catalog
  product no pack covers for SAP today) and record to report.
- **Rounds**: read the sources first (M3-0), then the pack's master data and order to cash (M3-1), a synthetic
  fixture with a known answer (M3-2), purchasing, stock and finance (M3-3).

## 3. Links across systems

### 3.1 The principle, which is already the repository's

A link between two systems is **never assumed**. It is one of:

- **declared**: someone or something outside Krusgraph already says the two columns hold the same thing (a column
  that names the other system, an external-id field, a mapping table, a model that already joins them);
- **candidate**: a fixed rule proposes it from names and types.

Either way it is **counted in one statement on the rows** (how many values are filled, how many find the other side,
each way, and how the rows pair: one-to-one, many-to-one, one-to-many, many-to-many), **offered** only above a stated
bar, and **built only after a person accepts it**. Below the bar it is a finding with its counts. Two rows with the
same company name are a review item and are never joined by a rule. No fuzzy matching and no language model decides
anything: every normalisation is a named fixed step (trim, upper case, leading zeros removed, separators removed, a
two-letter country prefix removed), then equality.

This is what `cross_match.py`, `combine.py` and `cross_links.py` do today. The design below widens *what* is proposed,
not *how* it is decided.

### 3.2 Four kinds of link

| Kind | Example | Today | Proposed |
| --- | --- | --- | --- |
| **A. Master to master** | the same customer, product, supplier, organisation unit, salesperson | customer: six systems (`cross_match`); product: SAP, Dataverse, Business Central (`combine`) | every concept for every system (3.3) |
| **B. Document to document** | a won opportunity and the ERP order it became; an ERP order and the invoice in a billing system | none. [DYNAMICS365.md](DYNAMICS365.md): "Order and Invoice across sources (no rule matches them)" | rules D0 to D2 (3.4) |
| **C. Code lists** | currency, country, unit of measure, calendar date | designed as the conformed-dimension rule of [SMOOTH/COMBINE-SOURCES.md](SMOOTH/COMBINE-SOURCES.md), not built | build it; rename the rule (3.5) |
| **D. A crosswalk the customer keeps** | a mapping table from an integration platform or a master data hub; a spreadsheet of "our 40 key accounts" | only as sides a person names in `match_records` | a crosswalk table as a declared link (3.6) |

### 3.3 Master to master: the candidate columns per system

The columns a rule would propose, per concept. A cell is a column the system has for that identifier; custom columns
are whatever the customer named them and are found by M0's name rule.

**Customer**

| System | Own number (M2, and the target of M0) | VAT id or organisation number (M1) | Other registered identifiers (M1) | Review only (M5, M6) |
| --- | --- | --- | --- | --- |
| Salesforce `Account` | `AccountNumber` | custom (`VAT_Number__c` in the demo) | `DunsNumber` | `Name`, `Website` |
| Dataverse `account` | `accountnumber` | custom | – | `name`, `websiteurl`, `emailaddress1` |
| Infor M3 `OCUSMA` | `CUNO` (with `CONO`) | `VRNO`, `CORG` | – | `CUNM` |
| SAP `KNA1` | `KUNNR` (with `MANDT`) | `STCEG`; `STCD1`, `STCD2` by country | – | `NAME1` |
| Business Central `Customer` | `No` (per company) | the VAT registration number column | a GLN column | `Name`, `E_Mail`, `Home_Page` |
| Oracle E-Business Suite `HZ_CUST_ACCOUNTS` with `HZ_PARTIES` | `ACCOUNT_NUMBER` | `TAX_REFERENCE` | a DUNS column on the party | `PARTY_NAME`, `URL` |
| Younium `ACCOUNTS` | `ACCOUNT_NUMBER` | – | `EXTERNAL_CRM_ID` = Salesforce `Account.Id` (a pack link, already planned) | name |

Built today for all rows of this table. One gap found in this round: the SAP pack does not name `KNA1.STCEG`, so a VAT
match against SAP rests on `cross_match`'s word list alone and not on a pack claim with a source.

**Product**

| System | Own number | Shared identifiers | Note |
| --- | --- | --- | --- |
| Salesforce `Product2` | `ProductCode`, `StockKeepingUnit` | `ExternalId` | neither code is unique by the platform's rules; the key check says whether it is in this org |
| Dataverse `product` | `productnumber` | – | built (ON1) |
| Infor M3 `MITMAS` | `ITNO` (with `CONO`) | alias numbers in `MITPOP` (EAN, customer's and supplier's item numbers) | not in the code |
| SAP `MARA` | `MATNR` (with `MANDT`) | `EAN11` | built (ON1); leading zeros stripped |
| Business Central `Item` | `No` | a GTIN column | built (ON1) |
| Younium `PRODUCTS` | product number | – | not in the code |

A product match is harder than a customer match in one way that the counts must show: CRM products are often
*families or sellable packages* ("Service agreement, gold"), ERP items are *stock units*. A low overlap is then the
true answer, and the usable link is at a coarser level (item group to product family), which is a mapping a person
keeps (kind D), not a rule.

**Supplier** (matters where two ERPs meet, for example M3 and SAP after an acquisition): `CIDMAS.SUNO`, `LFA1.LIFNR`,
Business Central `Vendor.No`; VAT ids as for customers. Not in the code.

**Organisation** (company, division, sales organisation, facility, warehouse, plant): no rule can say that M3
division 100 is SAP company code 1000 or a Salesforce business unit. These are a handful of rows, and a person writes
the mapping once (kind D).

**Salesperson or user**: Salesforce `User.EmployeeNumber`, `User.Email`, `User.FederationIdentifier`; Dataverse
`systemuser.internalemailaddress`; an ERP's salesperson code (M3 `OCUSMA.SMCD`, the sales employee role in SAP's `VBPA`).
These are personal data. They stay masked, are proposed only by an e-mail or employee-number column on both sides,
and are low priority: most questions are answered per customer and product.

**What generalising needs** (`cross_match.MASTERS` is a list of customer masters only): the list becomes one per
concept, read from the catalog mapping where a pack maps the table (`combine.py` already does this for packs) and from
the list where no pack exists; the rules M0 to M2 are unchanged.

**The company or client on the ERP side.** A CRM account number can match customer 100023 in M3 company 100 *and* in
company 200, or in two SAP clients. Today such a row shows as one-to-many and is never joined, which is correct and
too strict: most landings hold one productive company. Proposed: the counts are shown per company or client, and when
one company holds nearly all matches the card offers "match within company 100" as the decision. The person chooses;
nothing is filtered silently.

### 3.4 Document to document: rules D0 to D2

The link between a CRM document and an ERP document exists only if an integration or a person wrote a number across.
Where it is written differs per customer, so the rules propose and the counts decide.

| Rule | Candidate | Example | Compared after |
| --- | --- | --- | --- |
| **D0 declared** | a column on a document table that names another system and a document word (order, quote, invoice, with number, no, nr, id) | `Opportunity.M3_Order_No__c` → `OOHEAD.ORNO`; `Order.SAP_Order__c` → `VBAK.VBELN`; a custom ERP field holding the 18-character opportunity id | trimmed, upper case, leading zeros removed; an id compared as it is |
| **D1 reference field** | a standard field made for the other party's number, against the other system's document number | Salesforce `Order.OrderReferenceNumber` or `Order.PoNumber` → the ERP order number; M3 `OOHEAD.CUOR` or SAP `VBAK.BSTNK` (the customer's purchase order number) → Salesforce `Order.OrderNumber` or `Quote.QuoteNumber` | as D0 |
| **D2 through the master** | no document link exists; both documents point at a customer that is matched (kind A) | opportunities and ERP orders of the same shared customer | not a row link: see below |

- D0 and D1 are counted like X3 and offered under the same bar (95 % of the filled values found, the target number
  unique within its company, at least 10 distinct values because order numbers from two systems overlap by chance far
  more easily than VAT ids do).
- **Cardinality decides what is built.** One opportunity to several ERP orders (a frame deal called off in parts) is
  many-to-one from the order side and safe: the order points at its opportunity. Many-to-many is never joined. The
  opportunity's `Amount` is never summed over its orders (the total that doubles, across systems this time): the
  accepted link is written as a bridge table `gold.link_opportunity_order` with one row per pair, and measures stay on
  their own fact.
- **D2 is not a join.** Without a document link, a won opportunity and an order are related only by sharing a
  customer and a period. That answers "won, ordered and invoiced per customer and quarter" from separate facts over
  shared dimensions, and it must never be shown as "this opportunity became this order". The dry run says which of
  the two a product is.
- The fields in D1 on the Salesforce side are in the PK1 reference; the M3 and SAP fields are from general knowledge,
  unverified in this round.

**Status: D0 and D1 implemented in round DL1 (21 December 2026).** `fabric_backend/document_links.py`, tested on
synthetic rows only (`tests/test_dl1_document_links.py`; the multi-system demo now has a Salesforce `Order` table, an
`Opportunity.M3_Order_No__c` and an M3 `OOHEAD.CUOR`, see [MULTI-SYSTEM-DEMO.md](MULTI-SYSTEM-DEMO.md)). What was built
and how it reads the design:

- **Which documents.** Salesforce `Opportunity`, `Order`, `Quote`; Dataverse `opportunity`, `salesorder`, `quote`,
  `invoice`; M3 `OOHEAD`; SAP `VBAK`, `VBRK`; E-Business Suite `OE_ORDER_HEADERS_ALL`, each recognised by table and key
  column names, with the number another system writes and the company or client column a number is unique within.
- **D0** reads a column of a document header that names another system and a document word (`M3_Order_No__c`,
  `SAP_Order__c`); with the word `id` it compares a CRM target's key as it is (`SF_Opportunity_Id` -> `Opportunity.Id`).
  **D1** reads only the four fields named above. No Dataverse or E-Business Suite reference field is read: the design
  names none (E-Business Suite's purchase order column, for one, would need a source first).
- **The bar** is two named constants, `document_links.HOLDS` (0.95) and `document_links.MIN_DISTINCT` (10),
  **confirmed by the owner in chat, 21 December 2026** (question 4 below). A value counts towards the bar only when it finds exactly
  one document; a value that finds two (the same number in two companies) is ambiguous, counted and never linked. The
  target number must be unique within its company. One column that holds against two tables is offered for neither.
- **Built only after Accept**, in the Krusgraph item's Decide step (taps `dlink:...`; the API refuses Accept for a
  finding). `plan_backend` lists the candidates by name and `validate_plan` counts them (`document_links` in both
  answers); neither makes a document link a relationship of the plan. Create's gold notebook builds one bridge per
  accepted link, `gold.link_<a>_<b>` (`link_opportunity_order`; `link_sfdc_order_m3_order` when both are orders), with
  keys and names only, each source document at most once, and two checks that fail the run.
- **No double count.** In DL1 the bridge was not in the semantic model. Round DL2 adds it to the model on the gold
  views (`semantic_model._bridge_tables`): a table with no measure and every column `summarizeBy: none`, related many
  to one to each document view it links, with `crossFilteringBehavior: oneDirection` written out, so the filter goes
  from the document into the bridge and never back. The model has no relationship between two documents. A
  composite key (M3's `CONO` + `ORNO`) is one column of the bridge, `to_key`, in combined_keys' form (the parts as text
  joined by U+001F), the value of the combined key column `CONO_ORNO_key` the silver step writes. A bridge
  relationship that would open a second route between two tables (a calendar that reaches both documents) stays
  inactive, with the reason. A side whose document has no view or no key in the model is listed under
  `not_related`; on the multi-system demo that is the M3 side, since `OOHEAD` is in no data product and has no plan key
  yet (the M3 pack). The model on the source tables leaves the bridge out. `verify_build` reads each bridge back when it
  verifies the pipeline (`document_links.readback`: there, and the gold notebook's two checks at 0). Tested in
  `tests/test_dl2_bridge_model.py`: the model's measures are the same with and without the bridge.

**Counts per company: round XL2 (21 December 2026).** A candidate whose target has a company or client column (M3
`OOHEAD.CONO`, SAP `VBAK.MANDT` and `VBRK.MANDT`, E-Business Suite `OE_ORDER_HEADERS_ALL.ORG_ID`, as `DOCUMENTS` in
`document_links.py` names them) is counted per company too, in one more statement (`document_links.company_sql`). Per
company: its numbers and those on more than one row, the source values and rows that find a document there, and how
many of those find exactly one document in all (not also one in another company). What is offered:

- **The default this round chose (`COMPANY_RULE = "total_and_each"`):** Accept needs the total to hold, as before,
  **and** no company with 10 or more values found there below 95 %. A company with fewer than 10 values is listed
  ("too few values to judge alone") and does not decide: 10 is the same floor as the total's, since a share over a
  handful of numbers says little. When the per-company statement cannot be read, Accept is not offered (nothing is
  offered on counts not seen).
- **Why not the total alone:** a total of 99 % can hide a company where a fifth of the numbers also exist in another
  company; the bridge would then leave that company's ambiguous documents out silently. **Why not every company:**
  a company with three orders would decide a link for all the others on three values. **Confirmed by the owner in
  chat, 21 December 2026** (question 5 below); the rule is one named constant.
- **What is shown.** validate_plan's `document_links` (each candidate's `companies.lines` and `below`), the Check
  answer and the review file (each card's `companies`: the rule, the lines, and the counts of up to 20 companies, the
  rest summed in one line and still judged). Counts only: a company is named by its rank, `CONO company 2` (most values
  first), never by its code, and no row value is in a line.
- **APDL2 (21 December 2026):** the dry run (/app's and the start tool's dry_run step) says in one line which document
  links the plan holds and, for one accepted in the Krusgraph item's Decide step, the bridge table the build would add
  in gold; review_plan's and /app's review file has a "Document links" section in its report (per link the rule, the
  total and per-company counts by rank, the `total_and_each` verdict and the state). Read-only: Accept stays in Decide.
- Tested on synthetic rows in `tests/test_xl2_company_counts.py`, each edge on both sides (19 of 20 and 18 of 20 in a
  company, 38 of 40 and 37 of 40, 9 and 10 values in a company), SAP's client as well as M3's company.

**Salesforce `Order` in the demo plan (checked in XL2).** The Salesforce pack (PK1) already describes `Order` and
`OrderItem` from the Object Reference (`Order.AccountId` -> Account, `OpportunityId` -> Opportunity, `ContractId`,
`QuoteId`, `Pricebook2Id`; `OrderItem.OrderId` -> Order, `PricebookEntryId` -> PricebookEntry, `Product2Id` ->
Product2, `QuoteLineItemId` -> QuoteLineItem), and the multi-system demo plan applies `Order.AccountId` and
`Order.OpportunityId` by the pack. Nothing was added: `python -m fabric_backend.pack_manifest salesforce` and
`python -m fabric_backend.salesforce_demo --doc` regenerate their files unchanged. A test now holds it.

**Dataverse reference fields for D1 (checked in XL2).** Read on Microsoft Learn on 21 December 2026 (the entity
reference pages of `salesorder`, `quote`, `invoice` and `opportunity`, ms.date 2026-09-18): none of the four has a
standard column for another party's number, no purchase order or external reference column. `ordernumber`,
`quotenumber` and `invoicenumber` are Dataverse's own numbers, "for customer reference" and not modifiable, so they stay
what another system would write (the target of a link), never a D1 source; `lastbackofficesubmit` is the date a
document was last sent to an accounting or ERP system, a date and not a number. So no Dataverse field is read as D1. A
customer's own column naming the ERP and a document (`new_erpordernumber`) is read by D0 as before.

Still open after XL2: the M3 side of the bridge in the model (it relates once `OOHEAD` has a view and the key
`CONO` + `ORNO`, and that view carries the combined column; both wait for the M3 pack); D2 said in the dry run ("a
shared customer, not a document link"); matching within one company when the source carries the company too (XL2
counts per company of the target; a CRM document names no company, so an ambiguous value stays unlinked); the M3 and
SAP field names checked against a system; the wording on the item's Decide
card (the editor shows the cards it gets; no editor code changed in DL1 or XL2).

Decided by the owner in chat, 21 December 2026: a document link is accepted only in the item's Decide step, not from
the chat; and the ontology dry run on the extended multi-system demo may stay as it is, with its entity parts left out
and listed under `omitted` when the answer passes one answer's size.

### 3.5 Code lists

Currency, country, unit and date are the same in every system by construction, apart from spelling (`SEK`, a country
as `SE` or `SWE` or a local code, units as ISO or local codes, M3 dates as numbers). The design in
[SMOOTH/COMBINE-SOURCES.md](SMOOTH/COMBINE-SOURCES.md) section 2 stands: a column whose values are all in a public
list is bound to the conformed dimension without a decision, and a column with values outside the list is a finding.
That document called the rule "M3 conformed dimension", which reads as the ERP's name; round XL4 renamed it **C1**
and built the count ([CODE-LISTS.md](CODE-LISTS.md)).

Currency needs more than a dimension: a Salesforce amount in the opportunity's currency and an M3 or SAP amount in
document or local currency are comparable only after conversion with a rate and a date the person chooses
([CURRENCY-AND-UNITS.md](CURRENCY-AND-UNITS.md)). A cross-system measure that adds two currencies is refused, as it
is inside one system.

### 3.6 The crosswalk pattern

What exists: `gold.xref_customer` and `gold.xref_product` (ON2) and the shared Customer (MLC2), each with a surrogate
key, the source keys, the rule, the matched column's name and `only_in`; ambiguous rows kept apart; survivorship by
schema order. The proposal is one shape for every concept and one new input:

```
gold.xref_<concept>            one row per source row of the concept
  <concept>_key                the conformed surrogate key (shared by rows accepted as the same)
  system, schema               where the row lives
  source_key                   the source's own key, as one combined column for a composite key (round n226)
  match_rule                   M0, M1, M2, D0, D1, X3, 'crosswalk', or empty for a row found in one system only
  matched_on                   the column names, never a value
  only_in, ambiguous           as today
  accepted_by, accepted_at     who decided, from the plan's decisions
  counted_at, found_share      the count behind the offer, and when it was last counted

<any schema>.<a table the customer keeps>      the customer's own crosswalk (kind D), read, never written
  two or more key-shaped columns, each wholly or nearly wholly found in a different system's master
```

- A customer-kept crosswalk is recognised by counting, not by its name: a table of which two columns each find a
  different master's key at 95 % or more. It is proposed as a **declared** link (rule `crosswalk`), ranked above M1
  and M2 and below nothing, because a person maintains it; it is still counted, and rows it maps to nothing or to two
  targets are findings.
- The crosswalk is rebuilt by the pipeline and re-counted on every run; a drop in the found share is a health warning
  (already designed in COMBINE-SOURCES.md section 4).
- Krusgraph never writes to a source system and never to the customer's own crosswalk table.

### 3.7 Conformed dimensions and facts in gold

| Gold table | Built from | Decided by |
| --- | --- | --- |
| `dim_customer`, `dim_product`, `dim_supplier` | `xref_<concept>` and the masters, survivorship per column | the accepted link; survivorship default by schema order, changeable |
| `dim_organisation` | the customer's mapping of companies, divisions and sales units | a person (kind D) |
| `dim_date`, `dim_currency`, `dim_country`, `dim_unit` | public lists, rule C1 | no decision |
| `dim_salesperson` | users and salesperson codes, if matched | a person; personal data |
| `fact_<system>_<product>` | each system's own fact at its own grain, re-keyed to the conformed keys | the per-system plan |
| `link_<document>_<document>` | accepted D0 or D1 links, one row per pair | the accepted link |

Facts of two systems are never joined row to row except through a `link_` table, and measures never cross it: the
semantic model relates each fact to the shared dimensions and has no relationship between facts, as section 4 of
COMBINE-SOURCES.md already states for the two-source case.

### 3.8 The data products this makes possible

| Data product | Systems | Links it needs | Answers |
| --- | --- | --- | --- |
| **Quote to cash** | Salesforce or Dynamics 365 Sales, with M3, SAP or Business Central, and Younium where billing is there | customer (A), date and currency (C); with a document link (B) the chain per deal, without it per customer and period | won, ordered, delivered, invoiced and paid; where value stops between the steps; won and not ordered; ordered and not invoiced |
| **Forecast against invoiced** | Salesforce forecast or pipeline, ERP invoices (M3 `OSBSTD`, SAP `VBRK`/`VBRP`) | customer (A), product or a family mapping (A or D), date, currency | forecast and pipeline per period against what was invoiced; forecast accuracy per owner and product family |
| **Customer 360 with the ERP** | CRM account with ERP orders, invoices, receivables and deliveries | customer (A) | per account: open pipeline, open cases, sales this year, receivables past due, delivery precision |
| **Margin per CRM segment** | ERP margin (M3 `OSBSTD`, SAP billing with cost) with CRM segment, industry, owner | customer (A), product (A) | margin per industry, account owner and segment, which neither system answers alone |
| **Pipeline against stock and backlog** | CRM opportunity lines with ERP stock and open order lines | product (A) | whether the open pipeline for an item can be delivered from stock and planned receipts |
| **Service with deliveries** | CRM cases with ERP deliveries and invoices | customer (A), product (A) | cases per delivered item and customer; cases per invoiced amount |
| **Two ERPs, one group** | M3 and SAP, or either with Business Central | customer, supplier, product (A), organisation (D), currency (C) | group sales per customer; spend per supplier across companies; the same item bought at different prices |
| **Subscription to ledger** | Younium with Salesforce and an ERP ledger | customer (A), invoice number (B) | invoiced recurring revenue against what was booked |

For the catalog, these are processes that span sources. `data_product_match.py` groups products into processes per
schema today; over a plan of several schemas the same grouping would report *Lead to cash* as covered when the CRM
schema brings the opportunity and the ERP schema the invoice, **and** a customer link is accepted, and as "two halves
without a link" otherwise.

### 3.9 Other declared evidence already in reach

- **A semantic model or an API that already relates tables of two systems** (rule X0 of [MULTI-SOURCE.md](MULTI-SOURCE.md),
  designed, not built).
- **A Qlik app.** The Qlik reader takes a load script's data model. Where an app already associates a CRM table and an
  ERP table on a field, a person once decided they belong together: that is a declared candidate for kind A or B,
  to be counted like any other. Not built as a cross-system rule.
- **External-id fields** from Salesforce's own metadata (1.4), and the keys and lookups Dataverse declares in its
  `$metadata` (`dataverse_meta.py` reads them today, inside one system).

### 3.10 What a later round would build for the links

| Round | What | Files | Tests | Size |
| --- | --- | --- | --- | --- |
| XL1 | Masters per concept: product, supplier for every system in 3.3; `MITMAS` and `Product2` codes; the SAP pack names `KNA1.STCEG` with a source | `cross_match.py` (`MASTERS` per concept), `combine.py`, `packs/sap/order_to_cash.json` | `tests/test_mlc_cross_match.py` with products and suppliers planted in `multi_system_demo.py` and in the ground truth of `tests/fixtures/multi_system.py` | M |
| XL2 | Counts per company or client, and "match within company" as a decision | `cross_match.py`, the Decide cards | the demo's M3 company 200 rows; SAP client 200 in `tests/fixtures/sap_dynamics.py` | S |
| XL3 | Document links D0 and D1, the bridge table, the wording that tells a link from a shared customer (D0, D1 and the bridge in gold built in round DL1, the bridge in the model on gold in DL2; the wording open, see 3.4) | new `fabric_backend/document_links.py`, `gold.py`, `semantic_model.py` (no measure across the bridge) | planted links, look-alikes (overlapping number series) and many-to-many cases with a known answer | M |
| XL4 | Rule C1: date, currency, country and unit dimensions across schemas; the rename | `combine.py` or a new `conformed.py`; COMBINE-SOURCES.md | values outside the list as findings | S |
| XL5 | The customer's own crosswalk table as a declared link | `cross_match.py` | a planted crosswalk with unmapped and doubly mapped rows | S |
| XL6 | `xref_<concept>` in one shape, with who accepted and when it was counted | `shared_gold.py`, `cross_match.build_spec` | `tests/test_on2_shared_gold.py`, `tests/test_mlc2_shared_customer.py` | S |
| XL7 | The cross-system products as gold views and a model: quote to cash, forecast against invoiced, customer 360 | `gold.py`, `semantic_model.gold_model`, the catalog's processes over several schemas | goldens on the extended demo | M |
| XL8 | A first run in Fabric of the multi-system demo with the M3 and Salesforce schemas and one accepted link, read back with `verify_build` | [LIVE-TEST.md](LIVE-TEST.md) | a recorded run | S |

Sizes are relative: S is one contained round, M is two or three, L is more. Nothing here is L by itself; the M3
pack as a whole (M3-0 to M3-3) is.

## 4. A suggested order

1. **XL1 and XL2** (product and supplier masters, per-company counts): small, and they make the existing four-system
   demo tell a fuller story.
2. **M3-0 and M3-1** (read the sources, then the pack's master data and order to cash): the largest gap. Without a
   pack an M3 schema gives an empty plan.
3. **XL3** (document links): the piece that turns "CRM and ERP side by side" into quote to cash.
4. **SF2** (Salesforce history and forecast): funnel and forecast against actual.
5. **M3-2, M3-3, XL4 to XL7**, then the live runs (SF5, M3-6, XL8) as soon as a system that may be described is
   available.

## 5. Open questions for the founder

1. **M3 sources.** May a session be given access to Infor's public documentation, or should the M3 pack start from a
   metadata export a pilot customer provides? Until one of the two, the M3 pack cannot be written to the standard of
   the Salesforce pack.
2. **M3 landing.** Which route does the first M3 pilot use, and is it a cloud or an on-premises installation? It
   decides the column form (`OKCUNO` or `CUNO`) and whether rows arrive versioned.
3. **Which comes first**: the M3 pack (a new audience) or the document links (more value for the systems already
   there)? Section 4 puts the small link rounds first and the M3 pack second.
4. **Document links**: is a bar of 95 % and 10 distinct values right, or should a declared column (D0) be offered
   at a lower share, since integrations often fill it only for recent orders? (Answered: 95 % and 10 distinct values,
   confirmed by the owner in chat, 21 December 2026, for D0 and D1 alike. Round DL1 built them as the constants `document_links.HOLDS` and
   `MIN_DISTINCT`; an empty value does not count against the bar. Also decided in chat that day: a link is accepted
   only in the item's Decide step, not from the chat.)
5. **The company or client**: is "match within one company" acceptable as the default offer when one company holds
   nearly all matches? (Round XL2 built the counts per company with a default to confirm: Accept needs the total to
   hold and no company with 10 or more values below 95 %; a company with fewer values is listed and does not decide;
   companies are named by rank, never by code. The alternatives were the total alone, or every company. Answered:
   this rule, with the floor of 10 values and rank labels, confirmed by the owner in chat, 21 December 2026. Also
   decided that day: M3 `CUOR` and SAP `BSTNK` are compared with Salesforce's order numbers only for now, not with
   Dataverse's `ordernumber` or `quotenumber`.)
6. **Forecast**: is Salesforce's own forecast object the right start, or do the pilots keep forecast and budget in a
   spreadsheet or a planning tool? The second is the catalog's *Budget and plan* gap and a different round.
7. **Salesforce describe file**: is asking a customer's administrator to export object descriptions acceptable in a
   pilot? It is the route to custom fields and external ids without guessing.
8. **Oracle E-Business Suite and the Nordic systems**: stay as they are (a customer master each, or nothing) until
   someone asks?
9. **The rename** of the conformed-dimension rule from "M3" to "C1" in COMBINE-SOURCES.md and the code comments: yes?
10. **A real system that may be described**: any Salesforce org or M3 installation where a run can be recorded
    without naming a company? Every pack in the repository is still `proposed` for lack of one.

## 6. Sources and what was checked

### Read on Microsoft Learn, 21 December 2026

Paths under `learn.microsoft.com/en-us/`. The date is the page's ms.date.

| Claim | Page | ms.date |
| --- | --- | --- |
| Salesforce objects connector: Dataflow Gen2 source; pipeline copy and lookup; Copy job with full load, append, upsert | `fabric/data-factory/connector-salesforce-objects-overview` | 2025-07-09 |
| Copy activity reads an object by API name, a report or a SOQL query; includes deleted records on request; Bulk API 2.0 | `fabric/data-factory/connector-salesforce-copy-activity` | 2026-03-30 |
| Salesforce Service Cloud connector: pipeline and Copy job | `fabric/data-factory/connector-salesforce-service-cloud-overview` | 2025-02-11 |
| The connector list: Salesforce objects, Salesforce reports, Salesforce Service Cloud; no connector named for Infor or M3 | `fabric/data-factory/connector-overview` | 2026-10-30 |
| Power Query connector list: Salesforce Objects, Salesforce Reports; none named for Infor or M3 | `power-query/connectors/` | 2026-10-08 |
| Mirroring sources: no Salesforce and no Infor source | `fabric/mirroring/overview` | 2026-11-19 |
| Copy job: full and incremental copy, watermark and change data capture, append, merge, overwrite | `fabric/data-factory/what-is-copy-job` | 2026-09-17 |
| The M3 landing routes | see [M3-PACK-DESIGN.md](M3-PACK-DESIGN.md) | |

### Read earlier in the repository, not re-read in this round

| Claim | Where it was read |
| --- | --- |
| The 21 Salesforce objects of the pack, their fields and reference targets, among them `Account.AccountNumber`, `Account.DunsNumber`, `Account.Website`, `Product2.ProductCode`, `Product2.StockKeepingUnit`, `Product2.ExternalId`, `Order.OrderNumber`, `Order.OrderReferenceNumber`, `Order.PoNumber`, `Quote.QuoteNumber`, `User.EmployeeNumber`, `User.FederationIdentifier`, `Opportunity.IsClosed`, `IsWon`, `ForecastCategory` | Salesforce's Object Reference, round PK1, 17 November 2026 (`tests/fixtures/pk1/salesforce_reference.json`) |
| Dataverse `account.accountnumber` and the other Dataverse names of the demo | Microsoft Learn, round MLC, 2 December 2026 ([MULTI-SYSTEM-DEMO.md](MULTI-SYSTEM-DEMO.md)) |
| SAP `KNA1`, `MARA`, `VBAK`, `VBRK`, `VBRP`, `VBPA`, `LFA1` and their keys | the SAP pack's sources ([SAP.md](SAP.md)) |
| Oracle E-Business Suite names | seen in search results in round MLC, pages not opened ([MULTI-SYSTEM-DEMO.md](MULTI-SYSTEM-DEMO.md)) |

### From general knowledge, unverified in this round

Salesforce's and Infor's documentation could not be reached from this session. None of the following was checked on
a page or on rows.

| Claim | How to check |
| --- | --- |
| Every M3 table, column, key and behaviour on this page and in [M3-PACK-DESIGN.md](M3-PACK-DESIGN.md) (the table there lists them) | Infor's documentation, a metadata export, a landing |
| Salesforce `OpportunityStage` and `OpportunityHistory` hold the stage list and the stage changes | Object Reference |
| Salesforce `ForecastingItem`, `ForecastingQuota`, `ForecastingType`, `Period` hold forecasts, quotas and periods | Object Reference |
| Salesforce `CaseHistory`, `Entitlement`, `CaseMilestone`, `BusinessHours` for service levels | Object Reference |
| Salesforce's object description names reference targets and marks external-id fields | the API documentation |
| Whether a Copy job from Salesforce offers incremental copy on `SystemModstamp` | a workspace |
| SAP `KNA1.STCEG`, `STCD1`, `STCD2`, `MARA.EAN11`, `VBAK.BSTNK` | SAP's documentation; not in the SAP pack today |
| Business Central's VAT registration number, GLN and GTIN columns; Younium's product number | the Dynamics 365 pack's sources; Younium's API reference |
| M3 `OOHEAD.CUOR`, `MITPOP`, `OCUSMA.SMCD`, `OCUSMA.CORG` | as the M3 rows above |
| That CRM products are often families and ERP items stock units | experience, not a source; the counts on a real pair show it or not |
