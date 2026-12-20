"""Round APFEAT1 (18 December 2026): suggested questions in /app's agent pane (VL6, KRUSGRAPH_AGENT_PANE). The answer to
`agents` carries up to four questions built by fixed rules from the names in the plan the session holds
(guided_agent.suggestions: the measures the semantic model draft suggests and the links the rows hold); the pane shows
them as chips by the question box (under it since APPOL4 (4)), and a tap only puts the question in the box. The person sends it with Ask and
the answer is the Fabric data agent's own: no model, no invented answer, no row read for a suggestion.

Invented names only; the data is the synthetic SAP demo (tests/ap1_support.py), the data agent a fake (FakeAgents).
In Chromium (tests/apfeat1_suggest_browser.js, VL6's hosted app) at 1280 px light and 390 px dark: the chips, their
group and label, a tap fills the box with no request, Ask sends exactly that question, axe-core, no sideways scroll,
targets at least 44 px."""
from __future__ import annotations

import json
import os
import re
import subprocess

import pytest

pytest.importorskip("jwt")
from starlette.testclient import TestClient  # noqa: E402

import ap1_support as s  # noqa: E402
from fabric_backend import guided_agent as A, guided_build, guided_studio, flow_state, studio_state as ss  # noqa: E402
from fabric_backend.review import read as read_review  # noqa: E402
from test_vl6_split_agent import AGENT_ID, ROOT, TESTS, FakeAgents, ask, keys, served, vl4c  # noqa: E402,F401

SHOTS = os.environ.get("APFEAT1_SHOTS", "")            # a folder for screenshots, when set
JS = (ROOT / "fabric_backend" / "static" / "studio" / "agent.js").read_text(encoding="utf-8")
CHECK = {"workspace": "demo", "source": "demo_lh", "schema": "dbo", "step": "check"}
EXPECTED = ["How many rows are in sap_lips?", "What is Total LFIMG in sap_lips?", "What is Total NETWR in sap_vbap?",
            "What is Total LFIMG in sap_lips by sap_mara?"]


@pytest.fixture
def pane(monkeypatch, keys):  # noqa: F811
    """The pane with the studio view on (it keeps the start tool's Check for the session), a fake data agent."""
    flow_state.clear()
    guided_build.BUILDS.clear()
    guided_studio.STUDIO.clear()
    monkeypatch.setenv(guided_studio.ENV, "1")
    monkeypatch.setenv(A.ENV, "1")
    a, _, fake = s.entra_app(monkeypatch, keys)
    s.data(monkeypatch)
    agents = FakeAgents()
    monkeypatch.setattr(A, "client_for", lambda tokens: agents)
    c = TestClient(a, base_url=s.ORIGIN, follow_redirects=False)
    c.__enter__()
    assert s.sign_in(c, fake, s.tok(keys[0])).status_code == 302
    yield c, agents
    c.__exit__(None, None, None)


def test_after_a_check_the_agents_answer_carries_the_rule_built_questions(pane):
    c, agents = pane
    assert s.step(c, CHECK).status_code == 200
    got = ask(c, {"action": "agents"}).json()
    assert got["agents"] == [{"id": AGENT_ID, "name": "Alpha sales agent"}] and got["workspace"] == "demo"
    assert [x["question"] for x in got["suggest"]] == EXPECTED
    assert [x["rule"] for x in got["suggest"]] == ["count", "total", "total", "by"]
    assert agents.asked == []                                       # a suggestion asks nothing


def test_every_name_in_a_suggestion_is_the_plans_own(pane):
    c, _ = pane
    s.step(c, CHECK)
    sid, (kept, _) = next(iter(guided_studio.STUDIO._d.items()))
    rv = read_review(kept["check"]["review"])
    plan = ss.plan_of_review(rv)
    measures = {(m["table"], m["name"]) for m in ss.measures(plan, rv)["suggested"]}
    tables = set(rv["snapshot"]["tables"])
    held = {(e["from"][6:], e["to"][6:]) for e in ss.graph(plan, rv)["edges"]
            if e.get("type") == "relationship" and e.get("check") == "passed" and not e.get("open")}
    got = A.suggestions(sid, "anyone")
    assert len(got) <= A.MAX_SUGGEST
    for x in got:
        assert (x["table"], x["measure"]) in measures and x["table"] in tables
        assert x["measure"] in x["question"] or x["rule"] == "count"
        if x["rule"] == "by":
            assert (x["table"], x["by"]) in held                     # a link the rows hold, to a dimension
        # only fixed words around the plan's names
        rest = x["question"]
        for name in (x["measure"], x["table"], x.get("by") or ""):
            rest = rest.replace(name, "") if name else rest
        assert rest in ("How many rows are in ?", "What is  in ?", "What is  in  by ?"), rest


