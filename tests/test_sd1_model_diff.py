"""Round SD1: the dry run of an update of a semantic model shows a diff against the live model, not only the new definition.

A public question (December 2026): "Does the dry run show a diff of the model, or just row counts?" An update replaces
the model's definition (updateDefinition), so what the live model has and the plan lacks leaves it. These tests cover
verify_build.semantic_model_diff (pure: two TMDL definitions in, a structured diff out, by rules) and
create_semantic_model's dry run with a test double for Fabric's getDefinition: the diff when a model of that name
exists, "new item" when none does, and "not compared" with the reason when the definition cannot be read. Synthetic
shop names only. Not run against Fabric.
"""
from __future__ import annotations

import json
import random

import pytest

from fabric_backend import semantic_model as sm, server
from fabric_backend.verify_build import semantic_model_diff
from tests.test_golden import SRC, fabric  # noqa: F401  (fabric: fixture)

MODEL = "shop_model_sd1"


def _tag(*parts: str) -> str:
    return sm._tag(MODEL, *parts)


def tmdl(tables: dict[str, dict], rels: list[dict], tagged: bool = True) -> dict[str, str]:
    """A small TMDL definition: {table: {columns: {name: (dataType, isKey)}, measures: {name: (expression, tag?)}}};
    rels: {from, to, active?, cross?, card?, tag?}. Tagged with Krusgraph's lineageTags unless a tag is given."""
    parts = {}
    for t, spec in tables.items():
        lines = [f"table {t}", f"\tlineageTag: {spec.get('tag') or (_tag('table', t) if tagged else 'hand-' + t)}", ""]
        for m, (expr, *tag) in (spec.get("measures") or {}).items():
            q = f"'{m}'" if " " in m or "%" in m else m
            lines += [f"\tmeasure {q} = {expr}", f"\t\tlineageTag: {tag[0] if tag else _tag('measure', t, m)}", ""]
        for c, (dt, key) in (spec.get("columns") or {}).items():
            lines += [f"\tcolumn {c}", f"\t\tdataType: {dt}"] + (["\t\tisKey"] if key else []) + \
                     [f"\t\tlineageTag: {_tag('column', t, c)}", f"\t\tsourceColumn: {c}", ""]
        lines += [f"\tpartition {t} = entity", "\t\tmode: directLake", "\t\tsource", f"\t\t\tentityName: {t}", "\t\t\tschemaName: shop", ""]
        parts[f"definition/tables/{t}.tmdl"] = "\n".join(lines)
    rel_lines = []
    for r in rels:
        (ft, fc), (tt, tc) = r["from"].split("."), r["to"].split(".")
        rel_lines += [f"relationship {r.get('tag') or _tag('relationship', ft, fc, tt)}"]
        if r.get("active") is False:
            rel_lines.append("\tisActive: false")
        if r.get("cross"):
            rel_lines.append(f"\tcrossFilteringBehavior: {r['cross']}")
        if r.get("card"):
            rel_lines.append(f"\ttoCardinality: {r['card']}")
        rel_lines += [f"\tfromColumn: {r['from']}", f"\ttoColumn: {r['to']}", ""]
    parts["definition/relationships.tmdl"] = "\n".join(rel_lines)
    return parts


BASE_TABLES = {
    "orders": {"columns": {"order_id": ("int64", True), "customer_id": ("int64", False), "amount": ("decimal", False)},
               "measures": {"Revenue": ("SUM(orders[amount])",)}},
    "customers": {"columns": {"customer_id": ("int64", True), "name": ("string", False)}},
    "order_items": {"columns": {"order_id": ("int64", False), "line_no": ("int64", False), "product_id": ("int64", False)}},
    "products": {"columns": {"product_id": ("int64", True)}},
}
BASE_RELS = [{"from": "orders.customer_id", "to": "customers.customer_id"},
             {"from": "order_items.order_id", "to": "orders.order_id"},
             {"from": "order_items.product_id", "to": "products.product_id"}]


def _copy(tables):
    return json.loads(json.dumps(tables))


def test_identical_definitions_change_nothing():
    d = semantic_model_diff(tmdl(BASE_TABLES, BASE_RELS), tmdl(BASE_TABLES, BASE_RELS), model_name=MODEL)
    assert d["changes_nothing"] is True
    assert d["counts"] == {"added": 0, "changed": 0, "removed": 0}
    assert all(not v for verb in ("added", "changed", "removed") for v in d[verb].values())
    assert d["outside_plan"]["items"] == []
    assert d["summary"].startswith("Update would change nothing")


