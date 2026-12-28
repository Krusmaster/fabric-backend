"""DOCREAD2 (28 December 2026): facts that older pages kept after the code or the service had moved on.

- the click path to a Claude connector is the one the site gives (Customize > Connectors), not Claude's older Settings;
- a page that lists the hosted app's Fabric permissions one by one lists Dataset.Read.All too;
- no page says that no version is tagged; docs/OPERATIONS.md section 7 names the tags;
- the CLI's skill file states the package's version and every command in COMMANDS
  (`demo` is left out on purpose, krusgraph_cli.EXTRA_COMMANDS);
- a system page that says another system has a pack links to a page that does not deny it.
"""
import re
import tomllib
from pathlib import Path

import pytest

from fabric_backend import access, krusgraph_cli

ROOT = Path(__file__).resolve().parent.parent
PAGES = [p for d in ("docs", "plugin", "fabric_backend") for p in sorted((ROOT / d).rglob("*"))
         if p.suffix in (".md", ".html", ".py") and p.is_file()] + [ROOT / "README.md"]


def test_the_claude_connector_path_is_the_current_one():
    old = re.compile(r"Settings\s*(?:>|→|&gt;)\s*Connectors")
    bad = [str(p.relative_to(ROOT)) for p in PAGES if old.search(p.read_text(encoding="utf-8"))]
    assert not bad, f"Claude's connectors are under Customize > Connectors now: {bad}"


@pytest.mark.parametrize("page", ["docs/PILOT-ONBOARDING.md", "docs/TRUST-PACK.md"])
def test_the_permission_lists_hold_every_scope_the_app_asks_for(page):
    text = (ROOT / page).read_text(encoding="utf-8")
    missing = [g.scope for g in access.table_grants() if f"`{g.scope}`" not in text]
    assert not missing, f"{page} does not list {missing} (fabric_backend/access.py, table_grants)"


def test_no_page_says_that_no_version_is_tagged():
    said = re.compile(r"no version (?:is|has been) tagged", re.I)
    bad = [str(p.relative_to(ROOT)) for p in PAGES if p.suffix == ".md" and said.search(" ".join(p.read_text(encoding="utf-8").split()))]
    assert not bad, bad


def test_the_cli_skill_states_the_version_and_every_command():
    head = (ROOT / "fabric_backend" / "skills" / "SKILL.md").read_text(encoding="utf-8").split("\n---\n", 1)[0]
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    assert f"\nversion: {version}\n" in head
    assert set(re.findall(r"^  - name: (\S+)", head, re.M)) == set(krusgraph_cli.COMMANDS)


def test_a_system_page_promises_no_pack_that_the_linked_page_denies():
    systems = ROOT / "docs" / "systems"
    denied = re.compile(r"\bno pack\b|pack is designed, not built", re.I)
    bad = [(p.name, to) for p in sorted(systems.glob("*.md"))
           for to in re.findall(r"there is a pack.*?\]\(([\w-]+\.md)\)", p.read_text(encoding="utf-8"))
           if denied.search((systems / to).read_text(encoding="utf-8"))]
    assert not bad, bad
