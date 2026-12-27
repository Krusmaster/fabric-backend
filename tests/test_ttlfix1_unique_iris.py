"""TTLFIX1 (2026-12-27): the Turtle draft (ontology.ontology_ttl) minted `:Entity__<ident>` with no duplicate check, so
columns `kund-nr` and `kund_nr`, or `__id` and `id`, got one IRI, and two tables or a table and a relationship could
share a class IRI. Both ontology drafts now take their names from ontology._minted_names, by graphql.field_names'
rule (FINDFIX2): the column (or table) already named as the result keeps it, else the first in order, the others get
`_2`, `_3`... skipping names already given. Plans without collisions are byte for byte as before (the
golden files hold the shop, TPC-H, Chinook and other drafts). The dbt project draft (dbt.project) had the same kind of
collision on its mart names and on the reference tests over several columns; those now get `_2`, `_3`... too."""
import re
import sqlite3

import pytest

from fabric_backend import dbt, evidence, graphql, ontology
from fabric_backend.dialects import sqlite_sql
from fabric_backend.infer import Plan, Relationship
from fabric_backend.schema import Column, Schema, Table

NS = "urn:krusgraph:ontology:t#"


def _schema(tables: dict[str, list[tuple[str, str]]]) -> Schema:
    s = Schema(schema="dbo")
    for name, cols in tables.items():
        s.tables[name] = Table(name, [Column(c, t) for c, t in cols], schema="dbo")
    return s


def _ttl_subjects(ttl: str, kind: str) -> list[str]:
    return re.findall(rf"^:(\S+) a owl:{kind} ;$", ttl, re.M)


def _rdf_subjects(rdf: str, kind: str) -> list[str]:
    return [x[len(NS):] for x in re.findall(rf'<owl:{kind} rdf:about="([^"]+)">', rdf)]


def _both(p: Plan) -> tuple[str, str]:
    return ontology.ontology_ttl(p, "t"), ontology.ontology_rdfxml(p, "t")


def test_columns_that_normalise_to_one_name_get_their_own_property_iri():
    s = _schema({"kunder": [("kund-nr", "int"), ("kund_nr", "int"), ("__id", "int"), ("id", "int"), ("namn", "varchar")]})
    p = Plan(s, {"kunder": (["id"], "K1")}, [])
    ttl, rdf = _both(p)
    props = _ttl_subjects(ttl, "DatatypeProperty")
    assert props == ["Kunder__kund_nr_2", "Kunder__kund_nr", "Kunder__id_2", "Kunder__id", "Kunder__namn"]
    assert len(set(props)) == len(props)
    assert props == _rdf_subjects(rdf, "DatatypeProperty")         # the same IRIs in both drafts
    # each property keeps its own column as its label, so the second is still told apart
    labels = dict(re.findall(r"^:(\S+) a owl:DatatypeProperty ;\n    rdfs:label \"([^\"]*)\"", ttl, re.M))
    assert labels == {"Kunder__kund_nr_2": "kund-nr", "Kunder__kund_nr": "kund_nr", "Kunder__id_2": "__id",
                      "Kunder__id": "id", "Kunder__namn": "namn"}


def test_tables_that_normalise_to_one_class_and_a_relationship_named_like_a_class_stay_apart():
    s = _schema({"order_items": [("id", "int"), ("order_id", "int")], "OrderItems": [("id", "int")],
                 "orders": [("order_id", "int")], "customers": [("customer_id", "int")],
                 "orders_has_customers": [("x", "int")], "orders2": [("customer_id", "int")]})
    s.tables["orders"].columns.append(Column("customer_id", "int"))
    rels = [Relationship("order_items", ["order_id"], "orders", ["order_id"], "R1"),
            Relationship("orders", ["customer_id"], "customers", ["customer_id"], "R1")]
    p = Plan(s, {"order_items": (["id"], "K1"), "OrderItems": (["id"], "K1"), "orders": (["order_id"], "K1"),
                 "customers": (["customer_id"], "K1")}, rels)
    ttl, rdf = _both(p)
    classes = _ttl_subjects(ttl, "Class")
    assert classes == ["OrderItems_2", "OrderItems", "Orders", "Customers", "OrdersHasCustomers", "Orders2"]
    assert classes == _rdf_subjects(rdf, "Class")
    objects = _ttl_subjects(ttl, "ObjectProperty")
    assert objects == ["OrderItemsHasOrders", "OrdersHasCustomers_2"]   # a table outranks a relationship
    assert objects == _rdf_subjects(rdf, "ObjectProperty")
    props = _ttl_subjects(ttl, "DatatypeProperty")
    assert "OrderItems_2__id" in props and len(set(props)) == len(props)
    every = classes + objects + props
    assert len(set(every)) == len(every)                              # unique across all three kinds
    # domains and ranges point at the minted classes, not at the plain names
    assert ":OrderItems_2__id a owl:DatatypeProperty ;" in ttl and "    rdfs:domain :OrderItems_2 ;" in ttl
    assert re.search(r"^:OrdersHasCustomers_2 a owl:ObjectProperty ;\n.*\n    rdfs:domain :Orders ;\n    rdfs:range :Customers ;",
                     ttl, re.M)


CASES = [["kund-nr", "kund_nr"], ["kund_nr", "kund-nr"], ["__id", "id"], ["id", "__id"], ["a-b", "a_b", "a_b_2"],
         ["a-b", "a b", "a_b"], ["x-y", "x_y", "x__y", "X_Y"], ["n", "n_2", "n-2", "_n"], ["namn", "id", "kund_nr"]]


