"""BLD1 (22 December 2026, experimental): the build screen in /app, "Build from this audit", behind KRUSGRAPH_BUILD_ALL.

One screen, one confirmation. The screen is today's dry run of /app (guided_build.dry_run) in a mode: every item kind
the workload builds from a plan (the silver and gold notebooks, the pipeline, the semantic model, the report, the API for
GraphQL, the ontology and the data agent), each with its card, its definition and a tick box; then Create's own confirm
dialog ("Create these N items in Fabric?"), Create item by item and verify_build. Nothing here writes to Fabric, and
the engine, the dry run's token and the confirm are guided_build's, unchanged:

- Ticks. Every item the dry run would write is ticked, except an item behind a gate (after_create's model_gate and
  ontology_gate: the build would be of little use, and the dry run says why and what comes first) and a report whose
  semantic model is not ticked (a report binds to the model). An item that writes nothing (already built, waits for a
  choice, refused) has no tick box. An experimental item (tool_status says so) is ticked and marked "Experimental".
  The person can untick any item, and tick a gated one only with its own "Create anyway" box (pick()). The ticked set
  is what Create's confirm must name, and what /app's billing gate is asked about (guided_app.App._kinds).
- Open decisions. A link that waits for a person's decision (review.needs_decision: a failed or stale check, a weaker
  rule, an item left open) and that nobody accepted or rejected is left out of the plan the build uses (hold_open) and
  listed under "Left out until you decide", with the questions the plan leaves open. It is never accepted for the
  person. Today's dry run, without this mode, builds such a link as the rules proposed it (workload_api.apply_review
  leaves out only rejected items); tests/test_bld1_build_all.py records both.
- Before the button: the organisation's trial or subscription as Create would find it, read without starting a trial
  (access()), and the capacity as far as the dry run read it (capacity()); what cannot be read here is "not checked".
- After verify_build: a receipt (receipt()), JSON and Markdown for the person to download. It is not written to Fabric
  in this round.

Off by default: with KRUSGRAPH_BUILD_ALL off the actions are unknown to /app/api/build (its 400, as any unknown
action), the files under /static/buildall/ are the site's 404, and the /app page is byte for byte as before.
Nothing here holds a row value: names, kinds, rules, decisions and counts.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import time

ENV = "KRUSGRAPH_BUILD_ALL"
ON = ("1", "true", "yes", "on")
ACTIONS = ("build_all", "build_pick", "receipt")
STATIC_SUB = "buildall"                 # fabric_backend/static/buildall/: pages.asset_version hashes the top-level files only

BUTTON = "Build from this audit"
TITLE = "Build from this audit"
LINE = "One screen, one confirmation: every item in one dry run, created only when you confirm the names."
HELD = "Left out until you decide"
HELD_REASON = "Left out until you decide: the build screen never accepts an open decision for you."
HELD_WHY = "waits for your decision; the build leaves it out until you decide"
EXPERIMENTAL = "Experimental"
NOT_CHECKED = "not checked"
REPORT_NEEDS_MODEL = "The report binds to the semantic model, and the semantic model is not ticked."
NO_TICK = {"skip": "Already built: Create leaves it as it is.",
           "choose": "Waits for your choice: use the dry run's own \"Update in place\" first.",
           "refuse": "Not written: Krusgraph writes only items it built.", "error": "Not written: the dry run did not answer for it."}
RECEIPT_NOTE = "Made for you to keep. It was not written to Fabric; nothing was changed to make it."


def on() -> bool:
    """KRUSGRAPH_BUILD_ALL, read on every request; off unless 1, true, yes or on."""
    return os.environ.get(ENV, "").strip().lower() in ON


def actions() -> tuple[str, ...]:
    """The /app/api/build actions this round adds, only while the switch is on."""
    return ACTIONS if on() else ()


# ------------------------------------------------------------------ open decisions ----------------------------------

def hold_open(rv: dict) -> dict:
    """The review file with every link that waits for a decision and has none left out of the plan: its review becomes
    "rejected" with HELD_REASON, which workload_api.apply_review leaves out. A copy; the person's own review, the
    decisions recorded in flow_state and the review file they download are not changed. Accepted and rejected items
    stay as the person decided."""
    from .review import needs_decision
    out = copy.deepcopy(rv)
    for it in out.get("items") or []:
        if isinstance(it, dict) and it.get("review") not in ("accepted", "rejected") and needs_decision(it):
            it["review"], it["reason"] = "rejected", HELD_REASON
    return out


def held_ids(rv: dict) -> list[str]:
    return [str(it["id"]) for it in rv.get("items") or [] if isinstance(it, dict) and it.get("reason") == HELD_REASON]


def _what(it: dict) -> str:
    if it.get("type") == "relationship":
        return f"{it.get('source')}.{'+'.join(it.get('columns') or [])} \u2192 {it.get('target')}"
    return str(it.get("id") or "")


def left_out(out: dict, rv: dict) -> tuple[list[dict], list[dict]]:
    """(left out until you decide, left out by your decisions): each {what, why}. The first: the links hold_open left
    out and the questions the plan leaves open (an ambiguous column, a table without a key, a link proposed from the
    rows only); none of them is built. The second: what the person rejected."""
    from .review import why_decide
    held = set(held_ids(rv))
    items = {str(it.get("id")): it for it in rv.get("items") or [] if isinstance(it, dict)}
    wait, mine, seen = [], [], set()
    for x in out.get("left_out_by_review") or []:
        if not isinstance(x, dict):
            continue
        xid = str(x.get("id") or "")
        if xid in held:
            it = items.get(xid) or {}
            wait.append({"id": xid, "what": str(x.get("what") or _what(it)), "why": why_decide({**it, "review": "open"})
                         if it else HELD_WHY})
            seen.add(xid)
        else:
            mine.append({"id": xid, "what": str(x.get("what") or xid), "why": str(x.get("because") or "")})
    for xid in held - seen:                                 # held, but the plan had no such link to leave out
        it = items.get(xid) or {}
        wait.append({"id": xid, "what": _what(it), "why": why_decide({**it, "review": "open"})})
        seen.add(xid)
    for q in rv.get("open_questions") or []:
        if isinstance(q, dict) and str(q.get("about") or "") not in seen:
            wait.append({"id": str(q.get("about") or ""), "what": str(q.get("about") or ""), "why": str(q.get("question") or HELD_WHY)})
            seen.add(str(q.get("about") or ""))
    return wait[:60], mine[:60]


# ------------------------------------------------------------------ the screen --------------------------------------

def experimental(kind: str, action: str) -> bool:
    """Experimental by tool_status, the site's own record: the item's creating tool (workload_api.KINDS) is
    experimental, or it is a new API for GraphQL while creating a new API is experimental."""
    from . import tool_status
    from .workload_api import KINDS
    tool = (KINDS.get(kind) or {}).get("tool")
    if not tool:
        return True
    if tool_status.experimental(tool):
        return True
    return kind == "graphql" and action == "create" and tool_status.create_api_plain().startswith("Creating a new API is experimental")


def _gate(x: dict) -> dict | None:
    g = (x.get("answer") or {}).get("gate")
    if not isinstance(g, dict) or not g.get("said"):
        return None
    first = g.get("first") if isinstance(g.get("first"), dict) else {}
    return {"gate": str(g.get("gate") or ""), "said": str(g["said"]), "first": str(first.get("label") or ""),
            "anyway": str(g.get("create") or "Create anyway")}


def screen(out: dict, cards: list[dict], rv: dict) -> dict:
    """The screen as data: one row per item in build order, with its tick, and what is left out. Pure: it reads only
    the dry run's own answer (`out`), its cards and the review file it built on."""
    from .guided_build import WRITES
    raw = {str(x.get("output")): x for x in out.get("outputs") or [] if isinstance(x, dict)}
    rows = []
    for c in cards:
        kind, action = str(c.get("kind")), str(c.get("action"))
        row = {"kind": kind, "name": c.get("name"), "label": c.get("label"), "action": action, "badge": c.get("badge"),
               "experimental": experimental(kind, action), "tickable": action in WRITES, "ticked": False}
        gate = _gate(raw.get(kind) or {}) if action in WRITES else None
        if gate:
            row["gate"] = gate
            row["why"] = gate["said"]
        elif action in WRITES:
            row["ticked"] = True
        else:
            row["why"] = NO_TICK.get(action) or str(c.get("words") or "")
        rows.append(row)
    _depend(rows)
    wait, mine = left_out(out, rv)
    return {"title": TITLE, "line": LINE, "button": BUTTON, "items": rows, "held": wait, "rejected": mine,
            "held_title": HELD, "capacity": capacity(cards)}


