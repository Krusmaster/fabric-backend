"""Round LC3 (21 December 2026): the Lifecycle tab in the Krusgraph item (POST /workload/v1/lifecycle,
workload_api.run_lifecycle; docs/LIFECYCLE-DESIGN.md sections 5.5 and 6, docs/PIPELINE-CARE.md "The Lifecycle view").
Test doubles only: AP3's and LC1's (the synthetic SAP demo, an in-memory Fabric with job lists, notebook definitions and
a Krusgraph item), LC2's in-memory OneLake, and the workload's own token validator and on-behalf-of exchange on a test
key. No Fabric, no tenant, invented names.

Checked:
- the tab shows the same record /app's Lifecycle view writes: an /app decision is in the item's tab, and the item's in
  /app's view, because the product's key is its workspace's id in both (the key fix);
- a record kept under round LC2's key (the workspace's name) is read with the rest, its proposals' ids made again under
  the new key, and nothing more is written there: new entries go under the id key only (the migration);
- Approve is the update's dry run, then a confirm with a reason (required), then each item in the dry run's order;
  Reject needs a reason; Undo is a dry run, a token and a confirm naming the notebooks; Versions compares any two;
- the access rules, in the API: the Fabric origin and a bearer token; the item read as the person (one they cannot see
  is not found); a dry run's or an Undo's token works only for the person and the item it was made for; the record's
  who is the signed-in person, whatever the body says; a write needs its own dry run or dialog first;
- without the Azure Storage permission the record is kept for this person and item only, said so, with the permission
  and the Entra steps.
"""
from __future__ import annotations

import json
import time

import pytest

pytest.importorskip("jwt")
import jwt  # noqa: E402
from starlette.applications import Starlette  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

import ap1_support as s  # noqa: E402
import ap2_support as s2  # noqa: E402
import ap3_support as s3  # noqa: E402
from test_ap3_care import app, care, keys, report_of, sid  # noqa: E402,F401
from test_ap3b_care_fixes import notebook_text  # noqa: E402
from test_lc1_pipeline_care import IMPORT, broken_import  # noqa: E402
from test_lc2_lifecycle import OneLake  # noqa: E402
from fabric_backend import guided_build, guided_care, lifecycle as L, workload_api as W  # noqa: E402
from fabric_backend.entra import Validator, WorkloadConfig  # noqa: E402

TID = "0c0c0c0c-1111-2222-3333-444444444444"                    # invented: the workload tenant of these tests
WL_URI = f"api://localdevinstance/{TID}/Org.Krusgraph/Lc3"
WL = WorkloadConfig("0d0d0d0d-8888-7777-6666-555555555555", "wl-secret", WL_URI)
FABRIC_ORIGIN = "https://app.fabric.microsoft.com"
REASON = "The import is not one the notebook needs."
OLD_KEY = L._key("demo", "demo_lh", "dbo")                       # round LC2's key of a product built in /app: by name
NEW_KEY = L._key(s2.SOURCE_WS, "demo_lh", "dbo")                 # LC3: by the workspace's id
FOLDER = f"{s2.BUILD_WS}/{s2.BUILD_LH}/{L.DIR}"


@pytest.fixture
def lake(monkeypatch):
    got = OneLake()
    monkeypatch.setattr(L, "_send", got)
    return got


@pytest.fixture
def item(app, keys, monkeypatch):
    """/app's build with a broken silver notebook (LC1's import error), recorded as a Krusgraph item in the build
    workspace, and a client on the workload routes. Returns (workload client, fabric, item id, sign-in)."""
    c, fabric, _ = app
    broken_import(c, fabric, monkeypatch)
    run = guided_build.BUILDS.get(sid(c))
    created = [dict(x, workspace=x.get("workspace") or s2.BUILD_WS) for x in run["created"]]
    it = fabric.add_model(s2.BUILD_WS, "sales_model",
                          {"created": created, "product": {"name": "Sales orders"},
                           "outputs": [{"type": "pipeline", "name": "demo_lh_pipeline", "enabled": True}]},
                          {"version": 1, "platform": "fabric", "workspaceId": s2.SOURCE_WS, "itemId": "lh-1",
                           "itemType": "Lakehouse", "displayName": "demo_lh", "schema": "dbo",
                           "target": {"itemId": s2.BUILD_LH, "displayName": "build_lh", "workspaceId": s2.BUILD_WS}},
                          run["run"]["rv"])
    a = Starlette(routes=W.routes(WL, Validator(WL, s.FakeJWKS(keys[1])), s.RecordingOBO()))
    wl = TestClient(a, raise_server_exceptions=False)
    return wl, fabric, it["id"], keys[0]


