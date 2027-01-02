"""SAPMIG1 (2 January 2027): tables that landed from SAP BW, recognised by SAP's documented table names
(fabric_backend/sap_bw.py, behind KRUSGRAPH_SAP_MOVE). Names only: what a table is, which tables belong together, and the
traps their combination makes possible, each with the page of SAP Help Portal it was read on. No link is put in the plan
from a name. Invented names and rows, no network, no SAP BW system."""
from __future__ import annotations

import json
import sqlite3

import pytest

from fabric_backend import sap_bw as B, sap_move
from fabric_backend.dialects import sqlite_sql
from fabric_backend.infer import plan
from fabric_backend.schema import Schema


@pytest.fixture(autouse=True)
def switch_off(monkeypatch):
    monkeypatch.delenv(B.FLAG, raising=False)


@pytest.mark.parametrize("name, family, obj, part", [
    ("/BIC/FZSALES", "InfoCube", "ZSALES", "F fact table"),
    ("/BI0/ESALES", "InfoCube", "SALES", "E fact table"),
    ("BIC_DZSALESP", "InfoCube", "ZSALES", "dimension table P"),
    ("BIC_DZSALES1", "InfoCube", "ZSALES", "dimension table 1"),
    ("/BIC/AZORDERS00", "DataStore object (standard)", "ZORDERS", "active data"),
    ("/BIC/AZORDERS40", "DataStore object (standard)", "ZORDERS", "activation queue"),
    ("bic_azorders1", "DataStore object (advanced)", "ZORDERS", "inbound table"),
    ("_BIC_AZORDERS2", "DataStore object (advanced)", "ZORDERS", "active data"),
    ("bronze.sap_bic_azorders3", "DataStore object (advanced)", "ZORDERS", "change log"),
    ("/BI0/PCUSTOMER", "characteristic", "CUSTOMER", "attributes"),
    ("/BI0/QCUSTOMER", "characteristic", "CUSTOMER", "time-dependent attributes"),
    ("/BI0/TCUSTOMER", "characteristic", "CUSTOMER", "texts"),
    ("/BI0/SCUSTOMER", "characteristic", "CUSTOMER", "SID table"),
    ("/BI0/XCUSTOMER", "characteristic", "CUSTOMER", "navigation attributes (SIDs)"),
    ("/BI0/YCUSTOMER", "characteristic", "CUSTOMER", "time-dependent navigation attributes (SIDs)"),
    ("/BIC/HZREGION", "characteristic", "ZREGION", "hierarchy table"),
    ("/BI0/B0000123000", "change data", "0000123000", "change data table"),
])
def test_a_name_says_which_object_and_which_part(name, family, obj, part):
    r = B.recognise(name)
    assert (r["family"], r["object"], r["part"]) == (family, obj, part)
    assert r["namespace"] in ("/BIC/", "/BI0/") and r["owner"] == ("SAP's own object" if r["namespace"] == "/BI0/" else "the customer's object")


@pytest.mark.parametrize("name", ["VBAK", "orders", "BIC", "/BIC/", "/XYZ/FSALES", "BICYCLES", "bic_", "sap_VBAK", "/BIC/W1", "dbo.customers"])
def test_other_names_are_left_alone(name):
    assert B.recognise(name) is None


def _titles(names):
    return {o["object"]: [t["title"] for t in o["traps"]] for o in B.objects(names)}


def test_a_trap_is_named_only_when_the_tables_that_make_it_possible_are_there():
    assert _titles(["BIC_FSALES", "BIC_ESALES"])["SALES"] == ["Two fact tables, one cube", "The same data under several requests"]
    assert _titles(["BIC_ESALES"])["SALES"] == ["Only one of the two fact tables landed"]
    assert _titles(["BIC_AORD2"])["ORD"] == []
    assert _titles(["BIC_AORD2", "BIC_AORD3"])["ORD"] == ["Change log added to active data", "Before and after images"]
    assert _titles(["BIC_AORD1", "BIC_AORD2"])["ORD"] == ["Inbound table and active data"]
    assert _titles(["BIC_AORD00", "BIC_AORD40"])["ORD"] == ["Rows not yet activated"]
    assert _titles(["BI0_PCUSTOMER"])["CUSTOMER"] == []
    assert _titles(["BI0_PCUSTOMER", "BI0_QCUSTOMER", "BI0_SCUSTOMER"])["CUSTOMER"] == ["A SID used as if it were the key", "Time dependence"]
    assert _titles(["BI0_PCUSTOMER", "BI0_MCUSTOMER"])["CUSTOMER"] == ["A view next to its tables"]
    assert "A dimension key is not a business key" in _titles(["BIC_FSALES", "BIC_DSALES1"])["SALES"]


