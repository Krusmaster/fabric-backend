"""DS1 (27 November 2026): the docs menu in six groups (Why, Get started, How it works, Check, Build, Run and reference),
and /docs/why, the manifesto, laid out in sections with the same words. Every docs address and /docs#anchor that existed
before DS1 still answers: a page that kept its address answers 200, a page that moved answers 301 to its new address."""
import html as _html
import re

import pytest
from starlette.testclient import TestClient

from fabric_backend import pages, server

# every docs address before DS1 (main at 95eee63), with its page title then
OLD = {
    "/docs": "Overview",
    "/docs/why": "Why Krusgraph",
    "/docs/why-krusgraph": "Why choose Krusgraph",
    "/docs/get-started": "Get started",
    "/docs/get-started/connect": "Connect",
    "/docs/get-started/what-you-can-ask": "What you can ask",
    "/docs/get-started/first-time-errors": "First-time errors",
    "/docs/concepts": None,                                   # the group page: "Concepts" then, "How it works" now
    "/docs/concepts/how-it-works": "How it works",
    "/docs/concepts/ontologies": "Ontologies",
    "/docs/concepts/data-products": "Data products",
    "/docs/concepts/how-they-connect": "How they connect",
    "/docs/concepts/where-it-runs": "Where it runs",
    "/docs/concepts/vision": "Vision",
    "/docs/concepts/where-krusgraph-is-heading": "Where Krusgraph is heading",
    "/docs/explore-and-check": None,                          # "Explore and check" then, "Check" now
    "/docs/explore-and-check/review-check-then-create": "Review, check, then create",
    "/docs/explore-and-check/keep-your-review": "Keep your review",
    "/docs/explore-and-check/fix-data-issues": "Fix data issues",
    "/docs/explore-and-check/how-relationships-are-inferred": "How relationships are inferred",
    "/docs/explore-and-check/sources": "Sources",
    "/docs/explore-and-check/how-krusgraph-uses-graph-theory": "How Krusgraph uses graph theory",
    "/docs/explore-and-check/sap-on-fabric": "SAP on Fabric",
    "/docs/build-from-a-plan": None,                          # "Build from a plan" then, "Build" now
    "/docs/build-from-a-plan/one-plan-five-fabric-pieces": "One plan, five Fabric pieces",
    "/docs/build-from-a-plan/create-a-dbt-flow": "Create a dbt flow",
    "/docs/build-from-a-plan/fabric-iq-the-same-graph-as-an-ontology": "Fabric IQ: the same graph as an ontology",
    "/docs/build-from-a-plan/shared-ontology": "Shared ontology",       # sent to an external reader: must stay
    "/docs/build-from-a-plan/two-steps-stay-manual": "Two steps stay manual",
    "/docs/build-from-a-plan/app-access": "App access",
    "/docs/build-from-a-plan/use-with-lovable": "Use with Lovable",
    "/docs/build-from-a-plan/databricks-draft-only": "Databricks (Draft only)",
    "/docs/krusgraph-for-fabric": "Krusgraph for Fabric",
    "/docs/krusgraph-for-fabric/what-the-krusgraph-model-item-does": "What the Krusgraph item does",
    "/docs/krusgraph-for-fabric/next-steps-with-other-workloads": "Next steps with other workloads",
    "/docs/krusgraph-for-fabric/add-it-to-your-fabric": "Add it to your Fabric",
    "/docs/krusgraph-for-fabric/permissions-in-plain-words": "Permissions in plain words",
    "/docs/krusgraph-for-fabric/network-hosts": "Network hosts",
    "/docs/krusgraph-for-fabric/troubleshooting": "Troubleshooting",
    "/docs/reference": "Tool reference",
    "/docs/reference/test-status": "Test status",
    "/docs/reference/overview-tools-functions-and-clients": "Overview: tools, functions and clients",
    "/docs/reference/tools": "Tools",
    "/docs/reference/for-agents": "For agents",
    "/docs/reference/with-microsoft-s-fabric-mcp-servers": "With Microsoft's Fabric MCP servers",
    "/docs/hosting-and-permissions": "Hosting and permissions",
    "/docs/hosting-and-permissions/what-it-accesses": "What it accesses",
    "/docs/hosting-and-permissions/cold-start-and-min-replicas-if-you-run-it-yourself": "Cold start, and min_replicas if you run it yourself",
    "/docs/hosting-and-permissions/support": "Support",
    "/docs/hosting-and-permissions/architecture": "Architecture",
}
MOVED = {
    "/docs/concepts/how-it-works": "/docs/concepts/the-short-version",       # renamed: the group is "How it works"
    "/docs/concepts/vision": "/docs/why/vision",
    "/docs/concepts/where-krusgraph-is-heading": "/docs/why/vision#where-krusgraph-is-heading",
    "/docs/explore-and-check/how-relationships-are-inferred": "/docs/concepts/how-relationships-are-inferred",
    "/docs/explore-and-check/sources": "/docs/concepts/sources",
    "/docs/explore-and-check/how-krusgraph-uses-graph-theory": "/docs/concepts/how-krusgraph-uses-graph-theory",
    "/docs/explore-and-check/sap-on-fabric": "/docs/concepts/sap-on-fabric",
    "/docs/krusgraph-for-fabric/troubleshooting": "/docs/troubleshooting",
    "/docs/hosting-and-permissions/support": "/docs/support",
    "/docs/hosting-and-permissions/architecture": "/docs/concepts/architecture",       # ARCHUP1
}
RENAMED = {"/docs/concepts/how-it-works": "The short version"}
GROUPS = ["Why", "Get started", "Connect an AI tool", "Tutorials", "How it works", "Check", "Build", "Choose what to build",   # ITEMS1
          "Run and reference"]   # TT1: Tutorials; AGT1: Connect an AI tool


