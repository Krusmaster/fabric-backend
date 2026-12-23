"""Round LIVE-A (22 December 2026): tools/live_a.py, the founder-run live test of cost_sweep, sweep_apply, the caretaker,
the drift monitor and product_life's retire, with Fabric and Power BI faked (FakeFabric answers the documented shapes;
nothing reaches the network); and the module fixes of the round's audit: sweep_apply keeps a notebook schedule's
executionData, Run On Demand puts the job type in the path, a deleted item's result carries the documented recover call,
and the public text says precisely what Krusgraph deletes."""
from __future__ import annotations

import base64
import copy
import importlib.util
import json
import pathlib
import re

import pytest

from fabric_backend import product_life as life, sweep_apply as sa

ROOT = pathlib.Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("live_a", ROOT / "tools" / "live_a.py")
live_a = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(live_a)

WS = "0f0f0f0f-0000-0000-0000-00000000000a"
OTHER = "0f0f0f0f-0000-0000-0000-00000000000b"
F = "https://api.fabric.microsoft.com/v1"
P = "https://api.powerbi.com/v1.0/myorg"
MARK = "[Krusgraph plan plan-0a1b2c, schema shop (sha256:0f0f0f), 3 links]"
LH = {"id": "aaaaaaaa-0000-0000-0000-000000000001", "type": "Lakehouse", "displayName": "shop_lh", "description": ""}
NB = {"id": "bbbbbbbb-0000-0000-0000-000000000001", "type": "Notebook", "displayName": "shop_silver", "description": MARK}
PL = {"id": "bbbbbbbb-0000-0000-0000-000000000002", "type": "DataPipeline", "displayName": "pipeline_shop", "description": MARK}
SM = {"id": "cccccccc-0000-0000-0000-000000000001", "type": "SemanticModel", "displayName": "shop_model", "description": MARK}
BARE = {"id": "cccccccc-0000-0000-0000-000000000002", "type": "Report", "displayName": "shop_report", "description": "no marker"}
MON = {"id": "bbbbbbbb-0000-0000-0000-000000000003", "type": "DataPipeline", "displayName": "drift_monitor_shop_nightly",
       "description": "Krusgraph drift monitor for shop_lh.shop: runs the monitor notebook"}
MODEL = {"id": "dddddddd-0000-0000-0000-000000000001", "type": "Org.Krusgraph.Model", "displayName": "Shop product", "description": ""}
S_PL = "eeeeeeee-0000-0000-0000-000000000001"
S_NB = "eeeeeeee-0000-0000-0000-000000000002"
HOURLY = {"type": "Cron", "interval": 60, "startDateTime": "2026-11-01T06:00:00", "endDateTime": "2036-11-01T23:59:00",
          "localTimeZoneId": "UTC"}
EXEC = {"parameters": {"day": "monday"}}
PLAN = {"plan_id": "plan-0a1b2c"}
OUTPUTS = {"created": [{**{k: x[k] for k in ("id", "type")}, "name": x["displayName"], "workspace": WS, "output": o, "plan": PLAN}
                       for x, o in ((NB, "silver_notebook"), (PL, "pipeline"), (SM, "semantic_model"), (BARE, "report"),
                                    (LH, "lakehouse"))],
           "pipeline_jobs": {"schedules": [{"id": S_PL, "pipeline_id": PL["id"], "every": "1 hour"}]}}
SECRET = "eyJhbGciOiJub25lIn0." + base64.urlsafe_b64encode(json.dumps(
    {"scp": "Workspace.Read.All Item.Read.All Item.ReadWrite.All DataPipeline.ReadWrite.All DataPipeline.Execute.All "
            "Item.Execute.All Dataset.Read.All Dataset.ReadWrite.All", "tid": "tenant-alpha", "name": "Alpha Tester"}
).encode()).decode().rstrip("=") + ".sig"


class Resp:
    def __init__(self, status, body=None, headers=None):
        self.status_code, self._body, self.headers = status, body, headers or {}
        self.text = json.dumps(body) if body is not None else ""

    def json(self):
        return copy.deepcopy(self._body)

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


