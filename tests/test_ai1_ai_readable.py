"""AI1 (28 November 2026): Krusgraph easy for AI assistants to find, read and cite correctly.

- /llms-full.txt holds every docs page (and the blog's articles), generated from the same DOCS.md as the pages;
- every docs page has a Markdown twin at <path>.md, linked from its <head>;
- "Krusgraph in brief" (/docs/facts): quotable facts, each with its source, the status ones from tool_status;
- the Answers pages: one question each, a "Short answer", synthetic rows and SQL whose numbers are run here in SQLite,
  and the JSON-LD (TechArticle, FAQPage) that says what the page says;
- the home page's SoftwareApplication and Organization.
"""
import html as _html
import json
import re
import sqlite3

import pytest
from starlette.testclient import TestClient

from fabric_backend import answer_pages as answers, pages, server
from fabric_backend import tool_status as ts

from test_site import SALES

QUESTIONS = ["/docs/answers/why-is-my-power-bi-total-doubled",
             "/docs/answers/how-do-i-find-primary-and-foreign-keys-in-a-fabric-lakehouse",
             "/docs/answers/how-do-i-create-a-fabric-iq-ontology-from-my-tables",
             "/docs/answers/what-is-an-mcp-server-for-microsoft-fabric",
             # DOCS3 (25 December 2026): three questions in the words people use, on the shop sample (their numbers are
             # recomputed in tests/test_docs3_forum_pages.py)
             "/docs/answers/bridge-table-many-to-many",
             "/docs/answers/merge-gives-duplicates",
             "/docs/answers/total-is-not-the-sum-of-the-rows"]
# DISC (4 December 2026): question pages with steps instead of a worked example: a short answer, the steps, what
# Krusgraph does, each part's status word and links to the longer pages
HOW_TO = ["/docs/answers/how-do-i-build-a-power-bi-semantic-model-from-sap-tables-in-fabric",
          "/docs/answers/how-do-i-check-my-lakehouse-relationships-before-building-a-report",
          "/docs/answers/how-do-i-create-a-fabric-data-agent-from-my-tables",
          "/docs/answers/what-is-a-dry-run-in-krusgraph",
          "/docs/answers/how-do-i-give-business-users-trustworthy-numbers-in-fabric",
          "/docs/answers/how-do-i-find-tables-that-should-join-but-have-no-foreign-keys",
          "/docs/answers/how-do-i-keep-a-semantic-model-correct-when-the-source-changes"]
NEW = ["/docs/answers", "/docs/facts"] + QUESTIONS + HOW_TO


@pytest.fixture(scope="module", params=["1", ""], ids=["registration", "no-registration"])
def client(request):
    mp = pytest.MonkeyPatch()
    mp.setenv("PRODUCT_NAME", "Krusgraph")
    mp.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    mp.setenv("KRUSGRAPH_CLIENT_REGISTRATION", request.param)
    with TestClient(server.build_app()) as c:
        yield c
    mp.undo()


def _ld(text: str) -> list[dict]:
    return [json.loads(b) for b in re.findall(r'<script type="application/ld\+json">(.*?)</script>', text, re.S)]


def _visible(text: str) -> str:
    main = text[text.index("<main"):text.index("</main>")]
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", main))).strip()


# ------------------------------------------------------------------ the pages answer, with their head ----------------

