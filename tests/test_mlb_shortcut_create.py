"""MLB2 (docs/SMOOTH/MULTI-SOURCE-WORKLOAD.md, round MLB2): the schema shortcuts created on Create, then one plan.

POST /workload/v1/shortcuts/create takes the dry run's request (MLB1, tests/test_mlb_shortcut_plan.py) with dry_run and
the dry run's confirm code. On the synthetic fixture (tests/fixtures/multi_lakehouse.py, layout (b): sap_lh and crm_lh
gathered in sales_product_lh), with a recording fake Fabric that answers the writes and attaches each new shortcut's
source under its name once Fabric "lists" it. What must hold:

- only with dry_run=false and the dry run's confirm code; a dry run (the default) writes nothing;
- exactly two shortcut POSTs, with these exact bodies, each with conflict policy Abort, and never a DELETE, PUT or PATCH;
- a new product lakehouse is made first with enableSchemas true, then the shortcuts go into it;
- a 409 on the second shortcut keeps the first, says so and sends nothing else;
- without OneLake.ReadWrite.All on the sign-in Create answers kind consent naming the scope, and the dry run still works;
- after the wait until the SQL endpoint lists the new schemas, one plan over `a+b` on the product (round MLA).
"""
from __future__ import annotations

import json
from urllib.parse import parse_qs, urlparse

import pytest
import requests
from fixtures import multi_lakehouse as mlh

from fabric_backend import billing, server, shortcut_plan as SP, workload_api as W

ID = {n: it["id"] for n, it in mlh.ITEMS.items()}
A, B = "sap_lh_sap_silver", "crm_lh_crm_silver"
GRANTED = {"OneLake.ReadWrite.All", "Item.ReadWrite.All", "Workspace.Read.All"}


class _Answer:
    def __init__(self, status: int, body: dict | None = None):
        self.status_code, self.headers, self.ok = status, {}, status < 400
        self._body = body if body is not None else {}
        self.text = json.dumps(self._body)
        self.content = self.text.encode()

    def json(self):
        return self._body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}", response=self)


class FakeFabric:
    """Records every write. A shortcut POST is answered 201 (or `fail` for the nth one) and its target is attached to
    the product under the shortcut's name after the next pause, as Fabric lists a new shortcut a while later."""

    def __init__(self, monkeypatch, fail: dict[int, int] | None = None, new_item: str = "aaaaaaaa-0000-0000-0000-0000000000ff"):
        self.mp, self.fail, self.new_item = monkeypatch, fail or {}, new_item
        self.writes: list[tuple[str, str, dict | None]] = []
        self.pending: list[tuple[str, str, tuple]] = []
        self.pauses = 0
        self.names = {it["id"]: n for n, it in mlh.ITEMS.items()}
        monkeypatch.setattr(requests, "post", self.post)
        for verb in ("put", "patch", "delete"):
            monkeypatch.setattr(requests, verb, self._refused(verb.upper()))
        monkeypatch.setattr(W, "_pause", self.pause)

    def _refused(self, verb):
        def f(url, *a, **k):
            self.writes.append((verb, str(url), k.get("json")))
            raise AssertionError(f"MLB2 never sends {verb}: {url}")
        return f

    def post(self, url, *a, json=None, **k):
        url = str(url)
        self.writes.append(("POST", url, json))
        if url.endswith(f"/workspaces/{mlh.WORKSPACE_ID}/lakehouses"):
            self.names[self.new_item] = json["displayName"]
            self.mp.setitem(mlh.LAKEHOUSES, json["displayName"], {})
            self.mp.setitem(mlh.ITEMS, self.new_item, {"id": self.new_item, "displayName": json["displayName"],
                                                       "type": "Lakehouse", "schemas_enabled": True})
            return _Answer(201, {"id": self.new_item, "displayName": json["displayName"], "type": "Lakehouse"})
        if "/shortcuts" in url:
            n = len([w for w in self.writes if "/shortcuts" in w[1]])
            if n in self.fail:
                return _Answer(self.fail[n], {"errorCode": "EntityConflict", "message": "The shortcut already exists."})
            product = self.names[urlparse(url).path.split("/items/")[1].split("/")[0]]
            t = json["target"]["oneLake"]
            source, schema = self.names[t["itemId"]], t["path"].split("/", 1)[1]
            self.pending.append((product, json["name"], mlh.LAKEHOUSES[source][schema]))
            return _Answer(201, json)
        raise AssertionError(f"unexpected POST {url}")

    def pause(self, seconds):
        self.pauses += 1
        for product, name, value in self.pending:
            self.mp.setitem(mlh.LAKEHOUSES[product], name, value)
        self.pending.clear()

    def shortcut_posts(self) -> list[tuple[str, dict]]:
        return [(u, b) for m, u, b in self.writes if m == "POST" and "/shortcuts" in u]


