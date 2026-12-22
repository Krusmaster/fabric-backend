# Onboarding a new organisation: the turn-on order for self-serve trials

18 December 2026, round ONB1. For the operator of the hosted service. What a customer sees is on `/start` (three
steps: the IT admin approves once, an e-mail to that admin, sign in and run the first check); this page is the
operator's side: the settings that let a new organisation start a trial without waiting for someone to add it by hand.

Status: built, every switch off by default. The code is `fabric_backend/tenant_access.py` and
`fabric_backend/tenant_admin.py` (round TENANT1) and `fabric_backend/onboarding_funnel.py` (round ONB1). Nothing on this
page has been switched on in production by this round.

## How a setting is changed

Every setting below is changed with the App setting workflow: GitHub → **Actions** → **App setting** → **Run workflow**,
with **name**, **mode** (`set`, or `add` and `remove` for one item of a list) and **value**. The workflow and its rules
are in [AUTO-DEPLOY.md](AUTO-DEPLOY.md#changing-one-setting). Each change makes a new revision, which signs users out like
a deployment: do not change a setting while someone is testing on the live site.

Undoing a step means running the same workflow again with the earlier value (or an empty value, which is the same as
off). Do the steps in this order, and undo them in the reverse order.

## The order

### 1. Check `KRUSGRAPH_ENTITLEMENTS_TABLE`

**What it does.** It names the Azure table that holds the trial rows, the Marketplace subscription rows and TENANT1's
access and audit rows (`marketplace.store()`). Every later step reads or writes that table. Without it, the admin page
answers that the access table cannot be reached, and with step 4 on, every tenant outside
`KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS` is refused (the table is read fail-closed).

**How.** Check that the setting is present on the running app and that `/app/admin/tenants` (after step 2) shows its
tables without an error. This step changes nothing.

**Undo.** Nothing to undo.

### 2. Set `KRUSGRAPH_APP_ADMINS`

**What it does.** It names who may open the admin page `/app/admin/tenants` and its API: pairs of
`<tenant id>:<object id>`, separated by commas. The object id is the person's own in Entra (Users → the person →
Object ID); a name or an e-mail address is never used. With it empty, the page answers the site's 404 to everyone. The
person also needs to be able to sign in to `/app` (any work account while `KRUSGRAPH_APP_OPEN` is on, the default since
round APOPEN1; with it `off`, their tenant on `KRUSGRAPH_APP_TENANTS`).

**How.** App setting workflow, name `KRUSGRAPH_APP_ADMINS`, mode `set` (or `add` for one more pair). Then sign in to
`/app` and open `/app/admin/tenants`: the switches show "off" and the tenants already known are listed.

**Undo.** Set it to an empty value: the page goes back to the 404 for everyone. Nothing in the table changes.

### 3. Grant trials to the tenants that already have access

**What it does.** Once step 4 is on, an empty or partial `KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS` no longer means "every
consenting tenant": the table decides for everyone not on that list. A tenant that uses the workload today without a
row would be refused. Giving each such tenant a trial row first means nobody loses access when step 4 is switched on.

**How.** On `/app/admin/tenants`, use **Grant or extend a trial** for each tenant that uses the workload today and is not
on `KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS`, with the number of days you choose. Tenants on that list keep access through
the setting and need no row. Each change writes an audit row before it is made. Check the **Tenants** table: every
tenant that should keep access says **yes** under "Access now" with the reason "trial" or "on the setting list".

**Undo.** **Revoke** on the same page refuses a tenant from the table once step 4 is on; while step 4 is off, the rows
decide nothing, so a trial granted here has no effect on access. The audit rows stay.

### 4. Set `KRUSGRAPH_TENANT_ACCESS=table`

**What it does.** The Fabric workload's validator then admits a tenant that is on
`KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS`, or has an active Marketplace subscription row, or has a running trial row, unless
an admin revoked it. A refused editor and `/pilot/fabric` explain the three steps (admin consent, trial or access,
Microsoft Marketplace). The MCP server and `/app` are not affected by this switch.

**How.** App setting workflow, name `KRUSGRAPH_TENANT_ACCESS`, mode `set`, value `table`. Then check on the admin page
that "Access from the table" says **on**, and open a Krusgraph item from one tenant with a trial.

**Undo.** Set it to an empty value. The workload goes back to the static list alone, exactly as before; the rows stay
in the table and are ignored.

### 5. Set `KRUSGRAPH_TENANT_AUTO_TRIAL=1`

**What it does.** With step 4 on, a tenant with no trial row (and not revoked) that opens the Krusgraph item gets a
trial at once: a valid token for the workload app means its administrator has given admin consent. A tenant whose trial
ended does not get a second one. The length is `KRUSGRAPH_TENANT_TRIAL_DAYS` (default: the existing trial length). Each
automatic trial writes an audit row.

**How.** App setting workflow, name `KRUSGRAPH_TENANT_AUTO_TRIAL`, mode `set`, value `1`. Check on the admin page that
"Trial on the first opening after admin consent" says **on**.

**Undo.** Set it to an empty value. New tenants are then refused until an admin grants a trial on the admin page;
trials already started keep running until their end day (revoke one on the admin page to stop it).

## The emergency block

`KRUSGRAPH_BLOCKED_TENANTS` (tenant ids, separated by commas; mode `add` and `remove` for one at a time) refuses a
tenant on every route before anything else is looked at, whatever its trial or subscription says. It works while the
table cannot be read. Keep it empty unless a tenant has to be stopped at once.

## Optional: the onboarding funnel

`KRUSGRAPH_ONBOARDING_FUNNEL=1` adds an **Onboarding funnel** section to `/app/admin/tenants` (and a `funnel` key to the
list answer of `/app/api/admin/tenants`): how many organisations reached each step, and the day each one first did.

| Step | When it is recorded |
| --- | --- |
| First sign-in seen | a sign-in of the tenant: the MCP sign-in, `/app`, the Krusgraph item's first call, or a tool call with a signed-in token |
| First successful tool call | the first tool call that answered without an error |
| First `validate_plan` | the first `validate_plan` that answered without an error |

What is kept: one row per tenant id in the same table (PartitionKey `onboarding`), with a UTC day (YYYY-MM-DD) per step.
No time of day, no user id, name or e-mail address, no workspace, item, table or column name and no row value. A later
step fills an earlier one that is missing with the same day. Only admins see it; everyone else gets the same 404 as
before.

**Undo.** Set it to an empty value: nothing more is recorded, and the page and its API answer exactly as they did before
the switch existed. The rows already written stay in the table until deleted there.
