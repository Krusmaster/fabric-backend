# Open registers as a reference (round REG1, 27 December 2026)

Behind the operator switch `KRUSGRAPH_REGISTERS` (off by default; with it off every answer is byte for byte as
before). Code: `fabric_backend/reference.py`, called at the end of `cross_match.count`; the source cards are in
`fabric_backend/sources/registers/`. Tests: `tests/test_reg1_registers.py`. Not yet tried live.

## What changes with the switch on

- **The customer loads the register.** GLEIF's Golden Copy (LEI records and relationship records) and the
  Brønnøysund Register Centre's file of entities in Enhetsregisteret are files the customer downloads from the
  register and loads into their own lakehouse (route I8). Krusgraph calls no register, downloads nothing and
  distributes nothing; it reads the loaded table and counts.
- **A register table is recognised by its columns**, wherever it lies in the plan (see the tables below). It is never a
  customer master, so it adds no side and no candidate.
- **Evidence on an existing M1 candidate.** On an M1 candidate on an LEI or an organisation number that cross_match has
  counted, one statement per side looks the values up in the register after IDCHK1's checks:
  - a value whose check digit fails is not looked up;
  - a value in the register is confirmed with its status ("4 of 5 sap.KNA1 values looked up are in the register
    (1 ANNULLED, 2 ISSUED, 1 LAPSED)");
  - a value the register does not have is a finding ("1 sap.KNA1 value is not in the register file you loaded: a
    finding"), and so is an LEI whose registration is RETIRED, ANNULLED or DUPLICATE;
  - in Enhetsregisteret only values with the Norwegian shape (9 digits) are looked up: a Swedish number is outside that
    register, not missing from it. Its status is REGISTERED, BANKRUPT (`konkurs`), WINDING_UP (`underAvvikling`) or
    FORCED_DISSOLUTION (`underTvangsavviklingEllerTvangsopplosning`).
  - the rows a finding is about are named by the row's own key, up to five per status ("BANKRUPT, 1 bc.CUSTOMER row by
    key: NO 10010."), for BANKRUPT, FORCED_DISSOLUTION, WINDING_UP, RETIRED, ANNULLED, DUPLICATE and a number that is
    not in the file. See Personal data below for what is masked and where the keys are shown.
- **Nothing else changes.** The candidate's counts, offer, pairs and what Accept joins are the same as with the switch
  off. The register never adds a candidate and never links two of the customer's systems on its own.
- **LEI candidates need IDCHK1.** LEI is an M1 identifier only with `KRUSGRAPH_ID_CHECKS` on; without it, the reference
  applies to organisation numbers only. The group tree reads a master's LEI column by IDCHK1's names either way.
- **The group tree (Level 2).** For every customer or supplier master with an LEI column: the direct parent
  (`IS_DIRECTLY_CONSOLIDATED_BY`) and the ultimate parent (`IS_ULTIMATELY_CONSOLIDATED_BY`) that the relationship file
  holds, counting only relationships that are ACTIVE, between two LEIs, in a record that is not RETIRED, ANNULLED or
  DUPLICATE. `reference.group_tree_sql` gives the gold draft `gold.group_tree_customer` (one row per master row with a
  well-formed LEI: source system, table and key, the LEI, its name and status, the direct and the ultimate parent with
  their names, and how many such relationships the file holds). `cross_match.count` gives the counts: rows with an LEI,
  rows with a direct and with an ultimate parent, ultimate parents shared by two or more different LEIs, and those
  shared across two or more systems. The answers carry counts, never an LEI or a name.
- **Only what the register says.** The relationship types are about accounting consolidation, not ownership shares.
  A parent without an LEI is not in the relationship file, so a missing parent says nothing about ownership. Two
  customers with one ultimate parent stay two customers: the tree links no customer to another.

## The tables, as recognised

Column names are compared without case and without dots, underscores and spaces (`Entity.LegalName`,
`Entity_LegalName` and `entitylegalname` are one name), so a table loaded with the file's names or with the dots
replaced is recognised the same way.

| Register | Columns that must be there | Read when there |
|---|---|---|
| GLEIF LEI records (Level 1) | `LEI`, `Entity.LegalName`, `Entity.LegalAddress.Country`, `Entity.EntityStatus`, `Registration.RegistrationStatus` | |
| GLEIF relationship records (Level 2) | `Relationship.StartNode.NodeID`, `Relationship.StartNode.NodeIDType`, `Relationship.EndNode.NodeID`, `Relationship.EndNode.NodeIDType`, `Relationship.RelationshipType`, `Relationship.RelationshipStatus`, `Registration.RegistrationStatus` | |
| Enhetsregisteret (Brønnøysund) | `organisasjonsnummer`, `navn`, `konkurs`, `underAvvikling` | `underTvangsavviklingEllerTvangsopplosning`, `organisasjonsform.kode` |

## Sources, licences and read dates

Everything below was read on 27 December 2026. gleif.org, data.brreg.no, brreg.no and rdrr.io were refused by this
session's network, so the registers' own documentation pages were read only in search engine summaries (marked
"summary"); GitHub (raw.githubusercontent.com) and GLEIF's bucket on the AWS Open Data Registry were reachable.

| What | Source | How it was read |
|---|---|---|
| The GLEIF Golden Copy LEI CSV's columns (338) | The header row of `20261227-0800-gleif-goldencopy-lei.csv.gz` in GLEIF's bucket (`s3://gleif`, eu-central-1), listed on the AWS Open Data Registry (https://registry.opendata.aws/lei/) | The first 64 KiB of the file, header row only; no row was kept |
| The GLEIF Golden Copy relationship CSV's columns (54) | The header row of `20261227-0800-gleif-goldencopy-rr.csv.gz` in the same bucket | The same way |
| GLEIF licence: CC0; free of charge; three sets a day | The AWS Open Data Registry's entry (`awslabs/open-data-registry`, `datasets/lei.yaml` on GitHub: "License: Creative Commons (CC0) license", "ManagedBy: GLEIF") | Read in full |
| GLEIF's LEI Data Terms of Use | https://www.gleif.org/en/meta/lei-data-terms-of-use ("provided under the CC0 licence") | Summary only: the full terms were not read |
| GLEIF status values (registration: ISSUED, LAPSED, RETIRED, ANNULLED, DUPLICATE, PENDING_TRANSFER, PENDING_ARCHIVAL; entity: ACTIVE, INACTIVE; relationship: ACTIVE, INACTIVE; relationship record: PUBLISHED, LAPSED, RETIRED, ANNULLED, DUPLICATE, ...) and the relationship types | OpenSanctions' open-source reader of GLEIF's files (`datasets/_global/gleif/crawler.py`, MIT, on GitHub), and summaries of GLEIF's LEI-CDF 3.1 and RR-CDF 2.1 pages | A third party's code and summaries: second hand |
| GLEIF: read the CSV by column name, not position | GLEIF's note on changes in Golden Copy exports | Summary only |
| Enhetsregisteret's field names (`organisasjonsnummer`, `navn`, `organisasjonsform.kode`, `konkurs`, `underAvvikling`, `underTvangsavviklingEllerTvangsopplosning`, `forretningsadresse.landkode`, ...) | Brønnøysundregistrene's OpenAPI description, `brreg/openAPI`, `specs/enhetsregisteret.yml` on GitHub (change log to version 1.1.0, 14 August 2018) | Read in full; it is older than the live service, so newer fields are not in it |
| Enhetsregisteret's full files: `/enheter/lastned` (JSON) and `/enheter/lastned/csv`, gzip; the CSV and JSON have different columns | data.brreg.no's documentation | Summary only. **The CSV file's column names were not read**: the card names the JSON fields, and a CSV loaded as it is may have other names |
| Enhetsregisteret's licence: NLOD, no registration needed | The OpenAPI description (`license: Norsk lisens for offentlige data (NLOD)`); https://www.brreg.no/en/use-of-data-from-the-bronnoysund-register-centre/ | The description read in full; brreg.no in a summary |
| NLOD 2.0 section 5, attribution | The NLOD 2.0 text in SPDX's licence list (`spdx/license-list-data`, `json/details/NLOD-2.0.json` on GitHub) | Read in full |

### The attribution NLOD asks for

NLOD 2.0 section 5: the licensee attributes the licensor as the licensor specifies, refers to the licence and, where
practical, links to it and to the source; if the licensor has not specified how, the licensee normally states:

> Contains data under the Norwegian licence for Open Government data (NLOD) distributed by Brønnøysundregistrene.

Krusgraph puts this line under every answer that reads Enhetsregisteret, and the source card carries it, so a view the
customer builds on the file can carry it too. Whether Brønnøysundregistrene asks for other wording was not read (its
page was refused); the line above is the licence's own default.

GLEIF's data is CC0: no attribution is required. The answers still name the source ("Source: the GLEIF Golden Copy you
loaded (CC0)"). GLEIF's name and logo are trade marks; Krusgraph uses the name only to say which file it reads.

### Read again on 28 December 2026 (round SYSPAGE2)

- **GLEIF's three files were read whole, for their values**, in GLEIF's bucket (`20261228-1600-gleif-goldencopy-` `lei`, `rr` and
  `repex`); only counts were kept. The status values and relationship types above are now first hand, not from a third party. In
  the relationship file no record was RETIRED, ANNULLED or DUPLICATE that day; a status can be the word `NULL`, which counts as
  not ACTIVE. The third file, the reporting exceptions, says why a parent is missing; Krusgraph does not read it.
- **Sub-units in Enhetsregisteret** have nine-digit numbers of their own in another list, so a customer registered on one is
  "not in the register file you loaded" although the number exists. Read in a third party's client: second hand.
- What each file holds, and the traps: [GLEIF](systems/GLEIF.md) and [Enhetsregisteret](systems/BRREG.md).

## Personal data

GLEIF's and Brønnøysund's files are about legal entities. Both also hold sole proprietors (enkeltpersonforetak in
Enhetsregisteret, SOLE_PROPRIETOR in GLEIF's file), whose name can be a person's name: the cards say to treat the name column
as personal data.
The reference and the group tree answer with counts, never a name or an organisation number. The one exception is the key
of a row that the register marks (the customer number). It is shown as `***` when it can be personal data itself: the key
column is personal data by name or holds a public identifier (an organisation number, an LEI), the key is the number that was looked up, or the key has
the shape of a personal number (a sole trader's organisation number in Sweden is the person's own). The keys are in the
answer of the Check step only; the review file keeps the counts.

## Not built, and why

| Register | Assessment |
|---|---|
| SCB Företagsregistret (SE) | SCB no longer charges for data from the business register since 26 June 2025 (summary of scb.se). The API requires accepting its terms of use and a certificate and password; the terms and the licence of the register file were not read (scb.se refused). **Not built** until the licence is read. |
| Bolagsverket (SE) | Third-party sources disagree on fees and agreements, in search summaries; the full service holds signatories (personal data). **Not built.** |
| EU VIES | A per-number lookup that the Commission monitors; no bulk file. **Not a source.** Krusgraph makes no calls. |

## What is not checked

- No real Golden Copy or Enhetsregisteret file has been loaded into a lakehouse: how Fabric names the columns of a
  loaded CSV (dots kept or replaced) was not tried; the matching of names without dots and underscores is there for
  that reason.
- A JSON file loaded as it is keeps `organisasjonsform` as a nested field; the card asks for the fields flattened.
- The register's status is as of the file the customer loaded; nothing tells how old that file is.

## The demo

`reference.demo_tables()` gives two customer masters, `sap.KNA1` and `bc.CUSTOMER`, and the three register tables
under `ref` with the registers' column names. Every LEI begins with `REG1` and has correct check digits, every
organisation number is computed with its check digit, every name is invented. The known answer
(`tests/test_reg1_registers.py`): Alpha's LEI is ISSUED; Bravo's is LAPSED; Delta's is well formed and not in the file
(a finding); Golf's is ANNULLED (a finding); Alpha and Charlie have the same ultimate parent (Uniform Holding Ltd),
in two systems, and stay two customers; Bravo's ended relationship and Golf's retired record are not in the tree; Echo
is BANKRUPT in Enhetsregisteret, Foxtrot's well-formed Norwegian number is not in the file (a finding), and the Swedish
numbers are outside that register.
