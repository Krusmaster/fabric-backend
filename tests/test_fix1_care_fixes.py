"""Round FIX1 (22 December 2026): guided fixes in /app for three issue classes the caretaker finds (care_fix.py,
docs/PIPELINE-CARE.md "Guided fixes"): duplicate_keys, sums_mismatch (doubled totals) and orphan_spike. Test doubles
only: AP3's (the synthetic SAP demo in SQLite, an in-memory Fabric with notebook and model definitions, the health table
answered where the SQL endpoint is asked) and LC2's in-memory OneLake. No Fabric, no tenant, invented names.

Checked, per action: the card shows counts only (no key value or row leaks into an answer); its dry run writes nothing
in Fabric or OneLake; the confirm writes exactly the definition the dry run announced (the same text, one
updateDefinition, nothing created or deleted) and records it; Undo writes the version before back after its own dry run
and confirm; a stale, wrong or reused confirm writes nothing; without the permission to write the item the dry run is
shown, says so, and has no token; the counts decide (nothing to de-duplicate, a reference silver already quarantines, a
model that already relates the tables one way: no token); the item's Lifecycle tab offers the same fixes."""
from __future__ import annotations

import base64
import json
import re

import pytest

pytest.importorskip("jwt")
import ap2_support as s2  # noqa: E402
import ap3_support as s3  # noqa: E402
from test_ap3_care import app, built_here, care, keys, plan_id, report_of, sid  # noqa: E402,F401
from test_ap3b_care_fixes import notebook_text, set_notebook  # noqa: E402
from test_lc2_lifecycle import OneLake  # noqa: E402
from fabric_backend import care_fix, guided_care, lifecycle as L, server  # noqa: E402

SILVER = "demo_lh_silver"
MODEL = "demo_lh_model"
VBAK_DEDUP = ('df = drop_null_keys(df, ["MANDT", "VBELN"], "sap_vbak", "SAP pack")\n'
              'df = keep_latest(df, ["MANDT", "VBELN"], None, "sap_vbak", "SAP pack")')
VBAP_MATNR = re.compile(r'^df = check_reference\(df, \["MANDT", "MATNR"\], silver\["sap_mara"\], \["MANDT", "MATNR"\], "sap_vbap", .*\n', re.M)
DUP_VALUE = "0000000001"                     # the VBELN of the demo row the tests copy (the demo's SQLite is new per test)


@pytest.fixture
def lake(monkeypatch):
    got = OneLake()
    monkeypatch.setattr(L, "_send", got)
    return got


def _sql(sql: str) -> None:
    """A write to the demo's SQLite (the source), as the tests' own set-up; the app never writes the source."""
    try:
        server._execute_factory(None, None)(sql)
    except TypeError:                                     # an INSERT has no rows to answer
        pass


def duplicate_vbak() -> None:
    _sql("INSERT INTO [dbo].[sap_vbak] SELECT * FROM [dbo].[sap_vbak] WHERE [MANDT] = '100' AND [VBELN] = '0000000001'")


def health(c, monkeypatch, *rows) -> None:
    pid = plan_id(c)
    s3.health_rows(monkeypatch, [{**s3.health_row(pid, r[0], r[1], r[2], r[3]), "rule": r[4], "baseline": r[5]} for r in rows]
                   + [s3.health_row(pid, "drift", "dbo", "pass")])


def fix_of(r: dict, cls: str) -> dict:
    return next(f for f in r["fixes"] if f["class"] == cls)


def fx(c, body: dict) -> dict:
    return care(c, body).json()


def model_part(fabric, path: str = "definition/relationships.tmdl") -> str:
    d = fabric.definitions[fabric.item(MODEL)["id"]]
    return base64.b64decode(next(p["payload"] for p in d["parts"] if p["path"] == path)).decode()


def set_model_part(fabric, text: str, path: str = "definition/relationships.tmdl") -> None:
    for p in fabric.definitions[fabric.item(MODEL)["id"]]["parts"]:
        if p["path"] == path:
            p["payload"] = base64.b64encode(text.encode()).decode()


