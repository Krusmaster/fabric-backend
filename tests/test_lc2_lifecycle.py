"""Round LC2 (20 December 2026): the Lifecycle view in /app (fabric_backend/lifecycle.py, guided_care.lifecycle_view,
docs/PIPELINE-CARE.md "The Lifecycle view"). Test doubles only: AP3's and LC1's (the synthetic SAP demo, an in-memory
Fabric with job lists and notebook definitions) and, here, an in-memory OneLake for the lakehouse's Files. No Fabric, no
tenant, invented names.

Checked:
- the record's rules: a proposal's id and evidence, open / approved / rejected / undone over time, a rejection that holds
  while the evidence is the same and lets the proposal come back when it changes, whether a fix held read against the
  first run since the approval, the diff between two versions;
- where it is kept: the Files of the lakehouse with the health table, written with the person's own OneLake sign-in and
  only after a confirm (reading a report or the view writes nothing); without the permission, for this session, said so
  with the permission named;
- Approve is the update's dry run and Create's confirm (the reason, who, the versions before and after); Reject needs a
  reason and keeps the proposal out of the report and its proposals; Undo is a dry run, a token and a confirm naming the
  notebooks, writes the version before back, never deletes, and refuses a stale or wrong confirm;
- the record outlives the session's memory; the header still says nothing is written until you confirm.
"""
from __future__ import annotations

import copy
import json
from urllib.parse import parse_qs, unquote, urlsplit

import pytest

from fabric_backend import lifecycle as L

# ------------------------------------------------------------------ the record's rules, without Fabric ------------

KEY = "dp-0123456789abcdef"
CC7 = {"rule": "CC7", "class": "failed_run", "object": "demo_lh_silver", "severity": "red", "fix": "update",
       "what": "The run failed in the step silver: the notebook imports a module ...", "fabric_says": "ModuleNotFoundError: x"}


def test_a_proposal_keeps_its_id_and_its_evidence_changes_with_what_the_rule_read():
    a = L.proposal_of(KEY, CC7)
    assert a == L.proposal_of(KEY, dict(CC7))
    assert a["id"].startswith("pr-") and len(a["evidence"]) == 16
    other = L.proposal_of(KEY, {**CC7, "fabric_says": "ModuleNotFoundError: y"})
    assert other["id"] == a["id"] and other["evidence"] != a["evidence"]
    assert L.proposal_of("dp-other", CC7)["id"] != a["id"]
    assert L.key_of({"c": {"workspace": "Demo", "source": "demo_lh", "schema": "dbo"}}) == \
        L.key_of({"c": {"workspace": "demo", "source": "DEMO_LH", "schema": "dbo"}})


def test_states_over_time_open_rejected_came_back_approved_undone():
    p = L.proposals(KEY, [CC7])[0]
    assert [r["state"] for r in L.states([], [p])] == ["open"]
    rej = L.entry("reject", {"name": "Alex Example", "oid": "person-1"}, [p], "  not  ours  ")
    assert rej["reason"] == "not ours" and rej["who"] == {"name": "Alex Example", "oid": "person-1"} and rej["rules"] == ["CC7"]
    assert [r["state"] for r in L.states([rej], [p])] == ["rejected"]
    assert L.rejected([rej]) == {p["id"]: p["evidence"]}
    changed = L.proposals(KEY, [{**CC7, "fabric_says": "ModuleNotFoundError: y"}])[0]
    back = L.states([rej], [changed])[0]
    assert back["state"] == "open" and back["came_back"] is True
    ap = L.entry("approve", None, [p], "", versions={"before": "v-000000000001", "after": "v-000000000002"})
    ap["at"] = "2026-12-20T10:00:00Z"
    rows = L.states([ap], [])
    assert rows[0]["state"] == "approved" and rows[0]["current"] is False
    undo = L.entry("undo", None, [p], "", change=ap["id"])
    assert L.states([ap, undo], [])[0]["state"] == "undone"
    assert L.states([ap, undo], [p])[0]["state"] == "open" and L.states([ap, undo], [p])[0]["was"] == "undone"
    assert L.last_approval([ap, undo]) is None and L.last_approval([ap])["id"] == ap["id"]


