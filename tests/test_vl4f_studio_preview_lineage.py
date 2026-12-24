"""Round VL4f (14 December 2026, experimental): preview answers and lineage in the studio view, read-only.

With KRUSGRAPH_STUDIO_VIEW on, AP2's dry run asks create_semantic_model for VL3's preview answers (strict mode) and the
view keeps them without any group label (studio_state.preview_section: numbers only); the view's Lineage stage reads
the lineage tool (server.lineage, read-only) with the person's own sign-in. With the switch off the dry run's request
is what it was, the workload API ignores a `preview` key as before, and the endpoint's `lineage` action is the site's
404 like the rest of the route. Invented names only: the shop sample (VL3's sqlite copy) and the synthetic SAP demo.
"""
from __future__ import annotations

import json

import pytest

from fabric_backend import studio_state as ss

pytest.importorskip("jwt")
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

import ap1_support as s  # noqa: E402
import ap2_support as s2  # noqa: E402
from fabric_backend import guided_app, guided_build, guided_studio, server, workload_api  # noqa: E402
from test_vl3_preview_answers import shop_preview  # noqa: E402,F401  (the shop's preview on sqlite)

CH = {"workspace": "demo", "source": "demo_lh", "schema": "dbo"}
BUILD = {"workspace": s2.BUILD_WS, "lakehouse": "build_lh"}


# ------------------------------------------------------------------ preview answers: numbers only -------------------

def test_preview_section_keeps_numbers_and_rules_never_a_group_label(shop_preview):
    _, _, out = shop_preview
    labels = {str(g["group"]) for a in out["answers"] for g in ((a.get("answer") or {}).get("top") or [])}
    assert labels, "the shop's preview groups by a dimension"
    sec = ss.preview_section(out)
    text = json.dumps(sec)
    assert sec["status"] == "given" and len(sec["items"]) == len(out["answers"])
    assert not [x for x in labels if json.dumps(x) in text]
    for it in sec["items"]:
        assert not {"top", "rest", "labels", "answer", "expression", "sql"} & set(it)
        assert set(it["fan_out"]) <= {"verdict", "joins", "trap"}
        assert all(p["rule"] and "rule_words" in p for p in it["path"])
    by = {a["measure"]: a for a in out["answers"]}
    for it in sec["items"]:
        assert it["value"] == (by[it["measure"]]["answer"] or {}).get("value")
    assert sec["labels"].startswith("left out")


def test_preview_section_without_an_answer_is_not_computed():
    assert ss.preview_section(None)["status"] == "not_computed"
    assert ss.preview_section({"error": "x"})["status"] == "not_computed"


def test_no_personal_column_is_summed_or_grouped_in_what_the_view_keeps():
    from fabric_backend import preview_answers as pa, privacy, semantic_model as sm, seed
    from fabric_backend.infer import plan
    p = plan(seed.schema("shop"))
    personal = {f"{t}.{c}".lower() for (t, c) in privacy.personal_columns(p.schema)}
    assert personal, "the shop sample has columns that look like personal data"
    measures = sm.draft(p, {"schema": "shop"})["summary"]["measures"]
    sec = ss.preview_section(pa.preview(p, measures, lambda sql: [{"row_count": 10, "answer": 5}]))
    for it in sec["items"]:
        g = it.get("grouped_by") or {}
        assert f"{g.get('table', '')}.{g.get('column', '')}".lower() not in personal
    assert all(x["column"].lower() in personal or x["rule"] == "strict" for x in sec["excluded_columns"])


# ------------------------------------------------------------------ the request: unchanged with the switch off ------

def _outputs(**kw):
    return workload_api.build_request({"workspace": "w", "source": "s", "schema": "dbo", "review": {},
                                       "outputs": [{"kind": "semantic_model", "name": "m", **kw}]})