@pytest.mark.parametrize("path", NEW)
def test_the_new_pages_answer_with_title_description_og_canonical_and_md_twin(client, path):
    r = client.get(path)
    assert r.status_code == 200, path
    h = r.text
    title = _html.unescape(re.search(r"<title>(.*?)</title>", h).group(1))
    assert title.endswith(" — Krusgraph docs") and len(title) < 90
    desc = _html.unescape(re.search(r'<meta name="description" content="([^"]*)"', h).group(1))
    generic = pages.DOCS_DESC.replace("{{PRODUCT}}", "Krusgraph")          # DISC: the filled text, not the template
    assert 50 <= len(desc) <= 220 and desc != generic, (path, desc)
    if path in QUESTIONS + HOW_TO:                                         # DISC: the question's own short answer
        pg = next(x for x in pages.docs_pages() if x["path"] == path)
        assert desc == answers.description(pg["md"]) and desc[:40].lower() == answers.short_answer(pg["md"])[:40].lower()
    assert f'<link rel="canonical" href="https://krusgraph.test{path}">' in h
    assert f'<meta property="og:url" content="https://krusgraph.test{path}">' in h
    assert '<meta property="og:title"' in h and '<meta property="og:description"' in h and "noindex" not in h
    assert f'<link rel="alternate" type="text/markdown" href="{path}.md"' in h
    md = client.get(path + ".md")
    assert md.status_code == 200 and md.headers["content-type"].startswith("text/markdown")
    assert md.text.startswith("# ") and f"Source: https://krusgraph.test{path}" in md.text
    assert "<!--" not in md.text


def test_every_docs_page_has_a_markdown_twin_and_unknown_ones_are_404(client):
    for x in pages.docs_pages()[1:]:
        r = client.get(x["path"] + ".md")
        assert r.status_code == 200 and r.text.splitlines()[0].replace("`", "") == "# " + x["title"], x["path"]
    assert client.get("/docs/no-such-page.md").status_code == 404


def test_the_answers_are_in_the_menu_sitemap_and_llms_txt(client):
    menu = client.get("/docs").text
    for path in NEW:
        assert f'href="{path}"' in menu, path
    locs = re.findall(r"<loc>([^<]+)</loc>", client.get("/sitemap.xml").text)
    for path in NEW:
        assert "https://krusgraph.test" + path in locs, path
    llms = client.get("/llms.txt").text
    assert "[Krusgraph in brief](https://krusgraph.test/docs/facts.md)" in llms
    assert llms.index("Krusgraph in brief") < llms.index("- [Docs](")
    robots = client.get("/robots.txt").text
    assert "Disallow: /docs" not in robots and "Disallow: /llms" not in robots


# ------------------------------------------------------------------ llms-full.txt ------------------------------------

def test_llms_full_holds_every_docs_section_and_the_articles(client):
    full = client.get("/llms-full.txt")
    assert full.status_code == 200 and full.headers["content-type"].startswith("text/plain")
    text = full.text
    for x in pages.docs_pages():                               # every page's heading and its first paragraph
        if x["depth"]:
            head = x["md"].splitlines()[0].strip()
            assert head in text, head
        first = next((p for p in re.split(r"\n\s*\n", x["md"])[1:] if p.strip() and not p.startswith(("<!--", "|", "```", "#"))), "")
        assert first.strip()[:120] in text, (x["path"], first[:60])
    assert client.get("/docs.md").text.strip() in text                       # generated from the same text, not a copy
    for post in pages.BLOG_POSTS:
        assert pages.blog_md(post["slug"]).strip() in text, post["slug"]
    assert "{{" not in text and "https://krusgraph.test/llms.txt" in text


# ------------------------------------------------------------------ the facts ----------------------------------------

def test_the_facts_each_link_their_source_and_the_status_ones_come_from_tool_status(client):
    h = client.get("/docs/facts").text
    art = h[h.index('<article class="prose docs">'):h.index("</article>")]
    start = art.index("<ol>", art.index("</h1>"))
    items = re.findall(r"<li>(.*?)</li>", art[start:art.index("</ol>", start)], re.S)
    v = pages._vars()
    facts = answers.facts(v, pages.site_url(), pages._registration_on())
    assert 10 <= len(items) == len(facts) <= 14
    for item, (_text, src) in zip(items, facts):
        assert f'href="{_html.escape(src)}' in item or f'href="{src}' in item, item[:80]
        if src.startswith("/"):
            assert client.get(src.split("#")[0]).status_code == 200, src
    text = _visible(h)
    created, updated, not_yet = answers.built_live()
    for item in created + updated + not_yet:
        assert item in text, item
    assert created and "a Power BI semantic model" in created
    total, exp, drafts = answers.status_counts()
    assert total == len(ts.STATUS) and f"Of the {total} hosted tools, {exp} are marked experimental and {drafts} are drafts" in text
    assert exp == sum(ts.plain(t) == "experimental" for t in ts.STATUS)
    k, r = answers.rule_ranges()
    assert f"rules {k}" in text and f"rules {r}" in text
    assert "Kruse Consulting AB" in text and "MIT licence" in text and "not affiliated with Microsoft" in text
    assert v["CLAUDE_URL"] in text


