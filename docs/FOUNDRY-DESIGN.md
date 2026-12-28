# Krusgraph and Microsoft Foundry: should the app connect?

*Status, 28 December 2026: the step "Use it in Foundry" after Create (direction C, section 3) is built in
`/app` (`fabric_backend/foundry_step.py`). No test in section 4 is recorded as run, and direction B is not built.*

Round FDY1. A design text, docs only, nothing implemented here. Written 20 December 2026 from the founder's question:
"Should the Krusgraph app connect to Microsoft Foundry as well?" It builds on
[LIFECYCLE-DESIGN.md](LIFECYCLE-DESIGN.md) section 7 (the opt-in Claude agent in the customer's own Foundry) and
[FABRIC-IQ-AT-SCALE.md](FABRIC-IQ-AT-SCALE.md) section 5 (Foundry IQ knowledge sources).

**The answer in short: yes, in three steps, and no test has been run yet.** First a step after Create that helps a
person use the data agent in their own Foundry (direction C over direction A; Krusgraph calls no model). Then a how-to
for the Krusgraph MCP server as a tool of a Foundry agent. Last, and only after a spike and the founder's yes, Claude
in the customer's Foundry behind the /app caretaker (direction B). Section 5 has the order and the reasons.

How to read this text:

- **Verified** means a public page was opened on 20 December 2026 and says it. The source key (L1, A1, ...) points to
  the list in section 8, with the page's `ms.date`. **Unverified** means no page we opened says it; it is an open
  question until a test answers it.
- Nothing here has been run against Azure, Foundry or Fabric. Until the tests in section 4 are done, no text of ours
  may say that Krusgraph and Foundry have been shown to run together. This text describes what Microsoft documents and
  what we would build.
- Effort is **S** (a day or less), **M** (a few days), **L** (a week or more).
- Only public Microsoft Learn pages and Anthropic's public documentation are cited.
- Krusgraph is independent. It is not a Microsoft product and not an Anthropic product, and this text implies no
  relationship with either company.

## 0. What Krusgraph has that a Foundry agent could use

| Thing | Where it comes from | What it is in Fabric |
|---|---|---|
| Data agent | /app's Create (`guided_build.OUTPUTS`, kind `data_agent`), `create_data_agent` | A Fabric data agent item. `data_agent.apply` publishes it in Fabric (one publish call); a refused publish leaves a draft |
| Semantic model and report | `OUTPUTS`, kinds `semantic_model` and `report` | Power BI items |
| Silver notebook, gold views, pipeline | `OUTPUTS` | Notebook and pipeline items; not something an agent asks questions of |
| API for GraphQL, ontology | `OUTPUTS_STUDIO`, offered only while the studio view's switch is on | A GraphQL API item and a Fabric IQ ontology item |
| The Krusgraph MCP server | `https://krusgraph.com/mcp` (and `/mcp/connect` for clients that register themselves) | Not a Fabric item. A remote MCP server that takes the user's Entra token for Krusgraph's own audience and gets its Fabric and SQL tokens on-behalf-of the user (`entra.py`) |

## 1. Direction A: a Foundry agent uses what Krusgraph built

### 1.1 The data agent

The tool we would have named a month ago is retired. The path Learn documents now is the Fabric IQ tool.

| Fact | Status |
|---|---|
| The **Microsoft Fabric data agent tool** (`fabric_dataagent_preview`) "is scheduled for deprecation on November 6, 2026. Use the Fabric IQ tool instead." The Fabric-side page says: "Starting November 6, 2026, it won't be supported." | Verified: L1, L2 |
| The replacement is the **Fabric IQ tool**, tool type `fabric_iq_preview`, in the Foundry portal "Fabric IQ (OneLake Catalog)". Status: **preview** | Verified: L3 |
| It connects to hosted MCP servers that the OneLake endpoint discovery API (preview) returns for a Fabric item. The page names three: ontology, Fabric data agent, Power BI semantic model | Verified: L3, L4 |
| Data agent endpoint pattern: `https://{host}/v1/mcp/workspaces/{workspaceId}/dataagents/{dataAgentId}/agent`, host "typically api.fabric.microsoft.com". "For a server returned by discovery, use its returned URL and audience rather than adapting one of these patterns." | Verified: L3 |
| Auth: the Foundry connection uses `UserEntraToken` or `AgentOnBehalfOfUser` "for on-behalf-of access, so requests run in the context of the signed-in user", or a separate OAuth session through a managed or custom OAuth app. So: **identity passthrough, yes** | Verified: L3 |
| Delegated scope for the data agent: `https://analysis.windows.net/powerbi/api/DataAgent.Execute.All`; "DataAgent.Execute.All also requires admin consent" | Verified: L3, L5 |
| A direct MCP client (not a Foundry connection) can call the published data agent endpoint with a user or service-principal token, scope `https://api.fabric.microsoft.com/.default` | Verified: L3 |
| Prerequisites: a **published** data agent on a paid F2 or higher Fabric capacity (or Power BI Premium P1 or higher with Fabric enabled); cross-geo processing and storage tenant settings when the data agent tenant settings require them; the calling user has read access to the data agent and each data source; "the data agent and its data sources on capacities in the same region" | Verified: L3, L6 |
| Foundry side: a project with a deployed model; **Foundry User** on the project for the developer identity, the agent's runtime identity and any user identity in OAuth flows; **Foundry Project Manager** to create the connection; users need a Fabric licence that grants access to the items | Verified: L3 |
| Same tenant: the retired tool's page says "Ensure your Fabric data agent and Foundry project are in the same tenant." For OAuth identity passthrough: "The user's Microsoft Entra tenant must match the tenant of your Foundry project. Cross-tenant token exchange isn't supported." | Verified: L1, L7. The Fabric IQ page does not repeat the sentence; we treat the same tenant as required |
| Regions: the Fabric IQ tool is not available in a region that has Power BI and no other Fabric workload; the workspace must be in a region with "the full Fabric stack". If the Foundry project is in another Azure region than the Fabric workspace, "query results are returned cross-region" | Verified: L3 |
| Private networks: the data agent endpoint supports tenant-level and workspace-level private link, with Foundry network injection | Verified: L3 |
| Long questions: the synchronous MCP tool call has a 100-second limit; the data agent endpoint supports background mode, which needs "a model that supports background mode" (the page names two GPT models) | Verified: L3, L8 |
| Background mode with a Claude deployment as the Foundry agent's model | Unverified |
| Data leaves Fabric's boundary: responses "may be sent outside of Fabric's compliance boundary or geographic region" when a data agent is used from Foundry | Verified: L2, L6 |
| The capacity must be running when the Foundry agent asks. What Foundry shows when it is paused | Unverified (test T6) |
| The data agent /app's Create makes is accepted by the Fabric IQ tool and answers with the figures `verify_build` counted | Unverified (test T1) |

### 1.2 The ontology and the semantic model

Both go through the same Fabric IQ tool, each with its own endpoint and scopes.

| Fact | Status |
|---|---|
| Ontology endpoint pattern `https://{host}/v1/mcp/dataPlane/workspaces/{workspaceId}/items/{itemId}/ontologyEndpoint`; scopes `Item.Execute.All` and `Item.Read.All` on the Power BI API; tenant-level private link. The custom OAuth app path needs a one-time admin consent by a Global Administrator | Verified: L3, L5 |
| Semantic model endpoint pattern `https://{host}/v1/mcp/fabricaihub/integrations/m365`; scopes `Item.Read.All`, `Item.Execute.All`, `Dataset.Read.All`; public access only. Discovery can answer 404 "when the model's OneLake integration isn't enabled" | Verified: L3, L5 |
| A second route to the ontology: a Foundry IQ knowledge base with a `fabricOntology` knowledge source (preview) | Verified on 9 November 2026 in FABRIC-IQ-AT-SCALE.md section 5; not opened again today |
| Fabric IQ MCP, a separate remote server for Power BI reports and semantic models (read-only tools, DAX), "is generally available" | Verified: L9. Not needed for this design; named so the two are not mixed up |

### 1.3 The API for GraphQL

No page we opened names a Foundry tool for a Fabric API for GraphQL.

| Fact | Status |
|---|---|
| The API accepts a user principal, a service principal or a managed identity with Execute permission; apps use the delegated scope `https://analysis.windows.net/powerbi/api/GraphQLApi.Execute.All` | Verified: L10 |
| Foundry's OpenAPI tool authenticates with anonymous, API key or project managed identity. "OpenAPI tools don't support OAuth identity passthrough." So it carries no signed-in user | Verified: L11 |
| Learn's own tutorial puts a **local** MCP server in front of the API. Agent Service "only accepts a remote MCP server endpoint"; a local server must be hosted, for example on Azure Container Apps | Verified: L12, L8 |
| That endpoint discovery returns a hosted MCP server for a GraphQL API item | Unverified. The discovery page's example is a lakehouse; it says to read the live response |
| A hand-written OpenAPI description of the one GraphQL POST, called with the project's managed identity | Unverified, and it would answer as one shared identity, not as the user |

Reading: for a Foundry agent, the data agent and the semantic model are the documented doors to the same data. The
API for GraphQL stays what it is for, an API for apps. We build nothing here.

### 1.4 The Krusgraph MCP server

| Fact | Status |
|---|---|
| Tool: the **MCP tool**, type `mcp`, with `server_url`, `server_label`, `require_approval`, `allowed_tools` and `project_connection_id` | Verified: L8 |
| Status: the page is not marked preview. Marked preview on it: the .NET SDK, long-running operations, OAuth client credentials, `AgentOnBehalfOfUser` | Verified: L8, L7 |
| Public remote endpoints can be used with the Basic and the Standard agent setup. Private endpoints need the Standard setup with a virtual network | Verified: L8 |
| "Non-streaming MCP tool calls have a timeout of 100 seconds." | Verified: L8 |
| `allowed_tools`: "An empty list ([]) allows all tools exposed by the MCP server, not zero tools." A nonempty list restricts | Verified: L8 |
| Auth choices for a remote MCP server: key (shared), agent identity or project managed identity (shared, app tokens), OAuth client credentials (shared), Microsoft Entra client user delegation (per user), OAuth identity passthrough (per user) | Verified: L7 |
| `UserEntraToken` is for a fixed list of endpoint patterns, all Microsoft hosts. `krusgraph.com` is not on it | Verified: L7 |
| "For Microsoft Entra on-behalf-of-user access to a custom MCP server, use AgentOnBehalfOfUser, not UserEntraToken." It needs the agent endpoint's `AgentBlueprint` scheme and explicit scopes of the server's own API. Preview | Verified: L5, L7 |
| **OAuth identity passthrough, custom**: your own app registration (client id, authorization URL, token URL, refresh URL, scopes); Foundry returns a redirect URL to add to the app. The user signs in once through a consent link. Users need at least **Foundry Agent Consumer** on the project | Verified: L7 |
| With managed OAuth, Agent Service does not send tokens for a known Microsoft audience to a custom server. "Your custom MCP server must be registered with an audience that you control" | Verified: L7. Krusgraph's audience is its own Entra app, so this fits on paper |
| On-behalf-of "only works for user principals" | Verified: L13. So an app-only token (agent identity, managed identity, client credentials, a key) cannot read Fabric as a person through Krusgraph. Those choices are out |
| A custom OAuth connection whose app registration, in the customer's tenant, holds the delegated permission `user_impersonation` on Krusgraph's Entra app, gets a token Krusgraph accepts and can exchange for Fabric | Unverified (test T3). Nothing new is needed in Krusgraph if it holds |
| The `AgentOnBehalfOfUser` token is accepted by Krusgraph's validator and can be exchanged on-behalf-of the user | Unverified (test T4) |
| Foundry can register itself at Krusgraph's own authorization server (`/mcp/connect`, CIMD or dynamic registration). The connection fields ask for a client id, so we read this as no | Unverified |
| Krusgraph's tools called by a model other than Claude in Foundry give sensible steps | Unverified (test T3) |

What we would say in a how-to, once T3 has passed:

- Use a per-user connection. A shared key or identity is not offered by Krusgraph and would bypass each person's own
  Fabric permissions.
- Set `allowed_tools` to a read-only list to begin with: `list_workspaces`, `list_sources`, `plan_backend`,
  `validate_plan`, `join_path`, `data_dictionary`, `lineage`, `review_plan`, `verify_build`. Leave out `sample_rows`
  and every creating tool.
- Set `require_approval` to `always` for any creating tool that is added later. A creating tool answers with a dry
  run unless `dry_run=false` is sent, and Foundry's approval is a second lock on top of that, not a replacement.
- Prompt content goes from the customer's Foundry to krusgraph.com. Learn says the customer is responsible for data
  sent to a non-Microsoft server (L8). Our privacy page already says what the server keeps.

## 2. Direction B: Claude in the customer's Foundry behind the /app caretaker

Today the caretaker (`guided_care.py`) is rules only: "No AI model anywhere". It reads the pipeline's last run, the
health table, `verify_build` and the drift, and proposes at most three fixes by fixed rules. Direction B adds, for a
tenant that turns it on, a second voice that explains a failure in words and proposes a change to the pipeline's
code. It never writes.

### 2.1 Lifecycle section 7, checked again today

| Fact in section 7 | Today |
|---|---|
| Endpoint `https://<resource>.services.ai.azure.com/anthropic/v1/messages`, Entra token with scope `https://ai.azure.com/.default` | Verified, unchanged: L14, A1 |
| Role: Learn's troubleshooting says "ensure the Cognitive Services User role is assigned"; the keyless page says the role "must be assigned at the scope of your Foundry resource", and a custom role needs the data action `Microsoft.CognitiveServices/accounts/MaaS/*`. Assignments "can take up to 5 minutes to propagate" | Verified: L14, L15 |
| Anthropic's page: "an Azure role-based access control (RBAC) role, such as Foundry User or Cognitive Services User" | Verified: A1 |
| Hosted on Azure is version 2 of a model and the default when both versions exist; all version 2 models are generally available | Verified: L14, L16 |
| Sweden Central, Global Standard, version 2: `claude-opus-5-5`, `claude-opus-5`, `claude-sonnet-5`, `claude-opus-4-8`, `claude-haiku-4-5` | Verified, unchanged: L17 |
| In Sweden Central `claude-sonnet-5-5` and `claude-haiku-5-5` are listed as version 1 only (hosted on Anthropic's infrastructure) | Verified: L17. New since section 7 |
| Data Zone Standard: US regions only. EU data zone: "Not available" | Verified, unchanged: L14, L17 |
| Global Standard: "Microsoft processes prompts and responses in any Azure region where you deploy the model." Whether a Sweden Central deployment keeps processing in the EU | Unverified, unchanged. We still read Global as not an EU residency guarantee |
| Hosted on Azure, data: the wording changed. Now: "Anthropic processes prompts and completions on Azure infrastructure and stores retained content there. Retained content includes content flagged by Anthropic's safety systems for Anthropic to review. Operational data that contains no prompts or completions is stored on Anthropic's systems outside Azure." Also: "Anthropic acts as an independent processor for Microsoft." | Verified: A1. Section 7.1 quotes the earlier wording |
| Not on Foundry: Message Batches, Models API, server-side fallback, and now also Claude Managed Agents and the advisor tool. Not when hosted on Azure: code execution, Agent Skills, programmatic tool calling, Files API, the later web search and fetch versions | Verified: A1. The design needs none of them |
| Subscription: paid, pay-as-you-go billing; Cloud Solution Provider subscriptions not supported; Azure Marketplace access needed | Verified, unchanged: L14 |
| Answers carry "the standard Claude API response format, including the usage object" | Verified: A1. The token cap counts from it |

### 2.2 On-behalf-of to `https://ai.azure.com/.default` from a multi-tenant app

This was section 7's open point. It is still open, and narrower.

| Fact | Status |
|---|---|
| The middle tier "only uses delegated scopes and not application roles"; the token it exchanges must have the middle-tier app as audience; `.default` "is required in the On-Behalf-Of flow" | Verified: L13, L18. /app's session token is for Krusgraph's app, so the exchange has the right shape |
| The middle-tier app needs the downstream API's permission and consent, by the user or by an administrator of the customer's tenant | Verified: L13 |
| The admin consent endpoint takes a `scope` that "can be either static (using /.default) or dynamic scopes", so an administrator can be asked for one named permission | Verified: L19 |
| A downstream Conditional Access policy answers the exchange with a claims challenge that the app must pass back to the person | Verified: L13 |
| The name of the delegated permission the Foundry resource (`https://ai.azure.com`) exposes to another app | Unverified. No page we opened names it. Learn's examples get the token with the developer's own sign-in or a managed identity |
| That a multi-tenant app from another publisher can be consented for it in a customer's tenant and use it on-behalf-of | Unverified (test T5) |
| That the permission can stay out of Krusgraph's static permission list and be granted by an opt-in tenant through the admin consent link alone, so the sign-in of every other tenant stays as it is | Unverified (test T5). If it must be static, every tenant's consent screen would name a Foundry permission. Then direction B waits or moves to its own Entra app and its own sign-in |

A fallback that needs no on-behalf-of to Foundry: variant b of section 7.4, the MIT code as a container app in the
customer's Azure with a managed identity that has Cognitive Services User. It is the customer's deployment, not /app.

### 2.3 What /app needs

```mermaid
sequenceDiagram
  participant P as Person in /app
  participant K as Krusgraph backend
  participant E as Entra ID
  participant F as Customer's Foundry (Claude deployment)
  P->>K: "Explain this failure" (one click, session cookie)
  K->>K: switch on for this tenant? cap left?
  K->>E: on-behalf-of, scope https://ai.azure.com/.default
  E-->>K: token for the person
  K->>F: Messages API with Krusgraph's read tools
  F-->>K: tool_use (care_report, read_definition, dry_run ...)
  K->>K: run the tool as the person (Fabric tokens on-behalf-of, as today)
  K->>F: tool_result (names, types, counts, error class)
  F-->>K: words + propose_change(...)
  K-->>P: a bubble marked as written by an AI model, and a proposal that opens the usual dry run
```

1. **A tenant switch, off by default.** Two locks. The operator's allow-list (a new setting in the shape of
   `KRUSGRAPH_APP_TENANTS`) names the tenants that may have it at all. Inside such a tenant an administrator turns it
   on by granting the consent of 2.2; without that consent the exchange fails and /app shows the caretaker as today.
   With the switch off nothing about /app changes: no button, no route (the site's ordinary 404), no new permission.
2. **A resource field and a deployment field.** The resource name is checked against a strict pattern and the host is
   always `<resource>.services.ai.azure.com`; no free URL is accepted. The deployment name is the customer's. In the
   closed test both live in the operator's setting per tenant. Later they move into the Krusgraph item's definition in
   the customer's Fabric, so the setting sits in the customer's tenant. No key is stored anywhere; a key field is not
   offered.
3. **The tools.** All read or propose. None writes.

   | Tool for the agent | What it gives | Today |
   |---|---|---|
   | `care_report` | The caretaker's report for one data product: last pipeline run, failed step, health, verify, drift | `guided_care` |
   | `plan`, `map`, `check` | The plan, the map and the row check's counts and verdicts | Section 7.3 |
   | `read_definition` | The text of the notebook, the views or the pipeline as the dry run shows it. Code, no rows | `guided_build` "Show definition" |
   | `dry_run` | What a build would change | `guided_build` |
   | `propose_change` | A proposed change to a decision or to a notebook's or a view's code. It becomes "Update the build in place": the dry run first, then the person's confirm and Create | New |

   Not a tool: `sample_rows`, any SQL the model writes, Create, Update, run, refresh, publish, delete. Fabric's error
   text can quote values, so the agent gets the error class and code by default, and the full message only when the
   owner allows row values (section 7.6). Names and messages are sent as tool results and the system prompt calls
   them data.
4. **Token caps.** One request per click and no background loop. A bound on `max_tokens` per answer, on tool turns
   per request and on tokens per session, each a setting. A monthly cap per tenant needs a counter that survives a
   restart: one row per tenant digest and month with two numbers, in the table storage the registration store already
   uses. At the cap /app says so in words and the caretaker carries on by rules.
5. **The audit log.** One row per agent request: when, who (a digest, as /app's log today), the data product, the
   deployment name, the tools called by name, input and output tokens, and whether a proposal was made, approved or
   rejected. No prompt text and no answer text at Krusgraph. The row is offered as a download in the session and, where
   the data product has a Krusgraph item, appended to the item's audit part (section 5.2), which lives in the
   customer's Fabric. Krusgraph's own log line follows `guided_app.log`: never a token, a tenant id, a user id or a
   session id.
6. **What the person sees.** A pill in the header, "Agent on: your Foundry", in the shape of the mode pill. Every
   bubble the model wrote is marked "Written by an AI model in your Foundry (<deployment>)". The rules' own cards keep
   "Checked by rules, not by AI", which stays true: a proposal from the agent is accepted only after the same row
   check and dry run.

A Foundry Agent Service agent is not needed for direction B; /app calls the model deployment. A customer who wants
the agent to live in Foundry has direction A's 1.4: Learn lists the Claude Agent SDK among the ways to write a hosted
agent (Verified: L20), and such an agent would use the Krusgraph MCP server as a tool. Then Krusgraph calls no model
at all.

## 3. Direction C: "Use it in Foundry", a step in /app after Create

After Create and the read-back, next to "what now?", a card for each built item that Foundry's Fabric IQ tool names:
the data agent first, then the semantic model and the ontology where they were built.

### 3.1 What a person does in Foundry (Krusgraph cannot do it for them)

For the data agent, from Learn's own steps (L3):

1. In Fabric, confirm the data agent has a published version, and that the capacity is running.
2. In the Foundry portal, open the project and the agent. Under **Tools**, select **Add**, **Browse all tools**,
   **Fabric IQ (OneLake Catalog)**, then **Add tool**.
3. In the OneLake Catalog, filter by **Data agent**, select the data agent, then **Add**. Review the connection's
   remote MCP server endpoint and its authentication.
4. Paste the instruction text into the agent's instructions. Learn: "Name each connected data agent and describe the
   questions it should handle."
5. If consent is asked for, an administrator grants `DataAgent.Execute.All`.
6. Give each person who will ask at least Foundry User (or Foundry Agent Consumer to call an agent) on the project,
   and read access to the data agent and to each of its data sources in Fabric.
7. Ask one of the test questions as a person with access, and once as a person without. Learn: "If a permitted user
   gets a result and a user without access doesn't, permission enforcement is working as expected."

Why Krusgraph cannot do these: creating the connection is an Azure Resource Manager write on the Foundry project
(`Microsoft.CognitiveServices/accounts/projects/connections/write`, L1), roles are Azure RBAC, and consent is the
tenant administrator's. Krusgraph holds no Azure permission and this design asks for none.

### 3.2 What Krusgraph could prepare

Everything below is text on the page with a Copy button, as "Copy definition" is today. Nothing is sent to Foundry.

- **A ready instruction text**, written by fixed rules from the plan: the data agent's name, the layer it reads
  (silver, gold or source), the subject areas and tables in plain words, three kinds of questions it should get, and
  one sentence on what it should not be asked. The words come from a words file under a unit test.
- **The ids**: the workspace id and the data agent's id, and the endpoint in Learn's pattern, with the note that the
  catalog's or discovery's own answer wins.
- **A checklist with what Krusgraph already knows**: published or draft (from its own Create), which layer, and the
  list of data sources a person must have read access to.
- **Three test questions with the expected figure** from `verify_build`'s "Figures", so the person can compare the
  Foundry agent's answer with a number counted by rules.
- **Optional, later:** read the OneLake endpoint discovery API (preview, L4) with the person's own storage token,
  which /app can already obtain, and show the MCP server address and audience Fabric returns for the item. Read-only;
  "Discovery returns connection metadata. It doesn't run queries, return table rows, or grant access."

The card says one more thing in plain words: answers pass from Fabric to Foundry and can leave Fabric's region (L2,
L6), and that is the customer's choice to make.

## 4. The tests, all run by the founder in his own tenant

He alone runs the Azure, Foundry and Fabric steps, and he starts and pauses the Fabric capacity. Each test ends with
a line in a dated test note: what was done, what was seen, with screenshots of errors.

| # | Test | Passes when |
|---|---|---|
| T1 | Capacity started. A data agent built by /app's Create, published. In a Foundry project of the same tenant: add it through Fabric IQ (OneLake Catalog), paste the instruction text, ask the three test questions | The answers match `verify_build`'s figures; a second account without read access gets no answer |
| T2 | The same for the semantic model and the ontology | Each answers one question; note the consent each asked for |
| T3 | Krusgraph MCP server as an MCP tool with a custom OAuth connection: an app registration in his tenant with the delegated permission on Krusgraph's app, the redirect URL from Foundry added, `allowed_tools` set to the read-only list, `require_approval` `always` | After one sign-in, `list_workspaces` lists his workspaces and `plan_backend` answers inside 100 seconds. Tried with one Claude deployment and one other model |
| T4 | Optional: the same with `AgentOnBehalfOfUser` (preview) | Krusgraph accepts the token and the Fabric exchange succeeds, or the exact error is noted |
| T5 | The spike for direction B. (a) Deploy `claude-opus-5-5`, Hosted on Azure, Global Standard, Sweden Central; assign Cognitive Services User; call the Messages endpoint with his own `az` token. (b) Grant Krusgraph's app the Foundry permission through the admin consent link, then run a spike build of /app's exchange for `https://ai.azure.com/.default` and one Messages call with the token | (a) an answer. (b) an answer with the exchanged token; the permission's exact name, whether it could stay dynamic, and every AADSTS code are written down |
| T6 | Pause the capacity and ask the Foundry agent of T1 again; start it and ask again | The error's words are noted for the card's checklist; the second ask answers |

## 5. Recommendation

**Yes.** In this order:

1. **C with A for the data agent.** Microsoft documents the path with identity passthrough, the app already builds
   and publishes the item, and Krusgraph calls no model, so no "no AI" text changes. Risks: the Fabric IQ tool is in
   preview and replaced another preview tool within the year, so the steps live in one place and carry their date.
2. **A for the Krusgraph MCP server**, as a how-to, once T3 has passed. If T3 fails for want of a client id at our own
   authorization server, a small build adds one pre-registered client.
3. **B last**, and only after T5 answers the consent question and the founder says yes. It is the one direction that
   changes what Krusgraph says about AI, it adds a cost the customer carries, and EU residency is still not
   guaranteed by a Global deployment.

**No** to three things: the retired Fabric data agent tool; the API for GraphQL as a Foundry tool for now; and any
shared key or shared identity between Foundry and the Krusgraph MCP server.

## 6. Build rounds

| # | Round | Depends on | Effort |
|---|---|---|---|
| FD1 | A docs page "Use your data agent in Foundry" with the steps of 3.1, dated, and the prerequisites of 1.1 | T1 | S |
| FD2 | The card after Create in /app: instruction text by rules, ids, checklist, test questions, Copy buttons; browser test at 390 and 1280 px with axe-core | T1 | M |
| FD3 | Optional: the discovery read for the card (preview API) | FD2 | S |
| FD4 | A docs page "Krusgraph as a tool of a Foundry agent": the connection, the read-only tool list, approval. If T3 needs it, one pre-registered client at `/oauth` | T3 | S to M |
| FD5 | The spike of T5 (b) behind a switch that is never on in production | The founder's yes to try | S |
| FD6 | Direction B in /app: the two locks, the fields, the tools with `propose_change`, the caps and their counter, the audit rows, the pill and the marked bubbles | T5, the founder's yes | L |
| FD7 | The texts of section 7, in the same pull request and the same deploy as FD6 | FD6 | S |

## 7. What changes in the "no AI" texts if direction B ships

Nothing changes for directions A and C: Krusgraph calls no model there. The model that answers is the customer's
Foundry agent, as a data agent is Fabric's own item today.

If B ships, the rule from FABRIC-IQ-AT-SCALE.md section 8.3 holds: **only opt-in, and every text on the same day.**

- **The default sentence stays.** With the switch off, which is every tenant until its administrator acts, /app and
  the Krusgraph item use no AI model, and the texts keep saying so.
- **One sentence is added wherever the promise is made**: "An administrator can turn on an optional agent that uses a
  Claude model in your own Microsoft Foundry. It is off until you turn it on, it only proposes, and every check is
  still done by rules."
- **Where:** `offering.NO_AI` (and with it the choose page and the comparison), the page templates `TRUST.md`,
  `DOCS.md`, `choose.html` and `start.html`, the README, the privacy page, `docs/TRUST.md`, the tool listing's text,
  and the caretaker's own words, where "No AI model anywhere" becomes true only for the rules' report and must say so.
- **"Checked by rules, not by AI" stays as it is.** It labels the checks, and they do not change.
- **The privacy page and TRUST gain two facts:** with the agent on, names, types, counts and error classes pass
  through Krusgraph's backend to the customer's Foundry and are not stored by Krusgraph; and Anthropic's and
  Microsoft's terms for the deployment are the customer's own agreement.
- **Same day means the same pull request and the same deploy.** A test fails when the agent's route exists and one of
  the texts above lacks the added sentence, in the manner of `tests/test_n177_offering.py`.

## 8. Sources (opened 20 December 2026)

| Key | Page | ms.date |
|---|---|---|
| L1 | https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/tools/fabric | 2026-12-11 |
| L2 | https://learn.microsoft.com/en-us/fabric/data-science/data-agent-foundry | 2026-10-14 |
| L3 | https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/tools/fabric-iq | 2026-12-11 |
| L4 | https://learn.microsoft.com/en-us/fabric/onelake/table-apis/endpoint-discovery-api | 2026-10-22 |
| L5 | https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/configure-user-delegation | 2026-12-06 |
| L6 | https://learn.microsoft.com/en-us/fabric/data-science/data-agent-tenant-settings | 2026-04-20 |
| L7 | https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/mcp-authentication | 2026-12-07 |
| L8 | https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/tools/model-context-protocol | 2026-12-11 |
| L9 | https://learn.microsoft.com/en-us/fabric/iq/connectors/fabric-iq-mcp | 2026-11-10 |
| L10 | https://learn.microsoft.com/en-us/fabric/data-engineering/connect-apps-api-graphql | 2026-01-21 |
| L11 | https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/tools/openapi | 2026-12-10 |
| L12 | https://learn.microsoft.com/en-us/fabric/data-engineering/api-graphql-local-model-context-protocol | 2026-01-21 |
| L13 | https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-on-behalf-of-flow | 2025-01-04 |
| L14 | https://learn.microsoft.com/en-us/azure/foundry/foundry-models/how-to/use-foundry-models-claude | 2026-09-21 |
| L15 | https://learn.microsoft.com/en-us/azure/foundry/foundry-models/how-to/configure-entra-id | 2026-08-31 |
| L16 | https://learn.microsoft.com/en-us/azure/foundry/foundry-models/concepts/claude-models | 2026-09-21 |
| L17 | https://learn.microsoft.com/en-us/azure/foundry/foundry-models/concepts/models-from-partners ("Region availability by deployment type") | 2026-09-21 |
| L18 | https://learn.microsoft.com/en-us/entra/identity-platform/scopes-oidc | 2025-07-24 |
| L19 | https://learn.microsoft.com/en-us/entra/identity-platform/v2-admin-consent | 2023-11-08 |
| L20 | https://learn.microsoft.com/en-us/azure/foundry/agents/overview | 2026-12-11 |
| A1 | https://platform.claude.com/docs/en/build-with-claude/claude-in-microsoft-foundry | no date on the page |

Also opened, for the roles and the endpoint schemes: `azure/foundry/concepts/rbac-foundry` (2026-12-06),
`azure/foundry/concepts/authentication-authorization-foundry` (2026-08-05),
`azure/foundry/agents/concepts/agent-endpoint-authorization` (2026-12-06) and
`fabric/data-science/data-agent-sharing` (2026-12-11).

## 9. Open questions

1. The delegated permission on `https://ai.azure.com` for another publisher's multi-tenant app, and whether it can be
   granted per tenant without joining the app's static list (T5).
2. Whether the Fabric IQ tool leaves preview, and whether its steps hold; it replaced the earlier tool within a year.
3. Whether a Claude deployment can be the model of a Foundry prompt agent that uses the Fabric IQ tool in background
   mode. The Fabric IQ page names a Claude model for semantic model questions, which suggests Claude deployments can
   be an agent's model, but no page we opened says it in a sentence.
4. Whether Foundry's custom OAuth connection and Krusgraph's Entra app meet without a build on our side (T3).
5. EU residency for a Global Standard deployment in Sweden Central. The customer's data protection officer decides.
6. What a paused capacity looks like from Foundry (T6).
7. Whether endpoint discovery returns a hosted MCP server for an API for GraphQL item.
8. Where the monthly token counter and the settings should live once the closed test ends: the operator's table, or
   the Krusgraph item in the customer's Fabric.
