"""AP1: the guided chat at /app, hidden and closed at first (24 November 2026, "5a"); open to everyone since APOPEN1.

A person signs in with Microsoft Entra and is walked through the read-only half of the Start Krusgraph path as a chat:
the workspace, the source, the schema, then Krusgraph reads the tables, proposes keys and links by its fixed rules and
counts them against the rows. The mascots say each step (Onto points the way, the Thinker checks, the Builder builds);
the person answers with buttons. There is no AI model anywhere in it: every answer is the `start` tool's own (server.start,
start_flow.guide), the same engine and step logic the MCP connector uses, called with the person's own sign-in. Free text
is taken only where a fixed rule resolves it: a typed name is matched against the names offered (match_choice).

AP2 (guided_build.py) adds the writing half: Decide (the start tool's own decide step and buttons), the dry run of
what would be built (the Fabric workload's build, each item through its MCP tool), Create only after a confirm dialog
that lists each item by name and the dry run's token, and verify_build's check of what was built. The step endpoint
takes the read steps and Decide; the dry run, Create and the check after it have their own endpoint, /app/api/build.

AP3 (guided_care.py) adds the caretaker: when the person has built data products (Krusgraph items' outputs.json
in the workspaces they can see, or this session's own builds), Onto greets with a "Since last time" report per product
from the engine's read-only readers (the pipeline's runs, the health check, verify_build, drift since the plan) and at
most three fixes as buttons, chosen by fixed rules; a fix that writes has a preview, a confirm dialog and a one-use
token, as Create has. Its endpoint is /app/api/care; "Update the build in place" is AP2's dry run on the product's basis.

DBTC1 (build_path.py) adds, behind KRUSGRAPH_BUILD_PATH (off by default), one optional step after the check: "How do
you build today?" with four answers that each name the Krusgraph draft that fits and the guide's section. It calls no
tool and creates nothing; switched off, every answer of this page is as before.

With KRUSGRAPH_APP_OPEN=off (APMKT1 and APOPEN1, below) every route answers the site's ordinary 404 unless
KRUSGRAPH_APP_TENANTS names at least one tenant id (comma separated, read on every request) and the server runs with
Entra sign-in. A sign-in from a tenant that is not on the list then gets the same 404 and no session. The page is never
linked from the navigation, the sitemap, robots.txt or llms.txt (open, /ways, /choose and the app film link it: APP2),
and it says noindex (meta and X-Robots-Tag).

APMKT1 (the founder's decision of 21 December 2026: "/app works for everyone who can sign in: we can find
relationships in the data, but not create anything"): with KRUSGRAPH_APP_OPEN on (the default since APOPEN1; "off"
closes it, read on every request) /app admits every signed-in work account the server's sign-in accepts, for the steps that only read:
the workspace, the source, the map, the check, Decide, the dry run and the drafts. Opening /app starts no trial and
asks billing nothing. A tenant on KRUSGRAPH_APP_TENANTS keeps the full access it had, Create included, ungated as before.
For any other tenant every write to Fabric of /app (BUILD_WRITES and CARE_WRITES) needs billing.py: KRUSGRAPH_TRIAL=1
and billing.decide(write=True) allowing it, as an MCP creating tool with dry_run=false. Its first such call starts the
organisation's trial (billing.py's first use) and is allowed; after the trial without an active subscription, or with
billing off or its store unreadable, the write is refused with kind upgrade, in plain words, with the offer link. A
personal Microsoft account is never admitted.

APSUB1: the write decision is the MCP creating tools' own (server.create_gate, for create_backend with dry_run=false),
not a copy of it: with KRUSGRAPH_TRIAL=1 billing.decide as above; with the trial off and KRUSGRAPH_ENTITLEMENTS=1 (the
go-live of docs/MARKETPLACE-GO-LIVE.md, phase B) the paid-feature check, which an active Marketplace subscription
passes. Only with neither on (a dev or demo server) is every write of a tenant not on the list refused, as in APMKT1.

APOPEN1 (the founder's decision of 22 December 2026: "/app can be used by everyone, and everything after the dry run
can be done the same way as in the MCP server and the workload"): KRUSGRAPH_APP_OPEN unset now means open, so a new
organisation needs no step of the operator's: its people sign in (an administrator consents once where the
organisation requires it; the consent help at /app/callback says how), read for free, and Create follows the MCP
creating tools' decision per item (write_refusal with the items' tools, app_tools). An organisation's own rate bucket
(ORG_RATE) and caps on the calls in flight per tenant and in all (INFLIGHT_TENANT, INFLIGHT_TOTAL) come on top of the
per-person buckets; each answers rate_limited with retry_after, as the MCP tools do.

Sign-in (the smallest secure design for a page on this site). The server is a confidential OAuth client of the existing
Krusgraph MCP Entra app (ENTRA_CLIENT_ID, its secret through EntraConfig.secret, which also reads Key Vault): the
authorization code flow with PKCE (S256), state taken once, and a cookie that binds Entra's answer to the browser that
started it (the same pattern as registration_flow.py). The redirect address is <origin of MCP_PUBLIC_URL>/app/callback,
registered on that app as a Web redirect URI by the maintainer. The access token Entra returns is for this app's
user_impersonation scope; it is validated like a token at /mcp (entra.Validator: signature, audience, issuer, scope) and
then exchanged on-behalf-of the person for Fabric and SQL tokens by the same OnBehalfOf cache the MCP server uses. No
refresh token is asked for (no offline_access): when the access token expires, the session ends and the person signs in
again.

What the browser holds: one random session id in a cookie (__Host-, HttpOnly, Secure, SameSite=Lax, Path=/, at most
SESSION_TTL seconds and never past the token's expiry). The token stays in this process's memory, keyed by a digest of
the session id, and is never written to a page, a log or a store. Several replicas do not share sessions: a request
that reaches another replica is sent to sign in again.
"""
from __future__ import annotations

import hashlib
import hmac
import html
import json
import os
import re
import secrets
import sys
import threading
import time
from urllib.parse import urlencode, urlsplit

from .entra import AUTHORITY, FABRIC_SCOPE, SQL_SCOPE, TenantNotAllowed, TokenError
from .self_host import authority_tenant as _authority_tenant   # SELFHOST1: organizations, or the one tenant

PATH = "/app"
LOGIN = PATH + "/login"
CALLBACK = PATH + "/callback"
LOGOUT = PATH + "/logout"
STEP = PATH + "/api/step"
BUILD = PATH + "/api/build"               # AP2: dry run, Create, verify (guided_build.py)
CARE = PATH + "/api/care"                 # AP3: the caretaker's report and fixes (guided_care.py)
STUDIO = PATH + "/api/studio"             # VL4b: the studio view's read (guided_studio.py), behind KRUSGRAPH_STUDIO_VIEW
AUDIT = PATH + "/api/audit"               # AUD1: the data audit (guided_audit.py), behind KRUSGRAPH_AUDIT
OUTSIDE = PATH + "/api/outside"           # DBSTART1: data not in Fabric yet (guided_outside.py), behind KRUSGRAPH_OUTSIDE_FABRIC
AGENT = PATH + "/api/agent"               # VL6: the agent pane (guided_agent.py), behind KRUSGRAPH_AGENT_PANE
CLEANUP = PATH + "/api/cleanup"           # SWV1: the Clean up view (guided_cleanup.py), behind KRUSGRAPH_SWEEP
HANDOFF = PATH + "/api/handoff"           # APLLM2: "Continue in your assistant" (guided_handoff.py), behind KRUSGRAPH_APP_HANDOFF
DRAFTS = PATH + "/api/drafts"             # APPDL1: the drafts as files (guided_drafts.py), behind KRUSGRAPH_APP_DOWNLOADS
OSSIE = PATH + "/api/ossie"               # OSSIE2: an Ossie file counted, or the plan as one (guided_ossie.py), behind KRUSGRAPH_APP_OSSIE
ADMIN = PATH + "/admin/tenants"           # TENANT1: tenant access (tenant_admin.py), only for KRUSGRAPH_APP_ADMINS
ADMIN_FORM = ADMIN + "/change"            # TENANT1: the page's forms
ADMIN_API = PATH + "/api/admin/tenants"   # TENANT1: the same as JSON
ENV = "KRUSGRAPH_APP_TENANTS"
SESSION_COOKIE = "__Host-kg_app"
FLOW_COOKIE = "__Host-kg_app_flow"
SESSION_TTL = 3600                      # seconds; never longer than the access token
TXN_TTL = 600                           # a sign-in on its way through Entra
MAX_SESSIONS, MAX_TXNS = 500, 1000      # bounded memory: the oldest go first
MAX_BODY = 4096
NAME_MAX = 256
TOKEN_RE = re.compile(r"[A-Za-z0-9_-]{16,128}")
# The steps of the start tool this endpoint serves: choosing the data, the check and (AP2) Decide. The dry run and
# Create are not start steps here: they go to BUILD (guided_build.py), which the page calls for a button with step dry_run.
READ_STEPS = ("", "workspace", "source", "schema", "data", "check", "decide")
BUTTON_STEPS = READ_STEPS + ("dry_run",)
# APSAMPLE1: the steps of the start tool's synthetic shop (sample=true) this page serves. The sample has no step 1 (nothing
# is chosen) and no Create: its "dry run" is the start tool's own answer on the shop, made from seed.py's rows.
SAMPLE_STEPS = ("", "check", "decide", "dry_run")
# APSAMPLE1 with APPOL4 (3): "until you say yes" is the head's promise; the sample says its own fact, that it never builds
SAMPLE_LINE = "This is the sample shop, not your Fabric: it builds nothing."
SAMPLE_CHOICE = {"label": "Try the sample", "hint": "A synthetic shop: no Fabric is read and nothing is created",
                 "arguments": {"sample": True}}
# APPGAP3 (d6): the sample is drawn apart from the workspaces, under its own legend; where the start answer puts it
# first (no workspace can be used), it is the first and main button instead (`first`).
SAMPLE_APART = "Or try the path on the sample shop"
NEXT_LINE = "Next: decide what needs you, then a dry run of what would be built."
# AP2b (finding 5): /app writes after an explicit confirm, so the page says when it writes and what this session wrote.
HEADER = "Nothing is written to Fabric until you confirm."      # LC2: Reject and Undo have confirms of their own
# APPAR2: the answer behind the check's "What can you read?" chip, fixed text with the place the person chose
READS = ("To offer the choices I read the names of your workspaces, their lakehouses and other sources, and their schemas. In {place} I read the names "
         "of the tables and their columns, and count each key and link against the rows. All of it with your own "
         "Microsoft sign-in; nothing is changed while I read, and Create writes only the names you confirm.")
NOTHING_WRITTEN = ("Nothing has been written to Fabric in this session: the check, Decide and the dry run only read, "
                   "and Create writes only the names you confirm.")
# APPOL4 (3): the promise is said once, in the head (HEADER, in view at every step). The Builder's line before a dry run and
# the line that closes the dry run's card say what comes next instead of the promise again; the coach's own lines
# (coach.LINE, used by the other surfaces) are unchanged.
BUILD_LINE = "Bronze to silver to gold: a dry run first."
DRY_RUN_LINE = "Create lists these names once more and asks."
REVIEWS = ("accepted", "rejected", "skipped")
SYNC_ARG = "sync_sql_endpoint"          # TBL1 (table_gap.py): only on Check, only when the person presses the button
BUILD_ACTIONS = ("places", "lakehouses", "dry_run", "confirm", "create", "state", "verify", "review_file",
                 "shortcuts", "shortcuts_create",      # MLAPP1: several lakehouses (guided_lakehouses.py)
                 "resume", "check_again", "start_trial",   # APBUY1: app_subscribe.py, app_trial.py
                 "keep_fresh")                         # OPS1: schedule, pause, remove, refresh after a run (keep_fresh.py)
SAMPLE_SEVERAL = "several"              # MLAPP1: the sample shop's several lakehouses, on invented names
CARE_ACTIONS = ("products", "report", "recheck", "preview", "confirm", "state", "progress",
                "lifecycle", "reject", "undo_preview", "undo_confirm", "versions",          # LC2: the Lifecycle view
                "fix_preview", "fix_confirm", "fix_recount", "fix_undo_preview", "fix_undo_confirm")   # FIX1 (care_fix.py)


def allowed_tenants() -> frozenset[str]:
    """KRUSGRAPH_APP_TENANTS as a set of lower-case tenant ids; empty when unset. Read on every request."""
    return frozenset(t.strip().lower() for t in os.environ.get(ENV, "").split(",") if t.strip())


OPEN_ENV = "KRUSGRAPH_APP_OPEN"            # APMKT1 / APOPEN1: /app for every signed-in work account; on unless switched off
OPEN_ON = ("on", "1", "true", "yes")
OPEN_OFF = ("off", "0", "false", "no")
BUILD_WRITES = ("confirm", "create", "shortcuts_create")          # APMKT1: /app/api/build's actions that write to Fabric
CARE_WRITES = ("confirm", "reject", "undo_confirm",                # APMKT1: /app/api/care's (a run, a refresh, Reject, Undo)
               "fix_confirm", "fix_undo_confirm")                  # FIX1: a guided fix and its Undo


def open_to_all() -> bool:
    """APOPEN1 (the founder's decision of 22 December 2026: "/app can be used by everyone"): KRUSGRAPH_APP_OPEN unset,
    empty or on/1/true/yes opens /app to every signed-in work account. "off" (or 0, false, no) closes it to everyone but
    KRUSGRAPH_APP_TENANTS, the operator's way to close it again; any other value (a typo) closes it too, so a mistake
    never opens more than meant. Read on every request. Before APOPEN1 unset meant closed (APMKT1)."""
    v = os.environ.get(OPEN_ENV, "").strip().lower()
    return v == "" or v in OPEN_ON


def known_tenants(cfg=None) -> frozenset[str]:
    """APOPEN1: the tenants the operator already allowed elsewhere, read where those lists are read, never copied: the
    Fabric workload's (tenant_access.listed_tenants, KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS) and the hosted MCP server's
    (the Entra configuration's allowed_tenants, ENTRA_ALLOWED_TENANTS, as entra.EntraConfig read it)."""
    from .tenant_access import listed_tenants
    return frozenset(listed_tenants()) | frozenset(t.lower() for t in (getattr(cfg, "allowed_tenants", None) or ()))


