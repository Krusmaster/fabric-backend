"""VL4b (14 December 2026, experimental): the studio view's read endpoint in /app, POST /app/api/studio.

    POST /app/api/studio {action: "state", product?, since?}       the studio state (studio_state version 2) of this
                                                                   session's data product, or {unchanged, state_id}
    POST /app/api/studio {action: "definition", ref, state_id}     the definition text a dry-run card refers to
    POST /app/api/studio {action: "lineage", product?}             VL4f: reads lineage (server.lineage, read-only) with
                                                                   the person's own sign-in, for the next state
    POST /app/api/studio {action: "requirements", text, product?}  VL4h: a pasted requirements list read by the source
                                                                   plan's fixed word lists (source_plan.build, as
                                                                   requirements_draft reads it), for the next state

Off by default. The route is the site's ordinary 404 for every method unless KRUSGRAPH_STUDIO_VIEW is 1, true, yes or
on (read on every request) AND /app itself is open (KRUSGRAPH_APP_TENANTS names a tenant, or APMKT1's
APMKT1's KRUSGRAPH_APP_OPEN, on by default since APOPEN1; Entra sign-in). With the switch on it sits behind exactly AP1's locks, in AP1's order: this
site's Origin and JSON only, a session of an admitted tenant (guided_app.admitted), a rate limit per session, no-store and noindex on every answer (guided_app.App.studio).

Read-only, and it reads nothing new. Asking for the state runs no count, no Fabric call and no write: it assembles what
this session already holds, with studio_state's pure rules:

- the review file of the last Check (captured from the start tool's own Check while the switch is on), or of AP2's last
  dry run (guided_build.BUILDS: its review file and, while the switch is on, its cards), with the decisions the guided
  path recorded (flow_state) laid over it;
- the items this session's Create made (guided_build.BUILDS "created") and, while the switch is on, the last
  verify_build answer (AP2's Verify);
- for a data product the caretaker found (guided_care.CARES, AP3's /app/api/care "products"), the Krusgraph item's own
  review.json and outputs.json as AP3 read them, and its last report's verify_build answer and drift.

The state is rebuilt on every request and stored nowhere: not on a disk, not in a log line, not at Krusgraph beyond this
process's memory of the session (at most an hour). No table row is in it: names, types, rules, decisions and counts.
Columns that look like personal data are named with their rule, never with a value. The log line of the route follows
guided_app.log: never a token, a tenant id, a user id or a session id.
"""
from __future__ import annotations

import contextvars
import os
import threading
import time

from .guided_app import MAX_SESSIONS, SESSION_TTL, Store

ENV = "KRUSGRAPH_STUDIO_VIEW"
ON = ("1", "true", "yes", "on")
ACTIONS = ("state", "definition", "lineage", "requirements")
MAX_LIST_CHARS = 3000                   # a pasted requirements list (the request body is at most guided_app.MAX_BODY)
STUDIO = Store(MAX_SESSIONS)            # per session digest: {"check": {c, review}} captured from the start tool's Check
_LOCK = threading.Lock()
_CAPTURE: contextvars.ContextVar = contextvars.ContextVar("krusgraph_studio_capture", default=None)


def on() -> bool:
    """KRUSGRAPH_STUDIO_VIEW, read on every request; off unless 1, true, yes or on."""
    return os.environ.get(ENV, "").strip().lower() in ON


SPLIT_ENV = "KRUSGRAPH_STUDIO_SPLIT"     # VL6: chat left, map right from 1100 px; only with KRUSGRAPH_STUDIO_VIEW on


def split_on() -> bool:
    """VL6: KRUSGRAPH_STUDIO_SPLIT, read on every request; on only with KRUSGRAPH_STUDIO_VIEW on as well."""
    return on() and os.environ.get(SPLIT_ENV, "").strip().lower() in ON


# ------------------------------------------------------------------ what the session already holds ------------------