def wtok(priv, oid: str = "person-2", name: str = "Robin Sample") -> str:
    claims = {"aud": WL_URI, "iss": f"https://login.microsoftonline.com/{TID}/v2.0", "tid": TID,
              "exp": int(time.time()) + 600, "scp": "user_impersonation", "oid": oid, "name": name}
    return jwt.encode(claims, priv, algorithm="RS256")


def lc(wl, priv, item_id: str, action: str, origin: str = FABRIC_ORIGIN, bearer: str | None = None, **body):
    h = {"Authorization": f"Bearer {bearer or wtok(priv)}"}
    if origin:
        h["Origin"] = origin
    return wl.post(W.PREFIX + "/lifecycle", json={"workspace": s2.BUILD_WS, "item_id": item_id, "action": action, **body},
                   headers=h)


def view(wl, priv, item_id, **kw) -> dict:
    v = lc(wl, priv, item_id, "view", **kw).json()
    assert "error" not in v, v
    return v


def approve(wl, priv, item_id, reason: str = REASON) -> dict:
    """The tab's Approve: the update's dry run, the confirm with the names and a reason, then each item in order."""
    d = lc(wl, priv, item_id, "approve_preview").json()
    assert d["stage"] == "dry_run" and d["care"]["record"] == guided_build.RECORD, d
    got = lc(wl, priv, item_id, "approve_confirm", token=d["token"], names=[x["name"] for x in d["creates"]],
             reason=reason).json()
    assert "error" not in got, got
    for it in got["items"]:
        op = lc(wl, priv, item_id, "approve_item", run=got["run"], kind=it["kind"]).json()
        assert "operation_id" in op, op
        for _ in range(200):
            st = lc(wl, priv, item_id, "approve_state", operation_id=op["operation_id"]).json()
            if st.get("status") in ("done", "lost"):
                break
            time.sleep(0.05)
        assert st["status"] == "done", st
    return got


def files(lake, key: str) -> list[str]:
    return sorted(k for k in lake.files if k.startswith(f"{FOLDER}/{key}/"))


# ------------------------------------------------------------------ the request --------------------------------------

def test_the_request_names_the_item_and_one_action_and_nothing_else_is_taken():
    ok = {"workspace": s2.BUILD_WS, "item_id": s2.BUILD_LH, "action": "view"}
    got = W.lifecycle_request({**ok, "actor": {"name": "someone else"}, "sid": "x", "owner": "y"})
    assert got["action"] == "view" and got["dry_run"] is True and not {"actor", "sid", "owner"} & set(got)
    assert W.lifecycle_request({**ok, "action": "approve_confirm"})["dry_run"] is False      # Create's licence holds
    for bad in ({**ok, "action": "delete"}, {**ok, "workspace": "build"}, {**ok, "item_id": "../x"},
                {**ok, "token": "a/b"}, {**ok, "reason": "x" * 601}, {**ok, "names": ["a"] * 21}, {**ok, "names": "a"}):
        with pytest.raises(W.BadRequest):
            W.lifecycle_request(bad)


# ------------------------------------------------------------------ the tab -------------------------------------------

def test_the_tab_lists_the_open_proposal_where_the_record_is_kept_and_writes_nothing(item, lake):
    wl, fabric, iid, priv = item
    writes = list(fabric.writes)
    v = view(wl, priv, iid)
    assert v["stage"] == "lifecycle" and v["header"] == "Nothing is written to Fabric until you confirm."
    assert v["where"]["stored"] == "fabric" and v["where"]["line"] == f"build_lh › {L.DIR}/{NEW_KEY}"
    row = v["proposals"][0]
    assert (row["rule"], row["class"], row["state"], row["can"]) == ("CC7", "failed_run", "open", ["approve", "reject"])
    assert row["fabric_says"] == IMPORT and v["can_approve"] is True and "approve" not in v
    assert v["product"]["from"] == "the Krusgraph item sales_model in build"
    assert v["report"]["code"]["issues"][0]["rule"] == "CC7"
    assert fabric.writes == writes and lake.writes == []                           # reading the tab wrote nothing
    assert "/app" not in json.dumps(v)


