"""AP3: the caretaker in /app (guided_app.py): a "Since last time" report per data product the person built, and at
most three fixes as buttons, chosen by fixed rules.

The founder's decision (25 November 2026): "we run it for the customer", with the rule engine as the agent. No AI model
anywhere: every number in the report comes from an engine reader the product already has, called with the signed-in
person's own on-behalf-of tokens (guided_app.SessionTokens, through server.workload_tokens), and every proposal is one
rule of PROPOSE below over what those readers said. Nothing runs on a schedule, and nothing is written without the
person's click and confirm.

Which data products (find_products), in this order, at most MAX_PRODUCTS:
- the Krusgraph items the person can open (the Fabric workload's Model, product_life.MODEL_TYPES), in at most
  MAX_WORKSPACES of the workspaces they can see: each Model's own definition (getDefinition) gives outputs.json (what it
  built: product_life.active), source.json (the source, the schema, the build's target) and review.json (the plan the
  items were built from). The same parts the Model editor's Data product view and verify read. A Model that has built
  nothing, or whose parts cannot be read, is not a data product here.
- the items this session built through AP2's Create (guided_build.BUILDS: the dry run's inputs and review file, and
  the ids Fabric answered), unless a Model already lists them.

The report's sources, each said with the number it gave ("from verify_build", "from the last pipeline run"):
- pipeline   run_results.answer (lineage's run reader: Fabric's job list for the pipeline and its notebooks): the latest
             run's status, when, how long, the failed step with Fabric's own message and the catalog's heuristic.
- health     workload_api.run_health (the health table the pipeline's check notebook writes, read through the SQL
             analytics endpoint): the latest run's word and the failed checks by name.
- verify     workload_api.run_verify (verify_build: definitions against their dry run, figures against the rows, the
             model's refresh state and the pipeline's runs; W4/W5: the build in another workspace than the source's).
- drift      server._review_file with the plan's review as `previous`: review.build's since_previous, which is
             drift.snapshot_diff of the plan's snapshot and the source now (tables, columns, types, keys, links), the
             same comparison the drift monitor makes. With the health table's key and reference checks it says which
             links no longer hold.

The actions (PROPOSE: the first rules that hold, at most MAX_ACTIONS), each a thing the engine already does:
- run_pipeline   "Run the pipeline once": workload_api.run_item (Run On Demand, one run), only while the operator's
                 opt-in switch for pipeline runs is on (access.pipeline_execute_on) and the sign-in carries the
                 permission (workload_api.run_permission); otherwise run_manual says the step in Fabric.
- update_build   "Update the build in place": AP2's own path, re-planned on this product's review (its decisions carry
                 over), the dry run first, then the confirm dialog and Create/Update by name (guided_build.basis).
- recheck_links  "Re-check the links": the plan's keys and links counted against the rows again (evidence.validate
                 through _review_file), compared with what the plan recorded. Reads only.
- refresh_model  "Refresh the model once": the Fabric workload's refresh of the semantic model this product built
                 (workload_api.run_refresh_only), one background operation.
LC1 (care_code.py): the pipeline's code issues by rules CC1 to CC9 over what the pipeline and drift sections read (a
column or table gone, renamed or retyped, a table or column not found, an import error, the drift step's stop, a capacity
limit), as a "Pipeline code" card; a run that failed on the code puts update_build first, and its dry run shows each
notebook's change against Fabric now. note_written keeps, for this session, when such an update's Create was confirmed,
so the next report says whether a run since then held.
A writing action (run_pipeline, refresh_model) is AP2's discipline: a preview first that writes nothing and gives a
token (a digest of what it showed: the product, the action, the item's id and name as Fabric lists it now; kept in
this process for this session only, used once, CARE_TTL seconds fresh); the confirm dialog names the item; the token
and the name are sent back, the preview is made again and must give the same token, else nothing is written.
"""
from __future__ import annotations

import hashlib
import json
import secrets
import threading
import time

from .guided_app import MAX_SESSIONS, Store, log

CARE_TTL = 900                    # seconds a preview's token stays fresh
MAX_WORKSPACES = 30               # workspaces looked through for Krusgraph items
MAX_MODELS = 12                   # Model definitions read
MAX_PRODUCTS = 6                  # data products reported
MAX_ACTIONS = 3
LINE_MAX = 300                    # characters of one line of Fabric's own text
VERIFY_LINE_MAX = 600             # characters of one verify_build line in the report (the page lets a long one wrap)
VERIFY_LINES = 12                 # lines of the verify section
CARE_SECONDS = 40.0               # AP3b: one time budget per report, its four sections read at once (budget.py)
GRACE = 2.0                       # seconds past the budget the report waits for a section before saying "not in time"
CARE_THREADS = "care-"          # the name of a section's thread, which may outlive the report (tests/conftest.py joins them)
SOURCE = {"pipeline": "from the last pipeline run", "health": "from the health check's latest run",
          "verify": "from verify_build", "drift": "from the source now, compared with the plan",
          "recheck": "counted against the rows now"}
TITLE = {"pipeline": "Pipeline runs", "health": "Health check", "verify": "What was built, read back",
         "drift": "The source since the plan"}
WRITES = ("run_pipeline", "refresh_model")
LABEL = {"run_pipeline": "Run the pipeline once", "run_manual": "How to run the pipeline", "update_build": "Update the build in place",
         "recheck_links": "Re-check the links", "refresh_model": "Refresh the model once"}
CHECKED_BY = "Checked by rules, not by AI"
STALE = "Something changed since this preview, so nothing was done."
NOTHING_DONE = "Nothing was changed in Fabric: the report only reads."
LINK_CHECKS = ("key", "orphans")

CARES = Store(MAX_SESSIONS)       # per session digest: {"products": {id: product}, "previews": {token: {...}}}
_LOCK = threading.Lock()


def _state(sid: str) -> dict:
    with _LOCK:
        st = CARES.get(sid)
        if st is None:
            st = {"products": {}, "previews": {}}
            CARES.put(sid, st, time.time() + 2 * 3600)
        return st


def _guid(v) -> bool:
    from .workload_api import _GUID
    return isinstance(v, str) and bool(_GUID.match(v))


def _cut(text, n: int = LINE_MAX) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= n else text[: n - 1] + "…"


