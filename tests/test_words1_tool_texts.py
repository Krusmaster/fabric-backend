"""WORDS1 (25 December 2026): the claim words the round rules ban, outside the docs pages (tests/test_qa3_docs_links.py
keeps them off the docs pages).

What is read here is what a person or an agent gets from the server, not the source:
- the MCP server's instructions, and every tool's description, title and parameter descriptions, with the default
  listing and with every tool listed (KRUSGRAPH_ADVANCED_TOOLS=1);
- the guides this round reworded: /start and /mcp/connect, with client registration off and on, and the page a personal
  Microsoft account gets on the trial path (marketplace.py);
- create_report's answer note, the two status sentences of tool_status.py and the two sketches whose words changed.

ALLOWED lists the uses that are not the claim the rule bans, each with its reason. An entry that matches nothing fails,
so the list cannot outlive the text it excuses.
"""
import asyncio
import html as _html
import inspect
import re
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from fabric_backend import marketplace, server, tool_status

STATIC = Path(server.__file__).parent / "static"

# The round rules' list: time, speed and saving claims, and the claim words.
BANNED = re.compile(
    r"\b(?:faster|fastest|quicker|quickly|instantly|in (?:seconds|minutes)|saves|savings?|time-saving|proven|"
    r"integrated with|works with|partners?|certified|generally available|validated|the only|seamless(?:ly)?|one-click|"
    r"self-learning|stores nothing|verified|official(?:ly)?)\b|\bGA\b", re.I)
GA = re.compile(r"\bga\b")                                   # "GA" is the status word; lower case is no word of these texts

# (where it applies, a regex over the text, the reason). "tools" is the instructions and the tool texts, "pages" the guides
# (no entry: the guides need none today).
ALLOWED = [
    ("tools", r"read back by verify_build as verified",
     "verify_build's own state name for an item it read back, in the dated live-test sentence of the instructions."),
    ("tools", r"Returns JSON per item: verified, differs or not checked",
     "The three state names verify_build answers with; the tool name and its states are identifiers."),
    ("tools", r"Default: the only schema with tables",
     "Plain English for a source with one schema; no comparison with another product."),
    ("tools", r"partner functions",
     "SAP's own term for the roles on a sales document (sold-to, ship-to, payer); no partnership of Krusgraph."),
]


def _flat(text) -> str:
    return " ".join(str(text or "").split())


def _plain(markup: str) -> str:
    """A page's prose: scripts, styles and code are not prose (as in tools/docs_lint.py); tags out, entities read."""
    markup = re.sub(r"<(script|style|code|pre)\b.*?</\1>", " ", markup, flags=re.S | re.I)
    return _flat(_html.unescape(re.sub(r"<[^>]+>", " ", markup)))


def _hits(text: str, where: str, used: set) -> list[str]:
    """The banned words left in `text` once the allowed uses for `where` are taken out, each with the words around it."""
    for i, (kind, pattern, _why) in enumerate(ALLOWED):
        if kind == where:
            text, n = re.subn(pattern, " ", text)
            if n:
                used.add(i)
    return [text[max(0, m.start() - 60):m.end() + 40] for m in BANNED.finditer(text)
            if not (GA.fullmatch(m.group(0).lower()) and m.group(0) != "GA")]


def _tool_texts() -> dict[str, str]:
    texts = {"instructions": _flat(server.mcp.instructions)}
    for tool in asyncio.run(server.mcp.list_tools()):
        texts[tool.name] = _flat(tool.description)
        texts[f"{tool.name} (title)"] = _flat(getattr(tool, "title", "") or "")
        for name, p in tool.input_schema.get("properties", {}).items():
            texts[f"{tool.name}.{name}"] = _flat(p.get("description", ""))
    return texts


@pytest.mark.parametrize("advanced", ["", "1"], ids=["default-listing", "every-tool-listed"])
def test_instructions_and_tool_texts_hold_no_claim_word(monkeypatch, advanced):
    monkeypatch.setenv("KRUSGRAPH_ADVANCED_TOOLS", advanced)
    texts = _tool_texts()
    assert len(texts) > 40 and texts["instructions"], "the listing was not read"
    if advanced:
        assert "sap_pack_draft" in texts                    # a tool outside the default listing is read too
    found = {name: hits for name, text in texts.items() if (hits := _hits(text, "tools", set()))}
    assert not found, found


