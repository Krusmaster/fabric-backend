"""RENEW1 (29 December 2026), the renewal watch: a Marketplace subscription whose renewal is off gives the founder one
reminder before it ends, and /admin/customers shows it with a draft mail to copy. Off unless KRUSGRAPH_RENEWAL_WATCH=1;
with the switch off nothing here calls Microsoft, reads or writes a row, or changes a page or a route.

What Microsoft says (learn.microsoft.com, read 29 December 2026):

  - Get subscription answers `autoRenew` (true or false), `term.endDate` ("the last day the subscription is valid") and
    `isFreeTrial` ("if not returned the value is false"):
    /partner-center/marketplace-offers/pc-saas-fulfillment-subscription-api
  - the webhook's events are Subscribe, ChangePlan, ChangeQuantity, Renew, Suspend, Unsubscribe and Reinstate, so none
    says that renewal was turned off: /partner-center/marketplace-offers/pc-saas-fulfillment-webhook
  - "The default for the autorenewal setting is off for all SaaS subscriptions":
    /partner-center/marketplace-offers/pc-saas-fulfillment-life-cycle. So `autoRenew: false` can also be a customer who
    never turned renewal on, and only one that was seen on is said to have been turned off.

The sweep (billing.sweep_once, every 6 hours, after its other parts) asks Get subscription for each subscription the
Marketplace rows do not hold as Unsubscribed, and keeps Microsoft's last answer (below). /admin/customers shows it beside
our own status, and marks one that differs or whose end day has passed: access follows our row alone (billing.decide,
marketplace.features), which only the webhook and the landing page change, so a webhook that never came leaves it open.
Nothing here changes our status or anyone's access. For a subscription that is active here and at Microsoft it compares:

  off, and seen on earlier        stored; one founder event `renewal_off` at once, which may say that it was turned off
  off, never seen on              stored; one `renewal_off` when the end is near: NOTICE_LONG days before it, NOTICE_SHORT
                                  for a term of two months or less and for a free trial. A first look or a late sweep
                                  inside that window tells then
  off, already told in this term  no event (off, on and off again in one term is one reminder)
  on, was stored as off           cleared, and one founder event `renewal_on_again` when `renewal_off` had been sent, at
                                  most once per term
  anything else                   nothing: no `autoRenew` that is true or false, no end day, an end day that has passed,
                                  a status other than Subscribed, another subscription's id, or an error

The event is claimed with the row's etag before it is sent, as billing's other notices are, so replicas and restarts
send it once; a process that stops between the two loses it, and the page still shows the row. HTTP 429, 401 or 403, a
refused token, or three failed calls in a row end the pass, and the next sweep starts over.

Stored, inside the subscription's own entry in the tenant's Marketplace row (marketplace.py), and nothing else:

  renewal_off        the term's end day, while renewal is off (YYYY-MM-DD)
  renewal_off_seen   the day the sweep first saw it off
  renewal_off_trial  true when Microsoft's answer says free trial
  renewal_notice_from   the day from which the notice is due, for one never seen on
  renewal_seen_on    the day the sweep first saw renewal on, for as long as the entry is there
  renewal_told       the end day of the term whose reminder was sent
  renewal_on_told    the end day of the term for which "on again" was sent
  ms_status, ms_end, ms_renews, ms_checked   Microsoft's last answer: status, end day, "on" or "off", and the day it was
                     read; the day makes this one write per subscription and day

The answer from Microsoft also holds e-mail addresses and object ids; none is stored, logged or shown. The draft's name
and address are blanks: the only address the service can hold is a website signup's, kept for mail about that trial alone
(signup.py). Nothing here sends anything to a customer.
"""
from __future__ import annotations

import html
import json
import logging
import os
import re
import threading
import time

FLAG = "KRUSGRAPH_RENEWAL_WATCH"
PATH = "/admin/customers/renewal"
MS_KEYS = ("ms_status", "ms_end", "ms_renews", "ms_checked")
MAX_FAILURES = 3                         # failed calls in a row before the pass ends
STOP = (401, 403, 429)                   # the token or a throttle: the next subscription would get the same answer
NOTICE_LONG, NOTICE_SHORT = 30, 7        # days before the end, for one never seen on
LONG_MONTHS, LONG_DAYS = 2, 62           # a term longer than two months is long
OFF_KEYS = ("renewal_off", "renewal_off_seen", "renewal_off_trial", "renewal_notice_from")
TOLD_KEYS = ("renewal_told", "renewal_on_told")
_ON = {"1", "true", "yes", "on"}
NOTE = "Renewal is off by default at purchase. It has not been seen on for this subscription."

