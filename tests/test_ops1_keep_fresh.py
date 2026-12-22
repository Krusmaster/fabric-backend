"""Round OPS1 (22 December 2026): keep it running and fresh (fabric_backend/keep_fresh.py) and its three surfaces: the MCP
tools' next_steps (after_create.py), the workload's /build and /verify and /keep-fresh (workload_api.py), and /app's dry
run, after-create card and keep_fresh action (guided_build.py, guided_app.py). Invented ids and names; fake Fabric and
Power BI answers only; nothing calls Fabric, Power BI or Entra."""
from __future__ import annotations

import json
from datetime import date

import pytest

from fabric_backend import after_create as ac
from fabric_backend import keep_fresh as kf
from fabric_backend import pipeline_jobs as pj
from fabric_backend import workload_api as W

WS = "11111111-1111-1111-1111-111111111111"
PIPE = "22222222-2222-2222-2222-222222222222"
MODEL = "33333333-3333-3333-3333-333333333333"
OURS = "44444444-4444-4444-4444-444444444444"
THEIRS = "55555555-5555-5555-5555-555555555555"
CONFIG = {"startDateTime": "2026-12-23T00:00:00", "endDateTime": "2036-12-23T23:59:00",
          "localTimeZoneId": "W. Europe Standard Time", "type": "Daily", "times": ["06:00"]}
SCHED = f"https://api.fabric.microsoft.com/v1/workspaces/{WS}/dataPipelines/{PIPE}/jobs/execute/schedules"
ITEM = f"https://api.fabric.microsoft.com/v1/workspaces/{WS}/items/{PIPE}"
RUNS = f"https://api.fabric.microsoft.com/v1/workspaces/{WS}/dataPipelines/{PIPE}/jobs/execute/instances"
PBI = f"https://api.powerbi.com/v1.0/myorg/groups/{WS}/datasets/{MODEL}"
ALL_SCOPES = {"DataPipeline.Execute.All", "DataPipeline.ReadWrite.All", "Dataset.ReadWrite.All", "Dataset.Read.All"}


class R:
    def __init__(self, status=200, body=None, headers=None):
        self.status_code, self._body, self.headers = status, body, headers or {}

    def json(self):
        if self._body is None:
            raise ValueError("no body")
        return self._body


class Fake:
    """Answers by (method, url); records every call. A url not listed answers 404."""

    def __init__(self, answers=None):
        self.answers = dict(answers or {})
        self.calls = []

    def __call__(self, method, url, **kw):
        self.calls.append((method, url, kw.get("json")))
        got = self.answers.get((method, url))
        if callable(got):
            return got(kw)
        return got if got is not None else R(404, {"errorCode": "NotFound"})

    def sent(self, method):
        return [c for c in self.calls if c[0] == method]


def fabric_with(schedules=None, description=f"[Krusgraph schedule {OURS}] Krusgraph pipeline for demo_lh.shop", runs=None, more=None):
    rows = schedules if schedules is not None else [{"id": OURS, "enabled": True, "configuration": CONFIG},
                                                    {"id": THEIRS, "enabled": True, "configuration": {**CONFIG, "times": ["22:00"]}}]
    answers = {("get", SCHED): R(200, {"value": rows}), ("get", ITEM): R(200, {"description": description}),
               ("get", RUNS): R(200, {"value": runs or []}), ("patch", ITEM): R(200, {})}
    answers.update(more or {})
    return Fake(answers)


CREATED = [{"type": "DataPipeline", "id": PIPE, "name": "pipeline_shop", "workspace": WS},
           {"type": "SemanticModel", "id": MODEL, "name": "shop_model", "workspace": WS}]


# ------------------------------------------------------------------ the dry run -------------------------------------