def _depend(rows: list[dict]) -> None:
    """A report whose semantic model would be written by this build but is not ticked is not ticked either."""
    by = {r["kind"]: r for r in rows}
    model, report = by.get("semantic_model"), by.get("report")
    if model and report and model["tickable"] and not model["ticked"] and report["ticked"]:
        report["ticked"] = False
        report["why"] = REPORT_NEEDS_MODEL


def ticked_items(items: list[dict], scr: dict) -> list[dict]:
    """The dry run's writable items that are ticked on the screen, in the dry run's order."""
    on_ = {r["kind"] for r in scr.get("items") or [] if r.get("ticked")}
    return [x for x in items if x.get("kind") in on_]


def capacity(cards: list[dict]) -> dict:
    """The capacity as far as the dry run read it. /app does not ask for Capacity.Read.All (access.py), so whether
    the capacity is running is read only when Fabric answered the dry run with throttling; otherwise "not checked"."""
    if any(c.get("action") == "capacity" for c in cards):
        return {"state": "busy", "words": "Capacity: busy. Fabric is throttling it; Create waits and tries again, it "
                                          "is never failed for that."}
    return {"state": NOT_CHECKED, "words": "Capacity: not checked. Creating, runs and refreshes use your "
                                           "organisation's Fabric capacity."}


