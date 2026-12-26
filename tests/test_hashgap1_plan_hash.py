"""2026-12-26, round HASHGAP1: the confirm token's plan hash covers what each creating tool would send to Fabric, also
the parts a dry run's answer leaves out to fit (KRUSGRAPH_CONFIRM_WRITES, confirm_writes.py; off by default).

What must hold, per tool that had a gap: a token from a dry run answers kind confirm_needed with reason does_not_match
when only a part the answer does not show changes, and nothing is sent; the same token still writes when nothing
changed. With the switch off the answers are as before (tests/test_golden.py holds the golden files; run it next to
this file). Fabric is the recorded shop of tests/golden_support.py, and for the shared ontology and the shared gold
pipeline the synthetic SAP and Dynamics 365 pair of tests/fixtures/sap_dynamics.py; nothing reaches the network.
"""
from __future__ import annotations

import base64
import copy
import json

import pytest
import test_on2_shared_gold as on2
from fixtures import sap_dynamics as sd
from test_golden import (  # noqa: F401  (the hosted server against the synthetic shop workspace)
    SRC,
    fabric,
)

from fabric_backend import confirm_writes as cw
from fabric_backend import (
    data_agent,
    flow_state,
    gold,
    server,
    shared_gold,
    shared_ontology,
    silver,
)


@pytest.fixture(autouse=True)
def _switch_off(monkeypatch):
    monkeypatch.delenv(cw.SWITCH, raising=False)


def _wrapped(tool: str):
    return cw.wrap(tool, cw.ORIGINALS[tool])


def _sent(fabric) -> int:  # noqa: F811
    """Calls that would change Fabric: POST and PATCH, but not getDefinition (a read)."""
    return sum(1 for m, path in fabric.calls if m.upper() in ("POST", "PATCH") and "getDefinition" not in path)


def _swap_one(text: str) -> str:
    """The same text with one character changed near its end: the same length, so a 'did not fit (N characters)' line
    of the answer stays the same."""
    i = len(text) - 2
    return text[:i] + ("Y" if text[i] != "Y" else "Z") + text[i + 1:]


def _held(out: str) -> dict:
    data = json.loads(out)
    assert data.get("kind") == "confirm_needed" and data.get("reason") == "does_not_match", data
    return data


# ------------------------------------------------------------------ create_backend ------------------------------------

BACKEND = {**SRC, "name": "shop_api_v2"}


def _changed_definition(real, semantic: bool):
    """server.definition with graphql-definition.json changed: a key added (semantic) or a newline added to the payload
    (the bytes sent change, the parsed definition the dry run shows does not)."""
    def changed(*a, **k):
        env = copy.deepcopy(real(*a, **k))
        for part in env["definition"]["parts"]:
            if part["path"] == "graphql-definition.json":
                text = base64.b64decode(part["payload"]).decode("utf-8")
                if semantic:
                    text = json.dumps({**json.loads(text), "hashgap1": True})
                else:
                    text += "\n"
                part["payload"] = base64.b64encode(text.encode("utf-8")).decode("ascii")
        return env
    return changed


@pytest.mark.parametrize("trimmed", [True, False], ids=["definition_left_out", "definition_shown"])
def test_create_backend_token_does_not_hold_for_another_definition(trimmed, fabric, monkeypatch):  # noqa: F811
    if trimmed:
        monkeypatch.setattr(server, "MAX_RESULT_CHARS", 1000)
    tool = _wrapped("create_backend")
    dry = json.loads(tool(**BACKEND))
    assert dry["dry_run"] is True and dry["confirm_token"]
    assert (dry["definition"] is None) is trimmed and ("omitted" in dry) is trimmed
    real = server.definition
    monkeypatch.setattr(server, "definition", _changed_definition(real, semantic=trimmed))
    again = json.loads(tool(**BACKEND))                                   # the answer a person sees is the same
    assert {k: v for k, v in again.items() if not k.startswith("confirm")} == {
        k: v for k, v in dry.items() if not k.startswith("confirm")}
    before = len(fabric.created)
    _held(tool(**BACKEND, dry_run=False, confirm_token=dry["confirm_token"]))
    assert len(fabric.created) == before                                  # nothing was sent
    monkeypatch.setattr(server, "definition", real)                       # the definition of the dry run: it writes
    out = json.loads(tool(**BACKEND, dry_run=False, confirm_token=dry["confirm_token"]))
    assert out["result"]["status"] == "Succeeded" and len(fabric.created) == before + 1


