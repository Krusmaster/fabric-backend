"""Round ORGLOG1 (29 December 2026): the operator's page /admin/organisations (fabric_backend/org_log.py) behind
KRUSGRAPH_ORG_LOG, off by default.

Off: nothing is read or written, the address is an unknown address, and the answers are the same bytes. On: one row per
organisation with days, calls, the steps, the latest call's error kind and the number of people from salted hashes; the
name and the "ours" mark; the deletion; the sweep; two replicas that never lose each other's counts; a table that is
away never reaches a call. /privacy, /it, /trust and the docs follow the switch.

In-memory store, fake clock, invented tenant and object ids; nothing calls Entra, Fabric or Azure."""
from __future__ import annotations

import json
import logging
import re
from types import SimpleNamespace

import pytest
from starlette.applications import Starlette
from starlette.testclient import TestClient

from fabric_backend import activity, billing, marketplace as mp, onboarding_funnel as onb, org_log, pages, server
from fabric_backend import tenant_access as ta, workload_api

A = "a1a1a1a1-0000-4000-8000-0000000000a1"             # invented tenant ids
B = "b2b2b2b2-0000-4000-8000-0000000000b2"
C = "c3c3c3c3-0000-4000-8000-0000000000c3"
P1, P2 = "d4d4d4d4-0000-4000-8000-0000000000d4", "e5e5e5e5-0000-4000-8000-0000000000e5"      # and object ids
TOKEN = "orglog1-test-token-" + "x" * 24
T0 = 1_798_502_400.0                                   # 29 December 2026, 00:00 UTC
DAY = 86400
AUTH = {"Authorization": "Bearer " + TOKEN}


class Clock:
    def __init__(self, t=T0 + 3600):
        self.t = t

    def __call__(self):
        return self.t


class CountingStore(mp.MemoryStore):
    def __init__(self):
        super().__init__()
        self.reads = self.writes = 0

    def get(self, pk, rk):
        self.reads += 1
        return super().get(pk, rk)

    def query(self, pk, limit=5000):
        self.reads += 1
        return super().query(pk, limit)

    def put(self, row, etag=""):
        self.writes += 1
        assert all(isinstance(v, (str, int, bool)) for k, v in row.items() if not k.startswith("_"))   # what the table takes
        return super().put(row, etag)


@pytest.fixture
def world(monkeypatch):
    monkeypatch.setenv(org_log.FLAG, "1")
    monkeypatch.setenv("KRUSGRAPH_USER_HASH_SALT", "test-only-salt")
    for k in ("KRUSGRAPH_TRIAL", "KRUSGRAPH_ENTITLEMENTS", "KRUSGRAPH_MARKETPLACE", "KRUSGRAPH_ACTIVITY_DATES", onb.FLAG, org_log.SKIP, org_log.OURS):
        monkeypatch.delenv(k, raising=False)
    store, clock = CountingStore(), Clock()
    ta.use_store(store)
    mp.set_store(mp.Subscriptions(store))
    o = org_log.OrgLog(clock=clock, background=False)
    org_log.set_org_log(o)
    who = {"oid": P1, "tid": A}
    monkeypatch.setattr(server, "_identity", lambda ctx: dict(who) or None)
    monkeypatch.setattr(server, "limiter", None)
    yield SimpleNamespace(store=store, clock=clock, o=o, who=who)
    org_log.set_org_log(None)
    mp.set_store(None)
    ta.use_store(None)


def ok(dry_run: bool = True, ctx=None):
    return json.dumps({"dry_run": dry_run, "result": {"status": "Succeeded"}})


def failed(dry_run: bool = True, ctx=None):
    return json.dumps({"error": "an administrator has to approve", "kind": "consent", "hint": "x"})


def call(name, fn=ok, **kw):
    return server._instrumented(fn, name)(ctx=None, **kw)


def row(world, tid=A):
    return world.store.rows.get((org_log.PARTITION, tid))


def entry(world, tid=A):
    rep = org_log.report()
    return next((e for e in rep["organisations"] + rep["ours"] if e["tenant"] == tid), None)


