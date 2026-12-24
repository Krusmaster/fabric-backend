"""Round SWV1 (22 December 2026): the Clean up view in /app and in the Krusgraph item (guided_cleanup.py), behind
KRUSGRAPH_SWEEP and KRUSGRAPH_SWEEP_APPLY.

Covered: with the switch off /app's page is byte for byte as before, its route and files are the site's 404, the
workload has no /cleanup route and its /access answer is as before; with the switch on the view lists the cost
sweep's findings (the reason, the counted evidence, what Krusgraph cannot see) and, with the apply switch too, a yes or
no per schedule; the dry run writes nothing; the confirm needs the typed words and sends only the PATCHes the dry run
announced (a request it did not announce is refused before it leaves the process); the receipt's Undo puts the previous
schedule back; a missing permission is explained in plain words, with the documented call to copy, and the dry run
still works; the view's words name no tool and claim no deletion. Fabric and Power BI are faked (tests/swv1_support.py);
nothing reaches the network."""
from __future__ import annotations

import json
import pathlib

import pytest

pytest.importorskip("jwt")
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

import ap1_support as s  # noqa: E402
import swv1_support as f  # noqa: E402
from fabric_backend import guided_app, guided_cleanup as C, server, sweep_apply, sweep_readers, workload_api  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
BY = "Alpha Tester"


def _env(monkeypatch, sweep=False, apply=False):
    for name, on in ((sweep_readers.FLAG, sweep), (sweep_apply.FLAG, apply)):
        if on:
            monkeypatch.setenv(name, "1")
        else:
            monkeypatch.delenv(name, raising=False)


@pytest.fixture(autouse=True)
def _fresh():
    C.HELD.clear()
    yield
    C.HELD.clear()


@pytest.fixture(scope="module")
def keys():
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return priv, priv.public_key()


def _page(monkeypatch, keys, **switches):
    _env(monkeypatch, **switches)
    monkeypatch.delenv("MCP_PUBLIC_URL", raising=False)
    a, _, fake = s.entra_app(monkeypatch, keys)
    c = TestClient(a, base_url=s.ORIGIN, follow_redirects=False)
    assert s.sign_in(c, fake, s.tok(keys[0])).status_code == 302
    r = c.get(guided_app.PATH)
    assert r.status_code == 200
    return r.text, dict(r.headers), c


def post(c, body):
    return c.post(guided_app.CLEANUP, content=json.dumps(body), headers={"Origin": s.ORIGIN, "Content-Type": "application/json"})


# ------------------------------------------------------------------ switched off: as before ------------------------

def test_off_the_page_route_and_files_are_as_before(monkeypatch, keys):
    off, h_off, c = _page(monkeypatch, keys)
    monkeypatch.setattr(C, "page_parts", lambda: None)
    without, h_without, _ = _page(monkeypatch, keys)
    assert off == without and h_off["content-security-policy"] == h_without["content-security-policy"]
    assert "cleanup" not in off and "Clean up" not in off
    for path in ("/static/cleanup/cleanup.js", "/static/cleanup/cleanup.css"):
        r, other = c.get(path), c.get("/static/no-such-file.js")
        assert r.status_code == other.status_code == 404 and r.text == other.text
    for method in ("GET", "POST", "PUT", "DELETE"):
        r = c.request(method, guided_app.CLEANUP, content=b'{"action":"workspaces"}',
                      headers={"Origin": s.ORIGIN, "Content-Type": "application/json"})
        other = c.request(method, "/app/api/no-such-route", content=b"{}",
                          headers={"Origin": s.ORIGIN, "Content-Type": "application/json"})
        assert r.status_code == other.status_code == 404 and r.text == other.text == "not found"


def test_the_apply_switch_alone_shows_nothing(monkeypatch, keys):
    off, _, _ = _page(monkeypatch, keys)
    apply_only, _, c = _page(monkeypatch, keys, apply=True)          # the view needs KRUSGRAPH_SWEEP first
    assert apply_only == off
    assert post(c, {"action": "workspaces"}).status_code == 404