def test_no_plan_no_suggestions_and_the_answer_is_as_before(pane):
    c, _ = pane
    s.step(c, {"workspace": "demo", "source": "demo_lh", "step": "schema"})
    got = ask(c, {"action": "agents"}).json()
    assert got == {"agents": [{"id": AGENT_ID, "name": "Alpha sales agent"}], "workspace": "demo"}


def test_a_failing_suggestion_does_not_cost_the_list(pane, monkeypatch):
    c, _ = pane
    s.step(c, CHECK)
    monkeypatch.setattr(A, "suggestions", lambda sid, who: 1 / 0)
    got = ask(c, {"action": "agents"}).json()
    assert got == {"agents": [{"id": AGENT_ID, "name": "Alpha sales agent"}], "workspace": "demo"}


def test_a_tap_only_fills_the_box():
    body = JS.split("function suggestions(list) {", 1)[1].split("\n  function problem(v)", 1)[0]
    assert "q.value = x.question" in body and "q.focus()" in body
    assert "post(" not in body and "ask(" not in body and "submit" not in body
    assert "innerHTML" not in JS and "insertAdjacentHTML" not in JS


def test_the_chips_use_only_the_views_tokens():
    css = (ROOT / "fabric_backend" / "static" / "studio" / "agent.css").read_text(encoding="utf-8")
    block = css.split("/* APFEAT1:", 1)[1].split(".agent-pane[hidden]", 1)[0]
    assert "min-height: 44px" in block and "flex-wrap: wrap" in block and "overflow-wrap: anywhere" in block
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(", block)
    assert ".agent-suggest[hidden]" in css


# ------------------------------------------------------------------ in Chromium ----------------------------------------

RUNS = [("1280-light", 1280, 900, "light"), ("390-dark", 390, 844, "dark")]


@pytest.fixture(scope="module", params=RUNS, ids=[r[0] for r in RUNS])
def run(request, served):  # noqa: F811
    name, w, h, scheme = request.param
    served["agents"].agents = [{"id": AGENT_ID, "name": "Alpha sales agent"}]
    r = subprocess.run(["node", str(TESTS / "apfeat1_suggest_browser.js"), served["origin"], str(w), str(h), scheme,
                        str(vl4c.AXE_JS)] + ([SHOTS] if SHOTS else []), capture_output=True, text=True, timeout=600, cwd=ROOT)
    assert r.returncode == 0, r.stderr[-4000:]
    return json.loads(r.stdout)


def test_browser_the_chips_their_group_and_place(run):
    assert run["errors"] == []
    assert run["chips"] == EXPECTED
    assert run["rules"] == ["count", "total", "total", "by"]
    assert run["heading"] == "Questions to start with"
    assert run["group"] == {"role": "group", "label": "Questions to start with"}
    assert run["after"] is True              # APPOL4 (4): under the box, so the box and Ask are in view at 1280 x 720


def test_browser_a_tap_fills_the_box_and_sends_nothing(run):
    assert run["filled"] == EXPECTED[-1]
    assert run["focus"] == "agent-q"
    sent = [r for r in run["requestsOnTap"] if "/app/api/studio" not in r["url"]]     # the map reads its state on its own
    assert sent == [] and run["turnsOnTap"] == 0


def test_browser_ask_sends_that_question_and_the_answer_is_the_agents(run):
    assert run["asked"] == [{"action": "ask", "agent": AGENT_ID, "question": EXPECTED[-1]}]
    assert "Answered by the data agent Alpha sales agent" in run["turn"]


def test_browser_axe_sideways_scroll_and_targets(run):
    assert run["violations"] == [], run["violations"]
    assert run["overflow"] <= 0 and run["chipsInside"]
    assert run["minTarget"] >= 44, run["minTarget"]