# ------------------------------------------------------------------ the switch ------------------------------------------

@pytest.mark.parametrize("value", [None, "0", "", "off"])
def test_off_nothing_is_read_or_written_and_the_answer_is_the_same_bytes(world, monkeypatch, value):
    on = [call("list_workspaces"), call("create_views", dry_run=False), call("list_workspaces", fn=failed)]
    org_log.set_org_log(org_log.OrgLog(clock=world.clock, background=False))
    world.store.reads = world.store.writes = 0
    monkeypatch.delenv(org_log.FLAG)
    if value is not None:
        monkeypatch.setenv(org_log.FLAG, value)
    assert not org_log.enabled()
    off = [call("list_workspaces"), call("create_views", dry_run=False), call("list_workspaces", fn=failed)]
    assert off == on
    org_log.signed_in(A, P1)
    org_log.org_log().flush()
    assert org_log.org_log()._pending == {} and (world.store.reads, world.store.writes) == (0, 0)


def _site(monkeypatch):
    monkeypatch.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    monkeypatch.setenv("ENTRA_CLIENT_ID", "cid-123")
    monkeypatch.setenv("KRUSGRAPH_METRICS_TOKEN", TOKEN)
    return TestClient(server.build_app())


def test_off_the_address_is_an_unknown_address(world, monkeypatch):
    monkeypatch.delenv(org_log.FLAG)
    with _site(monkeypatch) as c:
        for headers in ({}, AUTH, {"Accept": "text/html"}):
            for method in ("GET", "POST"):
                got = c.request(method, org_log.PATH, headers=headers)
                other = c.request(method, "/admin/no-such-page", headers=headers)
                same = got.text.replace(org_log.PATH, "/admin/no-such-page")          # the 404 page names the address asked for
                assert (got.status_code, same) == (other.status_code, other.text) and got.status_code == 404
        for page in ("/it", "/trust"):
            assert "row per organisation" not in c.get(page).text


# ------------------------------------------------------------------ what is counted ------------------------------------

def test_a_call_is_counted_with_its_steps_and_nothing_about_who_or_what(world):
    call("list_workspaces")
    e = entry(world)
    assert (e["tool_calls"], e["days_active"], e["first_day"], e["last_day"]) == (1, 1, "2026-12-29", "2026-12-29")
    assert e["reached"] == "First successful tool call" and e["people_30_days"] == 1 and e["last_error"] == ""
    call("validate_plan")
    assert entry(world)["reached"] == "First validate_plan"
    call("create_views", dry_run=True)
    assert entry(world)["first_create_at"] == ""                       # a dry run is no create
    call("create_views", dry_run=False)
    assert entry(world)["reached"] == "First create in Fabric" and world.store.writes == 0       # a call never writes
    world.o.flush()
    kept = row(world)
    assert set(kept) - {"_etag"} == {"PartitionKey", "RowKey", "calls", "days", "days_n", "last_day", "users", "last_error",
                                     *org_log.FIELD.values()}
    assert P1 not in json.dumps(kept) and not re.search(r"\d\d:\d\d", json.dumps(kept))           # no id of a person, no time of day
    assert list(json.loads(kept["users"])) == [billing.user_hash(A, P1, "test-only-salt")]


def test_a_create_without_a_check_does_not_claim_one(world):
    call("create_views", dry_run=False)
    e = entry(world)
    assert e["first_create_at"] == e["first_tool_ok_at"] == "2026-12-29" and e["first_validate_plan_at"] == ""


def test_the_latest_calls_error_kind_shows_until_a_call_ends_well(world):
    call("list_workspaces", fn=failed)
    e = entry(world)
    assert e["last_error"] == "consent" and e["reached"] == "First sign-in seen" and e["tool_calls"] == 1
    world.o.flush()
    org_log.signed_in(A, P1)                                            # a sign-in says nothing about calls
    assert entry(world)["last_error"] == "consent"
    call("list_workspaces")
    assert entry(world)["last_error"] == ""
    org_log.called(A, P1, "Köpenhamn 12")                               # anything but a plain kind is never written
    assert entry(world)["last_error"] == "(other)"