log = logging.getLogger("krusgraph.renewal")


def enabled(environ=None) -> bool:
    return (os.environ if environ is None else environ).get(FLAG, "0").strip().lower() in _ON


# ------------------------------------------------------------------ what an answer says --------------------------------

def reading(sub: dict, sid: str, today: str) -> dict | None:
    """Microsoft's answer for one subscription -> {off, end, trial, test, notice_from}, or None when it does not say
    enough to act on."""
    from . import activity, marketplace
    if not isinstance(sub, dict) or not isinstance(sub.get("autoRenew"), bool):
        return None
    if str(sub.get("id") or "").strip().lower() != sid.lower():
        return None
    if str(sub.get("saasSubscriptionStatus") or "").strip() not in marketplace.ACTIVE:
        return None
    end = marketplace.term_fields(sub)["term_end"]
    if not end or end < today:
        return None
    trial = sub.get("isFreeTrial") is True
    return {"off": not sub["autoRenew"], "end": end, "trial": trial, "test": sub.get("isTest") is True,
            "notice_from": activity._minus(end, NOTICE_SHORT if trial or not _long_term(sub, end) else NOTICE_LONG)}


def _long_term(sub: dict, end: str) -> bool:
    """Whether the term is longer than two months, by its unit (P1M, P1Y), else by its first and last day. A length
    Microsoft did not give counts as long, so the notice is early rather than late."""
    from . import activity, marketplace
    unit = marketplace.term_fields(sub)["term_unit"]
    if unit:
        return int(unit[1:-1]) * (12 if unit[-1] == "Y" else 1) > LONG_MONTHS
    start = marketplace.term_fields({"term": {"endDate": sub["term"].get("startDate")}})["term_end"]
    return not start or activity._days_between(start, end) > LONG_DAYS


def answered(sub: dict, sid: str, today: str) -> dict | None:
    """What is kept of Microsoft's answer (MS_KEYS), or None when it is not this subscription or has no known status."""
    from . import marketplace
    if not isinstance(sub, dict) or str(sub.get("id") or "").strip().lower() != sid.lower():
        return None
    status = str(sub.get("saasSubscriptionStatus") or "").strip()
    if status not in marketplace.RANK:
        return None
    out = {"ms_status": status, "ms_checked": today}
    if end := marketplace.term_fields(sub)["term_end"]:
        out["ms_end"] = end
    if isinstance(sub.get("autoRenew"), bool):
        out["ms_renews"] = "on" if sub["autoRenew"] else "off"
    return out


def step(entry: dict, seen: dict, today: str) -> tuple[dict, str]:
    """A stored subscription entry and a reading -> (the entry as it should be, the event to send or "")."""
    new, event = dict(entry), ""
    was_off = str(entry.get("renewal_off") or "")
    if seen["off"]:
        if was_off != seen["end"]:
            new["renewal_off_seen"] = today
        new["renewal_off"] = seen["end"]
        for k in ("renewal_off_trial", "renewal_notice_from"):
            new.pop(k, None)
        if seen["trial"]:
            new["renewal_off_trial"] = True
        if not entry.get("renewal_seen_on"):
            new["renewal_notice_from"] = seen["notice_from"]
        due = entry.get("renewal_seen_on") or today >= seen["notice_from"]
        if due and entry.get("renewal_told") != seen["end"]:
            new["renewal_told"], event = seen["end"], "renewal_off"
    else:
        for k in OFF_KEYS:
            new.pop(k, None)
        new.setdefault("renewal_seen_on", today)
        if was_off and entry.get("renewal_told") == was_off and entry.get("renewal_on_told") != was_off:
            new["renewal_on_told"], event = was_off, "renewal_on_again"
    for k in TOLD_KEYS:
        if new.get(k) and new[k] != seen["end"]:            # a term that is over: its marks have no more use
            new.pop(k)
    return new, event


