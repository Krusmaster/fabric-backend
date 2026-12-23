"""Round SWV1 (22 December 2026, experimental): the Clean up view, in /app and in the Krusgraph item in Fabric.

The cost sweep's findings, shown as a view instead of a tool called by name: what runs in a workspace with no use
Krusgraph can see, the reason (the rule's condition), the load or cost evidence the sweep counted, and what Krusgraph
cannot see. For a schedule the sweep found (R3: a pipeline's or a notebook's; R2: a semantic model's scheduled refresh)
the person answers yes or no to "switch off the schedule". Then a dry run (each schedule read as it is now, the exact
request, the permission it needs), a typed confirm, and a receipt with Undo, which switches the schedule back on.

    POST /app/api/cleanup {action, ...}          /app, behind exactly /app's locks (App.cleanup, below)
    POST /workload/v1/cleanup {workspace, item_id, action, ...}   the Krusgraph item, its own workspace

Actions: workspaces (/app only), read {workspace, days?}, dry_run {targets}, confirm {token, typed}, undo_preview
{receipt}, undo_confirm {token, typed}.

Switches. Off by default, the operator's own two: KRUSGRAPH_SWEEP shows the view (the findings, read-only), and
KRUSGRAPH_SWEEP_APPLY adds the yes or no per schedule, the dry run and the switch-off. Read on every request here, so
the page follows the server's setting (the MCP tools read them at start). With KRUSGRAPH_SWEEP off, /app's page is byte
for byte as before, /app/api/cleanup is the site's 404, the workload has no /cleanup route and its /access answer is as
before (so the item shows no Clean up).

Nothing is copied: the findings are sweep_readers.workspace_sweep's (the pass cost_sweep runs without a source), the
dry run and the change are sweep_apply.run's (the same reads, the same confirm codes, the same receipts), with the
same reads and callers the two MCP tools use (server._SweepReader, server._sweep_calls), as the signed-in person
(server.workload_tokens). This module adds only the view: plain words for each finding, the state between the dry run
and the confirm, and one more lock on the confirm (`Announced`): the callers it hands sweep_apply refuse any request
other than a read and the PATCHes the dry run showed, before it leaves this process.

What it changes, and only this: whether a schedule that exists is enabled (sweep_apply's three requests). No delete, no
run, no refresh, no new schedule, no new permission. A missing permission (Item.Execute.All for a notebook's schedule,
DataPipeline.Execute.All for a pipeline's, Dataset.ReadWrite.All for a model's refresh) is said on the row in plain
words, with the documented call to copy and the way to do it in Fabric; the dry run still works, and the confirm sends
nothing for that row.

Not run against a live workspace: unit-tested with Fabric and Power BI faked, and in Chromium on the same fakes.
"""
from __future__ import annotations

import json
import re
import secrets
import threading
import time

ACTIONS = ("workspaces", "read", "dry_run", "confirm", "undo_preview", "undo_confirm")
WRITES = ("confirm", "undo_confirm")
ITEM_ACTIONS = tuple(a for a in ACTIONS if a != "workspaces")      # the item reads its own workspace
PATH = "/app/api/cleanup"
STATIC_SUB = "cleanup"                   # fabric_backend/static/cleanup/: its own ?v=, the site's asset_version is not touched
TYPED_OFF = "switch off"
TYPED_ON = "switch on"
TTL = 3600                               # seconds: what the view holds for a session or a person in an item
MAX_KEYS = 2000
MAX_BODY = 4096
MAX_DAYS = 30
EVIDENCE_LINES = 12
LINE_MAX = 300

TITLE = "Clean up: what runs with no use"
LEDE = ("Krusgraph reads one workspace and lists what runs there that nothing seems to use, by fixed rules, with the "
        "evidence it counted. Reading changes nothing.")
READ_COSTS = ("Reading runs a few SQL statements on the workspace's SQL endpoints (Query Insights, at most 5 endpoints). "
              "They are billable and wake an idle endpoint. Everything else is a REST read as you.")
NEVER = ("This view only switches a schedule off, and back on from its receipt. It deletes nothing: no schedule, no "
         "item, no data. The MCP tools never delete; the Krusgraph item's retire soft-deletes only items Krusgraph "
         "built, and only those that carry its plan marker.")
