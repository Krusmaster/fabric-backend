"""Round SKIP1 (26 December 2026): every way a test in tests/ can be skipped is listed here with its reason.

CI prints how many tests were skipped, not which ones or why, so a skip that hides a real gap looks the same as one
that waits for a browser. This file reads every Python file under tests/ with `ast` (nothing is imported or run) and
collects each `pytest.skip(...)`, `pytest.mark.skip`, `pytest.mark.skipif`, `pytest.importorskip(...)`, `pytest.xfail`
and `pytest.mark.xfail`, also under another name (`from pytest import skip`, `import pytest as pt`), through a helper
that passes its argument on to `pytest.skip`, and the unittest forms. Each reason must match one entry of ALLOWED
below; an entry says why that skip is legitimate. A new skip with a reason nobody listed fails here, and so does a
skip without a reason, an entry nothing uses any more, and a group marked as a gap that grows.

    python tests/test_skip1_skip_reasons.py        # prints the skips per group

No network, no git, no browser.
"""
from __future__ import annotations

import ast
import functools
import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent

# What counts as a skip, by its full name after import aliases are resolved, and where its reason is given:
# (index of the positional argument that is the reason, or None; the keyword that names it).
SKIPS = {
    "pytest.skip": (0, "reason"),
    "pytest.xfail": (0, "reason"),
    "pytest.mark.skip": (0, "reason"),
    "pytest.mark.skipif": (None, "reason"),
    "pytest.mark.xfail": (None, "reason"),
    "pytest.importorskip": (None, "reason"),
    "unittest.skip": (0, "reason"),
    "unittest.skipIf": (1, "reason"),
    "unittest.skipUnless": (1, "reason"),
    "unittest.SkipTest": (0, None),
}
SELF_SKIP = "skipTest"                              # unittest's self.skipTest(reason), whatever self is called


@dataclass(frozen=True)
class Skip:
    file: str
    line: int
    kind: str                                       # "pytest.skip", "pytest.mark.skipif", ...
    reason: str                                     # the text as written; "" when none is given

    def __str__(self) -> str:
        return f"{self.file}:{self.line}: {self.kind}: {self.reason!r}"


def _full_name(node: ast.AST, names: dict[str, str]) -> str | None:
    """`pt.mark.skipif` -> "pytest.mark.skipif", with the module's import aliases resolved; None for anything else."""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if not isinstance(node, ast.Name) or node.id not in names:
        return None
    return ".".join([names[node.id], *reversed(parts)])


def _imports(tree: ast.Module) -> dict[str, str]:
    """{local name: the full name it stands for} for pytest and unittest, wherever in the file they are imported."""
    names: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                top = a.name.split(".")[0]
                if top in ("pytest", "unittest", "_pytest"):
                    names[a.asname or top] = a.name if a.asname else top
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            top = node.module.split(".")[0]
            if top in ("pytest", "unittest", "_pytest"):
                module = "pytest" if top == "_pytest" else node.module      # _pytest.outcomes.skip is pytest.skip
                for a in node.names:
                    names[a.asname or a.name] = f"{module}.{a.name}"
    return names


def _text(node: ast.AST | None, constants: dict[str, ast.AST], depth: int = 0) -> str:
    """The reason as written: a string, an f-string with its expressions kept in braces, strings joined with +, or a
    module-level name that holds one of those. Anything else reads "<dynamic: the expression>"."""
    if node is None:
        return ""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(v.value if isinstance(v, ast.Constant) else "{" + ast.unparse(v.value) + "}" for v in node.values)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _text(node.left, constants, depth) + _text(node.right, constants, depth)
    if isinstance(node, ast.Name) and node.id in constants and depth < 5:
        return _text(constants[node.id], constants, depth + 1)
    return f"<dynamic: {ast.unparse(node)}>"


def _reason_node(call: ast.Call, where: tuple[int | None, str | None]) -> ast.AST | None:
    index, keyword = where
    for k in call.keywords:
        if keyword and k.arg == keyword:
            return k.value
    if index is not None and len(call.args) > index:
        return call.args[index]
    return None


