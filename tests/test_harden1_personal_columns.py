"""HARDEN1, more columns are treated as personal data, and column notes are read per schema in a plan over several
schemas. Invented names, no network, no Fabric."""
from __future__ import annotations

import itertools
import json
import re
import sqlite3

import pytest

from fabric_backend import (answers, bank_files, bank_parse, combine, data_agent, gold, infer, multi_schema, packs_together, privacy,
                            record_match, sap_pack, semantic_view, server, sie4, sie_parse, views)
from fabric_backend.schema import Column, Schema, Table

INFO = dict(workspace_id="11111111-1111-1111-1111-111111111111", item_id="22222222-2222-2222-2222-222222222222",
            item_name="alpha_lh", item_kind="Lakehouse", schema="silver", sql_endpoint="x.example", sql_db="alpha_lh", schemas_enabled=True)
ADDED = {"sie4": [("sie_voucher", "TEXT"), ("sie_transaction", "TEXT")] + [(t.lower(), "COMPANY_ID") for t in sie_parse.TABLES],
         "bank_files": [("bank_counterparty", "ORG_NUMBER"), ("bank_transaction", "REMITTANCE_TEXT"), ("bank_entry", "ADDITIONAL_INFO")]}


@pytest.fixture
def files_on(monkeypatch):
    monkeypatch.setenv(sie4.SWITCH, "1")
    monkeypatch.setenv(bank_files.SWITCH, "1")


def _type(c: str) -> str:
    return "decimal" if "AMOUNT" in c else "varchar"


def _tables(module) -> Schema:
    return Schema.from_information_schema([("silver", t.lower(), c, _type(c), i) for t, cs in module.TABLES.items()
                                           for i, c in enumerate(cs, 1)], schema="silver")


def _output(sql: str) -> str:
    """What each SELECT of a statement outputs (the text before its FROM)."""
    return " ".join(re.findall(r"SELECT(.*?)\nFROM", sql, re.S))


# ------------------------------------------------------------------ the five fields -------------------------------

@pytest.mark.parametrize("module,pack", [(sie_parse, "sie4"), (bank_parse, "bank_files")])
def test_the_packs_name_the_added_columns(files_on, module, pack):
    got = privacy.personal_columns(_tables(module))
    for key in ADDED[pack]:
        assert got[key]["rule"] == ("P1" if key[1] in ("TEXT", "REMITTANCE_TEXT", "ADDITIONAL_INFO") else "P4"), key


@pytest.mark.parametrize("module", [sie_parse, bank_parse])
def test_without_the_switch_the_columns_are_read_as_before(monkeypatch, module):
    monkeypatch.delenv(sie4.SWITCH, raising=False)
    monkeypatch.delenv(bank_files.SWITCH, raising=False)
    got = privacy.personal_columns(_tables(module))
    assert not {k for v in ADDED.values() for k in v} & set(got) and privacy.quiet_keys(got) == set()


@pytest.mark.parametrize("module,pack", [(sie_parse, "sie4"), (bank_parse, "bank_files")])
def test_views_and_drafted_queries_do_not_output_them(files_on, module, pack):
    p = infer.plan(_tables(module))
    made = views.statements(p, "krusgraph")["views"]
    for v in made:
        for t, c in ADDED[pack]:
            assert not re.search(rf"\.\[{c}\]", _output(v["sql"])), (v["name"], c)
    said = {(o["table"], o["column"]) for o in gold.spec(p, INFO)["personal_data"]["omitted"]}
    kept = gold.spec(p, INFO)["personal_data"]["kept_for_joins"]
    assert all(o["column"] == "COMPANY_ID" for o in kept)             # a key column of the view: kept, and said
    if pack == "bank_files":
        assert set(ADDED[pack]) <= said
    for q in data_agent.fewshots(p, "silver", personal_data=data_agent.personal(p)):
        for _, c in ADDED[pack]:
            assert not re.search(rf"\[{c}\]", _output(q["query"])), q["query"]
    flagged = {(x["table"], x["column"]) for x in semantic_view.draft(p, INFO, "alpha")["personal_data"]["columns"]}
    assert set(ADDED[pack]) <= flagged


