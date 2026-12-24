"""TENANT1 (17 December 2026): the admin page under /app where an admin lists the organisations (Entra tenants) with
access to the Fabric workload, grants or extends a trial, and revokes or restores access, without a restart.

Who is an admin: a person signed in to /app (guided_app.py: Entra sign-in, a tenant on KRUSGRAPH_APP_TENANTS) whose
tenant id and object id are named together in KRUSGRAPH_APP_ADMINS ("<tenant id>:<object id>", separated by commas).
The object id is the person's own in Entra (Users -> the person -> Object ID); a name or e-mail address is never used,
because both can be changed or reused. With KRUSGRAPH_APP_ADMINS empty (the default) the page and its API answer the
site's 404 to everyone, as /app does while it is closed; to anyone who is not an admin they answer the same 404.

Before TENANT1 the operator's views were /metrics and /admin/* behind KRUSGRAPH_METRICS_TOKEN (server.operator_refusal),
a shared token typed into a form. This page uses a person's own sign-in instead, so every change names who made it.

Addresses (guided_app.App):
  GET  /app/admin/tenants              the page: the switches, the tenants, the forms and the latest audit rows
  POST /app/admin/tenants/change       the page's forms (form-encoded, with the page's one-session form key)
  POST /app/api/admin/tenants          the same as JSON for scripts: {"action": "list" | "trial" | "revoke" | "restore",
                                       "tenant": "<id>", "days": n, "note": "..."}
Access is checked here, in the API, on every request: this site's Origin, the session, the admin pair. The page only
shows what the API allows.

What a change does (tenant_access.py): "trial" starts a trial or extends it by `days` from the later of today and its
current end, and clears a revocation; "revoke" refuses the tenant from the table (a trial or a subscription no longer
admits it); "restore" clears the revocation. A tenant on KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS is admitted by the setting
and is not revoked here (the answer says so); KRUSGRAPH_BLOCKED_TENANTS is the emergency block. Every change first
writes an audit row (who, what, which tenant, when, the detail), then makes the change, then writes its outcome on the
same row, so no change is made without its row. Nothing here sends anything to anyone.
"""
from __future__ import annotations

import hashlib
import hmac
import html
import json
import os
import re
import time

ADMINS_ENV = "KRUSGRAPH_APP_ADMINS"
ACTIONS = ("list", "trial", "revoke", "restore")
INVOICE_ACTIONS = {"invoice-grant": "grant", "invoice-extend": "extend", "invoice-end": "end",
                   "invoice-list": "list"}   # INV1: invoiced organisations (invoice_entitlements.py)
FORM_FIELDS = ("action", "tenant", "days", "note", "plan", "until", "start", "seats", "ref", "country", "force")
NOTE_MAX = 200
_GUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def admins() -> frozenset[tuple[str, str]]:
    """KRUSGRAPH_APP_ADMINS as (tenant id, object id) pairs, lower case; malformed entries are ignored."""
    out = set()
    for part in re.split(r"[\s,;]+", os.environ.get(ADMINS_ENV, "")):
        tid, _, oid = part.strip().lower().partition(":")
        if _GUID.match(tid) and _GUID.match(oid):
            out.add((tid, oid))
    return frozenset(out)


def is_admin(tid: str | None, oid: str | None) -> bool:
    return (str(tid or "").lower(), str(oid or "").lower()) in admins()


def form_key(sid: str) -> str:
    """The page's form key: bound to this session, so a form from another session (or site) is refused."""
    return hashlib.sha256(("tenant-admin|" + sid).encode()).hexdigest()[:32]


def form_key_ok(sid: str, given: str) -> bool:
    return bool(given) and hmac.compare_digest(form_key(sid).encode(), str(given).encode())


def _store():
    from . import tenant_access
    return tenant_access.raw_store()


