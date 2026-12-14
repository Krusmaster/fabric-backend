"""Declared rules as a file (rules P1 and up; round SR5): a seam since round SAPX1 (14 December 2026).

The rules file reader is part of the SAP pack, which is part of the hosted Krusgraph service and is not in this
open-source repository (private_ext.py). With the pack installed, every attribute of this module is the pack's own
(`krusgraph_sap_pack.declared_rules`). Without it a rules file is not read: load, check and apply say that the SAP pack
is not installed in this build (a ValueError, so a tool answers it as bad input), and what the drafts read from a plan
without a rules file (text, measures) is None and empty.
"""
from __future__ import annotations

from . import private_ext as plugins


class _FileError(ValueError):
    """The file could not be read (with the pack installed, the pack's own FileError is used)."""


def _read(*args, **kwargs):
    raise plugins.NotInstalled("a declared rules file")


_FALLBACK = {
    "FORMAT": "krusgraph-declared-rules", "RULE": "declared rules file", "PROVENANCE": "declared by a rules file, not counted", "FileError": _FileError,
    "load": _read, "check": _read, "apply": _read,
    "text": lambda report, table, column: None,
    "measures": lambda report, tables, taken: [],
}


def __getattr__(name: str):
    return plugins.attr("declared_rules", name, _FALLBACK)
