"""SU2 (14 December 2026): the personal onboarding page, the automatic e-mails around a website signup, the founder's
"published in Fabric" mark, and the optional auto-allow of signed-up organisations in the workload's tenant check.

Builds on SU1 (signup.py). Everything here needs KRUSGRAPH_SIGNUP=1; the e-mails also need KRUSGRAPH_MAIL=1 (mail.py),
and the auto-allow KRUSGRAPH_SIGNUP_AUTO_ALLOW=1. All three are off by default.

The onboarding page, /onboard/<token>. The token is 32 random bytes (secrets.token_urlsafe), sent only in an e-mail to
the address that signed up, never shown on a web page and never logged; the table keeps only its SHA-256 (PartitionKey
"onboard-token", RowKey the hash) with the tenant, the signup row's key, the kind ("onboard" or "unsubscribe") and when
it expires (KRUSGRAPH_ONBOARD_TOKEN_DAYS, default 120 days; unsubscribe links 400 days). The address carries no personal
data. The page shows one organisation, the one in the token's row: its e-mail domain and tenant id, never an address,
never another organisation. Referrer-Policy no-referrer, so the token does not travel to Microsoft's pages it links to;
no-store and noindex. A token that is unknown or expired gets one plain page, with no hint of which.

What the page shows, from what the server already knows (nothing is asked of the visitor):

  signed up                   the signup row (always done on this page)
  available in Fabric         done when the founder has marked the tenant as published in Fabric (POST /admin/onboarding)
                              and the workload's backend answers the tenant (KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS empty or
                              holding it, a Marketplace subscription, or the auto-allow below). Until then: "We are making
                              Krusgraph available for your organisation", with no time promised
  app approved                the first call from the tenant with a valid token (consented_at, written here on the first
                              tool call or workload call), or the trial row's first_seen
  first item opened           the Krusgraph item called /workload/v1/access (opened_at)
  first build                 a Create that succeeded (built_at, or activity.py's first_create_at)

consented_at, opened_at and built_at are days written into the organisation's `signup-tenant` row (SU1's row with no
personal data), only for organisations that have one; each replica remembers what it wrote, so a tenant costs at most one
read per step and replica.

Fabric's own publish list (Publish -> Selected tenants, at most 20 tenants until the workload is listed in the Workload
Hub) cannot be read or written by the app: the founder adds the tenant by hand, then marks it here. The founder event
`signup` says so with the tenant id. The auto-allow only opens the engine's tenant check; Fabric still shows the item only
to tenants on that list.

The e-mails (mail_texts.py has every word): (a) welcome right after a new signup; (b) when the tenant is marked
published; (c) 5 days after (b) without a sign-in from the tenant, once; (d) 7 days before the trial ends, once; (e)
after the trial has ended, once (within ENDED_WITHIN days). (c), (d) and (e) are reminders: the billing sweep (every 6
hours) sends them, and the person's unsubscribe link stops them (`unsubscribed_at` in the signup row). (a) and (b) are
what the person asked for and are sent regardless. Each goes to every person of the organisation who signed up, once per
person and step (mail.py's outbox).

Deletion on request (POST /admin/onboarding, action delete, with the address): the person's signup row, their outbox
rows and their tokens are deleted. The organisation's `signup-tenant` row holds no personal data and stays.
"""
from __future__ import annotations

import hashlib
import html
import logging
import os
import re
import secrets
import threading
import time

from . import mail_texts

