"""Round BLD1 (22 December 2026, experimental): the build screen in /app, "Build from this audit"
(fabric_backend/build_all.py, behind KRUSGRAPH_BUILD_ALL). AP2's doubles: AP1's Entra and synthetic SAP demo
(tests/ap1_support.py, one planted orphan: the link sap_vbap.MANDT+VBELN -> sap_vbak fails its check and waits for a
decision) and the in-memory Fabric (tests/ap2_support.py: writes allowed, deletes not). Invented names and ids only.

Checked:
- off: the /app page is byte for byte the page without the round, the three actions are /app/api/build's 400 for an
  unknown action, the files under /static/buildall/ are the site's 404, and today's dry run is unchanged;
- on: the page gains exactly its three parts; today's dry run is still the same answer;
- the ticked set is the dry run's: every item the dry run would write, all eight kinds, experimental ones marked;
- an open decision is never built: left out of the plan, listed, and absent from what Create writes; today's dry run
  (without the screen) builds that link as the rule proposed it, which this test records;
- a gated item is unticked with the gate's reason, takes the report with it, and is ticked only with "Create anyway";
- the confirm hash still locks the build (a decision changed after the screen, or other names, writes nothing);
- the billing gate is called just before the first write with exactly the ticked kinds, and its refusal writes nothing;
- the receipt: from verify_build, JSON and Markdown, no row value, nothing written for it;
- no banned word in any text of the screen, the script or the docs.

In Chromium (tests/bld1_build_all_browser.js) at 390 and 1280 px: the button under the dry run, the screen, the ticks,
the confirm dialog's words, Create, the read-back and the receipt's two links; axe-core and no sideways scroll.
"""
from __future__ import annotations

import json
import os
import socket
import threading
import time
from pathlib import Path

import pytest

from fabric_backend import build_all as BA

TESTS = Path(__file__).parent
ROOT = TESTS.parent
CH = {"workspace": "demo", "source": "demo_lh", "schema": "dbo"}
ITEM = "rel:sap_vbap.MANDT+VBELN>sap_vbak"
HELD_KEY = "sap_vbap_MANDT_VBELN_key"            # the combined key column the held link would add to the model
EIGHT = ["silver_notebook", "gold_views", "pipeline", "semantic_model", "report", "graphql", "ontology", "data_agent"]


# ------------------------------------------------------------------ pure rules -----------------------------------------

def _rv(*items, questions=()):
    return {"plan_id": "plan-x", "items": list(items), "open_questions": list(questions)}


def _link(review, status="failed", rule="R1", id_="rel:a.b_id>b"):
    return {"id": id_, "type": "relationship", "source": "a", "columns": ["b_id"], "target": "b", "target_columns": ["id"],
            "rule": rule, "review": review, "reason": "", "check": {"status": status}}


def test_hold_open_leaves_out_only_what_waits_for_a_decision():
    rv = _rv(_link("proposed"), _link("open", "passed", id_="rel:c"), _link("accepted", id_="rel:d"),
             _link("rejected", id_="rel:e"), _link("proposed", "passed", "R0", id_="rel:f"),
             _link("proposed", "not_checked", "R4", id_="rel:g"),
             {"id": "key:a", "type": "key", "table": "a", "columns": ["id"], "rule": "K0", "review": "proposed", "reason": ""})
    out = BA.hold_open(rv)
    review = {it["id"]: it["review"] for it in out["items"]}
    assert BA.held_ids(out) == ["rel:a.b_id>b", "rel:c", "rel:g"]
    assert review == {"rel:a.b_id>b": "rejected", "rel:c": "rejected", "rel:d": "accepted", "rel:e": "rejected",
                      "rel:f": "proposed", "rel:g": "rejected", "key:a": "proposed"}
    assert rv["items"][0]["review"] == "proposed"                      # a copy: the person's review is not changed
    assert BA.hold_open(out) == out                                     # nothing is ever accepted for the person


