"""Round VL6 (15 December 2026, experimental): the split view in /app (KRUSGRAPH_STUDIO_SPLIT, with KRUSGRAPH_STUDIO_VIEW)
and the agent pane in the chat column (KRUSGRAPH_AGENT_PANE, guided_agent.py, POST /app/api/agent). Invented names and
ids only; the data is the synthetic SAP demo (tests/ap1_support.py); the data agent is a fake (FakeAgents) or the live
client against a recording double of Fabric, so nothing reaches Microsoft.

Without a browser: with the switches off the /app page is byte for byte the page without the round, the pane's route
and files are the site's 404; each switch adds exactly its own parts; the pane with a fake data agent: an answer (who
answered, with the person's sign-in), no agent yet (the guided dry run offered), consent missing (kind consent), an
error; the live client sends only the two reads and the data agent's MCP endpoint with the four MCP methods, and
refuses every creating request before it leaves the process; no question or answer is in a log line.

In Chromium (tests/vl6_split_browser.js, the `served` pattern of tests/test_vl4c_studio_view.py): at 1280 px the chat
and the map are side by side, the input row at the bottom of the chat column, and the map is read again after a chat
step; below 1100 px the Chat | Map tabs stay; keyboard order chat, pane, map; the answers' live region; axe-core; no
sideways scroll at 390 px; reduced motion; the pane's requests go to /app/api/agent only.
"""
from __future__ import annotations

import json
import os
import socket
import threading
import time
from pathlib import Path

import pytest

pytest.importorskip("jwt")
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

import ap1_support as s  # noqa: E402
from fabric_backend import guided_agent as A, guided_app, guided_build, guided_studio, flow_state  # noqa: E402

TESTS = Path(__file__).parent
ROOT = TESTS.parent
SHOTS = os.environ.get("VL6_SHOTS", "")
WS_ID = "aaaaaaaa-0000-4000-8000-000000000001"
AGENT_ID = "bbbbbbbb-0000-4000-8000-000000000002"
SWITCHES = (guided_studio.ENV, guided_studio.SPLIT_ENV, A.ENV)


@pytest.fixture(scope="module")
def keys():
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return priv, priv.public_key()


class FakeAgents(A.AgentClient):
    """A data agent in the chosen workspace; the question picks the outcome: 'consent' or 'error' in it fail that way."""

    def __init__(self, agents=None):
        self.agents = [{"id": AGENT_ID, "name": "Alpha sales agent"}] if agents is None else agents
        self.asked: list[tuple] = []

    def workspace_id(self, workspace):
        return WS_ID

    def list_agents(self, workspace_id):
        return list(self.agents)

    def ask(self, workspace_id, agent_id, question):
        self.asked.append((workspace_id, agent_id, question))
        if "consent" in question:
            raise A.AgentError("consent", "Fabric did not accept your sign-in for the data agent (a permission is missing).",
                               "An administrator grants the permission once.")
        if "error" in question:
            raise RuntimeError("boom")
        return {"answer": "Alpha AB has 12 open orders.", "tool": "alpha_sales_agent"}


def _env(monkeypatch, studio=False, split=False, agent=False):
    for name, on in ((guided_studio.ENV, studio), (guided_studio.SPLIT_ENV, split), (A.ENV, agent)):
        if on:
            monkeypatch.setenv(name, "1")
        else:
            monkeypatch.delenv(name, raising=False)


def _page(monkeypatch, keys, **switches) -> tuple[str, dict, TestClient]:
    _env(monkeypatch, **switches)
    monkeypatch.delenv("MCP_PUBLIC_URL", raising=False)
    a, _, fake = s.entra_app(monkeypatch, keys)
    c = TestClient(a, base_url=s.ORIGIN, follow_redirects=False)
    assert s.sign_in(c, fake, s.tok(keys[0])).status_code == 302
    r = c.get(guided_app.PATH)
    assert r.status_code == 200
    return r.text, dict(r.headers), c


def ask(c, body):
    return c.post(guided_app.AGENT, content=json.dumps(body), headers={"Origin": s.ORIGIN, "Content-Type": "application/json"})


# ------------------------------------------------------------------ the switches off: byte for byte -----------------

