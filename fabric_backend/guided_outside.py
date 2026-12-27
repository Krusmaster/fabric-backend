"""Round DBSTART1 (27 December 2026): "My data is not in Fabric yet" on /app, POST /app/api/outside.

    {action: "step", step}                              one step of outside_fabric.py, as the start tool answers it
    {action: "plan", system, export, counts?, schema?}  the plan from the export file (migrate.plan_migration, dry run)
    {action: "report", system, export, counts?, schema?} the same as the migration report, to save (Markdown and JSON)
    {action: "compare", system, export, counts?, schema?, before?, workspace, source, fabric_schema}
                                                        after landing: the tables in Fabric next to that plan
    {action: "go", workspace, source, fabric_schema}    keep the chosen place for this session, so the chat offers to go on
                                                        with it (guided_app.resume_button); reads nothing

Off by default. While KRUSGRAPH_OUTSIDE_FABRIC is not on (read on every request) the address and the files under
/static/outside/ are the site's ordinary 404 and the /app page is byte for byte as before. With it on, the route sits
behind the data audit's locks, in the same order: /app open, this site's Origin and JSON only, a session of an admitted
tenant, a rate limit per person and the organisation's bucket, no-store and noindex on every answer. plan, report and
compare also need KRUSGRAPH_DB_EXPORT and KRUSGRAPH_MIGRATION_TOOLS; without them the page never offers them and the
address refuses them.

What is sent and kept. Nothing leaves the browser until the person has chosen a file and pressed the button that says
Send. The export's text is then read in this one request, planned in memory and forgotten: it is not stored, not put in
a session and not logged; the log line holds the action, the system and whether it worked. The browser keeps the file in
the page's memory until the tab closes or the person presses "Forget the file", and sends it again for the next question.
`step`, `plan` and `report` call no Fabric. `compare` reads the landed schema and counts it with the person's own
sign-in, as migration_compare does; only counts and sums come back.

The plan is the engine's own (migration_tools' checks, migrate.plan_migration); this module only leaves out what the page
does not draw (plan_view, compare_view). Names from the file are data: they are answered as JSON text and drawn with
textContent (static/outside/outside.js), never as markup.
"""
from __future__ import annotations

import json
import re
import time

from . import outside_fabric as O

STATIC_SUB = "outside"                 # fabric_backend/static/outside/
PATH = "/app/api/outside"
ACTIONS = {"step": {"step"},
           "plan": {"system", "export", "counts", "schema"},
           "report": {"system", "export", "counts", "schema"},
           "compare": {"system", "export", "counts", "schema", "before", "workspace", "source", "fabric_schema"},
           "go": {"workspace", "source", "fabric_schema"}}
RATE = "20/minute,300/hour"            # per person: a plan reads up to 2 MiB of names
SHOWN = 200                            # tables, keys and links drawn; the report file has them all
NAME = 200
_V: str | None = None
FIELDS = ("stage", "say", "lines", "system", "note", "script", "commands", "count_commands", "links", "landing", "guide")

on = O.on


# ------------------------------------------------------------------ what the page draws ----------------------------

def step_view(out: dict) -> dict:
    """One step of the path for the page: its words, texts to copy, links, and its choices as {label, hint, step}."""
    v = {k: out[k] for k in FIELDS if out.get(k)}
    if v.get("landing"):                         # the page draws each route by itself; the last line says who sets it up
        v["lines"] = v["lines"][-1:]
    v["choices"] = [{"label": a["label"], "hint": a.get("hint") or "", "step": a["arguments"]["step"],
                     **({"selected": True} if a.get("selected") else {})}
                    for a in out["actions"] if a.get("kind") == "choose"]
    v["export_here"] = O.export_on()
    return v


REPAIR = ". Repair it in the source, or decide to land it as it is and leave the key or link out"


def _capital(s: str) -> str:
    return s[:1].upper() + s[1:]


def _short(says: str) -> str:
    """The words after the mark the page draws beside them (Holds, Broken, Not counted)."""
    for start in ("counted and broken: ", "not counted yet: ", "not counted: "):
        if says.startswith(start):
            return _capital(says[len(start):])
    return says


def _lands(o: dict) -> dict:
    """How one table can get into Fabric, in words; the rule, the reason and the page behind it stay with it."""
    x = o["landing"]
    how = str(x["how"])
    if o["kind"] == "view":
        word = "Rebuild it in Fabric"
    elif how.startswith("Mirroring"):
        word = "Mirroring, or a Copy job" if x.get("alternative") else "Mirroring"
    else:
        word = "Copy job"
    page = str(x.get("source") or "")
    return {"how": word, "why": str(x.get("note") or ""), "page": page if page.startswith("https://learn.microsoft.com/") else ""}


