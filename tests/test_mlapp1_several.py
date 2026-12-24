"""Round MLAPP1: several schemas and several lakehouses in /app (fabric_backend/guided_lakehouses.py).

- The schema step offers the source schemas as tick boxes (two to four, one plan, the SM5 rule); the combined chip says
  "one plan over N schemas"; the step endpoint refuses more than four.
- The source step offers the workspace's lakehouses as tick boxes (two or more; no warehouse or database).
- The shortcuts' dry run reuses rounds MLB1/MLB2 (shortcut_plan, workload_api.run_shortcuts_plan/_create) on the
  synthetic multi-lakehouse fixture, layout (b): sap_lh and crm_lh into sales_product_lh. It names the shortcuts
  (<lakehouse>_<schema>), the product lakehouse, what is refused and why, and the permission; without
  OneLake.ReadWrite.All it says consent and still works. Create sends the dry run's confirm code and makes exactly the
  two shortcuts, then points to the schema step over the product.
- The sample shop shows the same choice on invented lakehouses, marked as the sample, and creates nothing.
"""
from __future__ import annotations

import json

import pytest
from fixtures import multi_lakehouse as mlh

from fabric_backend import guided_app, server, start_flow
from fabric_backend import guided_lakehouses as L
from fabric_backend import shortcut_plan as SP
from fabric_backend import workload_api as W

A, B = "sap_lh_sap_silver", "crm_lh_crm_silver"
GRANTED = {"OneLake.ReadWrite.All", "Item.ReadWrite.All", "Workspace.Read.All"}
BANNED = ("fast", "quick", "saves", "proven", "seamless", "one-click", "the only", "self-learning", "official",
          "integrated with", "works with", "partner", "certified", "stores nothing", "lovable")


# ------------------------------------------------------------------ the schema step -------------------------------

def _schema_view(items):
    return guided_app.view(start_flow.guide(workspace="w", source="lh", step="schema",
                                            options={"step": "schema", "items": items}))


def test_the_schema_step_offers_tick_boxes_over_the_source_schemas():
    v = _schema_view([{"name": "_rsc", "tables": 1}, {"name": "sap", "tables": 18}, {"name": "crm", "tables": 6},
                      {"name": "hr", "tables": 0}, {"name": "silver", "tables": 24}])
    s = v["several"]
    assert s["kind"] == "schemas" and (s["min"], s["max"]) == (2, 4)
    assert [o["label"] for o in s["options"]] == ["sap", "crm"]          # no system, empty or Krusgraph's own schema
    assert s["legend"] == "Several schemas: tick two to four"
    assert s["button"] == "Check one plan over {n} schemas"
    assert "counted on the rows" in s["line"] and "match rules" in s["line"]
    combo = next(x for x in v["choices"] if x["label"] == "sap+crm")
    assert combo["hint"] == "24 tables, one plan over 2 schemas"


def test_one_schema_gets_no_tick_boxes():
    v = _schema_view([{"name": "dbo", "tables": 17}, {"name": "gold", "tables": 7}])
    assert "several" not in v


def test_five_source_schemas_are_all_tickable_and_no_chip_is_made():
    v = _schema_view([{"name": f"s{i}", "tables": 3} for i in range(5)])
    assert len(v["several"]["options"]) == 5
    assert not any("+" in x["label"] for x in v["choices"])


@pytest.mark.parametrize("schema,bad", [("a+b", False), ("a+b+c+d", False), ("a+b+c+d+e", True), ("dbo", False)])
def test_the_step_rule_is_two_to_four(schema, bad):
    assert (L.schema_count_error(schema) is not None) is bad


# ------------------------------------------------------------------ the source step -------------------------------

def test_the_source_step_offers_the_lakehouses_only():
    out = start_flow.guide(workspace="w", step="source", options={"step": "source", "items": [
        {"name": "sap_lh", "hint": "lakehouse"}, {"name": "crm_lh", "hint": "lakehouse"},
        {"name": "wh", "hint": "warehouse"}, {"name": "sales_product_lh", "hint": "lakehouse"}]})
    v = guided_app.view(out)
    s = v["several"]
    assert s["kind"] == "lakehouses" and s["min"] == 2 and s["max"] == SP.MAX_SHORTCUTS
    assert [o["label"] for o in s["options"]] == ["sap_lh", "crm_lh", "sales_product_lh"]
    assert s["legend"] == "Several lakehouses: tick two or more"
    assert s["button"] == "Dry run the shortcuts for {n} lakehouses"
    assert "a dry run comes first" in s["line"]


def test_one_lakehouse_gets_no_tick_boxes():
    out = start_flow.guide(workspace="w", step="source", options={"step": "source", "items": [
        {"name": "lh", "hint": "lakehouse"}, {"name": "wh", "hint": "warehouse"}]})
    assert "several" not in guided_app.view(out)


@pytest.mark.parametrize("data,why", [({"lakehouses": ["a"]}, "two or more"), ({"lakehouses": "a,b"}, "list"),
                                      ({"lakehouses": ["a", "A"]}, "two or more"),
                                      ({"lakehouses": ["a", "b"], "schemas": {"a": ["x+y"]}}, "underscores")])
