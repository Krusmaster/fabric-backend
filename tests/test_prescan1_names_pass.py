"""2026-12-23, round PRESCAN1 (round 1): the names pass over the Krusgraph item's workspace (fabric_backend/prescan.py),
behind KRUSGRAPH_PRESCAN.

Covered: off, the workload has no /scan route and /access answers byte for byte as before; on, the pass runs only the
metadata queries (the schema list and the two INFORMATION_SCHEMA queries per schema) and never a query on a table; the
suggestions come from the existing suggestion code, ranked by the fixed tuple; at most 10 sources and 300 tables per
pass, with resume_from for the rest; a source missing from this person's listing is never shown; a fingerprint change
says what changed; a source that cannot be read stops nothing else. Fabric and the SQL endpoint are faked; nothing
reaches the network."""
from __future__ import annotations

import json
import re
from types import SimpleNamespace

import pytest

import importlib

from fabric_backend import prescan as P, seed, server as S, workload_api as W
from fabric_backend.workload_api import BadRequest

WS = "11111111-1111-1111-1111-111111111111"
deploy = importlib.import_module("fabric_backend.deploy")   # the package attribute is the deploy() function
ROW_VALUES = ("Hamburg", "Bikes", "Tea", "Uppsala")          # seed.py's rows: none may appear anywhere


def _env(monkeypatch, on: bool):
    if on:
        monkeypatch.setenv(P.SWITCH, "1")
    else:
        monkeypatch.delenv(P.SWITCH, raising=False)


def _columns(tables: dict[str, str], schema: str) -> list[dict]:
    rows = []
    for t, cols in tables.items():
        for i, c in enumerate(cols.split(", ")):
            name, typ = c.split()
            rows.append({"TABLE_SCHEMA": schema, "TABLE_NAME": t, "COLUMN_NAME": name, "DATA_TYPE": typ.lower(),
                         "ORDINAL_POSITION": i + 1})
    return rows


class Endpoint:
    """A source's SQL analytics endpoint: answers the metadata queries and refuses every other statement."""

    def __init__(self, schemas: dict[str, dict[str, str]]):
        self.schemas, self.sql, self.closed = schemas, [], False

    def __call__(self, sql, *a, **k):
        self.sql.append(sql)
        if "INFORMATION_SCHEMA.SCHEMATA" in sql:
            return [{"TABLE_SCHEMA": s, "TABLE_COUNT": len(t)} for s, t in self.schemas.items()]
        if "INFORMATION_SCHEMA.COLUMNS" in sql:
            asked = re.search(r"UPPER\('([^']*)'\)", sql).group(1)
            hit = next((s for s in self.schemas if s.upper() == asked.upper()), None)
            return _columns(self.schemas[hit], hit) if hit else []
        if "INFORMATION_SCHEMA.TABLE_CONSTRAINTS" in sql:
            raise RuntimeError("a lakehouse endpoint has no constraints")
        raise AssertionError(f"the names pass ran a statement that is not a metadata query: {sql[:80]}")

    def close(self):
        self.closed = True


def _src(i: int, name: str | None = None) -> dict:
    return {"id": f"00000000-0000-0000-0000-{i:012d}", "name": name or f"lh_{i:02d}", "type": "Lakehouse"}


@pytest.fixture
def fabric(monkeypatch):
    monkeypatch.setattr(S, "_headers", lambda ctx: {})
    monkeypatch.setattr(S, "_workspace_id", lambda ws, h: ws)

    def nothing(*a, **k):
        raise AssertionError("the names pass never calls Fabric's REST API directly here")
    import requests
    for verb in ("get", "post", "put", "patch", "delete"):
        monkeypatch.setattr(requests, verb, nothing)


def _req(**kw):
    return P.scan_request({"workspace": WS, **kw})


def _shop():
    return {"shop": dict(seed.SCHEMAS)}


# ------------------------------------------------------------------ off: as before ---------------------------------

def test_off_no_route_and_access_is_as_before(monkeypatch):
    _env(monkeypatch, False)
    assert P.workload_routes(lambda *a, **k: None) == [] and P.access_flags() == {}
    assert json.dumps(W.access_answer({"state": "off"})) == '{"state": "off", "words": ""}'
    got = {"state": "trial", "words": "12 days left", "days_left": 12}
    assert W.access_answer(got) == {"state": "trial", "words": "12 days left", "days_left": 12}


def _paths(monkeypatch, on):
    _env(monkeypatch, on)
    cfg = SimpleNamespace(client_id="app", secret=lambda refresh=False: "s", secret_reader=None)
    return [r.path for r in W.routes(cfg, validator=SimpleNamespace(validate=lambda t: {}), obo=object())]


def test_the_route_exists_only_with_the_switch(monkeypatch):
    off = _paths(monkeypatch, False)
    on = _paths(monkeypatch, True)
    assert W.PREFIX + "/scan" not in off
    assert on == off + [W.PREFIX + "/scan"]
    assert W.access_answer({"state": "off"}) == {"state": "off", "words": "",
                                                 "prescan": {"max_sources": 10, "max_tables": 300}}


# ------------------------------------------------------------------ the request -------------------------------------

