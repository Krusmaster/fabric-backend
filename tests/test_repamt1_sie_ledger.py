"""REPAMT1: rule L7 (a SIE file against the ledger it came from) in validate_plan, over the synthetic Alpha AB
(fixtures/one_company.py, whose SIE file lacks voucher A29) and small invented ledgers. SQLite runs the statements; no
Fabric endpoint is called."""
import json
from types import SimpleNamespace

import pytest

from fabric_backend import multi_system_demo as demo, server, sie_ledger
from fabric_backend.dialects import DATABRICKS
from fixtures import multi_system as MS, one_company as O


@pytest.fixture()
def on(monkeypatch):
    for name in O.SWITCHES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("KRUSGRAPH_SIE4", "1")


def _run(data, statements=None):
    s, ex = demo.sqlite(data=data)

    def execute(sql):
        if statements is not None:
            statements.append(sql)
        return ex(sql)
    return sie_ledger.section(SimpleNamespace(schema=s), execute)


def _copy(data):
    return {s: {t: (list(c), list(k), list(r)) for t, (c, k, r) in ts.items()} for s, ts in data.items()}


def _alpha(ledger=None, cols=None):
    d = _copy(O.data(("sie", "bc")))
    c, k, r = d["bc"]["G_L_ENTRY"]
    d["bc"] = {"G_L_ENTRY": (cols or c, (k + ["string"])[:len(cols or c)], r if ledger is None else ledger)}
    return d


def test_the_missing_voucher_is_named_with_the_accounts_it_moves(on):
    out = _run(_alpha())
    (c,) = out["compared"]
    assert c["compared"] and not c["agrees"] and c["rule"] == out["rule"] == "L7"
    assert c["vouchers_not_in_sie"] == {"count": 1, "first": ["A29"]} and "vouchers_not_in_ledger" not in c
    assert {x["account"]: -x["difference"] for x in c["accounts"]} == O.truth()["sie_missing"]
    assert c["line"] == "Alpha AB: 2 accounts with another sum, 1 voucher only in the ledger."


def test_a_ledger_with_the_same_bookings_agrees_and_another_years_rows_are_not_read(on):
    rows = [r for r in O.data(("bc",))["bc"]["G_L_ENTRY"][2] if r[3] != "A29"]
    out = _run(_alpha(rows + [(9001, "1510", "2026-12-31", "A1", "", 77), (9002, "1510", "2028-01-01", "A1", "", 78)]))
    (c,) = out["compared"]
    assert c["agrees"] and "accounts" not in c and "rule" not in c
    late = _run(_alpha(rows + [(9003, "1510", "2027-12-31T23:10:00", "A1", "", 5)]))["compared"][0]
    assert not late["agrees"] and late["vouchers_that_differ"] == {"count": 1, "first": ["A1"]}
    none = _run(_alpha([(1, "1510", "2025-01-01", "A1", "", 5)]))["compared"][0]
    assert none["compared"] is False and "no row inside the SIE financial year" in none["why"]


def test_two_numberings_of_vouchers_compare_the_accounts_only(on):
    rows = [(*r[:3], "GL" + r[3], *r[4:]) for r in O.data(("bc",))["bc"]["G_L_ENTRY"][2] if r[3] != "A29"]
    (c,) = _run(_alpha(rows))["compared"]
    assert c["agrees"] and c["vouchers"].startswith("Not compared")


def test_companies_are_paired_by_name_or_not_at_all(on):
    cols, _k, rows = O.data(("bc",))["bc"]["G_L_ENTRY"]
    both = [(*r, "Alpha AB") for r in rows] + [(*r[:5], r[5] * 3, "Beta AB") for r in rows]
    (c,) = _run(_alpha(both, cols + ["COMPANY"]))["compared"]
    assert c["ledger_company"] == "Alpha AB" and c["vouchers_not_in_sie"]["first"] == ["A29"] and "vouchers_that_differ" not in c
    other = [(*r[:-1], "Gamma AB" if r[-1] == "Alpha AB" else r[-1]) for r in both]
    (c,) = _run(_alpha(other, cols + ["COMPANY"]))["compared"]
    assert c["compared"] is False and "not clear" in c["why"]


def test_a_company_without_a_name_is_never_shown_by_its_number(on):
    """COMPANY_ID repeats the organisation number, which for a sole trader is the person's own (round HARDEN1)."""
    d = _alpha()
    cols, k, rows = d["sie"]["SIE_COMPANY"]
    number, i = str(rows[0][cols.index("COMPANY_ID")]), cols.index("NAME")
    d["sie"]["SIE_COMPANY"] = (cols, k, [(*r[:i], None, *r[i + 1:]) for r in rows])
    out = _run(d)
    assert out["compared"][0]["sie_company"] == sie_ledger.NO_NAME and number not in json.dumps(out, default=str)


def test_off_or_without_one_side_there_is_no_section_and_no_statement(on, monkeypatch):
    ran = []
    d = _alpha()
    assert _run({"sie": d["sie"]}, ran) is None and _run({"bc": d["bc"]}, ran) is None
    monkeypatch.delenv("KRUSGRAPH_SIE4")
    assert _run(d, ran) is None and ran == []


def test_a_failing_statement_is_said_and_nothing_breaks(on):
    s, _ex = demo.sqlite(data=_alpha())

    def broken(sql):
        raise RuntimeError("Login failed for user 'someone@example.com'")
    out = sie_ledger.section(SimpleNamespace(schema=s), broken)
    assert out["compared"] == [] and out["not_compared"] and "someone" not in json.dumps(out)


def test_the_spark_statements_use_its_own_spelling():
    for f in (sie_ledger._accounts_sql, sie_ledger._vouchers_sql):
        sql = f("`sie`.`SIE_TRANSACTION`", "`bc`.`G_L_ENTRY`", sie_ledger.BC, DATABRICKS, 0, "`COUNTS` = TRUE")
        assert "NVARCHAR" not in sql and "AS STRING)" in sql and "[" not in sql


def test_validate_plan_runs_it(monkeypatch):
    O.install(monkeypatch, ("bc", "sie"))
    ask = lambda: json.loads(server.validate_plan(MS.WORKSPACE, MS.LAKEHOUSE, "bc+sie"))
    out = ask()
    assert out["sie_and_ledger"]["compared"][0]["vouchers_not_in_sie"]["first"] == ["A29"], out.keys()
    monkeypatch.delenv("KRUSGRAPH_SIE4")
    assert "sie_and_ledger" not in ask()
