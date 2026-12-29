"""RT1 (9 December 2026): four days of use per customer organisation, and a list of quiet and stuck customers that
the operator reads. Off unless KRUSGRAPH_ACTIVITY_DATES=1; with the switch off nothing here writes, and the list
shows what the rows already hold (its quiet section then says that no days are recorded).

What is kept, per organisation (the Microsoft Entra tenant id, `tid`, of the signed-in token), in the row the service
already keeps for it, and nothing else:

  first_check_at     the day (YYYY-MM-DD, UTC) of the first check: validate_plan on the hosted MCP server, or
                     POST /workload/v1/check in the Krusgraph item, that answered without an error
  first_create_at    the day of the first Create that succeeded: a creating tool with dry_run=false, or a workload
                     route that writes to Fabric (/build and billing.CREATE_ROUTES) with dry_run=false, that answered
                     without an error (and, on the workload, created at least one item)
  last_activity_at   the day of the latest check or Create
  last_create_at     the day of the latest Create

Days only: never a time of day, a user id, a name, an e-mail address, a workspace, item, table or column name, or
what was checked or created. The row is the tenant's Marketplace row (marketplace.py, PartitionKey "marketplace")
when it has one, else its trial row (billing.py, PartitionKey "trial"); an organisation with neither gets no days,
and no row is ever created here. The list reads both rows and takes the earliest first day and the latest last day.

Cheap: each replica remembers which (tenant, kind) it has handled today, so a tenant costs at most one read and at
most one write per kind and day (last_activity_at is written at most once a day); the write runs in a background
thread and a failure is logged by its type, never with the tenant id, and never breaks the call.

The list (GET or POST /admin/customers, server.py) is for the operator only, behind KRUSGRAPH_METRICS_TOKEN like
/metrics: 404 without the setting, 403 without the token. It shows, by tenant id and plan, never a name or address:

  quiet          active subscriptions (status Subscribed) without a check or Create in the last QUIET_DAYS days,
                 or with none recorded
  no_consent     purchases (Subscribed or PendingFulfillmentStart) whose administrator has not approved the app
                 (OB1's `consented` flag)
  free_month     a free month without a first check: an active subscription whose plan is Microsoft Marketplace's
                 free trial, or a running n213 trial (when KRUSGRAPH_TRIAL=1) without a subscription
  suspended      subscriptions with status Suspended
  term_ends      AR1: active subscriptions whose current term ends within TERM_NOTICE_DAYS (60) days, with the term's
                 unit, end day and days left, marked "≤30 days" from TERM_SOON_DAYS (30) on. The end day is the one
                 Microsoft gives in the subscription's `term` (marketplace.term_fields); one-month terms renew every
                 month and are left out. Whether a customer is on an introductory private offer is not known here:
                 the founder checks that in Partner Center and gives notice himself, 60 and 30 days before.
  needs_publishing  AU1: active subscriptions (status Subscribed) that the operator has not yet marked as added to the
                 workload's publish list in Fabric (Govern, Workloads, the Publish tab, Selected tenants), with the day the
                 subscription was first recorded (`since`). The engine already answers these tenants
                 (tenant_access.py); Fabric shows them the Krusgraph item only once their tenant is on that publish
                 list, which the app cannot read. The operator marks a tenant with a button on the page (POST
                 /admin/customers with `publish_key`, a value derived from the metrics token and the day, so a page
                 from another site cannot post it), which writes one day, `fabric_published_at`, into the tenant's
                 Marketplace row; the same page can clear it again. Marked tenants are listed as `published`.

  renewal_off    RENEW1: only with KRUSGRAPH_RENEWAL_WATCH=1 (renewal_watch.py): active subscriptions whose renewal is
                 off, with the end day, the use above and a button to a draft mail. `microsoft_answers`: our status beside
                 Microsoft's last answer, marked when they differ or the end day has passed. It closes nothing.

The service sends nothing from this list: no e-mail, no notification, no event.
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import os
import threading
import time

FLAG = "KRUSGRAPH_ACTIVITY_DATES"
KINDS = ("check", "create")
KEYS = ("first_check_at", "first_create_at", "last_activity_at", "last_create_at")
QUIET_DAYS = 30
TERM_NOTICE_DAYS, TERM_SOON_DAYS = 60, 30         # AR1: the founder's notice before a term ends (PR-4)
TERM_UNITS = {"P1M": "1 month", "P1Y": "1 year", "P2Y": "2 years", "P3Y": "3 years"}
CHECK_TOOLS = frozenset({"validate_plan"})          # the MCP tool that counts keys and links against the rows
RETRY_AFTER = 600                                   # seconds before a replica tries a failed write again
MAX_REMEMBERED = 20000                              # (tenant, kind) pairs a replica remembers for today
DAY = 86400
_ON = {"1", "true", "yes", "on"}

log = logging.getLogger("krusgraph.activity")


def enabled(environ=None) -> bool:
    return (os.environ if environ is None else environ).get(FLAG, "0").strip().lower() in _ON


def day_of(t: float) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(t))


def changes(row: dict, kind: str, day: str) -> dict:
    """The keys to write for one check or Create on `day`: a first day that is not there yet, and a last day that is
    earlier. Empty when the row already says it."""
    out = {}
    if not row.get(f"first_{kind}_at"):
        out[f"first_{kind}_at"] = day
    if str(row.get("last_activity_at") or "") < day:
        out["last_activity_at"] = day
    if kind == "create" and str(row.get("last_create_at") or "") < day:
        out["last_create_at"] = day
    return out


class Activity:
    """Writes the days into the tenant's row in the Marketplace store (marketplace.MemoryStore or TableStore)."""

    def __init__(self, store, clock=time.time) -> None:
        self.store, self.clock = store, clock
        self._done: dict[tuple[str, str], str] = {}
        self._failed: dict[tuple[str, str], float] = {}
        self._lock = threading.Lock()

    def due(self, tid: str, kind: str) -> bool:
        """Whether this replica still has to look at the row for (tenant, kind) today."""
        key, now = (tid, kind), self.clock()
        with self._lock:
            if self._done.get(key) == day_of(now):
                return False
            failed = self._failed.get(key)
            return not (failed and now - failed < RETRY_AFTER)

    def _remember(self, tid: str, kind: str, day: str) -> None:
        with self._lock:
            if len(self._done) >= MAX_REMEMBERED:
                self._done = {k: v for k, v in self._done.items() if v == day}
            self._done[(tid, kind)] = day
            self._failed.pop((tid, kind), None)

    def failed(self, tid: str, kind: str) -> None:
        with self._lock:
            self._failed[(tid, kind)] = self.clock()

    def record(self, tid: str, kind: str) -> str:
        """One check or Create for a tenant -> "written", "unchanged", "no_row" or "skipped" (not a tenant id, or
        already handled today). Writes with the row's etag; another write first means read and try again."""
        from . import billing, marketplace
        if kind not in KINDS:
            raise ValueError(f"unknown kind {kind!r}")
        tid = str(tid or "").strip().lower()
        if not marketplace.GUID.match(tid) or not self.due(tid, kind):
            return "skipped"
        day = day_of(self.clock())
        for _ in range(5):
            row, etag = None, ""
            for partition in (marketplace.PARTITION, billing.PARTITION):
                row, etag = self.store.get(partition, tid)
                if row is not None:
                    break
            if row is None:
                self._remember(tid, kind, day)
                return "no_row"
            change = changes(row, kind, day)
            if not change:
                self._remember(tid, kind, day)
                return "unchanged"
            new = {**{k: v for k, v in row.items() if not k.startswith("_")}, **change}
            if self.store.put(new, etag):
                self._remember(tid, kind, day)
                return "written"
        raise RuntimeError("the tenant's row kept changing while it was written")