def admitted(tid: str, cfg=None) -> str:
    """Why this tenant may use /app: "list" (KRUSGRAPH_APP_TENANTS: everything, as before), "read" (open_to_all(): every
    read; a write needs billing.decide), "known" (APOPEN1: a tenant the workload or the MCP server already allows, or
    one with an active Marketplace subscription, tenant_access.subscribed; admitted also while KRUSGRAPH_APP_OPEN is
    off, and its writes decided as the MCP creating tools decide, as for "read"), or "" (the site's 404). A tenant on
    KRUSGRAPH_BLOCKED_TENANTS is never admitted. A personal Microsoft account or a tenant id that is not a GUID is never
    "read" or "known". Asks billing nothing, so opening /app starts no trial."""
    from .marketplace import GUID, MSA_TENANT
    from .tenant_access import blocked, subscribed
    tid = (tid or "").lower()
    if not tid or blocked(tid):
        return ""
    if tid in allowed_tenants():
        return "list"
    if not GUID.match(tid) or tid == MSA_TENANT:
        return ""
    if open_to_all():
        return "read"
    if tid in known_tenants(cfg) or subscribed(tid):
        return "known"
    return ""


APP_TOOL = "create_backend"     # APSUB1: /app's Create is the Fabric editor's Create (workload /build), the same tool


def app_tools(kinds=()) -> tuple[str, ...]:
    """APOPEN1: the MCP creating tools behind /app's items, each once: the Fabric workload's own map (workload_api.KINDS,
    the tool that builds each item kind), never a copy of it. No kind, or none the map knows (a care write, the
    shortcuts), is create_backend, the workload's /build licence (APP_TOOL)."""
    from .workload_api import KINDS
    tools = tuple(dict.fromkeys(KINDS[k]["tool"] for k in kinds if k in KINDS))
    return tools or (APP_TOOL,)


def write_refusal(tid: str, oid: str | None, kinds=()) -> dict | None:
    """APMKT1 / APSUB1: None when this tenant may write to Fabric from /app now, else the answer (kind upgrade). A tenant
    on KRUSGRAPH_APP_TENANTS: None, as before. Any other: the MCP creating tools' own decision (server.create_gate for
    create_backend with dry_run=false), so an organisation that may create through the connector may create here and
    the other way round: with KRUSGRAPH_TRIAL=1 billing.decide (its call records the use, so an organisation's first
    write starts its trial); else with KRUSGRAPH_ENTITLEMENTS=1 the paid-feature check, which an active Marketplace
    subscription passes (go-live, docs/MARKETPLACE-GO-LIVE.md phase B). With neither on (a dev or demo server) every
    write is refused, as in APMKT1. Every error refuses the write. APOPEN1: `kinds` are the items the write builds
    (Create's confirm: every item of the dry run; one item's Create: that item); with the entitlements the decision is
    asked for the MCP tool of each (app_tools), so an item an MCP creating tool would refuse is refused here before
    anything is written. With the trial the decision does not depend on the tool, and it is asked once (billing.decide
    records the use). INV1: an organisation with an active invoiced row (KRUSGRAPH_INVOICES=1) writes as a listed one."""
    from . import billing, entitlements, invoice_entitlements
    if (tid or "").lower() in allowed_tenants() or invoice_entitlements.allows(tid):   # INV1: an invoiced organisation
        return None
    url = billing.offer_url()
    hint = ("Finding the relationships in your data stays free: the workspace, the source, the map, the check, Decide "
            "and the dry run keep working here. ")
    if not billing.enabled() and not entitlements.enabled():
        return {"error": "Creating in Fabric from this page needs your organisation's Krusgraph subscription or trial, "
                         "and neither can be checked on this server. Nothing was created or changed.",
                "kind": "upgrade", "upgrade_url": url,
                "hint": hint + (f"Subscribe through Microsoft Marketplace: {url}" if url else "")}
    try:
        from .server import create_gate
        refusal = None
        for tool in ((APP_TOOL,) if billing.enabled() else app_tools(kinds)):
            refusal, _ = create_gate(tool, False, {"tid": tid, "oid": oid}, product="app")
            if refusal is not None:
                break
    except Exception as e:  # noqa: BLE001 — closed for this write, never open
        refusal = {
            "error": f"Krusgraph could not check your organisation's trial or subscription just now ({type(e).__name__}), "
                     "so nothing was created or changed in Fabric.", "kind": "upgrade", "upgrade_url": url,
            "hint": "Try again in a minute. "}
    if refusal is None:
        return None
    r = dict(refusal)
    r["kind"] = "upgrade"
    if not r.get("upgrade_url") and url:
        r["upgrade_url"] = url
    if "Nothing was created" not in str(r.get("error") or "") and "nothing was created" not in str(r.get("error") or ""):
        r["error"] = str(r.get("error") or "Creating in Fabric needs a subscription or a trial.").rstrip() + \
            " Nothing was created or changed."
    r["hint"] = hint + str(r.get("hint") or "")
    return r


class WriteRefused(Exception):
    """SEC3: raised by a write action's gate (App._gate) when write_refusal refuses: the action has passed its own
    checks (token, names, the dry run again) and stops before its first write to Fabric. `answer` is the 402 body."""

    def __init__(self, answer: dict) -> None:
        super().__init__("write refused (kind upgrade)")
        self.answer = answer


def log(event: str, **fields) -> None:
    """One JSON line for the operator. Never a token, a tenant id, a user id or a session id."""
    line = {"event": f"krusgraph.app.{event}", **{k: v for k, v in fields.items() if v is not None}}
    sys.stdout.write(json.dumps(line, separators=(",", ":")) + "\n")


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def s256(verifier: str) -> str:
    import base64
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode()


class Store:
    """A small in-memory store with expiry, bounded: when full, the entries closest to their expiry go first."""

    def __init__(self, cap: int) -> None:
        self.cap = cap
        self._d: dict[str, tuple[dict, float]] = {}
        self._lock = threading.Lock()

    def put(self, key: str, value: dict, until: float) -> None:
        with self._lock:
            now = time.time()
            if len(self._d) >= self.cap:
                self._d = {k: v for k, v in self._d.items() if v[1] > now}
                while len(self._d) >= self.cap:
                    del self._d[min(self._d, key=lambda k: self._d[k][1])]
            self._d[key] = (value, until)

    def get(self, key: str) -> dict | None:
        with self._lock:
            hit = self._d.get(key)
            if hit and hit[1] <= time.time():
                del self._d[key]
                return None
            return hit[0] if hit else None

    def take(self, key: str) -> dict | None:
        with self._lock:
            hit = self._d.pop(key, None)
        return hit[0] if hit and hit[1] > time.time() else None

    def drop(self, key: str) -> None:
        with self._lock:
            self._d.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._d.clear()

    def __len__(self) -> int:
        return len(self._d)


SESSIONS = Store(MAX_SESSIONS)
TXNS = Store(MAX_TXNS)
APP_THREADS = 16                        # SEC2: threads for /app's blocking work, apart from the server's shared pool
PERSON_SESSIONS = 5                     # SEC2: sessions one person holds at a time; a further sign-in ends the oldest
# APOPEN1 (SEC2's open decision D4, before /app opens to everyone): an organisation's bucket and caps on the calls in
# flight, on top of the per-person buckets, so one organisation (many people, or one script with many sign-ins) cannot
# take /app from the others. Defaults here; each has an environment override read when the app is built (a bad value
# stops the server at startup, as limits.Limiter.from_env does for the MCP server's limits).
ORG_RATE = "600/minute,12000/hour"      # every /app API call of one tenant (the polls of a running Create included)
ORG_RATE_ENV = "KRUSGRAPH_APP_RATE_ORG"
INFLIGHT_TENANT = 8                     # /app API calls of one tenant running at once
INFLIGHT_TENANT_ENV = "KRUSGRAPH_APP_INFLIGHT_TENANT"
INFLIGHT_TOTAL = 3 * APP_THREADS        # /app API calls running or waiting for one of APP_THREADS, for all tenants
INFLIGHT_TOTAL_ENV = "KRUSGRAPH_APP_INFLIGHT_TOTAL"
INFLIGHT_RETRY = 5                      # seconds: the retry_after of a call refused for the calls in flight


def _cap(env: str, default: int) -> int:
    raw = os.environ.get(env, "").strip()
    if not raw:
        return default
    if not raw.isdigit() or int(raw) < 1:
        raise ValueError(f"{env} must be a whole number of calls, 1 or more")
    return int(raw)


class InFlight:
    """APOPEN1: the /app API calls running now, per tenant and in all, in this process. `enter` takes a place or answers
    rate_limited (MCP's shape: error, kind, retry_after, hint); `leave` gives it back. A refused call runs nothing."""

    def __init__(self, per_tenant: int, total: int) -> None:
        self.per_tenant, self.total = per_tenant, total
        self._by: dict[str, int] = {}
        self._all = 0
        self._lock = threading.Lock()

    def enter(self, tid: str) -> dict | None:
        with self._lock:
            if self._all >= self.total:
                who, cap = "everyone on this page", self.total
            elif self._by.get(tid, 0) >= self.per_tenant:
                who, cap = "your organisation", self.per_tenant
            else:
                self._all += 1
                self._by[tid] = self._by.get(tid, 0) + 1
                return None
        return {"error": f"Too many requests from {who} are running at once: the limit is {cap} at a time.",
                "kind": "rate_limited", "retry_after": INFLIGHT_RETRY,
                "hint": f"Try again in {INFLIGHT_RETRY} seconds. Nothing was run for this call."}

    def leave(self, tid: str) -> None:
        with self._lock:
            self._all = max(0, self._all - 1)
            n = self._by.get(tid, 0) - 1
            if n > 0:
                self._by[tid] = n
            else:
                self._by.pop(tid, None)

    def running(self, tid: str | None = None) -> int:
        with self._lock:
            return self._all if tid is None else self._by.get(tid, 0)




def one_person(who: str, keep: int = PERSON_SESSIONS - 1) -> int:
    """SEC2: before a new session is stored for `who`, end that person's sessions beyond the `keep` that last longest,
    so one account signing in again and again never fills SESSIONS and pushes other people's sessions out. Returns how
    many were ended."""
    if not who:
        return 0
    with SESSIONS._lock:
        mine = sorted((k for k, (v, _) in SESSIONS._d.items() if v.get("who") == who),
                      key=lambda k: SESSIONS._d[k][1], reverse=True)
        for k in mine[max(0, keep):]:
            del SESSIONS._d[k]
        return len(mine[max(0, keep):])


class SessionTokens:
    """Fabric and SQL tokens for the signed-in person, from the on-behalf-of exchange of the session's own token: the
    same shape as workload_api.Tokens, so server.workload_tokens routes every tool's token through it. `who` names the
    person for the guided path's shared state (server._flow_who), as a digest."""

    def __init__(self, obo, user_token: str, tenant: str, who: str) -> None:
        self.obo, self.user_token, self.tenant, self.who = obo, user_token, tenant, who

    def fabric(self) -> str:
        return self.obo.token(self.user_token, self.tenant, FABRIC_SCOPE)

    def sql(self) -> str:
        return self.obo.token(self.user_token, self.tenant, SQL_SCOPE)

    def onelake(self) -> str:
        from .csn_onelake import STORAGE_SCOPE
        return self.obo.token(self.user_token, self.tenant, STORAGE_SCOPE)

    def powerbi(self) -> str:
        """AP2: for the Power BI REST API (Create's one refresh of a new semantic model), as workload_api.Tokens."""
        from .workload_api import POWERBI_SCOPE
        return self.obo.token(self.user_token, self.tenant, POWERBI_SCOPE)


class NoFabric:
    """APSAMPLE1: the tokens of a call on the synthetic shop. The same shape as SessionTokens, so the start tool runs as
    in a call of this page (the session's tenant and person for its activity line), but every token it could ask for
    raises: the sample path reads no Fabric, SQL, OneLake or Power BI, and if it ever tried, the call would fail here
    instead of reaching Fabric with the person's sign-in."""

    def __init__(self, tenant: str, who: str) -> None:
        self.tenant, self.who = tenant, who

    def _none(self) -> str:
        raise RuntimeError("The sample shop reads no Fabric: no token is given out for it.")

    fabric = sql = onelake = powerbi = _none


# ------------------------------------------------------------------ fixed rules for typed text ----------------------

MATCH_RULES = (lambda f, t: f == t, lambda f, t: f.startswith(t), lambda f, t: t in f)


def _fold(text: str) -> str:
    return " ".join(str(text or "").split()).casefold()


def match_choice(text: str, names: list[str]) -> tuple[str | None, list[str]]:
    """A typed name against the names offered, by fixed rules in order: the same name (ignoring case and the spaces
    around it), else the one name that starts with the text, else the one name that contains it. (name, []) when one
    rule finds exactly one; (None, candidates) otherwise, so the page can say what matched. No guessing beyond that."""
    t = _fold(text)
    if not t:
        return None, []
    folded = [(n, n.casefold()) for n in names if isinstance(n, str) and n.strip()]
    for rule in MATCH_RULES:
        hits = [n for n, f in folded if rule(f, t)]
        if len(hits) == 1:
            return hits[0], []
        if len(hits) > 1:
            return None, hits[:8]
    return None, []


# AP2b (finding 4): the names this session has already been shown (workspaces, sources, schemas), so a typed name that
# is not on screen can be found where it was listed before. Only names the start tool read for this session's own
# steps; nothing is read from Fabric for it. Kept in memory per session, never longer than the session.
SEEN = Store(MAX_SESSIONS)
SEEN_PLACES = 200
KIND = {0: "workspace", 1: "source", 2: "schema"}


def _place(out: dict) -> tuple | None:
    """Where the names of a choosing answer live: () for the workspaces, (ws,) for its sources, (ws, src) for schemas."""
    c = out.get("chosen") or {}
    stage = out.get("stage")
    if stage == "workspace":
        return ()
    if stage == "source" and c.get("workspace"):
        return (c["workspace"],)
    if stage == "schema" and c.get("workspace") and c.get("source"):
        return (c["workspace"], c["source"])
    return None


