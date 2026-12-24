"""Round LIC1 (24 December 2026): the MIT cutoff is stated the same way everywhere.

LICENSE names the last commit whose code stays MIT; NOTICE and docs/LICENSING.md repeat that commit, and the MIT text
is kept as LICENSES/MIT-before-<date>.txt. If the cutoff commit is moved, these tests fail until every place agrees.
No network.
"""
from __future__ import annotations

import datetime as dt
import re
import subprocess
from pathlib import Path

import pytest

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


def test_archived_text_is_license_at_the_cutoff_commit():
    sha = _cutoff()
    try:
        out = subprocess.run(["git", "show", f"{sha}:LICENSE"], cwd=ROOT, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        pytest.skip("git is not available")
    if out.returncode != 0:
        pytest.skip(f"commit {sha[:8]} is not in this clone (a shallow checkout)")
    assert out.stdout == _mit_file().read_text(encoding="utf-8")
