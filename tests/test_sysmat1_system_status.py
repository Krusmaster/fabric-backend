# 21 December 2026, round SYSMAT1.
"""Round SYSMAT1: "What is built and what is missing" on every system page (fabric_backend/sources_page.py, status_rows).

Each cell is recomputed here from the code by another route than the page's own: the manifests are read with PyYAML
(the page reads them without it, SRC3), the module files' status notes and `verified` lists as JSON, the pack match on
each synthetic demo with sap_pack.match, the document links with document_links.count on multi_system_demo, and the
bridge side with the semantic model the build drafts on that demo after Accept (DL2). /sources links to each table."""
from __future__ import annotations
import codecs as _codecs

import html
import json
import re
from collections import Counter
from importlib import import_module
from pathlib import Path

import pytest
import yaml
from starlette.testclient import TestClient

from test_dl2_bridge_model import _model as dl2_model
from test_dl2_bridge_model import api as dl2_api  # noqa: F401  (fixture)

from fabric_backend import cross_match, document_links, multi_system_demo, sap_pack, server, sources_page as sp

def _r(s: str) -> str:
    """Names kept out of the public text: stored in rot13, checked in plain form."""
    return _codecs.decode(s, "rot13")


ROOT = Path(__file__).resolve().parents[1]
PACKS = ROOT / "fabric_backend" / "packs"
SYSTEM_PAGES = {s["key"]: s["page"] for s in sp.SYSTEMS}
PARTS = ("Knowledge pack", "Keys and links in the pack", "What the pack rests on", "Recognised on the synthetic demo",
         "What the pack names as open", "Document links (D0, D1)", "Bridge in the semantic model", "Multi-system demo",
         "Checked against a customer system")
BANNED = ("works with", "integrated with", "certified", "validated", "proven", "the only", "seamless", "one-click",
          "self-learning", "faster", "saves time", "save time", "in minutes", "stores nothing", "partner", "official",
          "general availability", "generally available", " ga ")


@pytest.fixture(scope="module")
def pages():
    import os
    os.environ.setdefault("PRODUCT_NAME", "Krusgraph")
    with TestClient(server.build_app()) as c:
        yield {p: c.get(p).text for p in ("/sources",) + tuple(SYSTEM_PAGES.values())}


def _plain(text: str) -> str:
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", text))).strip()


def _section(page: str) -> str:
    start = page.index('<section class="wrap" id="status" aria-labelledby="src-status-h"')
    return page[start:page.index("</section>", start)]


def _cells(page: str) -> dict[str, tuple[str, str]]:
    rows = re.findall(r'<tr><th scope="row" data-label="Part">(.*?)</th><td data-label="State">(.*?)</td>'
                      r'<td data-label="What the code shows">(.*?)</td></tr>', _section(page), re.S)
    return {_plain(a): (_plain(b), _plain(c)) for a, b, c in rows}


def _manifest(pack: str) -> dict:
    return yaml.safe_load((PACKS / pack / "manifest.yaml").read_text(encoding="utf-8"))


def _pack_key(key: str) -> str | None:
    return {"sap": "sap", "salesforce": "salesforce", "dynamics365": "dynamics365"}.get(key)


def _counted() -> dict:
    s, ex = multi_system_demo.sqlite()
    return document_links.count(s, ex)


def test_every_system_page_opens_with_the_table_and_it_is_wrapped_to_step_aside(pages):
    for key, page in SYSTEM_PAGES.items():
        text = pages[page]
        main = text[text.index("<main"):text.index("</main>")]
        first = re.search(r'<section class="wrap"[^>]*aria-labelledby="([^"]+)"', main).group(1)
        assert first == "src-status-h", (key, first)                          # the first section after the hero
        assert '<h2 id="src-status-h">What is built and what is missing</h2>' in main, key
        sec = _section(text)
        assert sec.count('<div class="table-wrap src-stack" data-kgc-avoid role="region" '
                         'aria-label="Table: what is built and what is missing">') == 1, key      # as _wrap does (SRC2)
        assert tuple(_cells(text)) == PARTS, key
        for _part, (state, _detail) in _cells(text).items():
            assert state in sp.STATES.values(), (key, state)


