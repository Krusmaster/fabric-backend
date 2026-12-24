"""SYS1 (21 December 2026): one page per source system (fabric_backend/sources_page.py). SITE2 (21 December 2026):
the document links D0 and D1 on every system page are read from document_links and its counts on the demo.

/sources/sap takes the SAP section /sources carried; /sources/m3 is a design page for a system with no pack; every
system page has an "Across systems" section generated from cross_match, combine, cross_links and document_links; /sources and every system page carry a nav of all system pages. The hand-kept text
(M3_PROPOSED, MASTER_SYSTEMS, DOC_SYSTEMS, UNVERIFIED_FIELDS, M3_MODEL_NOTE) is checked against the code, the PK1 reference and the M3 design."""
from __future__ import annotations

import html
import json
import re
from pathlib import Path

import pytest
from starlette.testclient import TestClient

import codecs as _codecs


def _r(s: str) -> str:
    """Names kept out of the public text: stored in rot13, checked in plain form."""
    return _codecs.decode(s, "rot13")


from test_dl2_bridge_model import _model as dl2_model
from test_dl2_bridge_model import api as dl2_api  # noqa: F401  (fixture)

from fabric_backend import cross_links, cross_match, document_links, multi_system_demo, server, sources_page as sp
from fabric_backend.discovery import PUBLIC_PAGES, page_dates
from fabric_backend.pages import PAGES

ROOT = Path(__file__).resolve().parents[1]
SYSTEM_PAGES = ("/sources/sap", "/sources/salesforce", "/sources/dynamics365", "/sources/m3")
ALL = ("/sources",) + SYSTEM_PAGES
BANNED = ("works with", "integrated with", "certified", "validated", "proven", "the only",
          "seamless", "one-click", "self-learning", "faster", "saves time", "save time", "in minutes", "general availability",
          "generally available", _r("obneqf ba sver"), _r("pvedy"), _r("gurbonyq"), _r("fnaqivx"), "lovable", _r("tencuvsl"), _r("zvaqfghqvb"))


@pytest.fixture(scope="module")
def pages():
    import os
    os.environ.setdefault("PRODUCT_NAME", "Krusgraph")
    with TestClient(server.build_app()) as c:
        yield {p: c.get(p) for p in ALL}


def _main(r) -> str:
    return r.text[r.text.index("<main"):r.text.index("</main>")]


def _plain(text: str) -> str:
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"<style>.*?</style>", "", text, flags=re.S))))


def test_the_new_pages_render_are_public_and_dated(pages):
    for p in ALL:
        assert pages[p].status_code == 200 and "{{" not in pages[p].text, p
        assert p in PUBLIC_PAGES and p in PAGES and p in page_dates(), p


def test_every_page_has_the_nav_of_all_system_pages(pages):
    for p, r in pages.items():
        nav = re.search(r'<nav class="src-nav".*?</nav>', r.text, re.S).group(0)
        for s in sp.SYSTEMS:
            assert f'href="{s["page"]}"' in nav, (p, s["page"])
        assert 'href="/sap"' in nav and 'href="/sources"' in nav
        current = re.findall(r'href="([^"]+)" aria-current="page"', nav)
        assert current == [p], (p, current)
    assert [s["page"] for s in sp.SYSTEMS] == list(SYSTEM_PAGES)
    assert {s["key"] for s in sp.SYSTEMS} == set(sp.MASTER_SYSTEMS) == set(sp.DOC_SYSTEMS)


def test_sap_moved_to_its_own_page_and_sources_keeps_only_the_overview(pages):
    sources, sap = pages["/sources"].text, pages["/sources/sap"].text
    assert 'id="src-sap-h"' not in sources and 'data-pack-table="VBAK"' not in sources
    assert 'id="nav-sap"' in sources                                          # an old /sources#sap link lands near SAP
    assert 'href="/sources/sap"' in sources and 'href="/sap"' in sap          # /sap keeps the keys, sources and film
    for ent in sp.manifest("sap")["entities"]:
        assert f'data-pack="sap" data-pack-table="{ent["name"]}"' in sap, ent["name"]
    assert next(s for s in sp.SOURCES if s["key"] == "sap")["page"] == "/sources/sap"


