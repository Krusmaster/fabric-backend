"""Round ARCH1: the Archive step between Turn off and Delete from Fabric (fabric_backend/archive.py, behind KRUSGRAPH_ARCHIVE).

A fake Fabric workspace that keeps state: items with a folder each, folders, and Job Scheduler schedules. Checked: Turn
off (retire scope soft) is unchanged; the dry run only reads; the real call sends exactly the calls the dry run
announced; Restore round-trips (folder and schedules as before, read back from Fabric); an item without Krusgraph's plan
marker and a data item are refused; a folders API that does not answer gives a clear message; the route is off unless
the switch is on."""
from __future__ import annotations

import base64
import copy

import pytest

from fabric_backend import archive as A, product_life as life, sweep_apply as sw

F = life.FABRIC
WS = "0f0f0f0f-0000-4000-8000-000000000001"
PLAN = "plan-0123abcd"
MARK = f"[Krusgraph plan {PLAN}, schema shop (sha256:abcd), 7 links]"
PRODUCT = "Shop sales"


def gid(n: int) -> str:
    return f"00000000-0000-4000-8000-{n:012d}"


PIPE, NOTE, REPORT, LAKE, HAND, MINE_FOLDER = gid(1), gid(2), gid(3), gid(4), gid(5), gid(9)
S_ON, S_OFF, N_ON = gid(101), gid(102), gid(103)
DAILY = {"type": "Daily", "times": ["06:00"], "localTimeZoneId": "UTC", "startDateTime": "2026-12-01T00:00:00",
         "endDateTime": "2027-12-01T00:00:00"}


class R:
    def __init__(self, status, body=None):
        self.status_code, self._body, self.headers, self.text = status, body, {}, ""

    def json(self):
        return self._body if self._body is not None else {}


class Fabric:
    """Items (with folderId), folders and schedules; records every call. folders=False: the folders API is refused."""

    def __init__(self, folders=True, archive_exists=False, folder_status=404):
        self.calls = []
        self.folders_ok, self.folder_status = folders, folder_status
        self.items = {
            PIPE: {"id": PIPE, "type": "DataPipeline", "displayName": "demo_pipeline", "description": "x " + MARK,
                   "folderId": MINE_FOLDER},
            NOTE: {"id": NOTE, "type": "Notebook", "displayName": "silver_shop", "description": MARK},
            REPORT: {"id": REPORT, "type": "Report", "displayName": "demo_report", "description": MARK},
            LAKE: {"id": LAKE, "type": "Lakehouse", "displayName": "demo_lh", "description": MARK},
            HAND: {"id": HAND, "type": "Report", "displayName": "by_hand", "description": "a colleague's report"},
        }
        self.folders = {MINE_FOLDER: {"id": MINE_FOLDER, "displayName": "Shop"}}
        if archive_exists:
            self.folders[gid(50)] = {"id": gid(50), "displayName": A.FOLDER}
        self.sched = {PIPE: {S_ON: {"id": S_ON, "enabled": True, "configuration": DAILY},
                             S_OFF: {"id": S_OFF, "enabled": False, "configuration": DAILY}},
                      NOTE: {N_ON: {"id": N_ON, "enabled": True, "configuration": DAILY}}}

    def writes(self):
        return [c for c in self.calls if c[0] != "GET"]

    def __call__(self, method, url, **kw):
        m = method.upper()
        self.calls.append((m, url, kw.get("json")))
        base = f"{F}/v1/workspaces/{WS}"
        path = url[len(base):] if url.startswith(base) else url
        if path == "/items" and m == "GET":
            return R(200, {"value": list(copy.deepcopy(self.items).values())})
        if path.startswith("/folders"):
            if not self.folders_ok:
                return R(self.folder_status, {"errorCode": "WorkspaceNotSupported", "message": "no folders here"})
            if path == "/folders?recursive=false" and m == "GET":
                return R(200, {"value": list(self.folders.values())})
            if path == "/folders" and m == "POST":
                fid = gid(60)
                self.folders[fid] = {"id": fid, "displayName": kw["json"]["displayName"]}
                return R(201, self.folders[fid])
            fid = path.split("/")[2]
            return R(200, self.folders[fid]) if fid in self.folders else R(404, {"errorCode": "FolderNotFound"})
        parts = path.split("/")
        if len(parts) >= 3 and parts[1] == "items":
            iid = parts[2]
            it = self.items.get(iid)
            if it is None:
                return R(404, {"errorCode": "ItemNotFound"})
            if len(parts) == 3 and m == "GET":
                return R(200, copy.deepcopy(it))
            if parts[3] == "move" and m == "POST":
                target = (kw.get("json") or {}).get("targetFolderId")
                if target and target not in self.folders:
                    return R(404, {"errorCode": "FolderNotFound"})
                if target:
                    it["folderId"] = target
                else:
                    it.pop("folderId", None)
                return R(200, {"value": [copy.deepcopy(it)]})
            if parts[3] == "getDefinition":
                return R(200, {"definition": {"parts": [{"path": "def.json", "payload": base64.b64encode(b'{"a":1}').decode(),
                                                         "payloadType": "InlineBase64"}]}})
            if parts[3] == "jobs" and parts[5] == "schedules":
                if len(parts) == 6 and m == "GET":
                    return R(200, {"value": list(copy.deepcopy(self.sched.get(iid, {})).values())})
                sid = parts[6]
                if m == "PATCH":
                    self.sched[iid][sid].update(enabled=kw["json"]["enabled"], configuration=kw["json"]["configuration"])
                    return R(200, self.sched[iid][sid])
                return R(200, self.sched[iid][sid])
        if len(parts) >= 3 and parts[1] == "dataPipelines":
            iid, sid = parts[2], parts[6]
            if m == "PATCH":
                self.sched[iid][sid].update(enabled=kw["json"]["enabled"], configuration=kw["json"]["configuration"])
                return R(200, self.sched[iid][sid])
            if m == "DELETE":
                self.sched[iid].pop(sid, None)
                return R(200, {})
        raise AssertionError(f"unexpected call {m} {url}")


