"""BLOG1 (22 December 2026): the blog as a folder of Markdown posts with front matter (page_templates/blog/<slug>.md).

Every post in the folder is listed newest first on /blog, served at /blog/<slug> with its own title, meta description,
canonical address, Open Graph and Twitter tags and JSON-LD BlogPosting, served as Markdown at <path>.md (the body, without
the front matter), in the Atom feed at /blog/feed.xml, the sitemap and llms.txt. Each post passes the claims rules of
public text, each image is one of our own files under /static/ with alt text, and the images the round added stay small.
"""
import html as _html
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from starlette.testclient import TestClient

import codecs as _codecs


def _r(s: str) -> str:
    """Names kept out of the public text: stored in rot13, checked in plain form."""
    return _codecs.decode(s, "rot13")


from fabric_backend import pages, server

BLOG = Path(pages.__file__).parent / "page_templates" / "blog"
SLUGS = sorted(p.stem for p in BLOG.glob("*.md"))
ATOM = "{http://www.w3.org/2005/Atom}"

# The words the round rules ban in public text (ROUND-RULES, the BLOG1 brief), as regexes over a post's prose.
BANNED = [r"\bproven\b", r"integrated with", r"\bworks with\b", r"\bpartners?\b(?! program)", r"\bcertified\b", r"\bGA\b",
          r"generally available", r"\bvalidated\b", r"\bthe only\b", r"\bseamless(ly)?\b", r"one-click", r"self-learning",
          r"stores nothing", r"\bverified\b", r"\bofficial\b", r"\bmakers?\b", r"\bendorsed\b", r"hallucinat\w*",
          r"\bsafer\b", r"together with", r"nothing leaves Fabric", r"never reads rows",
          # time, speed and saving claims
          r"\bfaster\b", r"\bquicker\b", r"\bsaves?\b(?! it)", r"\bsavings?\b", r"\bcosts?\b", r"\bin (?:seconds|minutes)\b",
          r"\b\d+\s?(?:x|times) faster\b", r"\bhours? of work\b", r"\bdays? of work\b", r"\binstantly\b",
          # prices
          r"(?:€|\$|£)\s?\d", r"\b\d[\d  ,.]*\s?(?:€|EUR|USD|SEK|CHF|kr\b|kronor)", r"\bper (?:month|user|seat)\b"]
NAMES = [_r("obneqf ba sver"), _r("pvedy"), _r("gurbonyq"), _r("fnaqivx"), _r("tencuvsl"), _r("zvaqfghqvb")]
# The posts that were on the site before BLOG1 keep their reviewed text; their own SQL and SAP terms are checked by
# tests/test_blog.py and tests/test_d2_explainers.py.
# Uses in the reviewed posts that are not the claim the rule bans: (slug, banned regex, the phrase that makes it so).
ALLOW = [("sap-sales-tables-in-fabric", "together with", r"both together with MANDT"),       # docs_lint's ALLOW: plain English
         ("sap-sales-tables-in-fabric", r"\bverified\b", r"They were not verified against an SAP system"),   # a denial
         ("fabric-totals-double-after-join", r"\bthe only\b", r"The only visible clue is the row count")]   # a description of the symptom
REVIEWED = {"fabric-totals-double-after-join", "sap-sales-tables-in-fabric", "sap-tables-to-power-bi-report"}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    monkeypatch.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    monkeypatch.setenv("CONTACT_EMAIL", "hello@krusgraph.test")
    with TestClient(server.build_app()) as c:
        yield c


def _json_ld(text: str) -> list[dict]:
    return [json.loads(b) for b in re.findall(r'<script type="application/ld\+json">(.*?)</script>', text, re.S)]


def _meta(page: str, attr: str, name: str) -> str | None:
    m = re.search(rf'<meta {attr}="{re.escape(name)}" content="([^"]*)">', page)
    return _html.unescape(m.group(1)) if m else None


