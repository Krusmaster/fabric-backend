"""Round LC1 (20 December 2026): the caretaker in /app looks after the pipeline's code (fabric_backend/care_code.py,
docs/PIPELINE-CARE.md). Test doubles only: AP3's (tests/ap3_support.py on AP2's and AP1's: the synthetic SAP demo, an
in-memory Fabric with job lists and notebook definitions, the health table); no Fabric, no tenant, invented names.

Checked:
- each rule CC1 to CC9 on the signals the caretaker's readers give (a failed step with Fabric's own text, the source
  against the plan, the plan's keys), with Fabric's text quoted and a row value in it masked;
- the new run_results catalog entries the rules read (column_not_found, cast_failed, drift_stopped);
- the proposals: a run that failed on the code puts "Update the build in place" first and the run after it; a capacity
  limit keeps the run first and says the code needs no change;
- the update's dry run shows each notebook's change against the notebook in Fabric now, writes nothing, and Create
  writes only after the confirm;
- a fix is never said to have held before a run since the update succeeded.
"""
from __future__ import annotations

import copy

import pytest

from fabric_backend import care_code as CC
from fabric_backend import run_results

PLAN = {"sap_vbak": {"columns": {"MANDT": "varchar", "VBELN": "varchar", "ERDAT": "date", "NETWR": "decimal(15,2)"},
                     "key": ["MANDT", "VBELN"]},
        "sap_vbap": {"columns": {"MANDT": "varchar", "VBELN": "varchar", "POSNR": "int"}, "key": ["MANDT", "VBELN", "POSNR"]}}
NOTHING = {"tables_added": [], "tables_removed": [], "columns_added": [], "columns_removed": [], "types_changed": []}


def step(message: str, step_name: str = "silver", notebook: str = "demo_lh_silver") -> dict:
    """One failed step as care_code.failed_steps gives it, classified as run_results does."""
    return {"step": step_name, "notebook": notebook, "message": message, "error_code": "UserError",
            "category": run_results.classify(message).get("category", "unknown")}


def changes(**kw) -> dict:
    return {**copy.deepcopy(NOTHING), **kw}


# ------------------------------------------------------------------ the rules, one by one ------------------------------

def test_cc1_a_column_gone_from_the_source_quotes_fabric_and_is_red_when_the_run_failed_on_it():
    msg = ("[UNRESOLVED_COLUMN.WITH_SUGGESTION] A column, variable, or function parameter with name `ERDAT` cannot be "
           "resolved. Did you mean one of the following? [`MANDT`, `VBELN`].")
    got = CC.diagnose([step(msg)], changes(columns_removed=[{"table": "sap_vbak", "column": "ERDAT", "type": "date"}]), PLAN)
    assert len(got) == 1
    i = got[0]
    assert (i["rule"], i["class"], i["severity"], i["fix"]) == ("CC1", "schema_drift.dropped_column", "red", "update")
    assert i["what"] == "sap_vbak.ERDAT is gone from the source; the pipeline's notebooks were built from a plan that has it."
    assert i["fabric_says"].startswith("[UNRESOLVED_COLUMN.WITH_SUGGESTION]") and i["from_run"] is True
    quiet = CC.diagnose([], changes(columns_removed=[{"table": "sap_vbak", "column": "ERDAT", "type": "date"}]), PLAN)[0]
    assert quiet["severity"] == "amber" and "fabric_says" not in quiet and quiet["from_run"] is False
    key = CC.diagnose([], changes(columns_removed=[{"table": "sap_vbak", "column": "VBELN", "type": "varchar"}]), PLAN)[0]
    assert key["severity"] == "red" and key["what"].endswith("as part of the table's key.")


