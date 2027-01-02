"""SAPMIG1 (2 January 2027): a move from SAP ERP to SAP S/4HANA seen from the tables in Fabric, behind KRUSGRAPH_SAP_MOVE
(fabric_backend/sap_move.py). The mapping file names a section of SAP's Simplification List on every row; the comparison
counts per company code, year and currency and never adds two currencies or two units; with the switch off the three
tools answer byte for byte as before; and no answer says that a move is right or finished. Invented rows in SQLite, no
network, no Fabric, no SAP system."""
from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path

import pytest

from fabric_backend import multi_schema, sap_bw, sap_move as M, sap_move_demo as D
from fabric_backend.dialects import sqlite_sql
from fabric_backend.infer import plan
from fabric_backend.schema import Schema

ROOT = Path(__file__).resolve().parents[1]
VERDICT = re.compile(r"\b(correct|correctly|complete|completed|successful|succeeded|passed|verified|validated|certified)\b", re.I)


@pytest.fixture(autouse=True)
def switch_off(monkeypatch):
    monkeypatch.delenv(M.FLAG, raising=False)


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv(M.FLAG, "1")


@pytest.fixture
def demo():
    schema, execute, close = D.database()
    yield plan(schema, execute=execute), execute
    close()


def _db(tables: dict[str, dict[str, tuple[dict, list]]]):
    """(plan, execute) over invented schemas: {schema: {table: ({column: type}, rows)}}."""
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    parts = []
    for schema, tabs in tables.items():
        con.execute(f"ATTACH DATABASE ':memory:' AS [{schema}]")
        info = []
        for t, (cols, rows) in tabs.items():
            con.execute(f"CREATE TABLE [{schema}].[{t}] ({', '.join(f'[{c}]' for c in cols)})")
            con.executemany(f"INSERT INTO [{schema}].[{t}] VALUES ({', '.join('?' * len(cols))})", rows)
            info += [(schema, t, c, k, i) for i, (c, k) in enumerate(cols.items(), 1)]
        parts.append(Schema.from_information_schema(info, schema=schema))
    execute = lambda sql: [dict(r) for r in con.execute(sqlite_sql(sql))]
    schema = multi_schema.combine(parts) if len(parts) > 1 else parts[0]
    return plan(schema, execute=execute), execute


# ------------------------------------------------------------------------------------------------ the mapping file
def test_every_row_of_the_mapping_names_a_kind_and_a_section_of_saps_list():
    m = M.mapping()
    assert m["status"] == "documented" and len(m["rows"]) == 18 and len({r["id"] for r in m["rows"]}) == 18
    assert set(m["kinds"]) == {"same", "renamed", "merged", "split", "gone", "now a view", "changed meaning"}
    assert {r["kind"] for r in m["rows"]} == set(m["kinds"])                       # each kind is used
    for r in m["rows"]:
        assert r["kind"] in m["kinds"] and r["what"] and r["plan"] and r["reports"], r["id"]
        assert r["sources"] and all(s in m["sources"] for s in r["sources"]), r["id"]
        for c in r.get("columns", []):
            assert c["kind"] in m["kinds"] and (c["old"] or c["new"]) and c["what"], (r["id"], c)
    for s in m["sources"].values():
        assert s["url"].startswith("https://help.sap.com/doc/") and s["fetched"] == "2027-01-02"
        assert re.search(r"section \d+\.\d+ S4TWL", s["title"]) and s["sap_note"].isdigit() and s["page"] > 0
    assert len(m["sources"]) == 11


def test_the_mapping_file_is_in_the_package():
    assert '"sap_move_data/*.json"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")


@pytest.mark.parametrize("value, want", [("1", True), ("true", True), ("Yes", True), ("on", True), ("0", False), ("", False), ("no", False)])
def test_the_switch_reads_the_usual_words(monkeypatch, value, want):
    monkeypatch.setenv(M.FLAG, value)
    assert M.on() is want and sap_bw.on() is want