def apply(store, tid: str, sid: str, seen: dict | None, now: float, answer: dict | None = None) -> dict | None:
    """Write Microsoft's last answer and what the reading changes, with the row's etag, and return the event this call
    claimed (or None)."""
    from . import activity, marketplace
    today = activity.day_of(now)
    for _ in range(5):
        row, etag = store.get(marketplace.PARTITION, tid)
        subs = marketplace._subs_of(row)
        entry = subs.get(sid)
        if not isinstance(entry, dict):
            return None
        new, event = dict(entry), ""
        if seen and entry.get("status") in marketplace.ACTIVE:
            new, event = step(entry, seen, today)
        if answer:
            new = {**{k: v for k, v in new.items() if k not in MS_KEYS}, **answer}
        if new == entry:
            return None
        subs[sid] = new
        out = {**{k: v for k, v in row.items() if not k.startswith("_")}, "subscriptions": json.dumps(subs, sort_keys=True)}
        if store.put(out, etag):
            return _event(event, tid, sid, new, seen, today) if event else None
    raise RuntimeError("the tenant's row kept changing while it was written")


def note(seen_on: str | None) -> str:
    """What may be said of a subscription with renewal off: that it was turned off only when it was seen on."""
    return f"Renewal was turned off: it was on when the sweep asked on {str(seen_on)[:10]}." if seen_on else NOTE


def _event(name: str, tid: str, sid: str, entry: dict, seen: dict, today: str) -> dict:
    from . import activity
    out = {"event": name, "tenant": tid, "subscription": sid, "plan": str(entry.get("plan") or ""),
           "kind": "free trial" if seen["trial"] else "paid"}
    if seen["test"]:
        out["test"] = True
    if name == "renewal_off":
        out.update({"ends": seen["end"], "days_left": activity._days_between(today, seen["end"]),
                    "subscribed_since": str(entry.get("since") or "")[:10] or "not recorded",
                    "note": note(entry.get("renewal_seen_on")), "next": "Draft mail: /admin/customers, under Renewal off. Nothing was sent to the customer."})
    else:
        out["term_ends"] = seen["end"]
    return out


# ------------------------------------------------------------------ the sweep ------------------------------------------

_api = None
_api_lock = threading.Lock()


def api():
    """The fulfilment API as the publisher's app (marketplace.Fulfilment), made once per process."""
    global _api
    with _api_lock:
        if _api is None:
            from . import marketplace
            _api = marketplace.Fulfilment(marketplace.Config.from_env())
        return _api


def set_api(a) -> None:
    global _api
    with _api_lock:
        _api = a


def sweep(store=None, fulfilment=None, now: float | None = None, emit=None) -> int:
    """One pass over the subscriptions that are not Unsubscribed here. Returns how many events were sent. An error is
    logged by its type or HTTP status, never with an id, and changes nothing for that subscription."""
    from . import activity, billing, marketplace
    if not marketplace.enabled():
        log.warning("renewal watch: %s needs KRUSGRAPH_MARKETPLACE=1; nothing was read", FLAG)
        return 0
    store = marketplace.store().store if store is None else store
    fulfilment = api() if fulfilment is None else fulfilment
    now = time.time() if now is None else now
    emit = emit or billing._default_emit
    sent, failed = 0, 0
    for row in store.query(marketplace.PARTITION):
        tid = str(row.get("RowKey") or "").lower()
        for sid, entry in sorted(marketplace._subs_of(row).items()):
            if not isinstance(entry, dict) or entry.get("status") == "Unsubscribed" or not marketplace.GUID.match(sid):
                continue
            try:
                sub = fulfilment.subscription(sid)
                today = activity.day_of(now)
                answer = answered(sub, sid, today)
                event = apply(store, tid, sid, reading(sub, sid, today), now, answer) if answer else None
                failed = 0
            except Exception as e:  # noqa: BLE001 — nothing is changed; the next sweep asks again
                status = getattr(e, "status", 0)
                failed += 1
                log.warning("renewal watch: a subscription was not read (%s)", f"HTTP {status}" if status else type(e).__name__)
                if status in STOP or failed >= MAX_FAILURES:
                    log.warning("renewal watch: this pass ended early; the next sweep starts over")
                    return sent
                continue
            if event:
                emit(event)
                sent += 1
    return sent


# ------------------------------------------------------------------ the operator's list --------------------------------

def _how_far(row: dict, days: dict) -> str:
    if days.get("first_create_at"):
        return f"created in Fabric (first {days['first_create_at']})"
    if days.get("first_check_at"):
        return f"checked tables (first {days['first_check_at']})"
    return "app approved" if row.get("consented") else "no step recorded"


