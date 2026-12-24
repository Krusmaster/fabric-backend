"""Round RT1: four activity days per customer organisation in its existing row, and the operator's list of quiet and
stuck customers (fabric_backend/activity.py, the hooks in server._instrumented and workload_api, /admin/customers).

The switch off writes nothing; a check and a Create that succeeded write days only, into the Marketplace row or else the
trial row, never a new row; at most one write per tenant, kind and day; the list for the operator only (404 without
the setting, 403 for everyone else); /privacy says what is kept. In-memory store, fake clock, invented tenant ids;
nothing calls Entra, Azure or Fabric."""
import json
from types import SimpleNamespace

import pytest
from starlette.applications import Starlette
from starlette.testclient import TestClient

from fabric_backend import activity, billing, marketplace as mp, pages, server, workload_api

BUYER = "a1a1a1a1-0000-4000-8000-000000000001"
QUIET = "a2a2a2a2-0000-4000-8000-000000000002"
NOCONSENT = "a3a3a3a3-0000-4000-8000-000000000003"
FREE = "a4a4a4a4-0000-4000-8000-000000000004"
SUSP = "a5a5a5a5-0000-4000-8000-000000000005"
TRIAL = "a6a6a6a6-0000-4000-8000-000000000006"
NOBODY = "a7a7a7a7-0000-4000-8000-000000000007"
SUB = "b0b0b0b0-0000-4000-8000-00000000000{}"
OID = "c0c0c0c0-0000-4000-8000-000000000001"
TOKEN = "rt1-test-token-" + "x" * 24
T0 = 1_796_774_400.0                                  # 9 December 2026, 00:00 UTC
DAY = 86400


class Clock:
    def __init__(self, t=T0 + 3600):
        self.t = t

    def __call__(self):
        return self.t


class CountingStore(mp.MemoryStore):
    def __init__(self):
        super().__init__()
        self.puts = 0

    def put(self, row, etag=""):
        self.puts += 1
        return super().put(row, etag)


@pytest.fixture
def world(monkeypatch):
    monkeypatch.setenv("KRUSGRAPH_ACTIVITY_DATES", "1")
    for k in ("KRUSGRAPH_TRIAL", "KRUSGRAPH_ENTITLEMENTS", "KRUSGRAPH_MARKETPLACE"):
        monkeypatch.delenv(k, raising=False)
    store, clock = CountingStore(), Clock()
    subs = mp.Subscriptions(store)
    mp.set_store(subs)
    act = activity.Activity(store, clock=clock)
    activity.set_activity(act)
    monkeypatch.setattr(activity, "_background", lambda fn: fn())          # the write at once, for the test
    who = {"oid": OID, "tid": BUYER}
    monkeypatch.setattr(server, "_identity", lambda ctx: dict(who))
    monkeypatch.setattr(server, "limiter", None)
    yield SimpleNamespace(store=store, subs=subs, clock=clock, act=act, who=who)
    mp.set_store(None)
    activity.set_activity(None)


def bought(world, tid=BUYER, status="Subscribed", n=1, **extra):
    world.subs.record(tid, SUB.format(n), {"offer": "krusgraph", "plan": "up-to-5-users", "status": status, **extra})
    return world.store.get(mp.PARTITION, tid)[0]


def row(world, tid=BUYER, partition=mp.PARTITION):
    return world.store.get(partition, tid)[0]


def ok(dry_run: bool = True, ctx=None):
    return json.dumps({"dry_run": dry_run, "result": {"status": "Succeeded"}})


def failed(dry_run: bool = True, ctx=None):
    return json.dumps({"error": "no access", "kind": "no_access", "hint": "x"})


def call(name, fn=ok, **kw):
    return server._instrumented(fn, name)(ctx=None, **kw)


# ------------------------------------------------------------------ the switch ------------------------------------------

def test_the_switch_is_off_by_default_and_off_writes_nothing(world, monkeypatch):
    monkeypatch.delenv("KRUSGRAPH_ACTIVITY_DATES")
    assert activity.enabled() is False
    bought(world)
    before = world.store.puts
    call("validate_plan")
    call("create_views", dry_run=False)
    assert world.store.puts == before and not set(activity.KEYS) & set(row(world))


# ------------------------------------------------------------------ what is written -------------------------------------

def test_a_check_writes_the_first_and_last_day_into_the_marketplace_row(world):
    before = dict(bought(world))
    call("validate_plan")
    after = row(world)
    assert after["first_check_at"] == "2026-12-09" and after["last_activity_at"] == "2026-12-09"
    assert "first_create_at" not in after and "last_create_at" not in after
    added = set(after) - set(before)
    assert added == {"first_check_at", "last_activity_at"}                       # days only, nothing about who or what
    assert OID not in json.dumps(after)


