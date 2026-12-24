"""PERF1 (fabric_backend/perf1.py): less repeated work on the workload editor's requests, measured on the shop doubles.

Always on: inside one workload request the source is resolved once and one SQL connection serves every caller in turn
(the review's table-gap line no longer logs in a second time), and the check counts a key the plan already counted
in the same call only once. The answers stay exactly the same. With KRUSGRAPH_PERF1 on: gzip for the hosted editor's
files and the engine's answers, connections and the plan's reads (counts and names only) kept between requests of the
same sign-in for a short while, and the check's statements sent ahead on at most four connections; the answers are
still the same. Nothing here calls Fabric: tests/golden_support.py's doubles."""
import gzip
import json
import re
import sys
import threading

import pytest

pytest.importorskip("jwt")
from starlette.testclient import TestClient  # noqa: E402

import golden_support as gs  # noqa: E402
from fabric_backend import budget, perf1, server, workload_api  # noqa: E402
from fabric_backend.entra import Validator  # noqa: E402
from test_workload_api import FABRIC_ORIGIN, SRC, WL, FakeJWKS, FakeOBO, tok  # noqa: E402

STAMP = re.compile(r'"(checked_at|correlation_id|at|created_at|confirm|confirm_update)": "[^"]*"')


@pytest.fixture(scope="module")
def keys():
    from cryptography.hazmat.primitives.asymmetric import rsa
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return priv, priv.public_key()


@pytest.fixture
def api(keys, monkeypatch):
    import requests
    from starlette.applications import Starlette
    priv, pub = keys
    fake = gs.FakeFabric()
    for verb in ("get", "post", "patch"):
        monkeypatch.setattr(requests, verb, getattr(fake, verb))
    odbc = gs.fake_pyodbc()
    monkeypatch.setitem(sys.modules, "pyodbc", odbc)
    monkeypatch.setattr(server, "limiter", None)
    monkeypatch.delenv(perf1.SWITCH, raising=False)
    perf1.pool_clear()
    app = Starlette(routes=workload_api.routes(WL, Validator(WL, FakeJWKS(pub)), FakeOBO()))
    token = tok(priv)
    yield TestClient(app), fake, odbc, token
    perf1.pool_clear()


def post(client, path, body, token, **headers):
    return client.post(workload_api.PREFIX + path, json=body,
                       headers={"Authorization": f"Bearer {token}", "Origin": FABRIC_ORIGIN, **headers})


def listings(fake) -> int:
    return sum(1 for m, p in fake.calls if m == "GET" and p.endswith(f"/workspaces/{gs.WS}/items"))


def lakehouse_reads(fake) -> int:
    return sum(1 for m, p in fake.calls if m == "GET" and p.endswith(f"/lakehouses/{gs.LH}"))


def same(a, b) -> bool:
    def norm(x):
        return STAMP.sub('"X": "X"', json.dumps(x, sort_keys=True))
    return norm(a) == norm(b)


def flow(client, token, outputs=None) -> dict:
    """The editor's order: review, check, a dry run of a few outputs, and Create of one of them."""
    out = {"review": post(client, "/review", SRC, token).json()}
    out["check"] = post(client, "/check", {**SRC, "review": out["review"]["review"]}, token).json()
    rv = out["check"].get("review") or out["review"]["review"]
    outs = outputs or [{"kind": "graphql", "name": "perf_api"}, {"kind": "semantic_model", "name": "perf_model"},
                       {"kind": "report", "name": "perf_report"}]
    out["dry"] = post(client, "/build", {**SRC, "outputs": outs, "review": rv}, token).json()
    out["create"] = post(client, "/build", {**SRC, "outputs": outs, "review": rv, "dry_run": False, "only": ["graphql"]}, token).json()
    return out


# ------------------------------------------------------------------ always on: within one request ------------------

def test_a_review_resolves_the_source_once_and_logs_in_to_sql_once(api):
    client, fake, odbc, token = api
    r = post(client, "/review", SRC, token)
    assert r.status_code == 200, r.text
    assert len(odbc.dsns) == 1                     # the table-gap line's schema list used the review's connection
    assert listings(fake) == 1 and lakehouse_reads(fake) == 1   # before PERF1: 2 logins, 3 listings, 3 reads of the item