def test_the_workload_api_ignores_preview_with_the_switch_off(monkeypatch):
    monkeypatch.delenv(guided_studio.ENV, raising=False)
    try:
        req = _outputs(preview=True)
    except workload_api.BadRequest:
        pytest.skip("this request shape needs more fields")
    assert "preview" not in req["outputs"][0]
    monkeypatch.setenv(guided_studio.ENV, "1")
    assert _outputs(preview=True)["outputs"][0]["preview"] is True


# ------------------------------------------------------------------ through /app -----------------------------------

@pytest.fixture(scope="module")
def keys():
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return priv, priv.public_key()


def _client(monkeypatch, keys, studio: bool = True):
    from fabric_backend import flow_state
    flow_state.clear()
    guided_build.BUILDS.clear()
    guided_studio.STUDIO.clear()
    if studio:
        monkeypatch.setenv(guided_studio.ENV, "1")
    else:
        monkeypatch.delenv(guided_studio.ENV, raising=False)
    a, auth, fake = s.entra_app(monkeypatch, keys, s.TID)
    fabric = s2.data(monkeypatch)
    return a, fake, fabric


@pytest.fixture
def app(monkeypatch, keys):
    a, fake, fabric = _client(monkeypatch, keys)
    c = TestClient(a, base_url=s.ORIGIN, follow_redirects=False)
    c.__enter__()
    assert s.sign_in(c, fake, s.tok(keys[0])).status_code == 302
    yield c, fabric
    c.__exit__(None, None, None)


def studio(c, body: dict):
    return c.post(guided_app.STUDIO, content=json.dumps(body), headers={"Origin": s.ORIGIN, "Content-Type": "application/json"})


def dry(c):
    r = c.post(guided_app.BUILD, content=json.dumps({"action": "dry_run", **CH, "target": BUILD}),
               headers={"Origin": s.ORIGIN, "Content-Type": "application/json"})
    assert r.status_code == 200, r.text
    return r.json()


def stage(st: dict, sid: str) -> dict:
    return next(x for x in st["stages"] if x["id"] == sid)


LINEAGE = {"source": {"name": "demo_lh", "schema": "dbo"},
           "nodes": [{"id": "table:sap_vbak", "kind": "table", "name": "dbo.sap_vbak"},
                     {"id": "table:sap_vbap", "kind": "table", "name": "dbo.sap_vbap"},
                     {"id": "semantic_model:Sales model", "kind": "semantic_model", "name": "Sales model", "item_id": "i-1"}],
           "edges": [{"from": "table:sap_vbak", "to": "semantic_model:Sales model", "via": "table", "certain": True},
                     {"from": "table:sap_vbap", "to": "semantic_model:Sales model", "via": "table", "certain": False}],
           "used_by": {}, "unused_tables": ["sap_kna1"], "skipped": [{"item": "x", "why": "no access"}],
           "summary": "2 tables used by 1 semantic model(s)"}


def test_the_dry_run_with_the_switch_on_keeps_preview_answers_without_labels(app, monkeypatch):
    c, fabric = app
    seen, reqs = {}, []
    real, run = server.create_semantic_model, workload_api.run_build_many
    monkeypatch.setattr(workload_api, "run_build_many", lambda req: reqs.append(req) or run(req))

    def spy(*a, **kw):
        seen.setdefault("preview", []).append(kw.get("preview"))
        return real(*a, **kw)
    monkeypatch.setattr(server, "create_semantic_model", spy)
    s.step(c, {**CH, "step": "check"})
    dry(c)
    assert True in seen.get("preview", []), seen
    assert [o["kind"] for r in reqs for o in r["outputs"] if o.get("preview")] == ["semantic_model"]
    before = list(fabric.writes)
    st = studio(c, {"action": "state"}).json()
    assert fabric.writes == before
    pa = st["preview_answers"]
    assert pa["status"] == "given" and "items" in pa
    assert '"top"' not in json.dumps(pa) and '"rest"' not in json.dumps(pa)


