"""MLF (docs/SMOOTH/MULTI-SOURCE-WORKLOAD.md, round MLB2's "not done"): the schema shortcuts round MLB2 made, read back.

The editor's Verify what was built (POST /workload/v1/verify, verify_build's rules) now also takes outputs.json's
`shortcuts`. Each one is read back with one GET (OneLake Shortcuts - Get Shortcut) and compared with what its dry run
promised, by rules: present with the same target is verified; missing (Fabric answers 404) differs; present with another
workspace, item, path or kind of target differs, field by field; a read that fails otherwise is not checked, with the
reason. Only GETs: a POST, PUT, PATCH or DELETE fails the test. Fabric is a test double throughout; not run in Fabric.
"""
from __future__ import annotations

import json
from urllib.parse import urlparse

import pytest
import requests
from test_mlb_shortcut_create import A, B, ID, FakeFabric, _create, _dry, fx  # noqa: F401  (fx is a fixture)
from test_n229_verify_build import INFO, MODEL_ID, WS, _review, fabric, rows, shop_plan  # noqa: F401  (fabric, rows: fixtures)

from fabric_backend import server, verify_build as V, workload_api as W
from fixtures import multi_lakehouse as mlh

PRODUCT = "77777777-7777-7777-7777-777777777777"
SAP = "22222222-2222-2222-2222-222222222222"
CRM = "55555555-5555-5555-5555-555555555555"
WS2 = "44444444-4444-4444-4444-444444444444"


def _target(item: str, schema: str, ws: str = WS) -> dict:
    return {"oneLake": {"workspaceId": ws, "itemId": item, "path": f"Tables/{schema}"}}


def _record(name: str, item: str, schema: str, ws: str = WS, **more) -> dict:
    return {"type": "Shortcut", "id": f"{PRODUCT}/Tables/{name}", "name": name, "workspace": WS, "path": "Tables",
            "target": _target(item, schema, ws), **more}


class _Get:
    def __init__(self, status: int, body: dict | None = None):
        self.status_code, self._body = status, body if body is not None else {}
        self.text = json.dumps(self._body)

    def json(self):
        return self._body


class ReadOnlyFabric:
    """Answers each shortcut's GET from `there` ({name: Fabric's answer body, or an int status}); any write fails."""

    def __init__(self, monkeypatch, there: dict):
        self.there, self.gets = there, []
        monkeypatch.setattr(server, "_headers", lambda ctx: {"Authorization": "Bearer test-only"})
        monkeypatch.setattr(requests, "get", self.get)
        for verb in ("post", "put", "patch", "delete"):
            monkeypatch.setattr(requests, verb, self._refused(verb.upper()))

    @staticmethod
    def _refused(verb):
        def f(url, *a, **k):
            raise AssertionError(f"MLF's readback never sends {verb}: {url}")
        return f

    def get(self, url, *a, **k):
        self.gets.append(str(url))
        name = urlparse(str(url)).path.rsplit("/", 1)[1]
        got = self.there.get(name, 404)
        if isinstance(got, BaseException):
            raise got
        return _Get(got, {"errorCode": "Denied", "message": "no"}) if isinstance(got, int) else _Get(200, got)


def _fabric_says(name: str, target: dict) -> dict:
    return {"path": "Tables", "name": name, "target": {"type": "OneLake", **target}}


# ------------------------------------------------------------------ the rules, pure -----------------------------------

def test_present_with_the_same_target_is_verified_ids_and_path_without_regard_to_case():
    rec = _record(A, SAP, "sap_silver")
    got = _fabric_says(A, {"oneLake": {"workspaceId": WS.upper(), "itemId": SAP.upper(), "path": "/Tables/sap_silver/"}})
    ln = V.shortcut_line(rec, got)
    assert ln["state"] == V.VERIFIED and ln["presence"] == "present" and ln["kind"] == "shortcut" and ln["type"] == "Shortcut"
    assert ln["said"].startswith(f"{A} (schema shortcut): matches the dry run. Present, pointing at workspace {WS}")


def test_missing_differs_and_names_what_the_dry_run_made():
    ln = V.shortcut_line(_record(A, SAP, "sap_silver"), None)
    assert ln["state"] == V.DIFFERS and ln["presence"] == "missing"
    assert ln["said"] == (f"{A} (schema shortcut): differs. Missing: Fabric has no shortcut Tables/{A}; the dry run made one to "
                          f"workspace {WS} / item {SAP} / Tables/sap_silver.")


