"""Round FLAGDOC1: the switches merged on 26 December 2026 are rows of OPERATIONS.md's environment table.

The table is "What the server reads from the environment (summary)". Each switch has its own row with its default and a
link to where it is described; KRUSGRAPH_CONFIRM_KEY is named a secret and shows no value.
"""
from __future__ import annotations

import re
from pathlib import Path

from fabric_backend import confirm_writes, tool_result

ROOT = Path(__file__).resolve().parents[1]
HEADING = "## What the server reads from the environment (summary)"


def _rows() -> dict[str, str]:
    text = (ROOT / "docs" / "OPERATIONS.md").read_text(encoding="utf-8")
    table = text[text.index(HEADING):]
    table = table[:table.find("\n## ", 1) if "\n## " in table[1:] else len(table)]
    rows = {}
    for line in table.splitlines():
        m = re.match(r"\| `(KRUSGRAPH_[A-Z0-9_]+)` \| ([^|]+) \|", line)
        if m:
            rows[m.group(1)] = line
    return rows


def test_todays_switches_have_their_own_rows_off_by_default_with_a_link():
    rows = _rows()
    expected = {
        tool_result.IS_ERROR: ("`0`", "tool_result.py"),
        tool_result.PROGRESS: ("`0`", "(PROGRESS.md)"),
        "KRUSGRAPH_CONFIRM_WRITES": ("`0`", "(CONFIRM-WRITES.md)"),
        confirm_writes.KEY_ENV: ("unset", "(CONFIRM-WRITES.md#the-key)"),
    }
    for name, (default, link) in expected.items():
        assert name in rows, name
        assert rows[name].startswith(f"| `{name}` | {default} |"), name
        assert link in rows[name], name
    assert "isError: true" in rows[tool_result.IS_ERROR] and "MCPERR1" in rows[tool_result.IS_ERROR]


def test_the_confirm_key_row_says_secret_and_shows_no_value():
    row = _rows()[confirm_writes.KEY_ENV]
    assert "secret app setting" in row
    assert "KRUSGRAPH_CONFIRM_KEY=" not in row and not re.search(r"[0-9a-f]{16,}", row)