def entries(bought: dict, trials: dict, today: str) -> list[dict]:
    """The active subscriptions stored as renewal off, the first to end first, with the use the rows already hold."""
    from . import activity, marketplace
    out = []
    for tid, row in bought.items():
        for sid, s in marketplace._subs_of(row).items():
            end = str(s.get("renewal_off") or "") if isinstance(s, dict) else ""
            if not marketplace._DAY.match(end) or s.get("status") not in marketplace.ACTIVE:
                continue
            if str(s.get("term_end") or "") > end:          # Renew came after the last sweep: the term went on
                continue
            if end < today or s.get("ms_status", "Subscribed") not in marketplace.ACTIVE:     # over: see last_answers
                continue
            days = activity.merged_days(row, trials.get(tid))
            out.append({"tenant": tid, "subscription": sid, "plan": str(s.get("plan") or ""), "test": bool(s.get("test")),
                        "kind": "free trial" if s.get("renewal_off_trial") else "paid", "ends": end,
                        "days_left": activity._days_between(today, end), "seen": str(s.get("renewal_off_seen") or "")[:10],
                        "seen_on": str(s.get("renewal_seen_on") or "")[:10] or None,
                        "notice": "sent" if s.get("renewal_told") == end else
                                  f"due {str(s.get('renewal_notice_from') or '')[:10] or 'at the next sweep'}",
                        "last_use": days.get("last_activity_at"), "how_far": _how_far(row, days)})
    return sorted(out, key=lambda e: (e["ends"], e["tenant"], e["subscription"]))


def last_answers(bought: dict, today: str) -> list[dict]:
    """Our status and Microsoft's last answer for every subscription that is not Unsubscribed here, the marked first."""
    from . import marketplace
    out = []
    for tid, row in bought.items():
        for sid, s in marketplace._subs_of(row).items():
            if not isinstance(s, dict) or s.get("status") == "Unsubscribed":
                continue
            here, there = str(s.get("status") or ""), str(s.get("ms_status") or "")
            end = max(str(s.get(k) or "")[:10] for k in ("ms_end", "term_end"))     # Renew may have come after the sweep
            end = end if marketplace._DAY.match(end) else ""
            marks = (["status differs"] if there and there != here else []) + (["end day passed"] if end and end < today else [])
            out.append({"tenant": tid, "subscription": sid, "test": bool(s.get("test")), "status_here": here,
                        "status_microsoft": there or None, "renewal": s.get("ms_renews"), "ends": end or None,
                        "last_checked": s.get("ms_checked"), "marks": marks})
    return sorted(out, key=lambda e: (not e["marks"], e["ends"] or "9", e["tenant"], e["subscription"]))


def answers_html(items: list[dict]) -> str:
    """The section of /admin/customers with Microsoft's last answers."""
    from .usage_metrics import _esc
    marked = sum(1 for e in items if e["marks"])
    out = [f"<h2>Microsoft's last answer ({len(items)}, {marked} marked)</h2>",
           '<p class="note">Access follows "Here", which the Marketplace webhook changes. A mark closes nothing: look the '
           "subscription up in Partner Center. A webhook that came after the last check can also give a mark until the next "
           "sweep.</p>"]
    for e in items:
        there = (f"At Microsoft: {e['status_microsoft']}, renewal {e['renewal'] or 'not given'}. Last checked {e['last_checked']}."
                 if e["status_microsoft"] else "At Microsoft: not read yet.")
        ends = f"Ends {day_words(e['ends'])}." if e["ends"] else "No end day given."
        mark = f'<div class="warn">Look at this: {_esc(", ".join(e["marks"]))}</div>' if e["marks"] else ""
        out.append('<div class="tile" style="margin:0 0 8px;overflow-wrap:anywhere">' + mark + "".join(
            f"<div>{_esc(x)}</div>" for x in (e["tenant"] + (" (test)" if e["test"] else ""), f"Subscription {e['subscription']}",
                                               f"Here: {e['status_here'] or 'not given'}. {there} {ends}")) + "</div>")
    return "".join(out) + ("" if items else '<p class="note">None.</p>')


