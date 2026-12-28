<!-- written by tools/system_pages.py from fabric_backend/page_templates/systems/brreg.md: edit that file -->
# Brønnøysundregistrene (Enhetsregisteret)

Enhetsregisteret has every Norwegian entity with its organisation number, its legal form, and whether it is bankrupt or being
wound up. Next to your customers it answers two questions: does this number exist, and is the company still in business?

**Kind:** Open registers. **Keys:** `enheter`: `organisasjonsnummer`. **Switch:** `KRUSGRAPH_REGISTERS`.

One page of [the systems overview](../SYSTEMS.md); the same page is on the site at [krusgraph.com/docs/systems/brreg](https://krusgraph.com/docs/systems/brreg).

## From the system to Fabric items

```mermaid
flowchart LR
  S["Brønnøysundregistrene (Enhetsregisteret)"] --> P["A file you download and upload"]
  P --> L["OneLake: a table in a lakehouse, one row per entity"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```

## The way into Fabric

- **Download and upload** (rule I8): [the full file of entities](https://data.brreg.no/enhetsregisteret/api/dokumentasjon/en/) as JSON or CSV, gzip (seen in search results
  only). You put it in a lakehouse's Files and load it with the fields flattened. Krusgraph downloads nothing.
- **The register's API** answers for one entity at a time or by search. Krusgraph calls no register.

## Keys to expect

- `organisasjonsnummer`: nine digits, the last a check digit.
- `navn` and `organisasjonsform.kode`: the name and the legal form.
- `konkurs` (bankrupt), `underAvvikling` (being wound up) and `underTvangsavviklingEllerTvangsopplosning` (by force).

## What Krusgraph knows

Behind `KRUSGRAPH_REGISTERS`: a source card, and a reference in the match. The table is recognised by its columns. On a match by
organisation number the answer then says how many of the Norwegian numbers are in the file, and names the customers that are
BANKRUPT or being wound up by their own key. The register is never a customer itself.

## Traps

- **A workplace has a number of its own.** A sub-unit (`underenhet`) has nine digits that look like any other, and is in another
  list, with `overordnetEnhet` for the entity it belongs to. If your customer card has the shop's number, Krusgraph says that it is
  not in the file. Look in the other list before you call it wrong.
- **An invoice goes to the entity, a delivery to the workplace.** Two customers with different numbers can be one company.
  Krusgraph does not read `overordnetEnhet` today.
- **A deleted entity** answers with its name, legal form and `slettedato`, and no word on bankruptcy. Whether deleted entities are
  in the full file was not read.
- **A Swedish number is outside this register, not missing from it.** Only numbers with the Norwegian form are looked up.
- **A VAT number can stand where the organisation number should**: the same nine digits with MVA after. The letters are taken
  away before the comparison.
- **Sole proprietors are in it**, and the name can be a person's name.
- **The status is as old as your file.** Load it again as often as you need, and note the day.

## Data products

The register is not a product of its own: it adds to the others. Next to a customer or supplier table it carries **evidence on a
match by organisation number**: which numbers exist, and which customers are bankrupt or being wound up. For groups and for other
countries there is [the LEI register](GLEIF.md).

A view built on it needs a line, since the data is under the Norwegian licence for open government data (NLOD): "Contains data
under the Norwegian licence for Open Government data (NLOD) distributed by Brønnøysundregistrene." Krusgraph writes it under every
answer that reads the file.

## A first step

Ask `ingest_plan_draft` how the file gets in, with `KRUSGRAPH_REGISTERS` and `KRUSGRAPH_INGEST_PLAN` on:

```json ingest_plan_draft
{"need": "which Norwegian customers are bankrupt", "systems": ["Enhetsregisteret"]}
```

```text
Enhetsregisteret (Brønnøysund Register Centre): route I8, Download Enhetsregisteret's full file of entities (JSON or CSV, gzip) yourself, put it in a lakehouse's Files and load it as a table with the field names flattened (organisasjonsform.kode). Krusgraph downloads nothing and calls no register
  table enheter
  question: Which file did you load (JSON or CSV), and on which day? The register's status is as of that file.
```

Load the file, then let `plan_backend` read it beside your customers. To see the answer without a file of your own, there is
[a demo with invented numbers](../REGISTERS.md#the-demo): one Norwegian customer is BANKRUPT, one
well-formed Norwegian number is not in the file, and the Swedish ones are left alone.

## Not read, not tried

- The register's own documentation could not be opened. The names above are the JSON file's; the CSV file may have others.
- Not yet tried live: no real file has been loaded into a lakehouse.

## Sources

- Brønnøysundregistrene: [its own description of the API](https://github.com/brreg/openAPI/blob/master/specs/enhetsregisteret.yml), change log to August 2018, read 27 December 2026.
- The sub-units and the deleted entities: [brreg](https://pypi.org/project/brreg/) 1.5.0 on PyPI, a third party's open client (Apache-2.0), read 28 December 2026.
- In the repository: [open registers as a reference](../REGISTERS.md).
- Krusgraph is independent and not affiliated with Brønnøysundregistrene.