def test_off_the_workload_has_no_route_and_access_is_as_before(monkeypatch):
    _env(monkeypatch)
    assert C.workload_routes(lambda *a, **k: None) == [] and C.access_flags() == {}
    got = {"state": "trial", "words": "12 days left", "days_left": 12}
    assert workload_api.access_answer(got) == {"state": "trial", "words": "12 days left", "days_left": 12}
    assert json.dumps(workload_api.access_answer({"state": "off"})) == '{"state": "off", "words": ""}'
    _env(monkeypatch, sweep=True)
    assert workload_api.access_answer({"state": "off"}) == {"state": "off", "words": "", "cleanup": {"apply": False}}
    assert [r.path for r in C.workload_routes(lambda *a, **k: None)] == [workload_api.PREFIX + "/cleanup"]
    _env(monkeypatch, sweep=True, apply=True)
    assert C.access_flags() == {"cleanup": {"apply": True}}


def test_on_the_page_gains_exactly_its_own_parts(monkeypatch, keys):
    off, h_off, _ = _page(monkeypatch, keys)
    on, h_on, c = _page(monkeypatch, keys, sweep=True)
    parts = C.page_parts()
    assert on.count(parts["head"]) == on.count(parts["body"]) == on.count(parts["script"].strip()) == 1
    assert on.replace(parts["head"], "").replace("\n" + parts["body"], "").replace(parts["script"], "") == off
    assert h_on["content-security-policy"] == h_off["content-security-policy"]
    assert 'data-apply="0"' in parts["body"] and C.NEVER in on.replace("&#x27;", "'")
    for name in ("cleanup.js", "cleanup.css"):
        assert c.get(f"/static/cleanup/{name}").status_code == 200
    js = c.get("/static/cleanup/cleanup.js").text
    assert "innerHTML" not in js and "insertAdjacentHTML" not in js and "eval(" not in js
    import re
    assert set(re.findall(r"action: '([a-z_]+)'", js)) | {"confirm", "undo_confirm"} == set(C.ACTIONS)
    _, _, _ = _page(monkeypatch, keys, sweep=True, apply=True)
    assert 'data-apply="1"' in C.page_parts()["body"]


def test_package_data_has_the_view_files():
    assert '"static/cleanup/*"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")


# ------------------------------------------------------------------ the view's logic, on the doubles -----------------

def _read(b, **kw):
    return C.act(b, "k", {"action": "read", "workspace": f.WS_NAME, **kw}, BY)


def test_the_view_shows_each_finding_its_reason_and_its_evidence(monkeypatch):
    _env(monkeypatch, sweep=True)
    b = f.Backend()
    v = _read(b)
    assert [x["rule"] for x in v["cards"]] == ["R1", "R3", "R2", "R4", "R7", "R6"]
    r3 = v["cards"][1]
    assert r3["item"] == "load_orders (Notebook)" and r3["why"].startswith("An enabled schedule with runs")
    assert "Writes to: shop_lh" in r3["evidence"] and r3["evidence"][-1].startswith("Read from: Job Scheduler")
    assert r3["load"] == "About 800 minutes of run time per 30 days." and r3["money"] == C.NO_MONEY
    assert r3["cannot_see"] and r3["basis"] == C.BASIS["indication"]
    assert "billable" in v["read"] and v["writes"].startswith("Nothing was written")
    assert not v["apply"] and r3["schedules"] == [] and r3["apply_off"] == C.APPLY_OFF
    text = json.dumps(v)
    assert "cost_sweep" not in text and "sweep_apply" not in text and "switch_on" not in text   # no tool by name
    assert b.service.calls == []                                     # reading reads the sweep only


def test_with_apply_each_schedule_gets_a_yes_or_no(monkeypatch):
    _env(monkeypatch, sweep=True, apply=True)
    v = _read(f.Backend())
    by = {c["rule"]: c for c in v["cards"]}
    assert [s_["target"] for s_ in by["R3"]["schedules"]] == [f.T_NB]
    assert by["R3"]["schedules"][0]["what"] == "Switch off its schedule (Daily, 02:00)?"
    assert by["R2"]["schedules"] == [{"target": f.T_SM, "what": "Switch off its scheduled refresh?"}]
    assert "schedules" not in by["R1"] and "schedules" not in by["R7"]
    assert v["choose"]


