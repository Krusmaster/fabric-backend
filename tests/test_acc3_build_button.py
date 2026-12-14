"""Round ACC3: Build everything that passed, the screen in the Krusgraph item and the seam to its engine.

The engine (what the button builds) is part of the hosted service and not in this repository; fabric_backend/build_all.py
imports it when it is installed. These tests use a tiny invented engine (FAKE below: it holds back every relationship
and lets the default keep a key); the real engine's tests live with the engine. Off by default: without the switch or
without the engine, the route is not there, /access says nothing new, `only_passed` is refused, and the review file,
apply_review and /build's request are byte for byte as on main (digests of the same inputs taken on origin/main
4d46ff32). The screen itself is tested with vitest (workload/Workload/app/items/ModelItem/acc3BuildAll.test.tsx)."""
import hashlib
import json
import sys
import types

import pytest

pytest.importorskip("jwt")

from test_stdio_server import sqlite_execute  # noqa: E402
from test_workload_api import WL, FakeJWKS, keys, tok  # noqa: E402,F401
from test_workload_build import ScopedOBO, _post  # noqa: E402
from fabric_backend import build_all as B, evidence, review as R, seed, server, workload_api as W  # noqa: E402
from fabric_backend.entra import Validator  # noqa: E402
from fabric_backend.infer import plan  # noqa: E402

SRC = {"platform": "fabric", "source": "demo_lh", "schema": "shop"}


def _h(o) -> str:
    return hashlib.sha256(json.dumps(o, sort_keys=True, default=str).encode()).hexdigest()[:16]


def _fake(api=1):
    """An invented engine with the seam's contract: nothing of the real rules."""
    m = types.ModuleType("fake_engine")
    m.API = api
    m.calls = []

    def parse(body):
        if not isinstance(body, dict) or body.get("mode") not in ("a", None):
            raise W.BadRequest("fake: mode is a")
        return {"mode": "a", "workspace": body.get("workspace")}

    def run(req):
        m.calls.append(req)
        return {"button": B.BUTTON, "fake": True, "licence_checked": req.get("licence_checked")}

    m.parse, m.run = parse, run
    m.held_back = lambda p, review: {it["id"]: {"because": "fake: waits"} for it in review["items"]
                                     if it["type"] == "relationship" and it["review"] != "rejected"}
    m.may_default = lambda it: it["type"] == "key"
    return m


def _client(keys, monkeypatch):
    from starlette.applications import Starlette
    from starlette.testclient import TestClient
    priv, pub = keys
    monkeypatch.setattr(server, "limiter", None)
    return TestClient(Starlette(routes=W.routes(WL, Validator(WL, FakeJWKS(pub)), ScopedOBO(None)))), priv


def _shop():
    s = seed.schema("shop")
    p = plan(s)
    checks = evidence.validate(p, sqlite_execute())
    return p, R.build(p, plan(s), SRC, checks=checks, checked_at="2026-12-14T10:00:00Z")


# ------------------------------------------------------------------ the seam ----------------------------------------

def test_the_seam_finds_no_engine_in_the_open_source_build_and_honours_off(monkeypatch):
    monkeypatch.setenv(B.SWITCH, "1")
    with B.use(None):
        assert B.engine() is None and not B.on() and B.switched_on() and B.may_default({"type": "key"}) is False
        assert B.run({})["kind"] == "switched_off" and "not in this build" in B.run({})["error"]
        with pytest.raises(RuntimeError, match="not in this build"):
            B.held_back(None, {"items": []})
    saved = dict(B._state)
    try:
        for env, mods, want in ((dict(KRUSGRAPH_SAP_PACK="off"), {}, (None, None)),
                                ({}, {B.PACKAGE: None}, (None, None))):
            B._state.update(loaded=False, module=None, error=None)
            for k, v in env.items():
                monkeypatch.setenv(k, v)
            for k, v in mods.items():
                monkeypatch.setitem(sys.modules, k, v)
            assert (B.engine(), B.error()) == want
            monkeypatch.delenv("KRUSGRAPH_SAP_PACK", raising=False)
        pkg, mod = types.ModuleType(B.PACKAGE), _fake(api=2)
        pkg.__path__ = []
        monkeypatch.setitem(sys.modules, B.PACKAGE, pkg)
        monkeypatch.setitem(sys.modules, B.MODULE, mod)
        B._state.update(loaded=False, module=None, error=None)
        assert B.engine() is None and "API 2" in B.error()
        mod.API = 1
        B._state.update(loaded=False, module=None, error=None)
        assert B.engine() is mod and B.on()
    finally:
        B._state.clear()
        B._state.update(saved)


