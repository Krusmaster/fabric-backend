"""STATUS1 (26 December 2026): the "tried live" record in fabric_backend/tool_status.py and in docs/LIVE-TEST.md cannot
drift apart.

tool_status says a tool was tried live when live_fields() gives it a date (LIVE, or the run of LIVE_RUN_DATE), or when
it is named in LATER_LIVE, RAN_LIVE, LATER_CREATE or LATEST_LIVE; each of those dicts starts its sentence with the date.
docs/LIVE-TEST.md says it when a row of a table with a Tool column ("Tool", or "Tool and inputs" in the dated runs) names
the tool and has its Earlier, Result or Date filled in. A row's dates are the ones in its Earlier and Date cells, or, in a
table without them, the dates of the heading above it ("## 17-18 Nov 2026 LT1: ...").

The test fails when
- tool_status marks a tool as tried live and LIVE-TEST.md has no such row for it, or no row on the date tool_status gives;
- LIVE-TEST.md has such a row for a tool that tool_status does not mark as tried live, unless it is in KNOWN;
- a row of such a table has a different number of cells from its header (it would drop out of the comparison unseen).
"""
from __future__ import annotations

import re
from pathlib import Path

from fabric_backend import tool_status as ts

LIVE_TEST = Path(__file__).resolve().parents[1] / "docs" / "LIVE-TEST.md"

# Rows of LIVE-TEST.md that record a live try of a tool that tool_status does not mark as tried live, where the record
# and the code disagree and which is right is a decision for the founder (or for a new live run), not for this test.
# Each entry must still be a real gap: test_known_holds_only_real_gaps fails once code or doc agree.
KNOWN = {
    # LT1 row 7 (17-18 Nov 2026): sap_pack_draft on demo_lh, schema dbo, "as expected". tool_status keeps "unit tests
    # (synthetic SAP schema; no SAP system)" and the word Draft only; whether a draft on synthetic SAP-shaped tables in
    # a lakehouse counts as tried live is not written anywhere.
    "sap_pack_draft": "LT1 row 7",
    # AP3 rows 1 and 2 (19-20 Nov 2026): analysis_plan answered, with a per-customer ProgrammingError that the AP3 pull
    # request fixed; the fix has not run live. tool_status keeps "unit tests on the synthetic SAP samples (SQLite)".
    "analysis_plan": "AP3 rows 1 and 2",
    # AP3 row 3 (19-20 Nov 2026): analysis_notebook_draft refused, kind bad_input, as designed; no notebook was drafted.
    # tool_status's OPEN says the notebooks have not run in Fabric, which agrees; whether a refusal counts as tried live
    # is the open question.
    "analysis_notebook_draft": "AP3 row 3",
}

_MONTHS = {"Oct": 10, "Nov": 11, "Dec": 12}
_DATE = re.compile(r"\b(\d{1,2}(?:(?:, | and |-|–)\d{1,2})*) (Oct|Nov|Dec)[a-z]*\b")
_TOOL_HEADERS = ("Tool", "Tool and inputs")


def dates(text: str) -> set[tuple[int, int]]:
    """(month, day) of every date in the text: "26, 27 Oct", "17-18 Nov", "26 November 2026"."""
    out: set[tuple[int, int]] = set()
    for m in _DATE.finditer(text):
        month = _MONTHS[m.group(2)]
        for part in re.split(r", | and ", m.group(1)):
            ends = re.split(r"[-–]", part)
            if len(ends) == 2:
                out |= {(month, d) for d in range(int(ends[0]), int(ends[1]) + 1)}
            else:
                out.add((month, int(part)))
    return out


def _cells(line: str) -> list[str]:
    return [c.strip() for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]     # "\\|" is a pipe inside a cell


def doc_record(text: str, tools: set[str]) -> tuple[dict[str, set[tuple[int, int]]], list[str]]:
    """{tool: the dates of its rows that record a live try} and the rows whose cell count differs from the header."""
    heading, header, found, bad = "", None, {}, []
    for line in text.splitlines():
        if line.startswith("#"):
            heading, header = line, None
            continue
        if not line.startswith("|"):
            header = None
            continue
        cells = _cells(line)
        if header is None:
            header = cells
            continue
        if all(set(c) <= set("-: ") for c in cells) or not any(h in _TOOL_HEADERS for h in header):
            continue
        if len(cells) != len(header):
            bad.append(line[:80])
            continue
        col = dict(zip(header, cells))
        tool_cell = next(col[h] for h in _TOOL_HEADERS if h in col)
        names = {t.split()[0] for t in re.findall(r"`([^`]+)`", tool_cell) if t.split() and t.split()[0] in tools}
        if not names or not any(col.get(k, "") not in ("", "—") for k in ("Earlier", "Result", "Date")):
            continue
        own = [col[k] for k in ("Earlier", "Date") if k in col]
        when = set().union(*(dates(c) for c in own)) if own else set()
        for name in names:
            found.setdefault(name, set()).update(when or dates(heading))
    return found, bad


