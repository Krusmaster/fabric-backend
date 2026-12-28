# Microsoft Marketplace: switching the server on for the SaaS offer

Round DP1, 7 December 2026. The exact commands the operator runs, on their own machine, to switch on the Marketplace
code for the SaaS offer `krusgraph`, in two phases. Nothing here has been run by this round; nothing in Azure, Entra or
Partner Center was created or changed. Background and sources: [MARKETPLACE-SETUP.md](MARKETPLACE-SETUP.md) (sections
2, 2a, 2b and 4 and the settings table), [OPERATIONS.md](OPERATIONS.md) (section 2, Key Vault; section 8, `--doctor`)
and [BILLING-MODEL.md](BILLING-MODEL.md) (the workload's own 30-day trial).

| Phase | When | What changes on the server |
| --- | --- | --- |
| **A** | before **Review and publish** in Partner Center, so certification can reach the landing page and the webhook | `KRUSGRAPH_MARKETPLACE=1`, the fulfilment app's and the sign-in app's ids, both secrets read from Key Vault, the subscription table. `KRUSGRAPH_ENTITLEMENTS` and `KRUSGRAPH_TRIAL` stay `0`: nothing is gated |
| **B** | go-live day, once the offer is live | `KRUSGRAPH_ENTITLEMENTS=1` with the offer's URL as the upgrade link, `KRUSGRAPH_TRIAL=0`, and the updated `/pricing` and `/terms` in the same revision |

When this was written, 7 December 2026, `marketplace`, `entitlements` and `trial` were all `false` in the live
configuration and `/marketplace/landing` answered 404. The offer went live the day after; `--doctor` shows what is on now.

## What Partner Center already holds (Technical configuration)

| Field | Value |
| --- | --- |
| Landing page URL | `https://krusgraph.com/marketplace/landing` |
| Connection webhook | `https://krusgraph.com/marketplace/webhook` |
| Microsoft Entra tenant ID | `d2fcf72a-9b80-451d-868b-8d47af30d8ae` |
| Microsoft Entra application ID | `d190280c-66ab-405e-aa48-dd334e3af313` (the fulfilment app, "Krusgraph Marketplace", single tenant) |

The landing page's sign-in app, "Krusgraph Marketplace sign-in", is `0e15b2b1-e2a5-404d-8445-f6307eb76f2d`. Plans
`team` and `business` use auto activation: after purchase the landing page finds the subscription already
`Subscribed`, and Microsoft sends a `Subscribe` call to the webhook, which writes the tenant's row in the table. The
one-month free trial is Partner Center's, not the server's.

These are application and tenant ids, not secrets. The two **client secrets** never go into chat, an e-mail, a file
in a repository or a command line: they go from Entra straight into Key Vault, as below.

## What the buyer sees (round OB1, 9 December 2026)

The landing page URL in Partner Center stays `https://krusgraph.com/marketplace/landing`; nothing changes there.

1. **Marketplace sends the buyer to the landing page** (`/marketplace/landing?token=…`). The buyer signs in with
   Microsoft (the sign-in app above) and sees the offer, plan, quantity, status and the organisation's tenant id.
2. **Activation.** With auto activation (`team`, `business`) the page says "This subscription is active; there is
   nothing to activate." With manual activation it shows **Activate the subscription**, and after the click
   "Activated. Your organisation can now create items in Fabric with Krusgraph."
3. **The getting-started list**, on the same page, once the subscription is `Subscribed` and only for an account of
   the beneficiary's or the purchaser's organisation, or a personal Microsoft account that came with the purchase
   token (a third organisation sees the details only). Heading **Get started**, "Three steps from here to a check on
   your own tables", one primary button per step:
   - **Approve the app for your organisation**: who may approve (a Global Administrator, Privileged Role
     Administrator, Cloud Application Administrator or Application Administrator), "Skip this step if your
     organisation has approved Krusgraph before", button **Approve as administrator** (the admin consent link for the
     site's app, `ENTRA_CLIENT_ID`, in the beneficiary tenant, returning to `/consent/done`), and "Not an
     administrator? Send this link to your administrator:" with the link in a field and **Copy the link**. "Copying
     sends nothing; you send the link yourself." A second button, **Already approved? Mark this step done**.
   - **Choose your way in**, two cards: **In Microsoft Fabric** ("+ New item, then Krusgraph", public preview,
     published on request, with the administrators' tutorial) with **Add the Krusgraph item** (to
     `/docs/tutorials/first-item`), and **With your AI assistant** (the connect address with **Copy the address**,
     "Tried with Claude and with GitHub Copilot in VS Code", `/choose`) with **Connect your assistant** (to
     `/mcp/connect`; `/start#step-3` while client registration is off). While `KRUSGRAPH_APP_OPEN` is on (round APMKT1, on by default since round APOPEN1;
     `docs/OPERATIONS.md`, section 4.2) a third card, **In the browser**: "Find the relationships in your data for free;
     create with a subscription or trial", sign in at `/app` with a work account, the workspace, the source, the schema
     and the check, then Decide and a dry run, with buttons, "Create runs only after you have seen the dry run and said
     yes", with **Open Krusgraph in the browser** (to `/app`). The same three cards are on `/welcome`.
   - **Check your own tables**: in the item, a source, then **Check**; in the assistant, type `Start Krusgraph`, with
     **Copy the words**. "Or try it on the sample data first" (`/check?example=sample`, or
     `start Krusgraph with the sample`). "Reading, checks, drafts and dry runs never change anything in Fabric. Create
     runs only after you have seen the dry run and said yes; nothing is deleted."
4. **Later**: `https://krusgraph.com/marketplace/welcome`, linked from the list. The person signs in (the same sign-in
   app and redirect URI, `/marketplace/callback`; no purchase token), the tenant comes from the ID token, and the page
   shows the list with each step marked **Done** (with its date) or **To do**. A personal Microsoft account is asked
   for a work account; a tenant without a row is told no subscription was found and pointed to `/welcome` (below).

**The engine answers the buyer without a manual step (round AU1, 9 December 2026).** While `KRUSGRAPH_MARKETPLACE=1`,
a tenant whose Marketplace row is `Subscribed` (free trial included) is answered by the Fabric workload's backend and
the hosted MCP server even when it is not on `workload_allowed_tenants` (or `ENTRA_ALLOWED_TENANTS`); `Suspended`,
`PendingFulfillmentStart` and `Unsubscribed` are not. A purchase is answered within a minute of its row being written,
and a table that cannot be read refuses the tenants outside the static list, never those on it
([WORKLOAD-PUBLISH.md](WORKLOAD-PUBLISH.md), A2, "Marketplace buyers need no entry here"). What stays manual is
Fabric's publish list: the operator's `/admin/customers` lists each active subscription under **Needs Fabric
publishing** until the operator has added the tenant on the workload's Publish tab and pressed **Marked published**.
The Claude path needs no publishing.

What marks a step done: the administrator's return to `/consent/done` with `admin_consent=True`, the tenant Microsoft
names and the link's signed `state` for the same tenant (step 1); the tick button (step 1); a click on either card's
button (step 2). Stored: two flags and two dates in the tenant's existing row ([MARKETPLACE-SETUP.md](MARKETPLACE-SETUP.md),
What the store keeps), nothing about who. No new setting, no new Entra permission and no new redirect URI: the guide
uses `/marketplace/callback` (already on the sign-in app) and `/consent/done` (on the site's app since round n68; if
Microsoft shows AADSTS50011 after an administrator approves, add `https://krusgraph.com/consent/done` under the site
app's Authentication → Web → Redirect URIs). The copy buttons are `/static/guide.js` (the page allows scripts from the
site only); the app sends no e-mail and posts nothing.