def test_a_create_that_succeeded_writes_the_create_days_and_a_dry_run_or_an_error_does_not(world):
    bought(world)
    call("create_views", dry_run=True)
    call("create_views", fn=failed, dry_run=False)
    call("plan_backend")                                                         # neither a check nor a Create
    assert not set(activity.KEYS) & set(row(world))
    call("create_views", dry_run=False)
    r = row(world)
    assert r["first_create_at"] == r["last_create_at"] == r["last_activity_at"] == "2026-12-09"
    assert "first_check_at" not in r


def test_a_failed_check_is_not_a_check(world):
    bought(world)
    call("validate_plan", fn=failed)
    assert "first_check_at" not in row(world)


def test_at_most_one_write_per_tenant_kind_and_day_and_the_first_day_stays(world):
    bought(world)
    start = world.store.puts
    for _ in range(20):
        call("validate_plan")
    assert world.store.puts == start + 1
    for _ in range(5):
        call("create_views", dry_run=False)
    assert world.store.puts == start + 2
    world.clock.t += DAY
    for _ in range(5):
        call("validate_plan")
    r = row(world)
    assert world.store.puts == start + 3
    assert r["first_check_at"] == "2026-12-09" and r["last_activity_at"] == "2026-12-10" and r["last_create_at"] == "2026-12-09"


def test_another_replica_finds_the_day_written_and_does_not_write_again(world):
    bought(world)
    call("validate_plan")
    start = world.store.puts
    other = activity.Activity(world.store, clock=world.clock)
    assert other.record(BUYER, "check") == "unchanged" and world.store.puts == start


def test_the_trial_row_is_used_without_a_purchase_and_no_row_is_ever_created(world):
    world.store.put({"PartitionKey": billing.PARTITION, "RowKey": TRIAL, "first_seen": "2026-12-01T10:00:00Z",
                     "trial_ends": "2026-12-31T10:00:00Z", "first_product": "mcp", "users": "{}"})
    world.who["tid"] = TRIAL
    call("validate_plan")
    assert row(world, TRIAL, billing.PARTITION)["first_check_at"] == "2026-12-09"
    assert row(world, TRIAL) is None                                             # no Marketplace row made for it
    world.who["tid"] = NOBODY
    rows = len(world.store.rows)
    call("validate_plan")
    call("create_views", dry_run=False)
    assert len(world.store.rows) == rows
    assert activity.activity().record("not-a-tenant", "check") == "skipped"


def test_a_webhook_or_a_guide_step_keeps_the_days(world):
    bought(world)
    call("validate_plan")
    call("create_views", dry_run=False)
    days = {k: row(world)[k] for k in activity.KEYS}
    world.subs.record(BUYER, SUB.format(1), {"status": "Suspended"})
    assert {k: row(world)[k] for k in activity.KEYS} == days
    world.subs.mark_step(BUYER, "consented")
    r = row(world)
    assert {k: r[k] for k in activity.KEYS} == days and r["consented"] is True


def test_a_store_that_fails_never_breaks_the_call(world, monkeypatch):
    bought(world)

    def broken(*a, **k):
        raise mp.MarketplaceError("the table answered HTTP 503", 503)
    monkeypatch.setattr(world.store, "get", broken)
    assert json.loads(call("validate_plan"))["result"]["status"] == "Succeeded"


def test_the_app_page_session_names_the_tenant(world, monkeypatch):
    bought(world)
    world.who.clear()
    monkeypatch.setattr(server, "_identity", lambda ctx: None)
    token = server._WORKLOAD_TOKENS.set(SimpleNamespace(who="digest", tenant=BUYER))
    try:
        call("validate_plan")
    finally:
        server._WORKLOAD_TOKENS.reset(token)
    assert row(world)["first_check_at"] == "2026-12-09"
    token = server._WORKLOAD_TOKENS.set(SimpleNamespace(tenant=BUYER))          # the workload's own: its route records
    try:
        assert server._activity_tenant(None) is None
    finally:
        server._WORKLOAD_TOKENS.reset(token)


# ------------------------------------------------------------------ the Fabric workload ---------------------------------

def _workload_client(claims):
    validator = SimpleNamespace(validate=lambda token: claims)
    return TestClient(Starlette(routes=workload_api.routes(SimpleNamespace(), validator=validator, obo=object())))