@pytest.fixture
def fx(monkeypatch):
    ws = mlh.install(monkeypatch, "b")
    monkeypatch.setattr(W, "token_scopes", lambda: set(GRANTED))
    real = server._source_schemas
    monkeypatch.setattr(server, "_source_schemas", lambda w, s, c: ws.schemas(mlh.ITEMS[s]["displayName"])
                        if s in mlh.ITEMS and s not in ID.values() else real(w, s, c))
    yield ws
    ws.close()


def _src(name: str, *schemas: str) -> dict:
    return {"workspace": mlh.WORKSPACE_ID, "source": ID[name], "source_name": name, "schemas": list(schemas)}


def _body(product=None, item="m", **more) -> dict:
    s = [_src("sap_lh", "sap_silver"), _src("crm_lh", "crm_silver")]
    return {"workspace": mlh.WORKSPACE_ID, "source": s[0]["source"], "source_name": "sap_lh", "sources": s,
            "product": product, "item_name": item, **more}


def _create(**more) -> dict:
    return W.run_shortcuts_create(W.shortcuts_create_request(_body(**more)))


def _dry(**more) -> dict:
    a = _create(**more)
    assert a["dry_run"] is True and a["create"]["ready"] is True, a["create"]
    return a


def _expected_body(name: str, lakehouse: str, schema: str) -> dict:
    return {"path": "Tables", "name": name,
            "target": {"oneLake": {"workspaceId": mlh.WORKSPACE_ID, "itemId": ID[lakehouse], "path": f"Tables/{schema}"}}}


# ------------------------------------------------------------------------------------------------ the dry run
def test_the_dry_run_writes_nothing_and_hands_a_confirm_code(fx, monkeypatch):
    fake = FakeFabric(monkeypatch)
    a = _dry()
    assert a["confirm"] and a["confirm"].startswith("sc-")
    assert [s["name"] for s in a["shortcuts"]] == [A, B] and a["schema"] == f"{A}+{B}"
    assert "Create the shortcuts makes them, only after you confirm." in " ".join(x["text"] for x in a["lines"])
    assert "scope" not in [x["kind"] for x in a["lines"]]                    # the sign-in carries the scope
    assert fake.writes == []
    # dry_run=false without the code, or with another one: nothing is written
    for confirm in (None, "sc-0000000000000000"):
        b = _create(dry_run=False, confirm=confirm)
        assert b["kind"] == "not_allowed" and "confirm value" in b["error"]
    assert fake.writes == []


def test_the_route_writes_only_with_dry_run_false():
    import inspect
    assert 'f"{PREFIX}/shortcuts/create"' in inspect.getsource(W.routes)
    assert billing.route_writes("shortcuts-create", {"dry_run": False}) is True
    assert billing.route_writes("shortcuts-create", {"dry_run": True}) is False
    assert billing.route_writes("shortcuts-plan", {"dry_run": False}) is False
    with pytest.raises(W.BadRequest, match="dry_run"):
        W.shortcuts_create_request({**_body(), "dry_run": "no"})


