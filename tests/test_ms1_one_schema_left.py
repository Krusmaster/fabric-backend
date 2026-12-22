"""22 December 2026, round MS1: a plan over "a+b" where only one schema has tables.

Round DEMO2 found it with m3+crm and an empty crm: multi_schema.read left the empty schema out and combined the one left
alone, a Schema named `sap` with tables keyed `sap.KNA1`. Dialect.table only splits `schema.table` when the schema's name
holds "+", so every counting statement went to `[sap].[sap.KNA1]` and every count on a real source came back
"not counted: the statement could not run". Now the one schema left is read as a one-schema read gives it, the answer
says which schemas asked for were empty, and a plan over two or more non-empty schemas is what it was.

Synthetic tables (Alpha customers and orders), SQLite in memory, one schema per ATTACHed database; nothing reaches the
network.
"""
from __future__ import annotations

import json
import sqlite3

import pytest

from fabric_backend import errors, infer, multi_schema, propose, server
from fabric_backend.dialects import TSQL, sqlite_sql
from fabric_backend.multi_system_demo import _charindex, _patindex
from fabric_backend.schema import Schema

CUSTOMERS = (["customer_id", "name", "city"], ["int", "nvarchar", "nvarchar"],
             [(i, f"Alpha {i}", ["North", "South"][i % 2]) for i in range(1, 41)])
ORDERS = (["order_id", "customer_id", "amount"], ["int", "int", "decimal"],
          [(i, 1 + i % 40, float(i)) for i in range(1, 121)])
CONTACTS = (["contact_id", "customer_id", "role"], ["int", "int", "nvarchar"],
            [(i, 1 + i % 40, "buyer") for i in range(1, 61)])

DATA = {"sap": {"customers": CUSTOMERS, "orders": ORDERS}, "crm": {}}
FULL = {"sap": {"customers": CUSTOMERS, "orders": ORDERS}, "crm": {"contacts": CONTACTS}}


def _db(data: dict):
    """(read_one, execute): each schema of `data` ATTACHed under its name on one SQLite connection (an empty dict: an
    empty schema), read_one reading INFORMATION_SCHEMA-like rows as a platform reader does."""
    con = sqlite3.connect(":memory:")
    con.create_function("PATINDEX", 2, _patindex, deterministic=True)
    con.create_function("CHARINDEX", 2, _charindex, deterministic=True)
    info: dict[str, list] = {}
    for schema, tables in data.items():
        con.execute(f"ATTACH DATABASE ':memory:' AS [{schema}]")
        info[schema] = []
        for name, (cols, kinds, rows) in tables.items():
            con.execute(f"CREATE TABLE [{schema}].[{name}] ({', '.join(f'[{c}]' for c in cols)})")
            con.executemany(f"INSERT INTO [{schema}].[{name}] VALUES ({','.join('?' * len(cols))})", rows)
            info[schema] += [(schema, name, c, k, i) for i, (c, k) in enumerate(zip(cols, kinds), 1)]

    def execute(sql: str):
        execute.sql.append(sql)
        cur = con.execute(sqlite_sql(sql))
        names = [d[0] for d in cur.description or []]
        return [dict(zip(names, r)) for r in cur.fetchall()]
    execute.sql = []

    def read_one(_execute, name: str) -> Schema:
        exact = next((s for s in info if s.lower() == str(name).lower()), name)
        return Schema.from_information_schema(info.get(exact, []), schema=exact)
    return read_one, execute


def _plan(data: dict, schema: str):
    read_one, execute = _db(data)
    s = multi_schema.read(read_one, execute, schema)
    return s, server._hosted_plan(s, None, None, execute), execute


def test_a_plus_b_with_b_empty_reads_a_as_one_schema():
    s, p, execute = _plan(DATA, "sap+crm")
    alone, p_alone, _ = _plan({"sap": DATA["sap"]}, "sap")
    assert s.schema == "sap" and sorted(s.tables) == ["customers", "orders"] == sorted(alone.tables)
    assert s.asked == "sap+crm"
    assert TSQL.table(s.schema, "customers") == "[sap].[customers]"
    assert not any("[sap.customers]" in q or "[sap.orders]" in q for q in execute.sql)
    # the same plan as a read of `sap` alone: keys, links and every count
    assert p.keys == p_alone.keys and p.keys["customers"][0] == ["customer_id"]
    assert [(r.source, r.target) for r in p.relationships] == [(r.source, r.target) for r in p_alone.relationships]
    assert ("orders", "customers") in [(r.source, r.target) for r in p.relationships]
    assert p.profile["key_counts"] == p_alone.profile["key_counts"]
    assert p.profile["key_counts"]["customers"]["rows"] == 40 and p.profile["key_counts"]["customers"]["unique"]
    assert "not_checked" not in p.profile and "failed" not in p.profile and "first_error" not in p.profile


def test_the_counting_tools_name_and_count_the_tables_of_the_schema_left():
    from fabric_backend import evidence
    s, p, execute = _plan(DATA, "sap+crm")
    out = evidence.validate(p, execute)
    keys = {k["table"]: k for k in out["keys"]} if isinstance(out.get("keys"), list) else out.get("keys")
    assert keys, out
    text = json.dumps(out)
    assert "could not run" not in text and "sap.customers" not in text and "sap.orders" not in text
    assert multi_schema.flatten(p) is p                            # a one-schema plan: built names stay the tables' own
    assert multi_schema.by_schema(p.schema) == {} and multi_schema.source_object(s.schema, "orders") == "sap.orders"


