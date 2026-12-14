"""SU1 (14 December 2026): sign up on the website with a work e-mail address for a 90-day free trial.

Off unless KRUSGRAPH_SIGNUP=1. With the switch off the form is not rendered anywhere, POST and GET /signup answer 404,
nothing is written and the trial stays as billing.py has it (tests/test_su1_signup.py compares the pages byte for byte).

The form (form_html) stands on the home page, /start and three docs pages ("Measure Killer and Krusgraph", "Copilot
Studio, Joule and Krusgraph", and "Business Process Solutions and Krusgraph", where it takes the place of the e-mail
offer box): a work e-mail address, a consent checkbox that links to /privacy, and a honeypot field
that people do not see. No script, no captcha service, nothing from another site; the page's CSP (form-action 'self')
is unchanged.

POST /signup (server.py):
  1. A filled honeypot gets the same thank-you page and nothing is stored or sent.
  2. Per network (IP address) and per e-mail domain an in-memory limit (limits.Limiter: salted hashes in memory only,
     never stored); KRUSGRAPH_SIGNUP_RATE_IP (default 5/hour) and KRUSGRAPH_SIGNUP_RATE_DOMAIN (default 20/day).
  3. The address is normalised (trimmed, lower case, the domain as IDNA ASCII) and its domain taken. Consumer mail
     domains (Gmail, Outlook.com/Hotmail/Live, Yahoo, iCloud, Proton, GMX, web.de and similar) are refused in plain
     words: use your work address.
  4. The organisation's Microsoft Entra tenant id comes from the domain's public OpenID configuration,
     https://login.microsoftonline.com/<domain>/v2.0/.well-known/openid-configuration, its `issuer` GUID (a short
     timeout, no redirects). An unknown domain is told plainly that its organisation was not found in Microsoft Entra.
  5. One row per signup in the table the trial and the Marketplace rows already live in (marketplace.store()):
     PartitionKey "signup", RowKey "<tenant id>.<first 16 hex of SHA-256 of the address>", with the address (the
     founder follows up), the domain, the tenant id, the source page, the consent text's version and the time. No IP
     address. A second signup with the same address keeps the first row. Plus one row per organisation without any
     personal data, PartitionKey "signup-tenant", RowKey the tenant id, with the day of its first signup: billing.py
     reads it when the organisation first uses Krusgraph.
  6. The founder event `signup` on the existing founder channel (billing's log line and optional webhook): tenant,
     domain, source page and the address with its local part masked ("a…@alpha.example"). The full address is never
     logged.
  SU1 sends no e-mail. The thank-you page says what happens next. SU2 (onboarding.py, mail.py): with KRUSGRAPH_MAIL=1
  a new signup gets the welcome e-mail with a link to the organisation's onboarding page, and the event also says
  what the founder does next (publish to the tenant in Fabric).

The trial (billing.py): for an organisation with a signup the trial is KRUSGRAPH_SIGNUP_TRIAL_DAYS (default 90) days
instead of 30, counted from the organisation's FIRST USE (the trial row's first_seen), not from the signup, so the
administrator's steps do not use up the trial. An organisation already in its trial when it signs up gets its end moved
to first use + 90 days (never earlier). Exempt and subscribed organisations are unchanged; an ended trial is not
reopened. The founder can change any of this.

Personal data: the address is kept with consent as the basis, until 12 months after the trial ends or until the person
asks for deletion (docs/BILLING-MODEL.md, section 7, says how the row is deleted by hand).
"""
from __future__ import annotations

import hashlib
import html
import json
import logging
import os
import re
import threading
import time

