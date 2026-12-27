"""2026-12-27, round FINDFIX2: the two TESTGAP3 findings, fixed at the root.

1. graphql.field_names gives every column of a table its own GraphQL field (the GraphQL specification requires unique
   field names within a type); a table without two columns that share a name keeps every name it had. The same names
   reach the definition, graphql.field (answers, drift), the dry run's renamed_fields, and never the request body.
2. evidence.validate's combined_relationship_queries[].fell_back says what happened: the own statements did not run
   when the time ran out, and when some of them failed it says how many counted.

Invented table and column names; no network, nothing calls Fabric.
"""
from __future__ import annotations

import pytest

from fabric_backend import budget, drift, evidence, graphql
from fabric_backend.deploy import request_body
from fabric_backend.infer import Plan, Relationship
from fabric_backend.schema import Column, Schema, Table


def table(name, cols):
    return Table(name, [Column(c, "int") for c in cols])


def objects(env: dict) -> dict[str, dict]:
    return {o["graphqlType"]: o for o in graphql.decode(env)["datasources"][0]["objects"]}


def old_field(safe: str) -> str:
    """The rule before FINDFIX2, for the no-collision cases."""
    return graphql.graphql_name(safe.lstrip("_"))


# ------------------------------------------------------------------ 1. unique GraphQL fields ---------------------------

@pytest.mark.parametrize("cols", [
    ["alpha_id", "label", "__rowid", "__1st", "kund-nr", "VBAK~VBELN", "9lives", "a b"],
    ["alpha_id", "id", "_x", "x_2"],
])
def test_a_table_without_two_columns_sharing_a_name_keeps_every_name(cols):
    t = table("alpha", cols)
    from fabric_backend.prefixed_names import table_safe
    safe = table_safe(t)
    assert graphql.field_names(t) == {c: old_field(safe.get(c, c)) for c in cols}
    assert graphql.renamed_fields(t) == []
    env = graphql.definition(Plan(Schema({"alpha": t})), "A", "ws", "src")
    assert "renamed_fields" not in env


def test_the_column_whose_own_name_is_the_field_keeps_it_wherever_it_stands():
    t = table("alpha", ["alpha_id", "kund_nr", "kund-nr", "__kund_nr"])
    assert graphql.field_names(t) == {"alpha_id": "alpha_id", "kund_nr": "kund_nr", "kund-nr": "kund_nr_2",
                                      "__kund_nr": "kund_nr_3"}


def test_without_a_column_of_that_exact_name_the_first_keeps_it():
    t = table("alpha", ["alpha_id", "kund-nr", "kund nr"])
    assert graphql.field_names(t) == {"alpha_id": "alpha_id", "kund-nr": "kund_nr", "kund nr": "kund_nr_2"}


def test_a_suffix_another_column_already_has_is_skipped():
    t = table("alpha", ["alpha_id", "id", "__id", "id_2"])
    names = graphql.field_names(t)
    assert names == {"alpha_id": "alpha_id", "id": "id", "__id": "id_3", "id_2": "id_2"}
    assert len(set(names.values())) == len(names)


def test_the_same_columns_give_the_same_names_every_time():
    cols = ["alpha_id", "__id", "id", "kund-nr", "kund_nr"]
    assert graphql.field_names(table("alpha", cols)) == graphql.field_names(table("alpha", list(cols)))


def test_graphql_field_gives_the_name_the_definition_has():
    t = table("alpha", ["alpha_id", "__id", "id"])
    s = Schema({"alpha": t})
    fm = objects(graphql.definition(Plan(s, keys={"alpha": (["alpha_id"], "K2")}), "A", "ws", "src"))["alpha"]["fieldMappings"]
    assert {c: graphql.field(s, "alpha", c) for c in fm} == fm
    assert graphql.field(s, "nowhere", "__id") == "id"              # a table the schema does not have: the plain rule


def test_the_envelope_says_which_column_got_which_field_and_the_request_body_does_not():
    s = Schema({"alpha": table("alpha", ["alpha_id", "kund-nr", "kund_nr"])})
    env = graphql.definition(Plan(s, keys={"alpha": (["alpha_id"], "K2")}), "A", "ws", "src")
    entry, = env["renamed_fields"]
    assert {k: entry[k] for k in ("table", "column", "field", "usual_field", "shared_with")} == {
        "table": "alpha", "column": "kund-nr", "field": "kund_nr_2", "usual_field": "kund_nr", "shared_with": "kund_nr"}
    assert "alpha.kund-nr is the GraphQL field kund_nr_2" in entry["words"]
    assert "renamed_fields" not in request_body(env)


