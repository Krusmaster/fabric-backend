"""The public site: every page, the static files, the demo plan and the honesty rules the pages must keep."""
import json
from pathlib import Path
import html as _html
import re
import os
import sys
import subprocess

import pytest
from conftest import OnceClient, docs_all
from fabric_backend.pages import docs_pages
from fabric_backend import pages   # BLOG1: the blog posts in PUBLIC

from starlette.testclient import TestClient

from fabric_backend import infer, server
from fabric_backend.pages import PAGES


REPLAY_PAGE = "/docs/get-started/what-you-can-ask"     # YT1: the replay of Krusgraph's answers moved here from the home page


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    monkeypatch.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    monkeypatch.setenv("CONTACT_EMAIL", "hello@krusgraph.test")
    monkeypatch.setenv("ENTRA_CLIENT_ID", "cid-123")
    monkeypatch.delenv("COMPANY_ORGNR", raising=False)
    monkeypatch.delenv("PARTNER_SIGNIN", raising=False)
    with TestClient(server.build_app()) as c:
        yield c


@pytest.fixture
def once(client):
    """TESTSPEED1: the same client with each GET made once per settings (conftest.OnceClient), for the tests that read
    every docs page and change nothing but environment variables before they do."""
    return OnceClient(client)


ALL_PAGES = sorted(set(PAGES) | {"/docs", "/privacy", "/lovable", "/local"})


@pytest.mark.parametrize("path", ALL_PAGES)
def test_every_page_renders_with_title_description_and_footer(client, path):
    r = client.get(path)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert r.headers["cache-control"] == "public, max-age=300"
    html = r.text
    assert "{{" not in html and "{{/IF}}" not in html
    assert re.search(r"<title>[^<]{5,}</title>", html)
    assert re.search(r'<meta name="description" content="[^"]{20,}"', html)
    assert "Microsoft Fabric and Fabric IQ are trademarks of Microsoft Corporation" in html
    assert 'href="/static/site.css?v=' in html and "fonts/fredoka-var.woff2" in html
    assert "fonts.googleapis.com" not in html and "fonts.gstatic.com" not in html
    for m in re.finditer(r'<(?:script|link|img)[^>]+(?:src|href)="([^"]+)"', html):     # no external resources at runtime
        if m.group(0).startswith(('<link rel="canonical"', '<link rel="alternate" hreflang=')):   # a URL, not something loaded (LANG1: hreflang)
            continue
        assert not m.group(1).startswith(("http://", "https://", "//")), m.group(0)
    # the visible off switch, where the page has mascots: test_the_mascot_toggle_is_only_on_pages_with_mascots (n36)
    # only descriptive use of Microsoft; no approval / listing / partner claims
    for banned in ("approved by Microsoft", "Microsoft partner", "listed in the Claude directory", "trusted by", "Microsoft Partner"):
        assert banned.lower() not in html.lower(), banned


def test_nav_and_pages_are_linked(client):
    html = client.get("/").text
    for href in ("/docs", "/support", "/partners", "/check?example=sample&amp;guide=1", "/check", "/start", "/privacy", "https://github.com/Krusmaster/fabric-backend"):
        assert f'href="{href}"' in html, href
    assert '<span class="tagline">For Microsoft Fabric.</span>' in html and "Connected." not in html     # n68: the tagline
    assert 'href="/mascots"' not in html                                                 # review page is unlinked


def test_home_says_what_it_helps_with_before_how_it_connects(client, once):
    """The website brief of 26 October 2026: the hero says what a reader can understand about their Fabric tables
    without needing to know MCP or GraphQL; the API step carries its experimental status where the expectation is made."""
    html = client.get("/").text
    assert "Good things happen when data connects." not in html
    h1 = re.search(r"<h1>(.*?)</h1>", html).group(1)
    # n149 (the UX review of 7 November 2026): the hero leads with the problem; the n39 promise follows above the points
    assert h1 == "Loose notes in. Checked connections out." and "MCP" not in h1          # HERO1 (MSG1 5.1) and "GraphQL" not in h1
    lede = re.search(r'<p class="lede">(.*?)</p>', html).group(1)
    assert lede == "Krusgraph works out how your Fabric tables belong together, and counts it against your rows before anything is built."
    # n196: the USP sentence and its points moved to the top of /docs ("What Krusgraph does")
    docs = client.get("/docs").text
    first = re.search(r"<p>(See how your tables connect:.*?)</p>", docs).group(1)
    assert first.startswith("See how your tables connect: the rule behind every proposed link")      # n39: the USP; n224: S1 section 4 #1
    assert "connect" in first and "MCP" not in first and "GraphQL" not in first and len(first.split()) <= 30
    assert "See how your tables connect:" not in html
    assert 'href="/check?example=sample&amp;guide=1">Try the guided demo<' in html and 'href="/start">Connect to my Fabric<' in html
    # n149: the status is said once, by the tools list, not in the steps
    step3 = re.search(r'<span class="step-n lav">3</span>(.*?)</li>', html, re.S).group(1)
    assert "API" in step3 and "xperimental" not in step3
    # n183: the home page keeps one status line; the long status is in the docs' test status
    # n196: and that line is now in every page's footer
    status = re.search(r'<p class="muted tiny footer-status">(.*?)</p>', html, re.S).group(1)
    assert status.startswith('Krusgraph is a preview service. <a href="/docs#tool-reference">The tools</a>')   # n234
    assert "a tool that has not run against a live Fabric workspace is marked experimental" in docs_all(once)
    # n206: the three steps no longer quote the replay's questions (the replay above them asks them)
    assert "“Plan a backend over the shop lakehouse.”" not in html and "“Create it as shop_api.”" not in html


def test_home_introduces_the_developer_without_a_story(client):
    html = client.get("/").text
    assert "One schema, with the founder" in html and "I’m the developer behind Krusgraph." in html      # HC1: shorter
    note = html[html.index('id="developer"'):html.index("</section>", html.index('id="developer"'))]
    assert 'href="/partners">Try a pilot' in note and 'href="/support">Get help' in note
    assert 'href="mailto:hello@krusgraph.test?subject=Krusgraph">email the founder</a>' in note and "/issues" in note   # feedback: the other ways
    for word in ("price", "kr", "SEK", "response time", "within", "customers"):                       # no prices, terms or customers (n36)
        assert not re.search(rf"\b{word}\b", note, re.I), word
    html = _without_agreed_facts(html)                    # n53: the maintainer's facts line is the one place for it
    assert "Sweden" not in html and "Swedish" not in html                                # no country of origin on the start page


def test_start_page_has_real_instructions_and_no_fake_sign_in(client):
    html = client.get("/start").text
    assert "<h1>Connect Krusgraph</h1>" in html                                     # n73: "Connect", not "Connect to Claude"
    assert "https://krusgraph.test/mcp" in html
    assert "adminconsent?client_id=cid-123" in html
    assert "What will Krusgraph access?" in html and "GraphQLApi.ReadWrite.All" in html and "user_impersonation" in html
    assert "Continue with Microsoft" not in html
    assert "not registered on the Entra app yet" in html                                   # no claim that Claude Code sign-in works today
    assert "can’t sign in to krusgraph.test today" in html                                 # nor Cursor
    # CN1: the three panes became the step-by-step guide (start_guide.py): before you start, one tab per client, the IT box
    for step in ("Choose your AI client", "Add Krusgraph to Claude", "For your IT admin", "If something goes wrong"):
        assert step in html
    assert "The first goal is a plan you have read and checked" in html and "check the plan against the data" in html
    assert html.count('role="tab"') == 3 and 'id="claude"' in html and "Explore a sample first" in html
    # n146: every scope with what the tools use it for and whether anything runs, from access.py (the same table as /it)
    from fabric_backend import access
    assert all(f"<code>{x}</code>" in html for x in access.scopes()) and "Runs or schedules anything?" in html
    assert "DataPipeline.Execute.All" in html and "available when enabled by the operator" not in html
    assert "<code>sample_rows</code> returns up to 20 example rows" in html and "not kept after the request" in html
    assert "Design preview" not in html and 'type="password"' not in html                                       # no fake sign-in


def test_docs_have_the_first_questions_and_the_first_time_errors(client, once):
    docs = docs_all(once)
    assert "Five first questions on a lakehouse nobody has documented" in docs
    for tool in ("analyze_schema", "plan_backend", "validate_plan", "suggest_relationships", "data_dictionary"):
        assert f"({'<code>' + tool + '</code>'}" in docs or f"<code>{tool}</code>" in docs
    assert '<h1 id="first-time-errors">' in docs
    for kind in ("sign_in", "consent", "no_access", "capacity", "schema_not_found"):
        assert f"<code>{kind}</code>" in docs
    assert "Workspace settings → Workspace type → Edit" in docs and "Customize → Connectors → Yours → Reconnect" in docs   # n90: Claude moved Connectors to Customize
    from fabric_backend import errors
    # ONB2 (K5): the hint links the section's own page, which works without JavaScript; /docs#first-time-errors did not
    assert errors.docs_url("first-time-errors").endswith("/docs/get-started/first-time-errors")
    assert client.get("/docs/get-started/first-time-errors").status_code == 200
    for kind in errors.FIRST_TIME:
        assert errors._answer(kind, "x")["hint"].endswith("/docs/get-started/first-time-errors")
    assert "first-time-errors" not in errors._answer("timeout", "x")["hint"]


def test_support_page_is_a_help_page_without_contributions(client):
    html = client.get("/support").text
    assert "<h1>Get help with Krusgraph</h1>" in html and "<title>Get help with Krusgraph</title>" in html
    assert "mailto:hello@krusgraph.test?subject=Help%20with%20Krusgraph" in html
    assert "<code>error</code>, <code>kind</code> and <code>hint</code>" in html and "with no guaranteed response time" in html
    assert 'href="https://github.com/Krusmaster/fabric-backend/issues"' in html and 'href="/docs/get-started/first-time-errors"' in html   # ONB2 (K5)
    for kind in ("sign_in", "consent", "no_access", "capacity", "schema_not_found"):
        assert f"<code>{kind}</code>" in html, kind
    main = html.split('<main id="main"')[1].split("</main>")[0].lower()
    for gone in (r"contribution", r"contribute\b", r"donat", r"\bsek\b", r"\bfund", r"payment", r"help keep"):   # "Contributor" is a Fabric role
        assert not re.search(gone, main), gone
    assert "<form" not in html and "card number" not in html.lower()
    docs = client.get("/docs.md").text
    assert "Support the work" not in docs and "Help keep" not in docs and "[Get help](/support)" in docs
    for t in (client.get("/llms.txt").text, client.get("/llms-full.txt").text, client.get("/").text):
        assert "Support the work" not in t and "contribution" not in t.lower() and "help keep" not in t.lower()


def test_partner_sign_in_button_only_with_flag(client, monkeypatch):
    html = client.get("/partners").text
    assert "Bring one number your team cannot agree on." in html and 'href="/partners/workspace"' in html and "Ask for a first assessment" in html
    assert "No customer data is needed" in html and "SLA" not in html                    # no price, duration or guarantee promised
    assert "never data" not in html and "not a partner programme or a certification, and it is not affiliated with Microsoft" in html
    assert "Continue with Microsoft" not in html
    monkeypatch.setenv("PARTNER_SIGNIN", "1")
    html = client.get("/partners").text
    assert "Continue with Microsoft" in html and 'aria-disabled="true"' in html and "redirect URI" in html


def test_workspace_preview_is_labelled_illustrative(client):
    html = client.get("/partners/workspace").text
    assert "Sample pilot · synthetic data. No customer workspace is connected." in html
    assert "A sample Krusgraph pilot" in html and "your workspace" not in html.lower() and "partner account" not in html
    for step in ("Connect", "Explore", "Review", "Build"):
        assert f'>{step}</span>' in html
    assert "Next step" in html and 'href="/docs"' in html and "seed.py" in html


def test_mascot_review_page_is_noindex(client):
    r = client.get("/mascots")
    assert r.headers["x-robots-tag"] == "noindex, nofollow"
    assert '<meta name="robots" content="noindex,nofollow">' in r.text
    assert "Simulate success" in r.text and "Simulate failure" in r.text and "Accept in this demo" in r.text and "Leave unlinked" in r.text
    assert "Both are valid" not in r.text
    assert "no Fabric call is made" in r.text
    assert "Disallow: /mascots" in client.get("/robots.txt").text


def test_privacy_shows_org_nr_only_when_configured(client, monkeypatch):
    html = client.get("/privacy").text
    assert "org. nr" not in html and "Kruse Consulting AB, Sweden." in html
    assert "without a" in html and "log destination" in html and "zero logs" in html     # the honest logging text
    assert "no database" in html and "in memory" in html
    monkeypatch.setenv("COMPANY_ORGNR", "123456-7890")
    html = client.get("/privacy").text
    assert "Kruse Consulting AB, Sweden (org. nr 123456-7890)" in html
    footer = client.get("/").text.split('<footer class="site-footer">')[1]
    # G1: the company details have their own line (legal.py): the registry address unless the deployment sets another
    assert "Kruse Consulting AB · Open source under the MIT licence" in footer and "Sweden" not in _without_agreed_facts(footer)
    assert "Kruse Consulting AB · Org. no. 123456-7890 · Uppsala and Bern" in footer


def test_docs_describe_the_data_path(client, once):
    html = docs_all(once)
    assert 'id="what-it-accesses"' in html and "Your access tokens, and the Fabric and SQL tokens exchanged on your behalf" in html and "held in memory only" in html and "no database" in html
    assert "https://krusgraph.test/mcp" in html and "client_id=cid-123" in html
    assert "<td><code>create_backend</code></td>" in html
    for code, text in infer.RULES.items():                                                 # the rules table comes from the engine
        if code != "confirmed":
            assert f"<td>{code}</td>" in html, code
    assert "<code>keys</code> override from the caller" in html


@pytest.mark.parametrize("path,ctype", [("/static/site.css", "text/css"), ("/static/site.js", "text/javascript"),
                                        ("/static/mascots.js", "text/javascript"), ("/static/fonts/fredoka-var.woff2", "font/woff2"),
                                        ("/static/fonts/nunito-var.woff2", "font/woff2"), ("/static/favicon.svg", "image/svg+xml"),
                                        ("/static/favicon.png", "image/png"), ("/static/og.svg", "image/svg+xml"), ("/static/og.png", "image/png"),
                                        ("/static/fonts/OFL-Fredoka.txt", "text/plain")])
def test_static_files_are_served_with_cache_headers(client, path, ctype):
    r = client.get(path)
    assert r.status_code == 200 and r.headers["content-type"].startswith(ctype)
    assert r.headers["cache-control"] == "public, max-age=86400"
    assert client.get(path + "?v=abc").headers["cache-control"] == "public, max-age=31536000, immutable"


@pytest.mark.parametrize("path", ["/static/../pyproject.toml", "/static/fonts/../../server.py", "/static/", "/static/nope.css", "/static/site.css/",
                                  "/static/%00", "/static/a%00b.css", "/static/" + "x" * 300 + ".css", "/static/" + "y" * 100 + "/" + "z" * 150 + ".css"])
def test_static_refuses_traversal_and_unknown_files(client, path):
    assert client.get(path).status_code == 404


