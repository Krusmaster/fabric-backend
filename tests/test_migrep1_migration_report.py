"""MIGREP1 (27 December 2026): the migration report, one file in the form of review_plan's (fabric_backend/migrate/report.py).

On the synthetic exports in tests/fixtures/mg1/ and the synthetic rows of migrate/demo.py (no customer data); Fabric,
Snowflake and Databricks are not reached: the Fabric side is SQLite, as in tests/test_mighost1_migration_tools.py.

- Snowflake and Databricks, with and without before/after counts, with and without a counted status per declared key
  and link (`declared_status`), nothing built and something built;
- the Markdown of the Snowflake report with counts is a golden file (KRUSGRAPH_UPDATE_GOLDEN=1 rewrites it);
- the same input gives the same bytes, twice, from a folder and from the same files given in a call;
- the hosted migration_plan with `report` answers the report; without it the answer is the plan as before; the CLI has
  --migration-report only with KRUSGRAPH_MIGRATION_TOOLS=1;
- what the caller gives that cannot be used is bad_input with a reason.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from fabric_backend import migration_tools as mt
from fabric_backend.migrate import compare, demo, plan_migration
from fabric_backend.migrate import report as R

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "tests" / "fixtures" / "mg1"
GOLDEN = ROOT / "tests" / "golden" / "migrep1_snowflake_report.md"
UPDATE = os.environ.get("KRUSGRAPH_UPDATE_GOLDEN") == "1"
DATE = "2026-12-27"


def _export(name: str) -> dict:
    return {f.name: f.read_text(encoding="utf-8") for f in sorted((FIX / name).iterdir())}


SNOW, DBX = _export("snowflake"), _export("databricks")


@pytest.fixture(scope="module")
def counted():
    """plan_migration on the synthetic Snowflake export with both sides counted (one row lost, EVENTS not landed)."""
    return demo.run()


def _sections(md: str) -> list[str]:
    return [ln for ln in md.splitlines() if ln.startswith("## ")]


# ------------------------------------------------------------------ the eight sections ------------------------------

def test_snowflake_with_counts_has_every_section_and_matches_the_golden(counted):
    rep = R.build(counted, demo.EXPORT, date=DATE)
    md = R.markdown(rep)
    assert _sections(md) == ["## 1. Source", "## 2. Plan", "## 3. What mirroring does not carry",
                             "## 4. Declared keys and relationships against what was counted", "## 5. Decisions",
                             "## 6. Before and after", "## 7. Built in Fabric", "## 8. What a person does by hand"]
    if UPDATE:
        GOLDEN.write_text(md, encoding="utf-8")
    assert GOLDEN.exists(), "run once with KRUSGRAPH_UPDATE_GOLDEN=1"
    assert md == GOLDEN.read_text(encoding="utf-8")


def test_the_source_the_plan_and_what_mirroring_does_not_carry(counted):
    rep = R.build(counted, demo.EXPORT, date=DATE)
    assert rep["format"] == R.FORMAT and rep["version"] == 1 and rep["date"] == DATE and rep["dry_run"] is True
    assert rep["source"]["system"] == "Snowflake" and rep["source"]["schema"] == "SALES"
    assert rep["source"]["export"].startswith("sha256:") and len(rep["source"]["export"]) == 71
    by = {o["object"]: o for o in rep["plan"]["objects"]}
    assert by["CUSTOMERS"]["route"] == "mirroring" and by["EVENTS"]["route"] == "copy" and by["V_TOP_CUSTOMERS"]["route"] == "rebuild"
    assert all(o["source"].startswith("https://learn.microsoft.com/") and o["read"] == "2026-12-27" for o in by.values())
    assert rep["plan"]["routes"]["mirroring"] == 4 and set(rep["plan"]["routes"]) == set(R.ROUTES)
    assert rep["not_carried"] and all(x["source"].startswith("https://learn.microsoft.com/") and x["read"] for x in rep["not_carried"])
    assert any("RLS" in x["what"] for x in rep["not_carried"]) and rep["microsoft_routes"]
    md = R.markdown(rep)
    assert "| row-level and column-level security (RLS, CLS) | no: 'Fabric doesn't replicate' them |" in md
    assert "https://learn.microsoft.com/en-us/fabric/mirroring/snowflake-limitations | 2026-12-27 |" in md


def test_declared_keys_are_not_counted_without_a_status_and_nothing_is_guessed(counted):
    rep = R.build(counted, demo.EXPORT)
    d = rep["declared"]
    assert len(d["keys"]) == 4 and len(d["links"]) == 3
    assert {x["status"] for x in d["keys"] + d["links"]} == {R.NOT_COUNTED}
    assert d["status_from"].startswith("no counted status")
    assert "fabric_checks" in d                                       # the Fabric side was counted: said apart, not per item
    assert rep["date"] is None and "Date: not given." in R.markdown(rep)


def test_a_declared_status_on_the_entries_or_by_id_is_shown_as_given(counted):
    out = copy.deepcopy(counted)
    m = out["report"]["model"]
    m["keys"]["CUSTOMERS"]["declared_status"] = "duplicates"
    m["keys"]["ORDERS"]["declared_status"] = {"status": "holds", "rows": 4}
    m["links"][0]["declared_status"] = "orphans"
    out["report"]["declared_status"] = {"key:PRODUCTS": "holds"}
    rep = R.build(out, demo.EXPORT, date=DATE)
    st = {x["id"]: x["status"] for x in rep["declared"]["keys"] + rep["declared"]["links"]}
    assert st["key:CUSTOMERS"] == "duplicates" and st["key:ORDERS"] == "holds" and st["key:PRODUCTS"] == "holds"
    assert st["key:ORDER_LINES"] == R.NOT_COUNTED
    assert list(st.values()).count("orphans") == 1
    assert rep["declared"]["status_from"] == "declared_status in the plan's answer"
    md = R.markdown(rep)
    assert "| key of CUSTOMERS: CUSTOMER_ID (PRIMARY KEY) | Snowflake metadata | duplicates | - |" in md
    out2 = copy.deepcopy(counted)
    out2["report"]["declared_status"] = [{"id": "key:ORDER_LINES", "status": "not_counted"}]
    assert {x["status"] for x in R.build(out2, demo.EXPORT)["declared"]["keys"]} == {R.NOT_COUNTED}


def test_a_declared_status_as_lists_of_keys_and_links_is_matched_by_names(counted):
    """The shape of declared_status as {says, keys: [...], links: [...]}: entries named by the source's tables (and the
    Fabric side's under `fabric_table` / `fabric`), each with its status and what was counted or why not."""
    out = copy.deepcopy(counted)
    out["report"]["declared_status"] = {
        "says": "Snowflake declared 4 keys and 3 links, and enforces none of them.",
        "keys": [{"table": "CUSTOMERS", "fabric_table": "CUSTOMERS", "columns": ["CUSTOMER_ID"], "declared_status": "duplicates",
                  "duplicates": 1, "says": "Fabric counted 1 duplicate rows (2 distinct values in 3 rows)"},
                 {"table": "orders", "columns": ["order_id"], "declared_status": "holds", "says": "Fabric counted it unique in all 4 rows"}],
        "links": [{"source": "ORDERS", "source_cols": ["CUSTOMER_ID"], "target": "CUSTOMERS", "target_cols": ["CUSTOMER_ID"],
                   "declared_status": "orphans", "says": "Fabric counted 1 of 4 rows (25.0%) pointing at nothing",
                   "fabric": {"source": "ORDERS", "source_cols": ["CUSTOMER_ID"], "target": "CUSTOMERS", "target_cols": ["CUSTOMER_ID"]}},
                  {"source": "ORDER_LINES", "source_cols": ["PRODUCT_ID"], "target": "PRODUCTS", "target_cols": ["PRODUCT_ID"],
                   "declared_status": "not_counted", "reason": "not counted: PRODUCTS is not in the Fabric schema"}]}
    rep = R.build(out, demo.EXPORT, date=DATE)
    st = {x["id"]: (x["status"], x["counted"]) for x in rep["declared"]["keys"] + rep["declared"]["links"]}
    assert st["key:CUSTOMERS"] == ("duplicates", "Fabric counted 1 duplicate rows (2 distinct values in 3 rows)")
    assert st["key:ORDERS"][0] == "holds" and st["key:ORDER_LINES"] == (R.NOT_COUNTED, "")
    assert st["rel:ORDERS.CUSTOMER_ID>CUSTOMERS"][0] == "orphans"
    assert st["rel:ORDER_LINES.PRODUCT_ID>PRODUCTS"] == ("not counted", "not counted: PRODUCTS is not in the Fabric schema")
    md = R.markdown(rep)
    assert "Snowflake declared 4 keys and 3 links, and enforces none of them." in md
    assert ("| ORDERS.CUSTOMER_ID → CUSTOMERS.CUSTOMER_ID (FK_ORDERS_CUSTOMER) | Snowflake metadata | orphans | "
            "Fabric counted 1 of 4 rows (25.0%) pointing at nothing |") in md