def section_html(items: list[dict], key: str = "") -> str:
    """The section of /admin/customers. With `key` (activity.publish_key) each row has a button that opens its draft."""
    from .usage_metrics import _esc
    out = [f"<h2>Renewal off ({len(items)})</h2>",
           '<p class="note">Active subscriptions that end because renewal is off, as Microsoft answered in the latest '
           "sweep (every 6 hours). You get one notice per term: at once when renewal had been on, otherwise "
           f"{NOTICE_LONG} days before the end ({NOTICE_SHORT} for a term of two months or less and for a free trial). The app sends nothing to the customer.</p>"]
    if not items:
        return "".join(out) + '<p class="note">None.</p>'
    for e in items:
        button = (f'<form method="post" action="{PATH}"><input type="hidden" name="publish_key" value="{_esc(key)}">'
                  f'<input type="hidden" name="tenant" value="{_esc(e["tenant"])}">'
                  f'<input type="hidden" name="subscription" value="{_esc(e["subscription"])}">'
                  '<button type="submit">Draft mail</button></form>') if key else ""
        lines = (e["tenant"] + (" (test)" if e["test"] else ""),
                 f"{e['days_left']} days left. Kind: {e['kind']}. Plan: {e['plan'] or 'not given'}.",
                 f"Last use: {e['last_use'] or 'none recorded'}. How far: {e['how_far']}.",
                 f"{note(e['seen_on'])} Notice: {e['notice']}.")
        out.append('<div class="tile" style="margin:0 0 8px;overflow-wrap:anywhere">'
                   f"<strong>Renewal off, ends {day_words(e['ends'])}</strong>" + "".join(f"<div>{_esc(x)}</div>" for x in lines)
                   + button + "</div>")
    return "".join(out)


# ------------------------------------------------------------------ the draft mail -------------------------------------

_SV = ("januari", "februari", "mars", "april", "maj", "juni", "juli", "augusti", "september", "oktober", "november", "december")
_EN = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")


def day_words(day: str, lang: str = "en") -> str:
    y, m, d = (int(x) for x in day.split("-"))
    return f"{d} {(_SV if lang == 'sv' else _EN)[m - 1]} {y}"


def draft(end: str, trial: bool, lang: str = "en", turned_off: bool = False) -> dict:
    """The mail for a person to copy, fill in and send: {subject, body}. The end day, trial or subscription and whether
    renewal was seen on before are all it takes from the row; the names are blanks."""
    day = day_words(end, lang)
    if lang == "sv":
        what = "provperiod av Krusgraph" if trial else "prenumeration på Krusgraph"
        return {"subject": f"Er {what} upphör den {day}", "body": (
            f"Hej [namn],\n\nFörnyelsen {'har stängts av' if turned_off else 'är av'} för er {what}, så den upphör den {day}.\n\n"
            "Var det något ni saknade, eller något som inte fungerade som ni hade tänkt er? Svara gärna med ett par rader.\n\n"
            "Vill ni ha hjälp med något i Krusgraph, svara på det här mejlet och skriv vad det gäller.\n\n"
            "Vill ni inte ha fler mejl från mig om det här, svara nej tack, så skriver jag inte igen.\n\n"
            "Vänliga hälsningar\n[ditt namn]\n")}
    what = "Krusgraph free trial" if trial else "Krusgraph subscription"
    return {"subject": f"Your {what} ends on {day}", "body": (
        f"Hello [name],\n\nRenewal {'was turned' if turned_off else 'is'} off for your {what}, so it ends on {day}.\n\n"
        "Was something missing, or did something not work the way you expected? A line or two in reply is welcome.\n\n"
        "If you would like help with anything in Krusgraph, reply to this mail and say what it is about.\n\n"
        "If you do not want more mail from me about this, reply no thanks and I will not write again.\n\n"
        "Kind regards,\n[your name]\n")}


PAGE_STYLE = (".guide-copy{margin:0 0 14px}.guide-copy input,.guide-copy textarea{display:block;width:100%;"
              "box-sizing:border-box;font:inherit;padding:8px;margin:4px 0}.guide-copied{margin-left:8px}"
              ".facts td{white-space:normal;overflow-wrap:anywhere}")


def _field(fid: str, label: str, value: str, lang: str, rows: int = 0) -> str:
    e = html.escape
    box = (f'<textarea id="{fid}" rows="{rows}" lang="{lang}" readonly>\n{e(value)}</textarea>' if rows else
           f'<input id="{fid}" type="text" lang="{lang}" readonly value="{e(value)}">')
    return (f'<div class="guide-copy"><label for="{fid}">{label}</label>{box}'
            f'<button type="button" data-copy="{fid}" hidden>Copy {label.lower()}</button>'
            '<span class="guide-copied" role="status" aria-live="polite"></span></div>')