def test_cc2_one_column_gone_and_one_new_of_the_same_type_is_said_as_a_likely_rename():
    got = CC.diagnose([], changes(columns_removed=[{"table": "sap_vbak", "column": "ERDAT", "type": "date"}],
                                  columns_added=[{"table": "sap_vbak", "column": "CREATED_ON", "type": "date"}]), PLAN)
    assert [i["rule"] for i in got] == ["CC2"]
    assert got[0]["renamed"] == {"from": "ERDAT", "to": "CREATED_ON"}
    assert "looks like a rename; Krusgraph does not know that it is one" in got[0]["what"]
    assert "not renamed by the update; a person changes it" in got[0]["person"]
    # another type, or two new columns: no rename, each said by its own rule
    other = CC.diagnose([], changes(columns_removed=[{"table": "sap_vbak", "column": "ERDAT", "type": "date"}],
                                    columns_added=[{"table": "sap_vbak", "column": "CREATED_ON", "type": "varchar"}]), PLAN)
    assert sorted(i["rule"] for i in other) == ["CC1", "CC3"]


def test_cc3_a_new_column_is_noted_and_fixed_by_the_update():
    got = CC.diagnose([], changes(columns_added=[{"table": "sap_vbap", "column": "MATNR", "type": "varchar"}]), PLAN)
    assert [(i["rule"], i["class"], i["severity"], i["fix"]) for i in got] == [("CC3", "schema_drift.added_column", "info", "update")]
    assert got[0]["what"].startswith("sap_vbap.MATNR (varchar) is new in the source.")


def test_cc4_a_type_change_widening_by_the_fixed_table_or_not():
    assert CC.widens("int", "bigint") and CC.widens("integer", "long") and CC.widens("date", "timestamp")
    assert CC.widens("decimal(10,2)", "decimal(15,2)") and CC.widens("int", "varchar")
    assert not CC.widens("bigint", "int") and not CC.widens("varchar", "int") and not CC.widens("decimal(15,2)", "decimal(10,2)")
    wide = CC.diagnose([], changes(types_changed=[{"table": "sap_vbap", "column": "POSNR", "from": "int", "to": "bigint"}]), PLAN)[0]
    assert (wide["rule"], wide["severity"]) == ("CC4", "amber") and "a widening change" in wide["what"] and "person" not in wide
    narrow = CC.diagnose([], changes(types_changed=[{"table": "sap_vbap", "column": "POSNR", "from": "int", "to": "varchar"}]), PLAN)[0]
    assert narrow["severity"] == "amber"                                  # int to text keeps every value
    narrow = CC.diagnose([], changes(types_changed=[{"table": "sap_vbak", "column": "ERDAT", "from": "varchar", "to": "date"}]), PLAN)[0]
    assert narrow["severity"] == "red" and "some values may not fit" in narrow["what"] and narrow["person"]


def test_a_cast_error_is_quoted_with_the_row_value_masked():
    msg = "[CAST_INVALID_INPUT] The value 'ACME-4711' of the type \"STRING\" cannot be cast to \"DATE\" because it is malformed."
    got = CC.diagnose([step(msg)], changes(), PLAN)
    assert [(i["rule"], i["class"]) for i in got] == [("CC4", "schema_drift.retyped_column")]
    assert "ACME-4711" not in got[0]["fabric_says"] and "The value '…' of the type" in got[0]["fabric_says"]
    assert CC.masked('Conversion failed when converting the varchar value "x1" to data type int.') == \
        'Conversion failed when converting the varchar value "…" to data type int.'


def test_cc5_a_table_gone_takes_fabrics_text_that_names_it():
    msg = "[TABLE_OR_VIEW_NOT_FOUND] The table or view `demo_lh`.`dbo`.`sap_vbap` cannot be found."
    got = CC.diagnose([step(msg)], changes(tables_removed=["sap_vbap"]), PLAN)
    assert [i["rule"] for i in got] == ["CC5"]
    assert got[0]["what"].startswith("The table sap_vbap is gone from the source.") and got[0]["fabric_says"] == msg


def test_cc6_a_table_not_found_that_the_source_still_has_points_at_where_the_notebook_looks():
    msg = "AnalysisException: Table or view not found: dbo.sap_vbak"
    i = CC.diagnose([step(msg)], changes(), PLAN)[0]
    assert (i["rule"], i["class"], i["sub_class"]) == ("CC6", "failed_run", "table_not_found")
    assert "The source still has this table, so the cause is where the notebook looks" in i["what"]
    other = CC.diagnose([step("[TABLE_OR_VIEW_NOT_FOUND] The table or view `silver`.`sap_vbak_x` cannot be found.", "gold")],
                        changes(), PLAN)[0]
    assert "a step writes (silver or gold)" in other["what"] and "in the step gold" in other["what"]
    blind = CC.diagnose([step(msg)], None, PLAN)[0]
    assert "Whether the source still has it was not read." in blind["what"]


