"""MLB1 (docs/SMOOTH/MULTI-SOURCE-WORKLOAD.md, round MLB): several lakehouses in the workload editor, the dry run only.

POST /workload/v1/shortcuts/plan answers the schema shortcuts that would gather the picked lakehouses into one
schema-enabled product lakehouse, on the synthetic fixture (tests/fixtures/multi_lakehouse.py, layout (b): sap_lh and
crm_lh). What must hold:

- layout (b) proposes exactly 2 shortcuts, with their names (`<lakehouse>_<schema>`), paths and targets;
- a source or product lakehouse without schemas is refused with a plain reason; none chosen and none suggested is a
  new one; a clash (same name, other target) is named and never renamed; an identical shortcut is reused; at most 10;
- a source in another workspace is allowed;
- the dry run states the scope (missing), conflict policy Abort, nothing deleted, the minute's wait and the identity;
- no POST, PUT, PATCH or DELETE leaves the process, through any requests entry point.
"""
from __future__ import annotations

import pytest
import requests
from fixtures import multi_lakehouse as mlh

from fabric_backend import server, shortcut_plan as SP, workload_api as W

ID = {n: it["id"] for n, it in mlh.ITEMS.items()}
WS2 = "w-other"
CALLS: list[tuple[str, str]] = []


@pytest.fixture(autouse=True)
def _no_write(monkeypatch):
    """Every requests entry point records its method; a write to anything (OneLake, shortcuts, items) fails the test."""
    CALLS.clear()
    real_request = requests.Session.request

    def guard(self, method, url, *a, **k):
        CALLS.append((str(method).upper(), str(url)))
        if str(method).upper() != "GET":
            raise AssertionError(f"MLB1 writes nothing: {method} {url}")
        return real_request(self, method, url, *a, **k)

    def top(method, url, *a, **k):
        CALLS.append((str(method).upper(), str(url)))
        raise AssertionError(f"MLB1 writes nothing: {method} {url}")

    monkeypatch.setattr(requests.Session, "request", guard)
    monkeypatch.setattr(requests, "request", top)
    monkeypatch.setattr(W, "token_scopes", lambda: {"Item.ReadWrite.All", "Workspace.Read.All"})
    yield
    assert mlh.WRITES == []
    assert not [c for c in CALLS if c[0] != "GET"], CALLS
    assert not [c for c in CALLS if c[0] in ("POST", "PUT", "PATCH", "DELETE")
                and ("onelake" in c[1].lower() or "shortcut" in c[1].lower())]


@pytest.fixture
def fx(monkeypatch):
    ws = mlh.install(monkeypatch, "b")
    gets: list[str] = []
    real = requests.get

    def get(url, *a, **k):
        gets.append(str(url))
        return real(url, *a, **k)
    monkeypatch.setattr(requests, "get", get)
    ws.gets = gets
    yield ws
    ws.close()


def _src(name: str, *schemas: str, ws: str = mlh.WORKSPACE_ID) -> dict:
    return {"workspace": ws, "source": ID[name], "source_name": name, "schemas": list(schemas)}


def _ask(*sources, product=None, item="sales model") -> dict:
    body = {"workspace": mlh.WORKSPACE_ID, "source": sources[0]["source"], "source_name": sources[0]["source_name"],
            "sources": list(sources), "product": product, "item_name": item}
    return W.run_shortcuts_plan(W.shortcuts_plan_request(body))


def _product(name: str) -> dict:
    return {"workspace": mlh.WORKSPACE_ID, "source": ID[name], "source_name": name}


def _words(a: dict) -> list[str]:
    return [x["text"] for x in a["lines"]]


