"""Round APBUY1 (22 December 2026): a trial for a whole organisation, started from /app's Create step, without
Microsoft Marketplace. Behind KRUSGRAPH_APP_TRIAL_NO_MARKETPLACE, off unless set to on/1/true/yes; with the switch off
nothing here writes or grants anything (tests/test_apbuy1_app_trial.py locks that). The founder switches it on.

Who can start it: anyone signed in to /app with a Microsoft Entra work account, for their own organisation (the tenant
id of the session's validated Entra token, never a value the page sends), after a confirm dialog. Refused: a personal
Microsoft account (its tid is the consumer tenant), a tenant id that is not a GUID, a tenant on
KRUSGRAPH_BLOCKED_TENANTS (tenant_access.blocked), a tenant whose access was revoked on the admin page, a tenant with an
active Marketplace subscription (no trial on top of a subscription), and a tenant that has had a trial row before
(one trial per organisation, whichever product started it). The request goes through /app/api/build, so the page's
session, origin and rate limits apply to it (and the per-tenant limits of /app, where they exist).

Where it is kept: the entitlement store (marketplace.store(), KRUSGRAPH_ENTITLEMENTS_TABLE), as the trial row billing.py
and tenant_access.py already share (PartitionKey "trial", RowKey the tenant id, billing's shape), written with
tenant_access.grant_trial(only_new=True), so two replicas that start it at once write one row. first_product is "app".
An audit row (tenant_access.audit, PartitionKey "access-audit") says it was started from /app; it names no person (the
person's digest only).

The same rule everywhere: entitlements.check (the MCP creating tools and the Fabric workload's Create with
KRUSGRAPH_ENTITLEMENTS=1) treats a running trial row as every paid feature while this switch is on (allows()); with
KRUSGRAPH_TRIAL=1, billing.decide reads the same row as its own trial. /app asks allows() before its write decision when
billing.py is off. A "yes" is cached per replica for CACHE_TTL seconds; a "no" is read again on the next paid call, so a
trial started on one replica counts at once on the others.

The length is a setting: KRUSGRAPH_APP_TRIAL_DAYS, default DEFAULT_DAYS (billing.TRIAL_DAYS, the length the existing
trial code documents), 1 to 366. Nothing here is a decided price or term. NEAR_END_DAYS before the end, and after it,
/app shows the step to buy in Microsoft Marketplace (app_subscribe.step) with the note for whoever can buy.
"""
from __future__ import annotations

import logging
import os
import threading
import time

from .billing import NOTICE_DAYS, TRIAL_DAYS

SWITCH = "KRUSGRAPH_APP_TRIAL_NO_MARKETPLACE"
DAYS_ENV = "KRUSGRAPH_APP_TRIAL_DAYS"
DEFAULT_DAYS = TRIAL_DAYS
NEAR_END_DAYS = NOTICE_DAYS
MAX_DAYS = 366
CACHE_TTL = 60
PRODUCT = "app"
DAY = 86400
_ON = {"1", "true", "yes", "on"}

log = logging.getLogger("krusgraph.app_trial")
_yes: dict[str, tuple[float, float]] = {}          # tid -> (trial end, cached until)
_lock = threading.Lock()


def on() -> bool:
    return os.environ.get(SWITCH, "").strip().lower() in _ON


def days() -> int:
    try:
        n = int(os.environ.get(DAYS_ENV, "").strip() or DEFAULT_DAYS)
    except ValueError:
        n = DEFAULT_DAYS
    return max(1, min(MAX_DAYS, n))


def _tid(tid: str | None) -> str:
    return str(tid or "").strip().lower()


def _work_tenant(tid: str) -> bool:
    from .marketplace import GUID, MSA_TENANT
    return bool(GUID.match(tid)) and tid != MSA_TENANT


def forget(tid: str | None) -> None:
    with _lock:
        _yes.pop(_tid(tid), None)