def test_the_dry_run_writes_nothing(monkeypatch):
    _env(monkeypatch, sweep=True, apply=True)
    b = f.Backend()
    _read(b)
    d = C.act(b, "k", {"action": "dry_run", "targets": [f.T_NB, f.T_SM]}, BY)
    assert d["writes"] == "Nothing was written: this is a dry run." and d["count"] == 2 and d["typed"] == C.TYPED_OFF
    assert b.service.writes() == [] and {c[0] for c in b.service.calls} == {"get"}
    rows = {r["target"]: r for r in d["rows"]}
    assert rows[f.T_NB]["request"]["method"] == "PATCH" and rows[f.T_NB]["request"]["url"] == f.URL_NB
    assert json.loads(rows[f.T_SM]["request"]["body"]) == {"value": {"enabled": False}}
    assert all(r["status"] == "ready" and "consent" not in r for r in d["rows"])


def test_only_offered_schedules_can_be_dry_run(monkeypatch):
    _env(monkeypatch, sweep=True, apply=True)
    b = f.Backend()
    assert C.act(b, "k", {"action": "dry_run", "targets": [f.T_NB]}, BY)["kind"] == "stale"       # nothing read yet
    _read(b)
    other = "bbbbbbbb-0000-0000-0000-00000000000a/dddddddd-0000-0000-0000-000000000009"
    for targets in ([other], [], "x", [f.T_NB] * 11):
        assert C.act(b, "k", {"action": "dry_run", "targets": targets}, BY)["kind"] == "bad_request"
    assert b.service.calls == []


def test_without_the_apply_switch_nothing_can_be_switched(monkeypatch):
    _env(monkeypatch, sweep=True, apply=True)
    b = f.Backend()
    _read(b)
    _env(monkeypatch, sweep=True)
    assert C.act(b, "k", {"action": "dry_run", "targets": [f.T_NB]}, BY)["kind"] == "feature_disabled"
    assert C.act(b, "k", {"action": "confirm", "token": "x", "typed": "switch off"}, BY)["kind"] == "feature_disabled"
    assert b.service.calls == []


def test_the_confirm_needs_the_typed_words_and_sends_only_the_announced_patches(monkeypatch):
    _env(monkeypatch, sweep=True, apply=True)
    b = f.Backend()
    _read(b)
    d = C.act(b, "k", {"action": "dry_run", "targets": [f.T_NB, f.T_SM]}, BY)
    announced = [(r["request"]["url"], json.loads(r["request"]["body"])) for r in d["rows"]]
    wrong = C.act(b, "k", {"action": "confirm", "token": d["token"], "typed": "yes"}, BY)
    assert wrong["kind"] == "bad_request" and wrong["typed"] == "switch off" and b.service.writes() == []
    got = C.act(b, "k", {"action": "confirm", "token": d["token"], "typed": "  Switch OFF "}, BY)
    assert [(u, j) for _, u, j in b.service.writes()] == announced            # exactly those, in that order
    assert got["sent"] == 2 and got["writes"].startswith("2 schedule(s) changed")
    assert b.service.store[f.URL_NB]["enabled"] is False and b.service.store[f.URL_SM]["enabled"] is False
    assert b.service.store[f.URL_NB]["configuration"] == f.NB_CONFIG
    rc = {r["target"]: r for r in got["receipts"]}
    assert rc[f.T_NB]["by"] == BY and rc[f.T_NB]["verified"] and rc[f.T_NB]["undo"] and rc[f.T_NB]["at"].endswith("Z")
    assert "| switch_off |" in got["receipt_markdown"]
    again = C.act(b, "k", {"action": "confirm", "token": d["token"], "typed": "switch off"}, BY)
    assert again["kind"] == "stale" and len(b.service.writes()) == 2       # a dry run's confirm is used once


