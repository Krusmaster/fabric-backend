"""Round FIX7 (29 December 2026): `krusgraph plan` when only part of the plan could be counted. `--strict` ends with exit code 8,
`passed` is true only when something was counted and all of it held, and the text names what was not counted. Invented files."""
import json
import sqlite3

import pytest

from fabric_backend import evidence
from fabric_backend import krusgraph_cli as cli

LINKED = {"customers.csv": "customer_id,name\n1,Alpha AB\n2,Bravo AB\n", "orders.csv": "order_id,customer_id\n1,1\n2,2\n3,1\n"}
BROKEN = {**LINKED, "orders.csv": "order_id,customer_id\n1,1\n2,9\n3,1\n"}


@pytest.fixture
def plan(capsys, tmp_path, monkeypatch):
    """Runs `plan` over the files; a query whose text holds one of `fail` raises `error`, as a connection does."""
    real = evidence.validate

    def go(files, *args, fail=(), error=None, extra=None):
        def validate(p, execute, *a, **k):
            if extra:
                p.extended.append(extra)

            def run(sql, *x):
                if any(f in sql for f in fail):
                    raise error or sqlite3.OperationalError("query timed out near 'Alpha AB'")
                return execute(sql, *x)
            run.dialect = getattr(execute, "dialect", None)
            return real(p, run if fail else execute, *a, **k)
        monkeypatch.setattr(evidence, "validate", validate)
        for name, text in files.items():
            (tmp_path / name).write_text(text, encoding="utf-8")
        code = cli.main(["plan", "--folder", str(tmp_path), *args])
        return code, capsys.readouterr().out
    return go


def _status(out):
    r = json.loads(out)["result"]
    return r["status"], r["passed"], r["not_counted"]


@pytest.mark.parametrize("fail,named", [(("LEFT JOIN",), ["rel:orders.customer_id>customers"]), (("DISTINCT \"order_id\"", "DISTINCT [order_id]"), ["key:orders"])],
                         ids=("a link", "a key"))
def test_one_query_that_fails_is_exit_8_and_not_a_pass(plan, fail, named):
    code, out = plan(LINKED, "--strict", "--json", fail=fail)
    assert [x["id"] for x in json.loads(out)["result"]["validation"]["not_counted"]] == named
    assert code == 8 and _status(out) == ("partly_checked", False, 1)
    assert plan(LINKED, "--json", fail=fail) == (0, out)                    # without --strict the exit code is 0, the JSON the same


def test_a_query_that_times_out_is_exit_8(plan):
    from fabric_backend import budget
    code, out = plan(LINKED, "--strict", "--json", fail=("LEFT JOIN",), error=budget.TimeUp(45.0))
    assert code == 8 and _status(out) == ("partly_checked", False, 1)


def test_the_text_names_what_was_not_counted_without_the_drivers_words(plan):
    text = plan(LINKED, "--human", fail=("LEFT JOIN",))[1]
    assert text.splitlines()[1].startswith("ONLY PARTLY CHECKED: 2 of 2 keys unique") and "PASSED" not in text
    assert "  orders.customer_id -> customers: NOT COUNTED, the counting query failed (OperationalError)" in text.splitlines()
    assert "Alpha AB" not in text
    text = plan(LINKED, "--human", fail=("SELECT",))[1]                     # nothing counted: still named
    assert "NOTHING WAS CHECKED" in text and "  key customers: NOT COUNTED, " in text


def test_a_failing_check_goes_first(plan):
    broken = {**BROKEN, "orders.csv": BROKEN["orders.csv"]}
    code, out = plan(broken, "--strict", "--json", fail=("DISTINCT \"order_id\"", "DISTINCT [order_id]"))
    assert code == 6 and _status(out) == ("failed", False, 1)


def test_nothing_counted_keeps_exit_7(plan):
    code, out = plan(LINKED, "--strict", "--json", fail=("SELECT",))
    assert code == 7 and _status(out)[:2] == ("not_checked", False)


@pytest.mark.parametrize("more", [{"returns.csv": "return_id,reason\n"}, {"notes.csv": "note,memo\nx,y\nx,y\n"},
                                  {"visits.csv": "visit_id,customer_id\n1,\n2,\n"}],
                         ids=("an empty table", "a table without a key", "a link without a value"))
def test_a_healthy_plan_still_passes(plan, more):
    code, out = plan({**LINKED, **more}, "--strict", "--json")
    assert code == 0 and _status(out) == ("passed", True, 0)


def test_what_max_items_leaves_out_is_named_and_is_no_failure(plan):
    code, out = plan(LINKED, "--strict", "--json", "--max-items", "1")
    assert code == 0 and _status(out) == ("passed", True, 0) and "checked 1 of 3" in json.loads(out)["result"]["summary"]


def _conditional():
    from fabric_backend.infer import ExtendedRelationship
    return ExtendedRelationship("orders", ["customer_id"], "customers", ["customer_id"], "SAP pack", kind="key",
                                where=[{"side": "source", "column": "order_id", "in": ["no such order"]}])


def test_a_conditional_link_without_a_row_is_no_gap_and_one_that_fails_is(plan):
    code, out = plan(LINKED, "--strict", "--json", extra=_conditional())
    assert code == 0 and _status(out) == ("passed", True, 0)
    code, out = plan(LINKED, "--strict", "--json", extra=_conditional(), fail=("AS several",))
    assert code == 8 and json.loads(out)["result"]["validation"]["not_counted"][0]["kind"] == "extended relationship"


def test_strict_is_0_exactly_when_passed_is_true_and_the_documents_say_so():
    assert {s for s, c in cli.STRICT_EXIT.items() if c == 0} == {"passed"} and sorted(cli.STRICT_EXIT.values()) == [0, 6, 7, 8]
    root = cli.Path(cli.__file__).parent
    for text in ((root / "skills" / "SKILL.md").read_text(encoding="utf-8"), (root.parent / "docs" / "CLI.md").read_text(encoding="utf-8")):
        assert all(f"`{s}`" in text for s in cli.STRICT_EXIT)
    assert "8 `plan --strict`" in (root.parent / "docs" / "CLI.md").read_text(encoding="utf-8")
