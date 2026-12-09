"""Round CS1 (9 December 2026): "what has changed since last time", decided by the founder as the next round for keeping
customers. A customer who comes back to a source with a saved plan sees, on Start Krusgraph's Check step and on the
Data product page of the Krusgraph item, what changed since that plan was saved (new and removed tables and columns,
keys that no longer hold, checks that now fail) and one action: a dry run of the update. Nothing is built without that
dry run and the user's yes.

Everything runs on synthetic data: the SAP-shaped tables of fabric_backend/sap_demo.py (one planted orphan) and the
synthetic shop workspace of tests/golden_support.py. Names and counts: no answer here holds a row value."""
from __future__ import annotations

import copy
import json

import pytest

from fabric_backend import coach, evidence, review, sap_demo, server, since_last, start_flow as sf, workload_api
from fabric_backend.infer import plan

from test_golden import SRC, fabric  # noqa: F401  (the hosted server against the synthetic shop workspace)

SAP = {"workspace": "demo", "source": "demo_lh", "schema": "sap_silver"}
VBAP = "rel:sap_vbap.MANDT+VBELN>sap_vbak"          # the planted orphan: its check fails today


@pytest.fixture(scope="module")
def sap():
    schema, execute = sap_demo.sqlite()
    p = plan(schema)
    full = evidence.validate(p, execute, max_items=200)
    return review.build(p, plan(schema), {"platform": "fabric", **SAP}, checks=full, checked_at="2026-12-09T10:00Z")


def _saved(today: dict) -> dict:
    """A saved file from before: one table more, one column fewer, another key, and the orphan's link holding then."""
    old = copy.deepcopy(today)
    snap = old["snapshot"]
    snap["tables"]["sap_old_table"] = {"columns": {"ID": "int"}, "key": ["ID"], "key_rule": "K1"}
    first = sorted(snap["tables"])[0]
    col = sorted(snap["tables"][first]["columns"])[-1]
    del snap["tables"][first]["columns"][col]
    k = next(t for t, v in snap["tables"].items() if v["key"] and t != "sap_old_table")
    snap["tables"][k] = {**snap["tables"][k], "key": ["SOMETHING_ELSE"], "key_rule": "K2"}
    for it in old["items"]:
        if it["id"] == VBAP:
            it["check"] = {"status": "passed", "checked_at": "2026-11-01T08:00Z"}
    old["plan_id"] = review.plan_id(snap)
    return {"file": old, "removed_table": "sap_old_table", "added_column": f"{first}.{col}", "key_table": k}


# ------------------------------------------------------------------ the comparison ---------------------------------

def test_it_says_the_tables_columns_keys_and_checks_that_changed_in_counts_and_names(sap):
    s = _saved(sap)
    out = since_last.compare(s["file"], sap, origin="review_file", saved_at="2026-11-01T08:00Z", counted=True)
    assert out["state"] == "compared" and out["changed"] is True
    assert out["tables_removed"] == [s["removed_table"]] and s["added_column"] in out["columns_added"]
    assert any(k["table"] == s["key_table"] and k["from"] == ["SOMETHING_ELSE"] for k in out["keys_no_longer_hold"])
    assert [c["id"] for c in out["checks_now_failing"]] == [VBAP] and out["checks_now_failing"][0]["before"] == "passed"
    assert out["counts"]["tables_removed"] == 1 and out["counts"]["checks_now_failing"] == 1
    assert out["say"].startswith("Since your saved review file (2026-11-01T08:00Z): 1 table removed, 1 new column")
    assert "1 check now fails" in out["say"] and out["not_compared"] == []


def test_the_same_plan_says_nothing_changed_and_a_check_failing_before_is_not_new(sap):
    out = since_last.compare(copy.deepcopy(sap), sap, counted=True)
    assert out["changed"] is False and out["checks_now_failing"] == [] and out["counts"]["checks_failing"] >= 1
    assert out["say"] == "Since your saved review file: no table, column or key changed; no check that held now fails."


