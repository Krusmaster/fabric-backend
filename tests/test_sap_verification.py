"""From a validate_plan answer on SAP tables to a status per pack relationship (round n31): the proposals, and
recording the verified ones in a copy of the pack files. Synthetic rows in SQLite; no SAP system."""
from __future__ import annotations

import json
import shutil

import pytest

from fabric_backend import cli, evidence, sap_pack
from fabric_backend.infer import plan
from tests.test_sap_inference import _sqlite


@pytest.fixture
def answer():
    s, execute = _sqlite({
        "VBAK": (["MANDT", "VBELN", "KUNNR", "VKORG"], [("100", "0000000001", "0000000010", "1000"), ("100", "0000000002", "0000000010", "1000")]),
        "VBAP": (["MANDT", "VBELN", "POSNR", "MATNR"], [("100", "0000000001", "000010", "M1"), ("100", "0000000003", "000010", "M1")]),
        "KNA1": (["MANDT", "KUNNR"], [("100", "0000000010")]),
        "MARA": (["MANDT", "MATNR"], [("100", "M1")]),
        "TVKO": (["MANDT", "VKORG"], []),
    })
    return evidence.validate(plan(s), execute)


def test_other_rules_are_not_proposed():
    report = sap_pack.verification({"keys": [], "relationships": [
        {"source": "orders", "columns": ["customer_id"], "target": "customers", "target_columns": ["customer_id"],
         "rule": "R1", "rows_with_value": 5, "orphans": 0}]}, "x", "2026-10-28")
    assert report["relationships"] == []


def test_synthetic_runs_are_refused(answer):
    with pytest.raises(ValueError, match="proves nothing"):
        sap_pack.write_verified(sap_pack.verification(answer, "synthetic SQLite rows", "2026-10-28"))
