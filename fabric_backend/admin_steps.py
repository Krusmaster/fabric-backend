"""2026-12-11, round EN3: what each of the customer's administrators does before Krusgraph works, on one page.

One source of steps per role (`steps()`), rendered by `page_body()` for two addresses that marketplace.routes() serves
(with the Marketplace routes, KRUSGRAPH_MARKETPLACE=1):

  /marketplace/admin-steps   after a purchase (linked from the getting-started list on the subscription page and
                             /marketplace/welcome)
  /welcome/admin-steps       the same steps without purchase context (linked from /welcome and /start)

Three roles: the Microsoft Entra administrator (admin consent for the Krusgraph app and for the Krusgraph for Fabric
workload app, with the delegated permissions read from the code: access.py for the app, workload_api.py and
shortcut_plan.py for the workload app), the Fabric administrator (the tenant settings, read from tenant_settings.py, the
source BL40's dry-run line uses, and the two settings for additional workloads of the administrators' tutorial) and the
capacity or workspace administrator (a capacity, the workload added, a workspace role).

Each step names the setting as Microsoft's screen shows it, the click path, and a link where Microsoft has a stable
address: the admin consent URL (https://login.microsoftonline.com/<tenant>/adminconsent?client_id=..., Microsoft Learn,
"Grant tenant-wide admin consent to an application", updated 7 December 2026), with the tenant id filled in when the
visitor is signed in. Fabric's tenant settings have no documented address of their own; the step gives the click path
from Learn's "About tenant settings" (updated 30 November 2026). Both pages were read on 11 December 2026.

Anonymous visitors see every step. A visitor whose browser carries the getting-started list's signed guide cookie sees
only what is left, judged from what the service already keeps for the tenant and nothing new (decision CH-1):

  consented            OB1/OT1: step 1 of the getting-started list (the app's admin consent)
  fabric_published_at  AU1: the operator marked the workload as published to the tenant
  first_check_at       RT1: a check against the rows answered, so a workspace on a capacity exists
  first_create_at      RT1: a Create succeeded, so someone holds a role that may create

Steps with no such record (the workload app's consent, every tenant setting, adding the workload) cannot be seen by
Krusgraph: they are listed apart under "Krusgraph cannot see these", never marked done. Opening the page writes nothing.
No time or speed claims: Microsoft's own timings are not repeated here.
"""
from __future__ import annotations

import html
from dataclasses import dataclass, field

from .errors import LEARN_REASSIGN, WORKSPACE_TYPE_STEPS

MP_PATH = "/marketplace/admin-steps"
TRIAL_PATH = "/welcome/admin-steps"
READ_ON = "11 December 2026"
AUTHORITY = "https://login.microsoftonline.com"
LEARN_CONSENT = "https://learn.microsoft.com/en-us/entra/identity/enterprise-apps/grant-admin-consent"
LEARN_TENANT_SETTINGS = "https://learn.microsoft.com/en-us/fabric/admin/about-tenant-settings"
LEARN_WORKSPACE_ROLES = "https://learn.microsoft.com/en-us/fabric/fundamentals/give-access-workspaces"
FABRIC = "https://app.fabric.microsoft.com"
ENTRA = "https://entra.microsoft.com"
# The Krusgraph for Fabric workload's Entra app: the public client id that /pilot/fabric's consent address names
# (page_templates/pilot_fabric.html; tests/test_en3_admin_steps.py keeps the two equal).
WORKLOAD_APP_ID = "853a0cf0-7d35-42b7-b384-26178755a72a"

ROLES = (
    ("entra", "Microsoft Entra administrator",
     "A Global Administrator, Privileged Role Administrator, Cloud Application Administrator or Application "
     "Administrator. Once for the organisation."),
    ("fabric", "Fabric administrator", "In Fabric's admin settings. Once for the organisation."),
    ("capacity", "Capacity or workspace administrator", "For the capacity and the workspaces your team will use."),
)
WAYS = {"assistant": "With your AI assistant", "fabric": "Krusgraph for Fabric", "both": "Both ways in"}
TENANT_SETTINGS_PATH = ("Fabric", "OneLake catalog", "Govern", "Configurations", "Tenant settings")
TENANT_SETTINGS_OLD = ("Where OneLake catalog's Govern tab has not reached your region yet: Settings (the gear) → "
                       "Admin portal → Tenant settings.")
