<!-- written by tools/system_pages.py from fabric_backend/page_templates/systems/zendesk.md: edit that file -->
# Zendesk

A Zendesk ticket belongs to the person who asked, and through them to an organization. Whether tickets can be counted per
customer depends on one field: `external_id` on the organization, which holds your own customer number if someone has filled
it in.

**Kind:** Service desks. **Keys:** `organizations`: `id`, Zendesk's row id; `external_id` for the match. **Switch:** `KRUSGRAPH_SERVICE_DESKS`.

One page of [the systems overview](../SYSTEMS.md); the same page is on the site at [krusgraph.com/docs/systems/zendesk](https://krusgraph.com/docs/systems/zendesk).

## From the system to Fabric items

```mermaid
flowchart LR
  S["Zendesk"] --> P["Dataflow Gen2, with the Zendesk Data connector"]
  P --> L["OneLake: tables in a lakehouse"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```

## The way into Fabric

- **Dataflow Gen2** (rule I6) with the Zendesk Data connector, which Zendesk owns and provides: [Learn, Zendesk
  Data](https://learn.microsoft.com/en-us/power-query/connectors/zendesk-data). Learn's two pages disagree on its release state, so read the page before you rely on it.
- **Copy job or pipeline**: Zendesk is listed under Dataflow Gen2 only, in [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview).
- **Mirroring**: Zendesk is not on [the mirroring list](https://learn.microsoft.com/en-us/fabric/mirroring/overview).
- **The API**, read by a notebook in your own Fabric or a tool you already have: [Zendesk,
  organizations](https://developer.zendesk.com/api-reference/ticketing/organizations/organizations/) (seen in search results only).

## Keys to expect

- `tickets`, `users`, `organizations` and `organization_memberships`: `id`, a number of Zendesk's own.
- `tickets.organization_id` is the organization, and `tickets.requester_id` the user who asked.
- `organizations.external_id` is yours to fill in. It is the way to the ERP or CRM.

## What Krusgraph knows

Behind `KRUSGRAPH_SERVICE_DESKS`: a source card, a pack for the four tables above, and `organizations` as a customer master. In the
match across systems `external_id` is an explicit link (rule M0), the strongest kind. It is still counted on the rows, and a
person accepts it.

## Traps

- **`external_id` is filled in for some.** Organizations without it stay outside the match. The same name in two systems is not
  a link; it goes to a person.
- **A ticket without an organization has no customer.** It is counted on its own and never placed under someone.
- **A user can be in several organizations.** `users.organization_id` is the default one, and the rest are in
  `organization_memberships`.

## Data products

Krusgraph drafts [every item it builds](https://krusgraph.com/docs/items) from the checked plan: tickets by organization, requester and time.

With other systems, once a person has accepted the customer links:

- **One customer**: through `external_id`.
- **Customer 360**, behind `KRUSGRAPH_CROSS_PRODUCTS`: tickets are the cases of the customer. Open tickets are not counted, because
  the status values were not read.

## A first step

Ticket 3 has no organization, and ticket 4 points at one that is not in the export. Save the four files:

`data/organizations.csv`:

```csv data/organizations.csv
id,name,external_id
501,Alpha AB,1001
502,Bravo AB,
```

`data/users.csv`:

```csv data/users.csv
id,name,organization_id
11,Requester one,501
12,Requester two,502
```

`data/organization_memberships.csv`:

```csv data/organization_memberships.csv
id,user_id,organization_id
1,11,501
2,12,502
```

`data/tickets.csv`:

```csv data/tickets.csv
id,requester_id,organization_id,status
1,11,501,open
2,12,502,solved
3,12,,open
4,11,509,open
```

[Install the command](https://krusgraph.com/local) and run it with the switch on:

```bash
KRUSGRAPH_SERVICE_DESKS=1 krusgraph plan --folder data --human
```

```text
source: 4 table(s) from data (schema data, 4 tables)
NEEDS A LOOK: 4 of 4 keys unique, 4 of 5 relationships hold without orphans
  key organization_memberships(id): unique in all 2 rows
  key organizations(id): unique in all 2 rows
  key tickets(id): unique in all 4 rows
  key users(id): unique in all 2 rows
  tickets.organization_id -> organizations: 1 of 3 rows (33.3%) point at nothing
  tickets.requester_id -> users: holds for all 4 rows with a value
  users.organization_id -> organizations: holds for all 2 rows with a value
  organization_memberships.user_id -> users: holds for all 2 rows with a value
  organization_memberships.organization_id -> organizations: holds for all 2 rows with a value
Counts and verdicts only, never a row value. Read-only.
```

A missing organization is allowed and is not counted against the link. One that points at nothing is.

## Not read, not tried

- The table and field names are from search summaries of Zendesk's API reference, not from an opened page, and are marked
  unverified.
- The ticket's status values, and the names the connector gives its tables, were not read.
- Not yet tried live.

## Sources

- Microsoft Learn: [Zendesk Data](https://learn.microsoft.com/en-us/power-query/connectors/zendesk-data), [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) and [the mirroring
  overview](https://learn.microsoft.com/en-us/fabric/mirroring/overview), read 27 December 2026.
- Zendesk: [organizations](https://developer.zendesk.com/api-reference/ticketing/organizations/organizations/), [tickets](https://developer.zendesk.com/api-reference/ticketing/tickets/tickets/) and [users](https://developer.zendesk.com/api-reference/ticketing/users/users/), search
  results, 27 December 2026.
- In the repository: [service desks](../SERVICE-DESKS.md).
- Krusgraph is independent and not affiliated with Zendesk.