def test_the_answer_says_which_schema_was_empty():
    token = errors.SCHEMA_USED.set(None)
    try:
        s, _, _ = _plan(DATA, "sap+crm")
        errors.note_schema("sap+crm", s.schema)
        used = errors.SCHEMA_USED.get()
        assert used["asked"] == "sap+crm" and used["used"] == "sap" and used["empty"] == ["crm"]
        assert used["note"].startswith("Schemas sap and crm were asked for; crm has no tables, so the plan reads the "
                                       "schema sap alone")
        answer = json.loads(errors.with_schema_used(json.dumps({"summary": "ok"})))
        assert answer["schema_used"]["empty"] == ["crm"] and answer["summary"] == "ok"
    finally:
        errors.SCHEMA_USED.reset(token)


def test_three_schemas_with_one_empty_still_combine_the_two_left_and_say_so():
    data = {**FULL, "ops": {}}
    s, p, _ = _plan(data, "sap+crm+ops")
    assert s.schema == "sap+crm" and "sap.customers" in s.tables and "crm.contacts" in s.tables
    assert "not_checked" not in p.profile
    assert multi_schema.empty_parts("sap+crm+ops", s.schema) == ["ops"]
    token = errors.SCHEMA_USED.set(None)
    try:
        errors.note_schema("sap+crm+ops", s.schema)
        assert errors.SCHEMA_USED.get()["note"] == ("Schemas sap, crm and ops were asked for; ops has no tables, so the "
                                                    "plan combines the schemas sap and crm.")
    finally:
        errors.SCHEMA_USED.reset(token)


def test_two_non_empty_schemas_are_combined_as_before():
    s, p, execute = _plan(FULL, "sap+crm")
    assert s.schema == "sap+crm" and s.asked is None
    assert sorted(s.tables) == ["crm.contacts", "sap.customers", "sap.orders"]
    assert s.tables == multi_schema.combine([_db(FULL)[0](None, "sap"), _db(FULL)[0](None, "crm")]).tables
    assert TSQL.table(s.schema, "sap.customers") == "[sap].[customers]"
    assert "[sap].[customers]" in " ".join(execute.sql)
    assert p.profile["key_counts"]["sap.customers"]["rows"] == 40
    assert multi_schema.by_schema(s) == {"sap": 2, "crm": 1}
    assert multi_schema.empty_parts("sap+crm", s.schema) == []
    token = errors.SCHEMA_USED.set(None)
    try:
        errors.note_schema("sap+crm", s.schema)
        assert errors.SCHEMA_USED.get() is None                   # nothing to say: every schema asked for was read
    finally:
        errors.SCHEMA_USED.reset(token)


def test_every_schema_empty_still_reads_as_empty():
    read_one, execute = _db({"sap": {}, "crm": {}})
    assert len(multi_schema.read(read_one, execute, "sap+crm")) == 0


# ------------------------------------------------------------------ the profile's first error ----------------------

def test_the_profile_carries_the_first_error_once():
    s = _db({"sap": DATA["sap"]})[0](None, "sap")

    def broken(sql: str):
        raise sqlite3.OperationalError("no such table: sap.sap.customers")
    p = infer.plan(s, execute=broken, profile=True)
    reasons = list(p.profile["not_checked"])
    assert reasons == ["not counted: the statement could not run (no such table: sap.sap.customers)"]
    assert p.profile["first_error"] == "no such table: sap.sap.customers"
    assert p.profile["failed"] >= 2                                   # every item failed, the error is said once
    assert json.dumps(p.profile).count("no such table") == 2         # the reason and first_error, never per item


def test_the_first_error_keeps_no_value_host_or_token():
    s = _db({"sap": DATA["sap"]})[0](None, "sap")

    class DriverError(Exception):
        pass
    e = DriverError("42S02", "[42S02] [Microsoft][ODBC Driver 18 for SQL Server][SQL Server]Invalid object name "
                             "'sap.sap.customers'. (208) (SQLExecDirectW)")
    assert propose.error_text(e, s) == "Invalid object name 'sap.sap.customers'."
    e = RuntimeError("Conversion failed when converting the varchar value 'Alpha 7' to data type int on "
                     "abcd.datawarehouse.fabric.microsoft.com with eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.payload\nsecond line")
    text = propose.error_text(e, s)
    assert "Alpha 7" not in text and "microsoft.com" not in text and "eyJ" not in text and "second line" not in text
    assert text.startswith("Conversion failed when converting the varchar value '…' to data type int")
    assert len(propose.error_text(RuntimeError("x " * 400), s)) <= propose.ERROR_CHARS
    assert propose.error_text(RuntimeError(""), s) == "RuntimeError"


def test_a_failed_statement_is_still_not_counted_and_the_call_goes_on():
    read_one, execute = _db({"sap": DATA["sap"]})
    s = read_one(None, "sap")

    def flaky(sql: str):
        if "[orders]" in sql:
            raise sqlite3.OperationalError("no such table: sap.orders")
        return execute(sql)
    p = infer.plan(s, execute=flaky, profile=True)
    assert p.profile["key_counts"]["customers"]["rows"] == 40         # the other table was counted
    assert any(v and all(x.startswith(("table:orders", "key:orders")) for x in v) for v in p.profile["not_checked"].values())
    assert p.profile["first_error"] == "no such table: sap.orders"


@pytest.mark.parametrize("schema", ["sap+crm", "sap,crm", "SAP + crm"])
def test_the_spellings_of_two_schemas_read_the_one_left(schema):
    read_one, execute = _db(DATA)
    s = multi_schema.read(read_one, execute, schema)
    assert s.schema == "sap" and "customers" in s.tables and multi_schema.empty_parts(schema, s.schema) == ["crm"]
