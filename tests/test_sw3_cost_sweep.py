"""SW3 (Krusgraph Sweep): cost_sweep over a workspace (rules R2, R3, R7; tips C2, C3, C7) and C1 on one lakehouse.

Fabric and Power BI are a fake reader with synthetic items (the shop names of seed.py and invented ids); the health
table is a fake `execute`. Covered: a schedule that writes to a lakehouse nothing reads (R3), the same with a model and
a report downstream (no R3), with only an unused model downstream (R3 and R2), a model named in an unused-objects list
(R2, class B), a pipeline whose activities write where Krusgraph cannot read (R3 not checked), names like a test or a
copy (R7), runs that fill the interval (C2), failed and capacity-limited runs (C3), idle hours (C7) and when C7 cannot
be concluded, reads that fail, C1 from the health table, the tool's two modes and that its reads are GETs and
getDefinition only. Nothing reaches the network."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from fabric_backend import server, sweep_readers as sw, unused_objects as uo

NOW = datetime(2026, 12, 1, 9, 30, tzinfo=timezone.utc)
LH = {"id": "aaaaaaaa-0000-0000-0000-000000000001", "type": "Lakehouse", "displayName": "shop_lh"}
EP = {"id": "aaaaaaaa-0000-0000-0000-000000000002", "type": "SQLEndpoint", "displayName": "shop_lh"}
NB = {"id": "bbbbbbbb-0000-0000-0000-000000000001", "type": "Notebook", "displayName": "load_orders"}
PL = {"id": "bbbbbbbb-0000-0000-0000-000000000002", "type": "DataPipeline", "displayName": "nightly_copy"}
SM = {"id": "cccccccc-0000-0000-0000-000000000001", "type": "SemanticModel", "displayName": "shop_model"}
RP = {"id": "cccccccc-0000-0000-0000-000000000002", "type": "Report", "displayName": "shop_report"}


def nb_def(lakehouse_id: str | None) -> dict:
    meta = ('# META {"dependencies": {"lakehouse": {"default_lakehouse": "%s", "default_lakehouse_name": "shop_lh"}}}'
            % lakehouse_id) if lakehouse_id else "# META {}"
    return {"notebook-content.py": "# Fabric notebook source\n" + meta + "\ndf = spark.read.parquet('Files/in')\n"}


def tmdl(endpoint_id: str) -> dict:
    return {"definition/expressions.tmdl": f'expression DatabaseQuery =\n\tlet Source = Sql.Database("x.datawarehouse.fabric.'
                                           f'microsoft.com", "{endpoint_id}") in Source\n'}


def pbir(model_id: str) -> dict:
    return {"definition.pbir": json.dumps({"version": "4.0", "datasetReference": {"byConnection": {
        "connectionString": f"Data Source=powerbi://api.powerbi.com/v1.0/myorg/ws;semanticmodelid={model_id}"}}})}


def nightly(days: int = 20, hour: int = 2, minutes: int = 40, end: datetime = NOW, status="Completed", every_hours=None):
    """Job instances: one run a day at `hour` (or every `every_hours`), each `minutes` long, the newest first."""
    out = []
    t0 = end.replace(tzinfo=None, minute=0, second=0, microsecond=0)
    for d in range(days):
        for h in ([hour] if not every_hours else range(0, 24, every_hours)):
            s = (t0 - timedelta(days=d + 1)).replace(hour=h)
            if s >= t0:
                continue
            out.append({"id": f"run-{d}-{h}", "invokeType": "Scheduled", "status": status,
                        "startTimeUtc": s.strftime("%Y-%m-%dT%H:%M:%S.123Z"),
                        "endTimeUtc": (s + timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%S.456Z")})
    return sorted(out, key=lambda r: r["startTimeUtc"], reverse=True)


def refreshes(days: int = 20, hour: int = 5, minutes: int = 6, end: datetime = NOW, kind="Scheduled"):
    t0 = end.replace(tzinfo=None, minute=0, second=0, microsecond=0)
    out = []
    for d in range(days):
        s = (t0 - timedelta(days=d + 1)).replace(hour=hour)
        out.append({"refreshType": kind, "status": "Completed", "startTime": s.strftime("%Y-%m-%dT%H:%M:%S.1Z"),
                    "endTime": (s + timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%S.2Z")})
    return out


DAILY = [{"id": "sched-1", "enabled": True, "configuration": {"type": "Daily", "times": ["02:00"],
                                                               "localTimeZoneId": "UTC"}}]
HOURLY = [{"id": "sched-2", "enabled": True, "configuration": {"type": "Cron", "interval": 60}}]
REFRESH_DAILY = {"enabled": True, "days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
                 "times": ["05:00"], "localTimeZoneId": "UTC"}


class FakeReader:
    """The reads workspace_sweep asks for, from dicts; an exception value is raised; every call is recorded."""

    def __init__(self, items, schedules=None, runs=None, rschedules=None, rhistory=None, defs=None, lists=None):
        self._items, self.calls = items, []
        self._schedules, self._runs = schedules or {}, runs or {}
        self._rs, self._rh, self._defs, self._lists = rschedules or {}, rhistory or {}, defs or {}, lists or {}

    def _get(self, kind, table, item, default):
        self.calls.append((kind, item["displayName"]))
        v = table.get(item["id"], default)
        if isinstance(v, Exception):
            raise v
        return v

    def items(self):
        self.calls.append(("items", ""))
        return [dict(i) for i in self._items]

    def schedules(self, item):
        return self._get("schedules", self._schedules, item, [])

    def runs(self, item):
        return self._get("runs", self._runs, item, [])

    def refresh_schedule(self, model):
        return self._get("refresh_schedule", self._rs, model, {"enabled": False, "days": [], "times": []})

    def refreshes(self, model):
        return self._get("refreshes", self._rh, model, [])

    def definition(self, item):
        return self._get("definition", self._defs, item, {})

    def unused(self, lakehouse):
        return self._get("unused", self._lists, lakehouse, None)


def lonely_notebook(**extra) -> FakeReader:
    """A notebook on a daily schedule that writes to shop_lh, which nothing else in the workspace names."""
    kw = dict(items=[LH, EP, NB], schedules={NB["id"]: DAILY}, runs={NB["id"]: nightly()},
              defs={NB["id"]: nb_def(LH["id"])})
    kw.update(extra)
    return FakeReader(**kw)


def rules(out, key="findings"):
    return [f["rule"] for f in out[key]]


# ------------------------------------------------------------------ R3 ---------------------------------------------------

def test_a_schedule_that_writes_to_a_lakehouse_nothing_reads_is_r3():
    out = sw.workspace_sweep(lonely_notebook(), "shop_ws", 30, now=NOW)
    [f] = out["findings"]
    assert (f["rule"], f["class"], f["basis"], f["item"]["name"]) == ("R3", "B", "indication", "load_orders")
    ev = f["evidence"]
    assert ev["writes_to"] == ["shop_lh"] and ev["downstream"] == "nothing in this workspace"
    assert ev["schedules"] == [{"id": "sched-1", "enabled": True, "type": "Daily", "interval_minutes": 1440,
                                "times": ["02:00"], "weekdays": None, "time_zone": "UTC"}]
    assert ev["runs"]["runs"] == 20 and ev["runs"]["scheduled"] == 20 and ev["runs"]["run_minutes"] == 800.0
    assert ev["runs"]["median_minutes"] == 40.0 and ev["runs"]["cut"] is False
    assert f["frees"] == {"run_minutes": 800.0, "run_minutes_per_30_days": 800.0, "runs": 20,
                          "level": "load measured (run time, not CU)", "money": sw.NO_MONEY}
    assert "sched-1" in f["next_step"] and "changes nothing" in f["next_step"]
    assert out["read"]["statements_run"] == 0 and out["read"]["rest_reads"]["definition"] == 1
    assert out["money"] == sw.NO_MONEY and "kill" not in json.dumps(out).lower()
    assert sw.workspace_sweep(lonely_notebook(), "shop_ws", 30, now=NOW) == out          # same reads, same answer


def test_a_model_and_a_report_downstream_mean_no_r3_and_no_r2():
    r = lonely_notebook(items=[LH, EP, NB, SM, RP], defs={NB["id"]: nb_def(LH["id"]), SM["id"]: tmdl(EP["id"]),
                                                          RP["id"]: pbir(SM["id"])},
                        rschedules={SM["id"]: REFRESH_DAILY}, rhistory={SM["id"]: refreshes()})
    out = sw.workspace_sweep(r, "shop_ws", 30, now=NOW)
    assert out["findings"] == []
    assert out["summary"]["refreshes"] == 20 and out["summary"]["runs"] == 20


def test_only_an_unused_model_downstream_is_r3_and_r2():
    r = lonely_notebook(items=[LH, EP, NB, SM], defs={NB["id"]: nb_def(LH["id"]), SM["id"]: tmdl(EP["id"])},
                        rschedules={SM["id"]: REFRESH_DAILY}, rhistory={SM["id"]: refreshes()})
    out = sw.workspace_sweep(r, "shop_ws", 30, now=NOW)
    assert rules(out) == ["R3", "R2"]                         # class B before class C
    r3, r2 = out["findings"]
    assert r3["evidence"]["downstream"] == [{"name": "shop_model", "type": "SemanticModel", "rule": "R2"}]
    assert (r2["class"], r2["basis"]) == ("C", "indication")
    assert r2["evidence"]["refresh_schedule"]["interval_minutes"] == 1440 and r2["evidence"]["reports_bound"] == []
    assert r2["frees"]["refresh_minutes"] == 120.0 and "Scheduled refresh" in r2["next_step"]


def test_a_model_named_in_an_unused_list_is_r2_class_b_even_with_a_report():
    found = uo.Found(entries=[uo.Entry("shop_model", "", "model", "by hand", "nobody opens it", "unused.csv", 2)],
                     used=[{"file": "unused.csv", "rows": 1}])
    r = FakeReader(items=[LH, SM, RP], defs={RP["id"]: pbir(SM["id"])}, rschedules={SM["id"]: REFRESH_DAILY},
                   rhistory={SM["id"]: refreshes()}, lists={LH["id"]: found})
    [f] = sw.workspace_sweep(r, "shop_ws", 30, now=NOW)["findings"]
    assert (f["rule"], f["class"], f["basis"]) == ("R2", "B", "counted")
    assert f["evidence"]["unused_from"] == [{"lakehouse": "shop_lh", "file": "unused.csv", "row": 2,
                                             "source_tool": "by hand", "reason": "nobody opens it"}]
    assert f["evidence"]["reports_bound"] == ["shop_report"]


def test_a_model_refreshed_by_a_pipeline_says_where_to_look():
    r = FakeReader(items=[SM], rhistory={SM["id"]: refreshes(kind="ViaApi")})
    [f] = [x for x in sw.workspace_sweep(r, "shop_ws", 30, now=NOW)["findings"] if x["rule"] != "R5"]   # SW4: R5 as well
    assert f["rule"] == "R2" and "no refresh schedule of its own" in f["next_step"] and "ViaApi 20" in f["next_step"]


def test_a_pipeline_that_copies_is_not_judged():
    content = {"properties": {"activities": [{"name": "copy", "type": "Copy", "typeProperties": {}},
                                             {"name": "nb", "type": "TridentNotebook",
                                              "typeProperties": {"notebookId": NB["id"]}}]}}
    r = FakeReader(items=[LH, NB, PL], schedules={PL["id"]: DAILY}, runs={PL["id"]: nightly()},
                   defs={PL["id"]: {"pipeline-content.json": json.dumps(content)}, NB["id"]: nb_def(LH["id"])})
    out = sw.workspace_sweep(r, "shop_ws", 30, now=NOW)
    assert out["findings"] == []
    [nc] = [n for n in out["not_checked"] if isinstance(n, dict) and n["rule"] == "R3"]
    assert nc["items"] == [{"item": "nightly_copy", "type": "DataPipeline",
                            "why": "activities that write where Krusgraph does not read: Copy"}]


def test_a_pipeline_of_notebooks_is_judged_by_their_lakehouse_and_its_own_notebooks_are_not_readers():
    content = {"properties": {"activities": [{"name": "nb", "type": "TridentNotebook", "typeProperties": {"notebookId": NB["id"]}},
                                             {"name": "wait", "type": "Wait"}]}}
    r = FakeReader(items=[LH, EP, NB, PL], schedules={PL["id"]: DAILY}, runs={PL["id"]: nightly()},
                   defs={PL["id"]: {"pipeline-content.json": json.dumps(content)}, NB["id"]: nb_def(LH["id"])})
    [f] = sw.workspace_sweep(r, "shop_ws", 30, now=NOW)["findings"]
    assert f["rule"] == "R3" and f["item"]["name"] == "nightly_copy" and f["evidence"]["writes_to"] == ["shop_lh"]


def test_another_notebook_that_names_the_lakehouse_counts_as_a_reader():
    reader_nb = {"id": "bbbbbbbb-0000-0000-0000-000000000009", "type": "Notebook", "displayName": "report_prep"}
    r = lonely_notebook(items=[LH, EP, NB, reader_nb],
                        defs={NB["id"]: nb_def(LH["id"]), reader_nb["id"]: {"notebook-content.py": "spark.sql('SELECT * FROM shop_lh.orders')"}})
    assert sw.workspace_sweep(r, "shop_ws", 30, now=NOW)["findings"] == []


def test_a_definition_that_cannot_be_read_stops_the_rule_and_is_said():
    r = lonely_notebook(items=[LH, EP, NB, SM], defs={NB["id"]: nb_def(LH["id"]), SM["id"]: RuntimeError("boom")})
    out = sw.workspace_sweep(r, "shop_ws", 30, now=NOW)
    assert out["findings"] == []
    assert [n["read"] for n in out["not_read"]] == ["definition"] and out["not_read"][0]["item"] == "shop_model"
    [nc] = [n for n in out["not_checked"] if isinstance(n, dict) and n["rule"] == "R3"]
    assert "definitions not read: shop_model" in nc["items"][0]["why"]


def test_a_schedule_that_cannot_be_read_gives_no_finding():
    out = sw.workspace_sweep(lonely_notebook(schedules={NB["id"]: RuntimeError("HTTP 403")}), "shop_ws", 30, now=NOW)
    assert out["findings"] == [] and out["not_read"][0]["read"] == "schedules"


def test_a_switched_off_schedule_or_no_runs_is_not_r3():
    off = [{**DAILY[0], "enabled": False}]
    assert sw.workspace_sweep(lonely_notebook(schedules={NB["id"]: off}), "ws", 30, now=NOW)["findings"] == []
    assert sw.workspace_sweep(lonely_notebook(runs={NB["id"]: []}), "ws", 30, now=NOW)["findings"] == []


# ------------------------------------------------------------------ R7 ---------------------------------------------------

def test_names_like_a_test_or_a_copy():
    assert sw.name_marks("orders_test") == ["test"] and sw.name_marks("Copy of sales") == ["copy"]
    assert sw.name_marks("sales_old") == ["_old"] and sw.name_marks("shop_report (1)") == ["(1)"]
    assert sw.name_marks("tmp_lh") == ["tmp"]
    assert sw.name_marks("latest_sales") == [] and sw.name_marks("contest") == [] and sw.name_marks("old_orders") == []
    t_nb = {"id": "dddddddd-0000-0000-0000-000000000001", "type": "Notebook", "displayName": "orders_test"}
    t_sched = {"id": "dddddddd-0000-0000-0000-000000000002", "type": "Notebook", "displayName": "orders_copy"}
    t_rep = {"id": "dddddddd-0000-0000-0000-000000000003", "type": "Report", "displayName": "shop_report (1)"}
    t_ep = {"id": "dddddddd-0000-0000-0000-000000000004", "type": "SQLEndpoint", "displayName": "tmp_lh"}
    r = FakeReader(items=[t_nb, t_sched, t_rep, t_ep], schedules={t_sched["id"]: DAILY})
    out = sw.workspace_sweep(r, "ws", 30, now=NOW)
    [f] = [x for x in out["findings"] if x["rule"] != "R5"]                    # SW4: nothing ran, so R5 as well
    assert (f["rule"], f["class"], f["basis"]) == ("R7", "D", "indication")
    assert [(i["name"], i["matches"], i["schedule"]) for i in f["items"]] == [
        ("orders_test", ["test"], "none enabled"), ("shop_report (1)", ["(1)"], "not read for this item type")]
    assert "never deletes" in f["next_step"]


# ------------------------------------------------------------------ C2, C3, C7 ---------------------------------------------

def test_runs_that_fill_the_interval_are_c2():
    r = lonely_notebook(schedules={NB["id"]: HOURLY}, runs={NB["id"]: nightly(days=3, minutes=55, every_hours=1)})
    [c2] = [t for t in sw.workspace_sweep(r, "ws", 30, now=NOW)["tips"] if t["rule"] == "C2"]
    assert c2["items"] == [{"name": "load_orders", "type": "Notebook", "median_minutes": 55.0, "interval_minutes": 60,
                            "completed_runs": 72}]
    quick = lonely_notebook(schedules={NB["id"]: HOURLY}, runs={NB["id"]: nightly(days=3, minutes=20, every_hours=1)})
    assert "C2" not in rules(sw.workspace_sweep(quick, "ws", 30, now=NOW), "tips")


def test_failed_and_capacity_limited_runs_are_c3():
    runs = nightly(days=5)
    runs[0] = {**runs[0], "status": "Failed", "failureReason": {"errorCode": "CapacityLimitExceeded",
                                                              "message": "Capacity level limit exceeded for the job"}}
    runs[1] = {**runs[1], "status": "Failed", "failureReason": {"message": "No module named 'foo'"}}
    [c3] = [t for t in sw.workspace_sweep(lonely_notebook(runs={NB["id"]: runs}), "ws", 30, now=NOW)["tips"] if t["rule"] == "C3"]
    assert c3["items"] == [{"name": "load_orders", "type": "Notebook", "failed": 2, "of": 5, "capacity_limit": 1,
                            "hours_utc": [2]}]
    assert c3["says"].startswith("2 failed run(s)") and "heuristic" in c3["classified"]


def test_hours_when_nothing_runs_are_c7():
    r = lonely_notebook(items=[LH, EP, NB, SM], defs={NB["id"]: nb_def(LH["id"]), SM["id"]: tmdl(EP["id"])},
                        runs={NB["id"]: nightly(days=40)}, rhistory={SM["id"]: refreshes(days=40)})
    out = sw.workspace_sweep(r, "ws", 30, now=NOW)
    [c7] = [t for t in out["tips"] if t["rule"] == "C7"]
    assert c7["idle_hours_utc"] == ["03:00-05:00", "06:00-02:00"]  # runs 02:00-02:40 and refreshes 05:00-05:06
    assert c7["runs_by_hour_utc"][2] == 29 and c7["runs_by_hour_utc"][3] == 0 and c7["runs_by_hour_utc"][4] == 0
    assert sw._hour_ranges([3, 4]) == ["03:00-05:00"] and sw._hour_ranges([22, 23, 0]) == ["22:00-01:00"]
    assert "never the decision" in c7["use"] and "between" in c7["says"]


def test_c7_needs_fourteen_days_and_every_run():
    short = sw.workspace_sweep(lonely_notebook(), "ws", 7, now=NOW)
    assert not [t for t in short["tips"] if t["rule"] == "C7"]
    assert {"rule": "C7", "why": "it needs 14 days; the window has 7."} in short["not_checked"]
    many = nightly(days=10, every_hours=2)[:100]                    # Fabric's limit: the oldest runs are gone
    cut = sw.workspace_sweep(lonely_notebook(runs={NB["id"]: many}), "ws", 30, now=NOW)
    [why] = [n["why"] for n in cut["not_checked"] if isinstance(n, dict) and n["rule"] == "C7"]
    assert "beyond Fabric's last 100" in why and "load_orders" in why


def test_an_empty_workspace_says_nothing_ran():
    out = sw.workspace_sweep(FakeReader(items=[LH]), "ws", 30, now=NOW)
    assert out["findings"] == [] and out["summary"]["runs"] == 0
    [c7] = out["tips"]
    assert c7["idle_hours_utc"] == ["00:00-24:00"] and "Nothing Krusgraph can see ran" in c7["says"]


# ------------------------------------------------------------------ C1 ---------------------------------------------------

def health_rows(runs: int = 20, new_every: int = 10, sources=("dbo.orders", "dbo.customers")):
    """A daily check run at 03:00 per day; the sources were last written 2 hours before every `new_every`-th run."""
    rows = []
    for k in range(runs):
        at = datetime(2026, 11, 10, 3, 0) + timedelta(days=k)
        for s in sources:
            minutes = 120 if k % new_every == 0 else 120 + 1440 * (k % new_every)
            rows.append({"PLAN_ID": "plan-abc123", "run_id": f"r{k}", "checked_at": at, "object": s, "count": minutes})
    return rows


class FakeHealth:
    def __init__(self, exists=True, rows=None):
        self.exists, self.rows, self.statements = exists, rows or [], []

    def __call__(self, sql):
        self.statements.append(sql)
        if sql.startswith("SELECT TABLE_SCHEMA"):
            return [{"TABLE_SCHEMA": "krusgraph", "TABLE_NAME": "health"}] if self.exists else []
        assert "FROM [krusgraph].[health]" in sql
        return self.rows


def test_c1_counts_runs_that_found_new_source_data():
    fake = FakeHealth(rows=health_rows())
    got = sw.c1(fake, LH, 30, now=NOW)
    assert got["statements_run"] == 2 == len(fake.statements)
    [p] = got["plans"]
    assert (p["runs"], p["compared"], p["found_new_data"], p["sources"]) == (20, 19, 1, 2)
    [f] = got["findings"]
    assert (f["rule"], f["via"], f["class"], f["basis"]) == ("R3", "C1", "B", "counted")
    assert f["says"] == "The pipeline's check ran 20 times in 30 days. The source tables had new data before 1 of the 19 runs compared."
    for sql in fake.statements:
        assert sql.startswith("SELECT ") and " INSERT " not in sql.upper() and " DELETE " not in sql.upper()


def test_c1_holds_only_below_one_in_four_and_needs_a_table_and_fourteen_days():
    assert sw.c1(FakeHealth(rows=health_rows(new_every=2)), LH, 30, now=NOW)["findings"] == []
    none = sw.c1(FakeHealth(exists=False), LH, 30, now=NOW)
    assert none["statements_run"] == 1 and none["findings"] == [] and "No krusgraph.health" in none["note"]
    short = sw.c1(FakeHealth(rows=health_rows()), LH, 7, now=NOW)
    assert short["findings"] == [] and "14 days" in short["note"]


# ------------------------------------------------------------------ the list's model rows --------------------------------

def test_an_unused_list_may_name_a_whole_model_and_a_plan_ignores_it():
    raw = b"table,column_or_measure,kind,source_tool,reason\nshop_model,,model,by hand,nobody opens it\norders,note,column,,\n"
    entries, skipped, why = uo.parse("unused.csv", raw)
    assert why is None and skipped == [] and [(e.table, e.kind) for e in entries] == [("shop_model", "model"), ("orders", "column")]
    only_models = uo.Found(entries=[entries[0]], used=[{"file": "unused.csv", "rows": 1}])
    plan = object()
    assert uo.apply(plan, only_models, None) is plan                 # nothing for a plan: returned unchanged


# ------------------------------------------------------------------ the tool -------------------------------------------------

@pytest.fixture()
def hosted(monkeypatch):
    monkeypatch.setattr(server, "_headers", lambda ctx: {"Authorization": "Bearer x"})
    monkeypatch.setattr(server, "_workspace_id", lambda workspace, headers: "ws-1")
    monkeypatch.setattr(server, "_powerbi_headers", lambda ctx: {"Authorization": "Bearer pbi"})
    return monkeypatch


def test_the_workspace_pass_reads_with_gets_and_get_definition_only(hosted):
    now = datetime.now(timezone.utc)
    calls = []

    class Resp:
        def __init__(self, body):
            self.body, self.status_code = body, 200

        def raise_for_status(self):
            pass

        def json(self):
            return self.body

    def send(method, url, headers, *, write, **kw):
        calls.append((method, write, url))
        if url.endswith("/schedules"):
            return Resp({"value": DAILY})
        if url.endswith("/jobs/instances"):
            return Resp({"value": nightly(end=now)})
        if url.endswith("/refreshSchedule"):
            return Resp(REFRESH_DAILY)
        return Resp({"value": refreshes(end=now)})

    import importlib
    deploy = importlib.import_module("fabric_backend.deploy")     # the module (the package also exports a function named deploy)
    hosted.setattr(deploy, "send", send)
    hosted.setattr(server, "_workspace_items", lambda ws, headers: [LH, EP, NB, SM])
    defs = {NB["id"]: nb_def(LH["id"]), SM["id"]: tmdl(EP["id"])}
    hosted.setattr(server, "_item_definition_parts", lambda ws, route, item_id, headers, fmt=None:
                   calls.append(("getDefinition", route, fmt)) or defs[item_id])
    hosted.setattr(server, "_lakehouse_unused", lambda ws, item, ctx: None)
    sql = FakeHealth(exists=False)                                   # SW4: the pass asks Query Insights too; none here
    sql.close = lambda: None
    hosted.setattr(server, "_resolve_source", lambda ws, source, headers: {**LH, "sql_host": "x", "sql_db": "shop_lh"})
    hosted.setattr(server.auth, "sql", lambda ctx: "t")
    hosted.setattr(server, "_execute_factory", lambda item, token: (lambda q: [] if "queryinsights" in q else sql(q)))
    out = json.loads(server.cost_sweep("shop_ws"))
    assert rules(out) == ["R3", "R2", "R5"] and out["workspace"] == {"name": "shop_ws", "items": 4}   # SW4: R5 too
    assert out["read"]["statements_run"] == 3 and out["read"]["endpoints_queried"] == ["shop_lh"]
    assert all(c[0] == "getDefinition" or (c[0] == "get" and c[1] is False) for c in calls)
    assert ("getDefinition", "semanticModels", "TMDL") in calls and ("getDefinition", "notebooks", None) in calls
    assert any(u.endswith(f"/items/{NB['id']}/jobs/RunNotebook/schedules") for _, _, u in calls if isinstance(u, str))
    assert any("refreshes?$top=100" in u for _, _, u in calls if isinstance(u, str))
    assert "nothing was changed" in out["note"]


def test_a_lakehouse_source_adds_c1_and_counts_its_statements(hosted):
    class Both(FakeHealth):
        def __call__(self, sql):
            if "queryinsights" in sql:
                self.statements.append(sql)
                return []
            return super().__call__(sql)

        def close(self):
            self.closed = True

    rows = health_rows()
    today = datetime.now(timezone.utc).replace(tzinfo=None)
    for r in rows:                                               # move the runs into the real clock's window
        r["checked_at"] = r["checked_at"] + (today - datetime(2026, 12, 1))
    fake = Both(rows=rows)
    hosted.setattr(server, "_resolve_source", lambda ws, source, headers: {**LH, "sql_host": "x", "sql_db": "shop_lh"})
    hosted.setattr(server.auth, "sql", lambda ctx: "t")
    hosted.setattr(server, "_execute_factory", lambda item, token: fake)
    out = json.loads(server.cost_sweep("shop_ws", "shop_lh"))
    assert out["read"]["statements_run"] == 4 == len(fake.statements) and "4 statements" in out["read"]["note"]
    assert [f.get("via") for f in out["findings"]] == ["C1"] and out["c1"]["plans"][0]["plan_id"] == "plan-abc123"
    assert fake.closed
