"""FIX1: the schemas of a lakehouse added in the workload editor, wherever the picker's ids point.

The founder's test (14 December 2026): a lakehouse added from another workspace than the item answered "no
lakehouse/warehouse/SQL database named or with id '<id>' in workspace '<id>'". The engine looked only in the workspace
the request named, through the typed routes, and read every answer other than 200 as "not there". Now
(workload_api._locate) a miss on an id asks Fabric what the id is in that workspace (any type; a SQL analytics endpoint
gives its lakehouse) and then in the other workspaces the sign-in can read, the picker's workspace first; the answer says
where it was found, and a miss is said in plain words, with no id in the text. Synthetic ids and names only; GETs only.
"""
from __future__ import annotations

import pytest
import requests

from fabric_backend import server, workload_api as W

WS_ITEM = "11111111-1111-1111-1111-111111111111"       # the Krusgraph item's workspace
WS_OTHER = "44444444-4444-4444-4444-444444444444"      # where the added lakehouse lives
WS_THIRD = "55555555-5555-5555-5555-555555555555"
LH = "aaaaaaaa-0000-0000-0000-000000000001"
EP = "eeeeeeee-0000-0000-0000-000000000001"           # its SQL analytics endpoint
NB = "bbbbbbbb-0000-0000-0000-000000000001"           # a notebook

# workspace -> {id: item}
ITEMS = {
    WS_ITEM: {},
    WS_OTHER: {LH: {"id": LH, "displayName": "alpha_lh", "type": "Lakehouse"},
               EP: {"id": EP, "displayName": "alpha_lh", "type": "SQLEndpoint"},
               NB: {"id": NB, "displayName": "alpha_nb", "type": "Notebook"}},
    WS_THIRD: {},
}
NAMES = {WS_ITEM: "Alpha item ws", WS_OTHER: "Alpha data", WS_THIRD: "Beta data"}


class _R:
    def __init__(self, status, body=None):
        self.status_code, self._body = status, body or {}

    def json(self):
        return self._body


@pytest.fixture
def fabric(monkeypatch):
    gets: list[str] = []
    forbidden: set[str] = set()

    def get(url, *a, **k):
        gets.append(str(url))
        for ws, items in ITEMS.items():
            if f"/workspaces/{ws}/items/" in str(url):
                if ws in forbidden:
                    return _R(403)
                it = items.get(str(url).rsplit("/", 1)[1])
                return _R(200, it) if it else _R(404)
        return _R(404)

    def resolve(ws, source, headers):
        for it in ITEMS.get(ws, {}).values():
            if it["type"] == "Lakehouse" and source in (it["id"], it["displayName"]):
                return {**it, "schemas_enabled": True, "sql_host": "h"}
        raise LookupError(f"no lakehouse/warehouse/SQL database named or with id {source!r} in workspace {ws}")

    def execute(sql):
        return [{"TABLE_SCHEMA": "sap_silver", "TABLE_COUNT": 17}, {"TABLE_SCHEMA": "dbo", "TABLE_COUNT": 0}]

    def no_write(*a, **k):
        raise AssertionError("FIX1 writes nothing")
    monkeypatch.setattr(requests, "get", get)
    for verb in ("post", "put", "patch", "delete"):
        monkeypatch.setattr(requests, verb, no_write)
    monkeypatch.setattr(server, "_headers", lambda ctx: {})
    monkeypatch.setattr(server, "_workspace_id", lambda ws, h: ws)
    monkeypatch.setattr(server, "_workspaces", lambda h: [{"id": w, "name": n} for w, n in NAMES.items()])
    monkeypatch.setattr(server, "_resolve_source", resolve)
    monkeypatch.setattr(server, "_execute_factory", lambda item, cred: execute)
    monkeypatch.setattr(server, "_source_schemas", lambda ws, src, ctx: [{"schema": "sap_silver", "tables": 17}])
    monkeypatch.setattr(server.auth, "sql", lambda ctx: None)
    return {"gets": gets, "forbidden": forbidden}