def test_every_system_page_has_an_across_systems_section(pages):
    for p in SYSTEM_PAGES:
        main = _main(pages[p])
        assert 'id="src-across-h">Across systems</h2>' in main, p
        across = main[main.index('id="src-across-h"'):main.index('id="src-honest-h"') if p != "/sources/m3" else main.index('id="src-proposed-h"')]
        text = _plain(across)
        for rule in ("M0", "M1", "M2", "X2", "X3", "X4", "D0"):
            assert rule in text, (p, rule)
        assert "Document links Built, on synthetic data" in text and sp.DOC_HONESTY in text, p
        assert "Proposed" not in text, p                                         # D0 and D1 are built (DL1, DL2)
        assert f"{round(cross_match.HOLDS * 100)} %" in text and f"{cross_links.MIN_DISTINCT_WEAK} or more" in text, p
        assert "gold.xref_customer" in text, p


def test_the_masters_are_cross_matchs(pages):
    systems = {m["system"] for m in cross_match.MASTERS}
    covered = {x for names in sp.MASTER_SYSTEMS.values() for x in names}
    assert covered <= systems and systems - covered == {"Oracle E-Business Suite"}     # no page for E-Business Suite
    for key, names in sp.MASTER_SYSTEMS.items():
        page = next(s["page"] for s in sp.SYSTEMS if s["key"] == key)
        for m in sp.masters(key):
            assert f'<th scope="row" data-label="Customer master"><code>{m["table"]}</code></th>' in pages[page].text, (key, m["table"])
            others = [o for o in cross_match.MASTERS if o is not m]
            row = re.search(rf'data-label="Customer master"><code>{re.escape(m["table"])}</code></th>.*?</tr>', pages[page].text, re.S).group(0)
            assert all(f'<code>{o["table"]}</code>' in row for o in others), (key, m["table"])


def test_the_demo_counts_are_the_engines(pages):
    """The lines under "On the synthetic 4-system demo" are cross_match.line of the candidates count() gives now."""
    s, ex = multi_system_demo.sqlite()
    result = cross_match.count(s, ex)
    for key, names in sp.MASTER_SYSTEMS.items():
        page = pages[next(x["page"] for x in sp.SYSTEMS if x["key"] == key)].text
        want = [cross_match.line(c) for c in result["candidates"]
                if c["class"] == "key" and set(names) & {c["from"]["system"], c["to"]["system"]}]
        text = html.unescape(page)
        for line in want:
            assert line in text, (key, line)
        if not want:
            assert "is not in the synthetic" in text, key
    m3 = html.unescape(pages["/sources/m3"].text)
    assert "Accept is offered" in m3 and "A finding, not a link" in m3


def test_the_shared_gold_tables_are_the_packs_masters(pages):
    from fabric_backend import combine, data_product_catalog
    for s in sp.SOURCES:
        page = pages[next(x["page"] for x in sp.SYSTEMS if x["key"] == s["key"])].text
        x = sp.xref(s["key"])
        tables = data_product_catalog.tables(s["pack"])
        want = {concept: sorted(n for n, es in tables.items()
                                if any(e.get("role") == "master" and e.get("product") in wanted for e in es))
                for concept, wanted in combine.CONCEPTS.items()}
        assert {c: sorted(v) for c, v in x.items()} == want, s["key"]               # the hand-kept lists are the mapping's
        for concept, names in x.items():
            assert names, (s["key"], concept)
            li = re.search(rf"<li><code>gold\.xref_{concept}</code>:(.*?)</li>", page).group(1)
            assert re.findall(r'data-pack-table="([^"]+)"', li) == names, (s["key"], concept)
    assert sp.xref("m3") == {}
    for module in ("cross_match", "combine"):                                    # "the item master is not in the code"
        assert "MITMAS" not in (ROOT / "fabric_backend" / f"{module}.py").read_text(encoding="utf-8")


