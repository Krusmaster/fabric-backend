"""Round VL4e (14 December 2026, experimental): the API for GraphQL and the ontology in /app's build, behind
KRUSGRAPH_STUDIO_VIEW (off by default). AP2's doubles: AP1's Entra and synthetic SAP demo (tests/ap1_support.py) and the
in-memory Fabric (tests/ap2_support.py: writes allowed, deletes not). Invented names and ids only.

Checked: with the switch off the dry run offers the same six kinds as before and no request reaches an API for GraphQL
or an ontology. With it on, the two kinds go through the same dry run, confirm (every name the dry run would write,
or nothing), Create and read-back, through the workload's build (create_backend, create_ontology); the six other
cards are the same as with the switch off; the API's two manual portal steps are steps, not done; the ontology's
missing permission is said as kind consent and nothing is written for it; nothing is deleted.
"""
from __future__ import annotations

import json
import time

import pytest

pytest.importorskip("jwt")
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

import ap1_support as s  # noqa: E402
import ap2_support as s2  # noqa: E402
from fabric_backend import flow_state, guided_app, guided_build, guided_studio, workload_api  # noqa: E402

CH = {"workspace": "demo", "source": "demo_lh", "schema": "dbo"}
BUILD = {"workspace": s2.BUILD_WS, "lakehouse": "build_lh"}
SIX = ["silver_notebook", "gold_views", "pipeline", "semantic_model", "report", "data_agent"]
NEW = {"graphql": "demo_lh_api", "ontology": "demo_lh_ontology"}


@pytest.fixture(scope="module")
def keys():
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return priv, priv.public_key()


def _app(monkeypatch, keys, studio: bool):
    flow_state.clear()
    guided_build.BUILDS.clear()
    guided_studio.STUDIO.clear()
    if studio:
        monkeypatch.setenv(guided_studio.ENV, "1")
    else:
        monkeypatch.delenv(guided_studio.ENV, raising=False)
    a, _, fake = s.entra_app(monkeypatch, keys, s.TID)
    fabric = s2.data(monkeypatch)
    c = TestClient(a, base_url=s.ORIGIN, follow_redirects=False)
    c.__enter__()
    assert s.sign_in(c, fake, s.tok(keys[0])).status_code == 302
    return c, fabric


def build(c, body: dict):
    return c.post(guided_app.BUILD, content=json.dumps(body), headers={"Origin": s.ORIGIN, "Content-Type": "application/json"})


def dry(c) -> dict:
    s.step(c, {**CH, "step": "check"})
    r = build(c, {"action": "dry_run", **CH, "target": BUILD})
    assert r.status_code == 200, r.text
    return r.json()


def create(c, v, names=None) -> dict:
    got = build(c, {"action": "confirm", "token": v["token"], "names": names or [x["name"] for x in v["creates"]]}).json()
    if "run" not in got:
        return got
    out = {}
    for it in got["items"]:
        op = build(c, {"action": "create", "run": got["run"], "kind": it["kind"]}).json()
        for _ in range(200):
            st = build(c, {"action": "state", "operation_id": op["operation_id"]}).json()
            if st.get("status") == "done":
                break
            time.sleep(0.05)
        out[it["kind"]] = st["item"]
    return out


def _new_calls(fabric) -> list:
    return [x for x in fabric.calls if "graphQLApis" in x[1] or "ontologies" in x[1] or "GraphQLApi" in x[1]]


def test_off_the_dry_run_offers_the_six_kinds_and_reaches_no_api_or_ontology(monkeypatch, keys):
    monkeypatch.delenv(guided_studio.ENV, raising=False)
    assert [o["kind"] for o in guided_build.outputs("demo_lh", "dbo")] == SIX
    c, fabric = _app(monkeypatch, keys, studio=False)
    try:
        v = dry(c)
        assert [x["kind"] for x in v["items"]] == SIX and len(v["creates"]) == 6
        create(c, v)
        assert _new_calls(fabric) == []
    finally:
        c.__exit__(None, None, None)


