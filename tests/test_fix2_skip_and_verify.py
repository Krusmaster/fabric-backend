"""Round FIX2: two bugs on main found by round BLD1.

1. "Skip for now" at /app's Decide step was recorded as review "skipped", which the review file (review.REVIEW) does
   not take, so the next dry run failed with ReviewFileError. A skipped decision is still open: the review file takes
   it as "open", and (SKIP1) the dry run and Create leave the link out until it is decided.
2. verify_build said "differs" for the silver notebook and the pipeline's check notebook after a rejected or left-out
   link, when the only difference was the plan id written into their code. That one line is now compared as the plan
   id the build actually used; any other difference in the code still reads "differs".
"""
from __future__ import annotations

import base64
import json
import re
import time

import pytest

pytest.importorskip("jwt")
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

import ap1_support as s  # noqa: E402
import ap2_support as s2  # noqa: E402
from fabric_backend import flow_state, guided_app, guided_build, review, workload_api  # noqa: E402

CH = {"workspace": "demo", "source": "demo_lh", "schema": "dbo"}
ITEM = "rel:sap_vbap.MANDT+VBELN>sap_vbak"
BUILD = {"workspace": s2.BUILD_WS, "lakehouse": "build_lh"}
WHO = flow_state.who_of({"oid": "person-1", "tid": s.TID}, None)


@pytest.fixture(scope="module")
def keys():
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return priv, priv.public_key()


@pytest.fixture
def app(monkeypatch, keys):
    flow_state.clear()
    guided_build.BUILDS.clear()
    a, auth, fake = s.entra_app(monkeypatch, keys)
    fabric = s2.data(monkeypatch)
    token = s.tok(keys[0])
    c = TestClient(a, base_url=s.ORIGIN, follow_redirects=False)
    c.__enter__()
    assert s.sign_in(c, fake, token).status_code == 302
    yield c, fabric
    c.__exit__(None, None, None)


def build(c, body: dict):
    h = {"Origin": s.ORIGIN, "Content-Type": "application/json"}
    return c.post(guided_app.BUILD, content=json.dumps(body), headers=h)


def dry(c):
    r = build(c, {"action": "dry_run", **CH, "target": BUILD})
    assert r.status_code == 200, r.text
    v = r.json()
    assert not v.get("error"), v
    return v


# ------------------------------------------------------------------ 1. Skip for now ------------------------------------

def test_skip_for_now_then_the_dry_run_works_and_the_link_stays_open(app, monkeypatch):
    c, fabric = app
    seen = []
    real = workload_api.run_build_many
    monkeypatch.setattr(workload_api, "run_build_many", lambda req: seen.append(req) or real(req))
    after = s.step(c, {**CH, "step": "decide", "decide": {"item": ITEM, "review": "skipped"}}).json()
    assert after["decisions"][0]["item"] == ITEM
    assert flow_state.state(WHO, "demo", "demo_lh", "dbo")["decisions"][0]["review"] == "skipped"
    v = dry(c)                                       # was: ReviewFileError "review must be one of ..."
    assert [x["name"] for x in v["items"]]
    # SKIP1: the build leaves the skipped link out until it is decided, as the Decide option says; it stays open in the
    # review file and in the flow state (tests/test_skip1_skip_then_dry_run.py)
    assert v["decided"] == ["sap_vbap.MANDT+VBELN → sap_vbak: skipped for now; the next steps leave it out until you decide."]
    held = {i["id"]: i for i in seen[0]["review"]["items"]}[ITEM]
    assert (held["review"], held["reason"]) == ("rejected", review.HELD_OPEN)
    assert v.get("left_out") == ["sap_vbap.MANDT+VBELN → sap_vbak"]
    assert fabric.writes == []


def test_a_skipped_decision_reaches_the_review_file_as_open():
    kept = {"decisions": [{"item": ITEM, "review": "skipped", "reason": "decided on the start card"},
                          {"item": "rel:a.b>c", "review": "rejected", "reason": "x"}]}
    got = guided_build.recorded_decisions(kept)
    assert got == [{"item": ITEM, "review": "open", "reason": "decided on the start card"},
                   {"item": "rel:a.b>c", "review": "rejected", "reason": "x"}]
    assert kept["decisions"][0]["review"] == "skipped"          # the flow state itself is not changed