def access(tid: str | None, kinds=()) -> dict:
    """The organisation's trial or subscription as Create would find it, read only: no trial is started and no use is
    recorded (billing.decide is not called; Trials.row reads the row). The same order as /app's gate (App._gate): the
    allow-list, billing.py, then the /app trial (app_trial.view, reads only), then the entitlement check."""
    from . import billing, entitlements
    from .guided_app import allowed_tenants, app_tools
    tid = (tid or "").lower()
    url = billing.offer_url()
    out = {"state": NOT_CHECKED, "words": "Trial or subscription: not checked."}
    try:
        if tid and tid in allowed_tenants():
            return {"state": "access", "words": "Your organisation has access to Create on this server."}
        if billing.enabled():
            if not tid:
                return out
            if billing.exempt(tid):
                return {"state": "access", "words": "Your organisation has access to Create on this server."}
            if billing._subscription(tid) is not None:      # read only, as billing.decide reads it
                return {"state": "subscribed", "words": "Subscription: active for your organisation."}
            row = billing.trials().row(tid)
            ends = str((row or {}).get("trial_ends") or "")
            if not ends:
                return {"state": "no_trial", "words": "Trial: not started. The first Create starts your organisation's "
                                                       "30-day trial.", "offer_url": url}
            left = billing.days_left(ends, time.time())
            if left > 0:
                return {"state": "trial", "days_left": left, "trial_ends": ends,
                        "words": f"Trial: {left} day{'s' if left != 1 else ''} left (until {billing.date_words(ends)}).",
                        "offer_url": url}
            return {"state": "ended", "trial_ends": ends, "offer_url": url,
                    "words": f"Trial ended on {billing.date_words(ends)}. Create needs a subscription."}
        from . import app_trial                             # APBUY1: the gate asks the /app trial first when billing is off
        trial = app_trial.view(tid) if tid else None        # reads only (app_trial.status); starts nothing
        if trial and trial.get("running"):
            return {"state": "trial", "days_left": trial.get("days_left"), "trial_ends": trial.get("trial_ends"),
                    "words": str(trial.get("words") or "")}
        if entitlements.enabled():
            if not tid:
                return out
            for tool in app_tools(kinds):
                if entitlements.check(tool, False, tid) is not None:
                    return {"state": "needs_subscription", "offer_url": entitlements.upgrade_url(),
                            "words": "Subscription: none active for your organisation. Create needs one."}
            return {"state": "subscribed", "words": "Subscription: active for your organisation."}
    except Exception:  # noqa: BLE001 — not read is "not checked", never an answer
        return out
    return out


