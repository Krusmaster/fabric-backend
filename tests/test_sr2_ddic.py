"""Round SR2: the SAP Data Dictionary as declared candidates (fabric_backend/ddic.py), rules D1, D2, D3, D6 and D7, on the
synthetic demo's business-rules extension (sap_demo36.rules_tables). Every planted gap is found with the count the
rows give; a schema without the dictionary tables gets the plan it got before."""
from __future__ import annotations

from pathlib import Path

import pytest

from fabric_backend import ddic, evidence, sap_demo36, sap_pack
from fabric_backend.infer import plan

RULES_SAMPLE = Path(__file__).resolve().parents[1] / "examples" / "sap_demo36" / "rules"


@pytest.fixture(scope="module")
def demo():
    s, ex = sap_demo36.rules_sqlite()
    return s, ex, plan(s, declared=ex), sap_demo36.rules_planted()


def _shape(p):
    return (sorted((t, tuple(c), r) for t, (c, r) in p.keys.items()),
            sorted((r.source, tuple(r.source_cols), r.target, tuple(r.target_cols), r.rule) for r in p.relationships),
            sorted((r.source, tuple(r.source_cols), r.target, r.kind) for r in p.extended))


def test_a_schema_without_the_dictionary_gets_the_plan_it_got_before():
    s, ex = sap_demo36.sqlite()
    before, after = plan(s), plan(s, declared=ex)
    assert after.ddic is None and not ddic.present(s)
    assert _shape(before) == _shape(after)


def test_plain_names_do_not_fire():
    from fabric_backend.schema import Schema
    s = Schema.from_information_schema([("dbo", "orders", "order_id", "int", 1), ("dbo", "dd03l_backup", "TABNAME", "nvarchar", 1),
                                        ("dbo", "customers", "customer_id", "int", 1)], schema="dbo")
    assert not ddic.present(s)
    p = plan(s, declared=lambda sql: [])
    assert p.ddic is None


def test_the_dictionary_tables_leave_the_plan_and_the_z_table_gets_its_key_from_d1(demo):
    s, ex, p, planted = demo
    assert not any(ddic._name(t.name).startswith("DD0") for t in p.schema)
    assert len(p.schema) == len(s) - sum(1 for t in s if ddic._name(t.name).startswith("DD0"))   # SR4 adds DD04T, DD07T
    assert p.keys["sap_zorder_ext"] == (planted["z_key"], ddic.RULE)
    assert "sap_zorder_ext" in p.ddic["compared_with_pack"]["keys"]["dictionary_only"]
    without = plan(s)                                        # no rows to read the dictionary from: as before
    assert without.ddic is None and without.keys.get("sap_zorder_ext", ([], ""))[1] != ddic.RULE


def test_plan_from_reads_the_dictionary_over_the_same_connection(demo, monkeypatch):
    from fabric_backend import plan_from
    from fabric_backend.schema import Schema
    s, ex, p, _ = demo
    monkeypatch.setattr(Schema, "from_sql", classmethod(lambda cls, execute, schema="dbo", with_keys=True: s))
    q = plan_from(execute=ex, schema="sap")
    assert q.ddic is not None and q.keys["sap_zorder_ext"] == p.keys["sap_zorder_ext"]


def test_inactive_and_include_rows_are_ignored(demo):
    _, _, p, _ = demo
    ignored = {(x["table"], x["why"].split(" ")[0]): x["rows"] for x in p.ddic["ignored"]}
    assert ignored[("sap_dd03l", "not")] == 1 and ignored[("sap_dd02l", "not")] == 1
    assert ignored[("sap_dd03l", "include")] == 1
    assert "ZZPRIO" not in p.keys["sap_zorder_ext"][0]           # the inactive row marked it as a key field


def test_fields_the_dictionary_and_the_landing_disagree_on(demo):
    _, _, p, planted = demo
    table, col = planted["not_in_dictionary"]
    assert {"table": "sap_vbak", "columns": [col]}.items() <= p.ddic["not_in_dictionary"][0].items()
    assert [x["field"] for x in p.ddic["not_landed"]] == [planted["not_landed"][1]]


def test_d2_links_and_what_is_not_applied(demo):
    _, _, p, planted = demo
    links = {(r["source"], r["target"]) for r in p.ddic["links"]}
    assert ("sap_zorder_ext", "sap_vbak") in links and ("sap_vbap", "sap_vbak") in links
    z = next(r for r in p.relationships if r.source == "sap_zorder_ext" and r.target == "sap_vbak")
    assert z.rule == ddic.RULE and z.source_cols == ["MANDT", "VBELN"] and ddic.PROVENANCE in z.note
    both = next(r for r in p.relationships if r.source == "sap_vbap" and r.target == "sap_mara")
    assert both.rule == sap_pack.RULE and "also declared by the SAP Data Dictionary" in both.note
    whole = [x for x in p.ddic["not_applied"] if "not the whole key" in x["why"]]
    assert [x["link"] for x in whole] == ["VBRP.MATNR -> MAKT"]
    assert not any(r.target == "sap_zorder_ext" and r.rule in ddic.NAME_RULES for r in p.relationships)
    assert p.ddic["not_by_name"]                                   # VBAP -> ZORDER_EXT by R3 is left out, and said


def test_d6_check_tables_that_have_not_landed_with_their_rows(demo):
    _, ex, p, planted = demo
    gaps = p.ddic["missing_check_tables"]
    assert sorted(g["check_table"] for g in gaps) == planted["missing_check_tables"]
    t = sap_demo36.rules_tables()
    assert next(g for g in gaps if g["check_table"] == "T005")["rows_with_value"] == len(t["KNA1"][2])   # SR4: TVAK, TVAP landed


