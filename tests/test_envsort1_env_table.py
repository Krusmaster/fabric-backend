"""Round ENVSORT1: every runtime KRUSGRAPH_* setting the server reads has a row in OPERATIONS.md's environment table.

"Read" here means: a string literal in fabric_backend/ that is exactly a setting's name (`os.environ.get("KRUSGRAPH_X")`,
`FLAG = "KRUSGRAPH_X"`, a tuple of names). Comments, docstrings and messages that mention a name are not reads.
"Listed" means: the name is in the first cell of a row under "What the server reads from the environment (summary)",
sub-tables included. A name that is read but is not a runtime setting goes on NOT_IN_TABLE below, with its group.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HEADING = "## What the server reads from the environment (summary)"
NAME = re.compile(r"KRUSGRAPH_[A-Z0-9]+(?:_[A-Z0-9]+)*")

# Read by the code, deliberately not rows of the table. Group (b): build arguments, image settings and settings of a
# script or of the local MCP server. Group (d): tests and local try-outs only. Group (c), prefixes and derived names
# ("KRUSGRAPH_" in registration.py, "KRUSGRAPH_WORKLOAD_*" in comments) and Python constants that only look like one
# (openlineage.KRUSGRAPH_FACET, sweep_readers.KRUSGRAPH_PROGRAM), never match NAME as a whole literal, so they need
# no entry.
NOT_IN_TABLE = {
    # (b) build arguments and image settings
    "KRUSGRAPH_BUILD": "b: the source tag the deploy script sets on the revision (section 0); /healthz shows it",
    "KRUSGRAPH_COMMIT": "b: the Dockerfile's build argument, the commit /healthz shows (build_commit.py)",
    "KRUSGRAPH_WORKLOAD_DIST": "b: the Dockerfile sets it to /app/workload-dist, where the editor's build is copied",
    # (b) a script's setting
    "KRUSGRAPH_STORAGE_TOKEN": "b: the invoice_entitlements command line's storage token, never the server's",
    # (b) the local MCP server (mcp_server.py; docs/LOCAL.md), set by the person who runs it
    "KRUSGRAPH_CSN": "b: local server: a CSN file or folder on that machine",
    "KRUSGRAPH_CSN_PREFIX": "b: local server: the table prefix that goes with KRUSGRAPH_CSN",
    "KRUSGRAPH_DECISIONS": "b: local server: the SQLite file of decisions, or off",
    "KRUSGRAPH_TENANT": "b: local server: the name the local decisions are kept under",
    "KRUSGRAPH_PLATFORM": "b: local server: databricks or snowflake instead of Fabric",
    # (d) tests and local try-outs only
    "KRUSGRAPH_MARKETPLACE_STORE": "d: memory keeps the Marketplace rows in memory, for tests, never production",
}


def _read_names() -> set[str]:
    names = set()
    for path in sorted((ROOT / "fabric_backend").rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and NAME.fullmatch(node.value):
                names.add(node.value)
    return names


def _listed_names() -> set[str]:
    text = (ROOT / "docs" / "OPERATIONS.md").read_text(encoding="utf-8")
    section = text[text.index(HEADING):]
    end = section.find("\n## ", 1)
    section = section if end < 0 else section[:end]
    names = set()
    for line in section.splitlines():
        cells = line.split("|")
        if line.startswith("| ") and len(cells) > 2:
            names.update(re.findall(r"`(" + NAME.pattern + r")`", cells[1]))
    return names


def test_every_runtime_setting_the_server_reads_has_a_row():
    missing = sorted(_read_names() - _listed_names() - set(NOT_IN_TABLE))
    assert not missing, ("read in fabric_backend/ but without a row in docs/OPERATIONS.md's environment table "
                         f"(add a row, or a commented entry in NOT_IN_TABLE): {missing}")


def test_the_list_of_exceptions_holds_only_names_that_are_read_and_not_rows():
    read, listed = _read_names(), _listed_names()
    assert sorted(set(NOT_IN_TABLE) - read) == [], "no longer read: take it off NOT_IN_TABLE"
    assert sorted(set(NOT_IN_TABLE) & listed) == [], "has a row: take it off NOT_IN_TABLE"
    assert all(v[:2] in ("b:", "c:", "d:") for v in NOT_IN_TABLE.values())


def test_the_new_secret_rows_say_secret_app_setting_and_show_no_value():
    text = (ROOT / "docs" / "OPERATIONS.md").read_text(encoding="utf-8")
    for name in ("KRUSGRAPH_MARKETPLACE_CLIENT_SECRET", "KRUSGRAPH_MARKETPLACE_SIGNIN_CLIENT_SECRET",
                 "KRUSGRAPH_WORKLOAD_CLIENT_SECRET", "KRUSGRAPH_SERVER_KEY"):
        row = next(ln for ln in text.splitlines() if ln.startswith(f"| `{name}` |"))
        assert "secret app setting" in row, name
        assert f"{name}=" not in row, name
