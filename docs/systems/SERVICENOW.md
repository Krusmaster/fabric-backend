<!-- written by tools/system_pages.py from fabric_backend/page_templates/systems/servicenow.md: edit that file -->
# ServiceNow

ServiceNow's tables extend each other: an incident is also a task. A copy can also bring a value or the text shown for it,
and a column of shown texts cannot be joined to anything. Krusgraph has a source card for the system and says plainly that the
field names have not been read.

**Kind:** Service desks. **Keys:** `sys_id`, not read in ServiceNow's documentation. **Switch:** `KRUSGRAPH_SERVICE_DESKS`.

One page of [the systems overview](../SYSTEMS.md); the same page is on the site at [krusgraph.com/docs/systems/servicenow](https://krusgraph.com/docs/systems/servicenow).

## From the system to Fabric items

```mermaid
flowchart LR
  S["ServiceNow"] --> P["Copy job, or a pipeline, with the ServiceNow connector"]
  P --> L["OneLake: tables in a lakehouse, copied in full each run"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```

## The way into Fabric

- **Copy job** (rule I5) with the ServiceNow connector, as a full load: every run copies the tables again. A pipeline's copy
  activity does the same. Sign-in is Basic; a gateway is optional: [Learn, ServiceNow](https://learn.microsoft.com/en-us/fabric/data-factory/connector-servicenow-overview).
- **Ask for the actual value.** The copy activity can take the actual value or the displayed one, and Learn asks for the actual:
  [Learn, copy activity](https://learn.microsoft.com/en-us/fabric/data-factory/connector-servicenow-copy-activity).
- **Dataflow Gen2 and mirroring**: ServiceNow is in neither [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview)'s Dataflow Gen2 list nor [the mirroring
  list](https://learn.microsoft.com/en-us/fabric/mirroring/overview).

## Keys to expect

- `sys_id` on each table, by general knowledge. Look in your instance's dictionary before you build on it.
- A reference column, such as an incident's company, holds the other table's `sys_id` when the actual value was copied.
- The number people quote (`INC001`) is `number`. It is for people and for search, not for joins.

## What Krusgraph knows

Behind `KRUSGRAPH_SERVICE_DESKS`: a source card with the tables `incident`, `task`, `core_company`, `customer_account`, `cmdb_ci`,
`sc_req_item` and `sys_user`, each marked "field names not read". There is no pack and no customer master, so ServiceNow takes
no part in the match across systems yet.

## Traps

- **Displayed values break the joins.** If `company` holds "Alpha AB" and not an id, the copy took the displayed value. Change the
  setting and load again.
- **Incident and task overlap.** Counting both counts each incident twice.
- **A full load is a picture of now.** What changed between two loads is not in it, so keep the earlier ones if you need history.

## Data products

Krusgraph drafts [every item it builds](https://krusgraph.com/docs/items) from these tables once the plan is checked.

With other systems: none yet. The card asks which table holds your customers, and which field holds their number in the ERP.
With that answer the link can be confirmed by hand.

## A first step

Save the two files:

`data/core_company.csv`:

```csv data/core_company.csv
sys_id,name
c1,Alpha AB
c2,Bravo AB
c3,Charlie AS
```

`data/incident.csv`:

```csv data/incident.csv
sys_id,number,company
a1,INC001,c1
a2,INC002,c1
a3,INC003,c2
```

[Install the command](https://krusgraph.com/local) and ask what the names alone give:

```bash
krusgraph relationships --folder data --human
```

```text
source: 2 table(s) from data (schema data, 2 tables)
2 tables, 0 with keys, 0 relationships
next: krusgraph plan with the same source checks these against the rows
```

`sys_id` is in every table, so it says nothing about which one it belongs to. Give `plan_backend` the keys and the link:

```json plan_backend
{"keys": {"incident": ["sys_id"], "core_company": ["sys_id"]},
 "confirmed": [{"source": "incident", "source_cols": ["company"], "target": "core_company", "target_cols": ["sys_id"]}]}
```

```text
2 tables, 2 with keys, 1 relationships
  key core_company(sys_id)  [K1]
  key incident(sys_id)  [K1]
  incident.company -> core_company.sys_id  [confirmed]
```

`validate_plan` then counts whether every incident finds its company. If none does, suspect displayed values.

## Not read, not tried

- ServiceNow's own documentation: the table fields, and how tables extend each other, are general knowledge here.
- Which names the connector gives the columns.
- Not yet tried live.

## Sources

- Microsoft Learn: [the ServiceNow connector](https://learn.microsoft.com/en-us/fabric/data-factory/connector-servicenow-overview), [its copy
  activity](https://learn.microsoft.com/en-us/fabric/data-factory/connector-servicenow-copy-activity), [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) and [the mirroring
  overview](https://learn.microsoft.com/en-us/fabric/mirroring/overview), read 27 December 2026.
- In the repository: [service desks](../SERVICE-DESKS.md).
- Krusgraph is independent and not affiliated with ServiceNow.
