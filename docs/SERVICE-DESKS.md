> 2026-12-27, round SVC1 (docs/DATA-PRODUCTS-ACROSS-SYSTEMS.md for Customer 360).

# Service desks as sources: Zendesk and ServiceNow

Round SVC1 adds two service desks as sources. Zendesk gets a source card, a knowledge pack, a customer master for
`cross_match` and, with Customer 360 on, its tickets as cases under the shared customer. ServiceNow gets a source card
only (see "The gate" below).

Everything is behind the operator switch **`KRUSGRAPH_SERVICE_DESKS`**, off by default. Off, every plan, card list, pack
list, demo, golden file and answer is byte for byte as before, also with `KRUSGRAPH_CROSS_PRODUCTS` and
`KRUSGRAPH_CARD_MASTERS` on. The cards are read by `ingest_plan_draft`, which needs `KRUSGRAPH_INGEST_PLAN=1` too. The
code is in `fabric_backend/service_desks.py`, the cards in
`fabric_backend/sources/service/`, the pack in `fabric_backend/gated_packs/zendesk/`, and the tests in
`tests/test_svc1_service_desks.py`. Nothing is called in Zendesk, ServiceNow or Fabric.

## The gate

ServiceNow's own documentation could not be opened from the session that wrote this round. The table fields (`sys_id`,
and reference fields such as `caller_id`, `company` and `account`) were found only in search-engine summaries of forum
and third-party pages. That is not enough to build keys and links on, so ServiceNow has a source card only:

- the path into Fabric, from Learn: Copy job (full load) or a pipeline's copy activity, with Basic sign-in, and no
  gateway, an on-premises data gateway or a virtual network gateway. Learn asks for the actual value, not the displayed
  value. ServiceNow is not a Dataflow Gen2 connector and is not on the mirroring overview;
- the tables `incident`, `task`, `core_company`, `customer_account`, `cmdb_ci`, `sc_req_item` and `sys_user`, each marked
  "field names not read".

ServiceNow has no pack, no customer master and no case facts in this version. When the fields can be read in a public
page, or in the customer's own instance dictionary, a later round can add them.

## Zendesk

**The path into Fabric** (Learn): a Dataflow Gen2 with the Zendesk Data connector. Learn says Zendesk owns and provides
the connector, and that it signs in with Zendesk Auth. The two Learn pages disagree on the release state: the connector
page says "(Beta)" in its title and "General availability" in its summary. Fabric's connector overview lists Zendesk
under Dataflow Gen2 only, not under pipelines or Copy job.

**The pack** (field names from search-engine summaries of Zendesk's API reference, marked O below):

| Table | Key | Points at |
| --- | --- | --- |
| `tickets` | `id` | `organization_id` -> `organizations.id` (the requester's organization; empty for a ticket without one), `requester_id` -> `users.id` |
| `organizations` | `id` | `external_id` is the customer's own key for the same organization in another system |
| `users` | `id` | `organization_id` -> `organizations.id` (the default organization only) |
| `organization_memberships` | `id` | `user_id` -> `users.id`, `organization_id` -> `organizations.id` |

The table names are ordinary words. So the pack counts only where a table has a name of Zendesk's own
(`organization_memberships`) or where the schema is named for Zendesk (rule "Zendesk schema name"). A `tickets` table
in another schema is never read as Zendesk's.

**The customer link.** `organizations.external_id` is rule M0 (declared) in `cross_match`, against every other
system's customer number. The counts decide, as for every M0: at least 95 % of the filled values found, and at least
one pair. An organization without `external_id` is linked to no other system by a key. Its name is rule M5, which a
person reviews and which is never offered for Accept. Zendesk's own `id` is a row id that no other system holds, so no
key candidate points at it.

**Customer 360.** With `KRUSGRAPH_CROSS_PRODUCTS` on as well, and a Zendesk customer link accepted, `tickets` are
re-keyed to `customer_key` (`gold.fact_zendesk_tickets`) and counted as cases in `gold.customer_360`. This uses
XDP1's code. Zendesk's status values were read only in search summaries, so open tickets are not counted. They are
listed as not read, as XDP1 does for Salesforce. A ticket without an organization has no `customer_key` and is in no
customer's row.

**Personal data.** `users.name` and `users.email` are a person's name and e-mail address. privacy.py's rules flag them
(P1 in a table of people, P2), and the pack names them under the same rules. They are masked wherever privacy.py
masks. The gold tables do not read `users`.

## The demo

`multi_system_demo.tables(schemas=SERVICE)` adds a `zendesk` schema to the four demo schemas. It is only built when it
is asked for, and the four schemas are unchanged. The known answer, written in the test:

- 10 of 20 organizations have M3's customer number in `external_id`. All 10 are found in M3, so they are offered for
  Accept. Against Dynamics 365, Salesforce and E-Business Suite, 3 of 10 are found each (number series that overlap
  by chance), which makes them findings.
- Organization 95, Kilo Tools AB, has the same name after the legal form as Kilo Tools Oy, a different M3 customer.
  M5 sends it to review, and the two keep separate customer keys.
- 3 of 63 tickets have no organization. Customer 360 counts 60 Zendesk cases.

## Sources

Read on 27 December 2026. O marks a source of which only a search-engine summary was available, not the page itself.

- Learn, Power Query Zendesk Data connector (updated 2026-12-02): https://learn.microsoft.com/en-us/power-query/connectors/zendesk-data
- Learn, Fabric connector overview (updated 2026-11-25): https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview
- Learn, ServiceNow connector overview (updated 2026-04-29): https://learn.microsoft.com/en-us/fabric/data-factory/connector-servicenow-overview
- Learn, ServiceNow in a copy activity (updated 2026-08-04): https://learn.microsoft.com/en-us/fabric/data-factory/connector-servicenow-copy-activity
- Learn, mirroring overview (updated 2026-12-02): https://learn.microsoft.com/en-us/fabric/mirroring/overview
- O: Zendesk API reference, tickets: https://developer.zendesk.com/api-reference/ticketing/tickets/tickets/
- O: Zendesk API reference, organizations: https://developer.zendesk.com/api-reference/ticketing/organizations/organizations/
- O: Zendesk API reference, users: https://developer.zendesk.com/api-reference/ticketing/users/users/
- O: Zendesk custom ticket statuses (the status values, not used): https://developer.zendesk.com/api-reference/ticketing/tickets/custom_ticket_statuses
- O, not used for keys: ServiceNow community and third-party schema pages (incident, `caller_id` -> `sys_user`, `core_company` with `sys_id`)

Not yet tried live: see docs/LIVE-TEST.md.
