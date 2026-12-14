"""SAP mirror metadata (round n129): keys from a mirrored source's `_metadata.json` win over the SAP pack and the name
rules, and say so per key and per link; the drafted source-to-mirror check. Synthetic SAP-like tables only: column
lists as a SQL analytics endpoint shows them (INFORMATION_SCHEMA rows) and `_metadata.json` files in the format of the
open mirroring landing zone page (`{"keyColumns": [...]}`). No rows and no names from any real SAP system."""
from __future__ import annotations

import json

import pytest

from fabric_backend import dictionary, sap_mirror, sap_pack
from fabric_backend.infer import plan as infer_plan
from fabric_backend.sap_pack import MIRROR_RULE, RULE
from fabric_backend.schema import Column, Schema
from tests import sap_support

O2C = ["VBAK", "VBAP", "VBEP", "KNA1"]


def _files(**keys) -> dict:
    """`_metadata.json` per table folder, written and parsed as the landing zone holds them."""
    return {t: json.loads(json.dumps({"keyColumns": k})) for t, k in keys.items()}


def test_read_takes_both_spellings_and_rejects_what_is_not_a_key_list():
    md = sap_mirror.read({"VBAK": {"keyColumns": ["MANDT", "VBELN"]}, "VBAP": {"KeyColumns": ["MANDT", "VBELN", "POSNR"]},
                          "KNA1": {"FileExtension": "csv"}})
    assert md["VBAK"]["keys"] == ["MANDT", "VBELN"] and md["VBAP"]["keys"] == ["MANDT", "VBELN", "POSNR"]
    assert md["VBAK"]["key_from"] == sap_mirror.KEY_FROM and "KNA1" not in md
    for bad in ({"keyColumns": []}, {"keyColumns": "VBELN"}, {"keyColumns": [""]}):
        with pytest.raises(ValueError):
            sap_mirror.read({"VBAK": bad})


def test_mirror_keys_win_over_the_name_rules_on_a_table_no_pack_knows():
    rows = [("sap", "orders", c, "nvarchar(10)", i) for i, c in enumerate(["mandt", "order_no", "order_id"], 1)]
    rows += [("sap", "order_lines", c, "nvarchar(10)", i) for i, c in enumerate(["mandt", "order_id", "line_no"], 1)]
    s = Schema.from_information_schema(rows, schema="sap")
    assert infer_plan(s).keys["orders"][0] == ["order_no"]               # what the name rules read: no client
    p, m = sap_mirror.plan(s, sap_mirror.read(_files(orders=["mandt", "order_no"])))
    assert m is None and p.keys["orders"] == (["mandt", "order_no"], MIRROR_RULE)