def remember(sid: str, out: dict) -> None:
    """The names of one start answer: the choices on screen, and the names it chose itself ("demo › demo_lh › dbo ✓")."""
    if not sid or not isinstance(out, dict) or out.get("error"):
        return
    st = SEEN.get(sid) or {}
    place = _place(out)
    names = [str(a.get("label")) for a in out.get("actions") or []
             if isinstance(a, dict) and a.get("kind") == "choose" and a.get("label") and "+" not in str(a["label"])
             and not out.get("stopped")]                  # CAP2: Check again, Start over are not names
    if place is not None and names:
        st[place] = names[:60]
    c = out.get("chosen") or {}
    path = [c.get(k) for k in ("workspace", "source", "schema")]
    for i, name in enumerate(path):
        if not isinstance(name, str) or not name or "+" in name or not all(path[:i]):
            break
        here = tuple(path[:i])
        if name not in st.get(here, []):
            st[here] = (st.get(here) or []) + [name]
    while len(st) > SEEN_PLACES:
        del st[next(iter(st))]
    SEEN.put(sid, st, time.time() + SESSION_TTL)


# APPOL1: the place this session last checked, so that the page's first step after a reload offers to continue there
# instead of starting from nothing. In memory with the session (SESSION_TTL), never in the browser; a new sign-in is a
# new session and starts from nothing.
LAST = Store(MAX_SESSIONS)
# APSAMPLE1: the plan of this session's walk on the synthetic shop (its decisions and accepted links, from the start
# tool's own decide buttons), so Decide, the dry run and a reload see the same answers. In memory with the session; the
# start tool keeps no state of its own for the sample (server.start: flow_state is for your own data only).
SAMPLE = Store(MAX_SESSIONS)


def keep_place(sid: str, v: dict) -> None:
    """After a Check or Decide answer: its workspace, source and schema, for resume_button. APSAMPLE1: after a step on
    the synthetic shop, that it was the sample and which step, so the page continues in the same mode."""
    if sid and v.get("mode") == "sample" and v.get("stage") in ("check", "decide", "dry_run") and not v.get("error"):
        LAST.put(sid, {"sample": True, "step": v["stage"]}, time.time() + SESSION_TTL)
        return
    c = v.get("chosen") or {}
    place = {k: c.get(k) for k in ("workspace", "source", "schema")}
    if sid and v.get("stage") in ("check", "decide") and not v.get("error") and all(isinstance(x, str) and x for x in place.values()):
        LAST.put(sid, place, time.time() + SESSION_TTL)


def resume_button(sid: str) -> dict | None:
    """The button "Continue with ws › source › schema" (its Check again), when this session has checked a place."""
    place = LAST.get(sid) if sid else None
    if place and place.get("sample"):                 # APSAMPLE1: the synthetic shop, at the step last shown
        args = _args({"sample": True, "step": place.get("step") or "check"})
        return {"label": "Continue with the sample shop", "arguments": args, "primary": True,
                "hint": "Where you were before the page was opened again: the synthetic shop, not your Fabric"} if args else None
    args = _args({**place, "step": "check"}) if place else None
    if not args or len(args) != 4:
        return None
    return {"label": "Continue with " + " › ".join(args[k] for k in ("workspace", "source", "schema")),
            "hint": "Where you were before the page was opened again; I check it again", "arguments": args, "primary": True}


def elsewhere(sid: str, text: str, here: tuple | None) -> list[dict]:
    """A typed name among the names this session saw in other places, by match_choice's rules in order (the first rule
    that finds any wins): at most three, each {kind, name, where, arguments}. [] when none."""
    t = _fold(text)
    st = SEEN.get(sid) if sid else None
    if not t or not st:
        return []
    for rule in MATCH_RULES:
        hits = [(place, n) for place, names in st.items() if place != here for n in names if rule(n.casefold(), t)]
        if hits:
            break
    else:
        return []
    out = []
    for place, n in hits[:3]:
        keys = ("workspace", "source", "schema")[:len(place) + 1]
        args = dict(zip(keys, (*place, n)))
        if len(place) == 2:
            args["step"] = "check"
        out.append({"kind": KIND[len(place)], "name": n, "where": " › ".join(place), "arguments": args})
    return out


def elsewhere_words(text: str, hits: list[dict]) -> tuple[str, list[dict]]:
    """The sentence and the chips for elsewhere()'s hits: "“shop” is in demo › demo_lh." and "Go to demo › demo_lh › shop"."""
    said = []
    for h in hits:
        what = {"workspace": "a workspace", "source": "a source", "schema": "a schema"}[h["kind"]]
        said.append(f"“{h['name']}” is {what} in {h['where']}" if h["where"] else f"“{h['name']}” is {what} of yours")
    say = f"No name here matches “{text}”, but " + "; ".join(said) + "."
    chips = [{"label": "Go to " + " › ".join(x for x in (h["where"], h["name"]) if x), "arguments": _args(h["arguments"]),
              "primary": i == 0} for i, h in enumerate(hits)]
    return say, [c for c in chips if c["arguments"] is not None]


# ------------------------------------------------------------------ the start tool's answer, for the page ----------

def _args(a: dict | None) -> dict | None:
    """A button's arguments as the page may send them back: the three names and a step of this page, nothing else (a
    plan or a decision never travels through the page: Decide sends {item, review}, guided_build finds the start
    answer's own button for it). APSAMPLE1: or the synthetic shop, `sample` exactly true with a step of SAMPLE_STEPS and
    nothing else; a sample button that also names a workspace, a source or a schema is not passed on."""
    if not isinstance(a, dict):
        return None
    step = str(a.get("step") or "").strip().lower()
    if "sample" in a:
        if a["sample"] is not True or step not in SAMPLE_STEPS or any(a.get(k) for k in ("workspace", "source", "schema")):
            return None
        return {"sample": True, **({"step": step} if step else {})}
    out = {k: str(a[k])[:NAME_MAX] for k in ("workspace", "source", "schema") if isinstance(a.get(k), str) and a[k].strip()}
    if step not in BUTTON_STEPS:
        return None
    if step:
        out["step"] = step
    if a.get(SYNC_ARG) is True and step == "check":   # TBL1: the Sync SQL endpoint button, Check again after the sync
        out[SYNC_ARG] = True
    return out


def view(out: dict) -> dict:
    """What the page shows of one `start` answer: the mascot, the sentence, the buttons (choices of steps 1-3, Change,
    Next: Check) and, on Check, the counts and the map as names, keys, rules and counts. No row value is in a start
    answer, and nothing is added here: this only leaves out what the page does not draw."""
    if not isinstance(out, dict):
        return {"error": "No answer.", "kind": "internal"}
    if out.get("error"):
        return {k: str(out[k])[:400] for k in ("error", "kind", "hint") if out.get(k)}
    from . import coach
    stage = str(out.get("stage") or "")
    v: dict = {"stage": stage, "who": out.get("who") if out.get("who") in coach.NAMES else "onto",
               "say": str(out.get("say") or ""), "chosen": out.get("chosen") or {}}
    step = out.get("step") or {}
    v["step"] = {k: step.get(k) for k in ("n", "of", "short")}
    if out.get("line"):
        v["line"] = str(out["line"])
    choices = []
    for a in out.get("actions") or []:
        if not isinstance(a, dict) or a.get("kind") != "choose":
            continue
        args = _args(a.get("arguments"))
        if args is None:
            continue
        choices.append({"label": str(a.get("label") or ""), "hint": str(a.get("hint") or ""), "arguments": args,
                        **({"selected": True} if a.get("selected") else {}),
                        **({"disabled": str(a["disabled"])} if a.get("disabled") else {})})
    if choices:
        v["choices"] = choices
    for k in ("choices_error", "review_error"):
        if out.get(k):
            v[k] = str(out[k])[:200]
    buttons = []
    after = out.get("after") if isinstance(out.get("after"), dict) else None
    nxt = _args(after.get("arguments")) if after else None
    if nxt is not None and after:
        buttons.append({"label": str(after.get("label") or "Next"), "arguments": nxt, "primary": True})
    if stage == "data":
        buttons.append({"label": "Change", "arguments": {"step": "workspace"}})
    if buttons:
        v["buttons"] = buttons
    if out.get("stopped"):                            # CAP2: what blocks reading stops the path; its choices are not names
        v["stopped"] = str(out["stopped"])
        ask = next((r for r in ((out.get("missing") or {}).get("rows") or []) if r.get("message_to_admin")), None)
        if ask:                                       # CONSENT1: the approval link and the text for the administrator
            v["approval"] = {k: str(ask[k]) for k in ("approval_link", "message_to_admin", "help") if ask.get(k)}
    elif stage == "schema" and v.get("choices"):
        _schema_choices(v)
        from .guided_lakehouses import plan_words, schema_offer
        plan_words(v)                                 # MLAPP1: "one plan over N schemas", and the tick boxes
        schema_offer(v)
    elif stage == "source" and v.get("choices"):
        from .guided_lakehouses import source_offer
        source_offer(v)                               # MLAPP1: two or more lakehouses, through schema shortcuts
    if stage == "check":
        v["lines"] = [str(x) for x in out.get("lines") or []][:6]
        if isinstance(out.get("counts"), dict):
            v["counts"] = {k: out["counts"][k] for k in ("tables", "links", "checks", "hold", "open_decisions",
                                                          "doubled_totals") if k in out["counts"]}
        m = out.get("map") if isinstance(out.get("map"), dict) else {}
        v["map"] = {"tables": [{"name": t.get("name"), "key": t.get("key") or [], "rule": t.get("key_rule") or ""}
                               for t in (m.get("tables") or []) if isinstance(t, dict)][:200],
                    "links": [{k: r.get(k) for k in ("source", "source_cols", "target", "target_cols", "rule", "state",
                                                       "orphans", "rows_with_value", "review")}
                              for r in (m.get("relationships") or []) if isinstance(r, dict)][:400]}
        rules = ((out.get("found") or {}).get("rules")) or []
        if rules:
            v["rules"] = [str(x) for x in rules][:10]
        _table_count(v)
        v["lines"] = _not_on_a_tile(v["lines"], v.get("counts") or {})
        v["next"] = NEXT_LINE
        _gap_view(out, v)                             # TBL1: tables the SQL analytics endpoint does not show yet
        docs = document_links_view(out.get("document_links"))
        if docs:                                      # APDL1: links between documents, read-only; none on one schema
            v["document_links"] = docs
    if stage == "decide":                             # AP2: each decision as a card; the choices are the start tool's own
        from .guided_build import decisions_view
        v["decisions"] = decisions_view(out)
        v["open"] = int(out.get("open_decisions") or 0)
        if out.get("sample"):                         # APSAMPLE1: the shop's answer counts no open_decisions; its cards do
            v["open"] = sum(1 for d in v["decisions"] if d.get("state") == "open")
        if out.get("decided"):
            # APFIX2: an answered decision is said on its own card ("Decided by you: ..."); the list under the cards
            # keeps only a decision that has no card here, so each is said once
            said = tuple(_decided_head(str(d["item"])) for d in v["decisions"] if d.get("decided") and d.get("item"))
            rest = [str(x) for x in out["decided"] if not str(x).startswith(said)]     # startswith(()) is False
            if rest:
                v["decided"] = rest[:20]
        if out.get("review_error"):
            v["review_error"] = str(out["review_error"])[:200]
        for b in v.get("buttons") or []:
            if b.get("arguments", {}).get("step") == "dry_run" and v["open"]:
                b["primary"] = False                  # secondary until each decision is answered or skipped
                b["why"] = "Next leaves the open decision open."
    if out.get("sample"):                             # APSAMPLE1: the synthetic shop; nothing of it is the person's Fabric
        _sample_view(out, v)
    elif stage == "workspace":
        v["sample"] = dict(SAMPLE_CHOICE)
        acts = [a for a in out.get("actions") or [] if isinstance(a, dict)]
        if acts and acts[0].get("kind") == "sample" and acts[0].get("primary"):   # APPGAP3 (d6): the start answer's order
            v["sample"].update(first=True, primary=True)
        else:
            v["sample"]["apart"] = SAMPLE_APART
    return v


def _gap_view(out: dict, v: dict) -> None:
    """TBL1: the start answer's table_gap and sql_endpoint_sync as the page draws them (the engine's sentences, at most
    a few), and its Sync SQL endpoint action as one more button, which sends Check again with sync_sql_endpoint."""
    gap = out.get("table_gap") if isinstance(out.get("table_gap"), dict) else None
    if gap:
        v["table_gap"] = {"state": str(gap.get("state") or ""), "words": [str(x)[:1200] for x in gap.get("words") or []][:4]}
    synced = out.get("sql_endpoint_sync") if isinstance(out.get("sql_endpoint_sync"), dict) else None
    if synced:
        v["sql_endpoint_sync"] = {k: str(synced[k])[:600] for k in ("state", "words", "error", "kind", "hint") if synced.get(k)}
    for a in out.get("actions") or []:
        if isinstance(a, dict) and isinstance(a.get("arguments"), dict) and a["arguments"].get(SYNC_ARG) is True:
            args = _args(a["arguments"])
            if args and args.get(SYNC_ARG):
                v.setdefault("buttons", []).append({"label": str(a.get("label") or "Sync SQL endpoint"),
                                                    "hint": str(a.get("hint") or "")[:300], "arguments": args})
            break


DOC_ITEMS = 20                                        # document_links.MAX_COUNTED: a Check counts no more


def document_links_view(d) -> dict | None:
    """APDL1: the start tool's `document_links` on Check (document_links.check_view) as the page draws it: the engine's
    sentences as text, at most DOC_ITEMS links, nothing to tap. Accept is only in the Krusgraph item's Decide step in
    Fabric, so no link here carries a button or an argument the page could send back. None without a link (one
    schema, the sample shop): the page then draws nothing, not an empty box."""
    if not isinstance(d, dict) or not isinstance(d.get("items"), list) or not d["items"]:
        return None
    items = []
    for m in d["items"][:DOC_ITEMS]:
        if not isinstance(m, dict):
            continue
        x = {k: str(m.get(k) or "")[:600] for k in ("id", "rule", "rule_name", "documents", "offer", "offer_words", "line")}
        if x["offer"] not in ("accept", "finding", "not_counted"):
            continue
        for k in ("bridge", "said"):
            if m.get(k):
                x[k] = str(m[k])[:600]
        x["counts"] = [str(e)[:600] for e in m.get("counts") or []][:12]
        per = m.get("companies") if isinstance(m.get("companies"), dict) else None
        if per and per.get("lines"):
            x["companies"] = {"column": str(per.get("column") or "")[:60], "rule_words": str(per.get("rule_words") or "")[:300],
                              "lines": [{"text": str(ln.get("text") or "")[:600], "below": bool(ln.get("below"))}
                                        for ln in per["lines"][:21] if isinstance(ln, dict)]}
        items.append(x)
    if not items:
        return None
    return {k: str(d.get(k) or "")[:600] for k in ("line", "wording", "where", "note")} | {"items": items}