def test_off_the_page_is_byte_for_byte_as_without_the_round(monkeypatch, keys):
    off, h_off, c = _page(monkeypatch, keys)
    monkeypatch.setattr(A, "page_parts", lambda: None)
    monkeypatch.setattr(guided_studio, "page_parts", lambda: None)
    without, h_without, _ = _page(monkeypatch, keys)
    assert off == without and h_off["content-security-policy"] == h_without["content-security-policy"]
    assert "agent" not in off.lower().replace("user-agent", "") and "studio" not in off and "kg-split" not in off
    for path in ("/static/studio/agent.js", "/static/studio/agent.css", "/static/studio/studio.css"):
        r, other = c.get(path), c.get("/static/no-such-file.js")
        assert r.status_code == other.status_code == 404 and r.text == other.text
    for method in ("GET", "POST", "PUT", "DELETE"):
        r = c.request(method, guided_app.AGENT, content=b"{}", headers={"Origin": s.ORIGIN, "Content-Type": "application/json"})
        assert r.status_code == 404 and r.text == "not found"


def test_the_split_switch_alone_changes_nothing_and_the_view_without_it_is_as_before(monkeypatch, keys):
    off, _, _ = _page(monkeypatch, keys)
    split_only, _, _ = _page(monkeypatch, keys, split=True)                 # the split needs the view's switch too
    assert split_only == off
    view, _, _ = _page(monkeypatch, keys, studio=True)
    assert '<div class="studio-root" id="studio-root" data-api="/app/api/studio"></div>' in view and "data-split" not in view


def test_the_layout_switch_on_marks_the_place_for_the_split(monkeypatch, keys):
    view, h_view, _ = _page(monkeypatch, keys, studio=True)
    split, h_split, c = _page(monkeypatch, keys, studio=True, split=True)
    assert 'data-api="/app/api/studio" data-split="1"></div>' in split
    assert split.replace(' data-split="1"', "") == view
    assert h_split["content-security-policy"] == h_view["content-security-policy"]
    css = c.get("/static/studio/studio.css").text
    js = c.get("/static/studio/studio.js").text
    assert "(min-width: 1100px)" in js and ".app-wrap.kg-split" in css and "MutationObserver" in js
    assert "prefers-reduced-motion" in css


def test_the_pane_switch_adds_its_own_parts_and_files(monkeypatch, keys):
    off, h_off, _ = _page(monkeypatch, keys)
    on, h_on, c = _page(monkeypatch, keys, agent=True)
    parts = A.page_parts()
    assert on.count(parts["head"]) == on.count(parts["body"]) == on.count(parts["script"].strip()) == 1
    assert on.replace(parts["head"], "").replace("\n" + parts["body"], "").replace(parts["script"], "") == off
    assert h_on["content-security-policy"] == h_off["content-security-policy"]
    for name in ("agent.js", "agent.css", "studio.css"):                    # the pane uses the view's tokens
        assert c.get(f"/static/studio/{name}").status_code == 200
    assert c.get("/static/studio/studio.js").status_code == 404             # the map is not on
    js = c.get("/static/studio/agent.js").text
    assert "innerHTML" not in js and "insertAdjacentHTML" not in js and "eval(" not in js


def test_package_data_and_listing_unchanged():
    assert '"static/studio/*"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")


def test_no_new_colours_only_vl5s_tokens_and_coral_for_errors():
    """The founder approved VL5's palette and stage-to-mascot mapping: the pane and the split add no colour of their own."""
    import re
    studio = (ROOT / "fabric_backend" / "static" / "studio")
    css = studio.joinpath("agent.css").read_text(encoding="utf-8")
    split = studio.joinpath("studio.css").read_text(encoding="utf-8").split("/* VL6 (15 December 2026", 1)[1]
    for text in (css, split):
        assert not re.search(r"#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(|oklch\(", text)
        used = set(re.findall(r"var\(--([a-z0-9-]+)", text))
        colours = {u for u in used if not u.startswith(("studio-", "font-", "kg-split-"))}   # kg-split-h: a height
        assert colours <= {"coral-d", "coral-ink", "line", "line-strong", "card", "card-2"}, colours
    assert "var(--coral-d)" in css and "var(--coral-ink)" in css          # an error is coral
    assert ".studio-stage[data-stage=\"decisions\"], .studio-stage[data-stage=\"dry_runs\"] { --studio-stage: var(--studio-thinker)" in (
        studio.joinpath("studio.css").read_text(encoding="utf-8"))       # VL5's mascots, unchanged