def test_the_dry_run_proposes_a_plain_cadence_and_time_zone_and_sends_nothing():
    out = kf.propose(CREATED, scopes=ALL_SCOPES, today=date(2026, 12, 22))
    assert out["dry_run"] is True and out["applies"] is True and out["consent"] == []
    assert out["schedule"]["words"] == "every day at 06:00 (Europe/Stockholm time)"
    assert out["schedule"]["argument"] == {"every": "day", "at": "06:00", "time_zone": "Europe/Stockholm"}
    assert out["schedule"]["start"] == "2026-12-23" and out["schedule"]["created_only_on_confirm"] is True
    assert out["said"][0].startswith("Run pipeline_shop every day at 06:00 (Europe/Stockholm time), starting 23 December 2026")
    assert out["refresh"]["when"] == "after a run that succeeded" and out["refresh"]["activity_json"] is None
    assert out["direct_lake"]["query"] == "EVALUATE TABLETRAITS()"
    assert out["said"][-1] == "A dry run: nothing was sent to Fabric or Power BI."
    assert out["draft"]["schedules"][0]["body"]["configuration"]["localTimeZoneId"] == "W. Europe Standard Time"   # schedules.py


def test_the_dry_run_names_a_missing_scope_as_consent_and_still_shows_the_step():
    out = kf.propose(CREATED, scopes={"DataPipeline.ReadWrite.All", "Dataset.Read.All"})
    missing = {n["scope"]: n for n in out["consent"]}
    assert set(missing) == {"DataPipeline.Execute.All", "Dataset.ReadWrite.All"}
    assert all(n["kind"] == "consent" for n in missing.values())
    assert missing["DataPipeline.Execute.All"]["also_accepted"] == "Item.Execute.All"
    assert "schedule" in out and "refresh" in out                         # the dry run still shows both
    assert any("DataPipeline.Execute.All" in s and "shown, not done" in s for s in out["said"])


def test_without_a_token_the_hosted_apps_own_state_decides(monkeypatch):
    monkeypatch.delenv("KRUSGRAPH_PIPELINE_EXECUTE", raising=False)
    out = kf.propose(CREATED, scopes=None)
    states = {n["scope"]: n["hosted_app"] for n in out["needs"]}
    assert states["DataPipeline.Execute.All"].startswith("opt-in, off")
    assert states["Dataset.ReadWrite.All"] == "not asked for today"
    assert states["Dataset.Read.All"] == "granted"
    assert {n["scope"] for n in out["consent"]} == {"DataPipeline.Execute.All", "Dataset.ReadWrite.All"}
    monkeypatch.setenv("KRUSGRAPH_PIPELINE_EXECUTE", "on")
    assert {n["scope"] for n in kf.propose(CREATED, scopes=None)["consent"]} == {"Dataset.ReadWrite.All"}


def test_nothing_built_proposes_nothing_and_a_model_on_its_own_gets_one_refresh():
    assert kf.propose([], scopes=ALL_SCOPES)["applies"] is False
    out = kf.propose([CREATED[1]], scopes=ALL_SCOPES)
    assert "schedule" not in out and out["refresh"]["when"] == "now, once"


def test_a_model_on_sql_views_is_warned_that_it_falls_back():
    out = kf.propose(CREATED, scopes=ALL_SCOPES, model_reads_views=True)
    assert "DirectQuery" in out["direct_lake"]["warning"] and out["direct_lake"]["warning"] in out["said"]


# ------------------------------------------------------------------ schedules -------------------------------------

def test_listing_marks_krusgraphs_own_schedule_by_the_pipelines_description():
    out = kf.list_schedules(fabric_with(), WS, PIPE)
    assert [(s["id"], s["ours"]) for s in out["schedules"]] == [(OURS, True), (THEIRS, False)]
    assert out["said"] == ["Krusgraph's schedule runs it every day at 06:00 (Europe/Stockholm time).",
                           "Someone else's schedule runs it every day at 22:00 (Europe/Stockholm time)."]


