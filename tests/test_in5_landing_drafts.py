"""IN5 (13 December 2026): the landing drafts, adapter 1 (SAP Datasphere checklist and commands) and adapter 2 (table list).

Written 13 December 2026 by round IN5. Synthetic data only: the source plan of the order-to-cash list on
examples/sap_demo36 (tests/test_in2_source_plan.py loads it), and the open mirroring landing zone files TB2's loader
writes from the synthetic SAP demo (fabric_backend/sap_landing.py). The golden tests/golden/in5_landing_drafts.json is
the drafts for that plan, byte for byte; regenerate it deliberately with KRUSGRAPH_UPDATE_GOLDEN=1.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from fabric_backend import sap_demo, sap_landing, sap_mirror, seed, source_landing as sl, source_plan
from fabric_backend.infer import plan
from fabric_backend.schema import Schema
from tests.test_in2_source_plan import O2C, _tool, on_sample

GOLDEN = Path(__file__).parent / "golden"
UPDATE = os.environ.get("KRUSGRAPH_UPDATE_GOLDEN") == "1"


@pytest.fixture(scope="module")
def sample_plan():
    s, p, _ = on_sample()
    return source_plan.build(O2C, s, p)


@pytest.fixture(scope="module")
def unread():
    return source_plan.build(O2C)


def _by(items: list[dict]) -> dict:
    return {x["object"]: x for x in items}


def _text(d: dict) -> str:
    return json.dumps(d, sort_keys=True)


def test_the_drafts_are_deterministic_and_match_the_golden(sample_plan):
    s, p, _ = on_sample()
    text = source_plan.dumps(sl.drafts(sample_plan))
    assert source_plan.dumps(sl.drafts(source_plan.build(O2C, s, p))) == text
    path = GOLDEN / "in5_landing_drafts.json"
    if UPDATE:
        path.write_text(text, encoding="utf-8")
    assert path.exists(), "no golden file: run with KRUSGRAPH_UPDATE_GOLDEN=1 once"
    assert text == path.read_text(encoding="utf-8")


def test_the_drafts_do_not_change_the_source_plan(sample_plan):
    before = source_plan.dumps(sample_plan)
    sl.drafts(sample_plan, only=sl.NOT_LANDED)
    assert source_plan.dumps(sample_plan) == before


# ------------------------------------------------------------------------------ adapter 1: SAP Datasphere, no flow JSON

def test_adapter_1_lists_every_object_with_its_load_type_and_key(unread):
    d = sl.datasphere(unread)
    assert d["applies"] and d["state"] == "draft, not run"
    objs = _by(d["objects"])
    assert list(objs) == [o["id"] for o in unread["objects"]]
    assert objs["VBRK"]["load_type"] == "Initial and Delta" and objs["VBRK"]["key"] == ["MANDT", "VBELN"]
    assert objs["VBRK"]["source_object"] == {"table": "VBRK", "cds_views": ["I_BillingDocument"]}
    assert objs["VBRK"]["columns_needed"][:2] == ["MANDT", "VBELN"] and {"BELNR", "GJAHR"} <= set(objs["VBRK"]["columns_needed"])
    assert objs["VBFA"]["load_type"] == "Initial Only" and "key_note" in objs["VBFA"]     # no change date; ECC key
    assert objs["TVAK"]["load_type"] == "Initial Only" and "initially only" in objs["TVAK"]["key_note"]
    assert {o["load_type"] for o in d["objects"]} <= {"Initial and Delta", "Initial Only"}   # never Delta Only
    t = d["target"]
    assert (t["file_type"], t["delta_grouping"], t["connection"]) == ("Parquet", "None", "<adls_gen2_connection>")


def test_adapter_1_has_only_the_documented_commands_and_no_definition_file(unread):
    d = sl.datasphere(unread)
    cmds = [c["command"] for c in d["commands"]]
    assert cmds[0] == "npm install -g @sap/datasphere-cli" and cmds[1] == "datasphere login"
    documented = ("datasphere objects replication-flows read ", "datasphere objects replication-flows create ",
                  "datasphere tasks replication-flows run ", "datasphere tasks replication-flows status ")
    assert [c for c in cmds[2:] if not c.startswith(documented)] == []
    create = next(c for c in cmds if " create " in c)
    assert all(f in create for f in ("--space <space>", "--technical-name <flow_technical_name>",
                                     "--file-path <definition_file>", "--no-deploy"))
    assert not any("schedule" in c or "dry" in c for c in cmds)
    said = {x["what"] for x in d["not_documented"]}
    assert {"the replication flow definition file", "a dry run", "creating a schedule from the command line"} <= said
    assert not any(k in d for k in ("definition", "flow_json", "file"))
    for c in cmds:                                                       # every placeholder is explained
        for ph in [w for w in c.replace("=", " ").split() if w.startswith("<")]:
            assert ph.split(">")[0] + ">" in d["placeholders"] or ph.startswith("<existing_flow>"), ph


def test_no_draft_has_a_field_for_a_secret(unread):
    text = _text(sl.drafts(unread)).lower()
    for word in ("password", "client_secret", "secret\":", "token\":", "accountkey", "sas"):
        assert word not in text, word
    assert "never sees a credential" in text


# ------------------------------------------------------------------------------ adapter 2: the table list

def test_adapter_2_marks_keys_delta_rule_and_personal_columns(unread):
    d = sl.table_list(unread)
    assert d["format"] == "krusgraph.table_list/1" and d["terms"] == sl.TERMS
    t = _by(d["tables"])
    assert t["VBRK"]["keyColumns"] == ["MANDT", "VBELN"] and t["VBRK"]["delta_columns"] == ["ERDAT", "AEDAT"]
    assert t["VBRK"]["rule_columns"] == ["BUKRS", "BELNR", "GJAHR", "VKORG"]
    kna1 = t["KNA1"]
    assert {"NAME1": "P1", "TELF1": "P3"}.items() <= kna1["personal_columns"].items()
    assert not set(kna1["personal_columns"]) & set(kna1["columns"])        # personal data is marked, never needed
    assert kna1["columns"] == ["MANDT", "KUNNR", "LAND1", "ERDAT"]
    assert "keyColumns" not in t["TVAK"] and "full_load_only" in t["TVAK"]   # no key is guessed
    assert "keyColumns" not in t["DD03L"] and "only the rows of this plan's tables" in t["DD03L"]["filter"]


def test_the_rules_objects_are_optional_in_both_adapters():
    sp = source_plan.build("- Revenue per customer and month\n- Order value per material")
    for d in (sl.datasphere(sp)["objects"], sl.table_list(sp)["tables"]):
        objs = _by(d)
        for name in ("VBFA", "BKPF", "TVAK", "TVAP"):
            assert objs[name]["role"] == "rules" and objs[name]["optional"] is True, name
        assert objs["BKPF"]["why"] == "read by the SAP rule(s) SR3 F3"
        assert objs["VBRK"]["optional"] is False and objs["VBRK"]["why"].startswith("needed by R1")


def test_the_table_list_keys_are_what_tb2s_loader_writes_and_the_mirror_reads(unread, tmp_path):
    """The table list's keyColumns are the _metadata.json TB2's loader writes for the same tables, and sap_mirror.read
    takes them as declared keys. The demo's tables lack some delta and rule columns: named here, so a gap is seen."""
    demo = sap_demo.tables()
    tables = [t for t in sl.table_list(unread)["tables"] if t["object"] in demo]
    assert [t["object"] for t in tables] == ["VBRK", "VBAK", "VBAP", "KNA1", "VBFA", "TVKO"]
    files = dict(sap_landing.landing_files(changes=False))
    meta = {t["object"]: json.loads(files[f"{t['object']}/_metadata.json"]) for t in tables}
    for t in tables:
        assert meta[t["object"]]["keyColumns"] == t["keyColumns"], t["object"]
    declared = sap_mirror.read(meta)
    assert {n: declared[n]["keys"] for n in declared} == {t["object"]: t["keyColumns"] for t in tables}
    lacking = {t["object"]: [c for c in t["columns"] if c not in demo[t["object"]][0]] for t in tables}
    assert {k: v for k, v in lacking.items() if v} == {"VBRK": ["BELNR", "GJAHR", "ERDAT", "AEDAT"],
                                                        "VBAP": ["PSTYV", "AEDAT"], "KNA1": ["ERDAT"]}
    for t in tables:                                                     # what a requirement reads has all landed
        assert not set(lacking[t["object"]]) - set(t["delta_columns"]) - set(t["rule_columns"]), t["object"]


