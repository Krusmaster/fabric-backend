"""Round COPREAD1, 1 January 2027: rule Z1, the trace of lost leading zeros (fabric_backend/lost_zeros.py).

Behind KRUSGRAPH_LOST_ZEROS, off by default. The statements run in SQLite through the engine's own translation
(platforms/local.py: LEN, CONCAT and PATINDEX as functions, COUNT for COUNT_BIG); sqlglot parses them as T-SQL. All rows are
invented. Nothing here calls Fabric or the network."""
from __future__ import annotations

import json
import random

import pytest
import sqlglot

import f2_corpus as corpus
from fabric_backend import evidence, lost_zeros as z
from fabric_backend.dialects import DATABRICKS, TSQL
from fabric_backend.infer import plan

RND = random.Random(7)
KEYS = [f"{n:06d}" for n in RND.sample(range(1000, 90000), 80)]


def world(customers, orders, kind="int", key="nvarchar", extra=None):
    cols = {"customers": [("customer_no", key), ("city", "nvarchar")], "orders": [("order_id", "int"), ("customer_no", kind)] + (extra or [])}
    rows = {"customers": [(c, "A") for c in customers],
            "orders": [(i, *(o if isinstance(o, tuple) else (o,))) for i, o in enumerate(orders, 1)]}
    schema, execute, _close = corpus.database("s", cols, rows)
    p = plan(schema)
    assert [(r.source, r.target) for r in p.relationships] == [("orders", "customers")]
    return p, execute


def run(p, execute, **kw):
    counted = {i: {"orphans": 1} for i, _ in enumerate(p.relationships)}
    return z.count(p, execute, kw.pop("counted", counted), **kw)


def one(p, execute, **kw):
    got = run(p, execute, **kw)
    assert len(got["findings"]) == 1, got
    return got["findings"][0]


# ---------------------------------------------------------------------------------------------------- the finding ----
@pytest.mark.parametrize("kind", ["int", "nvarchar"])
def test_312_of_340_orphans_match_when_padded(kind):
    lost = [int(KEYS[i % 78]) for i in range(312)] + [900001 + i for i in range(28)]
    f = one(*world(KEYS, lost if kind == "int" else [str(v) for v in lost], kind))
    assert f["said"].startswith("312 of 340 orphans match when padded to 6 characters") and f["state"] == z.LIKELY
    assert f["counts"]["matched_values"] == 78 and f["counts"]["share_of_orphans"] == round(312 / 340, 4)
    assert f["counts"]["by_chance"] < 1 and "By chance, fewer than 1 of the 78" in f["said"]
    assert f["zeros_missing_in"] == "orders.customer_no" and f["zeros_kept_in"] == "customers.customer_no" and f["width"] == {"customer_no": 6}
    assert not any(k in json.dumps(f) for k in KEYS[:78])                                     # counts and names, never a value


def test_the_key_side_can_be_the_one_that_lost_them():
    f = one(*world([int(k) for k in KEYS], KEYS * 2, kind="nvarchar", key="int"))
    assert f["zeros_missing_in"] == "customers.customer_no" and f["counts"]["matched"] == 160 and f["state"] == z.LIKELY


def test_padding_that_makes_two_keys_one_is_warned_about():
    f = one(*world([k.lstrip("0") for k in KEYS] + KEYS[:3], KEYS[3:] * 2, kind="nvarchar"))
    assert f["zeros_missing_in"] == "customers.customer_no" and f["to_review"]["warning"].startswith("3 value(s) of customers.customer_no")


@pytest.mark.parametrize("kind", ["int", "nvarchar"])
def test_the_expression_to_review_gives_what_the_count_counted(kind):
    lost = [int(k) for k in KEYS[:40]] + [0, -5, 123456, 9999999]
    p, execute = world(KEYS, lost if kind == "int" else [str(v) for v in lost] + ["A12", " 12 "], kind)
    f = one(p, execute)
    e = f["to_review"]["expressions"][0].removesuffix(" AS [customer_no]")
    if kind == "int":
        assert e == ("CASE WHEN [customer_no] BETWEEN 1 AND 99999 THEN RIGHT(CONCAT('000000', [customer_no]), 6) "
                     "ELSE CAST([customer_no] AS VARCHAR(40)) END")
        e = e.replace("RIGHT(CONCAT('000000', [customer_no]), 6)", "SUBSTR(CONCAT('000000', [customer_no]), -6)")    # SQLite's RIGHT
    counted = z.pad(z._trimmed("[customer_no]", TSQL), 6)
    rows = execute(f"SELECT {e} AS shown, {counted} AS counted FROM [s].[orders]")
    assert all(r["shown"] == r["counted"] for r in rows)
    assert {r["shown"] for r in rows} >= {*KEYS[:40], "0", "-5", "123456", "9999999"}


def test_the_shown_statement_gives_the_shown_counts_and_no_value():
    p, execute = world(KEYS, [int(k) for k in KEYS])
    f = one(p, execute)
    row = execute(f["sql"])[0]
    assert {k: row[k] for k in row} == {k: f["counts"][k] for k in row} and " AS lo" not in f["sql"]