def test_the_workload_check_and_a_create_that_made_an_item_write_the_days(world, monkeypatch):
    bought(world)
    made = {"created": []}
    monkeypatch.setattr(workload_api, "run_check", lambda req: {"ok": True})
    monkeypatch.setattr(workload_api, "check_request", lambda b: {**b, "workspace": "ws", "source_name": "lh"})
    monkeypatch.setattr(workload_api, "run_build", lambda req: {"dry_run": req["dry_run"], **made})
    monkeypatch.setattr(workload_api, "build_request", lambda b: {**b, "workspace": "ws", "source_name": "lh",
                                                                  "dry_run": b.get("dry_run", True)})
    c = _workload_client({"tid": BUYER, "oid": OID})
    h = {"Authorization": "Bearer t"}
    assert c.post("/workload/v1/build", json={"dry_run": True}, headers=h).status_code == 200
    assert c.post("/workload/v1/build", json={"dry_run": False}, headers=h).status_code == 200   # nothing created
    assert not set(activity.KEYS) & set(row(world))
    assert c.post("/workload/v1/check", json={}, headers=h).status_code == 200
    made["created"] = [{"type": "GraphQLApi", "id": "x", "name": "Sales API"}]
    assert c.post("/workload/v1/build", json={"dry_run": False}, headers=h).status_code == 200
    r = row(world)
    assert r["first_check_at"] == r["first_create_at"] == r["last_create_at"] == r["last_activity_at"] == "2026-12-09"


def test_route_and_tool_kinds():
    assert activity.tool_kind("validate_plan", None, "ok") == "check"
    assert activity.tool_kind("validate_plan", None, "no_access") is None
    assert activity.tool_kind("create_semantic_model", False, "ok") == "create"
    assert activity.tool_kind("create_semantic_model", True, "ok") is None
    assert activity.tool_kind("create_semantic_model", False, "timeout") is None
    assert activity.route_kind("check", {}, {"error": "x"}) is None
    assert activity.route_kind("review", {}, {}) is None
    assert activity.route_kind("product", {"action": "retire", "dry_run": False}, {}) is None
    assert activity.route_kind("starter", {"dry_run": False}, {"ok": True}) == "create"


# ------------------------------------------------------------------ the operator's list ---------------------------------

def _customers(world):
    """Five customers and a trial, each with one reason to be on the list (and BUYER with none)."""
    bought(world, BUYER)
    world.subs.mark_step(BUYER, "consented")
    world.act.record(BUYER, "check")
    bought(world, QUIET)
    world.subs.mark_step(QUIET, "consented")
    q = row(world, QUIET)
    world.store.put({**{k: v for k, v in q.items() if not k.startswith("_")}, "first_check_at": "2026-10-01",
                     "last_activity_at": "2026-10-20"}, q["_etag"])
    bought(world, NOCONSENT)
    world.act.record(NOCONSENT, "check")
    world.subs.record(FREE, SUB.format(4), {"offer": "krusgraph", "plan": "up-to-5-users", "status": "Subscribed",
                                            "free_trial": True})
    world.subs.mark_step(FREE, "consented")
    world.act.record(FREE, "create")                                             # a Create, never a check
    bought(world, SUSP, status="Suspended")
    world.store.put({"PartitionKey": billing.PARTITION, "RowKey": TRIAL, "first_seen": "2026-12-01T10:00:00Z",
                     "trial_ends": "2026-12-31T10:00:00Z", "first_product": "mcp", "users": "{}"})


def test_the_list_shows_quiet_unconsented_free_month_and_suspended_customers(world):
    _customers(world)
    rep = activity.report(world.store, now=world.clock())
    tenants = {k: [e["tenant"] for e in rep[k]] for k in ("quiet", "no_consent", "free_month", "suspended")}
    assert tenants == {"quiet": [QUIET], "no_consent": [NOCONSENT], "free_month": [FREE, TRIAL], "suspended": [SUSP]}
    assert rep["quiet"][0]["last_activity_at"] == "2026-10-20" and rep["quiet"][0]["days_since"] == 50
    assert rep["free_month"][1]["free_trial"] == "Krusgraph trial" and rep["free_month"][1]["trial_ends"] == "2026-12-31"
    assert rep["recording"] == "on" and rep["counts"]["customers"] == 5
    text = json.dumps(rep)
    assert OID not in text and "@" not in text                                   # ids of tenants, plans and days only


def test_an_active_customer_with_no_day_recorded_is_listed_as_quiet(world):
    bought(world, QUIET)
    rep = activity.report(world.store, now=world.clock())
    assert [(e["tenant"], e["last_activity_at"]) for e in rep["quiet"]] == [(QUIET, None)]
    assert "none recorded" in activity.report_html(rep)