def test_cc6_a_column_not_found_while_the_source_has_the_plans_columns():
    i = CC.diagnose([step("Invalid column name 'REGION'.")], changes(), PLAN)[0]
    assert (i["rule"], i["sub_class"]) == ("CC6", "column_not_found") and "(region)" in i["what"]


def test_cc7_cc8_and_cc9_from_fabrics_text():
    imp = CC.diagnose([step("ModuleNotFoundError: No module named 'great_expectations'")], changes(), PLAN)[0]
    assert (imp["rule"], imp["fix"]) == ("CC7", "update") and "great_expectations" in imp["fabric_says"]
    drift = CC.diagnose([step("DriftBreaks: The source no longer matches the plan this pipeline was built from, so the run "
                              "stops before anything is written.")], changes(), PLAN)[0]
    assert (drift["rule"], drift["sub_class"]) == ("CC8", "drift_stopped")
    cap = CC.diagnose([step("Capacity level limit exceeded for the workspace")], changes(), PLAN)[0]
    assert (cap["rule"], cap["class"], cap["fix"]) == ("CC9", "capacity_limit", "wait")
    assert cap["fix_words"].startswith("No change to the code mends this.")
    assert not CC.needs_update([cap]) and CC.run_broke_on_code([imp]) and not CC.run_broke_on_code([cap])
    assert CC.diagnose([step("ZeroDivisionError: division by zero")], changes(), PLAN) == []    # not a code class here


def test_the_issues_come_worst_first_and_the_card_takes_the_worst_state():
    got = CC.diagnose([step("Capacity level limit exceeded")],
                      changes(columns_added=[{"table": "sap_vbap", "column": "MATNR", "type": "varchar"}],
                              tables_removed=["sap_vbap"]), PLAN)
    assert [i["severity"] for i in got] == ["red", "amber", "info"]
    card = CC.block(got)
    assert card["state"] == "bad" and card["title"] == "Pipeline code" and card["title_note"] == "Checked by rules, not by AI"
    assert card["after"] == CC.AFTER and CC.block([]) is None
    assert CC.block([got[1]])["after"] == ""                              # only a capacity limit: nothing to update


def test_the_new_catalog_entries_are_found_before_the_generic_ones():
    assert run_results.classify("[UNRESOLVED_COLUMN.WITH_SUGGESTION] A column with name `x` cannot be resolved.")["category"] == "column_not_found"
    assert run_results.classify("DriftBreaks: ... orders.customer_id is gone; table orders not found")["category"] == "drift_stopped"
    assert run_results.classify("[TABLE_OR_VIEW_NOT_FOUND] The table or view `a`.`b` cannot be found.")["category"] == "table_not_found"


# ------------------------------------------------------------------ the dry run's change, and held ------------------------

FABRIC_NB = "# Fabric notebook source\n\n# METADATA ********************\n# META {}\n\n# CELL ********************\n\nimport great_expectations\nx = 1\ny = 2\n"
NEW_NB = "# CELL ********************\nx = 1\ny = 2\n"


def test_a_notebooks_change_is_its_code_against_fabric_now_markers_left_out():
    ch = CC.notebook_change("demo_lh_silver", NEW_NB, FABRIC_NB)
    assert ch["state"] == "changes" and (ch["added"], ch["removed"]) == (0, 1)
    assert "-import great_expectations" in ch["diff"] and "# META" not in ch["diff"]
    assert ch["words"] == "demo_lh_silver: 0 lines added, 1 removed, against the code in Fabric now."
    same = CC.notebook_change("demo_lh_silver", NEW_NB, FABRIC_NB.replace("import great_expectations\n", ""))
    assert same["state"] == "same" and "changes no line" in same["words"]
    assert CC.notebook_change("demo_lh_gold", NEW_NB, None)["state"] == "new"
    long_nb = "# CELL ********************\n" + "\n".join(f"v{i} = {i}" for i in range(300))
    cut = CC.notebook_change("demo_lh_gold", long_nb, NEW_NB)
    assert cut["cut"].startswith(f"the first {CC.MAX_DIFF_LINES} of") and cut["diff"].count("\n") == CC.MAX_DIFF_LINES - 1


