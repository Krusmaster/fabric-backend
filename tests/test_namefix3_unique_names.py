"""NAMEFIX3 (2026-12-27): two name collisions TTLFIX1 (#668) left. The ontology item definition (ontology.ontology_parts,
what create_ontology sends) refused two tables that give one entity name (`order_items` and `OrderItems`, `orders` and
`Orders`) and had no check on property names that differ only in case; the gold views (gold.spec) named a view
`<gold>.<table>` in lower case, so `Orders` and `orders` got one view, and a view's rule names were not checked. Both now
follow graphql.field_names' rule (FINDFIX2) through ontology.unique_names: the one already named as the result keeps
it, else the first in order, the others get `_2`, `_3`... skipping names already given. The definition takes the
drafts' entity and relationship names. Plans without collisions are byte for byte as before: the hashes below were
taken on origin/main (146dd0f) before the change."""
import hashlib
import json
import re

import pytest

from fabric_backend import gold, ontology, sap_sample, seed, server
from fabric_backend.infer import Plan, Relationship, plan
from fabric_backend.schema import Column, Schema, Table

ARGS = dict(workspace_id="ws-1", item_id="lh-1", item_name="src", sql_endpoint="x.datawarehouse.fabric.microsoft.com")
INFO = dict(workspace_id="ws-1", item_id="lh-1", item_name="src", item_kind="Lakehouse", schema="shop", schemas_enabled=True)


def _schema(tables: dict[str, list[tuple[str, str]]], name: str = "shop") -> Schema:
    s = Schema(schema=name)
    for t, cols in tables.items():
        s.tables[t] = Table(t, [Column(c, ty) for c, ty in cols], schema=name)
    return s


def _facts(names: list[str]) -> Plan:
    """Fact tables `names`, each with a key and a reference to one dimension `dim`."""
    s = _schema({"dim": [("dim_id", "int"), ("label", "varchar")],
                 **{n: [("line_id", "int"), ("dim_id", "int"), ("amount", "decimal(10,2)")] for n in names}})
    return Plan(s, {"dim": (["dim_id"], "K1"), **{n: (["line_id"], "K1") for n in names}},
                [Relationship(n, ["dim_id"], "dim", ["dim_id"], "R1") for n in names])


def _parts(p: Plan, **kw) -> dict[str, str]:
    return ontology.ontology_parts(p, "onto", schema="shop", **ARGS, **kw)