def test_approve_is_a_dry_run_then_a_confirm_with_a_reason_and_records_the_person(item, lake):
    wl, fabric, iid, priv = item
    view(wl, priv, iid)
    writes = list(fabric.writes)
    d = lc(wl, priv, iid, "approve_preview").json()
    assert d["stage"] == "dry_run" and d["header"] == W.LIFECYCLE_NOTE and d["creates"]
    assert fabric.writes == writes and lake.writes == []                           # the dry run writes nothing
    names = [x["name"] for x in d["creates"]]
    for reason in ("", "   "):                                                     # the reason is required here
        r = lc(wl, priv, iid, "approve_confirm", token=d["token"], names=names, reason=reason)
        assert r.status_code == 400 and r.json()["kind"] == "bad_request"
    assert lc(wl, priv, iid, "approve_confirm", token=d["token"], names=names[:-1], reason=REASON).json()["kind"] == "bad_request"
    assert fabric.writes == writes and lake.writes == []
    approve(wl, priv, iid)
    assert "import great_expectations" not in notebook_text(fabric, "demo_lh_silver")
    e = [x for x in lake.json_files("log")]
    assert len(e) == 1 and e[0]["kind"] == "approve" and e[0]["reason"] == REASON
    assert e[0]["who"] == {"name": "Robin Sample", "oid": "person-2"}               # the signed-in person, never the body's
    assert all(f"/{NEW_KEY}/" in k for k in lake.files)
    assert not any(m == "DELETE" for m, _ in fabric.calls)
    after = view(wl, priv, iid)
    row = next(x for x in after["proposals"] if x["rule"] == "CC7" and x["state"] == "approved")
    assert row["decided"]["who"] == "Robin Sample" and row["can"] == ["undo"]
    assert after["log"][0]["what"] == "Approved the update in place" and len(after["versions"]) == 2


def test_reject_needs_a_reason_and_keeps_the_proposal_out(item, lake):
    wl, fabric, iid, priv = item
    v = view(wl, priv, iid)
    prop = v["proposals"][0]["id"]
    assert lc(wl, priv, iid, "reject", proposal=prop, reason=" ").json()["kind"] == "bad_request"
    assert lc(wl, priv, iid, "reject", proposal="pr-000000000000", reason="x").json()["kind"] == "stale"
    assert lake.writes == []
    writes = list(fabric.writes)
    got = lc(wl, priv, iid, "reject", proposal=prop, reason="We remove that import ourselves.").json()
    assert got["proposals"][0]["state"] == "rejected" and got["done"].startswith("Rejected CC7 on demo_lh_silver")
    assert fabric.writes == writes and [m for m, _ in lake.writes] == ["PUT", "PATCH", "PATCH"]
    again = view(wl, priv, iid)
    assert again["report"]["code"]["issues"] == [] and again["can_approve"] is False


def test_undo_and_versions_from_the_item(item, lake):
    wl, fabric, iid, priv = item
    view(wl, priv, iid)
    approve(wl, priv, iid)
    v = view(wl, priv, iid)
    vs = v["versions"]
    d = lc(wl, priv, iid, "versions", a=vs[1]["id"], b=vs[0]["id"]).json()
    assert "-import great_expectations" in next(n for n in d["notebooks"] if n["name"] == "demo_lh_silver")["diff"]
    row = next(x for x in v["proposals"] if x["state"] == "approved")
    writes, lw = list(fabric.writes), list(lake.writes)
    pv = lc(wl, priv, iid, "undo_preview", change=row["change"]).json()
    assert pv["stage"] == "undo_preview" and pv["items"] == ["demo_lh_silver"] and pv["token"].startswith("undo-")
    assert fabric.writes == writes and lake.writes == lw
    assert lc(wl, priv, iid, "undo_confirm", token=pv["token"], names=["demo_lh_gold"]).json()["kind"] == "bad_request"
    pv = lc(wl, priv, iid, "undo_preview", change=row["change"]).json()
    got = lc(wl, priv, iid, "undo_confirm", token=pv["token"], names=pv["items"], reason="The run needs it.").json()
    assert got["stage"] == "undo_done" and got["written"] == ["demo_lh_silver"]
    assert "import great_expectations" in notebook_text(fabric, "demo_lh_silver")
    new = fabric.writes[len(writes):]
    assert len(new) == 1 and new[0][1].endswith("/updateDefinition") and not any(m == "DELETE" for m, _ in fabric.calls)
    assert lake.json_files("log")[-1]["kind"] == "undo"


# ------------------------------------------------------------------ the access rules -----------------------------------