# ------------------------------------------------------------------ pure rules -----------------------------------

def test_the_de_duplication_step_replaces_the_unchecked_key_line_and_nothing_else():
    text = ("# ---- t -> silver.t ----\ndf = spark.read.table(source(\"t\"))\nread_counts[\"t\"] = df.count()\n"
            "not_checked_keys[\"t\"] = [\"id\"]\nsilver[\"t\"] = write_silver(df, \"t\")\n\n# METADATA ********************\n"
            "def keep_latest(\ndef drop_null_keys(\ndef write_silver(\n")
    new, why = care_fix.dedup_after(text, "t", ["id"], "K4", "updated_at")
    assert why == "" and new.count("\n") == text.count("\n") + 3
    assert 'df = keep_latest(df, ["id"], "updated_at", "t", "K4 (FIX1)")' in new and "not_checked_keys" not in new
    assert new.replace(new[new.index("# FIX1"):new.index('silver["t"]')], 'not_checked_keys["t"] = ["id"]\n') == text
    again, why = care_fix.dedup_after(new, "t", ["id"], "K4", None)
    assert again is None and "already keeps one row per key" in why


def test_the_model_rules_change_direction_and_cardinality_by_the_counts():
    tmdl = ("relationship r1\n\tfromColumn: sales.customer_id\n\ttoColumn: customer.id\n\tcrossFilteringBehavior: bothDirections\n\n"
            "relationship r2\n\tfromColumn: product.id\n\ttoColumn: sales.product_id\n\n"
            "relationship r3\n\tfromColumn: sales.store_id\n\ttoColumn: store.id\n\n"
            "relationship r4\n\tfromColumn: other.a\n\ttoColumn: store.id\n\tcrossFilteringBehavior: bothDirections\n")
    joins = [{"from": "sales", "to": "customer"}, {"from": "sales", "to": "product"}, {"from": "sales", "to": "store"}]
    new, changed = care_fix.model_changes(tmdl, joins, {"customer": True, "product": True, "store": False})
    by = {c["relationship"]: c for c in changed}
    assert set(by) == {"r1", "r2", "r3"}                                          # r4 joins no table of the view
    assert "relationship r1\n\tfromColumn: sales.customer_id\n\ttoColumn: customer.id\n\tcrossFilteringBehavior: oneDirection\n" in new
    assert "relationship r2\n\tfromColumn: sales.product_id\n\ttoColumn: product.id\n" in new and "many side (sales) comes first" in by["r2"]["why"]
    assert "relationship r3\n\tfromColumn: sales.store_id\n\ttoColumn: store.id\n\ttoCardinality: many\n\tcrossFilteringBehavior: oneDirection\n" in new
    assert "store's key is not unique" in by["r3"]["why"]
    assert new.endswith("relationship r4\n\tfromColumn: other.a\n\ttoColumn: store.id\n\tcrossFilteringBehavior: bothDirections\n")
    same, none = care_fix.model_changes(new, joins, {"customer": True, "product": True, "store": False})
    assert none == [] and same == new                                               # once fixed, the rules propose nothing


# ------------------------------------------------------------------ duplicate_keys -------------------------------

def dup_case(c, fabric, monkeypatch) -> dict:
    built_here(c)
    set_notebook(fabric, SILVER, notebook_text(fabric, SILVER).replace(VBAK_DEDUP, 'not_checked_keys["sap_vbak"] = ["MANDT", "VBELN"]'))
    duplicate_vbak()
    health(c, monkeypatch, ("key", "silver.sap_vbak", "fail", 1, "SAP pack", 0))
    return report_of(c)


def test_duplicate_keys_shows_counts_only_and_offers_both_documented_fixes(app, lake, monkeypatch):
    c, fabric, _ = app
    r = dup_case(c, fabric, monkeypatch)
    f = fix_of(r, "duplicate_keys")
    assert f["title"] == "Duplicate keys" and f["table"] == "sap_vbak" and f["key"] == ["MANDT", "VBELN"]
    assert f["counts"] == {"count": 1, "baseline": 0} and "Counts only: no key value is shown." in f["lines"][0]
    assert [o["option"] for o in f["options"]] == ["other_key", "dedup_step"]
    assert f["options"][1]["winner"] == "AEDAT" or f["options"][1]["winner"] is None
    assert DUP_VALUE not in json.dumps(r)


