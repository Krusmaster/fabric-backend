# Ingest plan (`ingest_plan_draft`, experimental)

Written 22 December 2026 by round SRC2. The module is `fabric_backend/ingest_plan.py`; the source cards are
`fabric_backend/sources/*.json`; the tests are `tests/test_src2_ingest_plan.py` with golden answers in
`tests/golden/src2_ingest_plan/`.

A person writes what the data should answer and which systems hold it ("revenue per customer from Fortnox and
HubSpot"). The answer is a plan to get that data into Fabric, by fixed rules and with no AI model:

- per system, the **objects** the need reads, each with its key, change columns and personal-data columns;
- how the objects **link** inside the system, and how the **same customer** is found across the systems;
- the **route** into Fabric, chosen by the rules I1-I8 below, with the rule as its reason and the other routes with why
  not;
- **who does what** first (the source administrator, the Fabric administrator, a workspace member, Krusgraph);
- the **credentials** the customer creates, where they live, and that they never reach Krusgraph;
- the system's **API limits** and **cost notes** in words (no prices);
- a **table list** in the format of `source_landing` (keyColumns as an open mirroring landing zone's `_metadata.json`
  holds them), for a Copy job, a notebook or a data-movement tool;
- a **dry run**: nothing to create, and what Krusgraph does once the data has landed.

Nothing is read from Fabric, from the rows or from any system's API, and nothing is created: no connection, shortcut,
mirrored database, Copy job, dataflow or notebook. The tool needs no new permission. The same input gives the same
answer, byte for byte.

## Switching it on

The tool is registered only with the operator setting `KRUSGRAPH_INGEST_PLAN=1` (off by default), like `cost_sweep`,
and is never in the default listing (`tool_listing.DEFAULT`): with the setting on it is listed with
`KRUSGRAPH_ADVANCED_TOOLS=1` and answers when called by name. Off, the hosted tool listing
(`tests/golden/hosted_listing.json`), the tool count and every text that states it are unchanged. With it on, its status in
`tool_status` is a draft that the hosted server runs (not run in Fabric: it reads and creates nothing there), so
`/mcp/read` serves it as well (round SWALL3). There is no /app card for it yet.

## Arguments

| Argument | What |
|---|---|
| `need` | The need in a sentence or a list. The words are read as `requirements_draft` reads them (revenue, order value, unpaid invoices, late deliveries, per customer, per month), plus order-to-cash, ledger or finance, deals or pipeline, and invoices |
| `systems` | The systems, by name or card id. Default: the ones the need names |
| `has` | What the customer has, from the list below; `<card>:<word>` says it of one system only |
| `landed` | Systems already in the workspace (rule I1) |

The words of `has`: `sap_datasphere`, `no_sap_datasphere`, `bc_online`, `bc_on_premises`, `sql_on_premises`,
`sql_azure`, `files_in_sharepoint`, `files_local`, `delta_in_storage`, `data_movement_tool`. What the plan cannot know
and the customer has not said, it asks (for example "Business Central online or on premises?") and plans the cautious
route until the answer comes.

## The route rules

Fixed order; the first rule that fits wins; the answer names it.

| Rule | When | Route |
|---|---|---|
| I1 | The objects are already in the workspace (`landed`) | None: plan_backend reads them |
| I2 | The data already lies as Delta or Parquet in ADLS Gen2, S3, Google Cloud Storage or another workspace, or as files in SharePoint or OneDrive | A OneLake shortcut |
| I3 | The vendor has its own link to Fabric | Link to Microsoft Fabric (Dataverse, Finance and Supply Chain); Business Central's mirroring (preview) |
| I4 | The source is on Learn's mirroring list and the customer can meet what it needs first | A mirrored database |
| I5 | Fabric has a connector that is a source in Copy job | Copy job |
| I6 | Fabric has a connector only in Dataflow Gen2 | Dataflow Gen2, built by the customer |
| I7 | The system has only an API | A notebook in the customer's Fabric, or a data-movement tool the customer has, with the table list |
| I8 | None of the above, or a first try | A file export |

## The source cards

One JSON file per system in `fabric_backend/sources/`, and `_routes.json` for the rules and what each route needs.
Nine cards: SAP S/4HANA or ECC, Dataverse, Business Central, Finance and Supply Chain, Salesforce, HubSpot, Fortnox,
SQL Server, and files.

| Card | Objects from | Route without more said | Customer across systems |
|---|---|---|---|
| `sap` | `source_plan.build` (the SAP pack) for order-to-cash, the pack for the rest | I5 Copy job; I4 with `sap_datasphere` | `cross_match` master KNA1 |
| `salesforce` | Salesforce pack | I5 Copy job | `cross_match` master Account |
| `dataverse` | Dynamics 365 pack, dataverse module | I3 Link to Microsoft Fabric | `cross_match` master account |
| `business_central` | Dynamics 365 pack, business_central module | I3 mirroring (preview); I4 with `bc_on_premises` | `cross_match` master Customer |
| `finance_supply_chain` | the card (unverified) | I3 Link to Microsoft Fabric | the card's CustTable |
| `hubspot` | the card (unverified) | I7 | the card's companies |
| `fortnox` | the card (unverified) | I7 | the card's customers |
| `sql_server` | none: a database has no fixed object list | I4 mirroring | none |
| `file` | none | I8; I2 with `files_in_sharepoint` | none |

With `KRUSGRAPH_DB_EXPORT` on (round DBPATH1, off by default) four more cards are read from `fabric_backend/sources/databases/`, and
`has` takes two more words: `postgres_azure` (PostgreSQL runs on Azure Database for PostgreSQL flexible server) and
`oracle_log_mining` (the Oracle administrator allows ARCHIVELOG mode and supplemental logging).

| Card | Route without more said | Mirroring |
|---|---|---|
| `postgresql` | I5 Copy job | I4 with `postgres_azure` |
| `oracle_database` | I5 Copy job | I4 with `oracle_log_mining` |
| `mysql` | I5 Copy job | in preview, so I4 does not choose it; the card says what it takes |
| `db2` | I5 Copy job, always through a data gateway | not on the list |

Their facts were read on Microsoft Learn on 27 December 2026. Where two pages disagree the card says both.

Every statement in a card points at a fact with its address and how it was read: `learn` (a Microsoft Learn page),
`repo` (this repository), `search_summary` (a search engine's summary of the vendor's page; the page itself was not
opened) or `general` (general knowledge or this repository's older notes). A fact read as `search_summary` or
`general` is `"unverified": true`, and the plan lists it under `unverified`: read the vendor's page before anything is
built on it. `ingest_plan.problems()` checks the cards, and the tests fail when it finds anything.

A personal-data object (Salesforce Contact, Dataverse contact, HubSpot contacts) is never proposed: it is listed under
`left_out` with the reason.

## The same customer across systems

With two or more systems, the plan builds one side per system from its customer master (`cross_match.MASTERS` for SAP,
Salesforce, Dataverse and Business Central; the card's `match` for the others) and runs `cross_match.candidates` on
those names: M0 (declared), M1 (the same identifier), M2 (key-shaped), M5 (the same name) and M6 (the same domain).
Nothing is counted before landing. After landing, plan_backend over the schemas names the candidates on the real
column names and validate_plan counts them; a person accepts a key candidate, and M5 and M6 always go to a person.
When no key candidate is found by name, the plan asks which field holds the same number in both systems.
With the operator switch `KRUSGRAPH_CARD_MASTERS` (round XSRC1, off by default), plan_backend over the landed schemas
also reads the masters of the cards with a `match` (Fortnox, HubSpot, Finance and Supply Chain), so the candidates named
before landing are named again after it (docs/MULTI-SYSTEM-DEMO.md).
With the operator switch `KRUSGRAPH_PLAN_MATCHES` (round E2E1, off by default), plan_backend and validate_plan over the
landed schemas answer with `same_across_systems`: the candidates by name in the plan, and in the check each one counted,
in a sentence. Without it the Check step of the Krusgraph item counts them, and the plan says so.

## More systems than one plan covers

A plan covers six systems. When more are named, `systems_left_out` lists the rest and a question says to ask for them in
a plan of their own (round E2E1). An answer that would be too long leaves out the draft SQL first, then the notebook
drafts, and says what it left out.

## What is not built

- No connection, shortcut, mirrored database, Copy job, dataflow or notebook is created; that is later work and
  needs its own dry run and confirmation.
- The notebook draft of rule I7 is named, not written.
- The customer's existing connections are not listed (that would need `Connection.Read.All`, which the app does not
  ask for).
- No /app card.
- The local stdio server (`mcp_server.py`) does not have the tool.

## See also

- [CONNECT-DESIGN.md](CONNECT-DESIGN.md): why Krusgraph never creates a connection, and the routes per source type.
- [PACKS.md](PACKS.md): the packs the cards point at.