def test_demo_plan_is_the_real_engine_output(client):
    r = client.get("/demo/plan.json")
    assert r.status_code == 200 and r.headers["cache-control"] == "public, max-age=3600"
    d = r.json()
    assert d["engine"] == "fabric_backend.infer.plan" and d["label"] == "Illustrative demo"
    assert [t["name"] for t in d["tables"]] == ["customers", "categories", "products", "addresses", "orders", "order_items", "audit_log"]
    assert len(d["relationships"]) == 6 and d["keyless"] == ["audit_log"] and d["ambiguous"] == []
    assert {(r["source"], r["target"], r["rule"]) for r in d["relationships"]} == {
        ("products", "categories", "R1"), ("addresses", "customers", "R1"), ("orders", "customers", "R1"),
        ("order_items", "orders", "R1"), ("order_items", "products", "R1"), ("audit_log", "customers", "R1")}
    assert d["unlinked"] == [{"table": "orders", "column": "ship_to_id",
                              "note": "no rule matched: not named after another table, and not another table's key name"}]
    keys = {t["name"]: (t["key"], t["key_rule"]) for t in d["tables"]}
    assert keys["order_items"] == (["order_id", "line_no"], "K1") and keys["audit_log"] == ([], "K3")
    assert d["rules"] == infer.RULES
    # the one suggestion is the engine's: suggest_relationships on the synthetic rows, with its data check (home page round 1)
    [sug] = d["suggestions"]
    assert (sug["table"], sug["column"], sug["target"], sug["target_cols"]) == ("orders", "ship_to_id", "addresses", ["address_id"])
    assert sug["source"] == "suggest_relationships" and sug["score"] == 3.94
    assert "ship-to" in sug["why"] and "orders -> customers <- addresses" in sug["why"]
    assert sug["evidence"]["inclusion"] == 1.0 and sug["evidence"]["rows_with_value"] == 60 and sug["evidence"]["distinct_values"] == 15
    assert sug["check"] == "All 60 orders in this sample have a ship_to_id that exists in addresses (15 different addresses)."
    assert sug["runner_up"] == {"target": "customers", "matched": 35, "rows_with_value": 60}
    # no real-looking data: the synthetic seed only
    text = json.dumps(d)
    assert "shop" in text and "@" not in text


def test_rule_wording_matches_the_engine_docstring():
    doc = infer.__doc__
    for code, text in infer.RULES.items():
        if code == "confirmed":
            continue
        assert text.split(" (")[0].split(" — ")[0] in doc, code


def test_operator_values_are_escaped_in_templates(monkeypatch):
    monkeypatch.setenv("PRODUCT_NAME", "A&B <x>")
    monkeypatch.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    monkeypatch.setenv("CONTACT_EMAIL", 'me"@krusgraph.test')
    with TestClient(server.build_app()) as c:
        for path in ("/", "/support", "/docs", "/privacy"):
            html = c.get(path).text
            assert "<x>" not in html and "A&amp;B &lt;x&gt;" in html, path
        for path in ("/", "/support"):                                                   # templates: attribute-safe too
            html = c.get(path).text
            assert 'me"@' not in html and "me&quot;@" in html, path
        assert "subject=Help%20with%20A%26B%20%3Cx%3E" in c.get("/support").text


def test_mcp_and_oauth_routes_are_untouched(client, monkeypatch):
    assert client.get("/healthz").json()["ok"] is True
    assert "build" not in client.get("/healthz").json()
    monkeypatch.setenv("KRUSGRAPH_BUILD", "src-0123456789abcdef")
    assert client.get("/healthz").json()["build"] == "src-0123456789abcdef"
    r = client.post("/mcp", json={})
    assert r.status_code in (400, 401, 406)                                              # the MCP endpoint still answers (bearer mode: no 401 gate)


def test_home_hero_and_trust_row(client):
    html = client.get("/").text
    assert 'class="kicker"' not in html                                                  # no all-caps eyebrows
    assert 'class="hero-figure"' not in html and 'id="home-graph"' not in html           # the graph and its mascots are on /demo
    # n196: "What Krusgraph reads" left the home page for /docs ("Data and access"); the footer links how data is handled
    assert 'class="trust"' not in html and "What Krusgraph reads" not in html
    assert '<a href="/privacy">How data and access are handled</a>' in html[html.index('<footer class="site-footer">'):]
    assert "Your data never leaves Fabric" not in html


# ------------------------------------------------------------------ SEO and agent discovery ---------------------

PUBLIC = ["/", "/check", "/start", "/getting-started", "/choose", "/ways", "/sap", "/sources", "/sources/salesforce", "/sources/dynamics365", "/sources/sap", "/sources/m3", "/docs", "/lovable", "/local", "/use-cases", "/use-cases/build", "/scores", "/privacy", "/trust", "/security", "/it", "/support", "/partners", "/partners/workspace", "/pricing", "/terms", "/cookies", "/accessibility",   # G1
          "/blog", *["/blog/" + x["slug"] for x in pages.BLOG_POSTS],                                     # n145, D2; BLOG1: the folder
          "/de", "/ch", "/dk", "/sv"]                                                                         # LANG1
LANGS = {"/de": "de", "/ch": "de-CH", "/dk": "da", "/sv": "sv"}                                               # LANG1: the pages not in English


def test_every_public_page_has_canonical_open_graph_and_twitter_tags(client):
    titles = set()
    for path in PUBLIC:
        html = client.get(path).text
        assert f'<html lang="{LANGS.get(path, "en")}">' in html
        canonical = "https://krusgraph.test" + path
        assert f'<link rel="canonical" href="{canonical}">' in html, path
        assert f'<meta property="og:url" content="{canonical}">' in html, path
        own = next((x["image"] for x in pages.BLOG_POSTS if path == "/blog/" + x["slug"] and x["image"].endswith((".webp", ".png"))), "")
        img = "https://krusgraph.test" + (own or "/static/og.png")              # BLOG1: a post with a raster image shares it
        assert f'<meta property="og:image" content="{img}">' in html
        assert '<meta name="twitter:card" content="summary_large_image">' in html
        assert f'<meta name="twitter:image" content="{img}">' in html
        assert re.search(r'<meta name="twitter:title" content="[^"]{5,}">', html)
        assert 'content="noindex' not in html, path
        titles.add(re.search(r"<title>([^<]+)</title>", html).group(1))
    assert len(titles) == len(PUBLIC)                                                     # every title is unique


def test_json_ld_on_home_only_and_only_facts(client):
    html = client.get("/").text
    blocks = [json.loads(b) for b in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)]
    app = next(b for b in blocks if b["@type"] == "SoftwareApplication")
    org = next(b for b in blocks if b["@type"] == "Organization")
    assert app["name"] == "Krusgraph" and app["applicationCategory"] == "DeveloperApplication" and app["operatingSystem"] == "Web"
    assert "offers" not in app                                                           # no price line (decided 26 October 2026)
    assert app["url"] == "https://krusgraph.test/" and "https://github.com/Krusmaster/fabric-backend" in app["sameAs"]
    assert org["name"] == "Kruse Consulting AB" and org["email"] == "hello@krusgraph.test"
    text = json.dumps(blocks).lower()
    for banned in ("aggregaterating", "ratingvalue", "review", "downloads", "interactioncount"):
        assert banned not in text, banned
    # AI1: of the docs pages, only the Answers pages carry structured data (TechArticle, FAQPage; tests/test_ai1_ai_readable.py)
    from fabric_backend.pages import docs_pages
    assert not [x["path"] for x in docs_pages() if x["group"] != "Answers" and "application/ld+json" in client.get(x["path"]).text]


def test_sitemap_lists_public_pages_only(client):
    r = client.get("/sitemap.xml")
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/xml")
    locs = re.findall(r"<loc>([^<]+)</loc>", r.text)
    sub = [x["path"] for x in docs_pages()[1:]]                     # n86a: and the docs' sub-pages
    assert locs == ["https://krusgraph.test" + p for p in PUBLIC + sub] and len(sub) > 20
    assert r.text.count("<lastmod>") == len(PUBLIC) + len(sub) and "mascots" not in r.text
    for loc in locs:
        assert client.get(loc.replace("https://krusgraph.test", "")).status_code == 200


def test_robots_points_at_sitemap_and_keeps_mascots_out(client):
    t = client.get("/robots.txt").text
    assert "Disallow: /mascots" in t and "Sitemap: https://krusgraph.test/sitemap.xml" in t
    assert "Allow: /mcp/server-card" in t


def test_llms_txt_follows_the_format_and_links_markdown(client):
    r = client.get("/llms.txt")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/plain")
    t = r.text
    assert t.startswith("# Krusgraph\n\n> ")
    for tool in ("list_sources", "list_tables", "plan_backend", "create_backend", "rayfin_connector", "query_graphql"):
        assert f"`{tool}`" in t
    assert "https://krusgraph.test/mcp" in t and "Microsoft Entra work account" in t and "introspection" in t
    links = re.findall(r"\]\((https://krusgraph\.test/[^)]+)\)", t)
    for md in ("/docs.md", "/start.md", "/privacy.md", "/lovable.md", "/local.md", "/check?example=sample&guide=1", "/demo/plan.json", "/mcp/server-card"):
        assert "https://krusgraph.test" + md in links, md


@pytest.mark.parametrize("path,needle", [("/docs.md", "## Tools"), ("/privacy.md", "Kruse Consulting AB"),
                                         ("/start.md", "# Connect Krusgraph"), ("/lovable.md", "# Build a Lovable app on your Fabric tables"),
                                         ("/local.md", "# Run Krusgraph locally")])
def test_markdown_versions(client, path, needle):
    r = client.get(path)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/markdown")
    assert needle in r.text and "{{" not in r.text and "<svg" not in r.text and "<div" not in r.text


def test_start_md_keeps_the_permissions_table(client):
    t = client.get("/start.md").text
    assert ("| Permission | Granted | What the tools use it for | Runs or schedules anything? |\n| --- | --- | --- | --- |\n"
            "| `User.Read` (Microsoft Graph) | before 28 October 2026 | sign-in only; nothing else is read from Microsoft Graph | no |") in t
    assert "```\nhttps://krusgraph.test/mcp\n```" in t and "](https://krusgraph.test/docs)" in t


@pytest.mark.parametrize("registration", ["", "1"])
def test_lovable_page_follows_the_path_of_30_october(client, monkeypatch, registration, once):
    """n73: /lovable is the way that worked on 30 October 2026 (docs/LOVABLE-END-TO-END.md): Krusgraph as a custom MCP
    connector in Lovable at /mcp/connect (plan, check, create), the three portal steps (app registration, Contributor on
    the workspace, introspection: the one with no API), then Lovable's Fabric connector. Status words from tool_status's
    two Lovable rows; no screenshots; the /mcp/connect address only when client registration is on."""
    monkeypatch.setenv("KRUSGRAPH_CLIENT_REGISTRATION", registration)
    assert 'href="/lovable"' in client.get("/").text                                      # footer
    assert 'href="/lovable"' in docs_all(once)
    html = client.get("/lovable").text
    assert "https://docs.lovable.dev/integrations/microsoft-fabric" in html and "https://docs.lovable.dev/integrations/custom-mcp" in html
    for step in ("Plan, check and create the API from Lovable", "The three portal steps", "Connect Lovable", "Contributor", "Introspection", "has no API"):
        assert step in html, step
    mcp = next(c for c in ts.CLIENTS if c.name == "Lovable" and c.where.startswith("via MCP"))
    api = next(c for c in ts.CLIENTS if c.name == "Lovable" and c.where.startswith("via the GraphQL"))
    # n234: no test record on the page: no dates, no docs/ file, no status set by whom; one plain qualifier for creating
    assert mcp.note not in html and api.note not in html and "docs/LIVE-TEST.md" not in html and "works since" not in html
    assert "Creating a new API is experimental" in html
    assert "untested" not in html and "<img" not in html.split("<main")[1]
    assert ("https://krusgraph.test/mcp/connect" in html) is bool(registration)
    if not registration:
        assert "client registration switched off" in html and "continue at step 2" in html


def test_server_card_is_public_and_follows_the_discovery_doc(client):
    r = client.get("/mcp/server-card", headers={"Accept": "application/mcp-server-card+json"})
    assert r.status_code == 200 and r.headers["content-type"] == "application/mcp-server-card+json"
    assert r.headers["access-control-allow-origin"] == "*" and r.headers["access-control-allow-methods"] == "GET"
    assert r.headers["access-control-expose-headers"] == "ETag" and "If-None-Match" in r.headers["access-control-allow-headers"]
    assert r.headers["cache-control"] == "public, max-age=3600" and r.headers["etag"]
    card = r.json()
    assert card["$schema"] == "https://static.modelcontextprotocol.io/schemas/v1/server-card.schema.json"
    assert card["name"] == "test.krusgraph/krusgraph" and card["title"] == "Krusgraph"
    assert 0 < len(card["description"]) <= 100 and card["websiteUrl"] == "https://krusgraph.test/"
    assert card["repository"] == {"url": "https://github.com/Krusmaster/fabric-backend", "source": "github"}
    remote = card["remotes"][0]
    assert remote["type"] == "streamable-http" and remote["url"] == "https://krusgraph.test/mcp"
    assert remote["supportedProtocolVersions"] and all(re.match(r"^\d{4}-\d{2}-\d{2}$", v) for v in remote["supportedProtocolVersions"])
    assert "tools" not in card                                                             # primitives are listed at runtime
    import tomllib
    from pathlib import Path
    assert card["version"] == tomllib.loads((Path(__file__).resolve().parent.parent / "pyproject.toml").read_text())["project"]["version"]
    again = client.get("/mcp/server-card", headers={"If-None-Match": r.headers["etag"]})
    assert again.status_code == 304 and again.headers["etag"] == r.headers["etag"]
    pre = client.options("/mcp/server-card")
    assert pre.status_code == 204 and pre.headers["access-control-allow-origin"] == "*"


def test_ai_catalog_points_at_the_server_card(client):
    r = client.get("/.well-known/ai-catalog.json")
    assert r.status_code == 200 and r.headers["content-type"] == "application/ai-catalog+json"
    assert r.headers["access-control-allow-origin"] == "*" and r.headers["cache-control"] == "public, max-age=3600"
    entry = r.json()["entries"][0]
    assert r.json()["specVersion"] == "1.0"
    assert entry == {"identifier": "urn:air:krusgraph.test:mcp:krusgraph", "type": "application/mcp-server-card+json",
                     "url": "https://krusgraph.test/mcp/server-card"}


def test_server_json_matches_the_package_and_the_card():
    import tomllib
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    sj = json.loads((root / "server.json").read_text())
    version = tomllib.loads((root / "pyproject.toml").read_text())["project"]["version"]
    assert sj["$schema"] == "https://static.modelcontextprotocol.io/schemas/2025-12-11/server.schema.json"
    assert sj["name"] == "com.krusgraph/krusgraph" and sj["version"] == version and len(sj["description"]) <= 100
    import fabric_backend
    assert fabric_backend.__version__ == version                                          # the card and serverInfo read this
    from changelog_text import changelog_text
    assert changelog_text().split("\n## ")[1].split()[0] == version       # REL081: the SBOM workflow needs the section on the tag
    assert sj["remotes"] == [{"type": "streamable-http", "url": "https://krusgraph.com/mcp/connect"}]   # SE1: clients register there
    from fabric_backend.discovery import DESCRIPTION
    assert sj["description"] == DESCRIPTION