FLAG = "KRUSGRAPH_SIGNUP"
DAYS_SETTING = "KRUSGRAPH_SIGNUP_TRIAL_DAYS"
DEFAULT_DAYS = 90
PATH = "/signup"
PARTITION = "signup"                     # one row per signup: the address, for the founder's follow-up
TENANT_PARTITION = "signup-tenant"       # one row per organisation, no personal data: read by billing.py
CONSENT_VERSION = "su1-2026-12-14"       # change with the consent text below
DEFAULT_RATE_IP = "5/hour"
DEFAULT_RATE_DOMAIN = "20/day"
DISCOVERY = "https://login.microsoftonline.com/{domain}/v2.0/.well-known/openid-configuration"
DISCOVERY_TIMEOUT = (3, 4)               # connect, read (seconds)
MAX_BODY = 4096
MSA_TENANT = "9188040d-6c67-4c5b-b112-36a304b66dad"   # personal Microsoft accounts (marketplace.MSA_TENANT)
# SU2: the founder's step after a signup, in the `signup` event (onboarding.py, docs/ONBOARDING-MAIL.md)
NEXT_STEP = ("publish to this tenant in Fabric: add {tid} under Krusgraph.Modeler, Publish, Selected tenants (at most 20 "
             "until the Workload Hub listing is public), then mark it with POST /admin/onboarding")
_ON = {"1", "true", "yes", "on"}
_GUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_LOCAL = re.compile(r"^[a-z0-9!#$%&'*+/=?^_`{|}~.-]{1,64}$")
_DOMAIN = re.compile(r"^(?=.{4,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?$")

# The pages the form stands on: source key -> (path, words for the founder)
SOURCES = {"home": "/", "start": "/start",
           "docs-measure-killer": "/docs/build-from-a-plan/measure-killer-and-krusgraph",
           "docs-joule": "/docs/get-started/copilot-studio-joule-and-krusgraph",
           "bps": "/docs/concepts/business-process-solutions-and-krusgraph",       # in place of the e-mail offer box
           "signup": PATH}
DOCS_SOURCES = {p: k for k, p in SOURCES.items() if p.startswith("/docs/")}
# The founder, 14 December 2026: on "Business Process Solutions and Krusgraph" the form takes the place of the offer box
# (pages.bps_offer_html, "90 days free by e-mail") while the switch is on; off, the box stays exactly as it was.
REPLACES = {SOURCES["bps"]: re.compile(r'<aside class="bps-offer" id="bps-offer".*?</aside>', re.S)}
# Where the form goes on the two site pages: just before this piece of the rendered page (tests check it is there).
PAGE_ANCHORS = {"/": '<section class="wrap two-paths"', "/start": '<section class="wrap cg-after"'}

# Consumer mail: exact domains, and providers with a country domain (hotmail.se, yahoo.co.uk, gmx.de, ...).
CONSUMER_DOMAINS = frozenset({
    "gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "live.com", "msn.com", "passport.com",
    "yahoo.com", "ymail.com", "rocketmail.com", "icloud.com", "me.com", "mac.com", "proton.me", "protonmail.com",
    "protonmail.ch", "pm.me", "gmx.com", "gmx.net", "gmx.de", "gmx.at", "gmx.ch", "web.de", "aol.com", "mail.com",
    "yandex.com", "yandex.ru", "mail.ru", "qq.com", "163.com", "126.com", "t-online.de", "freenet.de", "fastmail.com",
    "hey.com", "tutanota.com", "tuta.io", "zoho.com", "telia.com", "bredband.net", "spray.se", "comhem.se",
    "bluewin.ch", "orange.fr", "free.fr", "laposte.net", "libero.it", "seznam.cz", "wp.pl", "o2.pl", "duck.com"})
CONSUMER_PROVIDERS = frozenset({"gmail", "googlemail", "outlook", "hotmail", "live", "msn", "yahoo", "ymail", "gmx",
                                "aol", "yandex", "icloud"})

log = logging.getLogger("krusgraph.signup")


def enabled(environ=None) -> bool:
    return (os.environ if environ is None else environ).get(FLAG, "0").strip().lower() in _ON


def trial_days() -> int:
    try:
        days = int(os.environ.get(DAYS_SETTING, "").strip() or DEFAULT_DAYS)
    except ValueError:
        return DEFAULT_DAYS
    return days if 1 <= days <= 365 else DEFAULT_DAYS


