"""2026-12-24, round DUP1: the engine refuses a second Create of an item while a step of an earlier Create of the same
item is still running (fabric_backend/create_guard.py, switch KRUSGRAPH_DUP1, off by default).

On the Fabric doubles of tests/test_workload_create.py, with the operation store in memory (tests/test_n197_background.py):
switch off (as before), a running step (refused, nothing sent to Fabric), an ended step (goes on), a step past the window
(goes on), POL2's Continue (the earlier create id) and continue_create, and two requests at nearly the same moment.
Synthetic shop data only; nothing reaches Fabric.
"""
import threading
import time

import pytest

pytest.importorskip("jwt")

from test_workload_api import SRC, tok  # noqa: E402
from test_workload_create import _review, make  # noqa: E402,F401
from test_workload_api import keys  # noqa: E402,F401
from fabric_backend import create_guard, operations, registration_store, workload_api  # noqa: E402

ITEM = "11111111-2222-3333-4444-555555555555"
SILVER = {"kind": "silver_notebook", "name": "demo_lh_silver"}
GOLD = {"kind": "gold_views", "name": "demo_lh_gold"}


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    operations.use_store(registration_store.MemoryStore())
    create_guard.reset()
    monkeypatch.setattr(workload_api, "CAPACITY_WAITS", (0, 0, 0))
    monkeypatch.setattr(workload_api, "PENDING_POLL", 0)
    yield
    operations.use_store(None)
    create_guard.reset()


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv(create_guard.SWITCH, "1")


@pytest.fixture
def gate(monkeypatch):
    """Every Create step waits for gate.set() before it builds anything (so before anything is sent to Fabric)."""
    g = threading.Event()
    real = workload_api.run_build_many

    def held(req):
        g.wait(20)
        return real(req)
    monkeypatch.setattr(workload_api, "run_build_many", held)
    yield g
    g.set()


def _call(client, priv, body, prefer=True):
    head = {"Authorization": f"Bearer {tok(priv)}", "Origin": "https://app.fabric.microsoft.com"}
    if prefer:
        head["Prefer"] = "respond-async"
    return client.post(workload_api.PREFIX + "/build", json=body, headers=head)


def _step(rv, output=SILVER, outputs=None, **extra):
    body = {**SRC, "review": rv, "outputs": outputs or [output], "only": [output["kind"]], "dry_run": False,
            "skip_built": True, "item_id": ITEM, **extra}
    return body


def _done(client, priv, op_id, seconds=30):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        s = client.post(workload_api.PREFIX + "/operation", json={"operation_id": op_id},
                        headers={"Authorization": f"Bearer {tok(priv)}", "Origin": "https://app.fabric.microsoft.com"}).json()
        if s["status"] in ("done", "lost"):
            return s
        time.sleep(0.02)
    raise AssertionError("not done")


def _notebook_posts(fake):
    return [c for c in fake.calls if c[0] == "POST" and c[1].endswith("/notebooks")]


def _owner():
    from test_workload_api import TID                     # the claims test_workload_api.tok signs
    return operations.owner_of({"tid": TID, "oid": "user-1"})


# ------------------------------------------------------------------ switch off -----------------------------------

def test_switch_off_a_second_create_starts_as_before_and_the_guard_is_never_asked(make, gate, monkeypatch):
    monkeypatch.delenv(create_guard.SWITCH, raising=False)
    monkeypatch.setattr(create_guard, "admit", lambda *a, **k: (_ for _ in ()).throw(AssertionError("asked")))
    client, fake, priv = make()
    rv = _review(client, priv)
    a = _call(client, priv, _step(rv, create_id="c1"))
    b = _call(client, priv, _step(rv, create_id="c2", continue_create=True))
    assert a.status_code == 202 and b.status_code == 202
    assert set(b.json()) == set(a.json()) and "continued" not in b.json()
    assert operations.of_item(ITEM, _owner())["create"] == "c2"           # the new Create replaced the list, as before
    gate.set()
    _done(client, priv, a.json()["operation_id"])
    _done(client, priv, b.json()["operation_id"])