EVIDENCE = ("consented", "fabric_published_at", "first_check_at", "first_create_at")


@dataclass(frozen=True)
class Step:
    id: str
    role: str
    title: str
    setting: str                       # the exact name on Microsoft's screen (or the role, or the button)
    path: tuple                        # the click path, one crumb each
    text: str                          # what it is for, plain words (HTML-safe text with <code>/<strong> allowed)
    way: str = "both"                  # assistant, fabric or both
    evidence: str = ""                 # the kept field that shows it is done; "" = Krusgraph cannot see it
    links: tuple = ()                  # (label, url): Microsoft's or this site's, stable addresses only
    permissions: tuple = ()            # (permission, resource, note) for a consent step
    note: str = ""


def _e(x: str) -> str:
    return html.escape(str(x), quote=True)


def consent_link(client_id: str, tenant: str = "", redirect_uri: str = "", state: str = "") -> str:
    """Microsoft's tenant-wide admin consent address for one app: the tenant id when known, else `organizations` (the
    signed-in administrator's own tenant, as Learn describes)."""
    from urllib.parse import urlencode
    q = {"client_id": client_id}
    if redirect_uri:
        q["redirect_uri"] = redirect_uri
    if state:
        q["state"] = state
    return f"{AUTHORITY}/{tenant or 'organizations'}/adminconsent?" + urlencode(q)


def app_permissions() -> tuple:
    """The Krusgraph app's delegated permissions, from access.py (the table on /it and docs/SCOPES.md)."""
    from . import access
    out = [(g.scope, g.resource, "") for g in access.table_grants()]
    out += [(o.scope, o.resource, "optional: only when the operator switches it on") for o in access.OPT_IN]
    return tuple(out)


def workload_permissions() -> tuple:
    """The workload app's delegated permissions (Power BI Service), from the code that checks them on the token:
    the self-check's reads, Create's write permission (Item.ReadWrite.All covers every output; each output's narrower
    one is accepted too), OneLake for the schema shortcuts, and the two optional ones."""
    from . import shortcut_plan, workload_api as wa
    res = "Power BI Service"
    reads = [alts[0] for alts in wa.SELFCHECK_SCOPES]
    out = [(s, res, "reading workspaces and items") for s in reads]
    out.append(("Item.ReadWrite.All", res, "Create, for every output (or the narrower permission of each output)"))
    out.append((shortcut_plan.SCOPE, res, "Create the shortcuts, when several lakehouses are planned as one"))
    from . import access                                   # FOLDER1: the item's folder (access.WORKLOAD_ONLY)
    out += [(g.scope, g.resource, f"since {g.since}: {g.tools}") for g in access.WORKLOAD_ONLY]   # LC3: Azure Storage too
    out.append((wa.REFRESH_SCOPE, res, "optional: one refresh of a semantic model after Create"))
    out.append((wa.EXECUTE_SCOPE, res, "optional: Run once and Schedule of a pipeline"))
    return tuple(out)


