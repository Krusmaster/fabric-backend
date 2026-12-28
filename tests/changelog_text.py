"""CHANGELOG.md as the tests read it: the file with the pending fragments in changelog.d/ in their place (round CL1,
tools/changelog.py `read`), so a round's line counts as in the changelog before and after `--build`."""
from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("krusgraph_changelog_tool", ROOT / "tools" / "changelog.py")
tool = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tool)


def changelog_text(root: Path = ROOT) -> str:
    return tool.read(root)


def changelog_file(root: Path = ROOT) -> str:
    """The file alone, as a tag has it (REL081). Only for a test about the file itself, never to look for a round's line:
    that line may still be a fragment."""
    return (root / "CHANGELOG.md").read_text(encoding="utf-8")