def test_the_facts_move_with_tool_status(monkeypatch):
    """No status fact is written by hand: a tool that is created live moves from one list to the other."""
    before = answers.built_live()
    tool = next(t for t, s in ts.STATUS.items() if s.kind == ts.CREATES and ts.short(t).startswith("draft"))
    monkeypatch.setattr(ts, "short", lambda name, _o=ts.short: "created live" if name == tool else _o(name))
    after = answers.built_live()
    assert answers.ITEMS[tool] in before[2] and answers.ITEMS[tool] in after[0]


def test_every_creating_tool_has_an_item_name():
    creating = {t for t, s in ts.STATUS.items() if s.kind == ts.CREATES}
    assert creating == set(answers.ITEMS)


# ------------------------------------------------------------------ the question pages -------------------------------

@pytest.mark.parametrize("path", QUESTIONS)
def test_a_question_page_has_one_short_answer_an_example_with_sql_and_with_krusgraph(client, path):
    pg = next(x for x in pages.docs_pages() if x["path"] == path)
    assert pg["title"].endswith("?") and pg["md"].count(answers.SHORT) == 1
    assert "```sql" in pg["md"] and "**With Krusgraph:**" in pg["md"]
    text = _visible(client.get(path).text)
    assert "Short answer:" in text and "With Krusgraph:" in text


STATUS_LINE = re.compile(r"^- `(\w+)`: (built|draft|experimental|planned)\b", re.M)


@pytest.mark.parametrize("path", HOW_TO)
def test_a_how_to_page_has_a_short_answer_steps_status_words_and_links(client, path):
    """DISC: short answer first, then numbered steps, then what Krusgraph does, then the status of each part (a tool's
    word from tool_status: built when it has no word, else its own), then links that answer."""
    pg = next(x for x in pages.docs_pages() if x["path"] == path)
    md = pg["md"]
    assert pg["title"].endswith("?") and md.count(answers.SHORT) == 1
    order = [md.index(answers.SHORT), md.index("**Steps:**"), md.index("\n1. "), md.index("**With Krusgraph:**"),
             md.index("**Status:**"), md.index("**More:**")]
    assert order == sorted(order), path
    status = md[md.index("**Status:**"):md.index("**More:**")]
    lines = STATUS_LINE.findall(status)
    assert lines, path
    for tool, word in lines:
        assert tool in ts.STATUS, tool
        assert word == (ts.plain(tool) or "built"), (path, tool, word, ts.plain(tool))
    links = re.findall(r"\]\((/[^)#\s]*)", md)
    assert len(links) >= 2, path
    for link in links:
        assert client.get(link).status_code == 200, (path, link)
    text = _visible(client.get(path).text)
    assert "Short answer:" in text and "Steps:" in text and "Status:" in text


@pytest.mark.parametrize("path", QUESTIONS + HOW_TO + ["/docs/facts"])
def test_the_json_ld_parses_and_says_what_the_page_says(client, path):
    h = client.get(path).text
    blocks = _ld(h)
    text = _visible(h)
    art = next(b for b in blocks if b["@type"] == "TechArticle")
    h1 = _html.unescape(re.sub(r"<[^>]+>", "", re.search(r"<h1[^>]*>(.*?)</h1>", h, re.S).group(1)))
    assert art["headline"] == h1 and art["url"] == "https://krusgraph.test" + path
    assert art["publisher"]["name"] == "Kruse Consulting AB" and art["about"]["name"] == "Krusgraph"
    faq = [b for b in blocks if b["@type"] == "FAQPage"]
    if path == "/docs/facts":
        assert not faq
        return
    assert len(faq) == 1 and len(faq[0]["mainEntity"]) == 1
    q = faq[0]["mainEntity"][0]
    assert q["name"] == h1
    answer = q["acceptedAnswer"]["text"]
    squeeze = lambda s: re.sub(r"\s+", "", s)
    assert len(answer) > 80 and squeeze(answer) in squeeze(text), answer[:80]
    keys = json.dumps(blocks)
    for banned in ('"aggregateRating"', '"ratingValue"', '"review"', '"Review"', '"offers"', '"price"'):
        assert banned not in keys, banned