def _prose(md: str) -> str:
    """A post's text without code blocks, inline code and link targets: what a reader reads as sentences."""
    md = re.sub(r"```.*?```", " ", md, flags=re.S)
    md = re.sub(r"`[^`]*`", " ", md)
    md = re.sub(r"\]\([^)]*\)", "]", md)
    return md


# ------------------------------------------------------------------ the folder -----------------------------------------

def test_every_file_in_the_folder_is_a_post_with_complete_front_matter():
    assert len(SLUGS) >= 10 and [x["slug"] for x in pages.BLOG_POSTS] != []
    assert sorted(x["slug"] for x in pages.BLOG_POSTS) == SLUGS
    for slug in SLUGS:
        meta, body = pages.blog_split((BLOG / f"{slug}.md").read_text(encoding="utf-8"))
        assert re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug), slug
        assert set(meta) <= set(pages.BLOG_FIELDS) and all(meta.get(k) for k in pages.BLOG_REQUIRED), slug
        assert re.fullmatch(r"2026-(1[0-2])-\d{2}", meta["date"]) and meta["date"] <= "2026-12-22", slug
        assert 50 <= len(meta["description"]) < 160, slug
        assert body.splitlines()[0] == "# " + meta["title"], slug                    # the page's h1 is the title
        assert meta["tags"] and all(t == t.strip() and t for t in meta["tags"]), slug


def test_front_matter_is_read_strictly():
    with pytest.raises(ValueError):
        pages.blog_split("# No front matter\n")
    with pytest.raises(ValueError):
        pages.blog_split("---\ntitle: x\nauthor: someone\n---\n# x\n")         # an unknown field is refused
    meta, body = pages.blog_split('---\ntitle: "A: B"\ndate: 2026-12-22\ntags: a, b\n---\n# A: B\n')
    assert meta["title"] == "A: B" and meta["tags"] == ["a", "b"] and body == "# A: B\n"


# ------------------------------------------------------------------ /blog ----------------------------------------------

def test_the_index_lists_every_post_newest_first(client):
    page = client.get("/blog").text
    main = page[page.index("<main"):page.index("</main>")]
    shown = re.findall(r'<h2><a href="/blog/([a-z0-9-]+)">', main)
    assert sorted(shown) == SLUGS
    dates = [pages.blog_post(s)["date"] for s in shown]
    assert dates == sorted(dates, reverse=True)
    assert '<link rel="alternate" type="application/atom+xml" href="/blog/feed.xml" title="Krusgraph blog">' in page
    for img in re.findall(r'<div class="blog-thumb">(<img [^>]+>)</div>', main):     # decorative: the title says it
        assert 'alt=""' in img and 'loading="lazy"' in img


def test_nav_and_footer_link_the_blog_on_every_post(client):
    for slug in SLUGS[:3] + ["/blog"]:
        path = slug if slug.startswith("/") else "/blog/" + slug
        page = client.get(path).text
        header = page[page.index('<nav id="site-nav"'):page.index("</nav>", page.index('<nav id="site-nav"'))]
        footer = page.split('<footer class="site-footer">')[1]
        assert '<a href="/blog" aria-current=page>Blog</a>' in header, path
        assert '<a href="/blog">Blog</a>' in footer, path


# ------------------------------------------------------------------ a post's page --------------------------------------