def test_another_item_path_or_kind_of_target_differs_field_by_field():
    rec = _record(A, SAP, "sap_silver")
    other = V.compare_shortcut(rec, _fabric_says(A, _target(CRM, "crm_silver")))
    assert [d.get("field") for d in other["differences"]] == ["itemId", "path"]
    assert other["differences"][0]["said"] == f"Target item differs: the dry run said {SAP}, Fabric has {CRM}."
    ws = V.shortcut_line(rec, _fabric_says(A, _target(SAP, "sap_silver", WS2)))
    assert ws["state"] == V.DIFFERS and "Target workspace differs" in ws["said"] and ws["read_back"]["oneLake"]["workspaceId"] == WS2
    adls = V.shortcut_line(rec, {"path": "Tables", "name": A, "target": {"type": "AdlsGen2", "adlsGen2": {"location": "x"}}})
    assert adls["state"] == V.DIFFERS and "points at a AdlsGen2 target, not at OneLake" in adls["said"]


def test_a_read_that_fails_otherwise_is_not_checked_never_verified():
    ln = V.shortcut_line(_record(A, SAP, "sap_silver"), not_checked="HTTP 403")
    assert ln["state"] == V.NOT_CHECKED and ln["said"] == f"{A} (schema shortcut): not checked. Not read back: HTTP 403."


def test_the_source_names_are_said_when_the_record_has_them():
    rec = _record(A, SAP, "sap_silver", source={"workspace": "ws", "lakehouse": "sap_lh", "schema": "sap_silver"})
    ln = V.shortcut_line(rec, _fabric_says(A, _target(SAP, "sap_silver")))
    assert ln["said"].endswith("Present, pointing at ws / sap_lh / sap_silver as the dry run said.")


# ------------------------------------------------------------------ the GETs ------------------------------------------

def test_each_shortcut_is_one_get_to_its_own_path_and_nothing_is_written(monkeypatch):
    recs = [_record(A, SAP, "sap_silver"), _record(B, CRM, "crm_silver", WS2), _record("c_x", SAP, "x"), _record("d_y", SAP, "y")]
    fake = ReadOnlyFabric(monkeypatch, {A: _fabric_says(A, _target(SAP, "sap_silver")),
                                        B: _fabric_says(B, _target(CRM, "other_schema", WS2)), "d_y": 403})
    lines = W.read_shortcuts_back(W.verify_shortcuts_request(recs))
    assert fake.gets == [f"{server.FABRIC}/v1/workspaces/{WS}/items/{PRODUCT}/shortcuts/Tables/{n}" for n in (A, B, "c_x", "d_y")]
    assert [(ln["item"], ln["state"], ln["presence"]) for ln in lines] == [
        (A, "verified", "present"), (B, "differs", "present"), ("c_x", "differs", "missing"), ("d_y", "not checked", "not read")]
    assert "Target path differs: the dry run said Tables/crm_silver, Fabric has Tables/other_schema." in lines[1]["said"]
    assert "OneLake.Read.All or OneLake.ReadWrite.All" in lines[3]["said"]


def test_a_network_failure_is_one_line_not_checked(monkeypatch):
    ReadOnlyFabric(monkeypatch, {A: requests.ConnectionError("no route")})
    (ln,) = W.read_shortcuts_back(W.verify_shortcuts_request([_record(A, SAP, "sap_silver")]))
    assert ln["state"] == "not checked" and "no route" in ln["said"]


def test_the_request_takes_outputs_json_shortcuts_and_refuses_anything_else():
    assert W.verify_shortcuts_request(None) == []
    rec = _record(A, SAP, "sap_silver", source={"workspace": "ws", "lakehouse": "sap_lh", "schema": "sap_silver"}, token="x")
    (got,) = W.verify_shortcuts_request([rec])
    assert "token" not in got and got["product"] == PRODUCT and got["source"]["lakehouse"] == "sap_lh"
    for bad in ([{**rec, "name": "a+b"}], [{**rec, "id": "x?y/Tables/a"}], [{**rec, "target": {"adlsGen2": {}}}],
                [{**rec, "workspace": "../w"}], "x", [rec] * (W.VERIFY_SHORTCUTS_MAX + 1)):
        with pytest.raises(W.BadRequest):
            W.verify_shortcuts_request(bad)


