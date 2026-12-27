# Source cards 2: seven more systems

*Written 27 December 2026, round CARD2.*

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
| `superoffice` | SuperOffice CRM | I7: the REST Web API, by a notebook or a tool you have. Not in Fabric's [connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) | `Contact`: `ContactId` (its own row id), `Name`, M1 on `OrgNr` | – | The vendor's documentation source on GitHub (read in full) |
| `pipedrive` | Pipedrive | I7: the REST API. Not in the connector overview | `organizations`: `id` (its own row id), `name`; no organisation number field, so M5 only | – | The vendor's own API client (read in full) |
| `visma_net` | Visma.net ERP | I7: the REST API. Not in the connector overview | `customer`: `number`, `name`, M1 on `corporateId`, `vatRegistrationId` and `gln` | `inventory`: `inventoryNumber` | A third party's copy of the vendor's Swagger, version 9.66.02.1023 (read in full, **unverified**) |
| `spiris` | Spiris (Visma eEkonomi, eAccounting) | I7: the REST API v2. Not in the connector overview | `customers`: `CustomerNumber`, `Name`, M1 on `CorporateIdentityNumber`, `VatNumber` and `GLN`, M6 on `WwwAddress` | `articles`: `Number` | A third party's API client generated from the vendor's Swagger (read in full, **unverified**) |
| `visma_business` | Visma Business (on premises) | I4: [mirroring for SQL Server](https://learn.microsoft.com/en-us/fabric/mirroring/sql-server) (2016-2022 with change data capture through a gateway; 2025 with Azure Arc), or I5: Copy job | `Actor`: `CustNo`, `Nm` | – | A search engine's summary of a third party's integration guide (**unverified**); no table reference from the vendor was found |
| `shopify` | Shopify | I7: the Admin API. Not in the connector overview | `customers`: `id` (its own row id); no name or identifier is matched, since a web shop's customers are mostly people | `variants`: `sku` | The vendor's own API library, REST resources of version 2026-07 (read in full) |
| `netsuite` | Oracle NetSuite | **Third party only**: no connector and no mirroring on Learn; Learn's [open mirroring ecosystem page](https://learn.microsoft.com/en-us/fabric/mirroring/open-mirroring-partners-ecosystem) names a third-party tool that reads NetSuite. Without one: I8, a file export | none: no field name was read | – | Not read: the Records Catalog on docs.oracle.com was not reachable from this session |

Each card's facts give the address and the read date. A fact read as `vendor_file` was read in a file the vendor
publishes itself; `third_party_file` in a third party's copy or generated client, and is always `unverified`, as are
`search_summary` and `general` (see [INGEST-PLAN.md](INGEST-PLAN.md)). A test checks that every column a card names is
in the text of one of its facts.

## What the switch adds to matching

- **Columns that must be there.** A card's `match` or object may name `require_columns`. A table is taken as that
  system's master only when it also has them, so a generic `customers` or `organizations` table from another system
  is not read as Shopify's or Pipedrive's.
- **Two more names for M1.** Spiris's `CorporateIdentityNumber` is read as an organisation number and Visma.net's
  `vatRegistrationId` as a VAT id. With them, M1 pairs SuperOffice `OrgNr`, Spiris `CorporateIdentityNumber`, Visma.net
  `corporateId` and Fortnox `OrganisationNumber`. With `KRUSGRAPH_ID_CHECKS` on, the check digit is checked as for
  the others ([ID-CHECKS.md](ID-CHECKS.md)).
- **A product number.** An object may name its `number` (Shopify's `sku`, Spiris's `Number`) for the product match.

## Traps the cards say

- SuperOffice describes `OrgNr` as "VAT number or similar": one company may hold a VAT id and another an organisation
  number in it.
- Visma Business keeps customers and suppliers in one table, `Actor`: rows with `CustNo` zero are suppliers. `Ord`
  holds more than sales orders (`TrTp`). Every name on this card is from third parties: read your own schema first.
- On a Visma.net supplier, `corporateId` is described as a national insurance number: for a sole trader that is a
  person's identity number. Suppliers are not read in this round.
- A Spiris customer with `IsPrivatePerson` true is a person.
- Shopify's barcode is on the variant and is free text; rule M1 does not read it as a GTIN.

## Not in this round

- Suppliers as a concept from these cards (the ingest plan has no supplier role yet), Shopify orders, and an
  organisation number in Visma Business or Pipedrive (no public name was read).
- Anything run against the systems or against Fabric: see [LIVE-TEST.md](LIVE-TEST.md).