def test_every_statement_names_a_page_of_sap_help_portal():
    for s in B.SOURCES.values():
        assert s["url"].startswith("https://help.sap.com/docs/") and s["url"].endswith(".html") and s["title"]
    names = ["BIC_FSALES", "BIC_ESALES", "BIC_DSALESP", "BIC_AORD1", "BIC_AORD2", "BIC_AORD3", "BIC_AOLD00", "BIC_AOLD40", "BI0_QCUSTOMER",
             "BI0_SCUSTOMER", "BI0_MCUSTOMER", "BI0_PCUSTOMER", "BI0_B0000123000"]
    used = set()
    for o in B.objects(names):
        assert o["sources"] and o["how_they_belong_together"]
        for t in o["traps"]:
            assert t["sources"] and all(s["fetched"] == "2027-01-02" for s in t["sources"])
            used |= {s["url"] for s in t["sources"]}
        used |= {s["url"] for s in o["sources"]}
    assert used == {s["url"] for s in B.SOURCES.values()}                            # no page is listed that nothing rests on


def _db(tables: dict[str, tuple[dict, list]]):
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.execute("ATTACH DATABASE ':memory:' AS [bw]")
    info = []
    for t, (cols, rows) in tables.items():
        con.execute(f"CREATE TABLE [bw].[{t}] ({', '.join(f'[{c}]' for c in cols)})")
        con.executemany(f"INSERT INTO [bw].[{t}] VALUES ({', '.join('?' * len(cols))})", rows)
        info += [("bw", t, c, k, i) for i, (c, k) in enumerate(cols.items(), 1)]
    execute = lambda sql: [dict(r) for r in con.execute(sqlite_sql(sql))]
    return plan(Schema.from_information_schema(info, schema="bw"), execute=execute), execute


_LOG = ({"REQTSN": "varchar", "DATAPAKID": "int", "RECORD": "int", "RECORDMODE": "varchar", "ORDER_ID": "varchar", "AMOUNT": "decimal"},
        [("r1", 1, 1, "", "A", 10.0), ("r2", 1, 1, "X", "A", -10.0), ("r2", 1, 2, " ", "A", 12.0), ("r3", 1, 1, "D", "B", 0.0), ("r3", 1, 2, "R", "C", -5.0),
         ("r3", 1, 3, "N", "D", 7.0), ("r3", 1, 4, None, "E", 1.0)])
_ACTIVE = ({"ORDER_ID": "varchar", "AMOUNT": "decimal"}, [("A", 12.0), ("D", 7.0), ("E", 1.0)])


def test_off_nothing_is_said(monkeypatch):
    p, execute = _db({"BIC_AORDERS2": _ACTIVE, "BIC_AORDERS3": _LOG})
    assert B.draft(p) is None and B.section(p, execute) is None
    out = {"summary": "x"}
    assert sap_move.with_draft(out, p) is out


def test_on_the_draft_describes_the_objects_and_puts_no_link_in_the_plan(monkeypatch):
    monkeypatch.setenv(B.FLAG, "1")
    p, execute = _db({"BIC_AORDERS2": _ACTIVE, "BIC_AORDERS3": _LOG, "BI0_SCUSTOMER": ({"CUSTOMER": "varchar", "SID": "int"}, [("C1", 1)]),
                      "customers": ({"customer_id": "int"}, [(1,)])})
    d = B.draft(p)
    assert d["summary"] == "1 DataStore object (advanced), 1 characteristic; 3 trap(s) named"
    assert [o["object"] for o in d["objects"]] == ["ORDERS", "CUSTOMER"] or [o["object"] for o in d["objects"]] == ["CUSTOMER", "ORDERS"]
    assert "Not put in the plan from the name" in d["keys_and_links"]
    got = sap_move.with_draft({"summary": "x"}, p)                                   # one schema: sap_bw without sap_move
    assert list(got) == ["sap_bw", "summary"]
    plain, _ = _db({"customers": ({"customer_id": "int"}, [(1,)])})
    assert B.draft(plain) is None


def test_the_change_log_is_counted_by_record_mode(monkeypatch):
    monkeypatch.setenv(B.FLAG, "1")
    p, execute = _db({"BIC_AORDERS2": _ACTIVE, "BIC_AORDERS3": _LOG, "BIC_AOTHER3": ({"ORDER_ID": "varchar"}, [("A",)])})
    s = B.section(p, execute)
    assert [x["table"] for x in s["change_logs"]] == ["BIC_AORDERS3"]                # the log without a record mode column is not counted
    row = s["change_logs"][0]
    assert {k: row[k] for k in ("rows", "after_images", "before_images", "reverse_images", "deletions", "other")} == {
        "rows": 7, "after_images": 3, "before_images": 1, "reverse_images": 1, "deletions": 1, "other": 1}
    assert row["said"].startswith("1 of 7 rows are before images") and s["sources"][0]["url"] == B.SOURCES["delta"]["url"]
    assert B.section(_db({"BIC_AORDERS2": _ACTIVE})[0], execute) is None


def test_more_change_logs_than_are_counted_are_named(monkeypatch):
    monkeypatch.setenv(B.FLAG, "1")
    monkeypatch.setattr(B, "MAX_COUNTED", 1)
    p, execute = _db({"BIC_AA3": _LOG, "BIC_AB3": _LOG})
    s = B.section(p, execute)
    assert len(s["change_logs"]) == 1 and s["left_out"] == "1 more change log(s) were not counted: BIC_AB3"
    json.dumps(s)