APPLY_OFF = ("Switching a schedule off from here is not switched on by this server's operator: each finding says how "
             "to do it in Fabric.")
NO_MONEY = "No amount of money is stated: Krusgraph has not measured one."
STATUS = "Experimental: tested with Fabric faked, not yet run against a live workspace."
BASIS = {"counted": "Counted from the reads.",
         "indication": "An indication: it rests on what Krusgraph cannot see.",
         "to check": "A setting to check."}
TOOLS = re.compile(r"\b(cost_sweep|sweep_apply|switch_off|switch_on|SW\d)\b")


def on(environ=None) -> bool:
    """KRUSGRAPH_SWEEP: the view and its findings. Read on every call."""
    from .sweep_readers import on as sweep_on
    return sweep_on(environ)


def apply_on(environ=None) -> bool:
    """KRUSGRAPH_SWEEP_APPLY as well: the yes or no per schedule, the dry run, the switch-off and Undo."""
    from .sweep_apply import on as apply_switch
    return on(environ) and apply_switch(environ)


def access_flags() -> dict:
    """What the workload's /access answer gains for the item's ribbon: {} while KRUSGRAPH_SWEEP is off (the answer is
    then as before), else {"cleanup": {"apply": bool}}."""
    return {"cleanup": {"apply": apply_on()}} if on() else {}


# ------------------------------------------------------------------ what the view holds -----------------------------

class _Held:
    """Per session (/app) or per person in an item (the workload): the workspace read last, the schedules it offered,
    the dry runs waiting for their confirm (one use each) and the receipts. In this process's memory, never in the
    browser; gone after TTL seconds or a restart. The receipt is also in the answer, to keep."""

    def __init__(self) -> None:
        self._d: dict[str, tuple[dict, float]] = {}
        self._lock = threading.Lock()

    def get(self, key: str) -> dict:
        with self._lock:
            now = time.time()
            hit = self._d.get(key)
            if hit is None or hit[1] <= now:
                if len(self._d) >= MAX_KEYS:
                    self._d = {k: v for k, v in self._d.items() if v[1] > now}
                    while len(self._d) >= MAX_KEYS:
                        del self._d[min(self._d, key=lambda k: self._d[k][1])]
                hit = ({"workspace": None, "offered": {}, "dry": {}, "receipts": {}}, now + TTL)
                self._d[key] = hit
            else:
                self._d[key] = (hit[0], now + TTL)
            return hit[0]

    def clear(self) -> None:
        with self._lock:
            self._d.clear()


HELD = _Held()


class Refused(Exception):
    """A request the confirm did not announce (never reached the network)."""


class Announced:
    """The callers sweep_apply gets on a confirm: a read (GET) goes through; a PATCH only when its address and body are
    one the dry run showed and the person confirmed; anything else is refused here. `sent` lists the PATCHes sent."""

    def __init__(self, call, announced: set[tuple[str, str]]) -> None:
        self.call, self.announced, self.sent = call, announced, []

    def __call__(self, method: str, url: str, json=None):  # noqa: A002 - sweep_apply's own keyword
        if method == "get":
            return self.call(method, url)
        key = (url, _body_key(json))
        if method != "patch" or key not in self.announced:
            raise Refused(f"{method.upper()} {url.split('?')[0]}")
        self.sent.append({"method": "PATCH", "url": url, "body": json})
        return self.call(method, url, json=json)


def _body_key(body) -> str:
    return json.dumps(body, sort_keys=True, separators=(",", ":"), default=str)


# ------------------------------------------------------------------ the reads, as the signed-in person --------------

class FabricBackend:
    """The reads and callers of the two MCP tools, used inside server.workload_tokens (the person's own tokens). The
    tests give a double with the same five methods."""

    @staticmethod
    def _headers() -> dict:
        from . import server as S
        return S._headers(None)

    def workspaces(self) -> list[dict]:
        from . import server as S
        return [{"id": str(w.get("id") or "").lower(), "name": str(w.get("name") or w.get("displayName") or "")}
                for w in S._workspaces(self._headers()) if w.get("id")]

    def sweep(self, workspace_id: str, name: str, days: int) -> dict:
        from . import server as S, sweep_readers
        return sweep_readers.workspace_sweep(S._SweepReader(workspace_id, self._headers(), None), name, days)

    def items(self, workspace_id: str) -> list[dict]:
        from . import server as S
        return S._workspace_items(workspace_id, self._headers())

    def calls(self) -> tuple:
        from . import server as S
        return S._sweep_calls(None)

    def admin(self) -> dict:
        from . import server as S
        return S._execute_admin()