def test_people_are_counted_once_and_without_a_salt_not_at_all(world, monkeypatch):
    call("list_workspaces")
    call("list_workspaces")
    world.who["oid"] = P2
    call("list_workspaces")
    assert entry(world)["people_30_days"] == 2
    monkeypatch.delenv("KRUSGRAPH_USER_HASH_SALT")
    monkeypatch.setenv("KRUSGRAPH_USAGE_SALT", "another-test-salt")      # /metrics' salt stands in for the trial's
    world.who.update(tid=B)
    call("list_workspaces")
    assert entry(world, B)["people_30_days"] == 1
    monkeypatch.delenv("KRUSGRAPH_USAGE_SALT")
    world.who.update(tid=C)
    call("list_workspaces")
    world.o.flush()
    assert json.loads(row(world, C)["users"]) == {} and entry(world, C)["people_30_days"] is None
    assert "People are not counted" in org_log.report_html(org_log.report(), "k")


def test_the_app_page_counts_for_the_sessions_tenant_and_the_items_own_tool_calls_do_not(world, monkeypatch):
    monkeypatch.setattr(server, "_identity", lambda ctx: None)
    token = server._WORKLOAD_TOKENS.set(SimpleNamespace(who="digest", tenant=B))
    try:
        call("list_workspaces")
    finally:
        server._WORKLOAD_TOKENS.reset(token)
    token = server._WORKLOAD_TOKENS.set(SimpleNamespace(tenant=C, app_id="app"))       # the item's request is counted by its route
    try:
        call("list_workspaces")
    finally:
        server._WORKLOAD_TOKENS.reset(token)
    lifecycle = workload_api._PersonTokens(workload_api.Tokens(None, "t", C, "app"), "sid")      # the item's Lifecycle tab
    token = server._WORKLOAD_TOKENS.set(lifecycle)
    try:
        call("list_workspaces")
    finally:
        server._WORKLOAD_TOKENS.reset(token)
    assert set(world.o._pending) == {B} and entry(world, B)["tool_calls"] == 1


def test_a_call_with_no_sign_in_is_one_line_of_its_own(world, monkeypatch):
    call("list_workspaces")
    monkeypatch.setattr(server, "_identity", lambda ctx: None)
    assert org_log.report()["not_signed_in"]["tool_calls"] == 0
    call("list_workspaces")
    call("create_views", fn=failed, dry_run=False)
    for _ in range(2):                                                    # before and after the write
        rep = org_log.report()
        assert rep["not_signed_in"] == {"tool_calls": 2, "days_active": 1, "last_day": "2026-12-29", "last_error": "consent"}
        assert [e["tenant"] for e in rep["organisations"]] == [A] and rep["totals"]["tool_calls"] == 1
        assert "2 tool calls with no sign-in" in org_log.report_html(rep, "k")
        world.o.flush()
    kept = row(world, org_log.NOBODY)
    assert kept["calls"] == 2 and kept["users"] == "{}" and "first_sign_in_at" not in kept


def test_every_registered_tool_knows_its_caller(world, monkeypatch):
    """The usage record sees no caller for a tool without `ctx`; the organisation's row does, and the schema is the same."""
    tools = server.mcp._tool_manager._tools
    assert [n for n, t in tools.items() if t.context_kwarg != "ctx"] == []
    assert not [n for n, t in tools.items() if "ctx" in t.parameters.get("properties", {})]
    monkeypatch.setattr(server, "_identity", lambda ctx: {"tid": B, "oid": P2} if ctx is not None else None)
    tools["qlik_measures_draft"].fn(measures=[{"name": "Sales", "expression": "Sum(Amount)"}], ctx=object())
    assert set(world.o._pending) == {B} and entry(world, B)["tool_calls"] == 1 and entry(world, B)["people_30_days"] == 1


def test_an_organisation_that_objected_is_never_counted(world, monkeypatch):
    monkeypatch.setenv(org_log.SKIP, f"{C}, {A}")
    call("list_workspaces")
    org_log.signed_in(A, P1)
    org_log.signed_in("not-a-tenant", P1)
    assert world.o._pending == {}