def test_a_schedule_changed_after_the_dry_run_is_not_sent(monkeypatch):
    _env(monkeypatch, sweep=True, apply=True)
    b = f.Backend()
    _read(b)
    d = C.act(b, "k", {"action": "dry_run", "targets": [f.T_NB]}, BY)
    b.service.store[f.URL_NB]["configuration"] = {"type": "Daily", "times": ["03:00"], "localTimeZoneId": "UTC"}
    got = C.act(b, "k", {"action": "confirm", "token": d["token"], "typed": "switch off"}, BY)
    assert b.service.writes() == [] and got["rows"][0]["status"] == "refused" and "receipts" not in got


def test_a_request_the_dry_run_did_not_announce_is_refused_before_it_is_sent():
    sent = []
    guard = C.Announced(lambda *a, **k: sent.append(a), {(f.URL_NB, C._body_key({"enabled": False}))})
    guard("get", f.URL_NB)
    with pytest.raises(C.Refused):
        guard("patch", f.URL_NB, json={"enabled": True})
    with pytest.raises(C.Refused):
        guard("delete", f.URL_NB)
    with pytest.raises(C.Refused):
        guard("post", f.URL_SM, json={"enabled": False})
    guard("patch", f.URL_NB, json={"enabled": False})
    assert [a[0] for a in sent] == ["get", "patch"] and guard.sent == [{"method": "PATCH", "url": f.URL_NB, "body": {"enabled": False}}]


def test_undo_puts_the_previous_schedule_back(monkeypatch):
    _env(monkeypatch, sweep=True, apply=True)
    b = f.Backend()
    before = json.loads(json.dumps(b.service.store))
    _read(b)
    d = C.act(b, "k", {"action": "dry_run", "targets": [f.T_NB, f.T_SM]}, BY)
    got = C.act(b, "k", {"action": "confirm", "token": d["token"], "typed": "switch off"}, BY)
    for rc in got["receipts"]:
        u = C.act(b, "k", {"action": "undo_preview", "receipt": rc["receipt"]}, BY)
        assert u["stage"] == "undo_preview" and u["typed"] == C.TYPED_ON and u["count"] == 1
        n = len(b.service.writes())
        assert C.act(b, "k", {"action": "undo_confirm", "token": u["token"], "typed": "switch off"}, BY)["kind"] == "bad_request"
        done = C.act(b, "k", {"action": "undo_confirm", "token": u["token"], "typed": "switch on"}, BY)
        assert done["stage"] == "undone" and len(b.service.writes()) == n + 1
        assert done["receipts"][0]["action"] == "switch_on" and not done["receipts"][0]["undo"]
        again = C.act(b, "k", {"action": "undo_preview", "receipt": rc["receipt"]}, BY)
        assert again["kind"] == "not_found"                                 # undone once
    after = b.service.store
    assert after[f.URL_NB]["enabled"] is True and after[f.URL_NB]["configuration"] == before[f.URL_NB]["configuration"]
    assert {k: after[f.URL_SM][k] for k in before[f.URL_SM]} == before[f.URL_SM]
    assert all(m == "patch" for m, _, _ in b.service.writes())               # never a delete


def test_a_missing_permission_is_explained_and_the_dry_run_still_works(monkeypatch):
    _env(monkeypatch, sweep=True, apply=True)
    b = f.Backend(scopes=f.HOSTED)                       # the hosted app: no Item.Execute.All, Dataset.Read.All only
    _read(b)
    d = C.act(b, "k", {"action": "dry_run", "targets": [f.T_NB, f.T_SM]}, BY)
    rows = {r["target"]: r for r in d["rows"]}
    nb, sm = rows[f.T_NB]["consent"], rows[f.T_SM]["consent"]
    assert nb["scope"] == "Item.Execute.All" and sm["scope"] == "Dataset.ReadWrite.All"
    assert nb["says"].startswith("Your sign-in does not carry Item.Execute.All") and "still shows" in nb["says"]
    assert nb["call"]["method"] == "PATCH" and nb["call"]["url"] == f.URL_NB
    assert json.loads(nb["call"]["body"])["enabled"] is False and nb["manual"] == "In Fabric: the item's Schedule pane > Off."
    assert sm["manual"].startswith("In Fabric: the model's settings > Scheduled refresh")
    assert nb["steps"][-1] == C.AGAIN["app"] and "the Krusgraph MCP app" in nb["steps"][0]
    assert "token" not in d and d["nothing"] and b.service.writes() == []


