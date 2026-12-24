"""Keep it running and fresh (round OPS1, 22 December 2026): after Krusgraph builds a data product (the pipeline with its
silver, gold and check notebooks, and a Direct Lake semantic model), the person should not need to open Fabric to make
it run and stay current. One module, one set of rules, used by the three places the engine serves: the MCP tools'
next_steps (after_create.py), the workload's /build (workload_api.run_build_many) and /app's dry run and after-create
card (guided_build.py), and the live actions behind /workload/v1/keep-fresh and /app's `keep_fresh` action
(workload_api.run_keep_fresh).

  propose(created, ...)          the dry run: the pipeline's schedule in plain words (schedules.draft and
                                 schedules.preview, round BL27), the model refresh after a run that succeeded, the
                                 Direct Lake check, and per step the permission it needs and whether the sign-in (or
                                 the hosted app) has it; a missing one is kind consent, and the dry run still shows it
  list_schedules(...)            the pipeline's schedules, each marked ours or not (Krusgraph's own by id)
  create_schedule(...)           pipeline_jobs.apply with the schedule only, after a dry run and its confirm code
  pause(...) / remove(...)       a schedule Krusgraph made: disabled (enabled false, the configuration as Fabric has
                                 it) or deleted. One Krusgraph did not make is refused, kind not_ours, and never sent
  last_run(...)                  the pipeline's latest run in plain words (List Item Job Instances)
  refresh_state(...)             the model's latest refresh in plain words (Get Refresh History In Group)
  refresh_after_run(...)         the model is refreshed only when the pipeline's latest run succeeded and the model
                                 has not been refreshed since; a failed or running run is said, never refreshed over
  direct_lake(...)               whether the model's tables are in Direct Lake or fall back to DirectQuery, and why
                                 (EVALUATE TABLETRAITS() through Execute Queries In Group)
  status(...)                    all the reads above in one answer, with `said`: plain sentences, no Fabric words

Nothing here talks to Fabric by itself: every call goes through `fabric(method, url, **kw)` and
`powerbi(method, url, **kw)`, which answer like requests' responses (status_code, json(), headers); the tests use fakes
and the routes pass the signed-in person's own on-behalf-of tokens. No write without dry_run=false and the confirm code
of the dry run that showed it; nothing deletes an item; a schedule Krusgraph did not make is never changed.

What it rests on (read 22 December 2026 for this round):
- Microsoft Learn, Fabric REST API, Core / Job Scheduler, "Create Item Schedule", "Update Item Schedule", "Delete Item
  Schedule" (updated 10 November 2026: DELETE .../items/{itemId}/jobs/{jobType}/schedules/{scheduleId}, 200 OK, generic
  scope Item.ReadWrite.All or the item type's ReadWrite.All), "List Item Schedules" and "List Item Job Instances".
- microsoft/fabric-rest-api-specs main, dataPipeline/swagger.json, read 22 December 2026: the same operations on
  /v1/workspaces/{ws}/dataPipelines/{id}/jobs/execute/... (BackgroundJobs_ListExecuteSchedules, _ScheduleExecute,
  _UpdateExecuteSchedule "(DataPipeline.Execute.All or Item.Execute.All) and (DataPipeline.ReadWrite.All or
  Item.ReadWrite.All)", _DeleteExecuteSchedule "DataPipeline.ReadWrite.All or Item.ReadWrite.All",
  _ListExecuteJobInstances "DataPipeline.Read.All or DataPipeline.ReadWrite.All or Item.Read.All or Item.ReadWrite.All").
  These routes are the ones pipeline_jobs.py has used since n185; an update takes `enabled` and `configuration`
  (common/job_scheduling.json, as sweep_apply.py sends it).
- Microsoft Learn, Data Factory, "Semantic model refresh activity in Data Factory for Microsoft Fabric" (updated
  29 April 2026): the activity is documented in the pipeline editor only (Connection, Workspace, Dataset, Wait on
  completion on by default, a full refresh by default, "works only with semantic models you create yourself"). The data
  pipeline definition article names the activity type, but no page documents its JSON, so Krusgraph does not write it
  into the pipeline. Krusgraph refreshes the model itself after a run it read as succeeded (Power BI REST, Datasets -
  Refresh Dataset In Group, Dataset.ReadWrite.All), and coaches the editor step for runs nobody watches.
- Microsoft Learn, "How Direct Lake works" (updated 9 September 2026), "Diagnose fallback": `EVALUATE TABLETRAITS()`,
  whose [DirectLakeFallbackInfo] column "shows the fallback reason for each table. A value of None means the table is
  using Direct Lake mode"; the table "Fix common fallback causes"; "Direct Lake on OneLake ... doesn't support DirectQuery
  fallback"; the setting "Keep your Direct Lake data up to date" (on by default) frames the model when the Delta tables
  change, and Power BI suspends it after a non-recoverable refresh error until an on-demand refresh succeeds.
  Krusgraph's models are Direct Lake on the SQL analytics endpoint (semantic_model.py), so fallback can happen.
- Power BI REST, Datasets - Execute Queries In Group (Dataset.Read.All, Read and Build on the model, the tenant setting
  "Dataset Execute Queries REST API"), as server._powerbi_dax sends it; Get Refresh History In Group (Dataset.Read.All
  or Dataset.ReadWrite.All), as server._powerbi_refreshes.
Not yet run against Fabric: none of these calls has been sent to a workspace by this module (docs/LIVE-TEST.md).
"""
from __future__ import annotations

