"""ORGLOG1 (29 December 2026): which organisations have used Krusgraph and how far each got, for the operator's page
/admin/organisations. Off unless KRUSGRAPH_ORG_LOG=1. Off, nothing here reads or writes, the page does not exist, and
every answer is as before.

What is kept, one row per organisation (the Microsoft Entra tenant id, `tid`, of a validated sign-in), and nothing else:

  first_sign_in_at, first_tool_ok_at, first_validate_plan_at     onboarding_funnel.py's three steps, days only
  first_create_at    the day of the first create that succeeded; "check" and "create" are activity.py's
  last_day           the latest day with a sign-in or a call
  days, days_n       the latest DAYS_KEPT days with a sign-in or a call (so a day is counted once), and their number ever
  calls              tool calls: on the MCP addresses and /app, and the Fabric item's requests that ran or were refused
                     by the licence check (the item's sign-in, its status polling and rate-limited requests are not calls)
  last_error         the KIND of the latest call's error (consent, capacity, ...), empty when that call ended well
  users              {salted hash: latest day} of the people of the last PEOPLE_DAYS days, billing.user_hash, exactly as
                     the trial counts them; the page shows only their number
  name, ours         what the operator typed: the organisation's name, and whether it is one of the operator's own

One more row, NOBODY: the tool calls that came with no sign-in at all, as a number with its days and latest error kind.
The hosted addresses refuse such a call before any tool runs, so there it stays empty; a server run without Entra
sign-in has only these. They are never guessed to be an organisation's.

KRUSGRAPH_ORG_LOG_OURS lists the operator's own tenant ids: they are "ours" whatever the row says.
KRUSGRAPH_ORG_LOG_SKIP lists tenant ids that are never counted (an organisation that objected).

Never a user id, a name or e-mail address of a person, an IP address, a time of day, a workspace, item, table or column
name, a row value, a prompt or an argument. A name is typed, never looked up. No log line names a tenant id.

Where: the table of the trials and the Marketplace rows (tenant_access.raw_store()), PartitionKey "orglog", RowKey the
tenant id. tools/table_backup.py leaves the partition out, so a deleted row is not kept in a backup.

Few writes: each replica adds up in memory and writes an organisation's row at most once in FLUSH_EVERY seconds, from a
thread of its own, never from a call. A write reads the row, ADDS this replica's numbers and replaces it only if nobody
wrote in between (the row's etag), else it reads again, so two replicas never lose each other's counts. What could not
be written stays in memory for the next try. A write whose answer never came is tried again, so a count can then be a
little high. A failure is logged by its type and never reaches the call.

Deleted: a hash PEOPLE_DAYS days after that person's latest day and a whole row KEEP_DAYS days after the organisation's
latest day, by the sweep every TIDY_EVERY seconds on each replica; one organisation, or all, from the page at once. With
the switch off no sweep runs: delete all on the page first, then turn it off (docs/USAGE.md).
"""
from __future__ import annotations

import atexit
import json
import logging
import os
import re
import threading
import time

from .activity import day_of
from .onboarding_funnel import _GUID, PARTITION as FUNNEL_PARTITION, STEPS as FUNNEL_STEPS

FLAG = "KRUSGRAPH_ORG_LOG"
SKIP = "KRUSGRAPH_ORG_LOG_SKIP"   # tenant ids that are never counted: an organisation that objected
OURS = "KRUSGRAPH_ORG_LOG_OURS"   # tenant ids, separated by commas, that are the operator's own: "ours" without a tick
PARTITION = "orglog"
PATH = "/admin/organisations"
NOBODY = "not-signed-in"        # RowKey of the one row for calls with no sign-in at all: a number, no organisation
FLUSH_EVERY = 300               # seconds between two writes of one organisation's row by one replica
TIDY_EVERY = 6 * 3600           # seconds between two sweeps per replica
KEEP_DAYS = 180                 # a row is deleted this long after the organisation's latest day
PEOPLE_DAYS = 30                # billing.USER_WINDOW_DAYS: the trial's window
DAYS_KEPT = 40
MAX_PENDING = 5000              # organisations one replica holds between two writes
NAME_MAX = 80
MAX_PEOPLE = 700                # hashes per organisation: a Table Storage string holds 32 768 characters, a hash with its day 42
DAY = 86400
STEPS = (*FUNNEL_STEPS, ("create", "first_create_at", "First create in Fabric"))
FIELD = {s: f for s, f, _ in STEPS}
# a step's earlier steps; a create needs no validate_plan, so it does not claim one
IMPLIED = {"sign_in": ("sign_in",), "tool_ok": ("sign_in", "tool_ok"), "validate_plan": ("sign_in", "tool_ok", "validate_plan"),
           "create": ("sign_in", "tool_ok", "create")}