def b64(obj) -> str:
    return base64.b64encode(json.dumps(obj).encode()).decode()


class FakeFabric:
    """The demo workspace as Fabric and Power BI answer it: items, schedules on both routes, runs, refresh schedules,
    definitions, deletes into the recoverable items, recover as a long-running operation. Every call recorded."""

    def __init__(self):
        self.items = {x["id"]: dict(x) for x in (LH, NB, PL, SM, BARE, MON, MODEL)}
        self.schedules = {PL["id"]: {S_PL: {"id": S_PL, "enabled": True, "configuration": dict(HOURLY)}},
                          NB["id"]: {S_NB: {"id": S_NB, "enabled": True, "configuration": dict(HOURLY), "executionData": EXEC}},
                          MON["id"]: {}}
        self.refresh = {"enabled": True, "days": ["Monday"], "times": ["05:00"], "localTimeZoneId": "UTC",
                        "notifyOption": "NoNotification"}
        self.recoverable, self.ops, self.calls, self.n = {}, {}, [], 0

    def __call__(self, method, url, json=None):
        self.calls.append((method, url, copy.deepcopy(json)))
        u = url.split("?")[0]
        if u == f"{F}/workspaces" and method == "get":
            return Resp(200, {"value": [{"id": WS, "displayName": "demo_ws"}, {"id": OTHER, "displayName": "other_ws"}]})
        if u == f"{F}/workspaces/{WS}" and method == "get":
            return Resp(200, {"id": WS, "displayName": "demo_ws"})
        if u == f"{F}/workspaces/{WS}/items" and method == "get":
            return Resp(200, {"value": list(self.items.values())})
        if u == f"{F}/workspaces/{WS}/kqlDatabases" or u == f"{F}/workspaces/{WS}/roleAssignments":
            return Resp(200, {"value": [{"principal": {"displayName": "Alpha Tester", "type": "User"}, "role": "Admin"}]
                              if u.endswith("roleAssignments") else []})
        m = re.match(rf"^{F}/workspaces/{WS}/(?:items/([\w-]+)/jobs/(Pipeline|RunNotebook)|dataPipelines/([\w-]+)/jobs/execute)"
                     r"/schedules(?:/([\w-]+))?$", u)
        if m:
            iid = m.group(1) or m.group(3)
            store = self.schedules.setdefault(iid, {})
            sid = m.group(4)
            if method == "get":
                if sid:
                    return Resp(200, store[sid]) if sid in store else Resp(404, {"errorCode": "EntityNotFound"})
                return Resp(200, {"value": list(store.values())})
            if method == "patch":
                body = {k: v for k, v in json.items()}
                store[sid] = {"id": sid, **body, "owner": {"type": "User"}}
                return Resp(200, store[sid])
            if method == "delete":
                return Resp(200 if store.pop(sid, None) else 404, {})
            if method == "post":
                self.n += 1
                new = f"ffffffff-0000-0000-0000-{self.n:012d}"
                store[new] = {"id": new, **json}
                return Resp(201, store[new])
        m = re.match(rf"^{F}/workspaces/{WS}/items/([\w-]+)/jobs/instances$", u)
        if m and method == "get":
            return Resp(200, {"value": [{"id": "11111111-0000-0000-0000-000000000001", "status": "Completed",
                                         "invokeType": "Scheduled", "startTimeUtc": "2026-12-21T01:00:00Z",
                                         "endTimeUtc": "2026-12-21T01:05:00Z"}]})
        m = re.match(rf"^{F}/workspaces/{WS}/[\w]+/([\w-]+)/getDefinition$", u)
        if m and method == "post":
            parts = [{"path": "outputs.json", "payload": b64(OUTPUTS)}] if m.group(1) == MODEL["id"] else \
                [{"path": "notebook-content.py", "payload": b64({"x": 1})}]
            return Resp(200, {"definition": {"parts": parts}})
        m = re.match(rf"^{F}/workspaces/{WS}/items/([\w-]+)$", u)
        if m and method == "delete":
            it = self.items.pop(m.group(1), None)
            if it:
                self.recoverable[it["id"]] = it
            return Resp(200 if it else 404, {})
        m = re.match(rf"^{F}/workspaces/{WS}/recoverableItems/([\w-]+)/recover$", u)
        if m and method == "post":
            self.items[m.group(1)] = self.recoverable.pop(m.group(1))
            self.ops["op-1"] = "Succeeded"
            return Resp(202, None, {"x-ms-operation-id": "22222222-0000-0000-0000-000000000001", "Retry-After": "0"})
        if u == f"{F}/operations/22222222-0000-0000-0000-000000000001":
            return Resp(200, {"status": "Succeeded"})
        if u == f"{P}/groups/{WS}/datasets/{SM['id']}/refreshSchedule":
            if method == "get":
                return Resp(200, dict(self.refresh))
            self.refresh.update(json["value"])
            return Resp(200, {})
        if u == f"{P}/groups/{WS}/datasets/{SM['id']}/refreshes":
            return Resp(200, {"value": [{"refreshType": "Scheduled", "status": "Completed", "startTime": "2026-12-21T05:00:00Z",
                                         "endTime": "2026-12-21T05:02:00Z"}]})
        return Resp(404, {"errorCode": "NotFound", "url": u})

    def changes(self):
        return [(m, u) for m, u, _ in self.calls if m != "get" and not u.endswith("/getDefinition")]


