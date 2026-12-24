"""Round CL1 (22 December 2026): changelog fragments. A change adds changelog.d/<YYYY-MM-DD>-<round>.md with exactly
the line it would have added to CHANGELOG.md; tools/changelog.py checks them (--check), assembles them into
CHANGELOG.md and deletes them (--build), and `read()` gives CHANGELOG.md with the pending fragments in place, which is
what the tests that read the changelog use. Everything here runs on copies in tmp_path; the repository's own
CHANGELOG.md and changelog.d/ are only read."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from tests.changelog_text import ROOT, changelog_text, tool

LOG = """# Changelog

Dates are the commit dates on `main`.

## Not yet deployed

A paragraph about the section.

- Round OLD2: second (21 December 2026).
- Round OLD1: first (20 December 2026).

## 0.8.0

- Round ANCIENT: long ago.
"""


def repo(tmp_path: Path, frags: dict[str, str], log: str = LOG) -> Path:
    (tmp_path / "CHANGELOG.md").write_text(log, encoding="utf-8")
    d = tmp_path / "changelog.d"
    d.mkdir()
    (d / "README.md").write_text("# Changelog fragments\n\nNot a fragment.\n", encoding="utf-8")
    for name, text in frags.items():
        (d / name).write_text(text, encoding="utf-8")
    return tmp_path


def bullets(text: str) -> list[str]:
    return [ln for ln in text.split("\n## ")[1].splitlines() if ln.startswith("- ")]


# --check ------------------------------------------------------------------------------------------------------------

def test_good_fragments_pass_the_check(tmp_path):
    r = repo(tmp_path, {"2026-12-22-cl1.md": "- Round CL1: x.\n", "2026-12-22-a.b_c-2.md": "- A plain line.",
                        "2026-12-21-zz9.md": "- Round ZZ9: y.\n"})
    assert tool.check(r) == []
    assert [f.round for f in tool.fragments(r)] == ["cl1", "a.b_c-2", "zz9"]


@pytest.mark.parametrize("name,text,said", [
    ("2026-12-22-x.md", "- one\n- two\n", "holds 2 lines"),
    ("2026-12-22-x.md", "", "holds 0 lines"),
    ("2026-12-22-x.md", "Round X: no dash\n", "does not start with"),
    ("2026-12-22-x.md", "-  \n", "does not start with"),
    ("2026-12-22-x.md", "- trailing \n", "leading or trailing spaces"),
    ("2026-12-22-x.md", "- windows\r\n", "carriage return"),
    ("2026-13-40-x.md", "- bad date\n", "is not a date"),
    ("22-12-2026-x.md", "- wrong order\n", "is not <YYYY-MM-DD>-<round>.md"),
    ("2026-12-22.md", "- no round\n", "is not <YYYY-MM-DD>-<round>.md"),
    ("2026-12-22-x.txt", "- wrong suffix\n", "is not <YYYY-MM-DD>-<round>.md"),
])
def test_the_check_names_each_problem(tmp_path, name, text, said):
    r = repo(tmp_path, {name: text})
    problems = tool.check(r)
    assert len(problems) == 1 and said in problems[0] and f"changelog.d/{name}" in problems[0], problems
    with pytest.raises(ValueError):
        tool.build(r)
    assert (r / "CHANGELOG.md").read_text(encoding="utf-8") == LOG          # a refused build changes nothing
    assert (r / "changelog.d" / name).exists()


def test_two_names_that_differ_only_in_case_are_duplicates(tmp_path):
    r = repo(tmp_path, {"2026-12-22-cl1.md": "- Round CL1: a.\n"})
    other = r / "changelog.d" / "2026-12-22-CL1.md"
    other.write_text("- Round CL1: b.\n", encoding="utf-8")
    if len(list((r / "changelog.d").iterdir())) < 3:
        pytest.skip("this file system does not tell the two names apart")
    assert any("the same name as" in p for p in tool.check(r))


def test_a_folder_in_changelog_d_is_a_problem(tmp_path):
    r = repo(tmp_path, {})
    (r / "changelog.d" / "2026-12-22-x.md").mkdir()
    assert any("not a file" in p for p in tool.check(r))


# --build ------------------------------------------------------------------------------------------------------------

def test_build_puts_the_lines_on_top_of_the_newest_section_newest_first_and_deletes_them(tmp_path):
    r = repo(tmp_path, {"2026-12-21-b.md": "- Round B: older.\n", "2026-12-22-a.md": "- Round A: newer.\n",
                        "2026-12-22-c.md": "- Round C: newer too.\n"})
    assert tool.build(r) == ["2026-12-22-c.md", "2026-12-22-a.md", "2026-12-21-b.md"]
    text = (r / "CHANGELOG.md").read_text(encoding="utf-8")
    assert bullets(text) == ["- Round C: newer too.", "- Round A: newer.", "- Round B: older.",
                             "- Round OLD2: second (21 December 2026).", "- Round OLD1: first (20 December 2026)."]
    assert "A paragraph about the section.\n\n- Round C:" in text                      # same layout as a hand-made line
    assert text.split("## 0.8.0", 1)[1] == LOG.split("## 0.8.0", 1)[1]                  # older sections untouched
    assert sorted(p.name for p in (r / "changelog.d").iterdir()) == ["README.md"]


def test_build_is_idempotent(tmp_path):
    r = repo(tmp_path, {"2026-12-22-a.md": "- Round A: x.\n"})
    tool.build(r)
    once = (r / "CHANGELOG.md").read_text(encoding="utf-8")
    assert tool.build(r) == []
    assert (r / "CHANGELOG.md").read_text(encoding="utf-8") == once


def test_a_line_already_in_the_changelog_is_not_added_twice(tmp_path):
    """An interrupted build (the file written, the fragments not yet deleted) can simply run again."""
    r = repo(tmp_path, {"2026-12-22-old2.md": "- Round OLD2: second (21 December 2026).\n"})
    tool.build(r)
    assert (r / "CHANGELOG.md").read_text(encoding="utf-8") == LOG
    assert not (r / "changelog.d" / "2026-12-22-old2.md").exists()


def test_with_no_fragments_build_changes_nothing(tmp_path):
    r = repo(tmp_path, {})
    assert tool.build(r) == [] and (r / "CHANGELOG.md").read_text(encoding="utf-8") == LOG
    (r / "changelog.d" / "README.md").unlink()
    (r / "changelog.d").rmdir()
    assert tool.build(r) == [] and tool.check(r) == []


def test_a_newest_section_without_lines_gets_them_after_its_text(tmp_path):
    log = "# Changelog\n\n## Not yet deployed\n\nNothing yet.\n\n## 0.8.0\n\n- Round ANCIENT: long ago.\n"
    r = repo(tmp_path, {"2026-12-22-a.md": "- Round A: x.\n"}, log=log)
    tool.build(r)
    assert (r / "CHANGELOG.md").read_text(encoding="utf-8") == (
        "# Changelog\n\n## Not yet deployed\n\nNothing yet.\n\n- Round A: x.\n\n## 0.8.0\n\n- Round ANCIENT: long ago.\n")


def test_the_command_line(tmp_path):
    r = repo(tmp_path, {"2026-12-22-a.md": "- Round A: x.\n"})
    run = lambda *a: subprocess.run([sys.executable, str(ROOT / "tools" / "changelog.py"), *a, "--root", str(r)],
                                    capture_output=True, text=True)
    ok = run("--check")
    assert ok.returncode == 0 and "1 changelog fragment(s)" in ok.stdout
    shown = run("--print")
    assert shown.returncode == 0 and "- Round A: x.\n- Round OLD2" in shown.stdout
    assert (r / "changelog.d" / "2026-12-22-a.md").exists()                              # --print writes nothing
    built = run("--build")
    assert built.returncode == 0 and "2026-12-22-a.md" in built.stdout
    assert "- Round A: x.\n- Round OLD2" in (r / "CHANGELOG.md").read_text(encoding="utf-8")
    (r / "changelog.d" / "2026-12-22-b.md").write_text("no dash\n", encoding="utf-8")
    bad = run("--check")
    assert bad.returncode == 1 and "2026-12-22-b.md" in bad.stderr


# reading with pending fragments -------------------------------------------------------------------------------------

def test_read_gives_what_build_will_write_and_changes_nothing(tmp_path):
    r = repo(tmp_path, {"2026-12-22-a.md": "- Round A: x.\n", "2026-12-21-b.md": "- Round B: y.\n"})
    pending = tool.read(r)
    assert (r / "CHANGELOG.md").read_text(encoding="utf-8") == LOG
    assert len(list((r / "changelog.d").iterdir())) == 3
    tool.build(r)
    assert (r / "CHANGELOG.md").read_text(encoding="utf-8") == pending == tool.read(r)


def test_a_rounds_changelog_check_passes_with_its_line_pending_and_after_build(tmp_path):
    """The shape the rounds' "the changelog names the round" tests use: the newest section holds the line."""
    r = repo(tmp_path, {"2026-12-22-new1.md": "- Round NEW1: **x** (22 December 2026).\n"})
    for _ in range(2):
        newest = changelog_text(r).split("\n## ")[1]
        assert "- Round NEW1: **" in newest and newest.index("NEW1") < newest.index("OLD2")
        tool.build(r)