def test_the_x_rules_are_cross_links(pages):
    assert set(cross_links.RULE_NAMES) == {"X2", "X3", "X4"}
    assert "pack" in cross_links.SHAPES and "SAP pack" in cross_links.SHAPES["pack"]
    assert sp._rule_x() in html.unescape(pages["/sources/sap"].text)
    assert "VBAP" in html.unescape(_main(pages["/sources/sap"])).split("X2 also reads the SAP pack")[1][:400]


def _box(page: str) -> str:
    box = page[page.index('<div class="src-built-box"><h3>Document links'):]
    return box[:box.index("</div>")]


def test_document_links_are_document_links_own_headers_fields_and_bar(pages):
    """SITE2: the headers, the D1 fields and the bar are document_links' own (DOCUMENTS, REFERENCE_FIELDS, HOLDS,
    MIN_DISTINCT, MODEL_NOTE), and the Salesforce field names are in Salesforce's reference (PK1)."""
    ref = json.dumps(json.loads((ROOT / "tests" / "fixtures" / "pk1" / "salesforce_reference.json").read_text(encoding="utf-8")))
    systems = {d["system"] for d in document_links.DOCUMENTS}
    assert {x for xs in sp.DOC_SYSTEMS.values() for x in xs} <= systems
    assert systems - {x for xs in sp.DOC_SYSTEMS.values() for x in xs} == {"ebs"}          # no page for E-Business Suite
    pct = round(100 * document_links.HOLDS)
    for key in sp.DOC_SYSTEMS:
        page = pages[next(x["page"] for x in sp.SYSTEMS if x["key"] == key)].text
        box = _box(page)
        text = _plain(box)
        assert html.escape(document_links.WORDING) in box and sp.model_sentence() in text, key
        assert document_links.MODEL_NOTE.endswith(sp.model_sentence()[1:])
        assert f"at least {pct} % of the distinct values and {pct} % of the filled rows" in text, key
        assert f"{document_links.MIN_DISTINCT} or more distinct values" in text, key
        assert "Decide step" in text and "Decide step" in document_links.answer({"candidates": []}, True)["hint"]
        assert "gold.link_*" in text and "no amount" in text, key
        for rule in document_links.RULES:
            assert f"{rule} {document_links.RULE_NAMES[rule]}" in text, (key, rule)
        heads = [d for d in document_links.DOCUMENTS if d["system"] in sp.DOC_SYSTEMS[key]]
        assert heads == sp.doc_headers(key) and heads, key
        for d in heads:
            assert f'<code>{d["table"]}</code> (number <code>{d["number"]}</code>' in box, (key, d["table"])
        want = [r for r in document_links.REFERENCE_FIELDS
                if r["system"] in sp.DOC_SYSTEMS[key] or any(t["system"] in sp.DOC_SYSTEMS[key] for t in sp._targets(r["to"]))]
        assert [f'{r["table"]}.{r["column"]}' for r in want] == [r["field"] for r in sp.reference_fields(key)], key
        for r in sp.reference_fields(key):
            assert f'<code>{r["field"]}</code> → ' in box, (key, r["field"])
            assert all(f"<code>{t}</code>" in box for t in r["targets"]), (key, r["field"])
            if r["system"] == "Salesforce":
                assert f'"{r["field"].split(".")[1]}"' in ref, (key, r["field"])         # read against Salesforce's reference
        if not want:
            assert "no standard field of this system is read by D1" in text, key
    for d in document_links.DOCUMENTS:
        if d["system"] == "salesforce" and d["number"] != "Id":
            assert f'"{d["number"]}"' in ref, d["number"]


def test_the_sap_and_m3_field_names_are_said_to_be_unverified_as_document_links_says():
    source = (ROOT / "fabric_backend" / "document_links.py").read_text(encoding="utf-8")
    assert "the M3 and SAP fields are from general knowledge" in source
    fields = {f'{r["table"]}.{r["column"]}' for r in document_links.REFERENCE_FIELDS if r["system"] in ("m3", "sap")}
    assert fields == set(sp.UNVERIFIED_FIELDS) == {"OOHEAD.CUOR", "VBAK.BSTNK"}
    for key in ("sap", "m3", "salesforce"):
        box = _box(sp.across_html(key))
        for f in sp.UNVERIFIED_FIELDS:
            if f"<code>{f}</code>" in box:
                assert re.search(rf"<code>{re.escape(f)}</code> → [^;]*?from general knowledge, unverified", box), (key, f)
    assert "<code>OOHEAD.CUOR</code>" in _box(sp.across_html("m3")) and "<code>VBAK.BSTNK</code>" in _box(sp.across_html("sap"))


