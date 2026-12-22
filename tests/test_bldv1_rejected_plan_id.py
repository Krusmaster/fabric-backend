"""Round BLDV1: a link rejected at Decide, then dry run, Create and verify in /app (fabric_backend/guided_build.py). The
notebooks Create writes carry the plan's id in a code line ("plan_id": "plan-..."), and verify_build compares them with
the dry run it rebuilds. Create took that id from the review (workload_api.plan_mark, handed to create_pipeline through
server.PIPELINE_JOBS), and verify rebuilt the dry run without it, so create_pipeline fell back to the id of the plan with
the rejection taken out (pipeline.plan_mark_of): another id whenever something was rejected, and the silver notebook and
the pipeline's check notebook read back as "differs". Verify now hands the same mark as Create. Checked here: reject,
create all, verify, and both notebooks read back as verified, with the review's plan id in Fabric. The doubles are AP1's
and AP2's (tests/ap1_support.py, tests/ap2_support.py): the synthetic SAP demo, invented ids only.
"""
from __future__ import annotations

import json
import re
import time

import pytest

pytest.importorskip("jwt")
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

import ap1_support as s  # noqa: E402
import ap2_support as s2  # noqa: E402
from fabric_backend import flow_state, guided_app, guided_build  # noqa: E402

CH = {"workspace": "demo", "source": "demo_lh", "schema": "dbo"}
ITEM = "rel:sap_vbap.MANDT+VBELN>sap_vbak"
BUILD = {"workspace": s2.BUILD_WS, "lakehouse": "build_lh"}
NOTEBOOKS = ("demo_lh_silver", "demo_lh_pipeline_check")
PLAN_LINE = re.compile(r'"plan_id": "(plan-[0-9a-f]+)"')


@pytest.fixture(scope="module")
def keys():
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return priv, priv.public_key()


@pytest.fixture
def app(monkeypatch, keys):
    flow_state.clear()
    guided_build.BUILDS.clear()
    a, _auth, fake = s.entra_app(monkeypatch, keys)
    fabric = s2.data(monkeypatch)
    c = TestClient(a, base_url=s.ORIGIN, follow_redirects=False)
    c.__enter__()
    assert s.sign_in(c, fake, s.tok(keys[0])).status_code == 302
    yield c, fabric
    c.__exit__(None, None, None)


def build(c, body: dict):
    return c.post(guided_app.BUILD, content=json.dumps(body), headers={"Origin": s.ORIGIN, "Content-Type": "application/json"})


def create_all(c, left_out: list[str]) -> dict:
    v = build(c, {"action": "dry_run", **CH, "target": BUILD}).json()
    assert v.get("left_out", []) == left_out, v.get("left_out")                      # the rejection reaches the build
    got = build(c, {"action": "confirm", "token": v["token"], "names": [x["name"] for x in v["creates"]]}).json()
    assert "run" in got, got
    for it in got["items"]:
        op = build(c, {"action": "create", "run": got["run"], "kind": it["kind"]}).json()
        for _ in range(200):
            if build(c, {"action": "state", "operation_id": op["operation_id"]}).json().get("status") == "done":
                break
            time.sleep(0.05)
        else:
            raise AssertionError(f"{it['kind']} did not finish")
    return v


def plan_ids_in_fabric(fabric) -> dict[str, set[str]]:
    out = {}
    for it in fabric.created():
        if it.get("displayName") in NOTEBOOKS:
            text = "\n".join(s2.parts_text(fabric.definitions.get(it["id"])).values())
            out[it["displayName"]] = set(PLAN_LINE.findall(text))
    return out


def test_a_rejected_link_then_create_then_verify_reads_the_notebooks_back_as_verified(app):
    c, fabric = app
    s.step(c, {**CH, "step": "decide", "decide": {"item": ITEM, "review": "rejected"}})
    create_all(c, ["sap_vbap.MANDT+VBELN → sap_vbak"])
    ids = plan_ids_in_fabric(fabric)
    assert set(ids) == set(NOTEBOOKS), ids
    assert all(len(v) == 1 for v in ids.values()) and len(set().union(*ids.values())) == 1, ids   # one plan, both notebooks
    v = build(c, {"action": "verify"}).json()
    state = {x["item"]: x["state"] for x in v["lines"] if x["item"] in NOTEBOOKS}
    assert state == {n: "verified" for n in NOTEBOOKS}, [x["said"] for x in v["lines"] if x["item"] in NOTEBOOKS]
    assert not any("plan_id" in x["said"] for x in v["lines"]), [x["said"] for x in v["lines"]]


def test_without_a_rejection_the_notebooks_read_back_as_verified_as_before(app):
    c = app[0]
    create_all(c, [])
    v = build(c, {"action": "verify"}).json()
    assert {x["item"]: x["state"] for x in v["lines"] if x["item"] in NOTEBOOKS} == {n: "verified" for n in NOTEBOOKS}
