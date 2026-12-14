"""How far each SAP field name Krusgraph reads has been checked: the levels, in one place (round SRN, 13 December 2026).

The SAP business-rule steps (ddic.py, sap_flow.py, sap_terms.py) read SAP tables and fields by name. Each name is at
one of these levels, and the docs page /docs/concepts/sap-business-rules says which names are at which:

    HELP_PAGES           found on SAP's public help pages (help.sap.com) on 11 December 2026
    STANDARD_DICTIONARY  matches SAP's standard data dictionary (SAP ECC and SAP S/4HANA); not checked in a system.
                         Confirmed from the standard dictionary on 13 December 2026, not by reading an SAP system
    NOT_CHECKED          not checked against SAP documentation

Each module keeps its own tuple of names at the STANDARD_DICTIONARY level (`STANDARD_DICTIONARY_NAMES`) and of names
not checked (`NOT_CHECKED`, empty today); every other name it reads is at the HELP_PAGES level. A name at any level
that does not match the landed columns is reported as a column not found, and the rule that needs it reads nothing.
"""
from __future__ import annotations

HELP_PAGES = "found on SAP's public help pages (11 December 2026)"
STANDARD_DICTIONARY = "matches SAP's standard data dictionary; not checked in a system"
NOT_CHECKED = "not checked against SAP documentation"
CONFIRMED_ON = "13 December 2026"


def level(name: str, standard: tuple[str, ...] | set[str], not_checked: tuple[str, ...] | set[str] = ()) -> str:
    """The level of `name` ("TABLE.FIELD") given a module's two tuples."""
    if name in not_checked:
        return NOT_CHECKED
    if name in standard:
        return STANDARD_DICTIONARY
    return HELP_PAGES


def missing_note(names: list[str], standard, not_checked=(), where: str = "") -> str:
    """The note added to "lacks the column(s) ..." when a missing name is not at the HELP_PAGES level."""
    if any(n in not_checked for n in names):
        return f"; these names are {NOT_CHECKED} ({where}.NOT_CHECKED)"
    if any(n in standard for n in names):
        return (f"; these names {STANDARD_DICTIONARY} ({where}.STANDARD_DICTIONARY_NAMES): your mirror may name "
                "them differently")
    return ""


def report(standard, not_checked=()) -> dict:
    """The names part of a step's report: each level with its names."""
    return {STANDARD_DICTIONARY: sorted(standard), NOT_CHECKED: sorted(not_checked)}