def test_ai_crawlers_are_named_in_robots_and_the_full_text_is_one_fetch(client):
    t = client.get("/robots.txt").text
    from urllib.robotparser import RobotFileParser                                      # SE1: one named group, read as a parser does
    rp = RobotFileParser()
    rp.parse(t.splitlines())
    for bot in ("OAI-SearchBot", "ChatGPT-User", "Claude-SearchBot", "Claude-User", "GPTBot", "ClaudeBot", "Google-Extended", "CCBot"):
        assert f"User-agent: {bot}\n" in t and rp.can_fetch(bot, "https://krusgraph.test/docs"), bot
        assert not rp.can_fetch(bot, "https://krusgraph.test/mascots") and not rp.can_fetch(bot, "https://krusgraph.test/mcp"), bot
    assert t.count("Disallow: /mcp\n") == 2 and t.strip().endswith("sitemap.xml")
    full = client.get("/llms-full.txt")
    assert full.status_code == 200 and full.headers["content-type"].startswith("text/plain")
    for marker in ("/docs.md -->", "/start.md -->", "/lovable.md -->", "/privacy.md -->", "## How relationships are inferred", "Snowflake"):
        assert marker in full.text, marker
    llms = client.get("/llms.txt").text
    assert "## Connect" in llms and "/llms-full.txt" in llms and "claude mcp add --transport http" in llms and "list_workspaces" in llms


def test_pages_point_agents_at_their_markdown_twin_and_home_declares_the_website(client):
    for path in ("/docs", "/start", "/privacy", "/lovable"):
        html = client.get(path).text
        assert f'<link rel="alternate" type="text/markdown" href="{path}.md"' in html, path
        assert 'content="index,follow,max-snippet:-1,max-image-preview:large"' in html, path
        assert client.get(path + ".md").status_code == 200
    home = client.get("/").text
    assert 'type="text/markdown"' not in home and '"@type": "WebSite"' in home
    assert 'name="robots" content="noindex' not in home
    assert 'content="index,follow' not in client.get("/mascots").text                     # noindex pages get no index directive


def test_fabric_iq_is_described_on_home_docs_and_llms(client, once):
    # n183: the "Build on the relationships you've reviewed" list moved from the home page to the docs' How it works
    docs = docs_all(once)
    assert "Build on the relationships you've reviewed." in docs and "Fabric IQ ontology draft (preview)" in docs
    assert '<h1 id="fabric-iq-the-same-graph-as-an-ontology">' in docs and "ontology_draft" in docs and "Item.ReadWrite.All" in docs
    assert "ontology_draft" in client.get("/docs.md").text and "`ontology_draft`" in client.get("/llms.txt").text
    assert "Fabric IQ" in client.get("/llms-full.txt").text


def test_docs_list_every_tool_the_server_defines_and_home_states_the_verification(client, once):
    import re
    from fabric_backend import server
    defined = {m.group(1) for m in re.finditer(r"^def (\w+)\(", open(server.__file__).read(), re.M)}
    tools = {"list_workspaces", "list_sources", "list_tables", "plan_backend", "sample_rows", "validate_plan", "create_backend",
             "describe_backend", "query_graphql", "rayfin_connector", "ontology_draft", "semantic_model_draft", "join_path",
             "data_dictionary", "dbt_schema", "plan_drift", "create_semantic_model", "create_views", "create_data_agent",
             "app_starter", "app_readiness", "lineage", "analyze_schema", "suggest_relationships", "create_ontology",
             "silver_notebook_draft", "create_silver_notebook", "drift_monitor_draft", "create_drift_monitor", "answer_query_draft",
             "compare_semantic_model", "gold_views_draft", "create_gold_views", "export_item_definitions"}
    assert tools <= defined
    docs = docs_all(once)
    for t in tools:
        assert f"<code>{t}</code>" in docs, t
    assert "Cold start" in docs and "min_replicas" in docs and "26 October 2026" in docs
    assert "never a cold start" not in docs and "well under a second" not in docs
    home = client.get("/").text
    from fabric_backend import tool_status as ts
    assert "Check the plan against the data" in client.get(REPLAY_PAGE).text   # YT1: the replay's question, on its docs page now
    assert "last tried live" not in docs and "docs/LIVE-TEST.md" not in docs   # n234
    llms = client.get("/llms.txt").text
    assert "`validate_plan`" in llms and "`describe_backend`" in llms and "/demo/validation.json" in llms
    assert "Fifty tools" in llms and "K0–K5 for keys, R0–R4 for relationships" in llms and "Eleven" not in llms
    assert not re.search(r"\b[KR]0–[KR]\d", home) and "K0–K3" not in docs              # no rule ranges in the marketing text


def test_the_site_icon_is_served_at_the_root_where_directories_look():
    from starlette.testclient import TestClient
    from fabric_backend import server
    c = TestClient(server.build_app())
    ico = c.get("/favicon.ico")
    assert ico.status_code == 200 and ico.headers["content-type"] == "image/x-icon" and ico.content[:4] == b"\x00\x00\x01\x00"
    touch = c.get("/apple-touch-icon.png")
    assert touch.status_code == 200 and touch.content[:8] == b"\x89PNG\r\n\x1a\n"
    assert c.get("/static/icon-512.png").status_code == 200


def test_local_page_registry_line_and_plugin_coming_soon(client, once):
    html = client.get("/local").text
    assert "Trusted_Connection=yes;TrustServerCertificate=yes" in html and "db_datareader" in html and "FABRIC_SOURCE_KIND" in html
    assert "Experimental: tried on SQL Server 2022" in html and "not yet with Windows sign-in" in html and 'href="/docs"' in html
    assert "28 October 2026" not in html and "docs/LOCAL.md" not in html and "docs/DEMO-20-MIN.md" not in html   # n234
    assert 'href="/local"' in docs_all(once) and "/local" in client.get("/sitemap.xml").text
    assert "https://krusgraph.test/local.md" in client.get("/llms.txt").text and "/local.md -->" in client.get("/llms-full.txt").text
    t = docs_all(once)                                       # n183: the registry line moved from the home page to the docs
    assert "registry.modelcontextprotocol.io" in t and "com.krusgraph/krusgraph" in t
    docs = docs_all(once)
    assert "coming soon" not in docs and "plugin/krusgraph" in docs and "planned and not published yet" in docs   # QA3: no undated promise
    for t in (docs, client.get("/").text, client.get("/llms.txt").text):
        assert "Claude directory" not in t and "connector directory" not in t and "Verified connector" not in t


# ------------------------------------------------------------------ status words and the data path (round n11) ----

STATUS_WORDS = ("Tested end to end", "Tried live", "Experimental", "Draft only", "Available when enabled by the operator", "Planned")


def _match_on() -> int:
    from fabric_backend.record_match import on
    return int(on())


def test_docs_give_every_tool_a_status_in_the_shared_words(client):
    """n146: the status word, then the fields: the last operation tried live (date, what, result) and what is still open.
    Experimental only for a tool never tried live; no tool needs a permission the hosted app lacks (access.GRANTED)."""
    md = client.get("/docs.md").text
    rows = [r for r in md.splitlines() if r.startswith("| `") and r.count("|") >= 6]
    assert "| Tool | Status | What it changes | Does | Arguments |" in md                      # status visible without scrolling
    shown = {r.split("|")[1].strip().strip("`"): r.split("|")[2].strip() for r in rows}
    assert len(shown) == 50 + _match_on(), sorted(shown)        # MR1: match_records when KRUSGRAPH_MATCH_RECORDS is on; n219: start; n229: verify_build; CA1: publish_catalog; Q2: the three Qlik tools; AP2: the analysis pack; RQ1: requirements_draft; BL64: semantic_view_draft; MIGDL1: directlake_move_draft
    # n234 (the founder, 12 November 2026): the docs page says plain words only; the record below stays in tool_status,
    # docs/LIVE-TEST.md and these tests
    for tool, status in shown.items():
        assert status == (ts.plain(tool) or "—"), (tool, status)
        assert "last tried live" not in status and "docs/" not in status, tool
    assert "last tried live" not in md and "docs/LIVE-TEST.md" not in md and "## Test status" in md
    tools = {t: ts.label(t) for t in shown}
    for tool, status in tools.items():
        assert status.startswith(STATUS_WORDS), (tool, status)
        assert not status.startswith("Available when enabled by the operator"), tool
        assert status.startswith("Experimental") is (ts.live_fields(tool) == ("", "", "") and ts.STATUS[tool].kind != ts.DRAFT), tool
    for tool in ("create_silver_notebook", "create_gold_views", "create_drift_monitor"):      # created live on 28 October 2026 (n33)
        assert tools[tool].startswith("Tried live; last tried live 28 October 2026: created") and "been run in Fabric" in tools[tool], tool
    assert tools["create_pipeline"].startswith("Tried live; last tried live 7 November 2026") and "run 9de8bc49" in tools["create_pipeline"]
    assert "all three steps succeeded" in tools["create_pipeline"]
    assert "HTTP 403 FeatureNotAvailable" in tools["create_ontology"] and "cause unknown" not in md + tools["create_ontology"]
    assert ts.LIVE_RUN_BUILD == "src-df29c45febaec4b0 (main 5adace8)" and ts.FIRST_RUN_DATE == "26 October 2026"
    assert "22 tools" not in md and "for real" not in md
    assert tools["create_backend"].startswith("Tested end to end as an update in place; last tried live 26 November 2026: "
                                              "created shop_api_2 as a new item")                                   # LV1
    assert tools["create_backend"].endswith("still open: no query has been run against the new API created live on 26 "
                                            "November 2026 (shop_api_2)")
    assert tools["create_report"].startswith("Tried live; last tried live 7 November 2026: created shop_report_visuals on shop_model")   # n151
    assert tools["create_views"].startswith("Tested end to end as a dry run; last tried live 27 October 2026")
    assert tools["create_views"].endswith("still open: creating them: Experimental; creating has no recorded live run")
    assert tools["create_data_agent"].startswith("Tested end to end as a dry run")
    assert "created live on 29 October 2026 as shop_model_live" in tools["create_semantic_model"]
    for tool in ("ontology_draft", "semantic_model_draft", "data_dictionary", "dbt_schema", "app_starter", "answer_query_draft",
                 "rayfin_connector", "export_item_definitions"):
        assert tools[tool].startswith("Tested end to end (a draft; creates nothing); last tried live 27 October 2026"), tool
    tested = {t for t, s in tools.items() if s.startswith("Tested end to end")}
    assert tested == {"list_workspaces", "list_sources", "list_tables", "sample_rows", "plan_backend", "validate_plan",
                      "suggest_relationships", "analyze_schema", "join_path", "describe_backend", "query_graphql",
                      "answer_query_draft", "app_readiness", "app_starter", "plan_drift", "lineage", "review_plan", "dbt_schema",
                      "data_dictionary", "semantic_model_draft", "ontology_draft", "rayfin_connector", "silver_notebook_draft",
                      "gold_views_draft", "drift_monitor_draft", "export_item_definitions", "create_views", "create_data_agent",
                      "create_backend"}   # the run of 27 October, create_backend as an update in place
    assert "`create_backend` does not run it for you" in md                               # validation is a step you ask for


def test_privacy_names_samples_and_checks_separately(client):
    html = client.get("/privacy").text
    assert "Everything the service handles passes through its memory and nowhere else" not in html
    assert "only when you run a query" not in html
    assert "<code>sample_rows</code> returns up to 20 rows" in html and "Only the counts come back" in html
    for heading in ("Your Microsoft account", "Metadata, samples and query results", "Access tokens", "Technical logs",
                    "Third parties: Microsoft and your MCP client", "Contact and requests"):
        assert f">{heading}</h2>" in html, heading


def test_use_cases_mark_outputs_with_the_docs_status(client):
    html = client.get("/use-cases").text
    assert "(planned)" not in html and "What do you need to understand about your data?" in html
    assert "time it takes to read and accept a plan" not in html and "defensible to auditors" not in html
    first = html.split('id="try"')[0]                                                   # the synthetic note comes first
    assert "The examples are synthetic: invented tables and rows, not customer projects." in first


@pytest.mark.parametrize("registration", ["", "1"])
def test_no_page_claims_every_tool_nothing_stored_or_cursor_as_a_working_client(client, monkeypatch, registration):
    """The text review of 26 October: no "every tool" (most tools are not live-tested), no "Nothing stored" (tokens,
    usage records and logs exist). Cursor is named as working only where the hosted service signs it in: with client
    registration off, only as a client that cannot sign in; with it on (live test of 27 October 2026), in a sentence
    that sends it to /mcp/connect, gives the date it was tested, says what Krusgraph does not accept, or in the hub.
    n82: Cursor is Tested end to end (the founder's decision of 2 November 2026), and the Connect menu's "Add to Cursor" item,
    shown only once tool_status records Cursor as signed in, no longer needs "Experimental:" before it; nor does the home
    page's "connects Claude, VS Code and Cursor to Microsoft Fabric through MCP" (pages._clients_sentence, the same rule)."""
    from fabric_backend.discovery import PUBLIC_PAGES
    monkeypatch.setenv("KRUSGRAPH_CLIENT_REGISTRATION", registration)
    paths = PUBLIC_PAGES + ["/docs.md", "/start.md", "/privacy.md", "/lovable.md", "/local.md", "/use-cases.md",
                            "/llms.txt", "/llms-full.txt", "/mcp/server-card"]
    for path in paths:
        text = client.get(path).text
        if path == "/start":            # CN1: the picker's tab label and the Cursor tab (its steps only with registration on,
            text = re.sub(r'<div class="cg-picker".*?</div>|<div class="cg-panel" role="tabpanel" id="cursor".*?</ol></div>|'
                          r'<div class="cg-panel" role="tabpanel" id="cursor".*?</p></div>', " ", text, flags=re.S)   # else why not; tests/test_cn1_start_guide.py)
        if path in ("/start.md", "/llms-full.txt"):     # CN1: the same Cursor tab, as Markdown
            text = re.sub(r"### Add \w+ to Cursor.*?(?=### Add \w+ to VS Code)", " ", text, flags=re.S)
        if registration:                # AGT1: the "Connect an AI tool" pages (only with registration on) give Cursor's steps;
            # Cursor is Tested end to end in tool_status.CLIENTS, and tests/test_agt1_connect_agents.py checks those pages
            text = re.sub(r"## Connect an AI tool\n.*?(?=\n## Tutorials\n)", " ", text, flags=re.S)
            text = re.sub(r"\[Connect Krusgraph to Cursor\]\([^)]*\)|Connect Krusgraph to Cursor|connect-krusgraph-to-cursor|/docs/connect/cursor",
                          " ", text)
        plain = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text))
        low = plain.lower()
        for banned in ("every tool", "nothing stored", "stores nothing", "never data", "stays in your tenant"):   # n66: the last one
            assert banned not in low, (path, banned)
        for sentence in re.split(r"(?<=[.;!?])\s+", plain):
            if "cursor" not in sentence.lower():
                continue
            if not registration:
                assert re.search(r"can(?:no|’|')t|not registered|not supported", sentence), (path, sentence)
            else:
                assert re.search(r"can(?:no|’|')t|not registered|not supported|mcp/connect|27 October 2026|does not accept|"
                                 r"Where you build|Experimental|Anysphere|/oauth|Add to Cursor|to Microsoft Fabric through MCP", sentence), (path, sentence)