# ------------------------------------------------------------------ the address --------------------------------------

class Refused(Exception):
    """A signup that is not taken, with the plain words the visitor sees and a short code for the tests and the log."""

    def __init__(self, code: str, words: str, status: int = 400) -> None:
        super().__init__(code)
        self.code, self.words, self.status = code, words, status


def normalise(raw: str) -> tuple[str, str]:
    """(address, domain): trimmed, lower case, the domain as IDNA ASCII. Refused when it is not one plain address."""
    text = (raw or "").strip().lower()
    if not text or len(text) > 254 or text.count("@") != 1 or any(c.isspace() for c in text):
        raise Refused("invalid", "That does not look like an e-mail address. Write it as name@yourcompany.com.")
    local, domain = text.split("@")
    try:
        domain = domain.rstrip(".").encode("idna").decode("ascii")
    except (UnicodeError, ValueError):
        raise Refused("invalid", "That does not look like an e-mail address. Write it as name@yourcompany.com.") from None
    if not _LOCAL.match(local) or local.startswith(".") or local.endswith(".") or ".." in local or not _DOMAIN.match(domain):
        raise Refused("invalid", "That does not look like an e-mail address. Write it as name@yourcompany.com.")
    return f"{local}@{domain}", domain


def consumer(domain: str) -> bool:
    labels = domain.split(".")
    if domain in CONSUMER_DOMAINS:
        return True
    # gmx.de, hotmail.se, yahoo.co.uk: a provider's name followed by a country domain, nothing in front of it
    return labels[0] in CONSUMER_PROVIDERS and (len(labels) == 2 or (len(labels) == 3 and labels[1] in {"co", "com"}))


def masked(address: str) -> str:
    """The only form an address is ever logged in: the first character of the local part, then an ellipsis."""
    local, _, domain = address.partition("@")
    return f"{local[:1]}…@{domain}"


def row_key(tid: str, address: str) -> str:
    return f"{tid}.{hashlib.sha256(address.encode('utf-8')).hexdigest()[:16]}"


# ------------------------------------------------------------------ Microsoft Entra ----------------------------------

def _http_get(url: str):
    import requests
    return requests.get(url, timeout=DISCOVERY_TIMEOUT, allow_redirects=False)


def tenant_of(domain: str, get=None) -> str:
    """The Entra tenant id of a domain from its public OpenID configuration's issuer. Refused with plain words when the
    domain has no organisation in Microsoft Entra, or Entra could not be asked."""
    not_found = Refused("not_found", f"We could not find an organisation for {domain} in Microsoft Entra. Krusgraph "
                                     "signs people in with Microsoft Entra, so the trial needs the work address your "
                                     "organisation uses there.")
    try:
        r = (get or _http_get)(DISCOVERY.format(domain=domain))
    except Exception as e:  # noqa: BLE001 — a timeout or a network error; logged by type only
        log.warning("signup: Microsoft Entra could not be asked (%s)", type(e).__name__)
        raise Refused("discovery_failed", "We could not reach Microsoft Entra to find your organisation just now, so "
                                          "nothing was saved. Please try again in a few minutes.", 503) from None
    if getattr(r, "status_code", 0) != 200:
        raise not_found
    try:
        issuer = str((r.json() or {}).get("issuer") or "")
    except ValueError:
        raise not_found from None
    m = re.fullmatch(r"https://login\.microsoftonline\.com/(" + _GUID.pattern + r")/v2\.0/?", issuer.lower())
    if not m:
        raise not_found
    tid = m.group(1)
    if tid == MSA_TENANT:
        raise Refused("consumer", "That is a personal address. Please use your work address.")
    return tid


# ------------------------------------------------------------------ the rows -----------------------------------------

def store():
    from . import marketplace
    return marketplace.store().store


