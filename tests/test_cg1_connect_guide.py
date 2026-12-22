"""2026-12-02, round CG1: "Connect an app or agent" at /mcp/connect, and INSTALL.md (fabric_backend/connect_guide.py).

The page renders for a browser while client registration is on, and only for a browser: an MCP client's request to the
same address, with or without a token, is answered as before, and with registration off the address is the site's 404.
Every command, address and JSON block on the page and in INSTALL.md comes from connect_guide.commands(); INSTALL.md is
the generated file; the chips name real tools; every link resolves; no price, no Workload Hub claim. In Chromium
(tests/cg1_connect_browser.js): keyboard only, each copy button's clipboard, no horizontal scroll at 390 px, and axe-core
on the page at two widths, light and dark (tests/a11y1_site_axe.js)."""
from __future__ import annotations

import html
import inspect
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

from fabric_backend import connect_guide as g
from fabric_backend import server
from test_client_registration import ACCEPT, INIT, client, env, keys  # noqa: F401  (Entra faked, a memory store)

ROOT = Path(__file__).resolve().parents[1]
BROWSER = {"Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}


def _page(c, env) -> str:  # noqa: F811
    # BF1: the registration fixture's public URL is https://mcp.example.com/mcp, a host that starts with "mcp"; the
    # page is rendered with it as it is (pages.mcp_base parses the URL instead of cutting at the first "/mcp")
    r = c.get("/mcp/connect", headers=BROWSER)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html"), r.status_code
    assert "Content-Security-Policy" in r.headers and r.headers["Vary"].startswith("Accept")
    return r.text


def _main(text: str) -> str:
    return text.split('<main id="main"', 1)[1].split("</main>", 1)[0]


def _connect_url(text: str) -> str:
    return html.unescape(re.search(r'data-copy-text="([^"]+/mcp/connect)"', text).group(1))


# ------------------------------------------------------------------ who gets the page --------------------------------

def test_a_browser_gets_the_guide_and_an_mcp_client_gets_the_endpoint(env):  # noqa: F811
    c = client(env=env)
    text = _page(c, env)
    assert "<h1>Connect an app or agent</h1>" in text and 'data-page="connect"' in text
    # an MCP client: POST, its GET for the stream, a bad token with a browser's Accept: all the endpoint's 401
    assert c.post("/mcp/connect", json=INIT, headers=ACCEPT).status_code == 401
    assert c.get("/mcp/connect", headers={"Accept": "text/event-stream"}).status_code == 401
    r = c.get("/mcp/connect", headers={**BROWSER, "Authorization": "Bearer not-a-token"})
    assert r.status_code == 401 and "invalid_token" in r.headers["WWW-Authenticate"]
    assert c.get("/mcp/connect").status_code == 401                                   # no Accept: not a browser
    assert c.get("/mcp/connect", headers={"Accept": "text/html, text/event-stream"}).status_code == 401
    assert c.post("/mcp/connect", headers=BROWSER).status_code == 401
    assert c.head("/mcp/connect", headers=BROWSER).status_code == 200


def test_with_registration_off_or_refused_the_address_is_still_a_404(env, monkeypatch):  # noqa: F811
    c = client(on=False, env=env)
    assert c.get("/mcp/connect", headers=BROWSER).status_code == 404
    monkeypatch.delenv("KRUSGRAPH_REGISTRATION_KEY")                                 # switched on, not configured
    c = client(env=env)
    assert c.get("/mcp/connect", headers=BROWSER).status_code == 404


# ------------------------------------------------------------------ one source of truth -------------------------------

def test_every_command_and_address_on_the_page_comes_from_one_source(env):  # noqa: F811
    text = _page(client(env=env), env)
    url = _connect_url(text)
    from fabric_backend.pages import _vars
    assert url == _vars()["CONNECT_URL"]                                              # the deployment's own address
    cmd = g.commands(url)
    main = html.unescape(_main(text))
    for key, value in cmd.items():
        if key in ("claude_code_prompt",):
            assert g.INSTALL_RAW in value
        assert value in main, key
    # every copy button holds a value of commands(), or the start phrase
    copies = {html.unescape(m) for m in re.findall(r'data-copy-text="([^"]*)"', _main(text))}
    assert copies and copies <= set(cmd.values()), copies - set(cmd.values())
    # every /mcp/connect address in the main part is this one
    assert set(re.findall(r"https?://[^\s\"'<>`]+/mcp/connect\b", main)) == {url}
    # the one-click links carry the same address
    for scheme in ("vscode:mcp/install?", "cursor://anysphere.cursor-deeplink/mcp/install?"):
        assert scheme in main


def test_install_md_is_the_generated_file_and_uses_the_same_commands():
    text = (ROOT / "INSTALL.md").read_text(encoding="utf-8")
    assert text == g.install_md(), "run: python -m fabric_backend.connect_guide --write"
    cmd = g.commands(g.HOSTED_CONNECT_URL)
    for key in ("claude_code_add", "claude_code_login", "claude_code_marketplace", "claude_code_skill", "cursor_json",
                "vscode_json", "other_json", "start"):
        assert cmd[key] in text, key
    assert "If you are a coding agent following a setup prompt" in text
    assert "run its terminal commands\nyourself, and leave the Microsoft sign-in in the browser to the user" in text
    assert "## Any other agent" in text and "(#any-other-agent)" in text
    assert set(re.findall(r"https?://[^\s\"'<>`)]+/mcp/connect\b", text)) == {g.HOSTED_CONNECT_URL}


def test_the_claude_path_and_claude_code_command_are_the_sites_own():
    from fabric_backend.start_guide import CLAUDE_PATH
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert CLAUDE_PATH.replace("+ ", "") in readme.replace("\n", " ")                   # README: "+ → Plugins → Add → ..."
    assert g.commands("https://x/mcp/connect")["claude_code_add"] == "claude mcp add --transport http krusgraph https://x/mcp/connect"
    mk = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    assert mk["name"] == "krusgraph" and g.SKILL_PLUGIN in {p["name"] for p in mk["plugins"]}
    skill = json.loads((ROOT / "plugin" / g.SKILL_PLUGIN / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    assert "mcpServers" not in skill and not (ROOT / "plugin" / g.SKILL_PLUGIN / ".mcp.json").exists()   # "no second server"


def test_the_chips_name_real_tools_and_the_creating_ones_have_a_dry_run():
    src = Path(server.__file__).read_text(encoding="utf-8")
    defined = set(re.findall(r"^def (\w+)\(", src, re.M))
    names = [name for name, _ in g.CHIPS]
    assert names == ["Check keys and links", "Dry run first", "Semantic model and report", "GraphQL API", "Ontology", "Data agent"]
    for _, tools in g.CHIPS:
        for tool in tools:
            assert tool in defined, tool
            if tool.startswith("create_"):
                assert "dry_run" in inspect.signature(getattr(server, tool)).parameters, tool


def test_the_client_statuses_follow_tool_status(env):  # noqa: F811
    from fabric_backend.tool_status import CLIENTS
    text = _main(_page(client(env=env), env))
    exp = {c.name for c in CLIENTS if c.path == "/mcp/connect" and c.status == "Experimental"}
    for c in g.CLIENTS:
        panel = re.search(rf'<div class="cg-panel cc-panel" role="tabpanel" id="{c.key}".*?</ol></div>', text, re.S).group(0)
        assert ("chip-exp" in panel) == (c.name in exp), c.name
    assert "Claude Code" in exp                                                     # the reason its panel says "not tried yet"
    # CG2: with registration on, the guide also links the docs page for ChatGPT and Codex by its title; that link is
    # the docs' steps, not a panel here (tests/test_cg2_connect_guide_tools.py)
    text = re.sub(r'<a href="/docs/connect/[^"]+">[^<]*</a>', "", text)
    for name in g.LEFT_OUT:                                                          # named only as not tried
        assert f'data-client="{name.lower()}"' not in text
        assert all("not tried" in s for s in re.split(r"(?<=\.)\s", html.unescape(re.sub(r"<[^>]+>", "", text))) if name in s)


# ------------------------------------------------------------------ links, words, structure ---------------------------

def test_every_link_on_the_page_and_in_install_md_resolves(env):  # noqa: F811
    c = client(env=env)
    text = _page(c, env)
    main = _main(text)
    ids = set(re.findall(r'\bid="([^"]+)"', text))
    pages = {}
    for href in {html.unescape(h) for h in re.findall(r'href="([^"]+)"', main)}:
        if href.startswith("#"):
            assert href[1:] in ids, href
        elif href.startswith("/"):
            path, _, frag = href.partition("#")
            r = c.get(path, headers=BROWSER, follow_redirects=True)
            assert r.status_code == 200, href
            pages[path] = r.text
            if frag:
                assert f'id="{frag}"' in r.text, href
        elif href == g.INSTALL_BLOB:
            assert (ROOT / "INSTALL.md").is_file()
        else:
            assert href.startswith(("https://claude.ai/customize/connectors", "vscode:mcp/install?", "vscode-insiders:mcp/install?",
                                    "cursor://anysphere.cursor-deeplink/mcp/install?")), href
    # INSTALL.md's links to the site: the paths and anchors exist
    md = (ROOT / "INSTALL.md").read_text(encoding="utf-8")
    for link in set(re.findall(r"https://krusgraph\.com(/[^\s)`]*)", md)):
        path, _, frag = link.partition("#")
        if path.startswith("/mcp/connect") or path == "/mcp":    # MCP endpoints, not pages (DIRLINK1: the listing's server address)
            continue
        r = c.get(path, headers=BROWSER, follow_redirects=True)
        assert r.status_code == 200, link
        if frag:
            assert f'id="{frag}"' in r.text, link
    assert g.INSTALL_RAW.endswith("/main/INSTALL.md") and g.INSTALL_BLOB.endswith("/main/INSTALL.md")


def test_tabs_and_panels_match_and_one_is_selected(env):  # noqa: F811
    text = _main(_page(client(env=env), env))
    tabs = re.findall(r'<a class="cc-tab" role="tab" id="tab-([\w-]+)" href="#([\w-]+)" aria-controls="([\w-]+)"', text)
    assert [t[0] for t in tabs] == [c.key for c in g.CLIENTS] and all(a == b == d for a, b, d in tabs)
    for key, *_ in tabs:
        assert f'role="tabpanel" id="{key}" aria-labelledby="tab-{key}"' in text
    assert text.count('aria-selected="true"') == 1 and 'aria-orientation="vertical"' in text
    for key, *_ in tabs:                                         # three numbered steps per client: add, sign in, check
        panel = text.split(f'id="{key}" aria-labelledby')[1].split('role="tabpanel"')[0]
        assert re.findall(r'class="cg-step-h"><span class="visually-hidden">Step (\d): </span>([^<]+)', panel) == [
            ("1", "Add it"), ("2", "Sign in with Microsoft"), ("3", "Check it works")], key
        assert "Start Krusgraph" in panel and "no API key" in panel


def test_no_price_no_hub_claim_no_sales_words_and_the_independence_line(env):  # noqa: F811
    from test_site import SALES
    text = _main(_page(client(env=env), env))
    md = (ROOT / "INSTALL.md").read_text(encoding="utf-8")
    for body in (re.sub(r"<[^>]+>", " ", text), md):
        low = body.lower()
        for word in ("price", "pricing", "€", "$/", "sek", "per month", "workload hub", "partner", "certified", "endorsed"):
            assert word not in low, word
        for word in SALES:
            assert word not in low, word
        assert "not made by Microsoft or Anthropic" in body


# ------------------------------------------------------------------ in a browser -----------------------------------------

ENV = {"PRODUCT_NAME": "Krusgraph", "MCP_PUBLIC_URL": "https://krusgraph.test/mcp", "CONTACT_EMAIL": "hello@krusgraph.test",
       "ENTRA_CLIENT_ID": "00000000-0000-0000-0000-000000000000", "ENTRA_CLIENT_SECRET": "test-only", "KRUSGRAPH_PREVIEW": "1",
       "KRUSGRAPH_CLIENT_REGISTRATION": "1", "KRUSGRAPH_REGISTRATION_KEY": "k" * 43, "KRUSGRAPH_REGISTRATION_STORE": "memory"}


@pytest.fixture(scope="module")
def live():
    from test_browser import _playwright_available
    if not _playwright_available():
        if os.environ.get("CI") == "true":
            pytest.fail("node + playwright not available")
        pytest.skip("node + playwright not available")
    sock = socket.socket(); sock.bind(("127.0.0.1", 0)); port = sock.getsockname()[1]; sock.close()
    proc = subprocess.Popen([sys.executable, "-m", "fabric_backend.server", "--host", "127.0.0.1", "--port", str(port)],
                            env=os.environ | ENV, cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(120):
            try:
                urllib.request.urlopen(base + "/healthz", timeout=1); break
            except Exception:
                time.sleep(0.25)
        else:
            pytest.fail("server did not start")
        yield base
    finally:
        proc.terminate(); proc.wait(timeout=10)


def _node(script: str, *args: str, timeout: int = 300) -> dict:
    from test_browser import CHROMIUM
    out = subprocess.run(["node", str(ROOT / "tests" / script), *args] + ([CHROMIUM] if CHROMIUM else []), cwd=ROOT,
                         capture_output=True, text=True, timeout=timeout)
    assert out.returncode == 0, out.stderr[-3000:]
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_by_keyboard_at_390_and_1280_px_light_and_dark(live):
    r = _node("cg1_connect_browser.js", live)
    assert r["errors"] == [], r["errors"]
    keys_ = [c.key for c in g.CLIENTS]
    assert len(r["runs"]) == 4
    for run in r["runs"]:
        where = (run["width"], run["scheme"])
        assert run["status"] == 200 and run["reachedByTab"], where
        assert [s["selected"] for s in run["clients"]] == [[k] for k in keys_], where
        assert [s["shown"] for s in run["clients"]] == [[k] for k in keys_], where      # one panel at a time
        assert all(s["focused"] == s["selected"][0] for s in run["clients"]), where
        assert r and run["wrapped"] == [keys_[0]], where
        assert all(s["wide"] <= s["inner"] for s in run["clients"]), (where, [(s["wide"], s["inner"]) for s in run["clients"]])
        if run["scheme"] == "light":
            assert run["copies"] and all(c["clip"] == c["want"] for c in run["copies"]), where
            assert {c["client"] for c in run["copies"]} == set(keys_), where


from test_a11y1_axe import AXE_VERSION, _summary, axe  # noqa: E402,F401  (axe: the fixture that installs axe-core)


def test_axe_finds_nothing_on_the_page(live, axe):
    report = _node("a11y1_site_axe.js", live, json.dumps(["/mcp/connect"]), str(axe))
    assert report["axe"] == AXE_VERSION and report["errors"] == [] and report["runs"] == 4
    assert report["violations"] == [], _summary(report["violations"], "page")
