"""Round VL4h (14 December 2026, experimental): the Source stage with a pasted requirements list, read-only, behind
KRUSGRAPH_STUDIO_VIEW (off by default). AP1's doubles (Entra, the synthetic SAP demo) and AP2's in-memory Fabric.
Invented lists only.

Checked: off, the `requirements` action is the site's 404 like the rest of the route. On: the list is read by the source
plan (source_plan.build, the function requirements_draft calls, the same answer for the same text) against the names
of the tables the session's plan holds, with no SQL query, no Fabric call and no write; a body over the limit is
refused; a list outside SAP order-to-cash says so in plain words and invents no object; the landing drafts are text and
the view sends no request that runs them.
"""
from __future__ import annotations

import json
import re

import pytest

pytest.importorskip("jwt")
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

import ap1_support as s  # noqa: E402
import ap2_support as s2  # noqa: E402
from fabric_backend import flow_state, guided_app, guided_build, guided_studio, server, source_plan, studio_state as ss  # noqa: E402
from fabric_backend.pages import STATIC_DIR  # noqa: E402

CH = {"workspace": "demo", "source": "demo_lh", "schema": "dbo"}
LIST = "Revenue per customer per month\n- Open orders not yet delivered\n3. Days from order to invoice"


@pytest.fixture(scope="module")
def keys():
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return priv, priv.public_key()


def _app(monkeypatch, keys, studio=True):
    flow_state.clear()
    guided_build.BUILDS.clear()
    guided_studio.STUDIO.clear()
    if studio:
        monkeypatch.setenv(guided_studio.ENV, "1")
    else:
        monkeypatch.delenv(guided_studio.ENV, raising=False)
    a, _, fake = s.entra_app(monkeypatch, keys, s.TID)
    fabric = s2.data(monkeypatch)
    c = TestClient(a, base_url=s.ORIGIN, follow_redirects=False)
    c.__enter__()
    assert s.sign_in(c, fake, s.tok(keys[0])).status_code == 302
    return c, fabric


@pytest.fixture
def app(monkeypatch, keys):
    c, fabric = _app(monkeypatch, keys)
    yield c, fabric
    c.__exit__(None, None, None)


def studio(c, body, raw: bytes | None = None):
    return c.post(guided_app.STUDIO, content=raw if raw is not None else json.dumps(body),
                  headers={"Origin": s.ORIGIN, "Content-Type": "application/json"})


def stage(st, sid):
    return next(x for x in st["stages"] if x["id"] == sid)


def test_off_the_requirements_action_is_the_sites_404(monkeypatch, keys):
    c, _ = _app(monkeypatch, keys, studio=False)
    try:
        assert studio(c, {"action": "requirements", "text": LIST}).status_code == 404
    finally:
        c.__exit__(None, None, None)


def test_before_a_check_there_is_nothing_to_read_the_list_against(app):
    c, _ = app
    got = studio(c, {"action": "requirements", "text": LIST}).json()
    assert got["kind"] == "not_found"
    assert "in_view" not in studio(c, {"action": "state"}).json()["source_plan"]


def test_the_list_is_read_by_the_source_plan_with_no_read_and_no_write(app):
    c, fabric = app
    s.step(c, {**CH, "step": "check"})
    st0 = studio(c, {"action": "state"}).json()
    assert st0["source_plan"]["in_view"] is True and st0["source_plan"]["status"] == "not_given"
    assert stage(st0, "source")["why"].startswith("Paste a requirements list")
    queries, calls = [], list(fabric.calls)
    orig = server._execute_factory
    try:
        server._execute_factory = lambda item, token: queries.append(1) or orig(item, token)
        got = studio(c, {"action": "requirements", "text": LIST}).json()
    finally:
        server._execute_factory = orig
    assert got == {"read": True, "requirements": 3, "objects": got["objects"]} and got["objects"] > 0
    assert queries == [] and fabric.calls == calls
    st = studio(c, {"action": "state"}).json()
    sp = st["source_plan"]
    assert sp["status"] == "names_only" and [r["id"] for r in sp["requirements"]] == ["R1", "R2", "R3"]
    assert sp["scope"].startswith("The word lists cover SAP order-to-cash only")
    assert sp["landing"]["applies"] is True and "Checklist" in sp["landing"]["text"]
    src = stage(st, "source")
    assert src["line"].endswith("objects landed") and src["status"] in ("checked", "failed")
    # the same function as the MCP tool: the same requirements read the same way
    tool = json.loads(server.requirements_draft(LIST, source_plan=True))["source_plan"]
    assert [(r["id"], r.get("understood"), r.get("needs")) for r in tool["requirements"]] == \
           [(r["id"], r.get("understood"), r.get("needs")) for r in sp["requirements"]]


def test_the_state_is_what_source_plan_build_gives_for_the_plans_tables(app):
    c, _ = app
    s.step(c, {**CH, "step": "check"})
    studio(c, {"action": "requirements", "text": LIST})
    st = studio(c, {"action": "state"}).json()
    h = guided_studio.held(next(iter(guided_studio.STUDIO._d)), "x")
    from fabric_backend.review import read as read_review
    plan = ss.plan_of_review(read_review(h["review"]))
    want = ss.source_plan_section(source_plan.build(LIST, plan.schema, plan))
    assert [(o["id"], o["status"]) for o in st["source_plan"]["objects"]] == [(o["id"], o["status"]) for o in want["objects"]]


def test_a_list_too_long_or_not_text_is_refused(app):
    c, _ = app
    s.step(c, {**CH, "step": "check"})
    big = json.dumps({"action": "requirements", "text": "x" * (guided_app.MAX_BODY + 10)}).encode()
    assert studio(c, None, raw=big).status_code == 400
    assert studio(c, {"action": "requirements", "text": "y\n" * 1600}).json()["kind"] == "bad_request"
    assert studio(c, {"action": "requirements", "text": ["a list"]}).json()["kind"] == "bad_request"
    assert studio(c, {"action": "requirements", "text": "   "}).json()["kind"] == "bad_request"


def test_a_list_outside_order_to_cash_says_so_and_invents_no_object(app):
    c, _ = app
    s.step(c, {**CH, "step": "check"})
    studio(c, {"action": "requirements", "text": "Headcount per department\nSick days per employee per quarter"})
    sp = studio(c, {"action": "state"}).json()["source_plan"]
    assert sp["objects"] == [] or all(o["status"] in ("landed", "partial", "missing") for o in sp["objects"])
    assert not any(r.get("needs") for r in sp["requirements"])
    assert sp["questions"] and all(isinstance(q, str) and q for q in sp["questions"])
    assert "SAP order-to-cash only" in sp["scope"]


def test_the_view_sends_no_request_that_runs_a_draft():
    js = (STATIC_DIR / "studio" / "studio.js").read_text(encoding="utf-8")
    assert set(re.findall(r"action: '([a-z_]+)'", js)) == {"state", "definition", "lineage", "requirements"}
    assert set(guided_studio.ACTIONS) == {"state", "definition", "lineage", "requirements"}


def test_landing_section_is_text_only():
    from fabric_backend import source_landing
    sp = source_plan.build(LIST)
    got = ss.landing_section(source_landing.drafts(sp))
    assert set(got) == {"applies", "summary", "text"} and isinstance(got["text"], str) and "VBRK" in got["text"]
    assert ss.landing_section(None) is None