BACKEND = FabricBackend()


# ------------------------------------------------------------------ plain words for one finding ---------------------

_PAREN = re.compile(r"\s*\([^()]*\b(?:cost_sweep|sweep_apply)\b[^()]*\)")


def plain(text) -> str:
    """The sweep's words without the tool names this view stands in for: a bracket that names a tool goes, and
    switch_on is the view's Undo."""
    return _PAREN.sub("", str(text or "")).replace("switch_on", "Undo")


def _short(text, limit: int = LINE_MAX) -> str:
    s = " ".join(str(text).split())
    return s if len(s) <= limit else s[: limit - 1].rstrip() + "…"


def _value(v) -> str:
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, float):
        return f"{v:g}"
    if isinstance(v, (list, tuple)):
        if all(not isinstance(x, (dict, list)) for x in v):
            return ", ".join(_value(x) for x in v) if v else "none"
        return "; ".join(_value(x) for x in v[:5]) + (f"; and {len(v) - 5} more" if len(v) > 5 else "")
    if isinstance(v, dict):
        return ", ".join(f"{str(k).replace('_', ' ')} {_value(x)}" for k, x in v.items() if x not in (None, "", [], {}))
    return "none" if v is None else str(v)


def evidence_lines(f: dict) -> list[str]:
    """The finding's counted facts, one line each, in the sweep's own words and figures; where they were read from last."""
    ev = f.get("evidence") or {}
    lines = []
    for r in (f.get("readers") or [])[:3]:                    # R1: who queries the endpoint
        lines.append(_short(f"Reader {r.get('login_name')}, program {r.get('program_name')}: about "
                            f"{_value(r.get('statements_per_day'))} statements and {_value(r.get('cpu_seconds_per_day'))} "
                            f"CPU seconds a day, in {_value(r.get('hours_of_day_with_statements'))} hours of the day"))
    for k, v in ev.items():
        if k == "source" or v in (None, "", [], {}):
            continue
        lines.append(_short(f"{str(k).replace('_', ' ').capitalize().replace('Cpu', 'CPU').replace(' cpu', ' CPU')}: {_value(v)}"))
    lines = lines[:EVIDENCE_LINES]
    if ev.get("source"):
        lines.append(_short(f"Read from: {ev['source']}"))
    return lines


def load_line(f: dict) -> str:
    load = f.get("load") or {}
    if load.get("minutes_per_30_days"):
        return f"About {_value(load['minutes_per_30_days'])} minutes of {load.get('of') or 'load'} per 30 days."
    level = (f.get("frees") or {}).get("level")
    return f"No load figure: {level}." if level else "No load figure."


def manual_step(f: dict) -> str:
    """The finding's next step for a person, without the sentences that name a tool."""
    parts = re.split(r"(?<=\.)\s+", str(f.get("next_step") or ""))
    return _short(" ".join(p for p in parts if p and not TOOLS.search(p)), 500)


def _item_words(f: dict) -> str:
    if f.get("item"):
        return f"{f['item'].get('name')} ({f['item'].get('type')})"
    names = [f"{x.get('name')} ({x.get('type')})" for x in (f.get("items") or []) if isinstance(x, dict)]
    for group in f.get("same_definition") or []:
        names.append(" and ".join(str(n) for n in group.get("items") or []) + f" ({group.get('type')}, same definition)")
    return ", ".join(names[:6]) or "the workspace"


def _schedule_words(target: str, f: dict) -> str:
    sid = target.split("/", 1)[1]
    if sid == "refresh":
        return "its scheduled refresh"
    for s in ((f.get("evidence") or {}).get("schedules") or []):
        if str(s.get("id") or "").lower() == sid:
            when = ", ".join(str(t) for t in s.get("times") or []) or (f"every {s.get('interval_minutes')} minutes"
                                                                         if s.get("interval_minutes") else "")
            return f"its schedule ({s.get('type') or 'schedule'}{', ' + when if when else ''})"
    return "its schedule"