# ------------------------------------------------------------------------------------------------ the false alarms ----
def test_two_number_series_that_meet_by_chance_are_said_to_be_chance():
    """Invoices 000001..000900 and a supplier number 1..300: every one matches when padded, and it means nothing."""
    f = one(*world([f"{n:06d}" for n in range(1, 901)], list(range(1, 301))))
    assert f["counts"]["matched"] == 300 and f["counts"]["share_of_orphans"] == 1.0 and f["counts"]["by_chance"] == 300
    assert f["state"] == z.CHANCE and "The count cannot tell" in f["said"] and "do" not in f and "to_review" not in f


def test_random_series_that_meet_now_and_then_are_chance_too():
    r = random.Random(3)
    f = one(*world([f"{n:06d}" for n in r.sample(range(1, 2000), 600)], r.sample(range(1, 2000), 600)))
    assert f["state"] == z.CHANCE and abs(f["counts"]["by_chance"] - f["counts"]["matched_values"]) < 40


def test_part_of_the_orphans():
    f = one(*world(KEYS, [int(k) for k in KEYS[:20]] + list(range(700000, 700100))))
    assert f["state"] == z.PART and f["said"].startswith("20 of 120 orphans match")


def test_very_few_orphans_say_too_little():
    f = one(*world(KEYS, KEYS * 3 + [KEYS[0].lstrip("0"), KEYS[1].lstrip("0")], kind="nvarchar"))
    assert f["state"] == z.FEW and f["counts"]["orphans"] == 2 and "do" not in f


def test_keys_that_already_match_are_not_a_finding():
    p, execute = world(KEYS, KEYS * 2, kind="nvarchar")
    assert z.count(p, execute, {0: {"orphans": 0}}) == {}                     # text against text without orphans: nothing runs
    assert run(p, execute)["findings"] == []
    p, execute = world([str(int(k)) for k in KEYS], [int(k) for k in KEYS])     # a number against its own text, no zeros anywhere
    assert run(p, execute)["findings"] == []


def test_widths_that_vary_are_said_and_not_padded():
    keys = [f"{n:0{4 + n % 4}d}" for n in range(101, 181)]
    got = run(*world(keys, [int(k) for k in keys]))
    assert got["findings"] == [] and "4 different lengths" in got["not_said"][0]["why"]


def test_a_few_values_of_another_width_do_not_hide_the_rest():
    f = one(*world(KEYS + ["1234567", "12"], [int(k) for k in KEYS]))
    assert f["width"] == {"customer_no": 6} and f["counts"]["matched"] == 80


def test_letters_minus_signs_and_zeros_only_are_never_padded():
    p, execute = world(KEYS + ["00A123", "0000-5", "000000"], ["A123", "-5", "0", "B7"] + [k.lstrip("0") for k in KEYS[:30]], kind="nvarchar")
    f = one(p, execute)
    assert f["counts"]["matched"] == 30 and f["counts"]["orphans"] == 33 and f["counts"]["with_value"] == 33   # "0" is no number


def test_a_key_of_letters_has_no_width_to_pad_to():
    got = run(*world([f"K{n:05d}" for n in range(80)], list(range(80))))
    assert got["findings"] == [] and "not_said" not in got


def test_spaces_are_not_called_lost_zeros():
    got = run(*world(KEYS, [f" {k} " for k in KEYS], kind="nvarchar"))
    assert got["findings"] == []
    f = one(*world([k + "  " for k in KEYS], [f" {k.lstrip('0')}" for k in KEYS], kind="nvarchar"))
    assert f["counts"]["matched"] == 80


def test_a_composite_key_is_padded_in_the_column_that_lost_its_zeros():
    cols = {"deliveries": [("company", "nvarchar"), ("delivery_no", "nvarchar")],
            "lines": [("line_id", "int"), ("company", "nvarchar"), ("delivery_no", "int")]}
    rows = {"deliveries": [(c, k) for c in ("10", "20") for k in KEYS[:40]],
            "lines": [(i, "10" if i % 2 else "30", int(k)) for i, k in enumerate(KEYS[:40] * 2)]}
    schema, execute, _close = corpus.database("s", cols, rows)
    p = plan(schema, keys={"deliveries": ["company", "delivery_no"]},
             confirmed=[{"source": "lines", "source_cols": ["company", "delivery_no"], "target": "deliveries",
                         "target_cols": ["company", "delivery_no"]}])
    f = one(p, execute)
    assert f["width"] == {"delivery_no": 6} and f["counts"]["orphans"] == 80 and f["counts"]["matched"] == 40     # company 30 is not there
    from fabric_backend import fix_plan
    checked = {**evidence.validate(p, execute), "lost_zeros": run(p, execute)}
    fix = next(x for x in fix_plan.propose(p, checked, execute)["fixes"] if x["finding"] == "orphans")
    assert "40 of 80 orphans match" in fix["before_you_accept"]


