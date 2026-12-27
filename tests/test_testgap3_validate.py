"""2026-12-27, round TESTGAP3: the branches of fabric_backend/evidence.py (validate_plan's counting) that no test reached.

Test only; no production code changes. validate decides which keys and relationships a plan reports as counted, not
counted or not checked, and what it tells the caller to do next; a wrong state there lets a build go on from a check that
did not run. The cases are when a relationship may share its source table's combined statement, when a target key
counts as unique, how a failed counting query is reported and when a run of failures stops the check, the combined
statement's fall-back, a failed count of an extended relationship, the recount after the time is up, and the summary's
and next steps' rarer branches. The plans are built in memory with invented table and column names; the connection is a
double that answers fixed counts, not a database. Nothing calls Fabric.
"""
from __future__ import annotations

import pytest

from fabric_backend import budget, evidence
from fabric_backend.infer import ExtendedRelationship, Plan, PlanInputError, Relationship
from fabric_backend.schema import Column, Schema, Table


def table(name, cols, types=None):
    types = types or {}
    return Table(name, [Column(c, types.get(c, "int")) for c in cols])


def star(types=None) -> Plan:
    """gamma -> alpha and gamma -> beta: two links from one source table (a combined statement), every table keyed."""
    s = Schema({t.name: t for t in (table("alpha", ["alpha_id"]), table("beta", ["beta_id"]),
                                    table("gamma", ["gamma_id", "alpha_id", "beta_id"], types))})
    return Plan(s, keys={"alpha": (["alpha_id"], "K2"), "beta": (["beta_id"], "K2"), "gamma": (["gamma_id"], "K2")},
                relationships=[Relationship("gamma", ["alpha_id"], "alpha", ["alpha_id"], "R1", "alpha", "gammas"),
                               Relationship("gamma", ["beta_id"], "beta", ["beta_id"], "R1", "beta", "gammas_b")])


def chain(n: int) -> Plan:
    """t0 -> t1 -> ... -> t{n-1} -> t0, each keyed by t<i>_id: n keys and n links, all in their own statements."""
    tables = [table(f"t{i}", [f"t{i}_id", f"t{(i + 1) % n}_id"]) for i in range(n)]
    return Plan(Schema({t.name: t for t in tables}), keys={f"t{i}": ([f"t{i}_id"], "K2") for i in range(n)},
                relationships=[Relationship(f"t{i}", [f"t{(i + 1) % n}_id"], f"t{(i + 1) % n}", [f"t{(i + 1) % n}_id"], "R1")
                               for i in range(n)])


GOOD = {"n": 5, "nulls": 0, "distinct_keys": 5, "with_value": 4, "orphans": 0, "several": 0}


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


# ------------------------------------------------------------------ combinable, target_key_unique --------------------

def test_a_link_whose_table_is_not_in_the_schema_is_not_combined():
    p = star()
    assert evidence.combinable(p, p.relationships[0])
    assert not evidence.combinable(p, Relationship("nowhere", ["alpha_id"], "alpha", ["alpha_id"], "R1"))
    assert not evidence.combinable(p, Relationship("gamma", ["alpha_id"], "nowhere", ["alpha_id"], "R1"))


@pytest.mark.parametrize("source_cols,target_cols", [([], []), (["alpha_id", "beta_id"], ["alpha_id"])])
def test_a_link_without_columns_or_with_unequal_column_lists_is_not_combined(source_cols, target_cols):
    assert not evidence.combinable(star(), Relationship("gamma", source_cols, "alpha", target_cols, "R1"))


def test_a_join_that_converts_a_type_or_names_an_unknown_column_is_not_combined():
    p = star(types={"alpha_id": "varchar(10)"})
    assert not evidence.combinable(p, p.relationships[0])               # varchar = int: a conversion
    assert evidence.combinable(p, p.relationships[1])                   # int = int
    assert not evidence.combinable(p, Relationship("gamma", ["missing"], "alpha", ["alpha_id"], "R1"))
    # the size of a type is not a conversion: varchar(10) = varchar(40)
    p.schema["alpha"].columns[0].data_type = "VARCHAR(40)"
    assert evidence.combinable(p, p.relationships[0])