def _sha(value) -> str:
    text = value if isinstance(value, str) else json.dumps(value, sort_keys=True, default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _bench(name: str) -> Schema:
    from pathlib import Path
    fx = json.loads((Path(__file__).parent / "fixtures" / "schemas" / f"{name}.json").read_text(encoding="utf-8"))
    rows = [("dbo", t["name"], c, ty, i) for t in fx["tables"] for i, (c, ty) in enumerate(t["columns"], 1)]
    return Schema.from_information_schema(rows, schema="dbo")


def _references_resolve(parts: dict[str, str]) -> None:
    """Every name the definition refers to is defined once: entity and table parts, backing tables, value columns,
    relationship ends and lineage tags."""
    entities = sorted(p[len("entities/"):-len(".tmdl")] for p in parts if p.startswith("entities/"))
    tables = sorted(p[len("tables/"):-len(".tmdl")] for p in parts if p.startswith("tables/"))
    assert entities == tables and len({e.lower() for e in entities}) == len(entities)
    model = parts["model.tmdl"]
    assert sorted(re.findall(r"^ref entity '?([^'\n]+)'?$", model, re.M)) == entities
    columns = {}
    for e in tables:
        cols = re.findall(r"^\tcolumn '?([^'\n]+?)'?$", parts[f"tables/{e}.tmdl"], re.M)
        assert len({c.lower() for c in cols}) == len(cols), f"{e}: two columns with one name"
        columns[e] = set(cols)
        text = parts[f"entities/{e}.tmdl"]
        assert f"\tbackingTable: {e}" in text
        props = re.findall(r"^\tproperty '?([^'\n]+?)'?$", text, re.M)
        assert set(props) == columns[e]
        for ve, vc in re.findall(r"^\t\t\tvalueColumn: (\S+?)\.'?([^'\n]+?)'?$", text, re.M):
            assert ve == e and vc in columns[e]
        key = re.findall(r"^\tkeyProperty: '?([^'\n]+?)'?$", text, re.M)
        assert all(k in columns[e] for k in key)
    rels = parts.get("relationships.tmdl", "")
    for e, c in re.findall(r"^\t(?:from|to)Column: (\S+?)\.'?([^'\n]+?)'?$", rels, re.M):
        assert e in columns and c in columns[e]
    names = re.findall(r"^relationship (\S+)$", rels, re.M)
    assert len({n.lower() for n in names}) == len(names)
    erels = parts.get("entityRelationships.tmdl", "")
    for e in re.findall(r"^\t(?:from|to)Entity: (\S+)$", erels, re.M):
        assert e in columns
    assert set(re.findall(r"^\t\trelationship: (\S+)$", erels, re.M)) <= set(names)
    for side in (True, False):                               # a property shares its column's tag, by design
        tags = re.findall(r"lineageTag: (\S+)", "\n".join(v for k, v in parts.items() if k.startswith("entities/") == side))
        assert len(set(tags)) == len(tags)


# ------------------------------------------------------------------ the ontology definition --------------------------

@pytest.mark.parametrize("names, want", [
    (["order_items", "OrderItems"], {"order_items": "OrderItems_2", "OrderItems": "OrderItems"}),   # the exact one keeps it
    (["Orders", "orders"], {"Orders": "Orders", "orders": "Orders_2"}),
    (["orders", "Orders"], {"orders": "Orders_2", "Orders": "Orders"}),
    (["ORDERS", "Orders"], {"ORDERS": "ORDERS", "Orders": "Orders_2"}),     # names that differ only in case: the first
    (["order-items", "order_items"], {"order-items": "OrderItems", "order_items": "OrderItems_2"}),   # neither exact
])
def test_tables_that_give_one_entity_name_get_their_own_entity_type(names, want):
    p = _facts(names)
    parts = _parts(p)                                        # before NAMEFIX3: ValueError "two tables map to ..."
    for t, e in want.items():
        assert f"tables/{e}.tmdl" in parts and f"entities/{e}.tmdl" in parts
        assert re.search(rf"^\t\t\tentityName: {re.escape(t)}$", parts[f"tables/{e}.tmdl"], re.M)   # bound to its own table
    _references_resolve(parts)
    # the definition has the drafts' names: the Turtle and the RDF/XML classes and object properties
    ttl = ontology.ontology_ttl(p, "onto", "shop")
    classes = re.findall(r"^:(\S+) a owl:Class ;$", ttl, re.M)
    assert classes == [ontology.entity_name("dim") if t == "dim" else want[t] for t in p.schema.tables]
    objects = re.findall(r"^:(\S+) a owl:ObjectProperty ;$", ttl, re.M)
    assert objects == re.findall(r"^entityRelationship (\S+)$", parts["entityRelationships.tmdl"], re.M)
    rdf = ontology.ontology_rdfxml(p, "onto", "shop")
    assert [x.rsplit("#", 1)[1] for x in re.findall(r'<owl:Class rdf:about="([^"]+)">', rdf)] == classes
    # the binding checklist and the summary name the same entity types
    assert [b["entity_type"] for b in ontology.bindings(p, "src", "shop")] == classes
    renamed = ontology.renamed_names(p, schema="shop")
    assert {(r["table"], r["name"]) for r in renamed if r["kind"] == "entity"} == {(t, e) for t, e in want.items()
                                                                                   if e != ontology.entity_name(t)}
    assert all(r["words"] for r in renamed)


def test_columns_that_differ_only_in_case_get_their_own_property():
    s = _schema({"orders": [("order_id", "int"), ("Customer_ID", "int"), ("customer_id", "int"), ("Amount", "decimal(10,2)"),
                            ("amount", "decimal(10,2)")],
                 "customers": [("customer_id", "int"), ("name", "varchar")]})
    p = Plan(s, {"orders": (["order_id"], "K1"), "customers": (["customer_id"], "K1")},
             [Relationship("orders", ["customer_id"], "customers", ["customer_id"], "R1")])
    parts = _parts(p)
    _references_resolve(parts)
    table = parts["tables/Orders.tmdl"]
    cols = re.findall(r"^\tcolumn (\S+)$", table, re.M)
    assert cols == ["order_id", "Customer_ID", "customer_id_2", "Amount", "amount_2"]
    # each property still reads its own source column
    assert re.findall(r"^\t\tsourceColumn: (\S+)$", table, re.M) == ["order_id", "Customer_ID", "customer_id", "Amount", "amount"]
    # the relationship over the renamed column points at its property
    assert "\tfromColumn: Orders.customer_id_2\n\ttoColumn: Customers.customer_id" in parts["relationships.tmdl"]
    renamed = [(r["table"], r["column"], r["name"], r["shared_with"]) for r in ontology.renamed_names(p, schema="shop")]
    assert renamed == [("orders", "customer_id", "customer_id_2", "Customer_ID"), ("orders", "amount", "amount_2", "Amount")]
    assert [x["name"] for x in ontology.bindings(p, "src", "shop")[0]["properties"]] == cols


def test_a_renamed_key_column_is_the_key_property():
    s = _schema({"t": [("ID", "int"), ("id", "int")]})
    p = Plan(s, {"t": (["id"], "K1")}, [])
    text = _parts(p)["entities/T.tmdl"]
    assert "\tkeyProperty: id_2" in text and "\tproperty id_2" in text and "\tproperty ID" in text


def test_shared_with_a_relationship_named_like_a_table():
    s = _schema({"orders": [("order_id", "int"), ("customer_id", "int")], "customers": [("customer_id", "int")],
                 "orders_has_customers": [("x", "int")]})
    p = Plan(s, {"orders": (["order_id"], "K1"), "customers": (["customer_id"], "K1")},
             [Relationship("orders", ["customer_id"], "customers", ["customer_id"], "R1")])
    parts = _parts(p)
    _references_resolve(parts)
    assert "entities/OrdersHasCustomers.tmdl" in parts                       # a table outranks a relationship
    assert re.findall(r"^entityRelationship (\S+)$", parts["entityRelationships.tmdl"], re.M) == ["OrdersHasCustomers_2"]
    assert [r["kind"] for r in ontology.renamed_names(p, schema="shop")] == ["relationship"]


# ------------------------------------------------------------------ plans without collisions -------------------------

# sha256 of the answers on origin/main 146dd0f, before NAMEFIX3 (tests/golden holds the Turtle and the gold SQL as well)
BEFORE = {
    "shop/Lakehouse/parts": "5ddc2ad3d220a79434c34640c9593a07037e596ccf21e43b063b2e5e3e096784",
    "shop_confirmed/Warehouse/parts": "d76484d02c8439c8c54bc30661d966a75ee1afb1d8162c12141056334504d54c",
    "sap_sd/Lakehouse/parts": "93520be7e680ec046207639127df3ce19af065bbd015ed362f0ce26ca36a49e2",
    "tpch/Lakehouse/parts": "c99934255a725241885ba892a00da49862edac9357c0263ebf49682b273f168d",
    "shop/gold/True/nb": "17046c1d5a72a419994f04fe080f51baec7467b62aacdee18b6e5edbd51a189f",
    "sap_sd/gold/False/nb": "d6f2a86cb996d3042ba44c29abb26e932160fe12853ac28958f2ad6f50c3412c",
    "adventureworks/gold/True/nb": "65a4abc0c497e2083f9a200a5c64d8a7942972219f2da09970a14895a4811782",
    "tpch/gold/False/nb": "0e5a8c1ffc9eb4e74f8753deddb4bb6cf13c86505c3872fa60681ad2aefd8966",
}


def _now(key: str) -> str:
    name, kind, *rest = key.split("/")
    ship = {"source": "orders", "source_cols": ["ship_to_id"], "target": "addresses", "target_cols": ["address_id"]}
    if name == "shop_confirmed":
        p, sch = plan(seed.schema("shop"), keys={"order_items": ["order_id", "line_no"]}, confirmed=[ship]), "shop"
    elif name == "shop":
        p, sch = plan(seed.schema("shop")), "shop"
    elif name == "sap_sd":
        p, sch = plan(sap_sample.schema("sap_sd")), "sap_sd"
    else:
        p, sch = plan(_bench(name)), "dbo"
    if kind == "gold":
        info = {**INFO, "schema": sch}
        return _sha(gold.notebook_source(gold.spec(p, info, dimensions=rest[0] == "True")))
    return _sha(ontology.ontology_parts(p, "onto", schemas_enabled=True, item_kind=kind, schema=sch, **ARGS))


@pytest.mark.parametrize("key", sorted(BEFORE))
def test_plans_without_collisions_send_the_same_bytes_as_before(key):
    assert _now(key) == BEFORE[key]


def test_plans_without_collisions_say_nothing_was_renamed():
    p = plan(seed.schema("shop"))
    assert ontology.renamed_names(p, schema="shop") == []
    assert gold.renamed_views(gold.spec(p, INFO, dimensions=True)) == []
    assert "_2" not in "".join(_parts(p).values())


# ------------------------------------------------------------------ gold views ----------------------------------------

def test_two_tables_whose_views_share_a_lower_case_name_get_their_own_view():
    s = gold.spec(_facts(["Orders", "orders"]), INFO)
    views = {v["fact"]: v for v in s["views"]}
    assert views["orders"]["name"] == "gold.orders" and views["Orders"]["name"] == "gold.orders_2"   # the exact one keeps it
    assert [c["name"] for c in views["Orders"]["constraints"]] == ["orders_2_key_present"]
    assert [f["name"] for f in views["Orders"]["filters"]] == ["orders_2_dim_id_in_dim"]
    assert [c["name"] for c in views["orders"]["constraints"]] == ["orders_key_present"]
    assert re.search(r"FROM `silver`\.`Orders` AS f", gold.select_sql(views["Orders"], "silver"))   # still reads its own table
    sql = [x["sql"] for x in gold.statements(s)]
    created = [re.search(r"MATERIALIZED LAKE VIEW (\S+)", x).group(1) for x in sql]
    assert sorted(created) == ["`gold`.`orders_2`", "`gold`.`orders`"]
    assert sorted(gold.written(s)) == ["gold.orders", "gold.orders_2"]
    said = gold.renamed_views(s)
    assert [(r["view"], r["table"], r["shared_with"]) for r in said] == [("gold.orders_2", "Orders", "orders")]
    assert "stored in lower case" in said[0]["words"]


def test_without_an_exact_name_the_first_view_keeps_it_and_dimension_views_too():
    s = gold.spec(_facts(["ORDERS", "Orders"]), INFO)
    assert [(v["fact"], v["name"]) for v in s["views"]] == [("ORDERS", "gold.orders"), ("Orders", "gold.orders_2")]
    dims = _schema({"Dim": [("dim_id", "int")], "dim": [("dim_id", "int")], "lines": [("line_id", "int"), ("a_id", "int"), ("b_id", "int")]})
    p = Plan(dims, {"Dim": (["dim_id"], "K1"), "dim": (["dim_id"], "K1"), "lines": (["line_id"], "K1")},
             [Relationship("lines", ["a_id"], "Dim", ["dim_id"], "R1"), Relationship("lines", ["b_id"], "dim", ["dim_id"], "R1")])
    s = gold.spec(p, INFO, dimensions=True)
    named = {v["fact"]: v["name"] for v in gold.all_views(s)}
    assert named["dim"] == "gold.dim" and named["Dim"] == "gold.dim_2" and named["lines"] == "gold.lines"
    assert [c["name"] for v in s["dimension_views"] if v["fact"] == "Dim" for c in v["constraints"]] == ["dim_2_key_present"]


def test_rule_names_in_one_view_are_unique():
    s = _schema({"Dim": [("dim_id", "int")], "dim": [("dim_id", "int")],
                 "lines": [("line_id", "int"), ("dim_id", "int"), ("amount", "decimal(10,2)")]})
    p = Plan(s, {"Dim": (["dim_id"], "K1"), "dim": (["dim_id"], "K1"), "lines": (["line_id"], "K1")},
             [Relationship("lines", ["dim_id"], "Dim", ["dim_id"], "R1"), Relationship("lines", ["dim_id"], "dim", ["dim_id"], "R1")])
    v = gold.spec(p, INFO)["views"][0]
    names = [c["name"] for c in v["constraints"]] + [f["name"] for f in v["filters"]]
    assert names == ["lines_key_present", "lines_dim_id_in_dim", "lines_dim_id_in_dim_2"]
    rules = [{"name": "x" * 120}, {"name": "X" * 120}]
    gold._unique_rule_names(rules)                            # a name cut at 120 characters
    assert [r["name"][-2:] for r in rules] == ["xx", "_2"]


# ------------------------------------------------------------------ the dry runs --------------------------------------

@pytest.fixture
def tool(monkeypatch):
    got = {"schema": seed.schema("shop")}
    monkeypatch.setattr(server, "_headers", lambda ctx: {"Authorization": "Bearer test-only"})
    monkeypatch.setattr(server, "_workspace_id", lambda workspace, headers: "11111111-1111-1111-1111-111111111111")
    monkeypatch.setattr(server.auth, "sql", lambda ctx: "sql-token")
    monkeypatch.setattr(server, "_resolve_source", lambda ws, src, headers: {"type": "Lakehouse", "id": "lh-1", "displayName": "shop_lh",
                                                                             "sql_host": "x", "sql_db": "shop_lh", "schemas_enabled": True})
    monkeypatch.setattr(server, "_execute_factory", lambda item, tok: (lambda sql: []))
    monkeypatch.setattr(Schema, "from_sql", classmethod(lambda cls, execute, schema="dbo", with_keys=True: got["schema"]))
    monkeypatch.setattr(server, "_create_ontology", lambda *a, **k: pytest.fail("a dry run must not call Fabric"))
    return got


KEYS = {"dim": ["dim_id"], "Orders": ["line_id"], "orders": ["line_id"]}


def test_create_ontology_dry_run_shows_the_renamed_names_and_sends_only_the_definition(tool):
    tool["schema"] = _facts(["Orders", "orders"]).schema
    out = json.loads(server.create_ontology("Sales", "shop_lh", name="onto", schema="shop", keys=KEYS))
    assert out["dry_run"] is True and "error" not in out
    assert "entities/Orders_2.tmdl" in out["parts"] and "entities/Orders.tmdl" in out["parts"]
    entity = [r for r in out["renamed_names"] if r["kind"] == "entity"]
    assert [(r["table"], r["name"], r["usual"]) for r in entity] == [("orders", "Orders_2", "Orders")]
    draft = json.loads(server.ontology_draft("Sales", "shop_lh", name="onto", schema="shop", keys=KEYS))
    assert draft["renamed_names"] == out["renamed_names"]
    assert "renamed_names" not in json.dumps(draft["rest"]["body"])                 # Krusgraph's note, never sent


def test_dry_runs_without_collisions_have_no_renamed_names(tool):
    out = json.loads(server.create_ontology("Sales", "shop_lh", name="onto", schema="shop"))
    assert "renamed_names" not in out and "error" not in out
    assert "renamed_names" not in json.loads(server.ontology_draft("Sales", "shop_lh", name="onto", schema="shop"))
    assert "renamed_views" not in json.loads(server.gold_views_draft("Sales", "shop_lh", schema="shop"))


def test_gold_views_draft_shows_the_renamed_views(tool):
    tool["schema"] = _facts(["Orders", "orders"]).schema
    out = json.loads(server.gold_views_draft("Sales", "shop_lh", schema="shop", keys=KEYS))
    assert sorted(v["name"] for v in out["views"]) == ["gold.orders", "gold.orders_2"]
    assert [r["view"] for r in out["renamed_views"]] == ["gold.orders_2"]