def test_a_schedule_is_created_only_on_confirm():
    spec = pj.schedule_spec({"every": "day", "at": "06:00", "time_zone": "Europe/Stockholm"}, today=date(2026, 12, 22))
    created = R(201, {"id": "66666666-6666-6666-6666-666666666666"})
    fabric = fabric_with(schedules=[], description="Krusgraph pipeline for demo_lh.shop", more={("post", SCHED): created})
    dry = kf.create_schedule(fabric, WS, PIPE, "pipeline_shop", spec, scopes=ALL_SCOPES)
    assert dry["dry_run"] is True and dry["would"].startswith("Run pipeline_shop every day at 06:00") and not fabric.sent("post")
    refused = kf.create_schedule(fabric, WS, PIPE, "pipeline_shop", spec, scopes=ALL_SCOPES, dry_run=False, confirm="wrong")
    assert refused["kind"] == "confirm" and not fabric.sent("post")
    done = kf.create_schedule(fabric, WS, PIPE, "pipeline_shop", spec, scopes=ALL_SCOPES, dry_run=False, confirm=dry["confirm"])
    assert done["status"] == "Succeeded" and done["mode"] == "created"
    posts = fabric.sent("post")
    assert len(posts) == 1 and posts[0][2]["configuration"]["times"] == ["06:00"] and posts[0][2]["enabled"] is True
    assert any(c[0] == "patch" and c[1] == ITEM and "66666666" in c[2]["description"] for c in fabric.calls)   # marked as ours


def test_a_schedule_without_the_execute_scope_answers_consent_and_sends_nothing():
    spec = pj.schedule_spec({"every": "day"}, today=date(2026, 12, 22))
    fabric = fabric_with(schedules=[])
    dry = kf.create_schedule(fabric, WS, PIPE, "pipeline_shop", spec, scopes={"DataPipeline.ReadWrite.All"})
    assert dry["need"]["kind"] == "consent" and dry["need"]["scope"] == "DataPipeline.Execute.All"
    out = kf.create_schedule(fabric, WS, PIPE, "pipeline_shop", spec, scopes={"DataPipeline.ReadWrite.All"}, dry_run=False,
                             confirm=dry["confirm"])
    assert out["kind"] == "consent" and out["scope"] == "DataPipeline.Execute.All"
    assert not fabric.sent("post") and not fabric.sent("patch")


def test_pause_disables_our_schedule_and_keeps_its_configuration():
    fabric = fabric_with(more={("patch", f"{SCHED}/{OURS}"): R(200, {"id": OURS, "enabled": False})})
    dry = kf.pause(fabric, WS, PIPE, OURS, scopes=ALL_SCOPES)
    assert dry["dry_run"] is True and "Pause Krusgraph's schedule (every day at 06:00" in dry["would"]
    assert not [c for c in fabric.sent("patch") if "schedules" in c[1]]
    out = kf.pause(fabric, WS, PIPE, OURS, scopes=ALL_SCOPES, dry_run=False, confirm=dry["confirm"])
    assert out["status"] == "paused" and out["said"].startswith("Paused: the pipeline no longer runs every day at 06:00")
    sent = [c for c in fabric.sent("patch") if "schedules" in c[1]]
    assert sent == [("patch", f"{SCHED}/{OURS}", {"enabled": False, "configuration": CONFIG})]


def test_remove_deletes_our_schedule_and_its_marker():
    fabric = fabric_with(more={("delete", f"{SCHED}/{OURS}"): R(200)})
    dry = kf.remove(fabric, WS, PIPE, OURS, scopes=ALL_SCOPES)
    assert dry["dry_run"] is True and not fabric.sent("delete")
    out = kf.remove(fabric, WS, PIPE, OURS, scopes=ALL_SCOPES, dry_run=False, confirm=dry["confirm"])
    assert out["status"] == "removed"
    assert fabric.sent("delete") == [("delete", f"{SCHED}/{OURS}", None)]
    assert ("patch", ITEM, {"description": "Krusgraph pipeline for demo_lh.shop"}) in fabric.calls


@pytest.mark.parametrize("fn", [kf.pause, kf.remove])
def test_a_schedule_krusgraph_did_not_make_is_refused_and_never_sent(fn):
    fabric = fabric_with()
    for dry_run in (True, False):
        out = fn(fabric, WS, PIPE, THEIRS, scopes=ALL_SCOPES, dry_run=dry_run, confirm="anything")
        assert out["kind"] == "not_ours" and out["status"] == "refused" and "left exactly as it is" in out["error"]
    assert not fabric.sent("delete") and not [c for c in fabric.sent("patch") if "schedules" in c[1]]