def test_left_out_lists_the_held_links_and_the_open_questions():
    rv = BA.hold_open(_rv(_link("proposed"), _link("rejected", id_="rel:e"),
                          questions=[{"about": "key:audit_log", "question": "Does audit_log have a key?"}]))
    out = {"left_out_by_review": [{"id": "rel:a.b_id>b", "what": "a.b_id \u2192 b", "because": "rejected in the review"},
                                  {"id": "rel:e", "what": "a.b_id \u2192 b", "because": "rejected in the review"}]}
    wait, mine = BA.left_out(out, rv)
    assert [x["id"] for x in wait] == ["rel:a.b_id>b", "key:audit_log"]
    assert wait[0]["why"] == "Some rows point at nothing, so a person decides whether the link is right."
    assert [x["id"] for x in mine] == ["rel:e"] and mine[0]["why"] == "rejected in the review"


def _cards(*kinds, action="create"):
    return [{"kind": k, "name": f"x_{k}", "label": k, "action": action, "badge": "New"} for k in kinds]


def test_a_gated_model_is_unticked_with_its_reason_and_takes_the_report_with_it():
    gate = {"gate": "relationships", "said": "x_model would be tables side by side.", "create": "Create anyway",
            "first": {"label": "Build the silver step first"}}
    out = {"outputs": [{"output": "semantic_model", "answer": {"gate": gate}}, {"output": "report", "answer": {}}]}
    scr = BA.screen(out, _cards("silver_notebook", "semantic_model", "report"), _rv())
    rows = {r["kind"]: r for r in scr["items"]}
    assert rows["silver_notebook"]["ticked"] is True
    assert rows["semantic_model"]["ticked"] is False and rows["semantic_model"]["why"] == gate["said"]
    assert rows["semantic_model"]["gate"] == {"gate": "relationships", "said": gate["said"],
                                              "first": "Build the silver step first", "anyway": "Create anyway"}
    assert rows["report"]["ticked"] is False and rows["report"]["why"] == BA.REPORT_NEEDS_MODEL
    items = [{"kind": k, "name": "x_" + k, "label": k} for k in ("silver_notebook", "semantic_model", "report")]
    assert BA.ticked_items(items, scr) == items[:1]


def test_an_item_that_writes_nothing_has_no_tick():
    scr = BA.screen({"outputs": []}, _cards("report", action="skip") + _cards("pipeline", action="choose"), _rv())
    assert [(r["tickable"], r["ticked"]) for r in scr["items"]] == [(False, False), (False, False)]
    assert scr["items"][0]["why"].startswith("Already built")


def test_experimental_follows_tool_status():
    from fabric_backend import tool_status
    assert BA.experimental("data_agent", "create") is tool_status.experimental("create_data_agent")
    assert BA.experimental("silver_notebook", "create") is tool_status.experimental("create_silver_notebook")
    assert BA.experimental("graphql", "create") is tool_status.create_api_plain().startswith("Creating a new API is experimental")
    assert BA.experimental("no_such_kind", "create") is True


def test_access_reads_and_starts_no_trial(monkeypatch):
    from fabric_backend import billing, entitlements, guided_app
    monkeypatch.setattr(guided_app, "allowed_tenants", lambda cfg=None: frozenset())
    monkeypatch.setattr(entitlements, "enabled", lambda: False)
    monkeypatch.setattr(billing, "enabled", lambda environ=None: False)
    assert BA.access("t-1")["words"] == "Trial or subscription: not checked."
    monkeypatch.setattr(billing, "enabled", lambda environ=None: True)
    monkeypatch.setattr(billing, "exempt", lambda tid: False)
    monkeypatch.setattr(billing, "_subscription", lambda tid: None)

    class Rows:
        def __init__(self, row):
            self.r = row

        def row(self, tid, cached=True):
            return self.r

        def touch(self, *a, **k):                                       # the write that starts a trial: never called
            raise AssertionError("access() started a trial")
    monkeypatch.setattr(billing, "trials", lambda: Rows(None))
    assert BA.access("t-1")["state"] == "no_trial"
    ends = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 5 * 86400 + 60))
    monkeypatch.setattr(billing, "trials", lambda: Rows({"trial_ends": ends}))
    got = BA.access("t-1")
    assert got["state"] == "trial" and got["days_left"] == 6 and got["words"].startswith("Trial: 6 days left")
    monkeypatch.setattr(billing, "trials", lambda: Rows({"trial_ends": "2020-01-01T00:00:00Z"}))
    assert BA.access("t-1")["state"] == "ended"
    monkeypatch.setattr(billing, "_subscription", lambda tid: {"status": "Subscribed"})
    assert BA.access("t-1")["state"] == "subscribed"
    monkeypatch.setattr(billing, "_subscription", lambda tid: 1 / 0)
    assert BA.access("t-1")["state"] == BA.NOT_CHECKED                  # not read is "not checked", never an answer
    from fabric_backend import app_trial
    monkeypatch.setattr(billing, "enabled", lambda environ=None: False)
    monkeypatch.setattr(app_trial, "view", lambda tid: {"running": True, "days_left": 9, "trial_ends": ends,
                                                        "words": "Your organisation's trial: 9 days left."})
    assert BA.access("t-1") == {"state": "trial", "days_left": 9, "trial_ends": ends,
                                "words": "Your organisation's trial: 9 days left."}
    monkeypatch.setattr(app_trial, "start", lambda *a, **k: (_ for _ in ()).throw(AssertionError("started a trial")))
    monkeypatch.setattr(app_trial, "view", lambda tid: None)
    assert BA.access("t-1")["state"] == BA.NOT_CHECKED