# ------------------------------------------------------------------ the pane with a fake data agent -----------------

@pytest.fixture
def pane(monkeypatch, keys):
    flow_state.clear()
    guided_build.BUILDS.clear()
    guided_studio.STUDIO.clear()
    _env(monkeypatch, agent=True)
    a, _, fake = s.entra_app(monkeypatch, keys)
    s.data(monkeypatch)
    agents = FakeAgents()
    seen = []
    monkeypatch.setattr(A, "client_for", lambda tokens: (seen.append(tokens), agents)[1])
    c = TestClient(a, base_url=s.ORIGIN, follow_redirects=False)
    c.__enter__()
    assert s.sign_in(c, fake, s.tok(keys[0])).status_code == 302
    yield c, agents, seen
    c.__exit__(None, None, None)


def _choose(c):
    r = s.step(c, {"workspace": "demo", "source": "demo_lh", "step": "schema"})
    assert r.status_code == 200, r.text


def test_before_a_workspace_is_chosen_the_pane_says_so(pane):
    c, agents, _ = pane
    got = ask(c, {"action": "agents"}).json()
    assert got["agents"] == [] and got["kind"] == "choose_data" and "guided path" in got["say"]
    assert ask(c, {"action": "ask", "agent": AGENT_ID, "question": "How many orders?"}).json()["kind"] == "choose_data"
    assert agents.asked == []


def test_an_answer_names_the_agent_and_the_sign_in(pane, capsys):
    c, agents, seen = pane
    _choose(c)
    got = ask(c, {"action": "agents"}).json()
    assert got == {"agents": [{"id": AGENT_ID, "name": "Alpha sales agent"}], "workspace": "demo"}
    capsys.readouterr()
    got = ask(c, {"action": "ask", "agent": AGENT_ID, "question": "How many open orders does Alpha AB have?"}).json()
    assert got["answer"] == "Alpha AB has 12 open orders." and got["agent"] == "Alpha sales agent"
    assert got["workspace"] == "demo" and got["signed_in"] is True and got["experimental"] is True
    assert agents.asked == [(WS_ID, AGENT_ID, "How many open orders does Alpha AB have?")]
    tokens = seen[-1]
    assert isinstance(tokens, guided_app.SessionTokens) and tokens.user_token     # the person's own session token
    logged = capsys.readouterr().out
    assert "open orders" not in logged and "12" not in logged and '"event":"krusgraph.app.agent_ask"' in logged


def test_no_agent_yet_offers_the_guided_dry_run(pane):
    c, agents, _ = pane
    agents.agents = []
    _choose(c)
    got = ask(c, {"action": "agents"}).json()
    assert got["kind"] == "no_agent" and got["agents"] == [] and "dry run" in got["say"] and "create_data_agent" in got["say"]
    got = ask(c, {"action": "ask", "agent": AGENT_ID, "question": "Anything?"}).json()
    assert got["kind"] == "not_found" and agents.asked == []


def test_consent_missing_is_kind_consent(pane):
    c, _, _ = pane
    _choose(c)
    got = ask(c, {"action": "ask", "agent": AGENT_ID, "question": "consent please"}).json()
    assert got["kind"] == "consent" and "permission" in got["error"] and got["hint"]


def test_an_error_is_explained_and_not_leaked(pane):
    c, _, _ = pane
    _choose(c)
    got = ask(c, {"action": "ask", "agent": AGENT_ID, "question": "an error now"}).json()
    assert got.get("error") and got.get("kind") and got.get("hint")                 # errors.explain, as every /app route
    assert "Traceback" not in json.dumps(got) and "answer" not in got


def test_only_an_agent_of_the_chosen_workspace_and_a_readable_question(pane):
    c, agents, _ = pane
    _choose(c)
    assert ask(c, {"action": "ask", "agent": "cccccccc-0000-4000-8000-000000000003", "question": "Hi?"}).json()["kind"] == "not_found"
    assert ask(c, {"action": "ask", "agent": AGENT_ID, "question": "x" * (A.MAX_QUESTION + 1)}).json()["kind"] == "bad_request"
    assert ask(c, {"action": "ask", "agent": AGENT_ID, "question": "  "}).json()["kind"] == "bad_request"
    assert ask(c, {"action": "create", "agent": AGENT_ID}).status_code == 400
    r = c.post(guided_app.AGENT, content=b'{"action":"agents"}', headers={"Origin": "https://elsewhere.example", "Content-Type": "application/json"})
    assert r.status_code == 403
    assert agents.asked == []


