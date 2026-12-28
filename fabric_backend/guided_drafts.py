"""APPDL1 (28 December 2026): the drafts of a dry run as files to download from /app, behind KRUSGRAPH_APP_DOWNLOADS.
Off by default. Reads only: nothing is created or changed in Fabric.

What it is. After a dry run on the person's own Fabric the chat's bubble gets a card, "Download the drafts", with three
buttons: the data dictionary (Markdown), the gold views' SQL and dbt's sources file (YAML). Each file is the answer of
the MCP tool that already drafts it (data_dictionary, gold_views_draft, dbt_schema), called as the tool is called, with
the person's own sign-in. There is no generator here: this module names the file, sets its headers and says what went
wrong in the tool's own words. Columns whose names look personal are therefore handled as each tool handles them:
gold_views_draft leaves them out and says so (in the file's head), the other two name every column.

The plan is the session's own. It is the plan of the last dry run this session made (guided_build.BUILDS, kept for
Create), or of the Create that followed it: its three names, its corrections (review.carried_arguments) and what the
person rejected or left open (guided_build.hold_open, workload_api.apply_review), applied to every plan the tool makes
through server.plan_scope, the way the dry run itself did. The browser sends no name: it sends which draft it wants and
the digest of the plan its card was drawn for, so an older card never downloads a newer plan. Before a dry run there is
no plan, and the answer says so.

Switch: KRUSGRAPH_APP_DOWNLOADS=1 (read on every request). Off, the /app page is byte for byte as before, POST
/app/api/drafts and the files under /static/drafts/ are the site's 404. On, the address has the hand-off card's locks
(guided_handoff.endpoint): this site's Origin and JSON only, a session of an admitted tenant, a rate limit per person and
per organisation, no-store and noindex. A file is made in the request and sent; it is kept nowhere. A draft longer than
FILE_CHARS is not sent in part: the answer says that it is too large and what to do.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import unicodedata

ENV = "KRUSGRAPH_APP_DOWNLOADS"
ON = ("1", "true", "yes", "on")
STATIC_SUB = "drafts"                   # fabric_backend/static/drafts/: pages.asset_version hashes the top-level files only
FILE_CHARS = 2_000_000                  # characters of one file; a chat answer stops at server.MAX_RESULT_CHARS (60 000)
NAME_PART = 60                          # characters of the source's and the schema's name in a file name
RATE = "12/minute,120/hour"             # per person: a draft reads and counts the tables again, as plan_backend does

TITLE = "Download the drafts"
LINE = "Text files from the plan of this dry run. Making one reads and counts the tables again; nothing is written to Fabric."
NO_PLAN = "There is no plan to draft from yet."
NO_PLAN_HINT = "Choose your workspace, source and schema, run the check and then the dry run: the drafts are made from its plan."
OLD_PLAN = "This card is from an earlier dry run than the last one."
OLD_PLAN_HINT = "Use the card under the last dry run, or run the dry run again."
TOO_LARGE = "This draft is too large for one file, so nothing was downloaded."
TOO_LARGE_HINT = "Choose a schema with fewer tables, or ask the MCP tool {tool} for some of them with its tables argument."

# The drafts in the order the card shows them: the tool, the field of its answer that holds the text, the file's name,
# extension and media type (RFC 7763, 6922 and 9512), the button and the line beside it.
DRAFTS = {
    "data_dictionary": {"tool": "data_dictionary", "file": "data-dictionary", "ext": "md", "type": "text/markdown",
                        "label": "Data dictionary",
                        "note": "Markdown. Every table and column, each key and link with its rule; the descriptions are yours to fill in."},
    "gold_views": {"tool": "gold_views_draft", "file": "gold-views", "ext": "sql", "type": "application/sql",
                   "label": "Gold views",
                   "note": "Spark SQL. Columns whose names look personal are left out unless a view joins on them; the file says which."},
    "dbt_sources": {"tool": "dbt_schema", "file": "dbt-sources", "ext": "yml", "type": "application/yaml",
                    "label": "dbt sources",
                    "note": "YAML. The tables as dbt sources, with tests on their keys and links."},
}


def on() -> bool:
    """KRUSGRAPH_APP_DOWNLOADS, read on every request; off unless 1, true, yes or on."""
    return os.environ.get(ENV, "").strip().lower() in ON


# ------------------------------------------------------------------ this session's plan -------------------------------

def plan_of(sid: str) -> dict | None:
    """{c, rv, id} of this session's last dry run, or of the Create that used it; None before a dry run. `id` is a
    digest of the names, the plan and the decisions, the same for a dry run and its Create."""
    from .guided_build import BUILDS
    st = BUILDS.get(sid) or {}
    for held in (st.get("dry"), st.get("run")):
        if held and held.get("c") and held.get("rv"):
            c, rv = held["c"], held["rv"]
            raw = json.dumps([c, rv.get("plan_id"), rv.get("schema_fingerprint"),
                              [[it.get("id"), it.get("review")] for it in rv.get("items") or []]], sort_keys=True, default=str)
            return {"c": c, "rv": rv, "id": hashlib.sha256(raw.encode()).hexdigest()[:24]}
    return None


def card(held: dict) -> dict:
    c = held["c"]
    return {"title": TITLE, "line": LINE, "plan": held["id"],
            "place": " \u203a ".join(str(c[k]) for k in ("workspace", "source", "schema")),
            "drafts": [{"draft": k, "label": d["label"], "ext": "." + d["ext"], "note": d["note"]} for k, d in DRAFTS.items()]}


# ------------------------------------------------------------------ one file ------------------------------------------

def _part(name: str) -> str:
    """A name as one part of a file name: small letters a-z, digits and single hyphens, never empty."""
    text = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:NAME_PART].strip("-") or "x"


def file_name(draft: str, c: dict) -> str:
    """krusgraph-data-dictionary.sales-lh.dbo.md: ASCII only, so nothing of a Fabric name can end the header or the path."""
    d = DRAFTS[draft]
    return f"krusgraph-{d['file']}.{_part(c['source'])}.{_part(c['schema'])}.{d['ext']}"


def _sql(out: dict, c: dict) -> str:
    """gold_views_draft's statements, one after the other as it wrote them, under what its answer says beside them."""
    from .gold import _sql_comment
    head = [f"Draft of the gold views over {c['source']} / {c['schema']}, from Krusgraph's gold_views_draft. Nothing was created.",
            str(out.get("summary") or ""),
            "Run the silver notebook first: the views read its tables. CREATE OR REPLACE writes over a view of the same name; the "
            "notebook of create_gold_views stops before a table or view it did not make, and this file does not."]
    notice = (out.get("personal_data") or {}).get("notice")
    lines = [_sql_comment(x) for x in (*head, notice) if x]
    return "\n".join(lines) + "\n\n" + "\n\n".join(v["sql"].rstrip().rstrip(";") + ";" for v in out.get("views") or []) + "\n"