def status(tid: str | None, now: float | None = None) -> dict:
    """What the rows say for one tenant (tenant_access._status: revoked, subscribed, trial_ends, trial_running,
    has_trial), plus days_left. Reads only."""
    from . import tenant_access as TA
    now = time.time() if now is None else now
    st = TA._status(TA.raw_store(), _tid(tid), now)
    end = TA._parse(st["trial_ends"]) if st["trial_ends"] else None
    st["days_left"] = max(0, -(-int(end - now) // DAY)) if end else 0
    return st


def allows(tid: str | None, now: float | None = None) -> bool:
    """True while the switch is on and this organisation's trial row is running (and it is not blocked or revoked).
    Every error answers False: a store outage never hands out a paid feature."""
    tid = _tid(tid)
    if not on() or not _work_tenant(tid):
        return False
    from . import tenant_access as TA
    if TA.blocked(tid):
        return False
    now = time.time() if now is None else now
    with _lock:
        hit = _yes.get(tid)
        if hit and now < hit[1] and now < hit[0]:
            return True
    try:
        st = status(tid, now)
    except Exception as e:  # noqa: BLE001 — closed
        log.warning("app trial: the store could not be read (%s)", type(e).__name__)
        return False
    if st["revoked"] or not st["trial_running"]:
        forget(tid)
        return False
    with _lock:
        _yes[tid] = (TA._parse(st["trial_ends"]) or now, now + CACHE_TTL)
    return True


def eligible(tid: str | None) -> tuple[bool, str]:
    """(may start, why not): "off", "personal", "blocked", "revoked", "subscribed", "had_trial", "unavailable"."""
    tid = _tid(tid)
    if not on():
        return False, "off"
    if not _work_tenant(tid):
        return False, "personal"
    from . import tenant_access as TA
    if TA.blocked(tid):
        return False, "blocked"
    try:
        st = status(tid)
    except Exception:  # noqa: BLE001
        return False, "unavailable"
    if st["revoked"]:
        return False, "revoked"
    if st["subscribed"]:
        return False, "subscribed"
    if st["has_trial"]:
        return False, "had_trial"
    return True, ""


WHY = {"off": "Starting a trial from this page is not switched on on this server.",
       "personal": "A trial is for an organisation: sign in with your Microsoft work or school account.",
       "blocked": "This organisation cannot start a trial on this server.",
       "revoked": "This organisation's access was ended on this server, so a trial cannot be started here.",
       "subscribed": "Your organisation already has an active Krusgraph subscription, so no trial is needed.",
       "had_trial": "Your organisation has already had its Krusgraph trial: one trial per organisation.",
       "unavailable": "Krusgraph could not read your organisation's trial just now. Nothing was started; try again in "
                      "a minute."}


def until_words(iso: str) -> str:
    from .billing import date_words
    try:
        return date_words(iso)
    except ValueError:
        return iso


def confirm_text() -> str:
    n = days()
    return (f"This starts a {n}-day Krusgraph trial for everyone in your organisation (your Microsoft Entra tenant), "
            "not only for you. There is one trial per organisation. Nothing is bought and no payment detail is asked "
            "for. When the trial ends, reading, checks and dry runs keep working, and building needs a plan bought in "
            "Microsoft Marketplace.")


def offer_for(tid: str | None) -> dict | None:
    """The refusal step's extra button, when this organisation may start the trial now; else None."""
    ok, _ = eligible(tid)
    if not ok:
        return None
    n = days()
    return {"label": f"Start the {n}-day trial for your organisation", "days": n,
            "confirm_title": f"Start a {n}-day trial for your whole organisation?", "confirm": confirm_text(),
            "yes": "Yes, start the trial"}


def start(tid: str | None, who: str, now: float | None = None) -> dict:
    """Start the organisation's trial. {"started": True, trial_ends, days_left, words} or {"error", "kind", "reason"}."""
    tid = _tid(tid)
    ok, why = eligible(tid)
    if not ok:
        return {"error": WHY[why], "kind": "trial_refused", "reason": why}
    from . import entitlements, tenant_access as TA
    now = time.time() if now is None else now
    n = days()
    try:
        store = TA.raw_store()
        before, ends = TA.grant_trial(store, tid, n, now, product=PRODUCT, only_new=True)
    except Exception as e:  # noqa: BLE001
        log.warning("app trial: not started (%s)", type(e).__name__)
        return {"error": WHY["unavailable"], "kind": "trial_refused", "reason": "unavailable"}
    if before is not None:                              # another replica (or another person) was first
        return {"error": WHY["had_trial"], "kind": "trial_refused", "reason": "had_trial"}
    try:
        TA.audit(store, {"name": "app: trial started in /app", "ref": who[:24]}, "app_trial", tid,
                 {"days": n, "trial_ends": ends}, now, outcome="done")
    except Exception as e:  # noqa: BLE001 — the trial stands; the audit row is a record, not the gate
        log.warning("app trial: audit row not written (%s)", type(e).__name__)
    forget(tid)
    entitlements.forget(tid)
    log.info("app trial started (%s days)", n)
    return {"started": True, "trial_ends": ends, "days_left": n, "words": words(ends, n)}


def words(ends: str, left: int) -> str:
    return (f"Your organisation's trial: {left} day{'' if left == 1 else 's'} left (until {until_words(ends)}).")


def view(tid: str | None) -> dict | None:
    """/app's quiet line about the trial, while the switch is on and the organisation has a trial row."""
    if not on() or not _work_tenant(_tid(tid)):
        return None
    try:
        st = status(tid)
    except Exception:  # noqa: BLE001
        return None
    if not st["has_trial"] or st["subscribed"]:
        return None
    ends = st["trial_ends"]
    if st["trial_running"]:
        left = st["days_left"]
        return {"running": True, "days_left": left, "trial_ends": ends, "words": words(ends, left),
                "near_end": left <= NEAR_END_DAYS}
    return {"running": False, "days_left": 0, "trial_ends": ends, "near_end": True,
            "words": f"Your organisation's trial ended on {until_words(ends)}. Reading, checks and dry runs keep "
                     "working; building needs a plan."}
