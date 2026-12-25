"""TROUBLE1 (25 December 2026): the docs page "When a call fails" (/docs/reference/when-a-call-fails) and the error
kinds of the code are the same list.

The kinds of the code are collected here, not typed: the keys of `errors.HINTS` (the registry `errors._answer` reads),
plus every literal `kind` of a dict that also has an `error` key (the answer format) in the modules an MCP tool call
passes through: the tools themselves (server.py, mcp_server.py), `errors.safe`, and what the wrapper around every tool
answers with (limits, entitlements, billing, demo_capacity, switches, tenant_access). The page has one `#### `kind``
section per kind, each with a JSON example of that kind, and no section for a kind the code lacks."""
import ast
import json
import re
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from fabric_backend import errors, server

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "fabric_backend"
MODULES = ("errors.py", "server.py", "mcp_server.py", "limits.py", "entitlements.py", "billing.py", "demo_capacity.py",
           "switches.py", "tenant_access.py")
PATH = "/docs/reference/when-a-call-fails"
TITLE = "### When a call fails"


def _literal_kinds(path: Path) -> set[str]:
    """Each literal `kind` of a dict display that also has the key `error`. A kind passed on from elsewhere
    (`exc.kind`, `said.get("kind")`) names no new kind and is left out."""
    out = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if not isinstance(node, ast.Dict):
            continue
        keys = [k.value if isinstance(k, ast.Constant) else None for k in node.keys]
        if "kind" in keys and "error" in keys:
            value = node.values[keys.index("kind")]
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                out.add(value.value)
    return out


def code_kinds() -> set[str]:
    kinds = set(errors.HINTS)
    for name in MODULES:
        kinds |= _literal_kinds(PKG / name)
    return kinds


def _section() -> str:
    text = (PKG / "page_templates" / "DOCS.md").read_text(encoding="utf-8")
    start = text.index(TITLE + "\n")
    end = re.search(r"^#{2,3} ", text[start + len(TITLE):], re.M)
    return text[start:start + len(TITLE) + end.start()] if end else text[start:]


def _parts() -> dict[str, str]:
    """kind -> the text of its section (from its `#### `kind`` heading to the next heading)."""
    pieces = re.split(r"^#### `([a-z_]+)`[^\n]*\n", _section(), flags=re.M)
    return dict(zip(pieces[1::2], pieces[2::2]))


def test_the_collector_finds_the_known_kinds():
    kinds = code_kinds()
    for known in ("not_found", "no_access", "capacity", "sign_in", "consent", "schema_not_found", "timeout",
                  "rate_limited", "time_limit", "schema_ambiguous", "switched_off", "capacity_starting", "upgrade"):
        assert known in kinds, known
    assert len(kinds) >= len(errors.HINTS) and all(re.fullmatch(r"[a-z_]+", k) for k in kinds), sorted(kinds)


def test_every_kind_of_the_code_has_a_section_and_the_page_lists_no_other():
    headings = re.findall(r"^#### `([a-z_]+)`", _section(), flags=re.M)
    assert len(headings) == len(set(headings)), sorted(h for h in headings if headings.count(h) > 1)
    kinds = code_kinds()
    assert sorted(kinds - set(headings)) == [], "kinds of the code without a section on the page"
    assert sorted(set(headings) - kinds) == [], "sections for kinds the code does not answer with"


@pytest.mark.parametrize("kind", sorted(code_kinds()))
def test_each_section_has_an_example_answer_of_its_kind(kind):
    part = _parts()[kind]
    blocks = re.findall(r"```json\n(.*?)```", part, re.S)
    assert blocks, kind
    for block in blocks:
        answer = json.loads(block)
        assert answer["kind"] == kind and isinstance(answer["error"], str) and answer["error"], kind
    assert re.search(r"^\*\*When:\*\*", part, re.M) and re.search(r"^\*\*What to do:\*\*", part, re.M), kind


def test_a_hint_quoted_from_the_registry_is_the_registrys_own():
    """An example whose hint starts like the registry's hint for that kind carries it whole, so the page cannot drift
    from `errors.HINTS` in the middle of a sentence."""
    seen = 0
    for kind, part in _parts().items():
        for block in re.findall(r"```json\n(.*?)```", part, re.S):
            hint = json.loads(block).get("hint", "")
            base = errors.HINTS.get(kind, "")
            if base and hint[:40] == base[:40]:
                assert hint.startswith(base), kind
                seen += 1
    assert seen >= 15, seen


@pytest.fixture(scope="module")
def client():
    mp = pytest.MonkeyPatch()
    mp.setenv("PRODUCT_NAME", "Krusgraph")
    mp.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    with TestClient(server.build_app()) as c:
        yield c
    mp.undo()


def test_the_page_is_served_and_is_in_the_menu_the_sitemap_and_llms_txt(client):
    page = client.get(PATH)
    assert page.status_code == 200 and "When a call fails" in page.text and "{{" not in page.text
    assert f'href="{PATH}"' in client.get("/docs").text
    assert "https://krusgraph.test" + PATH in re.findall(r"<loc>([^<]+)</loc>", client.get("/sitemap.xml").text)
    assert f"(https://krusgraph.test{PATH})" in client.get("/llms.txt").text
    md = client.get(PATH + ".md")
    assert md.status_code == 200 and "{{" not in md.text
    assert TITLE in client.get("/llms-full.txt").text
    for kind in code_kinds():
        assert f"<code>{kind}</code>" in page.text, kind


def test_every_internal_link_on_the_page_answers(client):
    page = client.get(PATH).text
    article = page[page.index('<article class="prose docs">'):page.index("</article>")]
    hrefs = set(re.findall(r'href="(/[^"]*)"', article))
    assert hrefs
    for href in sorted(hrefs):
        target, _, frag = href.partition("#")
        got = client.get(target or PATH)
        assert got.status_code == 200, href
        if frag:
            assert f'id="{frag}"' in got.text, href


def test_troubleshooting_and_first_time_errors_point_to_the_page(client):
    for path in ("/docs/troubleshooting", "/docs/get-started/first-time-errors"):
        assert f'href="{PATH}"' in client.get(path).text, path