AUTO_ALLOW_FLAG = "KRUSGRAPH_SIGNUP_AUTO_ALLOW"
TOKEN_PARTITION = "onboard-token"
TOKEN_DAYS_SETTING = "KRUSGRAPH_ONBOARD_TOKEN_DAYS"
DEFAULT_TOKEN_DAYS = 120
UNSUBSCRIBE_DAYS = 400
CONSENT_REMINDER_DAYS = 5
CONSENT_REMINDER_UNTIL = 30          # days after (b) when (c) is no longer worth sending (the switch came on late)
TRIAL_NOTICE_DAYS = 7
ENDED_WITHIN = 14                    # days after the end within which (e) is still sent
PATH, UNSUBSCRIBE_PATH, ADMIN_PATH = "/onboard", "/unsubscribe", "/admin/onboarding"
PROGRESS = ("consented", "opened", "built")
NO_ROW_AGAIN = 600                   # seconds before a replica looks again for a tenant that had no signup row
ALLOW_TTL = 60                       # seconds a replica keeps the auto-allow answer per tenant
DAY = 86400
_ON = {"1", "true", "yes", "on"}
_TOKEN = re.compile(r"^[A-Za-z0-9_-]{40,64}$")
_GUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")

log = logging.getLogger("krusgraph.onboarding")


def enabled() -> bool:
    from . import signup
    return signup.enabled()


def auto_allow_enabled(environ=None) -> bool:
    env = os.environ if environ is None else environ
    return enabled() and env.get(AUTO_ALLOW_FLAG, "0").strip().lower() in _ON


def token_days() -> int:
    try:
        days = int(os.environ.get(TOKEN_DAYS_SETTING, "").strip() or DEFAULT_TOKEN_DAYS)
    except ValueError:
        return DEFAULT_TOKEN_DAYS
    return days if 1 <= days <= 400 else DEFAULT_TOKEN_DAYS


