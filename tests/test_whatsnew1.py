"""WHATSNEW1 (25 December 2026): the docs page "What's new" at /docs/whats-new, one section per week with the newest week
first. The first week is 18-25 December 2026. Each line is something a reader or a user can see, links resolve, a
switch-gated line says it is off by default. It stands after the monthly "What's new" (/docs/reference/what-s-new),
which lists what is live, and the two link each other, and the page uses none of the words the round rules ban."""
import re

import pytest
from starlette.testclient import TestClient

from fabric_backend import discovery, pages, server

PATH = "/docs/whats-new"
FIRST_WEEK = "18–25 December 2026"
GROUPS = ["New docs pages", "The guided app and the tools", "The read-only address /mcp/read",
          "Stored sign-in tokens: the texts match the code", "The site"]
SWITCHES = ["KRUSGRAPH_AUDIT", "KRUSGRAPH_JOIN_TREE", "KRUSGRAPH_PLAIN_STATES"]
BANNED = [r"\bproven\b", r"\bpartners?\b", r"\bcertified\b", r"\bGA\b", r"\bvalidated\b", r"\bthe only\b", r"\bseamless\w*",
          r"one-click", r"self-learning", r"stores nothing", r"\bverified\b", r"\bofficial\w*", r"\bmakers?\b",
          r"every tool", r"without a dry run", r"works with", r"integrated with", r"\bfaster\b", r"\bquick\w*",
          r"\bspeed\w*", r"\bsav(?:e|es|ed|ing|ings)\b", r"(?<!first-)\btime\b", r"\bhours?\b", r"\bminutes?\b",
          r"(?:€|\$|£)\s?\d", r"\b\d[\d ,.]*\s?(?:EUR|USD|SEK|kr\b)", r"\bprice\w*", r"\bcustomers? (?:of|at)\b",
          r"\bfunding\b", r"\bSEC5\b"]


@pytest.fixture(scope="module", params=["", "1"], ids=["registration-off", "registration-on"])
def client(request):
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("PRODUCT_NAME", "Krusgraph")
        mp.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
        mp.setenv("KRUSGRAPH_CLIENT_REGISTRATION", request.param)
        with TestClient(server.build_app()) as c:
            yield c


@pytest.fixture(scope="module")
def page(client):
    r = client.get(PATH)
    assert r.status_code == 200
    return r.text


def _article(text: str) -> str:
    return text[text.index('<article class="prose docs">'):text.index("</article>")]


def _prose(text: str) -> str:
    """The article's words as a reader sees them: no tags, no link targets, no code."""
    art = re.sub(r"<code>.*?</code>", " ", _article(text), flags=re.S)
    art = re.sub(r"<[^>]+>", " ", art)
    return " ".join(art.split())


def test_the_page_renders_in_tool_reference_at_its_short_address(client, page):
    pg = next(x for x in pages.docs_pages() if x["path"] == PATH)
    assert pg["title"] == "What's new, week by week" and pg["group"] == "Tool reference" and pg["depth"] == 2
    assert "{{" not in page and '<h1 id="what-s-new-week-by-week">' in page
    assert f'<h2 id="{pages._slug(FIRST_WEEK)}">{FIRST_WEEK}</h2>' in page        # a week is a #### on the page, its h2
    art = _article(page)
    art = art[art.index(f'<h2 id="{pages._slug(FIRST_WEEK)}">'):]                 # WEEK2: the first week's own section
    order = [art.index(f"<strong>{g}</strong>") for g in GROUPS]
    assert order == sorted(order)
    assert client.get(PATH + ".md").status_code == 200
    assert client.get(PATH + "/", follow_redirects=False).headers.get("location", "").endswith(PATH)   # SLASH1


def test_weeks_are_sections_newest_first():
    md = next(x for x in pages.docs_pages() if x["path"] == PATH)["md"]
    weeks = re.findall(r"^#### (.+)$", md, flags=re.M)
    assert weeks and weeks[-1] == FIRST_WEEK                                      # WEEK2: newer sections stand above it
    # a section is a span of days ("18–25 December 2026") or one day ("25 December 2026"); it is ordered by its last day
    ends = [int(re.fullmatch(r"(?:\d+–)?(\d+) \w+ \d{4}", w).group(1)) + 100 * ["November", "December"].index(w.split()[-2])
            for w in weeks]
    assert ends == sorted(ends, reverse=True)