def test_a_schedule_recorded_in_outputs_json_counts_as_ours_without_the_marker():
    fabric = fabric_with(description="", more={("delete", f"{SCHED}/{THEIRS}"): R(200)})
    assert kf.remove(fabric, WS, PIPE, THEIRS, scopes=ALL_SCOPES)["kind"] == "not_ours"
    dry = kf.remove(fabric, WS, PIPE, THEIRS, ours=[THEIRS], scopes=ALL_SCOPES)
    assert kf.remove(fabric, WS, PIPE, THEIRS, ours=[THEIRS], scopes=ALL_SCOPES, dry_run=False, confirm=dry["confirm"])["status"] == "removed"


def test_a_pause_refused_by_fabric_for_a_permission_answers_consent():
    fabric = fabric_with(more={("patch", f"{SCHED}/{OURS}"): R(403, {"errorCode": "InsufficientScopes"})})
    dry = kf.pause(fabric, WS, PIPE, OURS, scopes=None)
    out = kf.pause(fabric, WS, PIPE, OURS, scopes=None, dry_run=False, confirm=dry["confirm"])
    assert out["kind"] == "consent" and out["scope"] == "DataPipeline.Execute.All"


# ------------------------------------------------------------------ the refresh after the run ------------------------

def run(status, end="2026-12-22T06:20:00Z", reason=None):
    r = {"id": "77777777-7777-7777-7777-777777777777", "status": status, "startTimeUtc": "2026-12-22T06:00:00Z", "endTimeUtc": end}
    if reason:
        r["failureReason"] = {"message": reason}
    return r


def powerbi_with(refreshes, post=None):
    return Fake({("get", f"{PBI}/refreshes?$top=1"): R(200, {"value": refreshes}),
                 ("post", f"{PBI}/refreshes"): post or R(202, {}, {"x-ms-request-id": "req-1"})})


OLD = {"status": "Completed", "startTime": "2026-12-21T06:25:00Z", "endTime": "2026-12-21T06:26:00Z"}


def test_the_model_is_refreshed_after_a_run_that_succeeded_and_only_on_confirm():
    fabric, powerbi = fabric_with(runs=[run("Completed")]), powerbi_with([OLD])
    dry = kf.refresh_after_run(fabric, powerbi, WS, PIPE, MODEL, scopes=ALL_SCOPES, model_name="shop_model")
    assert dry["status"] == "would" and not powerbi.sent("post")
    assert dry["said"].startswith("The last run of the pipeline succeeded, ended 2026-12-22 06:20 UTC.")
    out = kf.refresh_after_run(fabric, powerbi, WS, PIPE, MODEL, scopes=ALL_SCOPES, dry_run=False, confirm=dry["confirm"],
                               model_name="shop_model")
    assert out["status"] == "started" and out["request_id"] == "req-1"
    assert powerbi.sent("post") == [("post", f"{PBI}/refreshes", {"notifyOption": "NoNotification"})]


@pytest.mark.parametrize("state,expected", [("Failed", "skipped"), ("Cancelled", "skipped"), ("InProgress", "waiting")])
def test_no_refresh_after_a_run_that_failed_or_is_still_running(state, expected):
    fabric = fabric_with(runs=[run(state, end=None if state == "InProgress" else "2026-12-22T06:20:00Z", reason="silver: key broke")])
    powerbi = powerbi_with([OLD])
    for dry_run in (True, False):
        out = kf.refresh_after_run(fabric, powerbi, WS, PIPE, MODEL, scopes=ALL_SCOPES, dry_run=dry_run, confirm="x",
                                   model_name="shop_model")
        assert out["status"] == expected
    assert not powerbi.sent("post")
    if state == "Failed":
        assert "silver: key broke" in out["said"] and "keeps the data of its last refresh" in out["said"]


def test_a_model_refreshed_after_the_run_is_said_to_be_fresh_and_not_refreshed_again():
    newer = {"status": "Completed", "startTime": "2026-12-22T06:21:00Z", "endTime": "2026-12-22T06:22:00Z"}
    powerbi = powerbi_with([newer])
    out = kf.refresh_after_run(fabric_with(runs=[run("Completed")]), powerbi, WS, PIPE, MODEL, scopes=ALL_SCOPES)
    assert out["status"] == "fresh" and not powerbi.sent("post")


def test_the_newest_run_decides_when_several_are_listed():
    runs = [run("Completed", end="2026-12-21T06:20:00Z") | {"startTimeUtc": "2026-12-21T06:00:00Z"}, run("Failed")]
    out = kf.refresh_after_run(fabric_with(runs=runs), powerbi_with([OLD]), WS, PIPE, MODEL, scopes=ALL_SCOPES)
    assert out["status"] == "skipped"