def card(f: dict, apply: bool) -> dict:
    out = {"rank": f.get("rank"), "rule": f.get("rule"), "title": f.get("title"), "class": f.get("class"),
           "basis": BASIS.get(str(f.get("basis")), str(f.get("basis") or "")), "item": _item_words(f),
           "says": f.get("says"), "why": f.get("condition"), "evidence": evidence_lines(f), "load": load_line(f),
           "money": NO_MONEY, "cannot_see": [_short(plain(x)) for x in f.get("cannot_see") or []], "next": manual_step(f)}
    if f.get("lineage", {}).get("explained_by"):
        out["evidence"].insert(0, _short(f"What uses it: {f['lineage']['explained_by']}"))
    ids = [str(x).lower() for x in f.get("switch_off") or []]
    if ids:
        out["schedules"] = [{"target": t, "what": f"Switch off {_schedule_words(t, f)}?"} for t in ids] if apply else []
        if not apply:
            out["apply_off"] = APPLY_OFF
    return out


def view(out: dict, apply: bool) -> dict:
    """The read's answer as the view shows it: one card per finding, in the sweep's rank, and what the pass read."""
    cards = [card(f, apply) for f in out.get("findings") or []]
    read = out.get("read") or {}
    got = {"workspace": (out.get("workspace") or {}).get("name"), "window": out.get("window"), "cards": cards,
           "read": _short(read.get("note") or "", 500), "ranking": (out.get("ranking") or {}).get("order"),
           "cannot_see": [_short(plain(x)) for x in out.get("cannot_see") or []],
           "not_read": [_short(_value(x)) for x in out.get("not_read") or []][:10],
           "not_checked": [_short(_value(x)) for x in out.get("not_checked") or []][:10],
           "apply": apply, "never": NEVER, "status": STATUS, "writes": "Nothing was written: reading changes nothing."}
    if not cards:
        got["empty"] = "Nothing here matched a rule: Krusgraph found nothing that runs with no use it can see."
    if apply and any(c.get("schedules") for c in cards):
        got["choose"] = ("For each schedule, answer yes or no. The dry run then reads each schedule you said yes to as it "
                         "is now and shows the exact request; nothing is written before you type the confirm.")
    return got


# ------------------------------------------------------------------ the dry run, the confirm, the receipt ------------

AGAIN = {"app": "Sign out of this page and sign in again, so the new permission is in your sign-in.",
         "item": "Reload the Fabric tab and open the item again, so the next sign-in carries the permission."}


def _consent_words(c: dict, req: dict | None, where: dict) -> dict:
    """A missing permission in plain words, for the app the person signed in to here (/app: the Krusgraph MCP app; the
    item: the workload's app), with the documented call to copy and the way to do it in Fabric."""
    scope = c.get("scope")
    app = where.get("app_name") or "the Krusgraph MCP app"
    app_id = where.get("app_id")
    again = AGAIN.get(where.get("surface") or "app", AGAIN["app"])
    from .sweep_apply import API_NAME
    steps = [f"Entra admin center > App registrations > {app}{f' (application id {app_id})' if app_id else ''} > API permissions.",
             f"Add a permission > APIs my organization uses > {API_NAME} > Delegated permissions > tick {scope} > Add permissions.",
             "Grant admin consent for the organisation (the button on the same page).", again]
    return {"scope": scope, "says": f"Your sign-in does not carry {scope}, the permission this change needs, so Krusgraph "
                                    "will not send it. The dry run above still shows what it would send.",
            "needs": c.get("needs"), "admin": f"An administrator adds the delegated permission {scope} ({API_NAME}) to "
                                              f"{app} and grants admin consent. {again}",
            "steps": steps, "manual": c.get("manual"), "operation": c.get("operation"),
            "call": ({"method": req["method"], "url": req["url"], "body": json.dumps(req["body"], indent=2)}
                     if req else None),
            "call_says": "The documented call, to copy if you send it yourself with a token that has the permission:"}


