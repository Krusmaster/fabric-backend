"""Round AGT2 (4 December 2026): the machine-readable side of being found and picked by AI agents.

- tests/data/tool_selection_eval.jsonl: realistic prompts (English and Swedish, business and technical wording) and the
  tool a good agent should pick first. Every expected tool exists; a guided-path tool (listing "default") is in the
  default tools/list and an advanced one is not. Offline: the listing is tests/golden/hosted_listing.json, which
  tests/test_lfd5_propose.py keeps equal to the server's own listing byte for byte. No LLM is called.
- A lexical check: after stop words, does the prompt share a key term with the expected tool's name, title and
  description? The prompts that share none are findings, frozen in LEXICAL_MISSES so that a description edit that loses
  a prompt's words, or one that wins them, shows up here. They are not made to pass by adding keywords.
- The README's first screen: what it is, who it is for, the MCP URL, and the default tools' status words as
  tool_status.readme_glance_md() renders them.
- The discovery routes that already exist (llms.txt, llms-full.txt, sitemap, robots.txt, the MCP Server Card, the AI
  Catalog, security.txt) answer, and the home page carries schema.org SoftwareApplication JSON-LD; their detailed tests
  are in test_se1_crawlers.py, test_site.py and test_ai1_ai_readable.py.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.robotparser import RobotFileParser

import pytest

from fabric_backend import discovery, server, tool_listing, tool_status

ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / "tests" / "data" / "tool_selection_eval.jsonl"
GOLDEN = json.loads((ROOT / "tests" / "golden" / "hosted_listing.json").read_text(encoding="utf-8"))
TOOLS = {t["name"]: t for t in GOLDEN["tools"]}
ROWS = [json.loads(line) for line in EVAL.read_text(encoding="utf-8").splitlines() if line.strip()]


# ------------------------------------------------------------------ the eval set -------------------------------------

def test_the_eval_set_has_40_to_60_prompts_in_both_languages_and_both_registers():
    assert 40 <= len(ROWS) <= 60
    assert len({r["id"] for r in ROWS}) == len(ROWS)
    for r in ROWS:
        assert set(r) == {"id", "lang", "register", "prompt", "expected_tool", "listing"}, r["id"]
        assert r["lang"] in {"en", "sv"} and r["register"] in {"business", "technical"} and r["listing"] in {"default", "advanced"}
        assert r["id"].startswith(f"{r['lang']}-{r['register'][0]}"), r["id"]
    combos = {(r["lang"], r["register"]) for r in ROWS}
    assert combos == {("en", "business"), ("en", "technical"), ("sv", "business"), ("sv", "technical")}
    assert sum(r["lang"] == "sv" for r in ROWS) >= 15


def test_every_expected_tool_exists_and_has_a_status():
    for r in ROWS:
        assert r["expected_tool"] in TOOLS, r
        assert r["expected_tool"] in tool_status.STATUS, r


def test_guided_path_tools_are_in_the_default_listing_and_advanced_ones_are_not():
    assert sorted(GOLDEN["default"]) == sorted(tool_listing.DEFAULT)
    for r in ROWS:
        listed = r["expected_tool"] in GOLDEN["default"]
        assert listed == (r["listing"] == "default"), r
        assert listed == tool_listing.listed(r["expected_tool"], {}), r
    # most of the guided path is exercised by at least one prompt
    assert len({r["expected_tool"] for r in ROWS if r["listing"] == "default"}) >= 14


# ------------------------------------------------------------------ the lexical check --------------------------------

STOP = set("""a an and are as at be by can could did do does each for from give have here how i if in into is it its
me my of on or our please run show so some than that the their them these this to up us use want we what when which
who why will with would you your just get set need make tell new last ask over about there one all any let
och att det en ett är vi jag du har kan med för på av om vad vilka hur ur till ihop mot när blir så som vår vårt våra
ta fram här från bort mig ha få skriv visa kör gör kolla""".split())
GENERIC = {"fabric", "data", "datan", "table", "tables", "tabell", "tabeller", "tabellen", "tabellerna"}   # in nearly every description
SUFFIXES = ("ings", "ing", "ions", "ion", "ies", "es", "ed", "s", "erna", "arna", "orna", "en", "et", "er", "ar", "or", "na")


def _stem(w: str) -> str:
    """A crude English and Swedish stem: one common suffix off, then the first five letters (ontologi ~ ontology)."""
    for s in SUFFIXES:
        if w.endswith(s) and len(w) - len(s) >= 4:
            w = w[:-len(s)]
            break
    return w[:5]


def _terms(text: str) -> set[str]:
    return {_stem(w) for w in re.findall(r"[a-zåäöé0-9]+", text.lower()) if len(w) >= 3 and w not in STOP and w not in GENERIC}


def _tool_terms(name: str) -> set[str]:
    t = TOOLS[name]
    return _terms(" ".join((name.replace("_", " "), t.get("annotations", {}).get("title", ""), t.get("description", ""))))


def lexical() -> list[dict]:
    """Per prompt: the shared terms, and the expected tool's rank among all tools by shared terms (1 = none share more)."""
    out = []
    for r in ROWS:
        p = _terms(r["prompt"])
        score = {n: len(p & _tool_terms(n)) for n in TOOLS}
        mine = score[r["expected_tool"]]
        out.append({"id": r["id"], "tool": r["expected_tool"], "shared": sorted(p & _tool_terms(r["expected_tool"])),
                    "rank": 1 + sum(s > mine for s in score.values())})
    return out