def test_a_refresh_failure_is_reported_in_plain_words():
    failed = {"status": "Failed", "startTime": "2026-12-22T06:21:00Z", "endTime": "2026-12-22T06:21:30Z",
              "serviceExceptionJson": json.dumps({"errorCode": "DMTS_DatasourceHasNoCredentialError"})}
    got = kf.refresh_state(powerbi_with([failed]), WS, MODEL, "shop_model")
    assert got["status"] == "Failed" and got["reason"] == "DMTS_DatasourceHasNoCredentialError"
    assert got["words"].startswith("The last refresh of shop_model failed, at 2026-12-22 06:21 UTC: DMTS_DatasourceHasNoCredentialError.")
    out = kf.refresh_after_run(fabric_with(runs=[run("Completed")]), powerbi_with([failed]), WS, PIPE, MODEL, scopes=ALL_SCOPES)
    assert out["status"] == "would" and out["refresh"]["status"] == "Failed"      # a failed refresh is tried again, on confirm
    never = kf.refresh_state(powerbi_with([]), WS, MODEL, "shop_model")
    assert never["status"] == "none" and "never been refreshed" in never["words"]


def test_a_refresh_without_the_scope_answers_consent_and_sends_nothing():
    fabric, powerbi = fabric_with(runs=[run("Completed")]), powerbi_with([OLD])
    scopes = {"DataPipeline.ReadWrite.All", "Dataset.Read.All"}
    dry = kf.refresh_after_run(fabric, powerbi, WS, PIPE, MODEL, scopes=scopes)
    assert dry["need"]["kind"] == "consent" and dry["need"]["scope"] == "Dataset.ReadWrite.All"
    out = kf.refresh_after_run(fabric, powerbi, WS, PIPE, MODEL, scopes=scopes, dry_run=False, confirm=dry["confirm"])
    assert out["kind"] == "consent" and out["scope"] == "Dataset.ReadWrite.All" and not powerbi.sent("post")
    refused = powerbi_with([OLD], post=R(403, {}))
    out = kf.refresh_after_run(fabric, refused, WS, PIPE, MODEL, scopes=None, dry_run=False, confirm=dry["confirm"])
    assert out["kind"] == "consent"


# ------------------------------------------------------------------ Direct Lake ----------------------------------

def dax(rows=None, status=200, error=None):
    body = {"results": [{"tables": [{"rows": rows or []}]}]} if error is None else {"error": {"message": error}}
    return Fake({("post", f"{PBI}/executeQueries"): R(status, body)})


def test_every_table_in_direct_lake_is_said_so():
    rows = [{"[TableName]": "orders", "[DirectLakeFallbackInfo]": "None"}, {"[TableName]": "customers", "[DirectLakeFallbackInfo]": None}]
    powerbi = dax(rows)
    out = kf.direct_lake(powerbi, WS, MODEL, "shop_model")
    assert out["state"] == "direct_lake" and out["checked"] == 2
    assert out["words"] == "All 2 table(s) of shop_model are read in Direct Lake: framed, nothing falls back to DirectQuery."
    assert powerbi.calls[0][2]["queries"] == [{"query": "EVALUATE TABLETRAITS()"}]


def test_a_fallback_to_directquery_is_reported_with_why_and_the_fix():
    rows = [{"[TableName]": "orders", "[DirectLakeFallbackInfo]": "None"},
            {"[TableName]": "v_orders", "[DirectLakeFallbackInfo]": "SqlView"},
            {"[TableName]": "customers", "[DirectLakeFallbackInfo]": "NotFramed"}]
    out = kf.direct_lake(dax(rows), WS, MODEL, "shop_model")
    assert out["state"] == "falls_back" and [t["table"] for t in out["tables"]] == ["v_orders", "customers"]
    assert out["tables"][0]["why"] == "the table is a SQL view" and out["tables"][1]["fix"] == "Refresh the model once."
    assert out["words"].startswith("2 of 3 table(s) of shop_model fall back to DirectQuery, which makes visuals slower: v_orders, "
                                   "because the table is a SQL view (1 more table(s) too).")


