"""MIRRORDOC1 (26 December 2026): the docs page "Tables mirrored from Snowflake or Azure Databricks"
(/docs/concepts/mirrored-snowflake-databricks).

The page says what Microsoft Learn lists as mirrored into Fabric from Snowflake and from Azure Databricks Unity Catalog,
what the lists leave out (declared keys, Snowflake semantic views, Databricks views and metric views), what that means
for rules K0 and R0, and how `validate_plan` counts a relationship. The tests hold, with client registration off and
on: the page is a docs page of "How it works" right after "Sources" (so the menu, /llms.txt and the sitemap carry it,
which tests/test_links2_discovery.py checks for every page); its key sentences, among them that nothing has been run
against a mirrored Snowflake database or Azure Databricks catalog; that every statement about another product links a
page on learn.microsoft.com, docs.snowflake.com or docs.databricks.com and no other outside host; that the rule words
are the engine's; that the example's numbers are the ones the guided path gives on the synthetic shop sample; and that
none of the round rules' banned words is in the text. No test here opens a network connection: that each linked page
says what the page cites was read by a person on 26 December 2026, and is not something a test can hold."""
import json
import re
from html import unescape
from urllib.parse import urlsplit

import pytest
from starlette.testclient import TestClient

from fabric_backend import infer, server
from fabric_backend.pages import docs_pages

PATH = "/docs/concepts/mirrored-snowflake-databricks"
TITLE = "Tables mirrored from Snowflake or Azure Databricks"
SECTIONS = ["What comes along", "What does not", "What that means for rules K0 and R0",
            "Confirm relationships with validate_plan", "What has been tried"]
# every outside page the text cites, each opened and read on 26 December 2026
SOURCES = {"https://learn.microsoft.com/en-us/fabric/mirroring/snowflake",
           "https://learn.microsoft.com/en-us/fabric/mirroring/snowflake-limitations",
           "https://learn.microsoft.com/en-us/fabric/mirroring/azure-databricks",
           "https://learn.microsoft.com/en-us/fabric/mirroring/azure-databricks-limitations",
           "https://learn.microsoft.com/en-us/fabric/mirroring/azure-databricks-tutorial",
           "https://docs.snowflake.com/en/sql-reference/constraints-overview",
           "https://docs.snowflake.com/en/user-guide/views-semantic/overview",
           "https://docs.databricks.com/aws/en/tables/constraints",
           "https://docs.databricks.com/aws/en/uc-semantics/metric-views"}
REPO_DOCS = {"https://github.com/Krusmaster/fabric-backend/blob/main/docs/SNOWFLAKE.md",
             "https://github.com/Krusmaster/fabric-backend/blob/main/docs/DATABRICKS.md"}
KEY_SENTENCES = [
    "Krusgraph has not been run against a mirrored Snowflake database or a mirrored Azure Databricks catalog",
    "Krusgraph is independent and not affiliated with Snowflake or Databricks.",
    "Only the Azure Databricks catalog structure is mirrored to Fabric and the underlying catalog data is accessed "
    "through shortcuts.",
    "Our reading is that declared keys do not come along. That is a reading of what the lists leave out, not a sentence "
    "on Learn, and it is not yet tried live.",
    "Learn's list of Snowflake object types for mirroring does not have it.",
    "Views and metric views don't appear.",
    "With no declared keys on the Fabric side of a mirrored source, K0 and R0 find nothing there.",
    "A key or a relationship from a name is a candidate until it is counted.",
    "Krusgraph sends no query to Snowflake or Databricks.",
    "An example on the synthetic shop sample, which is not a mirrored source.",
    "A run against a mirrored Snowflake database or a mirrored Azure Databricks catalog in Fabric: not yet tried live.",
]
# the round rules' list for public text, whole words or phrases; "validated" and "verified" would also match a claim
# about another product, which this page must not make either
BANNED = [r"\bworks? with\b", r"\bintegrated with\b", r"\bpartners?\b", r"\bcertified\b", r"\bofficial(?:ly)?\b",
          r"\bseamless(?:ly)?\b", r"\bproven\b", r"\bthe only\b", r"\bverified\b", r"\bvalidated\b", r"\bendorsed\b",
          r"\bgenerally available\b", r"\b(?-i:GA)\b", r"\bone[- ]click\b", r"\bfast(?:er|est)?\b", r"\bquick\w*\b",
          r"\bsav(?:e|es|ed|ing|ings)\b", r"\bcosts?\b", r"\bpric\w+\b", r"\bminutes?\b", r"\bseconds?\b", r"\bhours?\b",
          r"\bdays?\b", r"\bweeks?\b", r"\binstant\w*\b", r"\bspeed\w*\b", r"\btogether with\b", r"(?:€|\$|£)\s?\d"]


@pytest.fixture(params=["", "1"], ids=["registration-off", "registration-on"])
def site(request, monkeypatch):
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    monkeypatch.setenv("KRUSGRAPH_CLIENT_REGISTRATION", request.param)
    with TestClient(server.build_app()) as c:
        yield c