def _key(**kw):
    return {"table": "alpha", "columns": ["a", "b"], "rows": 5, "nulls": 0, "distinct": 5, "verdict": "unique in all 5 rows",
            **kw}


def test_target_key_unique_needs_the_same_columns_counted_unique():
    assert evidence.target_key_unique([_key()], "alpha", ["b", "a"])                    # any order
    assert not evidence.target_key_unique([_key()], "alpha", ["a"])                     # only some of the columns
    assert not evidence.target_key_unique([_key()], "alpha", ["a", "b", "c"])           # one left over
    assert not evidence.target_key_unique([_key()], "beta", ["a", "b"])                 # another table
    assert not evidence.target_key_unique([_key()], "alpha", ["a", "a"])                # a column twice
    assert not evidence.target_key_unique([_key()], "alpha", [])
    assert not evidence.target_key_unique([], "alpha", ["a", "b"])                      # not counted


@pytest.mark.parametrize("change", [{"rows": 0, "distinct": 0}, {"nulls": 1}, {"distinct": 4}, {"rows": "5"},
                                    {"verdict": "not unique: 1 duplicate rows"}])
def test_target_key_unique_is_false_for_anything_but_a_clean_count(change):
    assert not evidence.target_key_unique([_key(**change)], "alpha", ["a", "b"])


def test_a_target_key_counted_unique_is_joined_without_distinct():
    sql = []
    p = star()

    def ex(q):
        sql.append(q)
        return [{**GOOD, **{f"with_value_{i}": 4 for i in (1, 2)}, **{f"orphans_{i}": 0 for i in (1, 2)}}]
    evidence.validate(p, ex)
    combined = next(q for q in sql if "with_value_1" in q)
    assert "SELECT DISTINCT" not in combined and "LEFT JOIN [dbo].[alpha] AS t1" in combined

    sql.clear()

    def dup(q):
        sql.append(q)
        return [{**GOOD, "distinct_keys": 4, **{f"with_value_{i}": 4 for i in (1, 2)}, **{f"orphans_{i}": 0 for i in (1, 2)}}]
    out = evidence.validate(p, dup)
    combined = next(q for q in sql if "with_value_1" in q)
    assert "(SELECT DISTINCT [alpha_id] FROM [dbo].[alpha])" in combined
    assert all("the target key of" in r["verdict"] and "is not unique" in r["verdict"] for r in out["relationships"])


# ------------------------------------------------------------------ failed queries ----------------------------------

def test_failed_reason_names_the_error_and_cuts_its_message():
    assert evidence.failed_reason(RuntimeError()) == "not counted: the counting query failed (RuntimeError)"
    long = evidence.failed_reason(ValueError("line one\n   line two " + "x" * 500))
    assert long.startswith("not counted: the counting query failed (ValueError: line one line two xxx")
    assert len(long) == len("not counted: the counting query failed (ValueError: ") + 200 + 1
    assert evidence.failed_reason(budget.TimeUp(45, "a read")) == budget.NOT_CHECKED


def test_failed_reason_is_not_checked_once_the_call_time_is_up():
    clock = Clock()
    with budget.call(seconds=1, clock=clock):
        clock.now = 2
        assert evidence.failed_reason(RuntimeError("anything")) == budget.NOT_CHECKED


def test_failures_of_different_kinds_do_not_stop_the_check():
    """STOP_AFTER_FAILURES counts failures in a row with the same error; alternating errors never stop it."""
    p = chain(4)
    kinds = iter([RuntimeError, ValueError] * 10)

    def ex(q):
        raise next(kinds)("no answer")
    out = evidence.validate(p, ex)
    assert len(out["not_counted"]) == 8
    assert all(x["evidence"].startswith("not counted: the counting query failed") for x in out["not_counted"])
    assert not any("in a row failed" in x["evidence"] for x in out["not_counted"])