def handle(data: dict, actor: dict, store=None, clock=time.time) -> tuple[dict, int]:
    """One admin request. `actor` is {"name", "ref"} from the session. Returns (answer, HTTP status)."""
    from . import tenant_access as ta
    action = str((data or {}).get("action") or "list").strip().lower()
    if action in INVOICE_ACTIONS:                        # INV1: who is the operator's Entra object id, never a name
        from . import invoice_entitlements as inv
        got, status = inv.handle({**data, "action": INVOICE_ACTIONS[action]}, str((actor or {}).get("oid") or ""), store)
        if status == 200 and got.get("done"):
            got = {**got, "done": action, "tenant": (got.get("invoice") or {}).get("org", "")}
        return got, status
    if action not in ACTIONS:
        return {"error": f"Unknown action. Use one of: {', '.join(ACTIONS)}.", "kind": "bad_request"}, 400
    try:
        store = store if store is not None else _store()
    except Exception as e:  # noqa: BLE001 — no store configured or reachable
        return {"error": f"The access table cannot be reached ({type(e).__name__}). Set KRUSGRAPH_ENTITLEMENTS_TABLE.",
                "kind": "unavailable"}, 503
    if action == "list":
        try:
            got = {"tenants": ta.tenants(store, clock()), "audit": ta.recent_audit(store), "switches": switches()}
        except Exception as e:  # noqa: BLE001
            return {"error": f"The access table could not be read ({type(e).__name__}).", "kind": "unavailable"}, 503
        from . import invoice_entitlements as inv
        if inv.enabled():                                # INV1: only with KRUSGRAPH_INVOICES on
            try:
                got["invoiced"] = inv.listing(store, clock())
            except Exception as e:  # noqa: BLE001 — the rest of the page still works
                got["invoiced"] = {"error": f"The invoiced rows could not be read ({type(e).__name__})."}
        from . import onboarding_funnel
        if onboarding_funnel.enabled():                  # ONB1: only with KRUSGRAPH_ONBOARDING_FUNNEL on
            try:
                got["funnel"] = onboarding_funnel.report(store)
            except Exception as e:  # noqa: BLE001 — the rest of the page still works
                got["funnel"] = {"error": f"The onboarding rows could not be read ({type(e).__name__})."}
        return got, 200
    tid = str(data.get("tenant") or "").strip().lower()
    if not _GUID.match(tid):
        return {"error": "The tenant id is not a tenant id (8-4-4-4-12 hexadecimal characters).", "kind": "bad_request"}, 400
    note = re.sub(r"[\x00-\x1f\x7f]", " ", str(data.get("note") or ""))[:NOTE_MAX].strip()
    detail: dict = {"note": note} if note else {}
    if action == "trial":
        try:
            days = int(data.get("days") if data.get("days") not in (None, "") else ta.trial_days())
        except (TypeError, ValueError):
            days = 0
        if not 1 <= days <= ta.MAX_TRIAL_DAYS:
            return {"error": f"Days must be a whole number from 1 to {ta.MAX_TRIAL_DAYS}.", "kind": "bad_request"}, 400
        detail["days"] = days
    if action == "revoke" and tid in ta.listed_tenants():
        return {"error": "This tenant is on KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS, so the setting admits it and a revocation "
                         "here would not stop it. Remove it from that setting with the App setting workflow, or add it "
                         "to KRUSGRAPH_BLOCKED_TENANTS to block it at once on every route.",
                "kind": "conflict", "tenant": tid}, 409
    now = clock()
    try:
        row = ta.audit(store, actor, action, tid, detail, now)
    except Exception as e:  # noqa: BLE001 — without its audit row, nothing is changed
        return {"error": f"Nothing was changed: the audit row could not be written ({type(e).__name__}).",
                "kind": "unavailable"}, 503
    try:
        if action == "trial":
            before, after = ta.grant_trial(store, tid, days, now)
            if _revoked(store, tid):                     # a new trial also lifts a revocation
                ta.set_revoked(store, tid, False, now)
            result = {"trial_ends": after, "trial_ends_before": before or ""}
        else:
            was = ta.set_revoked(store, tid, action == "revoke", now)
            result = {"revoked": action == "revoke", "was_revoked": was}
    except Exception as e:  # noqa: BLE001
        ta.update_audit(store, row, f"failed: {type(e).__name__}")
        return {"error": f"The change could not be written ({type(e).__name__}); the audit row says so.",
                "kind": "unavailable"}, 503
    ta.update_audit(store, row, "done: " + json.dumps(result, sort_keys=True)[:300])
    return {"done": action, "tenant": tid, **result, "audit": {"at": row["at"], "actor": row["actor"]},
            "takes_effect": "at once on this replica, within a minute on the others"}, 200


