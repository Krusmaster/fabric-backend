"""RCPT1 (18 Dec 2026): the receipt (receipt.py, docs/RECEIPTS.md) from the hosted MCP server, validate_plan(receipt=true).

- The receipt's T-SQL statements (Fabric's dialect) are the ones validate ran: the same builders with the same arguments,
  and on the hosted server the same text the SQL endpoint received (or, for links counted together in one combined
  statement, the link's own statement that validate lists beside it).
- Items validate did not count (max_items, a failed query) are listed as not counted, with no number and no statement.
- validate_plan(receipt=true) adds krusgraph-receipt.md built from the same answer and runs no extra query; without it
  the answer is as before. Counts and names only, never a row value.
"""
from __future__ import annotations

import inspect
import json
import re

import pytest

from fabric_backend import amounts, evidence, receipt, sap_demo, server
from fabric_backend.dialects import TSQL
from fabric_backend.infer import plan as infer_plan
from fabric_backend.platforms import local
from test_golden import SRC, fabric  # noqa: F401  (the hosted server against the synthetic shop workspace)
from test_n218_cards_act import _row_values


def _shop():
    src = local.sample_source()
    return src.schema, src.execute


SOURCES = {"shop": _shop, "sap": sap_demo.sqlite}
BUILDERS = [(m, n, getattr(m, n)) for m, n in ((evidence, "key_sql"), (evidence, "relationship_sql"),
                                               (evidence, "extended_sql"), (amounts, "lines_per_header_sql"),
                                               (amounts, "flat_sql"))]


def _recording(execute):
    ran: list[str] = []

    def run(sql):
        ran.append(sql)
        return execute(sql)
    return run, ran


def _spy(monkeypatch, calls: list):
    """Records every call of the five statement builders as (name, its arguments with the defaults filled in)."""
    for mod, name, real in BUILDERS:
        sig = inspect.signature(real)

        def spied(*a, _real=real, _sig=sig, _name=name, **kw):
            b = _sig.bind(*a, **kw)
            b.apply_defaults()
            args = {k: (v.name if k == "dialect" else repr(v) if k == "r" else
                        [str(c) for c in v] if isinstance(v, (list, tuple)) else v) for k, v in b.arguments.items()}
            calls.append((_name, json.dumps(args, sort_keys=True, default=str)))
            return _real(*a, **kw)
        monkeypatch.setattr(mod, name, spied)


def _sql_blocks(md: str) -> list[str]:
    return re.findall(r"```sql\n(.*?)\n```", md, re.S)


@pytest.mark.parametrize("name", sorted(SOURCES))
def test_the_receipt_s_tsql_is_what_validate_ran(name):
    """Every T-SQL statement of the receipt is one validate sent to the source, or the own statement of a link validate
    counted in a combined statement (combined_relationship_queries lists both, and the combined one was sent)."""
    schema, execute = SOURCES[name]()
    run, ran = _recording(execute)
    p = infer_plan(schema)
    v = evidence.validate(p, run, 200)
    rows = receipt.build(p, v, dialect="tsql")
    counted = [r for r in rows if r["sql"]]
    assert counted and all(r["dialect"] == "tsql" for r in rows)
    assert all("COUNT_BIG" in r["sql"] for r in counted if r["kind"] in ("key", "link"))   # Fabric's form, not SQLite's
    own = {x["sql"]: c["sql"] for c in v.get("combined_relationship_queries", []) for x in c["relationships"]}
    for r in counted:
        assert r["sql"] in ran or (r["sql"] in own and own[r["sql"]] in ran), (r["item"], r["sql"])
    assert [r["sql"] for r in counted if r["sql"] not in ran], "the samples have links counted together"


@pytest.mark.parametrize("name", sorted(SOURCES))
def test_the_receipt_calls_the_same_builders_with_the_same_arguments(monkeypatch, name):
    schema, execute = SOURCES[name]()
    p = infer_plan(schema)
    during_validate: list = []
    _spy(monkeypatch, during_validate)
    v = evidence.validate(p, execute, 200)
    during_receipt: list = []
    _spy(monkeypatch, during_receipt)
    rows = receipt.build(p, v, dialect=TSQL)
    assert len(during_receipt) == sum(1 for r in rows if r["sql"])
    missing = [c for c in during_receipt if c not in during_validate]
    assert not missing, missing
    assert {n for n, _ in during_receipt} >= {"key_sql", "relationship_sql", "lines_per_header_sql"}