def test_docs_and_llms_place_krusgraph_beside_microsofts_fabric_mcp_servers_without_claiming_ties(client, once):
    """Round n12: one section in /docs and one line in llms.txt and the server instructions on working with Microsoft's
    official Fabric MCP servers, with Microsoft's own pages linked; no partnership, endorsement or certification."""
    from fabric_backend import server
    docs = docs_all(once)
    assert "With Microsoft’s Fabric MCP servers" in docs or "With Microsoft's Fabric MCP servers" in docs
    for link in ("https://github.com/microsoft/mcp/blob/main/servers/Fabric.Mcp.Server/README.md",
                 "https://learn.microsoft.com/fabric/iq/connectors/fabric-iq-mcp", "https://github.com/microsoft/powerbi-modeling-mcp"):
        assert link in docs, link
    llms = client.get("/llms.txt").text
    assert "Microsoft's own Fabric MCP servers" in llms and "not affiliated with Microsoft" in llms
    assert "Microsoft's own Fabric MCP servers" in server.mcp.instructions
    for text in (docs, llms, server.mcp.instructions):
        low = text.lower()
        for banned in ("partner of microsoft", "microsoft partner", "in partnership with microsoft", "approved by microsoft",
                       "recommended by microsoft"):          # n53: the only partner wording is test_who_stands_behind_it's
            assert banned not in low, banned


def test_privacy_and_docs_say_exactly_what_is_read_about_personal_data_and_labels(client, once):
    html = client.get("/privacy").text
    assert "show_personal_data=true" in html and "judged by the column" in html and "label’s id only" in html or "label's id only" in html
    assert "no call goes to GitHub, Azure" in html and "compare_semantic_model" in html
    docs = docs_all(once)
    assert "Personal data and sensitivity labels." in docs and "never from the values" in docs


# ------------------------------------------------------------------ creating is not tested end to end (n12 follow-up) ----

_CREATE_CLAIMS = [
    # "tested end to end" said of the GraphQL API or the SQL views as things created, without "dry run" or "querying";
    # a table row ends the search, in Markdown (|) and in HTML (</tr>; n82: Lovable's client rows are Tested end to end)
    re.compile(r"\b(?:GraphQL API|SQL views)\b(?:(?!dry run|querying|existing|in place|\n\n|\||</tr>)[\s\S]){0,200}?\btested end to end\b(?!\s*(?:\(dry run\)|as a dry run))", re.I),
    # create_backend or create_views with the status word and no dry run
    re.compile(r"\bcreate_(?:backend|views)`?\s*\|\s*Tested end to end(?!\s*(?:\(dry run\)|as a dry run|\(27 October 2026: update in place|as an update in place))"),
    # create_backend said to have created something, or to have run live
    re.compile(r"\bcreate_backend`?\s+(?:created|ran live|was run live)\b|\bLive on 25 October; `create_backend", re.I),
    # create_views said to have created its schema or a view for real
    re.compile(r"create_views`?[^\n]{0,120}\b(?:created (?:a |its |the )?schema|for real)\b", re.I),
]


def _create_claims(text: str) -> list[str]:
    return [m.group(0)[:160] for rx in _CREATE_CLAIMS for m in rx.finditer(text)]


def test_creating_the_api_or_the_views_is_never_called_tested_end_to_end(client):
    """Decisions 1 and 11 of 26 October 2026: create_backend had not been run live, and create_views ran as a dry run
    only. Since 27 October create_backend's update in place of shop_api is tested end to end; creating a new API is not,
    and is never called so."""
    import pathlib
    from fabric_backend import server, use_cases
    from fabric_backend.discovery import PUBLIC_PAGES
    # the detector catches the sentences that used to be there
    for old in ("- **GraphQL API**: an API for GraphQL item in your workspace, for an app or for questions in Claude (tested end to end)",
                "- **SQL views**: wide T-SQL views over the plan's joins on the SQL analytics endpoint (tested end to end)",
                "| `create_backend` | Tested end to end | creates/updates one item",
                "`create_backend` created `shop_api` and a second run answered `mode: updated`",
                "| Live on 25 October; `create_backend` now refuses to drop relationships",
                "| `create_views` | Tested end to end (a schema and one wide view created for real); the header views are unit-tested |"):
        assert _create_claims(old), old
    for ok in ("| `create_views` | Tested end to end (dry run); creating and the header views are unit-tested |",
               "| `create_views` | Tested end to end as a dry run; creating them: Experimental |",
               "- **GraphQL API**: an API for GraphQL item (creating it: experimental; querying an existing one: tested end to end)",
               "- **SQL views**: wide T-SQL views (tested end to end as a dry run; creating them: experimental)"):
        assert not _create_claims(ok), ok
    texts = {p: client.get(p).text for p in list(PUBLIC_PAGES) + ["/docs.md", "/start.md", "/privacy.md", "/lovable.md", "/local.md",
                                                                  "/use-cases.md", "/llms.txt", "/llms-full.txt"]}
    root = pathlib.Path(__file__).resolve().parents[1]
    for f in [root / "README.md", *sorted((root / "docs").glob("*.md"))]:
        texts[str(f.relative_to(root))] = f.read_text(encoding="utf-8")
    texts["server instructions"] = server.mcp.instructions
    found = {p: _create_claims(t) for p, t in texts.items() if _create_claims(t)}
    assert not found, found
    status = {name: tag for name, _what, tag in use_cases.OUTPUTS}
    assert status["GraphQL API"] == "creating a new API is experimental"     # n234: plain words, no test record
    assert status["SQL views"] == "experimental"


def test_docs_are_grouped_and_every_old_section_anchor_still_resolves(client, once):
    """The website brief of 26 October 2026 groups /docs into five parts; links into the old sections (from the home
    page, /start, the README and other sites) must keep landing on the same section."""
    docs = docs_all(once)
    groups = re.findall(r'<h[12] id="([^"]+)">', "".join(client.get(x["path"]).text for x in __import__("fabric_backend.pages").pages.docs_pages() if x["depth"] < 2))
    assert groups[0].startswith("why-")                    # n23: "Why <product>" ahead of the five parts
    # n86b: Concepts; W8: why-choose; MF1: /docs/why; DS1: six menu groups (Why, Get started, How it works, Check, Build,
    # Run and reference, the last made of the five sections from krusgraph-for-fabric on); W8's eight points are a page of "Why"
    # TT1: Tutorials after Get started
    assert groups[1:] == ["why-krusgraph", "get-started", "connect-an-ai-tool", "tutorials",   # AGT1: Connect an AI tool
                          "how-it-works", "check", "build", "choosing-what-to-build",   # ITEMS1: one page per item
                          "systems",                                  # SYSDOC1: the source systems
                          "business-systems", "crm", "service-desks", "webshops", "payments",   # SYSPAGE1: a table (SYS5: shops, payments)
                          "databases", "files-and-formats",
                          "data-platforms", "also-in-the-docs",       # per kind of system, and the related pages
                          "krusgraph-for-fabric",
                          "hosting-and-permissions", "tool-reference", "support", "troubleshooting",
                          "answers"]   # AI1: the Answers part comes last
    for anchor in ("connect", "what-it-accesses", "what-you-can-ask", "review-check-then-create", "test-status", "tools",
                   "how-relationships-are-inferred", "cold-start-and-min-replicas-if-you-run-it-yourself", "one-plan-five-fabric-pieces",
                   "with-microsoft-s-fabric-mcp-servers", "fabric-iq-the-same-graph-as-an-ontology", "sources",
                   "databricks-draft-only", "first-time-errors", "two-steps-stay-manual", "use-with-lovable", "for-agents", "keep-your-review",
                   "support"):
        assert f'id="{anchor}"' in docs, anchor
    # every in-site link to a /docs anchor lands on an id that exists
    ids = set(re.findall(r'\sid="([^"]+)"', docs))
    for page in ("/", "/start", "/explore", "/use-cases", "/lovable", "/local", "/partners", "/support", "/docs"):
        for frag in re.findall(r'href="/docs#([^"]+)"', client.get(page).text):
            assert frag in ids, (page, frag)
    # n86a: the menu nests each page under its group, in the order of DOCS.md
    menu = re.search(r'<nav class="docs-menu"[^>]*>(.*?)</nav>', client.get("/docs").text, re.S).group(1)
    assert menu.index('href="/docs/get-started"') < menu.index('href="/docs/get-started/connect"') < menu.index('href="/docs/explore-and-check"')


def _without_agreed_facts(text: str) -> str:
    """n53 (29 October 2026): the maintainer asked for "Based in Uppsala, Sweden, and Bern, Switzerland" and "Hosted in
    Azure, Sweden Central" in the footer, his text on the home page and /it; anywhere else the rule below still holds."""
    # n177: the founder, 9 November 2026: the four ways say where the data passes ("Krusgraph (Sweden Central)"), a fact
    # about the data path in the product offering (offering.py), not a selling point
    return (text.replace("Based in Uppsala, Sweden, and Bern, Switzerland", "").replace("Hosted in Azure, Sweden Central", "")
            .replace("Krusgraph (Sweden Central)", "").replace("(Azure, Sweden Central)", ""))


def test_sweden_stays_a_privacy_fact_not_a_selling_point(client):
    """The brief of 26 October 2026: the operator, IMY and Sweden Central stay in /privacy; the product pages do not
    sell the product on where it is made. Swedish as a language the tools read (kund, a question in Swedish) is a
    feature, not a location claim."""
    privacy = client.get("/privacy").text
    assert "Kruse Consulting AB, Sweden" in privacy and "IMY" in privacy and "Sweden Central" in privacy
    for path in ("/", "/use-cases", "/start", "/partners", "/support", "/explore", "/lovable", "/local", "/docs", "/llms.txt"):
        text = _without_agreed_facts(re.sub(r"<[^>]+>", " ", client.get(path).text))
        assert not re.search(r"\b(?:Sweden|Swedish (?:company|team|developer|consultan\w*)|Stockholm|svensk\w*)\b", text), path


def test_experimental_status_sits_next_to_the_creating_step(client, once):
    """Wherever a page offers creating the API as a step, the step itself says it is experimental and links the test
    status, so the claim and its status cannot drift apart on different parts of the page."""
    # n149 (the UX review of 7 November 2026): on the home page the status is said once, in the tools list's section,
    # where the creating tools are offered; the steps above it make no claim about creating
    # n183: the home page has one status line linking the test status, which says what is experimental
    home = client.get("/").text
    pitch = home[:home.index('id="offering"')]                 # the hub further down keeps its own sources' status
    assert "xperimental" not in pitch and "Tested end to end on" not in home and 'href="/docs#tool-reference">The tools' in home
    assert "xperimental" in docs_all(once)
    start = client.get("/start").text
    assert "Creating a new API is experimental" in start              # n234: the plain qualifier beside the step
    lovable = client.get("/lovable").text
    assert "xperimental" in lovable


def test_one_status_source_covers_exactly_the_hosted_tools(client):
    """tool_status is the shared source the brief of 26 October asks for: every hosted tool has one entry with its four
    fields, the docs render from it, and a tool that creates is never called tested end to end beyond a dry run."""
    import asyncio
    from fabric_backend import server, tool_status as ts
    hosted = {t.name for t in asyncio.run(server.mcp.list_tools())}
    assert set(ts.STATUS) == hosted, sorted(set(ts.STATUS) ^ hosted)
    md = client.get("/docs.md").text
    for name, s in ts.STATUS.items():
        assert s.available in (ts.HOSTED, ts.OPERATOR) and s.kind in (ts.READS, ts.DRAFT, ts.CREATES) and s.changes and s.tested
        assert f"| `{name}` | {ts.plain(name) or '—'} | {s.changes} | " in md, name     # n234: plain words on /docs
        if s.kind == ts.CREATES and s.live:                                       # a dry run, or what the one live call did
            assert (s.dry_run_only and "tested end to end as a dry run" in ts.label(name).lower()
                    or name in ts.LIVE_RUN_PARTLY and "update in place" in ts.label(name)
                    or name in ts.REVIEWED and "created live" in ts.label(name)), name
        if s.kind != ts.CREATES:
            assert s.changes.startswith("nothing"), name
    assert set(ts.LIVE_RUN) <= hosted and len(set(ts.LIVE_RUN)) == len(ts.LIVE_RUN)
    llms = client.get("/llms.txt").text
    assert all(f"`{t}`" in llms for t in ts.LIVE_RUN) and f"{len(ts.LIVE_RUN)} tools were run" in llms


def test_the_notes_in_the_tools_answers_follow_tool_status(monkeypatch):
    """The live test of 27 October 2026: lineage, app_readiness and others still answered "not yet run against a live
    workspace" after they had run live. Each tool's note about how far it has run now comes from
    tool_status.answer_note, so it changes with the status. Every hosted tool is called as the golden tests call it."""
    import sys
    import requests
    import golden_support as gs
    from test_golden import HOSTED_CALLS
    from fabric_backend import server, tool_status as ts
    fake = gs.FakeFabric()
    for verb in ("get", "post", "patch"):
        monkeypatch.setattr(requests, verb, getattr(fake, verb))
    monkeypatch.setitem(sys.modules, "pyodbc", gs.fake_pyodbc())
    monkeypatch.setattr(server.auth, "fabric", lambda ctx: "fabric-token")
    monkeypatch.setattr(server.auth, "sql", lambda ctx: "sql-token")
    monkeypatch.setattr(server, "limiter", None)
    carried = set()
    for name, kwargs in HOSTED_CALLS:
        try:
            out = json.loads(getattr(server, name)(**kwargs))
        except ValueError:
            continue
        note = out.get("note") if isinstance(out, dict) else None
        if not isinstance(note, str):
            continue
        if ts.STATUS[name].live:
            assert "not yet run against a live" not in note.lower() and "26 october 2026, not yet" not in note.lower(), (name, note)
        if ts.answer_note(name) in note:
            carried.add(name)
    assert {"lineage", "app_readiness", "app_starter", "semantic_model_draft", "compare_semantic_model", "create_semantic_model",
            "create_views", "create_data_agent", "create_ontology", "silver_notebook_draft", "gold_views_draft",
            "drift_monitor_draft", "export_item_definitions"} <= carried, sorted(carried)



# ------------------------------------------------------------------ home page round 1: the guided ship-to example ------

# ------------------------------------------------------------------ round n17: the guided demo on a page of its own ----