COUNTED = ("/mcp and /mcp/connect (AI clients)", "/mcp/read (the read-only address)", "/app (the page on this site)",
           "the Krusgraph item in Fabric")
_ON = {"1", "true", "yes", "on"}

log = logging.getLogger("krusgraph.org_log")


def enabled(environ=None) -> bool:
    return (os.environ if environ is None else environ).get(FLAG, "0").strip().lower() in _ON


def _listed(setting: str, tid: str) -> bool:
    from .tenant_access import _ids
    return tid in _ids(os.environ.get(setting, ""))


def skipped(tid: str) -> bool:
    return _listed(SKIP, tid)


def _salt() -> str:
    """The trial's salt; without it, the one /metrics counts people with. Without either no hash is made."""
    return os.environ.get("KRUSGRAPH_USER_HASH_SALT", "").strip() or os.environ.get("KRUSGRAPH_USAGE_SALT", "").strip()


def _loads(text, kind):
    try:
        got = json.loads(text or "null")
    except (TypeError, ValueError):
        got = None
    return got if isinstance(got, kind) else kind()


def _clean(row: dict | None) -> dict:
    return {k: v for k, v in (row or {}).items() if not str(k).startswith(("_", "odata.")) and k != "Timestamp"}


def _recent(users: dict, now: float) -> dict:
    cutoff = day_of(now - PEOPLE_DAYS * DAY)
    return {h: d for h, d in users.items() if isinstance(d, str) and d > cutoff}


# ------------------------------------------------------------------ one replica's numbers since its latest write ------

def _empty() -> dict:
    return {"calls": 0, "days": [], "first": {}, "users": {}, "error": None}


def _combine(old: dict, new: dict) -> dict:
    """Two sets of numbers not yet written, the older first."""
    return {"calls": old["calls"] + new["calls"], "days": sorted({*old["days"], *new["days"]}),
            "first": {f: min(d for d in (old["first"].get(f), new["first"].get(f)) if d) for f in {**old["first"], **new["first"]}},
            "users": {h: max(old["users"].get(h, ""), new["users"].get(h, "")) for h in {**old["users"], **new["users"]}},
            "error": old["error"] if new["error"] is None else new["error"]}


def merged(row: dict | None, tid: str, add: dict, now: float) -> dict:
    """The organisation's row with one replica's numbers added. Pure: the same for the write and for the page."""
    out = {**_clean(row), "PartitionKey": PARTITION, "RowKey": tid}
    out["calls"] = int(out.get("calls") or 0) + add["calls"]
    for f, day in add["first"].items():
        out[f] = min(d for d in (str(out.get(f) or ""), day) if d)
    known = _loads(out.get("days"), list)
    # a day older than the oldest one still listed was counted before it left the list
    fresh = [d for d in add["days"] if d not in known and not (len(known) >= DAYS_KEPT and d < known[0])]
    known = sorted([*known, *fresh])
    out["days"], out["days_n"] = json.dumps(known[-DAYS_KEPT:]), int(out.get("days_n") or 0) + len(fresh)
    out["last_day"] = max([str(out.get("last_day") or ""), *add["days"]])
    users = _loads(out.get("users"), dict)
    for h, day in add["users"].items():
        users[h] = max(str(users.get(h) or ""), day)
    users = dict(sorted(_recent(users, now).items(), key=lambda kv: kv[1])[-MAX_PEOPLE:])
    out["users"] = json.dumps(users, sort_keys=True)
    if add["error"] is not None:
        out["last_error"] = add["error"]
    return out