def test_another_key_is_counted_with_validate_plans_check_and_reads_only(app, lake, monkeypatch):
    c, fabric, _ = app
    r = dup_case(c, fabric, monkeypatch)
    f, writes = fix_of(r, "duplicate_keys"), list(fabric.writes)
    got = fx(c, {"action": "fix_recount", "product": r["product"]["id"], "fix": f["id"], "columns": ["MANDT", "VBELN", "KNUMV"]})
    assert got["stage"] == "fix_counts" and got["counts"]["rows"] == 4 and got["counts"]["distinct"] == 3
    assert got["counts"]["holds"] is False and got["counts"]["repeats"] == [{"times": 2, "key_values": 1}]
    assert "1 key value appears 2 times." in got["lines"] and "validate_plan's key check" in got["lines"][0]
    assert DUP_VALUE not in json.dumps(got)
    assert fx(c, {"action": "fix_recount", "product": r["product"]["id"], "fix": f["id"], "columns": ["NOPE"]})["kind"] == "bad_request"
    assert fabric.writes == writes and lake.writes == []


def test_the_de_duplication_step_is_a_dry_run_then_exactly_that_write_then_undo(app, lake, monkeypatch):
    c, fabric, _ = app
    r = dup_case(c, fabric, monkeypatch)
    f, pid = fix_of(r, "duplicate_keys"), r["product"]["id"]
    before, writes = notebook_text(fabric, SILVER), list(fabric.writes)
    pv = fx(c, {"action": "fix_preview", "product": pid, "fix": f["id"], "option": "dedup_step", "winner": "AEDAT"})
    assert pv["stage"] == "fix_preview" and pv["writes"] is True and pv["item"] == SILVER and pv["token"].startswith("fix-")
    assert pv["note"] == care_fix.NOTHING and "1 key value appears 2 times." in pv["lines"]
    assert "1 row of sap_vbak would go to the quarantine table on the next run" in " ".join(pv["lines"])
    assert '+df = keep_latest(df, ["MANDT", "VBELN"], "AEDAT", "sap_vbak", "SAP pack (FIX1)")' in pv["change"]["diff"]
    assert '-not_checked_keys["sap_vbak"] = ["MANDT", "VBELN"]' in pv["change"]["diff"]
    assert pv["change"]["added"] == 4 and pv["change"]["removed"] == 1 and DUP_VALUE not in json.dumps(pv)
    assert fabric.writes == writes and lake.writes == [] and notebook_text(fabric, SILVER) == before   # the dry run writes nothing
    # a wrong name, then the right one; the token works once
    assert fx(c, {"action": "fix_confirm", "token": pv["token"], "names": ["demo_lh_gold"]})["kind"] == "bad_request"
    assert fabric.writes == writes
    pv = fx(c, {"action": "fix_preview", "product": pid, "fix": f["id"], "option": "dedup_step", "winner": "AEDAT"})
    got = fx(c, {"action": "fix_confirm", "token": pv["token"], "names": [SILVER], "reason": "Exact copies from the load."})
    assert got["stage"] == "fix_done" and got["written"] == [SILVER] and got["change"].startswith("ev-"), got
    after = notebook_text(fabric, SILVER)
    assert care_fix._h(after)[:16] == pv["after_sha"]                                # exactly the announced definition
    d = L.diff(SILVER, before, after, "a", "b")
    assert (d["added"], d["removed"]) == (pv["change"]["added"], pv["change"]["removed"])
    new = fabric.writes[len(writes):]
    assert len(new) == 1 and new[0][1].endswith(f"/notebooks/{fabric.item(SILVER)['id']}/updateDefinition")
    assert not any(m == "DELETE" for m, _ in fabric.calls)
    assert fx(c, {"action": "fix_confirm", "token": pv["token"], "names": [SILVER]})["kind"] == "stale"
    entry = next(e for e in lake.json_files("log") if e["kind"] == "fix")
    assert entry["fix"]["class"] == "duplicate_keys" and entry["reason"] == "Exact copies from the load."
    assert entry["who"]["name"] and set(entry["versions"]) == {"before", "after"}
    # Undo: a dry run (writes nothing), then a confirm that writes the version before back
    w2 = list(fabric.writes)
    un = fx(c, {"action": "fix_undo_preview", "product": pid, "change": got["change"]})
    assert un.get("stage") == "fix_undo_preview", un
    assert un["token"].startswith("fixundo-") and "-df = keep_latest(" in un["diff"]["diff"]
    assert fabric.writes == w2
    done = fx(c, {"action": "fix_undo_confirm", "token": un["token"], "names": [SILVER], "reason": "Not now."})
    assert done["stage"] == "fix_undone" and notebook_text(fabric, SILVER) == before
    assert [e["kind"] for e in lake.json_files("log")][-1] == "fix_undo"
    assert fx(c, {"action": "fix_undo_preview", "product": pid, "change": got["change"]})["kind"] == "stale"
    # the Lifecycle view's audit log names both, and its proposals are untouched by them
    v = care(c, {"action": "lifecycle", "product": pid}).json()
    assert [x["what"] for x in v["log"]][:2] == ["Undid a guided fix", "Applied a guided fix"]


