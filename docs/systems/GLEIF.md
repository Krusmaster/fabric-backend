<!-- written by tools/system_pages.py from fabric_backend/page_templates/systems/gleif.md: edit that file -->
# GLEIF (the LEI register)

GLEIF publishes every LEI, the 20-character number of a legal entity, and which entity is consolidated by which, as open files. A
register is a reference, not a system: it never becomes a customer, but says whether your customer's number exists, with which
status, and which of your customers have the same parent.

**Kind:** Open registers. **Keys:** LEI records: `LEI`; relationships: child + type + parent. **Switch:** `KRUSGRAPH_REGISTERS`; the match on LEI also needs `KRUSGRAPH_ID_CHECKS`.

One page of [the systems overview](../SYSTEMS.md); the same page is on the site at [krusgraph.com/docs/systems/gleif](https://krusgraph.com/docs/systems/gleif).

## From the system to Fabric items

```mermaid
flowchart LR
  S["GLEIF (the LEI register)"] --> P["A file you download and upload"]
  P --> L["OneLake: two tables in a lakehouse: the LEI records and the relationships"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```

## The way into Fabric

- **Download and upload** (rule I8): [the Golden Copy](https://registry.opendata.aws/lei/) as CSV, published three times a day. You put it
  in a lakehouse's Files and load it as a table. Krusgraph downloads nothing and calls no register.
- **An Amazon S3 shortcut**: S3 is [a shortcut target](https://learn.microsoft.com/en-us/rest/api/fabric/core/onelake-shortcuts/create-shortcut), and the
  files are in a public bucket. Whether a shortcut reads it without a sign-in was not read.
- **GLEIF's API**: Krusgraph does not call it, and it was not read.

## Keys to expect

- The LEI records (level 1): `LEI`. The name is in `Entity.LegalName` and the status in `Registration.RegistrationStatus`.
- The relationships (level 2): `Relationship.StartNode.NodeID` (the child) + `Relationship.RelationshipType` +
  `Relationship.EndNode.NodeID` (the parent).
- The national organisation number of an entity is in `Entity.RegistrationAuthority.RegistrationAuthorityEntityID`, spelled in
  several ways.
- Every column is read by its name, since GLEIF has put new columns between old ones.

## What Krusgraph knows

Behind `KRUSGRAPH_REGISTERS`: two source cards, and a reference in the match. The table is recognised by its columns, wherever it
lies. On a match by LEI the answer then says how many of the numbers are in the file, and with which status. A gold draft
lists each customer's direct and ultimate parent. An LEI is looked up only when its check digits hold.

What the files held on 28 December 2026. Only the counts were kept:

| File | Rows | What a row is |
|---|---|---|
| LEI records (level 1) | 3,541,715 | an LEI, 338 columns |
| Relationships (level 2) | 496,134 | a child, a type and a parent; no combination twice |
| Reporting exceptions | 6,576,265 | an LEI, a kind of parent, and why none is given; not read by Krusgraph |

## Traps

- **A lapsed LEI is not a dead company.** 1,238,485 LEIs were LAPSED, 35 in 100, and all but one of those entities were ACTIVE.
  Lapsed says that the registration was not renewed.
- **Correct check digits are not a registered LEI.** They say that nobody mistyped it. The file says whether it exists.
- **Act on DUPLICATE, ANNULLED and RETIRED**: that number no longer identifies the entity.
- **No parent does not mean independent.** The file has parents with an LEI only. Why one is missing is in the third file.
- **Nearly half of the relationships are about funds**, not groups. The group tree takes the two consolidation types.
- **The word NULL.** A missing status is written NULL, as text.
- **People are in the file.** 137,979 entities were SOLE_PROPRIETOR, and the legal name can be a person's name.

## Data products

The register is not a product of its own: it adds to the others. What it carries, next to a customer or supplier table with an
LEI column:

- **Evidence on a match by LEI**: how many of the numbers exist, and with which status.
- **The group tree** (`gold.group_tree_customer`): the direct and the ultimate parent of each customer, and the parents that
  customers in different systems share. Two customers with one parent stay two customers.
- For Norwegian companies without an LEI: [Enhetsregisteret](BRREG.md).

## A first step

Ask `ingest_plan_draft` how the files get in, with `KRUSGRAPH_REGISTERS` and `KRUSGRAPH_INGEST_PLAN` on:

```json ingest_plan_draft
{"need": "the LEI status and the parent of each customer", "systems": ["GLEIF", "GLEIF level 2"]}
```

```text
GLEIF LEI records (Level 1): route I8, Download the Golden Copy LEI file (CSV) from GLEIF yourself, put it in a lakehouse's Files and load it as a table. Krusgraph downloads nothing and calls no register
  table lei_records
  question: Which Golden Copy file did you load (its date and time)? The register's status is as of that file.
GLEIF relationship records (Level 2): route I8, Download the Golden Copy relationship file (CSV) from GLEIF yourself, put it in a lakehouse's Files and load it as a table, next to the LEI records. Krusgraph downloads nothing and calls no register
  table relationship_records
  question: Did you load the relationship file of the same Golden Copy as the LEI records?
```

Load the two files, then let `plan_backend` read them beside your customers. To see the answer without a file of your own, there is
[a demo with invented LEIs](../REGISTERS.md#the-demo). Of five looked up there, two are ISSUED, one
LAPSED and one ANNULLED. The fifth is well formed and not in the file, which is a finding.

## Not read, not tried

- GLEIF's own documentation could not be opened: what each status means in GLEIF's words was not read.
- A customer list with organisation numbers and no LEI could be given its LEIs from this file. That is not built.
- Not yet tried live: no real file has been loaded into a lakehouse, and how Fabric names columns with dots is not known.

## Sources

- The header rows and the counted values of GLEIF's own files in [its bucket on the AWS Open Data Registry](https://registry.opendata.aws/lei/), read 27 and
  28 December 2026. The data is under CC0.
- Microsoft Learn: [create a shortcut](https://learn.microsoft.com/en-us/rest/api/fabric/core/onelake-shortcuts/create-shortcut), read 22 December 2026.
- In the repository: [open registers as a reference](../REGISTERS.md) and
  [the check digits](../ID-CHECKS.md).
- Krusgraph is independent and not affiliated with GLEIF.