class OrgLog:
    """This replica's numbers, and the rows. `store` is a marketplace.MemoryStore or TableStore; None: the process's,
    looked up at each write. `background`: start the thread that writes and sweeps."""

    def __init__(self, store=None, clock=time.time, background: bool = True) -> None:
        self._store, self.clock, self.background = store, clock, background
        self._pending: dict[str, dict] = {}
        self._lock = threading.Lock()            # the numbers in memory
        self._writing = threading.Lock()         # one write, change or deletion of rows at a time in this replica
        self._thread: threading.Thread | None = None
        self._tidied = 0.0

    def store(self):
        if self._store is not None:
            return self._store
        from . import tenant_access
        return tenant_access.raw_store()

    # -- counting (never touches the table) -------------------------------------------------------------------
    def add(self, tid, oid=None, step: str = "sign_in", calls: int = 0, error: str | None = None) -> None:
        tid = str(tid or "").strip().lower()
        if tid == NOBODY:
            step, oid = "", None
        elif not _GUID.match(tid) or skipped(tid):
            return
        day, salt = day_of(self.clock()), _salt()
        new = {"calls": calls, "days": [day], "first": {FIELD[s]: day for s in IMPLIED.get(step, ())}, "users": {}, "error": error}
        if oid and salt:
            from .billing import user_hash
            new["users"][user_hash(tid, str(oid), salt)] = day
        with self._lock:
            if tid not in self._pending and len(self._pending) >= MAX_PENDING:
                return
            self._pending[tid] = _combine(self._pending.get(tid) or _empty(), new)
        self.start()

    # -- writing ----------------------------------------------------------------------------------------------
    def _take(self, tid: str) -> dict | None:
        with self._lock:
            return self._pending.pop(tid, None)

    def _give_back(self, tid: str, add: dict) -> None:
        with self._lock:
            self._pending[tid] = _combine(add, self._pending[tid]) if tid in self._pending else add

    def _change(self, store, tid: str, fn) -> dict | None:
        """Read, change and replace with the etag; another replica's write first means read and try again. `fn` gets the
        row (None when there is none) and returns the new one, or None to leave it."""
        for _ in range(8):
            row, etag = store.get(PARTITION, tid)
            new = fn(row)
            if new is None:
                return None
            if store.put(new, etag if row is not None else ""):
                return new
        raise RuntimeError("the organisation's row kept changing while it was written")

    def _write(self, store, tid: str) -> bool:
        add = self._take(tid)
        if add is None:
            return False
        try:
            self._change(store, tid, lambda row: merged(row, tid, add, self.clock()))
        except BaseException:
            self._give_back(tid, add)
            raise
        return True

    def flush(self) -> int:
        """Write what this replica has counted. Stops at the first failure (the table is away): the rest stays in memory."""
        done = 0
        with self._writing:
            with self._lock:
                waiting = list(self._pending)
            try:
                store = self.store() if waiting else None
                for tid in waiting:
                    done += self._write(store, tid)
            except Exception as e:  # noqa: BLE001 — by type only, never the tenant id
                log.warning("organisation rows not written (%s); kept in memory for the next try", type(e).__name__)
        return done

    def tidy(self) -> dict:
        """The sweep: rows KEEP_DAYS days after their latest day, and hashes PEOPLE_DAYS days after theirs."""
        out, now = {"rows": 0, "people": 0}, self.clock()
        oldest = day_of(now - KEEP_DAYS * DAY)
        with self._writing:
            store = self.store()
            for listed in store.query(PARTITION):
                tid = str(listed.get("RowKey") or "")
                if str(listed.get("last_day") or "") <= oldest:
                    row, _ = store.get(PARTITION, tid)               # read again: it may have come back since the listing
                    if row is not None and str(row.get("last_day") or "") <= oldest:
                        out["rows"] += bool(store.delete(PARTITION, tid))
                    continue
                users = _loads(listed.get("users"), dict)
                if len(_recent(users, now)) < len(users):
                    def drop(row):
                        return row and {**_clean(row), "users": json.dumps(_recent(_loads(row.get("users"), dict), now), sort_keys=True)}
                    self._change(store, tid, drop)
                    out["people"] += len(users) - len(_recent(users, now))
        return out

    def turn(self) -> None:
        """One turn of the thread: write, and every TIDY_EVERY seconds sweep. Never raises."""
        self.flush()
        if self.clock() - self._tidied >= TIDY_EVERY:
            try:
                self.tidy()
                self._tidied = self.clock()
            except Exception as e:  # noqa: BLE001 — the next turn tries again
                log.warning("organisation sweep failed (%s)", type(e).__name__)

    def start(self) -> None:
        if not self.background or (self._thread is not None and self._thread.is_alive()):
            return

        def loop():
            while True:
                time.sleep(FLUSH_EVERY)
                if enabled():
                    self.turn()
        with self._lock:
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=loop, name="krusgraph-org-log", daemon=True)
                self._thread.start()

    # -- the operator's changes -------------------------------------------------------------------------------
    def save(self, tid: str, name: str, ours: bool) -> bool:
        """The typed name and the "ours" mark. False when the organisation has no row; none is created for a typed id."""
        tid = str(tid or "").strip().lower()
        if not _GUID.match(tid):
            return False
        name = " ".join(re.sub(r"[\x00-\x1f\x7f]", " ", str(name or "")).split())[:NAME_MAX]
        with self._writing:
            store = self.store()
            self._write(store, tid)                          # an organisation seen in the last minutes gets its row now
            return self._change(store, tid, lambda row: row and {**_clean(row), "name": name, "ours": bool(ours)}) is not None

    def delete(self, tid: str) -> bool:
        """One organisation's row, its onboarding days (the same days, onboarding_funnel.py) and what this replica still
        held. Another replica can hold up to FLUSH_EVERY seconds of calls, and a new call starts a new row."""
        tid = str(tid or "").strip().lower()
        if not _GUID.match(tid):
            return False
        with self._writing:
            store = self.store()
            gone = store.delete(PARTITION, tid)
            gone = store.delete(FUNNEL_PARTITION, tid) or gone
            return self._take(tid) is not None or gone

    def delete_all(self) -> int:
        """Every row of this partition: before the switch is turned off. The onboarding days have a switch of their own."""
        with self._writing:
            store, n = self.store(), 0
            with self._lock:
                self._pending.clear()
            while rows := store.query(PARTITION):
                gone = sum(bool(store.delete(PARTITION, str(r.get("RowKey") or ""))) for r in rows)
                n += gone
                if not gone:
                    break
            return n

    # -- the page's numbers -----------------------------------------------------------------------------------
    def rows(self) -> dict[str, dict]:
        """The stored rows with what this replica has not written yet, and with the earlier first days other rows hold
        (onboarding_funnel.py's, activity.py's in the subscription and trial rows). An organisation is listed only when
        it has a row here or calls in memory."""
        from . import activity, billing, marketplace
        now = self.clock()
        with self._writing:                                  # between a write's two halves a call would count twice
            store = self.store()
            stored = {str(r.get("RowKey") or "").lower(): _clean(r) for r in store.query(PARTITION)}
            with self._lock:
                waiting = dict(self._pending)
        out = {t: r for t, r in stored.items() if _GUID.match(t) or t == NOBODY}
        for tid, add in waiting.items():
            out[tid] = merged(out.get(tid), tid, add, now)
        funnel, bought, trials = ({str(r.get("RowKey") or "").lower(): r for r in store.query(p)} if out else {}
                                  for p in (FUNNEL_PARTITION, marketplace.PARTITION, billing.PARTITION))
        for tid, row in out.items():
            if tid == NOBODY:
                continue
            days = activity.merged_days(bought.get(tid), trials.get(tid))
            older = {**{f: (funnel.get(tid) or {}).get(f) for _, f, _ in FUNNEL_STEPS}, "first_create_at": days.get("first_create_at")}
            checked = [d for d in (older["first_validate_plan_at"], days.get("first_check_at")) if d]
            older["first_validate_plan_at"] = min(checked) if checked else None
            for f, d in older.items():
                found = [x for x in (row.get(f), d) if x]
                if found:
                    row[f] = min(found)
            seen = [row[f] for f in FIELD.values() if row.get(f)]
            row["first_sign_in_at"] = min(seen) if seen else ""      # an earlier create or check was signed in too
        return out