# ------------------------------------------------------------------ the live client never creates --------------------

class Resp:
    def __init__(self, status=200, body=None, ctype="application/json", headers=None, text=None):
        self.status_code = status
        self.text = text if text is not None else json.dumps(body or {})
        self.headers = {"Content-Type": ctype, **(headers or {})}

    def json(self):
        return json.loads(self.text)


class FabricDouble:
    """Fabric for the live client: the workspace list, the item list and a data agent's MCP endpoint (one tool)."""

    def __init__(self, sse=False, status=None):
        self.calls: list[tuple] = []
        self.sse, self.status = sse, status or {}

    def get(self, url, headers=None, timeout=None):
        self.calls.append(("GET", url, None, headers))
        if url.endswith("/v1/workspaces"):
            return Resp(body={"value": [{"id": WS_ID, "displayName": "demo"}]})
        return Resp(body={"value": [{"id": AGENT_ID, "displayName": "Alpha sales agent", "type": "DataAgent"}]})

    def post(self, url, headers=None, data=None, timeout=None):
        msg = json.loads(data)
        self.calls.append(("POST", url, msg, headers))
        if msg["method"] in self.status:
            return Resp(self.status[msg["method"]], text="")
        result = {"initialize": {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}}},
                  "tools/list": {"tools": [{"name": "Alpha_sales_agent", "description": "Answers about sales.",
                                            "inputSchema": {"type": "object", "properties": {"userQuestion": {"type": "string"}}}}]},
                  "tools/call": {"content": [{"type": "text", "text": "Alpha AB has 12 open orders."}]}}.get(msg["method"])
        if result is None:
            return Resp(202, text="")
        body = {"jsonrpc": "2.0", "id": msg.get("id"), "result": result}
        if self.sse:
            return Resp(text="event: message\ndata: " + json.dumps(body) + "\n\n", ctype="text/event-stream",
                        headers={"Mcp-Session-Id": "s-1"})
        return Resp(body=body, headers={"Mcp-Session-Id": "s-1"})


@pytest.mark.parametrize("sse", [False, True])
def test_the_live_client_reads_and_asks_only(sse):
    http = FabricDouble(sse=sse)
    cl = A.FabricAgentClient(lambda: "obo|fabric|token", http=http)
    wid = cl.workspace_id("demo")
    assert cl.list_agents(wid) == [{"id": AGENT_ID, "name": "Alpha sales agent"}]
    got = cl.ask(wid, AGENT_ID, "How many open orders?")
    assert got == {"answer": "Alpha AB has 12 open orders.", "tool": "Alpha_sales_agent"}
    for method, url, msg, headers in http.calls:
        assert A.allowed(method.lower(), url), url
        assert headers["Authorization"] == "Bearer obo|fabric|token"
        if method == "POST":
            assert url == f"{A.FABRIC}/v1/mcp/workspaces/{WS_ID}/dataagents/{AGENT_ID}/agent"
            assert msg["method"] in A.MCP_METHODS
    assert [m["method"] for _, _, m, _ in http.calls if m] == ["initialize", "notifications/initialized", "tools/list", "tools/call"]
    call = [m for _, _, m, _ in http.calls if m and m["method"] == "tools/call"][0]
    assert call["params"] == {"name": "Alpha_sales_agent", "arguments": {"userQuestion": "How many open orders?"}}
    later = [h for _, _, m, h in http.calls if m and m["method"] != "initialize"]
    assert all(h.get("Mcp-Session-Id") == "s-1" and h.get("MCP-Protocol-Version") == "2025-06-18" for h in later)


