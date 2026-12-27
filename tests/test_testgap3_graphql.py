"""2026-12-27, round TESTGAP3: the branches of fabric_backend/graphql.py that no test reached.

Test only; no production code changes. graphql.definition builds the item definition that create_backend sends to
Fabric (POST /v1/workspaces/{ws}/graphQLApis), so the cases are the rules that decide what that definition allows: the
item name and source type it refuses, the tables filter, which actions are enabled (Create and Update only on a writable
Warehouse, SQL database or Azure SQL source, and only on a keyed table; Delete never), the relationships it leaves out
and says so, and the GraphQL names it writes. The plans are built in memory with invented table and column names;
nothing calls Fabric.
"""
from __future__ import annotations

import base64
import json

import pytest

from fabric_backend import graphql, multi_schema
from fabric_backend.infer import Plan, Relationship
from fabric_backend.schema import Column, Schema, Table


def table(name, cols, schema="dbo"):
    return Table(name, [Column(c, "int") for c in cols], schema=schema)


def shop_plan(**kw) -> Plan:
    """alpha (keyed) <- beta (keyed) -> gamma (keyless); beta.gamma_id points at a table without a key."""
    s = Schema({t.name: t for t in (table("alpha", ["alpha_id", "label"]),
                                    table("beta", ["beta_id", "alpha_id", "gamma_id"]),
                                    table("gamma", ["gamma_id", "note"]))})
    rels = [Relationship("beta", ["alpha_id"], "alpha", ["alpha_id"], "R1", "alpha", "betas"),
            Relationship("beta", ["gamma_id"], "gamma", ["gamma_id"], "R1", "gamma", "betas")]
    return Plan(s, keys={"alpha": (["alpha_id"], "K2"), "beta": (["beta_id"], "K2")}, relationships=rels, **kw)


def objects(env: dict) -> dict[str, dict]:
    return {o["graphqlType"]: o for o in graphql.decode(env)["datasources"][0]["objects"]}


# ------------------------------------------------------------------ what definition refuses --------------------------

@pytest.mark.parametrize("name", ["Shop API", "shop-api", "", "Api.v2", "Åsa"])
def test_an_item_name_with_other_than_letters_digits_and_underscores_is_refused(name):
    assert not graphql.valid_item_name(name)
    with pytest.raises(ValueError, match="letters, digits and underscores only"):
        graphql.definition(shop_plan(), name, "ws", "src")


@pytest.mark.parametrize("source_type", ["Lakehouse", "sqlanalyticsendpoint", "", "MirroredDatabase"])
def test_a_source_type_outside_the_four_is_refused(source_type):
    with pytest.raises(ValueError, match="source_type must be one of"):
        graphql.definition(shop_plan(), "Shop_API", "ws", "src", source_type=source_type)


# ------------------------------------------------------------------ actions ------------------------------------------

def test_every_action_is_spelled_out_and_delete_is_never_enabled():
    for source_type in graphql.SOURCE_TYPES:
        for writable in (False, True):
            for o in objects(graphql.definition(shop_plan(), "Shop_API", "ws", "src", source_type, writable)).values():
                assert set(o["actions"]) == {"Query", "Query_by_pk", "Create", "Update", "Delete"}
                assert o["actions"]["Query"] == "Enabled" and o["actions"]["Delete"] == "Disabled"


def test_writable_enables_create_and_update_only_on_a_writable_source_and_a_keyed_table():
    for source_type in ("Warehouse", "SqlDbNative", "AzureSql"):
        objs = objects(graphql.definition(shop_plan(), "Shop_API", "ws", "src", source_type, writable=True))
        assert objs["alpha"]["actions"]["Create"] == objs["alpha"]["actions"]["Update"] == "Enabled"
        assert objs["gamma"]["actions"]["Create"] == objs["gamma"]["actions"]["Update"] == "Disabled"   # no key
    # a SQL analytics endpoint (lakehouse, mirrored database) is read-only whatever `writable` says
    objs = objects(graphql.definition(shop_plan(), "Shop_API", "ws", "src", "SqlAnalyticsEndpoint", writable=True))
    assert {o["actions"]["Create"] for o in objs.values()} == {"Disabled"}
    assert {o["actions"]["Update"] for o in objs.values()} == {"Disabled"}
    # and writable=False writes nothing on a Warehouse either
    objs = objects(graphql.definition(shop_plan(), "Shop_API", "ws", "src", "Warehouse", writable=False))
    assert {o["actions"]["Create"] for o in objs.values()} == {"Disabled"}