def row_view(r: dict, where: dict | None = None) -> dict:
    item = r.get("item") or {}
    out = {"target": r.get("target"), "item": f"{item.get('name') or r.get('target')}"
                                              + (f" ({item.get('type')})" if item.get("type") else ""),
           "status": r.get("status")}
    req = r.get("request")
    if r.get("would"):
        out["would"] = r["would"]
    if req:
        out["request"] = {"method": req["method"], "url": req["url"], "body": json.dumps(req["body"], indent=2)}
    if r.get("needs"):
        out["needs"] = r["needs"]
    if r.get("keeps"):
        out["keeps"] = plain(r["keeps"])
    c = r.get("consent") or (r if r.get("status") == "consent" else None)
    if c and c.get("scope"):
        out["consent"] = _consent_words(c, req, where or {})
    for k in ("why", "says", "check"):
        if r.get(k):
            out[k] = plain(r[k])
    if r.get("receipt"):
        out["receipt"] = r["receipt"]["receipt"]
    return out


def _ready(rows: list[dict]) -> list[dict]:
    return [r for r in rows if r.get("status") == "ready" and not r.get("consent")]


def _run(backend, held: dict, **kw) -> dict:
    from . import sweep_apply as A
    fabric, powerbi, scopes = kw.pop("calls", None) or backend.calls()
    ws = held["workspace"]
    return A.run(fabric, powerbi, ws["id"], backend.items(ws["id"]), scopes=scopes, admin=backend.admin(), **kw)


def _dry(held: dict, action: str, rows: list[dict], extra: dict, where: dict) -> dict:
    ready = _ready(rows)
    out = {"stage": "dry_run" if action == "off" else "undo_preview", "rows": [row_view(r, where) for r in rows],
           "writes": "Nothing was written: this is a dry run.", "never": NEVER}
    if ready:
        token = secrets.token_urlsafe(18)
        held["dry"] = {token: {"action": action, "targets": [r["target"] for r in ready],
                               "codes": [r["confirm"] for r in ready], "at": time.time(),
                               "announced": [(r["request"]["url"], _body_key(r["request"]["body"])) for r in ready],
                               **extra}}
        typed = TYPED_OFF if action == "off" else TYPED_ON
        out.update(token=token, typed=typed, count=len(ready),
                   confirm_says=(f"Type {typed} to send the {len(ready)} request(s) above, exactly as shown. Only "
                                 "these are sent; each is read back, and you get a receipt."))
    else:
        held["dry"] = {}
        out["nothing"] = ("Nothing can be sent from here: " + ("every schedule needs a permission your sign-in does not "
                          "carry, or is not as the finding read it." if rows else "nothing was chosen."))
    return out


def read(backend, held: dict, data: dict, workspace: dict) -> dict:
    days = data.get("days", MAX_DAYS)
    if not isinstance(days, int) or isinstance(days, bool) or not 1 <= days <= MAX_DAYS:
        return {"error": f"'days' is 1 to {MAX_DAYS}.", "kind": "bad_request"}
    got = view(backend.sweep(workspace["id"], workspace["name"] or workspace["id"], days), apply_on())
    held.update(workspace=workspace, dry={},
                offered={s["target"]: c["item"] for c in got["cards"] for s in c.get("schedules") or []})
    return got


def dry_run(backend, held: dict, data: dict, by: str, where: dict) -> dict:
    if not apply_on():
        return {"error": APPLY_OFF, "kind": "feature_disabled"}
    targets = data.get("targets")
    from .sweep_apply import MAX_ITEMS
    if (not isinstance(targets, list) or not targets or len(targets) > MAX_ITEMS
            or not all(isinstance(t, str) and t.lower() in held["offered"] for t in targets)):
        return {"error": f"Choose 1 to {MAX_ITEMS} schedules this view offered (answer yes on each), then the dry run.",
                "kind": "bad_request", "hint": "Read the workspace again if the list is gone."}
    got = _run(backend, held, switch_off=[t.lower() for t in dict.fromkeys(targets)], dry_run=True, by=by)
    return _dry(held, "off", got.get("items") or [], {}, where)


def _typed(data: dict, want: str) -> bool:
    return " ".join(str(data.get("typed") or "").lower().split()) == want


