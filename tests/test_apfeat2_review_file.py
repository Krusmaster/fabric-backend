"""Round APFEAT2 (18 December 2026): "Download the review file" in /app. After the check, at Decide and at the dry run a
chip offers review_plan's own file (the plan, the decisions this path recorded, the checks counted) and its Markdown
report; the build endpoint's new action `review_file` makes it with the person's own sign-in through the same
server._review_file the dry run builds on (guided_build.review), reads only and keeps nothing; the page saves it from
two links (a Blob each, the file names review_plan suggests).

Checked here: the file is the review_plan tool's for the same inputs and decisions (same items, reviews, checks, file
names, report), a decision tapped in /app is in it, nothing is written to Fabric, the action keeps every lock of the
build endpoint (Origin, JSON, a session, the three names), a file too large for one answer is review_plan's split (no
file, the note says why), and no token or tenant id reaches the answer. In Chromium (tests/apfeat2_review_browser.js):
the chip at the check, at Decide and at the dry run, the two downloads with their names and content, focus on the
first link, axe-core, light and dark, 390 and 1280 px."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

pytest.importorskip("jwt")
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

import ap1_support as s  # noqa: E402
import ap2_support as s2  # noqa: E402
from fabric_backend import flow_state, guided_app, guided_build, review, server  # noqa: E402

CH = {"workspace": "demo", "source": "demo_lh", "schema": "dbo"}
ITEM = "rel:sap_vbap.MANDT+VBELN>sap_vbak"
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
    yield c, fabric, token, auth
    c.__exit__(None, None, None)


def build(c, body: dict, **headers):
    h = {"Origin": s.ORIGIN, "Content-Type": "application/json", **headers}
    return c.post(guided_app.BUILD, content=json.dumps(body), headers=h)


def test_the_file_is_review_plans_own_with_the_decision_tapped_here(app):
    c, fabric, token, auth = app
    assert s.step(c, {**CH, "step": "decide", "decide": {"item": ITEM, "review": "accepted"}}).status_code == 200
    r = build(c, {"action": "review_file", **CH})
    assert r.status_code == 200, r.text
    assert r.headers["cache-control"] == "no-store"
    v = r.json()
    assert v["stage"] == "review_file" and v["decided"] == 1
    assert v["file_name"] == "krusgraph-review.demo-lh.dbo.json" and v["report_file_name"] == "krusgraph-review.demo-lh.dbo.md"
    got = json.loads(v["file"])
    assert v["file"].endswith("\n")
    by_id = {it["id"]: it for it in got["items"]}
    assert by_id[ITEM]["review"] == "accepted"
    assert any(it.get("check", {}).get("status") == "passed" for it in got["items"])      # the checks are counted
    # the review_plan tool on the same inputs and the decision this path recorded gives the same items and report
    kept = flow_state.state(WHO, *CH.values())
    with server.workload_tokens(guided_app.SessionTokens(auth._obo, token, s.TID, WHO)):
        tool = json.loads(server.review_plan(**CH, confirmed=kept.get("confirmed"), decisions=kept.get("decisions"),
                                             validate=True))
    strip = lambda rv: [{k: x for k, x in it.items() if k != "check"} | {"check": {k: x for k, x in (it.get("check") or {}).items() if k != "checked_at"}}  # noqa: E731
                        for it in rv["items"]]
    assert strip(got) == strip(tool["review"])
    assert tool["file_name"] == v["file_name"] and tool["summary"] == v["summary"]
    assert v["report"].splitlines()[0] == tool["report"].splitlines()[0]
    assert "previous file" in v["note"] and "Nothing was created or changed in Fabric" in v["note"]
    assert fabric.writes == []                                                           # reads only
    assert token not in r.text and s.TID not in r.text


def test_without_a_decision_it_is_still_the_plan_with_its_checks(app):
    c, fabric, *_ = app
    v = build(c, {"action": "review_file", **CH}).json()
    assert v["decided"] == 0 and v["file_name"]
    items = json.loads(v["file"])["items"]
    assert {it["id"]: it for it in items}[ITEM]["review"] != "accepted"
    assert fabric.writes == []


def test_it_keeps_the_build_endpoints_locks(app):
    c, *_ = app
    assert build(c, {"action": "review_file", "workspace": "demo", "source": "demo_lh"}).status_code == 400
    assert build(c, {"action": "review_file", **CH}, Origin="https://elsewhere.example").status_code == 403
    r = c.post(guided_app.BUILD, content=json.dumps({"action": "review_file", **CH}),
               headers={"Origin": s.ORIGIN, "Content-Type": "text/plain"})
    assert r.status_code == 403
    c.cookies.clear()
    assert build(c, {"action": "review_file", **CH}).status_code == 401


def test_a_file_too_large_for_one_answer_is_review_plans_split(app, monkeypatch):
    c, *_ = app
    monkeypatch.setattr(guided_build, "REVIEW_FILE_MAX", 2000)
    v = build(c, {"action": "review_file", **CH}).json()
    assert v["file_name"] is None and "file" not in v and "review_plan with `tables`" in v["note"]


def test_the_page_offers_it_and_saves_two_links_from_the_answer():
    js = (Path(__file__).parents[1] / "fabric_backend" / "static" / "app.js").read_text(encoding="utf-8")
    assert "action: 'review_file'" in js and "label: 'Download the review file'" in js
    body = js.split("function saveLink(", 1)[1].split("\n  }\n", 1)[0]
    assert "new Blob([text]" in body and "download: name" in body and "innerHTML" not in body
    assert js.count("reviewChip()") == 4                                                # defined once; at the check, Decide, the dry run
    assert "review_file" in guided_app.BUILD_ACTIONS
    assert review.answer.__doc__                                                         # the tool's own answer is reused


# ------------------------------------------------------------------ in Chromium ----------------------------------------

SHOTS = os.environ.get("APFEAT2_SHOTS", "")
RUNS = [("1280-light", 1280, 900, "light"), ("390-light", 390, 844, "light"), ("390-dark", 390, 844, "dark")]

from test_ap2_browser import TESTS, served  # noqa: E402,F401  (AP2's hosted app with the in-memory Fabric)
import test_vl4c_studio_view as vl4c  # noqa: E402


@pytest.fixture(scope="module", params=RUNS, ids=[r[0] for r in RUNS])
def run(request, served):  # noqa: F811
    if not vl4c.AXE_JS.is_file():
        pytest.skip("the pinned axe-core is not installed")
    name, w, h, scheme = request.param
    fabric = served["fresh"]()
    r = subprocess.run(["node", str(TESTS / "apfeat2_review_browser.js"), served["origin"], str(w), str(h), scheme,
                        str(vl4c.AXE_JS)] + ([SHOTS] if SHOTS else []), capture_output=True, text=True, timeout=600,
                       cwd=TESTS.parent)
    assert r.returncode == 0, r.stderr[-4000:]
    out = json.loads(r.stdout)
    out["fabric"], out["token"] = fabric, served["token"]
    return out


def test_browser_the_chip_is_offered_at_the_check_decide_and_the_dry_run(run):
    assert run["errors"] == []
    assert run["offered"] == {"check": True, "decide": True, "dry_run": True}


def test_browser_two_files_are_saved_with_review_plans_names_and_content(run):
    d = run["downloads"]
    assert [x["name"] for x in d] == ["krusgraph-review.demo-lh.dbo.json", "krusgraph-review.demo-lh.dbo.md"]
    rv = json.loads(d[0]["text"])
    assert {it["id"]: it for it in rv["items"]}[ITEM]["review"] == "accepted"         # decided in the browser first
    assert d[1]["text"].startswith("#")
    assert run["focus"] == "Save krusgraph-review.demo-lh.dbo.json"
    assert run["chipsAfter"][:1] and "Download the review file" in run["chipsAfter"]   # the step's buttons again
    assert run["fabric"].writes == []


def test_browser_axe_scroll_and_targets(run):
    assert run["violations"] == [], run["violations"]
    assert run["overflow"] <= 0
    assert run["saveMin"] >= 44
    assert run["token"] not in run["html"] and s.TID not in run["html"]