def test_the_pick_is_read_strictly(data, why):
    with pytest.raises(ValueError, match=why):
        L.picked(data)


# ------------------------------------------------------------------ the dry run and Create, on the fixture ---------

class _Tokens:
    def fabric(self):
        return "fabric-token"

    def sql(self):
        return "sql-token"

    def onelake(self):
        return "onelake-token"

    def powerbi(self):
        return "powerbi-token"


@pytest.fixture
def fx(monkeypatch):
    ws = mlh.install(monkeypatch, "b")
    monkeypatch.setattr(W, "token_scopes", lambda: set(GRANTED))
    ID = {n: it["id"] for n, it in mlh.ITEMS.items()}
    real = server._source_schemas
    monkeypatch.setattr(server, "_source_schemas", lambda w, s, c: ws.schemas(mlh.ITEMS[s]["displayName"])
                        if s in mlh.ITEMS and s not in ID.values() else real(w, s, c))
    yield ws
    ws.close()


def test_the_dry_run_names_the_shortcuts_the_product_and_the_permission(fx, monkeypatch):
    import test_mlb_shortcut_create as T
    fake = T.FakeFabric(monkeypatch)
    v = L.dry_run(_Tokens(), mlh.WORKSPACE, {"lakehouses": ["sap_lh", "crm_lh"]})
    assert v["stage"] == "shortcuts" and v["dry_run"] is True
    assert v["product"] == {"name": "sales_product_lh", "new": False, "suggested": True}
    assert [(e["name"], e["lakehouse"], e["schema"], e["state"]) for e in v["shortcuts"]] == [
        (A, "sap_lh", "sap_silver", "create"), (B, "crm_lh", "crm_silver", "create")]
    assert v["ready"] is True and v["confirm"].startswith("sc-") and v["schema"] == f"{A}+{B}"
    assert v["needs"] == L.WORDS["needs"] and "OneLake.ReadWrite.All" in v["needs"]
    assert "consent" not in v and v["refused"] == []
    assert "counted on the rows" in v["links"]
    assert [p["schema"] for p in v["pick"]] == ["sap_silver", "crm_silver"] and all(p["ticked"] for p in v["pick"])
    assert fake.writes == []


def test_without_the_permission_the_dry_run_says_consent_and_still_works(fx, monkeypatch):
    monkeypatch.setattr(W, "token_scopes", lambda: {"Item.ReadWrite.All"})
    v = L.dry_run(_Tokens(), mlh.WORKSPACE, {"lakehouses": ["sap_lh", "crm_lh"]})
    assert v["consent"] == L.WORDS["consent"] and v["consent"].startswith("Consent needed")
    assert len(v["shortcuts"]) == 2 and v["ready"] is False and v["confirm"] is None
    assert any("lacks OneLake.ReadWrite.All" in w for w in v["why"])


def test_a_lakehouse_without_schemas_is_refused_with_the_reason(fx, monkeypatch):
    monkeypatch.setitem(mlh.ITEMS["crm_lh"], "schemas_enabled", False)
    v = L.dry_run(_Tokens(), mlh.WORKSPACE, {"lakehouses": ["sap_lh", "crm_lh"]})
    assert v["refused"] == [{"lakehouse": "crm_lh", "reason": SP.LINES["source_flat"]}]
    assert [e["name"] for e in v["shortcuts"]] == [A] and v["ready"] is False


def test_unticking_a_schema_leaves_its_shortcut_out(fx):
    v = L.dry_run(_Tokens(), mlh.WORKSPACE, {"lakehouses": ["sap_lh", "crm_lh"], "schemas": {"sap_lh": ["sap_silver"], "crm_lh": []}})
    assert [e["name"] for e in v["shortcuts"]] == [A]
    assert v["refused"] == [{"lakehouse": "crm_lh", "reason": SP.LINES["no_schema"]}]


def test_create_sends_the_two_shortcuts_with_the_confirm_code_then_the_schema_step(fx, monkeypatch):
    import test_mlb_shortcut_create as T
    fake = T.FakeFabric(monkeypatch)
    pick = {"lakehouses": ["sap_lh", "crm_lh"]}
    with pytest.raises(ValueError, match="confirm value"):
        L.create(_Tokens(), mlh.WORKSPACE, pick)
    wrong = L.create(_Tokens(), mlh.WORKSPACE, {**pick, "confirm": "sc-0000000000000000"})
    assert wrong["kind"] == "not_allowed" and fake.writes == []
    code = L.dry_run(_Tokens(), mlh.WORKSPACE, pick)["confirm"]
    v = L.create(_Tokens(), mlh.WORKSPACE, {**pick, "confirm": code})
    assert "error" not in v, v
    assert v["stage"] == "shortcuts_made" and v["product"] == "sales_product_lh" and v["created"] == [A, B]
    assert [m for m, _, _ in fake.writes] == ["POST", "POST"] and v["deletes"] == 0
    assert all("shortcutConflictPolicy=Abort" in u for _, u, _ in fake.writes)
    assert v["next"] == "Next: tick the schemas of sales_product_lh to read as one plan."