def test_the_route_answers_only_fabric_and_a_signed_in_person(item, lake):
    wl, fabric, iid, priv = item
    assert lc(wl, priv, iid, "view", origin="https://evil.example").status_code == 403
    r = wl.post(W.PREFIX + "/lifecycle", json={"workspace": s2.BUILD_WS, "item_id": iid, "action": "view"},
                headers={"Origin": FABRIC_ORIGIN})
    assert r.status_code == 401
    assert lc(wl, priv, iid, "view", bearer=wtok(priv) + "x").status_code == 401
    assert lake.writes == []


def test_an_item_the_person_cannot_see_is_not_found_and_nothing_is_kept_for_it(item, lake):
    wl, fabric, iid, priv = item
    other = "0e0e0e0e-1111-2222-3333-444444444444"
    r = lc(wl, priv, other, "view")
    assert r.status_code == 404 and r.json()["kind"] == "not_found"
    assert lc(wl, priv, other, "reject", proposal="pr-000000000000", reason="x").json()["kind"] == "stale"
    assert lake.writes == []


def test_another_persons_sign_in_cannot_use_a_dry_run_or_act_on_a_report_it_did_not_read(item, lake):
    wl, fabric, iid, priv = item
    view(wl, priv, iid)
    d = lc(wl, priv, iid, "approve_preview").json()
    names = [x["name"] for x in d["creates"]]
    someone = wtok(priv, oid="person-3", name="Sam Other")
    writes = list(fabric.writes)
    got = lc(wl, priv, iid, "approve_confirm", bearer=someone, token=d["token"], names=names, reason=REASON).json()
    assert got["kind"] == "stale" and fabric.writes == writes and lake.writes == []
    for act, extra in (("reject", {"proposal": "pr-000000000000", "reason": "x"}), ("undo_preview", {"change": "ev-000000000000"}),
                       ("versions", {"a": "v-000000000000", "b": "v-000000000001"}), ("approve_preview", {})):
        r = lc(wl, priv, iid, act, bearer=someone, **extra).json()
        assert r["kind"] == "stale", (act, r)
    assert fabric.writes == writes and lake.writes == []
    # the same person in another item: their state is the item's own
    other = fabric.add_model(s2.BUILD_WS, "other_model", {"created": []}, {"displayName": "demo_lh", "schema": "dbo"}, {})
    got = lc(wl, priv, other["id"], "approve_confirm", token=d["token"], names=names, reason=REASON).json()
    assert got["kind"] == "stale" and fabric.writes == writes
    # the person the dry run was made for still can confirm it
    ok = lc(wl, priv, iid, "approve_confirm", token=d["token"], names=names, reason=REASON).json()
    assert ok.get("run") and ok["items"]


def test_an_undo_token_works_only_in_the_item_and_for_the_person_it_was_made_for(item, lake):
    wl, fabric, iid, priv = item
    view(wl, priv, iid)
    approve(wl, priv, iid)
    v = view(wl, priv, iid)
    row = next(x for x in v["proposals"] if x["state"] == "approved")
    pv = lc(wl, priv, iid, "undo_preview", change=row["change"]).json()
    writes, lw = list(fabric.writes), list(lake.writes)
    someone = wtok(priv, oid="person-3", name="Sam Other")
    view(wl, priv, iid, bearer=someone)                                            # they read the tab themselves
    got = lc(wl, priv, iid, "undo_confirm", bearer=someone, token=pv["token"], names=pv["items"]).json()
    assert got["kind"] == "stale" and fabric.writes == writes and lake.writes == lw
    # the person it was made for still can
    ok = lc(wl, priv, iid, "undo_confirm", token=pv["token"], names=pv["items"]).json()
    assert ok["stage"] == "undo_done"
    assert lake.json_files("log")[-1]["who"]["oid"] == "person-2"


# ------------------------------------------------------------------ one record: the key and the migration -------------

def test_app_and_the_item_keep_one_record_by_the_workspaces_id(app, item, lake):
    c, _, _ = app
    wl, fabric, iid, priv = item
    r = report_of(c)                                                               # /app: the session's own product
    v = care(c, {"action": "lifecycle", "product": r["product"]["id"]}).json()
    assert v["where"]["line"] == f"build_lh › {L.DIR}/{NEW_KEY}"
    got = care(c, {"action": "reject", "product": r["product"]["id"], "proposal": v["proposals"][0]["id"],
                   "reason": "Decided in /app."}).json()
    assert got["proposals"][0]["state"] == "rejected"
    tab = view(wl, priv, iid)                                                      # the item's tab: the same decision
    assert tab["proposals"][0]["state"] == "rejected" and tab["log"][0]["reason"] == "Decided in /app."
    assert tab["log"][0]["who"] == s.NAME and tab["report"]["code"]["issues"] == []
    assert files(lake, OLD_KEY) == [] and len(files(lake, NEW_KEY)) == 1