def test_an_unknown_fallback_value_is_shown_as_fabric_gave_it():
    out = kf.direct_lake_rows([{"[TableName]": "orders", "[DirectLakeFallbackInfo]": "SomethingNew"}], "shop_model")
    assert out["state"] == "falls_back" and out["tables"][0]["why"] == "Fabric says SomethingNew"


@pytest.mark.parametrize("powerbi,expected", [(lambda: dax(status=403), "consent"), (lambda: dax(error="Query is not supported"), None),
                                              (lambda: dax([{"[v]": 1}]), None)])
def test_a_direct_lake_state_that_cannot_be_read_says_not_checked_and_coaches(powerbi, expected):
    out = kf.direct_lake(powerbi(), WS, MODEL, "shop_model")
    assert out["state"] == "not_checked" and "EVALUATE TABLETRAITS()" in out["words"] and out.get("kind") == expected


def test_status_reads_everything_and_says_when_the_model_is_behind_the_run():
    fabric = fabric_with(runs=[run("Completed")])
    powerbi = Fake({("get", f"{PBI}/refreshes?$top=1"): R(200, {"value": [OLD]}),
                    ("post", f"{PBI}/executeQueries"): R(200, {"results": [{"tables": [{"rows": [{"[DirectLakeFallbackInfo]": "None"}]}]}]})})
    out = kf.status(fabric, powerbi, WS, {"id": PIPE, "name": "pipeline_shop"}, {"id": MODEL, "name": "shop_model"})
    assert out["note"] == "Read only: nothing was changed in Fabric."
    assert out["run"]["status"] == "Completed" and out["refresh"]["status"] == "Completed" and out["direct_lake"]["state"] == "direct_lake"
    assert out["said"][-1].startswith("The model has not been refreshed since the last run succeeded")
    assert not [c for c in fabric.calls + powerbi.calls if c[0] in ("delete",) or (c[0] == "patch")]
    assert not powerbi.sent("get") or all("refreshes?$top=1" in c[1] for c in powerbi.sent("get"))


# ------------------------------------------------------------------ the three surfaces -----------------------------

ARGS = {"workspace": "demo", "source": "demo_lh", "schema": "shop"}


def test_the_mcp_next_steps_carry_the_same_proposal_after_the_pipeline_is_built():
    out = ac.next_steps("pipeline", ARGS, {"pipeline": ["pipeline_shop"], "semantic_model": ["shop_model"]}, "pipeline_shop")
    step = next(s for s in out["next_steps"] if s["step"] == "keep_fresh")
    assert step["label"] == "Keep it running and fresh" and step["choices"] == ["Schedule"]
    assert step["keep_fresh"]["said"] == kf.propose([{"type": "DataPipeline", "name": "pipeline_shop"},
                                                     {"type": "SemanticModel", "name": "shop_model"}])["said"]
    assert 'schedule={"every": "day", "at": "06:00", "time_zone": "Europe/Stockholm"}' in step["ask"]
    assert "create_pipeline" in step["ask"] and "nothing is scheduled before my yes" in step["ask"]
    assert "keep_fresh" not in [s["step"] for s in ac.next_steps("semantic_model", ARGS, {}, "shop_model")["next_steps"]]


def test_the_workload_and_app_use_the_same_function(monkeypatch):
    monkeypatch.setattr(W, "token_scopes", lambda: ALL_SCOPES)
    block = W.keep_fresh_block(CREATED)
    assert block == kf.propose(CREATED, scopes=ALL_SCOPES)
    from fabric_backend import guided_build as B
    view = B.keep_fresh_view(block)
    assert view["lines"] == kf.lines(block, 8) and view["schedule"] == block["schedule"]["argument"] and view["consent"] == []


