"""AU1 (9 December 2026): an organisation that has bought Krusgraph in Microsoft Marketplace is answered by the engine
without waiting for the operator to add its tenant id to the static allow-list.

Before AU1 the engine answered only the tenants on an operator list once that list was set: ENTRA_ALLOWED_TENANTS for
the hosted MCP server, KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS (`workload_allowed_tenants` in deploy/krusgraph.json) for the
Fabric workload's backend. Every other tenant got `kind: tenant_not_allowed`. Since AU1, when the list is set and the
Marketplace feature is on (KRUSGRAPH_MARKETPLACE=1), a tenant outside the list is also answered while it has an active
Marketplace subscription row (marketplace.py, PartitionKey "marketplace", the rows written from Microsoft's resolve and
webhook calls). entra.Validator asks `subscribed` only for a tenant that is not on the static list and only after the
token's signature, audience and issuer have been checked.

Active means what the entitlement gate treats as active, marketplace.ACTIVE: status Subscribed, which includes
Microsoft Marketplace's free trial. Suspended (Microsoft suspends a subscription whose payment failed), the
PendingFulfillmentStart of a purchase not yet activated, and Unsubscribed are not answered, the same as the paid
features (entitlements.check) are refused for them.

Cache: marketplace.Subscriptions keeps each tenant's row (or its absence) for SUBSCRIPTION_TTL (60) seconds per
replica, so a new purchase is answered at most a minute after its row is written (at once on the replica that wrote
it), an Unsubscribe or Suspend stops it within the same minute, and the store is read at most once a minute per tenant.

Failure: a store that cannot be read answers "not subscribed" (fail closed) for the tenants outside the static list,
and is not asked again for that tenant for ERROR_TTL seconds. Tenants on the static list never reach this module, so a
store outage cannot lock them out. With KRUSGRAPH_MARKETPLACE off, nothing here reads anything: the behaviour is
exactly as before AU1.

AU1's part writes nothing, and nothing is sent to anyone. The log line of a failure names the error's type, never the
tenant id. TENANT1 (below) adds access from the table, the block list and the writes of the admin page and the
automatic trial, each behind its own switch, off by default.
"""
from __future__ import annotations

import logging
import threading
import time

ERROR_TTL = 30                 # seconds a replica answers "not subscribed" without asking a store that just failed
MAX_REMEMBERED = 10000         # failed tenants a replica remembers; the memory is cleared when it is full

log = logging.getLogger("krusgraph.tenant_access")
_failed: dict[str, float] = {}
_lock = threading.Lock()


def subscribed(tid: str | None, clock=time.monotonic) -> bool:
    """True when the Marketplace feature is on and the tenant has an active (Subscribed) Marketplace subscription.
    False when the feature is off, for anything that is not a tenant id, and whenever the store cannot be read."""
    from . import marketplace
    from .invoice_entitlements import allows as _invoiced
    if _invoiced(tid):                       # INV1: an active invoiced row admits the tenant as a subscription does
        return True
    if not marketplace.enabled():
        return False
    tid = str(tid or "").strip().lower()
    if not marketplace.GUID.match(tid):
        return False
    now = clock()
    with _lock:
        until = _failed.get(tid)
        if until is not None and now < until:
            return False
    try:
        return bool(marketplace.store().active(tid))
    except Exception as e:  # noqa: BLE001 — every failure closes access for this tenant; the static list is not affected
        log.warning("subscribed tenant lookup failed (%s); answered as not subscribed", type(e).__name__)
        with _lock:
            if len(_failed) >= MAX_REMEMBERED:
                _failed.clear()
            _failed[tid] = now + ERROR_TTL
        return False


def forget_failures() -> None:
    """Tests: start without remembered failures."""
    with _lock:
        _failed.clear()