def test_the_example_line_of_the_request():
    """Update would add 2 measures, change 1 relationship, and remove 1 measure added outside the plan: [Margin %]."""
    live_t = _copy(BASE_TABLES)
    live_t["orders"]["measures"]["Margin %"] = ("DIVIDE([Revenue], 2)", "a1b2c3d4-hand-made-in-power-bi")
    plan_t = _copy(BASE_TABLES)
    plan_t["orders"]["measures"] |= {"Order count": ("COUNTROWS(orders)",), "Average order": ("AVERAGE(orders[amount])",)}
    plan_r = [dict(r) for r in BASE_RELS]
    plan_r[2]["active"] = False
    d = semantic_model_diff(tmdl(live_t, BASE_RELS), tmdl(plan_t, plan_r), model_name=MODEL)
    assert d["summary"] == ("Update would add 2 measures, change 1 relationship, and remove 1 measure added outside the plan: "
                            "[Margin %].")
    assert d["changes_nothing"] is False
    assert d["removed"]["measures"] == [{"table": "orders", "measure": "Margin %", "added_outside_krusgraph": True}]
    assert d["outside_plan"]["items"] == [{"kind": "measure", "name": "[Margin %]", "added_outside_krusgraph": True}]
    assert "the update removes these" in d["outside_plan"]["said"]


def test_inactive_relationship_flip_is_a_change_not_an_add_and_remove():
    plan_r = [dict(r) for r in BASE_RELS]
    plan_r[1]["active"] = False
    d = semantic_model_diff(tmdl(BASE_TABLES, BASE_RELS), tmdl(BASE_TABLES, plan_r))
    assert d["added"]["relationships"] == [] and d["removed"]["relationships"] == []
    (ch,) = d["changed"]["relationships"]
    assert ch["from"] == "order_items.order_id" and ch["to"] == "orders.order_id" and ch["active"] is False
    assert ch["changes"] == [{"what": "active", "from": True, "to": False}]
    back = semantic_model_diff(tmdl(BASE_TABLES, plan_r), tmdl(BASE_TABLES, BASE_RELS))
    assert back["changed"]["relationships"][0]["changes"] == [{"what": "active", "from": False, "to": True}]


def test_every_kind_added_removed_and_changed():
    live_t, plan_t = _copy(BASE_TABLES), _copy(BASE_TABLES)
    live_t["categories"] = {"columns": {"category_id": ("int64", True)}}                    # removed table (Krusgraph's)
    plan_t["addresses"] = {"columns": {"address_id": ("int64", True)}}                     # added table
    plan_t["customers"]["columns"]["city"] = ("string", False)                              # added column
    del plan_t["customers"]["columns"]["name"]                                             # removed column
    plan_t["orders"]["columns"]["amount"] = ("double", False)                               # data type changed
    plan_t["order_items"]["columns"]["order_id"] = ("int64", True)                          # key changed
    plan_t["customers"]["measures"] = {"Revenue": ("SUM(orders[amount])",)}                 # measure moved table
    del plan_t["orders"]["measures"]
    live_t["orders"]["measures"]["Orders"] = ("COUNTROWS(orders)",)                         # expression changed
    plan_t["customers"]["measures"]["Orders"] = ("DISTINCTCOUNT(orders[order_id])",)
    live_r = BASE_RELS + [{"from": "products.category_id", "to": "categories.category_id"}]  # removed relationship
    plan_r = [dict(r) for r in BASE_RELS] + [{"from": "customers.address_id", "to": "addresses.address_id"}]   # added
    plan_r[0]["cross"] = "bothDirections"                                                  # cross-filter changed
    plan_r[2]["card"] = "many"                                                             # cardinality changed
    d = semantic_model_diff(tmdl(live_t, live_r), tmdl(plan_t, plan_r), model_name=MODEL)
    assert d["added"]["tables"] == [{"table": "addresses"}]
    assert d["removed"]["tables"] == [{"table": "categories", "added_outside_krusgraph": False}]
    assert [(c["table"], c["column"]) for c in d["added"]["columns"]] == [("customers", "city")]
    assert [(c["table"], c["column"], c["added_outside_krusgraph"]) for c in d["removed"]["columns"]] == [("customers", "name", False)]
    changed_cols = {(c["table"], c["column"]): c["changes"] for c in d["changed"]["columns"]}
    assert changed_cols == {("orders", "amount"): [{"what": "data_type", "from": "decimal", "to": "double"}],
                            ("order_items", "order_id"): [{"what": "key", "from": False, "to": True}]}
    assert [(r["from"], r["to"]) for r in d["added"]["relationships"]] == [("customers.address_id", "addresses.address_id")]
    assert [(r["from"], r["to"], r["added_outside_krusgraph"]) for r in d["removed"]["relationships"]] == \
        [("products.category_id", "categories.category_id", False)]
    rel_changes = {r["from"]: r["changes"] for r in d["changed"]["relationships"]}
    assert rel_changes == {"orders.customer_id": [{"what": "cross_filter", "from": "oneDirection", "to": "bothDirections"}],
                           "order_items.product_id": [{"what": "cardinality", "from": "many-to-one", "to": "many-to-many"}]}
    m = {x["measure"]: x["changes"] for x in d["changed"]["measures"]}
    assert m["Revenue"] == [{"what": "table", "from": "orders", "to": "customers"}]
    assert m["Orders"][0] == {"what": "table", "from": "orders", "to": "customers"}
    assert m["Orders"][1] == {"what": "expression", "from": "COUNTROWS(orders)", "to": "DISTINCTCOUNT(orders[order_id])"}
    assert d["counts"] == {"added": 3, "changed": 6, "removed": 3}
    assert "remove 1 table, 1 column and 1 relationship no longer in the plan: categories, customers[name]," in d["summary"]