_activity: Activity | None = None
_activity_lock = threading.Lock()


def activity() -> Activity:
    global _activity
    with _activity_lock:
        if _activity is None:
            from . import marketplace
            _activity = Activity(marketplace.store().store)
        return _activity


def set_activity(a: Activity | None) -> None:
    global _activity
    with _activity_lock:
        _activity = a


def _background(fn) -> None:
    threading.Thread(target=fn, daemon=True, name="krusgraph-activity").start()


def note(tid: str | None, kind: str) -> None:
    """A check or a Create that succeeded, for the tenant of the signed-in token. Does nothing with the switch off,
    without a tenant id, or when this replica already handled the tenant and kind today; else the row is read and
    written in a background thread. Never raises."""
    try:
        if not enabled() or not tid or kind not in KINDS:
            return
        a = activity()
        t = str(tid).strip().lower()
        if not a.due(t, kind):
            return

        def run():
            try:
                a.record(t, kind)
            except Exception as e:  # noqa: BLE001 — logged by type only; the call it came from has already answered
                a.failed(t, kind)
                log.warning("activity day not written (%s)", type(e).__name__)
        _background(run)
    except Exception as e:  # noqa: BLE001 — recording never breaks a call
        log.warning("activity day not written (%s)", type(e).__name__)


# ------------------------------------------------------------------ what counts ----------------------------------------

