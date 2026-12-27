"""Round APSAMPLE1: "Try the sample" in /app, the server side. The start tool's synthetic shop (sample=true) is reachable
from /app's step endpoint, for the signed-in, allow-listed people /app already serves, and from nothing else.

guided_app._args, the lock on what a button may send back, is loosened by exactly one thing: `sample` set to the boolean
true, with a step of SAMPLE_STEPS, and nothing else. A sample button that also names a workspace, a source or a schema
is not passed on, and the step endpoint refuses such a request, so the sample can never be mixed with your own data. The
sample runs with guided_app.NoFabric: every token it could ask for raises, so nothing on its path can reach Fabric. The
build endpoint refuses a request that says sample: the shop's dry run is the start tool's own answer on seed.py's rows,
and there is no Create for it. A reload offers to continue on the shop, and leaving it for your own Fabric forgets that.

Through the test client (tests/ap1_support.py: AP1's hosted app with the synthetic SAP demo behind the doubles)."""
from __future__ import annotations

import json

import pytest

pytest.importorskip("jwt")
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

import ap1_support as s  # noqa: E402
from fabric_backend import guided_app, server  # noqa: E402
from fabric_backend.guided_app import SAMPLE_LINE, _args  # noqa: E402

NAMES = {"workspace": "demo", "source": "demo_lh", "schema": "dbo"}


# ------------------------------------------------------------------ the lock itself ----------------------------------

@pytest.mark.parametrize("step", ["", "check", "decide", "dry_run"])
def test_the_lock_passes_sample_true_with_a_sample_step(step):
    want = {"sample": True, **({"step": step} if step else {})}
    assert _args({"sample": True, "step": step}) == want


@pytest.mark.parametrize("value", ["true", 1, "1", False, None, [], {"on": True}])
def test_the_lock_takes_only_the_boolean_true(value):
    assert _args({"sample": value, "step": "check"}) is None


@pytest.mark.parametrize("name", ["workspace", "source", "schema"])
def test_a_sample_button_that_names_your_data_is_not_passed_on(name):
    assert _args({"sample": True, "step": "check", name: "demo"}) is None
    assert _args({**NAMES, "sample": True, "step": "dry_run"}) is None


@pytest.mark.parametrize("step", ["create", "done", "workspace", "source", "schema", "data", "latest", "anything"])
def test_the_sample_has_no_other_steps_here(step):
    assert _args({"sample": True, "step": step}) is None


def test_everything_else_a_sample_button_carries_is_left_out():
    got = _args({"sample": True, "step": "decide", "plan": {"decisions": [{"item": "x"}]}, "confirm": True,
                 "create": ["create_backend"], "dry_run": False, "target": {"workspace": "w"}})
    assert got == {"sample": True, "step": "decide"}


def test_your_own_datas_buttons_are_as_before():
    assert _args({**NAMES, "step": "check", "plan": {"keys": []}, "confirm": True, "create": ["x"]}) == {**NAMES, "step": "check"}
    assert _args({**NAMES, "step": "create"}) is None
    assert _args({"step": "dry_run", **NAMES}) == {**NAMES, "step": "dry_run"}
    assert _args({"workspace": "demo"}) == {"workspace": "demo"}
    assert _args({"confirm": True}) == {}


def test_no_token_is_given_out_for_the_sample():
    t = guided_app.NoFabric("tenant", "who")
    for get in (t.fabric, t.sql, t.onelake, t.powerbi):
        with pytest.raises(RuntimeError, match="reads no Fabric"):
            get()
    assert (t.tenant, t.who) == ("tenant", "who")


def test_the_start_tools_sample_path_needs_no_token():
    """The start tool's own sample path, with NoFabric as the tokens: every step answers, so none asks for a token."""
    tokens = guided_app.NoFabric("tenant", "who")
    for args in ({"sample": True, "step": "check"}, {"sample": True, "step": "decide"},
                 {"sample": True, "step": "dry_run", "confirm": True}):
        out = guided_app.run_start(tokens, args)
        assert not out.get("error"), out
        assert out["sample"] is True and "nothing is created" in out["note"]


# ------------------------------------------------------------------ the step endpoint ---------------------------------