def test_switch_off_build_request_ignores_continue_create(monkeypatch):
    monkeypatch.delenv(create_guard.SWITCH, raising=False)
    body = _step({"format": "krusgraph-review", "version": 1, "items": []}, create_id="c1", continue_create="yes")
    assert "continue_create" not in workload_api.build_request(body)
    monkeypatch.setenv(create_guard.SWITCH, "1")
    with pytest.raises(workload_api.BadRequest):
        workload_api.build_request(body)
    assert workload_api.build_request({**body, "continue_create": True})["continue_create"] is True


# ------------------------------------------------------------------ switch on --------------------------------------

def test_a_create_while_a_step_of_an_earlier_one_runs_is_refused_and_nothing_is_sent(make, gate, on):
    client, fake, priv = make()
    rv = _review(client, priv)
    first = _call(client, priv, _step(rv, create_id="c1"))
    assert first.status_code == 202, first.text
    for body in (_step(rv, create_id="c2"), _step(rv), _step(rv, create_id="c1")):   # another tab, an old editor, the same step
        r = _call(client, priv, body)
        assert r.status_code == 409, r.text
        out = r.json()
        assert out["kind"] == "earlier_create_running"
        assert "Silver notebook" in out["error"] and "started 20" in out["error"] and "Nothing was sent to Fabric" in out["error"]
        assert "continue_create" in out["hint"]
        assert out["earlier"]["create_id"] == "c1"
        assert out["earlier"]["steps"][0]["operation_id"] == first.json()["operation_id"]
    sync = _call(client, priv, _step(rv, create_id="c3"), prefer=False)                  # a synchronous caller, too
    assert sync.status_code == 409 and sync.json()["kind"] == "earlier_create_running"
    listed = operations.of_item(ITEM, _owner())
    assert listed["create"] == "c1" and len(listed["operations"]) == 1                  # the list was not replaced
    gate.set()
    assert _done(client, priv, first.json()["operation_id"])["http"] == 200
    assert len(_notebook_posts(fake)) == 1                                               # one notebook, sent once


def test_once_the_earlier_step_has_ended_a_new_create_goes_on(make, gate, on):
    client, fake, priv = make()
    rv = _review(client, priv)
    first = _call(client, priv, _step(rv, create_id="c1")).json()
    gate.set()
    _done(client, priv, first["operation_id"])
    again = _call(client, priv, _step(rv, create_id="c2"))
    assert again.status_code == 202 and "continued" not in again.json()
    _done(client, priv, again.json()["operation_id"])
    assert operations.of_item(ITEM, _owner())["create"] == "c2"


def test_a_step_started_past_the_window_no_longer_holds_the_item(make, gate, on):
    client, fake, priv = make()
    rv = _review(client, priv)
    first = _call(client, priv, _step(rv, create_id="c1")).json()
    later = time.time() + create_guard.WINDOW + 60
    req = workload_api.build_request(_step(rv, create_id="c2"))
    got = create_guard.admit(_owner(), req, now=later)
    assert got.answer is None                                                             # goes on
    got.release()
    soon = create_guard.admit(_owner(), dict(req), now=time.time() + create_guard.WINDOW - 60)
    assert soon.answer["kind"] == "earlier_create_running"
    gate.set()
    _done(client, priv, first["operation_id"])