def test_the_dry_run_with_the_switch_off_asks_for_no_preview(monkeypatch, keys):
    a, fake, _ = _client(monkeypatch, keys, studio=False)
    seen, reqs = [], []
    real, run = server.create_semantic_model, workload_api.run_build_many
    monkeypatch.setattr(server, "create_semantic_model", lambda *x, **kw: seen.append(kw.get("preview")) or real(*x, **kw))
    monkeypatch.setattr(workload_api, "run_build_many", lambda req: reqs.append(json.dumps(req, sort_keys=True, default=str)) or run(req))
    with TestClient(a, base_url=s.ORIGIN, follow_redirects=False) as c:
        s.sign_in(c, fake, s.tok(keys[0]))
        s.step(c, {**CH, "step": "check"})
        dry(c)
    assert seen and not any(seen)
    assert reqs and not any('"preview"' in r for r in reqs)        # AP2's request is what it was before the round
    assert len(guided_studio.STUDIO) == 0


def test_lineage_is_read_on_request_and_drawn_as_items_on_tables(app, monkeypatch):
    c, fabric = app
    calls = []

    def lineage(workspace, source, schema="dbo", **kw):
        calls.append((workspace, source, schema, server._WORKLOAD_TOKENS.get() is not None))
        return json.dumps(LINEAGE)
    monkeypatch.setattr(server, "lineage", lineage)
    before = studio(c, {"action": "state"}).json()
    assert stage(before, "lineage")["next"] is None                    # nothing read: nothing to read lineage for
    assert studio(c, {"action": "lineage"}).json()["kind"] == "not_found" and calls == []
    s.step(c, {**CH, "step": "check"})
    st = studio(c, {"action": "state"}).json()
    lin = stage(st, "lineage")
    assert lin["status"] == "not_started" and lin["next"] == {"action": "read_lineage", "label": "Read lineage", "writes": False}
    writes = list(fabric.writes)
    assert studio(c, {"action": "lineage"}).json() == {"read": True}
    assert calls == [("demo", "demo_lh", "dbo", True)] and fabric.writes == writes
    st = studio(c, {"action": "state"}).json()
    lin = stage(st, "lineage")
    assert lin["status"] == "checked" and lin["line"] == "1 item build on 2 tables; 1 item could not be read"
    assert lin["next"]["action"] == "read_lineage"
    assert {"id": "semantic_model:Sales model", "type": "item", "kind": "semantic_model", "name": "Sales model"} in st["graph"]["nodes"]
    assert sum(1 for e in st["graph"]["edges"] if e["type"] == "builds_on") == 2
    assert st["lineage"]["unused_tables"] == ["sap_kna1"] and st["lineage"]["skipped"] == 1
    assert "i-1" not in json.dumps(st)                                   # the item id is not kept


def test_a_lineage_error_is_a_failed_stage_with_its_reason(app, monkeypatch):
    c, _ = app
    monkeypatch.setattr(server, "lineage", lambda *a, **k: json.dumps(
        {"error": "You have no access to that workspace.", "kind": "no_access", "hint": "Ask for Viewer."}))
    s.step(c, {**CH, "step": "check"})
    got = studio(c, {"action": "lineage"}).json()
    assert got["read"] is False and got["kind"] == "no_access"
    lin = stage(studio(c, {"action": "state"}).json(), "lineage")
    assert lin["status"] == "failed" and lin["reason"] == "You have no access to that workspace."


def test_the_lineage_action_is_the_sites_404_with_the_switch_off(monkeypatch, keys):
    a, fake, _ = _client(monkeypatch, keys, studio=False)
    with TestClient(a, base_url=s.ORIGIN, follow_redirects=False) as c:
        s.sign_in(c, fake, s.tok(keys[0]))
        r = studio(c, {"action": "lineage"})
        assert r.status_code == 404


def test_read_lineage_is_a_read_on_the_closed_list():
    assert ss.NEXT_ACTIONS["read_lineage"] is False
    with pytest.raises(ValueError):
        ss.check_stage({"id": "lineage", "status": "checked", "line": "x", "next": {"action": "read_lineage", "label": "x", "writes": True}})
