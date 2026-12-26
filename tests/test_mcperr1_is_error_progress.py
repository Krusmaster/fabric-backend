"""Round MCPERR1: isError on a failed tool call (KRUSGRAPH_TOOL_IS_ERROR) and progress notifications in long calls
(KRUSGRAPH_PROGRESS), both off by default. Off, every result is the one the SDK made before; on, a failure keeps the
same text and structuredContent and only gets isError true, and progress is sent only for a request with a
progressToken. Fabric is the recorded shop of tests/golden_support.py; nothing reaches the network."""
from __future__ import annotations

import asyncio
import functools
import json

import anyio
import pytest
from mcp.types import CallToolResult, TextContent

from fabric_backend import errors, mcp_apps, server, tool_result
from test_golden import SRC, fabric  # noqa: F401  (the hosted server against the synthetic shop workspace)


@pytest.fixture(autouse=True)
def _switches_off(monkeypatch):
    monkeypatch.delenv(tool_result.IS_ERROR, raising=False)
    monkeypatch.delenv(tool_result.PROGRESS, raising=False)


def _answer(kind: str, **extra) -> str:
    return json.dumps({"error": f"something about {kind}", "kind": kind, "hint": "what to do", **extra}, indent=2)


# ------------------------------------------------------------------ which answers are failures ----------------------

# Every kind and whether it is marked. A kind not in either list is not marked (test_an_unknown_kind_is_not_marked).
KINDS = sorted((k, True) for k in tool_result.FAILURE_KINDS) + sorted((k, False) for k in tool_result.DECISION_KINDS)


def test_the_two_lists_do_not_overlap_and_cover_the_named_kinds():
    assert not tool_result.FAILURE_KINDS & tool_result.DECISION_KINDS
    for kind in ("not_found", "no_access", "capacity", "sign_in", "timeout", "rate_limited", "internal"):
        assert kind in tool_result.FAILURE_KINDS, kind
    assert "consent" in tool_result.DECISION_KINDS


def test_every_kind_errors_explain_answers_is_in_one_list():
    """errors.HINTS holds the kinds errors.explain answers with; each is decided on purpose."""
    for kind in errors.HINTS:
        assert kind in tool_result.FAILURE_KINDS | tool_result.DECISION_KINDS, kind


@pytest.mark.parametrize("kind,failure", KINDS)
def test_each_kind_is_marked_or_not(monkeypatch, kind, failure):
    monkeypatch.setenv(tool_result.IS_ERROR, "1")
    text = _answer(kind)
    out = tool_result.mark(text)
    if failure:
        assert isinstance(out, CallToolResult) and out.is_error is True
        assert [c.text for c in out.content] == [text]                   # the same JSON body
    else:
        assert out is text


@pytest.mark.parametrize("answer", [
    {"dry_run": True, "error": "x", "kind": "not_found"},                # a dry run is never a failure
    {"gate": "keyless", "said": "the tables have no keys", "create": "Create anyway"},
    {"gate": "relationships", "error": "x", "kind": "bad_input"},
    {"choose_schema": True, "schemas": ["sales", "shop"]},
    {"error": "updating 'x' would remove 2 relationship(s)", "kind": "would_remove", "relationships_lost": []},
    {"error": "an administrator grants consent", "kind": "consent", "scope": "SemanticModel.ReadWrite.All"},
    {"error": "", "kind": "not_found"},                                   # no error text
    {"kind": "not_found"},
    {"summary": "Keys: 6 of 6 hold.", "dry_run": False, "result": {"status": "Succeeded"}},
])
def test_gates_choices_consent_and_dry_runs_are_not_marked(monkeypatch, answer):
    monkeypatch.setenv(tool_result.IS_ERROR, "1")
    assert tool_result.is_failure(answer) is False
    text = json.dumps(answer)
    assert tool_result.mark(text) is text


def test_an_unknown_kind_is_not_marked():
    assert tool_result.is_failure({"error": "x", "kind": "a_kind_no_one_has_written_yet"}) is False


def test_text_that_is_not_a_json_object_is_not_marked():
    for text in ("", "plain words", "[1, 2]", "{not json"):
        assert tool_result.is_failure(text) is False


def test_a_card_result_keeps_its_structured_content(monkeypatch):
    """The card path (mcp_apps.call_result) answers a CallToolResult with a lead and structuredContent; marking keeps
    both and only sets isError."""
    text = _answer("no_access")
    card = mcp_apps.call_result(text, None, "A lead in plain words.")
    out = tool_result.mark(card)
    assert out.is_error is True
    assert out.content == card.content and out.structured_content == card.structured_content
    assert tool_result.mark(mcp_apps.call_result(json.dumps({"summary": "ok"}))).is_error is not True