def test_snowflake_without_counts_says_not_counted_and_nothing_built():
    out = plan_migration(FIX / "snowflake", "snowflake", "SALES")
    rep = R.build(out, FIX / "snowflake", date=DATE)
    assert rep["comparison"] is None and rep["built"] == {"state": R.NOTHING_BUILT, "items": []}
    md = R.markdown(rep)
    assert "Not counted: no before/after counts were given" in md and "\n## 7. Built in Fabric\n\nNothing built.\n" in md


def test_databricks_with_and_without_a_status():
    out = plan_migration(FIX / "databricks", "databricks")
    rep = R.build(out, FIX / "databricks", date=DATE)
    assert rep["source"]["system"] == "Databricks" and len(rep["declared"]["keys"]) == 3 and len(rep["declared"]["links"]) == 3
    by = {o["object"]: o for o in rep["plan"]["objects"]}
    assert by["customers"]["route"] == "mirroring" and "shortcut" in by["customers"]["alternative"].lower()
    assert by["crm_contacts"]["route"] == "manual" and by["payments"]["route"] == "copy"
    assert any("Unity Catalog" in x["what"] for x in rep["not_carried"])
    assert {x["status"] for x in rep["declared"]["keys"]} == {R.NOT_COUNTED}
    assert any(x["review"] == "open question" for x in rep["decisions"]["open"])        # mv_daily_sales has no key
    out["report"]["model"]["keys"]["orders"]["declared_status"] = "holds"
    rep2 = R.build(out, FIX / "databricks", date=DATE)
    assert {x["id"]: x["status"] for x in rep2["declared"]["keys"]}["key:orders"] == "holds"
    assert "| key of orders: order_id (PRIMARY KEY) | Databricks metadata | holds | - |" in R.markdown(rep2)