def test_the_pack_rows_are_the_manifest(pages):
    for key, page in SYSTEM_PAGES.items():
        cells, pack = _cells(pages[page]), _pack_key(key)
        if not pack:
            continue
        m = _manifest(pack)
        rev = m["review_status"] + ("" if m["reviewed_by"] else ", not reviewed yet")
        mods = len(m["modules"])
        assert cells["Knowledge pack"] == ("Built", f'{pack} {m["version"]}, review status {rev}: {len(m["entities"])} tables '
                                                    f'in {mods} module{"" if mods == 1 else "s"}, {len(m["traps"])} traps.'), key
        rels = m["candidate_relationships"]
        applied = sum(1 for r in rels if r.get("applied"))
        assert cells["Keys and links in the pack"] == (
            "Built", f'{sum(1 for x in m["entities"] if x.get("key"))} table keys; {len(rels)} links listed, {applied} of them applied.'), key
        pubs = Counter(s["publisher"] if s["publisher"] in sp.PUBLISHERS else "other" for s in m["sources"])
        opened = sum(1 for s in m["sources"] if s.get("verified"))
        state, detail = cells["What the pack rests on"]
        assert state == "Built" and detail.startswith(f'{len(m["sources"])} public sources (') and \
            detail.endswith(f"); {opened} were opened when it was written."), key
        shown = dict((p.rsplit(" ", 1)[0], int(p.rsplit(" ", 1)[1])) for p in detail[detail.index("(") + 1:detail.rindex(")")].split(", "))
        assert shown == dict(pubs), key
        # "each with its condition": every link listed but not applied says when it holds
        assert all(r.get("condition") for r in rels if not r.get("applied")), key
        notes = [x.strip().rstrip(".") + "." for mod in m["modules"]
                 for x in json.loads((ROOT / "fabric_backend" / mod["file"]).read_text(encoding="utf-8")).get("status_note", "").split(". ")
                 if " not described" in x]
        assert cells["What the pack names as open"] == (
            "Named as open", f'{len(rels) - applied} links listed but not applied, each with its condition; '
                             f'{len(m["sources"]) - opened} of the {len(m["sources"])} sources not opened.' + "".join(" " + n for n in notes)), key
    assert "Custom fields (__c), custom objects and managed packages are not described." in \
        _cells(pages["/sources/salesforce"])["What the pack names as open"][1]


def test_no_person_is_named_as_a_publisher(pages):
    cited = {s["publisher"] for p in ("sap", "salesforce", "dynamics365") for s in _manifest(p)["sources"]}
    assert cited - set(sp.PUBLISHERS) == {"Krusmaster"}                    # the one non-vendor source: counted as other
    for page in SYSTEM_PAGES.values():
        low = _plain(_section(pages[page])).lower()
        assert _r("thfgni") not in low and _r("xehfr") not in low and "krusmaster" not in low, page


def test_recognised_on_the_demo_is_the_pack_match_now(pages):
    for s in sp.SOURCES:
        demo = import_module(f"fabric_backend.{s['demo']}")
        schema, _ex = demo.sqlite(**s.get("demo_kwargs", {}))
        m = sap_pack.match(schema, s["pack"])
        n = len(demo.tables(**s.get("demo_kwargs", {})))
        assert _cells(pages[s["page"]])["Recognised on the synthetic demo"] == (
            "Built", f"On the {n}-table demo of this pack: {len(m.tables)} tables recognised, {len(m.keys)} keys, "
                     f"{len(m.relationships)} links applied."), s["key"]
        assert "SYNTHETIC" in (demo.__doc__ or "").upper() or "synthetic" in (demo.__doc__ or "").lower(), s["demo"]