def test_a_counted_item_between_failures_resets_the_run():
    p = chain(4)
    answers = iter(["fail", "fail", "ok"] * 10)

    def ex(q):
        if next(answers) == "fail":
            raise RuntimeError("no answer")
        return [GOOD]
    out = evidence.validate(p, ex)
    assert not any("in a row failed" in x["evidence"] for x in out["not_counted"])
    assert len(out["keys"]) + len(out["relationships"]) + len(out["not_counted"]) == 8


def test_the_failures_stop_names_the_error_and_the_rest_is_not_tried():
    p = chain(4)
    tried = []

    def ex(q):
        tried.append(q)
        raise PermissionError("denied")
    out = evidence.validate(p, ex)
    assert len(tried) == evidence.STOP_AFTER_FAILURES
    stopped = [x for x in out["not_counted"] if "in a row failed" in x["evidence"]]
    assert len(stopped) == 8 - evidence.STOP_AFTER_FAILURES
    assert stopped[0]["evidence"] == (f"not counted: {evidence.STOP_AFTER_FAILURES} counting queries in a row failed "
                                      "(PermissionError); the rest was not tried")
    assert f"{8} not counted because the query failed" in out["summary"]


def test_a_failed_relationship_statement_is_its_own_item():
    p = chain(3)

    def ex(q):
        if "FROM [dbo].[t0] AS s" in q:                           # the link from t0 into t1 only; the keys count
            raise RuntimeError("Invalid column name")
        return [GOOD]
    out = evidence.validate(p, ex)
    assert [x["id"] for x in out["not_counted"]] == ["rel:t0.t1_id>t1"]
    assert out["not_counted"][0]["kind"] == "relationship"
    assert len(out["keys"]) == 3 and len(out["relationships"]) == 2


# ------------------------------------------------------------------ the combined statement ---------------------------

def test_a_combined_answer_without_the_numbered_counts_falls_back_to_the_own_statements():
    p = star()
    seen = []

    def ex(q):
        seen.append(q)
        if "with_value_1" in q:
            return [{"with_value": 9, "orphans": 9}]                 # not the answer the combined statement gives
        return [{**GOOD, "with_value": 4, "orphans": 1}]
    out = evidence.validate(p, ex)
    entry, = out["combined_relationship_queries"]
    assert entry["fell_back"] == ("the combined statement failed (LookupError); each relationship of gamma was counted "
                                  "with its own statement instead")
    assert [(r["rows_with_value"], r["orphans"]) for r in out["relationships"]] == [(4, 1), (4, 1)]
    assert sum("with_value_1" in q for q in seen) == 1               # tried once, then the own statements
    assert "not_counted" not in out


def test_a_combined_statement_that_counts_one_link_is_not_run():
    """When one of a group's links is already decided before the group runs, the rest is counted on its own."""
    p = star()
    order = evidence.check_order(p)
    seen = []

    def ex(q):
        seen.append(q)
        return [GOOD]
    # resume after the first link: the group's first link is outside the selection, so its statement has one link
    start = order.index(("rel", 0)) + 1
    out = evidence.validate(p, ex, resume_from=start)
    assert not any("with_value_1" in q for q in seen)
    assert "combined_relationship_queries" not in out
    assert [r["target"] for r in out["relationships"]] == ["beta"]


@pytest.mark.xfail(strict=True, reason="TESTGAP3 finding: when the call's time budget runs out during a combined "
                   "relationship statement, validate marks its relationships not checked (time) and does not count them "
                   "on their own, but combined_relationship_queries[].fell_back still says each relationship was "
                   "counted with its own statement instead")