def test_the_before_and_after_counts_with_the_note(counted):
    rep = R.build(counted, demo.EXPORT, date=DATE)
    c = rep["comparison"]
    lines = {t["table"]: t for t in c["tables"]}
    assert lines["order_lines"]["rows_before"] == "6" and lines["order_lines"]["rows_after"] == "5"
    assert {s["column"]: (s["before"], s["after"]) for s in lines["order_lines"]["totals"]}["line_amount"] == ("2100", "1800")
    assert lines["events"]["missing"] == "after" and c["kept"] is False and len(c["differences"]) == 4
    assert "equal numbers do not prove that every value is equal" in c["note"]
    assert "equal numbers do not prove that every value is equal" in R.markdown(rep)


def test_decisions_made_and_open_use_review_plans_ids(counted):
    rep = R.build(counted, demo.EXPORT, decided=[{"item": "key:CUSTOMERS", "review": "rejected", "reason": "C2 is twice"},
                                                 {"item": "rel:ORDERS.CUSTOMER_ID>CUSTOMERS", "review": "accepted"}])
    made = {x["id"]: x["review"] for x in rep["decisions"]["made"]}
    assert made == {"target": "accepted", "key:CUSTOMERS": "rejected", "rel:ORDERS.CUSTOMER_ID>CUSTOMERS": "accepted"}
    still = {x["id"] for x in rep["decisions"]["open"]}
    assert "key:ORDERS" in still and "key:CUSTOMERS" not in still
    assert "- key of CUSTOMERS: CUSTOMER_ID (Snowflake metadata): rejected (C2 is twice)" in R.markdown(rep)
    with pytest.raises(R.ReportInputError, match="not in this review"):
        R.build(counted, demo.EXPORT, decided=[{"item": "key:NOPE", "review": "accepted"}])


def test_what_was_built_from_verify_build_or_a_create_answer(counted):
    vb = {"summary": "2 items: 1 verified, 1 differs, 0 not checked.",
          "lines": [{"item": "sales_model", "kind": "semantic_model", "type": "SemanticModel", "state": "verified", "said": "x"},
                    {"item": "sales_ontology", "kind": "ontology", "type": "Ontology", "state": "differs", "said": "y"}]}
    rep = R.build(counted, demo.EXPORT, build_answer=vb)
    assert rep["built"]["state"] == "read back by verify_build" and [x["item"] for x in rep["built"]["items"]] == ["sales_model", "sales_ontology"]
    assert "| sales_ontology | Ontology | differs |" in R.markdown(rep)
    cr = {"already_built": [{"step": "semantic_model", "label": "Semantic model", "state": "already built", "name": "sales_model"}]}
    assert R.build(counted, demo.EXPORT, build_answer=cr)["built"]["items"][0]["state"] == "built, not read back"
    dry = R.build(counted, demo.EXPORT, build_answer={"dry_run": True, "would": "create"})
    assert dry["built"]["state"] == R.NOTHING_BUILT and "Nothing built: the answer given is a dry run." in R.markdown(dry)