def test_the_request_is_checked():
    r = _req()
    assert r == {"workspace": WS, "source_name": "", "read": True, "resume_from": 0, "previous": None}
    assert _req(read=False)["read"] is False
    for bad in ({"resume_from": -1}, {"resume_from": "3"}, {"resume_from": True}, {"previous": {"sources": []}},
                {"previous": []}):
        with pytest.raises(BadRequest):
            _req(**bad)
    with pytest.raises(BadRequest):
        P.scan_request({"workspace": ""})


# ------------------------------------------------------------------ the names pass ----------------------------------

def test_the_pass_reads_names_only_and_suggests_ranked_products(fabric):
    ends = {}

    def connect(src):
        ends[src["id"]] = Endpoint(_shop())
        return ends[src["id"]]
    a = P.run_scan(_req(), connect=connect, listed=[_src(1, "sales_lh")])
    e = ends[_src(1)["id"]]
    assert e.closed
    assert len(e.sql) == 3                                   # the schema list, then COLUMNS and the keys of one schema
    assert all("INFORMATION_SCHEMA" in q for q in e.sql)
    assert not any(re.search(r"COUNT\(\s*DISTINCT|FROM\s+\[?shop\]?\.", q, re.I) for q in e.sql)
    scan = a["scan"]
    assert scan["kind"] == "krusgraph-scan" and scan["version"] == 1 and scan["next"] is None
    src = scan["sources"][0]
    assert src["state"] == "read" and src["name"] == "sales_lh" and src["read_at"].endswith("Z")
    sch = src["schemas"][0]
    assert sch["fingerprint"].startswith("sha256:") and "snapshot_tables" not in sch
    assert {t["name"] for t in sch["tables"]} == set(seed.SCHEMAS)
    assert all(len(t["fingerprint"]) == 16 for t in sch["tables"])
    assert {lk["rule"] for lk in sch["links"]} <= {"R0", "R1", "R2", "R3", "R4"}
    names = [c["name"] for c in scan["suggestions"]]
    assert names == [c["name"] for c in sorted(scan["suggestions"], key=P.rank_key)]
    first = scan["suggestions"][0]
    assert set(first["tables"]) >= {"orders", "order_items"}   # the one with something to sum (quantity) comes first
    assert first["rank"]["summable"] is True and first["rank"]["evidence"] == 2
    assert all(k["rule"].startswith("K") for k in first["keys"])
    assert first["reasons"][0] == "by name only, not counted"
    assert first["source"] == _src(1)["id"] and first["schema"] == "shop"
    assert '"score"' not in json.dumps(scan)                 # no score is shown or kept
    text = json.dumps(a)
    assert not any(v in text for v in ROW_VALUES)
    assert "no row was read or counted" in a["note"]


def test_the_same_names_give_the_same_list(fabric):
    one = P.run_scan(_req(), connect=lambda s: Endpoint(_shop()), listed=[_src(1), _src(2)])["scan"]["suggestions"]
    two = P.run_scan(_req(), connect=lambda s: Endpoint(_shop()), listed=[_src(2), _src(1)])["scan"]["suggestions"]
    assert [(c["source"], c["id"]) for c in one] == [(c["source"], c["id"]) for c in two]


def test_rank_tuple_order():
    def card(name, evidence=2, fit=2, summable=False, open_=0, tables=2):
        return {"name": name, "source_name": "lh", "schema": "dbo", "id": name, "tables": ["t"] * tables,
                "rank": {"evidence": evidence, "catalog_fit": fit, "summable": summable, "open": open_}}
    cards = [card("z", evidence=0), card("a", evidence=2, fit=0), card("b", evidence=2, fit=0, summable=True),
             card("c", fit=0, summable=True, open_=1), card("d", fit=0, summable=True, tables=5), card("e", evidence=1)]
    assert [c["name"] for c in sorted(cards, key=P.rank_key)] == ["z", "e", "d", "b", "c", "a"]


def test_at_most_ten_sources_per_pass_and_read_more(fabric):
    listed = [_src(i) for i in range(12)]
    a = P.run_scan(_req(), connect=lambda s: Endpoint(_shop()), listed=listed)
    assert a["read"] == 10 and a["scan"]["next"] == {"resume_from": 10, "left": 2}
    more = P.run_scan(_req(resume_from=10, previous=a["scan"]), connect=lambda s: Endpoint(_shop()), listed=listed)
    assert more["read"] == 2 and more["scan"]["next"] is None
    states = [e["state"] for e in more["scan"]["sources"]]
    assert states == ["saved"] * 10 + ["read"] * 2


def test_at_most_three_hundred_tables_per_pass(fabric):
    big = {"dbo": {f"t{i:03d}": "id INT, name STRING" for i in range(200)}}
    a = P.run_scan(_req(), connect=lambda s: Endpoint(big), listed=[_src(1), _src(2), _src(3)])
    assert a["tables"] == 200 and a["read"] == 1 and a["scan"]["next"]["resume_from"] == 1
    huge = {"dbo": {f"t{i:03d}": "id INT" for i in range(301)}, "small": {"a": "a_id INT"}}
    b = P.run_scan(_req(), connect=lambda s: Endpoint(huge), listed=[_src(1)])
    e = b["scan"]["sources"][0]
    assert [x["schema"] for x in e["not_read"]] == ["dbo"] and [x["schema"] for x in e["schemas"]] == ["small"]


