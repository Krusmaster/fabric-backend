"""OSSIE2 (29 December 2026): an Ossie file, or a Fabric semantic view, in /app: POST /app/api/ossie.

    {action: "check", text, resume_from?}   the keys and links the document declares, counted against the rows of the data
                                            this session's Check was made on (ossie_check.py, as validate_plan(ossie=...))
    {action: "file"}                        that Check's plan as an Ossie file, the person's decisions applied
                                            (review_plan(ossie=true))

Switch: KRUSGRAPH_APP_OSSIE=1 (read on every request), off by default. Off, the /app page is byte for byte as before, the
address and the files under /static/ossie/ are the site's 404. On, the route sits behind the drafts' locks, in the same
order: /app open, this site's Origin and JSON only, a session of an admitted tenant, a rate limit per person and the
organisation's bucket, no-store and noindex on every answer.

The document's text is read in this one request and forgotten: it is not stored, not put in the session and not logged.
The log line holds the action, how long it took and the counts of results, never a name. It is read by safe_yaml.py
before anything in Fabric is. Reads only: counts with the person's own sign-in, nothing is written. The page draws every
word with textContent (static/ossie/ossie.js)."""
from __future__ import annotations

import hashlib
import json
import os
import time

ENV = "KRUSGRAPH_APP_OSSIE"
ON = ("1", "true", "yes", "on")
PATH = "/app/api/ossie"
STATIC_SUB = "ossie"                   # fabric_backend/static/ossie/
RATE = "12/minute,120/hour"            # per person: a check counts in Fabric
MAX_REQUEST = 1_200_000                # the document's 512 KB as JSON text, with its escapes
SHOWN = 200
TITLE = "Check an Ossie file"
LINE = ("Give an Ossie file or a Fabric semantic view: the keys and links it declares are counted against your rows. "
        "Or take the plan of your Check with you as an Ossie file.")
NO_CHECK = "Run Check on your data first."
NO_CHECK_HINT = "The file is counted against the tables you chose in the chat above."
TOO_LARGE = "The plan is too large for one file here."
TOO_LARGE_HINT = "In an assistant, review_plan with ossie=true and tables gives it for fewer tables."
_V: str | None = None


def on() -> bool:
    """KRUSGRAPH_APP_OSSIE, read on every request; off unless 1, true, yes or on."""
    return os.environ.get(ENV, "").strip().lower() in ON


def _plan(sid: str, who: str) -> dict | None:
    """{c, rv} of this session's last Check or dry run with its decisions, or None. An item left open stays out, as in a build."""
    from .guided_build import hold_open
    from .guided_studio import held
    h = held(sid, who)
    c = h.get("c") or {}
    if h.get("review") is None or not all(c.get(k) for k in ("workspace", "source", "schema")):
        return None
    return {"c": {k: c[k] for k in ("workspace", "source", "schema")}, "rv": hold_open(h["review"])}


def view(out: dict) -> dict:
    """The check's answer as the page draws it: words and counts."""
    side = lambda t, cols: f"{t} ({', '.join(cols)})"                                       # noqa: E731
    rows = [{"kind": "link", "name": r["link"], "what": f"{side(r['source'], r['columns'])} \u2192 {side(r['target'], r['target_columns'])}",
             "result": r["result"], "says": r["verdict"]} for r in out["links"]]
    keys = [{"kind": "key", "name": "", "what": side(k["table"], k["columns"]), "result": k["result"], "says": k["verdict"]} for k in out["keys"]]
    m = out.get("metrics") or {}
    left = out.get("left")
    if left:                                             # the items of another part are not repeated in this one
        rows, keys = ([x for x in part if x["result"] != "not counted"] for part in (rows, keys))
    return {"format": out["document"]["format"], "result": out["result"], "links": rows[:SHOWN], "keys": keys[:SHOWN],
            "more": max(0, len(rows) - SHOWN) + max(0, len(keys) - SHOWN),
            "metrics": [{"name": x["metric"], "says": f"{x['asked']} of {x['column']}: {x['why']}"} for x in m.get("no_dax_equivalent") or []],
            "metrics_not_read": [{"name": x["metric"], "says": x["why"]} for x in m.get("not_read") or []],
            "not_read": {"total": out["not_read"]["total"], "items": [
                {"name": " ".join(x for x in (i["what"].replace("_", " "), i["name"]) if x), "says": i["why"]} for i in out["not_read"]["items"]]},
            "notes": [out[k]["note"] for k in ("matched_by_name_only", "other_schema", "inferred_datasets") if out.get(k)],
            **({"left": {"items": left["items"], "resume_from": left["resume_from"]}} if left else {})}


def check(tokens, plan: dict, text: str, resume_from: int = 0) -> dict:
    from . import review as R, server
    c, args = plan["c"], R.carried_arguments(R.read(plan["rv"]))
    with server.workload_tokens(tokens):
        out = json.loads(server.validate_plan(c["workspace"], c["source"], c["schema"], keys=args["keys"] or None,
                                              confirmed=args["confirmed"] or None, resume_from=resume_from, ossie=text))
    return _error(out) or view(out)