def test_by_hand_and_what_krusgraph_does_not_do(counted):
    rep = R.build(counted, demo.EXPORT)
    assert any("V_ORDER_MARGIN" in x for x in rep["by_hand"]) and any("RLS" in x for x in rep["by_hand"])
    assert any("creates nothing in Fabric" in x for x in rep["not_done"])


# ------------------------------------------------------------------ same bytes ---------------------------------------

def test_same_input_same_bytes_from_a_folder_and_from_the_files_given(counted):
    a = R.dumps(R.build(counted, demo.EXPORT, date=DATE)) + R.markdown(R.build(counted, demo.EXPORT, date=DATE))
    b = R.dumps(R.build(demo.run(), demo.EXPORT, date=DATE)) + R.markdown(R.build(demo.run(), demo.EXPORT, date=DATE))
    assert hashlib.sha256(a.encode()).hexdigest() == hashlib.sha256(b.encode()).hexdigest()
    assert R.export_digest(demo.EXPORT) == R.export_digest(SNOW)
    assert R.export_digest(FIX / "databricks") != R.export_digest(SNOW)


def test_write_puts_both_files_in_the_folder(counted, tmp_path):
    rep = R.build(counted, demo.EXPORT, date=DATE)
    j, m = R.write(rep, tmp_path / "out")
    assert j.name == "krusgraph-migration.snowflake.sales.json" and m.name == "krusgraph-migration.snowflake.sales.md"
    assert json.loads(j.read_text(encoding="utf-8")) == json.loads(R.dumps(rep))
    assert m.read_text(encoding="utf-8") == R.markdown(rep)


# ------------------------------------------------------------------ the hosted tool ----------------------------------

def _compare_answer() -> dict:
    """migration_compare's answer on the synthetic landed tables (SQLite), as its JSON text parses."""
    src_con, src = demo._db(False)
    fab_con, fab = demo._db(True)
    try:
        dry = plan_migration(SNOW, "snowflake", "SALES", fabric_schema=demo.landed_schema())
        before = compare.run(src, compare.counting_sql(dry["spec"], "sqlite", demo.SCHEMA))
        out = mt.compare_answer(SNOW, "snowflake", before, demo.landed_schema(), fab, "SALES")
    finally:
        src_con.close()
        fab_con.close()
    return json.loads(json.dumps(out, default=str))


def test_hosted_migration_plan_with_report_answers_the_report():
    from fabric_backend import server
    got = json.loads(server.migration_plan(SNOW, "snowflake", "SALES", report={"date": DATE}))
    assert got["file_name"] == "krusgraph-migration.snowflake.sales.json" and got["report_file_name"].endswith(".md")
    assert got["report_json"]["format"] == R.FORMAT and got["report"].startswith("# Migration report: Snowflake schema SALES")
    assert got["report_json"]["comparison"] is None and got["report_json"]["built"]["state"] == R.NOTHING_BUILT
    again = server.migration_plan(SNOW, "snowflake", "SALES", report={"date": DATE})
    assert again == server.migration_plan(SNOW, "snowflake", "SALES", report={"date": DATE})
    plain = json.loads(server.migration_plan(SNOW, "snowflake", "SALES"))
    assert "report_json" not in plain and plain["dry_run"] is True and "candidates" in plain


def test_hosted_report_takes_migration_compares_answer():
    cmp = _compare_answer()
    assert cmp["differences"]
    got = mt.plan_answer(SNOW, "snowflake", "SALES", report={"date": DATE, "compare": cmp})
    c = got["report_json"]["comparison"]
    assert c["given"] and {t["table"]: t["rows_after"] for t in c["tables"]}["order_lines"] == "5"
    assert "| order_lines | 6 | 5 |" in got["report"]
    err = mt.plan_answer(SNOW, "snowflake", "SALES", report={"compare": {"error": "no access", "kind": "no_access"}})
    assert "Not counted: the compare answer was an error: no access." in err["report"]


