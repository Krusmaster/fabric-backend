"""AUD1 (22 December 2026, experimental): the data audit in /app, POST /app/api/audit.

    POST /app/api/audit {action: "report"}                 the data audit of this session's last Check (audit_report)
    POST /app/api/audit {action: "report", sample: true}   the same on the synthetic shop (seed.py), no Fabric read

Off by default. While KRUSGRAPH_AUDIT is not 1, true, yes or on (read on every request) the route is the site's
ordinary 404 for every method, its files under /static/audit/ are the site's 404, the /app page is byte for byte as
before, and no Check is kept for it. With the switch on the route sits behind exactly the studio view's locks, in the
same order (guided_app.App.studio): /app open, this site's Origin and JSON only, a session of an admitted tenant, a
rate limit per person and the organisation's bucket, no-store and noindex on every answer.

Read-only, and it reads nothing new. The report runs no count and makes no Fabric call: it is composed
(audit_report.compose) from the review file the start tool's own Check made in this session, with the decisions the
guided path recorded laid over it (guided_studio.held, the same memory the studio view reads). On the sample it is
composed from seed.py's shop and the counts the sample's Check already made (start_flow._sample_counted). The report is
answered and forgotten: nothing of it is stored, on a disk, in a log line or in memory; the page offers it as files the
person saves (a Blob each). The log line says that a report was made, and nothing about it.

The page parts (page_parts): one stylesheet, one empty place and one script, from fabric_backend/static/audit/ (its own
?v=; pages.asset_version hashes the top-level files only, so the site's other pages do not change). The script draws
"Where is your data?" through the step endpoint (/app/api/step, the start tool's own steps), the map from the Check's
answer while it is drawn, the result card, the report with a print stylesheet and the .md and .json downloads, and
"Build from this audit", which asks for today's dry run (POST /app/api/build {action: dry_run}, or the sample's own dry
run step) and changes nothing else. The step-by-step chat stays one tap away and works as before.
"""
from __future__ import annotations

import json
import os
import re
import time

ENV = "KRUSGRAPH_AUDIT"
ON = ("1", "true", "yes", "on")
ACTIONS = ("report",)
STATIC_SUB = "audit"                   # fabric_backend/static/audit/
SAMPLE_SOURCE = {"source": "Sample shop", "schema": "shop"}
SAMPLE_CHECKED = "counted on the synthetic shop's rows"
RATE = "60/minute,1200/hour"           # per person; the report reads memory only
_V: str | None = None


def on() -> bool:
    """KRUSGRAPH_AUDIT, read on every request; off unless 1, true, yes or on."""
    return os.environ.get(ENV, "").strip().lower() in ON


# ------------------------------------------------------------------ the report -------------------------------------

def _now() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")


def sample_review() -> dict:
    """The review file of the synthetic shop, as the sample's Check counted it (start_flow._sample_counted: validate_plan
    on seed.py's rows, once per process). Pure; no Fabric."""
    from . import demo, review, start_flow
    from .infer import plan
    from .seed import schema
    p = plan(schema("shop"), keys=demo.DEMO_KEYS)
    return review.build(p, plan(schema("shop")), {"platform": "sample", **SAMPLE_SOURCE}, checks=start_flow._sample_counted(),
                        checked_at="")


def sample_report(generated_at: str | None = None) -> dict:
    from . import audit_report
    return audit_report.compose(sample_review(), sample=True, generated_at=generated_at, checked=SAMPLE_CHECKED)


def own_report(sid: str, who: str, generated_at: str | None = None) -> dict:
    """The audit of this session's last Check on the person's own data, or {error, kind} when there is none yet."""
    from . import audit_report
    from .guided_studio import held
    h = held(sid, who)
    if h.get("error"):
        return h
    c = h.get("c") or {}
    if h.get("review") is None or not all(c.get(k) for k in ("workspace", "source", "schema")):
        return {"error": "Choose the data first: the audit is made from a Check of your tables.", "kind": "not_found"}
    return audit_report.compose(h["review"], source=c, generated_at=generated_at)