def test_pol2_continue_the_earlier_create_id_goes_on_with_its_other_steps(make, gate, on):
    client, fake, priv = make()
    rv = _review(client, priv)
    first = _call(client, priv, _step(rv, create_id="c1", outputs=[SILVER, GOLD])).json()
    nxt = _call(client, priv, _step(rv, output=GOLD, outputs=[SILVER, GOLD], create_id="c1"))   # what the editor's Continue sends
    assert nxt.status_code == 202 and "continued" not in nxt.json(), nxt.text
    listed = operations.of_item(ITEM, _owner())
    assert listed["create"] == "c1" and {o["output"] for o in listed["operations"]} == {"silver_notebook", "gold_views"}
    gate.set()
    _done(client, priv, first["operation_id"])
    _done(client, priv, nxt.json()["operation_id"])


def test_continue_create_takes_the_earlier_create_and_never_sends_a_running_step_again(make, gate, on):
    client, fake, priv = make()
    rv = _review(client, priv)
    first = _call(client, priv, _step(rv, create_id="c1", outputs=[SILVER, GOLD])).json()
    same = _call(client, priv, _step(rv, outputs=[SILVER, GOLD], create_id="c9", continue_create=True))
    assert same.status_code == 202, same.text
    got = same.json()
    assert got["continued"] is True and got["operation_id"] == first["operation_id"] and got["create"] == "c1"
    assert "nothing was sent again" in got["words"]
    other = _call(client, priv, _step(rv, output=GOLD, outputs=[SILVER, GOLD], continue_create=True))
    assert other.status_code == 202 and "continued" not in other.json()
    assert other.json()["create"] == "c1"                                                # a step of the earlier Create
    assert operations.of_item(ITEM, _owner())["create"] == "c1"
    gate.set()
    _done(client, priv, first["operation_id"])
    _done(client, priv, other.json()["operation_id"])
    assert len(_notebook_posts(fake)) == 2                                               # silver once, gold once


def test_a_dry_run_a_refresh_and_a_request_without_item_are_left_alone(on):
    rv = {"format": "krusgraph-review", "version": 1, "items": []}
    assert not create_guard.applies("build", workload_api.build_request({**_step(rv), "dry_run": True}))
    assert not create_guard.applies("build", workload_api.build_request(
        {**_step(rv, output={"kind": "semantic_model", "name": "m"}), "refresh_only": True}))
    no_item = _step(rv)
    no_item.pop("item_id")
    assert not create_guard.applies("build", workload_api.build_request(no_item))
    assert not create_guard.applies("review", {"dry_run": False, "item_id": ITEM})
    assert create_guard.applies("build", workload_api.build_request(_step(rv, create_id="c1")))


# ------------------------------------------------------------------ at nearly the same moment ----------------------

def test_two_creates_at_the_same_moment_only_one_goes_on(on):
    rv = {"format": "krusgraph-review", "version": 1, "items": []}
    start = threading.Barrier(2)
    got = {}

    def one(name):
        req = workload_api.build_request(_step(rv, create_id=name))
        start.wait()
        got[name] = create_guard.admit("owner", req)
    ts = [threading.Thread(target=one, args=(n,)) for n in ("tab-a", "tab-b")]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    answers = [g.answer for g in got.values()]
    assert sorted(a is None for a in answers) == [False, True]
    refused = next(a for a in answers if a)
    assert refused["kind"] == "earlier_create_running"
    for g in got.values():
        g.release()
    assert create_guard._claims == {}


def test_two_synchronous_creates_the_second_is_refused_while_the_first_runs(make, gate, on):
    client, fake, priv = make()
    rv = _review(client, priv)
    first = {}
    t = threading.Thread(target=lambda: first.setdefault("r", _call(client, priv, _step(rv, create_id="c1"), prefer=False)))
    t.start()
    until = time.monotonic() + 10
    while not create_guard._claims and time.monotonic() < until:
        time.sleep(0.01)
    second = _call(client, priv, _step(rv, create_id="c2"), prefer=False)
    assert second.status_code == 409 and second.json()["kind"] == "earlier_create_running"
    gate.set()
    t.join(30)
    assert first["r"].status_code == 200
    assert create_guard._claims == {}                                                    # released after the answer
    assert len(_notebook_posts(fake)) == 1