# ------------------------------------------------------------------ the process's own ----------------------------------

_org_log: OrgLog | None = None
_org_log_lock = threading.Lock()


def org_log() -> OrgLog:
    global _org_log
    with _org_log_lock:
        if _org_log is None:
            _org_log = OrgLog()
        return _org_log


def set_org_log(o: OrgLog | None) -> None:
    global _org_log
    with _org_log_lock:
        _org_log = o


def signed_in(tid, oid=None) -> None:
    """A validated sign-in, or a request of the Fabric item. Never raises; nothing with the switch off."""
    try:
        if enabled() and tid:
            org_log().add(tid, oid)
    except Exception as e:  # noqa: BLE001 — counting never breaks a call
        log.warning("organisation not counted (%s)", type(e).__name__)


def called(tid, oid=None, outcome: str = "ok", kind: str | None = None) -> None:
    """One tool call or request of the item: `outcome` is "ok" or the error's kind, `kind` activity.py's "check" or
    "create" when it was one that succeeded. Never raises; nothing with the switch off."""
    try:
        if not enabled() or not tid:
            return
        from .usage_metrics import _KIND_OK, _clean as clean_kind
        ok = outcome == "ok"
        step = {"check": "validate_plan", "create": "create"}.get(kind or "", "tool_ok") if ok else "sign_in"
        org_log().add(tid, oid, step=step, calls=1, error="" if ok else clean_kind(outcome, _KIND_OK))
    except Exception as e:  # noqa: BLE001 — counting never breaks a call
        log.warning("organisation not counted (%s)", type(e).__name__)