def _decided_head(item: str) -> str:
    """APFIX2: how start_flow._decided_line begins the line of a decision on this item ("a.b_id → b: "), so the line
    of a decision that has its own card can be left out of the list under the cards."""
    from .start_flow import ARROW, MATCH
    if item.startswith(MATCH):
        return f"Match {item[len(MATCH):].replace('>', f' {ARROW} ')}: "
    m = item[4:] if item.startswith("rel:") else item
    return f"{m.replace('>', f' {ARROW} ')}: "


def _sample_view(out: dict, v: dict) -> None:
    """APSAMPLE1: what the page shows of a start answer on the synthetic shop: its mode, the sample's own line, and on
    the dry run the three items it names with one line each (the start tool's own dry run on the shop). Create is not
    offered: the shop's Next: Create is a start step this page does not serve (SAMPLE_STEPS)."""
    found = out.get("found") if isinstance(out.get("found"), dict) else {}
    v["mode"] = "sample"
    v["sample_line"] = SAMPLE_LINE
    skipped = out.get("skipped") if isinstance(out.get("skipped"), dict) else {}
    if v.get("stage") == "check" and skipped.get("line"):   # APPGAP3 (d7): the steps the sample skips, said once
        v["skipped_line"] = str(skipped["line"])[:400]
    if v.get("stage") == "dry_run":
        v["dry_runs"] = [{"name": str(x.get("name") or ""), "line": str(x.get("line") or "")}
                         for x in found.get("dry_runs") or [] if isinstance(x, dict)][:10]
        if found.get("decided"):
            v["decided"] = [str(x) for x in found["decided"]][:20]
        if v["dry_runs"]:                             # FD1: "Use it in Foundry" on the shop, marked as the sample
            from .foundry_step import for_sample
            v["foundry"] = for_sample()


def _schema_choices(v: dict) -> None:
    """AP2b (finding 2): the schema choices with the Model editor's rules (W1: workload_api.system_schema and
    krusgraph_schema, the words of sourceWords.ts): system schemas left out, the source schemas first, Krusgraph's own
    after them, labelled and never suggested. A combined chip ("dbo+gold+krusgraph+silver") that mixes Krusgraph's own
    output with sources is not offered; the source schemas together are, under the start tool's own rule for that chip
    (SM5: two to four schemas with tables, server._start_options). A schema is still planned by name if typed."""
    from .multi_schema import SEP, parts
    from .workload_api import OWN_SCHEMA_WORDS, krusgraph_schema, system_schema
    src, own, combos = [], [], []
    for ch in v["choices"]:
        names = parts(ch["arguments"].get("schema") or ch["label"])
        if not names or any(system_schema(n) for n in names):
            continue
        kinds = [krusgraph_schema(n) for n in names]
        if len(names) > 1:
            if not any(kinds):
                combos.append(ch)
            continue
        if kinds[0]:
            ch = {k: x for k, x in ch.items() if k != "selected"}
            ch["hint"] = ", ".join(x for x in (ch.get("hint"), OWN_SCHEMA_WORDS[kinds[0]]) if x)
            ch["own"] = kinds[0]
            own.append(ch)
        else:
            src.append(ch)
    full = [ch for ch in src if not ch.get("disabled")]
    if own and not combos and 2 <= len(full) <= 4:
        c = v.get("chosen") or {}
        n = sum(int(w[0]) for w in (str(ch.get("hint") or "").split() for ch in full) if w and w[0].isdigit())
        combos.append({"label": SEP.join(ch["label"] for ch in full), "hint": f"{n} tables, one plan",
                       "arguments": {"workspace": c.get("workspace"), "source": c.get("source"),
                                     "schema": SEP.join(ch["label"] for ch in full), "step": "check"}})
    if own and len(full) == 1 and not any(ch.get("selected") for ch in src):
        full[0]["selected"] = True                     # the one source schema with tables, suggested as the editor does
        full[0]["hint"] = ", ".join(x for x in (full[0].get("hint"), "suggested") if x)
    dropped = {str(b.get("arguments", {}).get("schema")) for b in own}
    if any(str(b.get("arguments", {}).get("schema")) in dropped for b in v.get("buttons") or []):
        v["buttons"] = [b for b in v["buttons"] if str(b.get("arguments", {}).get("schema")) not in dropped]
        c = v.get("chosen") or {}
        v["say"] = f"Which schema in {c.get('source')} shall I read?"        # not "I picked it": Krusgraph's own output
    v["choices"] = src + combos + own
    if own:
        v["own_line"] = ("Listed last, as Krusgraph's own output: " + ", ".join(ch["label"] for ch in own)
                         + ". Read one only to see what Krusgraph wrote.")


TILE_LINES = (("checks", re.compile(r"^\d+ of \d+ checks hold\.$")),
              ("doubled_totals", re.compile(r"^(\d+ header amounts? would count twice|No total counts twice)\.$")))


def _not_on_a_tile(lines: list[str], counts: dict) -> list[str]:
    """APPOL3: the check's card draws its counts as tiles ("40 of 41 checks hold against the rows", "3 totals would count
    twice"); the start tool's lines that say the same count again right under them are left out of the card. A line is
    dropped only when its tile is drawn (the count is in `counts`); every other line stays, and the start tool's own
    answer is unchanged."""
    return [x for x in lines if not any(k in counts and rx.match(x) for k, rx in TILE_LINES)]


def _table_count(v: dict) -> None:
    """AP2b (finding 3): the check's tile said "13 tables read" while the map said 17: the start tool counts the tables
    with a key (one review item each), the map lists every table read. The tiles and the sentence now count every
    table the map has, and one line names the tables without a key and why."""
    tables = (v.get("map") or {}).get("tables") or []
    counts = v.get("counts") or {}
    keyed = counts.get("tables")
    if not tables or not isinstance(keyed, int) or len(tables) <= keyed:
        return
    total = len(tables)
    bare = [str(t.get("name")) for t in tables if not t.get("key")]
    counts["tables"], counts["keyed"] = total, keyed
    head = f"{keyed} tables, "
    if v.get("say", "").startswith(head):
        v["say"] = f"{total} tables, " + v["say"][len(head):]
    shown = ", ".join(bare[:8]) + (f" and {len(bare) - 8} more" if len(bare) > 8 else "")
    n = len(bare) or total - keyed
    one = n == 1
    line = (f"{keyed} of the {total} tables have a key the rules could prove; {n} {'has' if one else 'have'} none"
            + (f" ({shown})" if bare else "") + f", so no link can point at {'it' if one else 'them'} and no key of {'its' if one else 'theirs'} is "
            "counted.")
    v["lines"] = [line] + list(v.get("lines") or [])


def closing_line(sid: str) -> str:
    """AP2b (finding 5): the Builder's closing words after the check: what this session wrote to Fabric. APPOL4 (3): while
    it wrote nothing there are no closing words: the head says when /app writes (HEADER), on every screen."""
    from .guided_build import BUILDS
    made = [i for i in ((BUILDS.get(sid) or {}).get("created") or []) if isinstance(i, dict)] if sid else []
    if not made:
        return ""
    names = ", ".join(str(i.get("name") or i.get("type") or "an item") for i in made[:6]) + (" and more" if len(made) > 6 else "")
    return (f"In this session Create wrote {len(made)} {'item' if len(made) == 1 else 'items'} to Fabric, after your "
            f"confirm: {names}. The check, Decide and the dry run only read.")


def run_start(tokens: SessionTokens, args: dict) -> dict:
    """The `start` tool, as the MCP connector registers it (instrumented, guarded), with the session's tokens."""
    from . import server
    with server.workload_tokens(tokens):
        return json.loads(server.start(**args))


# ------------------------------------------------------------------ the page ---------------------------------------

def page_html(name: str = "") -> str:
    """The chat column. The mascots' first lines are the coach's own (coach.LINE), passed as data, never as script."""
    from . import coach
    from .pages import _shell, asset_version
    lines = {"hello": coach.LINE["data"], "read": coach.LINE["read"], "check": coach.LINE["check"], "next": NEXT_LINE,
             "nothing": NOTHING_WRITTEN, "reads": READS, "error": coach.LINE["error"], "names": coach.NAMES,
             "decide": coach.LINE["decide"], "build": coach.LINE["build"], "dry_run": coach.LINE["dry_run"],
             "since": "Since last time. I read what you built, by rules: the pipeline's runs, the health check, "
                      "verify_build and the source against the plan. Nothing is changed while I read.",
             "fresh": "Or start something new: pick a workspace and the lakehouse your tables are in.",
             # APSAMPLE1: the synthetic shop's words (the mode pill, the busy line, Onto's line on the way in)
             "sample": SAMPLE_LINE,
             "sample_in": "The sample shop: invented tables of a small shop, on the same path as your own data. "
                          "I read nothing from your Fabric.",
             "sample_read": "Reading the sample shop. It is not your Fabric; nothing there is read.",
             "sample_dry": "Preparing the dry run on the sample shop"}
    lines.update({"nothing": "", "build": BUILD_LINE, "dry_run": DRY_RUN_LINE})      # APPOL4 (3): the promise once, in the head
    who = f"Signed in as {html.escape(name[:80])}. " if name else "Signed in. "
    body = f"""<section class="wrap app-wrap" aria-labelledby="app-h">
  <div class="app-chat">
    <div class="app-head">
      <span class="app-fig" data-mascot="onto" data-pose="rest" data-label=""></span>
      <div class="app-title"><h1 id="app-h">Your data, step by step</h1>
        <div class="app-phase-row"><span class="app-phase" id="app-phase" data-phase="draft"><span class="visually-hidden">Status: </span><span class="app-phase-w">Draft</span></span>
          <span class="app-mode" id="app-mode" data-mode="fabric"><span class="visually-hidden">Data: </span><span class="app-mode-w">Your Fabric</span></span></div>
        <p class="muted tiny">{who}{HEADER}</p></div>
      <form method="post" action="{LOGOUT}" class="app-out"><button type="submit" class="btn ghost small">Sign out</button></form>
    </div>
    <ol class="app-log" id="app-log" aria-live="polite" aria-relevant="additions" aria-label="Conversation"></ol>
    <div class="app-input" id="app-input" aria-label="Your answer" role="group"></div>
    <form class="app-say" id="app-say" hidden><label for="app-say-t">Or type a choice</label>
      <div class="app-say-row"><input id="app-say-t" type="text" autocomplete="off" spellcheck="false" enterkeyhint="send"><button type="submit" class="app-chip">Send</button></div>
      <p class="muted tiny app-say-note" role="status"></p></form>
  </div>
  <noscript><p class="muted">This page needs JavaScript for its buttons.</p></noscript>
</section>
<script type="application/json" id="app-lines">{json.dumps(lines, ensure_ascii=False).replace("<", "\\u003c")}</script>
<script src="/static/app.js?v={asset_version()}" defer></script>
<script src="/static/app_say.js?v={asset_version()}" defer></script>"""
    head = f'<link rel="stylesheet" href="/static/app.css?v={asset_version()}">'
    from .guided_agent import page_parts as agent_parts
    agent = agent_parts()                    # VL6: None while KRUSGRAPH_AGENT_PANE is off, and the page is as before
    if agent is not None:
        body = body.replace('\n  <noscript>', "\n" + agent["body"] + '\n  <noscript>', 1) + agent["script"]
        head += agent["head"]
    from .guided_handoff import page_parts as handoff_parts
    handoff = handoff_parts()                # APLLM2: None while KRUSGRAPH_APP_HANDOFF is off, and the page is as before
    if handoff is not None:
        body = body.replace('\n  <noscript>', "\n" + handoff["body"] + '\n  <noscript>', 1) + handoff["script"]
        head += handoff["head"]
    from .guided_drafts import page_parts as drafts_parts
    drafts = drafts_parts()                  # APPDL1: None while KRUSGRAPH_APP_DOWNLOADS is off, and the page is as before
    if drafts is not None:
        body = body.replace('\n  <noscript>', "\n" + drafts["body"] + '\n  <noscript>', 1) + drafts["script"]
        head += drafts["head"]
    from .guided_ossie import page_parts as ossie_parts
    ossie = ossie_parts()                    # OSSIE2: None while KRUSGRAPH_APP_OSSIE is off, and the page is as before
    if ossie is not None:
        body = body.replace('\n  <noscript>', "\n" + ossie["body"] + '\n  <noscript>', 1) + ossie["script"]
        head += ossie["head"]
    from .build_all import page_parts as build_parts
    build = build_parts()                    # BLD1: None while KRUSGRAPH_BUILD_ALL is off, and the page is as before
    if build is not None:
        body = body.replace('\n  <noscript>', "\n" + build["body"] + '\n  <noscript>', 1) + build["script"]
        head += build["head"]
    from .guided_studio import page_parts
    studio = page_parts()                    # VL4c: None while KRUSGRAPH_STUDIO_VIEW is off, and the page is as before
    if studio is not None:
        body = body.replace('\n  <noscript>', "\n" + studio["body"] + '\n  <noscript>', 1) + studio["script"]
        head += studio["head"]
    from .guided_cleanup import page_parts as cleanup_parts
    cleanup = cleanup_parts()                # SWV1: None while KRUSGRAPH_SWEEP is off, and the page is as before
    if cleanup is not None:
        body = body.replace('\n  <noscript>', "\n" + cleanup["body"] + '\n  <noscript>', 1) + cleanup["script"]
        head += cleanup["head"]
    from .guided_audit import page_parts as audit_parts
    audit = audit_parts()                    # AUD1: None while KRUSGRAPH_AUDIT is off, and the page is as before
    if audit is not None:
        # SWALL2: the page opens on the audit, so with KRUSGRAPH_SWEEP on too the Clean up view stays below it
        before = "\n" + cleanup["body"] if cleanup is not None else "\n  <noscript>"
        body = body.replace(before, "\n" + audit["body"] + before, 1) + audit["script"]
        head += audit["head"]
    from .guided_outside import page_parts as outside_parts
    outside = outside_parts()                # DBSTART1: None while KRUSGRAPH_OUTSIDE_FABRIC is off, and the page is as before
    if outside is not None:
        body = body.replace('\n  <noscript>', "\n" + outside["body"] + '\n  <noscript>', 1) + outside["script"]
        head += outside["head"]
    from .guided_clean import apply as clean     # CLEAN1: the page itself while KRUSGRAPH_APP_CLEAN is off
    return clean(_shell("Your data, step by step — {{PRODUCT}}", "A guided path through your Fabric data.", body, page="app",
                        nav="", noindex=True, head=head), name)