def test_the_repositorys_fragments_pass_and_this_rounds_line_is_read_as_in_the_changelog():
    assert tool.check(ROOT) == []
    newest = changelog_text().split("\n## ")[1]
    assert any(ln.startswith("- Round CL1: **changelog fragments") for ln in newest.splitlines())
    assert "- Round CL1: **changelog fragments" not in (ROOT / "CHANGELOG.md").read_text(encoding="utf-8") or \
        not (ROOT / "changelog.d" / "2026-12-22-cl1.md").exists()


def test_no_test_reads_changelog_md_without_the_pending_fragments():
    """A test that read the file alone would fail for every round whose line is still a fragment."""
    offenders = []
    for p in sorted((ROOT / "tests").glob("*.py")):
        if p.name in ("test_cl1_changelog_fragments.py", "changelog_text.py"):
            continue
        text = p.read_text(encoding="utf-8")
        if '"CHANGELOG.md").read_text' in text or "'CHANGELOG.md').read_text" in text:
            offenders.append(p.name)
    assert offenders == []


def test_contributing_says_to_add_a_fragment_and_never_edit_the_changelog():
    text = (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
    section = text.split("## The changelog", 1)[1].split("\n## ", 1)[0]
    for phrase in ("Never edit `CHANGELOG.md` in a pull request", "changelog.d/<YYYY-MM-DD>-<round>.md",
                   "python tools/changelog.py --check", "python tools/changelog.py --build"):
        assert phrase in section, phrase