def test_a_source_this_person_cannot_list_is_never_shown(fabric):
    first = P.run_scan(_req(), connect=lambda s: Endpoint(_shop()), listed=[_src(1), _src(2)])["scan"]
    shown = P.run_scan(_req(read=False, previous=first), connect=lambda s: pytest.fail("read=false reads no source"),
                       listed=[_src(2)])
    assert shown["hidden"] == 1 and [e["id"] for e in shown["scan"]["sources"]] == [_src(2)["id"]]
    assert all(c["source"] == _src(2)["id"] for c in shown["scan"]["suggestions"])
    assert shown["scan"]["sources"][0]["state"] == "saved"


def test_the_listing_keeps_source_types_only(monkeypatch, fabric):
    monkeypatch.setattr(deploy, "list_items", lambda ws, h: [
        {"id": "b", "displayName": "b_lh", "type": "Lakehouse"}, {"id": "n", "displayName": "nb", "type": "Notebook"},
        {"id": "a", "displayName": "a_wh", "type": "Warehouse"}, {"id": "s", "displayName": "a_lh", "type": "SQLEndpoint"}])
    assert [x["name"] for x in P._listed(WS, {})] == ["a_wh", "b_lh"]


def test_a_fingerprint_change_says_what_changed(fabric):
    before = P.run_scan(_req(), connect=lambda s: Endpoint(_shop()), listed=[_src(1)])["scan"]
    again = P.run_scan(_req(previous=before), connect=lambda s: Endpoint(_shop()), listed=[_src(1)])["scan"]
    assert "changed" not in again["sources"][0]
    grown = {"shop": {**seed.SCHEMAS, "invoices": "invoice_id INT, order_id INT, total_amount DECIMAL"}}
    grown["shop"]["customers"] += ", email STRING"
    after = P.run_scan(_req(previous=before), connect=lambda s: Endpoint(grown), listed=[_src(1)])["scan"]
    ch = after["sources"][0]["changed"]
    assert ch["since"] == before["sources"][0]["read_at"]
    one = ch["schemas"][0]
    assert one["tables_added"] == ["invoices"] and one["tables_changed"] == ["customers"] and one["was"] != one["now"]
    fp = after["sources"][0]["schemas"][0]["fingerprint"]
    assert P.stale(before["sources"][0], fp, "shop") is True and P.stale(after["sources"][0], fp, "shop") is False


def test_a_source_that_cannot_be_read_stops_nothing_else(fabric):
    def connect(src):
        if src["name"] == "lh_01":
            raise PermissionError("Login failed for user")
        return Endpoint(_shop())
    a = P.run_scan(_req(), connect=connect, listed=[_src(1), _src(2)])
    bad, good = a["scan"]["sources"]
    assert bad["state"] == "not_read" and bad["schemas"] == [] and bad["why"]
    assert good["state"] == "read" and a["scan"]["suggestions"]


def test_krusgraph_own_schemas_are_not_read(fabric):
    e = Endpoint({"shop": dict(seed.SCHEMAS), "krusgraph_quarantine": {"bad_rows": "id INT"}})
    a = P.run_scan(_req(), connect=lambda s: e, listed=[_src(1)])
    assert [s["schema"] for s in a["scan"]["sources"][0]["schemas"]] == ["shop"]


# ------------------------------------------------------------------ through the workload route -----------------------

def test_the_route_answers_the_scan_as_the_signed_in_user(monkeypatch, fabric):
    from starlette.applications import Starlette
    from starlette.testclient import TestClient
    _env(monkeypatch, True)
    monkeypatch.setattr(deploy, "list_items", lambda ws, h: [{"id": _src(1)["id"], "displayName": "sales_lh", "type": "Lakehouse"}])
    monkeypatch.setattr(S, "_resolve_source", lambda ws, src, h: {"id": src, "type": "Lakehouse", "sql_host": "h"})
    monkeypatch.setattr(S, "_execute_factory", lambda item, tok: Endpoint(_shop()))
    monkeypatch.setattr(S.auth, "sql", lambda ctx: None)
    cfg = SimpleNamespace(client_id="app", secret=lambda refresh=False: "s", secret_reader=None)
    claims = {"tid": "44444444-0000-0000-0000-000000000004", "oid": "u", "scp": "user_impersonation"}
    routes = W.routes(cfg, validator=SimpleNamespace(validate=lambda t: claims), obo=object())
    c = TestClient(Starlette(routes=routes), raise_server_exceptions=False)
    r = c.post("/workload/v1/scan", json={"workspace": WS}, headers={"Authorization": "Bearer t"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["scan"]["sources"][0]["name"] == "sales_lh" and body["scan"]["suggestions"]
    assert c.post("/workload/v1/scan", json={"workspace": WS, "resume_from": -2},
                  headers={"Authorization": "Bearer t"}).status_code == 400