ASKED = [("total amount per sie_company", ["sie_transaction", "sie_company"]), ("total amount per COMPANY_ID", ["sie_transaction"]),
         ("list sie_vouchers", ["sie_voucher"]), ("total amount per sie_voucher", ["sie_transaction", "sie_voucher"]),
         ("list sie_transactions with sie_voucher TEXT", ["sie_transaction", "sie_voucher"]),
         ("number of sie_vouchers per sie_company", ["sie_voucher", "sie_company"])]


@pytest.mark.parametrize("question,tables", ASKED, ids=[q for q, _ in ASKED])
def test_a_drafted_query_groups_and_joins_on_the_number_without_returning_it(files_on, question, tables):
    p = infer.plan(_tables(sie_parse))
    a = answers.draft(p, question, tables)
    assert a["tsql"] and not re.search(r"\.\[(COMPANY_ID|TEXT)\]", _output(a["tsql"])), a["tsql"]
    assert "COMPANY_ID" in json.dumps(a["personal_data"])
    shown = answers.draft(p, question, tables, show_personal_data=True)
    assert "personal_data" not in shown
    if " per " in question:
        assert "[COMPANY_ID]" in a["tsql"].split("GROUP BY")[1] and any("is not returned" in x for x in a["assumptions"])
        assert "[COMPANY_ID]" in _output(shown["tsql"])


def test_the_bank_drafts_mask_and_leave_them_out():
    d = bank_files.demo()
    for t, c in ADDED["bank_files"]:
        assert {r[c] for r in d["tables"][t.upper()]} <= {None, bank_files.MASK}, (t, c)
    assert "ORG_NUMBER" not in " ".join(q["sql"] for q in bank_files.queries())
    assert "c.ORG_NUMBER" in " ".join(q["sql"] for q in bank_files.queries(show_personal_data=True))
    named = {(t.lower(), p["column"]): p["rule"] for t, x in _pack("bank_files").items() for p in x.get("personal", [])}
    assert named == {(t.lower(), c): r for t, cols in bank_files.PERSONAL.items() for c, r in cols.items()}


def _pack(name: str) -> dict:
    folder = {"bank_files": bank_files, "sie4": sie4}[name].DATA / "packs" / name / f"{name}.json"
    return {t["name"]: t for t in json.loads(folder.read_text(encoding="utf-8"))["tables"]}


def test_two_registers_match_on_the_number_and_the_examples_are_masked(files_on):
    """The counts are made on the values; the example keys are masked, for a key the pack names as for one a name rule does."""
    from fabric_backend.dialects import sqlite_sql
    numbers = ["012000-0005", "012000-0013", "012000-0021"]
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.execute("CREATE TABLE sie_company (COMPANY_ID TEXT)")
    con.execute("CREATE TABLE bank_counterparty (ORG_NUMBER TEXT)")
    con.executemany("INSERT INTO sie_company VALUES (?)", [(n,) for n in numbers[:2]])
    con.executemany("INSERT INTO bank_counterparty VALUES (?)", [(n.replace("-", ""),) for n in numbers])
    side = {"source": "x", "schema": "silver", "rules": ["N2"], "compare": {}}
    sides = [{**side, "label": "books", "table": "sie_company", "key": ["COMPANY_ID"]},
             {**side, "label": "bank", "table": "bank_counterparty", "key": ["ORG_NUMBER"]}]
    bound = [record_match.bind(s, x[s["table"]], s["table"], x) for s, x in zip(sides, (_tables(sie_parse), _tables(bank_parse)))]
    assert [list(b["personal"]) for b in bound] == [["COMPANY_ID"], ["ORG_NUMBER"]]
    out = record_match.match(bound, lambda sql: [dict(r) for r in con.execute(sqlite_sql(sql)).fetchall()])
    assert out["counts"]["pairs"][0]["counts"]["matched"] == 2
    text = json.dumps({k: v for k, v in out.items() if k != "queries"})
    assert out["personal_data"]["masked"] is True
    assert not any(n in text or n.replace("-", "") in text for n in numbers)