def test_a_notebook_changed_after_the_dry_run_makes_the_confirm_stale(app, lake, monkeypatch):
    c, fabric, _ = app
    r = dup_case(c, fabric, monkeypatch)
    f = fix_of(r, "duplicate_keys")
    pv = fx(c, {"action": "fix_preview", "product": r["product"]["id"], "fix": f["id"], "option": "dedup_step"})
    set_notebook(fabric, SILVER, notebook_text(fabric, SILVER) + "\n# edited by a person\n")
    writes = list(fabric.writes)
    got = fx(c, {"action": "fix_confirm", "token": pv["token"], "names": [SILVER]})
    assert got["kind"] == "stale" and fabric.writes == writes and lake.writes == []


def test_nothing_to_de_duplicate_by_the_counts_means_no_token(app, lake, monkeypatch):
    c, fabric, _ = app
    built_here(c)
    set_notebook(fabric, SILVER, notebook_text(fabric, SILVER).replace(VBAK_DEDUP, 'not_checked_keys["sap_vbak"] = ["MANDT", "VBELN"]'))
    health(c, monkeypatch, ("key", "silver.sap_vbak", "fail", 2, "SAP pack", 0))
    r = report_of(c)
    pv = fx(c, {"action": "fix_preview", "product": r["product"]["id"], "fix": fix_of(r, "duplicate_keys")["id"], "option": "dedup_step"})
    assert pv["writes"] is False and "token" not in pv and "the counts decide" in pv["say"]


def test_without_the_permission_the_dry_run_is_shown_and_says_so(app, lake, monkeypatch):
    c, fabric, _ = app
    r = dup_case(c, fabric, monkeypatch)
    from fabric_backend import workload_api as W
    monkeypatch.setattr(W, "token_scopes", lambda: {"Workspace.Read.All", "Lakehouse.Read.All"})
    pv = fx(c, {"action": "fix_preview", "product": r["product"]["id"], "fix": fix_of(r, "duplicate_keys")["id"], "option": "dedup_step"})
    assert pv["writes"] is True and "token" not in pv and "+df = keep_latest(" in pv["change"]["diff"]
    assert "does not carry Notebook.ReadWrite.All" in pv["scope"] and "asks for no new permission" in pv["scope"]


# ------------------------------------------------------------------ orphan_spike ---------------------------------

def orphan_case(c, fabric, monkeypatch, drop_step: bool = True) -> dict:
    built_here(c)
    if drop_step:
        text = notebook_text(fabric, SILVER)
        assert len(VBAP_MATNR.findall(text)) == 1
        set_notebook(fabric, SILVER, VBAP_MATNR.sub("", text))
    health(c, monkeypatch, ("orphans", "silver.sap_vbap.MANDT+MATNR", "fail", 40, "SAP pack", 2))
    return report_of(c)