def _hub(client):
    # n206: the hub left the home page (one diagram there, the four products); pages.hub_html still renders it
    from fabric_backend import pages
    assert '<section class="wrap connects"' not in client.get("/").text
    html = pages._fill(pages.hub_html())
    after_hero = html.split('<section class="wrap connects"', 1)[1]
    after_hero = '<section class="wrap connects"' + after_hero
    row = after_hero.split("</section>", 1)[0]
    visual = re.search(r'<div class="hub">(.*)</div>\s*<p class="muted tiny connects-status"', row, re.S).group(1)   # n91: the node links to /start, so the visual as a whole is not aria-hidden
    groups = {h: re.findall(r"<li><b>(.*?)</b>(.*?)</li>", g)
              for h, g in re.findall(r'<div class="hub-group[^"]*"[^>]*><p class="hub-h"[^>]*>(.*?)</p><ul[^>]*>(.*?)</ul>', visual, re.S)}
    said = re.search(r'<p class="visually-hidden">(.*?)</p>', row, re.S).group(1)
    return row, visual, groups, said


def _note(row):
    """n95: the muted line under the hub, its text without the link, and the link."""
    m = re.search(r'<p class="muted tiny connects-status"><span aria-hidden="true">(.*?)</span> <a href="([^"]+)">([^<]+)</a></p>', row, re.S)
    assert m, row
    return m.group(1), m.group(2), m.group(3)


def test_home_hub_shows_the_data_what_is_built_and_where_you_build_with_statuses_from_tool_status(client):
    """The founder's brief of 27 October 2026: under the hero a hub, "Your data in Fabric" and "What Krusgraph builds in
    Fabric" on the left, Krusgraph in the middle ("one plan, the rule behind every relationship"), "Where you build" on
    the right, joined by lines as in the graph; text names only, no third-party logos; the disclaimer word for word. A
    built part says "creates" only when tool_status records it created live on the hosted service (in the live run or after it),
    "draft" otherwise; the warehouse and the SQL database, not yet read live, are marked experimental. With client
    registration off, the only MCP client named is Claude."""
    from fabric_backend import tool_status as ts
    row, visual, groups, said = _hub(client)
    assert list(groups) == ["Your data in Fabric", "What Krusgraph builds in Fabric", "Where you build"]
    assert groups["Your data in Fabric"] == [("Lakehouse", ""), ("Warehouse", ""), ("SQL database", "")]   # n95: no tags
    assert groups["What Krusgraph builds in Fabric"] == [(n, "") for n, _ in ts.BUILDS]
    assert "hub-tag" not in row and "status-tag" not in row
    note, href, text = _note(row)                                                       # n95: the statuses, once, under the hub
    assert note == "Lakehouse is tested end to end; Warehouse and SQL database are experimental."     # n146: the app has every permission
    assert (href, text) == ("/docs#test-status", "Status per tool")
    assert groups["Where you build"] == [("Claude", '<span class="hub-via">via MCP</span>'),
                                         ("Lovable", '<span class="hub-via">via the GraphQL API</span>')]   # n82: Tested end to end
    assert '<a class="c-hub c-hub-logo hub-go" href="/start" aria-label="Connect Krusgraph to Claude: the guide">' in visual   # n68: the logo in the middle; n91: a link to the guide
    assert '<span class="c-hub-word" aria-hidden="true">krusgraph</span>' in visual
    assert "one plan, the rule behind every relationship" in visual
    assert visual.count('class="hub-link ') == 2                                        # the lines on the left; the right one is the hub's
    assert re.findall(r'<svg class="([^"]+)"', row) == ["logo-mark"] and not re.search(r"<(img|picture|object|image)\b", row) and "data-mascot" not in row   # our mark only, no third-party logos
    for part in ("hub-build c-sage\" aria-hidden=\"true\"", '<span class="hub-sub" aria-hidden="true">', '<i class="hub-end" aria-hidden="true">',
                 "hub-where c-mustard\" aria-hidden=\"true\"", '<p class="hub-h" aria-hidden="true">Your data in Fabric</p><ul aria-hidden="true">'):
        assert part in visual, part                                                    # the visual stays hidden from screen readers, the node's link does not
    plain = re.sub(r"<[^>]+>", " ", row)
    for other in ("VS Code", "Visual Studio", "Cursor", "Copilot", "ChatGPT", "Windsurf", "Claude Code", "Glama"):
        assert other not in plain, other
    for part in ("Your data in Fabric: Lakehouse, Warehouse and SQL database.",
                 "one plan, with the rule behind every relationship",
                 "Claude connects to Krusgraph through MCP",
                 "Lovable uses the GraphQL API Krusgraph makes in Fabric rather than Krusgraph itself"):
        assert part in said, part
    assert said.startswith("Your data in Fabric: Lakehouse, Warehouse and SQL database. " + note + " ")   # the same reservation, heard
    assert not re.search(r"\bcreates\b", said.replace(note, "")), said                # nothing is said to be created without it
    assert ('<p class="muted tiny connects-note">Independent product, not made by Microsoft, '
            'Anthropic or Lovable.</p>') in row


@pytest.mark.parametrize("registration", ["", "1"])
def test_the_hub_has_no_connect_button_and_its_node_links_to_the_guide(client, monkeypatch, registration):
    """n91 (the founder's decision of 2 November 2026): no Connect button in the hub's "Your data in Fabric" card; the hero's
    chooser (#connect) stays, and so do the links to /#connect. The node in the middle (the mark and the word) is a link to
    /start, the whole node is the link, it is named for where it leads, and it is the hub's one stop on the keyboard: no
    aria-hidden around it, no tabindex taking it out. The inline mode's CSS is gone; the node looks the same at rest."""
    monkeypatch.setenv("KRUSGRAPH_CLIENT_REGISTRATION", registration)
    html = client.get("/").text
    row, visual, _, _ = _hub(client)                                               # n206: rendered on its own, off the home page
    assert "<details" not in row and "data-connect" not in row and "<summary" not in row and ">Connect<" not in row
    assert "connect-inline" not in html and 'connect_menu_html("inline")' not in (Path(__file__).resolve().parents[1] / "fabric_backend/pages.py").read_text()
    hero = html.split('class="ctas hero-ctas" id="connect"', 1)[1].split("</div>", 1)[0]
    # n149: the client chooser is on /start; HERO1: the hero's one button is /check, the way to /start is further down
    assert "<details" not in hero and 'href="/start"' not in hero and '<a class="btn primary" href="/check">' in hero
    focusable = re.findall(r"<(a|button|summary|input|select|textarea)\b([^>]*)>", visual)
    assert len(focusable) == 1 and focusable[0][0] == "a", focusable                 # the node, and nothing else in the hub
    node = re.search(r'<span class="hub-node">(.*?)</span><span class="hub-sub"', visual, re.S).group(1)
    link = re.fullmatch(r'<a class="c-hub c-hub-logo hub-go" href="/start" aria-label="([^"]+)">(.*?)</a><i class="hub-end" aria-hidden="true"></i>', node, re.S)
    assert link and link.group(1) == "Connect Krusgraph to Claude: the guide", node    # the mark and the word inside the one link
    assert '<svg class="logo-mark"' in link.group(2) and ">krusgraph</span>" in link.group(2)
    assert "tabindex" not in node and "role=" not in node
    before = visual.split("<a ", 1)[0]
    opened = len(re.findall(r"<(div|span)\b", before)) - len(re.findall(r"</(div|span)>", before))
    ancestors = re.findall(r"<(?:div|span)\b[^>]*>", before)[-opened:]
    assert ancestors == ['<div class="hub-mid">', '<span class="hub-node">'] and not any("aria-hidden" in a for a in ancestors), ancestors
    css = (Path(__file__).resolve().parents[1] / "fabric_backend/static/site.css").read_text()
    assert "connect-inline" not in css
    rest = re.search(r"a\.hub-go\{([^}]*)\}", css).group(1)
    assert "text-decoration:none" in rest and "color:var(--ink)" in rest and not re.search(r"(^|;)(padding|border|margin|font|width|height|display)[a-z-]*:", rest), rest
    assert re.search(r"a\.hub-go:hover\{[^}]*box-shadow", css) and re.search(r"a\.hub-go:focus-visible\{", css)


def test_home_hub_names_vs_code_and_cursor_once_the_hosted_service_signs_them_in(client, monkeypatch):
    """Cursor (and VS Code) only once the hosted service supports their sign-in: with client registration on, as
    recorded in tool_status.CLIENTS_TESTED (27 October 2026); Anysphere joins the disclaimer with Cursor."""
    from fabric_backend import tool_status as ts
    monkeypatch.setenv("KRUSGRAPH_CLIENT_REGISTRATION", "1")
    row, visual, groups, said = _hub(client)
    assert [n for n, _ in groups["Where you build"]] == ["Claude", "VS Code", "Cursor", "Lovable"]
    assert "Claude, VS Code and Cursor connect to Krusgraph through MCP" in said        # n82: the founder's decision of 2 November 2026
    for name in ("Claude", "VS Code", "Cursor", "Lovable"):                             # no Experimental tag on any of them
        assert "experimental" not in dict(groups["Where you build"])[name], name
    assert "Independent product, not made by Microsoft, Anthropic, Anysphere or Lovable.</p>" in row
    monkeypatch.setattr(ts, "CLIENTS_TESTED", {k: v for k, v in ts.CLIENTS_TESTED.items() if k != "Cursor"})   # not recorded as tested: not named
    row, visual, groups, said = _hub(client)
    assert [n for n, _ in groups["Where you build"]] == ["Claude", "VS Code", "Lovable"] and "Cursor" not in row
    assert "Anysphere" not in row


def test_home_hub_follows_tool_status_when_another_part_is_tested(client, monkeypatch):
    """n95: the line under the hub is built from tool_status, with no names written into it: sources, clients that are
    not tested end to end, and the permission the hosted service does not ask for."""
    from fabric_backend import tool_status as ts
    monkeypatch.setattr(ts, "SOURCES", (("Lakehouse", True), ("Warehouse", True), ("Eventhouse", False)))
    row, visual, groups, said = _hub(client)
    note = _note(row)[0]
    assert note.startswith("Lakehouse and Warehouse are tested end to end; Eventhouse is experimental.") and note in said
    assert [n for n, _ in groups["Your data in Fabric"]] == ["Lakehouse", "Warehouse", "Eventhouse"]
    monkeypatch.setattr(ts, "CLIENTS", tuple(ts.ClientStatus(c.name, c.where, c.path, "Experimental" if c.name == "Lovable" and not c.path else c.status,
                                                             c.works_since, c.note) for c in ts.CLIENTS))
    note = _note(_hub(client)[0])[0]
    assert "Lovable is experimental as a client" in note
    import dataclasses
    for _, t in ts.BUILDS:
        monkeypatch.setitem(ts.STATUS, t, dataclasses.replace(ts.STATUS[t], available=ts.HOSTED))
    note = _note(_hub(client)[0])[0]
    assert "permission" not in note


def test_start_docs_and_llms_send_other_clients_to_mcp_connect_only_when_registration_is_on(client, monkeypatch, once):
    start, docs, llms = client.get("/start").text, docs_all(once), client.get("/llms.txt").text
    for text in (start, docs, llms):
        assert "/mcp/connect" not in text
    assert "that is the client it has been tested with" in start
    monkeypatch.setenv("KRUSGRAPH_CLIENT_REGISTRATION", "1")
    start, docs, llms = client.get("/start").text, docs_all(once), client.get("/llms.txt").text
    assert "<code>https://krusgraph.test/mcp/connect</code>" in start and 'href="/docs#other-mcp-clients"' in start
    assert "Claude Code and Glama are experimental" in start and "27 October 2026" not in start     # n234: no test record
    assert 'id="other-mcp-clients"' in docs and "https://krusgraph.test/mcp/connect" in docs
    for client_ in ("VS Code", "Cursor", "Glama", "Claude Code"):
        assert client_ in docs, client_
    assert "(not tried yet)" in docs and "unsupported protocol" in docs
    assert "streamable HTTP at `https://krusgraph.test/mcp/connect`" in llms and "docs.md#other-mcp-clients" in llms
    assert "that is the client it has been tested with" not in start and "cannot sign in to" not in llms
    docs_start = client.get("/docs").text                           # n196: the line moved with "What Krusgraph reads"
    assert "Krusgraph connects Claude, VS Code and Cursor to Microsoft Fabric through MCP" in docs_start      # n82: no Experimental


def test_why_section_is_one_text_on_docs_docs_md_and_llms_full(client, once):
    """'Why Krusgraph' comes from DOCS.md alone, so the three pages cannot say different things (n23)."""
    import re
    from fabric_backend.pages import docs_md
    md = docs_md()
    why = md[md.index("## Why "):md.index("## Get started")]
    assert "When " in why and "row-level security" in why and "(#app-access)" in why
    for word in ("zero-ETL", "AI-driven", "gold standard", "saves costs"):
        assert word.lower() not in why.lower(), word
    assert client.get("/docs.md").text.count(why) == 1
    assert why.strip() in client.get("/llms-full.txt").text
    html = docs_all(once)
    assert re.search(r'<h2 id="why-[^"]+">Why ', html) and '<h1 id="app-access">App access</h1>' in html
    assert "can see data they have no permission to read" in md


# ------------------------------------------------------------------ n30: the site says no more than tool_status --------
# A sentence that names one tool or one client with a status word must use that tool's or client's own word, and no
# page uses the sales words the maintainer ruled out.
from fabric_backend import tool_status as ts  # noqa: E402
from fabric_backend.discovery import PUBLIC_PAGES  # noqa: E402

CLAIM_PAGES = PUBLIC_PAGES + ["/docs.md", "/start.md", "/privacy.md", "/lovable.md", "/local.md", "/use-cases.md",
                        "/llms.txt", "/llms-full.txt", "/mcp/server-card"]
SALES = ("ai-driven", "ai-powered", "zero-etl", "zero etl", "gold standard", "guldstandard", "saves costs", "save costs",
         "cost savings", "sparar kostnader", "best-in-class", "revolutionary", "game-changing", "enterprise-grade", "seamless", "effortless", "magic")
WORDS = {w.lower() for w in ts.WORDS}


def _claim_sentences(text: str):
    out = []
    for block in re.split(r"\n|</(?:tr|li|p|h\d|summary)>|<br\s*/?>", text):     # a table row, a list item or a line on its own
        plain = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", block)).replace("`", "").replace("\\_", "_")
        out += re.split(r"(?<=[.!?])\s+", plain)
    return out


def _claim_named(sentence: str, names) -> list[str]:
    return [n for n in names if re.search(rf"(?<![\w-]){re.escape(n)}(?![\w-])", sentence)]


@pytest.mark.parametrize("registration", ["", "1"])
def test_status_words_on_the_site_match_tool_status(client, monkeypatch, registration):
    monkeypatch.setenv("KRUSGRAPH_CLIENT_REGISTRATION", registration)
    clients = {c.name: c.status.lower() for c in ts.CLIENTS if c.name != "Claude"}
    bad = []
    for path in CLAIM_PAGES:
        for sentence in _claim_sentences(client.get(path).text):
            low = sentence.lower()
            used = {w for w in WORDS if w in low}
            if not used:
                continue
            # a row about a function outside the hosted tools or about a client carries that one's word, checked below
            other = any(f.replace("`", "") in sentence for f, *_ in ts.FUNCTIONS) or "(client)" in sentence
            tools = [] if other else _claim_named(sentence, ts.STATUS)
            if len(tools) == 1:
                own = ts.label(tools[0]).lower() + " " + ts.plain(tools[0])   # n234: a page may say less than the record
                bad += [(path, tools[0], w, sentence) for w in used if w not in own]
            for c in ([] if _claim_named(sentence, ts.STATUS) else _claim_named(sentence, clients)):   # not a tool's row
                if "tested end to end" in used and clients[c] != "tested end to end" and "experimental" not in low:
                    bad.append((path, c, "tested end to end", sentence))
    assert not bad, bad[:5]