def created(i, typ, name):
    return {"id": i, "type": typ, "name": name, "workspace": WS, "output": "x", "plan": {"plan_id": PLAN}}


OUTPUTS = {"created": [created(PIPE, "DataPipeline", "demo_pipeline"), created(NOTE, "Notebook", "silver_shop"),
                       created(REPORT, "Report", "demo_report"), created(LAKE, "Lakehouse", "demo_lh"),
                       created(HAND, "Report", "by_hand")],
           "pipeline_jobs": {"schedules": [{"id": S_ON, "pipeline_id": PIPE, "every": "day"}]}}


def listings(fake):
    return {WS: life.list_items(fake, WS)}


def req(**kw):
    return {"workspace": WS, "product": PRODUCT, "outputs": OUTPUTS, "items": [PIPE, NOTE, REPORT], "by": "A Person",
            "scopes": None, **kw}


def read_def(fake):
    def read(ws, iid):
        return fake("post", f"{F}/v1/workspaces/{ws}/items/{iid}/getDefinition").json()["definition"]["parts"]
    return read


def test_turn_off_is_unchanged_by_the_archive_step():
    fake = Fabric()
    dry = life.retire(fake, {"scope": "soft", "outputs": OUTPUTS, "product": PRODUCT, "items": [PIPE], "workspace": WS},
                      listings(fake))
    assert [s["action"] for s in dry["steps"]] == ["remove_schedule"] and "Nothing is deleted" in dry["words"]
    got = life.retire(fake, {"scope": "soft", "outputs": OUTPUTS, "product": PRODUCT, "items": [PIPE], "workspace": WS,
                             "dry_run": False, "confirm": dry["confirm"]}, listings(fake))
    assert fake.writes() == [("DELETE", f"{F}/v1/workspaces/{WS}/dataPipelines/{PIPE}/jobs/execute/schedules/{S_ON}", None)]
    assert got["steps"][0]["result"] == "done" and fake.items[PIPE]["folderId"] == MINE_FOLDER