# ------------------------------------------------------------------------------------------------ off, and other plans
def test_off_nothing_is_added(demo):
    p, execute = demo
    assert M.draft(p) is None and M.section(p, execute) is None and sap_bw.draft(p) is None and sap_bw.section(p, execute) is None
    assert M.reports([{"table": "ecc.BSIS", "kind": "report", "object": "r", "via": "m", "certain": True}]) is None
    out = {"summary": "x"}
    assert M.with_draft(out, p) is out


def test_on_a_plan_of_one_schema_gets_nothing(on):
    p, execute = _db({"ecc": {"BKPF": D.tables()["ecc"]["BKPF"]}})
    assert M.draft(p) is None and M.section(p, execute) is None
    out = {"summary": "x"}
    assert M.with_draft(out, p) == out
    three, _ = _db({"a": {"BKPF": D.tables()["ecc"]["BKPF"]}, "b": {"BKPF": D.tables()["s4"]["BKPF"]}, "c": {"T001": D.tables()["s4"]["T001"]}})
    assert M.draft(three) is None                                                   # old and new are two schemas, not three


# ------------------------------------------------------------------------------------------------ the mapping, applied
def test_the_mapping_on_the_invented_company(on, demo):
    p, _ = demo
    d = M.draft(p)
    rows = {r["id"]: r for r in d["rows"]}
    assert (d["old_schema"], d["new_schema"]) == ("ecc", "s4")
    assert rows["pricing_result"]["found"] == {"old": ["ecc.KONV"], "new": ["s4.PRCD_ELEMENTS"]} and rows["pricing_result"]["kind"] == "renamed"
    assert rows["material_documents"]["found"] == {"old": ["ecc.MKPF", "ecc.MSEG"], "new": ["s4.MATDOC"]}
    assert rows["sd_header_status"]["found"] == {"old": ["ecc.VBUK"], "new": ["s4.VBAK"]} and rows["sd_header_status"]["kind"] == "split"
    assert rows["fi_index_and_totals"]["state"] == "in the old schema only, as SAP describes"
    assert rows["fi_line_items"]["found"] == {"old": ["ecc.BSEG"], "new": ["s4.ACDOCA"]}
    gone = {c["old"]: c["found"] for c in rows["pricing_result"]["columns"]}
    assert gone["KONV.STUFE"] == {"old": ["ecc.KONV.STUFE"]} and gone["KONV.KOLNR3"]["old"] == ["ecc.KONV.KOLNR3"]
    for r in d["rows"]:
        assert r["sources"] and all(s["url"].startswith("https://help.sap.com/") and s["fetched"] for s in r["sources"])
    assert d["rows_not_in_your_schemas"]["count"] == 18 - len(d["rows"]) == len(d["rows_not_in_your_schemas"]["ids"])
    assert {x["row"] for x in d["plan"]["links_to_rework"]} == {"fi_index_and_totals"} and len(d["plan"]["links_to_rework"]) == 3
    assert d["plan"]["filters_to_check"] == ["ecc.VBAK.VBTYP"]
    assert d["same_name_tables"] == [{"table": "VBAK", "only_in_old": [], "only_in_new": ["GBSTK"], "type_differs": []}]


def test_custom_tables_and_fields_are_listed_for_a_person_never_mapped(on, demo):
    p, _ = demo
    c = M.draft(p)["custom"]
    assert [(x["schema"], x["table"], x["in_the_other_schema"]) for x in c["tables"]] == [("ecc", "ecc.ZPRICELIST", False)]
    got = {f"{x['table']}.{x['column']}": x["found_in_the_other_schema"] for x in c["columns"]}
    assert got == D.EXPECTED["custom_columns"]
    assert "need a person" in c["note"]
    assert not any(x["column"] == "ZAEHK" for x in c["columns"])                    # SAP's own key field of KONV starts with Z


