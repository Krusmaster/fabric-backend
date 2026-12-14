"""The SAP Data Dictionary rules (D1, D2, D3, D6, D7; round SR2): a seam since round SAPX1 (14 December 2026).

The rules themselves are part of the SAP pack, which is part of the hosted Krusgraph service and is not in this
open-source repository (private_ext.py). With the pack installed, every attribute of this module is the pack's own
(`krusgraph_sap_pack.ddic`). Without it the dictionary is never read: present() is False, so infer.plan never calls
plan(), digest() is None, and a direct call of plan() says that the SAP pack is not installed in this build.
"""
from __future__ import annotations

from . import private_ext as plugins


def _plan(*args, **kwargs):
    raise plugins.NotInstalled("the SAP Data Dictionary rules")


_FALLBACK = {
    "RULE": "SAP DDIC", "PROVENANCE": "declared by the SAP Data Dictionary, not counted", "FIELDS": {}, "REQUIRED": {}, "MAX_COUNTS": 0, "TEXT_TABLES": (),
    "present": lambda schema: False,
    "dictionary_tables": lambda schema: {},
    "digest": lambda p, limit=40: None,
    "plan": _plan, "candidates": _plan, "count": _plan, "compare": _plan,
}


def __getattr__(name: str):
    return plugins.attr("ddic", name, _FALLBACK)