### Without a purchase: `/welcome` (round OT1, 9 December 2026)

Someone who tries Krusgraph without buying (a trial with `KRUSGRAPH_TRIAL=1`, or reading, checks and dry runs only)
gets the same three steps at `https://krusgraph.com/welcome`, linked from `/start` ("Prefer a checklist for your
organisation?") and from `/marketplace/welcome` when no subscription is found. It exists while
`KRUSGRAPH_MARKETPLACE=1`, like the other guide routes, and uses the same sign-in app, redirect URI
(`/marketplace/callback`), cookie and `/marketplace/guide`: nothing new to register.

1. Opened without the guide cookie, it signs the person in; a work account of any organisation comes back to
   `/welcome`, a personal Microsoft account is asked for a work account (and offered the sample check).
2. A tenant with an active subscription is sent on to `/marketplace/welcome`. Otherwise the page shows "Get started with
   Krusgraph", the tenant id, "No purchase is needed for this list", the trial's state when `KRUSGRAPH_TRIAL=1` (runs
   until, or ended on, a date; read from the trial row, never written, so opening the list starts no trial), the same
   three steps, and under them a quiet "Buy through Microsoft Marketplace" link (`KRUSGRAPH_MARKETPLACE_OFFER_URL`, else
   the listing). No prices.
