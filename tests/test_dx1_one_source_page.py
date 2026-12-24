"""DX1 (9 December 2026): the docs page "One source for dashboards, board tools and agents"
(/docs/build-from-a-plan/one-source-for-dashboards-board-tools-and-agents), asked for by the founder on 9 December 2026.

Why one checked layer in an analytics platform (Microsoft Fabric, Snowflake or Databricks) beats a feed per tool, when
a direct feed is fine, what Krusgraph builds in the customer's Fabric that a tool can read, the two ways a tool gets
the data (it reads, or a job of the customer's pushes), how data in Snowflake or Databricks reaches Krusgraph (through
Fabric, as Microsoft Learn documents it), why it matters for agents, and a short example on the synthetic shop."""
import codecs as _codecs
import re
from html import unescape

import pytest
from starlette.testclient import TestClient

from fabric_backend import discovery, gold, pages, seed, server
from fabric_backend.infer import plan

def _r(s: str) -> str:
    """Names kept out of the public text: stored in rot13, checked in plain form."""
    return _codecs.decode(s, "rot13")


PATH = "/docs/build-from-a-plan/one-source-for-dashboards-board-tools-and-agents"
TITLE = "One source for dashboards, board tools and agents"
LEARN = "https://learn.microsoft.com/en-us/fabric/"


@pytest.fixture
def site(monkeypatch):
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    with TestClient(server.build_app()) as c:
        yield c


def _main(page: str) -> str:
    return page[page.index('<article class="prose docs">'):page.index("</article>")]


def _plain(html: str) -> str:
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", html))).strip()


def _body(site) -> str:
    """The page's own text: the article without the breadcrumb, the child list and the pager."""
    art = _main(site.get(PATH).text)
    art = re.sub(r'<nav class="(crumbs|docs-pager|docs-children)".*?</nav>', "", art, flags=re.S)
    return _plain(art)


def _md() -> str:
    md = pages.docs_md()
    start = md.index("### " + TITLE)
    return md[start:md.index("\n### ", start + 5)]


def test_the_page_is_served_listed_and_has_a_markdown_twin(site):
    r = site.get(PATH)
    assert r.status_code == 200
    assert f"<title>{TITLE} — Krusgraph docs</title>" in r.text
    assert PATH in discovery.sitemap_paths()
    assert f'href="{PATH}"' in r.text.split("<article")[0]                       # in the docs menu
    assert f'href="{PATH}"' in site.get("/docs").text                            # linked from the docs index
    assert f'href="{PATH}"' in _main(site.get("/docs/build-from-a-plan").text)   # and from its group page
    assert f'href="{PATH}"' in _main(site.get("/docs/reference/what-s-new").text)
    md = site.get(PATH + ".md")
    assert md.status_code == 200 and "{{" not in md.text
    assert "### " + TITLE in site.get("/llms-full.txt").text


def test_the_sections_in_order(site):
    text = _body(site)
    heads = ["The pattern: one checked layer, many readers", "What Krusgraph builds that a tool can read",
             "Data in Snowflake or Databricks", "Why this matters for agents", "A short example: weekly orders on a board",
             "Status"]
    at = [text.index(h) for h in heads]
    assert at == sorted(at)
    assert text.rstrip().endswith("Snowflake and Databricks are trademarks of their owners.")


def test_it_is_balanced_and_says_what_krusgraph_does_not_do(site):
    text = _body(site)
    for line in ("When a direct feed is fine.",
                 "Fabric, Snowflake and Databricks can each be that platform.",
                 "They do not connect to Snowflake or Databricks.",
                 "Krusgraph builds no connector to any third-party tool.",
                 "This part is yours to build and run.",
                 "it sends nothing to another tool",
                 "Nothing is created until a person has seen the dry run and said yes",
                 "What an assistant is told does leave Fabric",
                 "no board tool has been connected to an item Krusgraph built",
                 "Krusgraph is independent and not affiliated with Microsoft, Snowflake or Databricks."):
        assert line in text, line
    # experimental things are called experimental
    for line in ("Creating it is experimental", "creating a new item is experimental", "Creating them is experimental",
                 "is experimental: unit-tested, and not yet run against a live item of those types",
                 "It sits behind a switch"):
        assert line in text, line


def test_every_outside_link_is_microsoft_learn_and_every_own_link_answers(site):
    art = _main(site.get(PATH).text)
    art = art[:art.index('<nav class="docs-pager"')] if '<nav class="docs-pager"' in art else art
    links = re.findall(r'href="([^"#]+)', art)
    outside = [x for x in links if x.startswith("http")]
    assert outside and all(x.startswith(LEARN) for x in outside), outside
    for page in ("mirroring/snowflake", "mirroring/azure-databricks", "mirroring/overview", "onelake/onelake-shortcuts",
                 "data-science/concept-data-agent"):
        assert LEARN + page in outside, page
    for x in links:
        if x.startswith("/"):
            assert site.get(x).status_code == 200, x


def test_the_wording_rules(site):
    low = _body(site).lower()
    for phrase in ("nothing leaves fabric", "never reads rows", "hallucinat", "partner", "certified", "endorsed",
                   "generally available", "featured", "proven", "integrated with", "integrates with", "together with",
                   "everything you need", "one stop shop", "one-stop", "without human involvement", "the only",
                   "price", "pricing", "faster", "saves", "saving", "cheaper", "minutes", "hours", _r("obneqf ba sver"),
                   "customers say"):
        assert phrase not in low, phrase
    assert not re.search(r"\bsafer\b|\bcosts?\b|\b(chf|eur|usd|sek)\b|[€$£]", low)


def test_no_other_company_and_no_person_is_named():
    md = _md()
    for name in (_r("Thfgni"), _r("Xehfr"), _r("Obneqf ba Sver"), "Qlik", "Tableau", "SAP", "Salesforce", "Claude", "Anthropic",
                 "OpenAI", "Lovable", "Brunner", "Monitor", "dbt"):
        assert name not in md, name


def test_the_example_uses_the_view_the_sample_plan_gives():
    """The example's view and columns are the ones gold_views_draft writes for the synthetic shop."""
    md = _md()
    info = dict(workspace_id="ws", item_id="lh-1", item_name="shop_lh", item_kind="Lakehouse", schema="shop", schemas_enabled=True)
    view = next(v for v in gold.spec(plan(seed.schema("shop")), info)["views"] if v["fact"] == "orders")
    assert view["name"] == "gold.orders" and "FROM gold.orders" in md
    sql = gold.create_sql(view, gold.spec(plan(seed.schema("shop")), info))
    for column in ("customers_country", "order_date", "order_id"):
        assert f"`{column}`" in sql and column in md, column
    assert "stores" not in seed.SCHEMAS and "returns" not in seed.SCHEMAS          # as the page says
    assert "It has no stores and no returns" in md