@pytest.mark.parametrize("report, says", [
    ({"date": "27/12/2026"}, "YYYY-MM-DD"),
    ({"when": DATE}, "unknown field"),
    ({"decisions": {"item": "x"}}, "a list"),
    ({"decisions": [{"item": "key:NOPE", "review": "accepted"}]}, "not in this review"),
    ({"compare": {"verdict": "kept"}}, "no tables list"),
    ({"build": "built"}, "as an object"),
    ("not json", "give an object"),
])
def test_what_cannot_be_used_is_bad_input(report, says):
    from fabric_backend.infer import PlanInputError
    with pytest.raises(PlanInputError, match=says):
        mt.plan_answer(SNOW, "snowflake", "SALES", report=report)


def test_an_empty_report_argument_is_the_report_and_none_is_the_plan():
    assert "report_json" in mt.plan_answer(DBX, "databricks", report={})
    assert "report_json" in mt.plan_answer(DBX, "databricks", report=True)
    assert "report_json" not in mt.plan_answer(DBX, "databricks")


# ------------------------------------------------------------------ the CLI and the switch ----------------------------

def _cli(args: list[str], on: bool) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if not k.startswith("KRUSGRAPH_")} | {"PYTHONPATH": str(ROOT)}
    if on:
        env[mt.ENV] = "1"
    return subprocess.run([sys.executable, "-m", "fabric_backend.cli", *args], env=env, cwd=ROOT, capture_output=True, text=True)


def test_cli_writes_the_report_only_with_the_switch(tmp_path):
    off = _cli(["migrate", "--help"], on=False)
    assert off.returncode == 0 and "--migration-report" not in off.stdout
    on = _cli(["migrate", str(FIX / "snowflake"), "--source", "snowflake", "--schema", "SALES", "--migration-report", str(tmp_path), "--date", DATE], on=True)
    assert on.returncode == 0, on.stderr
    j = tmp_path / "krusgraph-migration.snowflake.sales.json"
    assert json.loads(j.read_text(encoding="utf-8"))["date"] == DATE
    assert (tmp_path / "krusgraph-migration.snowflake.sales.md").read_text(encoding="utf-8").startswith("# Migration report")
    bad = _cli(["migrate", str(FIX / "snowflake"), "--source", "snowflake", "--schema", "SALES", "--migration-report", str(tmp_path), "--date", "soon"], on=True)
    assert bad.returncode == 2 and "YYYY-MM-DD" in bad.stderr


def test_no_customer_names_and_no_claims_in_the_report(counted):
    md = R.markdown(R.build(counted, demo.EXPORT, date=DATE)).lower()
    for word in ("verified", "certified", "integrated with", "seamless", "partner", "guarantee"):
        assert word not in md, word


def test_with_migkeys1_on_the_report_reads_its_declared_status(monkeypatch):
    """KRUSGRAPH_MIGRATION_KEYS on (migrate/declared.py): the real declared_status, counted on the synthetic landed side."""
    from fabric_backend.migrate import declared as _declared
    monkeypatch.setenv(_declared.ENV, "1")
    out = demo.run()
    assert "declared_status" in out["report"]
    rep = R.build(out, demo.EXPORT, date=DATE)
    st = {x["id"]: (x["status"], x["counted"]) for x in rep["declared"]["keys"] + rep["declared"]["links"]}
    assert st["key:CUSTOMERS"][0] == "duplicates" and "duplicate" in st["key:CUSTOMERS"][1]
    assert st["key:ORDERS"][0] == "holds"
    assert st["rel:ORDERS.CUSTOMER_ID>CUSTOMERS"][0] == "orphans" and st["rel:ORDER_LINES.ORDER_ID>ORDERS"][0] == "orphans"
    assert st["rel:ORDER_LINES.PRODUCT_ID>PRODUCTS"][0] == "holds"
    d = rep["declared"]
    assert d["status_from"] == "declared_status in the plan's answer" and d["says"].startswith("Snowflake declared 4 keys")
    assert "CUSTOMERS" not in d["offered"]["keys"] and len(d["findings"]) == 3
    md = R.markdown(rep)
    assert "| key of CUSTOMERS: CUSTOMER_ID (PRIMARY KEY) | Snowflake metadata | duplicates | Fabric counted 1 duplicate" in md
    assert "Findings (declared, and the count disagrees):" in md
    assert R.dumps(rep) == R.dumps(R.build(demo.run(), demo.EXPORT, date=DATE))
    # hosted, nothing landed: each declared item is not counted, with MIGKEYS1's reason
    got = mt.plan_answer(SNOW, "snowflake", "SALES", report={"date": DATE})["report_json"]["declared"]
    assert {x["status"] for x in got["keys"] + got["links"]} == {R.NOT_COUNTED}
    assert all(x["counted"] == _declared.HOSTED_NOT_LANDED for x in got["keys"])
