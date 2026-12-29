# Source cards 2: seven more systems

*Written 27 December 2026, round CARD2; deepened 28 December 2026, round SYSPAGE2. Each system has a page of its own with its
traps and an example: [Shopify](systems/SHOPIFY.md), [Pipedrive](systems/PIPEDRIVE.md), [SuperOffice](systems/SUPEROFFICE.md),
[Visma.net](systems/VISMA-NET.md), [Spiris](systems/SPIRIS.md), [Visma Business](systems/VISMA-BUSINESS.md) and
[NetSuite](systems/NETSUITE.md).*

Seven source cards in `fabric_backend/sources/cards2/`, read only with the operator switch
`KRUSGRAPH_SOURCE_CARDS2=1` (off by default; off, every answer is the same as before, byte for byte). A source card
says which objects a system has, how they reach Fabric and what each route needs first; the format and the route rules
I1-I8 are in [INGEST-PLAN.md](INGEST-PLAN.md). With the switch on:

- `ingest_plan_draft` knows the seven systems by name and names their customer candidates before anything has landed;
- with `KRUSGRAPH_CARD_MASTERS` also on, the match across systems reads each card's customer master once its table has
  landed ([MULTI-SYSTEM-DEMO.md](MULTI-SYSTEM-DEMO.md)), with the rules M0, M1, M2, M5 and M6 as they are;
- with `KRUSGRAPH_CONCEPT_MASTERS` also on, it reads the product masters of Shopify, Spiris and Visma.net;
- the columns each card names as personal data are flagged as the name rules' findings are, and so masked where
  values would reach an answer (`sample_rows`), even where the name says nothing to the rules (Visma.net's
  `mainContact`).

A link between two systems is always proposed and counted on the rows, never assumed. Krusgraph calls none of these
systems' APIs and creates no connection, notebook or mirrored database here.

## The cards

| Card | System | Path into Fabric | Customer master (`match`) | Product master | Sources of the field names |
|---|---|---|---|---|---|
| `superoffice` | SuperOffice CRM | I7: the REST Web API, by a notebook or a tool you have. Not in Fabric's [connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview). An installation of your own on SQL Server: I4 or I5 | `Contact`: `ContactId` (its own row id), `Name`, M1 on `OrgNr`; in the database `contact`: `contact_id`, `name`, `orgNr` | – | The vendor's documentation source on GitHub, its npm and NuGet packages and the database dictionary in one of them |
| `pipedrive` | Pipedrive | I7: the REST API. Not in the connector overview | `organizations`: `id` (its own row id), `name`; no organisation number field, so M5 only | `products`: `code` | The vendor's own API clients, API v1 and v2 |
| `visma_net` | Visma.net ERP | I7: the REST API. Not in the connector overview | `customer`: `number`, `name`, M1 on `corporateId`, `vatRegistrationId` and `gln` | `inventory`: `inventoryNumber` | A third party's copy of the vendor's Swagger, version 9.66.02.1023 (read in full, **unverified**) |
| `spiris` | Spiris (Visma eEkonomi, eAccounting) | I7: the REST API v2. Not in the connector overview | `customers`: `CustomerNumber`, `Name`, M1 on `CorporateIdentityNumber`, `VatNumber` and `GLN`, M6 on `WwwAddress` | `articles`: `Number` | A third party's API client generated from the vendor's Swagger (read in full, **unverified**) |
| `visma_business` | Visma Business (on premises) | I4: [mirroring for SQL Server](https://learn.microsoft.com/en-us/fabric/mirroring/sql-server) (2016-2022 with change data capture through a gateway; 2025 with Azure Arc), or I5: Copy job | `Actor`: `CustNo`, `Nm` | – | A search engine's summary of a third party's integration guide (**unverified**); no table reference from the vendor and no package that names a table was found |
| `shopify` | Shopify | I7: the Admin API. Not in the connector overview | `customers`: `id` (its own row id); no name or identifier is matched, since a web shop's customers are mostly people | `variants`: `sku` | The vendor's own API library, REST resources of version 2026-07, and its GraphQL schema of version 2026-10 |
| `netsuite` | Oracle NetSuite | **Third party only**: no connector and no mirroring on Learn; Learn's [open mirroring ecosystem page](https://learn.microsoft.com/en-us/fabric/mirroring/open-mirroring-partners-ecosystem) names a third-party tool that reads NetSuite. Without one: I8, a file export | none: no field name was read in Oracle's own text | – | Third parties' open packages name some tables (**unverified**, in the facts only); the field names are in the Records Catalog on docs.oracle.com |

Each card's facts give the address and the read date. A fact read as `vendor_file` was read in a file the vendor
publishes itself; `third_party_file` in a third party's copy or generated client, and is always `unverified`, as are
`search_summary` and `general` (see [INGEST-PLAN.md](INGEST-PLAN.md)). A test checks that every column a card names is
in the text of one of its facts.

## What the switch adds to matching

- **Columns that must be there.** A card's `match` or object may name `require_columns`. A table is taken as that
  system's master only when it also has them, so a generic `customers` or `organizations` table from another system
  is not read as Shopify's or Pipedrive's.
- **A second way in.** A card may name the same customer by the names of a second way in (`match_also`): SuperOffice's own
  database next to its API.
- **Three more names for M1.** Spiris's `CorporateIdentityNumber` is read as an organisation number and Visma.net's
  `vatRegistrationId` as a VAT id; Spiris's `EdiGlnNumber` is a GLN. With them, M1 pairs SuperOffice `OrgNr`, Spiris `CorporateIdentityNumber`, Visma.net
  `corporateId` and Fortnox `OrganisationNumber`. With `KRUSGRAPH_ID_CHECKS` on, the check digit is checked as for
  the others ([ID-CHECKS.md](ID-CHECKS.md)).
- **A product number.** An object may name its `number` (Shopify's `sku`, Spiris's `Number`, Pipedrive's `code`) for the product match.

## Traps the cards say

- SuperOffice describes `OrgNr` as "VAT number or similar": one company may hold a VAT id and another an organisation
  number in it.
- Visma Business keeps customers and suppliers in one table, `Actor`: rows with `CustNo` zero are suppliers. `Ord`
  holds more than sales orders (`TrTp`). Every name on this card is from third parties: read your own schema first.
- On a Visma.net supplier, `corporateId` is described as a national insurance number: for a sole trader that is a
  person's identity number. Suppliers are not read in this round.
- A Spiris customer with `IsPrivatePerson` true is a person.
- Shopify's barcode is on the variant and is free text; rule M1 does not read it as a GTIN.

## What SYSPAGE2 changed

- **Pipedrive's organisation is read from API v2 too.** The card asked for `people_count` and `open_deals_count`, which a v2
  organisation does not have, so a table landed from v2 was not recognised. It now asks for columns both versions have.
- **Orders, sales and invoices.** Shopify's orders and lines, SuperOffice's sales, Pipedrive's deal lines and products, and
  Visma.net's and Spiris's invoices are on the cards, with the traps that make their sums wrong.
- **What third parties say keeps its mark.** Visma.net, Spiris, Visma Business and NetSuite stay `unverified`.

## Not in this round

- Suppliers as a concept from these cards (the ingest plan has no supplier role yet), and an
  organisation number in Visma Business or Pipedrive (no public name was read).
- Anything run against the systems or against Fabric: see [LIVE-TEST.md](LIVE-TEST.md).