def tokens():
    return live_a.Tokens(lambda kind: SECRET, "tenant-alpha")


def go(tmp_path, fake, *args, answers=()):
    said = list(answers)
    code = live_a.main(["--workspace", "demo_ws", "--out", str(tmp_path), *args], send=fake, tokens=tokens(),
                       ask=lambda prompt: said.pop(0) if said else "", sleep=lambda s: None)
    return code, (tmp_path / "report.md").read_text(encoding="utf-8")


# ------------------------------------------------------------------ the guard ---------------------------------------

def test_the_guard_keeps_to_the_named_workspace_and_to_reads():
    g = live_a.Guard(WS)
    g.check("GET", f"{F}/workspaces/{WS}/items")
    g.check("POST", f"{F}/workspaces/{WS}/notebooks/{NB['id']}/getDefinition")
    g.check("GET", f"{F}/operations/22222222-0000-0000-0000-000000000001/result")
    g.check("GET", f"{P}/groups/{WS}/datasets/{SM['id']}/refreshes")
    g.check("POST", "https://login.microsoftonline.com/organizations/oauth2/v2.0/token")
    for method, url in (("GET", f"{F}/workspaces/{OTHER}/items"), ("GET", f"{P}/groups/{OTHER}/datasets"),
                        ("DELETE", f"{F}/workspaces/{WS}/items/{NB['id']}"), ("PATCH", f"{P}/groups/{WS}/datasets/{SM['id']}/refreshSchedule"),
                        ("GET", "https://example.com/x"), ("GET", f"{F}/capacities"),
                        ("POST", f"{F}/workspaces/{WS}/items/{PL['id']}/jobs/Pipeline/instances")):
        with pytest.raises(live_a.Refused):
            g.check(method, url)
    g.allow("DELETE", f"{F}/workspaces/{WS}/items/{NB['id']}")
    g.check("DELETE", f"{F}/workspaces/{WS}/items/{NB['id']}")
    with pytest.raises(live_a.Refused):                                   # only that exact request
        g.check("DELETE", f"{F}/workspaces/{WS}/items/{PL['id']}")
    g.disallow()
    with pytest.raises(live_a.Refused):
        g.check("DELETE", f"{F}/workspaces/{WS}/items/{NB['id']}")


def test_a_workspace_named_twice_or_not_at_all_stops_the_run(tmp_path):
    fake = FakeFabric()
    assert live_a.main(["--workspace", "nope", "--out", str(tmp_path)], send=fake, tokens=tokens()) == 2
    assert fake.changes() == []


# ------------------------------------------------------------------ read-only ---------------------------------------