def test_a_record_under_the_old_name_key_is_read_and_new_entries_go_under_the_id_key(item, lake):
    wl, fabric, iid, priv = item
    v0 = view(wl, priv, iid)
    issue = next(x for x in v0["proposals"] if x["rule"] == "CC7")
    # what round LC2 wrote for this source built in an /app session: the key and the proposal's id by the workspace's name
    full = {"rule": "CC7", "class": "failed_run", "object": issue["object"], "what": issue["what"], "fabric_says": IMPORT}
    old = L.entry("reject", {"name": "Alex Example", "oid": "person-1"}, L.proposals(OLD_KEY, [full]), "Kept out in LC2.")
    path = f"{FOLDER}/{OLD_KEY}/log/{old['at'].replace(':', '')}-{old['id']}.json"
    lake.files[path] = json.dumps(old).encode()
    before = dict(lake.files)
    v = view(wl, priv, iid)
    row = v["proposals"][0]
    assert row["state"] == "rejected" and row["decided"]["reason"] == "Kept out in LC2."
    assert row["id"] == issue["id"] != old["proposals"][0]["id"]                   # the same proposal, under the new key
    assert v["report"]["code"]["issues"] == [] and v["can_approve"] is False       # kept out: its evidence is the same
    assert OLD_KEY in v["where"]["old"] and NEW_KEY in v["where"]["old"] and lake.writes == []
    # a new entry: under the id key only; the old file is as it was
    fabric.jobs[fabric.item("demo_lh_silver")["id"]] = [s3.run("Failed", "2026-11-25T06:00:10", "2026-11-25T06:01:00",
                                                                "ModuleNotFoundError: No module named 'pandera'")]
    back = view(wl, priv, iid)                                                     # the evidence changed: open again
    prop = next(x for x in back["proposals"] if x["state"] == "open")
    lc(wl, priv, iid, "reject", proposal=prop["id"], reason="Not this one either.")
    assert lake.files[path] == before[path] and files(lake, OLD_KEY) == [path]
    assert len(files(lake, NEW_KEY)) == 1 and all(m != "DELETE" for m, _ in lake.calls)
    again = view(wl, priv, iid)
    assert [x["reason"] for x in again["log"]] == ["Not this one either.", "Kept out in LC2."]


def test_the_key_rule():
    by_name = {"c": {"workspace": "demo", "source": "demo_lh", "schema": "dbo"}, "ws_ids": {"id": s2.SOURCE_WS, "name": "demo"}}
    by_id = {"c": {"workspace": s2.SOURCE_WS, "source": "demo_lh", "schema": "dbo"}, "ws_ids": {"id": s2.SOURCE_WS, "name": "demo"}}
    assert L.key_of(by_name) == L.key_of(by_id) == NEW_KEY
    assert L.old_keys(by_name) == L.old_keys(by_id) == [OLD_KEY]
    unresolved = {"c": {"workspace": "demo", "source": "demo_lh", "schema": "dbo"}}
    assert L.key_of(unresolved) == OLD_KEY and L.old_keys(unresolved) == []      # Fabric did not answer: LC2's key


# ------------------------------------------------------------------ consent ---------------------------------------------

def test_without_the_storage_permission_the_tab_says_so_and_keeps_it_for_this_person_and_item(item, lake):
    wl, fabric, iid, priv = item
    lake.refuse = True
    v = view(wl, priv, iid)
    w = v["where"]
    assert w["stored"] == "session" and w["words"][0].startswith("Not kept in your Fabric: OneLake refused")
    assert w["words"][1] == W.ITEM_SESSION and "/app" not in json.dumps(w)
    assert w["consent"]["scope"] == L.DELEGATED and w["consent"]["kind"] == "consent"
    assert any("Azure Storage" in x for x in w["consent"]["entra_steps"])
    got = lc(wl, priv, iid, "reject", proposal=v["proposals"][0]["id"], reason="Not now.").json()
    assert got["log"][0]["kept"] == "this session only" and lake.files == {}
    assert view(wl, priv, iid)["proposals"][0]["state"] == "rejected"              # kept, for this person and item
    someone = wtok(priv, oid="person-3", name="Sam Other")
    assert view(wl, priv, iid, bearer=someone)["proposals"][0]["state"] == "open"   # not another person's
