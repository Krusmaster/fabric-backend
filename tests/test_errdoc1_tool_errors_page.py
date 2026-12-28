"""Round ERRDOC1 (26 December 2026): docs/TOOL-ERRORS.md and the error kinds of the code are the same list.

The kinds of the code: every kind tests/test_trouble1_kinds.py collects (errors.HINTS and the literal kinds of the
error answers on a tool's call path), tool_result.FAILURE_KINDS and DECISION_KINDS, and confirm_writes' two answers
that write nothing. Each kind is one table row on the page (`| `kind` | ... | isError |`); its isError cell says yes
exactly for FAILURE_KINDS. The KRUSGRAPH_TOOL_IS_ERROR row of OPERATIONS.md links to the page.
"""
from __future__ import annotations

import re
from pathlib import Path

from fabric_backend import confirm_writes, tool_result
from test_trouble1_kinds import code_kinds

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "docs" / "TOOL-ERRORS.md"
ROW = re.compile(r"^\| `([a-z_]+)` \|(.*)\| (yes|no)(?: \([^)]*\))? \|$", re.M)


def all_kinds() -> set[str]:
    return (code_kinds() | tool_result.FAILURE_KINDS | tool_result.DECISION_KINDS
            | {confirm_writes.NOT_CONFIRMED, confirm_writes.CONFIRM_NEEDED})


def _rows() -> dict[str, str]:
    """kind -> its isError cell ('yes' or 'no'), from the page's kind tables."""
    found = ROW.findall(PAGE.read_text(encoding="utf-8"))
    names = [k for k, _, _ in found]
    assert len(names) == len(set(names)), sorted(k for k in names if names.count(k) > 1)
    return {k: flag for k, _, flag in found}


def test_the_page_lists_every_kind_of_the_code_and_no_other():
    listed, kinds = set(_rows()), all_kinds()
    assert sorted(kinds - listed) == [], "kinds of the code missing from docs/TOOL-ERRORS.md"
    assert sorted(listed - kinds) == [], "kinds on docs/TOOL-ERRORS.md that the code does not have"


def test_the_is_error_column_follows_failure_kinds():
    rows = _rows()
    assert sorted(k for k, flag in rows.items() if flag == "yes") == sorted(tool_result.FAILURE_KINDS)


def test_the_check_notices_a_missing_and_an_extra_kind(monkeypatch):
    """The comparison is not empty: a kind taken out of the page, or one the code lacks, is named."""
    import sys
    this = sys.modules[__name__]
    real = _rows()
    monkeypatch.setattr(this, "_rows", lambda: {k: v for k, v in real.items() if k != "timeout"})
    try:
        test_the_page_lists_every_kind_of_the_code_and_no_other()
    except AssertionError:
        pass
    else:
        raise AssertionError("a missing kind was not noticed")
    monkeypatch.setattr(this, "_rows", lambda: {**real, "no_such_kind": "no"})
    try:
        test_the_page_lists_every_kind_of_the_code_and_no_other()
    except AssertionError:
        pass
    else:
        raise AssertionError("an extra kind was not noticed")


def test_the_page_names_the_switch_and_how_it_is_tested():
    text = PAGE.read_text(encoding="utf-8")
    assert tool_result.IS_ERROR in text and "isError: true" in text
    assert "## How it is tested" in text and "unit-tested with the python-sdk's in-process client" in text
    assert "retry_after" in text and "`started`" in text


def test_the_operations_row_links_the_page():
    text = (ROOT / "docs" / "OPERATIONS.md").read_text(encoding="utf-8")
    row = next(line for line in text.splitlines() if line.startswith(f"| `{tool_result.IS_ERROR}` |"))
    assert "(TOOL-ERRORS.md)" in row
