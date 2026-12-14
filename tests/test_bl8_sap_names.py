"""2026-11-21, round BL8 (sprint item BL8, backlog C-10). SAP tables found with any prefix or suffix.

A landed SAP table carries the system id, the client or a landing word (`ecc_VBAK`, `VBAK_800`, `P01_VBAK`): the pack
finds it and says why. A table under a name that says nothing is recognised by its key columns (MANDT + KUNNR) as a
suggestion, not applied, so the renamed corpus keeps its published scores. Two tables pointing at one pack table are
reported, never guessed. A non-SAP schema matches nothing.
"""
from __future__ import annotations

import pytest

from fabric_backend import sap_pack
from fabric_backend.schema import Schema

HEADER = ["MANDT", "VBELN", "KUNNR", "AUART", "NETWR", "WAERK"]
ITEM = ["MANDT", "VBELN", "POSNR", "MATNR", "NETWR", "WAERK"]
CUSTOMER = ["MANDT", "KUNNR", "NAME1", "LAND1"]


def schema(tables: dict[str, list[str]]) -> Schema:
    rows = [("s", t, c, "nvarchar", i) for t, cols in tables.items() for i, c in enumerate(cols, 1)]
    return Schema.from_information_schema(rows, schema="s")


# ---------------------------------------------------------------- the names an SAP architect tries first


@pytest.mark.parametrize("name", ["VBAK_old_stuff", "VBAKX", "my_sales_VBAK", "dim_Customer", "stg-customers"])
def test_a_word_that_is_not_a_landing_affix_is_not_stripped(name):
    # a version, a client, a system id or a landing word only; an alias (CUSTOMER of I_Customer) never takes an affix
    assert sap_pack._affixed(name) is None


def test_the_other_packs_take_no_affix():
    assert sap_pack.pack_table("P01_Account", "salesforce") is None
    assert sap_pack._affixed("P01_Account", "salesforce") is None


# ---------------------------------------------------------------- an unknown name with SAP's key columns


# ---------------------------------------------------------------- ambiguity


# ---------------------------------------------------------------- what must not change

def test_the_shop_matches_nothing():
    from fabric_backend import seed
    s = seed.schema()
    assert sap_pack.match(s) is None
    assert all(r["pack_table"] is None and r["how"] is None for r in sap_pack.recognise(s))