def test_the_switch_is_off_by_default():
    assert not A.on({}) and A.on({"KRUSGRAPH_ARCHIVE": "1"}) and not A.on({"KRUSGRAPH_ARCHIVE": "0"})


def test_the_dry_run_writes_nothing_and_announces_every_call():
    fake = Fabric()
    dry = A.archive(fake, req(), listings(fake), read_def(fake))
    assert fake.writes() == [] and dry["dry_run"] and dry["confirm"]
    assert dry["create_folder"] and dry["calls_first"] == [{"method": "POST", "url": f"{F}/v1/workspaces/{WS}/folders",
                                                            "json": {"displayName": "_Archive"}}]
    by = {s["id"]: s for s in dry["steps"]}
    assert set(by) == {PIPE, NOTE, REPORT}
    assert [c["method"] for c in by[PIPE]["calls"]] == ["POST", "POST", "PATCH"]       # definition, move, one schedule on
    assert by[PIPE]["calls"][1]["json"] == {"targetFolderId": A.NEW_FOLDER}
    assert by[PIPE]["calls"][2] == {"method": "PATCH", "url": sw.route(WS, {"id": PIPE, "type": "DataPipeline"}, S_ON),
                                    "json": {"enabled": False, "configuration": DAILY}}
    assert [c["method"] for c in by[REPORT]["calls"]] == ["POST", "POST"]              # no schedule
    assert "Nothing is deleted" in dry["words"] and "preview" in dry["preview"]


def test_archive_sends_exactly_the_announced_calls_and_writes_a_receipt():
    fake = Fabric()
    dry = A.archive(fake, req(), listings(fake), read_def(fake))
    n = len(fake.calls)
    got = A.archive(fake, req(dry_run=False, confirm=dry["confirm"], typed_name=PRODUCT), listings(fake), read_def(fake))
    sent = [c for c in fake.calls[n:] if c[0] != "GET"]
    fid = got["folder"]["id"]
    announced = [(c["method"], c["url"], c["json"]) for c in dry["calls_first"]]
    for s in sorted(dry["steps"], key=lambda s: [x["id"] for x in got["results"]].index(s["id"])):
        announced += [(c["method"], c["url"], ({"targetFolderId": fid} if c["json"] == {"targetFolderId": A.NEW_FOLDER}
                                               else c["json"])) for c in s["calls"]]
    assert sent == announced
    assert {x["result"] for x in got["results"]} == {"archived"} and not any(c[0] == "DELETE" for c in fake.calls)
    assert all(fake.items[i]["folderId"] == fid for i in (PIPE, NOTE, REPORT))
    assert not fake.sched[PIPE][S_ON]["enabled"] and not fake.sched[NOTE][N_ON]["enabled"]
    assert fake.sched[PIPE][S_ON]["configuration"] == DAILY                           # configuration kept
    rec = next(r for r in got["receipts"] if r["item"]["id"] == PIPE)
    assert rec["folder_before"] == MINE_FOLDER and rec["by"] == "A Person" and rec["receipt_id"] == A.receipt_id(rec)
    assert A.decode(rec["definition"]["parts"]) == {"def.json": '{"a":1}'}
    assert [(s["id"], s["switched_off"]) for s in rec["schedules"]] == [(S_ON, True), (S_OFF, False)]


def test_restore_round_trips_and_reads_fabric_again():
    fake = Fabric()
    before_items, before_sched = copy.deepcopy(fake.items), copy.deepcopy(fake.sched)
    dry = A.archive(fake, req(), listings(fake), read_def(fake))
    got = A.archive(fake, req(dry_run=False, confirm=dry["confirm"], typed_name=PRODUCT), listings(fake), read_def(fake))
    recs = got["receipts"]
    rdry = A.restore(fake, req(receipts=recs), listings(fake))
    assert rdry["dry_run"] and len(rdry["steps"]) == 3
    n = len(fake.calls)
    back = A.restore(fake, req(receipts=recs, dry_run=False, confirm=rdry["confirm"], typed_name=PRODUCT), listings(fake))
    assert {x["result"] for x in back["results"]} == {"restored"}
    assert all(x["checked"] == {"folder": True, "schedules_on": True} for x in back["results"])
    assert fake.items == before_items and fake.sched == before_sched
    assert ("GET", f"{F}/v1/workspaces/{WS}/items/{PIPE}", None) in fake.calls[n:]     # read back after the change