def test_the_home_page_names_the_application_and_the_company(client):
    h = client.get("/").text
    blocks = _ld(h)
    app = next(b for b in blocks if b["@type"] == "SoftwareApplication")
    org = next(b for b in blocks if b["@type"] == "Organization")
    text = _visible(h) + " " + re.sub(r"<[^>]+>", " ", h[h.index("<footer"):])
    assert app["name"] in text and org["name"] in text and "MIT" in text
    assert app["applicationSubCategory"] == "MCP server for Microsoft Fabric" and app["codeRepository"] == pages.GITHUB
    assert pages.LINKEDIN in org["sameAs"] and "offers" not in app


def test_the_example_numbers_are_what_the_sql_returns():
    """Every number the Answers pages state is computed here from the page's own rows and SQL (SQLite)."""
    def run(path):
        md = next(x for x in pages.docs_pages() if x["path"] == path)["md"]
        blocks = re.findall(r"```sql\n(.*?)```", md, re.S)
        db = sqlite3.connect(":memory:")
        db.executescript(blocks[0])
        return md, db, [db.execute(b).fetchall() for b in blocks[1:] if b.lstrip().upper().startswith("SELECT")]
    md, _db, (doubled, counts, fixed) = run(QUESTIONS[0])
    assert doubled == [(1300,)] and counts == [(6, 3)] and fixed == [(600,)]
    assert "returns 1300, not 600" in md and "6 rows, 3 invoices" in md and "give 600 too" in md
    md, db, (key, orphans) = run(QUESTIONS[1])
    assert key == [(3, 3, 0)] and orphans == [(1,)]
    assert "3 rows, 3 distinct values, 0 NULLs" in md and "here 1, order 13" in md
    md3 = next(x for x in pages.docs_pages() if x["path"] == QUESTIONS[2])["md"]
    sql = re.findall(r"```sql\n(.*?)```", md3, re.S)[0]
    assert db.execute(sql).fetchall() == [(4, 3)] and "Here 3 of 4 do" in md3
    assert db.execute("SELECT COUNT(*), COUNT(DISTINCT order_id) FROM orders").fetchall() == [(4, 4)]
    md4 = next(x for x in pages.docs_pages() if x["path"] == QUESTIONS[3])["md"]
    sql = re.findall(r"```sql\n(.*?)```", md4, re.S)[0]
    assert len(db.execute(sql).fetchall()) == 3 and "4 orders, 3 with a customer, 1 orphan" in md4
    md5 = next(x for x in pages.docs_pages() if x["path"] == HOW_TO[5])["md"]          # DISC: the inclusion count
    sql = re.findall(r"```sql\n(.*?)```", md5, re.S)[0]
    assert db.execute(sql).fetchall() == [(3, 2)] and "of the 3 distinct `customer_id` values in `orders`, 2 are found" in md5


@pytest.mark.parametrize("path", NEW + ["/llms-full.txt", "/docs/facts.md"] + [q + ".md" for q in QUESTIONS + HOW_TO])
def test_the_new_text_passes_the_sales_word_test(client, path):
    low = client.get(path).text.lower()
    for word in SALES:
        assert word not in low, (path, word)
    if path in NEW:                                   # no partner, certification or "only" claims in the new pages' text
        text = _visible(client.get(path).text).lower()
        for claim in ("partner", "certified", "endorsed", "the only ", "unique tool", "best "):
            assert claim not in text, (path, claim)