def test_the_app_never_sends_anything_from_the_list():
    src = open(activity.__file__, encoding="utf-8").read().lower()
    for word in ("urlopen", "import requests", "smtp", "webhook", ".emit(", "_http("):
        assert word not in src, word


# ------------------------------------------------------------------ who may read it -------------------------------------

@pytest.fixture
def client(world, monkeypatch):
    monkeypatch.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    monkeypatch.setenv("ENTRA_CLIENT_ID", "cid-123")
    monkeypatch.setenv("KRUSGRAPH_METRICS_TOKEN", TOKEN)
    _customers(world)
    from fabric_backend.server import build_app
    with TestClient(build_app()) as c:
        yield c


def test_without_the_token_setting_the_list_does_not_exist(client, monkeypatch):
    monkeypatch.setenv("KRUSGRAPH_METRICS_TOKEN", "")
    for h in ({}, {"Authorization": "Bearer " + TOKEN}, {"Accept": "text/html"}):
        assert client.get("/admin/customers", headers=h).status_code == 404
    assert client.post("/admin/customers", data={"token": TOKEN}).status_code == 404
    monkeypatch.setenv("KRUSGRAPH_METRICS_TOKEN", "short")                       # under 32 characters counts as unset
    assert client.get("/admin/customers", headers={"Authorization": "Bearer short"}).status_code == 404


def test_anyone_without_the_token_gets_403_and_no_tenant_id(client):
    customer_jwt = "eyJhbGciOiJSUzI1NiJ9.eyJ0aWQiOiJhMWExYTFhMS0wMDAwIn0.c2ln"   # a customer's own sign-in
    for h in ({}, {"Authorization": "Bearer wrong"}, {"Authorization": "Bearer " + customer_jwt},
              {"Authorization": TOKEN}, {"Authorization": "Basic " + TOKEN}):
        r = client.get("/admin/customers", headers=h)
        assert r.status_code == 403 and BUYER not in r.text and QUIET not in r.text, h
    r = client.get("/admin/customers?token=" + TOKEN)                           # never from the address
    assert r.status_code == 403 and QUIET not in r.text
    r = client.get("/admin/customers", headers={"Accept": "text/html"})
    assert r.status_code == 403 and 'action="/admin/customers"' in r.text and QUIET not in r.text
    r = client.post("/admin/customers", data={"token": "wrong"})
    assert r.status_code == 403 and "not right" in r.text and QUIET not in r.text
    assert client.put("/admin/customers", headers={"Authorization": "Bearer " + TOKEN}).status_code == 405


def test_the_operator_reads_the_list_as_json_or_a_page(client):
    r = client.get("/admin/customers", headers={"Authorization": "Bearer " + TOKEN})
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store" and "noindex" in r.headers["x-robots-tag"]
    assert [e["tenant"] for e in r.json()["quiet"]] == [QUIET]
    r = client.post("/admin/customers", data={"token": TOKEN})
    assert r.status_code == 200 and "Quiet and stuck customers" in r.text and QUIET in r.text and SUSP in r.text
    assert r.headers["x-frame-options"] == "DENY" and "default-src 'none'" in r.headers["content-security-policy"]
    assert TOKEN not in r.text


def test_the_workload_token_does_not_open_the_list(world, monkeypatch):
    monkeypatch.setenv("KRUSGRAPH_METRICS_TOKEN", TOKEN)
    c = _workload_client({"tid": BUYER, "oid": OID})
    assert c.get("/admin/customers", headers={"Authorization": "Bearer t"}).status_code == 404   # no such route there


# ------------------------------------------------------------------ the privacy page ------------------------------------

def test_privacy_describes_the_activity_dates_and_whether_they_are_on(monkeypatch):
    monkeypatch.delenv("KRUSGRAPH_ACTIVITY_DATES", raising=False)
    md = " ".join(pages.privacy_md().split())
    assert "### Activity dates" in md and "This is not switched on yet." in md
    for words in ("the day of the first check", "the day of the first Create that succeeded",
                  "the day of the latest check or Create", "the day of the latest Create", "no time of day",
                  "no user id, name or e-mail", "at most once a day per organisation", "no e-mail and no notification",
                  "Activity dates per organisation (when switched on)", "activity dates, as long as the row they are in"):
        assert words in md, words
    monkeypatch.setenv("KRUSGRAPH_ACTIVITY_DATES", "1")
    md = " ".join(pages.privacy_md().split())
    assert "This is switched on. When the operator" in md and "This is not switched on yet." not in md