def test_query_by_pk_follows_the_key():
    objs = objects(graphql.definition(shop_plan(), "Shop_API", "ws", "src"))
    assert objs["alpha"]["actions"]["Query_by_pk"] == objs["beta"]["actions"]["Query_by_pk"] == "Enabled"
    assert objs["gamma"]["actions"]["Query_by_pk"] == "Disabled"


# ------------------------------------------------------------------ tables and relationships -------------------------

def test_a_relationship_into_a_keyless_table_is_left_out_and_listed():
    env = graphql.definition(shop_plan(), "Shop_API", "ws", "src")
    assert env["skipped_relationships"] == ["beta.gamma_id -> gamma (R1)"]
    objs = objects(env)
    assert [r["field"] for r in objs["beta"]["relationships"]] == ["alpha"]
    assert objs["gamma"]["relationships"] == []
    many, = objs["beta"]["relationships"]
    one, = objs["alpha"]["relationships"]
    assert (many["cardinality"], many["targetObject"], many["sourceFields"], many["targetFields"]) == \
        ("ManyToOne", "dbo.alpha", ["alpha_id"], ["alpha_id"])
    assert (one["cardinality"], one["field"], one["targetObject"]) == ("OneToMany", "betas", "dbo.beta")


def test_the_tables_filter_is_case_insensitive_and_drops_the_links_it_cuts():
    env = graphql.definition(shop_plan(), "Shop_API", "ws", "src", tables=["BETA", "Gamma"])
    assert set(objects(env)) == {"beta", "gamma"}
    # alpha is filtered out: beta's link to it is skipped; gamma has no key: that link is skipped too
    assert env["skipped_relationships"] == ["beta.alpha_id -> alpha (R1)", "beta.gamma_id -> gamma (R1)"]
    assert objects(env)["beta"]["relationships"] == []


def test_an_empty_tables_list_means_every_table():
    assert set(objects(graphql.definition(shop_plan(), "Shop_API", "ws", "src", tables=[]))) == {"alpha", "beta", "gamma"}


def test_a_plan_without_skipped_links_has_no_skipped_list():
    p = shop_plan()
    p.relationships = p.relationships[:1]
    assert "skipped_relationships" not in graphql.definition(p, "Shop_API", "ws", "src")


def test_a_self_reference_gives_both_fields_on_the_one_table():
    s = Schema({"node": table("node", ["node_id", "parent_node_id"])})
    p = Plan(s, keys={"node": (["node_id"], "K2")},
             relationships=[Relationship("node", ["parent_node_id"], "node", ["node_id"], "R2", "parent", "children")])
    rels = objects(graphql.definition(p, "Tree", "ws", "src"))["node"]["relationships"]
    assert [(r["field"], r["cardinality"], r["sourceFields"]) for r in rels] == \
        [("parent", "ManyToOne", ["parent_node_id"]), ("children", "OneToMany", ["node_id"])]


# ------------------------------------------------------------------ the envelope -------------------------------------

def test_the_envelope_carries_the_source_and_a_logical_id_fixed_by_the_name():
    a = graphql.definition(shop_plan(), "Shop_API", "ws-1", "src-1", "Warehouse")
    b = graphql.definition(shop_plan(), "Shop_API", "ws-2", "src-2")
    c = graphql.definition(shop_plan(), "Other_API", "ws-1", "src-1")
    ds = graphql.decode(a)["datasources"][0]
    assert (ds["sourceItemId"], ds["sourceWorkspaceId"], ds["sourceType"]) == ("src-1", "ws-1", "Warehouse")
    assert "format" not in graphql.decode(a)                        # InvalidDefinitionFormat, module docstring

    def platform(env):
        part = next(p for p in env["definition"]["parts"] if p["path"] == ".platform")
        return json.loads(base64.b64decode(part["payload"]))
    assert platform(a)["config"]["logicalId"] == platform(b)["config"]["logicalId"] != platform(c)["config"]["logicalId"]
    assert platform(a)["metadata"] == {"type": "GraphQLApi", "displayName": "Shop_API"}
    assert {p["payloadType"] for p in a["definition"]["parts"]} == {"InlineBase64"}