def make(tokens, held: dict, draft: str) -> dict:
    """The file {name, type, text}, or the tool's own {error, kind, hint}. The tool runs on the dry run's plan with the
    person's tokens; DRAFT_CHARS lets it answer in full where a chat answer would be cut."""
    from . import review as R, server, workload_api as W
    from .guided_build import hold_open
    c, d = held["c"], DRAFTS[draft]
    rv = R.read(hold_open(held["rv"]))
    carried = R.carried_arguments(rv)
    tool = getattr(server, d["tool"])
    room = server.DRAFT_CHARS.set(2 * FILE_CHARS)                # JSON's escapes make the answer longer than the text in it
    try:
        with server.workload_tokens(tokens), server.plan_scope(lambda plan: W.apply_review(plan, rv)[0]):
            out = json.loads(tool(workspace=c["workspace"], source=c["source"], schema=c["schema"],
                                  keys=carried["keys"] or None, confirmed=carried["confirmed"] or None))
    finally:
        server.DRAFT_CHARS.reset(room)
    if out.get("error"):
        return {k: str(out[k])[:400] for k in ("error", "kind", "hint") if out.get(k)}
    text = "" if out.get("truncated") else {"data_dictionary": lambda: out["markdown"], "dbt_sources": lambda: out["yaml"],
                                            "gold_views": lambda: _sql(out, c)}[draft]()
    if out.get("truncated") or len(text) > FILE_CHARS:           # a file with its end missing is worse than none
        return {"error": TOO_LARGE, "kind": "too_large", "hint": TOO_LARGE_HINT.format(tool=d["tool"])}
    return {"name": file_name(draft, c), "type": d["type"], "text": text}