@atexit.register
def _flush_at_exit() -> None:
    if _org_log is not None and _org_log.background and enabled():
        _org_log.flush()


# ------------------------------------------------------------------ the page -------------------------------------------

def _entry(tid: str, row: dict, now: float) -> dict:
    days = {f: str(row.get(f) or "") for f in FIELD.values()}
    reached = [(label, days[f]) for _, f, label in STEPS if days[f]]
    return {"tenant": tid, "name": str(row.get("name") or ""), "ours": bool(row.get("ours")) or _listed(OURS, tid),
            "ours_by_setting": _listed(OURS, tid),
            "first_day": days["first_sign_in_at"], "last_day": str(row.get("last_day") or ""),
            "days_active": int(row.get("days_n") or 0), "tool_calls": int(row.get("calls") or 0),
            "people_30_days": len(_recent(_loads(row.get("users"), dict), now)) if _salt() else None,
            "reached": reached[-1][0] if reached else "", "reached_on": reached[-1][1] if reached else "",
            **days, "last_error": str(row.get("last_error") or "")}


def report(o: OrgLog | None = None) -> dict:
    """What the page shows, as JSON. A table that cannot be read gives an empty list that says so (the error's type)."""
    o = o or org_log()
    now = o.clock()
    error = None
    try:
        entries = [_entry(t, r, now) for t, r in o.rows().items()]
    except Exception as e:  # noqa: BLE001
        entries, error = [], f"The table could not be read ({type(e).__name__})"
    nobody = next((e for e in entries if e["tenant"] == NOBODY), None)
    entries = [e for e in entries if e is not nobody]
    entries.sort(key=lambda e: e["tenant"])
    entries.sort(key=lambda e: e["last_day"], reverse=True)
    others, ours = [e for e in entries if not e["ours"]], [e for e in entries if e["ours"]]
    week, month = day_of(now - 6 * DAY), day_of(now - 29 * DAY)
    return {"what": "Organisations that have signed in to Krusgraph, by Microsoft Entra tenant id. People are only a number: "
                    "no user id, name, e-mail address, IP address, workspace, table or column name, prompt or argument is kept.",
            "today": day_of(now), "counted": list(COUNTED), "keep_days": KEEP_DAYS, "people_days": PEOPLE_DAYS,
            "people_counted": bool(_salt()), "error": error,
            "totals": {"organisations": len(others), "active_7_days": sum(e["last_day"] >= week for e in others),
                       "active_30_days": sum(e["last_day"] >= month for e in others),
                       "tool_calls": sum(e["tool_calls"] for e in others),
                       "people_30_days": sum(e["people_30_days"] or 0 for e in others) if _salt() else None,
                       "steps": [{"step": s, "label": label, "organisations": sum(bool(e[f]) for e in others)} for s, f, label in STEPS]},
            "not_signed_in": {f: nobody[f] if nobody else empty for f, empty in
                              (("tool_calls", 0), ("days_active", 0), ("last_day", ""), ("last_error", ""))},
            "organisations": others, "ours": ours}