def test_what_cannot_be_compared_is_said_never_guessed(sap):
    assert since_last.compare(None, sap)["state"] == "no_saved_plan"
    other = copy.deepcopy(sap)
    other["source"]["schema"] = "crm"
    out = since_last.compare(other, sap)
    assert out["state"] == "not_compared" and "another schema (crm)" in out["say"] and out["changed"] is False
    # the drift monitor's snapshot records no check: "before" is not known, and said so
    snap = since_last.from_snapshot({"snapshot": sap["snapshot"]}, {"source": "demo_lh"})
    out = since_last.compare(snap, sap, origin="plans_table", counted=True)
    assert out["changed"] is True and all(c["before"] == "not recorded" for c in out["checks_now_failing"])
    assert any("records no check results" in x for x in out["not_compared"])
    uncounted = since_last.compare(copy.deepcopy(sap), sap, counted=False)
    assert any("not counted against the rows again" in x for x in uncounted["not_compared"])


def test_names_and_counts_only_never_a_row_value(sap):
    out = json.dumps(since_last.compare(_saved(sap)["file"], sap, counted=True))
    for it in sap["items"]:                                # a check's verdict and counts stay in the review file
        assert str((it.get("check") or {}).get("verdict") or "§") not in out
        assert "orphans" not in out and "rows_with_value" not in out


def test_krusgraphs_own_tables_are_not_the_customers_changes(sap):
    old = copy.deepcopy(sap)
    old["snapshot"]["tables"]["krusgraph_plans"] = {"columns": {"source": "varchar"}, "key": [], "key_rule": "K3"}
    assert since_last.compare(old, sap, counted=True)["tables_removed"] == []


def test_the_plans_table_is_read_by_the_source_key_without_case_and_quoted():
    exists, latest = since_last.plans_sql(True, "ABC/Shop'x")
    assert "TABLE_SCHEMA = 'krusgraph' AND TABLE_NAME = 'plans'" in exists
    assert "FROM [krusgraph].[plans] WHERE LOWER(source) = 'abc/shop''x'" in latest
    assert "[dbo].[krusgraph_plans]" in since_last.plans_sql(False, "a/b")[1]
    calls = []

    def execute(sql):
        calls.append(sql)
        return [{"n": 1}] if "INFORMATION_SCHEMA" in sql else [{"PLAN_JSON": json.dumps({"tables": {}, "relationships": []}),
                                                                 "TAKEN_AT": "2026-12-01 02:00:00"}]
    got = since_last.read_saved(execute, True, "a/b")
    assert got == {"snapshot": {"tables": {}, "relationships": []}, "saved_at": "2026-12-01 02:00"} and len(calls) == 2
    assert since_last.read_saved(lambda sql: [{"n": 0}], True, "a/b") is None


# ------------------------------------------------------------------ Start Krusgraph, Check -------------------------

def test_check_leads_with_what_changed_and_offers_one_dry_run_of_the_update(sap):
    s = _saved(sap)
    since = since_last.compare(s["file"], sap, counted=True)
    a = sf.guide(**SAP, step="check", review=sap, since={**since, "taken": ["sap_silver_model", "other"]})
    assert a["say"].startswith("Since your saved review file: 1 table removed")
    assert a["lines"][0] == f"Tables removed: {s['removed_table']}."
    first = a["actions"][0]
    assert first["label"] == "Dry run the update" and first["primary"] is True and first["kind"] == "dry_run_all"
    assert [r["arguments"]["name"] for r in first["runs"]] == ["sap_silver_model"]
    assert first["tool"] == "create_semantic_model" and "dry_run" not in first["arguments"]       # a dry run by default
    assert not any(x["arguments"].get("dry_run") is False for x in a["actions"])               # nothing is built here
    assert a["since_last"]["update"]["targets"] == [{"tool": "create_semantic_model", "name": "sap_silver_model"}]
    assert "taken" not in a["since_last"]
    c = coach.coach("start", {**SAP, "step": "check"}, a)
    assert c["primary"]["label"] == "Dry run the update" and c["line"].startswith("Since your saved review file")
    assert "Possible next step for the user: Dry run the update" in c["text"]


def test_nothing_to_update_or_names_unread_is_said_and_no_update_is_offered(sap):
    since = since_last.compare(_saved(sap)["file"], sap, counted=True)
    a = sf.guide(**SAP, step="check", review=sap, since={**since, "taken": ["other"]})
    assert not any(x["label"] == "Dry run the update" for x in a["actions"])
    assert "nothing to update here" in a["lines"][-1]
    b = sf.guide(**SAP, step="check", review=sap, since={**since, "taken_error": "HTTP 403"})
    assert "could not be read (HTTP 403)" in b["lines"][-1]