@pytest.fixture(scope="module")
def client():
    mp = pytest.MonkeyPatch()
    mp.setenv("PRODUCT_NAME", "Krusgraph")
    mp.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    with TestClient(server.build_app()) as c:
        yield c
    mp.undo()


def _title(h: str) -> str:
    return _html.unescape(re.search(r"<title>(.*?)</title>", h).group(1))


def _text(h: str) -> str:
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", h))).strip()


@pytest.mark.parametrize("old", list(OLD))
def test_every_old_docs_address_still_answers(client, old):
    r = client.get(old, follow_redirects=False)
    if old in MOVED:
        assert r.status_code == 301, old
        assert r.headers["location"] == MOVED[old]
        to, _, frag = MOVED[old].partition("#")
        page = client.get(to)
        assert page.status_code == 200, to
        if frag:                                              # merged: a part of the page it moved into
            assert re.search(rf'<h2 id="{frag}">{re.escape(OLD[old])}</h2>', page.text), old
        else:
            assert _title(page.text) == f"{RENAMED.get(old, OLD[old])} — Krusgraph docs", old
    else:
        assert r.status_code == 200, old
        if OLD[old] and old != "/docs":
            assert _title(r.text) == f"{OLD[old]} — Krusgraph docs", old


def test_the_shared_ontology_address_sent_out_is_the_page_itself(client):
    r = client.get("/docs/build-from-a-plan/shared-ontology", follow_redirects=False)
    assert r.status_code == 200 and '<h1 id="shared-ontology">Shared ontology</h1>' in r.text


def test_the_redirects_are_the_ones_the_server_answers():
    assert pages.docs_redirects() == MOVED
    now = {x["path"] for x in pages.docs_pages()}
    for old, new in MOVED.items():
        assert old not in now and new.split("#")[0] in now


def test_every_old_anchor_lands_on_a_page_with_that_heading(client):
    where = pages.docs_anchors()
    for old in OLD:
        if old == "/docs":
            continue
        ids = [re.sub(r"[^a-z0-9]+", "-", old.rsplit("/", 1)[1])]
        if OLD[old] is None:                                  # renamed groups: the old heading's id
            ids = [old.rsplit("/", 1)[1]]
        for i in ids:
            if i == "why":                                    # /docs/why had no anchor of its own
                continue
            i = {"why-krusgraph": "why-choose-krusgraph", "reference": "tool-reference"}.get(i, i)
            assert i in where, i
            page = client.get(where[i]).text
            assert f'id="{i}"' in page or i in pages.DOCS_ANCHOR_ALIASES, i
    assert where["how-it-works"] == "/docs/concepts/the-short-version"        # the old page's anchor, not the group page


