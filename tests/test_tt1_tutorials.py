"""TT1 (7 December 2026): /docs/tutorials and its first three tutorials (the administrator's set-up, the first Krusgraph
item, the dry run and Create of a semantic model and a report), and the step order on "What the Krusgraph item does".

The tutorials quote the editor's words in bold; every quoted label is checked against the workload's source, so a
renamed button fails here instead of misleading a reader. The step order is the editor's own (stepWords.STEP_WORDS)."""
import codecs as _codecs
import html as _html
import re
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from fabric_backend import pages, server

def _r(s: str) -> str:
    """Names kept out of the public text: stored in rot13, checked in plain form."""
    return _codecs.decode(s, "rot13")


ROOT = Path(__file__).resolve().parent.parent
EDITOR = ROOT / "workload" / "Workload" / "app" / "items" / "ModelItem"
INDEX = "/docs/tutorials"
TUTORIALS = {
    "/docs/tutorials/turn-on-krusgraph": "For administrators: turn on Krusgraph for your organisation",
    "/docs/tutorials/first-item": "Your first Krusgraph item: from a lakehouse to a checked map",
    "/docs/tutorials/dry-run-then-create": "Dry run, then Create: a semantic model and a report",
}
ANALYSIS = {                                    # ANALYS1 (1 January 2027): two pages with computed figures, after the three above
    "/docs/tutorials/forecast-the-coming-weeks": "Forecast the coming weeks",
    "/docs/tutorials/group-your-customers": "Group your customers",
    "/docs/tutorials/who-pays-late": "Who pays late, and who do we call first?",   # DSO1 (1 January 2027)
    "/docs/tutorials/do-suppliers-deliver-on-time": "Do our suppliers deliver when they say?",   # VALUE2 (2 January 2027)
    "/docs/tutorials/what-lies-still": "What lies still in the warehouse?",
    "/docs/tutorials/invoice-paid-twice": "Did we pay an invoice twice?",
}
EVERY = {**TUTORIALS, **ANALYSIS}
ITEM_PAGE = "/docs/krusgraph-for-fabric/what-the-krusgraph-model-item-does"


@pytest.fixture(scope="module")
def client():
    mp = pytest.MonkeyPatch()
    mp.setenv("PRODUCT_NAME", "Krusgraph")
    mp.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    with TestClient(server.build_app()) as c:
        yield c
    mp.undo()


def _text(h: str) -> str:
    t = re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", h))).strip()
    return re.sub(r" ([,.:;)])", r"\1", t)


def _article(h: str) -> str:
    return re.search(r'<article class="prose docs">(.*?)</article>', h, re.S).group(1)


def _editor_source() -> str:
    return "\n".join(p.read_text(encoding="utf-8") for p in EDITOR.glob("*.ts*") if ".test." not in p.name)


def _step_words() -> list[str]:
    src = (EDITOR / "stepWords.ts").read_text(encoding="utf-8")
    return re.findall(r'"([^"]+)"', re.search(r"STEP_WORDS = \[(.*?)\]", src).group(1))


def test_the_index_and_every_tutorial_answer_in_order(client):
    ps = [x for x in pages.docs_pages() if x["group"] == "Tutorials"]
    assert [x["path"] for x in ps] == [INDEX, *EVERY]
    assert [x["title"] for x in ps[1:]] == list(EVERY.values())
    sitemap = client.get("/sitemap.xml").text
    llms = client.get("/llms.txt").text
    for path in [INDEX, *EVERY]:
        r = client.get(path)
        assert r.status_code == 200, path
        assert f"{path}</loc>" in sitemap and f"{path})" in llms, path
        assert client.get(path + ".md").status_code == 200, path
    for path, title in EVERY.items():
        h = client.get(path).text
        assert re.search(r"<title>(.*?)</title>", h).group(1) == _html.escape(f"{title} — Krusgraph docs", quote=False)
        assert f">{_html.escape(title, quote=False)}</h1>" in h
    index = client.get(INDEX).text
    for path in EVERY:                                         # the group page lists its pages
        assert f'href="{path}"' in index


def test_the_menu_has_tutorials_after_get_started(client):
    menu = re.search(r'<nav class="docs-menu"[^>]*>(.*?)</nav>', client.get("/docs").text, re.S).group(1)
    assert menu.index('href="/docs/get-started"') < menu.index(f'href="{INDEX}"') < menu.index('href="/docs/concepts"')
    for path in EVERY:
        assert f'href="{path}"' in menu


def test_each_tutorial_has_a_goal_what_you_need_steps_and_the_end(client):
    for path in TUTORIALS:
        h = _article(client.get(path).text)
        t = _text(h)
        assert "Goal:" in t[:600], path
        for heading in ("What you need", "Steps", "What you see at the end", "If something does not look right"):
            assert f">{heading}</h2>" in h, (path, heading)
        assert "<ol>" in h, path