def test_no_page_uses_the_ruled_out_sales_words(client):
    for path in CLAIM_PAGES:
        low = client.get(path).text.lower()
        for word in SALES:
            assert word not in low, (path, word)


# ------------------------------------------------------------------ n36: the mascot toggle goes with the mascots --------
# The footer said "Mascots: on" on pages with no mascot (the home page, /docs). The toggle is rendered only where the page
# has a placeholder or draws mascots by script (/demo's graph), or (n93) has the chat demo's button, which shows Onto;
# tests/browser_check.js checks the same on screen.
@pytest.mark.parametrize("path", PUBLIC_PAGES + ["/mascots"])
def test_the_mascot_toggle_is_only_on_pages_with_mascots(client, path):
    text = client.get(path).text
    body = text[text.index("<main"):text.index("</main>")] if "<main" in text else text
    expected = "data-mascot=" in body or 'data-page="demo"' in body or 'id="kgcLaunch"' in text
    assert ("data-mascot-toggle" in text) == expected, path


def test_the_home_page_shows_the_total_that_doubles_first_and_the_map_later(client, once):
    from fabric_backend.seed import AMOUNT_DEMO
    text = client.get("/").text
    amount = AMOUNT_DEMO["orders"][1][0][2]
    assert text.index('id="offering"') < text.index('id="faq"')   # n196: no #data; n206: the hub left, the diagram stays
    # HOME2: the before and after card left the home page
    assert 'id="example"' not in text and "The order total, doubled" not in text and f"{amount * 2:,.0f}".replace(",", " ") not in text
    docs = docs_all(once)                                   # n183: the status sentence moved to the docs' test status
    words = re.sub(r"\?v=[0-9a-f]+", "", text)              # SRC2: the asset hash (06dc67403b) is not a status
    assert "403" not in words and "cause unknown" not in text and "not yet reviewed" not in text


def test_the_same_promise_on_the_site_docs_llms_and_readme(client):
    """n39: one promise for people and agents, each point backed by a tool in tool_status."""
    from fabric_backend import tool_status as ts
    from fabric_backend.discovery import DESCRIPTION, USP, USP_POINTS
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    import html as _html
    docs = _html.unescape(client.get("/docs").text)                   # n196: the promise left the home page for /docs
    assert USP not in _html.unescape(client.get("/").text)
    for text in (docs, client.get("/docs.md").text, client.get("/llms.txt").text, readme):
        assert USP in text
    for text in (client.get("/docs.md").text, client.get("/llms.txt").text, readme):
        assert all(p in text for p in USP_POINTS)
    assert client.get("/mcp/server-card").json()["description"] == DESCRIPTION and USP.startswith(DESCRIPTION.split(",")[0])
    for tool in ("validate_plan", "sap_pack_draft", "create_backend", "semantic_model_draft", "ontology_draft", "create_data_agent"):
        assert tool in ts.STATUS, tool
    art = docs[docs.index('<article class="prose docs">'):]
    first = art.index(USP)
    assert art.find("MCP", first) > art.index("<ul>", first) and art.find("open source", 0, first) == -1


def test_the_hero_plays_a_session_of_real_runs_with_where_and_when(client):
    """n47: the box under the heading shows real questions and shortened answers and says where and when they ran.
    n49: two of them now create (an ontology, a semantic model), and the caption says which and when.
    YT1: the box moved, unchanged, from the home page's hero to the docs page "What you can ask"."""
    home = client.get("/").text
    assert '<figure class="session"' not in home and "session-turn" not in home
    # n196: the film sits between the buttons and (YT1) the YouTube film, in the replay's former place
    assert home.index("<h1") < home.index("hero-ctas") < home.index('id="film"') < home.index('id="demo-film"') < home.index('id="offering"')
    html = client.get(REPLAY_PAGE).text
    box = html[html.index('<figure class="session"'):html.index("</figure>", html.index('<figure class="session"'))]
    assert html.index('<h1 id="what-you-can-ask">') < html.index('<figure class="session"') < html.index("<code>list_workspaces</code>")
    assert 'class="session-pause" aria-pressed="false"' in box and "<input" not in box and "<textarea" not in box
    assert re.findall(r'class="session-tool">(\w+)<', box) == ["plan_backend", "validate_plan", "create_ontology", "create_semantic_model"]
    assert "synthetic" in box and "8 November 2026" in box and "29 October 2026" in box and "read only" in box and "created" in box


def test_the_played_session_pauses_only_by_its_button_and_says_it_is_a_replay(client):
    """n48: on touch :hover sticks after a tap, so no :hover rule may pause the session; the box says it is a replay and
    carries two links shown by a tap, with no input field."""
    css = client.get("/static/site.css").text
    assert not re.search(r"\.session[^{,]*:hover[^{]*\{[^}]*animation-play-state", css)
    html = client.get(REPLAY_PAGE).text                               # YT1: the replay's page now
    box = html[html.index('<figure class="session"'):html.index("</figure>", html.index('<figure class="session"'))]
    assert "A replay of Krusgraph's answers" in box and "You type in Claude" not in box     # n165: no Claude session claimed for 1 and 2
    assert '<a href="/check">Check my tables</a>' in box and '<a href="/start">Connect to my Fabric</a>' in box
    assert "<input" not in box and "8 November 2026" in box


def test_the_played_session_has_four_real_turns_and_renders_status_from_tool_status(client, once):
    """n49: the questions a non-technical user would ask, each answered by a real run; the creating turns carry the
    status from tool_status, never a hand-written one, and no turn claims a report."""
    from fabric_backend import tool_status as ts
    box = re.search(r'<figure class="session".*?</figure>', client.get(REPLAY_PAGE).text, re.S).group(0)   # YT1
    html = client.get("/").text
    sent = re.findall(r'<p class="session-sent">(.*?)</p>', box)
    assert sent == ["How are the tables in my lakehouse connected?", "Check the plan against the data.",
                    "Create an ontology from my shop data.", "Build a Power BI model from my lakehouse."]
    tools = re.findall(r'<p class="session-tool">(.*?)</p>', box)
    assert tools == ["plan_backend", "validate_plan", "create_ontology", "create_semantic_model"]
    assert "7 entity types (5 with a key) and 7 relationship types, 0 skipped" in box and "shop_ontology" in box
    assert "shop_model_live" in box and "6 active relationships and 1 inactive" in box and "4 measures" in box
    # n149: the creating tools' status is said once, by the tools list, from tool_status
    docs = docs_all(once)                                   # n183: said in the docs' test status, not on the home page
    assert ts.short("create_ontology") in docs and ts.short("create_semantic_model") in docs
    assert "report" not in box.lower() and "visual" not in box.lower()
    cap = re.search(r"<figcaption.*?</figcaption>", box, re.S).group(0)
    # n165: questions 1 and 2 are the engine's answers on the synthetic shop data, run on 8 November 2026
    assert "Questions 1 and 2: plan_backend and validate_plan, read only (8 November 2026)" in cap      # HC1: shorter
    assert "ontology (28 October 2026)" in cap and "semantic model (29 October 2026)" in cap


def test_one_name_for_each_way_in_across_the_site(client):
    """n52: the start page had six ways in under four names. Buttons, the menu and the footer now use one name per
    target on every page: /check "Check your files" (the hero adds "– no account"), /support "Get help", /partners "Try a
    pilot", /demo "Try the guided demo", /explore "Explore the demo graph". n73: "Connect" everywhere (the footer, the
    session links, the closing card, /check's answer), pointing at the n68 chooser (#connect on the start page); /start is
    "the set-up guide" or, from /check's build step, "Create it in your own Fabric" (named in browser_build.py's drafts)."""
    # n149: "Check my tables" (/check) and "Connect to my Fabric" (/start) on every button, the menu and the footer;
    # the consent pages keep "The set-up guide" for /start#step-1
    names = {"/check": {"Check my tables"}, "/start": {"Connect to my Fabric"}, "/start#step-3": {"Connect to my Fabric"},
             "/start#step-1": {"The set-up guide"},
             "/support": {"Get help"}, "/partners": {"Try a pilot"}, "/demo": {"Try the guided demo"},
             "/explore": {"Explore the demo graph"}}
    for path in ("/", "/demo", "/check", "/start", "/use-cases", "/support", "/partners", "/explore", "/blog", "/it"):
        html = client.get(path).text
        links = re.findall(r'<a class="btn [^"]*" href="([^"]+)">([^<]+)</a>', html)
        for nav in re.findall(r'<nav[^>]*>(.*?)</nav>', html, re.S):
            links += re.findall(r'<a href="([^"]+)"[^>]*>([^<]+)</a>', nav)
        for href, text in links:
            if href in names:
                assert text.strip().rstrip(" →") in names[href], (path, href, text)
            assert href not in ("#connect", "/#connect"), (path, href, text)
    for gone in ("Discuss your schema", "Get help with a question", "Explore the demo<", "Try it with your own files"):
        assert gone not in client.get("/").text, gone
    for path in PUBLIC_PAGES + ["/consent/done", "/consent/done?admin_consent=True", "/llms.txt", "/docs.md", "/start.md", "/lovable.md"]:
        assert "Connect to Claude" not in client.get(path).text, path


# ------------------------------------------------------------------ n53: who stands behind it, /it and the FAQ --------
# The maintainer's facts of 29 October 2026, in his words only: the partner programme by its full name, "based in", and
# what is checkable. No "Microsoft partner", "certified", "endorsed" or "offices" anywhere else on the site.
ROOT = Path(__file__).resolve().parents[1]
BEHIND_TEXT = "Member of the Microsoft AI Cloud Partner Program"
# DOC-BPS (3 December 2026): the one sentence that may say "endorsed", as a denial, on "Business Process Solutions and
# Krusgraph" (the founder asked for this disclosure on that page)
NOT_ENDORSED = "is independent and not affiliated with, endorsed by or sponsored by microsoft or sap."


@pytest.mark.parametrize("path", CLAIM_PAGES + ["/it"])
def test_who_stands_behind_it_uses_only_the_agreed_words(client, path):
    low = client.get(path).text.lower()
    assert "microsoft partner" not in low.replace(BEHIND_TEXT.lower(), ""), path
    low = re.sub(r"\s+", " ", low).replace(NOT_ENDORSED, "")
    # the independence line ("not affiliated with, endorsed by or sponsored by ...") denies an endorsement
    low = low.replace("not affiliated with, endorsed by or sponsored by", "")
    for word in ("certified", "endorsed", "offices", "solutions partner"):
        assert word not in low, (path, word)
    assert "microsoft-logo" not in low and "partner-badge" not in low


def test_the_facts_are_in_the_footer_on_the_home_page_and_on_it(client):
    from fabric_backend.pages import BEHIND, BUILT
    assert BEHIND == (BEHIND_TEXT, "Based in Uppsala, Sweden, and Bern, Switzerland")
    assert BUILT == ("Built for Microsoft Fabric", "Sign in with Microsoft Entra ID", "Hosted in Azure, Sweden Central")
    home, it = client.get("/").text, client.get("/it").text
    footer = home[home.index('<footer'):]
    assert " · ".join(BEHIND) in footer and " · ".join(BUILT) in footer and 'href="/it"' in footer
    developer = home[home.index('id="developer"'):home.index('id="faq"')]
    assert "Kruse Consulting AB · " + " · ".join(BEHIND) in developer
    for fact in BEHIND + BUILT:
        assert f"<li>{fact}</li>" in it, fact


def test_it_page_lists_the_app_permissions_the_deploy_check_requires(client):
    import importlib
    deploy = importlib.import_module("deploy.azure_containerapp")
    it = client.get("/it").text
    listed = set(re.findall(r"<tr><td><code>([\w.]+)</code>", it))
    # W7: plus Dataset.Read.All (Power BI Service, since 24 November 2026), on the app but not demanded by the deploy check
    assert listed == set().union(*deploy.REQUIRED_SCOPES.values()) | {"Dataset.Read.All"}, listed
    for part in ("delegated", "Sweden Central", "are not uploaded", "Enterprise applications", "MIT licence", "docs/SCOPES.md", "@media print"):
        assert part in it or part in (ROOT / "fabric_backend/static/site.css").read_text(), part
    assert 'href="/privacy"' in it and 'href="/check"' in it


@pytest.mark.parametrize("retention", ["", "30"])
def test_it_page_says_how_long_logs_are_kept_as_the_privacy_page_does(client, monkeypatch, retention):
    monkeypatch.setenv("KRUSGRAPH_LOG_RETENTION_DAYS", retention)
    it = client.get("/it").text
    assert ("deleted after 30 days" in it) is bool(retention)
    assert ("nothing persists beyond the live console stream" in it) is not bool(retention)


def test_it_is_linked_from_home_privacy_start_footer_sitemap_and_llms(client):
    assert 'href="/it"' in client.get("/").text.split("<footer")[0]
    assert 'href="/it"' in client.get("/privacy").text.split("<footer")[0]
    assert 'href="/it"' in client.get("/start").text.split("<footer")[0]
    assert "/it</loc>" in client.get("/sitemap.xml").text
    assert "/it)" in client.get("/llms.txt").text


def test_the_faq_answers_only_what_the_repository_supports(client):
    home = client.get("/").text
    faq = home[home.index('id="faq"'):]
    faq = faq[:faq.index("</section>")]
    asked = re.findall(r"<summary>(.*?)</summary>", faq)
    assert asked == ["Do you touch my data?", "What does Krusgraph create in my Fabric, and when?", "What does my IT department need to approve?",
                     "Can I try it without Fabric?", "How is this different from asking a chat assistant directly?"], asked
    assert "dry_run=false" in faq and 'href="/it"' in faq and 'href="/check"' in faq
    for word in ("price", "pricing", "cost", "terms", "response time", "sla", "chatgpt", "copilot", "hallucinat"):
        assert word not in faq.lower(), word


# ------------------------------------------------------------------ round n55: one demo, on /check ----

def test_the_old_demo_addresses_redirect_to_check(client):
    """/demo and /explore keep answering so docs, old sitemap entries and shared links land: the guided demo and the
    example's map on /check. The start page's "Try the guided demo" opens /check with the example running."""
    for old, new in (("/demo", "/check?example=sample&guide=1"), ("/explore", "/check?example=sample#check-map")):
        r = client.get(old, follow_redirects=False)
        assert r.status_code == 301 and r.headers["location"] == new, old
        assert client.get(old).status_code == 200
    assert client.get("/demo/plan.json").status_code == 200                                 # the data stays
    home = client.get("/").text
    hero = re.search(r'<section class="hero">.*?</section>', home, re.S).group(0)
    assert 'href="/check?example=sample&amp;guide=1"' not in hero                      # n149: one demo button, after the example
    buttons = re.findall(r'<a class="btn [^"]*" href="/check\?example=sample&amp;guide=1">Try the guided demo</a>', home)
    assert buttons == [] and 'id="demo"' not in home                     # HOME2: the demo's card left the home page; the footer links it
    js = client.get("/static/check.js").text
    assert 'guided = query.get("guide") === "1"' in js and '["sample", "sap", "crm", "billing", "mill", "sap_sd", "sap_mm"].includes(query.get("example"))' in js   # n192: mill, n202: SAP-shaped
    for step in ("How the tables connect", "Here the total doubles", "A suggestion to decide on", "On to Power BI or an app"):
        assert step in js, step
    check = client.get("/check").text
    assert 'id="check-guide"' in check and 'class="check-guide-figure" aria-hidden="true"' in check
    assert "/demo\"" not in check and 'href="/explore' not in home