def test_the_order_of_the_schemas_decides_and_a_reversed_order_is_said(on):
    t = D.tables()
    p, _ = _db({"s4": t["s4"], "ecc": t["ecc"]})
    d = M.draft(p)
    assert (d["old_schema"], d["new_schema"]) == ("s4", "ecc")
    assert "name the schemas the other way round" in d["decisions"][0]
    right, _ = _db({"ecc": t["ecc"], "s4": t["s4"]})
    assert "other way round" not in M.draft(right)["decisions"][0]


def test_a_view_name_found_in_the_new_schema_is_pointed_out(on):
    t = D.tables()
    p, _ = _db({"ecc": {"BSIS": t["ecc"]["BSIS"]}, "s4": {"BSIS": t["ecc"]["BSIS"], "ACDOCA": t["s4"]["ACDOCA"]}})
    row = next(r for r in M.draft(p)["rows"] if r["id"] == "fi_index_and_totals")
    assert row["found"]["old_name_in_new"] == ["s4.BSIS"] and "backup table" in row["state"]


# ------------------------------------------------------------------------------------------------ the comparison
def _states(check: dict) -> dict:
    return check["states"]


def test_the_comparison_finds_what_was_planted(on, demo):
    p, execute = demo
    s = M.section(p, execute)
    by = {c["check"] + ("." + c["table"] if c.get("table") else ""): c for c in s["checks"]}
    assert _states(by["documents"]) == D.EXPECTED["documents"]
    ledgers = {x["ledger"]: x for x in by["ledger_lines"]["ledgers"]}
    assert set(ledgers) == {"0L", "2L"}
    for x in ledgers.values():                                                      # each ledger on its own, never the sum of both
        assert x["states"] == D.EXPECTED["ledger_lines_per_ledger"]
    rows = {(r["company_code"], r["year"]): r for r in ledgers["0L"]["rows"]}
    assert rows[("1000", "2024")]["state"] == "only in old" and rows[("1000", "2024")]["new"] is None
    assert rows[("1000", "2027")]["state"] == "only in new" and rows[("1000", "2027")]["currency"] == "SEK"
    assert rows[("2000", "2025")]["state"] == "differs by rounding size" and rows[("2000", "2025")]["currency"] == "EUR"
    assert rows[("2000", "2026")]["state"] == "differs" and (rows[("2000", "2026")]["old"]["documents"], rows[("2000", "2026")]["new"]["documents"]) == ("6", "5")
    split = rows[("1000", "2026")]                                                   # a line split in two: lines differ, documents and totals agree
    assert split["state"] == "equal" and (split["old"]["rows"], split["new"]["rows"]) == (16, 17)
    assert float(split["old"]["signed_total"]) == 0 == float(split["new"]["signed_total"])
    assert "several_ledgers" in by["ledger_lines"] and any("Which ledger" in x for x in s["decisions"])
    assert _states(by["material_documents"]) == D.EXPECTED["material_documents"]
    assert {r["unit"] for r in by["material_documents"]["rows"]} == {"ST", "KG"}      # one group per unit
    assert "RECORD_TYPE" in by["material_documents"]["sql"]["new"] and "MDOC" in by["material_documents"]["sql"]["new"]
    assert _states(by["conditions"]) == D.EXPECTED["conditions"]
    assert {"same_tables.KNA1", "same_tables.T001", "same_tables.VBAK"} <= set(by)
    assert by["same_tables.VBAK"]["grouped_by"] == ["currency"] and {r["currency"] for r in by["same_tables.VBAK"]["rows"]} == {"SEK", "EUR"}
    assert s["may_differ_for_a_good_reason"] == M.MAY_DIFFER and len(M.MAY_DIFFER) == 5
    assert any("only in the old schema" in x for x in s["decisions"]) and any("cut-over day" in x for x in s["decisions"])
    for c in s["checks"]:
        assert c["rules"] and c["sql"]
        for sql in c["sql"].values():
            assert sql.lstrip().upper().startswith("SELECT") and "GROUP BY" in sql.upper() or "COUNT" in sql.upper()