def test_orphan_spike_quarantines_in_silver_by_a_dry_run_and_a_confirm_and_undo(app, lake, monkeypatch):
    c, fabric, _ = app
    r = orphan_case(c, fabric, monkeypatch)
    f, pid = fix_of(r, "orphan_spike"), r["product"]["id"]
    assert f["relationship"] == {"source": "sap_vbap", "columns": ["MANDT", "MATNR"], "target": "sap_mara",
                                 "target_columns": ["MANDT", "MATNR"], "rule": "SAP pack"}
    assert f["lines"][0].startswith("40 rows of sap_vbap point at no row") and "the previous run had 2" in f["lines"][0]
    before, writes = notebook_text(fabric, SILVER), list(fabric.writes)
    pv = fx(c, {"action": "fix_preview", "product": pid, "fix": f["id"], "option": "quarantine"})
    assert pv["writes"] is True and pv["change"]["added"] == 3 and pv["change"]["removed"] == 0
    assert '+df = check_reference(df, ["MANDT", "MATNR"], silver["sap_mara"], ["MANDT", "MATNR"], "sap_vbap", "SAP pack (FIX1)"' in pv["change"]["diff"]
    assert "no row is deleted" in pv["say"] and fabric.writes == writes and lake.writes == []
    got = fx(c, {"action": "fix_confirm", "token": pv["token"], "names": [SILVER]})
    assert got["stage"] == "fix_done", got
    after = notebook_text(fabric, SILVER)
    assert care_fix._h(after)[:16] == pv["after_sha"] and len(fabric.writes) == len(writes) + 1
    un = fx(c, {"action": "fix_undo_preview", "product": pid, "change": got["change"]})
    assert fx(c, {"action": "fix_undo_confirm", "token": un["token"], "names": [SILVER]})["stage"] == "fix_undone"
    assert notebook_text(fabric, SILVER) == before


def test_a_reference_silver_already_quarantines_has_nothing_to_write(app, lake, monkeypatch):
    c, fabric, _ = app
    r = orphan_case(c, fabric, monkeypatch, drop_step=False)
    pv = fx(c, {"action": "fix_preview", "product": r["product"]["id"], "fix": fix_of(r, "orphan_spike")["id"], "option": "quarantine"})
    assert pv["writes"] is False and "token" not in pv and pv["say"].startswith("Silver already quarantines the rows of sap_vbap")


# ------------------------------------------------------------------ sums_mismatch --------------------------------

def sums_case(c, fabric, monkeypatch) -> dict:
    built_here(c)
    health(c, monkeypatch, ("join_sums", "gold.sap_vbrp", "fail", 1, "sums", 0), ("join_rows", "gold.sap_vbrp", "fail", 1, "rows", 0),
           ("key", "silver.sap_mara", "fail", 1, "SAP pack", 0))
    return report_of(c)


def test_doubled_totals_name_the_view_its_joins_and_where_rows_repeat(app, lake, monkeypatch):
    c, fabric, _ = app
    r = sums_case(c, fabric, monkeypatch)
    f = fix_of(r, "sums_mismatch")
    assert f["title"] == "Doubled totals" and f["view"] == "gold.sap_vbrp" and f["fact"] == "sap_vbrp"
    assert "the doubled-totals check" in f["lines"][0] and "the rows differ by 1" in f["lines"][0]
    assert {(j["from"], j["to"]) for j in f["joins"]} >= {("sap_vbrp", "sap_vbrk"), ("sap_vbrp", "sap_mara")}
    assert [j["to"] for j in f["joins"] if j["repeats"]] == ["sap_mara"]
    assert any(x.startswith("Where rows repeat: sap_vbrp → sap_mara") for x in f["lines"])
    assert [o["option"] for o in f["options"]] == ["model_relationship"]