def test_a_combined_statement_cut_by_time_does_not_claim_the_own_statements_ran():
    p = star()
    clock = Clock()

    def ex(q):
        if "with_value_1" in q:
            clock.now = 100
            budget.check("the combined statement")
        return [GOOD]
    with budget.call(seconds=10, clock=clock):
        out = evidence.validate(p, ex)
    timed = {x["id"] for x in out["not_counted"] if x["evidence"] == budget.NOT_CHECKED}
    assert {"rel:gamma.alpha_id>alpha", "rel:gamma.beta_id>beta"} <= timed      # this part holds today
    assert out["relationships"] == []
    entry, = out["combined_relationship_queries"]
    assert "counted with its own statement" not in entry.get("fell_back", "")


def test_a_combined_statement_cut_by_time_leaves_its_links_not_checked():
    """The part of the case above that holds today: the links are not counted and the answer says how to resume."""
    p = star()
    clock = Clock()
    seen = []

    def ex(q):
        seen.append(q)
        if "with_value_1" in q:
            clock.now = 100
            budget.check("the combined statement")
        return [GOOD]
    with budget.call(seconds=10, clock=clock):
        out = evidence.validate(p, ex)
    assert not any("LEFT JOIN" in q and "with_value_1" not in q for q in seen)   # no own statement after the time ran out
    assert out["time_budget"]["ran_out"] is True and "resume_from" in out["time_budget"]
    assert out["relationships"] == [] and len(out["keys"]) == 2


# ------------------------------------------------------------------ extended relationships ---------------------------

def ext_plan() -> Plan:
    s = Schema({t.name: t for t in (table("head", ["head_id", "cond_no"]), table("cond", ["cond_id", "cond_no"]))})
    return Plan(s, keys={"head": (["head_id"], "K2")},
                extended=[ExtendedRelationship("cond", ["cond_no"], "head", ["cond_no"], "SAP pack", kind="unique")])


def test_a_failed_count_of_an_extended_relationship_is_not_counted():
    p = ext_plan()

    def ex(q):
        if "AS several" in q:
            raise RuntimeError("timeout")
        return [GOOD]
    out = evidence.validate(p, ex)
    bad, = out["not_counted"]
    assert bad["kind"] == "extended relationship" and bad["id"] == "rel:cond.cond_no>head"
    assert out["relationships"] == [] and len(out["keys"]) == 1


def test_an_extended_relationship_with_several_matches_says_a_join_repeats_rows():
    p = ext_plan()
    out = evidence.validate(p, lambda q: [{**GOOD, "with_value": 6, "orphans": 0, "several": 2}])
    rel, = out["relationships"]
    assert rel["verdict"] == ("holds for all 6 rows with a value; but 2 row(s) match more than one row of head, so a join "
                              "repeats them")
    assert rel["kind"] == "unique" and "valid_on" not in rel and "where" not in rel


def test_an_extended_relationship_past_the_time_is_not_checked():
    p = ext_plan()
    clock = Clock()

    def ex(q):
        clock.now = 100                                              # the key's statement uses up the budget
        return [GOOD]
    with budget.call(seconds=10, clock=clock):
        out = evidence.validate(p, ex)
    assert [(x["kind"], x["evidence"]) for x in out["not_counted"]] == [("extended relationship", budget.NOT_CHECKED)]


# ------------------------------------------------------------------ the recount ------------------------------------

def test_no_recount_once_the_time_is_up():
    p = chain(2)
    clock = Clock()
    seen = []

    def ex(q):
        seen.append(q)
        if len(seen) == 4:                                           # the last count uses up the budget
            clock.now = 100
        return [{**GOOD, "orphans": 1}]
    with budget.call(seconds=10, clock=clock):
        out = evidence.validate(p, ex)
    assert len(out["relationships"]) == 2 and all(r["orphans"] == 1 for r in out["relationships"])
    assert len(seen) == 4 and "recount_queries" not in out
    assert not any("recount" in r for r in out["relationships"])


# ------------------------------------------------------------------ max_items, pick_detail ---------------------------