def steps(app_client_id: str = "", tenant: str = "", consent_state: str = "", site: str = "") -> list[Step]:
    """Every step, by role, in the order to do them. `tenant` (a signed-in visitor's tenant id) fills the consent
    addresses; `consent_state` (the getting-started list's signed state) lets /consent/done mark step 1."""
    from . import tenant_settings as ts
    from . import workload_api as wa
    from .pages import CONSENT_PATH, _vars
    v = _vars()
    product, contact = v["PRODUCT"], v["CONTACT"]
    site = site or ("https://" + v["DOMAIN"])
    app_id = app_client_id or v["CLIENT_ID"]
    out = [
        Step("consent-app", "entra", f"Approve the {product} app (admin consent)", "Grant admin consent",
             ("Microsoft Entra admin center", "Entra ID", "Enterprise apps", "All applications", product, "Security",
              "Permissions", "Grant admin consent"),
             f"Lets {_e(product)} act as each signed-in person, with that person's own Fabric rights, from an AI "
             "assistant (the hosted MCP server). Delegated permissions only; the app has no application permissions. "
             f"Until someone has signed in once, {_e(product)} is not yet under Enterprise apps: use the link instead.",
             way="assistant", evidence="consented",
             links=(("Open admin consent in Microsoft Entra",
                     consent_link(app_id, tenant, site + CONSENT_PATH, consent_state)),),
             permissions=app_permissions(),
             note="Microsoft brings the administrator back to this site, which says whether the consent was granted."),
        Step("consent-workload", "entra", f"Approve the {product} for Fabric workload app (admin consent)",
             "Grant admin consent",
             ("Microsoft Entra admin center", "Entra ID", "Enterprise apps", "All applications", wa.WORKLOAD_APP_NAME,
              "Security", "Permissions", "Grant admin consent"),
             f"The {_e(product)} item inside Fabric calls our engine with each person's own permissions (delegated), "
             "through its own Entra app. A permission added later, such as the OneLake one, needs the consent again.",
             way="fabric", links=(("Open admin consent in Microsoft Entra", consent_link(WORKLOAD_APP_ID, tenant)),),
             permissions=workload_permissions()),
        Step("publish", "fabric", f"Ask for {product} for Fabric in your tenant", "Your tenant ID",
             ("Microsoft Entra admin center", "Overview", "Tenant ID"),
             f"{_e(product)} for Fabric is in public preview and is published to an organisation's tenant on request "
             f"during the Preview. Send your tenant ID to <a href=\"mailto:{_e(contact)}\">{_e(contact)}</a>; after a "
             "purchase in Microsoft Marketplace we already have it. We reply when it is published.",
             way="fabric", evidence="fabric_published_at", links=(("Microsoft Entra admin center", ENTRA),)),
        Step("workloads-not-validated", "fabric", "Let people use the workload",
             "Users can see and work with additional workloads not validated by Microsoft",
             TENANT_SETTINGS_PATH + ("Additional workloads",),
             "On, for the organisation or for a security group of the people who will use it. Microsoft notes that "
             "with it on, data and access tokens, including name and email, are sent to the workload's publisher; "
             "<a href=\"/it#stored\">For your IT department</a> says what we keep.",
             way="fabric", links=(("Microsoft Fabric", FABRIC), ("Learn: About tenant settings", LEARN_TENANT_SETTINGS)),
             note=TENANT_SETTINGS_OLD),
        Step("workloads-add", "fabric", "Let the right people add the workload",
             "Capacity admins and contributors can add and remove additional workloads",
             TENANT_SETTINGS_PATH + ("Additional workloads",),
             "On, for the people who will add the workload to a capacity (or the preview setting for workspace admins, "
             "where your tenant has it).",
             way="fabric", links=(("Microsoft Fabric", FABRIC), ("Learn: About tenant settings", LEARN_TENANT_SETTINGS)),
             note=TENANT_SETTINGS_OLD),
    ]
    for a in ts.for_outputs(list(ts.OUTPUTS)):
        when = "" if a["when"] == "always" else f" Only {_e(a['when'])}."
        flag = (" The Learn page does not say it in so many words for every output (unverified)."
                if a["status"] == ts.UNVERIFIED else "")
        out.append(Step(f"setting-{a['setting_id'].replace('_', '-')}", "fabric", f"Turn on: {a['setting']}",
                        a["setting"], TENANT_SETTINGS_PATH + (a["section"],),
                        f"Needed to create: {_e(', '.join(a['outputs']))}.{when}{flag} If it is off, Create is refused "
                        "and the answer quotes Fabric's own error code; the dry run still works.",
                        way="both", links=(("Microsoft Fabric", FABRIC), ("Learn", a["learn"])),
                        note=TENANT_SETTINGS_OLD))
    out += [
        Step("capacity", "capacity", "A workspace on a Fabric capacity", WORKSPACE_TYPE_STEPS[1],
             ("Fabric", "the workspace") + WORKSPACE_TYPE_STEPS,
             "Choose a Fabric workspace type and assign a Fabric capacity (F SKU, P SKU or trial) to the workspace, or "
             "have the capacity's administrator resume a paused one. Per-user licences such as Power BI Pro alone do "
             "not provide one.",
             way="both", evidence="first_check_at",
             links=(("Microsoft Fabric", FABRIC), ("Learn: Reassign a workspace to a different capacity", LEARN_REASSIGN))),
        Step("add-workload", "capacity", f"Add {product} (preview) to the capacity or workspace", f"{product} (preview)",
             ("Fabric", "the capacity or workspace", "additional workloads"),
             f"Once we have replied that it is published to your tenant, a person the setting \"Capacity admins and "
             f"contributors can add and remove additional workloads\" covers adds {_e(product)} (preview), publisher "
             "Kruse Consulting AB, where your team will use it, as the capacity settings ask. Fabric's wording can "
             "differ from ours.",
             way="fabric", links=(("Microsoft Fabric", FABRIC),)),
        Step("workspace-role", "capacity", "A workspace role for the people who build", "Contributor",
             ("Fabric", "the workspace", "Manage access", "Add people or groups", "Contributor"),
             "Viewer is enough to read, plan and check; creating items needs Contributor (or Member or Admin).",
             way="both", evidence="first_create_at",
             links=(("Microsoft Fabric", FABRIC), ("Learn: Give users access to workspaces", LEARN_WORKSPACE_ROLES))),
    ]
    return out


