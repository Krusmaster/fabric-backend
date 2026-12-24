"""Round DV1, 9 December 2026: landing evidence lights the Dynamics 365 pack.

Twelve of the dataverse module's twenty tables are marked `common_name` (account, contact, salesorder, ...), so before
this round a lakehouse holding only those never lit the dynamics365 pack: the names alone are ordinary words. When the
landing shows that the tables came from Dataverse through Link to Microsoft Fabric (IsDelete and SinkCreatedOn or
SinkModifiedOn on at least two of the matched tables and on at least half of them), rule "Link to Fabric landing"
(sap_pack.landing_evidence) lets them count. Such a match never wins over a pack that counts by its own names.

Synthetic schemas only (names, no rows): not run on a real Link to Fabric landing.
"""
from __future__ import annotations

import json

import pytest

from fabric_backend import landing, sap_pack
from fabric_backend.infer import PACK_RULE, plan
from fabric_backend.schema import Schema

SYSTEM = ["Id", "IsDelete", "SinkCreatedOn", "SinkModifiedOn", "versionnumber"]
ORDINARY = {                                         # six dataverse tables, every one marked common_name in the pack
    "account": ["accountid", "name", "parentaccountid", "primarycontactid"],
    "contact": ["contactid", "fullname", "parentcustomerid", "parentcustomeridtype"],
    "opportunity": ["opportunityid", "name", "customerid", "customeridtype", "estimatedvalue"],
    "salesorder": ["salesorderid", "name", "customerid", "customeridtype", "opportunityid", "totalamount"],
    "salesorderdetail": ["salesorderdetailid", "salesorderid", "productid", "quantity", "extendedamount"],
    "product": ["productid", "name", "productnumber"],
}
LINE = "dynamics365 pack: 6 tables, by Link to Fabric landing evidence (system columns on 6 of 6 tables)"


def _schema(tables: dict[str, list[str]]) -> Schema:
    info = [("dbo", t, c, "nvarchar", i) for t, cols in tables.items() for i, c in enumerate(cols, 1)]
    return Schema.from_information_schema(info, schema="dbo")


def _landed(tables: dict[str, list[str]], system=SYSTEM, only=None) -> dict[str, list[str]]:
    """The tables as Link to Fabric lands them: Id first, the system columns last (on `only`, or on every table)."""
    return {t: (["Id"] + cols + [c for c in system if c != "Id"]) if only is None or t in only else list(cols)
            for t, cols in tables.items()}


def test_every_table_of_the_fixture_is_an_ordinary_word_in_the_pack():
    tables = sap_pack.load("dynamics365")["tables"]
    for t in ORDINARY:
        assert tables[t.upper()]["common_name"] is True and tables[t.upper()]["module"] == "dataverse"


def test_link_to_fabric_system_columns_light_the_pack():
    s = _schema(_landed(ORDINARY))
    m = sap_pack.match_any(s)
    assert m is not None and m.pack == "dynamics365" and sorted(m.tables) == sorted(ORDINARY)
    assert sap_pack.distinctive(m) == []                                   # the names alone would not have done it
    assert m.lit_by["rule"] == sap_pack.LANDING_RULE == "Link to Fabric landing"
    assert m.lit_by["tables"] == sorted(ORDINARY) and m.lit_by["of"] == 6
    assert m.lit_by["words"] == LINE
    p = plan(s)
    assert p.pack["pack"] == "dynamics365" and p.pack["lit_by"]["words"] == LINE
    assert p.keys["account"] == (["accountid"], PACK_RULE)                 # the keys are the pack's, under the pack's rule
    assert LINE in p.summary().splitlines()


def test_the_same_tables_without_the_system_columns_stay_unlit():
    m = sap_pack.match_any(_schema(ORDINARY))
    assert m is None or m.pack != "dynamics365"
    assert plan(_schema(ORDINARY)).pack is None
    assert sap_pack.match(_schema(ORDINARY), "dynamics365") is not None    # asked by name it still reads them


@pytest.mark.parametrize("system", [["Id", "versionnumber"], ["Id", "IsDelete", "versionnumber"],
                                    ["Id", "SinkCreatedOn", "SinkModifiedOn"]])
def test_id_and_versionnumber_or_one_half_of_the_pair_are_not_enough(system):
    m = sap_pack.match_any(_schema(_landed(ORDINARY, system=system)))
    assert m is None or m.pack != "dynamics365"


def test_sink_modified_on_alone_with_is_delete_is_enough():
    m = sap_pack.match_any(_schema(_landed(ORDINARY, system=["IsDelete", "SinkModifiedOn"])))
    assert m is not None and m.pack == "dynamics365"


def test_the_threshold_two_tables_and_at_least_half():
    one = sap_pack.match_any(_schema(_landed(ORDINARY, only={"account"})))
    assert one is None or one.pack != "dynamics365"                        # one table is not two
    two = sap_pack.match_any(_schema(_landed(ORDINARY, only={"account", "contact"})))
    assert two is None or two.pack != "dynamics365"                        # 2 of 6 is less than half
    three = sap_pack.match_any(_schema(_landed(ORDINARY, only={"account", "contact", "salesorder"})))
    assert three is not None and three.pack == "dynamics365"               # 3 of 6 is half
    assert three.lit_by["words"].endswith("(system columns on 3 of 6 tables)")