def tenant_signed_up(tid: str, rows=None) -> bool:
    """Whether the organisation has signed up (billing.py asks this when it starts a trial). Only with the switch on."""
    if not enabled() or not tid:
        return False
    row, _ = (rows or store()).get(TENANT_PARTITION, tid.lower())
    return row is not None


def record(address: str, domain: str, tid: str, source: str, rows=None, clock=time.time) -> bool:
    """The signup row (True when new; False when this address had signed up before and its row is kept), the
    organisation's row, and the running trial's end moved to first use + the signup's days."""
    rows = rows or store()
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(clock()))
    new = rows.put({"PartitionKey": PARTITION, "RowKey": row_key(tid, address), "email": address, "domain": domain,
                    "tenant": tid, "source": source, "consent_version": CONSENT_VERSION, "signed_up_at": now}, "")
    if rows.get(TENANT_PARTITION, tid)[0] is None:
        rows.put({"PartitionKey": TENANT_PARTITION, "RowKey": tid, "first_signup_at": now, "domain": domain}, "")
    extend_trial(tid, rows, clock)
    return new


def extend_trial(tid: str, rows, clock=time.time) -> bool:
    """A trial that is running gets its end moved to first use + the signup's days (never earlier). An exempt or
    subscribed organisation, one without a trial row, or one whose trial has ended is left as it is."""
    from . import billing
    if billing.exempt(tid) or billing._subscribed(tid):
        return False
    for _ in range(5):
        row, etag = rows.get(billing.PARTITION, tid)
        if not row or not row.get("first_seen") or not row.get("trial_ends"):
            return False
        now = clock()
        ends = billing._parse(row["trial_ends"])
        if now >= ends:
            return False
        days = trial_days()
        new_end = billing._parse(row["first_seen"]) + days * billing.DAY
        if new_end <= ends:
            return False
        changed = {k: v for k, v in row.items() if not k.startswith("_")}
        changed.update(trial_ends=billing._iso(new_end), trial_days=str(days), notice_sent="")
        if rows.put(changed, etag):
            try:
                billing.trials()._keep(tid, changed)
            except Exception:  # noqa: BLE001 — the cache refreshes on its own within a minute
                pass
            return True
    return False


# ------------------------------------------------------------------ the limit ----------------------------------------

_limiter = None
_limiter_lock = threading.Lock()


def limiter():
    global _limiter
    with _limiter_lock:
        if _limiter is None:
            from .limits import Limiter, parse
            _limiter = Limiter(parse(os.environ.get("KRUSGRAPH_SIGNUP_RATE_IP") or DEFAULT_RATE_IP),
                               parse(os.environ.get("KRUSGRAPH_SIGNUP_RATE_DOMAIN") or DEFAULT_RATE_DOMAIN))
        return _limiter


def set_limiter(lim) -> None:
    global _limiter
    with _limiter_lock:
        _limiter = lim