def test_the_demo_numbers_are_what_its_own_sql_counts():
    f = D.facts()
    n = f["numbers"]
    assert (n["documents_old"], n["documents_new"]) == (29, 26) and (n["lines_old"], n["lines_new_one_ledger"], n["lines_new_all_ledgers"]) == (58, 53, 106)
    assert n["debit_1000_2026_old"] == n["debit_1000_2026_new_one_ledger"] and n["debit_1000_2026_new_all_ledgers"] == 2 * n["debit_1000_2026_old"]
    assert n["plain_sum_old_unsigned_1000_2026"] == 2 * n["debit_1000_2026_old"]
    assert (n["matdoc_rows"], n["mseg_rows"], n["matdoc_document_lines"]) == (5, 4, 4)
    assert f["mapping"]["custom_tables"] == D.EXPECTED["custom_tables"] and f["label"].startswith("synthetic")
    assert f["comparison"]["checks"]["documents"] == D.EXPECTED["documents"]


def test_the_demo_changes_no_environment(monkeypatch):
    import os
    monkeypatch.setenv(M.FLAG, "0")
    before = dict(os.environ)
    D.facts()
    assert dict(os.environ) == before


def test_two_currencies_in_one_group_are_never_added(on):
    ac = {"RCLNT": "varchar", "RLDNR": "varchar", "RBUKRS": "varchar", "GJAHR": "int", "BELNR": "varchar", "DOCLN": "varchar", "HSL": "decimal", "RHCUR": "varchar"}
    bs = {"MANDT": "varchar", "BUKRS": "varchar", "BELNR": "varchar", "GJAHR": "int", "BUZEI": "varchar", "SHKZG": "varchar", "DMBTR": "decimal"}
    p, execute = _db({"old": {"BSEG": (bs, [("1", "1000", "1", 2026, "1", "S", 10.0), ("1", "1000", "1", 2026, "2", "H", 10.0)])},
                      "new": {"ACDOCA": (ac, [("1", "0L", "1000", 2026, "1", "1", 10.0, "SEK"), ("1", "0L", "1000", 2026, "1", "2", -10.0, "EUR")])}})
    c = next(x for x in M.section(p, execute)["checks"] if x["check"] == "ledger_lines")
    row = c["ledgers"][0]["rows"][0]
    assert row["new"] == {"rows": 2, "documents": None, "signed_total": None, "absolute_total": None}
    assert row["currency"] == "EUR, SEK" and row["state"] == "differs" and "not added" in c["several_currencies"]


def test_rows_without_a_document_number_are_left_out_of_the_ledger_side(on):
    ac = {"RLDNR": "varchar", "RBUKRS": "varchar", "GJAHR": "int", "BELNR": "varchar", "HSL": "decimal", "RHCUR": "varchar"}
    bs = {"BUKRS": "varchar", "BELNR": "varchar", "GJAHR": "int", "SHKZG": "varchar", "DMBTR": "decimal"}
    p, execute = _db({"old": {"BSEG": (bs, [("1000", "1", 2026, "S", 10.0)])},
                      "new": {"ACDOCA": (ac, [("0L", "1000", 2026, "1", 10.0, "SEK"), ("0L", "1000", 2026, "", 99.0, "SEK")])}})
    c = next(x for x in M.section(p, execute)["checks"] if x["check"] == "ledger_lines")
    assert c["ledgers"][0]["states"] == {"equal": 1} and "left out" in c["rules"]["new"]