# ------------------------------------------------------------------ the address ---------------------------------------

def endpoint(app, request, body: bytes):
    """POST /app/api/drafts, with the hand-off card's locks and only while the switch is on:
      {action: "card"}                 the card for this session's last dry run, or {card: null}
      {action: "file", draft, plan}    the file itself, as an attachment; {error, kind, hint} as JSON when there is none"""
    from starlette.responses import JSONResponse, Response
    from . import guided_app as G
    nostore = {"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"}

    def reply(payload: dict, status: int = 200):
        return JSONResponse(payload, status_code=status, headers=nostore)
    if not app.on() or not on():
        return app.not_found(request)
    if not app._same_origin(request) or not request.headers.get("content-type", "").startswith("application/json"):
        return reply({"error": "This address takes JSON from Krusgraph's own page.", "kind": "bad_request"}, 403)
    s = app.session(request)
    if s is None:
        return reply({"error": "Sign in first.", "kind": "sign_in", "login": G.LOGIN}, 401)
    try:
        data = json.loads(body[:G.MAX_BODY]) if len(body) <= G.MAX_BODY else None
    except ValueError:
        data = None
    want = {"card": {"action"}, "file": {"action", "draft", "plan"}}.get(data.get("action") if isinstance(data, dict)
                                                                         and isinstance(data.get("action"), str) else "")
    if want is None or set(data) != want or (data["action"] == "file" and (
            not isinstance(data["draft"], str) or data["draft"] not in DRAFTS or not isinstance(data["plan"], str))):
        return reply({"error": "The request is not readable.", "kind": "bad_request"}, 400)
    sid = G._digest(request.cookies.get(G.SESSION_COOKIE) or "")
    held = plan_of(sid)
    if data["action"] == "card":                                   # this process's memory only
        if (hit := app._over(app.studio_limit, s)) is not None:
            return reply(hit, 429)
        return reply({"card": card(held) if held else None})
    if (hit := app._over(_limiter(app), s)) is not None:           # the person's bucket, then the organisation's (APOPEN1)
        return reply(hit, 429)
    if held is None:
        return reply({"error": NO_PLAN, "kind": "no_plan", "hint": NO_PLAN_HINT}, 409)
    if data["plan"] != held["id"]:
        return reply({"error": OLD_PLAN, "kind": "stale", "hint": OLD_PLAN_HINT}, 409)
    try:
        got = make(G.SessionTokens(app.obo, s["token"], s["tid"], s["who"]), held, data["draft"])
    except Exception as exc:                                        # noqa: BLE001 - explained, never leaked
        from .errors import explain
        why = explain(exc, "/app drafts")
        got = {k: str(why[k])[:400] for k in ("error", "kind", "hint") if why.get(k)}
    G.log("draft", draft=data["draft"], chars=len(got["text"]) if got.get("text") else None, kind=got.get("kind"))   # never a name
    if got.get("error"):
        return reply(got)
    return Response(got["text"].encode("utf-8"), headers={
        **nostore, "Content-Type": f"{got['type']}; charset=utf-8", "Content-Disposition": f'attachment; filename="{got["name"]}"',
        "X-Content-Type-Options": "nosniff"})


def _limiter(app):
    lim = getattr(app, "drafts_limit", None)
    if lim is None:
        from .limits import Limiter, parse
        lim = app.drafts_limit = Limiter(parse(RATE), [])
    return lim


# ------------------------------------------------------------------ the page's parts -----------------------------------

_V: str | None = None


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
    """What /app gains while the switch is on: an empty place (drafts.js draws the card into the chat), the card's
    stylesheet and script. None while the switch is off, so the page is byte for byte as before."""
    if not on():
        return None
    v = version()
    return {"head": f'<link rel="stylesheet" href="/static/{STATIC_SUB}/drafts.css?v={v}">',
            "body": '  <div class="drafts-root" id="drafts-root" data-api="/app/api/drafts" hidden></div>',
            "script": f'\n<script src="/static/{STATIC_SUB}/drafts.js?v={v}" defer></script>'}