def test_the_document_links_on_the_demo_are_the_engines(pages):
    """The lines under "On the synthetic demo" are document_links.line of what count() gives now on multi_system_demo:
    one D1 link offered (Salesforce Order.OrderReferenceNumber to M3 OOHEAD), the rest findings."""
    s, ex = multi_system_demo.sqlite()
    result = document_links.count(s, ex)
    offered = [c for c in result["candidates"] if c["counts"]["offer"] == "accept"]
    assert [(c["rule"], c["from"]["table"], c["from"]["column"], c["to"]["table"]) for c in offered] == [
        ("D1", "sfdc.Order", "OrderReferenceNumber", "m3.OOHEAD")]
    for key, systems in sp.DOC_SYSTEMS.items():
        box = _plain(_box(pages[next(x["page"] for x in sp.SYSTEMS if x["key"] == key)].text))
        mine = [c for c in result["candidates"] if set(systems) & {c["from"]["system"], c["to"]["system"]}]
        for c in mine:
            assert document_links.line(c) in box, (key, c["id"])
        for c in offered:
            if c in mine:
                assert f"Accept would build gold.{document_links.card(c)['bridge']} ." in box, key
        if mine:
            n = sum(1 for c in mine if c in offered)
            assert f"{n} of the {len(mine)} candidates here {'is' if n == 1 else 'are'} offered for Accept" in box, key
        else:
            assert "no document link in the synthetic demo" in box, key
    assert "gold.link_sfdc_order_m3_order" in html.unescape(pages["/sources/m3"].text)


def test_the_m3_page_says_when_its_side_of_a_bridge_relates_in_the_model(dl2_api):
    """The model the build drafts on the demo after the D1 link is accepted relates the bridge to the Salesforce order
    and, since CK1, to the M3 order header too: Check plans with the row profile, K6 keys OOHEAD by CONO + ORNO and R6
    links OOLINE to it (DL2), which is what M3_MODEL_NOTE says on /sources/m3. Without a pack, from the names alone,
    OOHEAD has no key (m3_general_rules)."""
    m = dl2_model(True)
    bridges = m["summary"]["bridges"]
    assert bridges["not_related"] == []
    assert sorted(r["target"] for r in bridges["relationships"]) == ["m3_OOHEAD", "sfdc_Order"]
    assert sp.m3_row_rules()["keys"]["OOHEAD"] == (["CONO", "ORNO"], "K6")
    assert ("OOLINE", ["CONO", "ORNO"], "OOHEAD", "R6") in sp.m3_row_rules()["relationships"]
    assert sp.m3_general_rules()["keys"] == 0
    assert not (sp.PACKS / "m3").exists()
    assert html.escape(sp.M3_MODEL_NOTE) in sp.across_html("m3")
    assert all(sp.M3_MODEL_NOTE not in sp.across_html(k) for k in ("sap", "salesforce", "dynamics365"))


def test_the_m3_page_says_plainly_it_is_a_design_with_no_pack(pages):
    assert not (sp.PACKS / "m3").exists() and "m3" not in {s["pack"] for s in sp.SOURCES}
    r = pages["/sources/m3"]
    text = _plain(_main(r))
    assert "Infor M3: a design, no pack yet" in text
    for sentence in sp.M3_HONESTY + (sp.HONESTY[2], sp.INDEPENDENT):
        assert sentence in text, sentence
    assert "data-pack=" not in r.text                                            # no M3 name is shown as a pack table
    assert f'{sp.GITHUB}/blob/main/{sp.M3_DESIGN}' in r.text