def test_the_menu_has_six_groups_in_order(client):
    menu = re.search(r'<nav class="docs-menu"[^>]*>(.*?)</nav>', client.get("/docs").text, re.S).group(1)
    tops = re.findall(r'<a class="docs-group" href="[^"]+"[^>]*>([^<]+)</a>|<span class="docs-part-h">([^<]+)</span>', menu)
    labels = [a or b for a, b in tops]
    assert labels[0] == "Overview"
    assert [x for x in labels if x in GROUPS] == GROUPS
    run = menu[menu.index('<li class="docs-part">'):]
    order = [run.index(f'href="{p}"') for p in ("/docs/krusgraph-for-fabric", "/docs/hosting-and-permissions", "/docs/reference",
                                                 "/docs/support", "/docs/troubleshooting")]
    assert order == sorted(order)
    # "Which Krusgraph should I use?" is the first entry of Get started
    gs = menu[menu.index('href="/docs/get-started"'):menu.index('href="/docs/concepts"')]
    assert gs.index('href="/choose"') < gs.index('href="/docs/get-started/connect"')
    # Why: the manifesto, the eight points, Vision
    why = menu[menu.index('href="/docs/why"'):menu.index('href="/docs/get-started"')]
    assert why.index('href="/docs/why-krusgraph"') < why.index('href="/docs/why/vision"')


def test_the_groups_hold_the_pages_asked_for():
    ps = pages.docs_pages()
    by = lambda g: [x["title"] for x in ps if x["group"] == g and x["depth"] == 2]
    assert by("Why") == ["Why choose Krusgraph", "Business value", "Business first", "Vision"]   # DOC-UC, DOC-BF
    gs = by("Get started")                                    # DOC-CJ: after Connect (and Other MCP clients when it shows)
    assert [x for x in gs if x != "Other MCP clients"] == ["Two ways in, one plan", "Connect",   # DX1: Two ways in
                                                           "Read-only address for agents you build yourself",   # MCPRO1
                                                           "Krusgraph in Copilot Studio",           # CS2
                                                           "Copilot Studio, Joule and Krusgraph",
                                                           "Ask from Copilot",                      # OC10
                                                           "What you can ask", "From question to decision",   # DOCS2
                                                           "Work with Krusgraph in Claude",   # SKILLS1
                                                           "First-time errors",
                                                           "Use Krusgraph in your own notebook",    # NBDOC1
                                                           "Videos",
                                                           "Frequently asked questions"]            # FAQ2
    assert by("How it works")[:4] == ["The short version", "Architecture",        # ARCHUP1: moved up, as the owner asked
                                         "How relationships are inferred", "How Krusgraph uses graph theory"]
    assert by("How it works")[4:] == ["The mathematics behind the rules and checks",   # MATH1
                                         "A worked example: from seven tables to a checked plan",   # CASE1
                                         "Ontologies", "Data products",
                                         "Domain-driven design for data", "Data mesh on Microsoft Fabric",   # MESH1
                                         "How they connect", "Where it runs",
                                         "Krusgraph as a tree",                        # SR1
                                         "Sources",
                                         "Tables mirrored from Snowflake or Azure Databricks",   # MIRRORDOC1
                                         "In a move to Microsoft Fabric",              # DX1
                                         "Krusgraph for migration",                    # MIGDOCS1
                                         "From SAP ECC to SAP S/4HANA: what happens to your reports",   # SAPMIG1
                                         "SAP on Fabric",
                                         "SAP business rules: where they live and what Krusgraph checks",   # SR1
                                         "A worked example on SAP tables: from seventeen tables to a checked plan",   # CASE2
                                         "Business Process Solutions and Krusgraph",   # DOC-BPS
                                         "Monitor ERP and Krusgraph",                  # DOC-MON
                                         "Intent-driven design",                       # DOC-ID
                                         "When you do not need Krusgraph"]             # NOTNEED1
    assert by("Check") == ["Review, check, then create", "Preview answers before you build", "Keep your review", "Fix data issues",   # VL3
                            "Find lost leading zeros",                      # COPREAD1
                            "Check SQL from an agent",                     # AG1
                            "Trace a column back to its source",            # COLLIN1
                            "Check the model before you ask Copilot",       # TOPICS1
                            "Match records across systems"]
    assert by("Build") == ["One plan, five Fabric pieces", "Fabric IQ: the same graph as an ontology", "Shared ontology",
                           "Create a dbt flow", "Use with Lovable", "App access",
                           "One source for dashboards, board tools and agents",   # DX1 (9 December 2026)
                           "Ossie and Krusgraph",                         # OSSIE2
                           "Databricks (Draft only)", "Two steps stay manual",
                           "Measure Killer and Krusgraph"]


# ------------------------------------------------------------------------------------------------ /docs/why, laid out

def _article(h: str) -> str:
    return h[h.index('<article class="prose docs">'):h.index("</article>")]


