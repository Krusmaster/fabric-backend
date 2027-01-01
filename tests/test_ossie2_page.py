"""OSSIE2 (29 December 2026): the docs page "Ossie and Krusgraph" (/docs/build-from-a-plan/ossie-and-krusgraph).

The example's answers are the check's and the export's own, on made-up rows (fabric_backend/ossie_page.py). Pinned here:
the answers, every number in the page and the figure, the words the page may not use while the converter's pull request
is open, and that the status stands in one place in the source."""
import hashlib
import re
from html import unescape
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from fabric_backend import ossie_page as P, server
from fabric_backend.dax_types import function_for
from fabric_backend.pages import docs_pages

ROOT = Path(__file__).parent.parent
PATH = "/docs/build-from-a-plan/ossie-and-krusgraph"


@pytest.fixture(scope="module")
def site():
    mp = pytest.MonkeyPatch()
    mp.setenv("PRODUCT_NAME", "Krusgraph")
    mp.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    with TestClient(server.build_app()) as c:
        yield c
    mp.undo()


def _article(site) -> str:
    page = site.get(PATH).text
    art = page[page.index('<article class="prose docs">'):page.index("</article>")]
    return re.sub(r'<nav class="(crumbs|docs-pager|docs-children)".*?</nav>', "", art, flags=re.S)


def _text(art: str) -> str:
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", art)))


def test_the_example_is_the_checks_own_answer():
    a = P.run()["check"]
    assert {r["link"]: (r["result"], r["rows_with_value"], r["orphans"]) for r in a["links"]} == {
        "orders_to_customers": ("does not hold", 3, 1), "lines_to_orders": ("holds", 3, 0), "lines_to_products": ("holds", 3, 0)}
    assert "orders_to_campaigns" in {i["name"] for i in a["not_read"]["items"]}
    assert [x["metric"] for x in a["metrics"]["no_dax_equivalent"]] == ["paid orders"]
    md = next(x["md"] for x in docs_pages() if x["path"] == PATH)
    for part in (P.view_md(), P.links_md(), P.metrics_md(), P.file_md(), a["result"]):
        assert part in md
    assert "1 orphans (fails)" in P.file_md() and P.file_md().count("- name: ") == 1


def test_the_figure_has_a_wide_and_a_narrow_drawing_with_the_same_text_and_the_examples_counts(site):
    art = _article(site)
    svgs = re.findall(r'<svg class="cx-svg cx-svg-fit" viewBox="0 0 (\d+) \d+"[^>]*role="img" aria-label="([^"]+)">(.*?)</svg>', art, re.S)
    assert len(svgs) == 2 and int(svgs[1][0]) <= 360 and svgs[0][1] == svgs[1][1]
    for _w, said, body in svgs:
        assert "holds, 2 links; does not hold, 1 link; not understood, 1 link" in said and "The way back" in said
        words = re.findall(r">([^<>]+)</text>", body)
        assert "Ossie file" in words and "Krusgraph" in words and words.count("1 link") == 2 and words.count("2 links") == 1
        assert "<image" not in body                                        # no logo
    ids = re.findall(r'<marker id="([^"]+)"', art)
    assert len(ids) == len(set(ids)) == 2


def test_the_status_of_the_converter_is_said_once_and_no_more_than_is_so(site):
    art = _article(site)
    text = _text(art)
    assert text.count("approved in review") == 1 and "under review" not in text and text.count("What we have submitted") == 1
    assert f'href="{P.PULL_REQUEST}"' in art and "approved in review and is still open" in text
    assert "independent of the Apache Software Foundation" in text
    assert text.index("What we have submitted") < text.index("How it works")
    assert "Ossie (incubating)" in text[:text.index("What we have submitted")]
    for banned in (r"contributor", r"\bcontributed\b", r"\baccepted\b", r"part of (?:Apache )?Ossie", r"\bmember\b", r"\bmerged\b", r"\bofficial", r"\bcertified\b",
                   r"\bendorsed\b", r"\bpartners?\b", r"\bintegrated with\b", r"\bproven\b", r"\bvalidated\b", r"\bverified\b", r"\breviewer\b",
                   r"\bnot (?:yet )?(?:tried|read|run|verified|tested)\b"):
        assert not re.search(banned, text, re.I), banned
    # one place in the source: the sentence and the pull request's address are in ossie_page.py only
    holders = [p for d in ("fabric_backend", "docs") for p in (ROOT / d).rglob("*") if p.suffix in (".py", ".md", ".html", ".js")
               and "ossie-converters/pull/" in p.read_text(encoding="utf-8")]
    assert holders == [ROOT / "fabric_backend" / "ossie_page.py"]


def test_the_logo_is_shown_once_by_itself_unmodified_and_with_its_attribution(site):
    art = _article(site)
    assert art.count(P.LOGO) == 1 and "<img" not in art.replace(art[art.index("<img"):art.index(">", art.index("<img"))], "")
    assert re.search(r'<p class="ossie-logo"><a href="https://ossie\.apache\.org/"[^>]*><img src="[^"]+" alt="Apache Ossie \(incubating\)"', art)
    r = site.get(P.LOGO)
    assert r.status_code == 200 and r.headers["content-type"].startswith("image/svg+xml")
    assert hashlib.sha256(r.content).hexdigest() == "4cce5bd1a546c02c952ab850da57697a488a99b3771987265c04e0902fce44d6"
    text = _text(art)
    assert ("Apache, Apache Ossie, Ossie and the Ossie logo are either registered trademarks or trademarks of the Apache Software Foundation "
            "in the United States and/or other countries.") in text and "independent of the Apache Software Foundation, which does not endorse it" in text
    for path in ["/", "/docs", "/pricing"] + [x["path"] for x in docs_pages() if x["path"] != PATH]:
        assert "ossie-logo" not in site.get(path).text, path


def test_the_table_of_types_is_the_codes_own_rule(site):
    text = _text(_article(site))
    assert function_for("COUNT", False, "bit") == ("COUNTA", None) and function_for("COUNT", False, None) == ("COUNTA", None)
    for fn in ("MIN", "MAX"):
        assert function_for(fn, False, "bit")[0] is None and function_for(fn, False, "date")[0] == fn
    assert function_for("AVG", False, "varchar(5)")[0] is None and function_for("AVG", False, "int")[0] == "AVERAGE"
    assert "COUNT TRUE/FALSE, or a type that is not known COUNTA" in text
    assert "MIN, MAX TRUE/FALSE left out and reported" in text
    art = _article(site)
    for page in ("count", "counta", "min", "max"):
        assert f"https://learn.microsoft.com/en-us/dax/{page}-function-dax" in art


def test_the_page_is_in_the_menu_and_linked_where_the_docs_introduce_ossie(site):
    assert f'href="{PATH}"' in site.get("/docs").text
    assert f"<loc>https://krusgraph.test{PATH}</loc>" in site.get("/sitemap.xml").text
    md = next(x["md"] for x in docs_pages() if "#### Portability: no lock-in to one platform" in x["md"] or "Portability: no lock-in" in x["md"])
    assert f"{PATH}#what-we-have-submitted" in md and 'id="what-we-have-submitted"' in _article(site)
    for name in ("OSSIE.md", "SEMANTIC-VIEWS.md"):
        assert f"https://krusgraph.com{PATH}" in (ROOT / "docs" / name).read_text(encoding="utf-8"), name