def _revoked(store, tid: str) -> bool:
    from .tenant_access import ACCESS_PARTITION
    row, _ = store.get(ACCESS_PARTITION, tid)
    return bool((row or {}).get("revoked"))


def switches() -> dict:
    from . import tenant_access as ta
    return {"table": ta.table_on(), "auto_trial": ta.auto_trial_on(), "trial_days": ta.trial_days(),
            "blocked": len(ta.blocked_tenants()), "listed": len(ta.listed_tenants())}


# ------------------------------------------------------------------ the page -------------------------------------------

def _e(v) -> str:
    return html.escape(str(v if v is not None else ""), quote=True)


def page_html(answer: dict, key: str, message: str = "", status: int = 200) -> str:
    """The admin page: plain HTML forms, no script (the /app page's CSP allows none inline)."""
    from .guided_app import PATH
    action = PATH + "/admin/tenants/change"
    sw = answer.get("switches") or switches()
    on_off = lambda b: "on" if b else "off"  # noqa: E731
    rows = []
    for t in answer.get("tenants") or []:
        forms = []
        if not t.get("listed"):
            if t.get("revoked"):
                forms.append(_form(action, key, t["tenant"], "restore", "Restore"))
            else:
                forms.append(_form(action, key, t["tenant"], "revoke", "Revoke"))
        forms.append(_form(action, key, t["tenant"], "trial", "Extend trial", days=sw["trial_days"]))
        rows.append(f"<tr><td><code>{_e(t['tenant'])}</code></td><td>{'yes' if t['access'] else 'no'}</td>"
                    f"<td>{_e(t['why'])}</td><td>{_e(t.get('trial_ends') or '')}</td><td>{_e(t.get('subscription') or '')}</td>"
                    f"<td>{''.join(forms)}</td></tr>")
    audit = "".join(f"<tr><td>{_e(a['at'])}</td><td>{_e(a['actor'])}</td><td>{_e(a['action'])}</td>"
                    f"<td><code>{_e(a['tenant'])}</code></td><td>{_e(a['detail'])}</td><td>{_e(a['outcome'])}</td></tr>"
                    for a in answer.get("audit") or [])
    msg = f'<p class="admin-message" role="status">{_e(message)}</p>' if message else ""
    err = f'<p class="admin-error" role="alert">{_e(answer["error"])}</p>' if answer.get("error") else ""
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow"><title>Tenant access</title>
<link rel="stylesheet" href="/static/site.css"></head>
<body><main class="wrap prose" data-page="tenant-admin">
<h1>Tenant access</h1>
{msg}{err}
<p>Access from the table (KRUSGRAPH_TENANT_ACCESS=table): <strong>{on_off(sw['table'])}</strong>.
Trial on the first opening after admin consent (KRUSGRAPH_TENANT_AUTO_TRIAL): <strong>{on_off(sw['auto_trial'])}</strong>,
{_e(sw['trial_days'])} days. Tenants on the setting list: {_e(sw['listed'])}. Blocked by setting: {_e(sw['blocked'])}.</p>
<p>While access from the table is off, these rows do not decide who may open the workload; the setting list does.
A change here takes effect at once on this replica and within a minute on the others.</p>
<h2>Grant or extend a trial</h2>
<form method="post" action="{_e(action)}"><input type="hidden" name="key" value="{_e(key)}">
<input type="hidden" name="action" value="trial">
<label>Tenant id <input name="tenant" required pattern="[0-9a-fA-F-]{{36}}" size="38"></label>
<label>Days <input name="days" type="number" min="1" max="366" value="{_e(sw['trial_days'])}"></label>
<label>Note <input name="note" maxlength="{NOTE_MAX}"></label>
<button type="submit">Grant or extend</button></form>
<h2>Tenants</h2>
<table><thead><tr><th>Tenant id</th><th>Access now</th><th>Why</th><th>Trial ends</th><th>Subscription</th><th>Change</th></tr></thead>
<tbody>{''.join(rows) or '<tr><td colspan="6">No tenants yet.</td></tr>'}</tbody></table>
<h2>Latest changes</h2>
<table><thead><tr><th>When (UTC)</th><th>Who</th><th>What</th><th>Tenant id</th><th>Detail</th><th>Outcome</th></tr></thead>
<tbody>{audit or '<tr><td colspan="6">No changes yet.</td></tr>'}</tbody></table>
{_invoices_html(answer.get("invoiced"), action, key)}{_funnel_html(answer.get("funnel"))}<p><a href="{_e(PATH)}">Back to the app</a></p>
</main></body></html>"""


def _invoices_html(got: dict | None, action: str, key: str) -> str:
    """INV1: the invoiced organisations: grant, extend and end, with the latest changes (who = an object id)."""
    if got is None:
        return ""
    if got.get("error"):
        return f'<h2>Invoiced organisations</h2>\n<p class="admin-error" role="alert">{_e(got["error"])}</p>\n'
    from .invoice_entitlements import ENV, PLANS, REF_MAX, EUROPE
    hidden = f'<input type="hidden" name="key" value="{_e(key)}">'
    rows = []
    for r in got.get("invoices") or []:
        forms = ""
        if not r.get("ended_at"):
            forms = (f'<form method="post" action="{_e(action)}" class="inline">{hidden}'
                     f'<input type="hidden" name="action" value="invoice-extend"><input type="hidden" name="tenant" '
                     f'value="{_e(r["org"])}"><input name="until" type="date" required aria-label="New end day">'
                     f'<button type="submit">Extend</button></form>'
                     f'<form method="post" action="{_e(action)}" class="inline">{hidden}'
                     f'<input type="hidden" name="action" value="invoice-end"><input type="hidden" name="tenant" '
                     f'value="{_e(r["org"])}"><button type="submit">End now</button></form>')
        rows.append(f"<tr><td><code>{_e(r['org'])}</code></td><td>{'yes' if r.get('active') else 'no'}</td>"
                    f"<td>{_e(r.get('plan'))}</td><td>{_e(r.get('start'))}</td><td>{_e(r.get('end'))}</td>"
                    f"<td>{_e(r.get('seats') or '')}</td><td>{_country_cell(r.get('country'), EUROPE)}</td><td>{_e(r.get('invoice_ref'))}</td><td>{forms}</td></tr>")
    audit = "".join(f"<tr><td>{_e(a['at'])}</td><td><code>{_e(a['by'])}</code></td><td>{_e(a['action'])}</td>"
                    f"<td><code>{_e(a['org'])}</code></td><td>{_e(a['detail'])}</td><td>{_e(a['outcome'])}</td></tr>"
                    for a in got.get("audit") or [])
    plans = "".join(f'<option value="{_e(p)}">{_e(p)}</option>' for p in PLANS)
    on = "on" if got.get("switch") else "off: the rows are kept but not read"
    return f"""<h2>Invoiced organisations</h2>
