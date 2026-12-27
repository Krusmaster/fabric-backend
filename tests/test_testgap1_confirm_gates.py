"""2026-12-27, round TESTGAP1: the dry-run and confirm gates of fabric_backend/confirm_writes.py that no test reached.

Test only; no production code changes. The wrapped tool is a local double that answers invented JSON shapes and counts
its writes; nothing calls Fabric. The wrapper is called directly (no MCP client, so no form elicitation): the token path.
"""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from fabric_backend import confirm_writes as cw


class Tool:
    """A creating tool whose dry run can be told to refuse."""

    def __init__(self, dry_answer: dict | None = None):
        self.dry_answer = dry_answer
        self.writes = 0

    def __call__(self, workspace: str, name: str, dry_run: bool = True, check: str = "", ctx=None) -> str:
        if check:
            return json.dumps({"check": check, "status": "Succeeded"})
        if dry_run:
            return json.dumps(self.dry_answer if self.dry_answer is not None else
                              {"dry_run": True, "summary": "2 tables, 2 with keys, 1 relationship",
                               "rest": {"url": f"/workspaces/{workspace}/graphQLApis"}, "definition": {"n": name}})
        self.writes += 1
        return json.dumps({"dry_run": False, "result": {"status": "Succeeded"}})


ARGS = {"workspace": "ws1", "name": "shop_api"}
REFUSAL = {"error": "The workspace has no active Fabric capacity.", "kind": "capacity", "hint": "Assign one."}


# ------------------------------------------------------------------ a dry run that refuses ----------------------------

def test_a_refusing_dry_run_is_passed_on_without_a_token():
    tool = Tool(REFUSAL)
    out = json.loads(cw.wrap("create_backend", tool)(**ARGS))
    assert out == REFUSAL
    assert "confirm_token" not in out and tool.writes == 0


def test_a_write_whose_dry_run_refuses_writes_nothing_and_says_why():
    tool = Tool(REFUSAL)
    out = json.loads(cw.wrap("create_backend", tool)(**ARGS, dry_run=False, confirm_token="kgc1.1.x"))
    assert out == REFUSAL                              # the dry run's own refusal stands, not confirm_needed
    assert tool.writes == 0


def test_a_dry_run_that_is_not_json_is_passed_on():
    class Text(Tool):
        def __call__(self, **kw):
            return "not json" if kw.get("dry_run", True) else super().__call__(**kw)
    tool = Text()
    assert cw.wrap("create_backend", tool)(**ARGS) == "not json"
    assert cw.wrap("create_backend", tool)(**ARGS, dry_run=False) == "not json"
    assert tool.writes == 0


def test_a_check_goes_straight_to_the_tool_without_a_token():
    tool = Tool()
    out = json.loads(cw.wrap("create_backend", tool)(**ARGS, dry_run=False, check="op-1"))
    assert out == {"check": "op-1", "status": "Succeeded"}
    assert tool.writes == 0


# ------------------------------------------------------------------ declined form with a refusing dry run --------------

def test_a_declined_form_with_a_refusing_dry_run_still_writes_nothing():
    from mcp.server.elicitation import DeclinedElicitation
    tool = Tool(REFUSAL)
    out = json.loads(cw.wrap("create_backend", tool)(**ARGS, dry_run=False, confirmation=DeclinedElicitation()))
    assert out["kind"] == cw.NOT_CONFIRMED and out["dry_run"] is False
    assert out["would_create"] == {"workspace": "ws1"}            # no facts from a refusal: only the workspace
    assert tool.writes == 0


def test_accept_without_confirm_writes_nothing():
    from mcp.server.elicitation import AcceptedElicitation
    tool = Tool()
    out = json.loads(cw.wrap("create_backend", tool)(**ARGS, dry_run=False,
                                                     confirmation=AcceptedElicitation(data=cw.ConfirmForm(confirm=False))))
    assert out["kind"] == cw.NOT_CONFIRMED and out["answer"] == "accept without confirm"
    assert tool.writes == 0


# ------------------------------------------------------------------ _dry_ok and held ----------------------------------

def test_dry_ok_reads_the_tools_own_field_only_where_it_has_one():
    assert cw._dry_ok({"products": []}, "publish_catalog") is True
    assert cw._dry_ok({"products": [], "dry_run": False}, "publish_catalog") is False
    assert cw._dry_ok({"products": []}, "create_backend") is False
    assert cw._dry_ok({"dry_run": True, "kind": "consent"}, "create_backend") is False
    assert cw._dry_ok(None) is False