@pytest.mark.parametrize("cols", CASES)
def test_ontology_properties_follow_the_graphql_field_rule(cols):
    """One rule for both (FINDFIX2's graphql.field_names, unique_names here): on columns whose GraphQL name and
    ontology part start the same, the same column keeps the plain name and the others get the same `_n`."""
    t = Table("kunder", [Column(c, "int") for c in cols], schema="dbo")
    fields = graphql.field_names(t)
    p = Plan(_schema({"kunder": [(c, "int") for c in cols]}), {}, [])
    ttl, rdf = _both(p)
    props = _ttl_subjects(ttl, "DatatypeProperty")
    assert props == _rdf_subjects(rdf, "DatatypeProperty")
    assert [x[len("Kunder__"):] for x in props] == [fields[c] for c in cols]


def test_unique_names_keeps_the_exact_one_else_the_first_and_skips_given_names():
    u = ontology.unique_names
    assert u([(1, "a", False), (2, "a", True)]) == {1: "a_2", 2: "a"}
    assert u([(1, "a", False), (2, "a", False)]) == {1: "a", 2: "a_2"}
    assert u([(1, "a", False), (2, "a", False), (3, "a_2", True)]) == {1: "a", 2: "a_3", 3: "a_2"}
    assert u([(1, "a", False), (2, "a", False)], reserved={"a_2"}) == {1: "a", 2: "a_3"}
    assert u([(1, "Order", False), (2, "order", False)]) == {1: "Order", 2: "order_2"}     # one graph id
    assert u([(1, "a", False), (2, "b", False)]) == {1: "a", 2: "b"}


def test_a_plan_without_collisions_keeps_its_names():
    s = _schema({"orders": [("order_id", "int"), ("customer_id", "int")], "customers": [("customer_id", "int"), ("name", "varchar")]})
    p = Plan(s, {"orders": (["order_id"], "K1"), "customers": (["customer_id"], "K1")},
             [Relationship("orders", ["customer_id"], "customers", ["customer_id"], "R1")])
    ttl, rdf = _both(p)
    assert _ttl_subjects(ttl, "Class") == ["Orders", "Customers"]
    assert _ttl_subjects(ttl, "DatatypeProperty") == ["Orders__order_id", "Orders__customer_id", "Customers__customer_id",
                                                      "Customers__name"]
    assert _ttl_subjects(ttl, "ObjectProperty") == ["OrdersHasCustomers"]
    assert "_2" not in ttl and "_2" not in rdf
    assert ontology.ontology_ttl(p, "t") == ttl                       # same plan, same answer


def _validated_facts(names: list[str]):
    """Fact tables whose names give one dbt slug, each pointing at a dimension, counted in SQLite (evidence.validate)."""
    tables = {"dim": ("dim_id INTEGER, label TEXT", [(1, "a"), (2, "b")])}
    for n in names:
        tables[n] = ("line_id INTEGER, dim_id INTEGER, amount DECIMAL(10,2)", [(1, 1, 5.0), (2, 2, 7.0), (3, 1, 1.0)])
    s = _schema({t: [(c.split()[0], c.split()[1].lower()) for c in ddl.split(", ")] for t, (ddl, _) in tables.items()})
    p = Plan(s, {"dim": (["dim_id"], "K1"), **{n: (["line_id"], "K1") for n in names}},
             [Relationship(n, ["dim_id"], "dim", ["dim_id"], "R1") for n in names])
    con = sqlite3.connect(":memory:")
    con.execute("ATTACH DATABASE ':memory:' AS dbo")
    for name, (ddl, data) in tables.items():
        con.execute(f"CREATE TABLE dbo.[{name}] ({ddl})")
        con.executemany(f"INSERT INTO dbo.[{name}] VALUES ({','.join('?' * len(data[0]))})", data)

    def execute(sql):
        cur = con.execute(sqlite_sql(sql))
        return [dict(zip([d[0] for d in cur.description], r)) for r in cur.fetchall()]
    return p, evidence.validate(p, execute)


def test_dbt_marts_whose_names_give_one_slug_get_their_own_model():
    p, validation = _validated_facts(["order-lines", "order_lines"])
    out = dbt.project(p, "shop", "dbo", None, validation)
    marts = sorted(k.rsplit("/", 1)[1] for k in out["files"] if "/marts/" in k and k.endswith(".sql"))
    assert marts == ["fct_order_lines.sql", "fct_order_lines_2.sql"]
    assert sorted(out["models"]["marts"]) == ["fct_order_lines", "fct_order_lines_2"]
    one, counted = _validated_facts(["order_lines"])                   # one fact: the plain name, as before
    alone = dbt.project(one, "shop", "dbo", None, counted)
    assert alone["models"]["marts"] == ["fct_order_lines"]


def test_dbt_reference_tests_to_one_target_over_two_composite_references_are_both_kept():
    s = _schema({"a": [("k1", "int"), ("k2", "int")], "b": [("id", "int"), ("x1", "int"), ("x2", "int"), ("y1", "int"), ("y2", "int")]})
    p = Plan(s, {"a": (["k1", "k2"], "K1"), "b": (["id"], "K1")},
             [Relationship("b", ["x1", "x2"], "a", ["k1", "k2"], "R1"), Relationship("b", ["y1", "y2"], "a", ["k1", "k2"], "R1")])
    out = dbt.project(p, "shop", "dbo")
    tests = sorted(k for k in out["files"] if "__references_" in k)
    assert tests == ["tests/stg_shop__b__references_a.sql", "tests/stg_shop__b__references_a_2.sql"]
    assert "x1" in out["files"][tests[0]] and "y1" in out["files"][tests[1]]