def test_the_keep_fresh_route_checks_its_body_and_acts_only_on_created_items(monkeypatch):
    monkeypatch.setattr(W, "token_scopes", lambda: ALL_SCOPES)
    with pytest.raises(W.BadRequest):
        W.keep_fresh_request({"op": "delete_everything", "workspace": WS, "created": CREATED})
    with pytest.raises(W.BadRequest):
        W.keep_fresh_request({"op": "remove", "workspace": WS, "created": CREATED, "schedule_id": "../../x"})
    req = W.keep_fresh_request({"op": "remove", "workspace": WS, "created": CREATED, "schedule_id": THEIRS, "dry_run": False,
                                "confirm": "x"})
    fabric = fabric_with()
    out = W.run_keep_fresh(req, http=(fabric, Fake()))
    assert out["kind"] == "not_ours" and not fabric.sent("delete") and W.STATUS["not_ours"] == 403
    req = W.keep_fresh_request({"op": "pause", "workspace": WS, "created": CREATED, "schedule_id": OURS})
    out = W.run_keep_fresh(req, http=(fabric_with(), Fake()))
    assert out["op"] == "pause" and out["dry_run"] is True and out["confirm"].startswith("pau-")
    none = W.keep_fresh_request({"op": "refresh", "workspace": WS, "created": [CREATED[1]]})
    assert W.run_keep_fresh(none, http=(Fake(), Fake()))["kind"] == "not_found"


def test_the_route_is_registered_and_free_like_run():
    from fabric_backend import billing
    import inspect
    assert '"keep-fresh"' in inspect.getsource(W.routes) and billing.route_writes("keep-fresh", {"dry_run": False}) is False
    from fabric_backend import guided_app
    assert "keep_fresh" in guided_app.BUILD_ACTIONS


def test_build_answers_carry_the_block(monkeypatch):
    import inspect
    src = inspect.getsource(W.run_build_many) + inspect.getsource(W._build_many) + inspect.getsource(W.run_verify)
    assert src.count("keep_fresh_block(") >= 2
    from fabric_backend import guided_build as B
    assert inspect.getsource(B.dry_run).count("keep_fresh_view(") == 1 and inspect.getsource(B.verify).count("keep_fresh_view(") == 1


def test_the_app_page_draws_the_servers_sentences_only():
    from pathlib import Path
    js = (Path(__file__).parent.parent / "fabric_backend" / "static" / "app.js").read_text(encoding="utf-8")
    assert "function keepFresh(k)" in js and "action: 'keep_fresh', op: 'status'" in js and js.count("keepFresh(v.keep_fresh)") == 2


def test_verify_build_adds_the_direct_lake_state_as_a_note(monkeypatch):
    from fabric_backend import server
    monkeypatch.setattr(server, "_powerbi_dax", lambda ws, mid, q, ctx: [{"[TableName]": "orders", "[DirectLakeFallbackInfo]": "SqlView"}])
    notes = server._direct_lake_notes(WS, MODEL, "shop_model", None)
    assert notes and notes[0].startswith("1 of 1 table(s) of shop_model fall back to DirectQuery")
    monkeypatch.setattr(server, "_powerbi_dax", lambda *a: (_ for _ in ()).throw(RuntimeError("no DAX here")))
    assert server._direct_lake_notes(WS, MODEL, "shop_model", None) == []


def test_app_writes_go_through_the_billing_gate_only_after_the_code_matches(monkeypatch):
    import contextlib
    from fabric_backend import guided_build as B, server
    sid = "ops1-session"
    B._state(sid)["created"] = [dict(c) for c in CREATED]
    monkeypatch.setattr(server, "workload_tokens", lambda tokens: contextlib.nullcontext())
    calls = []

    def run(req):
        calls.append(req["dry_run"])
        return {"op": req["op"], "dry_run": req["dry_run"], "confirm": "pau-0123456789"} if req["dry_run"] else {"status": "paused"}
    monkeypatch.setattr(W, "run_keep_fresh", run)
    opened = []
    wrong = B.keep_fresh(None, sid, {"op": "pause", "schedule_id": OURS, "dry_run": False, "confirm": "pau-x"}, gate=lambda: opened.append(1))
    assert wrong["kind"] == "confirm" and opened == [] and calls == [True]
    ok = B.keep_fresh(None, sid, {"op": "pause", "schedule_id": OURS, "dry_run": False, "confirm": "pau-0123456789"},
                      gate=lambda: opened.append(1))
    assert ok == {"status": "paused"} and opened == [1] and calls == [True, True, False]
    assert B.keep_fresh(None, "nobody", {"op": "status"})["kind"] == "not_found"