def tool_kind(name: str, dry_run: bool | None, outcome: str) -> str | None:
    """An MCP tool call -> "check", "create" or None. A check is validate_plan; a Create is a creating tool
    (billing.tool_writes) with dry_run=false. Both only when the answer carried no error (usage.outcome_of: "ok"); a
    Create that answered `started` (kind timeout) is counted when a later call with check set sees it succeed."""
    if outcome != "ok":
        return None
    if name in CHECK_TOOLS:
        return "check"
    from . import billing
    return "create" if billing.tool_writes(name, dry_run) else None


def route_kind(where: str, req: dict, out: dict) -> str | None:
    """A workload route's answer -> "check", "create" or None: /check without an error; a writing route
    (billing.route_writes, /product retire excepted: it removes) with dry_run=false, without an error, and with at
    least one item in `created` when the answer lists them."""
    if not isinstance(out, dict) or "error" in out:
        return None
    if where == "check":
        return "check"
    from . import billing
    if where == "product" or not billing.route_writes(where, req or {}):
        return None
    created = out.get("created")
    if isinstance(created, list) and not created:
        return None
    return "create"


# ------------------------------------------------------------------ the operator's list --------------------------------

def _minus(day: str, n: int) -> str:
    import calendar
    t = calendar.timegm(time.strptime(day, "%Y-%m-%d"))
    return day_of(t - n * DAY)


