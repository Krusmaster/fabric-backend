"""COACH1: whole conversations for tests/test_coach1_stuck.py, on the invented shop and the fake Fabric of golden_support.

A conversation is what a person asks and the tool call it leads to; `run` gives the transcript a person without cards
would see of the coach: the question, the call, and either the offer or the coach's ordinary next step."""
from __future__ import annotations

import json

import golden_support as gs
from fabric_backend import mcp_apps, server, stuck

SHOP = {"workspace": "demo", "source": "demo_lh", "schema": "shop"}
ANNA = {"tid": "tenant-alpha", "oid": "person-1"}


def call(tool: str, args: dict | None = None):
    return mcp_apps.structured(getattr(server, tool), tool)(**(args or {}))


def lead(result) -> str:
    """The text before the JSON."""
    return "\n\n".join(c.text for c in result.content[:-1])


def block(result) -> str:
    text = lead(result)
    return text[text.index("Coach ("):].split("\n\nThe full answer follows")[0] if "Coach (" in text else ""


def paused(fake, message=("CapacityNotActive", "Capacity is not active")):
    """Fabric answers every read inside the workspace as it does when its capacity is paused."""
    route = fake._route

    def answer(method, url, body=None):
        if "/workspaces/" in url:
            fake.calls.append((method, url))
            return gs.Response(400, {"errorCode": message[0], "message": message[1]})
        return route(method, url, body)
    fake._route = answer


def refused(status: int, code: str, message: str):
    def setup(fake):
        paused_route = fake._route

        def answer(method, url, body=None):
            return gs.Response(status, {"errorCode": code, "message": message}) if "/workspaces/" in url \
                else paused_route(method, url, body)
        fake._route = answer
    return setup


def repeated_order(fake):
    """One order is in the table twice: the key order_id repeats."""
    db = fake.odbc.connect("Database=demo_lh").db
    db.execute("INSERT INTO shop.[orders] SELECT * FROM shop.[orders] LIMIT 1")


def lost_customer(fake):
    """An order names a customer that is not there."""
    db = fake.odbc.connect("Database=demo_lh").db
    db.execute("UPDATE shop.[orders] SET customer_id = 9999 WHERE order_id = (SELECT MIN(order_id) FROM shop.[orders])")


CONVERSATIONS = {
    "a_name_that_is_not_there": (None, [
        ("Map the tables in sales_lh.", "plan_backend", {**SHOP, "source": "sales_lh"}),
        ("Try sales_lakehouse then.", "plan_backend", {**SHOP, "source": "sales_lakehouse"}),
        ("Show the lakehouses, warehouses and databases in the workspace demo and let me choose one.", "start",
         {"workspace": "demo", "step": "source"}),
        ("demo_lh, the schema shop.", "plan_backend", SHOP)]),
    "a_schema_that_is_not_there": (None, [
        ("Read the schema gold in demo_lh.", "plan_backend", {**SHOP, "schema": "gold"}),
        ("Again, please.", "plan_backend", {**SHOP, "schema": "gold"})]),
    "a_paused_capacity": (paused, [
        ("What is in the workspace demo?", "start", {"workspace": "demo"}),
        ("Check again.", "start", {"workspace": "demo", "step": "source"}),
        ("Start Krusgraph on the sample shop and show me the check.", "start", {"sample": True, "step": "check"})]),
    "no_access": (refused(403, "InsufficientPrivileges", "The caller has no access"), [
        ("Check shop in demo_lh.", "validate_plan", SHOP), ("And now?", "validate_plan", SHOP)]),
    "a_key_that_repeats": (repeated_order, [
        ("Check shop against the rows.", "validate_plan", SHOP), ("Check it again.", "validate_plan", SHOP),
        ("Show how many rows in orders share the same key, and propose a fix.", "validate_plan",
         {**SHOP, "fixes": True, "tables": ["orders"]})]),
    "a_link_that_points_at_nothing": (lost_customer, [
        ("Check shop against the rows.", "validate_plan", SHOP), ("Check it again.", "validate_plan", SHOP)]),
    "drafts_and_no_check": (None, [
        ("Plan shop.", "plan_backend", SHOP), ("Draft a semantic model.", "semantic_model_draft", SHOP),
        ("Plan shop once more.", "plan_backend", SHOP),
        ("Check the keys and links of the schema shop in demo_lh against the rows.", "validate_plan", SHOP)]),
    "round_the_lists": (None, [
        ("Which workspaces do I have?", "list_workspaces", {}), ("What is in demo?", "list_sources", {"workspace": "demo"}),
        ("Which workspaces were there?", "list_workspaces", {}), ("And in demo?", "list_sources", {"workspace": "demo"}),
        ("The tables in shop?", "list_tables", SHOP), ("And in demo again?", "list_sources", {"workspace": "demo"}),
        ("Show how the tables in demo_lh in the workspace demo connect.", "plan_backend", SHOP)]),
    "the_same_answer_three_times": (None, [
        ("Read shop.", "analyze_schema", SHOP), ("Read shop.", "analyze_schema", SHOP), ("Read shop.", "analyze_schema", SHOP)]),
    "fabric_is_busy": (refused(429, "RequestBlocked", "Too many requests"), [
        ("Check shop.", "validate_plan", SHOP), ("Again.", "validate_plan", SHOP), ("Again.", "validate_plan", SHOP)]),
}


def run(fake, key: str) -> list[dict]:
    """[{asked, tool, kind, stuck, block}] for one conversation."""
    setup, turns = CONVERSATIONS[key]
    if setup:
        setup(fake)
    out = []
    for asked, tool, args in turns:
        r = call(tool, args)
        body = json.loads(r.content[-1].text)
        out.append({"asked": asked, "tool": tool, "kind": body.get("kind") if body.get("error") else body.get("stopped") or "ok",
                    "stuck": stuck.offered(block(r)), "block": block(r), "data": r.structured_content})
    return out


def transcript(turns: list[dict]) -> str:
    lines = []
    for t in turns:
        lines += [f"Person: {t['asked']}", f"({t['tool']} answers {t['kind']})", t["block"], ""]
    return "\n".join(lines).rstrip() + "\n"