def confirm(backend, held: dict, data: dict, by: str, gate=None, where: dict | None = None) -> dict:
    """The person typed the words: only the announced PATCHes, through sweep_apply.run with their confirm codes."""
    token = data.get("token")
    dry = held["dry"].get(token) if isinstance(token, str) else None
    if not dry:
        return {"error": "Run the dry run again: what it showed is no longer kept for you, or was used.", "kind": "stale"}
    want = TYPED_OFF if dry["action"] == "off" else TYPED_ON
    if not _typed(data, want):
        return {"error": f"Type {want} to confirm. Nothing was sent.", "kind": "bad_request", "typed": want}
    held["dry"] = {}                                                  # one use
    if gate is not None:
        gate()                                                        # /app: the write gate; raises when refused
    fabric, powerbi, scopes = backend.calls()
    announced = set(dry["announced"])
    f, p = Announced(fabric, announced), Announced(powerbi, announced)
    kw = {"switch_off": dry["targets"]} if dry["action"] == "off" else {"switch_on": dry["receipts"]}
    got = _run(backend, held, calls=(f, p, scopes), dry_run=False, confirmed=dry["codes"], by=by, **kw)
    rows = got.get("items") or []
    receipts = [r["receipt"] for r in rows if r.get("receipt")]
    for rc in receipts:
        if rc["action"] == "switch_off":
            held["receipts"][rc["receipt"]] = {"receipt": rc, "undone": False}
        else:
            for kept in held["receipts"].values():
                if kept["receipt"]["target"] == rc["target"] and not kept["undone"]:
                    kept["undone"] = True
    out = {"stage": "receipt" if dry["action"] == "off" else "undone", "rows": [row_view(r, where) for r in rows],
           "writes": got.get("writes"), "sent": len(f.sent) + len(p.sent), "never": NEVER}
    if receipts:
        out["receipts"] = [receipt_view(rc) for rc in receipts]
        out["receipt_markdown"] = got.get("receipt_markdown")
        out["keep"] = ("Keep the receipt: Undo here switches the schedule back on while this view holds it (an hour); "
                       "the switched-off schedule stays in Fabric with its configuration, so you can also switch it on "
                       "there.")
    return out


def receipt_view(rc: dict) -> dict:
    item = rc.get("item") or {}
    return {"receipt": rc["receipt"], "action": rc["action"], "item": f"{item.get('name')} ({item.get('type')})",
            "target": rc["target"], "at": rc["at"], "by": rc["by"], "what": rc.get("what"),
            "previous": json.dumps(rc.get("previous"), indent=2), "after": json.dumps(rc.get("after"), indent=2),
            "verified": bool(rc.get("verified")),
            "read_back": ("Read back: as expected." if rc.get("verified") else
                          "Read back: not as expected; open it in Fabric and check it."),
            "undo": rc["action"] == "switch_off"}


def undo_preview(backend, held: dict, data: dict, by: str, where: dict) -> dict:
    rid = data.get("receipt")
    kept = held["receipts"].get(rid) if isinstance(rid, str) else None
    if not kept or kept["undone"]:
        return {"error": "This view holds no receipt with that id to undo (it may be undone already, or older than an "
                         "hour). Switch the schedule on in Fabric: it is there with its configuration.", "kind": "not_found"}
    got = _run(backend, held, switch_on=[kept["receipt"]], dry_run=True, by=by)
    return _dry(held, "on", got.get("items") or [], {"receipts": [kept["receipt"]]}, where)


# ------------------------------------------------------------------ one action, for both surfaces ---------------------

def act(backend, key: str, data: dict, by: str, workspace: dict | None = None, gate=None, where: dict | None = None) -> dict:
    """One action. `workspace` is fixed for the item ({id, name}); /app passes None and the read names one it lists.
    `where` says which sign-in a missing permission is added to: {surface: app or item, app_name?, app_id?}."""
    where = where or {"surface": "app"}
    held = HELD.get(key)
    a = data.get("action")
    if a == "workspaces":
        return {"workspaces": backend.workspaces(), "lede": LEDE, "costs": READ_COSTS, "never": NEVER,
                "apply": apply_on(), "status": STATUS}
    if a == "read":
        if workspace is None:
            ws = str(data.get("workspace") or "").strip().lower()
            workspace = next((w for w in backend.workspaces() if ws and ws in (w["id"], w["name"].lower())), None)
            if workspace is None:
                return {"error": "Choose one of your workspaces first.", "kind": "bad_request"}
        return read(backend, held, data, workspace)
    if held["workspace"] is None or (workspace is not None and held["workspace"]["id"] != workspace["id"]):
        return {"error": "Read the workspace first: the view holds nothing for it.", "kind": "stale"}
    if a == "dry_run":
        return dry_run(backend, held, data, by, where)
    if a == "undo_preview":
        if not apply_on():
            return {"error": APPLY_OFF, "kind": "feature_disabled"}
        return undo_preview(backend, held, data, by, where)
    if a in WRITES:
        if not apply_on():
            return {"error": APPLY_OFF, "kind": "feature_disabled"}
        token = data.get("token")
        dry = held["dry"].get(token) if isinstance(token, str) else None
        if dry and dry["action"] != ("off" if a == "confirm" else "on"):
            return {"error": "That confirm belongs to the other dry run.", "kind": "stale"}
        return confirm(backend, held, data, by, gate, where)
    return {"error": "The request is not readable.", "kind": "bad_request"}