def test_the_m3_page_lists_only_what_exists_from_the_code(pages):
    m = sp.masters("m3")[0]
    assert (m["table"], m["key"], m["number"]) == ("OCUSMA", ("CONO", "CUNO"), "CUNO")
    main = _main(pages["/sources/m3"])
    exists = main[main.index('id="src-exists-h"'):main.index('id="src-across-h"')]
    for name, (cols, _kinds, rows) in multi_system_demo.tables()["m3"].items():
        assert f'<th scope="row" data-label="Synthetic table"><code>{name}</code></th>' in exists
        assert all(f"<code>{c}</code>" in exists for c in cols) and f">{len(rows)}</td>" in exists
    g = sp.m3_general_rules()
    assert (g["keys"], g["relationships"], len(g["keyless"])) == (0, 0, 3)                 # as XSYS1 measured
    assert f'{g["keys"]} keys and {g["relationships"]} relationships' in exists
    rows = sp.m3_row_rules()                                                      # CK1: the same tables, the rows counted
    assert rows["keys"] == {"OCUSMA": (["CONO", "CUNO"], "K6"), "OOHEAD": (["CONO", "ORNO"], "K6"),
                            "OOLINE": (["CONO", "ORNO", "PONR"], "K6")} and rows["keyless"] == []
    assert rows["relationships"] == [("OOLINE", ["CONO", "ORNO"], "OOHEAD", "R6")]
    assert [x[:4] for x in rows["proposed"]] == [("OOHEAD", ["CONO", "CUNO"], "OCUSMA", "R6")]   # the planted orphans
    plain = html.unescape(exists)
    assert "With the rows counted" in plain and "3 of 3 tables get a key from the rows" in plain
    assert "Not applied, for review" in plain and "3 of 68 value(s) of m3.OOHEAD.CUNO are not in m3.OCUSMA.CUNO" in plain
    assert "Proposed" not in exists and "MITMAS" not in exists                    # the proposed part is apart


def test_the_m3_proposed_part_is_labelled_and_matches_the_design():
    design = ROOT / sp.M3_DESIGN
    names = {t for _a, ts in sp.M3_PROPOSED["areas"] for t in ts}
    html_ = sp.m3_proposed_html()
    assert html_.startswith('<div class="src-proposed-box"><p><span class="pill src-proposed">Proposed, not built</span>')
    assert "from general knowledge, unverified" in html_
    assert all(f"<code>{t}</code>" in html_ for t in names)
    if not design.exists():
        pytest.skip(f"{sp.M3_DESIGN} is not in this checkout yet (round XSYS1, pull request #474)")
    text = design.read_text(encoding="utf-8")
    for t in names | {"OKCUNO", "OACUNO", "column_prefix", "CONO", "DIVI", "OSBSTD"}:
        assert f"`{t}`" in text, t
    assert "lists no connector named for Infor or M3" in text


def test_independence_names_infor_and_oracle_where_they_appear(pages):
    for p, r in pages.items():
        text = _plain(r.text)
        assert "Infor M3" in text, p
        assert sp.INDEPENDENT in text, p
    assert "Infor" in sp.INDEPENDENT and "Oracle" in sp.INDEPENDENT and "Infor M3" in sp.HONESTY[2]


def test_no_banned_words_prices_or_names(pages):
    for p, r in pages.items():
        # the pack's module blocks name SAP's business partner tables and their PARTNER columns: read outside them
        low = _plain(re.sub(r'<details class="src-mod".*?</details>', "", _main(r), flags=re.S)).lower()
        for word in BANNED:
            assert word not in low, (p, word)
        # "partner" only as SAP's business partner (BUT000); "official" only in the engine's "an official identifier"
        # (cross_match.line: a VAT id or organisation number), never as a claim about a vendor
        assert not re.search(r"(?<!business )\bpartner", low.replace("business partners", "business partner")), p
        assert not re.search(r"\bofficial(?! identifier)", low), p
        assert not re.search(r"(€|\bsek|\beur|\busd|\bkr)\s?\d|\$\s?\d+[.,]\d\d\b", low), p
        assert "<img" not in _main(r) and "logo" not in _main(r).lower(), p           # no vendor logos