from .hardening_c import next_page as _next_page  # SEC4c: KRUSGRAPH_PAGE_HOST, off by default

import hashlib
import json
import re
from datetime import date

from . import pipeline_jobs as J
from . import schedules as S

POWERBI = "https://api.powerbi.com/v1.0/myorg"
READ_ON = "22 December 2026"
REFRESH_SCOPE = "Dataset.ReadWrite.All"
READ_SCOPE = "Dataset.Read.All"
TABLETRAITS = "EVALUATE TABLETRAITS()"
FALLBACK_COLUMN = "DirectLakeFallbackInfo"
LEARN = {
    "delete_schedule": "Microsoft Learn, Fabric REST API, Core / Job Scheduler, Delete Item Schedule (updated 10 November "
                       "2026), read " + READ_ON,
    "pipeline_routes": "microsoft/fabric-rest-api-specs main, dataPipeline/swagger.json (ListExecuteSchedules, "
                       "UpdateExecuteSchedule, DeleteExecuteSchedule, ListExecuteJobInstances), read " + READ_ON,
    "refresh_activity": "Microsoft Learn, Data Factory, Semantic model refresh activity in Data Factory for Microsoft "
                        "Fabric (updated 29 April 2026), read " + READ_ON,
    "direct_lake": "Microsoft Learn, How Direct Lake works, Diagnose fallback and Fix common fallback causes (updated "
                   "9 September 2026), read " + READ_ON,
    "refresh": "Microsoft Learn, Power BI REST API, Datasets - Refresh Dataset In Group and Get Refresh History In Group",
}
EDITOR_STEP = ("For runs nobody watches, add the step in Fabric once: open the pipeline, add Semantic model refresh after "
               "the check, pick the Power BI connection, the workspace and {model}, keep Wait on completion on, and Save.")
NOT_OURS = ("Krusgraph did not make this schedule, so it is left exactly as it is. Change it in Fabric (the pipeline's "
            "Schedule) if it should change.")


# ------------------------------------------------------------------ permissions ----------------------------------------

def _have(scopes: set[str] | None, *any_of: str) -> bool | None:
    """True or False when the sign-in's permissions are known, None when they are not."""
    return None if scopes is None else any(s in scopes for s in any_of)


def hosted_state(scope: str) -> str:
    """Whether the hosted app has a permission today (access.py is the source): granted, opt-in or not asked for."""
    from . import access
    if scope in access.scopes() or any(g.scope == scope for g in access.table_grants()):
        return "granted"
    o = next((o for o in access.OPT_IN if o.scope == scope), None)
    if o is not None:
        return "granted (opt-in on)" if access.opt_in_on(o) else "opt-in, off unless the operator turns it on"
    return "not asked for today"


def need(step: str, scope: str, also: str | None, scopes: set[str] | None) -> dict:
    """One step's permission: {step, scope, also_accepted, have, hosted_app, kind?}. kind consent when it is missing
    (known from the token, or, when the token is not known, because the hosted app does not have it)."""
    have = _have(scopes, scope, *( [also] if also else []))
    hosted = hosted_state(scope)
    out = {"step": step, "scope": scope, "also_accepted": also, "have": have, "hosted_app": hosted}
    if have is False or (have is None and not hosted.startswith("granted")):
        out["kind"] = "consent"
        out["said"] = (f"{step.capitalize()} needs the permission {scope}" + (f" (or {also})" if also else "")
                       + ", which this sign-in does not have. An administrator adds it to Krusgraph's app and consents; "
                         "until then this step is shown, not done.")
    return out


def consent_answer(step: str, scope: str, also: str | None = None, portal: str | None = None) -> dict:
    """The answer of a live action refused for want of a permission: kind consent naming the scope."""
    out = {"status": "not_run", "kind": "consent", "scope": scope, "also_accepted": also,
           "error": f"{step.capitalize()} needs the permission {scope}" + (f" (or {also})" if also else "") + ".",
           "hint": f"An administrator adds the delegated permission {scope} (Power BI Service) to Krusgraph's app and grants "
                   "admin consent; then sign in again. Nothing was sent."}
    if portal:
        out["alternative"] = {"label": "Do it in the Fabric portal", "url": portal}
    return out


# ------------------------------------------------------------------ the dry run --------------------------------------

def _active(created) -> list[dict]:
    return [c for c in created or [] if isinstance(c, dict) and c.get("type")]