# The findings of 4 December 2026 (round AGT2): prompts that share no key term with their tool's description.
LEXICAL_MISSES = {
    "en-b01": "'What can you do' is all function words; start's description has the phrase, a term check cannot see it",
    "en-b09": "lineage says 'what a change to it reaches', not rename, column, break or impact",
    "sv-b02": "the descriptions are English only: omsättning, dubbelt, koppla",
    "sv-b07": "påverkas, kolumn: English only",
    "sv-b11": "rapport, byggd, rätt: English only",
    "sv-b12": "dokumentation, kolumner, överlämning: English only",
    "sv-t05": "rader: English only",
    "sv-t06": "arbetsytor (workspaces): English only",
}


def test_lexical_misses_are_the_recorded_findings():
    misses = {x["id"] for x in lexical() if not x["shared"]}
    assert misses == set(LEXICAL_MISSES), (
        f"new misses: {sorted(misses - set(LEXICAL_MISSES))}; now matching: {sorted(set(LEXICAL_MISSES) - misses)}. "
        "Record a change of wording here; do not add keywords to a description to make a prompt pass.")


def test_most_english_prompts_rank_their_tool_first():
    en = [x for x in lexical() if x["id"].startswith("en-")]
    first = [x for x in en if x["rank"] == 1 and x["shared"]]
    assert len(first) >= 0.8 * len(en), [x for x in en if x not in first]


# ------------------------------------------------------------------ README first screen ------------------------------

def test_the_readme_first_screen_says_what_who_how_and_the_status_words():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    head = readme[:readme.index(tool_status.GLANCE_END) + len(tool_status.GLANCE_END)]
    assert len(head.splitlines()) <= 20                                                # one screen
    for words in ("**What it is**", "MCP server for Microsoft Fabric", "**Who it is for**", "**How to connect**",
                  "not affiliated with Microsoft"):
        assert words in head, words
    server_json = json.loads((ROOT / "server.json").read_text(encoding="utf-8"))
    assert f"`{server_json['remotes'][0]['url']}`" in head
    block = tool_status.GLANCE_BEGIN + head.split(tool_status.GLANCE_BEGIN, 1)[1]
    assert block == tool_status.readme_glance_md(), \
        "README.md's glance block is stale: paste fabric_backend.tool_status.readme_glance_md() between the markers"
    for name in tool_listing.DEFAULT:
        assert f"`{name}`" in block, name
    lowered = head.lower()
    for banned in ("partner", "certified", "endorsed", "generally available", "chatgpt", "faster", "saves", "cost"):
        assert banned not in lowered, banned


def test_agents_md_points_at_contributing_and_the_generated_files():
    text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "CONTRIBUTING.md" in text and "readme_glance_md()" in text and "tool_listing.py" in text
    for path in re.findall(r"`((?:fabric_backend|tests|tools|deploy|docs)/[\w./-]+\.\w+)`", text):
        assert (ROOT / path).exists(), path


# ------------------------------------------------------------------ the discovery routes that exist ------------------

@pytest.fixture
def client(monkeypatch):
    from starlette.testclient import TestClient
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    monkeypatch.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    with TestClient(server.build_app()) as c:
        yield c


ROUTES = {"/llms.txt": "text/plain", "/llms-full.txt": "text/plain", "/sitemap.xml": "application/xml",
          "/robots.txt": "text/plain", "/mcp/server-card": discovery.SERVER_CARD_TYPE,
          "/.well-known/ai-catalog.json": discovery.AI_CATALOG_TYPE, "/.well-known/security.txt": "text/plain"}


def test_each_discovery_route_answers_with_its_type(client):
    for path, kind in ROUTES.items():
        r = client.get(path)
        assert r.status_code == 200 and r.headers["content-type"].startswith(kind), path


def test_ai_crawlers_may_read_the_docs_and_the_discovery_files(client):
    rp = RobotFileParser()
    rp.parse(client.get("/robots.txt").text.splitlines())
    for bot in discovery.AI_CRAWLERS:
        for path in ("/", "/docs", "/docs/facts", "/llms.txt", "/llms-full.txt", "/mcp/server-card"):
            assert rp.can_fetch(bot, f"https://krusgraph.test{path}"), (bot, path)


def test_the_home_page_has_software_application_json_ld_and_llms_full_has_the_docs(client):
    html = client.get("/").text
    blocks = [json.loads(b) for b in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)]
    app = next(b for b in blocks if b.get("@type") == "SoftwareApplication")
    assert app["name"] == "Krusgraph" and app["url"] == "https://krusgraph.test/"
    full = client.get("/llms-full.txt").text
    assert "<!-- https://krusgraph.test/docs.md -->" in full and "/docs/answers/" in full