def test_the_default_run_only_reads_and_writes_a_report(tmp_path, monkeypatch):
    from fabric_backend import guided_care, server
    seen = {}

    def find(tok, sid):
        seen["workspaces"] = server._workspaces({})
        return [{"id": "p-1", "name": "Shop product"}]
    monkeypatch.setattr(guided_care, "find_products", find)
    monkeypatch.setattr(guided_care, "report", lambda tok, sid, pid: {
        "say": "Shop product: the last run failed.", "actions": [{"act": "update_build", "label": "Update the build in place"}],
        "sections": [{"title": "Pipeline runs", "state": "bad", "lines": ["Failed: Table or view not found"]}]})
    real = server._workspaces
    fake = FakeFabric()
    code, md = go(tmp_path, fake)
    assert fake.changes() == []                                            # nothing but reads
    assert server._workspaces is real and seen["workspaces"] == [{"id": WS, "name": "demo_ws", "displayName": "demo_ws"}]
    assert not any(OTHER in u for _, u, _ in fake.calls)
    for title in ("Token and scopes", "cost_sweep (read-only)", "Caretaker report (read-only)", "Drift monitor (read-only)",
                  "Retire (read-only: status, dry runs, leftovers)"):
        assert f"## {title}" in md, title
    assert "the same ids" in md and "Update the build in place" in md and "drift_monitor_shop_nightly" in md
    assert "refused: shop_report: not built by Krusgraph (no plan marker), left as it is" in md
    assert "Lakehouse" in md and "never deletes a Lakehouse" in md                # data is refused in the dry run
    assert "## Changes sent\n\n- none" in md and SECRET not in md
    calls = json.loads((tmp_path / "calls.json").read_text())
    assert calls and all("Authorization" not in json.dumps(c) and SECRET not in json.dumps(c) for c in calls)
    assert code == 0


def test_the_audit_table_says_what_the_hosted_app_lacks():
    rows = live_a.audit_rows(None)
    by = {(r["part"], r["method"], r["path"]): r for r in rows}
    assert by[("sweep_apply", "PATCH", "Power BI /groups/{ws}/datasets/{id}/refreshSchedule")]["app_has"] == "no"
    assert by[("sweep_apply", "PATCH", "/v1/workspaces/{ws}/items/{id}/jobs/RunNotebook/schedules/{sid}")]["app_has"] == "no"
    assert by[("sweep_apply", "PATCH", "/v1/workspaces/{ws}/dataPipelines/{id}/jobs/execute/schedules/{sid}")]["app_has"].startswith("optional")
    assert all(r["learn"] for r in rows) and {r["part"] for r in rows} == {"cost_sweep", "sweep_apply", "caretaker",
                                                                         "drift_monitor", "retire"}
    page = (ROOT / "docs" / "LIVE-TEST.md").read_text(encoding="utf-8")
    live = page[page.index("## LIVE-A"):]
    for r in rows:
        assert r["learn"].split(" (")[0].split(";")[0] in live, r["learn"]


# ------------------------------------------------------------------ writes, each with its undo ----------------------

def test_apply_switches_off_keeps_the_receipt_and_switches_back_on(tmp_path):
    fake = FakeFabric()
    code, md = go(tmp_path, fake, "--steps", "", "--write", "apply", "--target", f"{PL['id']}/{S_PL}",
                  answers=["switch off pipeline_shop"])
    url = f"{F}/workspaces/{WS}/dataPipelines/{PL['id']}/jobs/execute/schedules/{S_PL}"
    assert fake.changes() == [("patch", url), ("patch", url)]
    patches = [j for m, u, j in fake.calls if m == "patch"]
    assert patches == [{"enabled": False, "configuration": HOURLY}, {"enabled": True, "configuration": HOURLY}]
    assert fake.schedules[PL["id"]][S_PL]["enabled"] is True
    assert "## sweep_apply: off, receipt, back on: PASS" in md and len(list(tmp_path.glob("receipt-*.json"))) == 2
    assert code == 0


def test_apply_without_the_typed_words_sends_nothing(tmp_path):
    fake = FakeFabric()
    _, md = go(tmp_path, fake, "--steps", "", "--write", "apply", "--target", f"{PL['id']}/{S_PL}", answers=["yes"])
    assert fake.changes() == [] and "not confirmed; nothing sent" in md and not list(tmp_path.glob("receipt-*.json"))


