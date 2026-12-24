"""SR1 (11 December 2026): two docs pages under How it works, asked for by the founder.

"SAP business rules: where they live and what Krusgraph checks" (/docs/concepts/sap-business-rules): seven layers, the
status of each (built, designed and not built, not done), and that nothing was run on a real SAP system.
"Krusgraph as a tree" (/docs/concepts/krusgraph-as-a-tree): the founder's picture as an inline SVG in the site's colour
tokens, with what makes the tree grow said truthfully: sources added, decisions accepted, rules and packs in releases;
never that Krusgraph learns by itself."""
import codecs as _codecs
import re
from html import unescape

import pytest
from starlette.testclient import TestClient

from fabric_backend import discovery, pages, server, tree_figure

def _r(s: str) -> str:
    """Names kept out of the public text: stored in rot13, checked in plain form."""
    return _codecs.decode(s, "rot13")


SAP = "/docs/concepts/sap-business-rules"
SAP_TITLE = "SAP business rules: where they live and what Krusgraph checks"
TREE = "/docs/concepts/krusgraph-as-a-tree"
TREE_TITLE = "Krusgraph as a tree"


@pytest.fixture
def site(monkeypatch):
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    with TestClient(server.build_app()) as c:
        yield c


def _article(page: str) -> str:
    return page[page.index('<article class="prose docs">'):page.index("</article>")]


def _plain(html: str) -> str:
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", html))).strip()


def _body(site, path: str) -> str:
    art = re.sub(r'<nav class="(crumbs|docs-pager|docs-children)".*?</nav>', "", _article(site.get(path).text), flags=re.S)
    return _plain(art)


@pytest.mark.parametrize("path,title", [(SAP, SAP_TITLE), (TREE, TREE_TITLE)])
def test_the_pages_are_served_listed_and_have_markdown_twins(site, path, title):
    r = site.get(path)
    assert r.status_code == 200 and f"<title>{title} — Krusgraph docs</title>" in r.text
    assert path in discovery.sitemap_paths()
    assert f'href="{path}"' in r.text.split("<article")[0]                       # in the docs menu
    assert f'href="{path}"' in _article(site.get("/docs/concepts").text)         # and on its group page
    assert f'href="{path}"' in _article(site.get("/docs/reference/what-s-new").text)
    md = site.get(path + ".md")
    assert md.status_code == 200 and "{{" not in md.text and title in md.text


def test_where_the_pages_sit():
    paths = [p["path"] for p in pages.docs_pages()]
    assert paths.index(SAP) == paths.index("/docs/concepts/sap-on-fabric") + 1
    assert paths.index(TREE) == paths.index("/docs/concepts/sources") - 1
    # the SAP page has a short address of its own, so a reworded title keeps it
    assert pages.DOCS_PAGE_PATHS["sap-business-rules-where-they-live-and-what-krusgraph-checks"] == SAP


def test_sap_on_fabric_links_to_the_layers(site):
    assert f'href="{SAP}"' in _article(site.get("/docs/concepts/sap-on-fabric").text)


def test_the_sap_page_gives_every_layer_a_status(site):
    art = _article(site.get(SAP).text)
    rows = re.findall(r"<tr>(.*?)</tr>", art[art.index("<table>"):art.index("</table>")], flags=re.S)[1:]
    assert len(rows) == 7
    layers = [_plain(re.findall(r"<td>(.*?)</td>", r, flags=re.S)[0]) for r in rows]
    assert layers == ["1. Data Dictionary", "2. Customizing", "3. Status and release",
                      "4. Transaction data across the process", "5. ABAP code", "6. SAP BW", "7. What people know"]
    status = {l.split(".")[0]: _plain(re.findall(r"<td>(.*?)</td>", r, flags=re.S)[3]) for l, r in zip(layers, rows)}
    assert status["2"].startswith("Four tables built") and "tested on synthetic data" in status["2"]   # SR4
    assert status["1"].startswith("Keys, foreign keys, field texts and fixed values built, tested on synthetic data")   # SR2, SR4
    assert status["4"].startswith("Built, tested on synthetic data") and "flow from step to step included" in status["4"]   # SR3
    assert "does not read code" in status["5"] and "does not parse BW" in status["6"]


