"""ARCH1 (2) (21 December 2026): the docs diagram "What the app reads and builds" on the Architecture page, with
Microsoft's Fabric item icons (fabric_backend/fabric_diagram.py, static/fabric-icons/).

Microsoft's terms allow the icons in architecture diagrams and documentation, each with its item name, unchanged, and
never for another product. So: the docs page renders the diagram; every Microsoft icon has its item's name beside it;
the credit line and the independence line are there; Krusgraph is drawn with its own mark; the files are byte for byte
the package's (the manifest's SHA-256); and no other page of the site shows them."""
import codecs as _codecs
from tests.changelog_text import changelog_text
import hashlib
import html as _html
import json
import re
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from fabric_backend import fabric_diagram as fd
from fabric_backend import guided_build, pages, server
from fabric_backend import tool_status as ts

def _r(s: str) -> str:
    """Names kept out of the public text: stored in rot13, checked in plain form."""
    return _codecs.decode(s, "rot13")


ROOT = Path(__file__).resolve().parents[1]
ICONS = ROOT / "fabric_backend" / "static" / "fabric-icons"
PATH = "/docs/hosting-and-permissions/architecture"
BANNED = ("fast", "faster", "quick", "quickly", "time savings", "saves", "proven", "seamless", "one-click", "one click",
          "integrated with", "works with", "partner", "certified", "ga", "generally available", "validated by microsoft",
          "official", "the only", "lovable")


@pytest.fixture(scope="module")
def client():
    mp = pytest.MonkeyPatch()
    mp.setenv("PRODUCT_NAME", "Krusgraph")
    mp.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    with TestClient(server.build_app()) as c:
        yield c
    mp.undo()


def _figure(html: str) -> str:
    m = re.search(r'<figure class="fa-fig" id="fabric-diagram".*?</figure>', html, re.S)
    assert m, "the diagram is not on the page"
    return m.group(0)


def _plain(s: str) -> str:
    return _html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s))).strip()


def _manifest() -> dict:
    return json.loads((ICONS / "manifest.json").read_text(encoding="utf-8"))


def test_the_docs_page_renders_the_diagram_under_its_own_heading(client):
    r = client.get(PATH)
    assert r.status_code == 200
    assert '<h2 id="what-the-app-reads-and-builds">What the app reads and builds</h2>' in r.text
    assert r.text.index('id="what-the-app-reads-and-builds"') < r.text.index('id="fabric-diagram"')
    assert r.text.index('id="cx-arch1"') < r.text.index('id="fabric-diagram"')        # after the page's first picture
    fig = _figure(r.text)
    for lane in ("Your Fabric workspace: the sources", "Krusgraph", "Built in your Fabric workspace", "Ways to use it"):
        assert f">{lane}</" in fig, lane
    assert 'aria-labelledby="fabric-diagram-cap"' in fig and 'id="fabric-diagram-cap"' in fig
    assert "<svg" not in fig and "style=" not in fig                      # the icons are files; the look is site.css's
    assert "Segoe" not in fig


def test_every_microsoft_icon_has_its_item_name_beside_it(client):
    fig = _figure(client.get(PATH).text)
    files = _manifest()["files"]
    items = re.findall(r'<li class="fa-item">(.*?)</li>', fig, re.S)
    seen = set()
    for it in items:
        name = re.search(r'<span class="fa-name">(.*?)</span>', it).group(1)
        img = re.search(r'<img class="fa-ic" src="/static/fabric-icons/([a-z0-9_]+\.svg)" width="48" height="48" alt=""', it)
        if img:
            assert files[img.group(1)]["label"] == name, (img.group(1), name)      # the icon's own item name, right beside it
            assert it.index("<img") < it.index("fa-name")
            seen.add(img.group(1))
        else:
            assert name == "API for GraphQL" and "<img" not in it                 # the package has no icon for it
    assert seen == set(files) == set(fd.icons_used())                              # every stored icon is used, and labelled
    # no Microsoft icon anywhere in the figure outside a labelled item
    assert len(re.findall(r"/static/fabric-icons/", fig)) == sum("fabric-icons" in it for it in items)
    assert len(re.findall(r"<img\b", fig)) == sum("<img" in it for it in items) + 1            # plus Krusgraph's own mark


def test_the_labels_come_from_the_code(client):
    text = _plain(_figure(client.get(PATH).text))
    for name, tested in ts.SOURCES:
        assert f"{name} {ts.source_word(tested)}" in text
    kinds = [k for k, _s in guided_build.OUTPUTS + guided_build.OUTPUTS_STUDIO]
    assert set(kinds) == set(fd.KIND)
    names = [n for n, _f, _r, _x in fd.built()]
    assert names == ["Notebook", "Notebook", "Pipeline", "Notebook", "Semantic model", "Report", "Data agent",
                     "API for GraphQL", "Ontology"]
    assert [n for n, _f, _r, x in fd.built() if x] == ["API for GraphQL", "Ontology"]     # the studio items
    fig = _figure(client.get(PATH).text)
    assert fig.count(f'<span class="fa-tag">{fd.TAG}</span>') == 2 and fd.EXPERIMENTAL in fd.words_md()
    for step in fd.STEPS:
        assert step in text
    assert "schema shortcuts. Nothing is copied." in text and "the product lakehouse" in text


