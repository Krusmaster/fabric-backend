"""Round SEC3 (22 December 2026): follow-ups of the SEC2 security review.

R7: the remaining places that kept a driver's or a service's raw message (sap_flow, sap_terms, server's saved-plan read
and model-definition read, dax_refs, entitlements) now go through propose.error_text: no value, host, address or login.
R8: names written into the generated TypeScript (rayfin.py, rayfin_app.py) are escaped for a string literal, a comment
and JSX text; an ordinary name gives the same bytes as before.
D1: /app's billing gate runs after a write action's own checks, so a confirm that fails them starts no trial.
D5: a tenant on the emergency block list (KRUSGRAPH_BLOCKED_TENANTS) loses its /app session at its next request.

Invented names only (Alpha AB, contoso.example); nothing reaches the network.
"""
from __future__ import annotations

import json
import re

import pytest

from fabric_backend import Schema, plan
from fabric_backend.infer import plan as infer_plan

# A driver message with a value, a login, a host, an address and a secret after "=": none of these may survive.
SECRET = ("[Microsoft][ODBC Driver 18 for SQL Server][SQL Server]Conversion failed when converting the nvarchar value "
          "'Alpha AB 4411' to data type int; user alpha.k@contoso.example on sqlprod7.contoso.example "
          "(https://sqlprod7.contoso.example/x?sig=abc4411) password=hunter4411 (245) (SQLExecDirectW)")
LEAKS = ("Alpha AB", "4411", "contoso", "hunter", "alpha.k")


def _clean(text: str) -> None:
    for leak in LEAKS:
        assert leak not in text, (leak, text)


class _Boom(Exception):
    pass


def _failing(like):
    def rows(sql):
        raise _Boom(SECRET)
    rows.dialect = getattr(like, "dialect", None)
    return rows


# ------------------------------------------------------------------ R7: raw driver text -----------------------------

def test_sap_flow_keeps_no_value_host_or_login_of_a_failed_count():
    from fabric_backend import sap_demo36, sap_flow
    s, ex = sap_demo36.rules_sqlite()
    r = sap_flow.check(infer_plan(s), _failing(ex))
    whys = [n["why"] for n in r["not_counted"] if n["why"].startswith("the count failed")]
    assert whys and all(w.startswith("the count failed (_Boom: Conversion failed when converting") for w in whys)
    _clean(json.dumps(r["not_counted"]))


def test_sap_terms_keeps_no_value_host_or_login_of_a_failed_count():
    from fabric_backend import sap_demo36, sap_terms
    s, ex = sap_demo36.rules_sqlite()
    p = infer_plan(s, declared=ex)
    r = sap_terms.check(p, s, _failing(ex))
    whys = [n["why"] for n in r["not_counted"] if n["why"].startswith("the count failed")]
    assert whys and all(w.startswith("the count failed (_Boom: ") for w in whys)
    _clean(json.dumps(r["not_counted"]))


def test_the_saved_plan_read_error_keeps_no_value_host_or_login(monkeypatch):
    from fabric_backend import server

    def boom(ctx):
        raise _Boom(SECRET)
    monkeypatch.setattr(server, "_headers", boom)
    got = server._start_saved("ws", "lh", "dbo", "check", {}, False, None)
    assert got["origin"] == "plans_table"
    assert got["error"].startswith("the drift monitor's saved plan (krusgraph.plans) could not be read (Conversion failed")
    _clean(got["error"])


def test_a_failed_model_definition_keeps_no_value_host_or_login(monkeypatch):
    from fabric_backend import server

    def boom(*a, **k):
        raise RuntimeError(SECRET)
    monkeypatch.setattr(server, "MODEL_DEFINITION_PAUSES", ())
    monkeypatch.setattr(server, "_item_definition_parts", boom)
    with pytest.raises(server._ModelNotReadable) as got:
        server._fresh_model_definition("ws", "model", {})
    assert got.value.reason.startswith("Conversion failed")
    _clean(got.value.reason)


def test_dax_refs_keeps_no_value_host_or_login_of_an_unreadable_model():
    from fabric_backend import dax_refs

    def boom(model_id):
        raise _Boom(SECRET)
    edges = [{"kind": "semantic_model", "object": "Sales", "id": "m1", "table": "orders"}]
    got = dax_refs.for_drift(edges, {"removed_columns": [{"table": "dbo.orders", "column": "x"}]}, boom)
    why = got["models"][0]["could_not_read_the_model"]
    assert why.startswith("_Boom: Conversion failed")
    _clean(why)