# ------------------------------------------------------------------ n58: /pricing, where the data goes, preview terms ---
# n66: the review of 30 October 2026: no "stays in your tenant" (names, counts and requested sample rows reach the AI client)
DATA_STAYS = ("Krusgraph stores no table contents. Names, counts and the sample rows you ask for pass through the service in memory "
              "and reach your AI client; the hosted service runs in the EU, and you can run it in your own Azure, so that nothing "
              "passes through Kruse Consulting. Either way, your AI client and its AI provider receive the tools’ answers.")


def test_pricing_shows_the_marketplace_plans_and_no_prices(client, monkeypatch):
    """PT1: Check, Team and Business in three columns and a one-month free trial in Microsoft Marketplace. The founder,
    8 December 2026: "Vi har inga priser på hemsidan, utan länka till marketplace." So no amount, no currency table
    and no list-price note; the page says Marketplace shows the prices and links the listing even without
    KRUSGRAPH_MARKETPLACE_OFFER_URL (offering.MARKETPLACE_LISTING_URL)."""
    from fabric_backend.offering import MARKETPLACE_LISTING_URL
    monkeypatch.delenv("KRUSGRAPH_MARKETPLACE_OFFER_URL", raising=False)
    html = client.get("/pricing").text
    for h in ('id="plan-check">Check', 'id="plan-team">Team', 'id="plan-business">Business', 'id="plan-pilot">Pilot'):
        assert h in html
    assert "Krusgraph in Claude (MCP) and in Microsoft Fabric: reading, checks, drafts and dry runs without a plan" in html
    for line in ("1 to 5 users, one organisation. One-month free trial.", "6 to 25 users, one organisation. One-month free trial.",
                 "Prices and plans are shown in Microsoft Marketplace."):
        assert line in html, line
    assert "Every plan starts with a one-month free trial in Microsoft Marketplace" in html
    assert "More than 25 users: <a href=\"mailto:" in html and "for%20more%20than%2025%20users\">contact us</a>" in html
    for gone in ("USD", "EUR 590", "SEK 6,300", "6,300", "7,600", "12,900", "15,500", "690", "830", "1,390", "1,670", "590",
                 "1,190", "1,430", "a month.", "List prices", "price-notes", "1-year term", "1-month term"):
        assert gone not in html, gone
    assert "Planned: a 30-day trial" not in html and "No prices yet" not in html and "Azure Marketplace: planned." not in html
    assert "https://learn.microsoft.com/en-us/legal/marketplace/standard-contract" in html and 'href="/terms#marketplace"' in html
    assert "SOC 2" in html and 'href="/terms"' in html and 'href="/partners"' in html and html.count("Contact us</p>") == 2
    low = html.lower()
    for word in ("discount", "40%", "40 %", "measure killer", "3 months free", "three months free", "launch offer", "certified", "endorsed"):
        assert word not in low, word
    assert MARKETPLACE_LISTING_URL == "https://marketplace.microsoft.com/en-us/product/kruseconsultingab1793351674921.krusgraph"
    assert f'<a class="btn primary" href="{MARKETPLACE_LISTING_URL}" rel="noopener">See Krusgraph in Microsoft Marketplace</a>' in html
    assert html.count(f'href="{MARKETPLACE_LISTING_URL}"') == 2


def test_pricing_links_the_offer_from_the_setting(monkeypatch):
    from fabric_backend.offering import MARKETPLACE_LISTING_URL
    offer = "https://marketplace.microsoft.com/en-us/product/saas/krusconsultingab.krusgraph-example"
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    monkeypatch.setenv("KRUSGRAPH_MARKETPLACE_OFFER_URL", offer)
    from fabric_backend import pages
    html = pages.render("/pricing")
    assert f'<a class="btn primary" href="{offer}" rel="noopener">See Krusgraph in Microsoft Marketplace</a>' in html
    assert html.count(f'href="{offer}"') == 2 and MARKETPLACE_LISTING_URL not in html
    monkeypatch.setenv("KRUSGRAPH_MARKETPLACE_OFFER_URL", "javascript:alert(1)")
    html = pages.render("/pricing")
    assert "javascript:" not in html
    assert f'<a class="btn primary" href="{MARKETPLACE_LISTING_URL}" rel="noopener">See Krusgraph in Microsoft Marketplace</a>' in html


# PT1 (the founder, 8 December 2026): no prices on the website. An amount with a currency, either way round.
_PRICE = re.compile(r"\b\d{1,3}(?:[ ,.\u00a0\u202f]\d{3})+(?:[.,]\d+)?\s?(?:SEK|kr|USD|EUR|CHF|DKK|€|\$)"
                    r"|(?:\b(?:SEK|USD|EUR|CHF|DKK)|€|\$)\s?\d[\d ,.]*\d?"
                    r"|\b\d+(?:[.,]\d+)?\s?(?:SEK|kr|USD|EUR|CHF|DKK|€)(?![A-Za-z])", re.I)


def _price_hits(text: str) -> list[str]:
    text = re.sub(r"<(script|style)\b.*?</\1>", " ", text, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text).replace("&nbsp;", " ")
    return [m.group(0) for m in _PRICE.finditer(text)]


def test_no_prices_on_the_public_pages(client, monkeypatch):
    """No amount with a currency on any page in the sitemap (the locale pages and the docs included), on llms.txt and
    llms-full.txt; /pricing links Microsoft Marketplace instead, so prices cannot come back by accident."""
    from fabric_backend import pages
    monkeypatch.delenv("KRUSGRAPH_MARKETPLACE_OFFER_URL", raising=False)
    locs = [re.sub(r"^https?://[^/]+", "", u) for u in re.findall(r"<loc>([^<]+)</loc>", client.get("/sitemap.xml").text)]
    paths = sorted(set(locs) | {p for p in pages.PAGES if not p.startswith("/demo")} | {"/llms.txt", "/llms-full.txt"})
    assert len(paths) > 50 and "/pricing" in paths and "/sv" in paths
    found = {}
    for path in paths:
        r = client.get(path)
        if r.status_code == 200 and (hits := _price_hits(r.text)):
            found[path] = hits[:5]
    assert not found, found


@pytest.mark.parametrize("env_offer", [None, "https://marketplace.microsoft.com/en-us/product/saas/krusconsultingab.krusgraph-example"])
def test_pricing_and_llms_show_no_prices_with_or_without_the_offer_setting(client, monkeypatch, env_offer):
    from fabric_backend.offering import MARKETPLACE_LISTING_URL
    if env_offer:
        monkeypatch.setenv("KRUSGRAPH_MARKETPLACE_OFFER_URL", env_offer)
    else:
        monkeypatch.delenv("KRUSGRAPH_MARKETPLACE_OFFER_URL", raising=False)
    for path in ("/pricing", "/it", "/terms", "/llms.txt", "/llms-full.txt"):
        assert not _price_hits(client.get(path).text), path
    pricing = client.get("/pricing").text
    assert "Prices and plans are shown in Microsoft Marketplace." in pricing
    assert f'href="{env_offer or MARKETPLACE_LISTING_URL}" rel="noopener">See Krusgraph in Microsoft Marketplace</a>' in pricing
    assert "Prices and plans are shown in Microsoft Marketplace" in client.get("/llms.txt").text


def test_the_price_pattern_catches_the_old_list_prices():
    for s in ("USD 690 a month", "SEK 6,300 a month", "6 300 kr", "EUR 1,190", "$690", "€590", "12,900 SEK", "690 USD"):
        assert _PRICE.search(s), s
    for s in ("Team and Business", "one-month free trial", "1 to 5 users", "6 to 25 users", "a 30-minute scoping call"):
        assert not _PRICE.search(s), s


@pytest.mark.parametrize("path", ["/docs", "/pricing", "/it"])        # n196: the home page's data line moved to /docs
def test_the_data_line_is_said_the_same_way(client, path):
    assert DATA_STAYS in client.get(path).text


def test_pricing_and_terms_are_linked_and_listed(client):
    html = client.get("/").text
    assert 'href="/pricing">Pricing</a>' in html and 'href="/terms">Terms</a>' in html
    sitemap, llms = client.get("/sitemap.xml").text, client.get("/llms.txt").text
    assert "/pricing</loc>" in sitemap and "/terms</loc>" in sitemap and "/pricing)" in llms and "/terms)" in llms


def test_it_says_where_the_data_goes_and_who_publishes_the_app(client):
    html = client.get("/it").text
    assert html.index('id="data-goes"') < html.index('id="who"')
    assert "deploy/krusgraph.sh" in html and "Krusgraph does not host your data or apps" in html
    assert "Verified publisher: Kruse Consulting AB (Microsoft Entra publisher verification)" in html
    assert "nothing about its security" in html and "admin consent" in html
    assert "7183870" not in html and 'id="unavailable">If the founder is unavailable' in html and 'href="/docs#test-status"' in html
    assert 'href="/terms"' in html


def test_terms_are_marked_as_a_preview_and_invent_nothing(client):
    from fabric_backend.pages import TERMS_UPDATED
    html = client.get("/terms").text
    assert f"Terms, last updated {TERMS_UPDATED}" in html and "dry_run=false" in html
    assert 'href="/privacy"' in html and 'href="/it"' in html and "MIT licence" in html
    for word in ("liability", "governing law", "jurisdiction", "notice period", "SLA", "uptime", "warranty"):
        assert word.lower() not in html.lower(), word


def test_the_pilot_page_shows_the_example_and_the_scope(client):
    """n75: a first assessment (one question, one data area, a reference; one of five answers) apart from the pilot
    (one number the team cannot agree on; the deliveries, the acceptance criteria, the customer's part, the price
    sentence without an amount), and an illustrative delivery on synthetic data whose figures are the engine's own run
    of seed.AMOUNT_DEMO (amounts.demo), not typed into the page."""
    from fabric_backend.amounts import demo
    from fabric_backend.demo_app import _amount
    html = client.get("/partners").text
    for text in ("Why does the order value differ between two reports?", "The order amount is repeated when orders are joined to order lines.",
                 "Returns and cancellations", "What is not included", "a clear end either way", 'href="/pricing"',
                 'id="first-assessment">First assessment', "one question, one data area and what you compare the number with",
                 "<strong>ready to start</strong>", "<strong>a business question must be decided</strong>", "<strong>material missing</strong>",
                 "<strong>access missing</strong>", "<strong>not supported</strong>",
                 'id="pilot"', "bring one number your team cannot agree on", "the explanation of the number", "a reviewed model",
                 "the hand-over", "Accepted when", "the number is explained with evidence", "every relationship in the plan has a rule or a decision behind it",
                 "the model opens in Power BI Desktop and refreshes in Fabric", "One data owner with read access",
                 "<strong>Price:</strong> Quoted after a 30-minute scoping call; invoiced.",
                 'id="example">Illustrative delivery on synthetic data', "Not a customer case"):
        assert text in html, text
    d = demo()
    assert (f"summed over the joined lines the example order comes out at {_amount(d['before'])}; summed once on the order, "
            f"{_amount(d['after'])}, which is what its lines add up to.") in html
    assert f"({d['finding']['rows_per_header']['max_lines']} lines on one order)" in html
    assert "Bring one schema and one question." not in html and "Discuss your schema" not in html
    assert not re.search(r"(€|\$|\bSEK\s*\d|\d\s*(SEK|EUR|kr)\b|per month|/month|per day|per hour)", html, re.I)   # no amounts
    pricing = client.get("/pricing").text
    assert "Quoted after a 30-minute scoping call; invoiced." in pricing and 'href="/partners#first-assessment"' in pricing


def test_the_home_page_offers_two_paths_after_the_demo(client):
    """n75: after the demo card, "Try it yourself" (/check and the Connect chooser) and "Get help with one number"
    (/partners), one sentence each, with the site's one name per target. n206: "Try it yourself" links the two in its
    sentence; the button pair stays in the hero and the final call to action."""
    html = client.get("/").text
    assert 'id="demo"' not in html and html.index('id="offering"') < html.index('id="paths"') < html.index('id="how"')   # HOME2
    paths = html[html.index('id="paths"'):html.index("</section>", html.index('id="paths"'))]
    assert "<h3>Try it yourself</h3>" in paths and "<h3>Help with one number</h3>" in paths
    assert '<a href="/check">the check page</a>' in paths and '<a href="/start">connect Krusgraph to your AI client</a>' in paths and 'href="/partners">Try a pilot</a>' in paths
    assert "Check my tables" not in paths and "Connect to my Fabric" not in paths
    for card in re.findall(r'<div class="card soft">(.*?)</div>', paths, re.S):
        sentences = [x for x in re.split(r"(?<=[.!?])\s+", re.sub(r"<[^>]+>", "", re.search(r'<p class="muted">(.*?)</p>', card).group(1))) if x]
        assert len(sentences) == 1, sentences
    for word in ("guarantee", "always", "any schema", "minutes"):
        assert word not in paths.lower(), word


def test_the_docs_say_how_much_the_hosted_tools_count_from_the_code(client, once):
    """n75: the coverage sentences on /docs carry plan_backend's R5 sample and query budget and validate_plan's
    default max_items as server.py has them, never a typed number."""
    import inspect
    from fabric_backend import server
    docs = docs_all(once)
    default = inspect.signature(server.validate_plan).parameters["max_items"].default
    assert f"its rule R5 reads the first {server.R5_SAMPLE} distinct values of a code or role column" in docs
    assert f"with at most {server.R5_MAX_QUERIES} counting queries per call" in docs
    assert f"(the first {server.R5_SAMPLE} distinct values per candidate, at most {server.R5_MAX_QUERIES} counting queries;" in docs
    assert docs.count(f"(default {default})") == 1 and f"(default {default}; the summary says when fewer than the plan has were checked)" in docs
    assert "counted_in_rows" in docs and "over the whole table" in docs
    # without the server module loaded (the local demo, a page rendered on its own) the values come from server.py's source
    out = subprocess.run([sys.executable, "-c", "import sys; from fabric_backend import pages; assert 'fabric_backend.server' not in sys.modules; "
                          "print(pages._counting_limits())"], capture_output=True, text=True, cwd=ROOT, env={**os.environ, "ENTRA_CLIENT_ID": "", "ENTRA_CLIENT_SECRET": ""})
    assert out.returncode == 0, out.stderr[-500:]
    assert out.stdout.strip() == str({"R5_SAMPLE": str(server.R5_SAMPLE), "R5_MAX_QUERIES": str(server.R5_MAX_QUERIES), "VALIDATE_MAX_ITEMS": str(default)})


def test_check_leads_to_the_pilot_once(client):
    html = client.get("/check").text
    assert html.count('id="check-pilot"') == 1 and "Have a similar question in your own data?" in html