def test_capacity_is_not_checked_unless_the_dry_run_said_busy():
    assert BA.capacity(_cards("report"))["state"] == BA.NOT_CHECKED
    assert BA.capacity(_cards("report", action="capacity"))["state"] == "busy"


# ------------------------------------------------------------------ /app, signed in --------------------------------------

pytest.importorskip("jwt")
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

import ap1_support as s  # noqa: E402
import ap2_support as s2  # noqa: E402
from fabric_backend import flow_state, guided_app, guided_build, guided_studio  # noqa: E402

BUILD = {"workspace": s2.BUILD_WS, "lakehouse": "build_lh"}
HEAD = {"Origin": s.ORIGIN, "Content-Type": "application/json"}


@pytest.fixture(scope="module")
def keys():
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return priv, priv.public_key()


def _switch(monkeypatch, on: bool) -> None:
    if on:
        monkeypatch.setenv(BA.ENV, "1")
    else:
        monkeypatch.delenv(BA.ENV, raising=False)


def _page(monkeypatch, keys, on=False):
    _switch(monkeypatch, on)
    monkeypatch.delenv("MCP_PUBLIC_URL", raising=False)
    a, _, fake = s.entra_app(monkeypatch, keys)
    c = TestClient(a, base_url=s.ORIGIN, follow_redirects=False)
    assert s.sign_in(c, fake, s.tok(keys[0])).status_code == 302
    r = c.get(guided_app.PATH)
    assert r.status_code == 200
    return r.text, dict(r.headers), c


def _app(monkeypatch, keys, on=True):
    flow_state.clear()
    guided_build.BUILDS.clear()
    from fabric_backend import app_subscribe
    app_subscribe.PENDING.clear()
    monkeypatch.delenv(guided_studio.ENV, raising=False)
    monkeypatch.delenv("MCP_PUBLIC_URL", raising=False)
    _switch(monkeypatch, on)
    a, _, fake = s.entra_app(monkeypatch, keys, s.TID)
    fabric = s2.data(monkeypatch)
    c = TestClient(a, base_url=s.ORIGIN, follow_redirects=False)
    c.__enter__()
    assert s.sign_in(c, fake, s.tok(keys[0])).status_code == 302
    return c, fabric


@pytest.fixture
def app(monkeypatch, keys):
    c, fabric = _app(monkeypatch, keys)
    yield c, fabric, monkeypatch
    c.__exit__(None, None, None)


def build(c, body):
    return c.post(guided_app.BUILD, content=json.dumps(body), headers=HEAD)


def checked(c):
    assert s.step(c, {**CH, "step": "check"}).json()["stage"] == "check"


def dry(c):
    r = build(c, {"action": "dry_run", **CH, "target": BUILD})
    assert r.status_code == 200 and r.json()["stage"] == "dry_run", r.text
    return r.json()


def screen(c, **more):
    r = build(c, {"action": "build_all", **CH, "target": BUILD, **more})
    assert r.status_code == 200 and r.json().get("stage") == "dry_run", r.text
    return r.json()