def test_a_missing_column_or_a_failing_count_is_said_and_hides_no_other_check(on):
    t = D.tables()
    p, execute = _db({"old": {"BSEG": ({"BUKRS": "varchar", "BELNR": "varchar"}, []), "BKPF": t["ecc"]["BKPF"]},
                      "new": {"ACDOCA": t["s4"]["ACDOCA"], "BKPF": t["s4"]["BKPF"]}})

    def broken(sql):
        if "BKPF" in sql:
            raise RuntimeError("the endpoint went away")
        return execute(sql)
    s = M.section(p, broken)
    by = {c["check"]: c for c in s["checks"]}
    assert "DMBTR" in by["ledger_lines"]["not_compared"] and "GJAHR" in by["ledger_lines"]["not_compared"]
    assert by["documents"]["not_compared"] and "states" not in by["documents"]


def test_what_does_not_fit_is_counted_and_named_never_dropped_silently(on, monkeypatch):
    monkeypatch.setattr(M, "MAX_ROWS", 2)
    monkeypatch.setattr(M, "MAX_TABLES", 1)
    p, execute = _db(D.tables())
    s = M.section(p, execute)
    docs = next(c for c in s["checks"] if c["check"] == "documents")
    assert len(docs["rows"]) == 2 and docs["groups"] == 6 and docs["left_out"].startswith("4 group(s) not shown, of which 1 not equal")
    assert all(r["state"] != "equal" for r in docs["rows"])                          # what differs is shown first
    assert s["tables_left_out"] == ["T001", "VBAK"] and any("were not compared" in x for x in s["decisions"])
    only = M.section(p, execute, keep={"ecc.VBAK"})
    assert [c["table"] for c in only["checks"] if c["check"] == "same_tables"] == ["VBAK"]


def test_no_answer_says_that_a_move_is_right_or_finished(on, demo):
    p, execute = demo
    edges = [{"table": "ecc.BSIS", "kind": "SemanticModel", "object": "Finance", "via": "partition", "certain": True}]
    for answer in (M.draft(p), M.section(p, execute), M.reports(edges)):
        text = json.dumps({k: v for k, v in answer.items() if k != "sql"}, default=str)
        assert not VERDICT.search(re.sub(r'"sql": \{[^}]*\}', "", text)), VERDICT.search(text)
        assert answer["never"] == M.NOT_A_VERDICT and "do not show that a move is right or finished" in answer["never"]
    assert "does not move the SAP system" in M.WHAT
    same = _db({"a": {"BKPF": D.tables()["ecc"]["BKPF"]}, "b": {"BKPF": D.tables()["ecc"]["BKPF"]}})
    s = M.section(*same)
    assert s["summary"] == "groups compared: equal 5" and s["never"] == M.NOT_A_VERDICT and not VERDICT.search(json.dumps(s["decisions"]))


def test_schemas_with_nothing_in_common_say_so(on):
    p, execute = _db({"a": {"ZFOO": ({"ID": "int"}, [(1,)])}, "b": {"ZBAR": ({"ID": "int"}, [(1,)])}})
    s = M.section(p, execute)
    assert s["checks"] == [] and "No table of the old schema" in s["note"]


# ------------------------------------------------------------------------------------------------ the reports
def test_lineage_edges_on_changed_tables_are_named_with_what_the_table_became(on):
    edges = [{"table": "ecc.KONV", "kind": "SemanticModel", "object": "Sales", "via": "partition KONV", "certain": True},
             {"table": "ecc.KONV", "kind": "Report", "object": "Margins", "via": "Sales", "certain": False},
             {"table": "bronze.sap_BSEG", "kind": "SemanticModel", "object": "Finance", "via": "partition", "certain": True},
             {"table": "ecc.KNA1", "kind": "SemanticModel", "object": "Sales", "via": "partition", "certain": True},
             {"table": "ecc.orders", "kind": "SemanticModel", "object": "Shop", "via": "partition", "certain": True}]
    r = M.reports(edges)
    by = {t["table"]: t for t in r["tables"]}
    assert set(by) == {"ecc.KONV", "bronze.sap_BSEG"}                                # KNA1 stays, orders is no SAP table of the mapping
    assert by["ecc.KONV"]["becomes"] == ["PRCD_ELEMENTS"] and [x["object"] for x in by["ecc.KONV"]["read_by"]] == ["Sales", "Margins"]
    assert by["bronze.sap_BSEG"]["kind"] == "changed meaning" and "by a person" in r["what"]
    assert M.reports(edges[3:]) is None and M.reports([]) is None


