# Enhetsregisteret (Brønnøysundregistrene)

Written 28 December 2026 by round SYSPAGE2. One page of [the systems overview](../SYSTEMS.md); every system page has the same four parts. Krusgraph reads these tables when the data is in Fabric; it never connects to the system itself, and it is not affiliated with the system's vendor. A card or pack is not a connector.

**Category:** register. **Keys:** `enheter`: `organisasjonsnummer`. **Switch:** `KRUSGRAPH_REGISTERS`.

**In depth:** [Open registers as a reference](../REGISTERS.md).

## What Krusgraph knows

A source card and a reference in the match. The register has every Norwegian entity with its organisation number, name, legal form and whether it is bankrupt or being wound up. You download the file; Krusgraph calls no register.

A register is a reference, not a system. It never becomes a customer in the match: it says whether a number exists and with which status.

### The columns Krusgraph reads

| Column | What it says |
|---|---|
| `organisasjonsnummer` | the key, nine digits, the last a check digit |
| `navn`, `organisasjonsform.kode` | name and legal form |
| `konkurs` | bankrupt |
| `underAvvikling` | being wound up |
| `underTvangsavviklingEllerTvangsopplosning` | being wound up by force |

### Traps

- **A workplace has a number of its own.** A sub-unit (`underenhet`) has a nine-digit number that looks like any other, and is in another list, with `overordnetEnhet` for the entity it belongs to. If a customer card has the shop's number and not the company's, Krusgraph says that the number is not in the file. It exists; it is in the other list. Look there before you call it wrong.
- **An invoice goes to the entity, a delivery to the workplace.** Two customers with different numbers can be one company. The register can say so by `overordnetEnhet`; Krusgraph does not read it today.
- **A deleted entity.** Asked for by number, it answers with its name, legal form and `slettedato` alone, and no word on bankruptcy. Whether deleted entities are in the full file is not read.
- **A Swedish number is outside this register, not missing from it.** Krusgraph looks up only numbers with the Norwegian form.
- **Sole proprietors are in it**: the name can be a person's name.
- **The status is as old as your file.** Load it again as often as you need, and note the day.
- **A VAT number can stand where the organisation number should.** It is the same nine digits with MVA after. Krusgraph takes the letters away before it compares.

### An example on invented rows

The demo of [REGISTERS.md](../REGISTERS.md#the-demo): two customer lists, one Norwegian customer that is bankrupt, one Norwegian number that is not in the file, and Swedish numbers. Krusgraph says BANKRUPT with the customer's own number, gives the missing one as a finding, and leaves the Swedish ones alone.

### The licence asks for a line

The data is under the Norwegian licence for open government data (NLOD). A view built on it carries: "Contains data under the Norwegian licence for Open Government data (NLOD) distributed by Brønnøysundregistrene." Krusgraph writes it under every answer that reads the file.

### Not read and not tried

- The register's own documentation was not reachable. The column names of the CSV file are not read: the names above are the JSON file's, and the CSV may have others.
- No real file has been loaded into a lakehouse. Not yet tried live.

### Where the names come from

[Brønnøysundregistrene's own description of the API](https://github.com/brreg/openAPI/blob/master/specs/enhetsregisteret.yml) (change log to August 2018), read on 27 December 2026. The sub-units and the deleted entities in a third party's open client, [brreg](https://pypi.org/project/brreg/) 1.5.0 on PyPI (Apache-2.0), read on 28 December 2026: second hand.

## Integration options

Grade L: read on Microsoft Learn; O: another public page (second hand where it is a search result); repo: Krusgraph's own code; –: no source, "not read". A route marked I1 to I8 is the one the source card proposes, first rule that fits wins ([INGEST-PLAN.md](../INGEST-PLAN.md#the-route-rules)).

| Option | What | Source | Grade | Read |
|---|---|---|---|---|
| File download and upload (I8) | the full file of entities as JSON or CSV, gzip, put in a lakehouse's Files and loaded with the fields flattened | [data.brreg.no](https://data.brreg.no/enhetsregisteret/api/dokumentasjon/en/) | O (search result) | 27 Dec 2026 |
| The register's API | one entity at a time or by search; Krusgraph does not call it | [pypi.org](https://pypi.org/project/brreg/) | O (a third party's client) | 28 Dec 2026 |

## Data products

From this system's tables alone, once the plan is checked: the API for GraphQL, the Power BI semantic model (Direct Lake) and report, the Fabric IQ ontology (preview), T-SQL views, the silver notebook, gold views, a pipeline, the data agent and a drift monitor. Each answers with a dry run first and is created only when you say yes ([Choose what to build](https://krusgraph.com/docs/items)).

With other systems:

- **Evidence on a match by organisation number**: how many of the numbers exist, and which customers are bankrupt or being wound up, by their own key
- For groups and for other countries: [the LEI register](GLEIF.md)

## Flow sketch

```mermaid
flowchart LR
  S["Enhetsregisteret's open file"] --> P["Download and upload"]
  P --> L["OneLake: lakehouse or mirrored database"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```