def _plain(html: str) -> str:
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", html))).strip()


def _body(site) -> str:
    """The page's own HTML: the article without the breadcrumb, the child list and the pager."""
    page = site.get(PATH).text
    art = page[page.index('<article class="prose docs">'):page.index("</article>")]
    return re.sub(r'<nav class="(crumbs|docs-pager|docs-children)".*?</nav>', "", art, flags=re.S)


def _links(html: str) -> list[str]:
    return [unescape(x) for x in re.findall(r'href="([^"]+)"', html)]


def test_the_page_is_a_docs_page_after_sources_with_a_markdown_twin(site):
    how = [x for x in docs_pages() if x["group"] == "How it works" and x["depth"] == 2]
    at = next(i for i, x in enumerate(how) if x["path"] == PATH)
    assert how[at]["title"] == TITLE and how[at - 1]["title"] == "Sources"
    r = site.get(PATH)
    assert r.status_code == 200 and f"<h1>{TITLE}</h1>" in re.sub(r"<h1[^>]*>", "<h1>", r.text)
    assert f'href="{PATH}"' in r.text.split("<article")[0]                       # in the docs menu
    md = site.get(PATH + ".md")
    assert md.status_code == 200 and "{{" not in md.text and "{{" not in r.text
    assert [_plain(h) for h in re.findall(r"<h2[^>]*>(.*?)</h2>", _body(site), flags=re.S)] == SECTIONS


def test_the_key_sentences_are_on_the_page(site):
    text = _plain(_body(site)).replace("\u2019", "'")
    for s in KEY_SENTENCES:
        assert s in text, s
    assert text.count("not yet tried live") >= 2 and "Not yet tried live." in text
    # what comes along and what does not, each named
    for word in ("Managed tables", "Iceberg tables", "views and materialized views", "streaming tables",
                 "Declared primary and foreign keys.", "Snowflake semantic views.", "Databricks views and metric views."):
        assert word in text, word


def test_sources_calls_the_page_and_the_page_calls_sources(site):
    sources = site.get("/docs/concepts/sources").text
    art = sources[sources.index('<article class="prose docs">'):sources.index("</article>")]
    assert f'href="{PATH}"' in re.sub(r'<nav class="(crumbs|docs-pager|docs-children)".*?</nav>', "", art, flags=re.S)
    assert "/docs/concepts/sources" in _links(_body(site))


def test_every_outside_link_is_a_cited_source_and_every_internal_link_answers(site):
    links = _links(_body(site))
    outside = {x for x in links if not x.startswith(("/", "#"))}
    assert outside == SOURCES | REPO_DOCS, sorted(outside ^ (SOURCES | REPO_DOCS))
    hosts = {urlsplit(x).netloc for x in SOURCES}
    assert hosts == {"learn.microsoft.com", "docs.snowflake.com", "docs.databricks.com"}
    internal = [x for x in links if x.startswith("/")]
    assert internal
    for x in internal:
        path, _, frag = x.partition("#")
        r = site.get(path)
        assert r.status_code == 200, x
        if frag:
            assert re.search(rf'\bid="{re.escape(frag)}"', r.text), x


def test_the_rule_words_are_the_engines():
    md = re.sub(r"\s+", " ", next(x["md"] for x in docs_pages() if x["path"] == PATH))
    assert infer.RULES["K0"] == "declared primary key" and infer.RULES["R0"] == "declared foreign key"
    assert 'K0 is "declared primary key" and R0 is "declared foreign key"' in md
    named = set(re.findall(r"\b[KR]\d\b", md))
    assert named == {k for k in infer.RULES if re.fullmatch(r"[KR]\d", k)} - {"K1", "K3"}, named
    # K1 is a key the caller gives and K3 is "no key": neither is a way a mirrored table gets a key from its names or rows


def test_the_example_is_the_shop_samples_own_count():
    r = server.start(sample=True, step="decide")
    decide = (json.loads(r) if isinstance(r, str) else r)["found"]["decisions"][0]
    assert decide["item"] == "rel:orders.ship_to_id>addresses"
    assert "60 of 60" in decide["evidence"][0] and "addresses.address_id" in decide["evidence"][0]
    assert "35 of 60" in decide["evidence"][2] and "customers" in decide["evidence"][2]
    md = next(x["md"] for x in docs_pages() if x["path"] == PATH)
    assert "| `addresses.address_id` | 60 of 60 |" in md and "| `customers.customer_id` | 35 of 60 |" in md
    assert "Only `addresses` holds all 60 of 60, and 35 of 60 is not a relationship." in re.sub(r"\s+", " ", md)


def test_no_banned_word_and_no_claim_about_how_long_anything_takes(site):
    text = _plain(_body(site))
    for pattern in BANNED:
        assert not re.findall(pattern, text, flags=re.I), pattern
    md = site.get(PATH + ".md").text
    for pattern in BANNED:
        assert not re.findall(pattern, re.sub(r"\]\([^)]*\)", "]", md), flags=re.I), pattern