def test_the_sap_page_claims_nothing_beyond_the_code(site):
    body = _body(site, SAP)
    assert "Nothing on this page has been run on a real SAP system." in body
    for said in ("Designed, not built", "None of it is built, and no date is set.", "It does not read ABAP code.",
                 "It does not parse SAP BW.", "It does not connect to an SAP system.",
                 "It does not infer business rules with an AI model.", "declared, counted, accepted by a person",
                 "gives no licensing advice", "The file format is not decided.",
                 "Matches SAP's standard data dictionary; not checked in a system", "that SAP S/4HANA uses the same values is not verified",
                 "not affiliated with, endorsed by or sponsored by SAP or Microsoft"):
        assert said in body, said
    # what the page calls built is in the code: the pack's document flow links are filtered, and the declared readers exist
    from fabric_backend import csn, dataverse_meta, ddic
    assert ddic.PROVENANCE == "declared by the SAP Data Dictionary, not counted"
    assert ddic.STANDARD_DICTIONARY_NAMES and not ddic.NOT_CHECKED                                         # SRN
    from fabric_backend import sap_terms
    assert sap_terms.STANDARD_DICTIONARY_NAMES and not sap_terms.NOT_CHECKED                               # SRN
    assert sap_terms.PROVENANCE.startswith("declared")                                                    # SR4
    assert dataverse_meta.PROVENANCE == "declared by Dataverse metadata, not counted" and csn.__doc__
    import json
    o2c = json.loads((pages.HERE / "packs" / "sap" / "order_to_cash.json").read_text(encoding="utf-8"))
    flow = [r for r in o2c["relationships"] if r["source"] == "VBFA"]
    assert flow and all(r.get("condition") for r in flow)
    tables = {t["name"] for t in o2c["tables"]}
    assert {"VBAK", "VBAP", "LIKP", "LIPS", "VBRK", "VBRP", "VBFA", "T001", "TVKO"} <= tables
    # the names the page says the pack does not carry are indeed not in it, and no module reads them
    packs = " ".join(p.read_text(encoding="utf-8") for p in (pages.HERE / "packs" / "sap").glob("*.json"))
    for name in ("DD03L", "DD08L", "DD04T", "TVAK", "TVAP", "JEST", "TJ30"):
        assert f'"name": "{name}"' not in packs, name


PUBLIC_NEVER = ("the only", "everything you need", "solution for everything", "teknikneutral", "technology-neutral", "proven",
                "integrated with", "works with", "partner", "certified", "generally available", "gets smarter", "self-learning",
                "self learning", "evolves", "learns by itself", "steady stream", _r("pvedy"), _r("gurbonyq"), _r("obneqf ba sver"),
                "in minutes", "in weeks", "faster", "saves", "saving")


@pytest.mark.parametrize("path", [SAP, TREE])
def test_no_claim_the_rules_ban(site, path):
    low = (_body(site, path) + " " + site.get(path + ".md").text).lower()
    for phrase in PUBLIC_NEVER:
        assert phrase not in low, (path, phrase)


def test_the_tree_page_says_how_it_grows_truthfully(site):
    body = _body(site, TREE)
    assert "Krusgraph grows with each source you add and each decision you accept." in body
    assert "none of them happens by itself" in body
    assert ("Krusgraph does not learn from your data, and it uses no AI model to infer keys, links or business rules. "
            "The same tables and the same decisions give the same plan.") in body
    assert "It does not connect to a source system and moves no rows." in body
    assert "The plan and the check work without a list of requirements." in body
    for part in ("Sunlight: the requirements.", "Leaves and branches: what is built and used.", "Trunk: the checked plan.",
                 "Roots: the sources."):
        assert part in body, part
    md = site.get(TREE + ".md").text
    assert "**Trunk: the checked plan.**" in md and "<svg" not in md          # the twin keeps the words, not the drawing


def test_the_tree_is_an_inline_svg_in_the_sites_tokens(site):
    art = _article(site.get(TREE).text)
    fig = art[art.index('<figure class="cx-fig kt-fig" id="krusgraph-tree">'):art.index("</figure>")]
    assert fig.count("<svg") == 2 and 'class="cx-wide"' in fig and 'class="cx-narrow"' in fig
    assert fig.count('role="img"') == 2 and "aria-label=" in fig
    for svg in (tree_figure.svg(), tree_figure.svg(narrow=True)):
        assert "<script" not in svg and "<image" not in svg and "style=" not in svg
        assert not re.search(r'(fill|stroke)="', svg) and "#" not in svg         # no colour in the drawing: site.css has them
        for name, _sub in tree_figure.LEAVES + tree_figure.ROOTS:
            assert f">{name}<" in svg, name
        assert f">{tree_figure.TRUNK[0]}<" in svg and f">{tree_figure.SUN[0]}<" in svg
        assert svg.count('class="kt-branch"') == len(tree_figure.LEAVES)
        assert svg.count('class="kt-rootline"') == len(tree_figure.ROOTS)
    wide, narrow = tree_figure.svg(), tree_figure.svg(narrow=True)
    assert 'viewBox="0 0 760 ' in wide and 'viewBox="0 0 380 ' in narrow
    css = (pages.STATIC_DIR / "site.css").read_text(encoding="utf-8")
    for rule in (".kt-leaf rect{fill:var(--sage-soft)", ".kt-root rect{fill:var(--lav-soft)", ".kt-trunk rect{fill:var(--card)",
                 ".kt-sun circle{fill:var(--mustard)"):
        assert rule in css, rule
    assert not re.search(r"\.kt-[^{]*\{[^}]*#[0-9A-Fa-f]{3,6}", css)             # tokens only, so dark mode follows


def test_nothing_in_the_drawing_is_wider_than_its_pill():
    """Text that would run out of a pill at the font sizes used (Nunito is about 0.6 em a character in bold)."""
    for narrow, pw, fs in ((False, 224, (15, 12.5)), (True, 180, (13, 11.5))):
        for name, sub in tree_figure.LEAVES + tree_figure.ROOTS:
            assert len(name) * fs[0] * 0.6 <= pw - 8, (narrow, name)
            assert len(sub) * fs[1] * 0.56 <= pw - 8, (narrow, sub)