def test_the_editor_steps_are_in_the_editors_order(client):
    words = _step_words()
    assert words == ["Your data", "Check", "Decide", "Dry run", "Create"]
    first = _text(_article(client.get("/docs/tutorials/first-item").text))
    assert "Your data, Check, Decide, Dry run and Create" in first
    # the item page's numbered steps are the editor's five, in the editor's order (it said Review, then Check)
    item = _article(client.get(ITEM_PAGE).text)
    steps = re.findall(r"<li><strong>([^<]+?)\.</strong>", item.split("</h1>", 1)[1].split("</ol>", 1)[0])
    assert steps == words
    assert "<strong>Review.</strong>" not in item


QUOTED = ["Choose a source", "Find keys and relationships", "Next: Decide", "Check against the rows", "Check against the rows again",
          "Accept", "Reject", "Change", "Choose what to build", "More outputs", "Show names and settings", "Dry run again",
          "Open in Fabric", "Refresh now", "Verify what was built", "Your choice", "Schemas", "Map", "List",
          "Semantic model", "Report", "Pipeline", "Data agent", "API for GraphQL", "Ontology", "Run once", "Schedule", "Publish"]


def test_the_editor_words_the_tutorials_quote_are_in_the_editor(client):
    src = _editor_source()
    for w in QUOTED:
        assert w in src, w
    # the labels with a number in them, as the editor builds them
    assert "`Accept all ${n} that passed`" in src and "`Review the ${r.failedOpen} that failed`" in src
    assert "`Show the ${items.length}, one by one`" in src and 'plural(n, "item")' in src
    assert "Step ${i + 1} of ${steps.length} · ${steps[i].label}" in src
    # the sentences the troubleshooting tables quote
    assert "This lakehouse has no tables the SQL analytics endpoint can see." in src
    api = (ROOT / "fabric_backend" / "workload_api.py").read_text(encoding="utf-8")
    assert '"Krusgraph is not turned on for your organisation yet."' in api


def test_the_suggested_set_and_the_defaults_the_tutorial_unticks_are_the_editors():
    steps = (EDITOR / "stepWords.ts").read_text(encoding="utf-8")
    suggested = re.findall(r'"([a-z_]+)"', re.search(r"SUGGESTED_SET = \[(.*?)\]", steps, re.S).group(1))
    assert suggested == ["silver_notebook", "gold_views", "pipeline", "semantic_model", "report", "graphql", "ontology",
                         "data_agent"]                       # every output but the App, as the tutorial says
    jobs = (EDITOR / "jobsWords.ts").read_text(encoding="utf-8")
    assert "DEFAULT_JOBS: PipelineJobs = { run_once: true, schedule: null }" in jobs      # Run once on, no schedule
    assert 'NO_AGENT: AgentOptions = { layer: "silver", publish: false' in jobs          # the agent stays a draft
    build = (EDITOR / "buildWords.ts").read_text(encoding="utf-8")
    assert build.index('kind: "semantic_model"') < build.index('kind: "report"')            # the model is built first
    assert 'suffix: "model"' in build and 'suffix: "report"' in build


def test_the_administrator_tutorial_says_what_applies_before_the_listing(client):
    t = _text(_article(client.get("/docs/tutorials/turn-on-krusgraph").text))
    assert "is not listed in the Workload Hub" in t and "planned and not available" in t
    pilot = _text(client.get("/pilot/fabric").text)
    for setting in ("Users can see and work with additional workloads not validated by Microsoft",
                    "Capacity admins and contributors can add and remove additional workloads",
                    "Overview → Tenant ID", "Krusgraph (preview)"):
        assert setting in pilot and setting.replace("Overview → Tenant ID", "Tenant ID") in t, setting
    h = client.get("/docs/tutorials/turn-on-krusgraph").text
    assert 'href="/pilot/fabric#consent"' in h and 'id="consent"' in client.get("/pilot/fabric").text
    assert "workload.krusgraph.com" in t and "TLS 1.2" in t


def test_the_create_tutorial_says_what_is_free_and_links_the_plans_without_a_price(client):
    h = _article(client.get("/docs/tutorials/dry-run-then-create").text)
    t = _text(h)
    assert "the check, the drafts and every dry run are free" in t and "Creating items needs a Team or Business plan through Microsoft Marketplace, each with a one-month free trial" in t
    assert "will need" not in t and "once Krusgraph is sold" not in t                       # TXT1: the offer is live
    assert 'href="/pricing"' in h
    assert not re.search(r"(?:€|\$|£)\s?\d|\b\d[\d ,.]*\s?(?:€|EUR|USD|SEK|kr\b|kronor)|per (?:user|month)", t)
    assert "Two of them are experimental: creating a data agent, and creating a new item for an API for GraphQL" in t


def test_the_tutorials_name_no_person_or_company_and_claim_nothing_banned(client):
    for path in [INDEX, *EVERY]:
        t = _text(_article(client.get(path).text))
        for word in (_r("Xehfr"), _r("Thfgni"), "Consulting", "certified", "endorsed", "partner", "integrated with", "together with",
                     "proven", "safer", "faster", "nothing leaves Fabric", "never reads rows", "generally available", "GA "):
            assert word.lower() not in t.lower(), (path, word)