# ------------------------------------------------------------------------------------------------ layout (b)
def test_layout_b_proposes_exactly_two_shortcuts_into_the_suggested_product(fx):
    a = _ask(_src("sap_lh", "sap_silver"), _src("crm_lh", "crm_silver"))
    assert a["product"]["name"] == "sales_product_lh" and a["product"]["suggested"] is True      # rule L2
    new = [s for s in a["shortcuts"] if s["state"] == "create"]
    assert [(s["name"], s["path"], s["target"]) for s in new] == [
        ("sap_lh_sap_silver", "Tables", {"oneLake": {"workspaceId": mlh.WORKSPACE_ID, "itemId": ID["sap_lh"], "path": "Tables/sap_silver"}}),
        ("crm_lh_crm_silver", "Tables", {"oneLake": {"workspaceId": mlh.WORKSPACE_ID, "itemId": ID["crm_lh"], "path": "Tables/crm_silver"}}),
    ]
    assert [s["source"]["tables"] for s in new] == [17, 21]
    assert a["refused"] == [] and a["clashes"] == []
    assert a["schema"] == "sap_lh_sap_silver+crm_lh_crm_silver"
    assert "+" not in "".join(s["name"] for s in a["shortcuts"]) and "%" not in "".join(s["name"] for s in a["shortcuts"])
    # what Create would need and do, stated, and that nothing is created now
    assert a["scope"] == {"needs": "OneLake.ReadWrite.All", "granted": False}
    assert a["conflict_policy"] == "Abort" and a["deletes"] == 0 and a["dry_run"] is True
    assert a["create"]["ready"] is False
    kinds = [x["kind"] for x in a["lines"]]
    assert kinds[:4] == ["count", "shortcut", "shortcut", "scope"]
    text = " ".join(_words(a))
    assert "2 schema shortcuts in sales_product_lh. Nothing is copied." in text
    assert "sap_lh_sap_silver → mlh_demo / sap_lh / sap_silver (17 tables), new." in text
    for needle in ("OneLake.ReadWrite.All", "Conflict policy Abort", "nothing is deleted", "up to a minute",
                   "as the model's owner", "Dry run: nothing is created"):
        assert needle in text, needle
    assert a["plan"]["possible"] is False and "once the shortcuts exist" in a["plan"]["why"]
    assert all(len(t.split()) <= 25 for t in _words(a)), [t for t in _words(a) if len(t.split()) > 25]
    assert a["note"] == W.NOTHING_CHANGED
    # read-only: the shortcuts were listed with a GET, nothing else went out
    assert any(u.endswith(f"/items/{ID['sales_product_lh']}/shortcuts") for u in fx.gets)


def test_an_identical_shortcut_is_reused_under_its_own_name(fx, monkeypatch):
    real = requests.get

    def get(url, *a, **k):
        if str(url).endswith(f"/items/{ID['sales_product_lh']}/shortcuts"):
            return mlh._Response({"value": [
                {"path": "Tables", "name": s, "target": {"oneLake": {"workspaceId": mlh.WORKSPACE_ID,
                                                                     "itemId": ID[t.split(".")[0]], "path": f"Tables/{t.split('.')[1]}"}}}
                for (_, s), t in mlh.SHORTCUTS.items()]})
        return real(url, *a, **k)
    monkeypatch.setattr(requests, "get", get)
    a = _ask(_src("sap_lh", "sap_silver"), _src("crm_lh", "crm_silver"))
    assert [(s["name"], s["state"]) for s in a["shortcuts"]] == [("sap", "reused"), ("crm", "reused")]
    assert a["schema"] == "sap+crm" == mlh.EXPECTED["c"]["schema"]
    assert "0 schema shortcuts in sales_product_lh, 2 already there." in " ".join(_words(a))


def test_a_clash_is_named_and_never_renamed(fx, monkeypatch):
    real = requests.get

    def get(url, *a, **k):
        if str(url).endswith("/shortcuts"):
            return mlh._Response({"value": [{"path": "Tables", "name": "sap_lh_sap_silver",
                                             "target": {"oneLake": {"workspaceId": "w-x", "itemId": "i-x", "path": "Tables/other"}}}]})
        return real(url, *a, **k)
    monkeypatch.setattr(requests, "get", get)
    a = _ask(_src("sap_lh", "sap_silver"), _src("crm_lh", "crm_silver"))
    assert [c["name"] for c in a["clashes"]] == ["sap_lh_sap_silver"]
    assert "points elsewhere" in a["clashes"][0]["why"]
    assert [s["name"] for s in a["shortcuts"]] == ["sap_lh_sap_silver", "crm_lh_crm_silver"]     # not renamed
    assert a["schema"] == "crm_lh_crm_silver"
    assert "A name clashes." in a["create"]["why"]


def test_two_proposed_names_that_collide_are_both_refused():
    src = [{"workspace_id": "w", "item_id": "1", "name": "a", "schemas_enabled": True, "chosen": ["b_c"], "schemas": []},
           {"workspace_id": "w", "item_id": "2", "name": "A_b", "schemas_enabled": True, "chosen": ["c"], "schemas": []}]
    a = SP.plan(src, None, "m")
    assert sorted(c["name"] for c in a["clashes"]) == ["A_b_c", "a_b_c"]
    assert a["schema"] == ""


# ------------------------------------------------------------------------------------------------ refusals
def test_a_source_without_schemas_is_refused_with_a_plain_reason(fx, monkeypatch):
    real = server._resolve_source

    def resolve(workspace, source, headers):
        it = real(workspace, source, headers)
        return {**it, "schemas_enabled": False} if it["displayName"] == "crm_lh" else it
    monkeypatch.setattr(server, "_resolve_source", resolve)
    a = _ask(_src("sap_lh", "sap_silver"), _src("crm_lh", "crm_silver"))
    assert [s["name"] for s in a["shortcuts"]] == ["sap_lh_sap_silver"]
    assert a["refused"] == [{"workspace_id": mlh.WORKSPACE_ID, "item_id": ID["crm_lh"], "lakehouse": "crm_lh",
                             "reason": SP.LINES["source_flat"]}]
    assert f"crm_lh: {SP.LINES['source_flat']}" in _words(a)