def test_create_backend_hash_holds_the_request_body(fabric, monkeypatch):  # noqa: F811
    monkeypatch.setattr(server, "MAX_RESULT_CHARS", 1000)
    _text, extra = cw._dry_with_unshown(cw.ORIGINALS["create_backend"], {**BACKEND, "dry_run": True})
    body = extra["definition"]
    assert body["displayName"] == "shop_api_v2"
    assert "graphql-definition.json" in [p["path"] for p in body["definition"]["parts"]]
    assert "skipped_relationships" not in body and "type" not in body   # deploy.request_body: what deploy() sends


# ------------------------------------------------------------------ the other tools with a gap -------------------------

def _token_then_change(tool: str, args: dict, fabric, change) -> None:  # noqa: F811
    fn = _wrapped(tool)
    dry = json.loads(fn(**args))
    assert dry["confirm_token"]
    undo = change()
    before = _sent(fabric)
    _held(fn(**args, dry_run=False, confirm_token=dry["confirm_token"]))
    assert _sent(fabric) == before
    undo()
    out = json.loads(fn(**args, dry_run=False, confirm_token=dry["confirm_token"]))
    assert out.get("kind") not in ("confirm_needed", "not_confirmed"), out
    assert _sent(fabric) > before


def _patch(monkeypatch, owner, name, wrap):
    real = getattr(owner, name)
    monkeypatch.setattr(owner, name, wrap(real))
    return lambda: monkeypatch.setattr(owner, name, real)


def test_create_silver_notebook_token_does_not_hold_for_another_notebook(fabric, monkeypatch):  # noqa: F811
    monkeypatch.setattr(server, "MAX_RESULT_CHARS", 20000)
    args = {**SRC, "name": "shop_silver"}
    shown = json.loads(cw.ORIGINALS["create_silver_notebook"](**args))
    assert "content" not in shown["notebook"] and shown["notebook"]["omitted"]   # the answer leaves the notebook out
    _token_then_change("create_silver_notebook", args, fabric, lambda: _patch(
        monkeypatch, silver, "notebook_source", lambda real: lambda s: _swap_one(real(s))))


def test_create_gold_views_token_does_not_hold_for_another_notebook(fabric, monkeypatch):  # noqa: F811
    monkeypatch.setattr(server, "MAX_RESULT_CHARS", 25000)
    args = {**SRC, "name": "shop_gold"}
    shown = json.loads(cw.ORIGINALS["create_gold_views"](**args))
    assert "content" not in shown["notebook"] and shown["notebook"]["omitted"]
    _token_then_change("create_gold_views", args, fabric, lambda: _patch(
        monkeypatch, gold, "notebook_source", lambda real: lambda s: _swap_one(real(s))))


def test_create_data_agent_token_does_not_hold_for_another_published_description(fabric, monkeypatch):  # noqa: F811
    args = {**SRC, "name": "shop_agent"}

    def wrap(real):
        def draft(*a, **k):
            return {**real(*a, **k), "published_description": "Published by someone else"}
        return draft
    _token_then_change("create_data_agent", args, fabric, lambda: _patch(monkeypatch, data_agent, "draft", wrap))


def test_create_data_agent_hash_holds_what_apply_sends(fabric):  # noqa: F811
    _text, extra = cw._dry_with_unshown(cw.ORIGINALS["create_data_agent"], {**SRC, "name": "shop_agent", "dry_run": True})
    assert set(extra["agent"]) == set(server._AGENT_SENT)
    assert extra["agent"]["name"] == "shop_agent" and extra["agent"]["datasource"]