def scan_source(source: str, file: str) -> list[Skip]:
    """Every skip in one Python source text."""
    tree = ast.parse(source, filename=file)
    names = _imports(tree)
    constants = {t.id: n.value for n in tree.body if isinstance(n, ast.Assign)
                 for t in n.targets if isinstance(t, ast.Name)}
    found: list[Skip] = []
    called: set[int] = set()

    # A helper is a function that hands one of its own parameters to pytest.skip as the reason, such as
    # `def _need(why): ... pytest.skip(why)`. Its callers give the reasons, so each call of it is a skip.
    helpers: dict[str, int] = {}
    passed_on: set[int] = set()
    for fn in ast.walk(tree):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        params = [a.arg for a in fn.args.posonlyargs + fn.args.args]
        for node in ast.walk(fn):
            if isinstance(node, ast.Call) and _full_name(node.func, names) in ("pytest.skip", "pytest.xfail"):
                reason = _reason_node(node, SKIPS["pytest.skip"])
                if isinstance(reason, ast.Name) and reason.id in params:
                    helpers[fn.name] = params.index(reason.id)
                    passed_on.add(id(node))

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        called.add(id(node.func))
        full = _full_name(node.func, names)
        if full in SKIPS and id(node) not in passed_on:
            if full == "pytest.importorskip":
                module = _text(node.args[0] if node.args else None, constants)
                found.append(Skip(file, node.lineno, full, f"import {module}"))
            else:
                found.append(Skip(file, node.lineno, full, _text(_reason_node(node, SKIPS[full]), constants)))
        elif isinstance(node.func, ast.Attribute) and node.func.attr == SELF_SKIP:
            found.append(Skip(file, node.lineno, "unittest.skipTest", _text(_reason_node(node, (0, "reason")), constants)))
        elif isinstance(node.func, ast.Name) and node.func.id in helpers:
            reason = _reason_node(node, (helpers[node.func.id], None))
            found.append(Skip(file, node.lineno, "pytest.skip", _text(reason, constants)))
    # a mark used bare, `@pytest.mark.skip` or `marks=pytest.mark.xfail`, gives no reason at all
    for node in ast.walk(tree):
        if isinstance(node, (ast.Attribute, ast.Name)) and id(node) not in called:
            full = _full_name(node, names)
            if full in SKIPS and not isinstance(getattr(node, "ctx", None), ast.Store):
                if isinstance(node, ast.Name) and not _is_used_bare(tree, node):
                    continue
                found.append(Skip(file, node.lineno, full, ""))
    return sorted(found, key=lambda s: (s.line, s.kind, s.reason))


def _is_used_bare(tree: ast.Module, name: ast.Name) -> bool:
    """A name imported from pytest (`from pytest import skip`) counts as a bare skip only as a decorator or a
    `marks=` value; elsewhere it is the function being passed around, and its call is what the scan reads."""
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and name in node.decorator_list:
            return True
        if isinstance(node, ast.keyword) and node.arg == "marks" and node.value is name:
            return True
    return False


def _test_files() -> list[Path]:
    return sorted(p for p in TESTS.rglob("*.py") if "node_modules" not in p.parts)


@functools.lru_cache(maxsize=1)
def _scan_tests() -> tuple[Skip, ...]:
    found: list[Skip] = []
    for p in _test_files():
        found += scan_source(p.read_text(encoding="utf-8"), p.relative_to(ROOT).as_posix())
    return tuple(found)


def scan_tests() -> list[Skip]:
    """Every skip in tests/ (read once per process)."""
    return list(_scan_tests())


# ---------------------------------------------------------------- the allowlist ------------------------------------------

@dataclass(frozen=True)
class Entry:
    pattern: str                    # a regular expression the whole reason must match
    why: str                        # why skipping for this reason is legitimate
    limit: int | None = None        # for the gap groups: the number of skips today; more of them fails
    files: tuple[str, ...] = ()     # when given, the entry holds only in these files, and there it goes before the rest


def lit(reason: str, why: str, limit: int | None = None, files: tuple[str, ...] = ()) -> Entry:
    return Entry(re.escape(reason), why, limit, files)


def rx(pattern: str, why: str, limit: int | None = None, files: tuple[str, ...] = ()) -> Entry:
    return Entry(pattern, why, limit, files)