def _schemas(workspace, source, **extra):
    return W.run_schemas(W.schemas_request({"workspace": workspace, "source": source, "source_name": "alpha_lh",
                                            "with_kind": True, **extra}))


def test_where_the_picker_said_nothing_changes(fabric):
    out = _schemas(WS_OTHER, LH)
    assert out["schemas"][0] == {"schema": "sap_silver", "tables": 17} and out["workspace_id"] == WS_OTHER
    assert "located" not in out and fabric["gets"] == []         # the first lookup found it: no extra GET


def test_a_lakehouse_in_another_workspace_is_found(fabric):
    out = _schemas(WS_ITEM, LH, workspace_name="Alpha data")
    assert out["item_type"] == "Lakehouse" and out["schemas"][0]["schema"] == "sap_silver"
    assert out["workspace_id"] == WS_OTHER
    assert out["located"]["workspace_id"] == WS_OTHER and out["located"]["item_id"] == LH
    assert out["located"]["how"] == ["other_workspace"]
    # the picker's workspace is asked first: one GET in the item's workspace, then the named one
    assert [u.split("/workspaces/")[1].split("/")[0] for u in fabric["gets"]] == [WS_ITEM, WS_OTHER]


def test_a_sql_endpoint_id_gives_its_lakehouse(fabric):
    out = _schemas(WS_OTHER, EP)
    assert out["located"]["how"] == ["sql_endpoint"] and out["located"]["item_id"] == LH
    assert out["schemas"][0]["schema"] == "sap_silver"


def test_an_item_that_is_no_source_is_named(fabric):
    out = _schemas(WS_OTHER, NB)
    assert out["kind"] == "bad_input" and "Notebook" in out["error"] and "not a lakehouse" in out["error"]


def test_not_found_anywhere_says_so_without_ids(fabric):
    out = _schemas(WS_ITEM, "cccccccc-0000-0000-0000-000000000009")
    assert out["kind"] == "not_found" and "alpha_lh could not be found" in out["error"]
    assert "cccccccc" not in out["error"] + out["hint"] and WS_ITEM not in out["error"] + out["hint"]


def test_no_access_is_said_as_such(fabric):
    fabric["forbidden"].add(WS_THIRD)
    out = _schemas(WS_ITEM, "cccccccc-0000-0000-0000-000000000009")
    assert out["kind"] == "no_access" and out["error"] == "Your sign-in cannot open alpha_lh."


def test_a_name_that_misses_is_not_searched(fabric):
    with pytest.raises(LookupError):
        W._locate(WS_ITEM, "alpha_lh", {}, "alpha_lh")
    assert fabric["gets"] == []


def test_the_shortcut_dry_run_reads_it_where_it_is(fabric):
    got = W._read_lakehouse({"workspace": WS_ITEM, "source": LH, "source_name": "alpha_lh", "workspace_name": "Alpha data"},
                            {}, NAMES)
    assert got["workspace_id"] == WS_OTHER and got["workspace_name"] == "Alpha data" and got["item_id"] == LH
    assert got["schemas"] == [{"schema": "sap_silver", "tables": 17}] and got["located"]["how"] == ["other_workspace"]
    missing = W._read_lakehouse({"workspace": WS_ITEM, "source": "cccccccc-0000-0000-0000-000000000009",
                                 "source_name": "alpha_lh"}, {}, NAMES)
    assert missing["error"].startswith("could not be read: alpha_lh could not be found")


def test_the_requests_carry_the_workspace_name():
    assert W.schemas_request({"workspace": "w", "source": "s", "workspace_name": "Alpha data"})["workspace_name"] == "Alpha data"
    assert "workspace_name" not in W.schemas_request({"workspace": "w", "source": "s"})
    body = {"workspace": "w", "sources": [{"workspace": "w", "source": "a", "source_name": "a", "schemas": ["x"]},
                                          {"workspace": "v", "source": "b", "source_name": "b", "schemas": ["y"],
                                           "workspace_name": "Alpha data"}]}
    assert W.shortcuts_plan_request(body)["sources"][1]["workspace_name"] == "Alpha data"
