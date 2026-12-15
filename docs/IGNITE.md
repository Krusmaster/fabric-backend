# Three Fabric Ignite 2026 additions behind one switch (experimental)

Round IGF1, 14 December 2026. Three small additions that follow Microsoft Fabric features, all behind one operator
setting, `KRUSGRAPH_IGNITE`, which is **off by default**. Status: experimental. Unit-tested with Fabric's REST API
replaced by test doubles (`tests/test_igf1_ignite.py`); not tried against a Fabric tenant by us.

- **Off** (unset, or any value other than `1`, `true`, `yes`, `on`): `tools/list`, every tool answer and the website are
  byte for byte what they were before IGF1. The two new parameters are left out of `tools/list` and ignored if a client
  sends them anyway; `tests/golden/hosted_listing.json` is unchanged.
- **On**: the three additions below. The code is `fabric_backend/ignite.py`.

Every Microsoft page below was read on 14 December 2026; the date in brackets is the page's own "updated" date.

## 1. Refresh the SQL analytics endpoint's metadata before reading

`plan_backend` and `validate_plan` read a lakehouse through its SQL analytics endpoint. A Delta table written a few
minutes ago may not be in the endpoint's metadata yet. With the switch on and a lakehouse as the source:

- the answer gets `sql_endpoint_metadata` with `state: offered`: the call Fabric documents, the permission and the
  role it needs, and the words "pass `refresh_metadata=true`". Nothing is sent.
- with `refresh_metadata=true`, Krusgraph sends that call once **before** it reads, waits a bounded time (about half a
  minute at most) and then reads whatever the refresh answered. `state` is `refreshed` (with `tables`, a count per
  status, and `not_synced`, the names of at most ten tables whose sync did not succeed), `refused` (with the HTTP status;
  for 401/403 the permission and the role are named), `accepted`, `failed`, `timeout` or `not_sent`, each with the reason.
  A refresh that did not happen never stops the plan or the check.
- a source that is not a lakehouse gets nothing extra.

What Microsoft documents, and what Krusgraph sends:

| | Microsoft Learn | Krusgraph |
| --- | --- | --- |
| Call | `POST https://api.fabric.microsoft.com/v1/workspaces/{workspaceId}/sqlEndpoints/{sqlEndpointId}/refreshMetadata` | the same; the endpoint id is the lakehouse's `properties.sqlEndpointProperties.id` |
| Body | optional: `recreateTables`, `tables` (at most 25, `{schema, tableNames}`), `timeout` (default 15 minutes); "When omitted or empty, all tables are refreshed" | `{}`: all tables; `recreateTables` is never sent |
| Answer | `200` with `TableSyncStatuses` (`tableName`, `status` Success, Failure or NotRun), or `202` with `Location`, `x-ms-operation-id` and `Retry-After` (a long running operation) | polls `GET /v1/operations/{id}`, then reads `GET /v1/operations/{id}/result` |
| Permission | delegated scope `Item.ReadWrite.All`; "contributor or higher workspace role" | the signed-in user's own token; nothing else is asked for |

Sources: [Items - Refresh Sql Endpoint Metadata](https://learn.microsoft.com/en-us/rest/api/fabric/sqlendpoint/items/refresh-sql-endpoint-metadata)
(updated 17 November 2026) and [Long running operations](https://learn.microsoft.com/en-us/rest/api/fabric/articles/long-running-operation)
(updated 1 December 2026).

## 2. The semantic model as a data source of the data agent

`create_data_agent` takes `semantic_model`: a semantic model of the workspace by name or id, or `built` for the one
Krusgraph built from the same source and schema (`create_semantic_model`). As with every creating tool, the dry run comes
first and Fabric changes only with `dry_run=false`.

- The dry run names the model under `semantic_model` (`found`, `id`, `from_this_plan`) and adds the call to `rest`. It
  also shows, for reference, the same source as Microsoft's item definition writes it (`definition_part`:
  `Files/Config/draft/semantic_model-<name>/datasource.json` with `type: semantic_model`); that part is not sent.
- With `dry_run=false`, before the agent is published, Krusgraph adds the model with
  `POST …/dataAgents/{id}/staging/datasources` and `{type: FabricItem, itemReference: {referenceType: ById, itemId, workspaceId}}`,
  or reuses it when the agent already has it. It writes no examples, topics, instructions or table selection for the
  model.
- No such model: the dry run says so, and `dry_run=false` answers kind `not_found` and changes nothing. A missing
  permission answers kind `consent`, as every other step. Any other refusal is said under `result.semantic_model`, and
  the rest of the agent stands.

What Microsoft documents:

- [Staging - Create Datasource](https://learn.microsoft.com/en-us/rest/api/fabric/dataagent/staging/create-datasource)
  (updated 15 September 2026): `DataAgentSupportedItemType` lists `SemanticModel` ("Power BI semantic model."); scopes
  `Item.ReadWrite.All` or `DataAgent.ReadWrite.All`; "Data Agent configuration management is currently in Preview".
- [Data Agent item definition](https://learn.microsoft.com/en-us/rest/api/fabric/articles/item-management/definitions/data-agent-definition)
  (updated 11 February 2026): `datasource.json` with `$schema`, `artifactId`, `workspaceId`, `displayName` and `type`,
  whose values include `semantic_model`.
- [Fabric data agent creation](https://learn.microsoft.com/en-us/fabric/data-science/concept-data-agent) (updated 11
  December 2026): the agent uses "Natural language to DAX (NL2DAX) for Power BI datasets (Semantic Models)".
- [Configure semantic model sources in Fabric data agent](https://learn.microsoft.com/en-us/fabric/data-science/data-agent-semantic-model-sources)
  (updated 11 December 2026): configuring the source inside the agent is a preview and initially needs Write permission
  on the model; topics are not yet available for semantic model sources. This is why Krusgraph adds the source only.

## 3. Capacity answers name workspace-level surge protection

An answer of kind `capacity` or `throttled` gets `surge_protection`: what Microsoft documents workspace-level surge
protection for (a capacity admin caps how much compute a single workspace can consume over a rolling 24 hours), where
it is set (OneLake catalog → Govern → Capacities → the capacity → Surge protection → Workspace consumption), who sets it
(a capacity admin), that it works only with provisioned capacity (not F0), and the page. The `error` and `hint` stay as
they are. Krusgraph never changes a capacity setting.

Source: [Manage surge protection, Workspace-level surge protection](https://learn.microsoft.com/en-us/fabric/enterprise/surge-protection#workspace-level-surge-protection)
(updated 20 November 2026).

## Known with the switch on

- The golden answers and listing (`tests/test_golden.py`) record the switch off, so they differ when it is on. The read-only listing stays under its size cap with the switch on (84 817 characters, cap 84 850; 84 465 off):
  room was made by cutting repetition from nine existing read-only tool descriptions, not by raising the cap
  (`tests/test_igf1_ignite.py` checks it).
- Item 3 applies to the answers that pass through the tools' common error handling (`errors.safe`).