def test_the_m3_rows_say_there_is_no_pack(pages):
    assert not (PACKS / "m3").exists() and sp.pack_of("m3") is None
    cells = _cells(pages["/sources/m3"])
    for part in PARTS[:5]:
        assert cells[part][0] == "Missing", part
    assert cells["Knowledge pack"][1] == f"No pack in the code; the page rests on a design ({sp.M3_DESIGN})."
    g = sp.m3_general_rules()
    ts = multi_system_demo.tables()["m3"]
    assert g["tables"] == len(ts) and (g["keys"], g["relationships"]) == (0, 0)
    r = sp.m3_row_rules()                                                       # CK1: the rows counted (K6, R6)
    assert (len(r["keys"]), len(r["relationships"]), len(r["proposed"])) == (3, 1, 1)
    assert cells["Recognised on the synthetic demo"][1] == (
        f"On the {len(ts)} M3 tables of the multi-system demo the general rules find from the names alone 0 keys and 0 links; "
        f'{len(g["keyless"])} of {len(ts)} tables are keyless. With the rows counted (K6, R6): 3 keys and 1 link, '
        "1 more proposed, candidates a person accepts in Check, not a pack.")
    assert "from general knowledge, unverified" in cells["What the pack rests on"][1]


def test_the_document_link_rows_are_document_links_and_its_counts(pages):
    result = _counted()
    for key, page in SYSTEM_PAGES.items():
        systems = set(sp.DOC_SYSTEMS[key])
        heads = [d for d in document_links.DOCUMENTS if d["system"] in systems]
        state, detail = _cells(pages[page])["Document links (D0, D1)"]
        assert state == "Built", key
        assert detail.startswith(("Header " if len(heads) == 1 else "Headers ") + ", ".join(d["table"] for d in heads) + ". D1 fields: "), key
        own = [r for r in document_links.REFERENCE_FIELDS if r["system"] in systems]
        into = [r for r in document_links.REFERENCE_FIELDS if r["system"] not in systems
                and any(t["system"] in systems for t in sp._targets(r["to"]))]
        names = {d["system"]: d["name"] for d in document_links.DOCUMENTS}
        tag = lambda r: " (from general knowledge, unverified)" if f'{r["table"]}.{r["column"]}' in sp.UNVERIFIED_FIELDS else ""
        parts = []
        if own:
            parts.append("from here " + ", ".join(f'{r["table"]}.{r["column"]}{tag(r)}' for r in own))
        if into:
            parts.append("pointing here " + ", ".join(f'{names[r["system"]]} {r["table"]}.{r["column"]}{tag(r)}' for r in into))
        mine = [c for c in result["candidates"] if systems & {c["from"]["system"], c["to"]["system"]}]
        offered = sum(1 for c in mine if c["counts"]["offer"] == "accept")
        assert detail == (f'{"Header " if len(heads) == 1 else "Headers "}{", ".join(d["table"] for d in heads)}. D1 fields: '
                          f'{"; ".join(parts) or "none"}. On the multi-system demo: {len(mine)} '
                          f'candidate{"" if len(mine) == 1 else "s"}, {offered or "none"} offered for Accept.'), key
    # the page already marks the SAP and M3 field names as from general knowledge (SITE2); the table says it again
    assert "VBAK.BSTNK (from general knowledge, unverified)" in _cells(pages["/sources/sap"])["Document links (D0, D1)"][1]
    assert "OOHEAD.CUOR (from general knowledge, unverified)" in _cells(pages["/sources/m3"])["Document links (D0, D1)"][1]