@pytest.fixture()
def app(monkeypatch):
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    hosted, auth, fake = s.entra_app(monkeypatch, (priv, priv.public_key()))
    seen = s.data(monkeypatch)
    guided_app.LAST.clear()
    guided_app.SAMPLE.clear()
    c = TestClient(hosted, base_url=s.ORIGIN, follow_redirects=False)
    s.sign_in(c, fake, s.tok(priv))
    return {"c": c, "seen": seen, "obo": auth._obo}


def _quiet(app) -> dict:
    """How many times Fabric, the SQL endpoint and the on-behalf-of exchange were reached so far."""
    return {"fabric": len(app["seen"]["fabric"]), "sql": len(app["seen"]["sql"]), "obo": len(app["obo"].calls)}


def test_the_first_step_offers_the_sample_next_to_the_workspaces(app):
    v = s.step(app["c"], {}).json()
    assert v["stage"] == "workspace"
    assert v["sample"] == {"label": "Try the sample", "hint": guided_app.SAMPLE_CHOICE["hint"], "arguments": {"sample": True},
                           "apart": guided_app.SAMPLE_APART}               # APPGAP3 (d6): its own group, not a workspace
    assert "mode" not in v
    names = s.step(app["c"], {**NAMES, "step": "check"}).json()
    assert names["stage"] == "check" and "sample" not in names and "mode" not in names


def test_the_sample_walk_reads_nothing_from_fabric(app):
    before = _quiet(app)
    check = s.step(app["c"], {"sample": True}).json()
    assert check["stage"] == "check" and check["mode"] == "sample"
    assert check["say"] == "7 tables, 6 links, 1 needs you."
    assert check["closing"] == SAMPLE_LINE and check["sample_line"] == SAMPLE_LINE
    assert check["buttons"] == [{"label": "Next: Decide", "arguments": {"sample": True, "step": "decide"}, "primary": True}]
    decide = s.step(app["c"], check["buttons"][0]["arguments"]).json()
    assert decide["stage"] == "decide" and decide["mode"] == "sample" and decide["open"] == 1
    card = decide["decisions"][0]
    assert card["item"] == "rel:orders.ship_to_id>addresses" and card["state"] == "open"
    tapped = s.step(app["c"], {"sample": True, "step": "decide", "decide": {"item": card["item"], "review": "accepted"}}).json()
    assert tapped["stage"] == "decide" and tapped["open"] == 0
    assert tapped["decisions"][0]["state"] == "accepted"
    nxt = next(b for b in tapped["buttons"] if b["arguments"].get("step") == "dry_run")
    assert nxt["arguments"] == {"sample": True, "step": "dry_run"}
    dry = s.step(app["c"], nxt["arguments"]).json()
    assert dry["stage"] == "dry_run" and dry["mode"] == "sample"
    assert dry["say"] == "Dry run done on the shop. Nothing was created."
    assert [x["name"] for x in dry["dry_runs"]] == ["shop_pipeline", "shop_model", "shop_agent"]
    assert dry["dry_runs"][1]["line"] == "7 tables, 7 relationships."                # the accepted link is in it
    assert any("orders.ship_to_id" in x for x in dry["decided"])
    assert not any(b["arguments"].get("step") in ("create", "dry_run") for b in dry.get("buttons") or [])
    assert _quiet(app) == before                                                       # no Fabric, SQL or token


def test_the_decisions_are_the_sessions_own_and_a_new_sample_starts_afresh(app):
    s.step(app["c"], {"sample": True, "step": "decide", "decide": {"item": "rel:orders.ship_to_id>addresses", "review": "rejected"}})
    dry = s.step(app["c"], {"sample": True, "step": "dry_run"}).json()
    assert dry["dry_runs"][1]["line"] == "7 tables, 6 relationships."
    again = s.step(app["c"], {"sample": True}).json()                                  # Try the sample, once more
    assert again["stage"] == "check"
    assert s.step(app["c"], {"sample": True, "step": "decide"}).json()["open"] == 1


@pytest.mark.parametrize("body", [
    {"sample": True, **NAMES},
    {"sample": True, "workspace": "demo", "step": "check"},
    {"sample": True, "schema": "dbo", "step": "dry_run"},
    {"sample": True, "text": "demo"},
    {"sample": True, "step": "dry_run", "target": {"workspace": "w-demo"}},
    {"sample": True, "step": "dry_run", "update": ["semantic_model"]},
])
def test_the_sample_cannot_be_combined_with_your_own_data(app, body):
    before = _quiet(app)
    r = s.step(app["c"], body)
    assert r.status_code == 400 and r.json()["kind"] == "bad_request"
    assert _quiet(app) == before