def test_changes_reads_only_the_notebooks_an_update_rewrites_and_says_one_not_read():
    outs = [{"output": "pipeline", "decision": {"action": "update"},
             "answer": {"notebooks": [{"name": "demo_lh_silver", "content": NEW_NB}, {"name": "demo_lh_gold", "content": NEW_NB}]}},
            {"output": "silver_notebook", "decision": {"action": "skip"}, "answer": {"notebook": {"name": "demo_lh_silver", "content": NEW_NB}}},
            {"output": "semantic_model", "decision": {"action": "update"}, "answer": {}}]
    asked = []

    def read_now(name):
        asked.append(name)
        if name == "demo_lh_gold":
            raise RuntimeError("HTTP 403 Forbidden")
        return FABRIC_NB
    got = CC.changes(outs, read_now)
    assert list(got) == ["pipeline"] and asked == ["demo_lh_silver", "demo_lh_gold"]
    assert got["pipeline"][0]["state"] == "changes"
    assert got["pipeline"][1]["state"] == "not_read" and got["pipeline"][1]["words"].startswith("demo_lh_gold: not read")


def test_a_notebook_the_answer_left_out_is_taken_from_the_dry_runs_texts_or_said_not_shown():
    outs = [{"output": "pipeline", "decision": {"action": "update"},
             "answer": {"notebooks": [{"name": "demo_lh_silver", "omitted": "too long"}, {"name": "demo_lh_gold", "omitted": "too long"}]}}]
    got = CC.changes(outs, lambda name: FABRIC_NB, {"demo_lh_silver": NEW_NB})["pipeline"]
    assert got[0]["state"] == "changes"
    assert got[1] == {"name": "demo_lh_gold", "state": "not_shown",
                      "words": "demo_lh_gold: the dry run did not keep its text, so its change is not shown."}


def test_a_fix_is_said_to_have_held_only_after_a_run_since_the_update_succeeded():
    rec = {"at": "2026-12-20T10:00:00", "rules": ["CC7"]}
    assert CC.held(None, {"status": "Completed", "startTimeUtc": "2026-12-20T11:00:00"}) == []
    before = CC.held(rec, {"status": "Completed", "startTimeUtc": "2026-12-20T09:00:00"})
    assert before[0] == "An update in place for CC7 was confirmed here at 2026-12-20 10:00 UTC." and "not known yet" in before[1]
    ok = CC.held(rec, {"status": "Completed", "startTimeUtc": "2026-12-20T11:00:00Z"})
    assert "succeeded (from the last pipeline run): the fix held in that run." in ok[1]
    bad = CC.held(rec, {"status": "Failed", "startTimeUtc": "2026-12-20T11:00:00"})
    assert "failed again" in bad[1] and "did not hold" in bad[1]
    going = CC.held(rec, {"status": "InProgress", "startTimeUtc": "2026-12-20T11:00:00"})
    assert "not finished yet" in going[1]


# ------------------------------------------------------------------ the proposals --------------------------------------

PIPE = {"id": "p", "name": "demo_lh_pipeline", "workspace": "w"}


def test_a_run_that_failed_on_the_code_puts_the_update_first_and_the_run_after_it():
    from fabric_backend import guided_care
    code = CC.diagnose([step("ModuleNotFoundError: No module named 'great_expectations'")], changes(), PLAN)
    sig = {"pipeline": PIPE, "pipeline_state": "failed", "code": code, "code_update": ["pipeline"],
           "code_update_names": ["demo_lh_pipeline"]}
    acts = guided_care.propose(sig, (True, ""))
    assert [a["act"] for a in acts] == ["update_build", "run_pipeline"]
    assert acts[0]["why"].startswith("The latest run failed on the pipeline's code (from the last pipeline run; rule CC7): ")
    assert "each notebook's change against Fabric now" in acts[0]["why"] and acts[0]["rules"] == ["CC7"]
    assert acts[0]["items"] == ["demo_lh_pipeline"]
    assert acts[1]["why"] == "The latest run failed (from the last pipeline run). Run it after the update: the same code fails the same way."