def _found_by(e: dict, label: str) -> str:
    if not e.get("declared"):
        return f"Krusgraph's rule {e['rule']} suggests it from the names"
    says = str(e.get("engine_says") or "")
    return f"{label} declares it" + (f" ({says})" if says else "")


def plan_view(r: dict, label: str) -> dict:
    """The plan as the page draws it, from plan_migration's report. States: holds, broken, not_counted."""
    c = r["count_before_move"]
    keys = {}
    for k in c["keys"]:
        keys.setdefault(k["table"], k)
    rows = {t["table"]: t.get("estimated_rows") for t in r["source_status"]["tables"]}
    counted = {t["table"]: t.get("counted_rows") for t in c.get("tables") or []}
    tables = []
    for o in r["objects"]:
        n, k = o["object"], keys.get(o["object"])
        tables.append({"name": n, "kind": o["kind"], "rows": counted.get(n), "estimated": rows.get(n),
                       "key": {"columns": k["columns"], "by": _found_by(k, label), "state": k["status"], "says": k["says"]} if k else None,
                       "lands": _lands(o),
                       "notes": [f"{f['column']} ({f['type']}): {f['finding']}" for f in o.get("column_findings") or []][:20]})
    links = [{"source": x["source"], "source_cols": x["source_cols"], "target": x["target"], "target_cols": x["target_cols"],
              "by": _found_by(x, label), "state": x["status"], "says": x["says"]} for x in c["links"]]
    s = c["script"]
    by_hand = [x for x in r["manual"] if not x.endswith("does not land as a plain column") and x not in c["broken"]
               and not any(x.startswith(o["object"] + ":") for o in r["objects"] if o["kind"] == "view")]
    findings = [str(x) for x in (r["source_status"].get("findings") or []) + list(c.get("findings") or [])]
    missing = r["source_status"].get("sees_all_metadata") is False
    return {"system": label, "database": r["source_status"].get("database"), "schema": r["schema"],
            "counts": {"tables": r["counts"]["tables"], "views": r["counts"]["views"], "keys": len(c["keys"]), "links": len(c["links"])},
            "state": dict(c["counts"]), "result": c["result"], "says": c["says"],
            "broken": [x.removesuffix(REPAIR).replace(": counted and broken: ", ": ").replace(" -> ", " → ") for x in c["broken"][:SHOWN]],
            "tables": tables[:SHOWN], "links": links[:SHOWN],
            "more": {"tables": max(0, len(tables) - SHOWN), "links": max(0, len(links) - SHOWN)},
            "by_hand": by_hand[:SHOWN], "findings": findings[:40], **({"incomplete": True} if missing else {}),
            "count_script": {"file": s["file"], "sql": s["sql"], "run": s["run"], "parts": len(s["parts"]),
                             "apart": [{"file": x.get("file") or f"part-{i + 1}.sql", "sql": x["sql"], "cost": x.get("cost") or ""}
                                       for i, x in enumerate(s["apart"]) if x.get("sql")],
                             "left_out": [str(x) for x in s["left_out"]][:40], "tried": re.sub(r" \(round \w+\)", "", s.get("run_by_krusgraph") or "")},
            "count_note": O.count_note(r["source_status_engine"], [s["file"]] + [x["file"] for x in s["apart"] if x.get("file")]),
            "after_query": {"file": f"krusgraph-after-landing-{r['source_status_engine']}.sql", "sql": r["after_landing"]["source_sql"]}}


STATE_IN_FABRIC = {"holds": "holds", "duplicates": "broken", "nulls": "broken", "orphans": "broken", "not_counted": "not_counted"}