# CI's test job installs the extras `server` and `test` with deploy/constraints.txt, node, Playwright with Chromium
# and the pinned axe-core. Its notebooks job runs NOTEBOOK_JOB_FILES with pyspark, pandas and openpyxl (and with
# `-rs`). The groups say which skips that leaves, as far as the files show it; SKIP1 did not read a CI log of the
# test job with `-rs`, so "not in CI" below is read from the install steps, not measured.
NOTEBOOK_JOB_FILES = ("tests/test_spark_notebooks.py", "tests/test_b3_connect_files_spark.py")
ALLOWED: dict[str, list[Entry]] = {
    # ------------------------------------------------------------------ run in CI ---------------------------------------
    "browser not installed (CI installs it)": [
        lit("node + playwright not available", "the browser tests need node with Playwright; CI installs both"),
        lit("Chromium (playwright) is not available here; CI runs this test", "needs Playwright's Chromium; CI has it"),
        lit("node with playwright and Chromium is not available here", "needs Playwright's Chromium; CI has it"),
        lit("Chromium is not available here", "needs Playwright's Chromium; CI has it"),
        rx(r"[Pp]laywright is not installed", "needs the Playwright package; CI installs it"),
        lit("node is not installed", "the check runs a script in node; CI has node 22"),
        lit("the pinned axe-core is not installed", "needs tests/fixtures/a11y1_axe (npm ci); CI runs npm ci there"),
        lit("axe-core is not installed (tests/fixtures/a11y1_axe)", "as above; CI runs npm ci there"),
        lit("npm is needed to install the pinned axe-core", "the fixture installs axe-core with npm; in CI this fails "
            "the test instead of skipping it (ON_CI)"),
        rx(r"npm ci in \{[^}]+\} failed:\n.*", "an npm install that failed on this machine; in CI this fails the test "
           "instead of skipping it"),
        lit("node and npm are needed to compile the generated Rayfin project", "the compile check runs tsc from npm; "
            "in CI this fails the test instead of skipping it"),
    ],
    "a Python package of the server or test extra (CI installs it)": [
        rx(r"import (jwt|uvicorn|mcp|mcp\.server\.mcpserver|requests|starlette|cryptography|jsonschema)",
           "in the `server` extra or one of its dependencies (deploy/constraints.txt pins them); a plain "
           "`pip install -e .` has none of them"),
        rx(r"import (yaml|sqlglot)", "in the `test` extra; the library itself runs without them"),
        lit("import fixtures.multi_lakehouse", "a fixture module of this repository; importable whenever tests/ is"),
    ],
    "a Python package of CI's notebooks job": [
        rx(r"import (pyspark|requests|pandas|openpyxl)", "the notebooks job (pyspark 3.5.3 and 4.0.1) installs these "
           "and runs exactly these two files; the test job skips them", files=NOTEBOOK_JOB_FILES),
    ],
    "a command-line tool (on the CI runner)": [
        lit("bash is not installed", "the test runs a shell script; Windows without bash skips it"),
        lit("needs bash and jq (both are in Azure Cloud Shell and on the CI runner)", "the script under test is bash + jq"),
    ],
    "the case does not apply to this parameter": [
        lit("the split view: see the next test", "one of two tests covers each width; the other skips that width"),
        lit("below the split width: see the test before", "as above, the other half"),
        lit("this run uses the mouse", "the keyboard assertions apply to the keyboard runs of the parametrised test"),
        lit("wider than 720 px the page has room beside its column; n154's rule applies (test_n154_replay_and_widget)",
            "the narrow-page rule is checked at narrow widths; the wide ones are another test's"),
        lit("this request shape needs more fields", "the parametrised request shapes that need more fields are built "
            "in a test of their own"),
        lit("the rules found a fact table in this shape", "the test is about shapes without a fact table"),
        lit("{name}: no source table with two relationships", "the fixture has no such table, so there is nothing to "
            "combine"),
        lit("{path} is not served", "the page list holds addresses a deployment may leave out"),
        lit("the plan did not count countries.code here: {p.keys.get('countries')}", "the assertion is about a key "
            "the plan counted"),
        lit("this file system does not tell the two names apart", "a case-insensitive file system cannot hold the two "
            "file names the test needs"),
    ],
    "an operator switch is set in this environment": [
        lit("KRUSGRAPH_MCP_APPS is set in this environment", "the test checks the answer with the switch off; a "
            "machine that exports it skips"),
        lit("KRUSGRAPH_CHANGES is on in this environment", "as above, for KRUSGRAPH_CHANGES"),
        lit("client registration could not be turned on here", "the switch is turned on by the test; where the "
            "environment forbids it the page under test does not exist"),
        lit("Entra sign-in needs a public URL", "the hosted sign-in path needs KRUSGRAPH_PUBLIC_URL, which the test "
            "sets when it can"),
    ],
    # ------------------------------------------------------------------ not in CI: gaps ----------------------------------
    "GAP: a Python package CI does not install where the test runs": [
        lit("import pyspark", "tests/test_bl14_daily_rules.py runs one generated notebook in Spark, but the notebooks "
            "job does not run that file and the test job has no pyspark", 1),
        rx(r"import (pandas|sklearn|openpyxl|pyarrow\.parquet)", "in no extra and outside the notebooks job's files: "
           "tests/test_aa1_advanced_stages.py (a whole file), one test of tests/test_check.py and one of "
           "tests/test_tb2_sap_landing.py are skipped in CI", 4),
        lit("import PIL", "Pillow reads the pixel sizes of images; in no extra, so those size checks are skipped in CI", 3),
    ],
    "GAP: a tool CI's test job does not install": [
        lit("xmllint not installed", "validates the workload manifest against its XSD; CI's test job installs no "
            "libxml2-utils", 3),
        lit("pdftotext (poppler) is not installed here; the print-media layout test above still runs", "reads the "
            "printed PDF's text; CI's test job installs no poppler", 1),
        lit("workload/Workload/node_modules is not installed (npm ci there); CI's test job does not install it",
            "the editor's own dependencies; the test job leaves them out", 2),
        lit("workload/Workload/node_modules is not installed (the workload job checks it with npm test)",
            "as above; the workload job runs the editor's npm test instead", 1),
        lit("no built editor: set KRUSGRAPH_WORKLOAD_DIST to a webpack --output-path outside the repository",
            "the built editor is not in the repository and the test job does not build it", 1),
    ],
    "GAP: needs a live service": [
        lit("set KRUSGRAPH_SQLSERVER_DSN to run against a SQL Server", "needs a SQL Server; CI has none", 1),
        lit("verify_build live check not configured: set KRUSGRAPH_LIVE_POWERBI_TOKEN, KRUSGRAPH_LIVE_WORKSPACE and "
            "KRUSGRAPH_LIVE_MODEL to run it", "needs live Fabric with a token; never in CI (docs/LIVE-TEST.md)", 1),
        rx(r"verify_build live check skipped: the token has neither Dataset\.Read\.All nor .*", "the live check's "
           "token lacks the scope; only reachable with a live token", 2),
    ],
    "GAP: needs git history or a branch CI's checkout does not have": [
        lit("no git checkout", "the test reads git's file list; an unpacked archive has none", 2),
        lit("no origin/main here", "compares with origin/main, which CI's one-commit checkout does not fetch", 1),
        lit("not on the WP1 branch", "a check of round WP1's own branch; skipped on every other branch, so also on "
            "main and in CI", 1),
    ],
    "GAP: waits for something that is not in the repository": [
        lit("no screenshots yet (taken after n227 releases the chat cards)", "docs/directory/screenshots does not "
            "exist, so this test runs nowhere", 1),
        lit("{sp.M3_DESIGN} is not in this checkout yet (round XSYS1, pull request #474)", "the file is in the "
            "repository since that round, so this branch is not taken any more; it could be an assertion", 1),
        lit("no llms_txt function", "discovery.llms_txt exists, so this branch is not taken any more; it could be "
            "an assertion", 1),
        lit("<dynamic: pending[n]>", "strict xfail for the pages listed in PENDING of tests/test_n146_one_source.py; "
            "each has its reason there, and a page that starts passing fails the run", 1),
    ],
}