@pytest.mark.parametrize("path", CLAIM_PAGES + ["/terms", "/pricing"])
def test_no_page_promises_what_is_not_true(client, path):
    """n58: no "always free"; the hosted service with Claude is not "in your environment" or kept "in Europe" end to end."""
    low = re.sub(r"\s+", " ", client.get(path).text.lower())
    for phrase in ("always free", "runs in your environment", "never leaves europe"):
        assert phrase not in low, (path, phrase)


# ------------------------------------------------------------------ n66: the trust texts agree with the code ---------
def test_the_dry_run_claim_matches_the_tool_signatures(client):
    """The review of 30 October 2026: /terms, /, /it and /docs say what the creating tools do before dry_run=false.
    Since round n111 every creating tool has a dry run, create_backend included, so tool_status.NO_DRY_RUN is empty
    and the pages say every creating tool; the signatures in server.py decide what they must say."""
    import inspect
    from fabric_backend import server, tool_status as ts
    creating = [t for t in ts.STATUS if ts.STATUS[t].kind == ts.CREATES]
    params = {t: inspect.signature(getattr(server, t)).parameters for t in creating}
    assert {t for t in creating if "dry_run" not in params[t]} == set(ts.NO_DRY_RUN) == set()
    assert all(params[t]["dry_run"].default is True for t in creating)
    for path, text in (("/terms", "every creating tool answers with what it would create until it is called with "
                                  "<code>dry_run=false</code>, and <code>create_backend</code> creates or updates only"),
                       ("/", "<code>create_backend</code> creates or updates only the GraphQL API you name."),
                       ("/it", "Every creating tool answers with what it would create until it is called with "
                               "<code>dry_run=false</code>; it then creates or updates only the item named in the call"),
                       ("/docs", "Every creating tool answers with what it would create until you pass <code>dry_run=false</code>")):
        page = client.get(path).text
        assert text in page, path
        assert "no dry run" not in page and "except <code>create_backend</code>" not in page, path


@pytest.mark.parametrize("registration", ["", "1"])
def test_it_and_docs_say_where_tokens_are_kept_as_exactly_as_privacy(client, monkeypatch, registration, once):
    """Claude's tokens stay in memory; sign-ins from other MCP clients (client registration on) keep encrypted records
    for the times /privacy gives, and /it and /docs say so in the same words and link there."""
    monkeypatch.setenv("KRUSGRAPH_CLIENT_REGISTRATION", registration)
    it, docs, privacy = client.get("/it").text, docs_all(once), client.get("/privacy").text
    assert ("Access tokens, and the Fabric and SQL tokens exchanged on the person’s behalf (OAuth 2.0 on-behalf-of), are "
            "held in memory only, never written to disk or logs.") in it
    assert "Your access tokens, and the Fabric and SQL tokens exchanged on your behalf, are held in memory only," in docs
    # TXT1: Claude's connector dialog signs in at /mcp/connect, so no page says that Claude's sign-in keeps nothing
    for page in (it, docs):
        assert "From Claude, tokens are exchanged" not in page and "From Claude, your tokens" not in page
    for text in (" kept encrypted in ", "at most 60 seconds", "at most 90 days", "never given to the client",
                 'href="/privacy#sign-in-from-mcp-clients-other-than-claude"'):
        assert (text in it) == bool(registration) and (text in docs) == bool(registration), (text, registration)
    if registration:
        assert 'id="sign-in-from-mcp-clients-other-than-claude"' in privacy and "at most 90 days" in privacy
        assert "an Azure Table Storage table of ours" in it and "an Azure Table Storage table of ours" in docs and "an Azure Table Storage table of ours" in privacy
    else:
        assert "There is no database and no file storage." in docs
    for page in (it, docs):
        assert "held in memory only; there is no database" not in page and "Tokens</strong> are exchanged" not in page


# ------------------------------------------------------------------ n68: the admin consent's return page ---------------
def test_the_admin_consent_link_returns_to_consent_done_which_reads_both_answers(client):
    """n68: the consent link on /start names /consent/done as its redirect_uri (the OAuth callback answered "This sign-in
    cannot continue"). The page reads Microsoft's own query string: granted, or the error code with the next step (/it);
    opened directly it says so. Not indexed, not cached, nothing echoed unescaped."""
    start = client.get("/start").text
    assert ("adminconsent?client_id=cid-123&amp;redirect_uri=https%3A%2F%2Fkrusgraph.test%2Fconsent%2Fdone\">Grant admin consent in Entra</a>" in start)
    assert 'href="/consent/done">krusgraph.test/consent/done</a>' in start
    ok = client.get("/consent/done?admin_consent=True&tenant=00000000-0000-0000-0000-000000000001")
    assert ok.status_code == 200 and ok.headers["cache-control"] == "no-store" and ok.headers["x-robots-tag"] == "noindex, nofollow"
    assert "<h1>Admin consent granted for your organisation.</h1>" in ok.text and "Nothing more to do: your colleagues can now connect." in ok.text
    assert 'content="noindex,nofollow"' in ok.text and "<code>00000000-0000-0000-0000-000000000001</code>" in ok.text and 'href="/start#step-3"' in ok.text
    bad = client.get("/consent/done?error=access_denied&error_description=AADSTS65004%3A+User+declined+to+consent+%3Cb%3Ex&tenant=not-a-guid")
    assert "<h1>Admin consent was not granted.</h1>" in bad.text and "<code>access_denied</code>" in bad.text
    assert "AADSTS65004: User declined to consent &lt;b&gt;x" in bad.text and "<b>x" not in bad.text and "not-a-guid" not in bad.text
    assert 'href="/it"' in bad.text and 'href="/start#step-1"' in bad.text and 'href="/support"' in bad.text
    xss = client.get("/consent/done?error=%3Cscript%3Ealert(1)%3C/script%3E&admin_consent=%3Cimg%3E")
    assert "<script>alert" not in xss.text and "<img>" not in xss.text and "Admin consent was not granted." in xss.text
    plain = client.get("/consent/done").text
    assert "Nothing to show yet." in plain and 'href="/start#step-1"' in plain
    assert "/consent/done" not in client.get("/sitemap.xml").text and "/consent" not in client.get("/llms.txt").text
    assert "Connected." not in ok.text
    # n80: one next step after the consent: Connect, and the first question to paste, with a button that copies it
    from fabric_backend import pages
    nxt = ok.text.split('id="next"', 1)[1]
    assert nxt.startswith(">Next step: connect, then ask a first question</h2>") and f"<p>{pages.FIRST_QUESTION}</p>" in nxt
    assert '<a class="btn primary" href="/start#step-3">Connect to my Fabric</a>' in nxt and f'data-copy-text="{pages.FIRST_QUESTION}">Copy the question</button>' in nxt


@pytest.mark.parametrize("registration", ["", "1"])
def test_the_connect_chooser_offers_one_click_per_client_only_where_the_address_exists(client, monkeypatch, registration):
    """n68: a Connect button in the hero (n91: the hero's only) opens a chooser with the shortest way
    per client: VS Code's and Cursor's install links (URL-encoded JSON, base64 JSON) and Lovable's address at /mcp/connect
    only when client registration is on; Claude (copy /mcp, open its connectors page) always; /start is the long guide."""
    import base64
    import json
    from urllib.parse import unquote
    monkeypatch.setenv("KRUSGRAPH_CLIENT_REGISTRATION", registration)
    # n149: the chooser moved from the home page's hero to step 3 of /start ("Choose your client"); the hero links /start
    home = client.get("/").text
    assert "data-connect" not in home and "connect-inline" not in home
    hero = home.split('class="ctas hero-ctas" id="connect"', 1)[1].split("</div>", 1)[0]
    assert '<a class="btn primary" href="/check">Check my tables</a>' in hero and "<summary" not in hero and 'href="/start"' not in hero   # HERO1
    assert 'class="hub' not in home                                                     # n206: the hub left the home page
    # CN1: /start's client picker took the chooser's place (tests/test_cn1_start_guide.py); the chooser itself is checked as made
    from fabric_backend import pages
    assert "data-connect" not in client.get("/start").text
    html = pages.connect_menu_html("start")
    assert html.count('<details class="connect connect-start" data-connect id="connect">') == 1 and html.count("data-connect") == 1
    assert '<summary class="btn secondary">Choose your client' in html
    pop = html.split("connect-start", 1)[1].split("</div>\n</details>", 1)[0]          # the panel (it holds a <details> of its own)
    claude_url = "https://krusgraph.test/mcp/connect" if registration else "https://krusgraph.test/mcp"   # n169
    assert f'data-copy-text="{claude_url}"' in pop and 'href="https://claude.ai/customize/connectors" rel="noopener"' in pop
    assert 'href="/start">the set-up guide</a>' not in pop and "Add Krusgraph to" in pop
    # n80: Claude first, open, with one large button, Copy URL beside it and a first question to copy; the admin line
    # last, with a note to copy; no address printed anywhere in the panel, every one inside a copy button or a link
    from fabric_backend import pages
    claude = pop.split('<div class="connect-item connect-claude">', 1)[1].split("</div>", 1)[0]
    assert re.search(r'<a class="btn primary connect-main" href="https://claude.ai/customize/connectors" rel="noopener">Open Claude’s connectors</a>'
                     r'<button type="button" class="btn secondary small" data-copy-text="' + re.escape(claude_url) + r'">Copy URL</button>', claude)
    assert f'data-copy-text="{pages.FIRST_QUESTION}">Copy a first question</button>' in claude and "it only reads" in claude
    shown = re.sub(r"<[^>]+>", " ", re.sub(r'(data-copy-text|href)="[^"]*"', "", pop))
    assert "krusgraph.test" not in shown and "<code>" not in pop and "https://" not in shown, shown
    foot = pop.split('<p class="tiny connect-foot">', 1)[1]
    assert foot.startswith("Your admin approves Krusgraph once; every call runs with your own Fabric permissions.")
    note = _html.unescape(re.search(r'data-copy-text="([^"]+)">Copy a note to your admin</button>', foot).group(1))
    assert note == pages.admin_note() and "<details" not in foot
    assert pop.index("connect-claude") < pop.index("connect-foot")
    if not registration:
        assert "mcp/connect" not in html and "VS Code" not in pop and "Cursor" not in pop and "Lovable" not in pop
        return
    vs = re.search(r'href="(vscode:mcp/install\?[^"]+)"', pop).group(1)
    assert json.loads(unquote(vs.split("?", 1)[1])) == {"name": "Krusgraph", "type": "http", "url": "https://krusgraph.test/mcp/connect"}
    assert re.search(r'href="vscode-insiders:mcp/install\?[^"]+">Insiders</a>', pop)
    cur = re.search(r'href="(cursor://anysphere\.cursor-deeplink/mcp/install\?name=Krusgraph&amp;config=[^"]+)"', pop).group(1)
    assert json.loads(base64.b64decode(cur.split("config=", 1)[1])) == {"url": "https://krusgraph.test/mcp/connect"}
    assert 'data-copy-text="https://krusgraph.test/mcp/connect"' in pop and "Connectors → Custom MCP" in pop and "Add &amp; authorize" in pop
    # n80: the order: Claude, Lovable, then "Other clients" closed (VS Code, Cursor last), then the admin line
    order = [pop.index(x) for x in ("connect-claude", "<strong>Lovable</strong>", '<details class="connect-other"><summary>Other clients',
                                    "<strong>VS Code</strong>", "<strong>Cursor</strong>", "connect-foot")]
    assert order == sorted(order), order
    assert '<details class="connect-other" open' not in pop
    start = client.get("/start").text
    assert ("One address for every client: Claude and the clients that register themselves (VS Code, Cursor, Lovable and other "
            "MCP clients) all use <code>https://krusgraph.test/mcp/connect</code>") in start                     # n169
    assert "added earlier with <code>https://krusgraph.test/mcp</code> keep working" in start
    assert 'href="/#connect"' not in start and "Claude Code, Lovable and Glama included" in start     # CN1


def test_the_first_question_only_reads_and_needs_no_workspace_name():
    """n80: the question the Connect menu and /consent/done offer leads the client to list_workspaces (no arguments; the
    server's instructions start there), list_sources, plan_backend and validate_plan, and every one of them only reads:
    read-only in its MCP annotations and READS in tool_status."""
    import inspect
    from fabric_backend import pages, tool_status as ts
    tools = {t.name: t for t in server.mcp._tool_manager.list_tools()} if hasattr(server.mcp, "_tool_manager") else None
    for name in pages.FIRST_QUESTION_TOOLS:
        assert ts.STATUS[name].kind == ts.READS and ts.STATUS[name].changes.startswith("nothing"), name
        if tools is not None:
            assert tools[name].annotations.read_only_hint is True, name
    params = [p for p in inspect.signature(server.list_workspaces).parameters if p != "ctx"]
    assert params == [] and "Takes no arguments" in server.list_workspaces.__doc__
    assert "The usual order of the tools: list_workspaces" in server.mcp.instructions
    q = pages.FIRST_QUESTION
    assert "workspaces" in q and "lakehouse I choose" in q and "check the links against the rows" in q
    assert not any(w in q.lower() for w in ("create", "build", "deploy", "write"))


def test_n147_live_example_link_on_lovable_and_docs():
    from fabric_backend import pages
    for html in (pages.lovable_html(), pages.docs_page_html("/docs/build-from-a-plan/use-with-lovable")):
        assert '<a ' in html and 'href="https://demo.krusgraph.com" target="_blank" rel="noopener"' in html
    lov = pages.lovable_html()
    assert "See a live example" in lov and "See the live example →" in lov and 'class="btn primary"' in lov
    assert "Click Demo in the app for a guided tour" in lov and "synthetic" in lov and "<iframe" not in lov


def test_n148_header_sticky_on_mobile_and_anchors_clear_it():
    import re
    from pathlib import Path
    css = (Path(__file__).parent.parent / "fabric_backend" / "static" / "site.css").read_text()
    block = css[css.index("/* n148"):]
    assert re.search(r"\.site-header\{position:sticky;top:0;background:var\(--bg\)", block)
    assert "scroll-margin-top:80px" in block and "h2[id]" in block
    js = (Path(__file__).parent.parent / "fabric_backend" / "static" / "site.js").read_text()
    assert "nav.addEventListener('click'" in js and "e.key === 'Escape' && nav.classList.contains('open')" in js


def test_footer_links_to_instagram_tiktok_and_linkedin(client):
    """Every page's footer links to Krusgraph's own Instagram, TikTok and LinkedIn, as icons with a visible name."""
    for path in ("/", "/check", "/docs", "/pricing"):
        footer = client.get(path).text.split('<footer class="site-footer">')[1]
        social = re.search(r'<p class="footer-social">(.*?)</p>', footer, re.S).group(1)
        assert 'href="https://www.instagram.com/krusgraph.mcp/"' in social
        assert 'href="https://www.tiktok.com/@krusgraph"' in social
        assert 'href="https://www.linkedin.com/company/145413401/"' in social
        assert social.count('rel="noopener"') == 3 and social.count("<svg") == 3
        assert "<span>Instagram</span>" in social and "<span>TikTok</span>" in social and "<span>LinkedIn</span>" in social
