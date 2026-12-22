"""Round INV1 (22 December 2026): an organisation that Krusgraph invoices directly, besides Microsoft Marketplace.

The founder's decision (22 December 2026): the publisher may invoice a customer itself, and the operator then opens
Create for that organisation from the admin page, or from a terminal. Customers on other data platforms may never buy
through Azure Marketplace, so nothing here needs Marketplace (KRUSGRAPH_MARKETPLACE) to be on.

Off unless KRUSGRAPH_INVOICES=1. With the switch off nothing here reads anything and every gate answers exactly as
before (tests/test_inv1_invoiced_entitlements.py locks that). Rows can be written while it is off; they are not read.

The row (the store the Marketplace subscriptions and the trials already use: marketplace.store(), the table in
KRUSGRAPH_ENTITLEMENTS_TABLE):

  PartitionKey  "invoice"
  RowKey        the organisation key "<kind>:<id>". Today there is one kind, "entra": the Microsoft Entra tenant id in
                lower case ("entra:<tid>"), because every sign-in the hosted service accepts is an Entra sign-in. The
                key carries its kind so that another identity can be added later without touching the rows already
                written: a Snowflake account ("snowflake:<organisation>-<account name>"), a Databricks account
                ("databricks:<account id>"). Adding one means: a validator in KINDS, and the place where that sign-in is
                checked asking `allows(<kind>, <id>)`. Until a sign-in of that kind exists, a key of that kind is
                refused (grant answers that nothing would read it).
  org_kind, org_id   the two halves of the key
  plan          "Team" or "Business" (the plan names of /pricing and offering.py)
  start, end    days, YYYY-MM-DD (UTC). Active from the start of `start` to the end of `end`, inclusive
  seats         optional: the number of users the invoice covers. Kept for the operator; nothing counts against it yet
  invoice_ref   free text the operator writes (an invoice number). At most 80 characters, no e-mail address
  country       optional: the customer's billing country, ISO 3166-1 alpha-2 (SE, DE, NO, CH, GB, ...). The founder's
                rule of 22 December 2026: invoices go only to customers within Europe (EUROPE: the EU and EEA, Switzerland
                and the United Kingdom); everyone else buys through Microsoft Marketplace. A grant with a country
                outside EUROPE is refused unless the operator passes force (--force, the page's checkbox); a grant
                without a country is written with a warning. Nothing here works out VAT or anything else from it
  ended_at      set by "end": the row no longer counts, whatever `end` says
  updated_at, updated_by   when, and the operator's Entra object id
There is no price or amount field, and no name or e-mail address of anyone.

Every change first writes an audit row (PartitionKey "invoice-audit", newest first: at, by = the operator's Entra
object id, action, org, detail, outcome), then the change, then its outcome on the same row. Nothing is changed
without its row, and nothing is sent to anyone.

The rule (best active wins, deterministic): `best()` looks at the organisation's active rows (an active Marketplace
subscription, an active invoiced row, a running trial) and orders them by plan (Business, then Team or any paid
Marketplace plan, then the trial), then by source (Marketplace, then invoice, then trial), then by the later end. Every
active paid row opens Create; the order decides only which one is named (the plan, `via`). An invoiced row answers
`state: subscribed` with `via: invoice` wherever an active Marketplace subscription answers `state: subscribed`.

Where it is read (each a small hook, each only with the switch on):
  the MCP server           server._instrumented: `decide` in place of billing.decide (KRUSGRAPH_TRIAL=1), and
                           entitlements.check (KRUSGRAPH_ENTITLEMENTS=1)
  the Fabric workload      workload_api.routes: `decide` in place of billing.decide; entitlements.check for the
                           licence; tenant_access (the workload's access from the table, and AU1's static-list bypass)
  /app                     guided_app.write_refusal: an invoiced organisation writes as one on KRUSGRAPH_APP_TENANTS
A row that cannot be read counts as no row (the call then goes to the decision it had before), so a storage outage never
hands out Create.

Cache: each organisation's row (or its absence) for CACHE_TTL seconds per replica. A change made on this replica (the
admin page) clears its entry at once; the other replicas, and a change made from a terminal, are seen within CACHE_TTL.

Addresses: the operator's admin page under /app (tenant_admin.py: KRUSGRAPH_APP_ADMINS, the person's own Entra sign-in;
everyone else gets the site's 404). From a terminal:

  python -m fabric_backend.invoice_entitlements grant  --tenant <tid> --plan Team --until 2027-12-31 --ref "<invoice no>"
  python -m fabric_backend.invoice_entitlements extend --tenant <tid> --until 2028-12-31 [--ref "<invoice no>"]
  python -m fabric_backend.invoice_entitlements end    --tenant <tid>
  python -m fabric_backend.invoice_entitlements list

The terminal reads the table URL from --table-url or KRUSGRAPH_ENTITLEMENTS_TABLE and an Entra access token for
https://storage.azure.com from KRUSGRAPH_STORAGE_TOKEN (never from an argument); the storage account refuses shared keys.
The audit row's `by` is the token's object id (oid). docs/OPERATIONS.md, "Invoiced organisations".
"""
from __future__ import annotations