def _first(items: list[dict], typ: str) -> dict | None:
    return next((c for c in items if c.get("type") == typ and "drift" not in str(c.get("name") or "").lower()), None)


def cadence_words(spec: dict) -> str:
    """'every day at 06:00 (Europe/Stockholm time)' or 'every 4 hours from 06:00 (UTC time)'."""
    if spec.get("every") == "hours":
        n = int(spec.get("hours") or 1)
        return f"every {n} hour{'s' if n != 1 else ''} from {spec['at']} ({spec['time_zone']} time)"
    return f"every day at {spec['at']} ({spec['time_zone']} time)"


def schedule_argument(spec: dict) -> dict:
    """The `schedule` argument create_pipeline (and the editor's Schedule) takes for this spec."""
    return {k: spec[k] for k in ("every", "at", "time_zone", "hours") if k in spec}


def propose(created, time_zone: str = J.DEFAULT_TIME_ZONE, at: str = J.DEFAULT_AT, scopes: set[str] | None = None,
            today: date | None = None, model_reads_views: bool | None = None) -> dict:
    """What keeping this data product running and fresh would take, as a dry run: nothing is sent. `created` is a list of
    {type, name, id?, workspace?} (outputs.json's created, or the names a dry run would create). `scopes` are the
    sign-in's permissions when known (a token's scp); None: the hosted app's state is said instead.
    {dry_run, applies, said, schedule?, refresh?, direct_lake?, needs, consent, draft}."""
    items = _active(created)
    pipe, model = _first(items, "DataPipeline"), _first(items, "SemanticModel")
    out: dict = {"dry_run": True, "applies": bool(pipe or model), "said": [], "needs": [], "consent": [],
                 "title": "Keep it running and fresh"}
    if not out["applies"]:
        out["said"].append("Nothing to keep running yet: no pipeline and no semantic model were built.")
        return out
    spec = J.schedule_spec({"every": "day", "at": at, "time_zone": time_zone}, today=today)
    drafted = S.draft({"created": items}, timezone=spec["time_zone"], time=spec["at"], today=today)
    out["draft"] = {"schedules": drafted["schedules"], "preview": S.preview(drafted)}
    if pipe:
        out["schedule"] = {"pipeline": pipe.get("name"), "every": spec["every"], "at": spec["at"], "time_zone": spec["time_zone"],
                           "start": spec["start"], "words": cadence_words(spec), "argument": schedule_argument(spec),
                           "created_only_on_confirm": True}
        out["said"].append(f"Run {pipe.get('name')} {cadence_words(spec)}, starting {_day(spec['start'])}: silver, then "
                           "gold, then the check. Created only when you confirm.")
        out["needs"].append(need("scheduling the pipeline", J.EXECUTE_SCOPE, J.EXECUTE_ALT, scopes))
    if model:
        name = model.get("name")
        if pipe:
            out["refresh"] = {"model": name, "when": "after a run that succeeded", "how": "Krusgraph refreshes it once the "
                              "run's success is read; a failed run leaves the model as it was",
                              "editor_step": EDITOR_STEP.format(model=name), "activity_json": None,
                              "why_no_json": S.REFRESH_ACTIVITY["why_no_json"], "cites": [LEARN["refresh_activity"]]}
            out["said"].append(f"Refresh {name} only after a run that succeeded, so it never shows a half-loaded or "
                               "failed day.")
        else:
            out["refresh"] = {"model": name, "when": "now, once", "how": "one refresh frames the Direct Lake tables"}
            out["said"].append(f"Refresh {name} once so its Direct Lake tables are framed.")
        out["needs"].append(need("refreshing the semantic model", REFRESH_SCOPE, None, scopes))
        dl = {"model": name, "query": TABLETRAITS, "storage": "Direct Lake on the SQL analytics endpoint",
              "can_fall_back": True, "cites": [LEARN["direct_lake"]],
              "words": ("After each refresh Krusgraph reads whether every table is in Direct Lake or falls back to the "
                        "slower DirectQuery, and says why.")}
        if model_reads_views:
            dl["warning"] = ("The model reads SQL views, and Direct Lake on the SQL endpoint answers views through "
                             "DirectQuery: expect slower visuals, or build on the gold tables instead.")
            out["said"].append(dl["warning"])
        out["direct_lake"] = dl
        out["said"].append(dl["words"])
        out["needs"].append(need("reading the Direct Lake state", READ_SCOPE, REFRESH_SCOPE, scopes))
    out["consent"] = [n for n in out["needs"] if n.get("kind") == "consent"]
    for n in out["consent"]:
        out["said"].append(n["said"])
    out["said"].append("A dry run: nothing was sent to Fabric or Power BI.")
    return out


def _day(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.day} {d.strftime('%B %Y')}"


def lines(block: dict | None, limit: int = 6) -> list[str]:
    """The block's sentences for a card (the dry run's last line is the card's own note)."""
    return [str(x) for x in (block or {}).get("said") or []][:limit]