def message_html(title: str, text: str, again: bool = True, detail: str = "") -> str:
    """A short page; `detail` (APCONS1: Entra's answer, plain text) goes under the text, escaped."""
    from .pages import _shell
    link = f'<div class="ctas"><a class="btn primary" href="{LOGIN}">Sign in again</a></div>' if again else ""
    extra = f'<p class="muted"><code>{html.escape(detail[:300])}</code></p>' if detail else ""
    body = (f'<section class="wrap app-wrap"><div class="app-chat app-note"><h1>{html.escape(title)}</h1>'
            f'<p class="lede">{html.escape(text)}</p>{extra}{link}</div></section>')
    return _shell(f"{title} — {{{{PRODUCT}}}}", title, body, page="app", nav="", noindex=True,
                  head='<link rel="stylesheet" href="/static/app.css">')


# APCONS1: why Entra stopped a sign-in to /app, read from its error and error_description (the AADSTS codes), and the
# page that says so. "admin_consent": the n80 codes (registration_flow.needs_admin_consent: consent_required,
# AADSTS65001, AADSTS90094, AADSTS90095, AADSTS65004); "declined": access_denied without them (the person chose Cancel,
# or the approval was declined); "interaction": interaction_required without them (a step Entra could not ask for
# here). Anything else keeps the plain "Sign-in stopped", now with Entra's answer under it. The words and the note for
# the admin are the MCP sign-in's (registration_flow.admin_consent_html), with the consent link for /app's own app
# registration (its EntraConfig's client id, never a tenant id: the link goes to /organizations).
class EntraAnswer(TokenError):
    """APCONS1: Entra refused the token request; str() is the error code alone, as the TokenError before it was."""

    def __init__(self, error: str, description: str = "") -> None:
        super().__init__(error)
        self.error, self.description = error, description


def entra_answer_of(e: "EntraAnswer") -> str:
    from .registration_flow import entra_answer
    return entra_answer(e.error, e.description)


def consent_help_kind(error: str, description: str = "") -> str | None:
    from .registration_flow import needs_admin_consent
    if needs_admin_consent(error, description):
        return "admin_consent"
    return {"access_denied": "declined", "interaction_required": "interaction"}.get(error)


def consent_help_html(kind: str, answer: str, client_id: str | None = None) -> str:
    from .pages import _shell, admin_note, _vars
    from .registration_flow import admin_consent_html
    product = _vars()["PRODUCT"]
    p = html.escape(product)
    heading = lede = None
    if kind == "declined":
        heading = "The sign-in was cancelled or declined"
        lede = (f"Microsoft Entra answered that the sign-in was cancelled, or that the approval was declined. If you chose "
                f"Cancel or closed Microsoft’s page, sign in again. If your organisation does not let people approve apps "
                f"themselves, an administrator of your organisation’s Microsoft Entra tenant approves {p} once for "
                f"everyone (admin consent). Nothing was shared.")
    elif kind == "interaction":
        heading = "Microsoft Entra needs one more step"
        lede = (f"Microsoft Entra could not finish the sign-in without a step it could not ask for here, for example a "
                f"further sign-in step your organisation requires, or an approval. Sign in again and follow Microsoft’s "
                f"steps; if it stops again, an administrator of your organisation’s Microsoft Entra tenant can approve "
                f"{p} once for everyone (admin consent). Nothing was shared.")
    ctas = (f'<a class="btn primary" href="{LOGIN}">Sign in again</a>'
            '<a class="btn secondary" href="/">Back to the home page</a>')
    inner = admin_consent_html(product, answer, "sign in again here.", ctas, note=admin_note(client_id),
                               heading=heading, lede=lede)
    body = f'<section class="wrap app-wrap"><div class="app-chat app-note app-consent">{inner}</div></section>'
    title = "Approval needed" if kind == "admin_consent" else "Sign-in stopped"
    return _shell(f"{title} — {{{{PRODUCT}}}}", title, body, page="app", nav="", noindex=True,
                  head='<link rel="stylesheet" href="/static/app.css">')


# ------------------------------------------------------------------ the routes -------------------------------------

def callback_url(cfg) -> str:
    p = urlsplit(cfg.public_url)
    return f"{p.scheme}://{p.netloc}{CALLBACK}"


def page_headers() -> dict:
    """The site's page headers (server.build_app's PAGE_HEADERS), so a 404 here is byte for byte the site's."""
    from .pages import THEME_HASH
    return {"Content-Security-Policy": "default-src 'self'; script-src 'self' " + THEME_HASH + "; style-src 'self' 'unsafe-inline'; "
                                       "img-src 'self' data:; font-src 'self'; connect-src 'self'; frame-ancestors 'none'; "
                                       "base-uri 'self'; form-action 'self'",
            "X-Content-Type-Options": "nosniff", "Referrer-Policy": "strict-origin-when-cross-origin"}