import base64
import json
import os
import re
import secrets
import sys
import threading
import time

ENV = "KRUSGRAPH_INVOICES"
PARTITION = "invoice"
AUDIT_PARTITION = "invoice-audit"
PLANS = ("Team", "Business")
PLAN_RANK = {"Business": 2, "Team": 1}
SOURCE_RANK = {"marketplace": 3, "invoice": 2, "trial": 1}
ACTIONS = ("list", "grant", "extend", "end")
CACHE_TTL = 60
MAX_YEARS = 3                       # an end day further ahead is refused as a likely typo; extend later instead
MAX_SEATS = 100000
REF_MAX = 80
DAY = 86400
_ON = {"1", "true", "yes", "on"}
# The countries invoices go to (the founder's rule, 22 December 2026): the EU 27, the rest of the EEA (IS, LI, NO),
# Switzerland and the United Kingdom, as ISO 3166-1 alpha-2 codes. UK and EL are read as GB and GR.
EUROPE = frozenset({
    "AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR", "HU", "IE", "IT", "LV", "LT", "LU", "MT",
    "NL", "PL", "PT", "RO", "SK", "SI", "ES", "SE",          # the European Union
    "IS", "LI", "NO",                                          # the rest of the European Economic Area
    "CH", "GB"})                                               # Switzerland, the United Kingdom
_ALIASES = {"UK": "GB", "EL": "GR"}
_COUNTRY = re.compile(r"^[A-Z]{2}$")
_GUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
KINDS = {"entra": _GUID}            # the identities a sign-in of the hosted service carries today
LATER_KINDS = ("snowflake", "databricks")   # documented above; refused until a sign-in of that kind exists

_cache: dict[str, tuple[dict | None, float]] = {}
_lock = threading.Lock()
_seq = 0


class InvoiceError(ValueError):
    """Bad input: the message says what to change."""


def enabled() -> bool:
    return os.environ.get(ENV, "").strip().lower() in _ON


# ------------------------------------------------------------------ the key and the days ------------------------------

def org_key(org: str) -> str:
    """"entra:<tid>" from a bare tenant id or a key; InvoiceError for anything else."""
    text = str(org or "").strip().lower()
    kind, sep, ident = text.partition(":")
    if not sep:
        kind, ident = "entra", text
    if kind in LATER_KINDS:
        raise InvoiceError(f"A {kind} organisation key is reserved for later: no {kind} sign-in reaches the hosted "
                           "service yet, so nothing would read the row. Use the organisation's Entra tenant id.")
    rule = KINDS.get(kind)
    if rule is None or not rule.match(ident):
        raise InvoiceError("The organisation is not an Entra tenant id (8-4-4-4-12 hexadecimal characters).")
    return f"{kind}:{ident}"


def _day(t: float) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(t))