@pytest.mark.parametrize("slug", SLUGS)
def test_post_head_has_title_description_canonical_og_twitter_and_blogposting(client, slug):
    post = pages.blog_post(slug)
    r = client.get("/blog/" + slug)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    page, url = r.text, "https://krusgraph.test/blog/" + slug
    title = post["title"] + " — Krusgraph blog"
    assert _html.unescape(re.search(r"<title>(.*?)</title>", page).group(1)) == title
    assert _meta(page, "name", "description") == post["description"]
    assert f'<link rel="canonical" href="{url}">' in page
    assert _meta(page, "property", "og:type") == "article" and _meta(page, "property", "og:url") == url
    assert _meta(page, "property", "og:title") == title == _meta(page, "name", "twitter:title")
    assert _meta(page, "property", "og:description") == post["description"] == _meta(page, "name", "twitter:description")
    assert _meta(page, "name", "twitter:card") == "summary_large_image"
    assert _meta(page, "property", "article:published_time") == post["date"]
    assert [_html.unescape(t) for t in re.findall(r'<meta property="article:tag" content="([^"]*)">', page)] == post["tags"]
    og = _meta(page, "property", "og:image")
    if post["image"].endswith((".webp", ".png")):
        assert og == "https://krusgraph.test" + post["image"] == _meta(page, "name", "twitter:image")
        assert _meta(page, "property", "og:image:alt") == post["image_alt"] == _meta(page, "name", "twitter:image:alt")
    else:
        assert og == "https://krusgraph.test/static/og.png"                          # SVG or none: the site's own card
    blocks = _json_ld(page)
    art = next(b for b in blocks if b["@type"] == "BlogPosting")
    assert art["headline"] == post["title"] and art["description"] == post["description"]
    assert art["datePublished"] == post["date"] and art["url"] == url == art["mainEntityOfPage"]
    assert art["author"]["name"] == pages.BLOG_AUTHOR and art["publisher"]["name"] == pages.BLOG_PUBLISHER
    assert art["keywords"] == ", ".join(post["tags"])
    assert art.get("image") == ("https://krusgraph.test" + post["image"] if post["image"] else None)
    assert ("FAQPage" in [b["@type"] for b in blocks]) == bool(post["faq"])
    assert f'<link rel="alternate" type="text/markdown" href="/blog/{slug}.md"' in page


@pytest.mark.parametrize("slug", SLUGS)
def test_markdown_twin_is_the_body_without_front_matter(client, slug):
    r = client.get(f"/blog/{slug}.md")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/markdown")
    assert r.text == pages.blog_md(slug) and not r.text.startswith("---") and r.text.startswith("# ")


def test_unknown_posts_are_404(client):
    for path in ("/blog/no-such-post", "/blog/no-such-post.md", "/blog/BLOG-fabric-totals-double-after-join",
                 "/blog/feed"):
        assert client.get(path).status_code == 404, path


# ------------------------------------------------------------------ images ---------------------------------------------

def _images(slug: str) -> list[tuple[str, str]]:
    """(src, alt) of the header image and of every image line in the body."""
    post = pages.blog_post(slug)
    out = [(post["image"], post["image_alt"])] if post["image"] else []
    out += [(m.group(2), m.group(1)) for m in (pages._BLOG_IMAGE.match(ln.strip()) for ln in post["md"].splitlines()) if m]
    return out


@pytest.mark.parametrize("slug", SLUGS)
def test_each_image_is_our_own_file_with_alt_text_on_the_page(client, slug):
    page = client.get("/blog/" + slug).text
    article = page[page.index("<article"):page.index("</article>")]
    for src, alt in _images(slug):
        assert src.startswith("/static/") and pages.static_file(src[len("/static/"):]) is not None, src
        assert len(alt) >= 30 and not alt.lower().startswith(("image of", "picture of")), (slug, alt)
        assert client.get(src).status_code == 200, src
        assert f'<img src="{src}" alt="{_html.escape(alt)}"' in article, src
    for img in re.findall(r"<img [^>]+>", article):                                  # no image without alt or size
        assert re.search(r'alt="[^"]+"', img) and re.search(r'width="\d+" height="\d+"', img), img
        assert re.search(r'src="/static/', img), img                                   # nothing from another host
    assert not re.search(r'src="(?:https?:)?//', article)


def test_some_posts_have_images_and_the_added_images_stay_small():
    with_image = [s for s in SLUGS if _images(s)]
    assert len(with_image) >= len(SLUGS) // 2
    added = sorted((pages.STATIC_DIR / "blog").glob("*"))
    assert added and all(p.suffix in {".webp", ".png"} for p in added)
    assert sum(p.stat().st_size for p in added) < 3 * 1024 * 1024
    assert all(pages._image_size("/static/blog/" + p.name) for p in added)