def parse(body: bytes) -> dict | None:
    """The request body, when it is an object of known shape; None otherwise."""
    try:
        data = json.loads(body[:MAX_BODY]) if len(body) <= MAX_BODY else None
    except ValueError:
        return None
    if not isinstance(data, dict) or data.get("action") not in ACTIONS:
        return None
    for k, n in (("workspace", 256), ("token", 64), ("typed", 40), ("receipt", 40)):
        if data.get(k) is not None and not (isinstance(data[k], str) and len(data[k]) <= n):
            return None
    t = data.get("targets")
    if t is not None and not (isinstance(t, list) and len(t) <= 20 and all(isinstance(x, str) and len(x) <= 80 for x in t)):
        return None
    return data


# ------------------------------------------------------------------ /app ---------------------------------------------

_LIMIT = None


def _limit():
    global _LIMIT
    if _LIMIT is None:
        from .limits import Limiter, parse as rate
        _LIMIT = Limiter(rate("30/minute,300/hour"), [])          # per person; a read reaches Fabric and the endpoints
    return _LIMIT


def endpoint(app, request, body: bytes):
    """POST /app/api/cleanup (App.cleanup): exactly the studio endpoint's locks (this site's Origin and JSON only, a
    signed-in session, a rate limit per person and the organisation's), and only while KRUSGRAPH_SWEEP is on, else the
    site's 404. Every Fabric call is the person's own (guided_app.SessionTokens). The writes (confirm, undo_confirm) go
    through /app's write gate (App._gate) just before the first PATCH."""
    from starlette.responses import JSONResponse
    from . import guided_app as G
    from .server import workload_tokens
    nostore = {"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"}

    def answer(payload: dict, status: int = 200):
        return JSONResponse(payload, status_code=status, headers=nostore)
    if not app.on() or not on():
        return app.not_found(request)
    if not app._same_origin(request) or not request.headers.get("content-type", "").startswith("application/json"):
        return answer({"error": "This address takes JSON from Krusgraph's own page.", "kind": "bad_request"}, 403)
    s = app.session(request)
    if s is None:
        return answer({"error": "Sign in first.", "kind": "sign_in", "login": G.LOGIN}, 401)
    if (hit := app._over(_limit(), s)) is not None:
        return answer(hit, 429)
    data = parse(body)
    if data is None:
        return answer({"error": "The request is not readable.", "kind": "bad_request"}, 400)
    key = "app-" + G._digest(request.cookies.get(G.SESSION_COOKIE) or "")
    gate = app._gate(s, "cleanup_" + data["action"]) if data["action"] in WRITES else None
    try:
        with workload_tokens(G.SessionTokens(app.obo, s["token"], s["tid"], s["who"])):
            got = act(BACKEND, key, data, s.get("actor") or s.get("name") or "", gate=gate,
                      where={"surface": "app", "app_id": (BACKEND.admin() or {}).get("app_id")})
        G.log("cleanup_" + data["action"], kind=got.get("kind"), rows=len(got.get("rows") or got.get("cards") or []))
        return answer(got)
    except G.WriteRefused as no:
        return answer(no.answer, 402)
    except Exception as exc:                                    # noqa: BLE001 — explained, never leaked
        from .errors import explain
        got = explain(exc, "/app clean up")
        G.log("cleanup_failed", action=data["action"], error=type(exc).__name__, kind=got.get("kind"))
        return answer({k: str(got[k])[:400] for k in ("error", "kind", "hint") if got.get(k)})


