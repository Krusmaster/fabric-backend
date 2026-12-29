"""TEXT1 (28 December 2026): what a visitor reads says what Krusgraph does, not that nobody has tried it yet.

The rule and its exceptions are in tools/plain_words.py. tools/docs_lint.py runs it over every page the site renders, in
each of its modes; this file runs it over what no page renders: the guides in docs/ that the site and the README link to,
README.md, INSTALL.md, the sources of the docs pages, and the words drawn in the sketches. It also holds that each
exception is needed and that no limit came back as a claim."""
import html
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import plain_words  # noqa: E402

TEMPLATES = ROOT / "fabric_backend" / "page_templates"
PAGES = [p for p in sorted(TEMPLATES.rglob("*")) if p.suffix in (".md", ".html")
         and p.name not in ("TRUST.md", "PRIVACY.md", "SECURITY-POLICY.md", "WORKLOAD-ATTESTATION.md", "accessibility.html",
                            "terms.html", "cookies.html", "SAP_PACK_TABLE.md", "TOOL_EXAMPLES.md", "ALGORITHMS.md")]
SKETCHES = sorted((ROOT / "fabric_backend" / "static").rglob("*.svg"))
EXEMPT = set().union(*plain_words.EXEMPT_GUIDES.values())


def linked_guides() -> list:
    """The files in docs/ that a page of the site or README.md links to."""
    text = "\n".join(p.read_text(encoding="utf-8") for p in PAGES + sorted((ROOT / "fabric_backend").glob("*.py")))
    names = set(re.findall(r"blob/main/docs/([A-Z0-9][A-Za-z0-9-]*\.md)\b", text))
    names |= set(re.findall(r"\]\(docs/([A-Z0-9][A-Za-z0-9-]*\.md)\b", (ROOT / "README.md").read_text(encoding="utf-8")))
    return sorted(ROOT / "docs" / n for n in names - EXEMPT if (ROOT / "docs" / n).exists())


def prose(path: Path) -> str:
    """Without code: a tool's answer quoted in a code block keeps the tool's own words."""
    text = re.sub(r"<!--.*?-->|```.*?```", " ", path.read_text(encoding="utf-8"), flags=re.S)
    if path.suffix == ".svg":
        return " | ".join(html.unescape(x) for x in re.findall(r'(?:aria-label="|<(?:text|tspan|title|desc)\b[^>]*>)([^"<]+)', text))
    return text


@pytest.mark.parametrize("path", PAGES + linked_guides() + [ROOT / "README.md", ROOT / "INSTALL.md"],
                         ids=lambda p: str(p.relative_to(ROOT)))
def test_no_page_or_guide_says_what_is_not_tried(path):
    assert plain_words.hits(prose(path)) == []


def test_no_sketch_says_what_is_not_tried():
    assert {p.name: plain_words.hits(prose(p)) for p in SKETCHES if plain_words.hits(prose(p))} == {}


@pytest.mark.parametrize("said", [
    "Not yet tried live.", "This was not tried by us.", "It has not been run in Fabric.", "The pages were not read.",
    "The names are unverified.", "That is not verified.", "Never run against a workspace.", "Unit tests only.",
    "The page could not be opened from the session.", "A live run of these source types is still\npending."])
def test_the_rule_finds_a_disclaimer(said):
    assert plain_words.hits(said)


@pytest.mark.parametrize("said", ["It works with every database.", "Verified live.", "Tested by us.", "A proven pack."])
def test_the_rule_finds_the_opposite_claim(said):
    assert plain_words.hits(said)


@pytest.mark.parametrize("said", [
    "Creating it is experimental.", "The pack is not built.", "Read on 10 December 2026.", "Krusgraph does not read ABAP.",
    "The check marks the rest as not checked.", 'The page says "Its name is not verified".'])
def test_the_rule_leaves_product_status_and_answers(said):
    assert plain_words.hits(said) == []


def test_every_exempt_guide_exists_and_the_status_is_recorded():
    missing = [n for n in EXEMPT if not (ROOT / "docs" / n).exists() and not (ROOT / n).exists()]
    assert missing == []
    assert "## Limits moved here from the guides (TEXT1" in (ROOT / "docs" / "LIVE-TEST.md").read_text(encoding="utf-8")


def test_llms_full_is_read_without_the_exempt_pages_only():
    body = "<!-- https://krusgraph.com/docs.md -->\nA\n<!-- https://krusgraph.com/trust.md -->\nB\n<!-- https://krusgraph.com/choose.md -->\nC"
    assert plain_words.exempt_parts("/llms-full.txt", body).split() == [
        "<!--", "https://krusgraph.com/docs.md", "-->", "A", "<!--", "https://krusgraph.com/choose.md", "-->", "C"]