def test_whether_a_fix_held_is_read_against_the_first_run_since_the_approval():
    ap = {"at": "2026-12-20T10:00:00Z", "rules": ["CC7"]}
    runs = [{"status": "Failed", "startTimeUtc": "2026-12-21T06:00:00"}, {"status": "Completed", "startTimeUtc": "2026-12-20T11:00:00"},
            {"status": "Failed", "startTimeUtc": "2026-12-20T06:00:00"}]
    lines = L.held(ap, runs)
    assert "2026-12-20 11:00 UTC succeeded" in lines[1] and L.held_word(lines) == "held"
    assert "not known yet" in L.held(ap, runs[2:])[1] and L.held_word(L.held(ap, runs[2:])) == "not known yet"
    assert L.held_word(L.held(ap, runs[:1])) == "did not hold"
    assert L.held(None, runs) == []


def test_the_diff_between_two_versions_leaves_fabrics_markers_out():
    old = "# CELL ********************\n\nimport great_expectations\nx = 1\n"
    new = "# CELL ********************\nx = 1\n"
    d = L.diff("demo_lh_silver", old, new, "before", "after")
    assert (d["state"], d["added"], d["removed"]) == ("changes", 0, 1) and "-import great_expectations" in d["diff"]
    assert L.diff("n", new, new, "a", "b")["state"] == "same"
    assert L.diff("n", None, new, "a", "b")["words"] == "n: only in b."


# ------------------------------------------------------------------ an in-memory OneLake -------------------------

class Resp:
    def __init__(self, status: int, body: bytes = b"", js=None):
        self.status_code, self.content, self._js = status, body, js

    def json(self):
        return self._js if self._js is not None else json.loads(self.content or b"{}")


class OneLake:
    """The lakehouse's Files as OneLake's DFS API answers them: list a folder, read, create (If-None-Match: *), append,
    flush. `refuse` answers 403 to everything (no permission). Records each call."""

    def __init__(self):
        self.files: dict[str, bytes] = {}
        self.open: dict[str, bytes] = {}
        self.calls: list[tuple[str, str]] = []
        self.refuse = False

    def __call__(self, method, url, headers=None, data=None, timeout=None):
        u = urlsplit(url)
        q = parse_qs(u.query)
        path = unquote(u.path).lstrip("/")
        self.calls.append((method, path + ("?" + u.query if u.query else "")))
        assert u.netloc == L.HOST and (headers or {}).get("Authorization", "").startswith("Bearer obo|https://storage.azure.com")
        if self.refuse:
            return Resp(403)
        if method == "GET" and q.get("resource") == ["filesystem"]:
            folder = path + "/" + q["directory"][0] + "/"
            names = [k for k in self.files if k.startswith(folder)]
            if not names:
                return Resp(404)
            ws = path + "/"
            return Resp(200, js={"paths": [{"name": k[len(ws):], "isDirectory": "false"} for k in names]})
        if method == "GET":
            return Resp(200, self.files[path]) if path in self.files else Resp(404)
        if method == "PUT" and q.get("resource") == ["file"]:
            assert headers.get("If-None-Match") == "*"
            if path in self.files or path in self.open:
                return Resp(409)
            self.open[path] = b""
            return Resp(201)
        if method == "PATCH" and q.get("action") == ["append"]:
            self.open[path] += data
            return Resp(202)
        if method == "PATCH" and q.get("action") == ["flush"]:
            body = self.open.pop(path)
            assert int(q["position"][0]) == len(body)
            self.files[path] = body
            return Resp(200)
        raise AssertionError(f"LC2: OneLake was sent {method} {url}")

    @property
    def writes(self):
        return [c for c in self.calls if c[0] != "GET"]

    def json_files(self, part: str) -> list[dict]:
        return [json.loads(v) for k, v in sorted(self.files.items()) if f"/{part}/" in k]


# ------------------------------------------------------------------ through /app ---------------------------------

