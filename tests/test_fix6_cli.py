"""Round FIX6 (29 December 2026): `krusgraph plan` says when no link was found, and `--strict` does not turn a source where
nothing was checked into a green CI job. The files are invented."""
import json

import pytest

from fabric_backend import krusgraph_cli as cli

LINKED = {"customers.csv": "customer_id,name\n1,Alpha AB\n2,Beta AB\n", "orders.csv": "order_id,customer_id\n1,1\n2,2\n3,1\n"}
KEYS_ONLY = {"things.csv": "id,label\n1,a\n2,b\n"}
NO_KEY = {"notes.csv": "note,memo\nx,y\nx,y\n"}
EMPTY = {"things.csv": "id,label\n"}
BROKEN = {**LINKED, "orders.csv": "order_id,customer_id\n1,1\n2,9\n3,1\n"}
TWICE = {"things.csv": "id,label\n1,a\n1,b\n"}


@pytest.fixture
def plan(capsys, tmp_path):
    def go(files, *args):
        for name, text in files.items():
            (tmp_path / name).write_text(text, encoding="utf-8")
        code = cli.main(["plan", "--folder", str(tmp_path), *args])
        return code, capsys.readouterr().out
    return go


def test_no_link_is_said_and_is_not_a_pass_for_the_links(plan):
    head = plan(KEYS_ONLY, "--human")[1].splitlines()[1]
    assert head == ("ONLY THE KEYS PASSED: 1 of 1 keys unique. No link was found between these tables, so no link was counted.")


def test_a_failing_key_without_links_says_both(plan):
    head = plan(TWICE, "--human")[1].splitlines()[1]
    assert head.startswith("NEEDS A LOOK: 0 of 1 keys unique. No link was found")


def test_links_that_were_counted_pass_as_before(plan):
    assert "PASSED: 2 of 2 keys unique, 1 of 1 relationships hold without orphans" == plan(LINKED, "--human")[1].splitlines()[1]


def test_a_link_without_a_value_to_count_is_not_a_pass_either(plan):
    head = plan({**LINKED, "orders.csv": "order_id,customer_id\n1,\n2,\n"}, "--human")[1].splitlines()[1]
    assert head.startswith("ONLY THE KEYS PASSED: ") and head.endswith("No link could be counted.") and "No link was found" not in head


@pytest.mark.parametrize("files,strict", [(LINKED, 0), (KEYS_ONLY, 0), (BROKEN, 6), (TWICE, 6), (NO_KEY, 7), (EMPTY, 7)],
                         ids=("links hold", "keys only", "orphan", "key twice", "no key", "empty"))
def test_strict_fails_when_nothing_was_checked_and_the_other_codes_stay(plan, files, strict):
    code, out = plan(files, "--strict", "--json")
    assert code == strict == {0: cli.OK, 6: cli.CHECKS_FAILED, 7: cli.NOTHING_CHECKED}[strict]
    plain, same = plan(files, "--json")
    assert plain == 0 and same == out                                     # --strict changes the exit code alone


def test_a_query_that_fails_is_not_a_check(monkeypatch, plan):
    from fabric_backend import evidence
    real = evidence.validate

    def broken(p, execute, *a, **k):
        def no(*_a, **_k):
            raise RuntimeError("no such table")
        return real(p, no, *a, **k)
    monkeypatch.setattr(evidence, "validate", broken)
    code, out = plan(LINKED, "--strict", "--json")
    assert code == 7 and not json.loads(out)["result"]["validation"]["keys"]


def test_the_exit_codes_are_in_the_two_documents():
    root = cli.Path(cli.__file__).parent
    skill = (root / "skills" / "SKILL.md").read_text(encoding="utf-8")
    assert all(f"\n| {c} | " in skill for c in cli.EXIT_CODES) and "7 `plan --strict`" in (root.parent / "docs" / "CLI.md").read_text(encoding="utf-8")
