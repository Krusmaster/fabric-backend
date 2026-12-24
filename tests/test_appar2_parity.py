"""Round APPAR2 (18 December 2026): docs/APP-PARITY.md, the page that lists what the founder's reference app does and
whether /app has it, stays consistent with itself. Each row's /app column starts with one of the page's four words
(has, partly, missing, out of scope); the last line of the Counts table is the count of the rows above it; a row that
says "has (ROUND ...)" names a round CHANGELOG.md has; the page does not name the reference app's builder and
makes none of the banned claims. Nothing here reads the app: the rows themselves were checked against the code by hand (see the CHANGELOG)."""
from __future__ import annotations

from tests.changelog_text import changelog_text
import hashlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOC = (ROOT / "docs" / "APP-PARITY.md").read_text(encoding="utf-8")
CHANGELOG = changelog_text()
WORDS = ("has", "partly", "missing", "out of scope")


def sections() -> dict[str, list[list[str]]]:
    """Each '## ' section's table rows (header and separator left out), as lists of cells."""
    out: dict[str, list[list[str]]] = {}
    name = ""
    for line in DOC.splitlines():
        if line.startswith("## "):
            name = line[3:].strip()
            out[name] = []
            continue
        if not name or not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split(" | ")]
        if set(line.replace("|", "").strip()) <= set("- "):
            continue                                   # the separator
        out[name].append(cells)
    for k in out:
        out[k] = out[k][1:]                            # the header
    return out


def word(cell: str) -> str:
    return next(w for w in WORDS if cell == w or re.match(re.escape(w) + r"\b", cell))


def rows() -> list[list[str]]:
    return [r for name, rs in sections().items() if name != "Counts" for r in rs]


def test_every_row_says_one_of_the_four_words():
    got = rows()
    assert len(got) >= 30
    for r in got:
        assert len(r) == 3, r
        assert word(r[1]), r


def test_the_last_counts_line_is_the_count_of_the_rows():
    counts = sections()["Counts"]
    last = counts[-1]
    expect = [str(sum(1 for r in rows() if word(r[1]) == w)) for w in WORDS]
    assert last[1:] == expect, (last, expect)
    # every line of the Counts table adds up to the same number of rows
    assert {sum(int(x) for x in c[1:]) for c in counts} == {len(rows())}


def test_a_has_row_names_a_round_the_changelog_has():
    for r in rows():
        m = re.match(r"has \(([A-Z][A-Z0-9]+)", r[1])
        if m:
            assert f"- Round {m.group(1)}" in CHANGELOG, r


def test_a_planned_row_is_not_has():
    for r in rows():
        if word(r[1]) == "has":
            assert not re.match(r"(later|APPAR\d+ PR \d+)", r[2]), r


# the reference app's builder, by its digest only, so this file does not name it either
BUILDER = "2f9cb7cda5222087ae8774bc7a30bd0ac7de094e8aa354059072eece2217bbf8"


def test_no_builder_name_and_no_banned_claim():
    low = DOC.lower()
    assert BUILDER not in {hashlib.sha256(w.encode()).hexdigest() for w in re.findall(r"[a-z]+", low)}
    for bad in ("seamless", "one-click", "self-learning", "the only ", "proven", "certified"):
        assert bad not in low, bad