# ------------------------------------------------------------------------------------------------ Create
def test_create_sends_exactly_two_shortcuts_with_abort_then_plans_a_plus_b(fx, monkeypatch):
    fake = FakeFabric(monkeypatch)
    code = _dry()["confirm"]
    a = _create(dry_run=False, confirm=code)
    assert "error" not in a, a
    posts = fake.shortcut_posts()
    assert [b for _, b in posts] == [_expected_body(A, "sap_lh", "sap_silver"), _expected_body(B, "crm_lh", "crm_silver")]
    for url, _ in posts:
        u = urlparse(url)
        assert u.path == f"/v1/workspaces/{mlh.WORKSPACE_ID}/items/{ID['sales_product_lh']}/shortcuts"
        assert parse_qs(u.query) == {"shortcutConflictPolicy": ["Abort"]}
    assert [m for m, _, _ in fake.writes] == ["POST", "POST"]                   # no lakehouse made, no DELETE
    assert a["deletes"] == 0 and a["conflict_policy"] == "Abort"
    assert [(c["type"], c["name"], c["id"]) for c in a["created"]] == [
        ("Shortcut", A, f"{ID['sales_product_lh']}/Tables/{A}"), ("Shortcut", B, f"{ID['sales_product_lh']}/Tables/{B}")]
    assert all("token" not in json.dumps(c).lower() for c in a["created"])
    # the wait: Fabric listed the schemas only after a pause; then one plan over a+b on the product (MLA)
    assert fake.pauses >= 1
    assert a["schema"] == f"{A}+{B}"
    assert a["plan"] == {"possible": True, "schema": f"{A}+{B}", "tables": 38, "by_schema": {A: 17, B: 21}}
    assert a["source"] == {"workspace": mlh.WORKSPACE_ID, "source": ID["sales_product_lh"], "source_name": "sales_product_lh",
                           "schema": f"{A}+{B}"}
    words = [x["text"] for x in a["lines"]]
    assert f"Made 2 schema shortcuts in sales_product_lh: {A}, {B}. Nothing copied, nothing deleted." in words
    assert f"One plan over {A}, {B}: 38 tables. Find keys next." in words
    assert all(len(t.split()) <= 25 for t in words)
    # the plan the editor then asks for is the same, through the review route, on the product's one connection
    r = W.run_review(W.review_request({"workspace": mlh.WORKSPACE_ID, "source": ID["sales_product_lh"],
                                       "source_name": "sales_product_lh", "schema": a["schema"]}))
    tables = {t for t in json.dumps(r["map"]).split('"') if t.startswith((f"{A}.", f"{B}."))}
    assert f"{A}.KNA1" in tables and f"{B}.Account" in tables


def test_a_second_create_reuses_what_exists_and_sends_nothing(fx, monkeypatch):
    fake = FakeFabric(monkeypatch)
    _create(dry_run=False, confirm=_dry()["confirm"])
    n = len(fake.writes)
    real = requests.get

    def get(url, *a, **k):              # Fabric now lists the two shortcuts in the product
        if str(url).endswith(f"/items/{ID['sales_product_lh']}/shortcuts"):
            return _Answer(200, {"value": [b for _, b in fake.shortcut_posts()]})
        return real(url, *a, **k)
    monkeypatch.setattr(requests, "get", get)
    again = _create()
    assert [(s["name"], s["state"]) for s in again["shortcuts"]] == [(A, "reused"), (B, "reused")]
    b = _create(dry_run=False, confirm=again["confirm"])
    assert b["created"] == [] and b["exists"] == [A, B] and len(fake.writes) == n
    assert b["plan"]["possible"] is True and b["schema"] == f"{A}+{B}"


def test_a_new_product_lakehouse_is_made_with_schemas_first(fx, monkeypatch):
    fake = FakeFabric(monkeypatch)
    code = _dry(product="new", item="Sales model")["confirm"]
    a = _create(product="new", item="Sales model", dry_run=False, confirm=code)
    assert "error" not in a, a
    first = fake.writes[0]
    assert first == ("POST", f"{server.FABRIC}/v1/workspaces/{mlh.WORKSPACE_ID}/lakehouses",
                     {"displayName": "Sales_model_product", "creationPayload": {"enableSchemas": True},
                      "description": "Made by Krusgraph: the lakehouse where several lakehouses meet as schemas, through shortcuts."})
    posts = fake.shortcut_posts()
    assert len(posts) == 2 and all(f"/items/{fake.new_item}/shortcuts?shortcutConflictPolicy=Abort" in u for u, _ in posts)
    assert a["product"] == {"workspace_id": mlh.WORKSPACE_ID, "item_id": fake.new_item, "name": "Sales_model_product", "made": True}
    assert a["lines"][0]["text"] == "Made the lakehouse Sales_model_product, with schemas."
    assert a["plan"]["possible"] is True and a["plan"]["tables"] == 38