def test_the_model_relationship_change_is_a_tmdl_dry_run_then_exactly_that_write_then_undo(app, lake, monkeypatch):
    c, fabric, _ = app
    r = sums_case(c, fabric, monkeypatch)
    f, pid = fix_of(r, "sums_mismatch"), r["product"]["id"]
    tmdl = model_part(fabric)
    rels = care_fix.relationships(tmdl)
    mara = next(x for x in rels if x["props"]["fromColumn"][1].startswith("sap_vbrp.") and x["props"]["toColumn"][1].startswith("sap_mara."))
    lines = tmdl.split("\n")
    lines.insert(mara["props"]["toColumn"][0] + 1, "\tcrossFilteringBehavior: bothDirections")
    set_model_part(fabric, "\n".join(lines))
    others = {k: v for k, v in s2.parts_text(fabric.definitions[fabric.item(MODEL)["id"]]).items() if k != "definition/relationships.tmdl"}
    before, writes = model_part(fabric), list(fabric.writes)
    pv = fx(c, {"action": "fix_preview", "product": pid, "fix": f["id"], "option": "model_relationship"})
    assert pv["writes"] is True and pv["item"] == MODEL and pv["change"]["name"] == "definition/relationships.tmdl", pv
    assert "-\tcrossFilteringBehavior: bothDirections" in pv["change"]["diff"] and "+\tcrossFilteringBehavior: oneDirection" in pv["change"]["diff"]
    by = {(x["from"], x["to"]): x for x in pv["relationships"]}
    assert list(by) == [("sap_vbrp", "sap_mara")] and "filtered both ways" in by[("sap_vbrp", "sap_mara")]["why"]
    assert "toCardinality" not in pv["change"]["diff"]            # sap_mara's key holds in the source now: the count decides
    assert "Refresh the model once" in pv["after_words"] and fabric.writes == writes and lake.writes == []
    got = fx(c, {"action": "fix_confirm", "token": pv["token"], "names": [MODEL]})
    assert got["stage"] == "fix_done", got
    assert care_fix._h(model_part(fabric))[:16] == pv["after_sha"]
    now = s2.parts_text(fabric.definitions[fabric.item(MODEL)["id"]])
    assert {k: v for k, v in now.items() if k != "definition/relationships.tmdl"} == others       # nothing else changed
    new = fabric.writes[len(writes):]
    assert len(new) == 1 and new[0][1].endswith(f"/semanticModels/{fabric.item(MODEL)['id']}/updateDefinition")
    un = fx(c, {"action": "fix_undo_preview", "product": pid, "change": got["change"]})
    assert fx(c, {"action": "fix_undo_confirm", "token": un["token"], "names": [MODEL]})["stage"] == "fix_undone"
    assert model_part(fabric) == before


def test_a_target_key_not_unique_now_makes_that_relationship_many_to_many_one_way(app, lake, monkeypatch):
    c, fabric, _ = app
    r = sums_case(c, fabric, monkeypatch)
    _sql("INSERT INTO [dbo].[sap_mara] SELECT * FROM [dbo].[sap_mara] WHERE [MATNR] = (SELECT MIN([MATNR]) FROM [dbo].[sap_mara])")
    pv = fx(c, {"action": "fix_preview", "product": r["product"]["id"], "fix": fix_of(r, "sums_mismatch")["id"], "option": "model_relationship"})
    by = {(x["from"], x["to"]): x for x in pv["relationships"]}
    assert "sap_mara's key is not unique in the rows now" in by[("sap_vbrp", "sap_mara")]["why"]
    assert "+\ttoCardinality: many" in pv["change"]["diff"]


def test_a_model_that_already_relates_the_tables_one_way_has_nothing_to_write(app, lake, monkeypatch):
    c, fabric, _ = app
    r = sums_case(c, fabric, monkeypatch)
    pv = fx(c, {"action": "fix_preview", "product": r["product"]["id"], "fix": fix_of(r, "sums_mismatch")["id"], "option": "model_relationship"})
    assert pv["writes"] is False and "token" not in pv and "the doubling is in the gold view gold.sap_vbrp" in pv["say"]


# ------------------------------------------------------------------ access ----------------------------------------