def test_the_check_counts_a_key_the_plan_counted_only_once(api):
    client, fake, odbc, token = api
    rv = post(client, "/review", SRC, token).json()["review"]
    odbc.log.clear()
    out = post(client, "/check", {**SRC, "review": rv}, token).json()
    assert out["check"]["checked"] > 0 and out["check"]["keys"]["passed"] > 0, out["check"]
    keys = [s for s in odbc.log if "distinct_keys" in s]
    assert keys and len(keys) == len(set(keys))    # before PERF1 each key statement ran twice (the plan's F2, then validate)


def test_outside_a_workload_request_every_caller_gets_its_own_connection(monkeypatch):
    odbc = gs.fake_pyodbc()
    monkeypatch.setitem(sys.modules, "pyodbc", odbc)
    item = {"sql_host": gs.SQL_HOST, "sql_db": "demo_lh"}
    a, b = server._execute_factory(item, "t"), server._execute_factory(item, "t")
    assert a is not b and len(odbc.dsns) == 2      # the MCP tools: as before


def test_within_a_request_a_connection_is_reused_in_turn_and_never_shared_at_once():
    opened = []

    def opener():
        def run(sql):
            return [{"n": len(opened)}]
        run.close = lambda: None
        opened.append(run)
        return run
    item = {"sql_host": "h", "sql_db": "d"}
    with perf1.request_scope("review"):
        a = perf1.connection(item, "t", opener)
        b = perf1.connection(item, "t", opener)          # a is still out: b gets its own
        assert len(opened) == 2
        a.close()
        c = perf1.connection(item, "t", opener)          # a's connection, given back, serves c
        assert len(opened) == 2 and c("select 1") == [{"n": 2}]
        b.close()
        c.close()
        assert c("select 1") == [{"n": 2}]              # used after close, as before: it is leased again
    with perf1.request_scope("review"):
        perf1.connection(item, "other-token", opener)
    assert len(opened) == 3                              # another sign-in never shares