def code_record() -> dict[str, set[tuple[int, int]]]:
    """{tool: the dates tool_status gives for its live tries}."""
    found: dict[str, set[tuple[int, int]]] = {}
    for name in ts.STATUS:
        date = ts.live_fields(name)[0]
        if date:
            found.setdefault(name, set()).update(dates(date))
    sentences = [(n, t) for d in (ts.LATER_LIVE, ts.RAN_LIVE, ts.LATER_CREATE) for n, t in d.items()]
    sentences += [(n, v["said"]) for n, v in ts.LATEST_LIVE.items()]
    for name, text in sentences:
        first = _DATE.search(text)
        found.setdefault(name, set()).update(dates(first.group(0)) if first else set())
    return found


def compare(doc: dict[str, set], code: dict[str, set]) -> list[str]:
    """Every disagreement, one sentence each; empty when the two records agree."""
    out = [f"{n}: tool_status marks it tried live, LIVE-TEST.md has no row for it" for n in sorted(set(code) - set(doc))]
    out += [f"{n}: LIVE-TEST.md has a live row, tool_status does not mark it tried live" for n in sorted(set(doc) - set(code))]
    for name in sorted(set(code) & set(doc)):
        for month, day in sorted(code[name] - doc[name]):
            out.append(f"{name}: tool_status gives {day}/{month} 2026, LIVE-TEST.md has no row on that date")
    return out


def _gaps(text: str) -> list[str]:
    doc, _ = doc_record(text, set(ts.STATUS))
    return [g for g in compare(doc, code_record()) if g.split(":")[0] not in KNOWN]


def test_code_and_live_test_agree_on_what_was_tried_live():
    assert _gaps(LIVE_TEST.read_text(encoding="utf-8")) == []


def test_every_row_of_a_tool_table_has_its_headers_cells():
    _, bad = doc_record(LIVE_TEST.read_text(encoding="utf-8"), set(ts.STATUS))
    assert bad == []


def test_known_holds_only_real_gaps():
    doc, _ = doc_record(LIVE_TEST.read_text(encoding="utf-8"), set(ts.STATUS))
    code = code_record()
    for name, where in KNOWN.items():
        assert name in ts.STATUS, name
        assert name in doc and name not in code, (name, where)


def test_the_comparison_bites_on_an_altered_copy():
    text = LIVE_TEST.read_text(encoding="utf-8")
    # a tried-live tool loses its rows: create_drift_monitor's only dated row is section 1's row 31
    row = next(ln for ln in text.splitlines() if ln.startswith("| 31 | `create_drift_monitor` |"))
    cells = _cells(row)
    cells[4] = "—"
    altered = text.replace(row, "| " + " | ".join(cells) + " |")
    assert any(g.startswith("create_drift_monitor: tool_status marks it tried live") for g in _gaps(altered))
    # a date tool_status gives disappears from the rows: join_path's 2 Nov
    row = next(ln for ln in text.splitlines() if ln.startswith("| 14 | `join_path` |"))
    cells = _cells(row)
    cells[4] = "26, 27 Oct"
    altered = text.replace(row, "| " + " | ".join(cells) + " |")
    assert "join_path: tool_status gives 2/11 2026, LIVE-TEST.md has no row on that date" in _gaps(altered)
    # a dated row for a tool tool_status calls untried
    row = next(ln for ln in text.splitlines() if ln.startswith("| 1 | `list_workspaces` |"))
    altered = text.replace(row, row + "\n| 1b | `domain_draft` | q | e | 3 Dec | ✓ | 3 December 2026 |")
    assert "domain_draft: LIVE-TEST.md has a live row, tool_status does not mark it tried live" in _gaps(altered)
    # a row with a cell too many is reported, not skipped unseen
    _, bad = doc_record(text.replace(row, row + " extra |"), set(ts.STATUS))
    assert bad
    # and the other side: tool_status without lineage's live record
    doc, _ = doc_record(text, set(ts.STATUS))
    code = {n: d for n, d in code_record().items() if n != "lineage"}
    assert "lineage: LIVE-TEST.md has a live row, tool_status does not mark it tried live" in compare(doc, code)


def test_live_test_does_not_use_the_banned_words():
    text = LIVE_TEST.read_text(encoding="utf-8").lower()
    assert "workload" not in text and "krusgraph item" not in text


def test_the_date_reader():
    assert dates("26, 27 Oct (dry run)") == {(10, 26), (10, 27)}
    assert dates("## 17-18 Nov 2026 LT1") == {(11, 17), (11, 18)}
    assert dates("26 November 2026") == {(11, 26)}