def _iso(t: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def _parse(iso: str) -> float:
    import calendar
    return float(calendar.timegm(time.strptime(iso, "%Y-%m-%dT%H:%M:%SZ")))


def _words(iso: str) -> str:
    t = time.gmtime(_parse(iso))
    return f"{t.tm_mday} {time.strftime('%B %Y', t)}"


def _rows():
    from . import marketplace
    return marketplace.store().store


def _clean(row: dict) -> dict:
    return {k: v for k, v in row.items() if not k.startswith("_")}


# ------------------------------------------------------------------ tokens ---------------------------------------------

def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_token(store, kind: str, tenant: str, signup_key: str, clock=time.time) -> tuple[str, str]:
    """(token, its hash). Only the hash is stored."""
    days = token_days() if kind == "onboard" else UNSUBSCRIBE_DAYS
    now = clock()
    for _ in range(3):
        token = secrets.token_urlsafe(32)
        h = token_hash(token)
        if store.put({"PartitionKey": TOKEN_PARTITION, "RowKey": h, "kind": kind, "tenant": tenant,
                      "signup": signup_key, "created_at": _iso(now), "expires_at": _iso(now + days * DAY)}, ""):
            return token, h
    raise RuntimeError("no new token could be stored")


def lookup(store, token: str, kind: str, clock=time.time) -> dict | None:
    """The token's row when the token is well formed, known, of this kind and not expired; else None."""
    if not isinstance(token, str) or not _TOKEN.match(token):
        return None
    row, _ = store.get(TOKEN_PARTITION, token_hash(token))
    if not row or row.get("kind") != kind:
        return None
    if _parse(row.get("expires_at") or _iso(0)) <= clock():
        return None
    return row


# ------------------------------------------------------------------ the organisation's row -----------------------------

def tenant_row(store, tid: str) -> dict | None:
    from . import signup
    return store.get(signup.TENANT_PARTITION, (tid or "").lower())[0]


def _set_tenant(store, tid: str, change) -> dict | None:
    """Reads the signup-tenant row and writes change(row) back with its etag; None when there is no row."""
    from . import signup
    for _ in range(5):
        row, etag = store.get(signup.TENANT_PARTITION, tid)
        if row is None:
            return None
        new = change(_clean(row))
        if new is None:
            return row
        if store.put(new, etag):
            return new
    raise RuntimeError("the organisation's row kept changing while it was written")


def people(store, tid: str) -> list[dict]:
    """The signup rows of one organisation (RowKey starts with the tenant id)."""
    from . import signup
    return [r for r in store.query(signup.PARTITION) if str(r.get("RowKey", "")).startswith(tid + ".")]


# ------------------------------------------------------------------ progress from the tenant's calls -------------------

_noted: dict[tuple[str, str], float] = {}          # (tenant, step) -> 0 when written or already there; else when "no row"
_noted_lock = threading.Lock()


def _background(fn) -> None:
    threading.Thread(target=fn, daemon=True, name="krusgraph-onboarding").start()


def note(tid: str | None, step: str, store=None, clock=time.time) -> None:
    """The tenant's first successful call (consented), first item opened (opened) or first Create (built). Only with
    KRUSGRAPH_SIGNUP=1 and only for a tenant with a signup; the write runs in a background thread. Never raises."""
    try:
        if step not in PROGRESS or not tid or not enabled():
            return
        t = str(tid).strip().lower()
        if not _GUID.match(t):
            return
        now = clock()
        with _noted_lock:
            seen = _noted.get((t, step))
            if seen is not None and (seen == 0 or now - seen < NO_ROW_AGAIN):
                return
            if len(_noted) > 50000:
                _noted.clear()
            _noted[(t, step)] = now                 # claimed; set to 0 once written

        def run():
            try:
                rows = store or _rows()
                key = f"{step}_at"
                got = _set_tenant(rows, t, lambda r: None if r.get(key) else {**r, key: _iso(now)})
                with _noted_lock:
                    _noted[(t, step)] = now if got is None else 0
            except Exception as e:  # noqa: BLE001 — logged by type only, never the tenant id; tried again later
                log.warning("onboarding progress not written (%s)", type(e).__name__)
        _background(run)
    except Exception as e:  # noqa: BLE001 — recording never breaks a call
        log.warning("onboarding progress not written (%s)", type(e).__name__)


def forget_notes() -> None:
    with _noted_lock:
        _noted.clear()


# ------------------------------------------------------------------ the workload's tenant check -------------------------

def static_allowed() -> set[str]:
    return {t.strip().lower() for t in os.environ.get("KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS", "").split(",") if t.strip()}


_allow_cache: dict[str, tuple[bool, float]] = {}
_allow_lock = threading.Lock()


def signup_allowed(tid: str | None, store=None, clock=time.monotonic) -> bool:
    """KRUSGRAPH_SIGNUP_AUTO_ALLOW=1: an organisation with a signup is answered by the workload's backend like one on
    KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS. Cached ALLOW_TTL seconds; a store that cannot be read answers no (closed)."""
    if not auto_allow_enabled():
        return False
    t = str(tid or "").strip().lower()
    if not _GUID.match(t):
        return False
    now = clock()
    with _allow_lock:
        hit = _allow_cache.get(t)
        if hit and now - hit[1] < ALLOW_TTL:
            return hit[0]
    try:
        ok = tenant_row(store or _rows(), t) is not None
    except Exception as e:  # noqa: BLE001 — closed for this tenant; the static list is not affected
        log.warning("signup lookup for the tenant check failed (%s); answered no", type(e).__name__)
        ok = False
    with _allow_lock:
        if len(_allow_cache) > 20000:
            _allow_cache.clear()
        _allow_cache[t] = (ok, now)
    return ok


def forget_allowed() -> None:
    with _allow_lock:
        _allow_cache.clear()


def backend_allows(tid: str, store=None) -> bool:
    """Whether the workload's backend answers this tenant now: no static list, on it, subscribed, or auto-allowed."""
    allowed = static_allowed()
    if not allowed or tid in allowed:
        return True
    from . import tenant_access
    return tenant_access.subscribed(tid) or signup_allowed(tid, store)


# ------------------------------------------------------------------ the checklist --------------------------------------

def _first(*values) -> str:
    vals = sorted(str(v)[:10] for v in values if v)
    return vals[0] if vals else ""


def checklist(store, tid: str, signed_up_at: str) -> list[dict]:
    """The five steps for one organisation: {id, title, done, waiting, day, text}. Reads only that tenant's rows."""
    from . import billing, marketplace
    org = tenant_row(store, tid) or {}
    trial = store.get(billing.PARTITION, tid)[0] or {}
    sub = store.get(marketplace.PARTITION, tid)[0] or {}
    published = _first(org.get("published_at"), sub.get("fabric_published_at"))
    available = bool(published) and backend_allows(tid, store)
    consented = _first(org.get("consented_at"), trial.get("first_seen"), sub.get("consented_at"))
    opened = _first(org.get("opened_at"))
    built = _first(org.get("built_at"), trial.get("first_create_at"), sub.get("first_create_at"))
    return [
        {"id": "signed-up", "title": "Signed up", "done": True, "day": (signed_up_at or "")[:10],
         "text": "We have your signup."},
        {"id": "available", "title": "Krusgraph available in Fabric for your organisation", "done": available,
         "waiting": not available, "day": published if available else "",
         "text": ("Krusgraph for Fabric is published to your organisation's tenant." if available else
                  "We are making Krusgraph available for your organisation. We will write to you when it is.")},
        {"id": "consented", "title": "Krusgraph approved in Microsoft Entra", "done": bool(consented), "day": consented,
         "text": ("We have seen a sign-in from your organisation." if consented else
                  "An administrator approves the app with the links below. This step is done when someone in your "
                  "organisation first signs in to Krusgraph.")},
        {"id": "opened", "title": "First Krusgraph item opened in Fabric", "done": bool(opened), "day": opened,
         "text": ("Someone has opened a Krusgraph item." if opened else
                  "In a workspace: + New item, then Krusgraph.")},
        {"id": "built", "title": "First build", "done": bool(built), "day": built,
         "text": ("Krusgraph has created its first item for your organisation." if built else
                  "Check, review, dry run, then Create.")},
    ]


# ------------------------------------------------------------------ the pages -------------------------------------------

def _e(x) -> str:
    return html.escape(str(x), quote=True)


def _page(title: str, inner: str, path: str = PATH) -> str:
    from .pages import _shell
    body = f'<section class="wrap" style="padding-top:24px">{inner}</section>'
    return _shell(title + " — {{PRODUCT}}", "Your organisation's steps to start with Krusgraph.", body,
                  page="onboard", nav="", noindex=True, path=path)


def not_found_page() -> str:
    from .pages import _vars
    contact = _e(_vars()["CONTACT"])
    return _page("Link not valid", f"""<h1>This link is not valid</h1>
<p class="lead">The link may have expired or been replaced by a newer one from a later e-mail.</p>
<p>Write to <a href="mailto:{contact}">{contact}</a> and we will send you a new one. The steps for administrators are
also on <a href="/pilot/fabric">Krusgraph in Microsoft Fabric</a> and <a href="/start">Connect Krusgraph</a>.</p>""")


def page_html(store, token: str, clock=time.time) -> str | None:
    """The onboarding page for a valid token; None otherwise (the caller answers with not_found_page, 404)."""
    from . import admin_steps, signup
    from .pages import _vars
    tok = lookup(store, token, "onboard", clock)
    if tok is None:
        return None
    tid = str(tok.get("tenant") or "").lower()
    person = store.get(signup.PARTITION, tok.get("signup") or "")[0]
    if not _GUID.match(tid) or person is None or str(person.get("tenant", "")).lower() != tid:
        return None
    v = _vars()
    domain = person.get("domain", "")
    steps = checklist(store, tid, person.get("signed_up_at", ""))
    items = []
    for s in steps:
        state = "Done" if s["done"] else ("In progress" if s.get("waiting") else "Not yet")
        mark = "✓" if s["done"] else ("…" if s.get("waiting") else "○")
        day = f", {_e(_words(s['day'] + 'T00:00:00Z'))}" if s["done"] and s.get("day") else ""
        items.append(f'<li id="step-{s["id"]}" data-state="{"done" if s["done"] else "waiting" if s.get("waiting") else "todo"}">'
                     f'<span aria-hidden="true">{mark}</span> <strong>{_e(s["title"])}</strong>: '
                     f'<span>{state}{day}.</span> <span class="muted">{_e(s["text"])}</span></li>')
    mcp_consent = admin_steps.consent_link(v["CLIENT_ID"], tid)
    workload_consent = admin_steps.consent_link(admin_steps.WORKLOAD_APP_ID, tid)
    inner = f"""<h1>Your Krusgraph onboarding</h1>
<p class="lead">For <strong>{_e(domain)}</strong>, tenant id <code>{_e(tid)}</code>. Krusgraph is in preview.</p>
<p class="muted">This page is for your organisation. Share it only with colleagues who help set Krusgraph up.</p>

<h2 id="where">Where your organisation is</h2>
<ol class="su2-checklist">
{"".join(items)}
</ol>

<h2 id="entra">Approve Krusgraph in Microsoft Entra</h2>
<p>An administrator (Global Administrator, Privileged Role Administrator, Cloud Application Administrator or Application
Administrator) approves each app once for the organisation. The links already carry your tenant id. Each permission and
why it is needed: <a href="/it">For your IT department</a>.</p>
<ul>
<li><a href="{_e(mcp_consent)}">Approve the Krusgraph app</a>, for the MCP server (Krusgraph in Claude or another AI client).</li>
<li><a href="{_e(workload_consent)}">Approve the Krusgraph for Fabric app</a> (client id <code>{_e(admin_steps.WORKLOAD_APP_ID)}</code>), for the Krusgraph item in Fabric.</li>
</ul>

<h2 id="fabric">Fabric admin settings, for Krusgraph for Fabric</h2>
<p>In Fabric: OneLake catalog, Govern, Configurations, Tenant settings (or Settings, Admin portal, Tenant settings), the
section Additional workloads:</p>
<ol>
<li><strong>Users can see and work with additional workloads not validated by Microsoft</strong>: on, for the organisation or for a security group of the people who will use it.</li>
<li><strong>Capacity admins and contributors can add and remove additional workloads</strong> (or the preview setting for workspace admins, where your tenant has it): on, for the people who will add Krusgraph.</li>
<li>For the capacity you use, the capacity admin allows the Krusgraph workload as the capacity settings ask.</li>
</ol>
<p>Then, in a workspace on that capacity: <strong>+ New item</strong>, then <strong>Krusgraph</strong>. More on
<a href="/pilot/fabric">Krusgraph in Microsoft Fabric</a>.</p>

<h2 id="mcp">The MCP server</h2>
<p>Add the connector <code>{_e(v["CLAUDE_URL"])}</code> in Claude or another MCP client; the steps are on
<a href="/start">Connect Krusgraph</a>. A first question to ask: “{_e(_first_question())}”</p>

<p class="muted">Questions: <a href="mailto:{_e(v["CONTACT"])}">{_e(v["CONTACT"])}</a>. How we handle your address:
<a href="/privacy">privacy notice</a>.</p>"""
    return _page("Your onboarding", inner)


def _first_question() -> str:
    from .pages import FIRST_QUESTION
    return FIRST_QUESTION


def unsubscribe_page(token: str, done: bool = False) -> str:
    if done:
        return _page("Reminders stopped", """<h1>Reminders stopped</h1>
<p class="lead">We will not send you more reminders about the trial.</p>
<p>If Krusgraph becomes available in Fabric for your organisation, we still tell you that once, because you asked for
it when you signed up. To have your address deleted altogether, reply to any of our e-mails.
<a href="/privacy">Privacy notice</a>.</p>""", path=UNSUBSCRIBE_PATH)
    return _page("Stop reminders", f"""<h1>Stop the trial reminders</h1>
<p class="lead">Press the button to stop the reminders about your Krusgraph trial.</p>
<form method="post" action="{UNSUBSCRIBE_PATH}/{_e(token)}"><button class="btn primary" type="submit">Stop the reminders</button></form>
<p class="muted"><a href="/privacy">Privacy notice</a>.</p>""", path=UNSUBSCRIBE_PATH)


def unsubscribe(store, token: str, clock=time.time) -> bool:
    """Stops reminders (c), (d) and (e) for the person of the token. True when the token was valid."""
    from . import signup
    tok = lookup(store, token, "unsubscribe", clock)
    if tok is None:
        return False
    for _ in range(5):
        row, etag = store.get(signup.PARTITION, tok.get("signup") or "")
        if row is None:
            return True                       # the person was deleted: nothing more is sent anyway
        if row.get("unsubscribed_at"):
            return True
        if store.put({**_clean(row), "unsubscribed_at": _iso(clock())}, etag):
            from . import mail
            mail.line({"event": "unsubscribed", "tenant": row.get("tenant", "")})
            return True
    return False


# ------------------------------------------------------------------ sending ---------------------------------------------

def _values(store, person: dict, clock=time.time) -> dict:
    from . import billing, legal, signup
    from .errors import site_origin
    from .pages import _vars
    v = _vars()
    site = site_origin()
    tid = str(person.get("tenant", "")).lower()
    trial = store.get(billing.PARTITION, tid)[0] or {}
    return {"domain": person.get("domain", ""), "days": signup.trial_days(), "mcp_url": v["CLAUDE_URL"],
            "site": site, "host": site.split("//", 1)[-1], "first_question": _first_question(), "contact": v["CONTACT"],
            "company_line": legal.company_line(), "offer_url": offer_url(),
            "trial_ends": _words(trial["trial_ends"]) if trial.get("trial_ends") else ""}


def offer_url() -> str:
    """The Marketplace offer link when one is configured (KRUSGRAPH_MARKETPLACE_OFFER_URL, the setting the upgrade link
    and /pricing already read); "" otherwise, and the e-mail then says to reply."""
    from .entitlements import upgrade_url
    offer = os.environ.get("KRUSGRAPH_MARKETPLACE_OFFER_URL", "").strip()
    url = upgrade_url()
    return url if offer and url == offer else ""


def _builder(store, person: dict, step: str, outbox_key: str, clock=time.time):
    """build() for mail.deliver: makes the tokens this e-mail carries (removing those of an earlier try of the same
    outbox row) and renders the text."""
    from . import mail, mail_texts
    from .errors import site_origin

    def build():
        old, _ = store.get(mail.PARTITION, outbox_key)
        for h in [x for x in str((old or {}).get("tokens") or "").split(",") if x]:
            _delete(store, TOKEN_PARTITION, h)
        tid, skey = str(person.get("tenant", "")).lower(), person["RowKey"]
        values = _values(store, person, clock)
        made, headers = [], {}
        site = site_origin()
        if step != "trial_ends_soon" and step != "trial_ended":
            token, h = new_token(store, "onboard", tid, skey, clock)
            made.append(h)
            values["onboard_url"] = f"{site}{PATH}/{token}"
        if step in mail_texts.REMINDERS:
            token, h = new_token(store, "unsubscribe", tid, skey, clock)
            made.append(h)
            values["unsubscribe_url"] = f"{site}{UNSUBSCRIBE_PATH}/{token}"
            headers = {"List-Unsubscribe": f"<{values['unsubscribe_url']}>",
                       "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"}
        return mail_texts.render(step, values), headers, made
    return build


def send(store, person: dict, step: str, clock=time.time) -> str:
    """One step to one person (mail.deliver: once, or logged when the switch is off). Reminders skip a person who
    unsubscribed."""
    from . import mail, mail_texts
    if step in mail_texts.REMINDERS and person.get("unsubscribed_at"):
        return "unsubscribed"
    key = mail.row_key(person["RowKey"], step)
    return mail.deliver(store, tenant=str(person.get("tenant", "")).lower(), signup_key=person["RowKey"], step=step,
                        to=person.get("email", ""), build=_builder(store, person, step, key, clock), clock=clock)


def after_signup(tid: str, signup_key: str, new: bool, store=None, clock=time.time, background=None) -> None:
    """SU1's hook after a stored signup: the welcome e-mail (a) to a new person, in a background thread. Never raises."""
    if not new or not enabled():
        return

    def run():
        try:
            from . import signup
            rows = store or _rows()
            person = rows.get(signup.PARTITION, signup_key)[0]
            if person:
                send(rows, person, "welcome", clock)
        except Exception as e:  # noqa: BLE001 — the sweep does not resend a welcome; the founder sees the signup event
            log.warning("welcome e-mail not handled (%s)", type(e).__name__)
    (background or _background)(run)


# ------------------------------------------------------------------ the founder's actions ------------------------------

def mark_published(store, tid: str, on: bool = True, clock=time.time) -> dict:
    """The founder has added the tenant to the workload's Selected tenants in Fabric (on) or removed it (off). On:
    published_at in the signup-tenant row, and e-mail (b) to each person of the organisation."""
    tid = (tid or "").strip().lower()
    if not _GUID.match(tid):
        return {"ok": False, "error": "not a tenant id"}
    now = clock()
    if on:
        row = _set_tenant(store, tid, lambda r: None if r.get("published_at") else {**r, "published_at": _iso(now)})
    else:
        row = _set_tenant(store, tid, lambda r: {**r, "published_at": ""} if r.get("published_at") else None)
    if row is None:
        return {"ok": False, "error": "no signup for that tenant id"}
    out = {"ok": True, "tenant": tid, "published_at": row.get("published_at", ""),
           "backend_allows": backend_allows(tid, store)}
    if on:
        out["mail"] = {p["RowKey"].split(".", 1)[1]: send(store, p, "fabric_available", clock) for p in people(store, tid)}
        if not out["backend_allows"]:
            out["warning"] = ("The workload's backend does not answer this tenant yet: add it to workload_allowed_tenants "
                              "or turn on KRUSGRAPH_SIGNUP_AUTO_ALLOW.")
    return out


def _delete(store, pk: str, rk: str) -> bool:
    deleter = getattr(store, "delete", None)
    if deleter is None:
        raise RuntimeError("this store cannot delete rows")
    return deleter(pk, rk)


def delete_person(store, address: str) -> dict:
    """A deletion request: the person's signup rows (one per tenant they signed up for), their outbox rows and every
    token made for them. Counts only in the answer."""
    from . import mail, signup
    try:
        address, _ = signup.normalise(address)
    except signup.Refused:
        return {"ok": False, "error": "not an e-mail address"}
    digest = hashlib.sha256(address.encode("utf-8")).hexdigest()[:16]
    keys = [r["RowKey"] for r in store.query(signup.PARTITION)
            if str(r.get("RowKey", "")).endswith("." + digest) and r.get("email") == address]
    counts = {"signup": 0, "outbox": 0, "tokens": 0}
    for key in keys:
        for r in store.query(mail.PARTITION):
            if r.get("signup") == key or str(r.get("RowKey", "")).startswith(key + "."):
                counts["outbox"] += bool(_delete(store, mail.PARTITION, r["RowKey"]))
        for r in store.query(TOKEN_PARTITION):
            if r.get("signup") == key:
                counts["tokens"] += bool(_delete(store, TOKEN_PARTITION, r["RowKey"]))
        counts["signup"] += bool(_delete(store, signup.PARTITION, key))
    from . import mail as _m
    _m.line({"event": "deleted_on_request", **counts})
    return {"ok": True, **counts}


def status(store) -> list[dict]:
    """The founder's view: per organisation with a signup, its days and how many e-mails are in which state. No
    address; the domain only."""
    from . import mail, signup
    orgs = {r["RowKey"]: r for r in store.query(signup.TENANT_PARTITION)}
    persons: dict[str, int] = {}
    unsub: dict[str, int] = {}
    for p in store.query(signup.PARTITION):
        t = str(p.get("tenant", "")).lower()
        persons[t] = persons.get(t, 0) + 1
        unsub[t] = unsub.get(t, 0) + bool(p.get("unsubscribed_at"))
    mails: dict[str, dict] = {}
    for m in store.query(mail.PARTITION):
        t = str(m.get("tenant", "")).lower()
        bucket = mails.setdefault(t, {})
        k = f"{m.get('step')}:{m.get('status')}"
        bucket[k] = bucket.get(k, 0) + 1
    return [{"tenant": t, "domain": o.get("domain", ""), "first_signup_at": o.get("first_signup_at", ""),
             "people": persons.get(t, 0), "unsubscribed": unsub.get(t, 0),
             "published_at": o.get("published_at", ""), "consented_at": o.get("consented_at", ""),
             "opened_at": o.get("opened_at", ""), "built_at": o.get("built_at", ""),
             "backend_allows": backend_allows(t, store), "mail": mails.get(t, {})} for t, o in sorted(orgs.items())]


# ------------------------------------------------------------------ the sweep -------------------------------------------

def reminders_due(store, person: dict, now: float) -> list[str]:
    """Which of (c), (d), (e) are due for one person now (mail.py's outbox keeps each to once)."""
    from . import billing
    tid = str(person.get("tenant", "")).lower()
    if person.get("unsubscribed_at") or not _GUID.match(tid):
        return []
    out = []
    org = tenant_row(store, tid) or {}
    trial = store.get(billing.PARTITION, tid)[0] or {}
    published = org.get("published_at") or ""
    consented = org.get("consented_at") or trial.get("first_seen")
    if published and not consented:
        p = _parse(published)
        if p + CONSENT_REMINDER_DAYS * DAY <= now < p + CONSENT_REMINDER_UNTIL * DAY:
            out.append("consent_reminder")
    ends = trial.get("trial_ends") or ""
    if ends and billing.enabled() and not billing.exempt(tid) and not billing._subscribed(tid):
        e = _parse(ends)
        if e - TRIAL_NOTICE_DAYS * DAY <= now < e:
            out.append("trial_ends_soon")
        elif e <= now < e + ENDED_WITHIN * DAY:
            out.append("trial_ended")
    return out


def sweep(store=None, clock=time.time) -> dict:
    """Every 6 hours (billing.start_sweeper): accepted e-mails' operations read, retries whose time has come, then the
    reminders that are due. Only with KRUSGRAPH_SIGNUP=1; with KRUSGRAPH_MAIL off the reminders are only logged."""
    from . import mail, signup
    counts = {"polled": 0, "retried": 0, "reminders": 0}
    if not enabled():
        return counts
    rows = store or _rows()
    now = clock()
    persons = {p["RowKey"]: p for p in rows.query(signup.PARTITION)}
    if mail.enabled():
        for m in rows.query(mail.PARTITION):
            if m.get("status") == "accepted":
                mail.poll(rows, m, clock)
                counts["polled"] += 1
            elif mail.due_again(m, now):
                person = persons.get(m.get("signup", ""))
                if person is None:                       # deleted on request meanwhile
                    _delete(rows, mail.PARTITION, m["RowKey"])
                    continue
                if m.get("step") in mail_texts.REMINDERS and person.get("unsubscribed_at"):
                    continue
                mail.retry(rows, m, person.get("email", ""),
                           _builder(rows, person, m.get("step", ""), m["RowKey"], clock), clock)
                counts["retried"] += 1
    for person in persons.values():
        for step in reminders_due(rows, person, now):
            if send(rows, person, step, clock) == "accepted":
                counts["reminders"] += 1
    return counts