def compare_view(r: dict, where: dict) -> dict:
    """After landing: which tables are there, and each declared key and link as Fabric counted it, next to the count from
    before the move when there was one. With `before` (the totals query's result) the differences too."""
    missing = list(r["after_landing"]["not_on_fabric_side"])
    planned = [o["object"] for o in r["objects"] if o["kind"] != "view"]
    gone = {m.lower() for m in missing}
    spelled = {t.lower(): t for t in planned}
    missing = [spelled.get(m.lower(), m) for m in missing]           # as the source spells them
    d = r["declared_status"]

    def row(e: dict, name: str) -> dict:
        return {"name": name, "state": STATE_IN_FABRIC.get(e["declared_status"], "not_counted"),
                "says": _short(str(e.get("says") or e.get("reason") or "")), "before": _before_words(e)}
    items = [row(k, f"{k['table']} ({', '.join(k['columns'])})") for k in d["keys"]] + \
            [row(x, f"{x['source']} ({', '.join(x['source_cols'])}) → {x['target']}") for x in d["links"]]
    out = {"place": where, "tables": {"planned": len(planned), "landed": len([t for t in planned if t.lower() not in gone]),
                                      "missing": missing[:SHOWN]},
           "items": items[:SHOWN], "more": max(0, len(items) - SHOWN),
           "state": {s: sum(1 for x in items if x["state"] == s) for s in ("holds", "broken", "not_counted")}}
    cmp = r.get("comparison")
    if cmp:
        out["totals"] = {"kept": bool(cmp["kept"]), "differences": [str(x) for x in cmp["differences"]][:SHOWN]}
    return out


def _before_words(e: dict) -> str:
    """The source's own count from before the move, when the counting result came with the export."""
    b = e.get("source_counted")
    if not isinstance(b, dict):
        return ""
    if "orphans" in b:
        return f"{b['orphans']} rows without a match" if b["orphans"] else "it held"
    bad = int(b.get("duplicates") or 0) + int(b.get("nulls") or 0)
    return f"{bad} rows repeated or without a value" if bad else "it held"


# ------------------------------------------------------------------ the work ---------------------------------------

def _bad(msg: str):
    from .infer import PlanInputError
    return PlanInputError(msg)


def _files(data: dict) -> dict:
    """The export and the optional counting result as migration_plan takes them, checked before anything is read."""
    from . import migration_tools as mt
    if not isinstance(data.get("export"), str) or not data["export"].strip():
        raise _bad("export: choose the file the script printed, krusgraph-export.json")
    counts = data.get("counts")
    if counts is not None and (not isinstance(counts, str) or not counts.strip()):
        raise _bad(f"counts: choose the counting script's result, {O.COUNT_FILE}")
    mt.check_export({O.EXPORT_FILE: data["export"]})
    return {O.EXPORT_FILE: data["export"], **({O.COUNT_FILE: counts} if counts else {})}


def schemas(export: str) -> list[dict]:
    """The schemas in the file with their number of tables and views; [] when the file is not one the reader takes."""
    from .migrate import dbexport
    doc = dbexport.as_read({O.EXPORT_FILE: export})
    n: dict[str, int] = {}
    for t in (doc or {}).get("tables") or []:
        if isinstance(t, dict) and isinstance(t.get("table_schema"), str):
            n[t["table_schema"]] = n.get(t["table_schema"], 0) + 1
    return [{"name": k, "tables": v} for k, v in sorted(n.items())]


def _planned(data: dict, **kw) -> tuple[dict | None, dict]:
    """(what to ask first, the plan): a file with several schemas asks which one."""
    from . import migration_tools as mt
    from .migrate import declared
    files, schema = _files(data), data.get("schema") or None
    if schema is None and len(names := schemas(data["export"])) > 1:
        return {"choose_schema": names[:SHOWN]}, {}
    export, counts = mt._counts(files, data["system"])
    out = mt._plan(export, data["system"], schema, target="lakehouse", not_landed=declared.HOSTED_NOT_LANDED, **counts, **kw)
    return None, out


def plan(data: dict) -> dict:
    ask, out = _planned(data)
    if ask:
        return ask
    r = out["report"]
    r["source_status_engine"] = data["system"]
    return {"plan": plan_view(r, O.name(data["system"]))}


def report(data: dict) -> dict:
    from . import migration_tools as mt
    ask, out = _planned(data)
    if ask:
        return ask
    a = mt.report_answer(out, {O.EXPORT_FILE: data["export"]}, {})
    from .migrate.report import dumps
    return {"files": [{"name": a["report_file_name"], "text": a["report"]}, {"name": a["file_name"], "text": dumps(a["report_json"])}]}


