# GLEIF (the LEI register)

Written 28 December 2026 by round SYSPAGE2. One page of [the systems overview](../SYSTEMS.md); every system page has the same four parts. Krusgraph reads these tables when the data is in Fabric; it never connects to the system itself, and it is not affiliated with the system's vendor. A card or pack is not a connector.

**Category:** register. **Keys:** the LEI records: `LEI`; the relationships: child + type + parent. **Switch:** `KRUSGRAPH_REGISTERS`, with `KRUSGRAPH_ID_CHECKS` for the match on LEI.

**In depth:** [Open registers as a reference](../REGISTERS.md).

## What Krusgraph knows

Two source cards and a reference in the match. An LEI is a 20-character number for a legal entity. GLEIF publishes every LEI, and which entity is consolidated by which, as open files. You download them; Krusgraph calls no register.

A register is a reference, not a system. It never becomes a customer in the match. It says whether a number exists, with which status, and which customers have the same parent.

### What the files hold

Counted on 28 December 2026 in the three files of 16:00 that day. Only the counts were kept.

| File | Rows | What a row is |
|---|---|---|
| LEI records (level 1) | 3,541,715 | an LEI, 338 columns |
| Relationships (level 2) | 496,134 | a child, a type and a parent; no combination is there twice |
| Reporting exceptions | 6,576,265 | an LEI, a kind of parent, and why no parent is given |

### Traps

- **A lapsed LEI is not a dead company.** 1,238,485 LEIs are LAPSED, 35 in 100, and all but one of those entities are ACTIVE. Lapsed says that the registration was not renewed.
- **A correct check digit is not a registered LEI.** The digits say that nobody mistyped it. The file says whether it exists.
- **DUPLICATE, ANNULLED and RETIRED** (6,545, 1,813 and 266,783) are the ones to act on: the number no longer identifies the entity.
- **No parent does not mean independent.** The file of relationships has parents with an LEI. The reason for a missing one is in the third file, most often NATURAL_PERSONS, NON_CONSOLIDATING or NO_KNOWN_PERSON. Krusgraph does not read that file.
- **Nearly half of the relationships are not about groups.** 231,593 of the 496,134 are about funds. The group tree takes the two consolidation types.
- **The word NULL.** A missing status is written NULL, as text.
- **People are in the file.** 137,979 entities are SOLE_PROPRIETOR, and their legal name can be a person's name.
- **Every column is read by its name**, since GLEIF has put new columns between old ones.

### The national number is there too

Of the Swedish and Norwegian entities almost all have the national organisation number in `Entity.RegistrationAuthority.RegistrationAuthorityEntityID`, with the register's code beside it. The spelling varies: most Swedish ones have a hyphen, most Norwegian ones spaces, the rest have neither. So a customer list with organisation numbers but no LEI could be given its LEIs from this file. That is not built; today Krusgraph looks up the LEIs you have.

### An example on invented rows

The demo of [REGISTERS.md](../REGISTERS.md#the-demo) has two customer lists and invented LEIs. Of five looked up, four are in the file: two ISSUED, one LAPSED, one ANNULLED. The fifth is well formed and not in the file, which is a finding. Two customers in two systems turn out to have the same ultimate parent, and stay two customers.

### Not read and not tried

- GLEIF's own documentation was not reachable: what each value means in GLEIF's words is not read.
- No real file has been loaded into a lakehouse. How Fabric names columns with dots in them is not tried. Not yet tried live.

### Where the names come from

The header rows and the counted values of GLEIF's own files in [its bucket on the AWS Open Data Registry](https://registry.opendata.aws/lei/), read on 27 and 28 December 2026. The data is under CC0.

## Integration options

Grade L: read on Microsoft Learn; O: another public page (second hand where it is a search result); repo: Krusgraph's own code; –: no source, "not read". A route marked I1 to I8 is the one the source card proposes, first rule that fits wins ([INGEST-PLAN.md](../INGEST-PLAN.md#the-route-rules)).

| Option | What | Source | Grade | Read |
|---|---|---|---|---|
| File download and upload (I8) | the Golden Copy as CSV, three times a day, put in a lakehouse's Files and loaded as tables | [registry.opendata.aws](https://registry.opendata.aws/lei/) | O | 27 Dec 2026 (the entry); 28 Dec 2026 (the files) |
| Amazon S3 shortcut | S3 is a shortcut target; whether a shortcut can read this public bucket without a sign-in is not read | [learn.microsoft.com](https://learn.microsoft.com/en-us/rest/api/fabric/core/onelake-shortcuts/create-shortcut) | L | 22 Dec 2026 (round SRC2) |
| GLEIF's API | Krusgraph does not call it | – | – | not read |

## Data products

From this system's tables alone, once the plan is checked: the API for GraphQL, the Power BI semantic model (Direct Lake) and report, the Fabric IQ ontology (preview), T-SQL views, the silver notebook, gold views, a pipeline, the data agent and a drift monitor. Each answers with a dry run first and is created only when you say yes ([Choose what to build](https://krusgraph.com/docs/items)).

With other systems:

- **Evidence on a customer or supplier match by LEI**: how many of the numbers exist, and with which status
- **The group tree** (`gold.group_tree_customer`): each customer's direct and ultimate parent, and the parents that customers in different systems share
- For Norwegian companies without an LEI: [Enhetsregisteret](BRREG.md)

## Flow sketch

```mermaid
flowchart LR
  S["GLEIF's open files"] --> P["Download and upload"]
  P --> L["OneLake: lakehouse or mirrored database"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```