# ------------------------------------------------------------------ confirm codes -----------------------------------

def confirm_code(op: str, workspace: str, target: str, extra=None) -> str:
    """The code a dry run gives for exactly this action; the call that does it must bring it back."""
    key = json.dumps([op, str(workspace).lower(), str(target).lower(), extra], sort_keys=True, default=str)
    return f"{op[:3]}-" + hashlib.sha256(key.encode()).hexdigest()[:10]


def _code_refused(op: str, code: str) -> dict:
    return {"status": "not_run", "kind": "confirm", "error": f"The {op} was not confirmed: bring back the code its dry run gave.",
            "hint": f"Run it as a dry run first; it answers confirm={code!r} after saying exactly what it would do."}


# ------------------------------------------------------------------ schedules ----------------------------------------

def _ok(r) -> bool:
    return 200 <= int(getattr(r, "status_code", 0) or 0) < 300


def _json(r) -> dict:
    try:
        got = r.json()
    except Exception:  # noqa: BLE001 — an empty 200 (Delete) or not JSON
        return {}
    return got if isinstance(got, dict) else {"value": got}


def ours_of(fabric, workspace: str, pipeline_id: str, ours=()) -> set[str]:
    """Krusgraph's own schedule ids: the ones recorded (outputs.json) and the ones the pipeline's description carries."""
    mine = {str(x).lower() for x in ours or ()}
    try:
        r = fabric("get", f"{J.FABRIC}/v1/workspaces/{workspace}/items/{pipeline_id}")
        if _ok(r):
            mine |= {x.lower() for x in J.schedule_ids_of(_json(r).get("description"))}
    except Exception:  # noqa: BLE001 — the recorded ids still count
        pass
    return mine


def config_words(cfg: dict | None) -> str:
    """A Fabric schedule configuration in plain words."""
    cfg = cfg or {}
    zone = next((k for k, v in J.WINDOWS_ZONES.items() if v == cfg.get("localTimeZoneId")), cfg.get("localTimeZoneId") or "")
    t = cfg.get("type")
    if t == "Daily":
        return f"every day at {', '.join(cfg.get('times') or [])}" + (f" ({zone} time)" if zone else "")
    if t == "Weekly":
        return f"every {', '.join(cfg.get('weekdays') or [])} at {', '.join(cfg.get('times') or [])}" + (f" ({zone} time)" if zone else "")
    if t == "Cron":
        m = int(cfg.get("interval") or 0)
        every = f"{m // 60} hours" if m and m % 60 == 0 else f"{m} minutes"
        return f"every {every}" + (f" ({zone} time)" if zone else "")
    return f"a {t or 'custom'} schedule"


def list_schedules(fabric, workspace: str, pipeline_id: str, ours=()) -> dict:
    """{status, schedules: [{id, enabled, words, ours}], said}. Reads only."""
    url = J.base(workspace, pipeline_id) + "/schedules"
    rows, page, pages = [], url, 0
    while page and pages < 3:
        r = fabric("get", page)
        if not _ok(r):
            code = int(getattr(r, "status_code", 0) or 0)
            return {"status": "not_read", "http": code, "schedules": [],
                    "said": [f"Fabric did not list the pipeline's schedules (HTTP {code})."]}
        data = _json(r)
        rows += data.get("value") or []
        page, pages = _next_page(data, page), pages + 1
    mine = ours_of(fabric, workspace, pipeline_id, ours)
    out = []
    for s in rows:
        if not isinstance(s, dict) or not s.get("id"):
            continue
        out.append({"id": s["id"], "enabled": bool(s.get("enabled")), "words": config_words(s.get("configuration")),
                    "ours": str(s["id"]).lower() in mine, "configuration": s.get("configuration")})
    said = [f"{'Krusgraph' if s['ours'] else 'Someone else'}'s schedule runs it {s['words']}"
            + ("" if s["enabled"] else ", paused") + "." for s in out] or ["The pipeline has no schedule: it runs only when someone starts it."]
    return {"status": "read", "schedules": out, "said": said}


def create_schedule(fabric, workspace: str, pipeline_id: str, pipeline_name: str, spec: dict, ours=(),
                    scopes: set[str] | None = None, dry_run: bool = True, confirm: str = "") -> dict:
    """The pipeline's schedule, created (or Krusgraph's own updated) only with dry_run=false and the dry run's code."""
    code = confirm_code("schedule", workspace, pipeline_id, schedule_argument(spec))
    if dry_run:
        return {"dry_run": True, "would": f"Run {pipeline_name} {cadence_words(spec)}, starting {_day(spec['start'])}.",
                "confirm": code, "need": need("scheduling the pipeline", J.EXECUTE_SCOPE, J.EXECUTE_ALT, scopes)}
    if confirm != code:
        return _code_refused("schedule", code)
    got = J.apply(fabric, workspace, pipeline_id, pipeline_name, False, spec, ours=ours, scopes=scopes)
    s = got.get("schedule") or {}
    if s.get("kind") == "consent":
        s.setdefault("error", f"Scheduling the pipeline needs the permission {J.EXECUTE_SCOPE} (or {J.EXECUTE_ALT}).")
    return {"dry_run": False, **s}