def create(c, v, names=None):
    got = build(c, {"action": "confirm", "token": v["token"], "names": names or [x["name"] for x in v["creates"]]})
    if got.status_code != 200 or "run" not in got.json():
        return got
    out = {}
    for it in got.json()["items"]:
        op = build(c, {"action": "create", "run": got.json()["run"], "kind": it["kind"]}).json()
        for _ in range(400):
            st = build(c, {"action": "state", "operation_id": op["operation_id"]}).json()
            if st.get("status") == "done":
                break
            time.sleep(0.05)
        out[it["kind"]] = st["item"]
    return out


def _defs(fabric, type_) -> str:
    """Every definition part written for items of one type, decoded."""
    import base64
    ids = {it["id"] for it in fabric.created() if it.get("type") == type_}
    out = []
    for iid in ids:
        for p in (fabric.definitions.get(iid) or {}).get("parts") or []:
            try:
                out.append(base64.b64decode(p.get("payload") or "").decode("utf-8", "replace"))
            except ValueError:
                out.append(str(p.get("payload")))
    return "\n".join(out)


# --- off ---------------------------------------------------------------------------------------------------------------

def test_off_the_page_is_byte_for_byte_as_without_the_round(monkeypatch, keys):
    off, h_off, c = _page(monkeypatch, keys)
    monkeypatch.setattr(BA, "page_parts", lambda: None)
    without, h_without, _ = _page(monkeypatch, keys)
    assert off == without and h_off["content-security-policy"] == h_without["content-security-policy"]
    assert "buildall" not in off and "ball-root" not in off and BA.BUTTON not in off
    for path in ("/static/buildall/build-all.js", "/static/buildall/build-all.css"):
        r, other = c.get(path), c.get("/static/no-such-file.js")
        assert r.status_code == other.status_code == 404 and r.text == other.text


def test_off_the_actions_are_unknown_and_the_dry_run_is_as_before(monkeypatch, keys):
    c, fabric = _app(monkeypatch, keys, on=False)
    try:
        checked(c)
        unknown = build(c, {"action": "no_such_action"})
        for act in BA.ACTIONS:
            r = build(c, {"action": act, **CH})
            assert (r.status_code, r.text) == (unknown.status_code, unknown.text) == (400, r.text)
        v = dry(c)
        assert "build_all" not in v and [x["kind"] for x in v["items"]] == [k for k in EIGHT if k not in ("graphql", "ontology")]
        kept = [v for v, _ in guided_build.BUILDS._d.values()]
        assert kept and all("all" not in v["dry"] and "build_all" not in v["dry"] for v in kept)
        assert fabric.writes == []
    finally:
        c.__exit__(None, None, None)


def _clean(v: dict) -> dict:
    return {k: x for k, x in v.items() if k != "token"}


def test_on_todays_dry_run_is_the_same_answer(monkeypatch, keys):
    c, _ = _app(monkeypatch, keys, on=False)
    try:
        checked(c)
        off = dry(c)
    finally:
        c.__exit__(None, None, None)
    c, _ = _app(monkeypatch, keys, on=True)
    try:
        checked(c)
        on = dry(c)
    finally:
        c.__exit__(None, None, None)
    assert _clean(on) == _clean(off) and on["token"] == off["token"]


def test_on_the_page_gains_exactly_its_three_parts(monkeypatch, keys):
    off, h_off, _ = _page(monkeypatch, keys)
    on, h_on, c = _page(monkeypatch, keys, on=True)
    parts = BA.page_parts()
    assert on.count(parts["head"]) == on.count(parts["body"]) == on.count(parts["script"].strip()) == 1
    assert on.replace(parts["head"], "").replace("\n" + parts["body"], "").replace(parts["script"], "") == off
    assert h_on["content-security-policy"] == h_off["content-security-policy"]
    js = c.get("/static/buildall/build-all.js")
    assert js.status_code == 200 and c.get("/static/buildall/build-all.css").status_code == 200
    assert "innerHTML" not in js.text and "MutationObserver" in js.text and "/app/api/build" in parts["body"]


# --- on ----------------------------------------------------------------------------------------------------------------