def test_a_product_without_schemas_is_refused_and_none_means_a_new_one(fx, monkeypatch):
    real = server._resolve_source
    monkeypatch.setattr(server, "_resolve_source", lambda w, s, h: {**real(w, s, h), "schemas_enabled": False}
                        if real(w, s, h)["displayName"] == "silver_lh" else real(w, s, h))
    a = _ask(_src("sap_lh", "sap_silver"), _src("crm_lh", "crm_silver"), product=_product("silver_lh"))
    assert a["product"]["refused"] == SP.LINES["product_flat"] == "Fabric cannot add schemas to this lakehouse. Choose another or a new one."
    assert SP.LINES["product_flat"] in a["create"]["why"]
    # no product lakehouse suggested (the list has none named as a product): a new one, made on Create
    monkeypatch.setattr(W, "_suggest_product", lambda *a: None)
    b = _ask(_src("sap_lh", "sap_silver"), _src("crm_lh", "crm_silver"), item="Sales model 1")
    assert b["product"] == {"name": "Sales_model_1_product", "create": True}
    assert b["lines"][0]["text"] == "New lakehouse Sales_model_1_product, with schemas, made on Create."
    assert len([s for s in b["shortcuts"] if s["state"] == "create"]) == 2


def test_a_chosen_product_with_schemas_is_used_as_chosen(fx):
    a = _ask(_src("sap_lh", "sap_silver"), _src("crm_lh", "crm_silver"), product=_product("gold_lh"))
    assert a["product"]["name"] == "gold_lh" and "suggested" not in a["product"]
    assert len(a["shortcuts"]) == 2


def test_a_source_in_another_workspace_is_allowed(fx, monkeypatch):
    real = server._resolve_source
    monkeypatch.setattr(server, "_workspace_id", lambda w, h: w)
    monkeypatch.setattr(server, "_workspaces", lambda h: [{"id": mlh.WORKSPACE_ID, "name": "mlh_demo"}, {"id": WS2, "name": "crm_ws"}])
    monkeypatch.setattr(server, "_resolve_source", lambda w, s, h: real(mlh.WORKSPACE_ID, s, h))
    a = _ask(_src("sap_lh", "sap_silver"), _src("crm_lh", "crm_silver", ws=WS2))
    crm = a["shortcuts"][1]
    assert crm["target"]["oneLake"]["workspaceId"] == WS2 and crm["state"] == "create"
    assert "crm_lh_crm_silver → crm_ws / crm_lh / crm_silver (21 tables), new." in " ".join(_words(a))


def test_at_most_ten(fx):
    many = [{"workspace": mlh.WORKSPACE_ID, "source": f"lh{i}", "source_name": f"lh{i}", "schemas": ["a", "b"]} for i in range(6)]
    with pytest.raises(W.BadRequest, match="at most 10"):
        W.shortcuts_plan_request({"workspace": "w", "sources": many})
    with pytest.raises(W.BadRequest, match="from 2 to 10"):
        W.shortcuts_plan_request({"workspace": "w", "sources": many * 2})
    with pytest.raises(W.BadRequest, match="from 2 to 10"):
        W.shortcuts_plan_request({"workspace": "w", "sources": many[:1]})
    with pytest.raises(W.BadRequest, match="letters, digits and underscores"):
        W.shortcuts_plan_request({"workspace": "w", "sources": [{**many[0], "schemas": ["a+b"]}, many[1]]})
    # ten in the request, but the product's Tables already holds some: the cap counts those there too
    src = [{"workspace_id": "w", "item_id": str(i), "name": f"lh{i}", "schemas_enabled": True, "chosen": ["s"], "schemas": []}
           for i in range(9)]
    prod = {"workspace_id": "w", "item_id": "p", "name": "p_lh", "schemas_enabled": True, "schemas": [],
            "shortcuts": [{"path": "Tables", "name": "x", "target": {}}, {"path": "Tables", "name": "y", "target": {}}]}
    a = SP.plan(src, prod, "m")
    assert SP.LINES["too_many"] in a["create"]["why"] and SP.LINES["too_many"] in _words(a)


def test_the_route_is_registered_and_read_only():
    import inspect
    assert 'f"{PREFIX}/shortcuts/plan"' in inspect.getsource(W.routes)
    from fabric_backend import billing
    assert billing.route_writes("shortcuts-plan", {"dry_run": False}) is False


def test_schemas_asks_whether_a_lakehouse_has_schemas_only_for_an_added_lakehouse():
    body = {"workspace": "w", "source": "s", "source_name": "s"}
    assert W.schemas_request(body) == body                                                # one source: as before
    assert W.schemas_request({**body, "with_kind": True}) == {**body, "with_kind": True}


def test_new_means_a_new_product_even_when_one_is_suggested(fx):
    a = _ask(_src("sap_lh", "sap_silver"), _src("crm_lh", "crm_silver"), product="new", item="m")
    assert a["product"] == {"name": "m_product", "create": True}