def test_an_sdk_text_result_is_read_from_its_text():
    text = _answer("timeout")
    sdk = CallToolResult(content=[TextContent(type="text", text=text)], structured_content={"result": text})
    out = tool_result.mark(sdk)
    assert out.is_error is True and out.structured_content == {"result": text}


# ------------------------------------------------------------------ through the hosted server ------------------------

def _call(name: str, args: dict, **kw) -> dict:
    from mcp import Client

    async def go():
        async with Client(server.mcp) as c:
            return await c.call_tool(name, args, **kw)
    return asyncio.run(go()).model_dump(by_alias=True, exclude_none=True, mode="json")


def test_off_the_hosted_server_answers_as_before():
    """list_workspaces outside a sign-in answers kind server_config: off, isError stays false."""
    out = _call("list_workspaces", {})
    assert out["isError"] is False
    assert json.loads(out["content"][0]["text"])["kind"] == "server_config"


def test_on_a_failure_has_is_error_and_the_same_text_and_structured_content(monkeypatch):
    before = _call("list_workspaces", {})
    monkeypatch.setenv(tool_result.IS_ERROR, "1")
    after = _call("list_workspaces", {})
    assert after["isError"] is True
    assert after["content"] == before["content"]
    assert after.get("structuredContent") == before.get("structuredContent")


def test_on_a_dry_run_and_a_draft_are_not_marked(fabric, monkeypatch):  # noqa: F811
    monkeypatch.setenv(tool_result.IS_ERROR, "1")
    dry = _call("create_backend", {**SRC, "name": "shop_api"})
    assert dry["isError"] is False and json.loads(dry["content"][-1]["text"])["dry_run"] is True
    draft = _call("plan_backend", SRC)
    assert draft["isError"] is False


def test_on_a_tool_failure_through_safe_is_marked(fabric, monkeypatch):  # noqa: F811
    """A source that is not in the workspace: errors.explain answers not_found, and the result says isError."""
    monkeypatch.setenv(tool_result.IS_ERROR, "1")
    out = _call("list_tables", {"workspace": "demo", "source": "no_such_lakehouse"})
    body = json.loads(out["content"][-1]["text"])
    assert body["kind"] in tool_result.FAILURE_KINDS and out["isError"] is True


def test_the_local_server_marks_the_same_way(monkeypatch):
    from mcp import Client
    from fabric_backend import mcp_server

    async def go():
        async with Client(mcp_server.mcp) as c:
            return await c.call_tool("list_tables", {})
    monkeypatch.delenv("FABRIC_ODBC", raising=False)
    off = asyncio.run(go())
    monkeypatch.setenv(tool_result.IS_ERROR, "1")
    on = asyncio.run(go())
    text = off.content[-1].text
    assert on.content[-1].text == text
    assert on.is_error is tool_result.is_failure(text)
    assert off.is_error is False


# ------------------------------------------------------------------ the cards ----------------------------------------

def test_the_card_script_is_unchanged_off_and_reads_the_error_on(monkeypatch):
    assert mcp_apps.call_js() == mcp_apps.CALL_JS
    off = mcp_apps.card_html() if hasattr(mcp_apps, "card_html") else None
    monkeypatch.setenv(tool_result.IS_ERROR, "1")
    on = mcp_apps.call_js()
    assert "toolErrorText(r)" in on and "function toolErrorText" in on
    assert 'text: resultText(r) }' not in on
    if off is not None:
        assert "toolErrorText" not in off and "toolErrorText(r)" in mcp_apps.card_html()


# ------------------------------------------------------------------ progress -----------------------------------------

class FakeCtx:
    """A Context with the request's meta and a report_progress that records its calls."""

    def __init__(self, token=None, asynchronous=True):
        meta = {"progress_token": token} if token is not None else {}
        self.request_context = type("RC", (), {"meta": meta})()
        self.calls: list[tuple] = []
        if asynchronous:
            async def report_progress(progress, total=None, message=None):
                self.calls.append((progress, total, message))
        else:
            def report_progress(progress, total=None, message=None):
                self.calls.append((progress, total, message))
        self.report_progress = report_progress


def _steps(ctx=None):
    for i in (1, 2, 2, 3):                                  # the second 2 does not raise progress and is dropped
        tool_result.report(i, 3, f"{i} of 3 steps")
    return "done"


def _in_worker(fn, **kwargs):
    """Run fn the way the SDK runs a sync tool: in an anyio worker thread."""
    async def go():
        return await anyio.to_thread.run_sync(functools.partial(fn, **kwargs))
    return anyio.run(go)