# ------------------------------------------------------------------ the editor's route ---------------------------------

def _verify_body(created=(), shortcuts=None, review=None) -> dict:
    return {"workspace": WS, "source": PRODUCT, "source_name": "sales_product_lh", "schema": f"{A}+{B}",
            "review": review if review is not None else _review(shop_plan()), "created": list(created),
            **({"shortcuts": shortcuts} if shortcuts is not None else {})}


def test_with_only_shortcuts_built_the_route_verifies_them(monkeypatch):
    ReadOnlyFabric(monkeypatch, {A: _fabric_says(A, _target(SAP, "sap_silver"))})
    out = W.run_verify(W.verify_request(_verify_body(shortcuts=[_record(A, SAP, "sap_silver"), _record(B, CRM, "crm_silver")])))
    assert out["label"].startswith("A check by rules, not a review by AI") and "review_by_ai" not in out
    assert [(x["item"], x["state"]) for x in out["lines"]] == [(A, "verified"), (B, "differs")]
    assert out["counts"] == {"verified": 1, "differs": 1, "not_checked": 0, "items": 2}
    assert out["summary"].startswith("2 items: 1 matches the dry run, 1 differs") and out["writes"] == "nothing: every call is a read"
    assert out["next_steps"] == [] and out["note"].startswith(W.NOTHING_CHANGED)
    # without shortcuts the answer is as before
    empty = W.run_verify(W.verify_request(_verify_body()))
    assert empty["lines"] == [] and "Nothing to verify yet" in empty["summary"]


def test_the_shortcuts_come_first_beside_what_was_built(fabric, monkeypatch):
    real_get = requests.get
    ReadOnlyFabric(monkeypatch, {A: _fabric_says(A, _target(SAP, "sap_silver"))})
    assert requests.get is not real_get
    created = [{"type": "SemanticModel", "id": MODEL_ID, "name": "shop_model", "workspace": WS, "output": "semantic_model"}]
    body = {"workspace": WS, "source": INFO["item_id"], "source_name": "demo_lh", "schema": "shop", "review": _review(fabric.plan),
            "created": created, "shortcuts": [_record(A, SAP, "sap_silver")]}
    out = W.run_verify(W.verify_request(body))
    assert [x["item"] for x in out["lines"]] == [A, "shop_model"] and out["counts"]["items"] == 2
    assert out["lines"][0]["state"] == "verified" and out["result_lines"][0].startswith(f"{A} (schema shortcut): matches the dry run")
    assert out["next_steps"]                                     # the items' next steps are kept


# ------------------------------------------------------------------ end to end with MLB2's Create ----------------------

def test_what_mlb2_created_reads_back_as_verified_then_a_removed_one_as_missing(fx, monkeypatch):
    fake = FakeFabric(monkeypatch)
    made = _create(dry_run=False, confirm=_dry()["confirm"])
    assert "error" not in made and [c["name"] for c in made["created"]] == [A, B]
    assert made["created"][0]["source"] == {"workspace": made["created"][0]["source"]["workspace"], "lakehouse": "sap_lh", "schema": "sap_silver"}
    # Fabric now answers each GET with what was POSTed (the dry run's body), as Get Shortcut returns it
    there = {b["name"]: {**b, "target": {"type": "OneLake", **b["target"]}} for _, b in fake.shortcut_posts()}
    ro = ReadOnlyFabric(monkeypatch, there)
    records = json.loads(json.dumps(made["created"]))            # as outputs.json keeps them
    lines = W.read_shortcuts_back(W.verify_shortcuts_request(records))
    assert [(ln["item"], ln["state"]) for ln in lines] == [(A, "verified"), (B, "verified")]
    assert "sap_lh / sap_silver" in lines[0]["said"]
    assert all(urlparse(u).path.startswith(f"/v1/workspaces/{mlh.WORKSPACE_ID}/items/{ID['sales_product_lh']}/shortcuts/Tables/")
               for u in ro.gets)
    del there[B]                                                  # removed by hand in Fabric
    lines = W.read_shortcuts_back(W.verify_shortcuts_request(records))
    assert [(ln["item"], ln["state"], ln["presence"]) for ln in lines] == [(A, "verified", "present"), (B, "differs", "missing")]