# ------------------------------------------------------------------ a plan over several schemas -------------------

def _pack_schema(name: str, schema: str) -> Schema:
    """A pack's own tables, with the columns its key, links and personal notes name."""
    p = sap_pack.load(name)
    s = Schema(schema=schema)
    cols = {t: [*x["key"], *(c["column"] for c in x.get("personal", []))] for t, x in p["tables"].items()}
    for r in p["relationships"]:
        cols[r["source"]] += r["source_cols"]
        cols[r["target"]] += r["target_cols"]
    for t, c in cols.items():
        s.tables[t] = Table(t, [Column(x, "nvarchar") for x in dict.fromkeys(c)], schema=schema)
    return s


ORDINARY = [p for p in packs_together.ungated_packs()]
PAIRS = list(itertools.permutations(ORDINARY, 2))


def _apart(a: Schema, b: Schema, name) -> set:
    return {(name(s.schema, t), c) for s in (a, b) for t, c in privacy.personal_columns(s)}


@pytest.mark.parametrize("a,b", PAIRS, ids=["+".join(x) for x in PAIRS])
def test_every_pair_of_packs_keeps_each_schemas_columns(a, b):
    left, right = _pack_schema(a, "one"), _pack_schema(b, "two")
    both = multi_schema.combine([left, right])
    apart = _apart(left, right, lambda s, t: f"{s}.{t}")
    got = privacy.personal_columns(both)
    assert apart and apart <= set(got)
    for t, c in apart:                                                # the same rule as when the schema is read alone
        part, own = t.split(".", 1)
        assert got[(t, c)]["rule"] == privacy.personal_columns(left if part == "one" else right)[(own, c)]["rule"], (t, c)
    one = sorted(apart)[0][0]
    assert {k for k in privacy.personal_columns(both, [one])} == {k for k in got if k[0] == one}
    flat = multi_schema.flatten(infer.plan(both))
    assert _apart(left, right, lambda s, t: f"{s}_{t}") <= set(privacy.personal_columns(flat.schema))


SAP = {"KNA1": ["MANDT", "KUNNR", "NAME1", "ORT01", "STRAS", "TELF1", "ADRNR"], "VBAK": ["MANDT", "VBELN", "KUNNR", "NETWR", "WAERK", "ERDAT"],
       "VBAP": ["MANDT", "VBELN", "POSNR", "MATNR", "NETWR", "WAERK"],
       "ADR6": ["CLIENT", "ADDRNUMBER", "PERSNUMBER", "DATE_FROM", "CONSNUMBER", "SMTP_ADDR"]}
CRM = {"Account": ["Id", "Name", "Phone", "BillingStreet"], "Contact": ["Id", "AccountId", "Name", "Email", "MobilePhone"],
       "Opportunity": ["Id", "AccountId", "Amount", "CloseDate"], "Lead": ["Id", "Name", "Email"], "Campaign": ["Id", "Name", "OwnerId"],
       "OpportunityLineItem": ["Id", "OpportunityId", "Quantity"], "User": ["Id", "Name", "Email"], "Case": ["Id", "AccountId", "Subject"]}
SAP_PERSONAL = {("KNA1", c) for c in ("NAME1", "ORT01", "STRAS", "TELF1")} | {("ADR6", "SMTP_ADDR")}


def _rows(name: str, tables: dict) -> list[tuple]:
    return [(name, t, c, "decimal" if c in ("NETWR", "Amount", "Quantity") else "date" if c in ("ERDAT", "CloseDate") else "nvarchar", i)
            for t, cs in tables.items() for i, c in enumerate(cs, 1)]