def test_csp_is_unchanged_on_the_blog(client):
    for path in ("/blog", "/blog/" + SLUGS[0]):
        csp = client.get(path).headers["content-security-policy"]
        assert "img-src 'self' data:;" in csp and "default-src 'self';" in csp and "http" not in csp


# ------------------------------------------------------------------ claims ---------------------------------------------

@pytest.mark.parametrize("slug", SLUGS)
def test_every_post_passes_the_claims_rules(slug):
    md = pages.blog_md(slug)
    meta = pages.blog_split((BLOG / f"{slug}.md").read_text(encoding="utf-8"))[0]
    text = _prose(md) + "\n" + "\n".join(str(v) for k, v in meta.items() if k != "tags") + "\n" + " ".join(meta["tags"])
    low = text.lower()
    found = [b for b in BANNED if re.search(b, text, flags=0 if b == r"\bGA\b" else re.I)]
    found = [b for b in found if not any(slug == s and b == w and re.search(why, text) for s, w, why in ALLOW)]
    assert not found, (slug, found)
    assert not [n for n in NAMES if n in low], slug
    from test_site import SALES
    assert not [w for w in SALES if w in low], slug


@pytest.mark.parametrize("slug", sorted(set(SLUGS) - REVIEWED))
def test_new_posts_say_status_and_independence(slug):
    md = pages.blog_md(slug)
    assert "independent and not a Microsoft product" in " ".join(md.split()), slug
    assert "/app" not in md or "closed test" in md, slug                              # /app stays closed by default


# ------------------------------------------------------------------ feed, sitemap, llms.txt -----------------------------

def test_feed_is_atom_with_every_post_newest_first(client):
    r = client.get("/blog/feed.xml")
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/atom+xml")
    root = ET.fromstring(r.content)
    assert root.tag == ATOM + "feed" and root.find(ATOM + "title").text == "Krusgraph blog"
    assert root.find(f"{ATOM}link[@rel='self']").get("href") == "https://krusgraph.test/blog/feed.xml"
    entries = root.findall(ATOM + "entry")
    assert [e.find(ATOM + "id").text for e in entries] == ["https://krusgraph.test/blog/" + x["slug"] for x in pages.BLOG_POSTS]
    assert root.find(ATOM + "updated").text == pages.BLOG_POSTS[0]["date"] + "T00:00:00Z"
    for e, meta in zip(entries, pages.BLOG_POSTS):
        assert e.find(ATOM + "title").text == meta["title"] and e.find(ATOM + "summary").text == meta["description"]
        assert e.find(ATOM + "published").text.startswith(meta["date"])
        assert [c.get("term") for c in e.findall(ATOM + "category")] == meta["tags"]


def test_sitemap_and_llms_list_every_post(client):
    sm = client.get("/sitemap.xml").text
    for x in pages.BLOG_POSTS:
        assert f"<url><loc>https://krusgraph.test/blog/{x['slug']}</loc><lastmod>{x['date']}</lastmod></url>" in sm
    assert f"<url><loc>https://krusgraph.test/blog</loc><lastmod>{pages.BLOG_POSTS[0]['date']}</lastmod></url>" in sm
    assert "/blog/feed.xml" not in sm
    llms = client.get("/llms.txt").text
    for x in pages.BLOG_POSTS:
        assert f"https://krusgraph.test/blog/{x['slug']}.md" in llms
    full = client.get("/llms-full.txt").text
    assert all(pages.blog_md(x["slug"]).strip() in full for x in pages.BLOG_POSTS)


def test_the_docs_lint_reads_the_posts():
    import sys
    sys.path.insert(0, str(Path(pages.__file__).parent.parent / "tools"))
    import docs_lint
    files = {p.name for p in docs_lint.site_files() if p.parent.name == "blog"}
    assert files == {s + ".md" for s in SLUGS}