@pytest.fixture(params=["", "1"], ids=["registration-off", "registration-on"])
def site(request, monkeypatch):
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    monkeypatch.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    monkeypatch.setenv("CONTACT_EMAIL", "hello@krusgraph.test")
    monkeypatch.setenv("ENTRA_CLIENT_ID", "cid-123")
    monkeypatch.setenv("KRUSGRAPH_CLIENT_REGISTRATION", request.param)
    with TestClient(server.build_app()) as c:
        yield c, request.param


def _main(page: str) -> str:
    m = re.search(r"<main\b.*?</main>", page, flags=re.S)
    return m.group(0) if m else page


def test_the_guides_hold_no_claim_word(site):
    client, registration = site
    read = 0
    for path in ("/start", "/mcp/connect"):
        r = client.get(path, headers={"accept": "text/html"})
        if path == "/mcp/connect" and not registration:
            assert r.status_code == 404                     # the page is served only with client registration on (CG1)
            continue
        assert r.status_code == 200, path
        prose = _plain(_main(r.text))
        assert len(prose) > 500, path
        assert not (hits := _hits(prose, "pages", set())), (path, hits)
        read += 1
    assert read == (2 if registration else 1)


def test_the_reworded_sentences_say_what_the_code_does(site):
    client, registration = site
    start = _plain(client.get("/start", headers={"accept": "text/html"}).text)
    if registration:
        assert "sign-in that uses your own Fabric permissions" in start
        connect = _plain(client.get("/mcp/connect", headers={"accept": "text/html"}).text)
        assert "each of them signs in and uses their own permissions" in connect
    assert "works with" not in start.lower()


def test_the_personal_account_page_and_the_report_note_hold_no_claim_word():
    """Two texts that need a sign-in or a Fabric call to be answered, so they are read where they are written: the string
    literals of the function, comments and docstrings left out."""
    used: set = set()
    for fn, said in ((marketplace, "Krusgraph reads the Microsoft Fabric of a work or school account."),
                     (server, "is checked against Microsoft's published PBIR schemas in the tests and has not run live.")):
        source = inspect.getsource(fn)
        assert said in source
        at = source.index(said)
        near = source[max(0, at - 600):at + len(said) + 300]
        assert not (hits := _hits(_plain(near), "none", used)), hits


def test_the_status_sentences_hold_no_claim_word():
    used: set = set()
    button = tool_status.BUTTON_NOTE.format(button="Add to VS Code", client="VS Code")
    assert "checked by the founder on" in button
    api = tool_status.create_api_status()
    for text in (button, api):
        assert not (hits := _hits(text, "none", used)), hits


@pytest.mark.parametrize("name", ["cj-layers.svg", "cj-layers-portrait.svg"])
def test_the_layers_sketch_holds_no_claim_word(name):
    svg = (STATIC / name).read_text(encoding="utf-8")
    label = re.search(r'aria-label="([^"]*)"', svg).group(1)
    words = _html.unescape(label) + " " + _plain(svg)
    assert "runs with that user's permissions" in _flat(words)
    assert not (hits := _hits(words, "none", set())), hits


def test_every_allowed_use_still_exists(monkeypatch):
    """Runs the readers itself, so the result does not depend on test order or on -n: an entry that excuses nothing fails."""
    used: set = set()
    monkeypatch.setenv("KRUSGRAPH_ADVANCED_TOOLS", "1")
    for text in _tool_texts().values():
        _hits(text, "tools", used)
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    monkeypatch.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    monkeypatch.setenv("ENTRA_CLIENT_ID", "cid-123")
    monkeypatch.setenv("KRUSGRAPH_CLIENT_REGISTRATION", "1")
    with TestClient(server.build_app()) as client:
        for path in ("/start", "/mcp/connect"):
            _hits(_plain(_main(client.get(path, headers={"accept": "text/html"}).text)), "pages", used)
    unused = [ALLOWED[i][1] for i in range(len(ALLOWED)) if i not in used]
    assert not unused, unused
    assert all(len(why) > 20 for _kind, _pattern, why in ALLOWED)