def test_the_ticked_set_is_the_dry_runs_every_item_it_would_write(app):
    c, fabric, _ = app
    checked(c)
    v = screen(c)
    scr = v["build_all"]
    assert [x["kind"] for x in v["items"]] == [r["kind"] for r in scr["items"]] == EIGHT
    writes = [{"kind": x["kind"], "name": x["name"], "label": x["label"]} for x in v["items"] if x["action"] in guided_build.WRITES]
    assert v["creates"] == writes and len(writes) == 8
    assert [r["kind"] for r in scr["items"] if r["ticked"]] == [x["kind"] for x in writes]
    assert {r["kind"] for r in scr["items"] if r["experimental"]} == {k for k in EIGHT if BA.experimental(k, "create")}
    assert "data_agent" in {r["kind"] for r in scr["items"] if r["experimental"]}
    assert scr["button"] == "Build from this audit" and scr["access"]["state"] == "access"
    assert scr["capacity"]["state"] == BA.NOT_CHECKED and "not checked" in scr["capacity"]["words"]
    assert v["say"] == "The dry run: 8 items would be written."
    assert fabric.writes == []                                           # the screen writes nothing


def test_the_screen_works_without_the_studio_switch_and_names_the_api_and_the_ontology(app):
    c, _, monkeypatch = app
    assert not guided_studio.on()
    checked(c)
    names = {x["kind"]: x["name"] for x in screen(c)["items"]}
    assert names["graphql"] == "demo_lh_api" and names["ontology"] == "demo_lh_ontology"


def test_an_open_decision_is_left_out_listed_and_never_built(app):
    c, fabric, _ = app
    checked(c)
    today = dry(c)
    model_today = next(x for x in today["items"] if x["kind"] == "semantic_model")["definition"]
    assert HELD_KEY in model_today                                       # today's dry run builds the open link (recorded)
    v = screen(c)
    held = v["build_all"]["held"]
    assert [x["id"] for x in held] == [ITEM] and "rows point at nothing" in held[0]["why"]
    assert v["build_all"]["held_title"] == "Left out until you decide"
    for x in v["items"]:
        assert HELD_KEY not in (x.get("definition") or ""), x["kind"]
    done = create(c, v)
    assert set(done) == set(EIGHT) and all(x["action"] == "create" for x in done.values()), done
    assert HELD_KEY not in _defs(fabric, "SemanticModel") and _defs(fabric, "SemanticModel")
    ver = build(c, {"action": "verify"}).json()
    assert "error" not in ver, ver


def test_a_decision_taken_is_built_and_no_longer_left_out(app):
    c, _, _ = app
    checked(c)
    s.step(c, {**CH, "step": "decide"})
    s.step(c, {**CH, "step": "decide", "decide": {"item": ITEM, "review": "accepted"}})
    v = screen(c)
    assert v["build_all"]["held"] == []
    assert HELD_KEY in next(x for x in v["items"] if x["kind"] == "semantic_model")["definition"]


def test_a_gated_item_is_unticked_and_ticked_only_with_create_anyway(app):
    c, fabric, monkeypatch = app
    from fabric_backend import after_create
    gate = {"gate": "silver_missing", "said": "demo_lh_model would read the silver tables, which are not there yet.",
            "create": "Create anyway", "first": {"label": "Build the silver step first"}}
    monkeypatch.setattr(after_create, "model_gate", lambda *a, **k: dict(gate))
    checked(c)
    v = screen(c)
    rows = {r["kind"]: r for r in v["build_all"]["items"]}
    assert rows["semantic_model"]["ticked"] is False and rows["semantic_model"]["why"] == gate["said"]
    assert rows["report"]["ticked"] is False and rows["report"]["why"] == BA.REPORT_NEEDS_MODEL
    assert [x["kind"] for x in v["creates"]] == [k for k in EIGHT if k not in ("semantic_model", "report")]
    # the confirm names the ticked items, not the dry run's every item
    every = [x["name"] for x in v["items"] if x["action"] in guided_build.WRITES]
    assert build(c, {"action": "confirm", "token": v["token"], "names": every}).json()["kind"] == "bad_request"
    pick = lambda ticked, anyway=(): build(c, {"action": "build_pick", "token": v["token"], "ticked": ticked,
                                               "anyway": list(anyway)}).json()
    assert "Create anyway" in pick(EIGHT)["error"]
    assert pick([k for k in EIGHT if k != "semantic_model"], ["semantic_model"])["kind"] == "bad_request"   # report needs the model
    assert pick([])["kind"] == "bad_request" and pick(["no_such"])["kind"] == "bad_request"
    got = pick(EIGHT, ["semantic_model"])
    assert [x["kind"] for x in got["creates"]] == EIGHT and got["token"] == v["token"]
    only = pick(["silver_notebook", "gold_views"])
    assert [x["kind"] for x in only["creates"]] == ["silver_notebook", "gold_views"]
    done = create(c, {**v, "creates": only["creates"]})
    assert set(done) == {"silver_notebook", "gold_views"}
    assert {it["type"] for it in fabric.created()} == {"Notebook"}          # nothing unticked was written


