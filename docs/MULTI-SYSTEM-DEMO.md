# Four systems, one customer: the multi-system demo and the match across sources (MLC, 2 December 2026)

Round MLC of [SMOOTH/MULTI-SOURCE-WORKLOAD.md](SMOOTH/MULTI-SOURCE-WORKLOAD.md) (backlog B-30). A synthetic company
with four systems in one lakehouse, and the rules that find which rows in them are the same customer, measured against
a known answer.

If a link is in the rows, by a shared key or identifier, the check finds it and counts it; weaker matches go to you for review.

Microsoft Dynamics 365, Dataverse, Salesforce, Infor M3 and Oracle E-Business Suite are trademarks of their owners; Krusgraph is independent and has no partnership with any of them.

**Synthetic.** Every company, person, number and address is made up: companies are named "Alpha Tools AB", "Bravo
Freight Ltd" and so on, web sites and e-mail addresses are under the reserved `.example` domain, and VAT and
organisation numbers only have the shape of real ones. Nothing was run in Fabric in this round: the counts below come
from the same SQL run on SQLite over the generated rows.

## The dataset

`fabric_backend/multi_system_demo.py` (seed 30, deterministic: plain Python on `random.Random(seed)`). One lakehouse, four
schemas, one per system, each with the system's own table and column names:

| Schema | System | Tables (rows) |
|---|---|---|
| `d365` | Dynamics 365 Sales, as Link to Fabric lands Dataverse | `account` (44), `contact` (44), `salesorder` (40), `salesorderdetail` (87) |
| `sfdc` | Salesforce, objects by API name as a Copy job lands them | `Account` (41), `Contact` (41), `Opportunity` (43), `OpportunityLineItem` (85), `Order` (18, round DL1) |
| `m3` | Infor M3, fields without the two-letter table prefix | `OCUSMA` (49), `OOHEAD` (68), `OOLINE` (146) |
| `ebs` | Oracle E-Business Suite, TCA and Order Management | `HZ_PARTIES` (32), `HZ_CUST_ACCOUNTS` (33), `OE_ORDER_HEADERS_ALL` (50), `OE_ORDER_LINES_ALL` (95) |

The story: a Nordic sales team works in Dynamics 365 and books orders in M3; a UK and German team works in Salesforce
and books in E-Business Suite; a few Nordic key accounts are in Salesforce too. 88 real companies stand behind the 167
customer rows. What ties the rows together is what a real company has:

- `d365.account.accountnumber` holds the M3 customer number (`CUNO`), typed with or without the leading zeros and with
  stray spaces;
- `sfdc.Account.AccountNumber` holds the E-Business Suite `ACCOUNT_NUMBER`;
- `sfdc.Account.M3_Customer_No__c` (a custom field) holds the M3 customer number of the Nordic key accounts;
- VAT ids in `d365.account.new_vatnumber` and `sfdc.Account.VAT_Number__c` (custom fields), `m3.OCUSMA.VRNO` and
  `ebs.HZ_PARTIES.TAX_REFERENCE`, in different formats (spaces, dashes, lower case);
- some customers share only a name (case and legal form aside) or a web site's domain.

The planted difficulties, each with what must happen (`TRAPS` in `tests/fixtures/multi_system.py`):

| Difficulty | Where | What must happen |
|---|---|---|
| Leading zeros, spaces, case | account numbers, VAT ids | found after the documented normalisation |
| An organisation number where the VAT id belongs | d365 account 12 | not found by M1 (no rule makes them equal); 12 of 13 |
| A group VAT id shared by two legal units | M3 customers 40 and 41 | d365 account 41 finds both: one-to-many, never joined |
| One customer, two CRM accounts | d365, customers 2 and 5 | many-to-one: on Accept they become one customer |
| One party, two customer accounts | E-Business Suite party 50 | its VAT id finds both accounts: never joined by M1 |
| Orphan references | d365 account 30, sfdc account 71 | counted as filled and not found |
| Overlapping number series | M3 and E-Business Suite numbers | a few equal numbers that are not the same company: findings, never links |
| A look-alike name | Kilo Foods AB (Sweden), Kilo Foods Ltd (UK) | one normalised name: a review item, never joined |
| Prospects and orphans | d365 44-47, sfdc 80-82, M3 company 200 | only in one system |
| Name only | sfdc key accounts 8 and 9 | no number and no VAT id: review items only |

**The ground truth** (which rows are the same company, and why) is in `tests/fixtures/multi_system.py`, never in the demo
tables: `truth()` reads the entity behind each row from `multi_system_demo.world()`, which the notebook never writes, and
works out the evidence of each true pair in plain Python from the documented normalisations. 91 pairs of rows from two
systems are the same company: 71 share a key or identifier, 18 share only a name or domain, 2 share nothing.