def test_progress_is_sent_with_a_token(monkeypatch):
    monkeypatch.setenv(tool_result.PROGRESS, "1")
    ctx = FakeCtx(token="t-1")
    assert _in_worker(tool_result.registered(_steps), ctx=ctx) == "done"
    assert ctx.calls == [(1, 3, "1 of 3 steps"), (2, 3, "2 of 3 steps"), (3, 3, "3 of 3 steps")]


def test_progress_token_zero_counts_as_a_token(monkeypatch):
    monkeypatch.setenv(tool_result.PROGRESS, "1")
    ctx = FakeCtx(token=0, asynchronous=False)
    tool_result.registered(_steps)(ctx=ctx)
    assert len(ctx.calls) == 3


@pytest.mark.parametrize("token,switch", [(None, "1"), ("t-1", None), (None, None)])
def test_no_progress_without_a_token_or_with_the_switch_off(monkeypatch, token, switch):
    if switch:
        monkeypatch.setenv(tool_result.PROGRESS, switch)
    ctx = FakeCtx(token=token)
    assert _in_worker(tool_result.registered(_steps), ctx=ctx) == "done"
    assert ctx.calls == []
    assert tool_result.counted("checks") is None


def test_no_context_and_a_failing_report_change_nothing(monkeypatch):
    monkeypatch.setenv(tool_result.PROGRESS, "1")
    assert tool_result.registered(_steps)() == "done"
    ctx = FakeCtx(token="t-1", asynchronous=False)

    def broken(*a, **k):
        raise RuntimeError("the session is gone")
    ctx.report_progress = broken
    assert tool_result.registered(_steps)(ctx=ctx) == "done"
    assert not tool_result.active()


def _progress_call(name, args, token="t-1"):
    """The in-process client calls progress_callback directly; the token goes in the request's _meta as a client on the
    wire sends it (params._meta.progressToken, which the SDK lifts to meta["progress_token"])."""
    from mcp import Client
    seen: list[tuple] = []

    async def on_progress(progress, total, message):
        seen.append((progress, total, message))

    async def go():
        async with Client(server.mcp) as c:
            return await c.call_tool(name, args, progress_callback=on_progress,
                                     **({"meta": {"progress_token": token}} if token is not None else {}))
    out = asyncio.run(go()).model_dump(by_alias=True, exclude_none=True, mode="json")
    return out, seen


def test_validate_plan_reports_each_counted_check_and_answers_the_same(fabric, monkeypatch):  # noqa: F811
    plain = _call("validate_plan", SRC)
    monkeypatch.setenv(tool_result.PROGRESS, "1")
    out, seen = _progress_call("validate_plan", SRC)
    assert out["content"] == plain["content"]
    assert seen, "no progress was sent"
    total = seen[0][1]
    done = [p for p, _, _ in seen]
    assert all(t == total for _, t, _ in seen)
    assert done == sorted(set(done)) and done[0] >= 1 and done[-1] == total   # only up; a combined statement counts several
    assert len(seen) > 1
    for p, t, message in seen:                              # counts and step names only, never a name from the data
        assert message == f"{int(p)} of {int(t)} keys and relationships counted"


def test_validate_plan_without_a_token_sends_nothing(fabric, monkeypatch):  # noqa: F811
    monkeypatch.setenv(tool_result.PROGRESS, "1")
    sent = []
    monkeypatch.setattr(tool_result._Reporter, "send", lambda self, *a: sent.append(a))
    out, seen = _progress_call("validate_plan", SRC, token=None)
    assert sent == [] and seen == []
    assert out["content"] == _call("validate_plan", SRC)["content"]


def test_create_backend_dry_run_reports_its_steps(fabric, monkeypatch):  # noqa: F811
    monkeypatch.setenv(tool_result.PROGRESS, "1")
    out, seen = _progress_call("create_backend", {**SRC, "name": "shop_api"})
    assert json.loads(out["content"][-1]["text"])["dry_run"] is True
    assert seen == [(1, 4, "plan read"), (2, 4, "definition built")]


def test_create_backend_reports_the_send_and_the_answer(fabric, monkeypatch):  # noqa: F811
    monkeypatch.setenv(tool_result.PROGRESS, "1")
    out, seen = _progress_call("create_backend", {**SRC, "name": "shop_api", "dry_run": False})
    assert [m for _, _, m in seen] == ["plan read", "definition built", "sending to Fabric", "Fabric answered"]
    assert all(t == tool_result.CREATE_TOTAL for _, t, _ in seen)


def test_create_semantic_model_dry_run_reports_its_steps(fabric, monkeypatch):  # noqa: F811
    monkeypatch.setenv(tool_result.PROGRESS, "1")
    out, seen = _progress_call("create_semantic_model", {**SRC, "name": "shop_model"})
    assert [m for _, _, m in seen][:2] == ["plan read", "definition built"]
