"""Round DLK1, 22 December 2026: "Is it still Direct Lake?" (fabric_backend/direct_lake.py).

Behind KRUSGRAPH_DLK1 (off by default; off, the create_semantic_model dry run and verify_build are byte for byte as
before). On, both carry a `direct_lake` section: named warnings for views, calculated columns and tables over the rows
guardrail, the model's DirectLakeBehavior as its definition sets it, every SKU's rows limit, and a snippet that sets
DirectLakeOnly for testing (Krusgraph never changes the model). No network: the shop sample's own draft, invented
endpoint answers."""
import json

import pytest

from fabric_backend import direct_lake as dl, seed, semantic_model as sm, server, verify_build as vb
from fabric_backend.infer import plan

WS = "11111111-1111-1111-1111-111111111111"
INFO = {"workspace_id": WS, "item_id": "33333333-3333-3333-3333-333333333333", "item_name": "demo_lh", "item_kind": "Lakehouse",
        "schema": "shop", "sql_endpoint": "h", "sql_db": "demo_lh", "schemas_enabled": True, "onelake_tables_path": ""}


@pytest.fixture
def shop_parts():
    return sm.draft(plan(seed.schema("shop")), INFO, "shop_model", None)["parts"]


# ------------------------------------------------------------------ the module ----------------------------------------

def test_the_switch_is_off_by_default_and_reads_the_usual_words():
    assert dl.on({}) is False and dl.on({"KRUSGRAPH_DLK1": "0"}) is False
    assert all(dl.on({"KRUSGRAPH_DLK1": v}) for v in ("1", "true", "Yes", "on"))


def test_the_shop_sample_is_direct_lake_with_no_blocker(shop_parts):
    out = dl.check(shop_parts, views=[], rows={"orders": 60, "order_items": 150})
    assert out["verdict"] == dl.NO_BLOCKER and out["runs_in_direct_lake"] == "yes" and out["warnings"] == []
    assert out["storage"] == "Direct Lake on SQL"
    assert out["behavior"]["value"] == "Automatic" and out["behavior"]["set"] is False
    assert "Direct Lake, no blocker" in out["said"]
    orders = next(s for s in out["sizes"] if s["table"] == "orders")
    assert orders["rows"] == 60 and orders["smallest_sku"] == "F2" and not orders["over"]
    assert next(s for s in out["sizes"] if s["table"] == "customers")["rows"] is None     # not counted is said, not guessed
    assert "Calendar" not in {s["table"] for s in out["sizes"]}                         # calculated, not Direct Lake
    assert "suggestion" in out and "directLakeBehavior: directLakeOnly" in out["suggestion"]["tmdl"]


def test_the_calendar_is_not_flagged_it_references_no_direct_lake_table(shop_parts):
    assert not [w for w in dl.check(shop_parts, views=[])["warnings"] if w["warning"] == "calculated_table"]


def test_a_planted_view_gives_a_named_warning(shop_parts):
    out = dl.check(shop_parts, views=[("shop", "orders"), ("other", "customers")])
    w = [x for x in out["warnings"] if x["warning"] == "view"]
    assert [x["table"] for x in w] == ["orders"]                       # another schema's customers is not this one
    assert "shop.orders, a view in the SQL analytics endpoint" in w[0]["said"] and "DirectQuery" in w[0]["said"]
    assert out["runs_in_direct_lake"] == "falls_back" and "orders (view)" in out["verdict"]


def test_views_read_from_dict_or_tuple_rows():
    assert dl.views_from([{"TABLE_SCHEMA": "shop", "TABLE_NAME": "v"}, ("dbo", "w")]) == [("shop", "v"), ("dbo", "w")]


def test_a_definition_with_fallback_set_shows_the_setting(shop_parts):
    parts = {**shop_parts, "definition/model.tmdl": shop_parts["definition/model.tmdl"].replace(
        "\tculture: en-US", "\tculture: en-US\n\tdirectLakeBehavior: directLakeOnly", 1)}
    out = dl.check(parts, views=[])
    assert out["behavior"] == {**out["behavior"], "value": "DirectLakeOnly", "set": True}
    assert "directLakeBehavior: directLakeOnly" in out["behavior"]["said"] and "suggestion" not in out
    viewed = dl.check(parts, views=[("shop", "orders")])
    assert viewed["runs_in_direct_lake"] == "fails" and viewed["verdict"].startswith("Queries on the tables named fail")
    dq = {**shop_parts, "definition/model.tmdl": "model Model\n\tDirectLakeBehavior: DirectQueryOnly\n"}
    assert dl.check(dq, views=[])["runs_in_direct_lake"] == "no"


def test_a_calculated_column_in_the_draft_is_a_named_warning(shop_parts):
    t = shop_parts["definition/tables/orders.tmdl"]
    planted = t.replace("\tpartition orders = entity", "\tcolumn 'Order Year' = YEAR(orders[order_date])\n\t\tdataType: int64\n\n"
                                                      "\tpartition orders = entity", 1)
    assert planted != t
    out = dl.check({**shop_parts, "definition/tables/orders.tmdl": planted}, views=[])
    w = [x for x in out["warnings"] if x["warning"] == "calculated_column"]
    assert w == [{**w[0], "table": "orders", "column": "Order Year"}] and "does not support it" in w[0]["said"]