def test_a_combined_key_column_is_named_as_one():
    plan_t = _copy(BASE_TABLES)
    plan_t["order_items"]["columns"]["order_line_key"] = ("string", True)
    combined = [{"table": "order_items", "column": "order_line_key", "combines": ["order_id", "line_no"]}]
    d = semantic_model_diff(tmdl(BASE_TABLES, BASE_RELS), tmdl(plan_t, BASE_RELS), combined, model_name=MODEL)
    assert d["added"]["columns"] == [{"table": "order_items", "column": "order_line_key", "data_type": "string", "key": True,
                                      "combined_key": ["order_id", "line_no"]}]
    live_t = _copy(plan_t)
    live_t["order_items"]["columns"]["order_line_key"] = ("string", False)
    d2 = semantic_model_diff(tmdl(live_t, BASE_RELS), tmdl(plan_t, BASE_RELS), combined, model_name=MODEL)
    assert d2["changed"]["columns"] == [{"table": "order_items", "column": "order_line_key",
                                         "changes": [{"what": "key", "from": False, "to": True}], "combined_key": ["order_id", "line_no"]}]


def test_hand_made_or_krusgraph_made_is_read_from_the_lineage_tag():
    live_t = _copy(BASE_TABLES)
    live_t["orders"]["measures"]["Margin %"] = ("DIVIDE([Revenue], 2)", "0f0f0f0f-0000-4000-8000-000000000000")
    live_t["orders"]["measures"]["Old measure"] = ("SUM(orders[amount])",)              # Krusgraph's tag: an earlier plan
    d = semantic_model_diff(tmdl(live_t, BASE_RELS), tmdl(BASE_TABLES, BASE_RELS), model_name=MODEL)
    assert {m["measure"]: m["added_outside_krusgraph"] for m in d["removed"]["measures"]} == {"Margin %": True, "Old measure": False}
    assert d["summary"] == ("Update would remove 1 measure no longer in the plan: [Old measure] and remove 1 measure added "
                            "outside the plan: [Margin %].")
    # without the model's name the origin cannot be told: everything removed counts as outside the plan, never as ours
    d2 = semantic_model_diff(tmdl(live_t, BASE_RELS), tmdl(BASE_TABLES, BASE_RELS))
    assert all(m["added_outside_krusgraph"] for m in d2["removed"]["measures"])


def test_the_order_is_deterministic_whatever_the_input_order():
    live_t = _copy(BASE_TABLES)
    for name in ("Zeta", "alpha", "Mid"):
        live_t["orders"]["measures"][name] = ("1", f"hand-{name}")
    parts = tmdl(live_t, BASE_RELS)
    shuffled = dict(random.Random(7).sample(list(parts.items()), len(parts)))
    a = semantic_model_diff(parts, tmdl(BASE_TABLES, BASE_RELS), model_name=MODEL)
    b = semantic_model_diff(shuffled, tmdl(BASE_TABLES, BASE_RELS), model_name=MODEL)
    assert a == b
    assert [m["measure"] for m in a["removed"]["measures"]] == ["alpha", "Mid", "Zeta"]


def test_no_row_values_and_a_parsed_model_is_accepted():
    from fabric_backend import model_compare
    live = tmdl(BASE_TABLES, BASE_RELS)
    assert semantic_model_diff(model_compare.from_tmdl(live), live) == semantic_model_diff(live, live)
    assert "no AI model, no row values" in semantic_model_diff(live, live)["by"]


# ------------------------------------------------------------------ the dry run, with a test double for Fabric -------