@pytest.mark.parametrize("method,url", [
    ("post", f"{A.FABRIC}/v1/workspaces/{WS_ID}/dataAgents"),                              # Items_CreateDataAgent
    ("post", f"{A.FABRIC}/v1/workspaces/{WS_ID}/items"),
    ("patch", f"{A.FABRIC}/v1/workspaces/{WS_ID}/dataAgents/{AGENT_ID}/staging/settings"),
    ("post", f"{A.FABRIC}/v1/workspaces/{WS_ID}/dataAgents/{AGENT_ID}/staging/publish"),
    ("delete", f"{A.FABRIC}/v1/workspaces/{WS_ID}/items/{AGENT_ID}"),
    ("get", f"{A.FABRIC}/v1/workspaces/{WS_ID}/dataAgents/{AGENT_ID}/getDefinition"),
    ("post", "https://example.com/v1/mcp/workspaces/x/dataagents/y/agent"),
    ("post", f"{A.FABRIC}/v1/mcp/workspaces/{WS_ID}/dataagents/{AGENT_ID}/agent/extra"),
])
def test_the_pane_never_calls_a_creating_endpoint(method, url):
    assert not A.allowed(method, url)
    http = FabricDouble()
    cl = A.FabricAgentClient(lambda: "t", http=http)
    with pytest.raises(A.Refused):
        cl._send(method, url, body={"method": "tools/call"})
    assert http.calls == []                                          # refused before anything left the process


def test_only_the_four_mcp_methods_reach_the_endpoint():
    http = FabricDouble()
    cl = A.FabricAgentClient(lambda: "t", http=http)
    for bad in ("resources/list", "prompts/get", "tasks/cancel", None):
        with pytest.raises(A.Refused):
            cl._send("post", f"{A.FABRIC}/v1/mcp/workspaces/{WS_ID}/dataagents/{AGENT_ID}/agent", body={"method": bad})
    assert http.calls == []


def test_through_the_route_the_live_client_sends_only_allowed_requests(monkeypatch, keys):
    flow_state.clear()
    guided_studio.STUDIO.clear()
    _env(monkeypatch, agent=True)
    a, _, fake = s.entra_app(monkeypatch, keys)
    s.data(monkeypatch)
    http = FabricDouble()
    monkeypatch.setattr(A, "client_for", lambda tokens: A.FabricAgentClient(lambda: "obo-token", http=http))
    with TestClient(a, base_url=s.ORIGIN, follow_redirects=False) as c:
        assert s.sign_in(c, fake, s.tok(keys[0])).status_code == 302
        _choose(c)
        assert ask(c, {"action": "agents"}).json()["agents"][0]["id"] == AGENT_ID
        assert ask(c, {"action": "ask", "agent": AGENT_ID, "question": "How many?"}).json()["answer"]
    assert http.calls and all(A.allowed(m.lower(), u) for m, u, _, _ in http.calls)
    assert not [u for m, u, _, _ in http.calls if m == "POST" and "/v1/mcp/" not in u]


def test_the_pane_script_posts_to_its_own_endpoint_only():
    js = (ROOT / "fabric_backend" / "static" / "studio" / "agent.js").read_text(encoding="utf-8")
    assert "/app/api/build" not in js and "/app/api/care" not in js and "/app/api/step" not in js
    assert {"agents", "ask"} == set(__import__("re").findall(r"action: '([a-z_]+)'", js))


@pytest.mark.parametrize("status,kind", [(401, "consent"), (403, "no_access"), (404, "not_found"), (429, "rate_limited"), (500, "error")])
def test_the_live_client_says_what_failed(status, kind):
    cl = A.FabricAgentClient(lambda: "t", http=FabricDouble(status={"initialize": status}))
    with pytest.raises(A.AgentError) as e:
        cl.ask(WS_ID, AGENT_ID, "Hi?")
    assert e.value.kind == kind


def test_a_tool_error_is_an_error_not_an_answer():
    http = FabricDouble()
    orig = http.post

    def post(url, headers=None, data=None, timeout=None):
        r = orig(url, headers, data, timeout)
        if json.loads(data)["method"] == "tools/call":
            return Resp(body={"jsonrpc": "2.0", "id": 3, "result": {"isError": True, "content": [{"type": "text", "text": "not published"}]}})
        return r
    http.post = post
    with pytest.raises(A.AgentError):
        A.FabricAgentClient(lambda: "t", http=http).ask(WS_ID, AGENT_ID, "Hi?")


# ------------------------------------------------------------------ in Chromium ----------------------------------------

import test_vl4c_studio_view as vl4c  # noqa: E402