def test_a_changed_receipt_is_refused():
    fake = Fabric()
    dry = A.archive(fake, req(items=[PIPE]), listings(fake), read_def(fake))
    got = A.archive(fake, req(items=[PIPE], dry_run=False, confirm=dry["confirm"], typed_name=PRODUCT), listings(fake), read_def(fake))
    bad = copy.deepcopy(got["receipts"][0])
    bad["folder_before"] = gid(77)
    out = A.restore(fake, req(receipts=[bad]), listings(fake))
    assert not out["steps"] and "changed after" in out["refused"][0]["why"]


def test_an_item_without_the_marker_and_a_data_item_are_refused():
    fake = Fabric()
    dry = A.archive(fake, req(items=[HAND, LAKE]), listings(fake), read_def(fake))
    why = {x["id"]: x["why"] for x in dry["refused"]}
    assert why[HAND] == A.NO_MARK and "never" in why[LAKE] and not dry["steps"] and dry["confirm"] is None
    with pytest.raises(A.Refused, match="Nothing in this list"):
        A.archive(fake, req(items=[HAND], dry_run=False, confirm="x", typed_name=PRODUCT), listings(fake), read_def(fake))
    assert fake.writes() == []


def test_the_real_call_needs_the_dry_run_and_the_typed_name():
    fake = Fabric()
    dry = A.archive(fake, req(), listings(fake), read_def(fake))
    with pytest.raises(A.Refused, match="Type the data product's name"):
        A.archive(fake, req(dry_run=False, confirm=dry["confirm"], typed_name="wrong"), listings(fake), read_def(fake))
    with pytest.raises(A.Refused, match="not the one the dry run showed"):
        A.archive(fake, req(dry_run=False, confirm="arc-0000", typed_name=PRODUCT), listings(fake), read_def(fake))
    fake.sched[NOTE][N_ON]["enabled"] = False                                          # changed since the dry run
    with pytest.raises(A.Refused, match="not the one the dry run showed"):
        A.archive(fake, req(dry_run=False, confirm=dry["confirm"], typed_name=PRODUCT), listings(fake), read_def(fake))
    assert fake.writes() == []


@pytest.mark.parametrize("status", [404, 400])
def test_folders_api_unavailable_gives_a_clear_message(status):
    fake = Fabric(folders=False, folder_status=status)
    with pytest.raises(A.Refused) as e:
        A.archive(fake, req(), listings(fake), read_def(fake))
    assert e.value.kind == "folders_unavailable" and "folders API is not available" in str(e.value)
    assert "Nothing was changed" in str(e.value) and "Turn off" in e.value.hint and fake.writes() == []


def test_folders_refused_by_permission_says_which():
    fake = Fabric(folders=False, folder_status=403)
    with pytest.raises(A.Refused) as e:
        A.archive(fake, req(), listings(fake), read_def(fake))
    assert e.value.kind == "consent" and A.MOVE_SCOPE in str(e.value)


def test_missing_permissions_are_named_before_anything_is_sent():
    fake = Fabric()
    with pytest.raises(A.Refused, match="Workspace.ReadWrite.All"):
        A.archive(fake, req(scopes={"Item.ReadWrite.All"}), listings(fake), read_def(fake))
    dry = A.archive(fake, req(scopes={"Workspace.ReadWrite.All", "Item.ReadWrite.All"}), listings(fake), read_def(fake))
    assert [s["id"] for s in dry["steps"]] == [REPORT]                                 # no schedule to switch off
    assert {x["id"] for x in dry["refused"] if x.get("kind") == "consent"} == {PIPE, NOTE}
    assert fake.writes() == []