def file_base(report: dict) -> str:
    """<source>_data_audit, from the names the person chose; letters, digits, dot, dash and underscore only."""
    h = report.get("head") or {}
    name = "_".join(str(h[k]) for k in ("source", "schema") if h.get(k)) or "source"
    safe = re.sub(r"_+", "_", re.sub(r"[^A-Za-z0-9._-]+", "_", name)).strip("._")
    return (safe or "source")[:80] + "_data_audit"


def answer_of(report: dict) -> dict:
    from . import audit_report
    if report.get("error"):
        return {k: str(report[k])[:400] for k in ("error", "kind", "hint") if report.get(k)}
    return {"report": report, "card": audit_report.card(report), "markdown": audit_report.markdown(report),
            "json": audit_report.dumps(report), "file": file_base(report)}


# ------------------------------------------------------------------ the endpoint -----------------------------------

def endpoint(app, request, body: bytes):
    """POST /app/api/audit, called by guided_app.App.audit with the app's own locks and helpers."""
    from starlette.responses import JSONResponse
    from . import guided_app as GA
    nostore = {"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"}

    def answer(payload: dict, status: int = 200):
        return JSONResponse(payload, status_code=status, headers=nostore)
    if not app.on() or not on():
        return app.not_found(request)
    if not app._same_origin(request) or not request.headers.get("content-type", "").startswith("application/json"):
        return answer({"error": "This address takes JSON from Krusgraph's own page.", "kind": "bad_request"}, 403)
    s = app.session(request)
    if s is None:
        return answer({"error": "Sign in first.", "kind": "sign_in", "login": GA.LOGIN}, 401)
    limit = app.__dict__.get("audit_limit")
    if limit is None:
        from .limits import Limiter, parse
        limit = app.__dict__.setdefault("audit_limit", Limiter(parse(RATE), []))
    if (hit := app._over(limit, s)) is not None:
        return answer(hit, 429)
    try:
        data = json.loads(body[:GA.MAX_BODY]) if len(body) <= GA.MAX_BODY else None
    except ValueError:
        data = None
    if (not isinstance(data, dict) or data.get("action") not in ACTIONS or data.get("sample") not in (None, True)
            or set(data) - {"action", "sample"}):
        return answer({"error": "The request is not readable.", "kind": "bad_request"}, 400)
    sid = GA._digest(request.cookies.get(GA.SESSION_COOKIE) or "")
    started = time.monotonic()
    try:
        report = sample_report(_now()) if data.get("sample") else own_report(sid, s["who"], _now())
        got = answer_of(report)
        GA.log("audit_report", sample=bool(data.get("sample")), made=not got.get("error"),
               ms=int((time.monotonic() - started) * 1000))
        return answer(got)
    except Exception as exc:                                    # noqa: BLE001 — explained, never leaked
        from .errors import explain
        got = explain(exc, "/app audit")
        GA.log("audit_failed", error=type(exc).__name__, kind=got.get("kind"))
        return answer({k: str(got[k])[:400] for k in ("error", "kind", "hint") if got.get(k)})


# ------------------------------------------------------------------ the page parts ---------------------------------

def audit_version() -> str:
    """Short hash of the audit's own files, for their ?v=."""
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
    """What the /app page gains while the switch is on: the audit's stylesheet, an empty place for it (audit.js draws
    into it; without the script the chat is as before) and the script. None while the switch is off, so the page is
    byte for byte as before."""
    if not on():
        return None
    from .guided_app import AUDIT, BUILD, LOGOUT, STEP
    v = audit_version()
    return {"head": f'<link rel="stylesheet" href="/static/{STATIC_SUB}/audit.css?v={v}">',
            "body": (f'  <div class="audit-root" id="audit-root" data-api="{AUDIT}" data-step="{STEP}" data-build="{BUILD}"'
                     f' data-logout="{LOGOUT}" hidden></div>'),
            "script": f'\n<script src="/static/{STATIC_SUB}/audit.js?v={v}" defer></script>'}