def test_the_fabric_item_counts_requests_and_not_status_polling(world, monkeypatch):
    from fabric_backend import operations
    monkeypatch.setattr(workload_api, "run_check", lambda req: {"ok": True} if req.get("good") else {"error": "x", "kind": "capacity"})
    monkeypatch.setattr(workload_api, "check_request", lambda b: {**b, "workspace": "ws", "source_name": "lh"})
    monkeypatch.setattr(operations, "state", lambda *a, **k: {"status": "running"})
    claims = {"tid": A, "oid": P1}
    routes = workload_api.routes(SimpleNamespace(), validator=SimpleNamespace(validate=lambda token: claims), obo=object())
    c = TestClient(Starlette(routes=routes))
    h = {"Authorization": "Bearer t"}
    for _ in range(3):
        c.post("/workload/v1/operation", json={"operation_id": "0" * 32}, headers=h)
    e = entry(world)
    assert e["tool_calls"] == 0 and e["reached"] == "First sign-in seen" and e["people_30_days"] == 1
    c.post("/workload/v1/check", json={}, headers=h)
    assert (entry(world)["tool_calls"], entry(world)["last_error"]) == (1, "capacity")
    assert c.post("/workload/v1/check", json={"good": True}, headers=h).status_code == 200
    e = entry(world)
    assert (e["tool_calls"], e["last_error"], e["reached"]) == (2, "", "First validate_plan")


def test_both_browser_sign_ins_are_noted():
    import inspect

    from fabric_backend import guided_app, registration_flow
    for module in (guided_app, registration_flow):
        assert len(re.findall(r"_org_log\.signed_in\(", inspect.getsource(module))) == 1


# ------------------------------------------------------------------ the writes -----------------------------------------

def test_one_write_per_organisation_for_many_calls(world):
    for _ in range(50):
        call("list_workspaces")
    world.who["tid"] = B
    call("list_workspaces")
    world.o.turn()
    assert world.store.writes == 2 and row(world)["calls"] == 50
    world.o.turn()
    assert world.store.writes == 2                                       # nothing new, nothing written


def test_two_replicas_never_lose_each_others_counts(world):
    other = org_log.OrgLog(clock=world.clock, background=False)
    for o, n in ((world.o, 3), (other, 4)):
        for _ in range(n):
            o.add(A, P1 if o is other else P2, step="tool_ok", calls=1, error="")
    get = world.store.get

    def between(pk, rk):
        got = get(pk, rk)
        world.store.get = get
        other.flush()                                                    # the other replica writes after this one has read
        return got
    world.store.get = between
    world.o.flush()
    assert row(world)["calls"] == 7 and row(world)["days_n"] == 1 and len(json.loads(row(world)["users"])) == 2


def test_a_day_is_counted_once_also_when_a_replica_writes_it_late(world):
    late = org_log.OrgLog(clock=Clock(T0 - DAY), background=False)
    late.add(A)
    world.o.add(A)
    world.o.flush()
    late.flush()
    late.add(A)
    late.flush()
    assert row(world)["days_n"] == 2 and row(world)["last_day"] == "2026-12-29" and row(world)["first_sign_in_at"] == "2026-12-28"
    for _ in range(60):                                                  # the list of days is cut, their number is not
        world.clock.t += DAY
        world.o.add(A)
        world.o.flush()
    assert row(world)["days_n"] == 62 and len(json.loads(row(world)["days"])) == org_log.DAYS_KEPT


def test_a_table_that_is_away_never_reaches_a_call_and_nothing_is_lost(world, monkeypatch, caplog):
    def broken(*a, **k):
        raise mp.MarketplaceError("the table answered HTTP 503", 503)
    with monkeypatch.context() as m:
        m.setattr(world.store, "get", broken)
        m.setattr(world.store, "query", broken)
        with caplog.at_level(logging.DEBUG):
            assert json.loads(call("list_workspaces"))["result"]["status"] == "Succeeded"
            world.o.turn()
            assert "could not be read" in org_log.report()["error"]
            assert "could not be changed" in org_log.change("save", A, "Alpha AB")
        assert "MarketplaceError" in caplog.text and A not in caplog.text
        call("list_workspaces")
    world.o.flush()
    assert row(world)["calls"] == 2