def test_a_new_products_name_is_checked_against_the_workspace(fx, monkeypatch):
    real = requests.get

    def get(url, *a, **k):
        if str(url).rstrip("/").endswith(f"/workspaces/{mlh.WORKSPACE_ID}/items"):
            return _Answer(200, {"value": [{"id": "r-1", "displayName": "m_product", "type": "Report"}]})
        return real(url, *a, **k)
    monkeypatch.setattr(requests, "get", get)
    a = _create(product="new")
    assert a["product"]["error"] == SP.LINES["new_name_taken"] and a["create"]["ready"] is False and a["confirm"] is None


def test_a_409_on_the_second_shortcut_keeps_the_first_and_says_so(fx, monkeypatch):
    fake = FakeFabric(monkeypatch, fail={2: 409})
    a = _create(dry_run=False, confirm=_dry()["confirm"])
    assert a["kind"] == "already_exists"
    assert [c["name"] for c in a["created"]] == [A] and a["exists"] == [A]
    assert a["failed"]["name"] == B and a["failed"]["http"] == 409
    assert f"1 made before it stay: {A}." in a["error"] and "Nothing was overwritten." in a["error"]
    assert a["deletes"] == 0
    assert [m for m, _, _ in fake.writes] == ["POST", "POST"]                    # nothing removed, nothing retried
    assert "plan" not in a


def test_without_the_scope_create_answers_consent_and_the_dry_run_still_works(fx, monkeypatch):
    fake = FakeFabric(monkeypatch)
    monkeypatch.setattr(W, "token_scopes", lambda: {"Item.ReadWrite.All", "Workspace.Read.All"})
    d = _create()
    assert d["dry_run"] is True and len(d["shortcuts"]) == 2
    assert d["scope"] == {"needs": "OneLake.ReadWrite.All", "granted": False}
    assert d["create"]["ready"] is False and "Your sign-in lacks OneLake.ReadWrite.All." in d["create"]["why"]
    assert SP.LINES["scope"] in [x["text"] for x in d["lines"]]
    a = _create(dry_run=False, confirm="sc-anything")
    assert a["kind"] == "consent" and a["scope"] == "OneLake.ReadWrite.All" and a["missing"] == ["OneLake.ReadWrite.All"]
    assert any("OneLake.ReadWrite.All" in s for s in a["entra_steps"])
    assert "nothing was created" in a["error"]
    assert W.STATUS[a["kind"]] == 403
    assert fake.writes == []


def test_a_403_naming_the_scope_from_fabric_is_consent_too(fx, monkeypatch):
    fake = FakeFabric(monkeypatch, fail={1: 403})
    monkeypatch.setattr(W, "token_scopes", lambda: None)                          # unknown: Fabric's answer decides
    real_post = fake.post

    def post(url, *a, json=None, **k):
        r = real_post(url, *a, json=json, **k)
        if r.status_code == 403:
            r.text = '{"errorCode":"InsufficientScopes","message":"The caller does not have the required scope"}'
        return r
    monkeypatch.setattr(requests, "post", post)
    a = _create(dry_run=False, confirm=_dry()["confirm"])
    assert a["kind"] == "consent" and a["created"] == [] and a["not_sent"] == [B]
    assert len(fake.shortcut_posts()) == 1


def test_a_clash_keeps_create_off(fx, monkeypatch):
    fake = FakeFabric(monkeypatch)
    real = requests.get

    def get(url, *a, **k):
        if str(url).endswith("/shortcuts"):
            return _Answer(200, {"value": [{"path": "Tables", "name": A,
                                            "target": {"oneLake": {"workspaceId": "w-x", "itemId": "i-x", "path": "Tables/other"}}}]})
        return real(url, *a, **k)
    monkeypatch.setattr(requests, "get", get)
    d = _create()
    assert d["create"]["ready"] is False and d["confirm"] is None
    a = _create(dry_run=False, confirm=SP.confirm_code(d))
    assert a["kind"] == "not_allowed" and fake.writes == []


def test_the_wait_ends_and_says_so_when_fabric_does_not_list_the_schemas(fx, monkeypatch):
    fake = FakeFabric(monkeypatch)
    monkeypatch.setattr(W, "_schemas_listed", lambda ws, item, names: False)
    a = _create(dry_run=False, confirm=_dry()["confirm"])
    assert "error" not in a and len(a["created"]) == 2
    assert a["plan"]["possible"] is False and "Find keys in a minute" in a["plan"]["why"]
    assert fake.pauses == W.SHORTCUT_WAIT_SECONDS // W.SHORTCUT_POLL_SECONDS
