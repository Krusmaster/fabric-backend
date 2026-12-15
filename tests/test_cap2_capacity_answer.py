"""CAP2: when the start path finds that the workspace's capacity is not active (or anything else that blocks reading the
tables), it stops at that step: no next question ("Which schema ...?"), no raw HTTP exception text or Fabric URL, and
the choices Check again, Choose another workspace and Start over. The same answer feeds the MCP start tool and /app.
Synthetic HTTP answers and stubbed reads only: no test reaches Fabric or Azure. Names and ids are invented."""
import json
from pathlib import Path

import pytest
import requests

from fabric_backend import guided_app, server

WS = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
ITEM = "99999999-8888-7777-6666-555555555555"
CAPID = "11111111-2222-3333-4444-555555555555"
NOT_ACTIVE = json.dumps({"errorCode": "CapacityNotActive", "message": f"Capacity {CAPID} is not active"})
URL = f"https://api.fabric.microsoft.com/v1/workspaces/{WS}/lakehouses/{ITEM}"
CHOICES = ["Check again", "Choose another workspace", "Start over"]


def _paused(*_a, **_k):
    """What requests raises for Fabric's answer on a paused capacity: '404 Client Error: Not Found for url: ...'."""
    resp = requests.Response()
    resp.status_code, resp._content, resp.url, resp.reason = 404, NOT_ACTIVE.encode(), URL, "Not Found"
    resp.raise_for_status()


def _start(**kw):
    return json.loads(server.start(**kw))


def _raw_free(text: str) -> None:
    """No raw exception text and no URL of the failed read (the What is missing? block's documented calls stay)."""
    assert "Client Error" not in text and "for url" not in text and ITEM not in text and "/lakehouses/" not in text


@pytest.fixture
def paused_schemas(monkeypatch):
    monkeypatch.setattr(server, "_missing_reads", lambda w, s, ctx: ({"id": WS, "name": "alpha", "capacity_id": CAPID}, None))
    monkeypatch.setattr(server, "_source_schemas", _paused)


def test_a_paused_capacity_on_the_schema_step_stops_there(paused_schemas):
    a = _start(workspace="alpha", source="alpha_lh")
    assert a["stage"] == "schema" and a["missing"]["blocking"] == ["capacity_active"]
    assert a["say"].startswith("Before I read any table: an active capacity for the workspace is missing.")
    assert "Which schema" not in a["say"] and "shall I read" not in a["say"]
    assert a["stopped"] == "capacity_active" and "after" not in a and "choices" not in a
    labels = [x["label"] for x in a["actions"] if x.get("kind") == "choose"]
    assert labels == CHOICES
    again = a["actions"][0]["arguments"]
    assert again == {"workspace": "alpha", "source": "alpha_lh", "step": "schema"}
    assert a["actions"][1]["arguments"] == {"step": "workspace"} and a["actions"][2]["arguments"] == {}
    _raw_free(json.dumps(a))
    assert "http" not in a["say"]


def test_the_app_shows_the_stop_with_its_three_choices_and_no_raw_error(paused_schemas):
    v = guided_app.view(_start(workspace="alpha", source="alpha_lh"))
    assert v["stopped"] and "Which schema" not in v["say"] and "choices_error" not in v
    assert [c["label"] for c in v["choices"]] == CHOICES
    assert [c["arguments"] for c in v["choices"]] == [{"workspace": "alpha", "source": "alpha_lh", "step": "schema"},
                                                      {"step": "workspace"}, {}]
    _raw_free(json.dumps(v))
    assert "http" not in v["say"]


def test_the_page_does_not_label_a_stop_as_choose_a_schema():
    js = (Path(guided_app.__file__).parent / "static" / "app.js").read_text(encoding="utf-8")
    assert "v.stopped ? 'What now?'" in js


def test_a_read_error_that_blocks_nothing_is_said_in_plain_words(monkeypatch):
    monkeypatch.setattr(server, "_missing_reads", lambda w, s, ctx: ({"id": WS, "name": "alpha", "capacity_id": CAPID}, None))

    def gone(*_a, **_k):
        resp = requests.Response()
        resp.status_code, resp._content, resp.url, resp.reason = 404, b'{"errorCode": "ItemNotFound"}', URL, "Not Found"
        resp.raise_for_status()
    monkeypatch.setattr(server, "_source_schemas", gone)
    a = _start(workspace="alpha", source="alpha_lh")
    assert a["stage"] == "schema" and a["choices_error"] and "stopped" not in a
    _raw_free(json.dumps(a))


def test_a_paused_capacity_on_the_source_step_stops_there_too(monkeypatch):
    monkeypatch.setattr(server, "_missing_reads", lambda w, s, ctx: ({"id": WS, "name": "alpha", "capacity_id": CAPID}, None))
    monkeypatch.setattr(server, "list_sources", lambda workspace, ctx=None: json.dumps(
        {"error": "The workspace is assigned to a Fabric capacity that is not active.", "kind": "capacity",
         "capacity_case": "not_active"}))
    a = _start(workspace="alpha")
    assert a["stage"] == "source" and a["stopped"] == "capacity_active"
    assert "Which lakehouse" not in a["say"]
    assert [x["label"] for x in a["actions"] if x.get("kind") == "choose"] == CHOICES
    assert a["actions"][0]["arguments"] == {"workspace": "alpha", "step": "source"}


def test_a_workspace_without_capacity_does_not_ask_for_a_source(monkeypatch):
    monkeypatch.setattr(server, "_missing_reads", lambda w, s, ctx: ({"id": WS, "name": "alpha", "capacity_id": None}, None))
    monkeypatch.setattr(server, "list_sources", lambda workspace, ctx=None: json.dumps(
        {"sources": [{"name": "lh", "type": "Lakehouse"}, {"name": "wh", "type": "Warehouse"}], "graphql_apis": []}))
    a = _start(workspace="alpha")
    assert a["say"].startswith("Before I read any table: a Fabric capacity for the workspace is missing.")
    assert "Which lakehouse" not in a["say"] and a["stopped"] == "capacity"
    assert [x["label"] for x in a["actions"] if x.get("kind") == "choose"] == CHOICES


def test_the_stop_choices_are_not_remembered_as_names(paused_schemas):
    guided_app.remember("cap1-session", _start(workspace="alpha", source="alpha_lh"))
    seen = guided_app.SEEN.get("cap1-session") or {}
    assert not any(n in CHOICES for names in seen.values() for n in names)
