<!-- written by tools/system_pages.py from fabric_backend/page_templates/systems/hubspot.md: edit that file -->
# HubSpot

In HubSpot a deal does not carry its company. The two are tied by an association, and a deal can have several. Load the
associations as tables of their own, or the deals reach Fabric without customers.

**Kind:** CRM. **Keys:** `companies`: `hs_object_id`, HubSpot's own row id. **Switch:** `KRUSGRAPH_CARD_MASTERS`.

One page of [the systems overview](../SYSTEMS.md); the same page is on the site at [krusgraph.com/docs/systems/hubspot](https://krusgraph.com/docs/systems/hubspot).

## From the system to Fabric items

```mermaid
flowchart LR
  S["HubSpot"] --> P["A notebook or tool over the API, or a file export"]
  P --> L["OneLake: tables in a lakehouse, named by whoever loads them"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```

## The way into Fabric

- **No connector.** HubSpot is in neither [Fabric's connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) nor Power Query's list.
- **The CRM API** (rule I7), read by a notebook in your own Fabric or a data-movement tool you already have, with a private
  app's token: [HubSpot, usage guidelines](https://developers.hubspot.com/docs/developer-tooling/platform/usage-guidelines) (seen in search results only).
- **The generic REST source** in Copy job and pipelines may do. Whether it fits HubSpot's paging and sign-in was not read.
- **A file export** (I8) for a first try.

## Keys to expect

- `companies`, `contacts`, `deals`, `line_items` and `products`: `hs_object_id`. It is HubSpot's own, so no other system has it.
- An association table: the two ids together, for example `deal_id` + `company_id`.
- There is no standard property for an organisation number. If your company keeps one, it is in a property you made; the card
  asks which.

## What Krusgraph knows

A source card with the objects, the associations, the routes and the limits. With `KRUSGRAPH_CARD_MASTERS` on, `companies` is
read as customers in the match across systems. There is no pack: `hs_object_id` in every table tells the general rules
nothing, so you give the keys.

## Traps

- **A deal under two companies counts twice.** A sum of deals per company is larger than the sum of deals. Pick one company
  per deal, or say on the report that they overlap.
- **Two amounts.** `amount` on the deal and the amounts on its line items are two numbers. Use one.
- **A web domain is a hint.** Krusgraph shows a match on `domain` to a person, and never accepts it by rule: two companies in a
  group can share one.
- **The daily limit is shared** by every app in the account, so a full load can stop something else.

## Data products

Krusgraph drafts [every item it builds](https://krusgraph.com/docs/items) once the plan is checked. What these objects carry: the pipeline, by
company, contact and product.

With other systems:

- **One customer**, with `KRUSGRAPH_CARD_MASTERS`: the match needs a property with the customer number or the organisation
  number. A name or a domain goes to a person.
- **Products**, behind `KRUSGRAPH_CONCEPT_MASTERS`: `products`.

## A first step

Deal 7001 belongs to two companies. Save the three files:

`data/companies.csv`:

```csv data/companies.csv
hs_object_id,name
9001,Alpha AB
9002,Bravo AB
9003,Charlie AS
```

`data/deals.csv`:

```csv data/deals.csv
hs_object_id,dealname,amount
7001,Pumps,1000
7002,Service,400
7003,Valves,300
```

`data/deal_company_associations.csv`:

```csv data/deal_company_associations.csv
deal_id,company_id
7001,9001
7001,9002
7002,9001
7003,9003
```

[Install the command](https://krusgraph.com/local) and ask what the names alone give:

```bash
krusgraph relationships --folder data --human
```

```text
source: 3 table(s) from data (schema data, 3 tables)
3 tables, 0 with keys, 0 relationships
next: krusgraph plan with the same source checks these against the rows
```

Give `plan_backend` the keys:

```json plan_backend
{"keys": {"companies": ["hs_object_id"], "deals": ["hs_object_id"], "deal_company_associations": ["deal_id", "company_id"]}}
```

```text
3 tables, 3 with keys, 2 relationships
  key companies(hs_object_id)  [K1]
  key deal_company_associations(deal_id, company_id)  [K1]
  key deals(hs_object_id)  [K1]
  deal_company_associations.deal_id -> deals.hs_object_id  [R1]
  deal_company_associations.company_id -> companies.hs_object_id  [R1]
```

The association table is now a bridge. The deals sum to 1,700; summed per company through the bridge they come to 2,700,
because deal 7001 is there twice. [When a many-to-many relationship needs a bridge
table](https://krusgraph.com/docs/answers/bridge-table-many-to-many) says what to do about it.

## Not read, not tried

- The object and property names are from general knowledge and marked unverified in the card.
- The limits (100 or 190 calls per 10 seconds for each app, and a daily number by subscription) were seen in search results.
- Not yet tried live.

## Sources

- Microsoft Learn: [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview), read 27 December 2026.
- HubSpot: [usage guidelines](https://developers.hubspot.com/docs/developer-tooling/platform/usage-guidelines), search result, 22 December 2026.
- The card: [source cards](../INGEST-PLAN.md#the-source-cards).
- Krusgraph is independent and not affiliated with HubSpot.