def _entries() -> list[tuple[str, Entry]]:
    return [(group, e) for group, entries in ALLOWED.items() for e in entries]


def classify(skips: list[Skip]) -> tuple[dict[tuple[str, str], list[Skip]], list[Skip], list[Skip]]:
    """({(group, pattern): its skips}, the skips no entry matches, the skips more than one entry matches)."""
    used: dict[tuple[str, str], list[Skip]] = {(g, e.pattern): [] for g, e in _entries()}
    unknown, twice = [], []
    for s in skips:
        hits = [(g, e) for g, e in _entries() if s.reason and re.fullmatch(e.pattern, s.reason, re.S)
                and (not e.files or s.file in e.files)]
        if any(e.files for _, e in hits):                       # an entry for this file goes before the general ones
            hits = [(g, e) for g, e in hits if e.files]
        hits = [(g, e.pattern) for g, e in hits]
        if not hits:
            unknown.append(s)
        elif len(hits) > 1:
            twice.append(s)
        else:
            used[hits[0]].append(s)
    return used, unknown, twice


def per_group(skips: list[Skip]) -> dict[str, int]:
    used, _, _ = classify(skips)
    count: Counter[str] = Counter()
    for (group, _pattern), hits in used.items():
        count[group] += len(hits)
    return {g: count[g] for g in ALLOWED}