pytest.importorskip("jwt")
import ap3_support as s3  # noqa: E402
import ap2_support as s2  # noqa: E402
from test_ap3_care import app, build, care, keys, report_of, sid, wait  # noqa: E402,F401
from test_ap3b_care_fixes import notebook_text, set_notebook  # noqa: E402
from test_lc1_pipeline_care import IMPORT, broken_import  # noqa: E402
from fabric_backend import access, guided_app, guided_build, guided_care  # noqa: E402


@pytest.fixture
def lake(monkeypatch):
    got = OneLake()
    monkeypatch.setattr(L, "_send", got)
    return got


def view(c, r) -> dict:
    v = care(c, {"action": "lifecycle", "product": r["product"]["id"]}).json()
    assert "error" not in v, v
    return v


def approve(c, fabric, v, reason="The import is not one the notebook needs.") -> dict:
    """The Lifecycle view's Approve: the update's dry run, then Create's confirm with a reason, then each item."""
    d = build(c, {"action": "dry_run", **v["approve"]}).json()
    assert d["care"]["record"] == guided_build.RECORD
    got = build(c, {"action": "confirm", "token": d["token"], "names": [x["name"] for x in d["creates"]], "reason": reason}).json()
    assert "error" not in got, got
    for it in got["items"]:
        op = build(c, {"action": "create", "run": got["run"], "kind": it["kind"]}).json()
        assert wait(c, build, op["operation_id"])["status"] == "done"
    return got


def test_the_view_lists_the_open_proposal_with_its_rule_class_evidence_and_where_it_is_kept(app, lake, monkeypatch):
    c, fabric, _ = app
    monkeypatch.setenv(access.PIPELINE_EXECUTE_ENV, "1")
    broken_import(c, fabric, monkeypatch)
    r = report_of(c)
    writes = list(fabric.writes)
    v = view(c, r)
    assert v["stage"] == "lifecycle" and v["title"] == "Checked by rules, not by AI"
    assert v["where"]["stored"] == "fabric" and v["where"]["line"].startswith("build_lh › Files/krusgraph/lifecycle/dp-")
    assert v["where"]["words"][0].startswith("Kept in your Fabric: the Files of the lakehouse build_lh, next to the health table")
    row = v["proposals"][0]
    assert (row["rule"], row["class"], row["state"], row["current"]) == ("CC7", "failed_run", "open", True)
    assert row["fabric_says"] == IMPORT and row["can"] == ["approve", "reject"] and len(row["evidence"]) == 8
    assert row["policy"].startswith("opt-in rule; at level 0 Krusgraph suggests")
    assert v["counts"] == {"open": 1, "approved": 0, "rejected": 0, "undone": 0} and v["log"] == [] and v["versions"] == []
    assert v["approve"]["product"] == r["product"]["id"] and "Create asks for your reason" in v["approve_words"]
    # reading the report and the view wrote nothing, in Fabric or in OneLake
    assert fabric.writes == writes and lake.writes == []
    assert s2.BUILD_WS not in json.dumps({k: v[k] for k in ("proposals", "log", "versions")})


