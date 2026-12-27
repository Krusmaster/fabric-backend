"""DOCTRUE1 (27 December 2026): what the documentation says is checked where that is cheap.

- docs/RULE-NAMES.md names the codes the code has: a rule added to a family, or taken away, needs its row;
- docs/README.md, the way in to docs/, links only pages that exist, and the pages it says are kept up to date;
- a page that installs the library in a Fabric notebook links the one place that says which notebook can (Python version),
  and the calls shown there are ones the library has, with the dry run asked for;
- tools/docs_lint.py reads README, the examples, the plugin and the skills, and flags an install line pip cannot follow.
"""
import ast
import importlib.util
import inspect
import re
import sys
import tomllib
from pathlib import Path

import pytest

import fabric_backend
from fabric_backend import analysis_plan, bank_files, cross_match, infer, peppol, privacy, sie4, sweep_readers

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("docs_lint_doctrue1", ROOT / "tools" / "docs_lint.py")
lint = importlib.util.module_from_spec(_spec)
sys.modules["docs_lint_doctrue1"] = lint
_spec.loader.exec_module(lint)

PAGE = (ROOT / "docs" / "RULE-NAMES.md").read_text(encoding="utf-8")


def _said(module: str, letter: str) -> set[str]:
    """The codes with this letter in the rows of RULE-NAMES.md that name this place in the code."""
    out = set()
    for row in PAGE.splitlines():
        cells = [c.strip() for c in row.strip("|").split("|")]
        if not row.startswith("| ") or len(cells) != 4 or module not in cells[3]:
            continue
        for a, b in re.findall(rf"\b{letter}(\d+)(?:–{letter}(\d+))?\b", cells[0]):
            out |= {f"{letter}{n}" for n in range(int(a), int(b or a) + 1)}
    return out


def _codes(names, letter: str) -> set[str]:
    return {n for n in names if re.fullmatch(rf"{letter}\d+", n)}


@pytest.mark.parametrize("module, letter, names", [
    ("infer.RULES", "K", infer.RULES), ("infer.RULES", "R", infer.RULES), ("cross_match.py", "M", cross_match.ORDER),
    ("sie4.py", "L", sie4.RULES), ("peppol.py", "EI", peppol.RULES), ("bank_files.py", "P", bank_files.PERSONAL_RULES),
    ("privacy.py", "P", privacy.RULES), ("analysis_plan.py", "A", None), ("sweep_readers.py", "R", None)])
def test_the_rule_page_names_the_codes_the_code_has(module, letter, names):
    if names is None:
        source = {"analysis_plan.py": analysis_plan, "sweep_readers.py": sweep_readers}[module]
        names = re.findall(rf"\"({letter}\d+)\"", Path(source.__file__).read_text(encoding="utf-8"))
    assert _codes(names, letter), "no code found: the test reads the wrong name"
    assert _said(module, letter) == _codes(names, letter)


def test_the_way_in_to_docs_links_pages_that_exist():
    page = ROOT / "docs" / "README.md"
    targets = re.findall(r"\]\(([^)#]+)", page.read_text(encoding="utf-8"))
    assert len(targets) > 30
    assert [t for t in targets if not (page.parent / t).is_file()] == []


def test_the_lint_reads_the_pages_outside_docs_too():
    read = {lint.rel(p) for p in lint.text_files()}
    assert {"README.md", "INSTALL.md", "AGENTS.md", "examples/agent_benchmark/README.md"} <= read
    assert any(p.startswith("plugin/") for p in read) and any(p.startswith("docs/systems/") for p in read)
    assert {lint.rel(p) for p in lint.doc_link_files()} >= {"README.md", "INSTALL.md"}


@pytest.mark.parametrize("line, wrong", [
    ('pip install "fabric-backend[mcp]"', True),
    ("Run `pip install fabric-backend` first.", True),
    ("pip install git+https://github.com/Krusmaster/fabric-backend[mcp]", True),
    ("pip install 'git+https://github.com/Krusmaster/fabric-backend.git@v1.0.0[mcp]'", True),
    ("%pip install git+https://github.com/Krusmaster/fabric-backend", False),
    ('pip install "fabric-backend[mcp] @ git+https://github.com/Krusmaster/fabric-backend"', False),
    ('%pip install "fabric-backend @ git+https://github.com/Krusmaster/fabric-backend@v0.8.1" --quiet', False)])
def test_an_install_line_is_one_pip_can_follow(tmp_path, monkeypatch, line, wrong):
    page = tmp_path / "README.md"
    page.write_text(f"# Install\n\n{line}\n", encoding="utf-8")
    monkeypatch.setattr(lint, "ROOT", tmp_path)
    monkeypatch.setattr(lint, "text_files", lambda: [page])
    assert [f.line for f in lint.check_install()] == ([3] if wrong else [])


NOTEBOOK = "NOTEBOOKS.md#use-the-library-in-a-notebook"


def test_a_page_with_a_notebook_install_links_the_python_requirement():
    pages = {lint.rel(p): p.read_text(encoding="utf-8") for p in lint.text_files()}
    install = re.compile(r"^\s*`?%pip install .*Krusmaster/fabric-backend", re.M)
    with_install = [p for p, text in pages.items() if install.search(text) and p != "docs/NOTEBOOKS.md"]
    assert "README.md" in with_install and len(with_install) >= 8
    assert [p for p in with_install if NOTEBOOK not in pages[p]] == []


def _section() -> str:
    text = (ROOT / "docs" / "NOTEBOOKS.md").read_text(encoding="utf-8")
    return text.split("## Use the library in a notebook\n")[1].split("\n## ")[0]


def test_the_notebook_section_says_the_python_the_package_asks_for():
    asks = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["requires-python"]
    assert asks == ">=3.12" and "**It needs Python 3.12 or later**" in _section()


def test_the_notebook_section_calls_what_the_library_has():
    calls = {}
    for code in re.findall(r"```python\n(.*?)```", _section(), re.S):
        if code.startswith("%pip"):
            continue
        for node in ast.walk(ast.parse(code)):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and getattr(node.func.value, "id", "") == "fb":
                calls[node.func.attr] = {k.arg: k.value for k in node.keywords}
    assert set(calls) == {"plan_from", "create"}
    for name, given in calls.items():
        inspect.signature(getattr(fabric_backend, name)).bind(**given)
    assert calls["create"]["dry_run"].value is True
    assert inspect.signature(fabric_backend.create).parameters["dry_run"].default is False      # as the section says