@pytest.mark.parametrize("tool,args", [("create_semantic_model", {**SRC, "name": "shop_model_v2"}),
                                       ("create_drift_monitor", {**SRC, "name": "shop_drift"})])
def test_token_does_not_hold_for_another_description(tool, args, fabric, monkeypatch):  # noqa: F811
    """The plan marker in the description (_marked) is sent to Fabric and was not in the hash."""
    _token_then_change(tool, args, fabric, lambda: _patch(
        monkeypatch, server, "_marked", lambda real: lambda d, p, s: real(d, p, s) + " (changed)"))


def test_health_model_hash_holds_both_items_parts(fabric):  # noqa: F811
    args = {**SRC, "name": "shop_health", "health_model": True}
    text, extra = cw._dry_with_unshown(cw.ORIGINALS["create_drift_monitor"], {**args, "dry_run": True})
    assert json.loads(text)["dry_run"] is True
    assert extra["health"]["model"] and extra["health"]["report"] and extra["health"]["description"]
    _facts, plan = cw._drift_monitor(json.loads(text), args)
    changed = {**extra, "health": {**extra["health"], "description": extra["health"]["description"] + "!"}}
    assert cw._digest(plan, extra) != cw._digest(plan, changed)


def test_publish_catalog_hash_holds_every_write(fabric):  # noqa: F811
    """The recorded shop has no catalog writes; the list is in the hash all the same, before _bounded may cut it."""
    _text, extra = cw._dry_with_unshown(cw.ORIGINALS["publish_catalog"], {**SRC, "dry_run": True})
    assert "writes" in extra and extra["writes"] == []


# ------------------------------------------------------------------ the shared paths (ON1, ON2) ----------------------

@pytest.fixture
def pair(monkeypatch):
    flow_state.clear()
    server._RECENT.clear()
    ws = sd.install(monkeypatch)
    fake = on2.FakeFabric().install(monkeypatch)
    fake.ws = ws
    on2._accept(on2.BOTH)
    yield fake
    flow_state.clear()


def test_shared_pipeline_token_does_not_hold_for_another_notebook(pair, monkeypatch):
    monkeypatch.setattr(server, "MAX_RESULT_CHARS", 8000)
    args = {**on2.ARGS, "name": "sales_360_gold"}
    tool = _wrapped("create_pipeline")
    dry = json.loads(tool(**args))
    assert dry["combined"]["shared"] and "content" not in dry["notebooks"][0] and dry["confirm_token"]
    real = shared_gold.notebook_source
    monkeypatch.setattr(shared_gold, "notebook_source", lambda *a, **k: _swap_one(real(*a, **k)))
    _held(tool(**args, dry_run=False, confirm_token=dry["confirm_token"]))
    assert pair.writes == []
    monkeypatch.setattr(shared_gold, "notebook_source", real)
    out = json.loads(tool(**args, dry_run=False, confirm_token=dry["confirm_token"]))
    assert out["result"]["status"] == "Succeeded" and pair.writes


def test_shared_ontology_token_does_not_hold_for_another_part(pair, monkeypatch):
    monkeypatch.setattr(server, "MAX_RESULT_CHARS", 8000)
    args = {**on2.ARGS, "name": "sales_360"}
    tool = _wrapped("create_ontology")
    dry = json.loads(tool(**args))
    assert dry["omitted"] and dry["confirm_token"]
    real = shared_ontology.parts

    def parts(*a, **k):
        out = dict(real(*a, **k))
        left_out = dry["omitted"][0]
        out[left_out] = _swap_one(out[left_out])
        return out
    monkeypatch.setattr(shared_ontology, "parts", parts)
    _held(tool(**args, dry_run=False, confirm_token=dry["confirm_token"]))
    assert pair.writes == []