@pytest.fixture(scope="module")
def served(tmp_path_factory):
    """VL4c's served pattern: the hosted app on localhost with the synthetic SAP demo, all three switches on and the
    fake data agent (its list can be emptied between runs: `agents`)."""
    if not vl4c._browser_ready():
        if os.environ.get("CI"):
            pytest.fail("VL6: Chromium did not start in CI")
        pytest.skip("Chromium (playwright) is not available here; CI runs this test")
    if not vl4c.AXE_JS.is_file():
        if os.environ.get("CI"):
            pytest.fail("VL6: the pinned axe-core is not installed")
        pytest.skip("the pinned axe-core is not installed")
    import uvicorn
    mp = pytest.MonkeyPatch()
    for name in SWITCHES:
        mp.setenv(name, "1")
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    app, auth, fake = s.entra_app(mp, (priv, priv.public_key()))
    s.data(mp)
    token = s.tok(priv)
    agents = FakeAgents()
    mp.setattr(A, "client_for", lambda tokens: agents)

    def redeem(url, data):
        fake.codes[data.get("code")] = token
        return s.FakeEntra.post(fake, url, data)
    mp.setattr(guided_app.App, "_entra_post", lambda self, data: redeem(None, data))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", lifespan="on"))
    t = threading.Thread(target=srv.run, daemon=True)
    t.start()
    for _ in range(200):
        if srv.started:
            break
        time.sleep(0.05)
    fixtures = tmp_path_factory.mktemp("vl6") / "fixtures.json"
    fixtures.write_text(json.dumps(vl4c._fixtures()), encoding="utf-8")
    try:
        yield {"origin": f"http://localhost:{port}", "token": token, "fixtures": str(fixtures), "agents": agents}
    finally:
        srv.should_exit = True
        t.join(timeout=10)
        mp.undo()
        guided_app.SESSIONS.clear()


def _node(served, w, h, scheme, mode="full") -> dict:
    import subprocess
    r = subprocess.run(["node", str(TESTS / "vl6_split_browser.js"), served["origin"], str(w), str(h), scheme,
                        served["fixtures"], str(vl4c.AXE_JS), mode, SHOTS], capture_output=True, text=True, timeout=600, cwd=ROOT)
    assert r.returncode == 0, r.stderr[-3000:]
    return json.loads(r.stdout)


RUNS = [("1280", 1280, 900, "light"), ("1280", 1280, 900, "dark"), ("390", 390, 844, "light")]


@pytest.fixture(scope="module", params=RUNS, ids=[f"{r[0]}-{r[3]}" for r in RUNS])
def run(request, served):
    name, w, h, scheme = request.param
    served["agents"].agents = [{"id": AGENT_ID, "name": "Alpha sales agent"}]
    out = _node(served, w, h, scheme)
    out["width"], out["token"] = w, served["token"]
    return out


def test_browser_split_at_1280_tabs_below(run):
    assert run["errors"] == []
    if run["width"] >= 1100:
        assert run["split"] and run["barHidden"] and run["chatVisible"] and run["mapVisible"]
        assert run["mapRight"] > run["chatRight"] - 1                     # the map is the right-hand column
        assert run["inputBottom"] >= run["chatBottom"] - 40               # the input row at the bottom of the chat column
        assert run["chatHeight"] >= 500
        assert run["redrawnAfterStep"]                                    # a chat step read the map again
    else:
        assert not run["split"] and not run["barHidden"] and run["chatVisible"] and not run["mapVisible"]


def test_browser_below_1100_one_control_of_three_choices(run):
    if run["width"] >= 1100:
        assert "control" not in run
        return
    c = run["control"]
    assert c["buttons"] == ["Guided path", "Ask the data agent", "Map"]
    assert c["controls"] == ["app-log", "agent-pane", "studio"]
    assert c["role"] == "group" and c["label"] == "View"
    assert c["agentTabsHidden"] and c["visibleControls"] == 1          # the chat column's own two tabs are not shown
    assert c["first"]                                                  # the control, then the chat, the pane and the map
    assert c["pressed"] == {"start": ["Guided path"], "ask": ["Ask the data agent"], "map": ["Map"], "guided": ["Guided path"]}
    assert c["askShows"] == {"log": False, "pane": True, "map": False}
    assert c["mapShows"] == {"log": False, "pane": False, "map": True}


