"""Round LIC1 (24 December 2026): the MIT cutoff is stated the same way everywhere.

LICENSE names the last commit whose code stays MIT; NOTICE and docs/LICENSING.md repeat that commit, and the MIT text
is kept as LICENSES/MIT-before-<date>.txt. If the cutoff commit is moved, these tests fail until every place agrees.
No network and no git history: the archived text is compared with a recorded blob id (round SKIP1).
"""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

import pytest

from tests.blob_id import blob_id, blob_id_in_history

ROOT = Path(__file__).resolve().parent.parent
SHA = re.compile(r"\b[0-9a-f]{40}\b")
MIT_FILE = re.compile(r"LICENSES/MIT-before-(\d{4}-\d{2}-\d{2})\.txt")
# Files that state the cutoff or link the archived MIT text.
STATING = ["LICENSE", "NOTICE", "README.md", "docs/LICENSING.md"]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def _cutoff() -> str:
    lic = _read("LICENSE")
    block = lic[lic.index("Licensed Work:"):lic.index("Additional Use Grant:")]
    shas = SHA.findall(block)
    assert len(shas) == 1, shas
    return shas[0]


def _mit_file() -> Path:
    files = sorted((ROOT / "LICENSES").glob("MIT-before-*.txt"))
    assert len(files) == 1, files
    return files[0]


def test_notice_and_licensing_page_name_the_commit_license_names():
    sha = _cutoff()
    notice = _read("NOTICE")
    section1 = notice[notice.index("1. Which licence"):notice.index("2. Code that keeps")]
    assert SHA.findall(section1) == [sha]
    page = _read("docs/LICENSING.md")
    assert SHA.findall(page) == [sha]


def test_one_archived_mit_text_and_every_link_names_it():
    name = _mit_file().name
    for rel in STATING:
        found = MIT_FILE.findall(_read(rel))
        assert found, f"{rel} does not link LICENSES/{name}"
        assert {f"MIT-before-{d}.txt" for d in found} == {name}, rel


def test_the_date_in_the_file_name_is_the_date_notice_gives_the_commit():
    date = dt.date.fromisoformat(MIT_FILE.search(_read("NOTICE")).group(1))
    words = f"{date.day} {date:%B} {date.year}"
    notice = _read("NOTICE")
    assert f"{_cutoff()} ({words})" in " ".join(notice.split())
    assert words in _read("README.md")


def test_archived_text_is_the_mit_licence_and_no_draft_marker_is_left():
    mit = _mit_file().read_text(encoding="utf-8")
    assert mit.startswith("MIT License") and "Permission is hereby granted, free of charge" in mit
    for rel in ("LICENSE", "NOTICE", "docs/LICENSING.md"):
        text = _read(rel)
        assert "PROPOSED" not in text and "DRAFT" not in text and "not in effect" not in text.lower(), rel
    assert _read("LICENSE").startswith("Business Source License 1.1")


# Round SKIP1: the blob id git gives LICENSE at each cutoff commit this repository has had (`git rev-parse
# <commit>:LICENSE` prints it). The archived MIT text is compared with this id, so the check runs on every checkout,
# also CI's shallow one, where `git show <commit>:LICENSE` had the commit only if git fetched it during the test.
# Moving the cutoff means adding the new commit's id here.
LICENSE_BLOB_AT = {
    "1046e2e723ca726dfd7c2c0571dcfcdb72d3db31": "297dea20f1a6ea189c8a872d4e4738ff1471a117",
}


def _check_archived_text(mit_text: str, sha: str) -> None:
    assert sha in LICENSE_BLOB_AT, f"record `git rev-parse {sha}:LICENSE` in LICENSE_BLOB_AT"
    assert blob_id(mit_text.encode("utf-8")) == LICENSE_BLOB_AT[sha], \
        f"the archived MIT text is not LICENSE as commit {sha[:8]} has it"


def test_archived_text_is_license_at_the_cutoff_commit():
    sha = _cutoff()
    _check_archived_text(_mit_file().read_text(encoding="utf-8"), sha)
    # where the clone holds the commit, the recorded id is also checked against it (no fetch; see tests/blob_id.py)
    in_history = blob_id_in_history(ROOT, sha, "LICENSE")
    assert in_history in (None, LICENSE_BLOB_AT[sha])


def test_a_changed_archived_text_or_a_moved_cutoff_is_seen_without_history():
    mit = _mit_file().read_text(encoding="utf-8")
    sha = _cutoff()
    _check_archived_text(mit, sha)
    for changed in (mit.replace("free of charge", "for a fee"), mit + "\n", mit.replace("MIT License", "MIT Licence", 1)):
        assert changed != mit
        with pytest.raises(AssertionError, match="archived MIT text"):
            _check_archived_text(changed, sha)
    with pytest.raises(AssertionError, match="LICENSE_BLOB_AT"):
        _check_archived_text(mit, "0" * 40)                      # a cutoff commit nobody recorded