def test_after_tb2s_landing_only_what_has_not_landed_is_left_to_land(unread):
    info = []
    for name, (cols, _, _) in sap_demo.tables().items():
        info += [("dbo", name, c, "nvarchar", i) for i, c in enumerate(cols, 1)]
    s = Schema.from_information_schema(info, schema="dbo")
    sp = source_plan.build(O2C, s, plan(s))
    d = sl.drafts(sp, only=sl.NOT_LANDED)
    left = d["table_list"]["left_out"]["objects"]
    assert set(left) == {"VBAK", "KNA1", "VBFA", "TVKO"}
    t = _by(d["table_list"]["tables"])
    # landed with what the requirements read, but without the columns an SAP rule reads: listed again, with the gap
    assert t["VBRK"]["status"] == "landed" and t["VBRK"]["missing_rule_columns"] == {"SR3 F3": ["BELNR", "GJAHR"]}
    assert t["VBAP"]["missing_rule_columns"] == {"SR4 C2": ["PSTYV"], "SR4 C3": ["PSTYV"]}
    assert "BKPF" in t and t["BKPF"]["status"] == "missing"
    assert [o["object"] for o in d["datasphere_replication_flow"]["objects"]] == list(t)


def test_a_plan_that_is_not_sap_gets_no_landing_draft():
    sp = source_plan.build("- Number of orders per customer", None, plan(seed.schema("shop")))
    d = sl.drafts(sp)
    assert d["applies"] is False and "SAP source plans" in d["why"]
    assert sl.drafts(source_plan.build("- Show our best customers"))["applies"] is False


# ------------------------------------------------------------------------------ the tool option, no new tool

def test_requirements_draft_adds_the_drafts_without_a_new_parameter():
    b = _tool(requirements=O2C, source_plan=True)
    assert "truncated" not in b
    ld = b["landing_drafts"]
    assert ld["applies"] and ld["summary"].startswith("16 object(s) to land of 16")
    assert ld["datasphere_replication_flow"]["commands"] and ld["table_list"]["tables"]
    a = _tool(requirements=O2C, sample=True, source_plan=True)
    assert "truncated" not in a
    done = {o["id"] for o in a["source_plan"]["objects"] if o["status"] == "landed" and not o.get("missing_rule_columns")}
    named = a["landing_drafts"].get("objects") or [t["object"] for t in a["landing_drafts"]["table_list"]["tables"]]
    assert named and not set(named) & done and "BKPF" in named
    assert "landing_drafts" not in _tool(requirements="- Revenue per customer", sample=True)