class capture:
    """Around one start call of /app's step endpoint, while the switch is on: keeps the review file the start tool's own
    Check made (server._start_review), so the state needs no second read. A no-op with the switch off."""

    def __init__(self, sid: str, args: dict) -> None:
        self.sid, self.args, self.token = sid, args, None

    def __enter__(self):
        from .guided_audit import on as audit_on        # AUD1: the data audit is made from the same Check
        from .guided_ossie import on as ossie_on        # OSSIE2: an Ossie file is counted on the same Check's data
        if (on() or audit_on() or ossie_on()) and self.sid:
            self.token = _CAPTURE.set([])
        return self

    def __exit__(self, *exc):
        if self.token is None:
            return False
        got = _CAPTURE.get()
        _CAPTURE.reset(self.token)
        rv = next((r for r in reversed(got or []) if isinstance(r, dict) and r.get("snapshot") and not r.get("error")), None)
        if rv is not None:
            c = {k: str((rv.get("source") or {}).get(k) or self.args.get(k) or "") for k in ("workspace", "source", "schema")}
            with _LOCK:
                kept = dict(STUDIO.get(self.sid) or {})
                kept["check"] = {"c": c, "review": rv, "at": time.time()}
                STUDIO.put(self.sid, kept, time.time() + SESSION_TTL)
        return False


def saw_review(rv) -> None:
    """Called by server._start_review with the review file it made; kept only inside a capture (switch on)."""
    got = _CAPTURE.get()
    if got is not None:
        got.append(rv)


def _decided(rv: dict, kept: dict | None) -> dict:
    """The review with the decisions the guided path recorded laid over it (flow_state), as AP2's dry run builds on."""
    import copy
    ds = [d for d in (kept or {}).get("decisions") or [] if isinstance(d, dict) and d.get("review") in ("accepted", "rejected")]
    if not ds:
        return rv
    rv = copy.deepcopy(rv)
    by_id = {it["id"]: it for it in rv.get("items") or []}
    for d in ds:
        it = by_id.get(d.get("item"))
        if it is not None:
            it["review"], it["reason"] = d["review"], str(d.get("reason") or "decided on the start card")
    return rv


def held(sid: str, who: str, product: str | None = None) -> dict:
    """What this session holds for the state: {c, review, cards, created, verify, drift, product}; review None when
    nothing has been read yet. Memory and the guided path's recorded decisions only; nothing is read from Fabric."""
    from . import flow_state, guided_build, guided_care
    if product is not None:
        p = guided_care.product(sid, product)
        if p is None:
            return {"error": "That data product is not one found for this sign-in.", "kind": "not_found"}
        return {"c": dict(p["c"]), "review": p["review"], "cards": None, "created": list(p["created"]),
                "verify": p.get("studio_verify"), "drift": p.get("studio_drift"), "product": p["name"], "preview": None}
    st = guided_build.BUILDS.get(sid) or {}
    dry, run = st.get("dry") or {}, st.get("run") or {}
    check = (STUDIO.get(sid) or {}).get("check") or {}
    studio = st.get("studio") or {}
    base = dry or run
    if base.get("rv") is not None and (not check or studio.get("at", 0) >= check.get("at", 0)):
        c, rv, cards = dict(base["c"]), base["rv"], studio.get("cards")
    elif check:
        c, rv, cards = dict(check["c"]), check["review"], None
    else:
        c, rv, cards = None, None, None
    if rv is not None and c and all(c.values()):
        rv = _decided(rv, flow_state.state(who, c["workspace"], c["source"], c["schema"]))
    return {"c": c, "review": rv, "cards": cards, "created": list(st.get("created") or []), "verify": studio.get("verify"),
            "drift": None, "product": f"{c['source']} · {c['schema']}" if c else None,
            "preview": studio.get("preview") if cards is not None else None}


def remember_dry(sid: str, cards: list[dict], preview: dict | None = None) -> None:
    """AP2's dry-run cards (with their definitions) and, VL4f, the semantic model's preview answers (VL3, strict mode;
    their group labels are dropped before they are kept, studio_state.preview_section), kept next to the dry run while
    the switch is on."""
    if on() and sid:
        from .guided_build import _state
        from .studio_state import preview_section
        _state(sid)["studio"] = {"cards": [dict(x) for x in cards], "at": time.time(),
                                 "preview": preview_section(preview) if isinstance(preview, dict) else None}