def _find(fabric, workspace: str, pipeline_id: str, schedule_id: str, ours=()) -> tuple[dict | None, dict | None]:
    listed = list_schedules(fabric, workspace, pipeline_id, ours)
    if listed["status"] != "read":
        return None, {"status": "not_run", "kind": "not_read", "error": listed["said"][0], "hint": "Try again in a minute."}
    hit = next((s for s in listed["schedules"] if str(s["id"]).lower() == str(schedule_id).lower()), None)
    if hit is None:
        return None, {"status": "not_run", "kind": "not_found", "error": "The pipeline has no schedule with that id.",
                      "hint": "List the schedules again; it may have been removed in Fabric."}
    if not hit["ours"]:
        return None, {"status": "refused", "kind": "not_ours", "error": NOT_OURS, "schedule": {k: hit[k] for k in ("id", "enabled", "words")}}
    return hit, None


def pause(fabric, workspace: str, pipeline_id: str, schedule_id: str, ours=(), scopes: set[str] | None = None,
          dry_run: bool = True, confirm: str = "") -> dict:
    """Disable a schedule Krusgraph made: Update Item Schedule with enabled false and the configuration as it is."""
    hit, refused = _find(fabric, workspace, pipeline_id, schedule_id, ours)
    if refused:
        return refused
    code = confirm_code("pause", workspace, schedule_id)
    if not hit["enabled"]:
        return {"status": "unchanged", "said": f"The schedule ({hit['words']}) is paused already."}
    if dry_run:
        return {"dry_run": True, "would": f"Pause Krusgraph's schedule ({hit['words']}); it stays in Fabric and can be "
                                          "turned on again.", "confirm": code,
                "need": need("pausing the schedule", J.EXECUTE_SCOPE, J.EXECUTE_ALT, scopes)}
    if confirm != code:
        return _code_refused("pause", code)
    if _have(scopes, J.EXECUTE_SCOPE, J.EXECUTE_ALT) is False:
        return consent_answer("pausing the schedule", J.EXECUTE_SCOPE, J.EXECUTE_ALT)
    r = fabric("patch", f"{J.base(workspace, pipeline_id)}/schedules/{hit['id']}",
               json={"enabled": False, "configuration": hit["configuration"]})
    code_ = int(getattr(r, "status_code", 0) or 0)
    if code_ in (401, 403):
        return consent_answer("pausing the schedule", J.EXECUTE_SCOPE, J.EXECUTE_ALT)
    if not _ok(r):
        return {"status": "failed", "http": code_, "error": f"Fabric answered HTTP {code_}; the schedule is unchanged."}
    return {"status": "paused", "dry_run": False, "id": hit["id"], "said": f"Paused: the pipeline no longer runs {hit['words']}."}


def remove(fabric, workspace: str, pipeline_id: str, schedule_id: str, ours=(), scopes: set[str] | None = None,
           dry_run: bool = True, confirm: str = "") -> dict:
    """Delete a schedule Krusgraph made (Delete Item Schedule). The pipeline itself is never touched."""
    hit, refused = _find(fabric, workspace, pipeline_id, schedule_id, ours)
    if refused:
        return refused
    code = confirm_code("remove", workspace, schedule_id)
    if dry_run:
        return {"dry_run": True, "would": f"Remove Krusgraph's schedule ({hit['words']}); the pipeline stays and runs only "
                                          "when someone starts it.", "confirm": code,
                "need": need("removing the schedule", "DataPipeline.ReadWrite.All", "Item.ReadWrite.All", scopes),
                "cites": [LEARN["delete_schedule"], LEARN["pipeline_routes"]]}
    if confirm != code:
        return _code_refused("remove", code)
    if _have(scopes, "DataPipeline.ReadWrite.All", "Item.ReadWrite.All") is False:
        return consent_answer("removing the schedule", "DataPipeline.ReadWrite.All", "Item.ReadWrite.All")
    r = fabric("delete", f"{J.base(workspace, pipeline_id)}/schedules/{hit['id']}")
    code_ = int(getattr(r, "status_code", 0) or 0)
    if code_ in (401, 403):
        return consent_answer("removing the schedule", "DataPipeline.ReadWrite.All", "Item.ReadWrite.All")
    if not _ok(r):
        return {"status": "failed", "http": code_, "error": f"Fabric answered HTTP {code_}; the schedule is unchanged."}
    _unmark(fabric, workspace, pipeline_id, hit["id"])
    return {"status": "removed", "dry_run": False, "id": hit["id"], "said": f"Removed: the pipeline no longer runs {hit['words']}."}


