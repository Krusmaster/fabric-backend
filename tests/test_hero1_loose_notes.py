"""HERO1 (17 December 2026): the home page's hero and three steps from the messaging round MSG1 (section 5), and the
three lines MSG1 section 5.6 found clashing with the site's own wording rules.

- The hero is the headline "Loose notes in. Checked connections out.", one sentence, one line about many tables, one
  primary button and the film (then the YouTube film, as before). The eyebrow, the second button and the connector
  address left it; the address is on /start (tests/test_w6_connect_home.py).
- The line about many tables names three hundred because the rules have been run on 300 synthetic tables:
  tests/test_compact_outputs.py::test_three_hundred_tables_answer_in_summary_form_and_stay_small (plan_backend,
  analyze_schema and list_tables on synth(300)) and examples/graph_map_measure (synth300: join_path matched the
  hand-written answer key in 17 of 17 questions). The test below ties the number to that measurement.
- The three steps: "It proposes. It counts. You say yes."
- Gone: "in under 10 minutes" in the demo film's title, "stores no table contents" as the claim of "Why Krusgraph" on
  /docs, and the vision film title "Far more with far less" (the film file is unchanged)."""
import json
import re
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from fabric_backend import pages, server

ROOT = Path(__file__).resolve().parents[1]

H1 = "Loose notes in. Checked connections out."
LEDE = "Krusgraph works out how your Fabric tables belong together, and counts it against your rows before anything is built."
MANY = "The same rules for a handful of tables or three hundred."
STEPS_H = "It proposes. It counts. You say yes."
BANNED = ("minute", "second", "hour", "fast", "quick", "instant", "save", "saving", "cost", "cheap", "scale", "any size",
          "proven", "the only", "seamless", "one-click", "self-learning", "certified", "partner", "official",
          "integrated with", "works with", "stores nothing", "nothing stored", "token")


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    monkeypatch.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    with TestClient(server.build_app()) as c:
        yield c


def _plain(h: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h)).strip()


def _hero(html: str) -> str:
    return re.search(r'<section class="hero">.*?</section>', html, re.S).group(0)


def _how(html: str) -> str:
    at = html.index('id="how"')
    return html[at:html.index("</section>", at)]


def test_the_hero_is_the_headline_the_sentence_the_line_one_button_and_the_film(client):
    hero = _hero(client.get("/").text)
    assert re.findall(r"<h1>(.*?)</h1>", hero) == [H1]
    assert f'<p class="lede">{LEDE}</p>' in hero
    assert f'<p class="hero-many muted">{MANY}</p>' in hero
    from fabric_backend.offering import MARKETPLACE_LISTING_URL
    # HOME2: beside the one primary button, the Marketplace listing; under them, the connector address again
    assert re.findall(r'<a class="btn ([^"]+)" href="([^"]+)"', hero) == [("primary", "/check"), ("ghost", MARKETPLACE_LISTING_URL)]
    assert 'class="eyebrow"' not in hero and 'id="connect-address"' in hero and 'id="connect-url"' in hero
    order = [hero.index(x) for x in ("<h1>", 'class="lede"', 'class="hero-many', "hero-ctas", 'id="connect-address"', 'id="film"', 'id="demo-film"')]
    assert order == sorted(order)
    # nothing else in the hero's text: headline, sentence, line, buttons, the address and its line of how, the film's
    # controls and the YouTube facade
    paras = re.findall(r"<p\b[^>]*>(.*?)</p>", hero, re.S)
    rest = [p for p in paras if "browser cannot play" not in p]
    assert rest[:2] == [LEDE, MANY] and len(rest) == 3 and rest[2].startswith("In Claude: ")


def test_the_hero_and_the_steps_keep_the_wording_rules(client):
    html = client.get("/").text
    how = _how(html)
    text = _plain(_hero(html).split('<div class="film')[0].replace("Krusgraph on Microsoft Marketplace", "") + how).lower()   # HOME2: the listing's name
    for word in BANNED:
        assert not re.search(rf"\b{re.escape(word)}", text), word
    assert "microsoft" not in text and "€" not in text


def test_three_hundred_is_the_largest_schema_the_rules_were_measured_on():
    """The number in MANY must match the measurement that backs it: synth300 in examples/graph_map_measure, which the
    compact-output tests also plan, and join_path matched every question of its answer key."""
    results = json.loads((ROOT / "examples/graph_map_measure/results.json").read_text(encoding="utf-8"))
    largest = max(results["schemas"], key=lambda s: s["tables"])
    assert largest["schema"] == "synth300" and largest["tables"] == 300 and "three hundred" in MANY
    key = largest["join_path_vs_answer_key"]
    assert key["first_path"] == key["of"] == 17
    compact = (ROOT / "tests/test_compact_outputs.py").read_text(encoding="utf-8")
    assert "def test_three_hundred_tables_answer_in_summary_form_and_stay_small" in compact and "synth(300)" in compact


def test_the_three_steps_propose_count_and_ask_for_a_yes(client):
    html = client.get("/").text
    how = _how(html)
    assert f"<h2>{STEPS_H}</h2>" in how and "Three steps" not in how
    assert re.findall(r"<h3>(.*?)</h3>", how) == ["It proposes", "It counts", "You say yes"]
    lines = re.findall(r'<h3>[^<]*</h3><p>(.*?)</p>', how)
    assert lines[0] == "Krusgraph reads your tables and proposes how they connect, by fixed rules that each link names."
    assert lines[1] == "Each proposal is counted against your rows. What is unclear, you decide."
    assert lines[2].startswith("A dry run shows what would be created. After a person’s yes, ")
    assert lines[2].endswith("builds a Power BI model and report, an API, or a data agent.")


def test_the_demo_film_title_has_no_time_claim(client):
    assert pages.DEMO_FILM_TITLE == "From raw data to checked relationships and the items you choose"
    html = client.get("/").text
    assert "minutes" not in pages.DEMO_FILM_TITLE and "in under 10 minutes" not in html


def test_why_krusgraph_says_what_is_kept_not_that_nothing_is(client):
    src = (ROOT / "fabric_backend/page_templates/DOCS.md").read_text(encoding="utf-8")
    why = src[src.index("## Why {{PRODUCT}}"):]
    why = why[:why.index("\n## ", 5)]
    assert "stores no table contents" not in why
    assert why.split("\n\n", 2)[1].startswith(
        "**{{PRODUCT}} does not save rows or values from your tables; what it does keep, such as a usage record per tool "
        "call without table or column names, is listed on [the IT page](/it#stored).**")
    it = client.get("/it").text
    assert 'id="stored"' in it and "A usage record per tool call" in it          # the page the sentence points at says so


def test_vision_film_three_has_a_neutral_title_and_the_same_film(client):
    film = next(f for f in pages.VISION_FILMS if f["id"] == "vision-film-less-waste")
    assert film["title"] == "3. Build only what the question needs" and film["mp4"].endswith("krusgraph-vision-less-waste.mp4")
    assert film["label"].startswith("Build only what the question needs: ")
    assert (ROOT / "fabric_backend/static/media/krusgraph-vision-less-waste.mp4").is_file()
    for f in pages.VISION_FILMS:
        assert "far less" not in (f["title"] + f["label"]).lower()
    assert "Far more with far less" not in client.get("/docs/why/vision").text
    assert "Far more with far less" not in (ROOT / "fabric_backend/page_templates/DOCS.md").read_text(encoding="utf-8")