def test_a_write_step_not_named_with_write_never_runs(tmp_path):
    fake = FakeFabric()
    go(tmp_path, fake, "--steps", "sweep", "--target", f"{PL['id']}/{S_PL}", answers=["switch off pipeline_shop"])
    assert fake.changes() == []


def test_retire_soft_removes_krusgraphs_schedule_and_creates_it_again(tmp_path):
    fake = FakeFabric()
    code, md = go(tmp_path, fake, "--steps", "", "--write", "retire-soft", "--model", "Shop product",
                  answers=["remove schedules of Shop product"])
    base = f"{F}/workspaces/{WS}/dataPipelines/{PL['id']}/jobs/execute/schedules"
    assert fake.changes() == [("delete", f"{base}/{S_PL}"), ("post", base)]
    [again] = fake.schedules[PL["id"]].values()
    assert again["configuration"] == HOURLY and again["enabled"] is True and again["id"] != S_PL
    assert fake.schedules[NB["id"]][S_NB]["enabled"] is True                 # a schedule Krusgraph did not record stays
    assert ": PASS" in md.split("## Retire soft")[1].split("\n")[0] and code == 0


def test_retire_delete_refuses_an_item_without_the_marker(tmp_path):
    fake = FakeFabric()
    code, md = go(tmp_path, fake, "--steps", "", "--write", "retire-delete", "--model", "Shop product", "--item", BARE["id"],
                  answers=["delete shop_report", "Shop product"])
    assert fake.changes() == [] and "carries no Krusgraph plan marker" in md and code == 1


def test_retire_delete_refuses_where_data_lives(tmp_path):
    fake = FakeFabric()
    _, md = go(tmp_path, fake, "--steps", "", "--write", "retire-delete", "--model", "Shop product", "--item", LH["id"],
               answers=["delete shop_lh", "Shop product"])
    assert fake.changes() == [] and "Krusgraph never deletes one" in md


def test_retire_delete_soft_deletes_one_marked_item_and_recovers_it(tmp_path):
    fake = FakeFabric()
    code, md = go(tmp_path, fake, "--steps", "", "--write", "retire-delete", "--model", "Shop product", "--item", SM["id"],
                  answers=["delete shop_model", "Shop product"])
    assert fake.changes() == [("delete", f"{F}/workspaces/{WS}/items/{SM['id']}"),
                              ("post", f"{F}/workspaces/{WS}/recoverableItems/{SM['id']}/recover")]
    assert not any("hardDelete" in u for _, u, _ in fake.calls) and SM["id"] in fake.items
    assert "listed again with the same id: yes" in md and code == 0


def test_retire_delete_needs_the_product_name_typed_too(tmp_path):
    fake = FakeFabric()
    _, md = go(tmp_path, fake, "--steps", "", "--write", "retire-delete", "--model", "Shop product", "--item", SM["id"],
               answers=["delete shop_model", "shop"])
    assert fake.changes() == [] and "Refused by product_life" in md


# ------------------------------------------------------------------ the module fixes ---------------------------------

def test_sweep_apply_sends_a_notebook_schedules_execution_data_back_unchanged():
    fake = FakeFabric()
    items = list(fake.items.values())
    target = f"{NB['id']}/{S_NB}"
    dry = sa.run(fake, fake, WS, items, switch_off=[target], scopes={})
    row = dry["items"][0]
    assert row["request"]["body"] == {"enabled": False, "configuration": HOURLY, "executionData": EXEC}
    off = sa.run(fake, fake, WS, items, switch_off=[target], dry_run=False, confirmed=[row["confirm"]], scopes={})
    rec = off["items"][0]["receipt"]
    assert rec["previous"]["executionData"] == EXEC and rec["verified"] is True
    back = sa.run(fake, fake, WS, items, switch_on=[rec], scopes={})["items"][0]
    on = sa.run(fake, fake, WS, items, switch_on=[rec], dry_run=False, confirmed=[back["confirm"]], scopes={})
    assert on["items"][0]["status"] == "switched_on" and fake.schedules[NB["id"]][S_NB]["executionData"] == EXEC
    assert "deletes no schedule and no item" in sa.NEVER


