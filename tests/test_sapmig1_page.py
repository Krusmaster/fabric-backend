"""SAPMIG1 (2 January 2027): the docs page "From SAP ECC to SAP S/4HANA: what happens to your reports"
(/docs/concepts/sap-ecc-to-s4hana). The table of what changed is the mapping file's own, the example's numbers are
sap_move_demo.facts()'s, measured when the page is made (fabric_backend/sap_move_page.py); the page says what Krusgraph
does not do, claims nothing about speed, savings or SAP's approval, and its one figure has no colour of its own and no
logo. No network, no Fabric."""
import html as _html
import re

import pytest
from starlette.testclient import TestClient

from fabric_backend import pages, sap_bw, sap_move, sap_move_demo, sap_move_page as P, server

PAGE = "/docs/concepts/sap-ecc-to-s4hana"
TITLE = "From SAP ECC to SAP S/4HANA: what happens to your reports"
BANNED = ("proven", "the only", "seamless", "one-click", "one click", "certified", "partner", "official", "compatible", "validated",
          "verified", "integrated with", "works with", "faster", "save time", "savings", "guarantee", "best-in-class")


@pytest.fixture(scope="module")
def page():
    mp = pytest.MonkeyPatch()
    mp.setenv("PRODUCT_NAME", "Krusgraph")
    mp.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    mp.setenv("CONTACT_EMAIL", "hello@krusgraph.test")
    mp.setenv("ENTRA_CLIENT_ID", "cid-123")
    mp.delenv(sap_move.FLAG, raising=False)
    with TestClient(server.build_app()) as c:
        r = c.get(PAGE)
        menu = c.get("/docs/concepts").text
    mp.undo()
    assert r.status_code == 200
    return r.text, menu


def _main(text: str) -> str:
    return text[text.index('<article class="prose docs">'):text.index("</article>")]


def _plain(s: str) -> str:
    return _html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"<svg.*?</svg>", " ", s, flags=re.S))))


def test_the_page_is_in_how_it_works_after_the_migration_page(page):
    text, menu = page
    assert f'<h1 id="{PAGE.rsplit("/", 1)[1]}">' in text or TITLE in _plain(text)
    ps = [x["path"] for x in pages.docs_pages()]
    assert ps.index(PAGE) == ps.index("/docs/concepts/krusgraph-for-migration") + 1 == ps.index("/docs/concepts/sap-on-fabric") - 1
    assert f'href="{PAGE}"' in menu and "{{" not in _main(text)


def test_it_says_what_krusgraph_does_and_does_not_do(page):
    plain = _plain(_main(page[0]))
    for said in ("Krusgraph does not move the SAP system.", "It never says that a move is right or finished.",
                 "Equal counts and totals do not show that a move is right or finished.", "It does not rewrite reports or measures.",
                 "It does not know what a custom table or field became.", "not affiliated with SAP", "KRUSGRAPH_SAP_MOVE on (off by default)"):
        assert said in plain, said
    low = plain.lower().replace("business partner", "")          # SAP's own name for a customer or supplier record
    for w in BANNED:
        assert w not in low, w
    assert not re.search(r"\b\d{1,3}(?:[ ,.\u00a0\u202f]\d{3})+(?:[.,]\d+)?\s?(?:SEK|kr|USD|EUR|€|\$)", plain)   # no amount reads as a price


def test_the_table_of_what_changed_is_the_mapping_file(page):
    main = _main(page[0])
    m = sap_move.mapping()
    table = main[main.index("<th>Kind</th>"):]
    table = table[:table.index("</table>")]
    assert table.count("<tr>") == len(m["rows"]) == 18
    plain = _plain(main)
    for r in m["rows"]:
        assert _html.unescape(r["what"]) in plain, r["id"]
    for kind, what in m["kinds"].items():
        assert f"{kind} : {what}" in plain or f"{kind}: {what}" in plain.replace(" :", ":"), kind
    assert "SIMPL_OP2023.pdf" in main and "read on 2 January 2027" in plain
    assert len(m["sources"]) == 11 and "eleven of its sections" in plain


def test_the_examples_numbers_are_the_demos_own(page):
    plain = _plain(_main(page[0]))
    f = sap_move_demo.facts()
    n = f["numbers"]
    assert f"{f['mapping']['rows_that_apply']} of the {f['mapping']['rows_in_file']} rows of the mapping apply" in plain
    assert f"The old schema has {n['lines_old']} lines and one ledger of the new one {n['lines_new_one_ledger']} (both ledgers: {n['lines_new_all_ledgers']})" in plain
    assert re.search(rf"MATDOC has {n['matdoc_rows']} rows and MSEG {n['mseg_rows']} ?; {n['matdoc_document_lines']} of the new rows", plain)
    assert P._n(n["debit_1000_2026_new_all_ledgers"]) == "24 700" and "Added over both ledgers the new table gives 24 700." in plain
    rows = f["comparison"]["ledger_rows"]["0L"]
    assert len(rows) == 6
    for r in rows:
        assert re.search(rf"{r['company_code']} {r['year']} .*?{re.escape(r['state'])}", plain), r
    d = f["comparison"]["checks"]["documents"]
    assert f"{d['equal']} groups equal, {d['differs']} differs, {d['only in old']} only in the old schema, {d['only in new']} only in the new one" in plain


def test_the_sap_bw_part_names_the_pages_it_rests_on(page):
    main = _main(page[0])
    plain = _plain(main)
    assert "SAP BW is a data warehouse" in plain and "no link is put in the plan from a name alone" in plain
    for title in ("Two fact tables, one cube", "Change log added to active data", "Before and after images", "A SID used as if it were the key",
                  "Time dependence"):
        assert title in plain, title
    for key in ("compression", "delta", "master_data", "dso_bw4"):
        assert sap_bw.SOURCES[key]["url"] in main, key
    assert "https://learn.microsoft.com/en-us/fabric/mirroring/sap" in main and "https://learn.microsoft.com/en-us/azure/sap/workloads/extract-sap-data" in main


def test_one_figure_in_two_shapes_without_a_colour_of_its_own_or_a_logo(page):
    main = _main(page[0])
    figs = re.findall(r'<figure class="cx-fig.*?</figure>', main, re.S)
    assert len(figs) == 1 and figs[0].count("<svg") == 2 and "cx-wide" in figs[0] and "cx-narrow" in figs[0]
    fig = figs[0]
    assert "<img" not in fig and "<image" not in fig and "href=" not in fig
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b|rgb\(|fill=|stroke=|purple|violet|lilac", fig)      # the site's own classes colour it
    assert 'role="img"' in fig and "aria-label=" in fig and "<figcaption" in fig
    for name in ("KONV", "PRCD_ELEMENTS", "MATDOC", "ACDOCA", "renamed", "merged", "split", "changed meaning", "now a view"):
        assert name in fig, name
    drawn = {r["id"]: r for r in sap_move.mapping()["rows"]}
    for old, new, kind in P._drawn()[:4]:                                            # drawn as the file has them
        assert any((r["old"], r["new"], r["kind"]) == (old, new, kind) for r in drawn.values())