def remember_verify(sid: str, answer: dict) -> None:
    """AP2's last verify_build answer, kept while the switch is on."""
    if on() and sid:
        from .guided_build import _state
        st = _state(sid)
        st.setdefault("studio", {"cards": None, "at": 0})["verify"] = answer


def remember_product(p: dict, key: str, value) -> None:
    """AP3's verify_build answer or drift for a data product, kept on the product while the switch is on."""
    if on() and isinstance(p, dict):
        p[key] = value


# ------------------------------------------------------------------ the state ---------------------------------------

def state(sid: str, who: str, product: str | None = None) -> dict:
    """The studio state of what this session holds (studio_state version 2). Pure assembly, no read."""
    from . import studio_state as ss
    from .mcp_apps_build import item_url
    from . import studio_sample
    if product is None and (kept := studio_sample.held(sid)) is not None:
        return studio_sample.state(kept)                  # APPGAP1: the sample shop, kept by its steps
    h = held(sid, who, product)
    if h.get("error"):
        return h
    if h["review"] is None:
        return ss.empty(None)
    from .review import read as read_review
    rv = read_review(h["review"])
    plan = ss.plan_of_review(rv)
    built = [{**b, **({"url": item_url(b.get("workspace") or "", b.get("type") or "", b.get("id") or "")}
                      if b.get("workspace") else {})} for b in h["created"] if isinstance(b, dict)]
    c = h["c"] or {}
    readable = bool(c) and all(c.get(k) for k in ("workspace", "source", "schema"))
    req = _kept_for(sid, "requirements", c) if readable else None
    return ss.build(plan, rv, version=2, product=h["product"], app_cards=h["cards"], built=built, verify=h["verify"],
                    drift=h["drift"], preview=h.get("preview"), lineage_answer=_lineage_of(sid, c) if readable else None,
                    lineage_readable=readable, source_plan=(req or {}).get("source_plan"),
                    landing=(req or {}).get("landing"), requirements_readable=readable)


def _kept_for(sid: str, what: str, c: dict):
    return ((STUDIO.get(sid) or {}).get(what) or {}).get(_place(c))


def read_requirements(sid: str, who: str, text, product: str | None = None) -> dict:
    """VL4h: a pasted requirements list, read by the source plan (source_plan.build: requirements_draft's fixed word
    lists and the SAP pack, no AI) against the names of the tables this session's plan holds, with IN5's landing drafts
    for what has not landed (source_landing.drafts: text, not run). Pure: no row is read, nothing connects, nothing is
    written; kept in this session's memory for the next state."""
    from . import source_landing, source_plan, studio_state as ss
    from .review import read as read_review
    if not isinstance(text, str) or not text.strip() or len(text) > MAX_LIST_CHARS:
        return {"error": f"Paste the requirements as text, one per line, at most {MAX_LIST_CHARS} characters.",
                "kind": "bad_request"}
    h = held(sid, who, product)
    if h.get("error"):
        return h
    c = h["c"] or {}
    if h["review"] is None or not all(c.get(k) for k in ("workspace", "source", "schema")):
        return {"error": "Choose the data first: the list is read against the tables of a checked source.", "kind": "not_found"}
    plan = ss.plan_of_review(read_review(h["review"]))
    sp = source_plan.build(text, plan.schema, plan)
    kept_req = {"source_plan": sp, "landing": source_landing.drafts(sp, only=source_landing.NOT_LANDED)}
    with _LOCK:
        kept = dict(STUDIO.get(sid) or {})
        kept["requirements"] = {**(kept.get("requirements") or {}), _place(c): kept_req}
        STUDIO.put(sid, kept, time.time() + SESSION_TTL)
    return {"read": True, "requirements": len(sp.get("requirements") or []), "objects": len(sp.get("objects") or [])}


def _place(c: dict) -> str:
    return "\x1f".join(str(c.get(k) or "") for k in ("workspace", "source", "schema"))


