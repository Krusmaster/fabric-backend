"""2026-12-26, round BACKUPTXT1: no public text says that backups are taken while none is.

The fact: the daily copy of Krusgraph's own tables to a second region (tools/table_backup.py, round BCDR2) is built and
dormant. Its switch, KRUSGRAPH_BACKUP, is a repository variable read by the scheduled workflow's gate job, which stops
there until the operator has done part A of docs/BCDR-REHEARSAL.md. No backup has been taken. docs/BCDR.md §5 and §7
already said so; the security questionnaire on /trust answered "Backups? Today, partly".

Here: with KRUSGRAPH_BACKUP unset, no served page and no public document carries a phrase that says backups are taken,
and the questionnaire rows say that none is taken today. The site's text is not driven by the switch: the server never
reads it, and "on" alone does not mean a copy was written (the gate also needs the storage account, the container and
the identity). So with KRUSGRAPH_BACKUP=on in the server's environment every page is byte for byte the same, and the
sentence is changed by hand once a backup has run. No test here reaches the network.
"""
from __future__ import annotations

import html as _html
import importlib.util
import re
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from fabric_backend import server

ROOT = Path(__file__).resolve().parent.parent
SWITCH = "KRUSGRAPH_BACKUP"

# The small phrase list: each says, in the present tense, that a backup exists or is being taken.
CLAIMS = [re.compile(p, re.I) for p in (
    r"\b(?:is|are|gets?|being) backed up\b",
    r"\bwe (?:take|make|keep|run|store|have) (?:(?:a|an|the|our|daily|nightly|regular|automatic|off-region) )*back[- ]?ups?\b",
    r"\bwe back up\b",
    r"\bback[- ]?ups? (?:is|are) (?:taken|made|kept|stored|written|run|running|on|in place|switched on|turned on)\b",
    r"\bback[- ]?ups? (?:run|runs) (?:daily|nightly|every)\b",
    r"\b(?:daily|nightly|regular|automatic|scheduled) back[- ]?ups? (?:is|are|run|runs|to)\b",
    r"\bbacked up (?:daily|nightly|every|to|in|outside)\b",
    r"\bcop(?:y|ies) (?:is|are) kept outside the region\b",
    r"Backups\?\s*\|?\s*Today\b",                       # the questionnaire's status cell, as text and as Markdown
)]
# A match is not a claim when its own sentence denies it or makes it depend on the setup.
DENIES = re.compile(r"\b(?:no|not|none|never|nothing|once|when|until|if|unless|would|can be|dormant|should)\b", re.I)

NOT_TODAY = "is taken today"                              # "No backup of … is taken today"
OFF = "it is not on today"

EXTRA = ("/llms.txt", "/llms-full.txt", "/docs.md", "/start.md", "/choose.md", "/trust.md", "/trust", "/it",
         "/security", "/privacy", "/support", "/terms")
DOCUMENTS = sorted({"README.md", "INSTALL.md", "AGENTS.md",
                    *(str(p.relative_to(ROOT)) for p in (ROOT / "docs").glob("*.md")),
                    *(str(p.relative_to(ROOT)) for p in (ROOT / "changelog.d").glob("*.md")),
                    *(str(p.relative_to(ROOT)) for p in (ROOT / "fabric_backend" / "page_templates").glob("*.md")),
                    *(str(p.relative_to(ROOT)) for p in (ROOT / "fabric_backend" / "page_templates").glob("*.html"))})
# What other tools do (docs/LANDSCAPE.md) and the audit of old wording are not statements about Krusgraph's service.
NOT_ABOUT_THE_SERVICE = {"docs/LANDSCAPE.md"}


def _text(body: str) -> str:
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", body)))


def claims(text: str) -> list[str]:
    """The phrases in text that say a backup is taken, each with its sentence; denied and conditional ones left out."""
    found = []
    for pattern in CLAIMS:
        for m in pattern.finditer(text):
            start = max(text.rfind(". ", 0, m.start()), text.rfind("|", 0, m.start()), text.rfind("\n", 0, m.start())) + 1
            ends = [i for i in (text.find(". ", m.end()), text.find("|", m.end()), text.find("\n", m.end())) if i >= 0]
            sentence = text[start:min(ends) if ends else len(text)]
            if pattern.pattern.startswith("Backups") or not DENIES.search(sentence):
                found.append(sentence.strip() or m.group(0))
    return found