def test_the_confirm_hash_still_locks_the_build(app):
    c, fabric, _ = app
    checked(c)
    v = screen(c)
    assert build(c, {"action": "confirm", "token": "dry-" + "0" * 32, "names": [x["name"] for x in v["creates"]]}).json()["kind"] == "stale"
    s.step(c, {**CH, "step": "decide"})
    s.step(c, {**CH, "step": "decide", "decide": {"item": ITEM, "review": "accepted"}})   # changed after the screen
    got = build(c, {"action": "confirm", "token": v["token"], "names": [x["name"] for x in v["creates"]]}).json()
    assert got["kind"] == "stale" and got["error"] == guided_build.STALE
    assert fabric.writes == []
    assert build(c, {"action": "build_pick", "token": v["token"], "ticked": ["report"]}).json()["kind"] == "stale"


def test_the_billing_gate_is_called_just_before_the_first_write_with_the_ticked_kinds(app):
    c, fabric, monkeypatch = app
    asked = []
    refuse = {"on": True}

    def refusal(tid, oid, kinds=()):
        asked.append((tuple(kinds), len(fabric.writes)))
        return {"error": "Creating needs a subscription. Nothing was created or changed.", "kind": "upgrade",
                "hint": "x"} if refuse["on"] else None
    monkeypatch.setattr(guided_app, "write_refusal", refusal)
    checked(c)
    v = screen(c)
    assert asked == []                                                   # the screen and the ticks never ask it
    build(c, {"action": "build_pick", "token": v["token"], "ticked": ["silver_notebook", "graphql", "ontology"]})
    assert asked == []
    r = build(c, {"action": "confirm", "token": v["token"], "names": ["demo_lh_silver", "demo_lh_api", "demo_lh_ontology"]})
    assert r.status_code == 402 and r.json()["kind"] == "upgrade"
    assert asked == [(("silver_notebook", "graphql", "ontology"), 0)] and fabric.writes == []
    assert guided_app.app_tools(asked[0][0]) == ("create_silver_notebook", "create_backend", "create_ontology")
    refuse["on"] = False                                                 # the token stays good after a refusal
    done = create(c, {**v, "creates": [{"name": n} for n in ("demo_lh_silver", "demo_lh_api", "demo_lh_ontology")]})
    assert set(done) == {"silver_notebook", "graphql", "ontology"}
    assert asked[1] == (("silver_notebook", "graphql", "ontology"), 0)   # confirm, before any write
    assert [k for k, _ in asked[2:]] == [("silver_notebook",), ("graphql",), ("ontology",)]   # each item's Create


def test_the_receipt_from_verify_build(app):
    c, fabric, _ = app
    checked(c)
    v = screen(c)
    assert build(c, {"action": "receipt"}).json()["kind"] == "not_found"
    create(c, v)
    assert build(c, {"action": "receipt"}).json()["kind"] == "not_found"      # verify first
    writes = len(fabric.writes)
    ver = build(c, {"action": "verify"}).json()
    got = build(c, {"action": "receipt"}).json()
    assert len(fabric.writes) == writes                                      # nothing written for the receipt
    assert got["file_name"] == "demo_lh_build_receipt.json" and got["report_file_name"] == "demo_lh_build_receipt.md"
    doc = json.loads(got["file"])
    assert doc["dry_run"] == v["token"] and doc["source"] == CH and doc["plan_id"].startswith("plan-")
    assert {i["kind"] for i in doc["items"]} >= set(EIGHT) and all(i["id"] for i in doc["items"])
    assert [x["what"] for x in doc["left_out_until_you_decide"]] == ["sap_vbap.MANDT+VBELN \u2192 sap_vbak"]
    assert doc["verify_build"]["checked_by"] == "Checked by rules, not by AI"
    assert doc["verify_build"]["counts"] == {k: x for k, x in ver["counts"].items() if isinstance(x, int)}
    assert doc["note"] == BA.RECEIPT_NOTE and "not written to Fabric" in got["report"]
    assert got["report"].startswith("# Krusgraph build receipt") and "## Left out until you decide" in got["report"]
    from fabric_backend import sap_demo
    values = {str(x) for _, _, rows in sap_demo.tables().values() for r in rows for x in r if isinstance(x, str) and len(x) > 3}
    text = got["file"] + got["report"] + json.dumps(v["build_all"])           # the definitions are today's dry run's own
    assert not [x for x in values if f'"{x}"' in text or f" {x} " in text]


