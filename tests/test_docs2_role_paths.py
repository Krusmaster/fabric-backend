"""DOCS2 (4 December 2026): "Start here: pick your role" on the docs overview, the page "From question to decision"
under Get started, and the tool table's sentence on why an MCP client may list fewer tools than the table."""
import json
import re
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from fabric_backend import pages, server, tool_listing, tool_status

ROLES = ["Business owner", "IT or platform owner", "Data engineer"]
PAGE = "/docs/get-started/from-question-to-decision"


def _start(**kw) -> dict:
    r = server.start(sample=True, **kw)
    return json.loads(r) if isinstance(r, str) else r


@pytest.fixture(scope="module")
def client():
    mp = pytest.MonkeyPatch()
    mp.setenv("PRODUCT_NAME", "Krusgraph")
    mp.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    with TestClient(server.build_app()) as c:
        yield c
    mp.undo()


def _article(h: str) -> str:
    return h[h.index('<article class="prose docs">'):h.index("</article>")]


def _paths(art: str) -> dict[str, list[str]]:
    """Each role's links, in order, from the overview's "Start here" part."""
    part = art[art.index("<strong>Start here: pick your role</strong>"):art.index("Which Krusgraph should I use?")]
    out = {}
    for i, role in enumerate(ROLES):
        start = part.index(f"<strong>{role}</strong>")
        end = part.index(f"<strong>{ROLES[i + 1]}</strong>") if i + 1 < len(ROLES) else len(part)
        ol = re.search(r"<ol>(.*?)</ol>", part[start:end], re.S).group(1)
        out[role] = [re.search(r'href="([^"]+)"', li).group(1) for li in re.findall(r"<li>(.*?)</li>", ol, re.S)]
    return out


def test_three_role_paths_near_the_top_of_the_overview(client):
    art = _article(client.get("/docs").text)
    assert art.index("See how your tables connect:") < art.index("<strong>Start here: pick your role</strong>") \
        < art.index("Which Krusgraph should I use?") < art.index('id="film"')
    paths = _paths(art)
    assert list(paths) == ROLES
    for role, links in paths.items():
        assert 4 <= len(links) <= 6, role
    assert paths["Business owner"][:4] == ["/docs/why/business-first", "/docs/why/business-value",
                                          "/check?example=sample&amp;guide=1", "/docs/get-started/what-you-can-ask"]
    assert paths["IT or platform owner"][:5] == ["/docs/krusgraph-for-fabric/add-it-to-your-fabric",
                                                "/docs/krusgraph-for-fabric/permissions-in-plain-words",
                                                "/docs/hosting-and-permissions/what-it-accesses",
                                                "/docs/krusgraph-for-fabric/network-hosts", "/trust"]
    assert paths["IT or platform owner"][5].endswith("/blob/main/docs/BCDR.md")
    assert paths["Data engineer"][:4] == ["/docs/concepts/the-short-version", "/docs/concepts/how-relationships-are-inferred",
                                         "/docs/explore-and-check/review-check-then-create",
                                         "/docs/build-from-a-plan/one-plan-five-fabric-pieces"]
    assert paths["Data engineer"][-1] == "/docs/reference"


def test_every_role_link_on_this_site_answers_200(client):
    paths = _paths(_article(client.get("/docs").text))
    for links in paths.values():
        for href in links:
            if href.startswith("http"):
                continue                                     # the BCDR plan is a file in the public repository
            r = client.get(href.replace("&amp;", "&"), follow_redirects=False)
            assert r.status_code == 200, href


def test_the_bcdr_link_names_a_file_in_this_repository():
    assert (Path(__file__).resolve().parents[1] / "docs" / "BCDR.md").is_file()


def test_from_question_to_decision_follows_what_you_can_ask(client):
    ps = pages.docs_pages()
    gs = [x["path"] for x in ps if x["group"] == "Get started" and x["depth"] == 2]
    assert gs[gs.index("/docs/get-started/what-you-can-ask") + 1] == PAGE
    md = next(x["md"] for x in ps if x["path"] == PAGE)
    assert len(md.strip().splitlines()) <= 120
    art = _article(client.get(PAGE).text)
    steps = re.findall(r'<h2 id="[^"]+">(\d)\. ', art)
    assert steps == [str(i) for i in range(1, 10)]
    assert art.count("<em>Status:</em>") == 8                 # every step but the decision itself
    assert "trademarks of the Microsoft group of companies" in art
    for href in set(re.findall(r'href="(/[^"#]*)"', art)):
        assert client.get(href).status_code == 200, href


def test_the_status_words_match_the_tool_table():
    md = next(x["md"] for x in pages.docs_pages() if x["path"] == PAGE)
    said = {"start": "experimental", "create_data_agent": "experimental", "verify_build": "experimental"}
    for tool, word in said.items():
        assert tool_status.plain(tool) == word, tool
    for tool in ("list_workspaces", "list_sources", "plan_backend", "validate_plan", "review_plan", "create_pipeline",
                 "create_semantic_model", "create_report", "lineage"):
        assert tool_status.plain(tool) == "", tool             # no word in the table: available
        assert f"`{tool}`" in md, tool


def test_the_numbers_are_the_sample_paths_own():
    md = next(x["md"] for x in pages.docs_pages() if x["path"] == PAGE)
    md = re.sub(r"\s+", " ", md)
    check = _start(step="check")
    f = check["found"]
    f["doubled"] = [d.replace("\u202f", " ") for d in f["doubled"]]       # the answer's thin spaces in numbers
    assert f["summary"] == "7 tables, 6 with keys, 6 relationships" and "7 tables, 6 with a key, 6 relationships" in md
    p = f["proof"]
    assert (p["rows"], p["keys_unique"], p["links_holding"], p["orphans"]) == (232, 6, 6, 0)
    assert "232 rows: 6 of 6 keys unique, 6 of 6 relationships hold, 0 orphans" in md
    assert p["grain"].startswith("134 order_items rows over 60 orders rows") and "134 order_items rows over 60 orders" in md
    assert "22 610.90" in f["doubled"][0] and "1 666.60" in f["doubled"][0] and "13.6x" in f["doubled"][0]
    assert "22 610.90" in md and "1 666.60" in md and "13.6x" in md
    decide = _start(step="decide")["found"]["decisions"][0]
    assert decide["item"] == "rel:orders.ship_to_id>addresses"
    assert "60 of 60" in decide["evidence"][0] and "35 of 60" in decide["evidence"][2]
    assert "60 of 60 values are found in `addresses.address_id`" in md and "has 35 of 60" in md
    names = [b["name"] for b in _start(step="dry_run")["found"]["would_build"]]
    assert names == ["shop_pipeline", "shop_model", "shop_report", "shop_api", "shop_ontology", "shop_agent"]
    assert all(f"`{n}`" in md for n in names)


def test_the_tool_table_says_why_a_client_lists_fewer_tools(client):
    art = _article(client.get("/docs/reference/tools").text)
    names = tool_listing.default_names()
    rows = re.findall(r"<tr><td><code>([a-z_]+)</code></td>", art)
    assert len(names) < len(rows)
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", art))
    assert f"by default the hosted server lists only the {len(names)} tools of the guided path" in text
    assert "KRUSGRAPH_ADVANCED_TOOLS=1" in text and ", ".join(names) in text