def test_the_manifesto_sections_in_order(client):
    art = _article(client.get("/docs/why").text)
    order = [art.index(f'class="mf-sec {c}"') for c in ("mf-hero", "mf-problem", "mf-do", "mf-quotes", "mf-eng", "mf-close")]
    assert order == sorted(order) and art.index('<h1 id="why-krusgraph">') < order[0] < art.index('class="mf-see"')
    assert '<p class="mf-turn">So we do it the other way around.</p>' in art
    cards = re.findall(r'<li class="mf-card"><span class="mf-num" aria-hidden="true">(\d)</span>'
                       r'<p class="mf-card-h"><strong>(.*?)</strong></p><p>(.*?)</p></li>', art)
    assert [n for n, _h, _t in cards] == ["1", "2", "3", "4", "5"] and '<ol class="mf-cards">' in art
    assert art.count('<p class="mf-quote">We believe ') == 2
    assert 'aria-label="Pages in this part"' not in art                   # no list of the group's pages under "See it"
    pairs = re.findall(r'<strong class="mf-left">(.*?)</strong> <span class="mf-right">(.*?)</span>', art)
    assert [_html.unescape(l) for l, _r in pairs] == ["Counting", "Evidence", '"I don\'t know"', "A dry run",
                                                       "Checking what was built", "Open rules"]
    # the one value without "over" is one whole line in the left side's style, its sentence under it
    assert ('<li><p class="mf-pair mf-whole"><strong class="mf-left">People decide, tools prepare.</strong></p>'
            '<p class="mf-because">The tool does the counting; you make the call.</p></li>') in art
    assert art.count('class="mf-because"') == 7
    assert '<p class="mf-close-big"><strong>Know what&#x27;s true. Build what you need.</strong></p>' in art or \
        "<p class=\"mf-close-big\"><strong>Know what's true. Build what you need.</strong></p>" in art


def test_the_manifesto_keeps_its_words(client):
    """The page says exactly the words of DOCS.md, in the same order: the layout adds none and drops none."""
    md = pages.docs_md()
    md = md[md.index("<!-- figure:why-hero -->"):md.index("<!-- figure:why-signature -->")]
    md = re.sub(r"<!--.*?-->", " ", md).replace("**", "")
    md = re.sub(r"^- ", "", md, flags=re.M)
    art = _article(client.get("/docs/why").text)
    art = art[art.index('<section class="mf-sec mf-hero">'):art.index('<div class="mf-sig">')]
    art = re.sub(r'<span class="mf-num" aria-hidden="true">\d</span>', " ", art)
    art = re.sub(r"<svg\b.*?</svg>", " ", art, flags=re.S)
    assert _text(art) == re.sub(r"\s+", " ", md).strip()
    assert "What we believe about data engineering" in _text(art)


def test_the_manifesto_css_uses_the_tokens_and_both_widths():
    css = (pages.STATIC_DIR / "site.css").read_text()
    block = css[css.index(".mf-sec{"):css.index(".mf-see{")]
    assert "var(--radius)" in block and "var(--card)" in block and "var(--coral" in block and "var(--font-head)" in block
    assert "grid-template-columns:1fr 1fr" in block                     # two columns of cards on a wide screen
    assert not re.search(r"#[0-9a-fA-F]{3,6}\b", block)                 # colours from the theme's tokens only (light and dark)


def test_run_and_reference_looks_like_the_other_groups():
    css = (pages.STATIC_DIR / "site.css").read_text()
    part = re.search(r"\.docs-part-h\{([^}]*)\}", css).group(1)
    group = re.search(r"\.docs-tree a\.docs-group\{([^}]*)\}", css).group(1)
    assert "uppercase" not in part and "font-size" not in part                # the menu's own size, as the groups
    for decl in group.split(";"):                                             # the groups' ink and weight
        assert decl in part, decl


def test_the_signature_after_count_first_with_its_name_and_caption(client):
    art = _article(client.get("/docs/why").text)
    sig = re.search(r'<div class="mf-sig">\s*(<svg\b.*?</svg>)\s*<p class="mf-sig-cap">(.*?)</p>\s*</div>', art, re.S)
    assert sig and sig.group(2) == "Founder, Krusgraph"
    svg = sig.group(1)
    assert 'role="img"' in svg and 'aria-label="Gustav Kruse"' in svg
    assert "<path" in svg and 'fill="currentColor"' in svg and "<text" not in svg and "font-family" not in svg   # paths, not text
    assert art.index('class="mf-sign"') < art.index('class="mf-mark"') < art.index('class="mf-sig"') < art.index('class="mf-see"')
    assert "Alex Brush" in svg and "Open Font License" in svg                                 # DS2: the font and its licence
    assert (pages.HERE / "static" / "fonts" / "OFL-AlexBrush.txt").is_file()
    assert "Copyright 2011 The Alex Brush Project Authors" in (pages.HERE / "static" / "fonts" / "OFL-AlexBrush.txt").read_text()
    assert not (pages.HERE / "static" / "fonts" / "OFL-HerrVonMuellerhoff.txt").exists()
    assert not list((pages.HERE / "static").rglob("*.ttf")) and not list((pages.HERE / "static").rglob("*AlexBrush*.woff*"))
    css = (pages.STATIC_DIR / "site.css").read_text()
    assert ".mf-sig .mf-sig-svg{display:block;width:200px" in css and "{.mf-sig .mf-sig-svg{width:160px}}" in css
    assert "signature-gustav.svg" in (pages.HERE.parent / "THIRD_PARTY_NOTICES.md").read_text()


