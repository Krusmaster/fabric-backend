"""AT1 (attestation 2.3 and 2.4): what the Krusgraph editor shows when Microsoft Entra refuses the on-behalf-of exchange
for a Conditional Access or multifactor policy, and that the error carries a Reference for support that leads to the
server's log line of that request, on the synchronous route and on a background operation (Prefer: respond-async, how
the editor's call() sends its routes, except /operation and /pipeline-run).

The refusal comes from the real OnBehalfOf with a faked token endpoint, so the path is the one a live refusal takes:
entra.OnBehalfOf -> TokenError -> errors.explain (kind mfa) -> workload_api.for_editor -> reply."""
import json
import time
from types import SimpleNamespace

import pytest
from starlette.applications import Starlette
from starlette.testclient import TestClient

from fabric_backend import entra, errors, operations, registration_store, server as S, workload_api as W

CID = "7c1e2d3f-4a5b-4c6d-8e9f-0a1b2c3d4e5f"
H = W.CORRELATION_HEADER
CLAIMS_CHALLENGE = '{"access_token":{"capolids":{"essential":true,"values":["c0ffee00-0000-0000-0000-000000000001"]}}}'


class _Refused:
    status_code = 400
    headers = {"content-type": "application/json; charset=utf-8"}

    def json(self):
        return {"error": "interaction_required",
                "error_description": "AADSTS50076: Due to a configuration change made by your administrator, or because you "
                                     "moved to a new location, you must use multi-factor authentication to access the resource.\r\n"
                                     "Trace ID: 0000 Correlation ID: 1111 Timestamp: 2026-12-07 10:00:00Z",
                "error_codes": [50076], "suberror": "basic_action", "claims": CLAIMS_CHALLENGE}


@pytest.fixture
def client(monkeypatch):
    import requests
    monkeypatch.setattr(requests, "post", lambda *a, **k: _Refused())
    operations.use_store(registration_store.MemoryStore())
    claims = {"tid": "44444444-0000-0000-0000-000000000004", "oid": "u", "scp": "user_impersonation"}
    monkeypatch.setattr(W, "build_request", lambda b: {**b, "dry_run": True, "workspace": "w", "source_name": "s"})

    def run_build(req):                                       # the first Fabric call of any route asks for its token
        W.log("build_step", outputs=1)
        S._WORKLOAD_TOKENS.get().fabric()
        return {"dry_run": True}
    monkeypatch.setattr(W, "run_build", run_build)
    monkeypatch.setattr(W, "run_build_background", run_build)
    cfg = SimpleNamespace(client_id="app", secret=lambda refresh=False: "the-app-secret", secret_reader=None)
    routes = W.routes(cfg, validator=SimpleNamespace(validate=lambda t: claims), obo=entra.OnBehalfOf(cfg))
    yield TestClient(Starlette(routes=routes), raise_server_exceptions=False)
    operations.use_store(None)


def _lines(capsys):
    return [json.loads(x) for x in capsys.readouterr().out.splitlines() if x.startswith("{")]


def _editor_hint_checks(answer):
    assert answer["kind"] == "mfa"
    assert "AADSTS50076" in answer["error"]
    assert "MCP client" not in answer["hint"]                 # the editor's words: the person signed in to Fabric
    assert "Sign out of Fabric" in answer["hint"] and "cannot ask Fabric" in answer["hint"]
    assert "Conditional Access" in answer["hint"]


def test_an_obo_refusal_for_a_policy_answers_mfa_with_the_editors_hint_and_its_reference(client, capsys):
    r = client.post("/workload/v1/build", json={}, headers={"Authorization": "Bearer user-TOKEN-secret", H: CID})
    assert r.status_code == 401 and r.headers[H] == CID
    a = r.json()
    _editor_hint_checks(a)
    assert a["correlation_id"] == CID
    lines = _lines(capsys)
    failed = [x for x in lines if x.get("event") == "run_failed"]
    assert len(failed) == 1                                    # the one line the reference leads to, with the cause
    assert failed[0]["cid"] == CID and failed[0]["kind"] == "mfa" and failed[0]["error"] == "TokenError"
    assert all(x.get("cid") == CID for x in lines if x.get("krusgraph") == "workload")
    out = json.dumps(lines) + r.text
    assert "user-TOKEN-secret" not in out and "the-app-secret" not in out
    assert "capolids" not in r.text                            # the claims challenge is not handed back (documented)