def test_approve_records_who_why_and_both_versions_and_the_fix_held_outlives_the_session(app, lake, monkeypatch):
    c, fabric, _ = app
    monkeypatch.setenv(access.PIPELINE_EXECUTE_ENV, "1")
    pipe = broken_import(c, fabric, monkeypatch)
    v = view(c, report_of(c))
    assert lake.writes == []
    got = approve(c, fabric, v)
    assert got["lifecycle"]["stored"] == "fabric" and got["lifecycle"]["line"] == v["where"]["line"]
    # the record: one entry, two versions, created once each, nothing overwritten or deleted
    assert [m for m, _ in lake.writes] == ["PUT", "PATCH", "PATCH"] * 3
    entries, versions = lake.json_files("log"), lake.json_files("versions")
    assert len(entries) == 1 and len(versions) == 2
    e = entries[0]
    assert (e["kind"], e["rules"], e["reason"]) == ("approve", ["CC7"], "The import is not one the notebook needs.")
    assert e["who"] == {"name": "Alex Example", "oid": "person-1"}
    assert "demo_lh_silver" in e["notebooks"] and e["notebooks"] == sorted(e["notebooks"])
    by = {x["kind"]: x for x in versions}
    assert set(by) == {"before", "after"} and {by["before"]["id"], by["after"]["id"]} == set(e["versions"].values())
    assert "import great_expectations" in by["before"]["notebooks"]["demo_lh_silver"]["content"]
    assert "import great_expectations" not in by["after"]["notebooks"]["demo_lh_silver"]["content"]
    assert "import great_expectations" not in notebook_text(fabric, "demo_lh_silver")          # Create wrote it, after the confirm
    assert not any(m == "DELETE" for m, _ in fabric.calls)
    # the view: approved, with the fix not known yet, then held once a run since then succeeded
    after = view(c, report_of(c))
    row = next(x for x in after["proposals"] if x["rule"] == "CC7" and x["state"] == "approved")
    assert row["decided"]["who"] == "Alex Example" and row["decided"]["reason"].startswith("The import") and row["can"] == ["undo"]
    assert "not known yet" in row["held"][1]
    assert after["log"][0]["what"] == "Approved the update in place" and after["log"][0]["held_word"] == "not known yet"
    assert len(after["versions"]) == 2 and after["versions"][0]["label"].startswith("after the update for CC7")
    fabric.jobs[pipe] = [s3.run("Completed", "2099-01-01T06:00:00", "2099-01-01T06:04:00"), *fabric.jobs[pipe]]
    # the session's memory goes (the LC1 record and the session copy of the Lifecycle record): the lakehouse keeps it
    guided_care._state(sid(c)).pop("written", None)
    L.clear()
    r = report_of(c)
    assert "the fix held in that run" in r["code"]["held"][1]
    again = view(c, r)
    assert again["log"][0]["held_word"] == "held" and again["log"][0]["who"] == "Alex Example"
    assert again["log"][0]["oid"] == "person-1" and "kept" not in again["log"][0]


def test_reject_needs_a_reason_keeps_the_proposal_out_and_lets_it_back_when_the_evidence_changes(app, lake, monkeypatch):
    c, fabric, _ = app
    broken_import(c, fabric, monkeypatch)
    r = report_of(c)
    v = view(c, r)
    pid, prop = r["product"]["id"], v["proposals"][0]["id"]
    for bad in ("", "   "):
        assert care(c, {"action": "reject", "product": pid, "proposal": prop, "reason": bad}).json()["kind"] == "bad_request"
    assert care(c, {"action": "reject", "product": pid, "proposal": "pr-000000000000", "reason": "x"}).json()["kind"] == "stale"
    assert care(c, {"action": "reject", "product": "p-not-mine", "proposal": prop, "reason": "x"}).json()["kind"] == "not_found"
    assert lake.writes == []                                                    # a refused reject writes nothing
    writes = list(fabric.writes)
    got = care(c, {"action": "reject", "product": pid, "proposal": prop, "reason": "We remove that import ourselves."}).json()
    assert got["done"].startswith("Rejected CC7 on demo_lh_silver, with your reason. Recorded in build_lh › Files/krusgraph/lifecycle/")
    assert [x["state"] for x in got["proposals"]] == ["rejected"] and got["proposals"][0]["decided"]["reason"] == "We remove that import ourselves."
    assert fabric.writes == writes and [m for m, _ in lake.writes] == ["PUT", "PATCH", "PATCH"]       # one entry, in OneLake only
    assert lake.json_files("log")[0]["kind"] == "reject"
    # the next report keeps it out: no issue, no update, the card says it is rejected
    again = report_of(c)
    assert again["code"]["issues"] == []
    # verify_build still finds the silver notebook in Fabric different from the dry run: that proposal is its own, not CC7's
    upd = next(a for a in again["actions"] if a["act"] == "update_build")
    assert "rules" not in upd and "(from verify_build)" in upd["why"]
    assert again["code"]["rejected"][0].startswith("CC7 on demo_lh_silver: rejected by you")
    # Fabric's text changes: the evidence changed, so the proposal is open again
    fabric.jobs[fabric.item("demo_lh_silver")["id"]] = [s3.run("Failed", "2026-11-25T06:00:10", "2026-11-25T06:01:00",
                                                                "ModuleNotFoundError: No module named 'pandera'")]
    back = report_of(c)
    assert back["code"]["issues"][0]["rule"] == "CC7" and back["actions"][0]["act"] == "update_build"
    row = view(c, back)["proposals"][0]
    assert row["state"] == "open" and "evidence changed since" in row["note"]


