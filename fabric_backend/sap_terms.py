"""SAP business words and customizing (D4, D5, C1 to C6; round SR4): a seam since round SAPX1 (14 December 2026).

The rules themselves are part of the SAP pack, which is part of the hosted Krusgraph service and is not in this
open-source repository (private_ext.py). With the pack installed, every attribute of this module is the pack's own
(`krusgraph_sap_pack.sap_terms`). Without it SAP's text and customizing tables are never read: present() is False, so
infer.plan never calls check(); what the drafts read (describe, alt_label, description, code_list, text) is None,
contract_rules() is empty and digest() is None.
"""
from __future__ import annotations

from . import private_ext as plugins


def _check(*args, **kwargs):
    raise plugins.NotInstalled("SAP's texts and customizing rules")


_FALLBACK = {
    "RULE": "SAP terms", "RULE_VERSION": "not installed", "PROVENANCE": "declared by SAP's text and customizing tables, not counted", "FIELDS": {}, "MAX_COUNTS": 0,
    "present": lambda schema: False,
    "tables": lambda schema: {},
    "check": _check,
    "text": lambda report, table, column: None,
    "code_list": lambda report, table, column: None,
    "description": lambda report, table, column, limit=12: None,
    "describe": lambda plan, table, column: None,
    "alt_label": lambda plan, table, column: None,
    "contract_rules": lambda report: [],
    "digest": lambda report: None,
}


def __getattr__(name: str):
    return plugins.attr("sap_terms", name, _FALLBACK)