def _unmark(fabric, workspace: str, pipeline_id: str, schedule_id: str) -> None:
    """Best effort: the removed schedule's marker out of the pipeline's description."""
    try:
        url = f"{J.FABRIC}/v1/workspaces/{workspace}/items/{pipeline_id}"
        r = fabric("get", url)
        desc = str(_json(r).get("description") or "") if _ok(r) else ""
        tag = f"[Krusgraph schedule {schedule_id}]"
        if tag.lower() in desc.lower():
            fabric("patch", url, json={"description": re.sub(re.escape(tag), "", desc, flags=re.I).strip()})
    except Exception:  # noqa: BLE001 — the schedule is gone either way
        pass


# ------------------------------------------------------------------ the latest run ----------------------------------

RUN_WORDS = {"Completed": "succeeded", "Failed": "failed", "Cancelled": "was cancelled", "Deduped": "was skipped as a duplicate",
             "InProgress": "is running", "NotStarted": "is queued"}


def _when(ts: str | None) -> str:
    return (ts or "")[:16].replace("T", " ") + (" UTC" if ts else "")


def last_run(fabric, workspace: str, pipeline_id: str, name: str = "the pipeline") -> dict:
    """{status: Completed | Failed | InProgress | ... | none | not_read, start, end, words}. Reads only."""
    r = fabric("get", J.base(workspace, pipeline_id) + "/instances")
    if not _ok(r):
        code = int(getattr(r, "status_code", 0) or 0)
        return {"status": "not_read", "http": code, "words": f"The runs of {name} could not be read (HTTP {code})."}
    runs = [x for x in _json(r).get("value") or [] if isinstance(x, dict)]
    if not runs:
        return {"status": "none", "words": f"{name} has not run yet."}
    run = max(runs, key=lambda x: str(x.get("startTimeUtc") or ""))
    st = str(run.get("status") or "")
    words = f"The last run of {name} {RUN_WORDS.get(st, st.lower() or 'has an unknown state')}"
    words += f", ended {_when(run.get('endTimeUtc'))}" if run.get("endTimeUtc") else (f", started {_when(run.get('startTimeUtc'))}" if run.get("startTimeUtc") else "")
    why = ((run.get("failureReason") or {}).get("message") or "").strip()
    if st == "Failed" and why:
        words += f": {why[:200]}"
    return {"status": st, "id": run.get("id"), "start": run.get("startTimeUtc"), "end": run.get("endTimeUtc"), "words": words + "."}


# ------------------------------------------------------------------ the model's refresh -----------------------------

def _refresh_reason(entry: dict) -> str:
    raw = entry.get("serviceExceptionJson") or ""
    try:
        got = json.loads(raw) if raw else {}
    except ValueError:
        got = {}
    return str((got.get("errorCode") if isinstance(got, dict) else None) or raw or "no reason given")[:200]


def refresh_state(powerbi, workspace: str, model_id: str, name: str = "the model") -> dict:
    """The latest refresh in plain words: {status: Completed | Failed | Unknown | Disabled | none | not_read, words}."""
    r = powerbi("get", f"{POWERBI}/groups/{workspace}/datasets/{model_id}/refreshes?$top=1")
    code = int(getattr(r, "status_code", 0) or 0)
    if not _ok(r):
        extra = f" Reading it needs {READ_SCOPE}." if code in (401, 403) else ""
        return {"status": "not_read", "http": code, "words": f"The refresh history of {name} could not be read (HTTP {code}).{extra}",
                **({"kind": "consent", "scope": READ_SCOPE} if code in (401, 403) else {})}
    entries = [e for e in _json(r).get("value") or [] if isinstance(e, dict)]
    if not entries:
        return {"status": "none", "words": f"{name} has never been refreshed: a new Direct Lake model shows no data until it is "
                                           "refreshed once."}
    e = entries[0]
    st = str(e.get("status") or "")
    if st == "Completed":
        words = f"The last refresh of {name} succeeded, at {_when(e.get('endTime'))}."
    elif st == "Failed":
        words = (f"The last refresh of {name} failed, at {_when(e.get('endTime'))}: {_refresh_reason(e)}. Reports show the data of "
                 "the refresh before it; Power BI may have paused automatic updates until a refresh succeeds.")
    elif st == "Unknown":
        words = f"A refresh of {name} is running, since {_when(e.get('startTime'))}."
    elif st == "Disabled":
        words = f"Refreshing {name} is turned off in Power BI."
    else:
        words = f"The last refresh of {name} has the state {st or 'unknown'}."
    return {"status": st, "start": e.get("startTime"), "end": e.get("endTime"), "words": words,
            **({"reason": _refresh_reason(e)} if st == "Failed" else {})}


