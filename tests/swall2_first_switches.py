"""SWALL2: what the switches an operator is likely to turn on first do together. Not collected on its own:
tests/test_swall2_switches.py runs this file in a child pytest that has FIRST turned on from the start, because some of
them are read when the server is imported. Fabric is the recorded shop of tests/golden_support.py."""
from __future__ import annotations

import asyncio
import inspect
import json
import subprocess
from pathlib import Path

from mcp import Client
from test_golden import SRC, fabric  # noqa: F401

from fabric_backend import guided_app, mcp_apps_build, server

CREATE = {**SRC, "name": "shop_model_v2"}


def _call(name: str, args: dict, seen: list | None = None):
    async def on_progress(progress, total, message):
        if seen is not None:
            seen.append(message)

    async def go():
        async with Client(server.mcp) as c:
            return await c.call_tool(name, args, progress_callback=on_progress, meta={"progress_token": "t"})
    return asyncio.run(go())


def _sent(fake) -> int:
    return sum(1 for m, path in fake.calls if m.upper() in ("POST", "PATCH") and "getDefinition" not in path)


def test_the_tools_listing_fits():
    tools = asyncio.run(server.mcp.list_tools())
    listed = [t.model_dump(by_alias=True, exclude_none=True, mode="json") for t in tools if t.annotations and t.annotations.read_only_hint]
    for t in listed:
        t["description"] = inspect.cleandoc(t.get("description", ""))
    assert len(json.dumps({"tools": listed}, separators=(",", ":"), ensure_ascii=False)) <= 86_250


def test_a_failed_call_is_marked_and_a_good_one_is_not(fabric):  # noqa: F811
    bad, good = _call("list_tables", {**SRC, "source": "missing_lh"}), _call("list_tables", SRC)
    assert bad.is_error and bad.structured_content["kind"] == "not_found"
    assert not good.is_error and "error" not in good.structured_content


def test_a_create_waits_for_the_dry_runs_token_and_then_reports_its_steps(fabric):  # noqa: F811
    dry = _call("create_semantic_model", CREATE)
    token = dry.structured_content["confirm_token"]
    assert not dry.is_error and dry.structured_content["dry_run"] is True and _sent(fabric) == 0
    # the card's Create: the dry run's own arguments, and the token its second click sends
    create = next(a for a in dry.structured_content["actions"] if a["kind"] == "create")
    assert create["confirm_token"] == token and create["arguments"] == {**CREATE, "dry_run": False}
    held = _call("create_semantic_model", {**CREATE, "dry_run": False})
    assert held.structured_content["kind"] == "confirm_needed" and _sent(fabric) == 0
    other = _call("create_semantic_model", {**CREATE, "name": "another", "dry_run": False, "confirm_token": token})
    assert other.structured_content["kind"] == "confirm_needed" and _sent(fabric) == 0
    steps: list = []
    done = _call("create_semantic_model", {**CREATE, "dry_run": False, "confirm_token": token}, steps)
    assert not done.is_error and _sent(fabric) == 1 and steps


def _result(name: str, args: dict) -> dict:
    return _call(name, args).model_dump(by_alias=True, exclude_none=True, mode="json")


def test_the_cards_create_button_creates(fabric, tmp_path):  # noqa: F811
    """The card in Chromium under a host that runs its calls (tests/mcp_apps_n172_create_browser.js): the second click on
    Create sends the dry run's arguments and its token, and the server accepts exactly that call."""
    plan = _result("plan_backend", SRC)
    plan["structuredContent"]["actions"] += _result("validate_plan", SRC)["structuredContent"]["actions"]
    build = next(a for a in plan["structuredContent"]["actions"] if a.get("tool") == "create_semantic_model" and a["kind"] == "dry_run")
    dry = _result("create_semantic_model", build["arguments"])
    token = dry["structuredContent"]["confirm_token"]
    send = {**build["arguments"], "dry_run": False, "confirm_token": token}
    before = _sent(fabric)
    created = _result("create_semantic_model", send)
    assert _sent(fabric) == before + 1 and not created["isError"]
    files = {"card.html": mcp_apps_build.card_html(), "plan.json": json.dumps({**plan, "__args": SRC}),
             "answers.json": json.dumps({"create_semantic_model:dry": dry, "create_semantic_model:create": created}),
             "steps.json": json.dumps([{"build": "Build a semantic model"}])}
    for name, text in files.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    run = subprocess.run(["node", str(Path(__file__).with_name("mcp_apps_n172_create_browser.js")), *(str(tmp_path / f) for f in files)],
                         capture_output=True, text=True, timeout=180)
    assert run.returncode == 0, run.stderr[-2000:]
    out = json.loads(run.stdout)
    assert out["errors"] == [] and out["steps"][0]["createVisible"] and out["steps"][0]["created"], out
    assert [c["arguments"] for c in out["calls"] if c["name"] == "create_semantic_model"] == [build["arguments"], send]


def test_the_app_page_has_the_map_beside_the_chat_once():
    page = guided_app.page_html("Alex Example")
    assert ' data-split="1"' in page and page.count('class="app-chat"') == 1
    assert 'id="audit-root"' not in page and 'id="cleanup"' not in page          # those have their own switches