def test_the_dry_run_preview_lists_the_renamed_fields_only_when_there_are_some():
    clash = Plan(Schema({"alpha": table("alpha", ["alpha_id", "__id", "id"])}), keys={"alpha": (["alpha_id"], "K2")})
    plain = Plan(Schema({"alpha": table("alpha", ["alpha_id", "id"])}), keys={"alpha": (["alpha_id"], "K2")})
    for p, expect in ((clash, True), (plain, False)):
        env = graphql.definition(p, "A", "ws", "src")
        view = drift.preview(p, env, None, None, "ws", "src", "SqlAnalyticsEndpoint")
        assert ("renamed_fields" in view) is expect
        assert ("renamed_fields" in drift.compare(p, {"datasources": []}, "A", "ws", "src", "SqlAnalyticsEndpoint")) is expect
    view = drift.preview(clash, graphql.definition(clash, "A", "ws", "src"), None, None, "ws", "src", "SqlAnalyticsEndpoint")
    assert [(e["column"], e["field"]) for e in view["renamed_fields"]] == [("__id", "id_2")]


def test_relationships_name_their_columns_not_the_renamed_fields():
    s = Schema({"alpha": table("alpha", ["alpha_id"]), "beta": table("beta", ["beta_id", "alpha-id", "alpha_id"])})
    p = Plan(s, keys={"alpha": (["alpha_id"], "K2"), "beta": (["beta_id"], "K2")},
             relationships=[Relationship("beta", ["alpha-id"], "alpha", ["alpha_id"], "R1", "alpha", "betas")])
    beta = objects(graphql.definition(p, "A", "ws", "src"))["beta"]
    assert beta["fieldMappings"]["alpha-id"] == "alpha_id_2"
    assert beta["relationships"][0]["sourceFields"] == ["alpha-id"]


# ------------------------------------------------------------------ 2. fell_back says what happened --------------------

def star() -> Plan:
    s = Schema({t.name: t for t in (table("alpha", ["alpha_id"]), table("beta", ["beta_id"]),
                                    table("gamma", ["gamma_id", "alpha_id", "beta_id"]))})
    return Plan(s, keys={"alpha": (["alpha_id"], "K2"), "beta": (["beta_id"], "K2"), "gamma": (["gamma_id"], "K2")},
                relationships=[Relationship("gamma", ["alpha_id"], "alpha", ["alpha_id"], "R1", "alpha", "gammas"),
                               Relationship("gamma", ["beta_id"], "beta", ["beta_id"], "R1", "beta", "gammas_b")])


GOOD = {"n": 5, "nulls": 0, "distinct_keys": 5, "with_value": 4, "orphans": 0, "several": 0}


def test_when_an_own_statement_also_fails_fell_back_says_how_many_were_counted():
    def ex(q):
        if "with_value_1" in q:
            raise RuntimeError("the combined statement")
        if "LEFT JOIN" in q and "beta" in q and "with_value_1" not in q:
            raise RuntimeError("the own statement for beta")
        return [GOOD]
    out = evidence.validate(star(), ex)
    entry, = out["combined_relationship_queries"]
    assert entry["fell_back"] == ("the combined statement failed (RuntimeError); 1 of the 2 relationships of gamma were "
                                  "counted with their own statement instead, and not_counted lists the rest")
    assert [r["target"] for r in out["relationships"]] == ["alpha"]
    assert [x["id"] for x in out["not_counted"]] == ["rel:gamma.beta_id>beta"]


def test_when_time_runs_out_in_the_combined_statement_fell_back_says_nothing_was_counted():
    class Clock:
        now = 0.0

        def __call__(self):
            return self.now
    clock = Clock()

    def ex(q):
        if "with_value_1" in q:
            clock.now = 100
            budget.check("the combined statement")
        return [GOOD]
    with budget.call(seconds=10, clock=clock):
        out = evidence.validate(star(), ex)
    entry, = out["combined_relationship_queries"]
    assert entry["fell_back"].startswith("the call's time ran out during the combined statement")
    assert "counted with" not in entry["fell_back"]
    assert out["relationships"] == []