def test_column_names_are_read_without_case():
    m = sap_pack.match_any(_schema(_landed(ORDINARY, system=["isdelete", "SINKCREATEDON"])))
    assert m is not None and m.lit_by["tables"] == sorted(ORDINARY)


def test_a_stronger_sap_match_is_never_overridden():
    sap = {"VBAK": ["MANDT", "VBELN", "AUART", "KUNNR", "NETWR"], "VBAP": ["MANDT", "VBELN", "POSNR", "MATNR", "NETWR"],
           "KNA1": ["MANDT", "KUNNR", "NAME1"]}
    two_dv = _landed({t: ORDINARY[t] for t in ("account", "contact")})
    m = sap_pack.match_any(_schema({**sap, **two_dv}))
    assert m.pack == "sap" and not m.lit_by                                # SAP 3 tables, Dataverse 2: SAP
    tie = sap_pack.match_any(_schema({**{t: sap[t] for t in ("VBAK", "VBAP")}, **two_dv}))
    assert tie.pack == "sap"                                               # a tie goes to the pack named by its own tables


def test_mixed_sap_and_more_dataverse_tables_reads_the_larger_and_landing_says_ambiguous():
    sap = {"VBAK": ["MANDT", "VBELN", "AUART", "KUNNR", "NETWR"], "VBAP": ["MANDT", "VBELN", "POSNR", "MATNR", "NETWR"]}
    s = _schema({**sap, **_landed(ORDINARY)})
    p = plan(s)
    assert p.pack["pack"] == "dynamics365" and p.pack["lit_by"]["of"] == 6
    got = landing.detect(s, "Lakehouse", p.pack)
    assert any(a["shape"] == "system" for a in got["ambiguous"])           # one plan reads one pack: still said
    assert got["applied"] is False                                         # not a clean Dataverse landing: a hint only


def test_another_pack_with_its_own_names_and_more_tables_wins():
    younium = {"subscriptions": ["id", "account_id", "status"],
               "subscription_versions": ["id", "subscription_id", "version"],
               "subscription_charges": ["id", "subscription_version_id", "product_id"],
               "products": ["id", "name"]}
    own = sap_pack.match_any(_schema(younium))
    assert own is not None and own.pack != "dynamics365" and sap_pack.distinctive(own)
    two_dv = _landed({t: ORDINARY[t] for t in ("account", "contact")})
    m = sap_pack.match_any(_schema({**younium, **two_dv}))
    assert m.pack == own.pack and not m.lit_by


def test_a_distinctive_dynamics_schema_reads_as_before_without_lit_by():
    s = _schema({"account": ["accountid", "name", "owninguser"], "systemuser": ["systemuserid", "fullname", "businessunitid"],
                 "businessunit": ["businessunitid", "name"]})
    p = plan(s)
    assert p.pack["pack"] == "dynamics365" and "lit_by" not in p.pack


def test_the_landing_hint_says_applied_for_this_case_only():
    s = _schema(_landed(ORDINARY))
    p = plan(s)
    got = landing.detect(s, "Lakehouse", p.pack)
    assert got["applied"] is True and got["note"] == landing.NOTE_APPLIED
    dv = next(x for x in got["shapes"] if x["shape"] == "dataverse")
    assert dv["applied"] is True and LINE in dv["evidence"]
    assert got["pack"]["engine"] == got["pack"]["suggested"] == "dynamics365"
    assert "Link to Fabric landing evidence" in got["pack"]["words"]
    plain = _schema(ORDINARY)                                              # without the columns: no shape, nothing applied
    hint = landing.detect(plain, "Lakehouse", plan(plain).pack)
    assert hint is None or hint["applied"] is False


def test_the_item_name_is_never_read():
    """Microsoft says not to depend on the lakehouse name Link to Fabric gives; the rule reads columns only."""
    import inspect
    src = inspect.getsource(sap_pack.landing_evidence)
    assert "displayName" not in src and "item_name" not in src
    named = _schema({f"dataverse_contoso_{t}": cols for t, cols in ORDINARY.items()})
    m = sap_pack.match_any(named)
    assert m is None or m.pack != "dynamics365"


# ------------------------------------------------------------------ the same path everywhere --------------------------

def test_plan_backend_says_why(monkeypatch):
    from test_am1_landing import _hosted
    server = _hosted(monkeypatch, {"tables": _landed(ORDINARY)}, "Lakehouse")
    for detail in ("summary", "full"):
        out = json.loads(server.plan_backend("ws", "dataverse_lh", "dbo", detail=detail))
        assert LINE in out["summary"]
        assert out["landing"]["applied"] is True
    assert out["pack"]["lit_by"]["rule"] == "Link to Fabric landing"


def test_the_workload_review_says_applied():
    from fabric_backend import workload_api
    p = plan(_schema(_landed(ORDINARY)))

    class Exec:
        source_item = {"type": "Lakehouse"}
    out = workload_api._with_source({}, p, Exec())
    assert out["landing"]["applied"] is True and out["landing"]["pack"]["engine"] == "dynamics365"