def file(tokens, plan: dict) -> dict:
    from . import server
    from .guided_drafts import _part
    c = plan["c"]
    room = server.DRAFT_CHARS.set(4_000_000)
    try:
        with server.workload_tokens(tokens):
            out = json.loads(server.review_plan(c["workspace"], c["source"], c["schema"], previous=plan["rv"], ossie=True))
    finally:
        server.DRAFT_CHARS.reset(room)
    if (bad := _error(out)):
        return bad
    if out.get("truncated"):                             # a file with its end missing is worse than none
        return {"error": TOO_LARGE, "kind": "too_large", "hint": TOO_LARGE_HINT}
    return {"file": {"name": f"krusgraph-plan.{_part(c['source'])}.{_part(c['schema'])}.ossie.yaml", "text": out["ossie"]},
            "left_out": len(out.get("left_out_by_review") or [])}


def _error(out: dict) -> dict | None:
    return {k: str(out[k])[:400] for k in ("error", "kind", "hint") if out.get(k)} if out.get("error") else None


def _readable(data) -> bool:
    if not isinstance(data, dict):
        return False
    if data.get("action") == "file":
        return set(data) == {"action"}
    at = data.get("resume_from", 0)
    return (data.get("action") == "check" and set(data) <= {"action", "text", "resume_from"} and isinstance(data.get("text"), str)
            and type(at) is int and 0 <= at <= 100_000)


def endpoint(app, request, body: bytes):
    """POST /app/api/ossie, called by guided_app.App.ossie with the app's own locks and helpers."""
    from starlette.responses import JSONResponse
    from . import guided_app as G

    def reply(payload: dict, status: int = 200):
        return JSONResponse(payload, status_code=status, headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"})
    if not app.on() or not on():
        return app.not_found(request)
    if not app._same_origin(request) or not request.headers.get("content-type", "").startswith("application/json"):
        return reply({"error": "This address takes JSON from Krusgraph's own page.", "kind": "bad_request"}, 403)
    s = app.session(request)
    if s is None:
        return reply({"error": "Sign in first.", "kind": "sign_in", "login": G.LOGIN}, 401)
    limit = app.__dict__.get("ossie_limit")
    if limit is None:
        from .limits import Limiter, parse
        limit = app.__dict__.setdefault("ossie_limit", Limiter(parse(RATE), []))
    if (hit := app._over(limit, s)) is not None:
        return reply(hit, 429)
    if len(body) > MAX_REQUEST:
        return reply({"error": "The file is too large: at most 512 KB is read.", "kind": "too_large"}, 413)
    try:
        data = json.loads(body)
    except (ValueError, RecursionError):
        data = None
    if not _readable(data):
        return reply({"error": "The request is not readable.", "kind": "bad_request"}, 400)
    plan = _plan(G._digest(request.cookies.get(G.SESSION_COOKIE) or ""), s["who"])
    if plan is None:
        return reply({"error": NO_CHECK, "kind": "no_plan", "hint": NO_CHECK_HINT}, 409)
    tokens, started = G.SessionTokens(app.obo, s["token"], s["tid"], s["who"]), time.monotonic()
    try:
        got = file(tokens, plan) if data["action"] == "file" else check(tokens, plan, data["text"], data.get("resume_from", 0))
    except Exception as exc:                                        # noqa: BLE001 - explained, never leaked
        from .errors import explain
        got = _error(explain(exc, "/app ossie")) or {"error": "It could not be done just now.", "kind": "unexpected"}
    G.log("ossie_" + data["action"], ms=int((time.monotonic() - started) * 1000), kind=got.get("kind"))          # never a name
    return reply(got)


# ------------------------------------------------------------------ the page's parts -----------------------------------

def version() -> str:
    """Short hash of the card's own files, for their ?v= (the site's asset_version is not touched by them)."""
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
    """What /app gains while the switch is on: a closed card under the chat, its stylesheet and script. None while the
    switch is off, so the page is byte for byte as before."""
    if not on():
        return None
    from .safe_yaml import MAX_BYTES
    v = version()
    return {"head": f'<link rel="stylesheet" href="/static/{STATIC_SUB}/ossie.css?v={v}">',
            "body": f"""  <details class="ossie-card" id="ossie-root" data-api="{PATH}" data-max="{MAX_BYTES}" hidden>
    <summary>{TITLE}</summary>
    <p class="muted">{LINE}</p>
    <label for="ossie-pick">Choose a file (YAML or JSON)</label>
    <input type="file" id="ossie-pick" accept=".yaml,.yml,.json">
    <label for="ossie-text">or paste its text</label>
    <textarea id="ossie-text" rows="6" spellcheck="false" autocomplete="off"></textarea>
    <div class="ossie-acts"><button type="button" class="app-chip primary" id="ossie-check">Count its keys and links</button>
    <button type="button" class="app-chip" id="ossie-file">Download the plan as an Ossie file</button></div>
    <p class="muted tiny">The text is sent to Krusgraph when you press the button, read once and not kept. Nothing is written to Fabric.</p>
    <p class="ossie-said" id="ossie-said" role="status" aria-live="polite"></p>
    <div id="ossie-out"></div>
  </details>""",
            "script": f'\n<script src="/static/{STATIC_SUB}/ossie.js?v={v}" defer></script>'}