def test_rows_over_a_guardrail_name_the_skus_and_leave_the_choice_to_the_reader(shop_parts):
    out = dl.check(shop_parts, views=[], rows={"order_items": 400_000_000})
    w = out["warnings"][0]
    assert w["warning"] == "rows_guardrail" and w["over"] == ["F2", "F4", "F8", "F16", "F32"]
    assert out["runs_in_direct_lake"] == "depends_on_sku" and out["verdict"].startswith("Direct Lake on F64/FT1/P1 or larger")
    assert [r["rows_per_table_millions"] for r in out["rows_limit_per_sku"]][:6] == [300] * 5 + [1500]
    assert any("Capacity.Read.All" in n for n in out["not_checked"])


def test_security_in_the_endpoint_is_said_as_not_checked_and_views_not_read_say_why(shop_parts):
    out = dl.check(shop_parts, views=None, views_not_read="no connection")
    assert out["not_checked"][0] == "Views: not read (no connection)."
    assert any("Row-level security" in n and "not checked" in n for n in out["not_checked"])


def test_direct_lake_on_onelake_never_falls_back(shop_parts):
    parts = {**shop_parts, "definition/expressions.tmdl": 'expression DatabaseQuery =\n\t\tlet\n\t\t\tdatabase = '
                                                          'AzureStorage.DataLake("https://onelake.dfs.fabric.microsoft.com/x")\n'}
    out = dl.check(parts, views=[("shop", "orders")])
    assert out["storage"] == "Direct Lake on OneLake" and out["verdict"] == dl.NO_BLOCKER
    assert "never falls back" in out["behavior"]["said"]


def test_rows_of_reads_what_the_plan_counted():
    class P:
        profile = {"key_counts": {"orders": {"rows": 60}}}
        checked_keys = {"orders": {"rows": 1}, "customers": {"rows": 10, "how": "rows"}}
    assert dl.rows_of(P()) == {"orders": 60, "customers": 10}


# ------------------------------------------------------------------ the dry run ---------------------------------------

@pytest.fixture
def fabric(monkeypatch, no_live_model, no_workspace_items):
    p = plan(seed.schema("shop"))
    monkeypatch.setattr(server, "_source_inputs", lambda workspace, source, sch, keys, confirmed, ctx: (p, dict(INFO)))
    monkeypatch.setattr(server, "_headers", lambda ctx: {"Authorization": "Bearer test-only"})
    monkeypatch.setattr(server, "_workspace_id", lambda workspace, headers: WS)
    monkeypatch.setattr(server, "_list_items", lambda ws, headers: [])
    monkeypatch.setattr(server, "_model_reads", lambda *a, **k: {"date_range": None, "whole": set(), "said": []})
    monkeypatch.setattr(server, "_model_replacement", lambda *a, **k: None)
    monkeypatch.setattr(server, "_source_schemas", lambda workspace, source, ctx: [{"schema": "shop", "tables": 7}])
    sent = []

    def connected(workspace, source, schema, ctx):
        def execute(sql):
            sent.append(sql)
            return [{"TABLE_SCHEMA": "shop", "TABLE_NAME": v} for v in views]
        return None, execute
    views: list = []
    monkeypatch.setattr(server, "_connected", connected)
    return views, sent


def _dry():
    return server.create_semantic_model("demo", "demo_lh", "shop_model", schema="shop")


def test_off_the_dry_run_is_byte_for_byte_as_before(fabric, monkeypatch):
    views, sent = fabric
    monkeypatch.delenv("KRUSGRAPH_DLK1", raising=False)
    before = _dry()
    monkeypatch.setenv("KRUSGRAPH_DLK1", "0")
    assert _dry() == before and "direct_lake" not in json.loads(before) and sent == []


def test_on_the_dry_run_says_direct_lake_no_blocker_for_the_shop(fabric, monkeypatch):
    views, sent = fabric
    monkeypatch.delenv("KRUSGRAPH_DLK1", raising=False)
    before = json.loads(_dry())
    monkeypatch.setenv("KRUSGRAPH_DLK1", "1")
    out = json.loads(_dry())
    assert out.pop("direct_lake")["verdict"] == dl.NO_BLOCKER and out == before      # nothing else in the answer moves
    assert sent == [dl.VIEWS_SQL]


def test_on_the_dry_run_names_a_planted_view(fabric, monkeypatch):
    views, _sent = fabric
    views.append("orders")
    monkeypatch.setenv("KRUSGRAPH_DLK1", "1")
    d = json.loads(_dry())["direct_lake"]
    assert [w["table"] for w in d["warnings"] if w["warning"] == "view"] == ["orders"]


# ------------------------------------------------------------------ verify_build --------------------------------------

def test_the_verify_line_gets_the_section_and_keeps_its_state(shop_parts):
    actual = {**shop_parts, "definition/model.tmdl": "model Model\n\tdirectLakeBehavior: automatic\n"}
    ln = vb.line("semantic_model", "shop_model", {"differences": [], "checked": {"tables": 8}},
                 state_check=vb.model_state([]))
    state, said = ln["state"], ln["said"]
    server._dl_verify_line(ln, actual, plan(seed.schema("shop")), INFO, lambda sql: [("shop", "orders")], "demo", "demo_lh", "shop", None)
    d = ln["direct_lake"]
    assert ln["state"] == state and ln["said"].startswith(said)
    assert d["behavior"]["set"] is True and d["behavior"]["value"] == "Automatic"
    assert {w["warning"] for w in d["warnings"]} == {"view", "not_framed"}
    assert "Direct Lake: Not Direct Lake for the tables named" in ln["said"]
