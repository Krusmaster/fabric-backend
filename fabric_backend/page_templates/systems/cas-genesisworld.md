---
name: CAS genesisWorld
kind: crm
repo: CAS-GENESISWORLD.md
options: No connector in Fabric (L); SQL Server mirroring or Copy job if its database is SQL Server (not read); file export (I8)
keys: None read
across: None yet
switch: `KRUSGRAPH_CAS_GENESISWORLD`
route: A file export, or the database underneath if it is SQL Server
lands: tables in a lakehouse or a mirrored database
---
CAS genesisWorld is a CRM from CAS Software AG, used mostly in Germany, Austria and Switzerland. No public table reference
for it was found, so {{PRODUCT}} says what it does not know and asks. The source card is behind the operator switch
`KRUSGRAPH_CAS_GENESISWORLD`, off by default.

#### The way into Fabric

- **No connector.** CAS genesisWorld is not in [Fabric's connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview).
- **A file export** (rule I8) for a first try: export the tables, and put the files in a lakehouse's Files or hand them to
  {{PRODUCT}}'s file path.
- **The database underneath**, if it is SQL Server: [mirroring](https://learn.microsoft.com/en-us/fabric/mirroring/sql-server) (I4; SQL Server 2016 to 2022 with change
  data capture, through a gateway behind a firewall) or a Copy job (I5). The card proposes either only when you say so, and
  asks for the yes of whoever maintains the CRM before change data capture is turned on.
- **An API.** [A case study](https://www.casestudies.com/company/cas-software/case-study/landweer-de-kleyn-customer-case-study)
  mentions a REST API in one edition (search result only). No reference was found, so the card has no such route.

#### Keys to expect

None is in the card. In your own schema, look for:

- the address record's own id, which is likely what other tables point at;
- the customer number, if your company keeps one;
- the organisation number or VAT id, if a field holds one. With `KRUSGRAPH_ID_CHECKS` on, a Swedish or Norwegian number is
  checked for its check digit before a match. A German VAT id is compared as it is.

#### What {{PRODUCT}} knows

The card knows the system by name ("CAS genesisWorld", "genesisWorld", "genesis world"; not "CAS" alone, which means many
things), the routes above and what to ask. It names no tables and no customer master, so the match across systems adds
nothing for it until your schema shows where the addresses are. After landing, `plan_backend` proposes keys and links from the
names and the rows, and `validate_plan` counts them.

#### Traps

- **Two addresses can be one company.** CAS genesisWorld's help says it looks for duplicates each time an address is saved
  (search summary, not opened). Addresses that a person kept apart can still be the same company, so count a match on the
  rows and never assume it.
- **An address can be a person.** A CRM keeps contacts and companies side by side. Find the column that tells them apart before
  you count customers, and treat names and e-mail addresses as personal data.

#### Data products

{{PRODUCT}} drafts [every item it builds](/docs/items) from its tables once the plan is checked, each a dry run first.

With other systems: none yet, since the card names no customer master.

#### A first step

Ask for an ingest plan. An operator turns on `KRUSGRAPH_INGEST_PLAN` for the tool and `KRUSGRAPH_CAS_GENESISWORLD` for the card;
then `ingest_plan_draft` takes:

```json ingest_plan_draft
{"need": "revenue per customer", "systems": ["CAS genesisWorld"]}
```

Its answer, cut to the route and the questions:

```text
CAS genesisWorld: route I8, A file export for a first try, uploaded or put in a lakehouse's Files
  question: Which database does your CAS genesisWorld run on, and where: SQL Server on premises, in a virtual machine, or something else?
  question: Which tables does the need read? This card has no fixed object list: name them, or land the schema and let plan_backend read it.
```

If your database is SQL Server, say so, and the route changes to mirroring:

```json ingest_plan_draft
{"need": "revenue per customer", "systems": ["CAS genesisWorld"], "has": ["cas_genesisworld:sql_on_premises"]}
```

```text
CAS genesisWorld: route I4, Mirroring for SQL Server, if the customer's CAS genesisWorld database is on SQL Server (not read: the system requirements were not opened)
  question: Which tables does the need read? This card has no fixed object list: name them, or land the schema and let plan_backend read it.
```

#### Not read, not tried

- The table names, keys and links: no public data model was found.
- The supported databases: the system requirements and the installation guide are on hilfe.cas.de, which could not be opened
  from the session. The pages were seen in search results only.
- Not yet tried live.

#### Sources

- Microsoft Learn: [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) and [mirroring for SQL Server](https://learn.microsoft.com/en-us/fabric/mirroring/sql-server), read 27 December 2026.
- hilfe.cas.de and the case study above: search results, 27 December 2026.
- In the repository: [the check digits](https://github.com/Krusmaster/fabric-backend/blob/main/docs/ID-CHECKS.md), [asking before change data capture](https://github.com/Krusmaster/fabric-backend/blob/main/docs/CONNECT-DESIGN.md).
- {{PRODUCT}} is independent and not affiliated with CAS Software AG.