3. Steps are marked the same ways as above. Stored for a tenant without a marketplace row: one row in the same table,
   PartitionKey `guide`, RowKey the tenant id, with `consented`, `consented_at`, `way_chosen`, `way_chosen_at` only,
   written on the first marked step (nothing when the list is only opened). A tenant that has a marketplace row
   (bought before, even if not active now) keeps its progress in that row, as OB1 does.

## Before you start (once)

On the operator's own machine, with the Azure CLI, `git` and `python3`:

```bash
git clone https://github.com/Krusmaster/fabric-backend && cd fabric-backend     # or: cd fabric-backend && git checkout main && git pull
cp ~/krusgraph.json deploy/                       # your saved copy; or: bash deploy/krusgraph.sh --from-azure (OPERATIONS.md section 0)
az login --tenant d2fcf72a-9b80-451d-868b-8d47af30d8ae
az account set --subscription "$(python3 -c 'import json; print(json.load(open("deploy/krusgraph.json"))["subscription_id"])')"
bash deploy/krusgraph.sh --check                  # directory, subscription, app and consents; creates nothing
```

Run every later step from an up-to-date `main`: `--update` builds the image from the checkout you stand in.

Shell variables the steps below use (names from your `deploy/krusgraph.json`; nothing secret):

```bash
cfg() { python3 -c "import json,sys; print(json.load(open('deploy/krusgraph.json')).get(sys.argv[1]) or '')" "$1"; }
APP=$(cfg app); RG=$(cfg resource_group); IDENTITY=$(cfg identity); VAULT=$(cfg key_vault)
TENANT=d2fcf72a-9b80-451d-868b-8d47af30d8ae
FULFIL=d190280c-66ab-405e-aa48-dd334e3af313
SIGNIN=0e15b2b1-e2a5-404d-8445-f6307eb76f2d
echo "app=$APP rg=$RG identity=$IDENTITY vault=${VAULT:-<none>}"
```