def test_max_items_zero_counts_nothing_and_says_where_to_start():
    p = chain(2)
    seen = []
    out = evidence.validate(p, lambda q: seen.append(q) or [GOOD], max_items=0)
    assert seen == [] and out["keys"] == [] and out["relationships"] == []
    assert out["not_checked_beyond_max_items"] == 4 and out["resume"]["resume_from"] == 0
    assert "checked 0 of 4" in out["summary"]


@pytest.mark.parametrize("given,expected", [(None, "summary"), (" FULL ", "full"), ("Summary", "summary")])
def test_pick_detail_reads_the_two_words_in_any_case(given, expected):
    assert evidence.pick_detail(given) == expected


@pytest.mark.parametrize("given", ["", "all", "short"])
def test_pick_detail_refuses_anything_else(given):
    with pytest.raises(PlanInputError, match="is not one of summary, full"):
        evidence.pick_detail(given)


# ------------------------------------------------------------------ summarize and next_steps -------------------------

def full_answer(**kw) -> dict:
    out = {"summary": "s", "keys": [], "relationships": [], "amount_levels": {}, "note": "n"}
    out.update(kw)
    return out


def test_a_flat_table_amount_is_failed_with_a_pattern_and_passed_without():
    assert evidence._amount_status({"header_column": "order_no", "pattern": "repeats"}) == "failed"
    assert evidence._amount_status({"header_column": "order_no"}) == "passed"
    assert evidence._amount_status({"rows_per_header": None}) == "not_counted"
    assert evidence._amount_status({"rows_per_header": {"max_lines": 3}}) == "failed"
    summary = evidence.summarize(full_answer(amount_levels={"flat_tables": [{"header_column": "order_no", "pattern": "x"}]}))
    assert summary["totals"]["amount_levels"] == {"checked": 1, "passed": 0, "failed": 1}


def test_summarize_keeps_personal_data_and_digests_path_agreement():
    from fabric_backend import path_agreement
    pa = {"pairs": []}
    summary = evidence.summarize(full_answer(personal_data={"masked": ["email"]}, path_agreement=pa))
    assert summary["personal_data"] == {"masked": ["email"]}
    assert summary["path_agreement"] == path_agreement.digest(pa)


def test_a_relationship_with_a_warning_asks_for_rows_of_its_target():
    rel = {"source": "gamma", "columns": ["alpha_id"], "target": "alpha", "target_columns": ["alpha_id"], "rule": "R1",
           "rows_with_value": 4, "orphans": 0,
           "verdict": "holds for all 4 rows with a value; but the target key of alpha is not unique, so a row can match "
                      "more than one"}
    steps = evidence.next_steps(full_answer(relationships=[rel]), {"relationships": {"checked": 1, "passed": 0}})
    assert steps[0]["tool"] == "sample_rows" and steps[0]["arguments"] == {"table": "alpha", "n": 10}
    assert not any(s["tool"] == "semantic_model_draft" for s in steps)     # a warning is not "all passed"


def test_more_than_200_left_out_with_a_resume_point_counts_the_next_200():
    key = {"table": "alpha", "columns": ["alpha_id"], "rule": "K2", "verdict": "unique in all 5 rows"}
    full = full_answer(keys=[key], resume={"resume_from": 1, "resume": "..."})
    steps = evidence.next_steps(full, {"not_checked_beyond_max_items": 300, "keys": {"checked": 1, "passed": 1}})
    assert steps[0]["tool"] == "validate_plan" and steps[0]["arguments"] == {"resume_from": 1, "max_items": 200}
    assert "this counts the next 200" in steps[0]["why"]
    # without a resume point the step raises max_items, at most to 200
    steps = evidence.next_steps(full_answer(keys=[key]), {"not_checked_beyond_max_items": 300})
    assert steps[0]["arguments"] == {"max_items": 200}