def done_line(step: Step, state: dict) -> str:
    """Why the service counts a step as done, from the field it already keeps; "" when it does not."""
    value = str(state.get(step.evidence) or "") if step.evidence else ""
    if not value or (step.evidence == "consented" and state.get("consented") is not True and value.lower() != "true"):
        return ""
    day = str(state.get("consented_at") or "")[:10] if step.evidence == "consented" else value[:10]
    on = f" ({day})" if day else ""
    return {
        "consented": f"The admin consent was recorded for your organisation{on}.",
        "fabric_published_at": f"Published to your tenant{on}.",
        "first_check_at": f"A check against your rows has answered for your organisation{on}, so a workspace on a "
                          "capacity is there.",
        "first_create_at": f"A Create has succeeded for your organisation{on}, so someone holds a role that may create.",
    }[step.evidence]


def split(all_steps: list[Step], state: dict | None) -> dict:
    """For a signed-in visitor: done (with why), left (seen not done) and unseen (Krusgraph cannot see them)."""
    state = state or {}
    done, left, unseen = [], [], []
    for s in all_steps:
        why = done_line(s, state)
        if why:
            done.append((s, why))
        elif s.evidence:
            left.append(s)
        else:
            unseen.append(s)
    return {"done": done, "left": left, "unseen": unseen}


def _crumbs(path: tuple) -> str:
    return " → ".join(f"<strong>{_e(p)}</strong>" for p in path)


def _step_html(s: Step, copy_ids: bool = True) -> str:
    from .marketplace import _copy
    perms = ""
    if s.permissions:
        items = "".join(f"<li><code>{_e(p)}</code> <span class=\"muted\">({_e(r)}{'; ' + _e(n) if n else ''})</span></li>"
                        for p, r, n in s.permissions)
        perms = f'<p class="admin-label">Delegated permissions it approves:</p><ul class="admin-perms">{items}</ul>'
    links = "".join(f'<a class="btn {"primary" if i == 0 and "adminconsent" in u else "ghost"}" href="{_e(u)}"'
                    + (' rel="noopener"' if u.startswith("http") else "") + f">{_e(label)}</a>"
                    for i, (label, u) in enumerate(s.links))
    copy = ""
    consent = next((u for _, u in s.links if "/adminconsent?" in u), "")
    if consent and copy_ids:
        copy = _copy(f"admin-{s.id}-link", consent, "Not the administrator? Send this link to yours:", "Copy the link")
    note = f'<p class="muted tiny">{s.note}</p>' if s.note else ""
    seen = "" if s.evidence else '<p class="muted tiny">Krusgraph cannot see whether this is done.</p>'
    return (f'<li class="admin-step" id="{_e(s.id)}" data-way="{_e(s.way)}"><h3>{_e(s.title)}</h3>'
            f'<p class="admin-way muted tiny">For: {_e(WAYS[s.way])}</p>'
            f'<p><span class="admin-label">Setting:</span> <strong class="admin-setting">{_e(s.setting)}</strong></p>'
            f'<p><span class="admin-label">Where:</span> {_crumbs(s.path)}</p>'
            f"<p>{s.text}</p>{perms}"
            + (f'<div class="ctas">{links}</div>' if links else "") + f"{copy}{note}{seen}</li>")