def test_a_mixed_dry_run_confirms_only_the_row_that_can_be_sent(monkeypatch):
    _env(monkeypatch, sweep=True, apply=True)
    b = f.Backend(scopes={"Fabric": f.ALL["Fabric"], "Power BI": {"Dataset.Read.All"}})
    _read(b)
    d = C.act(b, "k", {"action": "dry_run", "targets": [f.T_NB, f.T_SM]}, BY)
    assert d["count"] == 1
    C.act(b, "k", {"action": "confirm", "token": d["token"], "typed": "switch off"}, BY)
    assert [u for _, u, _ in b.service.writes()] == [f.URL_NB]


def test_the_view_never_claims_a_deletion_and_uses_live_as_words():
    for text in (C.NEVER, C.LEDE, C.READ_COSTS, C.APPLY_OFF, C.STATUS):
        low = text.lower()
        for bad in ("proven", "verified", "seamless", "one-click", "official", "certified", "stores nothing", "saves"):
            assert bad not in low, (bad, text)
    assert "MCP tools never delete" in C.NEVER and "plan marker" in C.NEVER and "deletes nothing" in C.NEVER


def test_bad_bodies_are_refused():
    for body in (b"", b"[]", b'{"action":"drop"}', b'{"action":"read","workspace":5}',
                 b'{"action":"dry_run","targets":"x"}', b"x" * 5000):
        assert C.parse(body) is None


# ------------------------------------------------------------------ through /app, with the person's own sign-in --------

class LiveFakes:
    """server's helpers that FabricBackend calls, faked, each recording the token routing it ran under."""

    def __init__(self, monkeypatch):
        self.tokens = []
        self.service = f.Service()
        test = self

        class Reader:
            def __init__(self, ws, headers, ctx):
                test.tokens.append(server._WORKLOAD_TOKENS.get())

        def sweep(reader, name, days, now=None):
            return sweep_readers_real(f.reader(), name, days, now=f.NOW)
        sweep_readers_real = sweep_readers.workspace_sweep
        monkeypatch.setattr(server, "_headers", lambda ctx: {"Authorization": "Bearer x"})
        monkeypatch.setattr(server, "_workspaces", lambda headers: [{"id": f.WS, "name": f.WS_NAME}])
        monkeypatch.setattr(server, "_SweepReader", Reader)
        monkeypatch.setattr(sweep_readers, "workspace_sweep", sweep)
        monkeypatch.setattr(server, "_workspace_items", lambda ws, headers: list(f.reader()._items))

        def calls(ctx):
            test.tokens.append(server._WORKLOAD_TOKENS.get())
            return self.service, self.service, f.ALL
        monkeypatch.setattr(server, "_sweep_calls", calls)


def test_through_app_every_call_is_the_persons_own_and_writes_pass_the_gate(monkeypatch, keys):
    _, _, c = _page(monkeypatch, keys, sweep=True, apply=True)
    live = LiveFakes(monkeypatch)
    w = post(c, {"action": "workspaces"}).json()
    assert w["workspaces"] == [{"id": f.WS, "name": f.WS_NAME}] and w["apply"] is True
    v = post(c, {"action": "read", "workspace": f.WS})
    assert v.status_code == 200 and v.headers["cache-control"] == "no-store" and v.json()["cards"]
    d = post(c, {"action": "dry_run", "targets": [f.T_NB]}).json()
    assert d["count"] == 1
    gated = []
    monkeypatch.setattr(guided_app, "write_refusal", lambda tid, oid, kinds=(): gated.append(tid))
    got = post(c, {"action": "confirm", "token": d["token"], "typed": "switch off"}).json()
    assert got["sent"] == 1 and gated == [s.TID]
    assert all(isinstance(t, guided_app.SessionTokens) for t in live.tokens) and live.tokens
    assert got["receipts"][0]["by"] == s.NAME