def test_a_rejected_column_change_is_not_proposed_again_as_drift(app, lake, monkeypatch):
    c, fabric, _ = app
    from test_ap3_care import built_here, healthy
    built_here(c)
    healthy(c, fabric, monkeypatch)
    rv = guided_build.BUILDS.get(sid(c))["run"]["rv"]
    old = copy.deepcopy(rv)
    old["snapshot"]["tables"]["sap_vbak"]["columns"]["LEGACY_FLAG"] = "varchar"
    guided_build.BUILDS.get(sid(c))["run"]["rv"] = old
    r = report_of(c)
    assert [i["rule"] for i in r["code"]["issues"]] == ["CC1"] and "update_build" in [a["act"] for a in r["actions"]]
    prop = view(c, r)["proposals"][0]["id"]
    care(c, {"action": "reject", "product": r["product"]["id"], "proposal": prop, "reason": "The column comes back next week."})
    again = report_of(c)
    assert "update_build" not in [a["act"] for a in again["actions"]]
    assert "Column gone: sap_vbak.LEGACY_FLAG." in json.dumps(again["sections"])          # the source section still says it


def test_undo_is_a_dry_run_then_a_confirm_that_writes_the_version_before_back(app, lake, monkeypatch):
    c, fabric, _ = app
    broken_import(c, fabric, monkeypatch)
    approve(c, fabric, view(c, report_of(c)))
    r = report_of(c)
    v = view(c, r)
    row = next(x for x in v["proposals"] if x["state"] == "approved")
    writes, lake_writes, made = list(fabric.writes), list(lake.writes), len(fabric.created())
    pv = care(c, {"action": "undo_preview", "product": r["product"]["id"], "change": row["change"]}).json()
    assert pv["stage"] == "undo_preview" and pv["note"] == guided_care.NOTHING_UNDONE and pv["token"].startswith("undo-")
    assert pv["items"] == ["demo_lh_silver"]
    silver = next(n for n in pv["notebooks"] if n["name"] == "demo_lh_silver")
    assert "+import great_expectations" in silver["diff"] and silver["words"].startswith("demo_lh_silver: 1 line added, 0 removed")
    assert any(n["state"] == "same" and "Undo leaves it as it is" in n["words"] for n in pv["notebooks"])
    assert "no item is deleted or created" in pv["say"]
    assert fabric.writes == writes and lake.writes == lake_writes                # the dry run of Undo writes nothing
    # a wrong list of names, or a token used twice, writes nothing
    bad = care(c, {"action": "undo_confirm", "token": pv["token"], "names": ["demo_lh_gold"]}).json()
    assert bad["kind"] == "bad_request" and fabric.writes == writes
    again = care(c, {"action": "undo_confirm", "token": pv["token"], "names": pv["items"]}).json()
    assert again["kind"] == "stale" and fabric.writes == writes
    pv = care(c, {"action": "undo_preview", "product": r["product"]["id"], "change": row["change"]}).json()
    got = care(c, {"action": "undo_confirm", "token": pv["token"], "names": pv["items"], "reason": "The run needs it after all."}).json()
    assert got["stage"] == "undo_done" and got["written"] == ["demo_lh_silver"] and got["failed"] == []
    assert "import great_expectations" in notebook_text(fabric, "demo_lh_silver")
    new = fabric.writes[len(writes):]
    assert len(new) == 1 and new[0][1].endswith("/updateDefinition") and "/notebooks/" in new[0][1]
    assert not any(m == "DELETE" for m, _ in fabric.calls) and len(fabric.created()) == made
    assert [x["state"] for x in got["proposals"] if x["rule"] == "CC7"][-1] in ("undone", "open")
    assert got["log"][0]["what"] == "Undid the update in place" and got["log"][0]["reason"] == "The run needs it after all."
    assert lake.json_files("log")[-1]["kind"] == "undo"
    assert care(c, {"action": "undo_preview", "product": r["product"]["id"], "change": row["change"]}).json()["kind"] == "stale"