_V: str | None = None


def version() -> str:
    """Short hash of the view's own files, for their ?v=."""
    global _V
    if _V is None:
        import hashlib
        from .pages import STATIC_DIR
        h = hashlib.sha256()
        for p in sorted((STATIC_DIR / STATIC_SUB).glob("*")):
            if p.suffix in (".css", ".js"):
                h.update(p.name.encode() + p.read_bytes())
        _V = h.hexdigest()[:10]
    return _V


def page_parts() -> dict | None:
    """What /app's page gains while KRUSGRAPH_SWEEP is on: the view's section under the chat (cleanup.js fills it), its
    stylesheet and script. None while the switch is off, so the page is byte for byte as before."""
    if not on():
        return None
    import html
    v = version()
    body = (f'  <section class="cleanup" id="cleanup" aria-labelledby="cleanup-h" data-api="{PATH}"'
            f' data-apply="{1 if apply_on() else 0}">\n'
            f'    <h2 id="cleanup-h">{html.escape(TITLE)}</h2>\n'
            f'    <p class="muted tiny cleanup-lede">{html.escape(LEDE)} {html.escape(STATUS)}</p>\n'
            f'    <p class="muted tiny cleanup-never">{html.escape(NEVER)}</p>\n'
            f'    <div class="cleanup-body" id="cleanup-body"></div>\n'
            f'  </section>')
    return {"head": f'<link rel="stylesheet" href="/static/{STATIC_SUB}/cleanup.css?v={v}">', "body": body,
            "script": f'\n<script src="/static/{STATIC_SUB}/cleanup.js?v={v}" defer></script>'}


# ------------------------------------------------------------------ the Krusgraph item (workload) -------------------

def workload_request(body) -> dict:
    """POST /workload/v1/cleanup {workspace, item_id, action, ...}: workspace and item_id are the Krusgraph item's
    (GUIDs); the view reads the item's own workspace."""
    from .workload_api import BadRequest, _GUID
    if not isinstance(body, dict):
        raise BadRequest("the body must be a JSON object")
    ws, item = body.get("workspace"), body.get("item_id")
    if not isinstance(ws, str) or not _GUID.match(ws) or not isinstance(item, str) or not _GUID.match(item):
        raise BadRequest("'workspace' and 'item_id' are the Krusgraph item's workspace and item ids (GUIDs)")
    data = parse(json.dumps({k: v for k, v in body.items() if k not in ("workspace", "item_id")}).encode())
    if data is None or data["action"] not in ITEM_ACTIONS:
        raise BadRequest(f"'action' is one of {', '.join(ITEM_ACTIONS)}, with its fields")
    return {"workspace": ws.lower(), "item_id": item.lower(), "source": "", "source_name": "", "data": data,
            "dry_run": data["action"] not in WRITES}


def workload_run(req: dict) -> dict:
    """One action of the item's Clean up view, as the signed-in person (workload_api's endpoint has set the tokens and
    `sid`, the person in this item, and `actor`)."""
    ws = req["workspace"]
    name = next((w["name"] for w in BACKEND.workspaces() if w["id"] == ws), "") if req["data"]["action"] == "read" else ""
    by = (req.get("actor") or {}).get("name") or ""
    from . import server as S
    from .workload_api import WORKLOAD_APP_NAME
    where = {"surface": "item", "app_name": WORKLOAD_APP_NAME, "app_id": getattr(S._WORKLOAD_TOKENS.get(), "app_id", None)}
    return act(BACKEND, "wl-" + req["sid"], req["data"], by, workspace={"id": ws, "name": name}, where=where)


def workload_routes(endpoint_of, licence=None) -> list:
    """The item's route, only while KRUSGRAPH_SWEEP is on when the server starts (as the MCP tools are registered).
    `licence` is the workload's KRUSGRAPH_ENTITLEMENTS gate, as on /lifecycle: the confirm and Undo's confirm (dry_run
    false) are the create_backend feature; reading and the dry runs stay free."""
    if not on():
        return []
    from starlette.routing import Route
    from .workload_api import PREFIX
    return [Route(f"{PREFIX}/cleanup", endpoint_of(workload_request, workload_run, "cleanup", gate=licence),
                  methods=["POST", "OPTIONS"])]