def test_the_page_shows_calls_not_yet_written_once(world):
    call("list_workspaces")
    world.o.flush()
    call("list_workspaces")
    assert entry(world)["tool_calls"] == 2 and row(world)["calls"] == 1


# ------------------------------------------------------------------ the retention --------------------------------------

def test_a_persons_hash_goes_after_30_days_and_the_row_after_180(world):
    call("list_workspaces")
    world.o.flush()
    world.clock.t += 29 * DAY
    assert world.o.tidy() == {"rows": 0, "people": 0} and entry(world)["people_30_days"] == 1
    world.clock.t += DAY
    assert entry(world)["people_30_days"] == 0
    assert world.o.tidy() == {"rows": 0, "people": 1} and row(world)["users"] == "{}" and row(world)["calls"] == 1
    world.clock.t += 149 * DAY
    assert world.o.tidy()["rows"] == 0
    world.clock.t += DAY
    assert world.o.tidy()["rows"] == 1 and row(world) is None


def test_the_sweep_leaves_an_organisation_that_came_back_since_it_was_listed(world):
    call("list_workspaces")
    world.o.flush()
    world.clock.t += 200 * DAY
    query = world.store.query

    def came_back(pk, limit=5000):
        got = query(pk, limit)
        org_log.OrgLog(clock=world.clock, background=False).add(A)
        other = org_log.OrgLog(clock=world.clock, background=False)
        other.add(A)
        other.flush()
        return got
    world.store.query = came_back
    assert world.o.tidy()["rows"] == 0 and row(world) is not None


def test_the_number_of_hashes_fits_the_tables_limit(world):
    now = world.clock()
    add = {**org_log._empty(), "days": ["2026-12-29"], "users": {f"{i:024x}": "2026-12-29" for i in range(3000)}}
    got = org_log.merged(None, A, add, now)
    assert len(got["users"]) < 32_768 and len(json.loads(got["users"])) == org_log.MAX_PEOPLE


# ------------------------------------------------------------------ days other rows already hold ------------------------

def test_earlier_days_of_the_funnel_and_the_subscription_are_used(world):
    world.store.put({"PartitionKey": onb.PARTITION, "RowKey": A, "first_sign_in_at": "2026-12-14", "first_tool_ok_at": "2026-12-15"})
    world.store.put({"PartitionKey": mp.PARTITION, "RowKey": A, "status": "Subscribed", "first_check_at": "2026-12-16",
                     "first_create_at": "2026-12-18"})
    world.store.put({"PartitionKey": onb.PARTITION, "RowKey": B, "first_sign_in_at": "2026-12-01"})
    call("list_workspaces")
    e = entry(world)
    assert (e["first_day"], e["first_tool_ok_at"], e["first_validate_plan_at"], e["first_create_at"]) == (
        "2026-12-14", "2026-12-15", "2026-12-16", "2026-12-18")
    assert entry(world, B) is None                                       # only an organisation the log has seen is listed


# ------------------------------------------------------------------ the page -------------------------------------------

@pytest.fixture
def client(world, monkeypatch):
    call("validate_plan")
    world.clock.t += DAY
    world.who.update(tid=B)
    call("list_workspaces", fn=failed)
    with _site(monkeypatch) as c:
        yield c


def test_who_may_open_the_page(client, monkeypatch):
    jwt = "eyJhbGciOiJSUzI1NiJ9.eyJ0aWQiOiJhMWExYTFhMS0wMDAwIn0.c2ln"
    for h in ({}, {"Authorization": "Bearer wrong"}, {"Authorization": "Bearer " + jwt}, {"Authorization": "Basic " + TOKEN}):
        r = client.get(org_log.PATH, headers=h)
        assert r.status_code == 403 and A not in r.text
    assert client.get(org_log.PATH + "?token=" + TOKEN).status_code == 403
    r = client.get(org_log.PATH, headers={"Accept": "text/html"})
    assert r.status_code == 403 and f'action="{org_log.PATH}"' in r.text and A not in r.text
    assert "not right" in client.post(org_log.PATH, data={"token": "wrong"}).text
    monkeypatch.setenv("KRUSGRAPH_METRICS_TOKEN", "short")
    for h in ({}, AUTH, {"Authorization": "Bearer short"}):
        assert client.get(org_log.PATH, headers=h).status_code == 404