def _site(registration: str, switch: str | None) -> dict[str, str]:
    mp = pytest.MonkeyPatch()
    mp.setenv("PRODUCT_NAME", "Krusgraph")
    mp.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    mp.setenv("CONTACT_EMAIL", "hello@krusgraph.test")
    mp.setenv("ENTRA_CLIENT_ID", "cid-123")
    mp.setenv("KRUSGRAPH_CLIENT_REGISTRATION", registration)
    if switch is None:
        mp.delenv(SWITCH, raising=False)
    else:
        mp.setenv(SWITCH, switch)
    out = {}
    try:
        with TestClient(server.build_app()) as c:
            sitemap = c.get("/sitemap.xml")
            assert sitemap.status_code == 200
            paths = {re.sub(r"^https?://[^/]+", "", u) or "/" for u in re.findall(r"<loc>(.*?)</loc>", sitemap.text)}
            assert len(paths) > 50, len(paths)
            for path in sorted(paths | set(EXTRA)):
                r = c.get(path, headers={"Accept": "text/html"})
                assert r.status_code == 200, path
                out[path] = r.text
    finally:
        mp.undo()
    return out


@pytest.fixture(scope="module", params=["", "1"], ids=["registration off", "registration on"])
def site(request) -> dict[str, str]:
    """Every page in the sitemap and the text versions, as served with KRUSGRAPH_BACKUP unset."""
    return _site(request.param, None)


def test_the_phrase_list_catches_a_claim_and_passes_a_denial():
    for said in ("Your data is backed up daily to a second region.", "We take daily backups of the sign-in table.",
                 "Backups are taken every night.", "Daily backups run at 02:23 UTC.",
                 "| 16 | Backups? | Today, partly | Your state lives in your Fabric |", "16 Backups? Today, partly Your state"):
        assert claims(said), said
    for said in ("No backup of our own records is taken today.", "A daily copy can be switched on by the operator; it is not on today.",
                 "The table is not backed up.", "Once part A is done, backups are taken every day.",
                 "| 16 | Backups? | Planned | No backup of our own records is taken today |"):
        assert not claims(said), said


def test_no_served_page_says_backups_are_taken(site):
    said = {path: found for path, body in site.items() if (found := claims(_text(body)))}
    assert not said, said


def test_the_questionnaire_says_that_no_backup_is_taken_today(site):
    for path in ("/trust", "/trust.md"):
        text = _text(site[path])
        row = text[text.index("Backups?"):text.index("Business continuity and disaster recovery?")]
        assert "Planned" in row and "Today" not in row.replace(NOT_TODAY, "").replace(OFF, ""), row
        assert "No backup of our own records" in row and NOT_TODAY in row and OFF in row, row
        assert "can be switched on by the operator" in row, row


def test_the_switch_changes_no_page(site, request):
    """The text is not switch-driven (see the module's docstring): "on" in the server's environment claims nothing."""
    registration = "1" if "registration on" in request.node.name else ""
    on = _site(registration, "on")
    assert on.keys() == site.keys()
    stamp = re.compile(r'nonce-[A-Za-z0-9+/=_-]+|nonce="[^"]*"')
    for path in ("/trust", "/trust.md", "/llms.txt", "/docs.md", "/it", "/privacy"):
        assert stamp.sub("", on[path]) == stamp.sub("", site[path]), path
    assert not {p: f for p, body in on.items() if (f := claims(_text(body)))}


@pytest.mark.parametrize("path", DOCUMENTS)
def test_no_public_document_says_backups_are_taken(path):
    if path in NOT_ABOUT_THE_SERVICE:
        pytest.skip("describes other tools, not Krusgraph's service")
    assert not claims((ROOT / path).read_text(encoding="utf-8")), path


def test_the_documents_that_answer_the_question_say_none_is_taken():
    flat = lambda p: re.sub(r"\s+", " ", (ROOT / p).read_text(encoding="utf-8"))     # noqa: E731
    pack = flat("docs/TRUST-PACK.md")
    row = pack[pack.index("| 16 | Backups?"):pack.index("| 17 |")]
    assert "| Planned |" in row and "No backup of Krusgraph's own records is taken today" in row and OFF in row
    assert "none is taken today" in flat("docs/SECURITY-SUPPLIER.md")
    assert "no backup has been taken and none is scheduled" in flat("docs/BCDR.md")
    assert "has not run against Azure" in flat("docs/BCDR-REHEARSAL.md") and "dormant until part A is done" in flat("docs/BCDR-REHEARSAL.md")
    fragment = ROOT / "changelog.d" / "2026-12-22-tbk1.md"
    log = flat("changelog.d/2026-12-22-tbk1.md") if fragment.exists() else flat("CHANGELOG.md")
    assert "no backup has been taken" in log and "the scheduled backup never started" not in log


def test_with_nothing_set_the_gate_reads_nothing():
    """What the texts rest on: with no variable set, the workflow's gate says the backup is not set up and stops."""
    spec = importlib.util.spec_from_file_location("table_backup_backuptxt1", ROOT / "tools" / "table_backup.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    assert tool.GATE_SWITCH == SWITCH
    for env in ({}, {SWITCH: "on"}):                      # the switch alone starts nothing
        result = tool.gate(env)
        assert result["go"] == "false" and "Nothing was read" in result["reason"], result