def draft_html(e: dict, key: str) -> str:
    """The page with one subscription's facts, for the founder, and the draft in English and Swedish."""
    from .usage_metrics import _esc, _page
    facts = (("Tenant id", e["tenant"] + (" (test)" if e["test"] else "")), ("Subscription id", e["subscription"]),
             ("Renewal", f"Renewal off, ends {day_words(e['ends'])}"), ("Days left", e["days_left"]), ("Kind", e["kind"]),
             ("Plan", e["plan"] or "not given"), ("First seen off", e["seen"] or "not recorded"),
             ("Notice", e["notice"]),
             ("Last use", e["last_use"] or "none recorded"), ("How far", e["how_far"]))
    parts = ["<h1>Draft mail: renewal off</h1>",
             '<table class="facts">' + "".join(f"<tr><th>{k}</th><td>{_esc(v)}</td></tr>" for k, v in facts) + "</table>",
             f'<p class="note">{_esc(note(e["seen_on"]))} These facts are for you and are not in the draft. The app does not know who to '
             "write to and sends nothing: fill in the names, choose the address and send it yourself.</p>"]
    for lang, title in (("en", "English"), ("sv", "Swedish")):
        d = draft(e["ends"], e["kind"] == "free trial", lang, bool(e["seen_on"]))
        parts += [f"<h2>{title}</h2>", _field(f"subject-{lang}", "Subject", d["subject"], lang),
                  _field(f"body-{lang}", "Mail", d["body"], lang, rows=20)]
    parts.append('<form method="post" action="/admin/customers">'
                 f'<input type="hidden" name="publish_key" value="{_esc(key)}"><button type="submit">Back to the list</button></form>'
                 '<script src="/static/guide.js" defer></script>')
    return _page("Krusgraph draft mail", "".join(parts), PAGE_STYLE)


def find(store, tid: str, sid: str, now: float) -> dict | None:
    """The list's entry for one subscription, from the tenant's own rows."""
    from . import activity, billing, marketplace
    tid, sid = tid.strip().lower(), sid.strip().lower()
    if not (marketplace.GUID.match(tid) and marketplace.GUID.match(sid)):
        return None
    row, trial = store.get(marketplace.PARTITION, tid)[0], store.get(billing.PARTITION, tid)[0]
    found = entries({tid: row} if row else {}, {tid: trial} if trial else {}, activity.day_of(now))
    return next((e for e in found if e["subscription"] == sid), None)


async def page(request):
    """POST /admin/customers/renewal with `tenant` and `subscription`: the draft. Who may read it is as on
    /admin/customers: the metrics token as a bearer token, or the list's publish_key; 404 without the token setting, 403
    without either."""
    import hmac
    from urllib.parse import parse_qs
    from starlette.concurrency import run_in_threadpool
    from starlette.responses import HTMLResponse, PlainTextResponse
    from . import activity, marketplace, usage_metrics
    nostore = {"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"}
    expected = os.environ.get("KRUSGRAPH_METRICS_TOKEN", "").strip()
    if len(expected) < 32 or not enabled():
        return PlainTextResponse("not found", status_code=404)
    body = await request.body()
    form = parse_qs(body[:4096].decode("utf-8", "replace")) if len(body) <= 4096 else {}
    field = lambda name: (form.get(name) or [""])[0].strip()  # noqa: E731
    bearer = re.match(r"(?i)bearer\s+(.+)", request.headers.get("authorization", ""))
    if not ((bearer and hmac.compare_digest(bearer[1].strip().encode(), expected.encode()))
            or activity.publish_key_ok(expected, field("publish_key"))):
        return PlainTextResponse("forbidden", status_code=403, headers=nostore)
    now = time.time()
    try:
        entry = await run_in_threadpool(lambda: find(marketplace.store().store, field("tenant"), field("subscription"), now))
    except Exception as e:  # noqa: BLE001 — by the error's type only
        return PlainTextResponse(f"the table could not be read ({type(e).__name__})", status_code=503, headers=nostore)
    if entry is None:
        return PlainTextResponse("renewal is not stored as off for that subscription", status_code=404, headers=nostore)
    return HTMLResponse(draft_html(entry, activity.publish_key(expected, activity.day_of(now))), headers={
        **nostore, "Content-Security-Policy": usage_metrics.PAGE_CSP + "; script-src 'self'", "Referrer-Policy": "no-referrer",
        "X-Frame-Options": "DENY"})


def routes() -> list:
    """The draft's address, only while the switch is on when the app is built."""
    from starlette.routing import Route
    return [Route(PATH, page, methods=["POST"])] if enabled() else []