def _roles_html(chosen: list[Step], prefix: str = "") -> str:
    parts = []
    for rid, name, who in ROLES:
        mine = [s for s in chosen if s.role == rid]
        if not mine:
            continue
        parts.append(f'<section class="admin-role" id="{prefix}{rid}" aria-labelledby="{prefix}{rid}-h">'
                     f'<h2 id="{prefix}{rid}-h">{_e(name)}</h2><p class="muted">{_e(who)}</p>'
                     f'<ol class="admin-steps">{"".join(_step_html(s) for s in mine)}</ol></section>')
    return "".join(parts)


def page_body(all_steps: list[Step], state: dict | None, signed_in: bool, back: str, sign_in: str = "") -> str:
    """The page's body: every step by role for an anonymous visitor; for a signed-in one, what is left first, then
    what Krusgraph cannot see, then what is already done. `back` is the getting-started list's address."""
    intro = ("<p class=\"lede\">What each administrator does before Krusgraph works in your organisation, in order: "
             "the setting's name as Microsoft's screen shows it, where to click, and a link where Microsoft has a "
             "stable address. Microsoft's screens can be worded differently from these pages; when yours differ, follow "
             "what Microsoft shows.</p>"
             f'<p class="muted tiny">Read on Microsoft Learn on {READ_ON}: <a href="{LEARN_CONSENT}" rel="noopener">Grant '
             f'tenant-wide admin consent</a>, <a href="{LEARN_TENANT_SETTINGS}" rel="noopener">About tenant settings</a>. '
             "Krusgraph never reads or changes a tenant, capacity or Entra setting.</p>")
    foot = (f'<p class="muted tiny">If outbound traffic is filtered: allow HTTPS to the two addresses on '
            f'<a href="/docs/krusgraph-for-fabric/network-hosts">Network hosts</a>. The permissions and how to revoke '
            f'them: <a href="/it#permissions">For your IT department</a>. The getting-started list: '
            f'<a href="{_e(back)}">{_e(back)}</a>.</p>')
    if not signed_in:
        sign = (f'<p>Signed in with your work account, this page shows only the steps left for your organisation: '
                f'<a href="{_e(sign_in)}">Sign in to see what is left</a>.</p>' if sign_in else "")
        return f'{intro}{sign}<div class="admin-all" data-state="all">{_roles_html(all_steps)}</div>{foot}'
    parts = split(all_steps, state)
    if parts["left"]:
        left = (f'<div class="admin-left" data-state="left"><h2 class="h3">Left to do</h2>'
                f'{_roles_html(parts["left"], "left-")}</div>')
    else:
        left = ('<div class="admin-left" data-state="none-left"><h2 class="h3">Left to do</h2>'
                "<p><strong>Nothing left that Krusgraph can see.</strong> The steps below are settings Krusgraph cannot "
                "read; look at them only if Fabric or Entra refuses something.</p></div>")
    unseen = ""
    if parts["unseen"]:
        open_ = " open" if parts["left"] else ""
        unseen = (f'<details class="admin-unseen" data-state="unseen"{open_}><summary>Krusgraph cannot see these '
                  f'({len(parts["unseen"])}): skip any that are already on</summary>'
                  f'{_roles_html(parts["unseen"], "unseen-")}</details>')
    done = ""
    if parts["done"]:
        items = "".join(f'<li data-step="{_e(s.id)}"><strong>{_e(s.title)}</strong>: {_e(why)}</li>'
                        for s, why in parts["done"])
        done = (f'<section class="admin-done" data-state="done"><h2 class="h3">Already done</h2>'
                f'<p class="muted">From what Krusgraph already keeps for your organisation.</p><ul>{items}</ul></section>')
    return f"{intro}{left}{unseen}{done}{foot}"