def test_the_sample_and_an_update_in_place_are_not_the_screen(app):
    c, _, _ = app
    assert build(c, {"action": "build_all", "sample": True}).json()["kind"] == "sample"
    assert build(c, {"action": "build_all", **CH, "product": "p-1"}).status_code == 400
    assert build(c, {"action": "build_all"}).status_code == 400                   # no place and no dry run before


def test_from_the_dry_runs_bubble_the_screen_takes_that_dry_runs_place(app):
    c, _, _ = app
    checked(c)
    today = dry(c)
    r = build(c, {"action": "build_all"})
    assert r.status_code == 200 and r.json()["target"] == today["target"] and len(r.json()["creates"]) == 8


def test_no_token_tenant_or_session_id_in_the_answers_or_log_lines(app, capsys, keys):
    c, _, _ = app
    checked(c)
    capsys.readouterr()
    v = build(c, {"action": "build_all", **CH, "target": BUILD})
    text = v.text + capsys.readouterr().out
    assert s.TID not in text and s.tok(keys[0]) not in text and c.cookies.get(guided_app.SESSION_COOKIE) not in text
    lines = [json.loads(x) for x in text.splitlines() if x.startswith("{") and "krusgraph.app.build_all" in x]
    assert lines and set(lines[-1]) == {"event", "items", "ticked", "held"}


# --- words ---------------------------------------------------------------------------------------------------------------

BANNED = ("one-click", "one click", "hyper", "fast", "quick", "in minutes", "seamless", "proven", "verified",
          "certified", "the only", "works with", "integrated with", "partner", "saves", "self-learning", "stores nothing")


def _words_of(text: str) -> str:
    return text.lower().replace("c.verified", "").replace("not verified", "").replace("app-saves", "")   # names in code, not words


def test_no_banned_word_in_the_screen_the_script_or_the_docs():
    from fabric_backend import pages
    texts = {
        "build_all.py": Path(BA.__file__).read_text(encoding="utf-8"),
        "build-all.js": (pages.STATIC_DIR / BA.STATIC_SUB / "build-all.js").read_text(encoding="utf-8"),
        "BUILD-ALL.md": (ROOT / "docs" / "BUILD-ALL.md").read_text(encoding="utf-8"),
    }
    consts = " ".join(str(getattr(BA, k)) for k in dir(BA) if k.isupper() and isinstance(getattr(BA, k), (str, dict)))
    texts["constants"] = consts
    for name, t in texts.items():
        low = _words_of(t)
        for w in BANNED:
            if w == "fast":
                import re
                assert not re.search(r"\bfast", low), name
            elif w == "verified" and name in ("build_all.py", "BUILD-ALL.md"):
                continue                                              # verify_build's own state word, named in code and docs
            else:
                assert w not in low, (name, w)
    assert "Hyper" not in texts["build-all.js"] and "Create these " in texts["build-all.js"]
    assert "Build from this audit" in texts["build-all.js"]


# ------------------------------------------------------------------ in Chromium ------------------------------------------

import test_vl4c_studio_view as vl4c  # noqa: E402

SHOTS = os.environ.get("BLD1_SHOTS", "")