def test_the_page_lists_the_newest_first_and_never_holds_the_token(client):
    r = client.post(org_log.PATH, data={"token": TOKEN})
    assert r.status_code == 200 and r.text.index(B) < r.text.index(A) and TOKEN not in r.text and "<script" not in r.text
    assert r.headers["cache-control"] == "no-store" and "default-src 'none'" in r.headers["content-security-policy"]
    assert r.headers["x-frame-options"] == "DENY" and "noindex" in r.headers["x-robots-tag"]
    for where in org_log.COUNTED:
        assert where in r.text
    got = client.get(org_log.PATH + "?format=json", headers={**AUTH, "Accept": "text/html"}).json()
    assert [e["tenant"] for e in got["organisations"]] == [B, A] and got["organisations"][0]["last_error"] == "consent"
    assert got["totals"]["organisations"] == 2 and got["totals"]["tool_calls"] == 2
    assert [s["organisations"] for s in got["totals"]["steps"]] == [2, 1, 1, 0]
    assert P1 not in json.dumps(got) and billing.user_hash(A, P1, "test-only-salt") not in json.dumps(got) + r.text


def _key(client):
    return re.search(r'name="publish_key" value="([0-9a-f]+)"', client.post(org_log.PATH, data={"token": TOKEN}).text).group(1)


def test_a_typed_name_and_our_own_left_out_of_the_totals(client):
    key = _key(client)
    r = client.post(org_log.PATH, data={"publish_key": key, "action": "save", "tenant": A, "name": ' Alpha <b>"AB"\x07 ', "ours": "1"})
    assert r.status_code == 200 and "Saved." in r.text and "Alpha &lt;b&gt;&quot;AB&quot;" in r.text and "<b>\"AB" not in r.text
    got = client.get(org_log.PATH, headers=AUTH).json()
    assert [e["tenant"] for e in got["ours"]] == [A] and got["ours"][0]["name"] == 'Alpha <b>"AB"'
    assert got["totals"]["organisations"] == 1 and got["totals"]["tool_calls"] == 1 and got["totals"]["people_30_days"] == 1
    client.post(org_log.PATH, data={"publish_key": key, "action": "save", "tenant": A})             # cleared again
    e = client.get(org_log.PATH, headers=AUTH).json()["organisations"][1]
    assert (e["tenant"], e["name"], e["ours"], e["tool_calls"]) == (A, "", False, 1)
    assert "no row" in client.post(org_log.PATH, data={"publish_key": key, "action": "save", "tenant": C, "name": "x"}).text
    assert "no row" in client.post(org_log.PATH, data={"publish_key": key, "action": "save", "tenant": "x", "name": "x"}).text


def test_the_setting_marks_several_as_our_own_without_a_tick(client, world, monkeypatch):
    monkeypatch.setenv(org_log.OURS, f"{A.upper()} , {C},{B}")
    got = client.get(org_log.PATH, headers=AUTH).json()
    assert [e["tenant"] for e in got["ours"]] == [B, A] and got["organisations"] == [] and got["totals"]["tool_calls"] == 0
    r = client.post(org_log.PATH, data={"publish_key": _key(client), "action": "save", "tenant": A, "name": "Alpha AB"})
    assert "Alpha AB" in r.text and "by the setting KRUSGRAPH_ORG_LOG_OURS" in r.text and 'name="ours"' not in r.text
    assert len(client.get(org_log.PATH, headers=AUTH).json()["ours"]) == 2             # a save on the page does not unmark it
    monkeypatch.setenv(org_log.OURS, C)
    assert client.get(org_log.PATH, headers=AUTH).json()["ours"] == []