def _days_between(a: str, b: str) -> int:
    import calendar
    return int((calendar.timegm(time.strptime(b, "%Y-%m-%d")) - calendar.timegm(time.strptime(a, "%Y-%m-%d"))) // DAY)


def merged_days(*rows) -> dict:
    """The four days of a tenant from its rows: the earliest first day and the latest last day."""
    out = {}
    for k in KEYS:
        found = sorted(str(r[k])[:10] for r in rows if r and r.get(k))
        if found:
            out[k] = found[0] if k.startswith("first_") else found[-1]
    return out


def _free_trial(row: dict) -> bool:
    from . import marketplace
    best = marketplace._best(marketplace._subs_of(row))
    return bool(best and best[1].get("free_trial"))


def _test(row: dict) -> bool:
    from . import marketplace
    best = marketplace._best(marketplace._subs_of(row))
    return bool(best and best[1].get("test"))


def _best_sub(row: dict) -> dict:
    from . import marketplace
    best = marketplace._best(marketplace._subs_of(row))
    return best[1] if best else {}


def term_entry(row: dict, today: str) -> dict | None:
    """AR1: the row's entry for "Term ends within 60 days", or None: an active subscription whose term (not a one-month
    term) ends in TERM_NOTICE_DAYS days or fewer, counted from `today`. A term end already passed stays listed (the
    renewal has not reached the row yet) as "passed"."""
    from . import marketplace
    end = str(row.get("term_end") or "")[:10]
    if str(row.get("status") or "") not in marketplace.ACTIVE or not marketplace._DAY.match(end):
        return None
    unit = str(_best_sub(row).get("term_unit") or "")
    if unit == "P1M":
        return None
    try:
        left = _days_between(today, end)
    except ValueError:
        return None
    if left > TERM_NOTICE_DAYS:
        return None
    return {"tenant": str(row.get("RowKey") or "").lower(), "plan": str(row.get("plan") or ""), "test": _test(row),
            "term_unit": TERM_UNITS.get(unit, unit or "not given"), "term_end": end, "days_left": left,
            "notice": "passed" if left < 0 else (f"≤{TERM_SOON_DAYS} days" if left <= TERM_SOON_DAYS else "")}


def report(store, now: float | None = None) -> dict:
    """The operator's list from the Marketplace and trial rows: tenant ids, plans, statuses and days, nothing else."""
    from . import billing, marketplace
    now = time.time() if now is None else now
    today = day_of(now)
    cutoff = _minus(today, QUIET_DAYS)
    bought = {str(r.get("RowKey") or "").lower(): r for r in store.query(marketplace.PARTITION)}
    trials = {str(r.get("RowKey") or "").lower(): r for r in store.query(billing.PARTITION)}
    quiet, no_consent, free_month, suspended, term_ends = [], [], [], [], []
    needs_publishing, published = [], []
    for tid, row in sorted(bought.items()):
        if not marketplace.GUID.match(tid):
            continue
        days = merged_days(row, trials.get(tid))
        status = str(row.get("status") or "")
        base = {"tenant": tid, "plan": str(row.get("plan") or ""), "status": status, "test": _test(row)}
        if status in marketplace.ACTIVE:
            last = days.get("last_activity_at")
            if not last or last < cutoff:
                quiet.append({**base, "last_activity_at": last, "days_since": _days_between(last, today) if last else None,
                              "last_create_at": days.get("last_create_at")})
            if _free_trial(row) and not days.get("first_check_at"):
                free_month.append({**base, "free_trial": "Microsoft Marketplace", "first_check_at": None})
            since = str(_best_sub(row).get("since") or "")[:10] or None
            if row.get("fabric_published_at"):
                published.append({**base, "since": since, "fabric_published_at": str(row["fabric_published_at"])[:10]})
            else:
                needs_publishing.append({**base, "since": since})
        if status in ("Subscribed", "PendingFulfillmentStart") and not row.get("consented"):
            no_consent.append({**base, "consented": False})
        if status == "Suspended":
            suspended.append({**base, "updated_at": str(row.get("updated_at") or "")[:10]})
        if (term := term_entry(row, today)) is not None:
            term_ends.append(term)
    for tid, row in sorted(trials.items()):
        if not marketplace.GUID.match(tid) or billing.exempt(tid):
            continue
        if tid in bought and str(bought[tid].get("status") or "") in marketplace.ACTIVE:
            continue
        ends = str(row.get("trial_ends") or "")
        try:
            running = bool(ends) and now < billing._parse(ends)
        except ValueError:
            running = False
        days = merged_days(row, bought.get(tid))
        if running and not days.get("first_check_at"):
            free_month.append({"tenant": tid, "plan": "", "status": "trial", "test": False,
                               "free_trial": "Krusgraph trial", "first_seen": str(row.get("first_seen") or "")[:10],
                               "trial_ends": ends[:10], "days_left": billing.days_left(ends, now), "first_check_at": None})
    quiet.sort(key=lambda e: e["last_activity_at"] or "")
    term_ends.sort(key=lambda e: (e["term_end"], e["tenant"]))
    needs_publishing.sort(key=lambda e: (e["since"] or "", e["tenant"]))
    from . import renewal_watch
    renewal = {"renewal_off": renewal_watch.entries(bought, trials, today),                # RENEW1
               "microsoft_answers": renewal_watch.last_answers(bought, today)} if renewal_watch.enabled() else {}
    return {**renewal, "what": "Quiet and stuck customers, by Microsoft Entra tenant id. Days and statuses only: no names, e-mail "
                    "addresses or contact details are kept, and nothing is sent from this list.",
            "today": today, "quiet_days": QUIET_DAYS,
            "recording": "on" if enabled() else f"off ({FLAG} is not set: no activity days are written)",
            "counts": {"customers": len(bought), "trials": len(trials), "quiet": len(quiet), "no_consent": len(no_consent),
                       "free_month": len(free_month), "suspended": len(suspended), "term_ends": len(term_ends),
                       "needs_publishing": len(needs_publishing), "published": len(published)},
            "term_notice": TERM_NOTICE, "publish_notice": PUBLISH_NOTICE,
            "quiet": quiet, "no_consent": no_consent, "free_month": free_month, "suspended": suspended,
            "term_ends": term_ends, "needs_publishing": needs_publishing, "published": published}


def report_from_store() -> dict:
    """The list from the process's store; a store that cannot be read gives an empty list that says so (the error's
    type only)."""
    from . import marketplace
    try:
        return report(marketplace.store().store)
    except Exception as e:  # noqa: BLE001
        return {"what": "Quiet and stuck customers.", "error": f"the table could not be read ({type(e).__name__})",
                "today": day_of(time.time()), "quiet_days": QUIET_DAYS,
                "recording": "on" if enabled() else f"off ({FLAG} is not set)", "counts": {},
                "term_notice": TERM_NOTICE, "publish_notice": PUBLISH_NOTICE, "quiet": [], "no_consent": [],
                "free_month": [], "suspended": [], "term_ends": [], "needs_publishing": [], "published": []}


# ------------------------------------------------------------------ AU1: marked published in Fabric ---------------

def publish_key(token: str, day: str) -> str:
    """The value the page's buttons post instead of the metrics token: an HMAC of the day with the token, so the page
    never carries the token, a page from another site cannot know it, and it stops working after a day."""
    return hmac.new(token.encode(), f"au1-publish|{day}".encode(), hashlib.sha256).hexdigest()[:40]


def publish_key_ok(token: str, given: str, now: float | None = None) -> bool:
    """True for today's key or yesterday's (a page opened just before midnight UTC)."""
    now = time.time() if now is None else now
    given = (given or "").strip()
    if len(token) < 32 or not given:
        return False
    return any(hmac.compare_digest(given.encode(), publish_key(token, day_of(now - n * DAY)).encode()) for n in (0, 1))


def mark_published(store, tid: str, on: bool = True, now: float | None = None) -> bool:
    """Write (on) or clear the day the operator added the tenant to the workload's publish list in Fabric, in the
    tenant's Marketplace row. False when the tenant has no Marketplace row; nothing else is created or changed."""
    from . import marketplace
    tid = str(tid or "").strip().lower()
    if not marketplace.GUID.match(tid):
        return False
    day = day_of(time.time() if now is None else now)
    for _ in range(5):
        row, etag = store.get(marketplace.PARTITION, tid)
        if row is None:
            return False
        kept = {k: row[k] for k in marketplace.KEPT_KEYS if k in row and k != "fabric_published_at"}
        if on:
            kept["fabric_published_at"] = str(row.get("fabric_published_at") or day)[:10]
        out = marketplace.tenant_row(tid, marketplace._subs_of(row), kept)
        if store.put(out, etag):
            return True
    raise RuntimeError("the tenant's row kept changing while it was written")


# ------------------------------------------------------------------ the page -------------------------------------------

def login_html(wrong: bool = False) -> str:
    """The form a browser gets instead of the list: the token goes in a POST body, never in the address."""
    from .usage_metrics import _page
    msg = '<p class="warn">That token was not right.</p>' if wrong else ""
    return _page("Krusgraph customers", "<h1>Quiet and stuck customers</h1>" + msg +
                 '<form method="post" action="/admin/customers"><label for="t">Metrics token</label><br>'
                 '<input id="t" name="token" type="password" autocomplete="current-password" size="40" required><br>'
                 '<button type="submit">Show</button></form>')


SECTIONS = (
    ("quiet", "Active, no check or Create in {n} days",
     (("tenant", "tenant id"), ("plan", "plan"), ("last_activity_at", "last activity"), ("days_since", "days"),
      ("last_create_at", "last Create"))),
    ("no_consent", "Bought, the app not approved by an administrator",
     (("tenant", "tenant id"), ("plan", "plan"), ("status", "status"))),
    ("free_month", "Free month, no first check",
     (("tenant", "tenant id"), ("free_trial", "free month"), ("plan", "plan"), ("trial_ends", "trial ends"))),
    ("suspended", "Suspended",
     (("tenant", "tenant id"), ("plan", "plan"), ("updated_at", "since"))),
    ("term_ends", "Term ends within {t} days",
     (("tenant", "tenant id"), ("plan", "plan"), ("term_unit", "term"), ("term_end", "term ends"),
      ("days_left", "days left"), ("notice", "notice"))),
    ("needs_publishing", "Needs Fabric publishing",
     (("tenant", "tenant id"), ("plan", "plan"), ("since", "subscribed since"))),
    ("published", "Marked published in Fabric",
     (("tenant", "tenant id"), ("plan", "plan"), ("since", "subscribed since"), ("fabric_published_at", "marked"))),
)
BUTTONS = {"needs_publishing": ("1", "Marked published"), "published": ("0", "Clear the mark")}
PUBLISH_NOTICE = ("These organisations have an active subscription, and the engine already answers them. Fabric shows them "
                  "the Krusgraph item only when their tenant id is on the workload's publish list: in Fabric, OneLake "
                  "catalog, Govern, Workloads, Krusgraph.Modeler, the Publish tab, Selected tenants (up to 20 tenants "
                  "in all). The app cannot read that list. Add the tenant there, publish, then mark it here. The app "
                  "sends nothing.")
TERM_NOTICE = ("The term end is the one Microsoft gives for the subscription's current term; one-month terms renew every "
               "month and are not listed. Whether a customer is on an introductory private offer is not known to the "
               "app: check that in Partner Center (the offer's private offers) before you give notice. Give notice "
               "yourself, 60 and 30 days before the term ends; the app sends nothing.")


def report_html(rep: dict, key: str = "") -> str:
    """The list as a page. With `key` (publish_key), the two publishing sections get a button per tenant."""
    from .usage_metrics import _esc, _page
    parts = ["<h1>Quiet and stuck customers</h1>",
             f'<p class="note">Today {_esc(rep["today"])} (UTC). Activity days: {_esc(rep["recording"])}. '
             "Read customer by customer; nothing is sent from this page.</p>"]
    if rep.get("error"):
        parts.append(f'<p class="warn">{_esc(rep["error"])}.</p>')
    if rep.get("marked"):
        parts.append(f'<p class="note">Marked published in Fabric: {_esc(rep["marked"])}.</p>')
    if "renewal_off" in rep:                                # RENEW1: only while KRUSGRAPH_RENEWAL_WATCH is on
        from . import renewal_watch
        parts.append(renewal_watch.section_html(rep["renewal_off"], key) + renewal_watch.answers_html(rep["microsoft_answers"]))
    for section, title, cols in SECTIONS:
        items = rep.get(section) or []
        parts.append(f"<h2>{_esc(title.format(n=rep['quiet_days'], t=TERM_NOTICE_DAYS))} ({len(items)})</h2>")
        if section == "term_ends":
            parts.append(f'<p class="note">{_esc(rep.get("term_notice") or TERM_NOTICE)}</p>')
        if section == "needs_publishing":
            parts.append(f'<p class="note">{_esc(rep.get("publish_notice") or PUBLISH_NOTICE)}</p>')
        if not items:
            parts.append('<p class="note">None.</p>')
            continue
        button = BUTTONS.get(section) if key else None
        head = "".join(f"<th>{_esc(label)}</th>" for _, label in cols) + ("<th></th>" if button else "")
        body = "".join("<tr>" + "".join(
            f"<td>{_esc(_cell(k, i.get(k)))}"
            f"{' (test)' if k == 'tenant' and i.get('test') else ''}</td>" for k, _ in cols)
            + (_button(key, i["tenant"], *button) if button else "") + "</tr>" for i in items)
        parts.append(f'<div class="wrap"><table><tr>{head}</tr>{body}</table></div>')
    parts.append('<p class="note">"None recorded" can also mean that the activity days were switched on less than '
                 f"{_esc(rep['quiet_days'])} days ago.</p>")
    return _page("Krusgraph customers", "".join(parts))


def _cell(k: str, v) -> str:
    if v is None or v == "":
        return {"last_activity_at": "none recorded", "since": "not recorded"}.get(k, "")
    return v


def _button(key: str, tid: str, value: str, label: str) -> str:
    from .usage_metrics import _esc
    return ('<td><form method="post" action="/admin/customers">'
            f'<input type="hidden" name="publish_key" value="{_esc(key)}">'
            f'<input type="hidden" name="tenant" value="{_esc(tid)}">'
            f'<input type="hidden" name="published" value="{value}">'
            f'<button type="submit">{_esc(label)}</button></form></td>')