def test_the_bridge_row_is_the_model_the_build_drafts_on_the_demo(pages, dl2_api):
    """After the demo's one offered link is accepted, the model on gold relates the bridge to the Salesforce Order and,
    since CK1 (the rows give OOHEAD its key, K6 CONO + ORNO), to the M3 order header (DL2): Relates on
    /sources/salesforce and /sources/m3, the M3 one saying the key is from the rows and not a pack; No bridge on the pages
    with no offered link. Not yet stays for a side the model does not relate."""
    bridges = dl2_model(True)["summary"]["bridges"]
    not_related = {(r["bridge"], r["table"]) for r in bridges["not_related"]}
    offered = [c for c in _counted()["candidates"] if c["counts"]["offer"] == "accept"]
    assert len(offered) == 1
    for key, page in SYSTEM_PAGES.items():
        state, detail = _cells(pages[page])["Bridge in the semantic model"]
        mine = [(c, side) for c in offered for side in ("from", "to") if c[side]["system"] in sp.DOC_SYSTEMS[key]]
        if not mine:
            assert state == "No bridge", key
            continue
        for c, side in mine:
            bridge = document_links.card(c)["bridge"]
            model_table = c[side]["table"].replace(".", "_")
            if (bridge, model_table) in not_related:
                assert state == "Not yet" and f"side of gold.{bridge} does not relate yet" in detail, key
                assert sp.pack_of(key) is None, key
            else:
                assert state == "Relates" and f'gold.{bridge} relates to the {c[side]["system_name"]} {c[side]["table"].split(".")[1]} view' in detail, key
                assert sp.pack_of(key) or "keyed from the rows (K6: CONO + ORNO), not by a pack" in detail, key
    assert not_related == set()
    assert _cells(pages["/sources/salesforce"])["Bridge in the semantic model"][0] == "Relates"
    assert _cells(pages["/sources/m3"])["Bridge in the semantic model"][0] == "Relates"


def test_the_multi_system_demo_row_is_the_demos_schemas(pages):
    assert "SYNTHETIC DEMO DATA" in multi_system_demo.__doc__
    s, ex = multi_system_demo.sqlite()
    sides = cross_match.count(s, ex)["sides"]
    names = [v["system_name"] for v in sides.values()]
    for key, page in SYSTEM_PAGES.items():
        side = next((v for v in sides.values() if v["system"] in sp.MASTER_SYSTEMS[key]), None)
        cell = _cells(pages[page])["Multi-system demo"]
        if side:
            assert side["schema"] in multi_system_demo.SCHEMAS
            assert cell == ("Synthetic", f'In it as schema {side["schema"]}: made-up rows only.'), key
        else:
            assert cell == ("Not in it", f'Not in the {len(names)}-system demo ({", ".join(names)}).'), key
    assert _cells(pages["/sources/sap"])["Multi-system demo"][0] == "Not in it"


def test_no_system_is_checked_against_a_customer_system(pages):
    for key, page in SYSTEM_PAGES.items():
        state, detail = _cells(pages[page])["Checked against a customer system"]
        assert state == "None" and detail.startswith("None."), key
        pack = _pack_key(key)
        if pack:
            links = [r for mod in _manifest(pack)["modules"]
                     for r in json.loads((ROOT / "fabric_backend" / mod["file"]).read_text(encoding="utf-8"))["relationships"]]
            checked = sum(1 for r in links if r.get("verified"))
            assert checked == 0, key                                          # when one is recorded, the row must change
            assert detail == f"None. {checked} of the {len(links)} pack links carry a run on a real system's rows; the demos' rows are synthetic.", key
        assert sp.HONESTY[2] in _plain(pages[page]), key                       # the page says it in words as well


def test_sources_links_to_each_systems_table(pages):
    line = re.search(r'<p id="src-status-links">(.*?)</p>', pages["/sources"]).group(1)
    assert re.findall(r'href="([^"]+)"', line) == [f'{s["page"]}#src-status-h' for s in sp.SYSTEMS]
    for s in sp.SYSTEMS:
        assert 'id="src-status-h"' in pages[s["page"]], s["page"]


def test_the_table_makes_no_claim(pages):
    for page in SYSTEM_PAGES.values():
        sec = _section(pages[page])
        low = " " + _plain(sec).lower() + " "
        for word in BANNED:
            assert word not in low, (page, word)
        assert "verified" not in low.replace("unverified", ""), page          # only the existing "unverified" marking
        assert "<img" not in sec and "logo" not in sec.lower(), page