# ------------------------------------------------------------------ the person's ticks ------------------------------

def pick(sid: str, token: str, ticked, anyway) -> dict:
    """The person's ticks on the screen's dry run: which of its writable items Create writes. No Fabric call, nothing
    written. A gated item needs its own "Create anyway"; a report needs its semantic model when this build writes the
    model. The dry run's token stays the same: Create's confirm still makes the dry run again and compares it."""
    from . import guided_build as B
    st = B.BUILDS.get(sid) or {}
    dry = st.get("dry")
    if not dry or not dry.get("all") or not isinstance(token, str) or token != dry["token"]:
        return {"error": B.STALE, "kind": "stale", "hint": "Run the build screen's dry run again."}
    if time.time() - dry["at"] > B.DRY_TTL:
        return {"error": B.STALE, "kind": "stale", "hint": f"A dry run is fresh for {B.DRY_TTL // 60} minutes. Run it again."}
    if not isinstance(ticked, list) or not isinstance(anyway or [], list):
        return {"error": "The ticks are not readable.", "kind": "bad_request"}
    rows = {r["kind"]: r for r in dry["build_all"]["items"]}
    want = {str(k) for k in ticked}
    sure = {str(k) for k in anyway or []}
    if not want:
        return {"error": "Tick one item or more.", "kind": "bad_request", "hint": "Nothing is written without a ticked item."}
    if any(k not in rows or not rows[k]["tickable"] for k in want):
        return {"error": "A ticked item is not one this dry run would write; nothing changed.", "kind": "bad_request"}
    gated = [k for k in want if rows[k].get("gate") and k not in sure]
    if gated:
        return {"error": f"{rows[gated[0]]['name']} has a gate: tick \"Create anyway\" for it, or leave it unticked.",
                "kind": "bad_request"}
    model = rows.get("semantic_model")
    if "report" in want and model and model["tickable"] and "semantic_model" not in want:
        return {"error": REPORT_NEEDS_MODEL + " Tick both, or neither.", "kind": "bad_request"}
    with B._LOCK:
        for k, r in rows.items():
            r["ticked"] = k in want
            if r.get("gate"):
                r["anyway"] = k in want
        dry["items"] = [x for x in dry["writable"] if x["kind"] in want]
    n = len(dry["items"])
    return {"token": dry["token"], "creates": dry["items"], "items": list(rows.values()),
            "say": f"{n} item{'' if n == 1 else 's'} ticked."}


# ------------------------------------------------------------------ the receipt -------------------------------------