def refresh_after_run(fabric, powerbi, workspace: str, pipeline_id: str, model_id: str, model_workspace: str | None = None,
                      scopes: set[str] | None = None, dry_run: bool = True, confirm: str = "",
                      pipeline_name: str = "the pipeline", model_name: str = "the model") -> dict:
    """Refresh the model only when the pipeline's latest run succeeded and the model has not been refreshed since.
    {status: waiting | skipped | fresh | refreshing | would | started | not_run | failed, run, refresh, said}."""
    mws = model_workspace or workspace
    run = last_run(fabric, workspace, pipeline_id, pipeline_name)
    ref = refresh_state(powerbi, mws, model_id, model_name)
    out = {"run": run, "refresh": ref}
    st = run["status"]
    if st == "none":
        return {**out, "status": "waiting", "said": f"{run['words']} The model is refreshed after its first run succeeds."}
    if st == "not_read":
        return {**out, "status": "not_run", "said": run["words"] + " Nothing was refreshed."}
    if st in ("InProgress", "NotStarted"):
        return {**out, "status": "waiting", "said": f"{run['words']} The model is refreshed once it has succeeded."}
    if st != "Completed":
        return {**out, "status": "skipped", "said": f"{run['words']} So {model_name} was not refreshed: it keeps the data of its "
                                                    "last refresh, and no half-loaded day reaches the reports."}
    if ref["status"] == "Unknown":
        return {**out, "status": "refreshing", "said": ref["words"]}
    if ref["status"] == "Completed" and str(ref.get("end") or "") >= str(run.get("end") or "~"):
        return {**out, "status": "fresh", "said": f"{model_name} was refreshed after the last successful run: it is up to date."}
    code = confirm_code("refresh", mws, model_id, run.get("id"))
    if dry_run:
        return {**out, "status": "would", "confirm": code, "need": need("refreshing the semantic model", REFRESH_SCOPE, None, scopes),
                "said": f"{run['words']} Krusgraph would refresh {model_name} once now."}
    if confirm != code:
        return {**out, **_code_refused("refresh", code)}
    if _have(scopes, REFRESH_SCOPE) is False:
        return {**out, **consent_answer("refreshing the semantic model", REFRESH_SCOPE)}
    r = powerbi("post", f"{POWERBI}/groups/{mws}/datasets/{model_id}/refreshes", json={"notifyOption": "NoNotification"})
    c = int(getattr(r, "status_code", 0) or 0)
    if c in (401, 403):
        return {**out, **consent_answer("refreshing the semantic model", REFRESH_SCOPE)}
    if not _ok(r):
        return {**out, "status": "failed", "http": c, "said": f"Power BI did not start the refresh (HTTP {c})."}
    rid = (getattr(r, "headers", {}) or {}).get("x-ms-request-id")
    return {**out, "status": "started", "dry_run": False, "request_id": rid,
            "said": f"Started one refresh of {model_name} after the run that succeeded; its outcome shows in the refresh history."}


# ------------------------------------------------------------------ Direct Lake ------------------------------------

# Learn's "Fix common fallback causes", keyed by words in the [DirectLakeFallbackInfo] value. Learn does not list the
# exact values, so a value none of these match is shown as Fabric gave it.
FALLBACK = (
    (("frame", "notframed", "unprocessed"), "the table is not framed yet", "Refresh the model once."),
    (("view",), "the table is a SQL view", "Build the model on a Delta table (the gold tables), or accept the slower DirectQuery."),
    (("notexist", "not exist", "notfound", "missing"), "the Delta table is not there", "Check that the pipeline ran and the table exists."),
    (("rls", "rowlevel", "row-level", "row level", "ddm", "mask"), "the SQL endpoint applies row-level security or masking",
     "Move the security into the semantic model, or accept DirectQuery for that table."),
    (("ols", "objectlevel", "object-level", "object level"), "the SQL endpoint applies object-level security",
     "Move the security into the semantic model, or accept DirectQuery for that table."),
    (("guardrail", "parquet", "rowgroup", "row group", "file", "exceed", "limit"), "the table exceeds the capacity's Direct Lake limits",
     "Run table maintenance (OPTIMIZE, VACUUM) on it; if it still exceeds them, a larger capacity is needed."),
    (("memory",), "the capacity is short of memory", "Fewer workloads at once, or a larger capacity."),
    (("transient",), "a passing error", "Try again; if it repeats, refresh the model."),
)


def _cell(row: dict, name: str):
    for k, v in row.items():
        if str(k).strip("[]").split("[")[-1].rstrip("]").lower() == name.lower():
            return v
    return None


def _table_of(row: dict) -> str:
    for k, v in row.items():
        key = str(k).lower()
        if "table" in key and "fallback" not in key and isinstance(v, str):
            return v
    return "a table"


def fallback_words(value) -> tuple[str, str]:
    low = str(value or "").lower().replace("_", "")
    for keys, why, fix in FALLBACK:
        if any(k.replace(" ", "") in low.replace(" ", "") for k in keys):
            return why, fix
    return f"Fabric says {value}", "See How Direct Lake works, Fix common fallback causes."


