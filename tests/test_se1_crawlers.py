"""SE1 (29 November 2026): search engines and AI crawlers find krusgraph.com.

- /robots.txt lets the named search engines and AI crawlers in, AI training crawlers included (the founder's decision of
  29 November 2026), keeps the private paths out for all of them, names /llms.txt and ends with the Sitemap line;
- /sitemap.xml has every public page, the new docs pages included, each with a lastmod from sitemap_dates.json;
- the IndexNow key file is served with the key as its whole body, as text/plain;
- tools/indexnow.py sends the protocol's payload (no network: the opener is a fake) and never fails a deploy;
- the deploy workflow runs it last, non-blocking, after a successful update only;
- server.json names /mcp/connect and the package's version.
"""
from __future__ import annotations

import importlib.util
import json
import re
import sys
import urllib.error
from pathlib import Path
from urllib.robotparser import RobotFileParser

import pytest
import yaml
from starlette.testclient import TestClient

from fabric_backend import discovery, server

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"


def _tool(name):
    spec = importlib.util.spec_from_file_location(f"se1_{name}", TOOLS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    monkeypatch.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    monkeypatch.setenv("CONTACT_EMAIL", "hello@krusgraph.test")
    monkeypatch.delenv("SITE_LASTMOD", raising=False)
    with TestClient(server.build_app()) as c:
        yield c


def _parser(text):
    rp = RobotFileParser()
    rp.parse(text.splitlines())
    return rp


# ------------------------------------------------------------------ robots.txt ---------------------------------------

BRIEF_BOTS = ("Bingbot", "Googlebot", "GPTBot", "OAI-SearchBot", "ChatGPT-User", "ClaudeBot", "Claude-User",
              "Claude-SearchBot", "PerplexityBot", "Perplexity-User", "Applebot", "DuckDuckBot",
              # the founder's decision of 29 November 2026: the AI training tokens are let in too
              "Google-Extended", "Applebot-Extended", "CCBot", "Meta-ExternalAgent")
PUBLIC = ("/", "/start", "/docs", "/docs/facts", "/docs/why", "/docs/answers/why-is-my-power-bi-total-doubled",
          "/docs/explore-and-check/match-records-across-systems", "/llms.txt", "/llms-full.txt", "/sitemap.xml",
          "/mcp/server-card", "/.well-known/ai-catalog.json", "/workload/attestation", "/static/site.css")
PRIVATE = ("/mcp", "/mcp/connect", "/oauth/authorize", "/oauth/callback", "/oauth/token", "/consent/done",
           "/marketplace/landing", "/workload/v1/check", "/admin/campaigns", "/metrics", "/check/event", "/mascots",
           "/example/sales-planning")


def test_robots_lets_every_named_crawler_read_the_public_pages_and_none_the_private_paths(client):
    r = client.get("/robots.txt")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/plain")
    t = r.text
    rp = _parser(t)
    assert set(BRIEF_BOTS) == set(discovery.NAMED_CRAWLERS)
    for bot in BRIEF_BOTS + ("SomeOtherBot",):                                      # named, and * for the rest
        assert bot == "SomeOtherBot" or f"User-agent: {bot}\n" in t, bot
        for path in PUBLIC:
            assert rp.can_fetch(bot, f"https://krusgraph.test{path}"), (bot, path)
        for path in PRIVATE:
            assert not rp.can_fetch(bot, f"https://krusgraph.test{path}"), (bot, path)
    assert "Disallow: /\n" not in t                                                # nobody is asked out of everything


def test_robots_groups_repeat_the_private_paths_because_bing_reads_only_the_most_specific_group(client):
    t = client.get("/robots.txt").text
    groups = [g for g in t.split("\n\n") if "User-agent:" in g]
    star = next(g for g in groups if "User-agent: *\n" in g)
    named = next(g for g in groups if "User-agent: Bingbot\n" in g)
    rules = lambda g: [l for l in g.splitlines() if l.startswith(("Allow:", "Disallow:")) and l != "Allow: /"]
    assert rules(star) == rules(named) and named.rstrip().endswith("Allow: /")
    assert rules(star)[0] == "Allow: /mcp/server-card"                            # before Disallow: /mcp, first-match too
    for p in discovery.PRIVATE_PATHS:
        assert f"Disallow: {p}" in rules(star), p


def test_robots_keeps_the_guided_app_address_out_and_names_the_sitemap_and_llms(client):
    t = client.get("/robots.txt").text
    assert not re.search(r"(?<![\w/.])/app(?=[/\"'?#\s<)]|$)", t)                   # AP1: /app is never named
    assert "# For AI assistants" in t and "https://krusgraph.test/llms.txt" in t and "https://krusgraph.test/llms-full.txt" in t
    assert t.strip().splitlines()[-1] == "Sitemap: https://krusgraph.test/sitemap.xml" and t.count("Sitemap:") == 1
    assert "Disallow: /docs" not in t and "Disallow: /llms" not in t


# ------------------------------------------------------------------ sitemap ------------------------------------------

def test_sitemap_lists_the_new_pages_each_with_a_lastmod(client):
    x = client.get("/sitemap.xml").text
    entries = dict(re.findall(r"<loc>https://krusgraph\.test([^<]*)</loc><lastmod>(\d{4}-\d{2}-\d{2})</lastmod>", x))
    assert len(entries) == x.count("<url>") == len(discovery.sitemap_paths())
    for path in ("/start", "/docs/facts", "/docs/why", "/docs/answers", "/docs/answers/why-is-my-power-bi-total-doubled",
                 "/docs/answers/what-is-an-mcp-server-for-microsoft-fabric",
                 "/docs/explore-and-check/match-records-across-systems"):
        assert path in entries, path
    assert not any(p.startswith(("/app", "/mascots", "/example/", "/mcp")) for p in entries)


def test_sitemap_dates_cover_every_page_and_are_used(client):
    dates = discovery.page_dates()
    paths = discovery.sitemap_paths()
    # the committed file is the fallback (the deploy writes it afresh), so a page added later need not be in it yet
    assert len(set(paths) & set(dates)) >= 80 and {"/start", "/docs/facts", "/docs/why"} <= set(dates)
    x = client.get("/sitemap.xml").text
    assert f"<loc>https://krusgraph.test/docs/facts</loc><lastmod>{dates['/docs/facts']}</lastmod>" in x
    assert dates["/docs/facts"] >= "2026-11-28" and max(dates.values()) > discovery.lastmod()


def test_sitemap_falls_back_without_the_dates_file(client, monkeypatch, tmp_path):
    monkeypatch.setattr(discovery, "SITEMAP_DATES", tmp_path / "missing.json")
    monkeypatch.setenv("SITE_LASTMOD", "2026-11-01")
    x = client.get("/sitemap.xml").text
    assert "<loc>https://krusgraph.test/start</loc><lastmod>2026-11-01</lastmod>" in x
    assert "<lastmod>2026-11-16</lastmod>" in x                                     # a blog post keeps its own date


def test_sitemap_dates_tool_finds_a_source_for_every_page(monkeypatch):
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    sd = _tool("sitemap_dates")
    for path in discovery.PUBLIC_PAGES:
        assert sd.page_sources(path), path                                          # a new page needs a template it can date
    from fabric_backend.pages import docs_pages
    pages = docs_pages()
    systems = sd.system_sources()                                                   # SYSPAGE1: a file per system
    assert all(f.is_file() for f in systems.values()) and len(systems) >= 21
    ranges = {p for p in sd.docs_ranges(pages, "Krusgraph") if p not in systems}
    assert {p["path"] for p in pages} == ranges | set(systems)                      # every docs page's section or file is found


# ------------------------------------------------------------------ IndexNow -----------------------------------------

def test_indexnow_key_file_is_served_with_the_key_as_body(client):
    key = discovery.INDEXNOW_KEY
    assert re.fullmatch(r"[0-9a-f]{32}", key)
    r = client.get(f"/{key}.txt")
    assert r.status_code == 200 and r.text == key
    assert r.headers["content-type"] == "text/plain; charset=utf-8"
    assert client.get("/0123456789abcdef0123456789abcdef.txt").status_code == 404


class _Answer:
    def __init__(self, status):
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_indexnow_payload_follows_the_protocol(tmp_path, capsys):
    ix = _tool("indexnow")
    now = tmp_path / "now.xml"
    before = tmp_path / "before.xml"
    url = lambda p, d: f"<url><loc>https://krusgraph.com{p}</loc><lastmod>{d}</lastmod></url>"
    head = '<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
    now.write_text(head + url("/", "2026-11-29") + url("/docs/facts", "2026-11-29") + url("/privacy", "2026-11-21")
                   + "<url><loc>https://elsewhere.example/x</loc></url></urlset>")
    before.write_text(head + url("/", "2026-11-28") + url("/privacy", "2026-11-21") + "</urlset>")
    sent = []

    def opener(req, timeout):
        sent.append((req.full_url, req.get_method(), dict(req.header_items()), json.loads(req.data), timeout))
        return _Answer(202)

    assert ix.main(["--site", "https://krusgraph.com", "--sitemap", str(now), "--before", str(before)], opener=opener) == 0
    [(endpoint, method, headers, body, timeout)] = sent
    assert endpoint == "https://api.indexnow.org/indexnow" and method == "POST" and timeout <= 30
    assert headers["Content-type"] == "application/json; charset=utf-8"
    assert body == {"host": "krusgraph.com", "key": discovery.INDEXNOW_KEY,
                    "keyLocation": f"https://krusgraph.com/{discovery.INDEXNOW_KEY}.txt",
                    "urlList": ["https://krusgraph.com/", "https://krusgraph.com/docs/facts"]}   # changed and new only
    assert "HTTP 202" in capsys.readouterr().out


def test_indexnow_sends_everything_without_a_previous_sitemap_and_caps_the_list(tmp_path):
    ix = _tool("indexnow")
    urls = {f"https://krusgraph.com/p{i}": "2026-11-29" for i in range(10_005)}
    assert ix.changed(urls, None) == list(urls)
    body = ix.payload("https://krusgraph.com", ix.changed(urls, None), "k" * 32)
    assert len(body["urlList"]) == ix.MAX_URLS == 10_000
    sent = []
    now = tmp_path / "now.xml"
    now.write_text('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://krusgraph.com/</loc></url></urlset>')
    ix.main(["--site", "https://krusgraph.com", "--sitemap", str(now), "--before", str(tmp_path / "none.xml")],
            opener=lambda req, timeout: sent.append(json.loads(req.data)) or _Answer(200))
    assert sent[0]["urlList"] == ["https://krusgraph.com/"]


def test_indexnow_never_fails_the_deploy(tmp_path, capsys):
    ix = _tool("indexnow")
    now = tmp_path / "now.xml"
    now.write_text('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://krusgraph.com/</loc></url></urlset>')

    def refused(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, None)

    def down(req, timeout):
        raise urllib.error.URLError("timed out")

    assert ix.main(["--site", "https://krusgraph.com", "--sitemap", str(now)], opener=refused) == 0
    assert "HTTP 403" in capsys.readouterr().out
    assert ix.main(["--site", "https://krusgraph.com", "--sitemap", str(now)], opener=down) == 0
    assert "HTTP 0" in capsys.readouterr().out
    assert ix.main(["--site", "https://krusgraph.com", "--sitemap", str(tmp_path / "missing.xml")], opener=down) == 0
    assert ix.main(["--site", "http://krusgraph.com"], opener=down) == 2


# ------------------------------------------------------------------ deploy.yml ---------------------------------------

def test_deploy_runs_indexnow_last_non_blocking_after_a_successful_update():
    wf = yaml.safe_load((ROOT / ".github" / "workflows" / "deploy.yml").read_text())
    job = wf["jobs"]["deploy"]
    steps = job["steps"]
    last = steps[-1]
    assert last["id"] == "indexnow" and "python tools/indexnow.py --site" in last["run"]
    assert last["if"] == "success()" and last["continue-on-error"] is True and last["timeout-minutes"] <= 5
    assert "GITHUB_STEP_SUMMARY" in last["run"]                                   # the HTTP status is logged
    ids = [s.get("id") for s in steps]
    assert ids.index("sitemap_dates") < ids.index("update") and ids.index("sitemap_before") < ids.index("update")
    for sid in ("sitemap_dates", "sitemap_before"):
        s = steps[ids.index(sid)]
        assert s["continue-on-error"] is True and s["timeout-minutes"] <= 5, sid
    checkout = next(s for s in steps if s.get("uses", "").startswith("actions/checkout@"))
    assert checkout["with"]["fetch-depth"] == 0                                    # full history for the dates
    assert job["env"]["SITE"] == "https://krusgraph.com"


# ------------------------------------------------------------------ MCP Registry -------------------------------------

def test_registry_entry_names_the_connect_url_and_the_package_version():
    import tomllib
    import fabric_backend
    sj = json.loads((ROOT / "server.json").read_text())
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    assert sj["version"] == version == fabric_backend.__version__ == "0.8.1"      # 0.8.0 is published and cannot change
    assert sj["remotes"] == [{"type": "streamable-http", "url": "https://krusgraph.com/mcp/connect"}]
    doc = (ROOT / "docs" / "INDEXING.md").read_text()
    for needle in ("mcp-publisher login dns --domain krusgraph.com", "mcp-publisher publish", "git tag v0.8.1",
                   "https://krusgraph.com/mcp/connect", discovery.INDEXNOW_KEY):
        assert needle in doc, needle
    assert '"sitemap_dates.json"' in (ROOT / "pyproject.toml").read_text()        # packaged with the server


# ------------------------------------------------------------------ Bing site verification ---------------------------

def test_bing_site_verification_meta_on_the_home_page_and_the_xml_file(client):
    key = discovery.BING_SITE_AUTH
    assert key == "E1F8DB3A6F04B2C4D33FAD95645B6E15"
    home = client.get("/", headers={"accept": "text/html"}).text
    head = home[:home.index("</head>")]
    assert f'<meta name="msvalidate.01" content="{key}" />' in head and home.count("msvalidate.01") == 1
    assert "msvalidate.01" not in client.get("/docs", headers={"accept": "text/html"}).text      # the home page only
    r = client.get("/BingSiteAuth.xml")
    assert r.status_code == 200 and r.headers["content-type"] == "application/xml"
    assert r.text == f'<?xml version="1.0"?>\n<users>\n\t<user>{key}</user>\n</users>'
    assert client.head("/BingSiteAuth.xml").status_code == 200
    rp = _parser(client.get("/robots.txt").text)
    for bot in ("Bingbot", "SomeOtherBot"):
        assert rp.can_fetch(bot, "https://krusgraph.test/BingSiteAuth.xml"), bot
    src = "\n".join(p.read_text() for p in (ROOT / "fabric_backend").glob("*.py"))
    assert src.count(key) == 1                                                     # one constant, in discovery.py


def test_glama_repository_claim_file_names_the_maintainer():
    # lets the maintainer claim the Glama entry for this repository (the domain's claim is /.well-known/glama.json)
    raw = (ROOT / "glama.json").read_text(encoding="utf-8")
    assert raw.endswith("}\n") and json.loads(raw) == {"$schema": "https://glama.ai/mcp/schemas/server.json",
                                                        "maintainers": ["Krusmaster"]}