def test_on_the_six_other_cards_are_as_with_the_switch_off(monkeypatch, keys):
    c, _ = _app(monkeypatch, keys, studio=False)
    try:
        off = dry(c)["items"]
    finally:
        c.__exit__(None, None, None)
    monkeypatch.delenv("MCP_PUBLIC_URL")                       # server.Auth() reads the environment again
    c, _ = _app(monkeypatch, keys, studio=True)
    try:
        on = dry(c)["items"]
    finally:
        c.__exit__(None, None, None)
    assert [x["kind"] for x in on] == SIX[:5] + ["graphql", "ontology", "data_agent"]
    assert [x for x in on if x["kind"] in SIX] == off


def test_on_the_api_and_the_ontology_go_through_dry_run_confirm_create_and_read_back(monkeypatch, keys):
    c, fabric = _app(monkeypatch, keys, studio=True)
    try:
        v = dry(c)
        cards = {x["kind"]: x for x in v["items"]}
        for kind, name in NEW.items():
            assert cards[kind]["name"] == name and cards[kind]["action"] == "create" and cards[kind]["definition"]
        assert {x["name"] for x in v["creates"]} >= set(NEW.values())
        assert _new_calls(fabric) == [] or all(m == "GET" for m, _ in _new_calls(fabric))   # the dry run wrote nothing
        # confirm is every name the dry run would write, or nothing
        short = [x["name"] for x in v["creates"] if x["name"] not in NEW.values()]
        assert build(c, {"action": "confirm", "token": v["token"], "names": short}).json()["kind"] == "bad_request"
        done = create(c, v)
        api, onto = done["graphql"], done["ontology"]
        assert api["created"][0]["type"] == "GraphQLApi" and onto["created"][0]["type"] == "Ontology"
        assert any("Introspection" in x for x in api["steps"]) and any("Manage permissions" in x for x in api["steps"])
        assert "steps" in api and api["action"] == "create" and api["words"] == "Created."
        assert not any(m == "DELETE" for m, _ in fabric.calls)
        ver = build(c, {"action": "verify"}).json()
        lines = {x["kind"]: x for x in ver["lines"]}
        assert lines["api"]["state"] == "verified"
        assert lines["ontology"]["state"] in ("verified", "differs") and lines["ontology"]["said"]
        st = c.post(guided_app.STUDIO, content=json.dumps({"action": "state"}),
                    headers={"Origin": s.ORIGIN, "Content-Type": "application/json"}).json()
        built = {b["output"] for b in st["built"]}
        assert {"graphql", "ontology"} <= built
        assert {x["kind"] for x in st["verify"]["items"]} >= {"graphql", "ontology"}
    finally:
        c.__exit__(None, None, None)


def test_the_ontologys_missing_permission_is_consent_and_nothing_is_written_for_it(monkeypatch, keys):
    c, fabric = _app(monkeypatch, keys, studio=True)
    try:
        granted = {"Notebook.ReadWrite.All", "DataPipeline.ReadWrite.All", "SemanticModel.ReadWrite.All",
                   "Report.ReadWrite.All", "GraphQLApi.ReadWrite.All", "DataAgent.ReadWrite.All", "Workspace.Read.All",
                   "Lakehouse.ReadWrite.All", "Lakehouse.Read.All"}
        monkeypatch.setattr(workload_api, "token_scopes", lambda: granted)
        v = dry(c)
        onto = next(x for x in v["items"] if x["kind"] == "ontology")
        assert onto["consent"]["scope"].startswith("Item.ReadWrite.All") and onto["consent"]["error"]
        done = create(c, v)
        if "ontology" in done:
            assert done["ontology"]["action"] == "refuse" and done["ontology"]["consent"]
        assert not [x for x in fabric.writes if "ontologies" in x[1].lower()]
        assert [x for x in fabric.writes if "graphqlapis" in x[1].lower()]       # the API, with its permission, is built
    finally:
        c.__exit__(None, None, None)