# ------------------------------------------------------------------ off: nothing changes ----------------------------

@pytest.mark.parametrize("engine,switch", [(None, "1"), ("fake", None), (None, None)])
def test_off_or_without_the_engine_there_is_no_route_no_signal_and_only_passed_is_refused(keys, monkeypatch, engine, switch):
    if switch:
        monkeypatch.setenv(B.SWITCH, switch)
    else:
        monkeypatch.delenv(B.SWITCH, raising=False)
    with B.use(_fake() if engine else None):
        paths = [r.path for r in W.routes(WL, object(), object())]
        assert W.PREFIX + "/build-all" not in paths
        client, priv = _client(keys, monkeypatch)
        assert _post(client, "/build-all", {"mode": "a"}, tok(priv)).status_code == 404
        assert "build_all" not in _post(client, "/access", {}, tok(priv)).json()
        with pytest.raises(W.BadRequest, match="switched off" if engine else "not in this build"):
            W.build_request({"workspace": "w", "source": "s", "schema": "shop", "review": {},
                             "outputs": [{"kind": "graphql", "name": "a"}], "only_passed": True})


def test_off_the_review_file_apply_review_and_build_request_are_byte_for_byte_as_on_main(monkeypatch):
    monkeypatch.delenv(B.SWITCH, raising=False)
    s = seed.schema("shop")
    p, base = plan(s), plan(s)
    checks = evidence.validate(p, sqlite_execute())
    for engine in (None, _fake()):
        with B.use(engine):
            r0 = R.build(p, base, SRC)
            r1 = R.build(p, base, SRC, checks=checks, checked_at="2026-12-14T10:00:00Z")
            rel = next(it["id"] for it in r1["items"] if it["type"] == "relationship")
            r2 = R.build(p, base, SRC, decisions=[{"item": rel, "review": "rejected", "reason": "x"},
                                                  {"item": "key:orders", "review": "accepted"}], previous=r1)
            ap = W.apply_review(p, r2)
            assert (_h(r0), _h(r1), _h(r2)) == ("f60f779134675135", "e82ccf67ef67899d", "3d7963b0feca41d2")
            assert _h([ap[1], sorted(ap[0].keys), [(r.source, r.source_cols, r.target) for r in ap[0].relationships]]) == "97817a3486228bfd"
            body = {"workspace": "w", "source": "s", "schema": "shop", "review": r1,
                    "outputs": [{"kind": "semantic_model", "name": "m"}, {"kind": "report", "name": "r"}]}
            assert _h(W.build_request(body)) == "5fea4678db5a2d0b"
            assert (_h(R.markdown(r2)), _h(R.summary(r2))) == ("3abc16438b1116fe", "eef1caa3f890599e")


GOT = [{"state": "off"}, {"state": "trial", "words": "12 days left of the trial.", "days_left": 12, "trial_ends": "2027-01-01",
       "offer_url": "https://example.invalid/offer", "user": "not-shown", "refusal": None},
       {"state": "ended", "words": "", "notice": "n"}]
BEFORE = [{"state": "off", "words": ""},          # access_answer of the three as on main before ACC3
          {"state": "trial", "words": "12 days left of the trial.", "days_left": 12, "trial_ends": "2027-01-01",
           "offer_url": "https://example.invalid/offer"},
          {"state": "ended", "words": "", "notice": "n"}]


def test_the_access_answer_carries_the_signal_only_with_the_switch_and_the_engine(monkeypatch):
    monkeypatch.delenv(B.SWITCH, raising=False)
    with B.use(_fake()):
        assert [W.access_answer(g) for g in GOT] == BEFORE
        assert [list(W.access_answer(g)) for g in GOT] == [list(b) for b in BEFORE]
        monkeypatch.setenv(B.SWITCH, "1")
        assert [W.access_answer(g) for g in GOT] == [{**b, "build_all": True} for b in BEFORE]
    with B.use(None):
        assert [W.access_answer(g) for g in GOT] == BEFORE


# ------------------------------------------------------------------ on, with the invented engine -------------------

def test_on_the_route_hands_the_request_to_the_engine_signed_in_only(keys, monkeypatch):
    monkeypatch.setenv(B.SWITCH, "1")
    fake = _fake()
    with B.use(fake):
        client, priv = _client(keys, monkeypatch)
        paths = [r.path for r in W.routes(WL, object(), object())]
        assert paths[-1] == W.PREFIX + "/build-all" and paths.count(W.PREFIX + "/build-all") == 1
        r = _post(client, "/build-all", {"mode": "a", "workspace": "w"}, tok(priv))
        assert r.status_code == 200 and r.json()["fake"] is True and fake.calls[0]["workspace"] == "w"
        assert _post(client, "/build-all", {"mode": "b"}, tok(priv)).status_code == 400
        assert client.post(W.PREFIX + "/build-all", json={"mode": "a"}).status_code in (401, 403)
        assert len(fake.calls) == 1
        assert _post(client, "/access", {}, tok(priv)).json()["build_all"] is True