def workload_answered(tid: str | None) -> bool:
    """The workload's tenant check for a tenant outside KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS (workload_api.routes passes
    this to entra.Validator): an active Marketplace subscription (AU1, above), or SU2's auto-allow, an organisation that
    signed up on the website while KRUSGRAPH_SIGNUP_AUTO_ALLOW=1 (onboarding.signup_allowed: cached, closed when the
    store fails). The hosted MCP server's own list (ENTRA_ALLOWED_TENANTS) is not widened by the auto-allow."""
    if subscribed(tid):
        return True
    from . import onboarding
    return onboarding.signup_allowed(tid)
# ------------------------------------------------------------------ TENANT1: access from the table --------------------
"""TENANT1 (17 December 2026): the Fabric workload's access decided per tenant from the table, not only from the
operator's static list, so a new organisation does not wait for someone to edit KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS.

Every switch below is off by default; with all of them off the engine answers exactly as before (tests lock that).

  KRUSGRAPH_TENANT_ACCESS=table     the workload's tenants (entra.WorkloadConfig only; the MCP server and /app are not
                                    affected) are admitted when the static list names them, OR the tenant has an active
                                    Marketplace subscription row, OR a trial row whose trial_ends is still ahead; a
                                    tenant an administrator revoked (PartitionKey "access", revoked true) is refused
                                    whatever its trial or subscription says. With the switch on, an empty static list
                                    no longer means "every consenting tenant": the table decides for everyone not on it.
  KRUSGRAPH_TENANT_AUTO_TRIAL=1     with the table on: a tenant with no trial row (and not revoked) that signs in to
                                    the workload gets one at once. A valid token for the workload app means the
                                    tenant's administrator has consented, so this is "the first opening after admin
                                    consent". A tenant whose trial ended does not get a second one.
  KRUSGRAPH_TENANT_TRIAL_DAYS       the length of that trial and the default of the admin page's form; default
                                    billing.TRIAL_DAYS (the length the trial of round n213 already has), 1 to 366.
  KRUSGRAPH_BLOCKED_TENANTS         the emergency block: tenant ids, separated by commas. A tenant on it is refused by
                                    every validator (the workload, the MCP server, /app), before the static list, the
                                    table, a trial or a subscription is looked at. Read on every request; it needs no
                                    store, so it works while the table cannot be read.

Why a block list and not "remove it from the static list": with the table on, the static list only adds tenants, so
removing a tenant from it does not stop one that has a trial or a subscription. One list that always wins is the
simplest rule to state. It is a setting, changed with the App setting workflow (docs/AUTO-DEPLOY.md), so it takes a
new revision; the admin page's "Revoke" is the change without a restart.

The rows live in the store the trials and the Marketplace subscriptions already use (marketplace.store(), the table in
KRUSGRAPH_ENTITLEMENTS_TABLE): the trial row is billing's own (PartitionKey "trial"), so the trial billing.decide
reads and the trial that admits a tenant are one and the same; "access" holds a revocation; "access-audit" one row per
change (who, what, when). A decision is cached per replica for DECISION_TTL seconds; a change made on the admin page
clears it on the replica that made it, so the other replicas follow within a minute. A store that cannot be read
refuses tenants outside the static list (fail closed) and never touches those on it. Log lines name no tenant id.
"""

TABLE_ENV = "KRUSGRAPH_TENANT_ACCESS"
AUTO_TRIAL_ENV = "KRUSGRAPH_TENANT_AUTO_TRIAL"
TRIAL_DAYS_ENV = "KRUSGRAPH_TENANT_TRIAL_DAYS"
BLOCK_ENV = "KRUSGRAPH_BLOCKED_TENANTS"
WORKLOAD_LIST_ENV = "KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS"
TRIAL_PARTITION = "trial"                 # billing.PARTITION: the same rows
ACCESS_PARTITION = "access"
AUDIT_PARTITION = "access-audit"
DECISION_TTL = 60
MAX_TRIAL_DAYS = 366
DAY = 86400
REASONS = ("blocked", "revoked", "trial_ended", "no_access", "unavailable")
_ON = {"1", "true", "yes", "on"}

_decisions: dict[str, tuple[dict, float]] = {}
_store_override = None