**If `vault` is `<none>`**, the site's own client secret still lives in the container app. Run
`bash deploy/krusgraph.sh --key-vault` first (OPERATIONS.md section 2: it creates the vault, gives you "Key Vault
Secrets Officer" and the app's identity "Key Vault Secrets User" on it, and asks for the site app's secret value), then
set `VAULT` again. Key Vault is the recommended home for the two new secrets because a full run of the deploy script
(no flag) keeps only the site's own secret among the container-app secrets; Key Vault references survive it. The
container-app alternative is at the end of this page.

## Phase A: before Review and publish

### A1. Entra: the Marketplace SaaS API's service principal, and the two apps

```bash
az ad sp show --id 20e940b3-4c77-4b0b-9a53-9e16a1b010a7 --query appId -o tsv \
  || az ad sp create --id 20e940b3-4c77-4b0b-9a53-9e16a1b010a7          # once per tenant (MARKETPLACE-SETUP.md 2b)
az ad app show --id "$FULFIL" --query "{name:displayName, audience:signInAudience, publicClient:isFallbackPublicClient}"
#   expect audience AzureADMyOrg (single tenant), publicClient null or false
az ad sp show --id "$FULFIL" --query appId -o tsv || az ad sp create --id "$FULFIL"   # the fulfilment app's own service principal
az ad app show --id "$SIGNIN" --query "{name:displayName, audience:signInAudience, web:web.redirectUris}"
#   expect audience AzureADandPersonalMicrosoftAccount and web ["https://krusgraph.com/marketplace/callback"]
```

The fulfilment app needs a service principal (an enterprise application) in this tenant, not only an app
registration: without one Entra answers every token request with AADSTS7000229 ("missing service principal in the
tenant"), and the landing page (shown as "Microsoft Entra refused the fulfilment app's token request
(invalid_client)") and the webhook's confirmation both fail. `--doctor` checks it in the row
**Fulfilment-appens tjänsthuvudnamn**.

### A2. A client secret for each app, straight into Key Vault

Either way below, the value is never shown on screen and never appears in a command line: it goes to a file only you
can read, then into Key Vault, and the file is removed.

**With the CLI (recommended: nobody sees or copies the value).** Pick an end date at most 12 months ahead (Microsoft
recommends less than 12 months; the maximum is 24) and put it in the calendar:

```bash
END=2027-11-30                                     # your choice; --doctor warns 30 days before
umask 077; F=$(mktemp)
az ad app credential reset --id "$FULFIL" --append --display-name "fulfilment $(date +%Y-%m)" --end-date "$END" \
  --query password -o tsv > "$F"
az keyvault secret set --vault-name "$VAULT" --name marketplace-client-secret --file "$F" --encoding utf-8 --output none
az ad app credential reset --id "$SIGNIN" --append --display-name "landing page $(date +%Y-%m)" --end-date "$END" \
  --query password -o tsv > "$F"
az keyvault secret set --vault-name "$VAULT" --name marketplace-signin-secret --file "$F" --encoding utf-8 --output none
rm -f "$F"; unset F
```

`--append` keeps any secret the app already has. The sign-in app's account type allows at most two client secrets;
if it already has two, delete the older one in the portal first.

**Or in the portal.** Microsoft Entra admin center → App registrations → *Krusgraph Marketplace* (the fulfilment app,
`d190280c-…`) → **Certificates & secrets** → **Client secrets** → **New client secret**: a description such as
`fulfilment 2026-12`, an expiry of at most 12 months → **Add**. Copy the **Value** column (not the *Secret ID*); it is
shown only once. Then, without pasting it anywhere else:

```bash
umask 077; F=$(mktemp)
read -rsp "Fulfilment app client secret VALUE (hidden): " MS; echo; printf %s "$MS" > "$F"; unset MS
az keyvault secret set --vault-name "$VAULT" --name marketplace-client-secret --file "$F" --encoding utf-8 --output none
read -rsp "Sign-in app client secret VALUE (hidden): " SS; echo; printf %s "$SS" > "$F"; unset SS
az keyvault secret set --vault-name "$VAULT" --name marketplace-signin-secret --file "$F" --encoding utf-8 --output none
rm -f "$F"; unset F
```

(The second secret is made the same way on *Krusgraph Marketplace sign-in*, `0e15b2b1-…`.) If the portal shows the
value in the browser's clipboard history, clear it.

Check that both are there, by name only (a list never returns a value):

```bash
az keyvault secret list --vault-name "$VAULT" --query "[?starts_with(name,'marketplace')].{name:name, enabled:attributes.enabled}" -o table
```

Optional: check that Entra accepts the fulfilment secret (prints only an HTTP status, `200` is right; the secret goes
through a pipe, not the command line):

```bash
az keyvault secret show --vault-name "$VAULT" --name marketplace-client-secret --query value -o tsv | tr -d '\n' \
  | curl -s -o /dev/null -w "%{http_code}\n" "https://login.microsoftonline.com/$TENANT/oauth2/v2.0/token" \
      -d grant_type=client_credentials -d "client_id=$FULFIL" \
      --data-urlencode "scope=20e940b3-4c77-4b0b-9a53-9e16a1b010a7/.default" --data-urlencode "client_secret@-"
```

The app's identity reads both through the "Key Vault Secrets User" role it has on the whole vault since `--key-vault`.
To confirm:

```bash
PRINCIPAL=$(az identity show -n "$IDENTITY" -g "$RG" --query principalId -o tsv)
az role assignment list --assignee "$PRINCIPAL" --scope "$(az keyvault show -n "$VAULT" --query id -o tsv)" --query "[].roleDefinitionName" -o tsv
#   expect: Key Vault Secrets User
```

### A3. The subscription table

The webhook writes one row per subscribing tenant. Without a table it answers 503 and Microsoft retries, so a
certification purchase would never be recorded. The table goes in the storage account client registration already
uses (OPERATIONS.md section 6):

```bash
STORE=$(az containerapp show -n "$APP" -g "$RG" --query "properties.template.containers[0].env[?name=='KRUSGRAPH_REGISTRATION_STORE'].value | [0]" -o tsv)
ST=$(printf %s "$STORE" | sed -E 's#^https://([^.]+)\..*#\1#'); TABLE=krusgraphmarketplace
echo "storage account: ${ST:-<none>}"
```

If it prints `<none>`, create an account first with the commands that `bash deploy/krusgraph.sh --client-registration`
prints under step 2 (name it with `ST=...` yourself). Then:

```bash
STID=$(az storage account show -n "$ST" -g "$RG" --query id -o tsv)
az rest --method put --url "https://management.azure.com$STID/tableServices/default/tables/$TABLE?api-version=2023-05-01" --body "{}" --output none
PRINCIPAL=$(az identity show -n "$IDENTITY" -g "$RG" --query principalId -o tsv)
az role assignment create --assignee-object-id "$PRINCIPAL" --assignee-principal-type ServicePrincipal \
  --role "Storage Table Data Contributor" --scope "$STID/tableServices/default/tables/$TABLE" --output none
echo "https://$ST.table.core.windows.net/$TABLE"
```

### A4. The configuration

This sets the Phase A keys in `deploy/krusgraph.json` (git-ignored; keep your saved copy in step with it):

```bash
python3 - "$VAULT" "$ST" "$TABLE" <<'PY'
import json, sys
vault, account, table = sys.argv[1:4]
path = "deploy/krusgraph.json"
c = json.load(open(path))
c.update({
    "marketplace": True, "entitlements": False, "trial": False,
    "marketplace_tenant_id": "d2fcf72a-9b80-451d-868b-8d47af30d8ae",
    "marketplace_client_id": "d190280c-66ab-405e-aa48-dd334e3af313",
    "marketplace_signin_client_id": "0e15b2b1-e2a5-404d-8445-f6307eb76f2d",
    "marketplace_secret_keyvault_uri": f"https://{vault}.vault.azure.net/secrets/marketplace-client-secret",
    "marketplace_signin_secret_keyvault_uri": f"https://{vault}.vault.azure.net/secrets/marketplace-signin-secret",
    "entitlements_source": "table",
    "entitlements_table": f"https://{account}.table.core.windows.net/{table}",
})
json.dump(c, open(path, "w"), indent=2); open(path, "a").write("\n")
PY
cp deploy/krusgraph.json ~/krusgraph.json
```

`marketplace_offer_url` stays empty until Phase B.

### A5. Deploy

```bash
bash deploy/krusgraph.sh --update --dry-run       # prints the variables; changes nothing
bash deploy/krusgraph.sh --update                 # new image and revision; waits for /healthz with this build
```

The dry run must list `KRUSGRAPH_MARKETPLACE=1`, both `..._KEYVAULT_URI` variables, the three ids,
`KRUSGRAPH_ENTITLEMENTS_SOURCE=table` and `KRUSGRAPH_ENTITLEMENTS_TABLE`, and must not list `KRUSGRAPH_ENTITLEMENTS=1`
or `KRUSGRAPH_TRIAL=1`. Its checklist then says `ok` for everything except `KRUSGRAPH_ENTITLEMENTS=1` and
`KRUSGRAPH_MARKETPLACE_OFFER_URL` (both Phase B) and the two `manuellt` lines (the table role, done in A3; the sign-in
app's redirect URI, checked in A1).

### A6. Verify Phase A

```bash
bash deploy/krusgraph.sh --status                 # "Servern kör bygget ..., samma som denna utcheckning."
bash deploy/krusgraph.sh --doctor                 # exits 1 on any FEL row
```

In the `--doctor` table: **Marketplace** `OK` with "licenskontroll av; provperiod av", the fulfilment app
`d190280c-…` and the sign-in app `0e15b2b1-…` each "(hemlighet i Key Vault)", the table, "erbjudande-URL saknas";
**Fulfilment-apphemlighet** and **Inloggningsapphemlighet** `OK` with the end dates you chose;
**Fulfilment-appens tjänsthuvudnamn** `OK` (if `FEL`, run the `az ad sp create` command the row names; A1). (These rows
exist from the version of the deploy script that ships with this page.)

Optional: check that the fulfilment app gets a token, the way the server asks for one. The secret goes through a pipe,
never onto the command line or the screen, and the last step prints only `OK` or Entra's error code (for example
`AADSTS7000229 invalid_client`: no service principal, A1; `AADSTS7000215`: wrong secret, A2):

```bash
az keyvault secret show --vault-name "$VAULT" --name marketplace-client-secret --query value -o tsv | tr -d '\n' \
  | curl -s "https://login.microsoftonline.com/$TENANT/oauth2/v2.0/token" \
      -d grant_type=client_credentials -d "client_id=$FULFIL" \
      --data-urlencode "scope=20e940b3-4c77-4b0b-9a53-9e16a1b010a7/.default" --data-urlencode "client_secret@-" \
  | python3 -c 'import json,sys; r=json.load(sys.stdin); print("OK" if r.get("access_token") else "AADSTS%s %s" % ((r.get("error_codes") or ["?"])[0], r.get("error","")))'
```

With the secret as a container-app secret instead (the alternative at the end of this page), the first line is
`az containerapp secret show -n "$APP" -g "$RG" --secret-name marketplace-secret --query value -o tsv | tr -d '\n' \`.

Then from any machine:

```bash
# 1. The landing page exists. Opened without a purchase token it answers 200 ("Nothing to show yet").
curl -s -o /dev/null -w "%{http_code}\n" https://krusgraph.com/marketplace/landing                    # 200

# 2. With a token it asks for sign-in: 302 to Microsoft's /common authorize endpoint with the sign-in app's id.
#    (This also proves the server can read the fulfilment secret from Key Vault: the sign-in cookie is keyed with it.)
curl -s -o /dev/null -D - "https://krusgraph.com/marketplace/landing?token=probe" | grep -i '^location:'
#   location: https://login.microsoftonline.com/common/oauth2/v2.0/authorize?client_id=0e15b2b1-e2a5-404d-8445-f6307eb76f2d&...

# 3. The webhook refuses a call without a bearer token, and one with a bad token.
curl -s -o /dev/null -w "%{http_code}\n" -X POST -H "Content-Type: application/json" -d '{}' https://krusgraph.com/marketplace/webhook   # 401
curl -s -o /dev/null -w "%{http_code}\n" -X POST -H "Authorization: Bearer x.y.z" -d '{}' https://krusgraph.com/marketplace/webhook    # 401

# 4. Nothing is gated: creating still works for everyone, exactly as before.
```

Optionally open `https://krusgraph.com/marketplace/landing?token=probe` in a private browser window: Microsoft's sign-in
page appears and offers both work and personal accounts. After sign-in the page says the purchase could not be
resolved (the token is not a real one); that is expected, and getting that far shows that the sign-in app's secret and
redirect URI work. An Entra error page instead (for example about the redirect URI or the client secret) points at A1
or A2.

Then press **Review and publish** in Partner Center. While certification runs, follow the server's log so a refused
webhook call is visible (the log names the reason, such as `wrong audience`; MARKETPLACE-SETUP.md, the last paragraph):

```bash
az containerapp logs show -n "$APP" -g "$RG" --follow | grep krusgraph.marketplace
```

### Rollback of Phase A

Fast, with no build (a new revision of the same image):

```bash
az containerapp update -n "$APP" -g "$RG" --set-env-vars KRUSGRAPH_MARKETPLACE=0 --output none
```

Then make the file agree, so the next `--update` does not switch it back on: set `"marketplace": false` in
`deploy/krusgraph.json` (and `~/krusgraph.json`). The `/marketplace` routes are gone at once (404), and so is AU1's
answer to subscribed tenants that are not on `workload_allowed_tenants`: add any such buyer there before switching off.
The table, its rows,
the Key Vault secrets and the Entra secrets stay and do no harm. Switching off during certification makes
certification fail; press **Review and publish** again after switching back on. If a secret may have leaked: delete it
in Entra (App registrations → the app → Certificates & secrets), make a new one with A2, and run `--update`.

## Phase B: go-live day

Do all of B on the same day the offer goes live, in this order.

### B1. Let your own tenant (and any tenant you decide) keep creating

With the licence check on and the server's trial off, **every** tenant without an active Marketplace subscription gets
`kind: upgrade` on a Create, the publisher's own tenant included: the trial's exemption list
(`trial_exempt_tenants`) is only read while the trial is on. A tenant gets all paid features with a row in the same
table, PartitionKey `tenant`, RowKey the tenant id in lower case, `features` = `*`
([ENTITLEMENTS.md](ENTITLEMENTS.md)). Give yourself write access to the table's data once, then add the rows:

```bash
ME=$(az ad signed-in-user show --query id -o tsv)
az role assignment create --assignee-object-id "$ME" --assignee-principal-type User \
  --role "Storage Table Data Contributor" --scope "$STID/tableServices/default/tables/$TABLE" --output none
az storage entity insert --auth-mode login --account-name "$ST" --table-name "$TABLE" --if-exists replace \
  --entity PartitionKey=tenant RowKey=d2fcf72a-9b80-451d-868b-8d47af30d8ae features='*' --output none
#   repeat with RowKey=<tenant id, lower case> for each other tenant decided on; nothing else
```

(A new role assignment can take a minute or two to apply; rerun the insert if it answers 403.)

### B2. The offer's URL

In Partner Center, once the offer is live: the offer → **Offer overview** → the Microsoft Marketplace link. It is the
page the upgrade answer and the editor's *Subscribe in Microsoft Marketplace* link open.

### B3. The site pages

The `/pricing` and `/terms` changes for go-live are a separate pull request (they are protected paths and need the
maintainer's label). Merge it on go-live day, before B4, so the same `--update` deploys the pages and the switches in
one revision:

```bash
git checkout main && git pull
```

### B4. The configuration and the deploy

```bash
OFFER='<the Marketplace link from B2>'
python3 - "$OFFER" <<'PY'
import json, sys
path = "deploy/krusgraph.json"
c = json.load(open(path))
assert sys.argv[1].startswith("https://"), "the offer URL must start with https://"
c.update({"entitlements": True, "trial": False, "marketplace_offer_url": sys.argv[1]})
json.dump(c, open(path, "w"), indent=2); open(path, "a").write("\n")
PY
cp deploy/krusgraph.json ~/krusgraph.json
bash deploy/krusgraph.sh --update --dry-run       # KRUSGRAPH_ENTITLEMENTS=1, KRUSGRAPH_MARKETPLACE_OFFER_URL; KRUSGRAPH_TRIAL not 1
bash deploy/krusgraph.sh --update
```

`"trial": false` writes `KRUSGRAPH_TRIAL=0` when the app had it on, and leaves it unset when it was already off.

### B5. Verify Phase B

```bash
bash deploy/krusgraph.sh --status
bash deploy/krusgraph.sh --doctor                 # Marketplace OK: "licenskontroll på; provperiod av", "erbjudande-URL satt"
curl -s https://krusgraph.com/pricing | grep -c "Planned: a 30-day trial"   # 0: the go-live text is served
curl -s -o /dev/null -w "%{http_code}\n" https://krusgraph.com/terms                                   # 200
curl -s -o /dev/null -w "%{http_code}\n" https://krusgraph.com/marketplace/landing                    # still 200
```

Then by hand:

1. From your own tenant, a **Create** in Claude or in the Fabric editor runs (the B1 row).
2. From a tenant with neither a row nor a subscription, a **Create** answers `kind: upgrade` with the offer's link in
   `upgrade_url`; a dry run of the same call still runs. In the Fabric editor the error bar shows *Subscribe in
   Microsoft Marketplace*.
3. Reading, checks, drafts and every dry run work for everyone.

### Rollback of Phase B

Fast, with no build:

```bash
az containerapp update -n "$APP" -g "$RG" --set-env-vars KRUSGRAPH_ENTITLEMENTS=0 --output none
```

Nothing is gated again; Marketplace purchases keep being recorded (Phase A stays on). Then set `"entitlements": false`
in `deploy/krusgraph.json` (and `~/krusgraph.json`) so the next `--update` agrees. If the trial was on before B4 and
should come back, set `"trial": true` and run `bash deploy/krusgraph.sh --update` (its checklist names what the trial
needs). The site pages go back with a revert of their pull request on `main` and `--update`. The `tenant` rows from
B1 can stay; they only matter while the licence check is on.

## Alternative: the secrets as container-app secrets

Without a Key Vault, store each value as a container-app secret instead of A2's `az keyvault secret set` lines (same
hidden prompt; the value is passed by the CLI, so do it on your own machine only):

```bash
read -rsp "Fulfilment app client secret VALUE (hidden): " MS; echo
az containerapp secret set -n "$APP" -g "$RG" --secrets marketplace-secret="$MS" --output none; unset MS
read -rsp "Sign-in app client secret VALUE (hidden): " SS; echo
az containerapp secret set -n "$APP" -g "$RG" --secrets marketplace-signin-secret="$SS" --output none; unset SS
```

Leave `marketplace_secret_keyvault_uri` and `marketplace_signin_secret_keyvault_uri` empty in A4; `--update` finds the
two secrets and points `KRUSGRAPH_MARKETPLACE_CLIENT_SECRET` and `KRUSGRAPH_MARKETPLACE_SIGNIN_CLIENT_SECRET` at them,
and `--doctor` shows "(hemlighet i container-app)". To use a stored value in a check (A2, A6), read it with
`az containerapp secret show -n "$APP" -g "$RG" --secret-name marketplace-secret --query value -o tsv | tr -d '\n'`
straight into a pipe, never into a variable you echo. A **full run** of the deploy script (no flag) removes both
secrets: it then sets `KRUSGRAPH_MARKETPLACE=0`, drops the sign-in app, and prints these commands to run again before
the next `--update`.
