"""OSSMIG1 (29 December 2026): the section "The semantic layer you already have" on /docs/concepts/in-a-move-to-microsoft-fabric.
The example's answer is migrate.plan_migration's own on made-up rows (fabric_backend/migration_page.py); pinned here with the
figure's counts and the words the section may not use."""
import re
from html import unescape

import pytest
from starlette.testclient import TestClient

from fabric_backend import migration_page as P, server
from fabric_backend.pages import docs_pages

PATH = "/docs/concepts/in-a-move-to-microsoft-fabric"


@pytest.fixture(scope="module")
def article():
    mp = pytest.MonkeyPatch()
    mp.setenv("PRODUCT_NAME", "Krusgraph")
    mp.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    with TestClient(server.build_app()) as c:
        page = c.get(PATH).text
    mp.undo()
    return page[page.index('id="the-semantic-layer-you-already-have"'):page.index("</article>")]


def test_the_example_is_the_codes_own_answer_with_the_switch_off(monkeypatch):
    monkeypatch.delenv("KRUSGRAPH_MIGRATION_SEMANTIC", raising=False)
    P.run.cache_clear()
    a = P.run()
    assert {e["relationship"]: e["declared_status"] for e in a["links"]} == {"orders_to_customers": "orphans", "lines_to_orders": "holds", "lines_to_products": "holds"}
    assert {x["metric"]: x["dax"] for x in a["model"]["measures"]} == {"total amount": "SUM('orders'[amount])", "orders with a payment flag": "COUNTA('orders'[paid])"}
    assert [x["metric"] for x in a["model"]["metrics_not_in_it"]] == ["amount per order"]
    md = next(x["md"] for x in docs_pages() if x["path"] == PATH)
    for part in (P.layer_md(), P.result_md(), P.says_md(), P.measure_md()):
        assert part in md


def test_the_figure_has_two_drawings_with_the_same_words_and_the_examples_counts(article):
    svgs = re.findall(r'<svg class="cx-svg cx-svg-fit" viewBox="0 0 (\d+) \d+"[^>]*role="img" aria-label="([^"]+)">(.*?)</svg>', article, re.S)
    assert len(svgs) == 2 and int(svgs[1][0]) <= 360 and svgs[0][1] == svgs[1][1]
    for _w, _said, body in svgs:
        words = re.findall(r">([^<>]+)</text>", body)
        assert words.count("2 links, 2 metrics") == 1 and words.count("1 link, 1 metric") == 1
        assert {"Semantic layer", "Ossie file", "Krusgraph", "Your rows", "Model draft", "Listed", "Not in the file"} <= set(words)
        assert "<image" not in body                                        # no logo
    assert "<img" not in article


def test_what_the_section_says_and_does_not_say(article):
    text = re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", article)))
    for part in ("meaning, not data", "moves no rows", "Rows, permissions, pipelines, code, reports", "off by default", "independent of the Apache Software Foundation"):
        assert part in text, part
    assert "Apache Ossie (incubating)" in text
    for banned in (r"\bcontributed\b", r"\baccepted\b", r"\bofficial", r"\bcertified\b", r"\bpartners?\b", r"\bproven\b", r"\bvalidated\b", r"\bverified\b", r"\bseamless", r"\bfaster\b",
                   r"\bnot (?:yet )?(?:tried|run|verified|tested)\b"):
        assert not re.search(banned, text, re.I), banned