# ---------------------------------------------------------------- the scan itself ----------------------------------------

SAMPLE = '''
import pytest as pt
import unittest
from pytest import importorskip, mark, skip as leave
from _pytest.outcomes import xfail

WHY = "needs " "a thing"
yaml = importorskip("yaml")
needs = pt.mark.skipif(True, reason=WHY)

def _need(why):
    if why:
        leave(why)

@mark.skip
def test_bare(): ...

@pt.mark.skip("old")
def test_old(shop):
    shop.skip("not pytest")
    _need(f"no {shop.name} here")
    leave(WHY + f" ({shop.code})")
    pt.skip(reason=str(shop))
    xfail("later")

class T(unittest.TestCase):
    @unittest.skipIf(True, "never")
    def test_a(self):
        self.skipTest("no")
        raise unittest.SkipTest("stop")

P = [pt.param(1, marks=pt.mark.xfail), pt.param(2, marks=pt.mark.xfail(strict=True, reason=P0[2]))]
'''


def test_the_scan_reads_each_form_of_skip_with_its_reason_and_line():
    got = [(s.line, s.kind, s.reason) for s in scan_source(SAMPLE, "sample.py")]
    assert got == [
        (8, "pytest.importorskip", "import yaml"),
        (9, "pytest.mark.skipif", "needs a thing"),
        (15, "pytest.mark.skip", ""),                               # bare: no reason
        (18, "pytest.mark.skip", "old"),
        (21, "pytest.skip", "no {shop.name} here"),                 # through the helper _need
        (22, "pytest.skip", "needs a thing ({shop.code})"),
        (23, "pytest.skip", "<dynamic: str(shop)>"),
        (24, "pytest.xfail", "later"),
        (27, "unittest.skipIf", "never"),
        (29, "unittest.skipTest", "no"),
        (30, "unittest.SkipTest", "stop"),
        (32, "pytest.mark.xfail", ""),                              # bare inside pytest.param
        (32, "pytest.mark.xfail", "<dynamic: P0[2]>"),
    ]
    # shop.skip(...) on line 20 is not pytest's, and the helper's own pytest.skip(why) on line 13 is read at its callers
    assert not [s for s in got if s[0] in (13, 20)]


def test_the_scan_covers_every_test_file_and_finds_the_skips_text_search_finds():
    files = _test_files()
    assert (TESTS / "conftest.py") in files and Path(__file__).resolve() in files and len(files) > 400
    skips = scan_tests()
    # a plain text search for the four spellings, as a floor: the scan may not find fewer skips than the text names
    spelled = re.compile(r"pytest\.(?:skip|importorskip|mark\.skip|mark\.skipif)\(")
    this = Path(__file__).resolve()
    for p in files:
        if p == this:
            continue
        text = p.read_text(encoding="utf-8")
        rel = p.relative_to(ROOT).as_posix()
        mine = [s for s in skips if s.file == rel]
        assert len(mine) >= len(spelled.findall(text)), rel
    assert len(skips) > 300


# ---------------------------------------------------------------- the checks ---------------------------------------------

def test_every_skip_gives_a_reason():
    without = [str(s) for s in scan_tests() if not s.reason.strip()]
    assert not without, "a skip without a reason:\n" + "\n".join(without)


def test_every_skip_reason_is_on_the_allowlist():
    _, unknown, _ = classify(scan_tests())
    assert not unknown, ("a skip whose reason is not in ALLOWED of tests/test_skip1_skip_reasons.py. Make the test run "
                         "instead (a fixture, a recorded value), or add the reason with why it is legitimate:\n"
                         + "\n".join(str(s) for s in unknown))