**As a notebook.** In the editor, with several schemas ticked and no links counted yet: *Dry run: Load the multi-system
demo*, then *Create the notebook* (`POST /workload/v1/multi-demo`). Krusgraph creates the notebook attached to the
lakehouse and does not run it. The notebook generates the rows with `DRY_RUN = True` and writes nothing until the person
sets it to False; it writes only the schemas `d365`, `sfdc`, `m3` and `ebs`, refuses `dbo`, `silver` and `gold`, and
replaces only tables it wrote (table property `krusgraph.demo`). Locally: `python -m fabric_backend.multi_system_demo
--ipynb multi_system_demo.ipynb`.

### Where each name was checked

| Name | Checked | Source |
|---|---|---|
| Dataverse `account`: `accountid`, `accountnumber`, `name`, `emailaddress1`, `websiteurl`, `address1_country` | verified 2 Dec 2026 | Microsoft Learn, *account table/entity reference* (power-apps/developer/data-platform/reference/entities/account) |
| Dataverse `contact`: `contactid`, `parentcustomerid`, `firstname`, `lastname`, `emailaddress1` | verified 2 Dec 2026 | Microsoft Learn, *contact table/entity reference* |
| Dataverse `salesorder`: `salesorderid`, `ordernumber`, `name`, `customerid`, `customeridtype`, `totalamount`, `datefulfilled` | verified 2 Dec 2026 | Microsoft Learn, *Order (SalesOrder) table/entity reference* (dynamics365/developer/reference/entities/salesorder, ms.date 2026-09-18) |
| Dataverse `salesorderdetail`: `salesorderdetailid`, `salesorderid`, `productid`, `quantity`, `priceperunit`, `extendedamount` | verified 2 Dec 2026 | Microsoft Learn, *Order Product (SalesOrderDetail) table/entity reference* |
| Dataverse `contact.parentcustomeridtype` | from the repository's Dynamics 365 pack (which cites Learn) | `fabric_backend/packs/dynamics365/dataverse.json` |
| `new_vatnumber` | invented custom column (publisher prefix `new_`) | not a Dataverse column |
| Salesforce `Account.Id`, `Name`, `BillingCountry`; `Contact.Id`, `AccountId`, `FirstName`, `LastName`, `Email`; `Opportunity.Id`, `AccountId`, `Name`, `StageName`, `CloseDate`, `Amount`; `OpportunityLineItem.Id`, `OpportunityId`, `Product2Id`, `Quantity`, `UnitPrice`, `TotalPrice` | from the repository's Salesforce pack and demo, which cite Salesforce's Object Reference (read 17 Nov 2026) | `fabric_backend/packs/salesforce/salesforce.json`, `fabric_backend/salesforce_demo.py` |
| Salesforce `Account.AccountNumber`, `Account.Website` | **unverified in this round**: developer.salesforce.com could not be reached from the sandbox | widely documented standard fields; to check |
| `VAT_Number__c`, `M3_Customer_No__c` | invented custom fields (`__c`) | not Salesforce fields |
| Salesforce `Order.Id`, `AccountId`, `OpportunityId`, `OrderNumber`, `OrderReferenceNumber`, `PoNumber`, `Status`, `EffectiveDate`, `TotalAmount` (round DL1) | from the repository's Salesforce pack (round PK1, Salesforce's Object Reference read 17 Nov 2026) | `fabric_backend/packs/salesforce/salesforce.json`, `tests/fixtures/pk1/salesforce_reference.json` |
| `Opportunity.M3_Order_No__c` (round DL1) | invented custom field (`__c`) | not a Salesforce field |
| Infor M3 `OOHEAD.CUOR` (the customer's order number; round DL1) | **unverified**: general knowledge, as the other M3 names | to check as above |
| Infor M3 `OCUSMA` (customer master) and `CUNO` (customer number) | seen in Infor's documentation (search results for docs.infor.com: CRS610 writes OCUSMA; Customer Number CUNO) | pages not opened |
| Infor M3 `CONO`, `CUNM`, `VRNO`, `CSCD`; `OOHEAD` (`ORNO`, `ORDT`); `OOLINE` (`PONR`, `ITNO`, `ORQT`, `SAPR`, `LNAM`) | **unverified**: widely used M3 field and table names, not confirmed on a public page in this round; the repository had no M3 names before | to check on an M3 data lake export, which also decides whether fields carry the table prefix (`OKCUNO`) |
| Oracle EBS `HZ_CUST_ACCOUNTS`: `CUST_ACCOUNT_ID` (primary key), `PARTY_ID` (to the party), `ACCOUNT_NUMBER` | seen in Oracle's documentation (search results for docs.oracle.com) | pages not opened (docs.oracle.com unreachable from the sandbox) |
| Oracle EBS `HZ_PARTIES`: `PARTY_NAME`, `TAX_REFERENCE` (the taxpayer registration, VAT, number), `URL`; `PARTY_ID` | seen in Oracle's documentation (search results) | pages not opened |
| Oracle EBS `HZ_PARTIES.COUNTRY`, `HZ_CUST_ACCOUNTS.ACCOUNT_NAME`, `STATUS` | **unverified** | to check |
| Oracle EBS `OE_ORDER_HEADERS_ALL`: `HEADER_ID`, `ORDER_NUMBER`, `ORG_ID`; `OE_ORDER_LINES_ALL`: `LINE_ID`, `HEADER_ID`, `UNIT_SELLING_PRICE` | seen in search results (secondary sources and Oracle's) | pages not opened |
| Oracle EBS `OE_ORDER_HEADERS_ALL.SOLD_TO_ORG_ID`, `ORDERED_DATE`; `OE_ORDER_LINES_ALL.LINE_NUMBER`, `INVENTORY_ITEM_ID`, `ORDERED_QUANTITY` | **unverified** | to check |

## The rules (`fabric_backend/cross_match.py`)

One customer master per schema, recognised by its table and key column names (`MASTERS`): Dataverse `account`,
Salesforce `Account`, M3 `OCUSMA`, E-Business Suite `HZ_CUST_ACCOUNTS` with its party `HZ_PARTIES` read through
`PARTY_ID`, SAP `KNA1`, Business Central `Customer`. Every candidate between two masters names its rule, the column on
each side and why; the same rule ids as COMBINE-SOURCES.md (M0-M2), plus two review rules:

| Rule | Class | Candidate | Compared after |
|---|---|---|---|
| M0 declared | key | a column naming another system and an identifier word (`M3_Customer_No__c`) -> that system's customer number | trimmed, upper case, leading zeros removed |
| M1 same identifier | key | a column on each side named as the same official identifier (VAT id: `new_vatnumber`, `VAT_Number__c`, `VRNO`, `TAX_REFERENCE`; organisation number, DUNS, GLN) | trimmed, upper case, spaces, dashes, dots and slashes removed, a two-letter country prefix removed |
| M2 key-shaped | key | a column with an identifier word (`accountnumber`, `AccountNumber`) -> another system's customer number | trimmed, upper case, leading zeros removed |
| M5 same name | review | the masters' names | lower case, punctuation and the legal form (AB, Ltd, Limited, Oy, AS, GmbH, ...) removed |
| M6 same domain | review | the masters' web site or e-mail | lower case, the domain only |

Nothing is fuzzy: each rule is fixed steps, then equality. Every candidate is counted in **one statement on one
connection** (every schema is in it): the rows on each side, how many hold a value, how many find the other side (the
overlap, each way), and how the pairs fall: one-to-one, many-to-one, one-to-many, many-to-many. Two M0/M2 candidates over
the same two columns one each way keep the one whose values are found more.

- **Accept** is offered only for a key-class candidate whose overlap holds: at least 95 % of the filled values found
  (M0, M2: the referencing side; M1: either side) and at least one pair that would join. Below that it is a finding,
  shown with its counts, never a link. The API refuses any other Accept, and the build reads only Accepts whose offer
  still holds.
- **What Accept joins:** M0 and M2, every row that finds exactly one row (one-to-one and many-to-one); M1, one-to-one
  pairs only (a VAT id can be shared by two legal units). A row that finds more than one row is never joined.
- **M5 and M6** go to the person for review, with their counts, and are never joined by a rule.
- **The shared Customer** ("Customer across d365, m3, ...") exists only once a link is accepted.

## The result on the demo (measured by `tests/test_mlc_cross_match.py`)

| Rule | From | To | Filled | Found | Overlap (from / to) | Pairs (1:1, m:1, 1:m, m:m) | Offer | Joined on Accept | True pairs found |
|---|---|---|---|---|---|---|---|---|---|
| M0 | `sfdc.Account.M3_Customer_No__c` | `m3.OCUSMA.CUNO` | 8 | 8 | 100 % / 16 % | 8 (8, 0, 0, 0) | accept | 8 | 8 of 8 |
| M1 | `d365.account.new_vatnumber` | `sfdc.Account.VAT_Number__c` | 13 | 0 | 0 % / 0 % | 0 (0, 0, 0, 0) | finding | 0 | 0 of 0 |
| M1 | `d365.account.new_vatnumber` | `m3.OCUSMA.VRNO` | 13 | 12 | 92 % / 27 % | 13 (11, 0, 2, 0) | finding | 0 | 12 of 13 |
| M1 | `d365.account.new_vatnumber` | `ebs.HZ_PARTIES.TAX_REFERENCE` | 13 | 0 | 0 % / 0 % | 0 (0, 0, 0, 0) | finding | 0 | 0 of 0 |
| M1 | `sfdc.Account.VAT_Number__c` | `m3.OCUSMA.VRNO` | 14 | 0 | 0 % / 0 % | 0 (0, 0, 0, 0) | finding | 0 | 0 of 0 |
| M1 | `sfdc.Account.VAT_Number__c` | `ebs.HZ_PARTIES.TAX_REFERENCE` | 14 | 14 | 100 % / 45 % | 15 (13, 0, 2, 0) | accept | 13 | 15 of 15 |
| M1 | `m3.OCUSMA.VRNO` | `ebs.HZ_PARTIES.TAX_REFERENCE` | 49 | 0 | 0 % / 0 % | 0 (0, 0, 0, 0) | finding | 0 | 0 of 0 |
| M2 | `d365.account.accountnumber` | `m3.OCUSMA.CUNO` | 35 | 34 | 97 % / 65 % | 34 (30, 4, 0, 0) | accept | 34 | 34 of 34 |
| M2 | `sfdc.Account.AccountNumber` | `d365.account.accountnumber` | 26 | 1 | 4 % / 3 % | 1 (1, 0, 0, 0) | finding | 0 | 0 of 1 |
| M2 | `sfdc.Account.AccountNumber` | `m3.OCUSMA.CUNO` | 26 | 4 | 15 % / 8 % | 4 (4, 0, 0, 0) | finding | 0 | 0 of 4 |
| M2 | `sfdc.Account.AccountNumber` | `ebs.HZ_CUST_ACCOUNTS.ACCOUNT_NUMBER` | 26 | 25 | 96 % / 76 % | 25 (25, 0, 0, 0) | accept | 25 | 25 of 25 |
| M2 | `ebs.HZ_CUST_ACCOUNTS.ACCOUNT_NUMBER` | `d365.account.accountnumber` | 33 | 1 | 3 % / 3 % | 1 (1, 0, 0, 0) | finding | 0 | 0 of 1 |
| M2 | `ebs.HZ_CUST_ACCOUNTS.ACCOUNT_NUMBER` | `m3.OCUSMA.CUNO` | 33 | 4 | 12 % / 8 % | 4 (4, 0, 0, 0) | finding | 0 | 0 of 4 |
| M5 | `d365.account.name` | `sfdc.Account.Name` | 44 | 11 | 25 % / 27 % | 11 (11, 0, 0, 0) | review | 0 | 10 of 11 |
| M5 | `d365.account.name` | `m3.OCUSMA.CUNM` | 44 | 38 | 86 % / 78 % | 38 (38, 0, 0, 0) | review | 0 | 38 of 38 |
| M5 | `d365.account.name` | `ebs.HZ_PARTIES.PARTY_NAME` | 44 | 1 | 2 % / 3 % | 1 (1, 0, 0, 0) | review | 0 | 0 of 1 |
| M5 | `sfdc.Account.Name` | `m3.OCUSMA.CUNM` | 41 | 11 | 27 % / 22 % | 11 (11, 0, 0, 0) | review | 0 | 10 of 11 |
| M5 | `sfdc.Account.Name` | `ebs.HZ_PARTIES.PARTY_NAME` | 41 | 28 | 68 % / 88 % | 29 (27, 0, 2, 0) | review | 0 | 29 of 29 |
| M5 | `m3.OCUSMA.CUNM` | `ebs.HZ_PARTIES.PARTY_NAME` | 49 | 1 | 2 % / 3 % | 1 (1, 0, 0, 0) | review | 0 | 0 of 1 |
| M6 | `d365.account.websiteurl` | `sfdc.Account.Website` | 21 | 3 | 14 % / 11 % | 3 (3, 0, 0, 0) | review | 0 | 3 of 3 |
| M6 | `d365.account.websiteurl` | `ebs.HZ_PARTIES.URL` | 21 | 0 | 0 % / 0 % | 0 (0, 0, 0, 0) | review | 0 | 0 of 0 |
| M6 | `sfdc.Account.Website` | `ebs.HZ_PARTIES.URL` | 28 | 9 | 32 % / 41 % | 9 (9, 0, 0, 0) | review | 0 | 9 of 9 |

Against the ground truth:

| Measure | Result |
|---|---|
| True pairs that share a key or identifier, found by the candidate of that rule and those columns (recall, key classes) | **71 of 71** (100 %) |
| Pairs that Accept would join that are not the same company (false links offered for Accept) | **0 of 80** (precision 100 % at Accept: 8 + 13 + 34 + 25 pairs) |
| Candidates offered for Accept | 4: M0 `M3_Customer_No__c`, M1 Salesforce VAT id against E-Business Suite, M2 `accountnumber` against M3, M2 `AccountNumber` against E-Business Suite |
| Findings (below 95 %, shown with counts, never links) | 9, including the 10 coincidental number matches (0 true) and the VAT-id match with the organisation number and the group VAT id (12 of 13 true, 92 %) |
| Review items (names and domains), pairs found | 103 pairs in 9 candidates, 99 the same company; the 4 that are not are Kilo Foods AB and Kilo Foods Ltd, seen from four sides |
| True pairs with only a name or domain in common | 18, all reached only through review |
| True pairs with no evidence in the rows | 2 (a second "Region North" account against a Salesforce key account): no rule can find them, said |
| The conformed gold from the 4 accepted links | 167 source rows, each with exactly one `customer_key`; 99 customers for 88 real companies, none holding two companies; the 11 extra are companies whose only evidence is a finding or a review item |

## Check, Decide and the dry run in the editor

- **Check** (`POST /workload/v1/check` on a plan of several schemas) counts the candidates on the same connection as the
  keys and links, within what is left of `max_items` (at most 30 statements), and answers `matches`: one line ("4
  systems with customers. 4 links to accept, 9 findings, 9 for review."), the wording above, and one card per candidate
  with its rule, columns, counts and warnings. Counts only: no row value is in any answer.
- **The review file** keeps them as `matches` beside `items` (the key and link counts stay as they were), with the
  person's decision on each; a later Check keeps an Accept only while the rows still hold it.
- **Decide** shows a card per match: *Accept the link* only where the overlap holds, *Keep them apart* on every card,
  *Undo*. `POST /workload/v1/review` with a decision `match:...` refuses an Accept below 95 % or on a review item.
- **The dry run** (`POST /workload/v1/build`) answers `shared_customer`: without an accepted link, "Each system is built
  apart"; with one, the shared Customer, the gold it builds (`gold.xref_customer`, `gold.dim_customer` with
  `source_system`, each system's order headers and, since MLC2, order lines re-keyed to `customer_key`), the model's tables (each fact related to
  `dim_customer` only) and the ontology's entity type `Customer` bound to `gold.dim_customer`, all from the accepted
  links only. Rows joined by accepted links share a key transitively (label propagation over the accepted pairs, eight
  steps, checked by one more: `settled`).

## Create builds the shared customer (MLC2, 2 December 2026)

Round MLC2 makes Create build what the dry run shows, from the accepted links only, through the same generators as
every build (gold notebook, pipeline, semantic model, ontology, `verify_build`). It applies when the build has a gold
step (Gold views or the Pipeline); without one, the dry run says "Create builds each system apart" and why.

- **The gold notebook** (the Gold views output and the pipeline's gold step are the same notebook) builds, after the
  gold views and as Delta tables in the gold schema: `xref_customer`, `dim_customer` (one row per customer,
  `customer_key`, `source_system`, the name, `systems` and a row count per system) and each system's order headers and
  order lines with `customer_key` (`fact_<schema>_<table>`). A header takes its customer's key; a line takes its
  header's. Both joins go through one row per key (`COUNT(DISTINCT customer_key) = 1`), so an order row is never
  repeated, and a reference that finds several keys gets none. The setup cell's guard checks every one of these names
  before anything is created, and each is marked as the notebook's (`krusgraph.gold`). The last cell counts four rules
  and fails the run on any count above 0: a source customer with two keys, a key that is two rows of `dim_customer`, a
  key that did not settle, an order table with another number of rows than its source.
- **The semantic model** on gold leaves out the systems' customer masters, order headers and order lines and reads the
  conformed tables instead: `dim_customer` (a dimension keyed on `customer_key`) and each re-keyed order table (a fact),
  each related to `dim_customer` only, never to another order table, in one data product "Customers across systems".
- **The ontology** has the entity type Customer bound to `gold.dim_customer` (key `customer_key`), and each order
  header and line entity type bound to its re-keyed gold table and related to Customer. Each system's own customer
  table stays an entity type of its own.
- **Survivorship** stays "first system in schema order", now named in the dry run (`survivorship`) and the notebook.
- **A row that matches several rows is never joined**, and the dry run (`never_joined`) and the notebook say it from the
  counts the person accepted: "1 Salesforce customer matches more than one Oracle E-Business Suite customer: never
  joined."
- **`verify_build`** compares the gold notebook in Fabric with the dry run, as for every notebook, and reads the built
  gold back on the SQL endpoint (counts only): every table there, each master's rows in `xref_customer` once, and the
  four rules at 0 (`cross_match.readback`). Not built yet is said as not checked.
- **The editor** says each recognised system by its name (the name cross_match.py recognised the customer master by;
  an unknown schema keeps its own name): "Customer across Dynamics 365, Salesforce, Infor M3 and Oracle E-Business
  Suite". The Check and Decide lines are at outcome level ("34 of 35 Dynamics 365 customers found in Infor M3 (97 %),
  by customer number. Accept is offered."); the columns and the engine's counted evidence are under "The counts".

Measured on the four-system fixture with the 4 links accepted, the gold built on SQLite (`tests/test_mlc2_shared_customer.py`):

| Measure | Result |
|---|---|
| Customer keys | 99, exactly one per group of rows the accepted links join (union-find over the joined pairs, in Python) |
| Keys that hold two companies | 0 |
| Crosswalk rows | 167, every customer row of the four systems once |
| Order headers / lines with their source's row count | 40 / 87 (Dynamics 365), 43 / 85 (Salesforce), 68 / 146 (Infor M3), 50 / 95 (E-Business Suite): none lost, none doubled |
| Orders without a key | 2 Salesforce opportunities and 3 M3 orders whose customer reference finds no customer row (the planted orphans) |
| Totals per customer | equal to the sum of the source orders and lines of that customer's rows, per system; the grand totals equal the source tables' |
| Rows never joined | the one Salesforce account whose VAT id finds two E-Business Suite accounts (one party, two accounts) |
| Accepting nothing | every output's dry-run answer identical to a review with no links counted |

## Document links (round DL1, 21 December 2026)

Round DL1 added the documents an integration links (`fabric_backend/document_links.py`, rules D0 and D1 of
[XSYS1-DESIGN.md](XSYS1-DESIGN.md) section 3.4). Planted without a random draw, after every earlier row, so the rows
above are unchanged:

- `sfdc.Order` (18 rows): the Nordic key accounts order through Salesforce; an integration created each of their 15
  M3 orders (company 100) from a Salesforce order and wrote the M3 order number back to `OrderReferenceNumber`, some
  with a stray space or a leading zero; 3 draft orders are not in M3 yet and have no reference. `PoNumber` holds the
  customer's own purchase order number in 7 rows, never an ERP number. `TotalAmount` is the sum of the M3 order's lines.
- `m3.OOHEAD.CUOR`: the Salesforce order number on those 15 orders, a customer's own number on 27 others, empty on the
  rest.
- `sfdc.Opportunity.M3_Order_No__c`: the M3 order of 4 won opportunities.

Measured by `tests/test_dl1_document_links.py`: six candidates, one offered.

| Candidate | Rule | Distinct values | Found once | Offer |
|---|---|---|---|---|
| `sfdc.Order.OrderReferenceNumber` -> `m3.OOHEAD.ORNO` | D1 | 15 | 15 (100 %) | accept; bridge `gold.link_sfdc_order_m3_order` |
| `sfdc.Opportunity.M3_Order_No__c` -> `m3.OOHEAD.ORNO` | D0 | 4 | 4 (100 %) | finding: fewer than 10 values |
| `m3.OOHEAD.CUOR` -> `sfdc.Order.OrderNumber` | D1 | 42 | 15 (36 %) | finding |
| `sfdc.Order.OrderReferenceNumber` -> `ebs.OE_ORDER_HEADERS_ALL.ORDER_NUMBER` | D1 | 15 | 0 | finding |
| `sfdc.Order.PoNumber` -> `m3.OOHEAD.ORNO` and -> `ebs.OE_ORDER_HEADERS_ALL.ORDER_NUMBER` | D1 | 7 | 0 | finding |

Accepted, the bridge holds 15 rows, one per linked Salesforce order, and the Salesforce orders' amount summed through
it equals their own total. The ambiguous case (one number in two M3 companies) and the edges of the bar are planted in
the test's own small fixtures, not in the demo.

Round XL2 counts the two candidates into `m3.OOHEAD` per company (`CONO`) as well, in one more statement each: the demo's
M3 orders are all in one company, so the D1 candidate has one company line (15 of 15 values found there find exactly
one document; holds) and Accept stays offered; the D0 candidate's 4 values are listed as too few to judge alone. A
company below the bar while the total holds, and SAP's client, are planted in `tests/test_xl2_company_counts.py`.

Round DL2: the semantic model's dry run on the gold views has the bridge as a table with no measure, related
`link_sfdc_order_m3_order.from_Id` -> `sfdc_Order.Id` (many to one, filter one way, from the order into the bridge).
Round CK1: with the row profile on, as Check plans, K6 keys `OOHEAD` by `CONO` + `ORNO` (a leading company column that
repeats is part of the key) and R6 links `OOLINE` to it, so `OOHEAD` is a gold view of the model and the M3 side relates
too: `link_sfdc_order_m3_order.to_key` -> `m3_OOHEAD.CONO_ORNO_key` (many to one, filter one way). Before CK1 the M3
side was listed as not related, because `OOHEAD` had no plan key. Every other measure and relationship of the model is
the same as without the bridge (`tests/test_dl2_bridge_model.py`).

## The source cards' masters and a fifth schema (round XSRC1, 27 December 2026)

Behind the operator switch `KRUSGRAPH_CARD_MASTERS` (off by default; off, every answer is the same as before):

- **The cards' customer masters.** `cross_match.sides` also reads the customer master the source cards name in their
  `match` (`fabric_backend/sources/*.json`): Fortnox `customers`, HubSpot `companies` and Dynamics 365 Finance and
  Supply Chain `CustTable`, through `fabric_backend/card_masters.py`. A card's master is taken only when its table and
  every column the card names for it are there. The rules are the same (M0, M1, M2, M5, M6) and so is the bar. HubSpot's
  `hs_object_id` is HubSpot's own row id, so no key candidate points at it. ingest_plan_draft names the same candidates
  on the cards before anything has landed (`tests/test_src2_ingest_plan.py` compares them, rule and column for each
  pair of cards). A link is always proposed and counted, never assumed.
- **Business Central's orders.** `SALES_HEADER` (through `SELL_TO_CUSTOMER_NO`) and its `SALES_LINE` are Business
  Central's order facts, re-keyed to `customer_key` once a link is accepted. Sales Header holds quotes, orders,
  invoices and credit memos told apart by `DOCUMENT_TYPE`; the re-keyed table keeps the column and nothing sums across it.
- **Business Central's documents.** `SALES_HEADER` (an order, key `DOCUMENT_TYPE` + `NO`) and `SALES_INVOICE_HEADER`
  (an invoice, key `NO`) are document headers for D0 and D1, with the same bar. `NO` is unique only within a document
  type, so a quote and an order with one number are a duplicated number and take Accept away.

- **A VAT number under its long name** (round E2E1). `VAT_REGISTRATION_NO` is compared as a VAT number (M1) with the
  switch on.

The field names are on Learn's base application table reference (Sales Header (36), Sales Line (37), Sales Invoice
Header (112), ms.date 2024-10-01, read 27 December 2026):
https://learn.microsoft.com/en-us/dynamics365/business-central/application/base-application/table/microsoft.sales.document.sales-header,
https://learn.microsoft.com/en-us/dynamics365/business-central/application/base-application/table/microsoft.sales.document.sales-line and
https://learn.microsoft.com/en-us/dynamics365/business-central/application/base-application/table/microsoft.sales.history.sales-invoice-header.
The table and column spelling (`SALES_HEADER`, `SELL_TO_CUSTOMER_NO`) and the keys are the Dynamics 365 pack's; the
keys are from Microsoft's AL source, since the Learn pages do not show them. How Business Central's mirror names tables,
columns and the company column is not documented on the pages read, so the company column is left out.

**The fifth schema, `fortnox`,** is asked for by name: `multi_system_demo.tables(schemas=multi_system_demo.FIVE)` and
`notebook_cells(schemas=FIVE)`. The four schemas, their rows and their notebook are unchanged. A Swedish subsidiary keeps
its books in Fortnox; `fortnox.customers` has only the columns the Fortnox card names (`CustomerNumber`, `Name`,
`OrganisationNumber`, `VATNumber`, `Email`; the card marks the field names as not read again on Fortnox's page). The
known answer, measured by `tests/test_mlc_cross_match.py` with the switch on (20 rows, 14 candidates with Fortnox):

| Planted | Candidate | What happens |
|---|---|---|
| The VAT id in three spellings | M1 `m3.OCUSMA.VRNO` -> `fortnox.customers.VATNumber` | 18 of 18 Fortnox values found: offered for Accept; 16 pairs joined, each the same company |
| Customer 9 twice in Fortnox (one organisation number, two customer cards) | the same M1 | 2 one-to-many pairs, said as a warning, never joined |
| Fortnox's own numbers start at 100100, like M3 company 100's, in another order | M2 `d365.account.accountnumber` -> `fortnox.customers.CustomerNumber` | 22 of 35 found (63 %): a finding, never offered; none of the pairs is the same company |
| Kilo Foods AB in Fortnox, Kilo Foods Ltd in E-Business Suite | M5 `ebs.HZ_PARTIES.PARTY_NAME` ~ `fortnox.customers.Name` | 1 pair, review only; not the same company |
| Dynamics 365's organisation number and group VAT id | M1 `d365.account.new_vatnumber` -> `fortnox.customers.VATNumber` | 11 of 13 found: a finding |

With five schemas a plan has 36 candidates, more than one Check counts (`MAX_COUNTED`, 30): the last ones are named
"not counted". The test counts all of them.

## Not done in this round

- **Run in Fabric.** Nothing was run on Spark or on the SQL analytics endpoint: the SQL was run on SQLite, the
  notebook's cells are compiled, not run. Create was tested with Fabric's item writes recorded by a double.
- **The chat's start card** still uses combine.py (two sources, packs); cross_match.py is the editor's.
- **The names marked unverified** above: to check on public pages or a real export before they are claimed.
- **Survivorship** beyond "the first system in the schema order with a row names the customer".
- **The re-keyed order tables in the model** relate to `dim_customer` only; their links to other tables (products,
  contacts) are not in the model, and the systems' contacts lose their link to a customer master the model leaves out.
- **Products and other shared entities** (only the customer is shared).

## Products and suppliers across systems (round XL1, 27 December 2026)

Behind the operator switch `KRUSGRAPH_CONCEPT_MASTERS` (off by default; off, every answer is the same as before), the
match across systems has two more concepts besides the customer: the product and the supplier. They go through the
customer's own code (`cross_match.sides`, `candidates`, `count`, `decide`, `gold_sql` with `concept="product"` or
`"supplier"`), with the same rules (M0, M1, M2, M5, M6), the same bar (95 %) and the same rule for what Accept joins.
The masters are listed in `fabric_backend/concept_masters.py`, with the knowledge packs' table and key names:

| Concept | Masters |
|---|---|
| product | SAP `MARA`, Business Central `ITEM`, Infor M3 `MITMAS`, Salesforce `Product2`, Dataverse `product`; from the source cards Fortnox `articles`, HubSpot `products`, Finance and Supply Chain `InventTable` |
| supplier | SAP `LFA1`, Business Central `VENDOR`, Infor M3 `CIDMAS` (no source card names a supplier object, Fortnox's included) |

The M3 names (`MITMAS`, `CIDMAS` and their columns) are from [M3-PACK-DESIGN.md](M3-PACK-DESIGN.md): general
knowledge, unverified, since M3 has no pack.

**GTIN under M1.** For products, M1 reads a column named as a GTIN (`GTIN`, `EAN11`, `UniversalProductCode`, `EAN`,
`UPC`). The value is trimmed, spaces and dashes are removed, a GTIN-8, -12 or -13 is padded with zeros to 14 digits,
and the GS1 check digit is checked (from the right, the digits before the check digit weighted 3, 1, 3, ...; the check
digit makes the sum a multiple of 10). A value of another length, with a letter, or with a wrong check digit never
pairs: it is counted on its side and shown on the card as a finding ("1 bc.ITEM value fails the GS1 check digit: a
finding, never a match"). It still counts as a filled value, so many of them take the offer away.

**Suppliers under M1** read the customer's identifiers (VAT id, organisation number, DUNS, GLN) and Business Central's
`VAT_REGISTRATION_NO`. The customer's word list is not changed.

**The demo's supply extension** (`multi_system_demo.SUPPLY`, asked for by name; the four schemas and their notebook are
unchanged): M3's `CIDMAS` in `m3`, and two more schemas, `sap` (`LFA1`, `MARA`) and `bc` (`VENDOR`, `ITEM`). The known
answer is in the generator's world, never written. What the count shows on it:

| Candidate | Rule | Offer | Why |
|---|---|---|---|
| `m3.CIDMAS.VRNO` = `sap.LFA1.STCEG` | M1 | Accept | every M3 supplier is an SAP supplier by VAT id, in three spellings |
| `CIDMAS.VRNO` = `VENDOR.VAT_REGISTRATION_NO`, `LFA1.STCEG` = `VENDOR.VAT_REGISTRATION_NO` | M1 | Accept | every Business Central supplier is in M3 and SAP |
| `bc.VENDOR.OUR_ACCOUNT_NO` -> `m3.CIDMAS.SUNO` | M2 | finding | the number series overlap: 5 of 8 equal by coincidence, each two different companies |
| `bc.VENDOR.OUR_ACCOUNT_NO` -> `sap.LFA1.LIFNR` | M2 | finding | 0 of 8 |
| the three name pairs | M5 | review | Lima Steel AB (M3) and Lima Steel GmbH (SAP) are two companies with one name |
| `sap.MARA.EAN11` = `bc.ITEM.GTIN` | M1 (GTIN) | Accept | 40 of 41 SAP products found; GTIN-8, -12, -13 and -14 and dashes compare equal |

The duplicates are a warning and never joined: M3 has supplier 3 twice (one VAT id, two supplier numbers), and SAP has
one GTIN on two material numbers. One Business Central item has a typo in its GTIN: the check digit fails, it is a
finding, never a match.

**What Accept builds.** As for the customer: `gold.xref_supplier` and `gold.dim_supplier` (`supplier_key`), and
`gold.xref_product` and `gold.dim_product` (`product_key`), from the accepted links only, with the same three checks
in the gold notebook (`gold.concept_cells`). No fact is re-keyed to them in this round. The ontology gets `Supplier`
and `Product` as shared entity types bound to the dimension, only when a match of that concept is accepted, and not
when the plan already has a table of that name (`ontology.with_concepts`). The Krusgraph item shows the cards beside the
customer's in Check and Decide; Accept is the same tap. Tested on synthetic rows only
(`tests/test_xl1_concept_masters.py`).

SAP, Business Central, Infor M3, Salesforce, Dataverse, Fortnox and HubSpot are trademarks of their owners; Krusgraph
is independent and has no partnership with any of them.

One synthetic company followed through seven sources, with planted errors and a known answer:
[EXAMPLE-ONE-COMPANY.md](EXAMPLE-ONE-COMPANY.md) (round E2E1). A second one, with SAP, Dynamics 365 and a database of its
own: [EXAMPLE-SECOND-COMPANY.md](EXAMPLE-SECOND-COMPANY.md) (round E2E2).