@pytest.mark.parametrize("value", ["true", 1, False, None, "yes"])
def test_the_step_endpoint_takes_only_sample_true(app, value):
    r = s.step(app["c"], {"sample": value, "step": "check"})
    assert r.status_code == 400 and r.json()["error"] == "sample takes true, nothing else."


@pytest.mark.parametrize("step", ["create", "done", "workspace", "latest", "build_path"])
def test_the_sample_has_no_create_and_no_other_step(app, step):
    r = s.step(app["c"], {"sample": True, "step": step})
    assert r.status_code == 400 and r.json()["kind"] == "wrong_step"
    assert SAMPLE_LINE in r.json()["error"]


def test_a_decision_on_the_sample_takes_only_the_shops_own_buttons(app):
    bad = s.step(app["c"], {"sample": True, "step": "decide", "decide": {"item": "rel:x", "review": "maybe"}})
    assert bad.status_code == 400
    wrong_step = s.step(app["c"], {"sample": True, "step": "check", "decide": {"item": "rel:x", "review": "accepted"}})
    assert wrong_step.status_code == 400
    unknown = s.step(app["c"], {"sample": True, "step": "decide", "decide": {"item": "rel:x", "review": "accepted"}}).json()
    assert unknown["match"]["say"].startswith("That choice is not offered here now")


def _build(c, body):
    h = {"Origin": s.ORIGIN, "Content-Type": "application/json"}
    return c.post(guided_app.BUILD, content=json.dumps(body), headers=h)


@pytest.mark.parametrize("body", [
    {"action": "dry_run", "sample": True},
    {"action": "dry_run", "sample": True, **NAMES},
    {"action": "confirm", "sample": True, "token": "t" * 20, "names": ["shop_model"]},
    {"action": "create", "sample": True, "run": "r", "kind": "semantic_model"},
    {"action": "dry_run", "sample": False, **NAMES},
])
def test_the_build_endpoint_builds_nothing_from_the_sample(app, body):
    before = _quiet(app)
    r = _build(app["c"], body)
    assert r.status_code == 400 and r.json()["kind"] == "sample"
    assert r.json()["error"].startswith(SAMPLE_LINE)
    assert _quiet(app) == before


def test_a_reload_continues_on_the_sample_and_leaving_it_forgets_it(app):
    s.step(app["c"], {"sample": True})
    s.step(app["c"], {"sample": True, "step": "decide"})
    first = s.step(app["c"], {}).json()
    assert first["resume"] == {"label": "Continue with the sample shop", "arguments": {"sample": True, "step": "decide"},
                               "primary": True, "hint": first["resume"]["hint"]}
    assert "not your Fabric" in first["resume"]["hint"]
    back = s.step(app["c"], first["resume"]["arguments"]).json()
    assert back["stage"] == "decide" and back["mode"] == "sample"
    mine = s.step(app["c"], {"step": "workspace"}).json()                              # Use my own Fabric
    assert mine["stage"] == "workspace" and "mode" not in mine
    assert "resume" not in s.step(app["c"], {}).json()


def test_your_own_place_still_wins_after_a_sample_left_for_it(app):
    s.step(app["c"], {"sample": True})
    s.step(app["c"], {"step": "workspace"})
    s.step(app["c"], {**NAMES, "step": "check"})
    assert s.step(app["c"], {}).json()["resume"]["arguments"] == {**NAMES, "step": "check"}


def test_the_sample_leaves_your_own_paths_state_alone(app, monkeypatch):
    recorded = []
    monkeypatch.setattr(server._flow_state, "record", lambda *a, **k: recorded.append(a) or {"seq": 0, "decisions": None,
                                                                                               "confirmed": None})
    s.step(app["c"], {"sample": True, "step": "decide", "decide": {"item": "rel:orders.ship_to_id>addresses", "review": "accepted"}})
    s.step(app["c"], {"sample": True, "step": "dry_run"})
    assert recorded == []