def table_on() -> bool:
    import os
    return os.environ.get(TABLE_ENV, "").strip().lower() == "table"


def auto_trial_on() -> bool:
    import os
    return table_on() and os.environ.get(AUTO_TRIAL_ENV, "").strip().lower() in _ON


def trial_days() -> int:
    import os
    from .billing import TRIAL_DAYS
    try:
        n = int(os.environ.get(TRIAL_DAYS_ENV, "").strip() or TRIAL_DAYS)
    except ValueError:
        n = TRIAL_DAYS
    return max(1, min(MAX_TRIAL_DAYS, n))


def _ids(raw: str) -> frozenset[str]:
    import re
    from .marketplace import GUID
    return frozenset(t.lower() for t in re.split(r"[\s,;]+", raw or "") if t and GUID.match(t))


def blocked_tenants() -> frozenset[str]:
    import os
    return _ids(os.environ.get(BLOCK_ENV, ""))


def blocked(tid: str | None) -> bool:
    return bool(tid) and str(tid).strip().lower() in blocked_tenants()


def listed_tenants() -> frozenset[str]:
    """The workload's static list, as the setting holds it now (the validator keeps the list it started with)."""
    import os
    return _ids(os.environ.get(WORKLOAD_LIST_ENV, ""))


def use_store(store) -> None:
    """Tests: the raw store (get, put, query) to use instead of marketplace.store().store; None to go back."""
    global _store_override
    _store_override = store
    forget()


def raw_store():
    if _store_override is not None:
        return _store_override
    from . import marketplace
    return marketplace.store().store


def forget(tid: str | None = None) -> None:
    """Drop this replica's cached decision for one tenant (after a change), or for all."""
    with _lock:
        if tid is None:
            _decisions.clear()
            _failed.clear()
        else:
            _decisions.pop(str(tid).lower(), None)
            _failed.pop(str(tid).lower(), None)
    try:
        from . import billing
        t = billing._trials
        if t is not None:
            with t._lock:
                if tid is None:
                    t._cache.clear()
                else:
                    t._cache.pop(str(tid).lower(), None)
    except Exception:  # noqa: BLE001 — the billing cache expires by itself within a minute
        pass