def receipt(sid: str, actor: dict | None = None, now: float | None = None) -> dict:
    """What was built, from verify_build's own answer on this session's last Create from the build screen: JSON and
    Markdown, for the person to download. Never written to Fabric here (BLD3), kept nowhere."""
    from . import guided_build as B
    from .start_flow import base_name
    run = (B.BUILDS.get(sid) or {}).get("run") or {}
    if not run.get("all"):
        return {"error": "Nothing was built from the build screen in this session, so there is no receipt.", "kind": "not_found"}
    ver = run.get("verified")
    if not isinstance(ver, dict) or ver.get("error"):
        return {"error": "Read back what was built first (verify_build); the receipt is made from it.", "kind": "not_found"}
    c, scr = run["c"], run.get("build_all") or {}
    when = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() if now is None else now))
    items = [{"kind": str(i.get("output") or ""), "name": str(i.get("name") or ""), "type": str(i.get("type") or ""),
              "id": str(i.get("id") or ""), "workspace": str(i.get("workspace") or run.get("workspace_id") or "")}
             for i in run.get("created") or [] if isinstance(i, dict) and i.get("id")]
    lines = [{"item": str(x.get("item") or ""), "kind": str(x.get("kind") or ""), "state": str(x.get("state") or x.get("verdict") or ""),
              "said": str(x.get("said") or x.get("summary") or "")[:600]} for x in ver.get("lines") or [] if isinstance(x, dict)]
    counts = {k: v for k, v in (ver.get("counts") or {}).items() if isinstance(v, int)}
    doc = {"receipt": "Krusgraph build receipt", "version": 1, "made_at": when,
           "by": str((actor or {}).get("name") or ""), "as": "the signed-in person, with their own Microsoft sign-in",
           "source": {k: c.get(k) for k in ("workspace", "source", "schema")},
           "built_in": {"workspace_id": run.get("workspace_id") or "", "lakehouse": (run.get("target") or {}).get("lakehouse") or ""},
           "plan_id": str((run.get("rv") or {}).get("plan_id") or ""), "dry_run": str(run.get("token") or ""),
           "items": items,
           "not_ticked": [{"kind": r["kind"], "name": r["name"], "why": r.get("why") or "unticked by you"}
                          for r in scr.get("items") or [] if r.get("tickable") and not r.get("ticked")],
           "left_out_until_you_decide": [{"what": x["what"], "why": x["why"]} for x in scr.get("held") or []],
           "left_out_by_your_decisions": [{"what": x["what"], "why": x["why"]} for x in scr.get("rejected") or []],
           "verify_build": {"checked_by": B.CHECKED_BY, "summary": str(ver.get("summary") or ""), "counts": counts, "lines": lines},
           "note": RECEIPT_NOTE}
    stem = base_name(c.get("source"), c.get("schema"))
    text = json.dumps(doc, indent=2, ensure_ascii=False) + "\n"
    return {"file_name": f"{stem}_build_receipt.json", "file": text, "report_file_name": f"{stem}_build_receipt.md",
            "report": markdown(doc), "digest": hashlib.sha256(text.encode()).hexdigest()[:16], "note": RECEIPT_NOTE}


def _cell(v) -> str:
    return str(v if v is not None else "").replace("|", "/").replace("\r", " ").replace("\n", " ")


def markdown(doc: dict) -> str:
    """The receipt as Markdown, from the same data."""
    s = doc["source"]
    out = [f"# {doc['receipt']}", "", f"Made {doc['made_at']} (UTC)" + (f" by {_cell(doc['by'])}" if doc["by"] else "")
           + f", as {doc['as']}.", "",
           f"- Source: {_cell(s.get('workspace'))} \u203a {_cell(s.get('source'))} \u203a {_cell(s.get('schema'))}",
           f"- Plan: `{doc['plan_id']}`", f"- Dry run: `{doc['dry_run']}`", "", "## Built", "",
           "| Item | Kind | Type | Id |", "| --- | --- | --- | --- |"]
    out += [f"| {_cell(i['name'])} | {_cell(i['kind'])} | {_cell(i['type'])} | `{_cell(i['id'])}` |" for i in doc["items"]] or ["| none | | | |"]
    for title, key in (("Not ticked", "not_ticked"), (HELD, "left_out_until_you_decide"),
                       ("Left out by your decisions", "left_out_by_your_decisions")):
        rows = doc[key]
        out += ["", f"## {title}", ""]
        out += [f"- {_cell(x.get('name') or x.get('what'))}: {_cell(x['why'])}" for x in rows] or ["None."]
    v = doc["verify_build"]
    out += ["", f"## Read back ({v['checked_by']})", "", _cell(v["summary"]) or "", ""]
    out += [f"- {_cell(x['item'])} ({_cell(x['kind'])}): {_cell(x['state'])}" + (f". {_cell(x['said'])}" if x["said"] else "")
            for x in v["lines"]]
    out += ["", doc["note"], ""]
    return "\n".join(out)