def test_through_app_a_refused_write_sends_nothing(monkeypatch, keys):
    _, _, c = _page(monkeypatch, keys, sweep=True, apply=True)
    live = LiveFakes(monkeypatch)
    post(c, {"action": "read", "workspace": f.WS_NAME})
    d = post(c, {"action": "dry_run", "targets": [f.T_NB]}).json()
    monkeypatch.setattr(guided_app, "write_refusal",
                        lambda tid, oid, kinds=(): {"error": "No subscription.", "kind": "upgrade"})
    r = post(c, {"action": "confirm", "token": d["token"], "typed": "switch off"})
    assert r.status_code == 402 and r.json()["kind"] == "upgrade" and live.service.writes() == []


def test_through_app_the_locks_hold(monkeypatch, keys):
    _, _, c = _page(monkeypatch, keys, sweep=True)
    r = c.post(guided_app.CLEANUP, content=b'{"action":"workspaces"}', headers={"Origin": "https://evil.example", "Content-Type": "application/json"})
    assert r.status_code == 403
    r = c.post(guided_app.CLEANUP, content=b'{"action":"workspaces"}', headers={"Origin": s.ORIGIN, "Content-Type": "text/plain"})
    assert r.status_code == 403
    assert post(c, {"action": "nope"}).status_code == 400
    c.cookies.clear()
    assert post(c, {"action": "workspaces"}).status_code == 401


# ------------------------------------------------------------------ the workload route ------------------------------

def test_the_workload_request_takes_the_items_own_workspace():
    ws, item = "0f0f0f0f-0000-0000-0000-000000000001", "1e1e1e1e-0000-0000-0000-000000000001"
    req = C.workload_request({"workspace": ws.upper(), "item_id": item, "action": "read"})
    assert req["workspace"] == ws and req["data"] == {"action": "read"} and req["dry_run"] is True
    assert C.workload_request({"workspace": ws, "item_id": item, "action": "confirm", "token": "t", "typed": "switch off"})["dry_run"] is False
    for bad in ({"workspace": "x", "item_id": item, "action": "read"}, {"workspace": ws, "item_id": item, "action": "workspaces"},
                {"workspace": ws, "item_id": item, "action": "read", "workspace_name": 1, "targets": "x"}, []):
        with pytest.raises(workload_api.BadRequest):
            C.workload_request(bad)


def test_the_workload_run_reads_its_workspace_and_names_the_workload_app(monkeypatch):
    _env(monkeypatch, sweep=True, apply=True)
    b = f.Backend(scopes=f.HOSTED)
    monkeypatch.setattr(C, "BACKEND", b)
    base = {"workspace": f.WS, "item_id": "1e1e1e1e-0000-0000-0000-000000000001", "sid": "wl-abc",
            "actor": {"name": BY, "oid": "o"}}
    v = C.workload_run({**base, "data": {"action": "read"}})
    assert v["workspace"] == f.WS_NAME and v["cards"]
    d = C.workload_run({**base, "data": {"action": "dry_run", "targets": [f.T_NB]}})
    consent = d["rows"][0]["consent"]
    assert workload_api.WORKLOAD_APP_NAME in consent["steps"][0] and consent["steps"][-1] == C.AGAIN["item"]
    other = C.act(b, "app-x", {"action": "dry_run", "targets": [f.T_NB]}, BY)
    assert other["kind"] == "stale"                                          # another person or item holds nothing


def test_the_workload_route_passes_the_licence_gate(monkeypatch):
    _env(monkeypatch, sweep=True)
    seen = []
    C.workload_routes(lambda parse, run, where, gate=None: seen.append((where, gate)) or (lambda r: None), "LICENCE")
    assert seen == [("cleanup", "LICENCE")]