def _too_many(hit: dict) -> Refused:
    minutes = max(1, -(-int(hit["retry_after"]) // 60))
    return Refused("rate_limited", f"Too many signups from here just now. Please try again in {minutes} minute"
                                   f"{'s' if minutes != 1 else ''}.", 429)


# ------------------------------------------------------------------ one signup ---------------------------------------

def handle(form: dict, ip: str, get=None, rows=None, emit=None, clock=time.time) -> dict:
    """One POST /signup, without the web parts: {"ok": True, "domain", "tid", "new"} or {"ok": False, "code", "words",
    "status"}. `form` maps each field to its (first) value."""
    if (form.get("website") or "").strip():                  # the honeypot: people never see it, so never fill it
        return {"ok": True, "honeypot": True, "domain": "", "tid": "", "new": False}
    try:
        hit = limiter().check(ip or "unknown", None)
        if hit:
            raise _too_many(hit)
        address, domain = normalise(form.get("email", ""))
        if consumer(domain):
            raise Refused("consumer", "That is a personal address. Please use your work address, the one your "
                                      "organisation signs in to Microsoft with.")
        if (form.get("consent") or "") != "yes":
            raise Refused("consent", "Please tick the box to agree that we keep your address for this trial.")
        hit = limiter().check(None, domain)
        if hit:
            raise _too_many(hit)
        tid = tenant_of(domain, get=get)
        source = form.get("source", "")
        source = source if source in SOURCES else "unknown"
        try:
            new = record(address, domain, tid, source, rows=rows, clock=clock)
        except Exception as e:  # noqa: BLE001 — the store could not be written; logged by type only
            log.warning("signup: not saved (%s)", type(e).__name__)
            raise Refused("store", "Your signup could not be saved just now. Please try again in a few minutes.", 503) from None
    except Refused as r:
        source = form.get("source", "")
        return {"ok": False, "code": r.code, "words": r.words, "status": r.status,
                "value": (form.get("email") or "").strip()[:254], "source": source if source in SOURCES else "signup"}
    from . import billing, onboarding
    # SU2: the event says what the founder does by hand (Fabric's Selected tenants list cannot be written by the app)
    (emit or billing._default_emit)({"event": "signup", "tenant": tid, "domain": domain, "source": source,
                                     "email": masked(address), "new": new, "next": NEXT_STEP.format(tid=tid)})
    try:                                            # SU2: the welcome e-mail (onboarding.py; logged only with KRUSGRAPH_MAIL off)
        onboarding.after_signup(tid, row_key(tid, address), new, store=rows, clock=clock)
    except Exception as e:  # noqa: BLE001 — the signup is stored; an e-mail never changes the answer
        log.warning("signup: welcome e-mail not handled (%s)", type(e).__name__)
    return {"ok": True, "domain": domain, "tid": tid, "new": new}


# ------------------------------------------------------------------ the pages ----------------------------------------

def _contact() -> str:
    from .pages import _vars
    return _vars()["CONTACT"]


def form_html(source: str, value: str = "", error: str = "") -> str:
    """The form, one partial for every page it stands on. Reuses the site's classes (card, connect-form, btn); no new
    stylesheet, no script."""
    days = trial_days()
    err = (f'<p class="su-error" id="su-error" role="alert" style="color:var(--coral-ink);font-weight:700;margin:0">'
           f'{html.escape(error)}</p>') if error else ""
    described = ' aria-describedby="su-error" aria-invalid="true"' if error else ""
    return f"""<section class="wrap" id="trial-signup" aria-labelledby="trial-signup-h" style="padding-top:0">
<div class="card soft" style="max-width:760px">
<h2 id="trial-signup-h" class="h3">Start a {days}-day free trial for your organisation</h2>
<p class="muted" style="margin:0 0 12px">Sign up with your work e-mail address. The {days} days start when your organisation first uses Krusgraph, not today. We read your organisation from your address in Microsoft Entra and contact you about the next steps. No payment details.</p>
<form class="connect-form" method="post" action="{PATH}">
{err}<label for="su-email">Work e-mail address<input id="su-email" name="email" type="email" autocomplete="email" inputmode="email" required maxlength="254" value="{html.escape(value, quote=True)}"{described}></label>
<label for="su-consent" style="display:flex;gap:10px;align-items:flex-start;font-weight:400"><input id="su-consent" name="consent" type="checkbox" value="yes" required style="width:auto;margin-top:4px;padding:0"><span>I agree that Kruse Consulting AB keeps my work e-mail address to contact me about this trial, as the <a href="/privacy">privacy notice</a> describes. I can ask for it to be deleted at any time.</span></label>
<div hidden><label for="su-website">Leave this field empty<input id="su-website" name="website" type="text" tabindex="-1" autocomplete="off"></label></div>
<input type="hidden" name="source" value="{html.escape(source if source in SOURCES else 'unknown', quote=True)}">
<div><button class="btn primary" type="submit">Start the free trial</button></div>
</form>
</div>
</section>"""


def inject_page(path: str, body: str) -> str:
    """The form on the home page and /start, just before PAGE_ANCHORS[path]. The body itself when the switch is off."""
    if not enabled() or path not in PAGE_ANCHORS:
        return body
    source = next(k for k, p in SOURCES.items() if p == path)
    anchor = PAGE_ANCHORS[path]
    form = form_html(source) + "\n\n"
    return body.replace(anchor, form + anchor, 1) if anchor in body else body + "\n" + form


def inject_docs(path: str, body: str) -> str:
    """The form on the docs pages in DOCS_SOURCES: in place of the box REPLACES names, else before the page's first
    section heading (after its opening). The body itself when the switch is off."""
    if not enabled() or path not in DOCS_SOURCES:
        return body
    form = form_html(DOCS_SOURCES[path]).replace('class="wrap" id="trial-signup"', 'id="trial-signup"')
    box = REPLACES.get(path)
    if box is not None and box.search(body):
        return box.sub(lambda _m: form, body, count=1)
    i = body.find("<h2")
    return body + "\n" + form if i < 0 else body[:i] + form + "\n" + body[i:]


def _page(title: str, inner: str) -> str:
    from .pages import _shell
    body = f'<section class="wrap" style="padding-top:24px">{inner}</section>'
    return _shell(title + " — {{PRODUCT}}", "Start a free trial of Krusgraph for your organisation.", body,
                  page="signup", nav="", noindex=True, path=PATH)


def form_page(error: str = "", value: str = "", source: str = "signup") -> str:
    """GET /signup, and the form again with the reason when a signup was not taken."""
    inner = (f'<h1>Start a {trial_days()}-day free trial</h1>' + form_html(source, value, error)
             .replace('class="wrap" id="trial-signup"', 'id="trial-signup"'))
    return _page("Start a free trial", inner)


def thanks_page(domain: str) -> str:
    """What happens next. No time is promised; nothing is sent by e-mail from here."""
    days = trial_days()
    contact = html.escape(_contact())
    who = f" for <strong>{html.escape(domain)}</strong>" if domain else ""
    inner = f"""<h1>Thank you</h1>
<p class="lead">We have your work address{who}. Here is what happens next.</p>
<ol>
<li><strong>Your {days} days start with your organisation's first use of Krusgraph</strong>, not today, so the
administrator's steps below do not use up the trial.</li>
<li><strong>The hosted MCP server</strong> (Krusgraph in Claude or another AI client) can be used once an administrator
of your organisation has approved Krusgraph in Microsoft Entra. The steps are on <a href="/start">Connect Krusgraph</a>.</li>
<li><strong>Krusgraph for Fabric</strong> (the Krusgraph item in your Fabric workspace) becomes available once Krusgraph
is published to your organisation's tenant. We will contact you about it. What your administrator does is on
<a href="/pilot/fabric">Krusgraph in Microsoft Fabric</a>.</li>
</ol>
{_mail_line(contact)}"""
    return _page("Thank you", inner)


def _mail_line(contact: str) -> str:
    """The thank-you page's last line. SU2: with KRUSGRAPH_MAIL=1 the welcome e-mail is sent automatically; off, the
    line is SU1's, byte for byte."""
    from . import mail
    if mail.enabled():
        return (f'<p class="muted">We are sending you an e-mail with a link to your organisation\'s onboarding page. '
                f'To have your address deleted, write to <a href="mailto:{contact}">{contact}</a>. How we handle it: '
                f'<a href="/privacy">privacy notice</a>.</p>')
    return (f'<p class="muted">This site sends no e-mail; we write to you ourselves. To have your address deleted, write to\n'
            f'<a href="mailto:{contact}">{contact}</a>. How we handle it: <a href="/privacy">privacy notice</a>.</p>')


def response_body(result: dict) -> str:
    if result.get("ok"):
        return thanks_page(result.get("domain", ""))
    return form_page(result.get("words", ""), result.get("value", ""), result.get("source", "signup"))


def event_line(event: dict) -> str:
    """The founder event as billing logs it (for the tests: the address is masked)."""
    return json.dumps({"krusgraph": "billing", **event}, separators=(",", ":"))