def test_entitlements_keep_no_value_host_or_login_of_an_unreadable_store(monkeypatch):
    from fabric_backend import entitlements, marketplace

    class Broken:
        def features(self, tid):
            raise _Boom(SECRET)
    tool = sorted(entitlements.FEATURES["create"])[0]
    monkeypatch.setattr(entitlements, "source", lambda: Broken())
    monkeypatch.setattr(entitlements, "_marketplace", lambda: False)
    got = entitlements.check(tool, False, "0c0c0c0c-1111-2222-3333-000000000001")
    assert got["kind"] == "upgrade" and "(the entitlement could not be read: Conversion failed" in got["error"]
    _clean(json.dumps(got))
    monkeypatch.setattr(entitlements, "_marketplace", lambda: True)
    monkeypatch.setattr(marketplace, "features", Broken().features)
    got = entitlements.check(tool, False, "0c0c0c0c-1111-2222-3333-000000000001")
    assert got["kind"] == "upgrade" and "(the subscription could not be read: Conversion failed" in got["error"]
    _clean(json.dumps(got))


# ------------------------------------------------------------------ R8: generated TypeScript --------------------------

def _plan_with(column: str, table: str = "orders", schema: str = "dbo"):
    rows = [(schema, table, "order_id", "int", 1), (schema, table, "note", "nvarchar", 2),
            (schema, table, "order_date", "date", 3), (schema, table, "amount", "decimal", 4)]
    s = Schema.from_information_schema(rows, schema=schema)
    next(c for c in s[table].columns if c.name == "note").name = column     # set by hand: a reader leaves out a name with
    return plan(s, {table: ["order_id"]})                                   # a line break (HARDEN1), a writer still escapes it


EVIL = "x' + alert(1) + '\n// */ {<b>}"


def _strings(ts: str) -> list[str]:
    """The string literals of a TypeScript text, read as JavaScript reads them (single quotes or JSON)."""
    out = []
    for m in re.finditer(r"'([^'\\\n]*)'|\"((?:[^\"\\\n]|\\.)*)\"", ts):
        out.append(m.group(1) if m.group(1) is not None else json.loads('"' + m.group(2) + '"'))
    return out


def test_a_name_with_a_quote_mark_stays_inside_its_literal():
    from fabric_backend.rayfin import rayfin_files
    files = rayfin_files(_plan_with(EVIL, table="ord'ers", schema="dbo"), "shop")
    entity = next(t for p, t in files.items() if p.endswith(".ts") and "extends Source" in t)
    assert "alert(1) + '" not in entity.replace(json.dumps(EVIL), "")            # only inside the JSON literal
    assert json.dumps(EVIL) in entity and EVIL in _strings(entity)               # the column as TypeScript reads it
    assert "schema: 'dbo', table: \"ord'ers\"" in entity
    for path, text in files.items():
        if not path.endswith((".ts", ".tsx")):
            continue
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("//"):
                assert "\n" not in stripped and "*/" not in stripped.replace("* /", "")
        assert "\n// */" not in text and "alert(1) + '\n" not in text, path


def test_helpers_escape_only_what_needs_it():
    from fabric_backend.rayfin import jsx_text, ts_comment, ts_str
    for plain in ("orders", "OrderID", "order items", "kund-nr", "Å Ä Ö", "a.b"):
        assert ts_str(plain) == f"'{plain}'" and ts_comment(plain) == plain and jsx_text(plain) == plain
    assert ts_str("o'rders") == '"o\'rders"' and ts_str("a\\b") == '"a\\\\b"' and ts_str("a\nb") == '"a\\nb"'
    assert ts_str("a\u2028b") == '"a\\u2028b"'
    assert ts_comment("a\nb*/c") == "a b* /c" and jsx_text("a{b}<c>") == '{"a{b}<c>"}'


def test_the_app_package_escapes_a_name_too():
    from fabric_backend import rayfin_app
    p = _plan_with(EVIL)
    o = rayfin_app.options(p)
    every = {"kpis": [k["id"] for k in o["kpis"]], "tables": [t["id"] for t in o["tables"]],
             "charts": [c["id"] for c in o["charts"]]}
    pk = rayfin_app.package(p, rayfin_app.resolve(o, every), connector="o'shop")
    for path, text in pk["files"].items():
        if path.endswith((".ts", ".tsx")):
            code = [x for x in text.splitlines() if not x.strip().startswith(("//", "/**", "*"))]
            assert not any("'o'shop'" in x for x in code), path
            assert "alert(1) + '\n" not in text, path
    assert "client.connectors[\"o'shop\"]" in pk["files"]["src/App.tsx"]
    page = pk["files"]["src/pages/OrdersListPage.tsx"]
    assert '<SearchBox label={"Search ' in page                         # a JSX attribute string has no escapes