def _plural(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


# ------------------------------------------------------------------ finding the data products -----------------------

def _json_part(parts: dict, name: str) -> dict:
    try:
        got = json.loads(parts.get(name) or "{}")
    except ValueError:
        return {}
    return got if isinstance(got, dict) else {}


def _names_of(outputs: dict) -> dict:
    """{kind: name} of the outputs a Model chose (outputs.json's outputs: [{type, name, enabled}])."""
    from .guided_build import OUTPUTS
    kinds = dict(OUTPUTS)
    return {str(o["type"]): str(o["name"]) for o in outputs.get("outputs") or []
            if isinstance(o, dict) and o.get("type") in kinds and isinstance(o.get("name"), str) and o["name"].strip()}


def model_product(ws: dict, item: dict, parts: dict) -> dict | None:
    """One data product from a Krusgraph item's definition parts, or None when it has built nothing or lacks its plan."""
    from . import product_life as life
    outputs, source, review = _json_part(parts, "outputs.json"), _json_part(parts, "source.json"), _json_part(parts, "review.json")
    created = [c for c in life.active(outputs) if _guid(c.get("id")) and _guid(c.get("workspace"))]
    if not created or not review.get("snapshot") or not source.get("displayName") or not source.get("schema"):
        return None
    src_ws = str(source.get("workspaceId") or ws["id"]).lower()
    target = None
    t = source.get("target") if isinstance(source.get("target"), dict) else {}
    build_ws = str(t.get("workspaceId") or next((c["workspace"] for c in created if c["workspace"].lower() != src_ws), "")).lower()
    if build_ws and build_ws != src_ws and _guid(build_ws):
        target = {"workspace_id": build_ws, **({"lakehouse": str(t["displayName"])} if t.get("displayName") else {})}
    product = outputs.get("product") if isinstance(outputs.get("product"), dict) else {}
    return {"origin": "model", "name": str(product.get("name") or item.get("displayName") or source["displayName"])[:80],
            "model": {"workspace_id": ws["id"], "item_id": item["id"], "name": str(item.get("displayName") or "")},
            "c": {"workspace": src_ws, "source": str(source["displayName"]), "schema": str(source["schema"])},
            "review": review, "created": created, "target": target, "names": _names_of(outputs),
            "health": {"workspace": str(t.get("workspaceId") or src_ws) if t.get("itemId") else src_ws,
                       "source": str(t.get("itemId") or source.get("itemId") or source["displayName"])}}


def session_product(st: dict) -> dict | None:
    """The data product this session built through AP2's Create (guided_build.BUILDS), or None."""
    from .guided_build import outputs
    run = (st or {}).get("run") or {}
    created = [c for c in (st or {}).get("created") or [] if isinstance(c, dict) and _guid(c.get("id"))]
    if not created or not run.get("c") or not isinstance(run.get("rv"), dict):
        return None
    c = dict(run["c"])
    target = run.get("target")
    attached = next((x.get("attached") for x in reversed(created) if x.get("attached")), None)
    lakehouse = (target or {}).get("lakehouse") or attached or c["source"]
    return {"origin": "session", "name": f"{c['source']} · {c['schema']}", "model": None, "c": c, "review": run["rv"],
            "created": created, "target": dict(target) if target else None,
            "names": {o["kind"]: o["name"] for o in outputs(c["source"], c["schema"])},
            "health": {"workspace": (target or {}).get("workspace_id") or c["workspace"], "source": lakehouse}}


def find_products(tokens, sid: str) -> list[dict]:
    """The data products this person built: Krusgraph items in the workspaces they can see (outputs.json), then
    this session's own builds. Each is kept for this session under a random id; the page gets the id and the words."""
    from . import guided_build, product_life as life, server
    found: list[dict] = []
    skipped = 0
    with server.workload_tokens(tokens):
        headers = server._headers(None)
        try:
            spaces = [w for w in server._workspaces(headers) if _guid(str(w.get("id") or ""))][:MAX_WORKSPACES]
        except Exception:                                       # noqa: BLE001 — no list, no Models; the session's own still count
            spaces = []
        read = 0
        for w in spaces:
            if read >= MAX_MODELS or len(found) >= MAX_PRODUCTS:
                break
            try:
                items = server._workspace_items(str(w["id"]), headers)
            except Exception:                                   # noqa: BLE001 — a workspace that cannot be listed has none here
                continue
            for it in items:
                if not life.MODEL_TYPES.match(str(it.get("type") or "")) or not _guid(str(it.get("id") or "")):
                    continue
                if read >= MAX_MODELS or len(found) >= MAX_PRODUCTS:
                    break
                read += 1
                try:
                    parts = server._item_definition_parts(str(w["id"]), "items", it["id"], headers)
                    p = model_product({"id": str(w["id"]).lower(), "name": str(w.get("name") or "")}, it, parts)
                except Exception:                               # noqa: BLE001 — a Model not read is said, not guessed
                    skipped += 1
                    continue
                if p:
                    p["where"] = str(w.get("name") or w.get("displayName") or "")
                    found.append(p)
    mine = session_product(guided_build.BUILDS.get(sid) or {})
    listed = {c["id"].lower() for p in found for c in p["created"]}
    if mine and len(found) < MAX_PRODUCTS and not {c["id"].lower() for c in mine["created"]} & listed:
        mine["where"] = ""
        found.append(mine)
    st = _state(sid)
    st["products"] = {}
    out = []
    for p in found:
        pid = "p-" + secrets.token_urlsafe(9)
        p["id"] = pid
        st["products"][pid] = p
        out.append(summary_of(p))
    log("care_products", found=len(out), models_not_read=skipped)
    return out


def summary_of(p: dict) -> dict:
    built = sorted({str(c.get("name")) for c in p["created"] if c.get("name")}, key=str.lower)
    return {"id": p["id"], "name": p["name"], "origin": p["origin"], "built": built[:20],
            "from": (f"the Krusgraph item {p['model']['name']}" + (f" in {p['where']}" if p.get("where") else "")
                     if p["model"] else "what you built here in this session"),
            "source": f"{p['c']['source']} · {p['c']['schema']}"}


def product(sid: str, pid) -> dict | None:
    if not isinstance(pid, str) or len(pid) > 40:
        return None
    return _state(sid)["products"].get(pid)


def basis(sid: str, pid) -> dict | None:
    """What AP2's dry run builds on for "Update the build in place": this product's review (its decisions carry over to
    the new plan), the items it built (so they are updated in place, never someone else's) and their names."""
    p = product(sid, pid)
    if p is None:
        return None
    return {"key": p["id"], "previous": p["review"], "created": list(p["created"]), "names": dict(p["names"]),
            # AP3b: what the report's verify found, so the dry run updates exactly those items and says the rest is unchanged
            **({"update": list(p["update"])} if p.get("update") is not None else {}),
            "verdicts": dict(p.get("verdicts") or {}),
            # LC1: the code issues the report found, for the dry run's words and the record after Create
            **({"code": [dict(i) for i in p["code"]], "code_rules": sorted({i["rule"] for i in p["code"] if i["fix"] == "update"}),
                "care_key": _care_key(p)} if p.get("code") else {}),
            # LC2: what the update brings in although the person rejected it (it rebuilds from the source now)
            **({"rejected": [f"{i['rule']} on {i['object']}" for i in p["rejected"]]} if p.get("rejected") else {})}


# ------------------------------------------------------------------ the four sources --------------------------------

def _latest(p: dict, typ: str, output: str | None = None) -> dict | None:
    hits = [c for c in p["created"] if c.get("type") == typ and (output is None or c.get("output") in (output, None, ""))]
    return hits[-1] if hits else None


def _when(t) -> str:
    t = str(t or "")
    return (t[:16].replace("T", " ") + " UTC") if len(t) >= 16 else t


def _section(key: str, state: str, lines: list[str], **more) -> dict:
    return {"key": key, "title": TITLE[key], "source": SOURCE[key], "state": state, "lines": [x for x in lines if x], **more}


def _not_read(key: str, exc: BaseException) -> dict:
    from .errors import explain
    got = explain(exc, TITLE[key].lower())
    return _section(key, "unknown", [f"Not read: {_cut(got.get('error') or type(exc).__name__, 200)}"]), {}


def pipeline_section(p: dict) -> tuple[dict, dict]:
    """The latest runs of the pipeline this product built (run_results.answer: Fabric's job list). Reads only."""
    from . import pipeline_jobs, run_results as rr, server
    pipe = _latest(p, "DataPipeline", "pipeline")
    if pipe is None:
        return _section("pipeline", "none", ["This data product has no pipeline, so there are no runs to read."]), {"pipeline": None}
    ws = pipe.get("workspace") or (p.get("target") or {}).get("workspace_id") or p["c"]["workspace"]
    headers = server._headers(None)
    got = rr.answer(ws, pipe["id"], server._workspace_items(ws, headers), lambda w, i: server._job_instances(w, i, headers),
                    lambda w, route, i: server._item_definition_parts(w, route, i, headers), True)
    sig = {"pipeline": {"id": pipe["id"], "name": pipe["name"], "workspace": ws}}
    if got.get("kind") == "not_found":                          # AP3b: said by the name recorded at Create, not its id
        return (_section("pipeline", "unknown", [f"Not read: {pipe['name']}, the pipeline recorded at Create, is not in its "
                                                 "workspace's item list any more (deleted, or moved to another workspace)."]),
                {**sig, "pipeline_state": "unknown"})
    if got.get("error"):
        return _section("pipeline", "unknown", [f"Not read: {_cut(got['error'], 200)}"]), {**sig, "pipeline_state": "unknown"}
    runs = got.get("runs") or []
    link = pipeline_jobs.run_link(ws, pipe["id"], pipe["name"], (runs[0].get("id") if runs else None))
    if not runs:
        return (_section("pipeline", "bad", [f"{pipe['name']} has never run: the silver tables and the gold views it writes "
                                             "are not there yet."], link=link["pipeline"]),
                {**sig, "pipeline_state": "never"})
    last = runs[0]
    status = str(last.get("status") or "")
    secs = pipeline_jobs._seconds(last.get("startTimeUtc"), last.get("endTimeUtc"))
    took = pipeline_jobs.duration_words(secs)
    words = {"Completed": "succeeded", "Failed": "failed", "Cancelled": "was cancelled", "InProgress": "is running",
             "NotStarted": "is queued", "Deduped": "was skipped by Fabric (a run was already going)"}.get(status, status or "unknown")
    lines = [f"Latest run of {pipe['name']}: {words}" + (f", started {_when(last.get('startTimeUtc'))}" if last.get("startTimeUtc") else "")
             + (f", took {took}" if took and status in ("Completed", "Failed", "Cancelled") else "") + "."]
    failed_steps = [a for a in last.get("activities") or [] if a.get("status") == "Failed"]
    for a in failed_steps[:2]:
        msg = ((a.get("failure") or {}).get("message")) or ""
        lines.append(f"Failed step: {a.get('activity')}" + (f": {_cut(msg, 200)}" if msg else "") + ".")
    if status == "Failed" and not failed_steps and (last.get("failure") or {}).get("message"):
        lines.append(f"Fabric says: {_cut(last['failure']['message'], 200)}")
    diags = [a.get("diagnosis") for a in failed_steps] + [last.get("diagnosis")]   # the failed step's own error first
    diag = next((d for d in diags if d and d.get("category") not in (None, "unknown")), None)
    if diag and diag.get("next_step"):
        lines.append(f"What usually helps (a heuristic from Krusgraph's catalog of Fabric errors): {_cut(diag['next_step'], 240)}")
    bad = sum(1 for r in runs if r.get("status") in ("Failed", "Cancelled"))
    lines.append(f"Failures: {bad} of the last {_plural(len(runs), 'run')} in Fabric's run history.")
    state = {"Completed": "ok", "Failed": "bad", "Cancelled": "bad"}.get(status, "warn")
    run_state = {"Completed": "ok", "Failed": "failed", "Cancelled": "failed", "InProgress": "running", "NotStarted": "running"}.get(status, "unknown")
    from .care_code import failed_steps
    return (_section("pipeline", state, lines, link=link.get("run") or link["pipeline"],
                     facts={"status": status, "seconds": secs, "failures": bad, "runs": len(runs)}),
            {**sig, "pipeline_state": run_state, "last_run": _when(last.get("startTimeUtc"))[:10] if last.get("startTimeUtc") else "",
             # LC1: what the code care reads: the failed steps with Fabric's own text, and the latest run's start and end
             "failed": failed_steps(last), "last_run_raw": {"status": status, "startTimeUtc": last.get("startTimeUtc")},
             # LC2: the runs in Fabric's history, for whether a fix the Lifecycle record names held
             "runs_raw": [{"status": r.get("status"), "startTimeUtc": r.get("startTimeUtc")} for r in runs[:30]]})


def health_section(p: dict) -> tuple[dict, dict]:
    """The latest health run of this product's plan (workload_api.run_health: the health table, read as the person)."""
    from . import workload_api as W
    if p["model"]:
        req = W.health_request({"workspace": p["model"]["workspace_id"], "item_id": p["model"]["item_id"], "product": p["name"],
                                **({"plan_id": p["review"]["plan_id"]} if p["review"].get("plan_id") else {})})
    else:
        if not p["review"].get("plan_id"):
            return _section("health", "none", ["No plan id is recorded for this build, so its health rows cannot be found."]), {}
        req = W.health_request({"workspace": p["health"]["workspace"], "source": p["health"]["source"],
                                "source_name": p["health"]["source"], "products": [{"name": p["name"][:200], "plan_id": p["review"]["plan_id"]}]})
    out = W.run_health(req)
    out = out if "word" in out else W._with_word(out)
    word = out.get("word")
    findings = ((out.get("products") or [{}])[0].get("findings")) or []
    fails = [f for f in findings if f.get("status") == "fail"]
    links = [f for f in fails if f.get("check") in LINK_CHECKS]
    drift = [f for f in findings if f.get("check") == "drift" and f.get("status") in ("fail", "warn")]
    head = {"green": "green", "amber": "amber", "red": "red"}.get(str(word), "")
    if not head:
        return (_section("health", "none", ["The pipeline has not written a health row for this plan yet: the check runs as "
                                            "the pipeline's last step."]),
                {"health": "none", "health_table_name": out.get("table") or "krusgraph.health",
                 # AP3b: run_health's documented answer says a missing table in its note (n200), not as a field
                 "health_table": False if "does not exist yet" in str(out.get("note") or "") else None})
    lines = [f"Latest health check: {head}, {out.get('words') or ''}"
             + (f" (run of {_when(out['checked_at'])})" if out.get("checked_at") else "") + "."]
    if links:
        lines.append(f"{_plural(len(links), 'key or link check')} failed: "
                     + ", ".join(sorted({str(f.get('object') or f.get('check')) for f in links})[:4]) + ".")
    return (_section("health", {"green": "ok", "amber": "warn", "red": "bad"}[head], lines,
                     facts={"word": head, "failed": len(fails), "link_checks_failed": len(links)}),
            {"health": head, "links_failing": len(links), "health_drift": len(drift),
             # FIX1 (care_fix.py): the findings by name and count, for the guided fixes of three issue classes
             "health_findings": [{k: f.get(k) for k in ("check", "object", "rule", "status", "count", "baseline")} for f in findings]})


# output kind a verify line's item belongs to (guided_build.OUTPUTS / workload_api.KINDS)
OUTPUT_OF = {"semantic_model": "semantic_model", "report": "report", "pipeline": "pipeline", "api": "graphql",
             "ontology": "ontology", "app": "rayfin_app"}
NOTEBOOK_OUTPUT = {"silver_notebook", "gold_views"}
NOT_UPDATED_REPORT = "a report is never updated in place; make a new one with another name."
NOT_UPDATED_HERE = ("Update the build in place here does not rebuild this kind of item; update it from the Krusgraph item "
                    "that built it.")


def verdicts(p: dict, lines: list) -> dict:
    """AP3b: one rule, shared by the report's proposal and the update's dry run: per output of this product, whether
    verify_build found what it built different from the dry run ("differs": a definition difference or a figure that
    differs), the same ("same") or could not tell ("not_checked"); with the items' names and whether an earlier version
    of Krusgraph built them. A notebook a pipeline writes belongs to the pipeline: its Create writes its notebooks."""
    by_name = {str(c.get("name") or "").lower(): c for c in p["created"]}
    has_pipeline = any(c.get("type") == "DataPipeline" for c in p["created"])
    out: dict = {}
    names: dict = {}
    for x in lines or []:
        if not isinstance(x, dict):
            continue
        name = str(x.get("item") or "")
        if x.get("kind") == "notebook":
            made = by_name.get(name.lower()) or {}
            kind = "pipeline" if has_pipeline else (made.get("output") if made.get("output") in NOTEBOOK_OUTPUT else "pipeline")
        else:
            kind = OUTPUT_OF.get(str(x.get("kind")), str(x.get("kind")))
        diffs = x.get("differences") or []
        differs = bool(diffs) or any(isinstance(f, dict) and f.get("state") == "differs" for f in x.get("figures") or [])
        same = not differs and "checked" in x
        state = "differs" if differs else ("same" if same else "not_checked")
        names[name.lower()] = state
        v = out.setdefault(kind, {"state": state, "items": [], "differs": [], "earlier": False})
        v["items"].append(name)
        if differs:
            v["differs"].append(name)
            v["earlier"] = v["earlier"] or any(d.get("earlier_version") for d in diffs if isinstance(d, dict))
        v["state"] = "differs" if v["differs"] else ("not_checked" if "not_checked" in (v["state"], state) else "same")
    return {"outputs": out, "items": names}


def updatable(kinds) -> list[str]:
    """The outputs /app's update can write: guided_build's outputs that the tool updates in place, in build order."""
    from . import workload_api as W
    from .guided_build import OUTPUTS
    return [k for k, _ in OUTPUTS if k in set(kinds) and W.KINDS[k]["updates"]]


def _built_on(p: dict) -> dict:
    from .guided_build import built_on
    return built_on(p)


def verify_section(p: dict) -> tuple[dict, dict]:
    """verify_build's rules on what this product built (workload_api.run_verify). Reads only."""
    from . import workload_api as W
    from .guided_build import built_on, verify_lines
    req = W.verify_request({"workspace": p["c"]["workspace"], "source": p["c"]["source"], "source_name": p["c"]["source"],
                            "schema": p["c"]["schema"], "review": built_on(p), "created": p["created"]})
    out = W.run_verify(req)
    from .guided_studio import remember_product
    remember_product(p, "studio_verify", out)               # VL4b: only while KRUSGRAPH_STUDIO_VIEW is on
    if out.get("error"):
        return _section("verify", "unknown", [f"Not read: {_cut(out['error'], 200)}"]), {}
    c = out.get("counts") or {}
    n, ok, differs, unchecked = (int(c.get(k) or 0) for k in ("items", "verified", "differs", "not_checked"))
    lines = [f"{_plural(n, 'item')} read back: {ok} as the dry run, {differs} {'differs' if differs == 1 else 'differ'}, "
             f"{unchecked} not checked."]
    rows = verify_lines(out)
    for x in rows:
        if x["state"] in ("differs", "not checked"):
            lines.append(_cut(x["said"], VERIFY_LINE_MAX))
    fixes = {str(f.get("action")) for f in out.get("fixes") or [] if isinstance(f, dict)}
    state = "bad" if differs else ("warn" if unchecked else "ok")
    v = verdicts(p, out.get("lines"))
    # what an update in place can mend: a definition or a figure that differs from the dry run (a model never refreshed
    # or a pipeline never run differs too, but its fix is the refresh or the run, below)
    found = [k for k, x in v["outputs"].items() if x["state"] == "differs"]
    kept = [k for k in found if k not in updatable(found)]
    for k in kept:                                              # differs, and /app's update does not write it: said
        names = ", ".join(v["outputs"][k]["differs"])
        lines.append(f"{names}: " + (NOT_UPDATED_REPORT if k == "report" else NOT_UPDATED_HERE))
    model_line = next((x for x in out.get("lines") or [] if isinstance(x, dict) and x.get("kind") == "semantic_model"), {})
    refresh = (model_line.get("state_check") or {}).get("state")
    return (_section("verify", state, lines[:VERIFY_LINES], title_note=CHECKED_BY,
                     facts={"items": n, "verified": ok, "differs": differs, "not_checked": unchecked, "model_refresh": refresh}),
            {"verify_differs": sum(len(v["outputs"][k]["differs"]) for k in found), "verdicts": v,
             "update": updatable(found), "needs_refresh": "refresh_model" in fixes, "needs_run": "run_pipeline" in fixes,
             "model": bool(model_line), "model_name": model_line.get("item") or ""})


DRIFT_WORDS = (("tables_added", "New table{s} in the source: {x}."), ("tables_removed", "Gone from the source: {x}."),
               ("columns_added", "New column{s}: {x}."), ("columns_removed", "Column{s} gone: {x}."),
               ("types_changed", "Type{s} changed: {x}."), ("keys_changed", "Key{s} changed: {x}."),
               ("relationships_added", "New link{s} the rules propose: {x}."), ("relationships_removed", "Link{s} the rules no longer find: {x}."))


def _drift_name(kind: str, x) -> str:
    if isinstance(x, str):
        return x
    if kind.startswith("columns"):
        return f"{x.get('table')}.{x.get('column')}"
    if kind == "types_changed":
        return f"{x.get('table')}.{x.get('column')} ({x.get('from')} → {x.get('to')})"
    if kind == "keys_changed":
        return f"{x.get('table')} ({'+'.join(x.get('from') or []) or 'none'} → {'+'.join(x.get('to') or []) or 'none'})"
    return f"{x.get('source')}.{'+'.join(x.get('columns') or [])} → {x.get('target')}"


def drift_section(p: dict, health_sig: dict | None = None) -> tuple[dict, dict]:
    """What changed in the source since the plan: review.build's since_previous (drift.snapshot_diff of the plan's
    snapshot and the source now). Reads names and types only; counts nothing. AP3b: read at the same time as the health
    check, so the links it found failing are added once both are read (links_into_drift); `health_sig` is for a caller
    that has it already."""
    from . import server
    c = p["c"]
    now = server._review_file(c["workspace"], c["source"], c["schema"], None, None, None, p["review"], False, None, 60, None)
    since = now.get("since_previous") or {}
    ch = since.get("changes") or {}
    from .guided_studio import remember_product
    remember_product(p, "studio_drift", ch)                 # VL4b: only while KRUSGRAPH_STUDIO_VIEW is on
    lines = []
    for kind, words in DRIFT_WORDS:
        xs = ch.get(kind) or []
        if xs:
            names = [_drift_name(kind, x) for x in xs]
            shown = ", ".join(names[:5]) + (f" and {len(names) - 5} more" if len(names) > 5 else "")
            lines.append(words.replace("{s}", "" if len(xs) == 1 else "s").replace("{x}", shown))
    gone = since.get("decisions_no_longer_in_plan") or []
    if gone:
        lines.append(f"{_plural(len(gone), 'decision')} you made {'is' if len(gone) == 1 else 'are'} about something no longer in the plan.")
    changed = bool(ch.get("changed"))
    breaking = bool(ch.get("tables_removed") or ch.get("columns_removed"))
    links_changed = bool(ch.get("keys_changed") or ch.get("relationships_added") or ch.get("relationships_removed"))
    if not changed and not gone:
        lines.insert(0, "The source still matches the plan: the same tables, columns, types, keys and links.")
    plan_now = now.get("plan_id")
    state = "bad" if breaking else ("warn" if changed or gone else "ok")
    sec = _section("drift", state, lines[:8], facts={"changed": changed, "breaking": breaking, "plan_was": p["review"].get("plan_id"),
                                                     "plan_now": plan_now})
    if health_sig:
        links_into_drift(sec, health_sig)
    lists = ("tables_added", "tables_removed", "columns_added", "columns_removed", "types_changed")
    return sec, {"drift": changed, "drift_breaking": breaking, "links_changed": links_changed,
                 "changes": {k: list(ch.get(k) or []) for k in lists}}           # LC1: for the code care's rules


def links_into_drift(sec: dict, health_sig: dict) -> None:
    """The key and link checks the health check's latest run found failing, said in the source section too."""
    links_failing = int((health_sig or {}).get("links_failing") or 0)
    if not links_failing or sec.get("key") != "drift" or sec.get("state") == "unknown":
        return
    sec["lines"].append(f"{_plural(links_failing, 'key or link check')} no longer {'holds' if links_failing == 1 else 'hold'} "
                        "against the rows (from the health check's latest run).")
    if sec["state"] == "ok":
        sec["state"] = "warn"


def health_why(sec: dict, sig: dict) -> None:
    """AP3b: why a product has no health row, in plain words, from what the other parts read (the founder's live run of
    25 November 2026: a pipeline that succeeded on 9 November and "Nothing yet"). Health rows are matched to the
    product by its plan id, exactly (health.read_sql): the pipeline's check writes the plan it was built from. That
    match is right; what was missing is the reason. Krusgraph's check notebooks write health rows since 11 November
    2026 (n200); a pipeline built before has no health step."""
    if sec.get("key") != "health" or sig.get("health") != "none":
        return
    run = sig.get("last_run") or ""
    ps = sig.get("pipeline_state")
    earlier = bool((((sig.get("verdicts") or {}).get("outputs") or {}).get("pipeline") or {}).get("earlier"))
    if not sig.get("pipeline"):
        return
    if ps == "never":
        line = "The pipeline has not run yet, so it has written no health row: the check runs as the pipeline's last step."
    elif ps in ("ok", "failed") and earlier:
        line = (f"The last run ({run or 'date not given'}) was of a pipeline built by an earlier version of Krusgraph, before "
                "its check wrote health rows; Update the build in place adds the health step.")
    elif ps in ("ok", "failed") and sig.get("health_table") is False:
        line = (f"The last run ({run or 'date not given'}) wrote no health table ({sig.get('health_table_name') or 'krusgraph.health'}): "
                "its check notebook was built before the check wrote health rows (Krusgraph's checks write them since "
                "11 November 2026). Update the build in place adds the health step.")
    elif ps in ("ok", "failed"):
        line = (f"The health table has no row for this plan: the last run ({run or 'date not given'}) was of a pipeline built "
                "from another plan, or before the check wrote health rows. Update the build in place builds it from this plan.")
    else:
        return
    sec["lines"] = [line]


# ------------------------------------------------------------------ the rules that propose -------------------------

def can_run() -> tuple[bool, str]:
    """Run the pipeline from here only with the operator's opt-in switch on and the sign-in's permission (or unknown)."""
    from . import access, workload_api as W
    if not access.pipeline_execute_on():
        return False, ("Krusgraph starts pipeline runs only when the operator has turned on the opt-in permission "
                       f"{W.EXECUTE_SCOPE}; it is off here.")
    refused = W.run_permission(W.token_scopes(), "DataPipeline")
    return (False, refused["error"]) if refused else (True, "")


CAPACITY_RUN = (" Fabric says the capacity was paused or busy, which no change to the code mends: resume the capacity or "
                "wait for its load to fall, then run it once.")
AFTER_UPDATE_RUN = " Run it after the update: the same code fails the same way."
CODE_DRY = " A dry run comes first, with each notebook's change against Fabric now; nothing is written until you confirm."


def propose(sig: dict, runnable: tuple[bool, str]) -> list[dict]:
    """At most MAX_ACTIONS actions, by fixed rules in this order; each says which source made it. LC1: when the latest
    run failed on the code (care_code: a column or table it reads is gone, an import error, the drift step), the update
    in place comes first and the run after it; on a capacity limit the run's why says that the code needs no change."""
    from . import care_code as CC
    out: list[dict] = []
    pipe = sig.get("pipeline")
    ps = sig.get("pipeline_state")
    code = sig.get("code") or []
    code_first = ps == "failed" and CC.run_broke_on_code(code)
    run_act = None
    if pipe and (ps in ("failed", "never") or sig.get("needs_run")):
        why = ("The latest run failed (from the last pipeline run)." if ps == "failed" else
               "The pipeline has never run (from the last pipeline run)." if ps == "never" else
               "verify_build found no completed run (from verify_build).")
        if code_first:
            why += AFTER_UPDATE_RUN
        elif ps == "failed" and any(i.get("rule") == "CC9" for i in code):
            why += CAPACITY_RUN
        if runnable[0]:
            run_act = {"act": "run_pipeline", "why": why, "item": pipe["name"], "writes": True}
        else:
            run_act = {"act": "run_manual", "why": why + " " + runnable[1], "item": pipe["name"], "writes": False}
        if not code_first:
            out.append(run_act)
    if sig.get("drift") or sig.get("update") or sig.get("code_update"):
        why = (code_why(code) + CODE_DRY if code_first else
               update_why(sig) + (CODE_DRY if CC.needs_update(code) else " A dry run comes first; nothing is written until you confirm."))
        out.append({"act": "update_build", "why": why, "writes": True, "items": update_items(sig),
                    **({"rules": sorted({i["rule"] for i in code if i["fix"] == "update"})} if CC.needs_update(code) else {})})
    if code_first and run_act:
        out.append(run_act)
    if sig.get("links_failing") or sig.get("links_changed"):
        why = (f"{_plural(int(sig['links_failing']), 'key or link check')} failed (from the health check's latest run)."
               if sig.get("links_failing") else "The rules find other keys or links than the plan (from the source now).")
        out.append({"act": "recheck_links", "why": why + " This only counts; it writes nothing.", "writes": False})
    if sig.get("needs_refresh") and ps not in ("failed", "never", "running"):
        out.append({"act": "refresh_model", "why": "The model has no completed refresh (from verify_build).", "writes": True})
    for a in out:
        a["label"] = LABEL[a["act"]]
    return out[:MAX_ACTIONS]


def update_items(sig: dict) -> list[str]:
    """The items "Update the build in place" would write: the ones verify_build found different (AP3b: the same rule
    the dry run then follows); with drift, every item the update rebuilds; LC1: with a code issue, the pipeline too."""
    v = ((sig.get("verdicts") or {}).get("outputs")) or {}
    if sig.get("drift"):
        return [n for k in sig.get("rebuild") or [] for n in (v.get(k) or {}).get("items") or []] or list(sig.get("rebuild_names") or [])
    got = [n for k in sig.get("update") or [] for n in (v.get(k) or {}).get("differs") or []]
    return got + [n for n in sig.get("code_update_names") or [] if n not in got]


def code_why(code: list[dict]) -> str:
    """LC1: why the update comes first: the code issue the latest run failed on, by its rule."""
    first = next(i for i in code if i["fix"] == "update" and i.get("from_run"))
    return f"The latest run failed on the pipeline's code (from the last pipeline run; rule {first['rule']}): {first['what']}"


def update_why(sig: dict) -> str:
    if sig.get("drift"):
        return "The source changed since the plan (from the source now, compared with the plan)."
    v = ((sig.get("verdicts") or {}).get("outputs")) or {}
    names = update_items(sig)
    said = (", ".join(names[:-1]) + " and " + names[-1]) if len(names) > 1 else (names[0] if names else "")
    why = f"{said} {'differs' if len(names) == 1 else 'differ'} from the dry run (from verify_build)"
    if any((v.get(k) or {}).get("earlier") for k in sig.get("update") or []):
        why += ", built by an earlier version of Krusgraph"
    pipe = (sig.get("pipeline") or {}).get("name")
    if "pipeline" in (sig.get("update") or []) and pipe and any(n != pipe for n in (v.get("pipeline") or {}).get("differs") or []):
        why += f"; the update writes them through {pipe}, whose Create writes its notebooks"
    return why + "."


SECTIONS = (("pipeline", pipeline_section), ("health", health_section), ("verify", verify_section), ("drift", drift_section))
PART = {"pipeline": "pipeline runs", "health": "the health check", "verify": "verify_build", "drift": "the source"}


def late(key: str) -> dict:
    """A section that was not read within the report's time budget."""
    return _section(key, "unknown", [f"Not read in time: the report's time budget of {CARE_SECONDS:g} s ran out before "
                                     f"{PART[key]} {'was' if key != 'pipeline' else 'were'} read. Read again reads this data "
                                     "product once more."], again=True)


def read_sections(tokens, p: dict, seconds: float | None = None) -> tuple[list[dict], dict]:
    """AP3b: the four sections read at the same time, each in its own thread with the person's own tokens, under one
    time budget for the report (budget.call: every read inside sees the same deadline). A section not done when the
    budget and GRACE have passed is "Not read in time"; its thread is left to finish on its own and its answer unused."""
    import contextvars
    from . import budget, server
    seconds = CARE_SECONDS if seconds is None else seconds
    results: dict = {}
    progress = p.setdefault("progress", {})
    progress.update(done=[], started=time.time(), parts=[k for k, _ in SECTIONS])
    threads = []
    with budget.call(seconds):
        for key, fn in SECTIONS:
            ctx = contextvars.copy_context()

            def work(key=key, fn=fn):
                with server.workload_tokens(tokens):
                    try:
                        got = fn(p)
                    except Exception as exc:                    # noqa: BLE001 — one source not read never hides the others
                        got = _not_read(key, exc)
                with _LOCK:
                    results[key] = got
                    progress["done"] = [k for k, _ in SECTIONS if k in results]
            th = threading.Thread(target=ctx.run, args=(work,), name=f"{CARE_THREADS}{key}", daemon=True)
            th.start()
            threads.append(th)
        end = time.monotonic() + seconds + GRACE
        for th in threads:
            th.join(max(0.0, end - time.monotonic()))
    sections, sig = [], {}
    with _LOCK:
        got = dict(results)
    for key, _ in SECTIONS:
        sec, s = got.get(key) or (late(key), {})
        sections.append(sec)
        sig.update(s)
    by = {s["key"]: s for s in sections}
    links_into_drift(by["drift"], sig)
    health_why(by["health"], sig)
    return sections, sig


def report(tokens, sid: str, pid) -> dict:
    """The "Since last time" report of one data product: the four sources, then the proposals. Reads only."""
    from . import server
    p = product(sid, pid)
    if p is None:
        return {"error": "That data product is not one found for this sign-in. Open /app again.", "kind": "not_found"}
    sections, sig = read_sections(tokens, p)
    rebuild = updatable({c.get("output") for c in p["created"]})
    sig["rebuild"] = rebuild
    sig["rebuild_names"] = [p["names"][k] for k in rebuild if p["names"].get(k)]
    p["verdicts"] = sig.get("verdicts") or {}
    p["update"] = rebuild if sig.get("drift") else list(sig.get("update") or [])
    code = code_care(sid, p, sig, rebuild, tokens)
    with server.workload_tokens(tokens):
        runnable = can_run() if sig.get("pipeline") else (False, "")
    actions = propose(sig, runnable)
    for a in actions:
        if a["act"] == "update_build":
            a["build"] = update_args(p)
        if a["act"] == "run_manual":
            from . import pipeline_jobs
            a["steps"] = list(pipeline_jobs.MANUAL)[:3]
            a["link"] = pipeline_jobs.run_link(sig["pipeline"]["workspace"], sig["pipeline"]["id"], sig["pipeline"]["name"], None)["pipeline"]
    p["actions"] = {a["act"] for a in actions}
    bad = [s["title"] for s in sections if s["state"] == "bad"]
    say = f"{p['name']}: " + headline(sections, actions)
    log("care_report", sections=len(sections), bad=len(bad), actions=len(actions))
    out = {"product": summary_of(p), "say": say, "sections": sections, "actions": actions, "note": NOTHING_DONE,
           "title": CHECKED_BY, "budget": CARE_SECONDS}
    if code:
        out["code"] = code
    from .care_fix import cards                                 # FIX1: guided fixes for three issue classes (reads nothing)
    fixes = cards(p, sig)
    if fixes:
        out["fixes"] = fixes
    return out


def _care_key(p: dict) -> str:
    c = p["c"]
    return "\u0001".join(str(c.get(k) or "").lower() for k in ("workspace", "source", "schema"))


def code_care(sid: str, p: dict, sig: dict, rebuild: list[str], tokens=None) -> dict | None:
    """LC1: the pipeline's code issues (care_code.diagnose over what the report read), kept on the product for the
    update's dry run, and the "Pipeline code" card. With a code issue the update rebuilds the pipeline (or the
    stand-alone notebooks) even when the source did not drift. Reads nothing more in Fabric.
    LC2 (lifecycle.py): each issue is a proposal with an id and an evidence fingerprint; the Lifecycle record (read as
    the person, from the lakehouse of the health table, else this session's) keeps a proposal the person rejected out
    while its evidence is the same, and its newest approval says whether the fix held in the first run since. Reads the
    record only; writes nothing."""
    from . import care_code as CC, lifecycle as L
    issues = CC.diagnose(sig.get("failed"), sig.get("changes"), ((p["review"].get("snapshot") or {}).get("tables")) or {})
    if tokens is not None:                                      # LC3: one key per product, by its workspace's id
        from . import server
        with server.workload_tokens(tokens):
            L.resolve_workspace(p)
    key = L.key_of(p)
    for i, pr in zip(issues, L.proposals(key, issues)):
        i["proposal"], i["evidence"] = pr["id"], pr["evidence"]
    events: list = []
    if tokens is not None and (issues or sig.get("pipeline")):
        book = L.open_book(tokens, sid, p)
        events = book.events()
        p["book_where"] = book.where
    p["runs_raw"] = list(sig.get("runs_raw") or [])
    rej = L.rejected(events)
    kept = [i for i in issues if rej.get(i["proposal"]) != i["evidence"]]
    p["rejected"] = [i for i in issues if rej.get(i["proposal"]) == i["evidence"]]
    issues = kept
    sig["code"] = issues
    p["code"] = issues
    if p["rejected"] and sig.get("drift") and drift_explained(sig, p["rejected"]):
        # LC2: the source changed only in what the person rejected: the update is not proposed for it again
        sig["drift"], sig["drift_rejected"] = False, True
        p["update"] = list(sig.get("update") or [])
    if CC.needs_update(issues) and not sig.get("drift"):
        kinds = [k for k in rebuild if k == "pipeline"] or [k for k in rebuild if k in ("silver_notebook", "gold_views")]
        sig["code_update"] = kinds
        sig["code_update_names"] = [p["names"][k] for k in kinds if p["names"].get(k)]
        p["update"] = [k for k in rebuild if k in set(p["update"]) | set(kinds)]
    st = _state(sid)
    with _LOCK:
        record = (st.get("written") or {}).get(_care_key(p))
    approval = L.last_approval(events)
    if approval and approval.get("rules"):
        lines = L.held(approval, p["runs_raw"]) if sig.get("pipeline") else []
    else:
        lines = CC.held(record, sig.get("last_run_raw")) if sig.get("pipeline") else []
    card = CC.block(issues, lines)
    if p["rejected"]:
        card = card or {"key": "code", "title": CC.TITLE, "source": CC.SOURCE, "title_note": CC.CHECKED_BY, "state": "ok",
                        "issues": [], "held": [], "after": ""}
        card["rejected"] = [f"{i['rule']} on {i['object']}: rejected by you; kept out until its evidence changes "
                            "(the Lifecycle view has your reason)." for i in p["rejected"]]
    if card is not None:
        card["lifecycle"] = True
    return card


def drift_explained(sig: dict, rejected: list[dict]) -> bool:
    """LC2: every change of the source since the plan is the object of a proposal the person rejected (a column gone,
    new or retyped, a table gone; CC2's two columns of a likely rename). A new table or a changed key or link is not
    one of the code care's proposals, so it still proposes the update."""
    ch = sig.get("changes") or {}
    if ch.get("tables_added") or sig.get("links_changed"):
        return False
    said = {str(i.get("object") or "").lower() for i in rejected}
    for i in rejected:
        r = i.get("renamed") or {}
        if r.get("to"):
            said.add(f"{str(i['object']).rsplit('.', 1)[0]}.{r['to']}".lower())
    want = {f"{x.get('table')}.{x.get('column')}".lower() for k in ("columns_added", "columns_removed", "types_changed")
            for x in ch.get(k) or [] if isinstance(x, dict)} | {str(t).lower() for t in ch.get("tables_removed") or []}
    return bool(want) and want <= said


def note_written(sid: str, basis: dict | None) -> None:
    """LC1: Create of an update in place that mends code issues was confirmed: kept for this session, so the next report
    says whether a run since then succeeded. Never said to have worked before that."""
    if not basis or not basis.get("code_rules") or not basis.get("care_key"):
        return
    from datetime import datetime, timezone
    at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    st = _state(sid)
    with _LOCK:
        st.setdefault("written", {})[basis["care_key"]] = {"at": at, "rules": list(basis["code_rules"])}


def headline(sections: list[dict], actions: list[dict]) -> str:
    """Round RPT1: the report's headline from the sections' own states, so it never says "all is well" above a section
    that is worth a look ("warn") or needs a look ("bad"). "Nothing yet" ("none") and "Not read" ("unknown") are not
    findings and do not count."""
    bad = sum(s["state"] == "bad" for s in sections)
    warn = sum(s["state"] == "warn" for s in sections)
    n = len(sections)
    if bad and warn:
        return f"{bad} of {n} parts {'needs' if bad == 1 else 'need'} a look, {warn} more {'is' if warn == 1 else 'are'} worth a look."
    if bad:
        return f"{bad} of {n} parts {'needs' if bad == 1 else 'need'} a look."
    if warn:
        return f"{warn} of {n} parts {'is' if warn == 1 else 'are'} worth a look."
    return "a few things to look at." if actions else "all is well. Nothing needs you."


def progress(sid: str, pid) -> dict:
    """AP3b: which parts of a report being read are done, for the page's busy line. Reads nothing in Fabric."""
    p = product(sid, pid)
    if p is None:
        return {"error": "That data product is not one found for this sign-in.", "kind": "not_found"}
    pr = p.get("progress") or {}
    return {"parts": [{"key": k, "part": PART[k], "done": k in (pr.get("done") or [])} for k, _ in SECTIONS]}


def update_args(p: dict) -> dict:
    """The AP2 dry run that "Update the build in place" opens: the same inputs, every built item that can be updated."""
    from . import workload_api as W
    from .guided_build import OUTPUTS
    update = list(p.get("update") if p.get("update") is not None else
                  [k for k, _ in OUTPUTS if k in {c.get("output") for c in p["created"]} and W.KINDS[k]["updates"]])
    t = p.get("target")
    return {"workspace": p["c"]["workspace"], "source": p["c"]["source"], "schema": p["c"]["schema"], "update": update,
            "product": p["id"], **({"target": {"workspace": t["workspace_id"], **({"lakehouse": t["lakehouse"]} if t.get("lakehouse") else {})}}
                                   if t else {})}


# ------------------------------------------------------------------ Re-check the links (reads only) -----------------

def recheck(tokens, sid: str, pid) -> dict:
    """The plan's keys and links counted against the rows again, compared with what the plan recorded. Reads only."""
    from . import server
    p = product(sid, pid)
    if p is None:
        return {"error": "That data product is not one found for this sign-in. Open /app again.", "kind": "not_found"}
    c = p["c"]
    with server.workload_tokens(tokens):
        now = server._review_file(c["workspace"], c["source"], c["schema"], None, None, None, p["review"], True, None, 60, None)
    was = {it.get("id"): ((it.get("check") or {}).get("status") or "") for it in p["review"].get("items") or [] if isinstance(it, dict)}
    rows, holds, counted, broke = [], 0, 0, []
    for it in now.get("items") or []:
        if not isinstance(it, dict) or it.get("review") == "rejected":
            continue
        st = str((it.get("check") or {}).get("status") or "")
        if st not in ("passed", "failed"):
            continue
        counted += 1
        holds += st == "passed"
        what = (f"{it.get('table')} key {'+'.join(it.get('columns') or [])}" if it.get("type") == "key" else
                f"{it.get('source')}.{'+'.join(it.get('columns') or [])} → {it.get('target')}")
        res = (it.get("check") or {}).get("result") or {}
        if st == "failed":
            n = res.get("orphans") if it.get("type") != "key" else res.get("duplicates") or res.get("nulls")
            then = (" It held when the plan was made." if was.get(it.get("id")) == "passed" else
                    " You accepted it so (the rows that do not join go to quarantine)." if it.get("review") == "accepted" else
                    " It did not hold when the plan was made either.")
            line = f"{what}: does not hold" + (f" ({_plural(n, 'row')})" if isinstance(n, int) and n else "") + "." + then
            rows.append(line)
            if was.get(it.get("id")) == "passed":
                broke.append(what)
    lines = [f"{holds} of {_plural(counted, 'key and link check')} hold now ({SOURCE['recheck']})."] + rows[:8]
    log("care_recheck", counted=counted, holds=holds, broke=len(broke))
    return {"stage": "recheck", "who": "thinker", "title": CHECKED_BY, "lines": lines, "broke": broke[:20],
            "counts": {"checked": counted, "hold": holds, "no_longer": len(broke)}, "note": NOTHING_DONE}


# ------------------------------------------------------------------ the writing actions: preview, confirm, run ------

def refresh_offer(sid: str) -> dict | None:
    """AP3b: AP2's verify card proposes "Refresh the model once" for what this session created: that build is made a
    data product of this session (session_product) whose one allowed action is refresh_model, so the button goes through
    the same preview, confirm dialog naming the model and single-use token as the report's refresh. Only Power BI's
    refresh is called (workload_api.run_refresh_only); the model's definition is not written. None: no model built."""
    from . import guided_build
    p = session_product(guided_build.BUILDS.get(sid) or {})
    if p is None or _target_item(p, "refresh_model") is None:
        return None
    st = _state(sid)
    with _LOCK:
        old = next((k for k, v in st["products"].items() if v.get("origin") == "session" and v.get("refresh_only")), None)
        pid = old or "p-" + secrets.token_urlsafe(9)
        p.update(id=pid, where="", refresh_only=True, actions={"refresh_model"})
        st["products"][pid] = p
    return {"product": pid, "act": "refresh_model", "label": LABEL["refresh_model"], "item": _target_item(p, "refresh_model")["name"]}


def _target_item(p: dict, act: str) -> dict | None:
    return _latest(p, "SemanticModel", "semantic_model") if act == "refresh_model" else _latest(p, "DataPipeline", "pipeline")


def _token(p: dict, act: str, item: dict, listed: dict) -> str:
    raw = json.dumps([p["id"], act, item["id"], item.get("workspace"), listed.get("displayName"), listed.get("type")], sort_keys=True)
    return "care-" + hashlib.sha256(raw.encode()).hexdigest()[:32]


def _look(tokens, p: dict, act: str) -> tuple[dict | None, dict | None, str]:
    """The item an action writes, as Fabric lists it now (List Items): (item, listed, why not)."""
    from . import server
    item = _target_item(p, act)
    if item is None:
        return None, None, ("This data product has no semantic model." if act == "refresh_model" else "This data product has no pipeline.")
    ws = item.get("workspace") or (p.get("target") or {}).get("workspace_id") or p["c"]["workspace"]
    with server.workload_tokens(tokens):
        items = server._workspace_items(ws, server._headers(None))
    listed = next((i for i in items if str(i.get("id") or "").lower() == item["id"].lower()), None)
    if listed is None:
        return item, None, f"{item['name']} is not in its workspace any more, so nothing can be done to it."
    if (listed.get("displayName") or "") != item.get("name"):
        return item, listed, f"{item['name']} was renamed in Fabric to {listed.get('displayName')}; Krusgraph leaves it as it is."
    return {**item, "workspace": ws}, listed, ""


def preview(tokens, sid: str, pid, act: str) -> dict:
    """What a writing action would do, and its token. Writes nothing."""
    p = product(sid, pid)
    if p is None or act not in WRITES:
        return {"error": "That action is not offered here.", "kind": "bad_request"}
    if act not in p.get("actions", set()):
        return {"error": "That action is not among the ones proposed for this data product now.", "kind": "bad_request",
                "hint": "Read the report again: the proposals come from what it found."}
    if act == "run_pipeline":
        from . import server
        with server.workload_tokens(tokens):
            ok, why = can_run()
        if not ok:
            return {"error": why, "kind": "needs_permission", "hint": "Open the pipeline in Fabric and choose Run there."}
    item, listed, why = _look(tokens, p, act)
    if why:
        return {"error": why, "kind": "not_found", "hint": "Nothing was changed."}
    token = _token(p, act, item, listed)
    _state(sid)["previews"] = {k: v for k, v in _state(sid)["previews"].items() if time.time() - v["at"] <= CARE_TTL}
    _state(sid)["previews"][token] = {"at": time.time(), "pid": p["id"], "act": act, "name": item["name"]}
    words = (f"Refreshes the semantic model {item['name']} once (Direct Lake framing), as you. Nothing else is run or scheduled."
             if act == "refresh_model" else
             f"Starts one run of the pipeline {item['name']} in Fabric, as you: silver, then gold, then the check. No schedule is added.")
    log("care_preview", act=act)
    return {"stage": "care_preview", "who": "builder", "token": token, "act": act, "label": LABEL[act], "item": item["name"],
            "say": words, "note": "This is the preview: nothing is done until you confirm."}


def confirm(tokens, sid: str, token, names, owner: str, gate=None) -> dict:
    """The confirm dialog's yes: the preview's token, fresh and unused, and exactly its item's name; the preview is made
    again and must give the same token. Then the action, once. SEC3: `gate` (/app's billing gate) is called once those
    checks (and, for a run, the permission to run) have passed, just before the action; when it raises, the preview's
    token stays good."""
    from . import operations, server, workload_api as W
    st = _state(sid)
    pv = st["previews"].pop(token, None) if isinstance(token, str) else None
    if not pv or time.time() - pv["at"] > CARE_TTL:
        return {"error": STALE, "kind": "stale", "hint": "Make the preview again: a confirmation works once, for 15 minutes."}
    if not isinstance(names, list) or [str(n) for n in names] != [pv["name"]]:
        return {"error": "The name you confirmed is not the one the preview showed; nothing was done.", "kind": "bad_request",
                "hint": "Confirm the name the preview shows."}
    p = product(sid, pv["pid"])
    if p is None:
        return {"error": STALE, "kind": "stale", "hint": "Open /app again."}
    item, listed, why = _look(tokens, p, pv["act"])
    if why or _token(p, pv["act"], item, listed) != token:
        log("care_refused", reason="stale")
        return {"error": STALE, "kind": "stale", "hint": why or "The item changed in Fabric. Make the preview again."}
    if pv["act"] == "run_pipeline":
        with server.workload_tokens(tokens):
            ok, why = can_run()
            if not ok:
                return {"error": why, "kind": "needs_permission", "hint": "Open the pipeline in Fabric and choose Run there."}
            _pass(gate, lambda: st["previews"].__setitem__(token, pv))
            run = W.run_item(W.run_item_request({"workspace": item["workspace"], "item_id": item["id"], "item_type": "DataPipeline",
                                                 "name": item["name"]}))
        from . import pipeline_jobs
        log("care_run", outcome=run.get("state"))
        return {"stage": "care_done", "act": "run_pipeline", "item": item["name"], "state": run.get("state"),
                "words": run.get("words") or "", "only_when": W.RUN_ONLY_WHEN,
                "link": pipeline_jobs.run_link(item["workspace"], item["id"], item["name"], run.get("run_id")).get("run")
                or pipeline_jobs.run_link(item["workspace"], item["id"], item["name"], None)["pipeline"]}
    _pass(gate, lambda: st["previews"].__setitem__(token, pv))
    c = p["c"]
    with server.workload_tokens(tokens):
        req = W.build_request({"workspace": c["workspace"], "source": c["source"], "source_name": c["source"], "schema": c["schema"],
                               "review": _built_on(p), "outputs": [{"kind": "semantic_model", "name": item["name"]}],
                               "dry_run": False, "only": ["semantic_model"], "refresh_only": True, "created": p["created"]})

    def work():
        with server.workload_tokens(tokens):
            try:
                out = W.run_build_background(req)
            except Exception as exc:                            # noqa: BLE001 — explained, never leaked
                from .errors import explain
                out = explain(exc, "refreshing the model")
        return out, 200
    op = operations.start("app-care", owner, work, tokens=tokens, output="semantic_model", create=pv["pid"])
    log("care_refresh")
    return {"stage": "care_started", "act": "refresh_model", "item": item["name"], "operation_id": op["id"]}


def _pass(gate, undo) -> None:
    """SEC3: /app's billing gate of a write, after the write's own checks; `undo` puts back what the checks used up
    (the confirm token) when the gate refuses, and the refusal goes on to the endpoint."""
    if gate is None:
        return
    try:
        gate()
    except BaseException:
        undo()
        raise


REFRESH_WORDS = {"refreshed": "Refreshed once: the model's tables show the data now.",
                 "not_run": "Not refreshed: {reason}", "failed": "The refresh failed: {reason}",
                 "refreshing": "Started; Power BI was still refreshing it when Krusgraph stopped waiting. Read the report again later."}


def op_state(tokens, op_id, owner: str) -> dict:
    """How a refresh is going; its words once done."""
    from . import operations
    got = operations.state(op_id, owner, tokens) if isinstance(op_id, str) and len(op_id) <= 64 else None
    if got is None:
        return {"error": "No such step for this sign-in.", "kind": "not_found"}
    out = {"status": got.get("status")}
    if got.get("status") == "lost":
        out["words"] = str(got.get("lost") or "The engine stopped working on this step.")
    if got.get("status") == "done":
        ans = got.get("answer") or {}
        if ans.get("error") and not ans.get("outputs"):
            out["words"] = _cut(" ".join(str(ans[k]) for k in ("error", "hint") if ans.get(k)), 600)
        else:
            ref = ((ans.get("outputs") or [{}])[0].get("refresh")) or {}
            st = str(ref.get("status") or "")
            reason = _cut(ref.get("reason") or ref.get("why") or ref.get("words") or st or "no answer", 300)
            out["refresh"] = st
            out["words"] = REFRESH_WORDS.get(st, "The refresh: {reason}").format(reason=reason)
    return out


# ------------------------------------------------------------------ LC2: the Lifecycle view -----------------------
# lifecycle.py keeps the record; these are the view's reads and its three decisions. Approve is "Update the build in
# place" (AP2's dry run, then the Create dialog: guided_build.confirm calls note_approved); Reject and Undo have dialogs
# of their own. Nothing is written before one of those confirms.

UNDO_TTL = CARE_TTL
SEVERITY = {"red": "Breaks the run", "amber": "Worth a look", "info": "Noted"}
KIND_WORDS = {"approve": "Approved the update in place", "reject": "Rejected", "undo": "Undid the update in place",
              "fix": "Applied a guided fix", "fix_undo": "Undid a guided fix"}         # FIX1 (care_fix.py)
NOTHING_UNDONE = "This is the dry run of Undo: nothing is written until you confirm."


def _notebooks_now(ws: str, names) -> dict:
    """{name: {"content", "item_id", "workspace"} or None} of the notebooks of these names in a workspace, as Fabric
    has them now (List Items, then each one's definition). Reads only. Call inside server.workload_tokens."""
    from . import server
    headers = server._headers(None)
    listing = [i for i in server._workspace_items(ws, headers) if i.get("type") == "Notebook"]
    out: dict = {}
    for name in names:
        hit = next((i for i in listing if str(i.get("displayName") or "").lower() == str(name).lower()), None)
        if hit is None:
            out[name] = None
            continue
        text = server._item_definition_parts(ws, "notebooks", hit["id"], headers).get("notebook-content.py") or ""
        out[name] = {"content": text, "item_id": str(hit["id"]), "workspace": ws}
    return out


def note_approved(tokens, sid: str, basis: dict | None, again: dict, sent: dict | None, reason: str, actor: dict | None) -> dict | None:
    """LC2: Create of an update in place for code proposals was confirmed (guided_build.confirm, after its token held):
    the approval, with the person's reason, goes to the Lifecycle record with two versions of each notebook the update
    rewrites: before (read from Fabric now, just before the write) and after (the code the update sends). Returns where
    it was kept, for the confirm's answer. Never stops the Create: a record that cannot be written in the lakehouse is
    kept for this session, and the answer says so."""
    from . import lifecycle as L, server
    if not basis or not basis.get("code_rules"):
        return None
    p = product(sid, basis.get("key"))
    if p is None:
        return None
    props = [x for x in L.proposals(L.key_of(p), basis.get("code") or []) if x.get("fix") == "update"]
    names = sorted((sent or {}).keys())
    ws = (again.get("build_in") or {}).get("workspace_id") or next(
        (str(c.get("workspace")) for c in p["created"] if c.get("type") == "Notebook" and c.get("workspace")), "")
    before: dict = {}
    not_read = ""
    if names and ws:
        try:
            with server.workload_tokens(tokens):
                before = {n: x for n, x in _notebooks_now(ws, names).items() if x}
        except Exception as exc:                                # noqa: BLE001 — said on the record, never hidden
            from .errors import explain
            not_read = str(explain(exc, "reading the notebooks before the update").get("error") or type(exc).__name__)[:200]
    ev = L.entry("approve", actor, props, reason, plan_id=str((basis.get("previous") or {}).get("plan_id") or ""),
                 notebooks=names, result="Create confirmed", **({"not_read": not_read} if not_read else {}))
    vb = L.version("before", ev["id"], before)
    va = L.version("after", ev["id"], {n: {"content": t, "workspace": ws,
                                           "item_id": (before.get(n) or {}).get("item_id", "")} for n, t in (sent or {}).items()})
    ev["versions"] = {"before": vb["id"], "after": va["id"]}
    book = L.open_book(tokens, sid, p)
    book.write(ev, [vb, va])
    log("lifecycle_approve", rules=len(ev["rules"]), notebooks=len(names), stored=book.where.get("stored"))
    return {"stored": book.where.get("stored"), "line": book.where.get("line"), "words": book.where.get("words")}


def _view_rows(p: dict, events: list[dict]) -> list[dict]:
    from . import lifecycle as L
    current = L.proposals(L.key_of(p), (p.get("code") or []) + (p.get("rejected") or []))
    undone = {str(e.get("change")) for e in events if e.get("kind") == "undo"}
    rows = []
    for r in L.states(events, current):
        d = r.get("decided") or {}
        row = {"id": r["id"], "rule": r.get("rule"), "class": r.get("class"), "object": r.get("object"),
               "severity": r.get("severity"), "severity_words": SEVERITY.get(str(r.get("severity")), ""),
               "what": r.get("what"), "state": r["state"], "state_words": L.STATE_WORDS[r["state"]],
               "current": bool(r.get("current")), "evidence": str(r.get("evidence") or "")[:8],
               "policy": L.policy_of(r.get("class")), "can": []}
        for k in ("fabric_says", "fix_words", "person"):
            if r.get(k):
                row[k] = r[k]
        if r.get("came_back"):
            row["note"] = "You rejected it before; its evidence changed since, so it is proposed again."
        elif r.get("was") == "undone":
            row["note"] = "An update for it was undone; the rule still finds it."
        if d:
            row["decided"] = {"at": d.get("at"), "who": (d.get("who") or {}).get("name") or (d.get("who") or {}).get("oid") or "",
                              "reason": d.get("reason") or "", "kind": d.get("kind")}
        if r["state"] == "open":
            row["can"] = ["approve", "reject"] if r.get("fix") == "update" else ["reject"]
        if r["state"] == "approved" and d.get("kind") == "approve" and d["id"] not in undone and (d.get("versions") or {}).get("before"):
            row["can"] = ["undo"]
            row["change"] = d["id"]
        if r["state"] == "approved" and d.get("kind") == "approve":
            row["held"] = L.held(d, p.get("runs_raw") or [])
        rows.append(row)
    return rows


def _log_rows(p: dict, events: list[dict]) -> list[dict]:
    from . import lifecycle as L
    out = []
    for e in reversed(events):
        who = e.get("who") or {}
        row = {"id": e["id"], "at": e.get("at"), "when": _when(e.get("at")), "who": who.get("name") or "",
               "oid": who.get("oid") or "", "kind": e.get("kind"), "what": KIND_WORDS.get(str(e.get("kind")), ""),
               "rules": list(e.get("rules") or []),
               "objects": [f"{x.get('rule')} {x.get('object')}" for x in e.get("proposals") or []][:8],
               "reason": e.get("reason") or "", "notebooks": list(e.get("notebooks") or [])}
        if e.get("kind") == "approve":
            row["held"] = L.held(e, p.get("runs_raw") or [])
            row["held_word"] = L.held_word(row["held"])
        if e.get("fix"):                                        # FIX1: which guided fix, by class, object and option
            fx = e["fix"]
            row["objects"] = [f"{fx.get('class')} {fx.get('object')}: {fx.get('label') or fx.get('option')}"]
        if e.get("kind") == "undo" and e.get("failed"):
            row["failed"] = list(e["failed"])
        if e.get("kept_here"):
            row["kept"] = "this session only"
        out.append(row)
    return out


def lifecycle_view(tokens, sid: str, pid) -> dict:
    """LC2: the Lifecycle view of one data product: its proposals over time (open from the report just read, approved,
    rejected, undone), the versions the record holds, the audit log, and where the record is kept. Reads only."""
    from . import lifecycle as L
    p = product(sid, pid)
    if p is None:
        return {"error": "That data product is not one found for this sign-in. Open /app again.", "kind": "not_found"}
    if "code" not in p:
        return {"error": "Read this data product's report first: the open proposals come from it.", "kind": "bad_request",
                "hint": "Read the report again."}
    book = L.open_book(tokens, sid, p)
    events = book.events()
    rows = _view_rows(p, events)
    out = {"stage": "lifecycle", "who": "thinker", "product": summary_of(p), "title": CHECKED_BY,
           "where": book.where, "proposals": rows, "versions": L.versions_of(events), "log": _log_rows(p, events),
           "counts": {s: sum(r["state"] == s for r in rows) for s in L.STATES},
           "note": "Reading this view changed nothing in Fabric."}
    if any("approve" in r["can"] for r in rows) and "update_build" in (p.get("actions") or set()):
        out["approve"] = update_args(p)
        out["approve_words"] = ("Approve opens the update's dry run: it mends every open proposal whose fix is the update at "
                                "once, since it rebuilds the notebooks from the source now. Create asks for your reason "
                                "and writes only after you confirm.")
    log("lifecycle_view", proposals=len(rows), entries=len(events), stored=book.where.get("stored"))
    return out


def reject(tokens, sid: str, pid, proposal, reason, actor: dict | None, gate=None) -> dict:
    """LC2: the Reject dialog's yes: the person's reason (required) for an open proposal of the report just read goes
    to the Lifecycle record. The same proposal with the same evidence is not proposed again. Writes only that entry."""
    from . import lifecycle as L
    p = product(sid, pid)
    if p is None:
        return {"error": "That data product is not one found for this sign-in. Open /app again.", "kind": "not_found"}
    why = L.clean_reason(reason)
    if not why:
        return {"error": "Say why you reject it: the reason is kept with the decision.", "kind": "bad_request"}
    issue = next((i for i in p.get("code") or [] if i.get("proposal") == proposal), None)
    if issue is None:
        return {"error": "That proposal is not open in the report just read; nothing was recorded.", "kind": "stale",
                "hint": "Read the report again."}
    _pass(gate, lambda: None)                                # SEC3: billing after the checks, before the record
    props = L.proposals(L.key_of(p), [issue])
    book = L.open_book(tokens, sid, p)
    book.write(L.entry("reject", actor, props, why))
    p["code"] = [i for i in p["code"] if i.get("proposal") != proposal]
    p["rejected"] = list(p.get("rejected") or []) + [issue]
    log("lifecycle_reject", rule=issue.get("rule"), stored=book.where.get("stored"))
    view = lifecycle_view(tokens, sid, pid)
    view["done"] = (f"Rejected {issue['rule']} on {issue['object']}, with your reason. Recorded in "
                    f"{book.where.get('line')}. Read the report again to see what it proposes now.")
    return view


def _undo_plan(tokens, sid: str, p: dict, change) -> dict:
    """What Undo of one approval would write: each notebook of its version "before" against the notebook in Fabric now."""
    from . import lifecycle as L, server
    book = L.open_book(tokens, sid, p)
    events = book.events()
    ap = next((e for e in events if e.get("kind") == "approve" and e.get("id") == change), None)
    if ap is None or any(e.get("kind") == "undo" and e.get("change") == change for e in events):
        return {"error": "That approval is not in the record, or it was undone already.", "kind": "stale"}
    vb = book.version((ap.get("versions") or {}).get("before"))
    va = book.version((ap.get("versions") or {}).get("after")) or {}
    if not vb or not vb.get("notebooks"):
        return {"error": "The record has no version before this update, so there is nothing to write back.", "kind": "not_found",
                "hint": ap.get("not_read") or "The notebooks were not read before the update."}
    rows, names, sig = [], [], []
    by_ws: dict = {}
    for name, x in vb["notebooks"].items():
        by_ws.setdefault(str(x.get("workspace") or ""), []).append(name)
    now: dict = {}
    with server.workload_tokens(tokens):
        for ws, ns in by_ws.items():
            now.update(_notebooks_now(ws, ns) if ws else {n: None for n in ns})
    for name, x in sorted(vb["notebooks"].items()):
        cur = now.get(name)
        if cur is None:
            rows.append({"name": name, "state": "gone", "words": f"{name} is not in Fabric any more; Undo does not create it."})
            continue
        d = L.diff(name, cur["content"], x.get("content"), "Fabric now", "the version before the update")
        after = ((va.get("notebooks") or {}).get(name) or {}).get("content")
        if d["state"] != "same" and after is not None and L.code_lines(after) != L.code_lines(cur["content"]):
            d["changed_since"] = (f"{name} was changed in Fabric since the update (by a person or a later update); Undo "
                                  "overwrites that too.")
        if d["state"] == "same":
            d["words"] = f"{name}: already as before the update; Undo leaves it as it is."
        else:
            names.append(name)
            sig.append([name, cur["item_id"], hashlib.sha256(cur["content"].encode()).hexdigest()])
        d["item_id"], d["workspace"] = cur["item_id"], cur["workspace"]
        rows.append(d)
    token = "undo-" + hashlib.sha256(json.dumps([p["id"], change, sig]).encode()).hexdigest()[:32]
    return {"approval": ap, "before": vb, "rows": rows, "names": names, "token": token, "book": book}


def undo_preview(tokens, sid: str, pid, change) -> dict:
    """LC2: Undo's dry run: what writing the version before an approval back to its notebooks would change, and a
    token for the confirm. Writes nothing; never deletes, never creates an item."""
    p = product(sid, pid)
    if p is None:
        return {"error": "That data product is not one found for this sign-in. Open /app again.", "kind": "not_found"}
    plan = _undo_plan(tokens, sid, p, str(change or "")[:40])
    if plan.get("error"):
        return plan
    ap = plan["approval"]
    out = {"stage": "undo_preview", "who": "builder", "change": ap["id"], "notebooks": plan["rows"], "items": plan["names"],
           "rules": ap.get("rules") or [], "approved": _when(ap.get("at")), "note": NOTHING_UNDONE,
           "where": plan["book"].where}
    if plan["names"]:
        st = _state(sid)
        st.setdefault("undos", {})
        st["undos"] = {k: v for k, v in st["undos"].items() if time.time() - v["at"] <= UNDO_TTL}
        st["undos"][plan["token"]] = {"at": time.time(), "pid": p["id"], "change": ap["id"], "names": sorted(plan["names"])}
        out["token"] = plan["token"]
        out["say"] = (f"Undo writes the version from before the update of {out['approved']} back to "
                      f"{len(plan['names'])} notebook{'' if len(plan['names']) == 1 else 's'}, as you. Only the notebooks' "
                      "code; no item is deleted or created, and the plan is not changed.")
    else:
        out["say"] = "Undo has nothing to write: every notebook is as before the update, or not in Fabric any more."
    log("lifecycle_undo_preview", notebooks=len(plan["names"]))
    return out


def undo_confirm(tokens, sid: str, token, names, reason, actor: dict | None, gate=None) -> dict:
    """LC2: the Undo dialog's yes: the preview's token, fresh and unused, and exactly its notebooks' names; the preview
    is made again and must give the same token. Then each notebook's definition is written back (updateDefinition,
    as the person), and the undo goes to the Lifecycle record. Never a delete."""
    from . import lifecycle as L, server
    from .deploy import write_and_wait
    from .notebook import envelope
    st = _state(sid)
    pv = (st.get("undos") or {}).pop(token, None) if isinstance(token, str) else None
    if not pv or time.time() - pv["at"] > UNDO_TTL:
        return {"error": STALE, "kind": "stale", "hint": "Make Undo's dry run again: a confirmation works once, for 15 minutes."}
    if not isinstance(names, list) or sorted(str(n) for n in names) != pv["names"]:
        return {"error": "The names you confirmed are not the ones Undo's dry run showed; nothing was written.",
                "kind": "bad_request", "hint": "Confirm the list the dry run shows."}
    p = product(sid, pv["pid"])
    if p is None:
        return {"error": STALE, "kind": "stale", "hint": "Open /app again."}
    plan = _undo_plan(tokens, sid, p, pv["change"])
    if plan.get("error") or plan["token"] != token:
        log("lifecycle_undo_refused", reason="stale")
        return {"error": STALE, "kind": "stale", "hint": plan.get("error") or "A notebook changed in Fabric. Make Undo's dry run again."}
    _pass(gate, lambda: st.setdefault("undos", {}).__setitem__(token, pv))     # SEC3: billing after the checks
    written, failed = [], []
    with server.workload_tokens(tokens):
        headers = server._headers(None)
        for row in plan["rows"]:
            if row["name"] not in plan["names"]:
                continue
            body = envelope(row["name"], plan["before"]["notebooks"][row["name"]]["content"])
            r = write_and_wait(f"{server.FABRIC}/v1/workspaces/{row['workspace']}/notebooks/{row['item_id']}/updateDefinition",
                               {"definition": body["definition"]}, headers, mode="updated", item_id=row["item_id"],
                               item_type="Notebook", max_wait_seconds=60)
            (written if r.get("status") == "Succeeded" else failed).append(row["name"])
    ap = plan["approval"]
    ev = L.entry("undo", actor, ap.get("proposals") or [], L.clean_reason(reason), change=ap["id"], notebooks=written,
                 version=plan["before"]["id"], **({"failed": failed} if failed else {}))
    plan["book"].write(ev)
    log("lifecycle_undo", written=len(written), failed=len(failed), stored=plan["book"].where.get("stored"))
    view = lifecycle_view(tokens, sid, p["id"]) if "code" in p else {}
    words = (f"Undo wrote the version from before the update back to {', '.join(written)}." if written else "Undo wrote nothing.")
    if failed:
        words += f" Not written: {', '.join(failed)} (Fabric did not accept it; the record says so)."
    words += (" Whether the pipeline runs as before shows in its next run. The next report reads the source against the "
              "plan again, so it may propose the update once more; Reject keeps it out.")
    return {**view, "stage": "undo_done", "written": written, "failed": failed, "done": words}


def versions_diff(tokens, sid: str, pid, a, b) -> dict:
    """LC2: the code of each notebook from one version in the record to another (any two). Reads only."""
    from . import lifecycle as L
    p = product(sid, pid)
    if p is None:
        return {"error": "That data product is not one found for this sign-in. Open /app again.", "kind": "not_found"}
    book = L.open_book(tokens, sid, p)
    events = book.events()
    known = {v["id"]: v for v in L.versions_of(events)}
    if a not in known or b not in known:
        return {"error": "Choose two versions the record names.", "kind": "bad_request"}
    va, vb = book.version(a), book.version(b)
    if not va or not vb:
        return {"error": "A version the record names could not be read.", "kind": "not_found",
                "hint": "It may have been kept for an earlier session only."}
    la, lb = known[a]["label"], known[b]["label"]
    names = sorted(set(va.get("notebooks") or {}) | set(vb.get("notebooks") or {}), key=str.lower)
    rows = [L.diff(n, ((va.get("notebooks") or {}).get(n) or {}).get("content"),
                   ((vb.get("notebooks") or {}).get(n) or {}).get("content"), la, lb) for n in names]
    return {"stage": "versions", "from": la, "to": lb, "notebooks": rows, "note": "Comparing versions changed nothing in Fabric."}