def test_without_a_saved_plan_the_check_step_is_as_before(sap):
    before = sf.guide(**SAP, step="check", review=sap)
    after = sf.guide(**SAP, step="check", review=sap, since=since_last.no_saved_plan())
    assert after.pop("since_last")["state"] == "no_saved_plan"
    assert after == before


def test_the_start_tool_compares_with_a_review_file_passed_as_previous(fabric):
    today = json.loads(server.review_plan(**SRC, validate=True))
    today = today.get("file") or today.get("review") or today
    old = copy.deepcopy(today)
    old["snapshot"]["tables"]["returns"] = {"columns": {"return_id": "int"}, "key": ["return_id"], "key_rule": "K1"}
    a = json.loads(server.start(**SRC, step="check", plan={"previous": old}))
    assert a["since_last"]["state"] == "compared" and a["since_last"]["tables_removed"] == ["returns"]
    assert a["say"].startswith("Since your saved review file") and a["actions"][0]["label"] == "Dry run the update"
    names = sorted(r["arguments"]["name"] for r in a["actions"][0]["runs"])
    assert names == ["shop_api", "shop_model"]                 # the items of the usual names in the workspace
    bad = json.loads(server.start(**SRC, step="check", plan={"previous": {"format": "nope"}}))
    assert bad["since_last"]["state"] == "not_compared" and bad["lines"][0].startswith("Not compared: the review file")


def test_the_start_tool_reads_the_drift_monitors_saved_plan_when_no_file_is_passed(fabric, monkeypatch):
    today = json.loads(server.review_plan(**SRC, validate=True))
    today = today.get("file") or today.get("review") or today
    snap = copy.deepcopy(today["snapshot"])
    gone = sorted(snap["tables"])[0]
    del snap["tables"][gone]
    keys = []
    monkeypatch.setattr(since_last, "read_saved", lambda execute, enabled, key: keys.append(key) or
                        {"snapshot": snap, "saved_at": "2026-12-08T02:00"})
    a = json.loads(server.start(**SRC, step="check"))
    assert keys and keys[0].endswith("/shop")
    assert a["since_last"]["saved"]["origin"] == "plans_table" and a["since_last"]["tables_added"] == [gone]
    assert a["say"].startswith("Since the drift monitor's saved plan (krusgraph.plans) (2026-12-08T02:00): 1 new table")
    monkeypatch.setattr(since_last, "read_saved", lambda *x: None)
    b = json.loads(server.start(**SRC, step="check"))
    assert b["since_last"]["state"] == "no_saved_plan" and "Since" not in b["say"]


def test_only_check_reads_a_saved_plan(fabric, monkeypatch):
    monkeypatch.setattr(since_last, "read_saved", lambda *x: pytest.fail("read outside Check"))
    for step in ("decide", "dry_run"):
        assert "since_last" not in json.loads(server.start(**SRC, step=step))
    assert "since_last" not in json.loads(server.start(sample=True, step="check"))


# ------------------------------------------------------------------ the Krusgraph item ---------------------------

def test_the_items_review_and_check_answers_carry_since_last(fabric):
    today = json.loads(server.review_plan(**SRC))
    today = today.get("file") or today.get("review") or today
    old = copy.deepcopy(today)
    old["snapshot"]["tables"]["returns"] = {"columns": {"return_id": "int"}, "key": ["return_id"], "key_rule": "K1"}
    req = {"workspace": "demo", "source": "demo_lh", "source_name": "demo_lh", "schema": "shop"}
    plain = workload_api.run_review({**req, "previous": old, "decisions": [], "keys": None, "confirmed": None})
    assert "since_last" not in plain                       # asked for with since_last: true; the answer is as before without
    assert workload_api.review_request({**req, "previous": old, "since_last": True})["since_last"] is True
    a = workload_api.run_review({**req, "previous": old, "decisions": [], "keys": None, "confirmed": None, "since_last": True})
    assert a["since_last"]["state"] == "compared" and a["since_last"]["tables_removed"] == ["returns"]
    assert any("not counted against the rows again" in x for x in a["since_last"]["not_compared"])
    b = workload_api.run_review({**req, "previous": None, "decisions": [], "keys": None, "confirmed": None, "since_last": True})
    assert b["since_last"]["state"] == "no_saved_plan"
    c = workload_api.run_check({**req, "review": old, "max_items": 60, "since_last": True})
    assert c["since_last"]["state"] == "compared" and c["since_last"]["not_compared"] == []
