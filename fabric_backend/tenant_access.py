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

Nothing is written here, and nothing is sent to anyone. The log line of a failure names the error's type, never the
tenant id.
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
