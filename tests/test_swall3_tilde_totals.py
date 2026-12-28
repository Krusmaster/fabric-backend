"""SWALL3: KRUSGRAPH_TRUE_TOTALS reads SAP columns written TABLE~FIELD (VBRK~VBTYP) as it reads their fields.

Before, the document category and the client were looked up by the exact name, so with such columns a credit memo was
added as plus and a test client's rows stayed in the totals. Found by the run with every switch on
(tests/test_tb3_tilde_names.py). Names only, invented rows, SQLite; no Fabric."""
from __future__ import annotations

import re
import sqlite3

import pytest

from fabric_backend import gold, gold_totals, semantic_model
from fabric_backend.infer import plan
from fabric_backend.schema import Schema

INFO = dict(workspace_id="w", item_id="l", item_name="lh", item_kind="Lakehouse", schema="sap", schemas_enabled=True)
TABLES = {"VBRK": ["MANDT", "VBELN", "VBTYP", "BUKRS", "WAERK", "NETWR"], "VBRP": ["MANDT", "VBELN", "POSNR", "MATNR", "NETWR"],
          "T001": ["MANDT", "BUKRS", "BUTXT"]}
ROWS = {"T001": [("100", "1000", "Alpha AB")],
        "VBRK": [("100", "1", "M", "1000", "XTS", 100), ("100", "2", "O", "1000", "XTS", 30), ("800", "3", "M", "1000", "XTS", 5000)],
        "VBRP": [("100", "1", "10", "A", 100), ("100", "2", "10", "A", 30), ("800", "3", "10", "A", 5000)]}


def _plan(tilde: bool):
    return plan(Schema.from_information_schema(
        [("sap", t, f"{t}~{c}" if tilde else c, "decimal" if c == "NETWR" else "nvarchar", i)
         for t, cols in TABLES.items() for i, c in enumerate(cols, 1)], schema="sap"))


def _bare(text: str) -> str:
    return re.sub(r"\b[A-Za-z0-9_]+~", "", text)


@pytest.fixture(autouse=True)
def switch(monkeypatch):
    monkeypatch.setenv(gold_totals.FLAG, "1")


@pytest.mark.parametrize("tilde", [False, True])
def test_a_credit_memo_is_minus_and_the_test_clients_rows_are_left_out(tilde):
    p = _plan(tilde)
    spec = gold.spec(p, INFO)
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.execute("ATTACH DATABASE ':memory:' AS silver")
    for t, rows in ROWS.items():
        con.execute(f"CREATE TABLE silver.[{t}] ({', '.join(f'[{c.name}]' for c in p.schema[t].columns)})")
        con.executemany(f"INSERT INTO silver.[{t}] VALUES ({', '.join('?' * len(rows[0]))})", rows)
    for v in spec["views"]:
        got = gold.run_select(v, spec, lambda sql: [dict(r) for r in con.execute(sql)])
        assert sum(r["NETWR_signed"] for r in got) == 70, v["fact"]
        assert not any("~" in c["as"] for c in v["columns"]) and not any("~" in f["name"] for f in v["filters"])
    assert {v["fact"] for v in spec["views"]} == {"VBRK", "VBRP"}


def test_the_drafts_are_the_same_but_for_the_columns_own_names():
    plain, tilde = _plan(False), _plan(True)
    assert _bare(gold.notebook_source(gold.spec(tilde, INFO))) == gold.notebook_source(gold.spec(plain, INFO))
    a, b = (semantic_model.draft(p, INFO, "m")["parts"] for p in (plain, tilde))
    assert {k: _bare(v) for k, v in b.items()} == a


def test_a_lines_document_is_found_by_the_field_too():
    """A schedule line without its order item is left out as before, and not kept as an ordinary missing link."""
    cols = {"VBAP": ["MANDT", "VBELN", "POSNR", "NETWR"], "VBEP": ["MANDT", "VBELN", "POSNR", "ETENR", "WMENG"]}
    for tilde in (False, True):
        p = plan(Schema.from_information_schema([("sap", t, f"{t}~{c}" if tilde else c, "nvarchar", i)
                                                 for t, cs in cols.items() for i, c in enumerate(cs, 1)], schema="sap"))
        assert gold_totals.documents(p, "VBEP") == ["VBAP"] and gold_totals.documents(p, "VBAP") == []
        assert [gold_totals.keeps(p, r) for r in p.relationships] == [False]


SALES = {"VBAK": ["MANDT", "VBELN", "VBTYP", "WAERK", "NETWR"], "VBAP": ["MANDT", "VBELN", "POSNR", "MATNR", "NETWR"], "T001": TABLES["T001"]}
ORDERS = {"T001": ROWS["T001"], "VBAK": [("100", "1", "C", "XTS", 100), ("100", "2", "K", "XTS", 30), ("800", "3", "C", "XTS", 5000)],
          "VBAP": ROWS["VBRP"]}


@pytest.mark.parametrize("tables, rows", [(TABLES, ROWS), (SALES, ORDERS)], ids=["billing", "sales"])
def test_the_other_drafts_read_the_same_rows_and_signs(tables, rows):
    """DRAFTSUM1's drafts (Databricks, Snowflake, dbt, views) read a fact through draft_totals.source_sql: the signed column
    has the name the rest of the draft uses, and the total is the same."""
    from fabric_backend import dbt, draft_totals, evidence
    q = lambda n: '"' + n + '"'
    made = []
    for tilde in (False, True):
        p = plan(Schema.from_information_schema([("sap", t, f"{t}~{c}" if tilde else c, "decimal" if c == "NETWR" else "nvarchar", i)
                                                 for t, cs in tables.items() for i, c in enumerate(cs, 1)], schema="sap"))
        con = sqlite3.connect(":memory:")
        for t, rs in rows.items():
            con.execute(f"CREATE TABLE {t} ({', '.join(q(c.name) for c in p.schema[t].columns)})")
            con.executemany(f"INSERT INTO {t} VALUES ({', '.join('?' * len(rs[0]))})", rs)
        for t in tables:
            if t != "T001":
                got = draft_totals.source_sql(p, t, q, q)
                assert [n for n, _ in draft_totals.live_columns(p, t)] == list(got["signed"].values()) == ["NETWR_signed"]
                assert con.execute(f"SELECT SUM(NETWR_signed) FROM ({got['sql']})").fetchone() == (70,), t
        v = evidence.validate(p, _Counts(con), max_items=400)
        marts = "\n".join(x for k, x in dbt.project(p, "data", "sap", validation=v)["files"].items() if "/fct_" in k and k.endswith(".sql"))
        names = set(re.findall(r"\w*netwr\w*", marts.lower()))
        assert any(n.endswith("netwr_signed") for n in names) and not any(re.search(r"netwr[^_\W]", n) for n in names), names


class _Counts:
    """evidence.validate's counts on the SQLite rows."""
    def __init__(self, con):
        self.con = con

    def __call__(self, sql):
        from fabric_backend.dialects import sqlite_sql
        cur = self.con.execute(sqlite_sql(sql).replace("sap.", "").replace('"sap".', "").replace("[sap].", ""))
        return [dict(zip([d[0] for d in cur.description], r)) for r in cur.fetchall()]