def change(action: str, tid: str = "", name: str = "", ours: bool = False, confirmed: bool = False,
           o: OrgLog | None = None) -> str:
    """One change from the page -> the line the page shows. A deletion needs its box ticked."""
    o = o or org_log()
    if action in ("delete", "delete_all") and not confirmed:
        return "Nothing was deleted: tick the box beside the button first."
    try:
        if action == "save":
            return "Saved." if o.save(tid, name, ours) else "Not saved: there is no row for that tenant id."
        if action == "delete":
            return "Deleted." if o.delete(tid) else "There was no row for that tenant id."
        if action == "delete_all":
            return f"Deleted: {o.delete_all()} rows. Turn {FLAG} off now, or new calls start new rows."
        return "Nothing was changed: unknown action."
    except Exception as e:  # noqa: BLE001 — by type only
        return f"The table could not be changed ({type(e).__name__}). Look at the list before you try again."


CSS = ("main{max-width:1180px}td{vertical-align:top}code{font-size:.85em;color:#555}.org b{display:block}"
       "details form{border-top:1px solid #ddd;padding:6px 0;white-space:normal}summary{cursor:pointer}.err{color:#a11}"
       "@media (max-width:720px){.orgs tr:first-child{display:none}.orgs tr{display:block;border:1px solid #ddd;border-radius:8px;"
       "margin:0 0 10px;padding:6px 10px}.orgs td,.orgs td.n{display:flex;justify-content:space-between;gap:12px;text-align:right;"
       "border:0;padding:3px 0;white-space:normal}.orgs td.org{display:block;text-align:left}.orgs td.org code{overflow-wrap:anywhere}"
       ".orgs td[data-l]::before{content:attr(data-l);color:#555;text-align:left}}"
       "@media (prefers-color-scheme:dark){code,.orgs td[data-l]::before{color:#aaa}.err{color:#f99}.orgs tr,details form{border-color:#333}}")


def login_html(wrong: bool = False) -> str:
    """The form a browser gets instead of the list: the token goes in a POST body, never in the address."""
    from .usage_metrics import _page
    msg = '<p class="warn">That token was not right.</p>' if wrong else ""
    return _page("Krusgraph organisations", "<h1>Organisations</h1>" + msg +
                 f'<form method="post" action="{PATH}"><label for="t">Metrics token</label><br>'
                 '<input id="t" name="token" type="password" autocomplete="current-password" size="40" required><br>'
                 '<button type="submit">Show</button></form>', "input{max-width:100%;box-sizing:border-box}")


def _hidden(key: str, action: str, tid: str = "") -> str:
    from .usage_metrics import _esc
    return (f'<form method="post" action="{PATH}"><input type="hidden" name="publish_key" value="{_esc(key)}">'
            f'<input type="hidden" name="action" value="{action}">'
            + (f'<input type="hidden" name="tenant" value="{_esc(tid)}">' if tid else ""))


def _edit(e: dict, key: str) -> str:
    from .usage_metrics import _esc
    steps = "".join(f"<br>{_esc(label)}: {_esc(e[f] or 'not yet')}" for _, f, label in STEPS)
    return (f'<details><summary>Edit</summary><p class="note">Steps, by UTC day:{steps}</p>'
            + _hidden(key, "save", e["tenant"])
            + f'<label>Name <input name="name" maxlength="{NAME_MAX}" value="{_esc(e["name"])}"></label><br>'
            + ("Ours, by the setting KRUSGRAPH_ORG_LOG_OURS (left out of the totals)<br>" if e["ours_by_setting"] else
               f'<label><input type="checkbox" name="ours" value="1"{" checked" if e["ours"] else ""}> Ours (left out of the totals)</label><br>')
            + '<button type="submit">Save</button></form>' + _hidden(key, "delete", e["tenant"])
            + '<label><input type="checkbox" name="confirm" value="1" required> Delete this row for good</label><br>'
            '<button type="submit">Delete</button></form></details>')