def test_undo_refuses_when_the_notebook_changed_since_its_dry_run(app, lake, monkeypatch):
    c, fabric, _ = app
    broken_import(c, fabric, monkeypatch)
    approve(c, fabric, view(c, report_of(c)))
    r = report_of(c)
    row = next(x for x in view(c, r)["proposals"] if x["state"] == "approved")
    pv = care(c, {"action": "undo_preview", "product": r["product"]["id"], "change": row["change"]}).json()
    set_notebook(fabric, "demo_lh_silver", notebook_text(fabric, "demo_lh_silver") + "\nprint('changed by hand')\n")
    writes = list(fabric.writes)
    got = care(c, {"action": "undo_confirm", "token": pv["token"], "names": pv["items"]}).json()
    assert got["kind"] == "stale" and fabric.writes == writes


def test_the_versions_diff_any_two(app, lake, monkeypatch):
    c, fabric, _ = app
    broken_import(c, fabric, monkeypatch)
    approve(c, fabric, view(c, report_of(c)))
    r = report_of(c)
    vs = view(c, r)["versions"]
    after, before = vs[0]["id"], vs[1]["id"]
    d = care(c, {"action": "versions", "product": r["product"]["id"], "a": before, "b": after}).json()
    silver = next(n for n in d["notebooks"] if n["name"] == "demo_lh_silver")
    assert "-import great_expectations" in silver["diff"] and d["from"].startswith("before the update for CC7")
    assert d["note"] == "Comparing versions changed nothing in Fabric."
    assert care(c, {"action": "versions", "product": r["product"]["id"], "a": "v-ffffffffffff", "b": after}).json()["kind"] == "bad_request"


def test_without_the_permission_the_record_is_kept_for_the_session_and_says_so(app, lake, monkeypatch):
    c, fabric, _ = app
    broken_import(c, fabric, monkeypatch)
    lake.refuse = True
    r = report_of(c)
    v = view(c, r)
    assert v["where"]["stored"] == "session" and v["where"]["words"][0].startswith("Not kept in your Fabric: OneLake refused")
    assert v["where"]["consent"]["scope"] == L.DELEGATED and "admin consent" in v["where"]["consent"]["hint"]
    got = care(c, {"action": "reject", "product": r["product"]["id"], "proposal": v["proposals"][0]["id"], "reason": "Not now."}).json()
    assert got["proposals"][0]["state"] == "rejected" and got["log"][0]["kept"] == "this session only"
    assert lake.files == {}
    assert report_of(c)["code"]["issues"] == []                               # still kept out, for this session


def test_the_approval_is_recorded_for_the_session_when_onelake_does_not_answer(app, monkeypatch):
    """The default doubles (tests/conftest.py): OneLake answers 404 to everything. The record is the session's."""
    c, fabric, _ = app
    broken_import(c, fabric, monkeypatch)
    v = view(c, report_of(c))
    got = approve(c, fabric, v, reason="")
    assert got["lifecycle"]["stored"] == "session"
    row = view(c, report_of(c))["log"][0]
    assert row["reason"] == "" and row["kept"] == "this session only" and row["who"] == "Alex Example"


def test_the_view_needs_a_report_and_the_persons_own_product(app, lake, monkeypatch):
    c, fabric, _ = app
    broken_import(c, fabric, monkeypatch)
    ps = care(c, {"action": "products"}).json()["products"]
    assert care(c, {"action": "lifecycle", "product": ps[0]["id"]}).json()["kind"] == "bad_request"
    assert care(c, {"action": "lifecycle", "product": "p-x"}).json()["kind"] == "not_found"
    assert care(c, {"action": "undo_preview", "product": ps[0]["id"], "change": "ev-000000000000"}).json()["kind"] == "stale"
    assert care(c, {"action": "lifecycle", "product": ps[0]["id"]}, Origin="https://evil.example").status_code == 403


def test_the_header_still_says_nothing_is_written_until_you_confirm():
    assert guided_app.HEADER == "Nothing is written to Fabric until you confirm."
    assert "Nothing is written to Fabric until you confirm." in guided_app.page_html("Alex Example")