def test_a_deleted_items_result_carries_the_documented_recover_call():
    fake = FakeFabric()
    listings = {WS: dict(fake.items)}
    req = {"outputs": OUTPUTS, "product": "Shop product", "workspace": WS, "scope": "delete", "items": [SM["id"]], "dry_run": True}
    dry = life.retire(fake, req, listings)
    got = life.retire(fake, {**req, "dry_run": False, "confirm": dry["confirm"], "typed_name": "Shop product"}, listings)
    [res] = got["results"]
    assert res["undo"]["url"] == f"{F}/workspaces/{WS}/recoverableItems/{SM['id']}/recover"
    assert res["undo"]["method"] == "POST" and res["undo"]["doc"] == life.RECOVER_DOC
    assert ("post", res["undo"]["url"]) not in fake.changes()                # said, never sent by the product


def test_retire_needs_the_plan_marker_as_well_as_outputs_json():
    """The founder's decision (22 December 2026): outputs.json AND the marker; the dry run names what it skips."""
    fake = FakeFabric()
    listings = {WS: dict(fake.items)}
    req = {"outputs": OUTPUTS, "product": "Shop product", "workspace": WS, "scope": "delete", "dry_run": True}
    dry = life.retire(fake, req, listings)
    assert BARE["id"] not in {x["id"] for x in dry["items"]}
    [skip] = [x for x in dry["refused"] if x["id"] == BARE["id"]]
    assert skip["why"] == "not built by Krusgraph (no plan marker), left as it is" == life.NO_MARK and skip["no_marker"]
    assert {x["id"] for x in dry["items"]} == {NB["id"], PL["id"], SM["id"]}                 # the marked ones
    assert any(x["id"] == LH["id"] and "never deletes a Lakehouse" in x["why"] for x in dry["refused"])
    got = life.retire(fake, {**req, "dry_run": False, "confirm": dry["confirm"], "typed_name": "Shop product"}, listings)
    assert {x["id"] for x in got["results"] if x["result"] == "deleted"} == {NB["id"], PL["id"], SM["id"]}
    assert BARE["id"] in fake.items and LH["id"] in fake.items
    assert ("delete", f"{F}/workspaces/{WS}/items/{BARE['id']}") not in fake.changes()
    # one item asked for by id, without the marker: refused, nothing sent
    one = life.retire(fake, {**req, "items": [BARE["id"]]}, {WS: dict(fake.items)})
    assert one["items"] == [] and one["confirm"] is None and one["refused"][0]["why"] == life.NO_MARK


def test_retire_soft_leaves_the_schedules_of_a_pipeline_without_the_marker():
    fake = FakeFabric()
    fake.items[PL["id"]]["description"] = "a pipeline someone renamed into outputs.json"
    req = {"outputs": OUTPUTS, "product": "Shop product", "workspace": WS, "scope": "soft", "dry_run": True}
    dry = life.retire(fake, req, {WS: dict(fake.items)})
    assert dry["steps"] == [] and dry["confirm"] is None
    assert any(x["id"] == PL["id"] and x["why"] == life.NO_MARK for x in dry["refused"])


def test_the_public_text_says_precisely_what_is_deleted():
    sentence = "The MCP tools never delete."
    for rel in ("docs/COST-SWEEP.md",):
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert "Krusgraph never deletes an item." not in text and sentence in text
        assert "soft-delete only items Krusgraph built" in text and "Data is never deleted" in text
    for rel in ("fabric_backend/sweep_readers.py", "fabric_backend/sweep_apply.py", "docs/LIVE-TEST-SAP.md",
                "fabric_backend/page_templates/start.html", "fabric_backend/start_guide.py"):
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert "Krusgraph never deletes an item." not in text and "Krusgraph never deletes a schedule" not in text, rel
        assert "and Krusgraph never delete an item" not in text and "It never deletes an item" not in text, rel