def test_create_without_the_permission_answers_consent_and_writes_nothing(fx, monkeypatch):
    import test_mlb_shortcut_create as T
    fake = T.FakeFabric(monkeypatch)
    pick = {"lakehouses": ["sap_lh", "crm_lh"]}
    code = L.dry_run(_Tokens(), mlh.WORKSPACE, pick)["confirm"]
    monkeypatch.setattr(W, "token_scopes", lambda: {"Item.ReadWrite.All"})
    v = L.create(_Tokens(), mlh.WORKSPACE, {**pick, "confirm": code})
    assert v["kind"] == "consent" and v["consent"] == L.WORDS["consent"] and fake.writes == []


# ------------------------------------------------------------------ the sample shop -------------------------------

def test_the_sample_offers_invented_lakehouses_marked_as_the_sample():
    v = L.sample_offer()
    assert v["mode"] == "sample" and v["sample_line"] == L.WORDS["sample"]
    assert [o["label"] for o in v["several"]["options"]] == ["shop_orders_lh", "shop_crm_lh", "shop_files_lh"]
    assert v["several"]["options"][2]["hint"] == "lakehouse, no schemas"


def test_the_samples_dry_run_refuses_the_one_without_schemas_and_creates_nothing():
    v = L.sample_dry_run({"lakehouses": ["shop_orders_lh", "shop_crm_lh", "shop_files_lh"]})
    assert v["mode"] == "sample" and v["ready"] is False and v["confirm"] is None
    assert [e["name"] for e in v["shortcuts"]] == ["shop_orders_lh_sales", "shop_orders_lh_stock", "shop_crm_lh_crm"]
    assert v["refused"] == [{"lakehouse": "shop_files_lh", "reason": SP.LINES["source_flat"]}]
    assert v["product"]["name"] == "shop_product_lh"
    assert [o["label"] for o in v["then"]["several"]["options"]] == ["shop_orders_lh_sales", "shop_orders_lh_stock",
                                                                      "shop_crm_lh_crm"]
    with pytest.raises(ValueError, match="no such lakehouse"):
        L.sample_dry_run({"lakehouses": ["shop_orders_lh", "sap_lh"]})


def test_the_words_are_short_and_plain():
    for k, text in L.WORDS.items():
        assert len(text.split()) <= 25, k
        low = text.lower()
        assert not any(b in low for b in BANNED), (k, text)


# ------------------------------------------------------------------ the endpoints ---------------------------------

pytest.importorskip("jwt")


@pytest.fixture
def app(monkeypatch):
    import ap1_support as s
    from cryptography.hazmat.primitives.asymmetric import rsa
    from starlette.testclient import TestClient
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    hosted, _auth, fake = s.entra_app(monkeypatch, (priv, priv.public_key()))
    s.data(monkeypatch)
    guided_app.LAST.clear()
    guided_app.SAMPLE.clear()
    c = TestClient(hosted, base_url=s.ORIGIN, follow_redirects=False)
    s.sign_in(c, fake, s.tok(priv))
    return {"c": c, "s": s}


def _build(app, body):
    s = app["s"]
    return app["c"].post(guided_app.BUILD, content=json.dumps(body),
                         headers={"Origin": s.ORIGIN, "Content-Type": "application/json"})


def test_the_step_endpoint_refuses_five_schemas(app):
    r = app["s"].step(app["c"], {"workspace": "demo", "source": "demo_lh", "schema": "a+b+c+d+e", "step": "check"})
    assert r.status_code == 400 and "2 to 4 schemas" in r.json()["error"]


def test_the_sample_step_answers_the_invented_lakehouses_and_their_dry_run(app):
    s = app["s"]
    v = s.step(app["c"], {"sample": True, "step": "several"}).json()
    assert v["stage"] == "several" and v["mode"] == "sample"
    d = s.step(app["c"], {"sample": True, "step": "several", "lakehouses": ["shop_orders_lh", "shop_crm_lh"]}).json()
    assert d["stage"] == "shortcuts" and d["ready"] is False and len(d["shortcuts"]) == 3
    r = s.step(app["c"], {"sample": True, "step": "several", "workspace": "demo", "lakehouses": ["shop_orders_lh", "shop_crm_lh"]})
    assert r.status_code == 400


def test_the_build_endpoint_takes_the_shortcuts_actions(app, monkeypatch):
    seen = []
    monkeypatch.setattr(L, "dry_run", lambda tokens, ws, data: seen.append((ws, data["lakehouses"])) or {"stage": "shortcuts"})
    assert _build(app, {"action": "shortcuts", "workspace": "demo", "lakehouses": ["a", "b"]}).json() == {"stage": "shortcuts"}
    assert seen == [("demo", ["a", "b"])]
    assert _build(app, {"action": "shortcuts", "lakehouses": ["a", "b"]}).status_code == 400
    r = _build(app, {"action": "shortcuts_create", "workspace": "demo", "lakehouses": ["a", "b"]})
    assert r.status_code == 400 and "confirm value" in r.json()["error"]
    assert _build(app, {"action": "shortcuts", "sample": True, "lakehouses": ["a", "b"]}).json()["kind"] == "sample"