# ------------------------------------------------------------------------------------------------ in the check ----
def _check(monkeypatch, value, p, execute, **kw):
    monkeypatch.setenv(z.SWITCH, value) if value is not None else monkeypatch.delenv(z.SWITCH, raising=False)
    return evidence.validate(p, execute, **kw)


def test_off_nothing_changes_and_no_statement_runs(monkeypatch):
    p, execute = world(KEYS, [int(k) for k in KEYS])
    seen = []
    counting = lambda sql: seen.append(sql) or execute(sql)                  
    off = _check(monkeypatch, None, p, counting)
    n = len(seen)
    assert _check(monkeypatch, "0", p, counting) == off and len(seen) == 2 * n
    on = _check(monkeypatch, "1", p, counting)
    assert len(seen) - 2 * n == n + on["lost_zeros"]["statements"]
    assert {k: v for k, v in on.items() if k != "lost_zeros"} == off and "lost_zeros" not in off
    assert evidence.summarize(on, p)["lost_zeros"] == on["lost_zeros"] and "lost_zeros" not in evidence.summarize(off, p)


def test_tables_scopes_it_and_a_resumed_check_does_not_repeat_it(monkeypatch):
    p, execute = world(KEYS, [int(k) for k in KEYS])
    assert "lost_zeros" not in _check(monkeypatch, "1", p, execute, tables=["nothing_here"])
    assert "lost_zeros" not in _check(monkeypatch, "1", p, execute, resume_from=1)


def test_a_link_the_database_says_holds_is_looked_at_when_the_types_differ():
    """SQL Server compares a number and a text as numbers, so the check says 0 orphans. Z1 compares them as text."""
    p, execute = world(KEYS, [int(k) for k in KEYS])
    f = one(p, execute, counted={0: {"orphans": 0}})
    assert "the database turns the text into a number" in f["why_the_check_says_it_holds"]
    assert {s["url"] for s in f["sources"]} == {z.PRECEDENCE["url"], z.DIRECT_LAKE["url"]}


def test_a_query_that_fails_is_said_by_its_class_only():
    def broken(sql):
        raise RuntimeError("conversion failed for the value '001245'")
    p, _ = world(KEYS, [1])
    got = run(p, broken)
    assert got["findings"] == [] and got["not_said"][0]["why"] == "not counted: the query could not run (RuntimeError)"


def test_the_proposed_quarantine_says_to_put_the_zeros_back_first(monkeypatch):
    from fabric_backend import fix_plan
    p, execute = world(KEYS, [k.lstrip("0") for k in KEYS] + ["999999"], kind="nvarchar")
    off = fix_plan.propose(p, _check(monkeypatch, "0", p, execute), execute)
    on = fix_plan.propose(p, _check(monkeypatch, "1", p, execute), execute)
    fix = next(f for f in on["fixes"] if f["finding"] == "orphans")
    assert fix.pop("before_you_accept").startswith("80 of 81 orphans match") and on == off
    chance, execute = world([f"{n:06d}" for n in range(1, 901)], [str(n) for n in range(1, 301)], kind="nvarchar")
    assert "before_you_accept" not in json.dumps(fix_plan.propose(chance, _check(monkeypatch, "1", chance, execute), execute))


# ------------------------------------------------------------------------------------------- tables from Excel files ----
def test_a_table_from_an_excel_shortcut_gets_microsofts_limits_and_the_advice_for_it():
    extra = [("__filepath__", "nvarchar"), ("__sheetname__", "nvarchar")]
    got = run(*world(KEYS, [(int(k), "a.xlsx", "Sheet1") for k in KEYS], extra=extra))
    x = got["from_excel_files"]
    assert x["tables"] == ["orders"] and len(x["know_this"]) == 4 and x["source"] == z.LEARN
    f = got["findings"][0]
    assert "transformation of Excel files" in f["do"][0] and "does not say that formatting the cells as text helps" in f["do"][0]
    assert z.LEARN in f["sources"]
    assert "from_excel_files" not in run(*world(KEYS, [int(k) for k in KEYS]))


# ------------------------------------------------------------------------------------------------- the statements ----
def test_the_statements_parse_as_tsql_and_databricks_sql():
    for d, read in ((TSQL, "tsql"), (DATABRICKS, "databricks")):
        for lost in ("source", "target"):
            for sql in (z.widths_sql("s", "a", "k]`", d),
                        z.count_sql("s", "a", ["c", "k"], "b", ["c", "k"], {1: 10}, lost, 1, d),
                        z.range_sql("s", ("b", "k"), ("a", "k"), 6, "000001", "000900", d),
                        f"SELECT {z.expression('k', 6, d, whole=True)}, {z.expression('k', 6, d)} FROM t"):
                assert len(sqlglot.parse(sql, read=read)) == 1


def test_the_width_limits_of_the_short_expression():
    assert "BETWEEN 1 AND 9 " in z.expression("k", 2, whole=True) and "> 0 " in z.expression("k", 20, whole=True)