def test_a_fix_of_another_session_or_an_old_report_is_refused(app, lake, monkeypatch):
    c, fabric, _ = app
    r = dup_case(c, fabric, monkeypatch)
    assert fx(c, {"action": "fix_preview", "product": "p-not-mine", "fix": "fx-0", "option": "dedup_step"})["kind"] == "not_found"
    assert fx(c, {"action": "fix_preview", "product": r["product"]["id"], "fix": "fx-000000000000", "option": "dedup_step"})["kind"] == "stale"
    assert fx(c, {"action": "fix_preview", "product": r["product"]["id"], "fix": fix_of(r, "duplicate_keys")["id"],
                  "option": "quarantine"})["kind"] == "bad_request"
    assert fx(c, {"action": "fix_confirm", "token": "fix-0", "names": [SILVER]})["kind"] == "stale"
    assert guided_care.CARE_TTL == care_fix.FIX_TTL


def test_the_report_without_these_findings_has_no_fixes(app, lake, monkeypatch):
    c, fabric, _ = app
    built_here(c)
    health(c, monkeypatch, ("key", "silver.sap_vbak", "pass", 0, "SAP pack", 0))
    assert "fixes" not in report_of(c)


# ------------------------------------------------------------------ the Krusgraph item's Lifecycle route ----------

def test_the_items_lifecycle_route_offers_the_same_fixes_with_a_dry_run_and_a_confirm(app, keys, lake, monkeypatch):
    from starlette.applications import Starlette
    from starlette.testclient import TestClient
    import ap1_support as s
    import test_lc3_lifecycle_tab as T
    from fabric_backend import guided_build, workload_api as W
    from fabric_backend.entra import Validator
    c, fabric, _ = app
    dup_case(c, fabric, monkeypatch)
    run = guided_build.BUILDS.get(sid(c))
    created = [dict(x, workspace=x.get("workspace") or s2.BUILD_WS) for x in run["created"]]
    it = fabric.add_model(s2.BUILD_WS, "sales_model", {"created": created, "product": {"name": "Sales orders"},
                                                        "outputs": [{"type": "pipeline", "name": "demo_lh_pipeline", "enabled": True}]},
                          {"version": 1, "platform": "fabric", "workspaceId": s2.SOURCE_WS, "itemId": "lh-1", "itemType": "Lakehouse",
                           "displayName": "demo_lh", "schema": "dbo",
                           "target": {"itemId": s2.BUILD_LH, "displayName": "build_lh", "workspaceId": s2.BUILD_WS}}, run["run"]["rv"])
    wl = TestClient(Starlette(routes=W.routes(T.WL, Validator(T.WL, s.FakeJWKS(keys[1])), s.RecordingOBO())), raise_server_exceptions=False)
    priv, iid = keys[0], it["id"]
    v = T.view(wl, priv, iid)
    f = next(x for x in v["report"]["fixes"] if x["class"] == "duplicate_keys")
    assert DUP_VALUE not in json.dumps(v)
    before, writes = notebook_text(fabric, SILVER), list(fabric.writes)
    assert T.lc(wl, priv, iid, "fix_preview", fix=f["id"], option="nope").status_code == 400
    pv = T.lc(wl, priv, iid, "fix_preview", fix=f["id"], option="dedup_step", winner="AEDAT").json()
    assert pv["stage"] == "fix_preview" and pv["token"] and fabric.writes == writes, pv
    other = T.lc(wl, priv, iid, "fix_confirm", bearer=T.wtok(priv, oid="person-9", name="Kim Other"), token=pv["token"], names=[SILVER]).json()
    assert other.get("kind") == "stale" and fabric.writes == writes                     # another person's dry run is not theirs
    got = T.lc(wl, priv, iid, "fix_confirm", token=pv["token"], names=[SILVER], reason="Copies from the load.").json()
    assert got["stage"] == "fix_done" and care_fix._h(notebook_text(fabric, SILVER))[:16] == pv["after_sha"], got
    un = T.lc(wl, priv, iid, "fix_undo_preview", change=got["change"]).json()
    assert T.lc(wl, priv, iid, "fix_undo_confirm", token=un["token"], names=[SILVER]).json()["stage"] == "fix_undone"
    assert notebook_text(fabric, SILVER) == before