def test_only_passed_leaves_out_what_the_engine_holds_back_server_side(monkeypatch):
    monkeypatch.setenv(B.SWITCH, "1")
    p, rv = _shop()
    with B.use(_fake()):
        kept, left = W.apply_review(p, rv, only_passed=True)
        assert kept.relationships == [] and kept.keys == p.keys
        assert {x["because"] for x in left} == {"fake: waits"} and len(left) == len(p.relationships)
        assert W.build_request({"workspace": "w", "source": "s", "schema": "shop", "review": rv,
                                "outputs": [{"kind": "graphql", "name": "a"}], "only_passed": True})["only_passed"] is True
        with pytest.raises(W.BadRequest, match="true or false"):
            W.build_request({"workspace": "w", "source": "s", "schema": "shop", "review": rv,
                             "outputs": [{"kind": "graphql", "name": "a"}], "only_passed": "yes"})
        assert W.apply_review(p, rv) == W.apply_review(p, rv, only_passed=False)


def test_the_review_file_tells_the_defaults_acceptance_from_a_persons_and_keeps_it_only_while_the_engine_does():
    p, r1 = _shop()
    s = seed.schema("shop")
    key = next(it for it in r1["items"] if it["type"] == "key")["id"]
    rel = next(it for it in r1["items"] if it["type"] == "relationship")["id"]
    other = [it["id"] for it in r1["items"] if it["type"] == "key"][1]
    decisions = [{"item": key, "review": "accepted", "by": "default", "how": "rule K2, counted 2026-12-14"},
                 {"item": rel, "review": "accepted", "by": "default", "how": "rule R1"},
                 {"item": other, "review": "accepted"}]
    with B.use(_fake()):                                   # the fake keeps a key's default acceptance, never a link's
        r2 = R.build(p, plan(s), SRC, decisions=decisions, previous=r1)
        by = {it["id"]: it for it in r2["items"]}
        assert (by[key]["accepted_by"], by[key]["accepted_how"]) == ("default", "rule K2, counted 2026-12-14")
        assert by[rel]["review"] == "proposed" and "accepted_by" not in by[rel]
        assert by[other]["review"] == "accepted" and "accepted_by" not in by[other]
        n = sum(1 for it in r2["items"] if it["review"] == "accepted")
        assert (r2["counts"]["accepted_by_default"], r2["counts"]["accepted_by_person"]) == (1, n - 1)
        assert "| accepted by default (rule K2, counted 2026-12-14) |" in R.markdown(r2)
        assert f"{n} accepted (1 by default)" in R.summary(r2)
        r3 = R.build(p, plan(s), SRC, previous=r2)          # carried on a re-read
        assert {it["id"]: it.get("accepted_by") for it in r3["items"]}[key] == "default"
        r4 = R.build(p, plan(s), SRC, decisions=[{"item": key, "review": "accepted"}], previous=r2)
        assert "accepted_by" not in {it["id"]: it for it in r4["items"]}[key]   # a person's decision replaces it
    with B.use(None):                                      # without the engine, a default's acceptance goes back
        r5 = R.build(p, plan(s), SRC, previous=r2)
        assert {it["id"]: it for it in r5["items"]}[key]["review"] == "proposed"
        assert "accepted_by_default" not in r5["counts"]


def test_the_licence_a_create_would_meet_is_handed_to_the_engine_never_refused_here(keys, monkeypatch):
    monkeypatch.setenv(B.SWITCH, "1")
    fake = _fake()
    with B.use(fake):
        client, priv = _client(keys, monkeypatch)
        r = _post(client, "/build-all", {"mode": "a", "workspace": "w"}, tok(priv))
        assert r.status_code == 200 and "licence_checked" in fake.calls[0] and "create_refusal" in fake.calls[0]


def test_no_engine_rules_and_no_banned_words_in_the_public_seam():
    import inspect
    src = inspect.getsource(B).lower()
    for word in ("choose_schemas", "choose_source", "mark_default", "table_limit", "needs_decision", "rule s1", "rule c1",
                 "accelerator", "one-click", "one click", "seamless", "faster", "in minutes", "proven", "certified"):
        assert word not in src