<p>Create for an organisation the publisher invoices directly, as an active Marketplace subscription opens it.
Read from the table ({ENV}): <strong>{_e(on)}</strong>. Active through the end day (UTC). No amount is kept here.</p>
<form method="post" action="{_e(action)}">{hidden}<input type="hidden" name="action" value="invoice-grant">
<label>Tenant id <input name="tenant" required pattern="[0-9a-fA-F-]{{36}}" size="38"></label>
<label>Plan <select name="plan">{plans}</select></label>
<label>First day <input name="start" type="date"></label>
<label>Last day <input name="until" type="date" required></label>
<label>Seats (optional) <input name="seats" type="number" min="1"></label>
<label>Invoice reference <input name="ref" required maxlength="{REF_MAX}"></label>
<label>Billing country (ISO code) <input name="country" maxlength="2" size="3" pattern="[A-Za-z]{{2}}"></label>
<label><input type="checkbox" name="force" value="1"> Grant although the country is outside Europe</label>
<button type="submit">Grant</button></form>
<p>Invoices go only to customers within Europe ({len(EUROPE)} countries: the EU and EEA, Switzerland and the United
Kingdom); everyone else buys through Microsoft Marketplace. A country outside that list is refused unless the box is
ticked.</p>
<table><thead><tr><th>Organisation</th><th>Active</th><th>Plan</th><th>First day</th><th>Last day</th><th>Seats</th>
<th>Country</th><th>Invoice reference</th><th>Change</th></tr></thead>
<tbody>{''.join(rows) or '<tr><td colspan="9">No invoiced organisations.</td></tr>'}</tbody></table>
<table><thead><tr><th>When (UTC)</th><th>Who (object id)</th><th>What</th><th>Organisation</th><th>Detail</th><th>Outcome</th></tr></thead>
<tbody>{audit or '<tr><td colspan="6">No changes yet.</td></tr>'}</tbody></table>
"""


def _country_cell(country, europe) -> str:
    """INV1: the billing country, with a warning when none is recorded or it is outside Europe (granted with force)."""
    if not country:
        return '<span class="admin-error">not recorded (invoices go only within Europe)</span>'
    if country not in europe:
        return f'{_e(country)} <span class="admin-error">outside Europe, granted with force</span>'
    return _e(country)


def _funnel_html(funnel: dict | None) -> str:
    """ONB1: the onboarding funnel (onboarding_funnel.py); empty unless the list answer carries it (switch on)."""
    if funnel is None:
        return ""
    if funnel.get("error"):
        return f'<h2>Onboarding funnel</h2>\n<p class="admin-error" role="alert">{_e(funnel["error"])}</p>\n'
    from .onboarding_funnel import STEPS
    counts = "".join(f"<tr><td>{_e(c['label'])}</td><td>{_e(c['tenants'])}</td></tr>" for c in funnel.get("steps") or [])
    rows = "".join("<tr><td><code>" + _e(t["tenant"]) + "</code></td>"
                   + "".join(f"<td>{_e(t.get(f) or '')}</td>" for _, f, _ in STEPS) + "</tr>"
                   for t in funnel.get("tenants") or [])
    heads = "".join(f"<th>{_e(label)} (UTC day)</th>" for _, _, label in STEPS)
    return f"""<h2>Onboarding funnel</h2>
<p>Organisations (Entra tenants) that reached each step, from KRUSGRAPH_ONBOARDING_FUNNEL. One day per step and tenant;
no person, name or data value is kept.</p>
<table><thead><tr><th>Step</th><th>Tenants</th></tr></thead><tbody>{counts}</tbody></table>
<table><thead><tr><th>Tenant id</th>{heads}</tr></thead>
<tbody>{rows or '<tr><td colspan="4">No organisations yet.</td></tr>'}</tbody></table>
"""


def _form(action: str, key: str, tid: str, what: str, label: str, days: int | None = None) -> str:
    extra = (f'<input type="number" name="days" min="1" max="366" value="{_e(days)}" aria-label="Days" size="4">'
             if days is not None else "")
    return (f'<form method="post" action="{_e(action)}" class="inline"><input type="hidden" name="key" value="{_e(key)}">'
            f'<input type="hidden" name="action" value="{_e(what)}"><input type="hidden" name="tenant" value="{_e(tid)}">'
            f'{extra}<button type="submit">{_e(label)}</button></form>')