def compare(data: dict) -> dict:
    """The landed tables next to the plan, read with the caller's token (inside server.workload_tokens)."""
    from . import migration_tools as mt
    from . import server as S
    where = {k: data.get(k) for k in ("workspace", "source", "fabric_schema")}
    if not all(isinstance(x, str) and x.strip() for x in where.values()):
        raise _bad("workspace, source and fabric_schema: choose where the tables landed")
    before = mt.check_before(data["before"]) if data.get("before") else None
    files = _files(data)
    if data.get("schema") is None and len(names := schemas(data["export"])) > 1:
        return {"choose_schema": names[:SHOWN]}
    s, execute = S._connected(where["workspace"], where["source"], where["fabric_schema"], None)
    try:
        export, counts = mt._counts(files, data["system"])
        out = mt._plan(export, data["system"], data.get("schema") or None, fabric_schema=s, before=before, fabric_execute=execute,
                       fabric_schema_name=s.schema, **counts)
    finally:
        getattr(execute, "close", lambda: None)()
    return {"compare": compare_view(out["report"], where)}


# ------------------------------------------------------------------ the endpoint -----------------------------------

def _readable(data) -> bool:
    if not isinstance(data, dict) or data.get("action") not in ACTIONS or set(data) - {"action"} - ACTIONS[data["action"]]:
        return False
    if any(not isinstance(v, str) for k, v in data.items() if v is not None):
        return False
    return all(len(data[k]) <= NAME for k in ("system", "schema", "workspace", "source", "fabric_schema", "step") if data.get(k))


def endpoint(app, request, body: bytes):
    """POST /app/api/outside, called by guided_app.App.outside with the app's own locks and helpers."""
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
    limit = app.__dict__.get("outside_limit")
    if limit is None:
        from .limits import Limiter, parse
        limit = app.__dict__.setdefault("outside_limit", Limiter(parse(RATE), []))
    if (hit := app._over(limit, s)) is not None:
        return answer(hit, 429)
    try:
        data = json.loads(body)
    except (ValueError, RecursionError):
        data = None
    if not _readable(data):
        return answer({"error": "The request is not readable.", "kind": "bad_request"}, 400)
    action = data["action"]
    if action == "step":
        if not O.is_step(data.get("step")):
            return answer({"error": "This page has no such step.", "kind": "bad_request"}, 400)
        return answer(step_view(O.answer(data["step"])))
    if action == "go":
        place = {k: (data.get(f) or "").strip() for k, f in (("workspace", "workspace"), ("source", "source"), ("schema", "fabric_schema"))}
        if not all(place.values()):
            return answer({"error": "Choose where the tables landed first.", "kind": "bad_request"}, 400)
        GA.keep_place(GA._digest(request.cookies.get(GA.SESSION_COOKIE) or ""), {"stage": "check", "chosen": place})
        return answer({"go": GA.PATH})
    data["system"] = O.system_of(data.get("system"))
    if data["system"] not in O.ENGINES or not O.export_on():
        return answer({"error": "This server makes no plan from that file.", "kind": "unsupported",
                       "hint": "Do it on your own computer, or land the tables in Fabric first."}, 400)
    started = time.monotonic()
    try:
        if action == "compare":
            from .server import workload_tokens
            with workload_tokens(GA.SessionTokens(app.obo, s["token"], s["tid"], s["who"])):
                got = compare(data)
        else:
            got = plan(data) if action == "plan" else report(data)
        GA.log("outside_" + action, system=data["system"], ms=int((time.monotonic() - started) * 1000))
        return answer(got)
    except Exception as exc:                                    # noqa: BLE001 — explained, never leaked
        from .errors import explain
        got = explain(exc, "/app outside")
        GA.log("outside_failed", action=action, error=type(exc).__name__, kind=got.get("kind"))
        return answer({k: str(got[k])[:600] for k in ("error", "kind", "hint") if got.get(k)})


# ------------------------------------------------------------------ the page parts ---------------------------------

def outside_version() -> str:
    """Short hash of the path's own files, for their ?v=."""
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
    """What the /app page gains while the switch is on; None while it is off, so the page is byte for byte as before."""
    if not on():
        return None
    from .guided_app import STEP
    from .migration_tools import MAX_BEFORE_BYTES, MAX_EXPORT_BYTES
    v = outside_version()
    return {"head": f'<link rel="stylesheet" href="/static/{STATIC_SUB}/outside.css?v={v}">',
            "body": (f'  <div class="out-root" id="out-root" data-api="{PATH}" data-step="{STEP}" data-label="{O.LABEL}"'
                     f' data-max="{MAX_EXPORT_BYTES}" data-max-counts="{MAX_BEFORE_BYTES}" hidden></div>'),
            "script": f'\n<script src="/static/{STATIC_SUB}/outside.js?v={v}" defer></script>'}