def _needs_attention(st) -> bool:
    """What studio.js decides from the state's own checks: open while a key or link fails or was not counted."""
    rows = [n["key"]["check"] for n in st["graph"]["nodes"] if n.get("type") == "table" and n.get("key")]
    rows += [e["check"] for e in st["graph"]["edges"] if e.get("type") == "relationship"]
    c = st.get("checks") or {}
    tallies = [c.get("keys") or {}, c.get("links") or {}]
    return not rows or any(r != "passed" for r in rows) or any(t.get("fails") or t.get("not_counted") or t.get("no_rows") for t in tallies)


def test_browser_what_was_counted_opens_on_a_failure_and_closes_when_all_hold(run):
    f = vl4c._fixtures()
    assert not _needs_attention(f["dry_run_ready"]) and _needs_attention(f["failed"])
    o = run["countedOpen"]
    assert o["dry_run_ready"] == {"open": False, "attention": "false"}     # every key and link holds: closed
    assert o["failed"] == {"open": True, "attention": "true"}              # a link fails: open
    assert o["closedByHand"] == {"open": False, "attention": "true"}       # the person's close is kept while it fails
    assert o["failsAgain"] == {"open": True, "attention": "true"}          # all held in between: open again on the failure


def test_browser_the_counted_checks_show_with_their_rule(run):
    c = run["counted"]
    if run["width"] >= 1100:
        assert c["kpis"][0].startswith("Keys") and "of" in c["kpis"][0] and c["kpis"][1].startswith("Links")
        assert c["rows"] >= 2 and c["rules"] and set(c["results"]) <= {"holds", "fails", "not counted", "no rows to count"}
        assert "fails" in c["results"]                                    # the SAP demo has one link that fails
        # APFIX1: the plan's links apart from the SAP pack's joins with a condition, in the Plan stage's words
        assert c["kpis"][1:] == ["Links in the plan 23 of 24 hold, 1 fails",
                                 "Joins the SAP pack lists with a condition 9 of 10 hold, 1 has no rows to check"]
        assert c["brief"] == ("Keys 17 of 17 hold. Links in the plan: 23 of 24 hold, 1 fails. "
                              "Joins the SAP pack lists with a condition: 9 of 10 hold, 1 has no rows to check.")


def test_browser_keyboard_order_chat_pane_map_and_live_regions(run):
    assert run["order"] == ["chat", "pane", "map"]
    assert run["answersLive"] == "polite" and run["chatLive"] == "polite"


def test_browser_the_pane_answers_and_says_who_answered(run):
    p = run["pane"]
    assert p["answer"]["kind"] == "answer" and "Alpha AB has 12 open orders." in p["answer"]["text"]
    assert "Answered by the data agent Alpha sales agent in demo, with your own sign-in." in p["answer"]["text"]
    assert p["consent"]["kind"] == "consent" and "A permission is missing" in p["consent"]["text"]
    assert p["error"]["kind"] and p["error"]["kind"] != "answer"
    assert p["requests"] and all(u.endswith("/app/api/agent") for u in p["requests"])


def test_browser_no_axe_violation_no_sideways_scroll_and_reduced_motion(run):
    seen = sorted({f"{v['rule']} ({v['impact']}) {v['where']}: {v['target']}" for v in run["violations"]})
    assert seen == [], seen[:20]
    assert run["overflow"] <= 0, run["width"]
    assert run["minTarget"] >= 44
    assert run["reducedMotion"] == "none"
    assert run["token"] not in run["html"] and s.TID not in run["html"]


@pytest.fixture(scope="module")
def none_run(served):
    served["agents"].agents = []
    try:
        return _node(served, 1280, 900, "light", mode="none")
    finally:
        served["agents"].agents = [{"id": AGENT_ID, "name": "Alpha sales agent"}]


def test_browser_no_agent_yet_offers_the_dry_run(none_run):
    out = none_run
    assert out["errors"] == []
    assert out["none"]["kind"] == "no_agent" and "no data agent" in out["none"]["text"]
    assert out["none"]["button"] == "Go to the dry run in the guided path" and out["none"]["focusAfter"] != ""


def test_browser_go_to_the_dry_run_moves_the_focus_and_makes_no_request(none_run):
    n = none_run["none"]
    assert n["requestsAfterGo"] == []                    # nothing sent: the dry run is started by the person, in the chat
    assert n["logSame"] and n["chipsSame"]
    assert "dry run" in n["focusAfter"].lower()          # the focus is on the chat's own dry run button