def _lineage_of(sid: str, c: dict) -> dict | None:
    return ((STUDIO.get(sid) or {}).get("lineage") or {}).get(_place(c))


def read_lineage(tokens, sid: str, who: str, product: str | None = None) -> dict:
    """VL4f: the lineage tool (server.lineage, read-only: which items in the workspace build on the source's tables)
    for the data product this session holds, with the person's own sign-in, kept in this session's memory so the next
    state draws it. Reads the source's table list and the workspace's items; writes nothing, starts nothing."""
    import json
    from . import server
    h = held(sid, who, product)
    if h.get("error"):
        return h
    c = h["c"] or {}
    if h["review"] is None or not all(c.get(k) for k in ("workspace", "source", "schema")):
        return {"error": "Choose the data first: there is no source to read lineage for.", "kind": "not_found"}
    with server.workload_tokens(tokens):
        text = server.lineage(c["workspace"], c["source"], c["schema"])
    try:
        got = json.loads(text)
    except ValueError:
        got = {"error": "The lineage answer could not be read.", "kind": "error"}
    if not isinstance(got, dict):
        got = {"error": "The lineage answer could not be read.", "kind": "error"}
    if got.get("error"):
        got = {k: str(got[k])[:400] for k in ("error", "kind", "hint") if got.get(k)}
    from .studio_state import lineage_section
    kept_answer = got if got.get("error") else {k: v for k, v in lineage_section(got).items() if k != "status"}
    with _LOCK:
        kept = dict(STUDIO.get(sid) or {})
        kept["lineage"] = {**(kept.get("lineage") or {}), _place(c): kept_answer}
        STUDIO.put(sid, kept, time.time() + SESSION_TTL)
    return {"read": not got.get("error"), **({k: got[k] for k in ("error", "kind", "hint") if got.get(k)})}


def definition(sid: str, ref: str, state_id: str) -> dict:
    """The definition text a card of the current state refers to, from this session's own dry run: answered only when
    `state_id` is the state now and `ref` is one of its cards' references."""
    from . import guided_build
    st = guided_build.BUILDS.get(sid) or {}
    cards = (st.get("studio") or {}).get("cards") or []
    kind = ref[4:] if isinstance(ref, str) and ref.startswith("def:") else None
    hit = next((c for c in cards if c.get("kind") == kind and c.get("definition")), None)
    if hit is None:
        return {"error": "That definition is not in this session's dry run.", "kind": "not_found"}
    return {"ref": ref, "state_id": state_id, "name": hit.get("name"), "text": str(hit["definition"])}


# ------------------------------------------------------------------ the view's page parts (VL4c) --------------------

STATIC_SUB = "studio"                   # fabric_backend/static/studio/: pages.asset_version hashes the top-level files only
_STUDIO_V: str | None = None


def studio_version() -> str:
    """Short hash of the view's own files, for their ?v= (the site's asset_version is not touched by them)."""
    global _STUDIO_V
    if _STUDIO_V is None:
        import hashlib
        from .pages import STATIC_DIR
        h = hashlib.sha256()
        for p in sorted((STATIC_DIR / STATIC_SUB).glob("*")):
            if p.suffix in (".css", ".js"):
                h.update(p.name.encode() + p.read_bytes())
        _STUDIO_V = h.hexdigest()[:10]
    return _STUDIO_V


def page_parts() -> dict | None:
    """What the /app page gains while the switch is on: the view's stylesheet, an empty place for the map (studio.js
    draws the Chat | Map control and the map into it; without the script nothing of it shows) and the script. None while
    the switch is off, so the page is byte for byte as before."""
    if not on():
        return None
    v = studio_version()
    return {"head": f'<link rel="stylesheet" href="/static/{STATIC_SUB}/studio.css?v={v}">',
            "body": '  <div class="studio-root" id="studio-root" data-api="/app/api/studio"'
                    + (' data-split="1"' if split_on() else '') + '></div>',
            "script": f'\n<script src="/static/{STATIC_SUB}/studio.js?v={v}" defer></script>'}