# DOC-UC and DOC-ID (4 December 2026): the Business value and Intent-driven design pages and their sketches.
@pytest.mark.parametrize("path,figs", [
    ("/docs/why/business-value", ("needs-hourglass", "business-flow", "value-flow", "fabric-items")),
    ("/docs/why/business-first", ("business-first-simple-hood", "business-first-simple-owners", "business-first-simple-trace",
                                  "business-first-hood", "business-first-owners", "business-first-trace")),
    ("/docs/concepts/intent-driven-design", ("intent-flow",)),
    ("/docs/get-started/copilot-studio-joule-and-krusgraph", ("assistant-business-flow",)),
    ("/docs/concepts/business-process-solutions-and-krusgraph", ("bps-business-flow",)),
    ("/docs/build-from-a-plan/measure-killer-and-krusgraph", ("mk-business-flow",)),
])
def test_the_value_and_intent_pages_carry_their_sketches(path, figs, monkeypatch):
    from starlette.testclient import TestClient
    from fabric_backend import server
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    with TestClient(server.build_app()) as c:
        r = c.get(path)
        assert r.status_code == 200 and c.get(path + ".md").status_code == 200
        for f in figs:
            assert f'<figure class="hs-figure" id="{f}">' in r.text, f
            for name in (f"{f}.svg", f"{f}-portrait.svg"):
                svg = c.get(f"/static/{name}")
                assert svg.status_code == 200 and "<script" not in svg.text and "<image" not in svg.text, name
                low = svg.text.lower()
                for phrase in ("partner", "certified", "endorsed", "price", "cost", "proven", "nothing leaves fabric",
                               "never reads rows", "safer", "maker"):
                    assert phrase not in low, (name, phrase)
        if "business-value" in path:
            assert "claims no saving" in r.text
        elif "business-first" in path:
            assert "claims no" in r.text and "What we are working toward" in r.text and "Planned, designed, no date" in r.text
            assert "no single button for it yet" in r.text and "Contributor is needed to build" in r.text
            for k in ("onto", "thinker", "builder"):
                assert f'data-mascot="{k}"' in r.text, k
            assert "/static/mascots.js" in r.text and "data-mascot-toggle" in r.text
        elif "joule" in path:
            svg = c.get("/static/assistant-business-flow.svg").text
            assert "Live in SAP" in svg and "Analysis in OneLake" in svg and "Planned: intent-driven design" in svg
            assert "not Krusgraph" in r.text and "Not built" in r.text
        elif "intent-driven" in path:
            assert 'id="on-the-roadmap"' in r.text and "Joule as the first step: planned." in r.text
            # INTENT2 (26 December 2026): the part on how to work with it in data stays, after the old headings
            md = c.get(path + ".md").text
            for h in ("#### Architecture", "#### Dataflow, with an example", "#### Components", "#### On the roadmap",
                      "#### Considerations", "#### Status", "#### How to work with it in data"):
                assert h in md, h
            assert md.index("#### Status") < md.index("#### How to work with it in data")
            assert 'id="how-to-work-with-it-in-data"' in r.text
            part = md[md.index("#### How to work with it in data"):]
            for phrase in ("**The working loop**", "**Who does what**", "**Built and planned**", "**Common mistakes**",
                           "Business owner", "Analyst", "Data engineer", "Platform admin",
                           "Revenue per customer and month", "quantity × list price", "**Order amount**",
                           "does not create a measure named\nRevenue", "6 of 6 keys unique and 6 of 6 relationships hold",
                           "22 610.90", "1 666.60", "order_items | order_id + line_no | K5", "(#on-the-roadmap)",
                           "Starting from the tables", "Guessing joins", "Building before counting"):
                assert phrase in part, phrase
            for tool in ("requirements_draft", "plan_backend", "validate_plan", "verify_build", "plan_drift",
                         "create_drift_monitor"):
                assert f"`{tool}`" in part, tool