def _model_exists(monkeypatch, fail: Exception | None = None):
    """The workspace lists a semantic model named MODEL (or the listing of models fails); every other lookup as before."""
    real = server.find_item_by_name

    def find(ws, name, headers, types=None):
        if types and "SemanticModel" in types:
            if fail is not None:
                raise fail
            if name == MODEL:
                return {"id": "model-1", "type": "SemanticModel", "displayName": name}
        return real(ws, name, headers) if types is None else real(ws, name, headers, types)
    monkeypatch.setattr(server, "find_item_by_name", find)


def _planned_parts(name: str, **kw) -> dict[str, str]:
    out = json.loads(server.create_semantic_model(**SRC, name=name, **kw))
    assert out["diff_state"] == "new_item" and out["diff"] is None and "omitted" not in out
    return out["parts"]


def test_the_dry_run_of_an_update_has_the_diff(fabric, monkeypatch):
    planned = _planned_parts(MODEL)
    live = dict(planned)
    live["definition/tables/orders.tmdl"] = planned["definition/tables/orders.tmdl"].replace(
        "\tcolumn ", "\tmeasure 'Margin %' = DIVIDE(1, 2)\n\t\tlineageTag: 9a9a9a9a-hand-made\n\n\tcolumn ", 1)
    _model_exists(monkeypatch)
    monkeypatch.setattr(server, "_item_definition_parts", lambda ws, route, iid, headers, fmt=None: dict(live))
    out = json.loads(server.create_semantic_model(**SRC, name=MODEL))
    assert out["diff_state"] == "compared" and out["changes_nothing"] is False
    assert out["diff_summary"] == "Update would remove 1 measure added outside the plan: [Margin %]."
    assert out["diff"]["outside_plan"]["items"] == [{"kind": "measure", "name": "[Margin %]", "added_outside_krusgraph": True}]
    assert out["replaces"]["measures_gone"] == ["orders[Margin %]"]           # n87's fields stay as they were
    assert out["parts"] == planned                                            # and the full definition is still there

    monkeypatch.setattr(server, "_item_definition_parts", lambda ws, route, iid, headers, fmt=None: dict(planned))
    same = json.loads(server.create_semantic_model(**SRC, name=MODEL))
    assert same["changes_nothing"] is True and same["diff"]["counts"] == {"added": 0, "changed": 0, "removed": 0}

    fewer = json.loads(server.create_semantic_model(**SRC, name=MODEL, tables=["orders", "customers"]))
    assert fewer["diff"]["removed"]["tables"] and not any(t["added_outside_krusgraph"] for t in fewer["diff"]["removed"]["tables"])
    assert "no longer in the plan" in fewer["diff_summary"] and "added outside the plan" not in fewer["diff_summary"]


def test_a_new_name_is_a_new_item(fabric):
    out = json.loads(server.create_semantic_model(**SRC, name="shop_model_new"))
    assert out["diff"] is None and out["diff_state"] == "new_item" and "changes_nothing" not in out
    assert out["diff_summary"].startswith("New item")


class _Refused(Exception):
    def __init__(self, status):
        super().__init__(f"HTTP {status}")
        self.response = type("R", (), {"status_code": status})()


@pytest.mark.parametrize("status", [401, 403])
def test_without_the_permission_it_says_not_compared(fabric, monkeypatch, status):
    _model_exists(monkeypatch)

    def refuse(*a, **k):
        raise _Refused(status)
    monkeypatch.setattr(server, "_item_definition_parts", refuse)
    out = json.loads(server.create_semantic_model(**SRC, name=MODEL))
    assert out["diff_state"] == "not_compared" and out["diff"] is None and "changes_nothing" not in out
    assert out["diff_summary"].startswith("Not compared:") and f"HTTP {status}" in out["diff_summary"]
    assert server.MODEL_READ_SCOPE in out["diff_summary"] and out["diff_scope"] == server.MODEL_READ_SCOPE
    assert out["replaces"]["existing"] is True and "could not be read" in out["replaces"]["said"]


def test_a_listing_that_fails_is_not_compared_never_new(fabric, monkeypatch):
    _model_exists(monkeypatch, fail=_Refused(500))
    out = json.loads(server.create_semantic_model(**SRC, name=MODEL))
    assert out["diff_state"] == "not_compared" and "could not be listed" in out["diff_summary"]


def test_refresh_only_sends_no_definition_so_nothing_is_compared(fabric):
    out = json.loads(server.create_semantic_model(**SRC, name="shop_model", refresh=True))
    assert out["mode"] == "refresh_only" and out["diff_state"] == "refresh_only" and out["diff"] is None