@pytest.fixture(scope="module")
def served():
    if not vl4c._browser_ready():
        if os.environ.get("CI"):
            pytest.fail("BLD1: Chromium did not start in CI")
        pytest.skip("Chromium (playwright) is not available here; CI runs this test")
    if not vl4c.AXE_JS.is_file():
        if os.environ.get("CI"):
            pytest.fail("BLD1: the pinned axe-core is not installed")
        pytest.skip("the pinned axe-core is not installed")
    import uvicorn
    mp = pytest.MonkeyPatch()
    mp.setenv(BA.ENV, "1")
    mp.delenv(guided_studio.ENV, raising=False)
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    app_, auth, fake = s.entra_app(mp, (priv, priv.public_key()), s.TID)
    box = {"fabric": s2.data(mp)}
    token = s.tok(priv)

    def redeem(url, data):
        fake.codes[data.get("code")] = token
        return s.FakeEntra.post(fake, url, data)
    mp.setattr(guided_app.App, "_entra_post", lambda self, data: redeem(None, data))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    srv = uvicorn.Server(uvicorn.Config(app_, host="127.0.0.1", port=port, log_level="warning", lifespan="on"))
    t = threading.Thread(target=srv.run, daemon=True)
    t.start()
    for _ in range(200):
        if srv.started:
            break
        time.sleep(0.05)

    def fresh():
        import requests
        box["fabric"] = s2.Workspaces(box["fabric"].lakehouse_get)
        for verb in ("get", "post", "patch", "put", "delete"):
            mp.setattr(requests, verb, getattr(box["fabric"], verb))
        flow_state.clear()
        guided_build.BUILDS.clear()
        from fabric_backend import app_subscribe
        app_subscribe.PENDING.clear()                                    # APBUY1: no way back from an earlier run
    try:
        yield {"origin": f"http://localhost:{port}", "fresh": fresh, "box": box}
    finally:
        srv.should_exit = True
        t.join(timeout=10)
        mp.undo()
        guided_app.SESSIONS.clear()


RUNS = [("390", 390, 844, "light"), ("1280", 1280, 900, "light"), ("1280", 1280, 900, "dark")]


@pytest.fixture(scope="module", params=RUNS, ids=[f"{r[0]}-{r[3]}" for r in RUNS])
def run(request, served):
    import subprocess
    name, w, h, scheme = request.param
    served["fresh"]()
    r = subprocess.run(["node", str(TESTS / "bld1_build_all_browser.js"), served["origin"], str(w), str(h), scheme,
                        str(vl4c.AXE_JS), (SHOTS + "-" + name + "-" + scheme) if SHOTS else ""],
                       capture_output=True, text=True, timeout=600, cwd=ROOT)
    assert r.returncode == 0, r.stderr[-3000:]
    out = json.loads(r.stdout)
    out["width"] = w
    out["made"] = sorted(it["type"] for it in served["box"]["fabric"].created())
    return out


def test_browser_the_screen_the_confirm_create_and_the_receipt(run):
    assert not run.get("fatal"), run.get("fatal")
    assert run["errors"] == []
    assert run["offer"] == "Build from this audit"
    assert run["kinds"] == EIGHT and run["ticked"] == EIGHT
    assert run["held"] == ["sap_vbap.MANDT+VBELN \u2192 sap_vbak"] and run["firstTicked"] == 8   # from KrusgraphBuildAll.open
    assert run["heldAfter"] == ["Nothing: no decision is open."]          # after Accept with quarantine
    assert run["experimental"] >= 1
    assert run["before"][0] == "Your organisation has access to Create on this server." and run["before"][1].startswith("Capacity: not checked")
    assert run["button"] == "Create these 6 items\u2026"                 # the report unticked with its model
    assert run["reportDisabled"] is True
    assert run["dialog"] == "Create these 6 items in Fabric?" and run["yes"] == "Yes, create them"
    assert len(run["dialogNames"]) == 6 and not {"demo_lh_model", "demo_lh_report"} & set(run["dialogNames"])
    assert "SemanticModel" not in run["made"] and "Report" not in run["made"]
    assert run["receipt"] == ["Save demo_lh_build_receipt.json", "Save demo_lh_build_receipt.md"]


def test_browser_no_axe_violation_and_no_sideways_scroll(run):
    assert run["axe"] == [], run["axe"]
    assert run["overflow"] <= 0 and run["screenOverflow"] <= 1
    assert run["targetMin"] >= 44