def _naive(monkeypatch):
    """The literal and comment helpers as they were before SEC3 (no escaping at all)."""
    from fabric_backend import rayfin, rayfin_app
    for mod in (rayfin, rayfin_app):
        monkeypatch.setattr(mod, "ts_str", lambda s: f"'{s}'", raising=False)
        monkeypatch.setattr(mod, "ts_comment", lambda s: str(s), raising=False)
    monkeypatch.setattr(rayfin, "jsx_text", lambda s: str(s))
    monkeypatch.setattr(rayfin_app, "_attr", rayfin_app._ts)


def _shop():
    import csv
    from pathlib import Path
    ex = Path(__file__).resolve().parent.parent / "examples"
    with open(ex / "columns.csv", newline="", encoding="utf-8") as f:
        cols = list(csv.DictReader(f))
    with open(ex / "keys.csv", newline="", encoding="utf-8") as f:
        keys: dict[str, list[str]] = {}
        for r in csv.DictReader(f):
            keys.setdefault(r["table_name"], []).append(r["column_name"])
    return plan(Schema.from_information_schema(cols), keys)


@pytest.mark.parametrize("fixture", ["shop", "northwind", "adventureworks"])
def test_ordinary_names_give_the_same_bytes_as_before(monkeypatch, fixture):
    """Golden comparison: every generated file of the connector and of the app package, with the escaping helpers
    and with the pre-SEC3 naive quoting, byte for byte."""
    from pathlib import Path
    from fabric_backend import rayfin_app
    from fabric_backend.rayfin import rayfin_files
    if fixture == "shop":
        p = _shop()
    else:
        fx = json.loads((Path(__file__).resolve().parent / "fixtures" / "schemas" / f"{fixture}.json").read_text("utf-8"))
        rows = [("dbo", t["name"], c, ty, i) for t in fx["tables"] for i, (c, ty) in enumerate(t["columns"], 1)]
        p = plan(Schema.from_information_schema(rows, schema="dbo"))

    def everything():
        o = rayfin_app.options(p)
        every = {"kpis": [k["id"] for k in o["kpis"]], "tables": [t["id"] for t in o["tables"]],
                 "charts": [c["id"] for c in o["charts"]]}
        return {"files": rayfin_files(p, "shop"), "named": rayfin_files(p, "north-wind"),
                "app": rayfin_app.package(p, rayfin_app.resolve(o, None))["files"],
                "every": rayfin_app.package(p, rayfin_app.resolve(o, every))["files"]}
    now = everything()
    with monkeypatch.context() as m:
        _naive(m)
        before = everything()
    assert now == before


# ------------------------------------------------------------------ D1 and D5: /app ---------------------------------

pytest.importorskip("jwt")
import test_apmkt1_app_for_subscribers as A  # noqa: E402
from test_apmkt1_app_for_subscribers import _close_clients, calls, keys, world  # noqa: E402,F401,F811


@pytest.fixture
def app_world(world):
    return A, world


BAD_BUILD = [("confirm", {"token": "garbage", "names": ["x"]}), ("create", {"run": "garbage", "kind": "views"})]
BAD_CARE = [("confirm", {"token": "garbage", "names": ["x"]}), ("undo_confirm", {"token": "garbage", "names": ["x"]}),
            ("reject", {"product": "garbage", "proposal": "a", "reason": "no"})]


def test_a_confirm_that_fails_its_own_checks_starts_no_trial(app_world, monkeypatch, keys):
    A, w = app_world
    c, _ = A.signed_in(monkeypatch, keys, A.NEW, tenants=None)
    for act, body in BAD_BUILD:
        r = A.build(c, act, **body)
        assert r.status_code == 200 and r.json()["kind"] == "stale", (act, r.json())
    for act, body in BAD_CARE:
        r = A.care(c, act, **body)
        assert r.status_code == 200 and r.json()["kind"] in ("stale", "not_found"), (act, r.json())
    assert A.no_trial(w, A.NEW) and w.events == []                    # nothing was confirmed, so nothing started


def test_a_shortcuts_create_that_fails_its_checks_starts_no_trial(app_world, monkeypatch, keys):
    A, w = app_world
    from fabric_backend import workload_api as W
    monkeypatch.setattr(W, "run_shortcuts_plan", lambda req: {"confirm": "sc-right", "create": {"ready": True, "why": []}})
    monkeypatch.setattr(W, "token_scopes", lambda: None)
    from fabric_backend import guided_lakehouses as L
    monkeypatch.setattr(L, "_read", lambda ws, lakes, chosen: ({}, [], []))
    monkeypatch.setattr(L, "_request", lambda ws, sources: {})
    c, _ = A.signed_in(monkeypatch, keys, A.NEW, tenants=None)
    r = A.build(c, "shortcuts_create", workspace="w", lakehouses=["a", "b"], confirm="sc-wrong")
    assert r.status_code == 200 and r.json().get("kind") != "upgrade"
    assert A.no_trial(w, A.NEW)


