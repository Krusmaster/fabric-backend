# Running Krusgraph in your own Azure tenant

Round SELFHOST4, 27 December 2026. This page describes the code on `main` as it is today: what you can run in your own
tenant now, step by step, and what is still missing. The steps follow the maintainer's own deployment. Each step below
says what it rests on (the code, a Microsoft Learn page). Nothing on this page is legal, regulatory or compliance advice.

Contents:

1. [Who this is for](#1-who-this-is-for)
2. [The architecture](#2-the-architecture)
3. [What exists today, step by step](#3-what-exists-today-step-by-step)
4. [What is missing](#4-what-is-missing)
5. [Network](#5-network)
6. [Updates and versions](#6-updates-and-versions)
7. [Sources](#7-sources)

## 1. Who this is for

For an organisation that wants the Krusgraph server to run in its own Azure subscription, under its own Microsoft
Entra tenant, with its own app registration, network and logs, instead of using the hosted service at krusgraph.com.
A common reason is a policy that third-party services which handle the organisation's data, or sign-ins to it, are
assessed and registered as outsourcing or as ICT third-party arrangements (for example under the EU's DORA for
financial entities). Whether running the software yourself changes that assessment is a question for your own risk,
legal and compliance functions; this page does not answer it. Updates, support or any other service from the
maintainer would still be an arrangement with a third party.

The reader is expected to know Azure (resource groups, Container Apps or another container host, Key Vault), Entra app
registrations and admin consent, and a command line with the Azure CLI. The terms under which the code may be used are
in the [LICENSE](../LICENSE) file at the repository root; read it before you run the server in production.

## 2. The architecture

What follows is how the code is built. It is not the result of an external review or test.

```
 MCP client (Claude, VS Code, Cursor, ...)
        |  HTTPS, the user's Entra access token for YOUR app
        v
 +------------------------------------------------------+
 | Krusgraph server container (your subscription)       |
 |  /mcp            MCP endpoint (Streamable HTTP)      |
 |  /healthz        probe; /health for uptime checks    |
 |  website pages   (see "What is missing")             |
 +------------------------------------------------------+
        |  on-behalf-of exchange at login.microsoftonline.com, with your app's credentials
        v
 Fabric REST API, OneLake, the SQL analytics endpoint (TDS), Power BI REST
        (each call runs as the signed-in person, with that person's own Fabric permissions)
```

**One container.** The `Dockerfile` builds in two stages: Node 22.12 builds the editor of the Fabric workload, then
Python 3.12-slim runs the server (`fabric-backend-server`, Uvicorn, port 8000) with the ODBC Driver 18 for SQL Server,
used to read the SQL analytics endpoint over TDS. The process runs as an unprivileged user (uid 10001). The build
argument `KRUSGRAPH_COMMIT` puts the git commit on `/healthz`.

**The user's own sign-in (on-behalf-of).** With `MCP_PUBLIC_URL`, `ENTRA_CLIENT_ID` and a client secret set, the server
answers an unauthenticated call to `/mcp` with a 401 that points the client at
`/.well-known/oauth-protected-resource` (RFC 9728). The client signs the person in with Entra and sends an access
token for your app. The server checks the token (signature from Entra's published keys, issuer per tenant, audience =
your app, the delegated scope `user_impersonation`, and the allowed tenants) and exchanges it on-behalf-of the user for
a Fabric token and a SQL token (`fabric_backend/entra.py`). The app holds delegated permissions only, no application
permissions, so the server can do in Fabric what the signed-in person can do there and nothing more. The delegated
permissions and what each tool uses them for: [SCOPES.md](SCOPES.md). On-behalf-of is described in Microsoft's
[OAuth 2.0 On-Behalf-Of flow](https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-on-behalf-of-flow).

**What is kept, and where.** Krusgraph is built to keep as little as it can; this is what the code does:

| What | Where | How long |
| --- | --- | --- |
| The on-behalf-of tokens for Fabric and SQL | memory of the replica, keyed by a hash of the user's token | until shortly before they expire; at most 5 000 entries |
| Sample rows you ask for, query results | memory, for the length of the call | not kept after the answer |
| Table and column names and counts | memory, for the length of the call, and the next two rows | as in the next two rows |
| Background operations of the Fabric editor and of `/app`, with their answers (names, counts, Fabric's messages) | Azure Table Storage in your subscription when `KRUSGRAPH_REGISTRATION_STORE` names a table, else memory | readable for 2 days, then deleted by a sweep; a file downloaded from the editor 10 minutes |
| The guided path's decisions, with table and column names | the same place | 4 hours after the latest change, then the same sweep |
| One usage line per tool call: tool, outcome, duration, dry run or not (no user, name, table, query or result) | the container's console output (stdout) | as long as your log destination keeps it; `KRUSGRAPH_USAGE_LOG=0` turns it off |
| Uvicorn's access line per request, with the client's IP address | console output | as above; `KRUSGRAPH_ACCESS_LOG=0` turns it off |
| Encrypted sign-in records, Microsoft's refresh token among them | Azure Table Storage in your subscription, **only** if you turn on client registration (step 3.5) | 10 minutes to at most 90 days per record ([CLIENT-REGISTRATION.md](CLIENT-REGISTRATION.md)) |

What the AI client does with the answers it receives is outside the server: the tool answers (names, counts, any sample
rows) go to the MCP client and, through it, to the model the client uses. Choose the client and its settings with that
in mind; `KRUSGRAPH_NO_ROW_VALUES=1` (step 3.3) keeps row values out of the answers.

**What changes Fabric.** The creating tools answer with a dry run unless called with `dry_run=false`, and none of them
deletes an item. `KRUSGRAPH_READ_ONLY=1` registers no tool that creates or changes anything in Fabric;
`KRUSGRAPH_CONFIRM_WRITES=1` makes a write ask the person first ([CONFIRM-WRITES.md](CONFIRM-WRITES.md)).

## 3. What exists today, step by step

These steps use only what is in the code on `main` today. They follow what the maintainer's own deployment does
(`deploy/azure_containerapp.py`, [OPERATIONS.md](OPERATIONS.md)), written out as plain `az` commands, because the deploy
script in `deploy/` is written for the maintainer's own tenant and checks for it (section 4). Read each command before you
run it in your tenant. The self-hosting switches (`KRUSGRAPH_TENANT_MODE`, `KRUSGRAPH_TENANT_ID`, `KRUSGRAPH_SELF_HOSTED`;
[OPERATIONS.md](OPERATIONS.md) section 10) are on `main` since 27 December 2026 and not in the tag `v0.8.0`.

**Do not build from `v0.8.0` for these steps.** It is the newest tag (27 December 2026), and it is from 28 October: an
image built from it ignores `KRUSGRAPH_READ_ONLY`, `KRUSGRAPH_CONFIRM_WRITES`, `KRUSGRAPH_CONFIRM_KEY`,
`KRUSGRAPH_NO_ROW_VALUES`, `KRUSGRAPH_SERVER_KEY` and the self-hosting switches, without saying so. Until there is a later
tag, build from a commit on `main` that you have chosen, and note which.

Variables used below (choose your own):

```bash
RG=rg-krusgraph; LOC=swedencentral; ACR=<your registry name>; ENV=cae-krusgraph; APP=krusgraph
DOMAIN=mcp.example.org        # a host name under a domain verified in your Entra tenant (step 3.2)
TENANT=<your tenant id>
```

### 3.1 Build the image from source

Pick one commit and keep to it: a version tag later than `v0.8.0` when there is one (section 6), else a commit on `main`
that you have read. The commands below name the image by that commit.

```bash
git clone https://github.com/Krusmaster/fabric-backend && cd fabric-backend
git checkout <commit>                   # or a tag later than v0.8.0; `git tag` lists them
REF=$(git rev-parse --short=12 HEAD)    # the image's tag
```

Either build in your own Azure Container Registry (nothing is built on your machine):

```bash
az group create -n $RG -l $LOC
az acr create -n $ACR -g $RG --sku Basic --admin-enabled false
az acr build -r $ACR -t krusgraph:$REF --build-arg KRUSGRAPH_COMMIT=$(git rev-parse HEAD) .
```

or locally, then push to the registry you use:

```bash
docker build -t krusgraph:$REF --build-arg KRUSGRAPH_COMMIT=$(git rev-parse HEAD) .
```

The build needs Docker Hub (the `node` and `python` base images), the npm registry (about 712 packages for the editor;
the editor step gives Node an 8 GB heap), PyPI and `packages.microsoft.com` (the ODBC driver). Python packages are
pinned to exact versions in `deploy/constraints.txt`. There is no published or signed image to pull instead (section 4).

### 3.2 An app registration in your own tenant

Create one app registration in your tenant for the server. What the code expects today (`fabric_backend/entra.py`,
`deploy/azure_containerapp.py` `check_entra`):

1. **Supported account types: "Accounts in any organizational directory" (multitenant).** Unless told otherwise the server
   names `https://login.microsoftonline.com/organizations/v2.0` as its authorization server (and `/oauth` signs in through
   `/organizations` too). Entra refuses that address for a single-tenant app (error AADSTS50194); this is Entra's
   documented behaviour. To keep it to your own organisation, set `ENTRA_ALLOWED_TENANTS` to your tenant id (step 3.3):
   the server then refuses a token from any other tenant, even one whose administrator consented to the app. For a
   single-tenant app, set `KRUSGRAPH_TENANT_MODE=single` and `KRUSGRAPH_TENANT_ID=$TENANT`: the sign-in then goes through
   your tenant's own address.
2. **Access token version 2** (`api.requestedAccessTokenVersion = 2` in the manifest).
3. **Expose an API**: Application ID URI `https://$DOMAIN/mcp` (it must equal `MCP_PUBLIC_URL`, without a trailing
   slash), and a delegated scope `user_impersonation`, enabled. Entra accepts an `https` Application ID URI only under
   a domain verified in your tenant or your initial `onmicrosoft.com` domain
   ([Restrictions on identifier URIs](https://learn.microsoft.com/en-us/entra/identity-platform/identifier-uri-restrictions)),
   so the server's host name must be under such a domain; the default `*.azurecontainerapps.io` address is not.
4. **API permissions** (delegated): the list in [SCOPES.md](SCOPES.md), "What the app has today" (Microsoft Graph
   `User.Read`, the Fabric and Power BI permissions, Azure SQL Database `user_impersonation`). Leave out the
   opt-in ones until you want what they do. Then **grant admin consent** for your tenant.
5. **A client secret** (Certificates & secrets). The on-behalf-of exchange needs the app's own credential; today the
   server sends a client secret. Keep it in Key Vault (step 3.4). *A certificate or a managed identity as a federated
   credential instead of a secret is not built (section 4).*
6. **Redirect URIs**, for the clients you will use (step 3.5): for Claude's connector dialog through `/mcp/connect`,
   the Web address `https://$DOMAIN/oauth/callback`; for a Claude connector at `/mcp`, Claude's
   `https://claude.ai/api/mcp/auth_callback` (Web).

### 3.3 The settings

The server reads its configuration from environment variables. The full list, one row per variable, is at the end of
[OPERATIONS.md](OPERATIONS.md) ("What the server reads from the environment"). For a self-hosted server:

| Variable | Value | Why |
| --- | --- | --- |
| `MCP_PUBLIC_URL` | `https://$DOMAIN/mcp` | the address clients use; must be HTTPS, end in `/mcp` and equal the Application ID URI |
| `ENTRA_CLIENT_ID` | your app's client id | |
| `ENTRA_CLIENT_SECRET_KEYVAULT_URI` and `AZURE_CLIENT_ID` | the Key Vault secret's URI, and the client id of the container app's user-assigned identity | the secret is read from Key Vault with that identity (step 3.4); or `ENTRA_CLIENT_SECRET` as a container-app secret reference |
| `ENTRA_REQUIRED` | `1` | the server refuses to start when the sign-in settings are incomplete |
| `ENTRA_ALLOWED_TENANTS` | your tenant id | tokens from other tenants are refused |
| `KRUSGRAPH_READ_ONLY` | `1` if nothing may be created in Fabric | no creating tool is registered |
| `KRUSGRAPH_CONFIRM_WRITES` | `1` if writes stay on | a write asks the person first; set `KRUSGRAPH_CONFIRM_KEY` as a secret too ([CONFIRM-WRITES.md](CONFIRM-WRITES.md)) |
| `KRUSGRAPH_NO_ROW_VALUES` | `1` if no row values may reach the AI client | `sample_rows` is not registered and values are taken out of answers |
| `KRUSGRAPH_SERVER_KEY` | a random secret | the key of the hashes that name who owns an operation and of signed download links; unset, a fixed built-in string is used |
| `KRUSGRAPH_ACCESS_LOG` | `0` if no client IP address may be logged | |

**Do not run the server without the Entra settings on a network anyone else can reach.** Without them the server falls
back to the service principal in `FABRIC_TENANT_ID`, `FABRIC_CLIENT_ID` and `FABRIC_CLIENT_SECRET` for every request
that carries no token (the `docker run` line in the README): there is then no per-user sign-in, and anyone who can reach
`/mcp` acts as that principal. That mode is for a local test only.

The start check stops this for a self-hosted server: with `KRUSGRAPH_SELF_HOSTED=1` or `KRUSGRAPH_TENANT_MODE=single`
(with `KRUSGRAPH_TENANT_ID`), the server refuses to start while `MCP_PUBLIC_URL`, `ENTRA_CLIENT_ID` or the client secret
(`ENTRA_CLIENT_SECRET` or `ENTRA_CLIENT_SECRET_KEYVAULT_URI`) is missing or blank, and the error names the missing
settings, never a value. No setting turns the check off. It checks that the settings are there, not that Entra accepts
them: a wrong client id or secret shows at the first sign-in. With neither mode set, `ENTRA_REQUIRED=1` is what makes
the server refuse, so keep it. `fabric-backend-server --stdio`, for one person on their own computer, is not checked.

Leave off what belongs to the hosted service; all of these are off unless set: `KRUSGRAPH_MARKETPLACE`, `KRUSGRAPH_TRIAL`,
`KRUSGRAPH_SIGNUP`, `KRUSGRAPH_MAIL`, `KRUSGRAPH_ENTITLEMENTS`, `KRUSGRAPH_FOUNDER_WEBHOOK_URL`. With
`KRUSGRAPH_SELF_HOSTED=1` the server refuses to start while any of them is on, and serves only the MCP endpoints, the
health checks, the sign-in metadata and the editor.

### 3.4 Run it in Azure Container Apps (or another container host)

Azure Container Apps is what the maintainer runs; any host that runs a Linux container, terminates TLS in front of port
8000 and passes `X-Forwarded-*` headers should do, but only Container Apps has been used. One way, with a
user-assigned identity that pulls the image and reads the secret:

```bash
az identity create -g $RG -n id-krusgraph
ID=$(az identity show -g $RG -n id-krusgraph --query id -o tsv)
PRINCIPAL=$(az identity show -g $RG -n id-krusgraph --query principalId -o tsv)
IDCLIENT=$(az identity show -g $RG -n id-krusgraph --query clientId -o tsv)
az role assignment create --assignee-object-id $PRINCIPAL --assignee-principal-type ServicePrincipal \
  --role AcrPull --scope $(az acr show -n $ACR --query id -o tsv)

# Key Vault with RBAC; you store the client secret, the identity reads it
az keyvault create -n <vault name> -g $RG -l $LOC --enable-rbac-authorization true
az role assignment create --assignee-object-id $PRINCIPAL --assignee-principal-type ServicePrincipal \
  --role "Key Vault Secrets User" --scope $(az keyvault show -n <vault name> --query id -o tsv)
az keyvault secret set --vault-name <vault name> -n entra-client-secret --file <file with the value>   # then delete the file

az containerapp env create -n $ENV -g $RG -l $LOC      # add --logs-destination for your Log Analytics (below)
az containerapp create -n $APP -g $RG --environment $ENV \
  --image $ACR.azurecr.io/krusgraph:$REF --registry-server $ACR.azurecr.io --registry-identity $ID \
  --user-assigned $ID --ingress external --target-port 8000 \
  --min-replicas 1 --max-replicas 2 --cpu 0.5 --memory 1Gi \
  --env-vars MCP_PUBLIC_URL=https://$DOMAIN/mcp ENTRA_CLIENT_ID=<app id> ENTRA_REQUIRED=1 \
             ENTRA_ALLOWED_TENANTS=$TENANT AZURE_CLIENT_ID=$IDCLIENT \
             ENTRA_CLIENT_SECRET_KEYVAULT_URI=https://<vault name>.vault.azure.net/secrets/entra-client-secret
```

Then bind `$DOMAIN` with `az containerapp hostname add` and `az containerapp hostname bind`
([custom domains and managed certificates](https://learn.microsoft.com/en-us/azure/container-apps/custom-domains-managed-certificates)),
add a health probe on `/healthz` port 8000, and check:

```bash
curl -s https://$DOMAIN/health                          # {"status":"ok"}
curl -s https://$DOMAIN/healthz                         # shows the commit you built
curl -s -o /dev/null -w '%{http_code}\n' -X POST https://$DOMAIN/mcp   # 401: sign-in required
```

Notes:

- The maintainer's deployment uses 0.25 CPU and 0.5 GiB per replica and scales to zero when idle; MCP clients give up
  after about 30 seconds, so `--min-replicas 1` avoids a cold start on the first call.
- **Logs to your own Log Analytics**: Container Apps sends console output to a Log Analytics workspace that you name on
  the environment (`az containerapp env create --logs-destination log-analytics --logs-workspace-id ...
  --logs-workspace-key ...`). That is a Container Apps setting, not Krusgraph's. The lines the server writes are described
  in `fabric_backend/usage.py` and in step 2's table.
- **Inside your own network**: Container Apps can run in an environment in your virtual network with no public endpoint
  (`--internal-only`), reachable only through an internal load balancer ([Ingress in Azure Container
  Apps](https://learn.microsoft.com/en-us/azure/container-apps/ingress-overview)). See section 5 for what the server must
  still reach, and step 3.5 for clients.

### 3.5 Connect an MCP client

The server offers two addresses, both on the same MCP endpoint and with the same token checks:

- **`https://$DOMAIN/mcp`**: the metadata names Entra directly. This is how the Claude directory listing signs in, with
  client credentials held by Claude's side. Clients that come with your app's client id and the redirect addresses in step
  3.2 can use it; the ones prepared are Claude Code, VS Code and Cursor as public clients ([OPERATIONS.md](OPERATIONS.md)
  section 5).
- **`https://$DOMAIN/mcp/connect`**: with `KRUSGRAPH_CLIENT_REGISTRATION=1`, the server's own authorization server at
  `/oauth`, in front of Entra, serves clients that register themselves (Client ID Metadata Documents, optionally
  dynamic registration), shows an approval page per client, then sends the person to Entra. Since 8 November 2026
  Claude's custom-connector dialog uses this address ("Register automatically"). It needs Azure Table Storage in your
  subscription (`KRUSGRAPH_REGISTRATION_STORE`, the identity with "Storage Table Data Contributor" on that table) and a
  key (`KRUSGRAPH_REGISTRATION_KEY` or `KRUSGRAPH_REGISTRATION_KEY_KEYVAULT_URI`); what it stores and why:
  [CLIENT-REGISTRATION.md](CLIENT-REGISTRATION.md). The approval page carries Krusgraph's name.

The first message after connecting: `start Krusgraph`, the guided path, which only reads until you confirm names after
a dry run ([START-KRUSGRAPH.md](START-KRUSGRAPH.md)). `list_workspaces` is a quick check that the sign-in and the
on-behalf-of exchange work.

Some MCP clients connect to a remote server from their vendor's cloud rather than from the person's computer. A server
that is reachable only inside your network can then not be used from such a client; check your client's documentation
before you choose internal ingress.

## 4. What is missing

Not built, or not written down, for running Krusgraph in your own tenant (from the maintainer's own assessment of
27 December 2026):

| Missing | Today |
| --- | --- |
| **A published, signed image** per version, with provenance and an SBOM attached to it | you build from source (3.1); CycloneDX SBOMs are made per push and per tag in CI and kept as workflow artifacts ([OPERATIONS.md](OPERATIONS.md) section 7); the image is not signed |
| **An infrastructure template (Bicep)**: environment with a virtual network and internal ingress, the app, the identity, Key Vault, an existing Log Analytics workspace, optional private endpoints | `deploy/` is Python calling `az`, written for the maintainer's tenant: it checks that the selected directory is the one in its configuration, that the app is multitenant, and sets up the maintainer's website and domain |
| **A live run of single-tenant sign-in and the self-hosted mode** | the switches exist (3.2, 3.3) and are off by default; without `KRUSGRAPH_SELF_HOSTED=1` the server also serves the public website, whose pages (`/privacy` among them) describe the hosted service and its operator, not yours |
| **A guide for a virtual network and private endpoints** (Fabric, Key Vault, Storage, the registry) and the DNS they need | not written; Fabric's private links apply within one tenant ([Private links for Fabric](https://learn.microsoft.com/en-us/fabric/security/security-private-links-overview)), so a server in your own tenant is the shape they can apply to |
| **Logging to your own Log Analytics, described for your SIEM**: which lines exist and what each holds | the Container Apps setting exists (3.4); the description is spread over `fabric_backend/usage.py` and [OPERATIONS.md](OPERATIONS.md) |
| **A credential without a shared secret** (certificate, or a managed identity as a federated credential) | the on-behalf-of exchange sends a client secret |
| **A release and security routine** for self-hosted copies: release notes that mark security fixes, how long a version gets fixes, how you are told about a vulnerability | version tags and a changelog (section 6); `SECURITY.md` at the repository root says how to report a vulnerability |
| **A support agreement**: response times, escalation, what happens when the maintainer is away | none is offered today |
| **An exit plan**: what you keep and how you go on if the maintainer stops | not written. What Krusgraph creates is ordinary Fabric items in your workspaces, and the source code is public |
| **The Fabric workload published from your own tenant** | the editor is in the same image, but publishing the workload package with your own app and host is not described ([WORKLOAD-PUBLISH.md](WORKLOAD-PUBLISH.md) covers the maintainer's) |
| **A run in a second tenant** and an external penetration test | neither has been done |

## 5. Network

**Outgoing, while the server runs** (read from the code, `fabric_backend/*.py`):

| Host | For |
| --- | --- |
| `login.microsoftonline.com` | Entra's signing keys, the on-behalf-of exchange, the sign-in at `/oauth` |
| `api.fabric.microsoft.com` | the Fabric REST API |
| `<id>.datawarehouse.fabric.microsoft.com`, TCP 1433 | the SQL analytics endpoint and warehouse (TDS) |
| `onelake.dfs.fabric.microsoft.com` | OneLake files and folders, where a tool reads or writes them |
| `api.powerbi.com` | Power BI REST (semantic models and reports) |
| `<vault>.vault.azure.net` | the secrets in Key Vault, if you use it |
| `<account>.table.core.windows.net` | the registration table, only with client registration on |

With the managed identity, the identity endpoint of the container host is used as well. The server sends nothing to an
AI provider; the MCP client does that. Optional features of the hosted service reach other hosts (Azure Communication
Services for e-mail, Azure Resource Manager for the demo capacity, the Marketplace API, a webhook); they are off unless
set, and you leave them off (3.3).

**Krusgraph's own hosts.** The code reads no `krusgraph.com` address while it serves a call; the website pages it
serves link to krusgraph.com. With `KRUSGRAPH_SELF_HOSTED=1` those pages are not served, and no Krusgraph host is needed
at run time. Building the image needs the hosts in 3.1.

**Incoming**: HTTPS to `/mcp` (and `/mcp/connect`, `/oauth` with client registration) from your MCP clients, and the
Entra sign-in in the person's browser.

## 6. Updates and versions

How it works today:

- **Version tags** `vX.Y.Z` mark a commit on `main` whose `pyproject.toml` version is X.Y.Z and whose `CHANGELOG.md` has
  a section for it; the [list of tags](https://github.com/Krusmaster/fabric-backend/tags) shows which exist. A tag runs the SBOM workflow, which checks the tag against
  `pyproject.toml` and the changelog ([OPERATIONS.md](OPERATIONS.md) section 7). No image is published for a tag.
- **The changelog**: `CHANGELOG.md`, newest first. Changes merged since the last section wait in `changelog.d/` until the
  maintainer collects them into the newest section. Most new behaviour arrives behind an operator switch that is off by
  default, so an update does not change answers until you turn the switch on; the changelog line names the switch.
- **Updating your copy**: check out the new tag or commit, build the image again (3.1) with a new tag name, then
  `az containerapp update -n $APP -g $RG --image $ACR.azurecr.io/krusgraph:<new tag>` and check `/healthz` for the new
  commit. Container Apps keeps the previous revision, so you can go back to it.
- The maintainer's own deployment is updated from `main` by its own workflow ([AUTO-DEPLOY.md](AUTO-DEPLOY.md)); that
  is not a release channel for other copies.

## 7. Sources

Read on 27 December 2026:

- Microsoft Learn: [OAuth 2.0 On-Behalf-Of flow](https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-on-behalf-of-flow)
  (updated 5 December 2026), [Restrictions on identifier URIs](https://learn.microsoft.com/en-us/entra/identity-platform/identifier-uri-restrictions)
  (5 December 2026), [Ingress in Azure Container Apps](https://learn.microsoft.com/en-us/azure/container-apps/ingress-overview)
  (1 December 2026), [Private links for Fabric](https://learn.microsoft.com/en-us/fabric/security/security-private-links-overview)
  (24 November 2026).
- This repository: `Dockerfile`, `fabric_backend/entra.py`, `fabric_backend/server.py` (`Auth`, `main`),
  `fabric_backend/usage.py`, `fabric_backend/registration_flow.py`, `deploy/azure_containerapp.py`,
  [OPERATIONS.md](OPERATIONS.md), [SCOPES.md](SCOPES.md), [CLIENT-REGISTRATION.md](CLIENT-REGISTRATION.md).