def test_a_pair_of_paths_that_differs_asks_for_the_semantic_model_draft():
    pa = {"pairs": [{"id": "path:a>b", "from": "a", "to": "b", "role": "ship_to", "outcome": "differs"},
                    {"id": "path:c>d", "from": "c", "to": "d", "outcome": "agrees"}]}
    steps = evidence.next_steps(full_answer(path_agreement=pa))
    step = next(s for s in steps if s["tool"] == "semantic_model_draft")
    assert step["arguments"] == {"validate": True}
    assert "path:a>b" in step["why"] and "role ship_to" in step["why"]


def test_next_steps_keep_three_and_never_name_a_creating_tool():
    key = {"table": "alpha", "columns": ["alpha_id"], "rule": "K2", "verdict": "not unique: 1 duplicate rows"}
    rel = {"source": "gamma", "columns": ["alpha_id"], "target": "alpha", "target_columns": ["alpha_id"], "rule": "R1",
           "rows_with_value": 4, "orphans": 1, "verdict": "1 of 4 rows (25.0%) point at nothing"}
    steps = evidence.next_steps(full_answer(keys=[key], relationships=[rel]), {"not_checked_beyond_max_items": 5})
    assert len(steps) == evidence.MAX_NEXT_STEPS
    assert all(s["tool"] in evidence.NEXT_STEP_TOOLS and not s["tool"].startswith("create_") for s in steps)
    assert [s["tool"] for s in steps] == ["sample_rows", "review_plan", "validate_plan"]


# ------------------------------------------------------------------ progress, time inside a statement ---------------

def test_on_step_reports_each_counted_and_each_failed_item_of_the_selection():
    p = chain(3)
    steps = []

    def ex(q):
        if "FROM [dbo].[t0] AS s" in q:
            raise RuntimeError("no answer")
        return [GOOD]
    evidence.validate(p, ex, on_step=lambda done, total: steps.append((done, total)))
    assert steps == [(n, 6) for n in range(1, 7)]


def test_a_statement_that_hits_the_time_limit_is_not_checked_and_never_stops_the_check():
    """A TimeUp from the connection (the statement timeout cut to the budget) is "not checked (time)", not a failed query,
    so it does not count towards STOP_AFTER_FAILURES."""
    p = chain(3)

    def ex(q):
        raise budget.TimeUp(45, "a SQL read")
    out = evidence.validate(p, ex)
    assert {x["evidence"] for x in out["not_counted"]} == {budget.NOT_CHECKED}
    assert len(out["not_counted"]) == 6
    assert "query failed" not in out["summary"]


def test_a_group_whose_time_ran_out_before_it_is_not_run_and_each_link_says_so():
    p = star()
    clock = Clock()
    seen = []

    def ex(q):
        seen.append(q)
        clock.now = 100                                              # the first key's statement uses up the budget
        return [GOOD]
    with budget.call(seconds=10, clock=clock):
        out = evidence.validate(p, ex)
    assert len(seen) == 1 and not any("with_value_1" in q for q in seen)
    assert "combined_relationship_queries" not in out
    states = {x["id"]: x["evidence"] for x in out["not_counted"]}
    assert states["rel:gamma.alpha_id>alpha"] == states["rel:gamma.beta_id>beta"] == budget.NOT_CHECKED


def test_a_recount_that_matches_more_rows_is_kept_on_the_entry():
    from fabric_backend import propose
    p = chain(2)

    def ex(q):
        if q.startswith("SELECT COUNT_BIG(*) AS with_value, ") and "LEFT JOIN (SELECT DISTINCT" in q and " AS n0 " in q:
            return [{"with_value": 4, **{s: 4 if s != "as_written" else 3 for s in propose.STEPS}}]
        return [{**GOOD, "orphans": 1}]
    out = evidence.validate(p, ex)
    assert out["recount_queries"] == 2
    for r in out["relationships"]:
        assert r["recount_match"]["as_written"] == 3 and max(r["recount_match"].values()) == 4
        assert r["recount"].startswith("4 of 4 rows with a value match")