# ------------------------------------------------------------------------------------------------ the tools
@pytest.fixture
def tools(monkeypatch):
    pytest.importorskip("mcp.server.mcpserver")
    from fabric_backend import server
    schema, execute, close = D.database()
    monkeypatch.setattr(server, "_headers", lambda ctx: {"Authorization": "Bearer test-only"})
    monkeypatch.setattr(server, "_workspace_id", lambda workspace, headers: "ws-1")
    monkeypatch.setattr(server.auth, "sql", lambda ctx: "sql-token")
    monkeypatch.setattr(server.auth, "fabric", lambda ctx: "fabric-token")
    monkeypatch.setattr(server, "_resolve_source", lambda ws, s, headers: {
        "type": "Lakehouse", "id": "lh-1", "displayName": s, "sql_host": "x.datawarehouse.fabric.microsoft.com", "sql_db": s})
    monkeypatch.setattr(server, "_execute_factory", lambda item, tok: execute)
    monkeypatch.setattr(server, "_table_gap_of", lambda *a, **k: None)
    monkeypatch.setattr(Schema, "from_sql", classmethod(lambda cls, execute, schema="dbo", with_keys=True: execute.parts[schema]))
    yield server, execute
    close()


def test_off_the_tools_answer_byte_for_byte_as_before_and_on_they_only_add(tools, monkeypatch):
    server, execute = tools
    off_draft = server.sap_pack_draft("demo", "lh", schema="ecc+s4")
    off_check = server.validate_plan("demo", "lh", schema="ecc+s4")
    with monkeypatch.context() as gone:                                              # the hooks taken out: the answers before this round
        gone.setattr(M, "with_draft", lambda out, plan: out)
        gone.setattr(M, "section", lambda *a, **k: None)
        gone.setattr(sap_bw, "section", lambda *a, **k: None)
        assert off_draft == server.sap_pack_draft("demo", "lh", schema="ecc+s4")
        assert off_check == server.validate_plan("demo", "lh", schema="ecc+s4")
    assert "sap_move" not in off_draft and "sap_move" not in off_check and "sap_bw" not in off_draft
    asked_off = len(execute.seen)
    monkeypatch.setenv(M.FLAG, "1")
    on_draft, on_check = json.loads(server.sap_pack_draft("demo", "lh", schema="ecc+s4")), json.loads(server.validate_plan("demo", "lh", schema="ecc+s4"))
    assert list(on_draft)[0] == "sap_move" and on_draft["sap_move"]["old_schema"] == "ecc"
    assert {k: v for k, v in on_draft.items() if k != "sap_move"} == json.loads(off_draft)
    assert on_check["sap_move"]["summary"].startswith("groups compared: equal 15, differs 3")
    rest = {k: v for k, v in on_check.items() if k != "sap_move"}
    assert set(rest) == set(json.loads(off_check))
    one = server.sap_pack_draft("demo", "lh", schema="ecc")                           # one schema: nothing added, switch on or not
    monkeypatch.delenv(M.FLAG)
    assert one == server.sap_pack_draft("demo", "lh", schema="ecc")
    assert asked_off > 0


def test_the_switch_is_in_the_operator_pages():
    for name in ("docs/OPERATIONS.md", "docs/SWITCHES.md"):
        assert f"| `{M.FLAG}` |" in (ROOT / name).read_text(encoding="utf-8"), name
    assert "SAPMIG1 (2 January 2027" in (ROOT / "docs" / "LIVE-TEST.md").read_text(encoding="utf-8")