def test_threads_of_one_request_never_run_on_the_same_connection_at_once():
    busy, clash, opened = set(), [], []

    def opener():
        me = object()

        def run(sql):
            if me in busy:
                clash.append(sql)
            busy.add(me)
            threading.Event().wait(0.01)
            busy.discard(me)
            return []
        run.close = lambda: None
        opened.append(me)
        return run
    item = {"sql_host": "h", "sql_db": "d"}

    def work():
        for _ in range(5):
            c = perf1.connection(item, "t", opener)
            c("select 1")
            c.close()
    import contextvars
    with perf1.request_scope("check"):
        ts = [threading.Thread(target=contextvars.copy_context().run, args=(work,)) for _ in range(4)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
    assert clash == [] and len(opened) <= 4


def test_the_source_is_kept_only_when_it_has_an_sql_endpoint_and_each_caller_gets_a_copy():
    calls = []

    def resolve(ws, name, headers):
        calls.append(name)
        if name == "missing":
            raise LookupError(name)
        return {"id": name, "sql_host": None if name == "new_lh" else "h", "props": {"a": 1}}
    h = {"Authorization": "Bearer x"}
    with perf1.request_scope("schemas"):
        one = perf1.source("ws", "lh", h, resolve)
        one["props"]["a"] = 2                           # a caller's change never reaches the next caller
        assert perf1.source("ws", "lh", h, resolve)["props"]["a"] == 1
        perf1.source("ws", "new_lh", h, resolve)
        perf1.source("ws", "new_lh", h, resolve)        # still provisioning: read again
        for _ in range(2):
            with pytest.raises(LookupError):
                perf1.source("ws", "missing", h, resolve)
        perf1.source("ws", "lh", {"Authorization": "Bearer y"}, resolve)   # another sign-in reads its own
    assert calls == ["lh", "new_lh", "new_lh", "missing", "missing", "lh"]
    perf1.source("ws", "lh", h, resolve)                # no request: as before
    assert calls[-1] == "lh" and len(calls) == 7


def test_a_create_without_the_switch_keeps_its_own_lookups():
    with perf1.request_scope("build", {"dry_run": False}) as state:
        assert state is None
    with perf1.request_scope("lifecycle", {"dry_run": True}) as state:
        assert state is None
    with perf1.request_scope("build", {"dry_run": True}) as state:
        assert state is not None and state["memo"] is None and not state["pool"]


def test_the_flow_answers_the_same_with_and_without_the_switch(api, monkeypatch):
    client, fake, odbc, token = api
    off = flow(client, token)
    client2, fake2, odbc2 = client, gs.FakeFabric(), gs.fake_pyodbc()
    import requests
    for verb in ("get", "post", "patch"):
        monkeypatch.setattr(requests, verb, getattr(fake2, verb))
    monkeypatch.setitem(sys.modules, "pyodbc", odbc2)
    monkeypatch.setenv(perf1.SWITCH, "1")
    on = flow(client2, token)
    for step in off:
        assert same(off[step], on[step]), step
    # the check's connections for its statements sent ahead (at most three, fewer when one is given back in time) are the
    # only new logins: the review's serves the rest
    assert 1 < len(odbc2.dsns) <= 1 + (perf1.WORKERS - 1) <= len(odbc.dsns)
    assert len(odbc2.log) < len(odbc.log)                        # and fewer statements
    assert on["create"]["created"] and fake2.created              # the Create still created


# ------------------------------------------------------------------ KRUSGRAPH_PERF1 on ------------------------------

def test_with_the_switch_a_later_request_reuses_the_connection_and_the_plans_reads(api, monkeypatch):
    client, fake, odbc, token = api
    monkeypatch.setenv(perf1.SWITCH, "on")
    rv = post(client, "/review", SRC, token).json()["review"]
    assert len(odbc.dsns) == 1 and perf1.pool_size() == 1
    before = len(odbc.log)
    out = post(client, "/build", {**SRC, "outputs": [{"kind": "graphql", "name": "perf_api"}], "review": rv}, token).json()
    assert out["dry_run"] is True and len(odbc.dsns) == 1        # no second login
    assert len(odbc.log) == before                                # the plan's reads came from the review's
    post(client, "/review", SRC, token)
    assert len(odbc.log) > before                                 # a review always reads afresh


def test_only_counts_and_names_are_kept_never_a_row_value():
    assert perf1.keepable("SELECT TABLE_NAME FROM INFORMATION_SCHEMA.COLUMNS", [{"TABLE_NAME": "orders"}])
    assert perf1.keepable("SELECT COUNT_BIG(*) AS n", [{"n": 3, "nulls": None}])
    from decimal import Decimal
    assert perf1.keepable("SELECT AVG(x) AS a", [{"a": Decimal("1.5")}])
    assert not perf1.keepable("SELECT TOP 5 name FROM [shop].[customers]", [{"name": "Harbour Bikes"}])
    assert not perf1.keepable("SELECT flag", [{"flag": True}])
    assert not perf1.keepable("SELECT d", [{"d": __import__("datetime").date(2026, 1, 1)}])


def test_a_ddl_statement_forgets_what_was_kept(monkeypatch):
    monkeypatch.setenv(perf1.SWITCH, "1")
    perf1.pool_clear()
    ran = []

    def opener():
        def run(sql):
            ran.append(sql)
            return [{"n": 1}]
        run.statement = lambda sql: ran.append(sql)
        run.close = lambda: None
        return run
    item = {"sql_host": "h", "sql_db": "d"}
    with perf1.request_scope("review"):
        perf1.connection(item, "t", opener)("SELECT COUNT_BIG(*) AS n")
    assert perf1.memo_fresh(item, "t")
    with perf1.request_scope("build", {"dry_run": False}):
        c = perf1.connection(item, "t", opener)
        c("SELECT COUNT_BIG(*) AS n")                  # from the review's reads
        assert ran == ["SELECT COUNT_BIG(*) AS n"]
        c.statement("CREATE OR ALTER VIEW v AS SELECT 1 AS n")
        c("SELECT COUNT_BIG(*) AS n")                  # read again after the DDL
    assert ran[-1] == "SELECT COUNT_BIG(*) AS n" and len(ran) == 3 and not perf1.memo_fresh(item, "t")
    perf1.pool_clear()


def test_pooled_connections_expire_and_are_bounded(monkeypatch):
    monkeypatch.setenv(perf1.SWITCH, "1")
    perf1.pool_clear()
    closed = []

    def opener():
        def run(sql):
            return []
        run.close = lambda: closed.append(run)
        return run
    for i in range(perf1.POOL_MAX + 3):
        with perf1.request_scope("schemas"):
            perf1.connection({"sql_host": f"h{i}", "sql_db": "d"}, "t", opener).close()
    assert perf1.pool_size() == perf1.POOL_MAX and len(closed) == 3
    clock = [1000.0]
    monkeypatch.setattr(perf1.time, "monotonic", lambda: clock[0])
    perf1.pool_clear()
    closed.clear()
    with perf1.request_scope("schemas"):
        perf1.connection({"sql_host": "h", "sql_db": "d"}, "t", opener).close()
    clock[0] += perf1.IDLE_SECONDS + 1
    opened_before = len(closed)
    with perf1.request_scope("schemas"):
        perf1.connection({"sql_host": "h", "sql_db": "d"}, "t", opener).close()
    assert len(closed) == opened_before + 1           # the idle one was closed, a new one opened
    perf1.pool_clear()


def test_without_the_switch_nothing_is_kept_between_requests(api):
    client, fake, odbc, token = api
    post(client, "/review", SRC, token)
    post(client, "/review", SRC, token)
    assert len(odbc.dsns) == 2 and perf1.pool_size() == 0


# ------------------------------------------------------------------ the check's statements sent ahead --------------

def counting():
    """A shop connection that records each statement and how many ran at the same time."""
    from tests.test_evidence import python_execute
    base = python_execute()
    state = {"now": 0, "most": 0, "sent": [], "lock": threading.Lock()}

    def make():
        def run(sql):
            with state["lock"]:
                state["now"] += 1
                state["most"] = max(state["most"], state["now"])
                state["sent"].append(sql)
            try:
                threading.Event().wait(0.005)
                return base(sql)
            finally:
                with state["lock"]:
                    state["now"] -= 1
        run.dialect = getattr(base, "dialect", None)
        run.close = lambda: None
        return run
    return make, state


def test_prefetched_validate_gives_the_same_answer_and_steps_with_at_most_four_at_once(monkeypatch):
    from fabric_backend import evidence as ev
    from tests.test_evidence import shop_plan
    plan = shop_plan(keys={"order_items": ["order_id", "line_no"]})
    make, state = counting()
    steps_off = []
    off = ev.validate(plan, make(), on_step=lambda d, t: steps_off.append((d, t)))
    monkeypatch.setenv(perf1.SWITCH, "1")
    make2, state2 = counting()
    steps_on = []
    on = perf1.prefetched_validate(ev.validate, plan, make2(), opener=make2, on_step=lambda d, t: steps_on.append((d, t)))
    assert on == off and steps_on == steps_off
    assert 1 < state2["most"] <= perf1.WORKERS
    assert sorted(set(state2["sent"])) == sorted(set(state["sent"]))   # the same statements, each once


def test_prefetched_validate_without_the_switch_is_validate(monkeypatch):
    from fabric_backend import evidence as ev
    from tests.test_evidence import shop_plan
    monkeypatch.delenv(perf1.SWITCH, raising=False)
    make, state = counting()
    opened = []
    perf1.prefetched_validate(ev.validate, shop_plan(), make(), opener=lambda: opened.append(1))
    assert opened == [] and state["most"] == 1


def test_a_statement_that_fails_ahead_fails_where_validate_asks_for_it(monkeypatch):
    from fabric_backend import evidence as ev
    from tests.test_evidence import python_execute, shop_plan
    base = python_execute()

    def make():
        def run(sql):
            if "[shop].[products]" in sql and "distinct_keys" in sql:
                raise RuntimeError("Invalid object name")
            return base(sql)
        run.dialect = getattr(base, "dialect", None)
        return run
    off = ev.validate(shop_plan(), make())
    monkeypatch.setenv(perf1.SWITCH, "1")
    on = perf1.prefetched_validate(ev.validate, shop_plan(), make(), opener=make)
    assert on == off and "not_counted" in json.dumps(on)


def test_past_the_budget_nothing_is_sent_ahead(monkeypatch):
    from fabric_backend import evidence as ev
    from tests.test_evidence import shop_plan
    monkeypatch.setenv(perf1.SWITCH, "1")
    make, state = counting()
    opened = []
    with budget.call(seconds=0.0):
        out = perf1.prefetched_validate(ev.validate, shop_plan(), make(), opener=lambda: opened.append(1) or make())
    assert state["sent"] == [] and budget.NOT_CHECKED in json.dumps(out)


# ------------------------------------------------------------------ gzip (switch on) --------------------------------

def test_engine_answers_are_gzipped_only_with_the_switch(api, monkeypatch):
    client, fake, odbc, token = api
    r = post(client, "/review", SRC, token, **{"Accept-Encoding": "gzip"})
    assert "content-encoding" not in r.headers
    plain = r.json()
    monkeypatch.setenv(perf1.SWITCH, "1")
    r = client.post(workload_api.PREFIX + "/review", json=SRC, headers={"Authorization": f"Bearer {token}", "Origin": FABRIC_ORIGIN,
                                                                     "Accept-Encoding": "gzip"})
    assert r.headers["content-encoding"] == "gzip" and "Accept-Encoding" in r.headers["vary"] and "Origin" in r.headers["vary"]
    assert same(r.json(), plain)
    r = post(client, "/review", SRC, token, **{"Accept-Encoding": "gzip;q=0"})
    assert "content-encoding" not in r.headers


@pytest.mark.parametrize("header, want", [("gzip", True), ("br, gzip;q=0.5", True), ("*", True), ("gzip;q=0", False),
                                          ("identity", False), ("", False), ("deflate, br", False)])
def test_accept_encoding(header, want):
    assert perf1.accepts_gzip(header) is want


def test_the_hosted_editor_files_are_gzipped_only_with_the_switch(monkeypatch, tmp_path):
    from test_workload_host import HOST, client_for, on as host_on
    d = tmp_path / "dist"
    d.mkdir()
    (d / "index.html").write_text("<html><head></head><body></body></html>", encoding="utf-8")
    body = ("console.log('editor');" * 400).encode()
    (d / "845.bundle.0f3a.js").write_bytes(body)
    (d / "tiny.0f3a.js").write_bytes(b"x()")
    monkeypatch.delenv(perf1.SWITCH, raising=False)
    c = client_for(monkeypatch, d)
    r = c.get("/845.bundle.0f3a.js", headers={**host_on(HOST), "accept-encoding": "gzip"})
    assert r.status_code == 200 and "content-encoding" not in r.headers and r.content == body
    assert r.headers["vary"] == "Origin" and r.headers["content-length"] == str(len(body))     # as before
    monkeypatch.setenv(perf1.SWITCH, "1")
    r = c.get("/845.bundle.0f3a.js", headers={**host_on(HOST), "accept-encoding": "gzip, br"}, )
    assert r.headers["content-encoding"] == "gzip" and r.content == body                       # the client unpacks it
    assert "immutable" in r.headers["cache-control"] and "Accept-Encoding" in r.headers["vary"]
    raw = c.get("/845.bundle.0f3a.js", headers={**host_on(HOST), "accept-encoding": "identity"})
    assert "content-encoding" not in raw.headers and raw.content == body and "Accept-Encoding" in raw.headers["vary"]
    assert gzip.decompress(perf1.gzip_file(d / "845.bundle.0f3a.js", body)) == body
    small = c.get("/tiny.0f3a.js", headers={**host_on(HOST), "accept-encoding": "gzip"})
    assert "content-encoding" not in small.headers and small.content == b"x()"
    head = c.head("/845.bundle.0f3a.js", headers={**host_on(HOST), "accept-encoding": "gzip"})
    assert head.content == b"" and int(head.headers["content-length"]) < len(body)


# ------------------------------------------------------------------ the editor's bundle ----------------------------

def test_the_editor_bundle_names_files_by_their_own_content():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / "workload" / "Workload"
    cfg = (root / "webpack.config.js").read_text(encoding="utf-8")
    assert '"bundle.[contenthash].js"' in cfg and '"[id].bundle.[contenthash].js"' in cfg and 'runtimeChunk: "single"' in cfg
    assert "[fullhash]" not in cfg.split("output:")[1].split("},")[0]
    dev = (root / "devServer" / "webpack.dev.js").read_text(encoding="utf-8")
    assert "bundle.[fullhash].js" in dev                           # hot reload in development, as before
    index = (root / "app" / "index.ts").read_text(encoding="utf-8")
    assert 'webpackChunkName: "kg-ui"' in index and 'webpackChunkName: "kg-worker"' in index
    editor = (root / "app" / "items" / "ModelItem" / "ModelItemEditor.tsx").read_text(encoding="utf-8")
    views = (root / "app" / "items" / "ModelItem" / "ModelItemViews.tsx").read_text(encoding="utf-8")
    assert 'from "./NextStepsView"' not in editor and 'from "./NextStepsView"' not in views