def test_on_a_background_operation_the_answer_and_the_workers_lines_carry_the_requests_reference(client, capsys):
    head = {"Authorization": "Bearer t", "Prefer": "respond-async"}
    r = client.post("/workload/v1/build", json={}, headers={**head, H: CID})
    assert r.status_code == 202 and r.headers[H] == CID
    op = r.json()["operation_id"]
    until = time.monotonic() + 20
    while time.monotonic() < until:
        s = client.post("/workload/v1/operation", json={"operation_id": op}, headers={**head, H: "poll-0000-0000"}).json()
        if s["status"] == "done":
            break
        time.sleep(0.02)
    assert s["status"] == "done" and s["http"] == 401
    _editor_hint_checks(s["answer"])
    assert s["answer"]["correlation_id"] == CID                # the request's, not the poll's
    lines = _lines(capsys)
    failed = [x for x in lines if x.get("event") == "run_failed"]
    assert len(failed) == 1 and failed[0]["cid"] == CID and failed[0]["kind"] == "mfa"
    assert [x for x in lines if x.get("event") == "op_done"][0]["cid"] == CID


def test_a_background_operation_that_stops_carries_the_reference_too(capsys):
    operations.use_store(registration_store.MemoryStore())
    mark = W._CID.set(CID)
    try:
        def boom():
            raise RuntimeError("detail never shown")
        op = operations.start("build", "o", boom)
    finally:
        W._CID.reset(mark)
    for _ in range(500):
        s = operations.state(op["id"], "o")
        if s["status"] == "done":
            break
        time.sleep(0.01)
    assert s["answer"]["kind"] == "unexpected" and s["answer"]["correlation_id"] == CID
    assert [x for x in _lines(capsys) if x.get("event") == "op_failed"][0]["cid"] == CID
    operations.use_store(None)


def test_an_answer_without_an_error_gets_no_reference_and_mcp_operations_none():
    operations.use_store(registration_store.MemoryStore())
    op = operations.start("app-care", "o", lambda: ({"error": "x", "kind": "no_access"}, 403))   # no request id: an MCP call
    for _ in range(500):
        s = operations.state(op["id"], "o")
        if s["status"] == "done":
            break
        time.sleep(0.01)
    assert "correlation_id" not in s["answer"]
    operations.use_store(None)


def test_the_hint_depends_on_the_surface():
    """The MCP client keeps its own hint; the editor gets EDITOR_HINTS, also on an output's card inside a build."""
    mcp = errors.explain(entra.TokenError("on-behalf-of failed: interaction_required — AADSTS53003: Access has been "
                                          "blocked by Conditional Access policies."))
    assert mcp["kind"] == "mfa" and "MCP client" in mcp["hint"]
    editor = W.for_editor({"outputs": [{"output": "report", "answer": dict(mcp)}], "note": "x"})
    assert editor["outputs"][0]["answer"]["hint"] == W.EDITOR_HINTS["mfa"]
    assert editor["note"] == "x"
    for kind in ("sign_in", "sql_sign_in"):
        assert "MCP client" in errors.HINTS[kind] and "MCP client" not in W.EDITOR_HINTS[kind]
        assert W.for_editor({"error": "e", "kind": kind, "hint": errors.HINTS[kind]})["hint"] == W.EDITOR_HINTS[kind]
    same = {"error": "e", "kind": "no_access", "hint": "h"}
    assert W.for_editor(same) == same
    assert W.for_editor({"kind": "mfa", "hint": "h"}) == {"kind": "mfa", "hint": "h"}   # not an error: left as it was