def _both() -> infer.Plan:
    return infer.plan(multi_schema.combine([Schema.from_information_schema(_rows("sap", SAP), schema="sap"),
                                            Schema.from_information_schema(_rows("crm", CRM), schema="crm")]))


def test_the_drafts_of_a_combined_plan_leave_them_out():
    p = _both()
    assert {(f"sap.{t}", c) for t, c in SAP_PERSONAL} <= set(privacy.personal_columns(p.schema))
    f = multi_schema.flatten(p)
    hidden = {(f"sap_{t}", c) for t, c in SAP_PERSONAL}
    made = views.statements(f, "krusgraph")
    assert made["views"] and all(not re.search(rf"\.\[{c}\]", _output(v["sql"])) for v in made["views"] for _, c in SAP_PERSONAL)
    g = gold.spec(f, {**INFO, "schema": "sap+crm"}, dimensions=True)
    assert ("sap_KNA1", "TELF1") in {(o["table"], o["column"]) for o in g["personal_data"]["omitted"]}
    assert not {(c["table"], c["column"]) for v in g["views"] for c in v["columns"]} & hidden
    a = answers.draft(p, "list sap.KNA1", ["sap.KNA1"])
    assert a["tsql"] and not any(f"[{c}]" in a["tsql"] for _, c in SAP_PERSONAL)
    assert ("sap_ADR6", "SMTP_ADDR") in data_agent.personal(f)
    assert {"name1", "ort01", "stras", "telf1"} <= combine._personal(p, "sap.KNA1")


@pytest.fixture
def source(monkeypatch):
    monkeypatch.setattr(server, "_headers", lambda ctx: {"Authorization": "Bearer test-only"})
    monkeypatch.setattr(server, "_workspace_id", lambda workspace, headers: workspace)
    monkeypatch.setattr(server.auth, "sql", lambda ctx: "sql-token")
    monkeypatch.setattr(server, "_resolve_source", lambda ws, src, headers: {
        "type": "Lakehouse", "id": "lh-1", "displayName": src, "sql_host": "x.example", "sql_db": src, "schemas_enabled": True})

    def execute(sql):
        if "INFORMATION_SCHEMA.COLUMNS" in sql:
            return [r for n, x in (("sap", SAP), ("crm", CRM)) if f"'{n}'" in sql for r in _rows(n, x)]
        return [{c: f"value of {c}" for c in SAP["KNA1"]}] if "KNA1" in sql and "SELECT" in sql and "COUNT" not in sql else []
    monkeypatch.setattr(server, "_execute_factory", lambda item, tok: execute)
    return execute


@pytest.mark.parametrize("schema,table", [("sap", "KNA1"), ("sap+crm", "sap.KNA1"), ("crm+sap", "sap.KNA1")])
def test_sample_rows_masks_the_same_columns_in_one_and_in_several_schemas(source, schema, table):
    out = json.loads(server.sample_rows("ws", "alpha_lh", table, schema=schema))
    assert {c for c, v in out["rows"][0].items() if v == privacy.MASK} == {"NAME1", "ORT01", "STRAS", "TELF1"}
    assert {x["column"] for x in out["personal_data"]["columns"]} == {"NAME1", "ORT01", "STRAS", "TELF1"}


def test_the_local_sample_rows_masks_them_too(source, monkeypatch):               # it reads one schema at a time
    from contextlib import nullcontext

    from fabric_backend import mcp_server
    monkeypatch.setattr(mcp_server, "_connection", lambda s: nullcontext(source))
    out = json.loads(mcp_server.sample_rows("KNA1", schema="sap"))
    assert {c for c, v in out["rows"][0].items() if v == privacy.MASK} == {"NAME1", "ORT01", "STRAS", "TELF1"}


def test_a_one_schema_plan_is_read_as_before():
    s = Schema.from_information_schema(_rows("sap", SAP), schema="sap")
    assert set(privacy.personal_columns(s)) == SAP_PERSONAL