def test_items_not_counted_have_no_number_and_no_statement():
    """max_items stops the check early, and one key's query fails: both are listed as not counted, with no number."""
    schema, execute = _shop()
    p = infer_plan(schema)

    def failing(sql):
        if "[shop].[categories]" in sql and "distinct_keys" in sql:
            raise RuntimeError("the query failed")
        return execute(sql)
    v = evidence.validate(p, failing, 4)
    rows = receipt.build(p, v, dialect="tsql")
    gone = [r for r in rows if r["kind"] == "not counted"]
    assert any(r["item"] == "key:categories" for r in gone)
    assert len(gone) >= 2                                              # the failed key and what max_items left out
    assert all(r["sql"] is None and r["counts"] is None for r in gone)
    counted_items = {r["item"].lower() for r in rows if r["sql"]}
    assert not counted_items & {r["item"].lower() for r in gone}
    md = receipt.markdown(rows)
    for r in gone:
        section = md.split(f"## {r['n']}. ", 1)[1].split("\n## ", 1)[0]
        assert "Not counted, so there is no number" in section
        assert "Counts:" not in section and "```" not in section


# ------------------------------------------------------------------ the hosted tool --------------------------------------

def test_the_parameter_is_listed_and_off_by_default():
    import asyncio
    tool = {t.name: t for t in asyncio.run(server.mcp.list_tools())}["validate_plan"]
    prop = tool.input_schema["properties"]["receipt"]
    assert prop["type"] == "boolean" and prop["default"] is False and "krusgraph-receipt.md" in prop["description"]
    assert tool.annotations.read_only_hint is True


def test_without_receipt_the_answer_is_as_before(fabric):
    plain = json.loads(server.validate_plan(**SRC))
    off = json.loads(server.validate_plan(**SRC, receipt=False))
    assert "receipt" not in plain and plain == off


def test_validate_plan_receipt_true_adds_the_receipt_and_runs_no_extra_query(fabric):
    fabric.odbc.log.clear()
    plain = json.loads(server.validate_plan(**SRC, detail="full"))
    plain_log = list(fabric.odbc.log)
    fabric.odbc.log.clear()
    out = json.loads(server.validate_plan(**SRC, detail="full", receipt=True))
    assert fabric.odbc.log == plain_log                                 # the same statements, nothing more
    r = out.pop("receipt")
    assert out == plain                                                 # the rest of the answer is unchanged
    assert r["filename"] == receipt.FILENAME == "krusgraph-receipt.md" and r["dialect"] == "tsql"
    assert r["numbers"] == len(plain["keys"]) + len(plain["relationships"]) + sum(
        isinstance(f.get("rows_per_header"), dict) for f in plain["amount_levels"]["findings"]) + len(
        plain["amount_levels"].get("flat_tables", []))
    assert r["not_counted"] == 0 and "truncated" not in r
    md = r["markdown"]
    assert md.startswith("# Krusgraph receipt") and "from demo_lh, schema shop" in md
    blocks = _sql_blocks(md)
    own = {x["sql"]: c["sql"] for c in plain.get("combined_relationship_queries", []) for x in c["relationships"]}
    assert len(blocks) == r["numbers"]
    for sql in blocks:                                                  # what the SQL endpoint received
        assert sql in plain_log or own.get(sql) in plain_log, sql
    assert not [v for v in _row_values() if v in md]


def test_the_receipt_lists_what_max_items_left_out_as_not_counted(fabric):
    out = json.loads(server.validate_plan(**SRC, max_items=3, receipt=True))
    r = out["receipt"]
    assert r["numbers"] >= 1 and r["not_counted"] >= 1
    assert len(_sql_blocks(r["markdown"])) == r["numbers"]
    assert r["markdown"].count("Not counted, so there is no number") == r["not_counted"]
