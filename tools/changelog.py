"""Changelog fragments (round CL1, 22 December 2026).

Every change used to add its line near the top of CHANGELOG.md, so pull requests made in parallel conflicted there and
had to be merged one at a time. Now each change adds one file instead:

    changelog.d/<YYYY-MM-DD>-<round>.md      exactly the one line it would have added, e.g. "- Round CL1: ..."

and never edits CHANGELOG.md itself. The maintainer (or a later round) assembles the fragments:

    python tools/changelog.py --check    each fragment is one line starting "- ", its name has a real date and a round
                                          name, and no two fragments have the same name (letter case ignored)
    python tools/changelog.py --build    inserts the fragments into CHANGELOG.md and deletes them
    python tools/changelog.py --print    writes CHANGELOG.md as --build would leave it, without changing anything

Where the lines go: into the first "## " section (the newest one), above its first "- " line, the way the lines were
added by hand: newest date first, and on the same date by file name in reverse order. A fragment whose line is already
in CHANGELOG.md is not added twice (it is only deleted), so --build can run again after an interrupted run. With no
fragments, --build changes nothing.

Tests and pages that read CHANGELOG.md read it through `read()`, which is CHANGELOG.md with the pending fragments in
their place, so a line in a fragment counts as in the changelog before and after --build.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIR = "changelog.d"
README = "README.md"                    # the folder's own note; not a fragment
NAME = re.compile(r"(\d{4}-\d{2}-\d{2})-([A-Za-z0-9][A-Za-z0-9._-]*)\.md")


class Fragment:
    def __init__(self, path: Path, date: str, round_name: str, line: str):
        self.path, self.date, self.round, self.line = path, date, round_name, line

    def __repr__(self) -> str:
        return f"Fragment({self.path.name!r})"


def _files(root: Path) -> list[Path]:
    folder = Path(root) / DIR
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.iterdir() if p.name != README and not p.name.startswith("."))


def check(root: Path = ROOT) -> list[str]:
    """What is wrong with the pending fragments, one sentence each; empty when they can be built."""
    problems: list[str] = []
    seen: dict[str, str] = {}
    for p in _files(root):
        rel = f"{DIR}/{p.name}"
        if not p.is_file():
            problems.append(f"{rel}: not a file; {DIR}/ holds only fragment files")
            continue
        m = NAME.fullmatch(p.name)
        if not m:
            problems.append(f"{rel}: the name is not <YYYY-MM-DD>-<round>.md")
        else:
            try:
                _dt.date.fromisoformat(m.group(1))
            except ValueError:
                problems.append(f"{rel}: {m.group(1)} is not a date")
        key = p.name.lower()
        if key in seen:
            problems.append(f"{rel}: the same name as {DIR}/{seen[key]}")
        seen.setdefault(key, p.name)
        try:
            text = p.read_bytes().decode("utf-8")
        except (UnicodeDecodeError, OSError) as e:
            problems.append(f"{rel}: cannot be read as UTF-8 ({type(e).__name__})")
            continue
        if "\r" in text:
            problems.append(f"{rel}: has a carriage return; use Unix line ends")
            continue
        lines = text.rstrip("\n").split("\n") if text.strip() else []
        if len(lines) != 1:
            problems.append(f"{rel}: holds {len(lines)} lines; a fragment is exactly one line")
        elif not lines[0].startswith("- ") or not lines[0][2:].strip():
            problems.append(f"{rel}: the line does not start with \"- Round\" or \"- \"")
        elif lines[0] != lines[0].strip():
            problems.append(f"{rel}: the line has leading or trailing spaces")
    return problems


def fragments(root: Path = ROOT) -> list[Fragment]:
    """The pending fragments that pass check(), newest first (date, then file name, both in reverse order)."""
    out = []
    for p in _files(root):
        m = NAME.fullmatch(p.name)
        if not m or not p.is_file():
            continue
        try:
            text = p.read_bytes().decode("utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        lines = text.rstrip("\n").split("\n")
        if len(lines) == 1 and lines[0].startswith("- "):
            out.append(Fragment(p, m.group(1), m.group(2), lines[0]))
    return sorted(out, key=lambda f: (f.date, f.path.name), reverse=True)


def assemble(changelog: str, lines: list[str]) -> str:
    """`changelog` with `lines` (newest first) put above the first "- " line of its first "## " section. A line already
    in `changelog` is left out. A first section with no "- " line gets them at its end."""
    present = set(changelog.split("\n"))
    new = []
    for ln in lines:
        if ln not in present and ln not in new:
            new.append(ln)
    if not new:
        return changelog
    rows = changelog.split("\n")
    first = next((i for i, r in enumerate(rows) if r.startswith("## ")), None)
    if first is None:
        raise ValueError("CHANGELOG.md has no '## ' section to put the lines in")
    end = next((i for i in range(first + 1, len(rows)) if rows[i].startswith("## ")), len(rows))
    at = next((i for i in range(first + 1, end) if rows[i].startswith("- ")), None)
    if at is None:                                      # no list yet: after the section's last text, then a blank line
        at = end
        while at > first + 1 and rows[at - 1] == "":
            at -= 1
        block = [""] + new + ([] if at < len(rows) else [""])
    else:
        block = new
    return "\n".join(rows[:at] + block + rows[at:])


def read(root: Path = ROOT) -> str:
    """CHANGELOG.md as --build would leave it: the file with the pending fragments in their place. Read-only."""
    text = (Path(root) / "CHANGELOG.md").read_text(encoding="utf-8")
    return assemble(text, [f.line for f in fragments(root)])


def build(root: Path = ROOT) -> list[str]:
    """Insert the fragments into CHANGELOG.md and delete them. Refuses (and changes nothing) while check() finds a
    problem. Returns the names of the fragments it took in."""
    problems = check(root)
    if problems:
        raise ValueError("; ".join(problems))
    frags = fragments(root)
    if not frags:
        return []
    path = Path(root) / "CHANGELOG.md"
    before = path.read_text(encoding="utf-8")
    after = assemble(before, [f.line for f in frags])
    if after != before:
        path.write_text(after, encoding="utf-8")
    for f in frags:
        f.path.unlink()
    return [f.path.name for f in frags]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Check or assemble the changelog fragments in changelog.d/.")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--check", action="store_true", help="check the fragments; exit 1 on a problem")
    g.add_argument("--build", action="store_true", help="insert the fragments into CHANGELOG.md and delete them")
    g.add_argument("--print", action="store_true", help="print CHANGELOG.md with the fragments in place")
    ap.add_argument("--root", type=Path, default=ROOT, help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    problems = check(a.root)
    if a.print:
        sys.stdout.write(read(a.root))
        return 0
    if problems:
        for p in problems:
            print(p, file=sys.stderr)
        return 1
    if a.check:
        print(f"{len(fragments(a.root))} changelog fragment(s), no problem found")
        return 0
    names = build(a.root)
    print(f"{len(names)} fragment(s) built into CHANGELOG.md" + (": " + ", ".join(names) if names else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