def test_each_reason_matches_one_entry_and_each_entry_is_used():
    used, _, twice = classify(scan_tests())
    assert not twice, "\n".join(str(s) for s in twice)
    stale = [f"{group}: {pattern}" for (group, pattern), hits in used.items() if not hits]
    assert not stale, "no skip has this reason any more; remove the entry:\n" + "\n".join(stale)


def test_every_entry_says_why_and_the_patterns_compile():
    seen = set()
    for group, e in _entries():
        re.compile(e.pattern)
        assert len(e.why.split()) >= 4, (group, e.pattern)
        assert e.pattern not in seen, e.pattern
        seen.add(e.pattern)
        assert (e.limit is not None) == group.startswith("GAP: "), (group, e.pattern)   # only gaps carry a limit


def test_a_gap_does_not_grow():
    used, _, _ = classify(scan_tests())
    grown = [f"{group}: {e.pattern}: {len(used[(group, e.pattern)])} skips, limit {e.limit}"
             for group, e in _entries() if e.limit is not None and len(used[(group, e.pattern)]) > e.limit]
    assert not grown, "more tests are skipped for a reason listed as a gap:\n" + "\n".join(grown)


def test_an_unknown_reason_a_missing_reason_and_a_grown_gap_are_each_seen():
    new = scan_source('import pytest\n\ndef test_x():\n    pytest.skip("the dog ate it")\n', "tests/test_new.py")
    used, unknown, twice = classify(new)
    assert [str(s) for s in unknown] == ["tests/test_new.py:4: pytest.skip: 'the dog ate it'"] and not twice
    bare = scan_source("import pytest\n\n@pytest.mark.skip\ndef test_x(): ...\n", "tests/test_new.py")
    assert [s.reason for s in bare] == [""] and classify(bare)[1] == bare
    known = scan_source('import pytest\npytest.importorskip("PIL")\n', "tests/test_new.py")
    used, unknown, _ = classify(known * 4)
    group = "GAP: a Python package CI does not install where the test runs"
    entry = next(e for e in ALLOWED[group] if e.pattern == re.escape("import PIL"))
    assert not unknown and len(used[(group, entry.pattern)]) == 4 > entry.limit
    # the same reason in a file of the notebooks job is that job's; in any other file it is the gap
    spark = 'import pytest\npytest.importorskip("pyspark")\n'
    for file, where in ((NOTEBOOK_JOB_FILES[0], "a Python package of CI's notebooks job"), ("tests/test_new.py", group)):
        used, unknown, twice = classify(scan_source(spark, file))
        assert [g for (g, _), hits in used.items() if hits] == [where] and not unknown and not twice
    assert all((ROOT / f).is_file() for f in NOTEBOOK_JOB_FILES)


def test_no_test_is_left_out_by_configuration():
    """A test can also be hidden without a skip: by collect_ignore in a conftest or by an option in pytest's settings."""
    for p in _test_files():
        if p.resolve() == Path(__file__).resolve():
            continue
        tree = ast.parse(p.read_text(encoding="utf-8"))
        names = {t.id for n in ast.walk(tree) if isinstance(n, ast.Assign) for t in n.targets if isinstance(t, ast.Name)}
        names |= {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
        hidden = names & {"collect_ignore", "collect_ignore_glob", "pytest_ignore_collect", "pytest_collection_modifyitems",
                          "pytest_deselected"}
        assert not hidden, (p.name, hidden)
    settings = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    block = settings[settings.index("[tool.pytest.ini_options]"):]
    block = block[:block.index("\n[", 1)] if "\n[" in block[1:] else block
    for word in ("addopts", "--deselect", "--ignore", "norecursedirs"):
        assert word not in block, word
    assert not [n for n in ("pytest.ini", "tox.ini", "setup.cfg", "conftest.py") if (ROOT / n).exists()]


def test_the_changelog_names_the_round():
    from tests.changelog_text import changelog_text
    assert "Round SKIP1" in changelog_text()


if __name__ == "__main__":
    all_skips = scan_tests()
    used, unknown, twice = classify(all_skips)
    for group, n in per_group(all_skips).items():
        print(f"{n:4d}  {group}")
        for e in ALLOWED[group]:
            for reason, k in sorted(Counter(s.reason for s in used[(group, e.pattern)]).items()):
                print(f"      {k:4d}  {reason!r:.100}")
    print(f"{len(all_skips):4d}  in all; {len(unknown)} unknown, {len(twice)} matched twice")
    sys.exit(1 if unknown or twice else 0)