def test_held_with_the_switch_on(monkeypatch):
    monkeypatch.setenv(cw.SWITCH, "1")
    assert cw.held(json.dumps({"kind": cw.CONFIRM_NEEDED, "dry_run": False})) is True
    assert cw.held(json.dumps({"kind": cw.NOT_CONFIRMED, "dry_run": False})) is True
    assert cw.held(json.dumps({"kind": cw.CONFIRM_NEEDED, "dry_run": True})) is False
    assert cw.held(json.dumps({"note": f'"{cw.CONFIRM_NEEDED}"', "kind": "capacity", "dry_run": False})) is False
    assert cw.held(f'"{cw.CONFIRM_NEEDED}" not json') is False
    assert cw.held(None) is False


# ------------------------------------------------------------------ can_elicit ------------------------------------------

def _ctx(elicitation, protocol="2025-06-18", can_send=True):
    return SimpleNamespace(client_capabilities=SimpleNamespace(elicitation=elicitation), protocol_version=protocol,
                           request_context=SimpleNamespace(session=SimpleNamespace(can_send_request=can_send)))


def test_can_elicit_needs_a_form_capability():
    assert cw.can_elicit(None) is False
    assert cw.can_elicit(SimpleNamespace()) is False                                   # no request context
    assert cw.can_elicit(SimpleNamespace(client_capabilities=None)) is False
    assert cw.can_elicit(_ctx(None)) is False
    assert cw.can_elicit(_ctx(SimpleNamespace(form=None, url=object()))) is False      # URL elicitation only
    assert cw.can_elicit(_ctx(SimpleNamespace(form=object(), url=None))) is True
    assert cw.can_elicit(_ctx(SimpleNamespace(form=object(), url=None), can_send=False)) is False


# ------------------------------------------------------------------ tokens --------------------------------------------

def test_a_token_dated_too_far_ahead_is_expired(monkeypatch):
    now = 1_900_000_000
    monkeypatch.setattr(cw, "_now", lambda: now + 3600)
    tok, _ = cw.make_token("create_backend", "{}", "d")              # signed an hour "later"
    monkeypatch.setattr(cw, "_now", lambda: now)
    assert cw.check_token(tok, "create_backend", "{}", "d") == "expired"


@pytest.mark.parametrize("token", ["", "   ", "kgc1.abc.x", "kgc2.1.x", "kgc1.1"])
def test_malformed_tokens(token):
    want = "missing" if not token.strip() else "does_not_match"
    assert cw.check_token(token, "create_backend", "{}", "d") == want


def test_normalized_args_leave_out_the_tools_own_confirm_code():
    def publish_catalog(workspace: str, confirm: str = "", dry_run: bool = True):
        return ""
    a = cw.normalized_args(publish_catalog, {"workspace": "ws", "confirm": ""}, "publish_catalog")
    b = cw.normalized_args(publish_catalog, {"workspace": "ws", "confirm": "abc"}, "publish_catalog")
    assert a == b and "confirm" not in json.loads(a)
    assert "confirm" in json.loads(cw.normalized_args(publish_catalog, {"workspace": "ws"}, "create_backend"))


def test_unshown_is_a_no_op_outside_the_dry_run_and_changes_the_plan_hash_inside():
    cw.unshown("parts", [1])                                          # nothing held: no error, nothing kept
    assert cw._digest({"a": 1}, {}) == cw.plan_hash({"a": 1})
    assert cw._digest({"a": 1}, {"parts": [1]}) != cw.plan_hash({"a": 1})


# ------------------------------------------------------------------ facts read from a dry run ---------------------------

def test_pipeline_facts_count_a_run_and_a_schedule():
    dry = {"notebooks": [{"name": "silver_nb", "omitted": 3}], "pipeline": {"name": "shop_pipe"},
           "jobs": {"run_once": True, "schedule": {"cron": "0 2 * * *"}}}
    facts, plan = cw._pipeline(dry, {"workspace": "ws", "name": "shop_pipe"})
    assert facts["counts"] == {"notebooks": 1, "data pipelines": 1, "runs": 1, "schedules": 1}
    assert facts["items"] == ["silver_nb", "shop_pipe"]
    assert "omitted" not in plan["notebooks"][0]
    bare, _ = cw._pipeline({"pipeline": {}}, {"name": "p"})
    assert bare["counts"] == {"notebooks": 0, "data pipelines": 1}


def test_the_message_counts_names_beyond_the_cap():
    facts = {"items": [f"v{i}" for i in range(cw.MAX_NAMES + 3)], "item_type": "T-SQL views", "action": "create",
             "workspace": "ws", "source": "", "counts": {}}
    text = cw.message("create_views", facts)
    assert "and 3 more" in text and f"v{cw.MAX_NAMES}" not in text
    assert "from source" not in text and "()" not in text