def test_a_change_needs_the_token_or_the_days_key(client, world):
    world.o.flush()
    before = json.dumps(sorted(map(str, world.store.rows.items())))
    old = activity.publish_key(TOKEN, "2020-01-01")
    for data in ({}, {"publish_key": "0" * 40}, {"publish_key": old}):
        for action in ("save", "delete", "delete_all"):
            r = client.post(org_log.PATH, data={**data, "action": action, "tenant": A, "name": "x", "confirm": "1"})
            assert r.status_code == 403 and A not in r.text
    client.get(org_log.PATH + f"?action=delete&tenant={A}&confirm=1", headers=AUTH)               # never from an address
    assert json.dumps(sorted(map(str, world.store.rows.items()))) == before


def test_one_organisation_is_deleted_when_the_box_is_ticked(client, world):
    world.store.put({"PartitionKey": onb.PARTITION, "RowKey": A, "first_sign_in_at": "2026-12-14"})
    world.store.put({"PartitionKey": mp.PARTITION, "RowKey": A, "status": "Subscribed"})
    world.o.flush()
    world.o.add(A, P1, calls=1)                                          # and calls still in memory
    key = _key(client)
    r = client.post(org_log.PATH, data={"publish_key": key, "action": "delete", "tenant": A})
    assert "tick the box" in r.text and row(world) is not None
    r = client.post(org_log.PATH, data={"publish_key": key, "action": "delete", "tenant": A, "confirm": "1"})
    assert "Deleted." in r.text and A not in r.text
    world.o.flush()
    assert row(world) is None and (onb.PARTITION, A) not in world.store.rows
    assert (mp.PARTITION, A) in world.store.rows and row(world, B) is not None
    r = client.post(org_log.PATH, data={"publish_key": key, "action": "delete_all", "confirm": "1"})
    assert "Deleted: 1 rows" in r.text and not [k for k in world.store.rows if k[0] == org_log.PARTITION]


def test_a_backup_leaves_the_rows_out():
    from tools import table_backup
    assert org_log.PARTITION in table_backup.SKIP and org_log.PARTITION not in table_backup.KEEP


def test_the_setting_can_be_changed_from_github():
    from tools import app_setting
    assert app_setting.plan(org_log.FLAG, "set", "1", [])[0] == org_log.FLAG + "=1"
    assert app_setting.plan(org_log.SKIP, "add", A, [])[0] == f"{org_log.SKIP}={A}"
    assert app_setting.plan(org_log.OURS, "set", f"{A},{B}", [])[0] == f"{org_log.OURS}={A},{B}"


# ------------------------------------------------------------------ the privacy text -----------------------------------

def test_the_privacy_page_describes_the_row_before_and_after_the_switch(monkeypatch):
    monkeypatch.setenv("KRUSGRAPH_USAGE_SALT", "x")
    texts = {}
    for on in ("0", "1"):
        monkeypatch.setenv(org_log.FLAG, on)
        texts[on] = " ".join(pages.privacy_md().split())
        section = texts[on].split("### Organisations that use the service", 1)[1].split("## Signing up", 1)[0]
        assert ("This list is switched on." in section) == (on == "1") and ("This list is not switched on yet." in section) == (on == "0")
        for words in ("written out and not as a hash", f"deleted {org_log.KEEP_DAYS} days after the organisation's latest day",
                      f"deleted {org_log.PEOPLE_DAYS} days after that day", "no user id", "every six hours",
                      f"the latest {org_log.DAYS_KEPT} days"):
            assert words in section, words
        assert "without writing the tenant id down" not in texts[on] and "{{" not in texts[on]
    assert "keeps a list of the organisations" in texts["1"] and "keeps a list of the organisations" not in texts["0"]
    assert org_log.TIDY_EVERY == 6 * 3600 and org_log.PEOPLE_DAYS == billing.USER_WINDOW_DAYS


def test_the_other_pages_name_the_row_only_when_it_is_kept(world, monkeypatch):
    with _site(monkeypatch) as c:
        for page in ("/it", "/trust", "/privacy"):
            text = c.get(page).text
            assert "row per organisation" in text.lower() and "{{" not in text, page