# ------------------------------------------------------------------ /app/api/build ------------------------------------

def handle(tokens, sid: str, data: dict, s: dict, actor: dict) -> tuple[dict, int]:
    """The three actions (guided_app.App.build hands them here, behind its locks):
      build_all {workspace, source, schema, target?}   the build screen: the dry run of every item kind, with its ticks
      build_pick {token, ticked: [kind], anyway?: [kind]}   the person's ticks; no Fabric call
      receipt                                          the receipt of the last Create from the screen, after verify"""
    from . import guided_build as B
    from .guided_app import log
    act = data["action"]
    if act == "build_pick":
        got = pick(sid, str(data.get("token") or "")[:80], data.get("ticked"), data.get("anyway"))
        log("build_pick", ticked=len(got.get("creates") or []), outcome=got.get("kind") or "ok")
        return got, 200
    if act == "receipt":
        got = receipt(sid, actor)
        log("build_receipt", outcome=got.get("kind") or "made")
        return got, 200
    if data.get("product") is not None:
        return {"error": "The build screen builds from a check, not an update in place of a data product.",
                "kind": "bad_request"}, 400
    c = B.chosen(data)
    if c is None:                                           # from the dry run's bubble: that dry run's place, as it was checked
        last = (B.BUILDS.get(sid) or {}).get("dry") or {}
        if not last.get("c") or last.get("basis"):
            return {"error": "Choose the workspace, the source and the schema first.", "kind": "bad_request"}, 400
        c, target = dict(last["c"]), last.get("target")
    else:
        try:
            target = B.target_of(tokens, c, data.get("target"))
        except ValueError as e:
            return {"error": str(e), "kind": "bad_request"}, 400
    v = B.dry_run(tokens, sid, c, target, [], None, all_kinds=True)
    if v.get("error"):
        return v, 200
    v["build_all"] = {**v["build_all"], "access": access(s.get("tid"), [x["kind"] for x in v.get("creates") or []])}
    log("build_all", items=len(v.get("items") or []), ticked=len(v.get("creates") or []),
        held=len(v["build_all"].get("held") or []))
    return v, 200


# ------------------------------------------------------------------ the page ----------------------------------------

_V: str | None = None


def version() -> str:
    """Short hash of the screen's own files, for their ?v= (the site's asset_version is not touched by them)."""
    global _V
    if _V is None:
        from .pages import STATIC_DIR
        h = hashlib.sha256()
        for p in sorted((STATIC_DIR / STATIC_SUB).glob("*")):
            if p.suffix in (".css", ".js"):
                h.update(p.name.encode() + p.read_bytes())
        _V = h.hexdigest()[:10]
    return _V


def page_parts() -> dict | None:
    """What /app gains while the switch is on: an empty place (build-all.js draws the button into the dry run's bubble
    and the screen into the chat), the stylesheet and the script. None while the switch is off: the page is as before."""
    if not on():
        return None
    v = version()
    return {"head": f'<link rel="stylesheet" href="/static/{STATIC_SUB}/build-all.css?v={v}">',
            "body": '  <div class="ball-root" id="ball-root" data-api="/app/api/build" hidden></div>',
            "script": f'\n<script src="/static/{STATIC_SUB}/build-all.js?v={v}" defer></script>'}