def test_a_capacity_limit_keeps_the_run_first_and_says_the_code_needs_no_change():
    from fabric_backend import guided_care
    code = CC.diagnose([step("Capacity level limit exceeded for the workspace")], changes(), PLAN)
    acts = guided_care.propose({"pipeline": PIPE, "pipeline_state": "failed", "code": code}, (True, ""))
    assert [a["act"] for a in acts] == ["run_pipeline"]
    assert acts[0]["why"].startswith("The latest run failed (from the last pipeline run). Fabric says the capacity was paused")


# ------------------------------------------------------------------ through /app, with AP3's doubles -------------------

pytest.importorskip("jwt")
import ap3_support as s3  # noqa: E402
from test_ap3_care import BUILD, app, build, built_here, care, healthy, keys, report_of, sid, wait  # noqa: E402,F401
from test_ap3b_care_fixes import notebook_text, set_notebook  # noqa: E402
from fabric_backend import access, guided_build  # noqa: E402

IMPORT = "ModuleNotFoundError: No module named 'great_expectations'"


def broken_import(c, fabric, monkeypatch) -> str:
    """A healthy build whose silver notebook in Fabric someone gave an import its Spark environment lacks; its run failed."""
    built_here(c)
    healthy(c, fabric, monkeypatch)
    text = notebook_text(fabric, "demo_lh_silver")
    set_notebook(fabric, "demo_lh_silver", text.replace("# CELL ********************\n", "# CELL ********************\n"
                                                         "import great_expectations\n", 1))
    pipe = fabric.item("demo_lh_pipeline")
    fabric.jobs[pipe["id"]] = [s3.run("Failed", "2026-11-25T06:00:00", "2026-11-25T06:01:05", "Activity failed")]
    fabric.jobs[fabric.item("demo_lh_silver")["id"]] = [s3.run("Failed", "2026-11-25T06:00:10", "2026-11-25T06:01:00", IMPORT)]
    return pipe["id"]


def test_an_import_error_is_named_quoted_and_proposed_as_an_update_with_the_notebooks_diff(app, monkeypatch):
    c, fabric, _ = app
    monkeypatch.setenv(access.PIPELINE_EXECUTE_ENV, "1")
    pipe = broken_import(c, fabric, monkeypatch)
    r = report_of(c)
    code = r["code"]
    assert code["title"] == "Pipeline code" and code["state"] == "bad" and code["title_note"] == "Checked by rules, not by AI"
    i = code["issues"][0]
    assert (i["rule"], i["class"], i["fix"]) == ("CC7", "failed_run", "update")
    assert i["what"].startswith("The run failed in the step ") and i["fabric_says"] == IMPORT
    assert [a["act"] for a in r["actions"]][:2] == ["update_build", "run_pipeline"]
    a = r["actions"][0]
    # verify_build found the silver notebook different too; the update writes it through the pipeline
    assert a["rules"] == ["CC7"] and a["items"] == ["demo_lh_silver", "demo_lh_pipeline"] and a["build"]["update"] == ["pipeline"]
    writes, made = list(fabric.writes), len(fabric.created())
    v = build(c, {"action": "dry_run", **a["build"]}).json()
    assert v["care"]["title"] == "What this update mends, by rules" and v["care"]["lines"][0].startswith("CC7: The run failed")
    assert v["care"]["after"] == CC.AFTER
    by = {x["kind"]: x for x in v["items"]}
    assert by["pipeline"]["badge"] == "Update in place" and by["silver_notebook"]["badge"] == "With the pipeline"
    ch = {n["name"]: n for n in by["pipeline"]["change"]}
    assert ch["demo_lh_silver"]["state"] == "changes" and ch["demo_lh_silver"]["removed"] >= 1
    assert "-import great_expectations" in ch["demo_lh_silver"]["diff"]
    assert ch["demo_lh_gold"]["state"] == "same"
    assert fabric.writes == writes and len(fabric.created()) == made and fabric.started_runs == []   # the dry run writes nothing
    # before the confirm: the next report says nothing held; after it, not before a run since then succeeded
    got = build(c, {"action": "confirm", "token": v["token"], "names": [x["name"] for x in v["creates"]]}).json()
    assert [x["kind"] for x in got["items"]] == ["pipeline"]
    for it in got["items"]:
        op = build(c, {"action": "create", "run": got["run"], "kind": it["kind"]}).json()
        assert wait(c, build, op["operation_id"])["item"]["action"] == "update"
    assert "import great_expectations" not in notebook_text(fabric, "demo_lh_silver")       # written, after the confirm
    assert len(fabric.created()) == made and not any(m == "DELETE" for m, _ in fabric.calls)
    again = report_of(c)["code"]
    assert again["held"][0].startswith("An update in place for CC7 was confirmed here at ")
    assert "not known yet" in again["held"][1]
    fabric.jobs[pipe] = [s3.run("Completed", "2099-01-01T06:00:00", "2099-01-01T06:04:00"), *fabric.jobs[pipe]]
    held = report_of(c)
    assert "the fix held in that run" in held["code"]["held"][1]
    assert "code" not in held or not held["code"]["issues"]                   # the latest run succeeded: no run issue


