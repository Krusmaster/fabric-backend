"""MESH1 (28 December 2026): the Concepts pages "Domain-driven design for data" and "Data mesh on Microsoft Fabric".

The examples on them are the answers of domains.py and evidence.py on a made-up company's tables and rows
(fabric_backend/mesh_pages.py). These tests pin the answers, compare every number in the pages' prose with them, run
the drafted contracts' own SQL on the same rows, and hold the figures, the links between the four concept pages and the
outside sources. That a linked page says what is cited was read by a person on 28 December 2026; no test opens it."""
import re
from html import unescape

import pytest
import yaml
from starlette.testclient import TestClient

from fabric_backend import mesh_pages as M, server
from fabric_backend.pages import docs_pages

DDD, MESH = "/docs/concepts/domain-driven-design-for-data", "/docs/concepts/data-mesh-on-microsoft-fabric"
PRODUCTS, INTENT = "/docs/concepts/data-products", "/docs/concepts/intent-driven-design"
FOUR = (DDD, MESH, PRODUCTS, INTENT)


@pytest.fixture(scope="module")
def site():
    mp = pytest.MonkeyPatch()
    mp.setenv("PRODUCT_NAME", "Krusgraph")
    mp.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    with TestClient(server.build_app()) as c:
        yield c
    mp.undo()


def _md(path: str) -> str:
    return re.sub(r"\s+", " ", next(x["md"] for x in docs_pages() if x["path"] == path))


def _article(site, path: str) -> str:
    page = site.get(path).text
    art = page[page.index('<article class="prose docs">'):page.index("</article>")]
    return re.sub(r'<nav class="(crumbs|docs-pager|docs-children)".*?</nav>', "", art, flags=re.S)


def _domains(d: dict) -> dict:
    return {x["name"]: x["tables"] for x in d["domains"]}


def _cross(d: dict) -> list:
    return [(i["source"], i["target"]) for i in d["interfaces"]]


def _left(d: dict) -> list:
    return [u["table"] for u in d["unassigned"]]


def test_the_draft_is_what_the_first_page_says():
    r = M.run()
    d = r["draft"]
    assert len(M.COLUMNS) == 13
    assert _domains(d) == {"orders": ["customers", "invoice_lines", "invoices", "order_lines", "orders", "payments"],
                           "products": ["products", "shipment_lines", "shipments", "stock_levels", "warehouses"]}
    assert _cross(d) == [("order_lines", "products"), ("shipments", "orders")] and _left(d) == ["returns", "status_log"]
    assert M.aggregates(d) == {"invoice_lines": "invoices", "order_lines": "orders", "shipment_lines": "shipments"}
    assert d["domains"][1]["reasons"]["stock_levels"].startswith(    # FIX6: no part of either, and said so
        "between products and warehouses, which are in this domain too: ")
    assert M.shared_words(d) == {"amount": ["invoice_lines", "payments"], "name": ["customers", "products", "warehouses"],
                                 "quantity": ["order_lines", "shipment_lines"]}
    md = _md(DDD)
    for part in (M.draft_md(d), M.aggregates_md()):
        assert re.sub(r"\s+", " ", part) in md
    assert "Four of the five tables in that domain are about warehouses and shipments" in md


def test_a_confirmed_link_and_a_renamed_key_change_the_draft_as_the_page_says():
    r = M.run()
    assert "returns" in _domains(r["confirmed"])["orders"] and _left(r["confirmed"]) == ["status_log"]
    ret = next(x for x in r["counts"]["relationships"] if x["source"] == "returns")
    assert (ret["rows_with_value"], ret["orphans"]) == (5, 0) and "all 5 returns find their order" in _md(DDD)
    d = r["renamed"]                                                    # the confirmed link, and products.product_id is sku
    assert len(_domains(r["confirmed"])) == 2 and len(_domains(d)) == 3 and _left(d) == ["products", "status_log", "stock_levels"]
    assert _domains(d)["invoices"] == ["customers", "invoice_lines", "invoices", "payments"]
    assert "The two domains become three, invoices leave orders for a domain of their own" in _md(DDD)


def test_the_table_between_two_others_is_not_placed_by_the_alphabet():
    """FIX6: it was "part of a's aggregate". tests/test_fix6_domains.py has the case with two domains, which asks."""
    from fabric_backend import domains
    tables = [{"name": n, "key": ["id"]} for n in ("a", "z")] + [{"name": "m", "key": ["a_id", "z_id"]}]
    rels = [{"source": "m", "source_cols": [f"{t}_id"], "target": t, "target_cols": ["id"], "rule": "R1"} for t in ("z", "a")]
    d = domains.propose(tables, rels)
    assert d["domains"][0]["reasons"]["m"].startswith("between a and z, which are in this domain too: ")


def test_the_links_between_a_persons_four_domains_are_counted():
    r = M.run()
    assert sorted(t for ts in M.CUT.values() for t in ts) == sorted(set(M.COLUMNS) - {"status_log"})
    got = {(c["source"], c["target"]): (c["consumer"], c["provider"], c["rows_with_value"], c["orphans"]) for c in r["crossing"]}
    assert got == {("invoices", "customers"): ("finance", "sales", 34, 0), ("invoices", "orders"): ("finance", "sales", 34, 0),
                   ("shipments", "orders"): ("logistics", "sales", 30, 0),
                   ("order_lines", "products"): ("sales", "product catalogue", 81, 0),
                   ("shipment_lines", "products"): ("logistics", "product catalogue", 60, 3),
                   ("stock_levels", "products"): ("logistics", "product catalogue", 22, 2)}
    md = _md(MESH)
    assert len(r["confirmed"]["interfaces"]) == 2 and len({v[:2] for v in got.values()}) == 4
    assert "Two domains had 2 links between them. Four domains have 6, between four pairs of teams." in md
    assert "The 5 rows that find nothing are in logistics: 3 shipment lines and 2 stock levels." in md
    key = next(k for k in r["counts"]["keys"] if k["table"] == "products")
    assert key["verdict"] == "unique in all 10 rows" and "unique in all 10 rows" in md
    for part in (M.cut_md(), M.crossing_md(), M.rule_md()):
        assert re.sub(r"\s+", " ", part) in md
    from fabric_backend import domain_cut                               # FIX6: the page's cut is domain_draft's own answer
    said = domain_cut.read(r["plan"], {k: list(v) for k, v in M.CUT.items()}, r["counts"])
    assert sorted((i["source"], i["target"]) for i in said["interfaces"]) == sorted(got)
    assert said["cut"]["crossing"]["links"] == 6 and sum(x["rows_that_find_nothing"] for x in said["cut"]["crossing"]["pairs"]) == 5
    assert said["cut"]["not_in_a_domain"] == ["status_log"]