def test_a_new_output_or_source_cannot_be_left_out(monkeypatch):
    monkeypatch.setattr(guided_build, "OUTPUTS", guided_build.OUTPUTS + (("something_new", "new"),))
    with pytest.raises(ValueError, match="something_new"):
        fd.built()
    monkeypatch.undo()
    monkeypatch.setattr(ts, "SOURCES", ts.SOURCES + (("Eventhouse", False),))
    with pytest.raises(ValueError, match="Eventhouse"):
        fd.sources()


def test_the_credit_and_terms_line_and_the_independence_line(client):
    fig = _figure(client.get(PATH).text)
    cap = _plain(re.search(r"<figcaption[^>]*>(.*?)</figcaption>", fig, re.S).group(1))
    assert "Fabric item icons © Microsoft, used unchanged under Microsoft's terms for architecture diagrams and documentation" in cap
    assert "not under this repository's MIT licence" in cap
    assert "Krusgraph is independent and not a Microsoft product" in cap and "does not endorse" in cap
    assert 'href="https://learn.microsoft.com/en-us/fabric/fundamentals/icons"' in fig
    md = client.get(PATH + ".md").text
    assert "**The same in words**" in md and "not under this repository's MIT licence" in md


def test_krusgraph_is_drawn_with_its_own_mark_and_no_microsoft_icon(client):
    fig = _figure(client.get(PATH).text)
    lane = re.search(r'<div class="fa-lane fa-kg">(.*?)</div>', fig, re.S).group(1)
    assert '<img class="fa-mark" src="/static/favicon.svg"' in lane and ">Krusgraph</span>" in lane
    assert "fabric-icons" not in lane and len(re.findall(r"<img\b", lane)) == 1
    mark = (ROOT / "fabric_backend" / "static" / "favicon.svg").read_bytes()
    assert client.get("/static/favicon.svg").content == mark
    assert hashlib.sha256(mark).hexdigest() not in {v["sha256"] for v in _manifest()["files"].values()}
    assert b"#F2735C" in mark and b"#9DB8A0" in mark and b"#A99AD8" in mark       # Krusgraph's three dots


def test_the_icon_files_are_byte_for_byte_the_packages(client):
    m = _manifest()
    assert m["package"] == "@fabric-msft/svg-icons" and re.fullmatch(r"\d+\.\d+\.\d+", m["version"])
    assert m["integrity"].startswith("sha512-") and m["terms"].startswith("https://learn.microsoft.com/")
    on_disk = sorted(p.name for p in ICONS.glob("*.svg"))
    assert on_disk == sorted(m["files"]) and len(on_disk) == 9
    assert sorted(p.name for p in ICONS.iterdir()) == sorted(on_disk + ["README.md", "manifest.json"])
    for name, entry in m["files"].items():
        data = (ICONS / name).read_bytes()
        assert hashlib.sha256(data).hexdigest() == entry["sha256"], name
        assert client.get(f"/static/fabric-icons/{name}").content == data      # served as stored
        assert re.fullmatch(r"[a-z_]+_48_item\.svg", name)
    readme = (ICONS / "README.md").read_text(encoding="utf-8")
    assert f"`{m['version']}`" in readme and "not covered by the `LICENSE` file" in readme
    assert "Microsoft permits the use of these icons in architectural diagrams, training materials, or documentation." in readme
    for name in m["files"]:
        assert f"`{name}`" in readme
    notices = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    assert "fabric_backend/static/fabric-icons/" in notices and f"@fabric-msft/svg-icons@{m['version']}" in notices
    assert '"static/fabric-icons/*"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")


def test_the_diagram_is_on_no_other_page(client):
    paths = {"/", "/start", "/pricing", "/use-cases", "/it", "/sv", "/de", "/ch", "/dk", "/docs", "/docs.md", "/llms.txt",
             "/sitemap.xml"}
    paths |= {u for u in re.findall(r"<loc>https?://[^/]+(/[^<]*)</loc>", client.get("/sitemap.xml").text)}
    paths |= {x["path"] for x in pages.docs_pages()}
    paths.discard(PATH)
    assert len(paths) > 100
    for p in sorted(paths):
        r = client.get(p)
        if r.status_code != 200:
            continue
        assert "fabric-icons" not in r.text and 'id="fabric-diagram"' not in r.text, p
    assert "fabric-icons" in client.get(PATH).text
    # and no template, script or stylesheet of the site names the folder; only the diagram's module does
    for f in list((ROOT / "fabric_backend").glob("*.py")) + list((ROOT / "fabric_backend" / "static").glob("*.js")) \
            + list((ROOT / "fabric_backend" / "page_templates").iterdir()):
        if f.name != "fabric_diagram.py" and f.is_file():
            assert "fabric-icons" not in f.read_text(encoding="utf-8", errors="replace"), f.name


def test_no_claim_the_site_does_not_make_and_no_names(client):
    for body in (_plain(_figure(client.get(PATH).text)), fd.words_md(), (ICONS / "README.md").read_text(encoding="utf-8")):
        low = body.lower()
        for word in BANNED:
            assert not re.search(rf"\b{re.escape(word)}\b", low), word
        assert _r("Thfgni") not in body and not re.search(r"\b(SEK|EUR|USD|kr)\b|[$€]", body)


def test_changelog_has_the_round():
    assert "- Round ARCH1 (2): **" in changelog_text().split("\n## ")[1]