def test_a_column_the_source_lost_with_fabrics_text_proposes_the_update_first(app, monkeypatch):
    c, fabric, _ = app
    built_here(c)
    healthy(c, fabric, monkeypatch)
    rv = guided_build.BUILDS.get(sid(c))["run"]["rv"]
    old = copy.deepcopy(rv)
    old["snapshot"]["tables"]["sap_vbak"]["columns"]["LEGACY_FLAG"] = "varchar"
    guided_build.BUILDS.get(sid(c))["run"]["rv"] = old
    msg = ("[UNRESOLVED_COLUMN.WITH_SUGGESTION] A column, variable, or function parameter with name `LEGACY_FLAG` cannot be "
           "resolved. Did you mean one of the following? [`VBELN`].")
    fabric.jobs[fabric.item("demo_lh_pipeline")["id"]] = [s3.run("Failed", "2026-11-25T06:00:00", "2026-11-25T06:01:05", "Activity failed")]
    fabric.jobs[fabric.item("demo_lh_silver")["id"]] = [s3.run("Failed", "2026-11-25T06:00:10", "2026-11-25T06:01:00", msg)]
    r = report_of(c)
    i = r["code"]["issues"][0]
    assert (i["rule"], i["severity"], i["object"]) == ("CC1", "red", "sap_vbak.LEGACY_FLAG") and i["fabric_says"].startswith("[UNRESOLVED")
    assert [a["act"] for a in r["actions"]][:2] == ["update_build", "run_manual"]
    assert r["actions"][0]["build"]["update"] == ["silver_notebook", "gold_views", "pipeline", "semantic_model", "data_agent"]
    v = build(c, {"action": "dry_run", **r["actions"][0]["build"]}).json()
    assert any(n["state"] in ("changes", "same") for n in next(x for x in v["items"] if x["kind"] == "pipeline")["change"])


def test_a_capacity_limit_is_named_without_a_code_fix(app, monkeypatch):
    c, fabric, _ = app
    built_here(c)
    healthy(c, fabric, monkeypatch)
    fabric.jobs[fabric.item("demo_lh_pipeline")["id"]] = [s3.run("Failed", "2026-11-25T06:00:00", "2026-11-25T06:01:05", "Activity failed")]
    fabric.jobs[fabric.item("demo_lh_silver")["id"]] = [
        s3.run("Failed", "2026-11-25T06:00:10", "2026-11-25T06:01:00", "[TooManyRequestsForCapacity] HTTP 430 for the workspace")]
    r = report_of(c)
    assert [(i["rule"], i["fix"]) for i in r["code"]["issues"]] == [("CC9", "wait")] and r["code"]["after"] == ""
    assert [a["act"] for a in r["actions"]] == ["run_manual"]
    assert "which no change to the code mends" in r["actions"][0]["why"]


def test_a_healthy_product_has_no_code_card(app, monkeypatch):
    c, fabric, _ = app
    built_here(c)
    healthy(c, fabric, monkeypatch)
    assert "code" not in report_of(c)