def test_counted_rows_do_not_rename_a_domain_as_the_page_says():
    r = M.run()                                                         # FIX6: counting called the second one warehouses
    assert _domains(r["checked"]) == _domains(r["confirmed"]) and set(_domains(r["checked"])) == {"orders", "products"}
    ids = [{n: yaml.safe_load(c)["id"] for n, c in r[k]["contracts"].items()} for k in ("checked", "confirmed")]
    assert ids[0] == ids[1] and "the proposal has the same domains, names and contract ids as before" in _md(MESH)


def test_the_contracts_own_sql_gives_the_same_counts_on_the_same_rows():
    r = M.run()
    want = {(x["source"], tuple(x["columns"])): x["orphans"] for x in r["counts"]["relationships"]}
    src, seen = M.source(), {}
    try:
        for text in r["checked"]["contracts"].values():
            for obj in yaml.safe_load(text)["schema"]:
                for rule in obj.get("quality", []):
                    if rule["type"] == "sql":
                        got = list(src.execute(rule["query"]))[0]
                        col = rule["name"][len(obj["name"]) + 1:-len("_no_orphans")]
                        seen[(obj["name"], (col,))] = list(got.values())[0] if isinstance(got, dict) else got[0]
    finally:
        src.close()
    assert seen == want and sum(seen.values()) == 5


@pytest.mark.parametrize("path,domains", [(DDD, ("orders", "products")), (MESH, tuple(M.CUT))])
def test_each_page_has_a_figure_for_a_wide_and_a_narrow_screen_with_its_text(site, path, domains):
    art = _article(site, path)
    svgs = re.findall(r'<svg class="cx-svg cx-svg-fit" viewBox="0 0 (\d+) \d+"[^>]*role="img" aria-label="([^"]+)">(.*?)</svg>', art, re.S)
    assert len(svgs) == 2 and int(svgs[1][0]) <= 360                    # the narrow one is not scaled down at 390 px
    for _w, said, body in svgs:
        assert all(x in said for x in domains) and "nothing" in said if path == MESH else "Interface:" in said
        assert body.count('marker-end="url(#') == (4 if path == MESH else 2)
    ids = re.findall(r'<marker id="([^"]+)"', art)
    assert len(ids) == len(set(ids)) == 2


def test_the_four_concept_pages_link_to_each_other_and_are_found(site):
    for a in FOUR:
        links = set(re.findall(r'href="([^"#]+)', _article(site, a)))
        assert not [b for b in FOUR if b != a and b not in links], a
    llms, full, sitemap = (site.get(x).text for x in ("/llms.txt", "/llms-full.txt", "/sitemap.xml"))
    for a in (DDD, MESH):
        assert f"(https://krusgraph.test{a})" in llms and f"<loc>https://krusgraph.test{a}</loc>" in sitemap
        assert next(x["title"] for x in docs_pages() if x["path"] == a) in full
    repo = (__import__("pathlib").Path(__file__).parent.parent / "docs" / "DOMAINS.md").read_text(encoding="utf-8")
    assert all(f"https://krusgraph.com{a})" in re.sub(r"\s+", "", repo) for a in FOUR)


@pytest.mark.parametrize("path", [DDD, MESH])
def test_the_page_cites_dated_sources_only_and_makes_no_claim_about_trials(site, path):
    art = _article(site, path)
    heads = [unescape(re.sub(r"<[^>]+>", "", h)) for h in re.findall(r"<h2[^>]*>(.*?)</h2>", art, re.S)]
    assert "Sources" in heads and not [h for h in heads if h.startswith("Not ")]
    links = [unescape(x) for x in re.findall(r'href="(https?://[^"]+)"', art)]
    assert links and all(re.match(r"https://(learn\.microsoft\.com/en-us|docs\.aws\.amazon\.com|github\.com/Krusmaster/fabric-backend)/", x) for x in links)
    sources = art[art.index(">Sources<"):]
    assert "28 December 2026" in sources
    assert {x for x in links if "github.com" not in x} == {unescape(x) for x in re.findall(r'href="(https?://[^"]+)"', sources) if "github.com" not in x}
    text = unescape(re.sub(r"<[^>]+>", " ", art))
    # the owner's rule of 28 December 2026: public pages neither say that something is untried nor imply that it was tried
    for banned in (r"\bnot (?:yet )?(?:tried|read|run|verified|tested)\b", r"\b(?:tested|verified)\b", r"\bSAFe\b", r"\bPI planning\b", r"\bcertified\b", r"\bpartners?\b", r"\bproven\b", r"\bvalidated\b", r"\bpric\w+",
                   r"\bfaster\b", r"\bsav(?:e|es|ing)\b", r"\bseamless\b", r"[€$£]\s?\d"):
        assert not re.search(banned, text), banned