def test_a_valid_confirm_still_starts_the_trial_once_its_checks_pass(app_world, monkeypatch, keys):
    A, w = app_world
    from fabric_backend import guided_build as B
    seen = []

    def confirm(tokens, sid, token, names, reason="", actor=None, gate=None):
        assert token == "good"                                         # the action's own checks pass, then the gate
        gate()
        seen.append("confirmed")
        return {"run": "r1", "items": []}
    monkeypatch.setattr(B, "confirm", confirm)
    c, _ = A.signed_in(monkeypatch, keys, A.NEW, tenants=None)
    r = A.build(c, "confirm", token="good", names=["x"])
    assert r.status_code == 200 and seen == ["confirmed"]
    assert w.store.get(A.billing.PARTITION, A.NEW)[0]["first_product"] == "app"
    assert [e["event"] for e in w.events] == ["trial_started"]


def test_the_real_confirm_calls_the_gate_after_its_checks_and_keeps_the_token_on_a_refusal(monkeypatch):
    """guided_build.confirm with a fresh dry run: the gate runs after the token, the names and the dry run again;
    a refusal leaves the dry run's token usable."""
    import time
    from fabric_backend import guided_app, guided_build as B, workload_api as W
    sid = "sec3-session"
    st = B._state(sid)
    st["dry"] = {"token": "tok", "at": time.time(), "items": [{"name": "Sales", "kind": "views", "output": "views"}],
                 "c": {"workspace": "w", "source": "s", "schema": "dbo"}, "target": None, "update": []}
    monkeypatch.setattr(B, "flow", lambda tokens, c: {})
    monkeypatch.setattr(B, "review", lambda c, kept, prev: {})
    monkeypatch.setattr(W, "run_build_many", lambda req: {"outputs": []})
    monkeypatch.setattr(B, "_request", lambda *a, **k: {})
    monkeypatch.setattr(B, "token_of", lambda *a: "tok")
    order = []

    def refuse():
        order.append("gate")
        raise guided_app.WriteRefused({"error": "no", "kind": "upgrade"})
    assert B.confirm(None, sid, "tok", ["Other"], gate=refuse)["kind"] == "bad_request" and order == []
    with pytest.raises(guided_app.WriteRefused):
        B.confirm(None, sid, "tok", ["Sales"], gate=refuse)
    assert order == ["gate"] and st["dry"]["token"] == "tok" and "run" not in st     # nothing recorded, token kept
    got = B.confirm(None, sid, "tok", ["Sales"], gate=lambda: order.append("ok"))
    assert got["run"] and order == ["gate", "ok"] and "dry" not in st


def test_a_refusal_is_still_402_kind_upgrade(app_world, monkeypatch, keys, calls):
    A, w = app_world
    A.trial_over(w, A.ENDED)
    c, _ = A.signed_in(monkeypatch, keys, A.ENDED, tenants=None)
    for x in A.writes_refused(c):
        assert x["status"] == 402 and x["kind"] == "upgrade" and x["upgrade_url"] == A.OFFER
    assert calls == []


def test_a_blocked_tenant_loses_its_app_session_at_once(app_world, monkeypatch, keys, capsys, calls):
    A, w = app_world
    from fabric_backend import tenant_access
    c, r = A.signed_in(monkeypatch, keys, A.NEW, tenants=None)
    assert r.status_code == 302 and A.admitted(c)
    from starlette.testclient import TestClient
    other = TestClient(c.app, base_url=A.s.ORIGIN, follow_redirects=False)       # another browser (the app runs already)
    A.s.sign_in(other, c.fake, A.s.tok(keys[0], tid=A.SUBD, oid="person-other"), code="code-other")
    assert A.admitted(other)
    monkeypatch.setenv(tenant_access.BLOCK_ENV, A.NEW)
    capsys.readouterr()
    assert A.build(c, "places").status_code == 401                    # the next request: signed out
    assert '"event":"krusgraph.app.session_ended"' in capsys.readouterr().out
    monkeypatch.delenv(tenant_access.BLOCK_ENV)
    assert A.build(c, "places").status_code == 401                    # the session is gone, not paused
    assert A.admitted(other)                                          # another tenant's session is untouched
    assert calls == []                                                # nothing behind the session ran