def _iso(t: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def _parse(iso: str) -> float | None:
    import calendar
    try:
        return float(calendar.timegm(time.strptime(str(iso), "%Y-%m-%dT%H:%M:%SZ")))
    except (ValueError, TypeError):
        return None


def _clean(row: dict | None) -> dict | None:
    return None if row is None else {k: v for k, v in row.items() if not str(k).startswith("_")}


def _status(store, tid: str, now: float) -> dict:
    """What the rows say for one tenant, without writing anything."""
    from .marketplace import ACTIVE, PARTITION as MP
    acc = _clean(store.get(ACCESS_PARTITION, tid)[0])
    sub = _clean(store.get(MP, tid)[0])
    trial = _clean(store.get(TRIAL_PARTITION, tid)[0])
    ends = (trial or {}).get("trial_ends", "")
    end_t = _parse(ends) if ends else None
    from .invoice_entitlements import active_row
    inv = active_row(tid, store, now)        # INV1: None unless KRUSGRAPH_INVOICES=1 and the row is active
    return {"invoiced": inv is not None, "invoice_ends": (inv or {}).get("end", ""),
            "revoked": bool((acc or {}).get("revoked")), "subscription": (sub or {}).get("status", ""),
            "subscribed": bool(sub and sub.get("status") in ACTIVE), "trial_ends": ends,
            "trial_running": end_t is not None and now < end_t, "has_trial": trial is not None}


def _decide(store, tid: str, now: float) -> dict:
    st = _status(store, tid, now)
    if st["revoked"]:
        return {"allowed": False, "reason": "revoked"}
    if st["subscribed"]:
        return {"allowed": True, "via": "subscription"}
    if st["invoiced"]:
        return {"allowed": True, "via": "invoice"}
    if st["trial_running"]:
        return {"allowed": True, "via": "trial", "trial_ends": st["trial_ends"]}
    if not st["has_trial"] and auto_trial_on():
        days = trial_days()
        before, after = grant_trial(store, tid, days, now, product="workload", only_new=True)
        if before is None:
            audit(store, {"name": "auto: first opening after admin consent", "ref": "auto"}, "auto_trial", tid,
                  {"days": days, "trial_ends": after}, now, outcome="done")
            log.info("tenant trial started automatically (%s days)", days)
        return {"allowed": True, "via": "auto_trial" if before is None else "trial", "trial_ends": after}
    if st["trial_ends"]:
        return {"allowed": False, "reason": "trial_ended", "trial_ends": st["trial_ends"]}
    return {"allowed": False, "reason": "no_access"}


def admit(tid: str | None, listed=frozenset(), clock=time.time) -> dict:
    """TENANT1: the workload's decision with KRUSGRAPH_TENANT_ACCESS=table. {allowed, via | reason, trial_ends?}.
    `listed` is the validator's static list. The block list is checked by the caller (entra.Validator) first."""
    tid = str(tid or "").strip().lower()
    if blocked(tid):
        return {"allowed": False, "reason": "blocked"}
    if tid in listed:
        return {"allowed": True, "via": "setting"}
    from .marketplace import GUID
    if not GUID.match(tid):
        return {"allowed": False, "reason": "no_access"}
    now = clock()
    with _lock:
        hit = _decisions.get(tid)
        if hit is not None and now < hit[1]:
            return dict(hit[0])
        until = _failed.get(tid)
        if until is not None and time.monotonic() < until:
            return {"allowed": False, "reason": "unavailable"}
    try:
        got = _decide(raw_store(), tid, now)
    except Exception as e:  # noqa: BLE001 — closed for this tenant; the static list is not affected
        log.warning("tenant access lookup failed (%s); answered as not allowed", type(e).__name__)
        with _lock:
            if len(_failed) >= MAX_REMEMBERED:
                _failed.clear()
            _failed[tid] = time.monotonic() + ERROR_TTL
        return {"allowed": False, "reason": "unavailable"}
    with _lock:
        if len(_decisions) >= MAX_REMEMBERED:
            _decisions.clear()
        _decisions[tid] = (dict(got), now + DECISION_TTL)
    return got


# ------------------------------------------------------------------ the changes (admin page and auto trial) -----------

def grant_trial(store, tid: str, days: int, now: float, product: str = "admin",
                only_new: bool = False) -> tuple[str | None, str]:
    """Start a trial, or extend one: trial_ends = the later of now and the current end, plus `days`. The row keeps
    billing's shape (first_seen, trial_ends, first_product, users, notice_sent, cap_warned), so billing.decide reads it
    as its own. Returns (trial_ends before or None when there was no row, trial_ends after). With only_new, an existing
    row is left as it is (another replica was first)."""
    tid = tid.lower()
    days = max(1, min(MAX_TRIAL_DAYS, int(days)))
    for _ in range(5):
        row, etag = store.get(TRIAL_PARTITION, tid)
        row = _clean(row)
        if row is not None and only_new:
            return row.get("trial_ends", ""), row.get("trial_ends", "")
        if row is None:
            ends = _iso(now + days * DAY)
            new = {"PartitionKey": TRIAL_PARTITION, "RowKey": tid, "first_seen": _iso(now), "trial_ends": ends,
                   "first_product": product, "users": "{}", "notice_sent": "", "cap_warned": ""}
        else:
            before = _parse(row.get("trial_ends", "")) or now
            ends = _iso(max(now, before) + days * DAY)
            new = {**row, "trial_ends": ends}
        if store.put(new, etag if row is not None else ""):
            forget(tid)
            return (row.get("trial_ends", "") if row is not None else None), ends
    raise RuntimeError("the trial row kept changing while it was written")


def set_revoked(store, tid: str, revoked: bool, now: float) -> bool:
    """Revoke (or restore) a tenant's access from the table. Returns whether it was revoked before."""
    tid = tid.lower()
    for _ in range(5):
        row, etag = store.get(ACCESS_PARTITION, tid)
        row = _clean(row)
        was = bool((row or {}).get("revoked"))
        new = {**(row or {}), "PartitionKey": ACCESS_PARTITION, "RowKey": tid, "revoked": bool(revoked),
               "changed_at": _iso(now)}
        if store.put(new, etag if row is not None else ""):
            forget(tid)
            return was
    raise RuntimeError("the access row kept changing while it was written")


def audit(store, actor: dict, action: str, tid: str, detail: dict, now: float, outcome: str = "requested") -> dict:
    """One audit row: who (the admin's name as Entra gives it, and a digest), what, for which tenant, when. The row key
    sorts the newest first. Returned so the caller can write its outcome on the same row (update_audit)."""
    import json
    import secrets
    rk = f"{10 ** 13 - int(now * 1000):013d}-{secrets.token_hex(4)}"
    row = {"PartitionKey": AUDIT_PARTITION, "RowKey": rk, "at": _iso(now), "actor": str(actor.get("name") or "")[:120],
           "actor_ref": str(actor.get("ref") or "")[:40], "action": action, "tenant": tid.lower(),
           "detail": json.dumps(detail, sort_keys=True)[:1000], "outcome": outcome}
    if not store.put(row, ""):
        raise RuntimeError("the audit row could not be written")
    return row


def update_audit(store, row: dict, outcome: str) -> None:
    for _ in range(3):
        cur, etag = store.get(AUDIT_PARTITION, row["RowKey"])
        if store.put({**(_clean(cur) or row), "outcome": outcome}, etag if cur is not None else ""):
            return


def tenants(store, now: float | None = None) -> list[dict]:
    """Every tenant the admin page shows: those on the static list or the block list and those with a trial,
    subscription or access row. What each one gets now, by the same rule as admit (without starting a trial)."""
    from .marketplace import PARTITION as MP
    now = time.time() if now is None else now
    listed, blocked_ = listed_tenants(), blocked_tenants()
    ids = set(listed) | set(blocked_)
    for pk in (TRIAL_PARTITION, MP, ACCESS_PARTITION):
        ids |= {str(r.get("RowKey") or "").lower() for r in store.query(pk) if r.get("RowKey")}
    out = []
    for tid in sorted(ids):
        st = _status(store, tid, now)
        if tid in blocked_:
            now_ok, why = False, "blocked by setting"
        elif tid in listed:
            now_ok, why = True, "on the setting list"
        elif st["revoked"]:
            now_ok, why = False, "revoked"
        elif st["subscribed"]:
            now_ok, why = True, "subscription"
        elif st["invoiced"]:
            now_ok, why = True, "invoice"
        elif st["trial_running"]:
            now_ok, why = True, "trial"
        elif st["trial_ends"]:
            now_ok, why = False, "trial ended"
        else:
            now_ok, why = False, "no access"
        out.append({"tenant": tid, "access": now_ok, "why": why, "listed": tid in listed, "blocked": tid in blocked_,
                    "revoked": st["revoked"], "trial_ends": st["trial_ends"], "subscription": st["subscription"]})
    return out


def recent_audit(store, limit: int = 50) -> list[dict]:
    rows = store.query(AUDIT_PARTITION, limit)
    return [{k: r.get(k, "") for k in ("at", "actor", "action", "tenant", "detail", "outcome")} for r in rows[:limit]]


# ------------------------------------------------------------------ the words ------------------------------------------

def _offer() -> str:
    from . import marketplace
    if not marketplace.enabled():
        return ""
    url = marketplace.offer_url()
    return url if url.startswith("https://") else ""


def steps(pilot_page: str) -> list[str]:
    """The three stages, in plain words, as the refusal and /pilot/fabric say them (only with the table on)."""
    if auto_trial_on():
        access = (f"Trial: once Krusgraph is published to your tenant and consent is granted, the first time someone in "
                  f"your organisation opens a Krusgraph item, a {trial_days()}-day trial starts for the whole organisation.")
    else:
        access = ("Trial or access: your administrator asks at krusgraph.com with your tenant id, and we turn on a "
                  "trial or access for your organisation and reply when it is done.")
    offer = _offer()
    buy = ("Purchase: to keep using Krusgraph after the trial, an administrator or purchaser in your organisation "
           "subscribes once for everyone through Microsoft Marketplace" + (f" ({offer})" if offer else "")
           + ". Microsoft bills. Access stays on while the subscription is active.")
    return [f"Admin consent: an administrator of your organisation grants admin consent for the Krusgraph workload "
            f"app once. The address and what it allows are on {pilot_page}.", access, buy]


def refusal(tenant: str, reason: str, trial_ends: str, pilot_page: str) -> dict:
    """The editor's answer for a tenant the table does not admit (KRUSGRAPH_TENANT_ACCESS=table)."""
    reason = reason if reason in REASONS else "no_access"
    ends = ""
    if trial_ends and _parse(trial_ends) is not None:
        t = time.gmtime(_parse(trial_ends))
        ends = f"{t.tm_mday} {time.strftime('%B %Y', t)}"
    offer = _offer()
    where = f" ({offer})" if offer else ""
    error, nxt = {
        "no_access": ("Krusgraph is not turned on for your organisation yet.",
                      "What to do next: your administrator checks that admin consent is granted (step 1), then asks at "
                      f"krusgraph.com for a trial or access, with your tenant id, {tenant}."),
        "trial_ended": ("Your organisation's Krusgraph trial has ended.",
                        f"The trial ended on {ends or 'an earlier date'}. What to do next: an administrator or purchaser "
                        f"subscribes through Microsoft Marketplace{where}; access comes back once the subscription is "
                        "active. Items Krusgraph already made stay in your Fabric workspace."),
        "revoked": ("Krusgraph is turned off for your organisation.",
                    f"What to do next: your administrator asks at krusgraph.com, with your tenant id, {tenant}."),
        "blocked": ("Krusgraph is turned off for your organisation.",
                    f"What to do next: your administrator asks at krusgraph.com, with your tenant id, {tenant}."),
        "unavailable": ("Krusgraph could not check your organisation's access just now.",
                        "What to do next: try again in a minute. If it repeats, write to us at krusgraph.com."),
    }[reason]
    stages = steps(pilot_page)
    hint = ("Access for an organisation has three steps: " + " ".join(f"{i}. {s}" for i, s in enumerate(stages, 1))
            + f" {nxt} Nothing was read or changed.")
    out = {"error": error, "hint": hint, "kind": "tenant_not_allowed", "reason": reason, "tenant": tenant,
           "steps": stages, "pilot_page": pilot_page}
    if reason == "trial_ended" and trial_ends:
        out["trial_ends"] = trial_ends
    if offer:
        out["upgrade_url"] = offer
    return out


def pilot_html() -> str:
    """/pilot/fabric's "How your organisation gets access" (the {{ACCESS_STEPS}} placeholder): empty with the table off,
    so the page is as before."""
    if not table_on():
        return ""
    import html as _html
    stages = steps("this page (step 3 below)")
    items = "\n".join(f"      <li>{_html.escape(s)}</li>" for s in stages)
    return f"""
  <section id="access" aria-labelledby="access-h">
    <h2 id="access-h" class="h3">How your organisation gets access</h2>
    <p>Access is decided per organisation (your Microsoft Entra tenant), in this order:</p>
    <ol class="access-steps">
{items}
    </ol>
    <p>What to do next: if the editor says “{{{{PRODUCT}}}} is not turned on for your organisation yet.”, check that admin
      consent is granted, then ask at <a href="mailto:{{{{CONTACT}}}}?subject=Krusgraph%20for%20Fabric">{{{{CONTACT}}}}</a> with
      your tenant id. If it says the trial has ended, subscribe through Microsoft Marketplace. For anything else, write
      to us with the text the editor showed.</p>
  </section>"""