def _table(entries: list[dict], key: str) -> str:
    from .usage_metrics import _esc
    if not entries:
        return '<p class="note">None.</p>'
    heads = ("Organisation", "Latest day", "First day", "Days active", "Tool calls", "People, 30 days", "How far", "Latest call's error")
    body = []
    for e in entries:
        name = f'<b>{_esc(e["name"])}</b>' if e["name"] else '<b class="note">No name yet</b>'
        people = "not counted" if e["people_30_days"] is None else f'{e["people_30_days"]}{"+" if e["people_30_days"] >= MAX_PEOPLE else ""}'
        error = f'<span class="err">{_esc(e["last_error"])}</span>' if e["last_error"] else "none"
        body.append(f'<tr><td class="org">{name}<code>{_esc(e["tenant"])}</code>{_edit(e, key)}</td><td data-l="{heads[1]}">{_esc(e["last_day"])}</td>'
                    f'<td data-l="{heads[2]}">{_esc(e["first_day"])}</td><td class="n" data-l="{heads[3]}">{e["days_active"]}</td>'
                    f'<td class="n" data-l="{heads[4]}">{e["tool_calls"]}</td><td class="n" data-l="{heads[5]}">{people}</td>'
                    f'<td data-l="{heads[6]}">{_esc(e["reached"])}</td><td data-l="{heads[7]}">{error}</td></tr>')
    head = "".join(f'<th{" class=n" if h in heads[3:6] else ""}>{_esc(h)}</th>' for h in heads)
    return f'<div class="wrap"><table class="orgs"><tr>{head}</tr>{"".join(body)}</table></div>'


def report_html(rep: dict, key: str, said: str = "") -> str:
    """The list as a page. `key` is activity.publish_key: the page never holds the token, and another site's page cannot
    know the key."""
    from .usage_metrics import _esc, _page
    t = rep["totals"]
    parts = ["<h1>Organisations</h1>", f'<p class="note">Today {rep["today"]} (UTC). Counted: {_esc("; ".join(rep["counted"]))}. '
             "A connection that never signed in, or a sign-in that was refused, has no organisation and is not here. The other replica's latest calls appear within five minutes.</p>"]
    if said:
        parts.append(f'<p class="warn" role="status">{_esc(said)}</p>')
    if rep["error"]:
        parts.append(f'<p class="warn">{_esc(rep["error"])}.</p>')
    if not rep["people_counted"]:
        parts.append('<p class="warn">People are not counted: neither KRUSGRAPH_USER_HASH_SALT nor KRUSGRAPH_USAGE_SALT is set.</p>')
    tiles = [(t["organisations"], "organisations"), (t["active_7_days"], "active, 7 days"), (t["active_30_days"], "active, 30 days"),
             (t["tool_calls"], "tool calls"), ("–" if t["people_30_days"] is None else t["people_30_days"], "people, 30 days")]
    parts.append('<h2>Totals, without our own</h2><div class="tiles">' + "".join(f'<div class="tile"><b>{n}</b>{w}</div>' for n, w in tiles) + "</div>")
    parts.append("<h2>How far they got</h2>" + '<div class="wrap"><table><tr><th>step</th><th class="n">organisations</th></tr>' + "".join(
        f'<tr><td>{_esc(s["label"])}</td><td class="n">{s["organisations"]}</td></tr>' for s in t["steps"]) + "</table></div>")
    parts.append(f'<h2>Organisations ({len(rep["organisations"])})</h2>' + _table(rep["organisations"], key))
    parts.append(f'<h2>Our own ({len(rep["ours"])})</h2>' + _table(rep["ours"], key))
    n = rep["not_signed_in"]
    parts.append("<h2>Not signed in</h2>" + (f'<p>{n["tool_calls"]} tool calls with no sign-in, on {n["days_active"]} days, the latest '
                 f'{_esc(n["last_day"])}' + (f', which ended in <span class="err">{_esc(n["last_error"])}</span>' if n["last_error"] else "")
                 + ". They belong to no organisation and are in no total.</p>" if n["tool_calls"] else
                 '<p class="note">No tool call without a sign-in. The hosted addresses refuse one before any tool runs.</p>'))
    parts.append(f'<p class="note">People are only a number, from salted hashes deleted after {rep["people_days"]} days. A row is deleted '
                 f'{rep["keep_days"]} days after the organisation\'s latest day. Type an organisation\'s name, never a person\'s. Delete '
                 "removes the row here and the organisation's onboarding days; a subscription, trial or invoice row is not touched. If the "
                 "organisation calls again, a new row starts.</p>")
    parts.append("<details><summary>Delete every row (before turning the log off)</summary>" + _hidden(key, "delete_all")
                 + '<label><input type="checkbox" name="confirm" value="1" required> Delete all rows of this page for good</label><br>'
                 '<button type="submit">Delete all</button></form></details>')
    return _page("Krusgraph organisations", "".join(parts), CSS)