def test_every_internal_link_on_it_answers_200(client, page):
    links = set(re.findall(r'href="(/[^"#]*)(?:#([^"]*))?"', _article(page)))
    assert len(links) >= 15
    for path, frag in sorted(links):
        r = client.get(path)
        assert r.status_code == 200, (path, r.status_code)
        if frag:
            assert f'id="{frag}"' in r.text, (path, frag)
    for src in re.findall(r'(?:src|srcset)="(/static/[^"]+)"', _article(page)):
        assert client.get(src).status_code == 200, src


def test_it_is_in_the_menu_beside_the_monthly_page_and_in_llms_txt(client, page):
    menu = re.search(r'<nav class="docs-menu"[^>]*>(.*?)</nav>', client.get("/docs").text, re.S).group(1)
    assert 0 < menu.index('href="/docs/reference/what-s-new"') < menu.index(f'href="{PATH}"')
    assert f'href="{PATH}"' in _article(client.get("/docs/reference").text)          # "Pages in this part"
    assert f'href="{PATH}"' in _article(client.get("/docs/reference/what-s-new").text)   # the monthly page links the weekly one
    assert 'href="/docs/reference/what-s-new"' in _article(page)
    assert f"{PATH})" in client.get("/llms.txt").text and f"{PATH})" in discovery.llms_txt()
    assert f"{PATH}</loc>" in client.get("/sitemap.xml").text


def test_no_banned_word_and_no_business_material(page):
    words = _prose(page)
    for pattern in BANNED:
        assert not re.search(pattern, words, flags=re.I if pattern not in (r"\bGA\b",) else 0), pattern
    assert not re.search(r"github\.com/Krusmaster/fabric-backend/pull/(?!\d+\")", _article(page))   # full PR links only


def test_a_switch_gated_item_says_off_by_default(page):
    md = next(x for x in pages.docs_pages() if x["path"] == PATH)["md"]
    lines = re.split(r"\n(?=- )", md)
    for switch in SWITCHES:
        line = [x for x in lines if switch in x][-1]                       # the oldest mention: the week it came
        said = "off by default that week, on by default since" if switch == "KRUSGRAPH_PLAIN_STATES" else "off by default; an operator turns it on"   # APPDL1
        assert said in " ".join(line.split()), switch
    # the refresh token line is about /mcp/connect, which the docs name only with client registration on (test_site.py)
    raw = (pages.HERE / "page_templates" / "DOCS.md").read_text(encoding="utf-8")
    raw = raw[raw.index("### What's new, week by week"):raw.index("## Support")]
    token = re.search(r"\{\{#IF CLIENT_REGISTRATION\}\}(- For a client that signs in at `/mcp/connect`.*?)\{\{/IF\}\}", raw, re.S).group(1)
    assert "off by default; an operator turns it on" in " ".join(token.split())
    assert "at most 90 days" in token and "sweep" in token


def test_the_token_line_shows_only_with_client_registration_on(client, page):
    on = bool(__import__("os").environ.get("KRUSGRAPH_CLIENT_REGISTRATION"))
    words = " ".join(_article(page).split())
    assert ("/mcp/connect" in words) is on and ("at most 90 days" in words) is on
    assert "held in memory only" in words
    assert not re.search(r"(?<![\w/.])/app(?=[/\"'?#\s<)]|$)", words)           # the app is linked from its places only (AP1)


def test_the_token_line_matches_the_code():
    from fabric_backend import registration
    assert registration.FAMILY_TTL // 86400 == 90


def test_it_reuses_two_sketches_at_most(page):
    figs = re.findall(r'<figure class="hs-figure" id="([^"]+)">', _article(page))
    assert figs == ["worked-example-tables", "worked-example-doubled-total"]   # no Microsoft icon here: ICON1 keeps those on two pages