def test_skip_and_reject_give_the_same_dry_run_items_except_the_decision(app):
    c, _ = app
    s.step(c, {**CH, "step": "decide", "decide": {"item": ITEM, "review": "skipped"}})
    skipped = dry(c)
    s.step(c, {**CH, "step": "decide", "decide": {"item": ITEM, "review": "rejected"}})
    rejected = dry(c)
    assert [x["name"] for x in skipped["items"]] == [x["name"] for x in rejected["items"]]


# ------------------------------------------------------------------ 2. verify_build and the plan id --------------------

def create_all(c, v) -> list[dict]:
    got = build(c, {"action": "confirm", "token": v["token"], "names": [x["name"] for x in v["creates"]]}).json()
    assert "run" in got, got
    for it in got["items"]:
        op = build(c, {"action": "create", "run": got["run"], "kind": it["kind"]}).json()
        for _ in range(400):
            if build(c, {"action": "state", "operation_id": op["operation_id"]}).json().get("status") == "done":
                break
            time.sleep(0.05)
        else:
            raise AssertionError(f"{it['kind']} did not finish")


NOTEBOOKS = ("demo_lh_silver", "demo_lh_pipeline_check")


def _lines(c) -> dict:
    v = build(c, {"action": "verify"}).json()
    assert v.get("title") == "Checked by rules, not by AI", v
    return {x["item"]: x for x in v["lines"]}


@pytest.mark.parametrize("review", ["rejected", "skipped"])
def test_verify_after_a_rejected_or_open_link_reads_the_notebooks_as_matching(app, review):
    """BLD1: after a rejected link the silver and check notebooks read "differs" on the plan id line alone. The build
    writes the review's plan id; the verifier now rebuilds its dry run with that same id."""
    c, _ = app
    s.step(c, {**CH, "step": "decide", "decide": {"item": ITEM, "review": review}})
    create_all(c, dry(c))
    lines = _lines(c)
    for name in NOTEBOOKS:
        assert lines[name]["state"] == "verified", lines[name]
        assert "plan_id" not in lines[name]["said"]


def _notebook_id(fabric, name: str) -> str:
    return next(x["id"] for ws in fabric.items.values() for x in ws if x.get("displayName") == name and x.get("type") == "Notebook")


def _edit_code(fabric, name: str, edit) -> None:
    iid = _notebook_id(fabric, name)
    d = fabric.definitions[iid]
    parts = []
    for p in d["parts"]:
        text = base64.b64decode(p["payload"]).decode("utf-8")
        if p["path"].startswith("notebook-content"):
            new = edit(text)
            assert new != text
            text = new
        parts.append({**p, "payload": base64.b64encode(text.encode("utf-8")).decode("ascii")})
    fabric.definitions[iid] = {**d, "parts": parts}


def test_after_a_rejected_link_a_real_code_difference_still_reads_differs(app):
    c, fabric = app
    s.step(c, {**CH, "step": "decide", "decide": {"item": ITEM, "review": "rejected"}})
    create_all(c, dry(c))
    _edit_code(fabric, "demo_lh_silver", lambda text: text.replace("\nimport ", "\nprint('edited in Fabric')\nimport ", 1))
    lines = _lines(c)
    assert lines["demo_lh_silver"]["state"] == "differs", lines["demo_lh_silver"]
    assert "edited in Fabric" in lines["demo_lh_silver"]["said"]
    assert lines["demo_lh_pipeline_check"]["state"] == "verified"


def test_a_notebook_carrying_another_plans_id_still_reads_differs(app):
    """The plan id line is compared, not ignored: a notebook with an id other than the one Create used differs."""
    c, fabric = app
    s.step(c, {**CH, "step": "decide", "decide": {"item": ITEM, "review": "rejected"}})
    create_all(c, dry(c))
    _edit_code(fabric, "demo_lh_pipeline_check",
               lambda text: re.sub(r'"plan_id": "plan-[0-9a-f]+"', '"plan_id": "plan-000000000000"', text, count=1))
    lines = _lines(c)
    assert lines["demo_lh_pipeline_check"]["state"] == "differs", lines["demo_lh_pipeline_check"]
    assert "plan-000000000000" in lines["demo_lh_pipeline_check"]["said"]


def test_verify_mark_is_the_reviews_own_id():
    assert workload_api.verify_mark({"plan_id": "plan-abc", "schema_fingerprint": "sha-1", "x": 1}) == \
        {"plan_id": "plan-abc", "schema_fingerprint": "sha-1"}
    assert workload_api.verify_mark({"schema_fingerprint": "sha-1"}) is None
    assert workload_api.verify_mark({}) is None