def test_an_existing_archive_folder_is_reused_and_an_archived_item_is_not_moved_twice():
    fake = Fabric(archive_exists=True)
    dry = A.archive(fake, req(items=[REPORT]), listings(fake), read_def(fake))
    assert not dry["create_folder"] and dry["steps"][0]["calls"][1]["json"] == {"targetFolderId": gid(50)}
    A.archive(fake, req(items=[REPORT], dry_run=False, confirm=dry["confirm"], typed_name=PRODUCT), listings(fake), read_def(fake))
    again = A.archive(fake, req(items=[REPORT]), listings(fake), read_def(fake))
    assert not again["steps"] and "Already in the folder" in again["refused"][0]["why"]
    assert not any(c[1].endswith("/folders") and c[0] == "POST" for c in fake.calls)


def test_a_definition_that_cannot_be_read_stops_that_item():
    fake = Fabric()
    dry = A.archive(fake, req(items=[REPORT]), listings(fake), read_def(fake))

    def broken(ws, iid):
        raise RuntimeError("not supported for this type")
    got = A.archive(fake, req(items=[REPORT], dry_run=False, confirm=dry["confirm"], typed_name=PRODUCT), listings(fake), broken)
    assert got["results"][0]["result"] == "failed" and not got["receipts"]
    assert "folderId" not in fake.items[REPORT]                                         # not moved


def test_restore_to_the_top_when_the_old_folder_is_gone():
    fake = Fabric()
    dry = A.archive(fake, req(items=[PIPE]), listings(fake), read_def(fake))
    got = A.archive(fake, req(items=[PIPE], dry_run=False, confirm=dry["confirm"], typed_name=PRODUCT), listings(fake), read_def(fake))
    del fake.folders[MINE_FOLDER]
    rdry = A.restore(fake, req(receipts=got["receipts"]), listings(fake))
    assert "its folder is gone" in rdry["steps"][0]["words"] and rdry["steps"][0]["calls"][0]["json"] == {}
    back = A.restore(fake, req(receipts=got["receipts"], dry_run=False, confirm=rdry["confirm"], typed_name=PRODUCT), listings(fake))
    assert back["results"][0]["result"] == "restored" and "folderId" not in fake.items[PIPE]


# ------------------------------------------------------------------ the route ---------------------------------------------

def test_the_route_reads_the_archive_fields():
    from fabric_backend import workload_api as W
    body = {"action": "restore", "workspace": WS, "outputs": {"created": []}, "product": PRODUCT}
    with pytest.raises(W.BadRequest, match="receipts"):
        W.product_request(body)
    got = W.product_request({**body, "action": "archive", "items": [PIPE], "dry_run": False, "confirm": "arc-1"})
    assert got["dry_run"] is False and got["confirm"] == "arc-1" and got["items"] == [PIPE]


def test_the_route_is_off_without_the_switch(monkeypatch):
    from fabric_backend import workload_api as W, server
    monkeypatch.delenv(A.FLAG, raising=False)
    monkeypatch.setattr(server, "_headers", lambda _: {})
    import importlib
    monkeypatch.setattr(importlib.import_module("fabric_backend.deploy"), "send", lambda m, u, h, **kw: R(200, {"value": []}))
    got = W.run_product(W.product_request({"action": "archive", "workspace": WS, "outputs": {"created": []}, "product": PRODUCT}))
    assert got["kind"] == "feature_disabled" and A.FLAG in got["hint"]
    st = W.run_product(W.product_request({"action": "status", "workspace": WS, "outputs": {"created": []}, "product": PRODUCT}))
    assert st["archive"] is False
    monkeypatch.setenv(A.FLAG, "1")
    st = W.run_product(W.product_request({"action": "status", "workspace": WS, "outputs": {"created": []}, "product": PRODUCT}))
    assert st["archive"] is True