def test_decode_without_the_definition_part_raises():
    env = graphql.definition(shop_plan(), "Shop_API", "ws", "src")
    env["definition"]["parts"] = [p for p in env["definition"]["parts"] if p["path"] != "graphql-definition.json"]
    with pytest.raises(KeyError, match="graphql-definition.json"):
        graphql.decode(env)


def test_a_combined_plan_keeps_each_table_in_its_own_schema():
    """MLA: a plan over two schemas (multi_schema.combine) names its tables `schema.table`; each object reads its own
    schema's table, and its GraphQL type has no dot."""
    s = multi_schema.combine([Schema({"KNA1": table("KNA1", ["KUNNR"])}, schema="sap"),
                              Schema({"account": table("account", ["account_id"])}, schema="crm")])
    p = Plan(s, keys={"sap.KNA1": (["KUNNR"], "SAP pack"), "crm.account": (["account_id"], "K2")})
    objs = objects(graphql.definition(p, "Combined", "ws", "src"))
    assert {k: o["sourceObject"] for k, o in objs.items()} == {"sap_KNA1": "sap.KNA1", "crm_account": "crm.account"}


# ------------------------------------------------------------------ names --------------------------------------------

@pytest.mark.parametrize("name,expected", [("Order Lines", "Order_Lines"), ("2024_sales", "_2024_sales"),
                                           ("kund-nr", "kund_nr"), ("plain", "plain"), ("", "")])
def test_graphql_name_replaces_what_graphql_does_not_allow(name, expected):
    assert graphql.graphql_name(name) == expected


def test_a_leading_double_underscore_is_stripped_from_the_field_and_a_digit_is_then_prefixed():
    s = Schema({"alpha": table("alpha", ["alpha_id", "__rowid", "__1st"])})
    assert graphql.field(s, "alpha", "__rowid") == "rowid"
    assert graphql.field(s, "alpha", "__1st") == "_1st"
    fm = objects(graphql.definition(Plan(s), "A", "ws", "src"))["alpha"]["fieldMappings"]
    assert fm == {"alpha_id": "alpha_id", "__rowid": "rowid", "__1st": "_1st"}


def test_fieldmappings_list_technical_columns_too():
    """The module docstring: fieldMappings must list every column the SQL endpoint has, technical columns included."""
    t = Table("alpha", [Column("alpha_id", "int"), Column("__SEQUENCE_NUMBER", "bigint")])
    s = Schema({"alpha": t})
    assert "__SEQUENCE_NUMBER" not in t.column_names
    fm = objects(graphql.definition(Plan(s), "A", "ws", "src"))["alpha"]["fieldMappings"]
    assert fm == {"alpha_id": "alpha_id", "__SEQUENCE_NUMBER": "SEQUENCE_NUMBER"}


@pytest.mark.xfail(strict=True, reason="TESTGAP3 finding: graphql.definition gives two source columns the same GraphQL "
                   "field when their names differ only by a character GraphQL does not allow (`kund-nr` and `kund_nr`) "
                   "or by a leading `__` (`__id` and `id`); the GraphQL specification requires the fields of a type to "
                   "have unique names, and nothing in the definition or before it tells the two apart")
@pytest.mark.parametrize("cols", [["alpha_id", "kund-nr", "kund_nr"], ["alpha_id", "__id", "id"]])
def test_two_columns_never_share_one_graphql_field(cols):
    s = Schema({"alpha": table("alpha", cols)})
    fm = objects(graphql.definition(Plan(s, keys={"alpha": (["alpha_id"], "K2")}), "A", "ws", "src"))["alpha"]["fieldMappings"]
    assert len(set(fm.values())) == len(fm), fm