def test_d3_counts_the_cardinality_and_the_count_decides(demo):
    _, _, p, planted = demo
    card = {(r["source"], r["target"]): r["cardinality"] for r in p.ddic["links"]}
    kunnr = card[("sap_vbak", "sap_kna1")]
    assert kunnr["holds"] is False and kunnr["counted"]["check_rows_without"] == planted["customers_without_orders"]
    assert card[("sap_vbap", "sap_vbak")]["holds"] is True
    assert card[("sap_zorder_ext", "sap_vbak")]["holds"] is True and card[("sap_zorder_ext", "sap_vbak")]["counted"]["most_per_check_row"] == 1


def test_the_second_client_is_never_paired_with_the_first(demo):
    _, ex, p, planted = demo
    rel = next(r for r in p.relationships if r.source == "sap_vbap" and r.target == "sap_vbak")
    assert rel.source_cols == ["MANDT", "VBELN"]

    def orphans(r):                                              # the counting query validate_plan runs for the link
        sql = evidence.relationship_sql("sap", r.source, r.source_cols, r.target, r.target_cols,
                                        blank_is_none=r.rule in sap_pack.BLANK_RULES)
        return ex(sql)[0]["orphans"]
    assert orphans(rel) == planted["orphans_vbap_vbak"]["rows"] == 2
    assert planted["orphans_vbap_vbak"]["rows_without_client"] == 1   # a join without MANDT would have paired the other
    z = next(r for r in p.relationships if r.source == "sap_zorder_ext")
    assert z.rule == ddic.RULE and orphans(z) == 0
    row = ex(evidence.key_sql("sap", "sap_zorder_ext", p.keys["sap_zorder_ext"][0]))[0]
    assert row["nulls"] == 0 and row["distinct_keys"] == row["n"] == 60


def test_a_caller_key_wins_and_a_different_dictionary_key_goes_first():
    s, ex = sap_demo36.rules_sqlite()
    p = plan(s, keys={"sap_vbak": ["VBELN"]}, declared=ex)
    assert p.keys["sap_vbak"] == (["VBELN"], "K1") and p.keys["sap_zorder_ext"][1] == ddic.RULE
    assert any(x["link"] == "sap_zorder_ext.MANDT+VBELN -> sap_vbak" for x in p.ddic["not_applied"])
    t = sap_demo36.rules_tables()
    cols, kinds, rows = t["DD03L"]
    t["DD03L"] = (cols, kinds, [r[:4] + ("",) + r[5:] if (r[0], r[1]) == ("VBEP", "ETENR") else r for r in rows])
    s2, ex2 = sap_demo36.rules_sqlite(data=t)
    p2 = plan(s2, declared=ex2)
    assert p2.keys["sap_vbep"] == (["MANDT", "VBELN", "POSNR"], ddic.RULE)
    diff = p2.ddic["compared_with_pack"]["keys"]["different"]
    assert diff == [{"table": "sap_vbep", "dictionary": ["MANDT", "VBELN", "POSNR"], "pack": ["MANDT", "VBELN", "POSNR", "ETENR"]}]


def test_missing_dictionary_data_says_not_read():
    t = sap_demo36.rules_tables()
    for name in ("DD08L", "DD05S"):
        t.pop(name)
    s, ex = sap_demo36.rules_sqlite(data=t)
    p = plan(s, declared=ex)
    assert p.ddic["links"] == [] and p.keys["sap_zorder_ext"][1] == ddic.RULE
    assert any(x["table"] == "DD08L" and "no declared links" in x["why"] for x in p.ddic["not_read"])
    t = sap_demo36.rules_tables()
    cols, kinds, rows = t["DD03L"]
    i = cols.index("KEYFLAG")
    t["DD03L"] = (cols[:i] + cols[i + 1:], kinds[:i] + kinds[i + 1:], [r[:i] + r[i + 1:] for r in rows])
    s, ex = sap_demo36.rules_sqlite(data=t)
    p = plan(s, declared=ex)
    assert p.ddic["keys"] == {} and "KEYFLAG" in p.ddic["not_read"][0]["why"] and "not checked" in p.ddic["not_read"][0]["why"]


def test_a_client_column_that_has_not_landed_is_said():
    t = sap_demo36.rules_tables()
    cols, kinds, rows = t[sap_demo36.Z_TABLE]
    t[sap_demo36.Z_TABLE] = (cols[1:], kinds[1:], [r[1:] for r in rows])
    s, ex = sap_demo36.rules_sqlite(data=t)
    p = plan(s, declared=ex)
    assert p.keys["sap_zorder_ext"] == (["VBELN"], ddic.RULE)
    assert [x["table"] for x in p.ddic["client_dropped"]] == ["sap_zorder_ext"]


def test_sap_pack_draft_shows_the_comparison(demo):
    _, _, p, _ = demo
    out = sap_pack.draft(p)
    assert out["ddic"]["compared_with_pack"]["keys"]["dictionary_only"] == ["sap_tvak", "sap_tvakt", "sap_tvap", "sap_tvapt",
                                                                            "sap_zorder_ext"]   # SR4: customizing the pack lacks
    assert "DD08L.CARD" in out["ddic"]["name_levels"]["matches SAP's standard data dictionary; not checked in a system"]
    assert "SAP Data Dictionary" in p.summary()


def test_the_rules_sample_in_the_repository_is_what_the_generator_writes(tmp_path):
    sap_demo36.rules_sample(tmp_path)
    for f in sorted(tmp_path.glob("*.csv")):
        assert (RULES_SAMPLE / f.name).read_text(encoding="utf-8") == f.read_text(encoding="utf-8"), f.name
    assert sap_demo36.tables()["VBAP"][0] == [c for c in sap_demo36.rules_tables()["VBAP"][0] if c != "PSTYV"]
