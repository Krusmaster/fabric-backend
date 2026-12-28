"""GOLDSUM1 (28 December 2026): what the SAP pack lacked, behind the operator switch KRUSGRAPH_SAP_LINKS (off by default:
the pack, its counts and every plan stay as before).

| Added | What it rests on |
|---|---|
| LFB1 (MANDT, BUKRS, AKONT) to SKB1 | AKONT in LFB1 is the "reconciliation account in general ledger accounting" (SAP Help Portal). SKB1 is keyed by company code and account in the pack already, which links KNB1.AKONT the same way |
| VBAP and LIPS (MANDT, WERKS) to T001W | VBAP.WERKS is the plant (extractor 2LIS_11_VAITM), LIPS.WERKS the delivering plant, and plants are in T001W by WERKS (SAP Help Portal) |
| The table MARD with the key MANDT, MATNR, WERKS, LGORT, linked to MARA and T001W | Stock is kept per material, plant and storage location (Material Master Data Structures, SAP Help Portal). Without it the key is counted in the rows, and one storage location per plant looks like a key without LGORT |

The pages were read, or found by search, on 28 December 2026; SKB1's own key was not found on a page of its own. A pack is a
suggestion with a source: validate_plan counts these links as it counts every other.
"""
from __future__ import annotations

import os

FLAG = "KRUSGRAPH_SAP_LINKS"
_ON = {"1", "true", "yes", "on"}
MODULE = "procure_to_pay"
_HELP = "https://help.sap.com/docs/"
SOURCES = {
    "sap_help_reconciliation": {"title": "SAP Help Portal: supplier master, company code data (LFB1), reconciliation account", "publisher": "SAP", "fetched": True,
                                "url": _HELP + "SAP_PROFITABILITY_PERFORMANCE_MANAGEMENT/7fa13890d47b4c69bbb62175e84e4aa8/e269c673ce184f5692287861a862fe23.html"},
    "sap_help_plant": {"title": "SAP Help Portal: plants in sales and delivery items (LIPS-WERKS, T001W)", "publisher": "SAP", "fetched": True,
                       "url": _HELP + "SUPPORT_CONTENT/sd/3362915523.html"},
    "sap_help_order_plant": {"title": "SAP Help Portal: extractor 2LIS_11_VAITM, order item data (VBAP-WERKS, plant)", "publisher": "SAP", "fetched": True,
                             "url": "https://help.sap.com/doc/saphelp_nw74/7.4.16/en-US/3a/27b6962129448ebe71fd945cfa8823/content.htm"},
    "sap_help_mard": {"title": "SAP Help Portal: Material Master Data Structures (MARD per material, plant and storage location)", "publisher": "SAP", "fetched": True,
                      "url": _HELP + "SUPPORT_CONTENT/ldm/3363506132.html"},
}


def on(environ=None) -> bool:
    return (environ if environ is not None else os.environ).get(FLAG, "").strip().lower() in _ON


def _link(source: str, cols: list[str], target: str, target_cols: list[str], why: str, **more) -> dict:
    return {"source": source, "source_cols": cols, "target": target, "target_cols": target_cols, "cardinality": "many-to-one", **more,
            "sources": [why], "module": MODULE}


def extended(pack: dict) -> dict:
    """The merged SAP pack with the additions, in place; as it is with the switch off. A link or table the pack already has
    is not added again."""
    if not on():
        return pack
    have = {(r["source"], tuple(r["source_cols"]), r["target"]) for r in pack["relationships"]}
    if "MARD" not in pack["tables"]:
        pack["tables"]["MARD"] = {"name": "MARD", "level": "master", "en": "Material master, storage location data", "de": "Lagerortdaten zum Material",
                                  "key": ["MANDT", "MATNR", "WERKS", "LGORT"], "number_columns": ["MATNR"], "sources": ["sap_help_mard"], "module": MODULE}
    for r in (_link("LFB1", ["MANDT", "BUKRS", "AKONT"], "SKB1", ["MANDT", "BUKRS", "SAKNR"], "sap_help_reconciliation", role="reconciliation_account"),
              _link("VBAP", ["MANDT", "WERKS"], "T001W", ["MANDT", "WERKS"], "sap_help_order_plant"),
              _link("LIPS", ["MANDT", "WERKS"], "T001W", ["MANDT", "WERKS"], "sap_help_plant"),
              _link("MARD", ["MANDT", "MATNR"], "MARA", ["MANDT", "MATNR"], "sap_help_mard"),
              _link("MARD", ["MANDT", "WERKS"], "T001W", ["MANDT", "WERKS"], "sap_help_mard")):
        if (r["source"], tuple(r["source_cols"]), r["target"]) not in have:
            pack["relationships"].append(r)
    pack["sources"].update(SOURCES)
    return pack