def _iso(t: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def _valid_day(text) -> str:
    text = str(text or "").strip()
    if not _DAY.match(text):
        raise InvoiceError("A day is written YYYY-MM-DD, for example 2027-12-31.")
    try:
        time.strptime(text, "%Y-%m-%d")
    except ValueError as e:
        raise InvoiceError(f"{text} is not a day of the calendar.") from e
    return text


def row_active(row: dict | None, now: float) -> bool:
    """Active from the start of `start` to the end of `end` (UTC days), unless the operator ended it."""
    if not row or row.get("ended_at"):
        return False
    today = _day(now)
    start, end = str(row.get("start") or ""), str(row.get("end") or "")
    return bool(_DAY.match(start) and _DAY.match(end)) and start <= today <= end


def _ref(text) -> str:
    ref = re.sub(r"[\x00-\x1f\x7f]", " ", str(text or "")).strip()
    if len(ref) > REF_MAX:
        raise InvoiceError(f"The invoice reference is at most {REF_MAX} characters.")
    if "@" in ref:
        raise InvoiceError("The invoice reference holds no e-mail address; write the invoice number only.")
    return ref


def _plan(text) -> str:
    want = str(text or "").strip().lower()
    for p in PLANS:
        if p.lower() == want:
            return p
    raise InvoiceError(f"The plan is one of: {', '.join(PLANS)}.")


def _seats(value) -> int | None:
    if value in (None, ""):
        return None
    try:
        n = int(value)
    except (TypeError, ValueError):
        n = 0
    if not 1 <= n <= MAX_SEATS:
        raise InvoiceError(f"Seats is a whole number from 1 to {MAX_SEATS}, or left out.")
    return n


def _country(value) -> str:
    code = str(value or "").strip().upper()
    if not code:
        return ""
    code = _ALIASES.get(code, code)
    if not _COUNTRY.match(code):
        raise InvoiceError("The country is a two-letter ISO 3166-1 code, for example SE, DE or GB.")
    return code


def _forced(value) -> bool:
    return value is True or str(value or "").strip().lower() in _ON


def _clean(row: dict | None) -> dict | None:
    return None if row is None else {k: v for k, v in row.items() if not str(k).startswith("_")}


# ------------------------------------------------------------------ reading (the gates) -------------------------------

def _store():
    from . import tenant_access
    return tenant_access.raw_store()


def forget(org: str | None = None) -> None:
    """Drop this replica's cached row for one organisation key (after a change), or all."""
    with _lock:
        if org is None:
            _cache.clear()
        else:
            _cache.pop(org, None)


def row(org: str, store=None, clock=None) -> dict | None:
    """The organisation's invoiced row, cached per replica for CACHE_TTL seconds. Raises when the store fails."""
    key = org_key(org)
    now = (clock or time.monotonic)()
    with _lock:
        hit = _cache.get(key)
        if hit is not None and now < hit[1]:
            return hit[0]
    got = _clean((store if store is not None else _store()).get(PARTITION, key)[0])
    with _lock:
        if len(_cache) >= 10000:
            _cache.clear()
        _cache[key] = (got, now + CACHE_TTL)
    return got


def active_row(tid: str | None, store=None, now: float | None = None) -> dict | None:
    """The active invoiced row of an Entra tenant, or None: with the switch off, for anything that is not a tenant id,
    and whenever the store cannot be read (closed, never open)."""
    if not enabled() or not tid:
        return None
    try:
        got = row(str(tid), store)
    except Exception:  # noqa: BLE001 — InvoiceError for a non-tenant, or the store failed: no invoiced row
        return None
    if not row_active(got, time.time() if now is None else now):
        return None
    return None if revoked(tid, store) else got     # tenant_access's order: revoked first, then what is active


def revoked(tid: str | None, store=None) -> bool:
    """True when an administrator revoked this tenant's access on the admin page (tenant_access, PartitionKey "access",
    revoked true), read from the same store as the invoiced rows and never cached, so a revoke counts at once. False
    with this switch off (nothing is read). Every error answers True: a store outage never opens a write."""
    if not enabled() or not tid:
        return False
    from . import tenant_access
    try:
        acc = (store if store is not None else _store()).get(tenant_access.ACCESS_PARTITION, str(tid).strip().lower())[0]
    except Exception:  # noqa: BLE001 — closed
        return True
    return bool((acc or {}).get("revoked"))


def allows(tid: str | None) -> bool:
    """True while the tenant has an active invoiced row (and the switch is on) and its access is not revoked."""
    return active_row(tid) is not None


def plan_rank(plan: str) -> int:
    """Business 2, Team 1; a Marketplace plan id is ranked by the name it contains, any other paid plan as Team."""
    p = str(plan or "").lower()
    return 2 if "business" in p else 1


def best(tid: str, now: float | None = None, store=None) -> dict | None:
    """The organisation's best active row: {"via": marketplace | invoice | trial, "plan", "ends"}, or None.
    Ordered by plan (Business, Team or paid, trial), then source (Marketplace, invoice, trial), then the later end."""
    from . import marketplace
    now = time.time() if now is None else now
    tid = str(tid or "").strip().lower()
    st = store if store is not None else _store()
    found = []
    try:
        mp = _clean(st.get(marketplace.PARTITION, tid)[0])
    except Exception:  # noqa: BLE001 — an unreadable row is no row
        mp = None
    if mp and mp.get("status") in marketplace.ACTIVE:
        found.append((plan_rank(mp.get("plan", "")), SOURCE_RANK["marketplace"], str(mp.get("term_end") or ""),
                      "marketplace", str(mp.get("plan") or "")))
    inv = active_row(tid, st, now)
    if inv:
        found.append((PLAN_RANK.get(inv.get("plan"), 1), SOURCE_RANK["invoice"], str(inv.get("end") or ""),
                      "invoice", str(inv.get("plan") or "")))
    try:
        trial = _clean(st.get("trial", tid)[0])
    except Exception:  # noqa: BLE001
        trial = None
    ends = str((trial or {}).get("trial_ends") or "")
    if ends and _iso(now) < ends:
        found.append((0, SOURCE_RANK["trial"], ends[:10], "trial", "trial"))
    if not found:
        return None
    top = max(found)
    return {"via": top[3], "plan": top[4], "ends": top[2]}


def decide(tid: str | None, oid: str | None = None, *, write: bool, product: str) -> dict:
    """billing.decide, except that an organisation whose best active row is its invoice is answered as subscribed
    (via invoice) without a trial being started or counted. With this switch or billing off: billing.decide as is."""
    from . import billing
    if billing.enabled() and enabled() and tid and allows(tid):
        try:
            top = best(str(tid))
        except Exception:  # noqa: BLE001
            top = None
        if top and top["via"] == "invoice":
            return {"allowed": True, "state": "subscribed", "via": "invoice", "plan": top["plan"], "words": "",
                    "offer_url": billing.offer_url()}
    return billing.decide(tid, oid, write=write, product=product)


# ------------------------------------------------------------------ the changes ----------------------------------------

def _audit(store, by: str, action: str, org: str, detail: dict, now: float) -> dict:
    with _lock:                            # newest first, also for two changes in the same millisecond
        global _seq
        _seq += 1
        n = _seq
    rk = f"{10 ** 13 - int(now * 1000):013d}-{(10 ** 9 - n) % 10 ** 9:09d}-{secrets.token_hex(4)}"
    out = {"PartitionKey": AUDIT_PARTITION, "RowKey": rk, "at": _iso(now), "by": by, "action": action, "org": org,
           "detail": json.dumps(detail, sort_keys=True)[:1000], "outcome": "requested"}
    if not store.put(out, ""):
        raise RuntimeError("the audit row could not be written")
    return out


def _outcome(store, audit: dict, outcome: str) -> None:
    for _ in range(3):
        cur, etag = store.get(AUDIT_PARTITION, audit["RowKey"])
        if store.put({**(_clean(cur) or audit), "outcome": outcome[:300]}, etag if cur is not None else ""):
            return


def _write(store, key: str, change) -> tuple[dict | None, dict]:
    """Read, change and write one row with its etag; returns (before, after)."""
    for _ in range(5):
        cur, etag = store.get(PARTITION, key)
        before = _clean(cur)
        after = change(before)
        if store.put(after, etag if cur is not None else ""):
            forget(key)
            return before, after
    raise RuntimeError("the invoiced row kept changing while it was written")


def _public(r: dict | None, now: float) -> dict | None:
    if r is None:
        return None
    keep = ("org_kind", "org_id", "plan", "start", "end", "seats", "country", "invoice_ref", "ended_at", "updated_at", "updated_by")
    return {"org": r.get("RowKey", ""), **{k: r[k] for k in keep if k in r}, "active": row_active(r, now)}


def change(action: str, data: dict, by: str, store=None, now: float | None = None) -> dict:
    """grant, extend or end one organisation's row. `by` is the operator's Entra object id. Returns the row after the
    change; raises InvoiceError for bad input, RuntimeError (or the store's error) when nothing could be written."""
    now = time.time() if now is None else now
    by = str(by or "").strip().lower()
    if not _GUID.match(by):
        raise InvoiceError("Who made the change is the operator's Entra object id, and none was given.")
    if action not in ("grant", "extend", "end"):
        raise InvoiceError(f"Unknown action. Use one of: {', '.join(ACTIONS)}.")
    key = org_key(data.get("tenant") or data.get("org"))
    kind, _, ident = key.partition(":")
    today = _day(now)
    latest = _day(now + MAX_YEARS * 366 * DAY)
    detail: dict = {}
    if action in ("grant", "extend"):
        until = _valid_day(data.get("until"))
        if until < today:
            raise InvoiceError(f"The end day {until} has passed.")
        if until > latest:
            raise InvoiceError(f"The end day is at most {MAX_YEARS} years ahead ({latest}); extend later instead.")
        detail["until"] = until
    if action == "grant":
        plan = _plan(data.get("plan"))
        start = _valid_day(data.get("start")) if data.get("start") else today
        if start > detail["until"]:
            raise InvoiceError("The start day is after the end day.")
        seats = _seats(data.get("seats"))
        ref = _ref(data.get("ref") if data.get("ref") is not None else data.get("invoice_ref"))
        if not ref:
            raise InvoiceError("Write the invoice reference (the invoice number), so the row says what it rests on.")
        country = _country(data.get("country"))
        if country and country not in EUROPE and not _forced(data.get("force")):
            raise InvoiceError(f"Invoices go only to customers within Europe (the EU and EEA, Switzerland and the United "
                               f"Kingdom), and {country} is not one of them: this customer buys through Microsoft "
                               "Marketplace. To grant it anyway, pass force (--force, or tick the page's box).")
        detail.update({"plan": plan, "start": start, "invoice_ref": ref, **({"seats": seats} if seats else {}),
                       **({"country": country} if country else {})})
        if country and country not in EUROPE:
            detail["forced_outside_europe"] = True
    elif action == "extend" and (data.get("ref") or data.get("invoice_ref")):
        detail["invoice_ref"] = _ref(data.get("ref") or data.get("invoice_ref"))
    st = store if store is not None else _store()
    if action != "grant":
        cur = _clean(st.get(PARTITION, key)[0])
        if cur is None:
            raise InvoiceError("This organisation has no invoiced row; grant one first.")
        if action == "extend" and detail["until"] <= str(cur.get("end") or ""):
            raise InvoiceError(f"The new end day must be after the current one ({cur.get('end')}).")
        if action == "extend" and cur.get("ended_at"):
            raise InvoiceError("This row was ended; grant a new one instead.")
    audit = _audit(st, by, action, key, detail, now)
    stamp = {"updated_at": _iso(now), "updated_by": by}

    def apply(before: dict | None) -> dict:
        if action == "grant":
            new = {"PartitionKey": PARTITION, "RowKey": key, "org_kind": kind, "org_id": ident, "plan": detail["plan"],
                   "start": detail["start"], "end": detail["until"], "invoice_ref": detail["invoice_ref"], **stamp}
            if detail.get("seats"):
                new["seats"] = detail["seats"]
            if detail.get("country"):
                new["country"] = detail["country"]
            return new
        if action == "extend":
            return {**before, "end": detail["until"], **({"invoice_ref": detail["invoice_ref"]}
                                                         if "invoice_ref" in detail else {}), **stamp}
        return {**before, "ended_at": _iso(now), **stamp}
    try:
        before, after = _write(st, key, apply)
    except Exception as e:
        _outcome(st, audit, f"failed: {type(e).__name__}")
        raise
    if kind == "entra":                    # TENANT1's cached workload decision follows at once on this replica
        from . import tenant_access
        tenant_access.forget(ident)
    _outcome(st, audit, "done" + (f" (replaced a row that ended {before.get('end')})" if action == "grant" and before else ""))
    return _public(after, now)


def listing(store=None, now: float | None = None, limit: int = 50) -> dict:
    """Every invoiced row, and the latest audit rows."""
    now = time.time() if now is None else now
    st = store if store is not None else _store()
    rows = [_public(_clean(r), now) for r in st.query(PARTITION)]
    audit = [{k: r.get(k, "") for k in ("at", "by", "action", "org", "detail", "outcome")}
             for r in st.query(AUDIT_PARTITION, limit)[:limit]]
    return {"invoices": sorted(rows, key=lambda r: r["org"]), "audit": audit, "switch": enabled()}


def handle(data: dict, by: str, store=None, now: float | None = None) -> tuple[dict, int]:
    """One request from the operator's admin page or its API. Returns (answer, HTTP status)."""
    action = str((data or {}).get("action") or "list").strip().lower()
    if action not in ACTIONS:
        return {"error": f"Unknown action. Use one of: {', '.join(ACTIONS)}.", "kind": "bad_request"}, 400
    try:
        if action == "list":
            return listing(store, now), 200
        got = change(action, data, by, store, now)
    except InvoiceError as e:
        return {"error": str(e), "kind": "bad_request"}, 400
    except Exception as e:  # noqa: BLE001 — no store, or it failed; the audit row says so when it was written
        return {"error": f"Nothing was changed, or the change could not be confirmed ({type(e).__name__}). "
                         "The latest changes show what happened.", "kind": "unavailable"}, 503
    warnings = []
    if action == "grant":
        c = (got or {}).get("country", "")
        if not c:
            warnings.append("No billing country was recorded. Invoices go only to customers within Europe; add --country.")
        elif c not in EUROPE:
            warnings.append(f"Granted with force although {c} is outside Europe; invoices normally go only to customers "
                            "within Europe, everyone else buys through Microsoft Marketplace.")
    return {"done": action, "invoice": got, **({"warnings": warnings} if warnings else {}), "takes_effect": f"at once on this replica, within {CACHE_TTL} seconds "
                                                            "on the others"}, 200


# ------------------------------------------------------------------ the terminal ---------------------------------------

def _token_oid(token: str) -> str:
    """The object id in an Entra access token, read to record who made the change (the storage service checks the
    token itself; nothing here trusts it for anything else)."""
    try:
        payload = token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    except (IndexError, ValueError):
        return ""
    oid = str(claims.get("oid") or "").lower()
    return oid if _GUID.match(oid) else ""


def terminal_store(table_url: str, token: str):
    """The table with an Entra bearer token for https://storage.azure.com (the account refuses shared keys)."""
    from .marketplace import TableStore
    return TableStore(table_url, token=lambda: token)


def main(argv: list[str] | None = None, store=None, out=sys.stdout) -> int:
    import argparse
    p = argparse.ArgumentParser(prog="python -m fabric_backend.invoice_entitlements",
                                description="Invoiced organisations: grant, extend, end, list (docs/OPERATIONS.md).")
    p.add_argument("--table-url", default=os.environ.get("KRUSGRAPH_ENTITLEMENTS_TABLE", ""),
                   help="https://<account>.table.core.windows.net/<table>; default KRUSGRAPH_ENTITLEMENTS_TABLE")
    p.add_argument("--by", default="", help="the operator's Entra object id; default the token's oid")
    sub = p.add_subparsers(dest="action", required=True)
    g = sub.add_parser("grant", help="open Create for an invoiced organisation")
    g.add_argument("--tenant", required=True, help="the organisation's Entra tenant id")
    g.add_argument("--plan", required=True, choices=PLANS)
    g.add_argument("--until", required=True, help="the last day, YYYY-MM-DD (UTC)")
    g.add_argument("--start", default="", help="the first day, YYYY-MM-DD; default today")
    g.add_argument("--seats", default="", help="optional: the users the invoice covers")
    g.add_argument("--ref", required=True, help="the invoice reference (the invoice number)")
    g.add_argument("--country", default="", help="the customer's billing country, ISO 3166-1 alpha-2 (SE, DE, GB, ...)")
    g.add_argument("--force", action="store_true", help="grant although the country is outside Europe")
    e = sub.add_parser("extend", help="move the end day later")
    e.add_argument("--tenant", required=True)
    e.add_argument("--until", required=True)
    e.add_argument("--ref", default="")
    n = sub.add_parser("end", help="end the row now")
    n.add_argument("--tenant", required=True)
    sub.add_parser("list", help="every invoiced row and the latest changes")
    a = p.parse_args(argv)
    by = a.by
    if store is None:
        token = os.environ.get("KRUSGRAPH_STORAGE_TOKEN", "").strip()
        if not a.table_url or not token:
            print("Set --table-url (or KRUSGRAPH_ENTITLEMENTS_TABLE) and KRUSGRAPH_STORAGE_TOKEN, an Entra access token "
                  "for https://storage.azure.com with Storage Table Data Contributor on the table.", file=sys.stderr)
            return 2
        store = terminal_store(a.table_url, token)
        by = by or _token_oid(token)
    data = {k: v for k, v in vars(a).items()
            if k in ("tenant", "plan", "until", "start", "seats", "ref", "country", "force") and v}
    data["action"] = a.action
    got, status = handle(data, by, store)
    for w in got.get("warnings") or []:
        print("Warning: " + w, file=sys.stderr)
    print(json.dumps(got, indent=2, sort_keys=True), file=out)
    return 0 if status == 200 else 1


if __name__ == "__main__":
    raise SystemExit(main())