def direct_lake(powerbi, workspace: str, model_id: str, name: str = "the model") -> dict:
    """{state: direct_lake | falls_back | not_checked, tables: [{table, reason, why, fix}], words}. Reads only: one DAX
    query, documented on Learn ("Diagnose fallback")."""
    r = powerbi("post", f"{POWERBI}/groups/{workspace}/datasets/{model_id}/executeQueries",
                json={"queries": [{"query": TABLETRAITS}], "serializerSettings": {"includeNulls": True}})
    code = int(getattr(r, "status_code", 0) or 0)
    coach = ("To check it by hand: open the model in Fabric, a DAX query, and run EVALUATE TABLETRAITS(); the "
             "DirectLakeFallbackInfo column says None for each table in Direct Lake.")
    if not _ok(r):
        why = (f"reading it needs {READ_SCOPE} and the tenant setting Dataset Execute Queries REST API" if code in (400, 401, 403)
               else f"Power BI answered HTTP {code}")
        return {"state": "not_checked", "http": code, "words": f"The Direct Lake state of {name} was not checked: {why}. {coach}",
                **({"kind": "consent", "scope": READ_SCOPE} if code in (401, 403) else {})}
    body = _json(r)
    first = (body.get("results") or [{}])[0] if isinstance(body.get("results"), list) else {}
    err = body.get("error") or (first or {}).get("error")
    if err:
        msg = str((err.get("message") if isinstance(err, dict) else err) or "")[:200]
        return {"state": "not_checked", "words": f"The Direct Lake state of {name} was not checked: the query failed ({msg}). {coach}"}
    rows = [x for x in (((first or {}).get("tables") or [{}])[0] or {}).get("rows") or [] if isinstance(x, dict)]
    return direct_lake_rows(rows, name)


def direct_lake_rows(rows, name: str = "the model") -> dict:
    """TABLETRAITS()'s rows read: every table with [DirectLakeFallbackInfo] None is in Direct Lake; any other value is a
    fallback to DirectQuery, said with its cause and fix (FALLBACK)."""
    coach = ("To check it by hand: open the model in Fabric, a DAX query, and run EVALUATE TABLETRAITS(); the "
             "DirectLakeFallbackInfo column says None for each table in Direct Lake.")
    rows = [x for x in rows or [] if isinstance(x, dict)]
    with_col = [x for x in rows if _cell(x, FALLBACK_COLUMN) is not None or any(FALLBACK_COLUMN.lower() in str(k).lower() for k in x)]
    if not with_col:
        return {"state": "not_checked", "words": f"The Direct Lake state of {name} was not checked: the answer had no "
                                                 f"{FALLBACK_COLUMN} column. {coach}"}
    falls = []
    for x in with_col:
        v = _cell(x, FALLBACK_COLUMN)
        if v is None or str(v).strip().lower() in ("", "none", "0"):
            continue
        why, fix = fallback_words(v)
        falls.append({"table": _table_of(x), "reason": str(v), "why": why, "fix": fix})
    if not falls:
        return {"state": "direct_lake", "tables": [], "checked": len(with_col),
                "words": f"All {len(with_col)} table(s) of {name} are read in Direct Lake: framed, nothing falls back to DirectQuery."}
    first_ = falls[0]
    more = f" ({len(falls) - 1} more table(s) too)" if len(falls) > 1 else ""
    return {"state": "falls_back", "tables": falls, "checked": len(with_col),
            "words": (f"{len(falls)} of {len(with_col)} table(s) of {name} fall back to DirectQuery, which makes visuals slower: "
                      f"{first_['table']}, because {first_['why']}{more}. {first_['fix']}")}


# ------------------------------------------------------------------ one answer ------------------------------------

def status(fabric, powerbi, workspace: str, pipeline: dict | None = None, model: dict | None = None, ours=()) -> dict:
    """The live state of a data product: schedules, the latest run, the latest refresh and the Direct Lake state.
    `pipeline` and `model` are {id, name, workspace?}. Reads only."""
    out: dict = {"said": []}
    if pipeline and pipeline.get("id"):
        ws = pipeline.get("workspace") or workspace
        out["schedules"] = list_schedules(fabric, ws, pipeline["id"], ours)
        out["run"] = last_run(fabric, ws, pipeline["id"], pipeline.get("name") or "the pipeline")
        out["said"] += out["schedules"]["said"][:3] + [out["run"]["words"]]
    if model and model.get("id"):
        ws = model.get("workspace") or workspace
        out["refresh"] = refresh_state(powerbi, ws, model["id"], model.get("name") or "the model")
        out["direct_lake"] = direct_lake(powerbi, ws, model["id"], model.get("name") or "the model")
        out["said"] += [out["refresh"]["words"], out["direct_lake"]["words"]]
        if pipeline and pipeline.get("id"):
            run, ref = out["run"], out["refresh"]
            if run.get("status") == "Completed" and not (ref.get("status") == "Completed" and str(ref.get("end") or "") >= str(run.get("end") or "~")):
                out["said"].append("The model has not been refreshed since the last run succeeded: refresh it now (a dry run first).")
    out["said"] = [s for s in out["said"] if s]
    out["note"] = "Read only: nothing was changed in Fabric."
    return out