class App:
    def __init__(self, cfg, validator, obo, entra_post=None, run=None) -> None:
        from .limits import Limiter, parse
        self.cfg, self.validator, self.obo = cfg, validator, obo
        self._post = entra_post
        self.run = run or run_start
        self.sign_in_limit = Limiter(parse("30/minute,300/hour"), [])        # per network
        self.step_limit = Limiter(parse("60/minute,1200/hour"), [])          # per person (SEC2: _person), as the ones below
        self.build_limit = Limiter(parse("120/minute,2400/hour"), [])        # per session; Create's progress is polled
        self.care_limit = Limiter(parse("60/minute,600/hour"), [])           # per session; AP3's reports read a lot
        self.studio_limit = Limiter(parse("60/minute,1200/hour"), [])        # per session; VL4b: reads memory only
        self.agent_limit = Limiter(parse("20/minute,200/hour"), [])          # per session; VL6: each question reaches Fabric
        self.admin_limit = Limiter(parse("60/minute,600/hour"), [])          # per session; TENANT1: the admin page
        self.org_limit = Limiter([], parse(os.environ.get(ORG_RATE_ENV, "").strip() or ORG_RATE))    # APOPEN1: per tenant
        self.inflight = InFlight(_cap(INFLIGHT_TENANT_ENV, INFLIGHT_TENANT), _cap(INFLIGHT_TOTAL_ENV, INFLIGHT_TOTAL))

    # -- what every route checks first
    def on(self) -> bool:
        if self.cfg is None:
            return False
        if allowed_tenants() or open_to_all() or known_tenants(self.cfg):
            return True
        from .marketplace import enabled as marketplace_on       # APOPEN1: a subscriber gets in with the switch off
        return marketplace_on()

    def session(self, request) -> dict | None:
        sid = request.cookies.get(SESSION_COOKIE) or ""
        if not TOKEN_RE.fullmatch(sid):
            return None
        s = SESSIONS.get(_digest(sid))
        if s is None:
            return None
        from .tenant_access import blocked
        if blocked(s["tid"]):                           # SEC3: the emergency block (KRUSGRAPH_BLOCKED_TENANTS) ends it now
            SESSIONS.drop(_digest(sid))
            log("session_ended", reason="blocked")
            return None
        if not admitted(s["tid"], self.cfg):                     # the list or the switch changed after the sign-in: the session ends
            SESSIONS.drop(_digest(sid))
            return None
        return s

    @staticmethod
    def _gate(s: dict, act: str, kinds=()):
        """APMKT1, SEC3: the billing gate of one write action, handed to the action (guided_build, guided_care,
        guided_lakehouses), which calls it after its own checks and just before its first write to Fabric. A tenant not
        on the list goes through write_refusal then (the first allowed write starts the organisation's trial), so a
        confirm that fails its own checks starts nothing; a refusal raises WriteRefused, answered with 402 as the
        workload answers kind upgrade, and nothing behind it runs."""
        def gate() -> None:
            from . import app_subscribe as S, app_trial, billing
            S.forget(s["tid"])                                           # APBUY1: the cached entitlement is dropped first
            if not billing.enabled() and app_trial.allows(s["tid"]):     # APBUY1: the organisation's trial from /app
                return
            refusal = write_refusal(s["tid"], s.get("oid"), kinds)
            if refusal is None:
                return
            log("create_refused", reason="billing", action=act)
            raise WriteRefused(S.with_step({k: refusal[k] for k in ("error", "kind", "hint", "upgrade_url", "trial_ends", "days_left")
                                            if refusal.get(k) not in (None, "")}, s["tid"]))
        return gate

    @staticmethod
    def _kinds(sid: str, act: str, data: dict) -> tuple:
        """APOPEN1: the item kinds a build write would build, for its gate: one item's Create names its kind; Create's
        confirm builds every item of this session's last dry run (the one the confirm must match, or nothing is
        written and the gate is never asked). The shortcuts have no item kind (create_backend's licence, as /build)."""
        if act == "create":
            return (data["kind"],) if isinstance(data.get("kind"), str) else ()
        if act == "confirm":
            from .guided_build import BUILDS
            dry = (BUILDS.get(sid) or {}).get("dry") or {}
            return tuple(str(x.get("kind")) for x in dry.get("items") or [] if isinstance(x, dict))
        return ()

    @staticmethod
    def not_found(request):
        """Exactly the site's 404 (server.build_app's handler), so the page cannot be told apart from no page."""
        from starlette.responses import HTMLResponse, PlainTextResponse
        if request.method in ("GET", "HEAD") and "text/html" in request.headers.get("accept", ""):
            from .pages import not_found_html
            return HTMLResponse(not_found_html(request.url.path), status_code=404, headers={"X-Robots-Tag": "noindex", **page_headers()})
        return PlainTextResponse("not found", status_code=404)

    @staticmethod
    def _headers() -> dict:
        return {**page_headers(), "Cache-Control": "no-store", "Pragma": "no-cache", "X-Robots-Tag": "noindex, nofollow",
                "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY"}

    def _html(self, body: str, status: int = 200, cookies=(), delete=()):
        from starlette.responses import HTMLResponse
        resp = HTMLResponse(body, status_code=status, headers=self._headers())
        self._cookies(resp, cookies, delete)
        return resp

    def _redirect(self, url: str, status: int = 302, cookies=(), delete=()):
        from starlette.responses import RedirectResponse
        resp = RedirectResponse(url, status_code=status, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
                                                                  "X-Robots-Tag": "noindex, nofollow"})
        self._cookies(resp, cookies, delete)
        return resp

    @staticmethod
    def _cookies(resp, cookies, delete) -> None:
        for name, value, age in cookies:
            resp.set_cookie(name, value, max_age=age, path="/", secure=True, httponly=True, samesite="lax")
        for name in delete:
            resp.delete_cookie(name, path="/", secure=True, httponly=True, samesite="lax")

    @staticmethod
    def _same_origin(request) -> bool:
        """A state-changing request must come from this site's own page: the Origin header, when sent, names this
        host (SameSite=Lax already keeps the cookie off a cross-site POST; this is the second lock)."""
        origin = request.headers.get("origin")
        if origin is None:
            return request.headers.get("sec-fetch-site", "same-origin") in ("same-origin", "none")
        host = request.headers.get("host", "")
        return bool(host) and urlsplit(origin).netloc == host

    # -- Entra
    def _entra_post(self, data: dict) -> dict:
        url = f"{AUTHORITY}/{_authority_tenant()}/oauth2/v2.0/token"
        if self._post is not None:
            return self._post(url, data)
        import requests
        try:
            r = requests.post(url, data=data, timeout=15)
        except requests.RequestException as e:
            raise TokenError(f"Microsoft Entra could not be reached ({type(e).__name__})") from e
        body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        if r.status_code != 200 or not isinstance(body, dict) or not body.get("access_token"):
            body = body if isinstance(body, dict) else {}
            raise EntraAnswer(str(body.get("error") or f"http_{r.status_code}"), str(body.get("error_description") or ""))
        return body

    def _redeem(self, code: str, verifier: str) -> dict:
        data = {"client_id": self.cfg.client_id, "grant_type": "authorization_code", "code": code,
                "redirect_uri": callback_url(self.cfg), "code_verifier": verifier, "scope": self.cfg.scope}
        try:
            return self._entra_post({**data, "client_secret": self.cfg.secret()})
        except TokenError as e:                                 # a secret rotated in Key Vault: read it again once
            if getattr(self.cfg, "secret_reader", None) is None or not any(
                    c in str(e) for c in ("AADSTS7000215", "AADSTS7000222", "invalid_client")):
                raise
            return self._entra_post({**data, "client_secret": self.cfg.secret(refresh=True)})

    def _limited(self, limiter, key: str) -> bool:
        return limiter.check(key, None) is not None

    def _over(self, limiter, s: dict) -> dict | None:
        """SEC2 and APOPEN1: None when this call may go on, else the rate_limited answer in the MCP tools' shape
        (limits.answer: error, kind, retry_after, hint). The person's bucket of this endpoint first, then the
        organisation's bucket that every /app API call of the tenant shares."""
        from .limits import answer
        hit = limiter.check(self._person(s), None)
        if hit is None:
            hit = self.org_limit.check(None, s.get("tid"))
        return None if hit is None else answer(hit)

    @staticmethod
    def _tenant_of(request) -> str | None:
        """APOPEN1: the tenant of the request's session, without ending or changing it (the endpoint's own session()
        does that), for the calls-in-flight cap; None without a session, which the endpoint answers 401 at once."""
        sid = request.cookies.get(SESSION_COOKIE) or ""
        s = SESSIONS.get(_digest(sid)) if TOKEN_RE.fullmatch(sid) else None
        return str(s.get("tid") or "") or None if s else None

    @staticmethod
    def _person(s: dict) -> str:
        """SEC2: the key of a session's rate limits: the person (the digest of tenant and object id), so a second
        sign-in of the same person shares the first one's buckets; the token's digest when a session names no one."""
        return str(s.get("who") or "") or _digest(s["token"])[:24]

    # -- the endpoints
    def page(self, request):
        if not self.on():
            return self.not_found(request)
        s = self.session(request)
        if s is None:
            return self._redirect(LOGIN)
        from .app_subscribe import with_plan                     # APBUY1: the trial's line, in the page, no request
        return self._html(with_plan(page_html(s.get("name") or ""), s.get("tid")))

    def login(self, request):
        if not self.on():
            return self.not_found(request)
        from .registration_flow import client_ip
        if self._limited(self.sign_in_limit, client_ip(request)):
            return self._html(message_html("Too many sign-ins", "Wait a minute and try again.", False), 429)
        if self.session(request) is not None:
            return self._redirect(PATH)
        state, verifier, nonce = secrets.token_urlsafe(32), secrets.token_urlsafe(64), secrets.token_urlsafe(32)
        TXNS.put(state, {"verifier": verifier, "nonce": _digest(nonce)}, time.time() + TXN_TTL)
        url = f"{AUTHORITY}/{_authority_tenant()}/oauth2/v2.0/authorize?" + urlencode({
            "client_id": self.cfg.client_id, "response_type": "code", "redirect_uri": callback_url(self.cfg),
            "response_mode": "query", "scope": self.cfg.scope, "state": state, "prompt": "select_account",
            "code_challenge": s256(verifier), "code_challenge_method": "S256"})
        return self._redirect(url, cookies=[(FLOW_COOKIE, nonce, TXN_TTL)])

    def callback(self, request):
        if not self.on():
            return self.not_found(request)
        from .registration_flow import client_ip
        if self._limited(self.sign_in_limit, client_ip(request)):
            return self._html(message_html("Too many sign-ins", "Wait a minute and try again.", False), 429)
        q = request.query_params
        state = q.get("state", "")
        txn = TXNS.take(state) if TOKEN_RE.fullmatch(state) else None
        if not txn:
            return self._html(message_html("This sign-in has expired", "Start it again."), 400, delete=[FLOW_COOKIE])
        nonce = request.cookies.get(FLOW_COOKIE) or ""
        if not nonce or not hmac.compare_digest(_digest(nonce), txn["nonce"]):
            log("refused", reason="other_browser")
            return self._html(message_html("This sign-in was started in another browser", "Start it again here."), 403,
                              delete=[FLOW_COOKIE])
        if q.get("error"):
            from .registration_flow import entra_answer
            error, description = str(q.get("error"))[:200], str(q.get("error_description") or "")
            answer = entra_answer(error, description)
            kind = consent_help_kind(error, description)          # APCONS1: why Entra stopped, in plain words
            log("refused", reason="entra_error", kind=kind)
            if kind:
                return self._html(consent_help_html(kind, answer, self.cfg.client_id), 400, delete=[FLOW_COOKIE])
            return self._html(message_html("Sign-in stopped", "Microsoft Entra did not complete the sign-in.", detail=answer),
                              400, delete=[FLOW_COOKIE])
        try:
            tokens = self._redeem(q.get("code", ""), txn["verifier"])
            claims = self.validator.validate(tokens["access_token"])
        except TenantNotAllowed:
            log("refused", reason="tenant")
            return self.not_found(request)
        except EntraAnswer as e:                               # APCONS1: the code redemption refused for want of consent
            kind = consent_help_kind(e.error, e.description)
            log("refused", reason="token", kind=kind)
            if kind == "admin_consent":
                return self._html(consent_help_html(kind, entra_answer_of(e), self.cfg.client_id), 403, delete=[FLOW_COOKIE])
            return self._html(message_html("Sign-in stopped", "The sign-in could not be completed."), 403,
                              delete=[FLOW_COOKIE])
        except (TokenError, KeyError, TypeError):
            log("refused", reason="token")
            return self._html(message_html("Sign-in stopped", "The sign-in could not be completed."), 403,
                              delete=[FLOW_COOKIE])
        tid = str(claims.get("tid") or "").lower()
        via = admitted(tid, self.cfg) if claims.get("oid") else ""
        if not via:                                     # APMKT1: the list, or any work account with KRUSGRAPH_APP_OPEN on
            log("refused", reason="tenant")
            resp = self.not_found(request)
            self._cookies(resp, (), [FLOW_COOKIE])
            return resp
        from . import onboarding_funnel as _onboarding
        if _onboarding.enabled():                        # ONB1: the tenant's first sign-in (a day, never who)
            _onboarding.note(tid, "sign_in")
        from . import org_log as _org_log                # ORGLOG1: the organisation's row (nothing with the switch off)
        _org_log.signed_in(tid, claims["oid"])
        now = time.time()
        until = min(float(claims.get("exp") or now) - 60, now + SESSION_TTL)
        if until <= now:
            return self._html(message_html("Sign-in stopped", "The sign-in has already expired."), 403, delete=[FLOW_COOKIE])
        sid = secrets.token_urlsafe(32)
        from .flow_state import who_of
        from .workload_api import who as who_named
        one_person(who_of({"oid": str(claims["oid"]), "tid": tid}, None))     # SEC2: at most PERSON_SESSIONS each
        SESSIONS.put(_digest(sid), {"token": tokens["access_token"], "tid": tid,
                                    "who": who_of({"oid": str(claims["oid"]), "tid": tid}, None),
                                    "name": str(claims.get("name") or "")[:80],
                                    "oid": str(claims["oid"]).lower(),          # TENANT1: KRUSGRAPH_APP_ADMINS
                                    "actor": who_named(claims)}, until)         # TENANT1: the audit row's "who"
        log("signed_in", via=via)
        from .app_subscribe import after_sign_in                 # APBUY1: back to a dry run that waits for this person
        back = after_sign_in((SESSIONS.get(_digest(sid)) or {}).get("who", ""))
        return self._redirect(back, cookies=[(SESSION_COOKIE, sid, int(until - now))], delete=[FLOW_COOKIE])

    def logout(self, request):
        if not self.on():
            return self.not_found(request)
        if not self._same_origin(request):
            from starlette.responses import PlainTextResponse
            return PlainTextResponse("forbidden", status_code=403)
        sid = request.cookies.get(SESSION_COOKIE) or ""
        if TOKEN_RE.fullmatch(sid):
            SESSIONS.drop(_digest(sid))
        return self._redirect("/", status=303, delete=[SESSION_COOKIE])

    def step(self, request, body: bytes):
        """POST /app/api/step {workspace?, source?, schema?, step?, text?}: one `start` call with the session's tokens,
        as view() trims it. `text` is a typed name for the current choice, resolved by match_choice."""
        from starlette.responses import JSONResponse
        nostore = {"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"}

        def answer(payload: dict, status: int = 200):
            return JSONResponse(payload, status_code=status, headers=nostore)
        if not self.on():
            return self.not_found(request)
        if not self._same_origin(request) or not request.headers.get("content-type", "").startswith("application/json"):
            return answer({"error": "This address takes JSON from Krusgraph's own page.", "kind": "bad_request"}, 403)
        s = self.session(request)
        if s is None:
            return answer({"error": "Sign in first.", "kind": "sign_in", "login": LOGIN}, 401)
        if (hit := self._over(self.step_limit, s)) is not None:
            return answer(hit, 429)
        try:
            data = json.loads(body[:MAX_BODY]) if len(body) <= MAX_BODY else None
        except ValueError:
            data = None
        if not isinstance(data, dict):
            return answer({"error": "The step is not readable.", "kind": "bad_request"}, 400)
        step = str(data.get("step") or "").strip().lower()
        sid = _digest(request.cookies.get(SESSION_COOKIE) or "")
        if "sample" in data:                                  # APSAMPLE1: the synthetic shop, never your Fabric
            return answer(*self._sample_step(s, sid, data, step))
        if step and isinstance(LAST.get(sid), dict) and LAST.get(sid).get("sample"):
            LAST.drop(sid)                                    # left the sample: a reload no longer offers to go back to it
        from .studio_sample import drop as studio_sample_drop
        studio_sample_drop(sid)                               # APPGAP1: the map no longer shows the shop
        from . import build_path
        if step == build_path.STEP and build_path.on():       # DBTC1: routes to a draft; reads and creates nothing
            log("build_path", path=data.get("path") if data.get("path") in build_path.PATHS else None)
            return answer(build_path.answer(data))
        if step not in READ_STEPS:
            return answer({"error": "The dry run and Create have their own address on this page (/app/api/build).",
                           "kind": "wrong_step"}, 400)
        args = {k: str(data[k]).strip()[:NAME_MAX] for k in ("workspace", "source", "schema")
                if isinstance(data.get(k), str) and data[k].strip()}
        from .guided_lakehouses import schema_count_error
        if (too := schema_count_error(args.get("schema"))) is not None:      # MLAPP1: SM5's two to four, one plan
            return answer({"error": too, "kind": "bad_request"}, 400)
        if step:
            args["step"] = step
        if data.get(SYNC_ARG) is True and step == "check":   # TBL1: the person pressed Sync SQL endpoint
            args[SYNC_ARG] = True
        text = str(data.get("text") or "").strip()[:NAME_MAX]
        tokens = SessionTokens(self.obo, s["token"], s["tid"], s["who"])
        from .guided_studio import capture
        with capture(sid, args):                              # VL4b: keeps Check's review file only while the view is on
            out = self.run(tokens, args)
        remember(sid, out)
        tap = data.get("decide")
        if step == "decide" and tap is not None:              # AP2: one tap on a decision card
            if (not isinstance(tap, dict) or not isinstance(tap.get("item"), str) or len(tap["item"]) > 400
                    or tap.get("review") not in REVIEWS):
                return answer({"error": "The decision is not readable.", "kind": "bad_request"}, 400)
            from .guided_build import decide_action
            again = decide_action(out, tap["item"], tap["review"])
            if again is None:
                return answer({**view(out), "match": {"text": "", "candidates": [],
                                                      "say": "That choice is not offered here now. Here is the step again."}})
            out = self.run(tokens, again)                     # the start card's own button: recorded as a tap
            log("decided", review=tap["review"])
        if text:
            out = self._typed(tokens, args, out, text, sid)
            remember(sid, out)
        from .guided_agent import saw_step
        saw_step(sid, out)                                    # VL6: the chosen workspace, only while the pane is on
        v = view(out) if not out.get("match") else {**view(out), "match": out["match"]}
        if v.get("decisions"):
            from .guided_build import remember_rules
            remember_rules(sid, v["decisions"])
        keep_place(sid, v)
        from .guided_handoff import saw as handoff_saw
        handoff_saw(sid, v)                                   # APLLM2: the place and its open decisions, only while on
        if not step and not text and v.get("stage") == "workspace" and (back := resume_button(sid)):
            v["resume"] = back                                # APPOL1: the page's first step after a reload
        if v.get("stage") == "check":
            v["closing"] = closing_line(sid)
            if build_path.on() and not v.get("error"):      # DBTC1: off by default; off, this answer is unchanged
                build_path.offer(v)
        return answer(v)

    def _sample_step(self, s: dict, sid: str, data: dict, step: str) -> tuple[dict, int]:
        """APSAMPLE1: one step on the synthetic shop: the start tool with sample=true, run with NoFabric (no token is
        given out, so nothing can reach Fabric) and outside the studio capture and the agent pane. The request takes
        `sample` exactly true, a step of SAMPLE_STEPS and, on Decide, one tap {item, review}; a workspace, source,
        schema or typed text with it is refused, so the sample is never mixed with your own data. The dry run is the
        start tool's own on the shop (its confirm=true answer: three items, one line each); Create is not a sample step."""
        if data.get("sample") is not True:
            return {"error": "sample takes true, nothing else.", "kind": "bad_request"}, 400
        if step == SAMPLE_SEVERAL:                            # MLAPP1: invented lakehouses; no Fabric, no start call
            return self._sample_several(data)
        if any(data.get(k) for k in ("workspace", "source", "schema", "text", "target", "product", "update")):
            return {"error": "The sample shop takes no workspace, source, schema or name: it is not your Fabric.",
                    "kind": "bad_request"}, 400
        if step not in SAMPLE_STEPS:
            return {"error": "The sample shop has no such step here: " + SAMPLE_LINE, "kind": "wrong_step"}, 400
        kept = {} if not step else dict(SAMPLE.get(sid) or {})   # "Try the sample": a walk of its own
        args: dict = {"sample": True, "step": step or "check"}
        if kept.get("plan"):
            args["plan"] = kept["plan"]
        if step == "dry_run":
            args["confirm"] = True                            # the shop's "Dry run everything": an answer, not a build
        tokens = NoFabric(s["tid"], s["who"])
        out = self.run(tokens, args)
        tap = data.get("decide")
        if tap is not None:
            if (step != "decide" or not isinstance(tap, dict) or not isinstance(tap.get("item"), str)
                    or len(tap["item"]) > 400 or tap.get("review") not in REVIEWS):
                return {"error": "The decision is not readable.", "kind": "bad_request"}, 400
            from .guided_build import decide_action
            again = decide_action(out, tap["item"], tap["review"])
            if again is None or again.get("sample") is not True:
                return {**view(out), "match": {"text": "", "candidates": [],
                                               "say": "That choice is not offered here now. Here is the step again."}}, 200
            out = self.run(tokens, again)                     # the start card's own button, with the shop's plan
            if isinstance(again.get("plan"), dict):
                kept["plan"] = again["plan"]
            log("decided", review=tap["review"], sample=True)
        SAMPLE.put(sid, kept, time.time() + SESSION_TTL)
        v = view(out)
        if v.get("error"):
            return v, 200
        from .studio_sample import saw as studio_saw
        studio_saw(sid, step, kept.get("plan"), out)          # APPGAP1: the map follows the shop, only while the view is on
        keep_place(sid, v)
        if v.get("stage") == "check":
            v["closing"] = SAMPLE_LINE
        return v, 200

    @staticmethod
    def _sample_several(data: dict) -> tuple[dict, int]:
        """MLAPP1: the sample's several lakehouses: {sample, step: several} offers the invented lakehouses; with
        {lakehouses, schemas?} it answers shortcut_plan's dry run on them. Nothing else is taken, nothing is read."""
        from . import guided_lakehouses as L
        if any(data.get(k) for k in ("workspace", "source", "schema", "text", "target", "product", "update", "decide", "confirm")):
            return {"error": "The sample shop takes no workspace, source, schema or name: it is not your Fabric.",
                    "kind": "bad_request"}, 400
        if data.get("lakehouses") is None:
            return L.sample_offer(), 200
        try:
            return L.sample_dry_run(data), 200
        except ValueError as e:
            return {"error": str(e), "kind": "bad_request"}, 400

    def build(self, request, body: bytes):
        """POST /app/api/build {action, ...} (AP2, guided_build.py), with the step endpoint's locks: this site's Origin,
        JSON, a session of an allowed tenant, a rate limit per session. Actions:
          places                                   the workspaces to build in
          lakehouses {workspace}                   the lakehouses of one of them
          dry_run {workspace, source, schema, target?: {workspace, lakehouse?}, update?: [kind]}
          confirm {token, names}                   the confirm dialog's yes: the dry run's token and exactly its names
          create {run, kind}                       one confirmed item, as a background operation
          state {operation_id}                     how that item is going; its card once done
          verify                                   verify_build's rules on what this session created
          review_file {workspace, source, schema}  APFEAT2: review_plan's file with this path's decisions, to save
          shortcuts {workspace, lakehouses, schemas?}            MLAPP1: the schema shortcuts' dry run (reads only)
          shortcuts_create {workspace, lakehouses, schemas?, confirm}  MLAPP1: those shortcuts, after the confirm dialog"""
        from starlette.responses import JSONResponse
        nostore = {"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"}

        def answer(payload: dict, status: int = 200):
            return JSONResponse(payload, status_code=status, headers=nostore)
        if not self.on():
            return self.not_found(request)
        if not self._same_origin(request) or not request.headers.get("content-type", "").startswith("application/json"):
            return answer({"error": "This address takes JSON from Krusgraph's own page.", "kind": "bad_request"}, 403)
        s = self.session(request)
        if s is None:
            return answer({"error": "Sign in first.", "kind": "sign_in", "login": LOGIN}, 401)
        if (hit := self._over(self.build_limit, s)) is not None:
            return answer(hit, 429)
        try:
            data = json.loads(body[:MAX_BODY]) if len(body) <= MAX_BODY else None
        except ValueError:
            data = None
        from . import build_all as BA                         # BLD1: three more actions, only with KRUSGRAPH_BUILD_ALL on
        if not isinstance(data, dict) or data.get("action") not in BUILD_ACTIONS + BA.actions():
            return answer({"error": "The request is not readable.", "kind": "bad_request"}, 400)
        if "sample" in data:                                  # APSAMPLE1: nothing is built from the synthetic shop
            return answer({"error": SAMPLE_LINE + " Its dry run is a step of the chat (/app/api/step).",
                           "kind": "sample"}, 400)
        from . import guided_build as B
        from .errors import explain
        sid = _digest(request.cookies.get(SESSION_COOKIE) or "")
        tokens = SessionTokens(self.obo, s["token"], s["tid"], s["who"])
        owner = "app-" + s["who"]
        act = data["action"]
        gate = self._gate(s, act, self._kinds(sid, act, data)) if act in BUILD_WRITES or (   # APMKT1, SEC3, APOPEN1, APBUY1
            act == "keep_fresh" and data.get("dry_run") is False and data.get("op") != "status") else None   # OPS1
        try:
            if act in BA.ACTIONS:                             # BLD1: the build screen (build_all.py); its Create is "confirm"
                return answer(*BA.handle(tokens, sid, data, s, self._who_acts(s)))
            from . import app_subscribe as S
            if act in S.ACTIONS:                              # APBUY1: back from Marketplace; the organisation's trial
                return answer(*S.answer(act, tokens, sid, s))
            if act == "places":
                return answer(B.places(tokens))
            if act == "lakehouses":
                return answer(B.lakehouses(tokens, str(data.get("workspace") or "")[:64]))
            if act == "dry_run":
                c = B.chosen(data)
                if c is None:
                    return answer({"error": "Choose the workspace, the source and the schema first.", "kind": "bad_request"}, 400)
                update = data.get("update") or []
                if not isinstance(update, list) or any(u not in dict(B.OUTPUTS) for u in update):
                    return answer({"error": "The update list is not readable.", "kind": "bad_request"}, 400)
                basis = None
                if data.get("product") is not None:            # AP3: Update the build in place of a data product
                    from .guided_care import basis as care_basis
                    basis = care_basis(sid, data["product"])
                    if basis is None:
                        return answer({"error": "That data product is not one found for this sign-in.", "kind": "not_found"}, 400)
                    if basis.get("update") is not None:          # AP3b: the report's rule, kept on the server, decides
                        update = list(basis["update"])
                try:
                    target = B.target_of(tokens, c, data.get("target"))
                except ValueError as e:
                    return answer({"error": str(e), "kind": "bad_request"}, 400)
                return answer(B.dry_run(tokens, sid, c, target, list(update), basis))
            if act == "confirm":
                names = data.get("names")
                return answer(B.confirm(tokens, sid, str(data.get("token") or "")[:80],
                                        names if isinstance(names, list) and len(names) <= 20 else [],
                                        str(data.get("reason") or "")[:600], self._who_acts(s), gate=gate))      # LC2
            if act == "create":
                return answer(B.create_item(tokens, sid, str(data.get("run") or "")[:64], str(data.get("kind") or "")[:40], owner,
                                            gate=gate))
            if act in ("shortcuts", "shortcuts_create"):     # MLAPP1: several lakehouses (guided_lakehouses.py)
                from . import guided_lakehouses as L
                ws = str(data.get("workspace") or "").strip()[:NAME_MAX]
                if not ws:
                    return answer({"error": "Choose the workspace first.", "kind": "bad_request"}, 400)
                try:
                    got = L.dry_run(tokens, ws, data) if act == "shortcuts" else L.create(tokens, ws, data, gate=gate)
                except ValueError as e:
                    return answer({"error": str(e), "kind": "bad_request"}, 400)
                log("shortcuts", action=act, lakehouses=len(data.get("lakehouses") or []),
                    outcome=got.get("kind") or ("made" if got.get("created") else "dry_run"))
                return answer(got)
            if act == "review_file":                         # APFEAT2: reads only, writes and keeps nothing
                c = B.chosen(data)
                if c is None:
                    return answer({"error": "Choose the workspace, the source and the schema first.", "kind": "bad_request"}, 400)
                return answer(B.review_file(tokens, c))
            if act == "state":
                return answer(B.item_state(tokens, sid, str(data.get("operation_id") or "")[:64], owner))
            if act == "keep_fresh":                          # OPS1: the workload's run_keep_fresh, on this session's items
                return answer(B.keep_fresh(tokens, sid, data, gate=gate))
            return answer(B.verify(tokens, sid))
        except WriteRefused as no:                                  # SEC3: the gate, after the action's own checks
            if act == "confirm" and sid:                            # APBUY1: a refused Create keeps the dry run's inputs
                from . import app_subscribe as S                    # (the dry run is back in BUILDS once refused)
                S.remember(s.get("who") or "", sid)
            return answer(no.answer, 402)
        except Exception as exc:                                    # noqa: BLE001 — explained, never leaked
            got = explain(exc, f"/app {act}")
            log("build_failed", action=act, error=type(exc).__name__, kind=got.get("kind"))
            return answer({k: str(got[k])[:400] for k in ("error", "kind", "hint") if got.get(k)})

    def care(self, request, body: bytes):
        """POST /app/api/care {action, ...} (AP3, guided_care.py), with the same locks as the build endpoint. Actions:
          products                                 the data products this person built
          report {product}                         its "Since last time" report and at most three proposals
          recheck {product}                        its keys and links counted against the rows again (reads only)
          preview {product, act}                   what a writing fix would do, and its token (writes nothing)
          confirm {token, names}                   the confirm dialog's yes: the preview's token and its item's name
          state {operation_id}                     how a refresh is going
          progress {product}                       which parts of a report being read are done (AP3b; memory only)
        LC2, the Lifecycle view (lifecycle.py; nothing is written before one of its dialogs is confirmed):
          lifecycle {product}                      its proposals over time, versions and audit log (reads only)
          reject {product, proposal, reason}       the Reject dialog's yes: the reason goes to the Lifecycle record
          undo_preview {product, change}           Undo's dry run of one approval, and its token (writes nothing)
          undo_confirm {token, names, reason?}     the Undo dialog's yes: the version before is written back
          versions {product, a, b}                 the notebooks' code from one version to another (reads only)
        FIX1, the guided fixes (care_fix.py; a dry run and a confirm before any write):
          fix_preview {product, fix, option, winner?}  a fix's dry run: the definition's diff and its token
          fix_confirm {token, names, reason?}      the dialog's yes: exactly that definition is written and recorded
          fix_recount {product, fix, columns}      another key counted against the rows (reads only)
          fix_undo_preview {product, change} / fix_undo_confirm {token, names, reason?}   Undo of a fix"""
        from starlette.responses import JSONResponse
        nostore = {"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"}

        def answer(payload: dict, status: int = 200):
            return JSONResponse(payload, status_code=status, headers=nostore)
        if not self.on():
            return self.not_found(request)
        if not self._same_origin(request) or not request.headers.get("content-type", "").startswith("application/json"):
            return answer({"error": "This address takes JSON from Krusgraph's own page.", "kind": "bad_request"}, 403)
        s = self.session(request)
        if s is None:
            return answer({"error": "Sign in first.", "kind": "sign_in", "login": LOGIN}, 401)
        try:
            data = json.loads(body[:MAX_BODY]) if len(body) <= MAX_BODY else None
        except ValueError:
            data = None
        if not isinstance(data, dict) or data.get("action") not in CARE_ACTIONS:
            return answer({"error": "The request is not readable.", "kind": "bad_request"}, 400)
        # AP3b: "progress" reads this session's memory only (which parts of a report are read), so the page may ask often
        if data["action"] != "progress" and (hit := self._over(self.care_limit, s)) is not None:
            return answer(hit, 429)
        from . import guided_care as C
        from .errors import explain
        sid = _digest(request.cookies.get(SESSION_COOKIE) or "")
        tokens = SessionTokens(self.obo, s["token"], s["tid"], s["who"])
        owner = "app-" + s["who"]
        act = data["action"]
        gate = self._gate(s, "care_" + act) if act in CARE_WRITES else None        # APMKT1, SEC3
        try:
            if act.startswith("fix_"):                              # FIX1: one entry point (care_fix.handle)
                from .care_fix import handle
                return answer(handle(act, tokens, sid, data, self._who_acts(s), gate=gate))
            if act == "products":
                return answer({"products": C.find_products(tokens, sid)})
            if act == "report":
                return answer(C.report(tokens, sid, data.get("product")))
            if act == "progress":
                return answer(C.progress(sid, data.get("product")))
            if act == "recheck":
                return answer(C.recheck(tokens, sid, data.get("product")))
            if act == "preview":
                return answer(C.preview(tokens, sid, data.get("product"), str(data.get("act") or "")[:40]))
            if act == "confirm":
                names = data.get("names")
                return answer(C.confirm(tokens, sid, str(data.get("token") or "")[:80],
                                        names if isinstance(names, list) and len(names) <= 5 else [], owner, gate=gate))
            if act == "lifecycle":
                return answer(C.lifecycle_view(tokens, sid, data.get("product")))
            if act == "reject":
                return answer(C.reject(tokens, sid, data.get("product"), str(data.get("proposal") or "")[:40],
                                       str(data.get("reason") or "")[:600], self._who_acts(s), gate=gate))
            if act == "undo_preview":
                return answer(C.undo_preview(tokens, sid, data.get("product"), data.get("change")))
            if act == "undo_confirm":
                names = data.get("names")
                return answer(C.undo_confirm(tokens, sid, str(data.get("token") or "")[:80],
                                             names if isinstance(names, list) and len(names) <= 10 else [],
                                             str(data.get("reason") or "")[:600], self._who_acts(s), gate=gate))
            if act == "versions":
                return answer(C.versions_diff(tokens, sid, data.get("product"), str(data.get("a") or "")[:20],
                                              str(data.get("b") or "")[:20]))
            return answer(C.op_state(tokens, str(data.get("operation_id") or "")[:64], owner))
        except WriteRefused as no:                                  # SEC3: the gate, after the action's own checks
            return answer(no.answer, 402)
        except Exception as exc:                                    # noqa: BLE001 — explained, never leaked
            got = explain(exc, f"/app care {act}")
            log("care_failed", action=act, error=type(exc).__name__, kind=got.get("kind"))
            return answer({k: str(got[k])[:400] for k in ("error", "kind", "hint") if got.get(k)})

    def studio(self, request, body: bytes):
        """POST /app/api/studio {action, ...} (VL4b, guided_studio.py): the studio view's read, with exactly the build
        endpoint's locks, and only while KRUSGRAPH_STUDIO_VIEW is on (else the site's 404, as with /app closed). Actions:
          state {product?, since?}                 the studio state of what this session holds; {unchanged, state_id}
                                                   when `since` is the state now
          definition {ref, state_id}               the definition text a dry-run card of that state refers to
          lineage {product?}                       VL4f: reads lineage (server.lineage, read-only) with the person's
                                                   own sign-in; {read: true} or the error, then ask for the state
          requirements {text, product?}            VL4h: a pasted requirements list read by the source plan's fixed
                                                   word lists against the plan's table names; no read, no write
        state and definition read this session's memory only: no count, no Fabric call, no write. lineage reads the
        source's table list and the workspace's items, and writes nothing. The state is stored nowhere."""
        from starlette.responses import JSONResponse
        from . import guided_studio as G
        nostore = {"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"}

        def answer(payload: dict, status: int = 200):
            return JSONResponse(payload, status_code=status, headers=nostore)
        if not self.on() or not G.on():
            return self.not_found(request)
        if not self._same_origin(request) or not request.headers.get("content-type", "").startswith("application/json"):
            return answer({"error": "This address takes JSON from Krusgraph's own page.", "kind": "bad_request"}, 403)
        s = self.session(request)
        if s is None:
            return answer({"error": "Sign in first.", "kind": "sign_in", "login": LOGIN}, 401)
        if (hit := self._over(self.studio_limit, s)) is not None:
            return answer(hit, 429)
        try:
            data = json.loads(body[:MAX_BODY]) if len(body) <= MAX_BODY else None
        except ValueError:
            data = None
        if not isinstance(data, dict) or data.get("action") not in G.ACTIONS:
            return answer({"error": "The request is not readable.", "kind": "bad_request"}, 400)
        sid = _digest(request.cookies.get(SESSION_COOKIE) or "")
        product = data.get("product")
        if product is not None and (not isinstance(product, str) or len(product) > 40):
            return answer({"error": "The request is not readable.", "kind": "bad_request"}, 400)
        try:
            if data["action"] == "requirements":
                got = G.read_requirements(sid, s["who"], data.get("text"), product)
                log("studio_requirements", read=bool(got.get("read")), kind=got.get("kind"))
                return answer(got)
            if data["action"] == "lineage":
                tokens = SessionTokens(self.obo, s["token"], s["tid"], s["who"])
                got = G.read_lineage(tokens, sid, s["who"], product)
                log("studio_lineage", read=bool(got.get("read")), kind=got.get("kind"))
                return answer(got)
            st = G.state(sid, s["who"], product)
            if st.get("error"):
                return answer({k: str(st[k])[:400] for k in ("error", "kind", "hint") if st.get(k)})
            if data["action"] == "definition":
                if data.get("state_id") != st["state_id"]:
                    return answer({"error": "The state changed; read it again first.", "kind": "stale"})
                refs = {(c.get("ref") or {}).get("id") for c in st["dry_runs"]}
                if data.get("ref") not in refs:
                    return answer({"error": "That reference is not in this state.", "kind": "not_found"})
                return answer(G.definition(sid, data["ref"], st["state_id"]))
            log("studio_state", stages=len(st.get("stages") or []))
            if data.get("since") == st["state_id"]:
                return answer({"unchanged": True, "state_id": st["state_id"]})
            return answer(st)
        except Exception as exc:                                    # noqa: BLE001 — explained, never leaked
            from .errors import explain
            got = explain(exc, "/app studio")
            log("studio_failed", error=type(exc).__name__, kind=got.get("kind"))
            return answer({k: str(got[k])[:400] for k in ("error", "kind", "hint") if got.get(k)})

    def audit(self, request, body: bytes):
        """POST /app/api/audit (AUD1, guided_audit.py): the data audit of this session's Check, read-only, with the
        studio view's locks, and only while KRUSGRAPH_AUDIT is on (else the site's 404)."""
        from .guided_audit import endpoint
        return endpoint(self, request, body)

    def outside(self, request, body: bytes):
        """POST /app/api/outside (DBSTART1, guided_outside.py): the path for data that is not in Fabric yet, with the
        data audit's locks, and only while KRUSGRAPH_OUTSIDE_FABRIC is on (else the site's 404)."""
        from .guided_outside import endpoint
        return endpoint(self, request, body)

    def agent(self, request, body: bytes):
        """POST /app/api/agent {action, ...} (VL6, guided_agent.py): the agent pane, with exactly the studio endpoint's
        locks, and only while KRUSGRAPH_AGENT_PANE is on (else the site's 404). Actions:
          agents                      the data agents in the workspace the guided path chose (a read)
          ask {agent, question}       one question to one of them, answered by the Fabric data agent itself with the
                                      person's own sign-in
        It never creates, changes or deletes an item (guided_agent.allowed), and keeps neither question nor answer."""
        from starlette.responses import JSONResponse
        from . import guided_agent as A
        nostore = {"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"}

        def answer(payload: dict, status: int = 200):
            return JSONResponse(payload, status_code=status, headers=nostore)
        if not self.on() or not A.on():
            return self.not_found(request)
        if not self._same_origin(request) or not request.headers.get("content-type", "").startswith("application/json"):
            return answer({"error": "This address takes JSON from Krusgraph's own page.", "kind": "bad_request"}, 403)
        s = self.session(request)
        if s is None:
            return answer({"error": "Sign in first.", "kind": "sign_in", "login": LOGIN}, 401)
        if (hit := self._over(self.agent_limit, s)) is not None:
            return answer(hit, 429)
        try:
            data = json.loads(body[:MAX_BODY]) if len(body) <= MAX_BODY else None
        except ValueError:
            data = None
        if not isinstance(data, dict) or data.get("action") not in A.ACTIONS or (
                data["action"] == "ask" and not (isinstance(data.get("agent"), str) and len(data["agent"]) <= 64)):
            return answer({"error": "The request is not readable.", "kind": "bad_request"}, 400)
        sid = _digest(request.cookies.get(SESSION_COOKIE) or "")
        client = A.client_for(SessionTokens(self.obo, s["token"], s["tid"], s["who"]))
        try:
            if data["action"] == "agents":
                got = A.agents(client, sid, s["who"])
                log("agent_list", agents=len(got.get("agents") or []), kind=got.get("kind"))
            else:
                got = A.ask(client, sid, s["who"], data["agent"], data.get("question"))
                log("agent_ask", answered=bool(got.get("answer")), kind=got.get("kind"))   # never the question or answer
            return answer(got)
        except A.AgentError as exc:
            log("agent_failed", kind=exc.kind)
            return answer({k: v for k, v in (("error", exc.error), ("kind", exc.kind), ("hint", exc.hint)) if v})
        except Exception as exc:                                    # noqa: BLE001 — explained, never leaked
            from .errors import explain
            got = explain(exc, "/app agent")
            log("agent_failed", error=type(exc).__name__, kind=got.get("kind"))
            return answer({k: str(got[k])[:400] for k in ("error", "kind", "hint") if got.get(k)})

    def cleanup(self, request, body: bytes):
        """POST /app/api/cleanup (SWV1): the Clean up view; every lock and action is guided_cleanup.endpoint's."""
        from .guided_cleanup import endpoint
        return endpoint(self, request, body)

    def handoff(self, request, body: bytes):
        """POST /app/api/handoff {after} (APLLM2, guided_handoff.py): the card "Continue in your assistant", with the
        agent pane's locks, only while KRUSGRAPH_APP_HANDOFF is on (else the site's 404). Reads memory only."""
        from .guided_handoff import endpoint
        return endpoint(self, request, body)

    def drafts(self, request, body: bytes):
        """POST /app/api/drafts {action} (APPDL1, guided_drafts.py): the drafts of this session's dry run as files, with
        the hand-off card's locks, only while KRUSGRAPH_APP_DOWNLOADS is on (else the site's 404). Reads only."""
        from .guided_drafts import endpoint
        return endpoint(self, request, body)

    def ossie(self, request, body: bytes):
        """POST /app/api/ossie {action} (OSSIE2, guided_ossie.py): an Ossie file's keys and links counted, or the plan as
        one, with the drafts' locks, only while KRUSGRAPH_APP_OSSIE is on (else the site's 404). Reads only."""
        from .guided_ossie import endpoint
        return endpoint(self, request, body)

    # -- TENANT1: tenant access (tenant_admin.py). Every check is here, on every request, not in the page.
    def admin_session(self, request) -> dict | None:
        """The session when it is an admin's (KRUSGRAPH_APP_ADMINS names its tenant and object id), else None."""
        from . import tenant_admin
        if not self.on() or not tenant_admin.admins():
            return None
        s = self.session(request)
        if s is None or not tenant_admin.is_admin(s.get("tid"), s.get("oid")):
            return None
        return s

    @staticmethod
    def _who_acts(s: dict) -> dict:
        """LC2: who decided, for the Lifecycle record in the customer's lakehouse: the display name and the Entra object
        id the session holds (never the tenant id or a token)."""
        return {"name": s.get("actor") or s.get("name") or "", "oid": s.get("oid") or ""}

    @staticmethod
    def _actor(s: dict) -> dict:
        return {"name": s.get("actor") or s.get("name") or "", "ref": s.get("who") or "", "oid": s.get("oid") or ""}

    def admin_page(self, request):
        from . import tenant_admin
        s = self.admin_session(request)
        if s is None:
            return self.not_found(request)
        if self._limited(self.admin_limit, self._person(s)):
            return self._html(message_html("Too many requests", "Wait a minute and try again.", False), 429)
        got, status = tenant_admin.handle({"action": "list"}, self._actor(s))
        key = tenant_admin.form_key(request.cookies.get(SESSION_COOKIE) or "")
        return self._html(tenant_admin.page_html(got, key), status)

    def admin_form(self, request, body: bytes):
        from urllib.parse import parse_qs
        from . import tenant_admin
        s = self.admin_session(request)
        if s is None:
            return self.not_found(request)
        form = {k: v[0] for k, v in parse_qs(body[:MAX_BODY].decode("utf-8", "replace")).items()} if len(body) <= MAX_BODY else {}
        sid = request.cookies.get(SESSION_COOKIE) or ""
        if not self._same_origin(request) or not tenant_admin.form_key_ok(sid, form.get("key", "")):
            from starlette.responses import PlainTextResponse
            return PlainTextResponse("forbidden", status_code=403, headers={"Cache-Control": "no-store"})
        if self._limited(self.admin_limit, self._person(s)):
            return self._html(message_html("Too many requests", "Wait a minute and try again.", False), 429)
        done, status = tenant_admin.handle({k: form.get(k) for k in tenant_admin.FORM_FIELDS}, self._actor(s))
        log("tenant_admin", action=str(form.get("action") or "")[:20], status=status)
        listed, _ = tenant_admin.handle({"action": "list"}, self._actor(s))
        message = (f"Done: {done['done']} for {done['tenant']}." if status == 200 else "")
        page = {**listed, "error": done.get("error")} if status != 200 else listed
        return self._html(tenant_admin.page_html(page, tenant_admin.form_key(sid), message), status)

    def admin_api(self, request, body: bytes):
        from starlette.responses import JSONResponse
        from . import tenant_admin
        nostore = {"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"}
        s = self.admin_session(request)
        if s is None:
            return self.not_found(request)
        if not self._same_origin(request) or not request.headers.get("content-type", "").startswith("application/json"):
            return JSONResponse({"error": "This address takes JSON from Krusgraph's own page.", "kind": "bad_request"},
                                status_code=403, headers=nostore)
        if self._limited(self.admin_limit, self._person(s)):
            return JSONResponse({"error": "Too many requests. Wait a minute.", "kind": "rate_limited"}, status_code=429,
                                headers=nostore)
        try:
            data = json.loads(body[:MAX_BODY]) if len(body) <= MAX_BODY else None
        except ValueError:
            data = None
        if not isinstance(data, dict):
            return JSONResponse({"error": "The request is not readable.", "kind": "bad_request"}, status_code=400,
                                headers=nostore)
        got, status = tenant_admin.handle(data, self._actor(s))
        log("tenant_admin", action=str(data.get("action") or "")[:20], status=status)
        return JSONResponse(got, status_code=status, headers=nostore)

    def _typed(self, tokens, args: dict, out: dict, text: str, sid: str = "") -> dict:
        """A typed name for the choice on screen: matched by fixed rules against the names start offered; one match
        is taken like a tap on it, otherwise the same step comes back with what matched. AP2b: when nothing here
        matches, the names this session saw elsewhere are searched by the same rules, and where it is is said, with a
        chip to go there (no Fabric read for it)."""
        offered = [a for a in out.get("actions") or [] if isinstance(a, dict) and a.get("kind") == "choose" and not a.get("disabled")]
        name, candidates = match_choice(text, [str(a.get("label") or "") for a in offered])
        if name is None:
            go: list = []
            if candidates:
                say = f"More than one name matches “{text}”: {', '.join(candidates)}. Tap the one you mean."
            else:
                hits = elsewhere(sid, text, _place(out))
                say, go = elsewhere_words(text, hits) if hits else (
                    f"No name here matches “{text}”. Tap one of the names, or type part of it.", [])
            return {**out, "match": {"text": text, "candidates": candidates, "say": say, **({"go": go} if go else {})}}
        hit = next(a for a in offered if a.get("label") == name)
        picked = _args(hit.get("arguments"))
        return self.run(tokens, picked) if picked is not None else out

    def routes(self) -> list:
        """Every method is routed here, so a method a route does not take answers the same 404 as no route (a 405
        would say that something lives at the address). SEC2: the blocking work runs on this page's own threads
        (APP_THREADS), as the client registration layer's does, so slow steps of /app can never take the threads the
        MCP tools, the Fabric workload and the Marketplace webhook run on."""
        import functools
        import anyio
        from starlette.routing import Route
        every = ["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]
        threads = anyio.CapacityLimiter(APP_THREADS)

        async def run_in_threadpool(fn, *args):
            return await anyio.to_thread.run_sync(functools.partial(fn, *args), limiter=threads)

        def route(path: str, method: str, fn, threaded: bool = False, body: bool = False, api: bool = False):
            async def handler(request):
                if request.method not in ((method, "HEAD") if method == "GET" else (method,)):
                    return self.not_found(request)
                args = (request, await request.body()) if body else (request,)
                tid = self._tenant_of(request) if api and self.on() else None
                if tid is not None:                    # APOPEN1: a place among the calls in flight, or 429 now
                    refused = self.inflight.enter(tid)
                    if refused is not None:
                        from starlette.responses import JSONResponse
                        return JSONResponse(refused, status_code=429, headers={
                            "Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow",
                            "Retry-After": str(refused["retry_after"])})
                try:
                    return await run_in_threadpool(fn, *args) if threaded else fn(*args)
                finally:
                    if tid is not None:
                        self.inflight.leave(tid)
            return Route(path, handler, methods=every)
        return [route(PATH, "GET", self.page), route(LOGIN, "GET", self.login),
                route(CALLBACK, "GET", self.callback, threaded=True), route(LOGOUT, "POST", self.logout),
                route(STEP, "POST", self.step, threaded=True, body=True, api=True),
                route(BUILD, "POST", self.build, threaded=True, body=True, api=True),
                route(CARE, "POST", self.care, threaded=True, body=True, api=True),
                route(STUDIO, "POST", self.studio, threaded=True, body=True, api=True),
                route(AGENT, "POST", self.agent, threaded=True, body=True, api=True),
                route(CLEANUP, "POST", self.cleanup, threaded=True, body=True, api=True),       # SWV1
                route(HANDOFF, "POST", self.handoff, threaded=True, body=True, api=True),      # APLLM2
                route(DRAFTS, "POST", self.drafts, threaded=True, body=True, api=True),        # APPDL1
                route(OSSIE, "POST", self.ossie, threaded=True, body=True, api=True),          # OSSIE2
                route(AUDIT, "POST", self.audit, threaded=True, body=True, api=True),             # AUD1
                route(OUTSIDE, "POST", self.outside, threaded=True, body=True, api=True),         # DBSTART1
                route(ADMIN, "GET", self.admin_page, threaded=True),                       # TENANT1
                route(ADMIN_FORM, "POST", self.admin_form, threaded=True, body=True),
                route(ADMIN_API, "POST", self.admin_api, threaded=True, body=True)]


def routes(cfg, validator, obo, entra_post=None, run=None) -> list:
    """The /app routes (server.build_app adds them in Entra mode). Each answers 404 while KRUSGRAPH_APP_TENANTS is empty
    and KRUSGRAPH_APP_OPEN is off (APMKT1; on unless switched off since APOPEN1). APP2: records whether this server can sign anyone in to /app (SERVED)."""
    global SERVED
    SERVED = cfg is not None
    return App(cfg, validator, obo, entra_post, run).routes()


# APP2 (22 December 2026): whether the app built last has an Entra sign-in for /app. Without one (a local preview, a
# server without Entra) every /app address is the site's 404, so the site's pages say what the switch says but link no /app.
SERVED = False


def served() -> bool:
    return SERVED
